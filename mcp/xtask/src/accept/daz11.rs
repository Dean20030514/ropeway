// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 11`: plan item 11's acceptance, Daz side, in an isolated Daz Studio instance (heavy: one
//! Daz run with Genesis 9 and a 90 s Iray render). Ported from tests/daz/accept_item11.py and check_item11.py (plan
//! item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem11, removed afterwards) with tests/daz/item4a_scene.dsa (ops state and set_render) and the check
//! `accept daz-check 11`. The check loads Genesis 9 from the user's content library (read only), turns Iray's other
//! stopping rules off for this instance (Max Samples up, Rendering Quality Enable off: the instance's own settings,
//! removed with it) and renders through live/long_call.rs for 90 s at 1920x1080: the call answers 'running' with a
//! job after about 50 s, a call meanwhile is told Daz Studio is busy, wait_for_job gives the render's own result once.
//! Then: the PNG is the size asked, the preview its picture at 1024 px, Iray ran for about the time asked, the
//! presence stayed fresh and busy, and the render settings, viewport and undo list are as before. Afterwards, with
//! Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and token file are
//! unchanged, and the instance folder and key are gone. Writes work/daz-runs/item11-<time>.json; exit 0 = everything
//! passed, 3 = a Daz is open. Rules: protocol/SPEC.md S17 with D2, D10, M13.

use super::daz::{DazCheck, SetOnDrop, Step, drive, plugin_is_this_build, record_start, run_steps};
use super::daz4a::{FIGURE, colours, settings_kept, start};
use crate::catalog;
use crate::live::long_call::long_render;
use crate::live::{at, b64decode, clip, data_of, get, images, is_error, jpeg_size, png_size, py_eq, read_json, round,
    text_of, truthy};
use crate::util;
use serde_json::{Value, json};
use std::fs;
use std::path::Path;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

const SECONDS: u64 = 90; // past the 50 s after which the server answers with a job, and past a second wait_for_job

// ---------------------------------------------------------------- the driver (items 11 and 13)

/// `cargo xtask accept daz <item>` of an item whose check runs on tests/daz/item4a_scene.dsa without Daz's prompts.
pub fn drive_plain(args: &[String], item: &str, label: &str) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask accept daz {item}");
        return 2;
    }
    let digest = match plugin_is_this_build() {
        Ok(d) => d,
        Err(code) => return code,
    };
    let record = record_start(None, &digest);
    let instance = format!("Item{item}");
    let mut d = match drive(record, item, "item4a_scene.dsa", &instance, &json!({"serveSeconds": 900}), 900, &[]) {
        Ok(d) => d,
        Err(code) => return code,
    };
    let result = d.scene_result();
    d.check("the scene script served the check, stopped when told and cleared the scene (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")) && get(&result, "needs_save_after_clear") == false
            && py_eq(&get(&result, "nodes_after_clear"), &json!(0)),
        result);
    d.cleanup_checks("real profile and DazScriptServer settings and token unchanged");
    let (closed, new_items) = (get(&d.summary, "closed"), get(&d.summary, "newItems"));
    d.record.insert("closed".into(), closed);
    d.record.insert("new_items".into(), new_items);
    d.finish(&format!("item{item}"), label)
}

pub fn main(args: Vec<String>) -> u8 {
    drive_plain(&args, "11", "item 11 acceptance, Daz side")
}

// ---------------------------------------------------------------- the check (inside daz-run)

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps(&args, "11", |c| {
        start(c)?;
        prepare(c)?;
        long(c)
    })
}

fn prepare(c: &mut DazCheck) -> Step {
    let listed = c.client().call("tools/list", json!({}), 90.0);
    let names: Vec<Value> =
        at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect();
    let ours: Vec<Value> = catalog::tools("daz").iter().map(|t| t["name"].clone()).collect();
    c.check("tools/list ends with the server's wait_for_job (rules S9, S17)",
        names == ours && names.last() == Some(&json!("wait_for_job")), json!(names));
    let r = c.called("load_content", json!({"path": FIGURE}), 120.0).r;
    let r = c.follow(r);
    c.must("load_content: Genesis 9 for the render (rule D7)", !is_error(&r), json!(clip(&text_of(&r), 400)))?;
    let changed = c.daz("set_render", json!({"values": {"Max Samples": 1000000, "Rendering Quality Enable": false}}))?;
    c.data.insert("iray".into(), changed.clone());
    let (quality, samples) = (get(&changed, "Rendering Quality Enable"), get(&changed, "Max Samples"));
    c.must("this instance's Iray stops only at Max Time (Max Samples up, Rendering Quality Enable off)",
        truthy(&quality) && quality[1] == false && truthy(&samples) && samples[1].as_f64().is_some_and(|v| v > 5000.0),
        changed)
}

/// (seconds since `base`, its time updated, busy) of every update of the presence at `path` until `stop`.
fn watch(path: &Path, stop: &AtomicBool, seen: &Mutex<Vec<(f64, Value)>>, base: Instant) {
    let mut last = Value::Null;
    while !stop.load(Ordering::Relaxed) {
        if let Some(p) = read_json(path).filter(truthy) {
            let updated = get(&p, "updated");
            if updated != last {
                last = updated;
                seen.lock().unwrap().push((base.elapsed().as_secs_f64(), get(&p, "busy")));
            }
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

fn long(c: &mut DazCheck) -> Step {
    let before = c.state(&[], &[])?;
    let file = util::slashes(&c.run.join("render-long.png"));
    let presence = c.presence_path();
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
    let base = Instant::now();
    let arguments = json!({"file": file, "width": 1920, "height": 1080, "max_seconds": SECONDS});
    let (result, kept, t0, t1) = {
        let DazCheck { client, record, .. } = &mut *c;
        let client = client.as_ref().expect("start_client first");
        std::thread::scope(|s| {
            let _stop = SetOnDrop(&stop); // the watcher ends even when long_render panics
            s.spawn(|| watch(&presence, &stop, &seen, base));
            let t0 = base.elapsed().as_secs_f64();
            let (result, kept) = long_render(client, &mut |name, ok, detail| record.check(name, ok, detail),
                arguments, "get_scene_summary", "item11-render");
            let t1 = base.elapsed().as_secs_f64();
            stop.store(true, Ordering::Relaxed);
            (result, kept, t0, t1)
        })
    };
    let seen = seen.into_inner().unwrap_or_default();
    c.data.insert("long_render".into(), kept);
    let Some(result) = result else { return Ok(()) };
    let after = c.state(&[], &[])?;
    let d = data_of(&result);
    let shown = images(&result);
    let preview = shown.first().map(|i| b64decode(get(i, "data").as_str().unwrap_or_default())).unwrap_or_default();
    let written = fs::read(&file).unwrap_or_default();
    let count = colours(&written, 16, 16);
    c.data["long_render"]["result"] = d.clone();
    let png = png_size(&written);
    let ok = png == Some((1920, 1080)) && py_eq(&json!([1920, 1080]), &json!([get(&d, "width"), get(&d, "height")]))
        && jpeg_size(&preview) == Some((1024, 576)) && get(shown[0], "mimeType") == "image/jpeg"
        && py_eq(&get(&d, "max_seconds"), &json!(SECONDS)) && get(&d, "file") == file.as_str();
    c.check("wait_for_job gives the render's own result: the PNG at the size asked, its JPEG preview at 1024 px, the \
        time limit asked (rules D10, S17)", ok, json!({"png": png, "preview": jpeg_size(&preview), "result": d}));
    c.check("the picture is not one flat colour", count > 20, json!(count));
    let took = d.get("seconds").map_or(0.0, |v| v.as_f64().unwrap_or(f64::NAN));
    let limit = SECONDS as f64;
    c.check(&format!("Iray rendered for about {SECONDS} s: its Max Time ended it, not the server (rule D10)"),
        (limit - 5.0..=limit + 90.0).contains(&took), get(&d, "seconds"));
    let gaps: Vec<f64> =
        seen.windows(2).filter(|w| w[0].0 >= t0 && w[1].0 <= t1).map(|w| round(w[1].0 - w[0].0, 2)).collect();
    let busy: Vec<bool> =
        seen.iter().filter(|(t, _)| t0 + 10.0 <= *t && *t <= t0 + limit - 5.0).map(|(_, b)| truthy(b)).collect();
    let max_gap = gaps.iter().copied().reduce(f64::max);
    c.check("the presence stayed fresh and said busy during the render (rules D2, M13)",
        max_gap.is_some_and(|g| g < 7.5) && !busy.is_empty() && busy.iter().all(|b| *b),
        json!({"beats": seen.len(), "max_gap": max_gap,
            "busy": format!("{}/{}", busy.iter().filter(|b| **b).count(), busy.len())}));
    settings_kept(c, &before, &after);
    Ok(())
}
