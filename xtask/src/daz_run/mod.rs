// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run --script <file.dsa> ...`: run one DAZ Script in an isolated Daz Studio 6 instance and clean up
//! after it, for the side whose folder it is run in. The driver is `crates/daz-run` (root plan item 57); what each side
//! adds (its instance prefix, options and environment) is in `mcp.rs` and `bridge.rs`.

use crate::side::{self, Side};

mod bridge;
#[cfg(windows)]
mod mcp;

pub fn main(args: &[String]) -> u8 {
    let side = match side::one("daz-run") {
        Ok(side) => side,
        Err(code) => return code,
    };
    let driver = match side {
        #[cfg(windows)]
        Side::Mcp => &mcp::SIDE,
        #[cfg(not(windows))]
        Side::Mcp => return 2, // side::one has refused it
        Side::Bridge => &bridge::SIDE,
    };
    daz_run::main(driver, &side.root(), args)
}
