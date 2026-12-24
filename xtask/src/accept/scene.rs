// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What the Blender drivers built on item 4b's scene share (ported from tests/blender/accept_item4b.py, plan item 37):
//! the Tester that calls a tool through the server and reads the scene back through run_blender_python, diff() of
//! two states, the watcher of the presence's heartbeat, and one Blender's session, with a window or in background mode
//! (root plan item 68.1): start, client, quit. Each driver's own checks are free functions taking `t: &mut Tester`.
//!
//! Undo bookkeeping: run_blender_python pushes an undo step of its own after its code, so a read is one step, a tool
//! call one step, and a failed call none. after_undo() reads the state and then undoes inside one call, before its
//! own step.

use super::blender3::exit;
use super::blender_options;
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::{at, clip, data_of, get, is_error, nth, panic_text, py_eq, py_str, text_of, truthy, wait_until};
use crate::util;
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

// The scene as Blender reads it, for comparing before and after (planted orphans left out: whether Blender's undo
// keeps blocks with no users is not what these checks are about).
pub const STATE: &str = r#"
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

pub fn srgb_to_linear(c: f64) -> f64 {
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
pub fn first(lines: Vec<String>, n: usize) -> Value {
    json!(lines.into_iter().take(n).collect::<Vec<_>>())
}

pub fn close(a: &Value, b: &Value, tolerance: f64) -> bool {
    let (x, y) = (a.as_array().cloned().unwrap_or_default(), b.as_array().cloned().unwrap_or_default());
    x.len() == y.len() && x.iter().zip(&y).all(|(p, q)| (num(p) - num(q)).abs() <= tolerance)
}

/// A number the checks go on with; anything else ends the group, as Python's TypeError would.
pub fn num(v: &Value) -> f64 {
    match v {
        Value::Bool(b) => f64::from(u8::from(*b)),
        _ => v.as_f64().unwrap_or_else(|| panic!("not a number: {}", clip(&v.to_string(), 300))),
    }
}

/// `v == "text"`
pub fn is(v: &Value, text: &str) -> bool {
    v.as_str() == Some(text)
}

/// Every refusal held, and the texts of those that did not (the first `n`).
pub fn refusals(results: &[(bool, String)], n: usize) -> (bool, Value) {
    let failed: Vec<&String> = results.iter().filter(|(ok, _)| !ok).map(|(_, t)| t).take(n).collect();
    (results.iter().all(|(ok, _)| *ok), json!(failed))
}

pub fn path_text(p: &Path) -> String {
    p.display().to_string()
}

/// The checks against one Blender, through one client.
pub struct Tester<'a> {
    pub run: &'a mut Run,
    pub client: &'a Client,
    pub inst: &'a Instance,
    pub label: String,
}

impl<'a> Tester<'a> {
    pub fn new(run: &'a mut Run, client: &'a Client, inst: &'a Instance, label: &str) -> Tester<'a> {
        Tester { run, client, inst, label: label.to_string() }
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        let name = format!("{}: {name}", self.label);
        self.run.check(&name, ok, detail)
    }

    /// One group of checks; one that stops part-way is a failed check, and the other groups still run.
    pub fn group(&mut self, name: &str, f: impl FnOnce(&mut Self)) {
        if let Err(payload) = catch_unwind(AssertUnwindSafe(|| f(self))) {
            self.check(&format!("{name} ran to its end"), false, json!(clip(&panic_text(&*payload), 1000)));
        }
    }

    pub fn tool(&self, name: &str, arguments: Value) -> Value {
        self.client.tool_with(name, arguments, 120.0, None).0
    }

    /// A call's data; a failed call ends the group.
    pub fn data(&self, name: &str, arguments: Value) -> Value {
        let r = self.tool(name, arguments.clone());
        if is_error(&r) {
            panic!("Problem: {name} {arguments}: {}", clip(&text_of(&r), 600));
        }
        data_of(&r)
    }

    /// The value of Python run in Blender.
    pub fn py(&self, code: &str) -> Value {
        let r = self.tool("run_blender_python", json!({"code": code}));
        if is_error(&r) {
            panic!("Problem: run_blender_python: {}", clip(&text_of(&r), 800));
        }
        at(&data_of(&r), "value").clone()
    }

    pub fn state(&self) -> Value {
        self.state_after(0)
    }

    /// The state after `undo` undo steps.
    pub fn state_after(&self, undo: usize) -> Value {
        self.py(&format!("{}{STATE}\n_state()", "bpy.ops.ed.undo()\n".repeat(undo)))
    }

    /// (state, value of `expression`, state after `steps` undos), read in one call before its own undo step.
    pub fn after_undo(&self, steps: usize, setup: &str, expression: &str) -> (Value, Value, Value) {
        let undo = "bpy.ops.ed.undo()\n".repeat(steps);
        let v = self.py(&format!("{STATE}{setup}\n_a = _state()\n_x = {expression}\n{undo}[_a, _x, _state()]"));
        (nth(&v, 0).clone(), nth(&v, 1).clone(), nth(&v, 2).clone())
    }

    /// The call fails with `code` and all of `words` in its text; (that, the text's start).
    pub fn refused_with(&self, name: &str, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
        let r = self.tool(name, arguments);
        let t = text_of(&r);
        (is_error(&r) && t.contains(code) && words.iter().all(|w| t.contains(w)), clip(&t, 300))
    }

    pub fn refused(&self, name: &str, arguments: Value, words: &[&str]) -> (bool, String) {
        self.refused_with(name, arguments, words, "invalid_arguments")
    }
}

/// tests/blender/item4b_scene.py, the scene script these drivers start Blender with.
pub fn scene() -> PathBuf {
    util::mcp().join("tests").join("blender").join("item4b_scene.py")
}

/// Turns Python on with the scene script's sidebar switch, as the user would; false, with a failed check, when it
/// does not come on.
pub fn allow_python(run: &mut Run, inst: &Instance, label: &str) -> bool {
    inst.trigger("allow-python");
    let on = wait_until(|| inst.file("allow-python.done").exists().then_some(()), 10.0, 0.1).is_some();
    if !on {
        run.check(&format!("{label}: the sidebar switch turns Python on for the checks"), false, json!(""));
    }
    on
}

/// Asks the scene script to quit Blender; checks it did, writing its quit.blend into the run's temp folder.
pub fn quits(run: &mut Run, inst: &Instance, label: &str) {
    inst.trigger("stop");
    let code = inst.proc.wait(60.0);
    let quit = inst.folder.join("temp").join("quit.blend");
    run.check(&format!("{label} quits; its quit.blend is in the run's temp folder"),
        code.is_some() && quit.is_file() && inst.presence().is_none(), json!(exit(code)));
}

/// The names tools/list gives, in its order.
pub fn listed_names(client: &Client) -> Vec<Value> {
    let listed = client.call("tools/list", json!({}), 90.0);
    at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect()
}

/// One Blender of a driver: the client on its mailbox, what its scene script read (truth.json) and the label its
/// checks start with ("Blender 5.3.1", "background Blender 5.3.1").
pub struct Session<'a> {
    pub client: &'a Client,
    pub inst: &'a Instance,
    pub truth: &'a Value,
    pub label: &'a str,
}

impl<'a> Session<'a> {
    pub fn tester(&self, run: &'a mut Run) -> Tester<'a> {
        Tester::new(run, self.client, self.inst, self.label)
    }
}

/// Blender `version` with a window in <run>/window-<version>/, with a mailbox and a server of its own. Once it
/// listens, `body` runs the driver's checks; when it says they got through (Python came on), the quit is checked.
pub fn window_session(run: &mut Run, version: &str, client_name: &str,
    body: impl FnOnce(&mut Run, &Session) -> bool) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", client_name);
    let session = Session { client: &client, inst: &inst, truth: &truth, label: &label };
    let through = catch_unwind(AssertUnwindSafe(|| body(run, &session)));
    if let Ok(true) = through {
        quits(run, &inst, &label);
    }
    client.close();
    if let Err(payload) = through {
        resume_unwind(payload);
    }
}

/// Blender `version` in background mode in <run>/background-<version>/, listening for `seconds` through
/// `--command ropeway`, Python allowed; after `body`'s checks it must stop on its own (rule B1).
pub fn background_session(run: &mut Run, version: &str, client_name: &str, seconds: u32,
    body: impl FnOnce(&mut Run, &Session)) {
    let root = run.dir.join("mailbox-background");
    let max = seconds.to_string();
    let extra = ["--command", "ropeway", "--max-seconds", max.as_str(), "--allow-python"];
    let inst = run.launch(version, &format!("background-{version}"), &root, true, &extra, 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("background Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join("server-background.txt"), "blender", client_name);
    body(run, &Session { client: &client, inst: &inst, truth: &truth, label: &label });
    client.close();
    let code = inst.proc.wait(f64::from(seconds) + 45.0);
    run.check(&format!("background Blender {version} stops after --max-seconds and removes its presence (rule B1)"),
        code == Some(0) && inst.presence().is_none(), json!(exit(code)));
}

/// `cargo xtask accept blender <item>` of a driver on item 4b's scene with the two phases of --only: `window` for each
/// of --versions, one at a time, then `background` with the last of them.
pub fn two_phases(name: &str, args: Vec<String>, mut window: impl FnMut(&mut Run, &str),
    background: impl FnOnce(&mut Run, &str)) -> u8 {
    let (only, versions) = match blender_options(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    Run::new(name, &scene()).guarded(true, |run| {
        if only.iter().any(|o| o == "window") {
            for v in &versions {
                window(run, v);
            }
        }
        if only.iter().any(|o| o == "background") {
            background(run, versions.last().expect("a version"));
        }
    })
}

/// (when, busy) each time the presence's `updated` changes, until `stop`.
pub fn watch_presence(inst: &Instance, stop: &AtomicBool, seen: &Mutex<Vec<(f64, Value)>>, base: Instant) {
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
    fn lists_are_close_within_the_tolerance() {
        assert!(close(&json!([1.0, 2.0005]), &json!([1, 2]), 1e-3) && !close(&json!([1.0]), &json!([1, 2]), 1e-3));
    }
}
