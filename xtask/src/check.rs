// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python] [--require-blender]`: all of the repository's tests. First what they need is
//! built: the Python module dbb_format (`pymodule.rs`, into build/python/) and ropeway.exe. Then the Rust tests (`cargo
//! test`) of every crate, then every `tests/test_*.py` with this Python (`python` on PATH) and with the Python inside each
//! installed Blender (5.2, 5.3; `blender.rs` says where). One that failed does not stop the rest. Exit code 0 = all
//! passed.
//!
//! Starts no Blender, only its bundled interpreter: the extension's module must load in Blender's Python 3.13. A Blender
//! not found is skipped with a warning, or fails with --require-blender (CI). The Python tests get `ROPEWAY_XTASK` (this
//! program: it assembles the extension for them and makes the test data) and `ROPEWAY_EXE` (the debug ropeway.exe).
//!
//! The MCP server is a Windows program: elsewhere (CI runs on Linux) its crate is left out and said so, and the Python
//! tests that need it or its mailbox skip themselves (tests/_mailbox.py).

use crate::blender::{Blenders, VERSIONS};
use crate::pymodule;
use crate::util::{self, take_flag};
use std::path::{Path, PathBuf};
use std::process::Command;

/// The workspace's packages in groups, each tested by a cargo run of its own, never --workspace: that would unify the
/// dependency features of one group into another's (root plan item 56). dbb-format-py is the Python module: `pymodule`
/// builds it as one, and the Python tests test it.
const SERVER: [&str; 1] = ["ropeway"];
const FORMAT: [&str; 2] = ["dbb-format", "dbb-synth"];
const OTHERS: [&str; 8] = ["xtask", "dazblender-installer", "dazblender-sha256", "dazblender-zip", "dazblender-win",
    "dazblender-daz-run", "dazblender-mailbox", "dazblender-mailbox-c"];

fn cargo(args: &[&str]) -> bool {
    println!("== cargo {}", args.join(" "));
    matches!(Command::new(util::cargo()).args(args).current_dir(util::root()).status(), Ok(s) if s.success())
}

/// `cargo test` of `packages`.
fn cargo_test(packages: &[&str]) -> bool {
    let mut args = vec!["test", "--quiet"];
    for package in packages {
        args.extend(["-p", package]);
    }
    cargo(&args)
}

/// Builds what the tests need.
fn build() -> Result<(), String> {
    if cfg!(windows) && !cargo(&["build", "--package", "ropeway"]) {
        return Err("cargo build (the tests need ropeway.exe)".into());
    }
    // the Python tests need the module as this tree builds it: a fresh checkout has none, an old one is stale
    println!("== pymodule");
    let path = pymodule::build().map_err(|e| format!("pymodule (the Python tests need it): {e}"))?;
    println!("built {}", path.display());
    Ok(())
}

/// The interpreters to test with: a label, and the program (None: not found, which fails).
fn interpreters(only_this: bool, require: bool) -> Vec<(String, Option<PathBuf>)> {
    let python = util::python();
    if python.is_none() {
        println!("python not found on PATH");
    }
    let mut found = vec![("this Python".to_string(), python)];
    if only_this {
        return found;
    }
    let blenders = Blenders::here();
    for v in VERSIONS {
        let exe = blenders.python(v);
        let label = format!("Blender {v} Python");
        if exe.is_file() {
            found.push((label, Some(exe)));
        } else if require {
            println!("{label} not found at {}", exe.display());
            found.push((label, None));
        } else {
            println!("warning: {label} not found at {}; skipped", exe.display());
        }
    }
    found
}

/// The Python tests with the interpreter `exe`.
fn python_tests(label: &str, exe: &Path) -> bool {
    let version = Command::new(exe)
        .args(["-I", "-c", "import sys; print(sys.version.split()[0])"])
        .output()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default();
    println!("== {label} ({version}): {}", exe.display());
    let mut tests = Command::new(exe);
    tests.args(["-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]).current_dir(util::root());
    if let Ok(xtask) = std::env::current_exe() {
        tests.env("ROPEWAY_XTASK", xtask);
    }
    if cfg!(windows) {
        tests.env("ROPEWAY_EXE", util::target_dir().join("debug").join("ropeway.exe"));
    }
    matches!(tests.status(), Ok(s) if s.success())
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let only_this = take_flag(&mut args, "--only-this-python");
    let require = take_flag(&mut args, "--require-blender");
    if !args.is_empty() {
        println!("usage: cargo xtask check [--only-this-python] [--require-blender]");
        return 2;
    }
    if let Err(e) = build() {
        println!("FAILED: {e}");
        return 1;
    }
    let mut failed: Vec<String> = Vec::new();
    if !cfg!(windows) {
        println!("ropeway, the MCP server, is left out: it needs Windows");
    } else if !cargo_test(&SERVER) {
        failed.push("cargo test (the server)".into());
    }
    if !cargo_test(&FORMAT) {
        failed.push("cargo test (the exchange format)".into());
    }
    if !cargo_test(&OTHERS) {
        failed.push("cargo test (xtask and the other crates)".into());
    }
    for (label, exe) in &interpreters(only_this, require) {
        if !exe.as_ref().is_some_and(|exe| python_tests(label, exe)) {
            failed.push(label.clone());
        }
    }
    if failed.is_empty() {
        println!("all passed");
        0
    } else {
        println!("FAILED: {}", failed.join("; "));
        1
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;
    use std::fs;

    /// Every crate of the workspace is in one of the groups, so a new one cannot be left out of `check`.
    #[test]
    fn check_tests_every_crate_of_the_workspace() {
        let text = fs::read_to_string(util::root().join("Cargo.toml")).unwrap();
        let members = text.split_once("members = [").unwrap().1.split_once("\n]").unwrap().0;
        let mut crates = BTreeSet::new();
        for member in members.split('"').skip(1).step_by(2) {
            let manifest = fs::read_to_string(util::root().join(member).join("Cargo.toml")).unwrap();
            let name = manifest.lines().find_map(|l| l.strip_prefix("name = \"")?.strip_suffix('"')).unwrap();
            crates.insert(name.to_string());
        }
        assert!(crates.remove("dbb-format-py"), "{crates:?}"); // the Python module, tested by the Python tests
        let tested: BTreeSet<String> = SERVER.iter().chain(&FORMAT).chain(&OTHERS).map(|s| s.to_string()).collect();
        assert_eq!(crates, tested);
    }
}
