// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The transfer's Daz scripts, which the AI tools use too (rules D11 and D12), under Node with stand-ins for Daz Studio's
//! objects: `daz/scripts/dbb_simulate.js`, which runs dForce (`tests/daz_simulate.js`), and the export, the load, the
//! mailbox link and the dialogs around it (`tests/daz_transfer.js`). Without Node a test says so and passes.

use std::path::Path;
use std::process::Command;

#[test]
fn dforce() {
    passes("daz_simulate.js", 14);
}

#[test]
fn transfer() {
    passes("daz_transfer.js", 16);
}

/// `tests/<name>` passes with this many cases.
fn passes(name: &str, cases: usize) {
    let script = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests").join(name);
    let Ok(done) = Command::new("node").arg(&script).output() else {
        println!("node is not on PATH: skipped");
        return;
    };
    let said = format!("{}{}", String::from_utf8_lossy(&done.stdout), String::from_utf8_lossy(&done.stderr));
    assert!(done.status.success(), "{said}");
    assert_eq!(said.lines().filter(|l| l.starts_with("ok ")).count(), cases, "{said}");
}
