// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Which Daz scripts of the transfer are installed in the user's real content directories.
//!
//! An isolated Daz instance lists the real content directories, and Daz finds a script in the first one that holds it,
//! so a real install shadows the copy a test maps for its session. `accept menu`, `accept link --installed` and the Daz
//! part of `accept install` go on when the real copy has the same bytes as theirs, for that tells the same, and refuse
//! to run (exit 2) when it is another version or there are two. An install from before root plan item 70 does not
//! count: its folder is Scripts/DazBlenderBridge, where the plugin no longer looks. Reads the registry and the folders
//! only; changes nothing.

use super::{SCRIPTS_FOLDER, norm, slashes};
use crate::live::read_json;
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::fs;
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

/// The folders at Scripts/Ropeway in the installer's record (<home>\.ropeway\install.json), if any.
fn recorded_script_folders(home: &Path) -> Vec<PathBuf> {
    let Some(record) = read_json(&home.join(".ropeway").join("install.json")) else { return Vec::new() };
    std::iter::once(&record["scripts"])
        .chain(super::items(&record["old_scripts"]))
        .filter_map(|e| e["folder"].as_str())
        .map(PathBuf::from)
        .filter(|f| norm(&f.to_string_lossy()).ends_with(r"\scripts\ropeway"))
        .collect()
}

/// The folders with a menu script in `content_dirs` or named by the installer's record, each once.
fn script_folders(content_dirs: &[PathBuf], home: &Path) -> Vec<PathBuf> {
    let mut seen = HashSet::new();
    content_dirs
        .iter()
        .map(|dir| dir.join(SCRIPTS_FOLDER))
        .chain(recorded_script_folders(home))
        .filter(|folder| seen.insert(norm(&folder.to_string_lossy())))
        .filter(|folder| SCRIPTS.iter().any(|name| folder.join(name).is_file()))
        .collect()
}

/// The user's real copy of the transfer's scripts, next to the one a live test brings.
#[derive(Debug, PartialEq)]
pub enum Real {
    /// None: Daz finds the test's copy once it is mapped.
    None,
    /// One folder with the same files: Daz runs these, and what they do is what the test's copy does.
    Same(PathBuf),
    /// Another version, or more than one folder: what to say before ending with 2.
    Other(String),
}

/// The files of a folder and their bytes.
fn files(folder: &Path) -> BTreeMap<String, Vec<u8>> {
    let entries = fs::read_dir(folder).into_iter().flatten().flatten().filter(|e| e.path().is_file());
    entries.map(|e| (e.file_name().to_string_lossy().into_owned(), fs::read(e.path()).unwrap_or_default())).collect()
}

fn compare(folders: &[PathBuf], ours: &Path) -> Real {
    let mine = files(ours);
    let differ = |folder: &Path| -> Vec<String> {
        let theirs = files(folder);
        let names: BTreeSet<&String> = mine.keys().chain(theirs.keys()).collect();
        names.into_iter().filter(|n| mine.get(*n) != theirs.get(*n)).cloned().collect()
    };
    match folders {
        [] => return Real::None,
        [folder] if differ(folder).is_empty() => return Real::Same(folder.clone()),
        _ => {}
    }
    let list: Vec<String> = folders.iter().map(|folder| {
        let names = differ(folder);
        let how = if names.is_empty() { "the same files".into() } else { format!("differs in {}", names.join(", ")) };
        format!("\n  {}: {how}", slashes(folder))
    }).collect();
    Real::Other(format!("Our Daz scripts in the real content directories are not those of {}, or there are two \
        copies:{}\nAn isolated Daz finds them before the test's own copy, so this test cannot check that copy. Install \
        this build there or uninstall them (ropeway uninstall) first (the user's real setup: ask first), or leave Daz \
        Studio out (accept install --no-daz).", ours.display(), list.concat()))
}

/// The scripts in the user's real setup against the folder `ours`.
pub fn real_scripts(ours: &Path) -> Real {
    compare(&script_folders(&real_content_dirs(), &env("USERPROFILE")), ours)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;
    use serde_json::json;

    /// Two libraries and a stand-in for %USERPROFILE%: never the real record.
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

        fn home(&self) -> PathBuf {
            self.dir.path().join("home")
        }

        fn record(&self, text: &str) {
            let folder = self.put(self.home().join(".ropeway"), &[]);
            fs::write(folder.join("install.json"), text).unwrap();
        }

        fn found(&self) -> Vec<PathBuf> {
            script_folders(&self.libs, &self.home())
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
        assert_eq!(s.found(), [folder]);
    }

    #[test]
    fn one_menu_script_is_enough() {
        let s = Setup::new();
        let folder = s.library(0, &["Send to Blender.dsa"]);
        assert_eq!(s.found(), [folder]);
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
        assert_eq!(s.found(), [folder]);
    }

    #[test]
    fn a_recorded_and_listed_folder_counts_once() {
        let s = Setup::new();
        let folder = s.library(0, &["Load from Blender.dsa"]);
        // as the installer may have written it: other slashes, other case
        let other = folder.to_string_lossy().replace('\\', "/").to_uppercase();
        s.record(&json!({"scripts": {"folder": other, "files": {}}}).to_string());
        assert_eq!(s.found(), [folder]);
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
    fn only_one_copy_with_the_same_files_is_used() {
        let s = Setup::new();
        let names = ["Load from Blender.dsa", "Send to Blender.dsa", "dbb_export.js"];
        let ours = s.put(s.dir.path().join("ours"), &names);
        assert_eq!(compare(&s.found(), &ours), Real::None);
        let real = s.library(0, &names);
        assert_eq!(compare(&s.found(), &ours), Real::Same(real.clone()));
        let said = |parts: &[&str]| {
            let Real::Other(said) = compare(&s.found(), &ours) else { panic!("not refused") };
            for part in parts.iter().chain(&["ropeway uninstall", "--no-daz"]) {
                assert!(said.contains(part), "{part}: {said}");
            }
        };
        // a changed file, one that is missing there, one that is only there
        fs::write(real.join("dbb_export.js"), "// other").unwrap();
        fs::remove_file(real.join("Send to Blender.dsa")).unwrap();
        fs::write(real.join("dbb_old.js"), "//").unwrap();
        said(&[&slashes(&real), "differs in Send to Blender.dsa, dbb_export.js, dbb_old.js"]);
        // two copies: which one Daz finds is not this test's to say
        fs::remove_file(real.join("dbb_old.js")).unwrap();
        s.library(0, &names);
        let second = s.library(1, &names);
        said(&[&slashes(&real), &slashes(&second), "the same files"]);
    }
}
