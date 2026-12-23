// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 29 acceptance, Blender side: rule B5's notes after code that loads a file (29c) and rule S21's notes on
//! a Blender that restarted or listens anew (29a), ported from tests/blender/accept_item29.py (plan item 37).
//!
//! `cargo xtask accept blender 29 [--versions 5.2,5.3]`
//!
//! Per version, one server and three Blenders with a window, one after the other (opened behind other windows,
//! without focus), each running tests/blender/item29_scene.py: run_blender_python then runs read_homefile (after a
//! change, so unsaved changes are lost), read_factory_settings (which turns the extension off; the scene script
//! enables it again) and open_mainfile. Each next Blender is a new process, so its first call is told the one before
//! stopped listening. Isolation as in crate::live::blender; the user's Blender profile folder is compared before and
//! after. Writes work/blender-runs/item29-<time>/check.json.

use super::blender_versions;
use super::scene::path_text;
use crate::live::blender::{Instance, Run, blender_pids, profile_snapshot};
use crate::live::client::Client;
use crate::live::{clip, data_of, get, is_error, panic_text, py_eq, py_sorted, tail, text_of, wait_until};
use crate::util;
use serde_json::{Value, json};
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::time::Duration;

const GONE: &str = "已不在监听"; // S21: the Blender of the call before stopped listening, another answers
const ANEW: &str = "重新开始了监听"; // S21: the same process listens anew
const NAME: &str = "live-check"; // the client name tests/mcp_client.py gave

fn scene() -> PathBuf {
    util::mcp().join("tests").join("blender").join("item29_scene.py")
}

/// Asks the scene script for `name` and waits for its answer `answer` or `<name>.error`: the answer's JSON (an
/// answer ending in .json), true (any other), {"error": ...}; None when neither came.
fn trigger(inst: &Instance, name: &str, answer: &str, timeout_s: f64) -> Option<Value> {
    inst.trigger(name);
    let error = format!("{name}.error");
    let got = wait_until(|| [answer, error.as_str()].into_iter().find(|x| inst.file(x).exists()), timeout_s, 0.2)?;
    let path = inst.file(got);
    let text = fs::read_to_string(&path).unwrap_or_default();
    let _ = fs::remove_file(&path);
    Some(if got == error {
        json!({"error": tail(&text, 1500)})
    } else if answer.ends_with(".json") {
        serde_json::from_str(&text).unwrap_or(Value::Null)
    } else {
        json!(true)
    })
}

/// Blender `version` in <run>/<version>-<tag>/, checked to start and listen.
fn launch(run: &mut Run, version: &str, tag: &str, root: &Path) -> (Instance, bool) {
    let inst = run.launch(version, &format!("{version}-{tag}"), root, false, &[], 0);
    let ready = |inst: &Instance| inst.file("ready").exists() && inst.presence().is_some();
    let came = wait_until(
        || (inst.proc.poll().is_some() || inst.file("setup.error").exists() || ready(&inst)).then_some(()),
        120.0,
        0.2,
    );
    let ok = came.is_some() && inst.proc.poll().is_none() && inst.file("ready").exists();
    run.check(&format!("Blender {version} ({tag}) starts and listens"), ok, json!(format!("pid {}", inst.pid())));
    (inst, ok)
}

fn quit(inst: &Instance) {
    if inst.proc.poll().is_none() {
        inst.trigger("stop");
        if inst.proc.wait(20.0).is_none() {
            inst.proc.kill(); // started by this run
        }
    }
    inst.proc.wait(10.0);
}

/// (result, data or None) of run_blender_python.
fn python(client: &Client, code: &str) -> (Value, Option<Value>) {
    let (r, _) = client.tool("run_blender_python", json!({"code": code}));
    let d = (!is_error(&r)).then(|| data_of(&r));
    (r, d)
}

fn notes(d: &Option<Value>) -> Vec<String> {
    d.as_ref().map(|d| get(d, "notes")).and_then(|n| n.as_array().cloned()).unwrap_or_default().iter()
        .map(|n| n.as_str().unwrap_or_default().to_string()).collect()
}

fn value_is(d: &Option<Value>, value: &str) -> bool {
    d.as_ref().is_some_and(|d| get(d, "value").as_str() == Some(value))
}

fn started(inst: &Instance) -> Value {
    inst.presence().map(|p| get(&p, "started")).unwrap_or(Value::Null)
}

fn object_names(r: &Value) -> Vec<Value> {
    if is_error(r) {
        return Vec::new();
    }
    get(&data_of(r), "objects").as_array().into_iter().flatten().map(|o| get(o, "name")).collect()
}

fn homefile(run: &mut Run, v: &str, client: &Client, inst: &Instance) {
    let (r, _) = client.tool("get_app_info", json!({}));
    run.check(&format!("Blender {v}: the first call of a server is told nothing (rule S21)"),
        !is_error(&r) && !text_of(&r).contains("注意"), json!(tail(&text_of(&r), 300)));
    let on = trigger(inst, "allow-python", "allow-python.done", 10.0) == Some(json!(true));
    run.check(&format!("Blender {v}: the user turns raw Python on"), on, json!(""));
    let before = started(inst);
    let (r, d) = python(client, "D.objects['First Marker'].location.x = 3.0\n'changed'");
    run.check(&format!("Blender {v}: code that loads nothing has no notes (rule B5)"),
        d.as_ref().is_some_and(|d| py_eq(d, &json!({"value": "changed"}))), json!(clip(&text_of(&r), 500)));
    let (r, d) = python(client, "bpy.ops.wm.read_homefile()\n'done'");
    let n = notes(&d);
    let ok = value_is(&d, "done")
        && n.len() == 2
        && n[0].contains("a new, unsaved file")
        && n[1].contains("unsaved changes, which are lost")
        && n[1].contains("cannot be undone");
    run.check(&format!("Blender {v}: read_homefile is told: a new file, unsaved changes lost, no undo (rule B5)"), ok,
        json!(clip(&text_of(&r), 1500)));
    std::thread::sleep(Duration::from_secs(1));
    let p = inst.presence();
    run.check(&format!("Blender {v}: Blender still listens after read_homefile (rule B2's persistent timer)"),
        p.as_ref().is_some_and(|p| py_eq(&get(p, "started"), &before)), json!(p));
    let (r, _) = client.tool("get_scene_summary", json!({}));
    let names = py_sorted(object_names(&r));
    run.check(&format!("Blender {v}: the scene is the startup file's, with no restart note (rules B5, S21)"),
        py_eq(&names, &json!(["Camera", "Cube", "Light"])) && !text_of(&r).contains("注意"), json!(tail(&text_of(&r), 500)));
}

fn factory(run: &mut Run, v: &str, client: &Client, inst: &Instance, before: u32) {
    let (r, _) = client.tool("get_app_info", json!({}));
    let t = text_of(&r);
    run.check(&format!("Blender {v}: a new Blender's first call is told the one before stopped listening (rule S21)"),
        t.contains(GONE) && t.contains(&format!("pid {before}")), json!(tail(&t, 400)));
    trigger(inst, "allow-python", "allow-python.done", 10.0);
    let (r, d) = python(client, "bpy.ops.wm.read_factory_settings()\n'done'");
    let n = notes(&d);
    let ok = value_is(&d, "done") && n.len() == 3 && n[1].contains("had no unsaved changes") && n[2].contains("enable it again");
    run.check(&format!("Blender {v}: read_factory_settings is told, with enabling DazBlenderMCP again (rule B5)"), ok,
        json!(clip(&text_of(&r), 1500)));
    let gone = wait_until(|| inst.presence().is_none().then_some(()), 5.0, 0.2).is_some();
    let (r, _) = client.tool("get_app_info", json!({}));
    run.check(&format!("Blender {v}: factory settings turned the extension off: nobody listens (rule B5)"),
        gone && is_error(&r) && text_of(&r).contains("没有找到正在监听的 Blender"), json!(clip(&text_of(&r), 300)));
    let enabled = trigger(inst, "enable", "enable.done", 10.0) == Some(json!(true))
        && wait_until(|| inst.presence(), 10.0, 0.2).is_some();
    run.check(&format!("Blender {v}: the user enables DazBlenderMCP again"), enabled, json!(""));
    let (r, _) = client.tool("get_app_info", json!({}));
    let t = text_of(&r);
    run.check(&format!("Blender {v}: the same process listening anew is told once (rule S21)"),
        t.contains(ANEW) && t.contains(&format!("pid {}", inst.pid())), json!(tail(&t, 400)));
    let (r, _) = client.tool("get_app_info", json!({}));
    run.check(&format!("Blender {v}: ... and not again"), !is_error(&r) && !text_of(&r).contains("注意"),
        json!(tail(&text_of(&r), 300)));
}

fn open(run: &mut Run, v: &str, client: &Client, inst: &Instance, before: u32) {
    let (r, _) = client.tool("get_app_info", json!({}));
    let t = text_of(&r);
    run.check(&format!("Blender {v}: the next new Blender is told too (rule S21)"),
        t.contains(GONE) && t.contains(&format!("pid {before}")), json!(tail(&t, 400)));
    trigger(inst, "allow-python", "allow-python.done", 10.0);
    let was = started(inst);
    let other = path_text(&inst.file("other.blend"));
    // a JSON string is a Python string literal too
    let (r, d) = python(client, &format!("bpy.ops.wm.open_mainfile(filepath={})\n'done'", Value::String(other.clone())));
    let n = notes(&d);
    let ok = d.is_some() && n.len() == 2 && n[0].contains(&format!("the file \"{other}\"")) && n[1].contains("had no unsaved changes");
    run.check(&format!("Blender {v}: open_mainfile is told with the file now open (rule B5)"), ok,
        json!(clip(&text_of(&r), 1500)));
    std::thread::sleep(Duration::from_secs(1));
    let p = inst.presence();
    let (r, _) = client.tool("get_scene_summary", json!({}));
    let file = if is_error(&r) { Value::Null } else { get(&data_of(&r), "file") };
    let ok = p.as_ref().is_some_and(|p| py_eq(&get(p, "started"), &was))
        && file.as_str() == Some(other.as_str())
        && object_names(&r).iter().any(|n| n.as_str() == Some("Other Marker"));
    run.check(&format!("Blender {v}: Blender still listens, with the other file's scene (rules B2, B5)"), ok,
        json!(tail(&text_of(&r), 500)));
}

fn version(run: &mut Run, v: &str) {
    let root = run.dir.join(format!("{v}-mailbox"));
    fs::create_dir_all(&root).unwrap_or_else(|e| panic!("{}: {e}", root.display()));
    let client = Client::new(&root, &run.dir.join(format!("{v}-server.log")), "blender", NAME);
    let (inst, ok) = launch(run, v, "homefile", &root);
    if ok {
        homefile(run, v, &client, &inst);
    }
    quit(&inst);
    let before = inst.pid();
    let (inst, ok) = launch(run, v, "factory", &root);
    if ok {
        factory(run, v, &client, &inst, before);
    }
    quit(&inst);
    let before = inst.pid();
    let (inst, ok) = launch(run, v, "open", &root);
    if ok {
        open(run, v, &client, &inst, before);
    }
    quit(&inst);
    client.close();
}

pub fn main(args: Vec<String>) -> u8 {
    let versions = match blender_versions(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut run = Run::new("item29", &scene());
    let snapshot = profile_snapshot();
    let theirs = blender_pids();
    if let Err(payload) = catch_unwind(AssertUnwindSafe(|| {
        for v in &versions {
            version(&mut run, v);
        }
    })) {
        run.check("the run ends without an error", false, json!(panic_text(&*payload)));
    }
    run.check("the user's Blender profile is untouched", profile_snapshot() == snapshot, json!(""));
    let notes = run.end_blenders(&theirs);
    let mut more = vec![("versions", json!(versions))];
    if !notes.is_empty() {
        more.push(("notes", json!(notes)));
    }
    run.finish(more)
}
