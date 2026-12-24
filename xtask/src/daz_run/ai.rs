// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run ai --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
//! [--then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] [--repo-scripts]
//! [--scripts-folder <folder>] [--transfer-scripts <folder>] [--keep]`: run one DAZ Script in an isolated Daz Studio 6
//! instance (Mc<Name>) with the Ropeway plugin listening on a scratch mailbox, optionally check it from outside
//! while it runs, and clean up after it.
//!
//! --then-check `<item>` runs `<this program> accept daz-check <item> <run folder>` (plan item 37: the Rust checks
//! replacing tests/daz/check_*.py). leftAfterCleanup lists only this run's instance (Mc<Name>).
//!
//! The plugin (the installed dsp_Ropeway.dll) listens on <run folder>\dazblender-mailbox (ROPEWAY_MAILBOX and its two
//! old names), never the user's mailbox; --no-listen sets ROPEWAY_LISTEN=0 besides (spec/SERVER.md D1).
//! --repo-scripts sets ROPEWAY_TOOL_SCRIPTS to daz\plugin\scripts, so the repository's tool script runs instead of the
//! DLL's built-in copy; --scripts-folder sets it to that folder instead (a check that swaps the script between calls:
//! `cargo xtask accept daz 24`). ROPEWAY_SCRIPTS names a missing folder, so the plugin takes no packages;
//! --transfer-scripts sets it to that folder instead (the transfer's Daz scripts, for export_to_blender). Each variable
//! is set under its old name too, and the check gets the same ones.

use crate::{daz_plugin, util};
use daz_run::{Cleanup, Extra, Run, RunKind, Takes};
use serde_json::{Map, Value, json};
use std::ffi::OsString;

pub const KIND: RunKind = RunKind {
    name: "ai",
    prefix: "Mc",
    then_timeout: 300,
    check: Some(&["accept", "daz-check"]),
    prompts: true,
    cleanup: Cleanup::Instance,
    extras: &[
        Extra { name: "--no-listen", takes: Takes::Flag },
        Extra { name: "--repo-scripts", takes: Takes::Flag },
        Extra { name: "--scripts-folder", takes: Takes::Path },
        Extra { name: "--transfer-scripts", takes: Takes::Folder },
    ],
    copies: &[],
    environment,
    usage: "usage: cargo xtask daz-run ai --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] \
            [--then <check.py> | --then-check <item>] [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] \
            [--repo-scripts] [--scripts-folder <folder>] [--transfer-scripts <folder>] [--keep]",
};

/// The environment Daz and the check get: (variables to set, variables to remove); notes go into `summary`.
fn environment(run: &Run, summary: &mut Map<String, Value>) -> (Vec<(String, OsString)>, Vec<String>) {
    let (mut set, mut unset): (Vec<(String, OsString)>, Vec<String>) = (Vec::new(), Vec::new());
    let no_listen = run.extras.flag("--no-listen");
    // a scratch mailbox of this run, never the user's (%USERPROFILE%\.ropeway\mailbox)
    let mailbox = run.run_dir.join("dazblender-mailbox");
    set.extend(util::mailbox_env(&mailbox));
    for name in util::LISTEN.map(String::from) {
        if no_listen {
            set.push((name, "0".into()));
        } else {
            unset.push(name);
        }
    }
    let scripts = run.extras.path("--scripts-folder").map(|p| p.to_path_buf())
        .or_else(|| run.extras.flag("--repo-scripts").then(|| daz_plugin::source().join("scripts")));
    for name in util::TOOL_SCRIPTS.map(String::from) {
        match &scripts {
            Some(s) => set.push((name, s.into())),
            None => unset.push(name),
        }
    }
    // the transfer's scripts: none, so no packages, unless --transfer-scripts gives them
    let transfer = run.extras.path("--transfer-scripts").map_or_else(|| run.run_dir.join("no-dbb-scripts"), |p| p.to_path_buf());
    set.extend(util::SCRIPTS.map(|name| (name.to_string(), transfer.clone().into())));
    summary.insert("dbbScripts".into(), json!(transfer.to_string_lossy()));
    summary.insert("mailbox".into(), json!(mailbox.to_string_lossy()));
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
        let o = daz_run::take_options(&KIND, &mut args).unwrap();
        assert!(args.is_empty(), "not this kind's: {args:?}");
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
        for name in ["ROPEWAY_MAILBOX", "DBMCP_MAILBOX", "DBB_MAILBOX"] {
            assert_eq!(get(&set, name), Some(run_dir.join("dazblender-mailbox").into()), "{name}");
        }
        for name in ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS"] {
            assert_eq!(get(&set, name), Some(run_dir.join("no-dbb-scripts").into()), "{name}");
        }
        assert_eq!(unset, ["ROPEWAY_LISTEN", "DBMCP_LISTEN", "ROPEWAY_TOOL_SCRIPTS", "DBMCP_SCRIPTS"]);
        assert_eq!((&s["dbmcpListen"], &s["dbmcpScripts"]), (&json!("unset"), &json!("built in")));
        let o = options(&["--no-listen", "--repo-scripts", "--transfer-scripts", r"C:\other\scripts"]);
        let (set, unset) = env(&o, &mut s);
        assert_eq!(get(&set, "ROPEWAY_LISTEN"), Some("0".into()));
        assert_eq!(get(&set, "DBMCP_LISTEN"), Some("0".into()));
        let repo_scripts = util::root().join(r"daz\plugin\scripts");
        assert!(repo_scripts.join("dbmcp_tools.dsa").is_file());
        for name in ["ROPEWAY_TOOL_SCRIPTS", "DBMCP_SCRIPTS"] {
            assert_eq!(get(&set, name), Some(repo_scripts.clone().into()), "{name}");
        }
        for name in ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS"] {
            assert_eq!(get(&set, name), Some(r"C:\other\scripts".into()), "{name}");
        }
        assert!(unset.is_empty());
        assert_eq!(s["dbmcpScripts"], json!(repo_scripts.to_string_lossy()));
        let o = options(&["--repo-scripts", "--scripts-folder", r"C:\swap"]);
        let (set, _) = env(&o, &mut s);
        for name in ["ROPEWAY_TOOL_SCRIPTS", "DBMCP_SCRIPTS"] {
            assert_eq!(get(&set, name), Some(r"C:\swap".into()), "{name}: --scripts-folder wins over --repo-scripts");
        }
    }

    /// Every option the acceptance drivers (accept/daz*.rs) pass is this kind's.
    #[test]
    fn the_drivers_options_are_this_kinds() {
        let o = options(&["--instance", "Item2Modal", "--then-check", "2", "--then-timeout", "420", "--then-at-start",
            "--prompts", "--no-listen", "--repo-scripts", "--scripts-folder", r"C:\s", "--transfer-scripts", r"C:\b s",
            "--keep", "--timeout", "600"]);
        assert_eq!((o.then_check.as_deref(), o.then_timeout, o.timeout), (Some("2"), 420, 600));
        assert_eq!(o.extras.path("--scripts-folder"), Some(PathBuf::from(r"C:\s").as_path()));
        assert_eq!(options(&[]).then_timeout, 300);
    }
}
