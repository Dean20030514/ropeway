// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
//! [--then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] [--repo-scripts] [--scripts-folder <folder>]
//! [--bridge-scripts <folder>] [--keep]`: run one DAZ Script in an isolated Daz Studio 6 instance (Mc<Name>) with the
//! DazBlenderMCP plugin listening on a scratch mailbox, optionally check it from outside while it runs, and clean up
//! after it. It replaced tools/daz_run.ps1 (plan item 36) and is adapted from Ferry's (DazBlenderBridge's) `cargo
//! xtask daz-run` (same author, GPL-3.0-or-later).
//!
//! The script is copied to work\daz-runs\<time>-<Name>\job.dsa (with job.json next to it) and opened by Daz with
//! -instanceName Mc<Name> -noPrompt -noCMSWarning. It finds its folder with getScriptFileName(), writes result.json
//! ({"ok": true|false, ...}) and then done.json. With --then, `python -I <check.py> <run folder>` runs next while Daz
//! is still open (at most --then-timeout seconds), with --then-check `<this program> accept daz-check <item> <run folder>`
//! (plan item 37: the Rust checks replacing tests/daz/check_*.py); its output goes to then.txt and a non-zero exit code
//! fails the run.
//! Daz is then closed. --then-at-start starts the check right after Daz instead (it waits for what it needs itself).
//! The check runs in a job object: one killed at its time limit takes the programs it started with it. --prompts
//! leaves out -noPrompt, so dialogs can open; a fresh instance may then show the Improvement Program consent prompt,
//! which is the user's choice: nothing here answers it, and Daz is closed (or killed after 90 s) with it open.
//!
//! The DazBlenderMCP plugin (the installed dsp_DazBlenderMCP.dll) listens on <run folder>\dbmcp-mailbox
//! (DBMCP_MAILBOX), never the user's mailbox; --no-listen sets DBMCP_LISTEN=0 instead (protocol/SPEC.md D1).
//! --repo-scripts sets DBMCP_SCRIPTS to daz\plugin\scripts, so the repository's tool script runs instead of the DLL's
//! built-in copy; --scripts-folder sets it to that folder instead (a check that swaps the script between calls:
//! `cargo xtask accept daz 24`). The DazBlenderBridge plugin gets a scratch DBB_MAILBOX and a missing DBB_SCRIPTS, so
//! it stays silent; --bridge-scripts sets DBB_SCRIPTS to that folder instead (DazBlenderBridge's Daz scripts, for
//! export_to_blender). The --then check gets the same variables.
//!
//! Everything that touches the real profile runs in a second process of this program started outside the Claude
//! app's MSIX package (WMI's Win32_Process.Create, called through Windows PowerShell's Invoke-CimMethod: windows-sys
//! has no COM interfaces), so %APPDATA% and HKCU are the real ones. That inner part:
//!   - backs up the real profile files Daz rewrites even from a test instance, compares them afterwards and restores
//!     RecentFiles.txt and customactions.dsx when they changed;
//!   - removes the instance folder %APPDATA%\DAZ 3D\Studio6 [Mc<Name>] and key HKCU\Software\DAZ\Studio6[Mc<Name>]
//!     unless --keep, and lists any other folder or key under DAZ 3D / Software\DAZ that appeared during the run
//!     (never removing it: it may be a sibling's);
//!   - compares what all instances share with the real Daz (the DazScriptServer settings key and token file) and
//!     fails the run when they changed, without restoring them (never reads the token itself);
//!   - writes Daz's process id to daz.pid in the run folder, for the --then check.
//!
//! The outer part refuses to start while any Daz Studio process runs (it never closes a Daz it did not start).
//!
//! Exit code: 0 = result ok and profile unchanged; 1 = script failed, gave no result, or the profile changed;
//! 2 = usage or infrastructure error; 3 = Daz Studio is already running.

use crate::util::{self, take_flag, take_value};
use crate::{job, win};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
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
                     [--then <check.py> | --then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] \
                     [--repo-scripts] [--scripts-folder <folder>] [--bridge-scripts <folder>] [--keep]";

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    if take_flag(&mut args, "--inner") { inner(args) } else { outer(args) }
}

// ---- what a run decides, apart from the system (unit tests run these on made-up snapshots) ----

/// What a run is asked to do: the options the outer part takes and passes on to the inner part.
#[derive(Debug, PartialEq)]
struct Options {
    instance: String,
    timeout: u64,
    then: Option<PathBuf>,
    then_check: Option<String>,
    then_timeout: u64,
    then_at_start: bool,
    prompts: bool,
    no_listen: bool,
    repo_scripts: bool,
    scripts_folder: Option<PathBuf>,
    bridge_scripts: Option<PathBuf>,
    keep: bool,
}

/// Takes the options out of `args` (what is left is not an option of daz-run).
fn take_options(args: &mut Vec<String>) -> Result<Options, String> {
    let mut seconds = |name: &str| -> Result<u64, String> {
        match take_value(args, name)? {
            Some(t) => t.parse().map_err(|_| format!("{name} must be a number of seconds: {t}")),
            None => Ok(300),
        }
    };
    let (timeout, then_timeout) = (seconds("--timeout")?, seconds("--then-timeout")?);
    let path = |v: Option<String>| v.map(PathBuf::from);
    Ok(Options {
        instance: take_value(args, "--instance")?.unwrap_or_else(|| "Smoke".into()),
        timeout,
        then: path(take_value(args, "--then")?),
        then_check: take_value(args, "--then-check")?,
        then_timeout,
        then_at_start: take_flag(args, "--then-at-start"),
        prompts: take_flag(args, "--prompts"),
        no_listen: take_flag(args, "--no-listen"),
        repo_scripts: take_flag(args, "--repo-scripts"),
        scripts_folder: path(take_value(args, "--scripts-folder")?),
        bridge_scripts: path(take_value(args, "--bridge-scripts")?),
        keep: take_flag(args, "--keep"),
    })
}

/// The arguments that give the inner part these options (take_options reads them back).
fn option_args(o: &Options) -> Vec<String> {
    let text = |p: &Path| p.to_string_lossy().into_owned();
    let mut a: Vec<String> = vec!["--instance".into(), o.instance.clone(), "--timeout".into(), o.timeout.to_string(),
        "--then-timeout".into(), o.then_timeout.to_string()];
    for (name, value) in [("--then", &o.then), ("--scripts-folder", &o.scripts_folder),
        ("--bridge-scripts", &o.bridge_scripts)] {
        if let Some(p) = value {
            a.extend([name.to_string(), text(p)]);
        }
    }
    if let Some(item) = &o.then_check {
        a.extend(["--then-check".into(), item.clone()]);
    }
    for (on, flag) in [(o.then_at_start, "--then-at-start"), (o.prompts, "--prompts"), (o.no_listen, "--no-listen"),
        (o.repo_scripts, "--repo-scripts"), (o.keep, "--keep")] {
        if on {
            a.push(flag.into());
        }
    }
    a
}

/// The environment Daz and the --then check get: (variables to set, variables to remove); notes go into `summary`.
fn environment(o: &Options, run_dir: &Path, repo: &Path, summary: &mut Map<String, Value>)
    -> (Vec<(&'static str, OsString)>, Vec<&'static str>) {
    let (mut set, mut unset): (Vec<(&'static str, OsString)>, Vec<&'static str>) = (Vec::new(), Vec::new());
    // this repository's plugin: a scratch mailbox of this run, never the user's (%USERPROFILE%\.dazblendermcp\mailbox)
    let mailbox = run_dir.join("dbmcp-mailbox");
    set.push(("DBMCP_MAILBOX", mailbox.clone().into()));
    if o.no_listen {
        set.push(("DBMCP_LISTEN", "0".into()));
    } else {
        unset.push("DBMCP_LISTEN");
    }
    let scripts = o.scripts_folder.clone().or_else(|| o.repo_scripts.then(|| repo.join(r"daz\plugin\scripts")));
    match &scripts {
        Some(s) => set.push(("DBMCP_SCRIPTS", s.into())),
        None => unset.push("DBMCP_SCRIPTS"),
    }
    // the sibling DazBlenderBridge's plugin (installed): off the user's one-click-send mailbox, and silent unless
    // --bridge-scripts gives it its scripts
    let bridge = o.bridge_scripts.clone().unwrap_or_else(|| run_dir.join("no-dbb-scripts"));
    set.push(("DBB_MAILBOX", run_dir.join("dbb-mailbox").into()));
    set.push(("DBB_SCRIPTS", bridge.clone().into()));
    summary.insert("dbbScripts".into(), json!(bridge.to_string_lossy()));
    summary.insert("dbmcpMailbox".into(), json!(mailbox.to_string_lossy()));
    summary.insert("dbmcpListen".into(), json!(if o.no_listen { "0" } else { "unset" }));
    summary.insert("dbmcpScripts".into(), scripts.map_or(json!("built in"), |s| json!(s.to_string_lossy())));
    (set, unset)
}

/// The instance's own folder name under %APPDATA%\DAZ 3D and key path under HKCU.
fn instance_targets(instance: &str) -> (String, String) {
    (format!("Studio6 [Mc{instance}]"), format!(r"Software\DAZ\Studio6[Mc{instance}]"))
}

/// This run's instance folder and key among `state` ("dir: ..." and "key: ..." items).
fn instance_items(state: &[String], instance: &str) -> Vec<String> {
    let (folder, key) = (format!("Studio6 [Mc{instance}]"), format!("Studio6[Mc{instance}]"));
    state.iter().filter(|i| i.contains(&folder) || i.contains(&key)).cloned().collect()
}

/// What appeared during the run that is not this run's instance (reported, never removed: it may be a sibling's).
fn new_items(before: &[String], after: &[String], instance: &str) -> Vec<String> {
    let ours = instance_items(after, instance);
    after.iter().filter(|i| !before.contains(i) && !ours.contains(i)).cloned().collect()
}

/// Puts each shared item's verdict into `profile` and, for a changed one, its before and after into `summary`.
fn compare_shared(before: &Map<String, Value>, after: &Map<String, Value>, profile: &mut Map<String, Value>,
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
struct Verdict {
    then_ok: bool,
    profile_ok: bool,
    clean_ok: bool,
}

fn verdict(summary: &Value, keep: bool, then: bool) -> Verdict {
    let then_ok = !then || summary.get("thenExit").and_then(Value::as_i64) == Some(0);
    let profile_ok = summary
        .get("realProfile")
        .and_then(Value::as_object)
        .is_none_or(|p| p.values().all(|v| v == "unchanged" || v == "changed, restored"));
    let removed = summary.get("instanceRemoved") == Some(&Value::Bool(true));
    let left = summary.get("leftAfterCleanup").and_then(Value::as_array).is_some_and(|a| !a.is_empty());
    Verdict { then_ok, profile_ok, clean_ok: keep || (removed && !left) }
}

// ---- the system ----

fn env_path(name: &str) -> Result<PathBuf, String> {
    util::env_nonempty(name).map(PathBuf::from).ok_or_else(|| format!("{name} is not set"))
}

/// Every folder and file in %APPDATA%\DAZ 3D and %LOCALAPPDATA%\DAZ 3D, and every key under HKCU\Software\DAZ.
fn daz_state() -> Vec<String> {
    let mut items = Vec::new();
    for var in ["APPDATA", "LOCALAPPDATA"] {
        let Ok(base) = env_path(var) else { continue };
        let mut names: Vec<PathBuf> =
            fs::read_dir(base.join("DAZ 3D")).into_iter().flatten().flatten().map(|e| e.path()).collect();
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

/// A running --then check: the process, its job object, when it started.
struct Check {
    child: Child,
    tree: job::Tree,
    started: Instant,
}

/// The --then check's command: `python -I <check.py> <run folder>` or, with --then-check, this program's
/// `accept daz-check <item> <run folder>`.
enum CheckCommand<'a> {
    Python(&'a Path, &'a Path),
    Rust(&'a str),
}

fn start_check(check: &CheckCommand, run_dir: &Path, environment: &dyn Fn(&mut Command)) -> Result<Check, String> {
    let file = |name: &str| fs::File::create(run_dir.join(name)).map_err(|e| format!("{name}: {e}"));
    let mut cmd = match check {
        CheckCommand::Python(script, python) => {
            let mut c = Command::new(python);
            c.arg("-I").arg(script);
            c
        }
        CheckCommand::Rust(item) => {
            let mut c = Command::new(std::env::current_exe().map_err(|e| format!("this program's path: {e}"))?);
            c.args(["accept", "daz-check", item]);
            c
        }
    };
    cmd.arg(run_dir).stdin(Stdio::null()).stdout(file("then.txt")?).stderr(file("then-stderr.txt")?);
    environment(&mut cmd);
    let mut child = cmd.spawn().map_err(|e| format!("starting the check: {e}"))?;
    match job::Tree::of(&child) {
        Ok(tree) => Ok(Check { child, tree, started: Instant::now() }),
        Err(e) => {
            let _ = child.kill();
            let _ = child.wait();
            Err(format!("putting the check into a job object: Windows error {e}"))
        }
    }
}

fn inner(mut args: Vec<String>) -> u8 {
    let parsed = (|| -> Result<(PathBuf, Option<PathBuf>, Options), String> {
        let run_dir = PathBuf::from(take_value(&mut args, "--run-dir")?.ok_or("--run-dir is missing")?);
        let python = take_value(&mut args, "--python")?.map(PathBuf::from);
        let options = take_options(&mut args)?;
        if !args.is_empty() {
            return Err(format!("unknown arguments: {}", args.join(" ")));
        }
        Ok((run_dir, python, options))
    })();
    let Ok((run_dir, python, opts)) = parsed else { return 2 };
    let outcome = std::panic::catch_unwind(|| run_inner(&opts, &run_dir, python.as_deref()));
    let error = match outcome {
        Ok(Ok(())) => return 0,
        Ok(Err(e)) => e,
        Err(panic) => format!("panic: {}", panic.downcast_ref::<String>().cloned()
            .or_else(|| panic.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default()),
    };
    let _ = write_json(&run_dir.join("summary.json"), &json!({"innerError": error}));
    0
}

fn run_inner(o: &Options, run_dir: &Path, python: Option<&Path>) -> Result<(), String> {
    let io = |what: &str, p: &Path, e: std::io::Error| format!("{what} {}: {e}", p.display());
    let mut summary = Map::new();
    summary.insert("instance".into(), json!(format!("Mc{}", o.instance)));
    summary.insert("runDir".into(), json!(run_dir.to_string_lossy()));
    summary.insert("started".into(), json!(win::local_stamp()));
    let started = Instant::now();
    let appdata = env_path("APPDATA")?;
    let real = appdata.join("DAZ 3D").join("Studio6");
    let (folder, key) = instance_targets(&o.instance);
    let inst_dir = appdata.join("DAZ 3D").join(&folder);
    let key_shown = format!("HKCU:\\{key}");
    let backup = run_dir.join("backup-real");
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
    let job_dsa = run_dir.join("job.dsa");
    let done = run_dir.join("done.json");
    let (set, unset) = environment(o, run_dir, &util::root(), &mut summary);
    let environment = |cmd: &mut Command| {
        for (k, v) in &set {
            cmd.env(k, v);
        }
        for k in &unset {
            cmd.env_remove(k);
        }
    };
    let then = match (&o.then, python, &o.then_check) {
        (Some(_), _, Some(_)) => return Err("--then or --then-check, not both".into()),
        (Some(check), Some(python), None) => Some(CheckCommand::Python(check.as_path(), python)),
        (Some(_), None, None) => return Err("--then needs --python".into()),
        (None, _, Some(item)) => Some(CheckCommand::Rust(item)),
        (None, _, None) => None,
    };

    let mut daz = Command::new(DAZ_EXE);
    if !o.prompts {
        daz.arg("-noPrompt");
    }
    daz.args(["-instanceName", &format!("Mc{}", o.instance), "-noCMSWarning"]).arg(&job_dsa);
    environment(&mut daz);
    summary.insert("prompts".into(), json!(o.prompts));
    let mut daz = daz.spawn().map_err(|e| format!("starting {DAZ_EXE}: {e}"))?;
    let pid_file = run_dir.join("daz.pid");
    fs::write(&pid_file, format!("{}\r\n", daz.id())).map_err(|e| io("writing", &pid_file, e))?;
    summary.insert("dazPid".into(), json!(daz.id()));
    let mut check = None;
    if let (Some(command), true) = (&then, o.then_at_start) {
        check = Some(start_check(command, run_dir, &environment)?);
    }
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
    if let Some(command) = &then
        && check.is_none()
        && done_seen
        && !exited
    {
        check = Some(start_check(command, run_dir, &environment)?);
    }
    if let Some(mut c) = check {
        let left = Duration::from_secs(o.then_timeout).saturating_sub(c.started.elapsed()).max(Duration::from_secs(1));
        let mut code = None;
        if util::wait_for(&mut c.child, left, &mut code).map_err(|e| e.to_string())? {
            summary.insert("thenExit".into(), json!(code.unwrap_or(-1)));
        } else {
            c.tree.kill();
            let _ = c.child.kill();
            let _ = c.child.wait();
            summary.insert("thenExit".into(), json!(format!("killed after {} s", o.then_timeout)));
        }
    } else if then.is_some() {
        summary.insert("thenExit".into(), json!("not run: no done.json or Daz exited"));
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
    let _ = fs::copy(&log, run_dir.join("daz-log.txt"));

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
    summary.insert("instanceCreated".into(), json!(instance_items(&after, &o.instance)));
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
    summary.insert("leftAfterCleanup".into(), json!(instance_items(&daz_state(), &o.instance)));
    summary.insert("finished".into(), json!(win::local_stamp()));
    write_json(&run_dir.join("summary.json"), &Value::Object(summary))
}

/// Starts `command_line` outside this process's MSIX package (WMI Win32_Process.Create); its process id.
fn start_outside_package(command_line: &str, cwd: &Path) -> Result<u32, String> {
    let system = util::env_nonempty("SystemRoot").map_or_else(|| PathBuf::from(r"C:\Windows"), PathBuf::from);
    let powershell = system.join(r"System32\WindowsPowerShell\v1.0\powershell.exe");
    let script = "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = \
                  $env:DBMCP_INNER_COMMAND; CurrentDirectory = $env:DBMCP_INNER_CWD }; '{0} {1}' -f $r.ReturnValue, \
                  $r.ProcessId";
    let out = Command::new(&powershell)
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .env("DBMCP_INNER_COMMAND", command_line)
        .env("DBMCP_INNER_CWD", cwd)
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
        let job = take_value(&mut args, "--job")?;
        let options = take_options(&mut args)?;
        if !args.is_empty() {
            return Err(format!("unknown arguments: {}\n{USAGE}", args.join(" ")));
        }
        Ok((script, job, options))
    })();
    let (script, job, mut o) = match parsed {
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
    if o.instance.is_empty() || !o.instance.chars().all(|c| c.is_ascii_alphanumeric()) {
        println!("Instance must be letters and digits: {}", o.instance);
        return 2;
    }
    let absolute = |p: &Path| std::path::absolute(p).unwrap_or_else(|_| p.to_path_buf());
    if let Some(folder) = &o.bridge_scripts {
        if !folder.is_dir() {
            println!("no such folder: {}", folder.display());
            return 2;
        }
        o.bridge_scripts = Some(absolute(folder));
    }
    o.scripts_folder = o.scripts_folder.as_deref().map(absolute);
    if o.then.is_some() && o.then_check.is_some() {
        println!("--then or --then-check, not both");
        return 2;
    }
    let mut python = None;
    if let Some(check) = &o.then {
        if !check.is_file() {
            println!("no such file: {}", check.display());
            return 2;
        }
        o.then = Some(absolute(check));
        match util::require_python("--then") {
            Ok(p) => python = Some(p),
            Err(e) => {
                println!("{e}");
                return 2;
            }
        }
    }
    let running = win::process_ids("DAZStudio.exe");
    if !running.is_empty() {
        let ids: Vec<String> = running.iter().map(u32::to_string).collect();
        println!("Daz Studio is running (pid {}): close it first. This driver never closes a Daz it did not start.",
            ids.join(", "));
        return 3;
    }
    let root = util::root();
    let run_dir = root.join("work").join("daz-runs").join(format!("{}-{}", win::local_compact(), o.instance));
    let prepared = (|| -> Result<(), String> {
        fs::create_dir_all(&run_dir).map_err(|e| e.to_string())?;
        fs::copy(&script, run_dir.join("job.dsa")).map_err(|e| format!("{script}: {e}"))?;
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
    let mut words: Vec<String> = vec![exe.to_string_lossy().into_owned(), "daz-run".into(), "--inner".into(),
        "--run-dir".into(), run_dir.to_string_lossy().into_owned()];
    if let Some(p) = &python {
        words.extend(["--python".into(), p.to_string_lossy().into_owned()]);
    }
    words.extend(option_args(&o));
    let line: Vec<String> = words.iter().map(|w| util::quote_arg(w)).collect();
    let pid = match start_outside_package(&line.join(" "), &root) {
        Ok(pid) => pid,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let limit = o.timeout + o.then_timeout + 180;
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
    let mut ok = false;
    match fs::read_to_string(run_dir.join("result.json")) {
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
    let checked = o.then.is_some() || o.then_check.is_some();
    if checked {
        let exit = summary.get("thenExit").map(|v| v.as_str().map_or_else(|| v.to_string(), str::to_string));
        println!("then.txt (exit {}):", exit.unwrap_or_default());
        print!("{}", String::from_utf8_lossy(&fs::read(run_dir.join("then.txt")).unwrap_or_default()));
        let err = fs::read(run_dir.join("then-stderr.txt")).unwrap_or_default();
        println!("{}", last_lines(&String::from_utf8_lossy(&err), 20).join("\n"));
    }
    let v = verdict(&summary, o.keep, checked);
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
        assert_eq!(instance_targets("Smoke"), ("Studio6 [McSmoke]".into(), r"Software\DAZ\Studio6[McSmoke]".into()));
        let before = items(&[REAL_DIR, REAL_KEY]);
        let after = items(&[
            REAL_DIR,
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [McSmoke]",
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [BxTools]", // a sibling's (DazBlenderBridge)
            r"dir: C:\Users\u\AppData\Roaming\DAZ 3D\Studio6 [McSmoke2]", // another run of ours
            REAL_KEY,
            r"key: HKEY_CURRENT_USER\Software\DAZ\Studio6[McSmoke]",
            r"key: HKEY_CURRENT_USER\Software\DAZ\Studio6[ZhCheck]", // a sibling's (DAZ汉化)
        ]);
        assert_eq!(instance_items(&after, "Smoke"), [after[1].clone(), after[5].clone()]);
        assert_eq!(new_items(&before, &after, "Smoke"), [after[2].clone(), after[3].clone(), after[6].clone()]);
        // what is left after the cleanup is only this instance's (as tools/daz_run.ps1 reported it)
        let cleaned = items(&[REAL_DIR, &after[2], &after[3], REAL_KEY, &after[6]]);
        assert!(instance_items(&cleaned, "Smoke").is_empty());
        assert_eq!(instance_items(&cleaned, "Smoke2"), [after[3].clone()]);
    }

    #[test]
    fn the_options_reach_the_inner_part() {
        let mut args: Vec<String> = ["--instance", "Item2Modal", "--timeout", "300", "--then", r"C:\r\check.py",
            "--then-timeout", "420", "--prompts", "--then-at-start", "--repo-scripts", "--bridge-scripts", r"C:\b s"]
            .map(String::from).to_vec();
        let o = take_options(&mut args).unwrap();
        assert!(args.is_empty(), "{args:?}");
        assert_eq!((o.instance.as_str(), o.timeout, o.then_timeout), ("Item2Modal", 300, 420));
        assert!(o.prompts && o.then_at_start && o.repo_scripts && !o.no_listen && !o.keep);
        assert_eq!(o.bridge_scripts.as_deref(), Some(Path::new(r"C:\b s")));
        let mut again = option_args(&o);
        assert_eq!(take_options(&mut again).unwrap(), o);
        assert!(again.is_empty());
        let mut rust: Vec<String> = ["--then-check", "2", "--instance", "Item2Tools"].map(String::from).to_vec();
        let r = take_options(&mut rust).unwrap();
        assert_eq!((r.then.as_deref(), r.then_check.as_deref()), (None, Some("2")));
        assert_eq!(take_options(&mut option_args(&r)).unwrap(), r);
        let defaults = take_options(&mut Vec::new()).unwrap();
        assert_eq!((defaults.instance.as_str(), defaults.timeout, defaults.then_timeout), ("Smoke", 300, 300));
        assert!(take_options(&mut vec!["--timeout".into(), "soon".into()]).is_err());
        assert!(take_options(&mut vec!["--then".into()]).is_err());
    }

    #[test]
    fn the_environment_follows_the_options() {
        let (run, repo) = (Path::new(r"C:\run"), Path::new(r"C:\repo"));
        let get = |set: &[(&str, OsString)], k: &str| set.iter().find(|(n, _)| *n == k).map(|(_, v)| v.clone());
        let mut o = take_options(&mut Vec::new()).unwrap();
        let mut s = Map::new();
        let (set, unset) = environment(&o, run, repo, &mut s);
        assert_eq!(get(&set, "DBMCP_MAILBOX"), Some(run.join("dbmcp-mailbox").into()));
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run.join("dbb-mailbox").into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(run.join("no-dbb-scripts").into()));
        assert_eq!(unset, ["DBMCP_LISTEN", "DBMCP_SCRIPTS"]);
        assert_eq!((&s["dbmcpListen"], &s["dbmcpScripts"]), (&json!("unset"), &json!("built in")));
        o.no_listen = true;
        o.repo_scripts = true;
        o.bridge_scripts = Some(PathBuf::from(r"C:\bridge\scripts"));
        let (set, unset) = environment(&o, run, repo, &mut s);
        assert_eq!(get(&set, "DBMCP_LISTEN"), Some("0".into()));
        assert_eq!(get(&set, "DBMCP_SCRIPTS"), Some(r"C:\repo\daz\plugin\scripts".into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(r"C:\bridge\scripts".into()));
        assert!(unset.is_empty());
        assert_eq!(s["dbmcpScripts"], r"C:\repo\daz\plugin\scripts");
        o.scripts_folder = Some(PathBuf::from(r"C:\swap"));
        let (set, _) = environment(&o, run, repo, &mut s);
        assert_eq!(get(&set, "DBMCP_SCRIPTS"), Some(r"C:\swap".into()), "--scripts-folder wins over --repo-scripts");
    }

    fn shared(port: u32, token: &str) -> Map<String, Value> {
        let mut m = Map::new();
        m.insert(SETTINGS.into(), json!(json!({"port": port}).to_string()));
        m.insert(TOKEN.into(), json!(token));
        m
    }

    /// Negative control: a changed DazScriptServer setting or token file fails the run.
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
        assert!(!verdict(&summary(clean.clone(), true, &["dir: Studio6 [McSmoke]"], json!(0)), false, false).clean_ok);
        assert!(verdict(&summary(clean.clone(), false, &["x"], json!(0)), true, false).clean_ok, "--keep");
        for bad in [json!(1), json!("killed after 300 s"), json!("not run: no done.json or Daz exited")] {
            assert!(!verdict(&summary(clean.clone(), true, &[], bad.clone()), false, true).then_ok, "{bad}");
            assert!(verdict(&summary(clean.clone(), true, &[], bad), false, false).then_ok, "no --then");
        }
    }
}
