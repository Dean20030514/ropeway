// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The tool definitions sent to clients (spec/tools-<app>.json, the source ropeway.exe embeds): their size, their
//! layout and form, and that changing the wording never changes an argument. Ported from
//! tests/test_tool_definitions.py (plan item 37).
//!
//! Every tools/list is read by the model in each session (Codex, Cursor and dsh load all of it), so it has a budget.
//! tests/tool_schemas.json holds each tool's input schema without its descriptions: a deliberate change to an argument
//! (a new tool, a new option, another default) updates it with
//! `$env:ROPEWAY_UPDATE_SCHEMAS=1; cargo test --package ropeway --test tool_definitions`.
//!
//! The files are laid out as serde_json's pretty printer writes them, two spaces (tool_schemas.json: one), which is
//! what Python's `json.dumps(indent=2, ensure_ascii=False)` wrote before: the two differ only for floats below 1e-4 or
//! from 1e16, which the files do not have.

#[allow(dead_code)] // the server's own; the tests below check its argument check against the definitions
#[path = "../src/catalog.rs"]
mod catalog;
mod common;

use common::truthy;
use dazblender_mailbox::mailbox::APPS;
use dazblender_mailbox::text; // catalog.rs takes it from its crate
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::path::PathBuf;

// compact JSON of tools/list for 2025-06-18 and later clients; plan item 8 cut it from 18,374 and 20,611 characters
// (at least 20%, user decision 2026-12-07) to 14,032 and 16,255; plan item 9 allowed 18,000 and 19,000; for plan
// items 11 to 13 the user raised it to 20,000 and 22,000 (2026-12-07: all four clients now load tools on demand); for
// plan items 19 to 22 to 23,000 and 24,000 (2026-12-07, plan answer K). Plan item 24 shortened the descriptions and
// moved what many tools share into the servers' instructions: 21,748 and 23,977 became 19,376 and 22,256. The user
// had that cut measured by what models read (name, description, input schema; user decision 2026-12-08) and the
// budgets set to the result plus room for item 25's new argument. Ferry 0.4.0's cameras (import_daz_package's and
// send_to_blender's set_camera) took 19,652 and 22,264 to 19,740 and 22,405; the user raised the budgets to fit
// (2026-12-09) rather than cut other tools' text, and again for export_to_blender's all_cameras (19,826; 16,376 read).
// Ferry 0.4.0's lights and world (all_lights, set_world) took them to 19,949 and 22,535 (16,499 and 18,952 read); the
// user raised the budgets again (2026-12-09). For plan items 29d and 31-35 the user chose to raise them by what each
// item measures (2026-12-11, plan answer X): item 29d's wait_for_job cancel took Daz to 20,096 (16,645 read); item 31's
// clothing smoothing, face_groups and content_type took Blender to 23,382 (19,799 read). Item 33's shape groups and
// shape switch took Daz to 20,244 (16,793 read, +148) and Blender to 23,495 (19,912 read, +113). Item 34's cameras
// back to Daz (load_from_blender's cameras and set_camera, export_to_daz's cameras) took Daz to 20,548 (17,097 read,
// +304) and Blender to 23,819 (20,236 read, +324). Item 46's wait_for_job cancel (long Cycles renders stop) took
// Blender to 24,011 (20,427 read, +192). Item 51's apply_motion (motion files onto a figure) took Blender to 25,246
// (21,527 read, +1,235).
const BUDGET: [(&str, usize); 2] = [("daz", 20550), ("blender", 25250)];
// what models read of each tool: 18,298 and 20,394 before plan item 24, 15,926 and 18,673 after; 18,822 for Blender
// with set_camera
const VISIBLE_BUDGET: [(&str, usize); 2] = [("daz", 17100), ("blender", 21530)];
const CLAUDE_CODE_DESCRIPTION_LIMIT: usize = 4096; // Claude Code cuts longer descriptions and searches only this much
// dsh registers these servers with toolLoading: on-demand (plan item 14): its prompt lists each tool by the first line
// of its description, cut to 157 characters and "..." past 160 (deepseek-harness mcp-client tool-loading.ts, 2026-12),
// so a description's first sentence has to fit in 157 and say on its own what the tool does
const CATALOG_LINE: usize = 160;
const CATALOG_CUT: usize = 157;
// confirming tools (S16) of which only the calls that apply need the preview and the token: the others run at once, so
// Claude Code is not asked before every call (no requiresUserInteraction in _meta; rule B20)
const TOKEN_FOR_APPLY: [&str; 1] = ["set_modifiers"];

fn apps() -> impl Iterator<Item = &'static str> {
    APPS.iter().map(|(app, _)| *app)
}

fn path_of(app: &str) -> PathBuf {
    common::repo().join("spec").join(format!("tools-{app}.json"))
}

fn snapshot() -> PathBuf {
    common::repo().join("tests").join("tool_schemas.json")
}

fn data(app: &str) -> Value {
    serde_json::from_str(&std::fs::read_to_string(path_of(app)).expect("spec/tools-<app>.json")).unwrap()
}

/// The tool definitions of the server for `app`, in their order, with our "_" keys.
fn tools(app: &str) -> Vec<Value> {
    data(app)["tools"].as_array().expect("tools").clone()
}

/// `value` as serde_json's pretty printer writes it, with `indent` spaces a level, and a final newline. (A line of it
/// starts with its indentation: strings have no raw line breaks.)
fn pretty(value: &Value, indent: usize) -> String {
    let mut out = String::new();
    for line in serde_json::to_string_pretty(value).unwrap().split('\n') {
        let levels = (line.len() - line.trim_start_matches(' ').len()) / 2;
        out.push_str(&" ".repeat(levels * indent));
        out.push_str(line.trim_start_matches(' '));
        out.push('\n');
    }
    out
}

fn chars(text: &str) -> usize {
    text.chars().count()
}

/// The first sentence: up to the first `.`, `!` or `?` followed by white space or the end, not ending "e.g" or "i.e"
/// (`(?<!e\.g)(?<!i\.e)[.!?](?=\s|$)`).
fn first_sentence(description: &str) -> &str {
    for (i, c) in description.char_indices() {
        if !matches!(c, '.' | '!' | '?') || description[..i].ends_with("e.g") || description[..i].ends_with("i.e") {
            continue;
        }
        let end = i + c.len_utf8();
        if description[end..].chars().next().is_none_or(char::is_whitespace) {
            return &description[..end];
        }
    }
    description
}

/// The text of a description dsh's on-demand catalog shows (before the "..." it adds when it cuts).
fn catalog_text(description: &str) -> String {
    let first = description.trim().split('\n').next().unwrap_or("");
    let line = first.split_whitespace().collect::<Vec<_>>().join(" ");
    if chars(&line) <= CATALOG_LINE { line } else { line.chars().take(CATALOG_CUT).collect() }
}

fn without_descriptions(value: &Value) -> Value {
    match value {
        Value::Object(map) => {
            Value::Object(map.iter().filter(|(k, _)| *k != "description").map(|(k, v)| (k.clone(), without_descriptions(v))).collect())
        }
        Value::Array(items) => Value::Array(items.iter().map(without_descriptions).collect()),
        other => other.clone(),
    }
}

fn schemas() -> Value {
    let mut out = Map::new();
    for app in apps() {
        let tools: Map<String, Value> = tools(app)
            .iter()
            .map(|t| (t["name"].as_str().unwrap().to_string(), without_descriptions(&t["inputSchema"])))
            .collect();
        out.insert(app.into(), Value::Object(tools));
    }
    Value::Object(out)
}

/// The definition as tools/list sends it to a 2025-06-18 or later client: without our "_" keys (MCP's `_meta` stays),
/// its title at the top level only (rule S9).
fn public(definition: &Value) -> Value {
    let mut out: Map<String, Value> =
        definition.as_object().unwrap().iter().filter(|(k, _)| !k.starts_with('_') || *k == "_meta").map(|(k, v)| (k.clone(), v.clone())).collect();
    if let Some(annotations) = out.get_mut("annotations").and_then(Value::as_object_mut) {
        annotations.shift_remove("title");
    }
    Value::Object(out)
}

fn listed(app: &str) -> String {
    serde_json::to_string(&tools(app).iter().map(public).collect::<Vec<_>>()).unwrap()
}

/// What clients give the model of each tool: name, description and input schema (annotations and the title are for
/// the client).
fn visible(app: &str) -> String {
    let tools: Vec<Value> = tools(app)
        .iter()
        .map(|t| json!({"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}))
        .collect();
    serde_json::to_string(&tools).unwrap()
}

/// What `common::tool_with` (until plan item 37 tests/tooldefs.py's `tool()`) builds from a definition's own fields.
fn rebuild(t: &Map<String, Value>) -> Result<Value, String> {
    let field = |k: &str| t.get(k).cloned().ok_or_else(|| format!("KeyError({k:?})"));
    let (name, title, description) = (field("name")?, field("title")?, field("description")?);
    let empty = Map::new();
    let ann = t.get("annotations").and_then(Value::as_object).unwrap_or(&empty);
    let schema = t.get("inputSchema").and_then(Value::as_object).unwrap_or(&empty);
    let confirm = t.get("_confirm").cloned().unwrap_or(Value::Null);
    let mut props = schema.get("properties").and_then(Value::as_object).cloned().unwrap_or_default();
    if truthy(&confirm) {
        props.shift_remove("confirm"); // tool() adds it
    }
    let timeout_s = match t.get("_timeout_s") {
        Some(Value::Number(n)) => n.as_f64().unwrap(),
        Some(Value::Bool(b)) => f64::from(u8::from(*b)),
        Some(Value::String(s)) => s.trim().parse::<f64>().map_err(|_| format!("ValueError(float({s:?}))"))?,
        other => return Err(format!("TypeError(float({}))", other.map_or("None".into(), Value::to_string))),
    };
    let hint = |k: &str| ann.get(k).cloned().unwrap_or(Value::Null);
    let (mut read_only, mut destructive, mut idempotent) = (hint("readOnlyHint"), hint("destructiveHint"), hint("idempotentHint"));
    let mut rebuilt_schema = Map::new();
    rebuilt_schema.insert("type".into(), json!("object"));
    if truthy(&confirm) {
        props.insert("confirm".into(), json!({"type": "string", "maxLength": 64}));
        (read_only, destructive, idempotent) = (json!(false), json!(true), json!(false));
    }
    rebuilt_schema.insert("properties".into(), Value::Object(props));
    rebuilt_schema.insert("additionalProperties".into(), json!(false));
    if let Some(required) = schema.get("required").filter(|r| truthy(r)) {
        rebuilt_schema.insert("required".into(), required.clone());
    }
    let mut out = json!({
        "name": name, "title": title, "description": description, "inputSchema": rebuilt_schema,
        "annotations": {"title": title, "readOnlyHint": read_only, "destructiveHint": destructive,
            "idempotentHint": idempotent, "openWorldHint": false},
        "_runs": t.get("_runs").cloned().unwrap_or(Value::Null), "_timeout_s": timeout_s, "_confirm": confirm,
        "_detach": t.get("_detach").cloned().unwrap_or(Value::Null),
    });
    if t.get("_stop").is_some_and(truthy) {
        out["_stop"] = json!(true);
    }
    if truthy(&confirm) {
        out["_meta"] = json!({"anthropic/requiresUserInteraction": true});
    }
    Ok(out)
}

/// How the definition `t` differs from what `common::tool_with` builds from its own fields, with rule S18's
/// `_export` naming an app tool of the same server; empty when it has the server's form.
fn form_problems(t: &Value, tools: &[Value]) -> Vec<String> {
    let t = t.as_object().expect("a definition is an object");
    let mut rebuilt = match rebuild(t) {
        Ok(Value::Object(r)) => r,
        Ok(_) => unreachable!(),
        Err(e) => return vec![format!("cannot rebuild it: {e}")],
    };
    let mut problems = Vec::new();
    let name = t.get("name").and_then(Value::as_str).unwrap_or_default();
    if TOKEN_FOR_APPLY.contains(&name) {
        rebuilt.shift_remove("_meta");
    }
    if let Some(export) = t.get("_export") {
        rebuilt.insert("_export".into(), export.clone());
        let first = tools.iter().find(|x| &x["name"] == export);
        if first.is_none_or(|f| f["_runs"] != "app") || t.get("_runs") != Some(&json!("local")) {
            problems.push(format!("_export {export} must name an app tool of this server, from a local tool"));
        }
    }
    let runs = t.get("_runs");
    if !["server", "local", "app"].iter().any(|r| runs == Some(&json!(r))) {
        problems.push(format!("_runs {runs:?} must be server, local or app"));
    }
    let timeout = t.get("_timeout_s");
    if !timeout.and_then(Value::as_f64).is_some_and(|s| s > 0.0) {
        problems.push(format!("_timeout_s {timeout:?} must be a positive number"));
    }
    for k in ["_confirm", "_detach"] {
        if !t.get(k).is_some_and(Value::is_boolean) {
            problems.push(format!("{k} {:?} must be true or false", t.get(k)));
        }
    }
    let keys: BTreeSet<&String> = t.keys().chain(rebuilt.keys()).collect();
    for k in keys {
        if t.get(k) != rebuilt.get(k) {
            problems.push(format!("{k}: {:?}, where tool_with() gives {:?}", t.get(k), rebuilt.get(k)));
        }
    }
    problems
}

#[test]
fn arguments_match_the_snapshot() {
    let current = schemas();
    if std::env::var_os("ROPEWAY_UPDATE_SCHEMAS").is_some_and(|v| v == "1") {
        std::fs::write(snapshot(), pretty(&current, 1)).expect("writing tests/tool_schemas.json");
        println!("wrote {}", snapshot().display());
        return;
    }
    let saved: Value = serde_json::from_str(&std::fs::read_to_string(snapshot()).expect("tests/tool_schemas.json")).unwrap();
    for app in apps() {
        let names = |v: &Value| v[app].as_object().unwrap().keys().cloned().collect::<Vec<_>>();
        assert_eq!(names(&current), names(&saved), "{app}: tools differ from {}", snapshot().display());
        for (name, schema) in current[app].as_object().unwrap() {
            assert_eq!(schema, &saved[app][name], "{app}.{name}: arguments differ from the snapshot");
        }
    }
}

#[test]
fn snapshot_comparison_catches_a_changed_default() {
    // negative control: the comparison above sees a default that changed and ignores reworded descriptions
    let current = schemas();
    let mut changed = current.clone();
    changed["daz"]["get_scene_summary"]["properties"]["max_nodes"]["default"] = json!(201);
    assert_ne!(changed, current);
    let mut reworded = tools("daz");
    reworded[3]["inputSchema"]["properties"]["max_nodes"]["description"] = json!("Anything.");
    let name = reworded[3]["name"].as_str().unwrap();
    assert_eq!(without_descriptions(&reworded[3]["inputSchema"]), current["daz"][name]);
}

#[test]
fn files_keep_their_layout() {
    // plan item 30.4: spec/tools-<app>.json are the source, edited by hand; ropeway.exe embeds them. One layout keeps
    // diffs small, and a duplicate key (the reader keeps the last) shows up here
    for app in apps() {
        let written = std::fs::read_to_string(path_of(app)).unwrap();
        let data: Value = serde_json::from_str(&written).unwrap();
        assert!(written == pretty(&data, 2), "spec/tools-{app}.json: lay it out as serde_json's pretty printer does");
        assert_eq!(data.as_object().unwrap().keys().collect::<Vec<_>>(), ["app", "instructions", "tools"]);
        assert_eq!(data["app"], app);
    }
}

#[test]
fn the_layout_check_sees_a_duplicate_key_and_another_indent() {
    // negative control for the test above
    let written = std::fs::read_to_string(path_of("daz")).unwrap();
    let twice = written.replacen("\"app\": \"daz\",", "\"app\": \"blender\",\n  \"app\": \"daz\",", 1);
    assert_ne!(twice, written);
    assert_ne!(twice, pretty(&serde_json::from_str(&twice).unwrap(), 2));
    let data: Value = serde_json::from_str(&written).unwrap();
    assert_ne!(pretty(&data, 4), written);
}

#[test]
fn definitions_have_the_servers_form() {
    // what tool_with() builds and the server relies on (the annotations, additionalProperties, a confirm tool's
    // token and _meta, rule S18's _export), now that nothing builds the files
    for app in apps() {
        let tools = tools(app);
        let names: Vec<&str> = tools.iter().map(|t| t["name"].as_str().unwrap()).collect();
        assert_eq!(names.len(), names.iter().collect::<BTreeSet<_>>().len(), "{app}: a tool name twice");
        for t in &tools {
            assert_eq!(form_problems(t, &tools), Vec::<String>::new(), "{app}.{}", t["name"]);
        }
    }
}

#[test]
fn form_check_sees_a_broken_definition() {
    // negative control: each of these hand edits is reported
    let tools = tools("blender");
    let named = |t: &Value| t["name"].as_str().unwrap().to_string();
    let zap = tools.iter().find(|t| t["_confirm"] == true && !TOKEN_FOR_APPLY.contains(&named(t).as_str())).unwrap();
    let apply = tools.iter().find(|t| TOKEN_FOR_APPLY.contains(&named(t).as_str())).unwrap();
    let send = tools.iter().find(|t| t.get("_export").is_some()).unwrap();
    type Edit = fn(&mut Value);
    let edits: [(&Value, Edit); 11] = [
        (zap, |t| {
            t.as_object_mut().unwrap().shift_remove("_meta");
        }),
        (zap, |t| {
            t["inputSchema"]["properties"].as_object_mut().unwrap().shift_remove("confirm");
        }),
        (zap, |t| t["annotations"]["readOnlyHint"] = json!(true)),
        (apply, |t| t["_meta"] = json!({"anthropic/requiresUserInteraction": true})),
        (send, |t| t["_export"] = json!("no_such_tool")),
        (&tools[0], |t| {
            t["inputSchema"].as_object_mut().unwrap().shift_remove("additionalProperties");
        }),
        (&tools[0], |t| t["annotations"]["title"] = json!("Another")),
        (&tools[0], |t| t["_runs"] = json!("elsewhere")),
        (&tools[0], |t| t["_timeout_s"] = json!(-1)),
        (&tools[0], |t| t["_detach"] = json!(1)),
        (&tools[0], |t| t["_extra"] = json!(1)),
    ];
    for (original, edit) in edits {
        let mut broken = original.clone();
        edit(&mut broken);
        assert_ne!(form_problems(&broken, &tools), Vec::<String>::new(), "{}", broken["name"]);
    }
}

/// What the server says about `arguments` for a Blender tool before the request reaches Blender (rules S9, S10).
fn refused(tool: &str, arguments: Value) -> Vec<String> {
    let tools = tools("blender");
    let definition = tools.iter().find(|t| t["name"] == tool).unwrap_or_else(|| panic!("no tool {tool}"));
    catalog::check_arguments(&definition["inputSchema"], &arguments, "")
}

#[test]
fn the_blender_tools_take_what_their_rules_allow() {
    // rules B8, B10, B13, B14, B20 and B21
    let wear = |more: Value| {
        let mut all = json!({"content_dir": "C:/Lib", "figure": "Genesis 9"});
        all.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
        all
    };
    for (tool, arguments) in [
        ("get_object_details", json!({"object": "Cube", "max_items": 5})),
        ("import_daz_package", json!({"manifest": "C:/p/manifest.json", "subdivision": false})),
        ("set_material", json!({"material": "Red", "base_color": [1, 0, 0]})),
        ("set_material", json!({"material": "Red", "base_color": [1, 0, 0, 0.5]})),
        ("set_material", json!({"material": "Red", "base_color": "#ff8800", "objects": ["Cube"], "slot": 0})),
        ("create_object", json!({"kind": "cube", "size": 0.5, "location": [0, 0, 1]})),
        ("set_properties", json!({"changes": [{"object": "Cube", "path": "location[2]", "value": 1.5},
            {"path": "render.engine", "value": "CYCLES"}, {"object": "Cube", "path": "parent", "value": null}]})),
        ("export_to_daz", json!({"content_dir": "C:/Lib", "shape_keys": ["Belly"], "pose": true, "map_size": 1024,
            "replace": true})),
        ("export_to_daz", json!({"content_dir": "C:/Lib", "pose": true, "animation": true, "frame_start": 0,
            "frame_end": 29})),
        ("export_to_daz", wear(json!({"smoothing": false}))),
        ("export_to_daz", wear(json!({"smoothing": true}))),
        ("export_to_daz", wear(json!({"smoothing": {}}))),
        ("export_to_daz", wear(json!({"smoothing": {"type": "generic", "iterations": 100, "collide": false,
            "collision_iterations": 0}}))),
        ("export_to_daz", wear(json!({"face_groups": "blender", "content_type": "Follower/Wardrobe/Outerwear/Top"}))),
        ("set_modifiers", json!({"object": "Cube", "confirm": "ab12", "changes": [
            {"op": "add", "type": "SUBSURF", "modifier": "Sub", "settings": {"levels": 2}, "index": 0},
            {"op": "apply", "modifier": "Sub"}]})),
        ("edit_shader", json!({"material": "Skin"})),
        ("edit_shader", json!({"material": "Skin", "allow_shared": true, "ops": [
            {"op": "add", "node": "M", "type": "ShaderNodeMath"},
            {"op": "set_input", "node": "M", "socket": "Value", "value": 0.5},
            {"op": "set_property", "node": "Image Texture", "property": "image", "value": "C:/t.png"},
            {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]}]})),
    ] {
        assert_eq!(refused(tool, arguments.clone()), Vec::<String>::new(), "{tool} {arguments}");
    }
}

#[test]
fn the_blender_tools_refuse_what_their_rules_do_not_allow() {
    let many = |n: usize, op: Value| Value::Array(vec![op; n]);
    for (tool, arguments, message) in [
        ("get_object_details", json!({"object": "x".repeat(256)}), "argument \"object\" must have at most 255 characters"),
        ("import_daz_package", json!({}), "missing argument \"manifest\""),
        ("set_material", json!({"material": "Red", "base_color": "#zz0000"}), "argument \"base_color\" must match"),
        ("set_material", json!({"material": "Red", "base_color": [1, 0]}), "argument \"base_color\" must have at least 3 items"),
        ("set_material", json!({"material": "Red", "base_color": [2, 0, 0]}), "argument \"base_color[0]\" must be at most 1"),
        ("set_material", json!({"material": "Red", "roughness": 1.5}), "argument \"roughness\" must be at most 1"),
        ("set_material", json!({"base_color": [1, 0, 0]}), "missing argument \"material\""),
        ("create_object", json!({"kind": "cube", "size": 0}), "argument \"size\" must be more than 0"),
        ("create_object", json!({"kind": "torus"}), "argument \"kind\" must be one of"),
        ("set_properties", json!({"changes": [{"object": "Cube", "path": "location"}]}), "missing argument \"changes[0].value\""),
        ("set_properties", json!({"changes": []}), "argument \"changes\" must have at least 1 items"),
        ("check_scene", json!({"checks": ["everything"]}), "argument \"checks[0]\" must be one of"),
        ("render_image", json!({"max_seconds": 3601}), "argument \"max_seconds\" must be at most 3600"),
        ("export_to_daz", json!({"content_dir": "C:/Lib", "map_size": 300}), "argument \"map_size\" must be one of"),
        ("export_to_daz", json!({"content_dir": "C:/Lib", "projection": "cape"}), "argument \"projection\" must be one of"),
        ("export_to_daz", json!({"content_dir": "C:/Lib", "shape_keys": []}), "argument \"shape_keys\" must have at least 1 items"),
        ("export_to_daz", json!({"frame_start": -1}), "argument \"frame_start\" must be at least 0"),
        ("export_to_daz", json!({"frame_end": 2.5}), "argument \"frame_end\" must be a integer"),
        ("export_to_daz", json!({"smoothing": "off"}), "argument \"smoothing\" must be a "),
        ("export_to_daz", json!({"smoothing": 0}), "argument \"smoothing\" must be a "),
        ("export_to_daz", json!({"smoothing": {"iterations": 0}}), "argument \"smoothing.iterations\" must be at least 1"),
        ("export_to_daz", json!({"smoothing": {"collision_iterations": 101}}),
            "argument \"smoothing.collision_iterations\" must be at most 100"),
        ("export_to_daz", json!({"smoothing": {"type": "catmull_clark"}}), "argument \"smoothing.type\" must be one of"),
        ("export_to_daz", json!({"smoothing": {"weight": 0.5}}), "unknown argument \"smoothing.weight\""),
        ("export_to_daz", json!({"face_groups": "daz"}), "argument \"face_groups\" must be one of"),
        ("export_to_daz", json!({"content_type": "Prop"}), "argument \"content_type\" must match"),
        ("export_to_daz", json!({"content_type": format!("Follower/Wardrobe/{}", "x".repeat(90))}),
            "argument \"content_type\" must have at most"),
        ("set_modifiers", json!({"object": "Cube"}), "missing argument \"changes\""),
        ("set_modifiers", json!({"object": "Cube", "changes": [{"op": "rename", "modifier": "Sub"}]}),
            "argument \"changes[0].op\" must be one of"),
        ("set_modifiers", json!({"object": "Cube", "changes": [{"op": "remove", "name": "Sub"}]}),
            "unknown argument \"changes[0].name\""),
        ("set_modifiers", json!({"object": "Cube", "changes": many(33, json!({"op": "apply"}))}),
            "argument \"changes\" must have at most 32 items"),
        ("edit_shader", json!({"material": "Skin", "ops": [{"op": "copy", "node": "M"}]}), "argument \"ops[0].op\" must be one of"),
        ("edit_shader", json!({"material": "Skin", "ops": [{"op": "add", "node": "M", "location": [0, 0]}]}),
            "unknown argument \"ops[0].location\""),
        ("edit_shader", json!({"material": "Skin", "ops": many(65, json!({"op": "remove", "node": "M"}))}),
            "argument \"ops\" must have at most 64 items"),
        ("edit_shader", json!({"ops": []}), "missing argument \"material\""),
    ] {
        let said = refused(tool, arguments.clone());
        assert!(said.iter().any(|m| m.starts_with(message)), "{tool} {arguments}: {said:?}, not {message:?}");
    }
}

#[test]
fn budget() {
    for ((app, limit), (_, visible_limit)) in BUDGET.iter().zip(VISIBLE_BUDGET) {
        let size = chars(&listed(app));
        assert!(size <= *limit, "{app} tools/list is {size} characters, over its budget of {limit}");
        let size = chars(&visible(app));
        assert!(size <= visible_limit, "{app}: models read {size} characters of its tools");
        for t in tools(app) {
            assert!(chars(t["description"].as_str().unwrap()) <= CLAUDE_CODE_DESCRIPTION_LIMIT, "{}", t["name"]);
        }
    }
}

#[test]
fn the_sizes_are_counted_as_before() {
    // the port counts what tests/test_tool_definitions.py counted (measured 2026-12-17 on the same files): a change of
    // the definitions changes these with the budget's comment. Root plan item 70: the menu "DazBlenderMCP" (13
    // characters) that run_daz_script's description names became "Ropeway" (7), 6 fewer in both of daz's. Item 71: the
    // sidebar tab "MCP" became "Ropeway", 4 more, and what only another extension's version decided went out of four
    // descriptions, 140 fewer (31 + 42 + 15 + 15 + 37), 136 fewer in both of blender's
    // Item 73: the product's name in five descriptions and two default folders, and the version notes 0.2.0+ to 0.4.0+
    // out of export_to_blender's, 56 fewer in both of daz's (6 + 9 + 8 + 6 + 26 + 9 - 8), 18 fewer in blender's (9 + 9)
    // Item 84: export_to_blender's `simulate` and what it does, 58 more in both of daz's after what its answers and the
    // other sentences say anyway went out
    // Item 93: a node is named Genesis9, without the space, in set_properties' example: 1 fewer in both of daz's
    let sizes: Vec<usize> = apps().flat_map(|app| [chars(&listed(app)), chars(&visible(app))]).collect();
    assert_eq!(sizes, [20543, 17092, 25092, 21373]);
}

#[test]
fn first_sentence_fits_the_on_demand_catalog() {
    let mut long = Vec::new();
    for app in apps() {
        for t in tools(app) {
            let description = t["description"].as_str().unwrap();
            let first = first_sentence(description);
            if !(first.chars().next().is_some_and(char::is_uppercase) && catalog_text(description).starts_with(first)) {
                long.push(format!("{app}.{} ({}): {first}", t["name"], chars(first)));
            }
        }
    }
    assert_eq!(long, Vec::<String>::new(), "first sentences dsh's on-demand catalog would cut");
}

#[test]
fn catalog_text_cuts_as_dsh_does() {
    // negative control: a first sentence of 158 characters is cut (the "..." dsh adds must not pass for its full stop);
    // 157 fits; a description of 160 is shown whole, and only its first line
    let head = format!("Do {}.", "x".repeat(153));
    assert_eq!(head.len(), 157);
    assert!(catalog_text(&format!("{head} More words follow here.")).starts_with(&head));
    let longer = format!("Do x{}", &head[3..]);
    assert!(!catalog_text(&format!("{longer} More words follow here.")).starts_with(&longer));
    let whole = format!("Do {}.", "x".repeat(156));
    assert_eq!(catalog_text(&whole), whole);
    assert_eq!(catalog_text("Short.\nSecond line."), "Short.");
    assert_eq!(first_sentence("Set a value, e.g. 5. Then more."), "Set a value, e.g. 5.");
}
