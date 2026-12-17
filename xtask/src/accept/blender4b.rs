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
//! are compared before and after. Writes work/blender-runs/item4b-<time>/check.json.
//!
//! Undo bookkeeping: run_blender_python pushes an undo step of its own after its code, so a read is one step, a tool
//! call one step, and a failed call none. after_undo() reads the state and then undoes inside one call, before its
//! own step.

use super::blender_options;
use super::blender3::{exit, tool_names};
use crate::catalog;
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::{
    at, b64decode, clip, contains, data_of, get, images, is_error, jpeg_size, normcase, nth, panic_text, png_size,
    py_eq, py_sorted, py_str, round, text_of, truthy, wait_until,
};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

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

// The scene as Blender reads it, for comparing before and after (planted orphans left out: whether Blender's undo
// keeps blocks with no users is not what these checks are about).
const STATE: &str = r#"
def _r(v):
    return [round(x, 4) + 0.0 for x in v]

def _state():
    s, L = C.scene, C.view_layer
    out = {"objects": {}, "materials": {}, "scene_camera": s.camera.name if s.camera else None,
           "active": L.objects.active.name if L.objects.active else None, "mode": C.mode}
    for o in s.objects:
        out["objects"][o.name] = {
            "type": o.type, "data": o.data.name if o.data else None, "world": _r(o.matrix_world.translation),
            "rotation": _r(o.matrix_world.to_euler()), "scale": _r(o.scale),
            "parent": o.parent.name if o.parent else None, "hide": o.hide_get(), "hide_render": o.hide_render,
            "materials": [m.material.name if m.material else None for m in o.material_slots],
            "selected": o.select_get()}
    for m in D.materials:
        if m.name == "Unused Mat":
            continue
        p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.node_tree else None
        out["materials"][m.name] = {
            "users": m.users, "nodes": len(m.node_tree.nodes) if m.node_tree else 0,
            "base_color": _r(p.inputs["Base Color"].default_value) if p else None,
            "roughness": round(p.inputs["Roughness"].default_value, 4) if p else None,
            "emission_strength": round(p.inputs["Emission Strength"].default_value, 4) if p else None,
            "diffuse_color": _r(m.diffuse_color)}
    out["meshes"] = sorted(k for k in D.meshes.keys() if k != "Orphan Mesh")
    for kind in ("cameras", "lights", "collections"):
        out[kind] = sorted(getattr(D, kind).keys())
    out["images"] = sorted(i.name for i in D.images if i.source != "VIEWER")
    out["energy"] = {l.name: round(l.energy, 4) for l in D.lights}
    out["lens"] = {c.name: round(c.lens, 4) for c in D.cameras}
    r, i = s.render, s.render.image_settings
    out["render"] = {"engine": r.engine, "res": [r.resolution_x, r.resolution_y, r.resolution_percentage],
                     "format": [i.file_format, i.color_mode, i.color_depth, i.quality],
                     "compositing": r.use_compositing, "sequencer": r.use_sequencer,
                     "cycles": [round(s.cycles.time_limit, 3), s.cycles.samples], "eevee": s.eevee.taa_render_samples}
    return out
"#;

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

pub fn scene() -> PathBuf {
    util::root().join("tests").join("blender").join("item4b_scene.py")
}

/// The kinds create_object offers (its schema's enum).
fn blender_kinds() -> Vec<String> {
    let tools = catalog::tools("blender");
    let create = tools.iter().find(|t| t["name"] == "create_object").expect("create_object");
    let kinds = at(at(at(at(create, "inputSchema"), "properties"), "kind"), "enum");
    kinds.as_array().expect("an enum").iter().map(|k| k.as_str().expect("a kind").to_string()).collect()
}

fn srgb_to_linear(c: f64) -> f64 {
    if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) }
}

/// Where two states differ, as short lines.
pub fn diff(a: &Value, b: &Value, path: &str) -> Vec<String> {
    if let (Value::Object(x), Value::Object(y)) = (a, b) {
        let names: BTreeSet<&String> = x.keys().chain(y.keys()).collect();
        let mut out = Vec::new();
        for k in names {
            match (x.get(k), y.get(k)) {
                (Some(p), Some(q)) => out.extend(diff(p, q, &format!("{path}{k}."))),
                (None, _) => out.push(format!("{path}{k}: only after")),
                (_, None) => out.push(format!("{path}{k}: only before")),
            }
        }
        return out;
    }
    if py_eq(a, b) { Vec::new() } else { vec![format!("{}: {a} -> {b}", path.strip_suffix('.').unwrap_or(path))] }
}

/// The first `n` lines, as a list.
fn first(lines: Vec<String>, n: usize) -> Value {
    json!(lines.into_iter().take(n).collect::<Vec<_>>())
}

/// check_scene items by what they name, sorted: [kind, name] of a data block, else the object.
fn keys(items: &Value) -> Value {
    let items = items.as_array().cloned().unwrap_or_default();
    py_sorted(items.iter().map(|i| {
        if i.get("kind").is_some() { json!([at(i, "kind"), at(i, "name")]) } else { at(i, "object").clone() }
    }))
}

fn close(a: &Value, b: &Value, tolerance: f64) -> bool {
    let (x, y) = (a.as_array().cloned().unwrap_or_default(), b.as_array().cloned().unwrap_or_default());
    x.len() == y.len() && x.iter().zip(&y).all(|(p, q)| (num(p) - num(q)).abs() <= tolerance)
}

/// A number the checks go on with; anything else ends the group, as Python's TypeError would.
fn num(v: &Value) -> f64 {
    match v {
        Value::Bool(b) => f64::from(u8::from(*b)),
        _ => v.as_f64().unwrap_or_else(|| panic!("not a number: {}", clip(&v.to_string(), 300))),
    }
}

/// `v == "text"`
fn is(v: &Value, text: &str) -> bool {
    v.as_str() == Some(text)
}

/// Every refusal held, and the texts of those that did not (the first `n`).
fn refusals(results: &[(bool, String)], n: usize) -> (bool, Value) {
    let failed: Vec<&String> = results.iter().filter(|(ok, _)| !ok).map(|(_, t)| t).take(n).collect();
    (results.iter().all(|(ok, _)| *ok), json!(failed))
}

fn path_text(p: &Path) -> String {
    p.display().to_string()
}

/// The checks against one Blender, through one client.
struct Tester<'a> {
    run: &'a mut Run,
    client: &'a Client,
    inst: &'a Instance,
    label: String,
}

impl Tester<'_> {
    fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        let name = format!("{}: {name}", self.label);
        self.run.check(&name, ok, detail)
    }

    /// One group of checks; one that stops part-way is a failed check, and the other groups still run.
    fn group(&mut self, name: &str, f: impl FnOnce(&mut Self)) {
        if let Err(payload) = catch_unwind(AssertUnwindSafe(|| f(self))) {
            self.check(&format!("{name} ran to its end"), false, json!(clip(&panic_text(&*payload), 1000)));
        }
    }

    fn tool(&self, name: &str, arguments: Value) -> Value {
        self.client.tool_with(name, arguments, 120.0, None).0
    }

    /// A call's data; a failed call ends the group.
    fn data(&self, name: &str, arguments: Value) -> Value {
        let r = self.tool(name, arguments.clone());
        if is_error(&r) {
            panic!("Problem: {name} {arguments}: {}", clip(&text_of(&r), 600));
        }
        data_of(&r)
    }

    /// The value of Python run in Blender.
    fn py(&self, code: &str) -> Value {
        let r = self.tool("run_blender_python", json!({"code": code}));
        if is_error(&r) {
            panic!("Problem: run_blender_python: {}", clip(&text_of(&r), 800));
        }
        at(&data_of(&r), "value").clone()
    }

    fn state(&self) -> Value {
        self.state_after(0)
    }

    /// The state after `undo` undo steps.
    fn state_after(&self, undo: usize) -> Value {
        self.py(&format!("{}{STATE}\n_state()", "bpy.ops.ed.undo()\n".repeat(undo)))
    }

    /// (state, value of `expression`, state after `steps` undos), read in one call before its own undo step.
    fn after_undo(&self, steps: usize, setup: &str, expression: &str) -> (Value, Value, Value) {
        let undo = "bpy.ops.ed.undo()\n".repeat(steps);
        let v = self.py(&format!("{STATE}{setup}\n_a = _state()\n_x = {expression}\n{undo}[_a, _x, _state()]"));
        (nth(&v, 0).clone(), nth(&v, 1).clone(), nth(&v, 2).clone())
    }

    /// The call fails with `code` and all of `words` in its text; (that, the text's start).
    fn refused_with(&self, name: &str, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
        let r = self.tool(name, arguments);
        let t = text_of(&r);
        (is_error(&r) && t.contains(code) && words.iter().all(|w| t.contains(w)), clip(&t, 300))
    }

    fn refused(&self, name: &str, arguments: Value, words: &[&str]) -> (bool, String) {
        self.refused_with(name, arguments, words, "invalid_arguments")
    }

    // ------------------------------------------------------------ B12

    fn check_scene(&mut self, truth: &Value) {
        let r = self.tool("check_scene", json!({}));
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
        self.check("check_scene finds each planted problem and what Blender's startup file leaves unused, nothing \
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
        self.check("check_scene's counts and details: negative scale, open and wire edges, paths as stored \
            (rule B12)", counted && detail_ok, detail);
        let r = self.tool("check_scene", json!({"checks": ["unapplied_scale"], "max_items": 1}));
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
        self.check("check_scene runs only the checks asked for and cuts lists at max_items (rule B12)", ok, c);
    }

    fn check_scene_reads_only(&mut self) {
        let before = self.state();
        self.tool("check_scene", json!({}));
        let after = self.state();
        let detail = first(diff(&before, &after, ""), 8);
        self.check("check_scene changes nothing (rule B12)", py_eq(&before, &after), detail);
    }

    // ------------------------------------------------------------ B6, B7

    fn create(&mut self) {
        let s0 = self.state();
        let d = self.data("create_object", json!({"kind": "cube", "name": "MCP Box", "location": [0, 3, 1], "size": 1}));
        let (after, _, back) = self.after_undo(1, "", "None");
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
        self.check("create_object adds a cube of the size asked where asked, alone selected and active, as Blender \
            reads it (rule B7)", ok, json!({"tool": d, "blender": bx, "selected": selected}));
        self.check("one undo takes create_object back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));

        let menu = self.py(ADD_MENU);
        let s0 = self.state();
        let mut made = Map::new();
        for (i, kind) in blender_kinds().iter().enumerate() {
            let location = json!([3.0 * i as f64 - 18.0, -10.0, 1.0]);
            made.insert(kind.clone(), self.data("create_object", json!({"kind": kind, "location": location})));
        }
        let n = made.len();
        let made = Value::Object(made);
        let names: Vec<Value> = MESH_KINDS.iter().map(|k| at(at(&made, k), "name").clone()).collect();
        let expression = SHAPES.replace("%s", &Value::Array(names).to_string());
        let (after, shapes, back) = self.after_undo(n, "", &expression);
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
        self.check("create_object makes every kind as the Add menu does: mesh counts, size, UV map, light power, \
            lens (rule B7)", problems.is_empty(), first(problems, 8));
        let cube = at(at(&made, "cube"), "name").clone();
        self.check("a name in use gets Blender's suffix, and the result says so (rule B7)",
            is(&cube, "Cube.001") && taken.is_empty(), json!([cube, taken]));
        self.check(&format!("{n} undos take back {n} create_object calls (rule B6)"), py_eq(&back, &s0),
            first(diff(&s0, &back, ""), 8));

        let s0 = self.state();
        let cam = self.data("create_object", json!({"kind": "camera", "name": "MCP Cam", "location": [0, -8, 3],
            "aim_at": "Cube", "lens": 35}));
        let empty = self.data("create_object", json!({"kind": "empty", "name": "MCP Empty", "location": [2, 2, 2],
            "parent": "Cube", "size": 1}));
        let lamp = self.data("create_object", json!({"kind": "point_light", "name": "MCP Lamp", "location": [0, 0, 5],
            "energy": 250, "color": [1, 0.5, 0.25]}));
        let (after, aim, back) = self.after_undo(3, AIM, "_aim(\"MCP Cam\", \"Cube\")");
        let e = at(&after, "objects").get("MCP Empty").cloned().unwrap_or(json!({}));
        let ok = num(&aim) > 0.9999
            && py_eq(&get(at(&after, "lens"), "MCP Cam"), &json!(35.0))
            && is(&get(&e, "parent"), "Cube")
            && py_eq(&get(&e, "world"), &json!([2.0, 2.0, 2.0]))
            && is(at(&empty, "parent"), "Cube")
            && py_eq(&get(at(&after, "energy"), "MCP Lamp"), &json!(250.0))
            && py_eq(at(at(&lamp, "light"), "color"), &json!([1.0, 0.5, 0.25]))
            && py_eq(at(at(&cam, "camera"), "lens"), &json!(35.0));
        self.check("create_object's aim_at, parent (keeping the world position), energy, colour and lens (rule B7)",
            ok, json!({"aim": aim, "empty": e, "lamp": get(&lamp, "light")}));
        self.check("undo takes them back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
        let cases = [
            (json!({"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}), vec!["cameras, lights and empties"]),
            (json!({"kind": "cube", "energy": 5}), vec!["energy is only for"]),
            (json!({"kind": "camera", "parent": "No Such"}), vec!["no object named"]),
            (json!({"kind": "camera", "collection": "Nope"}), vec!["no collection named"]),
        ];
        let results: Vec<_> = cases.into_iter().map(|(a, w)| self.refused("create_object", a, &w)).collect();
        let now = self.state();
        let (all, failed) = refusals(&results, 4);
        self.check("create_object refuses bad arguments clearly and adds nothing (rules B6 and B7)",
            all && py_eq(&now, &s0), failed);
    }

    // ------------------------------------------------------------ B8

    fn properties(&mut self) {
        let s0 = self.state();
        let changes = json!([{"object": "Cube", "path": "location[2]", "value": 1.5},
            {"object": "Cube", "path": "rotation_euler", "value": [0, 0, 0.5]},
            {"path": "render.resolution_x", "value": 800},
            {"object": "Light", "path": "data.energy", "value": 500},
            {"path": "render.engine", "value": "CYCLES"},
            {"object": "Cube", "path": "hide_render", "value": true},
            {"object": "Child", "path": "parent", "value": "Cube"},
            {"object": "Plain Ball", "path": "hide", "value": true},
            {"object": "Camera", "path": "data.lens", "value": 0.5}]);
        let d = at(&self.data("set_properties", json!({"changes": changes})), "changes").clone();
        let (after, _, back) = self.after_undo(1, "", "None");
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
        self.check("set_properties sets numbers, array items, arrays, enums, booleans, parent and hide, each \
            reported before and after as Blender reads it (rule B8)", py_eq(&got, &want) && blender,
            json!({"tool": got, "want": want, "blender_ok": blender}));
        let (d0, d1, d8) = (nth(&d, 0), nth(&d, 1), nth(&d, 8));
        let ok = is(at(d0, "unit"), "LENGTH")
            && py_eq(at(d1, "after_degrees"), &json!([0.0, 0.0, 28.6479]))
            && get(d8, "clamped") == json!(true)
            && py_eq(&get(d8, "requested"), &json!(0.5))
            && py_eq(&get(d8, "min"), &json!(1.0));
        self.check("set_properties gives units, degrees for rotations, and Blender's limits when it clamps \
            (rule B8)", ok, json!([d0, d1, d8]));
        self.check("one undo takes all of set_properties back (rule B6)", py_eq(&back, &s0),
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
            cases.into_iter().map(|(c, w)| self.refused("set_properties", json!({"changes": [c]}), &w)).collect();
        let now = self.state();
        let (all, failed) = refusals(&results, 4);
        self.check("set_properties refuses strings, pointers, matrices, read-only properties, unknown enum values \
            (listing the valid ones), wrong lengths, cycles; nothing changes (rules B6 and B8)",
            all && py_eq(&now, &s0), failed);
    }

    // ------------------------------------------------------------ B9

    fn renames(&mut self) {
        let s0 = self.state();
        let renames = json!([{"from": "Cube", "to": "Hero Box"}, {"kind": "material", "from": "Shared Mat", "to": "Paint"}]);
        let statuses = |d: &Value| -> Value {
            Value::Array(at(d, "renames").as_array().into_iter().flatten().map(|r| at(r, "status").clone()).collect())
        };
        let dry = self.data("rename_items", json!({"renames": renames, "dry_run": true}));
        let s1 = self.state();
        self.check("rename_items dry_run reports what would change and changes nothing (rule B9)",
            py_eq(&statuses(&dry), &json!(["would_rename", "would_rename"])) && py_eq(at(&dry, "renamed"), &json!(0))
                && py_eq(&s1, &s0),
            json!([dry, first(diff(&s0, &s1, ""), 4)]));
        let d = self.data("rename_items", json!({"renames": renames}));
        let (after, _, back) = self.after_undo(1, "", "None");
        let (objects, materials) = (at(&after, "objects"), at(&after, "materials"));
        let ok = py_eq(at(&d, "renamed"), &json!(2))
            && contains(objects, &json!("Hero Box"))
            && !contains(objects, &json!("Cube"))
            && contains(materials, &json!("Paint"))
            && !contains(materials, &json!("Shared Mat"))
            && py_eq(&statuses(&d), &json!(["renamed", "renamed"]));
        self.check("rename_items renames objects and materials as the dry run said (rule B9)", ok, d);
        self.check("one undo takes the renames back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
        let cases = [
            (json!([{"from": "Cube", "to": "Camera"}]), vec!["already named"]),
            (json!([{"from": "Cub", "to": "X"}]), vec!["no object named", "Cube"]),
            (json!([{"from": "Cube", "to": "A"}, {"from": "Cube", "to": "B"}]), vec!["renamed twice"]),
            (json!([{"from": "Cube", "to": "A"}, {"from": "Light", "to": "A"}]), vec!["two renames give"]),
            (json!([{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}]), vec!["already named"]),
            (json!([{"kind": "material", "from": "Nope Mat", "to": "X"}]), vec!["no material named"]),
        ];
        let results: Vec<_> =
            cases.into_iter().map(|(r, w)| self.refused("rename_items", json!({"renames": r}), &w)).collect();
        let now = self.state();
        let (all, failed) = refusals(&results, 4);
        self.check("rename_items refuses names in use, unknown names (with similar ones), duplicates; nothing is \
            renamed (rules B6 and B9)", all && py_eq(&now, &s0), failed);
    }

    // ------------------------------------------------------------ B10

    fn materials(&mut self) {
        let s0 = self.state();
        let args = json!({"material": "MCP Blue", "base_color": "#3366ff", "roughness": 0.3, "objects": ["Cube", "Plain Ball"]});
        let d1 = self.data("set_material", args.clone());
        let s1 = self.state();
        let d2 = self.data("set_material", args);
        let (after, _, back) = self.after_undo(3, "", "None");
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
        self.check("set_material creates a Principled material ('#rrggbb' as sRGB) and puts it in the one slot, or \
            a new slot, as Blender reads it (rule B10)", ok, json!([d1, m]));
        let actions = Value::Array(
            at(&d2, "assigned").as_array().into_iter().flatten().map(|a| at(a, "action").clone()).collect(),
        );
        let ok = *at(&d2, "created") == json!(false)
            && py_eq(&actions, &json!(["already_assigned", "already_assigned"]))
            && py_eq(at(at(at(&after, "materials"), "MCP Blue"), "nodes"), &get(&m, "nodes"))
            && py_eq(&slots(&after, "Cube"), &json!(["MCP Blue"]))
            && py_eq(&slots(&after, "Plain Ball"), &json!(["MCP Blue"]));
        self.check("the same set_material again adds no node and no slot (rule B10)", ok, d2);
        self.check("undo takes set_material back, the material too (rule B6)", py_eq(&back, &s0),
            first(diff(&s0, &back, ""), 8));

        let s0 = self.state();
        let glow = self.data("set_material", json!({"material": "Glow", "emission_color": [1, 0.5, 0]}));
        let slot = self.data("set_material", json!({"material": "Custom Mat", "objects": ["Multi Slot"], "slot": 0}));
        let (after, _, back) = self.after_undo(2, "", "None");
        let strength = get(&at(&glow, "changed").get("emission_strength").cloned().unwrap_or(json!({})), "after");
        let ok = py_eq(&strength, &json!(1.0))
            && truthy(&get(&glow, "notes"))
            && py_eq(at(at(at(&after, "materials"), "Glow"), "emission_strength"), &json!(1.0))
            && py_eq(&slots(&after, "Multi Slot"), &json!(["Custom Mat", "Custom Mat"]))
            && is(at(nth(at(&slot, "assigned"), 0), "previous"), "Shared Mat");
        self.check("an emission colour with strength 0 gets strength 1 and a note; a material of its own setup is \
            assigned into the slot asked (rule B10)", ok, json!([glow, slot]));
        self.check("undo takes them back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
        let cases = [
            (json!({"material": "Shared Mat", "objects": ["Multi Slot"]}), vec!["give slot"]),
            (json!({"material": "Shared Mat", "objects": ["Multi Slot"], "slot": 5}), vec!["does not exist"]),
            (json!({"material": "Custom Mat", "base_color": [1, 0, 0]}), vec!["its own node setup"]),
            (json!({"material": "Fresh", "objects": ["Light"]}), vec!["has no materials"]),
            (json!({"material": "Fresh", "base_color": [1, 0, 0, 0.5], "alpha": 0.5}), vec!["not both"]),
        ];
        let results: Vec<_> = cases.into_iter().map(|(a, w)| self.refused("set_material", a, &w)).collect();
        let now = self.state();
        let (all, failed) = refusals(&results, 4);
        self.check("set_material refuses unclear slots, custom node setups, objects without materials; nothing \
            changes and no material is left behind (rules B6 and B10)", all && py_eq(&now, &s0), failed);
    }

    fn framing(&mut self) {
        let s0 = self.state();
        let d = self.data("frame_camera", json!({"camera": "Camera", "objects": ["Cube", "Scaled Box"]}));
        let (after, framed, back) = self.after_undo(1, FRAMED, "_framed(\"Camera\", [\"Cube\", \"Scaled Box\"])");
        let (x, y) = (at(&framed, "x"), at(&framed, "y"));
        let (x0, x1, y0, y1) = (num(nth(x, 0)), num(nth(x, 1)), num(nth(y, 0)), num(nth(y, 1)));
        let span = (x1 - x0).max(y1 - y0);
        let inside = x0 >= 0.0 && y0 >= 0.0 && x1 <= 1.0 && y1 <= 1.0;
        self.check("frame_camera frames the objects: all in view, filling it, at the render's aspect (rule B10)",
            inside && span > 0.8 && num(at(&framed, "z_min")) > 0.0 && is(at(&d, "mode"), "frame"),
            json!({"framed": framed, "span": span}));
        let views = at(&framed, "views").clone();
        self.check("frame_camera makes it the scene camera and the viewport looks through it (rule B10)",
            is(at(&after, "scene_camera"), "Camera") && contains(&views, &json!("CAMERA"))
                && *at(&d, "viewport_looks_through") == json!(true),
            views);
        self.check("one undo takes the camera move back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
        let s0 = self.state();
        let d = self.data("frame_camera", json!({"camera": "Light", "objects": ["Cube"]}));
        let (after, aim, back) = self.after_undo(1, AIM, "_aim(\"Light\", \"Cube\")");
        self.check("frame_camera aims a light (mode aim) without making it the scene camera (rule B10)",
            is(at(&d, "mode"), "aim") && num(&aim) > 0.9999
                && py_eq(at(&after, "scene_camera"), at(&s0, "scene_camera")),
            json!([d, aim]));
        self.check("undo takes the aim back (rule B6)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 8));
        let cases = [
            (json!({"camera": "Light", "objects": ["Cube"], "mode": "frame"}), vec!["only mode aim"]),
            (json!({"camera": "Cube", "objects": ["Light"]}), vec!["give a camera"]),
            (json!({"camera": "Light", "objects": ["Cube"], "set_scene_camera": true}), vec!["only a camera"]),
        ];
        let results: Vec<_> = cases.into_iter().map(|(a, w)| self.refused("frame_camera", a, &w)).collect();
        let now = self.state();
        let (all, failed) = refusals(&results, 4);
        self.check("frame_camera refuses what it cannot do; nothing moves (rules B6 and B10)",
            all && py_eq(&now, &s0), failed);
    }

    // ------------------------------------------------------------ B6: failed calls, Object Mode

    fn failures(&mut self) {
        let s_before = self.state();
        self.data("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}));
        let s1 = self.state();
        let cases = [
            ("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [5, 5, 5]},
                {"path": "render.engine", "value": "NOPE"}]}), vec!["NOPE"]),
            ("create_object", json!({"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}), vec![]),
            ("rename_items", json!({"renames": [{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}]}), vec![]),
            ("set_material", json!({"material": "Fresh Mat", "base_color": [1, 0, 0], "objects": ["Cube", "Multi Slot"]}),
                vec!["give slot"]),
            ("frame_camera", json!({"camera": "Light", "mode": "frame", "objects": ["Cube"]}), vec![]),
        ];
        let results: Vec<_> = cases.into_iter().map(|(n, a, w)| self.refused(n, a, &w)).collect();
        let s2 = self.state();
        let back = self.state_after(3);
        let (all, failed) = refusals(&results, 3);
        self.check("a call that fails part-way takes back what it did: nothing changes (rule B6)",
            all && py_eq(&s2, &s1), json!([failed, first(diff(&s1, &s2, ""), 6)]));
        self.check("failed calls leave no undo step: three undos reach the state before the last change (rule B6)",
            py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
        let mode = self.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode");
        let r1 = self.refused_with("create_object", json!({"kind": "cube"}), &["Object Mode"], "failed");
        let r2 = self.refused_with("set_material", json!({"material": "X", "objects": ["Cube"]}), &["Object Mode"], "failed");
        let mode2 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
        self.check("in Edit Mode the tools refuse with a clear reason (rule B6)",
            is(&mode, "EDIT_MESH") && r1.0 && r2.0 && is(&mode2, "OBJECT"),
            json!([mode, [r1.0, r1.1], [r2.0, r2.1], mode2]));
    }

    // ------------------------------------------------------------ B11, B2

    fn render(&mut self, truth: &Value) {
        let folder = self.inst.folder.clone();
        let s0 = self.state();
        let eevee = folder.join("render-eevee.png");
        let r = self.tool("render_image", json!({"file": path_text(&eevee), "engine": "eevee", "width": 320,
            "samples": 4, "camera": "Camera"}));
        let shown = images(&r);
        let d = if is_error(&r) { json!({}) } else { data_of(&r) };
        let size = if eevee.is_file() { png_size(&fs::read(&eevee).unwrap_or_default()) } else { None };
        let preview = shown.first().and_then(|i| jpeg_size(&b64decode(at(i, "data").as_str().unwrap_or_default())));
        let s1 = self.state();
        let ok = size == Some((320, 180))
            && py_eq(&get(&d, "width"), &json!(320))
            && py_eq(&get(&d, "height"), &json!(180))
            && preview.is_some_and(|p| py_eq(&json!([p.0, p.1]), &get(&d, "preview")))
            && is(&get(&d, "engine"), "BLENDER_EEVEE")
            && py_eq(&get(&d, "samples"), &json!(4));
        let shown_d = if truthy(&d) { d.clone() } else { json!(clip(&text_of(&r), 400)) };
        self.check("render_image renders EEVEE into a new PNG at the size asked, keeping the aspect ratio, with a \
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
        self.check("the compositor's File Output node wrote nothing: render_image turned the compositor off and \
            said so (rule B11)", !compositor.is_null() && written.is_empty() && said, json!([compositor, written, notes]));
        self.check("the scene's render settings and camera are as before (rule B11)", py_eq(&s1, &s0),
            first(diff(&s0, &s1, ""), 8));

        let cycles = folder.join("render-cycles.jpg");
        let stop = AtomicBool::new(false);
        let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
        let base = Instant::now();
        let inst = self.inst;
        let (r, t0, t1) = std::thread::scope(|s| {
            s.spawn(|| watch_presence(inst, &stop, &seen, base));
            let t0 = base.elapsed().as_secs_f64();
            let r = self.tool("render_image", json!({"file": path_text(&cycles), "engine": "cycles", "max_seconds": 8}));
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
        self.check("render_image stops Cycles at max_seconds and writes a JPEG at the scene's size (rule B11)", ok,
            json!([size, shown_d]));
        let busy = during.iter().any(|(_, b)| truthy(b));
        let fresh = !gaps.is_empty() && gaps.iter().copied().fold(f64::MIN, f64::max) < 7.5;
        self.check("during the render the presence stays fresh and says busy (rule B2)", busy && fresh,
            json!({"seconds": round(t1 - t0, 1), "beats": during.len(), "gaps": gaps}));
        let s2 = self.state();
        self.check("after Cycles the render settings are as before, time limit and samples included (rule B11)",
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
        let results: Vec<_> = cases.into_iter().map(|(a, w)| self.refused("render_image", a, &w)).collect();
        let (all, failed) = refusals(&results, 4);
        self.check("render_image refuses an existing file, relative paths, '..', missing folders, other formats and \
            non-cameras (rule B11)", all && modified(&eevee) == mtime && !x_png.exists(), failed);
        let d = self.data("render_image", json!({"engine": "workbench", "samples": 8}));
        let renders = folder.join("renders");
        let file = py_str(at(&d, "file"));
        let parent = Path::new(&file).parent().map(path_text).unwrap_or_default();
        let ok = normcase(&parent) == normcase(&path_text(&renders))
            && Path::new(&file).is_file()
            && at(&d, "samples").is_null()
            && truthy(&get(&d, "notes"));
        self.check("without file the image goes to renders/ next to the .blend; Workbench ignores samples with a \
            note (rule B11)", ok, d);
    }

    // ------------------------------------------------------------ background mode

    fn background(&mut self, truth: &Value) {
        self.check_scene(truth);
        let d = self.data("create_object", json!({"kind": "camera", "name": "BG Cam", "location": [6, -6, 4]}));
        let f = self.data("frame_camera", json!({"camera": "BG Cam", "objects": ["Cube"]}));
        let state = self.state();
        let ok = is(at(&d, "name"), "BG Cam")
            && contains(at(&state, "objects"), &json!("BG Cam"))
            && is(at(&state, "scene_camera"), "BG Cam")
            && *at(&f, "viewport_looks_through") == json!(false);
        self.check("without a window create_object and frame_camera work, and no viewport is touched (rules B7 and \
            B10)", ok, json!([d, f]));
        let out = self.inst.folder.join("render-background.png");
        let r = self.tool("render_image", json!({"file": path_text(&out), "engine": "workbench", "width": 200}));
        let size = if out.is_file() { png_size(&fs::read(&out).unwrap_or_default()) } else { None };
        // 200 * 360 / 640 = 112.5, which Python's round() (and Blender's) takes to the even 112
        self.check("without a window render_image renders (rule B11)", !is_error(&r) && size == Some((200, 112)),
            json!([size, clip(&text_of(&r), 300)]));
    }
}

/// (when, busy) each time the presence's `updated` changes, until `stop`.
fn watch_presence(inst: &Instance, stop: &AtomicBool, seen: &Mutex<Vec<(f64, Value)>>, base: Instant) {
    let mut last = Value::Null;
    while !stop.load(Ordering::Relaxed) {
        if let Some(p) = inst.presence().filter(truthy) {
            let updated = get(&p, "updated");
            if !py_eq(&updated, &last) {
                last = updated;
                seen.lock().unwrap().push((base.elapsed().as_secs_f64(), get(&p, "busy")));
            }
        }
        std::thread::sleep(Duration::from_millis(100));
    }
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
    let mut t = Tester { run: &mut *run, client: &client, inst: &inst, label: label.clone() };
    t.group("check_scene", |t| t.check_scene(&truth));
    inst.trigger("allow-python");
    if wait_until(|| inst.file("allow-python.done").exists().then_some(()), 10.0, 0.1).is_none() {
        run.check(&format!("{label}: the sidebar switch turns Python on for the checks"), false, json!(""));
        client.close();
        return;
    }
    let mut t = Tester { run: &mut *run, client: &client, inst: &inst, label: label.clone() };
    t.group("check_scene read-only", Tester::check_scene_reads_only);
    t.group("create_object", Tester::create);
    t.group("set_properties", Tester::properties);
    t.group("rename_items", Tester::renames);
    t.group("set_material", Tester::materials);
    t.group("frame_camera", Tester::framing);
    t.group("failed calls", Tester::failures);
    t.group("render_image", |t| t.render(&truth));
    inst.trigger("stop");
    let code = inst.proc.wait(60.0);
    let quit = inst.folder.join("temp").join("quit.blend");
    run.check(&format!("{label} quits; its quit.blend is in the run's temp folder"),
        code.is_some() && quit.is_file() && inst.presence().is_none(), json!(exit(code)));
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
    let mut t = Tester { run: &mut *run, client: &client, inst: &inst, label };
    t.group("background", |t| t.background(&truth));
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
    fn states_differ_as_pythons_diff_says() {
        let a = json!({"objects": {"Cube": {"world": [0.0, 0.0, 0.0]}}, "mode": "OBJECT", "gone": 1});
        let b = json!({"objects": {"Cube": {"world": [0, 0, 1.0]}}, "mode": "OBJECT", "new": 2});
        assert_eq!(diff(&a, &b, ""), ["gone: only before", "new: only after", "objects.Cube.world: [0.0,0.0,0.0] -> [0,0,1.0]"]);
        assert!(diff(&json!({"x": [1, 2.0]}), &json!({"x": [1.0, 2]}), "").is_empty());
    }

    #[test]
    fn check_scene_items_are_keyed_and_sorted() {
        let items = json!([{"kind": "meshes", "name": "Orphan Mesh"}, {"kind": "materials", "name": "Unused Mat"}]);
        assert_eq!(keys(&items), json!([["materials", "Unused Mat"], ["meshes", "Orphan Mesh"]]));
        assert_eq!(keys(&json!([{"object": "Wire Thing"}, {"object": "Open Plane"}])), json!(["Open Plane", "Wire Thing"]));
        assert!(close(&json!([1.0, 2.0005]), &json!([1, 2]), 1e-3) && !close(&json!([1.0]), &json!([1, 2]), 1e-3));
    }

    #[test]
    fn blue_is_the_srgb_colour_blender_reads() {
        // round(srgb_to_linear(v / 255.0), 4) in Python for 0x33, 0x66, 0xFF
        let got: Vec<f64> = [0x33, 0x66, 0xFF].iter().map(|v| round(srgb_to_linear(f64::from(*v) / 255.0), 4)).collect();
        assert_eq!(got, [0.0331, 0.1329, 1.0]);
        assert!(blender_kinds().iter().any(|k| k == "point_light") && blender_kinds().len() > MESH_KINDS.len());
    }
}
