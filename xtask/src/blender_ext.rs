// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask build-blender-ext [--out <folder>] [--zip]`: the Blender extension (one for both sides since root plan
//! item 71; the same from any folder), written to <folder>/ropeway (default: build/ at the repository root), the folder
//! Blender loads; an older one there is removed first. It is blender/ropeway without Python's caches, and
//! - the compiled module dbb_format (`pymodule.rs`), built here and copied from target/, not the copy in bridge/src/,
//!   which a Python process that imported dbb_format from there keeps open on Windows. The other platform's module
//!   (`dbb_format.abi3.so` here, `dbb_format.pyd` on Linux) comes from bridge/src/ when one of the same build is there;
//! - dbb_format.build, the build of that module: the extension compares it with the module's BUILD (an update without a
//!   restart leaves the old module loaded).
//!
//! Blender's build skips symbolic links, so everything is copied, never linked.
//!
//! --zip: then Blender 5.3's `extension validate` of the folder and `extension build` into dist/ at the repository root,
//! and the zip installed and enabled in the same throwaway profile, where it must answer `--command ropeway`: the module
//! loads on this platform (CI runs this on Linux). Heavy: starts Blender. `build-release` builds the zip with this;
//! `blender-run` and the live checks assemble the extension for their Blenders with `build`.
//!
//! Exit code 0 = done; 1 = building, copying or Blender's check failed; 2 = usage, or Blender 5.3 not found.

use crate::blender::Blenders;
use crate::pymodule;
use crate::util::{self, TempDir, copy_tree, take_flag, take_value};
use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// The extension's id (its blender_manifest.toml): its folder and `bl_ext.user_default.<id>`.
pub const ID: &str = "ropeway";
/// Names the build of the module beside it; the extension's __init__.py reads it.
const BUILD_FILE: &str = "dbb_format.build";

fn cache(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc")
}

fn copy(from: &Path, to: &Path) -> Result<(), String> {
    fs::copy(from, to).map(|_| ()).map_err(|e| format!("copying {} to {}: {e}", from.display(), to.display()))
}

/// The compiled module's file name on the other platform we build for
fn other_file_name() -> &'static str {
    if cfg!(windows) { "dbb_format.abi3.so" } else { "dbb_format.pyd" }
}

/// Whether the module `file` is of the build `build`: its BUILD text is in it.
fn is_of_build(file: &Path, build: &str) -> bool {
    fs::read(file).is_ok_and(|data| data.windows(build.len()).any(|w| w == build.as_bytes()))
}

/// The extension in `out` from the repository at `root`, with this platform's compiled module `module` of build
/// `build`; its path.
fn assemble(root: &Path, out: &Path, module: &Path, build: &str) -> Result<PathBuf, String> {
    if !module.is_file() {
        return Err(format!("the compiled module {} is not there", module.display()));
    }
    let dest = out.join(ID);
    if dest.exists() {
        fs::remove_dir_all(&dest).map_err(|e| format!("removing {}: {e}", dest.display()))?;
    }
    let source = root.join("blender").join(ID);
    copy_tree(&source, &dest, &cache).map_err(|e| format!("copying {} to {}: {e}", source.display(), dest.display()))?;
    copy(module, &dest.join(pymodule::file_name()))?;
    fs::write(dest.join(BUILD_FILE), build).map_err(|e| format!("writing {BUILD_FILE}: {e}"))?;
    let other = root.join("bridge").join("src").join(other_file_name());
    if is_of_build(&other, build) {
        copy(&other, &dest.join(other_file_name()))?;
    } else if other.is_file() {
        // the extension would ask for a restart on that platform for ever
        println!("left out: {} is not of build {build}", other.display());
    }
    Ok(dest)
}

/// Builds the compiled module and assembles the extension into `out`; its path.
pub fn build(out: &Path) -> Result<PathBuf, String> {
    let (module, build) = pymodule::compile()?;
    assemble(&util::root(), out, &module, &build)
}

/// The version in the extension's manifest.
pub fn version() -> String {
    let manifest = util::root().join("blender").join(ID).join("blender_manifest.toml");
    crate::release::toml_version(&fs::read_to_string(manifest).unwrap_or_default(), None).unwrap_or_default()
}

/// Where `--zip` leaves the extension's zip of this version.
pub fn zip_file() -> PathBuf {
    util::root().join("dist").join(format!("{ID}-{}.zip", version()))
}

/// Blender's `extension validate` of the folder `ext` and `extension build` of it into zip_file(), then the zip installed
/// and enabled, and `--command ropeway`, with the Blender at `blender`, a throwaway user profile (never the user's own),
/// mailbox and temporary folder: no quit.blend or autosave in the system's (AGENTS.md).
fn zip(blender: &Path, ext: &Path) -> Result<(), String> {
    let create = |folder: &Path| fs::create_dir_all(folder).map_err(|e| format!("creating {}: {e}", folder.display()));
    let file = zip_file();
    let dist = file.parent().expect("dist/");
    create(dist)?;
    let tmp = TempDir::new("xtask-blender-").map_err(|e| format!("no temporary folder: {e}"))?;
    let (profile, temp) = (tmp.path().join("profile"), tmp.path().join("temp"));
    create(&profile)?;
    create(&temp)?;
    let s = OsStr::new;
    let steps: [Vec<&OsStr>; 4] = [
        vec![s("--factory-startup"), s("--command"), s("extension"), s("validate"), ext.as_os_str()],
        vec![s("--factory-startup"), s("--command"), s("extension"), s("build"), s("--source-dir"), ext.as_os_str(),
             s("--output-dir"), dist.as_os_str()],
        vec![s("--command"), s("extension"), s("install-file"), s("--repo"), s("user_default"), s("--enable"),
             file.as_os_str()],
        // an extension that did not load has no such command; one that refuses to work answers it with 1
        vec![s("--background"), s("--command"), s(ID), s("--max-seconds"), s("0.5")],
    ];
    for step in steps {
        let status = Command::new(blender)
            .args(&step)
            .env("BLENDER_USER_RESOURCES", &profile)
            .envs(util::mailbox_env(&tmp.path().join("mailbox")))
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .status();
        let said: Vec<_> = step.iter().take(4).map(|a| a.to_string_lossy()).collect();
        match status {
            Ok(s) if s.success() => {}
            Ok(s) => return Err(format!("blender {} failed ({s})", said.join(" "))),
            Err(e) => return Err(format!("{} did not start: {e}", blender.display())),
        }
    }
    Ok(())
}

/// The command, into `out` (None: build/ at the repository root); the exit code.
pub fn run(out: Option<&Path>, with_zip: bool) -> u8 {
    let dest = match build(&out.map_or_else(|| util::root().join("build"), Path::to_path_buf)) {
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
    match zip(&blender, &dest) {
        Ok(()) => 0,
        Err(e) => {
            println!("{e}");
            1
        }
    }
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let with_zip = take_flag(&mut args, "--zip");
    let out = match take_value(&mut args, "--out") {
        Ok(out) if args.is_empty() => out,
        _ => {
            println!("usage: cargo xtask build-blender-ext [--out <folder>] [--zip]");
            return 2;
        }
    };
    let out = out.map(|o| std::path::absolute(&o).unwrap_or_else(|_| PathBuf::from(o)));
    run(out.as_deref(), with_zip)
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

    /// Rule B1: the extension is its folder without caches, plus the compiled module and the file naming its build.
    #[test]
    fn the_extension_is_its_folder_and_the_module() {
        let root = util::root();
        let tmp = scratch("ext");
        let module = tmp.path().join("built.dll");
        write(&module, "a module");
        let dest = assemble(&root, tmp.path(), &module, "0.2.0-abc").unwrap();
        assert_eq!(dest, tmp.path().join("ropeway"));
        let source = root.join("blender").join("ropeway");
        let (mut want, _) = walk(&source).unwrap();
        want.retain(|f| !f.split('/').any(cache));
        for f in &want {
            assert_eq!(fs::read(dest.join(f)).unwrap(), fs::read(source.join(f)).unwrap(), "{f}");
        }
        for f in ["__init__.py", "daz.py", "listen.py", "ai/tools.py", "blender_manifest.toml"] {
            assert!(want.contains(&f.to_string()), "{f}: {want:?}");
        }
        want.extend([pymodule::file_name().to_string(), BUILD_FILE.to_string()]);
        want.sort();
        assert_eq!(walk(&dest).unwrap().0, want);
        assert!(cache("__PYCACHE__") && cache("x.PYC") && !cache("x.py"));
    }

    /// A repository with what assemble() reads, and a compiled module beside it.
    fn repo(tmp: &Path) -> (PathBuf, PathBuf) {
        let root = tmp.join("repo");
        for (rel, text) in [
            ("blender/ropeway/blender_manifest.toml", "id = \"ropeway\"\n"),
            ("blender/ropeway/__init__.py", ""),
            ("blender/ropeway/__pycache__/importer.cpython-313.pyc", "cache"),
            ("blender/ropeway/importer.pyc", "cache"),
            (&format!("bridge/src/{}", pymodule::file_name()), "the copy in src/, maybe old"),
            (&format!("bridge/src/{}", other_file_name()), "the other platform's module 0.5.0-abc and more"),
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
        write(&out.join("ropeway").join("left-from-before.py"), "");
        let dest = assemble(&root, &out, &module, "0.5.0-abc").unwrap();
        assert_eq!(dest, out.join("ropeway"));
        let want = ["__init__.py", "blender_manifest.toml", "dbb_format.abi3.so", "dbb_format.build", "dbb_format.pyd"];
        assert_eq!(walk(&dest).unwrap(), (want.map(String::from).to_vec(), Vec::new()));
        // this platform's module is the one just built, not the copy in src/
        assert_eq!(fs::read_to_string(dest.join(pymodule::file_name())).unwrap(), "the module just built");
        let other = "the other platform's module 0.5.0-abc and more";
        assert_eq!(fs::read_to_string(dest.join(other_file_name())).unwrap(), other);
        assert_eq!(fs::read_to_string(dest.join("dbb_format.build")).unwrap(), "0.5.0-abc");
    }

    #[test]
    fn a_module_of_another_build_is_left_out() {
        let tmp = scratch("ext");
        let (root, module) = repo(tmp.path());
        let dest = assemble(&root, &tmp.path().join("out"), &module, "0.5.0-abd").unwrap();
        assert!(dest.join(pymodule::file_name()).is_file() && !dest.join(other_file_name()).exists());
    }

    #[test]
    fn refuses_without_the_module() {
        let tmp = scratch("ext");
        let (root, _) = repo(tmp.path());
        let out = tmp.path().join("out");
        let err = assemble(&root, &out, &tmp.path().join("missing"), "0.5.0-abc").unwrap_err();
        assert!(err.contains("compiled module"), "{err}");
        assert!(!out.exists());
    }

    #[test]
    fn the_id_is_the_manifests() {
        let manifest = util::root().join("blender").join(ID).join("blender_manifest.toml");
        let text = fs::read_to_string(&manifest).unwrap();
        assert!(text.lines().any(|l| l.trim() == format!("id = \"{ID}\"")), "{}", manifest.display());
        assert!(zip_file().ends_with(format!("dist/ropeway-{}.zip", version())) && version().split('.').count() == 3);
    }

    /// With ROPEWAY_ZIP_SAMPLES set to a folder: the assembled extension (build/ropeway, from
    /// `cargo xtask build-blender-ext`) zipped as we zip, into good.zip, and twice with one CRC wrong
    /// (bad-crc-manifest.zip: blender_manifest.toml's, bad-crc-module.zip: the last .py file's), for
    /// `blender --command extension validate` (Ferry plan item 25 acceptance 2, acceptance-commands.md). Else does
    /// nothing. In xtask/src/zip.rs until the zip code became the root's crates/zip (root plan item 57).
    #[test]
    fn samples_for_blender() {
        let Some(out) = std::env::var_os("ROPEWAY_ZIP_SAMPLES").map(std::path::PathBuf::from) else { return };
        let source = util::root().join("build").join(ID);
        let (files, _) = util::walk(&source).expect("build/ropeway: run cargo xtask build-blender-ext");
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
