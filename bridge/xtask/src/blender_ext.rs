// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-blender-ext [--out <folder>] [--zip]` (plan item 25.2): the Blender extension, written to
//! <folder>/dbb_bridge (default build/; an older one there is removed first): blender/dbb_bridge with a copy of
//! src/dbb_format inside it, without synth.py (the generated test data only tests use) and Python's caches, and
//! dbb_format's compiled module (plan item 29), built here and copied from target/: not the copy in src/dbb_format,
//! which a Python process that imported dbb_format from src/ keeps open on Windows. The other platform's module
//! (`_core.abi3.so` here, `_core.pyd` on Linux) comes from src/dbb_format when it is there. Blender's build skips
//! symbolic links, so everything is copied, never linked.
//!
//! --zip: then Blender 5.3's `extension validate` of the folder and `extension build` into dist/, in a throwaway
//! profile. `blender-run` assembles the same into its temporary folder for the tests (DBB_EXTENSION) and
//! `build-release` builds the zip with this. DazBlenderMCP's tests install our extension with this command and check
//! that this file is there (AGENTS.md "Sibling repositories").
//!
//! Exit code 0 = done; 1 = building, copying or Blender's check failed; 2 = usage, or Blender 5.3 not found.

use crate::blender::Blenders;
use crate::pymodule;
use crate::util::{self, TempDir, copy_tree, take_flag, take_value};
use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// The extension's id (blender/dbb_bridge/blender_manifest.toml): its folder and `bl_ext.user_default.<id>`.
pub const EXT_ID: &str = "dbb_bridge";
const USAGE: &str = "usage: cargo xtask build-blender-ext [--out <folder>] [--zip]";

fn cache(name: &str) -> bool {
    name == "__pycache__" || name.ends_with(".pyc")
}

/// What of src/dbb_format stays out: the test data, Python's caches and this platform's module (the one just built
/// goes in instead).
fn left_out(name: &str) -> bool {
    name == "synth.py" || cache(name) || name == pymodule::file_name()
}

/// Writes <out>/dbb_bridge from the repository at `root`, with `module` as this platform's compiled module; its path.
pub fn assemble(root: &Path, out: &Path, module: &Path) -> Result<PathBuf, String> {
    if !module.is_file() {
        return Err(format!("the compiled module {} is not there", module.display()));
    }
    let dest = out.join(EXT_ID);
    if dest.exists() {
        fs::remove_dir_all(&dest).map_err(|e| format!("removing {}: {e}", dest.display()))?;
    }
    let copy = |src: &Path, dst: &Path, skip: &dyn Fn(&str) -> bool| {
        copy_tree(src, dst, skip).map_err(|e| format!("copying {} to {}: {e}", src.display(), dst.display()))
    };
    copy(&root.join("blender").join(EXT_ID), &dest, &cache)?;
    let lib = dest.join("dbb_format");
    copy(&root.join("src").join("dbb_format"), &lib, &left_out)?;
    let to = lib.join(pymodule::file_name());
    fs::copy(module, &to).map_err(|e| format!("copying {} to {}: {e}", module.display(), to.display()))?;
    Ok(dest)
}

/// Builds the compiled module, then `assemble`s the extension into `out`; its path.
pub fn build(root: &Path, out: &Path) -> Result<PathBuf, String> {
    assemble(root, out, &pymodule::compile(root)?)
}

/// Blender's `extension validate` of the folder `ext` and `extension build` of it into `dist`, with the Blender at
/// `blender` and a throwaway user profile (never the user's own).
pub fn zip(blender: &Path, ext: &Path, dist: &Path) -> Result<(), String> {
    fs::create_dir_all(dist).map_err(|e| format!("creating {}: {e}", dist.display()))?;
    let profile = TempDir::new("dbb-blender-").map_err(|e| format!("no temporary folder: {e}"))?;
    let (ext, dist) = (ext.as_os_str(), dist.as_os_str());
    let steps: [Vec<&OsStr>; 2] = [
        vec![OsStr::new("validate"), ext],
        vec![OsStr::new("build"), OsStr::new("--source-dir"), ext, OsStr::new("--output-dir"), dist],
    ];
    for step in steps {
        let status = Command::new(blender)
            .args(["--factory-startup", "--command", "extension"])
            .args(&step)
            .env("BLENDER_USER_RESOURCES", profile.path())
            .status();
        match status {
            Ok(s) if s.success() => {}
            Ok(s) => return Err(format!("blender --command extension {} failed ({s})", step[0].to_string_lossy())),
            Err(e) => return Err(format!("{} did not start: {e}", blender.display())),
        }
    }
    Ok(())
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let with_zip = take_flag(&mut args, "--zip");
    let out = match take_value(&mut args, "--out") {
        Ok(out) if args.is_empty() => out,
        _ => {
            println!("{USAGE}");
            return 2;
        }
    };
    let root = util::root();
    let out = out.map_or_else(|| root.join("build"), |o| std::path::absolute(&o).unwrap_or_else(|_| PathBuf::from(o)));
    let dest = match build(&root, &out) {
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;
    use crate::util::walk;

    fn write(path: &Path, text: &str) {
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, text).unwrap();
    }

    /// A repository with what assemble() reads, and a compiled module beside it.
    fn repo(tmp: &Path) -> (PathBuf, PathBuf) {
        let root = tmp.join("repo");
        let other = if cfg!(windows) { "_core.abi3.so" } else { "_core.pyd" };
        for (rel, text) in [
            ("blender/dbb_bridge/blender_manifest.toml", "id = \"dbb_bridge\"\n"),
            ("blender/dbb_bridge/__init__.py", ""),
            ("blender/dbb_bridge/__pycache__/importer.cpython-313.pyc", "cache"),
            ("blender/dbb_bridge/importer.pyc", "cache"),
            ("src/dbb_format/__init__.py", ""),
            ("src/dbb_format/synth.py", "test data"),
            ("src/dbb_format/__pycache__/x.pyc", "cache"),
            (&format!("src/dbb_format/{}", pymodule::file_name()), "the copy in src/, maybe old"),
            (&format!("src/dbb_format/{other}"), "the other platform's module"),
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
        write(&out.join(EXT_ID).join("left-from-before.py"), "");
        let dest = assemble(&root, &out, &module).unwrap();
        assert_eq!(dest, out.join(EXT_ID));
        let other = if cfg!(windows) { "_core.abi3.so" } else { "_core.pyd" };
        let mut want = vec!["__init__.py".to_string(), "blender_manifest.toml".to_string(),
            "dbb_format/__init__.py".to_string(), format!("dbb_format/{}", pymodule::file_name()),
            format!("dbb_format/{other}")];
        want.sort();
        assert_eq!(walk(&dest).unwrap(), (want, vec!["dbb_format/".to_string()]));
        // this platform's module is the one just built, not the copy in src/
        assert_eq!(fs::read_to_string(dest.join("dbb_format").join(pymodule::file_name())).unwrap(),
                   "the module just built");
    }

    #[test]
    fn refuses_without_the_module() {
        let tmp = scratch("ext");
        let (root, _) = repo(tmp.path());
        let out = tmp.path().join("out");
        let err = assemble(&root, &out, &tmp.path().join("missing")).unwrap_err();
        assert!(err.contains("compiled module"), "{err}");
        assert!(!out.exists());
    }

    #[test]
    fn the_id_is_the_manifests() {
        let manifest = fs::read_to_string(util::root().join("blender").join(EXT_ID).join("blender_manifest.toml"));
        assert!(manifest.unwrap().lines().any(|l| l.trim() == format!("id = \"{EXT_ID}\"")));
    }

    #[test]
    fn the_repository_assembles() {
        let tmp = scratch("ext");
        let module = tmp.path().join("module");
        write(&module, "");
        let dest = assemble(&util::root(), tmp.path(), &module).unwrap();
        let (files, _) = walk(&dest).unwrap();
        assert!(files.contains(&"blender_manifest.toml".to_string()) && files.contains(&"importer.py".to_string()));
        assert!(files.contains(&"dbb_format/__init__.py".to_string()));
        assert!(!files.iter().any(|f| f.ends_with("synth.py") || f.ends_with(".pyc") || f.contains("__pycache__")));
    }

    /// With DBB_ZIP_SAMPLES set to a folder: the assembled extension (build/dbb_bridge, from
    /// `cargo xtask build-blender-ext`) zipped as we zip, into good.zip, and twice with one CRC wrong
    /// (bad-crc-manifest.zip: blender_manifest.toml's, bad-crc-module.zip: the last .py file's), for
    /// `blender --command extension validate` (plan item 25 acceptance 2, acceptance-commands.md). Else does nothing.
    /// In xtask/src/zip.rs until the zip code became the root's crates/zip (root plan item 57).
    #[test]
    fn samples_for_blender() {
        let Some(out) = std::env::var_os("DBB_ZIP_SAMPLES").map(std::path::PathBuf::from) else { return };
        let source = util::root().join("build").join("dbb_bridge");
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
