// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-blender-ext [--out <folder>] [--zip]`: assemble the Blender extension, blender/dazblender_mcp
//! plus the parts of src/dbmcp it imports.
//!   default: writes <out>/dazblender_mcp/ (default out: build/), the folder Blender loads. Blender's own build skips
//!            symbolic links, so the dbmcp modules are copied, never linked.
//!   --zip:   also runs `blender --command extension validate` and `... build` (Blender 5.3, a throwaway profile and
//!            its own TEMP/TMP) into dist/ (heavy: starts Blender).
//! Exit code 0 = done. Tests run it with `--out` (tests/_support.py `assemble_extension`), the Blender scene scripts
//! of the live checks too. Adapted from Ferry's `tools/build_blender_ext.py` (same author, GPL-3.0-or-later).

use crate::blender::Blenders;
use crate::util::{self, TempDir, copy_tree, take_flag, take_value};
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

pub const EXT_ID: &str = "dazblender_mcp";
/// What the extension takes from src/dbmcp: bpy-free, Python 3.13 (AGENTS.md).
pub const MODULES: [&str; 4] = ["__init__.py", "records.py", "mailbox.py", "pyrun.py"];

/// shutil.ignore_patterns("__pycache__", "*.pyc"), case ignored as fnmatch does on Windows.
fn cache(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc")
}

/// Writes <out>/dazblender_mcp from `root` and returns its path.
pub fn assemble(root: &Path, out: &Path) -> io::Result<PathBuf> {
    let dest = out.join(EXT_ID);
    if dest.is_dir() {
        fs::remove_dir_all(&dest)?;
    }
    copy_tree(&root.join("blender").join(EXT_ID), &dest, &cache)?;
    fs::create_dir_all(dest.join("dbmcp"))?;
    for name in MODULES {
        fs::copy(root.join("src").join("dbmcp").join(name), dest.join("dbmcp").join(name))?;
    }
    Ok(dest)
}

/// Validates and builds the zip of the assembled extension `dest` into `dist` with Blender 5.3; Err(exit code).
fn zip(dest: &Path, dist: &Path) -> Result<(), u8> {
    let blender = Blenders::here().executable("5.3");
    if !blender.is_file() {
        println!("Blender 5.3 not found at {}", blender.display());
        return Err(2);
    }
    let fail = |what: &str, e: io::Error| {
        println!("{what}: {e}");
        Err(1)
    };
    if let Err(e) = fs::create_dir_all(dist) {
        return fail(&dist.display().to_string(), e);
    }
    let tmp = match TempDir::new("dbmcp-blender-") {
        Ok(t) => t,
        Err(e) => return fail("no temporary folder", e),
    };
    // never the user's own Blender profile, and no quit.blend or autosave in the system temp folder (AGENTS.md)
    let (profile, temp) = (tmp.path().join("profile"), tmp.path().join("temp"));
    for folder in [&profile, &temp] {
        if let Err(e) = fs::create_dir_all(folder) {
            return fail(&folder.display().to_string(), e);
        }
    }
    let steps: [Vec<&std::ffi::OsStr>; 2] = [
        vec!["validate".as_ref(), dest.as_os_str()],
        vec!["build".as_ref(), "--source-dir".as_ref(), dest.as_os_str(), "--output-dir".as_ref(), dist.as_os_str()],
    ];
    for step in steps {
        let status = Command::new(&blender)
            .args(["--factory-startup", "--command", "extension"])
            .args(step)
            .env("BLENDER_USER_RESOURCES", &profile)
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .status();
        if !matches!(status, Ok(s) if s.success()) {
            return Err(1);
        }
    }
    Ok(())
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let zip_it = take_flag(&mut args, "--zip");
    let out = match take_value(&mut args, "--out") {
        Ok(out) if args.is_empty() => out,
        _ => {
            println!("usage: cargo xtask build-blender-ext [--out <folder>] [--zip]");
            return 2;
        }
    };
    let root = util::root();
    let out = out.map_or_else(|| root.join("build"), |o| std::path::absolute(&o).unwrap_or_else(|_| PathBuf::from(o)));
    let dest = match assemble(&root, &out) {
        Ok(d) => d,
        Err(e) => {
            println!("assembling the extension failed: {e}");
            return 1;
        }
    };
    println!("assembled {}", dest.display());
    if !zip_it {
        return 0;
    }
    match zip(&dest, &root.join("dist")) {
        Ok(()) => 0,
        Err(code) => code,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;
    use crate::util::walk;

    /// Rule B1: the extension is its folder without caches, plus copies of the bpy-free modules it imports.
    #[test]
    fn the_extension_is_its_folder_and_the_modules() {
        let root = util::root();
        let tmp = scratch("ext");
        let stale = tmp.path().join(EXT_ID).join("stale.py");
        fs::create_dir_all(stale.parent().unwrap()).unwrap();
        fs::write(&stale, "").unwrap();
        let dest = assemble(&root, tmp.path()).unwrap();
        assert_eq!(dest, tmp.path().join(EXT_ID));
        let source = root.join("blender").join(EXT_ID);
        let (mut want, _) = walk(&source).unwrap();
        want.retain(|f| !f.split('/').any(cache));
        want.extend(MODULES.iter().map(|m| format!("dbmcp/{m}")));
        want.sort();
        let (got, _) = walk(&dest).unwrap();
        assert_eq!(got, want, "stale.py removed, no __pycache__");
        for f in &got {
            let from = match f.strip_prefix("dbmcp/") {
                Some(m) => root.join("src").join("dbmcp").join(m),
                None => source.join(f),
            };
            assert_eq!(fs::read(dest.join(f)).unwrap(), fs::read(from).unwrap(), "{f}");
        }
        assert!(cache("__PYCACHE__") && cache("x.PYC") && !cache("x.py"));
    }
}
