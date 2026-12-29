// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Every source file starts with the license header (user decision 2026-12-08, mcp plan item 16): GPL-3.0-or-later with
//! the GPLv3 section 7 permission of LICENSE-EXCEPTION.txt, which only the copyright holders can grant, so each file
//! says so. One header for the whole repository since root plan item 73.
//!
//! Python, PowerShell and CMakeLists.txt use '#', C++, C, Rust, DAZ Script and JavaScript '//', .cmd 'rem', .def ';'. A
//! DAZ Script's filetype line and a .cmd's '@echo off' stay first. A blank line follows the header.

use crate::util::{self, walk};
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;
use std::process::Command;

const SPDX: &str = "SPDX-License-Identifier: GPL-3.0-or-later";
const COPYRIGHT: &str = "Copyright (C) 2026 Dean20030514 and Ropeway contributors";
const EXCEPTION: &str = "Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.";
const PREFIXES: [(&str, &str); 9] = [
    (".py", "# "),
    (".ps1", "# "),
    (".cpp", "// "),
    (".h", "// "),
    (".rs", "// "),
    (".dsa", "// "),
    (".js", "// "),
    (".cmd", "rem "),
    (".def", "; "),
];
const FIRST: [(&str, &str); 3] = [
    (".dsa", "// DAZ Studio version 6 filetype DAZ Script"),
    (".js", "// DAZ Studio version 6 filetype DAZ Script"), // the modules in daz\scripts
    (".cmd", "@echo off"),
];
const OUTPUT_DIRS: [&str; 6] = [".git", "build", "dist", "release", "work", "__pycache__"];

fn extension(path: &str) -> String {
    let name = path.rsplit(['/', '\\']).next().unwrap_or(path);
    match name.rfind('.') {
        Some(i) if i > 0 => name[i..].to_lowercase(),
        _ => String::new(),
    }
}

/// The comment prefix of a source file, or None for a file that is not checked.
fn prefix_of(path: &str) -> Option<&'static str> {
    if path.rsplit(['/', '\\']).next() == Some("CMakeLists.txt") {
        return Some("# ");
    }
    let ext = extension(path);
    PREFIXES.iter().find(|(e, _)| *e == ext).map(|(_, p)| *p)
}

fn header(prefix: &str) -> Vec<String> {
    [SPDX, COPYRIGHT, EXCEPTION].iter().map(|l| format!("{prefix}{l}")).collect()
}

/// The line that stays above the header (a DAZ Script's filetype line, a .cmd's '@echo off'), or None.
fn first_line(path: &str, text: &str) -> Option<&'static str> {
    let ext = extension(path);
    let first = FIRST.iter().find(|(e, _)| *e == ext).map(|(_, f)| *f)?;
    (text.lines().next() == Some(first)).then_some(first)
}

/// None when `text`, the content of source file `path`, starts with the license header, else what is wrong.
fn problem(path: &str, text: &str) -> Option<String> {
    let mut want = header(prefix_of(path)?);
    let lines: Vec<&str> = text.lines().collect();
    let start = usize::from(first_line(path, text).is_some());
    want.push(String::new());
    let got: Vec<&str> = lines.iter().skip(start).take(want.len()).copied().collect();
    if got == want {
        return None;
    }
    Some(format!("{path}: from line {} expected\n    {}\n  found {got:?}", start + 1, want.join("\n    ")))
}

/// What is wrong with each of `files` (relative to `root`), or why it could not be read.
fn problems(root: &Path, files: &[String]) -> Vec<String> {
    let read = |path: &String| fs::read_to_string(root.join(path)).map_err(|e| format!("{path}: {e}"));
    files.iter().filter_map(|path| read(path).map_or_else(Some, |text| problem(path, &text))).collect()
}

/// The files of the repository: tracked and untracked but not ignored ones, so a new file counts before it is staged. An
/// exported tree (git archive) or a machine without git is walked instead.
pub fn repository_files(root: &Path) -> Vec<String> {
    let listed = Command::new("git")
        .args(["-C"])
        .arg(root)
        .args(["ls-files", "-z", "--cached", "--others", "--exclude-standard"])
        .output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| String::from_utf8_lossy(&o.stdout).split('\0').filter(|p| !p.is_empty()).map(String::from).collect());
    let paths: Vec<String> = listed.unwrap_or_else(|| {
        let (files, _) = walk(root).unwrap_or_default();
        files.into_iter().filter(|f| !f.split('/').any(|part| OUTPUT_DIRS.contains(&part))).collect()
    });
    let unique: BTreeSet<String> = paths.into_iter().filter(|p| root.join(p).is_file()).collect();
    unique.into_iter().collect()
}

/// Those of them that must have the header.
fn source_files(root: &Path) -> Vec<String> {
    repository_files(root).into_iter().filter(|p| prefix_of(p).is_some()).collect()
}

#[test]
fn every_source_file_starts_with_the_header() {
    let root = util::root();
    let files = source_files(&root);
    // the listing found the repository's files: one of each area
    let kept = ["blender/ropeway/__init__.py", "blender/ropeway/ai/__init__.py", "crates/ropeway/src/main.rs",
        "crates/dbb-format/src/lib.rs", "daz/plugin/src/RopewayPlugin.cpp", "daz/scripts/dbb_link.js", "tests/_support.py",
        "tests/blender/item3_scene.py", "xtask/src/license_headers.rs"];
    let missing: Vec<&str> = kept.into_iter().filter(|k| !files.iter().any(|f| f == k)).collect();
    assert!(missing.is_empty(), "{} files listed, without {missing:?}", files.len());
    let bad = problems(&root, &files);
    assert!(bad.is_empty(), "{} of {} source files lack the license header:\n{}", bad.len(), files.len(), bad[..bad.len().min(5)].join("\n"));
}

#[test]
fn every_bad_or_unreadable_file_is_named() {
    let dir = std::env::temp_dir().join(format!("dbmcp-headers-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("good.rs"), format!("{}\n\nfn main() {{}}\n", header("// ").join("\n"))).unwrap();
    fs::write(dir.join("bad.rs"), "fn main() {}\n").unwrap();
    let files = ["good.rs", "bad.rs", "gone.rs"].map(String::from);
    let found = problems(&dir, &files);
    let _ = fs::remove_dir_all(&dir);
    assert_eq!(found.len(), 2, "{found:?}");
    assert!(found[0].starts_with("bad.rs: from line 1 expected") && found[1].starts_with("gone.rs: "), "{found:?}");
}

#[test]
fn the_check_refuses_a_missing_or_wrong_header() {
    let py = format!("{}\n\n\"\"\"A module.\"\"\"\n", header("# ").join("\n"));
    assert_eq!(problem("a.py", &py), None);
    assert_eq!(problem("a.py", &py.replace('\n', "\r\n")), None); // .ps1 and .cmd keep CRLF
    assert!(problem("a.py", "\"\"\"A module.\"\"\"\n").is_some()); // none
    assert!(problem("a.py", &py.replace("Ropeway", "Someone")).is_some()); // another holder
    assert!(problem("a.py", &py.replace(EXCEPTION, "")).is_some()); // no section 7 line
    assert!(problem("a.py", &py.replace("\n\n\"\"\"", "\n\"\"\"")).is_some()); // no blank line after it
    assert!(problem("a.cpp", &py).is_some()); // the wrong comment syntax
    // Rust uses '//' like C++
    let rs = format!("{}\n\n//! A module.\nfn f() {{}}\n", header("// ").join("\n"));
    assert_eq!(prefix_of("x/a.rs"), Some("// "));
    assert_eq!(problem("a.rs", &rs), None);
    assert!(problem("a.rs", &rs.replacen("// SPDX", "//SPDX", 1)).is_some());
    assert!(problem("a.py", &rs).is_some()); // '//' is not Python's
    // the headers from before root plan item 73: a product's own holder line, and both of them
    for old in ["DazBlenderMCP", "Ferry"] {
        let own = COPYRIGHT.replace("Ropeway", old);
        assert!(problem("a.rs", &rs.replace(COPYRIGHT, &own)).is_some(), "{old}");
        assert!(problem("a.rs", &rs.replacen(COPYRIGHT, &format!("{COPYRIGHT}\n// {own}"), 1)).is_some(), "both, {old}");
    }
    let filetype = FIRST[0].1;
    let dsa = format!("{filetype}\n{}\n\n// A scene.\n", header("// ").join("\n"));
    assert_eq!(problem("a.dsa", &dsa), None);
    assert_eq!(problem("a.dsa", dsa.split_once('\n').unwrap().1), None); // a .dsa compiled into the plugin has none
    assert!(problem("a.dsa", &format!("{}\n{filetype}\n\n", header("// ").join("\n"))).is_some());
    let cmd = format!("@echo off\r\n{}\r\n\r\nrem Run it.\r\n", header("rem ").join("\r\n"));
    assert_eq!(problem("a.cmd", &cmd), None);
    assert!(problem("a.cmd", &cmd.replace("rem SPDX", "REM SPDX")).is_some());
    let prefixes: Vec<Option<&str>> =
        ["x/CMakeLists.txt", "LICENSE-EXCEPTION.txt", "a.json", "a.def"].iter().map(|p| prefix_of(p)).collect();
    assert_eq!(prefixes, [Some("# "), None, None, Some("; ")]);
}
