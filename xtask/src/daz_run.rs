// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
//! [--keep]`: run one DAZ Script in an isolated Daz Studio 6 instance and clean up after it.
//!
//! The script is copied to work\daz-runs\<time>-<Name>\job.dsa (with job.json next to it) and opened by Daz with
//! -instanceName Bx<Name> -noPrompt -noCMSWarning. It finds its folder with getScriptFileName(), writes result.json
//! ({"ok": true|false, ...}) and then done.json. With --then, `python -I <check.py> <run folder>` runs next, while
//! Daz is still open and idle (at most 120 s); its output goes to then.txt and a non-zero exit code fails the run.
//! Daz is then closed.
//!
//! Everything that touches the real profile runs in a second process of this program started outside the Claude
//! app's MSIX package (WMI's Win32_Process.Create, called through Windows PowerShell's Invoke-CimMethod: the crates
//! this tool may use have no COM), so %APPDATA% and HKCU are the real ones. That inner part:
//!   - backs up the real profile files Daz rewrites even from a test instance, compares them afterwards and restores
//!     RecentFiles.txt and customactions.dsx when they changed;
//!   - removes the instance folder %APPDATA%\DAZ 3D\Studio6 [Bx<Name>] and key HKCU\Software\DAZ\Studio6[Bx<Name>]
//!     unless --keep, and lists any other folder or key under DAZ 3D / Software\DAZ that appeared during the run
//!     (never removing it: it may be a sibling's);
//!   - compares what all instances share with the real Daz (the DazScriptServer settings key and token file) and
//!     fails the run when they changed, without restoring them (`shared_state`);
//!   - starts Daz with DBB_MAILBOX set to the job's "mailbox" or <run folder>\mailbox, never the shared one, and
//!     DBB_SCRIPTS so that the DazBlenderBridge plugin listens only for a job with "plugin": true (unset for a job
//!     with "scripts": "content": the plugin then looks in the content directories); and with DBMCP_MAILBOX
//!     (<run folder>\dbmcp-mailbox) and DBMCP_LISTEN=0, so the sibling DazBlenderMCP plugin stays off.
//!
//! The outer part refuses to start while any Daz Studio process runs (it never closes a Daz it did not start).
//!
//! Exit code: 0 = result ok and profile unchanged; 1 = script failed, gave no result, or the profile changed;
//! 2 = usage or infrastructure error; 3 = Daz Studio is already running.

use crate::util::{self, take_flag, take_value};
use crate::win;
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

const DAZ_EXE: &str = r"C:\Program Files\DAZ 3D\DAZStudio6\DAZStudio.exe";
const PROFILE_FILES: [&str; 5] = ["RecentFiles.txt", "customactions.dsx", "StartupScript.dsa", "menus.dsx", "toolbars.dsx"];
const RESTORE_FILES: [&str; 2] = ["RecentFiles.txt", "customactions.dsx"];
// State every instance shares with the user's real Daz: the DazScriptServer plugin keeps its settings in
// HKCU\Software\DAZ 3D\DazScriptServer and saves them when Daz closes; its API token is a file in ~\.daz3d.
// Compared before and after (read only; the token file by size and time, never its contents).
const SHARED_KEY: &str = r"Software\DAZ 3D\DazScriptServer";
const SETTINGS: &str = "DazScriptServer settings";
const TOKEN: &str = "DazScriptServer token file";
const USAGE: &str = "usage: cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] \
                     [--then <check.py>] [--keep]";

pub fn main(args: &[String]) -> u8 {
    if !cfg!(windows) {
        println!("daz-run needs Windows (Daz Studio)");
        return 2;
    }
    let mut args = args.to_vec();
    if take_flag(&mut args, "--inner") { inner(args) } else { outer(args) }
}

// ---- what a run decides, apart from the system (unit tests run these on made-up snapshots) ----

/// The instance's own folder name under %APPDATA%\DAZ 3D and key path under HKCU.
pub fn instance_targets(instance: &str) -> (String, String) {
    (format!("Studio6 [Bx{instance}]"), format!(r"Software\DAZ\Studio6[Bx{instance}]"))
}

/// Whether a state item ("dir: ..." or "key: ...") is this run's own instance folder or key.
fn ours(item: &str, instance: &str) -> bool {
    item.contains(&format!("Studio6 [Bx{instance}]")) || item.contains(&format!("Studio6[Bx{instance}]"))
}

/// What appeared during the run that is not this run's instance (reported, never removed: it may be a sibling's).
pub fn new_items(before: &[String], after: &[String], instance: &str) -> Vec<String> {
    after.iter().filter(|i| !before.contains(i) && !ours(i, instance)).cloned().collect()
}

/// This run's instance folder and key among `state`.
pub fn instance_created(state: &[String], instance: &str) -> Vec<String> {
    state.iter().filter(|i| ours(i, instance)).cloned().collect()
}

/// Every `Bx*` instance folder or key still there (any run of this repository's).
pub fn left_bx(state: &[String]) -> Vec<String> {
    state.iter().filter(|i| i.contains("Studio6 [Bx") || i.contains("Studio6[Bx")).cloned().collect()
}

/// Puts each shared item's verdict into `profile` and, for a changed one, its before and after into `summary`.
pub fn compare_shared(before: &Map<String, Value>, after: &Map<String, Value>, profile: &mut Map<String, Value>,
    summary: &mut Map<String, Value>) {
    for (k, was) in before {
        let now = after.get(k).cloned().unwrap_or(Value::Null);
        if &now == was {
            profile.insert(k.clone(), json!("unchanged"));
        } else {
            profile.insert(k.clone(), json!("changed"));
            summary.insert(format!("{k} before"), was.clone());
            summary.insert(format!("{k} after"), now);
        }
    }
}

/// The outer part's reading of summary.json.
#[derive(Debug, PartialEq)]
pub struct Verdict {
    pub then_ok: bool,
    pub profile_ok: bool,
    pub clean_ok: bool,
}

pub fn verdict(summary: &Value, keep: bool, then: bool) -> Verdict {
    let then_ok = !then || summary.get("thenExit").and_then(Value::as_i64) == Some(0);
    let profile_ok = summary
        .get("realProfile")
        .and_then(Value::as_object)
        .is_none_or(|p| p.values().all(|v| v == "unchanged" || v == "changed, restored"));
    let removed = summary.get("instanceRemoved") == Some(&Value::Bool(true));
    let left = summary.get("leftAfterCleanup").and_then(Value::as_array).is_some_and(|a| !a.is_empty());
    Verdict { then_ok, profile_ok, clean_ok: keep || (removed && !left) }
}

/// A JSON value's truth as PowerShell's `if ($x)` reads it.
fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64() != Some(0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(_)) => true,
    }
}

/// The environment Daz and the --then check get (DBB_* and DBMCP_*), from the job; notes go into `summary`.
pub fn job_environment(job: &Value, run_dir: &Path, repo: &Path, summary: &mut Map<String, Value>)
    -> (Vec<(String, OsString)>, Vec<String>) {
    let mut set: Vec<(String, OsString)> = Vec::new();
    let mut unset: Vec<String> = Vec::new();
    // The DazBlenderBridge plugin and dbb_link.js use DBB_MAILBOX: a test Daz never listens on, or takes requests
    // from, the user's shared mailbox. The job's "mailbox" when it names one, else <run folder>\mailbox.
    let mailbox: OsString = match job.get("mailbox") {
        Some(Value::String(m)) if !m.is_empty() => m.into(),
        _ => run_dir.join("mailbox").into(),
    };
    summary.insert("mailbox".into(), json!(mailbox.to_string_lossy()));
    set.push(("DBB_MAILBOX".into(), mailbox));
    // The plugin (when installed) listens only while it finds Load from Blender.dsa, and DBB_SCRIPTS overrides where
    // it looks: the repository's scripts for a job with "plugin": true, else a folder that does not exist, so it stays
    // silent and the job's own steps take every request. A job with "scripts": "content" leaves DBB_SCRIPTS unset: the
    // plugin and its menu items then look in the content directories, as for a user (plan item 11).
    if job.get("scripts").and_then(Value::as_str) == Some("content") {
        unset.push("DBB_SCRIPTS".into());
        summary.insert("pluginScripts".into(), json!("content directories"));
    } else {
        let scripts = if truthy(job.get("plugin")) {
            repo.join("daz").join("Scripts").join("DazBlenderBridge")
        } else {
            run_dir.join("no-plugin")
        };
        summary.insert("pluginScripts".into(), json!(scripts.to_string_lossy()));
        set.push(("DBB_SCRIPTS".into(), scripts.into()));
    }
    // The sibling DazBlenderMCP's plugin (dsp_DazBlenderMCP.dll, when installed) honours these two: a scratch mailbox
    // of this run instead of the user's (%USERPROFILE%\.dazblendermcp\mailbox), and no listening at all (no presence,
    // no claims, no listener), so a test instance here never answers the user's MCP calls.
    let dbmcp = run_dir.join("dbmcp-mailbox");
    summary.insert("dbmcpMailbox".into(), json!(dbmcp.to_string_lossy()));
    set.push(("DBMCP_MAILBOX".into(), dbmcp.into()));
    set.push(("DBMCP_LISTEN".into(), "0".into()));
    (set, unset)
}

// ---- the system ----

fn env_path(name: &str) -> Result<PathBuf, String> {
    std::env::var_os(name).filter(|v| !v.is_empty()).map(PathBuf::from).ok_or_else(|| format!("{name} is not set"))
}

/// Every folder and file in %APPDATA%\DAZ 3D and %LOCALAPPDATA%\DAZ 3D, and every key under HKCU\Software\DAZ.
fn daz_state() -> Vec<String> {
    let mut items = Vec::new();
    for var in ["APPDATA", "LOCALAPPDATA"] {
        let Ok(base) = env_path(var) else { continue };
        let root = base.join("DAZ 3D");
        let mut names: Vec<PathBuf> = fs::read_dir(&root).into_iter().flatten().flatten().map(|e| e.path()).collect();
        names.sort();
        items.extend(names.iter().map(|p| format!("dir: {}", p.display())));
    }
    let mut keys = win::subkeys(r"Software\DAZ");
    keys.sort();
    items.extend(keys.iter().map(|k| format!(r"key: HKEY_CURRENT_USER\Software\DAZ\{k}")));
    items
}

fn shared_state(token_file: &Path) -> Map<String, Value> {
    let mut s = Map::new();
    let settings = match win::registry_values(SHARED_KEY) {
        Some(values) => Value::Object(values.into_iter().collect()).to_string(),
        None => "absent".into(),
    };
    s.insert(SETTINGS.into(), json!(settings));
    let token = match fs::metadata(token_file) {
        Ok(m) => format!("{} bytes, written {}", m.len(), m.modified().map(util::iso_utc).unwrap_or_default()),
        Err(_) => "absent".into(),
    };
    s.insert(TOKEN.into(), json!(token));
    s
}

fn write_json(path: &Path, value: &Value) -> Result<(), String> {
    let text = serde_json::to_string_pretty(value).map_err(|e| e.to_string())?;
    fs::write(path, text).map_err(|e| format!("{}: {e}", path.display()))
}

fn last_lines(text: &str, n: usize) -> Vec<&str> {
    let lines: Vec<&str> = text.lines().collect();
    lines[lines.len().saturating_sub(n)..].to_vec()
}

struct Inner {
    run_dir: PathBuf,
    instance: String,
    timeout: u64,
    then: Option<(PathBuf, PathBuf)>, // (check script, python)
    keep: bool,
}

fn inner(mut args: Vec<String>) -> u8 {
    let parsed = (|| -> Result<Inner, String> {
        let run_dir = PathBuf::from(take_value(&mut args, "--run-dir")?.ok_or("--run-dir is missing")?);
        let instance = take_value(&mut args, "--instance")?.ok_or("--instance is missing")?;
        let timeout = take_value(&mut args, "--timeout")?.and_then(|t| t.parse().ok()).ok_or("--timeout is missing")?;
        let then = match (take_value(&mut args, "--then")?, take_value(&mut args, "--python")?) {
            (Some(t), Some(p)) => Some((PathBuf::from(t), PathBuf::from(p))),
            _ => None,
        };
        let keep = take_flag(&mut args, "--keep");
        Ok(Inner { run_dir, instance, timeout, then, keep })
    })();
    let Ok(opts) = parsed else { return 2 };
    let outcome = std::panic::catch_unwind(|| run_inner(&opts));
    let error = match outcome {
        Ok(Ok(())) => return 0,
        Ok(Err(e)) => e,
        Err(panic) => format!("panic: {}", panic.downcast_ref::<String>().cloned()
            .or_else(|| panic.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default()),
    };
    let _ = write_json(&opts.run_dir.join("summary.json"), &json!({"innerError": error}));
    0
}

fn run_inner(o: &Inner) -> Result<(), String> {
    let io = |what: &str, p: &Path, e: std::io::Error| format!("{what} {}: {e}", p.display());
    let mut summary = Map::new();
    summary.insert("instance".into(), json!(format!("Bx{}", o.instance)));
    summary.insert("runDir".into(), json!(o.run_dir.to_string_lossy()));
    summary.insert("started".into(), json!(win::local_stamp()));
    let started = Instant::now();
    let appdata = env_path("APPDATA")?;
    let real = appdata.join("DAZ 3D").join("Studio6");
    let (folder, key) = instance_targets(&o.instance);
    let inst_dir = appdata.join("DAZ 3D").join(&folder);
    let key_shown = format!("HKCU:\\{key}");
    let backup = o.run_dir.join("backup-real");
    fs::create_dir_all(&backup).map_err(|e| io("creating", &backup, e))?;
    let mut saved: BTreeMap<&str, Vec<u8>> = BTreeMap::new();
    for n in PROFILE_FILES {
        let p = real.join(n);
        if let Ok(bytes) = fs::read(&p) {
            fs::write(backup.join(n), &bytes).map_err(|e| io("backing up", &p, e))?;
            saved.insert(n, bytes);
        }
    }
    // a leftover from an earlier failed run would not be a fresh instance
    if inst_dir.exists() {
        fs::remove_dir_all(&inst_dir).map_err(|e| io("removing", &inst_dir, e))?;
        summary.insert(format!("removed leftover {}", inst_dir.display()), json!(true));
    }
    if win::key_exists(&key) {
        win::delete_key(&key).map_err(|e| format!("removing {key_shown}: Windows error {e}"))?;
        summary.insert(format!("removed leftover {key_shown}"), json!(true));
    }
    let before = daz_state();
    let token_file = env_path("USERPROFILE")?.join(".daz3d").join("dazscriptserver_token.txt");
    let shared_before = shared_state(&token_file);
    write_json(&backup.join("shared-state.json"), &Value::Object(shared_before.clone()))?;
    let job_dsa = o.run_dir.join("job.dsa");
    let done = o.run_dir.join("done.json");
    let job_text = fs::read_to_string(o.run_dir.join("job.json")).map_err(|e| format!("job.json: {e}"))?;
    let job: Value = serde_json::from_str(&job_text).map_err(|e| format!("job.json: {e}"))?;
    let (set, unset) = job_environment(&job, &o.run_dir, &util::root(), &mut summary);
    let environment = |cmd: &mut Command| {
        for (k, v) in &set {
            cmd.env(k, v);
        }
        for k in &unset {
            cmd.env_remove(k);
        }
    };

    let mut daz = Command::new(DAZ_EXE);
    daz.args(["-instanceName", &format!("Bx{}", o.instance), "-noPrompt", "-noCMSWarning"]).arg(&job_dsa);
    environment(&mut daz);
    let mut daz = daz.spawn().map_err(|e| format!("starting {DAZ_EXE}: {e}"))?;
    let deadline = Instant::now() + Duration::from_secs(o.timeout);
    let log = inst_dir.join("log.txt");
    let mut ended: Option<Instant> = None;
    let mut exited = daz.try_wait().map_err(|e| e.to_string())?.is_some();
    while Instant::now() < deadline && !exited && !done.exists() {
        std::thread::sleep(Duration::from_millis(500));
        // Daz logs "Script executed ..." when job.dsa returns, also after an error: stop waiting soon after that
        if ended.is_none()
            && let Ok(bytes) = fs::read(&log)
        {
            let text = String::from_utf8_lossy(&bytes);
            let hit = last_lines(&text, 40).into_iter().rev().find(|l| {
                let l = l.to_lowercase();
                l.contains("job.dsa") && (l.contains("script executed") || l.contains("rror"))
            });
            if let Some(line) = hit {
                ended = Some(Instant::now());
                summary.insert("scriptLogLine".into(), json!(line.trim()));
            }
        }
        if ended.is_some_and(|t| t.elapsed() > Duration::from_secs(5)) {
            break;
        }
        exited = daz.try_wait().map_err(|e| e.to_string())?.is_some();
    }
    let done_seen = done.exists();
    exited = daz.try_wait().map_err(|e| e.to_string())?.is_some();
    summary.insert("doneSeen".into(), json!(done_seen));
    summary.insert("dazExitedByItself".into(), json!(exited));
    summary.insert("scriptSeconds".into(), json!((started.elapsed().as_secs_f64() * 10.0).round() / 10.0));
    if let Some((check, python)) = &o.then {
        if done_seen && !exited {
            let out = fs::File::create(o.run_dir.join("then.txt")).map_err(|e| e.to_string())?;
            let err = fs::File::create(o.run_dir.join("then-stderr.txt")).map_err(|e| e.to_string())?;
            let mut cmd = Command::new(python);
            cmd.arg("-I").arg(check).arg(&o.run_dir).stdin(Stdio::null()).stdout(out).stderr(err);
            environment(&mut cmd);
            let mut t = cmd.spawn().map_err(|e| format!("starting the check: {e}"))?;
            let mut code = None;
            if util::wait_for(&mut t, Duration::from_secs(120), &mut code).map_err(|e| e.to_string())? {
                summary.insert("thenExit".into(), json!(code.unwrap_or(-1)));
            } else {
                let _ = t.kill();
                let _ = t.wait();
                summary.insert("thenExit".into(), json!("killed after 120 s"));
            }
        } else {
            summary.insert("thenExit".into(), json!("not run: no done.json or Daz exited"));
        }
    }
    if daz.try_wait().map_err(|e| e.to_string())?.is_none() {
        win::close_main_window(daz.id());
        let mut code = None;
        if util::wait_for(&mut daz, Duration::from_secs(90), &mut code).map_err(|e| e.to_string())? {
            summary.insert("closed".into(), json!("CloseMainWindow"));
        } else {
            let _ = daz.kill();
            let _ = daz.wait();
            summary.insert("closed".into(), json!("killed after 90 s"));
        }
    }
    std::thread::sleep(Duration::from_secs(2));
    let _ = fs::copy(&log, o.run_dir.join("daz-log.txt"));

    let mut profile = Map::new();
    for n in PROFILE_FILES {
        let p = real.join(n);
        let was = saved.get(n).map(Vec::as_slice);
        let same = fs::read(&p).ok().as_deref() == was;
        let mut state = if same { "unchanged" } else { "changed" };
        if !same && RESTORE_FILES.contains(&n) && was.is_some() {
            let _ = fs::copy(backup.join(n), &p);
            state = if fs::read(&p).ok().as_deref() == was { "changed, restored" } else { "changed, restore FAILED" };
        }
        profile.insert(n.into(), json!(state));
    }
    // not restored automatically: changing the user's registry needs their approval
    compare_shared(&shared_before, &shared_state(&token_file), &mut profile, &mut summary);
    summary.insert("realProfile".into(), Value::Object(profile));
    let after = daz_state();
    summary.insert("instanceCreated".into(), json!(instance_created(&after, &o.instance)));
    if !o.keep {
        if inst_dir.exists() {
            fs::remove_dir_all(&inst_dir).map_err(|e| io("removing", &inst_dir, e))?;
        }
        if win::key_exists(&key) {
            win::delete_key(&key).map_err(|e| format!("removing {key_shown}: Windows error {e}"))?;
        }
        summary.insert("instanceRemoved".into(), json!(!(inst_dir.exists() || win::key_exists(&key))));
    }
    summary.insert("newItems".into(), json!(new_items(&before, &after, &o.instance)));
    summary.insert("leftAfterCleanup".into(), json!(left_bx(&daz_state())));
    summary.insert("finished".into(), json!(win::local_stamp()));
    write_json(&o.run_dir.join("summary.json"), &Value::Object(summary))
}

/// Starts `command_line` outside this process's MSIX package (WMI Win32_Process.Create); its process id.
fn start_outside_package(command_line: &str, cwd: &Path) -> Result<u32, String> {
    let system = std::env::var_os("SystemRoot").map_or_else(|| PathBuf::from(r"C:\Windows"), PathBuf::from);
    let powershell = system.join(r"System32\WindowsPowerShell\v1.0\powershell.exe");
    let script = "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = \
                  $env:DBB_INNER_COMMAND; CurrentDirectory = $env:DBB_INNER_CWD }; '{0} {1}' -f $r.ReturnValue, $r.ProcessId";
    let out = Command::new(&powershell)
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("DBB_INNER_COMMAND", command_line)
        .env("DBB_INNER_CWD", cwd)
        .stdin(Stdio::null())
        .output()
        .map_err(|e| format!("starting {}: {e}", powershell.display()))?;
    let text = String::from_utf8_lossy(&out.stdout);
    let mut words = text.split_whitespace();
    match (words.next().and_then(|w| w.parse::<u32>().ok()), words.next().and_then(|w| w.parse::<u32>().ok())) {
        (Some(0), Some(pid)) => Ok(pid),
        (Some(code), _) => Err(format!("Win32_Process.Create returned {code}")),
        _ => Err(format!("Invoke-CimMethod failed: {}{}", text.trim(), String::from_utf8_lossy(&out.stderr).trim())),
    }
}

fn outer(mut args: Vec<String>) -> u8 {
    let parsed = (|| -> Result<_, String> {
        let script = take_value(&mut args, "--script")?;
        let instance = take_value(&mut args, "--instance")?.unwrap_or_else(|| "Smoke".into());
        let job = take_value(&mut args, "--job")?;
        let timeout: u64 = match take_value(&mut args, "--timeout")? {
            Some(t) => t.parse().map_err(|_| format!("--timeout must be a number of seconds: {t}"))?,
            None => 300,
        };
        let then = take_value(&mut args, "--then")?;
        let keep = take_flag(&mut args, "--keep");
        if !args.is_empty() {
            return Err(USAGE.into());
        }
        Ok((script, instance, job, timeout, then, keep))
    })();
    let (script, instance, job, timeout, then, keep) = match parsed {
        Ok(p) => p,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let Some(script) = script.filter(|s| Path::new(s).is_file()) else {
        println!("{USAGE}");
        return 2;
    };
    if instance.is_empty() || !instance.chars().all(|c| c.is_ascii_alphanumeric()) {
        println!("Instance must be letters and digits: {instance}");
        return 2;
    }
    let then = match then {
        None => None,
        Some(t) if !Path::new(&t).is_file() => {
            println!("no such file: {t}");
            return 2;
        }
        Some(t) => match util::require_python("--then") {
            Ok(python) => Some((std::path::absolute(&t).unwrap_or_else(|_| PathBuf::from(&t)), python)),
            Err(e) => {
                println!("{e}");
                return 2;
            }
        },
    };
    let running = win::process_ids("DAZStudio.exe");
    if !running.is_empty() {
        let ids: Vec<String> = running.iter().map(u32::to_string).collect();
        println!("Daz Studio is running (pid {}): close it first. This driver never closes a Daz it did not start.",
            ids.join(", "));
        return 3;
    }
    let root = util::root();
    let run_dir = root.join("work").join("daz-runs").join(format!("{}-{instance}", win::local_compact()));
    let prepared = (|| -> Result<(), String> {
        fs::create_dir_all(&run_dir).map_err(|e| e.to_string())?;
        fs::copy(&script, run_dir.join("job.dsa")).map_err(|e| format!("{script}: {e}"))?;
        // the jobs' shared helpers (readJob, step, finish), loaded with require() from the run folder
        fs::copy(root.join("tests").join("daz").join("harness.js"), run_dir.join("harness.js")).map_err(|e| e.to_string())?;
        // job.json: { repoRoot } plus the --job file's fields (ASCII JSON, as DzFile reads text as Latin-1)
        let mut data = match &job {
            Some(path) => {
                let text = fs::read_to_string(path).map_err(|e| format!("{path}: {e}"))?;
                match serde_json::from_str::<Value>(text.trim_start_matches('\u{feff}')) {
                    Ok(Value::Object(m)) => m,
                    Ok(_) => return Err(format!("{path}: not a JSON object")),
                    Err(e) => return Err(format!("{path}: {e}")),
                }
            }
            None => Map::new(),
        };
        data.insert("repoRoot".into(), json!(util::slashes(&root)));
        fs::write(run_dir.join("job.json"), util::ascii_json(&Value::Object(data))).map_err(|e| e.to_string())
    })();
    if let Err(e) = prepared {
        println!("{e}");
        return 2;
    }

    let exe = match std::env::current_exe() {
        Ok(e) => e,
        Err(e) => {
            println!("this program's path: {e}");
            return 2;
        }
    };
    let mut line: Vec<String> = vec![util::quote_arg(&exe.to_string_lossy()), "daz-run".into(), "--inner".into(),
        "--run-dir".into(), util::quote_arg(&run_dir.to_string_lossy()), "--instance".into(), instance.clone(),
        "--timeout".into(), timeout.to_string()];
    if keep {
        line.push("--keep".into());
    }
    if let Some((check, python)) = &then {
        line.extend(["--then".into(), util::quote_arg(&check.to_string_lossy()), "--python".into(),
            util::quote_arg(&python.to_string_lossy())]);
    }
    let pid = match start_outside_package(&line.join(" "), &root) {
        Ok(pid) => pid,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let limit = timeout + 180;
    if !win::wait_pid(pid, u32::try_from(limit * 1000).unwrap_or(u32::MAX)) {
        println!("outside-package runner (pid {pid}) still running after {limit} s; Daz may still be open");
        return 2;
    }
    let summary_path = run_dir.join("summary.json");
    let Ok(summary_text) = fs::read_to_string(&summary_path) else {
        println!("no summary.json in {}", run_dir.display());
        return 2;
    };
    println!("run folder: {}", run_dir.display());
    println!("{summary_text}");
    let summary: Value = serde_json::from_str(&summary_text).unwrap_or(Value::Null);
    if summary.get("innerError").is_some() {
        return 2;
    }
    let result_path = run_dir.join("result.json");
    let mut ok = false;
    match fs::read_to_string(&result_path) {
        Ok(text) => {
            println!("result.json:");
            println!("{text}");
            match serde_json::from_str::<Value>(text.trim_start_matches('\u{feff}')) {
                Ok(v) => ok = v.get("ok") == Some(&Value::Bool(true)),
                Err(e) => println!("result.json is not JSON: {e}"),
            }
        }
        Err(_) => {
            println!("no result.json; last lines of the Daz log:");
            let log = fs::read(run_dir.join("daz-log.txt")).unwrap_or_default();
            println!("{}", last_lines(&String::from_utf8_lossy(&log), 30).join("\n"));
        }
    }
    if then.is_some() {
        let exit = summary.get("thenExit").map(|v| v.as_str().map_or_else(|| v.to_string(), str::to_string)).unwrap_or_default();
        println!("then.txt (exit {exit}):");
        print!("{}", String::from_utf8_lossy(&fs::read(run_dir.join("then.txt")).unwrap_or_default()));
        let err = fs::read(run_dir.join("then-stderr.txt")).unwrap_or_default();
        println!("{}", last_lines(&String::from_utf8_lossy(&err), 20).join("\n"));
    }
    let v = verdict(&summary, keep, then.is_some());
    if !v.profile_ok {
        println!("real profile changed and was not restored: see summary.json and backup-real");
    }
    if !v.clean_ok {
        println!("instance folder or key left behind: see summary.json");
    }
    if ok && v.then_ok && v.profile_ok && v.clean_ok { 0 } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn items(list: &[&str]) -> Vec<String> {
        list.iter().map(|s| s.to_string()).collect()
    }

    const REAL_DIR: &str = r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6";
    const REAL_KEY: &str = r"key: HKEY_CURRENT_USER\Software\DAZ\Studio6";

    #[test]
    fn only_this_runs_instance_is_its_own() {
        assert_eq!(instance_targets("Smoke"), ("Studio6 [BxSmoke]".into(), r"Software\DAZ\Studio6[BxSmoke]".into()));
        let before = items(&[REAL_DIR, REAL_KEY]);
        let after = items(&[
            REAL_DIR,
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [BxSmoke]",
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [McTools]", // a sibling's (DazBlenderMCP)
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [BxSmoke2]", // another run of ours
            REAL_KEY,
            r"key: HKEY_CURRENT_USER\Software\DAZ\Studio6[BxSmoke]",
            r"key: HKEY_CURRENT_USER\Software\DAZ\Studio6[ZhCheck]", // a sibling's (DAZ汉化)
        ]);
        assert_eq!(instance_created(&after, "Smoke"), [after[1].clone(), after[5].clone()]);
        assert_eq!(new_items(&before, &after, "Smoke"), [after[2].clone(), after[3].clone(), after[6].clone()]);
        // after our cleanup only the siblings' items and the other Bx instance are left
        let cleaned = items(&[REAL_DIR, &after[2], &after[3], REAL_KEY, &after[6]]);
        assert_eq!(left_bx(&cleaned), [after[3].clone()]);
        assert!(left_bx(&items(&[REAL_DIR, &after[2], REAL_KEY, &after[6]])).is_empty());
    }

    fn shared(port: u32, token: &str) -> Map<String, Value> {
        let mut m = Map::new();
        m.insert(SETTINGS.into(), json!(json!({"port": port}).to_string()));
        m.insert(TOKEN.into(), json!(token));
        m
    }

    /// Negative control (plan item 25 acceptance 2): a changed DazScriptServer setting or token file fails the run.
    #[test]
    fn a_changed_shared_state_fails_the_run() {
        let token = "64 bytes, written 2026-12-04T10:00:00.0000000Z";
        for (after, changed) in [
            (shared(18811, token), None),
            (shared(18899, token), Some(SETTINGS)),
            (shared(18811, "64 bytes, written 2026-12-16T09:00:00.0000000Z"), Some(TOKEN)),
            (shared(18811, "absent"), Some(TOKEN)),
        ] {
            let mut profile = Map::new();
            for n in PROFILE_FILES {
                profile.insert(n.into(), json!("unchanged"));
            }
            let mut summary = Map::new();
            compare_shared(&shared(18811, token), &after, &mut profile, &mut summary);
            for k in [SETTINGS, TOKEN] {
                let expected = if Some(k) == changed { "changed" } else { "unchanged" };
                assert_eq!(profile[k], expected, "{k}");
            }
            if let Some(k) = changed {
                assert_eq!(summary[&format!("{k} after")], after[k]);
            }
            summary.insert("realProfile".into(), Value::Object(profile));
            summary.insert("instanceRemoved".into(), json!(true));
            summary.insert("leftAfterCleanup".into(), json!([]));
            assert_eq!(verdict(&Value::Object(summary), false, false).profile_ok, changed.is_none());
        }
    }

    fn summary(profile: Value, removed: bool, left: &[&str], then: Value) -> Value {
        json!({"realProfile": profile, "instanceRemoved": removed, "leftAfterCleanup": left, "thenExit": then})
    }

    #[test]
    fn what_fails_a_run() {
        let clean = json!({"RecentFiles.txt": "changed, restored", "menus.dsx": "unchanged"});
        let ok = Verdict { then_ok: true, profile_ok: true, clean_ok: true };
        assert_eq!(verdict(&summary(clean.clone(), true, &[], json!(0)), false, true), ok);
        let not_restored = json!({"menus.dsx": "changed"});
        assert!(!verdict(&summary(not_restored, true, &[], json!(0)), false, false).profile_ok);
        let failed_restore = json!({"RecentFiles.txt": "changed, restore FAILED"});
        assert!(!verdict(&summary(failed_restore, true, &[], json!(0)), false, false).profile_ok);
        assert!(!verdict(&summary(clean.clone(), false, &[], json!(0)), false, false).clean_ok);
        assert!(!verdict(&summary(clean.clone(), true, &["dir: Studio6 [BxOther]"], json!(0)), false, false).clean_ok);
        assert!(verdict(&summary(clean.clone(), false, &["x"], json!(0)), true, false).clean_ok, "--keep");
        for bad in [json!(1), json!("killed after 120 s"), json!("not run: no done.json or Daz exited")] {
            assert!(!verdict(&summary(clean.clone(), true, &[], bad.clone()), false, true).then_ok, "{bad}");
            assert!(verdict(&summary(clean.clone(), true, &[], bad), false, false).then_ok, "no --then");
        }
    }

    #[test]
    fn the_job_decides_mailbox_and_scripts() {
        let (run, repo) = (Path::new("R"), Path::new("Repo"));
        let get = |set: &[(String, OsString)], k: &str| set.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
        let mut s = Map::new();
        let (set, unset) = job_environment(&json!({}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run.join("mailbox").into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(run.join("no-plugin").into()));
        assert_eq!(get(&set, "DBMCP_LISTEN"), Some("0".into()));
        assert!(unset.is_empty());
        let (set, _) = job_environment(&json!({"plugin": true, "mailbox": "C:/m"}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some("C:/m".into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(repo.join("daz").join("Scripts").join("DazBlenderBridge").into()));
        let (set, unset) = job_environment(&json!({"scripts": "content", "mailbox": ""}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_SCRIPTS"), None);
        assert_eq!(unset, ["DBB_SCRIPTS"]);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run.join("mailbox").into()));
        assert_eq!(s["pluginScripts"], "content directories");
    }
}
