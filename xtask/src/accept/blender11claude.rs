// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 11 acceptance with Claude Code, ported from tests/blender/claude_item11.py (plan item 37): one
//! `claude -p` (uses a little Claude quota), one Blender renders.
//!
//! `cargo xtask accept blender 11-claude [--version 5.3] [--model <alias>] [--seconds 90] [--tasks]`
//!
//! Starts one Blender in the background (tests/blender/item4b_scene.py with its own throwaway profile, TEMP/TMP and
//! mailbox, as item 4b), gives `claude -p` only this server, named `blender`, through a temporary MCP config
//! (--strict-mcp-config, no setting sources, no built-in tools; render_image and wait_for_job allowed) and asks in
//! Chinese for a Cycles render of --seconds into the run folder, without naming wait_for_job. Passes when Claude Code
//! called render_image once, got 'running' with a job, then called wait_for_job with that job until it had the result,
//! and answered with the file, which exists. Touches no MCP client configuration. Writes
//! work/blender-runs/claude-item11-<time>/check.json and claude.jsonl (the stream-json transcript).
//!
//! --tasks (plan item 64): Claude Code takes MCP tasks (rule S22), as it does in an interactive session; print mode
//! needs a stream-json input and a variable for it. Passes when the render became a task, Claude Code never called
//! wait_for_job, and the turn that answered was started by the task's end, not by a message.

use super::leftover;
use super::scene::{path_text, scene};
use crate::live::blender::{Run, blender_exe};
use crate::live::client::server_exe;
use crate::live::{clip, get, png_size, py_eq, py_str, round, tail, truthy};
use crate::util::{self, TempDir};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::Path;
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::time::{Duration, Instant};

/// Runs `cmd` (claude -p reading stream-json), sends `prompt` as the one user message and keeps its standard input open
/// until a turn ends with `file` on disk, which is after the MCP task it waits for; then closes it. The input's end
/// would end the session, and the task with it.
fn run_open(cmd: &mut Command, prompt: &str, file: &Path, limit: Duration) -> std::io::Result<util::Outcome> {
    let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn()?;
    let mut input = child.stdin.take();
    if let Some(pipe) = &mut input {
        let message = json!({"type": "user", "message": {"role": "user", "content": prompt}});
        writeln!(pipe, "{message}")?;
        pipe.flush()?;
    }
    let (send, lines) = mpsc::channel();
    let out = child.stdout.take();
    std::thread::spawn(move || {
        for line in out.into_iter().flat_map(|o| BufReader::new(o).lines()).map_while(Result::ok) {
            if send.send(line).is_err() {
                return;
            }
        }
    });
    let (end, mut stdout) = (Instant::now() + limit, String::new());
    while let Ok(line) = lines.recv_timeout(end.saturating_duration_since(Instant::now())) {
        let m = serde_json::from_str::<Value>(&line).unwrap_or_default();
        stdout.push_str(&line);
        stdout.push('\n');
        if m["type"] == "result" && file.is_file() {
            input = None; // closes it: claude ends
        }
    }
    drop(input);
    let code = match child.try_wait()? {
        None if Instant::now() >= end => {
            child.kill()?;
            child.wait()?;
            None
        }
        Some(status) => status.code(),
        None => child.wait()?.code(),
    };
    Ok(util::Outcome { code, stdout, stderr: String::new() })
}

/// One tool call of a transcript.
struct Call {
    name: String,
    input: Value,
    result: Option<String>,
    error: Value,
}

/// (the tool calls in order, the final result message) of a stream-json run.
fn transcript(text: &str) -> (Vec<Call>, Option<Value>) {
    let (mut calls, mut by_id, mut last) = (Vec::<Call>::new(), HashMap::<String, usize>::new(), None);
    for line in text.lines() {
        let Ok(m) = serde_json::from_str::<Value>(line) else { continue };
        let blocks = m["message"]["content"].as_array().cloned().unwrap_or_default();
        match m["type"].as_str() {
            Some("assistant") => {
                for b in blocks.iter().filter(|b| b["type"] == "tool_use") {
                    by_id.insert(py_str(&b["id"]), calls.len());
                    calls.push(Call { name: py_str(&b["name"]), input: get(b, "input"), result: None, error: Value::Null });
                }
            }
            Some("user") => {
                for b in blocks.iter().filter(|b| b["type"] == "tool_result") {
                    let Some(&i) = b["tool_use_id"].as_str().and_then(|id| by_id.get(id)) else { continue };
                    let text = match &b["content"] {
                        Value::String(s) => s.clone(),
                        c => c
                            .as_array()
                            .into_iter()
                            .flatten()
                            .filter(|x| x["type"] == "text")
                            .map(|x| x["text"].as_str().unwrap_or_default().to_string())
                            .collect::<Vec<_>>()
                            .join("\n"),
                    };
                    calls[i].result = Some(text);
                    calls[i].error = get(b, "is_error");
                }
            }
            Some("result") => last = Some(m),
            _ => {}
        }
    }
    (calls, last)
}

/// Whether the call's result says that Claude Code follows it as an MCP task (its wording, 2.1.352).
fn became_a_task(call: &Call) -> bool {
    call.result.as_deref().is_some_and(|r| r.contains("started server-side task task-"))
}

/// Whether the turn this final message ends was started by the end of an MCP task.
fn woken_by_a_task(last: &Value) -> bool {
    last["origin"]["kind"] == "task-notification" && last["origin"]["taskKind"] == "mcp-task"
}

fn claude_run(run: &mut Run, claude: &Path, version: &str, model: Option<&str>, seconds: u64, tasks: bool) {
    let root = run.dir.join("mailbox");
    let extra = ["--command", "ropeway", "--max-seconds", "900"];
    let inst = run.launch(version, &format!("background-{version}"), &root, true, &extra, 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let config = run.dir.join("mcp.json");
    let servers = json!({"mcpServers": {"blender": {"command": path_text(&server_exe()),
        "args": ["serve", "--app", "blender", "--mailbox", path_text(&root)]}}});
    fs::write(&config, servers.to_string()).unwrap_or_else(|e| panic!("{}: {e}", config.display()));
    let file = inst.folder.join("render-claude.png");
    let prompt = format!("用 blender 的 render_image 工具以 Cycles 引擎渲染当前场景，max_seconds 设为 {seconds}，文件存到 \
        {} 。拿到最终结果后，用一行回答：渲染文件的路径和渲染用了多少秒。", path_text(&file));
    let cwd = TempDir::new("dbmcp-claude11-").unwrap_or_else(|e| panic!("a temporary folder: {e}"));
    let mut cmd = Command::new(claude);
    cmd.arg("-p");
    if tasks {
        // print mode takes MCP tasks only from a stream-json input and with the variable (code.claude.com/docs/en/mcp)
        cmd.args(["--input-format", "stream-json"]);
        cmd.env("CLAUDE_AUTO_BACKGROUND_TASKS", "1").env("MCP_PROTOCOL_NEGOTIATION", "auto");
        cmd.env_remove("CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND").env_remove("CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS");
    } else {
        cmd.arg(&prompt);
    }
    cmd.args(["--output-format", "stream-json", "--verbose", "--mcp-config"])
        .arg(&config)
        .args(["--strict-mcp-config", "--setting-sources", "", "--tools", "", "--allowedTools"])
        .args(["mcp__blender__render_image", "mcp__blender__wait_for_job"])
        .current_dir(cwd.path());
    if let Some(m) = model {
        cmd.args(["--model", m]);
    }
    let t = Instant::now();
    let limit = Duration::from_secs(900);
    let done = if tasks { run_open(&mut cmd, &prompt, &file, limit) } else { util::run_captured(&mut cmd, limit) };
    let done = done.unwrap_or_else(|e| panic!("starting claude: {e}"));
    let took = round(t.elapsed().as_secs_f64(), 1);
    fs::write(run.dir.join("claude.jsonl"), &done.stdout).unwrap_or_else(|e| panic!("claude.jsonl: {e}"));
    let (calls, last) = transcript(&done.stdout);
    let summary = json!(calls
        .iter()
        .map(|c| json!({"name": c.name, "input": c.input, "error": c.error,
            "result": clip(c.result.as_deref().unwrap_or_default(), 300)}))
        .collect::<Vec<_>>());
    let ended = last.as_ref().is_some_and(|f| truthy(f) && !truthy(&get(f, "is_error")));
    run.check("claude -p ran to its end without an error", done.code == Some(0) && ended,
        json!({"exit": done.code, "seconds": took, "stderr": tail(&done.stderr, 500),
            "cost_usd": last.as_ref().map(|f| get(f, "total_cost_usd"))}));
    let renders: Vec<&Call> = calls.iter().filter(|c| c.name == "mcp__blender__render_image").collect();
    let waits: Vec<&Call> = calls.iter().filter(|c| c.name == "mcp__blender__wait_for_job").collect();
    let job = renders
        .first()
        .and_then(|r| r.result.as_deref())
        .and_then(|s| serde_json::from_str::<Value>(s).ok())
        .map(|v| get(&v, "job"))
        .unwrap_or(Value::Null);
    let asked = renders.len() == 1
        && py_eq(&get(&renders[0].input, "max_seconds"), &json!(seconds))
        && get(&renders[0].input, "engine").as_str().unwrap_or_default().to_lowercase() == "cycles";
    if tasks {
        run.check(&format!("Claude Code called render_image once, Cycles at {seconds} s, and got a task (rule S22)"),
            asked && became_a_task(renders[0]), summary.clone());
        let woken = last.as_ref().is_some_and(woken_by_a_task);
        run.check("then its turn ended, and the task's end started the turn with the answer; it never called \
            wait_for_job (rule S22)", waits.is_empty() && woken,
            json!({"calls": summary, "origin": last.as_ref().map(|f| get(f, "origin"))}));
    } else {
        run.check(&format!("Claude Code called render_image once, Cycles at {seconds} s, and got 'running' with a job \
            (rule S17)"), asked && truthy(&job), summary.clone());
        let final_wait = waits.last().and_then(|w| w.result.as_deref()).unwrap_or_default();
        let ok = !waits.is_empty()
            && waits.iter().all(|w| get(&w.input, "job") == job)
            && !final_wait.is_empty()
            && !final_wait.contains("\"running\"")
            && final_wait.contains("render-claude.png");
        run.check("then it called wait_for_job with that job, by itself, until the result came (rule S17)", ok, summary);
    }
    let size = if file.is_file() { png_size(&fs::read(&file).unwrap_or_default()) } else { None };
    let answer = last.as_ref().and_then(|f| f["result"].as_str()).unwrap_or_default().to_string();
    run.check("the render is on disk and Claude Code's answer names it",
        size == Some((640, 360)) && answer.contains("render-claude.png"), json!({"size": size, "answer": clip(&answer, 300)}));
}

pub fn main(mut args: Vec<String>) -> u8 {
    let tasks = util::take_flag(&mut args, "--tasks");
    let options = (|| -> Result<(String, Option<String>, u64), String> {
        let version = util::take_value(&mut args, "--version")?.unwrap_or_else(|| "5.3".into());
        let model = util::take_value(&mut args, "--model")?;
        let seconds = match util::take_value(&mut args, "--seconds")? {
            Some(s) => s.parse().map_err(|e| format!("--seconds: {e}"))?,
            None => 90,
        };
        Ok((version, model, seconds))
    })();
    let (version, model, seconds) = match options {
        Ok(o) => o,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    if leftover(&args) {
        return 2;
    }
    let claude = util::which("claude");
    let Some(claude) = claude.filter(|_| blender_exe(&version).is_file()) else {
        println!("needs claude on PATH and Blender {version}");
        return 2;
    };
    let mut run = Run::new("claude-item11", &scene());
    run.guarded(true, |run| claude_run(run, &claude, &version, model.as_deref(), seconds, tasks))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_transcript_pairs_each_call_with_its_result() {
        let lines = [
            r#"{"type":"assistant","message":{"content":[{"type":"text","text":"x"},{"type":"tool_use","id":"a","name":"mcp__blender__render_image","input":{"max_seconds":90}}]}}"#,
            r#"{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"a","content":[{"type":"text","text":"{\"job\":\"j1\"}"}]}]}}"#,
            "not json",
            r#"{"type":"assistant","message":{"content":[{"type":"tool_use","id":"b","name":"mcp__blender__wait_for_job","input":{"job":"j1"}}]}}"#,
            r#"{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"b","content":"done","is_error":false}]}}"#,
            r#"{"type":"result","result":"render-claude.png, 90 s","is_error":false}"#,
        ];
        let (calls, last) = transcript(&lines.join("\n"));
        assert_eq!(calls.len(), 2);
        assert_eq!(calls[0].result.as_deref(), Some(r#"{"job":"j1"}"#));
        assert_eq!((calls[1].name.as_str(), calls[1].result.as_deref(), &calls[1].error),
            ("mcp__blender__wait_for_job", Some("done"), &json!(false)));
        assert_eq!(last.as_ref().map(|m| m["result"].clone()), Some(json!("render-claude.png, 90 s")));
        assert!(!became_a_task(&calls[0]) && !last.as_ref().is_some_and(woken_by_a_task));
    }

    #[test]
    fn a_task_is_told_from_a_job() {
        // the shapes Claude Code 2.1.352 wrote on 2026-12-23
        let lines = [
            r#"{"type":"assistant","message":{"content":[{"type":"tool_use","id":"a","name":"mcp__blender__render_image","input":{}}]}}"#,
            r#"{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"a","content":[{"type":"text","text":"MCP tool \"blender/render_image\" started server-side task task-61a4. It was moved to the background"}]}]}}"#,
            r#"{"type":"result","result":"waiting","is_error":false}"#,
        ];
        let (calls, last) = transcript(&lines.join("\n"));
        assert!(became_a_task(&calls[0]) && !last.as_ref().is_some_and(woken_by_a_task));
        let end = r#"{"type":"result","result":"done","is_error":false,"origin":{"kind":"task-notification","producer":"session-task","taskKind":"mcp-task"}}"#;
        assert!(transcript(end).1.as_ref().is_some_and(woken_by_a_task));
    }
}
