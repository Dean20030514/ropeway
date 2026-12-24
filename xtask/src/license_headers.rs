// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Every source file of mcp\ starts with the license header (user decision 2026-12-08, plan item 16): GPL-3.0-or-later with
//! the GPLv3 section 7 permission of LICENSE-EXCEPTION.txt, which only the copyright holders can grant, so each file
//! says so. Ported from tests/test_license_headers.py (plan item 37), checking the same files; Rust files too since
//! plan item 48.
//!
//! Python, PowerShell and CMakeLists.txt use '#', C++, Rust, DAZ Script and JavaScript '//', .cmd 'rem', .def ';'. A
//! .dsa's filetype line and a .cmd's '@echo off' stay first. A blank line follows the header. A file based on
//! DazBlenderBridge (Ferry), as its top comment says with one of the phrases of `adapted_markers`, carries Ferry's
//! copyright line after ours, as Ferry's own files do (Ferry commit 4dd1899).
//!
//! What both sides share, the repository root's `crates\` (root plan item 57), `xtask\` (item 68.2), `daz\` (item 70) and
//! `blender\` (item 71), is checked here too (Ferry has no header check): every file carries both copyright lines and
//! names both sides' LICENSE-EXCEPTION.txt.

use crate::util::{self, walk};
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;
use std::process::Command;

const SPDX: &str = "SPDX-License-Identifier: GPL-3.0-or-later";
const OURS: &str = "Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors";
const FERRY: &str = "Copyright (C) 2026 Dean20030514 and Ferry contributors";
const EXCEPTION: &str = "Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.";
/// The section 7 line of the root's folders, which have no LICENSE-EXCEPTION.txt of their own (as the root Cargo.toml).
const SHARED_EXCEPTION: &str = "Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and \
                                bridge/LICENSE-EXCEPTION.txt.";
/// The phrases, lowercased, with which a file's top comment or docstring says that it is based on Ferry's code (in
/// either case, and a phrase may wrap onto the next comment line); built so that this file's comments do not count.
fn adapted_markers() -> [String; 2] {
    [["adapted from ", "dazblenderbridge"].concat(), ["adapted from ", "ferry's"].concat()]
}
const TOP_LINES: usize = 40; // where a file's top comment or docstring says it is adapted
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

/// The first TOP_LINES lines as lowercased words, one space apart, without the comment marks that start a line
/// ('//', '//!', '///', '#', ';'), so a phrase that wraps onto the next comment line reads as one.
fn top_words(text: &str) -> String {
    let lines = text.lines().take(TOP_LINES).map(|l| l.trim_start().trim_start_matches(['/', '!', '#', ';']));
    lines.flat_map(str::split_whitespace).collect::<Vec<_>>().join(" ").to_lowercase()
}

fn adapted(text: &str) -> bool {
    let words = top_words(text);
    adapted_markers().iter().any(|m| words.contains(m.as_str()))
}

fn header(prefix: &str, from_ferry: bool) -> Vec<String> {
    let mut lines = vec![SPDX, OURS];
    if from_ferry {
        lines.push(FERRY);
    }
    lines.push(EXCEPTION);
    lines.iter().map(|l| format!("{prefix}{l}")).collect()
}

/// The line that stays above the header (a DAZ Script's filetype line, a .cmd's '@echo off'), or None.
fn first_line(path: &str, text: &str) -> Option<&'static str> {
    let ext = extension(path);
    let first = FIRST.iter().find(|(e, _)| *e == ext).map(|(_, f)| *f)?;
    (text.lines().next() == Some(first)).then_some(first)
}

/// The header of a file in the root's crates\, xtask\, daz\ and blender\: both copyright lines, both sides' exception
/// files.
fn shared_header(prefix: &str) -> Vec<String> {
    [SPDX, OURS, FERRY, SHARED_EXCEPTION].iter().map(|l| format!("{prefix}{l}")).collect()
}

/// None when `text`, the content of source file `path`, starts with its license header, else what is wrong.
fn problem(path: &str, text: &str) -> Option<String> {
    differs(path, text, header(prefix_of(path)?, adapted(text)))
}

/// As `problem`, for a file of the root's crates\, xtask\, daz\ or blender\.
fn shared_problem(path: &str, text: &str) -> Option<String> {
    differs(path, text, shared_header(prefix_of(path)?))
}

fn differs(path: &str, text: &str, mut want: Vec<String>) -> Option<String> {
    let lines: Vec<&str> = text.lines().collect();
    let start = usize::from(first_line(path, text).is_some());
    want.push(String::new());
    let got: Vec<&str> = lines.iter().skip(start).take(want.len()).copied().collect();
    if got == want {
        return None;
    }
    Some(format!("{path}: from line {} expected\n    {}\n  found {got:?}", start + 1, want.join("\n    ")))
}

/// What `check` finds wrong with each of `files` (relative to `root`), or why it could not be read.
fn problems(root: &Path, files: &[String], check: fn(&str, &str) -> Option<String>) -> Vec<String> {
    let read = |path: &String| fs::read_to_string(root.join(path)).map_err(|e| format!("{path}: {e}"));
    files.iter().filter_map(|path| read(path).map_or_else(Some, |text| check(path, &text))).collect()
}

/// The checked files of the repository: tracked and untracked but not ignored ones, so a new file counts before it is
/// staged. An exported tree (git archive) or a machine without git is walked instead.
fn source_files(root: &Path) -> Vec<String> {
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
    let unique: BTreeSet<String> = paths.into_iter().filter(|p| prefix_of(p).is_some() && root.join(p).is_file()).collect();
    unique.into_iter().collect()
}

#[test]
fn every_source_file_starts_with_the_header() {
    let root = util::mcp();
    let files = source_files(&root);
    // the listing found the repository's files: a few that stay in their host's language (a count shrinks as plan
    // item 37 replaces Python with Rust, which this check does not read)
    let kept = ["tests/_support.py", "tests/blender/item3_scene.py", "rust/src/main.rs"];
    let missing: Vec<&str> = kept.into_iter().filter(|k| !files.iter().any(|f| f == k)).collect();
    assert!(missing.is_empty(), "{} files listed, without {missing:?}", files.len());
    let bad = problems(&root, &files, problem);
    assert!(bad.is_empty(), "{} of {} source files lack the license header:\n{}", bad.len(), files.len(), bad[..bad.len().min(5)].join("\n"));
}

#[test]
fn every_shared_file_starts_with_both_headers() {
    // git lists the files under each folder, relative to it
    for (name, kept) in [("crates", "sha256/src/lib.rs"), ("daz", "plugin/src/RopewayPlugin.cpp"),
        ("daz", "scripts/dbb_link.js"), ("blender", "ropeway/__init__.py"), ("xtask", "src/license_headers.rs")] {
        let folder = util::root().join(name);
        let files = source_files(&folder);
        assert!(files.iter().any(|f| f == kept), "{} files listed under {}", files.len(), folder.display());
        let bad = problems(&folder, &files, shared_problem);
        assert!(bad.is_empty(), "{} of {} files of {name} lack the header:\n{}", bad.len(), files.len(), bad.join("\n"));
    }
}

#[test]
fn every_bad_or_unreadable_file_is_named() {
    let dir = std::env::temp_dir().join(format!("dbmcp-headers-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("good.rs"), format!("{}\n\nfn main() {{}}\n", header("// ", false).join("\n"))).unwrap();
    fs::write(dir.join("bad.rs"), "fn main() {}\n").unwrap();
    let files = ["good.rs", "bad.rs", "gone.rs"].map(String::from);
    let found = problems(&dir, &files, problem);
    let _ = fs::remove_dir_all(&dir);
    assert_eq!(found.len(), 2, "{found:?}");
    assert!(found[0].starts_with("bad.rs: from line 1 expected") && found[1].starts_with("gone.rs: "), "{found:?}");
}

#[test]
fn the_check_refuses_a_missing_or_wrong_header() {
    let py = format!("{}\n\n\"\"\"A module.\"\"\"\n", header("# ", false).join("\n"));
    assert_eq!(problem("a.py", &py), None);
    assert_eq!(problem("a.py", &py.replace('\n', "\r\n")), None); // .ps1 and .cmd keep CRLF
    assert!(problem("a.py", "\"\"\"A module.\"\"\"\n").is_some()); // none
    assert!(problem("a.py", &py.replace("DazBlenderMCP", "Someone")).is_some()); // another holder
    assert!(problem("a.py", &py.replace(EXCEPTION, "")).is_some()); // no section 7 line
    assert!(problem("a.py", &py.replace("\n\n\"\"\"", "\n\"\"\"")).is_some()); // no blank line after it
    assert!(problem("a.cpp", &py).is_some()); // the wrong comment syntax
    // (the test strings below are past the TOP_LINES this file's own check reads)
    let from_ferry = "\"\"\"A module.\n\nAdapted from DazBlenderBridge's src/x.py.\"\"\"\n";
    assert!(problem("a.py", &format!("{}\n\n{from_ferry}", header("# ", false).join("\n"))).is_some()); // Ferry's line missing
    assert_eq!(problem("a.py", &format!("{}\n\n{from_ferry}", header("# ", true).join("\n"))), None);
    assert!(problem("a.py", &format!("{}\n\n\"\"\"A module.\"\"\"\n", header("# ", true).join("\n"))).is_some()); // not adapted
    // Rust uses '//' like C++; the phrase may be in either case, and wrap onto the next '//!' line
    let rs = |from_ferry: bool, doc: &str| format!("{}\n\n{doc}\nfn f() {{}}\n", header("// ", from_ferry).join("\n"));
    assert_eq!(prefix_of("x/a.rs"), Some("// "));
    assert_eq!(problem("a.rs", &rs(false, "//! A module.")), None);
    assert!(problem("a.rs", &rs(false, "//! A module.").replacen("// SPDX", "//SPDX", 1)).is_some());
    assert!(problem("a.py", &rs(false, "//! A module.")).is_some()); // '//' is not Python's
    let adapted_docs = [
        "//! A module. Adapted from\n//! Ferry's xtask `a.rs` (same author).",
        "//! A module, adapted from DazBlenderBridge's mailbox.",
        "//! A module, adapted from Ferry's (DazBlenderBridge's) xtask.",
    ];
    for doc in adapted_docs {
        assert!(adapted(&rs(false, doc)), "{doc}");
        assert!(problem("a.rs", &rs(false, doc)).is_some(), "{doc}"); // Ferry's line missing
        assert_eq!(problem("a.rs", &rs(true, doc)), None, "{doc}");
    }
    assert!(problem("a.rs", &rs(true, "//! A module.")).is_some()); // not adapted
    assert!(!adapted(&rs(true, "//! Ferry's xtask `zip.rs` (same author)."))); // naming Ferry does not say adapted
    // the root's crates\: both copyright lines and both exception files, adapted or not
    let shared = format!("{}\n\n//! A module.\nfn f() {{}}\n", shared_header("// ").join("\n"));
    assert_eq!(shared_problem("a.rs", &shared), None);
    assert!(shared_problem("a.rs", &rs(true, "//! A module.")).is_some()); // one side's exception file
    assert!(shared_problem("a.rs", &shared.replacen(&format!("// {FERRY}\n"), "", 1)).is_some()); // Ferry's line missing
    assert!(shared_problem("a.rs", &shared.replacen(&format!("// {OURS}\n"), "", 1)).is_some()); // ours missing
    assert!(problem("a.rs", &shared).is_some()); // a side's own file names its own exception file
    let filetype = FIRST[0].1;
    let dsa = format!("{filetype}\n{}\n\n// A scene.\n", header("// ", false).join("\n"));
    assert_eq!(problem("a.dsa", &dsa), None);
    assert_eq!(problem("a.dsa", dsa.split_once('\n').unwrap().1), None); // a .dsa compiled into the plugin has none
    assert!(problem("a.dsa", &format!("{}\n{filetype}\n\n", header("// ", false).join("\n"))).is_some());
    let cmd = format!("@echo off\r\n{}\r\n\r\nrem Run it.\r\n", header("rem ", false).join("\r\n"));
    assert_eq!(problem("a.cmd", &cmd), None);
    assert!(problem("a.cmd", &cmd.replace("rem SPDX", "REM SPDX")).is_some());
    let prefixes: Vec<Option<&str>> =
        ["x/CMakeLists.txt", "LICENSE-EXCEPTION.txt", "a.json", "a.def"].iter().map(|p| prefix_of(p)).collect();
    assert_eq!(prefixes, [Some("# "), None, None, Some("; ")]);
}
