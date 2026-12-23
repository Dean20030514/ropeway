// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask blender-run [--version 5.2|5.3|all] <script.py> [-- script args...]`: a Python script inside headless
//! Blender (5.2 and 5.3 by default) with a throwaway user profile.
//!
//! Each run uses `--factory-startup` and a temporary BLENDER_USER_RESOURCES (set for that process only), so the user's
//! Blender profile is never read or written, and DBB_MAILBOX points at a temporary folder too, so nothing reaches the
//! shared one-click mailbox in the system temp folder (tests that need a mailbox set the add-on preference to one under
//! work/). The script gets `--result <file>` after `--` and should write a JSON object with `"ok": true|false` there.
//! Exit code 0 = every version ran and reported ok; 1 = a script failed or reported not ok; 2 = usage error, Blender
//! not found or the extension not assembled. Timeout: ROPEWAY_BLENDER_TIMEOUT seconds (default 600). Heavy: run one at a
//! time, never in subagents.
//!
//! ROPEWAY_BLENDER_PROFILES=<folder> (the release acceptance, tests/accept_release.py): use <folder>/<version> as the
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
use crate::side::Side;
use crate::util::{self, TempDir, run_captured};
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

const USAGE: &str = "usage: cargo xtask blender-run [--version 5.2|5.3|all] <script.py> [-- args...]";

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

/// One run; None when it could not start (Blender missing, a bad ROPEWAY_BLENDER_PROFILES), else whether it passed.
fn run_one(blenders: &Blenders, version: &str, script: &Path, script_args: &[String], ext: Option<&Path>) -> Option<bool> {
    let exe = blenders.executable(version);
    if !exe.is_file() {
        println!("== Blender {version}: not found at {}", exe.display());
        return None;
    }
    let profiles = util::env_nonempty("ROPEWAY_BLENDER_PROFILES").map(PathBuf::from);
    let work = util::bridge().join("work");
    if let Some(p) = &profiles
        && !is_under(p, &work)
    {
        println!("== Blender {version}: ROPEWAY_BLENDER_PROFILES must be under {}", work.display());
        return None;
    }
    let timeout: u64 = std::env::var("ROPEWAY_BLENDER_TIMEOUT").ok().and_then(|t| t.parse().ok()).unwrap_or(600);
    let tmp = match TempDir::new(&format!("dbb-blender-{version}-")) {
        Ok(t) => t,
        Err(e) => {
            println!("== Blender {version}: no temporary folder: {e}");
            return None;
        }
    };
    let result_path = tmp.path().join("result.json");
    let user = match &profiles {
        Some(p) => p.join(version),
        None => tmp.path().join("user"),
    };
    let _ = fs::create_dir_all(&user); // missing, Blender loads the real preferences
    let mut cmd = Command::new(&exe);
    cmd.env("BLENDER_USER_RESOURCES", &user).env("DBB_MAILBOX", tmp.path().join("mailbox")); // never the shared one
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
    println!("== Blender {version}: exit {code}, {elapsed:.1}s, {}", if ok { "OK" } else { "FAILED" });
    if let Some(r) = &result {
        println!("{}", serde_json::to_string_pretty(r).unwrap_or_default());
    }
    if !ok {
        println!("-- Blender output (last 40 lines) --");
        let lines: Vec<&str> = out.lines().collect();
        println!("{}", lines[lines.len().saturating_sub(40)..].join("\n"));
    }
    Some(ok)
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
    if args.len() != 1 || !Path::new(&args[0]).is_file() {
        println!("{USAGE}");
        return 2;
    }
    let script = std::path::absolute(&args[0]).unwrap_or_else(|_| PathBuf::from(&args[0]));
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
        match blender_ext::build(Side::Bridge, folder.path(), false) {
            Ok(path) => Some(path),
            Err(e) => {
                println!("assembling the extension failed: {e}");
                return 2;
            }
        }
    };
    let results: Vec<Option<bool>> =
        versions.iter().map(|v| run_one(&blenders, v, &script, &script_args, ext.as_deref())).collect();
    if results.iter().any(Option::is_none) {
        2
    } else if results.iter().all(|r| *r == Some(true)) {
        0
    } else {
        1
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn profiles_must_be_under_work() {
        let work = util::bridge().join("work");
        assert!(is_under(&work.join("release-runs").join("x"), &work));
        assert!(is_under(&work, &work));
        assert!(!is_under(&work.join("..").join("elsewhere"), &work));
        assert!(!is_under(&util::bridge().join("workshop"), &work));
        if cfg!(windows) {
            assert!(is_under(Path::new(&work.to_string_lossy().to_uppercase()), &work));
        }
    }
}
