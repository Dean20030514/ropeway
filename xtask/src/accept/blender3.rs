// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 3 acceptance (protocol/SPEC.md rules B1 to B5, with M13, S9 and S11), ported from
//! tests/blender/accept_item3.py (plan item 37).
//!
//! `cargo xtask accept blender 3 [--only window,background] [--versions 5.2,5.3]`
//!
//! window:     Blender 5.2 and 5.3 at the same time, each with a window (opened behind other windows, without
//!             focus), each running tests/blender/item3_scene.py: the server picks each one with use_instance and
//!             every tool's result is compared with what that Blender read itself (truth.json). Then both quit.
//! background: each version in background mode (5.2 draws with OpenGL, 5.3 with Vulkan), listening through
//!             `--command ropeway`.
//! Isolation as in crate::live::blender; the user's Blender profile folder is compared before and after. Writes
//! work/blender-runs/item3-<time>/check.json.

use super::blender_options;
use super::scene::{Session, background_session, listed_names};
use crate::catalog;
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::{
    at, b64decode, clip, data_of, images, is_error, jpeg_size, lean, normcase, png_pixels, png_size, py_bool, py_eq,
    text_of, truthy, wait_until,
};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};

const RENDER: &str = "s = C.scene\ns.render.engine = 'CYCLES'\ns.cycles.device = 'CPU'\ns.cycles.samples = 4096\n\
    s.cycles.time_limit = 3.0\ns.render.resolution_percentage = 50\nbpy.ops.render.render('INVOKE_DEFAULT')\n'started'";

pub fn scene() -> PathBuf {
    util::mcp().join("tests").join("blender").join("item3_scene.py")
}

/// The Blender tools in the catalog's order (item 4b added tools: its acceptance checks them).
pub fn tool_names() -> Vec<Value> {
    catalog::tools("blender").iter().map(|t| t["name"].clone()).collect()
}

/// get_scene_summary's objects as the scene script read them: rule S20 gives the data's name only when it is not
/// the object's, and leaves out what lean() leaves out.
pub fn summary_rows(truth: &Value) -> Value {
    let rows = at(truth, "objects").as_array().cloned().unwrap_or_default();
    Value::Array(
        rows.into_iter()
            .map(|mut o| {
                let data = if at(&o, "data") == at(&o, "name") { Value::Null } else { o["data"].clone() };
                o["data"] = data;
                lean(&o)
            })
            .collect(),
    )
}

/// Share of the PNG's pixels that are near magenta (the scene script's viewport background), 0.0 if unreadable.
pub fn magenta_share(png: &[u8]) -> f64 {
    let Some((width, height, rows)) = png_pixels(png) else { return 0.0 };
    let near = rows.iter().flatten().filter(|[r, g, b]| *r > 200 && *b > 200 && *g < 60).count();
    near as f64 / (width * height) as f64
}

/// Python's sorted() of a list of strings.
pub fn sorted(v: &Value) -> Value {
    let mut items = v.as_array().cloned().unwrap_or_default();
    items.sort_by_key(|x| x.as_str().map_or_else(|| x.to_string(), str::to_string));
    Value::Array(items)
}

/// "exit 0", "exit None": a wait's exit code as the Python driver wrote it.
pub fn exit(code: Option<i32>) -> String {
    format!("exit {}", code.map_or("None".to_string(), |c| c.to_string()))
}

pub fn main(args: Vec<String>) -> u8 {
    let (only, versions) = match blender_options(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut run = Run::new("item3", &scene());
    run.guarded(false, |run| {
        if only.iter().any(|o| o == "window") {
            window_phase(run, &versions);
        }
        if only.iter().any(|o| o == "background") {
            for version in &versions {
                background_session(run, version, "accept_item3", 45, background);
            }
        }
    })
}

// ---------------------------------------------------------------- one Blender with a window

fn details_problems(client: &Client, truth: &Value) -> Vec<String> {
    let mut problems = Vec::new();
    let details = at(truth, "details").as_object().cloned().unwrap_or_default();
    for (name, t) in &details {
        let (r, _) = client.tool("get_object_details", json!({"object": name}));
        if is_error(&r) {
            problems.push(format!("{name}: {}", clip(&text_of(&r), 300)));
            continue;
        }
        let d = data_of(&r);
        let tr = at(&d, "transform");
        let rotation = if at(t, "rotation_mode") == "QUATERNION" {
            tr["rotation_quaternion"].clone()
        } else {
            tr["rotation_euler"].clone()
        };
        let modifiers: Vec<Value> = d["modifiers"]
            .as_array()
            .map(Vec::as_slice)
            .unwrap_or_default()
            .iter()
            .map(|m| json!([at(m, "name"), at(m, "type")]))
            .collect();
        // rule S20: what is null, empty or a flag at its usual value is left out; compared as it leaves them
        let mut got = Map::new();
        for (key, value) in [("type", at(&d, "type").clone()), ("data", d["data"].clone()),
            ("parent", d["parent"].clone()), ("children", sorted(&d["children"])), ("collections", d["collections"].clone()),
            ("visible", d["visible"].clone()), ("hide", d["hide"].clone()), ("hide_render", d["hide_render"].clone()),
            ("selected", d["selected"].clone()), ("active", d["active"].clone()), ("location", at(tr, "location").clone()),
            ("rotation_mode", at(tr, "rotation_mode").clone()), ("rotation", rotation), ("scale", at(tr, "scale").clone()),
            ("dimensions", at(tr, "dimensions").clone()), ("world_location", at(at(&d, "world"), "location").clone()),
            ("modifiers", Value::Array(modifiers)), ("materials", d["materials"].clone())] {
            got.insert(key.into(), value);
        }
        let mut want: Map<String, Value> = got.keys().map(|k| (k.clone(), at(t, k).clone())).collect();
        want["children"] = sorted(&want["children"]);
        let pick = |from: &Value, keys: &[&str]| -> Value {
            Value::Object(keys.iter().map(|k| (k.to_string(), from[*k].clone())).collect())
        };
        if t.get("mesh").is_some() {
            got.insert("mesh".into(), pick(&d["mesh"], &["vertices", "edges", "faces", "shape_keys", "vertex_groups"]));
            want.insert("mesh".into(), t["mesh"].clone());
        }
        if t.get("camera").is_some() {
            got.insert("camera".into(), pick(&d["camera"], &["lens", "use_dof", "focus_object"]));
            want.insert("camera".into(), t["camera"].clone());
        }
        if t.get("light").is_some() {
            got.insert("light".into(), pick(&d["light"], &["type", "energy", "color"]));
            want.insert("light".into(), t["light"].clone());
        }
        if t.get("text").is_some() {
            got.insert("text".into(), d["text"]["body"].clone());
            want.insert("text".into(), t["text"].clone());
        }
        for (key, value) in &got {
            if !py_eq(&lean(&json!({key: value})), &lean(&json!({key: want[key]}))) {
                problems.push(format!("{name}.{key}: tool {value} vs Blender {}", want[key]));
            }
        }
        if name == "Cube" {
            let custom = at(&d, "custom_properties");
            let long_note = clip(at(truth, "long_note").as_str().unwrap_or_default(), 200) + "...[cut]";
            let expect = json!({"note": at(truth, "injection"), "count": 7, "long_note": long_note});
            if !py_eq(custom, &expect) {
                problems.push(format!("Cube.custom_properties: {custom}"));
            }
        }
    }
    problems
}

fn capture_checks(run: &mut Run, client: &Client, inst: &Instance) {
    let v = &inst.version;
    let (r, s) = client.tool("capture_viewport", json!({}));
    let found = images(&r);
    let mut ok = !is_error(&r) && found.len() == 1 && found[0]["mimeType"] == "image/jpeg";
    let mut detail = clip(&text_of(&r), 500);
    if ok {
        let data = b64decode(at(found[0], "data").as_str().unwrap_or_default());
        fs::write(inst.file("viewport.jpg"), &data).unwrap();
        let info = data_of(&r);
        let size = jpeg_size(&data);
        ok = size.is_some_and(|(w, h)| {
            at(&info, "width").as_u64() == Some(u64::from(w))
                && at(&info, "height").as_u64() == Some(u64::from(h))
                && w.max(h) <= 1024
                && ["PERSP", "ORTHO", "CAMERA"].iter().any(|view| at(&info, "view") == *view)
                && at(&info, "captured")[0].as_f64().is_some_and(|c| c >= f64::from(w))
        });
        detail = format!("{info}, {s} s");
    }
    run.check(&format!("Blender {v}: capture_viewport returns a JPEG of the 3D viewport (rule B4)"), ok, json!(detail));
    let (r, _) = client.tool("capture_viewport", json!({"format": "png", "max_size": 256}));
    let found = images(&r);
    let data = found.first().map(|b| b64decode(at(b, "data").as_str().unwrap_or_default())).unwrap_or_default();
    fs::write(inst.file("viewport.png"), &data).unwrap();
    let (size, share) = (png_size(&data), magenta_share(&data));
    // the scene script paints every viewport's background flat magenta: a capture of something else
    // (a splash or a window over the viewport, a black frame) has little or none of it
    let detail = match size {
        Some((w, h)) => format!("({w}, {h}), magenta {share:.2}"),
        None => clip(&text_of(&r), 300),
    };
    run.check(&format!("Blender {v}: capture_viewport as PNG, scaled to max_size, shows the viewport (rule B4)"),
        size.is_some_and(|(w, h)| w.max(h) <= 256) && share >= 0.3, json!(detail));
}

/// What makes Blender busy, read by the scene script's test timer (for a failed check's detail).
fn status(inst: &Instance) -> String {
    inst.trigger("status");
    if wait_until(|| inst.file("status.json").exists().then_some(()), 5.0, 0.1).is_some() {
        return fs::read_to_string(inst.file("status.json")).unwrap_or_default();
    }
    "(no status)".into()
}

fn python_checks(run: &mut Run, client: &Client, inst: &Instance, truth: &Value) {
    let v = &inst.version;
    let (r, _) = client.tool("run_blender_python", json!({"code": "1"}));
    run.check(&format!("Blender {v}: run_blender_python is refused while off (rule B5)"),
        is_error(&r) && text_of(&r).contains("没有开启"), json!(clip(&text_of(&r), 300)));
    inst.trigger("allow-python");
    let clicked = wait_until(|| inst.file("allow-python.done").exists().then_some(()), 10.0, 0.1).is_some();
    let (r, _) = client.tool("get_app_info", json!({}));
    run.check(&format!("Blender {v}: the sidebar switch turns it on (rule B5)"),
        clicked && at(&data_of(&r), "raw_script") == true, json!(clip(&text_of(&r), 300)));

    let (r, _) = client.tool("run_blender_python",
        json!({"code": "print('hi', C.active_object.name)\n[o.name for o in C.scene.objects]"}));
    let out = if is_error(&r) { json!({}) } else { data_of(&r) };
    run.check(&format!("Blender {v}: Python runs in the 3D viewport's context; value and print come back (rules B2 \
        and B5)"), py_eq(&out["value"], at(truth, "scene_order")) && out["printed"] == "hi Cube\n",
        json!(clip(&text_of(&r), 500)));
    let (r, _) = client.tool("run_blender_python", json!({"code": "bpy.ops.mesh.primitive_monkey_add()\nC.active_object.name"}));
    let added = !is_error(&r) && at(&data_of(&r), "value") == "Suzanne";
    let (r, _) = client.tool("run_blender_python", json!({"code": "bpy.ops.ed.undo()\n[o.name for o in C.scene.objects]"}));
    let after = if is_error(&r) { json!(clip(&text_of(&r), 300)) } else { data_of(&r)["value"].clone() };
    run.check(&format!("Blender {v}: what a call did is one undo step (rule B5)"),
        added && py_eq(&after, at(truth, "scene_order")), after);
    let (r, _) = client.tool("run_blender_python", json!({"code": "print('before')\nx = 1\nraise RuntimeError('boom')"}));
    let t = text_of(&r);
    run.check(&format!("Blender {v}: a failing call names the error, its line and what it printed (rule B5)"),
        is_error(&r) && t.contains("RuntimeError: boom") && t.contains("(line 3)") && t.contains("before"),
        json!(clip(&t, 400)));
    let (r, _) = client.tool("run_blender_python", json!({"code": "import sys\nsys.exit(0)"}));
    let (r2, _) = client.tool("get_app_info", json!({}));
    run.check(&format!("Blender {v}: sys.exit() in the code does not end Blender (rule B5)"),
        is_error(&r) && text_of(&r).contains("SystemExit") && !is_error(&r2), json!(clip(&text_of(&r), 300)));

    let (r, _) = client.tool("run_blender_python", json!({"code": RENDER}));
    let (r2, _) = client.tool("get_app_info", json!({}));
    let busy_now = is_error(&r2) && text_of(&r2).contains("正忙");
    let idle = wait_until(|| inst.busy_is(false).then_some(()), 60.0, 0.25).is_some();
    let (r3, _) = client.tool("get_app_info", json!({}));
    let state = if idle { String::new() } else { status(inst) };
    let detail = format!("{} / {} / idle {} {state}", clip(&text_of(&r), 100), clip(&text_of(&r2), 200), py_bool(idle));
    run.check(&format!("Blender {v}: a render a tool started shows as busy at once, then Blender answers again \
        (rules B2 and M13)"), !is_error(&r) && busy_now && idle && !is_error(&r3), json!(detail));
}

fn instance_checks(run: &mut Run, client: &Client, inst: &Instance) {
    let v = &inst.version;
    let truth = inst.truth();
    client.tool("use_instance", json!({"pid": inst.pid()}));
    let (r, _) = client.tool("get_app_info", json!({}));
    let info = if is_error(&r) { json!({}) } else { data_of(&r) };
    run.check(&format!("Blender {v}: get_app_info through use_instance (rules S11 and B1)"),
        py_eq(&info["pid"], &json!(inst.pid()))
            && py_eq(&info["app_version"], at(&truth, "version"))
            && py_eq(&info["file"], at(&truth, "file"))
            && info["raw_script"] == false
            && info["background"] == false
            && normcase(info["mailbox"].as_str().unwrap_or_default()) == normcase(&inst.root.display().to_string()),
        info.clone());

    let (r, _) = client.tool("get_scene_summary", json!({}));
    let s = if is_error(&r) { json!({}) } else { data_of(&r) };
    let rows = summary_rows(&truth);
    let same = py_eq(&s["objects"], &rows);
    let objects = at(&truth, "objects").as_array().map_or(0, Vec::len);
    let detail = if same { format!("{objects} objects") } else { clip(&text_of(&r), 600) };
    run.check(&format!("Blender {v}: scene summary lists the objects in tree order as Blender reads them (rules B3 \
        and S20)"), same, json!(detail));
    let (sc, ts) = (&s["scene"], at(&truth, "scene"));
    let got = json!([s["file"], sc["name"], sc["frame"], sc["render_engine"], sc["resolution"], sc["camera"],
        s["active_object"], sorted(&s["selected"]), s["counts"]["objects"]]);
    let want = json!([at(&truth, "file"), at(ts, "name"), at(ts, "frame"), at(ts, "render_engine"),
        at(ts, "resolution"), at(ts, "camera"), at(&truth, "active"), at(&truth, "selected"), objects]);
    run.check(&format!("Blender {v}: scene summary's file, scene, active object and selection (rule B3)"),
        py_eq(&got, &want), json!(format!("{got} vs {want}")));
    let (r, _) = client.tool("get_scene_summary", json!({"max_objects": 2}));
    let s = data_of(&r);
    run.check(&format!("Blender {v}: max_objects cuts the list and says so (rule B3)"),
        at(&s, "objects").as_array().map(Vec::len) == Some(2) && s.get("shown").is_none() && at(&s, "truncated") == true,
        json!(""));

    let problems = details_problems(client, &truth);
    let details = at(&truth, "details").as_object().map_or(0, Map::len);
    let detail = if problems.is_empty() { json!(format!("{details} objects")) } else { json!(problems[..problems.len().min(10)]) };
    run.check(&format!("Blender {v}: object details match Blender's own reading (rule B3)"), problems.is_empty(), detail);
    let (r, _) = client.tool("get_object_details", json!({"object": "rig root"}));
    run.check(&format!("Blender {v}: a unique case-insensitive name finds the object (rule B3)"),
        !is_error(&r) && at(&data_of(&r), "name") == "Rig Root", json!(""));
    let (r, _) = client.tool("get_object_details", json!({"object": "cube"}));
    let t = text_of(&r);
    run.check(&format!("Blender {v}: an ambiguous name lists its candidates (rule B3)"),
        is_error(&r) && t.contains("invalid_arguments") && t.contains("Cube") && t.contains("CUBE"), json!(clip(&t, 300)));
    let (r, _) = client.tool("get_object_details", json!({"object": "Orphan"}));
    let (r2, _) = client.tool("get_object_details", json!({"object": "No Such Thing"}));
    run.check(&format!("Blender {v}: unknown names and objects outside the scene give clear errors (rule B3)"),
        is_error(&r) && text_of(&r).contains("not in this scene") && is_error(&r2) && text_of(&r2).contains("no object named"),
        json!(format!("{} / {}", clip(&text_of(&r), 200), clip(&text_of(&r2), 200))));

    capture_checks(run, client, inst);

    inst.trigger("modal");
    let started = wait_until(|| inst.file("modal.started").exists().then_some(()), 10.0, 0.1).is_some();
    let busy = wait_until(|| inst.presence().filter(|p| truthy(&p["busy"])), 3.0, 0.05).is_some();
    let reason = inst.presence().map_or(Value::Null, |p| p["busy_reason"].clone());
    let (r, _) = client.tool("get_app_info", json!({}));
    let refused = is_error(&r) && text_of(&r).contains("正忙");
    let idle = wait_until(|| inst.busy_is(false).then_some(()), 10.0, 0.1).is_some();
    let (r2, _) = client.tool("get_app_info", json!({}));
    let detail = format!("started {}, busy {}, refused {}, idle {}", py_bool(started), py_bool(busy), py_bool(refused),
        py_bool(idle));
    run.check(&format!("Blender {v}: a modal operator makes Blender busy, and it answers again afterwards (rules B2 \
        and M13)"), started && busy && refused && idle && !is_error(&r2), json!(detail));
    // plan item 21: the presence and the refusal name the operator (item3_scene.py's dbmcp_test.hold; Blender
    // gives a running operator's bl_idname in its C form)
    let operator = &reason["operator"];
    let named = reason.is_object()
        && reason["kind"] == "modal_operator"
        && ["DBMCP_TEST_OT_hold", "dbmcp_test.hold"].iter().any(|n| operator == *n)
        && text_of(&r).contains(&format!("\"{}\"", operator.as_str().unwrap_or_default()));
    run.check(&format!("Blender {v}: the presence and the refusal name the modal operator (rules B2 and M13)"), named,
        json!(format!("{reason}; {}", clip(&text_of(&r), 300))));

    python_checks(run, client, inst, &truth);
}

/// Every file left under the mailbox's inbox, replies and results.
fn left_in(root: &Path) -> Vec<String> {
    fn walk(dir: &Path, out: &mut Vec<String>) {
        let Ok(entries) = fs::read_dir(dir) else { return };
        for e in entries.flatten() {
            if e.path().is_dir() {
                walk(&e.path(), out);
            } else {
                out.push(e.path().display().to_string());
            }
        }
    }
    let mut out = Vec::new();
    for sub in ["inbox", "replies", "results"] {
        walk(&root.join(sub), &mut out);
    }
    out
}

fn window_phase(run: &mut Run, versions: &[String]) {
    let root = run.dir.join("mailbox");
    let insts: Vec<Instance> = versions
        .iter()
        .enumerate()
        .map(|(i, v)| run.launch(v, &format!("window-{v}"), &root, false, &[], i as u32))
        .collect();
    let ready: Vec<bool> = insts.iter().map(|i| run.ready(i, 120.0)).collect();
    if !ready.iter().all(|r| *r) {
        return;
    }
    let log = run.dir.join("server-window.txt");
    let client = Client::new(&root, &log, "blender", "accept_item3");
    let names = listed_names(&client);
    run.check("tools/list gives the Blender tools in the catalog's order (rule S9)", names == tool_names(), json!(names));
    let (r, _) = client.tool("list_instances", json!({}));
    let rows = data_of(&r);
    let key = |pid: &Value, version: &Value| format!("{pid} {version}");
    let mut got: Vec<String> = rows.as_array().map(Vec::as_slice).unwrap_or_default().iter()
        .map(|x| key(at(x, "pid"), at(x, "app_version"))).collect();
    let mut want: Vec<String> = insts.iter().map(|i| key(&json!(i.pid()), at(&i.truth(), "version"))).collect();
    got.sort();
    want.sort();
    run.check("list_instances lists every Blender with its version (rule S11)", got == want, rows.clone());
    if insts.len() > 1 {
        let (r, _) = client.tool("get_app_info", json!({}));
        run.check("with two Blenders and no choice the call asks for use_instance (rule S11)",
            is_error(&r) && text_of(&r).contains("use_instance"), json!(clip(&text_of(&r), 300)));
    }
    for inst in &insts {
        instance_checks(run, &client, inst);
    }
    for inst in &insts {
        inst.trigger("stop");
    }
    for inst in &insts {
        let code = inst.proc.wait(60.0);
        let inbox = root.join("inbox").join(format!("blender-{}", inst.pid()));
        run.check(&format!("Blender {} quits and removes its presence and inbox (rule B1)", inst.version),
            code.is_some() && inst.presence().is_none() && !inbox.exists(), json!(exit(code)));
    }
    let (r, s) = client.tool("get_app_info", json!({}));
    let fresh = Client::new(&root, &log, "blender", "live-check");
    let (r2, s2) = fresh.tool("get_app_info", json!({}));
    fresh.close();
    run.check("with no Blender open a call fails clearly within seconds, for a client that chose one and for a new \
        one (rule S11)", is_error(&r) && text_of(&r).contains("已不在监听") && s < 5.0 && is_error(&r2)
        && text_of(&r2).contains("没有找到正在监听") && s2 < 5.0,
        json!(format!("{s} s: {} / {s2} s: {}", clip(&text_of(&r), 150), clip(&text_of(&r2), 150))));
    let left = left_in(&root);
    run.check("nothing is left in the mailbox (rules M7 and M12)", left.is_empty(), json!(left[..left.len().min(10)]));
    client.close();
}

fn background(run: &mut Run, s: &Session) {
    let (client, truth, version) = (s.client, s.truth, &s.inst.version);
    let (r, _) = client.tool("get_app_info", json!({}));
    let info = if is_error(&r) { json!({}) } else { data_of(&r) };
    run.check(&format!("background Blender {version} listens through --command ropeway, Python allowed on its command \
        line (rules B1 and B5)"), info["background"] == true && info["raw_script"] == true, info.clone());
    let (r, _) = client.tool("get_scene_summary", json!({}));
    run.check(&format!("background Blender {version}: scene summary as Blender reads it (rules B3 and S20)"),
        !is_error(&r) && py_eq(at(&data_of(&r), "objects"), &summary_rows(truth)), json!(clip(&text_of(&r), 600)));
    let (r, _) = client.tool("run_blender_python",
        json!({"code": "bpy.ops.mesh.primitive_monkey_add()\n[o.name for o in C.scene.objects]"}));
    let ran = !is_error(&r) && {
        let mut want = at(truth, "scene_order").as_array().cloned().unwrap_or_default();
        want.push(json!("Suzanne"));
        py_eq(&sorted(at(&data_of(&r), "value")), &sorted(&Value::Array(want)))
    };
    run.check(&format!("background Blender {version}: Python runs without a window (rule B5)"), ran,
        json!(clip(&text_of(&r), 300)));
    background_viewport(run, client, version);
}

/// Every 3D viewport of the file looks from the front, orthographic, 10 units away with a 50 mm lens, at a magenta cube
/// of 2 units at x 3, z 2 on black: nothing else is drawn.
const MARK: &str = "from mathutils import Quaternion
for o in C.scene.objects: o.hide_set(True)
bpy.ops.mesh.primitive_cube_add(size=2, location=(3, 0, 2))
for a in (a for s in D.screens for a in s.areas if a.type == 'VIEW_3D'):
    v, r = a.spaces.active, a.spaces.active.region_3d
    r.view_perspective, r.view_location, r.view_distance = 'ORTHO', (0, 0, 0), 10
    r.view_rotation, v.lens, v.overlay.show_overlays = Quaternion((1, 0, 0), 1.5707963), 50, False
    s = v.shading
    s.type, s.light, s.color_type, s.single_color = 'SOLID', 'FLAT', 'SINGLE', (1, 0, 1)
    s.background_type, s.background_color, s.show_object_outline = 'VIEWPORT', (0, 0, 0), False
";

/// Where the magenta of a picture is: (left, top, right, bottom), the last two exclusive.
fn magenta_box(png: &[u8]) -> Option<(usize, usize, usize, usize)> {
    let (_, _, rows) = png_pixels(png)?;
    let mut at = rows.iter().enumerate().flat_map(|(y, row)| {
        row.iter().enumerate().filter(|(_, [r, g, b])| *r > 200 && *b > 200 && *g < 60).map(move |(x, _)| (x, y))
    });
    let (x, y) = at.next()?;
    Some(at.fold((x, y, x + 1, y + 1), |b, (x, y)| (b.0.min(x), b.1.min(y), b.2.max(x + 1), b.3.max(y + 1))))
}

fn background_viewport(run: &mut Run, client: &Client, version: &str) {
    let picture = |arguments: Value| {
        let (r, seconds) = client.tool("capture_viewport", arguments);
        let info = if is_error(&r) { json!(clip(&text_of(&r), 300)) } else { data_of(&r) };
        let data = images(&r).first().map(|b| b64decode(at(b, "data").as_str().unwrap_or_default())).unwrap_or_default();
        (data, info, seconds)
    };
    client.tool("run_blender_python", json!({"code": MARK}));
    let (png, info, seconds) = picture(json!({"format": "png", "max_size": 1000}));
    // by hand: half the longer side shows 36 / 50 * 10 = 7.2 units, so 500 px; the cube spans x 2 to 4, z 1 to 3
    let middle = png_size(&png).map_or(0.0, |(_, h)| f64::from(h) / 2.0);
    let unit = 500.0 / 7.2;
    let want = [500.0 + 2.0 * unit, middle - 3.0 * unit, 500.0 + 4.0 * unit, middle - unit];
    let got = magenta_box(&png).map(|b| [b.0 as f64, b.1 as f64, b.2 as f64, b.3 as f64]);
    run.check(&format!("background Blender {version}: capture_viewport draws the viewport's own view, the right way up \
        (rule B4)"), png_size(&png).map(|s| s.0.max(s.1)) == Some(1000) && info["background"] == true
        && info["view"] == "ORTHO" && got.is_some_and(|g| g.iter().zip(want).all(|(a, b)| (a - b).abs() <= 1.5)),
        json!({"magenta": got, "expected": want, "info": info, "seconds": seconds}));
    // Cycles cannot draw without a window: material shading instead, said so, and the user's shading kept
    client.tool("run_blender_python", json!({"code": "C.scene.render.engine = 'CYCLES'
for a in (a for s in D.screens for a in s.areas if a.type == 'VIEW_3D'): a.spaces.active.shading.type = 'RENDERED'"}));
    let (jpeg, info, seconds) = picture(json!({}));
    run.check(&format!("background Blender {version}: Rendered shading with Cycles is drawn as material preview, and \
        says so (rule B4)"), jpeg_size(&jpeg).is_some() && info["shading"] == "RENDERED"
        && info["notes"].to_string().contains("MATERIAL"), json!({"info": info, "seconds": seconds}));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summary_rows_name_the_data_only_when_it_differs() {
        let truth = json!({"objects": [{"name": "Cube", "data": "Cube", "children": [], "visible": true},
            {"name": "Lamp", "data": "Light.001", "selected": false}]});
        assert_eq!(summary_rows(&truth), json!([{"name": "Cube"}, {"name": "Lamp", "data": "Light.001"}]));
        assert_eq!(sorted(&json!(["b", "a", "C"])), json!(["C", "a", "b"]));
        assert_eq!((exit(Some(0)), exit(None)), ("exit 0".to_string(), "exit None".to_string()));
        let names = tool_names();
        assert!(["get_app_info", "run_blender_python", "capture_viewport"].iter().all(|n| names.contains(&json!(n))));
    }
}
