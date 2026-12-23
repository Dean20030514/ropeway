// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 5c [--bridge <repo>] [--repo-scripts]`: plan item 5c's acceptance, Daz side, in an isolated
//! Daz Studio instance (heavy: one Daz run with Genesis 9). Ported from tests/daz/accept_item5c.py and check_item5c.py
//! (plan item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run (instance McItem5c) goes through
//! daz-run with tests/daz/item5a_scene.dsa and the check `accept daz-check 5c`; DBB_SCRIPTS is DazBlenderBridge's Daz
//! scripts (--bridge, default ..\bridge, which must write exchange format 0.10 or later). export_to_blender
//! writes <run>/pkg-anim (with animation) and <run>/pkg-still, which `cargo xtask accept blender 5c` imports next.
//! Content is read from the user's content library, never written there. Afterwards, with Daz closed: the scene script
//! cleared the scene, the real profile and DazScriptServer's settings and token file are unchanged, and the instance
//! folder and key are gone. --repo-scripts runs the repository's tool script (DBMCP_SCRIPTS) instead of the DLL's
//! built-in copy (not for the final acceptance). Writes work/daz-runs/item5c-<time>.json; exit 0 = everything passed,
//! 3 = a Daz is open (never closed here).
//!
//! The check (the scene script's ops "animate" and "keys" are this item's) loads Genesis 9 and a shirt (read only),
//! keys bones, the figure's translation and a shape morph over frames 0-29 with the time at frame 12, then:
//!   export_to_blender with animation: true writes <run>/pkg-anim: the result's animation, the manifest's timeline and
//!       the figure's animation; DazBlenderBridge's validator (--strict); every key, the time, the play range, the node
//!       count and the undo list as they were.
//!   without animation (the negative control) writes <run>/pkg-still: no timeline, the result's animation null.
//! Rules: protocol/SPEC.md D11 (named in each check).

use super::daz::{DazCheck, Step, finish_record, plugin_is_this_build, run_steps};
use super::daz5a::{Bridge, drive_mode, first_n, list, load, op, record5, run_of, start, validated};
use crate::live::{at, get, py_eq, py_sorted, py_str, read_json};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;

const USAGE: &str = "usage: cargo xtask accept daz 5c [--bridge <repo>] [--repo-scripts]";
const LAST: i64 = 29; // the play range is frames 0-LAST,
const CURRENT: i64 = 12; // the time frame CURRENT

pub fn main(mut args: Vec<String>) -> u8 {
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let bridge = match Bridge::take(&mut args) {
        Ok(b) => b,
        Err(code) => return code,
    };
    if !args.is_empty() {
        println!("{USAGE}");
        return 2;
    }
    if let Err(code) = bridge.has("dbb_export.js") {
        return code;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let mut record = record5(repo_scripts, &digest, &bridge);
    record.insert("checks".into(), json!([]));
    if drive_mode(&mut record, "5c", "main", "Item5c", &bridge, repo_scripts, true, Map::new()) == Err(3) {
        return 3;
    }
    let extra: Vec<String> = run_of(&record, "main")
        .map(|run| format!("packages for cargo xtask accept blender 5c: {} {}", run.join("pkg-anim").display(),
            run.join("pkg-still").display()))
        .into_iter()
        .collect();
    finish_record(record, "item5c", "item 5c acceptance (Daz side)", &extra)
}

/// The exchange format version DazBlenderBridge's Daz exporter writes (its dbb_export.js), not one pinned here.
fn bridge_format(repo: &str) -> String {
    let path = Path::new(repo).join("daz").join("Scripts").join("DazBlenderBridge").join("dbb_export.js");
    let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    text.lines()
        .find_map(|l| l.strip_prefix("const FORMAT_VERSION = \"").and_then(|r| r.strip_suffix("\";")))
        .filter(|v| !v.contains('"'))
        .unwrap_or_else(|| panic!("{}: no FORMAT_VERSION", path.display()))
        .to_string()
}

/// A package's manifest and the ids of its objects whose record has an animation.
fn manifest_of(folder: &Path) -> (Value, Vec<Value>) {
    let read = |p: &Path| read_json(p).unwrap_or_else(|| panic!("{}: missing or not JSON", p.display()));
    let manifest = read(&folder.join("manifest.json"));
    let animated = list(at(&manifest, "objects")).into_iter()
        .filter(|e| crate::live::truthy(&get(&read(&folder.join(py_str(at(e, "file")))), "animation")))
        .map(|e| at(&e, "id").clone())
        .collect();
    (manifest, animated)
}

/// The keyed properties whose keys differ between two reads of the keys op.
fn changed_keys(k0: &Value, k1: &Value) -> Vec<String> {
    let (a, b) = (at(k0, "keyed"), at(k1, "keyed"));
    let names: BTreeSet<String> = a.as_object().into_iter().chain(b.as_object()).flat_map(|m| m.keys().cloned()).collect();
    names.into_iter().filter(|k| !py_eq(&get(a, k), &get(b, k))).collect()
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps(&args, "5c", |c| {
        start(c, "presence lists the tools of plan item 5a, export_to_blender among them (rule D1)", "export_to_blender")?;
        let g9 = load(c)?;
        let morph = animate(c, &g9)?;
        export_animated(c, &g9, &morph)?;
        export_still(c, &g9)
    })
}

fn keys(c: &mut DazCheck, g9: &Value) -> Result<Value, super::daz::Stop> {
    c.daz("keys", json!({"id": g9}))
}

fn animate(c: &mut DazCheck, g9: &Value) -> Result<Value, super::daz::Stop> {
    let picked = c.daz("pick_morphs", json!({"id": g9, "count": 1}))?;
    let names = list(at(&picked, "names"));
    c.must("the figure has a shape morph to key", names.len() == 1, picked.clone())?;
    let morph = names[0].clone();
    let got = c.daz("animate", json!({"id": g9, "morph": morph, "last": LAST, "current": CURRENT}))?;
    let k = keys(c, g9)?;
    c.data.insert("animate".into(), json!({"morph": morph, "got": got, "keyed": at(&k, "count"), "time": at(&k, "time"),
        "play": at(&k, "play")}));
    let step = at(&k, "step").as_i64().unwrap_or(0);
    let keyed = py_sorted(at(&k, "keyed").as_object().into_iter().flat_map(|m| m.keys().map(|n| json!(n))));
    c.must("the scene is animated: six properties keyed, play range 0-29, the time at frame 12",
        py_eq(at(&got, "properties"), &json!(6)) && at(&k, "count").as_i64().unwrap_or(0) >= 6
            && py_eq(at(&k, "play"), &json!([0, LAST * step])) && py_eq(at(&k, "time"), &json!(CURRENT * step)),
        json!({"got": got, "keyed": keyed, "play": at(&k, "play"), "time": at(&k, "time")}))?;
    Ok(morph)
}

fn export_animated(c: &mut DazCheck, g9: &Value, morph: &Value) -> Step {
    c.daz("select", json!({"ids": [g9]}))?;
    let (s0, k0) = (op(c, "state")?, keys(c, g9)?);
    let folder = util::slashes(&c.run.join("pkg-anim"));
    let call = c.called("export_to_blender", json!({"nodes": ["Genesis9"], "folder": folder, "morphs": [morph],
        "animation": true}), 120.0);
    let (s1, k1) = (op(c, "state")?, keys(c, g9)?);
    c.data.insert("export_anim".into(), json!({"result": call.shown(), "seconds": call.seconds}));
    c.must("export_to_blender with animation: true writes the package (rule D11)",
        call.ok() && Path::new(&folder).join("manifest.json").is_file(), call.shown())?;
    let d = call.d();
    let (manifest, animated) = manifest_of(Path::new(&folder));
    let timeline = get(&manifest, "timeline");
    c.data["export_anim"]["timeline"] = timeline.clone();
    c.data["export_anim"]["animated"] = json!(animated);
    let format = bridge_format(&py_str(&get(&c.job, "bridgeRepo")));
    c.check("the manifest has the play range as its timeline: 30 fps, frames 0-29, the current frame 12 (rule D11; the \
        exchange format DazBlenderBridge's exporter writes)",
        py_eq(&timeline, &json!({"fps": 30, "start_frame": 0, "frame_count": LAST + 1, "current_frame": CURRENT}))
            && py_eq(at(&manifest, "format_version"), at(&d, "format_version"))
            && at(&d, "format_version") == format.as_str(),
        timeline);
    c.check("the figure's record has its animation, and the result gives the frame rate, frames, animated objects and \
        vertex caches, none without simulation (rule D11)",
        animated.contains(&json!("Genesis9"))
            && py_eq(at(&d, "animation"), &json!({"fps": 30, "frames": LAST + 1, "objects": animated.len(), "caches": 0})),
        json!({"result": at(&d, "animation"), "animated": animated}));
    let changed = changed_keys(&k0, &k1);
    c.check("every key, the time and the play range are as they were (rule D11)",
        changed.is_empty() && py_eq(at(&k0, "time"), at(&k1, "time")) && py_eq(at(&k0, "play"), at(&k1, "play"))
            && at(&k0, "count").as_i64().unwrap_or(0) >= 6,
        json!({"changed": first_n(&changed.iter().map(|k| json!(k)).collect::<Vec<_>>(), 10),
            "changed_count": changed.len(), "time": [at(&k0, "time"), at(&k1, "time")],
            "play": [at(&k0, "play"), at(&k1, "play")], "keyed": at(&k0, "count")}));
    c.check("the scene keeps its nodes and selection and nothing goes into the undo history (rule D11)",
        py_eq(at(&s0, "node_count"), at(&s1, "node_count")) && py_eq(at(&s0, "selection"), at(&s1, "selection"))
            && py_eq(at(&s0, "undo_caption"), at(&s1, "undo_caption")),
        json!({"nodes": [at(&s0, "node_count"), at(&s1, "node_count")],
            "undo": [at(&s0, "undo_caption"), at(&s1, "undo_caption")]}));
    c.check("it takes less than the client's minute (rule M6)", call.seconds < 55.0, json!(call.seconds));
    validated(c, "DazBlenderBridge's validator accepts the package (--strict)", &folder);
    Ok(())
}

fn export_still(c: &mut DazCheck, g9: &Value) -> Step {
    let folder = util::slashes(&c.run.join("pkg-still"));
    let k0 = keys(c, g9)?;
    let call = c.called("export_to_blender", json!({"nodes": ["Genesis9"], "folder": folder}), 120.0);
    let k1 = keys(c, g9)?;
    let ok = call.ok() && Path::new(&folder).join("manifest.json").is_file();
    let (manifest, animated) = if ok { manifest_of(Path::new(&folder)) } else { (json!({}), Vec::new()) };
    c.data.insert("export_still".into(), json!({"result": call.shown(), "seconds": call.seconds}));
    let d = call.d();
    let result = if d.get("animation").is_some() { get(&d, "animation") } else { json!(call.text) };
    c.check("without animation the package has no timeline and no object animation, and the result's animation is \
        null (rule D11; the negative control of the export above)",
        ok && manifest.get("timeline").is_none() && animated.is_empty() && at(&d, "animation").is_null()
            && py_eq(at(&k0, "keyed"), at(&k1, "keyed")) && py_eq(at(&k0, "time"), at(&k1, "time")),
        json!({"result": result, "timeline": get(&manifest, "timeline"), "animated": animated}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn changed_keys_are_those_that_differ_on_either_side() {
        let a = json!({"keyed": {"x": [[0, 1]], "y": [[0, 2]], "gone": [[0, 3]]}});
        let b = json!({"keyed": {"x": [[0, 1.0]], "y": [[0, 5]], "new": [[0, 1]]}});
        assert_eq!(changed_keys(&a, &b), ["gone", "new", "y"]);
    }
}
