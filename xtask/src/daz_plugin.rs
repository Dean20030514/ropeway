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
//!          puts it). Without one only what needs no SDK is built and tested: the mailbox core, mcp's dialog reader
//!   --out  build folder (default: the side's build/daz-plugin)
//! Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH) and cargo, which CMake runs for
//! the plugin's Rust mailbox library. Heavy: a native build, 4 workers. The mailbox test leaves records in a temporary
//! folder: mcp's a presence and two replies, which must pass the server's record checks (crates/mailbox), Ferry's one of
//! each, which must pass the mailbox validator of dbb-format (Ferry plan item 29.2). A build with the SDK whose tests
//! passed leaves `STAMP` (the DLL's SHA-256) in the build folder for `cargo xtask build-release`. Builds only, never
//! installs. Exit code 0 = built and tested, 1 = a step failed, 2 = a tool or folder is missing.

use crate::side::{self, Side};
use crate::util::{self, TempDir, take_value, walk};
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

/// What the side's tests are and leave.
struct Tests {
    programs: &'static [&'static str],
    /// the variable that names the plugin's mailbox: a scratch folder here, never the user's, that must stay unused
    mailbox: &'static str,
    /// the records left: name, folder, start of the file names, how many
    records: [(&'static str, &'static str, &'static str, usize); 2],
    /// what is wrong with the record of that name in this file
    check: fn(&Path, &str) -> Vec<String>,
}

fn tests_of(side: Side) -> Option<Tests> {
    match side {
        #[cfg(windows)]
        Side::Mcp => Some(Tests {
            programs: &["dbmcp_mailbox_test", "dbmcp_busy_test"],
            mailbox: "DBMCP_MAILBOX",
            records: [("Presence", "presence/", "daz-", 1), ("Reply", "replies/", "", 2)],
            check: check_mcp,
        }),
        #[cfg(not(windows))]
        Side::Mcp => None,
        Side::Bridge => Some(Tests {
            programs: &["dbb_mailbox_test"],
            mailbox: "DBB_MAILBOX",
            records: [("MailboxPresence", "presence/", "daz-", 1), ("MailboxReply", "replies/", "", 1)],
            check: check_bridge,
        }),
    }
}

#[cfg(windows)]
fn check_mcp(path: &Path, record: &str) -> Vec<String> {
    use serde_json::Value;
    let message: Value = match fs::read_to_string(path).map(|t| serde_json::from_str(&t)) {
        Ok(Ok(m)) => m,
        Ok(Err(e)) => return vec![format!("not JSON: {e}")],
        Err(e) => return vec![e.to_string()],
    };
    let mut errors = crate::records::validate(&message, record, true);
    if record == "Presence" && !message.get("busy_reason").is_some_and(Value::is_object) {
        errors.push("no busy_reason (the test writes one at every limit, M13)".into());
    }
    errors
}

/// Strict, as the Python validator was called before Ferry plan item 29.2.
fn check_bridge(path: &Path, record: &str) -> Vec<String> {
    dbb_format::package::load_json(&path.to_string_lossy())
        .and_then(|message| dbb_format::schema::validate_mailbox_message(&message, record, true))
        .unwrap_or_else(|e| vec![e.to_string()])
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

/// Files under `folder` whose path (relative, forward slashes) `matches` accepts.
fn found(folder: &Path, matches: &dyn Fn(&str) -> bool) -> Vec<PathBuf> {
    let files = walk(folder).map(|(files, _)| files).unwrap_or_default();
    files.into_iter().filter(|f| matches(f)).map(|f| folder.join(f)).collect()
}

/// Checks what the side's mailbox test left in `folder` against its SPEC.md; returns error strings.
fn check_samples(tests: &Tests, folder: &Path) -> Vec<String> {
    let mut errors = Vec::new();
    for (record, sub, start, expected) in tests.records {
        let paths = found(folder, &|f| {
            f.strip_prefix(sub)
                .is_some_and(|n| !n.contains('/') && n.starts_with(start) && n.to_lowercase().ends_with(".json"))
        });
        if paths.len() != expected {
            errors.push(format!("{record}: expected {expected}, found {}", paths.len()));
        }
        for path in paths {
            let name = path.file_name().unwrap_or_default().to_string_lossy().into_owned();
            errors.extend((tests.check)(&path, record).into_iter().map(|e| format!("{name}: {e}")));
        }
    }
    let leftovers = found(folder, &|f| f.to_lowercase().ends_with(".tmp"));
    errors.extend(leftovers.iter().map(|p| format!("left behind: {}", p.display())));
    errors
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
    let Some(tests) = tests_of(side) else { return 2 };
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
    let (samples, mailbox) = (tmp.path().join("samples"), tmp.path().join("mailbox"));
    let path = env::join_paths(std::iter::once(qt.join("bin")).chain(env::split_paths(&env::var_os("PATH").unwrap_or_default())))
        .unwrap_or_default();
    for name in tests.programs {
        let test = out.join("Release").join(format!("{name}.exe"));
        let log = tmp.path().join(format!("{name}.txt")); // QtTest's own output to a pipe gets lost: log to a file
        println!("> {}", test.display());
        let status = Command::new(&test)
            .arg("-o")
            .arg(format!("{},txt", log.display()))
            .env("PATH", &path)
            .env(tests.mailbox, &mailbox)
            .env("ROPEWAY_MAILBOX_SAMPLES", &samples)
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
    let mut errors = check_samples(&tests, &samples);
    if mailbox.exists() {
        errors.push(format!("the test wrote into ${}", tests.mailbox));
    }
    for e in &errors {
        println!("sample: {e}");
    }
    println!("samples: {}", if errors.is_empty() { "ok (presence and replies pass the record checks)" } else { "FAIL" });
    if !errors.is_empty() {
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

    #[cfg(windows)]
    mod mcp {
        use super::*;
        use crate::records;
        use serde_json::{Value, json};

        fn check(folder: &Path) -> Vec<String> {
            check_samples(&tests_of(Side::Mcp).unwrap(), folder)
        }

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
            let errors = check(dir);
            assert!(errors.iter().any(|e| e.starts_with("daz-1.json: ") && !e.contains("busy_reason")), "{errors:?}");
            assert!(errors.contains(&"daz-1.json: no busy_reason (the test writes one at every limit, M13)".into()), "{errors:?}");
            assert!(errors.contains(&"Reply: expected 2, found 1".to_string()), "{errors:?}");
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
            assert_eq!(check(dir), Vec::<String>::new());
            fs::write(dir.join("presence").join("daz-4242.json"), presence(false).to_string()).unwrap();
            assert_eq!(check(dir), ["daz-4242.json: no busy_reason (the test writes one at every limit, M13)"]);
        }
    }

    /// Ferry's: a sample the validator rejects, one that is no JSON, a missing one and a leftover temporary file each
    /// fail the build.
    #[test]
    fn bad_or_missing_samples_are_reported() {
        let tmp = scratch("samples");
        fs::create_dir_all(tmp.path().join("presence")).unwrap();
        fs::write(tmp.path().join("presence").join("daz-1.json"), "{}").unwrap();
        fs::write(tmp.path().join("presence").join("daz-2.json"), "nope").unwrap();
        fs::write(tmp.path().join("presence").join("left.tmp"), "").unwrap();
        let errors = check_samples(&tests_of(Side::Bridge).unwrap(), tmp.path());
        assert!(errors.iter().any(|e| e.starts_with("daz-1.json: ") && e.contains("missing")), "{errors:?}");
        assert!(errors.iter().any(|e| e.starts_with("daz-2.json: ") && e.contains("not valid UTF-8 JSON")), "{errors:?}");
        assert!(errors.contains(&"MailboxReply: expected 1, found 0".to_string()), "{errors:?}");
        assert!(errors.iter().any(|e| e.starts_with("left behind: ") && e.ends_with("left.tmp")), "{errors:?}");
    }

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
