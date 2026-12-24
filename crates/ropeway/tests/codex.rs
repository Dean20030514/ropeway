// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What Codex 0.180.0 sends for a tool call that outlives the server's wait, message by message, and what it needs to
//! read in each answer (spec/SERVER.md S12, S17, S19, S22; plan item 82). No Codex runs here.
//!
//! The messages and the demands on the answers are from Codex's source, github.com/openai/codex at `rust-v0.180.0`
//! under codex-rs/, and the MCP SDK it is built with, github.com/modelcontextprotocol/rust-sdk at `3a03a84` under
//! crates/rmcp/src/ ("sdk:" below):
//! - a local stdio server gets `server/discover` first, not `initialize` (rmcp-client/src/protocol_mode.rs, sdk:
//!   service/client.rs `discover_startup`), then `tools/list`, then `codex/connection/open` for the chat
//!   (codex-mcp/src/rmcp_client.rs `start_server_task`, connection_pool.rs `open_on_server`);
//! - every request's id counts up from 0 and, but for the discovery, has a progress token that does too (sdk:
//!   service.rs `send_request_with_option_and_subscription`);
//! - rmcp-client/src/tool_task.rs: a call names the Tasks extension if the discovery did; the task is asked for every
//!   `pollIntervalMs`, any error ends the call, and each new `statusMessage` is reported, which `codex exec` prints as
//!   a line (exec/src/event_processor_with_human_output.rs);
//! - a call given up before its answer gets `notifications/cancelled`, a task `tasks/cancel`
//!   (rmcp-client/src/request_cancellation.rs); a chat that ends sends those first, then `codex/connection/release`
//!   (connection_pool.rs `ServerLease::release`).

mod common;

use common::harness::{AppOpts, Handler, Harness, WAIT, handler, names_in, text, wait_for};
use dazblender_mailbox::mailbox;
use serde_json::{Map, Value, json};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::time::Duration;

const PID: i64 = 4242;
const VERSION: &str = "2026-07-28";
const TASKS: &str = "io.modelcontextprotocol/tasks";
const LEASE: &str = "codex/connection-lease";
const CHAT: &str = "0d6f2a52-6d0e-4b53-9c1c-6a3a5e1f7b20"; // a lease id is a random UUID
const WAIT_S: f64 = 50.0; // S17

/// A fake render_image: it runs until the test finishes it or its request's `.stop` marker comes (M17).
#[derive(Default)]
struct Render {
    finish: AtomicBool,
    stopped: AtomicUsize,
}

impl Render {
    fn tool(self: &Arc<Self>) -> Handler {
        let render = Arc::clone(self);
        handler(move |call| {
            let marker = call.stop_file();
            while !marker.exists() {
                if render.finish.load(Ordering::Relaxed) {
                    return text("rendered");
                }
                std::thread::sleep(Duration::from_millis(10));
            }
            std::fs::remove_file(&marker).unwrap();
            render.stopped.fetch_add(1, Ordering::Relaxed);
            text("stopped")
        })
    }

    fn was_stopped(&self, times: usize) -> bool {
        wait_for(Duration::from_secs(3), || self.stopped.load(Ordering::Relaxed) == times)
    }
}

/// Codex's connection to the server, with one chat on it.
struct Codex {
    h: Harness,
    render: Arc<Render>,
    next_id: i64,
    /// `codex exec`'s lines for the running call: its status messages, each when it differs from the one before.
    printed: Vec<String>,
}

impl Codex {
    /// Start the server beside a fake Daz Studio whose `draw` is a render, and open the chat's lease.
    fn start() -> Codex {
        let render = Arc::new(Render::default());
        let mut h = Harness::new();
        h.app(AppOpts { pid: PID, tools: Some(vec![("draw", render.tool())]), ..Default::default() });
        let mut codex = Codex { h, render, next_id: 0, printed: Vec::new() };
        let discovered = codex.request("server/discover", json!({}));
        // sdk: model.rs `DiscoverResult`: all of these must be there
        assert_eq!(discovered["resultType"], "complete", "{discovered}");
        assert!(discovered["supportedVersions"].as_array().unwrap().contains(&json!(VERSION)), "{discovered}");
        assert!(discovered["ttlMs"].is_u64() && discovered["cacheScope"].is_string(), "{discovered}");
        // with these two Codex takes tasks and tells the server about its chats
        for extension in [TASKS, LEASE] {
            assert!(discovered["capabilities"]["extensions"][extension].is_object(), "{extension}: {discovered}");
        }
        let listed = codex.request("tools/list", json!({}));
        assert!(listed["tools"].as_array().unwrap().iter().any(|t| t["name"] == "draw"), "{listed}");
        assert!(listed.get("nextCursor").is_none_or(Value::is_null), "Codex would ask for another page: {listed}");
        codex.request("codex/connection/open", json!({"leaseId": CHAT}));
        codex
    }

    /// Send the next request with the metadata Codex puts on every one of them, and `params`'s own; its id.
    fn send(&mut self, method: &str, mut params: Value) -> i64 {
        let id = self.next_id;
        self.next_id += 1;
        let mut extensions = Map::from_iter([(LEASE.to_string(), json!({}))]);
        if method == "tools/call" || method.starts_with("tasks/") {
            extensions.insert(TASKS.to_string(), json!({}));
        }
        let mut meta = json!({
            "io.modelcontextprotocol/protocolVersion": VERSION,
            "io.modelcontextprotocol/clientInfo": {"name": "codex-mcp-client", "title": "Codex", "version": "0.180.0"},
            "io.modelcontextprotocol/clientCapabilities":
                {"elicitation": {"form": {}, "url": {}}, "extensions": extensions},
        });
        if method != "server/discover" {
            meta["progressToken"] = json!(id - 1);
        }
        if method == "tools/call" || method.starts_with("tasks/") {
            // the call's own metadata goes on its task's requests too (core/src/mcp_tool_call.rs, managed_client.rs);
            // the turn metadata holds more, all of it Codex's own
            meta["callId"] = json!("call_7Hq2");
            meta["threadId"] = json!("019b4f0e-1c3a-7d21-8f54-2f1c0a9be001");
            meta["sessionId"] = json!("019b4f0e-1c3a-7d21-8f54-2f1c0a9be001");
            meta["x-codex-turn-metadata"] = json!({"turn_id": "7"});
            meta["codex/connectionLease"] = json!(CHAT);
        }
        params["_meta"] = meta;
        self.h.server.handle_message(&json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}));
        id
    }

    /// The result of request `id`: an error answer ends whatever Codex was doing.
    fn result(&self, id: i64) -> Value {
        let answer = self.h.response(&json!(id), WAIT);
        assert!(answer["result"].is_object(), "Codex gives up: {answer}");
        answer["result"].clone()
    }

    fn request(&mut self, method: &str, params: Value) -> Value {
        let id = self.send(method, params);
        self.result(id)
    }

    /// `tools/call` of the render, which is still running when the server's wait is over, 50 s after it came: the task
    /// Codex gets for it.
    fn call_that_outlives_the_wait(&mut self) -> Value {
        self.h.server.set_progress_every_s(0.1); // how often the server looks at its clock while a call runs
        let id = self.send("tools/call", json!({"name": "draw", "arguments": {"seconds": 90}}));
        self.h.server.set_clock_offset(WAIT_S);
        let task = self.result(id);
        self.read_task(&task, "task");
        assert_eq!(task["status"], "working", "{task}");
        task
    }

    /// `tasks/get`: the same task as it is now.
    fn poll(&mut self, task: &Value) -> Value {
        let now = self.request("tasks/get", json!({"taskId": task["taskId"]}));
        self.read_task(&now, "complete");
        assert_eq!(now["taskId"], task["taskId"], "MCP task identity changed");
        now
    }

    /// What Codex must find in a task (sdk: model/task.rs `Task`, `CreateTaskResult`, `GetTaskResult`), and the line it
    /// prints for it (`Progress::report`; a task that ended has none).
    fn read_task(&mut self, task: &Value, result_type: &str) {
        assert_eq!(task["resultType"], result_type, "{task}");
        for key in ["taskId", "status", "createdAt", "lastUpdatedAt"] {
            assert!(task[key].is_string(), "{key}: {task}");
        }
        for key in ["ttlMs", "pollIntervalMs"] {
            assert!(task[key].is_null() || task[key].is_u64(), "{key}: {task}");
        }
        if task["status"] == "working" {
            let message = task["statusMessage"].as_str().filter(|m| !m.trim().is_empty()).unwrap_or("Working");
            if self.printed.last().is_none_or(|last| last != message) {
                self.printed.push(message.to_string());
            }
        }
    }

    /// The user gives up on a request that has no answer yet.
    fn give_up(&mut self, id: i64) {
        self.h.server.handle_message(&json!({"jsonrpc": "2.0", "method": "notifications/cancelled",
            "params": {"requestId": id, "reason": "MCP request cancelled by caller"}}));
    }

    fn inbox(&self) -> Vec<String> {
        names_in(&mailbox::inbox_path(&self.h.root, "daz", PID))
    }
}

impl Drop for Codex {
    /// The fake Daz Studio waits for its render: a failed test must not leave one running.
    fn drop(&mut self) {
        self.render.finish.store(true, Ordering::Relaxed);
    }
}

/// The seconds in "... 50 秒 ...".
fn seconds_in(message: &str) -> i64 {
    let before = message.split(" 秒").next().unwrap();
    before.rsplit(' ').next().unwrap().parse().unwrap_or_else(|_| panic!("no seconds in {message}"))
}

#[test]
fn a_call_that_outlives_the_wait_is_waited_for() {
    // rule S22: the chat's call becomes a task; Codex asks for it every pollIntervalMs until it has the call's result
    let mut codex = Codex::start();
    let mut task = codex.call_that_outlives_the_wait();
    // the server's clock moves by the time Codex sleeps between two polls; the test does not wait
    let mut waited_s = 0.0;
    while waited_s < 24.0 {
        waited_s += task["pollIntervalMs"].as_f64().unwrap() / 1000.0;
        codex.h.server.set_clock_offset(WAIT_S + waited_s);
        task = codex.poll(&task);
        assert_eq!(task["status"], "working", "{task}");
    }
    // a line when the call became a task, then one every 10 s, not one at every poll
    let seconds: Vec<i64> = codex.printed.iter().map(|m| seconds_in(m)).collect();
    assert_eq!(seconds, [50, 60, 70], "{:#?}", codex.printed);
    codex.render.finish.store(true, Ordering::Relaxed);
    while task["status"] == "working" {
        std::thread::sleep(Duration::from_millis(20));
        task = codex.poll(&task);
    }
    assert_eq!(task["status"], "completed", "{task}");
    assert_eq!(task["result"], json!({"content": [{"type": "text", "text": "rendered"}], "isError": false}));
    assert!(codex.render.was_stopped(0));
}

#[test]
fn a_task_given_up_stops_the_render() {
    // rules S22 and S12, with S19: Esc between two polls sends tasks/cancel; the chat then ends
    let mut codex = Codex::start();
    let task = codex.call_that_outlives_the_wait();
    let task = codex.poll(&task);
    assert_eq!((&task["status"], codex.render.stopped.load(Ordering::Relaxed)), (&json!("working"), 0), "{task}");
    // sdk: model/task.rs `TaskAckResult`: this and nothing else
    let acknowledged = codex.request("tasks/cancel", json!({"taskId": task["taskId"]}));
    assert_eq!(acknowledged, json!({"resultType": "complete"}));
    codex.request("codex/connection/release", json!({"leaseId": CHAT}));
    assert!(codex.render.was_stopped(1), "Daz Studio was not asked to stop");
    assert!(wait_for(WAIT, || codex.inbox().is_empty()), "left in the inbox: {:?}", codex.inbox());
}

#[test]
fn a_call_given_up_within_the_wait_stops_the_render() {
    // rule S12: Esc before the server's wait is over: there is no task yet, and the call gets no answer
    let mut codex = Codex::start();
    let id = codex.send("tools/call", json!({"name": "draw", "arguments": {"seconds": 90}}));
    assert!(wait_for(WAIT, || codex.inbox().iter().any(|n| n.ends_with(".claim"))), "Daz Studio never took the call");
    codex.give_up(id);
    assert!(codex.render.was_stopped(1), "Daz Studio was not asked to stop");
    assert!(codex.h.maybe_response(&json!(id), Duration::from_millis(300)).is_none());
}
