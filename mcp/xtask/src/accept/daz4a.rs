// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 4a [--repo-scripts]`: plan item 4a's acceptance in an isolated Daz Studio instance
//! (heavy: one Daz run with Genesis 9 and Iray renders). Ported from tests/daz/accept_item4a.py and check_item4a.py
//! (plan item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem4a, removed afterwards) with Daz's prompts on, so the "new figure or preset?" question is met for real, and
//! with tests/daz/item4a_scene.dsa and the check `accept daz-check 4a`. Content is read from the user's content library,
//! never written there; renders go into the run folder. Afterwards, with Daz closed: the scene script cleared the scene
//! (nothing to save), the real profile and DazScriptServer's settings and token file are unchanged, and the instance
//! folder and key are gone. Daz's own welcome (sign-in) wizard, shown when the startup script ends, is left
//! unanswered: daz-run then kills this instance after 90 s. --repo-scripts runs the repository's tool script
//! (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
//! work/daz-runs/item4a-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
//!
//! The check uses the tools of plan item 4a on the user's content library (read only) and compares what they say with
//! what Daz Studio reads, one undo step per change included (rule D6). The "new figure or preset?" case comes last.
//! Rules: protocol/SPEC.md (named in each check).

use super::daz::{Called, DazCheck, Step, Stop, app_tools, drive, plugin_is_this_build, record_start, run_steps};
use crate::live::{at, b64decode, get, is_error, jpeg_size, nth, png_pixels, png_size, py_eq, py_str, truthy, wait_until};
use crate::{catalog, util};
use serde_json::{Map, Value, json};
use std::collections::HashSet;
use std::fs;

const USAGE: &str = "usage: cargo xtask accept daz 4a [--repo-scripts]";
pub const FIGURE: &str = "/People/Genesis 9/Genesis 9.duf";
pub const SHIRT: &str = "/People/Genesis 9/Clothing/Daz Originals/Base Clothing/G9 Base Shirt.duf";

/// Rule D6: the undo step of a tool.
pub fn ours(tool: &str) -> String {
    format!("DazBlenderMCP {tool}")
}

// ---------------------------------------------------------------- the driver

pub fn main(mut args: Vec<String>) -> u8 {
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    if !args.is_empty() {
        println!("{USAGE}");
        return 2;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let mut flags = vec!["--prompts"];
    if repo_scripts {
        flags.push("--repo-scripts");
    }
    let record = record_start(Some(repo_scripts), &digest);
    let mut d = match drive(record, "4a", "item4a_scene.dsa", "Item4a", &json!({"serveSeconds": 1200}), 1200, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script served the check and stopped when told (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")), result.clone());
    // Closing may still be killed: with prompts on, a new instance shows Daz Studio's welcome (sign-in) wizard once
    // the startup script ends, and nothing here answers it (seen 2026-12-06 through UI Automation). What the tools
    // left must not be what keeps Daz open: the cleared scene has nothing to save.
    let closed = get(&d.summary, "closed");
    d.record.insert("closed".into(), closed.clone());
    d.check("nothing left to save when Daz closes (the scene script cleared the scene)",
        truthy(&result) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)),
        json!({"scene": result, "closed": closed}));
    d.cleanup_checks("real profile and DazScriptServer settings and token unchanged");
    let new_items = get(&d.summary, "newItems");
    d.record.insert("new_items".into(), new_items);
    d.finish("item4a", "item 4a acceptance")
}

// ---------------------------------------------------------------- what the checks of items 4a, 11 and 13 share

/// What start() read: the load-dialog settings Daz Studio started with, and the content directories.
pub struct Base {
    pub settings: Value,
    pub dirs: Vec<Value>,
}

/// The plugin listens with the tools of plan item 4a, Daz renders with Iray from a view camera, the server lists the
/// content directories.
pub fn start(c: &mut DazCheck) -> Result<Base, Stop> {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| at(p, "tools").clone());
    c.must("presence lists the tools of plan item 4a (rule D1)", p.is_some() && tools == Value::Array(app_tools()),
        tools)?;
    c.start_client();
    let s0 = c.state(&[], &[])?;
    let start: Map<String, Value> =
        ["node_count", "viewport_camera", "max_time", "options", "renderer", "settings", "undo_caption"]
            .iter()
            .map(|k| (k.to_string(), at(&s0, k).clone()))
            .collect();
    c.data.insert("start".into(), Value::Object(start.clone()));
    let settings = at(&s0, "settings").clone();
    let camera = at(&s0, "viewport_camera");
    c.must("Daz starts with NVIDIA Iray and a view camera",
        at(&s0, "renderer") == "DzIrayRenderer" && !at(&s0, "max_time").is_null() && truthy(camera)
            && truthy(at(camera, "view")),
        Value::Object(start))?;
    let info = c.called("get_app_info", Value::Null, 90.0);
    let dirs = get(&info.d(), "content_directories").as_array().cloned().unwrap_or_default();
    c.must("get_app_info lists the content directories (rule S15)", !dirs.is_empty(), json!(info.text))?;
    Ok(Base { settings, dirs })
}

/// Rule D10: render_image leaves the render settings, the viewport and the undo list as they were.
pub fn settings_kept(c: &mut DazCheck, before: &Value, after: &Value) {
    let pick = |s: &Value| -> Value {
        Value::Object(["options", "max_time", "viewport_camera", "undo_caption"]
            .iter()
            .map(|k| (k.to_string(), at(s, k).clone()))
            .collect())
    };
    let (b, a) = (pick(before), pick(after));
    c.check("render_image leaves the render settings, the viewport and the undo list as they were (rule D10)",
        py_eq(&b, &a) && !truthy(at(after, "rendering")), json!({"before": b, "after": a}));
}

pub fn node_count(state: &Value) -> i64 {
    at(state, "node_count").as_i64().unwrap_or_else(|| panic!("a node count that is not a number: {state}"))
}

/// The values of a state's props, in order.
pub fn values(state: &Value) -> Value {
    Value::Array(at(state, "props").as_array().into_iter().flatten().map(|p| at(p, "value").clone()).collect())
}

/// `(d or {}).get(key) or []`
fn list(c: &Called, key: &str) -> Vec<Value> {
    get(&c.d(), key).as_array().cloned().unwrap_or_default()
}

fn paths(items: &[Value]) -> Vec<Value> {
    items.iter().map(|x| at(x, "path").clone()).collect()
}

fn first(items: &[Value], n: usize) -> Value {
    Value::Array(items.iter().take(n).cloned().collect())
}

/// What a state says of node `id` (null when Daz has no such node).
fn node(state: &Value, id: &Value) -> Value {
    get(at(state, "nodes"), &py_str(id))
}

// ---------------------------------------------------------------- the check (inside daz-run)

#[derive(Default)]
struct S4a {
    settings: Value,
    dirs: Vec<Value>,
    characters: Vec<Value>,
    expressions: Vec<Value>,
    g9: Value,
    shirt: String,
    forearm: Value,
    camera: Value,
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps(&args, "4a", |c| {
        let base = start(c)?;
        let mut s = S4a { settings: base.settings, dirs: base.dirs, ..S4a::default() };
        search(c, &mut s)?;
        load_figure(c, &mut s)?;
        load_shirt(c, &mut s)?;
        lookup(c, &mut s);
        expression(c, &s)?;
        properties(c, &s)?;
        create(c, &mut s)?;
        frame(c, &s)?;
        render(c, &s)?;
        character(c, &s)
    })
}

fn search(c: &mut DazCheck, s: &mut S4a) -> Step {
    let args = json!({"query": "genesis 9", "kind": "character", "max_results": 100});
    let d1 = c.called("search_content", args.clone(), 90.0);
    let d2 = c.called("search_content", args, 90.0);
    let found = list(&d1, "results");
    let paths1 = paths(&found);
    let record = json!({"first_s": d1.seconds, "again_s": d2.seconds, "files_indexed": get(&d1.d(), "files_indexed"),
        "first": first(&paths1, 5)});
    c.data.insert("search".into(), record.clone());
    let top = found.first().cloned().unwrap_or_else(|| json!({}));
    c.check("search_content finds the base figure first, kind character without its type (rules S15 and S20)",
        paths1.first() == Some(&json!(FIGURE)) && get(&top, "kind") == "character" && top.get("type").is_none(),
        if d1.ok() { record } else { json!(d1.text) });
    c.check("search_content again comes from its index (rule S15)",
        d2.ok() && d2.seconds < 3.0 && d2.seconds <= d1.seconds + 0.5, json!([d1.seconds, d2.seconds]));
    let d = c.called("search_content", json!({"query": "genesis 9 characters", "kind": "character", "max_results": 50}),
        90.0);
    s.characters = paths(&list(&d, "results").into_iter().filter(|x| get(x, "kind") == "character").collect::<Vec<_>>());
    let d = c.called("search_content", json!({"query": "g9 base shirt", "kind": "wearable"}), 90.0);
    let shirts = paths(&list(&d, "results"));
    c.check("search_content by kind: a wearable (rule S15)", shirts.contains(&json!(SHIRT)), first(&shirts, 5));
    // words match anywhere in the path ("Full 09.duf" has a 9): the folder is named with its slash
    let d = c.called("search_content", json!({"query": "genesis 9/expressions", "kind": "pose", "max_results": 50}),
        90.0);
    s.expressions = paths(&list(&d, "results"))
        .into_iter()
        .filter(|p| py_str(p).starts_with("/People/Genesis 9/Expressions/"))
        .collect();
    let picked = json!({"characters": first(&s.characters, 3), "expressions": first(&s.expressions, 3)});
    c.data.insert("picked".into(), picked.clone());
    c.must("the library has a Genesis 9 character preset and expression to try",
        !s.characters.is_empty() && !s.expressions.is_empty(), picked)
}

fn load_figure(c: &mut DazCheck, s: &mut S4a) -> Step {
    let before = c.state(&[], &[])?;
    let d = c.called("load_content", json!({"path": FIGURE}), 90.0);
    let after = c.state(&[], &[])?;
    let added = list(&d, "added");
    let grew = node_count(&after) - node_count(&before);
    let dd = d.d();
    c.must("load_content: the figure (rule D7)",
        d.ok() && at(&dd, "file") == FIGURE && paths(&added) == [json!("Genesis9")]
            && py_eq(at(&dd, "added_total"), &json!(grew)) && grew > 100,
        json!({"result": d.shown(), "seconds": d.seconds, "nodes": [node_count(&before), node_count(&after)]}))?;
    s.g9 = at(nth(&Value::Array(added), 0), "id").clone();
    c.check("the load-dialog settings are put back (rule D7)", py_eq(at(&after, "settings"), &s.settings),
        json!([s.settings, at(&after, "settings")]));
    let cases = [(json!({"path": "C:/Windows/win.ini.duf"}), "content director"),
        (json!({"path": "/People/../People/Genesis 9/Genesis 9.duf"}), ".."),
        (json!({"path": "/People/Genesis 9/NoSuchFile.duf"}), "no"), (json!({"path": "/data/x.dsf"}), ".duf")];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, text) = c.refused("load_content", args.clone(), words);
        if !ok {
            wrong.push(json!({"args": args, "got": text}));
        }
    }
    let same = node_count(&c.state(&[], &[])?) == node_count(&after);
    c.check("load_content refuses other files and paths, loading nothing (rule D7)", wrong.is_empty() && same,
        json!(wrong));
    Ok(())
}

fn load_shirt(c: &mut DazCheck, s: &mut S4a) -> Step {
    let before = c.state(&[], &[])?;
    let d = c.called("load_content", json!({"path": SHIRT, "target": "Genesis9"}), 90.0);
    let after = c.state(&[], &[])?;
    let added = list(&d, "added");
    let grew = node_count(&after) - node_count(&before);
    let dd = d.d();
    c.must("load_content: a wearable fitted to its target (rule D7)",
        d.ok() && at(&dd, "target") == "Genesis9" && added.len() == 1
            && py_str(at(&added[0], "path")).starts_with("Genesis9/") && py_eq(at(&dd, "added_total"), &json!(grew))
            && grew > 0,
        json!({"result": d.shown(), "seconds": d.seconds}))?;
    s.shirt = py_str(at(&added[0], "path"));
    let undone = c.daz("undo", json!({}))?;
    let count = node_count(&c.state(&[], &[])?);
    c.check("one undo removes the whole wearable (rule D6)", count == node_count(&before),
        json!({"undo": undone, "nodes": [node_count(&before), node_count(&after), count]}));
    let d = c.called("load_content", json!({"path": SHIRT, "target": "Genesis9"}), 90.0);
    let again = list(&d, "added");
    c.must("the wearable loads again",
        d.ok() && !again.is_empty() && py_str(at(&again[0], "path")) == s.shirt, d.shown())
}

fn lookup(c: &mut DazCheck, s: &mut S4a) {
    // rule D3: clothing fitted to the figure has bones of the same names; "Genesis9/<bone>" is the figure's own
    let mut got = Map::new();
    for spec in ["Genesis9/l_upperarm", "Genesis9/head", "Genesis9/l_forearm"] {
        let d = c.called("get_node_details", json!({"node": spec, "properties": "none"}), 90.0);
        got.insert(spec.into(), if d.ok() { at(&d.d(), "path").clone() } else { json!(d.text) });
    }
    let own = got.values().all(|p| {
        let p = py_str(p);
        p.starts_with("Genesis9/hip/") && !p.starts_with(&s.shirt)
    });
    c.check("Genesis9/<bone> is the figure's own bone, not the fitted shirt's (rule D3)", own, Value::Object(got));
    let d = c.called("get_node_details", json!({"node": "Genesis9/l_forearm", "properties": "none"}), 90.0);
    s.forearm = if d.ok() { at(&d.d(), "id").clone() } else { Value::Null };
}

/// How many properties of the figure are changed (rule S20: as many as listed when the count is left out); the
/// data itself when there is none.
fn changed(c: &mut DazCheck) -> Value {
    let d = c.called("get_node_details", json!({"node": "Genesis9", "properties": "changed", "max_properties": 1}),
        90.0);
    if !d.ok() {
        return d.data.unwrap_or(Value::Null);
    }
    let dd = d.d();
    dd.get("properties_matched")
        .cloned()
        .unwrap_or_else(|| json!(get(&dd, "properties").as_array().map_or(0, Vec::len)))
}

fn number(v: &Value) -> f64 {
    v.as_f64().unwrap_or(f64::NAN)
}

fn expression(c: &mut DazCheck, s: &S4a) -> Step {
    let file = s.expressions[0].clone();
    let start = changed(c);
    let before = c.state(&[], &[])?;
    let d = c.called("load_content", json!({"path": file, "target": "Genesis9"}), 90.0);
    let after = c.state(&[], &[])?;
    let now = changed(c);
    let dd = d.d();
    let base = if truthy(&start) { number(&start) } else { 0.0 };
    c.check("load_content: an expression applies to its target, adding nothing (rule D7)",
        d.ok() && *at(&dd, "added") == json!([]) && truthy(at(&dd, "note")) && at(&dd, "target") == "Genesis9"
            && node_count(&after) == node_count(&before) && truthy(&now) && number(&now) > base,
        json!({"file": file, "result": d.shown(), "changed properties": [start, now], "seconds": d.seconds}));
    let undone = c.daz("undo", json!({}))?;
    let back = changed(c);
    c.check("one undo takes the expression back (rule D6)",
        at(&undone, "before") == ours("load_content").as_str() && py_eq(&back, &start), json!({"undo": undone}));
    c.check("settings put back after applying a preset (rule D7)", py_eq(at(&after, "settings"), &s.settings),
        at(&after, "settings").clone());
    Ok(())
}

fn properties(c: &mut DazCheck, s: &S4a) -> Step {
    let props = [(s.g9.clone(), "XTranslate"), (s.forearm.clone(), "YRotate")];
    let start = values(&c.state(&props, &[])?);
    let changes = json!([{"node": "Genesis9", "property": "XTranslate", "value": 10},
        {"node": "Genesis9/l_forearm", "property": "YRotate", "value": -200}]);
    let d = c.called("set_properties", json!({"changes": changes}), 90.0);
    let st = c.state(&props, &[])?;
    let rows = list(&d, "changed");
    let now = values(&st);
    let ok = rows.len() == 2 && py_eq(at(&rows[0], "after"), &json!(10)) && truthy(&get(&rows[1], "clamped"))
        && py_eq(at(&rows[1], "after"), at(&rows[1], "min")) && number(at(&rows[1], "min")) > -200.0
        && py_eq(&now, &json!([10, at(&rows[1], "after")])) && at(&st, "undo_caption") == ours("set_properties").as_str();
    c.must("set_properties changes both, the second within its limits (rule D8)", ok,
        json!({"result": d.shown(), "daz": now, "caption": at(&st, "undo_caption")}))?;
    let undone = c.daz("undo", json!({}))?;
    let back = values(&c.state(&props, &[])?);
    c.check("one undo takes both changes back (rule D6)", py_eq(&back, &start), json!({"start": start, "now": back}));
    let caption = at(&c.state(&[], &[])?, "undo_caption").clone();
    let bad = json!([{"node": "Genesis9", "property": "XTranslate", "value": 5},
        {"node": "Genesis9", "property": "NoSuchProperty", "value": 1}]);
    let (ok, text) = c.refused("set_properties", json!({"changes": bad}), "changes[1]");
    let st = c.state(&props, &[])?;
    c.check("a bad change leaves every change undone, with no undo step (rule D8)",
        ok && py_eq(&values(&st), &start) && py_eq(at(&st, "undo_caption"), &caption),
        json!({"error": text, "undo": undone}));
    Ok(())
}

/// Python's `d and d["created"]["id"]`.
fn created_id(d: &Called) -> Value {
    if d.ok() { at(at(&d.d(), "created"), "id").clone() } else { d.data.clone().unwrap_or(Value::Null) }
}

fn ids(id: &Value) -> Vec<Value> {
    if truthy(id) { vec![id.clone()] } else { Vec::new() }
}

fn create(c: &mut DazCheck, s: &mut S4a) -> Step {
    let (ok, text) = c.refused("frame_camera", json!({"nodes": ["Genesis9"]}), "viewport's own view");
    c.check("frame_camera refuses the viewport's own view camera (rule D9)", ok, json!(text));
    let d = c.called("create_node", json!({"kind": "camera", "label": "AI Camera"}), 90.0);
    s.camera = created_id(&d);
    let st = c.state(&[], &ids(&s.camera))?;
    c.must("create_node: a camera (rule D9)",
        d.ok() && at(at(&d.d(), "created"), "path") == "Camera" && get(&node(&st, &s.camera), "cls") == "DzBasicCamera"
            && at(&st, "undo_caption") == ours("create_node").as_str(),
        json!({"result": d.shown()}))?;
    let d = c.called("create_node", json!({"kind": "null", "label": "Pivot"}), 90.0);
    let nid = created_id(&d);
    let st = c.state(&[], &ids(&nid))?;
    let made = node(&st, &nid);
    let made = if truthy(&made) { made } else { json!({}) };
    let position = made.get("position").cloned().unwrap_or_else(|| json!([1]));
    let at_origin = position.as_array().into_iter().flatten().all(|v| number(v).abs() < 1e-6);
    c.check("create_node: a null at the origin (rule D9)",
        d.ok() && get(&made, "cls") == "DzNode" && get(&made, "path") == "Null" && at_origin,
        json!({"result": d.shown(), "daz": made}));
    let light = spot(c)?;
    let undone = c.daz("undo", json!({}))?;
    let st = c.state(&[], &[light.clone(), s.camera.clone()])?;
    c.check("one undo removes the light, the camera stays (rule D6)",
        at(at(&st, "nodes"), &py_str(&light)).is_null() && truthy(at(at(&st, "nodes"), &py_str(&s.camera))),
        json!({"undo": undone}));
    spot(c)?;
    Ok(())
}

fn spot(c: &mut DazCheck) -> Result<Value, Stop> {
    let d = c.called("create_node", json!({"kind": "spot_light", "position": [0, 250, 250], "aim_at": "Genesis9"}),
        90.0);
    let sid = created_id(&d);
    let props = if truthy(&sid) { vec![(sid.clone(), "Photometric Mode")] } else { Vec::new() };
    let st = c.state(&props, &[])?;
    let dd = d.d();
    c.must("create_node: a photometric spot light aimed at the figure (rule D9)",
        d.ok() && at(at(&dd, "created"), "path") == "Spotlight" && *at(&dd, "photometric") == json!(true)
            && at(&dd, "aimed_at") == "Genesis9" && *at(nth(at(&st, "props"), 0), "value") == json!(true),
        json!({"result": d.shown()}))?;
    Ok(sid)
}

fn position(c: &mut DazCheck, camera: &Value) -> Result<Value, Stop> {
    let st = c.state(&[], std::slice::from_ref(camera))?;
    Ok(at(&node(&st, camera), "position").clone())
}

fn frame(c: &mut DazCheck, s: &S4a) -> Step {
    let before = position(c, &s.camera)?;
    let d = c.called("frame_camera", json!({"camera": "Camera", "nodes": ["Genesis9"]}), 90.0);
    let st = c.state(&[], std::slice::from_ref(&s.camera))?;
    let moved = at(&node(&st, &s.camera), "position").clone();
    let viewport = at(&st, "viewport_camera").clone();
    c.must("frame_camera frames the figure and looks through the camera (rule D9)",
        d.ok() && at(&d.d(), "mode") == "frame" && at(&viewport, "name") == "Camera" && !py_eq(&moved, &before)
            && at(&st, "undo_caption") == ours("frame_camera").as_str(),
        json!({"result": d.shown(), "daz": viewport}))?;
    c.daz("undo", json!({}))?;
    let back = position(c, &s.camera)?;
    let near = back
        .as_array()
        .into_iter()
        .flatten()
        .zip(before.as_array().into_iter().flatten())
        .all(|(a, b)| (number(a) - number(b)).abs() < 1e-3);
    c.check("one undo puts the camera back (rule D6)", near,
        json!({"before": before, "framed": moved, "after undo": back}));
    c.called("frame_camera", json!({"camera": "Camera", "nodes": ["Genesis9"]}), 90.0);
    let (ok, text) = c.refused("frame_camera", json!({"camera": "Spotlight", "nodes": ["Genesis9"]}), "mode aim");
    c.check("frame_camera refuses to frame with a light (rule D9)", ok, json!(text));
    let d = c.called("frame_camera", json!({"camera": "Spotlight", "nodes": ["Genesis9"], "mode": "aim"}), 90.0);
    let st = c.state(&[], &[])?;
    c.check("frame_camera aims a light, the viewport keeps its camera (rule D9)",
        d.ok() && at(&d.d(), "mode") == "aim" && at(at(&st, "viewport_camera"), "name") == "Camera",
        json!({"result": d.shown()}));
    Ok(())
}

/// The server's longest wait for a reply past the answer (rule S17).
pub fn default_timeout_s() -> f64 {
    let tools = catalog::tools("daz");
    let info = tools.iter().find(|t| t["name"] == "get_app_info").expect("get_app_info in protocol/tools-daz.json");
    info["_timeout_s"].as_f64().expect("get_app_info's _timeout_s")
}

/// How many colours a PNG has, every `step`-th row and column: 0 for no PNG.
pub fn colours(png: &[u8], row_step: usize, column_step: usize) -> usize {
    png_pixels(png).map_or(0, |(_, _, rows)| {
        rows.iter().step_by(row_step).flat_map(|r| r.iter().step_by(column_step).copied()).collect::<HashSet<_>>().len()
    })
}

fn render(c: &mut DazCheck, s: &S4a) -> Step {
    let before = c.state(&[], &[])?;
    let file = util::slashes(&c.run.join("render-a.png"));
    let d = c.called("render_image",
        json!({"camera": "Camera", "width": 480, "height": 270, "max_seconds": 10, "file": file}), 90.0);
    let after = c.state(&[], &[])?;
    let image = if is_error(&d.r) { json!({}) } else { at(&d.r, "content")[0].clone() };
    let preview = b64decode(get(&image, "data").as_str().unwrap_or_default());
    let written = fs::read(&file).unwrap_or_default();
    let count = colours(&written, 1, 8);
    let record = json!({"result": d.shown(), "seconds": d.seconds, "colours": count});
    c.data.insert("render".into(), record.clone());
    let dd = d.d();
    c.check("render_image renders the camera to the file, within its time (rule D10)",
        d.ok() && png_size(&written) == Some((480, 270)) && jpeg_size(&preview) == Some((480, 270))
            && get(&image, "mimeType") == "image/jpeg" && py_eq(at(&dd, "max_seconds"), &json!(10))
            && number(at(&dd, "seconds")) <= 25.0 && d.seconds < default_timeout_s(),
        record);
    c.check("the picture is not one flat colour", count > 20, json!(count));
    settings_kept(c, &before, &after);
    let dir = py_str(&s.dirs[0]).replace('\\', "/");
    let cases = [(json!({"file": file}), "never overwrites"),
        (json!({"file": format!("{dir}/dbmcp-test.png")}), "content directory"),
        (json!({"camera": "Spotlight"}), "is a light")];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let mut sent = args.clone();
        sent["max_seconds"] = json!(5);
        let (ok, text) = c.refused("render_image", sent, words);
        if !ok {
            wrong.push(json!({"args": args, "got": text}));
        }
    }
    c.check("render_image refuses existing files, content directories and lights (rule D10)", wrong.is_empty(),
        json!(wrong));
    Ok(())
}

fn root_paths(state: &Value) -> Vec<Value> {
    at(state, "roots").as_array().into_iter().flatten().map(|r| at(r, "path").clone()).collect()
}

fn character(c: &mut DazCheck, s: &S4a) -> Step {
    // rule D7, with Daz's prompts on: the "new figure or preset?" question must not come up and wait
    let file = s.characters[0].clone();
    let before = c.state(&[], &[])?;
    let d = c.called("load_content", json!({"path": file, "target": "Genesis9"}), 120.0);
    let after = c.state(&[], &[])?;
    // a character may bring add-ons fitted to the figure (Ty: fibre eyebrows, seen live), never a new figure
    let added = list(&d, "added");
    let dd = d.d();
    let removed = dd.get("removed_total").map_or(0.0, number);
    c.check("a character preset with a target is applied to it, no question asked (rule D7)",
        d.ok() && added.iter().all(|a| py_str(at(a, "path")).starts_with("Genesis9/"))
            && (node_count(&after) - node_count(&before)) as f64 == number(at(&dd, "added_total")) - removed
            && root_paths(&after) == root_paths(&before) && py_eq(at(&after, "settings"), &s.settings),
        json!({"file": file, "result": d.shown(), "seconds": d.seconds}));
    let d = c.called("load_content", json!({"path": file}), 120.0);
    let after = c.state(&[], &[])?;
    let added = list(&d, "added");
    c.check("a character preset without a target loads as a new figure, no question asked (rule D7)",
        added.len() == 1 && at(&added[0], "kind") == "figure" && py_eq(at(&after, "settings"), &s.settings),
        json!({"result": d.shown(), "seconds": d.seconds}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_default_timeout_is_the_servers() {
        assert!(default_timeout_s() > 50.0, "{}", default_timeout_s());
    }

    #[test]
    fn a_created_id_or_what_python_would_give() {
        let called = |data: Option<Value>| Called { r: json!({}), data, text: "t".into(), seconds: 0.0 };
        assert_eq!(created_id(&called(Some(json!({"created": {"id": 7}})))), json!(7));
        assert_eq!(created_id(&called(None)), Value::Null);
        assert_eq!(created_id(&called(Some(json!({})))), json!({}));
        assert_eq!(ids(&json!(7)), vec![json!(7)]);
        assert!(ids(&json!({})).is_empty());
    }
}
