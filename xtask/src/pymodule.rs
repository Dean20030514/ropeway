// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask pymodule`: builds `crates/dbb-format-py` (plan item 29, release profile) and puts the module into
//! `src/` as `dbb_format.pyd` (Windows) or `dbb_format.abi3.so` (Linux), where the Python tests import it. `src/` holds
//! nothing else and is not committed (`.gitignore`). `check` runs this first. The extension takes the module from
//! `target/` instead (`compile`, `blender_ext.rs`): a Python process that imported dbb_format from src/ keeps that copy
//! open on Windows.

use crate::util;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// The module's file name on this platform
pub fn file_name() -> &'static str {
    if cfg!(windows) { "dbb_format.pyd" } else { "dbb_format.abi3.so" }
}

/// Builds the module; the path cargo left it at (under the workspace's `target/`, `util::target_dir`).
pub fn compile(root: &Path) -> Result<PathBuf, String> {
    let cargo = env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
    let mut cmd = Command::new(&cargo);
    cmd.args(["build", "-p", "dbb-format-py", "--release", "--quiet"]).current_dir(root);
    // PyO3 links no Python library into an extension module; PYO3_PYTHON (3.13 or later) only tells it the version
    cmd.env("PYO3_BUILD_EXTENSION_MODULE", "1");
    if util::env_nonempty("PYO3_PYTHON").is_none() {
        cmd.env("PYO3_PYTHON", util::require_python("building dbb_format")?);
    }
    match cmd.status() {
        Ok(s) if s.success() => {}
        Ok(s) => return Err(format!("cargo build -p dbb-format-py failed ({s})")),
        Err(e) => return Err(format!("cargo did not start: {e}")),
    }
    Ok(util::target_dir().join("release").join(if cfg!(windows) { "dbb_format_py.dll" } else { "libdbb_format_py.so" }))
}

/// Builds the module and copies it into `src/`; its path there.
pub fn build(root: &Path) -> Result<PathBuf, String> {
    let built = compile(root)?;
    let src = root.join("src");
    fs::create_dir_all(&src).map_err(|e| format!("creating {}: {e}", src.display()))?;
    remove_old_package(&src)?;
    let dest = src.join(file_name());
    fs::copy(&built, &dest).map_err(|e| {
        format!(
            "copying {} to {}: {e} (a Python that imported dbb_format from src/ keeps it open on Windows)",
            built.display(),
            dest.display()
        )
    })?;
    Ok(dest)
}

/// Until plan item 29.4 dbb_format was the folder `src/dbb_format`. Git leaves its ignored files (the old `_core`
/// module, Python's caches) behind; Python would take a folder with an `__init__.py` before the module.
fn remove_old_package(src: &Path) -> Result<(), String> {
    let old = src.join("dbb_format");
    if !old.is_dir() {
        return Ok(());
    }
    fs::remove_dir_all(&old).map_err(|e| format!("removing {} (dbb_format before plan item 29.4): {e}", old.display()))
}

pub fn main(args: &[String]) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask pymodule");
        return 2;
    }
    match build(&util::bridge()) {
        Ok(path) => {
            println!("built {}", path.display());
            0
        }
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

    #[test]
    fn the_old_package_folder_goes() {
        let tmp = scratch("pymodule");
        remove_old_package(tmp.path()).unwrap();
        let cache = tmp.path().join("dbb_format").join("__pycache__");
        fs::create_dir_all(&cache).unwrap();
        fs::write(cache.join("synth.cpython-315.pyc"), "x").unwrap();
        fs::write(tmp.path().join(file_name()), "the module").unwrap();
        remove_old_package(tmp.path()).unwrap();
        assert!(!tmp.path().join("dbb_format").exists() && tmp.path().join(file_name()).is_file());
    }
}
