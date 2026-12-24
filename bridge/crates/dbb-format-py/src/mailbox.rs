// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.mailbox` (root plan item 69): the package transfers of the mailbox (spec/MAILBOX.md, `import_package`)
//! for the Blender extension's one-click send and for the tests. The rules are the shared crate's (`crates/mailbox`);
//! a record goes across as the dict `json.loads` makes of it.

use crate::MailboxError;
use dazblender_mailbox::listener::{Busy, Listener, Serves, Taken};
use dazblender_mailbox::mailbox::{self as M, Outcome};
use dazblender_mailbox::{records, text};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyTuple};
use serde_json::{Value, json};
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

/// The part of this listener's presence's name (M6): DazBlenderMCP's extension listens in the same Blender.
const PART: &str = "packages";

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

fn from_py(o: &Bound<'_, PyAny>) -> PyResult<Value> {
    let text: String = o.py().import("json")?.call_method1("dumps", (o,))?.extract()?;
    serde_json::from_str(&text).map_err(|e| PyValueError::new_err(e.to_string()))
}

fn to_py<'py>(py: Python<'py>, value: &Value) -> PyResult<Bound<'py, PyAny>> {
    py.import("json")?.call_method1("loads", (value.to_string(),))
}

fn all_to_py<'py>(py: Python<'py>, values: &[Value]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, values.iter().map(|v| to_py(py, v)).collect::<PyResult<Vec<_>>>()?)
}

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

// ---------------------------------------------------------------- the sender's side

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

// ---------------------------------------------------------------- the receiver's side

/// A program's end for packages: `start()`, then `refresh()` and `next()` from the program's main loop, `finish()`
/// after each request, `stop()` at the end.
#[pyclass(frozen, module = "dbb_format.mailbox")]
struct PackageListener {
    inner: Listener,
    taken: Mutex<Option<Taken>>,
}

#[pymethods]
impl PackageListener {
    #[new]
    #[pyo3(signature = (root, app, program, pid = None))]
    fn new(root: PathBuf, app: &str, program: &Bound<'_, PyAny>, pid: Option<i64>) -> PyResult<PackageListener> {
        check_app(app)?;
        let serves = Serves { packages: true, part: Some(PART.into()), ..Serves::default() };
        let pid = pid.unwrap_or_else(|| i64::from(std::process::id()));
        let inner = Listener::serving(&root, app, from_py(program)?, serves, pid).map_err(PyValueError::new_err)?;
        Ok(PackageListener { inner, taken: Mutex::new(None) })
    }

    /// Write the presence, after removing what crashes left behind (M6, M14).
    fn start(&self) -> PyResult<()> {
        self.inner.start(M::now()).map_err(raised)
    }

    /// Write the presence again when it is due (M6).
    fn refresh(&self) -> PyResult<()> {
        self.inner.refresh(M::now(), Busy::Free).map(|_| ()).map_err(raised)
    }

    /// Claim the oldest request and return it, or None; the ones that cannot be read are answered here (M11).
    fn next<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyAny>>> {
        let mut taken = self.taken.lock().unwrap_or_else(|e| e.into_inner());
        if taken.is_some() {
            return Err(PyValueError::new_err("the last request is not finished"));
        }
        *taken = self.inner.next();
        taken.as_ref().map(|t| to_py(py, &t.request)).transpose()
    }

    /// Answer the request `next()` returned with a line for the user, then remove it (M11, M18).
    #[pyo3(signature = (ok, message, warnings = Vec::new()), text_signature = "($self, ok, message, warnings=())")]
    fn finish(&self, ok: bool, message: &str, warnings: Vec<String>) -> PyResult<()> {
        let taken = self.taken.lock().unwrap_or_else(|e| e.into_inner()).take();
        let taken = taken.ok_or_else(|| PyValueError::new_err("no request to finish"))?;
        self.inner.finish(&taken, Some(&Outcome::line(ok, message)), &warnings).map_err(raised)
    }

    /// Remove the presence.
    fn stop(&self) {
        self.inner.stop();
    }
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "mailbox")?;
    m.add("__doc__", "One-click send between Daz Studio and Blender: the package transfers of spec/MAILBOX.md.")?;
    m.add("FORMAT", records::FORMAT)?;
    m.add("VERSION", records::VERSION)?;
    m.add("ENV", M::ENV)?;
    m.add("ENVS", PyTuple::new(py, M::ENVS)?)?;
    m.add("REFRESH_S", M::REFRESH_S)?;
    m.add("STALE_S", M::STALE_S)?;
    m.add("CLAIM_WAIT_S", M::CLAIM_WAIT_S)?;
    m.add("MailboxError", py.get_type::<MailboxError>())?;
    m.add_class::<PackageListener>()?;
    m.add_function(wrap_pyfunction!(default_root, &m)?)?;
    m.add_function(wrap_pyfunction!(read_message, &m)?)?;
    m.add_function(wrap_pyfunction!(listeners, &m)?)?;
    m.add_function(wrap_pyfunction!(other_versions, &m)?)?;
    m.add_function(wrap_pyfunction!(inbox_path, &m)?)?;
    m.add_function(wrap_pyfunction!(request_path, &m)?)?;
    m.add_function(wrap_pyfunction!(send_request, &m)?)?;
    m.add_function(wrap_pyfunction!(pending, &m)?)?;
    m.add_function(wrap_pyfunction!(is_claimed, &m)?)?;
    m.add_function(wrap_pyfunction!(read_reply, &m)?)?;
    m.add_function(wrap_pyfunction!(reply_text, &m)?)?;
    Ok(m)
}
