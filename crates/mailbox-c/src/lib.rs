// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The Daz Studio plugins' end of the mailbox (spec/MAILBOX.md): a listener of `crates/mailbox` behind the C interface
//! declared in `include/ropeway_mailbox.h`; `qt/RopewayMailbox.h` wraps it for Qt.
//!
//! Strings in are UTF-8 (`RwStr`, not NUL-terminated; invalid UTF-8 is replaced), strings out are the library's
//! (`RwString`), given back with `rw_string_free`. Functions return 1 (done, yes), 0 (failed, no) or -1: the library
//! panicked, and the panic was caught here (one crossing `extern "C"` ends the process, Daz Studio with it). A
//! listener's panic becomes one of its notes; for the other functions `rw_take_panic` gives the message.

use dazblender_mailbox::listener::{Busy, Listener, Outcome, Serves, Taken};
use dazblender_mailbox::{mailbox, records};
use serde_json::{Value, json};
use std::borrow::Cow;
use std::cell::RefCell;
use std::panic::{self, AssertUnwindSafe};
use std::path::Path;
use std::ptr;
use std::sync::{Mutex, MutexGuard};

#[cfg(panic = "abort")]
compile_error!("the C interface catches panics: build dazblender-mailbox-c with panic = \"unwind\"");

/// A UTF-8 string the caller owns (`ptr` may be null when `len` is 0)
#[repr(C)]
#[derive(Clone, Copy)]
pub struct RwStr {
    pub ptr: *const u8,
    pub len: usize,
}

/// A UTF-8 string the library allocated: give it back with `rw_string_free`
#[repr(C)]
pub struct RwString {
    pub ptr: *mut u8,
    pub len: usize,
}

impl From<String> for RwString {
    fn from(s: String) -> Self {
        let bytes = Box::into_raw(s.into_bytes().into_boxed_slice());
        Self { ptr: bytes.cast::<u8>(), len: bytes.len() }
    }
}

/// Daz Studio's end of one mailbox folder, with the request the plugin is running
pub struct RwListener {
    listener: Listener,
    taken: Mutex<Option<Taken>>,
}

impl RwListener {
    fn taken(&self) -> MutexGuard<'_, Option<Taken>> {
        self.taken.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn finish(&self, taken: &Taken, outcome: Option<&Outcome>) -> i32 {
        match self.listener.finish(taken, outcome, &[]) {
            Ok(()) => 1,
            Err(e) => {
                self.listener.warn(e.to_string());
                0
            }
        }
    }
}

thread_local! {
    static PANIC: RefCell<Option<String>> = const { RefCell::new(None) };
}

/// Runs `f`, the body of an exported function: a panic in it is caught and its message kept for `rw_take_panic`, and
/// -1 is returned.
fn guard(f: impl FnOnce() -> i32) -> i32 {
    match panic::catch_unwind(AssertUnwindSafe(f)) {
        Ok(r) => r,
        Err(payload) => {
            let message = payload
                .downcast_ref::<&str>()
                .map(|s| (*s).to_string())
                .or_else(|| payload.downcast_ref::<String>().cloned())
                .unwrap_or_else(|| "a panic without a message".into());
            PANIC.with(|p| *p.borrow_mut() = Some(message));
            -1
        }
    }
}

/// guard() for a function of a listener: 0 for a null handle, and a panic's message becomes one of its notes
fn guard_listener(listener: *const RwListener, f: impl FnOnce(&RwListener) -> i32) -> i32 {
    // SAFETY: the handle is null or one rw_listener_start made and rw_listener_stop has not freed (the header's terms)
    let Some(listener) = (unsafe { listener.as_ref() }) else {
        return 0;
    };
    let r = guard(|| f(listener));
    if r == -1
        && let Some(message) = take_panic()
    {
        listener.listener.warn(format!("the mailbox library failed: {message}"));
    }
    r
}

fn take_panic() -> Option<String> {
    PANIC.with(|p| p.borrow_mut().take())
}

/// # Safety
/// `s.ptr` points to `s.len` readable bytes, or `s.len` is 0.
unsafe fn text<'a>(s: RwStr) -> Cow<'a, str> {
    if s.ptr.is_null() || s.len == 0 {
        return Cow::Borrowed("");
    }
    // SAFETY: the caller's terms
    String::from_utf8_lossy(unsafe { std::slice::from_raw_parts(s.ptr, s.len) })
}

/// # Safety
/// `out` is null or points to a writable RwString.
unsafe fn put(out: *mut RwString, s: String) -> i32 {
    if out.is_null() {
        return 0;
    }
    // SAFETY: the caller's terms
    unsafe { out.write(s.into()) };
    1
}

/// A busy_reason as JSON text; empty: not busy (M13)
fn busy_of(reason: &str) -> Busy {
    if reason.is_empty() {
        return Busy::Free;
    }
    match serde_json::from_str(reason) {
        Ok(value @ Value::Object(_)) => Busy::Reason(value),
        _ => Busy::Plain,
    }
}

/// Give back a string the library returned (a null `ptr` is ignored)
///
/// # Safety
/// `s` came from this library and was not given back before.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_string_free(s: RwString) -> i32 {
    guard(|| {
        if !s.ptr.is_null() {
            // SAFETY: made by From<String> with this length (the caller's terms)
            drop(unsafe { Box::from_raw(ptr::slice_from_raw_parts_mut(s.ptr, s.len)) });
        }
        1
    })
}

/// The message of the last panic caught on this thread, once: 1 and `*out` set, 0 when there is none
///
/// # Safety
/// `out` is null or points to a writable RwString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_take_panic(out: *mut RwString) -> i32 {
    guard(|| match take_panic() {
        // SAFETY: the caller's terms
        Some(message) => unsafe { put(out, message) },
        None => 0,
    })
}

/// Listen on the mailbox folder `root` (empty: the default one, M1) as this Daz Studio, process `pid`: from now on a
/// thread of the library's own keeps the presence fresh. `options` is a JSON object: `program` (Program record),
/// `tools` (the names of the tools it runs; left out: it takes no tool calls), `packages` (true: it takes packages)
/// and `part` (for a second listener in one process, M6). 1 and `*out` the handle, which `rw_listener_stop` frees;
/// 0 and `*error` when that cannot be.
///
/// # Safety
/// `root` and `options` as text() takes them; `out` and `error` are null or point to a writable value.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_start(
    root: RwStr,
    options: RwStr,
    pid: i64,
    out: *mut *mut RwListener,
    error: *mut RwString,
) -> i32 {
    guard(|| {
        if out.is_null() {
            return 0;
        }
        // SAFETY: the caller's terms
        let (root, options) = unsafe { (text(root), text(options)) };
        match start(&root, &options, pid) {
            Ok(listener) => {
                // SAFETY: the caller's terms
                unsafe { out.write(Box::into_raw(Box::new(listener))) };
                1
            }
            Err(message) => {
                // SAFETY: the caller's terms
                unsafe { put(error, message) };
                0
            }
        }
    })
}

fn start(root: &str, options: &str, pid: i64) -> Result<RwListener, String> {
    let options: Value = serde_json::from_str(options).map_err(|e| format!("the listener's options: {e}"))?;
    let names = |list: &Vec<Value>| list.iter().filter_map(|t| t.as_str().map(str::to_string)).collect();
    let serves = Serves {
        tools: options["tools"].as_array().map(names),
        packages: options["packages"] == true,
        part: options["part"].as_str().map(str::to_string),
    };
    let root = if root.is_empty() { mailbox::default_root() } else { mailbox::absolute(Path::new(root)) };
    let listener = Listener::serving(&root, "daz", options["program"].clone(), serves, pid)?;
    listener.keep().map_err(|e| e.to_string())?;
    Ok(RwListener { listener, taken: Mutex::new(None) })
}

/// Stop listening: end the thread, remove the presence and the program's own inbox when it is empty (M6), and free
/// the handle.
///
/// # Safety
/// `listener` is null or a handle from rw_listener_start not stopped before; it is not used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_stop(listener: *mut RwListener) -> i32 {
    guard(|| {
        if !listener.is_null() {
            // SAFETY: the caller's terms
            unsafe { Box::from_raw(listener) }.listener.stop();
        }
        1
    })
}

/// The mailbox folder: absolute, with "/"
///
/// # Safety
/// `listener` as guard_listener() takes it; `out` is null or points to a writable RwString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_root(listener: *const RwListener, out: *mut RwString) -> i32 {
    // SAFETY: the caller's terms
    guard_listener(listener, |l| unsafe { put(out, mailbox::slashed(l.listener.root())) })
}

/// Whether the presence was written: before that no sender knows this program, and it need not look for requests
///
/// # Safety
/// `listener` as guard_listener() takes it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_is_written(listener: *const RwListener) -> i32 {
    guard_listener(listener, |l| i32::from(l.listener.is_written()))
}

/// Say why Daz Studio is busy (`reason`: a busy_reason as a JSON object; empty: it is not). Returns at once: the
/// listener's thread writes the presence, when this changed it (M13).
///
/// # Safety
/// `listener` as guard_listener() takes it, `reason` as text() does.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_set_busy(listener: *const RwListener, reason: RwStr) -> i32 {
    guard_listener(listener, |l| {
        // SAFETY: the caller's terms
        l.listener.set_busy(busy_of(&unsafe { text(reason) }));
        1
    })
}

/// The oldest line for Daz Studio's log not taken yet: 1, `*warning` (1: a warning) and `*out` set; 0 when there is none
///
/// # Safety
/// `listener` as guard_listener() takes it; `warning` and `out` are null or point to a writable value.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_take_note(
    listener: *const RwListener,
    warning: *mut i32,
    out: *mut RwString,
) -> i32 {
    guard_listener(listener, |l| {
        if warning.is_null() || out.is_null() {
            return 0;
        }
        let Some(note) = l.listener.take_note() else {
            return 0;
        };
        // SAFETY: not null, and the caller's terms
        unsafe {
            warning.write(i32::from(note.warning));
            put(out, note.text)
        }
    })
}

/// Claim the next request (M7): 1 and `*out` a JSON object with `id`, `action`, `path` (the request's file, there until
/// it is finished) and, for a tool call, `tool`, `arguments` (JSON text) and `results_dir` (M12; not made yet). 0 when
/// there is none; requests that cannot run are answered or dropped on the way. Every claimed request needs one
/// rw_listener_finish before the next call.
///
/// # Safety
/// `listener` as guard_listener() takes it; `out` is null or points to a writable RwString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_next(listener: *const RwListener, out: *mut RwString) -> i32 {
    guard_listener(listener, |l| {
        if out.is_null() {
            return 0;
        }
        if let Some(left) = l.taken().take() {
            // the plugin stopped in the middle of it (an exception): its sender should not wait for the deadline
            l.finish(&left, Some(&Outcome::Error("failed".into(), "the plugin stopped while running it".into())));
        }
        let Some(taken) = l.listener.next() else {
            return 0;
        };
        let mut request = json!({"id": taken.id, "action": taken.action, "path": mailbox::slashed(&taken.path)});
        if taken.action == records::RUN_TOOL {
            request["tool"] = taken.request["tool"].clone();
            request["arguments"] = json!(taken.request["arguments"].to_string());
            request["results_dir"] = json!(mailbox::slashed(&mailbox::results_dir(l.listener.root(), &taken.id)));
        }
        *l.taken() = Some(taken);
        // SAFETY: the caller's terms
        unsafe { put(out, request.to_string()) }
    })
}

/// Answer the claimed request and remove it. `outcome` is what the tool script wrote, `{"ok": true, "content": [...]}`
/// or `{"ok": false, "error": {"code", "message"}}`, checked here (M12, M15); empty: the script already answered.
/// `reason` is what Daz Studio is busy with now, as in rw_listener_set_busy: the presence says so before the reply is
/// written, so the client's next call is not refused because of this one (M13). 0 when the reply cannot be written (a
/// note says why) or no request is claimed.
///
/// # Safety
/// `listener` as guard_listener() takes it, `outcome` and `reason` as text() does.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rw_listener_finish(listener: *const RwListener, outcome: RwStr, reason: RwStr) -> i32 {
    guard_listener(listener, |l| {
        // SAFETY: the caller's terms
        let (outcome, reason) = unsafe { (text(outcome), text(reason)) };
        let Some(taken) = l.taken().take() else {
            return 0;
        };
        l.listener.settle(busy_of(&reason));
        let result = || serde_json::from_str(&outcome).unwrap_or(Value::Null);
        let outcome = (!outcome.is_empty()).then(|| l.listener.outcome_of(&taken, &result()));
        l.finish(&taken, outcome.as_ref())
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::path::PathBuf;
    use std::time::{Duration, Instant};

    const SOURCE: &str = include_str!("lib.rs");
    const HEADER: &str = include_str!("../include/ropeway_mailbox.h");

    fn s(text: &str) -> RwStr {
        RwStr { ptr: text.as_ptr(), len: text.len() }
    }

    fn empty() -> RwString {
        RwString { ptr: ptr::null_mut(), len: 0 }
    }

    /// The string, given back to the library
    fn take(out: RwString) -> String {
        // SAFETY: made by the library from a String
        let text = unsafe { String::from_utf8(std::slice::from_raw_parts(out.ptr, out.len).to_vec()).unwrap() };
        // SAFETY: from the library, given back once
        assert_eq!(unsafe { rw_string_free(out) }, 1);
        text
    }

    fn library() -> &'static str {
        SOURCE.split("#[cfg(test)]\nmod tests").next().unwrap()
    }

    /// The exported functions: the text from each `pub unsafe extern "C" fn` up to the next one
    fn exports() -> Vec<(&'static str, &'static str)> {
        let bodies = library().split("pub unsafe extern \"C\" fn ").skip(1);
        bodies.map(|body| (body.split('(').next().unwrap(), body)).collect()
    }

    /// A temporary folder with a space and Chinese characters in its name, removed when dropped
    struct Temp(PathBuf);

    impl Temp {
        fn new() -> Temp {
            let path = std::env::temp_dir().join(format!("ropeway 信箱 {}", mailbox::random_hex(6)));
            fs::create_dir(&path).unwrap();
            Temp(path)
        }
    }

    impl Drop for Temp {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    const PROGRAM: &str = r#"{"app": "DAZ Studio", "app_version": "6.26", "plugin_version": "0.4.0"}"#;

    fn started(root: &str, options: &str) -> *mut RwListener {
        let (mut handle, mut error) = (ptr::null_mut(), empty());
        // SAFETY: valid strings and writable pointers
        assert_eq!(unsafe { rw_listener_start(s(root), s(options), 77, &mut handle, &mut error) }, 1);
        let t0 = Instant::now();
        // SAFETY: the handle just made
        while unsafe { rw_listener_is_written(handle) } != 1 {
            assert!(t0.elapsed() < Duration::from_secs(5), "no presence");
            std::thread::sleep(Duration::from_millis(5));
        }
        handle
    }

    #[test]
    fn every_export_catches_panics() {
        let exports = exports();
        assert_eq!(exports.len(), 10, "{exports:?}");
        for (name, body) in &exports {
            assert!(body.contains("guard(") || body.contains("guard_listener("), "{name} does not go through guard()");
        }
        assert_eq!(library().matches("extern \"C\" fn").count(), exports.len(), "an export not written as the others");
    }

    #[test]
    fn the_header_declares_every_export() {
        for (name, _) in exports() {
            assert!(HEADER.contains(&format!(" {name}(")), "{name} missing in include/ropeway_mailbox.h");
        }
        assert_eq!(HEADER.matches("int32_t rw_").count(), exports().len(), "the header has one the library lacks");
    }

    /// A panic inside guard() comes back as -1 and its message, through an extern "C" function as the exports are
    /// (without the catch_unwind in guard() the panic would end this test process)
    #[test]
    fn a_panic_is_caught() {
        extern "C" fn panics(how: i32) -> i32 {
            guard(|| match how {
                0 => panic!("a test panic"),
                1 => panic!("a test panic with {}", "a String"),
                _ => 1,
            })
        }
        assert_eq!(panics(0), -1);
        let mut out = empty();
        // SAFETY: a writable RwString
        assert_eq!(unsafe { rw_take_panic(&mut out) }, 1);
        assert_eq!(take(out), "a test panic");
        assert_eq!(panics(1), -1);
        assert_eq!(take_panic().as_deref(), Some("a test panic with a String"));
        let mut out = empty();
        // SAFETY: a writable RwString
        assert_eq!(unsafe { rw_take_panic(&mut out) }, 0); // taken: none left
        assert_eq!(panics(2), 1);
    }

    #[test]
    fn a_panic_in_a_listener_function_becomes_a_note() {
        let dir = Temp::new();
        let handle = started(&dir.0.to_string_lossy(), &format!(r#"{{"program": {PROGRAM}, "tools": []}}"#));
        assert_eq!(guard_listener(handle, |_| panic!("inside")), -1);
        let (mut warning, mut out) = (0, empty());
        // SAFETY: a live handle and writable values
        unsafe {
            assert_eq!(rw_listener_take_note(handle, &mut warning, &mut out), 1);
            assert_eq!((warning, take(out).as_str()), (1, "the mailbox library failed: inside"));
            assert_eq!(rw_listener_take_note(handle, &mut warning, &mut empty()), 0);
            assert_eq!(rw_listener_stop(handle), 1);
        }
        assert_eq!(take_panic(), None);
        assert_eq!(guard_listener(ptr::null(), |_| 1), 0);
    }

    #[test]
    fn through_the_c_interface() {
        let dir = Temp::new();
        let root = dir.0.join("sub/../信箱 ä");
        let folder = mailbox::slashed(&mailbox::absolute(&root));
        let at = |path: &str| Path::new(&folder).join(path);
        let json = |path: &str| -> Value { serde_json::from_str(&fs::read_to_string(at(path)).unwrap()).unwrap() };
        let options = format!(r#"{{"program": {PROGRAM}, "tools": ["snap"], "packages": true, "part": "test"}}"#);
        let handle = started(&root.to_string_lossy(), &options);
        // SAFETY: valid strings, a live handle and writable values, as for every call below
        unsafe {
            let mut out = empty();
            assert_eq!(rw_listener_root(handle, &mut out), 1);
            assert_eq!(take(out), folder);
            let presence = json("presence/daz-77-test.json");
            assert_eq!(presence["actions"], json!(["run_tool", "import_package"]));
            assert_eq!((&presence["tools"], &presence["program"]["plugin_version"]), (&json!(["snap"]), &json!("0.4.0")));

            let mut out = empty();
            assert_eq!(rw_listener_next(handle, &mut out), 0, "nothing yet");
            assert_eq!(rw_listener_finish(handle, s(""), s("")), 0, "nothing claimed");
            let arguments: Value = serde_json::from_str(r#"{"node": "Genesis 9 中", "b": 1, "a": 0.1}"#).unwrap();
            let sender = json!({"app": "DazBlenderMCP", "app_version": "1", "plugin_version": "1"});
            let sent = mailbox::send(Path::new(&folder), "daz", 77, "snap", &arguments, &sender, 30.0).unwrap();
            let id = sent["id"].as_str().unwrap();
            assert_eq!(rw_listener_next(handle, &mut out), 1);
            let request: Value = serde_json::from_str(&take(out)).unwrap();
            assert_eq!((&request["id"], &request["action"], &request["tool"]), (&json!(id), &json!("run_tool"), &json!("snap")));
            assert_eq!(request["arguments"], r#"{"node":"Genesis 9 中","b":1,"a":0.1}"#);
            assert_eq!(request["path"], format!("{folder}/inbox/daz-77/{id}.json"));
            assert_eq!(request["results_dir"], format!("{folder}/results/{id}"));
            let outcome = r#"{"ok": true, "content": [{"type": "text", "text": "done"}]}"#;
            assert_eq!(rw_listener_finish(handle, s(outcome), s(r#"{"kind": "render"}"#)), 1);
            assert_eq!(json("presence/daz-77-test.json")["busy_reason"], json!({"kind": "render"}));
            assert_eq!(json(&format!("replies/{id}.json"))["content"][0]["text"], "done");
            assert!(!at(&format!("inbox/daz-77/{id}.json")).exists());
            assert_eq!(rw_listener_set_busy(handle, s("")), 1);

            // a package, left in the middle: the next look answers it
            let package = mailbox::send_package(Path::new(&folder), "daz", &dir.0, &json!({}), &sender).unwrap();
            let id = package["id"].as_str().unwrap();
            let mut out = empty();
            assert_eq!(rw_listener_next(handle, &mut out), 1);
            let request: Value = serde_json::from_str(&take(out)).unwrap();
            assert_eq!(request, json!({"id": id, "action": "import_package", "path": format!("{folder}/inbox/daz/{id}.json")}));
            assert_eq!(rw_listener_next(handle, &mut empty()), 0);
            assert_eq!(json(&format!("replies/{id}.json"))["error"]["message"], "the plugin stopped while running it");
            assert_eq!(rw_listener_stop(handle), 1);
            assert!(!at("presence/daz-77-test.json").exists());

            // null handles and outputs are refused, not followed, and options that make no sense say so
            assert_eq!(rw_listener_is_written(ptr::null()), 0);
            assert_eq!(rw_listener_set_busy(ptr::null(), s("")), 0);
            assert_eq!(rw_listener_root(ptr::null(), &mut empty()), 0);
            assert_eq!(rw_listener_stop(ptr::null_mut()), 1);
            assert_eq!(rw_string_free(empty()), 1);
            assert_eq!(rw_listener_start(s(""), s("{}"), 1, ptr::null_mut(), ptr::null_mut()), 0);
            let (mut handle, mut error) = (ptr::null_mut(), empty());
            assert_eq!(rw_listener_start(s(&folder), s(r#"{"part": "no/part"}"#), 1, &mut handle, &mut error), 0);
            assert_eq!(take(error), "part must be 1 to 20 lower-case letters, not \"no/part\"");
            let mut error = empty();
            assert_eq!(rw_listener_start(s(&folder), s("{"), 1, &mut handle, &mut error), 0);
            assert!(take(error).starts_with("the listener's options: "));
            assert!(handle.is_null());
        }
    }

    #[test]
    fn what_a_reason_says() {
        assert_eq!(busy_of(""), Busy::Free);
        assert_eq!(busy_of(r#"{"kind": "cursor"}"#), Busy::Reason(json!({"kind": "cursor"})));
        assert_eq!(busy_of("not JSON"), Busy::Plain, "busy, and it cannot say why");
    }
}
