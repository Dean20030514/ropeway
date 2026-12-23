// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask build-blender-ext [--out <folder>] [--zip] [--debug]`: a side's Blender extension, written to
//! <folder>/<extension id> (default: the side's build/), the folder Blender loads; an older one there is removed first.
//! It is blender/<extension id> without Python's caches and the side's compiled module, built here. Blender's build
//! skips symbolic links, so everything is copied, never linked.
//! - mcp's, `dazblender_mcp`, Windows only: dbmcp/ with the parts of src/dbmcp it imports and the mailbox module
//!   mailbox.pyd (mcp plan item 42; --debug: its debug build, which the tests use), with mailbox.build naming its build.
//! - Ferry's, `dbb_bridge` (Ferry plan item 25.2): the module dbb_format (its plan item 29), copied from target/, not the
//!   copy in src/, which a Python process that imported dbb_format from there keeps open on Windows. The other
//!   platform's module (`dbb_format.abi3.so` here, `dbb_format.pyd` on Linux) comes from src/ when it is there.
//!
//! --zip: then Blender 5.3's `extension validate` of the folder and `extension build` into the side's dist/, in a
//! throwaway profile (heavy: starts Blender). `build-release` builds the zip with this; `blender-run` and mcp's live
//! checks assemble the extension for their Blenders with it.
//!
//! Exit code 0 = done; 1 = building, copying or Blender's check failed; 2 = usage, or Blender 5.3 not found.

use crate::blender::Blenders;
#[cfg(windows)]
use crate::pyd;
use crate::pymodule;
use crate::side::{self, Side};
use crate::util::{TempDir, copy_tree, take_flag, take_value};
use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// What mcp's extension takes from src/dbmcp: bpy-free, Python 3.13 (mcp/AGENTS.md). The mailbox is mailbox.pyd.
#[cfg(windows)]
const MODULES: [&str; 2] = ["__init__.py", "pyrun.py"];

/// A side's extension id (its blender_manifest.toml): its folder and `bl_ext.user_default.<id>`.
pub fn id(side: Side) -> &'static str {
    match side {
        Side::Mcp => "dazblender_mcp",
        Side::Bridge => "dbb_bridge",
    }
}

fn cache(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc")
}

fn copy(from: &Path, to: &Path) -> Result<(), String> {
    fs::copy(from, to).map(|_| ()).map_err(|e| format!("copying {} to {}: {e}", from.display(), to.display()))
}

/// <out>/<id>, written anew: blender/<id> of the side at `root` without caches; its path.
fn copy_source(root: &Path, out: &Path, id: &str) -> Result<PathBuf, String> {
    let dest = out.join(id);
    if dest.exists() {
        fs::remove_dir_all(&dest).map_err(|e| format!("removing {}: {e}", dest.display()))?;
    }
    let source = root.join("blender").join(id);
    copy_tree(&source, &dest, &cache).map_err(|e| format!("copying {} to {}: {e}", source.display(), dest.display()))?;
    Ok(dest)
}

/// mcp's extension in `out` from its folder `root`, with the built mailbox module `module` of build `build`; its path.
#[cfg(windows)]
fn assemble_mcp(root: &Path, out: &Path, module: &Path, build: &str) -> Result<PathBuf, String> {
    let dest = copy_source(root, out, id(Side::Mcp))?;
    let folder = dest.join("dbmcp");
    fs::create_dir_all(&folder).map_err(|e| format!("creating {}: {e}", folder.display()))?;
    for name in MODULES {
        copy(&root.join("src").join("dbmcp").join(name), &folder.join(name))?;
    }
    copy(module, &folder.join(pyd::FILE))?;
    fs::write(folder.join(pyd::BUILD_FILE), build).map_err(|e| format!("writing {}: {e}", pyd::BUILD_FILE))?;
    Ok(dest)
}

/// The compiled module's file name on the other platform we build for
fn other_file_name() -> &'static str {
    if cfg!(windows) { "dbb_format.abi3.so" } else { "dbb_format.pyd" }
}

/// Ferry's extension in `out` from its folder `root`, with `module` as this platform's compiled module; its path.
fn assemble_bridge(root: &Path, out: &Path, module: &Path) -> Result<PathBuf, String> {
    if !module.is_file() {
        return Err(format!("the compiled module {} is not there", module.display()));
    }
    let dest = copy_source(root, out, id(Side::Bridge))?;
    copy(module, &dest.join(pymodule::file_name()))?;
    let other = root.join("src").join(other_file_name());
    if other.is_file() {
        copy(&other, &dest.join(other_file_name()))?;
    }
    Ok(dest)
}

/// Builds the side's compiled module and assembles its extension into `out`; its path. `debug`: mcp's module as a
/// debug build (Ferry's always is a release build).
pub fn build(side: Side, out: &Path, debug: bool) -> Result<PathBuf, String> {
    let root = side.root();
    match side {
        #[cfg(windows)]
        Side::Mcp => {
            let (module, build) = pyd::build(&root, !debug)?;
            assemble_mcp(&root, out, &module, &build)
        }
        #[cfg(not(windows))]
        Side::Mcp => {
            let _ = debug;
            Err("mcp's extension needs Windows (mailbox.pyd)".into())
        }
        Side::Bridge => assemble_bridge(&root, out, &pymodule::compile(&root)?),
    }
}

/// Blender's `extension validate` of the folder `ext` and `extension build` of it into `dist`, with the Blender at
/// `blender`, a throwaway user profile (never the user's own) and temporary folder: no quit.blend or autosave in the
/// system's (AGENTS.md).
fn zip(blender: &Path, ext: &Path, dist: &Path) -> Result<(), String> {
    let create = |folder: &Path| fs::create_dir_all(folder).map_err(|e| format!("creating {}: {e}", folder.display()));
    create(dist)?;
    let tmp = TempDir::new("xtask-blender-").map_err(|e| format!("no temporary folder: {e}"))?;
    let (profile, temp) = (tmp.path().join("profile"), tmp.path().join("temp"));
    create(&profile)?;
    create(&temp)?;
    let (ext, dist) = (ext.as_os_str(), dist.as_os_str());
    let steps: [Vec<&OsStr>; 2] = [
        vec![OsStr::new("validate"), ext],
        vec![OsStr::new("build"), OsStr::new("--source-dir"), ext, OsStr::new("--output-dir"), dist],
    ];
    for step in steps {
        let status = Command::new(blender)
            .args(["--factory-startup", "--command", "extension"])
            .args(&step)
            .env("BLENDER_USER_RESOURCES", &profile)
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .status();
        match status {
            Ok(s) if s.success() => {}
            Ok(s) => return Err(format!("blender --command extension {} failed ({s})", step[0].to_string_lossy())),
            Err(e) => return Err(format!("{} did not start: {e}", blender.display())),
        }
    }
    Ok(())
}

/// The command for one side, into `out` (None: its build/); the exit code.
pub fn run(side: Side, out: Option<&Path>, debug: bool, with_zip: bool) -> u8 {
    let root = side.root();
    let dest = match build(side, &out.map_or_else(|| root.join("build"), Path::to_path_buf), debug) {
        Ok(d) => d,
        Err(e) => {
            println!("{e}");
            return 1;
        }
    };
    println!("assembled {}", dest.display());
    if !with_zip {
        return 0;
    }
    let blender = Blenders::here().executable("5.3");
    if !blender.is_file() {
        println!("Blender 5.3 not found at {}", blender.display());
        return 2;
    }
    match zip(&blender, &dest, &root.join("dist")) {
        Ok(()) => 0,
        Err(e) => {
            println!("{e}");
            1
        }
    }
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let (with_zip, debug) = (take_flag(&mut args, "--zip"), take_flag(&mut args, "--debug"));
    let out = match take_value(&mut args, "--out") {
        Ok(out) if args.is_empty() => out,
        _ => {
            println!("usage: cargo xtask build-blender-ext [--out <folder>] [--zip] [--debug]");
            return 2;
        }
    };
    let out = out.map(|o| std::path::absolute(&o).unwrap_or_else(|_| PathBuf::from(o)));
    side::each(|side| run(side, out.as_deref(), debug, with_zip))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util;
    use crate::util::tests::scratch;
    use crate::util::walk;

    fn write(path: &Path, text: &str) {
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, text).unwrap();
    }

    /// Rule B1: mcp's extension is its folder without caches, plus copies of the bpy-free modules it imports and the
    /// mailbox module with its build.
    #[cfg(windows)]
    #[test]
    fn the_extension_is_its_folder_and_the_modules() {
        let root = util::mcp();
        let tmp = scratch("ext");
        write(&tmp.path().join("dazblender_mcp").join("stale.py"), "");
        let module = tmp.path().join("built.dll");
        write(&module, "a module");
        let dest = assemble_mcp(&root, tmp.path(), &module, "0.2.0-abc").unwrap();
        assert_eq!(dest, tmp.path().join("dazblender_mcp"));
        let source = root.join("blender").join("dazblender_mcp");
        let (mut want, _) = walk(&source).unwrap();
        want.retain(|f| !f.split('/').any(cache));
        want.extend(MODULES.iter().map(|m| format!("dbmcp/{m}")));
        want.extend([format!("dbmcp/{}", pyd::FILE), format!("dbmcp/{}", pyd::BUILD_FILE)]);
        want.sort();
        let (got, _) = walk(&dest).unwrap();
        assert_eq!(got, want, "stale.py removed, no __pycache__");
        assert_eq!(fs::read_to_string(dest.join("dbmcp").join(pyd::FILE)).unwrap(), "a module");
        assert_eq!(fs::read_to_string(dest.join("dbmcp").join(pyd::BUILD_FILE)).unwrap(), "0.2.0-abc");
        for f in got.iter().filter(|f| !f.starts_with("dbmcp/mailbox.")) {
            let from = match f.strip_prefix("dbmcp/") {
                Some(m) => root.join("src").join("dbmcp").join(m),
                None => source.join(f),
            };
            assert_eq!(fs::read(dest.join(f)).unwrap(), fs::read(from).unwrap(), "{f}");
        }
        assert!(cache("__PYCACHE__") && cache("x.PYC") && !cache("x.py"));
    }

    /// A folder of Ferry's with what assemble_bridge() reads, and a compiled module beside it.
    fn repo(tmp: &Path) -> (PathBuf, PathBuf) {
        let root = tmp.join("repo");
        for (rel, text) in [
            ("blender/dbb_bridge/blender_manifest.toml", "id = \"dbb_bridge\"\n"),
            ("blender/dbb_bridge/__init__.py", ""),
            ("blender/dbb_bridge/__pycache__/importer.cpython-313.pyc", "cache"),
            ("blender/dbb_bridge/importer.pyc", "cache"),
            (&format!("src/{}", pymodule::file_name()), "the copy in src/, maybe old"),
            (&format!("src/{}", other_file_name()), "the other platform's module"),
        ] {
            write(&root.join(rel), text);
        }
        let module = tmp.join("target").join("built-module");
        write(&module, "the module just built");
        (root, module)
    }

    #[test]
    fn what_the_extension_holds() {
        let tmp = scratch("ext");
        let (root, module) = repo(tmp.path());
        let out = tmp.path().join("out");
        write(&out.join("dbb_bridge").join("left-from-before.py"), "");
        let dest = assemble_bridge(&root, &out, &module).unwrap();
        assert_eq!(dest, out.join("dbb_bridge"));
        let want = ["__init__.py", "blender_manifest.toml", "dbb_format.abi3.so", "dbb_format.pyd"].map(String::from);
        assert_eq!(walk(&dest).unwrap(), (want.to_vec(), Vec::new()));
        // this platform's module is the one just built, not the copy in src/
        assert_eq!(fs::read_to_string(dest.join(pymodule::file_name())).unwrap(), "the module just built");
        assert_eq!(fs::read_to_string(dest.join(other_file_name())).unwrap(), "the other platform's module");
    }

    #[test]
    fn refuses_without_the_module() {
        let tmp = scratch("ext");
        let (root, _) = repo(tmp.path());
        let out = tmp.path().join("out");
        let err = assemble_bridge(&root, &out, &tmp.path().join("missing")).unwrap_err();
        assert!(err.contains("compiled module"), "{err}");
        assert!(!out.exists());
    }

    #[test]
    fn the_id_is_the_manifests() {
        for side in Side::ALL {
            let manifest = side.root().join("blender").join(id(side)).join("blender_manifest.toml");
            let text = fs::read_to_string(&manifest).unwrap();
            assert!(text.lines().any(|l| l.trim() == format!("id = \"{}\"", id(side))), "{}", manifest.display());
        }
    }

    #[test]
    fn the_repository_assembles() {
        let tmp = scratch("ext");
        let module = tmp.path().join("module");
        write(&module, "");
        let dest = assemble_bridge(&util::bridge(), tmp.path(), &module).unwrap();
        let (files, _) = walk(&dest).unwrap();
        assert!(files.contains(&"blender_manifest.toml".to_string()) && files.contains(&"importer.py".to_string()));
        assert!(files.contains(&pymodule::file_name().to_string()));
        assert!(!files.iter().any(|f| f.starts_with("dbb_format/") || f.ends_with(".pyc") || f.contains("__pycache__")));
    }

    /// With ROPEWAY_ZIP_SAMPLES set to a folder: Ferry's assembled extension (bridge/build/dbb_bridge, from
    /// `cargo xtask build-blender-ext`) zipped as we zip, into good.zip, and twice with one CRC wrong
    /// (bad-crc-manifest.zip: blender_manifest.toml's, bad-crc-module.zip: the last .py file's), for
    /// `blender --command extension validate` (Ferry plan item 25 acceptance 2, acceptance-commands.md). Else does
    /// nothing. In xtask/src/zip.rs until the zip code became the root's crates/zip (root plan item 57).
    #[test]
    fn samples_for_blender() {
        let Some(out) = std::env::var_os("ROPEWAY_ZIP_SAMPLES").map(std::path::PathBuf::from) else { return };
        let source = util::bridge().join("build").join("dbb_bridge");
        let (files, _) = util::walk(&source).expect("build/dbb_bridge: run cargo xtask build-blender-ext");
        let module = files.iter().rfind(|f| f.ends_with(".py")).expect("a .py file").clone();
        std::fs::create_dir_all(&out).unwrap();
        for (name, wrong) in [("good.zip", None), ("bad-crc-manifest.zip", Some("blender_manifest.toml")),
            ("bad-crc-module.zip", Some(module.as_str()))] {
            let mut z = zip::ZipWriter::new(Vec::new());
            for rel in &files {
                let data = std::fs::read(source.join(rel)).unwrap();
                let crc = if Some(rel.as_str()) == wrong { zip::crc32(&data) ^ 1 } else { zip::crc32(&data) };
                z.add_with_crc(rel, &data, crc).unwrap();
            }
            std::fs::write(out.join(name), z.finish().unwrap()).unwrap();
        }
    }
}
