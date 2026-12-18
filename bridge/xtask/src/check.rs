// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python] [--require-blender]`: the Python module (`pymodule.rs`, plan item 29),
//! synth's samples for the Rust tests (`tests/synth_fixtures.py`, plan item 29.2), the Rust tests (`cargo test`),
//! then every `tests/test_*.py` with this Python (`python` on PATH) and with the
//! Python inside each installed Blender (5.2, 5.3). Exit code 0 = all passed. Runs no Blender, only its bundled
//! interpreter. A Blender not found is skipped with a warning, or fails with --require-blender (CI). Where Blender is:
//! `blender.rs`.

use crate::blender::{Blenders, VERSIONS};
use crate::pymodule;
use crate::util::{self, take_flag};
use std::path::PathBuf;
use std::process::Command;

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let only_this = take_flag(&mut args, "--only-this-python");
    let require = take_flag(&mut args, "--require-blender");
    if !args.is_empty() {
        println!("usage: cargo xtask check [--only-this-python] [--require-blender]");
        return 2;
    }
    let root = util::root();
    let mut failed: Vec<String> = Vec::new();

    // first: the Python tests and one Rust test (daz_plugin checks its mailbox samples with dbb_format.schema) import
    // dbb_format, which needs the module as this tree builds it (a fresh checkout has none, an old one is stale)
    println!("== pymodule");
    match pymodule::build(&root) {
        Ok(path) => println!("built {}", path.display()),
        Err(e) => {
            println!("{e}");
            println!("FAILED: pymodule (the Python tests need it)");
            return 1;
        }
    }
    // the Rust tests of crates/dbb-format read synth's samples from the workspace's target/synth-fixtures (plan item
    // 29.2, root plan item 56; synth stays Python, and so this step, until plan item 29.4)
    println!("== synth fixtures");
    let written = util::python().map(|py| {
        Command::new(py).args(["-I", "tests/synth_fixtures.py"]).current_dir(&root).status()
    });
    if !matches!(written, Some(Ok(s)) if s.success()) {
        failed.push("synth fixtures".into());
    }
    let cargo = std::env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
    println!("== cargo test");
    // this side's packages, never --workspace: that would also test DazBlenderMCP's and unify its dependency features
    // into ours (root plan item 56). dbb-format-py is the Python module: `pymodule` builds it as one, and the Python
    // tests test it
    let test = [
        "test", "-p", "bridge-xtask", "-p", "ferry-install", "-p", "dbb-mailbox", "-p", "dbb-format",
        // the code both sides share, in the root's crates\ (root plan item 57)
        "-p", "dazblender-sha256", "-p", "dazblender-zip", "-p", "dazblender-win", "-p", "dazblender-daz-run",
        "--quiet",
    ];
    match Command::new(&cargo).args(test).current_dir(&root).status() {
        Ok(s) if s.success() => {}
        _ => failed.push("cargo test".into()),
    }

    let mut interpreters: Vec<(String, Option<PathBuf>)> = vec![("this Python".into(), util::python())];
    if !only_this {
        let blenders = Blenders::here();
        for v in VERSIONS {
            let exe = blenders.python(v);
            if exe.is_file() {
                interpreters.push((format!("Blender {v} Python"), Some(exe)));
            } else if require {
                println!("Blender {v} Python not found at {}", exe.display());
                interpreters.push((format!("Blender {v} Python"), None));
            } else {
                println!("warning: Blender {v} Python not found at {}; skipped", exe.display());
            }
        }
    }
    for (label, exe) in interpreters {
        let Some(exe) = exe else {
            if label == "this Python" {
                println!("python not found on PATH");
            }
            failed.push(label);
            continue;
        };
        let version = Command::new(&exe)
            .args(["-I", "-c", "import sys; print(sys.version.split()[0])"])
            .output()
            .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
            .unwrap_or_default();
        println!("== {label} ({version}): {}", exe.display());
        let status = Command::new(&exe)
            .args(["-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"])
            .current_dir(&root)
            .status();
        if !matches!(status, Ok(s) if s.success()) {
            failed.push(label);
        }
    }
    if failed.is_empty() {
        println!("all passed");
        0
    } else {
        println!("FAILED: {}", failed.join(", "));
        1
    }
}
