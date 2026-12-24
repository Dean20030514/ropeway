// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
//! [--then-check <check>] [--then-timeout 120] [--then-at-start] [--keep]`: run one DAZ Script in an isolated Daz Studio 6
//! instance (Bx<Name>) and clean up after it. The driver is the DazBlender root's `crates/daz-run`, shared with
//! DazBlenderMCP's (root plan item 57); this is what is this side's.
//!
//! --then-check `<check>` runs `<this program> accept daz-check <check> <run folder>` (root plan item 68.3).
//!
//! The run folder also gets tests\daz\harness.js (the jobs' shared helpers, loaded with require()). The check
//! gets 120 s unless --then-timeout says otherwise. leftAfterCleanup lists every Bx* instance folder or key still
//! there, any run's: one fails the run.
//!
//! Daz starts with DBB_MAILBOX set to the job's "mailbox" or <run folder>\mailbox, never the shared one, and
//! DBB_SCRIPTS so that the DazBlenderBridge plugin listens only for a job with "plugin": true (unset for a job with
//! "scripts": "content": the plugin then looks in the content directories); and with DBMCP_MAILBOX
//! (<run folder>\dbmcp-mailbox) and DBMCP_LISTEN=0, so the sibling DazBlenderMCP plugin stays off.

use daz_run::{Cleanup, Run, Side};
use serde_json::{Map, Value, json};
use std::ffi::OsString;
use std::path::Path;

pub const SIDE: Side = Side {
    prefix: "Bx",
    then_timeout: 120,
    check: Some(&["accept", "daz-check"]),
    // `accept quick-dialog` needs -noPrompt (a dialog then makes Daz quit), and a run here
    // must never put up the Improvement Program consent prompt, the user's own choice
    prompts: false,
    cleanup: Cleanup::Prefix,
    extras: &[],
    copies: &[(r"tests\daz\harness.js", "harness.js")],
    environment,
    usage: "usage: cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] \
            [--then <check.py> | --then-check <check>] [--then-timeout 120] [--then-at-start] [--keep]",
};

fn environment(run: &Run, summary: &mut Map<String, Value>) -> (Vec<(String, OsString)>, Vec<String>) {
    job_environment(run.job, run.run_dir, run.root, summary)
}

/// A JSON value's truth as PowerShell's `if ($x)` reads it.
fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64() != Some(0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(_)) => true,
    }
}

/// The environment Daz and the --then check get (DBB_* and DBMCP_*), from the job; notes go into `summary`.
pub fn job_environment(job: &Value, run_dir: &Path, repo: &Path, summary: &mut Map<String, Value>)
    -> (Vec<(String, OsString)>, Vec<String>) {
    let mut set: Vec<(String, OsString)> = Vec::new();
    let mut unset: Vec<String> = Vec::new();
    // The DazBlenderBridge plugin and dbb_link.js use DBB_MAILBOX: a test Daz never listens on, or takes requests
    // from, the user's shared mailbox. The job's "mailbox" when it names one, else <run folder>\mailbox.
    let mailbox: OsString = match job.get("mailbox") {
        Some(Value::String(m)) if !m.is_empty() => m.into(),
        _ => run_dir.join("mailbox").into(),
    };
    summary.insert("mailbox".into(), json!(mailbox.to_string_lossy()));
    set.push(("DBB_MAILBOX".into(), mailbox));
    // The plugin (when installed) listens only while it finds Load from Blender.dsa, and DBB_SCRIPTS overrides where
    // it looks: the repository's scripts for a job with "plugin": true, else a folder that does not exist, so it stays
    // silent and the job's own steps take every request. A job with "scripts": "content" leaves DBB_SCRIPTS unset: the
    // plugin and its menu items then look in the content directories, as for a user (plan item 11).
    if job.get("scripts").and_then(Value::as_str) == Some("content") {
        unset.push("DBB_SCRIPTS".into());
        summary.insert("pluginScripts".into(), json!("content directories"));
    } else {
        let scripts = if truthy(job.get("plugin")) {
            repo.join("daz").join("Scripts").join("DazBlenderBridge")
        } else {
            run_dir.join("no-plugin")
        };
        summary.insert("pluginScripts".into(), json!(scripts.to_string_lossy()));
        set.push(("DBB_SCRIPTS".into(), scripts.into()));
    }
    // The sibling DazBlenderMCP's plugin (dsp_DazBlenderMCP.dll, when installed) honours these two: a scratch mailbox
    // of this run instead of the user's (%USERPROFILE%\.dazblendermcp\mailbox), and no listening at all (no presence,
    // no claims, no listener), so a test instance here never answers the user's MCP calls.
    let dbmcp = run_dir.join("dbmcp-mailbox");
    summary.insert("dbmcpMailbox".into(), json!(dbmcp.to_string_lossy()));
    set.push(("DBMCP_MAILBOX".into(), dbmcp.into()));
    set.push(("DBMCP_LISTEN".into(), "0".into()));
    (set, unset)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_job_decides_mailbox_and_scripts() {
        let (run, repo) = (Path::new("R"), Path::new("Repo"));
        let get = |set: &[(String, OsString)], k: &str| set.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
        let mut s = Map::new();
        let (set, unset) = job_environment(&json!({}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run.join("mailbox").into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(run.join("no-plugin").into()));
        assert_eq!(get(&set, "DBMCP_LISTEN"), Some("0".into()));
        assert!(unset.is_empty());
        let (set, _) = job_environment(&json!({"plugin": true, "mailbox": "C:/m"}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some("C:/m".into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(repo.join("daz").join("Scripts").join("DazBlenderBridge").into()));
        let (set, unset) = job_environment(&json!({"scripts": "content", "mailbox": ""}), run, repo, &mut s);
        assert_eq!(get(&set, "DBB_SCRIPTS"), None);
        assert_eq!(unset, ["DBB_SCRIPTS"]);
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run.join("mailbox").into()));
        assert_eq!(s["pluginScripts"], "content directories");
    }

    /// This side has no options of its own and no prompts: those are unknown arguments here.
    #[test]
    fn only_this_sides_options_are_taken() {
        let mut args: Vec<String> =
            ["--then-timeout", "60", "--then-check", "load-g9", "--prompts", "--no-listen"].map(String::from).to_vec();
        let o = daz_run::take_options(&SIDE, &mut args).unwrap();
        assert_eq!(o.then_timeout, 60);
        assert!(!o.prompts);
        assert_eq!(o.then_check.as_deref(), Some("load-g9"));
        assert_eq!(args, ["--prompts", "--no-listen"]);
        assert_eq!(daz_run::take_options(&SIDE, &mut Vec::new()).unwrap().then_timeout, 120);
    }
}
