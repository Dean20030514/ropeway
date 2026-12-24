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
//! Daz starts with ROPEWAY_MAILBOX and its two old names set to the job's "mailbox" or <run folder>\mailbox, never the
//! user's. The Ropeway plugin listens there only for a job with "plugin": true (ROPEWAY_SCRIPTS is then the
//! repository's Daz scripts) or "scripts": "content" (ROPEWAY_SCRIPTS is not set: it looks in the content directories,
//! as for a user); for every other job ROPEWAY_LISTEN is 0 and ROPEWAY_SCRIPTS names a missing folder. Each variable is
//! set under its old name too.

use crate::util;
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
    job_environment(run.job, run.run_dir, summary)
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

/// The environment Daz and the --then check get, from the job; notes go into `summary`.
fn job_environment(job: &Value, run_dir: &Path, summary: &mut Map<String, Value>)
    -> (Vec<(String, OsString)>, Vec<String>) {
    let mut set: Vec<(String, OsString)> = Vec::new();
    let mut unset: Vec<String> = Vec::new();
    // A test Daz never listens on, or takes requests from, the user's mailbox: the plugin and dbb_link.js get the job's
    // "mailbox" when it names one, else <run folder>\mailbox.
    let mailbox: OsString = match job.get("mailbox") {
        Some(Value::String(m)) if !m.is_empty() => m.into(),
        _ => run_dir.join("mailbox").into(),
    };
    summary.insert("mailbox".into(), json!(mailbox.to_string_lossy()));
    set.extend(util::mailbox_env(Path::new(&mailbox)));
    // Where the plugin (when installed) and its menu items find the scripts: the repository's for a job with "plugin":
    // true, else a folder that does not exist. A job with "scripts": "content" leaves the variables unset: they then
    // look in the content directories, as for a user (plan item 11). In every other job the plugin does not listen, so
    // the job's own steps take every request.
    let content = job.get("scripts").and_then(Value::as_str) == Some("content");
    let plugin = truthy(job.get("plugin"));
    if content {
        unset.extend(util::SCRIPTS.map(String::from));
        summary.insert("pluginScripts".into(), json!("content directories"));
    } else {
        let scripts = if plugin { util::daz_scripts() } else { run_dir.join("no-plugin") };
        summary.insert("pluginScripts".into(), json!(scripts.to_string_lossy()));
        set.extend(util::SCRIPTS.map(|name| (name.to_string(), scripts.clone().into())));
    }
    if content || plugin {
        unset.extend(util::LISTEN.map(String::from));
    } else {
        set.extend(util::LISTEN.map(|name| (name.to_string(), "0".into())));
    }
    (set, unset)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_job_decides_mailbox_and_scripts() {
        let run = Path::new("R");
        let get = |set: &[(String, OsString)], k: &str| set.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
        let mut s = Map::new();
        let (set, unset) = job_environment(&json!({}), run, &mut s);
        let mailboxes = |set: &[(String, OsString)]| {
            ["ROPEWAY_MAILBOX", "DBMCP_MAILBOX", "DBB_MAILBOX"].map(|name| get(set, name).unwrap_or_default())
        };
        assert_eq!(mailboxes(&set), ["mailbox"; 3].map(|m| OsString::from(run.join(m))));
        for name in ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS"] {
            assert_eq!(get(&set, name), Some(run.join("no-plugin").into()), "{name}");
        }
        for name in ["ROPEWAY_LISTEN", "DBMCP_LISTEN"] {
            assert_eq!(get(&set, name), Some("0".into()), "{name}");
        }
        assert!(unset.is_empty());
        // a job with the plugin: it listens (a value inherited from the caller's environment must not stop it)
        let (set, unset) = job_environment(&json!({"plugin": true, "mailbox": "C:/m"}), run, &mut s);
        assert_eq!(mailboxes(&set), ["C:/m"; 3].map(OsString::from));
        for name in ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS"] {
            let scripts = get(&set, name).unwrap();
            assert!(Path::new(&scripts).join("Load from Blender.dsa").is_file(), "{name}: {scripts:?}");
        }
        assert_eq!((get(&set, "ROPEWAY_LISTEN"), get(&set, "DBMCP_LISTEN")), (None, None));
        assert_eq!(unset, ["ROPEWAY_LISTEN", "DBMCP_LISTEN"]);
        let (set, unset) = job_environment(&json!({"scripts": "content", "mailbox": ""}), run, &mut s);
        assert_eq!((get(&set, "ROPEWAY_SCRIPTS"), get(&set, "DBB_SCRIPTS")), (None, None));
        assert_eq!(unset, ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS", "ROPEWAY_LISTEN", "DBMCP_LISTEN"]);
        assert_eq!(mailboxes(&set), ["mailbox"; 3].map(|m| OsString::from(run.join(m))));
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
