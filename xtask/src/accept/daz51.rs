// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 51 [--handoff <file>] [--bridge <repo>] [--repo-scripts]`: plan item 51's acceptance, Daz
//! side, in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9), as plan item 5d's Daz side measures it.
//!
//! Runs after `cargo xtask accept blender 51`: --handoff is its handoff.json (default: the newest one under
//! work/blender-runs/item51-*), naming the package Blender sent after apply_motion keyed Genesis 9 with a Mixamo BVH,
//! in its temporary content directory (inside that run's folder; no Daz maps it). Needs the built plugin installed: it
//! refuses to run against another copy. The run (instance McItem51) goes through daz-run with
//! tests/daz/item5a_scene.dsa and the check `accept daz-check 51`; ROPEWAY_SCRIPTS is DazBlenderBridge's Daz scripts
//! (--bridge, default ..\bridge). Genesis 9 is read from the user's content library, never written there.
//! Afterwards, with Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings
//! and token file are unchanged, and the instance folder and key are gone. Writes work/daz-runs/item51-<time>.json;
//! exit 0 = everything passed, 3 = a Daz is open.
//!
//! The check loads Genesis 9, then the package: the result's timeline and pose (a key per frame); Daz Studio takes the
//! package's frame rate, range and current frame; at five frames over the motion Daz shows each channel's value from
//! the preset (but those the result reports as blocked), the figure's bones keyed; the presence stays fresh; one undo
//! puts every key and the timeline back. Rules: protocol/SPEC.md D12 (named in each check).

use super::daz::{DazCheck, Step, finish_record, plugin_is_this_build, run_steps_with};
use super::daz5a::{Bridge, drive_mode, first_items, first_n, fresh_and_busy, list, op, record5};
use super::daz5b::{Loads, UNDO, each, handoff_file, load_figure, load_package, setup, start_loads};
use super::daz5d::{changed_keys, first_pose, keys, series_of, shown_off, sorted_urls, timeline, unexplained};
use crate::live::{at, clip, get, py_eq, read_json};
use crate::util;
use serde_json::{Map, Value, json};

const USAGE: &str = "usage: cargo xtask accept daz 51 [--handoff <file>] [--bridge <repo>] [--repo-scripts]";
const TICKS: i64 = 4800; // Daz Studio's ticks per second

pub fn main(mut args: Vec<String>) -> u8 {
    let repo_scripts = util::take_flag(&mut args, "--repo-scripts");
    let (bridge, handoff) = match (Bridge::take(&mut args), handoff_file(&mut args, "item51")) {
        (Ok(b), Ok(h)) => (b, h),
        (Err(code), _) | (_, Err(code)) => return code,
    };
    if !args.is_empty() {
        println!("{USAGE}");
        return 2;
    }
    let Some(handoff_file) = handoff.filter(|f| f.is_file()) else {
        println!("no handoff: run cargo xtask accept blender 51 first, or give --handoff <file>");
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
    if drive_mode(&mut record, "51", "main", "Item51", &bridge, repo_scripts, true, extra) == Err(3) {
        return 3;
    }
    finish_record(record, "item51", "item 51 acceptance (Daz side)", &[])
}

// ---------------------------------------------------------------- the check (inside daz-run)

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "51", setup, |c, s| {
        start_loads(c, s, "presence lists the tools, load_from_blender among them (rule D1)", &["motion"],
            "the handoff names the package Blender sent with the motion, there")?;
        load_figure(c, s)?;
        each(c, s, &[("motion", motion)]);
        Ok(())
    }, |_, _| {})
}

/// Five frames over `count` frames from `start`: the first, the last and three between.
fn sampled(start: i64, count: i64) -> Vec<i64> {
    let mut frames: Vec<i64> = (0..5).map(|i| start + (count - 1) * i / 4).collect();
    frames.dedup();
    frames
}

/// A whole number of the timeline (the manifest writes fps as 30.0), -1 when it is not there.
fn number(timeline: &Value, key: &str) -> i64 {
    get(timeline, key).as_f64().map_or(-1, |v| v.round() as i64)
}

fn motion(c: &mut DazCheck, s: &mut Loads) -> Step {
    let (manifest, _, series) = series_of(s, "motion");
    let tl = get(&manifest, "timeline");
    let (fps, start, count, current) =
        (number(&tl, "fps"), number(&tl, "start_frame"), number(&tl, "frame_count"), number(&tl, "current_frame"));
    let frames = sampled(start, count);
    let (k0, tl0) = (keys(c, s)?, timeline(c)?);
    let (call, seen) = load_package(c, &s.file("motion"), vec![]);
    let (k1, tl1, s1) = (keys(c, s)?, timeline(c)?, op(c, "state")?);
    c.data.insert("motion".into(), json!({"result": call.shown(), "seconds": call.seconds, "timeline": tl1}));
    c.must("load_from_blender loads the package with the motion Blender applied (rule D12)", call.ok(),
        json!(clip(&call.text, 600)))?;
    let d = call.d();
    let p = first_pose(&d);
    let blocked = list(&get(&p, "blocked"));
    let ok = py_eq(at(&d, "timeline"), &tl) && fps > 0 && count > 1
        && list(at(&d, "poses")).len() == 1 && py_eq(&get(&p, "frames"), &json!(count))
        && get(&p, "keys").as_i64().is_some_and(|k| k > 0 && k % count == 0)
        && get(&p, "blocked_total").as_i64().unwrap_or(-1) >= blocked.len() as i64
        && at(&d, "undo") == UNDO && at(&s1, "undo_caption") == UNDO;
    c.check("the result gives the package's timeline, one pose keyed at every frame with its blocked channels, and the \
        undo step (rule D12)", ok,
        json!({"timeline": at(&d, "timeline"), "poses": at(&d, "poses"), "undo": [at(&d, "undo"), at(&s1, "undo_caption")]}));
    let step = if fps > 0 { TICKS / fps } else { 0 };
    let want = json!({"step": step, "anim": [start * step, (start + count - 1) * step],
                      "play": [start * step, (start + count - 1) * step], "time": current * step});
    c.check("Daz Studio takes the package's frame rate, range and current frame (rule D12)", py_eq(&tl1, &want),
        json!([tl0, tl1, want]));
    let got = c.daz("sample", json!({"id": s.g9, "urls": sorted_urls(&series), "frames": frames}))?;
    let off = shown_off(&series, start, &got, &frames);
    let (left, more) = unexplained(&off, &p);
    let missing = list(at(&got, "missing"));
    let total = get(&p, "blocked_total");
    c.data["motion"]["shown"] = json!({"urls": series.len(), "frames": frames, "off": first_items(&off, 20),
        "missing": first_n(&missing, 10), "blocked": get(&p, "blocked")});
    c.check("at five frames over the motion Daz Studio shows each channel's value from the preset, but those the result \
        reports as blocked (rule D12)",
        series.len() > 100 && missing.is_empty()
            && (left.is_empty() || (more && total.as_i64().is_some_and(|t| off.len() as i64 <= t))),
        json!({"urls": series.len(), "unexplained": first_items(&left, 8), "missing": first_n(&missing, 5),
            "blocked_total": total}));
    let changed = changed_keys(&k0, &k1);
    c.check("the figure's bones are keyed by the motion (rule D12)", changed.len() >= 20,
        json!({"changed": changed.len(), "first": first_n(&changed, 5)}));
    fresh_and_busy(c, "the presence stays fresh and shows busy while it loads, within the client's minute (rules M6, \
        D12; not due for a load under 5 s)", call.seconds, &seen, true);
    let u = op(c, "undo")?;
    let (k2, tl2) = (keys(c, s)?, timeline(c)?);
    let back = changed_keys(&k0, &k2);
    let rec = json!({"undo": u, "changed": first_n(&back, 10), "timeline_before_load": tl0, "timeline_after_undo": tl2});
    c.data["motion"]["undo"] = rec.clone();
    c.check("one undo puts every key and the timeline back as they were before the load (rule D12)",
        at(&u, "undone") == UNDO && back.is_empty() && py_eq(&tl2, &tl0), rec);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn five_frames_from_the_first_to_the_last() {
        assert_eq!(sampled(1, 24), vec![1, 6, 12, 18, 24]);
        assert_eq!(sampled(0, 2), vec![0, 1]);
    }

    #[test]
    fn the_frame_rate_is_read_as_written() {
        let tl = json!({"fps": 30.0, "start_frame": 1});
        assert_eq!((number(&tl, "fps"), number(&tl, "start_frame"), number(&tl, "frame_count")), (30, 1, -1));
    }
}
