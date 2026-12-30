// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept ...`: the live acceptances, in Blender, Daz Studio or of the installer.
//! - `accept blender|daz <item> [options]`, here: the tools AI assistants call, a plan item's checks each (mcp plan item
//!   37: the Rust drivers that replaced tests/blender/accept_*.py, tests/daz/accept_*.py and
//!   tests/install/accept_item6.py). The command and isolation of each: docs/ai/agents/acceptance-ai.md.
//! - `accept <name> [options]`, in `transfer/`: what moves content between Daz Studio and Blender.
//! - `accept install`, in `install/`: the release package.
//!
//! Each is heavy: one at a time, never in a subagent. Exit code 0 = every check passed, 2 = it could not start.

mod blender102;
mod blender11;
mod blender13;
mod blender22;
mod blender29;
mod blender3;
mod blender46;
mod blender51;
mod blender4b;
mod blender5;
mod blender5a;
mod blender5b;
mod blender5c;
mod blender5d;
mod blender9a;
mod daz;
mod daz104;
mod daz12;
mod daz13;
mod daz19;
mod daz22;
mod daz25;
mod daz29d;
mod daz2;
mod daz33;
mod daz34;
mod daz4a;
mod daz51;
mod daz5a;
mod daz5b;
mod daz5c;
mod daz5d;
mod daz9b;
mod install;
mod scene;
mod transfer;

use crate::live::blender::blender_exe;
use crate::util;
use std::process::Command;

pub const USAGE: &str = "usage: cargo xtask accept blender|daz <item> [options]: the tools AI assistants call
       cargo xtask accept install [--zip <release zip>] [--only fresh,window] [--no-daz] [--keep]
      root plan item 72: the release zip installed, used, repaired and removed
  blender 3 [--only window,background] [--versions 5.2,5.3]
      plan item 3: the Blender tools against what Blender reads itself (rules B1-B5, M13, S9, S11)
  blender 4b [--only window,background] [--versions 5.2,5.3]
      plan item 4b: the tools that change a scene, each undone in one step (rules B2, B6-B12, S9)
  blender 5a [--package <folder>] [--versions 5.2,5.3]
      plan item 5a: import_daz_package of a Daz package, its cameras, lights and world (rules B13, S9)
  blender 5b [--package <folder>] [--versions 5.2,5.3]
      plan item 5b: export_to_daz of clothing, a morph and pose, a baked displacement (rules B14, S9, S10)
  blender 5c [--package <pkg-anim folder>] [--versions 5.2,5.3]
      plan item 5c: import_daz_package of Daz's animation and the scene's timeline (rules B13, S9)
  blender 5d [--package <pkg-anim folder>] [--versions 5.2,5.3]
      plan item 5d: export_to_daz of the animation as a keyed pose preset (rules B14, S9)
  blender 9a [--only window,background] [--versions 5.2,5.3]
      plan item 9a: set_world, export_file, save_file, delete_objects and the confirmation (rules B15-B18, S16)
  blender 11 [--versions 5.2,5.3] [--seconds 90]
      plan item 11: a Cycles render past 50 s answers a job, wait_for_job gives its result (rule S17, B2, B11)
  blender 13 [--only window,background] [--versions 5.2,5.3]
      plan item 13: set_keyframes, read back through bpy and undone in one step (rule B19, with B3, B6, B8)
  blender 22 [--only window,background] [--versions 5.2,5.3]
      plan item 22: set_modifiers and edit_shader, read back through bpy and undone in one step (rules B20, B21, S16)
  blender 29 [--versions 5.2,5.3]
      plan item 29: notes after code that loads a file, and on a Blender that restarted (rules B5, S21)
  blender 46 [--only window,background] [--versions 5.2,5.3]
      plan item 46: a long Cycles render runs in a child Blender and stops when asked (rules B11, M17, S12, S17)
  blender 51 [--package <folder>] [--versions 5.2,5.3]
      plan item 51: apply_motion of a Mixamo BVH onto Genesis 9 against the transfer directly (rules B22, B14)
  blender 102 [--package <folder>] [--versions 5.2,5.3]
      root plan item 102: a figure's sliders through the tools, and update_figure of the same figure (rules B23, B13)
  daz 2 [--only tools,raw,off,modal,cursor] [--repo-scripts]
      plan item 2: the plugin's listening side and read tools in isolated Daz Studio instances (rules D1-D5, M7-M15)
  daz 4a [--repo-scripts]
      plan item 4a: search, load, change, create, frame and render in Daz, each undone in one step (rules D6-D10, S15)
  daz 5a [--only main,missing,cameras] [--repo-scripts]
      plan item 5a, Daz side: export_to_blender against the transfer's own export, its cameras and lights (D11)
  daz 5b [--only main,missing] [--handoff <file>] [--repo-scripts]
      plan item 5b, Daz side: load_from_blender of the packages Blender sent, each undone in one step (D12)
  daz 5c [--repo-scripts]
      plan item 5c, Daz side: export_to_blender with the animation and the timeline (D11)
  daz 5d [--handoff <file>] [--repo-scripts]
      plan item 5d, Daz side: load_from_blender of Blender's animation, the timeline and undo (D12)
  daz 9b [--repo-scripts]
      plan item 9b: set_environment, export_file, save_scene and delete_nodes, every guard of the confirmation (S16)
  daz 12 [--blender 5.2|5.3] [--repo-scripts]
      plan item 12: send_to_blender and send_to_daz with both programs open, against the two steps (rule S18)
  daz 13
      plan item 13, Daz side: set_keyframes against the keys Daz reads, each call undone in one step (rule D17)
  daz 19 [--versions 5.2,5.3]
      plan item 19: clothing sent alone attaches in Blender, dForce caches go out, two Blenders at once (D11, B13)
  daz 22 [--repo-scripts]
      plan item 22, Daz side: find_properties, its addresses in set_properties and set_keyframes, set_surface (D18, D19)
  daz 25 [--blender 5.2|5.3] [--repo-scripts]
      plan item 25: pose and slider updates through send_to_blender, each undone in Blender (rules D11, B13, S18)
  daz 29d [--repo-scripts]
      plan item 29d: an Iray render past 50 s answers a job; stopping it, and a cancelled call's (rules D2, M17, S12, S17)
  daz 33 [--blender 5.2|5.3] [--repo-scripts]
      plan item 33: shape groups to Blender, the shape back to Daz and a pose update after it (D11, D12, B14)
  daz 34 [--blender 5.2|5.3] [--repo-scripts]
      plan item 34: Blender's cameras to Daz, with a figure and alone; a failed load puts them back (B14, D12)
  daz 51 [--handoff <file>] [--repo-scripts]
      plan item 51, Daz side: load_from_blender of the motion Blender applied, the timeline and undo (D12)
  daz 104 [--repo-scripts]
      root plan item 104: set_parent and save_pose through the plugin, with the confirmation (rules D20, D21, S16)
  daz-check <item> <run folder>
      the check daz-run starts with --then-check while Daz Studio is open (not run by hand)";

pub fn main(args: &[String]) -> u8 {
    match args {
        [name, rest @ ..] if name == "install" => return install::main(rest.to_vec()),
        [name, rest @ ..] if name == "install-window" => return install::window_main(rest.to_vec()),
        _ => {}
    }
    if let [program, item, rest @ ..] = args
        && let Some(run) = ai(program, item)
    {
        // a daz-check runs inside a Daz run of an acceptance that built it
        return if program == "daz-check" || server_built() { run(rest.to_vec()) } else { 2 };
    }
    match args.first().map(String::as_str) {
        None | Some("blender" | "daz") => {
            println!("{USAGE}\n\n{}", transfer::USAGE);
            2
        }
        Some(_) => transfer::main(args),
    }
}

/// ropeway.exe as this tree's sources have it, which these acceptances start: an old one once failed `accept daz 2` for a
/// message changed since (root plan item 152). Nothing is built when ROPEWAY_EXE names the one to use.
fn server_built() -> bool {
    if util::env_nonempty("ROPEWAY_EXE").is_some() {
        return true;
    }
    let build = Command::new(util::cargo()).args(["build", "--quiet", "--package", "ropeway"]).current_dir(util::root()).status();
    let built = matches!(build, Ok(s) if s.success());
    if !built {
        println!("ropeway.exe could not be built, so nothing was started");
    }
    built
}

/// The driver of the AI tools' acceptance `item` in `program` (blender, daz), or its check for a Daz run (daz-check).
fn ai(program: &str, item: &str) -> Option<fn(Vec<String>) -> u8> {
    Some(match (program, item) {
        ("blender", "3") => blender3::main,
        ("blender", "4b") => blender4b::main,
        ("blender", "5a") => blender5a::main,
        ("blender", "5b") => blender5b::main,
        ("blender", "5c") => blender5c::main,
        ("blender", "5d") => blender5d::main,
        ("blender", "9a") => blender9a::main,
        ("blender", "11") => blender11::main,
        ("blender", "13") => blender13::main,
        ("blender", "22") => blender22::main,
        ("blender", "29") => blender29::main,
        ("blender", "46") => blender46::main,
        ("blender", "51") => blender51::main,
        ("blender", "102") => blender102::main,
        ("daz", "2") => daz2::main,
        ("daz-check", "2") => daz2::check_main,
        ("daz", "4a") => daz4a::main,
        ("daz-check", "4a") => daz4a::check_main,
        ("daz", "5a") => daz5a::main,
        ("daz-check", "5a") => daz5a::check_main,
        ("daz", "5b") => daz5b::main,
        ("daz-check", "5b") => daz5b::check_main,
        ("daz", "5c") => daz5c::main,
        ("daz-check", "5c") => daz5c::check_main,
        ("daz", "5d") => daz5d::main,
        ("daz-check", "5d") => daz5d::check_main,
        ("daz", "9b") => daz9b::main,
        ("daz-check", "9b") => daz9b::check_main,
        ("daz", "104") => daz104::main,
        ("daz-check", "104") => daz104::check_main,
        ("daz", "12") => daz12::main,
        ("daz-check", "12") => daz12::check_main,
        ("daz", "13") => daz13::main,
        ("daz-check", "13") => daz13::check_main,
        ("daz", "19") => daz19::main,
        ("daz-check", "19") => daz19::check_main,
        ("daz", "22") => daz22::main,
        ("daz-check", "22") => daz22::check_main,
        ("daz", "25") => daz25::main,
        ("daz-check", "25") => daz25::check_main,
        ("daz", "29d") => daz29d::main,
        ("daz-check", "29d") => daz29d::check_main,
        ("daz", "33") => daz33::main,
        ("daz-check", "33") => daz33::check_main,
        ("daz", "34") => daz34::main,
        ("daz-check", "34") => daz34::check_main,
        ("daz", "51") => daz51::main,
        ("daz-check", "51") => daz51::check_main,
        ("daz-check", "install") => install::check_main,
        _ => return None,
    })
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
    let only = list(&mut args, "--only", &["window", "background"]).map_err(said)?;
    Ok((only, blender_versions(args)?))
}

/// `--versions 5.2,5.3` of a Blender acceptance, every version installed, no other option left; else the exit code 2,
/// said.
pub fn blender_versions(mut args: Vec<String>) -> Result<Vec<String>, u8> {
    let versions = list(&mut args, "--versions", &["5.2", "5.3"]).map_err(said)?;
    if leftover(&args) {
        return Err(2);
    }
    let missing: Vec<&String> = versions.iter().filter(|v| !blender_exe(v).is_file()).collect();
    if let Some(first) = missing.first() {
        let names: Vec<&str> = missing.iter().map(|v| v.as_str()).collect();
        println!("Blender {} not found: {}", names.join(", "), blender_exe(first).display());
        return Err(2);
    }
    Ok(versions)
}

fn said(e: String) -> u8 {
    println!("{e}");
    2
}

/// Options left over: say which and give the usage.
pub fn leftover(args: &[String]) -> bool {
    if args.is_empty() {
        return false;
    }
    println!("unknown options {args:?}\n{USAGE}");
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_daz_check_goes_to_the_side_that_has_it() {
        // both kinds of Daz run start their checks as `accept daz-check <name>`: no name may be both's
        for item in ["2", "4a", "5a", "13", "25", "51", "install"] {
            assert!(ai("daz-check", item).is_some() && !transfer::has_check(item), "{item}");
        }
        for name in ["load-g9", "link-g9", "undo-clothing", "scale"] {
            assert!(ai("daz-check", name).is_none() && transfer::has_check(name), "{name}");
        }
    }

    #[test]
    fn an_unknown_item_starts_nothing() {
        let run = |args: &[&str]| main(&args.iter().map(|a| a.to_string()).collect::<Vec<_>>());
        assert_eq!((run(&[]), run(&["blender"]), run(&["daz", "99"]), run(&["nothing"])), (2, 2, 2, 2));
        // every item the usage lists is there
        for line in USAGE.lines().filter_map(|l| l.strip_prefix("  ")).filter(|l| !l.starts_with(' ')) {
            let mut words = line.split_whitespace();
            if let (Some(program @ ("blender" | "daz")), Some(item)) = (words.next(), words.next()) {
                assert!(ai(program, item).is_some(), "{line}");
            }
        }
    }

    /// The table "Which acceptance to run after a change to a tool" has every tool of each program and no other, and
    /// names items that exist.
    #[test]
    fn every_tool_has_its_acceptance() {
        let path = util::root().join("docs").join("ai").join("agents").join("acceptance-ai.md");
        let text = std::fs::read_to_string(path).unwrap();
        let rows: Vec<Vec<&str>> = text.lines().filter(|l| l.starts_with("| `"))
            .map(|l| l.trim_matches('|').split('|').map(str::trim).collect()).collect();
        for (column, app) in [(1, "daz"), (2, "blender")] {
            let mut listed: Vec<&str> =
                rows.iter().filter(|r| !r[column].is_empty()).map(|r| r[0].trim_matches('`')).collect();
            let tools = crate::catalog::tools(app);
            let mut tools: Vec<&str> = tools.iter().map(|t| t["name"].as_str().unwrap()).collect();
            listed.sort_unstable();
            tools.sort_unstable();
            assert_eq!(listed, tools, "{app}");
            for item in rows.iter().flat_map(|r| r[column].split(", ")).filter(|i| !i.is_empty()) {
                let (program, item) = item.split_once(' ').unwrap_or((app, item));
                assert!(ai(program, item).is_some(), "accept {program} {item}");
            }
        }
    }
}
