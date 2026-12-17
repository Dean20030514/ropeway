// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the Daz drivers and their checks share (plan item 37: from tests/daz/accept_item2.py and the Check of
//! tests/daz/check_item2.py). A driver runs this program's `daz-run` with `--then-check <item>`, so the check runs as
//! `accept daz-check <item> <run folder>` outside the Claude app's MSIX package while Daz Studio is open, and then
//! checks what the run left behind. A check reads job.json, daz.pid and what the scene script wrote, calls the tools
//! through this repository's MCP server on the run's mailbox and writes check.json
//! (`{"mode", "ok", "checks", "record"}`) for its driver.

use crate::live::client::Client;
use crate::live::{Record, read_json, truthy};
use crate::{catalog, sha256, util};
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Instant;

pub const INSTALLED: &str = r"C:\Program Files\DAZ 3D\DAZStudio6\plugins\dsp_DazBlenderMCP.dll";
/// What the checks send through the mailbox themselves (rules M10, M13, M15, D1).
pub fn sender() -> Value {
    json!({"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "check"})
}

pub fn built() -> PathBuf {
    util::root().join("build").join("daz-plugin").join("Release").join("dsp_DazBlenderMCP.dll")
}

/// The SHA-256 of the built plugin when the installed one is that build; else the exit code 2, said (installing it
/// needs the user's approval in chat and their UAC click: AGENTS.md).
pub fn plugin_is_this_build() -> Result<String, u8> {
    let built = built();
    if !built.is_file() {
        println!("build the plugin first: cargo xtask build-daz-plugin");
        return Err(2);
    }
    let digest = sha256::file(&built).map_err(|e| {
        println!("{}: {e}", built.display());
        2u8
    })?;
    if sha256::file(Path::new(INSTALLED)).ok().as_deref() != Some(digest.as_str()) {
        println!("{INSTALLED} is not this build: install it first (needs the user's approval and UAC)");
        return Err(2);
    }
    Ok(digest)
}

/// The tools the plugin lists in its presence (rule D1): the Daz tools the app runs.
pub fn app_tools() -> Vec<Value> {
    let mut names: Vec<String> = catalog::tools("daz")
        .iter()
        .filter(|t| t["_runs"] == "app")
        .filter_map(|t| t["name"].as_str().map(str::to_string))
        .collect();
    names.sort();
    names.into_iter().map(Value::String).collect()
}

/// One `daz-run` of this program, started directly (not through cargo: a rebuild while it runs would fail), with
/// the run folder it named.
pub struct DazRun {
    pub exit: i32,
    pub stdout: String,
    pub stderr: String,
    pub seconds: f64,
    pub run: Option<PathBuf>,
}

impl DazRun {
    /// The end of its output, for a run that gave no run folder.
    pub fn output(&self) -> String {
        format!("{}{}", crate::live::tail(&self.stdout, 3000), crate::live::tail(&self.stderr, 1000))
    }
}

pub fn daz_run(args: &[String]) -> DazRun {
    println!("> cargo xtask daz-run {}", args.join(" "));
    let started = Instant::now();
    let exe = std::env::current_exe().expect("this program's path");
    let out = Command::new(exe).arg("daz-run").args(args).current_dir(util::root()).output();
    let seconds = (started.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    match out {
        Ok(o) => {
            let stdout = String::from_utf8_lossy(&o.stdout).into_owned();
            let run = stdout.lines().find_map(|l| l.strip_prefix("run folder: ")).map(|p| PathBuf::from(p.trim()));
            DazRun { exit: o.status.code().unwrap_or(-1), stdout, stderr: String::from_utf8_lossy(&o.stderr).into(), seconds, run }
        }
        Err(e) => DazRun { exit: -1, stdout: String::new(), stderr: format!("starting daz-run: {e}"), seconds, run: None },
    }
}

/// A JSON file a run wrote, a byte order mark allowed; None when it is missing or not JSON.
pub fn run_json(path: &Path) -> Option<Value> {
    let text = fs::read_to_string(path).ok()?;
    serde_json::from_str(text.trim_start_matches('\u{feff}')).ok()
}

/// The checks of one Daz run that share what tests/daz/check_item2.py's Check had: the run, its job, Daz's process
/// id, the run's mailbox and the MCP client.
pub struct DazCheck {
    pub run: PathBuf,
    pub record: Record,
    pub data: Map<String, Value>,
    pub job: Value,
    pub pid: i64,
    pub root: PathBuf,
    pub client: Option<Client>,
}

impl DazCheck {
    pub fn new(run: &Path) -> DazCheck {
        let job = read_json(&run.join("job.json")).expect("job.json");
        let pid = fs::read_to_string(run.join("daz.pid")).expect("daz.pid").trim().parse().expect("daz.pid");
        DazCheck { run: run.to_path_buf(), record: Record::default(), data: Map::new(), job, pid,
            root: run.join("dbmcp-mailbox"), client: None }
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.record.check(name, ok, detail)
    }

    pub fn presence_path(&self) -> PathBuf {
        self.root.join("presence").join(format!("daz-{}.json", self.pid))
    }

    pub fn presence(&self) -> Option<Value> {
        read_json(&self.presence_path())
    }

    /// The presence when Daz Studio is not busy.
    pub fn idle(&self) -> Option<Value> {
        self.presence().filter(|p| !truthy(&p["busy"]))
    }

    /// Files left in the mailbox's inbox, replies and results (rule M7).
    pub fn leftovers(&self) -> Vec<Value> {
        let mut found = Vec::new();
        for sub in ["inbox", "replies", "results"] {
            if let Ok((files, _)) = util::walk(&self.root.join(sub)) {
                found.extend(files.into_iter().map(|f| Value::String(format!("{sub}\\{}", f.replace('/', "\\")))));
            }
        }
        found
    }

    pub fn truth(&self) -> Value {
        read_json(&self.run.join("truth.json")).expect("truth.json")
    }

    pub fn start_client(&mut self) {
        self.client = Some(Client::new(&self.root, &self.run.join("server-stderr.txt"), "daz", "live-check"));
    }

    pub fn client(&self) -> &Client {
        self.client.as_ref().expect("start_client first")
    }

    /// (result, seconds) of one tool call, at most 90 s.
    pub fn tool(&self, name: &str, arguments: Value) -> (Value, f64) {
        self.client().tool(name, arguments)
    }

    pub fn tool_with(&self, name: &str, arguments: Value, timeout_s: f64) -> (Value, f64) {
        self.client().tool_with(name, arguments, timeout_s, None)
    }

    /// Closes the client and writes check.json; the exit code: 0 when every check passed.
    pub fn finish(self, mode: &str) -> u8 {
        if let Some(c) = &self.client {
            c.close();
        }
        let ok = !self.record.results.is_empty() && self.record.failed() == 0;
        crate::live::write_json(&self.run.join("check.json"),
            &json!({"mode": mode, "ok": ok, "checks": self.record.results, "record": self.data}));
        if ok { 0 } else { 1 }
    }
}
