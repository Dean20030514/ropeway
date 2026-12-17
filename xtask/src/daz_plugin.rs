// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]`: build the Daz Studio plugin (daz/plugin)
//! and run its mailbox test.
//!   --qt   Qt 6.10 msvc2022_64 devkit (default: $DBB_QT_DIR, else %USERPROFILE%/Qt/6.10.3/msvc2022_64)
//!   --sdk  Daz Studio 6 SDK folder (default: $DAZ_SDK_DIR); without it only the mailbox core and its test are built
//!   --out  build folder (default: build/daz-plugin)
//! Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH) and cargo, which CMake runs for
//! the plugin's Rust mailbox library (daz/plugin/mailbox). Heavy: a native build, 4 workers. The test calls the
//! library through its Qt wrapper and writes one presence and one reply into a temporary folder; they must pass the mailbox validator
//! of `src/dbb_format` (run with Python until plan item 29). A full build that passed leaves `STAMP` in the build
//! folder for `cargo xtask build-release`. Exit code 0 = built and tested, 1 = a step failed, 2 = a tool or folder is
//! missing.

use crate::util::{self, TempDir, take_value, walk};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

const JOBS: &str = "4"; // global rule: build tools use at most 4 workers

/// Checks one mailbox message against SPEC.md with dbb_format's validator: argv = src folder, record, file.
const VALIDATE: &str = "import json, sys
sys.path.insert(0, sys.argv[1])
from dbb_format.schema import validate_mailbox_message
with open(sys.argv[3], encoding='utf-8') as f:
    message = json.load(f)
for e in validate_mailbox_message(message, sys.argv[2]):
    print(e)
";

fn find_cmake() -> Option<PathBuf> {
    if let Some(found) = util::which("cmake") {
        return Some(found);
    }
    let x86 = env::var_os("ProgramFiles(x86)").map_or_else(|| PathBuf::from(r"C:\Program Files (x86)"), PathBuf::from);
    let vswhere = x86.join("Microsoft Visual Studio").join("Installer").join("vswhere.exe");
    let out = Command::new(vswhere).args(["-latest", "-products", "*", "-property", "installationPath"]).output().ok()?;
    String::from_utf8_lossy(&out.stdout).lines().map(|vs| {
        Path::new(vs.trim()).join(r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe")
    }).find(|p| p.is_file())
}

/// Files under `folder` whose path (relative, forward slashes) `matches` accepts.
fn found(folder: &Path, matches: &dyn Fn(&str) -> bool) -> Vec<PathBuf> {
    walk(folder).map(|(files, _)| files).unwrap_or_default().into_iter().filter(|f| matches(f)).map(|f| folder.join(f)).collect()
}

/// Validates what the test left in `folder` against SPEC.md; returns error strings.
fn check_samples(python: &Path, folder: &Path) -> Vec<String> {
    let mut errors = Vec::new();
    let src = util::root().join("src");
    let presence = found(folder, &|f| {
        f.strip_prefix("presence/").is_some_and(|n| !n.contains('/') && n.starts_with("daz-") && n.ends_with(".json"))
    });
    let replies = found(folder, &|f| f.strip_prefix("replies/").is_some_and(|n| !n.contains('/') && n.ends_with(".json")));
    for (record, paths) in [("MailboxPresence", presence), ("MailboxReply", replies)] {
        if paths.len() != 1 {
            errors.push(format!("{record}: expected one file, found {}", paths.len()));
        }
        for path in paths {
            let name = path.file_name().unwrap_or_default().to_string_lossy().into_owned();
            match Command::new(python).args(["-I", "-c", VALIDATE]).arg(&src).arg(record).arg(&path).output() {
                Ok(out) if out.status.success() => {
                    errors.extend(String::from_utf8_lossy(&out.stdout).lines().map(|e| format!("{name}: {e}")));
                }
                Ok(out) => errors.push(format!("{name}: validator failed: {}", String::from_utf8_lossy(&out.stderr).trim())),
                Err(e) => errors.push(format!("{name}: validator not started: {e}")),
            }
        }
    }
    errors.extend(found(folder, &|f| f.ends_with(".tmp")).iter().map(|p| format!("left behind: {}", p.display())));
    errors
}

fn absolute(path: &str) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path))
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
    let root = util::root();
    let home = env::var_os("USERPROFILE").map(PathBuf::from).unwrap_or_default();
    let qt = qt.map(|q| absolute(&q)).or_else(|| util::env_nonempty("DBB_QT_DIR").map(PathBuf::from))
        .unwrap_or_else(|| home.join("Qt").join("6.10.3").join("msvc2022_64"));
    let sdk = sdk.map(|s| absolute(&s)).or_else(|| util::env_nonempty("DAZ_SDK_DIR").map(PathBuf::from));
    let out = out.map(|o| absolute(&o)).unwrap_or_else(|| root.join("build").join("daz-plugin"));
    let generator = env::var("DBB_CMAKE_GENERATOR").unwrap_or_else(|_| "Visual Studio 18 2026".into());
    let Some(cmake) = find_cmake() else {
        println!("CMake not found: install Visual Studio 2026 with C++ or put cmake on PATH");
        return 2;
    };
    if !qt.join("lib").join("cmake").join("Qt6").join("Qt6Config.cmake").is_file() {
        println!("Qt devkit not found at {} (--qt or DBB_QT_DIR)", qt.display());
        return 2;
    }
    if let Some(s) = &sdk
        && !s.is_dir()
    {
        println!("Daz Studio SDK not found at {}", s.display());
        return 2;
    }
    let python = match util::require_python("checking the mailbox samples") {
        Ok(p) => p,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };

    let source = root.join("daz").join("plugin");
    let mut configure: Vec<String> = vec!["-S".into(), source.display().to_string(), "-B".into(), out.display().to_string(),
        "-G".into(), generator, "-A".into(), "x64".into(), format!("-DCMAKE_PREFIX_PATH={}", qt.display())];
    if let Some(s) = &sdk {
        configure.push(format!("-DDAZ_SDK_DIR={}", s.display()));
    }
    let build: Vec<String> =
        ["--build", &out.display().to_string(), "--config", "Release", "--parallel", JOBS].map(String::from).to_vec();
    for step in [configure, build] {
        println!("> {} {}", cmake.display(), step.join(" "));
        if !matches!(Command::new(&cmake).args(&step).status(), Ok(s) if s.success()) {
            return 1;
        }
    }

    let test = out.join("Release").join("dbb_mailbox_test.exe");
    let tmp = match TempDir::new("dbb-plugin-test-") {
        Ok(t) => t,
        Err(e) => {
            println!("no temporary folder: {e}");
            return 1;
        }
    };
    let samples = tmp.path().join("samples");
    let path = env::join_paths(std::iter::once(qt.join("bin")).chain(env::split_paths(&env::var_os("PATH").unwrap_or_default())))
        .unwrap_or_default();
    let log = tmp.path().join("test.txt"); // QtTest's own output to a pipe gets lost: log to a file
    println!("> {}", test.display());
    let status = Command::new(&test)
        .arg("-o")
        .arg(format!("{},txt", log.display()))
        .env("PATH", path)
        .env("DBB_MAILBOX", tmp.path().join("mailbox")) // never the user's shared mailbox
        .env("DBB_MAILBOX_SAMPLES", &samples)
        .status();
    if let Ok(text) = fs::read(&log) {
        print!("{}", String::from_utf8_lossy(&text));
    }
    if !matches!(status, Ok(s) if s.success()) {
        return 1;
    }
    let mut errors = check_samples(&python, &samples);
    if tmp.path().join("mailbox").exists() {
        errors.push("the test wrote into $DBB_MAILBOX".into());
    }
    for e in &errors {
        println!("sample: {e}");
    }
    println!("samples: {}", if errors.is_empty() { "ok (presence and reply pass the Python validator)" } else { "FAIL" });
    if errors.is_empty()
        && with_sdk(&out)
        && let Err(e) = write_stamp(&out)
    {
        println!("writing {STAMP}: {e}");
        return 1;
    }
    u8::from(!errors.is_empty())
}

/// Written next to the build after a full build (with the SDK) and its test passed: the DLL's SHA-256. MSBuild leaves
/// the DLL alone when only comments or the test changed, so its time can be older than the sources while it is
/// current; `cargo xtask build-release` takes this file's time instead when it names the DLL there.
pub const STAMP: &str = "built-from-sources.txt";

/// Whether the build in `out` built the plugin: CMake keeps DAZ_SDK_DIR in its cache, so a build without --sdk still
/// builds it after one with.
fn with_sdk(out: &Path) -> bool {
    fs::read_to_string(out.join("CMakeCache.txt")).is_ok_and(|cache| {
        cache.lines().any(|l| l.strip_prefix("DAZ_SDK_DIR:PATH=").is_some_and(|v| !v.trim().is_empty()))
    })
}

fn write_stamp(out: &Path) -> std::io::Result<()> {
    let digest = sha256::file(&out.join("Release").join(crate::release::DLL_NAME))?;
    fs::write(out.join(STAMP), format!("{digest}\n"))
}

/// When the DLL in `out` was last built from its sources: the stamp's time if it names this DLL, else the DLL's own.
pub fn built_at(out: &Path) -> std::io::Result<std::time::SystemTime> {
    let dll = out.join("Release").join(crate::release::DLL_NAME);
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

    /// A sample the validator rejects, a missing one and a leftover temporary file each fail the build. Skipped
    /// without a Python on PATH.
    #[test]
    fn bad_or_missing_samples_are_reported() {
        let Some(python) = util::python() else { return };
        let tmp = scratch("samples");
        fs::create_dir_all(tmp.path().join("presence")).unwrap();
        fs::write(tmp.path().join("presence").join("daz-1.json"), "{}").unwrap();
        fs::write(tmp.path().join("presence").join("left.tmp"), "").unwrap();
        let errors = check_samples(&python, tmp.path());
        assert!(errors.iter().any(|e| e.starts_with("daz-1.json: ") && !e.contains("validator")), "{errors:?}");
        assert!(errors.contains(&"MailboxReply: expected one file, found 0".to_string()), "{errors:?}");
        assert!(errors.iter().any(|e| e.starts_with("left behind: ") && e.ends_with("left.tmp")), "{errors:?}");
    }

    /// A DLL MSBuild did not relink counts as built when the stamp names it; a stamp for another DLL does not count.
    #[test]
    fn the_stamp_dates_the_build_only_for_its_dll() {
        use std::time::{Duration, SystemTime};
        let tmp = scratch("stamp");
        let out = tmp.path();
        fs::create_dir_all(out.join("Release")).unwrap();
        let dll = out.join("Release").join(crate::release::DLL_NAME);
        fs::write(&dll, b"dll").unwrap();
        let old = SystemTime::now() - Duration::from_secs(5 * 86400);
        fs::File::options().write(true).open(&dll).unwrap().set_modified(old).unwrap();
        assert_eq!(built_at(out).unwrap(), old);
        write_stamp(out).unwrap();
        let stamped = fs::metadata(out.join(STAMP)).unwrap().modified().unwrap();
        assert!(stamped > old);
        assert_eq!(built_at(out).unwrap(), stamped);
        fs::write(&dll, b"another dll").unwrap();
        fs::File::options().write(true).open(&dll).unwrap().set_modified(old).unwrap();
        assert_eq!(built_at(out).unwrap(), old);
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
