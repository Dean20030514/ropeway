// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 5a [--only main,missing,cameras] [--bridge <repo>] [--repo-scripts]`: plan item 5a's
//! acceptance, Daz side, in isolated Daz Studio instances (heavy: up to three Daz runs, one with Genesis 9). Ported from
//! tests/daz/accept_item5a.py and check_item5a.py (plan item 37); what the Daz sides of items 5a to 5d share is here.
//!
//! Needs the built plugin installed: it refuses to run against another copy. Each run goes through daz-run with
//! tests/daz/item5a_scene.dsa and the check `accept daz-check 5a`:
//!   main (instance McItem5a): DBB_SCRIPTS is DazBlenderBridge's Daz scripts (--bridge, default ..\DazBlenderBridge,
//!       daz/Scripts/DazBlenderBridge); export_to_blender writes <run>/pkg-mcp, which `cargo xtask accept blender 5a`
//!       imports next. Content is read from the user's content library, never written there.
//!   missing (instance McItem5aNone): DBB_SCRIPTS is a folder without them; export_to_blender says so. Then the same
//!       scene goes through DazBlenderBridge's exportPackage directly: what that adds to the scene is what the main
//!       run's export may add.
//!   cameras (instance McItem5aCams): DBB_SCRIPTS as in main; two cameras, no content: all_cameras and cameras given
//!       as nodes (DazBlenderBridge 0.4.0, its plan item 19.1). Skipped, saying so, when --bridge's dbb_export.js has no
//!       sceneCameras (it came with allCameras). With sceneLights (its plan item 19.2) a point light and all_lights too.
//! Afterwards, with Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and
//! token file are unchanged, and the instance folder and key are gone. --repo-scripts runs the repository's tool script
//! (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
//! work/daz-runs/item5a-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
//!
//! The check, with the run's job.json:
//!   mode "main": loads Genesis 9 and a shirt (read only), exports them with export_to_blender into <run>/pkg-mcp and
//!       compares: the scene (every node's and bone's place and every numeric property, morphs included) and the undo
//!       list as they were; the package valid for DazBlenderBridge's own validator (--strict) and the same as
//!       DazBlenderBridge's exportPackage writes when called directly; refusals that write nothing; the default folder
//!       in Daz Studio's documents folder (removed afterwards); the presence busy and fresh while it exports.
//!   mode "missing": export_to_blender says DazBlenderBridge is not installed and writes nothing (the main run, where
//!       it is there, is the negative control). Then, as a control for the main run, DazBlenderBridge's exportPackage
//!       called directly on the same scene, recording what it adds to the scene.
//!   mode "cameras": two cameras made with create_node, no content; all_cameras with nothing selected exports both
//!       (result, manifest, validator; the scene and undo list as they were), a camera given as a node goes alone, the
//!       refusals (nothing selected without all_cameras, all_cameras with update) write nothing, and the default folder
//!       is named Cameras-<time> (removed afterwards). With job "lights" (DazBlenderBridge 32484a5) a point light too,
//!       which all_cameras leaves out, and the same for all_lights (its package also carries the Iray environment and
//!       tone mapping set_environment made; the default folder Lights-<time>).
//! DazBlenderBridge's validator is its `cargo xtask validate`, run in --bridge (blender5d::validate_in).
//! Rules: protocol/SPEC.md D11 (named in each check), with S9.

use super::blender5d::validate_in;
use super::daz::{
    Called, DazCheck, SetOnDrop, Step, Stop, app_tools, drive, finish_record, plugin_is_this_build, record_start,
    run_steps,
};
use super::daz4a::{FIGURE, SHIRT};
use crate::live::{at, clip, get, is_error, nth, py_eq, py_sorted, py_str, read_json, round, truthy, wait_until};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

const USAGE: &str = "usage: cargo xtask accept daz 5a [--only main,missing,cameras] [--bridge <repo>] [--repo-scripts]";
const MODES: [&str; 3] = ["main", "missing", "cameras"];

// ---------------------------------------------------------------- what the drivers of items 5a to 5d share

/// DazBlenderBridge's repository (--bridge, default ..\DazBlenderBridge) and its Daz scripts.
pub struct Bridge {
    pub repo: PathBuf,
    pub scripts: PathBuf,
}

impl Bridge {
    /// --bridge <repo>, taken from `args`; Err(2), said, when its value is missing.
    pub fn take(args: &mut Vec<String>) -> Result<Bridge, u8> {
        let repo = match util::take_value(args, "--bridge") {
            Ok(Some(r)) => std::path::absolute(&r).unwrap_or_else(|_| PathBuf::from(r)),
            Ok(None) => util::root().parent().expect("the repository's parent folder").join("DazBlenderBridge"),
            Err(e) => {
                println!("{e}");
                return Err(2);
            }
        };
        let scripts = repo.join("daz").join("Scripts").join("DazBlenderBridge");
        Ok(Bridge { repo, scripts })
    }

    /// Its `cargo xtask build-blender-ext` is there (its plan item 25.2), which tests/blender/item5a_scene.py
    /// assembles its extension with.
    pub fn builds_blender_ext(&self) -> bool {
        self.repo.join("xtask").join("src").join("blender_ext.rs").is_file()
    }

    /// Its Daz script `name` is there; else Err(2), said.
    pub fn has(&self, name: &str) -> Result<(), u8> {
        if self.scripts.join(name).is_file() {
            return Ok(());
        }
        println!("DazBlenderBridge's Daz scripts not found under {}: give --bridge <repository>", self.repo.display());
        Err(2)
    }
}

/// The record a driver of items 5a to 5d starts with: record_start's and the bridge.
pub fn record5(repo_scripts: bool, digest: &str, bridge: &Bridge) -> Map<String, Value> {
    let mut record = record_start(Some(repo_scripts), digest);
    record.insert("bridge".into(), json!(bridge.repo.display().to_string()));
    record
}

/// One Daz run of tests/daz/item5a_scene.dsa as instance Mc<instance> with the check `accept daz-check <item>`:
/// record[mode] gets the run, record["checks"] its checks as "<mode>: <check>". `with_bridge`: DBB_SCRIPTS is
/// DazBlenderBridge's Daz scripts, else a folder without them; `extra`: more for the check's job.json (the check runs
/// outside the MSIX package and does not see this process's environment). Err(3): a Daz Studio is open.
#[allow(clippy::too_many_arguments)]
pub fn drive_mode(record: &mut Map<String, Value>, item: &str, mode: &str, instance: &str, bridge: &Bridge,
    repo_scripts: bool, with_bridge: bool, extra: Map<String, Value>) -> Result<(), u8> {
    let flags: &[&str] = if repo_scripts { &["--repo-scripts"] } else { &[] };
    drive_mode_with(record, item, mode, instance, bridge, flags, with_bridge, extra)
}

/// drive_mode with `flags` for daz-run (`--repo-scripts`, `--scripts-folder <folder>`).
#[allow(clippy::too_many_arguments)]
pub fn drive_mode_with(record: &mut Map<String, Value>, item: &str, mode: &str, instance: &str, bridge: &Bridge,
    flags: &[&str], with_bridge: bool, extra: Map<String, Value>) -> Result<(), u8> {
    let mut job = Map::new();
    job.insert("serveSeconds".into(), json!(1200));
    job.insert("mode".into(), json!(mode));
    job.insert("bridgeRepo".into(), json!(util::slashes(&bridge.repo)));
    job.insert("bridgeScripts".into(), json!(util::slashes(&bridge.scripts)));
    job.extend(extra);
    let scripts = bridge.scripts.display().to_string();
    let mut all = Vec::new();
    if with_bridge {
        all.extend(["--bridge-scripts", scripts.as_str()]);
    }
    all.extend(flags);
    let mut d = match drive(Map::new(), item, "item5a_scene.dsa", instance, &Value::Object(job), 1200, &all) {
        Ok(d) => d,
        Err(3) => return Err(3),
        Err(_) => {
            record.insert(mode.into(), json!({"run": null}));
            return Ok(());
        }
    };
    let dbb = get(&d.summary, "dbbScripts");
    let wanted = if with_bridge { "DazBlenderBridge" } else { "no-dbb-scripts" };
    d.check("DBB_SCRIPTS was what this run is about", py_str(&dbb).ends_with(wanted), dbb);
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script served the check and stopped when told (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")), result.clone());
    let closed = get(&d.summary, "closed");
    d.check("nothing left to save when Daz closes (the scene script cleared the scene)",
        truthy(&result) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)),
        json!({"scene": result, "closed": closed}));
    d.cleanup_checks("real profile and DazScriptServer settings and token unchanged");
    let new_items = get(&d.summary, "newItems");
    d.record.insert("new_items".into(), new_items);
    let checks = d.record.shift_remove("checks").and_then(|c| c.as_array().cloned()).unwrap_or_default();
    if let Value::Array(all) = record.entry("checks").or_insert_with(|| json!([])) {
        for mut c in checks {
            c["check"] = json!(format!("{mode}: {}", py_str(&c["check"])));
            all.push(c);
        }
    }
    record.insert(mode.into(), Value::Object(d.record));
    Ok(())
}

/// The run folder record[mode] names, when it has one.
pub fn run_of(record: &Map<String, Value>, mode: &str) -> Option<PathBuf> {
    record.get(mode).and_then(|r| r.get("run")).and_then(Value::as_str).map(PathBuf::from)
}

// ---------------------------------------------------------------- what the checks of items 5a to 5d share

/// An object with its keys in this order (some from variables).
pub fn obj(pairs: Vec<(&str, Value)>) -> Value {
    Value::Object(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// A scene-script op without fields.
pub fn op(c: &mut DazCheck, name: &str) -> Result<Value, Stop> {
    c.daz(name, json!({}))
}

/// Python's list[:n].
pub fn first_n(items: &[Value], n: usize) -> Value {
    Value::Array(items.iter().take(n).cloned().collect())
}

/// Python's dict(list(d.items())[:n]).
pub fn first_items(m: &Map<String, Value>, n: usize) -> Value {
    Value::Object(m.iter().take(n).map(|(k, v)| (k.clone(), v.clone())).collect())
}

/// The list `v` holds (empty when it is not one).
pub fn list(v: &Value) -> Vec<Value> {
    v.as_array().cloned().unwrap_or_default()
}

/// The labels of v[key]'s items.
fn labels_of(v: &Value, key: &str) -> Vec<Value> {
    list(&get(v, key)).iter().map(|x| at(x, "label").clone()).collect()
}

/// The plugin listens with every Daz tool, `tool` among them (rule D1), checked as `name`; then the client.
pub fn start(c: &mut DazCheck, name: &str, tool: &str) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| at(p, "tools").clone());
    let ok = p.is_some() && tools == Value::Array(app_tools()) && list(&tools).contains(&json!(tool));
    c.must(name, ok, tools)?;
    c.start_client();
    Ok(())
}

/// [seconds, updated, busy] at each change of the presence's `updated`, until `stop`.
fn watch(path: &Path, stop: &AtomicBool, seen: &Mutex<Vec<Value>>) {
    let t0 = Instant::now();
    let mut last = Value::Null;
    while !stop.load(Ordering::Relaxed) {
        if let Some(p) = read_json(path).filter(truthy) {
            let updated = get(&p, "updated");
            if updated != last {
                last = updated.clone();
                seen.lock().unwrap().push(json!([round(t0.elapsed().as_secs_f64(), 2), updated, get(&p, "busy")]));
            }
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}

/// A tool call while the presence is watched: the call and what the presence showed.
pub fn watched(c: &mut DazCheck, name: &str, args: Value, timeout_s: f64) -> (Called, Vec<Value>) {
    let presence = c.presence_path();
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<Value>> = Mutex::new(Vec::new());
    let called = std::thread::scope(|s| {
        let _stop = SetOnDrop(&stop); // the watcher ends even when the call panics
        s.spawn(|| watch(&presence, &stop, &seen));
        c.called(name, args, timeout_s)
    });
    (called, seen.into_inner().unwrap_or_default())
}

/// Rule M6 with D11 or D12: the presence showed busy while the call ran (`quick`: or the call took under 5.5 s), it
/// took under 55 s and Daz Studio is not busy again within 10 s.
pub fn fresh_and_busy(c: &mut DazCheck, name: &str, seconds: f64, seen: &[Value], quick: bool) {
    let busy_seen = seen.iter().any(|r| py_eq(&r[2], &json!(true)));
    let ok = (busy_seen || (quick && seconds < 5.5)) && seconds < 55.0
        && wait_until(|| c.presence().filter(|q| get(q, "busy") == false), 10.0, 0.1).is_some();
    c.check(name, ok, json!({"seconds": seconds, "updates": seen.len(), "busy_seen": busy_seen}));
}

/// DazBlenderBridge's validator (the job's bridgeRepo) accepts the package in `folder` (--strict), checked as `name`.
pub fn validated(c: &mut DazCheck, name: &str, folder: &str) {
    let repo = PathBuf::from(py_str(&get(&c.job, "bridgeRepo")));
    let (code, out) = validate_in(&repo, &c.run, folder);
    c.check(name, code == Some(0), json!(out));
}

/// What a fingerprint op's values changed into: [key, before, after] for each key whose value changed, the keys gone
/// and the keys new (a node, bone, property or modifier that was not there), each in sorted order.
pub struct Diff {
    pub changed: Vec<Value>,
    pub removed: Vec<Value>,
    pub added: Map<String, Value>,
}

impl Diff {
    /// Nothing changed or went; new keys aside.
    pub fn kept(&self) -> bool {
        self.changed.is_empty() && self.removed.is_empty()
    }
}

pub fn fingerprint_diff(a: &Value, b: &Value) -> Diff {
    let (a, b) = (a.as_object().cloned().unwrap_or_default(), b.as_object().cloned().unwrap_or_default());
    let sorted = |m: &Map<String, Value>, other: &Map<String, Value>, both: bool| -> Vec<String> {
        let mut keys: Vec<String> = m.keys().filter(|k| other.contains_key(*k) == both).cloned().collect();
        keys.sort();
        keys
    };
    let changed = sorted(&a, &b, true).into_iter().filter(|k| !py_eq(&a[k.as_str()], &b[k.as_str()]))
        .map(|k| json!([k, a[k.as_str()], b[k.as_str()]])).collect();
    let removed = sorted(&a, &b, false).into_iter().map(Value::String).collect();
    let added = sorted(&b, &a, false).into_iter().map(|k| (k.clone(), b[k.as_str()].clone())).collect();
    Diff { changed, removed, added }
}

/// The new keys of a Diff: how many, on which nodes, which modifiers, which values.
pub fn added_summary(d: &Diff) -> Value {
    let nodes: BTreeSet<String> = d.added.keys().map(|k| k.split('~').next().unwrap_or_default().to_string()).collect();
    let values: BTreeSet<String> = d.added.values().map(Value::to_string).collect();
    json!({"count": d.added.len(), "nodes": nodes, "modifier_keys": d.added.keys().filter(|k| k.contains('~')).count(),
        "values": values.iter().take(5).collect::<Vec<_>>(), "sample": d.added.keys().take(5).collect::<Vec<_>>()})
}

/// The keys of a Diff's new keys, in their (sorted) order.
pub fn added_keys(d: &Diff) -> Value {
    Value::Array(d.added.keys().map(|k| json!(k)).collect())
}

/// Length of an object file's array field: the list itself, or since DazBlenderBridge's array files (its format 0.11,
/// 68de911) a Block {"offset", "count"} pointing into objects/<id>.bin, whose count is the number of items.
fn items(field: &Value) -> Value {
    if field.is_object() { at(field, "count").clone() } else { json!(list(field).len()) }
}

fn read(path: &Path) -> Value {
    read_json(path).unwrap_or_else(|| panic!("{}: missing or not JSON", path.display()))
}

/// What a package holds, for comparing two: its manifest, and id -> label, type, conform target, vertices, faces,
/// morph names, the names of its shape morphs (user dials) and the other morph kinds it has.
pub fn package(folder: &Path) -> (Value, Map<String, Value>) {
    let manifest = read(&folder.join("manifest.json"));
    let mut out = Map::new();
    for entry in list(at(&manifest, "objects")) {
        let rec = read(&folder.join(py_str(at(&entry, "file"))));
        let morphs = list(&get(&rec, "morphs"));
        let names = |shape: Option<bool>| {
            py_sorted(morphs.iter().filter(|m| shape.is_none_or(|s| (at(m, "kind") == "shape") == s))
                .map(|m| at(m, "name").clone()))
        };
        let kinds: BTreeSet<String> =
            morphs.iter().map(|m| py_str(at(m, "kind"))).filter(|k| k != "shape").collect();
        let mesh = at(&rec, "mesh");
        out.insert(py_str(at(&entry, "id")), json!({"label": at(&rec, "label"), "type": at(&rec, "type"),
            "conform": get(&rec, "conform_target"), "vertices": at(mesh, "vertex_count"), "faces": items(at(mesh, "faces")),
            "morphs": names(None), "shapes": names(Some(true)), "other_kinds": kinds}));
    }
    (manifest, out)
}

/// load_content of Genesis 9 (read only): its id.
pub fn load_genesis(c: &mut DazCheck) -> Result<Value, Stop> {
    let call = c.called("load_content", json!({"path": FIGURE}), 90.0);
    let added = list(&get(&call.d(), "added"));
    let paths: Vec<Value> = added.iter().map(|a| at(a, "path").clone()).collect();
    c.must("load_content: Genesis 9", paths == vec![json!("Genesis9")], call.shown())?;
    Ok(at(&added[0], "id").clone())
}

/// load_content of the shirt, fitted to Genesis 9 (read only): its path.
pub fn load_shirt(c: &mut DazCheck) -> Result<Value, Stop> {
    let call = c.called("load_content", json!({"path": SHIRT, "target": "Genesis9"}), 90.0);
    c.must("load_content: a shirt fitted to it", call.ok() && truthy(&get(&call.d(), "added")), call.shown())?;
    Ok(at(&list(&get(&call.d(), "added"))[0], "path").clone())
}

/// Genesis 9 and the shirt fitted to it: Genesis 9's id.
pub fn load(c: &mut DazCheck) -> Result<Value, Stop> {
    let g9 = load_genesis(c)?;
    load_shirt(c)?;
    Ok(g9)
}

/// The default folder of an export: DazBlenderMCP/exports/<start><time> in Daz Studio's documents folder, with a
/// manifest, checked as `name`; removed again when it is, with the exports and DazBlenderMCP folders when nothing
/// else is in them. The folder, or the call's text.
fn in_documents(c: &mut DazCheck, call: &Called, start: &str, name: &str) -> Value {
    let folder = get(&call.d(), "folder").as_str().unwrap_or_default().to_string();
    let path = Path::new(&folder);
    let parent = path.parent().map(util::slashes).unwrap_or_default();
    let ok = call.ok() && parent.ends_with("/DazBlenderMCP/exports")
        && path.file_name().is_some_and(|n| n.to_string_lossy().starts_with(start))
        && path.join("manifest.json").is_file();
    let shown = if folder.is_empty() { json!(call.text) } else { json!(folder) };
    c.check(name, ok, shown.clone());
    if ok {
        let _ = fs::remove_dir_all(path);
        for empty in [path.parent(), path.parent().and_then(Path::parent)].into_iter().flatten() {
            if fs::read_dir(empty).is_ok_and(|mut d| d.next().is_none()) {
                let _ = fs::remove_dir(empty);
            }
        }
        c.check("the package written to the documents folder is removed again", !path.exists(), json!(folder));
    }
    shown
}

// ---------------------------------------------------------------- the driver

pub fn main(mut args: Vec<String>) -> u8 {
    let mut only = match super::list(&mut args, "--only", &MODES) {
        Ok(o) => o,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let bridge = match Bridge::take(&mut args) {
        Ok(b) => b,
        Err(code) => return code,
    };
    if !args.is_empty() || only.iter().any(|m| !MODES.contains(&m.as_str())) {
        println!("{USAGE}");
        return 2;
    }
    if let Err(code) = bridge.has("dbb_export.js") {
        return code;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let mut record = record5(repo_scripts, &digest, &bridge);
    record.insert("checks".into(), json!([]));
    let exporter = fs::read_to_string(bridge.scripts.join("dbb_export.js")).unwrap_or_default();
    let (has_cameras, has_lights) = (exporter.contains("sceneCameras"), exporter.contains("sceneLights"));
    let cameras = only.iter().any(|m| m == "cameras");
    if cameras && has_cameras && !has_lights {
        let why = format!("{}'s Daz scripts have no sceneLights (before DazBlenderBridge 32484a5)", bridge.repo.display());
        println!("lights skipped: {why}");
        record.insert("lights_skipped".into(), json!(why));
    }
    if cameras && !has_cameras {
        only.retain(|m| m != "cameras");
        let why = format!("{}'s Daz scripts have no sceneCameras (before DazBlenderBridge 0.4.0)", bridge.repo.display());
        println!("cameras run skipped: {why}");
        record.insert("cameras_skipped".into(), json!(why));
    }
    for mode in &only {
        let mut extra = Map::new();
        if mode == "cameras" {
            extra.insert("lights".into(), json!(has_lights));
        }
        let instance = match mode.as_str() {
            "main" => "Item5a",
            "missing" => "Item5aNone",
            _ => "Item5aCams",
        };
        if drive_mode(&mut record, "5a", mode, instance, &bridge, repo_scripts, mode != "missing", extra) == Err(3) {
            return 3;
        }
    }
    let all = Value::Object(record.clone());
    let keys = |mode: &str, part: &str| get(&get(&get(&get(&all, mode), "record"), part), "scene_added_keys");
    let (ours, theirs) = (keys("main", "export"), keys("missing", "direct"));
    if !ours.is_null() && !theirs.is_null() {
        let (a, b) = (list(&ours), list(&theirs));
        let only_in = |x: &[Value], y: &[Value]| -> Value {
            let keys: BTreeSet<String> = x.iter().filter(|k| !y.contains(k)).map(py_str).collect();
            json!(keys.into_iter().take(10).collect::<Vec<_>>())
        };
        let check = json!({"check": "export_to_blender adds to the scene only what DazBlenderBridge's own exportPackage \
            adds to the same scene (rule D11; the missing run's control)", "ok": py_eq(&ours, &theirs),
            "detail": {"ours": a.len(), "bridge": b.len(), "only_ours": only_in(&a, &b), "only_bridge": only_in(&b, &a)}});
        if let Some(Value::Array(checks)) = record.get_mut("checks") {
            checks.push(check);
        }
    }
    let extra: Vec<String> = run_of(&record, "main")
        .map(|run| format!("package for cargo xtask accept blender 5a: {}", run.join("pkg-mcp").display()))
        .into_iter()
        .collect();
    finish_record(record, "item5a", "item 5a acceptance (Daz side)", &extra)
}

// ---------------------------------------------------------------- the check (inside daz-run)

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps(&args, "5a", |c| {
        start(c, "presence lists the tools of plan item 5a, export_to_blender among them (rule D1)", "export_to_blender")?;
        match py_str(&get(&c.job, "mode")).as_str() {
            "missing" => {
                let call = c.called("load_content", json!({"path": FIGURE}), 90.0);
                c.must("load_content: Genesis 9", call.ok() && truthy(&get(&call.d(), "added")), call.shown())?;
                let g9 = at(nth(at(&call.d(), "added"), 0), "id").clone();
                missing(c, &g9)?;
                bridge_alone(c, &g9)
            }
            "cameras" => cameras(c),
            _ => {
                let g9 = load(c)?;
                export(c, &g9)?;
                refusals(c, &g9)?;
                default_folder(c);
                Ok(())
            }
        }
    })
}

fn export(c: &mut DazCheck, g9: &Value) -> Step {
    let picked = c.daz("pick_morphs", json!({"id": g9, "count": 3}))?;
    let morphs = list(at(&picked, "names"));
    c.must("the figure has shape morphs to export as shape keys", morphs.len() == 3, picked.clone())?;
    c.daz("select", json!({"ids": [g9]}))?;
    let (s0, fp0) = (op(c, "state")?, op(c, "fingerprint")?);
    let folder = util::slashes(&c.run.join("pkg-mcp"));
    let args = json!({"nodes": ["Genesis9"], "folder": folder, "morphs": morphs});
    let (call, seen) = watched(c, "export_to_blender", args, 120.0);
    let (s1, fp1) = (op(c, "state")?, op(c, "fingerprint")?);
    c.data.insert("export".into(), json!({"result": call.shown(), "seconds": call.seconds,
        "presence": first_n(&seen, 80), "fingerprint_values": at(&fp0, "count")}));
    let d = call.d();
    let manifest_file = get(&d, "manifest");
    c.must("export_to_blender writes the package and returns its manifest (rule D11)",
        call.ok() && manifest_file == json!(format!("{folder}/manifest.json"))
            && Path::new(&py_str(&manifest_file)).is_file(),
        call.shown())?;
    let (manifest, mcp) = package(Path::new(&folder));
    let rows: Map<String, Value> = list(at(&d, "objects")).into_iter().map(|o| (py_str(at(&o, "id")), o)).collect();
    let sorted = |m: &Map<String, Value>| m.keys().cloned().collect::<BTreeSet<String>>();
    let ok = sorted(&rows) == sorted(&mcp)
        && py_eq(at(&d, "objects_total"), &json!(mcp.len()))
        && mcp.iter().all(|(i, o)| {
            py_eq(at(&rows[i.as_str()], "vertices"), at(o, "vertices"))
                && py_eq(at(&rows[i.as_str()], "shape_keys"), &json!(list(at(o, "morphs")).len()))
        })
        && py_eq(at(&d, "format_version"), at(&manifest, "format_version"))
        && at(&d, "size_mb").as_f64().unwrap_or(0.0) > 1.0;
    let result: Map<String, Value> =
        ["objects_total", "format_version", "bridge_version", "size_mb", "seconds", "warnings_total"]
            .iter()
            .map(|k| (k.to_string(), at(&d, k).clone()))
            .collect();
    c.check("its result lists what the package holds: objects, vertices, shape keys, format and size (rule D11)", ok,
        json!({"result": result, "package": mcp.keys().collect::<Vec<_>>()}));
    let figure = mcp.get("Genesis9").cloned().unwrap_or_else(|| json!({}));
    let ok = py_eq(&get(&figure, "shapes"), &py_sorted(morphs.clone()))
        && mcp.values().all(|o| {
            let k = at(o, "other_kinds");
            py_eq(k, &json!([])) || py_eq(k, &json!(["corrective"]))
        })
        && mcp.values().any(|o| at(o, "conform") == "Genesis9" && py_str(at(o, "label")).contains("Shirt"));
    let detail: Map<String, Value> = mcp.iter()
        .map(|(i, o)| (i.clone(), json!([at(o, "label"), at(o, "conform"), list(at(o, "morphs")).len(),
            at(o, "other_kinds")])))
        .collect();
    c.check("Genesis 9 with the shirt fitted to it; its shape morphs are those asked for, every other morph a \
        pose-driven corrective DazBlenderBridge adds by design (rule D11)", ok, Value::Object(detail));
    let diff = fingerprint_diff(at(&fp0, "values"), at(&fp1, "values"));
    c.data["export"]["scene_added"] = added_summary(&diff);
    c.data["export"]["scene_added_keys"] = added_keys(&diff);
    c.check("the scene is as it was: every node's and bone's place, every numeric property and morph value that was \
        there, the selection (rule D11)",
        diff.kept() && py_eq(at(&s0, "selection"), at(&s1, "selection"))
            && py_eq(at(&s0, "node_count"), at(&s1, "node_count")),
        json!({"values": at(&fp0, "count"), "changed": first_n(&diff.changed, 10),
            "removed": first_n(&diff.removed, 10)}));
    // recorded, compared by the driver with what DazBlenderBridge's own export adds (mode missing)
    c.check("what the export added to the scene, if anything, is new modifiers at value 0 (Daz Studio's auto-follow \
        morphs on fitted items; recorded)",
        diff.added.iter().all(|(k, v)| k.contains('~') && py_eq(v, &json!(0))), added_summary(&diff));
    c.check("nothing went into the undo history (rule D11)", py_eq(at(&s0, "undo_caption"), at(&s1, "undo_caption")),
        json!([at(&s0, "undo_caption"), at(&s1, "undo_caption")]));
    fresh_and_busy(c, "the presence stays fresh and shows busy while it exports, within the client's minute (rules \
        M6, D11)", call.seconds, &seen, false);
    validated(c, "DazBlenderBridge's validator accepts the package (--strict)", &folder);
    let direct = util::slashes(&c.run.join("pkg-direct"));
    let r2 = c.daz("bridge_export", json!({"folder": direct, "ids": [g9], "morphs": morphs}))?;
    let bridge = if truthy(at(&r2, "ok")) { package(Path::new(&direct)).1 } else { Map::new() };
    c.data.insert("direct".into(), json!({"seconds": at(&r2, "seconds"), "warnings": first_n(&list(at(&r2, "warnings")), 10)}));
    let ids: BTreeSet<&String> = mcp.keys().chain(bridge.keys()).collect();
    let none = Value::Null;
    let differing: Vec<Value> = ids.into_iter()
        .filter_map(|i| {
            let (a, b) = (mcp.get(i).unwrap_or(&none), bridge.get(i).unwrap_or(&none));
            (!py_eq(a, b)).then(|| json!([i, a, b]))
        })
        .collect();
    c.check("it holds what DazBlenderBridge's exportPackage writes for the same nodes and morphs: ids, labels, \
        fitting, vertices, faces, morph names (rule D11)",
        truthy(at(&r2, "ok")) && py_eq(&Value::Object(mcp.clone()), &Value::Object(bridge.clone())),
        first_n(&differing, 4));
    Ok(())
}

fn refusals(c: &mut DazCheck, g9: &Value) -> Step {
    let before = op(c, "state")?;
    fs::create_dir(c.run.join("empty")).expect("<run>/empty");
    let run = util::slashes(&c.run);
    let cases = [(json!({"folder": run}), "is not empty"),
        (json!({"folder": util::slashes(&c.run.join("job.json"))}), "is a file"),
        (json!({"folder": format!("{run}/missing/pkg")}), "does not exist"),
        (json!({"folder": "exports/pkg"}), "absolute path"), (json!({"folder": format!("{run}/../pkg")}), "'..'"),
        (json!({"nodes": ["No Such Node"]}), "no node"), (json!({"sliders": ["No Such Group"]}), "Expressions")];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, text) = c.refused("export_to_blender", args.clone(), words);
        if !ok {
            wrong.push(json!({"args": args, "got": clip(&text, 300)}));
        }
    }
    let after = op(c, "state")?;
    let written: Vec<Value> = fs::read_dir(&c.run).map(|d| {
        d.flatten().map(|e| e.file_name().to_string_lossy().to_string())
            .filter(|n| n.starts_with("pkg") && n != "pkg-mcp" && n != "pkg-direct").map(Value::String).collect()
    }).unwrap_or_default();
    c.check("refused before anything is written: a folder with files, a file, a missing parent, a relative path, \
        '..', an unknown node or slider group (rule D11)",
        wrong.is_empty() && written.is_empty() && !Path::new(&format!("{run}/missing")).exists()
            && py_eq(at(&after, "undo_caption"), at(&before, "undo_caption")),
        json!({"wrong": wrong, "written": written}));
    c.daz("select", json!({"ids": []}))?;
    let (ok, text) = c.refused("export_to_blender", json!({}), "nothing to export");
    c.check("with nothing selected and no nodes it says what to do (rule D11)", ok, json!(clip(&text, 300)));
    c.daz("select", json!({"ids": [g9]}))?;
    let call = c.called("export_to_blender", json!({"folder": util::slashes(&c.run.join("empty"))}), 120.0);
    let d = call.d();
    c.check("an empty folder is used as it is; the selected figure is the default (rule D11)",
        call.ok() && py_str(at(&d, "folder")).ends_with("/empty") && c.run.join("empty").join("manifest.json").is_file(),
        call.shown());
    Ok(())
}

fn default_folder(c: &mut DazCheck) {
    let call = c.called("export_to_blender", json!({}), 120.0);
    let shown = in_documents(c, &call, "Genesis 9-", "without folder the package goes to \
        DazBlenderMCP/exports/<label>-<time> in Daz Studio's documents folder (rule D11)");
    c.data.insert("default_folder".into(), shown);
}

fn cameras(c: &mut DazCheck) -> Step {
    let lights = truthy(&get(&c.job, "lights"));
    let mut made = vec![("camera", "Cam A", json!([0, 150, 400])), ("camera", "Cam B", json!([300, 150, 300]))];
    if lights {
        // DazBlenderBridge 32484a5 on: a light is no longer taken as a camera
        made.push(("point_light", "Lamp", json!([0, 200, 200])));
    }
    for (kind, label, position) in made {
        let call = c.called("create_node", json!({"kind": kind, "label": label, "position": position}), 90.0);
        c.must(&format!("create_node: {kind} {label}"), call.ok(), call.shown())?;
    }
    exports_all(c, "all_cameras", "cameras", &["Cam A", "Cam B"], "Cameras")?;
    if lights {
        // Iray's Environment and Tonemapper Options nodes: Daz Studio makes them at a scene's first Iray render (rule
        // D10), and without them DazBlenderBridge writes no environment and no tone mapping (measured 2026-12-09:
        // null, no warning); set_environment makes both (rule D13)
        let call = c.called("set_environment", json!({"mode": "dome_only", "intensity": 2.5, "draw_dome": false}), 90.0);
        c.must("set_environment: the Environment and Tonemapper Options nodes",
            call.ok() && get(&call.d(), "tonemapper_created") == true, call.shown())?;
        exports_all(c, "all_lights", "lights", &["Lamp"], "Lights")?;
    }
    Ok(())
}

/// export_to_blender with `option` and nothing selected: every one of `kind` in the scene (by label) and nothing else;
/// the scene and undo list as they were; the validator; one given as a node goes alone; the refusals write nothing;
/// the default folder <prefix>-<time> (removed afterwards).
fn exports_all(c: &mut DazCheck, option: &str, kind: &str, labels: &[&str], prefix: &str) -> Step {
    let other = if kind == "cameras" { "lights" } else { "cameras" };
    c.daz("select", json!({"ids": []}))?;
    let (s0, fp0) = (op(c, "state")?, op(c, "fingerprint")?);
    let folder = util::slashes(&c.run.join(format!("pkg-{kind}")));
    let call = c.called("export_to_blender", obj(vec![(option, json!(true)), ("folder", json!(folder))]), 120.0);
    let (s1, fp1) = (op(c, "state")?, op(c, "fingerprint")?);
    c.data.insert(kind.into(), json!({"result": call.shown(), "seconds": call.seconds}));
    let manifest_file = Path::new(&folder).join("manifest.json");
    let manifest = if call.ok() && manifest_file.is_file() { read(&manifest_file) } else { json!({}) };
    let d = call.d();
    let want = json!(labels);
    let ok = call.ok() && py_eq(&py_sorted(labels_of(&d, kind)), &want) && py_eq(at(&d, "objects_total"), &json!(0))
        && !truthy(&get(&d, other)) && py_eq(&py_sorted(labels_of(&manifest, kind)), &want)
        && !truthy(&get(&manifest, "objects")) && !truthy(&get(&manifest, other));
    c.check(&format!("{option} with nothing selected exports every one of the scene's {kind} and nothing else: the \
        result lists them, the manifest holds them, no object and none of the other kind (rule D11)"), ok,
        json!({"result": call.shown(), "manifest": {"cameras": get(&manifest, "cameras"), "lights": get(&manifest, "lights")}}));
    if kind == "lights" {
        let package = json!({"environment": get(&manifest, "environment"), "tone_mapping": get(&manifest, "tone_mapping")});
        c.data["lights"]["package"] = package.clone();
        let (env, tone) = (get(&manifest, "environment"), get(&manifest, "tone_mapping"));
        c.check("the package carries Iray's environment as set_environment set it, and the tone mapping of the \
            Tonemapper Options node it made (DazBlenderBridge 32484a5; rule D13)",
            get(&env, "mode") == "dome_only" && py_eq(&get(&env, "intensity"), &json!(2.5))
                && get(&env, "draw_dome") == false && get(&tone, "enabled") == true
                && get(&tone, "film_iso").as_f64().unwrap_or(0.0) > 0.0,
            package);
    }
    let diff = fingerprint_diff(at(&fp0, "values"), at(&fp1, "values"));
    c.check("the scene is as it was and nothing went into the undo history (rule D11)",
        diff.kept() && diff.added.is_empty() && py_eq(at(&s0, "selection"), at(&s1, "selection"))
            && py_eq(at(&s1, "selection"), &json!([])) && py_eq(at(&s0, "undo_caption"), at(&s1, "undo_caption")),
        json!({"changed": first_n(&diff.changed, 10), "removed": first_n(&diff.removed, 10),
            "added": added_summary(&diff)}));
    validated(c, &format!("DazBlenderBridge's validator accepts the {kind} package (--strict)"), &folder);
    let one = util::slashes(&c.run.join(format!("pkg-{kind}-one")));
    let call = c.called("export_to_blender", json!({"nodes": [labels[0]], "folder": one}), 120.0);
    let d = call.d();
    c.check(&format!("one of the {kind} given as a node goes alone (rule D11)"),
        call.ok() && labels_of(&d, kind) == vec![json!(labels[0])] && !truthy(&get(&d, other)), call.shown());
    let refused = util::slashes(&c.run.join(format!("pkg-{kind}-refused")));
    let cases = [(json!({"folder": refused}), "set all_cameras or all_lights".to_string()),
        (obj(vec![("folder", json!(refused)), (option, json!(true)), ("update", json!("pose"))]), format!("sends no {kind}"))];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, text) = c.refused("export_to_blender", args.clone(), &words);
        if !ok {
            wrong.push(json!([args, clip(&text, 300)]));
        }
    }
    c.check(&format!("refused, writing nothing: nothing selected without all_cameras or all_lights, {option} with \
        update (rule D11)"), wrong.is_empty() && !Path::new(&refused).exists(), json!(wrong));
    let call = c.called("export_to_blender", obj(vec![(option, json!(true))]), 120.0);
    in_documents(c, &call, &format!("{prefix}-"), &format!("with no node the default folder is \
        DazBlenderMCP/exports/{prefix}-<time> in Daz Studio's documents folder (rule D11)"));
    Ok(())
}

fn missing(c: &mut DazCheck, g9: &Value) -> Step {
    let before = op(c, "state")?;
    let folder = util::slashes(&c.run.join("pkg-none"));
    c.daz("select", json!({"ids": [g9]}))?;
    let call = c.called("export_to_blender", json!({"folder": folder}), 90.0);
    let ok = is_error(&call.r) && call.text.contains("failed") && call.text.contains("DazBlenderBridge is not installed")
        && !Path::new(&folder).exists() && py_eq(at(&op(c, "state")?, "undo_caption"), at(&before, "undo_caption"));
    c.check("without DazBlenderBridge's Daz scripts export_to_blender says it is not installed and writes nothing \
        (rule D11; the main run, with them, is the negative control)", ok, json!(clip(&call.text, 400)));
    Ok(())
}

/// Control for the main run: what DazBlenderBridge's own exportPackage, called directly, adds to the same scene
/// (Genesis 9 with the shirt, the same morphs). The driver compares the two.
fn bridge_alone(c: &mut DazCheck, g9: &Value) -> Step {
    load_shirt(c)?;
    let picked = c.daz("pick_morphs", json!({"id": g9, "count": 3}))?;
    c.daz("select", json!({"ids": [g9]}))?;
    let fp0 = op(c, "fingerprint")?;
    let direct = util::slashes(&c.run.join("pkg-direct"));
    let r = c.daz("bridge_export", json!({"folder": direct, "ids": [g9], "morphs": at(&picked, "names")}))?;
    let fp1 = op(c, "fingerprint")?;
    let diff = fingerprint_diff(at(&fp0, "values"), at(&fp1, "values"));
    c.data.insert("direct".into(), json!({"ok": at(&r, "ok"), "morphs": at(&picked, "names"),
        "seconds": at(&r, "seconds"), "scene_added": added_summary(&diff), "scene_added_keys": added_keys(&diff),
        "changed": first_n(&diff.changed, 20), "removed": first_n(&diff.removed, 20)}));
    c.check("DazBlenderBridge's own exportPackage, called directly, exports the same scene (control; what it adds to \
        the scene is recorded)", truthy(at(&r, "ok")),
        json!({"added": added_summary(&diff), "changed": diff.changed.len()}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_fingerprint_diff_is_python_s() {
        let a = json!({"b": 1, "a": 2.0, "gone": 3, "same": 0});
        let b = json!({"a": 2, "b": 5, "same": 0.0, "new~m/Value": 0, "c": 1});
        let d = fingerprint_diff(&a, &b);
        assert_eq!(Value::Array(d.changed.clone()), json!([["b", 1, 5]]));
        assert_eq!(Value::Array(d.removed.clone()), json!(["gone"]));
        assert_eq!(added_keys(&d), json!(["c", "new~m/Value"]));
        let s = added_summary(&d);
        assert_eq!(s["nodes"], json!(["c", "new"]));
        assert_eq!(s["modifier_keys"], json!(1));
        assert_eq!(s["values"], json!(["0", "1"]));
    }

    #[test]
    fn a_package_is_read_as_python_read_it() {
        let dir = util::TempDir::new("xtask-daz5a").unwrap();
        let p = dir.path();
        fs::write(p.join("manifest.json"), r#"{"objects": [{"id": "G", "file": "o.json"}], "format_version": "0.12"}"#)
            .unwrap();
        fs::write(p.join("o.json"), r#"{"label": "G9", "type": "figure", "mesh": {"vertex_count": 8,
            "faces": {"offset": 0, "count": 6}}, "morphs": [{"name": "b", "kind": "shape"},
            {"name": "a", "kind": "corrective"}, {"name": "c", "kind": "shape"}]}"#).unwrap();
        let (manifest, objects) = package(p);
        assert_eq!(manifest["format_version"], "0.12");
        assert_eq!(Value::Object(objects), json!({"G": {"label": "G9", "type": "figure", "conform": null,
            "vertices": 8, "faces": 6, "morphs": ["a", "b", "c"], "shapes": ["b", "c"], "other_kinds": ["corrective"]}}));
    }
}
