// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 13 acceptance, Blender side (protocol/SPEC.md rule B19, with B3, B6 and B8), ported from
//! tests/blender/accept_item13.py (plan item 37).
//!
//! `cargo xtask accept blender 13 [--only window,background] [--versions 5.2,5.3]`
//!
//! window:     each version in turn, never two at once, with a window opened behind other windows, running
//!             tests/blender/item4b_scene.py. run_blender_python (switched on by the scene script's test timer, as
//!             the user would) adds an armature "Rig" with a bone "hand.L" and a mesh "Face" with shape keys;
//!             set_keyframes then keys, at 24 fps over frames 1 to 48 with the current frame 10, linear: the Cube's
//!             location and hide_render, the bone's rotation_quaternion and one rotation_euler item, the shape key
//!             "Smile" and the camera's lens (below its limit). Read back through bpy: each data-block's own action
//!             and slot, the F-curves' keys and interpolation, the values at the current frame. get_object_details
//!             reports the animation; remove deletes keys, and an F-curve left without any; one undo takes each call
//!             back; a call that fails part-way changes nothing and pushes no undo step; bad items are refused; Pose
//!             Mode works (and new keys are Bezier without interpolation), Edit Mode is refused.
//! background: the newest version in background mode (`--command dbmcp`): keys and the timeline without a window.
//!
//! Isolation as in crate::live::blender; the user's profile and quit.blend are compared before and after. Writes
//! work/blender-runs/item13-<time>/check.json and record.json (what Blender read). Undo steps are counted as in
//! super::scene; anim_undo() reads and then undoes inside one call.

// 0.7071, 1.5708 and 0.7854 are the values the Python driver sent and expected, rounded as a person types them
#![allow(clippy::approx_constant)]
use super::blender_options;
use super::blender3::{exit, tool_names};
use super::scene::{Tester, allow_python, diff, first, quits, scene};
use crate::live::blender::Run;
use crate::live::client::Client;
use crate::live::{at, contains, get, is_error, nth, py_eq, py_str, round, truthy, write_json};
use serde_json::{Map, Value, json};

const QUAT: &str = r#"pose.bones["hand.L"].rotation_quaternion"#;
const EULER: &str = r#"pose.bones["hand.L"].rotation_euler"#;
const SMILE: &str = r#"data.shape_keys.key_blocks["Smile"].value"#;

const SETUP_FACE: &str = r#"
_me = D.meshes.new("Face")
_me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
_face = D.objects.new("Face", _me)
C.scene.collection.objects.link(_face)
_face.shape_key_add(name="Basis")
_face.shape_key_add(name="Smile")
"#;

const SETUP_RIG: &str = r#"
_rig = D.objects.new("Rig", D.armatures.new("Rig"))
C.scene.collection.objects.link(_rig)
C.view_layer.objects.active = _rig
bpy.ops.object.mode_set(mode="EDIT")
_b = _rig.data.edit_bones.new("hand.L")
_b.head, _b.tail = (0, 0, 0), (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
C.view_layer.objects.active = D.objects["Cube"]
"#;

// The animation as Blender reads it: per data-block its action, slot and F-curves "path[index]": [[frame, value,
// interpolation]], the timeline, the values at the current frame
const ANIM: &str = r#"
from bpy_extras import anim_utils

def _curves(idb):
    ad = idb.animation_data if idb is not None else None
    if ad is None or ad.action is None:
        return None
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    curves = {}
    for fc in (bag.fcurves if bag is not None else []):
        curves[f"{fc.data_path}[{fc.array_index}]"] = [[round(k.co[0], 3), round(k.co[1], 4), k.interpolation]
                                                      for k in fc.keyframe_points]
    return {"action": ad.action.name, "slot": ad.action_slot.identifier if ad.action_slot else None,
            "curves": curves}

def _anim():
    s = C.scene
    face, cam = D.objects.get("Face"), D.objects["Camera"].data
    return {"timeline": [s.render.fps, round(s.render.fps_base, 4), s.frame_start, s.frame_end],
            "frame": s.frame_current,
            "anim": {"Cube": _curves(D.objects["Cube"]), "Rig": _curves(D.objects.get("Rig")),
                     "Face key": _curves(face.data.shape_keys if face else None), "Camera data": _curves(cam)},
            "actions": sorted(a.name for a in D.actions),
            "values": {"cube": [round(x, 4) for x in D.objects["Cube"].location],
                       "smile": round(face.data.shape_keys.key_blocks["Smile"].value, 4) if face else None,
                       "lens": round(cam.lens, 4), "hide_render": D.objects["Cube"].hide_render},
            "mode": C.mode}
"#;

fn first_call() -> Value {
    json!({"timeline": {"fps": 24, "range": [1, 48], "frame": 10}, "interpolation": "linear",
        "keys": [{"object": "Cube", "path": "location", "frames": [1, 24, 48],
                  "values": [[0, 0, 0], [0, 0, 2], [1, 0, 2]]},
                 {"object": "Cube", "path": "hide_render", "frames": [1, 24], "values": [false, true]},
                 {"object": "Rig", "path": QUAT, "frames": [1, 24], "values": [[1, 0, 0, 0], [0.7071, 0.7071, 0, 0]]},
                 {"object": "Rig", "path": format!("{EULER}[2]"), "frames": [24], "values": [0.5]},
                 {"object": "Face", "path": SMILE, "frames": [1, 24], "values": [0, 1]},
                 {"object": "Camera", "path": "data.lens", "frames": [1], "values": [0.5]}]})
}

/// Linear keys at (frame, value).
fn lin(points: &[(f64, f64)]) -> Value {
    json!(points.iter().map(|(f, v)| json!([f, v, "LINEAR"])).collect::<Vec<_>>())
}

/// What the first call leaves, per data-block: its slot's prefix (the ID type) and its F-curves.
fn want() -> Vec<(&'static str, &'static str, Value)> {
    let mut rig = Map::new();
    for (i, points) in [[(1.0, 1.0), (24.0, 0.7071)], [(1.0, 0.0), (24.0, 0.7071)], [(1.0, 0.0), (24.0, 0.0)],
        [(1.0, 0.0), (24.0, 0.0)]].iter().enumerate()
    {
        rig.insert(format!("{QUAT}[{i}]"), lin(points));
    }
    rig.insert(format!("{EULER}[2]"), lin(&[(24.0, 0.5)]));
    vec![
        ("Cube", "OB", json!({"location[0]": lin(&[(1.0, 0.0), (24.0, 0.0), (48.0, 1.0)]),
            "location[1]": lin(&[(1.0, 0.0), (24.0, 0.0), (48.0, 0.0)]),
            "location[2]": lin(&[(1.0, 0.0), (24.0, 2.0), (48.0, 2.0)]), "hide_render[0]": lin(&[(1.0, 0.0), (24.0, 1.0)])})),
        ("Rig", "OB", Value::Object(rig)),
        ("Face key", "KE", json!({r#"key_blocks["Smile"].value[0]"#: lin(&[(1.0, 0.0), (24.0, 1.0)])})),
        ("Camera data", "CA", json!({"lens[0]": lin(&[(1.0, 1.0)])})),
    ]
}

/// Python's near(): lists item by item, numbers within 1e-3, anything else equal.
fn near(a: &Value, b: &Value) -> bool {
    let number = |v: &Value| match v {
        Value::Bool(x) => Some(f64::from(u8::from(*x))),
        _ => v.as_f64(),
    };
    match (a, b) {
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| near(p, q)),
        (Value::Number(_), Value::Number(_) | Value::Bool(_)) => {
            (number(a).unwrap_or(f64::NAN) - number(b).unwrap_or(f64::NAN)).abs() <= 1e-3
        }
        _ => py_eq(a, b),
    }
}

const COMPARED: [&str; 4] = ["anim", "actions", "timeline", "values"];

/// Two _anim() reads agree on the animation, actions, timeline (current frame left out) and values.
fn same_anim(a: &Value, b: &Value) -> bool {
    COMPARED.iter().all(|k| py_eq(at(a, k), at(b, k)))
}

fn compared(a: &Value) -> Value {
    Value::Object(COMPARED.iter().map(|k| (k.to_string(), at(a, k).clone())).collect())
}

/// `v or {}`
fn or_empty(v: Value) -> Value {
    if truthy(&v) { v } else { json!({}) }
}

fn anim(t: &Tester) -> Value {
    t.py(&format!("{ANIM}\n_anim()"))
}

/// (_anim() now, _anim() after `steps` undos), read in one call before its own undo step.
fn anim_undo(t: &Tester, steps: usize) -> (Value, Value) {
    let v = t.py(&format!("{ANIM}\n_a = _anim()\n{}[_a, _anim()]", "bpy.ops.ed.undo()\n".repeat(steps)));
    (nth(&v, 0).clone(), nth(&v, 1).clone())
}

/// `[row[k] for row in rows]`
fn column(rows: &Value, k: &str) -> Value {
    json!(rows.as_array().into_iter().flatten().map(|r| at(r, k).clone()).collect::<Vec<_>>())
}

fn keyframes(t: &mut Tester, records: &mut Map<String, Value>) {
    t.py(&format!("{SETUP_FACE}{SETUP_RIG}"));
    let a0 = anim(t);
    let d = t.data("set_keyframes", first_call());
    let a1 = anim(t);
    records.insert(t.label.clone(), json!({"start": a0, "first": {"result": d, "blender": a1}}));
    let got: Map<String, Value> = at(&a1, "anim")
        .as_object()
        .into_iter()
        .flatten()
        .map(|(name, c)| {
            let g = if truthy(c) {
                json!([py_str(at(c, "slot")).chars().take(2).collect::<String>(), at(c, "curves")])
            } else {
                Value::Null
            };
            (name.clone(), g)
        })
        .collect();
    let ok = want().iter().all(|(n, slot, curves)| {
        let g = got.get(*n).unwrap_or_else(|| panic!("no {n:?} in {got:?}"));
        truthy(g) && nth(g, 0).as_str() == Some(*slot) && near(nth(g, 1), curves)
    });
    let wanted = Value::Object(want().into_iter().map(|(n, s, c)| (n.to_string(), json!([s, c]))).collect());
    t.check("set_keyframes puts each property's keys on its own data-block's action and slot, linear, at the frames \
        and values asked; the lens at its limit (rule B19)", ok, first(diff(&wanted, &Value::Object(got), ""), 10));
    let values = at(&a1, "values");
    let ok = py_eq(at(&a1, "timeline"), &json!([24, 1.0, 1, 48]))
        && py_eq(at(&a1, "frame"), &json!(10))
        && near(at(values, "cube"), &json!([0, 0, round(2.0 * 9.0 / 23.0, 4)]))
        && near(at(values, "smile"), &json!(round(9.0 / 23.0, 4)));
    t.check("the timeline: 24 fps, frames 1 to 48, at frame 10, the values there (rule B19)", ok,
        json!([at(&a1, "timeline"), at(&a1, "frame"), values]));
    let rows = d.get("keys").cloned().unwrap_or_else(|| json!([]));
    let row = |i: usize| nth(&rows, i);
    let keyed = |i: usize, k: usize| nth(at(row(i), "keyed"), k);
    let ok = rows.as_array().is_some_and(|r| r.len() == 6)
        && py_eq(at(row(0), "keys"), &json!(9))
        && py_eq(at(row(0), "frames"), &json!([1, 48]))
        && py_eq(at(row(0), "unit"), &json!("LENGTH"))
        && near(&column(at(row(0), "keyed"), "after"), &json!([[0, 0, 0], [0, 0, 2], [1, 0, 2]]))
        && py_eq(at(row(1), "keys"), &json!(2))
        && py_eq(&column(at(row(1), "keyed"), "after"), &json!([false, true]))
        && py_eq(at(row(2), "keys"), &json!(8))
        && near(at(keyed(2, 1), "after"), &json!([0.7071, 0.7071, 0, 0]))
        && py_eq(at(row(3), "keys"), &json!(1))
        && near(&get(keyed(3, 0), "after_degrees"), &json!(28.6479))
        && py_eq(at(row(4), "keys"), &json!(2))
        && py_eq(at(row(4), "frames"), &json!([1, 24]))
        && py_eq(&get(keyed(5, 0), "requested"), &json!(0.5))
        && near(at(keyed(5, 0), "after"), &json!(1.0));
    t.check("the result gives per item its keys, frames, unit, the values keyed, degrees for rotations and the value \
        asked when a limit changed it (rule B19)", ok, rows.clone());
    let timeline = d.get("timeline").cloned().unwrap_or_else(|| json!({}));
    let range: Vec<Value> = at(&a0, "timeline").as_array().map(|v| v[2..].to_vec()).unwrap_or_default();
    let ok = py_eq(&get(&timeline, "after"), &json!({"fps": 24, "range": [1, 48], "frame": 10}))
        && py_eq(at(at(&timeline, "before"), "range"), &json!(range));
    t.check("the result gives the timeline before and after (rule B19)", ok, get(&d, "timeline"));
    details(t);
    remove(t, &a1);
    let (a2, back) = anim_undo(t, 4); // the two reads of remove(), the read above, set_keyframes
    if let Some(Value::Object(r)) = records.get_mut(&t.label) {
        r.insert("frame_after_undo".into(), json!([at(&a0, "frame"), at(&a2, "frame"), at(&back, "frame")]));
    }
    t.check("undo takes the first call back: no action, no key, the timeline and values as before (rule B6; the \
        current frame is recorded, not compared)", same_anim(&a0, &back), first(diff(&compared(&a0), &compared(&back), ""), 10));
}

fn details(t: &mut Tester) {
    let out: Map<String, Value> = ["Cube", "Rig", "Face", "Camera"]
        .iter()
        .map(|name| (name.to_string(), t.data("get_object_details", json!({"object": name}))))
        .collect();
    let mut cube = or_empty(get(&out["Cube"], "animation"));
    let mut rig = or_empty(get(&out["Rig"], "animation"));
    let face = or_empty(get(&get(&out["Face"], "mesh"), "shape_keys_animation"));
    let cam = or_empty(get(&get(&out["Camera"], "camera"), "animation"));
    // rule S20: a total equal to the curves listed is left out
    for a in [&mut cube, &mut rig] {
        if a.get("curves_total").is_none() {
            let n = get(a, "curves").as_array().map_or(0, Vec::len);
            a["curves_total"] = json!(n);
        }
    }
    let ok = py_eq(&get(&cube, "keys"), &json!(11))
        && py_eq(&get(&cube, "frames"), &json!([1, 48]))
        && py_eq(&cube["curves_total"], &json!(4))
        && py_eq(&get(&cube, "drivers"), &json!(0))
        && truthy(&get(&cube, "action"))
        && py_eq(&get(&rig, "keys"), &json!(9))
        && py_eq(&rig["curves_total"], &json!(5))
        && py_eq(&get(&face, "keys"), &json!(2))
        && py_eq(&get(&face, "frames"), &json!([1, 24]))
        && py_eq(&get(&cam, "keys"), &json!(1))
        && py_eq(&get(&cam, "frames"), &json!([1, 1]));
    t.check("get_object_details reports the animation: the object's (bones included), the shape keys' and the camera \
        data's action, keys and frames (rule B3)", ok, json!({"Cube": cube, "Rig": rig, "Face": face, "Camera": cam}));
}

/// The first row of a result's keys (`(d.get("keys") or [{}])[0]`).
fn first_row(d: &Value) -> Value {
    get(d, "keys").as_array().and_then(|r| r.first().cloned()).unwrap_or_else(|| json!({}))
}

fn remove(t: &mut Tester, a1: &Value) {
    let d = t.data("set_keyframes", json!({"keys": [{"object": "Cube", "path": "location", "remove": [20, 48]}]}));
    let (a2, back) = anim_undo(t, 1);
    let row = first_row(&d);
    let cube = get(&or_empty(at(at(&a2, "anim"), "Cube").clone()), "curves");
    let cube = if cube.is_null() { json!({}) } else { cube };
    let ok = py_eq(&get(&row, "removed"), &json!(6))
        && py_eq(&get(&row, "keys"), &json!(3))
        && py_eq(&get(&row, "frames"), &json!([1, 1]))
        && (0..3).all(|i| near(&get(&cube, &format!("location[{i}]")), &lin(&[(1.0, 0.0)])))
        && py_eq(&get(&cube, "hide_render[0]"), at(at(at(at(a1, "anim"), "Cube"), "curves"), "hide_render[0]"));
    t.check("remove [20, 48] deletes the location keys at frames 24 and 48 (rule B19)", ok,
        json!({"result": row, "blender": cube}));
    t.check("one undo puts them back (rule B6)", same_anim(a1, &back), first(diff(at(a1, "anim"), at(&back, "anim"), ""), 6));
    let d = t.data("set_keyframes", json!({"keys": [{"object": "Face", "path": SMILE, "remove": [0, 100]}]}));
    let (a3, back) = anim_undo(t, 1);
    let row = first_row(&d);
    let face = at(at(&a3, "anim"), "Face key").clone();
    let ok = py_eq(&get(&row, "removed"), &json!(2))
        && py_eq(&get(&row, "keys"), &json!(0))
        && row.get("frames").is_none()
        && truthy(&face)
        && py_eq(at(&face, "curves"), &json!({}));
    t.check("remove over every key deletes the shape key's F-curve too, keeping its action (rule B19)", ok,
        json!({"result": row, "blender": face}));
    t.check("one undo puts the F-curve back (rule B6)", same_anim(a1, &back),
        first(diff(at(a1, "anim"), at(&back, "anim"), ""), 6));
}

fn failures(t: &mut Tester) {
    let enums = t.py("[p.identifier for p in D.objects['Cube'].bl_rna.properties if p.type == 'ENUM' and \
        p.is_animatable and not p.is_readonly and not p.is_enum_flag]");
    let s_before = anim(t);
    t.data("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}));
    let s1 = anim(t);
    let some = enums.as_array().and_then(|e| e.first().cloned()).unwrap_or_else(|| json!("display_type"));
    let bad = json!({"timeline": {"fps": 12, "range": [1, 5], "frame": 3},
        "keys": [{"object": "Cube", "path": "location", "frames": [1, 24], "values": [[0, 0, 0], [0, 0, 3]]},
                 {"object": "Face", "path": SMILE, "frames": [1], "values": [1]},
                 {"object": "Cube", "path": some, "frames": [1], "values": ["NOPE"]}]});
    let failed = t.refused("set_keyframes", bad, &["NOPE"]);
    let s2 = anim(t);
    let back = t.py(&format!("{ANIM}\n{}_anim()", "bpy.ops.ed.undo()\n".repeat(3)));
    let first_enum: Vec<Value> = enums.as_array().into_iter().flatten().take(1).cloned().collect();
    let ok = truthy(&enums) && failed.0 && same_anim(&s1, &s2) && py_eq(at(&s2, "frame"), at(&s1, "frame"));
    t.check("a call that fails part-way (an enum value Blender refuses, after keys and the timeline went in) puts the \
        keys, F-curves, new actions, values and timeline back (rule B19)", ok,
        json!({"enum": first_enum, "error": failed.1, "diff": first(diff(&s1, &s2, ""), 8)}));
    t.check("it leaves no undo step: three undos reach the state before set_properties (rule B6)",
        same_anim(&s_before, &back), json!(diff(at(&s_before, "values"), at(&back, "values"), "")));
    let now = anim(t);
    let cases = [
        (json!({"keys": [{"object": "Cube", "path": "parent", "frames": [1], "values": ["Camera"]}]}), "cannot be keyed"),
        (json!({"keys": [{"object": "Cube", "path": "hide", "frames": [1], "values": [true]}]}), "cannot be keyed"),
        (json!({"keys": [{"object": "Cube", "path": "location", "frames": [1, 1], "values": [[0, 0, 0], [0, 0, 1]]}]}),
            "given twice"),
        (json!({"keys": [{"object": "Cube", "path": "location", "frames": [1], "values": [[0, 0, 0]]},
            {"object": "Cube", "path": "location[0]", "frames": [2], "values": [1]}]}), "the same property as keys[0]"),
        (json!({"keys": [{"object": "Cube", "path": "location", "frames": [1], "values": [[0, 0]]}]}), "list of 3"),
        (json!({"keys": [{"object": "Cube", "path": "location", "remove": [5, 2]}]}), "remove takes"),
        (json!({"timeline": {"fps": 24, "range": [9, 3]}}), "timeline.range"),
        (json!({"timeline": {"fps": 24}, "keys": [{"object": "No Such", "path": "location", "remove": [0, 1]}]}),
            "no object named"),
    ];
    let results: Vec<(bool, String)> = cases.into_iter().map(|(a, w)| t.refused("set_keyframes", a, &[w])).collect();
    let after = anim(t);
    let failed: Vec<&String> = results.iter().filter(|(ok, _)| !ok).map(|(_, t)| t).take(4).collect();
    let ok = results.iter().all(|(ok, _)| *ok) && same_anim(&now, &after) && py_eq(at(&now, "frame"), at(&after, "frame"));
    t.check("set_keyframes refuses parent and hide, a frame twice, a property twice, wrong lengths, reversed ranges \
        and unknown objects; nothing changes (rules B19, B6)", ok, json!(failed));
}

fn modes(t: &mut Tester) {
    let mode = t.py("C.view_layer.objects.active = D.objects['Rig']\nbpy.ops.object.mode_set(mode='POSE')\nC.mode");
    let r = t.tool("set_keyframes", json!({"keys": [{"object": "Rig", "path": r#"pose.bones["hand.L"].location"#,
        "frames": [5], "values": [[0, 0.5, 0]]}]}));
    let got = anim(t);
    let curves = or_empty(get(&or_empty(at(at(&got, "anim"), "Rig").clone()), "curves"));
    let curve = get(&curves, r#"pose.bones["hand.L"].location[1]"#);
    let ok = mode.as_str() == Some("POSE")
        && !is_error(&r)
        && at(&got, "mode").as_str() == Some("POSE")
        && near(&curve, &json!([[5.0, 0.5, "BEZIER"]]));
    t.check("in Pose Mode set_keyframes keys a bone, Bezier without interpolation given (rule B19)", ok,
        json!([mode, curve]));
    let mode2 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.view_layer.objects.active = D.objects['Cube']\n\
        bpy.ops.object.mode_set(mode='EDIT')\nC.mode");
    let refused = t.refused_with("set_keyframes", json!({"keys": [{"object": "Cube", "path": "location", "frames": [1],
        "values": [[0, 0, 0]]}]}), &["Object or Pose Mode"], "failed");
    let mode3 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
    let ok = mode2.as_str() == Some("EDIT_MESH") && refused.0 && mode3.as_str() == Some("OBJECT");
    t.check("in Edit Mode set_keyframes refuses with a clear reason (rule B19)", ok,
        json!([mode2, [refused.0, refused.1], mode3]));
}

fn background_keys(t: &mut Tester) {
    t.py(SETUP_FACE);
    let d = t.data("set_keyframes", json!({"timeline": {"fps": 25, "range": [0, 50], "frame": 25},
        "interpolation": "constant",
        "keys": [{"object": "Cube", "path": "location", "frames": [0, 50], "values": [[0, 0, 0], [0, 0, 5]]},
                 {"object": "Face", "path": SMILE, "frames": [0, 50], "values": [0, 1]}]}));
    let a = anim(t);
    let cube = get(&or_empty(at(at(&a, "anim"), "Cube").clone()), "curves");
    let values = at(&a, "values");
    let keys: Vec<Value> = get(&d, "keys").as_array().into_iter().flatten().map(|r| get(r, "keys")).collect();
    let ok = py_eq(at(&a, "timeline"), &json!([25, 1.0, 0, 50]))
        && py_eq(at(&a, "frame"), &json!(25))
        && near(&get(&cube, "location[2]"), &json!([[0.0, 0.0, "CONSTANT"], [50.0, 5.0, "CONSTANT"]]))
        && near(nth(at(values, "cube"), 2), &json!(0))
        && near(at(values, "smile"), &json!(0))
        && py_eq(&json!(keys), &json!([6, 2]));
    t.check("without a window set_keyframes keys and sets the timeline; constant keys hold their value (rule B19)", ok,
        json!([a, d]));
}

fn window_run(run: &mut Run, version: &str, records: &mut Map<String, Value>) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", "accept_item13");
    let listed = client.call("tools/list", json!({}), 90.0);
    let names: Vec<Value> =
        at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect();
    let keyed = contains(&json!(names), &json!("set_keyframes"));
    run.check(&format!("{label}: tools/list gives the Blender tools, set_keyframes among them (rule S9)"),
        names == tool_names() && keyed, json!(names));
    if !allow_python(run, &inst, &label) {
        client.close();
        return;
    }
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("keyframes", |t| keyframes(t, records));
    t.group("failed calls", failures);
    t.group("modes", modes);
    quits(run, &inst, &label);
    client.close();
}

fn background_phase(run: &mut Run, version: &str) {
    let root = run.dir.join("mailbox-background");
    let extra = ["--command", "dbmcp", "--max-seconds", "45", "--allow-python"];
    let inst = run.launch(version, &format!("background-{version}"), &root, true, &extra, 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let client = Client::new(&root, &run.dir.join("server-background.txt"), "blender", "accept_item13");
    let label = format!("background Blender {}", py_str(at(&truth, "version")));
    Tester::new(run, &client, &inst, &label).group("background", background_keys);
    client.close();
    let code = inst.proc.wait(90.0);
    run.check(&format!("background Blender {version} stops after --max-seconds and removes its presence (rule B1)"),
        code == Some(0) && inst.presence().is_none(), json!(exit(code)));
}

pub fn main(args: Vec<String>) -> u8 {
    let (only, versions) = match blender_options(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut records = Map::new();
    let mut run = Run::new("item13", &scene());
    let code = run.guarded(true, |run| {
        if only.iter().any(|o| o == "window") {
            for v in &versions {
                window_run(run, v, &mut records); // one at a time
            }
        }
        if only.iter().any(|o| o == "background") {
            background_phase(run, versions.last().expect("a version"));
        }
    });
    write_json(&run.dir.join("record.json"), &Value::Object(records));
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn near_is_pythons() {
        assert!(near(&json!([[1.0, 0.70705, "LINEAR"]]), &json!([[1, 0.7071, "LINEAR"]])));
        assert!(!near(&json!([1.0]), &json!([1.0, 2.0])));
        assert!(near(&json!(1.0), &json!(true)) && !near(&json!(true), &json!(1.0005)));
        assert!(!near(&Value::Null, &json!(28.6479)));
        // dicts compare exactly, as Python's ==
        assert!(!near(&json!({"a": [1.0005]}), &json!({"a": [1.0]})) && near(&json!({"a": [1.0]}), &json!({"a": [1]})));
        assert_eq!(round(2.0 * 9.0 / 23.0, 4), 0.7826);
    }

    #[test]
    fn what_the_first_call_leaves() {
        let w = want();
        assert_eq!(w.iter().map(|(n, s, _)| (*n, *s)).collect::<Vec<_>>(),
            [("Cube", "OB"), ("Rig", "OB"), ("Face key", "KE"), ("Camera data", "CA")]);
        let rig = w[1].2.as_object().unwrap();
        assert_eq!(rig.len(), 5);
        assert_eq!(rig[&format!("{QUAT}[0]")], json!([[1.0, 1.0, "LINEAR"], [24.0, 0.7071, "LINEAR"]]));
    }
}
