// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.mailbox` (plan item 29.3): the mailbox of one-click send (format/SPEC.md "Mailbox"). The rules are the
//! crate's (`dbb_format::mailbox`, which shares the Daz Studio plugin's); this layer turns the arguments as the Python
//! module did (`dict(sender)`, `int(pid)`, `str(message)`, ...) and checks them in its order.

use crate::value::{to_py, to_value};
use crate::{Given, MailboxError, Raised, err, items, num, ok, type_name};
use dbb_format::mailbox as M;
use dbb_format::value::Value;
use pyo3::exceptions::{PyAttributeError, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyInt, PyList, PyTuple};
use std::ffi::OsString;
use std::time::{Duration, Instant};

/// `os.fspath(o)`, a str
fn fspath(o: &Bound<'_, PyAny>) -> PyResult<String> {
    o.py().import("os")?.call_method1("fspath", (o,))?.extract()
}

/// An app ("blender" or "daz"), else the ValueError the Python module raised
fn app(o: &Bound<'_, PyAny>) -> PyResult<String> {
    match o.extract::<String>() {
        Ok(s) if M::APPS.contains(&s.as_str()) => Ok(s),
        _ => Err(err(o.py(), M::app_error(&o.repr()?.to_string()))),
    }
}

/// A request id, a str (`request_id + ".json"`)
fn request_id(o: &Bound<'_, PyAny>) -> PyResult<String> {
    o.extract::<String>().map_err(|_| {
        PyTypeError::new_err(format!("unsupported operand type(s) for +: '{}' and 'str'", type_name(o)))
    })
}

/// A path the Python module called `.endswith` on: a str
fn str_path(o: &Bound<'_, PyAny>) -> PyResult<String> {
    o.extract::<String>()
        .map_err(|_| PyAttributeError::new_err(format!("'{}' object has no attribute 'endswith'", type_name(o))))
}

/// `int(o)`
fn int(o: &Bound<'_, PyAny>) -> PyResult<i64> {
    o.py().get_type::<PyInt>().call1((o,))?.extract()
}

/// `dict(o)`
fn dict<'py>(o: &Bound<'py, PyAny>) -> PyResult<Value> {
    to_value(&o.py().get_type::<PyDict>().call1((o,))?)
}

/// A number as f64
fn f64_of(o: &Bound<'_, PyAny>) -> PyResult<f64> {
    Ok(num(o)?.f())
}

fn pid_or_mine(pid: Option<&Bound<'_, PyAny>>) -> PyResult<i64> {
    match pid {
        Some(p) if !p.is_none() => int(p),
        _ => Ok(i64::from(std::process::id())),
    }
}

/// `$DBB_MAILBOX` from `environ` (default `os.environ`), else `<system temp>/DazBlenderBridge/mailbox`, the folder
/// Daz Studio's side uses too.
#[pyfunction]
#[pyo3(signature = (environ = None))]
fn default_root(py: Python<'_>, environ: Option<&Bound<'_, PyAny>>) -> PyResult<String> {
    let environ = match environ {
        Some(e) if !e.is_none() => e.clone(),
        _ => py.import("os")?.getattr("environ")?,
    };
    let env = environ.call_method1("get", (M::ENV,))?;
    let env = if env.is_truthy()? { Some(OsString::from(fspath(&env)?)) } else { None };
    Ok(M::default_root(env))
}

/// UTC time `t` (seconds since the epoch, default now) as ISO 8601 with milliseconds and Z.
#[pyfunction]
#[pyo3(signature = (t = None))]
fn utc(py: Python<'_>, t: Option<&Bound<'_, PyAny>>) -> PyResult<String> {
    let t = match t {
        // datetime.fromtimestamp's TypeError for what is not a number
        Some(t) if !t.is_none() => Some(f64_of(t).map_err(|_| {
            PyTypeError::new_err(format!("'{}' object cannot be interpreted as an integer", type_name(t)))
        })?),
        _ => None,
    };
    ok(py, M::utc(t))
}

/// Seconds since the epoch of a UTC time written by `utc()` or JavaScript's `toISOString()`.
#[pyfunction]
fn parse_utc(py: Python<'_>, text: &str) -> PyResult<f64> {
    ok(py, M::parse_utc(text))
}

#[pyfunction]
fn new_id(app: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(M::new_id(&app.str()?.to_string()))
}

/// Read and validate a mailbox message (unknown fields allowed).
#[pyfunction]
fn read_message<'py>(py: Python<'py>, path: &Bound<'py, PyAny>, record: &str) -> PyResult<Bound<'py, PyAny>> {
    let message = ok(py, M::read_message(&fspath(path)?, record))?;
    to_py(py, &message, None)
}

// ---------------------------------------------------------------- presence

#[pyfunction]
fn presence_path(py: Python<'_>, root: &Bound<'_, PyAny>, app: &Bound<'_, PyAny>, pid: &Bound<'_, PyAny>)
-> PyResult<String> {
    let app = self::app(app)?;
    let pid = int(pid)?;
    ok(py, M::presence_path(&fspath(root)?, &app, pid))
}

/// Write (or refresh) this program's presence. Returns the message.
#[pyfunction]
#[pyo3(
    signature = (root, app, program, pid = None, started = None, actions = Given(None)),
    text_signature = "(root, app, program, pid=None, started=None, actions=('import_package',))"
)]
fn write_presence<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    app: &Bound<'py, PyAny>,
    program: &Bound<'py, PyAny>,
    pid: Option<&Bound<'py, PyAny>>,
    started: Option<&Bound<'py, PyAny>>,
    actions: Given<'py>,
) -> PyResult<Bound<'py, PyAny>> {
    let pid = pid_or_mine(pid)?;
    let program = dict(program)?;
    let started = match started {
        Some(s) if s.is_truthy()? => Some(to_value(s)?),
        _ => None,
    };
    let actions = match actions.0 {
        None => M::default_actions(),
        Some(a) => to_value(&py.get_type::<PyList>().call1((a,))?)?,
    };
    let app = self::app(app)?;
    let message = ok(py, M::write_presence(&fspath(root)?, &app, program, pid, started, actions))?;
    to_py(py, &message, None)
}

#[pyfunction]
#[pyo3(signature = (root, app, pid = None))]
fn remove_presence(py: Python<'_>, root: &Bound<'_, PyAny>, app: &Bound<'_, PyAny>, pid: Option<&Bound<'_, PyAny>>)
-> PyResult<bool> {
    let app = self::app(app)?;
    let pid = pid_or_mine(pid)?;
    ok(py, M::remove_presence(&fspath(root)?, &app, pid))
}

/// Fresh presences of `app` that handle import_package. Stale ones are removed when `clean`.
#[pyfunction]
#[pyo3(signature = (root, app, now = None, stale_s = M::STALE_S, clean = Given(None)),
       text_signature = "(root, app, now=None, stale_s=20.0, clean=True)")]
fn listeners<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    app: &Bound<'py, PyAny>,
    now: Option<f64>,
    stale_s: f64,
    clean: Given<'py>,
) -> PyResult<Bound<'py, PyList>> {
    let app = self::app(app)?;
    let root = fspath(root)?;
    let clean = match clean.0 {
        None => true,
        Some(c) => c.is_truthy()?,
    };
    let found = ok(py, M::listeners(&root, &app, now.unwrap_or_else(M::now), stale_s, clean))?;
    PyList::new(py, found.iter().map(|m| to_py(py, m, None)).collect::<PyResult<Vec<_>>>()?)
}

/// The plugin versions of the presences `found` (from listeners()) that differ from `mine`, sorted. Both sides of one
/// release share a version: anything here means the two sides come from different releases.
#[pyfunction]
fn other_versions(py: Python<'_>, found: &Bound<'_, PyAny>, mine: &Bound<'_, PyAny>) -> PyResult<Vec<String>> {
    let found = items(found)?.iter().map(to_value).collect::<PyResult<Vec<_>>>()?;
    ok(py, M::other_versions(&found, &to_value(mine)?))
}

// ---------------------------------------------------------------- requests and replies

#[pyfunction]
fn inbox_path(py: Python<'_>, root: &Bound<'_, PyAny>, to: &Bound<'_, PyAny>) -> PyResult<String> {
    let to = app(to)?;
    ok(py, M::inbox_path(&fspath(root)?, &to))
}

#[pyfunction]
fn request_path(py: Python<'_>, root: &Bound<'_, PyAny>, to: &Bound<'_, PyAny>, request_id: &Bound<'_, PyAny>)
-> PyResult<String> {
    let to = app(to)?;
    let id = self::request_id(request_id)?;
    ok(py, M::request_path(&fspath(root)?, &to, &id))
}

#[pyfunction]
fn reply_path(root: &Bound<'_, PyAny>, request_id: &Bound<'_, PyAny>) -> PyResult<String> {
    let id = self::request_id(request_id)?;
    Ok(M::reply_path(&fspath(root)?, &id))
}

/// `<inbox>/<id>.claim` for the request `<inbox>/<id>.json`.
#[pyfunction]
fn marker_path(request_file: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(M::marker_path(&str_path(request_file)?))
}

/// The id given, else the sending app's from `sender` ("Blender" sends as "blender", anything else as "daz")
fn sender_app(app: Option<&Bound<'_, PyAny>>, sender: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Some(a) = app
        && a.is_truthy()?
    {
        return Ok(a.str()?.to_string());
    }
    let named = sender.call_method1("get", ("app",))?;
    Ok(if named.eq("Blender")? { "blender" } else { "daz" }.into())
}

/// `dict(options or {})`
fn options_of(options: Option<&Bound<'_, PyAny>>) -> PyResult<Value> {
    match options {
        Some(o) if o.is_truthy()? => dict(o),
        _ => Ok(Value::Dict(Default::default())),
    }
}

#[pyfunction]
#[pyo3(signature = (manifest, sender, options = None, action = Given(None), app = None),
       text_signature = "(manifest, sender, options=None, action='import_package', app=None)")]
fn new_request<'py>(
    py: Python<'py>,
    manifest: &Bound<'py, PyAny>,
    sender: &Bound<'py, PyAny>,
    options: Option<&Bound<'py, PyAny>>,
    action: Given<'py>,
    app: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let manifest = fspath(manifest)?;
    let app = sender_app(app, sender)?;
    let sender = dict(sender)?;
    let action = match action.0 {
        None => Value::str("import_package"),
        Some(a) => to_value(&a)?,
    };
    let options = options_of(options)?;
    let request = ok(py, M::new_request(&manifest, sender, options, action, &app))?;
    to_py(py, &request, None)
}

/// Write a request for `to` ("blender" or "daz") about the package whose manifest (or folder) is `manifest`.
#[pyfunction]
#[pyo3(signature = (root, to, manifest, sender, options = None))]
fn send_request<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    to: &Bound<'py, PyAny>,
    manifest: &Bound<'py, PyAny>,
    sender: &Bound<'py, PyAny>,
    options: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let manifest = fspath(manifest)?;
    let sending = sender_app(None, sender)?;
    let sender = dict(sender)?;
    let options = options_of(options)?;
    let to = app(to)?;
    let request = ok(py, M::send_request(&fspath(root)?, &to, &manifest, sender, options, &sending))?;
    to_py(py, &request, None)
}

/// Paths of unclaimed requests (no marker) in `inbox` ("blender" or "daz") not older than `max_age_s`, oldest first
/// (file time, then name).
#[pyfunction]
#[pyo3(signature = (root, inbox, now = None, max_age_s = M::MAX_AGE_S, newest_first = Given(None)),
       text_signature = "(root, inbox, now=None, max_age_s=86400.0, newest_first=False)")]
fn pending(
    py: Python<'_>,
    root: &Bound<'_, PyAny>,
    inbox: &Bound<'_, PyAny>,
    now: Option<f64>,
    max_age_s: f64,
    newest_first: Given<'_>,
) -> PyResult<Vec<String>> {
    let inbox = app(inbox)?;
    let root = fspath(root)?;
    let newest_first = match newest_first.0 {
        None => false,
        Some(n) => n.is_truthy()?,
    };
    ok(py, M::pending(&root, &inbox, now.unwrap_or_else(M::now), max_age_s, newest_first))
}

/// Claim the request `<inbox>/<id>.json` by creating its marker: returns `path` when this receiver now owns it, None
/// when another receiver or a withdrawing sender was first, or the request is gone. The request stays in place until
/// `finish()`.
#[pyfunction]
fn claim<'py>(path: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyAny>>> {
    Ok(M::claim(&str_path(path)?).then(|| path.clone()))
}

/// The request a receiver claimed. Raises MailboxError when it is not a valid request.
#[pyfunction]
fn read_claimed<'py>(py: Python<'py>, path: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let request = ok(py, M::read_claimed(&fspath(path)?))?;
    to_py(py, &request, None)
}

#[pyfunction]
fn request_id_of(path: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(M::request_id_of(&fspath(path)?))
}

/// After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again).
#[pyfunction]
fn finish(path: &Bound<'_, PyAny>) -> PyResult<()> {
    M::finish(&str_path(path)?);
    Ok(())
}

/// Remove an unclaimed request: True when it was removed, False when a receiver had claimed it (its reply may still
/// come). The sender takes the marker a receiver claims with, so exactly one of them wins.
#[pyfunction]
fn withdraw(py: Python<'_>, root: &Bound<'_, PyAny>, to: &Bound<'_, PyAny>, request_id: &Bound<'_, PyAny>)
-> PyResult<bool> {
    let to = app(to)?;
    let id = self::request_id(request_id)?;
    ok(py, M::withdraw(&fspath(root)?, &to, &id))
}

/// True while a receiver holds the request's marker, and once the request is gone (handled or withdrawn).
#[pyfunction]
fn is_claimed(py: Python<'_>, root: &Bound<'_, PyAny>, to: &Bound<'_, PyAny>, request_id: &Bound<'_, PyAny>)
-> PyResult<bool> {
    let to = app(to)?;
    let id = self::request_id(request_id)?;
    ok(py, M::is_claimed(&fspath(root)?, &to, &id))
}

#[pyfunction]
#[pyo3(signature = (root, request_id, sender, ok, message, warnings = Given(None), seconds = Given(None)),
       text_signature = "(root, request_id, sender, ok, message, warnings=(), seconds=0.0)")]
#[allow(clippy::too_many_arguments)]
fn write_reply<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    request_id: &Bound<'py, PyAny>,
    sender: &Bound<'py, PyAny>,
    ok: &Bound<'py, PyAny>,
    message: &Bound<'py, PyAny>,
    warnings: Given<'py>,
    seconds: Given<'py>,
) -> PyResult<Bound<'py, PyAny>> {
    let sender = dict(sender)?;
    let done = ok.is_truthy()?;
    let message = message.str()?.to_string();
    let warnings = match warnings.0 {
        None => Vec::new(),
        Some(w) => items(&w)?.iter().map(|x| Ok(x.str()?.to_string())).collect::<PyResult<Vec<_>>>()?,
    };
    let seconds = match seconds.0 {
        None => 0.0,
        Some(s) => crate::float(&s)?,
    };
    let id = self::request_id(request_id)?;
    let reply = crate::ok(py, M::write_reply(&fspath(root)?, &id, sender, done, &message, &warnings, seconds))?;
    to_py(py, &reply, None)
}

/// The reply to `request_id`, or None when there is none yet. Removed after reading when `remove`.
#[pyfunction]
#[pyo3(signature = (root, request_id, remove = Given(None)), text_signature = "(root, request_id, remove=True)")]
fn read_reply<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    request_id: &Bound<'py, PyAny>,
    remove: Given<'py>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let id = self::request_id(request_id)?;
    let remove = match remove.0 {
        None => true,
        Some(r) => r.is_truthy()?,
    };
    match ok(py, M::read_reply(&fspath(root)?, &id, remove))? {
        Some(reply) => Ok(Some(to_py(py, &reply, None)?)),
        None => Ok(None),
    }
}

/// `time.sleep(seconds)` without holding the GIL
fn sleep_for(py: Python<'_>, seconds: f64) -> PyResult<()> {
    if seconds.is_nan() {
        return Err(PyValueError::new_err("Invalid value NaN (not a number)"));
    }
    if seconds < 0.0 {
        return Err(PyValueError::new_err("sleep length must be non-negative"));
    }
    let d = Duration::try_from_secs_f64(seconds)
        .map_err(|e| pyo3::exceptions::PyOverflowError::new_err(e.to_string()))?;
    py.detach(|| std::thread::sleep(d));
    Ok(())
}

/// Wait for a request's fate. Returns ("replied", reply), ("withdrawn", None) when nobody claimed it within
/// `claim_timeout` (it is removed), or ("no_reply", None) when it was claimed but no reply came in `reply_timeout`.
/// `clock` (default: a monotonic clock) gives seconds, `sleep(poll)` (default: time.sleep) pauses between looks.
#[pyfunction]
#[pyo3(signature = (root, to, request_id, claim_timeout = M::CLAIM_WAIT_S, reply_timeout = 300.0, poll = Given(None),
                    clock = None, sleep = None),
       text_signature = "(root, to, request_id, claim_timeout=10.0, reply_timeout=300.0, poll=0.1, clock=None, \
                         sleep=None)")]
#[allow(clippy::too_many_arguments)]
fn wait<'py>(
    py: Python<'py>,
    root: &Bound<'py, PyAny>,
    to: &Bound<'py, PyAny>,
    request_id: &Bound<'py, PyAny>,
    claim_timeout: f64,
    reply_timeout: f64,
    poll: Given<'py>,
    clock: Option<&Bound<'py, PyAny>>,
    sleep: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyTuple>> {
    let to = app(to)?;
    let id = self::request_id(request_id)?;
    let root = fspath(root)?;
    let poll = poll.0.unwrap_or_else(|| pyo3::types::PyFloat::new(py, 0.1).into_any());
    let raised = Raised::default();
    let started = Instant::now();
    let mut clock_fn = || -> dbb_format::Result<f64> {
        match clock.filter(|c| !c.is_none()) {
            None => Ok(started.elapsed().as_secs_f64()),
            Some(c) => c.call0().and_then(|t| f64_of(&t)).map_err(|e| raised.keep(e)),
        }
    };
    let mut sleep_fn = || -> dbb_format::Result<()> {
        let r = match sleep.filter(|s| !s.is_none()) {
            None => f64_of(&poll).and_then(|s| sleep_for(py, s)),
            Some(s) => s.call1((&poll,)).map(|_| ()),
        };
        r.map_err(|e| raised.keep(e))
    };
    let fate = M::wait(&root, &to, &id, claim_timeout, reply_timeout, &mut clock_fn, &mut sleep_fn)
        .map_err(|e| raised.err(py, e))?;
    let (state, reply) = match fate {
        M::Fate::Replied(reply) => ("replied", to_py(py, &reply, None)?),
        M::Fate::Withdrawn => ("withdrawn", py.None().into_bound(py)),
        M::Fate::NoReply => ("no_reply", py.None().into_bound(py)),
    };
    PyTuple::new(py, [state.into_pyobject(py)?.into_any(), reply])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "mailbox")?;
    m.add(
        "__doc__",
        "The mailbox of one-click send (format/SPEC.md \"Mailbox\").\n\n\
         A sender writes a MailboxRequest into the receiver's inbox; the receiver claims it by creating the empty \
         marker `<id>.claim` next to it with exclusive creation (exactly one creator wins, a sender withdrawing it \
         included: a rename or a delete is not exclusive on Windows), brings the package in, writes a MailboxReply and \
         then removes the request and its marker. Listening programs keep a MailboxPresence fresh. Every function \
         takes the mailbox folder (`root`) so tests can use their own; `default_root()` is the shared one.\n",
    )?;
    m.add("FORMAT", M::FORMAT)?;
    m.add("VERSION", M::VERSION)?;
    m.add("APPS", PyTuple::new(py, M::APPS)?)?;
    let inboxes = PyDict::new(py);
    for (app, inbox) in M::INBOXES {
        inboxes.set_item(app, inbox)?;
    }
    m.add("INBOXES", inboxes)?;
    m.add("ACTIONS", PyTuple::new(py, M::ACTIONS)?)?;
    m.add("REFRESH_S", M::REFRESH_S)?;
    m.add("STALE_S", M::STALE_S)?;
    m.add("CLAIM_WAIT_S", M::CLAIM_WAIT_S)?;
    m.add("MAX_AGE_S", M::MAX_AGE_S)?;
    m.add("CLAIM", M::CLAIM)?;
    m.add("ENV", M::ENV)?;
    m.add("MailboxError", py.get_type::<MailboxError>())?;
    m.add_function(wrap_pyfunction!(default_root, &m)?)?;
    m.add_function(wrap_pyfunction!(utc, &m)?)?;
    m.add_function(wrap_pyfunction!(parse_utc, &m)?)?;
    m.add_function(wrap_pyfunction!(new_id, &m)?)?;
    m.add_function(wrap_pyfunction!(read_message, &m)?)?;
    m.add_function(wrap_pyfunction!(presence_path, &m)?)?;
    m.add_function(wrap_pyfunction!(write_presence, &m)?)?;
    m.add_function(wrap_pyfunction!(remove_presence, &m)?)?;
    m.add_function(wrap_pyfunction!(listeners, &m)?)?;
    m.add_function(wrap_pyfunction!(other_versions, &m)?)?;
    m.add_function(wrap_pyfunction!(inbox_path, &m)?)?;
    m.add_function(wrap_pyfunction!(request_path, &m)?)?;
    m.add_function(wrap_pyfunction!(reply_path, &m)?)?;
    m.add_function(wrap_pyfunction!(marker_path, &m)?)?;
    m.add_function(wrap_pyfunction!(new_request, &m)?)?;
    m.add_function(wrap_pyfunction!(send_request, &m)?)?;
    m.add_function(wrap_pyfunction!(pending, &m)?)?;
    m.add_function(wrap_pyfunction!(claim, &m)?)?;
    m.add_function(wrap_pyfunction!(read_claimed, &m)?)?;
    m.add_function(wrap_pyfunction!(request_id_of, &m)?)?;
    m.add_function(wrap_pyfunction!(finish, &m)?)?;
    m.add_function(wrap_pyfunction!(withdraw, &m)?)?;
    m.add_function(wrap_pyfunction!(is_claimed, &m)?)?;
    m.add_function(wrap_pyfunction!(write_reply, &m)?)?;
    m.add_function(wrap_pyfunction!(read_reply, &m)?)?;
    m.add_function(wrap_pyfunction!(wait, &m)?)?;
    Ok(m)
}
