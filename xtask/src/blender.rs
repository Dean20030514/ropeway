// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Where Blender 5.2 and 5.3 and their Python are: the installers' folders,
//! `C:\Program Files\Blender Foundation\Blender <version>\`; `DBMCP_BLENDER_ROOT` replaces the root. Adapted from
//! Ferry's xtask `blender.rs` (same author, GPL-3.0-or-later), Windows only.

use std::ffi::OsString;
use std::path::PathBuf;

pub const VERSIONS: [&str; 2] = ["5.2", "5.3"];
pub const DEFAULT_ROOT: &str = r"C:\Program Files\Blender Foundation";

/// The Blender installations under one root.
pub struct Blenders {
    root: PathBuf,
}

impl Blenders {
    /// This machine's, with `DBMCP_BLENDER_ROOT` from the environment.
    pub fn here() -> Blenders {
        Blenders::new(std::env::var_os("DBMCP_BLENDER_ROOT"))
    }

    /// With `env_root` as `DBMCP_BLENDER_ROOT` (unset or empty: the default root).
    pub fn new(env_root: Option<OsString>) -> Blenders {
        let root = env_root.filter(|r| !r.is_empty()).map(PathBuf::from).unwrap_or_else(|| PathBuf::from(DEFAULT_ROOT));
        Blenders { root }
    }

    pub fn folder(&self, version: &str) -> PathBuf {
        self.root.join(format!("Blender {version}"))
    }

    pub fn executable(&self, version: &str) -> PathBuf {
        self.folder(version).join("blender.exe")
    }

    /// Blender's own Python.
    pub fn python(&self, version: &str) -> PathBuf {
        self.folder(version).join(version).join("python").join("bin").join("python.exe")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn where_blender_is() {
        let root = PathBuf::from(DEFAULT_ROOT);
        for env in [None, Some(OsString::new())] {
            let b = Blenders::new(env);
            assert_eq!(b.executable("5.2"), root.join("Blender 5.2").join("blender.exe"));
            assert_eq!(b.python("5.3"), root.join("Blender 5.3").join("5.3").join("python").join("bin").join("python.exe"));
        }
        let b = Blenders::new(Some("D:/B".into()));
        assert_eq!(b.executable("5.3"), PathBuf::from("D:/B").join("Blender 5.3").join("blender.exe"));
    }
}
