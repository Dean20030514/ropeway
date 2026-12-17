// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 9a acceptance (protocol/SPEC.md rules B15 to B18, with S9 and S16), ported from
//! tests/blender/accept_item9a.py (plan item 37).
//!
//! `cargo xtask accept blender 9a [--only window,background] [--versions 5.2,5.3]`
//!
//! window:     each version in turn, with a window opened behind other windows, running tests/blender/item4b_scene.py
//!             (its known scene, saved as item4b.blend in the Blender's run folder). set_world, export_file, save_file
//!             and delete_objects are called through the server; what they did is read back with run_blender_python
//!             (switched on by the scene script's test timer, as the user would) and from the files on disk, and
//!             Blender's own undo shows what one undo step takes back. Every guard of the confirmation (S16) has a call
//!             that it stops.
//! background: the newest version in background mode (`--command dbmcp`): the four tools without a window.
//! Isolation as in crate::live::blender; every file a Blender writes is in the run folder. The user's Blender profile
//! folder and the system temp folder's quit.blend are compared before and after. Writes
//! work/blender-runs/item9a-<time>/check.json.

// 0.7071, 1.5708 and 0.7854 are the values the Python driver sent and expected, rounded as a person types them
#![allow(clippy::approx_constant)]
use super::blender_options;
use super::blender3::{exit, tool_names};
use super::scene::{Tester, allow_python, close, diff, num, path_text, quits, scene, srgb_to_linear};
use crate::live::blender::{Run, stat_or_none};
use crate::live::client::Client;
use crate::live::{
    at, clip, contains, data_of, get, is_error, normcase, nth, py_eq, py_sorted, py_str, round, text_of, truthy,
};
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::Duration;

const CONFIRMED: [&str; 3] = ["export_file", "save_file", "delete_objects"];
const WORLD: &str = r#"
def _world():
    w = C.scene.world
    t = w.node_tree
    bg = next(n for n in t.nodes if n.bl_idname == "ShaderNodeBackground")
    env = next((n for n in t.nodes if n.bl_idname == "ShaderNodeTexEnvironment"), None)
    mp = next((n for n in t.nodes if n.bl_idname == "ShaderNodeMapping"), None)
    return {"name": w.name, "nodes": sorted(n.bl_idname for n in t.nodes),
            "color": [round(x, 4) for x in bg.inputs["Color"].default_value[:3]],
            "strength": round(bg.inputs["Strength"].default_value, 4), "linked": bg.inputs["Color"].is_linked,
            "image": bpy.path.abspath(env.image.filepath) if env is not None and env.image else None,
            "turn": round(mp.inputs["Rotation"].default_value[2], 4) if mp is not None else None,
            "camera": w.cycles_visibility.camera, "fake": w.use_fake_user,
            "worlds": sorted(x.name for x in D.worlds)}
"#;
const OBJECTS: &str = r#"
def _objects():
    return {o.name: {"parent": o.parent.name if o.parent else None,
                     "world": [round(x, 4) + 0.0 for x in o.matrix_world.translation]} for o in C.scene.objects}
"#;

/// The folder the exports go to (made when the checks start).
fn out(t: &Tester) -> PathBuf {
    t.inst.folder.join("exports")
}

fn world(t: &Tester) -> Value {
    t.py(&format!("{WORLD}\n_world()"))
}

fn objects(t: &Tester) -> Value {
    t.py(&format!("{OBJECTS}\n_objects()"))
}

fn selection(t: &Tester) -> Value {
    t.py("[sorted(o.name for o in C.view_layer.objects if o.select_get()), \
        C.view_layer.objects.active.name if C.view_layer.objects.active else None]")
}

fn data_or_empty(r: &Value) -> Value {
    if is_error(r) { json!({}) } else { data_of(r) }
}

/// (result, data) of a call without confirm: data has `confirm` when it is a preview.
fn preview(t: &Tester, name: &str, arguments: Value) -> (Value, Value) {
    let r = t.tool(name, arguments);
    let d = data_or_empty(&r);
    (r, d)
}

fn confirmed(t: &Tester, name: &str, mut arguments: Value, token: &Value) -> Value {
    arguments["confirm"] = token.clone();
    t.tool(name, arguments)
}

fn stat_of(path: &Path) -> Option<(u64, i128)> {
    stat_or_none(path)
}

fn text300(r: &Value) -> Value {
    json!(clip(&text_of(r), 300))
}

/// The `file` of each entry of a result's `written`.
fn written(d: &Value) -> Vec<String> {
    get(d, "written").as_array().into_iter().flatten().map(|w| py_str(at(w, "file"))).collect()
}

/// A Python string literal of `text` (JSON's form is one).
fn literal(text: &Value) -> String {
    Value::String(py_str(text)).to_string()
}

// ---------------------------------------------------------------- S9 / S16

fn listing(t: &mut Tester) {
    let listed = t.client.call("tools/list", json!({}), 90.0);
    let tools: Map<String, Value> = at(at(&listed, "result"), "tools")
        .as_array()
        .into_iter()
        .flatten()
        .map(|tool| (py_str(at(tool, "name")), tool.clone()))
        .collect();
    let names: Vec<Value> = tools.keys().map(|n| json!(n)).collect();
    t.check("tools/list gives the 20 Blender tools (rule S9)", names == tool_names(), json!(names));
    let marked: Map<String, Value> = tools
        .iter()
        .filter(|(n, tool)| CONFIRMED.contains(&n.as_str()) || tool.get("_meta").is_some())
        .map(|(n, tool)| {
            let confirm = at(at(tool, "inputSchema"), "properties").get("confirm").is_some();
            (n.clone(), json!([get(tool, "_meta"), at(at(tool, "annotations"), "destructiveHint"), confirm]))
        })
        .collect();
    let want: Map<String, Value> = CONFIRMED
        .iter()
        .map(|n| (n.to_string(), json!([{"anthropic/requiresUserInteraction": true}, true, true])))
        .collect();
    let marked = Value::Object(marked);
    t.check("export_file, save_file and delete_objects are destructive, take confirm and ask Claude Code's user \
        each time (rule S16)", py_eq(&marked, &Value::Object(want)), marked);
}

// ---------------------------------------------------------------- B15

fn after_world_undo(t: &Tester) -> (Value, Value) {
    let v = t.py(&format!("{WORLD}\n_a = _world()\nbpy.ops.ed.undo()\n[_a, None, _world()]"));
    (nth(&v, 0).clone(), nth(&v, 2).clone())
}

fn worlds(t: &mut Tester) {
    let start = world(t);
    let r = t.tool("set_world", json!({"color": "#336699", "strength": 0.5}));
    let d = data_or_empty(&r);
    let (after, undone) = after_world_undo(t);
    let want: Vec<Value> = [0x33, 0x66, 0x99].iter().map(|v| json!(round(srgb_to_linear(f64::from(*v) / 255.0), 4))).collect();
    let ok = !is_error(&r)
        && get(&d, "new_world") == json!(false)
        && py_eq(at(&after, "name"), at(&start, "name"))
        && close(at(&after, "color"), &Value::Array(want), 1e-3)
        && py_eq(at(&after, "strength"), &json!(0.5))
        && py_eq(at(&after, "worlds"), at(&start, "worlds"));
    t.check("set_world changes the plain factory world in place: color (sRGB '#336699' made linear) and strength \
        (rule B15)", ok, json!([text300(&r), after]));
    t.check("one undo step takes set_world back (rule B15, with B6)", py_eq(&undone, &start), json!(diff(&start, &undone, "")));
    let r = t.tool("set_world", json!({"hdri": "forest", "rotation_degrees": 90}));
    let hdri = world(t);
    let image = if truthy(&get(&hdri, "image")) { py_str(at(&hdri, "image")) } else { String::new() };
    let nodes: BTreeSet<String> = at(&hdri, "nodes").as_array().into_iter().flatten().map(py_str).collect();
    let ok = !is_error(&r)
        && truthy(at(&hdri, "linked"))
        && Path::new(&image).file_name().is_some_and(|n| n == "forest.exr")
        && image.contains("studiolights")
        && (num(at(&hdri, "turn")) - 1.5708).abs() < 1e-3
        && ["ShaderNodeTexEnvironment", "ShaderNodeMapping", "ShaderNodeTexCoord"].iter().all(|n| nodes.contains(*n));
    t.check("set_world loads Blender's own HDRI 'forest' and turns it 90 degrees through a Mapping node (rule B15)",
        ok, json!([text300(&r), hdri]));
    let r = t.tool("set_world", json!({"rotation_degrees": -45, "visible_to_camera": false, "strength": 2}));
    let turned = world(t);
    let ok = !is_error(&r)
        && (num(at(&turned, "turn")) + 0.7854).abs() < 1e-3
        && *at(&turned, "camera") == json!(false)
        && py_eq(at(&turned, "strength"), &json!(2))
        && py_eq(at(&turned, "image"), at(&hdri, "image"));
    t.check("set_world turns the HDRI it shows and hides it from Cycles' camera (rule B15)", ok, json!([text300(&r), turned]));
    let r = t.tool("set_world", json!({"color": [0.2, 0.3, 0.4], "visible_to_camera": true}));
    let plain = world(t);
    let ok = !is_error(&r)
        && !truthy(at(&plain, "linked"))
        && py_eq(at(&plain, "nodes"), at(&start, "nodes"))
        && py_eq(at(&plain, "color"), &json!([0.2, 0.3, 0.4]));
    t.check("a color takes the HDRI's nodes out again (rule B15)", ok, plain.clone());
    let missing = path_text(&out(t).join("no-such.exr"));
    let cases = [
        (json!({}), vec!["nothing to set"], "nothing"),
        (json!({"color": [0, 0, 0], "hdri": "forest"}), vec!["not both"], "both color and hdri"),
        (json!({"hdri": missing}), vec!["no file"], "an HDRI file that does not exist"),
        (json!({"hdri": "forest.exr/../x"}), vec!["absolute"], "a relative HDRI path"),
        (json!({"rotation_degrees": 10}), vec!["rotation_degrees"], "a turn while the world shows a color"),
    ];
    for (args, words, what) in cases {
        let (ok, text) = t.refused("set_world", args, &words);
        let ok = ok && py_eq(&world(t), &plain);
        t.check(&format!("set_world refuses {what} and changes nothing (rule B15)"), ok, json!(text));
    }
    // a world with a node setup of its own, then a world shared with another scene
    t.py("_t = C.scene.world.node_tree\n_t.nodes.new('ShaderNodeMath')\nNone");
    let custom = world(t);
    let (ok, text) = t.refused("set_world", json!({"strength": 3}), &["node setup of its own", "give color or hdri"]);
    let ok = ok && py_eq(&world(t), &custom);
    t.check("set_world refuses to change a custom world without color or hdri, saying why (rule B15)", ok, json!(text));
    let r = t.tool("set_world", json!({"color": "#ff0000"}));
    let d = data_or_empty(&r);
    let made = world(t);
    let name = literal(at(&custom, "name"));
    let kept = t.py(&format!("[D.worlds[{name}].use_fake_user, \
        'ShaderNodeMath' in [n.bl_idname for n in D.worlds[{name}].node_tree.nodes]]"));
    let notes = get(&d, "notes");
    let ok = !is_error(&r)
        && get(&d, "new_world") == json!(true)
        && !py_eq(at(&made, "name"), at(&custom, "name"))
        && py_eq(&kept, &json!([true, true]))
        && notes.as_array().into_iter().flatten().any(|n| py_str(n).contains("kept"));
    t.check("a custom world is kept with a fake user and the scene gets a new world (rule B15)", ok,
        json!([clip(&text_of(&r), 400), kept]));
    t.py("_s = bpy.data.scenes.new('Other Scene')\n_s.world = C.scene.world\nNone");
    let (ok, text) = t.refused("set_world", json!({"strength": 3}), &["shared with scene", "Other Scene"]);
    t.check("set_world refuses to change a world shared with another scene without color or hdri (rule B15)", ok,
        json!(text));
    let r = t.tool("set_world", json!({"hdri": "city"}));
    let d = data_or_empty(&r);
    let shared = t.py(&format!("[D.scenes['Other Scene'].world.name, D.worlds[{}].use_fake_user]", literal(at(&made, "name"))));
    let ok = !is_error(&r) && get(&d, "new_world") == json!(true) && py_eq(&shared, &json!([at(&made, "name"), false]));
    t.check("with an HDRI the shared world stays with the other scene, without a fake user (rule B15)", ok,
        json!([text300(&r), shared]));
    t.py("bpy.data.scenes.remove(D.scenes['Other Scene'])\nNone");
}

// ---------------------------------------------------------------- B16

/// (name, (size, mtime)) of the files in a folder.
fn stats(dir: &Path) -> Vec<(String, Option<(u64, i128)>)> {
    let mut found: Vec<_> = fs::read_dir(dir)
        .map(|e| e.flatten().map(|e| (e.file_name().to_string_lossy().into_owned(), stat_of(&e.path()))).collect())
        .unwrap_or_default();
    found.sort();
    found
}

fn exports(t: &mut Tester) {
    let out = out(t);
    let sel = selection(t);
    let fbx = out.join("rock.fbx");
    let r = t.tool("export_file", json!({"file": path_text(&fbx), "objects": ["Rock"]}));
    let d = data_or_empty(&r);
    let ok = !is_error(&r)
        && py_eq(&get(&d, "objects"), &json!(["Rock"]))
        && written(&d) == ["rock.fbx"]
        && fbx.is_file()
        && py_eq(&selection(t), &sel);
    let now = selection(t);
    t.check("export_file writes an FBX of the named object, lists the file and puts the selection back (rule B16)",
        ok, json!([clip(&text_of(&r), 400), now]));
    for (name, files) in [("cube.glb", vec!["cube.glb"]), ("cube.obj", vec!["cube.mtl", "cube.obj"]),
        ("cube.usdz", vec!["cube.usdz"])] {
        let r = t.tool("export_file", json!({"file": path_text(&out.join(name))}));
        let d = data_or_empty(&r);
        let mut got = written(&d);
        got.sort();
        let ok = !is_error(&r) && py_eq(&get(&d, "objects"), nth(&sel, 0)) && got == files;
        t.check(&format!("export_file writes {name} of the selected object with the files that go with it (rule B16)"),
            ok, json!(clip(&text_of(&r), 400)));
    }
    let usd = out.join("rock.usdc");
    let r = t.tool("export_file", json!({"file": path_text(&usd), "objects": ["Rock"],
        "options": {"export_materials": false}}));
    t.check("export_file writes USD with an exporter option (rule B16)", !is_error(&r) && usd.is_file(), text300(&r));
    // a .gltf writes its textures next to it: a second export over the same textures is refused
    t.py("_m = D.materials['Shared Mat']\n_n = _m.node_tree.nodes.new('ShaderNodeTexImage')\n\
        _n.image = D.images['Abs Tex']\n_m.node_tree.links.new(_n.outputs['Color'], \
        _m.node_tree.nodes['Principled BSDF'].inputs['Base Color'])\nNone");
    let gltf_dir = out.join("gltf");
    fs::create_dir_all(&gltf_dir).unwrap_or_else(|e| panic!("{}: {e}", gltf_dir.display()));
    let r = t.tool("export_file", json!({"file": path_text(&gltf_dir.join("rock.gltf")), "objects": ["Rock"]}));
    let d = data_or_empty(&r);
    let files = written(&d);
    let images: Vec<String> =
        files.iter().filter(|f| f.to_lowercase().ends_with(".png") || f.to_lowercase().ends_with(".jpg")).cloned().collect();
    let ok = !is_error(&r) && files.iter().any(|f| f == "rock.gltf") && files.iter().any(|f| f == "rock.bin")
        && images.len() == 1;
    t.check("a .gltf export writes its .bin and texture next to it (rule B16)", ok, json!(clip(&text_of(&r), 400)));
    let before = stats(&gltf_dir);
    let mut words = vec!["exist", "replace"];
    words.extend(images.iter().map(String::as_str));
    let other = gltf_dir.join("other.gltf");
    let (ok, text) = t.refused("export_file", json!({"file": path_text(&other), "objects": ["Rock"]}), &words);
    t.check("a new .gltf whose texture would overwrite one in its folder is refused, found by a trial export \
        (rule B16)", ok && before == stats(&gltf_dir) && !other.exists(), json!(text));
    // options are checked against the exporter's own properties
    let opt = out.join("opt.fbx");
    let cases = [
        (json!({"no_such_option": 1}), vec!["not an option", "use_mesh_modifiers"], "an unknown option"),
        (json!({"use_mesh_modifiers": 1}), vec!["true or false"], "a wrong type"),
        (json!({"axis_up": "UP"}), vec!["must be one of"], "an enum value it lacks"),
        (json!({"batch_mode": "SCENE"}), vec!["not accepted"], "batch mode"),
        (json!({"path_mode": "COPY"}), vec!["COPY"], "copying textures"),
    ];
    for (options, words, what) in cases {
        let (ok, text) = t.refused("export_file", json!({"file": path_text(&opt), "options": options}), &words);
        t.check(&format!("export_file refuses {what} and writes nothing (rule B16)"), ok && !opt.exists(), json!(text));
    }
    let (ok, text) = t.refused("export_file", json!({"file": path_text(&out.join("x.stl"))}), &["must end in"]);
    t.check("export_file refuses a format it does not write (rule B16)", ok, json!(text));
    t.py("D.objects['Mirror'].hide_set(True)\nNone");
    let (ok, text) = t.refused("export_file", json!({"file": path_text(&out.join("m.fbx")), "objects": ["Mirror"]}), &["hidden"]);
    t.check("export_file refuses a hidden object (exporters would leave it out) (rule B16)", ok, json!(text));
    t.py("D.objects['Mirror'].hide_set(False)\nNone");
    overwrite_export(t, &fbx);
}

fn overwrite_export(t: &mut Tester, fbx: &Path) {
    let mut args = json!({"file": path_text(fbx), "objects": ["Rock"]});
    let first = stat_of(fbx);
    let (ok, text) = t.refused("export_file", args.clone(), &["exist", "replace"]);
    t.check("export_file refuses an existing file without replace (rule B16)", ok && stat_of(fbx) == first, json!(text));
    args["replace"] = json!(true);
    let (r, d) = preview(t, "export_file", args.clone());
    let will: Vec<String> = get(&get(&d, "preview"), "will_overwrite")
        .as_array()
        .into_iter()
        .flatten()
        .map(|w| py_str(at(w, "file")))
        .collect();
    let ok = get(&d, "executed") == json!(false) && truthy(&get(&d, "confirm")) && will == [path_text(fbx)]
        && stat_of(fbx) == first;
    t.check("with replace, export_file only previews: the file it would overwrite and a token (rules B16 and S16)",
        ok, json!(clip(&text_of(&r), 400)));
    let mut other = args.clone();
    other["objects"] = json!(["Rock", "Cube"]);
    let r = confirmed(t, "export_file", other, &get(&d, "confirm"));
    t.check("a token for other arguments is refused and nothing is written (rule S16)",
        is_error(&r) && text_of(&r).contains("参数和预览时不同") && stat_of(fbx) == first, text300(&r));
    let (_, d) = preview(t, "export_file", args.clone());
    std::thread::sleep(Duration::from_millis(50));
    // the target changes after the preview
    fs::OpenOptions::new().append(true).open(fbx).and_then(|mut f| f.write_all(b"\0")).unwrap_or_else(|e| panic!("{e}"));
    let changed = stat_of(fbx);
    let r = confirmed(t, "export_file", args.clone(), &get(&d, "confirm"));
    t.check("a file that changed after the preview is not overwritten (rule S16)",
        is_error(&r) && text_of(&r).contains("changed since the preview") && stat_of(fbx) == changed, text300(&r));
    let (_, d) = preview(t, "export_file", args.clone());
    let r = confirmed(t, "export_file", args.clone(), &get(&d, "confirm"));
    let e = data_or_empty(&r);
    t.check("confirmed, export_file overwrites the file and says so (rules B16 and S16)",
        !is_error(&r) && py_eq(&get(&e, "overwritten"), &json!(["rock.fbx"])) && stat_of(fbx) != changed, text300(&r));
    let r = confirmed(t, "export_file", args, &get(&d, "confirm"));
    t.check("a used token is refused (rule S16)", is_error(&r) && text_of(&r).contains("已经用过"),
        json!(clip(&text_of(&r), 200)));
}

// ---------------------------------------------------------------- B18

fn keys(v: &Value) -> BTreeSet<String> {
    v.as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default()
}

fn deletes(t: &mut Tester) {
    t.py("D.objects['Rock.001'].parent = D.objects['Rock']\n\
        _c = D.objects['Plain Ball'].constraints.new('COPY_LOCATION')\n_c.target = D.objects['Rock']\n\
        _e = D.objects.new('Boss', None)\nC.scene.collection.objects.link(_e)\n_e.location = (2, 2, 2)\n\
        D.objects['Child'].parent = _e\nD.objects['Child'].matrix_parent_inverse = _e.matrix_world.inverted()\nNone");
    let start = objects(t);
    let (r, d) = preview(t, "delete_objects", json!({"objects": ["Rock"]}));
    let p = d.get("preview").cloned().unwrap_or(json!({}));
    let names = py_sorted(get(&p, "will_delete").as_array().into_iter().flatten().map(|x| at(x, "name").clone()));
    let affected: Vec<Value> = get(&p, "affected").as_array().into_iter().flatten().map(|a| at(a, "object").clone()).collect();
    let ok = get(&d, "executed") == json!(false)
        && truthy(&get(&d, "confirm"))
        && py_eq(&names, &json!(["Rock", "Rock.001"]))
        && py_eq(&get(&p, "data_left_unused"), &json!(["Mesh Rock Mesh", "Mesh Rock Mesh B"]))
        && py_eq(&Value::Array(affected), &json!(["Plain Ball"]))
        && py_str(&p.get("note").cloned().unwrap_or(json!(""))).contains("#167406")
        && py_eq(&objects(t), &start);
    t.check("delete_objects first previews: the object and its child, the data they alone use, the constraint \
        pointing at it, the undo warning; nothing goes (rules B18 and S16)", ok, json!(clip(&text_of(&r), 600)));
    let r = confirmed(t, "delete_objects", json!({"objects": ["Rock"], "include_children": true}), &get(&d, "confirm"));
    t.check("a token for other arguments deletes nothing (rule S16)", is_error(&r) && py_eq(&objects(t), &start),
        json!(clip(&text_of(&r), 200)));
    let (_, d) = preview(t, "delete_objects", json!({"objects": ["Rock"]}));
    let r = confirmed(t, "delete_objects", json!({"objects": ["Rock"]}), &get(&d, "confirm"));
    let v = t.py(&format!("{OBJECTS}\n_a = _objects()\nbpy.ops.ed.undo()\n[_a, None, _objects()]"));
    let (gone, back) = (nth(&v, 0).clone(), nth(&v, 2).clone());
    let left: BTreeSet<String> = keys(&start).difference(&keys(&gone)).cloned().collect();
    let ok = !is_error(&r)
        && !contains(&gone, &json!("Rock"))
        && !contains(&gone, &json!("Rock.001"))
        && left == BTreeSet::from(["Rock".to_string(), "Rock.001".to_string()]);
    t.check("confirmed, delete_objects deletes the object and its child (rule B18)", ok, text300(&r));
    t.check("one undo step brings them back (rule B18, with B6)", py_eq(&back, &start), json!(diff(&start, &back, "")));
    let (r, d) = preview(t, "delete_objects", json!({"objects": ["Boss"], "include_children": false}));
    t.check("without include_children the preview names the child that stays (rule B18)",
        py_eq(&get(&get(&d, "preview"), "children_kept"), &json!(["Child"])), text300(&r));
    let r = confirmed(t, "delete_objects", json!({"objects": ["Boss"], "include_children": false}), &get(&d, "confirm"));
    let now = objects(t);
    let ok = !is_error(&r)
        && !contains(&now, &json!("Boss"))
        && at(at(&now, "Child"), "parent").is_null()
        && py_eq(at(at(&now, "Child"), "world"), at(at(&start, "Child"), "world"));
    t.check("the child that stays keeps its place in the world, without a parent (rule B18)", ok,
        json!([clip(&text_of(&r), 300), get(&now, "Child")]));
    let (_, d) = preview(t, "delete_objects", json!({"objects": ["Multi Slot"]}));
    t.py("D.objects['Scaled Box'].parent = D.objects['Multi Slot']\nNone"); // the scene changes
    let before = objects(t);
    let r = confirmed(t, "delete_objects", json!({"objects": ["Multi Slot"]}), &get(&d, "confirm"));
    let ok = is_error(&r) && text_of(&r).contains("changed since the preview") && py_eq(&objects(t), &before);
    t.check("after the scene changed (a new child) the confirmed call deletes nothing (rule S16)", ok, text300(&r));
    let r = t.tool("delete_objects", json!({"objects": ["Multi Slot"], "confirm": "0123456789abcdef"}));
    let ok = is_error(&r) && text_of(&r).contains("无效") && py_eq(&objects(t), &before);
    t.check("a made-up token deletes nothing (rule S16)", ok, json!(clip(&text_of(&r), 200)));
}

// ---------------------------------------------------------------- B17

fn saves(t: &mut Tester, truth: &Value) {
    let first = PathBuf::from(py_str(at(truth, "file")));
    let backup_of = |p: &Path| PathBuf::from(format!("{}1", path_text(p)));
    let target = t.inst.folder.join("saved.blend");
    let r = t.tool("save_file", json!({"file": path_text(&target)}));
    let d = data_or_empty(&r);
    let open = |d: &Value| normcase(&py_str(&d.get("open_file").cloned().unwrap_or(json!(""))));
    let ok = !is_error(&r) && get(&d, "overwritten") == json!(false) && target.is_file()
        && open(&d) == normcase(&path_text(&target));
    t.check("save_file writes a new file at once (Save As: it becomes the open file) (rule B17)", ok, text300(&r));
    let copy = t.inst.folder.join("copy.blend");
    let r = t.tool("save_file", json!({"file": path_text(&copy), "copy": true}));
    let d = data_or_empty(&r);
    t.check("with copy, save_file writes a copy and the open file stays (rule B17)",
        !is_error(&r) && copy.is_file() && open(&d) == normcase(&path_text(&target)), text300(&r));
    t.py("bpy.ops.object.empty_add()\nNone"); // an unsaved change
    let saved = stat_of(&target);
    let (r, d) = preview(t, "save_file", json!({}));
    let p = get(&d, "preview");
    let ok = get(&d, "executed") == json!(false)
        && get(&p, "open_file") == json!(true)
        && get(&p, "unsaved_changes") == json!(true)
        && get(&p, "backup").as_str() == Some(path_text(&backup_of(&target)).as_str())
        && stat_of(&target) == saved;
    t.check("saving over the open file only previews: the file, unsaved changes, the backup (rules B17 and S16)", ok,
        json!(clip(&text_of(&r), 400)));
    std::thread::sleep(Duration::from_millis(50));
    t.py("bpy.ops.wm.save_mainfile()\nNone"); // the file changes after the preview
    let saved = stat_of(&target);
    let r = confirmed(t, "save_file", json!({}), &get(&d, "confirm"));
    t.check("a file that changed after the preview is not overwritten (rule S16)",
        is_error(&r) && text_of(&r).contains("changed since the preview") && stat_of(&target) == saved, text300(&r));
    let (old, backup) = (stat_of(&first), stat_of(&backup_of(&first)));
    let (_, d) = preview(t, "save_file", json!({"file": path_text(&first)}));
    let r = confirmed(t, "save_file", json!({"file": path_text(&first)}), &get(&d, "confirm"));
    let e = data_or_empty(&r);
    let now_backup = stat_of(&backup_of(&first));
    let ok = !is_error(&r)
        && get(&e, "overwritten") == json!(true)
        && get(&e, "backup").as_str() == Some(path_text(&backup_of(&first)).as_str())
        && now_backup.is_some()
        && now_backup != backup
        && now_backup.map(|s| s.0) == Some(old.unwrap_or_else(|| panic!("no {}", first.display())).0)
        && stat_of(&first) != old;
    t.check("confirmed, save_file overwrites an existing file, Blender keeping the old one as .blend1 (rule B17)", ok,
        text300(&r));
    let cases = [
        (json!({"file": "relative.blend"}), vec!["absolute"], "a relative path"),
        (json!({"file": path_text(&t.inst.folder.join("x.txt"))}), vec![".blend"], "another extension"),
        (json!({"file": path_text(&t.inst.folder.join("nope").join("x.blend"))}), vec!["does not exist"], "a missing folder"),
    ];
    for (args, words, what) in cases {
        let (ok, text) = t.refused("save_file", args, &words);
        t.check(&format!("save_file refuses {what} (rule B17)"), ok, json!(text));
    }
}

// ---------------------------------------------------------------- background

fn background(t: &mut Tester) {
    let r = t.tool("set_world", json!({"color": [0.5, 0.5, 0.5]}));
    t.check("without a window set_world works (rule B15)", !is_error(&r), text300(&r));
    let obj = out(t).join("bg.obj");
    let r = t.tool("export_file", json!({"file": path_text(&obj), "objects": ["Rock"]}));
    t.check("without a window export_file writes OBJ (rule B16)", !is_error(&r) && obj.is_file(), text300(&r));
    let (_, d) = preview(t, "delete_objects", json!({"objects": ["Rock"]}));
    let r = confirmed(t, "delete_objects", json!({"objects": ["Rock"]}), &get(&d, "confirm"));
    t.check("without a window delete_objects deletes after the preview (rule B18)",
        !is_error(&r) && !contains(&objects(t), &json!("Rock")), text300(&r));
    let (_, d) = preview(t, "save_file", json!({}));
    let r = confirmed(t, "save_file", json!({}), &get(&d, "confirm"));
    let ok = get(&d, "executed") == json!(false) && !is_error(&r) && get(&data_of(&r), "overwritten") == json!(true);
    t.check("without a window save_file overwrites the open file after the preview (rule B17)", ok, text300(&r));
}

fn exports_folder(t: &Tester) {
    let out = out(t);
    fs::create_dir_all(&out).unwrap_or_else(|e| panic!("{}: {e}", out.display()));
}

fn window_run(run: &mut Run, version: &str) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", "accept_item9a");
    let mut t = Tester::new(run, &client, &inst, &label);
    exports_folder(&t);
    t.group("tools/list", listing);
    if !allow_python(run, &inst, &label) {
        client.close();
        return;
    }
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("set_world", worlds);
    t.group("export_file", exports);
    t.group("delete_objects", deletes);
    t.group("save_file", |t| saves(t, &truth));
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
    let client = Client::new(&root, &run.dir.join("server-background.txt"), "blender", "accept_item9a");
    let label = format!("background Blender {}", py_str(at(&truth, "version")));
    let mut t = Tester::new(run, &client, &inst, &label);
    exports_folder(&t);
    t.group("background", background);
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
    let mut run = Run::new("item9a", &scene());
    run.guarded(true, |run| {
        if only.iter().any(|o| o == "window") {
            for v in &versions {
                window_run(run, v);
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
    fn the_hex_colour_is_made_linear_as_blender_reads_it() {
        // round(srgb_to_linear(int(h, 16) / 255), 4) in Python for '33', '66', '99'
        let got: Vec<f64> = [0x33, 0x66, 0x99].iter().map(|v| round(srgb_to_linear(f64::from(*v) / 255.0), 4)).collect();
        assert_eq!(got, [0.0331, 0.1329, 0.3185]);
        assert_eq!(literal(&json!("World")), "\"World\"");
        assert_eq!(written(&json!({"written": [{"file": "cube.obj"}, {"file": "cube.mtl"}]})), ["cube.obj", "cube.mtl"]);
        assert!(written(&json!({})).is_empty());
    }
}
