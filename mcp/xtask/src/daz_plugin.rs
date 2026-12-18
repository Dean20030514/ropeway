// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]`: build the Daz Studio plugin (daz/plugin,
//! dsp_DazBlenderMCP.dll) and run its tests: the mailbox core's and the dialog reader's (on Qt's offscreen platform,
//! so no window shows).
//!   --qt   Qt 6.10 msvc2022_64 devkit (default: $DBMCP_QT_DIR, else the first of %USERPROFILE%/Qt/6.10.3/msvc2022_64
//!          and %USERPROFILE%/Dev/Qt/6.10.3/msvc2022_64 that exists)
//!   --sdk  Daz Studio 6 SDK folder (default: $DAZ_SDK_DIR, else the DS 6.26 SDK where Daz Install Manager puts it);
//!          without one only the mailbox core, the dialog reader and their tests are built
//!   --out  build folder (default: build/daz-plugin)
//! Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH). Heavy: a native build, 4
//! workers. The test leaves a presence and two replies in a temporary folder; they must pass the server's record
//! checks (rust/src/records.rs). A build with the SDK whose tests passed leaves `STAMP` (the DLL's SHA-256) in the
//! build folder for `cargo xtask build-release`. Builds only, never installs. Exit code 0 = built and tested, 1 = a
//! step failed, 2 = a tool or folder is missing. Adapted from Ferry's xtask `daz_plugin.rs` (same author,
//! GPL-3.0-or-later).

use crate::records;
use crate::sha256;
use crate::util::{self, TempDir, take_value, walk};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, fs};

const JOBS: &str = "4"; // global rule: build tools use at most 4 workers
pub const DLL_NAME: &str = "dsp_DazBlenderMCP.dll";
const TESTS: [&str; 2] = ["dbmcp_mailbox_test", "dbmcp_busy_test"];

/// Written next to the build after a build with the SDK and its tests passed: the DLL's SHA-256. MSBuild leaves the
/// DLL alone when only comments or the tests changed, so its time can be older than the sources while it is current;
/// `cargo xtask build-release` takes this file's time instead when it names the DLL there.
pub const STAMP: &str = "built-from-sources.txt";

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

/// Files under `folder` whose path (relative, forward slashes) `matches` accepts.
fn found(folder: &Path, matches: &dyn Fn(&str) -> bool) -> Vec<PathBuf> {
    let files = walk(folder).map(|(files, _)| files).unwrap_or_default();
    files.into_iter().filter(|f| matches(f)).map(|f| folder.join(f)).collect()
}

/// Validates what the tests left in `folder` against SPEC.md; returns error strings.
pub fn check_samples(folder: &Path) -> Vec<String> {
    let mut errors = Vec::new();
    let in_folder = |f: &str, sub: &str| f.strip_prefix(sub).filter(|n| !n.contains('/')).map(str::to_string);
    let presence = found(folder, &|f| {
        in_folder(f, "presence/").is_some_and(|n| n.starts_with("daz-") && n.to_lowercase().ends_with(".json"))
    });
    let replies = found(folder, &|f| in_folder(f, "replies/").is_some_and(|n| n.to_lowercase().ends_with(".json")));
    for (record, paths, expected) in [("Presence", presence, 1), ("Reply", replies, 2)] {
        if paths.len() != expected {
            errors.push(format!("{record}: expected {expected} files, found {}", paths.len()));
        }
        for path in paths {
            let name = path.file_name().unwrap_or_default().to_string_lossy().into_owned();
            let message: Value = match fs::read_to_string(&path).map(|t| serde_json::from_str(&t)) {
                Ok(Ok(m)) => m,
                Ok(Err(e)) => {
                    errors.push(format!("{name}: not JSON: {e}"));
                    continue;
                }
                Err(e) => {
                    errors.push(format!("{name}: {e}"));
                    continue;
                }
            };
            errors.extend(records::validate(&message, record, true).into_iter().map(|e| format!("{name}: {e}")));
            if record == "Presence" && !message.get("busy_reason").is_some_and(Value::is_object) {
                errors.push(format!("{name}: no busy_reason (the test writes one at every limit, M13)"));
            }
        }
    }
    let leftovers = found(folder, &|f| f.to_lowercase().ends_with(".tmp"));
    errors.extend(leftovers.iter().map(|p| format!("left behind: {}", p.display())));
    errors
}

fn absolute(path: &str) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path))
}

/// The Qt devkit: --qt, $DBMCP_QT_DIR, else the first of the known folders that exists (else the first).
fn qt_dir(given: Option<String>, home: &Path) -> PathBuf {
    if let Some(q) = given {
        return absolute(&q);
    }
    if let Some(q) = util::env_nonempty("DBMCP_QT_DIR") {
        return PathBuf::from(q);
    }
    let candidates = [home.join("Qt").join("6.10.3").join("msvc2022_64"), home.join("Dev").join("Qt").join("6.10.3")
        .join("msvc2022_64")];
    candidates.iter().find(|q| q.is_dir()).unwrap_or(&candidates[0]).clone()
}

/// The SDK: --sdk, $DAZ_SDK_DIR, else where Daz Install Manager puts the DS 6.26 SDK when it is there. Read only: the
/// SDK is Daz's licensed code and stays outside this repository.
fn sdk_dir(given: Option<String>) -> Option<PathBuf> {
    if let Some(s) = given {
        return Some(absolute(&s));
    }
    if let Some(s) = util::env_nonempty("DAZ_SDK_DIR") {
        return Some(PathBuf::from(s));
    }
    let public = env::var_os("PUBLIC").map_or_else(|| PathBuf::from(r"C:\Users\Public"), PathBuf::from);
    let default = public.join("Documents").join("My DAZ 3D Library").join("Daz Studio 6.26+ BETA SDK Latest");
    default.is_dir().then_some(default)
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
    let root = util::root();
    let home = env::var_os("USERPROFILE").map(PathBuf::from).unwrap_or_default();
    let qt = qt_dir(qt, &home);
    let sdk = sdk_dir(sdk);
    let out = out.map(|o| absolute(&o)).unwrap_or_else(|| root.join("build").join("daz-plugin"));
    let generator = env::var("DBMCP_CMAKE_GENERATOR").unwrap_or_else(|_| "Visual Studio 18 2026".into());
    let Some(cmake) = find_cmake() else {
        println!("CMake not found: install Visual Studio 2026 with C++ or put cmake on PATH");
        return 2;
    };
    if !qt.join("lib").join("cmake").join("Qt6").join("Qt6Config.cmake").is_file() {
        println!("Qt devkit not found at {} (--qt or DBMCP_QT_DIR)", qt.display());
        return 2;
    }
    if let Some(s) = &sdk
        && !s.is_dir()
    {
        println!("Daz Studio SDK not found at {}", s.display());
        return 2;
    }
    println!("SDK: {}", sdk.as_ref().map_or_else(|| "none (mailbox core and its test only)".into(), |s| s.display().to_string()));

    let source = root.join("daz").join("plugin");
    let configure: Vec<String> = vec!["-S".into(), source.display().to_string(), "-B".into(), out.display().to_string(),
        "-G".into(), generator, "-A".into(), "x64".into(), format!("-DCMAKE_PREFIX_PATH={}", qt.display()),
        format!("-DDAZ_SDK_DIR={}", sdk.as_ref().map(|s| s.display().to_string()).unwrap_or_default())];
    let build: Vec<String> =
        ["--build", &out.display().to_string(), "--config", "Release", "--parallel", JOBS].map(String::from).to_vec();
    for step in [configure, build] {
        println!("> {} {}", cmake.display(), step.join(" "));
        if !matches!(Command::new(&cmake).args(&step).status(), Ok(s) if s.success()) {
            return 1;
        }
    }
    let dll = out.join("Release").join(DLL_NAME);
    if sdk.is_some() {
        if !dll.is_file() {
            println!("not built: {}", dll.display());
            return 1;
        }
        println!("plugin: {}", dll.display());
    }

    let tmp = match TempDir::new("dbmcp-plugin-test-") {
        Ok(t) => t,
        Err(e) => {
            println!("no temporary folder: {e}");
            return 1;
        }
    };
    let samples = tmp.path().join("samples");
    let path = env::join_paths(std::iter::once(qt.join("bin")).chain(env::split_paths(&env::var_os("PATH").unwrap_or_default())))
        .unwrap_or_default();
    for name in TESTS {
        let test = out.join("Release").join(format!("{name}.exe"));
        let log = tmp.path().join(format!("{name}.txt")); // QtTest's own output to a pipe gets lost: log to a file
        println!("> {}", test.display());
        let status = Command::new(&test)
            .arg("-o")
            .arg(format!("{},txt", log.display()))
            .env("PATH", &path)
            .env("DBMCP_MAILBOX", tmp.path().join("mailbox")) // never the user's mailbox
            .env("DBMCP_MAILBOX_SAMPLES", &samples)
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
    let mut errors = check_samples(&samples);
    if tmp.path().join("mailbox").exists() {
        errors.push("the test wrote into $DBMCP_MAILBOX".into());
    }
    for e in &errors {
        println!("sample: {e}");
    }
    println!("samples: {}", if errors.is_empty() { "ok (presence and replies pass the server's record checks)" } else { "FAIL" });
    if !errors.is_empty() {
        return 1;
    }
    if sdk.is_some()
        && let Err(e) = write_stamp(&out)
    {
        println!("writing {STAMP}: {e}");
        return 1;
    }
    0
}

fn write_stamp(out: &Path) -> std::io::Result<()> {
    let digest = sha256::file(&out.join("Release").join(DLL_NAME))?;
    fs::write(out.join(STAMP), format!("{digest}\n"))
}

/// When the DLL in `out` was last built from its sources: the stamp's time if it names this DLL, else the DLL's own.
pub fn built_at(out: &Path) -> std::io::Result<std::time::SystemTime> {
    let dll = out.join("Release").join(DLL_NAME);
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
    use serde_json::json;

    fn program() -> Value {
        json!({"app": "DAZ Studio", "app_version": "6.26.0.4", "plugin_version": "0.2.0"})
    }

    fn presence(busy: bool) -> Value {
        let mut p = json!({"format": records::FORMAT, "format_version": records::VERSION, "program": program(),
            "pid": 4242, "started": "2026-12-17T00:00:00Z", "updated": "2026-12-17T00:00:01Z", "busy": busy,
            "tools": ["get_scene_summary"]});
        if busy {
            p["busy_reason"] = json!({"kind": "dialog", "title": "x"});
        }
        p
    }

    /// The samples the tests leave pass only when every record is valid, both kinds are there, presence has a
    /// busy_reason and no temporary file is left.
    #[test]
    fn bad_or_missing_samples_are_reported() {
        let tmp = scratch("samples");
        let dir = tmp.path();
        fs::create_dir_all(dir.join("presence")).unwrap();
        fs::create_dir_all(dir.join("replies")).unwrap();
        fs::write(dir.join("presence").join("daz-1.json"), "{}").unwrap();
        fs::write(dir.join("presence").join("left.tmp"), "").unwrap();
        fs::write(dir.join("replies").join("a.json"), "not json").unwrap();
        let errors = check_samples(dir);
        assert!(errors.iter().any(|e| e.starts_with("daz-1.json: ") && !e.contains("busy_reason")), "{errors:?}");
        assert!(errors.contains(&"daz-1.json: no busy_reason (the test writes one at every limit, M13)".into()), "{errors:?}");
        assert!(errors.contains(&"Reply: expected 2 files, found 1".to_string()), "{errors:?}");
        assert!(errors.iter().any(|e| e.starts_with("a.json: not JSON")), "{errors:?}");
        assert!(errors.iter().any(|e| e.starts_with("left behind: ") && e.ends_with("left.tmp")), "{errors:?}");
    }

    #[test]
    fn good_samples_pass() {
        let tmp = scratch("good");
        let dir = tmp.path();
        fs::create_dir_all(dir.join("presence")).unwrap();
        fs::create_dir_all(dir.join("replies")).unwrap();
        let p = presence(true);
        assert_eq!(records::validate(&p, "Presence", true), Vec::<String>::new(), "the sample itself is valid");
        fs::write(dir.join("presence").join("daz-4242.json"), p.to_string()).unwrap();
        for (i, id) in ["0123456789abcdef0123456789abcdef", "fedcba9876543210fedcba9876543210"].iter().enumerate() {
            let reply = json!({"format": records::FORMAT, "format_version": records::VERSION, "id": id,
                "created": "2026-12-17T00:00:02Z", "program": program(), "pid": 4242, "ok": true,
                "content": [{"type": "text", "text": format!("{i}")}], "error": null, "seconds": 0.5});
            fs::write(dir.join("replies").join(format!("{id}.json")), reply.to_string()).unwrap();
        }
        assert_eq!(check_samples(dir), Vec::<String>::new());
        fs::write(dir.join("presence").join("daz-4242.json"), presence(false).to_string()).unwrap();
        assert_eq!(check_samples(dir), ["daz-4242.json: no busy_reason (the test writes one at every limit, M13)"]);
    }

    /// A DLL MSBuild did not relink counts as built when the stamp names it; a stamp for another DLL does not count.
    #[test]
    fn the_stamp_dates_the_build_only_for_its_dll() {
        use std::time::{Duration, SystemTime};
        let tmp = scratch("stamp");
        let out = tmp.path();
        fs::create_dir_all(out.join("Release")).unwrap();
        let dll = out.join("Release").join(DLL_NAME);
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
}
