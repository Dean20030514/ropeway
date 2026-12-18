// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 19 [--bridge <repo>] [--versions 5.2,5.3]`: plan item 19's acceptance, DazBlenderBridge
//! 0.2.0 through the tools: clothing sent without its figure attaches in Blender, dForce results go out as vertex caches
//! (heavy: one Daz run with Genesis 9 and a dForce simulation, and Blender 5.2 and 5.3 started from its check, both open
//! at once). Ported from tests/daz/accept_item19.py and check_item19.py (plan item 37).
//!
//! Item 19 changed only the Daz tool script, not the plugin, so the run uses the repository's daz/plugin/scripts
//! (daz-run --repo-scripts, DBMCP_SCRIPTS); the installed dsp_DazBlenderMCP.dll must be there (plan item 13's build or
//! later: its presence must list the catalog's tools, which the check asserts), and one that differs from build/ is
//! said, not refused. DazBlenderBridge's Daz scripts and Blender extension come from its repository (--bridge, default
//! ..\DazBlenderBridge; --bridge-scripts, and the check's Blenders assemble its extension into their throwaway
//! profiles), never from the Ferry installed in the user's real setup. The run goes through daz-run (instance McItem19,
//! removed afterwards) with tests/daz/item19_scene.dsa and the check `accept daz-check 19`, which starts the Blenders
//! (each in a throwaway profile on the run's mailbox, with crate::live::blender's isolation and its own DBB_MAILBOX).
//! Content is read from the user's content library, never written there; every package is in the run folder.
//! Afterwards, with Daz closed: the scene script cleared the scene, the real Daz profile and DazScriptServer's settings
//! and token file are unchanged, the instance folder and key are gone, and nothing in a content directory Daz mapped
//! (and the two default libraries) was created or changed since the run began. Processes other sessions start or stop
//! meanwhile are notes, not failures. Writes work/daz-runs/item19-<time>.json; exit 0 = every check passed, 3 = a Daz
//! is open (never closed here).
//!
//! The check starts one Blender per version in job.json, at the same time, one Blender server for each (use_instance)
//! and the Daz server, which names each Blender by blender_pid. Genesis 9 and DazBlenderBridge's sim_g9.dsa shirt (the
//! dForce "LVA Shirt") come from the user's content library. Then:
//!   a. attaching (rules D11, B13, S18): Genesis 9 alone goes to each Blender with send_to_blender; the shirt is loaded
//!      fitted to it and goes alone (export.nodes = [the shirt]; to the last Blender as the selection, without nodes):
//!      without_figure names the shirt and Genesis 9 (export_to_blender's next, called directly, says it attaches only
//!      to a Genesis 9 already imported), the import's shirt row has attached_to naming the mesh and armature the first
//!      send made, Blender has no second armature, both sides give the repository's DazBlenderBridge version (0.2.0 or
//!      later) and the send no note; two undos in Blender take both imports back;
//!   b. not attachable (rule B13): the shirt sent alone again into that Blender, now without Genesis 9: it comes in on
//!      its own, without attached_to, with DazBlenderBridge's warning (recorded); one undo takes it back;
//!   c. simulation (rule D11): sim_g9.dsa's gentle motion keyed on Genesis 9 (30 fps), dForce over a play range of 30
//!      frames; export_to_blender (and send_to_blender) with simulation but no animation is invalid_arguments and writes
//!      nothing; send_to_blender with animation and simulation: animation.caches >= 1 and the shirt's cache in the
//!      package, the shirt plays it in Blender (Mesh Cache first, armature off) with Daz Studio's simulated shape at two
//!      frames within 0.001 cm and away from its rest shape (as DazBlenderBridge's tests/blender/check_sim_g9.py
//!      checks); Daz Studio's keys, time, undo history and simulation are as they were;
//!   d. the user's Blender profile folder and the system temp folder's quit.blend are as they were; Blenders and Daz
//!      Studios this run did not start are listed before and after: a change there (other sessions) is a note, not a
//!      failure.
//! A failure in one Blender is recorded and the next Blender still runs; a failed step is recorded and the next step
//! runs, except in start, load_figure, load_shirt and simulate, which the later ones cannot do without. A watchdog
//! stops the Blenders the check started before daz-run would kill the check itself.

use super::blender3::exit;
use super::blender5;
use super::daz::{Called, DazCheck, INSTALLED, Step, Stop, app_tools, built, daz_pids, drive, finish_record,
    run_steps_with};
use super::daz12::{FIGURE_NODE, after_undo_on, folder, has, keys, long_on, pick, py_on, state_on, tool_names};
use super::daz24::py_repr;
use super::daz4a::FIGURE;
use super::daz5a::{Bridge, list};
use super::daz5b::same_path;
use super::scene::{diff, first};
use crate::live::blender::{Instance, Proc, Run, blender_exe, blender_pids, changed, profile_snapshot, stat_or_none,
    system_quit};
use crate::live::client::Client;
use crate::live::{at, clip, get, is_error, nth, panic_text, py_eq, py_str, read_json, round, text_of, truthy,
    wait_until};
use crate::{sha256, util};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::ffi::OsString;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime};

/// The check: two Blenders, six sends, a dForce simulation of up to SIMULATE_SECONDS.
const THEN_SECONDS: u32 = 3600;
const SIMULATE_SECONDS: u32 = 900;
// DazBlenderBridge's tests/daz/sim_g9.dsa: the dForce LVA Shirt of "dForce Leather Viking Armor for Genesis 9"
const SHIRT: &str = "/People/Genesis 9/Clothing/Daz Originals/dForce Leather Viking Armor for Genesis 9/LVA Shirt.duf";
/// Plan item 18: both sides refuse an older DazBlenderBridge.
const BRIDGE_LEAST: (u64, u64, u64) = (0, 2, 0);
/// The play range 0-29: sim_g9.dsa's first 30 frames.
const PLAY_LAST: i64 = 29;
const SIM_FRAMES: i64 = PLAY_LAST + 1;
const CURRENT: i64 = 10;
/// The shirt read here before and after the exports: the simulation kept.
const PROBE: i64 = 20;
const TRUTH_FRAMES: [i64; 2] = [15, PLAY_LAST];
/// check_sim_g9.py's tolerance.
const TOL_CM: f64 = 1e-3;
/// The cached shirt at the last frame is at least this far from its rest shape somewhere.
const MOVED_CM: f64 = 0.5;
/// Steps the later ones cannot do without: a failure there stops the run; in any other step it is recorded and the
/// next step runs (the simulation part does not need the attaching part to pass).
const ESSENTIAL: [&str; 4] = ["start", "load_figure", "load_shirt", "simulate"];

// In Blender: the shirt's modifiers, the scene's other objects with a Mesh Cache, and at each (frame, file) the
// evaluated shirt without subdivision, world space in Daz cm (DazBlenderBridge's axes, as its _checks.py), written to
// the file, and how far (cm) its evaluated vertices are from the mesh's rest coordinates. The frame and the
// subdivision switches are put back.
const SIM_EVAL: &str = r#"
import importlib, json
_axes = importlib.import_module("bl_ext.user_default.dbb_bridge.dbb_format.axes")
_o = D.objects[@OBJECT@]
_s = C.scene
_was = _s.frame_current
_out = {"modifiers": [[m.name, m.type, m.show_viewport, m.show_render] for m in _o.modifiers],
        "others_with_cache": [o.name for o in _s.objects
                              if o is not _o and any(m.type == "MESH_CACHE" for m in o.modifiers)],
        "vertices": len(_o.data.vertices), "frames": {}}
_rest = [tuple(v.co) for v in _o.data.vertices]
_sub = [m for m in _o.modifiers if m.type == "SUBSURF" and m.show_viewport]
for _m in _sub:
    _m.show_viewport = False
try:
    for _f, _path in @FRAMES@:
        _s.frame_set(_f)
        C.view_layer.update()
        _ev = _o.evaluated_get(C.evaluated_depsgraph_get())
        _me = _ev.to_mesh()
        try:
            _mw = _ev.matrix_world
            _flat = [round(c, 6) for v in _me.vertices for c in _axes.point_to_daz(tuple(_mw @ v.co))]
            _moved = max((max(abs(a - b) for a, b in zip(v.co, r)) for v, r in zip(_me.vertices, _rest)), default=0.0)
            _n = len(_me.vertices)
        finally:
            _ev.to_mesh_clear()
        with open(_path, "w", encoding="ascii") as _fh:
            json.dump(_flat, _fh)
        _out["frames"][str(_f)] = {"vertices": _n, "moved_from_rest_cm": _moved / _axes.DAZ_TO_BLENDER_SCALE}
finally:
    for _m in _sub:
        _m.show_viewport = True
    _s.frame_set(_was)
_out
"#;

// ---------------------------------------------------------------- the driver

pub fn main(mut args: Vec<String>) -> u8 {
    let usage = "usage: cargo xtask accept daz 19 [--bridge <repo>] [--versions 5.2,5.3]";
    let versions: Vec<String> = match util::take_value(&mut args, "--versions") {
        Ok(v) => v.map_or_else(|| vec!["5.2".into(), "5.3".into()],
            |v| v.split(',').filter(|s| !s.is_empty()).map(String::from).collect()),
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let bridge = match Bridge::take(&mut args) {
        Ok(b) => b,
        Err(code) => return code,
    };
    if !args.is_empty() {
        println!("{usage}");
        return 2;
    }
    if !bridge.scripts.join("dbb_export.js").is_file() || !bridge.repo.join("tools").join("build_blender_ext.py").is_file()
    {
        println!("DazBlenderBridge not found at {}: give --bridge <repository>", bridge.repo.display());
        return 2;
    }
    let missing: Vec<&str> = versions.iter().filter(|v| !blender_exe(v).is_file()).map(String::as_str).collect();
    if versions.is_empty() || !missing.is_empty() {
        let what = if missing.is_empty() { "(none given)".to_string() } else { missing.join(", ") };
        println!("Blender {what} not found");
        return 2;
    }
    let tool_scripts = util::root().join("daz").join("plugin").join("scripts"); // what daz-run --repo-scripts gives
    if !tool_scripts.join("dbmcp_tools.dsa").is_file() {
        println!("no dbmcp_tools.dsa in {}", tool_scripts.display());
        return 2;
    }
    if !Path::new(INSTALLED).is_file() {
        println!("{INSTALLED} is missing: install the plugin first (needs the user's approval and UAC)");
        return 2;
    }
    // --repo-scripts: the tool script is the repository's, whatever DLL is installed; the DLL only has to list the
    // catalog's tools (checked in the run). Recorded, not refused, when it differs from build/.
    let installed = sha256::file(Path::new(INSTALLED)).ok();
    let built = sha256::file(&built()).ok();
    if installed != built {
        let short = |d: &Option<String>| d.as_deref().unwrap_or("none").chars().take(12).collect::<String>();
        println!("note: the installed plugin is not build/daz-plugin's ({} vs {}); the run uses the repository's tool \
            script (--repo-scripts)", short(&installed), short(&built));
    }
    let since = SystemTime::now() - Duration::from_secs(2);
    let mut record = Map::new();
    record.insert("started".into(), json!(crate::win::local_compact()));
    record.insert("plugin_installed_sha256".into(), json!(installed));
    record.insert("plugin_built_sha256".into(), json!(built));
    record.insert("repo_scripts".into(), json!(tool_scripts.display().to_string()));
    record.insert("bridge".into(), json!(bridge.repo.display().to_string()));
    record.insert("versions".into(), json!(versions));
    record.insert("checks".into(), json!([]));
    record.insert("notes".into(), json!([]));
    let scripts = bridge.scripts.display().to_string();
    // checkSeconds: the check's watchdog stops its Blenders before daz-run would kill the check itself
    let job = json!({"serveSeconds": THEN_SECONDS + 300, "bridgeRepo": util::slashes(&bridge.repo),
        "bridgeScripts": util::slashes(&bridge.scripts), "versions": versions, "simulateSeconds": SIMULATE_SECONDS,
        "checkSeconds": THEN_SECONDS - 300});
    let flags = ["--bridge-scripts", scripts.as_str(), "--repo-scripts"];
    let mut d = match drive(record, "19", "item19_scene.dsa", "Item19", &job, THEN_SECONDS, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    for n in get(&d.inner, "notes").as_array().cloned().unwrap_or_default() {
        d.note(&py_str(&n));
    }
    let used = get(&d.summary, "dbmcpScripts");
    d.check("the repository's tool script ran (daz-run --repo-scripts: DBMCP_SCRIPTS = daz/plugin/scripts)",
        same_path(&used, &json!(tool_scripts.display().to_string())), used);
    let dbb = get(&d.summary, "dbbScripts");
    d.check("DBB_SCRIPTS was DazBlenderBridge's repository scripts", same_path(&dbb, &json!(scripts)), dbb);
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script served the check, stopped when told and cleared the scene (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)), result);
    d.cleanup_checks("real Daz profile and DazScriptServer settings and token unchanged");
    let new_items = get(&d.summary, "newItems");
    d.record.insert("new_items".into(), new_items.clone());
    if truthy(&new_items) {
        d.note(&format!("Daz profile folders or keys that appeared meanwhile, not this run's (other sessions; left \
            alone): {new_items}"));
    }
    d.content_check(since);
    let pid = get(&d.summary, "dazPid");
    let others: Vec<u32> = daz_pids().into_iter().filter(|p| Some(i64::from(*p)) != pid.as_i64()).collect();
    if !others.is_empty() {
        d.note(&format!("Daz Studios running now that this run did not start (other sessions; never touched): \
            {others:?}"));
    }
    if pid.as_i64().is_some_and(|p| daz_pids().iter().any(|q| i64::from(*q) == p)) {
        d.check("this run's Daz Studio is closed", false, json!({"pid": pid, "closed": get(&d.summary, "closed")}));
    }
    d.record.insert("closed".into(), get(&d.summary, "closed"));
    let run = format!("run folder: {}", d.run.display());
    finish_record(d.record, "item19", "item 19 acceptance", &[run])
}

// ---------------------------------------------------------------- what the check reads

/// '0.2.0' -> (0, 2, 0) (a missing third part 0); None for anything else.
fn version_numbers(text: &Value) -> Option<(u64, u64, u64)> {
    fn digits(s: &str) -> (&str, &str) {
        s.split_at(s.find(|c: char| !c.is_ascii_digit()).unwrap_or(s.len()))
    }
    let text = if text.is_null() { String::new() } else { py_str(text) };
    let (a, rest) = digits(&text);
    let (b, rest) = digits(rest.strip_prefix('.')?);
    if a.is_empty() || b.is_empty() {
        return None;
    }
    let c = rest.strip_prefix('.').map(|r| digits(r).0).filter(|c| !c.is_empty()).unwrap_or("0");
    Some((a.parse().ok()?, b.parse().ok()?, c.parse().ok()?))
}

/// The version DazBlenderBridge's repository names on each side.
fn bridge_versions(repo: &str) -> Value {
    let mut out = Map::new();
    for (rel, start, end) in [("daz/Scripts/DazBlenderBridge/dbb_export.js", "const PLUGIN_VERSION = \"", "\";"),
        ("blender/dbb_bridge/exporter.py", "PLUGIN_VERSION = \"", "\"")] {
        let text = fs::read_to_string(Path::new(repo).join(rel)).unwrap_or_default();
        let found = text.lines().find_map(|line| {
            let rest = line.strip_prefix(start)?;
            let n = rest.find('"')?;
            (n > 0 && rest[n..].starts_with(end)).then(|| rest[..n].to_string())
        });
        out.insert(rel.into(), json!(found));
    }
    Value::Object(out)
}

/// A JSON file the run wrote; its absence ends the step (Python's FileNotFoundError).
fn load_json(path: &Path) -> Value {
    read_json(path).unwrap_or_else(|| panic!("FileNotFoundError: {}", path.display()))
}

/// Largest coordinate difference of two flat [x, y, z, ...] lists; infinite when their lengths differ.
fn max_error(a: &Value, b: &Value) -> f64 {
    let (a, b) = (list(a), list(b));
    if a.len() != b.len() {
        return f64::INFINITY;
    }
    a.iter().zip(&b).map(|(x, y)| (x.as_f64().unwrap_or(f64::NAN) - y.as_f64().unwrap_or(f64::NAN)).abs())
        .fold(0.0, f64::max)
}

/// The object record `oid` of a package, or null.
fn package_record(folder: &Path, oid: &Value) -> Value {
    let manifest = load_json(&folder.join("manifest.json"));
    list(&get(&manifest, "objects")).iter().find(|e| py_eq(&get(e, "id"), oid))
        .map_or(Value::Null, |e| load_json(&folder.join(py_str(at(e, "file")))))
}

/// The vertex cache of object `oid` as the package holds it: its record and the file's size against PC2's.
fn package_cache(folder: &Path, oid: &Value) -> Value {
    let cache = get(&package_record(folder, oid), "cache");
    if !truthy(&cache) {
        return json!({"cache": null});
    }
    let bytes = fs::metadata(folder.join(py_str(at(&cache, "file")))).ok().filter(|m| m.is_file()).map(|m| m.len());
    let count = |k: &str| at(&cache, k).as_u64().unwrap_or(0);
    let expected = 32 + 12 * count("vertex_count") * count("frame_count");
    json!({"cache": cache, "bytes": bytes, "expected_bytes": expected})
}

/// Python's str(o.get("label", "")).lower().
fn label_lower(o: &Value) -> String {
    o.get("label").map_or_else(String::new, |v| py_str(v).to_lowercase())
}

/// Python's `x or {}`.
fn or_empty(v: Value) -> Value {
    if truthy(&v) { v } else { json!({}) }
}

/// The armatures of a Blender state, by name.
fn armatures(state: &Value) -> Vec<String> {
    let mut names: Vec<String> = get(state, "objects").as_object().map_or_else(Vec::new, |m| {
        m.iter().filter(|(_, o)| get(o, "type") == "ARMATURE").map(|(n, _)| n.clone()).collect()
    });
    names.sort();
    names
}

/// The MESH rows of an import whose package_id is `id`.
fn meshes_of(rows: &[Value], id: &Value) -> Vec<Value> {
    rows.iter().filter(|r| get(r, "type") == "MESH" && py_eq(&get(r, "package_id"), id)).cloned().collect()
}

// ---------------------------------------------------------------- the check's state

/// One Blender of this check: its instance, its own Blender server (use_instance), and what its first send brought.
struct Side {
    inst: Instance,
    client: Option<Client>,
    label: String,
    /// The scene before the two imports undone in attach.
    s_empty: Value,
    g9_mesh: Value,
    g9_arm: Value,
}

impl Side {
    fn client(&self) -> &Client {
        self.client.as_ref().expect("this Blender's client")
    }
}

struct S19 {
    run: Run,
    sides: Vec<Side>,
    /// Every Blender this check started, for the watchdog and the end.
    procs: Arc<Mutex<Vec<Arc<Proc>>>>,
    done: Arc<AtomicBool>,
    timed_out: Arc<AtomicBool>,
    versions: Vec<String>,
    bridge_repo: String,
    /// The version DazBlenderBridge's repository names (null when it names none).
    expected: Value,
    shirt: Value,
    shirt_pid: Value,
    g9: Value,
    profile: BTreeMap<String, (u64, i128)>,
    quit: Option<(u64, i128)>,
    blenders: BTreeSet<u32>,
    dazes: BTreeSet<u32>,
}

impl S19 {
    fn new(c: &mut DazCheck) -> S19 {
        c.notes = Some(Vec::new());
        let versions: Vec<String> = get(&c.job, "versions").as_array().filter(|v| !v.is_empty())
            .map_or_else(|| vec!["5.2".into(), "5.3".into()], |v| v.iter().map(py_str).collect());
        let pid = c.pid;
        let s = S19 { run: Run::at(&c.run.join("blender"), &blender5::scene()), sides: Vec::new(),
            procs: Arc::default(), done: Arc::default(), timed_out: Arc::default(), versions,
            bridge_repo: py_str(&get(&c.job, "bridgeRepo")), expected: Value::Null, shirt: Value::Null,
            shirt_pid: Value::Null, g9: Value::Null, profile: profile_snapshot(), quit: stat_or_none(&system_quit()),
            blenders: blender_pids(), dazes: daz_pids().into_iter().filter(|p| i64::from(*p) != pid).collect() };
        s.watchdog(get(&c.job, "checkSeconds").as_u64().unwrap_or(3300));
        s
    }

    /// Before daz-run kills this check (--then-timeout), stop the Blenders it started, so none is left running; the
    /// call waiting on one then fails and the check writes its record.
    fn watchdog(&self, seconds: u64) {
        let (procs, done, fired) = (Arc::clone(&self.procs), Arc::clone(&self.done), Arc::clone(&self.timed_out));
        std::thread::spawn(move || {
            let end = Instant::now() + Duration::from_secs(seconds);
            while Instant::now() < end {
                if done.load(Ordering::Relaxed) {
                    return;
                }
                std::thread::sleep(Duration::from_millis(250));
            }
            if done.load(Ordering::Relaxed) {
                return;
            }
            fired.store(true, Ordering::Relaxed);
            println!("FAIL the check ran past {seconds} s: stopping the Blenders it started");
            for p in procs.lock().unwrap().iter() {
                p.kill(); // only the Blenders this check started
            }
        });
    }

    fn ours(&self) -> Vec<u32> {
        let mut pids: Vec<u32> = self.procs.lock().unwrap().iter().map(|p| p.pid()).collect();
        pids.sort();
        pids
    }

    /// The shirt's package id in an export's objects (the id the shirt-alone export gave it, else by label).
    fn shirt_id_in(&self, export: &Value) -> Value {
        let objects = list(&get(export, "objects"));
        if objects.iter().any(|o| py_eq(at(o, "id"), &self.shirt_pid)) {
            return self.shirt_pid.clone();
        }
        let found: Vec<&Value> =
            objects.iter().filter(|o| label_lower(o).contains("shirt")).map(|o| at(o, "id")).collect();
        if found.len() == 1 { found[0].clone() } else { Value::Null }
    }
}

/// A scene-script op answered within 120 s.
fn op(c: &mut DazCheck, name: &str, fields: Value) -> Result<Value, Stop> {
    c.daz_within(name, fields, 120.0)
}

/// What a step or one Blender's part of it ended with: None when it went through, else what stopped it.
fn outcome(run: impl FnOnce() -> Step) -> Option<String> {
    match catch_unwind(AssertUnwindSafe(run)) {
        Ok(Ok(())) => None,
        Ok(Err(Stop(what))) => Some(what),
        Err(payload) => Some(panic_text(&*payload)),
    }
}

/// `part` for every Blender in turn; a failure in one is recorded and the next Blender still runs.
fn each(c: &mut DazCheck, s: &mut S19, step: &str, part: impl Fn(&mut DazCheck, &mut S19, usize) -> Step) {
    for k in 0..s.sides.len() {
        if let Some(what) = outcome(|| part(c, s, k)) {
            let label = s.sides[k].label.clone();
            c.check(&format!("{label}: {step}: the rest of it skipped"), false, json!(what));
        }
    }
}

/// send_to_blender to that Blender, kept in the record's sends under `tag`.
fn send(c: &mut DazCheck, side: &Side, export: Value, tag: &str) -> Called {
    let call = long_on(c, None, "daz", "send_to_blender", json!({"export": export, "blender_pid": side.inst.pid()}));
    let result = if call.ok() { call.d() } else { json!(clip(&call.text, 1500)) };
    let sends = c.data.entry("sends").or_insert_with(|| json!({}));
    sends[format!("{tag}, {}", side.label)] = json!({"seconds": round(call.seconds, 1), "result": result});
    call
}

/// The checks every send of this run has: one call, both steps' results, the Blender asked for; the same
/// DazBlenderBridge version on both sides and so no note. (export, import).
fn sent(c: &mut DazCheck, side: &Side, call: &Called, what: &str, expected: &Value) -> Result<(Value, Value), Stop> {
    let d = call.data.clone().unwrap_or(Value::Null);
    let label = &side.label;
    let ok = d.is_object() && get(&d, "export").is_object() && get(&d, "import").is_object()
        && py_eq(&get(&d, "blender_pid"), &json!(side.inst.pid()));
    c.must(&format!("{label}: send_to_blender sends {what} in one call to the Blender blender_pid names (rules S18, \
        S11)"), ok, if call.ok() { d.clone() } else { json!(clip(&call.text, 800)) })?;
    let (e, i) = (get(&d, "export"), get(&d, "import"));
    let names = keys(&d);
    c.check(&format!("{label}: {what}: both sides report the repository's DazBlenderBridge {}, and the send gives no \
        note (rule S18)", py_str(expected)),
        py_eq(&get(&e, "bridge_version"), expected) && py_eq(&get(&i, "bridge_version"), expected) && !has(&d, "note")
            && names == ["blender_pid", "export", "import"],
        json!({"export": get(&e, "bridge_version"), "import": get(&i, "bridge_version"), "note": get(&d, "note"),
            "keys": names}));
    Ok((e, i))
}

// ---------------------------------------------------------------- the check

type StepFn = fn(&mut DazCheck, &mut S19) -> Step;

pub fn check_main(args: Vec<String>) -> u8 {
    let steps: [(&str, StepFn); 11] = [("start", start), ("load_figure", load_figure), ("send_figure", send_figure),
        ("load_shirt", load_shirt), ("export_shirt_alone", export_shirt_alone), ("attach", attach),
        ("not_attachable", not_attachable), ("simulate", simulate), ("refuse_simulation_alone", refuse_simulation_alone),
        ("send_simulation", send_simulation), ("quit_blenders", quit_blenders)];
    run_steps_with(&args, "19", S19::new, |c, s| {
        for (name, step) in steps {
            if let Some(what) = outcome(|| step(c, s)) {
                if ESSENTIAL.contains(&name) {
                    return Err(Stop(format!("{name}: {what}")));
                }
                c.check(&format!("{name}: the rest of this step skipped"), false, json!(what));
            }
        }
        Ok(())
    }, finish)
}

fn start(c: &mut DazCheck, s: &mut S19) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| get(p, "tools"));
    c.must("Daz Studio listens; its presence lists the app tools (rule D1)", tools == Value::Array(app_tools()), tools)?;
    c.start_client();
    let names = tool_names(c.client());
    c.check("the daz server offers export_to_blender and send_to_blender (rule S9)",
        names.contains(&json!("export_to_blender")) && names.contains(&json!("send_to_blender")), json!(names));
    let call = c.called("get_app_info", Value::Null, 90.0);
    c.data.insert("app_info".into(), if call.ok() { call.d() } else { json!(clip(&call.text, 500)) });
    let dirs = get(&call.d(), "content_directories");
    let dirs = if truthy(&dirs) { dirs } else { json!([]) };
    c.data.insert("content_dirs".into(), dirs.clone());
    c.must("get_app_info lists the content directories (rule S15; the driver checks nothing was written there)",
        truthy(&dirs), json!(clip(&call.text, 300)))?;
    let repo = bridge_versions(&s.bridge_repo);
    c.data.insert("bridge_repo_versions".into(), repo.clone());
    s.expected = get(&repo, "daz/Scripts/DazBlenderBridge/dbb_export.js");
    let named: BTreeSet<String> = repo.as_object().unwrap().values().map(Value::to_string).collect();
    c.must("DazBlenderBridge's repository names one version on both sides, 0.2.0 or later (plan item 18)",
        named.len() == 1 && version_numbers(&s.expected).is_some_and(|v| v >= BRIDGE_LEAST), repo)?;

    let root = c.root.clone();
    let mut insts = Vec::new();
    for (k, version) in s.versions.clone().iter().enumerate() {
        let tag = format!("window-{version}");
        s.run.env = vec![("DBB_MAILBOX".into(), s.run.dir.join(&tag).join("dbb-mailbox").into()),
            ("DBMCP_BRIDGE_REPO".into(), OsString::from(&s.bridge_repo))];
        let inst = s.run.launch(version, &tag, &root, false, &[], k as u32);
        s.procs.lock().unwrap().push(Arc::clone(&inst.proc));
        insts.push(inst);
    }
    let ready: Vec<bool> = insts.iter().map(|inst| s.run.ready(inst, 120.0)).collect();
    c.record.results.append(&mut s.run.record.results);
    if !ready.iter().all(|r| *r) {
        return Err(Stop("a Blender did not start".into()));
    }
    for inst in insts {
        let truth = inst.truth();
        let label = format!("Blender {}", py_str(&get(&truth, "version")));
        let log = c.run.join(format!("server-blender-{}-stderr.txt", inst.version));
        let client = Client::new(&root, &log, "blender", &format!("live-check-{}", inst.version));
        s.sides.push(Side { inst, client: Some(client), label: label.clone(), s_empty: Value::Null,
            g9_mesh: Value::Null, g9_arm: Value::Null });
        let side = s.sides.last().unwrap();
        let r = side.client().tool("use_instance", json!({"pid": side.inst.pid()})).0;
        c.must(&format!("{label}: its own blender server picks it with use_instance (rule S11)"), !is_error(&r),
            json!(clip(&text_of(&r), 300)))?;
        c.check(&format!("{label}: DazBlenderBridge's extension in its throwaway profile is the repository's version"),
            py_eq(&get(&truth, "bridge_version"), &s.expected), truth);
        side.inst.trigger("allow-python");
        let on = wait_until(|| side.inst.file("allow-python.done").exists().then_some(()), 10.0, 0.1).is_some();
        c.must(&format!("{label}: the sidebar switch turns Python on in Blender for the checks"), on, json!(""))?;
    }
    let blenders: Map<String, Value> = s.sides.iter()
        .map(|b| (b.label.clone(), json!({"pid": b.inst.pid(), "folder": b.inst.folder.display().to_string()})))
        .collect();
    c.data.insert("blenders".into(), Value::Object(blenders));
    Ok(())
}

fn load_figure(c: &mut DazCheck, s: &mut S19) -> Step {
    let call = c.called("load_content", json!({"path": FIGURE}), 180.0);
    let added = list(&get(&call.d(), "added"));
    let paths: Vec<Value> = added.iter().map(|a| at(a, "path").clone()).collect();
    c.must("load_content: Genesis 9 alone", paths == [json!(FIGURE_NODE)], call.shown())?;
    s.g9 = at(&added[0], "id").clone();
    Ok(())
}

/// a: Genesis 9 alone to each Blender.
fn send_figure(c: &mut DazCheck, s: &mut S19) -> Step {
    each(c, s, "sending Genesis 9", |c, s, k| {
        // the last run_blender_python step before the two imports undone in attach
        s.sides[k].s_empty = state_on(s.sides[k].client());
        let side = &s.sides[k];
        let export = json!({"nodes": [FIGURE_NODE], "folder": folder(c, &format!("pkg-g9-{}", side.inst.version))});
        let call = send(c, side, export, "Genesis 9");
        let (e, i) = sent(c, side, &call, "Genesis 9 alone", &s.expected)?;
        let label = side.label.clone();
        let rows = list(&get(&i, "objects"));
        let ids: Vec<Value> = list(&get(&e, "objects")).iter().map(|o| at(o, "id").clone()).collect();
        let g9_pid = ids.iter().find(|id| **id == FIGURE_NODE).cloned().unwrap_or(Value::Null);
        let arms: Vec<Value> =
            rows.iter().filter(|r| get(r, "type") == "ARMATURE").map(|r| at(r, "name").clone()).collect();
        let meshes: Vec<Value> = meshes_of(&rows, &g9_pid).iter().map(|r| at(r, "name").clone()).collect();
        c.must(&format!("{label}: Genesis 9 came in with one armature and its mesh (rule B13)"),
            truthy(&g9_pid) && arms.len() == 1 && meshes.len() == 1,
            json!({"package_ids": ids, "armatures": arms, "meshes": meshes}))?;
        (s.sides[k].g9_arm, s.sides[k].g9_mesh) = (arms[0].clone(), meshes[0].clone());
        let attached: Vec<Value> =
            rows.iter().filter(|r| has(r, "attached_to")).map(|r| at(r, "name").clone()).collect();
        c.check(&format!("{label}: a figure sent with what is fitted to it lists nothing in without_figure and nothing \
            in its import is attached (rules D11, B13; the control for the shirt's send)"),
            get(&e, "without_figure") == json!([]) && attached.is_empty(),
            json!({"without_figure": get(&e, "without_figure"), "attached": attached}));
        Ok(())
    });
    Ok(())
}

fn load_shirt(c: &mut DazCheck, s: &mut S19) -> Step {
    let call = c.called("load_content", json!({"path": SHIRT, "target": FIGURE_NODE}), 180.0);
    let shirts: Vec<Value> =
        list(&get(&call.d(), "added")).into_iter().filter(|a| label_lower(a).contains("shirt")).collect();
    c.must("load_content: the dForce LVA Shirt (sim_g9.dsa's), fitted to Genesis 9",
        shirts.len() == 1 && get(&shirts[0], "fitted_to") == FIGURE_NODE, call.shown())?;
    s.shirt = shirts[0].clone();
    c.data.insert("shirt".into(), s.shirt.clone());
    Ok(())
}

/// a: export_to_blender itself, for its next (a send leaves it out).
fn export_shirt_alone(c: &mut DazCheck, s: &mut S19) -> Step {
    let folder = folder(c, "pkg-shirt-direct");
    let call = c.called("export_to_blender", json!({"nodes": [at(&s.shirt, "path")], "folder": folder}), 120.0);
    let shown = if call.ok() { call.d() } else { json!(clip(&call.text, 800)) };
    c.data.insert("shirt_direct".into(), shown.clone());
    let d = call.d();
    let manifest = get(&d, "manifest").as_str().unwrap_or("").to_string();
    c.must("export_to_blender writes the shirt given alone (rule D11)",
        call.ok() && Path::new(&manifest).is_file() && py_eq(&get(&d, "objects_total"), &json!(1)), shown)?;
    s.shirt_pid = at(&list(&get(&d, "objects"))[0], "id").clone();
    let want = json!([{"node": at(&s.shirt, "path"), "figure": FIGURE_NODE}]);
    let next = get(&d, "next");
    c.check("export_to_blender: the shirt given without its figure goes alone, listed in without_figure with Genesis 9; \
        next says it attaches only to a Genesis 9 already imported in Blender (rule D11)",
        py_eq(&get(&d, "without_figure"), &want) && next.as_str().unwrap_or("").contains("already imported"),
        json!({"without_figure": get(&d, "without_figure"), "next": next}));
    let fitted = or_empty(get(&package_record(Path::new(&folder), &s.shirt_pid), "fitted_to"));
    let names: Vec<String> = keys(&fitted).into_iter().take(12).collect();
    c.check("DazBlenderBridge wrote fitted_to naming Genesis 9 into the shirt's record (its plan item 12.4)",
        get(&fitted, "name") == FIGURE_NODE,
        json!({"name": get(&fitted, "name"), "label": get(&fitted, "label"), "keys": names}));
    Ok(())
}

/// a: the shirt alone to each Blender, which has the Genesis 9 send_figure sent; the last Blender gets it as Daz
/// Studio's selection (no nodes), as a user would send it.
fn attach(c: &mut DazCheck, s: &mut S19) -> Step {
    let want = json!([{"node": at(&s.shirt, "path"), "figure": FIGURE_NODE}]);
    let n = s.sides.len();
    each(c, s, "attaching the shirt", |c, s, k| {
        let side = &s.sides[k];
        let label = side.label.clone();
        c.must(&format!("{label}: Genesis 9 is there from its own send"),
            truthy(&side.g9_arm) && truthy(&side.g9_mesh), json!([side.g9_mesh, side.g9_arm]))?;
        let selected = n > 1 && k == n - 1;
        let mut export = Map::new();
        export.insert("folder".into(), json!(folder(c, &format!("pkg-shirt-{}", side.inst.version))));
        if selected {
            let picked = op(c, "select", json!({"ids": [at(&s.shirt, "id")]}))?;
            c.must("Daz Studio: only the shirt selected", py_eq(&picked, &json!([at(&s.shirt, "path")])), picked)?;
        } else {
            export.insert("nodes".into(), json!([at(&s.shirt, "path")]));
        }
        let how = format!("the shirt alone{}",
            if selected { " (selected in Daz Studio, no nodes)" } else { " (export.nodes)" });
        let call = send(c, side, Value::Object(export), "shirt to attach");
        let (e, i) = sent(c, side, &call, &how, &s.expected)?;
        let rows = list(&get(&i, "objects"));
        let shirts = meshes_of(&rows, &s.shirt_pid);
        c.check(&format!("{label}: {how}: without_figure names the shirt and Genesis 9 (rule D11)"),
            py_eq(&get(&e, "without_figure"), &want) && py_eq(&get(&e, "objects_total"), &json!(1)),
            json!({"without_figure": get(&e, "without_figure"), "objects_total": get(&e, "objects_total")}));
        let attached = json!({"figure": side.g9_mesh, "armature": side.g9_arm});
        let shown: Vec<Value> =
            rows.iter().take(8).map(|r| pick(r, &["name", "type", "package_id", "parent", "attached_to"])).collect();
        c.check(&format!("{label}: the shirt is attached to the Genesis 9 the first send made: its row's attached_to \
            names that mesh and armature (rule B13)"),
            shirts.len() == 1 && py_eq(&get(&shirts[0], "attached_to"), &attached),
            json!({"rows": shown, "want": attached, "warnings": get(&i, "warnings")}));
        let (after, back) = after_undo_on(side.client(), 2);
        let arms = armatures(&after);
        let parent = shirts.first()
            .map_or(Value::Null, |r| get(&get(&get(&after, "objects"), &py_str(at(r, "name"))), "parent"));
        c.check(&format!("{label}: no second armature: Genesis 9's is the only one in Blender, the shirt is parented to \
            it and the import made none (rule B13)"),
            json!(arms) == json!([side.g9_arm]) && py_eq(&parent, &side.g9_arm)
                && !rows.iter().any(|r| get(r, "type") == "ARMATURE"),
            json!({"armatures": arms, "shirt_parent": parent}));
        c.check(&format!("{label}: two undos in Blender take the shirt and Genesis 9 back (rule B13)"),
            py_eq(&back, &side.s_empty), first(diff(&side.s_empty, &back, ""), 10));
        Ok(())
    });
    Ok(())
}

/// b: the shirt alone into each Blender, which no longer has Genesis 9 (attach undid it).
fn not_attachable(c: &mut DazCheck, s: &mut S19) -> Step {
    c.data.insert("not_attachable".into(), json!({}));
    each(c, s, "the shirt where it cannot attach", |c, s, k| {
        let side = &s.sides[k];
        let label = side.label.clone();
        let b0 = state_on(side.client());
        let arms = armatures(&b0);
        c.must(&format!("{label}: the scene has no armature left from attaching (two undos)"), arms.is_empty(),
            json!(arms))?;
        let export = json!({"nodes": [at(&s.shirt, "path")],
            "folder": folder(c, &format!("pkg-shirt-alone-{}", side.inst.version))});
        let call = send(c, side, export, "shirt, no figure");
        let (e, i) = sent(c, side, &call, "the shirt alone into a scene without Genesis 9", &s.expected)?;
        let rows = list(&get(&i, "objects"));
        let shirts = meshes_of(&rows, &s.shirt_pid);
        let warned: Vec<Value> = list(&get(&i, "warnings")).into_iter()
            .filter(|w| py_str(w).contains("imported on its own, not attached")).collect();
        let (after, back) = after_undo_on(side.client(), 1);
        let shown: Vec<Value> = rows.iter().take(10)
            .map(|r| pick(r, &["name", "type", "package_id", "parent", "attached_to", "modifiers"])).collect();
        c.data["not_attachable"][&label] = json!({"rows": shown, "warnings": get(&i, "warnings"),
            "armatures": armatures(&after), "without_figure": get(&e, "without_figure")});
        c.check(&format!("{label}: without Genesis 9 in Blender the shirt comes in on its own: no attached_to, \
            DazBlenderBridge's warning (rule B13)"),
            shirts.len() == 1 && !has(&shirts[0], "attached_to") && !warned.is_empty(),
            json!({"shirt_rows": shirts.len(), "warned": warned.iter().take(2).collect::<Vec<_>>(),
                "attached_to": shirts.first().map_or(Value::Null, |r| get(r, "attached_to"))}));
        c.check(&format!("{label}: one undo takes that import back (rule B13)"), py_eq(&back, &b0),
            first(diff(&b0, &back, ""), 10));
        Ok(())
    });
    Ok(())
}

/// c: sim_g9.dsa's motion and dForce over the play range.
fn simulate(c: &mut DazCheck, s: &mut S19) -> Step {
    let m = op(c, "motion", json!({"id": s.g9, "play_last": PLAY_LAST, "current": CURRENT}))?;
    let seconds = get(&c.job, "simulateSeconds").as_u64().unwrap_or(900);
    let t = Instant::now();
    let sim = c.daz_within("simulate", json!({"seconds": seconds}), (seconds + 120) as f64)?;
    c.data.insert("motion".into(), m);
    let mut kept = sim.as_object().cloned().unwrap_or_default();
    kept.insert("wall_seconds".into(), json!(round(t.elapsed().as_secs_f64(), 1)));
    c.data.insert("simulate".into(), Value::Object(kept));
    c.must(&format!("Daz Studio: dForce simulated the play range (frames 0-{PLAY_LAST} of sim_g9.dsa's gentle motion) \
        and finished"), truthy(&get(&sim, "finished"))
        && (truthy(&get(&sim, "by_text")) || list(&get(&sim, "items")).len() == 3), sim)
}

/// c: simulation without animation is refused before anything is written.
fn refuse_simulation_alone(c: &mut DazCheck, s: &mut S19) -> Step {
    let before = op(c, "state", json!({}))?;
    let mut wrong = Vec::new();
    for (k, extra) in [json!({}), json!({"animation": false})].into_iter().enumerate() {
        let folder = folder(c, &format!("pkg-refused-{}", k + 1));
        let mut args = extra.as_object().cloned().unwrap_or_default();
        args.insert("nodes".into(), json!([FIGURE_NODE]));
        args.insert("simulation".into(), json!(true));
        args.insert("folder".into(), json!(folder));
        let call = c.called("export_to_blender", Value::Object(args), 90.0);
        let written = Path::new(&folder).exists();
        if !(is_error(&call.r) && call.text.contains("invalid_arguments")
            && call.text.contains("simulation needs animation") && !written)
        {
            wrong.push(json!({"args": extra, "got": clip(&call.text, 300), "written": written}));
        }
    }
    let side = &s.sides[0];
    let b0 = state_on(side.client());
    let folder = folder(c, "pkg-refused-send");
    let call = long_on(c, None, "daz", "send_to_blender",
        json!({"export": {"nodes": [FIGURE_NODE], "simulation": true, "folder": folder}, "blender_pid": side.inst.pid()}));
    let b1 = state_on(side.client());
    let after = op(c, "state", json!({}))?;
    let (u0, u1) = (get(&before, "undo_caption"), get(&after, "undo_caption"));
    c.check(&format!("export_to_blender with simulation but without animation is invalid_arguments and writes nothing; \
        send_to_blender with it sends nothing to {} (rule D11; the sends below are the negative control)", side.label),
        wrong.is_empty() && is_error(&call.r) && call.text.contains("simulation needs animation")
            && !Path::new(&folder).exists() && py_eq(&b1, &b0) && py_eq(&u1, &u0),
        json!({"wrong": wrong, "send": clip(&call.text, 300), "blender": first(diff(&b0, &b1, ""), 5), "undo": [u0, u1]}));
    Ok(())
}

/// c: Genesis 9 with the simulated shirt, animation and simulation, to each Blender.
fn send_simulation(c: &mut DazCheck, s: &mut S19) -> Step {
    let (s0, keys0) = (op(c, "state", json!({}))?, op(c, "keys", json!({"id": s.g9}))?);
    let shirt_id = at(&s.shirt, "id").clone();
    let probe0 = op(c, "cached", json!({"id": shirt_id, "frames": [PROBE], "tag": "probe-before"}))?;
    let truth = op(c, "cached", json!({"id": shirt_id, "frames": TRUTH_FRAMES, "tag": "truth"}))?;
    c.data.insert("daz_before_sends".into(), json!({"keyed": get(&keys0, "count"), "time": get(&keys0, "time"),
        "play": get(&keys0, "play"), "anim": get(&keys0, "anim"), "truth": get(&truth, "rows"),
        "probe": get(&probe0, "rows")}));
    let truth_rows = list(&get(&truth, "rows"));
    let rows: Vec<Value> = truth_rows.iter().cloned().chain(list(&get(&probe0, "rows"))).collect();
    c.must("Daz Studio's cached geometry of the shirt has its base vertex count at the frames compared",
        rows.iter().all(|r| truthy(&get(r, "file"))), json!(rows))?;
    c.data.insert("simulation".into(), json!({}));
    each(c, s, "sending the simulation", |c, s, k| {
        let side = &s.sides[k];
        let label = side.label.clone();
        let folder = folder(c, &format!("pkg-sim-{}", side.inst.version));
        let export = json!({"nodes": [FIGURE_NODE], "animation": true, "simulation": true, "folder": folder});
        let call = send(c, side, export, "simulation");
        let (e, i) = sent(c, side, &call, "Genesis 9 with the simulated shirt, animation and simulation", &s.expected)?;
        let anim = or_empty(get(&e, "animation"));
        let sid = s.shirt_id_in(&e);
        let cache = if truthy(&sid) { package_cache(Path::new(&folder), &sid) } else { json!({"cache": null}) };
        let lost: Vec<Value> = list(&get(&e, "warnings")).into_iter()
            .filter(|w| py_str(w).contains("simulation results not exported")).collect();
        c.data["simulation"][&label] = json!({"export_animation": anim, "shirt_id": sid, "package_cache": cache,
            "export_warnings": get(&e, "warnings")});
        let held = get(&cache, "cache");
        c.check(&format!("{label}: the export carries the simulation: animation.caches >= 1 over the {SIM_FRAMES} \
            frames of the play range, the shirt's vertex cache in the package, no 'simulation results not exported' \
            warning (rule D11)"),
            get(&anim, "caches").as_f64().unwrap_or(0.0) >= 1.0 && py_eq(&get(&anim, "frames"), &json!(SIM_FRAMES))
                && truthy(&held) && py_eq(&get(&held, "frame_count"), &json!(SIM_FRAMES))
                && py_eq(&get(&cache, "bytes"), &get(&cache, "expected_bytes")) && lost.is_empty(),
            json!({"animation": anim, "cache": cache, "lost": lost}));
        let ia = or_empty(get(&i, "animation"));
        let shirts = meshes_of(&list(&get(&i, "objects")), &sid);
        let name = if shirts.len() == 1 { get(&shirts[0], "name") } else { Value::Null };
        let played: Vec<Value> = list(&get(&ia, "caches")).iter().map(|x| get(x, "object")).collect();
        let modifiers = shirts.first().map_or(Value::Null, |r| get(r, "modifiers"));
        c.check(&format!("{label}: the import plays the shirt's vertex cache: listed in its animation.caches, a Mesh \
            Cache modifier first on the shirt (rule B13)"),
            truthy(&name) && played.iter().any(|p| py_eq(p, &name))
                && list(&modifiers).first().is_some_and(|m| *m == "MESH_CACHE"),
            json!({"shirt": name, "played": played, "modifiers": modifiers,
                "animation": pick(&ia, &["fps", "frames", "first", "last"])}));
        if truthy(&name) {
            compare_cache(c, &s.sides[k], &name, &truth_rows, &ia);
        }
        Ok(())
    });
    let (s1, keys1) = (op(c, "state", json!({}))?, op(c, "keys", json!({"id": s.g9}))?);
    let probe1 = op(c, "cached", json!({"id": shirt_id, "frames": [PROBE], "tag": "probe-after"}))?;
    let file_of = |probe: &Value| get(nth(&get(probe, "rows"), 0), "file");
    let (f0, f1) = (file_of(&probe0), file_of(&probe1));
    let same = if truthy(&f0) && truthy(&f1) {
        json!(py_eq(&load_json(&c.run.join(py_str(&f0))), &load_json(&c.run.join(py_str(&f1)))))
    } else {
        Value::Null
    };
    let (k0, k1) = (get(&keys0, "keyed"), get(&keys1, "keyed"));
    let names: BTreeSet<&String> =
        k0.as_object().into_iter().chain(k1.as_object()).flat_map(|m| m.keys()).collect();
    let changed: Vec<&String> = names.into_iter().filter(|k| !py_eq(&get(&k0, k), &get(&k1, k))).collect();
    let (t0, t1) = (get(&keys0, "time"), get(&keys1, "time"));
    let (u0, u1) = (get(&s0, "undo_caption"), get(&s1, "undo_caption"));
    c.check("in Daz Studio the exports left every key, the current time, the undo history and the simulated shirt as \
        they were (rule D11)", changed.is_empty() && py_eq(&t1, &t0) && py_eq(&u1, &u0) && same == true,
        json!({"changed_keys": changed.iter().take(10).collect::<Vec<_>>(), "time": [t0, t1], "undo": [u0, u1],
            "shirt_at_probe_same": same}));
    Ok(())
}

/// c: the shirt in Blender against Daz Studio's cached geometry (DazBlenderBridge's check_sim_g9.py).
fn compare_cache(c: &mut DazCheck, side: &Side, name: &Value, truth_rows: &[Value], animation: &Value) {
    // the Blender frame of package frame 0 (set_timeline: the same)
    let start = get(animation, "first").as_f64().map_or(0, |f| f as i64);
    let pairs: Vec<Value> = truth_rows.iter().map(|r| {
        let file = side.inst.folder.join(format!("eval-{}.json", py_str(at(r, "frame"))));
        json!([start + at(r, "frame").as_i64().unwrap_or(0), file.display().to_string()])
    }).collect();
    let code = SIM_EVAL.replace("@OBJECT@", &py_repr(name)).replace("@FRAMES@", &py_repr(&json!(pairs)));
    let got = py_on(side.client(), &code);
    let mut errors = Map::new();
    let mut worst = Vec::new();
    for (row, pair) in truth_rows.iter().zip(&pairs) {
        let err = max_error(&load_json(Path::new(&py_str(nth(pair, 1)))), &load_json(&c.run.join(py_str(at(row, "file")))));
        errors.insert(py_str(at(row, "frame")), json!(err));
        worst.push(err);
    }
    let mods = list(at(&got, "modifiers"));
    let armature_off = mods.iter().filter(|m| *nth(m, 1) == "ARMATURE").all(|m| !truthy(nth(m, 2)) && !truthy(nth(m, 3)));
    let frames = get(&got, "frames");
    let moved = get(&get(&frames, &(start + PLAY_LAST).to_string()), "moved_from_rest_cm").as_f64().unwrap_or(0.0);
    let others = at(&got, "others_with_cache").clone();
    let record = &mut c.data["simulation"][&side.label];
    record["blender"] = got;
    record["errors_cm"] = Value::Object(errors.clone());
    c.check(&format!("{}: the shirt plays its cache (Mesh Cache first, its armature off, no other object with one) \
        with Daz Studio's simulated shape at frames {TRUTH_FRAMES:?} within {TOL_CM} cm (DazBlenderBridge's \
        tests/blender/check_sim_g9.py)", side.label),
        mods.first().is_some_and(|m| *nth(m, 1) == "MESH_CACHE") && armature_off && !truthy(&others)
            && worst.iter().all(|e| *e <= TOL_CM),
        json!({"errors_cm": errors, "modifiers": mods, "others_with_cache": others}));
    c.check(&format!("{}: at frame {PLAY_LAST} the cached shirt is away from its rest shape (more than {MOVED_CM} cm \
        somewhere)", side.label), moved > MOVED_CM, json!({"moved_cm": moved}));
}

fn quit_blenders(c: &mut DazCheck, s: &mut S19) -> Step {
    for side in &mut s.sides {
        if let Some(client) = side.client.take() {
            client.close();
        }
        side.inst.trigger("stop");
    }
    for side in &s.sides {
        let code = side.inst.proc.wait(60.0);
        let ok = code.is_some() && side.inst.folder.join("temp").join("quit.blend").is_file()
            && side.inst.presence().is_none();
        c.check(&format!("{} quits; its quit.blend is in the run's temp folder and its presence is gone", side.label),
            ok, json!(exit(code)));
    }
    Ok(())
}

/// Whatever the steps did: the watchdog off, the Blender clients closed, the Blenders this check started ended; then
/// d: what the user owns, and the processes other sessions own (notes).
fn finish(c: &mut DazCheck, s: &S19) {
    s.done.store(true, Ordering::Relaxed);
    for side in &s.sides {
        if let Some(client) = &side.client {
            client.close();
        }
    }
    for p in s.procs.lock().unwrap().iter() {
        p.kill(); // only the Blenders this check started
    }
    let limit = get(&c.job, "checkSeconds");
    c.check("the check finished within its time (else its watchdog stopped the Blenders it started)",
        !s.timed_out.load(Ordering::Relaxed), if limit.is_null() { json!(3300) } else { limit });

    let gone = changed(&s.profile, &profile_snapshot());
    let ours = s.ours();
    let pid = u32::try_from(c.pid).unwrap_or(0);
    let blenders = blender_pids();
    let dazes: BTreeSet<u32> = daz_pids().into_iter().filter(|p| *p != pid).collect();
    let minus = |a: &BTreeSet<u32>, b: &BTreeSet<u32>| a.difference(b).copied().collect::<BTreeSet<u32>>();
    let ours_set: BTreeSet<u32> = ours.iter().copied().collect();
    let b_after = minus(&blenders, &ours_set);
    let v = |set: &BTreeSet<u32>| set.iter().copied().collect::<Vec<u32>>();
    let (b_went, b_came) = (v(&minus(&s.blenders, &blenders)), v(&minus(&b_after, &s.blenders)));
    let (z_went, z_came) = (v(&minus(&s.dazes, &dazes)), v(&minus(&dazes, &s.dazes)));
    c.data.insert("other_processes".into(), json!({
        "blenders": {"before": v(&s.blenders), "after": v(&b_after), "went": b_went, "came": b_came},
        "dazes": {"before": v(&s.dazes), "after": v(&dazes), "went": z_went, "came": z_came},
        "ours": {"blenders": ours, "daz": pid}}));
    let meanwhile = json!({"blenders": {"went": b_went, "came": b_came}, "dazes": {"went": z_went, "came": z_came}});
    c.check("the user's Blender profile folder is unchanged", gone.is_empty(), if gone.is_empty() { json!("") } else {
        json!({"changed": gone.iter().take(10).collect::<Vec<_>>(), "other processes meanwhile": meanwhile})
    });
    let quit_same = stat_or_none(&system_quit()) == s.quit;
    c.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched", quit_same,
        if quit_same { json!("") } else {
            json!({"file": system_quit().display().to_string(), "other processes meanwhile": meanwhile})
        });
    if !b_went.is_empty() || !b_came.is_empty() {
        let still = v(&s.blenders.intersection(&b_after).copied().collect());
        c.note(&format!("Blenders this run did not start changed meanwhile (other sessions; this run stops only the \
            Blenders it started, pids {ours:?}): went {b_went:?}, came {b_came:?}; still running {still:?}"));
    } else {
        c.check("Blenders this run did not start are still running, untouched", true,
            json!(format!("pids {:?}; this run's {ours:?}", v(&s.blenders))));
    }
    if !z_went.is_empty() || !z_came.is_empty() {
        c.note(&format!("Daz Studios this run did not start changed meanwhile (other sessions; this run closes only its \
            own, pid {pid}, through the driver): went {z_went:?}, came {z_came:?}"));
    } else {
        c.check("no other Daz Studio ran or was closed meanwhile", true, json!(format!("this run's {pid}")));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_version_is_read_as_python_reads_it() {
        assert_eq!(version_numbers(&json!("0.4.0")), Some((0, 4, 0)));
        assert_eq!(version_numbers(&json!("0.2")), Some((0, 2, 0)));
        assert_eq!(version_numbers(&json!("1.12.3-beta")), Some((1, 12, 3)));
        assert_eq!(version_numbers(&json!("v0.2.0")), None);
        assert_eq!(version_numbers(&json!("0.")), None);
        assert_eq!(version_numbers(&Value::Null), None);
        assert!(version_numbers(&json!("0.10.0")).is_some_and(|v| v >= BRIDGE_LEAST));
        assert!(!version_numbers(&json!("0.1.9")).is_some_and(|v| v >= BRIDGE_LEAST));
    }

    #[test]
    fn the_bridge_versions_come_from_its_two_sources() {
        let tmp = util::TempDir::new("dbmcp-daz19-").unwrap();
        let js = tmp.path().join("daz").join("Scripts").join("DazBlenderBridge");
        let py = tmp.path().join("blender").join("dbb_bridge");
        fs::create_dir_all(&js).unwrap();
        fs::create_dir_all(&py).unwrap();
        fs::write(js.join("dbb_export.js"), "// x\nconst PLUGIN_VERSION = \"0.4.0\"\r\nconst PLUGIN_VERSION = \"0.4.1\";\n").unwrap();
        fs::write(py.join("exporter.py"), "  PLUGIN_VERSION = \"9\"\nPLUGIN_VERSION = \"0.4.1\"  # x\n").unwrap();
        let got = bridge_versions(&util::slashes(tmp.path()));
        assert_eq!(got, json!({"daz/Scripts/DazBlenderBridge/dbb_export.js": "0.4.1",
            "blender/dbb_bridge/exporter.py": "0.4.1"}));
        assert_eq!(bridge_versions("C:/no/such/repo"), json!({"daz/Scripts/DazBlenderBridge/dbb_export.js": null,
            "blender/dbb_bridge/exporter.py": null}));
    }

    #[test]
    fn a_shape_differs_by_its_largest_coordinate() {
        assert_eq!(max_error(&json!([0.0, 1.0, 2.0]), &json!([0.0, 1.5, 1.9])), 0.5);
        assert_eq!(max_error(&json!([]), &json!([])), 0.0);
        assert_eq!(max_error(&json!([1.0]), &json!([1.0, 2.0])), f64::INFINITY);
    }

    #[test]
    fn the_names_say_the_numbers_as_python_did() {
        assert_eq!(format!("{TRUTH_FRAMES:?} {TOL_CM} {MOVED_CM}"), "[15, 29] 0.001 0.5");
        assert_eq!(armatures(&json!({"objects": {"b": {"type": "ARMATURE"}, "a": {"type": "ARMATURE"},
            "m": {"type": "MESH"}}})), ["a", "b"]);
        assert_eq!(label_lower(&json!({"label": "LVA Shirt"})), "lva shirt");
        assert_eq!(label_lower(&json!({})), "");
    }
}
