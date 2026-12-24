// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept quick-dialog` (plan item 12.1, negative control), live: the one-click Send to Blender still shows its report
//! or its dialog when it should. Two isolated Daz runs, one after the other. (was tests/quick_send_dialog.py)
//!
//! `accept link --quick` proves the quiet way shows nothing: under -noPrompt a dialog window makes Daz quit and a
//! message box is logged as "MessageBox::<kind> :: Send to Blender : <text>" (answered at once, the script goes on), so
//! a finished run whose log has no such line showed neither. This shows both detectors fire: each case runs
//! tests/daz/quick_send_dialog.dsa (Send to Blender.dsa with {quick: true}) through daz-run:
//!   - "nobody": settings saved, nobody listens on the mailbox: the package is written, the report message box is
//!     logged, no quiet status line, the script runs to the end (daz-run exit 0);
//!   - "unsaved": no settings saved yet: the options dialog opens, Daz quits by itself ("displayed while -noPrompt is
//!     used"), no result.json, no done.json, nothing exported (daz-run exit 1).
//!
//! Per case also: before.json written, the instance was removed and the real profile is unchanged (or restored).
//! Exit code 0 = both cases behaved so; 1 = not; 2 = a Daz is already open.

use super::{Checks, DAZ_IS_OPEN, Log, daz_run, first3, usage};
use crate::accept::daz::run_json;
use crate::live::truthy;
use crate::util;
use serde_json::{Value, json};
use std::fs;
use std::path::Path;

/// What one case left: daz-run's exit code, its summary.json, Daz's log and the files of the run.
fn check_case(nobody: bool, exit: i32, run: Option<&Path>) -> Checks {
    let there = |name: &str| run.is_some_and(|r| r.join(name).is_file());
    let summary = run.and_then(|r| run_json(&r.join("summary.json"))).unwrap_or(Value::Null);
    let log = Log::of(run);
    let (boxes, windows) = (log.boxes(), log.windows());
    let profile = summary["realProfile"].as_object().cloned().unwrap_or_default();
    let mut c = Checks::default();
    c.check("before_written", there("before.json"));
    c.check("exported_as_expected", there("quick/Genesis 9/manifest.json") == nobody);
    c.check("no_quiet_status_line", log.with(&["Send to Blender: Blender imported "]).is_empty());
    c.check("instance_removed", summary["instanceRemoved"] == true && !truthy(&summary["leftAfterCleanup"]));
    c.check("real_profile_unchanged",
        !profile.is_empty() && profile.values().all(|v| *v == "unchanged" || *v == "changed, restored"));
    if nobody {
        c.check("daz_run_passed", exit == 0);
        c.check("report_box_logged", matches!(boxes[..], [one] if one.contains("Exported to")));
        c.check("no_dialog_window", windows.is_empty());
        c.check("ran_to_the_end", there("result.json") && summary["doneSeen"] == true);
    } else {
        c.check("daz_run_failed", exit == 1);
        c.check("dialog_window_logged", !windows.is_empty());
        c.check("daz_quit_by_itself", summary["dazExitedByItself"] == true);
        c.check("no_result_no_done", !there("result.json") && summary["doneSeen"] == false);
    }
    c.info("daz_run_exit", exit);
    c.info("run", run.map(|r| r.to_string_lossy()).unwrap_or_default());
    c.info("boxes", first3(&boxes));
    c.info("windows", first3(&windows));
    c
}

pub fn main(args: Vec<String>) -> u8 {
    if !args.is_empty() {
        return usage();
    }
    let base = util::bridge().join("work").join("quick-dialog");
    fs::create_dir_all(&base).unwrap_or_else(|e| panic!("{}: {e}", base.display()));
    let mut failed: Vec<String> = Vec::new();
    for case in ["nobody", "unsaved"] {
        let job = base.join(format!("job-{case}.json"));
        fs::write(&job, json!({"case": case}).to_string()).unwrap_or_else(|e| panic!("{}: {e}", job.display()));
        let daz = daz_run("quick_send_dialog.dsa", "QuickDialog", &job, 300, &[]);
        if daz.exit == DAZ_IS_OPEN {
            print!("{}", daz.stdout);
            return 2;
        }
        let c = check_case(case == "nobody", daz.exit, daz.run.as_deref());
        c.print(case);
        failed.extend(c.failed().iter().map(|name| format!("{case}.{name}")));
    }
    println!("{}", if failed.is_empty() { "all passed".into() } else { format!("FAILED: {}", failed.join(", ")) });
    u8::from(!failed.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    fn put(dir: &Path, name: &str, text: &str) {
        let path = dir.join(name);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, text).unwrap();
    }

    /// Each case's record passes as its own case and not as the other's.
    #[test]
    fn the_two_cases_are_told_apart() {
        let summary = |more: Value| {
            let mut s = json!({"instanceRemoved": true, "leftAfterCleanup": [],
                "realProfile": {"menus.dsx": "unchanged", "RecentFiles.txt": "changed, restored"}});
            s.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
            s.to_string()
        };
        let (nobody, unsaved) = (TempDir::new("xtask-quick-").unwrap(), TempDir::new("xtask-quick-").unwrap());
        let run = nobody.path();
        put(run, "before.json", "{}");
        put(run, "result.json", "{}");
        put(run, "quick/Genesis 9/manifest.json", "{}");
        put(run, "daz-log.txt", "MessageBox::information :: Send to Blender : Exported to C:/x\n");
        put(run, "summary.json", &summary(json!({"doneSeen": true, "dazExitedByItself": false})));
        let run = unsaved.path();
        put(run, "before.json", "{}");
        put(run, "daz-log.txt", "WARNING: Send to Blender displayed while -noPrompt is used\n");
        put(run, "summary.json", &summary(json!({"doneSeen": false, "dazExitedByItself": true})));
        assert_eq!(check_case(true, 0, Some(nobody.path())).failed(), Vec::<&str>::new());
        assert_eq!(check_case(false, 1, Some(unsaved.path())).failed(), Vec::<&str>::new());
        assert_eq!(check_case(false, 0, Some(nobody.path())).failed().len(), 5);
        assert_eq!(check_case(true, 1, Some(unsaved.path())).failed().len(), 5);
        assert!(!check_case(true, 0, None).failed().is_empty());
    }
}
