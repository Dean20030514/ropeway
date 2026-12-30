// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `accept link` (plan item 7), live: one-click send between Daz Studio and Blender 5.2 and 5.3: an isolated Daz
//! instance and headless Blender together, one heavy group, about two minutes.
//!
//! Makes work/link-g9/<time>/ with a test mailbox (never the user's own) and seeds it with a
//! request older than a day and a file with another name, which nothing may take. Starts `blender-run --version all
//! tests/blender/link_g9.py` in the background (5.2, then 5.3, each serving one round), then `daz-run` with
//! tests/daz/link_g9.dsa and the check `daz-check link-g9`. When the Daz run ends it writes <run>/stop, so a Blender
//! still waiting gives up. Output: Daz's in the console, Blender's in <run>/blender.txt.
//!
//! --plugin: the Ropeway plugin (installed in Daz's plugins folder, the same file as build/daz-plugin's) loads
//! what Blender sends, with no step of the test; after Daz closed, its log must show it started, listened on the test
//! mailbox, loaded each request and stopped listening, and its presence must be gone.
//!
//! --quick (plan item 12.1): both rounds send the way the plugin's one-click "Send to Blender" item does (saved
//! settings, Send to Blender.dsa with {quick: true}). Under -noPrompt a dialog window makes Daz quit and a message box
//! is logged ("MessageBox::<kind> :: Send to Blender : ..."), so a finished run whose log has no such line showed
//! neither (`accept quick-dialog` shows both detectors fire); Daz's log must also hold the status line of each quiet
//! send.
//!
//! --installed <content dir> --profiles <folder> (plan item 11 acceptance 4, the release acceptance): only what the
//! release installer put in place. Daz uses the scripts in that content directory (mapped for the session, no
//! ROPEWAY_SCRIPTS) and the plugin loads what Blender sends (implies --plugin); Blender uses the extension installed in
//! <folder>/<version> (blender-run's ROPEWAY_BLENDER_PROFILES).
//!
//! Exit code 0 = the Daz run, its check and both Blender runs passed; 1 = something failed; 2 = a Daz is already open
//! (never closed by this test), (--plugin) the plugin is not installed, or (--installed) the real content directories
//! hold other scripts than that directory (`real_daz`: Daz would find those before the mapped ones).

use super::link_g9::PLUGIN_VERSION;
use super::{Checks, DAZ_IS_OPEN, Log, Real, SCRIPTS_FOLDER, blender_run, daz_run, first3, new_run,
    plugin_is_this_build, read, real_scripts, refuse, slashes, text, usage, write_job};
use crate::live::blender::Proc;
use crate::util::{take_flag, take_value};
use serde_json::json;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

/// How long a Blender may go on after Daz has ended.
const BLENDER_AFTER_S: f64 = 600.0;

/// After Daz closed: each one-click send ended on the status line (and the log), not in a message box or dialog.
fn quick_after(log: &Log) -> Checks {
    let lines = log.with(&["Send to Blender: Blender imported "]);
    let mut c = Checks::default();
    c.check("quiet_sends_logged", lines.len() == 2);
    let standard: Vec<bool> = lines.iter().map(|l| l.contains("This went with the standard settings.")).collect();
    c.check("the_first_says_it_went_with_the_standard_settings", standard == [true, false]); // plan item 134
    no_dialogs(&mut c, log, &lines);
    c
}

/// No report message box and no dialog window opened; what the log says, with the status `lines` found in it.
pub fn no_dialogs(c: &mut Checks, log: &Log, lines: &[&str]) {
    let (boxes, windows) = (log.boxes(), log.windows());
    c.check("no_report_box", boxes.is_empty());
    c.check("no_dialog_window", windows.is_empty());
    c.info("log", log.path.to_string_lossy());
    c.info("lines", json!(lines));
    c.info("boxes", first3(&boxes));
    c.info("windows", first3(&windows));
}

/// After Daz closed: the plugin's log lines and its presence. `ids`: the requests the Blenders sent.
fn plugin_after(log: &Log, ids: &[String], mailbox: &Path) -> Checks {
    let lines = log.plugin_lines();
    let said = |start: &str| lines.iter().any(|l| l.starts_with(start));
    let mut c = Checks::default();
    c.check("plugin_started", lines.contains(&format!("plugin {PLUGIN_VERSION} started").as_str()));
    let listening = format!("listening on {} (tools: ", slashes(mailbox));
    c.check("plugin_listened_on_test_mailbox", lines.iter().any(|l| l.starts_with(&listening)
        && l.ends_with("/Load from Blender.dsa)")));
    c.check("plugin_loaded_each_request", ids.len() == 2
        && ids.iter().all(|id| lines.contains(&format!("loading request {id}").as_str())
            && said(&format!("request {id} done in "))));
    c.check("plugin_stopped_on_close", lines.contains(&"stopped listening: Daz Studio is closing"));
    c.check("plugin_no_errors", !["error", "unknown error", "Daz Studio could not"].iter().any(|start| said(start)));
    let present = fs::read_dir(mailbox.join("presence")).into_iter().flatten().flatten();
    c.check("plugin_presence_removed", !present.map(|e| e.file_name().to_string_lossy().into_owned())
        .any(|name| name.starts_with("daz-") && name.ends_with(".json")));
    c.info("log", log.path.to_string_lossy());
    c.info("lines", json!(lines));
    c.info("requests", json!(ids));
    c
}

/// A request older than a day (rule M18), not yet old enough to be swept (rule M14: 36 hours), and a file whose name is
/// no request id, both for Daz.
fn seed(mailbox: &Path) -> Vec<String> {
    let put = |path: &Path, data: &str| fs::write(path, data).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let inbox = mailbox.join("inbox").join("daz");
    fs::create_dir_all(&inbox).unwrap_or_else(|e| panic!("{}: {e}", inbox.display()));
    let old_id = "20261101T000000-blender-0e0e0e0e";
    let old = inbox.join(format!("{old_id}.json"));
    put(&old, &json!({"format": "ropeway-mailbox", "format_version": "0.1", "id": old_id,
        "created": "2026-11-01T00:00:00.000Z",
        "sender": {"app": "Blender", "app_version": "5.2.3", "plugin_version": "0.0.0-test"},
        "action": "import_package", "manifest": slashes(&mailbox.join("gone").join("manifest.json")),
        "options": {}}).to_string());
    let a_day_ago = SystemTime::now() - Duration::from_secs(30 * 3600);
    fs::File::options().write(true).open(&old).and_then(|f| f.set_modified(a_day_ago)).expect("the old request's time");
    let foreign = inbox.join("not a request!.json");
    put(&foreign, "{}");
    vec![slashes(&old), slashes(&foreign)]
}

/// The requests the two Blenders sent, as their expected.json have them.
fn sent(run: &Path) -> Vec<String> {
    let files = ["52", "53"].map(|tag| run.join(tag).join("expected.json"));
    files.iter().filter(|p| p.is_file()).map(|p| text(&read(p)["request_id"]).to_string()).collect()
}

/// Prints what blender.txt says of each Blender.
pub fn blender_summary(run: &Path) {
    let log = fs::read(run.join("blender.txt")).unwrap_or_default();
    let log = String::from_utf8_lossy(&log);
    let lines: Vec<&str> = log.lines().filter(|l| l.starts_with("== Blender")).collect();
    println!("{}", if lines.is_empty() { "no Blender run finished: see blender.txt".into() } else { lines.join("\n") });
}

/// Prints the checks made after Daz closed; whether they passed.
fn after_close(name: &str, what: &str, c: &Checks) -> bool {
    c.print(name);
    println!("{what}: {}", c.verdict());
    c.failed().is_empty()
}

pub fn main(mut args: Vec<String>) -> u8 {
    let folder = |args: &mut Vec<String>, name: &str| -> Result<Option<PathBuf>, String> {
        let given = take_value(args, name)?;
        Ok(given.map(|p| std::path::absolute(&p).unwrap_or_else(|_| PathBuf::from(p))))
    };
    let (installed, profiles) = match (folder(&mut args, "--installed"), folder(&mut args, "--profiles")) {
        (Ok(installed), Ok(profiles)) => (installed, profiles),
        (Err(e), _) | (_, Err(e)) => return refuse(&e),
    };
    let (plugin, quick) = (take_flag(&mut args, "--plugin") || installed.is_some(), take_flag(&mut args, "--quick"));
    if !args.is_empty() {
        return usage();
    }
    if installed.is_some() != profiles.is_some() {
        return refuse("--installed and --profiles go together");
    }
    if plugin && let Err(problem) = plugin_is_this_build() {
        return refuse(&format!("--plugin: {problem}"));
    }
    // without --installed, ROPEWAY_SCRIPTS comes first
    if let Some(content) = &installed && let Real::Other(why) = real_scripts(&content.join(SCRIPTS_FOLDER)) {
        return refuse(&why);
    }
    let run = new_run("link-g9");
    let mailbox = run.join("mailbox");
    let mut job = json!({"mailbox": slashes(&mailbox), "out": slashes(&run), "rounds": ["5.2", "5.3"], "waitSec": 600,
        "seeded": seed(&mailbox), "plugin": plugin, "quick": quick});
    if let Some(content) = &installed {
        job["content"] = json!(slashes(content));
        job["scripts"] = json!("content");
    }
    let job = write_job(&run, &job);
    println!("link run: {}", run.display());

    let (mailbox_text, run_text) = (mailbox.to_string_lossy(), run.to_string_lossy());
    let mut blender = blender_run("all", "link_g9.py", &["--mailbox", &mailbox_text, "--out", &run_text]);
    let log = fs::File::create(run.join("blender.txt")).expect("blender.txt");
    blender.env("ROPEWAY_BLENDER_TIMEOUT", "1500").stdout(log.try_clone().expect("blender.txt")).stderr(log);
    if let Some(profiles) = &profiles {
        blender.env("ROPEWAY_BLENDER_PROFILES", profiles);
    }
    let blender = Proc::start(&mut blender);
    let daz = daz_run("link_g9.dsa", "LinkG9", &job, 1800, &["--then-check", "link-g9"]);
    print!("{}{}", daz.stdout, daz.stderr);
    fs::write(run.join("stop"), "").expect("the stop file");
    let blender_code = blender.wait(BLENDER_AFTER_S);
    if blender_code.is_none() {
        println!("Blender runner still going {BLENDER_AFTER_S} s after Daz ended, stopped: see blender.txt");
        blender.kill();
    }
    blender_summary(&run);
    println!("daz-run exit {}, blender-run exit {}", daz.exit, blender_code.map_or("timeout".into(), |c| c.to_string()));
    if daz.exit == DAZ_IS_OPEN {
        return 2;
    }
    let log = Log::of(daz.run.as_deref());
    let mut passed = daz.exit == 0 && blender_code == Some(0);
    if plugin {
        passed &= after_close("plugin_after_close", "plugin after close", &plugin_after(&log, &sent(&run), &mailbox));
    }
    if quick {
        passed &= after_close("quick_after_close", "quick sends after close", &quick_after(&log));
    }
    u8::from(!passed)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    fn log(lines: &[&str]) -> Log {
        Log { path: PathBuf::from("daz-log.txt"), lines: lines.iter().map(|l| l.to_string()).collect() }
    }

    #[test]
    fn the_seeded_request_is_30_hours_old() {
        let dir = TempDir::new("xtask-link-").unwrap();
        let seeded = seed(dir.path());
        assert_eq!(seeded.len(), 2);
        let age = SystemTime::now().duration_since(fs::metadata(&seeded[0]).unwrap().modified().unwrap()).unwrap();
        assert!((108_000..108_100).contains(&age.as_secs()), "{age:?}");
        let old = read(&seeded[0]);
        assert!(seeded[0].ends_with(&format!("/inbox/daz/{}.json", text(&old["id"]))), "{}", seeded[0]);
        assert_eq!(old["action"], "import_package");
    }

    #[test]
    fn quiet_sends_are_two_lines_and_no_box() {
        let line = "INFO Send to Blender: Blender imported 1 figure";
        let first = &format!("{line}. This went with the standard settings. To change them: File > Send To");
        let standard = "the_first_says_it_went_with_the_standard_settings";
        assert!(quick_after(&log(&[first, "x", line])).failed().is_empty());
        assert_eq!(quick_after(&log(&[line, line])).failed(), [standard]);
        assert_eq!(quick_after(&log(&[first, first])).failed(), [standard]);
        assert_eq!(quick_after(&log(&[first])).failed(), ["quiet_sends_logged", standard]);
        let shown = [first, line, "MessageBox::information :: Send to Blender : Exported to"];
        assert_eq!(quick_after(&log(&shown)).failed(), ["no_report_box"]);
        let dialog = [first, line, "Dialog displayed while -noPrompt is used"];
        assert_eq!(quick_after(&log(&dialog)).failed(), ["no_dialog_window"]);
    }

    #[test]
    fn the_plugins_lines_tell_each_step() {
        let dir = TempDir::new("xtask-link-").unwrap();
        let mailbox = dir.path().join("mailbox");
        fs::create_dir_all(mailbox.join("presence")).unwrap();
        let ids = ["a".to_string(), "b".to_string()];
        let said = |text: String| format!("[INFO] Ropeway: {text}");
        let good = vec![said(format!("plugin {PLUGIN_VERSION} started")),
            said(format!("listening on {} (tools: built in; packages: C:/s/Load from Blender.dsa)", slashes(&mailbox))),
            said("loading request a".into()),
            said("request a done in 2 s".into()), said("loading request b".into()), said("request b done in 1 s".into()),
            said("stopped listening: Daz Studio is closing".into())];
        let failed = |lines: &[String], ids: &[String]| -> Vec<String> {
            let lines: Vec<&str> = lines.iter().map(String::as_str).collect();
            plugin_after(&log(&lines), ids, &mailbox).failed().iter().map(|s| s.to_string()).collect()
        };
        assert!(failed(&good, &ids).is_empty());
        assert_eq!(failed(&good, &ids[..1]), ["plugin_loaded_each_request"]);
        for (i, name) in [(0, "plugin_started"), (1, "plugin_listened_on_test_mailbox"), (5, "plugin_loaded_each_request"),
            (6, "plugin_stopped_on_close")] {
            let mut less = good.clone();
            less.remove(i);
            assert_eq!(failed(&less, &ids), [name], "without line {i}");
        }
        let mut alone = good.clone();
        alone[1] = said(format!("listening on {} (tools: built in; packages: none, Scripts/Ropeway/Load from Blender.dsa \
                                 not found)", slashes(&mailbox)));
        assert_eq!(failed(&alone, &ids), ["plugin_listened_on_test_mailbox"]);
        let mut more = good.clone();
        more.push(said("error: nothing to load".into()));
        assert_eq!(failed(&more, &ids), ["plugin_no_errors"]);
        fs::write(mailbox.join("presence").join("daz-12.json"), "{}").unwrap();
        assert_eq!(failed(&good, &ids), ["plugin_presence_removed"]);
    }

    #[test]
    fn options_that_do_not_go_together_are_refused() {
        let args = |list: &[&str]| list.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        for wrong in [&["--installed", "x"][..], &["--profiles", "x"], &["--installed"], &["--plug"]] {
            assert_eq!(main(args(wrong)), 2, "{wrong:?}");
        }
    }

    #[test]
    fn blenders_requests_come_from_expected_json() {
        let dir = TempDir::new("xtask-link-").unwrap();
        fs::create_dir_all(dir.path().join("53")).unwrap();
        fs::write(dir.path().join("53").join("expected.json"), "{\"request_id\": \"r53\"}").unwrap();
        assert_eq!(sent(dir.path()), ["r53"]);
        assert!(sent(Path::new("gone")).is_empty());
    }
}
