// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept <side> <item> [options]`: a plan item's live acceptance in Blender, Daz Studio or the
//! installer (plan item 37: the Rust drivers replacing tests/blender/accept_*.py, tests/daz/accept_*.py and
//! tests/install/accept_item6.py, batch by batch). Each is heavy: one at a time, never in a subagent. The command and
//! isolation of each: docs/ai/agents/acceptance.md. Exit code 0 = every check passed, 2 = it could not start.

mod blender3;

use crate::util;

pub const USAGE: &str = "usage: cargo xtask accept <side> <item> [options]
  blender 3 [--only window,background] [--versions 5.2,5.3]
      plan item 3: the Blender tools against what Blender reads itself (rules B1-B5, M13, S9, S11)";

pub fn main(args: &[String]) -> u8 {
    let (side, item, rest) = match args {
        [side, item, rest @ ..] => (side.as_str(), item.as_str(), rest.to_vec()),
        _ => {
            println!("{USAGE}");
            return 2;
        }
    };
    let run = match (side, item) {
        ("blender", "3") => blender3::main,
        _ => {
            println!("{USAGE}");
            return 2;
        }
    };
    run(rest)
}

/// `--<name> a,b`: the comma-separated values, else `default`.
pub fn list(args: &mut Vec<String>, name: &str, default: &[&str]) -> Result<Vec<String>, String> {
    Ok(match util::take_value(args, name)? {
        Some(v) => v.split(',').map(str::to_string).collect(),
        None => default.iter().map(|s| s.to_string()).collect(),
    })
}

/// Options left over: say which and give the usage.
pub fn leftover(args: &[String]) -> bool {
    if args.is_empty() {
        return false;
    }
    println!("unknown options {args:?}\n{USAGE}");
    true
}
