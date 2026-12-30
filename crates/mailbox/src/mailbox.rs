// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The mailbox's files (spec/MAILBOX.md, whose tree shows the folder), for both ends: the sender's side of a tool call
//! (`send`, `wait`) and of a package transfer (`send_package`), and the claims, replies and removals a receiver makes,
//! whether through a `Listener` (`listener.rs`) or by itself (Ropeway's Blender extension, through its Python binding).

use crate::text;
use crate::records;
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashSet};
use std::ffi::OsString;
use std::fs;
use std::hash::{BuildHasher, Hasher};
use std::io::{self, ErrorKind};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::thread::sleep;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const REFRESH_S: f64 = 5.0; // M6: a listener rewrites its presence at least this often
pub const STALE_S: f64 = 20.0; // M6: a presence older than this belongs to a program that ended
pub const CLAIM_WAIT_S: f64 = 10.0; // M9: a sender withdraws a request nobody claimed in this time
pub const SWEEP_AGE_S: f64 = 7200.0; // M14: leftovers older than this are removed
pub const MAX_AGE_S: f64 = 24.0 * 3600.0; // M18: receivers ignore older package requests (by file time)
pub const SHARED_SWEEP_AGE_S: f64 = 36.0 * 3600.0; // M14: package requests older than this are removed
pub const GONE_CHECK_S: f64 = 1.0; // how often a waiting sender looks at the receiver's presence
pub const MAX_RESULT_BYTES: u64 = 20 * 1024 * 1024;
pub const CLAIM: &str = ".claim";
pub const STOP: &str = ".stop"; // M17
pub const ENV: &str = "ROPEWAY_MAILBOX"; // M1: moves the mailbox
const RETRY_DELAYS: [f64; 6] = [0.01, 0.02, 0.05, 0.1, 0.2, 0.4]; // M2: sharing violations on Windows are retried

/// The programs a server talks to: its short name and the name written into presences (M6).
pub const APPS: [(&str, &str); 2] = [("daz", "DAZ Studio"), ("blender", "Blender")];

pub fn app_name(app: &str) -> &'static str {
    APPS.iter().find(|(a, _)| *a == app).map(|(_, n)| *n).expect("a known app")
}

/// A message that cannot be written or read.
#[derive(Debug)]
pub struct MailboxError(pub String);

impl std::fmt::Display for MailboxError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

/// The folder `ENV` names, else `<home>/.ropeway/mailbox` (M1).
pub fn default_root() -> PathBuf {
    root_from(|name| std::env::var_os(name))
}

/// `default_root()` with the environment `get` looks a variable up in.
pub fn root_from(get: impl Fn(&str) -> Option<OsString>) -> PathBuf {
    root_in(&home(), get)
}

/// `root_from()` for the user whose folder is `home`.
pub fn root_in(home: &Path, get: impl Fn(&str) -> Option<OsString>) -> PathBuf {
    match get(ENV).filter(|v| !v.is_empty()) {
        Some(folder) => absolute(Path::new(&folder)),
        None => home.join(".ropeway").join("mailbox"),
    }
}

/// The user's folder (M1): on Windows `%USERPROFILE%`, else the profile folder Windows names; elsewhere `$HOME`.
pub fn home() -> PathBuf {
    std::env::home_dir().filter(|p| !p.as_os_str().is_empty()).unwrap_or_else(|| PathBuf::from("."))
}

/// `path` as DAZ Script, Qt and the package manifests write paths: with "/".
pub fn slashed(path: &Path) -> String {
    let text = path.to_string_lossy();
    if cfg!(windows) { text.replace('\\', "/") } else { text.into_owned() }
}

/// `os.path.abspath`: absolute and normalised (no separator at its end), without resolving links.
pub fn absolute(path: &Path) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf()).components().collect()
}

// ---------------------------------------------------------------- time and ids

/// Seconds since the epoch, now.
pub fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// The date (year, month, day) of a day counted from 1970-01-01, proleptic Gregorian (Howard Hinnant's
/// civil_from_days); also the installer's event times.
pub fn civil(days: i64) -> (i64, u32, u32) {
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    let y = yoe + era * 400;
    (if m <= 2 { y + 1 } else { y }, m, d)
}

/// Days since 1970-01-01 of a date of the proleptic Gregorian calendar (days_from_civil): civil backwards.
pub fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = if m > 2 { m - 3 } else { m + 9 };
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

/// (date-time without fraction, microseconds) of `t` seconds since the epoch, UTC.
fn split_time(t: f64) -> (String, i64) {
    let micros = (t * 1e6).round() as i64;
    let secs = micros.div_euclid(1_000_000);
    let us = micros.rem_euclid(1_000_000);
    let (y, mo, d) = civil(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    (format!("{y:04}-{mo:02}-{d:02}T{:02}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60), us)
}

/// UTC time `t` as ISO 8601 with milliseconds and Z.
pub fn utc(t: f64) -> String {
    let (base, us) = split_time(t);
    format!("{base}.{:03}Z", us / 1000)
}

/// Seconds since the epoch of a time written by `utc()` or JavaScript's `toISOString()` (checked by records).
pub fn parse_utc(text: &str) -> Option<f64> {
    if !records::is_time(text) {
        return None;
    }
    let n = |r: std::ops::Range<usize>| text[r].parse::<i64>().ok();
    let days = days_from_civil(n(0..4)?, n(5..7)?, n(8..10)?);
    let mut t = (days * 86_400 + n(11..13)? * 3600 + n(14..16)? * 60 + n(17..19)?) as f64;
    let rest = &text[19..text.len() - 1];
    if let Some(frac) = rest.strip_prefix('.') {
        t += format!("0.{frac}").parse::<f64>().ok()?;
    }
    Some(t)
}

static COUNTER: AtomicU64 = AtomicU64::new(0);

/// `n` random bytes as hex, from the standard library's randomly keyed hasher (seeded by the operating system).
pub fn random_hex(n: usize) -> String {
    let mut out = String::new();
    while out.len() < n * 2 {
        let mut h = std::collections::hash_map::RandomState::new().build_hasher();
        h.write_u64(COUNTER.fetch_add(1, Ordering::Relaxed));
        h.write_u128(SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0));
        h.write_u32(std::process::id());
        out.push_str(&format!("{:016x}", h.finish()));
    }
    out.truncate(n * 2);
    out
}

/// A request id: the UTC time and 12 random hex digits.
fn new_id() -> String {
    let (base, _) = split_time(now().floor());
    let stamp: String = base.chars().filter(|c| *c != '-' && *c != ':').collect();
    format!("{stamp}-{}", random_hex(6))
}

/// `value` as text of at most `limit` characters; a longer one ends with an ellipsis (M13).
pub fn clip(value: &str, limit: usize) -> String {
    if text::len(value) <= limit {
        value.to_string()
    } else {
        let mut s: String = value.chars().take(limit - 1).collect();
        s.push('…');
        s
    }
}

/// A presence's `busy_reason` (M13) made safe to show: the kind and the known details, texts cut to their limits, at
/// most MAX_BUTTONS buttons. None when `value` is not an object with a text `kind`.
pub fn busy_reason(value: Option<&Value>) -> Option<Value> {
    let map = value?.as_object()?;
    let kind = map.get("kind")?.as_str().filter(|k| !k.is_empty())?;
    let mut out = Map::new();
    out.insert("kind".into(), json!(clip(kind, 40)));
    for (name, limit) in records::BUSY_LIMITS {
        if let Some(text) = map.get(name).and_then(Value::as_str) {
            out.insert(name.into(), json!(clip(text, limit)));
        }
    }
    if let Some(buttons) = map.get("buttons").and_then(Value::as_array) {
        let kept: Vec<Value> = buttons
            .iter()
            .filter(|b| b.is_string())
            .map(|b| json!(clip(&text::plain(b), records::MAX_BUTTON_CHARS)))
            .take(records::MAX_BUTTONS)
            .collect();
        out.insert("buttons".into(), Value::Array(kept));
    }
    Some(Value::Object(out))
}

// ---------------------------------------------------------------- files

/// Run `op`, retrying a sharing violation (a scanner or reader holding the file on Windows).
pub(crate) fn retry<T>(op: impl FnMut() -> io::Result<T>) -> io::Result<T> {
    retry_with(&RETRY_DELAYS, op)
}

/// What Python's PermissionError covers on Windows, which the Python mailbox retried: access denied (5), and the
/// sharing (32) and lock (33) violations of a file another program holds open.
fn is_held(e: &io::Error) -> bool {
    e.kind() == ErrorKind::PermissionDenied || matches!(e.raw_os_error(), Some(5 | 32 | 33))
}

pub(crate) fn retry_with<T>(delays: &[f64], mut op: impl FnMut() -> io::Result<T>) -> io::Result<T> {
    for delay in delays {
        match op() {
            Err(e) if is_held(&e) => sleep(Duration::from_secs_f64(*delay)),
            other => return other,
        }
    }
    op()
}

fn with_suffix(path: &Path, suffix: &str) -> PathBuf {
    let mut s = path.as_os_str().to_os_string();
    s.push(suffix);
    PathBuf::from(s)
}

/// Write a message as `<path>.tmp`, then rename it over `path` (M2). Refuses invalid messages.
pub fn write_message(path: &Path, record: &str, message: &Value) -> Result<(), MailboxError> {
    let errors = records::validate(message, record, true);
    if !errors.is_empty() {
        return Err(MailboxError(format!("refusing to write an invalid {record}: {}", errors.join("; "))));
    }
    let io = |e: io::Error| MailboxError(format!("cannot write {}: {e}", path.display()));
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(io)?;
    }
    let tmp = with_suffix(path, ".tmp");
    fs::write(&tmp, message.to_string().as_bytes()).map_err(io)?;
    retry(|| fs::rename(&tmp, path)).map_err(io)
}

/// Read and check a message; unknown fields are allowed (M3).
pub fn read_message(path: &Path, record: &str) -> Result<Value, MailboxError> {
    let raw = retry(|| fs::read(path)).map_err(|e| MailboxError(format!("cannot read {}: {e}", path.display())))?;
    if raw.starts_with(b"\xef\xbb\xbf") {
        return Err(MailboxError(format!("{}: starts with a UTF-8 byte order mark", path.display())));
    }
    let text = String::from_utf8(raw).map_err(|e| MailboxError(format!("{}: not UTF-8 JSON: {e}", path.display())))?;
    let message: Value =
        serde_json::from_str(&text).map_err(|e| MailboxError(format!("{}: not UTF-8 JSON: {e}", path.display())))?;
    let errors = records::validate(&message, record, false);
    if !errors.is_empty() {
        return Err(MailboxError(format!("{}: invalid {record}: {}", path.display(), errors.join("; "))));
    }
    Ok(message)
}

pub(crate) fn remove(path: &Path) -> bool {
    retry(|| fs::remove_file(path)).is_ok()
}

// ---------------------------------------------------------------- paths

/// The presence of the program `app`-`pid` (M6).
pub fn presence_path(root: &Path, app: &str, pid: i64) -> PathBuf {
    root.join("presence").join(format!("{app}-{pid}.json"))
}

/// Where the program `app`-`pid` gets its tool calls (M4).
pub fn inbox_path(root: &Path, app: &str, pid: i64) -> PathBuf {
    root.join("inbox").join(format!("{app}-{pid}"))
}

/// Where every instance of `app` gets packages (M4).
pub fn package_inbox(root: &Path, app: &str) -> PathBuf {
    root.join("inbox").join(app)
}

/// Where packages for `app` that no instance of it took wait for its user (M20).
pub fn unsent_box(root: &Path, app: &str) -> PathBuf {
    root.join("unsent").join(app)
}

pub fn request_path(root: &Path, app: &str, pid: i64, request_id: &str) -> PathBuf {
    inbox_path(root, app, pid).join(format!("{request_id}.json"))
}

/// `<inbox>/<id>.claim` for `<inbox>/<id>.json`.
pub fn marker_path(request_file: &Path) -> PathBuf {
    request_file.with_extension("claim")
}

/// `<inbox>/<id>.stop` (M17).
pub fn stop_path(root: &Path, app: &str, pid: i64, request_id: &str) -> PathBuf {
    inbox_path(root, app, pid).join(format!("{request_id}{STOP}"))
}

pub fn reply_path(root: &Path, request_id: &str) -> PathBuf {
    root.join("replies").join(format!("{request_id}.json"))
}

pub fn results_dir(root: &Path, request_id: &str) -> PathBuf {
    root.join("results").join(request_id)
}

/// The request id of `<inbox>/<id>.json` or `<inbox>/<id>.claim`.
pub fn request_id_of(path: &Path) -> String {
    let name = path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    for suffix in [".json", CLAIM] {
        if let Some(id) = name.strip_suffix(suffix) {
            return id.to_string();
        }
    }
    name
}

/// Create `marker` exclusively (M7). True when this call created it; false when it already existed, or the inbox
/// itself is gone.
pub(crate) fn take_marker(marker: &Path) -> bool {
    fs::OpenOptions::new().write(true).create_new(true).open(marker).is_ok()
}

/// Claim the request `<inbox>/<id>.json` (M7): true when this receiver now owns it, false when another receiver or a
/// withdrawing sender was first, or the request is gone.
pub fn claim(path: &Path) -> bool {
    let marker = marker_path(path);
    if !take_marker(&marker) {
        return false;
    }
    if !path.exists() {
        remove(&marker); // withdrawn and its marker removed before we created ours
        return false;
    }
    true
}

/// After the reply: remove the request, then its marker (M7, M11).
pub fn release(path: &Path) {
    remove(path);
    remove(&marker_path(path));
}

/// The requests in the folder `inbox` that have no marker, oldest first (file time, then name; M7), not older than
/// `max_age_s` when that is given (M18). Only plain files that are not hidden and are named `<id>.json`.
pub fn unclaimed(inbox: &Path, max_age_s: Option<f64>) -> Vec<PathBuf> {
    let Ok(entries) = fs::read_dir(inbox) else {
        return Vec::new();
    };
    let names: Vec<String> = entries.filter_map(|e| e.ok()?.file_name().into_string().ok()).collect();
    let claimed: HashSet<&str> = names.iter().filter_map(|n| n.strip_suffix(CLAIM)).collect();
    let now = SystemTime::now();
    let mut found = Vec::new();
    for name in &names {
        let Some(id) = name.strip_suffix(".json") else {
            continue;
        };
        if !records::is_id(id) || claimed.contains(id) {
            continue;
        }
        let path = inbox.join(name);
        let Ok(meta) = fs::metadata(&path) else {
            continue; // handled or withdrawn meanwhile
        };
        let Ok(time) = meta.modified() else {
            continue;
        };
        // a time in the future (a clock set back) counts as new
        let age = now.duration_since(time).map_or(0.0, |d| d.as_secs_f64());
        if meta.is_file() && !is_hidden(&meta) && max_age_s.is_none_or(|max| age <= max) {
            found.push((time, name.clone(), path));
        }
    }
    found.sort();
    found.into_iter().map(|(_, _, p)| p).collect()
}

/// DAZ Script's folder listing leaves hidden files out, so this one does too.
fn is_hidden(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 2 != 0
    }
    #[cfg(not(windows))]
    {
        let _ = meta;
        false
    }
}

// ---------------------------------------------------------------- the sender's side

/// Fresh presences of `app` that run tools, oldest first. Stale or unreadable ones are removed when `clean` (M6).
pub fn listeners(root: &Path, app: &str, clean: bool) -> Vec<Value> {
    listeners_at(root, app, records::RUN_TOOL, now(), clean)
}

/// `listeners` for the program's instances that take packages.
pub fn package_listeners(root: &Path, app: &str, clean: bool) -> Vec<Value> {
    listeners_at(root, app, records::IMPORT_PACKAGE, now(), clean)
}

/// The presences of `app` that list `action`, as seen at time `now` (seconds since the epoch).
pub fn listeners_at(root: &Path, app: &str, action: &str, now: f64, clean: bool) -> Vec<Value> {
    let folder = root.join("presence");
    let Ok(entries) = fs::read_dir(&folder) else {
        return Vec::new();
    };
    let mut names: Vec<String> =
        entries.filter_map(|e| e.ok()).filter_map(|e| e.file_name().into_string().ok()).collect();
    names.sort();
    let prefix = format!("{app}-");
    let mut found = Vec::new();
    for name in names {
        if !(name.starts_with(&prefix) && name.ends_with(".json")) {
            continue;
        }
        let path = folder.join(&name);
        let (message, age) = match read_message(&path, "Presence") {
            Ok(m) => match m["updated"].as_str().and_then(parse_utc) {
                Some(t) => {
                    let age = now - t;
                    (Some(m), age)
                }
                None => (None, STALE_S + 1.0),
            },
            Err(_) => (None, STALE_S + 1.0),
        };
        if age > STALE_S {
            if clean {
                remove(&path);
            }
            continue;
        }
        found.extend(message.filter(|m| {
            name == format!("{app}-{}.json", m["pid"])
                && m["program"]["app"] == app_name(app)
                && m["actions"].as_array().is_some_and(|a| a.iter().any(|a| a == action))
        }));
    }
    found.sort_by(|a, b| {
        let key = |m: &Value| (m["started"].as_str().unwrap_or_default().to_string(), m["pid"].as_i64().unwrap_or(0));
        key(a).cmp(&key(b))
    });
    found
}

/// The plugin versions of the presences `found` that differ from `mine`, sorted: anything here means the two ends of a
/// package transfer come from different releases.
pub fn other_versions(found: &[Value], mine: &str) -> Vec<String> {
    let versions = found.iter().filter_map(|p| p["program"]["plugin_version"].as_str()).filter(|v| *v != mine);
    versions.map(str::to_string).collect::<BTreeSet<_>>().into_iter().collect()
}

/// Whether the program `app`-`pid` takes tool calls now (M6).
pub fn is_listening(root: &Path, app: &str, pid: i64) -> bool {
    is_listening_at(root, app, pid, now())
}

fn is_listening_at(root: &Path, app: &str, pid: i64, now: f64) -> bool {
    listeners_at(root, app, records::RUN_TOOL, now, false).iter().any(|p| p["pid"].as_i64() == Some(pid))
}

/// Write a request for the program `app`-`pid` (M8). Returns it.
pub fn send(
    root: &Path,
    app: &str,
    pid: i64,
    tool: &str,
    arguments: &Value,
    sender: &Value,
    timeout_s: f64,
) -> Result<Value, MailboxError> {
    let t = now();
    let request = json!({
        "format": records::FORMAT, "format_version": records::VERSION, "id": new_id(), "created": utc(t),
        "sender": sender, "sender_pid": std::process::id(), "action": records::RUN_TOOL,
        "deadline": utc(t + timeout_s), "tool": tool, "arguments": arguments,
    });
    let id = request["id"].as_str().unwrap_or_default().to_string();
    write_message(&request_path(root, app, pid, &id), "Request", &request)?;
    Ok(request)
}

/// Write a request to bring in the package whose manifest (or folder) is `manifest`, for whichever instance of `app`
/// takes it first (M4, M18). Returns it.
pub fn send_package(root: &Path, app: &str, manifest: &Path, options: &Value, sender: &Value) -> Result<Value, MailboxError> {
    let mut manifest = slashed(&absolute(manifest));
    if !manifest.ends_with("/manifest.json") {
        manifest = format!("{}/manifest.json", manifest.trim_end_matches('/'));
    }
    let request = json!({
        "format": records::FORMAT, "format_version": records::VERSION, "id": new_id(), "created": utc(now()),
        "sender": sender, "sender_pid": std::process::id(), "action": records::IMPORT_PACKAGE, "manifest": manifest,
        "options": options,
    });
    let id = request["id"].as_str().unwrap_or_default().to_string();
    write_message(&package_inbox(root, app).join(format!("{id}.json")), "Request", &request)?;
    Ok(request)
}

/// `withdraw_file` for a tool call.
pub fn withdraw(root: &Path, app: &str, pid: i64, request_id: &str) -> bool {
    withdraw_file(&request_path(root, app, pid, request_id))
}

/// Remove the unclaimed request `<inbox>/<id>.json` (M9). False when a receiver had claimed it already: the sender
/// takes the same marker a receiver claims with, so exactly one of them wins (M7).
pub fn withdraw_file(path: &Path) -> bool {
    let marker = marker_path(path);
    if !take_marker(&marker) {
        return false;
    }
    let removed = remove(path);
    remove(&marker);
    removed
}

/// Move the unclaimed package request `request_id` out of the inbox into `unsent_box`, where no listener takes it (M20):
/// its sender takes the marker first, as for a withdrawal. `orphan`: also one that is claimed, by a receiver that is
/// gone. False when a receiver has it, or it was handled.
pub fn set_aside(root: &Path, app: &str, request_id: &str, orphan: bool) -> bool {
    let name = format!("{request_id}.json");
    let from = package_inbox(root, app).join(&name);
    let marker = marker_path(&from);
    if !take_marker(&marker) && !(orphan && marker.exists()) {
        return false;
    }
    let folder = unsent_box(root, app);
    let moved = fs::create_dir_all(&folder).is_ok() && retry(|| fs::rename(&from, folder.join(&name))).is_ok();
    remove(&marker);
    moved
}

/// Offer the package `manifest` no longer (M20): it was loaded, or is about to be written again. Returns the count.
pub fn forget_unsent(root: &Path, app: &str, manifest: &Path) -> usize {
    let plain = |text: &str| text.replace('\\', "/").to_lowercase();
    let gone = plain(&slashed(&absolute(manifest)));
    let is_it = |path: &PathBuf| {
        read_message(path, "Request").is_ok_and(|m| m["manifest"].as_str().is_some_and(|named| plain(named) == gone))
    };
    unclaimed(&unsent_box(root, app), None).iter().filter(|path| is_it(path) && withdraw_file(path)).count()
}

/// Ask the receiver to stop request `request_id` (M17): its `.stop` marker, made only while the request is still
/// there (a finished one would leave the marker behind). True when the marker exists afterwards.
pub fn request_stop(root: &Path, app: &str, pid: i64, request_id: &str) -> bool {
    let marker = stop_path(root, app, pid, request_id);
    if !request_path(root, app, pid, request_id).exists() {
        return marker.exists();
    }
    retry(|| fs::OpenOptions::new().write(true).create(true).truncate(false).open(&marker).map(|_| ())).is_ok()
}

/// Remove the `.stop` marker of a request that ended (M17).
pub fn clear_stop(root: &Path, app: &str, pid: i64, request_id: &str) {
    let marker = stop_path(root, app, pid, request_id);
    if marker.exists() {
        remove(&marker);
    }
}

/// `is_claimed_file` for a tool call.
pub fn is_claimed(root: &Path, app: &str, pid: i64, request_id: &str) -> bool {
    is_claimed_file(&request_path(root, app, pid, request_id))
}

/// Whether the request `<inbox>/<id>.json` has a marker or is gone (M9).
pub fn is_claimed_file(path: &Path) -> bool {
    marker_path(path).exists() || !path.exists()
}

/// The reply to `request_id`, removed from the mailbox, or None when there is none yet.
pub fn take_reply(root: &Path, request_id: &str) -> Result<Option<Value>, MailboxError> {
    let reply = read_reply(root, request_id)?;
    if reply.is_some() {
        remove(&reply_path(root, request_id));
    }
    Ok(reply)
}

/// The reply to `request_id`, left in the mailbox, or None when there is none yet.
pub fn read_reply(root: &Path, request_id: &str) -> Result<Option<Value>, MailboxError> {
    let path = reply_path(root, request_id);
    if !path.exists() {
        return Ok(None);
    }
    let reply = read_message(&path, "Reply")?;
    if reply["id"] != request_id {
        return Err(MailboxError(format!(
            "{}: reply id {} does not match",
            path.display(),
            reply["id"]
        )));
    }
    Ok(Some(reply))
}

/// What a receiver answers (M11, M15).
#[derive(Debug, Clone, PartialEq)]
pub enum Outcome {
    /// the reply's content blocks (an array; anything else is an invalid result)
    Content(Value),
    /// an Error code and its message
    Error(String, String),
}

impl Outcome {
    /// One line for the user: what a package transfer says (M18).
    pub fn line(ok: bool, message: &str) -> Outcome {
        if ok {
            Outcome::Content(json!([{"type": "text", "text": message}]))
        } else {
            Outcome::Error("failed".into(), message.into())
        }
    }
}

/// The Reply to request `id` (M11). `warnings` go only into the reply to a package request.
#[allow(clippy::too_many_arguments)]
pub fn reply(id: &str, action: &str, program: &Value, pid: i64, outcome: &Outcome, warnings: &[String], seconds: f64) -> Value {
    let (ok, content, error) = match outcome {
        Outcome::Content(content) => (true, content.clone(), Value::Null),
        Outcome::Error(code, message) => (false, json!([]), json!({"code": code, "message": message})),
    };
    let mut reply = json!({
        "format": records::FORMAT, "format_version": records::VERSION, "id": id, "created": utc(now()),
        "action": action, "program": program, "pid": pid, "ok": ok, "content": content, "error": error,
    });
    if action == records::IMPORT_PACKAGE {
        reply["warnings"] = json!(warnings);
    }
    reply["seconds"] = json!((seconds * 1000.0).round() / 1000.0);
    reply
}

/// The line for the user in the reply to a package request (M18): its text block, or its error's message.
pub fn reply_text(reply: &Value) -> String {
    let texts = reply["content"].as_array().into_iter().flatten().filter_map(|block| block["text"].as_str());
    match reply["error"]["message"].as_str() {
        Some(message) => message.to_string(),
        None => texts.collect::<Vec<_>>().join("\n"),
    }
}

/// Write `reply` where the sender looks for it.
pub fn write_reply(root: &Path, reply: &Value) -> Result<(), MailboxError> {
    let id = reply["id"].as_str().unwrap_or_default();
    if !records::is_id(id) {
        return Err(MailboxError(format!("not a request id: {id}")));
    }
    write_message(&reply_path(root, id), "Reply", reply)
}

/// What became of a request sent with `send` (M9 and M10).
pub enum Fate {
    Replied(Value),
    /// nobody claimed it within the claim timeout; it was withdrawn
    Unclaimed,
    /// the receiver's presence went away: withdrawn when still unclaimed, else (`claimed`) it stayed away for longer than
    /// it takes to write it again after the computer slept
    Gone { claimed: bool },
    /// claimed, but no reply within the timeout
    Timeout,
    /// the receiver is done with it and left no reply: it could not write one, or dropped the request
    Unanswered,
    /// `cancelled()` became true: withdrawn when still unclaimed, else (`claimed`) it may still be running
    Cancelled { claimed: bool },
}

/// Wait for the fate of a request sent with `send`.
#[allow(clippy::too_many_arguments)]
pub fn wait(
    root: &Path,
    app: &str,
    pid: i64,
    request_id: &str,
    timeout_s: f64,
    claim_timeout: f64,
    cancelled: &dyn Fn() -> bool,
    poll: f64,
) -> Result<Fate, MailboxError> {
    let start = Instant::now();
    let clock = Clock {
        elapsed: &|| start.elapsed().as_secs_f64(),
        now: &now,
        sleep: &|s| sleep(Duration::from_secs_f64(s)),
    };
    wait_with(root, app, pid, request_id, timeout_s, claim_timeout, cancelled, poll, &withdraw, &clock)
}

pub(crate) type Withdraw = dyn Fn(&Path, &str, i64, &str) -> bool;

/// The time a wait goes by; the tests turn their own.
pub(crate) struct Clock<'a> {
    /// seconds since the wait began
    pub elapsed: &'a dyn Fn() -> f64,
    /// seconds since the epoch, for the presences' age
    pub now: &'a dyn Fn() -> f64,
    pub sleep: &'a dyn Fn(f64),
}

/// `wait` with the given withdrawal (the tests' negative controls give one that never withdraws) and clock.
#[allow(clippy::too_many_arguments)]
pub(crate) fn wait_with(
    root: &Path,
    app: &str,
    pid: i64,
    request_id: &str,
    timeout_s: f64,
    claim_timeout: f64,
    cancelled: &dyn Fn() -> bool,
    poll: f64,
    withdraw: &Withdraw,
    clock: &Clock<'_>,
) -> Result<Fate, MailboxError> {
    let mut claimed = false;
    let mut next_check = GONE_CHECK_S;
    let mut missed: Option<f64> = None; // when the presence was first found missing, for a claimed request
    let (mut t, mut last) = (0.0, 0.0);
    loop {
        if let Some(reply) = take_reply(root, request_id)? {
            return Ok(Fate::Replied(reply));
        }
        // the time waited: a computer that slept counts as one refresh interval, the program slept too
        let elapsed = (clock.elapsed)();
        t += (elapsed - last).min(REFRESH_S);
        last = elapsed;
        if !claimed {
            claimed = is_claimed(root, app, pid, request_id);
        }
        if cancelled() {
            // a receiver that claimed it meanwhile wins the marker (M7): then it is running
            let claimed = claimed || !withdraw(root, app, pid, request_id);
            return Ok(Fate::Cancelled { claimed });
        }
        if !claimed && t > claim_timeout {
            if withdraw(root, app, pid, request_id) {
                return Ok(Fate::Unclaimed);
            }
            claimed = true;
        }
        if t > timeout_s {
            if !claimed && withdraw(root, app, pid, request_id) {
                return Ok(Fate::Unclaimed);
            }
            return Ok(Fate::Timeout);
        }
        if t >= next_check {
            next_check = t + GONE_CHECK_S;
            let request = request_path(root, app, pid, request_id);
            let listening = is_listening_at(root, app, pid, (clock.now)());
            let ended = if claimed && !request.exists() && !marker_path(&request).exists() {
                Some(Fate::Unanswered)
            } else if listening {
                missed = None;
                None
            } else if !claimed {
                Some(Fate::Gone { claimed: !withdraw(root, app, pid, request_id) })
            } else {
                (t - *missed.get_or_insert(t) > REFRESH_S).then_some(Fate::Gone { claimed })
            };
            if let Some(fate) = ended {
                return Ok(take_reply(root, request_id)?.map_or(fate, Fate::Replied));
            }
        }
        (clock.sleep)(poll);
    }
}

/// The file an image block of reply `request_id` names, confined to its results folder (M12).
pub fn result_path(root: &Path, request_id: &str, name: &str) -> Result<PathBuf, MailboxError> {
    let quoted = text::quote(name);
    if !records::is_file_name(name) {
        return Err(MailboxError(format!("result file {quoted} is not a plain file name")));
    }
    let folder = results_dir(root, request_id);
    let path = folder.join(name);
    if let (Ok(real_folder), Ok(real_path)) = (fs::canonicalize(&folder), fs::canonicalize(&path)) {
        if real_path.parent() != Some(real_folder.as_path()) {
            return Err(MailboxError(format!("result file {quoted} is outside the results folder")));
        }
        return Ok(real_path);
    }
    Ok(path)
}

pub fn read_result(root: &Path, request_id: &str, name: &str) -> Result<Vec<u8>, MailboxError> {
    read_result_at_most(root, request_id, name, MAX_RESULT_BYTES)
}

pub(crate) fn read_result_at_most(root: &Path, request_id: &str, name: &str, max: u64) -> Result<Vec<u8>, MailboxError> {
    let path = result_path(root, request_id, name)?;
    let quoted = text::quote(name);
    let io = |e: io::Error| MailboxError(format!("cannot read result file {quoted}: {e}"));
    let size = fs::metadata(&path).map_err(io)?.len();
    if size > max {
        return Err(MailboxError(format!("result file {quoted} has {size} bytes, more than {max}")));
    }
    retry(|| fs::read(&path)).map_err(io)
}

pub fn remove_results(root: &Path, request_id: &str) {
    let _ = fs::remove_dir_all(results_dir(root, request_id));
}

/// Remove what timeouts, cancellations and crashes left behind (M14). Returns the count.
pub fn sweep(root: &Path) -> usize {
    sweep_older(root, SWEEP_AGE_S, SHARED_SWEEP_AGE_S)
}

/// `sweep` with the given ages: `shared_age_s` for the inboxes all instances of a program share, `age_s` for the rest.
pub(crate) fn sweep_older(root: &Path, age_s: f64, shared_age_s: f64) -> usize {
    let now = SystemTime::now();
    let old = |path: &Path, age_s: f64| {
        fs::metadata(path)
            .and_then(|m| m.modified())
            .ok()
            .and_then(|t| now.duration_since(t).ok())
            .is_some_and(|d| d.as_secs_f64() > age_s)
    };
    let names = |folder: &Path| -> Vec<String> {
        fs::read_dir(folder)
            .map(|e| e.filter_map(|x| x.ok()).filter_map(|x| x.file_name().into_string().ok()).collect())
            .unwrap_or_default()
    };
    let mut removed = 0;
    for (folder, kind) in [("replies", "file"), ("results", "dir"), ("presence", "tmp")] {
        let base = root.join(folder);
        for name in names(&base) {
            let path = base.join(&name);
            if kind == "tmp" && !name.ends_with(".tmp") {
                continue;
            }
            if !old(&path, age_s) {
                continue;
            }
            if kind == "dir" {
                let _ = fs::remove_dir_all(&path);
                removed += 1;
            } else if remove(&path) {
                removed += 1;
            }
        }
    }
    let (inbox, unsent) = (root.join("inbox"), root.join("unsent"));
    let boxes = names(&inbox).into_iter().map(|bx| (inbox.join(&bx), bx));
    for (folder, bx) in boxes.chain(APPS.iter().map(|(app, _)| (unsent.join(app), app.to_string()))) {
        let age_s = if APPS.iter().any(|(app, _)| *app == bx) { shared_age_s } else { age_s };
        for name in names(&folder) {
            let path = folder.join(&name);
            if (name.ends_with(".tmp") || name.ends_with(".json") || name.ends_with(CLAIM) || name.ends_with(STOP))
                && old(&path, age_s)
                && remove(&path)
            {
                removed += 1;
            }
        }
    }
    removed
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn times_round_trip() {
        assert_eq!(utc(0.0), "1970-01-01T00:00:00.000Z");
        assert_eq!(utc(1_765_406_519.123_9), "2025-12-10T22:41:59.123Z");
        assert_eq!(parse_utc("2025-12-10T22:41:59.123Z"), Some(1_765_406_519.123));
        assert_eq!(parse_utc("2025-12-10T22:41:59Z"), Some(1_765_406_519.0));
        assert_eq!(parse_utc("2025-12-10 22:41:59Z"), None);
    }

    #[test]
    fn days_and_dates() {
        for (y, m, d) in [(1970, 1, 1), (2000, 3, 1), (2024, 2, 29), (2026, 12, 11), (2100, 12, 31), (1600, 1, 1)] {
            assert_eq!(civil(days_from_civil(y, m.into(), d.into())), (y, m, d));
        }
        assert_eq!(days_from_civil(2026, 12, 11), 20_798); // 56 years with 14 leap days, then 344 days
        assert_eq!(civil(-1), (1969, 12, 31));
    }

    #[test]
    fn ids_and_clips() {
        let id = new_id();
        assert!(records::is_id(&id) && id.len() == 15 + 1 + 12, "{id}");
        assert_ne!(random_hex(8), random_hex(8));
        assert_eq!(clip("abcdef", 4), "abc…");
        assert_eq!(marker_path(Path::new("a/b.json")), PathBuf::from("a/b.claim"));
        assert_eq!(request_id_of(Path::new("C:/m/inbox/daz/20261205T000000-0a.json")), "20261205T000000-0a");
        assert_eq!(request_id_of(Path::new("C:/m/inbox/daz/x.y.claim")), "x.y");
        assert_eq!(request_id_of(Path::new("x")), "x");
        // characters, never half of one: an emoji is one
        assert_eq!(clip("ab\u{1F600}cd", 4), "ab\u{1F600}…");
        assert_eq!(clip("ab\u{1F600}cd", 3), "ab…");
        assert_eq!(clip("ab\u{1F600}cd", 5), "ab\u{1F600}cd");
    }

    #[test]
    fn the_folder_of_the_environment() {
        // rule M1: an empty value counts as not set, and without one it is a folder under the user's own
        let from = |set: &[(&str, &str)]| {
            root_from(|name| set.iter().find(|(n, _)| *n == name).map(|(_, v)| OsString::from(v)))
        };
        let shown = |p: PathBuf| slashed(&p);
        let at = |p: &str| shown(absolute(Path::new(p)));
        assert_eq!(shown(from(&[("ROPEWAY_MAILBOX", "/r/")])), at("/r")); // one folder, one text
        assert_eq!(shown(root_in(Path::new("/u"), |_| None)), "/u/.ropeway/mailbox");
        assert_eq!(shown(from(&[("ROPEWAY_MAILBOX", "/a/../b/./c")])), at(if cfg!(windows) { "/b/c" } else { "/a/../b/c" }));
        let default = shown(from(&[]));
        assert!(default.ends_with("/.ropeway/mailbox"), "{default}");
        assert_eq!(default, shown(from(&[("ROPEWAY_MAILBOX", "")])));
        let home = if cfg!(windows) { "USERPROFILE" } else { "HOME" };
        let home = std::env::var(home).expect("the tests' home folder").replace('\\', "/");
        assert_eq!(default, format!("{home}/.ropeway/mailbox"));
        // not where packaged (MSIX) clients may redirect
        let temp = slashed(&std::env::temp_dir()).to_lowercase();
        assert!(!default.to_lowercase().starts_with(&temp) && !default.to_lowercase().contains("appdata"));
    }

    fn scratch(name: &str) -> PathBuf {
        let root = std::env::temp_dir().join(format!("dbmcp-unit-{name}-{}", random_hex(6)));
        fs::create_dir_all(inbox_path(&root, "daz", 7)).unwrap();
        root
    }

    #[test]
    fn stop_markers() {
        // rule M17: the marker is made only beside a request that is still there, and cleared once it ended
        let root = scratch("stop");
        assert!(!request_stop(&root, "daz", 7, "r1"), "no request: no marker");
        assert!(!stop_path(&root, "daz", 7, "r1").exists());
        fs::write(request_path(&root, "daz", 7, "r1"), "{}").unwrap();
        assert!(request_stop(&root, "daz", 7, "r1"));
        assert!(request_stop(&root, "daz", 7, "r1"), "asking twice does no harm");
        assert_eq!(stop_path(&root, "daz", 7, "r1"), inbox_path(&root, "daz", 7).join("r1.stop"));
        assert!(stop_path(&root, "daz", 7, "r1").exists());
        clear_stop(&root, "daz", 7, "r1");
        clear_stop(&root, "daz", 7, "r1");
        assert!(!stop_path(&root, "daz", 7, "r1").exists());
        // rule M14: a marker left behind (an old receiver never removes it) is swept with the request
        assert!(request_stop(&root, "daz", 7, "r1"));
        assert_eq!(sweep_older(&root, -1.0, -1.0), 2);
        assert!(!stop_path(&root, "daz", 7, "r1").exists());
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn a_cancelled_wait_says_whether_it_was_claimed() {
        // rules M9 and M17: an unclaimed request is withdrawn; a claimed one may be running, so it can be asked to stop
        let root = scratch("cancel");
        let sender = json!({"app": "Ropeway", "app_version": "0", "plugin_version": "0"});
        let request = send(&root, "daz", 7, "t", &json!({}), &sender, 60.0).unwrap();
        let id = request["id"].as_str().unwrap();
        let fate = wait(&root, "daz", 7, id, 60.0, 60.0, &|| true, 0.01).unwrap();
        assert!(matches!(fate, Fate::Cancelled { claimed: false }));
        assert!(!request_path(&root, "daz", 7, id).exists(), "withdrawn");
        let request = send(&root, "daz", 7, "t", &json!({}), &sender, 60.0).unwrap();
        let id = request["id"].as_str().unwrap();
        assert!(take_marker(&marker_path(&request_path(&root, "daz", 7, id)))); // the receiver claims it
        let fate = wait(&root, "daz", 7, id, 60.0, 60.0, &|| true, 0.01).unwrap();
        assert!(matches!(fate, Fate::Cancelled { claimed: true }));
        assert!(request_path(&root, "daz", 7, id).exists(), "a claimed request is left to its receiver");
        let _ = fs::remove_dir_all(&root);
    }
}
