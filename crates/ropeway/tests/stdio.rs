// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The server as a separate process over stdio (protocol/SPEC.md rule S1), with a fake Daz Studio on a thread.
//! Ported from tests/test_stdio.py (plan item 37).

mod common;

use common::{Fake, Proc, TempDir, fake, modern, tool, write_tools};
use dazblender_mailbox::mailbox;
use serde_json::{Value, json};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// What a client might give a stdio server: a few variables only (the TypeScript SDK's default), no code page or
/// encoding settings.
fn minimal_env(command: &mut Command) {
    const KEEP: [&str; 6] = ["SYSTEMROOT", "PATH", "TEMP", "TMP", "USERPROFILE", "HOME"];
    command.env_clear();
    for (key, value) in std::env::vars_os() {
        if KEEP.iter().any(|k| key.to_string_lossy().eq_ignore_ascii_case(k)) {
            command.env(key, value);
        }
    }
}

/// Lines of `raw` (the server's stdout) that are not one JSON-RPC 2.0 message each.
fn stdout_problems(raw: &[u8]) -> Vec<String> {
    let mut problems = Vec::new();
    if raw.contains(&b'\r') {
        problems.push("carriage return in stdout".to_string());
    }
    for line in raw.split(|b| *b == b'\n').filter(|l| !l.is_empty()) {
        let start = String::from_utf8_lossy(&line[..line.len().min(60)]).into_owned();
        match std::str::from_utf8(line).ok().and_then(|l| serde_json::from_str::<Value>(l).ok()) {
            None => problems.push(format!("not JSON: {start:?}")),
            Some(message) if message.get("jsonrpc") != Some(&json!("2.0")) => {
                problems.push(format!("not JSON-RPC 2.0: {start:?}"))
            }
            Some(_) => {}
        }
    }
    problems
}

/// A server for the fake Daz Studio in `root`, with the extra tool echo.
fn server(root: &TempDir) -> Proc {
    let tools = write_tools(root.path(), &[tool("echo", "Echo", "Echo text.", json!({"text": {"type": "string"}}))]);
    let mut command = Command::new(common::EXE);
    command.args(["serve", "--app", "daz", "--mailbox"]).arg(root.path()).arg("--catalog").arg(&tools);
    minimal_env(&mut command);
    command.stderr(Stdio::piped());
    Proc::start(command)
}

fn pid() -> i64 {
    i64::from(std::process::id())
}

#[test]
fn session_over_stdio() {
    // rule S1: a probe, a fallback initialize, and calls; stdout holds MCP messages only
    let root = TempDir::new("dbmcp-test-");
    let _daz = Fake::with_fake_tools(common::listener(root.path(), "daz", pid(), &fake::TOOLS));
    let mut proc = server(&root);
    let wait = Duration::from_secs(10);
    proc.send(&json!({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": modern()}}));
    assert_eq!(proc.response(&json!(1), wait)["result"]["supportedVersions"], json!(["2026-07-28"]));
    proc.send(&json!({"jsonrpc": "2.0", "id": 2, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}}));
    assert_eq!(proc.response(&json!(2), wait)["result"]["protocolVersion"], "2025-06-18");
    proc.send(&json!({"jsonrpc": "2.0", "method": "notifications/initialized"}));
    proc.send(&json!({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "echo", "arguments": {"text": "你好，DAZ\n第二行"}}}));
    assert_eq!(proc.response(&json!(3), wait)["result"]["content"][0]["text"], "你好，DAZ\n第二行");
    proc.send(&json!({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "get_app_info", "arguments": {}, "_meta": modern()}}));
    let r = proc.response(&json!(4), wait);
    assert_eq!(r["result"]["resultType"], "complete");
    let info: Value = serde_json::from_str(r["result"]["content"][0]["text"].as_str().expect("a text block")).unwrap();
    assert_eq!(info["app"], "DAZ Studio");
    let t0 = Instant::now();
    proc.close_stdin();
    let status = proc.wait(Duration::from_secs(5)).expect("the server ends when stdin closes");
    assert!(t0.elapsed() < Duration::from_secs(1), "{:?}", t0.elapsed());
    assert_eq!(status.code(), Some(0));
    proc.join_reader();
    assert_eq!(stdout_problems(&proc.raw.lock().unwrap()), Vec::<String>::new());
}

#[test]
fn stdin_close_withdraws_calls_in_flight() {
    // rule S1 (with M9): the call to a Daz Studio that never claims is withdrawn when the client goes away
    let root = TempDir::new("dbmcp-test-");
    let _daz = Fake::idle(common::listener(root.path(), "daz", pid(), &fake::TOOLS));
    let mut proc = server(&root);
    proc.send(&json!({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_app_info"}}));
    let inbox = mailbox::inbox_path(root.path(), "daz", pid());
    let entries = || std::fs::read_dir(&inbox).map(|d| d.count()).unwrap_or(0);
    let end = Instant::now() + Duration::from_secs(5);
    while entries() == 0 && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(10));
    }
    assert_eq!(entries(), 1);
    let t0 = Instant::now();
    proc.close_stdin();
    proc.wait(Duration::from_secs(5)).expect("the server ends when stdin closes");
    assert!(t0.elapsed() < Duration::from_secs(1), "{:?}", t0.elapsed());
    assert_eq!(entries(), 0);
}

#[test]
fn the_stdout_check_sees_a_bad_line() {
    // guard for the guard: what stdout_problems reports
    assert_eq!(stdout_problems(b"{\"jsonrpc\":\"2.0\",\"id\":1}\n\n"), Vec::<String>::new());
    assert_eq!(stdout_problems(b"{\"jsonrpc\":\"2.0\"}\r\n"), ["carriage return in stdout"]);
    assert_eq!(stdout_problems(b"note\n[1]\n"), ["not JSON: \"note\"", "not JSON-RPC 2.0: \"[1]\""]);
}
