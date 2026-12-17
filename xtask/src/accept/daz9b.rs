// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 9b [--repo-scripts]`: plan item 9b's acceptance in an isolated Daz Studio instance (heavy:
//! one Daz run with Genesis 9). Ported from tests/daz/accept_item9b.py and check_item9b.py (plan item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem9b, removed afterwards) with Daz's prompts on, so a dialog that saving or exporting would show is met for real
//! (the call would then wait and fail), and with tests/daz/item9b_scene.dsa (ops state and undo: what Daz Studio reads
//! itself) and the check `accept daz-check 9b`. The check loads Genesis 9 with a fitted shirt from the user's content
//! library (read only: nothing is written into it) and uses the four tools of plan item 9b: set_environment with an
//! HDRI it writes into the run folder, export_file and save_scene into the run folder, and delete_nodes, every guard of
//! the confirmation (S16) with a call that it stops, and compares what they say with what Daz Studio reads, one undo
//! step per change included. The exported models are deleted at the end (their sizes are in the record). Saving adds
//! the scenes to Daz Studio's recent files in the real profile, which daz-run puts back. Afterwards, with Daz closed:
//! the scene script cleared the scene (nothing to save), the real profile and DazScriptServer's settings and token file
//! are unchanged or put back, and the instance folder and key are gone. Daz's own welcome (sign-in) wizard is left
//! unanswered: daz-run then kills this instance after 90 s. --repo-scripts runs the repository's tool script
//! (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
//! work/daz-runs/item9b-<time>.json; exit 0 = everything passed, 3 = a Daz is open. Rules: protocol/SPEC.md (named in
//! each check).

use super::daz::{DazCheck, Step, Stop, app_tools, drive, plugin_is_this_build, record_start, run_steps_with};
use super::daz4a::{FIGURE, SHIRT, ours};
use crate::live::{at, get, is_error, py_eq, py_str, truthy, wait_until};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::io::Write;
use std::path::Path;
use std::time::UNIX_EPOCH;

const USAGE: &str = "usage: cargo xtask accept daz 9b [--repo-scripts]";
const CONFIRMED: [&str; 3] = ["export_file", "save_scene", "delete_nodes"];
const MADE_UP: &str = "0123456789abcdef0123456789abcdef";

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
    let mut record = record_start(Some(repo_scripts), &digest);
    record.insert("checks".into(), json!([]));
    let mut flags = vec!["--prompts"];
    if repo_scripts {
        flags.push("--repo-scripts");
    }
    let mut d = match drive(record, "9b", "item9b_scene.dsa", "Item9b", &json!({"serveSeconds": 1200}), 1200, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script served the check and stopped when told (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")), result.clone());
    let closed = get(&d.summary, "closed");
    d.record.insert("closed".into(), closed.clone());
    d.check("nothing left to save when Daz closes (the scene script cleared the scene)",
        truthy(&result) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)),
        json!({"scene": result, "closed": closed}));
    d.cleanup_checks("real profile and DazScriptServer settings and token unchanged or put back");
    let new_items = get(&d.summary, "newItems");
    d.record.insert("new_items".into(), new_items);
    d.finish("item9b", "item 9b acceptance")
}

// ---------------------------------------------------------------- the check (inside daz-run)

/// What the steps share: the run's three folders, the content directories, the figure and its shirt.
struct S9b {
    exp: String,
    scenes: String,
    inputs: String,
    dirs: Vec<String>,
    g9: Value,
    shirt: String,
    shirt_id: Value,
    /// the shirt's node name and label, as bytes an exported model holds
    shirt_names: Vec<Vec<u8>>,
}

fn setup(c: &mut DazCheck) -> S9b {
    let dir = |name: &str| util::slashes(&c.run.join(name));
    let s = S9b { exp: dir("exp"), scenes: dir("scenes"), inputs: dir("in"), dirs: Vec::new(), g9: Value::Null,
        shirt: String::new(), shirt_id: Value::Null, shirt_names: Vec::new() };
    for d in [&s.exp, &s.scenes, &s.inputs] {
        fs::create_dir_all(d).unwrap_or_else(|e| panic!("{d}: {e}"));
    }
    s
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "9b", setup, |c, s| {
        start(c, s)?;
        environment(c, s)?;
        load(c, s)?;
        export(c, s)?;
        save(c, s)?;
        delete(c, s)
    }, |_, s| {
        // large models written by this check only
        for entry in fs::read_dir(&s.exp).into_iter().flatten().flatten() {
            let _ = fs::remove_file(entry.path());
        }
    })
}

fn state(c: &mut DazCheck, nodes: &[Value]) -> Result<Value, Stop> {
    c.daz("state", json!({"nodes": nodes}))
}

fn list(v: &Value) -> Vec<Value> {
    v.as_array().cloned().unwrap_or_default()
}

fn same_path(a: &Value, b: &str) -> bool {
    let norm = |p: &str| p.replace('\\', "/").to_lowercase();
    a.as_str().is_some_and(|a| !a.is_empty() && !b.is_empty() && norm(a) == norm(b))
}

/// Every pair of numbers in two lists (as far as the shorter goes) within `tolerance`.
fn close(a: &Value, b: &Value, tolerance: f64) -> bool {
    list(a).iter().zip(list(b).iter()).all(|(x, y)| match (x.as_f64(), y.as_f64()) {
        (Some(x), Some(y)) => (x - y).abs() < tolerance,
        _ => false,
    })
}

fn number_near(v: &Value, want: f64) -> bool {
    v.as_f64().is_some_and(|v| (v - want).abs() < 1e-6)
}

/// `args` with `key` set to `value`.
fn with(args: &Value, key: &str, value: Value) -> Value {
    let mut a = args.clone();
    a[key] = value;
    a
}

/// The files a result lists under `key` (written, will_overwrite).
fn files(d: &Value, key: &str) -> Vec<Value> {
    list(&get(d, key)).iter().map(|w| at(w, "file").clone()).collect()
}

fn strings(names: &[String]) -> Vec<Value> {
    names.iter().map(|n| json!(n)).collect()
}

/// A small flat Radiance .hdr (sky blue over grey): RGBE pixels without run-length encoding.
fn write_hdr(path: &str) {
    let (w, h) = (32, 16);
    let mut bytes = format!("#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n").into_bytes();
    for y in 0..h {
        let pixel: [u8; 4] = if y < h / 2 { [60, 110, 200, 128] } else { [90, 90, 90, 128] };
        for _ in 0..w {
            bytes.extend_from_slice(&pixel);
        }
    }
    fs::write(path, bytes).unwrap_or_else(|e| panic!("{path}: {e}"));
}

fn read(path: &str) -> Vec<u8> {
    fs::read(path).unwrap_or_default()
}

fn holds(data: &[u8], name: &[u8]) -> bool {
    name.is_empty() || data.windows(name.len()).any(|w| w == name)
}

/// [size, modification time in ns], null for a file that is not there.
fn stat(path: &str) -> Value {
    match fs::metadata(path) {
        Ok(m) => {
            let ns = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos());
            json!([m.len(), ns as u64])
        }
        Err(_) => Value::Null,
    }
}

fn stats(paths: &[String]) -> Vec<Value> {
    paths.iter().map(|p| stat(p)).collect()
}

fn append(path: &str, bytes: &[u8]) {
    let mut f = fs::OpenOptions::new().append(true).open(path).unwrap_or_else(|e| panic!("{path}: {e}"));
    f.write_all(bytes).unwrap_or_else(|e| panic!("{path}: {e}"));
}

/// The server's answer to a call that needs confirmation: (its preview, the token), or ({"error": text}, null).
fn preview(c: &mut DazCheck, name: &str, args: Value) -> (Value, Value) {
    let call = c.called(name, args, 120.0);
    let d = call.d();
    let token = if get(&d, "executed") == false { get(&d, "confirm") } else { Value::Null };
    if truthy(&token) {
        let p = get(&d, "preview");
        (if truthy(&p) { p } else { json!({}) }, token)
    } else {
        (json!({"error": call.text}), token)
    }
}

fn start(c: &mut DazCheck, s: &mut S9b) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| get(p, "tools"));
    c.must("presence lists the tools of plan item 9b (rule D1)", py_eq(&tools, &json!(app_tools())), tools.clone())?;
    c.start_client();
    let listed = c.client().call("tools/list", Value::Null, 90.0);
    let mut marked = Map::new();
    for t in list(at(at(&listed, "result"), "tools")) {
        let name = py_str(at(&t, "name"));
        if CONFIRMED.contains(&name.as_str()) || t.get("_meta").is_some() {
            let confirm = at(at(&t, "inputSchema"), "properties").get("confirm").is_some();
            marked.insert(name, json!([get(&t, "_meta"), at(at(&t, "annotations"), "destructiveHint"), confirm]));
        }
    }
    let want = json!([{"anthropic/requiresUserInteraction": true}, true, true]);
    c.check("export_file, save_scene and delete_nodes are destructive, take confirm and ask Claude Code's user each \
        time (rules S9 and S16)",
        marked.len() == CONFIRMED.len() && CONFIRMED.iter().all(|n| marked.get(*n) == Some(&want)),
        Value::Object(marked));
    let s0 = state(c, &[])?;
    let kept: Map<String, Value> = ["node_count", "file", "needs_save", "environments", "tonemappers", "renderer"]
        .iter()
        .map(|k| (k.to_string(), at(&s0, k).clone()))
        .collect();
    c.data.insert("start".into(), Value::Object(kept.clone()));
    c.must("Daz starts with NVIDIA Iray", at(&s0, "renderer") == "DzIrayRenderer", Value::Object(kept))?;
    c.check("a new scene has no Environment or Tonemapper Options node before its first render (rule D13's premise)",
        at(&s0, "environments") == &json!([]) && at(&s0, "tonemappers") == &json!([]),
        json!({"environments": at(&s0, "environments"), "tonemappers": at(&s0, "tonemappers")}));
    let info = c.called("get_app_info", json!({}), 120.0);
    s.dirs = list(&get(&info.d(), "content_directories")).iter().map(|d| py_str(d).replace('\\', "/")).collect();
    c.must("get_app_info lists the content directories (rule S15)", !s.dirs.is_empty(), json!(info.text))
}

fn environment(c: &mut DazCheck, s: &mut S9b) -> Step {
    let hdr = format!("{}/sky dome.hdr", s.inputs);
    write_hdr(&hdr);
    fs::write(format!("{}/notes.txt", s.inputs), "").expect("notes.txt");
    let args = json!({"mode": "dome_only", "hdri": hdr, "intensity": 2, "rotation_degrees": 45, "draw_dome": false});
    let call = c.called("set_environment", args, 120.0);
    let d = call.d();
    let st = state(c, &[])?;
    let env = list(at(&st, "environments"));
    let e = env.first().cloned().unwrap_or_else(|| json!({}));
    let rec = json!({"result": call.shown(), "daz": env, "tonemappers": at(&st, "tonemappers")});
    c.data.insert("environment".into(), rec.clone());
    c.must("set_environment makes Environment Options and sets mode, map, intensity, rotation and dome as one undo step \
        (rule D13)",
        get(&d, "created") == true && env.len() == 1 && py_eq(at(&e, "mode"), &json!(1)) && same_path(at(&e, "map"), &hdr)
            && number_near(at(&e, "intensity"), 2.0) && number_near(at(&e, "rotation"), 45.0)
            && at(&e, "draw_dome") == false && at(&st, "undo_caption") == ours("set_environment").as_str()
            && at(at(&d, "after"), "mode") == "dome_only" && same_path(at(at(&d, "after"), "hdri"), &hdr),
        rec)?;
    let tone = list(at(&st, "tonemappers"));
    c.check("set_environment also makes Iray's Tonemapper Options node, in the same step, Tone Mapping on (rule D13; \
        without it an export carries no tone mapping)",
        get(&d, "tonemapper_created") == true && tone.len() == 1 && truthy(at(&tone[0], "Tone Mapping Enable"))
            && at(&st, "undo_caption") == ours("set_environment").as_str(),
        json!({"result": call.shown(), "daz": tone}));
    let undone = c.daz("undo", json!({}))?;
    let st = state(c, &[])?;
    c.check("one undo removes both nodes set_environment made (rule D13)",
        at(&st, "environments") == &json!([]) && at(&st, "tonemappers") == &json!([]),
        json!({"undo": undone, "environments": at(&st, "environments"), "tonemappers": at(&st, "tonemappers")}));
    let first = c.called("set_environment", json!({"hdri": hdr}), 120.0);
    let second = c.called("set_environment", json!({"hdri": ""}), 120.0);
    let (d, d2) = (first.d(), second.d());
    let st = state(c, &[])?;
    let env = list(at(&st, "environments"));
    c.check("set_environment uses the scene's nodes and '' removes the map (rule D13)",
        get(&d, "created") == true && get(&d2, "created") == false && env.len() == 1
            && get(&d, "tonemapper_created") == true && get(&d2, "tonemapper_created") == false
            && list(at(&st, "tonemappers")).len() == 1 && at(&env[0], "map").is_null()
            && same_path(at(at(&d2, "before"), "hdri"), &hdr) && at(at(&d2, "after"), "hdri").is_null(),
        json!({"first": first.shown(), "second": second.shown(), "daz": env, "tonemappers": at(&st, "tonemappers")}));
    c.daz("undo", json!({}))?;
    let env = list(at(&state(c, &[])?, "environments"));
    c.check("one undo puts the map back (rule D13)", env.len() == 1 && same_path(at(&env[0], "map"), &hdr), json!(env));
    let caption = at(&state(c, &[])?, "undo_caption").clone();
    let mut wrong = Vec::new();
    for (a, words) in [(json!({"hdri": format!("{}/no such sky.hdr", s.inputs)}), "no file"),
        (json!({"hdri": format!("{}/notes.txt", s.inputs)}), "image file"), (json!({}), "nothing to set")] {
        let (ok, text) = c.refused("set_environment", a.clone(), words);
        if !ok {
            wrong.push(json!({"args": a, "got": text}));
        }
    }
    let st = state(c, &[])?;
    let envs = list(at(&st, "environments"));
    c.check("set_environment refuses a missing or non-image file before Daz Studio sees it, changing nothing (rule D13)",
        wrong.is_empty() && py_eq(at(&st, "undo_caption"), &caption) && same_path(at(&envs[0], "map"), &hdr),
        json!(wrong));
    float_colour(c, &envs[0])
}

/// Environment Tint, a float colour (Iray's DzFloatColorProperty), is read and set as linear 0-1, as Daz Studio holds
/// it (rules D3 and D8; plan item 23, defect B).
fn float_colour(c: &mut DazCheck, env: &Value) -> Step {
    let node = format!("#{}", py_str(at(env, "id")));
    let (tint, want) = (at(env, "tint").clone(), json!([0.5, 0.25, 0.1]));
    let g = c.called("get_node_details", json!({"node": node, "properties": "all", "filter": "Environment Tint"}), 120.0);
    let row = list(&get(&g.d(), "properties")).into_iter().find(|r| get(r, "name") == "Environment Tint")
        .unwrap_or_else(|| json!({}));
    let shown_row = if truthy(&row) { row.clone() } else { json!(g.text) };
    c.check("get_node_details gives Environment Tint as float_color, linear as Daz Studio holds it (rule D3)",
        !tint.is_null() && get(&row, "type") == "float_color" && close(&get(&row, "value"), &tint, 1e-4),
        json!({"row": shown_row, "daz": tint}));
    let set = c.called("set_properties",
        json!({"changes": [{"node": node, "property": "Environment Tint", "value": want}]}), 120.0);
    let d = set.d();
    let changed = list(&get(&d, "changed")).first().cloned().unwrap_or_else(|| json!({}));
    let now = at(&list(at(&state(c, &[])?, "environments"))[0], "tint").clone();
    c.check("set_properties sets a float colour as linear 0-1, read back by Daz Studio as given (rule D8)",
        py_eq(&get(&changed, "after"), &want) && py_eq(&get(&changed, "before"), &get(&row, "value"))
            && close(&now, &want, 1e-4),
        json!({"result": set.shown(), "daz": now}));
    if set.ok() {
        // a refused change made no undo step: an undo would take back set_environment's
        c.daz("undo", json!({}))?;
    }
    let envs = list(at(&state(c, &[])?, "environments"));
    let back = envs.first().map_or(Value::Null, |e| at(e, "tint").clone());
    c.check("one undo puts the tint back (rules D6 and D8)", set.ok() && close(&back, &tint, 1e-6),
        json!({"before": tint, "after": back}));
    let (ok, text) = c.refused("set_properties",
        json!({"changes": [{"node": node, "property": "Environment Tint", "value": [128, 64, 25]}]}), "linear colour");
    c.check("set_properties refuses 8-bit numbers for a float colour (rule D8)", ok, json!(text));
    Ok(())
}

fn load(c: &mut DazCheck, s: &mut S9b) -> Step {
    let call = c.called("load_content", json!({"path": FIGURE}), 120.0);
    let added = list(&get(&call.d(), "added"));
    let paths: Vec<Value> = added.iter().map(|a| at(a, "path").clone()).collect();
    c.must("load_content: Genesis 9 (rule D7)", paths == [json!("Genesis9")], call.shown())?;
    s.g9 = at(&added[0], "id").clone();
    let call = c.called("load_content", json!({"path": SHIRT, "target": "Genesis9"}), 120.0);
    let added = list(&get(&call.d(), "added"));
    c.must("load_content: the shirt fitted to it (rule D7)",
        added.len() == 1 && py_str(at(&added[0], "path")).starts_with("Genesis9/"), call.shown())?;
    s.shirt = py_str(at(&added[0], "path"));
    s.shirt_id = at(&added[0], "id").clone();
    let node_name = s.shirt.rsplit('/').next().unwrap_or_default().as_bytes().to_vec();
    s.shirt_names = vec![node_name, py_str(at(&added[0], "label")).into_bytes()];
    let st = state(c, std::slice::from_ref(&s.shirt_id))?;
    let nodes = at(&st, "nodes");
    c.must("the shirt is fitted to Genesis9", at(at(nodes, &py_str(&s.shirt_id)), "fitted_to") == "Genesis9",
        nodes.clone())
}

/// Whether the parts of the scene an export must leave alone are as they were, and each one's (before, after).
fn unchanged(before: &Value, after: &Value) -> (bool, Value) {
    let keys = ["node_count", "selection", "primary", "undo_caption", "needs_save", "file"];
    let same = keys.iter().all(|k| py_eq(at(before, k), at(after, k)));
    let diff: Map<String, Value> = keys.iter().map(|k| (k.to_string(), json!([at(before, k), at(after, k)]))).collect();
    (same, Value::Object(diff))
}

fn export(c: &mut DazCheck, s: &mut S9b) -> Step {
    c.data.insert("exports".into(), json!({}));
    let before = state(c, &[])?;
    let obj = format!("{}/g9.obj", s.exp);
    let call = c.called("export_file", json!({"file": obj, "nodes": ["Genesis9"]}), 120.0);
    let after = state(c, &[])?;
    let d = call.d();
    let data = read(&obj);
    c.data["exports"]["obj"] = json!(data.len());
    let (same, diff) = unchanged(&before, &after);
    c.check("export_file writes the figure with its fitted shirt to OBJ and its .mtl (rule D14)",
        files(&d, "written") == [json!("g9.mtl"), json!("g9.obj")] && data.len() > 1_000_000
            && s.shirt_names.iter().any(|n| holds(&data, n)) && get(at(&d, "options"), "SelectedOnly") == true,
        json!({"result": call.shown(), "bytes": data.len()}));
    c.check("export_file leaves the selection, the undo list and the scene's saved state as they were (rule D14)", same,
        diff);
    let fbx = format!("{}/g9.fbx", s.exp);
    let call = c.called("export_file", json!({"file": fbx, "nodes": ["Genesis9"]}), 120.0);
    let data = read(&fbx);
    c.data["exports"]["fbx"] = json!(data.len());
    let (same, diff) = unchanged(&before, &state(c, &[])?);
    c.check("export_file writes one FBX with the figure and its fitted shirt (rule D14)",
        files(&call.d(), "written") == [json!("g9.fbx")] && data.len() > 1_000_000
            && s.shirt_names.iter().any(|n| holds(&data, n)) && same,
        json!({"result": call.shown(), "bytes": data.len(), "state": diff}));

    // S16: an existing file needs replace, a preview and the token; the files stay as they are until then
    let paths = [obj.clone(), format!("{}/g9.mtl", s.exp)];
    let start = stats(&paths);
    let mut args = json!({"file": obj, "nodes": ["Genesis9"]});
    let (ok, text) = c.refused("export_file", args.clone(), "these files exist");
    c.check("export_file refuses to overwrite without replace (rule D14)", ok, json!(text));
    args["replace"] = json!(true);
    let (p, token) = preview(c, "export_file", args.clone());
    c.check("with replace export_file answers a preview, writing nothing (rules D14 and S16)",
        truthy(&token) && files(&p, "will_overwrite") == strings(&paths) && py_eq(&get(&p, "nodes"), &json!(["Genesis9"]))
            && stats(&paths) == start,
        p);
    let r = c.called("export_file", with(&args, "confirm", json!(MADE_UP)), 120.0);
    c.check("a made-up token exports nothing (rule S16)", is_error(&r.r) && stats(&paths) == start, json!(r.text));
    let r = c.called("export_file", with(&with(&args, "nodes", json!([s.shirt])), "confirm", token), 120.0);
    c.check("a token for other arguments exports nothing (rule S16)", is_error(&r.r) && stats(&paths) == start,
        json!(r.text));
    let (_, token) = preview(c, "export_file", args.clone());
    let r = c.called("export_file", with(&args, "confirm", token), 120.0);
    c.check("confirmed, export_file overwrites both files and says so (rules D14 and S16)",
        py_eq(&get(&r.d(), "overwritten"), &json!(["g9.mtl", "g9.obj"]))
            && paths.iter().zip(&start).all(|(f, s0)| stat(f) != *s0),
        r.shown());
    let (_, token) = preview(c, "export_file", args.clone());
    append(&obj, b"\n# changed after the preview\n");
    let changed = stat(&obj);
    let r = c.called("export_file", with(&args, "confirm", token), 120.0);
    c.check("a file changed after the preview is not overwritten (rule S16)",
        is_error(&r.r) && r.text.contains("changed since the preview") && stat(&obj) == changed, json!(r.text));
    let mut wrong = Vec::new();
    let x = format!("{}/x.obj", s.exp);
    let in_content = format!("{}/dbmcp-test.obj", s.dirs[0]);
    for (a, words) in [(json!({"file": x, "options": {"CollectMaps": true}}), "set by this tool"),
        (json!({"file": x, "options": {"Nope": true}}), "Options of DzObjExporter"),
        (json!({"file": in_content}), "content directory")] {
        let (ok, text) = c.refused("export_file", with(&a, "nodes", json!(["Genesis9"])), words);
        if !ok {
            wrong.push(json!({"args": a, "got": text}));
        }
    }
    c.check("export_file refuses options it sets or does not know, and content directories, writing nothing (rule \
        D14)", wrong.is_empty() && !Path::new(&x).exists() && !Path::new(&in_content).exists(), json!(wrong));
    Ok(())
}

fn save(c: &mut DazCheck, s: &mut S9b) -> Step {
    let file = format!("{}/scene one.duf", s.scenes);
    let pictures = [file.clone(), format!("{file}.png"), format!("{}/scene one.tip.png", s.scenes)];
    let call = c.called("save_scene", json!({"file": file}), 120.0);
    let st = state(c, &[])?;
    c.must("save_scene writes a new file at once, with Daz Studio's two pictures, and it becomes the open file (rule \
        D15)",
        files(&call.d(), "written") == strings(&pictures) && pictures.iter().all(|f| Path::new(f).exists())
            && same_path(at(&st, "file"), &file) && at(&st, "needs_save") == false,
        json!({"result": call.shown(), "daz": [at(&st, "file"), at(&st, "needs_save")]}))?;
    c.called("set_properties", json!({"changes": [{"node": "Genesis9", "property": "XTranslate", "value": 10}]}), 120.0);
    let start = stats(&pictures);
    let (p, token) = preview(c, "save_scene", json!({}));
    let st = state(c, &[])?;
    c.check("saving where it is previews first: the open file, unsaved changes, what is overwritten (rules D15 and \
        S16)",
        truthy(&token) && get(&p, "open_file") == true && get(&p, "unsaved_changes") == true
            && files(&p, "will_overwrite") == strings(&pictures) && stats(&pictures) == start
            && at(&st, "needs_save") == true,
        p);
    let call = c.called("save_scene", json!({"confirm": token}), 120.0);
    let st = state(c, &[])?;
    c.check("confirmed, save_scene overwrites the open file and the scene counts as saved (rule D15)",
        py_eq(&get(&call.d(), "overwritten"), &json!(pictures)) && stat(&file) != start[0]
            && at(&st, "needs_save") == false,
        json!({"result": call.shown(), "needs_save": at(&st, "needs_save")}));
    let (_, token) = preview(c, "save_scene", json!({}));
    append(&file, b" ");
    let changed = stat(&file);
    let r = c.called("save_scene", json!({"confirm": token}), 120.0);
    c.check("a scene file changed after the preview is not overwritten (rule S16)",
        is_error(&r.r) && r.text.contains("changed since the preview") && stat(&file) == changed, json!(r.text));
    Ok(())
}

fn delete(c: &mut DazCheck, s: &mut S9b) -> Step {
    let ids = [s.g9.clone(), s.shirt_id.clone()];
    let before = state(c, &ids)?;
    let count = |st: &Value| at(st, "node_count").as_i64().unwrap_or(0);
    let (p, token) = preview(c, "delete_nodes", json!({"nodes": ["Genesis9"]}));
    let rows: Vec<String> = list(&get(&p, "will_delete")).iter().map(|w| py_str(at(w, "path"))).collect();
    let ok = truthy(&token) && rows.first().map(String::as_str) == Some("Genesis9") && rows.contains(&s.shirt)
        && at(&p, "bones").as_f64().is_some_and(|b| b > 50.0) && py_str(at(&p, "note")).contains("One undo")
        && count(&state(c, &[])?) == count(&before);
    c.must("delete_nodes previews the figure with its fitted shirt and bones, deleting nothing (rules D16 and S16)", ok,
        p)?;
    let call = c.called("delete_nodes", json!({"nodes": ["Genesis9"], "confirm": token}), 120.0);
    let d = call.d();
    let st = state(c, &ids)?;
    let gone = get(&d, "count").as_i64().unwrap_or(0) + get(&d, "bones").as_i64().unwrap_or(0);
    let roots: Vec<String> = list(at(&st, "roots")).iter().map(|r| py_str(at(r, "path"))).collect();
    c.check("confirmed, delete_nodes deletes them as one undo step (rule D16)",
        truthy(&get(&d, "deleted")) && !roots.iter().any(|r| r == "Genesis9")
            && at(at(&st, "nodes"), &py_str(&s.shirt_id)).is_null() && count(&st) == count(&before) - gone
            && !truthy(at(&st, "fitted")) && at(&st, "undo_caption") == ours("delete_nodes").as_str(),
        json!({"result": call.shown(), "nodes": [at(&before, "node_count"), at(&st, "node_count"), gone],
            "fitted": at(&st, "fitted")}));
    let undone = c.daz("undo", json!({}))?;
    let st = state(c, &ids)?;
    // whether undo brings back the same element ids
    c.data.insert("ids_after_undo".into(), at(&st, "nodes").clone());
    c.check("one undo brings the figure and everything fitted to it back (rule D16)",
        py_eq(at(&st, "node_count"), at(&before, "node_count")) && py_eq(at(&st, "roots"), at(&before, "roots"))
            && py_eq(at(&st, "fitted"), at(&before, "fitted")) && get(at(&st, "fitted"), &s.shirt) == "Genesis9",
        json!({"undo": undone, "before": at(&before, "fitted"), "after": at(&st, "fitted")}));
    // the scene changed between the preview and the confirmation (saved under another name): nothing is deleted
    let (_, token) = preview(c, "delete_nodes", json!({"nodes": ["Genesis9"]}));
    c.called("save_scene", json!({"file": format!("{}/scene two.duf", s.scenes)}), 120.0);
    let r = c.called("delete_nodes", json!({"nodes": ["Genesis9"], "confirm": token}), 120.0);
    let st = state(c, &[])?;
    c.check("after the scene changed the confirmed call deletes nothing (rule S16)",
        is_error(&r.r) && r.text.contains("changed since the preview") && count(&st) == count(&before), json!(r.text));
    let (ok, text) = c.refused("delete_nodes", json!({"nodes": ["Genesis9/hip"]}), "is a bone");
    c.check("delete_nodes refuses a bone (rule D16)", ok, json!(text));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_hdr_is_the_python_check_s() {
        let dir = util::TempDir::new("dbmcp-9b-test-").unwrap();
        let path = util::slashes(&dir.path().join("sky.hdr"));
        write_hdr(&path);
        let bytes = fs::read(&path).unwrap();
        let header = b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 16 +X 32\n";
        assert_eq!(bytes.len(), header.len() + 32 * 16 * 4);
        assert!(bytes.starts_with(header));
        assert_eq!(&bytes[header.len()..header.len() + 4], &[60, 110, 200, 128]);
        assert_eq!(&bytes[bytes.len() - 4..], &[90, 90, 90, 128]);
    }

    #[test]
    fn paths_and_colours_compare_as_python_compared_them() {
        assert!(same_path(&json!("C:\\Run\\In\\Sky.hdr"), "c:/run/in/sky.hdr"));
        assert!(!same_path(&Value::Null, "c:/x") && !same_path(&json!(""), ""));
        assert!(close(&json!([0.5, 0.25]), &json!([0.50001, 0.25, 9]), 1e-4));
        assert!(!close(&json!([0.5]), &json!([0.6]), 1e-4) && close(&json!([]), &json!([1]), 1e-4));
        assert!(holds(b"g G9BaseShirt\n", b"G9BaseShirt") && !holds(b"Genesis9", b"Shirt"));
    }
}
