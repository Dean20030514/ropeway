// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 51 acceptance, Blender side (protocol/SPEC.md rule B22, with B14, S9 and S10).
//!
//! `cargo xtask accept blender 51 [--package <folder>] [--versions 5.2,5.3] [--bridge <repo>]`
//!
//! Blenders as crate::accept::blender5 starts them. The package is item 5a's Genesis 9 (pkg-mcp of the newest run of
//! `cargo xtask accept daz 5a`, or --package), imported with import_daz_package; then the scene is set to 30 fps,
//! frames 1-250, and the hip's location keyed at frames 3 and 200. The motion is a Mixamo-named BVH that
//! DazBlenderBridge's own test data writes (its synth: mixamo_skeleton, random_motion with seed 51, bvh_text; 52
//! joints, 24 frames at 30 fps), next to a broken one and a .txt. Through the server:
//!   refusals: a relative path, another extension, a missing file, frame_start after frame_end, a negative frame and a
//!       pair of one name (the server's schema), an object that is no figure, an unknown object, bones naming a motion
//!       bone or a figure bone that is not there or one figure bone twice, a file Blender cannot read, Edit Mode: each
//!       refused, nothing changed, no undo step;
//!   rollback: DazBlenderBridge's apply_motion failing after it wrote the keys and set the timeline (its Rigify step
//!       planted to fail): failed, the keys of every action, the rotation modes, the pose, the timeline, the data-blocks
//!       and the selection as they were, no undo step; negative control: with this extension's Keys.restore doing
//!       nothing the same failure leaves the keys changed;
//!   preview: the matches, nothing keyed, what the file brought gone, no undo step;
//!   apply: the keys (every action's, by digest), the timeline, the pose and rotation modes, the frame range, the bone
//!       and key counts and the matches are those of DazBlenderBridge's motion module called directly on the same
//!       scene; the hip's key inside the motion's frames replaced and counted, its key at frame 200 kept; the file's
//!       armature gone, the selection back; one undo takes it all back;
//!   export: apply_motion given the figure's mesh, then export_to_daz with pose and animation (item 5d's measure): the
//!       timeline of the motion's frames, a value at every frame, the files DazBlenderBridge's plan_export builds,
//!       valid for its validator (--strict).
//! Writes work/blender-runs/item51-<time>/check.json, record.json (with DazBlenderBridge's commit) and handoff.json
//! (the last version's package, for `cargo xtask accept daz 51`).
//!
//! Undo bookkeeping as in crate::accept::scene: run_blender_python pushes an undo step of its own after its code.

use super::blender5::{
    Options, Step, T5, bridge_python, busy_seen, catalog_order, listed, literal, newest, options, scene, window_run,
    write_record,
};
use super::blender5b::{ARMATURE, MESH, compare, export, normpath, read_manifest, state5b, tester};
use super::blender5c::properties;
use super::blender5d::{STATE5D, distinct, pose_asset, preset_series, series_of, validate_in};
use super::scene::{Tester, allow_python, diff, first, path_text, refusals};
use crate::live::blender::Run;
use crate::live::{at, clip, data_of, get, is_error, py_eq, py_sorted, py_str, text_of, truthy, write_json};
use serde_json::{Map, Value, json};
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};
use std::process::Command;

const UNDO_NAME: &str = "DazBlenderMCP apply_motion";
const POSE: &str = "McMotion";
const FPS: i64 = 30;
const JOINTS: i64 = 52; // mixamo_skeleton's
const FRAMES: i64 = 24; // random_motion's default
// the hip's location keyed before the motion: one key inside its frames, one after them
const PLANTED: [(i64, [f64; 3]); 2] = [(3, [0.05, 0.02, -0.03]), (200, [0.01, -0.02, 0.04])];
// this repository's bridge module, found by its name's end
const OURS: &str = "next(m for n, m in sys.modules.items() if n.endswith('.dazblender_mcp.bridge'))";

// item 5d's state with the rotation modes and the hip's keys at the planted frames
const STATE51: &str = r#"
def _hip():
    fig = D.objects[_ARM]
    ad = fig.animation_data
    out = {}
    for layer in (ad.action.layers if ad and ad.action else ()):
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    if fc.data_path == 'pose.bones["hip"].location':
                        out[str(fc.array_index)] = [[k.co.x, round(k.co.y, 6)] for k in fc.keyframe_points
                                                    if k.co.x in (3.0, 200.0)]
    return out

def _state51():
    out = _state5d()
    out["modes"] = _digest([f"{o.name}:{p.name}={p.rotation_mode}" for o in C.scene.objects if o.type == "ARMATURE"
                            for p in o.pose.bones])
    out["hip"] = _hip()
    return out
"#;

// DazBlenderBridge's own test data: the motion files (argv: DazBlenderBridge's src, then the three files)
const MAKE_FILES: &str = r#"
import json, random
from dbb_format import synth
skeleton = synth.mixamo_skeleton()
motion = synth.random_motion(skeleton, random.Random(51))
with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
    f.write(synth.bvh_text(skeleton, motion))
with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
    f.write("HIERARCHY\nROOT mixamorig:Hips\n{\n  OFFSET 0 0\n")
with open(sys.argv[4], "w", encoding="utf-8", newline="\n") as f:
    f.write("not a motion\n")
print(json.dumps({"joints": len(skeleton), "frames": len(motion), "fps": synth.MOTION_FPS}))
"#;

// DazBlenderBridge's motion module called directly, as apply_motion calls it, then the file's armature removed
const DIRECT: &str = r#"
import sys
_m = sys.modules[_BRIDGE + ".motion"]
_fig = D.objects[_ARM]
_arm, _w = _m.load_motion(C, @FILE@)
_mm = _m.match_bones(_arm, _fig)
_map = _m.mapping_of(_arm, _fig)
_rep = _m.apply_motion(C, _arm, _fig, mapping=_map)
_act = _arm.animation_data.action if _arm.animation_data else None
D.batch_remove([x for x in (_arm, _arm.data, _act) if x is not None])
{"report": {k: _rep.get(k) for k in ("frames", "first", "last", "bones", "twist_bones", "keys", "in_place")},
 "map": _map, "match": {k: _mm.get(k) for k in ("source", "target", "unknown", "missing", "driven")},
 "warnings": [str(w) for w in list(_w) + list(_rep.get("warnings") or [])], "rigify": "rigify" in _rep}
"#;

// DazBlenderBridge's apply_motion fails after it wrote the keys and set the timeline: its Rigify step is the last
const PLANT: &str = "import sys, types\n_m = sys.modules[_BRIDGE + '.motion']\n_m._dbmcp_saved = _m.rigify_rig\n\
                     def _boom(*a, **k):\n    raise RuntimeError('planted after the keys')\n\
                     _m.rigify_rig = types.SimpleNamespace(control_rig=_boom)\nTrue";
const UNPLANT: &str = "import sys\n_m = sys.modules[_BRIDGE + '.motion']\n_m.rigify_rig = _m._dbmcp_saved\n\
                       del _m._dbmcp_saved\nTrue";

fn state51() -> String {
    format!("{}{STATE5D}{STATE51}", state5b())
}

/// The hip keyed at PLANTED's frames, the scene at 30 fps, frames 1-250, at frame 1.
fn prepare_code() -> String {
    let planted: Vec<String> =
        PLANTED.iter().map(|(f, v)| format!("({f}, ({:?}, {:?}, {:?}))", v[0], v[1], v[2])).collect();
    format!(
        "_pb = D.objects[_ARM].pose.bones['hip']\n_was = _pb.location.copy()\nfor _f, _v in ({},):\n    \
         _pb.location = _v\n    _pb.keyframe_insert('location', frame=_f)\n_pb.location = _was\n_s = C.scene\n\
         _s.render.fps, _s.render.fps_base = {FPS}, 1.0\n_s.frame_start, _s.frame_end = 1, 250\n_s.frame_set(1)\n_hip()",
        planted.join(", ")
    )
}

fn carried(t: &T5, key: &str) -> String {
    py_str(at(&Value::Object(t.carry.clone()), key))
}

fn args(t: &T5, more: Value) -> Value {
    let mut a = json!({"file": carried(t, "walk"), "figure": ARMATURE});
    for (k, v) in more.as_object().into_iter().flatten() {
        a[k] = v.clone();
    }
    a
}

/// A call that may have become a job (one past about 50 s): wait_for_job until it is not running.
fn follow(t: &T5, mut r: Value) -> Value {
    while !is_error(&r) {
        let d = data_of(&r);
        if !(get(&d, "status") == "running" && truthy(&get(&d, "job"))) {
            return r;
        }
        r = t.tool("wait_for_job", json!({"job": get(&d, "job"), "wait_s": 45}), 90.0);
    }
    r
}

/// apply_motion's data (followed to the end), its seconds and the presence updates seen meanwhile.
fn applied(t: &T5, arguments: Value) -> (Value, f64, Vec<(f64, Value)>) {
    let (r, seconds, seen) = t.timed("apply_motion", arguments.clone(), 600.0);
    let r = follow(t, r);
    if is_error(&r) {
        panic!("Problem: apply_motion {arguments}: {}", clip(&text_of(&r), 800));
    }
    (data_of(&r), seconds, seen)
}

fn refused(t: &T5, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
    t.refused("apply_motion", arguments, words, code)
}

/// try: `body` finally: `after`.
fn finally(t: &mut T5, body: impl FnOnce(&mut T5), after: impl FnOnce(&mut T5)) {
    let r = catch_unwind(AssertUnwindSafe(|| body(&mut *t)));
    after(t);
    if let Err(payload) = r {
        resume_unwind(payload);
    }
}

fn int(v: &Value) -> i64 {
    v.as_i64().unwrap_or(-1)
}

/// The parts of two states that apply_motion changes: every action's keys, the timeline, the rotation modes, the
/// figure's pose, the data-block counts.
fn keyed(s: &Value) -> Value {
    json!({"keys": get(s, "keys"), "timeline": get(s, "timeline"), "modes": get(s, "modes"),
           "pose": get(&get(&get(s, "objects"), ARMATURE), "pose"), "data": get(s, "data")})
}

// ---------------------------------------------------------------- the figure and the files

fn prepare(t: &mut T5) {
    let d = t.data("import_daz_package", json!({"manifest": path_text(&t.manifest())}), 240.0);
    let names: Map<String, Value> =
        at(&d, "objects").as_array().into_iter().flatten().map(|r| (py_str(at(r, "name")), at(r, "type").clone())).collect();
    let folder = t.t.inst.folder.join("motion");
    fs::create_dir_all(&folder).unwrap_or_else(|e| panic!("{}: {e}", folder.display()));
    let (walk, broken, txt) = (folder.join("walk.bvh"), folder.join("broken.bvh"), folder.join("walk.txt"));
    let made = bridge_python(&t.bridge, MAKE_FILES, &[&walk, &broken, &txt]);
    let made: Value = serde_json::from_str(&made).unwrap_or(json!(made));
    for (k, p) in [("walk", &walk), ("broken", &broken), ("txt", &txt), ("missing", &folder.join("run.fbx"))] {
        t.carry.insert(k.into(), json!(path_text(p)));
    }
    let hip = t.py(&format!("{}{}", state51(), prepare_code()));
    t.keep(" prepare", json!({"files": made, "hip": hip}));
    let two_each = hip.as_object().is_some_and(|m| m.len() == 3 && m.values().all(|v| v.as_array().is_some_and(|k| k.len() == 2)));
    t.check("Genesis 9 imported (import_daz_package); the scene at 30 fps, frames 1-250, the hip's location keyed at \
             frames 3 and 200; DazBlenderBridge's synth wrote a Mixamo-named BVH of 52 joints and 24 frames",
        names.get(MESH) == Some(&json!("MESH")) && names.get(ARMATURE) == Some(&json!("ARMATURE"))
            && int(at(&made, "joints")) == JOINTS && int(at(&made, "frames")) == FRAMES && two_each,
        json!({"objects": names.len(), "files": made, "hip": hip}));
}

// ---------------------------------------------------------------- refusals

fn refusal_checks(t: &mut T5) {
    let s_before = t.state(0, false);
    t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}), 180.0);
    let s1 = t.state(0, false);
    let invalid: Vec<(Value, Vec<&str>)> = vec![
        (args(t, json!({"file": "walk.bvh"})), vec!["absolute path"]),
        (args(t, json!({"file": carried(t, "txt")})), vec!["is not a .bvh or .fbx file"]),
        (args(t, json!({"file": carried(t, "missing")})), vec!["does not exist"]),
        (args(t, json!({"frame_start": 10, "frame_end": 5})), vec!["frame_start 10 is after frame_end 5"]),
        (args(t, json!({"figure": "Cube"})), vec!["'Cube' is not a figure DazBlenderBridge imported"]),
        (args(t, json!({"figure": "Nope"})), vec!["no object named 'Nope'"]),
        (args(t, json!({"bones": [["mixamorig:Tail", "hip"]]})), vec!["the motion has no bone 'mixamorig:Tail'"]),
        (args(t, json!({"bones": [["mixamorig:Hips", "tail"]]})), vec!["has no bone 'tail'"]),
        (args(t, json!({"bones": [["mixamorig:Spine", "spine1"], ["mixamorig:Spine1", "spine1"]]})),
         vec!["spine1 is given to more than one motion bone"]),
    ];
    let mut results: Vec<(bool, String)> =
        invalid.into_iter().map(|(a, w)| refused(t, a, &w, "invalid_arguments")).collect();
    // the schema's limits are the server's own refusal (rule S10), before Blender is asked
    results.push(refused(t, args(t, json!({"frame_start": -1})), &[r#"argument "frame_start" must be at least 0"#], "参数不对"));
    results.push(refused(t, args(t, json!({"bones": [["mixamorig:Hips"]]})),
        &[r#"argument "bones[0]" must have at least 2 items"#], "参数不对"));
    results.push(refused(t, args(t, json!({"file": carried(t, "broken")})),
        &["DazBlenderBridge could not apply the motion", "nothing was changed"], "failed"));
    let s2 = t.state(0, false);
    let (all, texts) = refusals(&results, 4);
    t.keep(" refusals", json!(results.iter().map(|(_, text)| json!(text)).collect::<Vec<_>>()));
    t.check("bad files, frames, figures and bones are refused as invalid_arguments, a file Blender cannot read is \
             failed, and nothing changes (rule B22; the frame and the pair by the server's schema, rule S10)",
        all && py_eq(&s2, &s1), json!([texts, first(diff(&s1, &s2, ""), 6)]));
    // set_properties, s1 and s2 are the three steps after s_before
    let back = t.state(3, false);
    t.check("and they add no undo step: three undos reach the state before the last change (rule B22)",
        py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
    let mode = t.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode");
    let r = refused(t, args(t, json!({})), &["Object Mode"], "failed");
    let mode2 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
    t.check("in Edit Mode apply_motion is refused with a clear reason (rule B22)",
        mode == json!("EDIT_MESH") && r.0 && mode2 == json!("OBJECT"), json!([mode, [json!(r.0), json!(r.1)], mode2]));
}

// ---------------------------------------------------------------- a failure after the keys

fn rollback(t: &mut T5) {
    let planted = t.py(PLANT);
    finally(t, |t| {
        let s_before = t.state(0, false);
        t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [2, 2, 2]}]}), 180.0);
        let s0 = t.state(0, false);
        let failed = refused(t, args(t, json!({})), &["planted after the keys", "nothing was changed"], "failed");
        let s1 = t.state(0, false);
        t.check("DazBlenderBridge's apply_motion failing after it wrote the keys and set the timeline is failed with its \
                 reason, and every action's keys, the rotation modes, the pose, the timeline, the data-blocks and the \
                 selection are as they were (rule B22)",
            planted == json!(true) && failed.0 && py_eq(&s1, &s0), json!([failed.1, first(diff(&s0, &s1, ""), 8)]));
        let back = t.state(3, false);
        t.check("and it adds no undo step: three undos reach the state before the last change (rule B22)",
            py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
        // negative control: without the keys put back, that failure leaves them as DazBlenderBridge wrote them
        let s2 = t.state(0, false);
        t.py(&format!("import sys\n_o = {OURS}\n_o._dbmcp_saved = _o.Keys.restore\n_o.Keys.restore = lambda self: []\nTrue"));
        let mut seen = (false, String::new(), Value::Null);
        finally(t, |t| {
            let f = refused(t, args(t, json!({})), &["planted after the keys"], "failed");
            seen = (f.0, f.1, t.state(0, false));
        }, |t| {
            t.py(&format!("import sys\n_o = {OURS}\n_o.Keys.restore = _o._dbmcp_saved\ndel _o._dbmcp_saved\nTrue"));
        });
        let (ok, text, s3) = seen;
        t.check("negative control: with Keys.restore doing nothing, that failure leaves the keys changed",
            ok && !py_eq(at(&s3, "keys"), at(&s2, "keys")), json!([text, first(diff(&s2, &s3, ""), 6)]));
        // the patch, s3 and the unpatch: two undos reach the state before the control
        let s4 = t.state(2, false);
        t.check("two undos take the negative control's leftovers away", py_eq(&s4, &s2), first(diff(&s2, &s4, ""), 6));
    }, |t| {
        t.py(UNPLANT);
    });
}

// ---------------------------------------------------------------- preview

fn preview(t: &mut T5) {
    let s_before = t.state(0, false);
    t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [3, 3, 3]}]}), 180.0);
    let s0 = t.state(0, false);
    let (d, _, _) = applied(t, args(t, json!({"preview": true})));
    let s1 = t.state(0, false);
    let back = t.state(3, false);
    t.keep(" preview", d.clone());
    t.check("preview reads the file and gives the matches: the motion's kind, the bones matched, those the tables do \
             not know and those Daz's formulas turn, and DazBlenderBridge's version (rule B22)",
        at(&d, "preview") == true && int(at(&d, "matched_total")) > 30 && truthy(at(&d, "source"))
            && at(&d, "matched").as_object().is_some_and(|m| m.len() as i64 == int(at(&d, "matched_total")).min(50))
            && get(&d, "keys").is_null() && truthy(at(&d, "bridge_version")),
        json!({"source": get(&d, "source"), "target": get(&d, "target"), "matched_total": get(&d, "matched_total"),
               "unknown": get(&d, "unknown"), "driven": get(&d, "driven"), "warnings": get(&d, "warnings")}));
    t.check("preview keys nothing and takes away what the file brought: the scene as it was, no undo step (three \
             undos reach the state before the last change) (rule B22)",
        py_eq(&s1, &s0) && py_eq(&back, &s_before),
        json!([first(diff(&s0, &s1, ""), 6), first(diff(&s_before, &back, ""), 6)]));
}

// ---------------------------------------------------------------- apply, against DazBlenderBridge directly

fn apply(t: &mut T5) {
    let s0 = t.state(0, false);
    let (d, seconds, seen) = applied(t, args(t, json!({})));
    let (sa, back) = t.after_undo(1);
    let direct = t.py(&DIRECT.replace("@FILE@", &literal(std::path::Path::new(&carried(t, "walk")))));
    let sb = t.state(0, false);
    // the direct call and sb: two undos reach the state after the tool's undo, s0
    let end = t.state(2, false);
    let rep = at(&direct, "report").clone();
    let map = at(&direct, "map").as_object().cloned().unwrap_or_default();
    let mm = at(&direct, "match").clone();
    t.keep(" apply", json!({"result": d, "seconds": seconds, "direct": {"report": rep, "match": mm,
        "matched": map.len(), "warnings": get(&direct, "warnings"), "rigify": get(&direct, "rigify")}}));
    t.check("apply_motion keys the figure as DazBlenderBridge's motion module does when called directly on the same \
             scene: every action's keys (by digest), the timeline, the rotation modes, the pose and the data-blocks \
             (rule B22)",
        py_eq(&keyed(&sa), &keyed(&sb)) && truthy(at(&sa, "keys")),
        json!({"differs": first(diff(&keyed(&sb), &keyed(&sa), ""), 8)}));
    let bounded = |v: &Value| json!(v.as_array().map(|a| a.iter().take(50).cloned().collect::<Vec<_>>()).unwrap_or_default());
    let matched_same = at(&d, "matched").as_object().is_some_and(|m| m.iter().all(|(k, v)| map.get(k) == Some(v)));
    let same = ["frames", "first", "last", "bones", "keys", "in_place"].iter().all(|k| py_eq(at(&d, k), at(&rep, k)))
        && py_eq(at(&d, "twist_bones"), &bounded(at(&rep, "twist_bones")))
        && int(at(&d, "matched_total")) == map.len() as i64 && matched_same
        && py_eq(&get(&d, "unknown"), &bounded(&get(&mm, "unknown")))
        && py_eq(&get(&d, "driven"), &bounded(&get(&mm, "driven")))
        && py_eq(&get(&d, "source"), &get(&mm, "source")) && py_eq(&get(&d, "target"), &get(&mm, "target"));
    t.check("the result gives what that call gave: the frames, the first and last frame, the bones and keys, the twist \
             bones, the matches, the kinds; DazBlenderBridge's version and the undo step (rule B22)",
        same && int(at(&d, "frames")) > 1 && int(at(&d, "keys")) > 0 && at(&d, "undo") == UNDO_NAME
            && truthy(at(&d, "bridge_version")) && get(&d, "rigify").is_null(),
        json!({"tool": {"frames": get(&d, "frames"), "first": get(&d, "first"), "last": get(&d, "last"),
                        "bones": get(&d, "bones"), "keys": get(&d, "keys"), "matched_total": get(&d, "matched_total"),
                        "undo": get(&d, "undo")},
               "direct": {"report": rep, "matched": map.len()}}));
    let (first_frame, last_frame) = (int(at(&d, "first")), int(at(&d, "last")));
    let hip = at(&sa, "hip");
    let mut kept = true;
    let mut replaced = true;
    for i in 0..3 {
        let keys = get(hip, &i.to_string()).as_array().cloned().unwrap_or_default();
        let has = |frame: i64, v: f64| keys.iter().any(|k| py_eq(k, &json!([frame as f64, v])));
        kept &= has(PLANTED[1].0, PLANTED[1].1[i]);
        replaced &= !has(PLANTED[0].0, PLANTED[0].1[i]);
    }
    t.check("the hip's key inside the motion's frames is replaced and counted, its key at frame 200 stays (rule B22)",
        first_frame <= PLANTED[0].0 && PLANTED[0].0 <= last_frame && last_frame < PLANTED[1].0 && kept && replaced
            && int(at(&d, "replaced_keys")) >= 3,
        json!({"hip": hip, "replaced_keys": get(&d, "replaced_keys"), "first": first_frame, "last": last_frame}));
    let tl = at(&sa, "timeline");
    let changes = at(&d, "scene_changes").as_object().cloned().unwrap_or_default();
    t.check("the timeline is set to the motion's frames and given as scene_changes (rule B22)",
        tl.get(0).and_then(Value::as_i64) == Some(FPS) && tl.get(2).and_then(Value::as_i64) == Some(first_frame)
            && tl.get(3).and_then(Value::as_i64) == Some(last_frame)
            && py_eq(&get(&Value::Object(changes.clone()), "frame_end"), &json!([250, last_frame]))
            && changes.keys().all(|k| k == "frame_start" || k == "frame_end"),
        json!({"timeline": tl, "scene_changes": changes}));
    t.check("what the file brought is gone and the selection and active object are back (rule B22)",
        py_eq(at(&sa, "data"), at(&s0, "data")) && py_eq(at(&sa, "selected"), at(&s0, "selected"))
            && py_eq(at(&sa, "active"), at(&s0, "active")),
        json!({"data": first(diff(at(&s0, "data"), at(&sa, "data"), ""), 6), "selected": [get(&s0, "selected"), get(&sa, "selected")]}));
    t.check("one undo takes it all back: the keys, the pose, the rotation modes, the timeline (rule B22)",
        py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    t.check("and two undos take the direct call back too", py_eq(&end, &s0), first(diff(&s0, &end, ""), 6));
    let busy = busy_seen(&seen);
    t.check("an apply that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; not due for \
             a shorter one)", busy || seconds < 5.5,
        json!({"seconds": seconds, "updates": seen.len(), "busy_seen": busy}));
}

// ---------------------------------------------------------------- the motion back to Daz

fn export_motion(t: &mut T5) {
    let (d, _, _) = applied(t, args(t, json!({"figure": MESH})));
    let (first_frame, count) = (int(at(&d, "first")), int(at(&d, "frames")));
    t.check("given the figure's mesh, apply_motion keys its armature (rule B22)",
        at(&d, "figure") == ARMATURE && int(at(&d, "keys")) > 0 && int(at(&d, "last")) - first_frame + 1 == count,
        json!({"figure": get(&d, "figure"), "frames": get(&d, "frames"), "keys": get(&d, "keys")}));
    let content = path_text(&t.content);
    let (e, seconds, _) = export(t, json!({"object": MESH, "content_dir": content, "pose": true, "pose_name": POSE,
                                           "animation": true}));
    let manifest = read_manifest(&py_str(at(&e, "manifest")));
    let pose = pose_asset(&manifest);
    let tl = get(&manifest, "timeline");
    let types: Vec<Value> = at(&e, "assets").as_array().into_iter().flatten().map(|a| at(a, "type").clone()).collect();
    t.keep(" export", json!({"result": e, "seconds": seconds}));
    t.check("export_to_daz with animation sends the motion as a pose preset over its frames at 30 fps (rule B14)",
        at(&e, "kind") == "figure" && types == [json!("pose")] && get(&tl, "fps").as_f64() == Some(FPS as f64)
            && int(&get(&tl, "start_frame")) == first_frame && int(&get(&tl, "frame_count")) == count,
        json!({"timeline": tl, "assets": get(&e, "assets")}));
    let series = preset_series(at(&pose, "path"), FPS, first_frame, count as usize, &Value::Null);
    let moving = series.keys().filter(|u| distinct(&series_of(&series, u)) > 1).count();
    let holes: Vec<&String> = series.keys().filter(|u| series_of(&series, u).contains(&None)).collect();
    t.kept(" export")["preset"] = json!({"urls": series.len(), "moving": moving});
    t.check("the preset has a value at every frame for each of its channels, the motion's bones moving (rule B14)",
        series.len() > 100 && moving >= 20 && holes.is_empty(),
        json!({"urls": series.len(), "moving": moving, "holes": holes.iter().take(5).collect::<Vec<_>>()}));
    let planner = format!(
        "_files, _manifest = sys.modules[_BRIDGE + '.exporter'].plan_export(C, D.objects[_MESH], {}, @THEIRS@, \
         shape_keys=(), export_pose=True, pose_name='{POSE}', bake_detail=False, map_size=2048, report={{}}, \
         animation=True)",
        literal(&t.content));
    let cmp = compare(t, &planner, &normpath(at(&e, "folder")), ", timeline=_manifest.get('timeline')");
    t.check("the files and the timeline are what DazBlenderBridge's plan_export builds for the same call (rule B14)",
        py_eq(at(&cmp, "files"), &json!(1)) && !truthy(at(&cmp, "wrong")) && truthy(at(&cmp, "assets_same"))
            && py_eq(at(&cmp, "timeline"), &tl),
        cmp);
    let (code, out) = validate_in(&t.bridge, &t.t.inst.folder, &py_str(at(&e, "folder")));
    t.check("DazBlenderBridge's validator accepts the package (--strict)", code == Some(0), json!(out));
    t.packages.insert("motion".into(), at(&e, "manifest").clone());
    t.carry.insert("timeline".into(), tl);
}

// ---------------------------------------------------------------- the run

fn version(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, handoff: &mut Option<Value>, v: &str) {
    window_run(run, opts, record, v, "accept_item51", |run, client, inst, label, record| {
        let tools = listed(client);
        let props = properties(&tools, "apply_motion");
        let wanted = ["file", "figure", "in_place", "frame_start", "frame_end", "bones", "preview"];
        run.check(&format!("{label}: tools/list offers apply_motion with file, figure, in_place, frame_start, \
                            frame_end, bones and preview (rule S9)"),
            catalog_order(&tools) && wanted.iter().all(|k| props.contains_key(*k)),
            py_sorted(props.keys().map(|k| json!(k))));
        if !allow_python(run, inst, label) {
            return false;
        }
        let mut t = tester(Tester::new(run, client, inst, label), opts, record, state51(), "_state51");
        let steps: [(&str, Step); 6] = [("prepare", prepare), ("refusals", refusal_checks), ("rollback", rollback),
            ("preview", preview), ("apply", apply), ("export", export_motion)];
        for (name, f) in steps {
            t.group(name, f);
        }
        if t.packages.contains_key("motion") {
            *handoff = Some(json!({
                "blender": at(&inst.truth(), "version"),
                "content_dir": path_text(&t.content).replace('\\', "/"),
                "daz_package": path_text(&t.package).replace('\\', "/"),
                "packages": t.packages.clone(),
                "expect": {"pose": POSE, "timeline": get(&Value::Object(t.carry.clone()), "timeline")},
            }));
        }
        true
    });
}

/// DazBlenderBridge's commit and its uncommitted changes under blender/ and src/ (what the scene installs).
fn bridge_commit(opts: &Options) -> Value {
    let git = |a: &[&str]| {
        Command::new("git").arg("-C").arg(&opts.bridge).args(a).output().ok()
            .filter(|o| o.status.success()).map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
    };
    json!({"commit": git(&["rev-parse", "--short", "HEAD"]), "changes": git(&["status", "--porcelain", "--", "blender", "src"])})
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no package: run cargo xtask accept daz 5a first, or give --package <folder>";
    let opts = match options(args, newest("Item5a", "pkg-mcp"), no_package, "blender/dbb_bridge/motion.py") {
        Ok(o) => o,
        Err(code) => return code,
    };
    let mut run = Run::new("item51", &scene());
    let mut record = Map::new();
    record.insert("package".into(), json!(path_text(&opts.package)));
    record.insert("bridge".into(), bridge_commit(&opts));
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
        println!("package for cargo xtask accept daz 51: {}", path.display());
    }
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_planted_keys_are_written_as_python_literals() {
        let code = prepare_code();
        assert!(code.contains("for _f, _v in ((3, (0.05, 0.02, -0.03)), (200, (0.01, -0.02, 0.04)),):"), "{code}");
        assert!(code.ends_with("_hip()"));
    }

    #[test]
    fn the_compared_parts_leave_out_the_selection() {
        let s = json!({"keys": {"a": [1, "x"]}, "timeline": [30], "modes": "m", "data": {"objects": 3},
                       "selected": ["Cube"], "objects": {"Genesis 9": {"pose": "p"}}});
        let mut other = s.clone();
        other["selected"] = json!([]);
        assert!(py_eq(&keyed(&s), &keyed(&other)));
        other["objects"]["Genesis 9"]["pose"] = json!("q");
        assert!(!py_eq(&keyed(&s), &keyed(&other)));
    }
}
