// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the black-box tests of ropeway.exe share (plan item 37; they were Python, under tests/): the exe as a separate
//! process with a reader thread, temporary folders, the extra tools a test gives the server (`serve --catalog`) and a
//! fake Daz Studio or Blender listening through the mailbox crate's listener with the tools of `fake`.
//!
//! Each test file is its own crate and uses only part of this.
#![allow(dead_code)]

pub mod fake;
pub mod harness;

use dazblender_mailbox::listener::{Busy, Call, Listener, Outcome};
use dazblender_mailbox::mailbox;
use serde_json::{Map, Value, json};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, ExitStatus, Stdio};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::mpsc::{Receiver, channel};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

/// ropeway.exe as cargo built it for these tests.
pub const EXE: &str = env!("CARGO_BIN_EXE_ropeway");
/// The server's version: the fake plugins are of it, so that no call gets the note of rule S21 unless a test asks.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
/// The 2026-07-28 revision's per-request `_meta` (rule S2).
pub fn modern() -> Value {
    json!({"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}})
}

/// Python's truth of a JSON value (what the Python tests' `x or {}` meant).
pub use dazblender_mailbox::text::truthy;

/// The tool definitions of the server for `app` in spec/tools-<app>.json, in their order, with our "_" keys.
pub fn tools(app: &str) -> Vec<Value> {
    let path = repo().join("spec").join(format!("tools-{app}.json"));
    let data: Value = serde_json::from_str(&std::fs::read_to_string(&path).expect("spec/tools-<app>.json")).unwrap();
    data["tools"].as_array().expect("tools").clone()
}

/// A file's SHA-256 as Windows says it, apart from the code under test.
pub fn sha256(path: &std::path::Path) -> String {
    let said = std::process::Command::new("certutil").arg("-hashfile").arg(path).arg("SHA256").output().expect("certutil");
    let said = String::from_utf8_lossy(&said.stdout).into_owned();
    said.lines().find(|l| l.len() == 64 && l.chars().all(|c| c.is_ascii_hexdigit())).expect("a digest").to_string()
}

/// The repository.
pub fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..").canonicalize().expect("crates/ropeway is in the repository")
}

/// A temporary folder, removed when dropped.
pub struct TempDir(PathBuf);

impl TempDir {
    pub fn new(prefix: &str) -> TempDir {
        static COUNT: AtomicUsize = AtomicUsize::new(0);
        let n = COUNT.fetch_add(1, Ordering::Relaxed);
        let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.subsec_nanos()).unwrap_or(0);
        let path = std::env::temp_dir().join(format!("{prefix}{}-{n}-{nanos:08x}", std::process::id()));
        std::fs::create_dir_all(&path).expect("making a temporary folder");
        TempDir(path)
    }

    pub fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

// ---------------------------------------------------------------- extra tools for `serve --catalog`

/// The keywords of `tool_with` (they were tests/tooldefs.py's `tool()`'s until plan item 37).
pub struct ToolOpts {
    pub required: &'static [&'static str],
    pub read_only: bool,
    pub destructive: bool,
    pub idempotent: bool,
    pub runs: &'static str,
    pub timeout_s: f64,
    /// the tool overwrites or deletes only after a preview (rule S16)
    pub confirm: bool,
    /// false: the call never becomes a job (rule S17)
    pub detach: bool,
    /// the tool stops when asked (rule M17)
    pub stop: bool,
}

impl Default for ToolOpts {
    fn default() -> Self {
        ToolOpts {
            required: &[],
            read_only: true,
            destructive: false,
            idempotent: true,
            runs: "app",
            timeout_s: default_timeout_s(),
            confirm: false,
            detach: true,
            stop: false,
        }
    }
}

/// The longest wait for an app tool's reply (rule S17): get_app_info's `_timeout_s` in spec/tools-daz.json.
pub fn default_timeout_s() -> f64 {
    let path = repo().join("spec").join("tools-daz.json");
    let data: Value = serde_json::from_str(&std::fs::read_to_string(&path).expect("spec/tools-daz.json")).unwrap();
    let tools = data["tools"].as_array().expect("tools");
    let info = tools.iter().find(|t| t["name"] == "get_app_info").expect("get_app_info");
    info["_timeout_s"].as_f64().expect("_timeout_s")
}

/// A tool definition in the form of the server's, with our "_" keys.
pub fn tool(name: &str, title: &str, description: &str, properties: Value) -> Value {
    tool_with(name, title, description, properties, ToolOpts::default())
}

pub fn tool_with(name: &str, title: &str, description: &str, properties: Value, o: ToolOpts) -> Value {
    let mut schema = Map::new();
    schema.insert("type".into(), json!("object"));
    let mut props = properties.as_object().cloned().unwrap_or_default();
    let (mut read_only, mut destructive, mut idempotent) = (o.read_only, o.destructive, o.idempotent);
    if o.confirm {
        props.insert("confirm".into(), json!({"type": "string", "maxLength": 64}));
        (read_only, destructive, idempotent) = (false, true, false);
    }
    schema.insert("properties".into(), Value::Object(props));
    schema.insert("additionalProperties".into(), json!(false));
    if !o.required.is_empty() {
        schema.insert("required".into(), json!(o.required));
    }
    let mut out = json!({
        "name": name, "title": title, "description": description, "inputSchema": schema,
        "annotations": {"title": title, "readOnlyHint": read_only, "destructiveHint": destructive,
            "idempotentHint": idempotent, "openWorldHint": false},
        "_runs": o.runs, "_timeout_s": o.timeout_s, "_confirm": o.confirm, "_detach": o.detach,
    });
    if o.stop {
        out["_stop"] = json!(true);
    }
    if o.confirm {
        out["_meta"] = json!({"anthropic/requiresUserInteraction": true});
    }
    out
}

/// Write `tools` into `<folder>/extra-tools.json`, for `serve --catalog`.
pub fn write_tools(folder: &Path, tools: &[Value]) -> PathBuf {
    let path = folder.join("extra-tools.json");
    std::fs::write(&path, serde_json::to_string(tools).unwrap()).expect("writing the extra tools");
    path
}

// ---------------------------------------------------------------- the server as a process

/// A ropeway.exe process: stdin piped, its stdout read line by line (bytes, with their "\n") on a thread. `raw` holds
/// all of stdout as read.
pub struct Proc {
    pub child: Child,
    stdin: Option<ChildStdin>,
    lines: Receiver<Vec<u8>>,
    reader: Option<JoinHandle<()>>,
    pub raw: Arc<Mutex<Vec<u8>>>,
}

impl Proc {
    /// Start `command` with stdin and stdout piped (stderr as the command says).
    pub fn start(mut command: Command) -> Proc {
        command.stdin(Stdio::piped()).stdout(Stdio::piped());
        let mut child = command.spawn().expect("starting ropeway.exe");
        let stdin = child.stdin.take();
        let stdout = child.stdout.take().expect("piped stdout");
        let raw = Arc::new(Mutex::new(Vec::new()));
        let (tx, lines) = channel();
        let all = Arc::clone(&raw);
        let reader = std::thread::spawn(move || {
            let mut stdout = BufReader::new(stdout);
            loop {
                let mut line = Vec::new();
                match stdout.read_until(b'\n', &mut line) {
                    Ok(0) | Err(_) => break,
                    Ok(_) => {
                        all.lock().unwrap().extend_from_slice(&line);
                        if tx.send(line).is_err() {
                            break;
                        }
                    }
                }
            }
        });
        Proc { child, stdin, lines, reader: Some(reader), raw }
    }

    /// `ropeway.exe serve --app <app> --mailbox <root> --catalog <tools>`, stderr dropped.
    pub fn serve(app: &str, root: &Path, tools: &Path) -> Command {
        let mut command = Command::new(EXE);
        command.args(["serve", "--app", app, "--mailbox"]).arg(root).arg("--catalog").arg(tools);
        command.stderr(Stdio::null());
        command
    }

    pub fn write_line(&mut self, data: &[u8]) {
        let stdin = self.stdin.as_mut().expect("stdin is open");
        stdin.write_all(data).and_then(|()| stdin.write_all(b"\n")).and_then(|()| stdin.flush()).expect("writing to the server");
    }

    pub fn send(&mut self, message: &Value) {
        self.write_line(serde_json::to_string(message).unwrap().as_bytes());
    }

    /// The next stdout line, waiting until `end`.
    pub fn next_line(&self, end: Instant) -> Option<Vec<u8>> {
        self.lines.recv_timeout(end.saturating_duration_since(Instant::now()).max(Duration::from_millis(10))).ok()
    }

    /// The lines read but not taken yet.
    pub fn rest(&self) -> Vec<Vec<u8>> {
        self.lines.try_iter().collect()
    }

    /// The first message with id `id` (JSON equality: 1 is not 1.0), waiting up to `wait`; lines before it are dropped.
    pub fn response(&self, id: &Value, wait: Duration) -> Value {
        let end = Instant::now() + wait;
        while let Some(line) = self.next_line(end) {
            if let Ok(message) = serde_json::from_slice::<Value>(&line)
                && message.get("id") == Some(id)
            {
                return message;
            }
            if Instant::now() >= end {
                break;
            }
        }
        panic!("no response to request {id}");
    }

    pub fn close_stdin(&mut self) {
        self.stdin = None;
    }

    /// Wait up to `within` for the process to end.
    pub fn wait(&mut self, within: Duration) -> Option<ExitStatus> {
        let end = Instant::now() + within;
        loop {
            if let Some(status) = self.child.try_wait().expect("waiting for ropeway.exe") {
                return Some(status);
            }
            if Instant::now() >= end {
                return None;
            }
            std::thread::sleep(Duration::from_millis(5));
        }
    }

    /// Wait for the reader to reach the end of stdout.
    pub fn join_reader(&mut self) {
        if let Some(reader) = self.reader.take() {
            let _ = reader.join();
        }
    }
}

impl Drop for Proc {
    fn drop(&mut self) {
        self.stdin = None;
        if self.child.try_wait().ok().flatten().is_none() {
            let _ = self.child.kill();
        }
        let _ = self.child.wait();
        self.join_reader();
    }
}

// ---------------------------------------------------------------- a fake Daz Studio or Blender

/// The started listener of a fake `app` with process id `pid` and the tools `tools`, of the server's version.
pub fn listener(root: &Path, app: &str, pid: i64, tools: &[&str]) -> Arc<Listener> {
    let names: Vec<String> = tools.iter().map(|t| t.to_string()).collect();
    let listener = Listener::new(root, app, fake::program(app, VERSION), &names, pid).expect("a listener");
    listener.start(mailbox::now()).expect("writing the presence");
    Arc::new(listener)
}

/// A started listener, ticking on a thread every `every` (or not at all), stopped when dropped.
pub struct Fake {
    pub listener: Arc<Listener>,
    stop: Arc<AtomicBool>,
    thread: Option<JoinHandle<()>>,
}

pub type Run = Box<dyn FnMut(&Call<'_>) -> Outcome + Send>;
pub type BusyFn = Box<dyn FnMut() -> Busy + Send>;

impl Fake {
    /// The listener, never ticking: requests stay in its inbox.
    pub fn idle(listener: Arc<Listener>) -> Fake {
        Fake { listener, stop: Arc::new(AtomicBool::new(false)), thread: None }
    }

    pub fn ticking(listener: Arc<Listener>, every: Duration, mut busy: BusyFn, mut run: Run) -> Fake {
        let stop = Arc::new(AtomicBool::new(false));
        let (l, s) = (Arc::clone(&listener), Arc::clone(&stop));
        let thread = std::thread::spawn(move || {
            while !s.load(Ordering::Relaxed) {
                let _ = l.tick(mailbox::now(), &mut || Ok(busy()), &mut |call| Ok(run(call)));
                std::thread::sleep(every);
            }
        });
        Fake { listener, stop, thread: Some(thread) }
    }

    /// The fake tools of `fake`, never busy, every 10 ms.
    pub fn with_fake_tools(listener: Arc<Listener>) -> Fake {
        let program = listener.program().clone();
        let run: Run = Box::new(move |call| fake::run(&program, call).expect("a fake tool"));
        Fake::ticking(listener, Duration::from_millis(10), Box::new(|| Busy::Free), run)
    }
}

impl Drop for Fake {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        if let Some(thread) = self.thread.take() {
            let _ = thread.join();
        }
        self.listener.stop();
    }
}
