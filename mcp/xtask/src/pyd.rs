// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Blender extension's mailbox module, `mailbox.pyd` (pyd/, plan item 42): its build and where it goes.
//! `cargo xtask check` puts a debug build into src/dbmcp/ (git ignores it) for the tests' Python;
//! `build-blender-ext` puts one into the extension's dbmcp/, with `mailbox.build` naming the build, which the
//! extension compares with the module's BUILD (an update without a restart leaves the old module loaded).

use crate::sha256::Sha256;
use crate::util;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

pub const FILE: &str = "mailbox.pyd";
pub const BUILD_FILE: &str = "mailbox.build";
const PACKAGE: &str = "dbmcp-pyd";

/// The build of the module the sources make: the crate's version and a hash of what it is built from (the mailbox
/// crate, the pyd crate, the workspace's Cargo.lock in the folder above `root`, root plan item 56), the same for the
/// same sources so that cargo does not rebuild it.
pub fn build_id(root: &Path) -> io::Result<String> {
    let lock = root.parent().unwrap_or(root).join("Cargo.lock");
    let mut files = vec![("Cargo.lock".to_string(), lock)];
    for krate in ["mailbox", "pyd"] {
        files.push((format!("{krate}/Cargo.toml"), root.join(krate).join("Cargo.toml")));
        let mut sources: Vec<PathBuf> =
            fs::read_dir(root.join(krate).join("src"))?.filter_map(|e| Some(e.ok()?.path())).collect();
        sources.sort();
        for file in sources.into_iter().filter(|p| p.extension().is_some_and(|x| x == "rs")) {
            files.push((file.strip_prefix(root).unwrap_or(&file).to_string_lossy().replace('\\', "/"), file));
        }
    }
    let mut hash = Sha256::new();
    for (name, file) in &files {
        let data = fs::read(file)?;
        hash.update(format!("{name}\0{}\0", data.len()).as_bytes());
        hash.update(&data);
    }
    let hex = hash.hex();
    Ok(format!("{}-{}", version(root), &hex[..16]))
}

fn version(root: &Path) -> String {
    let manifest = fs::read_to_string(root.join("pyd").join("Cargo.toml")).unwrap_or_default();
    manifest
        .lines()
        .find_map(|l| l.strip_prefix("version = \"").and_then(|v| v.strip_suffix('"')))
        .unwrap_or("0.0.0")
        .to_string()
}

/// Build the module (`release`, the workspace's mcp-release profile, root plan item 56; or debug) with its build id;
/// returns (the built file, the id).
pub fn build(root: &Path, release: bool) -> Result<(PathBuf, String), String> {
    let id = build_id(root).map_err(|e| format!("the mailbox module's sources: {e}"))?;
    let cargo = std::env::var_os("CARGO").unwrap_or_else(|| "cargo".into());
    let mut cmd = Command::new(cargo);
    cmd.args(["build", "--package", PACKAGE]).env("DBMCP_MAILBOX_BUILD", &id).current_dir(root);
    if release {
        cmd.args(["--profile", "mcp-release"]);
    }
    if !matches!(cmd.status(), Ok(s) if s.success()) {
        let profile = if release { " --profile mcp-release" } else { "" };
        return Err(format!("cargo build --package {PACKAGE}{profile} failed"));
    }
    let profile = if release { "mcp-release" } else { "debug" };
    Ok((util::target_dir().join(profile).join("mailbox.dll"), id))
}

/// Copy the built module to `dest`. A Python that still has the old one loaded keeps it open, which Windows lets
/// rename but not overwrite: the old file is moved aside first, and old ones moved aside before are removed when
/// they can be.
pub fn install(built: &Path, dest: &Path) -> io::Result<()> {
    let folder = dest.parent().unwrap_or(Path::new("."));
    let aside = |n: usize| folder.join(format!("{FILE}.old{n}"));
    for n in 0..100 {
        let _ = fs::remove_file(aside(n));
    }
    if dest.exists() && fs::remove_file(dest).is_err() {
        let free = (0..100).map(aside).find(|p| !p.exists()).ok_or_else(|| io::Error::other("100 old modules"))?;
        fs::rename(dest, free)?;
    }
    fs::copy(built, dest).map(|_| ())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::{self, tests::scratch};

    #[test]
    fn the_build_id_follows_the_sources() {
        let root = util::root();
        let id = build_id(&root).unwrap();
        assert!(id.starts_with(&format!("{}-", version(&root))) && id.len() == version(&root).len() + 17, "{id}");
        assert_eq!(build_id(&root).unwrap(), id);
        // negative control: a copy whose mailbox crate differs gets another id; so does one whose Cargo.lock differs
        let tmp = scratch("pyd-id");
        let copy = tmp.path().join("mcp");
        for krate in ["mailbox", "pyd"] {
            fs::create_dir_all(copy.join(krate).join("src")).unwrap();
            fs::copy(root.join(krate).join("Cargo.toml"), copy.join(krate).join("Cargo.toml")).unwrap();
            for e in fs::read_dir(root.join(krate).join("src")).unwrap() {
                let e = e.unwrap();
                fs::copy(e.path(), copy.join(krate).join("src").join(e.file_name())).unwrap();
            }
        }
        let lock = util::workspace_root().join("Cargo.lock");
        fs::copy(&lock, tmp.path().join("Cargo.lock")).unwrap();
        assert_eq!(build_id(&copy).unwrap(), id, "the same sources elsewhere");
        fs::write(tmp.path().join("Cargo.lock"), "# changed\n").unwrap();
        assert_ne!(build_id(&copy).unwrap(), id, "another Cargo.lock");
        fs::copy(&lock, tmp.path().join("Cargo.lock")).unwrap();
        fs::write(copy.join("mailbox").join("src").join("lib.rs"), "// changed\n").unwrap();
        assert_ne!(build_id(&copy).unwrap(), id);
    }

    #[test]
    fn a_loaded_module_is_moved_aside() {
        use std::os::windows::ffi::OsStrExt;
        use windows_sys::Win32::Foundation::FreeLibrary;
        use windows_sys::Win32::System::LibraryLoader::{LOAD_LIBRARY_AS_IMAGE_RESOURCE, LoadLibraryExW};
        let tmp = scratch("pyd-install");
        let (built, dest) = (tmp.path().join("new.dll"), tmp.path().join(FILE));
        fs::write(&built, "new").unwrap();
        // an old module mapped as a loaded DLL is (any DLL does; mapped as an image, its code never runs)
        let system = std::env::var_os("SystemRoot").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
        fs::copy(system.join("System32").join("version.dll"), &dest).unwrap();
        let wide: Vec<u16> = dest.as_os_str().encode_wide().chain([0]).collect();
        let module = unsafe { LoadLibraryExW(wide.as_ptr(), std::ptr::null_mut(), LOAD_LIBRARY_AS_IMAGE_RESOURCE) };
        assert!(!module.is_null(), "mapping the old module");
        assert!(fs::remove_file(&dest).is_err(), "Windows refuses to delete a mapped DLL");
        let old = fs::read(&dest).unwrap();
        install(&built, &dest).unwrap();
        assert_eq!(fs::read_to_string(&dest).unwrap(), "new");
        assert_eq!(fs::read(tmp.path().join(format!("{FILE}.old0"))).unwrap(), old);
        unsafe { FreeLibrary(module) };
        fs::write(&built, "newer").unwrap();
        install(&built, &dest).unwrap();
        assert_eq!(fs::read_to_string(&dest).unwrap(), "newer");
        assert!(!tmp.path().join(format!("{FILE}.old0")).exists(), "an old one no longer mapped is removed");
    }
}
