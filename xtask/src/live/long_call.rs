// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 11 acceptance, shared by the Daz and Blender sides: one long render through the server (rule S17),
//! ported from tests/long_call.py (plan item 37).
//!
//! render_image runs past the 50 s after which the server answers the call with a job; a call meanwhile is told the
//! app is busy; wait_for_job (first with wait_s 20, then the default 45) gives 'running' again for the same job until
//! the render ends, then the render's own result, once. The first call carries a progressToken:
//! notifications/progress come every 5 s, rising, until the call is answered.

use super::client::Client;
use super::{at, clip, get, is_error, py_str, round, text_of, truthy};
use serde_json::{Map, Value, json};
use std::time::{Duration, Instant};

const DETACH_S: u64 = 50; // rust/src/server.rs DETACH_S
const JOB_WAIT_S: u64 = 45; // wait_for_job's longest wait_s (its maximum in protocol/tools-daz.json)
const FIRST_WAIT_S: u64 = 20; // the first wait_for_job ends before a render of 90 s does

/// The result's text read as a JSON object, else nothing.
fn object_of(result: &Value) -> Option<Value> {
    serde_json::from_str::<Value>(&text_of(result)).ok().filter(Value::is_object)
}

fn is(v: &Value, text: &str) -> bool {
    v.as_str() == Some(text)
}

/// Runs the render as a job and checks rule S17 on the way; (the final result, the record of the calls).
pub fn long_render(client: &Client, check: &mut dyn FnMut(&str, bool, Value) -> bool, arguments: Value,
    busy_probe: &str, token: &str) -> (Option<Value>, Value) {
    let t0 = Instant::now();
    let (first, first_s) = client.tool_with("render_image", arguments.clone(), 120.0, Some(token));
    let answered = Instant::now();
    let running = object_of(&first).unwrap_or_else(|| json!({}));
    let job = get(&running, "job");
    let mut record = Map::new();
    record.insert("first_s".into(), json!(first_s));
    record.insert("first".into(), if truthy(&running) { running.clone() } else { json!(clip(&text_of(&first), 400)) });
    let limit = get(&arguments, "max_seconds");
    let ok = !is_error(&first)
        && is(&get(&running, "status"), "running")
        && truthy(&job)
        && is(&get(&running, "tool"), "render_image")
        && get(&running, "next").as_str().unwrap_or("").contains("wait_for_job")
        && (DETACH_S as f64 - 1.0..=DETACH_S as f64 + 8.0).contains(&first_s);
    check(&format!("render_image of {} s answers, not as an error, 'running' with a job after about {DETACH_S} s \
        (rule S17)", py_str(&limit)), ok, Value::Object(record.clone()));
    if !truthy(&job) {
        return (None, Value::Object(record));
    }
    let (busy, busy_s) = client.tool_with(busy_probe, json!({}), 30.0, None);
    let busy_record = json!({"seconds": busy_s, "text": clip(&text_of(&busy), 300)});
    record.insert("busy".into(), busy_record.clone());
    check(&format!("while the job runs {busy_probe} is told at once that the app is busy (rules M13, S11)"),
        is_error(&busy) && text_of(&busy).contains("正忙") && busy_s < 5.0, busy_record);
    let mut waits: Vec<Value> = Vec::new();
    let mut result = None;
    for i in 0..8 {
        // the first wait is short, so the job is still running: 'running' again; then the default wait
        let (wait, wait_s) =
            if i == 0 { (json!({"job": job, "wait_s": FIRST_WAIT_S}), FIRST_WAIT_S) } else { (json!({"job": job}), JOB_WAIT_S) };
        let (w, s) = client.tool_with("wait_for_job", wait, 90.0, None);
        let data = object_of(&w).unwrap_or_else(|| json!({}));
        waits.push(json!({"seconds": s, "wait_s": wait_s, "status": get(&data, "status"), "error": get(&w, "isError")}));
        if !is_error(&w) && is(&get(&data, "status"), "running") {
            if get(&data, "job") != job {
                break;
            }
            continue;
        }
        result = Some(w);
        break;
    }
    record.insert("waits".into(), json!(waits));
    record.insert("total_s".into(), json!(round(t0.elapsed().as_secs_f64(), 1)));
    let seconds = |w: &Value| at(w, "seconds").as_f64().unwrap_or(f64::MAX);
    let asked = |w: &Value| at(w, "wait_s").as_f64().unwrap_or_default();
    let ok = result.as_ref().is_some_and(|r| !is_error(r))
        && is(at(&waits[0], "status"), "running")
        && waits.iter().all(|w| seconds(w) <= asked(w) + 5.0)
        && waits.iter().filter(|w| is(at(w, "status"), "running")).all(|w| (seconds(w) - asked(w)).abs() <= 3.0);
    check("wait_for_job answers within its wait_s: 'running' for the same job while the render goes on, then its \
        result (rule S17)", ok, Value::Object(record.clone()));
    let (again, _) = client.tool_with("wait_for_job", json!({"job": job}), 30.0, None);
    check("the job's result is taken once: asking again is refused (rule S17)",
        is_error(&again) && text_of(&again).contains("没有这个 job"), json!(clip(&text_of(&again), 200)));
    let notes = client.progress(token);
    let values: Vec<f64> =
        notes.iter().map(|(_, p)| at(p, "progress").as_f64().unwrap_or_else(|| panic!("not a number: {p}"))).collect();
    let message = |p: &Value| get(p, "message").as_str().unwrap_or("").to_string();
    let progress = json!({"count": notes.len(), "values": values.iter().take(20).collect::<Vec<_>>(),
        "message": notes.first().map(|(_, p)| get(p, "message"))});
    record.insert("progress".into(), progress.clone());
    let limit_words = format!("时限 {} 秒", py_str(&limit));
    let ok = notes.len() as u64 >= DETACH_S / 5 - 2
        && values.windows(2).all(|w| w[0] < w[1])
        && notes.iter().all(|(_, p)| message(p).contains("render_image 已运行") && message(p).contains(&limit_words))
        && notes.iter().all(|(t, _)| *t <= answered + Duration::from_millis(500));
    check("the call with a progressToken got notifications/progress every 5 s, rising, naming the time limit, and \
        none after its answer (rule S17)", ok, progress);
    (result, Value::Object(record))
}
