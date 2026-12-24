// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A ropeway.exe started with `--test-hooks` and fake Daz Studio or Blender listeners ticking on threads (they were
//! tests/exe_server.py and tests/test_server.py's `Harness`, plan item 37).
//!
//! Messages go to the process's stdin; what it writes to stdout is kept in `out`. What the tests set on the server
//! (detach_s, progress_every_s, the clock, the selected instance, a failing request) and read from it (its leases)
//! goes through the exe's hidden `dbmcp/test` method, whose answers never reach `out`. After each message the harness
//! waits for an answer to `dbmcp/test`: the exe reads stdin in order, so every answer the message gets at once (all
//! but tools/call's) has been written by then.

use super::{TempDir, fake, modern, tool, tool_with, ToolOpts, write_tools};
use dazblender_mailbox::listener::{Busy, Call, Listener, Outcome};
use dazblender_mailbox::mailbox;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

const TEST: &str = "dbmcp/test";
const HIDDEN: &str = "dbmcp-test-";
pub const WAIT: Duration = Duration::from_secs(5);

/// The extra tools every harness's server has.
pub fn extra_tools() -> Vec<Value> {
    let o = ToolOpts::default;
    vec![
        tool("echo", "Echo", "Echo text.", json!({"text": {"type": "string"}})),
        tool("snapshot", "Snapshot", "A fake viewport image.", json!({})),
        tool("big", "Big", "Much text.", json!({"chars": {"type": "integer"}})),
        tool("fail", "Fail", "Fails.", json!({"message": {"type": "string"}})),
        tool_with("sleep", "Sleep", "Sleeps.", json!({"seconds": {"type": "number"}}), ToolOpts { timeout_s: 0.4, ..o() }),
        tool_with("nap", "Nap", "Sleeps, then answers text and an image.", json!({"seconds": {"type": "number"}}),
            ToolOpts { timeout_s: 10.0, ..o() }),
        tool_with("zap", "Zap", "Deletes after a preview.", json!({"target": {"type": "string"}}), ToolOpts { confirm: true, ..o() }),
        tool_with("draw", "Draw", "Renders until it is done or asked to stop.",
            json!({"seconds": {"type": "number"}, "linger": {"type": "number"}, "keep": {"type": "boolean"}}),
            ToolOpts { timeout_s: 10.0, stop: true, ..o() }),
    ]
}

#[derive(Default)]
struct Pipes {
    out: Vec<Value>,
    answers: HashMap<String, Value>,
    stderr: Vec<String>,
}

#[derive(Default)]
struct Shared {
    pipes: Mutex<Pipes>,
    changed: Condvar,
}

impl Shared {
    fn lock(&self) -> std::sync::MutexGuard<'_, Pipes> {
        self.pipes.lock().unwrap_or_else(|e| e.into_inner())
    }
}

/// ropeway.exe with `--test-hooks`.
pub struct Server {
    child: Child,
    stdin: Option<ChildStdin>,
    shared: Arc<Shared>,
    ids: AtomicUsize,
    readers: Vec<JoinHandle<()>>,
}

impl Server {
    pub fn start(app: &str, root: &Path, folder: &Path, claim_timeout: Option<f64>, poll: Option<f64>) -> Server {
        let mut command = Command::new(super::EXE);
        command.args(["serve", "--app", app, "--mailbox"]).arg(root).arg("--test-hooks");
        let tools = write_tools(folder, &extra_tools());
        command.arg("--catalog").arg(tools);
        if let Some(s) = claim_timeout {
            command.args(["--claim-timeout", &format!("{s:?}")]);
        }
        if let Some(s) = poll {
            command.args(["--poll", &format!("{s:?}")]);
        }
        command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        let mut child = command.spawn().expect("starting ropeway.exe");
        let (stdout, stderr) = (child.stdout.take().unwrap(), child.stderr.take().unwrap());
        let shared = Arc::new(Shared::default());
        let s = Arc::clone(&shared);
        let out = std::thread::spawn(move || {
            for line in BufReader::new(stdout).split(b'\n').map_while(Result::ok) {
                let message: Value = serde_json::from_slice(&line).unwrap_or_else(|_| json!(String::from_utf8_lossy(&line)));
                let mut pipes = s.lock();
                match message.get("id").and_then(Value::as_str).filter(|id| id.starts_with(HIDDEN)) {
                    Some(id) => {
                        pipes.answers.insert(id.to_string(), message.clone());
                    }
                    None => pipes.out.push(message),
                }
                s.changed.notify_all();
            }
        });
        let s = Arc::clone(&shared);
        let err = std::thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                s.lock().stderr.push(line);
                s.changed.notify_all();
            }
        });
        let stdin = child.stdin.take();
        Server { child, stdin, shared, ids: AtomicUsize::new(1), readers: vec![out, err] }
    }

    /// The process id of the server: the `sender_pid` of the requests it sends.
    pub fn pid(&self) -> u32 {
        self.child.id()
    }

    fn send(&mut self, raw: &[u8]) {
        let stdin = self.stdin.as_mut().expect("stdin is open");
        stdin.write_all(raw).unwrap();
        if !raw.ends_with(b"\n") {
            stdin.write_all(b"\n").unwrap();
        }
        stdin.flush().unwrap();
    }

    fn hidden(&mut self, method: &str, params: Value) -> Value {
        let id = format!("{HIDDEN}{}", self.ids.fetch_add(1, Ordering::Relaxed));
        self.send(json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}).to_string().as_bytes());
        let end = Instant::now() + WAIT;
        let mut pipes = self.shared.lock();
        let answer = loop {
            if let Some(a) = pipes.answers.remove(&id) {
                break a;
            }
            let left = end.saturating_duration_since(Instant::now());
            assert!(!left.is_zero(), "ropeway.exe did not answer {method}");
            pipes = self.shared.changed.wait_timeout(pipes, left).unwrap().0;
        };
        assert!(answer.get("error").is_none(), "ropeway.exe refused {method}: {}", answer["error"]);
        answer["result"].clone()
    }

    fn hook(&mut self, params: Value) -> Value {
        self.hidden(TEST, params)
    }

    pub fn handle_message(&mut self, message: &Value) {
        self.send(message.to_string().as_bytes());
        self.hook(json!({}));
    }

    pub fn handle_line(&mut self, raw: &[u8]) {
        self.send(raw);
        self.hook(json!({}));
    }

    /// The server's MCP instructions (rule S9).
    pub fn instructions(&mut self) -> String {
        self.hidden("server/discover", json!({"_meta": modern()}))["instructions"].as_str().unwrap().to_string()
    }

    pub fn selected(&mut self) -> Value {
        self.hook(json!({}))["selected"].clone()
    }

    pub fn set_selected(&mut self, pid: i64) {
        self.hook(json!({"selected": pid}));
    }

    pub fn leases(&mut self) -> Vec<String> {
        let leases = self.hook(json!({}))["leases"].clone();
        serde_json::from_value(leases).unwrap()
    }

    pub fn set_detach_s(&mut self, seconds: f64) {
        self.hook(json!({"detach_s": seconds}));
    }

    pub fn set_progress_every_s(&mut self, seconds: f64) {
        self.hook(json!({"progress_every_s": seconds}));
    }

    /// The server's clock runs `seconds` ahead of the real one (0: the real one).
    pub fn set_clock_offset(&mut self, seconds: f64) {
        self.hook(json!({"clock_offset_s": seconds}));
    }

    /// The next request of `method` ends in an internal error, as a bug would.
    pub fn fail_next(&mut self, method: &str) {
        self.hook(json!({"fail_next": method}));
    }

    /// True once `text` is in what the exe wrote to stderr.
    pub fn wait_stderr(&self, text: &str, wait: Duration) -> bool {
        let end = Instant::now() + wait;
        let mut pipes = self.shared.lock();
        while !pipes.stderr.iter().any(|l| l.contains(text)) {
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return false;
            }
            pipes = self.shared.changed.wait_timeout(pipes, left).unwrap().0;
        }
        true
    }

    /// The first message written with id `id` (taken out of `out`), waiting up to `wait`.
    pub fn maybe_response(&self, id: &Value, wait: Duration) -> Option<Value> {
        let end = Instant::now() + wait;
        let mut pipes = self.shared.lock();
        loop {
            if let Some(at) = pipes.out.iter().position(|m| m.get("id") == Some(id)) {
                return Some(pipes.out.remove(at));
            }
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return None;
            }
            pipes = self.shared.changed.wait_timeout(pipes, left).unwrap().0;
        }
    }

    /// What the server wrote that no test took yet.
    pub fn out(&self) -> Vec<Value> {
        self.shared.lock().out.clone()
    }

    pub fn clear_out(&self) {
        self.shared.lock().out.clear();
    }

    pub fn close(&mut self) {
        if self.child.try_wait().ok().flatten().is_none() {
            self.stdin = None;
            let end = Instant::now() + Duration::from_secs(5);
            while self.child.try_wait().ok().flatten().is_none() && Instant::now() < end {
                std::thread::sleep(Duration::from_millis(5));
            }
            if self.child.try_wait().ok().flatten().is_none() {
                let _ = self.child.kill();
                let _ = self.child.wait();
            }
        }
        for reader in self.readers.drain(..) {
            let _ = reader.join();
        }
    }
}

impl Drop for Server {
    fn drop(&mut self) {
        self.close();
    }
}

// ---------------------------------------------------------------- fake apps

/// A fake tool: what it answers for a call.
pub type Handler = Arc<dyn Fn(&Call<'_>) -> Outcome + Send + Sync>;
pub type BusyState = Arc<dyn Fn() -> Busy + Send + Sync>;

pub fn handler(f: impl Fn(&Call<'_>) -> Outcome + Send + Sync + 'static) -> Handler {
    Arc::new(f)
}

/// A text answer.
pub fn text(value: impl AsRef<str>) -> Outcome {
    Outcome::Content(json!([fake::text(value.as_ref())]))
}

/// A listener of a fake app, ticking on a thread every 10 ms (or not at all).
pub struct App {
    pub listener: Arc<Listener>,
    stop: Arc<AtomicBool>,
    thread: Option<JoinHandle<()>>,
    stopped: bool,
}

impl App {
    /// Stop ticking and listening: the presence and the empty inbox go.
    pub fn stop(&mut self) {
        self.halt();
        if !self.stopped {
            self.listener.stop();
            self.stopped = true;
        }
    }

    fn halt(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        if let Some(thread) = self.thread.take() {
            let _ = thread.join();
        }
    }
}

impl Drop for App {
    fn drop(&mut self) {
        self.stop();
    }
}

/// What `Harness::app` takes (tests/test_server.py's keywords).
pub struct AppOpts {
    pub pid: i64,
    pub ticking: bool,
    pub busy: Option<BusyState>,
    /// the tools and their handlers; None: the fake tools of `fake`
    pub tools: Option<Vec<(&'static str, Handler)>>,
    pub app: &'static str,
    pub plugin_version: Option<&'static str>,
}

impl Default for AppOpts {
    fn default() -> Self {
        AppOpts { pid: 4242, ticking: true, busy: None, tools: None, app: "daz", plugin_version: None }
    }
}

/// A server writing into `out`, plus fake Daz Studio or Blender listeners ticking on threads.
pub struct Harness {
    pub root: PathBuf,
    pub server: Server,
    pub apps: Vec<App>,
    _dirs: Vec<TempDir>,
}

impl Harness {
    pub fn new() -> Harness {
        Harness::with(0.3, "daz", None)
    }

    /// `app`: the server's app; `root`: share another harness's mailbox (the other app's server on it).
    pub fn with(claim_timeout: f64, app: &str, root: Option<&Path>) -> Harness {
        let mut dirs = vec![TempDir::new("dbmcp-test-")];
        let root = match root {
            Some(r) => r.to_path_buf(),
            None => {
                dirs.push(TempDir::new("dbmcp-test-"));
                dirs[1].path().to_path_buf()
            }
        };
        let server = Server::start(app, &root, dirs[0].path(), Some(claim_timeout), Some(0.01));
        Harness { root, server, apps: Vec::new(), _dirs: dirs }
    }

    pub fn call_full(&mut self, method: &str, params: Value, id: Value, is_modern: bool, wait: Duration) -> Value {
        let mut params = params.as_object().cloned().unwrap_or_default();
        if is_modern {
            params.insert("_meta".into(), modern());
        }
        let mut message = json!({"jsonrpc": "2.0", "id": id, "method": method});
        if !params.is_empty() {
            message["params"] = Value::Object(params);
        }
        self.server.handle_message(&message);
        self.response(&id, wait)
    }

    pub fn call(&mut self, method: &str, params: Value, id: impl Into<Value>) -> Value {
        self.call_full(method, params, id.into(), false, WAIT)
    }

    pub fn call_modern(&mut self, method: &str, params: Value, id: impl Into<Value>) -> Value {
        self.call_full(method, params, id.into(), true, WAIT)
    }

    pub fn tool_full(&mut self, name: &str, arguments: Value, id: Value, is_modern: bool, wait: Duration) -> Value {
        let arguments = if super::truthy(&arguments) { arguments } else { json!({}) };
        self.call_full("tools/call", json!({"name": name, "arguments": arguments}), id, is_modern, wait)
    }

    pub fn tool(&mut self, name: &str, arguments: Value, id: impl Into<Value>) -> Value {
        self.tool_full(name, arguments, id.into(), false, WAIT)
    }

    pub fn maybe_response(&self, id: &Value, wait: Duration) -> Option<Value> {
        self.server.maybe_response(id, wait)
    }

    pub fn response(&self, id: &Value, wait: Duration) -> Value {
        self.maybe_response(id, wait).unwrap_or_else(|| panic!("no response to request {id}"))
    }

    /// Start a fake app; its index in `apps`.
    pub fn app(&mut self, o: AppOpts) -> usize {
        let mut program = fake::program(o.app, super::VERSION);
        if let Some(v) = o.plugin_version {
            program["plugin_version"] = json!(v);
        }
        let names: Vec<String> = match &o.tools {
            Some(tools) => tools.iter().map(|(n, _)| n.to_string()).collect(),
            None => fake::TOOLS.iter().map(|t| t.to_string()).collect(),
        };
        let listener = Arc::new(Listener::new(&self.root, o.app, program.clone(), &names, o.pid).expect("a listener"));
        listener.start(mailbox::now()).expect("writing the presence");
        let stop = Arc::new(AtomicBool::new(false));
        let thread = o.ticking.then(|| {
            let (l, s) = (Arc::clone(&listener), Arc::clone(&stop));
            let busy = o.busy.clone();
            let tools: HashMap<&'static str, Handler> = o.tools.clone().unwrap_or_default().into_iter().collect();
            let default = o.tools.is_none();
            std::thread::spawn(move || {
                while !s.load(Ordering::Relaxed) {
                    let mut busy = || Ok(busy.as_ref().map_or(Busy::Free, |b| b()));
                    let mut run = |call: &Call<'_>| {
                        Ok(if default {
                            fake::run(&program, call).expect("a fake tool")
                        } else {
                            tools[call.tool](call)
                        })
                    };
                    let _ = l.tick(mailbox::now(), &mut busy, &mut run);
                    std::thread::sleep(Duration::from_millis(10));
                }
            })
        });
        self.apps.push(App { listener, stop, thread, stopped: false });
        self.apps.len() - 1
    }

    /// A busy presence as another program may write it: with `reason` as it is (not cut), or without the field when
    /// `reason` is None (a program from before busy_reason).
    pub fn write_presence(&self, pid: i64, reason: Option<Value>) {
        let now = mailbox::utc(mailbox::now());
        let mut presence = json!({"format": "ropeway-mailbox", "format_version": "0.1",
            "program": fake::program("daz", super::VERSION), "pid": pid, "started": now, "updated": now,
            "actions": ["run_tool"], "busy": true, "tools": ["get_app_info"]});
        if let Some(reason) = reason {
            presence["busy_reason"] = reason;
        }
        let path = mailbox::presence_path(&self.root, "daz", pid);
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, presence.to_string()).unwrap();
    }
}

impl Drop for Harness {
    fn drop(&mut self) {
        for app in &mut self.apps {
            app.halt();
        }
        self.server.close();
        for app in &mut self.apps {
            app.stop();
        }
    }
}

/// The text blocks of a tools/call result, joined.
pub fn text_of(response: &Value) -> String {
    let content = response["result"]["content"].as_array().unwrap_or_else(|| panic!("no content in {response}"));
    content.iter().filter(|c| c["type"] == "text").map(|c| c["text"].as_str().unwrap_or_default()).collect()
}

/// The text blocks of a tools/call result, one by one.
pub fn blocks(response: &Value) -> Vec<String> {
    let content = response["result"]["content"].as_array().unwrap_or_else(|| panic!("no content in {response}"));
    content.iter().filter(|c| c["type"] == "text").map(|c| c["text"].as_str().unwrap_or_default().to_string()).collect()
}

/// `text` read as JSON.
pub fn parsed(text: &str) -> Value {
    serde_json::from_str(text).unwrap_or_else(|e| panic!("{e}: {text}"))
}

/// The names in `folder`, or nothing when it is missing.
pub fn names_in(folder: &Path) -> Vec<String> {
    std::fs::read_dir(folder)
        .map(|d| d.filter_map(Result::ok).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
        .unwrap_or_default()
}

/// `folder` is there and empty (Python's `os.listdir(folder) == []`, which fails on a missing folder).
pub fn empty_dir(folder: &Path) -> bool {
    folder.is_dir() && names_in(folder).is_empty()
}

/// A tools/call result that says it is an error.
pub fn is_error(response: &Value) -> bool {
    response["result"]["isError"] == true
}

/// A tools/call result that says it is no error: `isError` is there and false.
pub fn ok(response: &Value) -> bool {
    response["result"]["isError"] == false
}

/// Wait up to `wait` for `done`.
pub fn wait_for(wait: Duration, done: impl Fn() -> bool) -> bool {
    let end = Instant::now() + wait;
    while !done() {
        if Instant::now() >= end {
            return false;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    true
}

/// Standard base64 (RFC 4648, with padding) decoded.
pub fn b64decode(text: &str) -> Vec<u8> {
    let value = |c: u8| match c {
        b'A'..=b'Z' => c - b'A',
        b'a'..=b'z' => c - b'a' + 26,
        b'0'..=b'9' => c - b'0' + 52,
        b'+' => 62,
        b'/' => 63,
        _ => panic!("not base64: {:?}", c as char),
    };
    let bytes: Vec<u8> = text.bytes().filter(|&c| c != b'=').collect();
    let mut out = Vec::with_capacity(bytes.len() * 3 / 4);
    for chunk in bytes.chunks(4) {
        let v: Vec<u32> = chunk.iter().map(|&c| u32::from(value(c))).collect();
        let n = v.iter().enumerate().fold(0u32, |n, (i, x)| n | (x << (18 - 6 * i)));
        out.push((n >> 16) as u8);
        if v.len() > 2 {
            out.push((n >> 8) as u8);
        }
        if v.len() > 3 {
            out.push(n as u8);
        }
    }
    out
}
