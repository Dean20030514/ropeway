// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 46 acceptance (protocol/SPEC.md rules B11, M17, S12 and S17): a Cycles render with max_seconds over 50
//! runs in a child Blender, and stops when asked. Ported from tests/blender/accept_item46.py (plan item 37).
//!
//! `cargo xtask accept blender 46 [--only window,background] [--versions 5.2,5.3]`
//!
//! For each version, a Blender with a window (behind other windows) and then one in background mode
//! (`--command ropeway`), each on item 4b's scene (tests/blender/item4b_scene.py), through a server started with its
//! test hooks:
//! - an in-process Cycles render (max_seconds 20, 16 samples) and the same with max_seconds 55, which runs in a child
//!   Blender: same size, camera and samples, the same pixels (plan item 63; the PNG text fields that differ go into
//!   the record); the scene's settings, file name, unsaved state and recent files as before; no copy and no child
//!   left; the time both took goes into the record;
//! - a Cycles render of up to 120 s that becomes a job after 3 s (the test hook), stopped about 5 s in with
//!   wait_for_job's cancel: `stopped` with the partial file within the grace period, and the next call works;
//! - the same render cancelled about 5 s in with notifications/cancelled: no answer, the partial file, Blender free
//!   again within the grace period, the next call works.
//!
//! The children inherit the throwaway profile and temp folders. Isolation as in crate::live::blender; the user's
//! profile folder and the system temp folder's quit.blend are compared before and after. Writes
//! work/blender-runs/item46-<time>/check.json.

use super::blender_options;
use super::blender3::exit;
use super::scene::{Tester, allow_python, diff, first, path_text, scene};
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::{
    at, clip, data_of, get, is_error, png_size, png_text, py_eq, py_str, round, same_pixels, text_of, truthy, wait_until,
};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};
use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const STOP_GRACE_S: f64 = 55.0; // render.py's: the child is ended this long after it was asked to stop
const FILE_STATE: &str = "[bpy.data.filepath, bpy.data.is_dirty]";
const RECENT: &str = "import os\n_p = os.path.join(bpy.utils.user_resource('CONFIG'), 'recent-files.txt')\n\
    open(_p, encoding='utf-8').read() if os.path.isfile(_p) else None";

/// A Cycles render of up to 120 s into `file`.
fn long(file: &Path) -> Value {
    json!({"engine": "cycles", "max_seconds": 120, "width": 320, "file": path_text(file)})
}

/// A Cycles render of 16 samples into `file`, stopped after `max_seconds`.
fn short(file: &Path, max_seconds: u32) -> Value {
    json!({"engine": "cycles", "samples": 16, "width": 320, "file": path_text(file), "max_seconds": max_seconds})
}

/// The blender.exe processes whose parent is `pid`.
fn children(pid: u32) -> BTreeSet<u32> {
    win::processes("blender.exe").into_iter().filter(|(_, parent)| *parent == pid).map(|(p, _)| p).collect()
}

fn png(path: &Path) -> Option<(u32, u32)> {
    png_size(&fs::read(path).ok()?)
}

fn sleep(seconds: f64) {
    std::thread::sleep(Duration::from_secs_f64(seconds));
}

/// The child Blenders of one Blender, seen while a call runs.
struct Watch {
    done: Arc<AtomicBool>,
    seen: Arc<Mutex<BTreeSet<u32>>>,
    thread: std::thread::JoinHandle<()>,
}

impl Watch {
    fn new(pid: u32) -> Watch {
        let (done, seen) = (Arc::new(AtomicBool::new(false)), Arc::new(Mutex::new(BTreeSet::new())));
        let (d, s) = (Arc::clone(&done), Arc::clone(&seen));
        let thread = std::thread::spawn(move || {
            while !d.load(Ordering::Relaxed) {
                s.lock().unwrap().extend(children(pid));
                sleep(0.05);
            }
        });
        Watch { done, seen, thread }
    }

    fn stop(self) -> Vec<u32> {
        self.done.store(true, Ordering::Relaxed);
        let _ = self.thread.join();
        self.seen.lock().unwrap().iter().copied().collect()
    }
}

/// The scene copies a child render leaves in the mailbox's results folders.
fn copies(inst: &Instance) -> Vec<String> {
    let Ok(entries) = fs::read_dir(inst.root.join("results")) else { return Vec::new() };
    let mut found: Vec<String> =
        entries.flatten().map(|e| e.path().join("scene.blend")).filter(|p| p.is_file()).map(|p| path_text(&p)).collect();
    found.sort();
    found
}

fn left_behind(t: &mut Tester, what: &str) {
    sleep(1.0);
    let (kids, copies) = (children(t.inst.pid()), copies(t.inst));
    t.check(&format!("after {what} no child Blender and no copy of the scene are left (rule B11)"),
        kids.is_empty() && copies.is_empty(), json!({"children": kids, "copies": copies}));
}

/// Blender listens and is not busy, within `timeout_s`.
fn wait_free(inst: &Instance, timeout_s: f64) -> bool {
    wait_until(|| inst.presence().filter(|p| !truthy(&get(p, "busy"))).map(|_| ()), timeout_s, 0.2).is_some()
}

fn data_or_empty(r: &Value) -> Value {
    if is_error(r) { json!({}) } else { data_of(r) }
}

/// Whether two renders hold the same pixels, and what the check records: that, whether the files are the same bytes,
/// and the PNG text fields whose values differ (plan item 63: the child writes its own Date, File, RenderTime and
/// Cycles timings).
fn compare_renders(here: &[u8], there: &[u8]) -> (bool, Value) {
    let (a, b) = (png_text(here), png_text(there));
    let value = |text: &[(String, String)], key: &str| text.iter().find(|(k, _)| k == key).map(|(_, v)| v.clone());
    let keys: BTreeSet<&String> = a.iter().chain(&b).map(|(k, _)| k).collect();
    let differ: Vec<&String> = keys.into_iter().filter(|k| value(&a, k) != value(&b, k)).collect();
    let same = same_pixels(here, there);
    (same == Some(true), json!({"same_pixels": same, "same_bytes": here == there, "text_fields_differ": differ}))
}

fn child_render(t: &mut Tester) {
    let folder = t.inst.folder.clone();
    let (s0, f0, r0) = (t.state(), t.py(FILE_STATE), t.py(RECENT));
    let (here, there) = (folder.join("in-process.png"), folder.join("child.png"));
    let (ra, ta) = t.client.tool_with("render_image", short(&here, 20), 300.0, None);
    let watch = Watch::new(t.inst.pid());
    let (rb, tb) = t.client.tool_with("render_image", short(&there, 55), 300.0, None);
    let kids = watch.stop();
    let (da, db) = (data_or_empty(&ra), data_or_empty(&rb));
    let same = ["width", "height", "camera", "samples", "engine"].iter().all(|k| py_eq(&get(&da, k), &get(&db, k)));
    let read = |p: &Path| fs::read(p).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
    let (same_pixels, pictures) = compare_renders(&read(&here), &read(&there));
    let ok = !kids.is_empty()
        && truthy(&da)
        && truthy(&db)
        && same
        && db.get("stopped").is_none()
        && png(&here) == png(&there)
        && png(&there) == Some((320, 180))
        && py_eq(&get(&db, "max_seconds"), &json!(55));
    let errors: Vec<String> = [&ra, &rb].iter().filter(|r| is_error(r)).map(|r| clip(&text_of(r), 300)).collect();
    t.check("a Cycles render with max_seconds over 50 runs in a child Blender and gives what the same render gives \
        in Blender's own process: size, camera, samples (rule B11)", ok,
        json!({"children": kids, "in_process": {"wall_s": ta, "seconds": get(&da, "seconds")},
            "child": {"wall_s": tb, "seconds": get(&db, "seconds"), "notes": get(&db, "notes")},
            "overhead_s": round(tb - ta, 2), "errors": errors}));
    t.check("the child's picture has the pixels of the in-process one; only PNG text fields differ (rule B11)",
        same_pixels, pictures);
    let (s1, f1, r1) = (t.state(), t.py(FILE_STATE), t.py(RECENT));
    t.check("after the child render the scene's settings, its file name and unsaved state, and the recent files are \
        as before (rule B11)", py_eq(&s1, &s0) && py_eq(&f1, &f0) && py_eq(&r1, &r0),
        json!([first(diff(&s0, &s1, ""), 6), f0, f1, py_eq(&r0, &r1)]));
    left_behind(t, "the child render");
}

fn stop_job(t: &mut Tester) {
    let out = t.inst.folder.join("stopped-job.png");
    let s0 = t.state();
    t.client.call("dbmcp/test", json!({"detach_s": 3}), 90.0);
    let body = catch_unwind(AssertUnwindSafe(|| {
        let start = Instant::now();
        let (r, _) = t.client.tool_with("render_image", long(&out), 60.0, None);
        let running = data_or_empty(&r);
        let kids = children(t.inst.pid());
        sleep((5.0 - start.elapsed().as_secs_f64()).max(0.0));
        let t1 = start.elapsed().as_secs_f64();
        let job = running.get("job").cloned().unwrap_or(json!("?"));
        let (mut r, _) = t.client.tool_with("wait_for_job", json!({"job": job, "cancel": true, "wait_s": 45}), 60.0, None);
        let mut first = data_or_empty(&r);
        while ["running", "stopping"].iter().any(|s| first.get("status").and_then(Value::as_str) == Some(s))
            && start.elapsed().as_secs_f64() - t1 < 120.0
        {
            let job = at(&running, "job").clone();
            r = t.client.tool_with("wait_for_job", json!({"job": job, "wait_s": 45}), 60.0, None).0;
            first = data_or_empty(&r);
        }
        (running, kids, r, t1, start.elapsed().as_secs_f64())
    }));
    t.client.call("dbmcp/test", json!({"detach_s": 50}), 90.0);
    let (running, kids, r, t1, t2) = body.unwrap_or_else(|p| resume_unwind(p));
    let d = data_or_empty(&r);
    t.check("a long Cycles render answered with a job runs in a child Blender (rules B11 and S17)",
        get(&running, "status").as_str() == Some("running") && !kids.is_empty(), json!([running, kids]));
    let notes = get(&d, "notes");
    let ended = notes.as_array().into_iter().flatten().any(|n| py_str(n).contains("ended"));
    let ok = get(&d, "stopped") == json!(true)
        && get(&d, "file").as_str() == Some(path_text(&out).as_str())
        && png(&out) == Some((320, 180))
        && t2 - t1 < STOP_GRACE_S
        && !ended;
    let shown = if truthy(&d) { d.clone() } else { json!(clip(&text_of(&r), 400)) };
    t.check(&format!("wait_for_job's cancel about 5 s in stops it within {STOP_GRACE_S} s: stopped, with what it had \
        rendered saved (rules B11, M17 and S17)"), ok,
        json!({"cancelled_after_s": round(t1, 1), "stop_took_s": round(t2 - t1, 1), "result": shown}));
    let s1 = t.state();
    t.check("the next call works and the scene's settings are as before (rule B11)", py_eq(&s1, &s0),
        first(diff(&s0, &s1, ""), 6));
    left_behind(t, "the stop");
}

fn cancel_call(t: &mut Tester) {
    let out = t.inst.folder.join("cancelled-call.png");
    let s0 = t.state();
    let rid = json!("item46-cancel");
    let start = Instant::now();
    t.client.send(&json!({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
        "params": {"name": "render_image", "arguments": long(&out)}}));
    sleep(5.0);
    let kids = children(t.inst.pid());
    t.client.send(&json!({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": rid}}));
    let t1 = start.elapsed().as_secs_f64();
    let saved = wait_until(|| png(&out), STOP_GRACE_S + 5.0, 0.2);
    let free = wait_free(t.inst, 15.0);
    let t2 = start.elapsed().as_secs_f64();
    sleep(1.0);
    let answered = t.client.answered(&rid);
    t.check(&format!("notifications/cancelled about 5 s in stops the child Blender within {STOP_GRACE_S} s, with \
        what it had rendered saved, and gets no answer (rules B11, M17 and S12)"),
        !kids.is_empty() && saved == Some((320, 180)) && free && t2 - t1 < STOP_GRACE_S + 5.0 && !answered,
        json!({"children": kids, "stop_took_s": round(t2 - t1, 1), "file": saved, "free": free,
            "answered": answered, "cancelled_after_s": round(t1, 1)}));
    let s1 = t.state();
    t.check("the next call works and the scene's settings are as before (rule B11)", py_eq(&s1, &s0),
        first(diff(&s0, &s1, ""), 6));
    left_behind(t, "the cancellation");
}

fn all(t: &mut Tester) {
    t.group("child render", child_render);
    t.group("stop a job", stop_job);
    t.group("cancel a call", cancel_call);
}

fn client(run: &Run, root: &Path, tag: &str) -> Client {
    Client::with_args(root, &run.dir.join(format!("server-{tag}.txt")), "blender", "accept_item46", &["--test-hooks"])
}

fn window_run(run: &mut Run, version: &str) {
    let root = run.dir.join(format!("mailbox-window-{version}"));
    let inst = run.launch(version, &format!("window-{version}"), &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let label = format!("Blender {}", py_str(at(&inst.truth(), "version")));
    let client = client(run, &root, &format!("window-{version}"));
    if !allow_python(run, &inst, &label) {
        client.close();
        return;
    }
    all(&mut Tester::new(run, &client, &inst, &label));
    inst.trigger("stop");
    let code = inst.proc.wait(60.0);
    run.check(&format!("{label} quits"), code.is_some() && inst.presence().is_none(), json!(exit(code)));
    client.close();
}

fn background_run(run: &mut Run, version: &str) {
    let root = run.dir.join(format!("mailbox-background-{version}"));
    let extra = ["--command", "ropeway", "--max-seconds", "300", "--allow-python"];
    let inst = run.launch(version, &format!("background-{version}"), &root, true, &extra, 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let label = format!("background Blender {}", py_str(at(&inst.truth(), "version")));
    let client = client(run, &root, &format!("background-{version}"));
    all(&mut Tester::new(run, &client, &inst, &label));
    client.close();
    let code = inst.proc.wait(330.0);
    run.check(&format!("{label} stops after --max-seconds and removes its presence (rule B1)"),
        code == Some(0) && inst.presence().is_none(), json!(exit(code)));
}

pub fn main(args: Vec<String>) -> u8 {
    let (only, versions) = match blender_options(args) {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut run = Run::new("item46", &scene());
    run.guarded(true, |run| {
        for v in &versions {
            // one Blender at a time: each renders
            if only.iter().any(|o| o == "window") {
                window_run(run, v);
            }
            if only.iter().any(|o| o == "background") {
                background_run(run, v);
            }
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::live::{rgba_png, test_pixels};

    #[test]
    fn compare_renders_sees_pixels_not_text() {
        // plan item 63: the child's PNG has its own Date, File and timings; one changed byte of a pixel fails it
        let here = rgba_png(&test_pixels(), 0, 6, &[("Date", "10:00"), ("Software", "Blender"), ("File", "a.blend")]);
        let there = rgba_png(&test_pixels(), 1, 9, &[("Date", "10:01"), ("Software", "Blender"), ("File", "b.blend")]);
        let (same, detail) = compare_renders(&here, &there);
        assert!(same, "{detail}");
        assert_eq!(detail, json!({"same_pixels": true, "same_bytes": false, "text_fields_differ": ["Date", "File"]}));
        let mut rows = test_pixels();
        rows[0][4] ^= 1;
        let (same, detail) = compare_renders(&here, &rgba_png(&rows, 0, 6, &[]));
        assert!(!same, "{detail}");
        assert_eq!(detail["same_pixels"], json!(false));
        assert!(!compare_renders(&here, b"not a png").0);
    }
}
