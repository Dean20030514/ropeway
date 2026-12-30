// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 29d [--repo-scripts]`: plan item 29d's acceptance, stopping a Daz render (rules M17, S12,
//! S17, D10), in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9 and Iray).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem29d, removed afterwards) with tests/daz/item29d_scene.dsa, which makes Iray the active renderer and keeps it
//! from stopping early (quality off, the most samples), and the check `accept daz-check 29d`. The check starts the
//! repository's MCP server on the run's mailbox, loads Genesis 9 from the user's content library (read only: nothing is
//! written into it) and stops two Iray renders (rule M17): one that became a job, with wait_for_job's cancel (rule
//! S17), and one the client cancels before that (rule S12); the renders go into the run folder. While the first one
//! runs, the progress messages and the job's answer say what Iray says (rule M21, root plan item 92), and the presence stays fresh and busy (rules D2, M13). Afterwards, with
//! Daz closed: the real profile is unchanged or put back, and the instance folder and key are gone. --repo-scripts runs
//! the repository's tool script (ROPEWAY_TOOL_SCRIPTS) instead of the DLL's built-in copy (not for the final
//! acceptance). Writes work/daz-runs/item29d-<time>.json; exit 0 = everything passed, 3 = a Daz is open.

use super::daz::{DazCheck, SetOnDrop, Step, Stop, drive, record_start, repo_scripts_start};
use super::daz4a::FIGURE;
use crate::live::{clip, data_of, get, panic_text, read_json, round, text_of, truthy, wait_until};
use crate::util;
use serde_json::{Value, json};
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::Path;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

/// The id of the request the client cancels: past any the client numbers itself.
const CANCELLED_ID: i64 = 1_000_001;

pub fn main(args: Vec<String>) -> u8 {
    let (repo_scripts, digest) = match repo_scripts_start(args, "29d") {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut record = record_start(Some(repo_scripts), &digest);
    record.insert("checks".into(), json!([]));
    let flags: Vec<&str> = if repo_scripts { vec!["--repo-scripts"] } else { vec![] };
    let mut d = match drive(record, "29d", "item29d_scene.dsa", "Item29d", &json!({}), 900, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    let result = d.scene_result();
    d.record.insert("scene_result".into(), result.clone());
    d.check("the scene script made Iray the active renderer, without an early stop (result.json)",
        truthy(&result) && truthy(&get(&result, "ok")), result);
    d.cleanup_checks();
    d.finish("item29d", "item 29d acceptance")
}

// ---------------------------------------------------------------- the check (inside daz-run)

fn render(file: &str) -> Value {
    json!({"width": 1280, "height": 720, "max_seconds": 600, "file": file})
}

fn busy(c: &DazCheck) -> Option<Value> {
    c.presence().filter(|p| truthy(&get(p, "busy")))
}

/// What `work` gives, and each update of the presence while it ran: (seconds since its start, busy).
fn watched<T>(c: &mut DazCheck, work: impl FnOnce(&mut DazCheck) -> T) -> (T, Vec<(f64, bool)>) {
    let (path, stop, seen, start) = (c.presence_path(), AtomicBool::new(false), Mutex::new(Vec::new()), Instant::now());
    let out = std::thread::scope(|s| {
        let _stop = SetOnDrop(&stop); // the watcher ends even when the work panics
        s.spawn(|| {
            let mut last = Value::Null;
            while !stop.load(Ordering::Relaxed) {
                if let Some(p) = read_json(&path).filter(|p| truthy(p) && get(p, "updated") != last) {
                    last = get(&p, "updated");
                    seen.lock().unwrap().push((start.elapsed().as_secs_f64(), truthy(&get(&p, "busy"))));
                }
                std::thread::sleep(Duration::from_millis(100));
            }
        });
        work(c)
    });
    (out, seen.into_inner().unwrap_or_default())
}

/// The stop markers in Daz Studio's inbox (rule M17).
fn markers(c: &DazCheck) -> Vec<Value> {
    let inbox = c.root.join("inbox").join(format!("daz-{}", c.pid));
    let mut names: Vec<String> = fs::read_dir(inbox).into_iter().flatten().flatten()
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .filter(|n| n.ends_with(".stop"))
        .collect();
    names.sort();
    names.into_iter().map(Value::String).collect()
}

fn blocks(r: &Value) -> Vec<Value> {
    r["content"].as_array().map(|b| b.iter().map(|b| b["type"].clone()).collect()).unwrap_or_default()
}

/// One tool call, kept in the record's calls as tests/daz/check_item29d.py kept them.
fn tool(c: &mut DazCheck, name: &str, arguments: Value, timeout_s: f64) -> (Value, f64) {
    told(c, name, arguments, timeout_s, None)
}

/// `tool`, with the token its notifications/progress carry.
fn told(c: &mut DazCheck, name: &str, arguments: Value, timeout_s: f64, token: Option<&str>) -> (Value, f64) {
    let (r, seconds) = c.client().tool_with(name, arguments.clone(), timeout_s, token);
    let call = json!({"tool": name, "arguments": arguments, "seconds": seconds, "isError": get(&r, "isError"),
        "text": clip(&text_of(&r), 2000), "blocks": blocks(&r)});
    if let Some(Value::Array(calls)) = c.data.get_mut("calls") {
        calls.push(call);
    }
    (r, seconds)
}

/// A result that may be a job (rule S17): waited for until it is the call's own.
fn finished(c: &mut DazCheck, mut r: Value, limit_s: f64) -> Result<Value, Stop> {
    let end = Instant::now() + Duration::from_secs_f64(limit_s);
    while Instant::now() < end {
        let Ok(d) = serde_json::from_str::<Value>(&text_of(&r)) else { return Ok(r) };
        let status = get(&d, "status");
        if !(d.is_object() && (status == "running" || status == "stopping") && truthy(&get(&d, "job"))) {
            return Ok(r);
        }
        r = tool(c, "wait_for_job", json!({"job": get(&d, "job")}), 120.0).0;
    }
    Err(Stop("no result in time".into()))
}

pub fn check_main(args: Vec<String>) -> u8 {
    let [run] = &args[..] else {
        println!("usage: cargo xtask accept daz-check 29d <run folder>");
        return 2;
    };
    let run = std::path::absolute(run).unwrap_or_else(|_| run.into());
    let mut c = DazCheck::new(&run);
    c.data.insert("calls".into(), json!([]));
    match catch_unwind(AssertUnwindSafe(|| checks(&mut c))) {
        Ok(Ok(())) => {}
        // a must() said what failed; a result that never came did not
        Ok(Err(Stop(why))) => {
            c.check("later checks skipped", false, json!(why));
        }
        Err(payload) => {
            c.check("the check ran to its end", false, json!(panic_text(&*payload)));
        }
    }
    c.finish(None)
}

fn checks(c: &mut DazCheck) -> Step {
    let listening = wait_until(|| c.idle(), 180.0, 0.1).is_some();
    c.must("the plugin listens (rule D1)", listening, json!(""))?;
    c.start_client();
    let (r, _) = tool(c, "load_content", json!({"path": FIGURE}), 600.0);
    let r = finished(c, r, 900.0)?;
    c.must("Genesis 9 loads (rule D7)", !truthy(&get(&r, "isError")), json!(clip(&text_of(&r), 300)))?;

    // a render that became a job: wait_for_job's cancel stops it (rules S17, M17, D10)
    let file_a = util::slashes(&c.run.join("stopped-job.png"));
    let ((r, seconds), beats) = watched(c, |c| told(c, "render_image", render(&file_a), 120.0, Some("render")));
    let job = data_of(&r);
    c.must("a render past about 50 s answers a job (rule S17)",
        get(&job, "status") == "running" && get(&job, "tool") == "render_image" && seconds >= 45.0,
        json!({"seconds": seconds, "answer": job}))?;
    let gap = beats.windows(2).map(|w| w[1].0 - w[0].0).fold(0.0, f64::max);
    let later: Vec<bool> = beats.iter().filter(|(t, _)| *t >= 10.0).map(|(_, busy)| *busy).collect();
    c.check("the presence stays fresh and says busy while Daz Studio renders (rules D2, M13)",
        gap < 7.5 && later.len() >= 5 && later.iter().all(|b| *b) && busy(c).is_some(),
        json!({"beats": beats.len(), "max_gap_s": round(gap, 2),
            "busy": format!("{}/{}", later.iter().filter(|b| **b).count(), later.len())}));
    let messages: Vec<String> = c.client().progress("render").iter()
        .map(|(_, p)| p["message"].as_str().unwrap_or_default().to_string())
        .collect();
    let first = |word: &str| messages.iter().position(|m| m.contains(word));
    let (stage, iterations) = (first("准备阶段"), first("已迭代"));
    c.check("the progress messages say Iray's stage, then its iterations (rule M21)",
        matches!((stage, iterations), (Some(a), Some(b)) if a < b), json!(messages));
    c.check("so does the job's answer (rules M21, S17)",
        get(&job, "next").as_str().unwrap_or_default().contains("已迭代"), get(&job, "next"));
    let said = c.root.join("results").exists() && fs::read_dir(c.root.join("results")).is_ok_and(|d| d.flatten()
        .any(|e| e.path().join("progress.json").is_file()));
    c.check("the render says it in results/<id>/progress.json (rule M21)", said, json!(""));
    let t = Instant::now();
    let (r, _) = tool(c, "wait_for_job", json!({"job": get(&job, "job"), "cancel": true, "wait_s": 45}), 120.0);
    let r = finished(c, r, 120.0)?;
    let took = round(t.elapsed().as_secs_f64(), 1);
    let kinds = blocks(&r);
    let last_text = r["content"].as_array().and_then(|b| b.iter().rev().find(|b| b["type"] == "text"))
        .map(|b| b["text"].as_str().unwrap_or_default().to_string())
        .expect("a text block");
    let info: Value = serde_json::from_str(&last_text).unwrap_or_else(|e| panic!("{e}: {last_text}"));
    c.check("wait_for_job's cancel stops the render within seconds, not by max_seconds (rules S17, M17)",
        !truthy(&get(&r, "isError")) && get(&info, "stopped") == true && took < 30.0,
        json!({"took_s": took, "info": info}));
    let exists = Path::new(&file_a).exists();
    c.check("the stopped render's result gives the file Iray wrote and its preview (rule D10)",
        get(&info, "file") == file_a.as_str() && exists && kinds.first() == Some(&json!("image")),
        json!({"file": get(&info, "file"), "exists": exists, "blocks": kinds}));
    let idle = wait_until(|| c.idle(), 10.0, 0.1).is_some();
    c.check("Daz Studio is idle again right after (rule M13)", idle, json!(""));
    let left = markers(c);
    c.check("no stop marker is left behind (rule M17)", left.is_empty(), json!(left));
    let kept = fs::read_dir(c.root.join("results")).into_iter().flatten().flatten()
        .any(|e| e.path().join("progress.json").exists());
    c.check("nor the progress file (rule M21)", !kept, json!(""));
    c.data.insert("job_stop".into(), json!({"took_s": took, "info": info, "render_seconds": get(&info, "seconds")}));

    // a render the client cancels before it becomes a job: the server asks Daz Studio to stop it (rules S12, M17)
    let file_b = util::slashes(&c.run.join("stopped-call.png"));
    let id = json!(CANCELLED_ID);
    c.client().send(&json!({"jsonrpc": "2.0", "id": id, "method": "tools/call",
        "params": {"name": "render_image", "arguments": render(&file_b)}}));
    let started = wait_until(|| busy(c), 30.0, 0.1).is_some();
    c.must("Daz Studio starts the second render", started, json!(""))?;
    std::thread::sleep(Duration::from_secs(5)); // well into the render
    let t = Instant::now();
    c.client().send(&json!({"jsonrpc": "2.0", "method": "notifications/cancelled",
        "params": {"requestId": id, "reason": "acceptance"}}));
    let idle = wait_until(|| c.idle(), 60.0, 0.1).is_some();
    let took = round(t.elapsed().as_secs_f64(), 1);
    c.check("a cancelled call's render stops within seconds (rules S12, M17)", idle && took < 30.0,
        json!({"took_s": took}));
    std::thread::sleep(Duration::from_secs(2));
    let answered = c.client().answered(&id);
    c.check("the cancelled call gets no response (rule S12)", !answered, json!(""));
    c.check("Iray wrote what it had rendered (rule D10)", Path::new(&file_b).exists(), json!(file_b));
    let left = markers(c);
    c.check("no stop marker is left behind (rule M17)", left.is_empty(), json!(left));
    c.data.insert("call_stop".into(), json!({"took_s": took}));

    let (r, _) = tool(c, "get_app_info", json!({}), 120.0);
    c.check("the server and Daz Studio still answer afterwards", !truthy(&get(&r, "isError")),
        json!(clip(&text_of(&r), 200)));
    Ok(())
}
