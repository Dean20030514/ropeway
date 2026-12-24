// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 5d [--handoff <file>] [--bridge <repo>] [--repo-scripts]`: plan item 5d's acceptance, Daz
//! side, in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9). Ported from tests/daz/accept_item5d.py
//! and check_item5d.py (plan item 37), with tests/anim_preset.py.
//!
//! Runs after `cargo xtask accept blender 5d`: --handoff is its handoff.json (default: the newest one under
//! work/blender-runs/item5d-*), naming the animated packages Blender sent and their temporary content directory (inside
//! that run's folder; no Daz maps it). Needs the built plugin installed: it refuses to run against another copy. The
//! run (instance McItem5d) goes through daz-run with tests/daz/item5a_scene.dsa and the check `accept daz-check 5d`;
//! ROPEWAY_SCRIPTS is DazBlenderBridge's Daz scripts (--bridge, default ..\bridge, from its commit 57d57e2 on:
//! earlier loaders leave the play range cut to the package's frames after undo). Genesis 9 is read from the user's
//! content library, never written there. Afterwards, with Daz closed: the scene script cleared the scene, the real
//! profile and DazScriptServer's settings and token file are unchanged, and the instance folder and key are gone.
//! --repo-scripts runs the repository's tool script (ROPEWAY_TOOL_SCRIPTS) instead of the DLL's built-in copy (not for the
//! final acceptance). Writes work/daz-runs/item5d-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
//!
//! The check (the scene script's ops "timeline", "prekey", "sample" and "bridge_load" are this item's), with the
//! handoff's packages (anim, frames 0-29 of the animation Daz keyed in plan item 5c; range, its frames 5-14; still, the
//! pose at frame 12), loads Genesis 9, sets Daz Studio to 24 fps, frames 0-100, play range 10-60, the time at frame 7,
//! and keys l_upperarm's Z rotation at frames 5 and 40. Then:
//!   planted: anim with a second pose preset that lacks a frame: the first keys the figure after DazBlenderBridge set
//!       the timeline, the second fails; the call fails and every key and the timeline are as they were.
//!       DazBlenderBridge's loader called directly in an undo hold that is then cancelled does the same from its commit
//!       57d57e2 (before it the play range stayed cut to the package's frames: the tool's own repair is for those);
//!   anim: the result's timeline and the pose's frames, keys and blocked channels; Daz Studio at 30 fps, frames 0-29,
//!       the time at frame 12; at frames 0, 5, 8, 10, 12, 20 and 29 Daz shows each channel's preset value (but those it
//!       reports as blocked) and the values Daz keyed in plan item 5c; the key outside the range stays; one undo puts
//!       every key and the timeline back;
//!   range: Daz Studio at frames 5-14, the time at frame 12, the preset's values at frames 5, 9 and 14;
//!   still: no timeline in the result, Daz Studio's timeline as it was.
//! Rules: protocol/SPEC.md D12 (named in each check).

use super::blender5d::{ROUND_TRIP, ROUND_TRIP_TOLERANCE, preset_series, read_preset};
use super::daz::{DazCheck, Step, Stop, finish_record, plugin_is_this_build, run_steps_with};
use super::daz5a::{Bridge, drive_mode, first_items, first_n, fresh_and_busy, list, op, record5};
use super::daz5b::{Loads, UNDO, copy, each, handoff_file, load_figure, load_package, setup, start_loads};
use crate::live::{at, clip, get, py_eq, py_str, read_json};
use crate::util;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;

const USAGE: &str = "usage: cargo xtask accept daz 5d [--handoff <file>] [--bridge <repo>] [--repo-scripts]";
const STEP: i64 = 160; // Daz Studio's ticks per frame at 30 fps (4800 a second)
const PREKEYED: &str = "Genesis9/l_upperarm:ZRotate"; // the keys op's name for it
const FRAMES: [i64; 7] = [0, 5, 8, 10, 12, 20, 29];
const TOLERANCE: f64 = 0.01; // degrees, cm or slider units

/// 24 fps, frames 0-100, play range 10-60, the time at frame 7.
fn before() -> Value {
    json!({"step": 200, "anim": [0, 100 * 200], "play": [10 * 200, 60 * 200], "time": 7 * 200})
}

fn prekeys() -> Value {
    json!([["l_upperarm", "ZRotate", 5 * 200, 15.0], ["l_upperarm", "ZRotate", 40 * 200, 5.0]])
}

pub fn main(mut args: Vec<String>) -> u8 {
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let (bridge, handoff) = match (Bridge::take(&mut args), handoff_file(&mut args, "item5d")) {
        (Ok(b), Ok(h)) => (b, h),
        (Err(code), _) | (_, Err(code)) => return code,
    };
    if !args.is_empty() {
        println!("{USAGE}");
        return 2;
    }
    let Some(handoff_file) = handoff.filter(|f| f.is_file()) else {
        println!("no handoff: run cargo xtask accept blender 5d first, or give --handoff <file>");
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
    let mut extra = Map::new();
    extra.insert("handoff".into(), handoff);
    if drive_mode(&mut record, "5d", "main", "Item5d", &bridge, repo_scripts, true, extra) == Err(3) {
        return 3;
    }
    finish_record(record, "item5d", "item 5d acceptance (Daz side)", &[])
}

// ---------------------------------------------------------------- the check (inside daz-run)

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "5d", setup, |c, s| {
        start_loads(c, s, "presence lists the tools, load_from_blender among them (rule D1)", &["anim", "range", "still"],
            "the handoff names the three packages Blender sent, each there")?;
        load_figure(c, s)?;
        prepare(c, s)?;
        each(c, s, &[("planted", planted), ("anim", anim), ("frame_range", frame_range), ("still", still)]);
        Ok(())
    }, |_, _| {})
}

pub(super) fn keys(c: &mut DazCheck, s: &Loads) -> Result<Value, Stop> {
    c.daz("keys", json!({"id": s.g9}))
}

pub(super) fn timeline(c: &mut DazCheck) -> Result<Value, Stop> {
    op(c, "timeline")
}

/// The keyed properties whose keys differ between two reads of the keys op.
pub(super) fn changed_keys(k0: &Value, k1: &Value) -> Vec<Value> {
    let (a, b) = (at(k0, "keyed"), at(k1, "keyed"));
    let names: BTreeSet<String> = a.as_object().into_iter().chain(b.as_object()).flat_map(|m| m.keys().cloned()).collect();
    names.into_iter().filter(|k| !py_eq(&get(a, k), &get(b, k))).map(Value::String).collect()
}

/// A package's manifest, its pose asset and the pose preset's values: URL -> the value at each frame of its timeline.
pub(super) fn series_of(s: &Loads, kind: &str) -> (Value, Value, Map<String, Value>) {
    let manifest = s.manifest_of(kind);
    let pose = list(at(&manifest, "assets")).into_iter().find(|a| at(a, "type") == "pose").expect("a pose asset");
    let t = get(&manifest, "timeline");
    let number = |key: &str, default: i64| t.get(key).map_or(default, |v| v.as_i64().unwrap_or(default));
    let series = preset_series(at(&pose, "path"), number("fps", 30), number("start_frame", 0),
        number("frame_count", 1) as usize, &get(&pose, "shown"));
    (manifest, pose, series)
}

/// {url: [[frame, preset value, shown value], ...]} where Daz shows another value than the preset's.
pub(super) fn shown_off(series: &Map<String, Value>, first: i64, got: &Value, frames: &[i64]) -> Map<String, Value> {
    let mut off = Map::new();
    for (url, shown) in at(got, "values").as_object().into_iter().flatten() {
        for (frame, value) in frames.iter().zip(list(shown)) {
            let want = series.get(url).and_then(|v| v.get((frame - first) as usize)).cloned().unwrap_or(Value::Null);
            let differs = match (want.as_f64(), value.as_f64()) {
                (Some(w), Some(v)) => (v - w).abs() > TOLERANCE,
                _ => true,
            };
            if differs && let Value::Array(rows) = off.entry(url.clone()).or_insert_with(|| json!([])) {
                rows.push(json!([frame, want, value]));
            }
        }
    }
    off
}

/// The off channels the result does not report as blocked, and whether it lists only the first of its blocked ones.
pub(super) fn unexplained(off: &Map<String, Value>, pose: &Value) -> (Map<String, Value>, bool) {
    let blocked: BTreeSet<String> = list(&get(pose, "blocked")).iter().map(|b| py_str(at(b, "channel"))).collect();
    let left = off.iter().filter(|(u, _)| !blocked.contains(&u.replace("name://@selection", "")))
        .map(|(u, v)| (u.clone(), v.clone())).collect();
    let more = get(pose, "blocked_total").as_i64().unwrap_or(0) > list(&get(pose, "blocked")).len() as i64;
    (left, more)
}

/// The first pose of a result, {} for none.
pub(super) fn first_pose(d: &Value) -> Value {
    list(at(d, "poses")).first().cloned().unwrap_or_else(|| json!({}))
}

pub(super) fn sorted_urls(series: &Map<String, Value>) -> Vec<String> {
    let mut urls: Vec<String> = series.keys().cloned().collect();
    urls.sort();
    urls
}

fn prepare(c: &mut DazCheck, s: &mut Loads) -> Step {
    let tl = c.daz("timeline", json!({"set": before()}))?;
    let n = c.daz("prekey", json!({"id": s.g9, "keys": prekeys()}))?;
    let k = keys(c, s)?;
    let rec = json!({"timeline": tl, "keyed": at(&k, "keyed")});
    c.data.insert("prepare".into(), rec.clone());
    let pairs: Vec<Value> = list(&get(at(&k, "keyed"), PREKEYED)).iter()
        .map(|x| Value::Array(list(x).into_iter().take(2).collect())).collect();
    let has = |pair: Value| pairs.iter().any(|p| py_eq(p, &pair));
    c.must("the scene starts at 24 fps, frames 0-100, play range 10-60, the time at frame 7, with l_upperarm's Z \
        rotation keyed at frames 5 and 40",
        py_eq(&tl, &before()) && py_eq(&n, &json!(2)) && has(json!([1000, 15])) && has(json!([8000, 5])), rec)
}

/// anim plus a copy of its pose preset with one channel's key at frame 3 taken out.
fn planted(c: &mut DazCheck, s: &mut Loads) -> Step {
    let anim = s.manifest_of("anim");
    let pose = list(at(&anim, "assets")).into_iter().find(|a| at(a, "type") == "pose").expect("a pose asset");
    let mut duf = read_preset(at(&pose, "path"));
    let animations = list(at(at(&duf, "scene"), "animations"));
    let cut = animations.iter().find(|a| list(at(a, "keys")).len() > 1).map(|a| at(a, "url").clone())
        .expect("an animated channel");
    duf["scene"]["animations"] = Value::Array(animations.into_iter().map(|mut a| {
        if a["url"] == cut {
            let keys = list(&a["keys"]);
            let kept: Vec<Value> = keys.iter().take(3).chain(keys.iter().skip(4)).cloned().collect();
            a["keys"] = Value::Array(kept);
        }
        a
    }).collect());
    let folder = c.run.join("planted-preset");
    fs::create_dir(&folder).expect("<run>/planted-preset");
    let broken = util::slashes(&folder.join("McBroken.duf"));
    fs::write(&broken, duf.to_string()).expect("McBroken.duf");
    let mut copy_pose = pose.clone();
    copy_pose["name"] = json!("McBroken");
    copy_pose["path"] = json!(broken);
    let mut planted = anim.clone();
    let mut assets = list(at(&anim, "assets"));
    assets.push(copy_pose);
    planted["assets"] = Value::Array(assets);
    let manifest = copy(c, "planted", &planted);
    let (k0, tl0, s0) = (keys(c, s)?, timeline(c)?, op(c, "state")?);
    let (call, _) = load_package(c, &manifest, vec![]);
    let (k1, tl1, s1) = (keys(c, s)?, timeline(c)?, op(c, "state")?);
    let changed = changed_keys(&k0, &k1);
    let rec = json!({"cut": cut, "text": clip(&call.text, 800), "timeline": [tl0, tl1], "changed": first_n(&changed, 10)});
    c.data.insert("planted".into(), rec.clone());
    let t = &call.text;
    c.check("a load that fails part-way (DazBlenderBridge set the timeline, the first pose preset keyed the figure, the \
        second lacks a frame) is failed with the loader's reason, and every key and the timeline are as they were (rule \
        D12)",
        call.data.is_none() && t.contains("has no key at frame 3") && t.contains("The scene was put back")
            && !t.contains(" except ") && changed.is_empty() && py_eq(&tl1, &tl0)
            && py_eq(at(&s1, "undo_caption"), at(&s0, "undo_caption")),
        rec);
    let b = c.daz("bridge_load", json!({"id": s.g9, "manifest": manifest}))?;
    let (k2, tl2) = (keys(c, s)?, timeline(c)?);
    let back = py_eq(at(&k2, "keyed"), at(&k0, "keyed"));
    let direct = json!({"bridge": b, "timeline": tl2, "keys_back": back});
    c.data["planted"]["direct"] = direct.clone();
    // measured 2026-12-07 with DazBlenderBridge 205002e: the cancel put the play range back before the animation
    // range, so it stayed cut to the package's frames ([2000, 4640]); its 57d57e2 sets the ranges so that undo gives
    // them back. The tool's own repair stays for older loaders (negative control: rust/tests/daz_tools.rs)
    c.check("the same load through DazBlenderBridge's loader directly, in an undo hold that is then cancelled, puts \
        the keys and the whole timeline back too (DazBlenderBridge from its commit 57d57e2)",
        at(&b, "ok") == false && py_eq(at(at(&b, "during"), "step"), &json!(STEP)) && back && py_eq(&tl2, &tl0), direct);
    c.daz("timeline", json!({"set": tl0}))?;
    Ok(())
}

fn anim(c: &mut DazCheck, s: &mut Loads) -> Step {
    let (manifest, _, series) = series_of(s, "anim");
    let (k0, tl0) = (keys(c, s)?, timeline(c)?);
    let (call, seen) = load_package(c, &s.file("anim"), vec![]);
    let (k1, tl1, s1) = (keys(c, s)?, timeline(c)?, op(c, "state")?);
    c.data.insert("anim".into(), json!({"result": call.shown(), "seconds": call.seconds, "timeline": tl1}));
    c.must("load_from_blender loads the animated package (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let p = first_pose(&d);
    let blocked = list(&get(&p, "blocked"));
    let ok = py_eq(at(&d, "timeline"), at(&manifest, "timeline"))
        && py_eq(at(&manifest, "timeline"), &json!({"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12}))
        && list(at(&d, "poses")).len() == 1 && py_eq(&get(&p, "frames"), &json!(30))
        && get(&p, "keys").as_i64().unwrap_or(0) > 0 && at(&p, "keys").as_i64().is_some_and(|k| k % 30 == 0)
        && get(&p, "blocked").is_array() && get(&p, "blocked_total").as_i64().unwrap_or(-1) >= blocked.len() as i64
        && at(&d, "undo") == UNDO && at(&s1, "undo_caption") == UNDO;
    c.check("the result gives the timeline Daz Studio took (30 fps, frames 0-29, the current frame 12), the pose's \
        frames, keys and blocked channels, and the undo step (rule D12)", ok,
        json!({"timeline": at(&d, "timeline"), "poses": at(&d, "poses"), "undo": [at(&d, "undo"), at(&s1, "undo_caption")]}));
    let want = json!({"step": STEP, "anim": [0, 29 * STEP], "play": [0, 29 * STEP], "time": 12 * STEP});
    c.check("Daz Studio takes the package's frame rate, range and current frame: 30 fps, frames 0-29 as the animation \
        and play range, the time at frame 12 (rule D12)", py_eq(&tl1, &want), json!([tl0, tl1]));
    let got = c.daz("sample", json!({"id": s.g9, "urls": sorted_urls(&series), "frames": FRAMES}))?;
    let off = shown_off(&series, 0, &got, &FRAMES);
    let (left, more) = unexplained(&off, &p);
    let missing = list(at(&got, "missing"));
    c.data["anim"]["shown"] = json!({"urls": series.len(), "off": first_items(&off, 20), "missing": first_n(&missing, 10),
        "blocked": get(&p, "blocked")});
    let total = get(&p, "blocked_total");
    c.check("at frames 0, 5, 8, 10, 12, 20 and 29 Daz Studio shows each channel's value from the preset, but those the \
        result reports as blocked (rule D12)",
        series.len() > 100 && missing.is_empty()
            && (left.is_empty() || (more && total.as_i64().is_some_and(|t| off.len() as i64 <= t))),
        json!({"urls": series.len(), "unexplained": first_items(&left, 8), "missing": first_n(&missing, 5),
            "blocked_total": total}));
    let mut back = Map::new();
    let mut wrong = false;
    for (url, frames) in ROUND_TRIP {
        let shown = get(at(&got, "values"), url);
        let mut at_frames = Map::new();
        for (frame, w) in frames.iter() {
            let i = FRAMES.iter().position(|f| *f == *frame as i64).expect("a sampled frame");
            let g = shown.get(i).cloned().unwrap_or(Value::Null);
            wrong |= g.as_f64().is_none_or(|g| (g - w).abs() > ROUND_TRIP_TOLERANCE);
            at_frames.insert(frame.to_string(), json!([w, g]));
        }
        back.insert(url.to_string(), Value::Object(at_frames));
    }
    c.data["anim"]["round_trip"] = Value::Object(back.clone());
    c.check("the values Daz keyed in plan item 5c are back at their keys after Daz -> Blender -> Daz (rule D12)", !wrong,
        Value::Object(back));
    let ks = list(&get(at(&k1, "keyed"), PREKEYED));
    let frame_of = |k: &Value| k.get(0).and_then(Value::as_i64);
    let inside: Vec<i64> = ks.iter().filter_map(frame_of).filter(|t| (0..=29 * STEP).contains(t)).collect();
    let pairs: Vec<Value> = ks.iter().map(|k| Value::Array(list(k).into_iter().take(2).collect())).collect();
    c.check("l_upperarm's Z rotation is keyed at every frame of the range, its key inside the range is replaced and its \
        key outside the range (frame 40 at 24 fps) stays (rule D12)",
        inside == (0..30).map(|i| i * STEP).collect::<Vec<_>>() && pairs.iter().any(|p| py_eq(p, &json!([8000, 5])))
            && !ks.iter().filter_map(frame_of).any(|t| t == 1000),
        json!({"keys": ks.len(), "first": first_n(&ks, 3), "last": ks[ks.len().saturating_sub(2)..].to_vec()}));
    fresh_and_busy(c, "the presence stays fresh and shows busy while it loads, within the client's minute (rules M6, \
        D12; not due for a load under 5 s)", call.seconds, &seen, true);
    let u = op(c, "undo")?;
    let (k2, tl2) = (keys(c, s)?, timeline(c)?);
    let changed = changed_keys(&k0, &k2);
    let rec = json!({"undo": u, "changed": first_n(&changed, 10), "timeline_before_load": tl0,
        "timeline_after_undo": tl2, "timeline_restored": py_eq(&tl2, &tl0)});
    c.data["anim"]["undo"] = rec.clone();
    c.check("one undo puts every key and the timeline (time step, animation and play range, time) back as they were \
        before the load (rule D12; DazBlenderBridge from its commit 57d57e2)",
        at(&u, "undone") == UNDO && changed.is_empty() && py_eq(&tl2, &tl0), rec);
    Ok(())
}

fn frame_range(c: &mut DazCheck, s: &mut Loads) -> Step {
    let (manifest, _, series) = series_of(s, "range");
    let tl0 = timeline(c)?;
    let (call, _) = load_package(c, &s.file("range"), vec![]);
    let tl1 = timeline(c)?;
    c.data.insert("range".into(), json!({"result": call.shown(), "timeline": [tl0, tl1]}));
    c.must("load_from_blender loads the package of frames 5-14 (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let frames = [5, 9, 14];
    let got = c.daz("sample", json!({"id": s.g9, "urls": sorted_urls(&series), "frames": frames}))?;
    let off = shown_off(&series, 5, &got, &frames);
    let p = first_pose(&d);
    let (left, more) = unexplained(&off, &p);
    let want = json!({"step": STEP, "anim": [5 * STEP, 14 * STEP], "play": [5 * STEP, 14 * STEP], "time": 12 * STEP});
    c.data["range"]["off"] = first_items(&off, 10);
    let total = get(&p, "blocked_total");
    c.check("a package of frames 5-14 sets Daz Studio to frames 5-14 with the time at frame 12, and Daz shows the \
        preset's values at frames 5, 9 and 14 (rule D12)",
        py_eq(at(&d, "timeline"), at(&manifest, "timeline"))
            && py_eq(at(&manifest, "timeline"), &json!({"fps": 30, "start_frame": 5, "frame_count": 10, "current_frame": 12}))
            && py_eq(&get(&p, "frames"), &json!(10)) && py_eq(&tl1, &want) && list(at(&got, "missing")).is_empty()
            && (left.is_empty() || (more && total.as_i64().is_some_and(|t| off.len() as i64 <= t))),
        json!({"timeline": [at(&d, "timeline"), tl1], "unexplained": first_items(&left, 6)}));
    let u = op(c, "undo")?;
    c.check("and one undo takes the load's step off again (rule D12)", at(&u, "undone") == UNDO, u);
    Ok(())
}

fn still(c: &mut DazCheck, s: &mut Loads) -> Step {
    let tl0 = timeline(c)?;
    let (call, _) = load_package(c, &s.file("still"), vec![]);
    let tl1 = timeline(c)?;
    c.data.insert("still".into(), json!({"result": call.shown(), "timeline": [tl0, tl1]}));
    c.must("load_from_blender loads the still pose package (rule D12)", call.ok(), json!(clip(&call.text, 600)))?;
    let d = call.d();
    let p = first_pose(&d);
    c.check("a package without a timeline loads the pose as before: no timeline in the result, no frames in the pose, \
        Daz Studio's timeline as it was (rule D12; the negative control of the loads above)",
        at(&d, "timeline").is_null() && list(at(&d, "poses")).len() == 1 && p.get("frames").is_none()
            && get(&p, "channels").as_f64().unwrap_or(0.0) > 100.0 && py_eq(&tl1, &tl0),
        json!({"timeline": [at(&d, "timeline"), tl0, tl1], "poses": at(&d, "poses")}));
    let u = op(c, "undo")?;
    c.check("and one undo takes the load's step off again (rule D12)", at(&u, "undone") == UNDO, u);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shown_off_lists_frames_where_daz_shows_another_value() {
        let series: Map<String, Value> = serde_json::from_value(json!({"u": [0, 1, 2, 3], "v": [5, null, 5, 5]})).unwrap();
        let got = json!({"values": {"u": [1.0, 3.5], "v": [5, 5]}});
        let off = shown_off(&series, 1, &got, &[2, 3]);
        assert_eq!(Value::Object(off), json!({"u": [[3, 2, 3.5]], "v": [[2, null, 5]]}));
    }

    #[test]
    fn blocked_channels_explain_what_is_off() {
        let off: Map<String, Value> =
            serde_json::from_value(json!({"name://@selection/hip:?rotation/x/value": [], "name://@selection#M:?value": []}))
                .unwrap();
        let pose = json!({"blocked": [{"channel": "/hip:?rotation/x/value"}], "blocked_total": 3});
        let (left, more) = unexplained(&off, &pose);
        assert_eq!(left.keys().collect::<Vec<_>>(), ["name://@selection#M:?value"]);
        assert!(more);
    }
}
