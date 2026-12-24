// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept link-camera` (plan items 19.1 acceptance 3 and 19.2), live: cameras alone and lights alone go from Daz Studio
//! to Blender 5.2 and 5.3 with the one-click Send to Blender, through a test mailbox, in four rounds: to 5.2 the one
//! camera selected (the scene's other camera stays), to 5.3 with nothing selected and "every camera" on, both cameras
//! (no light); to 5.2 one light selected and "every light" on, to 5.3 nothing selected and "every light" on: both
//! lights each time. An isolated Daz instance plus headless Blender, about two minutes. (was tests/link_camera.py)
//!
//! Makes work/link-camera/<time>/ with a test mailbox (never the shared one in the system temp folder). Starts
//! `blender-run --version all tests/blender/link_camera.py` twice, one after the other, in the background (5.2, 5.3,
//! 5.2, 5.3, each serving one request), then `daz-run` with tests/daz/link_camera.dsa. When the Daz run ends it writes
//! <run>/stop, so a Blender still waiting gives up. After Daz closed, its log must hold the status line of each quiet
//! send and no message box or dialog window (`accept link --quick` checks the same way). Needs no content directory and
//! no plugin, so it runs while Ferry is installed for real (Daz uses this repository's scripts through DBB_SCRIPTS).
//!
//! Exit code 0 = the Daz run, all four Blender runs and the log check passed; 1 = something failed; 2 = a Daz is
//! already open (never closed by this test).

use super::link::{blender_summary, no_dialogs};
use super::{Checks, DAZ_IS_OPEN, Log, blender_run, daz_run, new_run, slashes, usage, write_job};
use crate::live::blender::Proc;
use serde_json::json;
use std::fs;
use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

/// How long the Blenders may go on after Daz has ended.
const BLENDER_AFTER_S: u64 = 600;

fn check_log(log: &Log) -> Checks {
    let mut lines = log.with(&["Send to Blender: Blender imported 1 cameras: Link Camera ("]);
    lines.extend(log.with(&["Send to Blender: Blender imported 2 cameras: ", "Link Camera", "Other Camera"]));
    lines.extend(log.with(&["Send to Blender: Blender imported 2 lights: ", "Link Light", "Other Light"]));
    let mut c = Checks::default();
    c.check("quiet_sends_logged", lines.len() == 4);
    no_dialogs(&mut c, log, &lines);
    c
}

/// Two blender-run calls one after the other: 5.2, 5.3, 5.2, 5.3. The larger exit code; None when `give_up` came first.
fn blenders(run: &Path, give_up: &AtomicBool) -> Option<i32> {
    let (mailbox, out) = (run.join("mailbox"), run);
    let mut worst = 0;
    let log = fs::File::create(run.join("blender.txt")).expect("blender.txt");
    for _ in 0..2 {
        let mut cmd = blender_run("all", "link_camera.py",
            &["--mailbox", &mailbox.to_string_lossy(), "--out", &out.to_string_lossy()]);
        cmd.env("ROPEWAY_BLENDER_TIMEOUT", "1500")
            .stdout(log.try_clone().expect("blender.txt"))
            .stderr(log.try_clone().expect("blender.txt"));
        let proc = Proc::start(&mut cmd);
        loop {
            if let Some(code) = proc.wait(1.0) {
                worst = worst.max(code);
                break;
            }
            if give_up.load(Ordering::Relaxed) {
                proc.kill();
                return None;
            }
        }
    }
    Some(worst)
}

pub fn main(args: Vec<String>) -> u8 {
    if !args.is_empty() {
        return usage();
    }
    let run = new_run("link-camera");
    fs::create_dir_all(run.join("content")).expect("the content folder");
    let job = write_job(&run, &json!({"mailbox": slashes(&run.join("mailbox")), "out": slashes(&run),
        "rounds": ["5.2", "5.3", "5.2", "5.3"], "waitSec": 600}));
    println!("link run: {}", run.display());

    let give_up = AtomicBool::new(false);
    let (daz, blender_code) = thread::scope(|scope| {
        let blender = scope.spawn(|| blenders(&run, &give_up));
        let daz = daz_run("link_camera.dsa", "LinkCamera", &job, 1200, &[]);
        fs::write(run.join("stop"), "").expect("the stop file");
        let ended = Instant::now();
        while !blender.is_finished() && ended.elapsed() < Duration::from_secs(BLENDER_AFTER_S) {
            thread::sleep(Duration::from_millis(250));
        }
        give_up.store(true, Ordering::Relaxed);
        (daz, blender.join().expect("the Blender runs"))
    });
    print!("{}{}", daz.stdout, daz.stderr);
    if blender_code.is_none() {
        println!("Blender runner still going {BLENDER_AFTER_S} s after Daz ended, stopped: see blender.txt");
    }
    blender_summary(&run);
    println!("daz-run exit {}, blender-run exit {}", daz.exit, blender_code.map_or("timeout".into(), |c| c.to_string()));
    if daz.exit == DAZ_IS_OPEN {
        return 2;
    }
    let c = check_log(&Log::of(daz.run.as_deref()));
    c.print("after_close");
    println!("quiet sends: {}", c.verdict());
    u8::from(!(daz.exit == 0 && blender_code == Some(0) && c.failed().is_empty()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    #[test]
    fn four_status_lines_name_what_went() {
        let good = ["Send to Blender: Blender imported 1 cameras: Link Camera (1 s)",
            "Send to Blender: Blender imported 2 cameras: Link Camera, Other Camera (1 s)",
            "Send to Blender: Blender imported 2 lights: Link Light, Other Light (1 s)",
            "Send to Blender: Blender imported 2 lights: Other Light, Link Light (1 s)"];
        let failed = |lines: &[&str]| -> usize {
            let log = Log { path: PathBuf::new(), lines: lines.iter().map(|l| l.to_string()).collect() };
            check_log(&log).failed().len()
        };
        assert_eq!(failed(&good), 0);
        assert_eq!(failed(&good[..3]), 1);
        let other = ["Send to Blender: Blender imported 1 cameras: Other Camera (1 s)", good[1], good[2], good[3]];
        assert_eq!(failed(&other), 1);
    }
}
