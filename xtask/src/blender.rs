// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Where Blender 5.2 and 5.3 and their Python are. Windows: the installers' folders,
//! `C:\Program Files\Blender Foundation\Blender <version>\`. Linux (CI, plan item 16.1): the official builds unpacked
//! into `<root>/Blender <version>/`, root `/opt/blender`. `ROPEWAY_BLENDER_ROOT` replaces the root on either.

use std::ffi::OsString;
use std::fs;
use std::path::PathBuf;

pub const VERSIONS: [&str; 2] = ["5.2", "5.3"];
pub const WINDOWS_ROOT: &str = r"C:\Program Files\Blender Foundation";
pub const LINUX_ROOT: &str = "/opt/blender";

/// The Blender installations of one platform.
pub struct Blenders {
    root: PathBuf,
    windows: bool,
}

impl Blenders {
    /// This machine's, with `ROPEWAY_BLENDER_ROOT` from the environment, else `DBB_BLENDER_ROOT`: its name before root
    /// plan item 68.2, which .github/workflows/ci.yml still sets.
    pub fn here() -> Blenders {
        let names = ["ROPEWAY_BLENDER_ROOT", "DBB_BLENDER_ROOT"];
        Blenders::new(cfg!(windows), names.into_iter().find_map(crate::util::env_nonempty))
    }

    /// A platform's (`windows` or Linux) with `env_root` as `ROPEWAY_BLENDER_ROOT` (unset or empty: the default root).
    pub fn new(windows: bool, env_root: Option<OsString>) -> Blenders {
        let default = if windows { WINDOWS_ROOT } else { LINUX_ROOT };
        let root = env_root.filter(|r| !r.is_empty()).map(PathBuf::from).unwrap_or_else(|| PathBuf::from(default));
        Blenders { root, windows }
    }

    #[cfg(test)]
    pub fn root(&self) -> &PathBuf {
        &self.root
    }

    pub fn folder(&self, version: &str) -> PathBuf {
        self.root.join(format!("Blender {version}"))
    }

    pub fn executable(&self, version: &str) -> PathBuf {
        self.folder(version).join(if self.windows { "blender.exe" } else { "blender" })
    }

    /// Blender's own Python: python.exe on Windows; on Linux python3.<minor> (the newest there, the build has one).
    pub fn python(&self, version: &str) -> PathBuf {
        let bin = self.folder(version).join(version).join("python").join("bin");
        if self.windows {
            return bin.join("python.exe");
        }
        let minor = fs::read_dir(&bin)
            .into_iter()
            .flatten()
            .flatten()
            .filter_map(|e| e.file_name().to_str()?.strip_prefix("python3.")?.parse::<u32>().ok())
            .max();
        bin.join(minor.map_or("python3".to_string(), |m| format!("python3.{m}")))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;
    use std::fs::File;

    #[test]
    fn windows() {
        let b = Blenders::new(true, None);
        let root = PathBuf::from(WINDOWS_ROOT);
        assert_eq!(b.executable("5.2"), root.join("Blender 5.2").join("blender.exe"));
        assert_eq!(b.python("5.3"), root.join("Blender 5.3").join("5.3").join("python").join("bin").join("python.exe"));
    }

    #[test]
    fn linux() {
        let tmp = scratch("blender");
        let root = tmp.path().to_path_buf();
        let b = Blenders::new(false, Some(root.clone().into()));
        assert_eq!(b.executable("5.3"), root.join("Blender 5.3").join("blender"));
        let bin = root.join("Blender 5.3").join("5.3").join("python").join("bin");
        assert_eq!(b.python("5.3"), bin.join("python3")); // not there
        fs::create_dir_all(&bin).unwrap();
        for name in ["python3.9", "python3.13", "python3.13-config", "pip3"] {
            File::create(bin.join(name)).unwrap();
        }
        assert_eq!(b.python("5.3"), bin.join("python3.13"));
        assert_eq!(Blenders::new(false, None).root(), &PathBuf::from("/opt/blender"));
        assert_eq!(Blenders::new(false, Some("".into())).root(), &PathBuf::from("/opt/blender"));
    }

    #[test]
    fn root_from_the_environment() {
        let b = Blenders::new(true, Some("D:/B".into()));
        assert_eq!(b.root(), &PathBuf::from("D:/B"));
        assert_eq!(b.executable("5.2"), PathBuf::from("D:/B").join("Blender 5.2").join("blender.exe"));
    }
}
