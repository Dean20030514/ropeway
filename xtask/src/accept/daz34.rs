// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 34 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`: plan item 34's acceptance,
//! Blender's cameras to Daz Studio (heavy: one Daz run with Genesis 9, and Blender 5.3, or 5.2 with --blender 5.2,
//! started from its check). Ported from tests/daz/accept_item34.py and check_item34.py (plan item 37). The driver,
//! install check and isolation are item 12's (instance McItem34); --bridge must hold DazBlenderBridge 0.4.0 or later.
//!
//! The check (rules B14, D12, S18; DazBlenderBridge's plan item 19.3):
//!   Genesis 9 with a shirt goes to Blender (send_to_blender); Blender gets two cameras of its own;
//!   the figure and one camera, the scene camera at a landscape render size, go back in one send_to_daz: the export lists
//!       the camera, Daz Studio loads it with the pose, makes it the viewport's camera and takes its render size, the
//!       result gives the viewport camera and render settings Daz Studio had before (as read in Daz Studio), and the
//!       camera's focal length, frame width and place are the package's within DazBlenderBridge's read-back tolerances;
//!   the other camera alone, at a portrait render size (a package of cameras only, no content directory): the same, and
//!       `before` is what the first send left;
//!   a copy of the first package whose pose cannot find its figure fails after the camera was shown: the call is failed,
//!       the scene is put back, and the viewport camera and every render setting are what they were before it;
//!   one undo in Daz Studio takes back the camera-only load: the camera it made is gone, the render size stays (rule D12:
//!       not in the undo history).
//! Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders).

use super::blender5::copy_tree;
use super::daz::{DazCheck, Step, Stop};
use super::daz12::{FIGURE_NODE, Side, blender_long, daz_long, drive_item, folder, keys, quit_blender, run_check, shown};
use super::daz25::{Fig, lit};
use super::daz5a::{list, load, op};
use super::daz5b::UNDO as DAZ_UNDO;
use super::scene::{diff, first};
use crate::live::{at, clip, get, is_error, py_eq, py_str, read_json, round, truthy};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::Path;

/// DazBlenderBridge's CAMERA_TOLERANCE (dbb_import.js): place in cm, values relative.
const CM: f64 = 0.01;
const VALUE: f64 = 1e-3;

struct Camera {
    name: &'static str,
    lens: f64,
    loc: [f64; 3],
    target: [f64; 3],
    res: [u32; 2],
}

const WIDE: Camera = Camera { name: "MCP Wide", lens: 35.0, loc: [0.6, -3.2, 1.45], target: [0.0, 0.0, 1.1],
    res: [1920, 1080] };
const TALL: Camera = Camera { name: "MCP Tall", lens: 85.0, loc: [-0.4, -4.5, 1.6], target: [0.0, 0.0, 1.4],
    res: [1080, 1920] };

// Blender code: a camera aimed at a point, made the scene camera, and the scene's render size
const CAMERA: &str = r#"
from mathutils import Vector as _V
def _camera(name, lens, loc, target, res):
    S = C.scene
    obj = D.objects.get(name)
    if obj is None:
        data = D.cameras.new(name)
        obj = D.objects.new(name, data)
        S.collection.objects.link(obj)
    obj.data.lens = lens
    obj.location = loc
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = (_V(target) - _V(loc)).to_track_quat("-Z", "Y").to_euler()
    S.camera = obj
    S.render.resolution_x, S.render.resolution_y = res
    S.render.resolution_percentage = 100
    C.view_layer.update()
    return {"name": obj.name, "lens": obj.data.lens, "res": [S.render.resolution_x, S.render.resolution_y]}
"#;

pub fn main(args: Vec<String>) -> u8 {
    drive_item(args, "34")
}

fn records(manifest: &Value) -> Vec<Value> {
    let m = read_json(Path::new(&py_str(manifest))).unwrap_or_else(|| panic!("{}: missing or not JSON", py_str(manifest)));
    list(&get(&m, "cameras"))
}

/// Daz Studio's state (item5a_scene.dsa `cameras`) in the form of load_from_blender's scene.before.
fn before_of(state: &Value) -> Value {
    let view = at(state, "viewport");
    json!({"camera": get(view, "label"), "camera_name": get(view, "name"), "render_size": at(state, "image_size"),
        "aspect": at(state, "aspect"), "aspect_constrained": at(state, "aspect_constrained"),
        "constrain_proportions": at(state, "constrain_proportions"), "render_type": at(state, "render_type"),
        "renderer": at(state, "renderer")})
}

/// Two numbers (or lists of them) equal within 1e-6: Daz Studio's aspect ratio is a double.
fn close(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| close(p, q)),
        (Value::Number(x), Value::Number(y)) => match (x.as_f64(), y.as_f64()) {
            (Some(x), Some(y)) => (x - y).abs() < 1e-6,
            _ => false,
        },
        _ => py_eq(a, b),
    }
}

fn same_state(a: &Value, b: &Value) -> bool {
    let (Some(x), Some(y)) = (a.as_object(), b.as_object()) else { return false };
    keys(a) == keys(b) && x.iter().all(|(k, v)| close(v, &y[k]))
}

/// How far Daz Studio's camera is from the package's record: (cm, focal length, frame width) differences.
fn camera_off(rec: &Value, cam: Option<&Value>) -> Value {
    let Some(cam) = cam else { return Value::Null };
    let pos = list(at(cam, "ws_pos"));
    let matrix = list(at(rec, "world_matrix"));
    let num = |v: &Value| v.as_f64().unwrap_or_else(|| panic!("not a number: {v}"));
    let cm = (0..3).map(|i| (num(&pos[i]) - num(&matrix[i][3])).abs()).fold(0.0, f64::max);
    let rel = |got: Value, want: Value| -> Value {
        match (got.as_f64(), want.as_f64()) {
            (Some(g), Some(w)) => json!((g - w).abs() / f64::max(1.0, w.abs())),
            _ => Value::Null,
        }
    };
    json!({"cm": round(cm, 5), "focal_length": rel(get(cam, "focal_length"), get(rec, "focal_length")),
        "frame_width": rel(get(cam, "frame_width"), get(rec, "frame_width"))})
}

fn names(state: &Value) -> Vec<Value> {
    list(at(state, "cameras")).iter().map(|c| at(c, "name").clone()).collect()
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_check(&args, "34", |c, side| {
        let g9 = load(c)?;
        let fig = whole(c, side, &g9)?;
        let first = with_figure(c, side, &fig)?;
        let second = alone(c, side)?;
        failed(c, &first)?;
        undo(c, &second)?;
        quit_blender(c, side);
        Ok(())
    })
}

fn whole(c: &mut DazCheck, side: &Side, g9: &Value) -> Result<Fig, Stop> {
    c.daz("select", json!({"ids": [g9]}))?;
    let folder = folder(c, "pkg-whole");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder}}));
    let d = call.d();
    c.must("Genesis 9 with its shirt goes to Blender (rule S18)", truthy(&get(&d, "import")), shown(&call, 800))?;
    let mut fig = Fig::default();
    fig.keep(c, side, at(&d, "export").clone(), at(&d, "import"))?;
    Ok(fig)
}

fn camera(c: &mut DazCheck, side: &Side, spec: &Camera) -> Step {
    let made = side.py(&format!("{CAMERA}_camera({}, {:?}, {}, {}, {})", lit(spec.name), spec.lens, json!(spec.loc),
        json!(spec.target), json!(spec.res)));
    c.must(&format!("Blender: camera {} ({} mm) is the scene camera at {} x {}", spec.name, spec.lens, spec.res[0],
        spec.res[1]), truthy(&made) && get(&made, "name") == spec.name && py_eq(&get(&made, "res"), &json!(spec.res)),
        made.clone())
}

/// The checks of one send that went through: the export's and the load's camera rows, scene.before against what Daz
/// Studio had, and the camera, viewport and render size Daz Studio has now.
fn judge(c: &mut DazCheck, n: u32, d: &Value, spec: &Camera, st0: &Value, st1: &Value) -> Step {
    let (e, i) = (at(d, "export"), at(d, "import"));
    let (rows, loaded) = (list(&get(e, "cameras")), list(&get(i, "cameras")));
    c.check(&format!("send {n}: the export lists the camera it sent (rule B14)"),
        rows.len() == 1 && get(&rows[0], "label") == spec.name && py_eq(&get(e, "cameras_total"), &json!(1)),
        json!(rows));
    let row_id = rows.first().map_or(Value::Null, |r| get(r, "id"));
    c.check(&format!("send {n}: Daz Studio loaded it and DazBlenderBridge's read-back found nothing off (rule D12)"),
        loaded.len() == 1 && py_eq(&get(&loaded[0], "id"), &row_id) && !truthy(&get(&loaded[0], "problems"))
            && !truthy(&get(&loaded[0], "local_dimensions")) && !truthy(&get(&loaded[0], "point_at")), json!(loaded));
    let scene = get(i, "scene");
    let scene = if truthy(&scene) { scene } else { json!({}) };
    let name = loaded.first().map_or(Value::Null, |l| get(l, "name"));
    c.check(&format!("send {n}: the result names the camera put into the viewport and the render size set ({} x {}) \
        (rule D12)", spec.res[0], spec.res[1]),
        py_eq(&get(&scene, "camera"), &name) && py_eq(&get(&scene, "render_size"), &json!(spec.res)), scene.clone());
    let before = get(&scene, "before");
    let before = if truthy(&before) { before } else { json!({}) };
    let want = before_of(st0);
    c.check(&format!("send {n}: scene.before is the viewport camera and the render settings Daz Studio had before the \
        call (rule D12)"), same_state(&before, &want), json!({"before": before, "read": want}));
    let view = at(st1, "viewport");
    c.check(&format!("send {n}: Daz Studio's viewport shows the camera and its render size is Blender's (rule D12)"),
        truthy(view) && py_eq(at(view, "name"), &name) && py_eq(at(st1, "image_size"), &json!(spec.res)),
        json!({"viewport": view, "image_size": at(st1, "image_size")}));
    let rec = records(&get(e, "manifest")).into_iter().find(|r| py_eq(&get(r, "id"), &row_id));
    let cams = list(at(st1, "cameras"));
    let cam = cams.iter().find(|x| py_eq(at(x, "name"), &name));
    let off = rec.as_ref().map_or(Value::Null, |r| camera_off(r, cam));
    if let Some(Value::Object(m)) = c.data.get_mut(&format!("send_{n}")) {
        m.insert("camera_off".into(), off.clone());
    }
    let within = |key: &str| get(&off, key).as_f64().is_some_and(|v| v <= VALUE);
    let record = rec.as_ref().map_or(Value::Null, |r| {
        json!({"focal_length": get(r, "focal_length"), "frame_width": get(r, "frame_width"),
            "render_size": get(r, "render_size")})
    });
    c.check(&format!("send {n}: the camera's place, focal length and frame width in Daz Studio are the package's, \
        within {CM} cm and {VALUE} (DazBlenderBridge's read-back tolerances)"),
        truthy(&off) && get(&off, "cm").as_f64().is_some_and(|v| v <= CM) && within("focal_length")
            && within("frame_width"), json!({"off": off, "record": record, "daz": cam}));
    let undo = get(&op(c, "state")?, "undo_caption");
    let shown_undo = get(&op(c, "state")?, "undo_caption");
    c.check(&format!("send {n}: the load is one undo step in Daz Studio (rule D12)"), undo == DAZ_UNDO, shown_undo);
    Ok(())
}

fn with_figure(c: &mut DazCheck, side: &Side, fig: &Fig) -> Result<Value, Stop> {
    camera(c, side, &WIDE)?;
    let content = c.run.join("content-1");
    fs::create_dir_all(&content).expect("the content folder");
    let folder = folder(c, "pkg-figure-camera");
    let st0 = op(c, "cameras")?;
    let call = blender_long(c, side, "send_to_daz", json!({
        "export": {"object": fig.mesh, "pose": true, "cameras": [WIDE.name], "content_dir": util::slashes(&content),
            "folder": folder},
        "import": {"figure": FIGURE_NODE}}));
    let st1 = op(c, "cameras")?;
    c.data.insert("send_1".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 1200),
        "daz_before": st0, "daz_after": st1}));
    let d = call.d();
    c.must("send 1: send_to_daz sends Genesis 9's pose and a camera back in one call, landscape (rules B14, D12, S18)",
        call.ok() && keys(&d) == ["daz_pid", "export", "import"], shown(&call, 1200))?;
    let poses = get(at(&d, "import"), "poses");
    c.check("send 1: the pose went with the camera (rule D12)", list(&poses).len() == 1, poses);
    judge(c, 1, &d, &WIDE, &st0, &st1)?;
    Ok(d)
}

fn alone(c: &mut DazCheck, side: &Side) -> Result<Value, Stop> {
    camera(c, side, &TALL)?;
    let folder = folder(c, "pkg-camera-alone");
    let st0 = op(c, "cameras")?;
    let call = blender_long(c, side, "send_to_daz", json!({"export": {"cameras": [TALL.name], "folder": folder},
        "import": {}}));
    let st1 = op(c, "cameras")?;
    c.data.insert("send_2".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 1200),
        "daz_before": st0, "daz_after": st1}));
    let d = call.d();
    c.must("send 2: send_to_daz sends a camera alone, portrait: a package of cameras only, no content directory \
        (rules B14, D12, S18)", call.ok() && keys(&d) == ["daz_pid", "export", "import"], shown(&call, 1200))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let parts: Map<String, Value> =
        ["kind", "assets", "files_written", "content_dir"].iter().map(|k| (k.to_string(), get(e, k))).collect();
    c.check("send 2: the export is of kind cameras, with no assets and no files in a content directory (rule B14)",
        get(e, "kind") == "cameras" && !truthy(&get(e, "assets")) && !truthy(&get(e, "files_written"))
            && !truthy(&get(e, "content_dir")), Value::Object(parts));
    c.check("send 2: the load has nothing but the camera (rule D12)",
        !["morphs", "poses", "maps", "clothing", "shapes"].iter().any(|k| truthy(&get(i, k))), i.clone());
    judge(c, 2, &d, &TALL, &st0, &st1)?;
    let before = get(&get(i, "scene"), "before");
    c.check("send 2: scene.before is what send 1 left: the first camera at the landscape size (rule D12)",
        py_eq(&get(&before, "render_size"), &json!(WIDE.res)), before);
    Ok(d)
}

/// A copy of send 1's package whose pose finds no figure: DazBlenderBridge's loader still loads and shows the camera,
/// then reports the failure; the call puts everything back.
fn failed(c: &mut DazCheck, first_send: &Value) -> Step {
    let folder = c.run.join("pkg-broken");
    fs::create_dir_all(&folder).expect("pkg-broken");
    let manifest = py_str(at(at(first_send, "export"), "manifest"));
    let mut m = read_json(Path::new(&manifest)).unwrap_or_else(|| panic!("{manifest}: missing or not JSON"));
    if let Some(Value::Array(assets)) = m.get_mut("assets") {
        for a in assets.iter_mut().filter(|a| get(a, "type") == "pose") {
            a["target_geometry_url"] = json!("/data/DazBlenderMCP/none/none.dsf");
            a["target_label"] = json!("No Such Figure");
        }
    }
    crate::live::write_json(&folder.join("manifest.json"), &m);
    for sub in ["objects", "loaders"] {
        // what the package's own files may be (none needed for a pose)
        let src = Path::new(&manifest).parent().expect("the package folder").join(sub);
        if src.is_dir() {
            copy_tree(&src, &folder.join(sub));
        }
    }
    let (st0, s0) = (op(c, "cameras")?, op(c, "state")?);
    let call = daz_long(c, "load_from_blender", json!({"manifest": util::slashes(&folder)}));
    let (st1, s1) = (op(c, "cameras")?, op(c, "state")?);
    c.data.insert("failed".into(), json!({"text": clip(&call.text, 1500), "daz_before": st0, "daz_after": st1}));
    let text = &call.text;
    c.check("a load whose pose finds no figure is failed, the scene put back with the viewport camera and the render \
        settings, nothing left out (rule D12)",
        is_error(&call.r) && text.contains("no figure in the scene matches")
            && text.contains("The scene was put back, with the viewport camera and the render settings")
            && !text.contains(" except "), json!(clip(text, 1200)));
    let (b0, b1) = (before_of(&st0), before_of(&st1));
    c.check("after it the viewport camera and every render setting are what they were (rule D12)", same_state(&b1, &b0),
        json!({"before": b0, "after": b1}));
    let (u0, u1) = (get(&s0, "undo_caption"), get(&s1, "undo_caption"));
    c.check("after it Daz Studio's cameras and undo step are as they were",
        names(&st1) == names(&st0) && py_eq(&u1, &u0),
        json!({"cameras": first(diff(at(&st0, "cameras"), at(&st1, "cameras"), ""), 5), "undo": [u0, u1]}));
    Ok(())
}

fn undo(c: &mut DazCheck, second: &Value) -> Step {
    let st0 = op(c, "cameras")?;
    let undone = op(c, "undo")?;
    let st1 = op(c, "cameras")?;
    let cams = list(&get(at(second, "import"), "cameras"));
    let name = cams.first().map_or(Value::Null, |x| get(x, "name"));
    c.data.insert("undo".into(), json!({"undone": undone, "daz_before": st0, "daz_after": st1}));
    let (n0, n1) = (names(&st0), names(&st1));
    c.check("one undo in Daz Studio takes back the camera-only load: the camera it made is gone (rule D12)",
        get(&undone, "undone") == DAZ_UNDO && n0.contains(&name) && !n1.contains(&name),
        json!({"undone": undone, "before": n0, "after": n1}));
    let (i0, i1) = (at(&st0, "image_size"), at(&st1, "image_size"));
    c.check("the render size stays after the undo: it is not in Daz Studio's undo history (rule D12)",
        py_eq(i1, i0) && py_eq(i0, &json!(TALL.res)),
        json!({"before": i0, "after": i1, "viewport": at(&st1, "viewport")}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn states_are_the_same_within_a_millionth() {
        let a = json!({"render_size": [1920, 1080], "aspect": 1.7777777777, "renderer": "NVIDIA Iray"});
        let b = json!({"aspect": 1.7777778, "render_size": [1920.0, 1080], "renderer": "NVIDIA Iray"});
        assert!(same_state(&a, &b));
        assert!(!same_state(&a, &json!({"aspect": 1.78, "render_size": [1920, 1080], "renderer": "NVIDIA Iray"})));
        assert!(!same_state(&a, &json!({"aspect": 1.7777777777, "render_size": [1920, 1080]})));
    }

    #[test]
    fn a_camera_is_off_by_its_place_in_cm_and_its_values_relatively() {
        let rec = json!({"world_matrix": [[1, 0, 0, 60.0], [0, 1, 0, -320.0], [0, 0, 1, 145.0], [0, 0, 0, 1]],
            "focal_length": 35.0, "frame_width": 36.0});
        let cam = json!({"ws_pos": [60.004, -320.0, 145.0], "focal_length": 35.0175, "frame_width": 36.0});
        let off = camera_off(&rec, Some(&cam));
        assert_eq!(off["cm"], json!(0.004));
        assert!((off["focal_length"].as_f64().unwrap() - 0.0005).abs() < 1e-12, "{off}");
        assert_eq!(camera_off(&rec, None), Value::Null);
    }
}
