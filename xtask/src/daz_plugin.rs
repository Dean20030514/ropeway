// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]`: build a side's Daz Studio plugin
//! (daz/plugin: dsp_DazBlenderMCP.dll or dsp_DazBlenderBridge.dll) and run its tests, on Qt's offscreen platform, so no
//! window shows.
//!   --qt   Qt 6.10 msvc2022_64 devkit (default: $ROPEWAY_QT_DIR, else the first of
//!          %USERPROFILE%/Qt/6.10.3/msvc2022_64 and %USERPROFILE%/Dev/Qt/6.10.3/msvc2022_64 that exists)
//!   --sdk  Daz Studio 6 SDK folder (default: $DAZ_SDK_DIR; for mcp's else the DS 6.26 SDK where Daz Install Manager
//!          puts it). Without one only what needs no SDK is built and tested: the mailbox library, mcp's dialog reader
//!   --out  build folder (default: the side's build/daz-plugin)
//! Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH) and cargo, which CMake runs for
//! both plugins' Rust mailbox library (crates/mailbox-c, root plan item 69), whose Qt side each build tests in its own
//! process. Heavy: a native build, 4 workers. A build with the SDK whose tests passed leaves `STAMP` (the DLL's SHA-256)
//! in the build folder for `cargo xtask build-release`. Builds only, never installs. Exit code 0 = built and tested,
//! 1 = a step failed, 2 = a tool or folder is missing.

use crate::side::{self, Side};
use crate::util::{self, TempDir, take_value};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

const JOBS: &str = "4"; // global rule: build tools use at most 4 workers

/// Written next to the build after a build with the SDK and its tests passed: the DLL's SHA-256. MSBuild leaves the
/// DLL alone when only comments or the tests changed, so its time can be older than the sources while it is current;
/// `cargo xtask build-release` takes this file's time instead when it names the DLL there.
pub const STAMP: &str = "built-from-sources.txt";

/// The file name of the side's plugin.
pub fn dll(side: Side) -> &'static str {
    match side {
        Side::Mcp => "dsp_DazBlenderMCP.dll",
        Side::Bridge => "dsp_DazBlenderBridge.dll",
    }
}

/// The side's test programs.
fn tests_of(side: Side) -> &'static [&'static str] {
    match side {
        Side::Mcp => &["ropeway_mailbox_test", "dbmcp_busy_test"],
        Side::Bridge => &["ropeway_mailbox_test"],
    }
}

fn find_cmake() -> Option<PathBuf> {
    if let Some(found) = util::which("cmake") {
        return Some(found);
    }
    let x86 = env::var_os("ProgramFiles(x86)").map_or_else(|| PathBuf::from(r"C:\Program Files (x86)"), PathBuf::from);
    let vswhere = x86.join("Microsoft Visual Studio").join("Installer").join("vswhere.exe");
    let out = Command::new(vswhere).args(["-latest", "-products", "*", "-property", "installationPath"]).output().ok()?;
    String::from_utf8_lossy(&out.stdout)
        .lines()
        .map(|vs| Path::new(vs.trim()).join(r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"))
        .find(|p| p.is_file())
}

fn absolute(path: &str) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path))
}

/// The Qt devkit: --qt, $ROPEWAY_QT_DIR, else the first of the known folders that exists (else the first).
fn qt_dir(given: Option<&str>) -> PathBuf {
    if let Some(q) = given {
        return absolute(q);
    }
    if let Some(q) = util::env_nonempty("ROPEWAY_QT_DIR") {
        return PathBuf::from(q);
    }
    let home = env::var_os("USERPROFILE").map(PathBuf::from).unwrap_or_default();
    let candidates = [home.join("Qt"), home.join("Dev").join("Qt")].map(|q| q.join("6.10.3").join("msvc2022_64"));
    candidates.iter().find(|q| q.is_dir()).unwrap_or(&candidates[0]).clone()
}

/// The SDK: --sdk, $DAZ_SDK_DIR, else for mcp where Daz Install Manager puts the DS 6.26 SDK when it is there. Read
/// only: the SDK is Daz's licensed code and stays outside this repository.
fn sdk_dir(side: Side, given: Option<&str>) -> Option<PathBuf> {
    if let Some(s) = given {
        return Some(absolute(s));
    }
    if let Some(s) = util::env_nonempty("DAZ_SDK_DIR") {
        return Some(PathBuf::from(s));
    }
    let public = env::var_os("PUBLIC").map_or_else(|| PathBuf::from(r"C:\Users\Public"), PathBuf::from);
    let default = public.join("Documents").join("My DAZ 3D Library").join("Daz Studio 6.26+ BETA SDK Latest");
    (side == Side::Mcp && default.is_dir()).then_some(default)
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let (qt, sdk, out) = match (take_value(&mut args, "--qt"), take_value(&mut args, "--sdk"), take_value(&mut args, "--out")) {
        (Ok(q), Ok(s), Ok(o)) if args.is_empty() => (q, s, o),
        _ => {
            println!("usage: cargo xtask build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]");
            return 2;
        }
    };
    if !cfg!(windows) {
        println!("build-daz-plugin needs Windows (Visual Studio 2026)");
        return 2;
    }
    if out.is_some() && side::sides().is_ok_and(|sides| sides.len() > 1) {
        println!("--out is one side's build folder: run it in mcp\\ or bridge\\");
        return 2;
    }
    side::each(|side| build(side, qt.as_deref(), sdk.as_deref(), out.as_deref()))
}

fn build(side: Side, qt: Option<&str>, sdk: Option<&str>, out: Option<&str>) -> u8 {
    let root = side.root();
    let (qt, sdk) = (qt_dir(qt), sdk_dir(side, sdk));
    let out = out.map_or_else(|| root.join("build").join("daz-plugin"), absolute);
    let generator = env::var("ROPEWAY_CMAKE_GENERATOR").unwrap_or_else(|_| "Visual Studio 18 2026".into());
    let Some(cmake) = find_cmake() else {
        println!("CMake not found: install Visual Studio 2026 with C++ or put cmake on PATH");
        return 2;
    };
    if !qt.join("lib").join("cmake").join("Qt6").join("Qt6Config.cmake").is_file() {
        println!("Qt devkit not found at {} (--qt or ROPEWAY_QT_DIR)", qt.display());
        return 2;
    }
    if let Some(s) = &sdk
        && !s.is_dir()
    {
        println!("Daz Studio SDK not found at {}", s.display());
        return 2;
    }
    let source = root.join("daz").join("plugin");
    let mut configure: Vec<String> = vec!["-S".into(), source.display().to_string(), "-B".into(), out.display().to_string(),
        "-G".into(), generator, "-A".into(), "x64".into(), format!("-DCMAKE_PREFIX_PATH={}", qt.display())];
    // Ferry's without one keeps the SDK of the build folder's last configure; mcp's then builds without any
    if side == Side::Mcp || sdk.is_some() {
        configure.push(format!("-DDAZ_SDK_DIR={}", sdk.as_ref().map(|s| s.display().to_string()).unwrap_or_default()));
    }
    let build: Vec<String> =
        ["--build", &out.display().to_string(), "--config", "Release", "--parallel", JOBS].map(String::from).to_vec();
    for step in [configure, build] {
        println!("> {} {}", cmake.display(), step.join(" "));
        if !matches!(Command::new(&cmake).args(&step).status(), Ok(s) if s.success()) {
            return 1;
        }
    }
    let plugin = out.join("Release").join(dll(side));
    let whole = with_sdk(&out);
    if !whole {
        println!("no SDK: the plugin itself is not built");
    } else if !plugin.is_file() {
        println!("not built: {}", plugin.display());
        return 1;
    } else {
        println!("plugin: {}", plugin.display());
    }

    let tmp = match TempDir::new("xtask-plugin-test-") {
        Ok(t) => t,
        Err(e) => {
            println!("no temporary folder: {e}");
            return 1;
        }
    };
    let mailbox = tmp.path().join("mailbox"); // the default folder while they run: they must not use it
    let path = env::join_paths(std::iter::once(qt.join("bin")).chain(env::split_paths(&env::var_os("PATH").unwrap_or_default())))
        .unwrap_or_default();
    for name in tests_of(side) {
        let test = out.join("Release").join(format!("{name}.exe"));
        let log = tmp.path().join(format!("{name}.txt")); // QtTest's own output to a pipe gets lost: log to a file
        println!("> {}", test.display());
        let status = Command::new(&test)
            .arg("-o")
            .arg(format!("{},txt", log.display()))
            .env("PATH", &path)
            .env(dazblender_mailbox::mailbox::ENV, &mailbox)
            .env("QT_QPA_PLATFORM", "offscreen") // widgets, no window
            .env("QT_PLUGIN_PATH", qt.join("plugins"))
            .status();
        if let Ok(text) = fs::read(&log) {
            print!("{}", String::from_utf8_lossy(&text));
        }
        if !matches!(status, Ok(s) if s.success()) {
            return 1;
        }
    }
    if mailbox.exists() {
        println!("FAIL: a test wrote into ${}", dazblender_mailbox::mailbox::ENV);
        return 1;
    }
    if whole && let Err(e) = write_stamp(&out, dll(side)) {
        println!("writing {STAMP}: {e}");
        return 1;
    }
    0
}

/// Whether the build in `out` builds the plugin: CMake keeps DAZ_SDK_DIR in its cache, so one of Ferry's without --sdk
/// still builds it after one with.
fn with_sdk(out: &Path) -> bool {
    fs::read_to_string(out.join("CMakeCache.txt")).is_ok_and(|cache| {
        cache.lines().any(|l| l.strip_prefix("DAZ_SDK_DIR:PATH=").is_some_and(|v| !v.trim().is_empty()))
    })
}

fn write_stamp(out: &Path, dll: &str) -> std::io::Result<()> {
    let digest = sha256::file(&out.join("Release").join(dll))?;
    fs::write(out.join(STAMP), format!("{digest}\n"))
}

/// When the plugin `dll` in `out` was last built from its sources: the stamp's time if it names this DLL, else the
/// DLL's own.
pub fn built_at(out: &Path, dll: &str) -> std::io::Result<std::time::SystemTime> {
    let dll = out.join("Release").join(dll);
    let own = fs::metadata(&dll)?.modified()?;
    let stamp = out.join(STAMP);
    let names_it = fs::read_to_string(&stamp).ok().is_some_and(|s| sha256::file(&dll).is_ok_and(|d| s.trim() == d));
    match fs::metadata(&stamp).and_then(|m| m.modified()) {
        Ok(t) if names_it => Ok(t.max(own)),
        _ => Ok(own),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

    /// A DLL MSBuild did not relink counts as built when the stamp names it; a stamp for another DLL does not count.
    #[test]
    fn the_stamp_dates_the_build_only_for_its_dll() {
        use std::time::{Duration, SystemTime};
        let tmp = scratch("stamp");
        let (out, name) = (tmp.path(), dll(Side::Bridge));
        fs::create_dir_all(out.join("Release")).unwrap();
        let dll = out.join("Release").join(name);
        fs::write(&dll, b"dll").unwrap();
        let old = SystemTime::now() - Duration::from_secs(5 * 86400);
        fs::File::options().write(true).open(&dll).unwrap().set_modified(old).unwrap();
        assert_eq!(built_at(out, name).unwrap(), old);
        write_stamp(out, name).unwrap();
        let stamped = fs::metadata(out.join(STAMP)).unwrap().modified().unwrap();
        assert!(stamped > old);
        assert_eq!(built_at(out, name).unwrap(), stamped);
        fs::write(&dll, b"another dll").unwrap();
        fs::File::options().write(true).open(&dll).unwrap().set_modified(old).unwrap();
        assert_eq!(built_at(out, name).unwrap(), old);
    }

    #[test]
    fn the_sdk_is_read_from_cmakes_cache() {
        let tmp = scratch("cache");
        assert!(!with_sdk(tmp.path()));
        fs::write(tmp.path().join("CMakeCache.txt"), "X:BOOL=ON\nDAZ_SDK_DIR:PATH=\n").unwrap();
        assert!(!with_sdk(tmp.path()));
        fs::write(tmp.path().join("CMakeCache.txt"), "DAZ_SDK_DIR:PATH=C:/sdk\n").unwrap();
        assert!(with_sdk(tmp.path()));
    }
}
