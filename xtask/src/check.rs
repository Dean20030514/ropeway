// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python] [--require-blender]`: all of a side's tests, at the repository root both
//! sides'. First what the tests need is built: mcp's dbmcp.exe and mailbox module (into src/dbmcp/mailbox.pyd), Ferry's
//! Python module (`pymodule.rs`, into src/); git ignores both. Then the Rust tests (`cargo test`) of the side's packages,
//! of this program and of crates/, then every `tests/test_*.py` of the side with this Python (`python` on PATH) and with
//! the Python inside each installed Blender (5.2, 5.3; `blender.rs` says where). One that failed does not stop the rest.
//! Exit code 0 = all passed.
//!
//! Starts no Blender, only its bundled interpreter: the extensions and their modules must load in Blender's Python 3.13.
//! A Blender not found is skipped with a warning, or fails with --require-blender (CI). The Python tests get
//! `ROPEWAY_XTASK` (this program: it assembles mcp's extension for them and makes Ferry's test data) and `ROPEWAY_EXE`
//! (the debug dbmcp.exe).

use crate::blender::{Blenders, VERSIONS};
use crate::pymodule;
use crate::side::{self, Side};
use crate::util::{self, take_flag};
use std::path::{Path, PathBuf};
use std::process::Command;

/// A side's packages, and those of neither side. Each group is tested by a cargo run of its own, never --workspace: that
/// would unify the dependency features of one group into another's (root plan item 56). dbb-format-py is the Python
/// module: `pymodule` builds it as one, and the Python tests test it.
const MCP: [&str; 3] = ["dbmcp", "dbmcp-mailbox", "dbmcp-pyd"];
const BRIDGE: [&str; 4] = ["ferry-install", "dbb-mailbox", "dbb-format", "dbb-synth"];
const SHARED: [&str; 5] = ["xtask", "dazblender-sha256", "dazblender-zip", "dazblender-win", "dazblender-daz-run"];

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

/// Builds what the side's tests need.
fn build(side: Side) -> Result<(), String> {
    match side {
        #[cfg(windows)]
        Side::Mcp => {
            use crate::pyd;
            if !cargo(&["build", "--package", "dbmcp"]) {
                return Err("cargo build (the tests need dbmcp.exe)".into());
            }
            println!("== cargo build --package dbmcp-pyd, into src/dbmcp/{}", pyd::FILE);
            let dest = side.root().join("src").join("dbmcp").join(pyd::FILE);
            pyd::build(&side.root(), false)
                .and_then(|(module, _)| pyd::install(&module, &dest).map_err(|e| format!("copying it: {e}")))
                .map_err(|e| format!("the mailbox module (the tests need it): {e}"))
        }
        #[cfg(not(windows))]
        Side::Mcp => Err("mcp's tests need Windows".into()),
        // the Python tests and one Rust test (daz_plugin checks its mailbox samples with dbb_format's schema) need the
        // module as this tree builds it: a fresh checkout has none, an old one is stale
        Side::Bridge => {
            println!("== pymodule");
            let path = pymodule::build(&side.root()).map_err(|e| format!("pymodule (the Python tests need it): {e}"))?;
            println!("built {}", path.display());
            Ok(())
        }
    }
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

/// The side's Python tests with the interpreter `exe`.
fn python_tests(side: Side, label: &str, exe: &Path) -> bool {
    let version = Command::new(exe)
        .args(["-I", "-c", "import sys; print(sys.version.split()[0])"])
        .output()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default();
    println!("== {}, {label} ({version}): {}", side.folder(), exe.display());
    let mut tests = Command::new(exe);
    tests.args(["-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]).current_dir(side.root());
    if let Ok(xtask) = std::env::current_exe() {
        tests.env("ROPEWAY_XTASK", xtask);
    }
    if side == Side::Mcp {
        tests.env("ROPEWAY_EXE", util::target_dir().join("debug").join("dbmcp.exe"));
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
    let sides = match side::sides() {
        Ok(sides) => sides,
        Err(code) => return code,
    };
    for side in &sides {
        if let Err(e) = build(*side) {
            println!("FAILED: {e}");
            return 1;
        }
    }
    let mut failed: Vec<String> = Vec::new();
    for side in &sides {
        let packages: &[&str] = match side {
            Side::Mcp => &MCP,
            Side::Bridge => &BRIDGE,
        };
        if !cargo_test(packages) {
            failed.push(format!("cargo test ({})", side.folder()));
        }
    }
    if !cargo_test(&SHARED) {
        failed.push("cargo test (xtask and crates)".into());
    }
    let interpreters = interpreters(only_this, require);
    for side in &sides {
        for (label, exe) in &interpreters {
            if !exe.as_ref().is_some_and(|exe| python_tests(*side, label, exe)) {
                failed.push(format!("{}, {label}", side.folder()));
            }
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
        let tested: BTreeSet<String> = MCP.iter().chain(&BRIDGE).chain(&SHARED).map(|s| s.to_string()).collect();
        assert_eq!(crates, tested);
    }
}
