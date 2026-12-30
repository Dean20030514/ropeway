// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Daz Studio tools: their definitions (spec/tools-daz.json) and the DAZ Script that runs them
//! (daz/plugin/scripts/dbmcp_tools.dsa), the script run under Node with stand-ins for Daz Studio's objects
//! (tests/daz_stub.js). Without Node each script test says so and returns; the definition tests always run. The live
//! checks are in tests/daz/.
#![recursion_limit = "256"]

mod common;

use dazblender_mailbox::text;

#[allow(dead_code)]
#[path = "../src/catalog.rs"]
mod catalog;

use common::{TempDir, truthy};
use serde_json::{Map, Value, json, to_value};
use std::cell::RefCell;
use std::collections::BTreeSet;
use std::ffi::OsStr;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

// ---------------------------------------------------------------- assertions as Python's unittest made them

/// assertEqual: `got` (anything serde_json serializes) against `want` (json! syntax). Numbers compare by value, as in
/// Python (2 == 2.0); booleans stay booleans.
macro_rules! same {
    ($got:expr, $($want:tt)+) => {
        check(&to_value(&$got).unwrap(), &json!($($want)+), String::new)
    };
}

/// assertEqual with assertEqual's message argument.
macro_rules! same_msg {
    ($msg:expr; $got:expr, $($want:tt)+) => {
        check(&to_value(&$got).unwrap(), &json!($($want)+), || $msg.to_string())
    };
}

/// assertIn: a substring of a string, an item of a list (compared as `same!` does) or a key of an object.
macro_rules! is_in {
    ($needle:expr, $hay:expr) => {
        check_in(&to_value(&$needle).unwrap(), &to_value(&$hay).unwrap(), true, String::new)
    };
    ($needle:expr, $hay:expr, $msg:expr) => {
        check_in(&to_value(&$needle).unwrap(), &to_value(&$hay).unwrap(), true, || $msg.to_string())
    };
}

/// assertNotIn.
macro_rules! not_in {
    ($needle:expr, $hay:expr) => {
        check_in(&to_value(&$needle).unwrap(), &to_value(&$hay).unwrap(), false, String::new)
    };
    ($needle:expr, $hay:expr, $msg:expr) => {
        check_in(&to_value(&$needle).unwrap(), &to_value(&$hay).unwrap(), false, || $msg.to_string())
    };
}

/// Python's == on JSON values: numbers by value (an integer pair exactly, otherwise as floats), lists and objects
/// item by item, everything else as JSON (a boolean is not a number here, unlike Python's True == 1).
fn alike(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) => {
            if let (Some(p), Some(q)) = (x.as_i64(), y.as_i64()) {
                p == q
            } else if let (Some(p), Some(q)) = (x.as_u64(), y.as_u64()) {
                p == q
            } else {
                x.as_f64() == y.as_f64()
            }
        }
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| alike(p, q)),
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| alike(v, w)))
        }
        _ => a == b,
    }
}

#[track_caller]
fn check(got: &Value, want: &Value, msg: impl FnOnce() -> String) {
    if !alike(got, want) {
        panic!("values differ\n  got: {got}\n want: {want}\n{}", msg());
    }
}

#[track_caller]
fn check_in(needle: &Value, hay: &Value, expected: bool, msg: impl FnOnce() -> String) {
    let found = match hay {
        Value::String(s) => s.contains(st(needle)),
        Value::Array(items) => items.iter().any(|item| alike(item, needle)),
        Value::Object(map) => map.contains_key(st(needle)),
        _ => panic!("not a string, list or object: {hay}"),
    };
    if found != expected {
        let what = if expected { "not found in" } else { "unexpectedly found in" };
        panic!("{needle} {what} {hay}\n{}", msg());
    }
}

// ---------------------------------------------------------------- reading JSON values as Python's subscripts did

/// Python's `value[key]` and `value[index]`: a missing key or item fails (KeyError, IndexError).
trait At {
    fn k(&self, key: &str) -> &Value;
    fn i(&self, index: usize) -> &Value;
    /// `value[-1]`
    fn last_item(&self) -> &Value;
}

impl At for Value {
    #[track_caller]
    fn k(&self, key: &str) -> &Value {
        match self.as_object().map(|map| map.get(key)) {
            Some(Some(value)) => value,
            Some(None) => panic!("no key {key:?} in {self}"),
            None => panic!("not an object (looking for {key:?}): {self}"),
        }
    }

    #[track_caller]
    fn i(&self, index: usize) -> &Value {
        match arr(self).get(index) {
            Some(value) => value,
            None => panic!("no item {index} in {self}"),
        }
    }

    #[track_caller]
    fn last_item(&self) -> &Value {
        match arr(self).last() {
            Some(value) => value,
            None => panic!("an empty list"),
        }
    }
}

#[track_caller]
fn arr(value: &Value) -> &Vec<Value> {
    match value.as_array() {
        Some(list) => list,
        None => panic!("not a list: {value}"),
    }
}

#[track_caller]
fn obj(value: &Value) -> &Map<String, Value> {
    match value.as_object() {
        Some(map) => map,
        None => panic!("not an object: {value}"),
    }
}

#[track_caller]
fn st(value: &Value) -> &str {
    match value.as_str() {
        Some(s) => s,
        None => panic!("not a string: {value}"),
    }
}

#[track_caller]
fn num(value: &Value) -> f64 {
    match value.as_f64() {
        Some(n) => n,
        None => panic!("not a number: {value}"),
    }
}

/// Python's `key in dict`.
#[track_caller]
fn has(value: &Value, key: &str) -> bool {
    obj(value).contains_key(key)
}

/// `json.loads(value)` of a JSON string value.
#[track_caller]
fn parse(value: &Value) -> Value {
    match serde_json::from_str(st(value)) {
        Ok(parsed) => parsed,
        Err(e) => panic!("not JSON ({e}): {value}"),
    }
}

/// `[f(x) for x in list]`
#[track_caller]
fn map(list: &Value, f: impl Fn(&Value) -> Value) -> Value {
    Value::Array(arr(list).iter().map(f).collect())
}

/// `[x[key] for x in list]`
#[track_caller]
fn pluck(list: &Value, key: &str) -> Value {
    Value::Array(arr(list).iter().map(|x| x.k(key).clone()).collect())
}

/// `[x for x in list if f(x)]`
#[track_caller]
fn filter(list: &Value, f: impl Fn(&Value) -> bool) -> Value {
    Value::Array(arr(list).iter().filter(|x| f(*x)).cloned().collect())
}

/// `[x for x in list if f(x)][0]`
#[track_caller]
fn first<'a>(list: &'a Value, f: impl Fn(&Value) -> bool) -> &'a Value {
    match arr(list).iter().find(|x| f(*x)) {
        Some(x) => x,
        None => panic!("no matching item (IndexError) in {list}"),
    }
}

/// `{x[key]: x for x in list}`
#[track_caller]
fn by(list: &Value, key: &str) -> Value {
    let mut out = Map::new();
    for x in arr(list) {
        out.insert(st(x.k(key)).to_string(), x.clone());
    }
    Value::Object(out)
}

/// `{x[key]: x[value] for x in list}`
#[track_caller]
fn dict_of(list: &Value, key: &str, value: &str) -> Value {
    let mut out = Map::new();
    for x in arr(list) {
        out.insert(st(x.k(key)).to_string(), x.k(value).clone());
    }
    Value::Object(out)
}

/// `{**base, **more}` (and Python's keyword arguments `**more` on top of a dict).
fn extend(base: &mut Value, more: Value) {
    if let (Some(base), Value::Object(more)) = (base.as_object_mut(), more) {
        for (k, v) in more {
            base.insert(k, v);
        }
    }
}

/// `dict(base, **more)`
fn dict(base: &Value, more: Value) -> Value {
    let mut out = base.clone();
    extend(&mut out, more);
    out
}

/// No arguments, no keywords: Python's None.
const NO: Value = Value::Null;

// ---------------------------------------------------------------- the tools, the script and the stand-ins

const DAZ_TOOLS: [&str; 22] = [
    "get_scene_summary", "get_node_details", "find_properties", "capture_viewport", "run_daz_script",
    "search_content", "load_content", "set_properties", "set_keyframes", "set_surface", "create_node",
    "set_parent", "frame_camera", "render_image", "export_to_blender", "load_from_blender", "set_environment",
    "export_file", "save_scene", "save_pose", "delete_nodes", "send_to_blender",
];
const CONFIRMED: [&str; 4] = ["export_file", "save_scene", "delete_nodes", "save_pose"]; // S16, D14 to D16, D21

fn changing() -> BTreeSet<&'static str> {
    let mut out: BTreeSet<&str> = [
        "load_content", "set_properties", "set_keyframes", "set_surface", "create_node", "frame_camera",
        "render_image", "export_to_blender", "load_from_blender", "set_environment", "set_parent",
        "send_to_blender", "wait_for_job",
    ]
    .into();
    out.extend(CONFIRMED); // S9, D6 to D21, S18; S17 and M17: its cancel stops a render
    out
}

// D5; D12 overwrites saved clothing with replace
fn destructive() -> BTreeSet<&'static str> {
    let mut out: BTreeSet<&str> = ["run_daz_script", "load_from_blender"].into();
    out.extend(CONFIRMED);
    out
}

const SHOW: &str = "DSONCharacterShowLoadDlg";
const PRESET: &str = "DSONCharacterLoadAsPreset";

fn script() -> PathBuf {
    common::repo().join("daz").join("plugin").join("scripts").join("dbmcp_tools.dsa")
}

fn stub() -> PathBuf {
    common::repo().join("tests").join("daz_stub.js")
}

/// Node on PATH (Python's shutil.which("node")).
fn find_node() -> Option<PathBuf> {
    let name = if cfg!(windows) { "node.exe" } else { "node" };
    let path = std::env::var_os("PATH")?;
    std::env::split_paths(&path).map(|dir| dir.join(name)).find(|candidate| candidate.is_file())
}

/// The largest render_image max_seconds and set_environment's modes, from the definitions (tests/tooldefs.py did
/// the same).
fn daz_props(tool: &str) -> Value {
    let tools = catalog::tools("daz");
    let def = tools.iter().find(|t| t["name"] == tool).unwrap_or_else(|| panic!("no tool {tool}"));
    def.k("inputSchema").k("properties").clone()
}

fn max_render_seconds() -> Value {
    daz_props("render_image").k("max_seconds").k("maximum").clone()
}

fn daz_env_modes() -> Value {
    daz_props("set_environment").k("mode").k("enum").clone()
}

fn bone(name: &str, children: Vec<Value>, more: Value) -> Value {
    let mut out = json!({"name": name, "cls": "DzBone", "children": children});
    extend(&mut out, more);
    out
}

/// A figure with bones and a hat parented to its head bone, clothing fitted to it, a camera, two lights (a light
/// is a camera in Daz Studio), a group with two props of the same name, and an editor node.
fn scene() -> Value {
    let hat = json!({"name": "Hat", "label": "Hat", "id": 30, "object": {"vertices": 8}});
    let hip = bone("hip", vec![bone("pelvis", vec![], NO), bone("head", vec![hat], NO)], json!({"id": 11}));
    json!({"file": "C:/scenes/test.duf", "needsSave": true, "nodes": [
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure", "selected": true,
         "object": {"vertices": 25182, "materials": 18, "modifiers": [
             {"name": "body_bs_Smile", "props": [{"name": "body_bs_Smile", "label": "Smile", "value": 0.5,
                                                   "path": "Morphs/Expressions"}]},
             {"name": "body_ctrl_Erc", "props": [{"name": "body_ctrl_Erc", "label": "Driven", "value": 0.3,
                                                   "raw": 0}]}]},
         "props": [{"name": "Visible", "cls": "DzBoolProperty", "value": 1, "def": 1},
                   {"name": "XTranslate", "label": "X Translate", "value": 12.5, "min": -10000, "max": 10000}],
         "children": [hip]},
        {"name": "Shirt", "label": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9", "object": {},
         "children": [bone("hip", vec![], json!({"id": 21}))]},
        {"name": "Camera", "label": "Camera 1", "id": 40, "cls": "DzBasicCamera"},
        {"name": "Spot", "label": "\u{805a}\u{5149}\u{706f}", "id": 50, "cls": "DzSpotLight", "hidden": true},
        {"name": "Sun", "id": 51, "cls": "DzDistantLight"},
        {"name": "Group", "id": 60, "cls": "DzGroupNode", "children": [
            {"name": "Cube", "label": "Cube", "id": 61, "object": {}},
            {"name": "Box", "label": "Cube", "id": 63, "object": {}},
            {"name": "Sub", "id": 64, "cls": "DzGroupNode", "children": [{"name": "Cube", "id": 62, "object": {}}]}]},
        {"name": "Manip", "id": 70, "editor": true},
    ]})
}

const EXPRESSIONS: &str = "Pose Controls/Head/Expressions";

/// A morph dial as Genesis 9 has them: a modifier named after the morph, whose one property is named "Value".
fn dial(modifier: &str, label: &str, group: &str, value: Value, more: Value) -> Value {
    let mut prop = json!({"name": "Value", "label": label, "path": group, "value": value});
    extend(&mut prop, more);
    json!({"name": modifier, "props": [prop]})
}

/// Genesis 9 with morph dials (all named "Value", one hidden with a label another has, one labelled in Chinese
/// as DAZ汉化 shows it), a bone, a hat parented to a bone, a shirt fitted (parented) to the figure with an
/// auto-follow copy of a dial, and a chair that is not a figure.
fn morph_scene() -> Value {
    let hat = json!({"name": "Hat", "id": 30,
                     "object": {"modifiers": [dial("Brim", "Brim Width", "Morphs", json!(0), NO)]}});
    let hip = bone("hip", vec![bone("head", vec![hat], NO)],
                   json!({"id": 11, "props": [{"name": "XRotate", "label": "Bend", "path": "General/Transforms/Rotation",
                                                "min": -45, "max": 45, "clamped": true}]}));
    json!([
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure",
         "props": [{"name": "XTranslate", "label": "X Translate", "path": "General/Transforms/Translation",
                    "value": 12.5, "min": -10000, "max": 10000},
                   {"name": "Visible", "cls": "DzBoolProperty", "value": 1, "def": 1, "path": "General/Display"},
                   {"name": "Note", "label": "Smile note", "cls": "DzStringProperty", "value": "x"}],
         "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS, json!(0.5), json!({"max": 1, "clamped": true})),
                                  dial("body_bs_SmileOpen", "Smile Open", EXPRESSIONS, json!(0), NO),
                                  dial("head_bs_Smile_HD", "Smile", EXPRESSIONS, json!(0), json!({"hidden": true})),
                                  dial("body_ctrl_Hunch", "\u{9a7c}\u{80cc}", "Actor/Body", json!(0.2), NO)]},
         "children": [hip,
                      {"name": "Shirt", "label": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9",
                       "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS, json!(0), NO)]},
                       "children": [bone("hip", vec![], json!({"id": 21}))]}]},
        {"name": "Chair", "id": 40, "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS, json!(0), NO)]}},
    ])
}

/// A figure with two Iray Uber surfaces (Head's labels in Chinese, as DAZ汉化 shows them) and a prop without
/// surfaces. Iray's colours are float colours (linear); Line Preview Color is an 8-bit one (gamma 2.2).
fn surface_scene() -> Value {
    let body = json!([
        {"name": "Diffuse Color", "label": "Base Color", "cls": "DzFloatColorProperty", "fcolor": [0.5, 0.4, 0.3],
         "map": "C:/tex/body.png"},
        {"name": "Glossy Roughness", "value": 0.5, "min": 0, "max": 1, "clamped": true, "map": null},
        {"name": "Base Mixing", "cls": "DzEnumProperty", "value": 0,
         "items": ["PBR Metallicity/Roughness", "PBR Specular/Glossiness", "Weighted"]},
        {"name": "Thin Walled", "cls": "DzBoolProperty", "value": 0},
        {"name": "SubD Displacement Level", "cls": "DzIntProperty", "value": 0, "min": 0, "max": 12,
         "clamped": true},
        {"name": "Line Preview Color", "cls": "DzColorProperty", "color": [255, 0, 0]},
        {"name": "Normal Map", "value": 1, "max": 10, "map": null},
        {"name": "Overlay", "cls": "DzImageProperty"},
        {"name": "Glossy Color", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1], "hidden": true},
        {"name": "Fixed", "value": 0, "locked": true},
        {"name": "Tags", "cls": "DzStringProperty", "value": "skin"}]);
    let head = json!([
        {"name": "Diffuse Color", "label": "\u{57fa}\u{672c}\u{989c}\u{8272}", "cls": "DzFloatColorProperty",
         "fcolor": [0.5, 0.4, 0.3]},
        {"name": "Glossy Roughness", "value": 0.6, "min": 0, "max": 1, "clamped": true}]);
    json!([{"name": "Genesis9", "id": 10, "cls": "DzFigure",
            "object": {"surfaces": [{"name": "Body", "props": body}, {"name": "Head", "label": "\u{5934}", "props": head}]}},
           {"name": "Cube", "id": 20, "object": {}}])
}

// ---------------------------------------------------------------- running the script under Node

/// The keywords of the Python run_tool: `raw` (rawScripts), `viewport`, `nodes` (instead of scene()), `job` (keys of
/// the job to change: mailbox, resultsDir) and `extra`, more of the case (content, settings, documents, render; see
/// tests/daz_stub.js).
struct Kw {
    raw: Value,
    viewport: Value,
    nodes: Option<Value>,
    job: Value,
    extra: Map<String, Value>,
}

fn kw() -> Kw {
    Kw { raw: json!(true), viewport: Value::Null, nodes: None, job: Value::Null, extra: Map::new() }
}

impl Kw {
    fn raw(mut self, raw: bool) -> Kw {
        self.raw = json!(raw);
        self
    }

    fn viewport(mut self, viewport: Value) -> Kw {
        self.viewport = viewport;
        self
    }

    fn nodes(mut self, nodes: Value) -> Kw {
        self.nodes = Some(nodes);
        self
    }

    /// One more key of the case.
    fn x(mut self, key: &str, value: Value) -> Kw {
        self.extra.insert(key.to_string(), value);
        self
    }

    /// Python's `**more`: raw, viewport, nodes and job to their own keywords, the rest into the case.
    #[track_caller]
    fn with(mut self, more: &Value) -> Kw {
        for (k, v) in obj(more) {
            match k.as_str() {
                "raw" => self.raw = v.clone(),
                "viewport" => self.viewport = v.clone(),
                "nodes" => self.nodes = if v.is_null() { None } else { Some(v.clone()) },
                "job" => self.job = v.clone(),
                _ => {
                    self.extra.insert(k.clone(), v.clone());
                }
            }
        }
        self
    }
}

/// Rule S20: the server trims the results of the tools marked `_lean`.
fn as_the_server_sends(tool: &str, mut got: Value) -> Value {
    let definitions: Value = serde_json::from_str(include_str!("../../../spec/tools-daz.json")).expect("tools-daz.json");
    let marked = definitions["tools"].as_array().is_some_and(|t| t.iter().any(|t| t["name"] == tool && t["_lean"] == true));
    if marked && got["out"]["ok"] == true {
        for c in got["out"]["content"].as_array_mut().into_iter().flatten().filter(|c| c["type"] == "text") {
            c["text"] = json!(text::lean(&parse(&c["text"])).to_string());
        }
    }
    got
}

/// The script tests' state: Node, and the temporary folders, removed when the test ends (Python's addCleanup).
struct Dsa {
    node: PathBuf,
    temps: RefCell<Vec<TempDir>>,
}

/// None, after saying so, without Node (Python's skipUnless).
fn dsa() -> Option<Dsa> {
    match find_node() {
        Some(node) => Some(Dsa { node, temps: RefCell::new(Vec::new()) }),
        None => {
            eprintln!("node not found: skipped");
            None
        }
    }
}

fn drain(mut pipe: impl Read + Send + 'static) -> JoinHandle<Vec<u8>> {
    std::thread::spawn(move || {
        let mut data = Vec::new();
        let _ = pipe.read_to_end(&mut data);
        data
    })
}

/// `program args`, stdout and stderr read on threads; killed and failed after `limit`. The exit code, stdout,
/// stderr.
#[track_caller]
fn run_for(program: &Path, args: &[&OsStr], limit: Duration) -> (Option<i32>, Vec<u8>, String) {
    let mut child = Command::new(program)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("starting node");
    let out = drain(child.stdout.take().expect("piped stdout"));
    let err = drain(child.stderr.take().expect("piped stderr"));
    let end = Instant::now() + limit;
    let status = loop {
        if let Some(status) = child.try_wait().expect("waiting for node") {
            break status;
        }
        if Instant::now() >= end {
            let _ = child.kill();
            let _ = child.wait();
            panic!("node did not finish within {} s", limit.as_secs());
        }
        std::thread::sleep(Duration::from_millis(20));
    };
    let stdout = out.join().expect("reading stdout");
    let stderr = String::from_utf8_lossy(&err.join().expect("reading stderr")).into_owned();
    (status.code(), stdout, stderr)
}

/// What the plugin's dbb::findScript finds: Scripts/Ropeway of the first content directory that has it, else null.
fn scripts_folder(case: &Map<String, Value>) -> Value {
    let dirs = case.get("content").and_then(|c| c["dirs"].as_array()).cloned().unwrap_or_default();
    let found = dirs.iter().map(|d| format!("{}/Scripts/Ropeway", st(d))).find(|d| Path::new(d).is_dir());
    json!(found)
}

impl Dsa {
    /// A new temporary folder, removed when the test ends.
    fn tmp(&self) -> PathBuf {
        let dir = TempDir::new("dbmcp-dsa-");
        let path = dir.path().to_path_buf();
        self.temps.borrow_mut().push(dir);
        path
    }

    /// Run `tool` with `arguments` (NO: none) in the stand-in; what the stub printed.
    #[track_caller]
    fn run_tool(&self, tool: &str, arguments: Value, kw: Kw) -> Value {
        let tmp = self.tmp();
        let results = tmp.join("results");
        fs::create_dir(&results).expect("making the results folder");
        let arguments = if truthy(&arguments) { arguments } else { json!({}) };
        let mut job = json!({"tool": tool, "argumentsJson": arguments.to_string(),
                             "resultsDir": results.display().to_string(),
                             "outFile": tmp.join("out.json").display().to_string(), "appVersion": "6.26.2026.30901",
                             "pluginVersion": "0.1.0", "pid": 4242, "mailbox": "C:/m", "rawScripts": kw.raw,
                             "scripts": scripts_folder(&kw.extra)});
        if truthy(&kw.job) {
            extend(&mut job, kw.job);
        }
        let mut case = Map::new();
        case.insert("job".into(), job);
        case.insert("scene".into(), match kw.nodes {
            None => scene(),
            Some(nodes) => json!({"nodes": nodes}),
        });
        case.insert("viewport".into(), if truthy(&kw.viewport) { kw.viewport } else { json!({}) });
        for (k, v) in kw.extra {
            case.insert(k, v);
        }
        let path = tmp.join("case.json");
        fs::write(&path, Value::Object(case).to_string()).expect("writing case.json");
        let (stub, script) = (stub(), script());
        let args = [stub.as_os_str(), script.as_os_str(), path.as_os_str()];
        let (code, stdout, stderr) = run_for(&self.node, &args, Duration::from_secs(60));
        assert_eq!(code, Some(0), "{stderr}");
        match serde_json::from_slice(&stdout) {
            Ok(got) => as_the_server_sends(tool, got),
            Err(e) => panic!("the stub's output is not JSON ({e}): {}", String::from_utf8_lossy(&stdout)),
        }
    }

    #[track_caller]
    fn ok(&self, tool: &str, arguments: Value, kw: Kw) -> Value {
        let got = self.run_tool(tool, arguments, kw);
        assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
        got
    }

    #[track_caller]
    fn text(&self, tool: &str, arguments: Value, kw: Kw) -> Value {
        let got = self.ok(tool, arguments, kw);
        let last = got.k("out").k("content").last_item();
        same!(last.k("type"), "text");
        parse(last.k("text"))
    }

    #[track_caller]
    fn error(&self, tool: &str, arguments: Value, kw: Kw) -> Value {
        let got = self.run_tool(tool, arguments, kw);
        let out = got.k("out");
        assert!(!truthy(out.k("ok")));
        out.k("error").clone()
    }

    /// A temporary folder, slashes forward.
    fn folder(&self) -> String {
        self.tmp().display().to_string().replace('\\', "/")
    }

    /// Two content directories with a few files (empty: the stand-in loads what the case says), and a file
    /// outside both.
    fn library(&self) -> (String, Vec<String>) {
        let root = self.folder();
        for rel in ["lib/People/Genesis 9/Genesis 9.duf", "lib/People/Genesis 9/Clothing/Jacket.duf",
                    "lib/People/Genesis 9/Poses/Sit.duf", "lib/People/Genesis 9/Broken.duf", "lib/People/Genesis 9/Ty.duf",
                    "lib/People/Genesis 9/x.dsf", "other/Props/Chair.duf", "outside.duf"] {
            let path = Path::new(&root).join(rel);
            fs::create_dir_all(path.parent().expect("a parent")).expect("making the library's folders");
            fs::File::create(&path).expect("making a library file");
        }
        let dirs = vec![format!("{root}/lib"), format!("{root}/other")];
        (root, dirs)
    }
}

// ---------------------------------------------------------------- DazScriptTest

#[test]
fn test_script_text() {
    let Some(t) = dsa() else { return };
    // rule D3: one ASCII file (DzFile and the DLL's resource) that parses as JavaScript
    let data = fs::read(script()).expect("reading the tool script");
    assert!(data.is_ascii());
    let copy = t.tmp().join("dbmcp_tools.js");
    fs::copy(script(), &copy).expect("copying the tool script");
    let r = Command::new(&t.node).arg("--check").arg(&copy).output().expect("running node --check");
    assert_eq!(r.status.code(), Some(0), "{}", String::from_utf8_lossy(&r.stderr));
}

#[test]
fn test_app_info() {
    let Some(t) = dsa() else { return };
    // rule S15: the content directories search_content searches come from Daz Studio, slashes forward
    let info = t.text("get_app_info", NO,
                      kw().raw(false).x("content", json!({"dirs": ["C:\\Lib", "D:/Other Lib"], "loads": {}})));
    same!(json!([info.k("app"), info.k("pid"), info.k("scene"), info.k("raw_script")]),
          ["DAZ Studio", 4242, "C:/scenes/test.duf", false]);
    same!(info.k("content_directories"), ["C:/Lib", "D:/Other Lib"]);
}

#[test]
fn test_scene_summary() {
    let Some(t) = dsa() else { return };
    // rule D3: tree order, bones counted not listed, lights before cameras, editor nodes left out
    let s = t.text("get_scene_summary", NO, kw());
    let rows = s.k("nodes");
    same!(pluck(rows, "path"),
          ["Genesis9", "Genesis9/hip/head/Hat", "Shirt", "Camera", "Spot", "Sun", "Group",
           "Group/Cube", "Group/Box", "Group/Sub", "Group/Sub/Cube"]);
    let kinds = dict_of(rows, "path", "kind");
    same!(json!([kinds.k("Genesis9"), kinds.k("Genesis9/hip/head/Hat"), kinds.k("Camera"), kinds.k("Spot"),
                 kinds.k("Sun"), kinds.k("Group")]), ["figure", "prop", "camera", "light", "light", "group"]);
    same!(s.k("counts"), {"nodes": 11, "figures": 2, "props": 4, "cameras": 1, "lights": 2, "bones": 4});
    let first = rows.i(0);
    same!(json!([first.k("id"), first.k("label"), first.k("bones"), first.k("selected")]), [10, "Genesis 9", 3, true]);
    not_in!("type", first); // a figure is a DzFigure (rule S20)
    same!(rows.i(3).k("type"), "DzBasicCamera");
    same!(rows.i(2).k("fitted_to"), "Genesis9");
    assert!(truthy(rows.i(4).k("hidden")));
    same!(rows.i(4).k("label"), "\u{805a}\u{5149}\u{706f}"); // non-ASCII survives the ASCII result file
    not_in!("hidden", rows.i(3));
    same!(json!([s.k("selection"), s.k("primary_selection")]), [["Genesis9"], "Genesis9"]);
    not_in!("truncated", s); // false flags are left out (rule S20)
    same!(s.k("scene"), {"file": "C:/scenes/test.duf", "needs_save": true, "frame": 0});
    let short = t.text("get_scene_summary", json!({"max_nodes": 3}), kw());
    same!(json!([arr(short.k("nodes")).len(), short.k("truncated"), short.k("counts").k("nodes")]), [3, true, 11]);
    not_in!("shown", short);
}

#[test]
fn test_find_node() {
    let Some(t) = dsa() else { return };
    // rule D3: #id, exact path, ancestor/name, name, label; ambiguity is an error
    let path = |spec: &str| t.text("get_node_details", json!({"node": spec, "properties": "none"}), kw()).k("path").clone();
    same!(path("#62"), "Group/Sub/Cube");
    same!(path("Group/Cube"), "Group/Cube");
    same!(path("Sub/Cube"), "Group/Sub/Cube");
    same!(path("Genesis9/Hat"), "Genesis9/hip/head/Hat");
    same!(path("Hat"), "Genesis9/hip/head/Hat");
    same!(path("Box"), "Group/Box");
    same!(path("Genesis 9"), "Genesis9"); // a label, when no name matches
    same!(path("\u{805a}\u{5149}\u{706f}"), "Spot");
    let e = t.error("get_node_details", json!({"node": "Cube"}), kw());
    same!(e.k("code"), "invalid_arguments");
    is_in!("Group/Cube (#61)", e.k("message"));
    is_in!("Group/Sub/Cube (#62)", e.k("message"));
    not_in!("Box", e.k("message")); // the label "Cube" is not looked at when names match
    is_in!("hip", t.error("get_node_details", json!({"node": "hip"}), kw()).k("message")); // two figures' hips
    for missing in ["Nope", "#999", "Group/Nope", "Manip"] {
        same_msg!(missing; t.error("get_node_details", json!({"node": missing}), kw()).k("code"), "invalid_arguments");
    }
    // clothing fitted to a figure is parented to it in Daz Studio and has bones of the same names (seen live):
    // "figure/bone" is the figure's own bone, the clothing's is named through the clothing
    let fitted = json!([{"name": "G9", "id": 1, "cls": "DzFigure", "children": [
        bone("hip", vec![bone("l_upperarm", vec![], json!({"id": 3}))], json!({"id": 2})),
        {"name": "Shirt", "id": 4, "cls": "DzFigure", "children": [
            bone("hip", vec![bone("l_upperarm", vec![], json!({"id": 6}))], json!({"id": 5})),
            {"name": "Patch", "id": 9, "cls": "DzFigure", "children": [bone("l_upperarm", vec![], json!({"id": 10}))]}]},
        {"name": "Lashes", "id": 7, "cls": "DzFigure", "children": [bone("head", vec![], json!({"id": 8}))]}]}]);

    let found = |spec: &str| {
        t.text("get_node_details", json!({"node": spec, "properties": "none"}), kw().nodes(fitted.clone())).k("id").clone()
    };
    same!(json!([found("G9/l_upperarm"), found("Shirt/l_upperarm"), found("G9/Shirt/l_upperarm")]), [3, 6, 6]);
    same!(json!([found("G9/hip/l_upperarm"), found("G9/Shirt/hip/l_upperarm"), found("Patch/l_upperarm")]), [3, 6, 10]);
    same!(found("G9/head"), 8); // only the child figure has one: no preference needed
    is_in!("3 nodes match",
           t.error("get_node_details", json!({"node": "l_upperarm"}), kw().nodes(fitted.clone())).k("message"));
}

#[test]
fn test_node_details() {
    let Some(t) = dsa() else { return };
    // rule D3
    let d = t.text("get_node_details", json!({"node": "Genesis9"}), kw());
    same!(json!([d.k("name"), d.k("label"), d.k("kind"), d.k("children"), d.k("bones"), d.k("selected")]),
          ["Genesis9", "Genesis 9", "figure", ["hip"], 3, true]);
    same!(d.k("object"), {"shapes": 1, "modifiers": 2, "materials": 18, "vertices": 25182});
    // rule S20: no parent, no asset, visible, channels at rest, the total equal to the children listed
    for absent in ["parent", "asset", "visible", "visible_in_render", "channels", "children_total", "fitted_to"] {
        not_in!(absent, d);
    }
    // changed only: the user's own values, not what other properties add (ERC), nor values at their default
    same!(map(d.k("properties"), |p| json!([p.k("name"), p["owner"]])),
          [["XTranslate", null], ["body_bs_Smile", "body_bs_Smile"]]);
    let smile = d.k("properties").i(1);
    same!(json!([smile.k("label"), smile.k("group"), smile.k("value"), smile.k("default")]),
          ["Smile", "Morphs/Expressions", 0.5, 0]);
    same!(d.k("properties_total"), 4);
    not_in!("properties_matched", d); // as many as are listed
    let everything = t.text("get_node_details", json!({"node": "Genesis9", "properties": "all"}), kw());
    same!(arr(everything.k("properties")).len(), 4);
    let driven = first(everything.k("properties"), |p| p.k("name") == "body_ctrl_Erc");
    same!(json!([driven.k("value"), driven.k("raw")]), [0.3, 0]);
    same!(map(everything.k("properties"), |p| p["type"].clone()), ["bool", null, null, null]);
    let found = t.text("get_node_details", json!({"node": "Genesis9", "properties": "all", "filter": "expressions"}), kw());
    same!(pluck(found.k("properties"), "name"), ["body_bs_Smile"]);
    let few = t.text("get_node_details", json!({"node": "Genesis9", "properties": "all", "max_properties": 1}), kw());
    same!(json!([arr(few.k("properties")).len(), few.k("properties_matched")]), [1, 4]);
    not_in!("properties_shown", few);
    let shirt = t.text("get_node_details", json!({"node": "Shirt", "properties": "none"}), kw());
    same!(shirt.k("fitted_to"), "Genesis9");
    not_in!("properties", shirt);
}

#[test]
fn test_property_kinds() {
    let Some(t) = dsa() else { return };
    // rule D3: enum, bool and color are int properties in Daz Studio; each is reported as itself. A float colour
    // (Iray's) is a color property: it gives its linear value as stored, not the 8-bit one
    let props = json!([
        {"name": "Mode", "cls": "DzEnumProperty", "value": 2, "def": 0, "items": ["a", "b", "c"]},
        {"name": "On", "cls": "DzBoolProperty", "value": 0, "def": 1},
        {"name": "Tint", "cls": "DzColorProperty", "value": 255, "raw": 255, "def": 255, "color": [0, 0, 255]},
        {"name": "Glow", "cls": "DzFloatColorProperty", "fcolor": [0.5, 0.25, 1], "fdef": [1, 1, 1]},
        {"name": "Fog", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1], "fdef": [1, 1, 1]},
        {"name": "Count", "cls": "DzIntProperty", "value": 3, "def": 3, "min": 1, "max": 9, "clamped": true},
        {"name": "Free", "value": 2, "def": 1, "min": 0, "max": 9},
        {"name": "Note", "cls": "DzStringProperty", "value": "x".repeat(300)},
        {"name": "Map", "value": 1, "def": 1, "map": "C:/t/diffuse.png", "locked": true, "hidden": true},
        // Daz Studio may give a map's path with backslashes: D3 gives forward slashes, as set_surface does
        {"name": "Bump", "value": 1, "def": 1, "map": "C:\\t\\bump.png"}]);
    let d = t.text("get_node_details", json!({"node": "N", "properties": "all"}),
                   kw().nodes(json!([{"name": "N", "id": 1, "props": props}])));
    let rows = by(d.k("properties"), "name");
    same!(json!([rows.k("Mode").k("type"), rows.k("Mode").k("value"), rows.k("Mode").k("item")]), ["enum", 2, "c"]);
    same!(json!([rows.k("On").k("type"), rows.k("On").k("value")]), ["bool", false]);
    same!(json!([rows.k("Tint").k("type"), rows.k("Tint").k("value")]), ["color", [0, 0, 255]]);
    same!(json!([rows.k("Glow").k("type"), rows.k("Glow").k("value")]), ["float_color", [0.5, 0.25, 1]]);
    same!(json!([rows.k("Count").k("type"), rows.k("Count").k("min"), rows.k("Count").k("max")]), ["int", 1, 9]);
    // rule S20: the default only when it differs from the value, the limits only when they apply
    not_in!("default", rows.k("Count"));
    same!(json!([rows.k("Free").k("value"), rows.k("Free").k("default")]), [2, 1]);
    not_in!("min", rows.k("Free"));
    assert!(st(rows.k("Note").k("value")).ends_with("...[cut]"));
    same!(json!([rows.k("Map").k("map"), rows.k("Map").k("locked"), rows.k("Map").k("hidden")]),
          ["C:/t/diffuse.png", true, true]);
    same!(rows.k("Bump").k("map"), "C:/t/bump.png");
    let changed = t.text("get_node_details", json!({"node": "N"}), kw().nodes(json!([{"name": "N", "id": 1, "props": props}])));
    same!(pluck(changed.k("properties"), "name"), ["Mode", "On", "Glow", "Free"]);
}

#[test]
fn test_capture() {
    let Some(t) = dsa() else { return };
    // rule D4: scaled to max_size keeping the aspect, JPEG 85 by default, [image, text]
    let got = t.ok("capture_viewport", NO, kw().viewport(json!({"width": 2048, "height": 1024, "color": [90, 90, 90]})));
    let [image, info] = arr(got.k("out").k("content")).as_slice() else { panic!("not two blocks: {got}") };
    same!(image, {"type": "image", "file": "viewport.jpg", "mime_type": "image/jpeg"});
    same!(map(got.k("saved"), |s| json!([s.k("format"), s.k("quality"), s.k("width"), s.k("height")])),
          [["JPG", 85, 1024, 512]]);
    assert!(st(got.k("saved").i(0).k("path")).ends_with("viewport.jpg"));
    let info = parse(info.k("text"));
    same!(json!([info.k("width"), info.k("height"), info.k("captured")]), [1024, 512, [2048, 1024]]);
    let png = t.ok("capture_viewport", json!({"format": "png", "max_size": 4000}),
                   kw().viewport(json!({"width": 800, "height": 600, "color": [0, 0, 30]})));
    same!(png.k("out").k("content").i(0).k("mime_type"), "image/png");
    same!(map(png.k("saved"), |s| json!([s.k("format"), s.k("width")])), [["PNG", 800]]); // never scaled up
    // plan item 91: the Iray preview's image has an alpha channel (Qt's formats 5, 6, 17, 18), which a JPEG shows as
    // noise; without it the bytes keep their order, or red and blue would change places
    for (pixels, kept) in [(4, 4), (5, 4), (6, 4), (16, 16), (17, 16), (18, 16)] {
        for format in ["jpeg", "png"] {
            let view = json!({"width": 2048, "height": 1024, "color": [90, 90, 90], "pixels": pixels, "style": "NVIDIA Iray"});
            let got = t.ok("capture_viewport", json!({"format": format}), kw().viewport(view));
            same!(map(got.k("saved"), |s| s.k("pixels").clone()), [kept]);
            is_in!("capture again", parse(got.k("out").k("content").i(1).k("text")).k("note"));
        }
    }
    assert!(info.get("note").is_none(), "{info}");
    is_in!("black", t.error("capture_viewport", NO, kw().viewport(json!({"width": 640, "height": 480}))).k("message"));
    let e = t.error("capture_viewport", NO, kw().viewport(json!({"width": 1, "height": 1, "isNull": true})));
    same!(e.k("code"), "failed");
}

#[test]
fn test_raw_script() {
    let Some(t) = dsa() else { return };
    // rule D5: value as JSON, print collected, one undo step also on failure, off means disabled
    let got = t.ok("run_daz_script", json!({"code": "print('a', 1); var n = Scene.getNodeList().length; ({n: n})"}), kw());
    same!(parse(got.k("out").k("content").i(0).k("text")), {"value": {"n": 16}, "printed": "a 1"});
    same!(got.k("undo"), ["hold", "Ropeway script"]);
    same!(got.k("printed"), []); // nothing reached Daz Studio's own print
    let got = t.ok("run_daz_script", json!({"code": "[Scene.findNodeByElementID(10), 2]"}), kw());
    same!(parse(got.k("out").k("content").i(0).k("text")),
          {"value": [{"class": "DzFigure", "name": "Genesis9", "label": "Genesis 9", "id": 10}, 2]});
    let got = t.ok("run_daz_script", json!({"code": "var x = 1"}), kw());
    same!(parse(got.k("out").k("content").i(0).k("text")), {"value": null});
    let got = t.ok("run_daz_script", json!({"code": "'\u{e4}' + 'x'.repeat(30000)"}), kw());
    let value = parse(got.k("out").k("content").i(0).k("text")).k("value").clone();
    let value = st(&value);
    assert!(value.starts_with("\u{e4}x") && value.ends_with("...[cut]") && value.chars().count() < 20100);
    let got = t.run_tool("run_daz_script", json!({"code": "print('before'); undefinedThing.call()"}), kw());
    same!(got.k("out").k("error").k("code"), "failed");
    is_in!("undefinedThing", got.k("out").k("error").k("message"));
    is_in!("printed before the error:\nbefore", got.k("out").k("error").k("message"));
    same!(got.k("undo"), ["hold", "Ropeway script"]);
    let off = t.run_tool("run_daz_script", json!({"code": "1"}), kw().raw(false));
    same!(off.k("out").k("error").k("code"), "disabled");
    same!(off.k("undo"), []);
}

#[test]
fn test_unknown_tool() {
    let Some(t) = dsa() else { return };
    same!(t.error("no_such_tool", NO, kw()).k("code"), "failed");
}

#[test]
fn test_load_content() {
    let Some(t) = dsa() else { return };
    // rules D6 and D7: one undo step; the target alone selected; the "new figure or preset?" question answered in
    // advance and the user's own settings put back, also when the load fails
    let (root, dirs) = t.library();
    let g9 = format!("{}/People/Genesis 9/Genesis 9.duf", dirs[0]);
    let sit = format!("{}/People/Genesis 9/Poses/Sit.duf", dirs[0]);
    let jacket = format!("{}/People/Genesis 9/Clothing/Jacket.duf", dirs[0]);
    let ty = format!("{}/People/Genesis 9/Ty.duf", dirs[0]);
    let chair = format!("{}/Props/Chair.duf", dirs[1]);
    let broken = format!("{}/People/Genesis 9/Broken.duf", dirs[0]);
    let loads = json!({g9.as_str(): {"ok": true, "nodes": [{"name": "Genesis9", "label": "Genesis 9 (2)", "cls": "DzFigure",
                                                         "object": {}, "children": [bone("hip", vec![bone("pelvis", vec![], NO)], NO)]}]},
                       jacket.as_str(): {
                           "ok": true, "parent": "selection",
                           "nodes": [{"name": "Jacket", "cls": "DzFigure", "object": {}, "children": [bone("hip", vec![], NO)]}]},
                       sit.as_str(): {"ok": true, "apply": {"XTranslate": 5}},
                       ty.as_str(): {  // a character swapping an add-on, as seen live
                           "ok": true, "parent": "selection", "nodes": [{"name": "Brows", "cls": "DzFigure"}], "remove": ["Hat"]},
                       chair.as_str(): {"ok": true, "nodes": [{"name": "Chair", "object": {}}]},
                       broken.as_str(): {"ok": false, "nodes": [{"name": "Half", "object": {}}]}});
    let content = json!({"dirs": dirs, "loads": loads});

    let got = t.ok("load_content", json!({"path": "/People/Genesis 9/Genesis 9.duf"}), kw().x("content", content.clone()));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("file"), pluck(r.k("added"), "label"), r.k("added_total"), r.k("target")]),
          ["/People/Genesis 9/Genesis 9.duf", ["Genesis 9 (2)"], 3, null]);
    not_in!("note", r);
    not_in!("removed_total", r);
    same!(got.k("undo"), ["hold", "Ropeway load_content"]);
    let load = got.k("loads").i(0);
    same!(json!([load.k("file"), load.k("merge"), load.k("hold")]), [g9, true, true]);
    same!(json!([load.k("selection"), load.k("selected")]), [null, []]); // Genesis9 was selected: not any more
    same!(load.k("settings"), {SHOW: "false", PRESET: "false"});
    same!(got.k("settings"), {}); // absent before, absent after
    assert!(num(got.k("events")) > 0.0);

    let got = t.ok("load_content", json!({"path": "People/Genesis 9/Clothing/Jacket.duf", "target": "Genesis 9"}),
                   kw().x("content", content.clone()).x("settings", json!({SHOW: "true", PRESET: "false"})));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([pluck(r.k("added"), "path"), r.k("added_total"), r.k("target")]),
          [["Genesis9/Jacket"], 2, "Genesis9"]);
    let load = got.k("loads").i(0);
    same!(json!([load.k("selection"), load.k("selected")]), ["Genesis9", ["Genesis9"]]);
    same!(load.k("settings"), {SHOW: "false", PRESET: "true"});
    same!(got.k("settings"), {SHOW: "true", PRESET: "false"}); // the user's own answers are back

    let got = t.ok("load_content", json!({"path": sit.replace('/', "\\"), "target": "#10"}), kw().x("content", content.clone()));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("file"), r.k("added"), r.k("added_total")]), ["/People/Genesis 9/Poses/Sit.duf", [], 0]);
    is_in!("applied to target", r.k("note"));
    same!(first(got.k("state"), |n| alike(n.k("id"), &json!(10))).k("props").k("XTranslate"), 5);
    let r = t.text("load_content", json!({"path": "/People/Genesis 9/Ty.duf", "target": "Genesis9"}),
                   kw().x("content", content.clone()));
    same!(json!([pluck(r.k("added"), "path"), r.k("added_total"), r.k("removed_total")]),
          [["Genesis9/Brows"], 1, 1]); // the hat went
    let r = t.text("load_content", json!({"path": "/Props/Chair.duf"}), kw().x("content", content.clone())); // the second directory
    same!(pluck(r.k("added"), "path"), ["Chair"]);

    for (path, words) in [("/People/Genesis 9/x.dsf".to_string(), ".duf files only"),
                          ("/People/../People/Genesis 9/Genesis 9.duf".to_string(), "'..'"),
                          (format!("{root}/outside.duf"), "not inside a content directory"),
                          ("/People/Nope.duf".to_string(), "no file"), (format!("{}/People/Nope.duf", dirs[0]), "no file")] {
        let got = t.run_tool("load_content", json!({"path": path}),
                             kw().x("content", content.clone()).x("settings", json!({SHOW: "true"})));
        same_msg!(path; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), path);
        same_msg!(path; json!([got.k("loads"), got.k("undo"), got.k("settings")]), [[], [], {SHOW: "true"}]);
    }
    let got = t.run_tool("load_content", json!({"path": "/Props/Chair.duf", "target": "Nope"}), kw().x("content", content.clone()));
    same!(json!([got.k("out").k("error").k("code"), got.k("loads")]), ["invalid_arguments", []]);
    // Daz Studio reports a failed load: the undo step is cancelled (taking back what it added), settings go back
    let got = t.run_tool("load_content", json!({"path": "/People/Genesis 9/Broken.duf"}),
                         kw().x("content", content.clone()).x("settings", json!({PRESET: "true"})));
    same!(got.k("out").k("error").k("code"), "failed");
    same!(json!([got.k("undo"), got.k("settings")]), [["hold", "cancel"], {PRESET: "true"}]);
}

#[test]
fn test_set_properties() {
    let Some(t) = dsa() else { return };
    // rules D6 and D8: names, then names ignoring case, then labels; every change checked before any is made;
    // limits reported; one undo step, cancelled when a change fails part-way
    let props = json!([
        {"name": "Mode", "cls": "DzEnumProperty", "value": 0,
         "items": ["Dome and Scene", "Dome Only", "Sun-Sky Only", "Scene Only"]},
        {"name": "On", "cls": "DzBoolProperty", "value": 0},
        {"name": "Tint", "cls": "DzColorProperty", "value": 0, "color": [255, 255, 255]},
        {"name": "Sky", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1]},
        {"name": "Count", "cls": "DzIntProperty", "value": 3, "min": 1, "max": 9, "clamped": true},
        {"name": "Bend", "label": "弯曲", "value": 0, "min": -135, "max": 20, "clamped": true},
        {"name": "Free", "value": 0, "min": 0, "max": 1},
        {"name": "Dial", "alias": true, "value": 0},
        {"name": "Note", "cls": "DzStringProperty", "value": "x"},
        {"name": "Fixed", "value": 1, "locked": true},
        {"name": "Point At", "cls": "DzNumericNodeProperty", "value": 0},
        {"name": "Twin"}, {"name": "Twin"}, {"name": "Flaky", "broken": true}]);
    let modifier = json!({"name": "m", "props": [{"name": "body_bs_Smile", "label": "Smile", "value": 0, "erc": 0.25},
                                                 {"name": "Dial", "value": 0}]});
    let nodes = json!([{"name": "N", "id": 1, "props": props, "object": {"modifiers": [modifier]}}]);
    let changes = json!([
        {"node": "N", "property": "Mode", "value": 3},
        {"node": "N", "property": "on", "value": true},  // a name, ignoring case
        {"node": "N", "property": "Tint", "value": [10, 20, 30]},
        {"node": "N", "property": "Count", "value": 12},
        {"node": "N", "property": "弯曲", "value": -20},  // a label
        {"node": "N", "property": "Free", "value": 3},  // not clamped: kept as given
        {"node": "N", "property": "body_bs_Smile", "value": 0.5},  // a morph on the figure's object
        {"node": "N", "property": "Dial", "value": 0.4},  // the alias gives way
        {"node": "#1", "property": "Count", "value": 5},
        {"node": "N", "property": "Sky", "value": [0.5, 0.25, 0]}]);  // a float colour: linear
    let got = t.ok("set_properties", json!({"changes": changes}), kw().nodes(nodes.clone()));
    let rows = parse(got.k("out").k("content").i(0).k("text")).k("changed").clone();
    same!(got.k("undo"), ["hold", "Ropeway set_properties"]);
    // rule D18: a modifier's property is reported as its address, "<modifier>/<name>"
    same!(map(&rows, |r| json!([r.k("property"), r.k("before"), r.k("after")])),
          [["Mode", 0, 3], ["On", false, true], ["Tint", [255, 255, 255], [10, 20, 30]],
           ["Count", 3, 9], ["Bend", 0, -20], ["Free", 0, 3], ["m/body_bs_Smile", 0.25, 0.75],
           ["m/Dial", 0, 0.4], ["Count", 9, 5], ["Sky", [1, 1, 1], [0.5, 0.25, 0]]]);
    same!(json!([rows.i(0).k("item"), rows.i(4).k("label"), rows.i(6).k("raw")]), ["Scene Only", "弯曲", 0.5]);
    same!(json!([rows.i(3).k("requested"), rows.i(3).k("clamped"), rows.i(3).k("min"), rows.i(3).k("max")]),
          [12, true, 1, 9]);
    not_in!("clamped", rows.i(5));
    let state = got.k("state").i(0).k("props");
    same!(json!([state.k("Mode"), state.k("On"), state.k("Tint"), state.k("Count"), state.k("Bend"),
                 state.k("body_bs_Smile"), state.k("Dial"), state.k("Sky")]),
          [3, 1, [10, 20, 30], 5, -20, 0.5, 0.4, [0.5, 0.25, 0]]);
    // a float beyond its limits: Daz Studio would keep the raw value it is given (measured), so the limit is set
    let got = t.ok("set_properties", json!({"changes": [{"node": "N", "property": "Bend", "value": -200}]}),
                   kw().nodes(nodes.clone()));
    let row = parse(got.k("out").k("content").i(0).k("text")).k("changed").i(0).clone();
    same!(json!([row.k("after"), row.k("requested"), row.k("clamped"), row.k("min"), row.k("max")]),
          [-135, -200, true, -135, 20]);
    not_in!("raw", row);
    same!(got.k("state").i(0).k("props").k("Bend"), -135);

    let bad = [(json!({"node": "N", "property": "Mode", "value": 4}), "item index: 0 Dome and Scene, 1 Dome Only"),
               (json!({"node": "N", "property": "Mode", "value": 1.5}), "item index"),
               (json!({"node": "N", "property": "On", "value": 1}), "true or false"),
               (json!({"node": "N", "property": "Tint", "value": [1, 2]}), "[r, g, b]"),
               (json!({"node": "N", "property": "Tint", "value": [1, 2, 256]}), "[r, g, b]"),
               (json!({"node": "N", "property": "Sky", "value": [10, 20, 30]}), "linear colour [r, g, b], each 0 to 1"),
               (json!({"node": "N", "property": "Sky", "value": [0.5, 0.5]}), "linear colour"),
               (json!({"node": "N", "property": "Count", "value": 2.5}), "whole number"),
               (json!({"node": "N", "property": "Bend", "value": true}), "must be a number"),
               (json!({"node": "N", "property": "Note", "value": 1}), "DzStringProperty"),
               (json!({"node": "N", "property": "Point At", "value": 1}), "DzNumericNodeProperty"),
               (json!({"node": "N", "property": "Fixed", "value": 0}), "locked"),
               (json!({"node": "N", "property": "Twin", "value": 0}), "2 properties"),
               (json!({"node": "N", "property": "mod", "value": 0}), "names that contain it: Mode"),
               (json!({"node": "N", "property": "zzz", "value": 0}), "get_node_details"),
               (json!({"node": "Nope", "property": "Mode", "value": 0}), "no node")];
    for (change, words) in &bad {
        let got = t.run_tool("set_properties", json!({"changes": [{"node": "N", "property": "Free", "value": 1}, change]}),
                             kw().nodes(nodes.clone()));
        let message = st(got.k("out").k("error").k("message"));
        same_msg!(change; got.k("out").k("error").k("code"), "invalid_arguments");
        assert!(message.starts_with("changes[1]: "), "{message}");
        is_in!(words, message);
        same_msg!(change; json!([got.k("undo"), got.k("state").i(0).k("props").k("Free")]), [[], 0]); // nothing changed
    }
    let got = t.run_tool("set_properties", json!({"changes": [{"node": "N", "property": "Free", "value": 1},
                                                               {"node": "N", "property": "Flaky", "value": 1}]}),
                         kw().nodes(nodes.clone()));
    same!(json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", ["hold", "cancel"]]);
    // rule D8: on a keyed property, or at a frame other than 0, Daz Studio keys the current frame: said
    let keyed = json!([{"name": "N", "id": 1, "props": [{"name": "Free", "value": 0, "max": 9, "keys": [[0, 0], [1600, 5]]},
                                                        {"name": "Still", "value": 0, "max": 9}]}]);
    for (time, still) in [(0, Value::Null), (480, json!(3))] {
        let got = t.ok("set_properties", json!({"changes": [{"node": "N", "property": "Free", "value": 2},
                                                            {"node": "N", "property": "Still", "value": 1}]}),
                       kw().nodes(keyed.clone()).x("timeline", json!({"time": time})));
        let rows = parse(got.k("out").k("content").i(0).k("text")).k("changed").clone();
        let frame = f64::from(time) / 160.0;
        same!(map(&rows, |r| r["keyed_frame"].clone()), [frame, still]);
        let keys = got.k("state").i(0).get("keys").cloned().unwrap_or_else(|| json!({}));
        is_in!(json!([time, 2, 2]), keys.k("Free"));
        let want = if time == 0 { Value::Null } else { json!([[0, 0, 2], [480, 1, 2]]) };
        check(&keys["Still"], &want, String::new);
    }
}

#[test]
fn test_set_keyframes() {
    let Some(t) = dsa() else { return };
    // rules D6 and D17: keys at frames (the property's own value, limits applied), removing keys in a range, the
    // timeline first; one undo step
    let props = json!([
        {"name": "XRotate", "value": 0, "min": -45, "max": 45, "clamped": true},
        {"name": "YRotate", "value": 0, "min": -180, "max": 180, "keys": [[0, 0], [800, 10], [1600, 20],
                                                                           [3200, 40]]},
        {"name": "Visible", "cls": "DzBoolProperty", "value": 1},
        {"name": "Fixed", "value": 0, "fixed": true}, {"name": "Locked", "value": 0, "locked": true}]);
    let modifier = json!({"name": "m", "props": [{"name": "body_bs_Smile", "value": 0, "max": 1, "erc": 0.25}]});
    let nodes = json!([{"name": "N", "id": 1, "props": props, "object": {"modifiers": [modifier]}}]);
    let args = json!({"keys": [{"node": "N", "property": "XRotate", "frames": [0, 10, 30], "values": [5, 60, -10]},
                               {"node": "N", "property": "YRotate", "remove": [5, 10]},
                               {"node": "#1", "property": "body_bs_Smile", "frames": [10, 20], "values": [1, 0.5]}],
                      "interpolation": "linear"});
    let got = t.ok("set_keyframes", args, kw().nodes(nodes.clone()));
    same!(got.k("undo"), ["hold", "Ropeway set_keyframes"]);
    let out = parse(got.k("out").k("content").i(0).k("text"));
    let rows = out.k("keys");
    same!(map(rows.i(0).k("keyed"), |k| json!([k.k("frame"), k.k("before"), k.k("after")])),
          [[0, 0, 5], [10, 5, 45], [30, 45, -10]]); // 60 is beyond the limits: 45
    same!(json!([rows.i(0).k("keyed").i(1).k("requested"), rows.i(0).k("min"), rows.i(0).k("max")]), [60, -45, 45]);
    not_in!("requested", rows.i(0).k("keyed").i(0));
    same!(json!([rows.i(0).k("keys"), rows.i(0).k("frames")]), [3, [0, 30]]);
    same!(json!([rows.i(1).k("removed"), rows.i(1).k("keys"), rows.i(1).k("frames")]), [2, 2, [0, 20]]);
    not_in!("keyed", rows.i(1));
    same!(map(rows.i(2).k("keyed"), |k| json!([k.k("frame"), k.k("after")])), [[10, 1], [20, 0.5]]); // own values
    same!(json!([rows.i(2).k("keys"), rows.i(2).k("frames")]), [3, [0, 20]]); // the old value stays as a key at 0
    not_in!("timeline", out);
    let keys = got.k("state").i(0).k("keys");
    same!(keys.k("XRotate"), [[0, 5, 0], [1600, 45, 0], [4800, -10, 0]]); // linear, as asked
    same!(keys.k("YRotate"), [[0, 0, 2], [3200, 40, 2]]);
    same!(keys.k("body_bs_Smile"), [[0, 0, 2], [1600, 1, 0], [3200, 0.5, 0]]);
    same!(got.k("timeline").k("time"), 0);
    // get_node_details: keyed properties count as changed and give their keys
    let details = t.text("get_node_details", json!({"node": "N"}), kw().nodes(nodes.clone()));
    let mut keyed = Map::new();
    for p in arr(details.k("properties")) {
        if has(p, "keys") {
            keyed.insert(st(p.k("name")).to_string(), json!([p.k("keys"), p.k("frames")]));
        }
    }
    same!(keyed, {"YRotate": [4, [0, 20]]});
    // removing every key leaves the property without animation, with no key at all (measured, the stub's note);
    // a range without keys removes none
    let got = t.ok("set_keyframes", json!({"keys": [{"node": "N", "property": "YRotate", "remove": [0, 20]},
                                                    {"node": "N", "property": "XRotate", "remove": [0, 99]}]}),
                   kw().nodes(nodes.clone()));
    let rows = parse(got.k("out").k("content").i(0).k("text")).k("keys").clone();
    same!(map(&rows, |r| json!([r.k("removed"), r.k("keys")])), [[4, 0], [0, 0]]);
    same!(got.k("state").i(0).k("keys"), {"YRotate": []});
}

#[test]
fn test_set_keyframes_timeline() {
    let Some(t) = dsa() else { return };
    // rule D17: the timeline is set first (keys then fall on the new frames); one undo takes back a play range
    // wider than the new range: the range is widened, the play range set, then the range narrowed
    let nodes = json!([{"name": "N", "id": 1, "props": [{"name": "XRotate", "value": 0, "min": -90, "max": 90}]}]);
    let old = json!({"step": 160, "anim": [0, 4800 * 4], "play": [480, 4800 * 3], "time": 0});
    let args = json!({"timeline": {"fps": 24, "range": [0, 48], "frame": 12},
                      "keys": [{"node": "N", "property": "XRotate", "frames": [24], "values": [30]}]});
    let got = t.ok("set_keyframes", args, kw().nodes(nodes.clone()).x("timeline", old.clone()));
    let out = parse(got.k("out").k("content").i(0).k("text"));
    same!(out.k("timeline"), {"before": {"fps": 30, "range": [0, 120], "play_range": [3, 90], "frame": 0},
                              "after": {"fps": 24, "range": [0, 48], "play_range": [0, 48], "frame": 12}});
    same!(got.k("timeline"), {"step": 200, "anim": [0, 9600], "play": [0, 9600], "time": 2400});
    same!(got.k("timelineCalls"), [["anim", 0, 19200], ["play", 0, 9600], ["anim", 0, 9600]]);
    same!(got.k("state").i(0).k("keys").k("XRotate"), [[0, 0, 2], [4800, 30, 2]]); // frame 24 at 24 fps
    is_in!("other frames", out.k("note"));
    not_in!("warning", out);
    // a play range of its own, inside the range; a frame rate that is not a whole number of ticks
    let got = t.ok("set_keyframes", json!({"timeline": {"fps": 7, "range": [10, 20], "play_range": [12, 15]}}),
                   kw().nodes(nodes.clone()).x("timeline", old.clone()));
    let out = parse(got.k("out").k("content").i(0).k("text"));
    same!(got.k("timeline").k("step"), 686);
    same!(json!([out.k("timeline").k("after").k("range"), out.k("timeline").k("after").k("play_range")]),
          [[10, 20], [12, 15]]);
    is_in!("6.997 fps", out.k("warning"));
    same!(out.k("keys"), []);
}

#[test]
fn test_set_keyframes_checks_first() {
    let Some(t) = dsa() else { return };
    // rule D17: every item is checked before anything changes; one bad item changes nothing
    let props = json!([{"name": "XRotate", "value": 0, "min": -90, "max": 90}, {"name": "YRotate", "value": 0},
                       {"name": "Visible", "cls": "DzBoolProperty", "value": 1},
                       {"name": "Fixed", "value": 0, "fixed": true}, {"name": "Locked", "value": 0, "locked": true}]);
    let nodes = json!([{"name": "N", "id": 1, "props": props}]);
    let good = json!({"node": "N", "property": "XRotate", "frames": [1], "values": [2]});
    let bad = [(json!({"node": "N", "property": "Visible", "frames": [1], "values": [1]}), "DzBoolProperty"),
               (json!({"node": "N", "property": "Fixed", "frames": [1], "values": [1]}), "cannot be animated"),
               (json!({"node": "N", "property": "Locked", "frames": [1], "values": [1]}), "locked"),
               (json!({"node": "N", "property": "XRotate", "frames": [1, 2], "values": [1]}), "same length"),
               (json!({"node": "N", "property": "XRotate", "frames": [1, 1], "values": [1, 2]}), "frame 1 is given twice"),
               (json!({"node": "N", "property": "XRotate", "frames": [1.5], "values": [1]}), "whole frame"),
               (json!({"node": "N", "property": "XRotate", "frames": [1], "values": [true]}), "must be a number"),
               (json!({"node": "N", "property": "XRotate"}), "remove, or both"),
               (json!({"node": "N", "property": "XRotate", "remove": [5, 2]}), "first not after last"),
               (json!({"node": "N", "property": "Nope", "frames": [1], "values": [1]}), "no property"),
               (json!({"node": "#1", "property": "XRotate", "frames": [3], "values": [1]}), "same property as keys[0]")];
    for (item, words) in &bad {
        let got = t.run_tool("set_keyframes", json!({"keys": [good, item]}), kw().nodes(nodes.clone()));
        let message = st(got.k("out").k("error").k("message"));
        same_msg!(item; got.k("out").k("error").k("code"), "invalid_arguments");
        assert!(message.starts_with("keys[1]"), "{message}");
        is_in!(words, message);
        same_msg!(item; json!([got.k("undo"), got.k("state").i(0)["keys"]]), [[], null]); // nothing changed
    }
    let frames600: Vec<i64> = (0..600).collect();
    let frames401: Vec<i64> = (0..401).collect();
    let cases = [
        (json!({}), "nothing to do"), (json!({"keys": [good], "interpolation": "bezier"}), "one of tcb"),
        (json!({"keys": [good], "timeline": {"range": [9, 3]}}), "timeline.range"),
        (json!({"keys": [good], "timeline": {"fps": 0}}), "timeline.fps"),
        (json!({"keys": [dict(&good, json!({"frames": frames600, "values": vec![0; 600]})),
                         dict(&good, json!({"property": "YRotate", "frames": frames401, "values": vec![0; 401]}))]}),
         "1001 keys in one call: at most 1000")];
    for (args, words) in cases {
        let mut args = args;
        if has(&args, "keys") {
            // with a new frame rate, which must not be set either
            let mut timeline = json!({"fps": 24});
            extend(&mut timeline, args.get("timeline").cloned().unwrap_or_else(|| json!({})));
            args = dict(&args, json!({"timeline": timeline}));
        }
        let got = t.run_tool("set_keyframes", args.clone(), kw().nodes(nodes.clone()));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same!(json!([got.k("undo"), got.k("timeline").k("step")]), [[], 160]); // the timeline too
    }
}

#[test]
fn test_create_node() {
    let Some(t) = dsa() else { return };
    // rules D6 and D9: named after its kind, unique; photometric spot and point lights; placed at the viewport's
    // camera unless told otherwise; nothing made when an argument is wrong
    let got = t.ok("create_node", json!({"kind": "spot_light", "label": "Key", "position": [10, 150, 200]}),
                   kw().nodes(json!([{"name": "Spotlight", "id": 5, "cls": "DzSpotLight"}])));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(got.k("undo"), ["hold", "Ropeway create_node"]);
    same!(json!([r.k("created").k("path"), r.k("created").k("label"), r.k("created").k("kind"), r.k("created").k("type"),
                 r.k("photometric"), r.k("position")]), ["Spotlight 2", "Key", "light", "DzSpotLight", true,
                                                         [10, 150, 200]]);
    let state = by(got.k("state"), "path");
    let made = state.k("Spotlight 2");
    same!(made.k("props").k("Photometric Mode"), 1);
    let r = t.text("create_node", json!({"kind": "camera"}), kw().nodes(json!([])));
    same!(json!([r.k("created").k("path"), r.k("created").k("label"), r.k("created").k("type")]),
          ["Camera", "Camera", "DzBasicCamera"]);
    same!(json!([r.k("position"), r.k("rotation")]), [[0, 150, 400], [-10, 0, 0]]); // the viewport's view
    not_in!("photometric", r);
    let got = t.ok("create_node", json!({"kind": "point_light", "aim_at": "Hat", "rotation": [0, 45, 0]}), kw());
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let state = by(got.k("state"), "path");
    let made = state.k("Point Light");
    same!(json!([made.k("aim"), r.k("aimed_at"), r.k("photometric")]), [[0.5, 0.5, 0.5], "Genesis9/hip/head/Hat", true]);
    same!(json!([r.k("position"), r.k("rotation")]), [[0, 150, 400], [0, 45, 0]]);
    not_in!("photometric", t.text("create_node", json!({"kind": "distant_light"}), kw()));
    let r = t.text("create_node", json!({"kind": "null", "label": "Pivot"}), kw().nodes(json!([]))); // an empty node, at the origin
    same!(json!([r.k("created").k("path"), r.k("created").k("label"), r.k("created").k("type"), r.k("position"),
                 r.k("rotation")]), ["Null", "Pivot", "DzNode", [0, 0, 0], [0, 0, 0]]);
    for (args, words) in [(json!({"kind": "lamp"}), "kind must be one of"),
                          (json!({"kind": "camera", "position": [1, 2]}), "[x, y, z]"),
                          (json!({"kind": "camera", "rotation": [1, "a", 3]}), "rotation[1]"),
                          (json!({"kind": "camera", "aim_at": "Nope"}), "no node"),
                          (json!({"kind": "null", "aim_at": "Hat"}), "a null cannot aim")] {
        let got = t.run_tool("create_node", args.clone(), kw());
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same_msg!(args; got.k("undo"), []);
        not_in!("Camera 2", pluck(got.k("state"), "path"));
    }
}

/// Python's assertAlmostEqual: equal, or the difference rounded to 7 places is 0.
#[track_caller]
fn assert_almost_equal(first: &Value, second: f64) {
    let diff = (num(first) - second).abs();
    assert!(diff == 0.0 || (diff * 1e7).round() == 0.0, "{first} != {second} within 7 places");
}

#[test]
fn test_frame_camera() {
    let Some(t) = dsa() else { return };
    // rules D6 and D9: aimed at the centre of the combined box, framed for the render's aspect ratio; view
    // cameras refused; lights aimed only; the viewport looks through a camera, not a light
    let nodes = json!([{"name": "Fig", "id": 1, "box": [[-50, 0, -10], [50, 170, 10]], "object": {}, "selected": true},
                       {"name": "Ball", "id": 2, "box": [[100, 0, 0], [120, 20, 20]], "object": {}},
                       {"name": "Cam", "id": 3, "cls": "DzBasicCamera", "pos": [0, 100, 500]},
                       {"name": "Spot", "id": 4, "cls": "DzSpotLight", "pos": [200, 300, 200]},
                       {"name": "Empty", "id": 5, "pos": [200, 8, 9]}]);
    let fixed = json!({"options": {"renderViewport": false}, "size": [1600, 900]});
    let got = t.ok("frame_camera", json!({"camera": "Cam", "nodes": ["Fig", "Ball"]}),
                   kw().nodes(nodes.clone()).x("render", fixed).viewport(json!({"width": 800, "height": 600})));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let state = by(got.k("state"), "path");
    let cam = state.k("Cam");
    same!(cam.k("aim"), [35, 85, 5]);
    same!(json!([cam.k("frame").k("min"), cam.k("frame").k("max")]), [[-50, 0, -10], [120, 170, 20]]);
    assert_almost_equal(cam.k("frame").k("aspect"), 16.0 / 9.0);
    same!(json!([got.k("undo"), got.k("viewportCamera")]), [["hold", "Ropeway frame_camera"], "Cam"]);
    same!(json!([r.k("size"), r.k("nodes"), r.k("viewport_camera"), r.k("mode")]), [[170, 170, 30], ["Fig", "Ball"],
                                                                                     "Cam", "frame"]);
    let follows = json!({"options": {"renderViewport": true}}); // the render takes the viewport's size
    let got = t.ok("frame_camera", json!({"camera": "Cam", "nodes": ["Fig"], "set_viewport": false}),
                   kw().nodes(nodes.clone()).x("render", follows).viewport(json!({"width": 800, "height": 400})));
    same!(by(got.k("state"), "path").k("Cam").k("frame").k("aspect"), 2);
    same!(got.k("viewportCamera"), "PerspectiveView");
    let got = t.ok("frame_camera", json!({"camera": "Cam"}), kw().nodes(nodes.clone())); // the selection
    same!(by(got.k("state"), "path").k("Cam").k("aim"), [0, 85, 0]);
    let got = t.ok("frame_camera", json!({"camera": "Cam", "nodes": ["Fig", "Empty"]}), kw().nodes(nodes.clone())); // a point widens it
    same!(by(got.k("state"), "path").k("Cam").k("aim"), [75, 85, 0]);
    let got = t.ok("frame_camera", json!({"camera": "Spot", "nodes": ["Ball"], "mode": "aim"}), kw().nodes(nodes.clone()));
    let state = by(got.k("state"), "path");
    let spot = state.k("Spot");
    same!(json!([spot.k("aim"), has(spot, "frame")]), [[110, 10, 10], false]);
    same!(json!([got.k("viewportCamera"), got.k("undo")]), ["PerspectiveView", ["hold", "Ropeway frame_camera"]]);
    for (args, words) in [(json!({"nodes": ["Fig"]}), "viewport's own view"),
                          (json!({"camera": "Spot", "nodes": ["Ball"]}), "use mode aim"),
                          (json!({"camera": "Fig", "nodes": ["Ball"]}), "not a camera"),
                          (json!({"camera": "Cam", "nodes": ["Empty", "Spot"]}), "no size to frame"),
                          (json!({"camera": "Cam", "nodes": ["Nope"]}), "no node")] {
        let got = t.run_tool("frame_camera", args.clone(), kw().nodes(nodes.clone()));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same_msg!(args; got.k("undo"), []);
    }
    let unselected = map(&nodes, |n| dict(n, json!({"selected": false})));
    is_in!("nothing to point at", t.error("frame_camera", json!({"camera": "Cam"}), kw().nodes(unselected)).k("message"));
}

/// Python's re.search(re.escape(before) + r"\d{8}-\d{6}" + re.escape(after) + "$", text), with ASCII digits only and
/// no newline allowed at the end.
fn stamped(text: &str, before: &str, after: &str) -> bool {
    let Some(head) = text.strip_suffix(after) else { return false };
    let bytes = head.as_bytes();
    if bytes.len() < 15 {
        return false;
    }
    let stamp = &bytes[bytes.len() - 15..];
    let digits = |part: &[u8]| part.iter().all(u8::is_ascii_digit);
    // all ASCII, so the stamp starts at a character boundary
    digits(&stamp[..8]) && stamp[8] == b'-' && digits(&stamp[9..]) && head[..bytes.len() - 15].ends_with(before)
}

#[test]
fn test_render_image() {
    let Some(t) = dsa() else { return };
    // rule D10: a copy of the render options writes straight to a new file; Max Time and the viewport's camera
    // are set for the render only and put back, also after a failed render; the hold is dropped, not undoable
    let tmp = t.folder();
    for d in ["out", "lib"] {
        fs::create_dir(Path::new(&tmp).join(d)).expect("making a folder");
    }
    let nodes = json!([{"name": "Cam", "id": 3, "cls": "DzBasicCamera"}, {"name": "Spot", "id": 4, "cls": "DzSpotLight"}]);
    let base = json!({"nodes": nodes, "viewport": {"width": 800, "height": 600},
                      "documents": format!("{tmp}/docs"),
                      "content": {"dirs": [format!("{tmp}/lib")], "loads": {}},
                      "render": {"size": [1920, 1080], "options": {"renderViewport": false}}});
    let file = format!("{tmp}/out/r.png");
    let got = t.ok("render_image", json!({"file": file, "camera": "Cam", "width": 640, "height": 360, "max_seconds": 12,
                                          "preview_size": 320}), kw().with(&base));
    let [image, info] = arr(got.k("out").k("content")).as_slice() else { panic!("not two blocks: {got}") };
    same!(image, {"type": "image", "file": "render.jpg", "mime_type": "image/jpeg"});
    let info = parse(info.k("text"));
    same!(json!([info.k("file"), info.k("width"), info.k("height"), info.k("max_seconds"), info.k("camera_name"),
                 info.k("renderer")]), [file, 640, 360, 12, "Cam", "NVIDIA Iray"]);
    same!(got.k("renders"), [{"to": 2, "file": file, "current": true, "viewport": false, "size": [640, 360],
                              "maxTime": 12, "camera": "Cam", "live": false}]);
    same!(json!([got.k("maxTime"), got.k("viewportCamera"), got.k("optionsChanged")]), [7200, "PerspectiveView", false]);
    same!(got.k("undo"), ["hold", "drop"]);
    same!(map(got.k("saved"), |s| json!([s.k("format"), s.k("quality"), s.k("width"), s.k("height")])),
          [["JPG", 85, 320, 180]]);
    assert!(st(got.k("saved").i(0).k("path")).replace('\\', "/").ends_with("/results/render.jpg"));
    same!(got.k("timers").k("made"), 0); // rule M17: a job that does not say where its marker is

    let got = t.ok("render_image", json!({}), kw().with(&base)); // defaults: Daz Studio's documents folder, the viewport's camera
    let info = parse(got.k("out").k("content").i(1).k("text"));
    // was assertRegex(r"/docs/Ropeway/renders/render-\d{8}-\d{6}\.png$")
    assert!(stamped(st(info.k("file")), "/docs/Ropeway/renders/render-", ".png"), "{}", info.k("file"));
    same!(json!([info.k("width"), info.k("max_seconds"), info.k("camera_name")]), [1920, 20, "PerspectiveView"]);
    same!(got.k("saved").i(0).k("width"), 1024);
    assert!(Path::new(st(info.k("file"))).exists());
    let got = t.ok("render_image", json!({"file": format!("{tmp}/out/w.jpg"), "width": 400}),
                   kw().with(&dict(&base, json!({"render": {"options": {"renderViewport": true}}})))); // the viewport's aspect ratio
    same!(got.k("renders").i(0).k("size"), [400, 300]);

    fs::File::create(format!("{tmp}/out/old.png")).expect("making old.png");
    for (args, words) in [(json!({"file": format!("{tmp}/out/old.png")}), "never overwrites"),
                          (json!({"file": format!("{tmp}/out/missing/x.png")}), "does not exist"),
                          (json!({"file": format!("{tmp}/lib/x.png")}), "content directory"),
                          (json!({"file": "x.png"}), "absolute path"), (json!({"file": format!("{tmp}/out/../x.png")}), "'..'"),
                          (json!({"file": format!("{tmp}/out/x.bmp")}), ".png or .jpg"),
                          (json!({"camera": "Spot"}), "is a light"), (json!({"camera": "Nope"}), "no node")] {
        let got = t.run_tool("render_image", args.clone(), kw().with(&base));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; json!([got.k("renders"), got.k("undo")]), [[], []]);
    }
    let e = t.run_tool("render_image", json!({}), kw().with(&dict(&base, json!({"render": {"noMaxTime": true}}))))
        .k("out").k("error").clone();
    same!(e.k("code"), "failed");
    is_in!("NVIDIA Iray", e.k("message"));
    same!(t.error("render_image", json!({}), kw().with(&dict(&base, json!({"render": {"rendering": true}})))).k("code"), "busy");
    let got = t.run_tool("render_image", json!({"file": format!("{tmp}/out/f.png"), "camera": "Cam"}),
                         kw().with(&dict(&base, json!({"render": {"fail": true}}))));
    same!(got.k("out").k("error").k("code"), "failed");
    same!(json!([got.k("renders").i(0).k("maxTime"), got.k("renders").i(0).k("camera")]), [20, "Cam"]);
    same!(json!([got.k("maxTime"), got.k("viewportCamera"), got.k("undo")]), [7200, "PerspectiveView", ["hold", "drop"]]);
}

#[test]
fn test_render_image_stops() {
    let Some(t) = dsa() else { return };
    // rules M17 and D10: during the render a timer looks for the request's .stop marker and stops Iray once it is
    // there; the result says stopped (not a failure), with the image Iray wrote; the settings are put back and the
    // marker removed either way; a marker that came before the render means nothing is rendered
    let tmp = t.folder();
    fs::create_dir(Path::new(&tmp).join("out")).expect("making out");
    let mailbox_root = format!("{tmp}/m");
    let inbox = format!("{mailbox_root}/inbox/daz-4242");
    fs::create_dir_all(&inbox).expect("making the inbox");
    fs::create_dir_all(format!("{mailbox_root}/results/r-1")).expect("making the results folder");
    let marker = format!("{inbox}/r-1.stop");
    let job = json!({"mailbox": mailbox_root, "resultsDir": format!("{mailbox_root}/results/r-1")});
    let base = json!({"nodes": [{"name": "Cam", "id": 3, "cls": "DzBasicCamera"}],
                      "viewport": {"width": 800, "height": 600}, "documents": format!("{tmp}/docs"),
                      "content": {"dirs": [], "loads": {}}, "job": job});

    let render = |name: &str, case: Value| {
        t.run_tool("render_image", json!({"file": format!("{tmp}/out/{name}.png"), "camera": "Cam", "width": 640,
                                          "height": 360}),
                   kw().with(&dict(&base, json!({"render": dict(&json!({"size": [1920, 1080]}), case)}))))
    };

    let got = render("whole", json!({"ticks": 3})); // nobody asks: the render as before, its timer started and stopped
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    not_in!("stopped", parse(got.k("out").k("content").i(1).k("text")));
    same!(got.k("timers"), {"made": 1, "started": 1, "stopped": 1, "kills": 0});

    // rule M21: what Iray says goes into progress.json while it renders, and that file away with the listener after it
    let says = json!([["Rendering image...", "Iray [INFO] - TRAV:DATABASE ::   1.0   TRAV   db   progr: Traversing scene."],
                      ["Iray (Scene Traversal) : Initializing update", "Iray (Scene Update) : Updating geometry"],
                      ["Iray [INFO] - IRAY:RENDER ::   1.0   IRAY   rend info : Received update to 00315.68 iterations after 8.512 s."],
                      ["Iray [INFO] - IRAY:RENDER ::   1.0   IRAY   rend progr: 96.71% of image converged",
                       "Iray (Scene Update) : Updating geometry"],
                      ["Iray [INFO] - IRAY:RENDER ::   1.0   IRAY   rend info : Received update to 00400.00 iterations after 9.1 s."]]);
    let got = render("told", json!({"ticks": 5, "says": says}));
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    same!(got.k("progress"), [null, {"stage": "Scene Update"}, {"iterations": 315}, {"iterations": 315, "converged": 96.71},
                              {"iterations": 400, "converged": 96.71}]);
    same!(got.k("listening"), 0);
    assert!(!Path::new(&format!("{mailbox_root}/results/r-1/progress.json")).exists());
    let got = render("untold", json!({"ticks": 2, "says": says, "noSignal": true})); // without the signal: as before
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    same!(got.k("progress"), [null, null]);

    let got = render("stopped", json!({"ticks": 5, "stopAt": 1, "stopFile": marker}));
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    let [image, info] = arr(got.k("out").k("content")).as_slice() else { panic!("not two blocks: {got}") };
    same!(image.k("file"), "render.jpg");
    let info = parse(info.k("text"));
    same!(json!([info.k("stopped"), info.k("file"), info.k("width"), info.k("max_seconds"), info.k("camera_name")]),
          [true, format!("{tmp}/out/stopped.png"), 640, 20, "Cam"]);
    same!(got.k("timers"), {"made": 1, "started": 1, "stopped": 1, "kills": 1});
    same!(json!([got.k("maxTime"), got.k("viewportCamera"), got.k("undo")]), [7200, "PerspectiveView", ["hold", "drop"]]);
    assert!(!Path::new(&marker).exists());

    let got = render("none", json!({"ticks": 5, "stopAt": 0, "stopFile": marker, "killedNoFile": true})); // Iray wrote nothing
    let info = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([arr(got.k("out").k("content")).len(), info.k("stopped"), info.k("file")]), [1, true, null]);
    assert!(!Path::new(&marker).exists());

    fs::File::create(&marker).expect("making the marker"); // asked before the render started
    let got = render("early", json!({"ticks": 5}));
    same!(parse(got.k("out").k("content").i(0).k("text")),
          {"stopped": true, "file": null, "seconds": 0, "max_seconds": 20, "camera": "Cam",
           "camera_name": "Cam", "renderer": "NVIDIA Iray"});
    same!(json!([got.k("renders"), got.k("undo"), got.k("timers").k("made")]), [[], [], 0]);
    assert!(!Path::new(&marker).exists());
}

// ---------------------------------------------------------------- files, as Python's os module made them

/// os.makedirs without exist_ok: the folder must not exist yet.
#[track_caller]
fn makedirs(path: &str) {
    assert!(!Path::new(path).exists(), "{path} exists (FileExistsError)");
    fs::create_dir_all(path).expect("making folders");
}

/// os.mkdir
#[track_caller]
fn mkdir(path: &str) {
    fs::create_dir(path).expect("making a folder");
}

/// open(path, "w").close()
#[track_caller]
fn touch(path: &str) {
    fs::File::create(path).expect("making a file");
}

/// os.listdir, in the order the system gives.
#[track_caller]
fn listdir(path: &str) -> Vec<String> {
    fs::read_dir(path)
        .expect("listing a folder")
        .map(|entry| entry.expect("a folder entry").file_name().to_string_lossy().into_owned())
        .collect()
}

/// os.path.exists
fn exists(path: &str) -> bool {
    Path::new(path).exists()
}

#[test]
fn test_export_to_blender() {
    let Some(t) = dsa() else { return };
    // rule D11: the transfer's own exporter writes the package, found where the plugin says the scripts are; the folder is new or empty and outside the content directories; slider groups are matched by key;
    // the export runs under a busy cursor, cleared also when it fails; nothing goes into the undo history;
    // animation is passed on (false unless asked for)
    let tmp = t.folder();
    let (lib, scripts, out) = (format!("{tmp}/lib"), format!("{tmp}/scripts"), format!("{tmp}/out"));
    for d in [format!("{lib}/Scripts/Ropeway"), scripts.clone(), out.clone(), format!("{tmp}/nolib"),
              format!("{tmp}/noscripts")] {
        makedirs(&d);
    }
    for d in [format!("{lib}/Scripts/Ropeway"), scripts.clone()] {
        touch(&format!("{d}/dbb_export.js"));
    }
    let objects = json!([{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 25182, "morphs": 2, "hd": 0,
                          "bytes": 2 * 1048576},
                         {"id": "shirt", "type": "figure", "label": "Shirt", "vertices": 4000, "morphs": 0, "hd": 1}]);
    let groups = json!([{"key": "/Pose Controls/Head/Expressions", "count": 40}, {"key": "/Pose Controls/Hands", "count": 10}]);
    let bridge = json!({"groups": groups, "result": {"ok": true, "objects": objects, "warnings": ["w".repeat(400)]}});
    let base = json!({"documents": format!("{tmp}/docs"), "content": {"dirs": [lib], "loads": {}}, "bridge": bridge});

    let got = t.ok("export_to_blender", json!({"nodes": ["Genesis 9"], "folder": format!("{out}/pkg/"), "morphs": ["Smile"],
                                               "sliders": ["head/EXPRESSIONS"]}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("manifest"), r.k("folder"), r.k("format_version"), r.k("bridge_version")]),
          [format!("{out}/pkg/manifest.json"), format!("{out}/pkg"), "0.11", "0.1.0"]);
    assert!(r.k("animation").is_null(), "{}", r.k("animation"));
    same!(map(r.k("objects"), |o| json!([o.k("id"), o.k("type"), o.k("vertices"), o.k("shape_keys"), o.k("hd_level")])),
          [["genesis9", "figure", 25182, 2, 0], ["shirt", "figure", 4000, 0, 1]]);
    same!(json!([r.k("objects_total"), r.k("sliders"), r.k("warnings_total"), r.k("warnings")]),
          [2, ["/Pose Controls/Head/Expressions"], 1, [format!("{}...[cut]", "w".repeat(300))]]);
    same!(r.k("size_mb"), 2.0); // what the exporter wrote, its object files included
    is_in!("import_daz_package", r.k("next"));
    let calls = got.k("bridge");
    same!(pluck(calls, "call"), ["require", "sliderGroups", "exportPackage"]);
    same!(calls.i(0).k("file"), format!("{lib}/Scripts/Ropeway/dbb_export.js"));
    let export = calls.i(2);
    same!(json!([export.k("folder"), export.k("nodes"), export.k("morphs"), export.k("activeMorphs"), export.k("hd"),
                 export.k("sliders"), export.k("busyCursor")]),
          [format!("{out}/pkg"), ["Genesis9"], ["Smile"], false, false, ["/Pose Controls/Head/Expressions"], true]);
    assert_eq!(export.k("animation"), &Value::Bool(false)); // assertIs(..., False)
    assert_eq!(export.k("simulation"), &Value::Bool(false)); // assertIs(..., False)
    assert_eq!(export.k("simulate"), &Value::Bool(false));
    same!(json!([export.k("poseOnly"), export.k("slidersOnly"), export.k("allCameras"), export.k("allLights")]),
          [false, false, false, false]);
    not_in!("update", r);
    not_in!("cameras", r); // none went out
    not_in!("lights", r);
    not_in!("simulation", r); // nothing went as dForce left it
    same!(r.k("without_figure"), []); // the figure went out with its shirt
    same!(json!([got.k("cursor"), got.k("undo")]), [["set", "clear"], []]);

    // animation: asked for, it is passed on and the exporter's summary comes back; simulation is passed on too and the
    // summary counts the vertex caches (Ferry plan item 10.3)
    let anim = dict(&bridge, json!({"result": dict(bridge.k("result"), json!({"animation": {"fps": 30, "frames": 31, "objects": 2,
                                                                                          "caches": 1, "extra": 1}}))}));
    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/anim"), "animation": true, "simulation": true}),
                   kw().with(&dict(&base, json!({"bridge": anim}))));
    same!(map(got.k("bridge"), |c| json!([c.k("call"), c["animation"], c["simulation"]])),
          [["require", null, null], ["exportPackage", true, true]]);
    same!(parse(got.k("out").k("content").i(0).k("text")).k("animation"),
          {"fps": 30, "frames": 31, "objects": 2, "caches": 1});

    // rule D11 (root plan item 84): simulation without animation is a still of the pose; simulate runs dForce first, and
    // the result says what went as dForce left it, how long it took and that it stays in the scene
    for (args, ran, note) in [(json!({"simulation": true}), false, false), (json!({"simulate": true}), true, true),
                              (json!({"simulate": true, "animation": true}), true, true)] {
        let still = dict(&bridge, json!({"result": dict(bridge.k("result"), json!({"simulation": {"ran": ran,
            "seconds": if ran { 6.5 } else { 0.0 }, "objects": ["LVA Shirt"], "extra": 1}}))}));
        let folder = json!({"folder": format!("{out}/still{ran}{}", args.get("animation").is_some())});
        let got = t.ok("export_to_blender", dict(&args, folder), kw().with(&dict(&base, json!({"bridge": still}))));
        let call = got.k("bridge").i(1);
        same_msg!(args; json!([call.k("animation"), call.k("simulation"), call.k("simulate"), call.k("busyCursor")]),
                  [args.get("animation").is_some(), args.get("simulation").is_some(), ran, true]);
        let told = parse(got.k("out").k("content").i(0).k("text"));
        let sim = told.k("simulation");
        same_msg!(args; json!([sim.k("ran"), sim.k("objects")]), [ran, ["LVA Shirt"]]);
        assert_eq!(sim.k("seconds").as_f64(), Some(if ran { 6.5 } else { 0.0 }));
        not_in!("extra", sim, args);
        assert_eq!(sim.get("note").is_some_and(|n| n.as_str().unwrap().contains("Clear Simulation Data")), note, "{args}");
    }
    // ... and when the simulation fails nothing was exported, with the reason
    let failed = dict(&bridge, json!({"result": {"ok": false, "objects": [], "warnings":
        ["the dForce simulation blew up: LVA Shirt is 312 cm from its pose (more than 30 cm)"]}}));
    let got = t.run_tool("export_to_blender", json!({"folder": format!("{out}/blown"), "simulate": true}),
                         kw().with(&dict(&base, json!({"bridge": failed}))));
    assert_eq!(got.k("out").k("error").k("code"), "failed");
    is_in!("nothing was exported: the dForce simulation blew up: LVA Shirt", got.k("out").k("error").k("message"));

    // rule D11: the cameras the exporter wrote (Ferry plan item 19.1) are listed
    let cams = dict(&bridge, json!({"result": dict(bridge.k("result"), json!({"cameras": [{"id": "Camera_1", "label": "Camera 1",
                                                                                        "animated": 1, "extra": 1}]}))}));
    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/cams")}), kw().with(&dict(&base, json!({"bridge": cams}))));
    same!(parse(got.k("out").k("content").i(0).k("text")).k("cameras"),
          [{"id": "Camera_1", "label": "Camera 1", "animated": true}]);

    // clothing given without the figure it is fitted to goes alone: the result names that figure, and the next
    // step says it attaches only to a figure already imported in Blender (Ferry plan item 12.4)
    let got = t.ok("export_to_blender", json!({"nodes": ["Shirt"], "folder": format!("{out}/alone")}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(r.k("without_figure"), [{"node": "Shirt", "figure": "Genesis9"}]);
    is_in!("already imported", r.k("next"));
    same!(got.k("bridge").last_item().k("nodes"), ["Shirt"]);

    // defaults: the selected nodes, a new folder in Daz Studio's documents folder; the scripts' folder is the plugin's
    // word, however it is written
    let elsewhere = json!({"scripts": format!("{}\\", scripts.replace('/', "\\"))});
    let got = t.ok("export_to_blender", json!({"active_morphs": true, "hd": true, "sliders": ["all"]}),
                   kw().with(&json!({"job": elsewhere})).with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    // was assertRegex(r"/docs/Ropeway/exports/Genesis 9-\d{8}-\d{6}$")
    assert!(stamped(st(r.k("folder")), "/docs/Ropeway/exports/Genesis 9-", ""), "{}", r.k("folder"));
    assert!(Path::new(st(r.k("manifest"))).is_file());
    same!(got.k("bridge").i(0).k("file"), format!("{scripts}/dbb_export.js"));
    let export = got.k("bridge").i(2);
    same!(json!([export.k("nodes"), export.k("morphs"), export.k("activeMorphs"), export.k("hd"), export.k("sliders")]),
          [["Genesis9"], [], true, true, ["/Pose Controls/Head/Expressions", "/Pose Controls/Hands"]]);
    mkdir(&format!("{out}/empty"));
    same!(t.text("export_to_blender", json!({"folder": format!("{out}/empty")}), kw().with(&base)).k("folder"),
          format!("{out}/empty"));

    // refused before anything is written: no export, no busy cursor, no folder made
    let exports = listdir(&format!("{tmp}/docs/Ropeway/exports"));
    touch(&format!("{out}/file.txt"));
    mkdir(&format!("{out}/full"));
    touch(&format!("{out}/full/x"));
    for (args, words) in [(json!({"folder": format!("{out}/full")}), "is not empty"),
                          (json!({"folder": format!("{out}/file.txt")}), "is a file"),
                          (json!({"folder": format!("{out}/missing/pkg")}), "does not exist"),
                          (json!({"folder": "pkg"}), "absolute path"),
                          (json!({"folder": format!("{out}/../pkg")}), "'..'"),
                          (json!({"folder": format!("{lib}/pkg")}), "content directory"),
                          (json!({"nodes": ["Nope"]}), "no node"), (json!({"sliders": ["Face"]}), "Head/Expressions, Hands")] {
        let got = t.run_tool("export_to_blender", args.clone(), kw().with(&base));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        not_in!("exportPackage", pluck(got.k("bridge"), "call"), args);
        same_msg!(args; json!([got.k("cursor"), got.k("undo")]), [[], []]);
    }
    same!(listdir(&format!("{tmp}/docs/Ropeway/exports")), exports);
    let e = t.error("export_to_blender", json!({}), kw().nodes(json!([{"name": "Cube", "id": 1, "object": {}}])).with(&base));
    same!(e.k("code"), "invalid_arguments");
    is_in!(concat!("nothing to export: give nodes, select a figure, prop, camera or light in Daz Studio, or set ",
                   "all_cameras or all_lights"), e.k("message"));

    // the Daz scripts missing: the plugin found none, or not this one
    for (extra, words) in [
            (json!({"content": {"dirs": [format!("{tmp}/nolib")], "loads": {}}}), "in the mapped content directories (or in "),
            (json!({"job": {"scripts": format!("{tmp}/noscripts")}}), "no Scripts/Ropeway/dbb_export.js")] {
        let got = t.run_tool("export_to_blender", json!({"folder": format!("{out}/none")}), kw().with(&dict(&base, extra.clone())));
        same_msg!(extra; got.k("out").k("error").k("code"), "failed");
        is_in!("Ropeway's Daz scripts are not installed", got.k("out").k("error").k("message"));
        is_in!(words, got.k("out").k("error").k("message"));
        same!(json!([got.k("bridge"), got.k("cursor")]), [[], []]);
    }
    assert!(!exists(&format!("{out}/none")));

    // the exporter fails: the busy cursor is cleared and the message names the folder
    let got = t.run_tool("export_to_blender", json!({"folder": format!("{out}/bad")}),
                         kw().with(&dict(&base, json!({"bridge": {"throws": "no mesh"}}))));
    same!(got.k("out").k("error").k("code"), "failed");
    is_in!("no mesh", got.k("out").k("error").k("message"));
    is_in!(format!("{out}/bad"), got.k("out").k("error").k("message"));
    same!(got.k("cursor"), ["set", "clear"]);
    let e = t.error("export_to_blender", json!({"folder": format!("{out}/nothing")}),
                    kw().with(&dict(&base, json!({"bridge": {"result": {"ok": false, "objects": [], "warnings": ["no figure"]}}}))));
    same!(e.k("code"), "failed");
    is_in!("nothing was exported: no figure", e.k("message"));
}

/// The folders and the exporter of the export tests that follow test_export_to_blender: lib, out.
fn export_library(tmp: &str) -> (String, String) {
    let (lib, out) = (format!("{tmp}/lib"), format!("{tmp}/out"));
    for d in [format!("{lib}/Scripts/Ropeway"), out.clone()] {
        makedirs(&d);
    }
    touch(&format!("{lib}/Scripts/Ropeway/dbb_export.js"));
    (lib, out)
}

#[test]
fn test_export_to_blender_update() {
    let Some(t) = dsa() else { return };
    // rule D11 (plan item 25): update "pose" or "sliders" has the exporter write pose or slider updates of the same
    // figures already in Blender (poseOnly, slidersOnly); what does not fit an update is refused before anything is
    // exported
    let tmp = t.folder();
    let (lib, out) = export_library(&tmp);
    let groups = json!([{"key": "/Pose Controls/Head/Expressions", "count": 40}]);
    let objects = json!([{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 0, "morphs": 0, "hd": 0,
                          "update": "pose"}]);
    let bridge = json!({"groups": groups, "result": {"ok": true, "objects": objects, "warnings": []}});
    let base = json!({"documents": format!("{tmp}/docs"), "content": {"dirs": [lib], "loads": {}}, "bridge": bridge});

    // a pose update of the shirt's figure: the shirt is not reported as sent without its figure, the default
    // folder says what the package is, the next step says it updates the figure already in Blender
    let got = t.ok("export_to_blender", json!({"nodes": ["Shirt"], "update": "pose", "animation": true}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let export = got.k("bridge").last_item();
    same!(json!([export.k("poseOnly"), export.k("slidersOnly"), export.k("animation"), export.k("nodes")]),
          [true, false, true, ["Shirt"]]);
    same!(json!([r.k("update"), r.k("without_figure")]), ["pose", []]);
    // was assertRegex(r"/docs/Ropeway/exports/Shirt-pose-\d{8}-\d{6}$")
    assert!(stamped(st(r.k("folder")), "/docs/Ropeway/exports/Shirt-pose-", ""), "{}", r.k("folder"));
    is_in!("poses the same figures already imported", r.k("next"));
    same!(json!([got.k("cursor"), got.k("undo")]), [["set", "clear"], []]);
    // a slider update adds the groups sliders names
    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/sliders"), "update": "sliders",
                                               "sliders": ["Head/Expressions"]}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let export = got.k("bridge").last_item();
    same!(json!([export.k("poseOnly"), export.k("slidersOnly"), export.k("sliders")]),
          [false, true, ["/Pose Controls/Head/Expressions"]]);
    same!(r.k("update"), "sliders");
    is_in!("adds the sliders to the same figures", r.k("next"));

    // refused before anything is exported or written
    for (args, words) in [(json!({"update": "sliders"}), "needs sliders"),
                          (json!({"update": "sliders", "sliders": ["all"], "animation": true}), "sends no animation"),
                          (json!({"update": "pose", "hd": true}), "sends no geometry"),
                          (json!({"update": "pose", "animation": true, "simulation": true}), "sends no geometry"),
                          (json!({"update": "pose", "simulate": true}), "simulation and simulate do not apply"),
                          (json!({"update": "pose", "all_cameras": true}), "sends no cameras"),
                          (json!({"update": "pose", "all_lights": true}), "sends no lights")] {
        let got = t.run_tool("export_to_blender", dict(&args, json!({"folder": format!("{out}/refused")})), kw().with(&base));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; json!([got.k("bridge"), got.k("cursor")]), [[], []]);
    }
    assert!(!exists(&format!("{out}/refused")));
}

#[test]
fn test_export_to_blender_shape_groups() {
    let Some(t) = dsa() else { return };
    // rule D11 (plan item 33): sliders also names shape groups (the exporter's shapeGroups, keys "/Actor/...", the
    // leading "/" optional), which "all" leaves out; shapeGroups is asked only when a name needs it; an update
    // "sliders" with a shape group, and a shape group with an exporter without shapeGroups, are refused before
    // anything is exported
    let tmp = t.folder();
    let (lib, out) = export_library(&tmp);
    let groups = json!([{"key": "/Pose Controls/Head/Expressions", "count": 40}, {"key": "/Pose Controls/Actor/Body", "count": 1}]);
    let shapes = json!([{"key": "/Actor/Head/Face", "count": 30, "morphs": 55, "bytes": 7000000, "helpers": 4},
                        {"key": "/Actor/Body", "count": 20, "morphs": 30, "bytes": 4000000, "helpers": 0}]);
    let objects = json!([{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 25182, "morphs": 0, "hd": 0}]);
    let bridge = json!({"groups": groups, "shapes": shapes,
                        "result": {"ok": true, "objects": objects, "warnings": []}});
    let base = json!({"documents": format!("{tmp}/docs"), "content": {"dirs": [lib], "loads": {}}, "bridge": bridge});

    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/both"), "sliders": ["/actor/head/FACE", "Head/Expressions",
                                                                                           "Actor/Head/Face"]}),
                   kw().with(&base));
    same!(pluck(got.k("bridge"), "call"), ["require", "sliderGroups", "shapeGroups", "exportPackage"]);
    same!(got.k("bridge").last_item().k("sliders"), ["/Actor/Head/Face", "/Pose Controls/Head/Expressions"]);
    same!(parse(got.k("out").k("content").i(0).k("text")).k("sliders"),
          ["/Actor/Head/Face", "/Pose Controls/Head/Expressions"]);
    // written as a shape group's key it is the shape group, else a pose control group of that name comes first
    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/body"), "sliders": ["/Actor/Body", "Actor/Body"]}),
                   kw().with(&base));
    same!(got.k("bridge").last_item().k("sliders"), ["/Actor/Body", "/Pose Controls/Actor/Body"]);
    // "all" is the pose control groups only, and shapeGroups (which measures every shape key) is not asked
    let got = t.ok("export_to_blender", json!({"folder": format!("{out}/all"), "sliders": ["all"]}), kw().with(&base));
    same!(pluck(got.k("bridge"), "call"), ["require", "sliderGroups", "exportPackage"]);
    same!(got.k("bridge").last_item().k("sliders"), ["/Pose Controls/Head/Expressions", "/Pose Controls/Actor/Body"]);

    // refused before anything is exported or written
    let cases = [
        (json!({"sliders": ["Face"]}), concat!("the figures have Head/Expressions, Actor/Body; shape ",
         "groups (never in \"all\"): /Actor/Head/Face, /Actor/Body")),
        (json!({"sliders": ["/Actor/Legs"]}), "no slider group \"/Actor/Legs\""),
        (json!({"update": "sliders", "sliders": ["Head/Expressions", "/Actor/Head/Face"]}),
         concat!("update \"sliders\" cannot add shape groups (/Actor/Head/Face) to a figure already in Blender: send ",
                 "the figure whole, without update"))];
    for (args, words) in cases {
        let got = t.run_tool("export_to_blender", dict(&args, json!({"folder": format!("{out}/refused")})), kw().with(&base));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        not_in!("exportPackage", pluck(got.k("bridge"), "call"), args);
        same_msg!(args; got.k("cursor"), []);
    }
    assert!(!exists(&format!("{out}/refused")));
}

#[test]
fn test_export_to_blender_all_cameras() {
    let Some(t) = dsa() else { return };
    // rule D11: all_cameras has the exporter add every camera in the scene (its allCameras), also with no node given or
    // selected
    let tmp = t.folder();
    let (lib, out) = export_library(&tmp);
    let cams = json!([{"id": "Camera_1", "label": "Camera 1", "animated": false}]);
    let bridge = json!({"result": {"ok": true, "objects": [], "cameras": cams, "warnings": []}});
    let base = json!({"documents": format!("{tmp}/docs"), "content": {"dirs": [lib], "loads": {}}, "bridge": bridge});
    let unselected = json!([{"name": "Cube", "id": 1, "object": {}}]);
    let got = t.ok("export_to_blender", json!({"all_cameras": true}), kw().nodes(unselected.clone()).with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let export = got.k("bridge").last_item();
    same!(json!([export.k("nodes"), export.k("allCameras")]), [[], true]);
    // was assertRegex(r"/docs/Ropeway/exports/Cameras-\d{8}-\d{6}$")
    assert!(stamped(st(r.k("folder")), "/docs/Ropeway/exports/Cameras-", ""), "{}", r.k("folder"));
    same!(json!([r.k("cameras"), r.k("objects_total")]), [cams, 0]);
    let got = t.ok("export_to_blender", json!({"nodes": ["Genesis9"], "all_cameras": true, "folder": format!("{out}/both")}),
                   kw().with(&base));
    same!(json!([got.k("bridge").last_item().k("nodes"), got.k("bridge").last_item().k("allCameras")]), [["Genesis9"], true]);
    // without it nothing selected is still nothing to export
    is_in!("set all_cameras", t.error("export_to_blender", json!({}), kw().nodes(unselected.clone()).with(&base)).k("message"));
}

#[test]
fn test_export_to_blender_all_lights() {
    let Some(t) = dsa() else { return };
    // rule D11: all_lights has the exporter add every point, spot and distant light in the scene (its allLights), also
    // with no node given or selected; the result lists the lights
    let tmp = t.folder();
    let (lib, out) = export_library(&tmp);
    let lights = json!([{"id": "Spot_1", "label": "Spot 1"}, {"id": "Sun", "label": "Sun"}]);
    let bridge = json!({"result": {"ok": true, "objects": [], "lights": lights, "warnings": []}});
    let base = json!({"documents": format!("{tmp}/docs"), "content": {"dirs": [lib], "loads": {}}, "bridge": bridge});
    let unselected = json!([{"name": "Cube", "id": 1, "object": {}}]);
    let got = t.ok("export_to_blender", json!({"all_lights": true}), kw().nodes(unselected.clone()).with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let export = got.k("bridge").last_item();
    same!(json!([export.k("nodes"), export.k("allLights"), export.k("allCameras")]), [[], true, false]);
    // was assertRegex(r"/docs/Ropeway/exports/Lights-\d{8}-\d{6}$")
    assert!(stamped(st(r.k("folder")), "/docs/Ropeway/exports/Lights-", ""), "{}", r.k("folder"));
    same!(json!([r.k("lights"), r.k("objects_total")]), [lights, 0]);
    not_in!("cameras", r);
    // both: the folder is named for the cameras
    let got = t.ok("export_to_blender", json!({"all_lights": true, "all_cameras": true}),
                   kw().nodes(unselected.clone()).with(&base));
    same!(json!([got.k("bridge").last_item().k("allLights"), got.k("bridge").last_item().k("allCameras")]), [true, true]);
    // was assertRegex(r"/Cameras-\d{8}-\d{6}$")
    let folder = parse(got.k("out").k("content").i(0).k("text")).k("folder").clone();
    assert!(stamped(st(&folder), "/Cameras-", ""), "{folder}");
    let got = t.ok("export_to_blender", json!({"nodes": ["Genesis9"], "all_lights": true, "folder": format!("{out}/both")}),
                   kw().with(&base));
    same!(json!([got.k("bridge").last_item().k("nodes"), got.k("bridge").last_item().k("allLights")]), [["Genesis9"], true]);
}

#[test]
fn test_export_to_blender_groups_and_instances() {
    let Some(t) = dsa() else { return };
    // rule D11: the result names the groups and instances in the package, and how many instances there are in all
    let tmp = t.folder();
    let (lib, out) = export_library(&tmp);
    let groups = json!([{"id": "Set", "label": "Set"}]);
    let instances = json!([{"id": "Row", "label": "Row", "of": "Chair", "count": 100},
                           {"id": "One", "label": "One", "of": "Set", "count": 1}]);
    let chair = json!({"id": "Chair", "type": "prop", "label": "Chair", "vertices": 8, "morphs": 0});
    for (name, groups, instances) in [("some", groups, instances), ("none", json!([]), json!([]))] {
        let bridge = json!({"result": {"ok": true, "objects": [chair], "groups": groups, "instances": instances}});
        let base = json!({"content": {"dirs": [lib], "loads": {}}, "bridge": bridge});
        let args = json!({"nodes": ["Genesis9"], "folder": format!("{out}/{name}")});
        let r = parse(t.ok("export_to_blender", args, kw().with(&base)).k("out").k("content").i(0).k("text"));
        if name == "some" {
            same!(json!([r.k("groups"), r.k("instances"), r.k("instances_total")]), [groups, instances, 101]);
        } else {
            for key in ["groups", "instances", "instances_total"] {
                not_in!(key, r);
            }
        }
    }
}

/// json.dump(value, open(path, "w"))
#[track_caller]
fn write_json(path: &str, value: &Value) {
    fs::write(path, value.to_string()).expect("writing a JSON file");
}

/// The folders and the loader of the load tests: lib, then each of `more` under `tmp`.
fn import_library(tmp: &str, more: &[&str]) -> (String, Vec<String>) {
    let lib = format!("{tmp}/lib");
    let more: Vec<String> = more.iter().map(|m| format!("{tmp}/{m}")).collect();
    makedirs(&format!("{lib}/Scripts/Ropeway"));
    for d in &more {
        makedirs(d);
    }
    touch(&format!("{lib}/Scripts/Ropeway/dbb_import.js"));
    (lib, more)
}

#[test]
fn test_load_from_blender() {
    let Some(t) = dsa() else { return };
    // rule D12: the transfer's own loader loads the package as one undo step under a busy cursor; the manifest
    // is checked first; saved clothing is overwritten only with replace; a failed load is cancelled
    let tmp = t.folder();
    let (lib, more) = import_library(&tmp, &["content", "other", "pkg", "nolib", "empty"]);
    let (content, other, pkg) = (more[0].clone(), more[1].clone(), more[2].clone());
    let saved = format!("{content}/People/Genesis 9/Clothing/DazBlenderBridge/Cape.duf");
    let assets = json!([{"type": "morph", "name": "Belly", "content_dir": other, "path": format!("{other}/data/x/Belly.dsf")},
                        {"type": "pose", "name": "Pose", "content_dir": format!("{content}/"), "path": format!("{content}/People/p.duf")},
                        {"type": "displacement", "name": "Map", "content_dir": content, "path": format!("{content}/m.png")},
                        {"type": "clothing", "name": "Cape", "content_dir": content, "path": format!("{pkg}/clothing/Cape.duf"),
                         "saved_path": saved}]);
    write_json(&format!("{pkg}/manifest.json"), &json!({"format": "dazblender-exchange", "format_version": "0.9",
                                                        "direction": "blender_to_daz", "assets": assets}));
    touch(&format!("{tmp}/other.json"));
    let result = json!({"ok": true, "warnings": ["w".repeat(400)],
                        "morphs": [{"name": "Belly", "label": "Belly", "group": "/Morphs/DazBlenderBridge",
                                    "figure": "Genesis 9", "value": 0.5, "updated": false, "mapped": false}],
                        "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 300, "sliders": 12, "changed": 40,
                                   "unlocked": 1}],
                        "maps": [{"name": "Map", "figure": "Genesis 9", "material": "Body", "file": format!("{content}/m.png"),
                                  "gamma": 1, "strength": 1, "min": -0.5, "max": 0.5, "subd_level": 1, "render_level": 2,
                                  "replaced": null}],
                        "clothing": [{"name": "Cape", "label": "Cape", "figure": "Genesis 9", "vertices": 900, "bones": 80,
                                      "template": null, "fit_error": 0.123456789, "saved": saved, "smoothing": null,
                                      "content_type": null, "replaced": true},
                                     // the loader reads the smoothing and the content type back (D12)
                                     {"name": "Skirt", "label": "Skirt", "figure": "Genesis 9", "vertices": 500,
                                      "bones": 60, "template": "dress_loose", "fit_error": 0.05, "saved": null,
                                      "smoothing": {"enabled": true, "type": "base_shape_matching", "iterations": 2,
                                                    "collision_item": "Genesis 9", "collision_iterations": 3,
                                                    "interactive_update": false},
                                      "content_type": "Follower/Wardrobe/Skirt"},
                                     {"name": "Belt", "label": "Belt", "figure": "Genesis 9", "vertices": 40, "bones": 20,
                                      "template": null, "fit_error": 0, "saved": null, "smoothing": null,
                                      "content_type": null}],
                        // root plan item 101
                        "props": [{"name": "Lid_001", "label": "Lid.001 (2)", "vertices": 8, "surfaces": 2,
                                   "parent": "Crate", "saved": null, "more": "not passed on"}]});
    // a mapped directory as Daz Studio may give it: backslashes, a trailing one, another case
    let mapped = format!("{}\\", content.to_uppercase().replace('/', "\\"));
    let base = json!({"content": {"dirs": [lib, mapped], "loads": {}}, "bridge": {"load": {"result": result}}});

    let got = t.ok("load_from_blender", json!({"manifest": format!("{pkg}/")}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("manifest"), r.k("format_version"), r.k("bridge_version"), r.k("undo")]),
          [format!("{pkg}/manifest.json"), "0.9", "0.1.0", "Ropeway load_from_blender"]);
    same!(r.k("morphs"), [{"name": "Belly", "label": "Belly", "figure": "Genesis 9", "value": 0.5,
                           "updated": false, "mapped": false}]);
    same!(json!([r.k("poses").i(0).k("channels"), r.k("poses").i(0).k("sliders"), r.k("maps").i(0).k("material"),
                 r.k("maps").i(0).k("subd_level")]), [300, 12, "Body", 1]);
    same!(json!([r.k("clothing").i(0).k("fit_error_cm"), r.k("clothing").i(0).k("saved")]), [0.1235, saved]);
    // D12: smoothing and content_type as the loader read them back
    same!(json!([r.k("clothing").i(0).k("smoothing"), r.k("clothing").i(0).k("content_type")]), [null, null]);
    same!(r.k("clothing").i(1), {"name": "Skirt", "label": "Skirt", "figure": "Genesis 9", "vertices": 500,
                                 "bones": 60, "fit_error_cm": 0.05, "saved": null,
                                 "smoothing": result.k("clothing").i(1).k("smoothing"),
                                 "content_type": "Follower/Wardrobe/Skirt", "replaced": false});
    // root plan item 131: the first took the place of the one loaded before
    same!(pluck(r.k("clothing"), "replaced"), [true, false, false]);
    same!(json!([r.k("clothing").i(2).k("smoothing"), r.k("clothing").i(2).k("content_type")]), [null, null]);
    same!(r.k("props"), [{"name": "Lid_001", "label": "Lid.001 (2)", "vertices": 8, "surfaces": 2, "parent": "Crate",
                          "saved": null}]);
    // the content directories the assets use, and whether Daz Studio has them mapped (trailing slash ignored)
    same!(r.k("content_directories"), [{"path": other, "mapped": false}, {"path": content, "mapped": true}]);
    same!(json!([r.k("warnings"), r.k("warnings_total"), r.k("replaced")]),
          [[format!("{}...[cut]", "w".repeat(300))], 1, []]);
    let calls = got.k("bridge");
    same!(pluck(calls, "call"), ["require", "readManifest", "loadOrPutBack"]);
    let load = calls.i(2);
    same!(json!([load.k("manifest"), load.k("figure"), load.k("morphs"), load.k("pose"), load.k("maps"),
                 load.k("clothing"), load.k("busyCursor"), load.k("undo")]),
          [format!("{pkg}/manifest.json"), null, true, true, true, true, true, ["hold"]]);
    same!(json!([got.k("cursor"), got.k("undo")]), [["set", "clear"], ["hold", "Ropeway load_from_blender"]]);

    // the figure and what to load are passed on
    let got = t.ok("load_from_blender", json!({"manifest": format!("{pkg}/manifest.json"), "figure": "Genesis 9", "pose": false,
                                               "clothing": false}), kw().with(&base));
    let load = got.k("bridge").i(2);
    same!(json!([load.k("figure"), load.k("morphs"), load.k("pose"), load.k("maps"), load.k("clothing")]),
          ["Genesis9", true, false, true, false]);

    // refused before anything is loaded: no load, no busy cursor, no undo step
    makedirs(saved.rsplit_once('/').expect("a folder").0);
    touch(&saved);
    let bad_read = dict(&base, json!({"bridge": {"load": {"readError": "x has format 0.8; this script reads 0.9"}}}));
    for (args, words, extra) in [
            (json!({"manifest": "pkg/manifest.json"}), "absolute path", json!({})),
            (json!({"manifest": format!("{pkg}/../pkg")}), "'..'", json!({})),
            (json!({"manifest": format!("{tmp}/missing")}), "does not exist", json!({})),
            (json!({"manifest": format!("{tmp}/other.json")}), "is not a manifest.json", json!({})),
            (json!({"manifest": format!("{tmp}/empty")}), "no manifest.json", json!({})),
            (json!({"manifest": pkg}), "has format 0.8", bad_read.clone()),
            (json!({"manifest": pkg, "figure": "Camera 1"}), "is not a figure", json!({})),
            (json!({"manifest": pkg, "figure": "Nope"}), "no node", json!({})),
            (json!({"manifest": pkg, "morphs": false, "pose": false, "maps": false, "clothing": false}), "nothing to load",
             json!({})),
            (json!({"manifest": pkg}), "Cape.duf); nothing was loaded. Pass replace: true", json!({}))] {
        let got = t.run_tool("load_from_blender", args.clone(), kw().with(&dict(&base, extra)));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        not_in!("loadOrPutBack", pluck(got.k("bridge"), "call"), args);
        same_msg!(args; json!([got.k("cursor"), got.k("undo")]), [[], []]);
    }
    // saved clothing: replace overwrites it (and says so), clothing: false leaves it alone
    let r = t.text("load_from_blender", json!({"manifest": pkg, "replace": true}), kw().with(&base));
    same!(r.k("replaced"), [saved]);
    same!(t.text("load_from_blender", json!({"manifest": pkg, "clothing": false}), kw().with(&base)).k("replaced"), []);

    // the transfer missing
    let got = t.run_tool("load_from_blender", json!({"manifest": pkg}),
                         kw().with(&dict(&base, json!({"content": {"dirs": [format!("{tmp}/nolib")]}}))));
    same!(got.k("out").k("error").k("code"), "failed");
    is_in!("no Scripts/Ropeway/dbb_import.js", got.k("out").k("error").k("message"));
    same!(json!([got.k("bridge"), got.k("cursor"), got.k("undo")]), [[], [], []]);

    // the loader could not load all of it: the call fails with the loader's words, the cursor cleared, no undo step
    // (what the loader puts back: tests/daz/failed_load.dsa)
    let failed = dict(&result, json!({"ok": false, "failures": ["Belly: no figure in the scene matches Genesis 9 (load it first)"]}));
    let got = t.run_tool("load_from_blender", json!({"manifest": pkg, "replace": true}),
                         kw().with(&dict(&base, json!({"bridge": {"load": {"result": failed}}}))));
    same!(json!([got.k("out").k("error").k("code"), got.k("out").k("error").k("message")]),
          ["failed", "the loader says: Belly: no figure in the scene matches Genesis 9 (load it first)"]);
    same!(json!([got.k("cursor"), got.k("undo")]), [["set", "clear"], ["hold", "cancel"]]);
}

#[test]
fn test_load_from_blender_shape() {
    let Some(t) = dsa() else { return };
    // rule D12 (plan item 33): a shape preset from Blender is loaded unless shape is false (passed on as the loader's
    // shape), and its rows come back as `shapes`
    let tmp = t.folder();
    let (lib, more) = import_library(&tmp, &["content", "pkg"]);
    let (content, pkg) = (more[0].clone(), more[1].clone());
    let shape = json!({"type": "shape", "name": "Genesis 9 shape", "content_dir": content,
                       "path": format!("{content}/People/Genesis 9/Shapes/DazBlenderBridge/Genesis 9 shape.duf")});
    let pose = json!({"type": "pose", "name": "Pose", "content_dir": content, "path": format!("{content}/People/p.duf")});
    write_json(&format!("{pkg}/manifest.json"), &json!({"format": "dazblender-exchange", "format_version": "0.12",
                                                        "direction": "blender_to_daz", "assets": [shape, pose]}));
    let row = json!({"name": "Genesis 9 shape", "figure": "Genesis 9", "channels": 0, "sliders": 25, "changed": 3,
                     "unlocked": 1});
    let result = json!({"ok": true, "warnings": [], "morphs": [], "shapes": [dict(&row, json!({"extra": 1}))],
                        "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 300, "sliders": 12, "changed": 40,
                                   "unlocked": 0}], "maps": [], "clothing": []});
    let base = json!({"content": {"dirs": [lib], "loads": {}},
                      "bridge": {"load": {"result": result}}});

    let got = t.ok("load_from_blender", json!({"manifest": pkg}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(r.k("shapes"), [row]);
    let keys: Vec<&str> = obj(&r).keys().map(String::as_str).collect();
    let index = |key: &str| match keys.iter().position(|k| *k == key) {
        Some(i) => i,
        None => panic!("{key} is not in the result's keys (ValueError)"),
    };
    same!(index("shapes") + 1, index("poses")); // the shape is loaded first
    assert_eq!(got.k("bridge").last_item().k("shape"), &Value::Bool(true)); // assertIs(..., True)
    let got = t.ok("load_from_blender", json!({"manifest": pkg, "shape": false}), kw().with(&base));
    assert_eq!(got.k("bridge").last_item().k("shape"), &Value::Bool(false)); // assertIs(..., False)
    // the shape alone is something to load; with it off too there is nothing
    let got = t.ok("load_from_blender", json!({"manifest": pkg, "pose": false}), kw().with(&base));
    same!(pluck(got.k("bridge"), "call"), ["require", "readManifest", "loadOrPutBack"]);
    let e = t.error("load_from_blender", json!({"manifest": pkg, "pose": false, "shape": false}), kw().with(&base));
    same!(e.k("code"), "invalid_arguments");
    is_in!(concat!("nothing to load: the package has only what morphs, shape, pose, maps, clothing and cameras ",
                   "turned off"), e.k("message"));
}

#[test]
fn test_load_from_blender_animation() {
    let Some(t) = dsa() else { return };
    // rule D12: an animated package (Ferry plan item 10.2) sets Daz Studio's timeline; the result gives
    // it and each pose's frames, keys and blocked channels
    let tmp = t.folder();
    let (lib, more) = import_library(&tmp, &["content", "pkg", "still"]);
    let (content, pkg, still) = (more[0].clone(), more[1].clone(), more[2].clone());
    let pose = json!({"type": "pose", "name": "Pose", "content_dir": content, "path": format!("{content}/People/p.duf")});
    for (folder, extra) in [(pkg.clone(), json!({"timeline": {"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12}})),
                            (still.clone(), json!({}))] {
        write_json(&format!("{folder}/manifest.json"),
                   &dict(&json!({"format": "dazblender-exchange", "format_version": "0.11",
                                 "direction": "blender_to_daz", "assets": [pose]}), extra));
    }
    let blocked: Vec<Value> = (0..12)
        .map(|i| json!({"channel": "/head:?rotation/y/value", "frame": 7 + i, "frames": 6, "value": 22.0000001,
                        "target": 25.123456, "limited": true}))
        .collect();
    let result = json!({"ok": true, "warnings": [], "morphs": [], "maps": [], "clothing": [],
                        "timeline": {"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12},
                        "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 1788, "sliders": 398, "changed": 131,
                                   "unlocked": 5, "frames": 30, "keys": 3930, "blocked": blocked}]});
    let mine = json!({"step": 200, "anim": [0, 24000], "play": [200, 4000], "time": 600}); // 24 fps, frames 0-120, 1-20, 3
    let bridged = json!({"step": 160, "anim": [0, 4640], "play": [0, 4640], "time": 1920}); // what the loader sets
    let base = json!({"content": {"dirs": [lib], "loads": {}}, "timeline": mine,
                      "bridge": {"load": {"result": result, "timeline": bridged}}});

    let got = t.ok("load_from_blender", json!({"manifest": pkg}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(r.k("timeline"), result.k("timeline"));
    let p = r.k("poses").i(0);
    same!(json!([p.k("frames"), p.k("keys"), p.k("blocked_total"), arr(p.k("blocked")).len()]), [30, 3930, 12, 10]);
    same!(p.k("blocked").i(0), {"channel": "/head:?rotation/y/value", "frame": 7, "frames": 6,
                                "value": 22.0, "target": 25.1235, "limited": true});
    same!(json!([got.k("timeline"), got.k("undo")]), [bridged, ["hold", "Ropeway load_from_blender"]]);

    // a still package, or the pose left out: the loader sets no timeline (its result's is null), and so does the
    // result
    let still_result = dict(&result, json!({"timeline": null, "poses": []}));
    for args in [json!({"manifest": still}), json!({"manifest": pkg, "pose": false})] {
        if has(&args, "pose") {
            // something besides the pose to load
            let path = format!("{pkg}/manifest.json");
            let mut m: Value = serde_json::from_str(&fs::read_to_string(&path).expect("reading the manifest"))
                .expect("the manifest is JSON");
            m["assets"].as_array_mut().expect("the manifest's assets").push(
                json!({"type": "morph", "name": "Belly", "content_dir": content, "path": format!("{content}/data/Belly.dsf")}));
            write_json(&path, &m);
        }
        let got = t.ok("load_from_blender", args.clone(),
                       kw().with(&dict(&base, json!({"bridge": {"load": {"result": still_result}}}))));
        let timeline = parse(got.k("out").k("content").i(0).k("text")).k("timeline").clone();
        assert!(timeline.is_null(), "{timeline} is not None: {args}");
        same_msg!(args; got.k("timeline"), mine);
    }
}

#[test]
fn test_load_from_blender_cameras() {
    let Some(t) = dsa() else { return };
    // rule D12 (plan item 34): a package's cameras, alone or with assets, are loaded unless cameras is false, and
    // set_camera (the loader's `camera`) puts the scene camera into the viewport and its render size into the render
    // settings: outside the undo history, so what they were is read first and given back as scene.before
    let tmp = t.folder();
    let (lib, more) = import_library(&tmp, &["content", "cams", "both"]);
    let (content, cams, both) = (more[0].clone(), more[1].clone(), more[2].clone());
    let camera = json!({"id": "Cam", "name": "Blender Cam", "active": true, "render_size": [1080, 1920]});
    let pose = json!({"type": "pose", "name": "Pose", "content_dir": content, "path": format!("{content}/People/p.duf")});
    for (folder, assets, extra) in [(cams.clone(), json!([]), json!({})), (both.clone(), json!([pose]), json!({}))] {
        write_json(&format!("{folder}/manifest.json"),
                   &dict(&json!({"format": "dazblender-exchange", "format_version": "0.12",
                                 "direction": "blender_to_daz", "assets": assets, "cameras": [camera]}), extra));
    }
    let row = json!({"id": "Cam", "name": "BlenderCam", "label": "Blender Cam", "created": true, "animated": false,
                     "frames": 1, "problems": 0});
    let result = json!({"ok": true, "warnings": [], "morphs": [], "shapes": [], "poses": [], "maps": [], "clothing": [],
                        "cameras": [row], "timeline": null, "scene": {"camera": "BlenderCam", "render_size": [1080, 1920]}});
    // the camera as the loader left it in the scene: Use Local Dimensions on, Point At the figure
    let mut nodes = scene().k("nodes").clone();
    nodes.as_array_mut().expect("the scene's nodes").push(
        json!({"name": "BlenderCam", "label": "Blender Cam", "id": 80, "cls": "DzBasicCamera",
               "props": [{"name": "Local Dimensions", "cls": "DzBoolProperty", "value": 1},
                         {"name": "Point At", "cls": "DzNodeProperty", "target": "Genesis9"}]}));
    let show = json!({"camera": "BlenderCam", "size": [1080, 1920], "aspect": [9, 16]});
    let base = json!({"content": {"dirs": [lib], "loads": {}}, "nodes": nodes,
                      "bridge": {"load": {"result": result, "show": show}}});
    let before = json!({"camera": "Perspective View", "camera_name": "PerspectiveView", "render_size": [1920, 1080],
                        "aspect": [16, 9], "aspect_constrained": true, "constrain_proportions": true, "render_type": 2,
                        "renderer": "NVIDIA Iray"});
    let untouched = json!({"size": [1920, 1080], "aspect": [16, 9], "constrained": true, "constrain": true, "type": 2,
                           "renderer": "NVIDIA Iray", "set": []});

    // cameras alone are something to load; the loader is asked for cameras and the scene camera
    let got = t.ok("load_from_blender", json!({"manifest": cams}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(r.k("cameras"), [dict(&row, json!({"local_dimensions": true, "point_at": "Genesis 9"}))]);
    same!(r.k("scene"), {"camera": "BlenderCam", "render_size": [1080, 1920], "before": before});
    same!(r.k("warnings"), [
        "Blender Cam: Point At turns it toward Genesis 9 in Daz Studio, not where Blender's camera looks",
        concat!("Blender Cam: Use Local Dimensions is on, so Daz Studio renders it at its own Pixel Size (set to ",
                "Blender's render size), not the render settings'")]);
    let load = got.k("bridge").last_item();
    same!(json!([load.k("cameras"), load.k("camera"), load.k("undo")]), [true, true, ["hold"]]);
    // a load that went through leaves what the loader set
    same!(json!([got.k("viewportCamera"), got.k("renderState").k("size"), got.k("renderState").k("constrain")]),
          ["BlenderCam", [1080, 1920], false]);
    same!(got.k("undo"), ["hold", "Ropeway load_from_blender"]);

    // set_camera false: the loader leaves the viewport and the render settings, and the result has no scene
    let quiet = dict(&result, json!({"scene": {}}));
    let got = t.ok("load_from_blender", json!({"manifest": cams, "set_camera": false}),
                   kw().with(&dict(&base, json!({"bridge": {"load": {"result": quiet, "show": show}}}))));
    same!(json!([got.k("bridge").last_item().k("cameras"), got.k("bridge").last_item().k("camera")]), [true, false]);
    not_in!("scene", parse(got.k("out").k("content").i(0).k("text")));
    same!(json!([got.k("viewportCamera"), got.k("renderState")]), ["PerspectiveView", untouched]);

    // cameras false: a package of cameras only has nothing to load; with assets the rest loads without them
    let e = t.error("load_from_blender", json!({"manifest": cams, "cameras": false}), kw().with(&base));
    same!(e.k("code"), "invalid_arguments");
    is_in!(concat!("nothing to load: the package has only what morphs, shape, pose, maps, clothing and cameras ",
                   "turned off"), e.k("message"));
    let got = t.ok("load_from_blender", json!({"manifest": both, "cameras": false}),
                   kw().with(&dict(&base, json!({"bridge": {"load": {
                       "result": dict(&result, json!({"cameras": [], "scene": {}}))}}}))));
    same!(got.k("bridge").last_item().k("cameras"), false);
    same!(json!([got.k("viewportCamera"), got.k("renderState")]), ["PerspectiveView", untouched]);
}

#[test]
fn test_bridge_version() {
    let Some(t) = dsa() else { return };
    // rules D11 and D12: the transfer's Daz scripts of another version than the plugin's (older, newer, none) are refused
    // before anything is written or loaded, saying to install the current release, which holds both
    let tmp = t.folder();
    let (lib, out, pkg) = (format!("{tmp}/lib"), format!("{tmp}/out"), format!("{tmp}/pkg"));
    for d in [format!("{lib}/Scripts/Ropeway"), out.clone(), pkg.clone()] {
        makedirs(&d);
    }
    for name in ["dbb_export.js", "dbb_import.js"] {
        touch(&format!("{lib}/Scripts/Ropeway/{name}"));
    }
    write_json(&format!("{pkg}/manifest.json"),
               &json!({"format": "dazblender-exchange", "format_version": "0.11", "direction": "blender_to_daz",
                       "assets": [{"type": "morph", "name": "Belly", "content_dir": tmp, "path": format!("{tmp}/b.dsf")}]}));
    let calls = json!({"export_to_blender": "exportPackage", "load_from_blender": "readManifest"});
    for (tool, args) in [("export_to_blender", json!({"folder": format!("{out}/new")})),
                         ("load_from_blender", json!({"manifest": pkg}))] {
        let module = format!("{lib}/Scripts/Ropeway/{}",
                             if tool == "export_to_blender" { "dbb_export.js" } else { "dbb_import.js" });
        // the plugin is version 0.1.0 (run_tool's job)
        for (version, words) in [(json!("0.0.9"), "are version 0.0.9;"), (json!("0.1.1"), "are version 0.1.1;"),
                                 (json!("0.1"), "are version 0.1;"), (Value::Null, "have no version;"),
                                 (json!("dev"), "are version dev;")] {
            // was subTest(tool=tool, version=version): here the first failure ends the test
            let sub = format!("tool={tool} version={version}");
            let got = t.run_tool(tool, args.clone(), kw().x("content", json!({"dirs": [lib], "loads": {}}))
                                                         .x("bridge", json!({"version": version})));
            assert!(!truthy(got.k("out").k("ok")), "{sub}");
            same_msg!(sub; got.k("out").k("error").k("code"), "failed");
            let message = got.k("out").k("error").k("message");
            is_in!(format!("Ropeway's Daz scripts installed in Daz Studio ({module}) {words}"), message, sub);
            // installing the scripts alone would not do: the plugin is out of step too, and Daz Studio holds its file open
            is_in!(concat!("this plugin is version 0.1.0. The user can close Daz Studio and then run ropeway.exe from the ",
                           "current Ropeway release package, which installs the plugin, the Daz scripts and the Blender ",
                           "extension together"), message, sub);
            same_msg!(sub; pluck(got.k("bridge"), "call"), ["require"]);
            same_msg!(sub; json!([got.k("cursor"), got.k("undo")]), [[], []]);
            assert!(!exists(&format!("{out}/new")), "{sub}");
            let _ = fs::remove_dir_all(format!("{out}/new"));
        }
        // the same version goes on
        let got = t.ok(tool, args.clone(), kw().x("content", json!({"dirs": [lib], "loads": {}}))
                                               .x("bridge", json!({"version": "0.1.0"})));
        is_in!(calls.k(tool), pluck(got.k("bridge"), "call"), tool);
        let _ = fs::remove_dir_all(format!("{out}/new"));
    }
}

/// `{n["id"]: n[key] for n in nodes}[id]`
#[track_caller]
fn by_id(nodes: &Value, key: &str, id: i64) -> Value {
    let mut found = None;
    for n in arr(nodes) {
        let (node_id, value) = (n.k("id"), n.k(key));
        if alike(node_id, &json!(id)) {
            found = Some(value.clone());
        }
    }
    match found {
        Some(value) => value,
        None => panic!("no node with id {id} (KeyError) in {nodes}"),
    }
}

#[test]
fn test_set_environment() {
    let Some(t) = dsa() else { return };
    // rule D13: Iray's Environment Options node, made when the scene has none yet (inside the undo step); the mode
    // by index; the map set with setMap, only from an image file that exists; every argument checked first
    let tmp = t.folder();
    let hdr = format!("{tmp}/sky.hdr");
    for f in [hdr.clone(), format!("{tmp}/sky.txt")] {
        touch(&f);
    }
    mkdir(&format!("{tmp}/dir.hdr"));
    let got = t.ok("set_environment", json!({"mode": "dome_only", "hdri": hdr.replace('/', "\\"), "intensity": 2.5,
                                             "rotation_degrees": 90, "draw_dome": true}), kw());
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let state = by(got.k("state"), "path");
    let env = state.k("Environment Options");
    same!(json!([r.k("node"), r.k("id"), r.k("created"), r.k("before"), r.k("undo")]),
          ["Environment Options", env.k("id"), true, null, "Ropeway set_environment"]);
    // and Iray's Tonemapper Options, in the same step: without it an export carries no tone mapping
    assert_eq!(r.k("tonemapper_created"), &Value::Bool(true)); // assertIs(..., True)
    same!(arr(&pluck(got.k("state"), "cls")).iter().filter(|c| **c == "DzTonemapperNode").count(), 1);
    same!(r.k("after"), {"mode": "dome_only", "mode_label": "Dome Only", "hdri": hdr, "intensity": 2.5,
                         "rotation_degrees": 90, "draw_dome": true});
    same!(json!([env.k("props").k("Environment Mode"), env.k("props").k("Draw Dome"), env.k("maps")]),
          [1, 1, {"Environment Map": hdr}]);
    same!(got.k("undo"), ["hold", "Ropeway set_environment"]);
    not_in!("notes", r);

    // the scene's node is used (the first of two, said); '' removes the map; another renderer is said
    let old = json!({"name": "Environment Options", "id": 80, "cls": "DzEnvironmentNode", "map": "C:/old/sky.hdr"});
    let nodes = json!([old, {"name": "Environment Options 2", "id": 81, "cls": "DzEnvironmentNode"}]);
    let got = t.ok("set_environment", json!({"hdri": " ", "intensity": 0, "mode": "scene_only"}),
                   kw().nodes(nodes).x("render", json!({"renderer": "3Delight", "rendererClass": "Dz3DelightRenderer"})));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("node"), r.k("id"), r.k("created"), r.k("before").k("hdri"), r.k("before").k("mode")]),
          ["Environment Options", 80, false, "C:/old/sky.hdr", "dome_and_scene"]);
    same!(json!([r.k("after").k("hdri"), r.k("after").k("intensity"), r.k("after").k("mode")]), [null, 0, "scene_only"]);
    same!(r.k("notes"), ["the scene has 2 environment nodes; the first was set",
                         "the active renderer is 3Delight: these are Iray's settings"]);
    same!(by_id(got.k("state"), "maps", 80), {"Environment Map": null});
    // a scene with its Tonemapper Options keeps that one
    let tone = json!({"name": "Tonemapper Options", "id": 82, "cls": "DzTonemapperNode"});
    let got = t.ok("set_environment", json!({"intensity": 3}), kw().nodes(json!([old, tone])));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    assert_eq!(r.k("tonemapper_created"), &Value::Bool(false)); // assertIs(..., False)
    same!(pluck(&filter(got.k("state"), |n| n.k("cls") == "DzTonemapperNode"), "id"), [82]);
    // a Daz Studio whose scripts cannot make it: the environment is set, and the note says what that means
    let got = t.ok("set_environment", json!({"intensity": 3}), kw().nodes(json!([old])).x("tonemapper", json!({"noClass": true})));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    assert_eq!(r.k("tonemapper_created"), &Value::Bool(false)); // assertIs(..., False)
    not_in!("DzTonemapperNode", pluck(got.k("state"), "cls"));
    is_in!(concat!("cannot make Iray's Tonemapper Options node (no DzTonemapperNode): an export carries no tone ",
                   "mapping"), r.k("notes").i(0));

    for (args, words) in [(json!({}), "nothing to set"), (json!({"mode": "dome"}), "mode must be one of dome_and_scene, dome_only"),
                          (json!({"hdri": "sky.hdr"}), "absolute path"), (json!({"hdri": format!("{tmp}/../sky.hdr")}), "'..'"),
                          (json!({"hdri": format!("{tmp}/sky.txt")}), "must be an image file"),
                          (json!({"hdri": format!("{tmp}/missing.hdr")}), "no file"),
                          (json!({"hdri": format!("{tmp}/dir.hdr")}), "no file"),
                          (json!({"intensity": -1}), "must not be negative"),
                          (json!({"intensity": "1"}), "intensity must be a number"),
                          (json!({"rotation_degrees": 361}), "from 0 to 360"), (json!({"draw_dome": 1}), "true or false"),
                          (json!({"mode": "dome_only", "hdri": format!("{tmp}/missing.hdr")}), "no file")] {
        let got = t.run_tool("set_environment", args.clone(), kw());
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; got.k("undo"), []);
        not_in!("Environment Options", pluck(got.k("state"), "path"), args);
        not_in!("DzTonemapperNode", pluck(got.k("state"), "cls"), args);
    }
    // Daz Studio does not take the image: the step (with the node it made) is cancelled
    let got = t.run_tool("set_environment", json!({"hdri": hdr}), kw().x("environment", json!({"refuses": true})));
    same!(json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", ["hold", "cancel"]]);
    is_in!("did not take", got.k("out").k("error").k("message"));
    // a Daz Studio whose scripts cannot make the node: fine while the scene has one
    let got = t.run_tool("set_environment", json!({"draw_dome": true}), kw().x("environment", json!({"noClass": true})));
    same!(json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", []]);
    is_in!("cannot make Iray's Environment Options node", got.k("out").k("error").k("message"));
    let r = t.text("set_environment", json!({"draw_dome": true}),
                   kw().nodes(json!([old])).x("environment", json!({"noClass": true})));
    assert!(truthy(r.k("after").k("draw_dome")));
}

/// Python's re.search(r"^[0-9a-f]{16}$", text), with no newline allowed at the end.
fn hex16(text: &str) -> bool {
    text.len() == 16 && text.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// The selected nodes' paths and the primary selection after an export (test_export_file's `selection`).
#[track_caller]
fn selection(got: &Value) -> Value {
    let paths: Vec<Value> =
        arr(got.k("state")).iter().filter(|n| truthy(n.k("selected"))).map(|n| n.k("path").clone()).collect();
    json!([paths, got.k("primary")])
}

#[test]
fn test_export_file() {
    let Some(t) = dsa() else { return };
    // rules D14 and S16: FBX or OBJ by the file's extension through Daz Studio's exporter without its dialog; the
    // selected nodes by default (a selected bone stands for its figure); options checked against the exporter's
    // own; existing files only with replace, after a preview, as long as nothing changed since; the selection put
    // back; nothing in the undo history
    let tmp = t.folder();
    let (out, lib) = (format!("{tmp}/out"), format!("{tmp}/lib"));
    for d in [out.clone(), lib.clone(), format!("{out}/d.obj")] {
        makedirs(&d);
    }
    let base = json!({"content": {"dirs": [lib], "loads": {}}});

    let got = t.ok("export_file", json!({"file": format!("{out}/a.obj")}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("file"), r.k("format"), r.k("exporter"), r.k("nodes"), r.k("node_count")]),
          [format!("{out}/a.obj"), "obj", "DzObjExporter", ["Genesis9"], 1]);
    same!(json!([pluck(r.k("written"), "file"), r.k("written_count"), r.k("overwritten")]), [["a.mtl", "a.obj"], 2, []]);
    same!(r.k("options"), {"IncludeParented": true, "SelectedOnly": true, "SelectedRootsOnly": true,
                           "PrimaryRootOnly": false, "CollectMaps": false});
    let export = got.k("exports").i(0);
    same!(json!([export.k("cls"), export.k("file"), export.k("selected"), export.k("primary")]),
          ["DzObjExporter", format!("{out}/a.obj"), ["Genesis9"], "Genesis9"]);
    same!(json!([export.k("options").k("RunSilent"), export.k("options").k("IgnoreInvisible")]), [1, true]);
    same!(json!([got.k("undo"), selection(&got)]), [[], [["Genesis9"], "Genesis9"]]);
    not_in!("notes", r);

    // named nodes (the same one twice counts once); the exporter's texture folder is off even when its default is on
    let got = t.ok("export_file", json!({"file": format!("{out}/b.FBX"), "nodes": ["Camera", "#61", "Camera 1"],
                                         "options": {"IncludeMorphs": true}}), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let export = got.k("exports").i(0);
    same!(json!([r.k("format"), r.k("nodes"), pluck(r.k("written"), "file")]),
          ["fbx", ["Camera", "Group/Cube"], ["b.FBX"]]);
    same!(json!([export.k("selected"), export.k("primary")]), [["Camera", "Cube"], "Camera"]);
    same!(r.k("options"), {"IncludeFigures": true, "IncludeProps": true, "IncludeMorphs": true,
                           "IncludeSelectedOnly": true, "CollectTextures": false,
                           "GenerateMayaHelperScript": false});
    same!(json!([export.k("options").k("CollectTextures"), export.k("options").k("RunSilent")]), [false, 1]);
    same!(selection(&got), [["Genesis9"], "Genesis9"]);

    // a selected bone (a click on a figure) stands for its figure; hidden nodes are said, differently per format
    let rig = json!([{"name": "G", "id": 1, "cls": "DzFigure", "object": {},
                      "children": [bone("hip", vec![], json!({"id": 2, "selected": true}))]},
                     {"name": "Lamp", "id": 3, "cls": "DzSpotLight", "hidden": true}]);
    let got = t.ok("export_file", json!({"file": format!("{out}/g.obj")}), kw().nodes(rig.clone()).with(&base));
    same!(json!([got.k("exports").i(0).k("selected"), got.k("primary")]), [["G"], "hip"]);
    for (ext, words) in [(".obj", "(OBJ leaves hidden nodes out"), (".fbx", "(FBX exports them")] {
        let r = t.text("export_file", json!({"file": format!("{out}/lamp{ext}"), "nodes": ["Lamp", "G"]}),
                       kw().nodes(rig.clone()).with(&base));
        same_msg!(ext; arr(r.k("notes")).len(), 1);
        assert!(st(r.k("notes").i(0)).starts_with(&format!("hidden: Lamp {words}")), "{}", r.k("notes"));
    }

    // options of each type; without its .mtl an OBJ does not touch an existing one
    touch(&format!("{out}/c.mtl"));
    let got = t.ok("export_file", json!({"file": format!("{out}/c.obj"), "options": {
        "WriteMtllib": false, "VertAxis": "Z", "Scale": 2.54, "FloatPrecision": 6, "IncludeParented": false}}), kw().with(&base));
    same!(pluck(parse(got.k("out").k("content").i(0).k("text")).k("written"), "file"), ["c.obj"]);
    let o = got.k("exports").i(0).k("options");
    same!(json!([o.k("WriteMtllib"), o.k("VertAxis"), o.k("Scale"), o.k("FloatPrecision"), o.k("IncludeParented")]),
          [false, "Z", 2.54, 6, false]);

    // overwriting: refused without replace; with it a preview, then the export only with the preview's fingerprint
    let mut args = json!({"file": format!("{out}/a.obj")});
    let got = t.run_tool("export_file", args.clone(), kw().with(&base));
    same!(got.k("out").k("error").k("code"), "invalid_arguments");
    is_in!("these files exist (give replace", got.k("out").k("error").k("message"));
    is_in!(format!("{out}/a.mtl"), got.k("out").k("error").k("message"));
    same!(got.k("exports"), []);
    args["replace"] = json!(true);
    let got = t.ok("export_file", args.clone(), kw().with(&base));
    let preview = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([preview.k("tool"), preview.k("needs_confirmation"), preview.k("nodes"), preview.k("node_count")]),
          ["export_file", true, ["Genesis9"], 1]);
    same!(pluck(preview.k("will_overwrite"), "file"), [format!("{out}/a.obj"), format!("{out}/a.mtl")]);
    let mut keys: Vec<&String> = obj(preview.k("will_overwrite").i(0)).keys().collect();
    keys.sort();
    same!(keys, ["file", "modified", "size"]);
    // was assertRegex(r"^[0-9a-f]{16}$")
    assert!(hex16(st(preview.k("fingerprint"))), "{}", preview.k("fingerprint"));
    same!(got.k("exports"), []);
    let got = t.ok("export_file", dict(&args, json!({"_confirmed": preview.k("fingerprint")})), kw().with(&base));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("overwritten"), r.k("written_count"), arr(got.k("exports")).len()]), [["a.mtl", "a.obj"], 2, 1]);
    // the files changed since that preview; a made-up fingerprint; other nodes or options than previewed
    let got = t.ok("export_file", args.clone(), kw().with(&base));
    let again = parse(got.k("out").k("content").i(0).k("text")).k("fingerprint").clone();
    assert!(!alike(&again, preview.k("fingerprint")), "{again} == {}", preview.k("fingerprint")); // assertNotEqual
    for (confirmed, extra) in [(preview.k("fingerprint").clone(), json!({})), (json!("0".repeat(16)), json!({})),
                               (again.clone(), json!({"nodes": ["Camera"]})), (again.clone(), json!({"options": {"Scale": 2}}))] {
        let got = t.run_tool("export_file", dict(&dict(&args, json!({"_confirmed": confirmed})), extra.clone()), kw().with(&base));
        same_msg!(extra; got.k("out").k("error").k("code"), "failed");
        is_in!("changed since the preview", got.k("out").k("error").k("message"));
        same_msg!(extra; got.k("exports"), []);
    }

    let usable = concat!("Options of DzObjExporter: DepthAxis, FloatPrecision, IgnoreInvisible, IncludeParented, LatAxis, ",
                         "Scale, VertAxis, WriteMtllib, WriteVN");
    let x = format!("{out}/x.obj");
    let nope = format!("Nope: not an option of DzObjExporter. {usable}");
    for (args, words) in [(json!({"file": format!("{out}/x.abc")}), "file must end in .fbx or .obj"),
                          (json!({"file": "x.obj"}), "absolute path"), (json!({"file": format!("{out}/../x.obj")}), "'..'"),
                          (json!({"file": format!("{out}/missing/x.obj")}), "does not exist"),
                          (json!({"file": format!("{out}/d.obj")}), "is a folder"),
                          (json!({"file": format!("{lib}/x.obj")}), "never go into a content directory"),
                          (json!({"file": x, "options": {"Nope": 1}}), nope.as_str()),
                          (json!({"file": x, "options": {"CollectMaps": true}}), "CollectMaps: set by this tool"),
                          (json!({"file": x, "options": {"RunSilent": 0}}), "RunSilent: set by this tool"),
                          (json!({"file": x, "options": {"Preset": "x"}}), "Preset: not accepted (of the text options only"),
                          (json!({"file": format!("{out}/x.fbx"), "options": {"SelectedOnly": true}}), "not an option of DzFbxExporter"),
                          (json!({"file": x, "options": {"IgnoreInvisible": 1}}), "IgnoreInvisible: must be true or false"),
                          (json!({"file": x, "options": {"FloatPrecision": 2.5}}), "must be a whole number"),
                          (json!({"file": x, "options": {"VertAxis": "up"}}), "must be X, Y or Z"),
                          (json!({"file": x, "options": {"Scale": "2"}}), "Scale: must be a number"),
                          (json!({"file": x, "options": [1]}), "options must be an object"),
                          (json!({"file": x, "nodes": ["Genesis9/hip"]}), "is a bone: name its figure"),
                          (json!({"file": x, "nodes": ["Nope"]}), "no node")] {
        let got = t.run_tool("export_file", args.clone(), kw().with(&base));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; json!([got.k("exports"), got.k("undo")]), [[], []]);
    }
    assert!(!exists(&x));
    let e = t.error("export_file", json!({"file": x}), kw().nodes(json!([{"name": "Cube", "id": 1, "object": {}}])).with(&base));
    same!(e.k("code"), "invalid_arguments");
    is_in!("nothing to export", e.k("message"));
    // the exporter fails, or Daz Studio has none: the selection is back
    let got = t.run_tool("export_file", json!({"file": x, "nodes": ["Camera"]}),
                         kw().with(&dict(&base, json!({"export": {"error": 3}}))));
    same!(got.k("out").k("error").k("code"), "failed");
    is_in!(format!("did not write {} (error 3)", text::quote(&x)), got.k("out").k("error").k("message"));
    same!(json!([got.k("exports").i(0).k("selected"), selection(&got)]), [["Camera"], [["Genesis9"], "Genesis9"]]);
    let e = t.error("export_file", json!({"file": format!("{out}/x.fbx")}),
                    kw().with(&dict(&base, json!({"export": {"missing": "DzFbxExporter"}}))));
    same!(json!([e.k("code"), e.k("message")]), ["failed", "Daz Studio has no DzFbxExporter"]);
}

#[test]
fn test_save_scene() {
    let Some(t) = dsa() else { return };
    // rules D15 and S16: a new file is saved at once and becomes the scene's file (Save As); overwriting, the open
    // file included, previews what is there and saves only with the preview's fingerprint
    let tmp = t.folder();
    let out = format!("{tmp}/out");
    mkdir(&out);
    let new = format!("{out}/new.duf");
    let got = t.ok("save_scene", json!({"file": new.replace('/', "\\")}), kw());
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("file"), pluck(r.k("written"), "file"), r.k("overwritten"), r.k("open_file"),
                 r.k("unsaved_changes")]),
          [new, [new, format!("{new}.png"), format!("{out}/new.tip.png")], [], new, false]);
    same!(json!([got.k("saves"), got.k("sceneFile"), got.k("needsSave"), got.k("undo")]), [[new], new, false, []]);

    // where it is: the open file is overwritten only after a preview
    let opened = json!({"file": new, "needsSave": true, "nodes": []});
    let got = t.ok("save_scene", json!({}), kw().x("scene", opened.clone()));
    let preview = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([preview.k("tool"), preview.k("file"), preview.k("needs_confirmation"), preview.k("open_file"),
                 preview.k("unsaved_changes")]), ["save_scene", new, true, true, true]);
    same!(pluck(preview.k("will_overwrite"), "file"), [new, format!("{new}.png"), format!("{out}/new.tip.png")]);
    same!(got.k("saves"), []);
    let got = t.ok("save_scene", json!({"_confirmed": preview.k("fingerprint")}), kw().x("scene", opened.clone()));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("overwritten"), got.k("saves"), got.k("needsSave")]),
          [[new, format!("{new}.png"), format!("{out}/new.tip.png")], [new], false]);
    // the files changed since the preview; a fingerprint for another file
    let got = t.ok("save_scene", json!({}), kw().x("scene", opened.clone()));
    let fp = parse(got.k("out").k("content").i(0).k("text")).k("fingerprint").clone();
    for args in [json!({"_confirmed": preview.k("fingerprint")}), json!({"file": format!("{out}/other.duf"), "_confirmed": fp})] {
        let got = t.run_tool("save_scene", args.clone(), kw().x("scene", opened.clone()));
        same_msg!(args; got.k("out").k("error").k("code"), "failed");
        is_in!("changed since the preview", got.k("out").k("error").k("message"));
        same_msg!(args; got.k("saves"), []);
    }

    // another file with only Daz Studio's thumbnail there: previewed too; not the open file
    touch(&format!("{out}/thumb.duf.png"));
    let got = t.ok("save_scene", json!({"file": format!("{out}/thumb.duf")}), kw().x("scene", opened.clone()));
    let preview = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([pluck(preview.k("will_overwrite"), "file"), preview.k("open_file"), got.k("saves")]),
          [[format!("{out}/thumb.duf.png")], false, []]);

    for (args, words, case) in [(json!({}), "the scene has never been saved: give file", json!({"nodes": []})),
                                (json!({"file": format!("{out}/x.txt")}), "file must end in .duf", opened.clone()),
                                (json!({"file": "x.duf"}), "absolute path", opened.clone()),
                                (json!({"file": format!("{out}/missing/x.duf")}), "does not exist", opened.clone())] {
        let got = t.run_tool("save_scene", args.clone(), kw().x("scene", case));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; got.k("saves"), []);
    }
    // Daz Studio does not save: said, with a hint when it was to overwrite
    let e = t.error("save_scene", json!({"file": format!("{out}/err.duf")}),
                    kw().x("scene", opened.clone()).x("save", json!({"error": 5})));
    same!(e.k("code"), "failed");
    assert!(st(e.k("message")).ends_with("(error 5)"), "{}", e.k("message"));
    let fp = t.text("save_scene", json!({}), kw().x("scene", opened.clone())).k("fingerprint").clone();
    let e = t.error("save_scene", json!({"_confirmed": fp}), kw().x("scene", opened.clone()).x("save", json!({"error": 5})));
    is_in!("(error 5); it may refuse to overwrite", e.k("message"));
}

#[test]
fn test_delete_nodes() {
    let Some(t) = dsa() else { return };
    // rules D16 and S16: always a preview first, of the nodes that go (with everything parented to them) and of what
    // fits to or points at them; then one undo step that deletes only what was previewed
    let mut nodes = scene().k("nodes").clone();
    {
        let list = nodes.as_array_mut().expect("the scene's nodes");
        let camera = match list.iter_mut().find(|n| n.k("name") == "Camera") {
            Some(camera) => camera,
            None => panic!("no Camera (IndexError)"),
        };
        camera["props"] = json!([{"name": "Point At", "cls": "DzNumericNodeProperty", "value": 0, "target": "Genesis9"}]);
        list.push(json!({"name": "Environment Options", "id": 80, "cls": "DzEnvironmentNode", "sun": "Sun"}));
    }
    let got = t.ok("delete_nodes", json!({"nodes": ["Genesis 9"]}), kw().nodes(nodes.clone()));
    let preview = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([preview.k("tool"), preview.k("needs_confirmation"), preview.k("count"), preview.k("bones"),
                 preview.k("viewport_camera")]), ["delete_nodes", true, 2, 3, false]);
    same!(preview.k("will_delete"),
          [{"id": 10, "path": "Genesis9", "label": "Genesis 9", "kind": "figure"},
           {"id": 30, "path": "Genesis9/hip/head/Hat", "label": "Hat", "kind": "prop"}]);
    same!(preview.k("affected"), [{"node": "Shirt", "fitted_to": "Genesis9"},
                                  {"node": "Camera", "property": "Point At", "points_at": "Genesis9"}]);
    is_in!("One undo in Daz Studio brings them back", preview.k("note"));
    same!(json!([got.k("removed"), got.k("undo")]), [[], []]);

    let got = t.ok("delete_nodes", json!({"nodes": ["Genesis 9"], "_confirmed": preview.k("fingerprint")}),
                   kw().nodes(nodes.clone()));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("deleted"), r.k("count"), r.k("affected"), r.k("undo")]),
          [preview.k("will_delete"), 2, preview.k("affected"), "Ropeway delete_nodes"]);
    // was assertFalse({"tool", "will_delete", "needs_confirmation", "fingerprint"} & set(r))
    assert!(!["tool", "will_delete", "needs_confirmation", "fingerprint"].iter().any(|k| has(&r, k)), "{r}");
    same!(json!([got.k("removed"), got.k("undo")]), [["Genesis9"], ["hold", "Ropeway delete_nodes"]]);
    // was assertFalse({"Genesis9", "Genesis9/hip/head/Hat"} & {n["path"] for n in got["state"]})
    let paths = pluck(got.k("state"), "path");
    assert!(!["Genesis9", "Genesis9/hip/head/Hat"].iter().any(|p| arr(&paths).iter().any(|x| x == p)), "{paths}");

    // only what was previewed: a made-up fingerprint, or one for other nodes, deletes nothing
    for args in [json!({"nodes": ["Genesis9"], "_confirmed": "0".repeat(16)}),
                 json!({"nodes": ["Hat"], "_confirmed": preview.k("fingerprint")})] {
        let got = t.run_tool("delete_nodes", args.clone(), kw().nodes(nodes.clone()));
        same_msg!(args; got.k("out").k("error").k("code"), "failed");
        is_in!("changed since the preview", got.k("out").k("error").k("message"));
        same_msg!(args; json!([got.k("removed"), got.k("undo")]), [[], []]);
    }

    // a node inside another named one goes with it; a light the environment's sun points at; the viewport's camera
    let fp = t.text("delete_nodes", json!({"nodes": ["#62", "Group"]}), kw().nodes(nodes.clone()));
    same!(pluck(fp.k("will_delete"), "path"), ["Group", "Group/Cube", "Group/Box", "Group/Sub", "Group/Sub/Cube"]);
    let got = t.ok("delete_nodes", json!({"nodes": ["#62", "Group"], "_confirmed": fp.k("fingerprint")}),
                   kw().nodes(nodes.clone()));
    same!(got.k("removed"), ["Group"]);
    let sun = t.text("delete_nodes", json!({"nodes": ["Sun"]}), kw().nodes(nodes.clone()));
    same!(sun.k("affected"), [{"node": "Environment Options", "property": "SS Sun Direction",
                               "points_at": "Sun"}]);
    assert!(truthy(t.text("delete_nodes", json!({"nodes": ["Camera"]}),
                          kw().nodes(nodes.clone()).viewport(json!({"camera": "Camera"}))).k("viewport_camera")));

    for (names, words) in [(json!(["Genesis9/hip"]), "is a bone: delete its figure"), (json!(["Nope"]), "no node")] {
        let got = t.run_tool("delete_nodes", json!({"nodes": names}), kw().nodes(nodes.clone()));
        same_msg!(names; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same!(json!([got.k("removed"), got.k("undo")]), [[], []]);
    }
    // Daz Studio does not delete: the undo step is cancelled
    let got = t.run_tool("delete_nodes", json!({"nodes": ["Genesis9"], "_confirmed": preview.k("fingerprint")}),
                         kw().nodes(nodes.clone()).x("remove", json!({"fail": true})));
    same!(got.k("out").k("error").k("code"), "failed");
    is_in!("did not delete Genesis9; nothing was deleted", got.k("out").k("error").k("message"));
    same!(got.k("undo"), ["hold", "cancel"]);
}

/// A figure with a hand (its centre at 50, 90, 3), a fitted shirt, a held knife, and a sword and a moving ball beside it.
fn hand_scene() -> Value {
    let knife = json!({"name": "Knife", "id": 31, "pos": [55, 90, 3], "object": {"vertices": 8}});
    let hand = bone("r_hand", vec![knife], json!({"id": 12, "origin": [50, 90, 3]}));
    json!([
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure", "object": {},
         "children": [bone("hip", vec![hand], json!({"id": 11, "origin": [0, 95, 0]})),
                      {"name": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9", "object": {}}]},
        {"name": "Sword", "id": 40, "pos": [100, 0, 0], "origin": [0, 20, 0], "object": {"vertices": 8},
         "children": [{"name": "Tassel", "id": 41, "object": {}}]},
        {"name": "Ball", "id": 50, "object": {}, "keyed": {"XTranslate": [[0, 0], [4800, 30]]}},
        {"name": "Pinned", "id": 60, "object": {}, "locked": ["YRotate"]},
        {"name": "Nailed", "id": 61, "object": {}, "locked": ["XTranslate", "YRotate"], "slips": [51, 0, 0]},
        {"name": "Short", "id": 62, "object": {}, "limits": {"XTranslate": [-10, 10]}},
        {"name": "Grown", "id": 63, "object": {}, "slips": [0, 0.005, 0]},
        {"name": "Stone", "id": 70, "object": {}, "stuck": true},
    ])
}

#[test]
fn test_set_parent() {
    let Some(t) = dsa() else { return };
    // rule D20: a node goes onto a bone or another node where it is, or at a place given from the parent's centre in the
    // figure's rest space (its translation is parent centre + place - its own centre); one undo step
    fn row(got: &Value, id: u64) -> &Value {
        first(got.k("state"), |n| n.k("id") == &json!(id))
    }
    let got = t.ok("set_parent", json!({"node": "Sword", "parent": "Genesis9/r_hand"}), kw().nodes(hand_scene()));
    same!(got.k("parentCalls"), [["add", "r_hand", "Sword", true]]);
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("node"), r.k("parent"), r.k("parent_id"), r.get("parent_before"), r.k("undo")]),
          ["Genesis9/hip/r_hand/Sword", "Genesis9/hip/r_hand", 12, null, "Ropeway set_parent"]);
    same!(json!([row(&got, 40).k("pos"), got.k("undo")]), [[100, 0, 0], ["hold", "Ropeway set_parent"]]);
    same!(json!([r.k("position"), r.k("rotation")]), [[50, -70, -3], [0, 0, 0]]); // where it is, told the same way

    let args = json!({"node": "Sword", "parent": "Genesis9/r_hand", "position": [1, -5, 10], "rotation": [10, 20, 30]});
    let timeline = json!({"time": 1120}); // frame 7: a node that is not animated is not keyed there
    let got = t.ok("set_parent", args, kw().nodes(hand_scene()).x("timeline", timeline));
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([row(&got, 40).k("pos"), row(&got, 40).k("rot")]), [[51, 65, 13], [10, 20, 30]]);
    same!(json!([r.k("position"), r.k("rotation"), row(&got, 40).get("keys")]), [[1, -5, 10], [10, 20, 30], null]);
    // in place at another frame than 0: put back where it is there (Daz Studio goes by time 0), and still not keyed
    let got = t.ok("set_parent", json!({"node": "Sword", "parent": "Genesis9/r_hand"}),
                   kw().nodes(hand_scene()).x("timeline", json!({"time": 1120})));
    same!(got.k("parentCalls"), [["add", "r_hand", "Sword", true], ["place", "Sword"]]);
    same!(json!([row(&got, 40).k("pos"), row(&got, 40).get("keys")]), [[100, 0, 0], null]);
    // only one of the two given: the other stays as it is
    let got = t.ok("set_parent", json!({"node": "Knife", "parent": "Sword", "rotation": [0, 90, 0]}), kw().nodes(hand_scene()));
    same!(json!([row(&got, 31).k("path"), row(&got, 31).k("pos"), row(&got, 31).k("rot")]),
          ["Sword/Knife", [55, 90, 3], [0, 90, 0]]);
    same!(parse(got.k("out").k("content").i(0).k("text")).k("parent_before"), "Genesis9/hip/r_hand");
    // from one parent to another: taken off the first, since Daz Studio does not keep its place on the way over
    same!(got.k("parentCalls"), [["remove", "r_hand", "Knife", true], ["add", "Sword", "Knife", true]]);
    let got = t.ok("set_parent", json!({"node": "Knife", "parent": "Genesis9/r_hand"}), kw().nodes(hand_scene())); // the same one
    same!(got.k("parentCalls"), [["add", "r_hand", "Knife", true]]);

    // without parent it is taken off; an animated node goes over as it is
    let got = t.ok("set_parent", json!({"node": "Knife"}), kw().nodes(hand_scene()));
    same!(json!([got.k("parentCalls"), row(&got, 31).k("path")]), [[["remove", "r_hand", "Knife", true]], "Knife"]);
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.get("parent"), r.k("parent_before"), r.k("parent_before_id"), r.get("position")]),
          [null, "Genesis9/hip/r_hand", 12, null]);
    t.ok("set_parent", json!({"node": "Ball", "parent": "Genesis9/r_hand"}), kw().nodes(hand_scene()));

    // refused before anything changes
    for (args, words) in [
            (json!({"node": "Genesis9/r_hand", "parent": "Sword"}), "is a bone"),
            (json!({"node": "Shirt", "parent": "Sword"}), "is fitted to Genesis9"),
            (json!({"node": "Sword"}), "has no parent"),
            (json!({"node": "Knife", "position": [0, 0, 0]}), "relative to a parent"),
            (json!({"node": "Sword", "parent": "Sword"}), "itself or a part of it"),
            (json!({"node": "Sword", "parent": "Tassel"}), "itself or a part of it"),
            (json!({"node": "Genesis9", "parent": "Genesis9/r_hand"}), "itself or a part of it"),
            (json!({"node": "Sword", "parent": "Genesis9/r_hand", "position": [0, 1]}), "position must be [x, y, z]"),
            (json!({"node": "Ball", "parent": "Genesis9/r_hand", "position": [0, 0, 0]}), "is animated (XTranslate)"),
            (json!({"node": "Pinned", "parent": "Genesis9/r_hand", "rotation": [0, 0, 0]}), "YRotate is locked")] {
        let got = t.run_tool("set_parent", args.clone(), kw().nodes(hand_scene()));
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"), args);
        same_msg!(args; json!([got.k("parentCalls"), got.k("undo")]), [[], []]);
    }
    t.ok("set_parent", json!({"node": "Pinned", "parent": "Genesis9/r_hand", "position": [0, 0, 0]}), kw().nodes(hand_scene()));
    // Daz Studio does not do it: the undo step is cancelled
    let got = t.run_tool("set_parent", json!({"node": "Sword", "parent": "Stone"}), kw().nodes(hand_scene()));
    same!(json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", ["hold", "cancel"]]);
    is_in!("did not change the parent of Sword (error 1)", got.k("out").k("error").k("message"));
    // it does, but the node does not stay or get where it should: cancelled too, with the channels that are why
    for (args, words) in [
            (json!({"node": "Nailed", "parent": "Genesis9/r_hand"}), "belongs: XTranslate is locked, YRotate is locked; nothing"),
            (json!({"node": "Short", "parent": "Genesis9/r_hand", "position": [0, 0, 0]}), "belongs: XTranslate is at its limit")] {
        let got = t.run_tool("set_parent", args.clone(), kw().nodes(hand_scene()));
        same_msg!(args; json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", ["hold", "cancel"]]);
        is_in!(words, got.k("out").k("error").k("message"), args);
    }
    t.ok("set_parent", json!({"node": "Grown", "parent": "Genesis9/r_hand"}), kw().nodes(hand_scene())); // a rounding
}

/// A figure with a bent arm, pose controls and things that are not its pose, wearing a shirt; nothing selected.
fn posed_scene() -> Value {
    let arm = bone("l_upperarm", vec![], json!({"id": 12, "rot": [0, 0, -45.5]}));
    let head = bone("head", vec![bone("lowerjaw", vec![], json!({"id": 14, "rot": [12, 0, 0]}))], json!({"id": 13}));
    let control = |name: &str, path: &str, value: f64, more: Value| {
        dial(name, name, path, json!(value), dict(&json!({"type": "Modifier/Pose"}), more))
    };
    json!([
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure",
         "props": [{"name": "XTranslate", "value": 30, "type": "Modifier/Pose", "path": "/General/Transforms/Translation"},
                   {"name": "Bend Far", "value": 9, "min": -1, "max": 1, "clamped": true, "type": "Modifier/Pose",
                    "path": "/Pose Controls/Arms"},
                   {"name": "Bend Both", "value": 0.25, "type": "Modifier/Pose", "path": "/Pose Controls/Arms"},
                   {"name": "Bend Alias", "value": 0.25, "type": "Modifier/Pose", "path": "/Pose Controls/Arms", "alias": true},
                   {"name": "Visible", "cls": "DzBoolProperty", "value": 1, "def": 1}],
         "object": {"modifiers": [
             control("body_ctrl_Hunch", "/Pose Controls/Torso", 0.5, json!({"raw": 0.2})),
             control("facs_JawOpen", "/Pose Controls/Head", 0.0, json!({"hidden": true})),
             control("body_ctrl_HeadTurn", "/Pose Controls/Neck", 0.1, NO),
             control("powerpose_ctrl_BrowUp-Down", "/Hidden/PowerPose", 0.3, NO),
             control("facs_cs_NeckTense", "/Pose Controls/Neck", 0.4, NO),
             control("smile", "/Actor/Head/Expressions/Happy", 0.6, NO),
             control("facs_cbs", "/Hidden/FACS", 0.7, NO),
             dial("body_bs_Tall", "Tall", "/Actor/Body", json!(1), json!({"type": "Modifier/Shape"})),
             dial("plain", "Plain", "/General", json!(1), NO)]},
         "children": [bone("hip", vec![arm, head], json!({"id": 11, "pos": [0, -5, 0]})),
                      {"name": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9", "object": {},
                       "children": [bone("hip", vec![], json!({"id": 21}))]}]},
        {"name": "Sword", "id": 40, "object": {}},
    ])
}

#[test]
fn test_save_pose() {
    let Some(t) = dsa() else { return };
    // rule D21: the bones' and pose controls' own values, zeros too, at the current time, as Daz Studio's own presets hold
    // them (beyond the limits: the limit, which is what shows); not where the figure stands, shapes, hidden workings or
    // aliases (a control would be set twice)
    let tmp = t.folder();
    let (lib, out) = (format!("{tmp}/lib"), format!("{tmp}/out"));
    for d in [&lib, &out] {
        mkdir(d);
    }
    let base = json!({"nodes": posed_scene(), "content": {"dirs": [lib], "loads": {}}});
    let r = t.text("save_pose", json!({"file": "Leaning on", "figure": "Genesis9"}), kw().with(&base));
    let file = format!("{lib}/Presets/Poses/Leaning on.duf");
    same!(json!([r.k("file"), r.k("figure"), r.k("figure_label"), r.k("figure_id"), r.k("channels"), r.k("pose_controls"),
                 r.get("overwritten"), r.get("note"), r.get("expression_channels_left_out")]),
          [file, "Genesis9", "Genesis 9", 10, 32, 8, false, null, null]);
    let preset = parse(&json!(fs::read_to_string(&file).expect("the preset")));
    same!(json!([preset.k("asset_info").k("id"), preset.k("asset_info").k("type")]),
          ["/Presets/Poses/Leaning%20on.duf", "preset_pose"]);
    let mut want: Vec<Value> = Vec::new();
    for (bone, channel, values) in [("hip", "translation", [0.0, -5.0, 0.0]), ("hip", "rotation", [0.0; 3]),
                                    ("l_upperarm", "translation", [0.0; 3]), ("l_upperarm", "rotation", [0.0, 0.0, -45.5]),
                                    ("head", "translation", [0.0; 3]), ("head", "rotation", [0.0; 3]),
                                    ("lowerjaw", "translation", [0.0; 3]), ("lowerjaw", "rotation", [12.0, 0.0, 0.0])] {
        for (axis, value) in ["x", "y", "z"].iter().zip(values) {
            want.push(json!({"url": format!("name://@selection/{bone}:?{channel}/{axis}/value"), "keys": [[0, value]]}));
        }
    }
    for (name, value) in [("Bend%20Far", 1.0), ("Bend%20Both", 0.25), ("body_ctrl_Hunch", 0.2), ("facs_JawOpen", 0.0),
                          ("body_ctrl_HeadTurn", 0.1), ("powerpose_ctrl_BrowUp-Down", 0.3), ("facs_cs_NeckTense", 0.4),
                          ("smile", 0.6)] {
        want.push(json!({"url": format!("name://@selection#{name}:?value/value"), "keys": [[0, value]]}));
    }
    same!(preset.k("scene").k("animations"), want);
    same!(listdir(&format!("{lib}/Presets/Poses")), ["Leaning on.duf"]); // no draft left

    // without the expression: what is below the head, the face's controls (Genesis 9 has some in the neck's group) and
    // expressions stay out, the turn of the head and the neck stay in; the result counts what is left out
    let r = t.text("save_pose", json!({"file": format!("{out}/calm #1.duf"), "expression": false}), kw().with(&base));
    same!(json!([r.k("channels"), r.k("pose_controls"), r.k("expression_channels_left_out")]), [22, 4, 10]);
    let calm = parse(&json!(fs::read_to_string(format!("{out}/calm #1.duf")).expect("the preset")));
    let urls: Vec<String> = arr(calm.k("scene").k("animations")).iter().map(|a| a.k("url").as_str().unwrap().to_string()).collect();
    assert!(urls.iter().any(|u| u.contains("/head:?rotation")) && urls.iter().any(|u| u.contains("#body_ctrl_HeadTurn")), "{urls:?}");
    assert!(!urls.iter().any(|u| ["lowerjaw", "facs_", "smile", "powerpose"].iter().any(|w| u.contains(w))), "{urls:?}");
    same!(calm.k("asset_info").k("id"), "/calm%20%231.duf"); // a # would start a part of the file

    // the figure: the selected one, a bone or something it wears standing for it, or the only one there is
    let pick = |name: &str| {
        let mut nodes = posed_scene();
        match name {
            "Sword" => nodes[1]["selected"] = json!(true),
            "Shirt" => nodes[0]["children"][1]["selected"] = json!(true),
            "hip" => nodes[0]["children"][0]["selected"] = json!(true),
            _ => {} // nothing selected
        }
        kw().with(&dict(&base, json!({"nodes": nodes})))
    };
    for name in ["Shirt", "hip", "", "Sword"] { // a prop is no figure: the only one there is
        same_msg!(name; t.text("save_pose", json!({"file": format!("{out}/{name}1.duf")}), pick(name)).k("figure"), "Genesis9");
    }
    // outside the content directories: saved, and said
    let r = t.text("save_pose", json!({"file": format!("{out}/far.duf")}), kw().with(&base));
    is_in!("load_content cannot load it", r.k("note"));

    // a name alone goes to the first content directory that is there; its folder is made only when it is written
    let mut away = base.clone();
    away["content"]["dirs"] = json!([format!("{tmp}/unplugged"), out]);
    let r = t.text("save_pose", json!({"file": "far"}), kw().with(&away));
    same!(json!([r.k("file"), PathBuf::from(format!("{tmp}/unplugged")).exists()]), [format!("{out}/Presets/Poses/far.duf"), false]);

    // over a file: a preview first (S16), and the old one stays until the new one is whole
    fs::write(&file, "old").unwrap();
    let preview = t.text("save_pose", json!({"file": "Leaning on.duf"}), kw().with(&base));
    same!(json!([preview.k("tool"), preview.k("needs_confirmation"), pluck(preview.k("will_overwrite"), "file")]),
          ["save_pose", true, [file]]);
    same!(json!([preview.k("figure"), preview.k("figure_label"), preview.k("figure_id")]), ["Genesis9", "Genesis 9", 10]);
    let sure = json!({"file": "Leaning on.duf", "_confirmed": preview.k("fingerprint")});
    // another scene with a figure of that number, or another figure of that name: not what was agreed to
    let mut other = posed_scene();
    other[0]["id"] = json!(11);
    for scene in [json!({"scene": {"nodes": posed_scene(), "file": "D:/other.duf"}}), json!({"nodes": other})] {
        let e = t.error("save_pose", sure.clone(), kw().with(&dict(&base, scene)));
        is_in!("changed since the preview", e.k("message"));
    }
    // one that another program holds, or that cannot be put in its place: the old one stays, and nothing beside it
    for (key, value, words) in [("held", json!([file]), "is open in another program; the old file is still there"),
                                ("noRename", json!(["Leaning on.duf.tmp"]), "cannot rename the new file")] {
        let e = t.error("save_pose", sure.clone(), kw().with(&base).x(key, value));
        is_in!(words, e.k("message"));
        same!(json!([fs::read_to_string(&file).unwrap(), listdir(&format!("{lib}/Presets/Poses"))]), ["old", ["Leaning on.duf"]]);
    }
    let e = t.error("save_pose", sure.clone(), kw().with(&base).x("diskFull", json!(true)));
    same!(e.k("code"), "failed");
    is_in!("the old file is still there", e.k("message"));
    same!(json!([fs::read_to_string(&file).unwrap(), listdir(&format!("{lib}/Presets/Poses"))]), ["old", ["Leaning on.duf"]]);
    // drafts and set-aside files of anybody else's stay; the picture beside it is the user's too, and is told
    for name in ["Leaning on.duf.tmp", "Leaning on.duf.old", "Leaning on.duf.png"] {
        fs::write(format!("{lib}/Presets/Poses/{name}"), "mine").unwrap();
    }
    let r = t.text("save_pose", sure.clone(), kw().with(&base));
    same!(json!([r.k("overwritten"), r.k("channels")]), [true, 32]);
    is_in!("still shows the old pose", r.k("note"));
    same!(listdir(&format!("{lib}/Presets/Poses")), ["Leaning on.duf", "Leaning on.duf.old", "Leaning on.duf.png", "Leaning on.duf.tmp"]);
    for name in ["Leaning on.duf.tmp", "Leaning on.duf.old", "Leaning on.duf.png"] {
        same!(fs::read_to_string(format!("{lib}/Presets/Poses/{name}")).unwrap(), "mine");
    }
    assert!(fs::read_to_string(&file).unwrap().len() > 1000);
    let e = t.error("save_pose", sure, kw().with(&base));
    is_in!("changed since the preview", e.k("message"));
    // a read-only one is refused before anybody is asked
    let marked = |on: bool| {
        let mut p = fs::metadata(&file).unwrap().permissions();
        p.set_readonly(on);
        fs::set_permissions(&file, p).unwrap();
    };
    marked(true);
    let e = t.error("save_pose", json!({"file": "Leaning on.duf"}), kw().with(&base));
    marked(false);
    is_in!("is read-only: nothing was written", e.k("message"));

    // refused, nothing written
    let two = |selected: bool| {
        let mut nodes = posed_scene();
        nodes[1]["selected"] = json!(selected);
        nodes.as_array_mut().unwrap().push(json!({"name": "Genesis9", "id": 80, "cls": "DzFigure", "object": {}}));
        kw().with(&dict(&base, json!({"nodes": nodes})))
    };
    let both = "2 figures and none selected: give figure, one of Genesis9 (#10), Genesis9 (#80)";
    for (args, words, case) in [
            (json!({"file": "x", "figure": "Sword"}), "Sword is not a figure", kw().with(&base)),
            (json!({"file": "x"}), both, two(false)),
            (json!({"file": "x"}), both, two(true)),
            (json!({"file": " .duf"}), "is not a file name", kw().with(&base)),
            (json!({"file": "x"}), "no figure in the scene", kw().with(&dict(&base, json!({"nodes": []})))),
            (json!({"file": "a?b"}), "is not a file name", kw().with(&base)),
            (json!({"file": format!("{out}/x.txt")}), "file must end in .duf", kw().with(&base)),
            (json!({"file": format!("{out}/missing/x.duf")}), "does not exist", kw().with(&base)),
            (json!({"file": "../x.duf"}), "absolute path", kw().with(&base)),
            (json!({"file": "x"}), "no content directory mapped", kw().nodes(posed_scene()))] {
        let e = t.error("save_pose", args.clone(), case);
        same_msg!(args; e.k("code"), "invalid_arguments");
        is_in!(words, e.k("message"), args);
    }
    let left: BTreeSet<String> = listdir(&out).into_iter().collect();
    same!(left, ["1.duf", "Presets", "Shirt1.duf", "Sword1.duf", "calm #1.duf", "far.duf", "hip1.duf"]);
}

impl Dsa {
    /// find_properties' result, with `rows`: its results (grouped by node, rule S20) as one list, each row with
    /// its node.
    #[track_caller]
    fn find(&self, arguments: Value, nodes: Option<Value>) -> Value {
        let mut r = self.text("find_properties", arguments, kw().nodes(nodes.unwrap_or_else(morph_scene)));
        let results = r.get("results").cloned().unwrap_or_else(|| json!([]));
        let mut rows = Vec::new();
        for g in arr(&results) {
            for row in arr(g.k("properties")) {
                rows.push(dict(row, json!({"node": g.k("node")})));
            }
        }
        r["rows"] = Value::Array(rows);
        r
    }

    #[track_caller]
    fn surface(&self, arguments: Value, nodes: Option<Value>, kw: Kw) -> Value {
        self.run_tool("set_surface", arguments, kw.nodes(nodes.unwrap_or_else(surface_scene)))
    }
}

#[test]
fn test_find_properties() {
    let Some(t) = dsa() else { return };
    // rule D18: every word in the label, name or group path; a morph dial ("Value") by its modifier's name; by
    // default every figure with what is parented or fitted to it, bones and other nodes left out
    let r = t.find(json!({"query": "smile"}), None);
    same!(json!([r.k("found"), r.k("searched"), r["truncated"]]), [3, 3, null]); // Genesis9, its hat, the shirt
    // rule S20: the rows of one node together, under it
    same!(map(r.k("results"), |g| json!([g.k("node"), arr(g.k("properties")).len()])), [["Genesis9", 2], ["Genesis9/Shirt", 1]]);
    not_in!("node", r.k("results").i(0).k("properties").i(0));
    same!(map(r.k("rows"), |x| json!([x.k("node"), x.k("property"), x.k("label")])),
          [["Genesis9", "body_bs_Smile/Value", "Smile"], ["Genesis9", "body_bs_SmileOpen/Value", "Smile Open"],
           ["Genesis9/Shirt", "body_bs_Smile/Value", "Smile"]]);
    let first = r.k("rows").i(0);
    same!(json!([first.k("group"), first.k("value"), first.k("default"), first.k("min"), first.k("max")]),
          [EXPRESSIONS, 0.5, 0, 0, 1]);
    not_in!("type", first); // float goes without saying (rule S20)
    not_in!("min", r.k("rows").i(1)); // limits only when they apply
    not_in!("hidden", first);
    not_in!("note", r);
    // hidden ones on request; the same label on several properties: all listed, never one guessed
    let r = t.find(json!({"query": "smile", "include_hidden": true}), None);
    let smiles = map(&filter(r.k("rows"), |x| x.k("label") == "Smile"), |x| json!([x.k("node"), x.k("property")]));
    same!(smiles, [["Genesis9", "body_bs_Smile/Value"], ["Genesis9", "head_bs_Smile_HD/Value"],
                   ["Genesis9/Shirt", "body_bs_Smile/Value"]]);
    assert!(truthy(r.k("rows").i(2).k("hidden")));
    // words across label and group; a label in Chinese found by its modifier's name; an own property by name
    let r = t.find(json!({"query": "Expressions OPEN"}), None);
    same!(pluck(r.k("rows"), "property"), ["body_bs_SmileOpen/Value"]);
    let r = t.find(json!({"query": "hunch"}), None);
    same!(map(r.k("rows"), |x| json!([x.k("property"), x.k("label")])), [["body_ctrl_Hunch/Value", "\u{9a7c}\u{80cc}"]]);
    let r = t.find(json!({"query": "x translation"}), None);
    same!(map(r.k("rows"), |x| json!([x.k("property"), x.k("value")])), [["XTranslate", 12.5]]);
    let r = t.find(json!({"query": "brim"}), None); // a prop parented to a bone of the figure
    same!(map(r.k("rows"), |x| json!([x.k("node"), x.k("property")])), [["Genesis9/hip/head/Hat", "Brim/Value"]]);
    same!(t.find(json!({"query": "note"}), None).k("found"), 0); // numbers only
    // only_changed: not at the default (the property's own value, D3)
    let r = t.find(json!({"query": "smile", "only_changed": true}), None);
    same!(map(r.k("rows"), |x| json!([x.k("node"), x.k("property")])), [["Genesis9", "body_bs_Smile/Value"]]);
    // max_results: the total found, and that the list was cut
    let r = t.find(json!({"query": "smile", "max_results": 1}), None);
    same!(json!([r.k("found"), arr(r.k("rows")).len(), r.k("truncated")]), [3, 1, true]);
    is_in!("showing 1 of 3", r.k("note"));
    // node: that node only, bones and other nodes too
    let r = t.find(json!({"query": "smile", "node": "Chair"}), None);
    same!(json!([r.k("searched"), map(r.k("rows"), |x| json!([x.k("node"), x.k("property")]))]),
          [1, [["Chair", "body_bs_Smile/Value"]]]);
    let r = t.find(json!({"query": "bend", "node": "Genesis9/hip"}), None);
    same!(map(r.k("rows"), |x| json!([x.k("node"), x.k("property"), x.k("min"), x.k("max")])),
          [["Genesis9/hip", "XRotate", -45, 45]]);
    let r = t.find(json!({"query": "zzz"}), None);
    same!(json!([r.k("found"), r.k("rows")]), [0, []]);
    not_in!("results", r); // an empty list is left out (rule S20)
    is_in!("include_hidden", r.k("note"));
    for (args, words) in [(json!({"query": "  "}), "no words"), (json!({"query": "smile", "node": "Nope"}), "no node")] {
        let e = t.error("find_properties", args, kw().nodes(morph_scene()));
        same!(e.k("code"), "invalid_arguments");
        is_in!(words, e.k("message"));
    }
    // two figures with one path (two roots of one name): given by id, as D3 takes it
    let twins = json!([
        {"name": "Genesis9", "id": 10, "cls": "DzFigure", "object": {"modifiers": [dial("body_bs_Smile", "Smile", "", json!(0), NO)]}},
        {"name": "Genesis9", "id": 90, "cls": "DzFigure", "object": {"modifiers": [dial("body_bs_Smile", "Smile", "", json!(0), NO)]}}]);
    let r = t.find(json!({"query": "smile"}), Some(twins));
    same!(pluck(r.k("rows"), "node"), ["#10", "#90"]);
    // reading only
    let got = t.ok("find_properties", json!({"query": "smile"}), kw().nodes(morph_scene()));
    same!(got.k("undo"), []);
}

#[test]
fn test_property_address() {
    let Some(t) = dsa() else { return };
    // rules D8, D17 and D18: what find_properties gives goes back into set_properties and set_keyframes; the old
    // ways of naming a property keep working; an exact name wins over an address; a name or label several
    // properties have is refused, never guessed
    let r = t.find(json!({"query": "smile open"}), None);
    let found = r.k("rows").i(0);
    let got = t.ok("set_properties", json!({"changes": [{"node": found.k("node"), "property": found.k("property"), "value": 0.8},
                                                        {"node": "Genesis9", "property": "body_ctrl_Hunch/Value", "value": 1}]}),
                   kw().nodes(morph_scene()));
    let rows = parse(got.k("out").k("content").i(0).k("text")).k("changed").clone();
    same!(map(&rows, |x| json!([x.k("property"), x.k("before"), x.k("after")])),
          [["body_bs_SmileOpen/Value", 0, 0.8], ["body_ctrl_Hunch/Value", 0.2, 1]]);
    let mods = got.k("state").i(0).k("mods");
    same!(json!([mods.k("body_bs_SmileOpen/Value"), mods.k("body_ctrl_Hunch/Value"), mods.k("body_bs_Smile/Value"),
                 mods.k("head_bs_Smile_HD/Value")]), [0.8, 1, 0.5, 0]);
    let state = by(got.k("state"), "path");
    let shirt = state.k("Genesis9/Shirt");
    same!(shirt.k("mods").k("body_bs_Smile/Value"), 0); // another node's dial of the same name
    // the old forms: a name, a name ignoring case, a unique label
    let got = t.ok("set_properties", json!({"changes": [{"node": "Genesis9", "property": "xtranslate", "value": 1},
                                                        {"node": "Genesis9", "property": "Smile Open", "value": 0.3}]}),
                   kw().nodes(morph_scene()));
    same!(json!([got.k("state").i(0).k("props").k("XTranslate"), got.k("state").i(0).k("mods").k("body_bs_SmileOpen/Value")]),
          [1, 0.3]);
    // an exact name wins over the same text as an address
    let mut named = morph_scene();
    named[0]["props"].as_array_mut().expect("Genesis9's props").push(json!({"name": "body_bs_SmileOpen/Value", "value": 0, "max": 9}));
    let got = t.ok("set_properties", json!({"changes": [{"node": "Genesis9", "property": "body_bs_SmileOpen/Value",
                                                         "value": 2}]}), kw().nodes(named));
    same!(json!([got.k("state").i(0).k("props").k("body_bs_SmileOpen/Value"),
                 got.k("state").i(0).k("mods").k("body_bs_SmileOpen/Value")]), [2, 0]);
    // "Value" alone, or a label two dials share: refused with how to name one
    for (spec, words) in [("Value", concat!("4 properties of Genesis9 match \"Value\": name a modifier's as <modifier>/<name>, ",
                                            "e.g. \"body_bs_Smile/Value\"")),
                          ("Smile", "2 properties of Genesis9 match \"Smile\""),
                          ("smil", concat!("names that contain it: Note, body_bs_Smile/Value, body_bs_SmileOpen/Value, ",
                                           "head_bs_Smile_HD/Value")), // by address or label
                          ("body_bs_Smile/value", "no property")] {
        let got = t.run_tool("set_properties", json!({"changes": [{"node": "Genesis9", "property": spec, "value": 1}]}),
                             kw().nodes(morph_scene()));
        same_msg!(spec; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same_msg!(spec; got.k("undo"), []);
    }
    // set_keyframes: two dials both named "Value" are two properties; the same address twice is one
    let dials = json!([{"node": "Genesis9", "property": "body_bs_Smile/Value", "frames": [10], "values": [1]},
                       {"node": "Genesis9", "property": "body_bs_SmileOpen/Value", "frames": [10], "values": [0.5]}]);
    let got = t.ok("set_keyframes", json!({"keys": dials}), kw().nodes(morph_scene()));
    let out = parse(got.k("out").k("content").i(0).k("text"));
    same!(pluck(out.k("keys"), "property"), ["body_bs_Smile/Value", "body_bs_SmileOpen/Value"]);
    let keys = got.k("state").i(0).k("keys");
    same!(json!([keys.k("body_bs_Smile/Value"), keys.k("body_bs_SmileOpen/Value")]),
          [[[0, 0.5, 2], [1600, 1, 2]], [[0, 0, 2], [1600, 0.5, 2]]]);
    let e = t.error("set_keyframes", json!({"keys": [dials.i(0), dict(dials.i(0), json!({"frames": [20]}))]}),
                    kw().nodes(morph_scene()));
    is_in!("keys[1]: the same property as keys[0]", e.k("message"));
}

#[test]
fn test_set_surface_lists() {
    let Some(t) = dsa() else { return };
    // rule D19: without properties, the surfaces (by getName(); labels may be translated) with their shown
    // properties, values (colours linear 0-1) and maps; nothing changes and there is no undo step
    let got = t.surface(json!({"node": "Genesis9"}), None, kw());
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    same!(json!([got.k("undo"), got.k("maps")]), [[], []]);
    let r = parse(got.k("out").k("content").i(0).k("text"));
    let [body, head] = arr(r.k("surfaces")).as_slice() else { panic!("not two surfaces: {r}") };
    same!(json!([r.k("node"), body.k("name"), body.k("shader"), body.k("hidden"), head.k("name"), head.k("label")]),
          ["Genesis9", "Body", "Iray Uber", 1, "Head", "\u{5934}"]);
    not_in!("label", body);
    same!(body.k("properties"), [
        {"name": "Diffuse Color", "label": "Base Color", "value": [0.5, 0.4, 0.3], "map": "C:/tex/body.png"},
        {"name": "Glossy Roughness", "value": 0.5},
        {"name": "Base Mixing", "value": 0, "item": "PBR Metallicity/Roughness"},
        {"name": "Thin Walled", "value": false},
        {"name": "SubD Displacement Level", "value": 0},
        {"name": "Line Preview Color", "value": [1, 0, 0]},  // 8-bit, given linear
        {"name": "Normal Map", "value": 1},
        {"name": "Overlay", "image": true},
        {"name": "Fixed", "value": 0, "locked": true}]); // the hidden colour and the text are not listed
    same!(head.k("properties").i(0).k("label"), "\u{57fa}\u{672c}\u{989c}\u{8272}");
    not_in!("note", r);
    let r = parse(t.surface(json!({"node": "Genesis9", "surfaces": ["Head"]}), None, kw()).k("out").k("content").i(0).k("text"));
    same!(pluck(r.k("surfaces"), "name"), ["Head"]);
    // a listing larger than the room for it: the first surface whole, the rest counted
    let props: Vec<Value> = (0..600).map(|i| json!({"name": format!("Property number {i}"), "value": 0.25})).collect();
    let surfaces: Vec<Value> = ["A", "B", "C"].iter().map(|s| json!({"name": s, "props": props})).collect();
    let many = json!([{"name": "Genesis9", "id": 10, "cls": "DzFigure", "object": {"surfaces": surfaces}}]);
    let r = parse(t.surface(json!({"node": "Genesis9"}), Some(many), kw()).k("out").k("content").i(0).k("text"));
    same!(map(r.k("surfaces"), |s| json!([s.get("properties").map_or(0, |p| arr(p).len()), s["properties_total"]])),
          [[600, null], [0, 600], [0, 600]]);
    is_in!("2 surfaces give only properties_total", r.k("note"));
    for (args, words) in [(json!({"node": "Cube"}), "Cube has no surfaces"),
                          (json!({"node": "Genesis9", "surfaces": ["Body", "Nope"]}),
                           concat!("no surface \"Nope\" on Genesis9; its ", "surfaces: Body, Head"))] {
        let got = t.surface(args.clone(), None, kw());
        same_msg!(args; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
    }
}

#[test]
fn test_set_surface_changes() {
    let Some(t) = dsa() else { return };
    // rules D6 and D19: values by type (limits as D8, colours linear 0-1 also on 8-bit ones), maps from files
    // that exist, on the given surfaces or all, as one undo step; before and after per surface and property
    let png = format!("{}/skin normal.png", t.folder());
    touch(&png);
    let properties = json!({"Glossy Roughness": 1.5, "Diffuse Color": [1, 0, 0], "Thin Walled": true, "Base Mixing": 2,
                            "SubD Displacement Level": 2, "Line Preview Color": [0.5, 0.5, 0.5],
                            "Normal Map": {"map": png.replace('/', "\\")}, "Overlay": {"map": png}});
    let got = t.surface(json!({"node": "Genesis9", "surfaces": ["Body"], "properties": properties}), None, kw());
    assert!(truthy(got.k("out").k("ok")), "{}", got.k("out"));
    same!(got.k("undo"), ["hold", "Ropeway set_surface"]);
    let r = parse(got.k("out").k("content").i(0).k("text"));
    same!(json!([r.k("node"), r.k("undo")]), ["Genesis9", "Ropeway set_surface"]);
    let rows = by(r.k("changed"), "property");
    // was assertEqual({x["surface"] for x in r["changed"]}, {"Body"}): a set, sorted here
    let surfaces: BTreeSet<&str> = arr(r.k("changed")).iter().map(|x| st(x.k("surface"))).collect();
    same!(surfaces, ["Body"]);
    let gr = rows.k("Glossy Roughness");
    same!(json!([gr.k("before"), gr.k("after"), gr.k("requested"), gr.k("min"), gr.k("max")]), [0.5, 1, 1.5, 0, 1]);
    same!(Value::Array(["Diffuse Color", "Thin Walled", "Base Mixing", "SubD Displacement Level"]
                           .iter()
                           .map(|k| json!([rows.k(k).k("before"), rows.k(k).k("after")]))
                           .collect()),
          [[[0.5, 0.4, 0.3], [1, 0, 0]], [false, true], [0, 2], [0, 2]]);
    // Daz Studio's own conversion, gamma 2.2: linear 0.5 is 186 (the sRGB curve would give 188), read as 0.4995
    same!(rows.k("Line Preview Color").k("after"), vec![0.4995; 3]);
    same!(json!([rows.k("Normal Map").k("map_before"), rows.k("Normal Map").k("map_after")]), [null, png]);
    same!(json!([rows.k("Overlay").k("map_before"), rows.k("Overlay").k("map_after")]), [null, png]);
    not_in!("keyed_frame", rows.k("Glossy Roughness"));
    let body = got.k("state").i(0).k("surfaces").k("Body");
    same!(json!([body.k("Diffuse Color").k("value"), body.k("Glossy Roughness").k("value"), body.k("Thin Walled"),
                 body.k("Base Mixing"), body.k("Line Preview Color"), body.k("Normal Map").k("map")]),
          [[1, 0, 0], 1, 1, 2, [186, 186, 186], png]);
    same!(got.k("state").i(0).k("surfaces").k("Head").k("Glossy Roughness"), 0.6); // not given: unchanged
    same!(got.k("maps"), [{"property": "Normal Map", "file": png}, {"property": "Overlay", "file": png}]);
    // default: every surface; a map removed with null
    let got = t.surface(json!({"node": "Genesis9", "properties": {"Glossy Roughness": 0.2}}), None, kw());
    let rows = parse(got.k("out").k("content").i(0).k("text")).k("changed").clone();
    same!(map(&rows, |x| json!([x.k("surface"), x.k("before"), x.k("after")])), [["Body", 0.5, 0.2], ["Head", 0.6, 0.2]]);
    let got = t.surface(json!({"node": "Genesis9", "surfaces": ["Body"], "properties": {"Diffuse Color": {"map": null}}}),
                        None, kw());
    let row = parse(got.k("out").k("content").i(0).k("text")).k("changed").i(0).clone();
    same!(json!([row.k("map_before"), row.k("map_after")]), ["C:/tex/body.png", null]);
    same!(got.k("state").i(0).k("surfaces").k("Body").k("Diffuse Color").k("map"), null);
    // at a frame other than 0 Daz Studio keys the current frame, as D8 says
    let got = t.surface(json!({"node": "Genesis9", "surfaces": ["Body"], "properties": {"Glossy Roughness": 0.3}}),
                        None, kw().x("timeline", json!({"time": 480})));
    same!(parse(got.k("out").k("content").i(0).k("text")).k("changed").i(0).k("keyed_frame"), 3);
}

#[test]
fn test_set_surface_refusals() {
    let Some(t) = dsa() else { return };
    // rule D19: everything is checked before anything changes; a map file that does not exist is refused before
    // setMap is called (Daz Studio would show a modal message)
    let tmp = t.folder();
    let png = format!("{tmp}/a.png");
    for f in [png.clone(), format!("{tmp}/notes.txt")] {
        touch(&f);
    }
    mkdir(&format!("{tmp}/dir.png"));
    let before = t.surface(json!({"node": "Genesis9"}), None, kw()).k("state").i(0).k("surfaces").clone();
    let bad = [(json!({"Nope": 1}), "no property \"Nope\" on surface Body; set_surface without properties lists them"),
               (json!({"glossy": 1}), "names that contain it: Glossy Roughness, Glossy Color"),
               (json!({"Diffuse Color": [1, 0]}), "Body/Diffuse Color: takes a colour [r, g, b], each 0 to 1"),
               (json!({"Diffuse Color": [255, 0, 0]}), "each 0 to 1"),
               (json!({"Thin Walled": 1}), "Body/Thin Walled: takes true or false"),
               (json!({"Base Mixing": 3}), "takes an item index: 0 PBR Metallicity/Roughness, 1 PBR Specular/Glossiness"),
               (json!({"SubD Displacement Level": 2.5}), "takes a whole number"),
               (json!({"Normal Map": "1"}), "the value must be a number"),
               (json!({"Overlay": 1}), "Body/Overlay: an image property"),
               (json!({"Thin Walled": {"map": png}}), "Body/Thin Walled: takes no map"),
               (json!({"Normal Map": {"map": png, "gamma": 1}}), "an object value is {\"map\""),
               (json!({"Normal Map": {"map": 5}}), "map takes an absolute image path, or null"),
               (json!({"Normal Map": {"map": "a.png"}}), "absolute path"),
               (json!({"Normal Map": {"map": format!("{tmp}/../a.png")}}), "'..'"),
               (json!({"Normal Map": {"map": format!("{tmp}/notes.txt")}}), "must be an image file"),
               (json!({"Normal Map": {"map": format!("{tmp}/missing.png")}}), "no file"),
               (json!({"Normal Map": {"map": format!("{tmp}/dir.png")}}), "no file"),
               (json!({"Fixed": 1}), "Body/Fixed: locked"),
               (json!({"Tags": 1}), "a DzStringProperty, which set_surface cannot set")];
    for (props, words) in bad {
        let props = dict(&json!({"Glossy Roughness": 0.1}), props); // a good change first: it is not made either
        let got = t.surface(json!({"node": "Genesis9", "surfaces": ["Body"], "properties": props}), None, kw());
        same_msg!(props; got.k("out").k("error").k("code"), "invalid_arguments");
        is_in!(words, got.k("out").k("error").k("message"));
        same_msg!(props; json!([got.k("undo"), got.k("maps"), got.k("state").i(0).k("surfaces")]), [[], [], before]);
    }
    // every given surface must have every given property: Head has no Thin Walled
    let got = t.surface(json!({"node": "Genesis9", "properties": {"Glossy Roughness": 0.1, "Thin Walled": true}}), None, kw());
    is_in!("no property \"Thin Walled\" on surface Head", got.k("out").k("error").k("message"));
    same!(json!([got.k("undo"), got.k("state").i(0).k("surfaces")]), [[], before]);
    for args in [json!({"node": "Genesis9", "properties": {}}), json!({"node": "Genesis9", "properties": [1]})] {
        is_in!("properties takes 1 to 100", t.surface(args, None, kw()).k("out").k("error").k("message"));
    }
    // Daz Studio does not take a colour or a map: the step is cancelled, which takes back what it did
    for (prop, value) in [(json!({"name": "Tint", "cls": "DzFloatColorProperty", "fcolor": [0, 0, 0], "ignores": true}),
                           json!([1, 1, 1])),
                          (json!({"name": "Bump", "value": 0, "map": null, "refuses": true}), json!({"map": png}))] {
        let nodes = json!([{"name": "Box", "id": 1, "object": {"surfaces": [{"name": "Default", "props": [
            {"name": "Glossy Roughness", "value": 0.5}, prop]}]}}]);
        let mut properties = json!({"Glossy Roughness": 0.1});
        properties[st(prop.k("name"))] = value;
        let got = t.surface(json!({"node": "Box", "properties": properties}), Some(nodes), kw());
        same_msg!(prop; json!([got.k("out").k("error").k("code"), got.k("undo")]), ["failed", ["hold", "cancel"]]);
        is_in!(format!("Default/{}: Daz Studio did not take", st(prop.k("name"))), got.k("out").k("error").k("message"));
    }
}

// ---------------------------------------------------------------- CatalogTest (no Node needed)

/// What the server says about `arguments` before the request reaches Daz Studio (rule S9).
fn check_args(schema: &Value, arguments: Value) -> Vec<String> {
    catalog::check_arguments(schema, &arguments, "")
}

#[test]
fn test_daz_tools() {
    // rules D4, D5 and S9: the Daz tools, their limits, and which ones change the scene
    let tools = by(&Value::Array(catalog::tools("daz")), "name");
    let names: Vec<&String> = obj(&tools).keys().collect();
    same!(names[3..names.len() - 1], DAZ_TOOLS);
    same!(names[names.len() - 1], "wait_for_job"); // rule S17: the server's own, last
    not_in!("run_daz_script", pluck(&Value::Array(catalog::tools("blender")), "name"));
    let (changing_set, destructive_set) = (changing(), destructive());
    for (name, t) in obj(&tools) {
        let raw = name == "run_daz_script";
        let a = t.k("annotations");
        let idempotent = !raw
            && !["load_content", "create_node", "render_image", "export_to_blender", "load_from_blender", "send_to_blender"]
                .contains(&name.as_str())
            && !CONFIRMED.contains(&name.as_str());
        same_msg!(name; json!([a.k("readOnlyHint"), a.k("destructiveHint"), a.k("idempotentHint"), a.k("openWorldHint")]),
                  [!raw && !changing_set.contains(name.as_str()), destructive_set.contains(name.as_str()), idempotent, false]);
        // S16: the tools that overwrite or delete after a preview take a token and make Claude Code ask
        let confirm = CONFIRMED.contains(&name.as_str());
        same_msg!(name; json!([t.k("_confirm"), has(t.k("inputSchema").k("properties"), "confirm"), has(t, "_meta")]),
                  [confirm, confirm, confirm]);
    }
    same!(tools.k("set_environment").k("inputSchema").k("properties").k("mode").k("enum"), daz_env_modes());
    same!(tools.k("search_content").k("_runs"), "local");
    same!(tools.k("render_image").k("inputSchema").k("properties").k("max_seconds").k("maximum"), max_render_seconds());
    assert!(num(&max_render_seconds()) + 10.0 < num(tools.k("render_image").k("_timeout_s"))); // room for Iray to start
    // the size of the tool definitions has its budget in crates/ropeway/tests/tool_definitions.rs (was test_tool_definitions.py)
    let size = tools.k("capture_viewport").k("inputSchema").k("properties").k("max_size");
    same!(json!([size.k("minimum"), size.k("maximum"), size.k("default")]), [256, 1568, 1024]);
    is_in!("Allow AI Scripts", tools.k("run_daz_script").k("description"));
    let schema = tools.k("get_node_details").k("inputSchema");
    same!(check_args(schema, json!({"node": "Genesis9", "properties": "all", "max_properties": 5})), []);
    same!(check_args(schema, json!({"node": ""})), ["argument \"node\" must have at least 1 characters"]);
    same!(check_args(schema, json!({"node": "x".repeat(501)})), ["argument \"node\" must have at most 500 characters"]);
    same!(check_args(schema, json!({"node": "x", "properties": "some"})).len(), 1);
    same!(check_args(tools.k("capture_viewport").k("inputSchema"), json!({"max_size": 2000})),
          ["argument \"max_size\" must be at most 1568"]);
}

#[test]
fn test_nested_arguments() {
    // rule S10: lists and the objects in them are checked too, each problem named by where it is
    let tools = by(&Value::Array(catalog::tools("daz")), "name");
    let changes = tools.k("set_properties").k("inputSchema");
    let values: Vec<Value> = [json!(1), json!(0.5), json!(true), json!([1, 2, 3])]
        .iter()
        .map(|v| json!({"node": "N", "property": "X", "value": v}))
        .collect();
    same!(check_args(changes, json!({"changes": values})), []);
    same!(check_args(changes, json!({"changes": []})), ["argument \"changes\" must have at least 1 items"]);
    same!(check_args(changes, json!({"changes": [{"node": "N", "property": "X", "value": "1", "extra": 1},
                                                 {"node": ""}, 7]})),
          ["argument \"changes[0].value\" must be a number or boolean or array",
           "unknown argument \"changes[0].extra\"", "missing argument \"changes[1].property\"",
           "missing argument \"changes[1].value\"",
           "argument \"changes[1].node\" must have at least 1 characters",
           "argument \"changes[2]\" must be a object"]);
    let many = check_args(changes, json!({"changes": vec![json!({"node": 1}); 50]}));
    same!(many.len(), catalog::MAX_ERRORS);
    same!(check_args(changes, json!({"changes": vec![json!({"node": "N", "property": "X", "value": 1}); 101]})),
          ["argument \"changes\" must have at most 100 items"]);
    let create = tools.k("create_node").k("inputSchema");
    same!(check_args(create, json!({"kind": "camera", "position": [1, "a", 3], "rotation": [1, 2]})),
          ["argument \"position[1]\" must be a number", "argument \"rotation\" must have at least 3 items"]);
    same!(check_args(create, json!({"kind": "camera", "position": [1, true, 3]})),
          ["argument \"position[1]\" must be a number"]); // a boolean is not a number
    let frame = tools.k("frame_camera").k("inputSchema");
    same!(check_args(frame, json!({"nodes": ["a", ""]})), ["argument \"nodes[1]\" must have at least 1 characters"]);
    let search = tools.k("search_content").k("inputSchema");
    same!(check_args(search, json!({"query": "g9", "kind": "pose", "max_results": 5})), []);
    same!(check_args(search, json!({"query": "g9", "kind": "poses"})).len(), 1);
}

/// Python's `\w` on ASCII: a letter, a digit or `_`.
fn word(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

/// re.search(r"const QStringList &toolNames\(\)\s*\{(.*?)\n\}", source, re.S).group(1): the body up to the first
/// line that starts with "}".
fn tool_names_body(source: &str) -> Option<&str> {
    const HEAD: &str = "const QStringList &toolNames()";
    let mut from = 0;
    while let Some(at) = source[from..].find(HEAD) {
        let rest = source[from + at + HEAD.len()..].trim_start();
        if let Some(inner) = rest.strip_prefix('{')
            && let Some(end) = inner.find("\n}")
        {
            return Some(&inner[..end]);
        }
        from += at + 1;
    }
    None
}

/// re.search(r'kRawTool\[\] = "(\w+)"', source).group(1)
fn raw_tool_name(source: &str) -> Option<&str> {
    const HEAD: &str = "kRawTool[] = \"";
    let mut from = 0;
    while let Some(at) = source[from..].find(HEAD) {
        let start = from + at + HEAD.len();
        let len = source[start..].bytes().take_while(|b| word(*b)).count();
        if len > 0 && source[start + len..].starts_with('"') {
            return Some(&source[start..start + len]);
        }
        from += at + 1;
    }
    None
}

/// re.findall(r'QStringLiteral\("(\w+)"\)', body)
fn literal_names(body: &str) -> Vec<String> {
    const HEAD: &str = "QStringLiteral(\"";
    let mut out = Vec::new();
    let mut from = 0;
    while let Some(at) = body[from..].find(HEAD) {
        let start = from + at + HEAD.len();
        let len = body[start..].bytes().take_while(|b| word(*b)).count();
        if len > 0 && body[start + len..].starts_with("\")") {
            out.push(body[start..start + len].to_string());
            from = start + len + 2;
        } else {
            from += at + 1;
        }
    }
    out
}

#[test]
fn test_plugin_tool_names() {
    // rule M15: the plugin's presence lists exactly the tools the server sends to Daz Studio
    let path = common::repo().join("daz").join("plugin").join("src").join("RopewayPlugin.cpp");
    // read as Python's text mode did, with universal newlines
    let source = fs::read_to_string(&path).expect("reading RopewayPlugin.cpp").replace("\r\n", "\n").replace('\r', "\n");
    let found = tool_names_body(&source);
    let raw_name = raw_tool_name(&source);
    assert!(found.is_some() && raw_name.is_some(), "toolNames() or kRawTool not found in RopewayPlugin.cpp");
    let (Some(body), Some(raw)) = (found, raw_name) else { unreachable!() };
    let names = literal_names(body);
    is_in!("kRawTool", body);
    let mut app: Vec<String> =
        catalog::tools("daz").iter().filter(|t| t.k("_runs") == "app").map(|t| st(t.k("name")).to_string()).collect();
    app.sort();
    let mut all = names.clone();
    all.push(raw.to_string());
    all.sort();
    same!(all, app);
    not_in!("search_content", names);
}
