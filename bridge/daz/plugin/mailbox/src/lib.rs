// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Daz Studio plugin's mailbox core (format/SPEC.md "Mailbox"), a static library behind the C interface declared
//! in `include/dbb_mailbox.h`; `daz/plugin/src/DbbMailbox.h` wraps it for Qt. The standard library only.
//!
//! Strings in are UTF-8 (`DbbStr`, not NUL-terminated; invalid UTF-8 is replaced), strings out are the library's
//! (`DbbString`), given back with `dbb_string_free`. Functions return 1 (done, yes), 0 (failed, no) or -1: the
//! library panicked, and the panic was caught here (one crossing `extern "C"` ends the process, Daz Studio with it).
//! A mailbox function then has the panic's message as its last error; for the others `dbb_take_panic` gives it.

pub mod mailbox;
#[cfg(test)]
mod testing;

use std::borrow::Cow;
use std::cell::RefCell;
use std::panic::{self, AssertUnwindSafe};
use std::ptr;

pub use mailbox::Mailbox;

#[cfg(panic = "abort")]
compile_error!("the C interface catches panics: build dbb-mailbox with panic = \"unwind\"");

/// A UTF-8 string the caller owns (`ptr` may be null when `len` is 0)
#[repr(C)]
#[derive(Clone, Copy)]
pub struct DbbStr {
    pub ptr: *const u8,
    pub len: usize,
}

/// A UTF-8 string the library allocated: give it back with `dbb_string_free`
#[repr(C)]
pub struct DbbString {
    pub ptr: *mut u8,
    pub len: usize,
}

impl From<String> for DbbString {
    fn from(s: String) -> Self {
        let bytes = Box::into_raw(s.into_bytes().into_boxed_slice());
        Self { ptr: bytes.cast::<u8>(), len: bytes.len() }
    }
}

thread_local! {
    static PANIC: RefCell<Option<String>> = const { RefCell::new(None) };
}

/// Runs `f`, the body of an exported function: a panic in it is caught and its message kept for `dbb_take_panic`,
/// and `on_panic` is returned.
fn guard<R>(on_panic: R, f: impl FnOnce() -> R) -> R {
    match panic::catch_unwind(AssertUnwindSafe(f)) {
        Ok(r) => r,
        Err(payload) => {
            let message = payload
                .downcast_ref::<&str>()
                .map(|s| (*s).to_string())
                .or_else(|| payload.downcast_ref::<String>().cloned())
                .unwrap_or_else(|| "a panic without a message".into());
            PANIC.with(|p| *p.borrow_mut() = Some(message));
            on_panic
        }
    }
}

/// guard() for a function of a mailbox: 0 for a null handle, and a panic's message becomes the mailbox's last error
fn guard_mailbox(mailbox: *const Mailbox, f: impl FnOnce(&Mailbox) -> i32) -> i32 {
    // SAFETY: the handle is null or one dbb_mailbox_new made and dbb_mailbox_free has not freed (the header's terms)
    let Some(mailbox) = (unsafe { mailbox.as_ref() }) else {
        return 0;
    };
    let r = guard(-1, || f(mailbox));
    if r == -1
        && let Some(message) = take_panic()
    {
        mailbox.set_error(format!("the mailbox library failed: {message}"));
    }
    r
}

fn take_panic() -> Option<String> {
    PANIC.with(|p| p.borrow_mut().take())
}

/// # Safety
/// `s.ptr` points to `s.len` readable bytes, or `s.len` is 0.
unsafe fn text<'a>(s: DbbStr) -> Cow<'a, str> {
    if s.ptr.is_null() || s.len == 0 {
        return Cow::Borrowed("");
    }
    // SAFETY: the caller's terms
    String::from_utf8_lossy(unsafe { std::slice::from_raw_parts(s.ptr, s.len) })
}

/// # Safety
/// `out` is null or points to a writable DbbString.
unsafe fn put(out: *mut DbbString, s: String) -> i32 {
    if out.is_null() {
        return 0;
    }
    // SAFETY: the caller's terms
    unsafe { out.write(s.into()) };
    1
}

/// Give back a string the library returned (a null `ptr` is ignored)
///
/// # Safety
/// `s` came from this library and was not given back before.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_string_free(s: DbbString) -> i32 {
    guard(-1, || {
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
/// `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_take_panic(out: *mut DbbString) -> i32 {
    guard(-1, || match take_panic() {
        // SAFETY: the caller's terms
        Some(message) => unsafe { put(out, message) },
        None => 0,
    })
}

/// `$DBB_MAILBOX`, else `<system temp>/DazBlenderBridge/mailbox`, with "/" separators
///
/// # Safety
/// `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_default_root(out: *mut DbbString) -> i32 {
    // SAFETY: the caller's terms
    guard(-1, || unsafe { put(out, mailbox::default_root()) })
}

/// `<inbox>/<id>.json` or `<inbox>/<id>.claim` -> `<id>`
///
/// # Safety
/// `path` as text() takes it; `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_request_id_of(path: DbbStr, out: *mut DbbString) -> i32 {
    // SAFETY: the caller's terms
    guard(-1, || unsafe { put(out, mailbox::request_id_of(&text(path))) })
}

/// Claim the request `<inbox>/<id>.json` by creating its marker exclusively: 1 when this receiver now owns it, 0 when
/// another receiver or a withdrawing sender was first, or the request is gone. The request stays until dbb_finish.
///
/// # Safety
/// `request` as text() takes it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_claim(request: DbbStr) -> i32 {
    // SAFETY: the caller's terms
    guard(-1, || i32::from(mailbox::claim(&unsafe { text(request) }).is_some()))
}

/// After the reply: remove the claimed request, then its marker
///
/// # Safety
/// `request` as text() takes it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_finish(request: DbbStr) -> i32 {
    guard(-1, || {
        // SAFETY: the caller's terms
        mailbox::finish(&unsafe { text(request) });
        1
    })
}

/// Daz Studio's end of the mailbox folder `root`: `program` is the Generator record as a JSON object, `pid` this
/// process, `started_ms` when it started (ms since 1970). `*out` is the handle, freed with dbb_mailbox_free.
///
/// # Safety
/// `root` and `program` as text() takes them; `out` is null or points to a writable pointer.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_new(
    root: DbbStr,
    program: DbbStr,
    pid: i64,
    started_ms: i64,
    out: *mut *mut Mailbox,
) -> i32 {
    guard(-1, || {
        if out.is_null() {
            return 0;
        }
        // SAFETY: the caller's terms
        let mailbox = unsafe { Mailbox::new(&text(root), &text(program), pid, started_ms) };
        // SAFETY: the caller's terms
        unsafe { out.write(Box::into_raw(Box::new(mailbox))) };
        1
    })
}

/// # Safety
/// `mailbox` is null or a handle from dbb_mailbox_new not freed before; it is not used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_free(mailbox: *mut Mailbox) -> i32 {
    guard(-1, || {
        if !mailbox.is_null() {
            // SAFETY: the caller's terms
            drop(unsafe { Box::from_raw(mailbox) });
        }
        1
    })
}

/// The mailbox folder, cleaned as Qt's QDir::cleanPath does
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it; `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_root(mailbox: *const Mailbox, out: *mut DbbString) -> i32 {
    // SAFETY: the caller's terms
    guard_mailbox(mailbox, |m| unsafe { put(out, m.root().into()) })
}

/// The message of the mailbox's last failure (empty when none)
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it; `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_last_error(mailbox: *const Mailbox, out: *mut DbbString) -> i32 {
    // SAFETY: the caller's terms
    guard_mailbox(mailbox, |m| unsafe { put(out, m.last_error()) })
}

/// Write presence/daz-<pid>.json (0: see dbb_mailbox_last_error)
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_write_presence(mailbox: *const Mailbox, now_ms: i64) -> i32 {
    guard_mailbox(mailbox, |m| i32::from(m.write_presence(now_ms)))
}

/// Remove presence/daz-<pid>.json (0: it was not there, or cannot be removed)
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_remove_presence(mailbox: *const Mailbox) -> i32 {
    guard_mailbox(mailbox, |m| i32::from(m.remove_presence()))
}

/// The unclaimed requests for Daz Studio not older than a day, oldest first: absolute paths, one per line
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it; `out` is null or points to a writable DbbString.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_pending(mailbox: *const Mailbox, now_ms: i64, out: *mut DbbString) -> i32 {
    // SAFETY: the caller's terms
    guard_mailbox(mailbox, |m| unsafe { put(out, m.pending(now_ms).join("\n")) })
}

/// Write replies/<id>.json (0: see dbb_mailbox_last_error)
///
/// # Safety
/// `mailbox` as guard_mailbox() takes it; `id`, `message` and each of the `warning_count` strings at `warnings` as
/// text() takes them (`warnings` may be null when the count is 0).
#[unsafe(no_mangle)]
pub unsafe extern "C" fn dbb_mailbox_write_reply(
    mailbox: *const Mailbox,
    id: DbbStr,
    ok: i32,
    message: DbbStr,
    warnings: *const DbbStr,
    warning_count: usize,
    seconds: f64,
    now_ms: i64,
) -> i32 {
    guard_mailbox(mailbox, |m| {
        let warnings: Vec<Cow<str>> = if warnings.is_null() || warning_count == 0 {
            Vec::new()
        } else {
            // SAFETY: the caller's terms
            unsafe { std::slice::from_raw_parts(warnings, warning_count) }.iter().map(|w| unsafe { text(*w) }).collect()
        };
        let warnings: Vec<&str> = warnings.iter().map(|w| w.as_ref()).collect();
        // SAFETY: the caller's terms
        let (id, message) = unsafe { (text(id), text(message)) };
        i32::from(m.write_reply(&id, ok != 0, &message, &warnings, seconds, now_ms))
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testing::{TempDir, now_ms, read_json, write_file};

    const SOURCE: &str = include_str!("lib.rs");
    const HEADER: &str = include_str!("../include/dbb_mailbox.h");

    fn s(text: &str) -> DbbStr {
        DbbStr { ptr: text.as_ptr(), len: text.len() }
    }

    fn empty() -> DbbString {
        DbbString { ptr: ptr::null_mut(), len: 0 }
    }

    /// The string, given back to the library
    fn take(out: DbbString) -> String {
        // SAFETY: made by the library from a String
        let text = unsafe { String::from_utf8(std::slice::from_raw_parts(out.ptr, out.len).to_vec()).unwrap() };
        // SAFETY: from the library, given back once
        assert_eq!(unsafe { dbb_string_free(out) }, 1);
        text
    }

    /// The exported functions: the text from each `pub unsafe extern "C" fn` up to the next one
    fn exports() -> Vec<(&'static str, &'static str)> {
        let source = SOURCE.split("#[cfg(test)]\nmod tests").next().unwrap();
        source
            .split("pub unsafe extern \"C\" fn ")
            .skip(1)
            .map(|body| (body.split('(').next().unwrap(), body))
            .collect()
    }

    #[test]
    fn every_export_catches_panics() {
        let exports = exports();
        assert!(exports.len() >= 14, "{exports:?}");
        for (name, body) in &exports {
            assert!(body.contains("guard(") || body.contains("guard_mailbox("), "{name} does not go through guard()");
        }
        let library = SOURCE.split("#[cfg(test)]\nmod tests").next().unwrap();
        assert_eq!(library.matches("extern \"C\" fn").count(), exports.len(), "an export not written as the others");
    }

    #[test]
    fn the_header_declares_every_export() {
        for (name, _) in exports() {
            assert!(HEADER.contains(&format!(" {name}(")), "{name} missing in include/dbb_mailbox.h");
        }
        let declared = HEADER.matches("int32_t dbb_").count();
        assert_eq!(declared, exports().len(), "include/dbb_mailbox.h declares a function the library lacks");
    }

    /// A panic inside guard() comes back as -1 and its message, through an extern "C" function as the exports are
    /// (without the catch_unwind in guard() the panic would end this test process)
    #[test]
    fn a_panic_is_caught() {
        extern "C" fn panics(how: i32) -> i32 {
            guard(-1, || match how {
                0 => panic!("a test panic"),
                1 => panic!("a test panic with {}", "a String"),
                _ => 1,
            })
        }
        assert_eq!(panics(0), -1);
        let mut out = empty();
        // SAFETY: a writable DbbString
        assert_eq!(unsafe { dbb_take_panic(&mut out) }, 1);
        assert_eq!(take(out), "a test panic");
        assert_eq!(panics(1), -1);
        assert_eq!(take_panic().as_deref(), Some("a test panic with a String"));
        let mut out = empty();
        // SAFETY: a writable DbbString
        assert_eq!(unsafe { dbb_take_panic(&mut out) }, 0); // taken: none left
        assert_eq!(panics(2), 1);
    }

    #[test]
    fn a_panic_in_a_mailbox_function_becomes_its_error() {
        let dir = TempDir::new();
        let mailbox = Mailbox::new(dir.path(), "{}", 1, 0);
        let r = guard_mailbox(&mailbox, |_| panic!("inside"));
        assert_eq!(r, -1);
        assert_eq!(mailbox.last_error(), "the mailbox library failed: inside");
        assert_eq!(take_panic(), None);
        assert_eq!(guard_mailbox(ptr::null(), |_| 1), 0);
    }

    #[test]
    fn through_the_c_interface() {
        let dir = TempDir::new();
        let root = format!("{}/信箱 ä", dir.path());
        let program = r#"{"app": "DAZ Studio", "app_version": "6.26", "plugin_version": "0.4.0"}"#;
        let mut handle = ptr::null_mut();
        // SAFETY: valid strings and a writable pointer, as for every call below
        unsafe {
            assert_eq!(dbb_mailbox_new(s(&root), s(program), 77, 1_796_476_530_592, &mut handle), 1);
            let mut out = empty();
            assert_eq!(dbb_mailbox_root(handle, &mut out), 1);
            assert_eq!(take(out), root);
            assert_eq!(dbb_mailbox_write_presence(handle, 1_796_476_535_592), 1);
            let presence = read_json(&format!("{root}/presence/daz-77.json"));
            assert_eq!(presence["updated"], "2026-12-05T13:15:35.592Z");
            assert_eq!(presence["program"]["plugin_version"], "0.4.0");

            let request = format!("{root}/to-daz/20261205T000001-blender-aaaa.json");
            write_file(&request, b"{}", None);
            let mut out = empty();
            assert_eq!(dbb_mailbox_pending(handle, now_ms(), &mut out), 1);
            assert_eq!(take(out), request);
            let mut out = empty();
            assert_eq!(dbb_request_id_of(s(&request), &mut out), 1);
            assert_eq!(take(out), "20261205T000001-blender-aaaa");
            assert_eq!(dbb_claim(s(&request)), 1);
            assert_eq!(dbb_claim(s(&request)), 0);
            let mut out = empty();
            assert_eq!(dbb_mailbox_pending(handle, now_ms(), &mut out), 1);
            assert_eq!(take(out), "");

            let warnings = [s("w1"), s("w2 ü")];
            let id = "20261205T000001-blender-aaaa";
            assert_eq!(dbb_mailbox_write_reply(handle, s(id), 0, s("nö"), warnings.as_ptr(), 2, 0.5, 0), 1);
            let reply = read_json(&format!("{root}/replies/{id}.json"));
            assert_eq!(reply["ok"], false);
            assert_eq!(reply["message"], "nö");
            assert_eq!(reply["warnings"], serde_json::json!(["w1", "w2 ü"]));
            assert_eq!(dbb_mailbox_write_reply(handle, s(id), 1, s(""), ptr::null(), 0, 1.0, 0), 1);
            assert_eq!(read_json(&format!("{root}/replies/{id}.json"))["warnings"], serde_json::json!([]));
            assert_eq!(dbb_mailbox_write_reply(handle, s("../x"), 1, s(""), ptr::null(), 0, 1.0, 0), 0);
            let mut out = empty();
            assert_eq!(dbb_mailbox_last_error(handle, &mut out), 1);
            assert_eq!(take(out), "not a request id: ../x");

            assert_eq!(dbb_finish(s(&request)), 1);
            assert!(!std::path::Path::new(&request).exists());
            assert_eq!(dbb_mailbox_remove_presence(handle), 1);
            assert_eq!(dbb_mailbox_remove_presence(handle), 0);
            assert_eq!(dbb_mailbox_free(handle), 1);

            // null handles and outputs are refused, not followed
            let mut out = empty();
            assert_eq!(dbb_mailbox_write_presence(ptr::null(), 0), 0);
            assert_eq!(dbb_mailbox_root(ptr::null(), &mut out), 0);
            assert_eq!(dbb_default_root(ptr::null_mut()), 0);
            assert_eq!(dbb_mailbox_free(ptr::null_mut()), 1);
            assert_eq!(dbb_string_free(empty()), 1);
            let mut out = empty();
            assert_eq!(dbb_default_root(&mut out), 1);
            assert!(!take(out).is_empty());
        }
    }
}
