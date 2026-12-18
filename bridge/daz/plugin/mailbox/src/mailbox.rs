// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The mailbox rules for Daz Studio's end (format/SPEC.md "Mailbox"), as daz/Scripts/DazBlenderBridge/dbb_link.js
//! follows them; `dbb_format.mailbox` (crates/dbb-format/src/mailbox.rs, the Blender end) uses the free functions
//! here. Paths are strings with "/" separators, as Qt's are on the C++ side, and times are milliseconds since 1970
//! (UTC).

use std::cell::RefCell;
use std::collections::HashSet;
use std::ffi::OsString;
use std::fmt::Write as _;
use std::fs::{self, File, OpenOptions};
use std::io::Write as _;
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

pub const FORMAT: &str = "dazblender-mailbox";
pub const VERSION: &str = "0.2";
/// Older requests are ignored (by file time)
pub const MAX_AGE_MS: i64 = 24 * 3600 * 1000;
pub const ENV: &str = "DBB_MAILBOX";
/// `<inbox>/<id>.claim`: whoever created it owns request `<id>`
pub const CLAIM: &str = ".claim";

/// UTC time as ISO 8601 with milliseconds and Z: 2026-12-05T13:15:30.592Z
pub fn utc(ms: i64) -> String {
    let secs = ms.div_euclid(1000);
    let (year, month, day) = civil_from_days(secs.div_euclid(86_400));
    let day_secs = secs.rem_euclid(86_400);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}.{:03}Z",
        day_secs / 3600,
        day_secs / 60 % 60,
        day_secs % 60,
        ms.rem_euclid(1000)
    )
}

/// The date of a day counted from 1970-01-01 (H. Hinnant's civil_from_days)
fn civil_from_days(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + i64::from(month <= 2), month, day)
}

/// A path as Qt's QDir::cleanPath gives it: "/" separators, no "." parts, ".." resolved where it can be, no "/" at the
/// end except at a root (C:/, /, //server).
pub fn clean_path(path: &str) -> String {
    let p = path.replace('\\', "/");
    if p.is_empty() {
        return p;
    }
    let bytes = p.as_bytes();
    let prefix_len = if p.starts_with("//") {
        2
    } else if bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':' {
        if bytes.get(2) == Some(&b'/') { 3 } else { 2 }
    } else {
        usize::from(p.starts_with('/'))
    };
    let (prefix, rest) = p.split_at(prefix_len);
    let rooted = prefix.ends_with('/');
    let mut parts: Vec<&str> = Vec::new();
    for part in rest.split('/') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|last| *last != "..") => {
                parts.pop();
            }
            ".." if rooted => {}
            _ => parts.push(part),
        }
    }
    match (prefix, parts.is_empty()) {
        ("", true) => ".".into(),
        (_, true) => prefix.into(),
        _ => format!("{prefix}{}", parts.join("/")),
    }
}

/// `$DBB_MAILBOX`, else `<system temp>/DazBlenderBridge/mailbox`
pub fn default_root() -> String {
    default_root_from(std::env::var_os(ENV))
}

/// default_root with `$DBB_MAILBOX` given (None: not set)
pub fn default_root_from(env: Option<OsString>) -> String {
    match env.filter(|v| !v.is_empty()) {
        Some(v) => clean_path(&absolute(Path::new(&v))),
        None => clean_path(&format!("{}/DazBlenderBridge/mailbox", temp_dir())),
    }
}

fn absolute(path: &Path) -> String {
    std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf()).to_string_lossy().into_owned()
}

/// The system temp folder as Qt's QDir::tempPath gives it: on Windows with short (8.3) names made long
fn temp_dir() -> String {
    let temp = std::env::temp_dir();
    #[cfg(windows)]
    if let Some(long) = win::long_path(&temp) {
        return long;
    }
    temp.to_string_lossy().into_owned()
}

#[cfg(windows)]
mod win {
    use std::ffi::OsString;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use std::path::Path;

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetLongPathNameW(short: *const u16, long: *mut u16, size: u32) -> u32;
    }

    pub fn long_path(path: &Path) -> Option<String> {
        let wide: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
        let mut buf = vec![0u16; 1024];
        // SAFETY: `wide` ends with a 0; the call writes at most `buf.len()` units into `buf`
        let n = unsafe { GetLongPathNameW(wide.as_ptr(), buf.as_mut_ptr(), buf.len() as u32) } as usize;
        (n > 0 && n < buf.len()).then(|| OsString::from_wide(&buf[..n]).to_string_lossy().into_owned())
    }
}

/// A request id as SPEC.md rule 15 allows it: letters, digits, "_", "." and "-", not "." or ".."
pub fn is_request_id(id: &str) -> bool {
    !id.is_empty()
        && id != "."
        && id != ".."
        && id.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-'))
}

/// `<inbox>/<id>.json` or `<inbox>/<id>.claim` -> `<id>`
pub fn request_id_of(path: &str) -> String {
    let name = path.rsplit(['/', '\\']).next().unwrap_or(path);
    for suffix in [".json", CLAIM] {
        if let Some(id) = name.strip_suffix(suffix) {
            return id.into();
        }
    }
    name.into()
}

/// `<inbox>/<id>.json` -> `<inbox>/<id>.claim`
pub fn marker_path(request: &str) -> String {
    format!("{}{CLAIM}", request.strip_suffix(".json").unwrap_or(request))
}

/// Create `marker` exclusively (the operating system lets exactly one creator succeed; a rename is not exclusive on
/// Windows): true when this call created it, false when it exists (or is being removed) or its folder is gone. A
/// receiver claims a request and a sender withdraws it by taking its marker, so exactly one of them wins.
pub fn take_marker(marker: &str) -> bool {
    OpenOptions::new().write(true).create_new(true).open(marker).is_ok()
}

/// Claim `<inbox>/<id>.json` by creating its marker `<inbox>/<id>.claim` (take_marker). Some(`request`) when this
/// receiver now owns the request, None when another receiver or a withdrawing sender was first, or the request is
/// gone. The request stays in place until finish().
pub fn claim(request: &str) -> Option<String> {
    let marker = marker_path(request);
    if !take_marker(&marker) {
        return None;
    }
    if !Path::new(request).exists() {
        let _ = fs::remove_file(&marker); // withdrawn (or handled) before our marker existed: not ours
        return None;
    }
    Some(request.into())
}

/// After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again).
pub fn finish(request: &str) {
    let _ = fs::remove_file(request);
    let _ = fs::remove_file(marker_path(request));
}

/// A JSON string
fn json_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if u32::from(c) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", u32::from(c));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// A JSON object of `fields` (name, value already as JSON), indented as Qt's QJsonDocument::Indented writes it
fn json_object(fields: &[(&str, String)]) -> String {
    let body: Vec<String> = fields.iter().map(|(k, v)| format!("    {}: {v}", json_str(k))).collect();
    format!("{{\n{}\n}}\n", body.join(",\n"))
}

/// Whether Qt's QDir::Files (no QDir::Hidden) leaves the entry out
fn hidden(name: &str, meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        let _ = name;
        meta.file_attributes() & 0x2 != 0 // FILE_ATTRIBUTE_HIDDEN
    }
    #[cfg(not(windows))]
    {
        let _ = meta;
        name.starts_with('.')
    }
}

/// Milliseconds since 1970 of a file's modification time, as Qt's QFileInfo::lastModified gives it
/// (None before 1970: such a file is too old anyway)
fn modified_ms(time: SystemTime) -> Option<i64> {
    i64::try_from(time.duration_since(UNIX_EPOCH).ok()?.as_millis()).ok()
}

/// The requests in the folder `inbox` that have no marker, as (file time, name), unsorted: files only, not hidden
/// ones (Qt's QDir::Files), named `<id>.json` with a request id. Empty when the folder cannot be read.
pub fn unclaimed(inbox: &str) -> Vec<(SystemTime, String)> {
    let Ok(entries) = fs::read_dir(inbox) else {
        return Vec::new();
    };
    let mut claimed = HashSet::new();
    let mut requests = Vec::new();
    for entry in entries.flatten() {
        let Ok(name) = entry.file_name().into_string() else {
            continue;
        };
        let Ok(meta) = fs::metadata(entry.path()) else {
            continue; // gone, or a broken link
        };
        if !meta.is_file() || hidden(&name, &meta) {
            continue;
        }
        if let Some(id) = name.strip_suffix(CLAIM) {
            claimed.insert(id.to_string());
        } else if name.strip_suffix(".json").is_some_and(is_request_id)
            && let Ok(time) = meta.modified()
        {
            requests.push((time, name));
        }
    }
    requests.retain(|(_, name)| !claimed.contains(&name[..name.len() - 5]));
    requests
}

/// Daz Studio's end of one mailbox folder
pub struct Mailbox {
    root: String,
    program: String,
    pid: i64,
    started: String,
    error: RefCell<String>,
}

impl Mailbox {
    /// `program` is the Generator record (app, app_version, plugin_version) as a JSON object; `pid` this process.
    pub fn new(root: &str, program: &str, pid: i64, started_ms: i64) -> Self {
        Self {
            root: clean_path(root),
            program: if program.trim().is_empty() { "{}".into() } else { program.trim().into() },
            pid,
            started: utc(started_ms),
            error: RefCell::new(String::new()),
        }
    }

    pub fn root(&self) -> &str {
        &self.root
    }

    pub fn last_error(&self) -> String {
        self.error.borrow().clone()
    }

    pub fn presence_path(&self) -> String {
        format!("{}/presence/daz-{}.json", self.root, self.pid)
    }

    /// presence/daz-<pid>.json, written as <name>.tmp and renamed over the old one
    pub fn write_presence(&self, now_ms: i64) -> bool {
        let body = json_object(&[
            ("format", json_str(FORMAT)),
            ("format_version", json_str(VERSION)),
            ("program", self.program.clone()),
            ("pid", self.pid.to_string()),
            ("started", json_str(&self.started)),
            ("updated", json_str(&utc(now_ms))),
            ("actions", format!("[{}]", json_str("import_package"))),
        ]);
        self.write_json(&self.presence_path(), &body)
    }

    pub fn remove_presence(&self) -> bool {
        fs::remove_file(self.presence_path()).is_ok()
    }

    /// Unclaimed requests (no marker) for Daz Studio not older than a day, oldest first (file time, then name).
    pub fn pending(&self, now_ms: i64) -> Vec<String> {
        let inbox = format!("{}/to-daz", self.root);
        let dir = if Path::new(&inbox).is_absolute() { inbox.clone() } else { clean_path(&absolute(Path::new(&inbox))) };
        let mut found: Vec<(i64, String)> = unclaimed(&inbox)
            .into_iter()
            .filter_map(|(time, name)| Some((modified_ms(time)?, name)))
            .filter(|(time, _)| now_ms.saturating_sub(*time) <= MAX_AGE_MS)
            .collect();
        found.sort();
        found.into_iter().map(|(_, name)| format!("{dir}/{name}")).collect()
    }

    /// replies/<id>.json, for requests the plugin cannot hand to Load from Blender
    pub fn write_reply(
        &self,
        id: &str,
        ok: bool,
        message: &str,
        warnings: &[&str],
        seconds: f64,
        now_ms: i64,
    ) -> bool {
        if !is_request_id(id) {
            self.set_error(format!("not a request id: {id}"));
            return false;
        }
        let warnings: Vec<String> = warnings.iter().map(|w| json_str(w)).collect();
        let body = json_object(&[
            ("format", json_str(FORMAT)),
            ("format_version", json_str(VERSION)),
            ("id", json_str(id)),
            ("created", json_str(&utc(now_ms))),
            ("sender", self.program.clone()),
            ("ok", ok.to_string()),
            ("message", json_str(message)),
            ("warnings", format!("[{}]", warnings.join(", "))),
            ("seconds", if seconds.is_finite() { seconds.to_string() } else { "null".into() }), // as Qt writes it
        ]);
        self.write_json(&format!("{}/replies/{id}.json", self.root), &body)
    }

    /// Readers only take *.json: write <name>.tmp, then rename it over the old file
    fn write_json(&self, path: &str, body: &str) -> bool {
        let folder = path.rsplit_once('/').map_or(".", |(folder, _)| folder);
        if fs::create_dir_all(folder).is_err() {
            self.set_error(format!("cannot create folder {folder}"));
            return false;
        }
        let tmp = format!("{path}.tmp");
        if let Err(e) = File::create(&tmp).and_then(|mut f| f.write_all(body.as_bytes())) {
            self.set_error(format!("cannot write {tmp}: {e}"));
            let _ = fs::remove_file(&tmp);
            return false;
        }
        if let Err(e) = fs::rename(&tmp, path) {
            self.set_error(format!("cannot rename {tmp}: {e}"));
            let _ = fs::remove_file(&tmp);
            return false;
        }
        true
    }

    pub(crate) fn set_error(&self, message: String) {
        *self.error.borrow_mut() = message;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testing::{TempDir, now_ms, read_json, write_file};
    use serde_json::json;
    use std::sync::Arc;
    use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
    use std::time::Duration;

    const PROGRAM: &str = r#"{"app":"DAZ Studio","app_version":"6.26.2026.30901","plugin_version":"0.1.0"}"#;

    #[test]
    fn utc_format() {
        assert_eq!(utc(1_796_476_530_592), "2026-12-05T13:15:30.592Z");
        assert_eq!(utc(0), "1970-01-01T00:00:00.000Z");
        assert_eq!(utc(951_825_600_007), "2000-02-29T12:00:00.007Z");
        assert_eq!(utc(4_107_542_399_999), "2100-02-28T23:59:59.999Z");
    }

    #[test]
    fn clean_paths_as_qt() {
        for (path, clean) in [
            ("C:\\Users\\x\\AppData\\Local\\Temp\\", "C:/Users/x/AppData/Local/Temp"),
            ("C:/a/./b/../c//d/", "C:/a/c/d"),
            ("C:/..", "C:/"),
            ("C:/", "C:/"),
            ("//server/share/x/", "//server/share/x"),
            ("/a/b/../../..", "/"),
            ("a/../..", ".."),
            ("a/..", "."),
            ("", ""),
        ] {
            assert_eq!(clean_path(path), clean, "{path}");
        }
    }

    #[test]
    fn default_root_from_environment() {
        let dir = TempDir::new();
        assert_eq!(default_root_from(Some(dir.path().into())), clean_path(dir.path()));
        assert_eq!(default_root_from(Some(OsString::new())), default_root_from(None));
        let temp = default_root_from(None);
        assert!(temp.ends_with("/DazBlenderBridge/mailbox"), "{temp}");
        assert!(Path::new(&temp).is_absolute() && !temp.contains('\\'), "{temp}");
    }

    #[test]
    fn request_ids() {
        assert!(is_request_id("20261205T134235-blender-ed91e347"));
        for bad in ["not a request!", "a/b", "..", ".", "", "a\\b", "\u{e4}"] {
            assert!(!is_request_id(bad), "{bad}");
        }
        assert_eq!(request_id_of("C:/m/to-daz/20261205T000000-blender-0a.claim"), "20261205T000000-blender-0a");
        assert_eq!(request_id_of("C:/m/to-daz/20261205T000000-blender-0a.json"), "20261205T000000-blender-0a");
        assert_eq!(request_id_of("C:\\m\\to-daz\\x.json"), "x");
        assert_eq!(
            marker_path("C:/m/to-daz/20261205T000000-blender-0a.json"),
            "C:/m/to-daz/20261205T000000-blender-0a.claim"
        );
    }

    #[test]
    fn presence() {
        let dir = TempDir::new();
        let start = now_ms();
        let mb = Mailbox::new(dir.path(), PROGRAM, 4242, start);
        assert!(mb.write_presence(start), "{}", mb.last_error());
        assert!(mb.write_presence(start + 5000)); // rewritten over the old one
        let p = read_json(&format!("{}/presence/daz-4242.json", dir.path()));
        assert_eq!(p["format"], "dazblender-mailbox");
        assert_eq!(p["format_version"], "0.2");
        assert_eq!(p["pid"], 4242);
        assert_eq!(p["started"], utc(start));
        assert_eq!(p["updated"], utc(start + 5000));
        assert_eq!(p["actions"], json!(["import_package"]));
        assert_eq!(p["program"], serde_json::from_str::<serde_json::Value>(PROGRAM).unwrap());
        assert_eq!(dir.names("presence"), ["daz-4242.json"]); // no .tmp left
        assert!(mb.remove_presence());
        assert!(!Path::new(&mb.presence_path()).exists());
        assert!(!mb.remove_presence());
    }

    #[test]
    fn pending_order_age_and_names() {
        let dir = TempDir::new();
        let now = now_ms();
        let inbox = format!("{}/to-daz/", dir.path());
        let at = |ms: i64| Some(UNIX_EPOCH + Duration::from_millis(ms as u64));
        write_file(&format!("{inbox}20261205T000002-blender-bbbb.json"), b"{}", at(now - 60_000));
        write_file(&format!("{inbox}20261205T000001-blender-aaaa.json"), b"{}", at(now - 120_000));
        write_file(&format!("{inbox}20261205T000003-blender-cccc.json"), b"{}", at(now - 60_000)); // same time: by name
        write_file(&format!("{inbox}20261101T000000-blender-0e0e.json"), b"{}", at(now - 2 * 86_400_000)); // too old
        write_file(&format!("{inbox}not a request!.json"), b"{}", at(now)); // not an id
        write_file(&format!("{inbox}20261205T000004-blender-dddd.json"), b"{}", at(now)); // claimed: its marker
        write_file(&format!("{inbox}20261205T000004-blender-dddd.claim"), b"", at(now));
        write_file(&format!("{inbox}20261205T000006-blender-ffff.claim"), b"", at(now)); // a marker alone
        write_file(&format!("{inbox}20261205T000005-blender-eeee.json.tmp"), b"{}", at(now)); // being written
        fs::create_dir_all(format!("{inbox}20261205T000007-blender-0707.json")).unwrap(); // a folder
        let mb = Mailbox::new(dir.path(), PROGRAM, 1, now);
        let paths = mb.pending(now);
        let names: Vec<&str> = paths.iter().map(|p| p.rsplit('/').next().unwrap()).collect();
        assert_eq!(
            names,
            ["20261205T000001-blender-aaaa.json", "20261205T000002-blender-bbbb.json", "20261205T000003-blender-cccc.json"]
        );
        assert_eq!(paths[0], format!("{}/to-daz/20261205T000001-blender-aaaa.json", clean_path(dir.path())));
        assert!(Mailbox::new(&format!("{}/nowhere", dir.path()), PROGRAM, 1, now).pending(now).is_empty());
    }

    #[cfg(windows)]
    #[test]
    fn hidden_requests_are_left_out_as_qt_does() {
        use std::os::windows::ffi::OsStrExt;
        #[link(name = "kernel32")]
        unsafe extern "system" {
            fn SetFileAttributesW(path: *const u16, attributes: u32) -> i32;
        }
        let dir = TempDir::new();
        let now = now_ms();
        let path = format!("{}/to-daz/20261205T000001-blender-aaaa.json", dir.path());
        write_file(&path, b"{}", None);
        let mb = Mailbox::new(dir.path(), PROGRAM, 1, now);
        assert_eq!(mb.pending(now).len(), 1);
        let wide: Vec<u16> = Path::new(&path).as_os_str().encode_wide().chain(Some(0)).collect();
        // SAFETY: `wide` ends with a 0
        assert_ne!(unsafe { SetFileAttributesW(wide.as_ptr(), 0x2) }, 0);
        assert!(mb.pending(now).is_empty());
    }

    #[test]
    fn claim_once() {
        let dir = TempDir::new();
        let path = format!("{}/to-daz/20261205T000001-blender-aaaa.json", dir.path());
        let marker = format!("{}/to-daz/20261205T000001-blender-aaaa.claim", dir.path());
        write_file(&path, br#"{"id": 1}"#, None);
        assert_eq!(claim(&path).as_deref(), Some(path.as_str())); // the request stays in place while it is handled
        assert!(Path::new(&path).exists() && Path::new(&marker).exists());
        assert_eq!(claim(&path), None); // a second receiver loses
        assert_eq!(read_json(&path)["id"], 1);
        finish(&path); // after the reply
        assert!(dir.names("to-daz").is_empty());
        assert_eq!(claim(&path), None); // handled: gone, and the failed claim leaves no marker
        assert!(dir.names("to-daz").is_empty());
        // a marker left behind (a program ended while holding it) keeps the request claimed: never run twice
        write_file(&path, br#"{"id": 2}"#, None);
        write_file(&marker, b"", None);
        assert_eq!(claim(&path), None);
        assert!(Path::new(&path).exists());
    }

    /// Two receivers claim one request at the same moment, many times: exactly one may win each time
    /// (crates/dbb-format/tests/mailbox.rs races the Blender end the same way; a rename-based claim let both win in
    /// most trials on Windows).
    #[test]
    fn claim_race() {
        let dir = TempDir::new();
        const TRIALS: usize = 1000;
        let (mut both, mut neither) = (0, 0);
        for i in 0..TRIALS {
            let path = Arc::new(format!("{}/to-daz/20261205T000000-race-{i:05}.json", dir.path()));
            write_file(&path, b"{}", None);
            let ready = Arc::new(AtomicUsize::new(0));
            let go = Arc::new(AtomicBool::new(false));
            let racers: Vec<_> = (0..2)
                .map(|_| {
                    let (path, ready, go) = (path.clone(), ready.clone(), go.clone());
                    std::thread::spawn(move || {
                        ready.fetch_add(1, Ordering::SeqCst);
                        while !go.load(Ordering::SeqCst) {
                            std::hint::spin_loop();
                        }
                        claim(&path).is_some()
                    })
                })
                .collect();
            while ready.load(Ordering::SeqCst) < 2 {
                std::hint::spin_loop();
            }
            go.store(true, Ordering::SeqCst);
            let won: Vec<bool> = racers.into_iter().map(|r| r.join().unwrap()).collect();
            both += usize::from(won[0] && won[1]);
            neither += usize::from(!won[0] && !won[1]);
        }
        assert!(
            both == 0 && neither == 0,
            "two receivers at once, {TRIALS} trials: both claimed {both}, neither {neither}"
        );
    }

    #[test]
    fn reply() {
        let dir = TempDir::new();
        let now = now_ms();
        let mb = Mailbox::new(dir.path(), PROGRAM, 1, now);
        assert!(mb.write_reply("20261205T000001-blender-aaaa", false, "Load from Blender.dsa not found", &["w1"], 0.25, now));
        let r = read_json(&format!("{}/replies/20261205T000001-blender-aaaa.json", dir.path()));
        assert_eq!(r["format"], "dazblender-mailbox");
        assert_eq!(r["id"], "20261205T000001-blender-aaaa");
        assert_eq!(r["created"], utc(now));
        assert_eq!(r["ok"], false);
        assert_eq!(r["message"], "Load from Blender.dsa not found");
        assert_eq!(r["warnings"], json!(["w1"]));
        assert_eq!(r["seconds"], 0.25);
        assert_eq!(r["sender"], serde_json::from_str::<serde_json::Value>(PROGRAM).unwrap());
        assert!(!mb.write_reply("../escape", true, "x", &[], 0.0, now));
        assert_eq!(mb.last_error(), "not a request id: ../escape");
        assert!(!Path::new(&format!("{}/escape.json", dir.path())).exists());
    }

    #[test]
    fn strings_are_escaped() {
        let dir = TempDir::new();
        let mb = Mailbox::new(dir.path(), PROGRAM, 1, 0);
        let message = "quote \" backslash \\ new\nline tab\t bell\u{7} \u{e4}\u{4fe1}\u{7bb1} \u{1f600}";
        assert!(mb.write_reply("x", true, message, &["a\"b", "\u{1}"], 1.5, 0));
        let r = read_json(&format!("{}/replies/x.json", dir.path()));
        assert_eq!(r["message"], message);
        assert_eq!(r["warnings"], json!(["a\"b", "\u{1}"]));
        assert_eq!(r["seconds"], 1.5);
        assert_eq!(r["ok"], true);
    }

    #[test]
    fn a_folder_that_cannot_be_made_is_reported() {
        let dir = TempDir::new();
        let file = format!("{}/a-file", dir.path());
        write_file(&file, b"", None);
        let mb = Mailbox::new(&file, PROGRAM, 7, 0);
        assert!(!mb.write_presence(0));
        assert_eq!(mb.last_error(), format!("cannot create folder {}/presence", clean_path(&file)));
    }
}
