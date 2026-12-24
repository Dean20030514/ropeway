// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Whether the transfer's Daz scripts are installed in the user's real content directories. (was tests/_real_daz.py)
//!
//! An isolated Daz instance lists the real content directories, and Daz finds a script in the first one that holds it,
//! so a real install shadows the copy a test maps for its session: `accept menu`, `accept link --installed` and the Daz
//! part of the release acceptance refuse to run while one is there (exit 2) instead of failing their checks. An install
//! from before root plan item 70 does not count: its folder is Scripts/DazBlenderBridge, where the plugin no longer
//! looks. Reads the registry and the folders only; changes nothing.

use super::{SCRIPTS_FOLDER, norm};
use crate::live::read_json;
use std::collections::HashSet;
use std::path::{Path, PathBuf};

const SCRIPTS: [&str; 2] = ["Send to Blender.dsa", "Load from Blender.dsa"];

fn env(name: &str) -> PathBuf {
    std::env::var_os(name).map(PathBuf::from).unwrap_or_default()
}

/// Daz Studio 6's content directories (HKCU\Software\DAZ\Studio6 ContentDir<n>), else the two default libraries.
pub fn real_content_dirs() -> Vec<PathBuf> {
    let values = win::registry_text(r"Software\DAZ\Studio6");
    let count = values.get("NumContentDirs").and_then(|n| n.parse().ok()).unwrap_or(0usize);
    let dirs: Vec<PathBuf> = (0..count).filter_map(|i| values.get(&format!("ContentDir{i}")).map(PathBuf::from)).collect();
    if !dirs.is_empty() {
        return dirs;
    }
    let public = std::env::var_os("PUBLIC").map_or_else(|| PathBuf::from(r"C:\Users\Public"), PathBuf::from);
    vec![env("USERPROFILE").join("Documents").join("DAZ 3D").join("Studio").join("My Library"),
        public.join("Documents").join("My DAZ 3D Library")]
}

/// The folders at Scripts/Ropeway in the installer's record (<local app data>\Ferry\install.json), if any.
fn recorded_script_folders(local_appdata: &Path) -> Vec<PathBuf> {
    let Some(record) = read_json(&local_appdata.join("Ferry").join("install.json")) else { return Vec::new() };
    std::iter::once(&record["scripts"])
        .chain(super::items(&record["old_scripts"]))
        .filter_map(|e| e["folder"].as_str())
        .map(PathBuf::from)
        .filter(|f| norm(&f.to_string_lossy()).ends_with(r"\scripts\ropeway"))
        .collect()
}

/// Ferry's menu scripts found in `content_dirs` or in the folders the installer's record names, each folder once.
fn scripts_in(content_dirs: &[PathBuf], local_appdata: &Path) -> Vec<PathBuf> {
    let mut seen = HashSet::new();
    content_dirs
        .iter()
        .map(|dir| dir.join(SCRIPTS_FOLDER))
        .chain(recorded_script_folders(local_appdata))
        .filter(|folder| seen.insert(norm(&folder.to_string_lossy())))
        .flat_map(|folder| SCRIPTS.map(|name| folder.join(name)))
        .filter(|script| script.is_file())
        .collect()
}

/// Ferry's menu scripts in the user's real setup.
pub fn ferry_scripts() -> Vec<PathBuf> {
    scripts_in(&real_content_dirs(), &env("LOCALAPPDATA"))
}

/// What the live tests say before they end with 2.
pub fn refusal(found: &[PathBuf]) -> String {
    let list: Vec<String> = found.iter().map(|p| format!("\n  {}", p.display())).collect();
    format!("Ferry's Daz scripts are installed in the real content directories:{}\nAn isolated Daz finds them before the \
             test's own copy, so this test cannot check that copy. Uninstall Ferry first (uninstall.cmd; the user's real \
             setup: ask first), or run the Blender part only (accept release --no-daz).", list.concat())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;
    use serde_json::json;
    use std::fs;

    /// Two libraries and a stand-in for %LOCALAPPDATA%: never the real record.
    struct Setup {
        dir: TempDir,
        libs: Vec<PathBuf>,
    }

    impl Setup {
        fn new() -> Setup {
            let dir = TempDir::new("xtask-real-daz-").unwrap();
            let libs: Vec<PathBuf> = ["My Library", "Public Library"].iter().map(|n| dir.path().join(n)).collect();
            libs.iter().for_each(|l| fs::create_dir_all(l).unwrap());
            Setup { dir, libs }
        }

        fn put(&self, folder: PathBuf, names: &[&str]) -> PathBuf {
            fs::create_dir_all(&folder).unwrap();
            names.iter().for_each(|n| fs::write(folder.join(n), "//").unwrap());
            folder
        }

        /// The scripts folder of the library `i`, with `names` in it.
        fn library(&self, i: usize, names: &[&str]) -> PathBuf {
            self.put(self.libs[i].join("Scripts").join("Ropeway"), names)
        }

        fn local(&self) -> PathBuf {
            self.dir.path().join("local")
        }

        fn record(&self, text: &str) {
            let folder = self.put(self.local().join("Ferry"), &[]);
            fs::write(folder.join("install.json"), text).unwrap();
        }

        fn found(&self) -> Vec<PathBuf> {
            scripts_in(&self.libs, &self.local())
        }
    }

    #[test]
    fn nothing_installed() {
        let s = Setup::new();
        s.put(s.libs[0].join("Scripts").join("Other"), &["Load from Blender.dsa"]);
        assert!(s.found().is_empty());
    }

    #[test]
    fn an_install_from_before_the_scripts_moved_does_not_count() {
        let s = Setup::new();
        let old = s.libs[0].join("Scripts").join("DazBlenderBridge");
        let folder = s.put(old, &["Load from Blender.dsa", "Send to Blender.dsa"]);
        s.record(&json!({"scripts": {"folder": folder, "files": {}}}).to_string());
        assert!(s.found().is_empty());
    }

    #[test]
    fn scripts_in_a_content_directory() {
        let s = Setup::new();
        let folder = s.library(1, &["Load from Blender.dsa", "Send to Blender.dsa", "dbb_export.js"]);
        assert_eq!(s.found(), [folder.join("Send to Blender.dsa"), folder.join("Load from Blender.dsa")]);
    }

    #[test]
    fn one_menu_script_is_enough() {
        let s = Setup::new();
        let folder = s.library(0, &["Send to Blender.dsa"]);
        assert_eq!(s.found(), [folder.join("Send to Blender.dsa")]);
    }

    #[test]
    fn helpers_alone_do_not_count() {
        let s = Setup::new();
        s.library(0, &["dbb_export.js", "dbb_import.js"]);
        assert!(s.found().is_empty());
    }

    #[test]
    fn a_recorded_folder_outside_the_listed_directories() {
        let s = Setup::new();
        let elsewhere = s.dir.path().join("elsewhere").join("Scripts").join("Ropeway");
        let folder = s.put(elsewhere, &["Load from Blender.dsa"]);
        s.record(&json!({"scripts": {"folder": s.dir.path().join("gone"), "files": {}},
            "old_scripts": [{"folder": folder, "files": {}}]}).to_string());
        assert_eq!(s.found(), [folder.join("Load from Blender.dsa")]);
    }

    #[test]
    fn a_recorded_and_listed_folder_counts_once() {
        let s = Setup::new();
        let folder = s.library(0, &["Load from Blender.dsa"]);
        // as the installer may have written it: other slashes, other case
        let other = folder.to_string_lossy().replace('\\', "/").to_uppercase();
        s.record(&json!({"scripts": {"folder": other, "files": {}}}).to_string());
        assert_eq!(s.found(), [folder.join("Load from Blender.dsa")]);
    }

    #[test]
    fn a_broken_record_is_ignored() {
        let s = Setup::new();
        for text in ["{not json", "[]", "{\"scripts\": null, \"old_scripts\": 3}", "{\"scripts\": {\"folder\": \"\"}}"] {
            s.record(text);
            assert!(s.found().is_empty(), "{text}");
        }
    }

    #[test]
    fn a_refusal_names_the_scripts_and_the_way_out() {
        let script = r"C:\lib\Scripts\Ropeway\Load from Blender.dsa";
        let said = refusal(&[PathBuf::from(script)]);
        for part in [script, "uninstall.cmd", "--no-daz"] {
            assert!(said.contains(part), "{part}: {said}");
        }
    }
}
