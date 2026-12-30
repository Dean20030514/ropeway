// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask check [--only-this-python] [--require-blender]`: all of the repository's tests. First everything they need
//! is built: the Python module dbb_format (`pymodule.rs`, into build/python/), ropeway.exe and the Rust tests. Then they
//! run at once (one after another on a computer with few processors): the Rust tests (`cargo test`) of every crate in
//! groups, and every `tests/test_*.py` with this Python (`python` on PATH) and with the Python inside the installed
//! Blenders (5.2, 5.3; `blender.rs` says where), once for each Python version: both have 3.13 (root plan item 126). Each
//! one's output is printed whole when all have ended, always in that order. One that failed does not stop the rest. Exit
//! code 0 = all passed.
//!
//! Starts no Blender, only its bundled interpreter: the extension's module must load in Blender's Python 3.13. A Blender
//! not found is skipped with a warning, or fails with --require-blender (CI). The Python tests get `ROPEWAY_XTASK` (this
//! program: it assembles the extension for them and makes the test data).
//!
//! The MCP server is a Windows program: elsewhere (CI runs on Linux) its crate is left out and said so, and the Python
//! tests that need it or its mailbox skip themselves (tests/_mailbox.py).

use crate::blender::{Blenders, VERSIONS};
use crate::pymodule;
use crate::util::{self, take_flag};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

/// The workspace's packages in groups, each tested by a cargo run of its own, never --workspace: that would unify the
/// dependency features of one group into another's (root plan item 56). dbb-format-py is the Python module: `pymodule`
/// builds it as one, and the Python tests test it.
const SERVER: [&str; 1] = ["ropeway"];
const FORMAT: [&str; 2] = ["dbb-format", "dbb-synth"];
const OTHERS: [&str; 6] = ["xtask", "dazblender-installer", "dazblender-sha256", "dazblender-win", "dazblender-mailbox",
    "dazblender-mailbox-c"];

/// The server's test programs that take longest: each runs beside the others, `cargo test` runs them one by one.
const SLOW: [&str; 2] = ["installer", "daz_tools"];

/// With fewer processors than this the tests run one after another: some check how soon something happens.
const ENOUGH_PROCESSORS: usize = 12;

fn cargo(args: &[&str]) -> bool {
    println!("== cargo {}", args.join(" "));
    matches!(Command::new(util::cargo()).args(args).current_dir(util::root()).status(), Ok(s) if s.success())
}

/// The arguments of `cargo test` for `packages`.
fn cargo_test(packages: &[&str]) -> Vec<String> {
    let packages = packages.iter().flat_map(|p| ["-p", p]);
    ["test", "--quiet"].into_iter().chain(packages).map(String::from).collect()
}

/// The server's tests in parts that together run every one of them: a label, and the arguments of `cargo test`.
fn server_parts() -> Result<Vec<(String, Vec<String>)>, String> {
    let folder = util::root().join("crates/ropeway/tests");
    let files = std::fs::read_dir(&folder).map_err(|e| format!("{}: {e}", folder.display()))?;
    let mut names: Vec<String> = files
        .flatten()
        .map(|f| f.path())
        .filter(|p| p.extension().is_some_and(|x| x == "rs"))
        .filter_map(|p| Some(p.file_stem()?.to_str()?.to_string()))
        .collect();
    names.sort();
    let part = |label: &str, kinds: &[&str], names: &[&String]| {
        let mut args = cargo_test(&SERVER);
        args.extend(kinds.iter().map(|k| k.to_string()));
        args.extend(names.iter().flat_map(|n| ["--test".to_string(), n.to_string()]));
        (format!("the server: {label}"), args)
    };
    let (slow, rest): (Vec<_>, Vec<_>) = names.iter().partition(|n| SLOW.contains(&n.as_str()));
    let mut parts: Vec<_> = slow.into_iter().map(|n| part(n, &[], &[n])).collect();
    parts.push(part("the rest", &["--bins"], &rest));
    Ok(parts)
}

/// Builds what the tests need, and the Rust tests of `groups`.
fn build(groups: &[(&str, &[&str])]) -> Result<(), String> {
    if cfg!(windows) && !cargo(&["build", "--package", "ropeway"]) {
        return Err("cargo build (the tests need ropeway.exe)".into());
    }
    // the Python tests need the module as this tree builds it: a fresh checkout has none, an old one is stale
    println!("== pymodule");
    let path = pymodule::build().map_err(|e| format!("pymodule (the Python tests need it): {e}"))?;
    println!("built {}", path.display());
    for (label, packages) in groups {
        let mut args = cargo_test(packages);
        args.push("--no-run".into());
        if !cargo(&args.iter().map(String::as_str).collect::<Vec<_>>()) {
            return Err(format!("building the Rust tests ({label})"));
        }
    }
    Ok(())
}

/// An interpreter to test with: a label, and the program (None: not found, which fails).
type Interpreter = (String, Option<PathBuf>);

/// The version of the Python `exe` ("3.13.9"; "" when it does not start).
fn python_version(exe: &Path) -> String {
    Command::new(exe)
        .args(["-I", "-c", "import sys; print(sys.version.split()[0])"])
        .output()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default()
}

/// `found` without the ones whose Python has the same major and minor version as one before: the compiled module and
/// the standard library are the same there. One that is missing or does not start stays, and fails.
fn one_of_each_version(found: Vec<Interpreter>, version: impl Fn(&Path) -> String) -> Vec<Interpreter> {
    let mut seen: Vec<(String, String)> = Vec::new();
    let mut kept = Vec::new();
    for (label, exe) in found {
        let full = exe.as_deref().map(&version).unwrap_or_default();
        let short = full.splitn(3, '.').take(2).collect::<Vec<_>>().join(".");
        if let Some((_, first)) = seen.iter().find(|(v, _)| !short.is_empty() && *v == short) {
            println!("{label} is {full}: the same Python as {first}, tested once");
            continue;
        }
        seen.push((short, label.clone()));
        kept.push((label, exe));
    }
    kept
}

/// The interpreters there are; which of them run: one_of_each_version.
fn interpreters(only_this: bool, require: bool) -> Vec<Interpreter> {
    let python = util::python();
    if python.is_none() {
        println!("python not found on PATH");
    }
    let mut found = vec![("this Python".to_string(), python)];
    if only_this {
        return found;
    }
    let blenders = Blenders::here();
    for v in VERSIONS {
        let exe = blenders.python(v);
        let label = format!("Blender {v} Python");
        if exe.is_file() {
            found.push((label, Some(exe)));
        } else if require {
            println!("{label} not found at {}", exe.display());
            found.push((label, None));
        } else {
            println!("warning: {label} not found at {}; skipped", exe.display());
        }
    }
    found
}

/// Runs `command`: whether it succeeded, and `title` with all it wrote.
fn collected(title: String, command: &mut Command) -> (bool, String) {
    let title = format!("== {title}\n");
    match command.current_dir(util::root()).stdin(Stdio::null()).output() {
        Ok(o) => (o.status.success(), title + &String::from_utf8_lossy(&o.stdout) + &String::from_utf8_lossy(&o.stderr)),
        Err(e) => (false, title + &format!("not started: {e}\n")),
    }
}

/// The Python tests in two parts that together run every one: those that wait for processes (test_render_child.py) take as
/// long as all the others.
const PYTHON_PARTS: [&str; 2] = ["test_[!r]*.py", "test_r*.py"];

/// The Python tests in the files `pattern` with the interpreter `exe`.
fn python_tests(label: &str, exe: &Path, pattern: &str) -> (bool, String) {
    let version = python_version(exe);
    let mut tests = Command::new(exe);
    // into a pipe Python 3.13 writes the console's code page: ask for UTF-8 (under -I it reads no variable)
    tests.args(["-X", "utf8", "-I", "-m", "unittest", "discover", "-s", "tests", "-p", pattern]);
    if let Ok(xtask) = std::env::current_exe() {
        tests.env("ROPEWAY_XTASK", xtask);
    }
    collected(format!("{label} ({version}), {pattern}: {}", exe.display()), &mut tests)
}

/// One of the things `check` runs: a label, and what runs it.
type Lane<'a> = (String, Box<dyn Fn() -> (bool, String) + Send + Sync + 'a>);

/// Runs the lanes, `at_once` or one after another, and prints what each wrote in their order. The labels of those that
/// failed.
fn run_all(lanes: &[Lane], at_once: bool) -> Vec<String> {
    let mut failed = Vec::new();
    let mut ended = |label: &str, (passed, text): (bool, String)| {
        print!("{text}");
        if !passed {
            failed.push(label.to_string());
        }
    };
    if at_once {
        println!("== {} groups of tests at once; what they write follows when all have ended", lanes.len());
        std::thread::scope(|s| {
            let running: Vec<_> = lanes.iter().map(|(label, run)| (label, s.spawn(run))).collect();
            let results: Vec<_> = running.into_iter().map(|(label, t)| (label, t.join())).collect();
            for (label, result) in results {
                ended(label, result.unwrap_or((false, format!("== {label}: broke off\n"))));
            }
        });
    } else {
        for (label, run) in lanes {
            ended(label, run());
        }
    }
    failed
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let only_this = take_flag(&mut args, "--only-this-python");
    let require = take_flag(&mut args, "--require-blender");
    if !args.is_empty() {
        println!("usage: cargo xtask check [--only-this-python] [--require-blender]");
        return 2;
    }
    let mut groups: Vec<(&str, &[&str])> = vec![
        ("the server", &SERVER),
        ("the exchange format", &FORMAT),
        ("xtask and the other crates", &OTHERS),
    ];
    if !cfg!(windows) {
        println!("ropeway, the MCP server, is left out: it needs Windows");
        groups.remove(0);
    }
    if let Err(e) = build(&groups) {
        println!("FAILED: {e}");
        return 1;
    }
    let interpreters = one_of_each_version(interpreters(only_this, require), python_version);
    let mut parts = Vec::new();
    for (label, packages) in groups {
        if packages != SERVER {
            parts.push((label.to_string(), cargo_test(packages)));
            continue;
        }
        match server_parts() {
            Ok(server) => parts.extend(server),
            Err(e) => {
                println!("FAILED: {e}");
                return 1;
            }
        }
    }
    let mut lanes: Vec<Lane> = Vec::new();
    for (label, args) in parts {
        let run = move || collected(format!("cargo {}", args.join(" ")), Command::new(util::cargo()).args(&args));
        lanes.push((format!("cargo test ({label})"), Box::new(run)));
    }
    for (label, exe) in &interpreters {
        for pattern in PYTHON_PARTS {
            let run = move || match exe {
                Some(exe) => python_tests(label, exe, pattern),
                None => (false, format!("== {label}: not found\n")),
            };
            lanes.push((format!("{label}, {pattern}"), Box::new(run)));
        }
    }
    let processors = std::thread::available_parallelism().map_or(1, |n| n.get());
    let failed = run_all(&lanes, processors >= ENOUGH_PROCESSORS);
    if failed.is_empty() {
        println!("all passed");
        0
    } else {
        println!("FAILED: {}", failed.join("; "));
        1
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;
    use std::fs;

    /// Every crate of the workspace is in one of the groups, so a new one cannot be left out of `check`.
    #[test]
    fn check_tests_every_crate_of_the_workspace() {
        let text = fs::read_to_string(util::root().join("Cargo.toml")).unwrap();
        let members = text.split_once("members = [").unwrap().1.split_once("\n]").unwrap().0;
        let mut crates = BTreeSet::new();
        for member in members.split('"').skip(1).step_by(2) {
            let manifest = fs::read_to_string(util::root().join(member).join("Cargo.toml")).unwrap();
            let name = manifest.lines().find_map(|l| l.strip_prefix("name = \"")?.strip_suffix('"')).unwrap();
            crates.insert(name.to_string());
        }
        assert!(crates.remove("dbb-format-py"), "{crates:?}"); // the Python module, tested by the Python tests
        let tested: BTreeSet<String> = SERVER.iter().chain(&FORMAT).chain(&OTHERS).map(|s| s.to_string()).collect();
        assert_eq!(crates, tested);
    }

    /// The parts the server's tests are run in: each test program once, the slow ones by themselves, and the crate's own.
    #[test]
    fn the_servers_tests_are_all_in_one_part() {
        let parts = server_parts().unwrap();
        let mut named: Vec<&str> = Vec::new();
        for (_, args) in &parts {
            named.extend(args.windows(2).filter(|w| w[0] == "--test").map(|w| w[1].as_str()));
        }
        named.sort_unstable();
        let mut there: Vec<String> = fs::read_dir(util::root().join("crates/ropeway/tests"))
            .unwrap()
            .filter_map(|f| f.unwrap().file_name().to_str()?.strip_suffix(".rs").map(String::from))
            .collect();
        there.sort_unstable();
        assert_eq!(named, there);
        assert_eq!(parts.len(), SLOW.len() + 1);
        assert_eq!(parts.iter().filter(|(_, args)| args.iter().any(|a| a == "--bins")).count(), 1);
    }

    /// Two Blenders with one Python are one run; what is missing or does not start still counts as one, and fails.
    #[test]
    fn each_python_version_runs_once() {
        let version = |exe: &Path| match exe.to_str().unwrap() {
            "this" => "3.15.1",
            "5.2" => "3.13.9",
            "5.3" => "3.13.11",
            "5.4" => "3.14.0",
            _ => "",
        }.to_string();
        let run = |names: &[&str]| -> Vec<String> {
            let found = names.iter().map(|n| (n.to_string(), (*n != "gone").then(|| PathBuf::from(n)))).collect();
            one_of_each_version(found, version).into_iter().map(|(label, _)| label).collect()
        };
        assert_eq!(run(&["this", "5.2", "5.3"]), ["this", "5.2"]);
        assert_eq!(run(&["this", "5.2", "5.3", "5.4"]), ["this", "5.2", "5.4"]);
        assert_eq!(run(&["this", "gone", "5.3"]), ["this", "gone", "5.3"]);
        assert_eq!(run(&["this", "gone", "gone"]), ["this", "gone", "gone"]);
        assert_eq!(run(&["broken", "broken"]), ["broken", "broken"]);
    }

    /// A lane that fails, cannot start or breaks off is named, in order, and the others still count.
    #[test]
    fn a_lane_that_does_not_pass_is_named() {
        let none = util::root().join("no-such-python.exe");
        assert!(python_tests("x", &none, "test_*.py").1.contains("not started"));
        let lanes: Vec<Lane> = vec![
            ("one".into(), Box::new(|| python_tests("one", &none, "test_*.py"))),
            ("two".into(), Box::new(|| (true, String::new()))),
            ("three".into(), Box::new(|| (false, "three failed\n".into()))),
        ];
        assert_eq!(run_all(&lanes, true), ["one", "three"]);
        assert_eq!(run_all(&lanes, false), ["one", "three"]);
        let broken: Vec<Lane> = vec![("four".into(), Box::new(|| panic!("on purpose")))];
        assert_eq!(run_all(&broken, true), ["four"]);
    }
}
