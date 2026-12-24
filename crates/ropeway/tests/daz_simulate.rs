// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `daz/scripts/dbb_simulate.js`, which runs dForce for the transfer and for export_to_blender (rule D11), under Node
//! with stand-ins for Daz Studio's objects: `tests/daz_simulate.js`. Without Node the test says so and passes.

use std::path::Path;
use std::process::Command;

#[test]
fn what_a_live_run_cannot_make_happen() {
    let script = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests/daz_simulate.js");
    let Ok(done) = Command::new("node").arg(&script).output() else {
        println!("node is not on PATH: skipped");
        return;
    };
    let said = format!("{}{}", String::from_utf8_lossy(&done.stdout), String::from_utf8_lossy(&done.stderr));
    assert!(done.status.success(), "{said}");
    assert_eq!(said.lines().filter(|l| l.starts_with("ok ")).count(), 11, "{said}");
}
