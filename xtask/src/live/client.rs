// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A minimal MCP client of this repository's server over stdio, for the live checks (ported from tests/mcp_client.py,
//! plan item 37). Protocol revision 2025-11-25; safe for calls from several threads.

use super::round;
use crate::util;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::ffi::OsString;
use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicI64, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

/// ropeway.exe: ROPEWAY_EXE, else the debug build `cargo xtask check` makes.
pub fn server_exe() -> PathBuf {
    util::env_nonempty("ROPEWAY_EXE")
        .map(PathBuf::from)
        .unwrap_or_else(|| util::target_dir().join("debug").join("ropeway.exe"))
}

/// A log file opened for appending (several servers of one run may write into the same one).
pub fn append(path: &Path) -> File {
    OpenOptions::new().create(true).append(true).open(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

#[derive(Default)]
struct State {
    responses: HashMap<String, Value>,
    /// (when, message) of what the server sent unasked
    notifications: Vec<(Instant, Value)>,
}

pub struct Client {
    child: Mutex<Child>,
    stdin: Mutex<Option<ChildStdin>>,
    shared: Arc<(Mutex<State>, Condvar)>,
    next_id: AtomicI64,
    pub server_info: Value,
}

impl Client {
    /// The server for `app` on the mailbox `root`, its stderr appended to `log`; initialized as `name`.
    pub fn new(root: &Path, log: &Path, app: &str, name: &str) -> Client {
        Client::with_args(root, log, app, name, &[])
    }

    /// The same with `extra` after the server's arguments (`--test-hooks`).
    pub fn with_args(root: &Path, log: &Path, app: &str, name: &str, extra: &[&str]) -> Client {
        let args: Vec<OsString> = ["serve", "--app", app, "--mailbox"]
            .iter()
            .map(OsString::from)
            .chain([root.into()])
            .chain(extra.iter().map(OsString::from))
            .collect();
        Client::start(Command::new(server_exe()).args(args), log, name)
    }

    /// Another server started by `cmd` (an older one, plan item 24's check), its stderr appended to `log`.
    pub fn command(cmd: &mut Command, log: &Path, name: &str) -> Client {
        Client::start(cmd, log, name)
    }

    fn start(cmd: &mut Command, log: &Path, name: &str) -> Client {
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(append(log))
            .spawn()
            .unwrap_or_else(|e| panic!("starting {cmd:?}: {e}"));
        let shared: Arc<(Mutex<State>, Condvar)> = Arc::default();
        let stdout = child.stdout.take().expect("piped");
        let reader = Arc::clone(&shared);
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines() {
                let Ok(line) = line else { break };
                let message: Value = serde_json::from_str(&line).unwrap_or_else(|e| panic!("{e}: {line}"));
                let (state, cond) = &*reader;
                let mut state = state.lock().unwrap();
                if message.get("method").is_some() && message.get("id").is_none() {
                    state.notifications.push((Instant::now(), message));
                } else {
                    state.responses.insert(message["id"].to_string(), message);
                }
                cond.notify_all();
            }
        });
        let stdin = Mutex::new(child.stdin.take());
        let mut client =
            Client { child: Mutex::new(child), stdin, shared, next_id: AtomicI64::new(0), server_info: Value::Null };
        let r = client.call("initialize", json!({"protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": name, "version": "0"}}), 90.0);
        client.server_info = r["result"]["serverInfo"].clone();
        client.send(&json!({"jsonrpc": "2.0", "method": "notifications/initialized"}));
        client
    }

    /// Sends a message as it is (a request whose answer the caller looks for with `answered`, a notification).
    pub fn send(&self, message: &Value) {
        let mut stdin = self.stdin.lock().unwrap();
        let pipe = stdin.as_mut().expect("the client is closed");
        pipe.write_all(format!("{message}\n").as_bytes()).and_then(|()| pipe.flush()).expect("writing to the server");
    }

    /// The server's response to `method`; none within `timeout_s` ends the run.
    pub fn call(&self, method: &str, params: Value, timeout_s: f64) -> Value {
        let id = self.next_id.fetch_add(1, Ordering::SeqCst) + 1;
        let params = if params.is_null() { json!({}) } else { params };
        self.send(&json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}));
        let end = Instant::now() + Duration::from_secs_f64(timeout_s);
        let (state, cond) = &*self.shared;
        let mut state = state.lock().unwrap();
        loop {
            if let Some(r) = state.responses.remove(&id.to_string()) {
                return r;
            }
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() {
                panic!("{method}: no response in {timeout_s} s");
            }
            state = cond.wait_timeout(state, left).unwrap().0;
        }
    }

    /// (result, seconds) of tools/call, waiting at most 90 s.
    pub fn tool(&self, name: &str, arguments: Value) -> (Value, f64) {
        self.tool_with(name, arguments, 90.0, None)
    }

    /// (result, seconds) of tools/call; with `progress_token` the server may send notifications/progress.
    pub fn tool_with(&self, name: &str, arguments: Value, timeout_s: f64, progress_token: Option<&str>) -> (Value, f64) {
        let t = Instant::now();
        let arguments = if arguments.is_null() { json!({}) } else { arguments };
        let mut params = json!({"name": name, "arguments": arguments});
        if let Some(token) = progress_token {
            params["_meta"] = json!({"progressToken": token});
        }
        let r = self.call("tools/call", params, timeout_s);
        (r["result"].clone(), round(t.elapsed().as_secs_f64(), 2))
    }

    /// tools/call as a client of the 2026-07-28 revision that can show forms (S24): the question the user would be asked
    /// and what answers it, or None and the result of a call that asks nothing.
    pub fn asks(&self, name: &str, arguments: &Value) -> (Option<(String, Value)>, Value) {
        let r = self.with_forms(name, arguments, json!({}));
        let message = r["inputRequests"]["ok"]["params"]["message"].as_str().map(str::to_string);
        (message.map(|m| (m, r["requestState"].clone())), r)
    }

    /// The same call again with the user's consent: the box ticked and the form accepted.
    pub fn agreed(&self, name: &str, arguments: &Value, state: &Value) -> Value {
        let answer = json!({"ok": {"action": "accept", "content": {"run": true}}});
        self.with_forms(name, arguments, json!({"requestState": state, "inputResponses": answer}))
    }

    fn with_forms(&self, name: &str, arguments: &Value, mut params: Value) -> Value {
        params["name"] = json!(name);
        params["arguments"] = arguments.clone();
        params["_meta"] = json!({"io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}}});
        self.call("tools/call", params, 90.0)["result"].clone()
    }

    /// The server answered the request with this `id`.
    pub fn answered(&self, id: &Value) -> bool {
        self.shared.0.lock().unwrap().responses.contains_key(&id.to_string())
    }

    /// (when, params) of the notifications/progress the server sent for `token`.
    pub fn progress(&self, token: &str) -> Vec<(Instant, Value)> {
        let state = self.shared.0.lock().unwrap();
        state.notifications.iter()
            .filter(|(_, m)| m["method"] == "notifications/progress" && m["params"]["progressToken"] == token)
            .map(|(t, m)| (*t, m["params"].clone()))
            .collect()
    }

    /// Closes the server's stdin and waits up to 10 s for it to end, else kills it.
    pub fn close(&self) {
        self.stdin.lock().unwrap().take();
        let mut child = self.child.lock().unwrap();
        let mut code = None;
        if !util::wait_for(&mut child, Duration::from_secs(10), &mut code).unwrap_or(false) {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

impl Drop for Client {
    /// A run that ended early leaves no server behind.
    fn drop(&mut self) {
        let child = self.child.get_mut().unwrap();
        if child.try_wait().ok().flatten().is_none() {
            self.stdin.get_mut().unwrap().take();
            let mut code = None;
            if !util::wait_for(child, Duration::from_secs(10), &mut code).unwrap_or(false) {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}
