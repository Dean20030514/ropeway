// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the Daz drivers and their checks share (plan item 37: from tests/daz/accept_item2.py and the Check of
//! tests/daz/check_item2.py). A driver runs this program's `daz-run` with `--then-check <item>`, so the check runs as
//! `accept daz-check <item> <run folder>` outside the Claude app's MSIX package while Daz Studio is open, and then
//! checks what the run left behind. A check reads job.json, daz.pid and what the scene script wrote, calls the tools
//! through this repository's MCP server on the run's mailbox and writes check.json
//! (`{"mode", "ok", "checks", "record"}`, without the mode for one run alone) for its driver.
//!
//! The scene scripts of items 4a and later (tests/daz/item4a_scene.dsa) answer `cmd-<n>.json` files in the run
//! folder with `ack-<n>.json` (what Daz Studio reads itself, or an undo) until the check writes stop.json; then they
//! clear the scene and write result.json, which the driver reads after Daz closed.

use crate::live::client::Client;
use crate::live::{Record, clip, get, is_error, normcase, panic_text, py_eq, py_str, read_json, round, text_of, truthy,
    wait_until};
use crate::{catalog, daz_plugin, util};
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashSet};
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Instant, SystemTime};

/// Daz Studio's plugin (`daz_plugin::DLL`), one since root plan item 70.
pub const INSTALLED: &str = r"C:\Program Files\DAZ 3D\DAZStudio6\plugins\dsp_Ropeway.dll";
/// What the checks send through the mailbox themselves (rules M10, M13, M15, D1).
pub fn sender() -> Value {
    json!({"app": "Ropeway", "app_version": "0.1.0", "plugin_version": "check"})
}

pub fn built() -> PathBuf {
    daz_plugin::built_in(&daz_plugin::build_folder())
}

/// The SHA-256 of the built plugin when the installed one is that build; else the exit code 2, said (installing it
/// needs the user's approval in chat and their UAC click: AGENTS.md).
pub fn plugin_is_this_build() -> Result<String, u8> {
    let built = built();
    if !built.is_file() {
        println!("build the plugin first: cargo xtask build-daz-plugin");
        return Err(2);
    }
    let digest = sha256::file(&built).map_err(|e| {
        println!("{}: {e}", built.display());
        2u8
    })?;
    if sha256::file(Path::new(INSTALLED)).ok().as_deref() != Some(digest.as_str()) {
        println!("{INSTALLED} is not this build: install it first (needs the user's approval and UAC)");
        return Err(2);
    }
    Ok(digest)
}

/// The tools the plugin lists in its presence (rule D1): the Daz tools the app runs.
pub fn app_tools() -> Vec<Value> {
    let mut names: Vec<String> = catalog::tools("daz")
        .iter()
        .filter(|t| t["_runs"] == "app")
        .filter_map(|t| t["name"].as_str().map(str::to_string))
        .collect();
    names.sort();
    names.into_iter().map(Value::String).collect()
}

/// One `daz-run` of this program, started directly (not through cargo: a rebuild while it runs would fail), with
/// the run folder it named.
pub struct DazRun {
    pub exit: i32,
    pub stdout: String,
    pub stderr: String,
    pub seconds: f64,
    pub run: Option<PathBuf>,
}

impl DazRun {
    /// The end of its output, for a run that gave no run folder.
    pub fn output(&self) -> String {
        format!("{}{}", crate::live::tail(&self.stdout, 3000), crate::live::tail(&self.stderr, 1000))
    }
}

pub fn daz_run(args: &[String]) -> DazRun {
    daz_run_as("ai", args)
}

/// A `daz-run` of `kind`, `ai` or `transfer`.
pub fn daz_run_as(kind: &str, args: &[String]) -> DazRun {
    println!("> cargo xtask daz-run {kind} {}", args.join(" "));
    let started = Instant::now();
    let exe = std::env::current_exe().expect("this program's path");
    let out = Command::new(exe).args(["daz-run", kind]).args(args).current_dir(util::root()).output();
    let seconds = (started.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    match out {
        Ok(o) => {
            let stdout = String::from_utf8_lossy(&o.stdout).into_owned();
            let run = stdout.lines().find_map(|l| l.strip_prefix("run folder: ")).map(|p| PathBuf::from(p.trim()));
            DazRun { exit: o.status.code().unwrap_or(-1), stdout, stderr: String::from_utf8_lossy(&o.stderr).into(), seconds, run }
        }
        Err(e) => DazRun { exit: -1, stdout: String::new(), stderr: format!("starting daz-run: {e}"), seconds, run: None },
    }
}

/// A JSON file a run wrote, a byte order mark allowed; None when it is missing or not JSON.
pub fn run_json(path: &Path) -> Option<Value> {
    let text = fs::read_to_string(path).ok()?;
    serde_json::from_str(text.trim_start_matches('\u{feff}')).ok()
}

/// The checks of one Daz run that share what tests/daz/check_item2.py's Check had: the run, its job, Daz's process
/// id, the run's mailbox and the MCP client.
pub struct DazCheck {
    pub run: PathBuf,
    pub record: Record,
    pub data: Map<String, Value>,
    pub job: Value,
    pub pid: i64,
    pub root: PathBuf,
    pub client: Option<Client>,
    /// The last cmd-<n>.json sent to the scene script.
    pub n: usize,
    /// What the run saw but did not cause (other sessions' Daz Studios), for a check that keeps notes.
    pub notes: Option<Vec<Value>>,
}

impl DazCheck {
    pub fn new(run: &Path) -> DazCheck {
        let job = read_json(&run.join("job.json")).unwrap_or(Value::Null);
        let pid = fs::read_to_string(run.join("daz.pid")).expect("daz.pid").trim().parse().expect("daz.pid");
        DazCheck { run: run.to_path_buf(), record: Record::default(), data: Map::new(), job, pid,
            root: run.join("dazblender-mailbox"), client: None, n: 0, notes: None }
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.record.check(name, ok, detail)
    }

    /// A note: listed, never a failure.
    pub fn note(&mut self, text: &str) {
        println!("note {text}");
        self.notes.get_or_insert_with(Vec::new).push(json!(text));
    }

    pub fn presence_path(&self) -> PathBuf {
        self.root.join("presence").join(format!("daz-{}.json", self.pid))
    }

    pub fn presence(&self) -> Option<Value> {
        read_json(&self.presence_path())
    }

    /// The presence when Daz Studio is not busy.
    pub fn idle(&self) -> Option<Value> {
        self.presence().filter(|p| !truthy(&p["busy"]))
    }

    /// Files left in the mailbox's inbox, replies and results (rule M7).
    pub fn leftovers(&self) -> Vec<Value> {
        let mut found = Vec::new();
        for sub in ["inbox", "replies", "results"] {
            if let Ok((files, _)) = util::walk(&self.root.join(sub)) {
                found.extend(files.into_iter().map(|f| Value::String(format!("{sub}\\{}", f.replace('/', "\\")))));
            }
        }
        found
    }

    pub fn truth(&self) -> Value {
        read_json(&self.run.join("truth.json")).expect("truth.json")
    }

    pub fn start_client(&mut self) {
        self.client = Some(Client::new(&self.root, &self.run.join("server-stderr.txt"), "daz", "live-check"));
    }

    pub fn client(&self) -> &Client {
        self.client.as_ref().expect("start_client first")
    }

    /// (result, seconds) of one tool call, at most 90 s.
    pub fn tool(&self, name: &str, arguments: Value) -> (Value, f64) {
        self.client().tool(name, arguments)
    }

    pub fn tool_with(&self, name: &str, arguments: Value, timeout_s: f64) -> (Value, f64) {
        self.client().tool_with(name, arguments, timeout_s, None)
    }

    /// Closes the client and writes check.json; the exit code: 0 when every check passed.
    pub fn finish(self, mode: Option<&str>) -> u8 {
        if let Some(c) = &self.client {
            c.close();
        }
        let ok = !self.record.results.is_empty() && self.record.failed() == 0;
        let mut out = Map::new();
        if let Some(mode) = mode {
            out.insert("mode".into(), json!(mode));
        }
        out.insert("ok".into(), json!(ok));
        out.insert("checks".into(), Value::Array(self.record.results));
        if let Some(notes) = self.notes {
            out.insert("notes".into(), Value::Array(notes));
        }
        out.insert("record".into(), Value::Object(self.data));
        crate::live::write_json(&self.run.join("check.json"), &Value::Object(out));
        if ok { 0 } else { 1 }
    }
}

// ---------------------------------------------------------------- checks that talk to a scene script

/// A check the later ones depend on failed: the rest are skipped (the Python checks' Stop).
pub struct Stop(pub String);
pub type Step = Result<(), Stop>;

/// One tool call as the scene-script checks make it: the result, its data (None for an error or text that is not
/// JSON), its text and how long it took.
pub struct Called {
    pub r: Value,
    pub data: Option<Value>,
    pub text: String,
    pub seconds: f64,
}

impl Called {
    /// Python's `d or {}`.
    pub fn d(&self) -> Value {
        self.data.clone().filter(truthy).unwrap_or_else(|| json!({}))
    }

    /// Python's `d and ...`: data that is there and not empty.
    pub fn ok(&self) -> bool {
        self.data.as_ref().is_some_and(truthy)
    }

    /// Python's `d or text`, for a detail.
    pub fn shown(&self) -> Value {
        self.data.clone().filter(truthy).unwrap_or_else(|| json!(self.text))
    }
}

impl DazCheck {
    pub fn must(&mut self, name: &str, ok: bool, detail: Value) -> Step {
        if self.check(name, ok, detail) { Ok(()) } else { Err(Stop(name.to_string())) }
    }

    /// What Daz Studio reads itself, from the scene script: `op` with `fields`, answered within 90 s.
    pub fn daz(&mut self, op: &str, fields: Value) -> Result<Value, Stop> {
        self.daz_within(op, fields, 90.0)
    }

    /// daz() answered within `timeout_s` (a dForce simulation, item 19).
    pub fn daz_within(&mut self, op: &str, fields: Value, timeout_s: f64) -> Result<Value, Stop> {
        self.n += 1;
        let n = self.n;
        let mut command = fields.as_object().cloned().unwrap_or_default();
        command.insert("op".into(), json!(op));
        let tmp = self.run.join(format!("cmd-{n}.tmp"));
        fs::write(&tmp, util::ascii_json(&Value::Object(command))).expect("cmd file");
        fs::rename(&tmp, self.run.join(format!("cmd-{n}.json"))).expect("cmd file");
        let ack = self.run.join(format!("ack-{n}.json"));
        // not there yet, or still being written: read again
        let got = wait_until(|| read_json(&ack).filter(truthy), timeout_s, 0.1)
            .ok_or_else(|| Stop(format!("the scene script did not answer cmd-{n} ({op})")))?;
        if !truthy(&get(&got, "ok")) {
            return Err(Stop(format!("the scene script failed on cmd-{n} ({op}): {}", py_str(&get(&got, "error")))));
        }
        Ok(get(&got, "value"))
    }

    /// The scene as Daz Studio reads it: `props` are (node id, property name), `nodes` node ids.
    pub fn state(&mut self, props: &[(Value, &str)], nodes: &[Value]) -> Result<Value, Stop> {
        let props: Vec<Value> = props.iter().map(|(id, p)| json!({"id": id, "property": p})).collect();
        self.daz("state", json!({"props": props, "nodes": nodes}))
    }

    /// One tool call, kept in the record's `calls`; `args` null for none (sent as {}).
    pub fn called(&mut self, name: &str, args: Value, timeout_s: f64) -> Called {
        let sent = if args.is_null() { json!({}) } else { args.clone() };
        let (r, seconds) = self.client().tool_with(name, sent, timeout_s, None);
        let text = text_of(&r);
        let call = json!({"tool": name, "args": args, "error": is_error(&r), "seconds": seconds,
            "text": clip(&text, 400)});
        match self.data.get_mut("calls") {
            Some(Value::Array(calls)) => calls.push(call),
            _ => {
                self.data.insert("calls".into(), json!([call]));
            }
        }
        let data = if is_error(&r) { None } else { serde_json::from_str(&text).ok() };
        Called { r, data, text, seconds }
    }

    /// Whether a call is refused as invalid arguments with `words` in the message; and the message.
    pub fn refused(&mut self, name: &str, args: Value, words: &str) -> (bool, String) {
        let c = self.called(name, args, 90.0);
        (is_error(&c.r) && c.text.contains("invalid_arguments") && c.text.contains(words), c.text)
    }

    /// The final result of a call that may have become a job (a slow load): wait_for_job until it is not 'running'.
    pub fn follow(&self, mut r: Value) -> Value {
        while !is_error(&r) {
            let Ok(d) = serde_json::from_str::<Value>(&text_of(&r)) else { return r };
            if !(d.is_object() && get(&d, "status") == "running" && truthy(&get(&d, "job"))) {
                return r;
            }
            r = self.client().tool_with("wait_for_job", json!({"job": get(&d, "job")}), 90.0, None).0;
        }
        r
    }
}

/// `accept daz-check <item> <run folder>` of a check that talks to a scene script: `steps` in order, then that Daz
/// Studio is not left busy and the mailbox clean; a failed must() skips the rest, a crash is a failed check. Then
/// stop.json tells the scene script to clear the scene and write result.json (closing Daz would ask to save it
/// otherwise), and check.json is written. The exit code: 0 when every check passed.
pub fn run_steps(args: &[String], item: &str, steps: impl FnOnce(&mut DazCheck) -> Step) -> u8 {
    run_steps_with(args, item, |_| (), |c, _| steps(c), |_, _| {})
}

/// run_steps with a state of the check's own: `setup` makes it before the steps, `after` runs once the client is
/// closed, whatever the steps did, before the scene script is told to stop.
pub fn run_steps_with<T>(args: &[String], item: &str, setup: impl FnOnce(&mut DazCheck) -> T,
    steps: impl FnOnce(&mut DazCheck, &mut T) -> Step, after: impl FnOnce(&mut DazCheck, &T)) -> u8 {
    let [run] = args else {
        println!("usage: cargo xtask accept daz-check {item} <run folder>");
        return 2;
    };
    let run = std::path::absolute(run).unwrap_or_else(|_| run.into());
    let mut c = DazCheck::new(&run);
    c.data.insert("calls".into(), json!([]));
    let mut state = setup(&mut c);
    let outcome = catch_unwind(AssertUnwindSafe(|| -> Step {
        steps(&mut c, &mut state)?;
        let p = wait_until(|| c.idle(), 30.0, 0.1);
        c.check("Daz Studio is not left busy", p.is_some(), p.unwrap_or(Value::Null));
        let left = c.leftovers();
        c.check("mailbox left clean (rule M7)", left.is_empty(), json!(left));
        Ok(())
    }));
    match outcome {
        Ok(Ok(())) => {}
        Ok(Err(Stop(why))) => {
            c.check("later checks skipped", false, json!(why));
        }
        Err(payload) => {
            let presence = c.presence().map_or("None".into(), |p| p.to_string());
            c.check("check ran", false, json!(format!("{}; presence then: {presence}", panic_text(&*payload))));
        }
    }
    if let Some(client) = c.client.take() {
        client.close();
    }
    after(&mut c, &state);
    let _ = fs::write(run.join("stop.json"), "{}");
    let result = run.join("result.json");
    wait_until(|| result.exists().then_some(()), 60.0, 0.1);
    c.finish(None)
}

// ---------------------------------------------------------------- the driver side

/// One daz-run of a scene script with this program's check, and the record its driver keeps.
pub struct Driven {
    pub record: Map<String, Value>,
    pub run: PathBuf,
    pub summary: Value,
    /// check.json, null when the check wrote none.
    pub inner: Value,
}

/// A daz-run of tests/daz/<scene> as instance Mc<instance> with `job`, the check `accept daz-check <item>` and
/// daz-run's `flags`; `record` gets driver_exit, seconds, checks, run, summary and the check's checks and record.
/// Else the exit code: 3 for a Daz Studio that is open, 1 for a run that gave no run folder (said).
pub fn drive(mut record: Map<String, Value>, item: &str, scene: &str, instance: &str, job: &Value, then_s: u32,
    flags: &[&str]) -> Result<Driven, u8> {
    let tmp = util::TempDir::new(&format!("dbmcp-item{item}-")).expect("a temporary folder");
    let job_file = tmp.path().join("job.json");
    fs::write(&job_file, util::ascii_json(job)).expect("job.json");
    let scene = util::root().join("tests").join("daz").join(scene);
    let mut cmd: Vec<String> = vec!["--script".into(), scene.display().to_string(), "--instance".into(),
        instance.into(), "--job".into(), job_file.display().to_string(), "--timeout".into(), "300".into(),
        "--then-check".into(), item.into(), "--then-timeout".into(), then_s.to_string()];
    cmd.extend(flags.iter().map(|f| f.to_string()));
    let r = daz_run(&cmd);
    record.insert("driver_exit".into(), json!(r.exit));
    record.insert("seconds".into(), json!(r.seconds));
    record.entry("checks").or_insert_with(|| json!([]));
    let Some(run) = r.run.clone().filter(|_| r.exit != 3) else {
        println!("{}", r.output());
        return Err(if r.exit == 3 { 3 } else { 1 });
    };
    record.insert("run".into(), json!(run.display().to_string()));
    let summary = run_json(&run.join("summary.json")).unwrap_or(Value::Null);
    record.insert("summary".into(), summary.clone());
    let inner = run_json(&run.join("check.json")).unwrap_or(Value::Null);
    let mut d = Driven { record, run, summary, inner };
    if d.inner.is_null() {
        d.check(&format!("the check (accept daz-check {item}) ran"), false, get(&d.summary, "thenExit"));
    } else {
        let checks = get(&d.inner, "checks").as_array().cloned().unwrap_or_default();
        if let Some(Value::Array(all)) = d.record.get_mut("checks") {
            all.extend(checks);
        }
        d.record.insert("record".into(), get(&d.inner, "record"));
    }
    Ok(d)
}

impl Driven {
    pub fn check(&mut self, name: &str, ok: bool, detail: Value) {
        if let Some(Value::Array(all)) = self.record.get_mut("checks") {
            all.push(json!({"check": name, "ok": ok, "detail": detail}));
        }
    }

    /// What the scene script wrote when it stopped (result.json), null when it wrote none.
    pub fn scene_result(&self) -> Value {
        run_json(&self.run.join("result.json")).unwrap_or(Value::Null)
    }

    /// The scene script served the check, stopped when told and left Daz Studio nothing to save. Closing may still be
    /// killed: with prompts on, a new instance shows Daz Studio's welcome (sign-in) wizard once the startup script
    /// ends, and nothing here answers it (seen 2026-12-06 through UI Automation).
    pub fn served_checks(&mut self) {
        let result = self.scene_result();
        self.record.insert("scene_result".into(), result.clone());
        self.check("the scene script served the check and stopped when told (result.json)",
            truthy(&result) && truthy(&get(&result, "ok")), result.clone());
        let closed = get(&self.summary, "closed");
        self.record.insert("closed".into(), closed.clone());
        self.check("nothing left to save when Daz closes (the scene script cleared the scene)", cleared(&result),
            json!({"scene": result, "closed": closed}));
    }

    /// The same as one check, for a scene script whose `ok` says both.
    pub fn served_and_cleared_check(&mut self) {
        let result = self.scene_result();
        self.record.insert("scene_result".into(), result.clone());
        self.check("the scene script served the check, stopped when told and cleared the scene (result.json)",
            truthy(&get(&result, "ok")) && cleared(&result), result);
        self.record.insert("closed".into(), get(&self.summary, "closed"));
    }

    /// The real profile unchanged (or put back); the instance folder and key removed. The record gets "new_items", what
    /// appeared in the Daz profile meanwhile.
    pub fn cleanup_checks(&mut self) {
        self.record.insert("new_items".into(), get(&self.summary, "newItems"));
        let profile = get(&self.summary, "realProfile");
        let unchanged = profile.as_object().is_some_and(|p| {
            !p.is_empty() && p.values().all(|v| v == "unchanged" || v == "changed, restored")
        });
        self.check("the real Daz profile unchanged or put back", unchanged, profile);
        let s = &self.summary;
        let removed = truthy(&get(s, "instanceRemoved")) && !truthy(&get(s, "leftAfterCleanup"));
        let detail = json!({"created": get(s, "instanceCreated"), "left": get(s, "leftAfterCleanup")});
        self.check("instance folder and key removed", removed, detail);
    }

    /// A note on the profile folders or keys other sessions made meanwhile (after cleanup_checks).
    pub fn note_new_items(&mut self) {
        let new_items = get(&self.summary, "newItems");
        if truthy(&new_items) {
            self.note(&format!("Daz profile folders or keys that appeared meanwhile, not this run's (other sessions; \
                left alone): {new_items}"));
        }
    }

    /// A note in the record's notes (a driver that keeps them starts the record with "notes": []).
    pub fn note(&mut self, text: &str) {
        match self.record.get_mut("notes") {
            Some(Value::Array(notes)) => notes.push(json!(text)),
            _ => {
                self.record.insert("notes".into(), json!([text]));
            }
        }
    }

    /// Nothing in a content directory Daz Studio mapped (the check's record "content_dirs") or the two default
    /// libraries was created or changed at or after `since`; the record gets "content_check". Daz Studio touches the
    /// root of each content directory when it starts (measured 2026-12-08, item 19): a root's own time is a note;
    /// anything created or changed below a root fails the check.
    pub fn content_check(&mut self, since: SystemTime) {
        let content_dirs = get(&get(&self.inner, "record"), "content_dirs").as_array().cloned().unwrap_or_default();
        let mut dirs: Vec<String> = Vec::new();
        for dir in content_dirs.iter().map(py_str).chain(libraries()) {
            if !dirs.contains(&dir) {
                dirs.push(dir);
            }
        }
        let t = Instant::now();
        let changed = changed_since(&dirs, since);
        let first = |items: &[String], n: usize| json!(items.iter().take(n).collect::<Vec<_>>());
        self.record.insert("content_check".into(), json!({"folders": dirs, "entries": changed.count,
            "seconds": round(t.elapsed().as_secs_f64(), 1), "unreadable": first(&changed.unreadable, 20),
            "written": first(&changed.found, 50)}));
        let roots: HashSet<String> = dirs.iter().map(|x| absolute_case(x)).collect();
        let (touched, below): (Vec<String>, Vec<String>) =
            changed.found.iter().cloned().partition(|p| roots.contains(&absolute_case(p)));
        if !touched.is_empty() {
            self.note(&format!("content directory roots whose own modification time changed (Daz Studio does this at \
                start; nothing below them was created or changed unless the check above says so): {touched:?}"));
        }
        self.check("nothing in the content directories Daz Studio mapped (and the default libraries) was created or \
            changed since the run began", !content_dirs.is_empty() && below.is_empty(),
            json!({"written": first(&below, 20), "total": below.len(), "roots_touched": touched, "folders": dirs,
                "entries": changed.count}));
    }

    /// Prints the checks and notes, writes work/daz-runs/<name>-<started>.json and says `label`: PASS or FAIL; the
    /// exit code.
    pub fn finish(self, name: &str, label: &str) -> u8 {
        finish_record(self.record, name, label, &[])
    }
}

/// What the scene script read after clearing the scene (its result.json): nothing left, nothing to save.
fn cleared(result: &Value) -> bool {
    get(result, "needs_save_after_clear") == false && py_eq(&get(result, "nodes_after_clear"), &json!(0))
}

/// `cargo xtask accept daz <item>`'s start when `--repo-scripts` is its only option: whether it was given, and the
/// installed plugin's SHA-256; else the exit code, said.
pub fn repo_scripts_start(mut args: Vec<String>, item: &str) -> Result<(bool, String), u8> {
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    if !args.is_empty() {
        println!("usage: cargo xtask accept daz {item} [--repo-scripts]");
        return Err(2);
    }
    Ok((repo_scripts, plugin_is_this_build()?))
}

/// The driver of items 4a and 9b: one run of tests/daz/item<item>_scene.dsa with Daz's prompts on.
pub fn drive_prompted(args: Vec<String>, item: &str) -> u8 {
    let (repo_scripts, digest) = match repo_scripts_start(args, item) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut flags = vec!["--prompts"];
    if repo_scripts {
        flags.push("--repo-scripts");
    }
    let record = record_start(Some(repo_scripts), &digest);
    let job = json!({"serveSeconds": 1200});
    let mut d = match drive(record, item, &format!("item{item}_scene.dsa"), &format!("Item{item}"), &job, 1200, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    d.served_checks();
    d.cleanup_checks();
    d.finish(&format!("item{item}"), &format!("item {item} acceptance"))
}

/// The driver of item 13: one run of tests/daz/item4a_scene.dsa without Daz's prompts.
pub fn drive_plain(args: &[String], item: &str, label: &str) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask accept daz {item}");
        return 2;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let record = record_start(None, &digest);
    let instance = format!("Item{item}");
    let mut d = match drive(record, item, "item4a_scene.dsa", &instance, &json!({"serveSeconds": 900}), 900, &[]) {
        Ok(d) => d,
        Err(code) => return code,
    };
    d.served_and_cleared_check();
    d.cleanup_checks();
    d.finish(&format!("item{item}"), label)
}

/// A driver's end: prints the record's checks and notes, writes it to work/daz-runs/<name>-<started>.json, prints
/// `extra` and says `label`: PASS or FAIL; the exit code.
pub fn finish_record(record: Map<String, Value>, name: &str, label: &str, extra: &[String]) -> u8 {
    let list = |key: &str| record.get(key).and_then(Value::as_array).cloned().unwrap_or_default();
    let (checks, notes) = (list("checks"), list("notes"));
    for c in &checks {
        let ok = c["ok"] == true;
        let tail = if ok { String::new() } else { format!(": {}", py_str(&c["detail"])) };
        println!("{}{}{tail}", if ok { "ok   " } else { "FAIL " }, py_str(&c["check"]));
    }
    for n in &notes {
        println!("note {}", py_str(n));
    }
    let started = py_str(&record.get("started").cloned().unwrap_or(Value::Null));
    let path = util::root().join("work").join("daz-runs").join(format!("{name}-{started}.json"));
    let _ = fs::create_dir_all(path.parent().unwrap());
    crate::live::write_json(&path, &Value::Object(record));
    let ok = !checks.is_empty() && checks.iter().all(|c| c["ok"] == true);
    println!("record: {}", path.display());
    for line in extra {
        println!("{line}");
    }
    let noted = if notes.is_empty() { String::new() } else { format!(" ({} note(s))", notes.len()) };
    println!("{label}: {}{noted}", if ok { "PASS" } else { "FAIL" });
    if ok { 0 } else { 1 }
}

/// The record a driver starts with: when it started, `--repo-scripts` (when the item has it) and the plugin.
pub fn record_start(repo_scripts: Option<bool>, digest: &str) -> Map<String, Value> {
    let mut record = Map::new();
    record.insert("started".into(), json!(win::local_compact()));
    if let Some(r) = repo_scripts {
        record.insert("repo_scripts".into(), json!(r));
    }
    record.insert("plugin_sha256".into(), json!(digest));
    record
}

// ---------------------------------------------------------------- what a run must not touch

/// Python's normcase(abspath(path)).
fn absolute_case(path: &str) -> String {
    normcase(&std::path::absolute(path).map_or_else(|_| path.to_string(), |p| p.display().to_string()))
}

/// The user's two default content libraries (AGENTS.md: never written into).
pub fn libraries() -> Vec<String> {
    let profile = std::env::var("USERPROFILE").unwrap_or_default();
    vec![r"C:\Users\Public\Documents\My DAZ 3D Library".into(),
        Path::new(&profile).join("Documents").join("DAZ 3D").join("Studio").join("My Library").display().to_string()]
}

/// The running Daz Studios' process ids.
pub fn daz_pids() -> BTreeSet<u32> {
    win::process_ids("DAZStudio.exe").into_iter().collect()
}

/// What changed_since found.
pub struct Changed {
    /// Paths created or modified at or after the time asked, the folders themselves included.
    pub found: Vec<String>,
    /// Folders and entries that could not be read.
    pub unreadable: Vec<String>,
    /// Entries looked at.
    pub count: u64,
}

/// Everything under `folders` created or modified at or after `since`. Read only; links and junctions are not
/// followed. A folder's own time comes from its own metadata: the time its parent's listing gives lags behind (NTFS),
/// and a file added to or deleted from it shows only there.
pub fn changed_since(folders: &[String], since: SystemTime) -> Changed {
    fn newer(meta: &fs::Metadata, since: SystemTime) -> bool {
        [meta.modified().ok(), meta.created().ok()].into_iter().flatten().any(|t| t >= since)
    }
    let mut out = Changed { found: Vec::new(), unreadable: Vec::new(), count: 0 };
    let (mut seen, mut stack) = (HashSet::new(), Vec::new());
    for top in folders {
        let key = crate::live::normcase(&std::path::absolute(top).map_or_else(|_| top.clone(), |p| p.display().to_string()));
        if seen.contains(&key) || !Path::new(top).is_dir() {
            continue;
        }
        seen.insert(key);
        stack.push(PathBuf::from(top));
        match fs::metadata(top) {
            Ok(meta) if newer(&meta, since) => out.found.push(top.clone()),
            Ok(_) => {}
            Err(_) => out.unreadable.push(top.clone()),
        }
    }
    while let Some(folder) = stack.pop() {
        let entries = match fs::read_dir(&folder) {
            Ok(entries) => entries,
            Err(_) => {
                out.unreadable.push(folder.display().to_string());
                continue;
            }
        };
        for entry in entries {
            let Ok(entry) = entry else {
                out.unreadable.push(folder.display().to_string());
                break;
            };
            out.count += 1;
            let path = entry.path();
            // a link or junction is a reparse point: neither is_dir() nor followed
            let is_folder = entry.file_type().is_ok_and(|t| t.is_dir());
            let meta = if is_folder { fs::symlink_metadata(&path) } else { entry.metadata() };
            let Ok(meta) = meta else {
                out.unreadable.push(path.display().to_string());
                continue;
            };
            if newer(&meta, since) {
                out.found.push(path.display().to_string());
            }
            if is_folder && seen.insert(crate::live::normcase(&path.display().to_string())) {
                stack.push(path);
            }
        }
    }
    out
}

/// Sets the flag when dropped: a watcher thread ends even when the call it watches panics.
pub struct SetOnDrop<'a>(pub &'a AtomicBool);

impl Drop for SetOnDrop<'_> {
    fn drop(&mut self) {
        self.0.store(true, Ordering::Relaxed);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn changed_since_finds_what_is_new_and_not_what_is_old() {
        let tmp = util::TempDir::new("dbmcp-changed-").unwrap();
        let top = tmp.path().join("lib");
        fs::create_dir_all(top.join("old").join("deeper")).unwrap();
        fs::write(top.join("old").join("deeper").join("a.duf"), "x").unwrap();
        std::thread::sleep(Duration::from_millis(50));
        let since = SystemTime::now();
        std::thread::sleep(Duration::from_millis(50));
        let folders = [top.display().to_string()];
        let before = changed_since(&folders, since);
        assert!(before.found.is_empty(), "{:?}", before.found);
        assert_eq!(before.count, 3);
        fs::write(top.join("old").join("deeper").join("b.duf"), "y").unwrap();
        let after = changed_since(&folders, since);
        let names: Vec<String> =
            after.found.iter().map(|p| Path::new(p).file_name().unwrap().to_string_lossy().into_owned()).collect();
        // the new file, and the folder it went into (its own time); not the folders above it
        assert_eq!(names.iter().filter(|n| *n == "b.duf" || *n == "deeper").count(), 2, "{names:?}");
        assert!(!names.contains(&"a.duf".to_string()) && !names.contains(&"old".to_string()), "{names:?}");
        assert_eq!(after.count, 4);
        // the same folder twice, once with forward slashes, is walked once
        let twice = [top.display().to_string(), top.display().to_string().replace('\\', "/")];
        assert_eq!(changed_since(&twice, since).count, 4);
    }
}
