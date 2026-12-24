// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask pymodule`: builds `crates/dbb-format-py` (Ferry plan item 29, release profile; the exchange format and,
//! since root plan item 71, the mailbox of the whole extension) and puts the module into `bridge/src/` as
//! `dbb_format.pyd` (Windows) or `dbb_format.abi3.so` (Linux), where both sides' Python tests import it. `src/` holds
//! nothing else and is not committed (`.gitignore`). `check` runs this first. The extension takes the module from
//! `target/` instead (`compile`, `blender_ext.rs`): a Python process that imported dbb_format from src/ keeps that copy
//! open on Windows.

use crate::util;
use sha256::Sha256;
use std::ffi::OsString;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::fs;

/// What the module is built from in this repository, besides Cargo.lock: its crate and the crates that one uses
const CRATES: [&str; 3] = ["bridge/crates/dbb-format-py", "bridge/crates/dbb-format", "crates/mailbox"];

/// The module's file name on this platform
pub fn file_name() -> &'static str {
    if cfg!(windows) { "dbb_format.pyd" } else { "dbb_format.abi3.so" }
}

/// Where the Python tests import the module from: bridge/src
fn folder() -> PathBuf {
    util::bridge().join("src")
}

/// The build the sources in the repository at `root` make: the extension's version and a hash of what the module is
/// built from, the same for the same sources on every platform, so that cargo does not rebuild it and one zip can hold
/// both platforms' modules.
fn build_id(root: &Path, version: &str) -> io::Result<String> {
    let mut files = vec!["Cargo.lock".to_string()];
    for krate in CRATES {
        files.push(format!("{krate}/Cargo.toml"));
        let (sources, _) = util::walk(&root.join(krate).join("src"))?;
        files.extend(sources.into_iter().map(|f| format!("{krate}/src/{f}")));
    }
    let mut hash = Sha256::new();
    for name in &files {
        let data = fs::read(root.join(name))?;
        hash.update(format!("{name}\0{}\0", data.len()).as_bytes());
        hash.update(&data);
    }
    Ok(format!("{version}-{}", &hash.hex()[..16]))
}

/// Builds the module; the path cargo left it at (under the workspace's `target/`, `util::target_dir`) and its build id.
pub fn compile() -> Result<(PathBuf, String), String> {
    let id = build_id(&util::root(), &crate::blender_ext::version()).map_err(|e| format!("dbb_format's sources: {e}"))?;
    let mut cmd = Command::new(util::cargo());
    cmd.args(["build", "-p", "dbb-format-py", "--release", "--quiet"]).current_dir(util::root());
    cmd.env("ROPEWAY_MODULE_BUILD", &id); // the module's BUILD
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
    let name = if cfg!(windows) { "dbb_format_py.dll" } else { "libdbb_format_py.so" };
    Ok((util::target_dir().join("release").join(name), id))
}

/// Builds the module and copies it into `bridge/src/`; its path there.
pub fn build() -> Result<PathBuf, String> {
    let (built, _) = compile()?;
    let src = folder();
    fs::create_dir_all(&src).map_err(|e| format!("creating {}: {e}", src.display()))?;
    let dest = src.join(file_name());
    install(&built, &dest).map_err(|e| format!("copying {} to {}: {e}", built.display(), dest.display()))?;
    Ok(dest)
}

/// Copies the built module to `dest`. A Python that still has the old one loaded keeps it open, which Windows lets
/// rename but not overwrite: the old file is moved aside first, and old ones moved aside before are removed when
/// they can be.
fn install(built: &Path, dest: &Path) -> io::Result<()> {
    let aside = |n: usize| {
        let mut name: OsString = dest.as_os_str().into();
        name.push(format!(".old{n}"));
        PathBuf::from(name)
    };
    for n in 0..100 {
        let _ = fs::remove_file(aside(n));
    }
    if dest.exists() && fs::remove_file(dest).is_err() {
        let free = (0..100).map(aside).find(|p| !p.exists()).ok_or_else(|| io::Error::other("100 old modules"))?;
        fs::rename(dest, free)?;
    }
    fs::copy(built, dest).map(|_| ())
}

pub fn main(args: &[String]) -> u8 {
    if !args.is_empty() {
        println!("usage: cargo xtask pymodule");
        return 2;
    }
    match build() {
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
    fn the_build_id_follows_the_sources() {
        let id = build_id(&util::root(), "0.5.0").unwrap();
        assert!(id.starts_with("0.5.0-") && id.len() == 22, "{id}");
        assert_eq!(build_id(&util::root(), "0.5.0").unwrap(), id);
        // the same sources elsewhere have the same id; negative controls: a changed crate or Cargo.lock another one
        let tmp = scratch("module-id");
        let copy = tmp.path();
        for krate in CRATES {
            util::copy_tree(&util::root().join(krate), &copy.join(krate), &|name| name == "tests").unwrap();
        }
        let lock = util::root().join("Cargo.lock");
        fs::copy(&lock, copy.join("Cargo.lock")).unwrap();
        assert_eq!(build_id(copy, "0.5.0").unwrap(), id);
        fs::write(copy.join("Cargo.lock"), "# changed\n").unwrap();
        assert_ne!(build_id(copy, "0.5.0").unwrap(), id);
        fs::copy(&lock, copy.join("Cargo.lock")).unwrap();
        for krate in CRATES {
            let file = copy.join(krate).join("src").join("lib.rs");
            let text = fs::read(&file).unwrap();
            fs::write(&file, "// changed\n").unwrap();
            assert_ne!(build_id(copy, "0.5.0").unwrap(), id, "{krate}");
            fs::write(&file, text).unwrap();
        }
        assert_eq!(build_id(copy, "0.5.0").unwrap(), id);
    }

    /// CRATES names every crate of this repository that dbb-format-py is built from.
    #[test]
    fn the_crates_are_what_the_module_uses() {
        let mut found = vec![CRATES[0].to_string()];
        let mut next = 0;
        while let Some(krate) = found.get(next).cloned() {
            next += 1;
            let text = fs::read_to_string(util::root().join(&krate).join("Cargo.toml")).unwrap();
            let used = text.split_once("[dependencies]").map_or("", |(_, after)| after.split("\n[").next().unwrap());
            for path in used.lines().filter_map(|l| l.split_once("path = \"")?.1.split_once('"')).map(|(p, _)| p) {
                let mut parts: Vec<&str> = krate.split('/').collect();
                for part in path.split('/') {
                    if part == ".." { parts.pop().map(|_| ()).unwrap() } else { parts.push(part) }
                }
                let one = parts.join("/");
                if !found.contains(&one) {
                    found.push(one);
                }
            }
        }
        found.sort();
        let mut want = CRATES.map(String::from).to_vec();
        want.sort();
        assert_eq!(found, want);
    }

    #[cfg(windows)]
    #[test]
    fn a_loaded_module_is_moved_aside() {
        use std::os::windows::ffi::OsStrExt;
        use windows_sys::Win32::Foundation::FreeLibrary;
        use windows_sys::Win32::System::LibraryLoader::{LOAD_LIBRARY_AS_IMAGE_RESOURCE, LoadLibraryExW};
        let tmp = scratch("module-install");
        let (built, dest) = (tmp.path().join("new.dll"), tmp.path().join(file_name()));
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
        let aside = tmp.path().join(format!("{}.old0", file_name()));
        assert_eq!(fs::read(&aside).unwrap(), old);
        unsafe { FreeLibrary(module) };
        fs::write(&built, "newer").unwrap();
        install(&built, &dest).unwrap();
        assert_eq!(fs::read_to_string(&dest).unwrap(), "newer");
        assert!(!aside.exists(), "an old one no longer mapped is removed");
    }
}
