// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 5b [--only main,missing] [--handoff <file>] [--bridge <repo>] [--repo-scripts]`: plan item
//! 5b's acceptance, Daz side, in isolated Daz Studio instances (heavy: two Daz runs, one with Genesis 9). Ported from
//! tests/daz/accept_item5b.py and check_item5b.py (plan item 37); what item 5d's check shares with it is here.
//!
//! Runs after `cargo xtask accept blender 5b`: --handoff is its handoff.json (default: the newest one under
//! work/blender-runs/item5b-*), naming the packages Blender sent and their temporary content directory (inside that
//! run's folder; no Daz maps it). Needs the built plugin installed: it refuses to run against another copy. Each run
//! goes through daz-run with tests/daz/item5a_scene.dsa and the check `accept daz-check 5b`:
//!   main (instance McItem5b): ROPEWAY_SCRIPTS is DazBlenderBridge's Daz scripts (the repository's daz/scripts, or a
//!       --bridge snapshot's from before root plan item 70); Genesis 9 is read from the user's content library, never written there; the
//!       clothing is saved into the handoff's content directory (what an earlier Daz run saved there is removed first).
//!   missing (instance McItem5bNone): ROPEWAY_SCRIPTS is a folder without them; load_from_blender says so.
//! Afterwards, with Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and
//! token file are unchanged, and the instance folder and key are gone. --repo-scripts runs the repository's tool script
//! (ROPEWAY_TOOL_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
//! work/daz-runs/item5b-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
//!
//! The check, with the run's job.json (its handoff: the packages Blender sent, their content directory and the Daz
//! package they started from):
//!   mode "main":
//!     with no figure in the scene a package loads nothing and the scene stays as it was; bad paths and packages (a
//!         daz_to_blender package, another format version, another format, a folder without a manifest) are refused;
//!     Genesis 9 from the user's content library (read only); a package whose clothing is missing after its map loaded
//!         fails and the scene is put back;
//!     the figure package: the morph with Blender's value, every channel its pose preset sets; one undo puts every
//!         value back (the morph stays at 0);
//!     the bake package: the map on its material's Displacement Strength with its range; one undo puts it back;
//!     the clothing package: fitted to Genesis 9 by the Transfer Utility and saved into the content directory, the
//!         presence busy and fresh while it loads; one undo leaves it (DazBlenderBridge fits it outside the undo
//!         history); loading it again is refused until replace; it has Daz's own clothing's smoothing and content type;
//!     plan item 31's two clothing packages (smoothing off; the item's own face group, a content type and 4 smoothing
//!         iterations): the fitted items have what they were sent with, and the result reads it back.
//!   mode "missing": load_from_blender says DazBlenderBridge is not installed and changes nothing (the main run, where
//!     it is there, is the negative control).
//! Rules: protocol/SPEC.md D12 (named in each check), with S9.

use super::daz::{Called, DazCheck, Step, Stop, finish_record, plugin_is_this_build, run_steps_with};
use super::daz4a::FIGURE;
use super::daz5a::{
    Bridge, drive_mode, fingerprint_diff, first_items, first_n, fresh_and_busy, list, op, record5, start, watched,
};
use crate::live::{at, clip, get, is_error, normcase, py_eq, py_str, read_json, truthy};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::path::{Component, Path, PathBuf};

const USAGE: &str =
    "usage: cargo xtask accept daz 5b [--only main,missing] [--handoff <file>] [--bridge <repo>] [--repo-scripts]";
const MODES: [&str; 2] = ["main", "missing"];
pub const UNDO: &str = "DazBlenderMCP load_from_blender";
const PROPS: [((&str, &str), &str); 10] = [(("rotation", "x"), "XRotate"), (("rotation", "y"), "YRotate"),
    (("rotation", "z"), "ZRotate"), (("translation", "x"), "XTranslate"), (("translation", "y"), "YTranslate"),
    (("translation", "z"), "ZTranslate"), (("scale", "x"), "XScale"), (("scale", "y"), "YScale"),
    (("scale", "z"), "ZScale"), (("scale", "general"), "Scale")];

/// What DazBlenderBridge 0.4.0 gives clothing by default: Daz's own clothing's mesh smoothing (plan item 31).
fn default_smoothing() -> Value {
    json!({"type": "base_shape_matching", "iterations": 2, "collide": true, "collision_iterations": 3})
}

// ---------------------------------------------------------------- the drivers of items 5b and 5d

/// --handoff <file>, or the newest work/blender-runs/<prefix>-*/handoff.json; Err(2), said, for a missing value.
pub fn handoff_file(args: &mut Vec<String>, prefix: &str) -> Result<Option<PathBuf>, u8> {
    match util::take_value(args, "--handoff") {
        Ok(Some(f)) => Ok(Some(std::path::absolute(&f).unwrap_or_else(|_| PathBuf::from(f)))),
        Ok(None) => {
            let runs = crate::live::blender::runs();
            let start = format!("{prefix}-");
            let mut found: Vec<PathBuf> = fs::read_dir(runs).map(|d| {
                d.flatten().filter(|e| e.file_name().to_string_lossy().starts_with(&start))
                    .map(|e| e.path().join("handoff.json")).filter(|p| p.is_file()).collect()
            }).unwrap_or_default();
            found.sort();
            Ok(found.pop())
        }
        Err(e) => {
            println!("{e}");
            Err(2)
        }
    }
}

/// Python's os.path.normpath on Windows: forward slashes turned back, "." and ".." resolved.
pub fn normpath(path: &str) -> String {
    let mut parts: Vec<Component> = Vec::new();
    let backslashed = path.replace('/', "\\");
    for part in Path::new(&backslashed).components() {
        match part {
            Component::CurDir => {}
            Component::ParentDir => match parts.last() {
                Some(Component::Normal(_)) => {
                    parts.pop();
                }
                Some(Component::RootDir) => {} // nothing above the root
                _ => parts.push(part),
            },
            other => parts.push(other),
        }
    }
    parts.iter().collect::<PathBuf>().display().to_string()
}

/// Python's normcase(normpath(str(a))) == normcase(normpath(str(b))).
pub fn same_path(a: &Value, b: &Value) -> bool {
    normcase(&normpath(&py_str(a))) == normcase(&normpath(&py_str(b)))
}

/// Takes out what an earlier Daz run of this handoff saved into its content directory (the clothing's asset and data
/// folder), so loading it is not refused as already there. Only inside work/blender-runs. The paths taken out; Err
/// for a content directory elsewhere.
fn fresh_content(handoff: &Value) -> Result<Vec<Value>, String> {
    let content = normpath(&py_str(at(handoff, "content_dir")));
    let runs = format!("{}\\", crate::live::blender::runs().display());
    if !normcase(&content).starts_with(&normcase(&runs)) {
        return Err(format!("the handoff's content directory is not under {runs}: {content}"));
    }
    let clothing = read_json(Path::new(&py_str(at(at(handoff, "packages"), "clothing")))).expect("the clothing package");
    let inside = normcase(&format!("{content}\\"));
    let mut removed = Vec::new();
    for a in list(at(&clothing, "assets")).iter().filter(|a| get(a, "type") == "clothing") {
        let data = Path::new(&content).join("data").join("DazBlenderBridge").join("Clothing").join(py_str(at(a, "name")));
        for path in [normpath(&py_str(at(a, "saved_path"))), data.display().to_string()] {
            if !normcase(&path).starts_with(&inside) {
                continue;
            }
            let p = Path::new(&path);
            if p.is_dir() {
                fs::remove_dir_all(p).unwrap_or_else(|e| panic!("{path}: {e}"));
            } else if p.is_file() {
                fs::remove_file(p).unwrap_or_else(|e| panic!("{path}: {e}"));
            } else {
                continue;
            }
            removed.push(json!(path));
        }
    }
    Ok(removed)
}

pub fn main(mut args: Vec<String>) -> u8 {
    let only = match super::list(&mut args, "--only", &MODES) {
        Ok(o) => o,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let (bridge, handoff) = match (Bridge::take(&mut args), handoff_file(&mut args, "item5b")) {
        (Ok(b), Ok(h)) => (b, h),
        (Err(code), _) | (_, Err(code)) => return code,
    };
    if !args.is_empty() || only.iter().any(|m| !MODES.contains(&m.as_str())) {
        println!("{USAGE}");
        return 2;
    }
    let Some(handoff_file) = handoff.filter(|f| f.is_file()) else {
        println!("no handoff: run cargo xtask accept blender 5b first, or give --handoff <file>");
        return 2;
    };
    if let Err(code) = bridge.has("dbb_import.js") {
        return code;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let handoff = read_json(&handoff_file).expect("handoff.json");
    let mut record = record5(repo_scripts, &digest, &bridge);
    record.insert("handoff".into(), json!(handoff_file.display().to_string()));
    record.insert("checks".into(), json!([]));
    if only.iter().any(|m| m == "main") {
        match fresh_content(&handoff) {
            Ok(removed) => record.insert("removed_before".into(), Value::Array(removed)),
            Err(e) => {
                println!("{e}");
                return 1;
            }
        };
    }
    for mode in &only {
        let mut extra = Map::new();
        extra.insert("handoff".into(), handoff.clone());
        let instance = if mode == "main" { "Item5b" } else { "Item5bNone" };
        if drive_mode(&mut record, "5b", mode, instance, &bridge, repo_scripts, mode == "main", extra) == Err(3) {
            return 3;
        }
    }
    finish_record(record, "item5b", "item 5b acceptance (Daz side)", &[])
}

// ---------------------------------------------------------------- what the checks of items 5b and 5d share

/// The handoff the check got, and what it found.
pub struct Loads {
    pub handoff: Value,
    /// kind -> manifest file
    pub pk: Value,
    pub expect: Value,
    pub g9: Value,
    /// Genesis 9's path in the scene
    pub root: String,
}

pub fn setup(c: &mut DazCheck) -> Loads {
    let handoff = Some(get(&c.job, "handoff")).filter(truthy).unwrap_or_else(|| json!({}));
    let pk = handoff.get("packages").cloned().unwrap_or_else(|| json!({}));
    let expect = handoff.get("expect").cloned().unwrap_or_else(|| json!({}));
    Loads { handoff, pk, expect, g9: Value::Null, root: String::new() }
}

impl Loads {
    pub fn file(&self, kind: &str) -> String {
        py_str(at(&self.pk, kind))
    }

    pub fn manifest_of(&self, kind: &str) -> Value {
        read_json(Path::new(&self.file(kind))).unwrap_or_else(|| panic!("{}: missing or not JSON", self.file(kind)))
    }
}

/// start's tools, and the handoff names the packages `kinds`, each there.
pub fn start_loads(c: &mut DazCheck, s: &Loads, name: &str, kinds: &[&str], what: &str) -> Step {
    start(c, name, "load_from_blender")?;
    let names: BTreeSet<&str> = s.pk.as_object().map(|m| m.keys().map(String::as_str).collect()).unwrap_or_default();
    let there = s.pk.as_object().is_some_and(|m| m.values().all(|p| Path::new(&py_str(p)).is_file()));
    c.must(what, names.into_iter().eq(kinds.iter().copied()) && there, s.handoff.clone())
}

/// A load_from_blender refused as invalid arguments with every one of `words`: whether it was, and its text.
pub fn load_refused(c: &mut DazCheck, args: Value, words: &[&str]) -> (bool, String) {
    let call = c.called("load_from_blender", args, 90.0);
    let ok = is_error(&call.r) && call.text.contains("invalid_arguments") && words.iter().all(|w| call.text.contains(w));
    (ok, clip(&call.text, 400))
}

/// load_from_blender of `manifest` with `more` arguments before it, the presence watched.
pub fn load_package(c: &mut DazCheck, manifest: &str, more: Vec<(&str, Value)>) -> (Called, Vec<Value>) {
    let mut args: Map<String, Value> = more.into_iter().map(|(k, v)| (k.to_string(), v)).collect();
    args.insert("manifest".into(), json!(manifest));
    watched(c, "load_from_blender", Value::Object(args), 120.0)
}

/// `manifest` written as <run>/<name>/manifest.json: its path.
pub fn copy(c: &DazCheck, name: &str, manifest: &Value) -> String {
    let folder = c.run.join(name);
    fs::create_dir(&folder).unwrap_or_else(|e| panic!("{}: {e}", folder.display()));
    let file = folder.join("manifest.json");
    fs::write(&file, manifest.to_string()).unwrap_or_else(|e| panic!("{}: {e}", file.display()));
    util::slashes(&file)
}

/// Genesis 9 from the user's content library (read only), selected; its id and path.
pub fn load_figure(c: &mut DazCheck, s: &mut Loads) -> Step {
    let call = c.called("load_content", json!({"path": FIGURE}), 90.0);
    let added = list(&get(&call.d(), "added"));
    let paths: Vec<Value> = added.iter().map(|a| at(a, "path").clone()).collect();
    c.must("load_content: Genesis 9", paths == vec![json!("Genesis9")], call.shown())?;
    s.g9 = at(&added[0], "id").clone();
    c.daz("select", json!({"ids": [s.g9]}))?;
    let state = op(c, "state")?;
    let root = list(at(&state, "roots")).into_iter().find(|r| py_eq(at(r, "id"), &s.g9)).expect("Genesis 9 among the roots");
    s.root = py_str(at(&root, "path"));
    Ok(())
}

/// A pose preset channel: a morph (a modifier on the figure), a property of the figure's own node or of one of its bones.
#[derive(Clone, PartialEq, Debug)]
pub enum Who {
    Morph,
    Node,
    Bone(String),
}

pub type Channel = (Who, String);

/// "<bone or None or morph>/<property>", as Python wrote the key.
pub fn channel_name((who, prop): &Channel) -> String {
    match who {
        Who::Morph => format!("morph/{prop}"),
        Who::Node => format!("None/{prop}"),
        Who::Bone(b) => format!("{b}/{prop}"),
    }
}

/// The value Daz Studio shows for every channel a pose preset sets (name://@selection[/<bone>]:?<channel>/<axis>/value
/// for the figure's own node and its bones; slider morphs as #<modifier>). Since exchange format 0.12 the preset holds
/// own values, and the pose asset's `shown` (DazBlenderBridge SPEC rule 28) gives what Daz shows where formulas add to
/// them: that value wins.
pub fn pose_values(duf: &Value, shown: &Value) -> Vec<(Channel, Value)> {
    let preset = read_json(Path::new(&py_str(duf))).unwrap_or_else(|| panic!("{}: missing or not JSON", py_str(duf)));
    let mut out: Vec<(Channel, Value)> = Vec::new();
    let mut put = |k: Channel, v: Value| match out.iter_mut().find(|(q, _)| *q == k) {
        Some(e) => e.1 = v,
        None => out.push((k, v)),
    };
    for a in list(at(at(&preset, "scene"), "animations")) {
        let url = py_str(at(&a, "url"));
        let value = match shown.get(&url) {
            Some(given) => at_index(given, 0),
            None => at_index(&at_index(at(&a, "keys"), 0), 1),
        };
        let (target, channel) = url.split_once(":?").unwrap_or((url.as_str(), ""));
        let part: String = target.chars().skip("name://@selection".len()).collect();
        if let Some(morph) = part.strip_prefix('#') {
            put((Who::Morph, morph.to_string()), value);
            continue;
        }
        let bone = part.trim_start_matches('/');
        let bits: Vec<&str> = channel.split('/').collect();
        let prop = if bits.len() >= 3 { PROPS.iter().find(|((x, y), _)| *x == bits[0] && *y == bits[1]) } else { None };
        if let Some((_, prop)) = prop {
            let who = if bone.is_empty() { Who::Node } else { Who::Bone(bone.to_string()) };
            put((who, prop.to_string()), value);
        }
    }
    out
}

fn at_index(v: &Value, i: usize) -> Value {
    v.get(i).cloned().unwrap_or_else(|| panic!("no item {i} in {}", clip(&v.to_string(), 300)))
}

/// The fingerprint value for a channel: a morph on the figure's own node (fitted items may get an auto-follow copy of
/// the same name), the node's own property, or the figure's own bone (fitted items' skeletons repeat its bones one level
/// deeper, <root>/<item>/hip/...). Null unless exactly one value is found.
pub fn lookup(values: &Map<String, Value>, root: &str, (who, prop): &Channel) -> Value {
    let found: Vec<Value> = match who {
        Who::Morph => {
            let start = format!("{root}~{prop}/");
            values.iter().filter(|(k, _)| k.starts_with(&start)).map(|(_, v)| v.clone()).collect()
        }
        Who::Node => vec![values.get(&format!("{root}/{prop}")).cloned().unwrap_or(Value::Null)],
        Who::Bone(bone) => {
            let (start, end) = (format!("{root}/"), format!("/{bone}/{prop}"));
            let mut keys: Vec<&String> =
                values.keys().filter(|k| !k.contains('~') && k.starts_with(&start) && k.ends_with(&end)).collect();
            keys.sort_by_key(|k| k.chars().count());
            let shortest = keys.first().map(|k| k.chars().count());
            keys.iter().filter(|k| Some(k.chars().count()) == shortest).map(|k| values[k.as_str()].clone()).collect()
        }
    };
    if found.len() == 1 { found[0].clone() } else { Value::Null }
}

/// What DazBlenderBridge's loader reads back from a fitted item with the Smoothing record `s` (null: none).
fn smoothing(s: &Value) -> Value {
    if !truthy(s) {
        return s.clone();
    }
    json!({"enabled": true, "type": at(s, "type"), "iterations": at(s, "iterations"),
        "collision_item": if truthy(at(s, "collide")) { json!("Genesis 9") } else { Value::Null },
        "collision_iterations": at(s, "collision_iterations"), "interactive_update": false})
}

/// Python's json.dumps(v): ", " and ": " between items, non-ASCII escaped.
pub fn py_dumps(v: &Value) -> String {
    match v {
        Value::Array(items) => format!("[{}]", items.iter().map(py_dumps).collect::<Vec<_>>().join(", ")),
        Value::Object(m) => format!("{{{}}}",
            m.iter().map(|(k, v)| format!("{}: {}", py_dumps(&json!(k)), py_dumps(v))).collect::<Vec<_>>().join(", ")),
        Value::String(s) => {
            let mut out = String::new();
            for ch in Value::String(s.clone()).to_string().chars() {
                if ch.is_ascii() {
                    out.push(ch);
                } else {
                    for unit in ch.encode_utf16(&mut [0; 2]) {
                        out.push_str(&format!("\\u{unit:04x}"));
                    }
                }
            }
            out
        }
        other => other.to_string(),
    }
}

/// The ids of a followers or nodes list.
fn ids(items: &Value) -> Vec<Value> {
    list(items).iter().map(|n| at(n, "id").clone()).collect()
}

/// The items of `after` whose id is not one of `before`'s.
fn new_items(after: &Value, before: &[Value]) -> Vec<Value> {
    list(after).into_iter().filter(|n| !before.contains(at(n, "id"))).collect()
}

// ---------------------------------------------------------------- the check (inside daz-run)

type LoadStep = fn(&mut DazCheck, &mut Loads) -> Step;

/// `steps` in order: one that stops does not stop the others.
pub fn each(c: &mut DazCheck, s: &mut Loads, steps: &[(&str, LoadStep)]) {
    for (name, step) in steps {
        if let Err(Stop(why)) = step(c, s) {
            c.check(&format!("{name}: later checks of this step skipped"), false, json!(why));
        }
    }
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "5b", setup, |c, s| {
        start_loads(c, s, "presence lists the tools of plan item 5b, load_from_blender among them (rule D1)",
            &["bake", "clothing", "clothing_groups", "clothing_plain", "figure"],
            "the handoff names the packages Blender sent (plan item 31's two clothing options too), each there")?;
        if get(&c.job, "mode") == "missing" {
            return missing(c, s);
        }
        empty_scene(c, s)?;
        load_figure(c, s)?;
        each(c, s, &[("planted", planted), ("figure_package", figure_package), ("bake_package", bake_package),
            ("clothing_package", clothing_package), ("clothing_options", clothing_options)]);
        Ok(())
    }, |_, _| {})
}

fn empty_scene(c: &mut DazCheck, s: &mut Loads) -> Step {
    let before = op(c, "state")?;
    let figure = s.manifest_of("figure");
    fs::create_dir(c.run.join("no-manifest")).expect("<run>/no-manifest");
    let run = util::slashes(&c.run);
    let mut bad_version = figure.clone();
    bad_version["format_version"] = json!("9.9");
    let mut bad_format = figure.clone();
    bad_format["format"] = json!("something");
    let cases: Vec<(Value, Vec<&str>)> = vec![(json!({"manifest": "pkg/manifest.json"}), vec!["absolute path"]),
        (json!({"manifest": format!("{run}/../pkg/manifest.json")}), vec!["'..'"]),
        (json!({"manifest": format!("{run}/nope/manifest.json")}), vec!["does not exist"]),
        (json!({"manifest": util::slashes(&c.run.join("job.json"))}), vec!["is not a manifest.json"]),
        (json!({"manifest": util::slashes(&c.run.join("no-manifest"))}), vec!["no manifest.json"]),
        (json!({"manifest": at(&s.handoff, "daz_package")}), vec!["written for Blender"]),
        (json!({"manifest": copy(c, "bad-version", &bad_version)}), vec!["9.9"]),
        (json!({"manifest": copy(c, "bad-format", &bad_format)}), vec!["not a DazBlenderBridge exchange package"])];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, text) = load_refused(c, args.clone(), &words);
        if !ok {
            wrong.push(json!({"args": args, "got": text}));
        }
    }
    c.check("bad paths and packages are refused before anything changes: relative, '..', missing, another file, a \
        folder without a manifest, a daz_to_blender package, another format version or format (rule D12)",
        wrong.is_empty(), first_n(&wrong, 3));
    let (call, _) = load_package(c, &s.file("figure"), vec![]);
    let after = op(c, "state")?;
    let t = &call.text;
    c.check("with no figure in the scene the package loads nothing, the call fails saying so and the scene is as it \
        was (rule D12)",
        call.data.is_none() && t.contains("failed") && t.contains("could not load the package")
            && t.contains("The scene was put back") && py_eq(at(&after, "node_count"), at(&before, "node_count"))
            && py_eq(at(&before, "node_count"), &json!(0))
            && py_eq(at(&after, "undo_caption"), at(&before, "undo_caption")),
        json!({"text": clip(t, 400), "after": after}));
    Ok(())
}

/// The bake package plus clothing whose file is missing: the map loads, then the clothing fails.
fn planted(c: &mut DazCheck, s: &mut Loads) -> Step {
    let bake = s.manifest_of("bake");
    let mut broken = list(at(&bake, "assets")).into_iter().find(|a| at(a, "type") == "displacement")
        .expect("a displacement asset");
    for (k, v) in [("type", json!("clothing")), ("name", json!("McMissing")),
        ("path", json!(format!("{}/missing.duf", util::slashes(&c.run)))), ("value", Value::Null),
        ("projection", json!("figure")), ("saved_path", Value::Null)] {
        broken[k] = v;
    }
    if let Some(m) = broken.as_object_mut() {
        for k in ["material", "displacement_min", "displacement_max", "detail_level"] {
            m.shift_remove(k);
        }
    }
    let mut planted = bake.clone();
    let mut assets = list(at(&bake, "assets"));
    assets.push(broken);
    planted["assets"] = Value::Array(assets);
    let manifest = copy(c, "planted", &planted);
    let (m0, fp0, s0) = (c.daz("materials", json!({"id": s.g9}))?, op(c, "fingerprint")?, op(c, "state")?);
    let (call, _) = load_package(c, &manifest, vec![]);
    let (m1, fp1, s1) = (c.daz("materials", json!({"id": s.g9}))?, op(c, "fingerprint")?, op(c, "state")?);
    let fd = fingerprint_diff(at(&fp0, "values"), at(&fp1, "values"));
    let changed: Vec<Value> = m0.as_object().into_iter().flatten()
        .filter(|(k, v)| !py_eq(v, &get(&m1, k))).map(|(k, _)| json!(k)).collect();
    let added_keys: Vec<Value> = fd.added.keys().take(10).map(|k| json!(k)).collect();
    let rec = json!({"text": clip(&call.text, 600), "materials_changed": changed,
        "fingerprint": {"changed": first_n(&fd.changed, 10), "removed": first_n(&fd.removed, 10), "added": added_keys}});
    c.data.insert("planted".into(), rec.clone());
    let t = &call.text;
    c.check("a load that fails part-way (its map loaded, then its clothing file is missing) is failed with the \
        loader's reason and the scene is put back: the map, the material values, every node and property (rule D12)",
        call.data.is_none() && t.contains("McMissing") && t.contains("The scene was put back") && py_eq(&m1, &m0)
            && fd.kept() && fd.added.is_empty() && py_eq(at(&s1, "undo_caption"), at(&s0, "undo_caption")),
        rec);
    Ok(())
}

fn figure_package(c: &mut DazCheck, s: &mut Loads) -> Step {
    let manifest = s.manifest_of("figure");
    let pose = list(at(&manifest, "assets")).into_iter().find(|a| at(a, "type") == "pose").expect("a pose asset");
    let (fp0, s0) = (op(c, "fingerprint")?, op(c, "state")?);
    let (call, _) = load_package(c, &s.file("figure"), vec![]);
    let (fp1, s1) = (op(c, "fingerprint")?, op(c, "state")?);
    c.data.insert("figure".into(), json!({"result": call.shown(), "seconds": call.seconds}));
    c.must("load_from_blender loads the figure package (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let morphs = list(at(&d, "morphs"));
    let morph = morphs.first().cloned().unwrap_or_else(|| json!({}));
    let dirs = list(at(&d, "content_directories"));
    let expect_value = at(&s.expect, "value").as_f64().unwrap_or(f64::NAN);
    let ok = morphs.len() == 1 && py_eq(&get(&morph, "name"), at(&s.expect, "morph"))
        && (get(&morph, "value").as_f64().unwrap_or(0.0) - expect_value).abs() < 1e-4
        && get(&morph, "mapped") == false && get(&morph, "updated") == false
        && list(at(&d, "poses")).len() == 1 && at(&list(at(&d, "poses"))[0], "channels").as_f64().unwrap_or(0.0) > 0.0
        && dirs.len() == 1 && same_path(at(&dirs[0], "path"), at(&s.handoff, "content_dir"))
        && at(&dirs[0], "mapped") == false && at(&d, "undo") == UNDO
        && list(at(&d, "warnings")).iter().any(|w| py_str(w).contains("is not a Daz content directory"));
    let shown: Map<String, Value> = ["morphs", "poses", "content_directories", "warnings", "undo"].iter()
        .map(|k| (k.to_string(), at(&d, k).clone())).collect();
    c.check("the result lists the morph with Blender's value, the pose, the content directory as not mapped (with the \
        loader's warning) and the undo step (rule D12)", ok, Value::Object(shown));
    let values = at(&fp1, "values").as_object().cloned().unwrap_or_default();
    let dialled = lookup(&values, &s.root, &(Who::Morph, py_str(at(&s.expect, "morph"))));
    let want = pose_values(at(&pose, "path"), &get(&pose, "shown"));
    let mut off = Map::new();
    for (k, v) in &want {
        let got = lookup(&values, &s.root, k);
        let differs = match (got.as_f64(), v.as_f64()) {
            (Some(g), Some(w)) => (g - w).abs() > 0.01,
            _ => true,
        };
        if differs {
            off.insert(channel_name(k), json!([v, got]));
        }
    }
    c.data["figure"]["pose"] = json!({"channels": want.len(), "off": first_items(&off, 20)});
    c.check("Daz Studio shows the morph at Blender's value and every channel the pose preset sets (rule D12)",
        dialled.as_f64().is_some_and(|m| (m - expect_value).abs() < 1e-4) && want.len() > 100 && off.is_empty(),
        json!({"morph": dialled, "channels": want.len(), "off": first_items(&off, 8)}));
    c.check("the load is one undo step named DazBlenderMCP load_from_blender (rule D12)",
        at(&s1, "undo_caption") == UNDO && at(&s0, "undo_caption") != UNDO,
        json!([at(&s0, "undo_caption"), at(&s1, "undo_caption")]));
    let n1 = op(c, "nodes")?;
    let u = op(c, "undo")?;
    let (fp2, n2) = (op(c, "fingerprint")?, op(c, "nodes")?);
    let fd = fingerprint_diff(at(&fp0, "values"), at(&fp2, "values"));
    let after = at(&fp2, "values");
    let left: Map<String, Value> = fd.added.keys().map(|k| (k.clone(), at(after, k).clone())).collect();
    let rec = json!({"undo": u, "changed": first_n(&fd.changed, 20), "removed": first_n(&fd.removed, 20),
        "left": first_items(&left, 20), "nodes": [list(&n1).len(), list(&n2).len()]});
    c.data["figure"]["undo"] = rec.clone();
    let zeros = left.values().all(|v| py_eq(v, &json!(0)));
    c.check("one undo puts every bone and property back as it was before the load (rule D12)",
        at(&u, "undone") == UNDO && fd.kept() && zeros, rec);
    let own = format!("{}~{}/Value", s.root, py_str(at(&s.expect, "morph")));
    let others: Vec<&String> = left.keys()
        .filter(|k| **k != own && !(k.starts_with(&format!("{}/", s.root)) && k.contains('~') && k.ends_with("/Value")))
        .collect();
    c.check("what that undo leaves is the loaded morph on the figure and auto-follow morphs on fitted items, each at 0, \
        nothing else (rule D12; human decision 2026-12-06)", left.contains_key(&own) && others.is_empty() && zeros,
        json!({"left": left, "others": others}));
    Ok(())
}

fn bake_package(c: &mut DazCheck, s: &mut Loads) -> Step {
    let manifest = s.manifest_of("bake");
    let maps: Vec<Value> = list(at(&manifest, "assets")).into_iter().filter(|a| at(a, "type") == "displacement").collect();
    let m0 = c.daz("materials", json!({"id": s.g9}))?;
    let (call, _) = load_package(c, &s.file("bake"), vec![]);
    let m1 = c.daz("materials", json!({"id": s.g9}))?;
    c.data.insert("bake".into(), json!({"result": call.shown(), "seconds": call.seconds}));
    c.must("load_from_blender loads the bake package (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let num = |row: &Value, key: &str| row.get(key).map_or(1e9, |v| v.as_f64().unwrap_or(f64::NAN));
    let mut wrong = Vec::new();
    for a in &maps {
        let row = get(&m1, &py_str(at(a, "material")));
        let row = if row.is_null() { json!({}) } else { row };
        let ok = same_path(&get(&row, "map"), at(a, "path"))
            && (num(&row, "Minimum Displacement") - at(a, "displacement_min").as_f64().unwrap_or(f64::NAN)).abs() < 1e-6
            && (num(&row, "Maximum Displacement") - at(a, "displacement_max").as_f64().unwrap_or(f64::NAN)).abs() < 1e-6
            && py_eq(&get(&row, "Displacement Strength"), &json!(1));
        if !ok {
            wrong.push(json!([at(a, "material"), row]));
        }
    }
    let materials: BTreeSet<String> = maps.iter().map(|a| py_str(at(a, "material"))).collect();
    let others: Vec<Value> = m0.as_object().into_iter().flatten()
        .filter(|(k, v)| !materials.contains(*k) && !py_eq(&get(&m1, k), v)).map(|(k, _)| json!(k)).collect();
    c.check("each map is on its material's Displacement Strength with its range, and no other material changed (rule \
        D12)", !maps.is_empty() && list(at(&d, "maps")).len() == maps.len() && wrong.is_empty() && others.is_empty(),
        json!({"maps": at(&d, "maps"), "wrong": wrong, "others": others}));
    let u = op(c, "undo")?;
    let m2 = c.daz("materials", json!({"id": s.g9}))?;
    let changed: Vec<Value> = m0.as_object().into_iter().flatten()
        .filter(|(k, v)| !py_eq(v, &get(&m2, k))).map(|(k, _)| json!(k)).collect();
    let rec = json!({"undo": u, "changed": changed});
    c.data["bake"]["undo"] = rec.clone();
    c.check("one undo takes the maps and the values off again (rule D12)",
        at(&u, "undone") == UNDO && py_eq(&m2, &m0), rec);
    Ok(())
}

fn clothing_package(c: &mut DazCheck, s: &mut Loads) -> Step {
    let manifest = s.manifest_of("clothing");
    let asset = list(at(&manifest, "assets")).into_iter().next().expect("a clothing asset");
    let (f0, s0, n0) = (c.daz("followers", json!({"id": s.g9}))?, op(c, "state")?, op(c, "nodes")?);
    let (call, seen) = load_package(c, &s.file("clothing"), vec![]);
    let (f1, s1, n1) = (c.daz("followers", json!({"id": s.g9}))?, op(c, "state")?, op(c, "nodes")?);
    c.data.insert("clothing".into(), json!({"result": call.shown(), "seconds": call.seconds,
        "presence": first_n(&seen, 80)}));
    c.must("load_from_blender loads the clothing package (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let new = new_items(&f1, &ids(&f0));
    let clothing = list(at(&d, "clothing"));
    let row = clothing.first().cloned().unwrap_or_else(|| json!({}));
    let saved = at(&asset, "saved_path");
    let data = Path::new(&py_str(at(&s.handoff, "content_dir"))).join("data").join("DazBlenderBridge").join("Clothing")
        .join(py_str(at(&asset, "name")));
    c.check("the clothing is fitted to Genesis 9 (the Transfer Utility) and saved as a wearable asset into the content \
        directory (rule D12)",
        new.len() == 1 && py_eq(at(&new[0], "name"), at(&s.expect, "clothing")) && clothing.len() == 1
            && get(&row, "figure") == "Genesis 9" && same_path(&get(&row, "saved"), saved)
            && Path::new(&py_str(saved)).is_file() && data.is_dir(),
        json!({"new": new, "clothing": clothing, "warnings": first_n(&list(at(&d, "warnings")), 5)}));
    let groups = new.first().map(|n| list(at(n, "face_groups")));
    c.check("the clothing has Daz's own clothing's smoothing and content type, as the loader reads them back (rule D12, \
        plan item 31)",
        py_eq(&get(&row, "smoothing"), &smoothing(&default_smoothing()))
            && get(&row, "content_type") == "Follower/Wardrobe" && new.len() == 1
            && groups.as_ref().is_some_and(|g| g.len() > 1),
        json!({"row": row, "face_groups": groups.map(|g| first_n(&g, 8))}));
    fresh_and_busy(c, "the presence stays fresh and shows busy while it loads, within the client's minute (rules M6, \
        D12; not due for a load under 5 s)", call.seconds, &seen, true);
    let u = op(c, "undo")?;
    let (f2, s2, n2) = (c.daz("followers", json!({"id": s.g9}))?, op(c, "state")?, op(c, "nodes")?);
    let (ids0, ids1, ids2) = (ids(&n0), ids(&n1), ids(&n2));
    let both: Vec<Value> = ids0.iter().chain(&ids1).cloned().collect();
    let loaded = new_items(&n1, &ids0);
    let rec = json!({"undo": u, "followers": f2,
        "node_count": [at(&s0, "node_count"), at(&s1, "node_count"), at(&s2, "node_count")],
        "loaded": loaded, "left": new_items(&n2, &ids0), "back": new_items(&n2, &both), "gone": new_items(&n0, &ids2)});
    c.data["clothing"]["undo"] = rec.clone();
    c.check("one undo takes the load's step off the undo list (rule D12)",
        at(&u, "undone") == UNDO && at(&u, "redo_caption") == UNDO
            && py_eq(at(&u, "undo_caption"), at(&s0, "undo_caption")), u.clone());
    let as_set = |v: &[Value]| v.iter().map(Value::to_string).collect::<BTreeSet<String>>();
    let loaded_rows: Vec<Value> = loaded.iter().map(|n| json!([at(n, "path"), at(n, "cls")])).collect();
    let fitted = json!([[format!("{}/{}", s.root, py_str(at(&asset, "name"))), "DzFigure"]]);
    c.check("and leaves the fitted clothing as it was, nothing else: DazBlenderBridge fits clothing outside the undo \
        history, so no unfitted mesh comes back (rule D12; human decision 2026-12-06)",
        py_eq(&f2, &f1) && py_eq(at(&s2, "node_count"), at(&s1, "node_count")) && as_set(&ids2) == as_set(&ids1)
            && list(&rec["back"]).is_empty() && py_eq(&Value::Array(loaded_rows), &fitted),
        rec);
    let s3 = op(c, "state")?;
    let (ok, text) = load_refused(c, json!({"manifest": s.file("clothing")}), &["already exist", "replace: true"]);
    let s4 = op(c, "state")?;
    c.check("loading it again is refused while its saved asset exists, and nothing changes (rule D12)",
        ok && py_eq(at(&s4, "node_count"), at(&s3, "node_count"))
            && py_eq(at(&s4, "undo_caption"), at(&s3, "undo_caption")), json!(text));
    let (again, _) = load_package(c, &s.file("clothing"), vec![("replace", json!(true))]);
    c.data["clothing"]["replace"] = again.shown();
    let d2 = again.d();
    c.check("with replace: true it loads and overwrites the saved asset, listing what it replaced (rule D12)",
        again.ok() && truthy(at(&d2, "replaced")) && list(at(&d2, "clothing")).len() == 1
            && Path::new(&py_str(saved)).is_file(),
        if again.ok() { json!({"replaced": at(&d2, "replaced"), "clothing": at(&d2, "clothing")}) } else { json!(again.text) });
    Ok(())
}

/// Plan item 31: the packages sent with smoothing off, and with the item's own face group, a content type and 4
/// smoothing iterations: Daz Studio's fitted items have them, and load_from_blender says so.
fn clothing_options(c: &mut DazCheck, s: &mut Loads) -> Step {
    let options = at(&s.expect, "options").as_object().cloned().unwrap_or_default();
    for (name, expected) in options {
        let f0 = c.daz("followers", json!({"id": s.g9}))?;
        let (call, _) = load_package(c, &s.file(&name), vec![]);
        let f1 = c.daz("followers", json!({"id": s.g9}))?;
        c.data.insert(name.clone(), json!({"result": call.shown(), "seconds": call.seconds}));
        let new = new_items(&f1, &ids(&f0));
        let d = call.d();
        let row = if call.ok() { list(at(&d, "clothing")).first().cloned().unwrap_or_else(|| json!({})) } else { json!({}) };
        let groups = (new.len() == 1).then(|| list(at(&new[0], "face_groups")));
        let own = groups.as_ref().is_some_and(|g| py_eq(&Value::Array(g.clone()), &json!([at(&s.expect, "clothing")])));
        let ok = call.data.is_some() && list(at(&d, "clothing")).len() == 1 && get(&row, "saved").is_null()
            && py_eq(&get(&row, "smoothing"), &smoothing(at(&expected, "smoothing")))
            && py_eq(&get(&row, "content_type"), at(&expected, "content_type"))
            && groups.as_ref().is_some_and(|g| own == (at(&expected, "face_groups") == "blender") && (own || g.len() > 1));
        let face_groups = match &groups {
            Some(g) if !g.is_empty() => first_n(g, 8),
            Some(_) => json!([]),
            None => Value::Null,
        };
        c.check(&format!("{name}: loaded and fitted with the smoothing ({}), content type ({}) and face groups ({}) it \
            was sent with (rule D12, plan item 31)", py_dumps(at(&expected, "smoothing")),
            py_str(at(&expected, "content_type")), py_str(at(&expected, "face_groups"))), ok,
            json!({"row": row, "face_groups": face_groups,
                "text": if call.ok() { Value::Null } else { json!(clip(&call.text, 400)) }}));
    }
    Ok(())
}

fn missing(c: &mut DazCheck, s: &mut Loads) -> Step {
    let before = op(c, "state")?;
    let call = c.called("load_from_blender", json!({"manifest": s.file("figure")}), 90.0);
    let after = op(c, "state")?;
    c.check("without DazBlenderBridge's Daz scripts load_from_blender says it is not installed and changes nothing \
        (rule D12; the main run, with them, is the negative control)",
        is_error(&call.r) && call.text.contains("failed") && call.text.contains("DazBlenderBridge is not installed")
            && py_eq(&after, &before),
        json!(clip(&call.text, 400)));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn json_dumps_is_python_s() {
        assert_eq!(py_dumps(&json!({"type": "a", "iterations": 4, "collide": true, "x": null, "l": [1, 2.5]})),
            r#"{"type": "a", "iterations": 4, "collide": true, "x": null, "l": [1, 2.5]}"#);
        assert_eq!(py_dumps(&Value::Null), "null");
        assert_eq!(py_dumps(&json!("é")), r#""\u00e9""#);
    }

    #[test]
    fn normpath_is_python_s() {
        assert_eq!(normpath("C:/a/b/../c/./d"), r"C:\a\c\d");
        assert_eq!(normpath(r"C:\a\..\..\b"), r"C:\b");
        assert!(same_path(&json!("C:/Work/X"), &json!(r"c:\work\x\")));
    }

    #[test]
    fn a_pose_preset_gives_its_channels_and_the_lookup_finds_them() {
        let dir = util::TempDir::new("xtask-daz5b").unwrap();
        let duf = dir.path().join("p.duf");
        fs::write(&duf, r#"{"scene": {"animations": [
            {"url": "name://@selection/l_forearm:?rotation/y/value", "keys": [[0, 20]]},
            {"url": "name://@selection:?translation/x/value", "keys": [[0, 5]]},
            {"url": "name://@selection#McSmile:?value", "keys": [[0, 0.5]]},
            {"url": "name://@selection/hip:?rotation/x/value", "keys": [[0, 1]]},
            {"url": "name://@selection/hip:?center_point/x/value", "keys": [[0, 9]]}]}}"#).unwrap();
        let shown = json!({"name://@selection/hip:?rotation/x/value": [3]});
        let v = pose_values(&json!(duf.display().to_string()), &shown);
        let names: Vec<String> = v.iter().map(|(k, _)| channel_name(k)).collect();
        assert_eq!(names, ["l_forearm/YRotate", "None/XTranslate", "morph/McSmile", "hip/XRotate"]);
        assert_eq!(v[3].1, json!(3));
        let values: Map<String, Value> = serde_json::from_value(json!({"G/hip/l_forearm/YRotate": 20,
            "G/hip/G Shirt/hip/l_forearm/YRotate": 20, "G/XTranslate": 5, "G~McSmile/Value": 0.5,
            "G/G Shirt~McSmile/Value": 0})).unwrap();
        assert_eq!(lookup(&values, "G", &v[0].0), json!(20));
        assert_eq!(lookup(&values, "G", &v[1].0), json!(5));
        assert_eq!(lookup(&values, "G", &v[2].0), json!(0.5));
        assert_eq!(lookup(&values, "G", &v[3].0), Value::Null);
    }
}
