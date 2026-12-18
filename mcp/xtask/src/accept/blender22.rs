// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 22 acceptance, Blender side (protocol/SPEC.md rules B20 and B21, with S16), ported from
//! tests/blender/accept_item22.py (plan item 37).
//!
//! `cargo xtask accept blender 22 [--only window,background] [--versions 5.2,5.3]`
//!
//! window:     each version in turn, never two at once, with a window opened behind other windows, running
//!             tests/blender/item22_scene.py (its known scene, saved as item22.blend in the Blender's run folder, and
//!             what Blender itself does where the checks depend on it: truth.json "probes", kept in the record).
//!             set_modifiers and edit_shader are called through the server; what they did is read back with
//!             run_blender_python (switched on by the scene script's test timer, as the user would), and Blender's
//!             own undo shows what one undo step takes back.
//!             set_modifiers: add (settings, index), set (numbers, arrays, an object pointer), move, remove in one
//!             call; ObjectModifiers.move lands where asked, also past modifiers removed in the same call; an Armature
//!             modifier's object set to a mesh is refused, not reported as set; a change Blender refuses part-way (an
//!             enum value, a move ObjectModifiers.move refuses, that pointer, a setting or an apply after an apply,
//!             an apply of a modifier Blender cannot copy that other changes follow) changes nothing, the applied
//!             mesh with its materials, UV maps and vertex groups included, and pushes no undo step.
//!             apply: the preview and token of S16 through the real server, the fingerprint Blender works out
//!             unchanged until the confirmation, Blender's own counts afterwards, one undo; a scene changed after the
//!             preview is refused; shape keys, a shared mesh and an object outside the view layer are refused before
//!             any preview; objects hidden with the eye icon or disabled in viewports are refused first or really
//!             applied, never previewed and then failed.
//!             edit_shader: the listing as Blender reads it; one patch with several node types, set_input,
//!             set_property (a Math operation, an image from a PNG the driver writes), a link replacing one, unlink;
//!             one undo; an op Blender refuses leaves the material untouched, with no copy, node tree or image left
//!             and no undo step; a shared material only with allow_shared; the Surface warning; all of shader.NODES.
//! background: the newest version in background mode (`--command dbmcp`): apply's preview, token, refusals and
//!             rollbacks, a confirmed apply and an edit_shader patch, without a window (no undo there).
//!
//! Isolation as in crate::live::blender; Blender's temp folder, profile, open file and image files are checked to be
//! in the run folder, and so is everything the driver writes. The user's Blender profile folder and the system temp
//! folder's quit.blend are compared before and after; Blenders this run did not start are never touched, and those
//! that came or went meanwhile (other sessions) are notes, not failures. Writes work/blender-runs/item22-<time>/
//! check.json (checks, notes, record).
//!
//! Undo steps are counted as in super::scene. A whole-scene state is longer than run_blender_python's 20,000
//! characters (rule B5), so this driver's state is written by Blender to a file in the run folder and read here
//! (T22::big); after_undo() reads and then undoes inside one call, state(n) undoes n steps and then reads.

use super::blender_options;
use super::blender3::{exit, tool_names};
use super::scene::{Tester, allow_python, diff, first, path_text, quits, srgb_to_linear};
use crate::live::blender::{Instance, Run, blender_pids, changed, profile_snapshot, stat_or_none, system_quit};
use crate::live::client::Client;
use crate::live::{
    at, clip, contains, data_of, get, is_error, normcase, nth, panic_text, py_bool, py_eq, py_sorted, py_str, read_json,
    round, text_of, truthy,
};
use crate::util;
use flate2::{Compression, write::ZlibEncoder};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::io::Write;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::time::Duration;

const EXT: &str = "bl_ext.user_default.dazblender_mcp"; // the extension as item22_scene.py enables it
const WARNING: &str = "nothing is linked to Surface of 'Material Output': the material renders black";

fn scene() -> PathBuf {
    util::root().join("tests").join("blender").join("item22_scene.py")
}

fn apply() -> Value {
    json!([{"op": "apply", "modifier": "Subdivision"}])
}

// ---------------------------------------------------------------- set_modifiers' calls

/// On "Stack" [Subdivision, Bevel, Mirror]: every op but apply, in one call.
fn stack_patch_ops() -> Value {
    json!([
        {"op": "add", "type": "SOLIDIFY", "modifier": "Shell", "settings": {"thickness": 0.05, "use_even_offset": true},
         "index": 1},
        {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2, "render_levels": 3}},
        {"op": "set", "modifier": "Mirror", "settings": {"use_axis": [true, true, false], "mirror_object": "Target"}},
        {"op": "move", "modifier": "Mirror", "index": 0},
        {"op": "remove", "modifier": "Bevel"},
        {"op": "add", "type": "DISPLACE", "settings": {"strength": 0.2, "direction": "Z"}}])
}

fn stack_want() -> Value {
    json!([["Mirror", "MIRROR", true, true, {"use_axis": [true, true, false], "mirror_object": "Target"}],
           ["Subdivision", "SUBSURF", true, true, {"levels": 2, "render_levels": 3, "subdivision_type": "CATMULL_CLARK"}],
           ["Shell", "SOLIDIFY", true, true, {"thickness": 0.05, "use_even_offset": true}],
           ["Displace", "DISPLACE", true, true, {"strength": 0.2, "direction": "Z"}]])
}

/// Moves, one call after the other: (changes, Blender's order afterwards, the move's from and to).
fn moves_list() -> Vec<(Value, Value, (i64, i64))> {
    vec![
        (json!([{"op": "move", "modifier": "Subdivision", "index": 2}]), json!(["Bevel", "Mirror", "Subdivision"]), (0, 2)),
        (json!([{"op": "move", "modifier": "Subdivision", "index": 1}]), json!(["Bevel", "Subdivision", "Mirror"]), (2, 1)),
        (json!([{"op": "add", "type": "WELD", "modifier": "Weld", "index": 0}, {"op": "remove", "modifier": "Bevel"},
                {"op": "move", "modifier": "Mirror", "index": 1}]),
         json!(["Weld", "Mirror", "Subdivision"]), (2, 1)),
    ]
}

/// A call that fails part-way.
struct Failing {
    what: &'static str,
    confirm: bool, // previewed and then confirmed
    object: &'static str,
    changes: Value,
    code: &'static str,
    words: &'static [&'static str],
}

fn failing() -> Vec<Failing> {
    vec![
        Failing {
            what: "an enum value only Blender refuses, after an add with an index, a set and a remove",
            confirm: false,
            object: "Stack",
            changes: json!([
                {"op": "add", "type": "SOLIDIFY", "modifier": "Shell", "index": 0, "settings": {"thickness": 0.1}},
                {"op": "set", "modifier": "Subdivision", "settings": {"levels": 3}},
                {"op": "remove", "modifier": "Bevel"},
                {"op": "set", "modifier": "Subdivision", "settings": {"subdivision_type": "NOPE"}},
                {"op": "move", "modifier": "Mirror", "index": 0}]),
            code: "invalid_arguments",
            words: &["changes[3]", "NOPE"],
        },
        Failing {
            what: "an Armature modifier's object set to a mesh, after a set and an add",
            confirm: false,
            object: "Stack",
            changes: json!([
                {"op": "set", "modifier": "Mirror", "settings": {"use_axis": [false, false, true]}},
                {"op": "add", "type": "SOLIDIFY", "modifier": "Shell"},
                {"op": "add", "type": "ARMATURE", "modifier": "Arm", "settings": {"object": "Other Mesh"}},
                {"op": "remove", "modifier": "Mirror"}]),
            code: "invalid_arguments",
            words: &["changes[2].settings.object"],
        },
        Failing {
            what: "a move ObjectModifiers.move refuses (the probed type behind a Subdivision), after a set",
            confirm: false,
            object: "Order",
            changes: json!([
                {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}},
                {"op": "move", "modifier": "Held", "index": 1},
                {"op": "remove", "modifier": "Subdivision"}]),
            code: "invalid_arguments",
            words: &["changes[1]", "did not move"],
        },
        Failing {
            what: "a setting Blender refuses after an apply, confirmed",
            confirm: true,
            object: "Applied",
            changes: json!([
                {"op": "apply", "modifier": "Subdivision"},
                {"op": "set", "modifier": "Bevel", "settings": {"offset_type": "NOPE"}}]),
            code: "invalid_arguments",
            words: &["changes[1]", "NOPE"],
        },
        Failing {
            what: "an apply Blender refuses (an Armature modifier without an armature) after an apply, confirmed",
            confirm: true,
            object: "Applied",
            changes: json!([{"op": "apply", "modifier": "Subdivision"}, {"op": "apply", "modifier": "Armature"}]),
            code: "failed",
            words: &["changes[1]", "did not apply 'Armature'"],
        },
        Failing {
            what: "an apply of a modifier Blender cannot copy (the probed type) that another change follows, confirmed",
            confirm: true,
            object: "Phys",
            changes: json!([
                {"op": "apply", "modifier": "Physics"},
                {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}}]),
            code: "failed",
            words: &["changes[0]", "make this apply the last change"],
        },
    ]
}

// ---------------------------------------------------------------- edit_shader's calls

/// On "Paint" (Principled BSDF -> Material Output): 19 ops of every kind; "@png" is the run's PNG.
fn shader_patch_ops() -> Value {
    json!([
        {"op": "add", "node": "M", "type": "ShaderNodeMath"},
        {"op": "set_property", "node": "M", "property": "operation", "value": "MULTIPLY"},
        {"op": "set_input", "node": "M", "socket": "Value_001", "value": 0.25},
        {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]},
        {"op": "add", "node": "Tex", "type": "ShaderNodeTexImage"},
        {"op": "set_property", "node": "Tex", "property": "image", "value": "@png"},
        {"op": "link", "from": ["Tex", "Color"], "to": ["Principled BSDF", "Base Color"]},
        {"op": "add", "node": "Noise", "type": "ShaderNodeTexNoise"},
        {"op": "add", "node": "Ramp", "type": "ShaderNodeValToRGB"},
        {"op": "link", "from": ["Noise", "Fac"], "to": ["Ramp", "Fac"]},
        {"op": "link", "from": ["Ramp", "Color"], "to": ["Principled BSDF", "Base Color"]}, // replaces Tex's
        {"op": "set_input", "node": "Principled BSDF", "socket": "Metallic", "value": 0.75},
        {"op": "set_input", "node": "Principled BSDF", "socket": "Emission Color", "value": "#ff8000"},
        {"op": "add", "node": "Mix", "type": "ShaderNodeMixShader"},
        {"op": "add", "node": "Glossy", "type": "ShaderNodeBsdfGlossy"},
        {"op": "link", "from": ["Principled BSDF", "BSDF"], "to": ["Mix", "Shader"]},
        {"op": "link", "from": ["Glossy", "BSDF"], "to": ["Mix", "Shader_001"]},
        {"op": "link", "from": ["Mix", "Shader"], "to": ["Material Output", "Surface"]}, // replaces the Principled's
        {"op": "unlink", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]}])
}

/// Blender 4.0 merged Glossy into Anisotropic: the Add menu still offers ShaderNodeBsdfGlossy, and nodes.new makes a
/// ShaderNodeBsdfAnisotropic for it (measured in 5.3.0, 2026-12-08); the node then reports the type it has.
fn alias(node_type: &str) -> Option<&'static str> {
    (node_type == "ShaderNodeBsdfGlossy").then_some("ShaderNodeBsdfAnisotropic")
}

fn patch_nodes() -> Value {
    json!({"Principled BSDF": "ShaderNodeBsdfPrincipled", "Material Output": "ShaderNodeOutputMaterial",
           "M": "ShaderNodeMath", "Tex": "ShaderNodeTexImage", "Noise": "ShaderNodeTexNoise",
           "Ramp": "ShaderNodeValToRGB", "Mix": "ShaderNodeMixShader", "Glossy": "ShaderNodeBsdfAnisotropic"})
}

fn patch_links() -> Value {
    let links = json!([["Noise", "Fac", "Ramp", "Fac"], ["Ramp", "Color", "Principled BSDF", "Base Color"],
                       ["Principled BSDF", "BSDF", "Mix", "Shader"], ["Glossy", "BSDF", "Mix", "Shader_001"],
                       ["Mix", "Shader", "Material Output", "Surface"]]);
    py_sorted(links.as_array().cloned().unwrap_or_default())
}

/// Fails at ops[4] on the copy, after an image was loaded and nodes were added and linked.
fn shader_failing() -> Value {
    json!([
        {"op": "add", "node": "T2", "type": "ShaderNodeTexImage"},
        {"op": "set_property", "node": "T2", "property": "image", "value": "@png2"},
        {"op": "add", "node": "M2", "type": "ShaderNodeMath"},
        {"op": "link", "from": ["M2", "Value"], "to": ["Principled BSDF", "Roughness"]},
        {"op": "set_property", "node": "M2", "property": "operation", "value": "NOPE"}])
}

fn bg_shader() -> Value {
    Value::Array(shader_patch_ops().as_array().map(|ops| ops[..6].to_vec()).unwrap_or_default())
}

// ---------------------------------------------------------------- what Blender reads (run_blender_python)

/// The scene as Blender reads it: every object's stack (a few settings per type) and active modifier, every mesh
/// object's mesh (counts, a sum of its coordinates, materials, UV maps, vertex groups and weights, attributes), every
/// material's nodes (type, location, input values, a few settings, image) and links, and the data-block names.
const STATE: &str = r#"
def _v(x):
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        return round(x, 4) + 0.0
    if isinstance(x, bpy.types.ID):
        return x.name
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    try:
        return [_v(y) for y in x]
    except TypeError:
        return str(x)

_KEYS = {"SUBSURF": ("levels", "render_levels", "subdivision_type"), "BEVEL": ("width", "segments", "offset_type"),
         "MIRROR": ("use_axis", "mirror_object"), "SOLIDIFY": ("thickness", "use_even_offset"),
         "DISPLACE": ("strength", "direction"), "ARMATURE": ("object",), "WELD": ("merge_threshold",)}

def _stack(o):
    return [[m.name, m.type, m.show_viewport, m.show_render, {k: _v(getattr(m, k)) for k in _KEYS.get(m.type, ())}]
            for m in o.modifiers]

def _mesh(o):
    me = o.data
    groups = {g.index: g.name for g in o.vertex_groups}
    return {"name": me.name, "users": me.users,
            "counts": [len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)],
            "co": round(sum(v.co.x + 3 * v.co.y + 7 * v.co.z for v in me.vertices), 3) + 0.0,
            "materials": [m.name if m else None for m in me.materials],
            "material_index": sum((i + 1) * p.material_index for i, p in enumerate(me.polygons)),
            "uv": {l.name: round(sum(d.vector[0] + 2 * d.vector[1] for d in l.uv), 3) + 0.0 for l in me.uv_layers},
            "groups": sorted(groups.values()),
            "weights": round(sum((g.group + 1) * (v.index + 1) * g.weight for v in me.vertices for g in v.groups),
                             3) + 0.0,
            "attributes": sorted(a.name for a in me.attributes if not a.name.startswith(".")),
            "shape_keys": len(me.shape_keys.key_blocks) if me.shape_keys else 0}

def _tree(m):
    t = m.node_tree
    if t is None:
        return None
    nodes = {}
    for n in t.nodes:
        inputs = {}
        for s in n.inputs:
            if hasattr(s, "default_value"):
                try:
                    inputs[s.identifier] = _v(s.default_value)
                except Exception:
                    pass
        props = {p: getattr(n, p) for p in ("operation", "blend_type", "data_type") if hasattr(n, p)}
        if getattr(n, "image", None) is not None:
            props["image"] = n.image.name
        nodes[n.name] = {"type": n.bl_idname, "location": [round(n.location[0], 1), round(n.location[1], 1)],
                         "inputs": inputs, "props": props}
    return {"nodes": nodes, "links": sorted([k.from_node.name, k.from_socket.identifier, k.to_node.name,
                                             k.to_socket.identifier] for k in t.links)}

def _state():
    out = {"objects": {}, "materials": {m.name: _tree(m) for m in D.materials}, "meshes": sorted(D.meshes.keys()),
           "images": sorted(i.name for i in D.images if i.source != "VIEWER"),
           "node_groups": sorted(D.node_groups.keys()), "mode": C.mode}
    for o in D.objects:
        row = {"stack": _stack(o), "active_modifier": o.modifiers.active.name if o.modifiers.active else None,
               "slots": [s.material.name if s.material else None for s in o.material_slots]}
        if o.type == "MESH":
            row["mesh"] = _mesh(o)
        out["objects"][o.name] = row
    return out
"#;

/// The fingerprint the extension works out for an apply (S16), with its own code.
fn fp() -> String {
    r#"
import importlib
_mods = importlib.import_module("@EXT.modifiers")
_files = importlib.import_module("@EXT.files")
def _fp(name):
    return _files.fingerprint(_mods.state(D.objects[name]))
"#
    .replace("@EXT", EXT)
}

/// The material as Blender reads it, for edit_shader's listing.
const LISTING: &str = r#"
def _listing(name):
    m = D.materials[name]
    t = m.node_tree
    p = t.nodes["Principled BSDF"]
    def _r(x):
        return [round(y, 4) for y in x] if hasattr(x, "__len__") else round(x, 4)
    return {"nodes": [[n.name, n.bl_idname] for n in t.nodes],
            "links": [[k.from_node.name, k.from_socket.name, k.to_node.name, k.to_socket.name] for k in t.links],
            "inputs": {s: _r(p.inputs[s].default_value) for s in ("Base Color", "Roughness", "Metallic")},
            "users": [o.name for o in D.objects if any(s.material == m for s in o.material_slots)]}
"#;

/// Every node type edit_shader's add makes, made with nodes.new in a material that is removed again.
fn node_types_code() -> String {
    r#"
import importlib
_types = list(importlib.import_module("@EXT.shader").NODES)
_m = D.materials.new("Throwaway Nodes")
_made, _bad = [], {}
for _t in _types:
    try:
        _made.append(_m.node_tree.nodes.new(_t).bl_idname)
    except Exception as _e:
        _bad[_t] = type(_e).__name__ + ": " + str(_e)
D.materials.remove(_m)
{"types": _types, "made": _made, "bad": _bad, "left": [m.name for m in D.materials if m.name.startswith("Throwaway")]}
"#
    .replace("@EXT", EXT)
}

/// Where this Blender writes: its temp folder (autosave, quit.blend), its profile, the open file, image files.
const PATHS: &str = r#"
[bpy.app.tempdir, bpy.utils.resource_path("USER"), D.filepath, bpy.utils.user_resource("EXTENSIONS"),
 sorted({bpy.path.abspath(i.filepath) for i in D.images if i.source == "FILE" and i.filepath})]
"#;

// ---------------------------------------------------------------- small helpers

/// Equal, numbers within 1e-3, through dicts (the same keys) and lists; bools are not numbers here.
fn near(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| near(v, w)))
        }
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(v, w)| near(v, w)),
        (Value::Number(x), Value::Number(y)) => match (x.as_f64(), y.as_f64()) {
            (Some(x), Some(y)) => (x - y).abs() <= 1e-3,
            _ => false,
        },
        _ => py_eq(a, b),
    }
}

/// A 2 x 2 RGBA PNG: one pixel `rgb`, three white.
fn tiny_png(path: &Path, rgb: [u8; 3]) {
    fn chunk(kind: &[u8], body: &[u8]) -> Vec<u8> {
        let both = [kind, body].concat();
        let mut out = (body.len() as u32).to_be_bytes().to_vec();
        out.extend_from_slice(&both);
        out.extend_from_slice(&crate::zip::crc32(&both).to_be_bytes());
        out
    }
    let mut rows = vec![0, rgb[0], rgb[1], rgb[2], 255, 255, 255, 255, 255, 0];
    rows.extend([255u8; 8]);
    let mut z = ZlibEncoder::new(Vec::new(), Compression::default());
    z.write_all(&rows).expect("compressing in memory");
    let idat = z.finish().expect("compressing in memory");
    let ihdr = [&2u32.to_be_bytes()[..], &2u32.to_be_bytes(), &[8, 6, 0, 0, 0]].concat();
    let data = [&b"\x89PNG\r\n\x1a\n"[..], &chunk(b"IHDR", &ihdr), &chunk(b"IDAT", &idat), &chunk(b"IEND", b"")].concat();
    std::fs::write(path, data).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

/// os.path's: `path` is inside `folder`.
fn inside(path: &str, folder: &str) -> bool {
    let norm = |p: &str| {
        let mut s = normcase(p);
        while s.len() > 3 && s.ends_with('\\') {
            s.pop();
        }
        s
    };
    norm(path).starts_with(&(norm(folder) + "\\"))
}

/// Python's `v.get(key, [])`, as a list.
fn items(v: &Value, key: &str) -> Vec<Value> {
    get(v, key).as_array().cloned().unwrap_or_default()
}

/// Python's `key in v` for a dict.
fn has(v: &Value, key: &str) -> bool {
    v.as_object().is_some_and(|o| o.contains_key(key))
}

/// Python's `(v or [{}])[0]`.
fn head(v: &Value) -> Value {
    if truthy(v) { nth(v, 0).clone() } else { json!({}) }
}

/// The first item of each row: a stack's modifier names.
fn names(rows: &Value) -> Value {
    Value::Array(rows.as_array().unwrap_or_else(|| panic!("not a list: {rows}")).iter().map(|x| nth(x, 0).clone()).collect())
}

/// Python's `(mesh or {}).get(key, [0, -1])[1]`: the count after an apply, -1 when the result has none.
fn after_count(mesh: &Value, key: &str) -> Value {
    if has(mesh, key) { nth(at(mesh, key), 1).clone() } else { json!(-1) }
}

/// A value as a Python literal (JSON strings and numbers are Python literals too).
fn py_literal(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => py_bool(*b).into(),
        other => other.to_string(),
    }
}

fn undos(n: usize) -> String {
    "bpy.ops.ed.undo()\n".repeat(n)
}

fn data_or_empty(r: &Value) -> Value {
    if is_error(r) { json!({}) } else { data_of(r) }
}

fn back_to(t: &mut T22, name: &str, s0: &Value, back: &Value) {
    t.check(name, py_eq(back, s0), first(diff(s0, back, ""), 8));
}

// ---------------------------------------------------------------- the tester

/// What the whole run keeps besides its checks.
#[derive(Default)]
struct Extra {
    notes: Vec<String>,
    record: Map<String, Value>,
    ours: Vec<u32>, // the Blenders this run started
    big: usize,     // value files written so far
}

/// What this run saw but did not cause (other sessions' Blenders): listed, never a failure.
fn note(extra: &mut Extra, text: String) {
    println!("note {text}");
    extra.notes.push(text);
}

/// The shared Tester, with this item's state, the run's PNGs and what it keeps in the record.
struct T22<'a, 'b> {
    t: Tester<'a>,
    window: bool,
    probes: Value,
    png: PathBuf,
    png2: PathBuf,
    extra: &'b mut Extra,
}

impl T22<'_, '_> {
    fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.t.check(name, ok, detail)
    }

    /// One group of checks; one that stops part-way is a failed check, and the other groups still run.
    fn group(&mut self, name: &str, f: fn(&mut Self)) {
        if let Err(payload) = catch_unwind(AssertUnwindSafe(|| f(self))) {
            self.check(&format!("{name} ran to its end"), false, json!(clip(&panic_text(&*payload), 1500)));
        }
    }

    fn keep(&mut self, key: &str, value: Value) {
        let entry = self.extra.record.entry(self.t.label.clone()).or_insert_with(|| json!({}));
        entry[key] = value;
    }

    fn tool(&self, name: &str, arguments: Value) -> Value {
        self.t.tool(name, arguments)
    }

    fn data(&self, name: &str, arguments: Value) -> Value {
        self.t.data(name, arguments)
    }

    fn py(&self, code: &str) -> Value {
        self.t.py(code)
    }

    fn refused(&self, name: &str, arguments: Value, words: &[&str]) -> (bool, String) {
        self.t.refused(name, arguments, words)
    }

    /// `ops` with the run's PNGs for "@png" and "@png2".
    fn ops(&self, ops: &Value) -> Value {
        let file = |op: &Value| match op.get("value").and_then(Value::as_str) {
            Some("@png") => Some(&self.png),
            Some("@png2") => Some(&self.png2),
            _ => None,
        };
        let swapped = ops.as_array().into_iter().flatten().map(|op| match file(op) {
            Some(path) => {
                let mut op = op.clone();
                op["value"] = json!(path_text(path));
                op
            }
            None => op.clone(),
        });
        Value::Array(swapped.collect())
    }

    /// The value of `expression` after `code`, written by Blender to a file in the run folder and read here: a
    /// whole-scene state is longer than run_blender_python's 20,000-character cap (rule B5), which would hand back a
    /// cut string instead (two cut strings could even compare equal).
    fn big(&mut self, code: &str, expression: &str) -> Value {
        self.extra.big += 1;
        let path = path_text(&self.t.inst.file(&format!("value-{}.json", self.extra.big))).replace('\\', "/");
        let literal = Value::String(path.clone()).to_string();
        self.py(&format!(
            "{code}\nimport json as _json\nwith open({literal}, 'w', encoding='utf-8') as _f:\n    _json.dump({expression}, _f, default=str)\nNone"
        ));
        read_json(Path::new(&path)).unwrap_or_else(|| panic!("no value in {path}"))
    }

    /// The state after `undo` undo steps.
    fn state(&mut self, undo: usize) -> Value {
        self.big(&format!("{}{STATE}", undos(undo)), "_state()")
    }

    /// (state, value of `expression`, state after `steps` undos), read in one call before its own undo step.
    fn after_undo(&mut self, steps: usize, expression: &str) -> (Value, Value, Value) {
        let v = self.big(&format!("{STATE}\n_a = _state()\n_x = {expression}\n{}", undos(steps)), "[_a, _x, _state()]");
        (nth(&v, 0).clone(), nth(&v, 1).clone(), nth(&v, 2).clone())
    }

    /// (result, data) of a call without confirm: data has `confirm` when it is a preview.
    fn preview(&self, name: &str, arguments: &Value) -> (Value, Value) {
        let r = self.tool(name, arguments.clone());
        let d = data_or_empty(&r);
        (r, d)
    }

    fn confirmed(&self, name: &str, arguments: &Value, token: Value) -> Value {
        let mut arguments = arguments.clone();
        arguments["confirm"] = token;
        self.tool(name, arguments)
    }

    /// set_modifiers once, or previewed and then confirmed: (the last result, whether it changed the scene, the
    /// preview's data or None).
    fn attempt(&self, arguments: &Value, confirm: bool) -> (Value, bool, Option<Value>) {
        if !confirm {
            let r = self.tool("set_modifiers", arguments.clone());
            let changed = !is_error(&r);
            return (r, changed, None);
        }
        let (r, d) = self.preview("set_modifiers", arguments);
        if !truthy(&get(&d, "confirm")) {
            let changed = !is_error(&r) && get(&d, "executed") != json!(false);
            return (r, changed, Some(d));
        }
        let r = self.confirmed("set_modifiers", arguments, get(&d, "confirm"));
        let changed = !is_error(&r);
        (r, changed, Some(d))
    }
}

// ---------------------------------------------------------------- S9, S16

fn listing(t: &mut T22) {
    let listed = t.t.client.call("tools/list", json!({}), 90.0);
    let mut tools = Map::new();
    for tool in at(at(&listed, "result"), "tools").as_array().into_iter().flatten() {
        tools.insert(py_str(at(tool, "name")), tool.clone());
    }
    let names: Vec<Value> = tools.keys().map(|k| json!(k)).collect();
    t.check("tools/list gives the Blender tools in the catalog's order, set_modifiers and edit_shader among them (rule S9)",
        names == tool_names() && tools.contains_key("set_modifiers") && tools.contains_key("edit_shader"), json!(names));
    let sm = tools.get("set_modifiers").cloned().unwrap_or_else(|| json!({}));
    let es = tools.get("edit_shader").cloned().unwrap_or_else(|| json!({}));
    let properties = |tool: &Value| get(&get(tool, "inputSchema"), "properties");
    let ok = has(&properties(&sm), "confirm")
        && !has(&sm, "_meta")
        && get(&get(&sm, "annotations"), "destructiveHint") == json!(true)
        && !has(&properties(&es), "confirm")
        && get(&get(&es, "annotations"), "readOnlyHint") == json!(false);
    t.check("set_modifiers takes confirm and is destructive, without requiresUserInteraction (only a call that applies \
             previews); edit_shader takes no confirm (rule S16)", ok,
        json!({"set_modifiers": [get(&sm, "annotations"), get(&sm, "_meta")], "edit_shader": get(&es, "annotations")}));
}

// ---------------------------------------------------------------- B20 without apply

fn stack_patch(t: &mut T22) {
    let s0 = t.state(0);
    let d = t.data("set_modifiers", json!({"object": "Stack", "changes": stack_patch_ops()}));
    let (after, _, back) = t.after_undo(1, "None");
    let got = at(at(at(&after, "objects"), "Stack"), "stack").clone();
    let want = stack_want();
    t.check("set_modifiers adds with settings and an index, sets numbers, an array and an object pointer, moves and \
             removes, in order, as Blender then reads the stack (rule B20)", near(&got, &want),
        first(diff(&json!({"stack": want}), &json!({"stack": got}), ""), 8));
    let c = items(&d, "changes");
    let row_names = |key: &str| Value::Array(items(&d, key).iter().map(|r| at(r, "name").clone()).collect());
    let ok = py_eq(&row_names("before"), &json!(["Subdivision", "Bevel", "Mirror"]))
        && py_eq(&row_names("after"), &names(&want))
        && c.len() == 6
        && near(&c[0], &json!({"op": "add", "modifier": "Shell", "type": "SOLIDIFY",
                                "settings": {"thickness": 0.05, "use_even_offset": true}}))
        && near(&get(&c[1], "settings"), &json!({"levels": {"before": 1, "after": 2},
                                                 "render_levels": {"before": 2, "after": 3}}))
        && py_eq(&get(&c[2], "settings"), &json!({"use_axis": {"before": [true, false, false], "after": [true, true, false]},
                                                  "mirror_object": {"before": null, "after": "Target"}}))
        && py_eq(&c[3], &json!({"op": "move", "modifier": "Mirror", "from": 3, "to": 0}))
        && py_eq(&c[4], &json!({"op": "remove", "modifier": "Bevel", "type": "BEVEL"}))
        && near(&c[5], &json!({"op": "add", "modifier": "Displace", "type": "DISPLACE",
                                "settings": {"strength": 0.2, "direction": "Z"}}));
    t.check("the result gives the stack before and after, an add's settings, a set's before and after, a move's from \
             and to (rule B20)", ok, d.clone());
    back_to(t, "one undo takes the whole call back (rule B20, with B6)", &s0, &back);
}

fn moves(t: &mut T22) {
    let s0 = t.state(0);
    let all = moves_list();
    let mut problems = Vec::new();
    for (changes, want, (start, end)) in &all {
        let d = t.data("set_modifiers", json!({"object": "Stack", "changes": changes}));
        let order = t.py("[m.name for m in D.objects['Stack'].modifiers]");
        let mv = items(&d, "changes").into_iter().find(|c| get(c, "op") == json!("move")).unwrap_or_else(|| json!({}));
        let after = Value::Array(items(&d, "after").iter().map(|r| at(r, "name").clone()).collect());
        let moved = py_eq(&get(&mv, "from"), &json!(start)) && py_eq(&get(&mv, "to"), &json!(end));
        if !py_eq(&order, want) || !moved || !py_eq(&after, want) {
            problems.push(json!({"changes": changes, "blender": order, "want": want, "result": mv}));
        }
    }
    let n = all.len();
    let back = t.state(2 * n);
    t.check("ObjectModifiers.move puts the modifier at the index asked: to the end, back up, and among modifiers a \
             remove in the same call takes out (rule B20)", problems.is_empty(), json!(problems));
    back_to(t, &format!("{n} undos take the {n} calls back (rule B20, with B6)"), &s0, &back);
}

fn pointers(t: &mut T22) {
    let s0 = t.state(0);
    let d = t.data("set_modifiers", json!({"object": "Stack", "changes": [
        {"op": "add", "type": "ARMATURE", "modifier": "Arm", "settings": {"object": "Rig"}}]}));
    let (after, _, back) = t.after_undo(1, "None");
    let stack = at(at(at(&after, "objects"), "Stack"), "stack");
    let arm = stack.as_array().and_then(|s| s.last()).cloned().unwrap_or_else(|| panic!("no modifier on Stack"));
    let changes = get(&d, "changes");
    t.check("an Armature modifier's object takes an armature by its name (rule B20)",
        py_eq(&arm, &json!(["Arm", "ARMATURE", true, true, {"object": "Rig"}]))
            && py_eq(&get(&head(&changes), "settings"), &json!({"object": "Rig"})),
        json!([arm, changes]));
    back_to(t, "one undo takes it back (rule B20, with B6)", &s0, &back);
    let args = json!({"object": "Stack", "changes": [{"op": "add", "type": "ARMATURE", "modifier": "Arm",
                                                      "settings": {"object": "Other Mesh"}}]});
    let (ok, text) = t.refused("set_modifiers", args, &["changes[0].settings.object"]);
    let now = t.state(0);
    let blender = get(&t.probes, "armature_pointer");
    t.keep("armature object set to a mesh", json!({"tool": text, "blender alone": blender}));
    t.check("an Armature modifier's object set to a mesh is refused, not reported as set, and no modifier is left (what \
             Blender alone does is in the record) (rule B20)", ok && py_eq(&now, &s0),
        json!([text, blender, first(diff(&s0, &now, ""), 4)]));
}

/// Calls that fail part-way: each changes nothing (the whole scene compared), and none pushes an undo step.
fn failures(t: &mut T22) {
    let s_before = t.state(0);
    t.data("set_modifiers", json!({"object": "Stack", "changes": [{"op": "set", "modifier": "Subdivision",
                                                                    "settings": {"levels": 2}}]}));
    let s1 = t.state(0);
    let mut steps = 2; // the change and the read above
    let found = [("Order", get(&t.probes, "move_refused")), ("Phys", get(&t.probes, "uncopyable"))];
    for f in failing() {
        if found.iter().any(|(object, probe)| *object == f.object && !truthy(probe)) {
            // Blender 5.2.5 and 5.3.0 copied every type tried (measured 2026-12-08): the path is then not there
            let text = format!("{}: {}: skipped, this Blender has no such modifier type (truth.json probes: {})",
                t.t.label, f.what, clip(&t.probes.to_string(), 400));
            note(t.extra, text);
            continue;
        }
        let (r, changed, d) = t.attempt(&json!({"object": f.object, "changes": f.changes}), f.confirm);
        let text = text_of(&r);
        if changed {
            // it should not have: take it back so that the checks after this one see the scene as it was
            t.py(if t.window { "bpy.ops.ed.undo()\nNone" } else { "None" });
            steps += 2;
        }
        let now = t.state(0);
        steps += 1;
        t.keep(&format!("refused: {}, {}", f.object, f.words[0]), json!(clip(&text, 600)));
        let previewed = d.as_ref().is_some_and(|d| truthy(&get(d, "confirm")));
        let ok = !changed
            && is_error(&r)
            && text.contains(f.code)
            && f.words.iter().all(|w| text.contains(w))
            && (!f.confirm || previewed);
        t.check(&format!("{}: refused, and the whole scene is as before (stack, settings, active modifier, the mesh with \
                          its materials, UV maps, vertex groups and attributes, no mesh left over) (rule B20)", f.what),
            ok && py_eq(&now, &s1), json!([clip(&text, 400), first(diff(&s1, &now, ""), 6)]));
    }
    if t.window {
        let back = t.state(steps);
        back_to(t, "the refused calls pushed no undo step: undoing the reads and the one change before them reaches \
                    the state before that change (rule B20, with B6)", &s_before, &back);
    }
}

// ---------------------------------------------------------------- B20 apply, with S16

/// Whether `after` and the result `e` show Applied's Subdivision applied to the mesh of `s0`.
fn applied(s0: &Value, after: &Value, e: &Value) -> bool {
    let object = |s: &Value| at(at(s, "objects"), "Applied").clone();
    let (a, b) = (at(&object(s0), "mesh").clone(), at(&object(after), "mesh").clone());
    let uv = |m: &Value| py_sorted(at(m, "uv").as_object().into_iter().flatten().map(|(k, _)| json!(k)));
    let kept = |m: &Value| json!([at(m, "name"), at(m, "materials"), uv(m), at(m, "groups"), at(m, "users")]);
    py_eq(nth(at(&b, "counts"), 0), &json!(26))
        && py_eq(nth(at(&b, "counts"), 2), &json!(24))
        && py_eq(&names(at(&object(after), "stack")), &json!(["Bevel", "Armature"]))
        && py_eq(&kept(&b), &kept(&a))
        && contains(at(&b, "attributes"), &json!("heat"))
        && py_eq(at(after, "meshes"), at(s0, "meshes"))
        && py_eq(&get(e, "changes"), &json!([{"op": "apply", "modifier": "Subdivision", "type": "SUBSURF",
                                              "vertices": [8, 26], "faces": [6, 24]}]))
        && py_eq(&get(e, "mesh"), &json!({"name": "Applied Mesh", "vertices": [8, 26], "faces": [6, 24]}))
        && !has(e, "notes")
}

fn applies(t: &mut T22) {
    let args = json!({"object": "Applied", "changes": apply()});
    let s0 = t.state(0);
    let fp_code = format!("{}\n_fp('Applied')", fp());
    let fp0 = t.py(&fp_code);
    let (r, d) = t.preview("set_modifiers", &args);
    std::thread::sleep(Duration::from_millis(1500)); // the window redraws meanwhile, as while the user reads the preview
    let fp1 = t.py(&fp_code);
    let s1 = t.state(0);
    let p = get(&d, "preview");
    let ok = get(&d, "executed") == json!(false)
        && truthy(&get(&d, "confirm"))
        && get(&p, "tool") == json!("set_modifiers")
        && get(&p, "object") == json!("Applied")
        && get(&p, "mesh") == json!("Applied Mesh")
        && py_eq(&json!([get(&p, "vertices"), get(&p, "faces")]), &json!([8, 6]))
        && py_eq(&get(&p, "will_apply"), &json!([{"modifier": "Subdivision", "type": "SUBSURF", "first": true}]))
        && !has(&p, "fingerprint")
        && py_eq(&s1, &s0);
    t.check("a call that applies only previews, through the server: the object, its mesh's name, vertices and faces, \
             the modifier and that it is first, a token; nothing changes (rules B20 and S16)", ok,
        json!([clip(&text_of(&r), 600), first(diff(&s0, &s1, ""), 4)]));
    t.check("the fingerprint the extension works out is the same before the preview and after it, the window having \
             redrawn, while nothing changed (rule S16)", fp0.is_string() && fp0 == fp1, json!([fp0, fp1]));
    let r = t.confirmed("set_modifiers", &args, get(&d, "confirm"));
    let e = data_or_empty(&r);
    let (after, _, back) = t.after_undo(1, "None");
    t.check("confirmed, Blender applies it: 8 vertices and 6 faces become 26 and 24, the modifier is gone, the mesh \
             keeps its name, materials, UV maps, vertex groups and attribute; no other mesh appears; the result says so \
             (rule B20)", !is_error(&r) && applied(&s0, &after, &e),
        json!([clip(&text_of(&r), 600), first(diff(&s0, &after, ""), 8)]));
    back_to(t, "one undo takes the apply back: the mesh and the stack (rule B20, with B6)", &s0, &back);
    // an apply that is not first: Blender applies it to the mesh without the modifiers above it, and says so
    let args = json!({"object": "Applied", "changes": [{"op": "apply", "modifier": "Bevel"}]});
    let (_, d) = t.preview("set_modifiers", &args);
    let r = t.confirmed("set_modifiers", &args, get(&d, "confirm"));
    let e = data_or_empty(&r);
    let (after, _, back) = t.after_undo(1, "None");
    let m = at(at(&after, "objects"), "Applied").clone();
    let counts = at(at(&m, "mesh"), "counts").clone();
    let mesh = get(&e, "mesh");
    let ok = get(&head(&get(&get(&d, "preview"), "will_apply")), "first") == json!(false)
        && !is_error(&r)
        && py_eq(&names(at(&m, "stack")), &json!(["Subdivision", "Armature"]))
        && {
            let vertices = after_count(&mesh, "vertices");
            py_eq(nth(&counts, 0), &vertices) && !py_eq(&vertices, &json!(8))
        }
        && py_eq(nth(&counts, 2), &after_count(&mesh, "faces"))
        && items(&e, "notes").iter().any(|n| n.as_str().is_some_and(|n| n.contains("was not first")));
    t.check("an apply that is not first previews first false and, confirmed, writes Bevel into the mesh as Blender \
             then counts it, with a note (rule B20)", ok, json!([clip(&text_of(&r), 600), counts]));
    back_to(t, "one undo takes it back (rule B20, with B6)", &s0, &back);
}

fn apply_refused(t: &mut T22) {
    let s0 = t.state(0);
    for (name, what, words) in [
        ("Keys", "a mesh with shape keys", "shape keys"),
        ("Twin A", "a mesh another object uses too", "shared with Twin B"),
        ("Excluded", "an object whose collection is excluded from the view layer", "not in view layer"),
    ] {
        let (ok, text) = t.refused("set_modifiers", json!({"object": name, "changes": apply()}), &[words]);
        t.check(&format!("apply on {what} is invalid_arguments before any preview, saying why (rule B20)"), ok, json!(text));
    }
    let now = t.state(0);
    t.check("nothing changed (rule B20)", py_eq(&now, &s0), first(diff(&s0, &now, ""), 6));
}

/// A scene changed between the preview and the confirmation: the confirmed call applies nothing.
fn changed_scene(t: &mut T22) {
    let args = json!({"object": "Applied", "changes": apply()});
    let active = at(at(at(&t.state(0), "objects"), "Applied"), "active_modifier").clone();
    let o = "_o = D.objects['Applied']\n";
    let cases = [
        ("a setting of the modifier", format!("{o}_o.modifiers['Subdivision'].levels = 2"),
         format!("{o}_o.modifiers['Subdivision'].levels = 1")),
        ("a modifier added to the stack", format!("{o}_o.modifiers.new('Extra', 'SMOOTH')"),
         format!("{o}_o.modifiers.remove(_o.modifiers['Extra'])\n_o.modifiers.active = _o.modifiers[{}]", py_literal(&active))),
    ];
    for (what, change, restore) in cases {
        let (_, d) = t.preview("set_modifiers", &args);
        t.py(&format!("{change}\nNone"));
        let before = t.state(0);
        let r = t.confirmed("set_modifiers", &args, get(&d, "confirm"));
        let now = t.state(0);
        if !is_error(&r) {
            // applied after all: undo the read above and the apply before restoring
            t.py(&if t.window { format!("{}None", undos(2)) } else { "None".into() });
        }
        t.py(&format!("{restore}\nNone"));
        let ok = truthy(&get(&d, "confirm"))
            && is_error(&r)
            && text_of(&r).contains("changed since the preview")
            && py_eq(&now, &before);
        t.check(&format!("after the preview the user changed {what}: the confirmed call applies nothing (rules B20 and S16)"),
            ok, json!([clip(&text_of(&r), 300), first(diff(&before, &now, ""), 4)]));
    }
}

/// Measured: Blender may or may not apply a modifier of a hidden object. Refused before the preview, or applied for
/// real; a preview that then fails is the defect (SPEC.md B20: what cannot be applied is refused first).
fn hidden(t: &mut T22) {
    for (name, how) in [("Hidden", "hidden with the eye icon (hide_set)"),
                        ("No Viewport", "disabled in viewports (hide_viewport)")] {
        let args = json!({"object": name, "changes": apply()});
        let s0 = t.state(0);
        let (r, d) = t.preview("set_modifiers", &args);
        let (outcome, ok, detail);
        if is_error(&r) {
            outcome = "refused before the preview";
            let now = t.state(0);
            ok = text_of(&r).contains("invalid_arguments") && py_eq(&now, &s0);
            detail = json!(clip(&text_of(&r), 300));
        } else if !truthy(&get(&d, "confirm")) {
            (outcome, ok, detail) = ("neither refused nor previewed", false, json!(clip(&text_of(&r), 300)));
        } else {
            let r = t.confirmed("set_modifiers", &args, get(&d, "confirm"));
            if is_error(&r) {
                let now = t.state(0);
                (outcome, ok) = ("previewed, then failed when confirmed", false);
                detail = json!([clip(&text_of(&r), 300), first(diff(&s0, &now, ""), 4)]);
            } else {
                let e = data_of(&r);
                let (after, _, back) = t.after_undo(1, "None");
                let (m, m0) = (at(at(&after, "objects"), name).clone(), at(at(&s0, "objects"), name).clone());
                let counts = at(at(&m, "mesh"), "counts").clone();
                let mesh = get(&e, "mesh");
                outcome = "applied";
                ok = at(&m, "stack").as_array().is_some_and(Vec::is_empty)
                    && !py_eq(nth(&counts, 0), nth(at(at(&m0, "mesh"), "counts"), 0))
                    && py_eq(&json!([nth(&counts, 0), nth(&counts, 2)]),
                             &json!([after_count(&mesh, "vertices"), after_count(&mesh, "faces")]))
                    && py_eq(&back, &s0);
                detail = json!([mesh, counts, first(diff(&s0, &back, ""), 4)]);
            }
        }
        t.keep(&format!("apply on {name}"), json!(outcome));
        t.check(&format!("apply on an object {how} is refused before any preview, or applied as Blender then counts it \
                          (one undo takes it back); never previewed and then failed (rule B20)"), ok, json!([outcome, detail]));
    }
}

// ---------------------------------------------------------------- B21

fn shader_listing(t: &mut T22) {
    let d = t.data("edit_shader", json!({"material": "Paint"}));
    let blender = t.py(&format!("{LISTING}\n_listing('Paint')"));
    let nodes = items(&d, "nodes");
    let bsdf = nodes.iter().find(|n| get(n, "name") == json!("Principled BSDF")).cloned().unwrap_or_else(|| json!({}));
    let listed = || Value::Array(nodes.iter().map(|n| json!([at(n, "name"), at(n, "type")])).collect());
    let links = || {
        let link = |k: &Value| json!([nth(at(k, "from"), 0), nth(at(k, "from"), 1), nth(at(k, "to"), 0), nth(at(k, "to"), 1)]);
        Value::Array(items(&d, "links").iter().map(link).collect())
    };
    let inputs = at(&blender, "inputs");
    let mine = || {
        let keys = inputs.as_object().into_iter().flatten().map(|(s, _)| (s.clone(), get(&get(&bsdf, "inputs"), s)));
        Value::Object(keys.collect())
    };
    let ok = py_eq(&listed(), at(&blender, "nodes"))
        && py_eq(&links(), at(&blender, "links"))
        && py_eq(at(&blender, "links"), &json!([["Principled BSDF", "BSDF", "Material Output", "Surface"]]))
        && near(&mine(), inputs)
        && py_eq(&get(&d, "users"), at(&blender, "users"))
        && py_eq(at(&blender, "users"), &json!(["Painted"]))
        && py_eq(&get(&d, "users_total"), &json!(1))
        && py_eq(&get(&d, "nodes_total"), &json!(at(&blender, "nodes").as_array().map_or(0, Vec::len)))
        && py_eq(&get(&d, "links_total"), &json!(1))
        && !has(&d, "notes");
    t.check("edit_shader lists a material as Blender reads it: nodes and types, links, the Principled BSDF's input \
             values, the objects using it; no warning (rule B21)", ok, json!([d, blender]));
}

fn shader_patch(t: &mut T22) {
    let s0 = t.state(0);
    let d = t.data("edit_shader", json!({"material": "Paint", "ops": t.ops(&shader_patch_ops())}));
    let image = "[list(D.images['tiny.png'].size), bpy.path.abspath(D.images['tiny.png'].filepath)] \
                 if 'tiny.png' in D.images else None";
    let (after, picture, back) = t.after_undo(1, image);
    let tree = at(at(&after, "materials"), "Paint").clone();
    let n = at(&tree, "nodes").clone();
    let orange = json!([1.0, round(srgb_to_linear(f64::from(0x80) / 255.0), 4), 0.0, 1.0]);
    let types: Map<String, Value> =
        n.as_object().into_iter().flatten().map(|(k, v)| (k.clone(), at(v, "type").clone())).collect();
    let (want_nodes, want_links) = (patch_nodes(), patch_links());
    let keys = |v: &Value| v.as_object().into_iter().flatten().map(|(k, _)| k.clone()).collect::<BTreeSet<String>>();
    let input = |node: &str, socket: &str| get(at(at(&n, node), "inputs"), socket);
    let prop = |node: &str, name: &str| get(at(at(&n, node), "props"), name);
    let png = normcase(&path_text(&t.png));
    let ok = keys(&n) == keys(&want_nodes)
        && py_eq(&Value::Object(types.clone()), &want_nodes)
        && py_eq(at(&tree, "links"), &want_links)
        && prop("M", "operation") == json!("MULTIPLY")
        && near(&input("M", "Value_001"), &json!(0.25))
        && prop("Tex", "image") == json!("tiny.png")
        && near(&input("Principled BSDF", "Metallic"), &json!(0.75))
        && near(&input("Principled BSDF", "Emission Color"), &orange)
        && !picture.is_null()
        && py_eq(nth(&picture, 0), &json!([2, 2]))
        && normcase(&py_str(nth(&picture, 1))) == png;
    t.check("edit_shader adds nodes of six types, sets a Math operation, inputs, a colour and an image from a file, \
             links (one replacing a link twice), unlinks, as Blender then reads the material (rule B21)", ok,
        json!([first(diff(&json!({"nodes": want_nodes, "links": want_links}),
                          &json!({"nodes": types, "links": at(&tree, "links")}), ""), 8), picture]));
    let rows = items(&d, "ops");
    let after5 = || get(&rows[5], "after");
    let ok = rows.len() == shader_patch_ops().as_array().map_or(0, Vec::len)
        && py_eq(&json!([get(&rows[1], "before"), get(&rows[1], "after")]), &json!(["ADD", "MULTIPLY"]))
        && py_eq(&json!([get(&rows[2], "socket"), get(&rows[2], "before"), get(&rows[2], "after")]),
                 &json!(["Value_001", 0.5, 0.25]))
        && get(&after5(), "image") == json!("tiny.png")
        && normcase(get(&after5(), "file").as_str().unwrap_or("")) == png
        && py_eq(&get(&rows[10], "replaced"), &json!([["Tex", "Color"]]))
        && py_eq(&get(&rows[17], "replaced"), &json!([["Principled BSDF", "BSDF"]]))
        && py_eq(&rows[18], &json!({"op": "unlink", "removed": [{"from": ["M", "Value"],
                                                                  "to": ["Principled BSDF", "Roughness"]}]}))
        && py_eq(&get(&d, "nodes_total"), &json!(8))
        && py_eq(&get(&d, "links_total"), &json!(5))
        && !has(&d, "notes");
    t.check("the result gives each op: before and after of sets, the image with its file, the links each link replaced, \
             the link unlink removed; totals; no warning (rule B21)", ok, d.clone());
    t.check("one undo takes the patch back: nodes, links, values, and the image is gone (rule B21, with B6)",
        py_eq(&back, &s0) && !contains(at(&back, "images"), &json!("tiny.png")), first(diff(&s0, &back, ""), 8));
}

fn shader_failure(t: &mut T22) {
    let s_before = t.state(0);
    t.data("edit_shader", json!({"material": "Paint", "ops": [
        {"op": "set_input", "node": "Principled BSDF", "socket": "Metallic", "value": 0.3}]}));
    let s1 = t.state(0);
    let args = json!({"material": "Paint", "ops": t.ops(&shader_failing())});
    let (ok, text) = t.refused("edit_shader", args, &["ops[4]", "NOPE"]);
    let s2 = t.state(0);
    t.keep("edit_shader refused", json!(text));
    let copies = at(&s2, "materials").as_object().into_iter().flatten().any(|(m, _)| m.starts_with("Paint."));
    t.check("an op Blender refuses (a Math operation it lacks) after an image was loaded and nodes were added and \
             linked: refused, the material untouched, no copy of it, node tree or image left (rule B21)",
        ok && py_eq(&s2, &s1) && !contains(at(&s2, "images"), &json!("tiny2.png")) && !copies,
        json!([text, first(diff(&s1, &s2, ""), 6)]));
    if t.window {
        let back = t.state(3);
        back_to(t, "the refused call pushed no undo step: three undos reach the state before the change before it \
                    (rule B21, with B6)", &s_before, &back);
    }
}

fn shader_shared(t: &mut T22) {
    let s0 = t.state(0);
    let ops = json!([{"op": "set_input", "node": "Principled BSDF", "socket": "Roughness", "value": 0.1}]);
    let listed = t.data("edit_shader", json!({"material": "Shared Paint"}));
    let (ok, text) = t.refused("edit_shader", json!({"material": "Shared Paint", "ops": ops}),
        &["used by 2 objects", "Share A", "Share B", "allow_shared"]);
    let s1 = t.state(0);
    t.check("a material in slots of two objects is listed with both, and changed only with allow_shared: refused \
             without, nothing changes (rule B21)",
        py_eq(&get(&listed, "users"), &json!(["Share A", "Share B"])) && py_eq(&get(&listed, "users_total"), &json!(2))
            && ok && py_eq(&s1, &s0),
        json!([text, get(&listed, "users"), first(diff(&s0, &s1, ""), 4)]));
    let d = t.data("edit_shader", json!({"material": "Shared Paint", "ops": ops, "allow_shared": true}));
    let seen = t.py("[round(D.objects[n].material_slots[0].material.node_tree.nodes['Principled BSDF']\
                     .inputs['Roughness'].default_value, 4) for n in ('Share A', 'Share B')]");
    let (_, _, back) = t.after_undo(2, "None"); // the read above and the change
    t.check("with allow_shared it changes for both objects, and the result says so (rule B21)",
        py_eq(&seen, &json!([0.1, 0.1]))
            && py_eq(&get(&d, "notes"), &json!(["used by 2 objects, which all changed: Share A, Share B"])),
        json!([seen, get(&d, "notes")]));
    back_to(t, "one undo takes it back (rule B21, with B6)", &s0, &back);
}

fn surface(t: &mut T22) {
    let s0 = t.state(0);
    let d = t.data("edit_shader", json!({"material": "Paint", "ops": [{"op": "unlink", "to": ["Material Output", "Surface"]}]}));
    let listed = t.data("edit_shader", json!({"material": "Paint"}));
    let (after, _, back) = t.after_undo(1, "None");
    let warns = |v: &Value| items(v, "notes").iter().any(|n| n.as_str() == Some(WARNING));
    let to_output = at(at(at(&after, "materials"), "Paint"), "links").as_array().into_iter().flatten()
        .any(|k| nth(k, 2).as_str() == Some("Material Output"));
    t.check("unlinking Surface is done with a warning, not refused, and the listing warns too (rule B21)",
        warns(&d) && warns(&listed)
            && py_eq(&get(&head(&get(&d, "ops")), "removed"),
                     &json!([{"from": ["Principled BSDF", "BSDF"], "to": ["Material Output", "Surface"]}]))
            && !to_output,
        json!([d, get(&listed, "notes")]));
    back_to(t, "the listing pushed no undo step: one undo takes the unlink back (rule B21, with B6)", &s0, &back);
}

fn node_types(t: &mut T22) {
    let direct = t.py(&node_types_code());
    let types = at(&direct, "types").as_array().cloned().unwrap_or_default();
    let made = at(&direct, "made").as_array().cloned().unwrap_or_default();
    t.keep("shader.NODES made with nodes.new", json!({"count": types.len(), "bad": at(&direct, "bad")}));
    let differ: Map<String, Value> =
        types.iter().zip(&made).filter(|(kind, m)| kind != m).map(|(kind, m)| (py_str(kind), m.clone())).collect();
    let ok = types.len() == 45
        && made.len() == 45
        && differ.iter().all(|(kind, m)| alias(kind).is_some_and(|a| m.as_str() == Some(a)))
        && !truthy(at(&direct, "bad"))
        && !truthy(at(&direct, "left"));
    t.check("this Blender makes each of the extension's 45 shader node types with nodes.new, in a throwaway material \
             removed again, a known alias aside (rule B21)", ok,
        json!({"count": types.len(), "differ": differ, "bad": at(&direct, "bad"), "left": at(&direct, "left")}));
    let s0 = t.state(0);
    let ops: Vec<Value> =
        types.iter().enumerate().map(|(i, kind)| json!({"op": "add", "node": format!("N{i:02}"), "type": kind})).collect();
    let d = t.data("edit_shader", json!({"material": "All Nodes", "ops": ops}));
    let (after, _, back) = t.after_undo(1, "None");
    let ours = |k: &str| k.chars().count() == 3 && k.starts_with('N') && k[1..].chars().all(|c| c.is_ascii_digit());
    let added: Map<String, Value> = at(at(at(&after, "materials"), "All Nodes"), "nodes").as_object().into_iter()
        .flatten().filter(|(k, _)| ours(k)).map(|(k, v)| (k.clone(), at(v, "type").clone())).collect();
    let made: Vec<Value> =
        types.iter().map(|kind| alias(kind.as_str().unwrap_or("")).map_or_else(|| kind.clone(), |a| json!(a))).collect();
    let want: Map<String, Value> = made.iter().enumerate().map(|(i, kind)| (format!("N{i:02}"), kind.clone())).collect();
    let reported = Value::Array(items(&d, "ops").iter().map(|r| get(r, "type")).collect());
    let (want, added) = (Value::Object(want), Value::Object(added));
    t.check("edit_shader adds all of them to one material in one call, each under its name, a known alias reported as \
             the type it makes (rule B21)", py_eq(&reported, &json!(made)) && py_eq(&added, &want),
        first(diff(&want, &added, ""), 8));
    back_to(t, "one undo takes them back (rule B21, with B6)", &s0, &back);
}

// ---------------------------------------------------------------- isolation

fn paths(t: &mut T22) {
    let got = t.py(PATHS);
    let mut found: Vec<Value> = (0..4).map(|i| nth(&got, i).clone()).filter(truthy).collect();
    found.extend(nth(&got, 4).as_array().cloned().unwrap_or_default());
    let dir = path_text(&t.t.run.dir);
    let mut outside: Vec<Value> = found.iter().filter(|p| !inside(&py_str(p), &dir)).cloned().collect();
    for p in [&t.png, &t.png2, &t.t.inst.root] {
        if !inside(&path_text(p), &dir) {
            outside.push(json!(path_text(p)));
        }
    }
    t.keep("paths", got.clone());
    t.check("Blender's temp folder (autosave, quit.blend), its profile, the open file, every image file, the driver's \
             PNGs and the mailbox are inside the run folder", found.len() >= 4 && outside.is_empty(),
        json!({"outside": outside, "paths": got}));
}

// ---------------------------------------------------------------- background mode

fn background_apply(t: &mut T22) {
    let args = json!({"object": "Applied", "changes": apply()});
    let s0 = t.state(0);
    let (r, d) = t.preview("set_modifiers", &args);
    let s1 = t.state(0);
    t.check("without a window a call that applies previews with a token and changes nothing (rules B20 and S16)",
        get(&d, "executed") == json!(false) && truthy(&get(&d, "confirm")) && py_eq(&s1, &s0),
        json!(clip(&text_of(&r), 400)));
    let r = t.confirmed("set_modifiers", &args, get(&d, "confirm"));
    let e = data_or_empty(&r);
    let after = t.state(0);
    t.check("without a window the confirmed apply works: 26 vertices and 24 faces, the modifier gone, the mesh's name, \
             materials, UV maps and vertex groups kept, no other mesh (rule B20)",
        !is_error(&r) && applied(&s0, &after, &e), json!([clip(&text_of(&r), 600), first(diff(&s0, &after, ""), 8)]));
}

fn background_shader(t: &mut T22) {
    let d = t.data("edit_shader", json!({"material": "Paint", "ops": t.ops(&bg_shader())}));
    let tree = at(at(&t.state(0), "materials"), "Paint").clone();
    let prop = |node: &str, name: &str| get(&get(&get(at(&tree, "nodes"), node), "props"), name);
    t.check("without a window edit_shader patches: a Math node set to multiply feeding Roughness, an image texture with \
             the run's PNG (rule B21)",
        prop("M", "operation") == json!("MULTIPLY")
            && contains(at(&tree, "links"), &json!(["M", "Value", "Principled BSDF", "Roughness"]))
            && prop("Tex", "image") == json!("tiny.png")
            && items(&d, "ops").len() == bg_shader().as_array().map_or(0, Vec::len),
        json!([d, at(&tree, "links")]));
}

// ---------------------------------------------------------------- the run

/// What Blender itself does where the checks depend on it, kept in the record.
fn started(extra: &mut Extra, inst: &Instance, label: &str) -> Value {
    let truth = inst.truth();
    let kept = json!({"probes": get(&truth, "probes"), "stacks": get(&truth, "stacks"),
                      "in_view_layer": get(&truth, "in_view_layer")});
    extra.record.insert(label.to_string(), kept);
    truth
}

fn tester<'a, 'b>(run: &'a mut Run, client: &'a Client, inst: &'a Instance, label: &str, truth: &Value, window: bool,
                  extra: &'b mut Extra) -> T22<'a, 'b> {
    let (png, png2) = (inst.file("tiny.png"), inst.file("tiny2.png"));
    tiny_png(&png, [255, 0, 0]);
    tiny_png(&png2, [0, 0, 255]);
    let probes = get(truth, "probes");
    let probes = if truthy(&probes) { probes } else { json!({}) };
    T22 { t: Tester::new(run, client, inst, label), window, probes, png, png2, extra }
}

/// A group of checks.
type Check = for<'x, 'a, 'b> fn(&'x mut T22<'a, 'b>);

fn window_run(run: &mut Run, extra: &mut Extra, version: &str) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    extra.ours.push(inst.pid());
    if !run.ready(&inst, 120.0) {
        return;
    }
    let label = format!("Blender {}", py_str(at(&inst.truth(), "version")));
    let truth = started(extra, &inst, &label);
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", "accept_item22");
    let mut t = tester(run, &client, &inst, &label, &truth, true, extra);
    t.group("tools/list", listing);
    if !allow_python(&mut *t.t.run, &inst, &label) {
        client.close();
        return;
    }
    // hidden objects last: what Blender does with them is not known before this run
    let groups: [(&str, Check); 15] = [
        ("set_modifiers", stack_patch), ("moves", moves), ("object pointers", pointers), ("failed changes", failures),
        ("apply", applies), ("apply refused", apply_refused), ("changed scene", changed_scene),
        ("edit_shader listing", shader_listing), ("edit_shader patch", shader_patch),
        ("edit_shader failure", shader_failure), ("edit_shader shared", shader_shared), ("Surface warning", surface),
        ("node types", node_types), ("paths", paths), ("hidden objects", hidden),
    ];
    for (name, f) in groups {
        t.group(name, f);
    }
    quits(&mut *t.t.run, &inst, &label);
    client.close();
}

fn background_phase(run: &mut Run, extra: &mut Extra, version: &str) {
    let root = run.dir.join("mailbox-background");
    let args = ["--command", "dbmcp", "--max-seconds", "90", "--allow-python"];
    let inst = run.launch(version, &format!("background-{version}"), &root, true, &args, 0);
    extra.ours.push(inst.pid());
    if !run.ready(&inst, 120.0) {
        return;
    }
    let label = format!("background Blender {}", py_str(at(&inst.truth(), "version")));
    let truth = started(extra, &inst, &label);
    let client = Client::new(&root, &run.dir.join("server-background.txt"), "blender", "accept_item22");
    let mut t = tester(run, &client, &inst, &label, &truth, false, extra);
    let groups: [(&str, Check); 7] = [
        ("paths", paths), ("apply refused", apply_refused), ("changed scene", changed_scene),
        ("failed changes", failures), ("apply", background_apply), ("edit_shader failure", shader_failure),
        ("edit_shader", background_shader),
    ];
    for (name, f) in groups {
        t.group(name, f);
    }
    drop(t);
    client.close();
    let code = inst.proc.wait(120.0);
    run.check(&format!("background Blender {version} stops after --max-seconds and removes its presence (rule B1)"),
        code == Some(0) && inst.presence().is_none(), json!(exit(code)));
}

/// What the run compares at its end.
struct Before {
    profile: BTreeMap<String, (u64, i128)>,
    quit: Option<(u64, i128)>,
    blenders: BTreeSet<u32>,
}

/// The user's profile and quit.blend; other sessions' Blenders coming or going are notes.
fn user_owned(run: &mut Run, extra: &mut Extra, before: &Before) {
    let ours: BTreeSet<u32> = extra.ours.iter().copied().collect();
    let now = blender_pids();
    let went: Vec<u32> = before.blenders.difference(&now).copied().collect();
    let came: Vec<u32> = now.iter().filter(|p| !before.blenders.contains(p) && !ours.contains(p)).copied().collect();
    let meanwhile = json!({"went": went, "came": came});
    let others: Vec<u32> = now.iter().filter(|p| !ours.contains(p)).copied().collect();
    extra.record.insert("other_blenders".into(),
        json!({"before": before.blenders, "after": others, "ours": ours, "went": went, "came": came}));
    let gone = changed(&before.profile, &profile_snapshot());
    let detail = if gone.is_empty() {
        json!("")
    } else {
        json!({"changed": gone.iter().take(10).collect::<Vec<_>>(), "other Blenders meanwhile": meanwhile})
    };
    run.check("the user's Blender profile folder is unchanged", gone.is_empty(), detail);
    let same = stat_or_none(&system_quit()) == before.quit;
    let detail = if same {
        json!("")
    } else {
        json!({"file": path_text(&system_quit()), "other Blenders meanwhile": meanwhile})
    };
    run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched", same, detail);
    let ours: Vec<u32> = ours.into_iter().collect();
    let theirs: Vec<u32> = before.blenders.iter().copied().collect();
    if !went.is_empty() || !came.is_empty() {
        let still: Vec<u32> = before.blenders.intersection(&now).copied().collect();
        note(extra, format!("Blenders this run did not start changed meanwhile (other sessions; this run stops only the \
                             Blenders it started, pids {ours:?}): went {went:?}, came {came:?}; still running {still:?}"));
    } else {
        run.check("Blenders this run did not start are still running, untouched", true,
            json!(format!("pids {theirs:?}; this run's {ours:?}")));
    }
}

pub fn main(args: Vec<String>) -> u8 {
    let (only, versions) = match blender_options(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut run = Run::new("item22", &scene());
    let before = Before { profile: profile_snapshot(), quit: stat_or_none(&system_quit()), blenders: blender_pids() };
    let mut extra = Extra::default();
    let phases = catch_unwind(AssertUnwindSafe(|| {
        if only.iter().any(|o| o == "window") {
            for v in &versions {
                window_run(&mut run, &mut extra, v); // one at a time
            }
        }
        if only.iter().any(|o| o == "background") {
            background_phase(&mut run, &mut extra, versions.last().expect("a version"));
        }
    }));
    if let Err(payload) = phases {
        run.check("the run ends without an error", false, json!(panic_text(&*payload)));
    }
    user_owned(&mut run, &mut extra, &before);
    if !extra.notes.is_empty() {
        println!("{} note(s) about other sessions", extra.notes.len());
    }
    run.finish(vec![("notes", json!(extra.notes)), ("record", Value::Object(extra.record))])
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::live::png_pixels;

    #[test]
    fn near_is_pythons() {
        assert!(near(&json!({"a": [1, 0.5004], "b": "x"}), &json!({"b": "x", "a": [1.0, 0.5]})));
        assert!(!near(&json!({"a": 1}), &json!({"a": 1, "b": 2})) && !near(&json!([1.0]), &json!([1.01])));
        assert!(near(&json!(null), &json!(null)) && !near(&json!("a"), &json!(1)));
    }

    #[test]
    fn the_tiny_png_is_two_by_two_with_one_coloured_pixel() {
        let dir = util::TempDir::new("item22-png").unwrap();
        let path = dir.path().join("tiny.png");
        tiny_png(&path, [255, 0, 0]);
        let (w, h, rows) = png_pixels(&std::fs::read(&path).unwrap()).expect("a PNG");
        assert_eq!((w, h), (2, 2));
        assert_eq!(rows, vec![vec![[255, 0, 0], [255, 255, 255]], vec![[255, 255, 255], [255, 255, 255]]]);
    }

    #[test]
    fn inside_is_by_folder_not_by_prefix() {
        assert!(inside("C:/Run/Item22/window-5.3/temp/blender_x/", r"c:\run\item22"));
        assert!(!inside(r"C:\Run\Item22-other\x", r"C:\Run\Item22") && !inside(r"C:\Run\Item22", r"C:\Run\Item22"));
    }

    #[test]
    fn the_patch_links_are_sorted_as_python_sorts_them() {
        assert_eq!(nth(&patch_links(), 0), &json!(["Glossy", "BSDF", "Mix", "Shader_001"]));
        assert_eq!(bg_shader().as_array().unwrap().len(), 6);
        assert_eq!(py_literal(&json!(null)), "None");
        assert_eq!(py_literal(&json!("Sub 'a'")), r#""Sub 'a'""#);
    }
}
