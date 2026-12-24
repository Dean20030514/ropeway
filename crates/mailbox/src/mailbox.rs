// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The mailbox between the MCP server and Daz Studio or Blender (protocol/SPEC.md "Mailbox"): its files, the
//! server's side, and the claims and releases the listening side (`listener.rs`) makes. Ported from the Python
//! `src/dbmcp/mailbox.py` (plan items 30 and 42), itself adapted from DazBlenderBridge's mailbox (same author,
//! GPL-3.0-or-later).
//!
//! ```text
//! <root>/presence/<app>-<pid>.json     Presence of a listening program; <app> is daz or blender
//! <root>/inbox/<app>-<pid>/<id>.json   Request for that program
//! <root>/inbox/<app>-<pid>/<id>.claim  Marker: whoever creates it first owns the request (M7)
//! <root>/inbox/<app>-<pid>/<id>.stop   Marker: the sender asks the receiver to stop request <id> (M17)
//! <root>/replies/<id>.json             Reply to request <id>
//! <root>/results/<id>/<file>           Files that the reply's image blocks name
//! ```

use crate::text;
use crate::records;
use serde_json::{Map, Value, json};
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
pub const GONE_CHECK_S: f64 = 1.0; // how often a waiting sender looks at the receiver's presence
pub const MAX_RESULT_BYTES: u64 = 20 * 1024 * 1024;
pub const CLAIM: &str = ".claim";
pub const STOP: &str = ".stop"; // M17
pub const ENV: &str = "DBMCP_MAILBOX";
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

/// `$DBMCP_MAILBOX`, else `<home>/.dazblendermcp/mailbox` (M1): not under the system temp folder, which packaged
/// (MSIX) clients may redirect.
pub fn default_root() -> PathBuf {
    root_from(std::env::var_os(ENV))
}

/// `default_root()` for a given value of DBMCP_MAILBOX.
pub fn root_from(env: Option<std::ffi::OsString>) -> PathBuf {
    if let Some(env) = env.filter(|v| !v.is_empty()) {
        return absolute(Path::new(&env));
    }
    home().join(".dazblendermcp").join("mailbox")
}

/// `os.path.expanduser("~")` on Windows: USERPROFILE, else HOMEDRIVE and HOMEPATH.
pub fn home() -> PathBuf {
    if let Some(p) = std::env::var_os("USERPROFILE").filter(|v| !v.is_empty()) {
        return PathBuf::from(p);
    }
    match (std::env::var_os("HOMEDRIVE"), std::env::var_os("HOMEPATH")) {
        (Some(d), Some(p)) => {
            let mut s = d;
            s.push(p);
            PathBuf::from(s)
        }
        _ => std::env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")),
    }
}

/// `os.path.abspath`: absolute and normalised, without resolving links.
pub fn absolute(path: &Path) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf())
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
pub fn new_id() -> String {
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

pub fn presence_path(root: &Path, app: &str, pid: i64) -> PathBuf {
    root.join("presence").join(format!("{app}-{pid}.json"))
}

pub fn inbox_path(root: &Path, app: &str, pid: i64) -> PathBuf {
    root.join("inbox").join(format!("{app}-{pid}"))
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

// ---------------------------------------------------------------- server side

/// Fresh presences of `app`, oldest first. Stale or unreadable ones are removed when `clean` (M6).
pub fn listeners(root: &Path, app: &str, clean: bool) -> Vec<Value> {
    listeners_at(root, app, now(), clean)
}

/// `listeners` as seen at time `now` (seconds since the epoch).
pub fn listeners_at(root: &Path, app: &str, now: f64, clean: bool) -> Vec<Value> {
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
        let matches = message.as_ref().is_some_and(|m| {
            name == format!("{app}-{}.json", m["pid"]) && m["program"]["app"] == app_name(app)
        });
        if message.is_none() || !matches || age > STALE_S {
            if clean && age > STALE_S {
                remove(&path);
            }
            continue;
        }
        found.push(message.unwrap());
    }
    found.sort_by(|a, b| {
        let key = |m: &Value| (m["started"].as_str().unwrap_or_default().to_string(), m["pid"].as_i64().unwrap_or(0));
        key(a).cmp(&key(b))
    });
    found
}

pub fn is_listening(root: &Path, app: &str, pid: i64) -> bool {
    listeners(root, app, false).iter().any(|p| p["pid"].as_i64() == Some(pid))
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
        "deadline": utc(t + timeout_s), "sender": sender, "sender_pid": std::process::id(), "tool": tool,
        "arguments": arguments,
    });
    let id = request["id"].as_str().unwrap_or_default().to_string();
    write_message(&request_path(root, app, pid, &id), "Request", &request)?;
    Ok(request)
}

/// Remove an unclaimed request (M9). False when the receiver had claimed it already: the sender takes the same
/// marker a receiver claims with, so exactly one of them wins (M7).
pub fn withdraw(root: &Path, app: &str, pid: i64, request_id: &str) -> bool {
    let path = request_path(root, app, pid, request_id);
    let marker = marker_path(&path);
    if !take_marker(&marker) {
        return false;
    }
    let removed = remove(&path);
    remove(&marker);
    removed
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

pub fn is_claimed(root: &Path, app: &str, pid: i64, request_id: &str) -> bool {
    let path = request_path(root, app, pid, request_id);
    marker_path(&path).exists() || !path.exists()
}

/// The reply to `request_id`, removed from the mailbox, or None when there is none yet.
pub fn take_reply(root: &Path, request_id: &str) -> Result<Option<Value>, MailboxError> {
    let path = reply_path(root, request_id);
    if !path.exists() {
        return Ok(None);
    }
    let reply = read_message(&path, "Reply")?;
    remove(&path);
    if reply["id"] != request_id {
        return Err(MailboxError(format!(
            "{}: reply id {} does not match",
            path.display(),
            reply["id"]
        )));
    }
    Ok(Some(reply))
}

/// What became of a request sent with `send` (M9 and M10).
pub enum Fate {
    Replied(Value),
    /// nobody claimed it within the claim timeout; it was withdrawn
    Unclaimed,
    /// the receiver's presence went away (withdrawn if still unclaimed)
    Gone,
    /// claimed, but no reply within the timeout
    Timeout,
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
    wait_with(root, app, pid, request_id, timeout_s, claim_timeout, cancelled, poll, &withdraw)
}

pub(crate) type Withdraw = dyn Fn(&Path, &str, i64, &str) -> bool;

/// `wait` with the given withdrawal (the tests' negative controls give one that never withdraws).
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
) -> Result<Fate, MailboxError> {
    let start = Instant::now();
    let mut claimed = false;
    let mut next_check = GONE_CHECK_S;
    loop {
        if let Some(reply) = take_reply(root, request_id)? {
            return Ok(Fate::Replied(reply));
        }
        let t = start.elapsed().as_secs_f64();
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
            if !is_listening(root, app, pid) {
                if let Some(reply) = take_reply(root, request_id)? {
                    return Ok(Fate::Replied(reply));
                }
                if !claimed {
                    withdraw(root, app, pid, request_id);
                }
                return Ok(Fate::Gone);
            }
        }
        sleep(Duration::from_secs_f64(poll));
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

/// Remove replies, results folders and temporary files older than `age_s` (M14). Returns the count.
pub fn sweep(root: &Path, age_s: f64) -> usize {
    let now = SystemTime::now();
    let old = |path: &Path| {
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
            if !old(&path) {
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
    let inbox = root.join("inbox");
    for bx in names(&inbox) {
        let folder = inbox.join(&bx);
        for name in names(&folder) {
            let path = folder.join(&name);
            if (name.ends_with(".tmp") || name.ends_with(".json") || name.ends_with(CLAIM) || name.ends_with(STOP))
                && old(&path)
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
        assert_eq!(sweep(&root, -1.0), 2);
        assert!(!stop_path(&root, "daz", 7, "r1").exists());
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn a_cancelled_wait_says_whether_it_was_claimed() {
        // rules M9 and M17: an unclaimed request is withdrawn; a claimed one may be running, so it can be asked to stop
        let root = scratch("cancel");
        let sender = json!({"app": "DazBlenderMCP", "app_version": "0", "plugin_version": "0"});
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
