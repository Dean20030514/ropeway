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
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::long_call::long_render;
use crate::live::{at, b64decode, data_of, get, images, jpeg_size, normcase, png_size, py_eq, py_str, round, truthy, write_json};
use crate::{util, win};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

fn long(t: &mut Tester, seconds: u64, records: &mut Map<String, Value>) {
    let s0 = t.state();
    let file = t.inst.folder.join("render-long.png");
    let stop = AtomicBool::new(false);
    let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
    let cpu: Mutex<Vec<Value>> = Mutex::new(Vec::new());
    let ages: Mutex<Vec<(f64, f64)>> = Mutex::new(Vec::new());
    let base = Instant::now();
    let unix_base = dbmcp_mailbox::mailbox::now();
    let (inst, client) = (t.inst, t.client);
    let (result, record, t0, t1) = std::thread::scope(|s| {
        s.spawn(|| watch_presence(inst, &stop, &seen, base));
        s.spawn(|| sample_cpu(inst.pid(), &stop, &cpu, base));
        s.spawn(|| watch_ages(inst, &stop, &ages, base));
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
    // plan item 50: judged as the server judges a presence (M6), by its own `updated`, and by what Blender wrote
    // (its presence log); the gaps between the reads, which a reader held up on a fully loaded CPU stretches, and the
    // CPU are only shown
    let ages: Vec<f64> =
        ages.into_inner().unwrap_or_default().into_iter().filter(|(t, _)| t0 <= *t && *t <= t1).map(|(_, a)| a).collect();
    let max_age = ages.iter().copied().reduce(f64::max).map(|a| round(a, 2));
    let written = presence_log(&inst.file("presence-log.jsonl"), unix_base + t0, unix_base + t1);
    let ok = stayed_fresh(&ages, written["max_gap"].as_f64(), FRESH_S) && !busy.is_empty() && busy.iter().all(|b| *b);
    let cpu = cpu.into_inner().unwrap_or_default();
    let load = cpu_summary(&cpu);
    println!("plan item 50: oldest presence read {max_age:?} s; read max gap {max_gap:?}; written {written}; cpu {load}");
    t.check("the presence stayed fresh and said busy during the whole render (rules B2, M13)", ok,
        json!({"oldest_read": max_age, "reads": ages.len(), "written": written, "busy": format!("{}/{}",
            busy.iter().filter(|b| **b).count(), busy.len()), "beats": seen.len(), "read_max_gap": max_gap, "cpu": load}));
    records.insert(format!("{} cpu", t.label), json!(cpu));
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

/// How old a presence may be during the render, by its own `updated`, and how far apart Blender may write them: one
/// and a half times its heartbeat (5 s, rule B2), far inside the 20 s after which the server gives Blender up (M6).
const FRESH_S: f64 = 7.5;

/// Rule B2 as the server sees it (M6, plan item 50): every presence read during the render at most `limit` s old by
/// its own `updated`, and the presences Blender wrote (its presence log) at most `limit` s apart.
fn stayed_fresh(ages: &[f64], written_gap: Option<f64>, limit: f64) -> bool {
    !ages.is_empty() && ages.iter().all(|a| *a <= limit) && written_gap.is_some_and(|g| g <= limit)
}

/// Every 0.1 s until `stop`: how old the presence is by its own `updated` (Blender's clock, as the server judges it),
/// against the time taken just before the read: (seconds since `base`, age in seconds). A reader held up after
/// taking the time reads a newer presence, never an older one.
fn watch_ages(inst: &Instance, stop: &AtomicBool, ages: &Mutex<Vec<(f64, f64)>>, base: Instant) {
    while !stop.load(Ordering::Relaxed) {
        let (t, now) = (base.elapsed().as_secs_f64(), dbmcp_mailbox::mailbox::now());
        let updated = inst.presence().and_then(|p| p["updated"].as_str().and_then(dbmcp_mailbox::mailbox::parse_utc));
        if let Some(updated) = updated {
            ages.lock().unwrap().push((t, now - updated));
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

/// Every second until `stop`: the share of the machine's CPU in use, and the parts of it that the Blender `parent`
/// and the blender.exe it started (a long render's child, plan item 46) used, in percent of all logical processors
/// (plan item 50). Each sample is {"t": seconds since `base`, "machine", "blender", "child", "children"}.
fn sample_cpu(parent: u32, stop: &AtomicBool, samples: &Mutex<Vec<Value>>, base: Instant) {
    let cores = std::thread::available_parallelism().map_or(1.0, |n| n.get() as f64);
    let mut last: Option<(f64, (f64, f64), f64, BTreeMap<u32, f64>)> = None;
    while !stop.load(Ordering::Relaxed) {
        let t = base.elapsed().as_secs_f64();
        let children: BTreeMap<u32, f64> = win::processes("blender.exe")
            .into_iter()
            .filter(|(_, p)| *p == parent)
            .filter_map(|(c, _)| win::cpu_seconds(c).map(|s| (c, s)))
            .collect();
        let (Some(own), Some(machine)) = (win::cpu_seconds(parent), win::system_cpu_seconds()) else { break };
        if let Some((t_was, (idle_was, total_was), own_was, children_was)) = &last {
            let wall = (t - t_was) * cores;
            let child: f64 = children.iter().map(|(c, s)| s - children_was.get(c).copied().unwrap_or(0.0)).sum();
            let total = machine.1 - total_was;
            let busy = if total > 0.0 { 100.0 * (1.0 - (machine.0 - idle_was) / total) } else { 0.0 };
            samples.lock().unwrap().push(json!({"t": round(t, 2), "machine": round(busy, 1),
                "blender": round(100.0 * (own - own_was) / wall, 1), "child": round(100.0 * child / wall, 1),
                "children": children.keys().collect::<Vec<_>>()}));
        }
        last = Some((t, machine, own, children));
        std::thread::sleep(Duration::from_secs(1));
    }
}

/// The largest and mean of the CPU samples' machine, Blender and child shares.
fn cpu_summary(samples: &[Value]) -> Value {
    let stat = |key: &str| {
        let values: Vec<f64> = samples.iter().filter_map(|s| s[key].as_f64()).collect();
        let mean = if values.is_empty() { 0.0 } else { values.iter().sum::<f64>() / values.len() as f64 };
        json!({"max": values.iter().copied().reduce(f64::max), "mean": round(mean, 1)})
    };
    json!({"samples": samples.len(), "machine": stat("machine"), "blender": stat("blender"), "child": stat("child")})
}

/// From a Blender's presence log (DBMCP_PRESENCE_LOG, plan item 50), between unix times `from` and `to`: the longest
/// time between two presences it wrote and when that gap began (seconds after `from`), how many it wrote by whom,
/// the writes that failed and the heartbeats that woke late or waited for the lock (the first five of each).
fn presence_log(path: &Path, from: f64, to: f64) -> Value {
    let lines: Vec<Value> = fs::read_to_string(path)
        .unwrap_or_default()
        .lines()
        .filter_map(|l| serde_json::from_str(l).ok())
        .filter(|l: &Value| l["t"].as_f64().is_some_and(|t| from <= t && t <= to))
        .collect();
    let written: Vec<f64> = lines
        .iter()
        .filter(|l| l["event"] == "presence" && l["error"].is_null())
        .filter_map(|l| l["t"].as_f64())
        .collect();
    let gap = written.windows(2).map(|w| (w[1] - w[0], w[0] - from)).reduce(|a, b| if b.0 > a.0 { b } else { a });
    let by = |who: &str| lines.iter().filter(|l| l["event"] == "presence" && l["error"].is_null() && l["by"] == who).count();
    let first5 = |test: &dyn Fn(&Value) -> bool| lines.iter().filter(|l| test(l)).take(5).cloned().collect::<Vec<_>>();
    json!({
        "max_gap": gap.map(|g| round(g.0, 2)), "gap_at": gap.map(|g| round(g.1, 2)), "writes": written.len(),
        "by_beat": by("beat"), "by_host": by("host"),
        "failed": first5(&|l| l["event"] == "presence" && !l["error"].is_null()),
        "slow_beats": first5(&|l| l["event"] == "slow beat"),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_presence_log_gives_the_written_gaps_and_the_failures() {
        let dir = util::TempDir::new("item50").unwrap();
        let log = dir.path().join("presence-log.jsonl");
        let lines = [
            json!({"t": 99.0, "event": "presence", "by": "host", "error": null}), // before the window
            json!({"t": 100.0, "event": "tool start", "tool": "render_image"}),
            json!({"t": 101.0, "event": "presence", "by": "beat", "error": null}),
            json!({"t": 106.0, "event": "presence", "by": "beat", "error": "cannot rename"}),
            json!({"t": 106.5, "event": "slow beat", "late": 4.2, "lock": 0.0}),
            json!({"t": 114.0, "event": "presence", "by": "beat", "error": null}),
            json!({"t": 116.0, "event": "presence", "by": "host", "error": null}),
            json!({"t": 130.0, "event": "presence", "by": "host", "error": null}), // after it
        ];
        let text: String = lines.iter().map(|l| format!("{l}\n")).collect();
        fs::write(&log, format!("{text}not json\n")).unwrap();
        let got = presence_log(&log, 100.0, 120.0);
        assert_eq!(got["max_gap"], json!(13.0)); // 101 to 114: the failed write at 106 does not count
        assert_eq!(got["gap_at"], json!(1.0));
        assert_eq!((got["writes"].clone(), got["by_beat"].clone(), got["by_host"].clone()), (json!(3), json!(2), json!(1)));
        assert_eq!(got["failed"].as_array().map(Vec::len), Some(1));
        assert_eq!(got["slow_beats"][0]["late"], json!(4.2));
        assert!(presence_log(&dir.path().join("none.jsonl"), 0.0, 1.0)["max_gap"].is_null());
        let samples = [json!({"machine": 50.0, "child": 40.0, "blender": 1.0}), json!({"machine": 100.0, "child": 90.0, "blender": 3.0})];
        let load = cpu_summary(&samples);
        assert_eq!((load["machine"]["max"].clone(), load["child"]["mean"].clone()), (json!(100.0), json!(65.0)));
    }

    #[test]
    fn fresh_means_every_read_young_and_every_write_close() {
        // reads 5 s old at most and writes 5.2 s apart: fresh, however late the reads came (plan item 50)
        assert!(stayed_fresh(&[0.1, 4.9, 5.0], Some(5.2), FRESH_S));
        assert!(stayed_fresh(&[7.5], Some(7.5), FRESH_S)); // the limit itself passes
        // a presence read 8 s old, Blender writing 9 s apart, no log, no reads: not fresh
        assert!(!stayed_fresh(&[0.2, 8.0], Some(5.1), FRESH_S));
        assert!(!stayed_fresh(&[0.2, 4.0], Some(9.0), FRESH_S));
        assert!(!stayed_fresh(&[0.2], None, FRESH_S));
        assert!(!stayed_fresh(&[], Some(5.0), FRESH_S));
    }
}
