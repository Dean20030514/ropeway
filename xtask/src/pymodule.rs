// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask pymodule`: builds `crates/dbb-format-py` (plan item 29, release profile) and puts the module into
//! `src/dbb_format/` as `_core.pyd` (Windows) or `_core.abi3.so` (Linux), where the Python tests import it. The copy
//! is not committed (`.gitignore`). `check` runs this first. The extension takes the module from `target/` instead
//! (`compile`, `blender_ext.rs`): a Python process that imported dbb_format from src/ keeps that copy open on Windows.

use crate::util;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

/// The module's file name in the package for this platform
pub fn file_name() -> &'static str {
    if cfg!(windows) { "_core.pyd" } else { "_core.abi3.so" }
}

/// Builds the module; the path cargo left it at (under `target/`).
pub fn compile(root: &Path) -> Result<PathBuf, String> {
    let cargo = env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
    let mut cmd = Command::new(&cargo);
    cmd.args(["build", "-p", "dbb-format-py", "--release", "--quiet"]).current_dir(root);
    // PyO3 links no Python library into an extension module; PYO3_PYTHON (3.13 or later) only tells it the version
    cmd.env("PYO3_BUILD_EXTENSION_MODULE", "1");
    if util::env_nonempty("PYO3_PYTHON").is_none() {
        cmd.env("PYO3_PYTHON", util::require_python("building dbb_format._core")?);
    }
    match cmd.status() {
        Ok(s) if s.success() => {}
        Ok(s) => return Err(format!("cargo build -p dbb-format-py failed ({s})")),
        Err(e) => return Err(format!("cargo did not start: {e}")),
    }
    let target = util::env_nonempty("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|| root.join("target"));
    Ok(target.join("release").join(if cfg!(windows) { "_core.dll" } else { "lib_core.so" }))
}

/// Builds the module and copies it into `src/dbb_format/`; its path there.
pub fn build(root: &Path) -> Result<PathBuf, String> {
    let built = compile(root)?;
    let dest = root.join("src").join("dbb_format").join(file_name());
    fs::copy(&built, &dest).map_err(|e| {
        format!(
            "copying {} to {}: {e} (a Python that imported dbb_format from src/ keeps it open on Windows)",
            built.display(),
            dest.display()
        )
    })?;
    Ok(dest)
}

pub fn main(args: &[String]) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask pymodule");
        return 2;
    }
    match build(&util::root()) {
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
