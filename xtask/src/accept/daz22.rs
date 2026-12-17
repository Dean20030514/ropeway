// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 22 [--repo-scripts]`: plan item 22's acceptance, Daz side, in an isolated Daz Studio
//! instance (heavy: one Daz run with Genesis 9). Ported from tests/daz/accept_item22.py and check_item22.py (plan
//! item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem22, removed afterwards) with Daz's prompts on, so a dialog set_surface would bring up (a missing map file) is
//! met for real, and with tests/daz/item22_scene.dsa (ops state, undo, search, props, surfaces: what Daz Studio reads
//! itself, through other calls than the tool script's) and the check `accept daz-check 22`. The check loads Genesis 9
//! and the G9 Base Shirt fitted to it from the user's content library (read only) and checks plan item 22's tools
//! against what Daz Studio reads:
//!   1. find_properties (rule D18): {query: smile} over the default scope gives Daz Studio's own count of the nodes
//!      and matches, rows as Daz Studio reads them, morph dials as <modifier>/Value; per node every match (hidden ones
//!      with include_hidden), the same addresses and labels as get_node_details' filter; include_hidden adds what Daz
//!      Studio counts as hidden; only_changed is empty, then lists exactly the dial set_properties changed, then empty
//!      again after one undo; a bone (Genesis 9's l_forearm) with {query: bend} gives its Bend rotation; max_results
//!      cuts and says so.
//!   2. addresses (rules D8 and D17): two dial addresses into one set_properties call move those two dials (a third
//!      stays), find_properties reads them back, one undo restores both; "Value" alone is refused by set_properties
//!      and set_keyframes with an example address; set_keyframes keys both dials in one call, one undo takes both keys
//!      back; one address named twice is refused.
//!   3. set_surface (rule D19): the listing of Genesis 9's surfaces in Daz Studio's order with their shaders, Body's
//!      values as Daz Studio reads them; Glossy Roughness 0.3 and Diffuse Color [1, 0.2, 0.2] on Body, one undo
//!      restores both; a map from a PNG the check writes into the run folder on Body's Displacement Strength, then
//!      {map: null}, each one undo step; a missing map file is invalid_arguments with no dialog (the presence never
//!      says dialog, is not busy after it, the next call works) and nothing changed; an unknown surface or property
//!      likewise.
//!
//! A failed step is recorded and the next one runs (start and prepare excepted). Afterwards, with Daz closed: the
//! scene script served the check and cleared the scene, the real profile and DazScriptServer's settings and token file
//! are unchanged or put back, the instance folder and key are gone, this run's Daz Studio is closed, and nothing in a
//! content directory Daz mapped (and the two default libraries) was created or changed since the run began (a root
//! folder's own modification time is a note: Daz Studio touches it at start). Daz Studios other sessions start or stop
//! meanwhile are notes, not failures. Daz's own welcome (sign-in) wizard is left unanswered: daz-run then kills this
//! instance after 90 s. --repo-scripts runs the repository's tool script (DBMCP_SCRIPTS) instead of the DLL's built-in
//! copy (not for the final acceptance). Writes work/daz-runs/item22-<time>.json; exit 0 = everything passed, 3 = a
//! Daz is open.

use super::daz::{Called, DazCheck, SetOnDrop, Step, Stop, app_tools, changed_since, daz_pids, drive, libraries,
    plugin_is_this_build, record_start, run_steps_with};
use super::daz4a::{FIGURE, SHIRT, ours};
use crate::live::{at, clip, get, is_error, normcase, panic_text, py_eq, py_str, read_json, round, text_of, truthy,
    wait_until};
use crate::util;
use flate2::Compression;
use flate2::write::ZlibEncoder;
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::fs;
use std::io::Write;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::Path;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant, SystemTime};

const USAGE: &str = "usage: cargo xtask accept daz 22 [--repo-scripts]";
const THEN_SECONDS: u32 = 1200;
const FIGURE_NODE: &str = "Genesis9";
const BONE: &str = "Genesis9/l_forearm";
const WORD: &str = "smile";
const HIDDEN_WORDS: [&str; 4] = ["smile", "corrective", "jcm", "cbs"]; // the first with hidden matches shows include_hidden at work
const NUMERIC: [&str; 6] = ["float", "int", "enum", "bool", "color", "float_color"]; // what find_properties searches
const PER_NODE: usize = 100; // max_results of exact comparisons: rows of about 200 characters stay under S13's 40,000
const DEFAULT_MAX: f64 = 50.0; // find_properties' default max_results
const FRAME: i64 = 6;
const SURFACE: &str = "Body";
// Iray Uber on all seven of Genesis 9's surfaces, mappable, no map on the base figure (DazBlenderBridge's
// platform-facts.md, "Daz: displacement maps")
const MAP_PROPERTY: &str = "Displacement Strength";
const WATCH: [(&str, &str); 5] = [("Body", "Glossy Roughness"), ("Body", "Diffuse Color"), ("Body", MAP_PROPERTY),
    ("Head", "Glossy Roughness"), ("Head", "Diffuse Color")];
const ESSENTIAL: [&str; 2] = ["start", "prepare"]; // a failure there stops the run; in other steps it is recorded
const TOL: f64 = 1e-3;
static NULL: Value = Value::Null;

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
    let since = SystemTime::now() - Duration::from_secs(2);
    let mut record = record_start(Some(repo_scripts), &digest);
    record.insert("checks".into(), json!([]));
    record.insert("notes".into(), json!([]));
    let before: Vec<u32> = daz_pids().into_iter().collect();
    record.insert("dazes_before".into(), json!(before));
    let mut flags = vec!["--prompts"];
    if repo_scripts {
        flags.push("--repo-scripts");
    }
    let job = json!({"serveSeconds": THEN_SECONDS + 300});
    let mut d = match drive(record, "22", "item22_scene.dsa", "Item22", &job, THEN_SECONDS, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    for n in get(&d.inner, "notes").as_array().cloned().unwrap_or_default() {
        d.note(&py_str(&n));
    }
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script served the check and stopped when told (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")), result.clone());
    // Closing may still be killed: with prompts on, a new instance shows Daz Studio's welcome (sign-in) wizard once
    // the startup script ends, and nothing here answers it (item 4a). What the tools left must not be what keeps Daz
    // open: the cleared scene has nothing to save.
    let closed = get(&d.summary, "closed");
    d.record.insert("closed".into(), closed.clone());
    d.check("nothing left to save when Daz closes (the scene script cleared the scene)",
        truthy(&result) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)),
        json!({"scene": result, "closed": closed}));
    d.cleanup_checks("real Daz profile and DazScriptServer settings and token unchanged or put back");
    let new_items = get(&d.summary, "newItems");
    d.record.insert("new_items".into(), new_items.clone());
    if truthy(&new_items) {
        d.note(&format!("Daz profile folders or keys that appeared meanwhile, not this run's (other sessions; left \
            alone): {new_items}"));
    }

    let content_dirs = get(&get(&d.inner, "record"), "content_dirs").as_array().cloned().unwrap_or_default();
    let mut dirs: Vec<String> = Vec::new();
    for dir in content_dirs.iter().map(py_str).chain(libraries()) {
        if !dirs.contains(&dir) {
            dirs.push(dir);
        }
    }
    let t = Instant::now();
    let changed = changed_since(&dirs, since);
    d.record.insert("content_check".into(), json!({"folders": dirs, "entries": changed.count,
        "seconds": round(t.elapsed().as_secs_f64(), 1), "unreadable": first(&changed.unreadable, 20),
        "written": first(&changed.found, 50)}));
    // Daz Studio touches the root of each content directory when it starts (measured 2026-12-08, item 19): a root's
    // own time is a note; anything created or changed below a root fails the check
    let roots: HashSet<String> = dirs.iter().map(|x| absolute_case(x)).collect();
    let (touched, below): (Vec<String>, Vec<String>) =
        changed.found.iter().cloned().partition(|p| roots.contains(&absolute_case(p)));
    if !touched.is_empty() {
        d.note(&format!("content directory roots whose own modification time changed (Daz Studio does this at \
            start; nothing below them was created or changed unless the check above says so): {touched:?}"));
    }
    d.check("nothing in the content directories Daz Studio mapped (and the default libraries) was created or changed \
        since the run began", !content_dirs.is_empty() && below.is_empty(),
        json!({"written": first(&below, 20), "total": below.len(), "roots_touched": touched, "folders": dirs,
            "entries": changed.count}));
    let pid = get(&d.summary, "dazPid");
    let others: Vec<u32> = daz_pids().into_iter().filter(|p| Some(i64::from(*p)) != pid.as_i64()).collect();
    d.record.insert("dazes_after".into(), json!(others));
    if others != before {
        d.note(&format!("Daz Studios this run did not start, before and after the run (other sessions; never \
            touched): {} then {}", py_list(&before), py_list(&others)));
    }
    let still = pid.as_i64().is_some_and(|p| daz_pids().iter().any(|q| i64::from(*q) == p));
    d.check("this run's Daz Studio is closed", truthy(&pid) && !still, json!({"pid": pid, "closed": closed}));
    d.finish("item22", "item 22 acceptance, Daz side")
}

/// Python's normcase(abspath(path)).
fn absolute_case(path: &str) -> String {
    normcase(&std::path::absolute(path).map_or_else(|_| path.to_string(), |p| p.display().to_string()))
}

/// Python's repr of a list of numbers.
fn py_list(ids: &[u32]) -> String {
    format!("[{}]", ids.iter().map(u32::to_string).collect::<Vec<_>>().join(", "))
}

fn first<T: Clone + Into<Value>>(items: &[T], n: usize) -> Value {
    Value::Array(items.iter().take(n).cloned().map(Into::into).collect())
}

// ---------------------------------------------------------------- helpers of the check

fn close(a: &Value, b: &Value, tol: f64) -> bool {
    matches!((a.as_f64(), b.as_f64()), (Some(x), Some(y)) if (x - y).abs() <= tol)
}

fn close3(a: &Value, b: &Value, tol: f64) -> bool {
    match (a.as_array(), b.as_array()) {
        (Some(x), Some(y)) => x.len() == 3 && y.len() == 3 && x.iter().zip(y).all(|(p, q)| close(p, q, tol)),
        _ => false,
    }
}

/// A surface colour as Daz Studio holds it, as linear 0-1: an 8-bit colour converted with gamma 2.2, Daz Studio's
/// own conversion (measured 2026-12-08).
fn colour_of(row: &Value) -> Value {
    match row.get("color255") {
        Some(c) if !c.is_null() => Value::Array(
            c.as_array().into_iter().flatten().map(|v| json!((v.as_f64().unwrap_or(f64::NAN) / 255.0).powf(2.2))).collect(),
        ),
        _ => get(row, "value"),
    }
}

fn same_path(a: &Value, b: &Value) -> bool {
    truthy(a) && truthy(b) && normcase(&py_str(a)) == normcase(&py_str(b))
}

/// Two of Daz Studio's reads of one surface property are the same: found, value, colour and map.
fn same_read(a: &Value, b: &Value) -> bool {
    let tol = 1e-6;
    if !py_eq(&get(a, "found"), &get(b, "found")) || !py_eq(&get(a, "color255"), &get(b, "color255")) {
        return false;
    }
    let (ma, mb) = (get(a, "map"), get(b, "map"));
    if ma.is_null() != mb.is_null() || (truthy(&ma) && !same_path(&ma, &mb)) {
        return false;
    }
    let (va, vb) = (get(a, "value"), get(b, "value"));
    if va.is_array() || vb.is_array() {
        return close3(&va, &vb, tol);
    }
    py_eq(&va, &vb) || close(&va, &vb, tol)
}

/// A small RGB PNG: the map set_surface sets.
fn write_png(path: &Path) {
    const SIZE: u32 = 8;
    fn chunk(kind: &[u8], body: &[u8]) -> Vec<u8> {
        let both = [kind, body].concat();
        let mut out = (body.len() as u32).to_be_bytes().to_vec();
        out.extend_from_slice(&both);
        out.extend_from_slice(&crate::zip::crc32(&both).to_be_bytes());
        out
    }
    let mut rows = Vec::new();
    for y in 0..SIZE {
        rows.push(0);
        for x in 0..SIZE {
            rows.extend([(x * 255 / (SIZE - 1)) as u8, (y * 255 / (SIZE - 1)) as u8, 128]);
        }
    }
    let mut z = ZlibEncoder::new(Vec::new(), Compression::default());
    z.write_all(&rows).expect("compressing in memory");
    let idat = z.finish().expect("compressing in memory");
    let ihdr = [&SIZE.to_be_bytes()[..], &SIZE.to_be_bytes(), &[8, 2, 0, 0, 0]].concat();
    let data = [&b"\x89PNG\r\n\x1a\n"[..], &chunk(b"IHDR", &ihdr), &chunk(b"IDAT", &idat), &chunk(b"IEND", b"")].concat();
    fs::write(path, data).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

/// Python's repr of a value, for a detail.
fn repr(v: &Value) -> String {
    match v {
        Value::String(s) => format!("'{s}'"),
        other => py_str(other),
    }
}

/// How a find_properties row differs from Daz Studio's own read of that property (item22_scene.dsa search).
fn row_differences(row: &Value, daz: Option<&Value>) -> Vec<String> {
    let Some(daz) = daz else { return vec!["not among Daz Studio's own matches".into()] };
    let mut out = Vec::new();
    for k in ["label", "type"] {
        if !py_eq(&get(row, k), at(daz, k)) {
            out.push(format!("{k} {} vs {}", repr(&get(row, k)), repr(at(daz, k))));
        }
    }
    if truthy(&get(row, "hidden")) != truthy(at(daz, "hidden")) {
        out.push(format!("hidden {} vs {}", py_str(&get(row, "hidden")), py_str(at(daz, "hidden"))));
    }
    if at(daz, "type") == "float" || at(daz, "type") == "int" {
        for k in ["value", "default"] {
            if !close(&get(row, k), at(daz, k), TOL) {
                out.push(format!("{k} {} vs {}", py_str(&get(row, k)), py_str(at(daz, k))));
            }
        }
    }
    out
}

/// A property row with what rule S20 leaves out put back: the type float, the default equal to the value.
fn unlean(mut row: Value) -> Value {
    if let Some(o) = row.as_object_mut() {
        o.entry("type").or_insert_with(|| json!("float"));
        if let Some(v) = o.get("value").cloned() {
            o.entry("default").or_insert(v);
        }
    }
    row
}

/// A get_node_details row's address, as find_properties gives it (rule D8).
fn address_of(row: &Value) -> Value {
    if truthy(&get(row, "owner")) {
        json!(format!("{}/{}", py_str(&get(row, "owner")), py_str(&get(row, "name"))))
    } else {
        get(row, "name")
    }
}

/// A value to set a dial to: `want` within its limits, away from its value now.
fn target(row: &Value, want: f64) -> f64 {
    let (lo, hi) = (get(row, "min").as_f64(), get(row, "max").as_f64());
    let mut v = match (lo, hi) {
        (Some(lo), Some(hi)) => hi.min(lo.max(want)),
        _ => want,
    };
    let now = get(row, "value").as_f64().unwrap_or(0.0);
    if (v - now).abs() < 0.05 {
        v = match (lo, hi) {
            (Some(lo), Some(hi)) => (lo + hi) / 2.0,
            _ => now + want,
        };
    }
    round(v, 4)
}

/// Python's `x.get("raw", x.get(other))`.
fn raw_or(row: &Value, other: &str) -> Value {
    row.get("raw").cloned().unwrap_or_else(|| get(row, other))
}

/// `{k: row.get(k) for k in keys}`
fn pick(row: &Value, keys: &[&str]) -> Value {
    Value::Object(keys.iter().map(|k| (k.to_string(), get(row, k))).collect())
}

/// `v[key]` as a list (empty when it is none).
fn list_of(v: &Value, key: &str) -> Vec<Value> {
    get(v, key).as_array().cloned().unwrap_or_default()
}

fn ix(items: &[Value], i: usize) -> &Value {
    items.get(i).unwrap_or(&NULL)
}

/// `{key: value}` with a key that is not a literal.
fn one(key: &str, value: Value) -> Value {
    let mut m = Map::new();
    m.insert(key.into(), value);
    Value::Object(m)
}

/// A read of one surface property by "<surface>/<property>".
fn rd<'a>(reads: &'a Map<String, Value>, key: &str) -> &'a Value {
    reads.get(key).unwrap_or(&NULL)
}

/// The raw values of props rows.
fn raws(rows: &[Value]) -> Value {
    Value::Array(rows.iter().map(|r| at(r, "raw").clone()).collect())
}

fn keys_of(rows: &[Value]) -> Value {
    Value::Array(rows.iter().map(|r| at(r, "keys").clone()).collect())
}

/// Python's `d or text[:n]`, for a detail.
fn shown(c: &Called, n: usize) -> Value {
    c.data.clone().filter(truthy).unwrap_or_else(|| json!(clip(&c.text, n)))
}

fn or_text(v: &Value, text: &str, n: usize) -> Value {
    if truthy(v) { v.clone() } else { json!(clip(text, n)) }
}

/// `str(row.get("property", ""))`
fn prop_str(row: &Value) -> String {
    row.get("property").map_or(String::new(), py_str)
}

fn results(d: &Value) -> Vec<Value> {
    list_of(d, "results")
}

/// The address of the first `e.g. "<...>/Value"` in a message (Python's re.search(r'e\.g\. "([^"]+/Value)"')).
fn example(text: &str) -> Option<String> {
    let mut rest = text;
    while let Some(i) = rest.find("e.g. \"") {
        let after = &rest[i + 6..];
        if let Some(j) = after.find('"') {
            let inner = &after[..j];
            if inner.len() > "/Value".len() && inner.ends_with("/Value") {
                return Some(inner.to_string());
            }
        }
        rest = &rest[i + 1..];
    }
    None
}

/// Each change of the presence's busy state until `stop`: [seconds, busy, busy_reason kind, title].
fn watch(path: &Path, stop: &AtomicBool, seen: &Mutex<Vec<Value>>) {
    let mut last = Value::Null;
    let t0 = Instant::now();
    while !stop.load(Ordering::Relaxed) {
        if let Some(p) = read_json(path).filter(truthy) {
            let reason = get(&p, "busy_reason");
            let now = json!([get(&p, "busy"), get(&reason, "kind"), get(&reason, "title")]);
            if now != last {
                let mut row = vec![json!(round(t0.elapsed().as_secs_f64(), 2))];
                row.extend(now.as_array().into_iter().flatten().cloned());
                seen.lock().unwrap().push(Value::Array(row));
                last = now;
            }
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}

// ---------------------------------------------------------------- the check (inside daz-run)

#[derive(Default)]
struct S22 {
    png: String,
    missing: String,
    dazes: Vec<u32>,
    g9: Value,
    arm: Value,
    dials: Vec<Value>,
    /// The default-scope find_properties {query: smile}.
    full: Value,
}

type StepFn = fn(&mut DazCheck, &mut S22) -> Step;

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "22", setup, |c, s| {
        let steps: [(&str, StepFn); 15] = [("start", start), ("prepare", prepare), ("find_scope", find_scope),
            ("find_details", find_details), ("hidden_words", hidden_words), ("bone", bone), ("cut", cut),
            ("only_changed", only_changed), ("round_trip", round_trip), ("refuse_value", refuse_value),
            ("keyframes", keyframes), ("surface_list", surface_list), ("surface_change", surface_change),
            ("surface_map", surface_map), ("surface_refusals", surface_refusals)];
        for (name, step) in steps {
            let what = match catch_unwind(AssertUnwindSafe(|| step(c, s))) {
                Ok(Ok(())) => continue,
                Ok(Err(Stop(why))) => why, // a failed step's own check is already recorded
                Err(payload) => panic_text(&*payload),
            };
            if ESSENTIAL.contains(&name) {
                return Err(Stop(format!("{name}: {what}")));
            }
            c.check(&format!("{name}: the rest of this step skipped"), false, json!(what));
        }
        Ok(())
    }, others)
}

fn setup(c: &mut DazCheck) -> S22 {
    c.notes = Some(Vec::new());
    let inputs = util::slashes(&c.run.join("in"));
    fs::create_dir_all(&inputs).expect("the run's input folder");
    let pid = c.pid;
    S22 { png: format!("{inputs}/map22.png"), missing: format!("{inputs}/no such map.png"),
        dazes: daz_pids().into_iter().filter(|p| i64::from(*p) != pid).collect(), ..S22::default() }
}

/// Daz Studios this run did not start, before and after: notes.
fn others(c: &mut DazCheck, s: &S22) {
    let pid = c.pid;
    let now: Vec<u32> = daz_pids().into_iter().filter(|p| i64::from(*p) != pid).collect();
    c.data.insert("other_dazes_at_end".into(), json!(now));
    if now != s.dazes {
        c.note(&format!("Daz Studios this run did not start changed meanwhile (other sessions; never touched): {} then \
            {}", py_list(&s.dazes), py_list(&now)));
    }
}

/// One tool call, with find_properties' and get_node_details' data as the checks below read it: the rows grouped by
/// node (rule S20) one list again, each with its node, and what S20 leaves out put back.
fn tool(c: &mut DazCheck, name: &str, args: Value, timeout_s: f64) -> Called {
    let mut called = c.called(name, args, timeout_s);
    if let Some(Value::Object(d)) = called.data.as_mut() {
        if name == "find_properties" {
            let mut rows = Vec::new();
            for g in d.get("results").and_then(Value::as_array).into_iter().flatten() {
                for row in g.get("properties").and_then(Value::as_array).into_iter().flatten() {
                    let mut row = row.clone();
                    if let Some(o) = row.as_object_mut() {
                        o.insert("node".into(), get(g, "node"));
                    }
                    rows.push(unlean(row));
                }
            }
            d.insert("results".into(), Value::Array(rows));
            d.entry("truncated").or_insert(json!(false));
        } else if name == "get_node_details" && d.contains_key("properties") {
            let props: Vec<Value> =
                d["properties"].as_array().into_iter().flatten().cloned().map(unlean).collect();
            let shown = props.len();
            d.insert("properties".into(), Value::Array(props));
            d.insert("properties_shown".into(), json!(shown));
            d.entry("properties_matched").or_insert(json!(shown));
        }
    }
    called
}

/// find_properties' data; a call that gives no results list stops the step.
fn find(c: &mut DazCheck, args: Value, what: &str) -> Result<Value, Stop> {
    let r = tool(c, "find_properties", args.clone(), 90.0);
    let ok = r.data.as_ref().is_some_and(|d| d.is_object() && d["results"].is_array());
    c.must(&format!("find_properties answers {what}"), ok, json!({"args": args, "got": clip(&r.text, 400)}))?;
    Ok(r.data.unwrap_or_default())
}

/// Daz Studio's own matches (item22_scene.dsa search), with the rows by "<path> <address>" and the node paths by id.
struct Search {
    got: Value,
    by: Map<String, Value>,
    paths: HashMap<i64, String>,
}

fn id_of(v: &Value) -> Option<i64> {
    v.as_i64().or_else(|| v.as_f64().map(|f| f as i64))
}

fn search(c: &mut DazCheck, words: &[&str], hidden: bool, ids: Option<Vec<Value>>) -> Result<Search, Stop> {
    let mut fields = json!({"words": words, "hidden": hidden});
    if let Some(ids) = ids {
        fields["ids"] = json!(ids);
    }
    let got = c.daz("search", fields)?;
    let mut by = Map::new();
    let mut paths = HashMap::new();
    for r in at(&got, "rows").as_array().into_iter().flatten() {
        by.insert(format!("{} {}", py_str(at(r, "path")), py_str(at(r, "address"))), r.clone());
        if let Some(id) = id_of(at(r, "id")) {
            paths.insert(id, py_str(at(r, "path")));
        }
    }
    for pair in at(&got, "scope").as_array().into_iter().flatten() {
        if let Some(id) = id_of(&pair[0]) {
            paths.insert(id, py_str(&pair[1]));
        }
    }
    Ok(Search { got, by, paths })
}

/// '<node path> <address>' of a find_properties row ('#<id>' given for a path two nodes share).
fn key(row: &Value, paths: &HashMap<i64, String>) -> String {
    let mut node = row.get("node").map_or(String::new(), py_str);
    if let Some(digits) = node.strip_prefix('#')
        && !digits.is_empty()
        && digits.chars().all(|ch| ch.is_ascii_digit())
        && let Some(path) = digits.parse::<i64>().ok().and_then(|n| paths.get(&n))
    {
        node = path.clone();
    }
    format!("{node} {}", py_str(&get(row, "property")))
}

/// The rows of `rows` that differ from Daz Studio's own reads, by key.
fn differing(rows: &[Value], scene: &Search) -> Map<String, Value> {
    let mut wrong = Map::new();
    for r in rows {
        let k = key(r, &scene.paths);
        let x = row_differences(r, scene.by.get(&k));
        if !x.is_empty() {
            wrong.insert(k, json!(x));
        }
    }
    wrong
}

/// Daz Studio's read of these dials of Genesis 9 (item22_scene.dsa props).
fn props(c: &mut DazCheck, s: &S22, rows: &[Value]) -> Result<Value, Stop> {
    let items: Vec<Value> = rows.iter().map(|r| json!({"id": s.g9, "address": at(r, "property")})).collect();
    c.daz("props", json!({"items": items}))
}

/// (load_content's data or None, its text); a slow load is followed through wait_for_job (rule S17).
fn load(c: &mut DazCheck, args: Value) -> (Option<Value>, String) {
    let r = tool(c, "load_content", args, 120.0).r;
    let r = c.follow(r);
    let text = text_of(&r);
    let d = if is_error(&r) { None } else { serde_json::from_str(&text).ok() };
    (d, text)
}

/// `(d or {}).get("added") or []`
fn added_of(d: &Option<Value>) -> Vec<Value> {
    d.as_ref().map(|d| list_of(d, "added")).unwrap_or_default()
}

fn d_or_text(d: &Option<Value>, text: &str, n: usize) -> Value {
    d.clone().filter(truthy).unwrap_or_else(|| json!(clip(text, n)))
}

/// One undo of `tool`'s step (rule D6); none when the last step is another's (a failed call made none), so a failure
/// never undoes the loads.
fn undo(c: &mut DazCheck, tool: &str) -> Result<Value, Stop> {
    let caption = at(&c.daz("state", json!({}))?, "undo_caption").clone();
    if caption != ours(tool).as_str() {
        return Ok(json!({"before": caption, "after": caption, "skipped": true}));
    }
    c.daz("undo", json!({}))
}

/// ({"<surface>/<property>": Daz Studio's read} of WATCH, the whole answer).
fn reads(c: &mut DazCheck, s: &S22) -> Result<(Map<String, Value>, Value), Stop> {
    let read: Vec<Value> = WATCH.iter().map(|(sf, p)| json!({"surface": sf, "property": p})).collect();
    let got = c.daz("surfaces", json!({"id": s.g9, "read": read}))?;
    let by = at(&got, "read")
        .as_array()
        .into_iter()
        .flatten()
        .map(|r| (format!("{}/{}", py_str(at(r, "surface")), py_str(at(r, "property"))), r.clone()))
        .collect();
    Ok((by, got))
}

/// `((d or {}).get("changed") or [{}])[0]`
fn first_changed(d: &Called) -> Value {
    list_of(&d.d(), "changed").first().cloned().unwrap_or_else(|| json!({}))
}

// ---------------------------------------------------------------- steps

fn start(c: &mut DazCheck, s: &mut S22) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| at(p, "tools").clone());
    let has = |name: &str| tools.as_array().is_some_and(|t| t.iter().any(|x| x == name));
    let ok = p.is_some() && tools == Value::Array(app_tools()) && has("find_properties") && has("set_surface");
    c.must("presence lists the catalog's app tools, find_properties and set_surface among them: the plan item 22 \
        build is installed (rule D1)", ok, tools.clone())?;
    c.start_client();
    let listed = c.client().call("tools/list", json!({}), 90.0);
    let names: Vec<Value> =
        at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect();
    c.check("tools/list offers find_properties and set_surface (rule S9)",
        names.contains(&json!("find_properties")) && names.contains(&json!("set_surface")), json!(names));
    let info = tool(c, "get_app_info", Value::Null, 90.0);
    let dirs = get(&info.d(), "content_directories");
    let dirs = if truthy(&dirs) { dirs } else { json!([]) };
    c.data.insert("content_dirs".into(), dirs.clone());
    c.must("get_app_info lists the content directories (rule S15; the driver checks nothing was written there)",
        truthy(&dirs), json!(clip(&info.text, 300)))?;
    let state = c.daz("state", json!({}))?;
    c.data.insert("start".into(), state);
    c.data.insert("other_dazes_at_start".into(), json!(s.dazes));
    Ok(())
}

fn prepare(c: &mut DazCheck, s: &mut S22) -> Step {
    let (d, text) = load(c, json!({"path": FIGURE}));
    let added = added_of(&d);
    let paths: Vec<Value> = added.iter().map(|a| get(a, "path")).collect();
    c.must("load_content: Genesis 9 (rule D7)", paths == [json!(FIGURE_NODE)], d_or_text(&d, &text, 400))?;
    s.g9 = at(&added[0], "id").clone();
    let (d, text) = load(c, json!({"path": SHIRT, "target": FIGURE_NODE}));
    let added = added_of(&d);
    c.must("load_content: the G9 Base Shirt fitted to Genesis 9 (rule D7)",
        added.len() == 1 && added[0].get("path").map_or(String::new(), py_str).starts_with("Genesis9/"),
        d_or_text(&d, &text, 400))?;
    c.data.insert("shirt".into(), added[0].clone());
    let arm = tool(c, "get_node_details", json!({"node": BONE, "properties": "none"}), 90.0);
    c.must("the figure's own l_forearm is found (rule D3)", arm.ok() && get(&arm.d(), "kind") == "bone",
        shown(&arm, 300))?;
    s.arm = arm.d();
    let state = c.daz("state", json!({}))?;
    c.data.insert("loaded".into(), state);
    Ok(())
}

/// 1: the default scope, per node, and the dials the later steps use.
fn find_scope(c: &mut DazCheck, s: &mut S22) -> Step {
    let scene = search(c, &[WORD], false, None)?;
    let mut addresses: Vec<&String> = scene.by.keys().collect();
    addresses.sort();
    addresses.truncate(300);
    c.data.insert("daz_smile".into(), json!({"count": at(&scene.got, "count"), "nodes": at(&scene.got, "nodes"),
        "scope": at(&scene.got, "scope"), "addresses": addresses}));
    let d = find(c, json!({"query": WORD}), "{query: smile}")?;
    s.full = d.clone();
    let rows = results(&d);
    let wrong = differing(&rows, &scene);
    let find_default = pick(&d, &["found", "searched", "truncated", "note"]);
    c.data.insert("find_default".into(), find_default.clone());
    let (found, count) = (get(&d, "found"), at(&scene.got, "count"));
    let (n, f) = (rows.len() as f64, found.as_f64());
    let ok = py_eq(&get(&d, "searched"), at(&scene.got, "nodes"))
        && py_eq(&found, count)
        && count.as_f64().is_some_and(|x| x > 0.0)
        && f.is_some_and(|f| f >= n && n == f.min(DEFAULT_MAX))
        && py_eq(&get(&d, "truncated"), &json!(f.is_some_and(|f| f > DEFAULT_MAX)))
        && wrong.is_empty();
    let differ: Map<String, Value> = wrong.iter().take(10).map(|(k, v)| (k.clone(), v.clone())).collect();
    c.check("find_properties {query: smile}: searched and found are Daz Studio's own count of the figures with what \
        is fitted or parented to them (bones left out) and of their visible number properties with the word; the rows \
        (at most 50, truncated said) are those properties as Daz Studio reads them: label, type, value, default, \
        hidden (rule D18)", ok,
        json!({"tool": find_default, "daz": {"nodes": at(&scene.got, "nodes"), "count": count}, "rows": rows.len(),
            "differ": differ}));
    let visible = per_node(c, &scene, false);
    let hidden_scene = search(c, &[WORD], true, None)?;
    let hidden = per_node(c, &hidden_scene, true);
    // a node's own properties come first: 50 rows cut before Genesis 9's modifiers have none, its own list has
    let dials: Vec<Value> = rows
        .iter()
        .chain(&visible)
        .filter(|r| prop_str(r).ends_with("/Value"))
        .map(|r| at(r, "property").clone())
        .collect();
    let some: Vec<Value> = rows.iter().take(10).map(|r| get(r, "property")).collect();
    c.check("the results include morph dials, addressed <modifier>/Value (the 50 rows, or Genesis 9's own visible \
        list when they were cut before its modifiers) (rule D18)", !dials.is_empty(),
        json!({"dials": first(&dials, 10), "properties": some}));
    let candidates: Vec<Value> = visible
        .iter()
        .chain(&hidden)
        .filter(|r| {
            prop_str(r).ends_with("/Value") && get(r, "type") == "float" && !truthy(&get(r, "locked"))
                && !truthy(&get(r, "alias"))
        })
        .cloned()
        .collect();
    let mut seen = HashSet::new();
    for r in &candidates {
        let p = py_str(at(r, "property"));
        if !seen.contains(&p) && s.dials.len() < 3 {
            seen.insert(p);
            let mut dial = r.clone();
            dial["set"] = json!(target(r, if s.dials.is_empty() { 0.5 } else { 0.3 }));
            s.dials.push(dial);
        }
    }
    c.data.insert("dials".into(), json!(s.dials));
    let some: Vec<Value> = candidates.iter().take(10).map(|r| get(r, "property")).collect();
    c.must("Genesis 9 has two unlocked smile morph dials to change (visible ones first)", s.dials.len() >= 2,
        json!(some))
}

/// find_properties on each node with matches against Daz Studio's own matches there; Genesis 9's rows.
fn per_node(c: &mut DazCheck, scene: &Search, hidden: bool) -> Vec<Value> {
    let (mut mine, mut wrong, mut looked) = (Vec::new(), Map::new(), Map::new());
    let rows = list_of(&scene.got, "rows");
    for pair in at(&scene.got, "scope").as_array().into_iter().flatten() {
        let path = py_str(&pair[1]);
        let mut want: Vec<String> =
            rows.iter().filter(|r| py_str(at(r, "path")) == path).map(|r| py_str(at(r, "address"))).collect();
        want.sort();
        if want.is_empty() {
            continue;
        }
        let mut args = json!({"query": WORD, "node": format!("#{}", py_str(&pair[0])), "max_results": PER_NODE});
        if hidden {
            args["include_hidden"] = json!(true);
        }
        let d = tool(c, "find_properties", args, 90.0);
        if !d.ok() {
            wrong.insert(path, json!(clip(&d.text, 300)));
            continue;
        }
        let dd = d.d();
        let res = results(&dd);
        let mut got: Vec<String> = res.iter().map(|r| py_str(&get(r, "property"))).collect();
        got.sort();
        let mut differ = Map::new();
        for r in &res {
            let x = row_differences(r, scene.by.get(&format!("{path} {}", py_str(&get(r, "property")))));
            if !x.is_empty() {
                differ.insert(py_str(&get(r, "property")), json!(x));
            }
        }
        let exact = want.len() <= PER_NODE;
        looked.insert(path.clone(), json!({"daz": want.len(), "found": get(&dd, "found"), "shown": got.len()}));
        let (ws, gs): (BTreeSet<&String>, BTreeSet<&String>) = (want.iter().collect(), got.iter().collect());
        let fits = if exact { got == want } else { gs.is_subset(&ws) };
        if !(py_eq(&get(&dd, "searched"), &json!(1))
            && py_eq(&get(&dd, "found"), &json!(want.len()))
            && res.iter().all(|r| get(r, "node") == path.as_str())
            && fits
            && differ.is_empty())
        {
            let missing: Vec<&&String> = ws.difference(&gs).take(10).collect();
            let extra: Vec<&&String> = gs.difference(&ws).take(10).collect();
            let differ5: Map<String, Value> = differ.iter().take(5).map(|(k, v)| (k.clone(), v.clone())).collect();
            wrong.insert(path.clone(), json!({"missing": missing, "extra": extra, "found": get(&dd, "found"),
                "daz": want.len(), "differ": differ5}));
        }
        if path == FIGURE_NODE {
            mine = res;
        }
    }
    let what = if hidden { "with include_hidden, the hidden ones flagged" } else { "visible ones" };
    c.data.insert(format!("per_node_{}", if hidden { "hidden" } else { "visible" }), Value::Object(looked.clone()));
    c.check(&format!("find_properties with node, on each node with matches ({what}): exactly the properties Daz \
        Studio finds there (all of them up to {PER_NODE}), as it reads them (rule D18)"),
        !looked.is_empty() && wrong.is_empty(), json!({"nodes": looked, "wrong": wrong}));
    mine
}

/// 1: the same addresses and labels as get_node_details' filter on the figure.
fn find_details(c: &mut DazCheck, _s: &mut S22) -> Step {
    let g = tool(c, "get_node_details",
        json!({"node": FIGURE_NODE, "properties": "all", "filter": WORD, "max_properties": 150}), 90.0);
    let gd = g.d();
    let rows: Vec<Value> = list_of(&gd, "properties")
        .into_iter()
        .filter(|r| get(r, "type").as_str().is_some_and(|t| NUMERIC.contains(&t)))
        .collect();
    let whole = g.ok() && py_eq(&get(&gd, "properties_shown"), &get(&gd, "properties_matched"));
    let f = find(c, json!({"query": WORD, "node": FIGURE_NODE, "max_results": PER_NODE}), "on the figure")?;
    let fh = find(c, json!({"query": WORD, "node": FIGURE_NODE, "include_hidden": true, "max_results": PER_NODE}),
        "on the figure with include_hidden")?;
    let (fr, fhr) = (results(&f), results(&fh));
    let visible: Vec<&Value> = rows.iter().filter(|r| !truthy(&get(r, "hidden"))).collect();
    // both walk the node's own properties, then its modifiers', with the same words: the same order. A list cut by its
    // limit is a prefix of the whole, so lists are compared up to the shorter one, and whole when neither was cut.
    let pairs: [(&str, Vec<Value>, Vec<Value>, bool); 3] = [
        ("visible addresses", visible.iter().map(|r| address_of(r)).collect(),
            fr.iter().map(|r| get(r, "property")).collect(), truthy(&get(&f, "truncated"))),
        ("visible labels", visible.iter().map(|r| get(r, "label")).collect(),
            fr.iter().map(|r| get(r, "label")).collect(), truthy(&get(&f, "truncated"))),
        ("every address", rows.iter().map(address_of).collect(), fhr.iter().map(|r| get(r, "property")).collect(),
            truthy(&get(&fh, "truncated"))),
    ];
    let mut wrong = Map::new();
    for (name, details, found, cut) in pairs {
        let n = details.len().min(found.len());
        if !py_eq(&Value::Array(details[..n].to_vec()), &Value::Array(found[..n].to_vec()))
            || (whole && !cut && details.len() != found.len())
            || found.is_empty()
        {
            wrong.insert(name.into(), json!({"details": first(&details, 12), "find_properties": first(&found, 12),
                "lengths": [details.len(), found.len()]}));
        }
    }
    let counts = json!({"matched": get(&gd, "properties_matched"), "shown": get(&gd, "properties_shown"),
        "numeric": rows.len(), "found": [get(&f, "found"), get(&fh, "found")], "whole": whole});
    c.data.insert("find_vs_details".into(), counts.clone());
    c.check("on Genesis 9, find_properties gives the same number properties in the same order (addresses and labels) \
        as get_node_details with filter smile, the hidden ones only with include_hidden (rules D3 and D18)",
        g.ok() && wrong.is_empty(),
        if g.ok() { json!({"counts": counts, "wrong": wrong}) } else { json!(clip(&g.text, 300)) });
    Ok(())
}

/// 1: include_hidden adds what Daz Studio counts as hidden.
fn hidden_words(c: &mut DazCheck, _s: &mut S22) -> Step {
    let (mut tried, mut shown) = (Vec::new(), false);
    for word in HIDDEN_WORDS {
        let visible = at(&c.daz("search", json!({"words": [word], "hidden": false, "count_only": true}))?, "count")
            .clone();
        let every =
            at(&c.daz("search", json!({"words": [word], "hidden": true, "count_only": true}))?, "count").clone();
        let dv = tool(c, "find_properties", json!({"query": word, "max_results": 1}), 90.0);
        let dh = tool(c, "find_properties", json!({"query": word, "include_hidden": true, "max_results": 1}), 90.0);
        let t = json!({"query": word, "daz": [visible, every], "tool": [get(&dv.d(), "found"), get(&dh.d(), "found")]});
        let differs = !py_eq(&t["daz"], &t["tool"]);
        tried.push(t);
        if differs {
            break;
        }
        if matches!((every.as_f64(), visible.as_f64()), (Some(e), Some(v)) if e > v) {
            shown = true;
            break;
        }
    }
    c.data.insert("hidden_words".into(), json!(tried));
    let all_same = tried.iter().all(|t| py_eq(&t["daz"], &t["tool"]));
    c.check(&format!("include_hidden adds the hidden properties Daz Studio counts: found without and with it is Daz \
        Studio's own count (the first of {} that has hidden matches) (rule D18)", HIDDEN_WORDS.join(", ")),
        shown && all_same, json!(tried));
    Ok(())
}

/// 1: node = a bone.
fn bone(c: &mut DazCheck, s: &mut S22) -> Step {
    let scene = search(c, &["bend"], false, Some(vec![at(&s.arm, "id").clone()]))?;
    let d = find(c, json!({"query": "bend", "node": BONE}), "on l_forearm")?;
    let rows = results(&d);
    let mut keys: Vec<String> = rows.iter().map(|r| key(r, &scene.paths)).collect();
    keys.sort();
    let wrong = differing(&rows, &scene);
    let bend: Vec<&Value> = rows
        .iter()
        .filter(|r| {
            r.get("label").map_or(String::new(), py_str).to_lowercase() == "bend"
                && ["XRotate", "YRotate", "ZRotate"].iter().any(|p| get(r, "property") == *p)
        })
        .collect();
    c.data.insert("bone".into(), json!({"result": d, "daz": at(&scene.got, "rows")}));
    let mut daz_keys: Vec<&String> = scene.by.keys().collect();
    daz_keys.sort();
    let arm_path = at(&s.arm, "path");
    let ok = py_eq(&get(&d, "searched"), &json!(1))
        && !bend.is_empty()
        && rows.iter().all(|r| py_eq(&get(r, "node"), arm_path))
        && keys.iter().eq(daz_keys.iter().copied())
        && wrong.is_empty()
        && bend[0].get("min").is_some()
        && bend[0].get("max").is_some();
    let listed: Vec<Value> = rows.iter().map(|r| pick(r, &["node", "property", "label", "value", "min", "max"])).collect();
    c.check("find_properties {query: bend, node: Genesis9/l_forearm}: that bone only, its Bend rotation among the \
        rows, with its limits; the same properties Daz Studio finds on it (rule D18)", ok,
        json!({"rows": listed, "daz": daz_keys, "differ": wrong}));
    Ok(())
}

/// 1: max_results.
fn cut(c: &mut DazCheck, s: &mut S22) -> Step {
    let full = if truthy(&s.full) { s.full.clone() } else { json!({}) };
    let d = find(c, json!({"query": WORD, "max_results": 2}), "with max_results 2")?;
    let rows = results(&d);
    let prefix: Vec<Value> = list_of(&full, "results").into_iter().take(2).collect();
    let ok = rows.len() == 2
        && py_eq(&get(&d, "found"), &get(&full, "found"))
        && get(&d, "truncated") == true
        && py_str(&get(&d, "note")).contains(&format!("showing 2 of {}", py_str(&get(&full, "found"))))
        && py_eq(&json!(rows), &json!(prefix));
    c.check("max_results 2 gives the first two rows, found the whole count, truncated true and a note saying so \
        (rule D18)", ok, pick(&d, &["found", "truncated", "note"]));
    Ok(())
}

/// 1: only_changed before and after set_properties of one dial, and after its undo.
fn only_changed(c: &mut DazCheck, s: &mut S22) -> Step {
    let a = s.dials[0].clone();
    let (prop, set) = (at(&a, "property").clone(), at(&a, "set").clone());
    let d = find(c, json!({"query": WORD, "only_changed": true}), "with only_changed on the figure just loaded")?;
    c.check("only_changed: nothing changed yet on a figure just loaded (rule D18)",
        py_eq(&get(&d, "found"), &json!(0)) && results(&d).is_empty(), pick(&d, &["found", "results", "note"]));
    let sp = tool(c, "set_properties", json!({"changes": [{"node": FIGURE_NODE, "property": prop, "value": set}]}),
        90.0);
    let f = tool(c, "find_properties", json!({"query": WORD, "only_changed": true}), 90.0); // no must: undo below
    let d = if f.ok() { f.d() } else { json!({"error": clip(&f.text, 300)}) };
    let rows = list_of(&d, "results");
    let mine: Vec<&Value> =
        rows.iter().filter(|r| get(r, "node") == FIGURE_NODE && py_eq(&get(r, "property"), &prop)).collect();
    // a figure property aliasing the dial reads its value; a fitted item's auto-follow morph of the same name follows
    // it: allowed, recorded
    let others: Vec<&Value> = rows.iter().filter(|r| !mine.contains(r)).collect();
    let allowed = others
        .iter()
        .filter(|r| {
            (get(r, "node") == FIGURE_NODE && truthy(&get(r, "alias")))
                || (get(r, "node") != FIGURE_NODE && py_eq(&get(r, "property"), &prop))
        })
        .count();
    c.data.insert("only_changed".into(), json!({"set": shown(&sp, 300), "rows": rows}));
    let ok = sp.ok()
        && mine.len() == 1
        && close(&raw_or(mine[0], "value"), &set, TOL)
        && allowed == others.len()
        && py_eq(&get(&d, "found"), &json!(rows.len()));
    let listed: Vec<Value> = rows.iter().map(|r| pick(r, &["node", "property", "value", "raw", "alias"])).collect();
    c.check("only_changed after set_properties of one dial lists exactly that dial with its new value (aliases of it \
        and fitted items' morphs following it allowed, recorded) (rule D18)", ok,
        json!({"dial": prop, "set": set, "error": get(&d, "error"), "rows": listed}));
    let undone = undo(c, "set_properties")?;
    let d = find(c, json!({"query": WORD, "only_changed": true}), "with only_changed after the undo")?;
    let five: Vec<Value> = results(&d).into_iter().take(5).collect();
    c.check("after one undo of that set_properties, only_changed is empty again (rules D6 and D18)",
        at(&undone, "before") == ours("set_properties").as_str() && py_eq(&get(&d, "found"), &json!(0)),
        json!({"undo": undone, "found": get(&d, "found"), "rows": five}));
    Ok(())
}

/// 2: two addresses from find_properties into one set_properties call.
fn round_trip(c: &mut DazCheck, s: &mut S22) -> Step {
    let (a, b) = (s.dials[0].clone(), s.dials[1].clone());
    let watched: Vec<Value> = s.dials.iter().take(3).cloned().collect();
    let before = props(c, s, &watched)?;
    let changes: Vec<Value> =
        [&a, &b].iter().map(|x| json!({"node": FIGURE_NODE, "property": at(x, "property"), "value": at(x, "set")})).collect();
    let d = tool(c, "set_properties", json!({"changes": changes}), 90.0);
    let after = props(c, s, &watched)?;
    let rows = list_of(&d.d(), "changed");
    let (b0, a0) = (list_of(&before, "rows"), list_of(&after, "rows"));
    let third = watched.len() < 3 || close(at(ix(&a0, 2), "raw"), at(ix(&b0, 2), "raw"), 1e-6);
    c.data.insert("round_trip".into(), json!({"result": shown(&d, 400), "before": b0, "after": a0}));
    // check, not must: the undo below runs either way
    let names: Vec<Value> = rows.iter().map(|r| get(r, "property")).collect();
    let ok = py_eq(&json!(names), &json!([at(&a, "property"), at(&b, "property")]))
        && a0.iter().all(|r| truthy(at(r, "found")))
        && close(at(ix(&a0, 0), "raw"), at(&a, "set"), TOL)
        && close(at(ix(&a0, 1), "raw"), at(&b, "set"), TOL)
        && close(&raw_or(ix(&rows, 0), "after"), at(&a, "set"), TOL)
        && close(&raw_or(ix(&rows, 1), "after"), at(&b, "set"), TOL)
        && third
        && at(&after, "undo_caption") == ours("set_properties").as_str();
    let daz: Vec<Value> = a0.iter().map(|r| json!([at(r, "address"), at(r, "how"), at(r, "raw")])).collect();
    c.check("set_properties takes two <modifier>/Value addresses from find_properties in one call: the result names \
        both, Daz Studio reads the new values on exactly those dials, a third dial stays, one undo step (rule D8)", ok,
        json!({"result": if rows.is_empty() { json!(clip(&d.text, 300)) } else { json!(rows) }, "daz": daz,
            "before": raws(&b0), "caption": at(&after, "undo_caption")}));
    let f = tool(c, "find_properties", json!({"query": WORD, "node": FIGURE_NODE, "only_changed": true}), 90.0);
    let got: Map<String, Value> =
        list_of(&f.d(), "results").iter().map(|r| (py_str(&get(r, "property")), raw_or(r, "value"))).collect();
    let back_of = |x: &Value| got.get(&py_str(at(x, "property"))).cloned().unwrap_or_default();
    c.check("find_properties reads both back: only_changed on the figure lists them with the values set (rule D18)",
        close(&back_of(&a), at(&a, "set"), TOL) && close(&back_of(&b), at(&b, "set"), TOL),
        if got.is_empty() { json!(clip(&f.text, 300)) } else { Value::Object(got.clone()) });
    let undone = undo(c, "set_properties")?;
    let back = props(c, s, &watched)?;
    let back_rows = list_of(&back, "rows");
    c.check("one undo puts both dials back (rule D6)",
        at(&undone, "before") == ours("set_properties").as_str()
            && back_rows.iter().zip(&b0).all(|(x, y)| close(at(x, "raw"), at(y, "raw"), 1e-6))
            && py_eq(at(&back, "undo_caption"), at(&before, "undo_caption")),
        json!({"undo": undone, "now": raws(&back_rows), "before": raws(&b0)}));
    Ok(())
}

/// 2: "Value" alone names 1208 dials of Genesis 9.
fn refuse_value(c: &mut DazCheck, s: &mut S22) -> Step {
    let pair = [s.dials[0].clone(), s.dials[1].clone()];
    let set = at(&pair[0], "set").clone();
    let before = props(c, s, &pair)?;
    let (ok1, t1) = c.refused("set_properties",
        json!({"changes": [{"node": FIGURE_NODE, "property": "Value", "value": set}]}), "match \"Value\"");
    let (ok2, t2) = c.refused("set_keyframes",
        json!({"keys": [{"node": FIGURE_NODE, "property": "Value", "frames": [FRAME], "values": [set]}]}),
        "match \"Value\"");
    let found = match example(&t1) {
        Some(address) => {
            let got = c.daz("props", json!({"items": [{"id": s.g9, "address": address}]}))?;
            ix(&list_of(&got, "rows"), 0).clone()
        }
        None => json!({"found": false}),
    };
    let after = props(c, s, &pair)?;
    let ok = ok1
        && ok2
        && t1.contains("<modifier>/<name>")
        && t1.contains("find_properties")
        && truthy(&get(&found, "found"))
        && py_eq(&raws(&list_of(&after, "rows")), &raws(&list_of(&before, "rows")))
        && py_eq(at(&after, "undo_caption"), at(&before, "undo_caption"));
    c.check("'Value' alone is invalid_arguments for set_properties and set_keyframes, naming how to address a dial \
        with an example address Daz Studio has; nothing changes, no undo step (rules D8 and D17)", ok,
        json!({"set_properties": clip(&t1, 400), "set_keyframes": clip(&t2, 400), "example": found}));
    Ok(())
}

/// `n` frames in ticks of `step`.
fn times(n: i64, step: &Value) -> Value {
    match step.as_i64() {
        Some(st) => json!(n * st),
        None => json!(n as f64 * step.as_f64().unwrap_or(f64::NAN)),
    }
}

/// 2: set_keyframes on two dials, both named Value: two properties.
fn keyframes(c: &mut DazCheck, s: &mut S22) -> Step {
    let pair = [s.dials[0].clone(), s.dials[1].clone()];
    let before = props(c, s, &pair)?;
    let step = at(&before, "step").clone();
    let keys: Vec<Value> = pair
        .iter()
        .map(|x| json!({"node": FIGURE_NODE, "property": at(x, "property"), "frames": [FRAME], "values": [at(x, "set")]}))
        .collect();
    let d = tool(c, "set_keyframes", json!({"keys": keys}), 90.0);
    let after = props(c, s, &pair)?;
    let rows = list_of(&d.d(), "keys");
    let before_rows = list_of(&before, "rows");
    let at_frame = times(FRAME, &step);
    let want: Vec<Value> =
        before_rows.iter().zip(&pair).map(|(r, x)| json!([[0, at(r, "raw")], [at_frame, at(x, "set")]])).collect();
    let got: Vec<Value> = list_of(&after, "rows").iter().map(|r| at(r, "keys").clone()).collect();
    let keyed = got.iter().zip(&want).all(|(g, w)| {
        let g = g.as_array().cloned().unwrap_or_default();
        g.len() == 2
            && py_eq(&json!([g[0][0], g[1][0]]), &json!([w[0][0], w[1][0]]))
            && close(&g[0][1], &w[0][1], TOL)
            && close(&g[1][1], &w[1][1], TOL)
    });
    c.data.insert("keyframes".into(), json!({"result": shown(&d, 400), "daz": got, "want": want}));
    let names: Vec<Value> = rows.iter().map(|r| get(r, "property")).collect();
    let ok = py_eq(&json!(names), &json!([at(&pair[0], "property"), at(&pair[1], "property")]))
        && rows.iter().all(|r| py_eq(&get(r, "keys"), &json!(2)) && py_eq(&get(r, "frames"), &json!([0, FRAME])))
        && keyed
        && at(&after, "undo_caption") == ours("set_keyframes").as_str();
    c.check("set_keyframes keys two dials both named Value in one call (two properties, not the same one): each gets \
        a key at frame 6 and keeps its old value as a key at 0, as Daz Studio reads; one undo step (rule D17)", ok,
        json!({"result": if rows.is_empty() { json!(clip(&d.text, 300)) } else { json!(rows) }, "daz": got,
            "want": want, "caption": at(&after, "undo_caption")}));
    let undone = undo(c, "set_keyframes")?;
    let back = props(c, s, &pair)?;
    let back_rows = list_of(&back, "rows");
    let lengths =
        |rows: &[Value]| -> Vec<usize> { rows.iter().map(|r| at(r, "keys").as_array().map_or(0, Vec::len)).collect() };
    c.check("one undo takes both dials' keys back (rule D6)",
        at(&undone, "before") == ours("set_keyframes").as_str()
            && lengths(&back_rows) == lengths(&before_rows)
            && back_rows.iter().zip(&before_rows).all(|(x, y)| close(at(x, "raw"), at(y, "raw"), 1e-6)),
        json!({"undo": undone, "keys": keys_of(&back_rows)}));
    let mut again = keys[0].clone();
    again["frames"] = json!([FRAME + 6]);
    let (ok, text) = c.refused("set_keyframes", json!({"keys": [keys[0], again]}),
        "keys[1]: the same property as keys[0]");
    let now = props(c, s, &pair)?;
    c.check("one address named twice is refused, changing nothing (rule D17; the negative control of the two-dial \
        call)",
        ok && py_eq(&keys_of(&list_of(&now, "rows")), &keys_of(&back_rows))
            && py_eq(at(&now, "undo_caption"), at(&back, "undo_caption")),
        json!(clip(&text, 400)));
    Ok(())
}

/// 3: listing.
fn surface_list(c: &mut DazCheck, s: &mut S22) -> Step {
    let (r, s0) = reads(c, s)?;
    let surfaces = list_of(&s0, "surfaces");
    let names: Vec<Value> = surfaces.iter().map(|m| at(m, "name").clone()).collect();
    c.data.insert("surfaces_daz".into(), at(&s0, "surfaces").clone());
    c.data.insert("surface_start".into(), Value::Object(r.clone()));
    let map_key = format!("Body/{MAP_PROPERTY}");
    let premise = names.contains(&json!("Body"))
        && names.contains(&json!("Head"))
        && r.values().all(|x| truthy(at(x, "found")))
        && truthy(at(rd(&r, &map_key), "mappable"))
        && at(rd(&r, &map_key), "map").is_null();
    c.must(&format!("Genesis 9 has Body and Head with Glossy Roughness and Diffuse Color, and Body a mappable \
        {MAP_PROPERTY} without a map (the premise of the checks below)"), premise,
        json!({"surfaces": names, "read": r}))?;
    let d = tool(c, "set_surface", json!({"node": FIGURE_NODE}), 90.0);
    let dd = d.d();
    let listed = list_of(&dd, "surfaces");
    let cut = listed.iter().any(|x| x.get("properties_total").is_some());
    let after = c.daz("state", json!({}))?;
    let listing = json!({"surfaces": listed.iter().map(|x| pick(x, &["name", "label", "shader", "hidden",
        "properties_total"])).collect::<Vec<_>>(), "note": get(&dd, "note")});
    c.data.insert("surface_listing".into(), listing.clone());
    let listed_names: Vec<Value> = listed.iter().map(|x| get(x, "name")).collect();
    let listed_shaders: Vec<Value> = listed.iter().map(|x| get(x, "shader")).collect();
    let daz_shaders: Vec<Value> = surfaces.iter().map(|m| at(m, "shader").clone()).collect();
    let ok = py_eq(&json!(listed_names), &json!(names))
        && py_eq(&json!(listed_shaders), &json!(daz_shaders))
        && listed.iter().all(|x| x.get("properties").is_some() || x.get("properties_total").is_some())
        && !listed.is_empty()
        && truthy(&get(&listed[0], "properties"))
        && cut == truthy(&get(&dd, "note"))
        && py_eq(at(&after, "undo_caption"), at(&s0, "undo_caption"));
    c.check("set_surface without properties lists every surface in Daz Studio's order with its shader \
        (getMaterialName), the first with its properties, later ones counted when the listing is long (said in a \
        note); no undo step (rule D19)", ok, if d.ok() { listing } else { json!(clip(&d.text, 400)) });
    let shaders: Map<String, Value> = surfaces.iter().map(|m| (py_str(at(m, "name")), at(m, "shader").clone())).collect();
    let (body_shader, head_shader) = (rd(&shaders, "Body"), rd(&shaders, "Head"));
    c.check("Genesis 9's Body and Head are Iray Uber surfaces (DazBlenderBridge's platform-facts)",
        py_eq(body_shader, head_shader) && head_shader == "Iray Uber", Value::Object(shaders.clone()));
    let d = tool(c, "set_surface", json!({"node": FIGURE_NODE, "surfaces": [SURFACE]}), 90.0);
    let body = list_of(&d.d(), "surfaces");
    let rows: Map<String, Value> = match body.first() {
        Some(b) => list_of(b, "properties").iter().map(|p| (py_str(&get(p, "name")), p.clone())).collect(),
        None => Map::new(),
    };
    let empty = json!({});
    let pick_row = |k: &str| rows.get(k).unwrap_or(&empty);
    let (gr, dc, ds) = (pick_row("Glossy Roughness"), pick_row("Diffuse Color"), pick_row(MAP_PROPERTY));
    let body_names: Vec<Value> = body.iter().map(|x| get(x, "name")).collect();
    let ok = py_eq(&json!(body_names), &json!([SURFACE]))
        && close(&get(gr, "value"), at(rd(&r, "Body/Glossy Roughness"), "value"), TOL)
        && close3(&get(dc, "value"), &colour_of(rd(&r, "Body/Diffuse Color")), TOL)
        && close(&get(ds, "value"), at(rd(&r, &map_key), "value"), TOL)
        && ds.get("map").is_none();
    let detail = if body.is_empty() {
        json!(clip(&d.text, 400))
    } else {
        let mut tool_rows = Map::new();
        for (k, v) in [("Glossy Roughness", gr), ("Diffuse Color", dc), (MAP_PROPERTY, ds)] {
            tool_rows.insert(k.into(), v.clone());
        }
        let mut daz = Map::new();
        for k in ["Body/Glossy Roughness", "Body/Diffuse Color", map_key.as_str()] {
            daz.insert(k.into(), rd(&r, k).clone());
        }
        json!({"tool": tool_rows, "daz": daz})
    };
    c.check(&format!("set_surface lists Body alone, with Glossy Roughness, Diffuse Color (linear 0-1) and \
        {MAP_PROPERTY} (no map) as Daz Studio reads them (rule D19)"), ok, detail);
    Ok(())
}

/// The keys of `before` whose read in `now` is not the same.
fn differ(before: &Map<String, Value>, now: &Map<String, Value>) -> Vec<String> {
    before.keys().filter(|k| !same_read(rd(now, k), rd(before, k))).cloned().collect()
}

/// 3: a number and a colour on Body, one undo step.
fn surface_change(c: &mut DazCheck, s: &mut S22) -> Step {
    let (before, s0) = reads(c, s)?;
    let props = json!({"Glossy Roughness": 0.3, "Diffuse Color": [1, 0.2, 0.2]});
    let d = tool(c, "set_surface", json!({"node": FIGURE_NODE, "surfaces": [SURFACE], "properties": props}), 90.0);
    let (after, s1) = reads(c, s)?;
    let dd = d.d();
    let rows: Map<String, Value> =
        list_of(&dd, "changed").iter().map(|x| (py_str(&get(x, "property")), x.clone())).collect();
    let empty = json!({});
    let (gr, dc) = (rows.get("Glossy Roughness").unwrap_or(&empty), rows.get("Diffuse Color").unwrap_or(&empty));
    c.data.insert("surface_change".into(), json!({"result": shown(&d, 400), "before": before, "after": after}));
    let surfaces: BTreeSet<String> = rows.values().map(|x| py_str(&get(x, "surface"))).collect();
    let red = json!([1, 0.2, 0.2]);
    let ok = d.ok()
        && get(&dd, "undo") == ours("set_surface").as_str()
        && surfaces == BTreeSet::from([SURFACE.to_string()])
        && close(at(rd(&after, "Body/Glossy Roughness"), "value"), &json!(0.3), 1e-4)
        && close3(&colour_of(rd(&after, "Body/Diffuse Color")), &red, 0.01)
        && close(&get(gr, "before"), at(rd(&before, "Body/Glossy Roughness"), "value"), TOL)
        && close(&get(gr, "after"), &json!(0.3), 1e-4)
        && close3(&get(dc, "before"), &colour_of(rd(&before, "Body/Diffuse Color")), TOL)
        && close3(&get(dc, "after"), &red, 0.01)
        && same_read(rd(&after, "Head/Glossy Roughness"), rd(&before, "Head/Glossy Roughness"))
        && same_read(rd(&after, "Head/Diffuse Color"), rd(&before, "Head/Diffuse Color"))
        && at(&s1, "undo_caption") == ours("set_surface").as_str();
    let result = if rows.is_empty() { json!(clip(&d.text, 300)) } else { json!(rows.values().collect::<Vec<_>>()) };
    c.check("set_surface on Body: Glossy Roughness 0.3 and Diffuse Color [1, 0.2, 0.2] (linear) as Daz Studio reads \
        them, before and after in the result, Head untouched, one undo step (rules D6 and D19)", ok,
        json!({"result": result, "daz_after": {"Body/Glossy Roughness": rd(&after, "Body/Glossy Roughness"),
            "Body/Diffuse Color": rd(&after, "Body/Diffuse Color")}, "caption": at(&s1, "undo_caption")}));
    let undone = undo(c, "set_surface")?;
    let (back, s2) = reads(c, s)?;
    let changed = differ(&before, &back);
    c.check("one undo puts both back (rule D6)",
        at(&undone, "before") == ours("set_surface").as_str() && changed.is_empty()
            && py_eq(at(&s2, "undo_caption"), at(&s0, "undo_caption")),
        json!({"undo": undone, "differ": changed}));
    Ok(())
}

/// 3: a map from a file, then {map: null}, each one undo step.
fn surface_map(c: &mut DazCheck, s: &mut S22) -> Step {
    write_png(Path::new(&s.png));
    let key = format!("Body/{MAP_PROPERTY}");
    let png = json!(s.png);
    let (before, s0) = reads(c, s)?;
    let d1 = tool(c, "set_surface", json!({"node": FIGURE_NODE, "surfaces": [SURFACE],
        "properties": one(MAP_PROPERTY, json!({"map": s.png}))}), 90.0);
    let (mid, s1) = reads(c, s)?;
    let row1 = first_changed(&d1);
    c.check(&format!("set_surface sets a map from a PNG in the run folder on Body's {MAP_PROPERTY}: map_before null, \
        map_after the file, as Daz Studio reads it; one undo step (rule D19)"),
        get(&row1, "map_before").is_null()
            && same_path(&get(&row1, "map_after"), &png)
            && same_path(at(rd(&mid, &key), "map"), &png)
            && at(&s1, "undo_caption") == ours("set_surface").as_str()
            && same_read(rd(&mid, "Body/Glossy Roughness"), rd(&before, "Body/Glossy Roughness")),
        json!({"result": or_text(&row1, &d1.text, 300), "daz": rd(&mid, &key), "caption": at(&s1, "undo_caption")}));
    let d2 = tool(c, "set_surface", json!({"node": FIGURE_NODE, "surfaces": [SURFACE],
        "properties": one(MAP_PROPERTY, json!({"map": null}))}), 90.0);
    let (end, s2) = reads(c, s)?;
    let row2 = first_changed(&d2);
    c.check("{map: null} takes it off again: map_before the file, map_after null, as Daz Studio reads it (rule D19)",
        same_path(&get(&row2, "map_before"), &png)
            && row2.get("map_after").is_some_and(Value::is_null)
            && at(rd(&end, &key), "map").is_null()
            && at(&s2, "undo_caption") == ours("set_surface").as_str(),
        json!({"result": or_text(&row2, &d2.text, 300), "daz": rd(&end, &key)}));
    let u1 = undo(c, "set_surface")?;
    let (r1, _) = reads(c, s)?;
    c.check("one undo of {map: null} puts the map back (rule D6)",
        at(&u1, "before") == ours("set_surface").as_str() && same_path(at(rd(&r1, &key), "map"), &png),
        json!({"undo": u1, "daz": rd(&r1, &key)}));
    let u2 = undo(c, "set_surface")?;
    let (r2, s3) = reads(c, s)?;
    c.check("a second undo takes the map off: each call was one undo step (rule D6)",
        at(&u2, "before") == ours("set_surface").as_str()
            && at(rd(&r2, &key), "map").is_null()
            && differ(&before, &r2).is_empty()
            && py_eq(at(&s3, "undo_caption"), at(&s0, "undo_caption")),
        json!({"undo": u2, "daz": rd(&r2, &key), "caption": [at(&s0, "undo_caption"), at(&s3, "undo_caption")]}));
    Ok(())
}

/// 3: a missing map file (no dialog), an unknown surface, an unknown property.
fn surface_refusals(c: &mut DazCheck, s: &mut S22) -> Step {
    let (before, s0) = reads(c, s)?;
    let presence = c.presence_path();
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<Value>> = Mutex::new(Vec::new());
    let mut properties = Map::new();
    properties.insert("Glossy Roughness".into(), json!(0.1));
    properties.insert(MAP_PROPERTY.into(), json!({"map": s.missing}));
    let args = json!({"node": FIGURE_NODE, "surfaces": [SURFACE], "properties": properties});
    let (r, right_after, settled) = std::thread::scope(|scope| {
        let _stop = SetOnDrop(&stop);
        scope.spawn(|| watch(&presence, &stop, &seen));
        let r = tool(c, "set_surface", args, 60.0);
        let right_after = c.presence();
        let settled = wait_until(|| c.idle(), 2.0, 0.1);
        std::thread::sleep(Duration::from_secs(1)); // a dialog that came up late would show in the presence by now
        (r, right_after, settled)
    });
    let seen = seen.into_inner().unwrap_or_default();
    let dialogs: Vec<&Value> = seen.iter().filter(|x| x[2] == "dialog").collect();
    let next = tool(c, "set_surface", json!({"node": FIGURE_NODE, "surfaces": [SURFACE]}), 90.0);
    let (after, s1) = reads(c, s)?;
    c.data.insert("missing_map".into(), json!({"error": clip(&r.text, 400), "seconds": r.seconds,
        "presence_seen": seen, "right_after": right_after, "next_seconds": next.seconds}));
    let changed = differ(&before, &after);
    let ok = is_error(&r.r)
        && r.text.contains("invalid_arguments")
        && r.text.contains("no file")
        && r.seconds < 15.0
        && dialogs.is_empty()
        && settled.is_some()
        && next.ok()
        && truthy(&get(&next.d(), "surfaces"))
        && next.seconds < 15.0
        && changed.is_empty()
        && py_eq(at(&s1, "undo_caption"), at(&s0, "undo_caption"));
    c.check("a missing map file is invalid_arguments, refused before setMap: no dialog came up (the presence never \
        said dialog and is not busy after it), the next call works at once, nothing changed, no undo step (rules D19 \
        and M13)", ok,
        json!({"error": clip(&r.text, 300), "seconds": r.seconds, "dialogs": dialogs,
            "busy_right_after": right_after.as_ref().map_or(Value::Null, |p| get(p, "busy")),
            "settled": settled.is_some(), "next": next.ok(), "differ": changed}));
    let cases = [
        (json!({"node": FIGURE_NODE, "surfaces": ["No Such Surface"], "properties": {"Glossy Roughness": 0.1}}),
            vec!["no surface \"No Such Surface\" on Genesis9", SURFACE]),
        (json!({"node": FIGURE_NODE, "surfaces": [SURFACE],
            "properties": {"Glossy Roughness": 0.1, "No Such Property": 1}}),
            vec!["no property \"No Such Property\" on surface Body"]),
    ];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, got) = c.refused("set_surface", args.clone(), words[0]);
        if !(ok && words.iter().all(|w| got.contains(w))) {
            wrong.push(json!({"args": args, "got": clip(&got, 300)}));
        }
    }
    let (end, s2) = reads(c, s)?;
    let changed = differ(&before, &end);
    c.check("an unknown surface (its surfaces listed) and an unknown property are invalid_arguments and change \
        nothing, no undo step (rule D19)",
        wrong.is_empty() && changed.is_empty() && py_eq(at(&s2, "undo_caption"), at(&s0, "undo_caption")),
        json!({"wrong": wrong, "differ": changed}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_example_address_is_found_as_the_regular_expression_finds_it() {
        let text = r#"invalid_arguments: "Value" alone matches 1208 dials (e.g. "x"), name one as <modifier>/<name>, e.g. "PBMSmile/Value" (find_properties)"#;
        assert_eq!(example(text).as_deref(), Some("PBMSmile/Value"));
        assert_eq!(example(r#"e.g. "/Value" e.g. "a/Value""#).as_deref(), Some("a/Value"));
        assert_eq!(example("no example"), None);
    }

    #[test]
    fn rows_are_read_as_python_read_them() {
        let row = unlean(json!({"property": "XRotate", "value": 2}));
        assert_eq!(row, json!({"property": "XRotate", "value": 2, "type": "float", "default": 2}));
        let paths = HashMap::from([(7, "Genesis9/l_forearm".to_string())]);
        assert_eq!(key(&json!({"node": "#7", "property": "YRotate"}), &paths), "Genesis9/l_forearm YRotate");
        assert_eq!(key(&json!({"node": "#x", "property": null}), &paths), "#x None");
        assert_eq!(address_of(&json!({"owner": "PBMSmile", "name": "Value"})), json!("PBMSmile/Value"));
        assert_eq!(target(&json!({"min": 0, "max": 1, "value": 0.5}), 0.5), 0.5);
        assert_eq!(target(&json!({"min": 0, "max": 1, "value": 0}), 0.5), 0.5);
        assert_eq!(target(&json!({"value": 0.3}), 0.3), 0.6);
        let a = json!({"found": true, "value": [0.5, 0.5, 0.5], "map": "C:/x/m.png"});
        assert!(same_read(&a, &json!({"found": true, "value": [0.5, 0.5, 0.5000001], "map": "c:\\X\\M.png"})));
        assert!(!same_read(&a, &json!({"found": true, "value": [0.5, 0.5, 0.5], "map": null})));
        assert_eq!(colour_of(&json!({"color255": [255, 0, 255]})), json!([1.0, 0.0, 1.0]));
    }

    #[test]
    fn the_map_is_an_eight_pixel_rgb_png() {
        let tmp = util::TempDir::new("dbmcp-item22-png-").unwrap();
        let path = tmp.path().join("map22.png");
        write_png(&path);
        let (w, h, rows) = crate::live::png_pixels(&fs::read(&path).unwrap()).expect("a PNG");
        assert_eq!((w, h), (8, 8));
        assert_eq!(rows[7][7], [255, 255, 128]);
        assert_eq!(rows[0][0], [0, 0, 128]);
    }
}
