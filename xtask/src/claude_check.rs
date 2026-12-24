// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask claude-code-check [--app daz|blender]`: plan item 1's acceptance, Claude Code calls this server
//! through a temporary MCP config (it replaced tools/claude_code_check.ps1, plan item 36). Touches no user or project
//! MCP configuration (--mcp-config plus --strict-mcp-config), starts the fake app (cargo xtask fakeapp) on a temporary
//! mailbox, runs one `claude -p` (a small amount of Claude usage), and cleans up. The server is ROPEWAY_EXE, else the
//! debug build. Exit code 0 = Claude Code called get_app_info and the fake app answered.

use crate::mailbox;
use crate::util::{self, TempDir, take_value};
use serde_json::{Value, json};
use std::fs;
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// ropeway.exe: ROPEWAY_EXE, else the debug build `cargo xtask check` makes; None when it is not there.
pub fn server_exe() -> Option<PathBuf> {
    let exe = util::env_nonempty("ROPEWAY_EXE")
        .map_or_else(|| util::target_dir().join("debug").join("ropeway.exe"), PathBuf::from);
    exe.is_file().then_some(exe)
}

/// The JSON result `claude -p --output-format json` printed among its output lines.
fn json_result(output: &str) -> Option<Value> {
    let lines: Vec<&str> = output.lines().filter(|l| l.trim_start().starts_with('{')).collect();
    serde_json::from_str(&lines.join("\n")).ok()
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let app = match take_value(&mut args, "--app") {
        Ok(a) => a.unwrap_or_else(|| "daz".into()),
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    if !matches!(app.as_str(), "daz" | "blender") || !args.is_empty() {
        println!("usage: cargo xtask claude-code-check [--app daz|blender]");
        return 2;
    }
    let Some(exe) = server_exe() else {
        println!("no ropeway.exe (ROPEWAY_EXE, else ../target/debug/ropeway.exe): run cargo build --package ropeway");
        return 2;
    };
    let (xtask, claude) = match (std::env::current_exe(), util::which("claude")) {
        (Ok(x), Some(c)) => (x, c),
        (Err(e), _) => {
            println!("this program's path (the fake app): {e}");
            return 2;
        }
        (_, None) => {
            println!("claude is not on PATH");
            return 2;
        }
    };
    let temp = match TempDir::new("dbmcp-claude-") {
        Ok(t) => t,
        Err(e) => {
            println!("temporary folder: {e}");
            return 2;
        }
    };
    let root = temp.path();
    let (stop, config, name) = (root.join("stop"), root.join("mcp.json"), format!("dbmcp-{app}"));
    let servers = json!({"mcpServers": {&name: {"command": util::slashes(&exe),
        "args": ["serve", "--app", &app, "--mailbox", util::slashes(root)]}}});
    if let Err(e) = fs::write(&config, servers.to_string()) {
        println!("{}: {e}", config.display());
        return 2;
    }
    let fake = Command::new(&xtask)
        .args(["fakeapp", "--app", &app, "--root"])
        .arg(util::slashes(root))
        .args(["--stop-file", &util::slashes(&stop), "--max-seconds", "240"])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();
    let mut fake = match fake {
        Ok(f) => f,
        Err(e) => {
            println!("starting the fake app: {e}");
            return 2;
        }
    };
    let deadline = Instant::now() + Duration::from_secs(30);
    while !mailbox::is_listening(root, &app, i64::from(fake.id())) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(200));
    }
    let prompt = format!("Call the get_app_info tool of the {name} MCP server exactly once. Then answer with one line: \
                          the values of its \"app\" and \"pid\" fields, and nothing else.");
    let mut cmd = Command::new(&claude);
    cmd.args(["-p", &prompt, "--mcp-config"]).arg(&config).args(["--strict-mcp-config", "--allowedTools",
        &format!("mcp__{name}__get_app_info"), "--output-format", "json"]);
    let code = match util::run_captured(&mut cmd, Duration::from_secs(600)) {
        Err(e) => {
            println!("starting claude: {e}");
            1
        }
        Ok(out) => match json_result(&out.stdout) {
            None => {
                let all = format!("{}{}", out.stdout, out.stderr);
                let tail: Vec<&str> = all.lines().rev().take(20).collect();
                println!("{}", tail.into_iter().rev().collect::<Vec<_>>().join("\n"));
                println!("claude printed no JSON result");
                1
            }
            Some(r) => {
                let result = r.get("result").map(crate::text::plain).unwrap_or_default();
                println!("claude result: {result}");
                if r.get("is_error") != Some(&Value::Bool(true)) && result.contains(&fake.id().to_string()) {
                    println!("PASS: Claude Code reached the fake app (pid {}) through the server", fake.id());
                    0
                } else {
                    println!("FAIL: expected the fake app's pid {} in the answer", fake.id());
                    1
                }
            }
        },
    };
    let _ = fs::write(&stop, "");
    let mut exit = None;
    if !util::wait_for(&mut fake, Duration::from_secs(10), &mut exit).unwrap_or(false) {
        let _ = fake.kill();
        let _ = fake.wait();
    }
    let (files, _) = util::walk(root).unwrap_or_default();
    let left = files.iter().filter(|f| !matches!(f.as_str(), "stop" | "mcp.json")).count();
    println!("mailbox leftovers: {left}");
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_result_is_found_among_the_lines() {
        let out = "some warning\n{\"type\":\"result\",\"is_error\":false,\"result\":\"DAZ Studio 4242\"}\n";
        assert_eq!(json_result(out).unwrap()["result"], "DAZ Studio 4242");
        assert!(json_result("no json here\n").is_none());
    }
}
