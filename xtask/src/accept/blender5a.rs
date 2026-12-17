// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 5a acceptance, Blender side (protocol/SPEC.md rule B13, with S9), ported from
//! tests/blender/accept_item5a.py (plan item 37).
//!
//! `cargo xtask accept blender 5a [--package <folder>] [--versions 5.2,5.3] [--bridge <repo>]`
//!
//! Blenders as crate::accept::blender5 starts them. The package is the one export_to_blender wrote in the newest Daz
//! run of tests/daz/accept_item5a.py (<run>/pkg-mcp), or --package. Through the server: refusals change nothing and
//! add no undo step; Edit Mode and a disabled DazBlenderBridge are refused; the import makes what the package holds,
//! as DazBlenderBridge's importer does with its defaults, and one undo takes all of it back; an importer that fails
//! part-way (a planted failure) leaves nothing behind. Cameras (DazBlenderBridge 0.4.0, its plan item 19.1; skipped
//! with an older --bridge): a package of two cameras, written with --bridge's own dbb_format, makes camera rows with
//! their package ids, the active one the scene camera at its render size (set_camera false leaves the scene camera
//! alone), one undo takes it back, and an importer that fails after setting the scene camera leaves the scene camera,
//! render size and pixel aspect as they were (negative control: with the scene settings list as it was before, they
//! stay changed). Lights and world (DazBlenderBridge 0.4.0, its plan item 19.2 and commit dbdaea3; skipped with an
//! older --bridge): its cube figure with four lights, Iray's environment and tone mapper; light rows with their
//! package ids, set_world (default true) makes a new world the scene's and sets the exposure, the world it replaced
//! keeping a fake user, set_world false leaves both, one undo takes it back, and an importer that fails after setting
//! the world leaves the world, its fake user and the exposure as they were (negative control: with the scene settings
//! list as it was before, the scene loses its world). Writes work/blender-runs/item5a-<time>/check.json and
//! record.json.
//!
//! Undo bookkeeping as in crate::accept::scene: run_blender_python pushes an undo step of its own after its code.

use super::blender5::{
    BRIDGE, Options, STATE, T5, busy_seen, catalog_order, listed, literal, newest, options, presence, scene, window_run,
    write_record,
};
use super::scene::{Tester, allow_python, diff, first, path_text, refusals};
use crate::live::blender::Run;
use crate::live::{at, get, nth, py_eq, py_sorted, py_str, round, truthy};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};
use std::path::Path;

const UNDO_NAME: &str = "DazBlenderMCP import_daz_package";

// the scene camera and render size, which set_camera changes (DazBlenderBridge's cameras.set_scene_camera)
const CAMERA: &str = "[C.scene.camera.name if C.scene.camera else None, C.scene.render.resolution_x, \
                      C.scene.render.resolution_y, round(C.scene.render.pixel_aspect_x, 3), \
                      round(C.scene.render.pixel_aspect_y, 3)]";
// bridge.py's SCENE_SETTINGS before the cameras: the negative control puts it back for one failed import
const OLD_SETTINGS: &str = r#"(("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"), ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"))"#;
// the scene's world, view exposure and the worlds with a fake user, which set_world changes (DazBlenderBridge's
// lighting.set_world)
const WORLD: &str = "[C.scene.world.name if C.scene.world else None, round(C.scene.view_settings.exposure, 4), \
                     sorted(w.name for w in D.worlds if w.use_fake_user)]";
// bridge.py's SCENE_SETTINGS with the cameras, before the lights: the lights' negative control
const CAMERA_SETTINGS: &str = r#"(("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"), ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"), ("", "camera"), ("render", "resolution_x"), ("render", "resolution_y"), ("render", "pixel_aspect_x"), ("render", "pixel_aspect_y"))"#;
// this repository's bridge module, found by its name's end
const OURS: &str = "next(m for n, m in sys.modules.items() if n.endswith('.dazblender_mcp.bridge'))";

fn read(path: &Path) -> Value {
    let text = fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(&text).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

/// The package's manifest and its objects as their files say: id -> [type, label, vertex count, morph count].
fn package_objects(folder: &Path) -> (Value, Map<String, Value>) {
    let manifest = read(&folder.join("manifest.json"));
    let mut out = Map::new();
    for entry in at(&manifest, "objects").as_array().into_iter().flatten() {
        let rec = read(&folder.join(py_str(at(entry, "file"))));
        let morphs = get(&rec, "morphs").as_array().map_or(0, Vec::len);
        let row = json!([at(&rec, "type"), at(&rec, "label"), at(at(&rec, "mesh"), "vertex_count"), morphs]);
        out.insert(py_str(at(entry, "id")), row);
    }
    (manifest, out)
}

fn rows(d: &Value) -> Vec<Value> {
    at(d, "objects").as_array().cloned().unwrap_or_default()
}

fn import(t: &T5, arguments: Value) -> Value {
    t.data("import_daz_package", arguments, 180.0)
}

fn refused(t: &T5, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
    t.refused("import_daz_package", arguments, words, code)
}

/// try: `body` finally: `after`.
fn finally(t: &mut T5, body: impl FnOnce(&mut T5), after: impl FnOnce(&mut T5)) {
    let r = catch_unwind(AssertUnwindSafe(|| body(&mut *t)));
    after(t);
    if let Err(payload) = r {
        resume_unwind(payload);
    }
}

// ---------------------------------------------------------------- refusals and failures

/// Manifests that must be refused before anything changes, written into this Blender's run folder.
fn bad_copies(t: &T5) -> BTreeMap<&'static str, String> {
    let manifest = read(&t.manifest());
    let mut out = BTreeMap::new();
    let changes = [("other-direction", ("direction", json!("blender_to_daz"))), ("other-version", ("format_version", json!("9.9"))),
        ("other-format", ("format", json!("something")))];
    for (name, (key, value)) in changes {
        let folder = t.t.inst.folder.join(name);
        fs::create_dir(&folder).unwrap_or_else(|e| panic!("{}: {e}", folder.display()));
        let mut changed = manifest.clone();
        changed[key] = value;
        fs::write(folder.join("manifest.json"), changed.to_string()).unwrap();
        out.insert(name, path_text(&folder));
    }
    let folder = t.t.inst.folder.join("broken-json");
    fs::create_dir(&folder).unwrap_or_else(|e| panic!("{}: {e}", folder.display()));
    fs::write(folder.join("manifest.json"), "{").unwrap();
    out.insert("broken-json", path_text(&folder));
    out
}

fn refusal_checks(t: &mut T5) {
    let copies = bad_copies(t);
    let manifest = read(&t.manifest());
    let one_object = format!("{}\\{}", path_text(&t.package), py_str(at(nth(at(&manifest, "objects"), 0), "file")));
    // planted: DazBlenderBridge's importer fails after it has made the armature and the first mesh
    let planted = t.py(&format!(
        "import sys\n_imp = sys.modules['{BRIDGE}.importer']\n_imp._dbmcp_saved = _imp.add_vertex_groups\n\
         def _boom(*a, **k):\n    raise RuntimeError('planted failure')\n_imp.add_vertex_groups = _boom\nTrue"
    ));
    let s_before = t.state(0, false);
    t.tool("set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]}), 180.0);
    let s1 = t.state(0, false);
    let package = path_text(&t.package);
    let cases: Vec<(Value, Vec<&str>)> = vec![
        (json!({"manifest": "pkg/manifest.json"}), vec!["absolute path"]),
        (json!({"manifest": format!("{package}/../x/manifest.json")}), vec!["'..'"]),
        (json!({"manifest": path_text(&t.package.join("nope.json"))}), vec!["does not exist"]),
        (json!({"manifest": one_object}), vec!["is not a manifest.json"]),
        (json!({"manifest": path_text(&t.package.join("objects"))}), vec!["no manifest.json"]),
        (json!({"manifest": copies["other-direction"]}), vec!["blender_to_daz"]),
        (json!({"manifest": copies["other-version"]}), vec!["format version", "9.9"]),
        (json!({"manifest": copies["other-format"]}), vec!["not a DazBlenderBridge exchange package"]),
        (json!({"manifest": copies["broken-json"]}), vec!["cannot be read"]),
    ];
    let results: Vec<(bool, String)> = cases.into_iter().map(|(a, w)| refused(t, a, &w, "invalid_arguments")).collect();
    let s2 = t.state(0, false);
    let (all, texts) = refusals(&results, 3);
    t.check("bad paths and manifests are refused as invalid_arguments and change nothing (rule B13)",
        planted == json!(true) && all && py_eq(&s2, &s1), json!([texts, first(diff(&s1, &s2, ""), 6)]));
    let manifest_path = path_text(&t.manifest());
    let failed = refused(t, json!({"manifest": manifest_path}), &["planted failure", "nothing was changed"], "failed");
    let s3 = t.state(0, false);
    t.check("an importer that fails part-way leaves nothing behind: no new data-blocks, the scene settings, selection \
             and active object as they were (rule B13)", failed.0 && py_eq(&s3, &s1),
        json!([failed.1, first(diff(&s1, &s3, ""), 8)]));
    let back = t.state(4, false);
    t.check("refused and failed imports add no undo step: four undos reach the state before the last change (rule B13)",
        py_eq(&back, &s_before), first(diff(&s_before, &back, ""), 8));
    t.py(&format!(
        "import sys\n_imp = sys.modules['{BRIDGE}.importer']\n_imp.add_vertex_groups = _imp._dbmcp_saved\n\
         del _imp._dbmcp_saved\nTrue"
    ));

    let mode = t.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode");
    let r = refused(t, json!({"manifest": manifest_path}), &["Object Mode"], "failed");
    let mode2 = t.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode");
    t.check("in Edit Mode the import is refused with a clear reason (rule B13)",
        mode == json!("EDIT_MESH") && r.0 && mode2 == json!("OBJECT"), json!([mode, [r.0, r.1], mode2]));
}

/// Last: after the Bridge extension was disabled and enabled again, an import through an operator crashed Blender 5.3
/// (measured 2026-12-06, bridge.py's docstring).
fn bridge_off(t: &mut T5) {
    let off = t.py(&format!(
        "import addon_utils\naddon_utils.disable('{BRIDGE}', default_set=True)\n'{BRIDGE}' in C.preferences.addons"
    ));
    let r = refused(t, json!({"manifest": path_text(&t.manifest())}), &["DazBlenderBridge is not enabled"], "failed");
    let on = t.py(&format!(
        "import addon_utils\naddon_utils.enable('{BRIDGE}', default_set=True)\n'{BRIDGE}' in C.preferences.addons"
    ));
    t.check("without the DazBlenderBridge extension the import says so (rule B13; the import below, with it enabled \
             again, is the negative control)", off == json!(false) && r.0 && on == json!(true), json!([off, [r.0, r.1], on]));
}

// ---------------------------------------------------------------- the import

/// [before, after] of a scene change as the result gives it, floats rounded to 4 places.
fn rounded(pair: &Value) -> Value {
    let items = pair.as_array().cloned().unwrap_or_default();
    Value::Array(items.into_iter().map(|x| if x.is_f64() { json!(round(x.as_f64().unwrap(), 4)) } else { x }).collect())
}

fn imports(t: &mut T5) {
    let (manifest, objects) = package_objects(&t.package);
    let s0 = t.state(0, false);
    // the folder works as well as the file
    let (r, seconds, seen) = t.timed("import_daz_package", json!({"manifest": path_text(&t.package)}), 180.0);
    if crate::live::is_error(&r) {
        panic!("Problem: import_daz_package: {}", crate::live::clip(&crate::live::text_of(&r), 800));
    }
    let d = crate::live::data_of(&r);
    let (after, back) = t.after_undo(1);
    t.keep("", json!({"result": d, "seconds": seconds, "presence": presence(&seen)}));
    let mut made = Map::new();
    for row in rows(&d) {
        let pid = at(&row, "package_id");
        if truthy(pid) {
            made.insert(py_str(pid), json!([at(&row, "type"), get(&row, "vertices"), get(&row, "shape_keys")]));
        }
    }
    let want: Map<String, Value> =
        objects.iter().map(|(pid, o)| (pid.clone(), json!(["MESH", nth(o, 2), nth(o, 3)]))).collect();
    let (made, want) = (Value::Object(made), Value::Object(want));
    t.check("import_daz_package makes one mesh per package object with the package's vertex and morph counts (rule B13)",
        py_eq(&made, &want), first(diff(&want, &made, ""), 10));
    let armatures: Vec<Value> = rows(&d).into_iter().filter(|r| at(r, "type") == "ARMATURE").collect();
    let figures = objects.values().any(|o| nth(o, 0) == "figure");
    let keys = |s: &Value| -> Vec<Value> { at(s, "objects").as_object().map_or(Vec::new(), |m| m.keys().map(|k| json!(k)).collect()) };
    let before_keys = keys(&s0);
    let new = py_sorted(keys(&after).into_iter().filter(|k| !before_keys.contains(k)));
    let names = py_sorted(rows(&d).iter().map(|r| at(r, "name").clone()));
    let collections = at(&d, "collections").clone();
    let mut both: Vec<Value> = at(&s0, "collections").as_array().cloned().unwrap_or_default();
    both.extend(collections.as_array().cloned().unwrap_or_default());
    let new_len = new.as_array().map_or(0, Vec::len);
    let ok = (if figures { !armatures.is_empty() } else { armatures.is_empty() })
        && collections.as_array().map_or(0, Vec::len) == 1
        && py_eq(at(&d, "objects_total"), &json!(new_len))
        && py_eq(&names, &new)
        && py_eq(at(&after, "collections"), &py_sorted(both));
    let new20: Vec<Value> = new.as_array().cloned().unwrap_or_default().into_iter().take(20).collect();
    t.check("and an armature for the figure, in one new collection, as its result says (rule B13)", ok,
        json!({"collections": collections, "armatures": armatures.iter().map(|a| at(a, "name")).collect::<Vec<_>>(),
               "new": new20}));
    // where STATE has them; the world and exposure: set_world (DazBlenderBridge 0.4.0, a package with Iray's
    // environment and tone mapper)
    let place = |k: &str| match k {
        "cycles_transparent_max_bounces" => Some(("settings", 0)),
        "eevee_use_raytracing" => Some(("settings", 1)),
        "world" => Some(("world", 0)),
        "exposure" => Some(("world", 1)),
        _ => None,
    };
    let changes = at(&d, "scene_changes").as_object().cloned().unwrap_or_default();
    let settings_ok = changes.iter().all(|(k, v)| {
        place(k).is_some_and(|(part, i)| {
            py_eq(&json!([nth(at(&s0, part), i), nth(at(&after, part), i)]), &rounded(v))
        })
    });
    let detail: Map<String, Value> = ["format_version", "size_mb", "undo", "scene_changes", "warnings_total"]
        .iter().map(|k| (k.to_string(), at(&d, k).clone())).collect();
    let folder = path_text(&t.package);
    t.check("the result gives the package's format version, its size, the scene settings changed as they were before \
             and after, and the undo step's name (rule B13)",
        py_eq(at(&d, "format_version"), at(&manifest, "format_version"))
            && at(&d, "size_mb").as_f64().unwrap_or(0.0) > 0.0
            && settings_ok
            && at(&d, "undo") == UNDO_NAME
            && at(&d, "folder").as_str() == Some(folder.as_str()),
        Value::Object(detail));
    t.check("one undo takes the whole import back, scene settings included (rule B13)", py_eq(&back, &s0),
        first(diff(&s0, &back, ""), 10));
    let busy = busy_seen(&seen);
    t.check("an import that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; not due \
             for a shorter one)", busy || seconds < 5.5,
        json!({"seconds": seconds, "updates": seen.len(), "busy_seen": busy}));

    // DazBlenderBridge's importer called as its File > Import > Daz Exchange Package calls it (its defaults) makes the
    // same objects. Not through that operator: run from a timer it crashed Blender 5.3 in some sessions (measured
    // 2026-12-06, bridge.py's docstring)
    let op = t.py(&format!(
        "{STATE}\nimport sys\n_b = _state()\nsys.modules['{BRIDGE}.importer'].import_package({}, C)\n_a = _state()\n\
         bpy.ops.ed.undo_push(message='direct')\nbpy.ops.ed.undo()\n\
         {{k: v for k, v in _a['objects'].items() if k not in _b['objects']}}",
        literal(&t.package)
    ));
    let before_objects = at(&s0, "objects").as_object().cloned().unwrap_or_default();
    let ours: Map<String, Value> = at(&after, "objects").as_object().cloned().unwrap_or_default().into_iter()
        .filter(|(k, _)| !before_objects.contains_key(k)).collect();
    let ours = Value::Object(ours);
    t.check("the objects are those DazBlenderBridge's importer makes with its own defaults: names, types, parents, \
             vertices, shape keys and modifiers (rule B13)", py_eq(&op, &ours), first(diff(&ours, &op, ""), 10));
}

// ---------------------------------------------------------------- cameras (DazBlenderBridge 0.4.0)

/// Two cameras, the second active, written with --bridge's dbb_format; false when it predates cameras.
fn camera_package(t: &T5, folder: &Path) -> bool {
    let code = "from dbb_format import package, synth\n\
                if not hasattr(synth, 'camera'):\n    print('none')\n    sys.exit(0)\n\
                manifest, _ = synth.cube_figure_package()\nmanifest['objects'] = []\n\
                manifest['cameras'] = [\n\
                    synth.camera('Cam_A', synth.look_at([0.0, 160.0, 400.0], [0.0, 100.0, 0.0]), size=(640, 360)),\n\
                    synth.camera('Cam_B', synth.look_at([300.0, 150.0, 300.0], [0.0, 100.0, 0.0]), size=(500, 500),\n\
                                 active=True)]\n\
                package.write_package(sys.argv[2], manifest, {})\nprint('written')";
    super::blender5::bridge_python(&t.bridge, code, &[folder]) == "written"
}

/// (result, [state, camera] after the import, the same after one undo), read in one call.
fn camera_import(t: &T5, arguments: Value) -> (Value, Value, Value) {
    let d = import(t, arguments);
    let v = t.py(&format!("{STATE}\n_a = [_state(), {CAMERA}]\nbpy.ops.ed.undo()\n[_a, [_state(), {CAMERA}]]"));
    (d, nth(&v, 0).clone(), nth(&v, 1).clone())
}

fn has_any(changes: &Value, keys: &[&str]) -> bool {
    keys.iter().any(|k| changes.get(*k).is_some())
}

fn cameras(t: &mut T5) {
    let folder = t.t.inst.folder.join("cameras");
    if !camera_package(t, &folder) {
        let bridge = path_text(&t.bridge);
        t.keep(" cameras", json!(format!("skipped: {bridge} predates cameras (its plan item 19.1)")));
        println!("{}: cameras skipped, DazBlenderBridge at {bridge} has none", t.t.label);
        return;
    }
    let cam0 = t.py(&format!("C.scene.render.pixel_aspect_x = 2.0\n{CAMERA}")); // so that the importer's 1.0 is a change
    let s0 = t.state(0, false);
    let at_folder = json!({"manifest": path_text(&folder)});
    let (d, after, undone) = camera_import(t, at_folder.clone());
    let (cam1, back, cam_back) = (nth(&after, 1).clone(), nth(&undone, 0).clone(), nth(&undone, 1).clone());
    t.keep(" cameras", json!({"result": d, "before": cam0, "after": cam1}));
    let cams: Map<String, Value> = rows(&d).iter().filter(|r| at(r, "type") == "CAMERA")
        .map(|r| (py_str(at(r, "package_id")), at(r, "name").clone())).collect();
    t.check("a package of cameras alone makes a camera per record, each row with its package id (rule B13)",
        py_eq(&Value::Object(cams), &json!({"Cam_A": "Cam A", "Cam_B": "Cam B"})) && py_eq(at(&d, "objects_total"), &json!(2)),
        at(&d, "objects").clone());
    let changes = at(&d, "scene_changes").clone();
    t.check("set_camera (default true) makes the active camera the scene camera at its render size, and the result \
             gives those scene settings before and after (rule B13)",
        py_eq(&cam1, &json!(["Cam B", 500, 500, 1.0, 1.0]))
            && py_eq(&get(&changes, "camera"), &json!([nth(&cam0, 0), "Cam B"]))
            && py_eq(&get(&changes, "resolution_x"), &json!([nth(&cam0, 1), 500]))
            && py_eq(&get(&changes, "resolution_y"), &json!([nth(&cam0, 2), 500]))
            && py_eq(&get(&changes, "pixel_aspect_x"), &json!([2.0, 1.0])),
        json!({"camera": cam1, "scene_changes": changes}));
    t.check("one undo takes the cameras and the scene camera and render size back (rule B13)",
        py_eq(&back, &s0) && py_eq(&cam_back, &cam0), json!([cam_back, first(diff(&s0, &back, ""), 6)]));
    let (d, after, undone) = camera_import(t, json!({"manifest": path_text(&folder), "set_camera": false}));
    let (cam2, back, cam_back) = (nth(&after, 1).clone(), nth(&undone, 0).clone(), nth(&undone, 1).clone());
    let changes = at(&d, "scene_changes").clone();
    t.check("set_camera false makes the cameras and leaves the scene camera and render size alone (rule B13)",
        py_eq(&cam2, &cam0)
            && !has_any(&changes, &["camera", "resolution_x", "resolution_y"])
            && py_eq(&py_sorted(rows(&d).iter().map(|r| at(r, "name").clone())), &json!(["Cam A", "Cam B"]))
            && py_eq(&back, &s0)
            && py_eq(&cam_back, &cam0),
        json!({"camera": cam2, "scene_changes": changes}));

    // planted: the importer fails right after it set the scene camera
    t.py(&format!(
        "import sys\n_c = sys.modules['{BRIDGE}.cameras']\n_c._dbmcp_saved = _c.set_scene_camera\n\
         def _boom(*a, **k):\n    m = sys.modules['{BRIDGE}.cameras']\n    m._dbmcp_saved(*a, **k)\n\
         \x20   raise RuntimeError('planted after the scene camera')\n_c.set_scene_camera = _boom\nTrue"
    ));
    let restore = format!(
        "import sys\n_c = sys.modules['{BRIDGE}.cameras']\n_c.set_scene_camera = _c._dbmcp_saved\n\
         del _c._dbmcp_saved\n_r = C.scene.render\nC.scene.camera = D.objects.get({})\n\
         _r.resolution_x, _r.resolution_y = {}, {}\n_r.pixel_aspect_x, _r.pixel_aspect_y = 1.0, 1.0\n{CAMERA}",
        py_literal(nth(&cam0, 0)), nth(&cam0, 1), nth(&cam0, 2)
    );
    finally(t, |t| {
        let s3 = t.state(0, false);
        let failed = refused(t, at_folder.clone(), &["planted after the scene camera", "nothing was changed"], "failed");
        let v = t.py(&format!("{STATE}\n[_state(), {CAMERA}]"));
        let (s4, cam4) = (nth(&v, 0).clone(), nth(&v, 1).clone());
        t.check("an importer that fails after setting the scene camera leaves the scene camera, render size and pixel \
                 aspect as they were, and no camera (rule B13)",
            failed.0 && py_eq(&s4, &s3) && py_eq(&cam4, &cam0), json!([failed.1, cam4, first(diff(&s3, &s4, ""), 6)]));
        // negative control: with bridge.py's scene settings as they were before the cameras, they stay changed
        t.py(&format!("import sys\n_m = {OURS}\n_m._dbmcp_saved = _m.SCENE_SETTINGS\n_m.SCENE_SETTINGS = {OLD_SETTINGS}\nTrue"));
        let mut seen = (false, String::new(), Value::Null);
        finally(t, |t| {
            let failed = refused(t, at_folder.clone(), &["planted after the scene camera"], "failed");
            seen = (failed.0, failed.1, t.py(CAMERA));
        }, |t| {
            t.py(&format!("import sys\n_m = {OURS}\n_m.SCENE_SETTINGS = _m._dbmcp_saved\ndel _m._dbmcp_saved\nTrue"));
        });
        let (ok, text, cam5) = seen;
        t.check("negative control: with the scene settings list as it was before, that failure leaves the render size \
                 changed", ok && !py_eq(&cam5, &cam0), json!([text, cam5]));
    }, |t| {
        t.py(&restore);
    });
}

// ---------------------------------------------------------------- lights and world (DazBlenderBridge 0.4.0)

/// The cube figure with DazBlenderBridge's four test lights, Iray's environment and tone mapper, written with
/// --bridge's dbb_format; false when it predates lights.
fn light_package(t: &T5, folder: &Path) -> bool {
    let code = "from dbb_format import package, synth\n\
                if not hasattr(synth, 'add_cube_lights'):\n    print('none')\n    sys.exit(0)\n\
                manifest, objects = synth.add_cube_lights(*synth.cube_figure_package())\n\
                package.write_package(sys.argv[2], manifest, objects)\nprint('written')";
    super::blender5::bridge_python(&t.bridge, code, &[folder]) == "written"
}

/// (result, [state, world] after the import, the same after one undo), read in one call.
fn light_import(t: &T5, arguments: Value) -> (Value, Value, Value) {
    let d = import(t, arguments);
    let v = t.py(&format!("{STATE}\n_a = [_state(), {WORLD}]\nbpy.ops.ed.undo()\n[_a, [_state(), {WORLD}]]"));
    (d, nth(&v, 0).clone(), nth(&v, 1).clone())
}

/// A value as a Python literal (JSON strings, numbers and lists of them are Python literals too).
fn py_literal(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => crate::live::py_bool(*b).into(),
        other => other.to_string(),
    }
}

fn lights(t: &mut T5) {
    let folder = t.t.inst.folder.join("lights");
    if !light_package(t, &folder) {
        let bridge = path_text(&t.bridge);
        t.keep(" lights", json!(format!("skipped: {bridge} predates lights (its plan item 19.2)")));
        println!("{}: lights skipped, DazBlenderBridge at {bridge} has none", t.t.label);
        return;
    }
    let (w0, s0) = (t.py(WORLD), t.state(0, false));
    let at_folder = json!({"manifest": path_text(&folder)});
    let (d, after, undone) = light_import(t, at_folder.clone());
    let (w1, back, w_back) = (nth(&after, 1).clone(), nth(&undone, 0).clone(), nth(&undone, 1).clone());
    t.keep(" lights", json!({"result": d, "before": w0, "after": w1}));
    let ids: Map<String, Value> = rows(&d).iter().filter(|r| at(r, "type") == "LIGHT")
        .map(|r| (py_str(at(r, "name")), at(r, "package_id").clone())).collect();
    let ids = Value::Object(ids);
    t.check("the package's lights come in, each row with its light record's package id, both lights of a two-sided \
             one (rule B13)",
        py_eq(&ids, &json!({"Key": "Key", "Panel": "Panel", "Panel (back)": "Panel", "Bulb": "Bulb", "Sun": "Sun"})), ids);
    let changes = at(&d, "scene_changes").clone();
    let mut faked: Vec<Value> = nth(&w0, 2).as_array().cloned().unwrap_or_default();
    if !faked.iter().any(|w| py_eq(w, nth(&w0, 0))) {
        faked.push(nth(&w0, 0).clone());
    }
    let exposure = get(&changes, "exposure");
    let exposure_ok = truthy(&exposure)
        && py_eq(&json!(round(nth(&exposure, 1).as_f64().unwrap_or(f64::NAN), 4)), nth(&w1, 1));
    t.check("set_world (default true) makes a new Daz Environment world the scene's and sets the exposure, the result \
             giving both before and after; the world it replaced keeps a fake user (rule B13)",
        nth(&w1, 0) == "Daz Environment"
            && py_eq(&get(&changes, "world"), &json!([nth(&w0, 0), "Daz Environment"]))
            && exposure_ok
            && py_eq(nth(&w1, 2), &py_sorted(faked)),
        json!({"world": w1, "scene_changes": changes}));
    t.check("one undo takes the lights, the world and the exposure back (rule B13)",
        py_eq(&back, &s0) && py_eq(&w_back, &w0), json!([w_back, first(diff(&s0, &back, ""), 6)]));
    let (d, after, undone) = light_import(t, json!({"manifest": path_text(&folder), "set_world": false}));
    let (w2, back, w_back) = (nth(&after, 1).clone(), nth(&undone, 0).clone(), nth(&undone, 1).clone());
    let changes = at(&d, "scene_changes").clone();
    let light_rows = rows(&d).iter().filter(|r| at(r, "type") == "LIGHT").count();
    t.check("set_world false brings the lights and leaves the world and exposure alone (rule B13)",
        py_eq(&w2, &w0) && !has_any(&changes, &["world", "exposure"]) && light_rows == 5 && py_eq(&back, &s0)
            && py_eq(&w_back, &w0),
        json!({"world": w2, "scene_changes": changes}));

    // planted: the importer fails right after it set the world
    t.py(&format!(
        "import sys\n_l = sys.modules['{BRIDGE}.lighting']\n_l._dbmcp_saved = _l.set_world\n\
         def _boom(*a, **k):\n    m = sys.modules['{BRIDGE}.lighting']\n    m._dbmcp_saved(*a, **k)\n\
         \x20   raise RuntimeError('planted after the world')\n_l.set_world = _boom\nTrue"
    ));
    let restore = format!(
        "import sys\n_l = sys.modules['{BRIDGE}.lighting']\n_l.set_world = _l._dbmcp_saved\n\
         del _l._dbmcp_saved\nC.scene.world = D.worlds.get({})\nC.scene.view_settings.exposure = {}\n\
         for _w in D.worlds:\n    _w.use_fake_user = _w.name in {}\n{WORLD}",
        py_literal(nth(&w0, 0)), py_literal(nth(&w0, 1)), py_literal(nth(&w0, 2))
    );
    finally(t, |t| {
        let s3 = t.state(0, false);
        let failed = refused(t, at_folder.clone(), &["planted after the world", "nothing was changed"], "failed");
        let v = t.py(&format!("{STATE}\n[_state(), {WORLD}]"));
        let (s4, w4) = (nth(&v, 0).clone(), nth(&v, 1).clone());
        t.check("an importer that fails after setting the world leaves the world, its fake user and the exposure as \
                 they were, and no light (rule B13)",
            failed.0 && py_eq(&s4, &s3) && py_eq(&w4, &w0), json!([failed.1, w4, first(diff(&s3, &s4, ""), 6)]));
        // negative control: with bridge.py's scene settings as they were before the lights, the world is lost
        t.py(&format!("import sys\n_m = {OURS}\n_m._dbmcp_saved = _m.SCENE_SETTINGS\n_m.SCENE_SETTINGS = {CAMERA_SETTINGS}\nTrue"));
        let mut seen = (false, String::new(), Value::Null);
        finally(t, |t| {
            let failed = refused(t, at_folder.clone(), &["planted after the world"], "failed");
            seen = (failed.0, failed.1, t.py(WORLD));
        }, |t| {
            t.py(&format!("import sys\n_m = {OURS}\n_m.SCENE_SETTINGS = _m._dbmcp_saved\ndel _m._dbmcp_saved\nTrue"));
        });
        let (ok, text, w5) = seen;
        t.check("negative control: with the scene settings list as it was before, that failure leaves the scene without \
                 its world", ok && !py_eq(nth(&w5, 0), nth(&w0, 0)), json!([text, w5]));
    }, |t| {
        t.py(&restore);
    });
}

// ---------------------------------------------------------------- the run

fn version(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, v: &str) {
    window_run(run, opts, record, v, "accept_item5a", |run, client, inst, label, record| {
        let tools = listed(client);
        let names: Vec<&str> = tools.iter().map(|(n, _)| n.as_str()).collect();
        run.check(&format!("{label}: tools/list gives the catalog's Blender tools, import_daz_package among them (rule S9)"),
            catalog_order(&tools) && names.contains(&"import_daz_package"), json!(names));
        if !allow_python(run, inst, label) {
            return false;
        }
        let mut t = T5::new(Tester::new(run, client, inst, label), opts, record);
        let steps: [(&str, super::blender5::Step); 5] = [("refusals and failures", refusal_checks), ("import", imports),
            ("cameras", cameras), ("lights", lights), ("DazBlenderBridge disabled", bridge_off)];
        for (name, f) in steps {
            t.group(name, f);
        }
        true
    });
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no package: run tests/daz/accept_item5a.py first, or give --package <folder>";
    let opts = match options(args, newest("Item5a", "pkg-mcp"), no_package, "tools/build_blender_ext.py") {
        Ok(o) => o,
        Err(code) => return code,
    };
    let mut run = Run::new("item5a", &scene());
    let mut record = Map::new();
    record.insert("package".into(), json!(path_text(&opts.package)));
    println!("package: {}", opts.package.display());
    let code = run.guarded(true, |run| {
        for v in &opts.versions {
            version(run, &opts, &mut record, v); // one at a time
        }
    });
    write_record(&run, record);
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scene_changes_are_rounded_as_python_rounds_them() {
        assert_eq!(rounded(&json!([0.123456, 2, "World", 1.0])), json!([0.1235, 2, "World", 1.0]));
    }

    #[test]
    fn the_settings_lists_are_the_python_drivers() {
        assert!(CAMERA_SETTINGS.starts_with(&OLD_SETTINGS[..OLD_SETTINGS.len() - 1]));
        assert!(CAMERA_SETTINGS.ends_with(r#"("render", "pixel_aspect_y"))"#));
    }
}
