// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 11 acceptance, Blender side (protocol/SPEC.md rule S17, with B2, B11 and M13), ported from
//! tests/blender/accept_item11.py (plan item 37).
//!
//! `cargo xtask accept blender 11 [--versions 5.2,5.3] [--seconds 90]`
//!
//! Each version in turn, never two at once, with a window opened behind other windows, running
//! tests/blender/item4b_scene.py (Cycles on the CPU, adaptive sampling off: only the time limit ends a render). One
//! Cycles render of --seconds through the server (crate::live::long_call): the call answers 'running' with a job after
//! about 50 s, a call meanwhile is told Blender is busy, wait_for_job gives the render's own result once. Then: the
//! file is the scene's size, the preview its picture at the preview size, the render took about --seconds, the
//! presence stayed fresh and busy throughout, and the render settings (time limit included) are as before.
//! Renders on the CPU for minutes. Isolation as in crate::live::blender; the user's profile and quit.blend are
//! compared before and after. Writes work/blender-runs/item11-<time>/check.json and record.json (the calls).

use super::blender_versions;
use super::blender3::tool_names;
use super::scene::{Tester, allow_python, diff, first, path_text, quits, scene, watch_presence};
use crate::live::blender::Run;
use crate::live::client::Client;
use crate::live::long_call::long_render;
use crate::live::{at, b64decode, data_of, get, images, jpeg_size, normcase, png_size, py_eq, py_str, round, truthy, write_json};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

fn long(t: &mut Tester, seconds: u64, records: &mut Map<String, Value>) {
    let s0 = t.state();
    let file = t.inst.folder.join("render-long.png");
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
    let base = Instant::now();
    let (inst, client) = (t.inst, t.client);
    let (result, record, t0, t1) = std::thread::scope(|s| {
        s.spawn(|| watch_presence(inst, &stop, &seen, base));
        let t0 = base.elapsed().as_secs_f64();
        let arguments = json!({"file": path_text(&file), "engine": "cycles", "max_seconds": seconds});
        let (result, record) =
            long_render(client, &mut |name, ok, detail| t.check(name, ok, detail), arguments, "get_scene_summary", "item11-render");
        let t1 = base.elapsed().as_secs_f64();
        stop.store(true, Ordering::Relaxed);
        (result, record, t0, t1)
    });
    let seen = seen.into_inner().unwrap_or_default();
    records.insert(t.label.clone(), record);
    let Some(result) = result else { return };
    let d = data_of(&result);
    let shown = images(&result);
    let preview = shown.first().and_then(|i| jpeg_size(&b64decode(at(i, "data").as_str().unwrap_or_default())));
    let size = if file.is_file() { png_size(&fs::read(&file).unwrap_or_default()) } else { None };
    let ratio = match (preview, size) {
        (Some(p), Some(s)) => (f64::from(p.0) / f64::from(p.1) - f64::from(s.0) / f64::from(s.1)).abs(),
        _ => 1.0,
    };
    let file_said = get(&d, "file").as_str().unwrap_or("").to_string();
    let ok = size.is_some_and(|s| py_eq(&json!([s.0, s.1]), &json!([get(&d, "width"), get(&d, "height")])))
        && size == Some((640, 360))
        && preview.is_some_and(|p| py_eq(&json!([p.0, p.1]), &get(&d, "preview")))
        && ratio < 0.01
        && get(&d, "engine").as_str() == Some("CYCLES")
        && py_eq(&get(&d, "max_seconds"), &json!(seconds))
        && normcase(&file_said) == normcase(&path_text(&file));
    let picked: Map<String, Value> = ["width", "height", "preview", "seconds", "engine", "max_seconds", "file"]
        .iter()
        .map(|k| (k.to_string(), get(&d, k)))
        .collect();
    t.check("wait_for_job gives the render's own result: the PNG at the scene's size, its JPEG preview at the preview \
        size with the same aspect, the time limit asked (rules B11, S17)", ok,
        json!({"file": size, "preview": preview, "result": picked}));
    let took = get(&d, "seconds").as_f64().unwrap_or_default();
    let limit = seconds as f64;
    t.check(&format!("Cycles rendered for about {seconds} s: its time limit ended it, not the server (rule B11)"),
        (limit - 5.0..=limit + 60.0).contains(&took), get(&d, "seconds"));
    let gaps: Vec<f64> =
        seen.windows(2).filter(|w| w[0].0 >= t0 && w[1].0 <= t1).map(|w| round(w[1].0 - w[0].0, 2)).collect();
    let busy: Vec<bool> =
        seen.iter().filter(|(t, _)| t0 + 5.0 <= *t && *t <= t0 + limit - 5.0).map(|(_, b)| truthy(b)).collect();
    let max_gap = gaps.iter().copied().reduce(f64::max);
    let ok = max_gap.is_some_and(|g| g < 7.5) && !busy.is_empty() && busy.iter().all(|b| *b);
    t.check("the presence stayed fresh and said busy during the whole render (rules B2, M13)", ok,
        json!({"beats": seen.len(), "max_gap": max_gap,
            "busy": format!("{}/{}", busy.iter().filter(|b| **b).count(), busy.len())}));
    let s1 = t.state();
    t.check("after the render the scene's render settings are as before, time limit included (rule B11)",
        py_eq(&s1, &s0), first(diff(&s0, &s1, ""), 8));
}

fn window_run(run: &mut Run, version: &str, seconds: u64, records: &mut Map<String, Value>) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", "accept_item11");
    let listed = client.call("tools/list", json!({}), 90.0);
    let names: Vec<Value> =
        at(at(&listed, "result"), "tools").as_array().into_iter().flatten().map(|t| at(t, "name").clone()).collect();
    let last = names.last().and_then(Value::as_str) == Some("wait_for_job");
    run.check(&format!("{label}: tools/list ends with the server's wait_for_job (rules S9, S17)"),
        names == tool_names() && last, json!(names));
    if !allow_python(run, &inst, &label) {
        client.close();
        return;
    }
    let mut t = Tester::new(run, &client, &inst, &label);
    t.group("long render", |t| long(t, seconds, records));
    quits(run, &inst, &label);
    client.close();
}

pub fn main(mut args: Vec<String>) -> u8 {
    let seconds = match util::take_value(&mut args, "--seconds").map(|s| s.map(|s| s.parse::<u64>())) {
        Ok(None) => 90,
        Ok(Some(Ok(n))) => n,
        Ok(Some(Err(e))) => {
            println!("--seconds: {e}");
            return 2;
        }
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let versions = match blender_versions(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut records = Map::new();
    let mut run = Run::new("item11", &scene());
    let code = run.guarded(true, |run| {
        for v in &versions {
            window_run(run, v, seconds, &mut records); // one at a time: each renders on the CPU
        }
    });
    write_json(&run.dir.join("record.json"), &Value::Object(records));
    code
}
