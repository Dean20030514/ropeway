// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 4b acceptance (protocol/SPEC.md rules B2 and B6 to B12, with S9), ported from
//! tests/blender/accept_item4b.py (plan item 37).
//!
//! `cargo xtask accept blender 4b [--only window,background] [--versions 5.2,5.3]`
//!
//! window:     each version in turn, never two at once, with a window opened behind other windows, running
//!             tests/blender/item4b_scene.py. The seven tools of item 4b are called through the server; what they did
//!             is read back with run_blender_python (switched on by the scene script's test timer, as the user
//!             would), and Blender's own undo (bpy.ops.ed.undo) shows what one undo step takes back. Then Blender quits.
//! background: the newest version in background mode (`--command dbmcp`): the tools without a window.
//! Isolation as in crate::live::blender; the user's Blender profile folder and the system temp folder's quit.blend
//! are compared before and after. Writes work/blender-runs/item4b-<time>/check.json. The Tester and how undo steps
//! are counted: super::scene.

use super::blender_options;
use super::blender3::{exit, tool_names};
use super::scene::{
    Tester, allow_python, close, diff, first, is, num, path_text, quits, refusals, scene, srgb_to_linear,
    watch_presence,
};
use crate::catalog;
use crate::live::blender::Run;
use crate::live::client::Client;
use crate::live::{
    at, b64decode, clip, contains, data_of, get, images, is_error, jpeg_size, normcase, nth, png_size, py_eq,
    py_sorted, py_str, round, text_of, truthy,
};
use serde_json::{Map, Value, json};
use std::fs;
use std::path::Path;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

const LIGHT_POWER: [(&str, &str, f64); 4] =
    [("point_light", "POINT", 10.0), ("sun_light", "SUN", 1.0), ("spot_light", "SPOT", 10.0), ("area_light", "AREA", 10.0)];
const MESH_KINDS: [&str; 7] = ["cube", "uv_sphere", "ico_sphere", "cylinder", "cone", "plane", "monkey"];

/// What item4b_scene.py plants; anything else check_scene reports is a false positive.
fn expected_checks() -> Value {
    json!({
        "unused_data": [["materials", "Unused Mat"], ["meshes", "Orphan Mesh"]],
        "no_material": ["Plain Ball"],
        "missing_files": [["images", "Missing Rel"], ["images", "Missing Tex"]],
        "absolute_paths": [["images", "Abs Tex"], ["images", "Missing Tex"]],
        "unapplied_scale": ["Mirror", "Scaled Box"],
        "duplicate_names": [["objects", "Rock.001"]],
        "non_manifold": ["Open Plane", "Wire Thing"],
    })
}

// what Blender's Add menu makes, at its defaults (removed again in the same call)
const ADD_MENU: &str = r#"
_out = {}
for _kind, _op in (("cube", bpy.ops.mesh.primitive_cube_add), ("uv_sphere", bpy.ops.mesh.primitive_uv_sphere_add),
                   ("ico_sphere", bpy.ops.mesh.primitive_ico_sphere_add),
                   ("cylinder", bpy.ops.mesh.primitive_cylinder_add), ("cone", bpy.ops.mesh.primitive_cone_add),
                   ("plane", bpy.ops.mesh.primitive_plane_add), ("monkey", bpy.ops.mesh.primitive_monkey_add)):
    _op(location=(0, 0, -20))
    C.view_layer.update()
    _o = C.active_object
    _me = _o.data
    _out[_kind] = [len(_me.vertices), len(_me.polygons), [round(x, 4) for x in _o.dimensions], sorted(_me.uv_layers.keys())]
    D.objects.remove(_o)
    D.meshes.remove(_me)
_out
"#;

const SHAPES: &str = "{n: [len(D.objects[n].data.vertices), len(D.objects[n].data.polygons), \
    [round(x, 4) for x in D.objects[n].dimensions], sorted(D.objects[n].data.uv_layers.keys())] for n in %s}";

const AIM: &str = r#"
import mathutils
def _aim(name, target):
    o, t = D.objects[name], D.objects[target]
    corners = [t.matrix_world @ mathutils.Vector(c) for c in t.bound_box]
    centre = sum(corners, mathutils.Vector()) / 8
    forward = o.matrix_world.to_3x3().normalized() @ mathutils.Vector((0, 0, -1))
    return round(forward.normalized().dot((centre - o.matrix_world.translation).normalized()), 6)
"#;

const FRAMED: &str = r#"
import mathutils
from bpy_extras.object_utils import world_to_camera_view
def _framed(camera, names):
    cam = D.objects[camera]
    pts = [world_to_camera_view(C.scene, cam, D.objects[n].matrix_world @ mathutils.Vector(c))
           for n in names for c in D.objects[n].bound_box]
    return {"x": [round(min(p.x for p in pts), 4), round(max(p.x for p in pts), 4)],
            "y": [round(min(p.y for p in pts), 4), round(max(p.y for p in pts), 4)],
            "z_min": round(min(p.z for p in pts), 4),
            "views": [a.spaces.active.region_3d.view_perspective for a in C.screen.areas if a.type == "VIEW_3D"]
                     if C.screen else []}
"#;

/// The kinds create_object offers (its schema's enum).
fn blender_kinds() -> Vec<String> {
    let tools = catalog::tools("blender");
    let create = tools.iter().find(|t| t["name"] == "create_object").expect("create_object");
    let kinds = at(at(at(at(create, "inputSchema"), "properties"), "kind"), "enum");
    kinds.as_array().expect("an enum").iter().map(|k| k.as_str().expect("a kind").to_string()).collect()
}

/// check_scene items by what they name, sorted: [kind, name] of a data block, else the object.
fn keys(items: &Value) -> Value {
    let items = items.as_array().cloned().unwrap_or_default();
    py_sorted(items.iter().map(|i| {
        if i.get("kind").is_some() { json!([at(i, "kind"), at(i, "name")]) } else { at(i, "object").clone() }
    }))
}

// ---------------------------------------------------------------- B12

fn check_scene(t: &mut Tester, truth: &Value) {
    let r = t.tool("check_scene", json!({}));
    let d = if is_error(&r) { json!({}) } else { data_of(&r) };
    let checks = d.get("checks").and_then(Value::as_object).cloned().unwrap_or_default();
    // rule S20: a check that found nothing gives only its count, a list not cut no "more"
    let got = Value::Object(checks.iter().map(|(name, c)| (name.clone(), keys(&get(c, "items")))).collect());
    let factory = at(truth, "factory_unused").clone();
    let mut want = expected_checks();
    let mut unused = want["unused_data"].as_array().cloned().unwrap_or_default();
    unused.extend(factory.as_array().cloned().unwrap_or_default());
    want["unused_data"] = py_sorted(unused);
    let same = py_eq(&got, &want);
    t.check("check_scene finds each planted problem and what Blender's startup file leaves unused, nothing \
        else (rule B12)", same && truthy(&factory), json!([first(diff(&want, &got, ""), 10), factory]));
    let rows: Map<String, Value> = checks
        .iter()
        .map(|(name, c)| {
            let by: Map<String, Value> = get(c, "items")
                .as_array()
                .cloned()
                .unwrap_or_default()
                .into_iter()
                .map(|i| {
                    let key = if truthy(&get(&i, "object")) { get(&i, "object") } else { get(&i, "name") };
                    (py_str(&key), i)
                })
                .collect();
            (name.clone(), Value::Object(by))
        })
        .collect();
    let rows = Value::Object(rows);
    let counted = checks.values().all(|c| {
        py_eq(at(c, "count"), &json!(get(c, "items").as_array().map_or(0, Vec::len))) && c.get("more").is_none()
    });
    let row = |check: &str, key: &str| at(at(&rows, check), key).clone();
    let detail_ok = same
        && get(&row("unapplied_scale", "Mirror"), "negative") == json!(true)
        && row("unapplied_scale", "Scaled Box").get("negative").is_none()
        && py_eq(at(&row("non_manifold", "Open Plane"), "open_edges"), &json!(4))
        && py_eq(at(&row("non_manifold", "Wire Thing"), "wire_edges"), &json!(1))
        && is(at(&row("missing_files", "Missing Rel"), "path"), "//textures/missing_rel.png")
        && py_eq(at(&row("no_material", "Plain Ball"), "slots"), &json!(0));
    let detail = json!({"unapplied_scale": get(&rows, "unapplied_scale"), "non_manifold": get(&rows, "non_manifold")});
    t.check("check_scene's counts and details: negative scale, open and wire edges, paths as stored \
        (rule B12)", counted && detail_ok, detail);
    let r = t.tool("check_scene", json!({"checks": ["unapplied_scale"], "max_items": 1}));
    let d = if is_error(&r) { json!({}) } else { data_of(&r) };
    let c = get(&d, "checks");
    let only = c.as_object().is_some_and(|m| m.len() == 1 && m.contains_key("unapplied_scale"));
    let ok = only && {
        let u = at(&c, "unapplied_scale");
        py_eq(at(u, "count"), &json!(2))
            && at(u, "items").as_array().map_or(0, Vec::len) == 1
            && *at(u, "more") == json!(true)
    };
    let c = if c.is_null() { json!({}) } else { c };
    t.check("check_scene runs only the checks asked for and cuts lists at max_items (rule B12)", ok, c);
}

fn check_scene_reads_only(t: &mut Tester) {
    let before = t.state();
    t.tool("check_scene", json!({}));
    let after = t.state();
    let detail = first(diff(&before, &after, ""), 8);
    t.check("check_scene changes nothing (rule B12)", py_eq(&before, &after), detail);
}

// ---------------------------------------------------------------- B6, B7

fn create(t: &mut Tester) {
    let s0 = t.state();
    let d = t.data("create_object", json!({"kind": "cube", "name": "MCP Box", "location": [0, 3, 1], "size": 1}));
    let (after, _, back) = t.after_undo(1, "", "None");
    let objects = at(&after, "objects");
    let bx = objects.get("MCP Box").cloned().unwrap_or(json!({}));
    let selected = py_sorted(
        objects.as_object().into_iter().flatten().filter(|(_, o)| truthy(at(o, "selected"))).map(|(n, _)| json!(n)),
    );
    let ok = is(at(&d, "name"), "MCP Box")
        && py_eq(at(&d, "dimensions"), &json!([1.0, 1.0, 1.0]))
        && py_eq(at(&d, "bounding_box"), &json!({"min": [-0.5, 2.5, 0.5], "max": [0.5, 3.5, 1.5]}))
        && py_eq(&get(&bx, "world"), &json!([0.0, 3.0, 1.0]))
        && is(&get(&bx, "data"), "MCP Box")
        && py_eq(&selected, &json!(["MCP Box"]))
        && is(at(&after, "active"), "MCP Box")
        && contains(at(&after, "meshes"), &json!("MCP Box"));
    t.check("create_object adds a cube of the size asked where asked, alone selected and active, as Blender \
        reads it (rule B7)", ok, json!({"tool": d, "blender": bx, "selected": selected}));
    t.check("one undo takes create_object back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));

    let menu = t.py(ADD_MENU);
    let s0 = t.state();
    let mut made = Map::new();
    for (i, kind) in blender_kinds().iter().enumerate() {
        let location = json!([3.0 * i as f64 - 18.0, -10.0, 1.0]);
        made.insert(kind.clone(), t.data("create_object", json!({"kind": kind, "location": location})));
    }
    let n = made.len();
    let made = Value::Object(made);
    let names: Vec<Value> = MESH_KINDS.iter().map(|k| at(at(&made, k), "name").clone()).collect();
    let expression = SHAPES.replace("%s", &Value::Array(names).to_string());
    let (after, shapes, back) = t.after_undo(n, "", &expression);
    let mut problems = Vec::new();
    for (kind, d) in made.as_object().into_iter().flatten() {
        let o = at(&after, "objects").get(py_str(at(d, "name"))).cloned().unwrap_or(json!({}));
        let want_type = if MESH_KINDS.contains(&kind.as_str()) {
            "MESH".to_string()
        } else {
            kind.rsplit('_').next().unwrap_or_default().to_uppercase()
        };
        if !is(at(d, "type"), &want_type) || !is(&get(&o, "type"), &want_type) {
            problems.push(format!("{kind}: type {} / {}", py_str(at(d, "type")), py_str(&get(&o, "type"))));
        }
        if let Some((_, light, energy)) = LIGHT_POWER.iter().find(|(k, _, _)| *k == kind.as_str()) {
            let l = at(d, "light");
            if !is(at(l, "type"), light) || !py_eq(at(l, "energy"), &json!(energy)) {
                problems.push(format!("{kind}: light {l}"));
            }
        }
        if kind == "camera" && !py_eq(at(at(d, "camera"), "lens"), &json!(50.0)) {
            problems.push(format!("camera lens {}", at(d, "camera")));
        }
        if MESH_KINDS.contains(&kind.as_str()) {
            let (ours, theirs) = (at(&shapes, &py_str(at(d, "name"))), at(&menu, kind));
            let same_counts = py_eq(nth(ours, 0), nth(theirs, 0)) && py_eq(nth(ours, 1), nth(theirs, 1));
            if !same_counts || !py_eq(nth(ours, 3), nth(theirs, 3)) || !close(nth(ours, 2), nth(theirs, 2), 1e-3) {
                problems.push(format!("{kind}: ours {ours} vs Add menu {theirs}"));
            }
        }
    }
    let taken: Vec<&str> = ["cube", "camera"]
        .into_iter()
        .filter(|k| {
            let notes = get(at(&made, k), "notes");
            !notes.as_array().into_iter().flatten().any(|n| py_str(n).contains("was taken"))
        })
        .collect();
    t.check("create_object makes every kind as the Add menu does: mesh counts, size, UV map, light power, \
        lens (rule B7)", problems.is_empty(), first(problems, 8));
    let cube = at(at(&made, "cube"), "name").clone();
    t.check("a name in use gets Blender's suffix, and the result says so (rule B7)",
        is(&cube, "Cube.001") && taken.is_empty(), json!([cube, taken]));
    t.check(&format!("{n} undos take back {n} create_object calls (rule B6)"), py_eq(&back, &s0),
        first(diff(&s0, &back, ""), 8));

    let s0 = t.state();
    let cam = t.data("create_object", json!({"kind": "camera", "name": "MCP Cam", "location": [0, -8, 3],
        "aim_at": "Cube", "lens": 35}));
    let empty = t.data("create_object", json!({"kind": "empty", "name": "MCP Empty", "location": [2, 2, 2],
        "parent": "Cube", "size": 1}));
    let lamp = t.data("create_object", json!({"kind": "point_light", "name": "MCP Lamp", "location": [0, 0, 5],
        "energy": 250, "color": [1, 0.5, 0.25]}));
    let (after, aim, back) = t.after_undo(3, AIM, "_aim(\"MCP Cam\", \"Cube\")");
    let e = at(&after, "objects").get("MCP Empty").cloned().unwrap_or(json!({}));
    let ok = num(&aim) > 0.9999
        && py_eq(&get(at(&after, "lens"), "MCP Cam"), &json!(35.0))
        && is(&get(&e, "parent"), "Cube")
        && py_eq(&get(&e, "world"), &json!([2.0, 2.0, 2.0]))
        && is(at(&empty, "parent"), "Cube")
        && py_eq(&get(at(&after, "energy"), "MCP Lamp"), &json!(250.0))
        && py_eq(at(at(&lamp, "light"), "color"), &json!([1.0, 0.5, 0.25]))
        && py_eq(at(at(&cam, "camera"), "lens"), &json!(35.0));
    t.check("create_object's aim_at, parent (keeping the world position), energy, colour and lens (rule B7)",
        ok, json!({"aim": aim, "empty": e, "lamp": get(&lamp, "light")}));
    t.check("undo takes them back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    let cases = [
        (json!({"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}), vec!["cameras, lights and empties"]),
        (json!({"kind": "cube", "energy": 5}), vec!["energy is only for"]),
        (json!({"kind": "camera", "parent": "No Such"}), vec!["no object named"]),
        (json!({"kind": "camera", "collection": "Nope"}), vec!["no collection named"]),
    ];
    let results: Vec<_> = cases.into_iter().map(|(a, w)| t.refused("create_object", a, &w)).collect();
    let now = t.state();
    let (all, failed) = refusals(&results, 4);
    t.check("create_object refuses bad arguments clearly and adds nothing (rules B6 and B7)",
        all && py_eq(&now, &s0), failed);
}

// ---------------------------------------------------------------- B8

fn properties(t: &mut Tester) {
    let s0 = t.state();
    let changes = json!([{"object": "Cube", "path": "location[2]", "value": 1.5},
        {"object": "Cube", "path": "rotation_euler", "value": [0, 0, 0.5]},
        {"path": "render.resolution_x", "value": 800},
        {"object": "Light", "path": "data.energy", "value": 500},
        {"path": "render.engine", "value": "CYCLES"},
        {"object": "Cube", "path": "hide_render", "value": true},
        {"object": "Child", "path": "parent", "value": "Cube"},
        {"object": "Plain Ball", "path": "hide", "value": true},
        {"object": "Camera", "path": "data.lens", "value": 0.5}]);
    let d = at(&t.data("set_properties", json!({"changes": changes})), "changes").clone();
    let (after, _, back) = t.after_undo(1, "", "None");
    let o = at(&after, "objects");
    let obj = |name: &str, key: &str| at(at(o, name), key).clone();
    let render0 = at(&s0, "render");
    let want = json!([[0.0, 1.5], [[0.0, 0.0, 0.0], [0.0, 0.0, 0.5]], [nth(at(render0, "res"), 0), 800],
        [at(at(&s0, "energy"), "Light"), 500.0], [at(render0, "engine"), "CYCLES"], [false, true], [null, "Cube"],
        [false, true], [at(at(&s0, "lens"), "Camera"), 1.0]]);
    let got = Value::Array(
        d.as_array().into_iter().flatten().map(|c| json!([at(c, "before"), at(c, "after")])).collect(),
    );
    let blender = py_eq(nth(&obj("Cube", "world"), 2), &json!(1.5))
        && py_eq(&obj("Cube", "rotation"), &json!([0.0, 0.0, 0.5]))
        && py_eq(nth(at(at(&after, "render"), "res"), 0), &json!(800))
        && py_eq(at(at(&after, "energy"), "Light"), &json!(500.0))
        && is(at(at(&after, "render"), "engine"), "CYCLES")
        && obj("Cube", "hide_render") == json!(true)
        && is(&obj("Child", "parent"), "Cube")
        && py_eq(&obj("Child", "world"), at(at(at(&s0, "objects"), "Child"), "world"))
        && obj("Plain Ball", "hide") == json!(true)
        && py_eq(at(at(&after, "lens"), "Camera"), &json!(1.0));
    t.check("set_properties sets numbers, array items, arrays, enums, booleans, parent and hide, each \
        reported before and after as Blender reads it (rule B8)", py_eq(&got, &want) && blender,
        json!({"tool": got, "want": want, "blender_ok": blender}));
    let (d0, d1, d8) = (nth(&d, 0), nth(&d, 1), nth(&d, 8));
    let ok = is(at(d0, "unit"), "LENGTH")
        && py_eq(at(d1, "after_degrees"), &json!([0.0, 0.0, 28.6479]))
        && get(d8, "clamped") == json!(true)
        && py_eq(&get(d8, "requested"), &json!(0.5))
        && py_eq(&get(d8, "min"), &json!(1.0));
    t.check("set_properties gives units, degrees for rotations, and Blender's limits when it clamps \
        (rule B8)", ok, json!([d0, d1, d8]));
    t.check("one undo takes all of set_properties back (rule B6)", py_eq(&back, &s0),
        first(diff(&s0, &back, ""), 8));
    let cases = [
        (json!({"object": "Cube", "path": "name", "value": "X"}), vec!["rename_items"]),
        (json!({"object": "Cube", "path": "data", "value": "X"}), vec!["pointer"]),
        (json!({"object": "Cube", "path": "matrix_world", "value": [1]}), vec!["matrix"]),
        (json!({"object": "Cube", "path": "type", "value": "MESH"}), vec!["read-only"]),
        (json!({"object": "Cube", "path": "display_type", "value": "NOPE"}), vec!["NOPE", "not found in", "WIRE"]),
        (json!({"object": "Cube", "path": "location", "value": [1, 2]}), vec!["list of 3"]),
        (json!({"object": "Cube", "path": "nope_prop", "value": 1}), vec!["has no property"]),
        (json!({"object": "Child", "path": "parent", "value": "Child"}), vec!["one of its children"]),
        (json!({"object": "Cube", "path": "location[7]", "value": 1}), vec!["out of range"]),
    ];
    let results: Vec<_> =
        cases.into_iter().map(|(c, w)| t.refused("set_properties", json!({"changes": [c]}), &w)).collect();
    let now = t.state();
    let (all, failed) = refusals(&results, 4);
    t.check("set_properties refuses strings, pointers, matrices, read-only properties, unknown enum values \
        (listing the valid ones), wrong lengths, cycles; nothing changes (rules B6 and B8)",
        all && py_eq(&now, &s0), failed);
}

// ---------------------------------------------------------------- B9

fn renames(t: &mut Tester) {
    let s0 = t.state();
    let renames = json!([{"from": "Cube", "to": "Hero Box"}, {"kind": "material", "from": "Shared Mat", "to": "Paint"}]);
    let statuses = |d: &Value| -> Value {
        Value::Array(at(d, "renames").as_array().into_iter().flatten().map(|r| at(r, "status").clone()).collect())
    };
    let dry = t.data("rename_items", json!({"renames": renames, "dry_run": true}));
    let s1 = t.state();
    t.check("rename_items dry_run reports what would change and changes nothing (rule B9)",
        py_eq(&statuses(&dry), &json!(["would_rename", "would_rename"])) && py_eq(at(&dry, "renamed"), &json!(0))
            && py_eq(&s1, &s0),
        json!([dry, first(diff(&s0, &s1, ""), 4)]));
    let d = t.data("rename_items", json!({"renames": renames}));
    let (after, _, back) = t.after_undo(1, "", "None");
    let (objects, materials) = (at(&after, "objects"), at(&after, "materials"));
    let ok = py_eq(at(&d, "renamed"), &json!(2))
        && contains(objects, &json!("Hero Box"))
        && !contains(objects, &json!("Cube"))
        && contains(materials, &json!("Paint"))
        && !contains(materials, &json!("Shared Mat"))
        && py_eq(&statuses(&d), &json!(["renamed", "renamed"]));
    t.check("rename_items renames objects and materials as the dry run said (rule B9)", ok, d);
    t.check("one undo takes the renames back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    let cases = [
        (json!([{"from": "Cube", "to": "Camera"}]), vec!["already named"]),
        (json!([{"from": "Cub", "to": "X"}]), vec!["no object named", "Cube"]),
        (json!([{"from": "Cube", "to": "A"}, {"from": "Cube", "to": "B"}]), vec!["renamed twice"]),
        (json!([{"from": "Cube", "to": "A"}, {"from": "Light", "to": "A"}]), vec!["two renames give"]),
        (json!([{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}]), vec!["already named"]),
        (json!([{"kind": "material", "from": "Nope Mat", "to": "X"}]), vec!["no material named"]),
    ];
    let results: Vec<_> =
        cases.into_iter().map(|(r, w)| t.refused("rename_items", json!({"renames": r}), &w)).collect();
    let now = t.state();
    let (all, failed) = refusals(&results, 4);
    t.check("rename_items refuses names in use, unknown names (with similar ones), duplicates; nothing is \
        renamed (rules B6 and B9)", all && py_eq(&now, &s0), failed);
}

// ---------------------------------------------------------------- B10

fn materials(t: &mut Tester) {
    let s0 = t.state();
    let args = json!({"material": "MCP Blue", "base_color": "#3366ff", "roughness": 0.3, "objects": ["Cube", "Plain Ball"]});
    let d1 = t.data("set_material", args.clone());
    let s1 = t.state();
    let d2 = t.data("set_material", args);
    let (after, _, back) = t.after_undo(3, "", "None");
    let mut blue: Vec<Value> = [0x33, 0x66, 0xFF].iter().map(|v| json!(round(srgb_to_linear(f64::from(*v) / 255.0), 4))).collect();
    blue.push(json!(1.0));
    let blue = Value::Array(blue);
    let m = at(&s1, "materials").get("MCP Blue").cloned().unwrap_or(json!({}));
    let slots = |state: &Value, name: &str| at(at(at(state, "objects"), name), "materials").clone();
    let assigned = Value::Array(
        at(&d1, "assigned")
            .as_array()
            .into_iter()
            .flatten()
            .map(|a| json!([at(a, "object"), at(a, "action"), at(a, "previous")]))
            .collect(),
    );
    let ok = *at(&d1, "created") == json!(true)
        && py_eq(&get(&m, "base_color"), &blue)
        && py_eq(&get(&m, "roughness"), &json!(0.3))
        && py_eq(&get(&m, "diffuse_color"), &blue)
        && py_eq(&assigned, &json!([["Cube", "replaced", "Material"], ["Plain Ball", "added", null]]))
        && py_eq(&slots(&s1, "Cube"), &json!(["MCP Blue"]))
        && py_eq(&slots(&s1, "Plain Ball"), &json!(["MCP Blue"]));
    t.check("set_material creates a Principled material ('#rrggbb' as sRGB) and puts it in the one slot, or \
        a new slot, as Blender reads it (rule B10)", ok, json!([d1, m]));
    let actions = Value::Array(
        at(&d2, "assigned").as_array().into_iter().flatten().map(|a| at(a, "action").clone()).collect(),
    );
    let ok = *at(&d2, "created") == json!(false)
        && py_eq(&actions, &json!(["already_assigned", "already_assigned"]))
        && py_eq(at(at(at(&after, "materials"), "MCP Blue"), "nodes"), &get(&m, "nodes"))
        && py_eq(&slots(&after, "Cube"), &json!(["MCP Blue"]))
        && py_eq(&slots(&after, "Plain Ball"), &json!(["MCP Blue"]));
    t.check("the same set_material again adds no node and no slot (rule B10)", ok, d2);
    t.check("undo takes set_material back, the material too (rule B6)", py_eq(&back, &s0),
        first(diff(&s0, &back, ""), 8));

    let s0 = t.state();
    let glow = t.data("set_material", json!({"material": "Glow", "emission_color": [1, 0.5, 0]}));
    let slot = t.data("set_material", json!({"material": "Custom Mat", "objects": ["Multi Slot"], "slot": 0}));
    let (after, _, back) = t.after_undo(2, "", "None");
    let strength = get(&at(&glow, "changed").get("emission_strength").cloned().unwrap_or(json!({})), "after");
    let ok = py_eq(&strength, &json!(1.0))
        && truthy(&get(&glow, "notes"))
        && py_eq(at(at(at(&after, "materials"), "Glow"), "emission_strength"), &json!(1.0))
        && py_eq(&slots(&after, "Multi Slot"), &json!(["Custom Mat", "Custom Mat"]))
        && is(at(nth(at(&slot, "assigned"), 0), "previous"), "Shared Mat");
    t.check("an emission colour with strength 0 gets strength 1 and a note; a material of its own setup is \
        assigned into the slot asked (rule B10)", ok, json!([glow, slot]));
    t.check("undo takes them back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    let cases = [
        (json!({"material": "Shared Mat", "objects": ["Multi Slot"]}), vec!["give slot"]),
        (json!({"material": "Shared Mat", "objects": ["Multi Slot"], "slot": 5}), vec!["does not exist"]),
        (json!({"material": "Custom Mat", "base_color": [1, 0, 0]}), vec!["its own node setup"]),
        (json!({"material": "Fresh", "objects": ["Light"]}), vec!["has no materials"]),
        (json!({"material": "Fresh", "base_color": [1, 0, 0, 0.5], "alpha": 0.5}), vec!["not both"]),
    ];
    let results: Vec<_> = cases.into_iter().map(|(a, w)| t.refused("set_material", a, &w)).collect();
    let now = t.state();
    let (all, failed) = refusals(&results, 4);
    t.check("set_material refuses unclear slots, custom node setups, objects without materials; nothing \
        changes and no material is left behind (rules B6 and B10)", all && py_eq(&now, &s0), failed);
}

fn framing(t: &mut Tester) {
    let s0 = t.state();
    let d = t.data("frame_camera", json!({"camera": "Camera", "objects": ["Cube", "Scaled Box"]}));
    let (after, framed, back) = t.after_undo(1, FRAMED, "_framed(\"Camera\", [\"Cube\", \"Scaled Box\"])");
    let (x, y) = (at(&framed, "x"), at(&framed, "y"));
    let (x0, x1, y0, y1) = (num(nth(x, 0)), num(nth(x, 1)), num(nth(y, 0)), num(nth(y, 1)));
    let span = (x1 - x0).max(y1 - y0);
    let inside = x0 >= 0.0 && y0 >= 0.0 && x1 <= 1.0 && y1 <= 1.0;
    t.check("frame_camera frames the objects: all in view, filling it, at the render's aspect (rule B10)",
        inside && span > 0.8 && num(at(&framed, "z_min")) > 0.0 && is(at(&d, "mode"), "frame"),
        json!({"framed": framed, "span": span}));
    let views = at(&framed, "views").clone();
    t.check("frame_camera makes it the scene camera and the viewport looks through it (rule B10)",
        is(at(&after, "scene_camera"), "Camera") && contains(&views, &json!("CAMERA"))
            && *at(&d, "viewport_looks_through") == json!(true),
        views);
    t.check("one undo takes the camera move back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    let s0 = t.state();
    let d = t.data("frame_camera", json!({"camera": "Light", "objects": ["Cube"]}));
    let (after, aim, back) = t.after_undo(1, AIM, "_aim(\"Light\", \"Cube\")");
    t.check("frame_camera aims a light (mode aim) without making it the scene camera (rule B10)",
        is(at(&d, "mode"), "aim") && num(&aim) > 0.9999
            && py_eq(at(&after, "scene_camera"), at(&s0, "scene_camera")),
        json!([d, aim]));
    t.check("undo takes the aim back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
    let cases = [
        (json!({"camera": "Light", "objects": ["Cube"], "mode": "frame"}), vec!["only mode aim"]),
        (json!({"camera": "Cube", "objects": ["Light"]}), vec!["give a camera"]),
        (json!({"camera": "Light", "objects": ["Cube"], "set_scene_camera": true}), vec!["only a camera"]),
    ];
    let results: Vec<_> = cases.into_iter().map(|(a, w)| t.refused("frame_camera", a, &w)).collect();
    let now = t.state();
    let (all, failed) = refusals(&results, 4);
    t.check("frame_camera refuses what it cannot do; nothing moves (rules B6 and B10)",
        all && py_eq(&now, &s0), failed);
}

// ---------------------------------------------------------------- B6: failed calls, Object Mode

fn failures(t: &mut Tester) {
    let s_before = t.state();
    t.data("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}));
    let s1 = t.state();
    let cases = [
        ("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [5, 5, 5]},
            {"path": "render.engine", "value": "NOPE"}]}), vec!["NOPE"]),
        ("create_object", json!({"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}), vec![]),
        ("rename_items", json!({"renames": [{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}]}), vec![]),
        ("set_material", json!({"material": "Fresh Mat", "base_color": [1, 0, 0], "objects": ["Cube", "Multi Slot"]}),
            vec!["give slot"]),
        ("frame_camera", json!({"camera": "Light", "mode": "frame", "objects": ["Cube"]}), vec![]),
    ];
    let results: Vec<_> = cases.into_iter().map(|(n, a, w)| t.refused(n, a, &w)).collect();
    let s2 = t.state();
    let back = t.state_after(3);
    let (all, failed) = refusals(&results, 3);
    t.check("a call that fails part-way takes back what it did: nothing changes (rule B6)",
        all && py_eq(&s2, &s1), json!([failed, first(diff(&s1, &s2, ""), 6)]));
    t.check("failed calls leave no undo step: three undos reach the state before the last change (rule B6)",
        py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
    let mode = t.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode");
    let r1 = t.refused_with("create_object", json!({"kind": "cube"}), &["Object Mode"], "failed");
    let r2 = t.refused_with("set_material", json!({"material": "X", "objects": ["Cube"]}), &["Object Mode"], "failed");
    let mode2 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
    t.check("in Edit Mode the tools refuse with a clear reason (rule B6)",
        is(&mode, "EDIT_MESH") && r1.0 && r2.0 && is(&mode2, "OBJECT"),
        json!([mode, [r1.0, r1.1], [r2.0, r2.1], mode2]));
}

// ---------------------------------------------------------------- B11, B2

fn render(t: &mut Tester, truth: &Value) {
    let folder = t.inst.folder.clone();
    let s0 = t.state();
    let eevee = folder.join("render-eevee.png");
    let r = t.tool("render_image", json!({"file": path_text(&eevee), "engine": "eevee", "width": 320,
        "samples": 4, "camera": "Camera"}));
    let shown = images(&r);
    let d = if is_error(&r) { json!({}) } else { data_of(&r) };
    let size = if eevee.is_file() { png_size(&fs::read(&eevee).unwrap_or_default()) } else { None };
    let preview = shown.first().and_then(|i| jpeg_size(&b64decode(at(i, "data").as_str().unwrap_or_default())));
    let s1 = t.state();
    let ok = size == Some((320, 180))
        && py_eq(&get(&d, "width"), &json!(320))
        && py_eq(&get(&d, "height"), &json!(180))
        && preview.is_some_and(|p| py_eq(&json!([p.0, p.1]), &get(&d, "preview")))
        && is(&get(&d, "engine"), "BLENDER_EEVEE")
        && py_eq(&get(&d, "samples"), &json!(4));
    let shown_d = if truthy(&d) { d.clone() } else { json!(clip(&text_of(&r), 400)) };
    t.check("render_image renders EEVEE into a new PNG at the size asked, keeping the aspect ratio, with a \
        preview of the same picture (rule B11)", ok, json!([size, preview, shown_d]));
    let compositor = get(truth, "file_output");
    let written: Vec<String> = match compositor.as_str() {
        Some(dir) if !dir.is_empty() && Path::new(dir).is_dir() => fs::read_dir(dir)
            .map(|e| e.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect())
            .unwrap_or_default(),
        _ => Vec::new(),
    };
    let notes = get(&d, "notes");
    let said = notes.as_array().into_iter().flatten().any(|n| py_str(n).contains("compositor"));
    t.check("the compositor's File Output node wrote nothing: render_image turned the compositor off and \
        said so (rule B11)", !compositor.is_null() && written.is_empty() && said, json!([compositor, written, notes]));
    t.check("the scene's render settings and camera are as before (rule B11)", py_eq(&s1, &s0),
        first(diff(&s0, &s1, ""), 8));

    let cycles = folder.join("render-cycles.jpg");
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
    let base = Instant::now();
    let inst = t.inst;
    let (r, t0, t1) = std::thread::scope(|s| {
        s.spawn(|| watch_presence(inst, &stop, &seen, base));
        let t0 = base.elapsed().as_secs_f64();
        let r = t.tool("render_image", json!({"file": path_text(&cycles), "engine": "cycles", "max_seconds": 8}));
        let t1 = base.elapsed().as_secs_f64();
        stop.store(true, Ordering::Relaxed);
        (r, t0, t1)
    });
    let seen = seen.into_inner().unwrap_or_default();
    let d = if is_error(&r) { json!({}) } else { data_of(&r) };
    let size = if cycles.is_file() { jpeg_size(&fs::read(&cycles).unwrap_or_default()) } else { None };
    let during: Vec<&(f64, Value)> = seen.iter().filter(|(t, _)| t0 <= *t && *t <= t1).collect();
    let gaps: Vec<f64> = seen
        .windows(2)
        .filter(|w| w[0].0 >= t0 - 6.0 && w[1].0 <= t1 + 1.0)
        .map(|w| round(w[1].0 - w[0].0, 2))
        .collect();
    let seconds = d.get("seconds").map_or(0.0, num);
    let ok = size == Some((640, 360))
        && py_eq(&get(&d, "max_seconds"), &json!(8))
        && (6.0..=30.0).contains(&seconds)
        && py_eq(&get(&d, "samples"), &json!(1000000));
    let shown_d = if truthy(&d) { d.clone() } else { json!(clip(&text_of(&r), 400)) };
    t.check("render_image stops Cycles at max_seconds and writes a JPEG at the scene's size (rule B11)", ok,
        json!([size, shown_d]));
    let busy = during.iter().any(|(_, b)| truthy(b));
    let fresh = !gaps.is_empty() && gaps.iter().copied().fold(f64::MIN, f64::max) < 7.5;
    t.check("during the render the presence stays fresh and says busy (rule B2)", busy && fresh,
        json!({"seconds": round(t1 - t0, 1), "beats": during.len(), "gaps": gaps}));
    let s2 = t.state();
    t.check("after Cycles the render settings are as before, time limit and samples included (rule B11)",
        py_eq(&s2, &s0), first(diff(&s0, &s2, ""), 8));

    let modified = |p: &Path| fs::metadata(p).and_then(|m| m.modified()).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
    let mtime = modified(&eevee);
    let x_png = folder.join("x.png");
    let cases = [
        (json!({"file": path_text(&eevee)}), vec!["never overwrites"]),
        (json!({"file": "render.png"}), vec!["absolute"]),
        (json!({"file": path_text(&folder.join("..").join("x.png"))}), vec!["'..'"]),
        (json!({"file": path_text(&folder.join("nope").join("x.png"))}), vec!["does not exist"]),
        (json!({"file": path_text(&folder.join("x.bmp"))}), vec![".png"]),
        (json!({"file": path_text(&x_png), "camera": "Cube"}), vec!["not a camera"]),
    ];
    let results: Vec<_> = cases.into_iter().map(|(a, w)| t.refused("render_image", a, &w)).collect();
    let (all, failed) = refusals(&results, 4);
    t.check("render_image refuses an existing file, relative paths, '..', missing folders, other formats and \
        non-cameras (rule B11)", all && modified(&eevee) == mtime && !x_png.exists(), failed);
    let d = t.data("render_image", json!({"engine": "workbench", "samples": 8}));
    let renders = folder.join("renders");
    let file = py_str(at(&d, "file"));
    let parent = Path::new(&file).parent().map(path_text).unwrap_or_default();
    let ok = normcase(&parent) == normcase(&path_text(&renders))
        && Path::new(&file).is_file()
        && at(&d, "samples").is_null()
        && truthy(&get(&d, "notes"));
    t.check("without file the image goes to renders/ next to the .blend; Workbench ignores samples with a \
        note (rule B11)", ok, d);
}

// ---------------------------------------------------------------- background mode

fn background(t: &mut Tester, truth: &Value) {
    check_scene(t, truth);
    let d = t.data("create_object", json!({"kind": "camera", "name": "BG Cam", "location": [6, -6, 4]}));
    let f = t.data("frame_camera", json!({"camera": "BG Cam", "objects": ["Cube"]}));
    let state = t.state();
    let ok = is(at(&d, "name"), "BG Cam")
        && contains(at(&state, "objects"), &json!("BG Cam"))
        && is(at(&state, "scene_camera"), "BG Cam")
        && *at(&f, "viewport_looks_through") == json!(false);
    t.check("without a window create_object and frame_camera work, and no viewport is touched (rules B7 and \
        B10)", ok, json!([d, f]));
    let out = t.inst.folder.join("render-background.png");
    let r = t.tool("render_image", json!({"file": path_text(&out), "engine": "workbench", "width": 200}));
    let size = if out.is_file() { png_size(&fs::read(&out).unwrap_or_default()) } else { None };
    // 200 * 360 / 640 = 112.5, which Python's round() (and Blender's) takes to the even 112
    t.check("without a window render_image renders (rule B11)", !is_error(&r) && size == Some((200, 112)),
        json!([size, clip(&text_of(&r), 300)]));
}

fn window_run(run: &mut Run, version: &str) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", "accept_item4b");
    let listed = client.call("tools/list", json!({}), 90.0);
    let names: Vec<Value> =
        at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect();
    run.check(&format!("{label}: tools/list gives the 14 Blender tools (rule S9)"), names == tool_names(), json!(names));
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("check_scene", |t| check_scene(t, &truth));
    if !allow_python(run, &inst, &label) {
        client.close();
        return;
    }
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("check_scene read-only", check_scene_reads_only);
    t.group("create_object", create);
    t.group("set_properties", properties);
    t.group("rename_items", renames);
    t.group("set_material", materials);
    t.group("frame_camera", framing);
    t.group("failed calls", failures);
    t.group("render_image", |t| render(t, &truth));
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
    let client = Client::new(&root, &run.dir.join("server-background.txt"), "blender", "accept_item4b");
    let label = format!("background Blender {}", py_str(at(&truth, "version")));
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("background", |t| background(t, &truth));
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
    let mut run = Run::new("item4b", &scene());
    run.guarded(true, |run| {
        if only.iter().any(|o| o == "window") {
            for v in &versions {
                window_run(run, v); // one at a time: each renders
            }
        }
        if only.iter().any(|o| o == "background") {
            background_phase(run, versions.last().expect("a version"));
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn check_scene_items_are_keyed_and_sorted() {
        let items = json!([{"kind": "meshes", "name": "Orphan Mesh"}, {"kind": "materials", "name": "Unused Mat"}]);
        assert_eq!(keys(&items), json!([["materials", "Unused Mat"], ["meshes", "Orphan Mesh"]]));
        assert_eq!(keys(&json!([{"object": "Wire Thing"}, {"object": "Open Plane"}])), json!(["Open Plane", "Wire Thing"]));
    }

    #[test]
    fn blue_is_the_srgb_colour_blender_reads() {
        // round(srgb_to_linear(v / 255.0), 4) in Python for 0x33, 0x66, 0xFF
        let got: Vec<f64> = [0x33, 0x66, 0xFF].iter().map(|v| round(srgb_to_linear(f64::from(*v) / 255.0), 4)).collect();
        assert_eq!(got, [0.0331, 0.1329, 1.0]);
        assert!(blender_kinds().iter().any(|k| k == "point_light") && blender_kinds().len() > MESH_KINDS.len());
    }
}
