// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 5d acceptance, Blender side (protocol/SPEC.md rule B14, exchange format 0.10's animation), ported from
//! tests/blender/accept_item5d.py (plan item 37).
//!
//! `cargo xtask accept blender 5d [--package <pkg-anim folder>] [--versions 5.2,5.3] [--bridge <repo>]`
//!
//! Blenders as crate::accept::blender5 starts them. The package is a copy of pkg-anim of the newest Daz run of
//! `cargo xtask accept daz 5c` (or --package): Genesis 9 with the animation Daz keyed over frames 0-29, imported with
//! import_daz_package, which sets the scene to 30 fps, frames 0-29 and frame 12. Each Blender sends into its own
//! temporary Daz content directory (<blender>/content, mapped nowhere):
//!   anim: export_to_daz with pose and animation: the result's animation and the manifest's timeline (30 fps, frames
//!       0-29, frame 12), one key per frame in the pose preset with the values Daz keyed in plan item 5c, the same
//!       files as DazBlenderBridge's own plan_export, valid for its validator (--strict); the scene (frame, timeline,
//!       pose, keys, data-block counts) as it was and no undo step;
//!   range: frame_start 5 and frame_end 14: the timeline from frame 5, ten frames, the same values as anim's frames
//!       5-14;
//!   still: the pose without animation: no timeline, the values of anim's frame 12;
//!   refusals that write nothing: animation without pose, frame_start or frame_end without animation, an empty
//!       range, a negative frame, a fractional frame, animation for clothing.
//! Writes work/blender-runs/item5d-<time>/check.json, record.json and handoff.json (the packages of the last version,
//! for `cargo xtask accept daz 5d`).

use super::blender5::{
    Options, Step, T5, bridge_cargo, busy_seen, catalog_order, copy_tree, listed, newest, options, scene, window_run,
    write_record,
};
use super::blender5b::{ARMATURE, MESH, compare, export, new_paths, normpath, read_manifest, refused, state5b, tester, written};
use super::blender5c::{package_timeline, properties};
use super::scene::{Tester, allow_python, diff, first, path_text, refusals};
use crate::live::blender::Run;
use crate::live::{at, get, nth, py_eq, py_sorted, py_str, tail, truthy, write_json};
use serde_json::{Map, Value, json};
use std::fs::{self, File};
use std::path::Path;
use std::process::Stdio;
use std::time::{Duration, Instant};

const POSE_ANIM: &str = "McAnim";
const POSE_RANGE: &str = "McAnimRange";
const POSE_STILL: &str = "McStill";
const FPS: i64 = 30;
const FIRST: i64 = 0;
const COUNT: usize = 30;
const CURRENT: usize = 12;
const RANGE: (i64, i64) = (5, 14);

// Keys Daz Studio set in plan item 5c (tests/daz/item5a_scene.dsa, op "animate"; frames 0-29 at 30 fps), at frames
// where each has a key: after Daz -> Blender (5c) -> Daz (5d) the pose preset shows these values again, and so does
// Daz Studio (the Daz side's check, crate::accept::daz5d).
pub(super) const ROUND_TRIP: [(&str, &[(usize, f64)]); 4] = [
    ("name://@selection/l_upperarm:?rotation/z/value", &[(0, 0.0), (10, -40.0), (29, 10.0)]),
    ("name://@selection/r_thigh:?rotation/x/value", &[(0, 0.0), (8, -30.0), (29, 0.0)]),
    ("name://@selection/hip:?translation/y/value", &[(0, 0.0), (29, -5.0)]),
    ("name://@selection:?translation/x/value", &[(0, 0.0), (29, 40.0)]), // the figure node's own channel
];
pub(super) const ROUND_TRIP_TOLERANCE: f64 = 0.05; // degrees or cm

/// The exchange format version DazBlenderBridge's Blender side writes (its crates/dbb-format, which its dbb_format
/// module is built from: its plan item 29.2), not one pinned here.
fn bridge_format(repo: &Path) -> String {
    let path = repo.join("crates").join("dbb-format").join("src").join("schema.rs");
    let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let start = "pub const FORMAT_VERSION: &str = \"";
    text.lines()
        .find_map(|l| l.strip_prefix(start).and_then(|r| r.strip_suffix("\";")).filter(|v| !v.contains('"')))
        .unwrap_or_else(|| panic!("{}: no FORMAT_VERSION", path.display()))
        .to_string()
}

// item 5b's state with the timeline and every action's keys (a count and a digest of frame=value per curve)
pub(super) const STATE5D: &str = r#"
def _keys5d():
    out = {}
    for a in D.actions:
        vals = []
        for layer in a.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        vals += [f"{fc.data_path}[{fc.array_index}]@{k.co.x!r}={k.co.y!r}" for k in fc.keyframe_points]
        out[a.name] = [len(vals), _digest(vals)]
    return out

def _state5d():
    s = C.scene
    out = _state5b()
    out["timeline"] = [s.render.fps, round(s.render.fps_base, 6), s.frame_start, s.frame_end, s.frame_current,
                       s.frame_subframe, s.use_preview_range]
    out["keys"] = _keys5d()
    return out
"#;

pub(super) fn pose_asset(manifest: &Value) -> Value {
    get(manifest, "assets").as_array().into_iter().flatten()
        .find(|a| a.get("type") == Some(&json!("pose"))).cloned().unwrap_or_else(|| json!({}))
}

pub(super) fn read_preset(path: &Value) -> Value {
    read_manifest(&py_str(path))
}

fn animations(path: &Value) -> Vec<Value> {
    at(at(&read_preset(path), "scene"), "animations").as_array().cloned().unwrap_or_default()
}

/// URL -> its value at each frame first .. first + count - 1 (null where a key is missing): a property with one key
/// holds that value at every frame, the others one key [frame / fps, value] per frame. Since exchange format 0.12 the
/// preset holds own values; with the pose asset's `shown` (DazBlenderBridge SPEC rule 28: one value, or one per frame
/// of the timeline) a URL in it gets what Daz Studio shows instead. With `shown` null the preset's own values, as
/// this side compares two presets with each other.
pub(super) fn preset_series(path: &Value, fps: i64, first: i64, count: usize, shown: &Value) -> Map<String, Value> {
    let mut out = Map::new();
    for a in animations(path) {
        let keys = at(&a, "keys").as_array().cloned().unwrap_or_default();
        let values: Vec<Value> = if let Some(given) = shown.get(py_str(at(&a, "url"))) {
            let given = given.as_array().cloned().unwrap_or_default();
            if given.len() == 1 { vec![given[0].clone(); count] } else { given }
        } else if keys.len() == 1 {
            vec![nth(&keys[0], 1).clone(); count]
        } else {
            let mut by_frame: Vec<(i64, Value)> = Vec::new();
            for k in &keys {
                let frame = (nth(k, 0).as_f64().unwrap_or(f64::NAN) * fps as f64).round_ties_even() as i64;
                by_frame.retain(|(f, _)| *f != frame);
                by_frame.push((frame, nth(k, 1).clone()));
            }
            (0..count as i64)
                .map(|i| by_frame.iter().find(|(f, _)| *f == first + i).map_or(Value::Null, |(_, v)| v.clone()))
                .collect()
        };
        out.insert(py_str(at(&a, "url")), Value::Array(values));
    }
    out
}

pub(super) fn series_of(series: &Map<String, Value>, url: &str) -> Vec<Option<f64>> {
    series.get(url).and_then(Value::as_array).map(|v| v.iter().map(Value::as_f64).collect()).unwrap_or_default()
}

/// Python's len(set(values)) for numbers and None.
pub(super) fn distinct(values: &[Option<f64>]) -> usize {
    let mut seen: Vec<Option<f64>> = Vec::new();
    for v in values {
        if !seen.contains(v) {
            seen.push(*v);
        }
    }
    seen.len()
}

/// DazBlenderBridge's validator on a package folder, --strict: (exit code, the end of its output).
fn validate(t: &T5, folder: &str) -> (Option<i32>, String) {
    validate_in(&t.bridge, &t.t.inst.folder, folder)
}

/// DazBlenderBridge's validator (its `cargo xtask validate`, run in its repository: its plan item 29.2) on a package
/// folder, --strict, its output kept in `dir`: (exit code, the end of its output).
pub(super) fn validate_in(bridge: &Path, dir: &Path, folder: &str) -> (Option<i32>, String) {
    let (out, err) = (dir.join("validate-stdout.txt"), dir.join("validate-stderr.txt"));
    let file = |p: &Path| File::create(p).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
    let mut child = bridge_cargo(bridge)
        .args(["xtask", "validate"])
        .arg(folder)
        .arg("--strict")
        .stdin(Stdio::null())
        .stdout(file(&out))
        .stderr(file(&err))
        .spawn()
        .unwrap_or_else(|e| panic!("cargo: {e}"));
    let deadline = Instant::now() + Duration::from_secs(300);
    let status = loop {
        if let Some(status) = child.try_wait().unwrap_or_else(|e| panic!("cargo xtask validate: {e}")) {
            break status;
        }
        if Instant::now() > deadline {
            let _ = child.kill();
            let _ = child.wait();
            panic!("TimeoutExpired: cargo xtask validate {folder} --strict timed out after 300 seconds");
        }
        std::thread::sleep(Duration::from_millis(100));
    };
    let read = |p: &Path| String::from_utf8_lossy(&fs::read(p).unwrap_or_default()).replace("\r\n", "\n");
    (status.code(), tail(&format!("{}{}", read(&out), read(&err)), 800))
}

fn timeline(first: i64, count: usize) -> Value {
    json!({"fps": FPS, "start_frame": first, "frame_count": count, "current_frame": CURRENT})
}

fn with_figure(timeline: &Value) -> Value {
    let mut t = timeline.clone();
    t["figure"] = json!(true);
    t
}

fn content(t: &T5) -> String {
    path_text(&t.content)
}

// ---------------------------------------------------------------- the figure with Daz's animation

fn prepare(t: &mut T5) {
    let d = t.data("import_daz_package", json!({"manifest": path_text(&t.package)}), 240.0);
    let names: Map<String, Value> =
        at(&d, "objects").as_array().into_iter().flatten().map(|r| (py_str(at(r, "name")), at(r, "type").clone())).collect();
    let s = t.state(0, false);
    let tl = at(&s, "timeline").clone();
    t.keep(" prepare", json!({"animation": get(&d, "animation"), "timeline": tl}));
    let anim = get(&d, "animation");
    let keys = get(&anim, "keys");
    let head: Vec<Value> = tl.as_array().map(|v| v.iter().take(5).cloned().collect()).unwrap_or_default();
    t.check("Genesis 9 imported (import_daz_package) with the animation Daz keyed: the armature keyed, the scene at \
             30 fps, frames 0-29, frame 12",
        names.get(MESH) == Some(&json!("MESH")) && names.get(ARMATURE) == Some(&json!("ARMATURE"))
            && (if keys.is_null() { 0.0 } else { super::scene::num(&keys) }) > 0.0
            && py_eq(&json!(head), &package_timeline()),
        json!({"animation": anim, "timeline": tl}));
}

// ---------------------------------------------------------------- the exports

fn anim(t: &mut T5) {
    let s_before = t.state(0, false);
    t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}), 180.0);
    let (s0, w0) = (t.state(0, false), written(t));
    let (d, seconds, seen) = export(t, json!({"object": MESH, "content_dir": content(t), "pose": true,
                                              "pose_name": POSE_ANIM, "animation": true}));
    let s1 = t.state(0, false);
    t.keep(" anim", json!({"result": d, "seconds": seconds}));
    let manifest = read_manifest(&py_str(at(&d, "manifest")));
    let pose = pose_asset(&manifest);
    let tl = timeline(FIRST, COUNT);
    let list = at(&d, "assets").as_array().cloned().unwrap_or_default();
    let types: Vec<Value> = list.iter().map(|a| at(a, "type").clone()).collect();
    let format = bridge_format(&t.bridge);
    let mut detail = Map::new();
    for k in ["assets", "animation", "format_version", "warnings"] {
        detail.insert(k.into(), get(&d, k));
    }
    detail.insert("timeline".into(), get(&manifest, "timeline"));
    t.check("export_to_daz with animation sends the pose preset keyed at every frame, and the result and the manifest \
             give the timeline: 30 fps, frames 0-29, frame 12, the figure's own movement included (rule B14; the \
             exchange format DazBlenderBridge writes)",
        at(&d, "kind") == "figure"
            && types == [json!("pose")]
            && py_eq(at(&d, "files_written"), &json!(1))
            && py_str(at(nth(at(&d, "assets"), 0), "file")).ends_with(&format!("/Poses/DazBlenderBridge/{POSE_ANIM}.duf"))
            && py_eq(at(&d, "animation"), &with_figure(&tl))
            && py_eq(&get(&manifest, "timeline"), &tl)
            && py_eq(at(&manifest, "format_version"), at(&d, "format_version"))
            && py_eq(at(&d, "format_version"), &json!(format)),
        Value::Object(detail));
    let series = preset_series(at(&pose, "path"), FPS, FIRST, COUNT, &Value::Null);
    t.carry.insert("series".into(), Value::Object(series.clone()));
    let moving: Vec<&String> = series.keys().filter(|u| distinct(&series_of(&series, u)) > 1).collect();
    let holes: Vec<&String> = series.keys().filter(|u| series_of(&series, u).contains(&None)).collect();
    let mut back = Map::new();
    let mut wrong = Map::new();
    for (url, frames) in ROUND_TRIP {
        let got = series.get(url).and_then(Value::as_array).cloned().unwrap_or_else(|| vec![Value::Null; COUNT]);
        let pairs: Map<String, Value> = frames.iter().map(|(f, w)| (f.to_string(), json!([w, got[*f]]))).collect();
        let off = frames.iter().any(|(f, w)| got[*f].as_f64().is_none_or(|g| (g - w).abs() > ROUND_TRIP_TOLERANCE));
        if off {
            wrong.insert(url.into(), Value::Object(pairs.clone()));
        }
        back.insert(url.into(), Value::Object(pairs));
    }
    t.kept(" anim")["preset"] = json!({"urls": series.len(), "moving": moving.len(), "round_trip": back});
    t.check("the preset has a value at every frame for each of its channels, and those Daz keyed in plan item 5c come \
             back with Daz's values at their keys (rule B14)",
        series.len() > 100 && moving.len() >= 4 && holes.is_empty() && wrong.is_empty(),
        json!({"urls": series.len(), "moving": moving.len(), "holes": holes.iter().take(5).collect::<Vec<_>>(),
               "wrong": wrong}));
    t.check("the scene is as it was: the frame, the timeline, the pose, every key (rule B14)", py_eq(&s1, &s0),
        first(diff(&s0, &s1, ""), 8));
    // run_blender_python pushes a step after its code: set_properties, s0 and s1 are the three after s_before
    let undone = t.state(3, false);
    t.check("and it adds no undo step: three undos reach the state before the last change (rule B14)",
        py_eq(&undone, &s_before), first(diff(&s_before, &undone, ""), 8));
    let busy = busy_seen(&seen);
    t.check("an export that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; not due \
             for a shorter one)", busy || seconds < 5.5,
        json!({"seconds": seconds, "updates": seen.len(), "busy_seen": busy}));
    let planner = format!(
        "_files, _manifest = sys.modules[_BRIDGE + '.exporter'].plan_export(C, D.objects[_MESH], {}, @THEIRS@, \
         shape_keys=(), export_pose=True, pose_name='{POSE_ANIM}', bake_detail=False, map_size=2048, report={{}}, \
         animation=True)",
        super::blender5::literal(&t.content));
    let cmp = compare(t, &planner, &normpath(at(&d, "folder")), ", timeline=_manifest.get('timeline')");
    t.check("the files and the timeline are what DazBlenderBridge's plan_export builds for the same call (rule B14)",
        py_eq(at(&cmp, "files"), &json!(1)) && !truthy(at(&cmp, "wrong")) && truthy(at(&cmp, "assets_same"))
            && py_eq(at(&cmp, "timeline"), &tl),
        cmp);
    let (code, out) = validate(t, &py_str(at(&d, "folder")));
    t.check("DazBlenderBridge's validator accepts the package (--strict)", code == Some(0), json!(out));
    let fresh: Vec<String> = new_paths(&written(t), &w0).into_iter().take(10).collect();
    t.kept(" anim")["new_files"] = json!(fresh);
    t.packages.insert("anim".into(), at(&d, "manifest").clone());
}

fn frame_range(t: &mut T5) {
    let s0 = t.state(0, false);
    let (first_frame, last_frame) = RANGE;
    let (d, _, _) = export(t, json!({"object": MESH, "content_dir": content(t), "pose": true, "pose_name": POSE_RANGE,
                                     "animation": true, "frame_start": first_frame, "frame_end": last_frame,
                                     "folder": path_text(&t.out.join("range"))}));
    let s1 = t.state(0, false);
    t.keep(" range", json!({"result": d}));
    let manifest = read_manifest(&py_str(at(&d, "manifest")));
    let pose = pose_asset(&manifest);
    let count = (last_frame - first_frame + 1) as usize;
    let tl = timeline(first_frame, count);
    let series = preset_series(at(&pose, "path"), FPS, first_frame, count, &Value::Null);
    let mut starts: Vec<f64> = Vec::new();
    for a in animations(at(&pose, "path")) {
        let s = nth(nth(at(&a, "keys"), 0), 0).as_f64().unwrap_or(f64::NAN);
        if !starts.contains(&s) {
            starts.push(s);
        }
    }
    starts.sort_by(f64::total_cmp);
    let full = t.carry.get("series").and_then(Value::as_object).cloned().unwrap_or_default();
    let (lo, hi) = (first_frame as usize, last_frame as usize + 1);
    let off: Vec<&String> = series.keys()
        .filter(|u| {
            let whole = series_of(&full, u);
            !full.contains_key(*u) || series_of(&series, u).iter().zip(whole.get(lo..hi).unwrap_or(&[]))
                .any(|(g, w)| match (g, w) { (Some(g), Some(w)) => (g - w).abs() > 1e-6, _ => true })
        })
        .collect();
    let start = first_frame as f64 / FPS as f64;
    t.check("frame_start 5 and frame_end 14 send frames 5-14: the timeline from frame 5, ten frames, the keys from \
             frame 5 on, the values of the whole export's frames 5-14; the scene is as it was (rule B14)",
        py_eq(at(&d, "animation"), &with_figure(&tl))
            && py_eq(&get(&manifest, "timeline"), &tl)
            && starts == [start]
            && !full.is_empty()
            && off.is_empty()
            && py_eq(&s1, &s0),
        json!({"animation": at(&d, "animation"), "timeline": get(&manifest, "timeline"), "starts": starts,
               "off": off.iter().take(5).collect::<Vec<_>>(), "scene": first(diff(&s0, &s1, ""), 6)}));
    t.packages.insert("range".into(), at(&d, "manifest").clone());
}

fn still(t: &mut T5) {
    let s0 = t.state(0, false);
    let (d, _, _) = export(t, json!({"object": MESH, "content_dir": content(t), "pose": true, "pose_name": POSE_STILL,
                                     "folder": path_text(&t.out.join("still"))}));
    let s1 = t.state(0, false);
    t.keep(" still", json!({"result": d}));
    let manifest = read_manifest(&py_str(at(&d, "manifest")));
    let pose = pose_asset(&manifest);
    let list = animations(at(&pose, "path"));
    let full = t.carry.get("series").and_then(Value::as_object).cloned().unwrap_or_default();
    let shared: Vec<&Value> = list.iter().filter(|a| full.contains_key(&py_str(at(a, "url")))).collect();
    let off: Vec<String> = shared.iter()
        .filter(|a| {
            let url = py_str(at(a, "url"));
            let key = nth(nth(at(a, "keys"), 0), 1).as_f64();
            match (key, series_of(&full, &url).get(CURRENT).copied().flatten()) {
                (Some(k), Some(w)) => (k - w).abs() > 1e-4,
                _ => true,
            }
        })
        .map(|a| py_str(at(a, "url")))
        .collect();
    t.check("without animation the preset holds the pose at the current frame (anim's frame 12), one key per channel, \
             and the manifest no timeline; the result's animation is null (rule B14; the negative control of the \
             exports above)",
        at(&d, "animation").is_null()
            && manifest.get("timeline").is_none()
            && list.iter().all(|a| at(a, "keys").as_array().is_some_and(|k| k.len() == 1))
            && shared.len() > 100
            && off.is_empty()
            && py_eq(&s1, &s0),
        json!({"animation": at(&d, "animation"), "timeline": get(&manifest, "timeline"), "shared": shared.len(),
               "off": off.iter().take(5).collect::<Vec<_>>(), "scene": first(diff(&s0, &s1, ""), 6)}));
    t.packages.insert("still".into(), at(&d, "manifest").clone());
}

fn refusal_checks(t: &mut T5) {
    let out = |name: &str| path_text(&t.out.join(name));
    let base = json!({"object": MESH, "content_dir": content(t)});
    let with = |more: Value| {
        let mut a = base.clone();
        for (k, v) in more.as_object().into_iter().flatten() {
            a[k] = v.clone();
        }
        a
    };
    // the server checks the schema before Blender sees the call; its messages quote names as JSON (SPEC.md S13,
    // plan item 40: the Python driver looked for Python's 'frame_start')
    let schema = "参数不对";
    let only = "frame_start and frame_end apply only with animation";
    let cases: Vec<(Value, Vec<&str>, &str)> = vec![
        (with(json!({"animation": true})), vec!["give pose: true too"], "invalid_arguments"),
        (with(json!({"pose": true, "frame_start": 3})), vec![only], "invalid_arguments"),
        (with(json!({"pose": true, "frame_end": 3})), vec![only], "invalid_arguments"),
        (with(json!({"pose": true, "animation": true, "frame_start": 20, "frame_end": 10, "folder": out("empty")})),
         vec!["DazBlenderBridge refused", "is empty"], "invalid_arguments"),
        (with(json!({"pose": true, "animation": true, "frame_start": -1, "folder": out("negative")})),
         vec![r#"argument "frame_start" must be at least 0"#], schema),
        (with(json!({"pose": true, "animation": true, "frame_end": 2.5, "folder": out("fraction")})),
         vec![r#"argument "frame_end" must be a integer"#], schema),
        (json!({"object": "Cube", "figure": ARMATURE, "content_dir": content(t), "animation": true}),
         vec!["do not apply to clothing"], "invalid_arguments"),
    ];
    let (s0, w0) = (t.state(0, false), written(t));
    let results: Vec<(bool, String)> = cases.into_iter().map(|(a, w, c)| refused(t, a, &w, c)).collect();
    let s1 = t.state(0, false);
    let (all, texts) = refusals(&results, 4);
    t.check("animation without pose, frames without animation, an empty range and animation for clothing are \
             invalid_arguments, a negative or fractional frame the server's argument error, and nothing is written \
             (rule B14)",
        all && written(t) == w0 && py_eq(&s1, &s0), json!([texts, first(diff(&s0, &s1, ""), 6)]));
}

// ---------------------------------------------------------------- the run

fn version(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, handoff: &mut Option<Value>, v: &str) {
    window_run(run, opts, record, v, "accept_item5d", |run, client, inst, label, record| {
        let tools = listed(client);
        let props = properties(&tools, "export_to_daz");
        run.check(&format!("{label}: tools/list offers export_to_daz with animation, frame_start and frame_end (rule \
                            S9)"),
            catalog_order(&tools) && ["animation", "frame_start", "frame_end"].iter().all(|k| props.contains_key(*k)),
            py_sorted(props.keys().map(|k| json!(k))));
        if !allow_python(run, inst, label) {
            return false;
        }
        let state = format!("{}{STATE5D}", state5b());
        let mut t = tester(Tester::new(run, client, inst, label), opts, record, state, "_state5d");
        let steps: [(&str, Step); 5] =
            [("prepare", prepare), ("anim", anim), ("range", frame_range), ("still", still), ("refusals", refusal_checks)];
        for (name, f) in steps {
            t.group(name, f);
        }
        if t.packages.len() == 3 {
            *handoff = Some(json!({
                "blender": at(&inst.truth(), "version"),
                "content_dir": path_text(&t.content).replace('\\', "/"),
                "daz_package": path_text(&t.package).replace('\\', "/"),
                "packages": t.packages.clone(),
                "expect": {"pose": POSE_ANIM, "fps": FPS, "frames": COUNT, "current": CURRENT,
                           "range": [RANGE.0, RANGE.1]},
            }));
        }
        true
    });
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no package: run cargo xtask accept daz 5c first, or give --package <pkg-anim folder>";
    let mut opts = match options(args, newest("Item5c", "pkg-anim"), no_package, "validate.rs") {
        Ok(o) => o,
        Err(code) => return code,
    };
    let mut run = Run::new("item5d", &scene());
    let source = opts.package.clone();
    opts.package = run.dir.join("pkg-5c");
    copy_tree(&source, &opts.package);
    let mut record = Map::new();
    record.insert("package".into(), json!({"source": path_text(&source), "copy": path_text(&opts.package)}));
    println!("package: {}", opts.package.display());
    let mut handoff = None;
    let code = run.guarded(true, |run| {
        for v in &opts.versions {
            version(run, &opts, &mut record, &mut handoff, v); // one at a time
        }
    });
    write_record(&run, record);
    if let Some(h) = handoff {
        let path = run.dir.join("handoff.json");
        write_json(&path, &h);
        println!("packages for cargo xtask accept daz 5d: {}", path.display());
    }
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_preset_series_is_read_as_python_reads_it() {
        let dir = crate::util::TempDir::new("xtask-preset").unwrap();
        let path = dir.path().join("pose.duf");
        fs::write(&path, r#"{"scene": {"animations": [
            {"url": "a", "keys": [[0.0, 1.5]]},
            {"url": "b", "keys": [[0.0, 0], [0.03333333333333333, 2.0], [0.1, -1.0]]}]}}"#).unwrap();
        let series = preset_series(&json!(path_text(&path)), 30, 0, 4, &Value::Null);
        assert_eq!(Value::Object(series.clone()), json!({"a": [1.5, 1.5, 1.5, 1.5], "b": [0, 2.0, null, -1.0]}));
        assert_eq!(distinct(&series_of(&series, "a")), 1);
        assert_eq!(distinct(&series_of(&series, "b")), 4);
        assert_eq!(distinct(&[Some(0.0), Some(-0.0), None, None]), 2);
    }

    #[test]
    fn the_format_version_is_read_from_the_bridge() {
        let dir = crate::util::TempDir::new("xtask-format").unwrap();
        let folder = dir.path().join("crates").join("dbb-format").join("src");
        fs::create_dir_all(&folder).unwrap();
        let text = "pub const FORMAT: &str = \"x\";\r\npub const FORMAT_VERSION: &str = \"0.12\";\r\n";
        fs::write(folder.join("schema.rs"), text).unwrap();
        assert_eq!(bridge_format(dir.path()), "0.12");
    }
}
