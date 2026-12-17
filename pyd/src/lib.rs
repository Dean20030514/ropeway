// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `mailbox.pyd`, the Blender extension's mailbox module (plan item 42): the mailbox crate (`mailbox/`, which
//! dbmcp.exe uses too) for Python 3.13 and later. Replaces the Python `src/dbmcp/mailbox.py` and `records.py` with
//! the same names for what the extension and the tests call: `Listener` for a program's end, and the server's
//! functions the tests use.
//!
//! Only `str`, `bytes`, numbers, `None`, `bool`, `list`, `tuple` and `dict` cross into Rust (as JSON values); a tool's
//! `call` and the results come back as plain Python objects. `ToolError`, `text()` and `image()` stay in
//! `dbmcp/__init__.py`, so that the extension's tool modules import without this module.

use dbmcp_mailbox::listener::{self, Aborted, Busy, Outcome, Stop};
use dbmcp_mailbox::mailbox::{self, Fate};
use pyo3::exceptions::{PyException, PyOSError, PyRuntimeError, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};
use serde_json::{Map, Number, Value};
use std::cell::RefCell;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

pyo3::create_exception!(mailbox, MailboxError, PyException, "A message that cannot be written or read.");

/// Which build this module is: set by `cargo xtask` when it builds the module for the extension, which writes the
/// same text into `dbmcp/mailbox.build` (the extension refuses to listen when they differ: an update without a
/// restart of Blender, whose process keeps the old module loaded).
const BUILD: &str = match option_env!("DBMCP_MAILBOX_BUILD") {
    Some(build) => build,
    None => "dev",
};

fn mailbox_error(e: mailbox::MailboxError) -> PyErr {
    MailboxError::new_err(e.0)
}

fn check_app(app: &str) -> PyResult<()> {
    if mailbox::APPS.iter().any(|(a, _)| *a == app) {
        Ok(())
    } else {
        Err(PyValueError::new_err(format!("app must be one of ('daz', 'blender'), not {}", dbmcp_mailbox::text::quote(app))))
    }
}

fn path_text(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}

// ---------------------------------------------------------------- Python objects and JSON values

/// A Python object as a JSON value, as `json.dumps` would take it (dict keys must be text).
fn to_value(obj: &Bound<'_, PyAny>) -> PyResult<Value> {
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
            map.insert(key.to_str()?.to_owned(), to_value(&item)?);
        }
        return Ok(Value::Object(map));
    }
    if let Ok(l) = obj.cast::<PyList>() {
        return l.iter().map(|item| to_value(&item)).collect::<PyResult<_>>().map(Value::Array);
    }
    if let Ok(t) = obj.cast::<PyTuple>() {
        return t.iter().map(|item| to_value(&item)).collect::<PyResult<_>>().map(Value::Array);
    }
    Err(PyTypeError::new_err(format!("Object of type {} is not JSON serializable", obj.get_type().name()?)))
}

/// A JSON value as a Python object.
fn from_value<'py>(py: Python<'py>, value: &Value) -> PyResult<Bound<'py, PyAny>> {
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
                list.append(from_value(py, item)?)?;
            }
            list.into_any()
        }
        Value::Object(map) => {
            let dict = PyDict::new(py);
            for (key, item) in map {
                dict.set_item(key, from_value(py, item)?)?;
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
        if let (Ok(key), Ok(item)) = (key.cast::<PyString>(), to_value(&item)) {
            map.insert(key.to_str()?.to_owned(), item);
        }
    }
    Ok(Busy::Reason(Value::Object(map)))
}

// ---------------------------------------------------------------- the program's end

/// What a tool handler gets: the request's id, tool and arguments, its results folder and its stop marker (M17).
#[pyclass(frozen, name = "Call", module = "dbmcp.mailbox")]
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

/// A program's end of the mailbox: keeps its presence fresh and answers requests in its inbox.
///
/// `tools` maps a tool name to a handler `f(call) -> list of Content blocks`; a handler raises `tool_error` (the
/// extension's ToolError: `code` and `message`) for an expected failure, and any other exception becomes the error
/// "failed". `busy()` returns something true while the program cannot run tools; a dict is the presence's
/// busy_reason (M13). Call `start()`, then `tick()` from the program's main loop, and `stop()` at the end. While a
/// handler runs, a thread of ours rewrites the presence, marked busy with the reason `tool`, every `heartbeat_s`
/// (B2); it never calls into Python.
#[pyclass(frozen, name = "Listener", module = "dbmcp.mailbox")]
struct PyListener {
    inner: listener::Listener,
    root: String,
    tools: Py<PyDict>,
    tool_error: Py<PyAny>,
    busy: Mutex<Option<Py<PyAny>>>,
}

#[pymethods]
impl PyListener {
    #[new]
    #[pyo3(signature = (root, app, program, tools, *, tool_error, pid=None, busy=None, max_per_tick=1,
                        heartbeat_s=Some(mailbox::REFRESH_S)))]
    #[allow(clippy::too_many_arguments)]
    fn new(
        root: String,
        app: String,
        program: &Bound<'_, PyDict>,
        tools: &Bound<'_, PyDict>,
        tool_error: Py<PyAny>,
        pid: Option<i64>,
        busy: Option<Py<PyAny>>,
        max_per_tick: usize,
        heartbeat_s: Option<f64>,
    ) -> PyResult<PyListener> {
        check_app(&app)?;
        let names: Vec<String> = tools.keys().iter().map(|k| k.extract::<String>()).collect::<PyResult<_>>()?;
        let pid = pid.unwrap_or_else(|| i64::from(std::process::id()));
        let inner = listener::Listener::new(Path::new(&root), &app, to_value(program.as_any())?, &names, pid)
            .map_err(PyValueError::new_err)?;
        inner.set_max_per_tick(max_per_tick);
        inner.set_heartbeat_s(heartbeat_s);
        Ok(PyListener { inner, root, tools: tools.copy()?.unbind(), tool_error, busy: Mutex::new(busy) })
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

    #[getter]
    fn heartbeat_s(&self) -> Option<f64> {
        self.inner.heartbeat_s()
    }

    #[setter]
    fn set_heartbeat_s(&self, seconds: Option<f64>) {
        self.inner.set_heartbeat_s(seconds);
    }

    /// The presence it writes at time `now`.
    fn presence<'py>(&self, py: Python<'py>, now: f64) -> PyResult<Bound<'py, PyAny>> {
        from_value(py, &self.inner.presence(now))
    }

    /// Write the presence, after making the inbox (M4, M6).
    #[pyo3(signature = (now=None))]
    fn start(&self, now: Option<f64>) -> PyResult<()> {
        self.inner.start(now.unwrap_or_else(mailbox::now)).map_err(mailbox_error)
    }

    /// Remove the presence and the inbox, when empty.
    fn stop(&self) {
        self.inner.stop();
    }

    /// Unclaimed requests in this program's inbox, oldest first.
    fn pending(&self) -> Vec<String> {
        self.inner.pending().iter().map(|p| path_text(p)).collect()
    }

    /// Refresh the presence when due and answer up to `max_per_tick` requests. Returns how many.
    #[pyo3(signature = (now=None))]
    fn tick(&self, py: Python<'_>, now: Option<f64>) -> PyResult<usize> {
        let now = now.unwrap_or_else(mailbox::now);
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
        match self.inner.tick(now, &mut busy, &mut run) {
            Ok(n) => Ok(n),
            Err(Stop::Mailbox(e)) => Err(mailbox_error(e)),
            Err(Stop::Aborted) => Err(stopped.take().unwrap_or_else(|| PyRuntimeError::new_err("the tick stopped"))),
        }
    }
}

impl PyListener {
    /// Run the handler of `call` (the listener has checked that it has one). An exception that is not an Exception
    /// (KeyboardInterrupt) stops the tick: no reply, the request is released, and `tick` raises it.
    fn run(&self, py: Python<'_>, call: &listener::Call<'_>) -> PyResult<Outcome> {
        let Some(handler) = self.tools.bind(py).get_item(call.tool)? else {
            return Ok(Outcome::Error("unknown_tool".into(), format!("unknown tool {}", dbmcp_mailbox::text::quote(call.tool))));
        };
        let py_call = PyCall {
            root: self.root.clone(),
            id: call.id.to_string(),
            tool: call.tool.to_string(),
            arguments: from_value(py, call.arguments)?.unbind(),
            stop_file: path_text(&call.stop_file()),
            results: mailbox::results_dir(call.root, call.id),
        };
        match handler.call1((Py::new(py, py_call)?,)) {
            Ok(result) => Ok(match to_value(&result) {
                Ok(content) => Outcome::Content(content),
                Err(e) => Outcome::Error("internal".into(), format!("the tool returned an invalid result: {e}")),
            }),
            Err(err) if err.is_instance(py, self.tool_error.bind(py)) => {
                let value = err.value(py);
                let code = value.getattr("code")?.str()?.to_str()?.to_owned();
                let message = value.getattr("message")?.str()?.to_str()?.to_owned();
                Ok(Outcome::Error(code, message))
            }
            // a tool's own failure goes back to the caller, not up into the host program
            Err(err) if err.is_instance_of::<PyException>(py) => {
                let name = err.get_type(py).name()?.to_string();
                let text = err.value(py).str()?.to_str()?.to_owned();
                Ok(Outcome::Error("failed".into(), format!("{name}: {text}")))
            }
            Err(err) => Err(err),
        }
    }
}

// ---------------------------------------------------------------- the server's side, for the tests

/// `$DBMCP_MAILBOX` (from `environ`, default `os.environ`), else `<home>/.dazblendermcp/mailbox` (M1).
#[pyfunction]
#[pyo3(signature = (environ=None))]
fn default_root(environ: Option<&Bound<'_, PyAny>>) -> PyResult<String> {
    let root = match environ {
        Some(env) => {
            let value: Option<String> = env.call_method1("get", (mailbox::ENV,))?.extract()?;
            mailbox::root_from(value.map(Into::into))
        }
        None => mailbox::default_root(),
    };
    Ok(path_text(&root))
}

/// UTC time `t` (seconds since the epoch, default now) as ISO 8601 with milliseconds and Z.
#[pyfunction]
#[pyo3(signature = (t=None))]
fn utc(t: Option<f64>) -> String {
    mailbox::utc(t.unwrap_or_else(mailbox::now))
}

/// Seconds since the epoch of a time written by `utc()` or JavaScript's `toISOString()`.
#[pyfunction]
fn parse_utc(text: &str) -> PyResult<f64> {
    mailbox::parse_utc(text).ok_or_else(|| PyValueError::new_err(format!("not a time: {}", dbmcp_mailbox::text::quote(text))))
}

#[pyfunction]
fn presence_path(root: &str, app: &str, pid: i64) -> PyResult<String> {
    check_app(app)?;
    Ok(path_text(&mailbox::presence_path(Path::new(root), app, pid)))
}

#[pyfunction]
fn inbox_path(root: &str, app: &str, pid: i64) -> PyResult<String> {
    check_app(app)?;
    Ok(path_text(&mailbox::inbox_path(Path::new(root), app, pid)))
}

#[pyfunction]
fn request_path(root: &str, app: &str, pid: i64, request_id: &str) -> PyResult<String> {
    check_app(app)?;
    Ok(path_text(&mailbox::request_path(Path::new(root), app, pid, request_id)))
}

/// Fresh presences of `app`, oldest first. Stale or unreadable ones are removed when `clean` (M6).
#[pyfunction]
#[pyo3(signature = (root, app, now=None, clean=true))]
fn listeners<'py>(py: Python<'py>, root: &str, app: &str, now: Option<f64>, clean: bool) -> PyResult<Bound<'py, PyAny>> {
    check_app(app)?;
    let found = mailbox::listeners_at(Path::new(root), app, now.unwrap_or_else(mailbox::now), clean);
    from_value(py, &Value::Array(found))
}

#[pyfunction]
#[pyo3(signature = (root, app, pid, now=None))]
fn is_listening(root: &str, app: &str, pid: i64, now: Option<f64>) -> PyResult<bool> {
    check_app(app)?;
    let found = mailbox::listeners_at(Path::new(root), app, now.unwrap_or_else(mailbox::now), false);
    Ok(found.iter().any(|p| p["pid"].as_i64() == Some(pid)))
}

/// Write a request for the program `app`-`pid` (M8). Returns it.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn send<'py>(
    py: Python<'py>,
    root: &str,
    app: &str,
    pid: i64,
    tool: &str,
    arguments: &Bound<'py, PyAny>,
    sender: &Bound<'py, PyAny>,
    timeout_s: f64,
) -> PyResult<Bound<'py, PyAny>> {
    check_app(app)?;
    let request = mailbox::send(Path::new(root), app, pid, tool, &to_value(arguments)?, &to_value(sender)?, timeout_s)
        .map_err(mailbox_error)?;
    from_value(py, &request)
}

/// Remove an unclaimed request (M9). False when the receiver had claimed it already.
#[pyfunction]
fn withdraw(root: &str, app: &str, pid: i64, request_id: &str) -> PyResult<bool> {
    check_app(app)?;
    Ok(mailbox::withdraw(Path::new(root), app, pid, request_id))
}

#[pyfunction]
fn is_claimed(root: &str, app: &str, pid: i64, request_id: &str) -> PyResult<bool> {
    check_app(app)?;
    Ok(mailbox::is_claimed(Path::new(root), app, pid, request_id))
}

/// The reply to `request_id`, removed from the mailbox, or None when there is none yet.
#[pyfunction]
fn take_reply<'py>(py: Python<'py>, root: &str, request_id: &str) -> PyResult<Bound<'py, PyAny>> {
    match mailbox::take_reply(Path::new(root), request_id).map_err(mailbox_error)? {
        Some(reply) => from_value(py, &reply),
        None => Ok(py.None().into_bound(py)),
    }
}

/// Wait for the fate of a request sent with `send` (M9 and M10). Returns (state, reply): ("replied", reply),
/// ("unclaimed", None), ("gone", None), ("timeout", None) or ("cancelled", None).
#[pyfunction]
#[pyo3(signature = (root, app, pid, request_id, timeout_s, claim_timeout=mailbox::CLAIM_WAIT_S, cancelled=None,
                    poll=0.05))]
#[allow(clippy::too_many_arguments)]
fn wait<'py>(
    py: Python<'py>,
    root: &str,
    app: &str,
    pid: i64,
    request_id: &str,
    timeout_s: f64,
    claim_timeout: f64,
    cancelled: Option<Py<PyAny>>,
    poll: f64,
) -> PyResult<Bound<'py, PyTuple>> {
    check_app(app)?;
    let failed: Mutex<Option<PyErr>> = Mutex::new(None);
    let is_cancelled = || -> bool {
        let Some(f) = &cancelled else {
            return false;
        };
        Python::attach(|py| match f.bind(py).call0().and_then(|v| v.is_truthy()) {
            Ok(yes) => yes,
            Err(e) => {
                *failed.lock().unwrap_or_else(|e| e.into_inner()) = Some(e);
                true
            }
        })
    };
    let fate = py
        .detach(|| mailbox::wait(Path::new(root), app, pid, request_id, timeout_s, claim_timeout, &is_cancelled, poll))
        .map_err(mailbox_error)?;
    if let Some(e) = failed.into_inner().unwrap_or_else(|e| e.into_inner()) {
        return Err(e);
    }
    let (state, reply) = match fate {
        Fate::Replied(reply) => ("replied", from_value(py, &reply)?),
        Fate::Unclaimed => ("unclaimed", py.None().into_bound(py)),
        Fate::Gone => ("gone", py.None().into_bound(py)),
        Fate::Timeout => ("timeout", py.None().into_bound(py)),
        Fate::Cancelled { .. } => ("cancelled", py.None().into_bound(py)),
    };
    PyTuple::new(py, [PyString::new(py, state).into_any(), reply])
}

/// The bytes of the result file `name` of reply `request_id` (M12).
#[pyfunction]
fn read_result<'py>(py: Python<'py>, root: &str, request_id: &str, name: &str) -> PyResult<Bound<'py, PyBytes>> {
    let data = mailbox::read_result(Path::new(root), request_id, name).map_err(mailbox_error)?;
    Ok(PyBytes::new(py, &data))
}

#[pymodule]
#[pyo3(name = "mailbox")]
fn mailbox_module(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = m.py();
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add("BUILD", BUILD)?;
    let apps = PyDict::new(py);
    for (app, name) in mailbox::APPS {
        apps.set_item(app, name)?;
    }
    m.add("APPS", apps)?;
    m.add("REFRESH_S", mailbox::REFRESH_S)?;
    m.add("STALE_S", mailbox::STALE_S)?;
    m.add("CLAIM_WAIT_S", mailbox::CLAIM_WAIT_S)?;
    m.add("MailboxError", py.get_type::<MailboxError>())?;
    m.add_class::<PyListener>()?;
    m.add_class::<PyCall>()?;
    for f in [
        wrap_pyfunction!(default_root, m)?,
        wrap_pyfunction!(utc, m)?,
        wrap_pyfunction!(parse_utc, m)?,
        wrap_pyfunction!(presence_path, m)?,
        wrap_pyfunction!(inbox_path, m)?,
        wrap_pyfunction!(request_path, m)?,
        wrap_pyfunction!(listeners, m)?,
        wrap_pyfunction!(is_listening, m)?,
        wrap_pyfunction!(send, m)?,
        wrap_pyfunction!(withdraw, m)?,
        wrap_pyfunction!(is_claimed, m)?,
        wrap_pyfunction!(take_reply, m)?,
        wrap_pyfunction!(wait, m)?,
        wrap_pyfunction!(read_result, m)?,
    ] {
        m.add_function(f)?;
    }
    Ok(())
}
