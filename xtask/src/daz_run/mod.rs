// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask daz-run ai|transfer --script <file.dsa> ...`: run one DAZ Script in an isolated Daz Studio 6 instance
//! and clean up after it. The driver is `crates/daz-run` (root plan item 57); the two kinds of run differ in the
//! instance's prefix, the options and the environment Daz gets: `ai.rs` for the tools AI assistants call, `transfer.rs`
//! for what moves content between Daz Studio and Blender.

use crate::util;

#[cfg(windows)]
mod ai;
mod transfer;

pub fn main(args: &[String]) -> u8 {
    let kind = match args.first().map(String::as_str) {
        #[cfg(windows)]
        Some("ai") => &ai::KIND,
        Some("transfer") => &transfer::KIND,
        _ => {
            println!("usage: cargo xtask daz-run ai|transfer --script <file.dsa> [options]");
            return 2;
        }
    };
    daz_run::main(kind, &util::root(), &args[1..])
}
