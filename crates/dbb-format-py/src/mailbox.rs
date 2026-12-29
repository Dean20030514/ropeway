// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.mailbox` (root plan items 69 and 71): the mailbox (spec/MAILBOX.md) for the Blender extension and the
//! tests. `Listener` is the program's end, for the tool calls of `ropeway.exe` and for Daz Studio's packages; the
//! functions are the sending side of a package transfer (`import_package`). The rules are the shared crate's
//! (`crates/mailbox`).
//!
//! Only `str`, numbers, `None`, `bool`, `list`, `tuple` and `dict` cross into Rust (as JSON values); records, a tool's
//! `call` and the results come back as plain Python objects.

use crate::MailboxError;
use dazblender_mailbox::listener::{self, Aborted, Busy, Imported, Outcome, Serves, Stop};
use dazblender_mailbox::mailbox as M;
use dazblender_mailbox::{records, text};
use pyo3::exceptions::{PyException, PyOSError, PyRuntimeError, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};
use serde_json::{Map, Number, Value, json};
use std::cell::RefCell;
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

fn raised(e: M::MailboxError) -> PyErr {
    MailboxError::new_err(e.0)
}

fn check_app(app: &str) -> PyResult<()> {
    if M::APPS.iter().any(|(a, _)| *a == app) {
        return Ok(());
    }
    Err(PyValueError::new_err(format!("app must be one of ('daz', 'blender'), not {}", text::quote(app))))
}

fn path_text(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}

// ---------------------------------------------------------------- Python objects and JSON values

/// A Python object as a JSON value, as `json.dumps` would take it (dict keys must be text).
fn from_py(obj: &Bound<'_, PyAny>) -> PyResult<Value> {
    if obj.is_none() {
        return Ok(Value::Null);
    }
    if let Ok(b) = obj.cast::<PyBool>() {
        return Ok(Value::Bool(b.is_true()));
    }
    if let Ok(i) = obj.cast::<PyInt>() {
        if let Ok(v) = i.extract::<i64>() {
            return Ok(v.into());
        }
        return i.extract::<u64>().map(Value::from).map_err(|_| PyValueError::new_err("an integer too large for JSON"));
    }
    if let Ok(f) = obj.cast::<PyFloat>() {
        return Number::from_f64(f.value())
            .map(Value::Number)
            .ok_or_else(|| PyValueError::new_err("Out of range float values are not JSON compliant"));
    }
    if let Ok(s) = obj.cast::<PyString>() {
        return Ok(Value::String(s.to_str()?.to_owned()));
    }
    if let Ok(d) = obj.cast::<PyDict>() {
        let mut map = Map::new();
        for (key, item) in d.iter() {
            let Ok(key) = key.cast::<PyString>() else {
                return Err(PyTypeError::new_err(format!("keys must be str, not {}", key.get_type().name()?)));
            };
            map.insert(key.to_str()?.to_owned(), from_py(&item)?);
        }
        return Ok(Value::Object(map));
    }
    if let Ok(l) = obj.cast::<PyList>() {
        return l.iter().map(|item| from_py(&item)).collect::<PyResult<_>>().map(Value::Array);
    }
    if let Ok(t) = obj.cast::<PyTuple>() {
        return t.iter().map(|item| from_py(&item)).collect::<PyResult<_>>().map(Value::Array);
    }
    Err(PyTypeError::new_err(format!("Object of type {} is not JSON serializable", obj.get_type().name()?)))
}

/// A JSON value as a Python object.
fn to_py<'py>(py: Python<'py>, value: &Value) -> PyResult<Bound<'py, PyAny>> {
    Ok(match value {
        Value::Null => py.None().into_bound(py),
        Value::Bool(b) => PyBool::new(py, *b).to_owned().into_any(),
        Value::Number(n) => match (n.as_i64(), n.as_u64()) {
            (Some(i), _) => i.into_pyobject(py)?.into_any(),
            (None, Some(u)) => u.into_pyobject(py)?.into_any(),
            _ => n.as_f64().unwrap_or(f64::NAN).into_pyobject(py)?.into_any(),
        },
        Value::String(s) => PyString::new(py, s).into_any(),
        Value::Array(items) => {
            let list = PyList::empty(py);
            for item in items {
                list.append(to_py(py, item)?)?;
            }
            list.into_any()
        }
        Value::Object(map) => {
            let dict = PyDict::new(py);
            for (key, item) in map {
                dict.set_item(key, to_py(py, item)?)?;
            }
            dict.into_any()
        }
    })
}

/// What `busy()` returned (M13): something false is free; a dict is the busy_reason (its known details, which
/// `busy_reason` cuts; values that are not JSON are left out); anything else true is busy without a reason.
fn busy_state(state: &Bound<'_, PyAny>) -> PyResult<Busy> {
    if !state.is_truthy()? {
        return Ok(Busy::Free);
    }
    let Ok(dict) = state.cast::<PyDict>() else {
        return Ok(Busy::Plain);
    };
    let mut map = Map::new();
    for (key, item) in dict.iter() {
        if let (Ok(key), Ok(item)) = (key.cast::<PyString>(), from_py(&item)) {
            map.insert(key.to_str()?.to_owned(), item);
        }
    }
    Ok(Busy::Reason(Value::Object(map)))
}

fn all_to_py<'py>(py: Python<'py>, values: &[Value]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, values.iter().map(|v| to_py(py, v)).collect::<PyResult<Vec<_>>>()?)
}

// ---------------------------------------------------------------- the folder and the sender's side

/// The mailbox folder (M1): the first of `ENVS` that `environ` (default `os.environ`) has and that is not empty, else
/// `<home>/.ropeway/mailbox`.
#[pyfunction]
#[pyo3(signature = (environ = None))]
fn default_root(py: Python<'_>, environ: Option<Bound<'_, PyAny>>) -> PyResult<String> {
    let environ = match environ {
        Some(environ) => environ,
        None => py.import("os")?.getattr("environ")?,
    };
    let mut found = Vec::new();
    for name in M::ENVS {
        let value: Option<OsString> = environ.call_method1("get", (name,))?.extract()?;
        found.push((name, value));
    }
    let root = M::root_from(|name| found.iter().find(|(n, _)| *n == name).and_then(|(_, v)| v.clone()));
    Ok(path_text(&root))
}

/// Read and check a message ("Presence", "Request" or "Reply"); unknown fields are allowed.
#[pyfunction]
fn read_message(py: Python<'_>, path: PathBuf, record: &str) -> PyResult<Py<PyAny>> {
    Ok(to_py(py, &M::read_message(&path, record).map_err(raised)?)?.unbind())
}

/// Fresh presences of the instances of `app` that take packages. Stale ones are removed when `clean`.
#[pyfunction]
#[pyo3(signature = (root, app, clean = true))]
fn listeners<'py>(py: Python<'py>, root: PathBuf, app: &str, clean: bool) -> PyResult<Bound<'py, PyList>> {
    check_app(app)?;
    all_to_py(py, &M::package_listeners(&root, app, clean))
}

/// The plugin versions in the presences `found` that differ from `mine`, sorted.
#[pyfunction]
fn other_versions(found: &Bound<'_, PyAny>, mine: &str) -> PyResult<Vec<String>> {
    Ok(M::other_versions(from_py(found)?.as_array().map_or(&[], Vec::as_slice), mine))
}

/// Where packages for `app` wait.
#[pyfunction]
fn inbox_path(root: PathBuf, app: &str) -> PyResult<String> {
    check_app(app)?;
    Ok(path_text(&M::package_inbox(&root, app)))
}

fn request_file(root: &Path, app: &str, request_id: &str) -> PyResult<PathBuf> {
    check_app(app)?;
    if !records::is_id(request_id) {
        return Err(PyValueError::new_err(format!("not a request id: {}", text::quote(request_id))));
    }
    Ok(M::package_inbox(root, app).join(format!("{request_id}.json")))
}

#[pyfunction]
fn request_path(root: PathBuf, app: &str, request_id: &str) -> PyResult<String> {
    Ok(path_text(&request_file(&root, app, request_id)?))
}

/// Ask `app` to bring in the package `manifest` names (its manifest.json or its folder). Returns the request.
#[pyfunction]
#[pyo3(signature = (root, app, manifest, sender, options = None))]
fn send_request<'py>(
    py: Python<'py>,
    root: PathBuf,
    app: &str,
    manifest: PathBuf,
    sender: &Bound<'py, PyAny>,
    options: Option<Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    check_app(app)?;
    let options = options.map_or(Ok(json!({})), |o| from_py(&o))?;
    to_py(py, &M::send_package(&root, app, &manifest, &options, &from_py(sender)?).map_err(raised)?)
}

/// The requests for `app` that nobody has claimed, oldest first, at most a day old.
#[pyfunction]
fn pending(root: PathBuf, app: &str) -> PyResult<Vec<String>> {
    check_app(app)?;
    Ok(M::unclaimed(&M::package_inbox(&root, app), Some(M::MAX_AGE_S)).iter().map(|p| path_text(p)).collect())
}

/// Whether a receiver took the request (or it is gone).
#[pyfunction]
fn is_claimed(root: PathBuf, app: &str, request_id: &str) -> PyResult<bool> {
    Ok(M::is_claimed_file(&request_file(&root, app, request_id)?))
}

/// Move the request `app` did not take to `<root>/unsent/<app>` (M20), for its user; whether it was there. `orphan`: also
/// one whose receiver is gone.
#[pyfunction]
#[pyo3(signature = (root, app, request_id, orphan = false))]
fn set_aside(root: PathBuf, app: &str, request_id: &str, orphan: bool) -> PyResult<bool> {
    request_file(&root, app, request_id)?;
    Ok(M::set_aside(&root, app, request_id, orphan))
}

/// Offer the package `manifest` in `<root>/unsent/<app>` no longer (M20). Returns the count.
#[pyfunction]
fn forget_unsent(root: PathBuf, app: &str, manifest: PathBuf) -> PyResult<usize> {
    check_app(app)?;
    Ok(M::forget_unsent(&root, app, &manifest))
}

/// The reply to the request, or None when there is none yet; it leaves the mailbox when `remove`.
#[pyfunction]
#[pyo3(signature = (root, request_id, remove = true))]
fn read_reply<'py>(py: Python<'py>, root: PathBuf, request_id: &str, remove: bool) -> PyResult<Option<Bound<'py, PyAny>>> {
    let reply = if remove { M::take_reply(&root, request_id) } else { M::read_reply(&root, request_id) };
    reply.map_err(raised)?.map(|r| to_py(py, &r)).transpose()
}

/// The line for the user in a reply: what was imported, or why not.
#[pyfunction]
fn reply_text(reply: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(M::reply_text(&from_py(reply)?))
}

// ---------------------------------------------------------------- the program's end

/// What a tool handler gets: the request's id, tool and arguments, its results folder and its stop marker (M17).
#[pyclass(frozen, name = "Call", module = "dbb_format.mailbox")]
struct PyCall {
    #[pyo3(get)]
    root: String,
    #[pyo3(get)]
    id: String,
    #[pyo3(get)]
    tool: String,
    #[pyo3(get)]
    arguments: Py<PyAny>,
    /// `<inbox>/<id>.stop`: there when the sender asks the tool to stop (M17)
    #[pyo3(get)]
    stop_file: String,
    results: PathBuf,
}

#[pymethods]
impl PyCall {
    /// `<root>/results/<id>`, made if missing: where the tool writes the files its image blocks name (M12).
    fn results_dir(&self) -> PyResult<String> {
        std::fs::create_dir_all(&self.results).map_err(|e| PyOSError::new_err(e.to_string()))?;
        Ok(path_text(&self.results))
    }
}

/// A program's end of the mailbox: keeps its presence fresh and answers the requests in its inboxes.
///
/// `tools` maps a tool name to a handler `f(call) -> list of Content blocks`; a handler raises `tool_error` (the
/// extension's ToolError: `code` and `message`; required with `tools`) for an expected failure, and any other exception
/// becomes the error "failed". None: it runs no tools. `importer(request) -> (ok, message, warnings)` brings in the
/// package that the Request names (M18); an exception becomes the error too. None: it takes no packages. `busy()`
/// returns something true while the program can do neither; a dict is the presence's busy_reason (M13). Call `start()`,
/// then `tick()` from the program's main loop, and `stop()` at the end. While a handler or the importer runs, a thread of
/// ours rewrites the presence, marked busy with the reason, every `heartbeat_s` (B2); it never calls into Python.
#[pyclass(frozen, name = "Listener", module = "dbb_format.mailbox")]
struct PyListener {
    inner: listener::Listener,
    root: String,
    tools: Py<PyDict>,
    tool_error: Option<Py<PyAny>>,
    importer: Option<Py<PyAny>>,
    busy: Mutex<Option<Py<PyAny>>>,
}

#[pymethods]
impl PyListener {
    #[new]
    #[pyo3(signature = (root, app, program, tools=None, *, tool_error=None, importer=None, pid=None, busy=None,
                        max_per_tick=1, heartbeat_s=Some(M::REFRESH_S)),
           text_signature = "(root, app, program, tools=None, *, tool_error=None, importer=None, pid=None, busy=None, \
                             max_per_tick=1, heartbeat_s=5.0)")]
    #[allow(clippy::too_many_arguments)]
    fn new(
        py: Python<'_>,
        root: String,
        app: String,
        program: &Bound<'_, PyDict>,
        tools: Option<&Bound<'_, PyDict>>,
        tool_error: Option<Py<PyAny>>,
        importer: Option<Py<PyAny>>,
        pid: Option<i64>,
        busy: Option<Py<PyAny>>,
        max_per_tick: usize,
        heartbeat_s: Option<f64>,
    ) -> PyResult<PyListener> {
        check_app(&app)?;
        if tools.is_some() && tool_error.is_none() {
            return Err(PyTypeError::new_err("Listener: tools need tool_error, the exception their handlers raise"));
        }
        let names = tools.map(|t| t.keys().iter().map(|k| k.extract::<String>()).collect::<PyResult<Vec<_>>>()).transpose()?;
        let serves = Serves { tools: names, packages: importer.is_some() };
        let pid = pid.unwrap_or_else(|| i64::from(std::process::id()));
        let inner = listener::Listener::serving(Path::new(&root), &app, from_py(program.as_any())?, serves, pid)
            .map_err(PyValueError::new_err)?;
        inner.set_max_per_tick(max_per_tick);
        inner.set_heartbeat_s(heartbeat_s);
        let tools = tools.map_or_else(|| Ok(PyDict::new(py)), |t| t.copy())?.unbind();
        Ok(PyListener { inner, root, tools, tool_error, importer, busy: Mutex::new(busy) })
    }

    #[getter]
    fn root(&self) -> &str {
        &self.root
    }

    #[getter]
    fn app(&self) -> &str {
        self.inner.app()
    }

    #[getter]
    fn pid(&self) -> i64 {
        self.inner.pid()
    }

    #[getter]
    fn busy(&self, py: Python<'_>) -> Option<Py<PyAny>> {
        self.busy.lock().unwrap_or_else(|e| e.into_inner()).as_ref().map(|b| b.clone_ref(py))
    }

    #[setter]
    fn set_busy(&self, busy: Option<Py<PyAny>>) {
        *self.busy.lock().unwrap_or_else(|e| e.into_inner()) = busy;
    }

    #[getter]
    fn max_per_tick(&self) -> usize {
        self.inner.max_per_tick()
    }

    #[setter]
    fn set_max_per_tick(&self, n: usize) {
        self.inner.set_max_per_tick(n);
    }

    /// Write the presence, after making the inbox (M4, M6) and removing what crashes left behind (M14).
    #[pyo3(signature = (now=None))]
    fn start(&self, now: Option<f64>) -> PyResult<()> {
        self.inner.start(now.unwrap_or_else(M::now)).map_err(raised)
    }

    /// Remove the presence and the inbox, when empty.
    fn stop(&self) {
        self.inner.stop();
    }

    /// Refresh the presence when due and answer up to `max_per_tick` requests, tool calls first. Returns how many.
    #[pyo3(signature = (now=None))]
    fn tick(&self, py: Python<'_>, now: Option<f64>) -> PyResult<usize> {
        let now = now.unwrap_or_else(M::now);
        let busy_fn = self.busy(py);
        let stopped: RefCell<Option<PyErr>> = RefCell::new(None);
        let stop = |e: PyErr| {
            *stopped.borrow_mut() = Some(e);
            Aborted
        };
        let mut busy = || -> Result<Busy, Aborted> {
            let Some(f) = &busy_fn else {
                return Ok(Busy::Free);
            };
            f.bind(py).call0().and_then(|state| busy_state(&state)).map_err(stop)
        };
        let mut run = |call: &listener::Call<'_>| -> Result<Outcome, Aborted> { self.run(py, call).map_err(stop) };
        let mut import = |request: &Value| -> Result<Imported, Aborted> { self.import(py, request).map_err(stop) };
        match self.inner.tick_all(now, &mut busy, &mut run, &mut import) {
            Ok(n) => Ok(n),
            Err(Stop::Mailbox(e)) => Err(raised(e)),
            Err(Stop::Aborted) => Err(stopped.take().unwrap_or_else(|| PyRuntimeError::new_err("the tick stopped"))),
        }
    }
}

/// `Type: message` of an Exception, for the reply: a handler's own failure goes back to the caller, not up into the host
/// program. One that is not an Exception (KeyboardInterrupt) is given back.
fn failure(py: Python<'_>, err: PyErr) -> PyResult<String> {
    if !err.is_instance_of::<PyException>(py) {
        return Err(err);
    }
    let name = err.get_type(py).name()?.to_string();
    Ok(format!("{name}: {}", err.value(py).str()?.to_str()?))
}

impl PyListener {
    /// Run the handler of `call` (the listener has checked that it has one). An exception that is not an Exception
    /// stops the tick: no reply, the request is released, and `tick` raises it.
    fn run(&self, py: Python<'_>, call: &listener::Call<'_>) -> PyResult<Outcome> {
        let Some(handler) = self.tools.bind(py).get_item(call.tool)? else {
            return Ok(Outcome::Error("unknown_tool".into(), format!("unknown tool {}", text::quote(call.tool))));
        };
        let py_call = PyCall {
            root: self.root.clone(),
            id: call.id.to_string(),
            tool: call.tool.to_string(),
            arguments: to_py(py, call.arguments)?.unbind(),
            stop_file: path_text(&call.stop_file()),
            results: M::results_dir(call.root, call.id),
        };
        match handler.call1((Py::new(py, py_call)?,)) {
            Ok(result) => Ok(match from_py(&result) {
                Ok(content) => Outcome::Content(content),
                Err(e) => Outcome::Error("internal".into(), format!("the tool returned an invalid result: {e}")),
            }),
            Err(err) if self.tool_error.as_ref().is_some_and(|t| err.is_instance(py, t.bind(py))) => {
                let value = err.value(py);
                let code = value.getattr("code")?.str()?.to_str()?.to_owned();
                let message = value.getattr("message")?.str()?.to_str()?.to_owned();
                Ok(Outcome::Error(code, message))
            }
            Err(err) => Ok(Outcome::Error("failed".into(), failure(py, err)?)),
        }
    }

    /// Bring in the package of `request` through the importer (M18); `run` has the exceptions.
    fn import(&self, py: Python<'_>, request: &Value) -> PyResult<Imported> {
        let Some(importer) = &self.importer else {
            return Ok((Outcome::line(false, "this program takes no packages"), Vec::new()));
        };
        let done = importer.bind(py).call1((to_py(py, request)?,)).and_then(|r| r.extract::<(bool, String, Vec<String>)>());
        Ok(match done {
            Ok((ok, message, warnings)) => (Outcome::line(ok, &message), warnings),
            Err(err) => (Outcome::line(false, &failure(py, err)?), Vec::new()),
        })
    }
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "mailbox")?;
    m.add("__doc__", "The mailbox of spec/MAILBOX.md: the program's end, and the sending side of package transfers.")?;
    m.add("FORMAT", records::FORMAT)?;
    m.add("VERSION", records::VERSION)?;
    m.add("ENV", M::ENV)?;
    m.add("ENVS", PyTuple::new(py, M::ENVS)?)?;
    m.add("CLAIM_WAIT_S", M::CLAIM_WAIT_S)?;
    m.add("MailboxError", py.get_type::<MailboxError>())?;
    m.add_class::<PyListener>()?;
    m.add_function(wrap_pyfunction!(default_root, &m)?)?;
    m.add_function(wrap_pyfunction!(read_message, &m)?)?;
    m.add_function(wrap_pyfunction!(listeners, &m)?)?;
    m.add_function(wrap_pyfunction!(other_versions, &m)?)?;
    m.add_function(wrap_pyfunction!(inbox_path, &m)?)?;
    m.add_function(wrap_pyfunction!(request_path, &m)?)?;
    m.add_function(wrap_pyfunction!(send_request, &m)?)?;
    m.add_function(wrap_pyfunction!(pending, &m)?)?;
    m.add_function(wrap_pyfunction!(is_claimed, &m)?)?;
    m.add_function(wrap_pyfunction!(set_aside, &m)?)?;
    m.add_function(wrap_pyfunction!(forget_unsent, &m)?)?;
    m.add_function(wrap_pyfunction!(read_reply, &m)?)?;
    m.add_function(wrap_pyfunction!(reply_text, &m)?)?;
    Ok(m)
}
