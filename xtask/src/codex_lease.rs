// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask codex-lease-check`: rules S19 and S22 with the real Codex (plan item 21's live check, run again for plan
//! items 30 and 36; it replaced tools/codex_lease_check.py; the task since plan item 82). Codex shares ropeway.exe through connection leases. A temporary
//! `-c` registration (no config.toml change; the real daz and blender registrations are turned off for this run)
//! starts ropeway.exe (ROPEWAY_EXE, else the debug build) behind `xtask lease-proxy`, which logs every line; two fake Daz
//! Studios listen on a temporary mailbox. Codex lists the instances, picks the one with the smaller pid and asks it
//! for its info and for a render that takes RENDER_S: longer than the server waits, so Codex, from 0.180.0, gets a task
//! and waits for its result itself. One `codex exec` (uses Codex quota, about 45k tokens; about two minutes). Record in work/codex-lease-<time>/; exit 0 =
//! every check passed. Codex runs as `node <its codex.js>`, not through codex.cmd (a batch file).

use crate::claude_check::server_exe;
use crate::util::{self, TempDir};
use crate::mailbox;
use serde_json::{Map, Value, json};
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const PROMPT: &str = "Use only the lease_daz MCP server. Call its list_instances tool, then call use_instance to select \
                      the instance with the smaller pid, then call get_app_info, then call render_image \
                      once with max_seconds 120 and wait for its result. Answer with one line: the pid that get_app_info \
                      returned, a space, the text that render_image returned, and nothing else.";
const RENDER_S: &str = "75"; // the server answers after 50 s (S17), its task's messages say 50, 60 and 70 s
const TASKS: &str = "io.modelcontextprotocol/tasks";

/// `xtask lease-proxy <exe> <log> <args...>`: runs `exe args...` on this program's stdin and stdout and appends every
/// line each way to `log` as {"t": seconds, "dir": ">" | "<" | "eof", "line": text}.
pub fn proxy(args: &[String]) -> u8 {
    let [exe, log, rest @ ..] = args else {
        println!("usage: xtask lease-proxy <exe> <log> <args...>");
        return 2;
    };
    let Ok(file) = fs::OpenOptions::new().create(true).append(true).open(log) else { return 2 };
    let file = Arc::new(Mutex::new(file));
    let record = {
        let file = Arc::clone(&file);
        move |dir: &str, line: &[u8]| {
            let t = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs_f64();
            let entry = json!({"t": t, "dir": dir, "line": String::from_utf8_lossy(line)});
            if let Ok(mut f) = file.lock() {
                let _ = writeln!(f, "{entry}");
                let _ = f.flush();
            }
        }
    };
    let Ok(mut child) = Command::new(exe).args(rest).stdin(Stdio::piped()).stdout(Stdio::piped()).spawn() else {
        return 2;
    };
    let (Some(mut to_child), Some(from_child)) = (child.stdin.take(), child.stdout.take()) else { return 2 };
    let up = record.clone();
    std::thread::spawn(move || {
        let mut input = BufReader::new(std::io::stdin().lock());
        let mut line = Vec::new();
        while input.read_until(b'\n', &mut line).is_ok_and(|n| n > 0) {
            up(">", &line);
            if to_child.write_all(&line).and_then(|()| to_child.flush()).is_err() {
                break;
            }
            line.clear();
        }
        up("eof", b"");
    });
    let mut output = BufReader::new(from_child);
    let mut stdout = std::io::stdout().lock();
    let mut line = Vec::new();
    while output.read_until(b'\n', &mut line).is_ok_and(|n| n > 0) {
        record("<", &line);
        let _ = stdout.write_all(&line).and_then(|()| stdout.flush());
        line.clear();
    }
    let code = child.wait().ok().and_then(|s| s.code()).unwrap_or(1);
    u8::try_from(code).unwrap_or(1)
}

/// `node` and Codex's codex.js, next to the codex.cmd (or codex.ps1) npm put on PATH.
fn codex() -> Result<(PathBuf, PathBuf), String> {
    let node = util::which("node").ok_or("node is not on PATH")?;
    let shim = ["codex.cmd", "codex.ps1"].iter().find_map(|n| util::which(n)).ok_or("codex is not on PATH")?;
    let script = shim.parent().unwrap_or(Path::new(".")).join(r"node_modules\@openai\codex\bin\codex.js");
    if !script.is_file() {
        return Err(format!("no Codex at {}", script.display()));
    }
    Ok((node, script))
}

/// The checks of one run, in order, from the proxy's log, the fake apps' pids and Codex's answer.
fn checks(log: &[Value], pids: &[u32], listening: bool, answer: Option<&str>) -> (Vec<(&'static str, bool)>, Value) {
    let lines = |dir: &str| -> Vec<Value> {
        log.iter()
            .filter(|x| x["dir"] == dir)
            .filter_map(|x| x["line"].as_str())
            .filter(|l| !l.trim().is_empty())
            .filter_map(|l| serde_json::from_str(l).ok())
            .collect()
    };
    let (sent, got) = (lines(">"), lines("<"));
    let methods: Vec<Value> = sent.iter().map(|m| m.get("method").cloned().unwrap_or(Value::Null)).collect();
    let discover = got.iter().any(|m| m["result"]["capabilities"].to_string().contains("codex/connection-lease"));
    let lease = sent.iter().find(|m| m["method"] == "codex/connection/open").map(|m| m["params"]["leaseId"].clone());
    let lease = lease.and_then(|l| l.as_str().map(str::to_string)).filter(|l| !l.is_empty());
    let calls: Vec<&Value> = sent.iter().filter(|m| m["method"] == "tools/call").collect();
    let with_lease = calls.iter().filter(|m| lease.as_ref().is_some_and(|l| m["params"]["_meta"].to_string()
        .contains(l.as_str()))).count();
    let infos: Vec<&Value> = calls.iter().filter(|m| m["params"]["name"] == "get_app_info").map(|m| &m["id"]).collect();
    let mut info_pids = Vec::new();
    for m in &got {
        if infos.contains(&&m["id"]) && m.get("result").is_some() {
            for block in m["result"]["content"].as_array().into_iter().flatten() {
                if let Some(Ok(v)) = block["text"].as_str().map(serde_json::from_str::<Value>) {
                    info_pids.push(v["pid"].clone());
                }
            }
        }
    }
    let tasks: Vec<&Value> = got.iter().map(|m| &m["result"]).filter(|r| r.get("taskId").is_some()).collect();
    let is_task = tasks.first().is_some_and(|r| r["resultType"] == "task");
    let read = tasks.last().is_some_and(|r| r["status"] == "completed" && r["result"]["content"][0]["text"] == "rendered");
    let asked = |name: &str| calls.iter().any(|m| m["params"]["name"] == name);
    let mut told: Vec<&str> = tasks.iter().filter_map(|r| r["statusMessage"].as_str()).collect();
    told.dedup();
    let steps = told.len() == 3 && ["50", "60", "70"].iter().zip(&told).all(|(s, t)| t.contains(s));
    let smaller = pids.first().copied();
    let found = vec![
        ("both fake Daz Studios listen", listening),
        ("server/discover answers with the codex/connection-lease extension", discover),
        ("Codex opens a lease", lease.is_some()),
        ("every tools/call carries the lease", !calls.is_empty() && with_lease == calls.len()),
        ("get_app_info answers from the smaller pid", smaller.is_some_and(|p| info_pids == [json!(p)])),
        ("every tools/call names the Tasks extension", !calls.is_empty()
            && calls.iter().all(|m| m["params"]["_meta"].to_string().contains(TASKS))),
        ("the long render becomes a task and Codex reads its result, without wait_for_job",
            is_task && read && asked("render_image") && !asked("wait_for_job")),
        ("the task's messages say 50, 60 and 70 s", steps),
        ("Codex's answer is that pid and the render's result",
            smaller.is_some_and(|p| answer == Some(format!("{p} rendered").as_str()))),
    ];
    let names: Vec<Value> = calls.iter().map(|m| m["params"]["name"].clone()).collect();
    (found, json!({"methods": methods, "calls": names, "info_pids": info_pids, "task_messages": told}))
}

/// A fake Daz Studio (`cargo xtask fakeapp`, which is `xtask`).
fn start_fake(xtask: &Path, root: &Path) -> std::io::Result<Child> {
    Command::new(xtask)
        .args(["fakeapp", "--app", "daz", "--root"])
        .arg(root)
        .args(["--max-seconds", "900", "--render-seconds", RENDER_S])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
}

pub fn main(args: &[String]) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask codex-lease-check");
        return 2;
    }
    let prepared = (|| -> Result<_, String> {
        let exe = server_exe().ok_or("no ropeway.exe (ROPEWAY_EXE, else ../target/debug/ropeway.exe)")?;
        let (node, script) = codex()?;
        let xtask = std::env::current_exe().map_err(|e| format!("this program's path: {e}"))?;
        let base = TempDir::new("dbmcp-codex-lease-").map_err(|e| format!("temporary folder: {e}"))?;
        Ok((exe, node, script, xtask, base))
    })();
    let (exe, node, script, xtask, base) = match prepared {
        Ok(p) => p,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let (root, log, last) = (base.path().join("mailbox"), base.path().join("proxy.jsonl"), base.path().join("last.txt"));
    let _ = fs::create_dir_all(&root);
    let mut fakes: Vec<Child> = Vec::new();
    for _ in 0..2 {
        match start_fake(&xtask, &root) {
            Ok(f) => fakes.push(f),
            Err(e) => println!("starting a fake Daz Studio: {e}"),
        }
    }
    let mut pids: Vec<u32> = fakes.iter().map(Child::id).collect();
    pids.sort();
    let listen = |pids: &[u32]| pids.len() == 2 && pids.iter().all(|p| mailbox::is_listening(&root, "daz", i64::from(*p)));
    let deadline = Instant::now() + Duration::from_secs(30);
    while !listen(&pids) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(300));
    }
    let listening = listen(&pids);
    // TOML literal strings ('...'): a path is written as it is
    let proxy_args = [util::slashes(&xtask), "lease-proxy".into(), util::slashes(&exe), util::slashes(&log),
        "serve".into(), "--app".into(), "daz".into(), "--mailbox".into(), util::slashes(&root)];
    let toml_args = format!("[{}]", proxy_args[1..].iter().map(|a| format!("'{a}'")).collect::<Vec<_>>().join(","));
    let mut cmd = Command::new(&node);
    cmd.arg(&script)
        .args(["exec", "--skip-git-repo-check", "--ephemeral", "-C"])
        .arg(base.path())
        .args(["-s", "read-only", "-o"])
        .arg(&last)
        .args(["-c", &format!("mcp_servers.lease_daz.command='{}'", proxy_args[0])])
        .args(["-c", &format!("mcp_servers.lease_daz.args={toml_args}")])
        .args(["-c", "mcp_servers.lease_daz.default_tools_approval_mode=\"approve\""])
        .args(["-c", "mcp_servers.daz.enabled=false", "-c", "mcp_servers.blender.enabled=false", PROMPT]);
    let mut result = Map::new();
    result.insert("pids".into(), json!(pids));
    result.insert("listening".into(), json!(listening));
    match util::run_captured(&mut cmd, Duration::from_secs(600)) {
        Ok(out) => {
            let all = format!("{}{}", out.stdout, out.stderr);
            let tail: String = all.chars().rev().take(3000).collect::<Vec<_>>().into_iter().rev().collect();
            result.insert("codex_exit".into(), json!(out.code));
            result.insert("codex_tail".into(), json!(tail));
        }
        Err(e) => {
            result.insert("codex_exit".into(), json!(format!("not started: {e}")));
        }
    }
    let answer = fs::read_to_string(&last).ok().map(|a| a.trim().to_string());
    result.insert("answer".into(), json!(answer));
    for mut f in fakes {
        let _ = f.kill();
        let _ = f.wait();
    }
    let text = fs::read_to_string(&log).unwrap_or_default();
    let entries: Vec<Value> = text.lines().filter_map(|l| serde_json::from_str(l).ok()).collect();
    let (found, details) = checks(&entries, &pids, listening, answer.as_deref());
    for (k, v) in details.as_object().into_iter().flatten() {
        result.insert(k.clone(), v.clone());
    }
    result.insert("checks".into(), Value::Object(found.iter().map(|(k, v)| (k.to_string(), json!(v))).collect()));
    let out = util::root().join("work").join(format!("codex-lease-{}", win::local_compact()));
    let saved = fs::create_dir_all(&out)
        .and_then(|()| if log.is_file() { fs::copy(&log, out.join("proxy.jsonl")).map(|_| ()) } else { Ok(()) })
        .and_then(|()| fs::write(out.join("result.json"), crate::text::pretty(&Value::Object(result.clone()))));
    if let Err(e) = saved {
        println!("record {}: {e}", out.display());
    }
    for (name, ok) in &found {
        println!("{}{name}", if *ok { "ok   " } else { "FAIL " });
    }
    println!("methods: {}", result["methods"]);
    println!("record: {}", out.display());
    if found.iter().all(|(_, ok)| *ok) { 0 } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn entry(dir: &str, message: Value) -> Value {
        json!({"t": 0, "dir": dir, "line": format!("{message}\n")})
    }

    /// A good run passes every check; one without the lease on a call, or with another pid's info, does not.
    #[test]
    fn the_log_decides_the_checks() {
        let lease = json!({"jsonrpc": "2.0", "id": 2, "method": "codex/connection/open", "params": {"leaseId": "L1"}});
        let call = |id: u32, name: &str, lease: &str| json!({"jsonrpc": "2.0", "id": id, "method": "tools/call",
            "params": {"name": name, "arguments": {}, "_meta": {"codex/leaseId": lease, "capabilities": {TASKS: {}}}}});
        let task = |id: u32, more: Value| {
            let mut result = json!({"taskId": "T1"});
            result.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
            json!({"jsonrpc": "2.0", "id": id, "result": result})
        };
        let working = |id: u32, s: u32| task(id, json!({"status": "working", "statusMessage": format!("{s} s")}));
        let info = |id: u32, pid: u32| json!({"jsonrpc": "2.0", "id": id, "result": {"content": [{"type": "text",
            "text": json!({"app": "DAZ Studio", "pid": pid}).to_string()}]}});
        let discover = json!({"jsonrpc": "2.0", "id": 1, "result": {"capabilities":
            {"extensions": {"codex/connection-lease": {}}}}});
        let good = vec![entry(">", json!({"jsonrpc": "2.0", "id": 1, "method": "server/discover"})),
            entry("<", discover.clone()), entry(">", lease.clone()),
            entry(">", call(3, "list_instances", "L1")),
            entry(">", call(4, "get_app_info", "L1")), entry("<", info(4, 100)),
            entry(">", call(5, "render_image", "L1")),
            entry("<", task(5, json!({"resultType": "task", "status": "working", "statusMessage": "50 s"}))),
            entry("<", working(6, 50)), entry("<", working(7, 60)), entry("<", working(8, 70)),
            entry("<", task(9, json!({"status": "completed", "result": {"content": [{"type": "text", "text": "rendered"}]}}))),
            json!({"t": 0, "dir": "eof", "line": ""})];
        let (found, details) = checks(&good, &[100, 200], true, Some("100 rendered"));
        assert!(found.iter().all(|(_, ok)| *ok), "{found:?}");
        assert_eq!(details["calls"], json!(["list_instances", "get_app_info", "render_image"]));
        let mut no_lease = good.clone();
        no_lease[3] = entry(">", call(3, "list_instances", ""));
        assert!(!checks(&no_lease, &[100, 200], true, Some("100 rendered")).0[3].1);
        let mut other = good.clone();
        other[5] = entry("<", info(4, 200));
        let (found, _) = checks(&other, &[100, 200], true, Some("200 rendered"));
        assert!(!found[4].1 && !found[8].1);
        let mut a_job = good.clone(); // the model waits for the job itself, as with a client without tasks
        a_job.insert(8, entry(">", call(10, "wait_for_job", "L1"))); // beside the task: all else is as in a good run
        let (found, _) = checks(&a_job, &[100, 200], true, Some("100 rendered"));
        let failed: Vec<&str> = found.iter().filter(|(_, ok)| !ok).map(|(name, _)| *name).collect();
        assert_eq!(failed, ["the long render becomes a task and Codex reads its result, without wait_for_job"]);
        let mut every_second = good;
        every_second[10] = entry("<", working(7, 52));
        assert!(!checks(&every_second, &[100, 200], true, Some("100 rendered")).0[7].1);
    }
}
