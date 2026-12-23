// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Which side of the repository a command works on, for the commands both sides have (check, build-blender-ext,
//! build-daz-plugin, build-release, daz-run; root plan item 68.2): the one whose folder it is run in, `mcp\` or
//! `bridge\`. Run anywhere else, the repository root above all, it does both, mcp first; daz-run needs one side.
//!
//! mcp's part of this program is Windows only: elsewhere (CI runs on Linux) the root's commands leave mcp out and say
//! so.

use crate::util;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Side {
    /// DazBlenderMCP
    Mcp,
    /// DazBlenderBridge (Ferry)
    Bridge,
}

impl Side {
    pub const ALL: [Side; 2] = [Side::Mcp, Side::Bridge];

    pub fn folder(self) -> &'static str {
        match self {
            Side::Mcp => "mcp",
            Side::Bridge => "bridge",
        }
    }

    pub fn root(self) -> PathBuf {
        util::root().join(self.folder())
    }
}

/// The side whose folder `folder` is or is in.
fn of(folder: &Path) -> Option<Side> {
    let real = |p: &Path| fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf());
    let folder = real(folder);
    Side::ALL.into_iter().find(|side| folder.starts_with(real(&side.root())))
}

fn here() -> Option<Side> {
    of(&std::env::current_dir().unwrap_or_default())
}

/// What a command run in the folder of `here` (None: of neither) does on this platform, and what to say about it.
fn chosen(here: Option<Side>, windows: bool) -> (Vec<Side>, Option<&'static str>) {
    match here {
        Some(Side::Mcp) if !windows => (Vec::new(), Some("mcp's tools need Windows")),
        Some(side) => (vec![side], None),
        None if windows => (Side::ALL.to_vec(), None),
        None => (vec![Side::Bridge], Some("mcp is left out: its tools need Windows")),
    }
}

/// The sides this run is for; Err(2), said, when there is none.
pub fn sides() -> Result<Vec<Side>, u8> {
    let (sides, note) = chosen(here(), cfg!(windows));
    if let Some(note) = note {
        println!("{note}");
    }
    if sides.is_empty() { Err(2) } else { Ok(sides) }
}

/// Runs `command` for each side this run is for, one after the other, also after one failed; the first exit code that
/// is not 0.
pub fn each(command: impl Fn(Side) -> u8) -> u8 {
    let sides = match sides() {
        Ok(sides) => sides,
        Err(code) => return code,
    };
    let mut code = 0;
    for side in &sides {
        if sides.len() > 1 {
            println!("== {}", side.folder());
        }
        let done = command(*side);
        code = if code == 0 { done } else { code };
    }
    code
}

/// The one side `command` is run for; Err(2), said, outside both folders.
pub fn one(command: &str) -> Result<Side, u8> {
    let here = here();
    if here.is_none() {
        println!("cargo xtask {command}: run it in mcp\\ or bridge\\, whose instances and settings it uses");
        return Err(2);
    }
    sides().map(|sides| sides[0])
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_folder_says_the_side() {
        for side in Side::ALL {
            assert!(side.root().is_dir(), "{}", side.root().display());
            assert_eq!(of(&side.root()), Some(side));
            assert_eq!(of(&side.root().join("tests")), Some(side));
        }
        assert_eq!(of(&util::root()), None);
        assert_eq!(of(&util::root().join("xtask")), None);
        assert_eq!(of(&std::env::temp_dir()), None);
        if cfg!(windows) {
            let upper = Side::Mcp.root().to_string_lossy().to_uppercase();
            assert_eq!(of(Path::new(&upper)), Some(Side::Mcp), "{upper}");
        }
    }

    #[test]
    fn a_side_does_its_own_and_the_root_both() {
        assert_eq!(chosen(Some(Side::Mcp), true), (vec![Side::Mcp], None));
        assert_eq!(chosen(Some(Side::Bridge), true), (vec![Side::Bridge], None));
        assert_eq!(chosen(None, true), (vec![Side::Mcp, Side::Bridge], None));
        assert_eq!(chosen(Some(Side::Bridge), false), (vec![Side::Bridge], None));
        // Linux: Ferry's alone, and said so; in mcp\ nothing, which must not look like a pass
        let (sides, note) = chosen(None, false);
        assert_eq!(sides, [Side::Bridge]);
        assert!(note.is_some_and(|n| n.contains("left out")), "{note:?}");
        let (sides, note) = chosen(Some(Side::Mcp), false);
        assert!(sides.is_empty() && note.is_some());
    }
}
