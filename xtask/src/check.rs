// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python]`: build dbmcp.exe, run the Rust tests (`cargo test --workspace`), then
//! every `tests/test_*.py` against the exe with this Python (`python` on PATH) and with the Python inside each
//! installed Blender (5.2, 5.3). Exit code 0 = all passed. Starts no Blender, only its bundled interpreter: the
//! mailbox code goes into the Blender extension and must run on Blender's Python 3.13; the tests' fake apps listen
//! through it. The tests get `DBMCP_EXE` (the debug exe) and `DBMCP_XTASK` (this program, which assembles the
//! extension for them). Adapted from Ferry's xtask `check.rs` (same author, GPL-3.0-or-later).

use crate::blender::{Blenders, VERSIONS};
use crate::util::{self, take_flag};
use std::path::PathBuf;
use std::process::Command;

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let only_this = take_flag(&mut args, "--only-this-python");
    if !args.is_empty() {
        println!("usage: cargo xtask check [--only-this-python]");
        return 2;
    }
    let root = util::root();
    let cargo = std::env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
    for step in [&["build", "--package", "dbmcp"][..], &["test", "--workspace"][..]] {
        println!("== cargo {}", step.join(" "));
        if !matches!(Command::new(&cargo).args(step).current_dir(&root).status(), Ok(s) if s.success()) {
            println!("FAILED: cargo {} (the tests need dbmcp.exe)", step[0]);
            return 1;
        }
    }

    let mut interpreters: Vec<(String, Option<PathBuf>)> = vec![("this Python".into(), util::python())];
    if !only_this {
        let blenders = Blenders::here();
        for v in VERSIONS {
            let exe = blenders.python(v);
            if exe.is_file() {
                interpreters.push((format!("Blender {v} Python"), Some(exe)));
            } else {
                println!("warning: Blender {v} Python not found at {}; skipped", exe.display());
            }
        }
    }
    let dbmcp = root.join("build").join("rust").join("debug").join("dbmcp.exe");
    let xtask = std::env::current_exe().unwrap_or_default();
    let mut failed: Vec<String> = Vec::new();
    for (label, exe) in interpreters {
        let Some(exe) = exe else {
            println!("python not found on PATH");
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
            .env("DBMCP_EXE", &dbmcp)
            .env("DBMCP_XTASK", &xtask)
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
