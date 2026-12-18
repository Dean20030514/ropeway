// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
//! [--then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] [--repo-scripts]
//! [--scripts-folder <folder>] [--bridge-scripts <folder>] [--keep]`: run one DAZ Script in an isolated Daz Studio 6
//! instance (Mc<Name>) with the DazBlenderMCP plugin listening on a scratch mailbox, optionally check it from outside
//! while it runs, and clean up after it. The driver is the DazBlender root's `crates/daz-run`, shared with Ferry's
//! (root plan item 57; it replaced tools/daz_run.ps1 in plan item 36); this is what is this side's, adapted from
//! Ferry's (DazBlenderBridge's) `cargo xtask daz-run` (same author, GPL-3.0-or-later).
//!
//! --then-check `<item>` runs `<this program> accept daz-check <item> <run folder>` (plan item 37: the Rust checks
//! replacing tests/daz/check_*.py). leftAfterCleanup lists only this run's instance (Mc<Name>).
//!
//! The DazBlenderMCP plugin (the installed dsp_DazBlenderMCP.dll) listens on <run folder>\dbmcp-mailbox
//! (DBMCP_MAILBOX), never the user's mailbox; --no-listen sets DBMCP_LISTEN=0 instead (protocol/SPEC.md D1).
//! --repo-scripts sets DBMCP_SCRIPTS to daz\plugin\scripts, so the repository's tool script runs instead of the DLL's
//! built-in copy; --scripts-folder sets it to that folder instead (a check that swaps the script between calls:
//! `cargo xtask accept daz 24`). The DazBlenderBridge plugin gets a scratch DBB_MAILBOX and a missing DBB_SCRIPTS, so
//! it stays silent; --bridge-scripts sets DBB_SCRIPTS to that folder instead (DazBlenderBridge's Daz scripts, for
//! export_to_blender). The check gets the same variables.

use crate::util;
use daz_run::{Cleanup, Extra, Kind, Run, Side};
use serde_json::{Map, Value, json};
use std::ffi::OsString;

const SIDE: Side = Side {
    prefix: "Mc",
    then_timeout: 300,
    check: Some(&["accept", "daz-check"]),
    prompts: true,
    cleanup: Cleanup::Instance,
    extras: &[
        Extra { name: "--no-listen", kind: Kind::Flag },
        Extra { name: "--repo-scripts", kind: Kind::Flag },
        Extra { name: "--scripts-folder", kind: Kind::Path },
        Extra { name: "--bridge-scripts", kind: Kind::Folder },
    ],
    copies: &[],
    environment,
    usage: "usage: cargo xtask daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] \
            [--then <check.py> | --then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] \
            [--repo-scripts] [--scripts-folder <folder>] [--bridge-scripts <folder>] [--keep]",
};

pub fn main(args: &[String]) -> u8 {
    daz_run::main(&SIDE, &util::root(), args)
}

/// The environment Daz and the check get: (variables to set, variables to remove); notes go into `summary`.
fn environment(run: &Run, summary: &mut Map<String, Value>) -> (Vec<(String, OsString)>, Vec<String>) {
    let (mut set, mut unset): (Vec<(String, OsString)>, Vec<String>) = (Vec::new(), Vec::new());
    let no_listen = run.extras.flag("--no-listen");
    // this repository's plugin: a scratch mailbox of this run, never the user's (%USERPROFILE%\.dazblendermcp\mailbox)
    let mailbox = run.run_dir.join("dbmcp-mailbox");
    set.push(("DBMCP_MAILBOX".into(), mailbox.clone().into()));
    if no_listen {
        set.push(("DBMCP_LISTEN".into(), "0".into()));
    } else {
        unset.push("DBMCP_LISTEN".into());
    }
    let scripts = run.extras.path("--scripts-folder").map(|p| p.to_path_buf())
        .or_else(|| run.extras.flag("--repo-scripts").then(|| run.root.join(r"daz\plugin\scripts")));
    match &scripts {
        Some(s) => set.push(("DBMCP_SCRIPTS".into(), s.into())),
        None => unset.push("DBMCP_SCRIPTS".into()),
    }
    // the sibling DazBlenderBridge's plugin (installed): off the user's one-click-send mailbox, and silent unless
    // --bridge-scripts gives it its scripts
    let bridge = run.extras.path("--bridge-scripts").map_or_else(|| run.run_dir.join("no-dbb-scripts"), |p| p.to_path_buf());
    set.push(("DBB_MAILBOX".into(), run.run_dir.join("dbb-mailbox").into()));
    set.push(("DBB_SCRIPTS".into(), bridge.clone().into()));
    summary.insert("dbbScripts".into(), json!(bridge.to_string_lossy()));
    summary.insert("dbmcpMailbox".into(), json!(mailbox.to_string_lossy()));
    summary.insert("dbmcpListen".into(), json!(if no_listen { "0" } else { "unset" }));
    summary.insert("dbmcpScripts".into(), scripts.map_or(json!("built in"), |s| json!(s.to_string_lossy())));
    (set, unset)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::{Path, PathBuf};

    fn options(args: &[&str]) -> daz_run::Options {
        let mut args: Vec<String> = args.iter().map(|s| s.to_string()).collect();
        let o = daz_run::take_options(&SIDE, &mut args).unwrap();
        assert!(args.is_empty(), "not this side's: {args:?}");
        o
    }

    #[test]
    fn the_environment_follows_the_options() {
        let (run_dir, root) = (Path::new(r"C:\run"), Path::new(r"C:\repo"));
        let job = json!({});
        let env = |o: &daz_run::Options, s: &mut Map<String, Value>| {
            environment(&Run { job: &job, extras: &o.extras, run_dir, root }, s)
        };
        let get = |set: &[(String, OsString)], k: &str| set.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
        let mut s = Map::new();
        let (set, unset) = env(&options(&[]), &mut s);
        assert_eq!(get(&set, "DBMCP_MAILBOX"), Some(run_dir.join("dbmcp-mailbox").into()));
        assert_eq!(get(&set, "DBB_MAILBOX"), Some(run_dir.join("dbb-mailbox").into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(run_dir.join("no-dbb-scripts").into()));
        assert_eq!(unset, ["DBMCP_LISTEN", "DBMCP_SCRIPTS"]);
        assert_eq!((&s["dbmcpListen"], &s["dbmcpScripts"]), (&json!("unset"), &json!("built in")));
        let o = options(&["--no-listen", "--repo-scripts", "--bridge-scripts", r"C:\bridge\scripts"]);
        let (set, unset) = env(&o, &mut s);
        assert_eq!(get(&set, "DBMCP_LISTEN"), Some("0".into()));
        assert_eq!(get(&set, "DBMCP_SCRIPTS"), Some(r"C:\repo\daz\plugin\scripts".into()));
        assert_eq!(get(&set, "DBB_SCRIPTS"), Some(r"C:\bridge\scripts".into()));
        assert!(unset.is_empty());
        assert_eq!(s["dbmcpScripts"], r"C:\repo\daz\plugin\scripts");
        let o = options(&["--repo-scripts", "--scripts-folder", r"C:\swap"]);
        let (set, _) = env(&o, &mut s);
        assert_eq!(get(&set, "DBMCP_SCRIPTS"), Some(r"C:\swap".into()), "--scripts-folder wins over --repo-scripts");
    }

    /// Every option the acceptance drivers (accept/daz*.rs) pass is this side's.
    #[test]
    fn the_drivers_options_are_this_sides() {
        let o = options(&["--instance", "Item2Modal", "--then-check", "2", "--then-timeout", "420", "--then-at-start",
            "--prompts", "--no-listen", "--repo-scripts", "--scripts-folder", r"C:\s", "--bridge-scripts", r"C:\b s",
            "--keep", "--timeout", "600"]);
        assert_eq!((o.then_check.as_deref(), o.then_timeout, o.timeout), (Some("2"), 420, 600));
        assert_eq!(o.extras.path("--scripts-folder"), Some(PathBuf::from(r"C:\s").as_path()));
        assert_eq!(options(&[]).then_timeout, 300);
    }
}
