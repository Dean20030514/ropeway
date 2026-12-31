// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 5b acceptance, Blender side (spec/SERVER.md rule B14, with S9).
//!
//! `cargo xtask accept blender 5b [--package <folder>] [--versions 5.2,5.3]`
//!
//! Blenders as crate::accept::blender5 starts them. The package that export_to_blender wrote in the newest Daz run of
//! `cargo xtask accept daz 5a` (<run>/pkg-mcp), or --package, is copied into this run's folder first, so the default
//! to-daz folders land there. Through the server, on Genesis 9 imported with import_daz_package, each Blender sends
//! three packages into its own temporary Daz content directory (<blender>/content, never mapped anywhere):
//!   clothing: a tube made around the torso at rest, sent with `figure` (Daz fits it with the Transfer Utility); with
//!       plan item 31's options it is sent twice more, not saved (smoothing off; its own face group, a content type
//!       and 4 smoothing iterations), and options out of range are refused;
//!   figure: a shape key (value 0.7) and a pose, sent as a morph and a pose preset; sent again, the files that exist
//!       are refused and nothing is written, and with replace they are overwritten;
//!   bake: a bump sculpted on a Multires level, sent as a displacement map.
//! In between export_to_daz is called twice with nothing named, from Sculpt Mode, as "send my changes back" does (root
//! plan item 148): it saves where Blender's preferences say, which this run points at its own content directory first.
//! Each is compared with what the transfer's own plan_export or plan_clothing builds for the same call: the same
//! files with the same data, apart from the package folder and time stamps. Refusals (paths, folders, options,
//! objects, shape keys, what the transfer refuses, Edit Mode) write nothing; no export
//! changes the scene (objects, modifiers and their levels, shape key values, the pose, data-block counts) or adds an
//! undo step. Writes work/blender-runs/item5b-<time>/check.json, record.json and handoff.json (the packages of the
//! last version, for `cargo xtask accept daz 5b`).

use super::blender5::{
    EXTENSION, Options, STATE, T5, busy_seen, catalog_order, copy_tree, listed, literal, newest, options, presence, scene,
    window_run, write_record,
};
use super::scene::{Tester, allow_python, diff, first, path_text, refusals};
use crate::live::blender::Run;
use crate::live::{at, clip, data_of, get, is_error, nth, py_eq, py_str, text_of, truthy, write_json};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

pub const MESH: &str = "Genesis 9 Mesh"; // as import_daz_package names Genesis 9 (item 5a's record)
pub const ARMATURE: &str = "Genesis 9";
pub(super) const KEY: &str = "McBelly";
pub(super) const KEY_VALUE: f64 = 0.7;
const POSE_NAME: &str = "McPose";
const TOP: &str = "McTop";
const MAP_SIZE: u32 = 512;
// plan item 31: the clothing options (Ferry 0.4.0) and what each package's clothing asset must then hold
const OPTION_FIELDS: [&str; 3] = ["smoothing", "face_groups", "content_type"];
const SHIRT: &str = "Follower/Wardrobe/Shirt";

fn smoothing(iterations: u32) -> Value {
    json!({"type": "base_shape_matching", "iterations": iterations, "collide": true, "collision_iterations": 3})
}

fn defaults() -> Value {
    json!({"smoothing": smoothing(2), "face_groups": "figure", "content_type": "Follower/Wardrobe"})
}

/// A clothing option case: its name, the options, them as the Python driver's json.dumps wrote them into the check's
/// name, what the asset must then hold, and that as plan_clothing's keyword arguments.
struct OptionCase {
    name: &'static str,
    options: Value,
    dumped: &'static str,
    expect: Value,
    keywords: &'static str,
}

fn option_cases() -> [OptionCase; 2] {
    [
        OptionCase {
            name: "clothing_plain",
            options: json!({"smoothing": false}),
            dumped: r#"{"smoothing": false}"#,
            expect: json!({"smoothing": null, "face_groups": "figure", "content_type": "Follower/Wardrobe"}),
            keywords: "smoothing=None, face_groups='figure', content_type='Follower/Wardrobe'",
        },
        OptionCase {
            name: "clothing_groups",
            options: json!({"face_groups": "blender", "content_type": SHIRT, "smoothing": {"iterations": 4}}),
            dumped: r#"{"face_groups": "blender", "content_type": "Follower/Wardrobe/Shirt", "smoothing": {"iterations": 4}}"#,
            expect: json!({"smoothing": smoothing(4), "face_groups": "blender", "content_type": SHIRT}),
            keywords: "smoothing={'type': 'base_shape_matching', 'iterations': 4, 'collide': True, \
                       'collision_iterations': 3}, face_groups='blender', content_type='Follower/Wardrobe/Shirt'",
        },
    ]
}

/// The names every call's code starts with.
pub fn constants() -> String {
    format!(
        "_MESH, _ARM, _KEY, _KEY_VALUE, _TOP, _EXTENSION = {}, {}, {}, {KEY_VALUE:?}, {}, {}\n",
        json!(MESH), json!(ARMATURE), json!(KEY), json!(TOP), json!(EXTENSION)
    )
}

// What an export must leave as it was, on top of item 5a's state: modifiers and their levels, shape key values, the
// pose and where each object is.
const STATE5B: &str = r#"
def _state5b():
    out = _state()
    for o in C.scene.objects:
        row = out["objects"][o.name]
        row["mods"] = [[m.name, m.type, m.show_viewport] + [getattr(m, a, None) for a in
                       ("levels", "sculpt_levels", "render_levels", "total_levels")] for m in o.modifiers]
        row["matrix"] = [round(x, 6) for r in o.matrix_world for x in r]
        # exact values; + 0.0 turns -0.0 into 0.0 (the exporter's bake leaves -0.0 where 0.0 was: equal values)
        if o.type == "MESH" and o.data.shape_keys:
            row["key_values"] = _digest([f"{k.name}={k.value + 0.0!r}" for k in o.data.shape_keys.key_blocks])
        if o.type == "ARMATURE":  # every bone's own channels
            chans = [(p.name, [v + 0.0 for v in (*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale)])
                     for p in o.pose.bones]
            row["pose"] = _digest([f"{n}={v!r}" for n, v in chans])
            row["pose_position"] = o.data.pose_position
    return out

# The values behind those digests stay in Blender (a result is cut at 40,000 characters): _keep() before a call,
# _changes() after it lists what differs.
def _values():
    out = {}
    for o in C.scene.objects:
        if o.type == "MESH" and o.data.shape_keys:
            out.update({f"{o.name}/{k.name}": k.value for k in o.data.shape_keys.key_blocks})
        if o.type == "ARMATURE":
            out.update({f"{o.name}:{p.name}": [*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale]
                        for p in o.pose.bones})
    return out

def _keep():
    bpy.app.driver_namespace["dbmcp_test_values"] = _values()

def _changes():
    a, b = bpy.app.driver_namespace.get("dbmcp_test_values", {}), _values()
    return [[k, a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)][:15]
"#;

/// Item 5a's state with this item's additions.
pub fn state5b() -> String {
    format!("{STATE}{STATE5B}")
}

// The package names the content directories of the Daz that wrote it, the user's: nothing of this run may go there.
const OWN_FOLDER: &str = r#"
_prefs = C.preferences.addons[_EXTENSION].preferences
_prefs.content_dir = _content
for _o in D.objects:
    if "dbb_content_dirs" in _o:
        _o["dbb_content_dirs"] = "[]"
{"content_dir": _prefs.content_dir}
"#;

const NEW_KEY: &str = "McNew";

// A new shape key, a file of its name from somebody else beside the morph sent before, and the user in Sculpt Mode.
const CHANGE_SOMETHING: &str = r#"
import glob, os
_fig = D.objects[_MESH]
_kb = _fig.shape_key_add(name="McNew", from_mix=False)
for _i in range(100):
    _kb.data[_i].co.x += 0.01
_kb.value = 0.5
_ours = glob.glob(os.path.join(_content, "data", "**", _KEY + ".dsf"), recursive=True)
_theirs = os.path.join(os.path.dirname(_ours[0]), "McNew.dsf")
with open(_theirs, "wb") as _f:
    _f.write(b"somebody else's")
for _o in C.selected_objects:
    _o.select_set(False)
_fig.select_set(True)
C.view_layer.objects.active = _fig
bpy.ops.object.mode_set(mode="SCULPT")
{"theirs": _theirs, "ours": len(_ours), "mode": C.mode, "keys": [k.name for k in _fig.data.shape_keys.key_blocks][-2:]}
"#;

const PUT_BACK: &str = r#"
_mode = C.mode
bpy.ops.object.mode_set(mode="OBJECT")
_fig = D.objects[_MESH]
_keys = [k.name for k in _fig.data.shape_keys.key_blocks][-2:]
_fig.shape_key_remove(_fig.data.shape_keys.key_blocks["McNew"])
{"mode": _mode, "keys": _keys}
"#;

// A tube around the torso at rest, 0.8 cm off the body (after tests/blender/make_clothing_g9.py)
const MAKE_TOP: &str = r#"
import math, re
_fig = D.objects[_MESH]
_torso = re.compile(r"^(hip|pelvis|abdomen\w*|spine\w*|chest\w*|[lr]_pectoral\w*|[lr]_shoulder\w*)$")
_names = {g.index: g.name for g in _fig.vertex_groups}
_pts = [v.co.copy() for v in _fig.data.vertices
        if v.groups and _torso.match(_names[max(v.groups, key=lambda g: g.weight).group])]
_S, _R, _top, _bottom = 24, 9, 1.20, 1.04
_step = (_top - _bottom) / (_R - 1)
_near = [p for p in _pts if _bottom - _step <= p.z <= _top + _step]
_cx = (min(p.x for p in _near) + max(p.x for p in _near)) / 2
_cy = (min(p.y for p in _near) + max(p.y for p in _near)) / 2
_verts = []
for _k in range(_R):
    _z = _top - _step * _k
    _r = [0.0] * _S
    for p in _near:
        if abs(p.z - _z) <= _step:
            _s = int((math.atan2(p.y - _cy, p.x - _cx) + math.pi) / (2 * math.pi) * _S) % _S
            _r[_s] = max(_r[_s], math.hypot(p.x - _cx, p.y - _cy))
    _w = max(_r)
    _r = [x or _w for x in _r]
    _r = [max(_r[s - 1], _r[s], _r[(s + 1) % _S]) + 0.008 for s in range(_S)]
    for _s in range(_S):
        _a = -math.pi + (_s + 0.5) * 2 * math.pi / _S
        _verts.append((_cx + _r[_s] * math.cos(_a), _cy + _r[_s] * math.sin(_a), _z))
_faces = [(k * _S + (s + 1) % _S, k * _S + s, (k + 1) * _S + s, (k + 1) * _S + (s + 1) % _S)
          for k in range(_R - 1) for s in range(_S)]  # outward
_me = D.meshes.new(_TOP)
_me.from_pydata(_verts, [], _faces)
_uv = _me.uv_layers.new(name="Tube")
for _poly in _me.polygons:
    _s0 = _poly.index % _S
    for _li in _poly.loop_indices:
        _v = _me.loops[_li].vertex_index
        _s, _k = _v % _S, _v // _S
        if _s0 == _S - 1 and _s == 0:
            _s = _S
        _uv.uv[_li].vector = (_s / _S, 1.0 - _k / (_R - 1))
_mat = D.materials.new("McTopFabric")
_me.materials.append(_mat)
_me.update()
_obj = D.objects.new(_TOP, _me)
C.scene.collection.objects.link(_obj)
_obj.matrix_world = _fig.matrix_world.copy()
C.view_layer.update()
{"vertices": len(_me.vertices), "faces": len(_me.polygons), "body_points": len(_near)}
"#;

// A shape key that pushes the front of the belly out (up to 0.4 cm), and a pose of three bones
pub(super) const SHAPE_AND_POSE: &str = r#"
import math
_fig = D.objects[_MESH]
_kb = _fig.shape_key_add(name=_KEY, from_mix=False)
_co = [0.0] * (3 * len(_kb.data))
_kb.data.foreach_get("co", _co)
_band = [i for i in range(len(_kb.data)) if 0.98 < _co[3 * i + 2] < 1.12 and abs(_co[3 * i]) < 0.08]
_front = min(_co[3 * i + 1] for i in _band)
_moved = 0
for _i in _band:
    if _co[3 * _i + 1] < _front + 0.03:  # Blender's -Y is the figure's front
        _co[3 * _i + 1] -= 0.004 * (1.0 - abs(_co[3 * _i]) / 0.08)
        _moved += 1
_kb.data.foreach_set("co", _co)
_kb.value = _KEY_VALUE
_arm = D.objects[_ARM]
_posed = {}
for _name, _axis, _deg in (("head", 0, 12.0), ("spine2", 2, -8.0), ("l_upperarm", 1, 15.0)):
    _pb = _arm.pose.bones[_name]
    if _pb.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
        raise RuntimeError(f"{_name}: rotation mode {_pb.rotation_mode}")
    _e = _pb.rotation_euler.copy()
    _e[_axis] += math.radians(_deg)
    _pb.rotation_euler = _e
    _posed[_name] = _pb.rotation_mode
C.view_layer.update()
{"moved": _moved, "posed": _posed}
"#;

// A bump of 0.3 cm on the upper back on a new Multires level, sculpted at rest with the new shape key off
const SCULPT: &str = r#"
_fig = D.objects[_MESH]
_arm = _fig.parent
_kb = _fig.data.shape_keys.key_blocks[_KEY]
_kv, _kb.value = _kb.value, 0.0
_pp, _arm.data.pose_position = _arm.data.pose_position, "REST"
_shown = None
try:
    with C.temp_override(object=_fig, active_object=_fig, selected_objects=[_fig], selected_editable_objects=[_fig]):
        bpy.ops.object.modifier_add(type="MULTIRES")
        _mod = next(m for m in _fig.modifiers if m.type == "MULTIRES")
        bpy.ops.object.multires_subdivide(modifier=_mod.name, mode="CATMULL_CLARK")
    _shown = [m.show_viewport for m in _fig.modifiers]
    for _m in _fig.modifiers:
        _m.show_viewport = _m.type in ("ARMATURE", "MULTIRES")
    _mod.levels = _mod.total_levels
    _dg = C.evaluated_depsgraph_get()
    _dg.update()
    _ev = _fig.evaluated_get(_dg)
    _me = _ev.to_mesh()
    _co = [v.co.copy() for v in _me.vertices]
    _no = [v.normal.copy() for v in _me.vertices]
    _ev.to_mesh_clear()
    _band = [i for i, c in enumerate(_co) if 1.25 < c.z < 1.35 and abs(c.x) < 0.04]
    _centre = _co[max(_band, key=lambda i: _co[i].y)]  # Blender's +Y is the figure's back
    _target, _bumped = [], 0
    for _c, _n in zip(_co, _no):
        _d = (_c - _centre).length
        _h = 0.003 * (1.0 - _d / 0.06) ** 2 if _d < 0.06 else 0.0
        _bumped += _h > 0.0
        _target.append(_c + _n * _h)
    _tm = D.meshes.new("McSculptTarget")
    _tm.vertices.add(len(_target))
    _tm.vertices.foreach_set("co", [x for p in _target for x in p])
    _src = D.objects.new("McSculptTarget", _tm)
    C.scene.collection.objects.link(_src)
    try:
        with C.temp_override(object=_fig, active_object=_fig, selected_objects=[_fig, _src],
                             selected_editable_objects=[_fig, _src]):
            bpy.ops.object.multires_reshape(modifier=_mod.name)
    finally:
        D.objects.remove(_src)
        D.meshes.remove(_tm)
finally:
    if _shown is not None:
        for _m, _s in zip(_fig.modifiers, _shown):
            _m.show_viewport = _s
    _arm.data.pose_position = _pp
    _kb.value = _kv
C.view_layer.update()
{"bumped": _bumped, "levels": _mod.total_levels, "vertices": len(_co),
 "stack": [m.type for m in _fig.modifiers]}
"#;

// What the planner builds for the same call, against what the tool wrote: files are paired by their
// path with the package folders and time stamps taken out; DSON compared as JSON, maps byte for byte.
pub const COMPARE: &str = r#"
import json, os, re, sys
from urllib.parse import quote
_dson = sys.modules[_EXTENSION + ".dbb_format.dson"]
def _norm(value, folders):
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    for f in folders:
        g = f.replace("\\", "/")
        text = text.replace(g, "<pkg>").replace(quote(g.lstrip("/")), "<pkg>")  # dson.file_url quotes the path
    text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", "<time>", text)  # asset_info.modified
    return re.sub(r"\d{8}-\d{6}", "<stamp>", text)
def _channels():
    a = D.objects[_ARM]
    return {p.name: [*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale] for p in a.pose.bones}
def _drift(before, after):
    """How far the transfer's own call moved the pose channels (it puts the pose back through matrices)."""
    worst = max((abs(x - y), n) for n in before for x, y in zip(before[n], after[n]))
    return {"max": worst[0], "bone": worst[1] if worst[0] else None,
            "bones": sum(before[n] != after[n] for n in before)}
def _compare(files, manifest, ours, theirs):
    folders = [ours, theirs]
    with open(os.path.join(ours, "manifest.json"), encoding="utf-8") as f:
        mine = json.load(f)
    where = {_norm(a["path"], folders): a["path"] for a in mine["assets"]}
    wrong = []
    for path, data in files:
        got = where.get(_norm(path.replace("\\", "/"), folders), path)  # path: whose the clothing is, in the library
        if got.startswith(theirs) or not os.path.isfile(got):
            wrong.append(["missing", path])
        elif isinstance(data, bytes):
            with open(got, "rb") as f:
                if f.read() != data:
                    wrong.append(["bytes differ", got])
        elif _norm(_dson.read_dson(got), folders) != _norm(data, folders):
            wrong.append(["data differs", got])
    return {"files": len(files), "wrong": wrong[:5],
            "assets_same": _norm(manifest["assets"], folders) == _norm(mine["assets"], folders),
            "direction": mine.get("direction")}
"#;

pub fn read_manifest(path: &str) -> Value {
    let text = fs::read_to_string(path).unwrap_or_else(|e| panic!("{path}: {e}"));
    serde_json::from_str(&text).unwrap_or_else(|e| panic!("{path}: {e}"))
}

/// os.path.normpath of a path the extension gave (forward slashes).
pub fn normpath(path: &Value) -> String {
    py_str(path).replace('/', "\\")
}

/// Every file under the folders with its size and modification time: what a refused call must not touch.
pub fn snapshot(folders: &[PathBuf]) -> BTreeMap<String, (u64, u128)> {
    fn walk(dir: &Path, out: &mut BTreeMap<String, (u64, u128)>) {
        let Ok(entries) = fs::read_dir(dir) else { return };
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_dir() {
                walk(&path, out);
            } else if let Ok(meta) = entry.metadata() {
                let mtime = meta.modified().ok().and_then(|m| m.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos());
                out.insert(path_text(&path), (meta.len(), mtime));
            }
        }
    }
    let mut out = BTreeMap::new();
    for folder in folders {
        walk(folder, &mut out);
    }
    out
}

/// Paths in `after` that `before` lacks, sorted.
pub fn new_paths(after: &BTreeMap<String, (u64, u128)>, before: &BTreeMap<String, (u64, u128)>) -> Vec<String> {
    after.keys().filter(|k| !before.contains_key(*k)).cloned().collect()
}

pub fn written(t: &T5) -> BTreeMap<String, (u64, u128)> {
    snapshot(&[t.content.clone(), t.out.clone(), t.package.join("to-daz")])
}

pub fn refused(t: &T5, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
    t.refused("export_to_daz", arguments, words, code)
}

/// (result data, seconds, presence updates seen while it ran).
pub fn export(t: &T5, arguments: Value) -> (Value, f64, Vec<(f64, Value)>) {
    let (r, seconds, seen) = t.timed("export_to_daz", arguments.clone(), 240.0);
    if is_error(&r) {
        panic!("Problem: export_to_daz {arguments}: {}", clip(&text_of(&r), 800));
    }
    (data_of(&r), seconds, seen)
}

/// The planner called directly with the same arguments, into a folder never written; `more` is added
/// to the result's dict (item 5d's timeline).
pub fn compare(t: &T5, planner: &str, ours: &str, more: &str) -> Value {
    let name = Path::new(ours).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let theirs = t.out.join(format!("direct-{name}"));
    let ours = literal(Path::new(ours));
    let theirs = literal(&theirs);
    t.py(&format!(
        "{COMPARE}_before = _channels()\n{}\ndict(_compare(_files, _manifest, {ours}, {theirs}), \
         pose_drift=_drift(_before, _channels()){more})",
        planner.replace("@THEIRS@", &theirs)
    ))
}

fn pick(v: &Value, keys: &[&str]) -> Value {
    Value::Object(keys.iter().map(|k| (k.to_string(), get(v, k))).collect())
}

fn assets(d: &Value) -> Vec<Value> {
    at(d, "assets").as_array().cloned().unwrap_or_default()
}

/// cmp holds what the planner builds: `files` of them, none wrong, the same assets.
fn same(cmp: &Value, files: usize) -> bool {
    py_eq(at(cmp, "files"), &json!(files)) && !truthy(at(cmp, "wrong")) && truthy(at(cmp, "assets_same"))
}

fn text(v: &Value) -> String {
    if v.is_null() { String::new() } else { py_str(v) }
}

// ---------------------------------------------------------------- the figure and the clothing mesh

fn prepare(t: &mut T5) {
    let d = t.data("import_daz_package", json!({"manifest": path_text(&t.package)}), 240.0);
    let names: Map<String, Value> =
        at(&d, "objects").as_array().into_iter().flatten().map(|r| (py_str(at(r, "name")), at(r, "type").clone())).collect();
    let own = t.py(&format!("_content = {}\n{OWN_FOLDER}", literal(&t.content)));
    assert!(normpath(at(&own, "content_dir")) == normpath(&json!(path_text(&t.content))), "Problem: the run's own folder: {own}");
    let top = t.py(MAKE_TOP);
    t.keep(" prepare", json!({"top": top}));
    t.check("Genesis 9 imported (import_daz_package) and a tube made around its torso",
        names.get(MESH) == Some(&json!("MESH")) && names.get(ARMATURE) == Some(&json!("ARMATURE"))
            && py_eq(at(&top, "faces"), &json!(8 * 24)),
        json!({"objects": names.len(), "top": top}));
}

// ---------------------------------------------------------------- the three exports

fn content(t: &T5) -> String {
    path_text(&t.content)
}

fn clothing(t: &mut T5) {
    let (s0, w0) = (t.state(0, false), written(t));
    let (d, seconds, _) = export(t, json!({"object": TOP, "figure": ARMATURE, "content_dir": content(t)}));
    let s1 = t.state(0, false);
    t.keep(" clothing", json!({"result": d, "seconds": seconds}));
    let list = assets(&d);
    let asset = list.first().cloned().unwrap_or_else(|| json!({}));
    let saved = text(&get(&asset, "saved_path"));
    let default = format!("{}/{TOP}-", path_text(&t.package.join("to-daz")).replace('\\', "/"));
    let folder = py_str(at(&d, "folder"));
    let types: Vec<Value> = list.iter().map(|a| at(a, "type").clone()).collect();
    t.check("export_to_daz with figure sends the mesh as clothing: one clothing asset, saved under People/ in the \
             content directory, the package in to-daz/<name>-<time> next to the figure's import (rule B14)",
        at(&d, "kind") == "clothing" && at(&d, "object") == TOP && at(&d, "figure") == ARMATURE
            && types == [json!("clothing")]
            && py_eq(at(&d, "files_written"), &json!(2))
            && saved.starts_with("People/")
            && saved.ends_with(&format!("/{TOP}.duf"))
            && folder.starts_with(&default)
            && Path::new(&py_str(at(&d, "manifest"))).is_file(),
        pick(&d, &["kind", "folder", "assets", "files_written", "warnings"]));
    let ours = normpath(at(&d, "folder"));
    let new = new_paths(&written(t), &w0);
    let mark = normpath(&json!(format!("{}/data/DazBlenderBridge/Clothing/{TOP}/ropeway.json", path_text(&t.content))));
    let (inside, beside): (Vec<&String>, Vec<&String>) = new.iter().partition(|p| p.starts_with(&ours));
    t.check("it wrote only the package, and in the content directory whose the clothing is that Daz Studio saves when it \
             loads it (rule B14)", beside == [&mark] && inside.len() >= 2, json!(new.iter().take(10).collect::<Vec<_>>()));
    let planner = format!(
        "_files, _manifest, _w = sys.modules[_EXTENSION + '.clothing'].plan_clothing(C, D.objects[_TOP], D.objects[_ARM], \
         {}, @THEIRS@, projection='figure', save_asset=True)", literal(&t.content));
    let cmp = compare(t, &planner, &ours, "");
    t.check("the package holds what the exporter's plan_clothing builds for the same call (rule B14)",
        same(&cmp, 2) && at(&cmp, "direction") == "blender_to_daz", cmp);
    t.check("the scene is as it was (rule B14)", py_eq(&s1, &s0), first(diff(&s0, &s1, ""), 8));
    t.packages.insert("clothing".into(), at(&d, "manifest").clone());
    let asset = nth(at(&read_manifest(&py_str(at(&d, "manifest"))), "assets"), 0).clone();
    let fields = pick(&asset, &OPTION_FIELDS);
    t.check("without the clothing options the package has the transfer's own defaults (rule B14)",
        py_eq(&fields, &defaults()), fields);
}

/// Plan item 31: smoothing off; and the item's own face group kept, a content type, one smoothing field changed. Each
/// package as the exporter's plan_clothing builds it with the same options; the clothing is not saved, so Daz
/// Studio can load both after the first.
fn clothing_options(t: &mut T5) {
    let s0 = t.state(0, false);
    for case in option_cases() {
        let folder = t.out.join(case.name);
        let mut arguments = json!({"object": TOP, "figure": ARMATURE, "content_dir": content(t),
                                   "folder": path_text(&folder), "save_clothing": false});
        for (k, v) in case.options.as_object().into_iter().flatten() {
            arguments[k] = v.clone();
        }
        let (d, seconds, _) = export(t, arguments);
        t.record.insert(format!("{} {}", t.t.label, case.name), json!({"result": d, "seconds": seconds}));
        let asset = nth(at(&read_manifest(&py_str(at(&d, "manifest"))), "assets"), 0).clone();
        let list = assets(&d);
        let row = list.first().cloned().unwrap_or_else(|| json!({}));
        let (in_asset, in_row) = (pick(&asset, &OPTION_FIELDS), pick(&row, &OPTION_FIELDS));
        t.check(&format!("export_to_daz with {} writes them into the clothing asset and its result row (rule B14)",
                case.dumped),
            py_eq(&in_asset, &case.expect) && py_eq(&in_row, &case.expect) && row.get("saved_path").is_none(),
            json!({"asset": in_asset, "row": row}));
        let planner = format!(
            "_files, _manifest, _w = sys.modules[_EXTENSION + '.clothing'].plan_clothing(C, D.objects[_TOP], \
             D.objects[_ARM], {}, @THEIRS@, projection='figure', save_asset=False, {})",
            literal(&t.content), case.keywords);
        let cmp = compare(t, &planner, &path_text(&folder), "");
        t.check(&format!("{}: the package holds what the exporter's plan_clothing builds with the same options \
                          (rule B14)", case.name), same(&cmp, 1), cmp);
        t.packages.insert(case.name.into(), at(&d, "manifest").clone());
    }
    let base = json!({"object": TOP, "figure": ARMATURE, "content_dir": content(t)});
    let with = |more: Value| {
        let mut a = base.clone();
        for (k, v) in more.as_object().into_iter().flatten() {
            a[k] = v.clone();
        }
        a
    };
    let out = |name: &str| path_text(&t.out.join(name));
    let cases: Vec<(Value, Vec<&str>)> = vec![
        (with(json!({"folder": out("no-collisions"), "smoothing": {"collision_iterations": 0}})),
         vec!["Ropeway refused", "collision_iterations"]),
        (with(json!({"folder": out("bad-type"), "content_type": "Follower/Wardrobe/Bad_Type"})),
         vec!["Ropeway refused", "content_type"]),
        (with(json!({"content_type": "Prop"})), vec!["must match"]),
        (with(json!({"smoothing": {"iterations": 0}})), vec!["must be at least 1"]),
        (json!({"object": MESH, "content_dir": content(t), "pose": true, "smoothing": false}), vec!["apply only to clothing"]),
    ];
    let w0 = written(t);
    // the schema's limits are the server's own refusal (rule S10), before Blender is asked
    let results: Vec<(bool, String)> = cases.into_iter()
        .map(|(a, w)| {
            let code = if w[0].contains("must") { "参数不对" } else { "invalid_arguments" };
            refused(t, a, &w, code)
        })
        .collect();
    let s1 = t.state(0, false);
    let (all, texts) = refusals(&results, 4);
    t.check("clothing options out of range, or on a figure's changes, are refused and write nothing (rules B14, S10)",
        all && written(t) == w0 && py_eq(&s1, &s0), json!([texts, first(diff(&s0, &s1, ""), 6)]));
}

fn figure(t: &mut T5) {
    let made = t.py(SHAPE_AND_POSE);
    t.keep(" shape and pose", made.clone());
    let s_before = t.state(0, false);
    t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}), 180.0);
    let (s0, w0) = (t.state(0, false), written(t));
    let args = json!({"object": MESH, "content_dir": content(t), "shape_keys": [KEY], "pose": true, "pose_name": POSE_NAME});
    let (d, seconds, _) = export(t, args.clone());
    let s1 = t.state(0, false);
    t.keep(" figure", json!({"result": d, "seconds": seconds}));
    let kinds: BTreeMap<String, Value> = assets(&d).into_iter().map(|a| (py_str(at(&a, "type")), a)).collect();
    let empty = json!({});
    let (morph, pose) = (kinds.get("morph").unwrap_or(&empty), kinds.get("pose").unwrap_or(&empty));
    let value = get(morph, "value").as_f64().unwrap_or(0.0);
    let (morph_file, pose_file) = (text(&get(morph, "file")), text(&get(pose, "file")));
    t.check("export_to_daz sends the shape key as a morph with its value and the pose as a pose preset, both into the \
             content directory (rule B14)",
        at(&d, "kind") == "figure"
            && kinds.keys().map(String::as_str).collect::<Vec<_>>() == ["morph", "pose"]
            && assets(&d).len() == 2
            && get(morph, "name") == KEY
            && (value - KEY_VALUE).abs() < 1e-6
            && morph_file.starts_with("data/")
            && morph_file.ends_with(&format!("/Morphs/DazBlenderBridge/{KEY}.dsf"))
            && pose_file.starts_with("People/")
            && pose_file.ends_with(&format!("/Poses/DazBlenderBridge/{POSE_NAME}.duf"))
            && py_eq(at(&d, "files_written"), &json!(2))
            && py_eq(at(&d, "replaced"), &json!([]))
            && at(&made, "moved").as_f64().unwrap_or(0.0) > 50.0,
        pick(&d, &["assets", "files_written", "replaced", "sliders", "warnings"]));
    t.check("the scene is as it was: the shape key's value, the pose, the modifiers (rule B14)", py_eq(&s1, &s0),
        first(diff(&s0, &s1, ""), 8));
    // run_blender_python pushes a step after its code: set_properties, s0 and s1 are the three after s_before
    let back = t.state(3, false);
    t.check("and it adds no undo step: three undos reach the state before the last change (rule B14)",
        py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
    let planner = format!(
        "_files, _manifest = sys.modules[_EXTENSION + '.exporter'].plan_export(C, D.objects[_MESH], {}, @THEIRS@, \
         shape_keys=(_KEY,), export_pose=True, pose_name='{POSE_NAME}', bake_detail=False, map_size=2048, report={{}})",
        literal(&t.content));
    let cmp = compare(t, &planner, &normpath(at(&d, "folder")), "");
    t.check("the files hold what the exporter's plan_export builds for the same call (rule B14)", same(&cmp, 2), cmp);
    t.packages.insert("figure".into(), at(&d, "manifest").clone());

    // the same files again: refused, listed, nothing written; with replace, overwritten
    let w1 = written(t);
    let again_folder = t.out.join("again");
    let mut again_args = args.clone();
    again_args["folder"] = json!(path_text(&again_folder));
    let again = refused(t, again_args, &["2 of the files to write already exist", &format!("{KEY}.dsf"), "replace: true"],
        "invalid_arguments");
    t.check("files that exist in the content directory are refused, listed, and nothing is written (rule B14)",
        again.0 && written(t) == w1 && !again_folder.exists(), json!(again.1));
    let mut replace_args = args;
    replace_args["replace"] = json!(true);
    replace_args["folder"] = json!(path_text(&t.out.join("replace")));
    let (d2, _, _) = export(t, replace_args);
    let warnings = at(&d2, "warnings").as_array().cloned().unwrap_or_default();
    let now = written(t);
    t.check("with replace: true they are overwritten and listed as replaced (rule B14)",
        py_eq(at(&d2, "replaced_total"), &json!(2))
            && py_eq(at(&d2, "files_written"), &json!(2))
            && !warnings.iter().any(|w| py_str(w).contains("this one is saved as"))
            && !new_paths(&now, &w1).is_empty()
            && now != w1,
        pick(&d2, &["replaced", "replaced_total", "warnings"]));
    let fresh: Vec<String> = new_paths(&w1, &w0).into_iter().take(20).collect();
    t.kept(" figure")["new_files"] = json!(fresh);
}

fn bake(t: &mut T5) {
    let sculpt = t.py(SCULPT);
    t.keep(" sculpt", sculpt.clone());
    let no = refused(t, json!({"object": MESH, "content_dir": content(t), "shape_keys": [KEY],
                               "folder": path_text(&t.out.join("no-bake"))}),
        &["Ropeway refused", "Multiresolution"], "invalid_arguments");
    let s0 = t.state(0, true);
    let (d, seconds, seen) =
        export(t, json!({"object": MESH, "content_dir": content(t), "bake_detail": true, "map_size": MAP_SIZE}));
    let s1 = t.state(0, false);
    let moved = if py_eq(&s1, &s0) { json!([]) } else { t.py(&format!("{}\n_changes()", state5b())) };
    t.keep(" bake", json!({"result": d, "seconds": seconds, "presence": presence(&seen)}));
    let bake = get(&d, "bake");
    let bake = if truthy(&bake) { bake } else { json!({}) };
    let maps: Vec<Value> = assets(&d).into_iter().filter(|a| at(a, "type") == "displacement").collect();
    t.check("shape keys with sculpting on a Multires level are refused unless the detail is baked: the transfer's \
             own refusal, as invalid_arguments (rule B14)", no.0, json!(no.1));
    let max_cm = get(&bake, "max_cm").as_f64().unwrap_or(0.0);
    t.check("bake_detail sends the sculpted bump as displacement maps of map_size pixels (rule B14)",
        at(&sculpt, "bumped").as_f64().unwrap_or(0.0) > 20.0
            && py_eq(at(&sculpt, "levels"), &json!(1))
            && !maps.is_empty()
            && maps.len() == assets(&d).len()
            && py_eq(&get(&bake, "maps"), &json!(maps.len()))
            && py_eq(&get(&bake, "size"), &json!(MAP_SIZE))
            && py_eq(&get(&bake, "level"), &json!(1))
            && 0.2 < max_cm && max_cm < 0.4
            && maps.iter().all(|a| py_str(at(a, "file")).starts_with("Runtime/Textures/DazBlenderBridge/")),
        json!({"sculpt": sculpt, "bake": bake, "maps": maps, "warnings": at(&d, "warnings")}));
    let planner = format!(
        "_files, _manifest = sys.modules[_EXTENSION + '.exporter'].plan_export(C, D.objects[_MESH], {}, @THEIRS@, \
         shape_keys=(), export_pose=False, bake_detail=True, map_size={MAP_SIZE}, report={{}})",
        literal(&t.content));
    let cmp = compare(t, &planner, &normpath(at(&d, "folder")), "");
    t.check("the maps are byte for byte what the exporter's plan_export bakes for the same call (rule B14)",
        same(&cmp, maps.len()), cmp);
    t.check("the scene is as it was: Multires levels, shown modifiers, shape key values and the pose the bake changes \
             for a moment, exactly (rule B14)", py_eq(&s1, &s0), json!([first(diff(&s0, &s1, ""), 8), moved]));
    let busy = busy_seen(&seen);
    t.check("an export that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; not due \
             for a shorter one)", busy || seconds < 5.5,
        json!({"seconds": seconds, "updates": seen.len(), "busy_seen": busy}));
    t.packages.insert("bake".into(), at(&d, "manifest").clone());
}

// ---------------------------------------------------------------- refusals

fn refusal_checks(t: &mut T5) {
    let out = |name: &str| path_text(&t.out.join(name));
    let c = content(t);
    let base = json!({"object": MESH, "content_dir": c, "pose": true});
    let with = |key: &str, value: Value| {
        let mut a = base.clone();
        a[key] = value;
        a
    };
    let inst = t.t.inst.folder.clone();
    let cases: Vec<(Value, Vec<&str>)> = vec![
        (with("content_dir", json!("content")), vec!["absolute path"]),
        (with("content_dir", json!(format!("{c}/../content"))), vec!["'..'"]),
        (with("content_dir", json!(format!("{c}/missing"))), vec!["does not exist"]),
        (with("folder", json!(path_text(&t.content.join("pkg")))), vec!["inside the content directory"]),
        (with("folder", json!(path_text(&inst))), vec!["is not empty"]),
        (with("folder", json!(path_text(&inst.join("log.txt")))), vec!["is a file"]),
        (with("folder", json!("out/pkg")), vec!["absolute path"]),
        (with("folder", json!(format!("{}/pkg", out("missing")))), vec!["does not exist"]),
        (json!({"object": "Cube", "content_dir": c, "shape_keys": ["Key 1"], "folder": out("cube")}),
         vec!["Ropeway refused", "not imported from Daz"]),
        (json!({"object": MESH, "content_dir": c, "shape_keys": ["No Such Key"], "folder": out("key")}),
         vec!["Ropeway refused", "no shape key"]),
        (json!({"object": "Cube", "content_dir": c}), vec!["made in Blender", "name figure", ARMATURE]),
        (json!({"object": MESH, "content_dir": c, "animation": true}), vec!["give pose: true too"]),
        (with("figure", json!(ARMATURE)), vec!["do not apply to clothing"]),
        (json!({"object": TOP, "content_dir": c, "projection": "dress_loose"}), vec!["apply only to clothing"]),
        // the figure holds the pose from figure()
        (json!({"object": TOP, "figure": ARMATURE, "content_dir": c, "folder": out("posed")}),
         vec!["Ropeway refused", "is posed"]),
    ];
    let (s0, w0) = (t.state(0, false), written(t));
    let results: Vec<(bool, String)> = cases.into_iter().map(|(a, w)| refused(t, a, &w, "invalid_arguments")).collect();
    let s1 = t.state(0, false);
    let (all, texts) = refusals(&results, 4);
    t.check("bad paths, folders, options, objects and shape keys, and what the transfer refuses, are \
             invalid_arguments and write nothing (rule B14)",
        all && written(t) == w0 && py_eq(&s1, &s0), json!([texts, first(diff(&s0, &s1, ""), 6)]));
    let mode = t.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode");
    let r = refused(t, base.clone(), &["Object Mode"], "failed");
    let mode2 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
    t.check("in Edit Mode the export is refused with a clear reason (rule B14)",
        mode == json!("EDIT_MESH") && r.0 && mode2 == json!("OBJECT"), json!([mode, [r.0, r.1], mode2]));
}

// ---------------------------------------------------------------- nothing named (root plan item 148)

fn changes(t: &mut T5) {
    let made = t.py(&format!("_content = {}\n{CHANGE_SOMETHING}", literal(&t.content)));
    let theirs = PathBuf::from(py_str(at(&made, "theirs")));
    let (first_call, _, _) = export(t, json!({}));
    let (second, _, _) = export(t, json!({"pose": false, "bake_detail": false, "map_size": 2048, "replace": false}));
    let left = t.py(PUT_BACK);
    t.keep(" nothing named", json!({"made": made, "first": first_call, "second": second, "left": left}));
    let names = |d: &Value| assets(d).iter().map(|a| py_str(at(a, "name"))).collect::<Vec<_>>();
    let own = normpath(&json!(path_text(&t.content)));
    let sent = at(&first_call, "sent");
    t.check("with nothing named export_to_daz sends what changed: the new shape key and the pose, not the key sent \
             before, and says both (rule B14)",
        at(&first_call, "kind") == "figure" && py_eq(at(sent, "shape_keys"), &json!([NEW_KEY]))
            && py_eq(at(sent, "pose"), &json!(true)) && names(&first_call).len() == 2
            && py_str(at(&first_call, "not_sent")).contains(KEY),
        pick(&first_call, &["kind", "assets", "sent", "not_sent", "warnings"]));
    t.check("it saves where Blender's preferences say, and the result names the folder and where it is from (rule B14)",
        normpath(at(&first_call, "content_dir")) == own && at(&first_call, "content_dir_from") == "Blender's preferences",
        pick(&first_call, &["content_dir", "content_dir_from"]));
    t.check("a file of the same name from somebody else stays as it is, to the byte (rule B14)",
        fs::read(&theirs).is_ok_and(|b| b == b"somebody else's") && names(&first_call).contains(&format!("{NEW_KEY}_2")),
        json!([names(&first_call), at(&first_call, "replaced")]));
    t.check("the same again, with defaults written out, works at once: it replaces the figure's own file and lists it \
             (rule B14)",
        names(&second).len() == 1 && py_eq(at(&second, "replaced_total"), &json!(1))
            && py_eq(at(at(&second, "sent"), "shape_keys"), &json!([])),
        pick(&second, &["assets", "sent", "replaced", "not_sent"]));
    t.check("the user stays in Sculpt Mode, with the same shape keys (rule B14)",
        at(&made, "mode") == "SCULPT" && at(&left, "mode") == "SCULPT" && py_eq(at(&left, "keys"), at(&made, "keys")),
        left);
}

// ---------------------------------------------------------------- the run

/// Item 5b's Tester: this item's names before every call's code, its state, the folders it sends into.
pub fn tester<'a, 'b>(t: Tester<'a>, opts: &Options, record: &'b mut Map<String, Value>, state: String,
                      state_fn: &'static str) -> T5<'a, 'b> {
    let t = T5::new(t, opts, record).with_state(&constants(), state, state_fn);
    for folder in [&t.content, &t.out] {
        fs::create_dir_all(folder).unwrap_or_else(|e| panic!("{}: {e}", folder.display()));
    }
    t
}

fn version(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, handoff: &mut Option<Value>, v: &str) {
    window_run(run, record, v, "accept_item5b", |run, client, inst, label, record| {
        let tools = listed(client);
        let names: Vec<&str> = tools.iter().map(|(n, _)| n.as_str()).collect();
        run.check(&format!("{label}: tools/list gives the catalog's Blender tools, export_to_daz among them (rule S9)"),
            catalog_order(&tools) && names.contains(&"export_to_daz"), json!(names));
        if !allow_python(run, inst, label) {
            return false;
        }
        let mut t = tester(Tester::new(run, client, inst, label), opts, record, state5b(), "_state5b");
        let steps: [(&str, super::blender5::Step); 7] = [("prepare", prepare), ("clothing", clothing),
            ("clothing options", clothing_options), ("figure", figure), ("refusals", refusal_checks),
            ("nothing named", changes), ("bake", bake)];
        for (name, f) in steps {
            t.group(name, f);
        }
        if t.packages.len() == 3 + option_cases().len() {
            let options: Map<String, Value> = option_cases().into_iter().map(|c| (c.name.to_string(), c.expect)).collect();
            *handoff = Some(json!({
                "blender": at(&inst.truth(), "version"),
                "content_dir": path_text(&t.content).replace('\\', "/"),
                "daz_package": path_text(&t.package).replace('\\', "/"),
                "packages": t.packages.clone(),
                "expect": {"morph": KEY, "value": KEY_VALUE, "pose": POSE_NAME, "clothing": TOP, "options": options},
            }));
        }
        true
    });
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no package: run cargo xtask accept daz 5a first, or give --package <folder>";
    let mut opts = match options(args, newest("Item5a", "pkg-mcp"), no_package) {
        Ok(o) => o,
        Err(code) => return code,
    };
    let mut run = Run::new("item5b", &scene());
    let source = opts.package.clone();
    opts.package = run.dir.join("pkg-5a");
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
        println!("packages for cargo xtask accept daz 5b: {}", path.display());
    }
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_option_names_are_as_json_dumps_wrote_them() {
        for case in option_cases() {
            let dumped: Value = serde_json::from_str(case.dumped).unwrap();
            assert!(py_eq(&dumped, &case.options), "{}", case.name);
        }
        assert_eq!(constants(), "_MESH, _ARM, _KEY, _KEY_VALUE, _TOP, _EXTENSION = \"Genesis 9 Mesh\", \"Genesis 9\", \
                                 \"McBelly\", 0.7, \"McTop\", \"bl_ext.user_default.ropeway\"\n");
    }

    #[test]
    fn the_expected_options_are_the_defaults_changed() {
        let [plain, groups] = option_cases();
        let mut want = defaults();
        want["smoothing"] = Value::Null;
        assert!(py_eq(&plain.expect, &want));
        assert!(py_eq(&groups.expect["smoothing"], &smoothing(4)));
    }

    #[test]
    fn a_snapshot_lists_files_with_size_and_time() {
        let dir = crate::util::TempDir::new("xtask-snapshot").unwrap();
        fs::create_dir_all(dir.path().join("a")).unwrap();
        fs::write(dir.path().join("a").join("f.txt"), "abc").unwrap();
        let s = snapshot(&[dir.path().to_path_buf(), dir.path().join("missing")]);
        assert_eq!(s.len(), 1);
        assert_eq!(s.values().next().unwrap().0, 3);
        assert_eq!(new_paths(&s, &BTreeMap::new()).len(), 1);
    }
}
