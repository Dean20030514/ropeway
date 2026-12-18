// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.mailbox`: the mailbox of one-click send (format/SPEC.md "Mailbox"), the Blender end and the sender's
//! side of both.
//!
//! A sender writes a MailboxRequest into the receiver's inbox; the receiver claims it by creating the empty marker
//! `<id>.claim` next to it with exclusive creation (exactly one creator wins, a sender withdrawing it included: a
//! rename or a delete is not exclusive on Windows), brings the package in, writes a MailboxReply and then removes the
//! request and its marker. Listening programs keep a MailboxPresence fresh. Every function takes the mailbox folder
//! (`root`) so tests can use their own; `default_root()` is the shared one.
//!
//! The rules both ends share (request ids, markers and claims, which files of an inbox are requests, UTC times, the
//! default folder) are the Daz Studio plugin's own, `dbb_mailbox::mailbox` (daz/plugin/mailbox, plan item 28). Paths
//! are joined as Python's `os.path.join` joins them (`crate::join_path`); times are seconds since 1970 as floats.

use crate::value::{Dict, Value};
use crate::{Error, Result, join_path, package, schema, text};
use dbb_mailbox::mailbox as core;
use std::ffi::OsString;
use std::fs;
use std::hash::{BuildHasher, Hasher, RandomState};
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const FORMAT: &str = schema::MAILBOX_FORMAT;
pub const VERSION: &str = schema::MAILBOX_VERSION;
pub const APPS: [&str; 2] = ["blender", "daz"];
/// The inbox folder of each app, in APPS' order
pub const INBOXES: [(&str, &str); 2] = [("blender", "to-blender"), ("daz", "to-daz")];
pub const ACTIONS: [&str; 1] = ["import_package"];
/// a listener rewrites its presence at least this often
pub const REFRESH_S: f64 = 5.0;
/// a presence older than this belongs to a program that ended
pub const STALE_S: f64 = 20.0;
/// a sender withdraws a request nobody claimed in this time
pub const CLAIM_WAIT_S: f64 = 10.0;
/// older requests are ignored
pub const MAX_AGE_S: f64 = 24.0 * 3600.0;
/// `<inbox>/<id>.claim`: whoever created it owns request `<id>`
pub const CLAIM: &str = core::CLAIM;
pub const ENV: &str = core::ENV;

/// `$DBB_MAILBOX` (`env`: its value, None when not set), else `<system temp>/DazBlenderBridge/mailbox`: the folder the
/// Daz Studio plugin finds, with "/" separators and long names.
pub fn default_root(env: Option<OsString>) -> String {
    core::default_root_from(env)
}

/// The ValueError for an app that is neither "blender" nor "daz" (`repr`: the app as Python's repr writes it)
pub fn app_error(repr: &str) -> Error {
    Error::Value(format!("app must be one of ('blender', 'daz'), not {repr}"))
}

fn inbox_of(app: &str) -> Result<&'static str> {
    INBOXES.iter().find(|(a, _)| *a == app).map(|(_, inbox)| *inbox).ok_or_else(|| app_error(&text::repr_str(app)))
}

fn now_ms() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as i64)
}

/// The current time in seconds since 1970, as `time.time()`
pub fn now() -> f64 {
    seconds(SystemTime::now())
}

/// A file time as seconds since 1970, as `os.stat` gives it (seconds plus nanoseconds times 1e-9)
fn seconds(t: SystemTime) -> f64 {
    match t.duration_since(UNIX_EPOCH) {
        Ok(d) => d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9,
        Err(e) => -(e.duration().as_secs() as f64 + f64::from(e.duration().subsec_nanos()) * 1e-9),
    }
}

/// C's round() then CPython's half-to-even correction (`_PyTime_RoundHalfEven`)
fn round_half_even(x: f64) -> f64 {
    let rounded = x.round();
    if (x - rounded).abs() == 0.5 { 2.0 * (x / 2.0).round() } else { rounded }
}

/// 0001-01-01T00:00:00Z and 9999-12-31T23:59:59Z, the range of Python's datetime
const FIRST_S: f64 = -62_135_596_800.0;
const LAST_S: f64 = 253_402_300_799.0;
/// 2**63
const TIME_T: f64 = 9_223_372_036_854_775_808.0;

/// The whole milliseconds `utc()` writes for `t`: as `datetime.fromtimestamp(t, timezone.utc)` takes it (microseconds
/// rounded half to even), then cut to milliseconds
fn timestamp_ms(t: f64) -> Result<i64> {
    if t.is_nan() {
        return Err(Error::Value("Invalid value NaN (not a number)".into()));
    }
    // Python's time_t is 64 bits: outside [-2**63, 2**63) (infinities included) an OverflowError
    if !(-TIME_T..TIME_T).contains(&t) {
        return Err(Error::Overflow("timestamp out of range for platform time_t".into()));
    }
    let mut whole = t.trunc();
    let mut us = round_half_even((t - whole) * 1e6);
    if us >= 1e6 {
        us -= 1e6;
        whole += 1.0;
    } else if us < 0.0 {
        us += 1e6;
        whole -= 1.0;
    }
    if !(FIRST_S..=LAST_S).contains(&whole) {
        return Err(Error::Value("timestamp out of range: datetime holds the years 1 to 9999".into()));
    }
    Ok(whole as i64 * 1000 + us as i64 / 1000)
}

/// UTC time `t` (seconds since 1970, None: now) as ISO 8601 with milliseconds and Z
pub fn utc(t: Option<f64>) -> Result<String> {
    Ok(core::utc(match t {
        None => now_ms(),
        Some(t) => timestamp_ms(t)?,
    }))
}

/// Days from 1970-01-01 to a date (H. Hinnant's days_from_civil)
fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn days_in_month(y: i64, m: i64) -> i64 {
    match m {
        2 if (y % 4 == 0 && y % 100 != 0) || y % 400 == 0 => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}

/// Seconds since 1970 of a UTC time as `utc()` and JavaScript's `toISOString()` write it: what
/// `datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()` gives for a date (YYYY-MM-DD), one separator
/// character, a time (HH, HH:MM, HH:MM:SS, then "." or "," and digits, cut to microseconds) and an offset (Z, +HH:MM,
/// -HH:MM, +HHMM). Other forms are a ValueError, a time without an offset too.
pub fn parse_utc(text: &str) -> Result<f64> {
    let s = text.replace('Z', "+00:00");
    let invalid = || Error::Value(format!("Invalid isoformat string: {}", text::repr_str(&s)));
    let c: Vec<char> = s.chars().collect();
    let mut i = 0;
    let digits = |i: &mut usize, n: usize| -> Option<i64> {
        let part = c.get(*i..*i + n)?;
        let mut v = 0;
        for ch in part {
            v = v * 10 + i64::from(ch.to_digit(10).filter(|_| ch.is_ascii_digit())?);
        }
        *i += n;
        Some(v)
    };
    let expect = |i: &mut usize, want: char| -> bool {
        let ok = c.get(*i) == Some(&want);
        *i += usize::from(ok);
        ok
    };
    let (y, mo, d) = (|| {
        let y = digits(&mut i, 4)?;
        expect(&mut i, '-').then_some(())?;
        let mo = digits(&mut i, 2)?;
        expect(&mut i, '-').then_some(())?;
        Some((y, mo, digits(&mut i, 2)?))
    })()
    .ok_or_else(invalid)?;
    i += 1; // the separator, any one character
    let hour = digits(&mut i, 2).ok_or_else(invalid)?;
    let (mut minute, mut second, mut us) = (0, 0, 0);
    if expect(&mut i, ':') {
        minute = digits(&mut i, 2).ok_or_else(invalid)?;
        if expect(&mut i, ':') {
            second = digits(&mut i, 2).ok_or_else(invalid)?;
            if matches!(c.get(i), Some('.' | ',')) {
                i += 1;
                let mut n = 0;
                while let Some(ch) = c.get(i).filter(|ch| ch.is_ascii_digit()) {
                    if n < 6 {
                        us = us * 10 + i64::from(ch.to_digit(10).unwrap_or(0));
                    }
                    n += 1;
                    i += 1;
                }
                for _ in n..6 {
                    us *= 10;
                }
            }
        }
    }
    let sign = match c.get(i) {
        Some('+') => 1,
        Some('-') => -1,
        _ => return Err(invalid()),
    };
    i += 1;
    let oh = digits(&mut i, 2).ok_or_else(invalid)?;
    expect(&mut i, ':');
    let om = digits(&mut i, 2).ok_or_else(invalid)?;
    if i != c.len() || om > 59 {
        return Err(invalid());
    }
    if oh > 23 {
        let offset = sign * (oh * 3600 + om * 60);
        let (days, secs) = (offset.div_euclid(86_400), offset.rem_euclid(86_400));
        let parts: Vec<String> = [("days", days), ("seconds", secs)]
            .iter()
            .filter(|(_, v)| *v != 0)
            .map(|(k, v)| format!("{k}={v}"))
            .collect();
        return Err(Error::Value(format!(
            "offset must be a timedelta strictly between -timedelta(hours=24) and timedelta(hours=24), not \
             datetime.timedelta({}).",
            parts.join(", ")
        )));
    }
    if y == 0 {
        return Err(Error::Value("year 0 is out of range".into()));
    }
    let range = |what: &str, v: i64, lo: i64, hi: i64| {
        if (lo..=hi).contains(&v) { Ok(()) } else { Err(Error::Value(format!("{what} must be in {lo}..{hi}"))) }
    };
    range("month", mo, 1, 12)?;
    if !(1..=days_in_month(y, mo)).contains(&d) {
        return Err(Error::Value("day is out of range for month".into()));
    }
    range("hour", hour, 0, 23)?;
    range("minute", minute, 0, 59)?;
    range("second", second, 0, 59)?;
    let secs = days_from_civil(y, mo, d) * 86_400 + hour * 3600 + minute * 60 + second - sign * (oh * 3600 + om * 60);
    // timedelta.total_seconds(): microseconds over 10**6
    Ok((i128::from(secs) * 1_000_000 + i128::from(us)) as f64 / 1e6)
}

/// A process-wide counter, so that two ids made in one microsecond still differ
static IDS: AtomicU64 = AtomicU64::new(0);

/// `<UTC now as YYYYMMDDTHHMMSS>-<app>-<8 random hex digits>`
pub fn new_id(app: &str) -> String {
    let stamp: String = core::utc(now_ms())[..19].chars().filter(|c| c.is_ascii_digit() || *c == 'T').collect();
    // RandomState's keys come from the operating system's random source
    let mut h = RandomState::new().build_hasher();
    h.write_u64(IDS.fetch_add(1, Ordering::Relaxed));
    h.write_u128(SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos()));
    h.write_u32(std::process::id());
    format!("{stamp}-{app}-{:08x}", h.finish() as u32)
}

/// `os.path.dirname(path)` for the paths joined here: everything before the last separator, without separators at its
/// end (unless it is only separators), or the drive (Windows)
fn dirname(path: &str) -> &str {
    let is_sep = |c: char| c == '/' || (cfg!(windows) && c == '\\');
    let drive = if cfg!(windows) && path.as_bytes().get(1) == Some(&b':') { 2 } else { 0 };
    let rest = &path[drive..];
    let Some(last) = rest.rfind(is_sep) else {
        return &path[..drive];
    };
    let head = &rest[..=last];
    let trimmed = head.trim_end_matches(is_sep);
    &path[..drive + if trimmed.is_empty() { head.len() } else { trimmed.len() }]
}

/// Validate `message` as a `record`, then write it: `<path>.tmp`, then renamed (readers only take *.json)
fn write(path: &str, record: &str, message: &Value) -> Result<()> {
    let errors = schema::validate_mailbox_message(message, record, true)?;
    if !errors.is_empty() {
        return Err(Error::Mailbox(format!("refusing to write an invalid {record}: {}", errors.join("; "))));
    }
    let folder = dirname(path);
    fs::create_dir_all(folder).map_err(|e| crate::io_error(e, folder))?;
    package::dump_json(message, path, false)
}

/// Read and validate a mailbox message (unknown fields allowed).
pub fn read_message(path: &str, record: &str) -> Result<Value> {
    let message = package::load_json(path).map_err(|e| match e {
        Error::Io { .. } | Error::Package { .. } => Error::MailboxRead { path: path.into(), cause: Box::new(e) },
        e => e,
    })?;
    let errors = schema::validate_mailbox_message(&message, record, false)?;
    if !errors.is_empty() {
        return Err(Error::Mailbox(format!("{path}: invalid {record}: {}", errors.join("; "))));
    }
    Ok(message)
}

fn dict(fields: Vec<(&str, Value)>) -> Value {
    let mut d = Dict::new();
    for (k, v) in fields {
        d.insert(k, v);
    }
    Value::Dict(d)
}

fn strs(xs: &[&str]) -> Value {
    Value::List(xs.iter().map(|x| Value::str(*x)).collect())
}

// ---------------------------------------------------------------- presence

pub fn presence_path(root: &str, app: &str, pid: i64) -> Result<String> {
    inbox_of(app)?;
    Ok(join_path(root, &["presence", &format!("{app}-{pid}.json")]))
}

/// Write (or refresh) a program's presence: `program` its Generator record, `started` None for now. Returns the
/// message.
pub fn write_presence(root: &str, app: &str, program: Value, pid: i64, started: Option<Value>, actions: Value)
-> Result<Value> {
    let now = Value::str(utc(None)?);
    let message = dict(vec![
        ("format", Value::str(FORMAT)),
        ("format_version", Value::str(VERSION)),
        ("program", program),
        ("pid", Value::Int(pid)),
        ("started", started.unwrap_or_else(|| now.clone())),
        ("updated", now),
        ("actions", actions),
    ]);
    write(&presence_path(root, app, pid)?, "MailboxPresence", &message)?;
    Ok(message)
}

/// Remove a presence: false when there was none (or it could not be removed)
pub fn remove_presence(root: &str, app: &str, pid: i64) -> Result<bool> {
    Ok(fs::remove_file(presence_path(root, app, pid)?).is_ok())
}

/// `needle in haystack` for what a record holds
fn contains(haystack: &Value, needle: &str) -> Result<bool> {
    Ok(match haystack {
        Value::Str(s) => s.contains(needle),
        Value::Dict(d) => d.contains(needle),
        Value::List(_) | Value::Arr(_) => haystack.items().iter().any(|v| v.as_str() == Some(needle)),
        v => return Err(Error::Type(format!("argument of type '{}' is not iterable", v.type_name()))),
    })
}

/// Fresh presences of `app` that handle import_package, in file name order; stale ones (older than `stale_s` at
/// `now`) are removed when `clean`, unreadable and invalid ones left out.
pub fn listeners(root: &str, app: &str, now: f64, stale_s: f64, clean: bool) -> Result<Vec<Value>> {
    inbox_of(app)?;
    let folder = join_path(root, &["presence"]);
    let Ok(entries) = fs::read_dir(&folder) else {
        return Ok(Vec::new());
    };
    let mut names: Vec<String> = entries.flatten().filter_map(|e| e.file_name().into_string().ok()).collect();
    names.sort();
    let prefix = format!("{app}-");
    let mut out = Vec::new();
    for name in names {
        if !(name.starts_with(&prefix) && name.ends_with(".json")) {
            continue;
        }
        let path = join_path(&folder, &[&name]);
        let message = match read_message(&path, "MailboxPresence") {
            Ok(m) => m,
            Err(Error::Mailbox(_) | Error::MailboxRead { .. } | Error::Value(_)) => continue,
            Err(e) => return Err(e),
        };
        let updated = crate::record::field(&message, "updated")?;
        let Some(updated) = updated.as_str() else {
            return Err(Error::Attribute(format!("'{}' object has no attribute 'replace'", updated.type_name())));
        };
        let Ok(at) = parse_utc(updated) else {
            continue;
        };
        if now - at > stale_s {
            if clean {
                let _ = fs::remove_file(&path);
            }
            continue;
        }
        if contains(crate::record::field(&message, "actions")?, "import_package")? {
            out.push(message);
        }
    }
    Ok(out)
}

/// The plugin versions of the presences `found` (from listeners()) that differ from `mine`, sorted. Both sides of one
/// release share a version: anything here means the two sides come from different releases.
pub fn other_versions(found: &[Value], mine: &Value) -> Result<Vec<String>> {
    let mut out: Vec<String> = Vec::new();
    for p in found {
        let version = crate::record::field(crate::record::field(p, "program")?, "plugin_version")?;
        let Some(version) = version.as_str() else {
            return Err(Error::Type(format!("plugin_version is a {}, not a str", version.type_name())));
        };
        if mine.as_str() != Some(version) && !out.iter().any(|v| v == version) {
            out.push(version.to_string());
        }
    }
    out.sort();
    Ok(out)
}

// ---------------------------------------------------------------- requests and replies

pub fn inbox_path(root: &str, to: &str) -> Result<String> {
    Ok(join_path(root, &[inbox_of(to)?]))
}

pub fn request_path(root: &str, to: &str, request_id: &str) -> Result<String> {
    Ok(join_path(&inbox_path(root, to)?, &[&format!("{request_id}.json")]))
}

pub fn reply_path(root: &str, request_id: &str) -> String {
    join_path(root, &["replies", &format!("{request_id}.json")])
}

/// `<inbox>/<id>.claim` for the request `<inbox>/<id>.json`
pub fn marker_path(request_file: &str) -> String {
    core::marker_path(request_file)
}

/// `<id>` of `<inbox>/<id>.json` or `<inbox>/<id>.claim`. On Windows a drive's colon ends a folder too, as in
/// ntpath.basename ("C:x.json" names x.json).
pub fn request_id_of(path: &str) -> String {
    let b = path.as_bytes();
    let drive = cfg!(windows) && b.len() >= 2 && b[0].is_ascii_alphabetic() && b[1] == b':';
    core::request_id_of(if drive { &path[2..] } else { path })
}

/// `os.path.abspath(path)`
fn abspath(path: &str) -> Result<String> {
    let cwd = || std::env::current_dir().map_err(|e| crate::io_error(e, "."));
    if cfg!(windows) {
        let p = if path.is_empty() { cwd()? } else { std::path::absolute(path).map_err(|e| crate::io_error(e, path))? };
        let p = p.to_string_lossy().into_owned();
        // ntpath.abspath normalizes first: no separator at the end, except after a root (C:\, \\server\share\)
        let ends_in_name = matches!(Path::new(&p).components().next_back(), Some(std::path::Component::Normal(_)));
        return Ok(if ends_in_name { p.trim_end_matches(['\\', '/']).to_string() } else { p });
    }
    // posixpath.abspath: normpath(join(os.getcwd(), path))
    let joined = if path.starts_with('/') {
        path.to_string()
    } else {
        let cwd = cwd()?.to_string_lossy().into_owned();
        if cwd.ends_with('/') { format!("{cwd}{path}") } else { format!("{cwd}/{path}") }
    };
    let slashes = if joined.starts_with("//") && !joined.starts_with("///") { 2 } else { 1 };
    let mut parts: Vec<&str> = Vec::new();
    for part in joined.split('/') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|p| *p != "..") => {
                parts.pop();
            }
            ".." => {}
            p => parts.push(p),
        }
    }
    Ok(format!("{}{}", "/".repeat(slashes), parts.join("/")))
}

/// A MailboxRequest about the package whose manifest (or folder) is `manifest`, from `sender` (a Generator record), its
/// id made for `app` ("blender" or "daz", the sending program)
pub fn new_request(manifest: &str, sender: Value, options: Value, action: Value, app: &str) -> Result<Value> {
    let mut manifest = abspath(manifest)?.replace('\\', "/");
    if !manifest.ends_with("/manifest.json") {
        manifest = format!("{}/manifest.json", manifest.trim_end_matches('/'));
    }
    Ok(dict(vec![
        ("format", Value::str(FORMAT)),
        ("format_version", Value::str(VERSION)),
        ("id", Value::str(new_id(app))),
        ("created", Value::str(utc(None)?)),
        ("sender", sender),
        ("action", action),
        ("manifest", Value::str(manifest)),
        ("options", options),
    ]))
}

/// Write a request for `to` ("blender" or "daz") about the package whose manifest (or folder) is `manifest`
pub fn send_request(root: &str, to: &str, manifest: &str, sender: Value, options: Value, app: &str) -> Result<Value> {
    let request = new_request(manifest, sender, options, Value::str("import_package"), app)?;
    let id = request.get("id").and_then(Value::as_str).unwrap_or_default().to_string();
    write(&request_path(root, to, &id)?, "MailboxRequest", &request)?;
    Ok(request)
}

/// Paths of the unclaimed requests in `inbox` ("blender" or "daz") not older than `max_age_s` at `now` (by file
/// time), oldest first (file time, then name): which files are requests is the plugin's rule (core::unclaimed).
pub fn pending(root: &str, inbox: &str, now: f64, max_age_s: f64, newest_first: bool) -> Result<Vec<String>> {
    let folder = inbox_path(root, inbox)?;
    let mut found: Vec<(f64, String)> = core::unclaimed(&folder)
        .into_iter()
        .map(|(time, name)| (seconds(time), name))
        .filter(|(time, _)| now - time <= max_age_s)
        .collect();
    found.sort_by(|a, b| a.0.total_cmp(&b.0).then_with(|| a.1.cmp(&b.1)));
    if newest_first {
        found.reverse();
    }
    Ok(found.into_iter().map(|(_, name)| join_path(&folder, &[&name])).collect())
}

/// Claim the request `<inbox>/<id>.json` by creating its marker: true when this receiver now owns it, false when
/// another receiver or a withdrawing sender was first, or the request is gone. The request stays in place until
/// finish().
pub fn claim(path: &str) -> bool {
    core::claim(path).is_some()
}

/// The request a receiver claimed. A MailboxError when it is not a valid request.
pub fn read_claimed(path: &str) -> Result<Value> {
    read_message(path, "MailboxRequest")
}

/// After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again).
pub fn finish(path: &str) {
    core::finish(path);
}

/// Remove an unclaimed request: true when it was removed, false when a receiver had claimed it (its reply may still
/// come). The sender takes the marker a receiver claims with, so exactly one of them wins.
pub fn withdraw(root: &str, to: &str, request_id: &str) -> Result<bool> {
    let path = request_path(root, to, request_id)?;
    let marker = core::marker_path(&path);
    if !core::take_marker(&marker) {
        return Ok(false);
    }
    let removed = fs::remove_file(&path).is_ok();
    let _ = fs::remove_file(&marker);
    Ok(removed)
}

/// True while a receiver holds the request's marker, and once the request is gone (handled or withdrawn).
pub fn is_claimed(root: &str, to: &str, request_id: &str) -> Result<bool> {
    let path = request_path(root, to, request_id)?;
    Ok(Path::new(&core::marker_path(&path)).exists() || !Path::new(&path).exists())
}

/// Write the MailboxReply to `request_id` from `sender` (a Generator record). Returns it.
pub fn write_reply(root: &str, request_id: &str, sender: Value, ok: bool, message: &str, warnings: &[String],
                   seconds: f64) -> Result<Value> {
    let reply = dict(vec![
        ("format", Value::str(FORMAT)),
        ("format_version", Value::str(VERSION)),
        ("id", Value::str(request_id)),
        ("created", Value::str(utc(None)?)),
        ("sender", sender),
        ("ok", Value::Bool(ok)),
        ("message", Value::str(message)),
        ("warnings", Value::List(warnings.iter().map(|w| Value::str(w.as_str())).collect())),
        ("seconds", Value::Float(seconds)),
    ]);
    write(&reply_path(root, request_id), "MailboxReply", &reply)?;
    Ok(reply)
}

/// The reply to `request_id`, or None when there is none yet. Removed after reading when `remove`.
pub fn read_reply(root: &str, request_id: &str, remove: bool) -> Result<Option<Value>> {
    let path = reply_path(root, request_id);
    if !Path::new(&path).exists() {
        return Ok(None);
    }
    let reply = read_message(&path, "MailboxReply")?;
    if remove {
        let _ = fs::remove_file(&path);
    }
    Ok(Some(reply))
}

/// How a request ended for wait()
#[derive(Clone, Debug)]
pub enum Fate {
    Replied(Value),
    /// nobody claimed it in time: removed
    Withdrawn,
    /// claimed, and no reply in time
    NoReply,
}

/// Wait for a request's fate: Replied, Withdrawn when nobody claimed it within `claim_timeout` (it is removed), or
/// NoReply when it was claimed but no reply came in `reply_timeout`. `clock` gives the time in seconds, `sleep`
/// pauses between looks; their errors end the wait.
pub fn wait(root: &str, to: &str, request_id: &str, claim_timeout: f64, reply_timeout: f64,
            clock: &mut dyn FnMut() -> Result<f64>, sleep: &mut dyn FnMut() -> Result<()>) -> Result<Fate> {
    let mut start = clock()?;
    let mut claimed = false;
    loop {
        if let Some(reply) = read_reply(root, request_id, true)? {
            return Ok(Fate::Replied(reply));
        }
        if !claimed {
            claimed = is_claimed(root, to, request_id)?;
            if !claimed && clock()? - start > claim_timeout {
                if withdraw(root, to, request_id)? {
                    return Ok(Fate::Withdrawn);
                }
                claimed = true;
            }
            if claimed {
                start = clock()?;
            }
        } else if clock()? - start > reply_timeout {
            return Ok(Fate::NoReply);
        }
        sleep()?;
    }
}

/// The ACTIONS a presence names by default
pub fn default_actions() -> Value {
    strs(&ACTIONS)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shared_with_the_plugin() {
        assert_eq!(core::FORMAT, FORMAT);
        assert_eq!(core::VERSION, VERSION);
        assert_eq!(core::MAX_AGE_MS as f64, MAX_AGE_S * 1000.0);
    }

    #[test]
    fn dirnames() {
        let sep = std::path::MAIN_SEPARATOR;
        assert_eq!(dirname(&format!("C:/m{sep}presence{sep}a.json")), format!("C:/m{sep}presence"));
        assert_eq!(dirname("/m//a.json"), "/m");
        assert_eq!(dirname("//a.json"), "//");
        assert_eq!(dirname("a.json"), "");
        if cfg!(windows) {
            assert_eq!(dirname("C:a.json"), "C:");
            assert_eq!(dirname("C:\\a.json"), "C:\\");
        }
    }

    #[test]
    fn half_even() {
        assert_eq!(round_half_even(0.5), 0.0);
        assert_eq!(round_half_even(1.5), 2.0);
        assert_eq!(round_half_even(2.5), 2.0);
        assert_eq!(round_half_even(-0.5), -0.0);
        assert_eq!(round_half_even(2.4), 2.0);
    }
}
