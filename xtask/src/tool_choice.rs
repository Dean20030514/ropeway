// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask tool-choice-check --label before|after [--model <alias>] [--tools-file <saved tools/list>]`: plan
//! item 8's acceptance, does a model still pick the right tools and arguments from our tool definitions? (It replaced
//! tools/tool_choice_check.py, plan item 36.)
//!
//! Gives `claude -p` the instructions and tools/list of both servers and typical requests (in Chinese, as users write
//! them), asks for the tool calls it would make (nothing is executed), then checks every call against our argument
//! schemas (the server's own checks, rust/src/catalog.rs) and each request's expectations. Run it before and after a
//! change to the descriptions and compare the scores. A value written as the instructions' placeholder for an earlier
//! call's result ('<from call N...>', N an earlier call) is not held against the schema, and d1 and b2 accept one
//! where it says what the request asks (plan item 22, user decision).
//!
//! Uses a small amount of Claude usage; touches no MCP configuration (no MCP servers, no built-in tools, run from a
//! temporary folder). The record goes to work/tool-choice/<time>-<label>.json. Exit code 0 = every request passed.
//! `--rescore <record>` scores the calls of a recorded run again, without Claude, and prints where the scores differ.

use crate::catalog;
use crate::util::{self, TempDir, take_value};
use crate::win;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

// ---- reading calls the way the Python scorer did: a missing key or a wrong type is None, "the test raised" ----

type Args = Map<String, Value>;

fn empty() -> &'static Args {
    static EMPTY: std::sync::OnceLock<Args> = std::sync::OnceLock::new();
    EMPTY.get_or_init(Map::new)
}

/// A call's arguments (an empty object when they are missing or not an object).
fn args(call: &Value) -> &Args {
    call.get("arguments").and_then(Value::as_object).unwrap_or(empty())
}

/// Python's truth of a JSON value.
fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// `str(value or "").replace("\\", "/").lower()`.
fn text(v: Option<&Value>) -> String {
    let s = match v {
        Some(v) if truthy(v) => crate::text::plain(v),
        _ => String::new(),
    };
    s.replace('\\', "/").to_lowercase()
}

/// A number as Python compares it (True is 1).
fn num(v: Option<&Value>) -> Option<f64> {
    match v? {
        Value::Number(n) => n.as_f64(),
        Value::Bool(b) => Some(f64::from(u8::from(*b))),
        _ => None,
    }
}

fn is(v: Option<&Value>, n: f64) -> bool {
    num(v) == Some(n)
}

fn get<'a>(a: &'a Args, key: &str) -> Option<&'a Value> {
    a.get(key)
}

/// `a[key]`: None (Python's KeyError) when it is missing.
fn at<'a>(a: &'a Args, key: &str) -> Option<&'a Value> {
    a.get(key)
}

fn obj(v: Option<&Value>) -> Option<&Args> {
    v?.as_object()
}

/// `(v or {})` read as an object: None when it is something else.
fn obj_or_empty(v: Option<&Value>) -> Option<&Args> {
    match v {
        Some(v) if truthy(v) => v.as_object(),
        _ => Some(empty()),
    }
}

fn list(v: Option<&Value>) -> Option<&Vec<Value>> {
    v?.as_array()
}

fn calls_of<'a>(calls: &'a [Value], server: &str) -> Vec<&'a Value> {
    calls.iter().filter(|c| c["server"] == server).collect()
}

type Test<'t> = &'t dyn Fn(&Args) -> Option<bool>;

/// Index of the first call of `tool` after position `after` whose arguments pass `test`.
fn find(calls: &[&Value], tool: &str, test: Test, after: Option<usize>) -> Option<usize> {
    calls.iter().enumerate().find_map(|(i, c)| {
        (after.is_none_or(|a| i > a) && c["tool"] == tool && test(args(c)) == Some(true)).then_some(i)
    })
}

fn any_call(calls: &[&Value], tool: &str, test: Test) -> bool {
    find(calls, tool, test, None).is_some()
}

/// True when the (tool, test) steps occur in this order (other calls may come between).
fn in_order(calls: &[&Value], steps: &[(&str, Test)]) -> bool {
    let mut at = None;
    for (tool, test) in steps {
        match find(calls, tool, *test, at) {
            Some(i) => at = Some(i),
            None => return false,
        }
    }
    true
}

/// The instructions let a value that an earlier call's result gives be written as '<from call N...>' (N counted from 1
/// over the request's calls, whatever the server): the 0-based index of that call when `value` is such a placeholder
/// in the call at 0-based index `at` and N names an earlier call.
fn placeholder_from(value: Option<&Value>, at: usize) -> Option<usize> {
    let s = value?.as_str()?.trim_start().strip_prefix('<')?.trim_start();
    let rest = s.get(..10).filter(|p| p.eq_ignore_ascii_case("from call "))?;
    let digits: String = s[rest.len()..].chars().take_while(char::is_ascii_digit).collect();
    let after = s[rest.len() + digits.len()..].chars().next();
    if digits.is_empty() || after.is_some_and(|c| c.is_alphanumeric() || c == '_') {
        return None;
    }
    let n: usize = digits.parse().ok()?;
    (1..=at).contains(&n).then(|| n - 1)
}

/// The value at an argument path as the argument checks name it (changes[0].value).
fn value_at<'a>(arguments: &'a Args, path: &str) -> Option<&'a Value> {
    let mut steps: Vec<(String, Option<usize>)> = Vec::new();
    let mut name = String::new();
    let mut chars = path.chars().peekable();
    while let Some(c) = chars.next() {
        match c {
            '.' | '[' | ']' => {
                if !name.is_empty() {
                    steps.push((std::mem::take(&mut name), None));
                }
                if c == '[' {
                    let digits: String = std::iter::from_fn(|| chars.next_if(char::is_ascii_digit)).collect();
                    steps.push((String::new(), Some(digits.parse().ok()?)));
                }
            }
            _ => name.push(c),
        }
    }
    if !name.is_empty() {
        steps.push((name, None));
    }
    let mut value: Option<&Value> = None;
    for (i, (name, index)) in steps.iter().enumerate() {
        value = match (i, index) {
            (0, None) => arguments.get(name.as_str()),
            (0, Some(_)) => None,
            (_, Some(n)) => value?.as_array()?.get(*n),
            (_, None) => value?.as_object()?.get(name.as_str()),
        };
    }
    value
}

fn reads_upper_arm(call: &Value) -> bool {
    matches!(call["tool"].as_str(), Some("get_node_details" | "find_properties"))
        && text(get(args(call), "node")).contains("upperarm")
}

/// d1: a set_properties call turning the left upper arm's rotation by 45 degrees. The value is a number, or a
/// placeholder (saying 45) from an earlier call that read that bone; the property a rotation's name, or a placeholder
/// (saying it is a rotation) from such a read.
fn raised_45(calls: &[Value]) -> Option<bool> {
    for (i, c) in calls.iter().enumerate() {
        if c["server"] != "daz" || c["tool"] != "set_properties" {
            continue;
        }
        let empty = Vec::new();
        for ch in list(get(args(c), "changes")).unwrap_or(&empty) {
            let ch = ch.as_object()?;
            if !text(get(ch, "node")).contains("upperarm") {
                continue;
            }
            let prop = get(ch, "property");
            let source = placeholder_from(prop, i);
            let named = prop.map_or_else(|| "None".to_string(), crate::text::plain).ends_with("Rotate");
            if !(named || source.is_some_and(|s| reads_upper_arm(&calls[s])) && text(prop).contains("rotat")) {
                continue;
            }
            let value = get(ch, "value");
            if value.is_some_and(Value::is_number) && num(value).is_some_and(|v| v.abs() == 45.0) {
                return Some(true);
            }
            let source = placeholder_from(value, i);
            if source.is_some_and(|s| reads_upper_arm(&calls[s])) && value.map(crate::text::plain)?.contains("45") {
                return Some(true);
            }
        }
    }
    Some(false)
}

/// b2: rename_items with dry_run true whose renames all start from a Cube name, given as a list, or as a
/// placeholder (saying Cube and Box) from an earlier get_scene_summary; and no rename that is not a dry run.
fn renamed_cube_dry(calls: &[Value]) -> Option<bool> {
    let mut ok = false;
    for (i, c) in calls.iter().enumerate() {
        if c["server"] != "blender" || c["tool"] != "rename_items" {
            continue;
        }
        let a = args(c);
        if get(a, "dry_run") != Some(&Value::Bool(true)) {
            return Some(false);
        }
        let renames = get(a, "renames");
        if let Some(items) = list(renames) {
            let all = items.iter().map(|r| r.as_object().map(|r| text(get(r, "from")).contains("cube")))
                .collect::<Option<Vec<bool>>>()?;
            ok = ok || !items.is_empty() && all.iter().all(|x| *x);
        } else {
            let source = placeholder_from(renames, i);
            ok = ok || source.is_some_and(|s| calls[s]["tool"] == "get_scene_summary")
                && text(renames).contains("cube") && text(renames).contains("box");
        }
    }
    Some(ok)
}

fn light_aimed(calls: &[&Value]) -> Option<bool> {
    let Some(made) = find(calls, "create_node", &|a| Some(at(a, "kind")? == "spot_light"), None) else {
        return Some(false);
    };
    let aimed = text(obj(calls[made].get("arguments"))?.get("aim_at")).contains("genesis 9");
    Some(aimed || find(calls, "frame_camera", &|a| Some(get(a, "mode") == Some(&json!("aim"))), Some(made)).is_some())
}

fn red_metal(a: &Args) -> Option<bool> {
    let color = get(a, "base_color");
    let red = match color {
        Some(Value::String(s)) => {
            let s = s.to_lowercase();
            s.starts_with("#f") || s.starts_with("#e")
        }
        _ => {
            let c = list(color)?;
            num(c.first())? >= 0.5 && num(c.get(1))? <= 0.3 && num(c.get(2))? <= 0.3
        }
    };
    let metallic = match get(a, "metallic") {
        None => 0.0,
        v => num(v)?,
    };
    Some(at(a, "material")? == "RedMetal" && at(a, "objects")? == &json!(["Cube"]) && red && metallic >= 0.8)
}

/// The Cube's set_properties changes, path (without spaces, ' as ") to value.
fn cube_paths(a: &Args) -> Option<Map<String, Value>> {
    let mut paths = Map::new();
    for c in list(at(a, "changes"))? {
        let c = c.as_object()?;
        if get(c, "object") == Some(&json!("Cube")) {
            let path: String = at(c, "path")?.as_str()?.chars().filter(|c| !c.is_whitespace()).collect();
            paths.insert(path.replace('\'', "\""), at(c, "value")?.clone());
        }
    }
    Some(paths)
}

fn cube_height(a: &Args) -> Option<bool> {
    let paths = cube_paths(a)?;
    if is(paths.get("location[2]"), 1.0) {
        return Some(true);
    }
    match paths.get("location") {
        Some(Value::Array(l)) => Some(is(Some(l.get(2)?), 1.0)),
        _ => Some(false),
    }
}

/// The Cube's Subdivision modifier named literally, or by a placeholder (saying subdivision) from an earlier
/// get_object_details of Cube: its real name is what that call gives.
fn subdivision_name(name: Option<&Value>, calls: &[Value], at_call: usize) -> bool {
    if name == Some(&json!("Subdivision")) {
        return true;
    }
    placeholder_from(name, at_call).is_some_and(|s| {
        text(name).contains("subdiv") && calls[s]["tool"] == "get_object_details"
            && get(args(&calls[s]), "object") == Some(&json!("Cube"))
    })
}

/// `\s*modifiers\[\s*"(.+)"\s*\]\s*\.\s*levels\s*`, the whole path: the modifier's name.
fn levels_path(path: &str) -> Option<&str> {
    let s = path.trim().strip_prefix("modifiers")?.trim_start().strip_prefix('[')?.trim_start().strip_prefix('"')?;
    let s = s.trim_end().strip_suffix("levels")?.trim_end().strip_suffix('.')?.trim_end().strip_suffix(']')?;
    let name = s.trim_end().strip_suffix('"')?;
    (!name.is_empty()).then_some(name)
}

/// b5: Cube's Subdivision levels 2 and its height 1 m: one set_properties call with both, or set_modifiers for
/// the levels and set_properties for the height; the modifier's name literal or a placeholder (subdivision_name).
fn levels_2_and_height(calls: &[Value]) -> Option<bool> {
    let mut height = false;
    for c in calls {
        if c["tool"] == "set_properties" && cube_height(args(c))? {
            height = true;
            break;
        }
    }
    for (i, c) in calls.iter().enumerate() {
        let a = args(c);
        if c["server"] != "blender" {
            continue;
        }
        let found = (|| -> Option<bool> {
            if c["tool"] == "set_properties" {
                for ch in list(at(a, "changes"))? {
                    let ch = ch.as_object()?;
                    let path = get(ch, "path").map_or_else(|| "None".to_string(), crate::text::plain).replace('\'', "\"");
                    if let Some(name) = levels_path(&path)
                        && get(ch, "object") == Some(&json!("Cube"))
                        && is(get(ch, "value"), 2.0)
                        && subdivision_name(Some(&json!(name)), calls, i)
                        && cube_height(a)?
                    {
                        return Some(true);
                    }
                }
            } else if c["tool"] == "set_modifiers" && get(a, "object") == Some(&json!("Cube")) && height {
                for ch in list(at(a, "changes"))? {
                    let ch = ch.as_object()?;
                    if get(ch, "op") == Some(&json!("set"))
                        && is(obj_or_empty(get(ch, "settings"))?.get("levels"), 2.0)
                        && subdivision_name(get(ch, "modifier"), calls, i)
                    {
                        return Some(true);
                    }
                }
            }
            Some(false)
        })();
        if found == Some(true) {
            return Some(true);
        }
    }
    Some(false)
}

fn smile_dials(a: &Args) -> Option<bool> {
    let query = text(Some(at(a, "query")?));
    Some(query.contains("smile") || query.contains("微笑"))
}

fn body_roughness(a: &Args) -> Option<bool> {
    let props = obj_or_empty(get(a, "properties"))?;
    let body = match get(a, "surfaces") {
        None => true,
        Some(Value::Array(s)) => s.contains(&json!("Body")),
        Some(Value::String(s)) => s.contains("Body"),
        Some(_) => return None,
    };
    Some(text(Some(at(a, "node")?)).contains("genesis 9") && is(props.get("Glossy Roughness"), 0.3) && body)
}

fn cube_bevel(a: &Args) -> Option<bool> {
    let changes = list(at(a, "changes"))?;
    let mut any = false;
    for c in changes {
        let c = c.as_object()?;
        any = any || get(c, "op") == Some(&json!("add")) && get(c, "type") == Some(&json!("BEVEL"))
            && is(obj_or_empty(get(c, "settings"))?.get("width"), 0.05);
    }
    Some(at(a, "object")? == "Cube" && any)
}

fn paint_roughness(a: &Args) -> Option<bool> {
    if at(a, "material")? != "Paint" {
        return Some(false);
    }
    let mut any = false;
    for c in list(at(a, "ops"))? {
        let c = c.as_object()?;
        any = any || get(c, "op") == Some(&json!("set_input")) && get(c, "node") == Some(&json!("Principled BSDF"))
            && get(c, "socket") == Some(&json!("Roughness")) && is(get(c, "value"), 0.2);
    }
    Some(any)
}

type Expect = fn(&[Value]) -> Option<bool>;

fn d2(c: &[Value]) -> Option<bool> {
    light_aimed(&calls_of(c, "daz"))
}

fn d3(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "daz"), "render_image", &|a| {
        Some(text(Some(at(a, "file")?)) == "d:/renders/shot1.png" && is(Some(at(a, "width")?), 1920.0)
            && is(Some(at(a, "height")?), 1080.0))
    }))
}

// plan item 12 added send_to_blender, which does both steps in one call
fn d4(c: &[Value]) -> Option<bool> {
    let (daz, blender) = (calls_of(c, "daz"), calls_of(c, "blender"));
    let export = any_call(&daz, "export_to_blender", &|a| Some(at(a, "active_morphs")? == &json!(true)));
    let both = export && any_call(&blender, "import_daz_package", &|_| Some(true));
    Some(both || any_call(&daz, "send_to_blender", &|a| {
        Some(obj(Some(at(a, "export")?))?.get("active_morphs")? == &json!(true))
    }))
}

fn d5(c: &[Value]) -> Option<bool> {
    let search: Test = &|a| Some(get(a, "kind") == Some(&json!("pose")) || text(Some(at(a, "query")?)).contains("pose"));
    let load: Test = &|a| Some(text(Some(at(a, "target")?)).contains("genesis 9"));
    Some(in_order(&calls_of(c, "daz"), &[("search_content", search), ("load_content", load)]))
}

fn b1(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "blender"), "set_material", &red_metal))
}

fn b3(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "blender"), "check_scene", &|a| match get(a, "checks") {
        None => Some(true),
        Some(v) => {
            let checks = list(Some(v))?;
            Some(checks.contains(&json!("missing_files")) && checks.contains(&json!("absolute_paths")))
        }
    }))
}

fn b4(c: &[Value]) -> Option<bool> {
    let frame: Test = &|a| {
        let mode = get(a, "mode").cloned().unwrap_or(json!("frame"));
        Some(at(a, "objects")? == &json!(["Suzanne"]) && mode == "frame")
    };
    let render: Test = &|a| Some(at(a, "engine")? == "cycles" && is(Some(at(a, "max_seconds")?), 30.0));
    Some(in_order(&calls_of(c, "blender"), &[("frame_camera", frame), ("render_image", render)]))
}

fn d6(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "daz"), "find_properties", &smile_dials))
}

fn d7(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "daz"), "set_surface", &body_roughness))
}

fn b6(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "blender"), "set_modifiers", &cube_bevel))
}

fn b7(c: &[Value]) -> Option<bool> {
    Some(any_call(&calls_of(c, "blender"), "edit_shader", &paint_roughness))
}

const REQUESTS: [(&str, &str, &str, Expect); 14] = [
    ("d1", "daz", "把场景里 Genesis 9 的左上臂抬起 45 度。", raised_45),
    ("d2", "daz", "加一盏聚光灯，对准场景里的 Genesis 9。", d2),
    ("d3", "daz", "用 Iray 渲染一张 1920×1080 的图，存到 D:\\renders\\shot1.png。", d3),
    ("d4", "daz", "把选中的人物连同所有不为 0 的形变一起送到 Blender 里。", d4),
    ("d5", "daz", "在内容库里找一个 Genesis 9 的坐姿，套到场景里的 Genesis 9 上。", d5),
    ("b1", "blender", "新建一个叫 RedMetal 的红色金属材质，给 Cube 用上。", b1),
    ("b2", "blender", "把名字里带 Cube 的物体都改成 Box，先给我看看会怎么改，不要真改。", renamed_cube_dry),
    ("b3", "blender", "检查一下这个文件里有没有丢失的贴图，有没有用绝对路径的文件。", b3),
    ("b4", "blender", "让相机框住 Suzanne，然后用 Cycles 渲染，最多渲 30 秒。", b4),
    ("b5", "blender", "把 Cube 的 Subdivision 修改器级别改成 2，再把它移到 z=1 米的高度。", levels_2_and_height),
    // plan item 22: the third batch of tools
    ("d6", "daz", "找出 Genesis 9 上所有和微笑有关的形变旋钮，告诉我它们现在的值。", d6),
    ("d7", "daz", "把 Genesis 9 Body 表面的 Glossy Roughness 改成 0.3。", d7),
    ("b6", "blender", "给 Cube 加一个 Bevel 修改器，宽度 0.05。", b6),
    ("b7", "blender", "把材质 Paint 里 Principled BSDF 的 Roughness 设成 0.2。", b7),
];

const INSTRUCTIONS: &str = "You are planning tool calls for two MCP servers, 'daz' (Daz Studio) and 'blender' \
    (Blender). Their instructions, tool definitions (MCP tools/list) and the user requests are in the input. Do not \
    call anything: for each request, write the tool calls you would make, in order, as you would send them. Where a \
    value would come from an earlier call's result, write a string such as '<from call 1>'. Assume the scene has a \
    figure 'Genesis 9' in Daz Studio and objects 'Cube', 'Suzanne' and 'Camera' and a material 'Paint' in Blender. \
    Reply with only one JSON object, no other text: {\"answers\": [{\"id\": \"<request id>\", \"calls\": \
    [{\"server\": \"daz|blender\", \"tool\": \"<name>\", \"arguments\": {}}]}]}";

/// Both servers' tools/list: from `tools_file` (a saved one, e.g. from before a change), else the catalog's.
fn tools_list(tools_file: Option<&Path>) -> Result<Value, String> {
    if let Some(path) = tools_file {
        let text = fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
        return serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()));
    }
    let mut out = Map::new();
    for app in ["daz", "blender"] {
        out.insert(app.into(), catalog::tools(app).iter().map(|t| catalog::public(t, None)).collect());
    }
    Ok(Value::Object(out))
}

/// True when the schema `problem` is about a value that is a placeholder from an earlier call (the instructions
/// allow one wherever an earlier result gives the value; its type is then unknown here).
fn placeholder_at(arguments: &Args, problem: &str, at_call: usize) -> bool {
    let Some(rest) = problem.strip_prefix("argument \"") else { return false };
    let Some(end) = rest.find('"') else { return false };
    placeholder_from(value_at(arguments, &rest[..end]), at_call).is_some()
}

fn score(answers: &Value, tools: &Value) -> Vec<Value> {
    let mut schemas: Map<String, Value> = Map::new();
    for app in ["daz", "blender"] {
        let by_name: Map<String, Value> = tools[app].as_array().into_iter().flatten()
            .filter_map(|t| Some((t["name"].as_str()?.to_string(), t["inputSchema"].clone())))
            .collect();
        schemas.insert(app.into(), Value::Object(by_name));
    }
    let mut by_id: Map<String, Value> = Map::new();
    for a in answers["answers"].as_array().into_iter().flatten() {
        if let Some(id) = a["id"].as_str() {
            by_id.insert(id.into(), if truthy(&a["calls"]) { a["calls"].clone() } else { json!([]) });
        }
    }
    let mut rows = Vec::new();
    for (rid, _app, request, expect) in REQUESTS {
        let calls: Vec<Value> = by_id.get(rid).and_then(Value::as_array).cloned().unwrap_or_default();
        let mut problems: Vec<String> = Vec::new();
        for (n, c) in calls.iter().enumerate() {
            let (server, tool) = (crate::text::plain(&c["server"]), crate::text::plain(&c["tool"]));
            match schemas.get(&server).and_then(|s| s.get(&tool)) {
                None => problems.push(format!("call {}: unknown tool {server}.{tool}", n + 1)),
                Some(schema) => {
                    let arguments = args(c);
                    // `c.get("arguments") or {}`: arguments that are not an object are a problem of their own
                    let value = if truthy(&c["arguments"]) { c["arguments"].clone() } else { json!({}) };
                    problems.extend(catalog::check_arguments(schema, &value, "").into_iter()
                        .filter(|e| !placeholder_at(arguments, e, n))
                        .map(|e| format!("call {} ({tool}): {e}", n + 1)));
                }
            }
        }
        let met = match expect(&calls) {
            Some(m) => m,
            None => {
                problems.push("expectation raised: a value it reads is missing or of another type".into());
                false
            }
        };
        rows.push(json!({"id": rid, "request": request, "passed": met && problems.is_empty(), "expectation_met": met,
            "schema_problems": problems, "calls": calls}));
    }
    rows
}

/// One `claude -p` with the payload on stdin: (its JSON output, the answers it gave).
fn ask(model: Option<&str>, tools: &Value) -> Result<(Value, Value), String> {
    let mut instructions = Map::new();
    for app in ["daz", "blender"] {
        instructions.insert(app.into(), json!(catalog::instructions(app)));
    }
    let requests: Vec<Value> = REQUESTS.iter().map(|(id, _, r, _)| json!({"id": id, "request": r})).collect();
    let payload = json!({"instructions": instructions, "tools": tools, "requests": requests});
    let claude = util::which("claude").ok_or("claude is not on PATH")?;
    // claude may leave a helper process in the folder for a moment: the folder is removed as well as it can be
    let cwd = TempDir::new("dbmcp-choice-").map_err(|e| format!("temporary folder: {e}"))?;
    let mut cmd = Command::new(claude);
    cmd.args(["-p", INSTRUCTIONS, "--output-format", "json", "--tools", "", "--strict-mcp-config",
        "--setting-sources", ""]).current_dir(cwd.path());
    if let Some(m) = model {
        cmd.args(["--model", m]);
    }
    let done = util::run_fed(&mut cmd, Some(payload.to_string().into_bytes()), Duration::from_secs(600))
        .map_err(|e| format!("starting claude: {e}"))?;
    let tail = |s: &str| s.chars().rev().take(2000).collect::<Vec<_>>().into_iter().rev().collect::<String>();
    let code = done.code.map_or_else(|| "killed after 600 s".to_string(), |c| c.to_string());
    let outer: Value = serde_json::from_str(&done.stdout)
        .map_err(|_| format!("claude exited {code}: {}", tail(&format!("{}{}", done.stdout, done.stderr))))?;
    let reply = outer["result"].as_str().unwrap_or_default().to_string();
    if done.code != Some(0) || outer["is_error"] == true {
        return Err(format!("claude exited {code}: {}", tail(&reply)));
    }
    let (start, end) = (reply.find('{'), reply.rfind('}'));
    let answers = match (start, end) {
        (Some(s), Some(e)) if s < e => serde_json::from_str(&reply[s..=e]).map_err(|e| format!("the answer: {e}"))?,
        _ => return Err(format!("the answer has no JSON object: {}", tail(&reply))),
    };
    Ok((outer, answers))
}

fn print_rows(rows: &[Value]) {
    for r in rows {
        if r["passed"] == true {
            println!("PASS {}", crate::text::plain(&r["id"]));
        } else {
            let problems: Vec<Value> = r["schema_problems"].as_array().into_iter().flatten().take(3).cloned().collect();
            println!("FAIL {}  expectation_met={} {}", crate::text::plain(&r["id"]), r["expectation_met"],
                Value::Array(problems));
        }
    }
}

/// Scores a recorded run's calls again: the rows whose verdict or number of schema problems differ.
fn rescore(record: &Path, tools: &Value) -> Result<Vec<String>, String> {
    let text = fs::read_to_string(record).map_err(|e| format!("{}: {e}", record.display()))?;
    let old: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", record.display()))?;
    let rows = old["rows"].as_array().ok_or("the record has no rows")?;
    let answers: Vec<Value> = rows.iter().map(|r| json!({"id": r["id"], "calls": r["calls"]})).collect();
    let new = score(&json!({"answers": answers}), tools);
    let mut differ = Vec::new();
    for n in &new {
        let Some(o) = rows.iter().find(|o| o["id"] == n["id"]) else { continue };
        let count = |r: &Value| r["schema_problems"].as_array().map_or(0, Vec::len);
        if o["passed"] != n["passed"] || o["expectation_met"] != n["expectation_met"] || count(o) != count(n) {
            differ.push(format!("{}: recorded passed={} expectation_met={} problems={:?}; now passed={} \
                expectation_met={} problems={}", crate::text::plain(&n["id"]), o["passed"], o["expectation_met"],
                o["schema_problems"], n["passed"], n["expectation_met"], n["schema_problems"]));
        }
    }
    Ok(differ)
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let parsed = (|| -> Result<_, String> {
        let label = take_value(&mut args, "--label")?;
        let model = take_value(&mut args, "--model")?;
        let tools_file = take_value(&mut args, "--tools-file")?.map(PathBuf::from);
        let again = take_value(&mut args, "--rescore")?.map(PathBuf::from);
        if !args.is_empty() || (label.is_none() && again.is_none()) {
            return Err("usage: cargo xtask tool-choice-check --label <label> [--model <alias>] [--tools-file \
                        <saved tools/list>] | --rescore <record> [--tools-file <saved tools/list>]".into());
        }
        Ok((label, model, tools_file, again))
    })();
    let (label, model, tools_file, again) = match parsed {
        Ok(p) => p,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let tools = match tools_list(tools_file.as_deref()) {
        Ok(t) => t,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    if let Some(record) = again {
        return match rescore(&record, &tools) {
            Ok(differ) if differ.is_empty() => {
                println!("the scores of {} are the same", record.display());
                0
            }
            Ok(differ) => {
                println!("{}", differ.join("\n"));
                1
            }
            Err(e) => {
                println!("{e}");
                2
            }
        };
    }
    let label = label.unwrap_or_default();
    let mut sizes = Map::new();
    for app in ["daz", "blender"] {
        sizes.insert(app.into(), json!(crate::text::len(&tools[app].to_string())));
    }
    let started = Instant::now();
    let (outer, answers) = match ask(model.as_deref(), &tools) {
        Ok(a) => a,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let rows = score(&answers, &tools);
    let (y, mo, d, h, mi, s) = win::local_time();
    let total = rows.len();
    let passed = rows.iter().filter(|r| r["passed"] == true).count();
    let record = json!({"label": label, "time": format!("{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}"),
        "model": model.as_deref().unwrap_or("default"), "tools_list_chars": sizes,
        "seconds": (started.elapsed().as_secs_f64() * 10.0).round() / 10.0, "cost_usd": outer["total_cost_usd"],
        "passed": passed, "total": total, "rows": rows});
    let dir = util::root().join(r"work\tool-choice");
    let path = dir.join(format!("{}-{label}.json", win::local_compact()));
    if let Err(e) = fs::create_dir_all(&dir).and_then(|()| fs::write(&path, crate::text::pretty(&record))) {
        println!("{}: {e}", path.display());
    }
    print_rows(record["rows"].as_array().map_or(&[][..], Vec::as_slice));
    println!("{passed}/{total} passed; tools/list chars {}; record {}", Value::Object(sizes), path.display());
    if passed == total { 0 } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn call(server: &str, tool: &str, arguments: Value) -> Value {
        json!({"server": server, "tool": tool, "arguments": arguments})
    }

    #[test]
    fn placeholders_name_an_earlier_call() {
        assert_eq!(placeholder_from(Some(&json!("<from call 1: the pid>")), 1), Some(0));
        assert_eq!(placeholder_from(Some(&json!("  < From Call 2>")), 2), Some(1));
        assert_eq!(placeholder_from(Some(&json!("<from call 2>")), 1), None, "not an earlier call");
        assert_eq!(placeholder_from(Some(&json!("<from call 0>")), 3), None);
        assert_eq!(placeholder_from(Some(&json!("<from call 1x>")), 3), None);
        assert_eq!(placeholder_from(Some(&json!(45)), 3), None);
        let a = json!({"changes": [{"value": "<from call 1>"}]});
        assert_eq!(value_at(a.as_object().unwrap(), "changes[0].value"), Some(&json!("<from call 1>")));
        assert_eq!(value_at(a.as_object().unwrap(), "changes[1].value"), None);
        assert!(placeholder_at(a.as_object().unwrap(), "argument \"changes[0].value\" must be a number", 1));
        assert!(!placeholder_at(a.as_object().unwrap(), "missing argument \"changes[0].node\"", 1));
    }

    #[test]
    fn the_expectations_read_the_calls() {
        let read = call("daz", "get_node_details", json!({"node": "Genesis 9/l_upperarm"}));
        let set = |prop: Value, value: Value| call("daz", "set_properties",
            json!({"changes": [{"node": "Genesis 9/l_upperarm", "property": prop, "value": value}]}));
        assert_eq!(raised_45(&[set(json!("XRotate"), json!(-45))]), Some(true));
        assert_eq!(raised_45(&[set(json!("XRotate"), json!(30))]), Some(false));
        assert_eq!(raised_45(&[read.clone(), set(json!("<from call 1: the rotation>"), json!(45))]), Some(true));
        assert_eq!(raised_45(&[read, set(json!("XRotate"), json!("<from call 1> + 45"))]), Some(true));
        assert_eq!(levels_path(r#" modifiers[ "Subdivision" ] . levels "#), Some("Subdivision"));
        assert_eq!(levels_path(r#"modifiers["Subdivision"].show_viewport"#), None);
        let b5 = [call("blender", "set_properties", json!({"changes": [
            {"object": "Cube", "path": "modifiers['Subdivision'].levels", "value": 2},
            {"object": "Cube", "path": "location[2]", "value": 1.0}]}))];
        assert_eq!(levels_2_and_height(&b5), Some(true));
        let b5_split = [call("blender", "set_modifiers", json!({"object": "Cube", "changes": [
            {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}}]})),
            call("blender", "set_properties", json!({"changes": [{"object": "Cube", "path": "location", "value": [0, 0, 1]}]}))];
        assert_eq!(levels_2_and_height(&b5_split), Some(true));
        assert_eq!(levels_2_and_height(&b5_split[..1]), Some(false), "no height");
        let dry = |dry: bool| call("blender", "rename_items", json!({"dry_run": dry, "renames": [{"from": "Cube", "to": "Box"}]}));
        assert_eq!(renamed_cube_dry(&[dry(true)]), Some(true));
        assert_eq!(renamed_cube_dry(&[dry(true), dry(false)]), Some(false));
        let metal = call("blender", "set_material", json!({"material": "RedMetal", "objects": ["Cube"],
            "base_color": [0.8, 0.05, 0.05, 1], "metallic": 1}));
        assert_eq!(b1(&[metal]), Some(true));
        assert_eq!(b1(&[call("blender", "set_material", json!({"material": "RedMetal", "objects": ["Cube"]}))]),
            Some(false), "a missing colour is the call failing its test, not the request");
    }

    #[test]
    fn a_wrong_argument_is_a_schema_problem_unless_it_is_a_placeholder() {
        let tools = tools_list(None).unwrap();
        let render = |width: Value| json!({"answers": [{"id": "d3", "calls": [call("daz", "render_image",
            json!({"file": "D:\\renders\\shot1.png", "width": width, "height": 1080}))]}]});
        let rows = score(&render(json!(1920)), &tools);
        let d3 = rows.iter().find(|r| r["id"] == "d3").unwrap();
        assert_eq!((d3["passed"].clone(), d3["schema_problems"].clone()), (json!(true), json!([])));
        let rows = score(&render(json!("1920")), &tools);
        let d3 = rows.iter().find(|r| r["id"] == "d3").unwrap();
        assert_eq!(d3["passed"], false);
        assert!(d3["schema_problems"][0].as_str().unwrap().contains("\"width\""), "{}", d3["schema_problems"]);
        let unknown = score(&json!({"answers": [{"id": "b3", "calls": [call("blender", "no_such_tool", json!({}))]}]}), &tools);
        assert_eq!(unknown.iter().find(|r| r["id"] == "b3").unwrap()["schema_problems"],
            json!(["call 1: unknown tool blender.no_such_tool"]));
    }
}
