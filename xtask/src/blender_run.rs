// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask blender-run [--version 5.2|5.3|all] <script.py or folder>... [-- script args...]`: Python scripts inside
//! headless Blender (5.2 and 5.3 by default), each run with a process and a throwaway user profile of its own.
//!
//! A folder means every `test_*.py` in it: `blender-run tests/blender` runs all tests on generated data. Several scripts
//! run up to 4 at once, print one line each and, if they failed, what they reported; a script with the comment
//! line `# blender-run: alone` (it measures time) runs after the others, by itself. One that failed does not stop the rest.
//!
//! Each run uses `--factory-startup` and a temporary BLENDER_USER_RESOURCES (set for that process only), so the user's
//! Blender profile is never read or written, and ROPEWAY_MAILBOX (with its two old names) points at a temporary folder
//! too, so nothing reaches the user's mailbox (tests that need one set the add-on preference to a folder under work/). The script gets `--result <file>` after `--` and should write a JSON object with `"ok": true|false` there.
//! Exit code 0 = every version ran and reported ok; 1 = a script failed or reported not ok; 2 = usage error, Blender
//! not found or the extension not assembled. Timeout of a run: ROPEWAY_BLENDER_TIMEOUT seconds (default 600). Heavy: one
//! command at a time, never in subagents.
//!
//! ROPEWAY_BLENDER_PROFILES=<folder> (`accept install`): use <folder>/<version> as the
//! profile instead of a temporary one and start without --factory-startup, so the preferences the release installer
//! wrote (the extension enabled) are loaded; ROPEWAY_TEST_INSTALLED=1 is set for the script (tests/blender/_ext.py then
//! uses the installed extension instead of the repository's). The folder must be under work/.
//!
//! Otherwise the extension is assembled first, once for every version, with its compiled module built
//! (`build-blender-ext`, plan item 25.2), into a temporary folder named to the script by ROPEWAY_EXTENSION:
//! `tests/blender/_ext.py` copies it into the profile. ROPEWAY_XTASK names this program, for the generated test data
//! (`tests/_synth.py`, `synth phone`).

use crate::blender::{Blenders, VERSIONS};
use crate::blender_ext;
use crate::util::{self, TempDir, run_captured};
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;
use std::time::{Duration, Instant};

const USAGE: &str = "usage: cargo xtask blender-run [--version 5.2|5.3|all] <script.py or folder>... [-- args...]";
/// How many Blenders run at once when there are several scripts.
const AT_ONCE: usize = 4;
/// The comment line of a script that must run by itself.
const ALONE: &str = "# blender-run: alone";

/// One script in one Blender: whether it passed (None: it could not start, Blender missing or a bad
/// ROPEWAY_BLENDER_PROFILES), how long it took, and what to print.
struct Run {
    passed: Option<bool>,
    seconds: f64,
    report: String,
}

impl Run {
    fn not_started(report: String) -> Run {
        Run { passed: None, seconds: 0.0, report }
    }
}

/// `path` made absolute and without `.` or `..`, case folded on Windows: for comparing folders.
fn normal(path: &Path) -> Vec<String> {
    let absolute = std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf());
    let mut parts: Vec<String> = Vec::new();
    for c in absolute.components() {
        match c {
            Component::CurDir => {}
            Component::ParentDir => {
                parts.pop();
            }
            other => {
                let text = other.as_os_str().to_string_lossy().into_owned();
                parts.push(if cfg!(windows) { text.to_lowercase() } else { text });
            }
        }
    }
    parts
}

/// Whether `path` is `folder` or inside it.
pub fn is_under(path: &Path, folder: &Path) -> bool {
    normal(path).starts_with(&normal(folder))
}

fn run_one(blenders: &Blenders, version: &str, script: &Path, script_args: &[String], ext: Option<&Path>) -> Run {
    let exe = blenders.executable(version);
    if !exe.is_file() {
        return Run::not_started(format!("== Blender {version}: not found at {}", exe.display()));
    }
    let profiles = util::env_nonempty("ROPEWAY_BLENDER_PROFILES").map(PathBuf::from);
    let work = util::root().join("work");
    if let Some(p) = &profiles
        && !is_under(p, &work)
    {
        return Run::not_started(format!("== Blender {version}: ROPEWAY_BLENDER_PROFILES must be under {}", work.display()));
    }
    let timeout: u64 = std::env::var("ROPEWAY_BLENDER_TIMEOUT").ok().and_then(|t| t.parse().ok()).unwrap_or(600);
    let tmp = match TempDir::new(&format!("dbb-blender-{version}-")) {
        Ok(t) => t,
        Err(e) => return Run::not_started(format!("== Blender {version}: no temporary folder: {e}")),
    };
    let result_path = tmp.path().join("result.json");
    let user = match &profiles {
        Some(p) => p.join(version),
        None => tmp.path().join("user"),
    };
    let _ = fs::create_dir_all(&user); // missing, Blender loads the real preferences
    let mut cmd = Command::new(&exe);
    cmd.env("BLENDER_USER_RESOURCES", &user).envs(util::mailbox_env(&tmp.path().join("mailbox"))); // never the user's
    if let Some(ext) = ext {
        cmd.env("ROPEWAY_EXTENSION", ext);
    }
    if let Ok(xtask) = std::env::current_exe() {
        cmd.env("ROPEWAY_XTASK", xtask);
    }
    cmd.arg("-b");
    if profiles.is_some() {
        cmd.env("ROPEWAY_TEST_INSTALLED", "1");
    } else {
        cmd.arg("--factory-startup");
    }
    cmd.args(["--python-exit-code", "1", "--python"]).arg(script).arg("--").arg("--result").arg(&result_path);
    cmd.args(script_args);
    let start = Instant::now();
    let (code, out) = match run_captured(&mut cmd, Duration::from_secs(timeout)) {
        Ok(o) => (o.code.map_or("timeout".to_string(), |c| c.to_string()), format!("{}{}", o.stdout, o.stderr)),
        Err(e) => (format!("not started ({e})"), String::new()),
    };
    let elapsed = start.elapsed().as_secs_f64();
    let result: Option<serde_json::Value> =
        fs::read_to_string(&result_path).ok().and_then(|t| serde_json::from_str(&t).ok());
    let ok = code == "0" && result.as_ref().and_then(|r| r.get("ok")).and_then(|v| v.as_bool()) == Some(true);
    let mut report = format!("== Blender {version}: exit {code}, {elapsed:.1}s, {}", if ok { "OK" } else { "FAILED" });
    if let Some(r) = &result {
        report += &format!("\n{}", serde_json::to_string_pretty(r).unwrap_or_default());
    }
    if !ok {
        let lines: Vec<&str> = out.lines().collect();
        report += "\n-- Blender output (last 40 lines) --\n";
        report += &lines[lines.len().saturating_sub(40)..].join("\n");
    }
    Run { passed: Some(ok), seconds: elapsed, report }
}

/// The scripts `args` name: files as they are, for a folder its `test_*.py` in the order of their names. Err: the one
/// that names nothing.
fn scripts_of(args: &[String]) -> Result<Vec<PathBuf>, String> {
    let mut scripts = Vec::new();
    for arg in args {
        let path = std::path::absolute(arg).unwrap_or_else(|_| PathBuf::from(arg));
        if path.is_file() {
            scripts.push(path);
            continue;
        }
        let is_test = |p: &PathBuf| {
            let name = p.file_name().unwrap_or_default().to_string_lossy().into_owned();
            name.starts_with("test_") && name.ends_with(".py")
        };
        let mut found: Vec<PathBuf> =
            fs::read_dir(&path).map(|d| d.flatten().map(|e| e.path()).filter(is_test).collect()).unwrap_or_default();
        if found.is_empty() {
            return Err(arg.clone());
        }
        found.sort();
        scripts.append(&mut found);
    }
    Ok(scripts)
}

fn runs_alone(script: &Path) -> bool {
    fs::read_to_string(script).is_ok_and(|text| text.lines().any(|line| line.trim_end() == ALONE))
}

/// Every job through `run`, `at_once` of them at a time, each reported by `ended` when it ends.
fn in_parallel<J: Sync, R: Send>(jobs: &[J], at_once: usize, run: impl Fn(&J) -> R + Sync, ended: impl FnMut(&J, R) + Send) {
    let next = Mutex::new(jobs.iter());
    let ended = Mutex::new(ended);
    std::thread::scope(|s| {
        for _ in 0..at_once.min(jobs.len()) {
            s.spawn(|| {
                loop {
                    let Some(job) = next.lock().unwrap().next() else { return };
                    let result = run(job);
                    (ended.lock().unwrap())(job, result);
                }
            });
        }
    });
}

pub fn main(args: &[String]) -> u8 {
    let (mut args, script_args) = match args.iter().position(|a| a == "--") {
        Some(i) => (args[..i].to_vec(), args[i + 1..].to_vec()),
        None => (args.to_vec(), Vec::new()),
    };
    let mut versions: Vec<&str> = VERSIONS.to_vec();
    match util::take_value(&mut args, "--version") {
        Err(_) => {
            println!("unknown version ''; use one of {} or all", VERSIONS.join(", "));
            return 2;
        }
        Ok(Some(v)) if v != "all" => match VERSIONS.iter().find(|known| **known == v) {
            Some(known) => versions = vec![known],
            None => {
                println!("unknown version '{v}'; use one of {} or all", VERSIONS.join(", "));
                return 2;
            }
        },
        Ok(_) => {}
    }
    let scripts = match scripts_of(&args) {
        Ok(scripts) if !scripts.is_empty() => scripts,
        Ok(_) => {
            println!("{USAGE}");
            return 2;
        }
        Err(arg) => {
            println!("{arg}: no such script, and no folder with test_*.py\n{USAGE}");
            return 2;
        }
    };
    let blenders = Blenders::here();
    let mut ext_folder = None; // removed when this returns
    let ext = if util::env_nonempty("ROPEWAY_BLENDER_PROFILES").is_some() {
        None // the release installer put the extension into those profiles
    } else {
        let folder = match TempDir::new("dbb-ext-") {
            Ok(t) => ext_folder.insert(t),
            Err(e) => {
                println!("no temporary folder for the extension: {e}");
                return 2;
            }
        };
        match blender_ext::build(folder.path()) {
            Ok(path) => Some(path),
            Err(e) => {
                println!("assembling the extension failed: {e}");
                return 2;
            }
        }
    };
    let started = Instant::now();
    let run = |(script, version): &(&PathBuf, &str)| run_one(&blenders, version, script, &script_args, ext.as_deref());
    let mut results: Vec<(String, Option<bool>)> = Vec::new();
    let several = scripts.len() > 1;
    let mut ended = |(script, version): &(&PathBuf, &str), r: Run| {
        let name = format!("{version} {}", script.file_stem().unwrap_or_default().to_string_lossy());
        if several {
            println!("{} {:6.1} s  {name}", if r.passed == Some(true) { "ok    " } else { "FAILED" }, r.seconds);
        }
        if !several || r.passed != Some(true) {
            println!("{}", r.report);
        }
        results.push((name, r.passed));
    };
    let (alone, together): (Vec<&PathBuf>, Vec<&PathBuf>) = scripts.iter().partition(|s| !several || runs_alone(s));
    for (scripts, at_once) in [(together, AT_ONCE), (alone, 1)] {
        let jobs: Vec<(&PathBuf, &str)> = scripts.iter().flat_map(|s| versions.iter().map(|v| (*s, *v))).collect();
        in_parallel(&jobs, at_once, run, &mut ended);
    }
    if several {
        let mut failed: Vec<&str> = results.iter().filter(|r| r.1 != Some(true)).map(|r| r.0.as_str()).collect();
        failed.sort();
        let said = if failed.is_empty() { "all passed".to_string() } else { format!("FAILED: {}", failed.join("; ")) };
        println!("{} runs, {:.0} s: {said}", results.len(), started.elapsed().as_secs_f64());
    }
    if results.iter().any(|r| r.1.is_none()) {
        2
    } else if results.iter().all(|r| r.1 == Some(true)) {
        0
    } else {
        1
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_folder_means_its_tests() {
        let dir = TempDir::new("dbb-scripts-").unwrap();
        let file = |name: &str, text: &str| fs::write(dir.path().join(name), text).unwrap();
        file("test_b.py", "");
        file("test_a.py", &format!("import time\n{ALONE}\n"));
        file("check_c.py", &format!("\"\"\"speaks of {ALONE}\"\"\"\n"));
        file("test_d.txt", "");
        let path = |name: &str| dir.path().join(name);
        let arg = |p: PathBuf| p.to_string_lossy().into_owned();
        let folder = arg(dir.path().to_path_buf());
        assert_eq!(scripts_of(&[folder]).unwrap(), [path("test_a.py"), path("test_b.py")]);
        assert_eq!(scripts_of(&[arg(path("check_c.py"))]).unwrap(), [path("check_c.py")]);
        assert_eq!(scripts_of(&[arg(path("check_c.py")), arg(path("no.py"))]), Err(arg(path("no.py"))));
        assert!(runs_alone(&path("test_a.py")) && !runs_alone(&path("test_b.py")) && !runs_alone(&path("check_c.py")));
    }

    #[test]
    fn jobs_run_at_once_and_each_ends_once() {
        let jobs: Vec<u32> = (0..9).collect();
        let (running, most) = (Mutex::new(0), Mutex::new(0));
        let mut ended = Vec::new();
        let work = |j: &u32| {
            let now = {
                let mut r = running.lock().unwrap();
                *r += 1;
                *r
            };
            let mut m = most.lock().unwrap();
            *m = now.max(*m);
            drop(m);
            std::thread::sleep(Duration::from_millis(30));
            *running.lock().unwrap() -= 1;
            j * 2
        };
        in_parallel(&jobs, 3, work, |j, r| ended.push((*j, r)));
        ended.sort();
        assert_eq!(ended, jobs.iter().map(|j| (*j, j * 2)).collect::<Vec<_>>());
        assert_eq!(*most.lock().unwrap(), 3);
    }

    #[test]
    fn profiles_must_be_under_work() {
        let work = util::root().join("work");
        assert!(is_under(&work.join("release-runs").join("x"), &work));
        assert!(is_under(&work, &work));
        assert!(!is_under(&work.join("..").join("elsewhere"), &work));
        assert!(!is_under(&util::root().join("workshop"), &work));
        if cfg!(windows) {
            assert!(is_under(Path::new(&work.to_string_lossy().to_uppercase()), &work));
        }
    }
}
