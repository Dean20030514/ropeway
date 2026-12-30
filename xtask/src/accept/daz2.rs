// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 2 [--only tools,raw,off,modal,cursor] [--repo-scripts]`: plan item 2's acceptance in
//! isolated Daz Studio instances (heavy: starts Daz five times, one after another).
//!
//! Needs the built plugin installed (the root's build/daz-plugin/Release/dsp_Ropeway.dll copied into
//! C:\Program Files\DAZ 3D\DAZStudio6\plugins, with the user's approval each time): it refuses to run against another
//! copy. Each run goes through daz-run (instance Mc<Item2...>, removed afterwards) with tests/daz/item2_scene.dsa and
//! the check `accept daz-check 2`:
//!   tools  every read tool through MCP against what Daz reads itself; raw script refused while off
//!   raw    the switch on: value, print, errors, undo step, an Iray render with a second call meanwhile
//!   off    ROPEWAY_LISTEN=0: no presence, nothing claimed
//!   modal  without -noPrompt, a modal dialog: busy, its title, text and buttons in the presence and the refusal (plan
//!          item 21), nothing claimed, working again afterwards
//!   cursor another script pumps events, then holds the busy cursor: a call comes back, then busy, nothing claimed
//! After each run, with Daz closed: its presence and inbox are gone (rule D2) and an MCP call fails clearly within
//! seconds; the real profile is unchanged; the instance folder and key are gone. --repo-scripts runs the repository's
//! tool script (ROPEWAY_TOOL_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
//! work/daz-runs/item2-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
//!
//! The check reads job.json (its mode), daz.pid and truth.json (written by the scene script), starts this
//! repository's MCP server on the run's mailbox over stdio, calls the tools like a client and compares what they
//! return with what Daz Studio read itself. Rules: spec/SERVER.md (named in each check).

use super::daz::{DazCheck, app_tools, daz_run, plugin_is_this_build, run_json, sender};
use crate::fakeapp::server_version;
use crate::live::client::Client;
use crate::live::{
    at, b64decode, clip, data_of, get, is_error, jpeg_size, panic_text, png_size, py_eq, py_str, round, text_of,
    truthy, wait_until, write_json,
};
use crate::util;
use dazblender_mailbox::mailbox::{self, Fate};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, HashSet};
use std::fs;
use std::path::Path;
use std::time::{Duration, Instant};

const USAGE: &str = "usage: cargo xtask accept daz 2 [--only tools,raw,off,modal,cursor] [--repo-scripts]";
const MODES: [&str; 5] = ["tools", "raw", "off", "modal", "cursor"];

/// (daz-run's flags, --timeout, --then-timeout) of each mode.
fn spec(mode: &str) -> (&'static [&'static str], u32, u32) {
    match mode {
        "tools" => (&[], 300, 300),
        "raw" => (&[], 300, 400),
        "off" => (&["--no-listen"], 300, 200),
        "modal" => (&["--prompts", "--then-at-start"], 300, 420),
        _ => (&[], 300, 200), // cursor
    }
}

/// The plugin's lines each mode's Daz log must have.
fn log_lines(mode: &str, version: &str) -> Vec<String> {
    let listening = "Ropeway: listening on".to_string();
    match mode {
        "tools" => vec![format!("Ropeway: plugin {version} started"), listening, "Ropeway: stopped listening".into()],
        "raw" => vec![listening, "raw DAZ Script for AI clients turned on".into()],
        "off" => vec![format!("Ropeway: plugin {version} started, not listening (ROPEWAY_LISTEN=0)")],
        _ => vec![listening],
    }
}

fn sleep(seconds: f64) {
    std::thread::sleep(Duration::from_secs_f64(seconds));
}

// ---------------------------------------------------------------- the driver

pub fn main(mut args: Vec<String>) -> u8 {
    let only = match super::list(&mut args, "--only", &MODES) {
        Ok(o) => o,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    if !args.is_empty() || only.iter().any(|m| !MODES.contains(&m.as_str())) {
        println!("{USAGE}");
        return 2;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let started = win::local_compact();
    let mut runs = Vec::new();
    let mut all_ok = true;
    for mode in &only {
        let out = run_one(mode, repo_scripts);
        if out["driver_exit"] == 3 {
            println!("{}", py_str(&out["driver_output"]));
            return 3;
        }
        let checks = out["checks"].as_array().cloned().unwrap_or_default();
        for c in &checks {
            let ok = c["ok"] == true;
            let tail = if ok { String::new() } else { format!(": {}", py_str(&c["detail"])) };
            println!("[{mode}] {}{}{tail}", if ok { "ok   " } else { "FAIL " }, py_str(&c["check"]));
        }
        if checks.is_empty() {
            println!("[{mode}] no checks ran (driver exit {}): {}", out["driver_exit"], py_str(&get(&out, "driver_output")));
        }
        all_ok &= !checks.is_empty() && checks.iter().all(|c| c["ok"] == true);
        runs.push(out);
    }
    let path = util::root().join("work").join("daz-runs").join(format!("item2-{started}.json"));
    let _ = fs::create_dir_all(path.parent().unwrap());
    write_json(&path, &json!({"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest, "runs": runs}));
    println!("record: {}", path.display());
    println!("item 2 acceptance: {}", if all_ok { "PASS" } else { "FAIL" });
    if all_ok { 0 } else { 1 }
}

fn run_one(mode: &str, repo_scripts: bool) -> Value {
    let (flags, timeout, then) = spec(mode);
    let tmp = util::TempDir::new("dbmcp-item2-").expect("a temporary folder");
    let job = tmp.path().join("job.json");
    fs::write(&job, util::ascii_json(&json!({"mode": mode, "modalSeconds": 30, "pumpSeconds": 25}))).expect("job.json");
    let scene = util::root().join("tests").join("daz").join("item2_scene.dsa");
    let capital = format!("{}{}", mode[..1].to_uppercase(), &mode[1..]);
    let mut cmd: Vec<String> = vec!["--script".into(), scene.display().to_string(), "--instance".into(),
        format!("Item2{capital}"), "--job".into(), job.display().to_string(), "--timeout".into(), timeout.to_string(),
        "--then-check".into(), "2".into(), "--then-timeout".into(), then.to_string()];
    cmd.extend(flags.iter().map(|f| f.to_string()));
    if repo_scripts {
        cmd.push("--repo-scripts".into());
    }
    let r = daz_run(&cmd);
    let mut out = json!({"mode": mode, "driver_exit": r.exit, "seconds": r.seconds, "checks": []});
    let Some(run) = r.run.clone().filter(|_| r.exit != 3) else {
        out["driver_output"] = json!(r.output());
        return out;
    };
    out["run"] = json!(run.display().to_string());
    let mut checks: Vec<Value> = Vec::new();
    let mut check = |name: &str, ok: bool, detail: Value| checks.push(json!({"check": name, "ok": ok, "detail": detail}));
    let summary = run_json(&run.join("summary.json")).unwrap_or(Value::Null);
    out["summary"] = summary.clone();
    match run_json(&run.join("check.json")) {
        Some(inner) => {
            for c in inner["checks"].as_array().cloned().unwrap_or_default() {
                check(c["check"].as_str().unwrap_or_default(), c["ok"] == true, c["detail"].clone());
            }
            out["record"] = inner["record"].clone();
        }
        None => check("the check (accept daz-check 2) ran", false, get(&summary, "thenExit")),
    }
    let profile = get(&summary, "realProfile");
    let unchanged = profile.as_object().is_some_and(|p| {
        !p.is_empty() && p.values().all(|v| v == "unchanged" || v == "changed, restored")
    });
    check("the real Daz profile unchanged or put back", unchanged, profile);
    check("instance folder and key removed",
        truthy(&get(&summary, "instanceRemoved")) && !truthy(&get(&summary, "leftAfterCleanup")),
        json!({"created": get(&summary, "instanceCreated"), "left": get(&summary, "leftAfterCleanup")}));
    out["new_items"] = get(&summary, "newItems");
    if mode != "modal" {
        check("job script ran", truthy(&get(&summary, "doneSeen")), get(&summary, "scriptLogLine"));
    }
    let log = String::from_utf8_lossy(&fs::read(run.join("daz-log.txt")).unwrap_or_default()).into_owned();
    let killed = py_str(&get(&summary, "closed")).contains("killed");
    let wanted: Vec<String> = log_lines(mode, &server_version())
        .into_iter()
        .filter(|line| !(killed && line.contains("stopped listening")))
        .collect();
    let missing: Vec<&String> = wanted.iter().filter(|l| !log.contains(l.as_str())).collect();
    check("Daz log lines", missing.is_empty(), json!(missing));
    let ours: Vec<&str> = log.lines().filter(|l| l.contains("Ropeway")).take(20).collect();
    out["log_lines"] = json!(ours);
    let root = run.join("dazblender-mailbox");
    let pid = get(&summary, "dazPid");
    let presence = root.join("presence").join(format!("daz-{}.json", py_str(&pid)));
    if mode != "off" && !killed {
        check("presence and empty inbox removed when Daz closed (rule D2)",
            !presence.exists() && !root.join("inbox").join(format!("daz-{}", py_str(&pid))).is_dir(), json!(""));
    }
    if killed && presence.exists() {
        // a Daz Studio that had to be killed (its own dialog, e.g. the welcome, kept it from closing) leaves its
        // presence until that goes stale, 20 s after its last update (M6): until then the server rightly says busy
        let updated = run_json(&presence).and_then(|p| p["updated"].as_str().and_then(mailbox::parse_utc));
        match updated {
            Some(t) => {
                let wait = round((t + mailbox::STALE_S + 1.0 - mailbox::now()).max(0.0), 1);
                out["waited_for_stale_presence_s"] = json!(wait);
                sleep(wait);
            }
            None => out["waited_for_stale_presence_s"] = json!("the presence has no time it was updated"),
        }
    }
    let client = Client::new(&root, &run.join("server-after-stderr.txt"), "daz", "live-check");
    let (r, seconds) = client.tool_with("get_app_info", json!({}), 30.0, None);
    client.close();
    let t = text_of(&r);
    check("with Daz closed an MCP call fails clearly within seconds",
        is_error(&r) && t.contains("没有找到正在监听") && seconds < 5.0, json!(format!("{t} ({seconds} s)")));
    out["checks"] = json!(checks);
    out
}

// ---------------------------------------------------------------- the check (inside daz-run)

const MODAL_TITLE: &str = "Ropeway modal test";
// the dialog of mode modal (tests/daz/item2_scene.dsa): what its busy_reason must say (rules D2, M13)
const MODAL_LINES: [&str; 2] = ["Line one of the test dialog.", "Waiting for nobody: it closes itself."];
const MODAL_BUTTONS: [&str; 2] = ["Keep Waiting", "Close Now"];

/// Rule D3's kind of a node as the scene script read it: a light is also a camera in Daz Studio, so lights are told
/// apart first.
fn expected_kind(row: &Value) -> &'static str {
    let a = at(row, "is_a");
    let is = |class: &str| truthy(at(a, class));
    if is("DzBone") {
        "bone"
    } else if is("DzLight") {
        "light"
    } else if is("DzCamera") {
        "camera"
    } else if is("DzSkeleton") {
        "figure"
    } else if is("DzGroupNode") {
        "group"
    } else if truthy(at(row, "has_object")) {
        "prop"
    } else {
        "node"
    }
}

fn id(v: &Value) -> i64 {
    at(v, "id").as_i64().unwrap_or_else(|| panic!("an id that is not a number: {}", v["id"]))
}

fn hidden_node(t: &Value) -> bool {
    truthy(at(at(t, "is_a"), "DzBone")) || truthy(at(t, "editor"))
}

/// os.path.samefile
fn same_file(a: &Path, b: &Path) -> bool {
    matches!((fs::canonicalize(a), fs::canonicalize(b)), (Ok(x), Ok(y)) if x == y)
}

pub fn check_main(args: Vec<String>) -> u8 {
    let [run] = args.as_slice() else {
        println!("usage: cargo xtask accept daz-check 2 <run folder>");
        return 2;
    };
    let run = std::path::absolute(run).unwrap_or_else(|_| run.into());
    let mut c = DazCheck::new(&run);
    let mode = py_str(at(&c.job, "mode"));
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| match mode.as_str() {
        "tools" => mode_tools(&mut c),
        "raw" => mode_raw(&mut c),
        "off" => mode_off(&mut c),
        "modal" => mode_modal(&mut c),
        "cursor" => mode_cursor(&mut c),
        other => panic!("unknown mode {other}"),
    }));
    if let Err(payload) = outcome {
        // a crash of the check is a failed check, with its record kept
        let presence = c.presence().map_or("None".into(), |p| p.to_string());
        c.check("check ran", false, json!(format!("{}; presence then: {presence}", panic_text(&*payload))));
    }
    c.finish(Some(&mode))
}

/// A request sent straight into the inbox, looked at 3 s later: (claimed, withdrawn).
fn unclaimed_request(c: &DazCheck) -> (bool, bool) {
    let request = mailbox::send(&c.root, "daz", c.pid, "get_app_info", &json!({}), &sender(), 30.0).expect("send");
    let rid = py_str(&request["id"]);
    sleep(3.0);
    let claimed = mailbox::is_claimed(&c.root, "daz", c.pid, &rid);
    (claimed, mailbox::withdraw(&c.root, "daz", c.pid, &rid))
}

fn leftovers_check(c: &mut DazCheck, name: &str) {
    let left = c.leftovers();
    c.check(name, left.is_empty(), json!(left));
}

fn mode_tools(c: &mut DazCheck) {
    let p = wait_until(|| c.idle(), 60.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| at(p, "tools").clone());
    if !c.check("presence (rule D1)", p.is_some() && tools == Value::Array(app_tools()), tools) {
        return;
    }
    let truth = c.truth();
    c.start_client();
    let (info_result, seconds) = c.tool("get_app_info", json!({}));
    let info = data_of(&info_result);
    let ok = !is_error(&info_result)
        && py_eq(at(&info, "pid"), &json!(c.pid))
        && !truthy(at(&info, "raw_script"))
        && py_str(at(&info, "app_version")).starts_with("6.")
        && same_file(Path::new(&py_str(at(&info, "mailbox"))), &c.root);
    c.check("get_app_info", ok, json!(format!("{info} in {seconds} s")));
    // rule D2: the presence is up to date before a reply, so calls back to back are not refused as busy
    let mut refused = Vec::new();
    for _ in 0..5 {
        let (r, seconds) = c.tool("get_app_info", json!({}));
        if is_error(&r) {
            refused.push(json!(format!("{} ({seconds} s)", text_of(&r))));
        }
    }
    c.check("calls back to back are not refused as busy (rule D2)", refused.is_empty(), json!(refused));
    summary(c, &truth);
    details(c, &truth);
    viewport(c);
    let (r, seconds) = c.tool("run_daz_script", json!({"code": "1"}));
    let t = text_of(&r);
    c.check("run_daz_script while off (rule D5)", is_error(&r) && t.contains("需要用户在 DAZ Studio 里自己打开"),
        json!(format!("{t} ({seconds} s)")));
    direct_requests(c);
    leftovers_check(c, "mailbox left clean (rule M7)");
}

fn summary(c: &mut DazCheck, truth: &Value) {
    let (r, seconds) = c.tool("get_scene_summary", json!({"max_nodes": 1000}));
    let s = data_of(&r);
    let nodes = at(&s, "nodes").as_array().cloned().unwrap_or_default();
    let rows: BTreeMap<i64, Value> = nodes.iter().map(|row| (id(row), row.clone())).collect();
    let truth_nodes = at(truth, "nodes").as_array().cloned().unwrap_or_default();
    let expected: Vec<(i64, Value)> =
        truth_nodes.iter().filter(|t| !hidden_node(t)).map(|t| (id(t), t.clone())).collect();
    let expected_ids: BTreeMap<i64, &Value> = expected.iter().map(|(k, t)| (*k, t)).collect();
    c.data.insert("summary_seconds".into(), json!(seconds));
    let only: Vec<i64> = rows.keys().filter(|k| !expected_ids.contains_key(k)).copied().collect();
    let missing: Vec<i64> = expected_ids.keys().filter(|k| !rows.contains_key(k)).copied().collect();
    c.check("summary lists every node once, bones and editor nodes left out (rule D3)",
        only.is_empty() && missing.is_empty() && rows.len() == nodes.len(),
        json!(format!("only in summary {only:?}, missing {missing:?}")));
    let mut wrong = Vec::new();
    for (nid, t) in &expected {
        let want = json!([at(t, "path"), at(t, "label"), expected_kind(t), at(t, "type"), !truthy(at(t, "visible")),
            at(t, "selected")]);
        // rule S20: a figure's usual class, false flags are left out
        let got = rows.get(nid).map(|row| {
            let kind = at(row, "kind");
            let usual = if kind == "figure" { json!("DzFigure") } else { Value::Null };
            json!([at(row, "path"), at(row, "label"), kind, row.get("type").cloned().unwrap_or(usual),
                row.get("hidden").cloned().unwrap_or(json!(false)), row.get("selected").cloned().unwrap_or(json!(false))])
        });
        if !got.as_ref().is_some_and(|g| py_eq(g, &want)) {
            wrong.push(json!({"id": nid, "want": want, "got": got}));
        }
    }
    c.check("summary rows match Daz (path, label, kind, type, hidden, selected)", wrong.is_empty(), json!(wrong));
    let mut seen = HashSet::new();
    let mut order_ok = true;
    for row in &nodes {
        let path = py_str(at(row, "path"));
        let visible_parent = match path.rsplit_once('/') {
            None => true,
            Some((parent, _)) => {
                seen.contains(parent) || truth_nodes.iter().any(|t| at(t, "path") == parent && hidden_node(t))
            }
        };
        order_ok &= visible_parent;
        seen.insert(path);
    }
    c.check("summary in tree order (rule D3)", order_ok, json!(""));
    let bones = truth_nodes.iter().filter(|t| truthy(at(at(t, "is_a"), "DzBone"))).count();
    let counts = at(&s, "counts").clone();
    c.check("summary counts", py_eq(at(&counts, "nodes"), &json!(expected.len())) && py_eq(at(&counts, "bones"), &json!(bones)),
        counts);
    let selection = json!([at(&s, "selection"), at(&s, "primary_selection")]);
    c.check("summary selection", py_eq(&selection, &json!([at(truth, "selection"), at(truth, "primary")])), selection);
    let bad: Vec<Value> = expected
        .iter()
        .filter(|(_, t)| expected_kind(t) == "figure")
        .filter(|(nid, f)| {
            let row = rows.get(nid).unwrap_or_else(|| panic!("no summary row {nid}"));
            !py_eq(&get(row, "bones"), at(f, "bones")) || !py_eq(&get(row, "fitted_to"), at(f, "follow"))
        })
        .map(|(_, f)| at(f, "path").clone())
        .collect();
    c.check("summary figures: bones and fit target", bad.is_empty(), json!(bad));
}

fn details(c: &mut DazCheck, truth: &Value) {
    let truth_nodes = at(truth, "nodes").as_array().cloned().unwrap_or_default();
    let mut wrong = Vec::new();
    for t in truth_nodes.iter().filter(|t| !truthy(at(t, "editor"))) {
        let (r, _) = c.tool("get_node_details", json!({"node": format!("#{}", id(t)), "properties": "none"}));
        if is_error(&r) {
            wrong.push(json!({"id": id(t), "error": text_of(&r)}));
            continue;
        }
        let d = data_of(&r);
        let ours = at(&d, "world_position").as_array().cloned().unwrap_or_default();
        let theirs = at(t, "world_position").as_array().cloned().unwrap_or_default();
        let far = ours
            .iter()
            .zip(&theirs)
            .map(|(a, b)| (a.as_f64().unwrap_or(f64::NAN) - b.as_f64().unwrap_or(f64::NAN)).abs())
            .reduce(f64::max)
            .unwrap_or_else(|| panic!("max() arg is an empty sequence"));
        let want = json!([at(t, "path"), at(t, "name"), at(t, "label"), expected_kind(t), at(t, "parent"),
            at(t, "vertices"), at(t, "visible"), at(t, "selected")]);
        let got = json!([at(&d, "path"), at(&d, "name"), at(&d, "label"), at(&d, "kind"), get(&d, "parent"),
            get(&get(&d, "object"), "vertices"), d.get("visible").cloned().unwrap_or(json!(true)),
            d.get("selected").cloned().unwrap_or(json!(false))]);
        let skeleton = truthy(at(at(t, "is_a"), "DzSkeleton"))
            && !py_eq(&json!([get(&d, "bones"), get(&d, "fitted_to")]), &json!([at(t, "bones"), at(t, "follow")]));
        if !py_eq(&got, &want) || far > 1e-3 || far.is_nan() || skeleton {
            wrong.push(json!({"id": id(t), "want": want, "got": got, "position_off": far}));
        }
    }
    c.check("details of every node by #id match Daz (rule D3)", wrong.is_empty(), json!(wrong));
    let resolve = |c: &DazCheck, spec: &str| -> Value {
        let (r, _) = c.tool("get_node_details", json!({"node": spec, "properties": "none"}));
        if is_error(&r) { json!(text_of(&r)) } else { at(&data_of(&r), "path").clone() }
    };
    let spot = truth_nodes.iter().find(|t| at(t, "name") == "TestSpot").expect("TestSpot in truth.json");
    let spot_label = py_str(at(spot, "label"));
    let cases = [("Group/Cube", "Group/Cube"), ("Sub/Cube", "Group/Sub/Cube"), ("TestFigure/Hat", "TestFigure/hip/head/Hat"),
        ("Hat", "TestFigure/hip/head/Hat"), ("Empty Node", "Empty"), (spot_label.as_str(), "TestSpot")];
    let mut got = Map::new();
    let mut all = true;
    for (spec, want) in cases {
        let path = resolve(c, spec);
        all &= path == want;
        got.insert(spec.to_string(), path);
    }
    c.check("node names, paths and labels resolve (rule D3)", all, Value::Object(got));
    let ambiguous = py_str(&resolve(c, "Cube"));
    let by_name: BTreeMap<String, &Value> = truth_nodes.iter().map(|t| (py_str(at(t, "path")), t)).collect();
    let lists = ["Group/Cube", "Group/Sub/Cube"]
        .iter()
        .all(|p| ambiguous.contains(&format!("{p} (#{})", id(by_name[*p]))));
    c.check("an ambiguous name lists the candidates (rule D3)", ambiguous.contains("invalid_arguments") && lists,
        json!(ambiguous));
    let (r, _) = c.tool("get_node_details", json!({"node": "Empty"}));
    let d = data_of(&r);
    let props = d.get("properties").and_then(Value::as_array).cloned().unwrap_or_default();
    let x: Vec<&Value> = props.iter().filter(|p| at(p, "name") == "XTranslate").collect();
    let ok = x.first().is_some_and(|p| py_eq(at(p, "value"), &json!(12.5)) && py_eq(at(p, "default"), &json!(0)));
    let changed: Vec<&Value> = props.iter().map(|p| at(p, "name")).collect();
    c.check("changed properties include the one the scene set (rule D3)", ok,
        json!({"XTranslate": x, "changed": changed}));
    let (r, _) = c.tool("get_node_details", json!({"node": "Empty", "properties": "all", "filter": "translate"}));
    let mut names: Vec<String> =
        at(&data_of(&r), "properties").as_array().cloned().unwrap_or_default().iter().map(|p| py_str(at(p, "name"))).collect();
    names.sort();
    c.check("all properties with a filter", names == ["XTranslate", "YTranslate", "ZTranslate"], json!(names));
}

fn viewport(c: &mut DazCheck) {
    for (fmt, magic) in [("jpeg", &b"\xff\xd8"[..]), ("png", &b"\x89PNG"[..])] {
        let name = format!("capture_viewport {fmt} (rule D4)");
        let (r, seconds) = c.tool("capture_viewport", json!({"format": fmt}));
        if is_error(&r) {
            c.check(&name, false, json!(text_of(&r)));
            continue;
        }
        let content = at(&r, "content");
        let image = &content[0];
        let info: Value = serde_json::from_str(content[1]["text"].as_str().unwrap_or_default()).expect("the capture's info");
        let data = b64decode(image["data"].as_str().unwrap_or_default());
        let size = if fmt == "jpeg" { jpeg_size(&data) } else { png_size(&data) };
        let captured = at(&info, "captured").clone();
        let longest = captured.as_array().into_iter().flatten().filter_map(Value::as_f64).fold(f64::NAN, f64::max);
        c.data.insert(format!("capture_{fmt}"), json!({"seconds": seconds, "bytes": data.len(), "info": info}));
        let ok = data.starts_with(magic)
            && image["mimeType"] == format!("image/{fmt}")
            && size.is_some_and(|(w, h)| {
                py_eq(&json!(w), at(&info, "width"))
                    && py_eq(&json!(h), at(&info, "height"))
                    && f64::from(w.max(h)) == longest.min(1024.0)
            });
        let shown = size.map_or("None".into(), |(w, h)| format!("({w}, {h})"));
        c.check(&name, ok, json!(format!("{shown}, {} bytes, captured {captured}, {seconds} s", data.len())));
    }
}

fn direct_requests(c: &mut DazCheck) {
    // rule M15: a tool the receiver does not have gets unknown_tool
    let request = mailbox::send(&c.root, "daz", c.pid, "no_such_tool", &json!({}), &sender(), 20.0).expect("send");
    let fate = mailbox::wait(&c.root, "daz", c.pid, &py_str(&request["id"]), 20.0, mailbox::CLAIM_WAIT_S, &|| false, 0.05)
        .expect("wait");
    let (state, error) = match fate {
        Fate::Replied(reply) => ("replied", get(&reply, "error")),
        Fate::Unclaimed => ("unclaimed", Value::Null),
        Fate::Gone { .. } => ("gone", Value::Null),
        Fate::Unanswered => ("unanswered", Value::Null),
        Fate::Timeout => ("timeout", Value::Null),
        Fate::Cancelled { .. } => ("cancelled", Value::Null),
    };
    c.check("unknown tool through the mailbox (rule M15)", state == "replied" && get(&error, "code") == "unknown_tool",
        json!([state, error]));
    // rule M10: a claimed request past its deadline is dropped without running or a reply
    let request = mailbox::send(&c.root, "daz", c.pid, "get_app_info", &json!({}), &sender(), -1.0).expect("send");
    let rid = py_str(&request["id"]);
    let gone = wait_until(|| mailbox::is_claimed(&c.root, "daz", c.pid, &rid).then_some(()), 10.0, 0.1).is_some();
    sleep(1.0);
    let reply = mailbox::take_reply(&c.root, &rid).expect("take_reply");
    c.check("a request past its deadline is dropped (rule M10)", gone && reply.is_none(), reply.unwrap_or(Value::Null));
}

fn mode_raw(c: &mut DazCheck) {
    let p = wait_until(|| c.idle(), 60.0, 0.1);
    if !c.check("presence", p.is_some(), p.unwrap_or(Value::Null)) {
        return;
    }
    let truth = c.truth();
    c.start_client();
    let info = data_of(&c.tool("get_app_info", json!({})).0);
    c.check("switch on (rule D5)", truthy(at(&info, "raw_script")), info.clone());
    let script = |c: &DazCheck, code: &str| c.tool("run_daz_script", json!({"code": code})).0;
    let r = script(c, "print('hi', 2); Scene.getNumNodes()");
    c.check("value and print (rule D5)",
        !is_error(&r) && py_eq(&data_of(&r), &json!({"value": at(&truth, "node_count"), "printed": "hi 2"})),
        json!(text_of(&r)));
    let r = script(c, "Scene.getPrimarySelection()");
    let value = if is_error(&r) { Value::Null } else { at(&data_of(&r), "value").clone() };
    c.check("a Daz object is described (rule D5)",
        value.is_object() && get(&value, "class") == "DzFigure" && get(&value, "name") == "TestFigure", json!(text_of(&r)));
    let r = script(c, "print('before');\nvar a = 1;\nnoSuchFunction();");
    let message = text_of(&r);
    c.check("an error gives message, line and what was printed (rule D5)",
        is_error(&r) && ["failed", "noSuchFunction", "(line", "before"].iter().all(|w| message.contains(w)), json!(message));
    // a plain object and an array come back as data (DAZ Script 6.25+ gives every object className())
    let r = script(c, "({a: 1, b: [1, 'x'], c: {d: null}})");
    c.check("a plain object comes back as data (rule D5)",
        !is_error(&r) && py_eq(&data_of(&r), &json!({"value": {"a": 1, "b": [1, "x"], "c": {"d": null}}})),
        json!(text_of(&r)));
    let nodes = at(&truth, "nodes").as_array().cloned().unwrap_or_default();
    let empty = nodes.iter().find(|t| at(t, "name") == "Empty").expect("Empty in truth.json");
    let r = script(c, &format!("Scene.findNodeByElementID({}).getXPosControl().setValue(30); 'moved'", id(empty)));
    let r2 = script(c, "UndoStack.getUndoCaption()");
    c.check("one undo step named Ropeway script (rule D5)",
        !is_error(&r) && !is_error(&r2) && at(&data_of(&r2), "value") == "Ropeway script", json!(text_of(&r2)));
    render_while_calling(c);
}

/// An Iray render to a file, 160x120 and at most 20 s (DirectToFile; @IMAGE@ is the file).
const RENDER: &str = r#"
var rm = App.getRenderMgr();
var iray = rm.findRenderer("DzIrayRenderer");
if (iray) { rm.setActiveRenderer(iray); }
function holders() {
    var list = [];
    var els = rm.getRenderElementObjects ? rm.getRenderElementObjects() : [];
    for (var i = 0; i < els.length; i++) { list.push(els[i]); }
    var r = rm.getActiveRenderer();
    if (r && r.getPropertyHolder && r.getPropertyHolder()) { list.push(r.getPropertyHolder()); }
    return list;
}
function find(name) {
    var hs = holders();
    for (var i = 0; i < hs.length; i++) {
        var ps = hs[i].getPropertyList ? hs[i].getPropertyList() : [];
        for (var j = 0; j < ps.length; j++) { if (ps[j].getName() === name) { return ps[j]; } }
    }
    return null;
}
var set = {};
[["Max Samples", 100], ["Max Time", 20], ["Rendering Quality Enable", false], ["Constrain Proportions", false]]
    .forEach(function (w) { var p = find(w[0]); if (p) { if (p.inherits("DzBoolProperty")) { p.setBoolValue(w[1]); } else { p.setValue(w[1]); } set[w[0]] = true; } });
var size = find("Pixel Size");
if (size) { size.setValue(new Point(160, 120)); }
var opts = rm.getRenderOptions();
opts.renderImgToId = DzRenderOptions.DirectToFile;
opts.renderImgFilename = "@IMAGE@";
try { opts.renderViewport = false; } catch (e) {}
try { opts.isCurrentFrameRender = true; } catch (e) {}
var t = Date.now();
var ok = rm.doRender(opts);
({renderer: String(rm.getActiveRenderer().className()), set: set, ok: ok, seconds: (Date.now() - t) / 1000,
  written: new DzFileInfo("@IMAGE@").exists()})
"#;

fn render_while_calling(c: &mut DazCheck) {
    // rules D2 and M13: a tool that keeps Daz Studio's main thread (an Iray render) leaves the presence fresh
    // and busy; a second call meanwhile waits for it, then runs or is refused, never lost; Daz answers again afterwards
    let image = c.run.join("render.png").display().to_string().replace('\\', "/");
    let code = RENDER.replace("@IMAGE@", &image);
    let mut updates: Vec<(f64, Value, Value)> = Vec::new();
    let mut busy_at: Option<f64> = None;
    let check: &DazCheck = c;
    let (render, second) = std::thread::scope(|s| {
        let mut second = None;
        let thread = s.spawn(|| {
            let (r, seconds) = check.tool_with("run_daz_script", json!({"code": code}), 120.0);
            json!({"error": is_error(&r), "text": text_of(&r), "seconds": seconds})
        });
        let t0 = Instant::now();
        while !thread.is_finished() && t0.elapsed().as_secs_f64() < 110.0 {
            if let Some(p) = check.presence()
                && updates.last().is_none_or(|u| u.1 != p["updated"])
            {
                updates.push((round(t0.elapsed().as_secs_f64(), 2), p["updated"].clone(), p["busy"].clone()));
                if truthy(&p["busy"]) && busy_at.is_none() {
                    let at_s = t0.elapsed().as_secs_f64();
                    busy_at = Some(at_s);
                    second = Some(s.spawn(move || {
                        let (r, seconds) = check.tool("get_scene_summary", json!({"max_nodes": 5}));
                        json!({"error": is_error(&r), "text": clip(&text_of(&r), 200), "seconds": seconds,
                            "at": round(at_s, 2)})
                    }));
                }
            }
            sleep(0.05);
        }
        (thread.join().ok(), second.and_then(|t| t.join().ok()))
    });
    let gaps: Vec<f64> = updates.windows(2).map(|w| round(w[1].0 - w[0].0, 2)).collect();
    let largest = gaps.iter().copied().reduce(f64::max);
    let mut outcome = Map::new();
    if let Some(s) = &second {
        outcome.insert("second_call".into(), s.clone());
    }
    if let Some(r) = &render {
        outcome.insert("render".into(), r.clone());
    }
    outcome.insert("presence_updates".into(), json!(updates.iter().map(|u| json!([u.0, u.1, u.2])).collect::<Vec<_>>()));
    outcome.insert("largest_gap_s".into(), json!(largest));
    c.data.insert("render".into(), Value::Object(outcome));
    let second = second.unwrap_or(json!({}));
    let shown = |x: Option<f64>| x.map_or("None".into(), |v| v.to_string());
    c.check("busy while a tool keeps the main thread (rules D2 and M13)", busy_at.is_some(),
        json!(format!("busy after {} s; presence updates {}", shown(busy_at), updates.len())));
    c.check("presence stays fresh during the render (rule D2)", largest.is_none_or(|g| g < 7.0),
        json!(format!("largest gap {} s", shown(largest))));
    let refused = truthy(&get(&second, "error"));
    c.check("a second call during the render waits up to 10 s for it, then runs or is refused, not lost (rule M13)",
        (if refused { py_str(&get(&second, "text")).contains("正忙") } else { second.get("text").is_some() })
            && second.get("seconds").and_then(Value::as_f64).unwrap_or(99.0) < 15.0,
        second.clone());
    c.check("the render call itself comes back (no deadlock)", render.is_some(), render.unwrap_or(Value::Null));
    let p = wait_until(|| c.idle(), 180.0, 0.1);
    let (r, seconds) = c.tool("get_app_info", json!({}));
    c.check("Daz answers again after the render", p.is_some() && !is_error(&r), json!(format!("{seconds} s")));
    leftovers_check(c, "mailbox left clean after the render (rule M7)");
}

fn phase(c: &DazCheck) -> Option<String> {
    run_json(&c.run.join("phase.json")).and_then(|v| v.get("phase").map(py_str))
}

fn mode_cursor(c: &mut DazCheck) {
    // rule D2, driven by the job script, not by a tool (a script's busy cursor ends with the script: it belongs to
    // its DzScriptContext). The job script pumps events: first plain, then with the busy cursor, then clears it.
    let p = wait_until(|| if phase(c).as_deref() == Some("plain") { c.presence() } else { None }, 60.0, 0.1);
    if !c.check("presence while the job script pumps events", p.is_some(), json!(phase(c))) {
        return;
    }
    c.start_client();
    let plain_busy = truthy(&c.presence().or(p).expect("a presence")["busy"]);
    let (r, seconds) = c.tool_with("get_app_info", json!({}), 60.0);
    let plain = json!({"presence_busy": plain_busy, "error": is_error(&r), "text": clip(&text_of(&r), 200), "seconds": seconds});
    c.data.insert("plain".into(), plain.clone());
    // a tool started from inside another script's processEvents: it must come back (no deadlock), as the
    // presence said (not busy: it runs; busy: waited for, then refused)
    c.check("a call while another script pumps events comes back as the presence said (rule D2)",
        seconds < 15.0 && is_error(&r) == plain_busy, plain);
    let pump = c.job.get("pumpSeconds").and_then(Value::as_f64).unwrap_or(15.0);
    let busy = wait_until(
        || if phase(c).as_deref() == Some("cursor") { c.presence().filter(|q| truthy(&q["busy"])) } else { None },
        pump + 15.0, 0.1);
    let (r, seconds) = c.tool("get_app_info", json!({}));
    let t = text_of(&r);
    let cursor = json!({"presence_busy": busy.is_some(), "error": is_error(&r), "text": clip(&t, 200), "seconds": seconds});
    c.data.insert("cursor".into(), cursor.clone());
    c.check("the busy cursor makes the plugin busy; the call waits 10 s for it (rules D2, M13)",
        !plain_busy && busy.is_some() && is_error(&r) && t.contains("正忙") && (9.0..15.0).contains(&seconds), cursor);
    let (claimed, withdrawn) = unclaimed_request(c);
    c.check("a request is not claimed under the busy cursor (rule M13)", !claimed && withdrawn, json!([claimed, withdrawn]));
    let idle = wait_until(|| if phase(c).as_deref() == Some("done") { c.idle() } else { None }, pump + 30.0, 0.1);
    let (r, seconds) = c.tool("get_app_info", json!({}));
    c.check("calls work again after the busy cursor cleared", idle.is_some() && !is_error(&r),
        json!(format!("{seconds} s")));
    leftovers_check(c, "mailbox left clean (rule M7)");
}

fn mode_off(c: &mut DazCheck) {
    // rule D1: ROPEWAY_LISTEN=0 writes no presence and claims nothing
    let done = wait_until(|| c.run.join("done.json").exists().then_some(()), 60.0, 0.1).is_some();
    sleep(5.0); // the plugin's first ticks would have written its presence by now
    let listing = match fs::read_dir(&c.root) {
        Ok(entries) => {
            let mut names: Vec<String> = entries.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
            names.sort();
            json!(names)
        }
        Err(_) => json!("no mailbox folder"),
    };
    c.check("no presence (rule D1)", done && !c.root.join("presence").exists(), listing);
    let (claimed, withdrawn) = unclaimed_request(c);
    c.check("a request is never claimed (rule D1)", !claimed && withdrawn, json!([claimed, withdrawn]));
    c.start_client();
    let (r, seconds) = c.tool("get_app_info", json!({}));
    c.check("the server says nobody listens, at once", is_error(&r) && seconds < 5.0,
        json!(format!("{} ({seconds} s)", text_of(&r))));
}

/// A presence's busy_reason, or an empty object.
fn reason_of(p: &Value) -> Value {
    match p.get("busy_reason") {
        Some(v) if truthy(v) => v.clone(),
        _ => json!({}),
    }
}

fn mode_modal(c: &mut DazCheck) {
    // rules D2 and M13: a modal dialog makes the plugin busy; requests wait unclaimed; calls are refused
    let p = wait_until(|| c.presence(), 120.0, 0.1);
    if !c.check("presence", p.is_some(), p.unwrap_or(Value::Null)) {
        return;
    }
    let busy = wait_until(|| c.presence().filter(|q| truthy(&q["busy"])), 120.0, 0.1);
    let ours = c.run.join("done.json").exists();
    // in the record from here on, so that a check that crashes keeps what it saw
    c.data.insert("modal".into(), json!({"busy_seen": busy.is_some(), "our_dialog": ours,
        "first_reason": busy.as_ref().map_or(Value::Null, |b| get(b, "busy_reason"))}));
    modal_steps(c, busy.is_some(), ours);
}

fn note(c: &mut DazCheck, key: &str, value: Value) {
    c.data["modal"][key] = value;
}

fn modal_steps(c: &mut DazCheck, busy: bool, ours: bool) {
    let title = json!(MODAL_TITLE);
    let which = if ours { "the test's own dialog" } else { "a dialog before the test's (not answered)" };
    if !c.check("busy while a modal dialog is open (rule D2)", busy, json!(which)) {
        return;
    }
    if ours {
        // rules D2 and M13: the presence names the dialog (another one, such as Daz Studio's welcome, would show
        // under its own title in the record)
        let mine = wait_until(|| c.presence().filter(|q| reason_of(q).get("title") == Some(&title)), 30.0, 0.1);
        let reason = reason_of(&mine.or_else(|| c.presence()).unwrap_or(json!({})));
        note(c, "busy_reason", reason.clone());
        let text = py_str(&get(&reason, "text"));
        let lines: Vec<&str> = text.split('\n').collect();
        let buttons = reason.get("buttons").and_then(Value::as_array).cloned().unwrap_or_default();
        let ok = get(&reason, "kind") == "dialog"
            && get(&reason, "title") == title
            && MODAL_LINES.iter().all(|l| lines.contains(l))
            && MODAL_BUTTONS.iter().all(|b| buttons.contains(&json!(b)));
        c.check("the presence says which dialog waits: title, text, buttons (rules D2 and M13)", ok, reason);
    }
    c.start_client();
    let (r, seconds) = c.tool("get_app_info", json!({}));
    let t = text_of(&r);
    c.check("a call during the dialog is refused at once (rule M13)", is_error(&r) && t.contains("正忙") && seconds < 3.0,
        json!(format!("{t} ({seconds} s)")));
    if ours {
        let ok = t.contains(&format!("\"{MODAL_TITLE}\""))
            && MODAL_BUTTONS.iter().all(|b| t.contains(&format!("\"{b}\"")))
            && t.contains("在 DAZ Studio 里自己处理");
        c.check("the refusal quotes the dialog and says the user answers it in Daz Studio (rule M13)", ok, json!(t));
    }
    let (claimed, withdrawn) = unclaimed_request(c);
    c.check("a request is not claimed during the dialog (rule M13)", !claimed && withdrawn, json!([claimed, withdrawn]));
    if !ours {
        note(c, "note", json!("a dialog the test did not open stayed open; left for the user"));
        return;
    }
    // the test's dialog closes itself: the presence must move on from it, to idle, or to a dialog of Daz Studio's
    // own that came up next (its welcome, the user's choice: never answered here; measured 2026-12-08)
    let wait = c.job.get("modalSeconds").and_then(Value::as_f64).unwrap_or(30.0) + 60.0;
    let moved = wait_until(
        || c.presence().filter(|q| !truthy(&q["busy"]) || reason_of(q).get("title") != Some(&title)), wait, 0.1);
    let (r, seconds) = c.tool("get_app_info", json!({}));
    let other = moved.as_ref().map_or(json!({}), reason_of);
    let t = text_of(&r);
    if moved.as_ref().is_some_and(|m| truthy(&m["busy"])) && get(&other, "kind") == "dialog" {
        note(c, "next_dialog", other.clone());
        note(c, "note", json!("Daz Studio's own dialog came up after the test's and stayed open; left for the user"));
        c.check("after the dialog closed the presence names the next one, Daz Studio's own, and calls are refused \
                 naming it (rules D2 and M13)",
            is_error(&r) && t.contains(&format!("\"{}\"", py_str(&get(&other, "title")))),
            json!(format!("{} ({seconds} s)", clip(&t, 300))));
    } else {
        c.check("calls work again after the dialog closed",
            moved.as_ref().is_some_and(|m| !truthy(&m["busy"])) && !is_error(&r), json!(format!("{seconds} s")));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_node_is_of_the_kind_daz_gives_it() {
        let node = |classes: &[&str], object: bool| {
            let mut is_a = Map::new();
            for c in ["DzBone", "DzLight", "DzCamera", "DzSkeleton", "DzGroupNode"] {
                is_a.insert(c.into(), json!(classes.contains(&c)));
            }
            json!({"is_a": is_a, "has_object": object})
        };
        // a light is also a camera in Daz Studio: told apart first
        assert_eq!(expected_kind(&node(&["DzLight", "DzCamera"], false)), "light");
        assert_eq!(expected_kind(&node(&["DzCamera"], false)), "camera");
        assert_eq!(expected_kind(&node(&["DzBone"], true)), "bone");
        assert_eq!(expected_kind(&node(&["DzSkeleton"], true)), "figure");
        assert_eq!(expected_kind(&node(&["DzGroupNode"], false)), "group");
        assert_eq!(expected_kind(&node(&[], true)), "prop");
        assert_eq!(expected_kind(&node(&[], false)), "node");
    }

    #[test]
    fn the_plugin_lists_the_daz_tools_the_app_runs() {
        let tools = app_tools();
        assert!(tools.contains(&json!("get_scene_summary")) && tools.contains(&json!("run_daz_script")), "{tools:?}");
        assert!(!tools.contains(&json!("list_instances")), "a server tool: {tools:?}");
        let mut sorted = tools.clone();
        sorted.sort_by(crate::live::py_cmp);
        assert_eq!(tools, sorted);
    }
}
