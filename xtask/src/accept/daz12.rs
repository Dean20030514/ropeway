// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 12 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`: plan item 12's acceptance,
//! send_to_blender and send_to_daz with both programs open (heavy: one Daz run with Genesis 9, and Blender 5.3, or 5.2
//! with --blender 5.2, started from its check). Ported from tests/daz/accept_item12.py and check_item12.py (plan item
//! 37); the driver and the Blender its check starts are shared with items 25, 33 and 34.
//!
//! Needs the built plugin installed: it refuses to run against another copy. Item 12 changes only the server, so the
//! installed plugin is what it checks. The run goes through daz-run (instance Mc<Item>, removed afterwards) with
//! tests/daz/item5a_scene.dsa, DBB_SCRIPTS = DazBlenderBridge's Daz scripts (--bridge, default ..\bridge)
//! and the check `accept daz-check <item>`, which starts that Blender in a throwaway profile on the run's mailbox
//! (tests/blender/item5a_scene.py, with crate::live::blender's isolation and DBB_MAILBOX inside the run folder). Content
//! is read from the user's content library, never written there; packages and the content directory the morph goes to
//! are in the run folder. Afterwards, with Daz closed: the scene script cleared the scene, the real profile and
//! DazScriptServer's settings and token file are unchanged, and the instance folder and key are gone. --repo-scripts
//! runs the repository's tool script (DBMCP_SCRIPTS). Writes work/daz-runs/item<item>-<time>.json; exit 0 = everything
//! passed, 3 = a Daz is open (never closed here).
//!
//! Item 12's check (rule S18):
//!   Genesis 9 and a shirt from the user's content library (read only) go to Blender in two steps (export_to_blender,
//!       then import_daz_package), and one undo in Blender takes them back; then send_to_blender sends them in one call:
//!       its result holds both steps' results, and Blender has the same objects as after the two steps;
//!   in Blender a shape key (value 0.7) is added to Genesis 9, and send_to_daz sends it back in one call into a content
//!       directory in the run folder (never mapped): Daz Studio shows the morph at Blender's value;
//!   neither send changes the scene or the undo history of the program it exports from.
//! Afterwards Blender quits; the user's Blender profile folder and the system temp folder's quit.blend are as they were,
//! and Blenders this run did not start are untouched.

use super::blender3::exit;
use super::blender5::{self, STATE};
use super::blender5b::{KEY, KEY_VALUE, MESH, SHAPE_AND_POSE, constants};
use super::daz::{Called, DazCheck, Step, Stop, app_tools, finish_record, plugin_is_this_build, run_steps_with};
use super::daz5a::{Bridge, added_summary, drive_mode, fingerprint_diff, first_n, list, load, op, record5};
use super::daz5b::{UNDO as DAZ_UNDO, Who, lookup, same_path};
use super::scene::{diff, first};
use crate::live::blender::{
    Instance, Run, blender_exe, blender_pids, changed, profile_snapshot, stat_or_none, system_quit,
};
use crate::live::client::Client;
use crate::live::{at, clip, data_of, get, is_error, nth, py_eq, py_str, round, text_of, truthy, wait_until};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::ffi::OsString;
use std::fs;
use std::path::Path;

pub const FIGURE_NODE: &str = "Genesis9";
/// wait_for_job calls at most for one call answered 'running' (rule S17), 90 s each.
const JOB_WAITS: usize = 12;
// What a send's result may differ in from the step's own call: where the package went, times and sizes
const EXPORT_SAME: [&str; 5] = ["objects", "objects_total", "format_version", "bridge_version", "warnings_total"];
const IMPORT_SAME: [&str; 10] = ["objects", "objects_total", "collections", "materials", "images", "sliders",
    "scene_changes", "format_version", "undo", "warnings_total"];

// ---------------------------------------------------------------- the driver of items 12, 25, 33 and 34

pub fn main(args: Vec<String>) -> u8 {
    drive_item(args, "12")
}

/// The driver of an item whose check starts a Blender (check_main of daz12, daz25, daz33 or daz34): one Daz run as
/// instance Mc<Item>, record work/daz-runs/item<item>-<time>.json.
pub fn drive_item(mut args: Vec<String>, item: &str) -> u8 {
    let usage = format!("usage: cargo xtask accept daz {item} [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]");
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let version = match util::take_value(&mut args, "--blender") {
        Ok(v) => v.unwrap_or_else(|| "5.3".into()),
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let bridge = match Bridge::take(&mut args) {
        Ok(b) => b,
        Err(code) => return code,
    };
    if !args.is_empty() || !["5.2", "5.3"].contains(&version.as_str()) {
        println!("{usage}");
        return 2;
    }
    if !bridge.scripts.join("dbb_export.js").is_file() || !bridge.builds_blender_ext() {
        println!("DazBlenderBridge not found at {}: give --bridge <repository>", bridge.repo.display());
        return 2;
    }
    let blender = blender_exe(&version);
    if !blender.is_file() {
        println!("Blender {version} not found: {}", blender.display());
        return 2;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let mut record = record5(repo_scripts, &digest, &bridge);
    record.insert("blender".into(), json!(version));
    record.insert("checks".into(), json!([]));
    let mut extra = Map::new();
    extra.insert("blender".into(), json!(version));
    if drive_mode(&mut record, item, "main", &format!("Item{item}"), &bridge, repo_scripts, true, extra) == Err(3) {
        return 3;
    }
    finish_record(record, &format!("item{item}"), &format!("item {item} acceptance"), &[])
}

// ---------------------------------------------------------------- the Blender a check starts

/// The Blender a check starts on the run's mailbox, in <run>/blender/window, and what the user's Blender setup was
/// before (its profile folder, the system temp folder's quit.blend, the Blenders running).
pub struct Side {
    run: Run,
    pub inst: Option<Instance>,
    pub client: Option<Client>,
    /// The job's "blender" (the driver's --blender), default 5.3.
    pub version: String,
    profile: BTreeMap<String, (u64, i128)>,
    quit: Option<(u64, i128)>,
    blenders: BTreeSet<u32>,
}

impl Side {
    pub fn new(c: &mut DazCheck) -> Side {
        let mut run = Run::at(&c.run.join("blender"), &blender5::scene());
        run.env = vec![
            ("DBB_MAILBOX".into(), run.dir.join("window").join("dbb-mailbox").into()),
            ("ROPEWAY_BRIDGE_REPO".into(), OsString::from(py_str(&get(&c.job, "bridgeRepo")))),
        ];
        let version = get(&c.job, "blender").as_str().unwrap_or("5.3").to_string();
        Side { run, inst: None, client: None, version, profile: profile_snapshot(), quit: stat_or_none(&system_quit()),
            blenders: blender_pids() }
    }

    pub fn client(&self) -> &Client {
        self.client.as_ref().expect("Blender's client")
    }

    pub fn inst(&self) -> &Instance {
        self.inst.as_ref().expect("Blender started")
    }

    /// The value of Python run in Blender; a failed call ends the check.
    pub fn py(&self, code: &str) -> Value {
        py_on(self.client(), code)
    }

    /// The scene as Blender reads it (blender5's STATE).
    pub fn state(&self) -> Value {
        state_on(self.client())
    }

    /// (state, state after `steps` undos), read in one call before its own undo step.
    pub fn after_undo(&self, steps: usize) -> (Value, Value) {
        after_undo_on(self.client(), steps)
    }
}

/// The value of Python run in the Blender `client` uses; a failed call ends the check (Python's Problem).
pub fn py_on(client: &Client, code: &str) -> Value {
    let r = client.tool_with("run_blender_python", json!({"code": code}), 180.0, None).0;
    if is_error(&r) {
        panic!("Problem: run_blender_python: {}", clip(&text_of(&r), 800));
    }
    at(&data_of(&r), "value").clone()
}

/// The scene as that Blender reads it (blender5's STATE).
pub fn state_on(client: &Client) -> Value {
    py_on(client, &format!("{STATE}\n_state()"))
}

/// (state, state after `steps` undos), read in one call before its own undo step.
pub fn after_undo_on(client: &Client, steps: usize) -> (Value, Value) {
    let v = py_on(client, &format!("{STATE}\n_a = _state()\n{}[_a, _state()]", "bpy.ops.ed.undo()\n".repeat(steps)));
    (nth(&v, 0).clone(), nth(&v, 1).clone())
}

/// A check whose steps (after start: Daz Studio listens, the Blender started on its mailbox, both clients) need the
/// Blender; afterwards the Blender is ended if it still runs and the user's Blender setup checked.
pub fn run_check(args: &[String], item: &str, steps: impl FnOnce(&mut DazCheck, &mut Side) -> Step) -> u8 {
    run_steps_with(args, item, Side::new, |c, side| {
        start(c, side)?;
        steps(c, side)
    }, finish_side)
}

/// The names of the tools a server lists.
pub fn tool_names(client: &Client) -> Vec<Value> {
    list(&client.call("tools/list", json!({}), 90.0)["result"]["tools"]).iter().map(|t| t["name"].clone()).collect()
}

fn start(c: &mut DazCheck, side: &mut Side) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| get(p, "tools"));
    c.must("Daz Studio listens; its presence lists the app tools (rule D1)", tools == Value::Array(app_tools()), tools)?;
    c.start_client();
    let names = tool_names(c.client());
    c.check("the daz server offers send_to_blender (rule S9)", names.contains(&json!("send_to_blender")), json!(names));
    let inst = side.run.launch(&side.version, "window", &c.root, false, &[], 0);
    let ready = side.run.ready(&inst, 120.0);
    c.record.results.append(&mut side.run.record.results);
    side.inst = Some(inst);
    if !ready {
        return Err(Stop("Blender did not start".into()));
    }
    side.client = Some(Client::new(&c.root, &c.run.join("server-blender-stderr.txt"), "blender", "live-check"));
    let names = tool_names(side.client());
    c.check("the blender server on the same mailbox offers send_to_daz (rule S9)", names.contains(&json!("send_to_daz")),
        json!(names));
    let inst = side.inst();
    inst.trigger("allow-python");
    let on = wait_until(|| inst.file("allow-python.done").exists().then_some(()), 10.0, 0.1).is_some();
    c.must("the sidebar switch turns Python on in Blender for the checks", on, json!(""))
}

/// The client to Blender closed, the scene script asked to quit Blender; that it did, writing its quit.blend into the
/// run's temp folder.
pub fn quit_blender(c: &mut DazCheck, side: &mut Side) {
    if let Some(client) = side.client.take() {
        client.close();
    }
    let inst = side.inst();
    inst.trigger("stop");
    let code = inst.proc.wait(60.0);
    let ok = code.is_some() && inst.folder.join("temp").join("quit.blend").is_file() && inst.presence().is_none();
    let name = format!("Blender {} quits; its quit.blend is in the run's temp folder and its presence is gone", side.version);
    c.check(&name, ok, json!(exit(code)));
}

fn finish_side(c: &mut DazCheck, side: &Side) {
    if let Some(client) = &side.client {
        client.close();
    }
    if let Some(inst) = &side.inst {
        inst.proc.kill(); // only the Blender this check started
    }
    let gone = changed(&side.profile, &profile_snapshot());
    c.check("the user's Blender profile folder is unchanged", gone.is_empty(),
        json!(gone.iter().take(10).collect::<Vec<_>>()));
    c.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
        stat_or_none(&system_quit()) == side.quit, json!(system_quit().display().to_string()));
    let still = blender_pids();
    c.check("Blenders this run did not start are still running, untouched", side.blenders.is_subset(&still),
        json!(format!("before {:?}, after {:?}", side.blenders.iter().collect::<Vec<_>>(), still.iter().collect::<Vec<_>>())));
}

// ---------------------------------------------------------------- what the checks of items 12 to 34 share

/// A call through `client` (None: the check's own client to Daz Studio), kept in the record's calls with its server;
/// one answered 'running' is waited for with wait_for_job (rule S17).
pub fn long_on(c: &mut DazCheck, client: Option<&Client>, server: &str, name: &str, args: Value) -> Called {
    let (r, seconds, waits) = {
        let client = client.unwrap_or_else(|| c.client());
        let (mut r, mut seconds) = client.tool_with(name, args.clone(), 120.0, None);
        let mut waits = 0;
        while !is_error(&r) && waits < JOB_WAITS {
            let Ok(running) = serde_json::from_str::<Value>(&text_of(&r)) else { break };
            if !(running.is_object() && get(&running, "status") == "running" && truthy(&get(&running, "job"))) {
                break;
            }
            let (next, s) = client.tool_with("wait_for_job", json!({"job": get(&running, "job")}), 90.0, None);
            (r, seconds, waits) = (next, seconds + s, waits + 1);
        }
        (r, seconds, waits)
    };
    let text = text_of(&r);
    let call = json!({"server": server, "tool": name, "args": args, "error": get(&r, "isError"),
        "seconds": round(seconds, 1), "job_waits": waits, "text": clip(&text, 400)});
    if let Some(Value::Array(calls)) = c.data.get_mut("calls") {
        calls.push(call);
    }
    let data = if is_error(&r) { None } else { serde_json::from_str(&text).ok() };
    Called { r, data, text, seconds }
}

/// A call to Daz Studio (long_on).
pub fn daz_long(c: &mut DazCheck, name: &str, args: Value) -> Called {
    long_on(c, None, "daz", name, args)
}

/// A call to the check's Blender (long_on).
pub fn blender_long(c: &mut DazCheck, side: &Side, name: &str, args: Value) -> Called {
    long_on(c, Some(side.client()), "blender", name, args)
}

/// Python's `d or text[:n]`, for a detail or the record.
pub fn shown(call: &Called, n: usize) -> Value {
    if call.ok() { call.d() } else { json!(clip(&call.text, n)) }
}

/// `{k: d.get(k) for k in keys}`
pub fn pick(d: &Value, keys: &[&str]) -> Value {
    Value::Object(keys.iter().map(|k| (k.to_string(), get(d, k))).collect())
}

/// The keys of a result, sorted.
pub fn keys(d: &Value) -> Vec<String> {
    let mut keys: Vec<String> = d.as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default();
    keys.sort();
    keys
}

/// <run>/<name> with forward slashes, as the checks pass folders to the tools.
pub fn folder(c: &DazCheck, name: &str) -> String {
    util::slashes(&c.run.join(name))
}

/// `x in d`: the result has that key.
pub fn has(d: &Value, key: &str) -> bool {
    d.get(key).is_some()
}

/// The path of the root node whose id is `id` in a scene-script state.
pub fn root_of(state: &Value, id: &Value) -> String {
    let roots = list(at(state, "roots"));
    let root = roots.iter().find(|r| py_eq(at(r, "id"), id)).unwrap_or_else(|| panic!("no root {id} in the state"));
    py_str(at(root, "path"))
}

// ---------------------------------------------------------------- item 12's check

pub fn check_main(args: Vec<String>) -> u8 {
    run_check(&args, "12", |c, side| {
        let g9 = load(c)?;
        let two = two_steps(c, side, &g9)?;
        to_blender(c, side, &two)?;
        to_daz(c, side, &g9)?;
        quit_blender(c, side);
        Ok(())
    })
}

/// blender5b's shape key without its pose: the front of the belly out, up to 0.4 cm, at 0.7.
fn shape_code() -> String {
    let (shape, _pose) = SHAPE_AND_POSE.split_once("_arm = D.objects[_ARM]").expect("the pose in SHAPE_AND_POSE");
    format!("{}{shape}C.view_layer.update()\n{{'moved': _moved, 'value': _kb.value}}\n", constants())
}

fn two_steps(c: &mut DazCheck, side: &Side, g9: &Value) -> Result<Value, Stop> {
    c.daz("select", json!({"ids": [g9]}))?;
    let b0 = side.state();
    let folder = folder(c, "pkg-two");
    let e = daz_long(c, "export_to_blender", json!({"nodes": [FIGURE_NODE], "folder": folder}));
    let manifest = py_str(&get(&e.d(), "manifest"));
    c.must("two steps: export_to_blender writes the package", e.ok() && Path::new(&manifest).is_file(), e.shown())?;
    let i = blender_long(c, side, "import_daz_package", json!({"manifest": manifest}));
    c.must("two steps: import_daz_package imports it in Blender", i.ok(), json!(clip(&i.text, 600)))?;
    let (after, back) = side.after_undo(1);
    c.check("two steps: one undo in Blender takes the import back (rule B13)", py_eq(&back, &b0),
        first(diff(&b0, &back, ""), 10));
    c.data.insert("two_steps".into(), json!({"export": pick(&e.d(), &EXPORT_SAME), "import": pick(&i.d(), &IMPORT_SAME)}));
    Ok(json!({"export": e.d(), "import": i.d(), "state": after}))
}

fn to_blender(c: &mut DazCheck, side: &Side, two: &Value) -> Step {
    let (s0, fp0, b0) = (op(c, "state")?, op(c, "fingerprint")?, side.state());
    let folder = folder(c, "pkg-one");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder}}));
    let (s1, fp1, b1) = (op(c, "state")?, op(c, "fingerprint")?, side.state());
    c.data.insert("send_to_blender".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 800)}));
    let d = call.d();
    c.must("send_to_blender sends Genesis 9 with its shirt to Blender in one call (rule S18)",
        call.ok() && keys(&d) == ["blender_pid", "export", "import"], shown(&call, 800))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let manifest = get(e, "manifest");
    let ok = same_path(&manifest, &json!(format!("{folder}/manifest.json"))) && Path::new(&py_str(&manifest)).is_file()
        && !has(e, "next") && same_path(&get(i, "folder"), &json!(folder))
        && py_eq(&get(&d, "blender_pid"), &json!(side.inst().pid()));
    c.check("its result holds both steps' results: the package written where asked, without the hint to import it by \
        hand, and the Blender that imported it (rule S18)", ok,
        json!({"manifest": manifest, "folder": get(i, "folder"), "pid": get(&d, "blender_pid"), "next": has(e, "next")}));
    let (ours, theirs) = (pick(e, &EXPORT_SAME), pick(at(two, "export"), &EXPORT_SAME));
    c.check("the export is the one the two steps wrote: objects, vertices, shape keys, format (rule S18)",
        py_eq(&ours, &theirs), first(diff(&theirs, &ours, ""), 10));
    let (ours, theirs) = (pick(i, &IMPORT_SAME), pick(at(two, "import"), &IMPORT_SAME));
    c.check("the import is the one the two steps made: objects, collection, materials, images, scene changes, undo \
        step (rule S18)", py_eq(&ours, &theirs), first(diff(&theirs, &ours, ""), 10));
    let state = at(two, "state");
    c.check("Blender holds the same objects as after the two steps: names, types, parents, collections, vertices, \
        faces, shape keys, materials, modifiers, bones, data-block counts (rule S18)",
        py_eq(&b1, state) && !py_eq(&b1, &b0), first(diff(state, &b1, ""), 10));
    let fd = fingerprint_diff(&get(&fp0, "values"), &get(&fp1, "values"));
    let ok = fd.kept() && fd.added.iter().all(|(k, v)| k.contains('~') && py_eq(v, &json!(0)))
        && py_eq(&get(&s1, "undo_caption"), &get(&s0, "undo_caption"))
        && py_eq(&get(&s1, "selection"), &get(&s0, "selection")) && py_eq(&get(&s1, "node_count"), &get(&s0, "node_count"));
    c.check("in Daz Studio the scene is as it was and no undo step was added (rules D11, S18)", ok,
        json!({"changed": first_n(&fd.changed, 5), "removed": first_n(&fd.removed, 5), "added": added_summary(&fd),
            "undo": [get(&s0, "undo_caption"), get(&s1, "undo_caption")]}));
    Ok(())
}

fn to_daz(c: &mut DazCheck, side: &Side, g9: &Value) -> Step {
    let content = c.run.join("content");
    fs::create_dir_all(&content).expect("the content folder");
    let made = side.py(&shape_code());
    let moved = get(&made, "moved").as_f64().unwrap_or(0.0);
    let value = get(&made, "value").as_f64().unwrap_or(f64::NAN);
    c.must(&format!("Blender: a shape key {KEY} at {KEY_VALUE} on {MESH}"),
        truthy(&made) && moved > 50.0 && (value - KEY_VALUE).abs() < 1e-6, made.clone())?;
    let (s0, fp0, b0) = (op(c, "state")?, op(c, "fingerprint")?, side.state());
    let root = root_of(&s0, g9);
    let call = blender_long(c, side, "send_to_daz", json!({
        "export": {"object": MESH, "shape_keys": [KEY], "content_dir": util::slashes(&content)},
        "import": {"figure": FIGURE_NODE}}));
    let (s1, fp1, b1) = (op(c, "state")?, op(c, "fingerprint")?, side.state());
    c.data.insert("send_to_daz".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 800)}));
    let d = call.d();
    c.must("send_to_daz sends the shape key back to Daz Studio in one call (rule S18)",
        call.ok() && keys(&d) == ["daz_pid", "export", "import"], shown(&call, 800))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let morphs = list(&get(i, "morphs"));
    let written: Vec<String> = util::walk(&content).map(|(files, _)| files).unwrap_or_default()
        .into_iter().map(|f| f.replace('/', "\\")).collect();
    let manifest = get(e, "manifest");
    let morph_ok = morphs.len() == 1 && get(&morphs[0], "name") == KEY
        && (get(&morphs[0], "value").as_f64().unwrap_or(0.0) - KEY_VALUE).abs() < 1e-4;
    c.check("its result holds both steps' results: the package export_to_daz wrote, without the hint to load it by \
        hand, load_from_blender's morph at Blender's value, the Daz Studio that loaded it (rule S18)",
        manifest.as_str().is_some_and(|m| Path::new(m).is_file()) && !has(e, "next")
            && py_eq(&get(&d, "daz_pid"), &json!(c.pid)) && morph_ok && get(i, "undo") == DAZ_UNDO && !written.is_empty(),
        json!({"manifest": manifest, "morphs": morphs, "undo": get(i, "undo"),
            "written": written.iter().take(5).collect::<Vec<_>>(), "pid": get(&d, "daz_pid")}));
    let channel = (Who::Morph, KEY.to_string());
    let values = |fp: &Value| get(fp, "values").as_object().cloned().unwrap_or_default();
    let (before, dialled) = (lookup(&values(&fp0), &root, &channel), lookup(&values(&fp1), &root, &channel));
    c.check("Daz Studio shows the morph on Genesis 9 at Blender's value (rules D12, S18)",
        before.is_null() && dialled.as_f64().is_some_and(|v| (v - KEY_VALUE).abs() < 1e-4),
        json!({"before": before, "after": dialled}));
    let (u0, u1) = (get(&s0, "undo_caption"), get(&s1, "undo_caption"));
    c.check("the load is one undo step in Daz Studio (rule D12)", u1 == DAZ_UNDO && u0 != DAZ_UNDO, json!([u0, u1]));
    c.check("export_to_daz left the Blender scene as it was (rule B14)", py_eq(&b1, &b0), first(diff(&b0, &b1, ""), 10));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_shape_key_code_stops_before_the_pose() {
        let code = shape_code();
        assert!(code.starts_with("_MESH, _ARM, _KEY, _KEY_VALUE, _TOP, _BRIDGE = \"Genesis 9 Mesh\""), "{code}");
        assert!(code.contains("_kb.value = _KEY_VALUE\n") && !code.contains("_posed"), "{code}");
        assert!(code.ends_with("C.view_layer.update()\n{'moved': _moved, 'value': _kb.value}\n"), "{code}");
    }

    #[test]
    fn a_pick_gives_every_key_asked_for() {
        assert_eq!(pick(&json!({"a": 1, "b": 2}), &["a", "c"]), json!({"a": 1, "c": null}));
        assert_eq!(keys(&json!({"import": 1, "export": 2, "blender_pid": 3})), ["blender_pid", "export", "import"]);
    }
}
