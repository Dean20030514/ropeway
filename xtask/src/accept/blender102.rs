// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Acceptance of root plan item 102: rule B23 (a figure's sliders through get_object_details, set_properties and
//! set_keyframes) and rule B13's update_figure, through the server.
//!
//! `cargo xtask accept blender 102 [--versions 5.2,5.3] [--package <folder>]`
//!
//! Each version in turn with a window, as crate::accept::blender5 starts it. The package is Genesis 9 with its Pose
//! Controls (default: `pkg-static` of the newest Anim run, 398 sliders). "Mouth Smile" is looked up by the word
//! "smile" on the mesh, set to 0.8 and keyed; what Blender evaluates and renders of the head is compared between the
//! call and the keys. After every refusal the armature's properties, its action and the evaluated mesh are what they
//! were, and one undo takes each call back. Then the scene is emptied and `pkg-v0` of the newest Shape212 run (the
//! same Genesis 9 in two shapes, `pkg-v1` the other) is imported and updated.
//!
//! Writes work/blender-runs/item102-<time>/check.json, record.json and the renders.

use super::blender5::{Step, T5, newest, options, scene, window_run, write_record};
use super::scene::{Tester, allow_python, path_text};
use crate::live::blender::Run;
use crate::live::{at, data_of, get, is_error, nth, py_eq, text_of};
use serde_json::{Map, Value, json};
use std::path::PathBuf;

const MESH: &str = "Genesis 9 Mesh";
const ARMATURE: &str = "Genesis 9";
const LABEL: &str = "Mouth Smile";

/// What the refusals must leave: the armature's numbers, its keys, and the mesh as Blender evaluates it.
const STATE: &str = r#"
import hashlib
import numpy as np
from bpy_extras import anim_utils

def _shape(name="Genesis 9 Mesh"):
    me = D.objects[name].evaluated_get(C.evaluated_depsgraph_get()).data
    a = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", a)
    return a

def _sliders():
    rig = D.objects["Genesis 9"]
    ad = rig.animation_data
    action = ad.action if ad else None
    bag = anim_utils.action_get_channelbag_for_slot(action, ad.action_slot) if action else None
    values = sorted((k, rig[k]) for k in rig.keys() if isinstance(rig[k], (int, float)))
    return {"values": hashlib.sha1(repr(values).encode()).hexdigest(), "action": action.name if action else None,
            "keys": {fc.data_path: [[round(k.co[0]), round(k.co[1], 4)] for k in fc.keyframe_points]
                     for fc in (bag.fcurves if bag else [])},
            "frame": C.scene.frame_current, "objects": len(D.objects),
            "shape": hashlib.sha1(_shape().round(6).tobytes()).hexdigest()}
"#;

/// A camera and a light in front of the face, whichever way the figure's pose turns it.
const STUDIO: &str = r#"
from mathutils import Matrix, Vector
rig = D.objects["Genesis 9"]
_b = rig.pose.bones["head"]
_turn = (rig.matrix_world @ _b.matrix @ _b.bone.matrix_local.inverted()).to_3x3().normalized()  # the face looks to -Y
_x, _up, _back = _turn @ Vector((1, 0, 0)), _turn @ Vector((0, 0, 1)), _turn @ Vector((0, -1, 0))
_to_world = Matrix((_x, _up, _back)).transposed()  # a camera's axes: right, up, back from what it sees
mouth = rig.matrix_world @ _b.head + _up * 0.05
cam = D.objects.new("Portrait", D.cameras.new("Portrait"))
cam.data.lens = 85
cam.location = mouth + _back * 0.8
for o in C.scene.objects:  # what the scene script had there
    if o != rig and o.parent != rig:
        o.hide_render = True
cam.rotation_euler = _to_world.to_euler()
sun = D.objects.new("Portrait Sun", D.lights.new("Portrait Sun", "SUN"))
sun.data.energy = 3
sun.rotation_euler = (_to_world @ Matrix.Rotation(-0.5, 3, "X")).to_euler()
for o in (cam, sun):
    C.scene.collection.objects.link(o)
C.scene.camera = cam
C.scene.frame_set(1)
[round(x, 3) for x in mouth]
"#;

fn pictures(a: &str, b: &str) -> String {
    format!(r#"
import numpy as np
def _pixels(path):
    img = D.images.load(path)
    a = np.array(img.pixels[:]).reshape(-1, 4)[:, :3]
    D.images.remove(img)
    return a
_a, _b = _pixels({a:?}), _pixels({b:?})
_d = np.abs(_a - _b).max(axis=1)
[float((_d > 0.05).mean()), float(_d.max()), float(_a.std())]
"#)
}

fn state(t: &T5) -> Value {
    t.py(&format!("{STATE}\n_sliders()"))
}

/// (the state now, the state one undo step back), read in one call before its own undo step.
fn undone(t: &T5) -> (Value, Value) {
    let v = t.py(&format!("{STATE}\n_a = _sliders()\nbpy.ops.ed.undo()\n[_a, _sliders()]"));
    (nth(&v, 0).clone(), nth(&v, 1).clone())
}

fn render(t: &T5, name: &str) -> String {
    let path = t.t.inst.folder.join(format!("{name}.png"));
    let file = path_text(&path).replace('\\', "/");
    t.data("render_image", json!({"file": file, "engine": "eevee", "width": 512, "height": 512, "samples": 16}), 240.0);
    file
}

fn compare(t: &T5, a: &str, b: &str) -> Vec<f64> {
    t.py(&pictures(a, b)).as_array().into_iter().flatten().filter_map(Value::as_f64).collect()
}

fn found(t: &T5, object: &str, words: &str) -> Value {
    t.data("get_object_details", json!({"object": object, "sliders": words}), 60.0)
}

fn sliders(t: &mut T5) {
    let d = t.data("import_daz_package", json!({"manifest": path_text(&t.manifest()), "apply_daz_pose": false,
        "set_world": false, "set_camera": false}), 300.0);
    let whole = t.data("get_object_details", json!({"object": MESH, "max_items": 5}), 60.0);
    let groups = found(t, MESH, "");
    let smiles = found(t, MESH, "smile");
    t.keep(" found", json!({"sliders": get(&d, "sliders"), "groups": groups, "smile": smiles,
        "characters": [groups.to_string().len(), smiles.to_string().len()]}));
    let rows = at(&smiles, "sliders").as_array().cloned().unwrap_or_default();
    let smile = rows.iter().find(|r| at(r, "label").as_str() == Some(LABEL)).cloned().unwrap_or(Value::Null);
    let in_groups: i64 = at(&groups, "groups").as_array().into_iter().flatten().filter_map(|g| at(g, "sliders").as_i64()).sum();
    let path = get(&smile, "path").as_str().unwrap_or_default().to_string();
    t.check("get_object_details finds the sliders with \"smile\" on the mesh, with path, value and range; an empty text \
             lists the groups, together as many as the details count (rule B23)",
        path.starts_with("[\"") && get(&smile, "value").as_f64().is_some() && get(&smile, "max").as_f64() == Some(1.0)
            && get(&smiles, "armature").as_str() == Some(ARMATURE) && Some(in_groups) == get(&whole, "sliders_total").as_i64()
            && in_groups > 300,
        json!({"smile": smile, "rows": rows.len(), "sliders": in_groups}));
    assert!(!path.is_empty(), "no slider labelled {LABEL}");

    t.py(STUDIO);
    let before = state(t);
    let rest = render(t, "rest");
    let r = t.data("set_properties", json!({"changes": [{"object": MESH, "path": path, "value": 0.8}]}), 60.0);
    let moved = t.py(&format!("{STATE}\n_a = _shape()\n_r = D.objects['{ARMATURE}']\n_v = _r[{path_name}]\n\
        _r[{path_name}] = 0.0\n_r.update_tag()\n_b = _shape()\n_r[{path_name}] = _v\n_r.update_tag()\n_shape()\n\
        float(np.abs(_a - _b).max() * 100)", path_name = &path[1..path.len() - 1]));
    let smiling = render(t, "smile");
    let (set, seen) = (nth(at(&r, "changes"), 0).clone(), compare(t, &rest, &smiling));
    t.keep(" set", json!({"result": set, "moved_cm": moved, "pictures": seen}));
    t.check("set_properties puts the slider at 0.8 on the armature: the mouth moves and the render shows it (rule B23)",
        get(&set, "object").as_str() == Some(ARMATURE) && get(&set, "after").as_f64() == Some(0.8)
            && moved.as_f64().is_some_and(|cm| cm > 0.3) && seen[0] > 0.01 && seen[2] > 0.05,
        json!({"result": set, "moved_cm": moved, "pictures": seen}));

    // two steps of the checks' own Python (the measuring and the comparing) came after the call's; renders make none
    let back = t.py(&format!("{STATE}\n{}_sliders()", "bpy.ops.ed.undo()\n".repeat(3)));
    t.check("undoing it puts the slider and the shape back (rule B6)", py_eq(&before, &back),
        json!([before, back]));

    let start = state(t);
    let k = t.data("set_keyframes", json!({"keys": [{"object": MESH, "path": path, "frames": [1, 25], "values": [0, 0.8]}],
        "interpolation": "linear", "timeline": {"range": [1, 25], "frame": 25}}), 60.0);
    let (keyed, back) = undone(t);
    t.check("set_keyframes keys the slider at frames 1 and 25 (rules B19 and B23), and one undo takes it back (rule B6)",
        py_eq(&at(&keyed, "keys")[&path], &json!([[1, 0.0], [25, 0.8]])) && py_eq(&start, &back),
        json!({"result": k, "keyed": at(&keyed, "keys"), "start": start, "back": back}));
    t.data("set_keyframes", json!({"keys": [{"object": ARMATURE, "path": path, "frames": [1, 25], "values": [0, 0.8]}],
        "interpolation": "linear", "timeline": {"range": [1, 25], "frame": 25}}), 60.0);
    let last = render(t, "frame-25");
    t.data("set_keyframes", json!({"timeline": {"frame": 1}}), 60.0);
    let first = render(t, "frame-1");
    let (as_set, as_rest, apart) = (compare(t, &smiling, &last), compare(t, &rest, &first), compare(t, &first, &last));
    t.keep(" keyed", json!({"result": k, "as_set": as_set, "as_rest": as_rest, "apart": apart}));
    t.check("the render at frame 25 is the one with the slider at 0.8, at frame 1 the one before (rule B23)",
        as_set[0] < 0.0005 && as_rest[0] < 0.0005 && apart[0] > 0.01, json!([as_set, as_rest, apart]));
    let r = t.data("set_properties", json!({"changes": [{"object": ARMATURE, "path": path, "value": 0.3}]}), 60.0);
    let note = get(nth(at(&r, "changes"), 0), "note");
    t.check("setting an animated slider says that the animation takes it back (rule B23)",
        note.as_str().is_some_and(|n| n.contains("it is animated")), note);
    refusals(t, &path);
}

fn refusals(t: &mut T5, path: &str) {
    let before = state(t);
    let set = |object: &str, path: &str, value: Value| {
        ("set_properties", json!({"changes": [{"object": object, "path": path, "value": value}]}))
    };
    let key = |value: Value| {
        ("set_keyframes", json!({"keys": [{"object": ARMATURE, "path": path, "frames": [2, 3], "values": [0.1, value]}]}))
    };
    let cases = [
        (set(ARMATURE, path, json!(3)), "goes from"),
        (set(ARMATURE, path, json!("wide")), "takes a number"),
        (set(MESH, "[\"Mouth Smlie\"]", json!(0.5)), "similar: "),
        (set(ARMATURE, "[\"dbb_id\"]", json!(0.5)), "has no slider"),
        (set("Portrait", path, json!(0.5)), "'Portrait' has none"),
        (set(ARMATURE, "[\"jawOpen\"]", json!(1.5)), "goes from 0 to 1"),
        (key(json!(3)), "keys[0].values[1]"),
        (("get_object_details", json!({"object": "Portrait", "sliders": "smile"})), "has no sliders"),
    ];
    let mut said = Vec::new();
    for ((tool, arguments), words) in cases {
        let (ok, text) = t.refused(tool, arguments, &[words], "invalid_arguments");
        said.push(json!([ok && py_eq(&before, &state(t)), text]));
    }
    let ok = said.iter().all(|r| nth(r, 0) == &json!(true));
    t.keep(" refused", json!(said));
    t.check("each refusal leaves the sliders, the keys and the shape as they were (rule B23)", ok, json!(said));
}

fn update(t: &mut T5) {
    let Some((old, new)) = shapes() else {
        t.check("the two shapes of Genesis 9 are there", false, json!("no Shape212 run in work/daz-runs"));
        return;
    };
    t.py("D.batch_remove(list(D.objects))\nD.orphans_purge(do_recursive=True)\nlen(D.objects)");
    t.data("import_daz_package", json!({"manifest": path_text(&old)}), 300.0);
    let rest = format!("{STATE}\n_s = _sliders()\n_s['rest'] = hashlib.sha1(np.array([v.co for v in \
        D.objects['{MESH}'].data.vertices]).tobytes()).hexdigest()\n_s");
    let before = t.py(&rest);
    let r = t.tool("import_daz_package", json!({"manifest": path_text(&new), "update_figure": true}), 300.0);
    assert!(!is_error(&r), "update_figure: {}", text_of(&r));
    let d = data_of(&r);
    let v = t.py(&format!("{rest}\n_a = _s\nbpy.ops.ed.undo()\n{rest}\n[_a, _s]"));
    let (after, back) = (nth(&v, 0).clone(), nth(&v, 1).clone());
    t.keep(" update", json!({"update": get(&d, "update"), "updated": get(&d, "updated"), "warnings": get(&d, "warnings")}));
    t.check("update_figure gives the Genesis 9 in the scene the package's shape, adds no object (rule B13), and one undo \
             takes it back (rule B6)",
        get(&d, "update").as_str() == Some("shape") && py_eq(at(&before, "objects"), at(&after, "objects"))
            && !py_eq(at(&before, "rest"), at(&after, "rest")) && py_eq(&before, &back),
        json!({"update": get(&d, "update"), "before": before, "after": after, "back": back}));
}

fn shapes() -> Option<(PathBuf, PathBuf)> {
    Some((newest("Shape212", "pkg-v0")?, newest("Shape212", "pkg-v1")?))
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no package: give --package <folder> of a Genesis 9 sent with its Pose Controls";
    let opts = match options(args, newest("Anim", "pkg-static"), no_package) {
        Ok(o) => o,
        Err(code) => return code,
    };
    let mut run = Run::new("item102", &scene());
    let mut record = Map::new();
    record.insert("package".into(), json!(path_text(&opts.package)));
    println!("package: {}", opts.package.display());
    let code = run.guarded(true, |run| {
        for v in &opts.versions {
            window_run(run, &mut record, v, "accept_item102", |run, client, inst, label, record| {
                if !allow_python(run, inst, label) {
                    return false;
                }
                let mut t = T5::new(Tester::new(run, client, inst, label), &opts, record);
                let steps: [(&str, Step); 2] = [("sliders", sliders), ("update", update)];
                for (name, f) in steps {
                    t.group(name, f);
                }
                true
            });
        }
    });
    write_record(&run, record);
    code
}
