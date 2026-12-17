// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept <side> <item> [options]`: a plan item's live acceptance in Blender, Daz Studio or the
//! installer (plan item 37: the Rust drivers replacing tests/blender/accept_*.py, tests/daz/accept_*.py and
//! tests/install/accept_item6.py, batch by batch). Each is heavy: one at a time, never in a subagent. The command and
//! isolation of each: docs/ai/agents/acceptance.md. Exit code 0 = every check passed, 2 = it could not start.

mod blender3;
mod blender4b;
mod blender46;
mod scene;

use crate::live::blender::blender_exe;
use crate::util;

pub const USAGE: &str = "usage: cargo xtask accept <side> <item> [options]
  blender 3 [--only window,background] [--versions 5.2,5.3]
      plan item 3: the Blender tools against what Blender reads itself (rules B1-B5, M13, S9, S11)
  blender 4b [--only window,background] [--versions 5.2,5.3]
      plan item 4b: the tools that change a scene, each undone in one step (rules B2, B6-B12, S9)
  blender 46 [--only window,background] [--versions 5.2,5.3]
      plan item 46: a long Cycles render runs in a child Blender and stops when asked (rules B11, M17, S12, S17)";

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
        ("blender", "4b") => blender4b::main,
        ("blender", "46") => blender46::main,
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

/// `--only window,background` and `--versions 5.2,5.3` of a Blender acceptance, every version installed; else the
/// exit code 2 (a bad option, or a Blender that is not there), said.
pub fn blender_options(mut args: Vec<String>) -> Result<(Vec<String>, Vec<String>), u8> {
    let parsed = list(&mut args, "--only", &["window", "background"])
        .and_then(|only| Ok((only, list(&mut args, "--versions", &["5.2", "5.3"])?)));
    let (only, versions) = parsed.map_err(|e| {
        println!("{e}");
        2u8
    })?;
    if leftover(&args) {
        return Err(2);
    }
    let missing: Vec<&String> = versions.iter().filter(|v| !blender_exe(v).is_file()).collect();
    if let Some(first) = missing.first() {
        let names: Vec<&str> = missing.iter().map(|v| v.as_str()).collect();
        println!("Blender {} not found: {}", names.join(", "), blender_exe(first).display());
        return Err(2);
    }
    Ok((only, versions))
}

/// Options left over: say which and give the usage.
pub fn leftover(args: &[String]) -> bool {
    if args.is_empty() {
        return false;
    }
    println!("unknown options {args:?}\n{USAGE}");
    true
}
