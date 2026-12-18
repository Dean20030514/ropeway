// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python]`: build dbmcp.exe and the mailbox module (into src/dbmcp/mailbox.pyd,
//! which git ignores), run the Rust tests (`cargo test` of this side's packages), then every `tests/test_*.py`
//! against the exe with this Python (`python` on PATH) and with the Python inside each installed Blender (5.2, 5.3).
//! Exit code 0 = all passed. Starts no Blender, only its bundled interpreter: the mailbox module goes into the
//! Blender extension and must load in Blender's Python 3.13; the tests' fake apps listen through it. The tests get
//! `DBMCP_EXE` (the debug exe) and `DBMCP_XTASK` (this program, which assembles the extension for them). Adapted from
//! Ferry's xtask `check.rs` (same author, GPL-3.0-or-later).

use crate::blender::{Blenders, VERSIONS};
use crate::pyd;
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
    println!("== cargo build --package dbmcp");
    if !matches!(Command::new(&cargo).args(["build", "--package", "dbmcp"]).current_dir(&root).status(), Ok(s) if s.success()) {
        println!("FAILED: cargo build (the tests need dbmcp.exe)");
        return 1;
    }
    println!("== cargo build --package dbmcp-pyd, into src/dbmcp/{}", pyd::FILE);
    let installed = pyd::build(&root, false).and_then(|(module, _)| {
        pyd::install(&module, &root.join("src").join("dbmcp").join(pyd::FILE)).map_err(|e| format!("copying it: {e}"))
    });
    if let Err(e) = installed {
        println!("FAILED: the mailbox module (the tests need it): {e}");
        return 1;
    }
    // this side's packages, never --workspace: that would also test Ferry's and unify its dependency features into
    // ours (root plan item 56); and the code both sides share, in the root's crates\ (root plan item 57)
    let test = [
        "test", "-p", "dbmcp", "-p", "dbmcp-mailbox", "-p", "dbmcp-pyd", "-p", "mcp-xtask",
        "-p", "dazblender-sha256", "-p", "dazblender-zip", "-p", "dazblender-win", "-p", "dazblender-daz-run",
    ];
    println!("== cargo {}", test.join(" "));
    if !matches!(Command::new(&cargo).args(test).current_dir(&root).status(), Ok(s) if s.success()) {
        println!("FAILED: cargo test");
        return 1;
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
    let dbmcp = util::target_dir().join("debug").join("dbmcp.exe");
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
