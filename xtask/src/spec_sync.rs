// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The root's spec/MAILBOX.md, mcp's protocol/SPEC.md and their tests must say the same thing: every numbered rule is
//! covered by a test that names it (the word rule, then the number). Ported from tests/test_spec_sync.py (plan item
//! 37). The record tables are checked against the mailbox crate's RECORDS by its own test (crates/mailbox/src/records.rs
//! `records_match_the_spec`).
//!
//! The tests looked at: the Python unit tests (tests/test_*.py), the live checks in an isolated Daz Studio or Blender
//! (tests/daz/, tests/blender/ and, ported to Rust, this crate's src/accept/: D1, D2, B1, B2, B4 need the program; for the
//! package transfers M18 and M19 also Ferry's, bridge's tests/blender/ and src/accept/bridge/), and the
//! Rust unit tests, the part of each file under rust/src and the root's crates/mailbox/src from `#[cfg(test)]` on, with
//! the Rust integration tests (rust/tests/, crates/mailbox/tests/) whole.

use crate::util;
use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};

const KINDS: [char; 4] = ['M', 'S', 'D', 'B'];

/// `[MSDB]\d+` at the start of `text`: the rule number and its length.
fn rule_at(text: &str) -> Option<(&str, usize)> {
    let mut chars = text.char_indices();
    let (_, kind) = chars.next()?;
    if !KINDS.contains(&kind) {
        return None;
    }
    let digits = text[1..].bytes().take_while(u8::is_ascii_digit).count();
    (digits > 0).then(|| (&text[..1 + digits], 1 + digits))
}

/// The rules SPEC.md defines: lines `- **<rule> `, in order (`^- \*\*([MSDB]\d+) `).
fn rules_defined(text: &str) -> Vec<String> {
    text.split('\n')
        .filter_map(|line| {
            let rest = line.strip_prefix("- **")?;
            let (rule, len) = rule_at(rest)?;
            rest[len..].starts_with(' ').then(|| rule.to_string())
        })
        .collect()
}

fn is_word(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

/// The rules a text names: `\brules? ([MSDB]\d+)(?: and ([MSDB]\d+))?`.
fn rules_named(text: &str) -> BTreeSet<String> {
    let mut found = BTreeSet::new();
    let mut from = 0;
    while let Some(i) = text[from..].find("rule").map(|i| from + i) {
        from = i + "rule".len();
        if text[..i].chars().next_back().is_some_and(is_word) {
            continue;
        }
        let mut rest = &text[from..];
        rest = rest.strip_prefix('s').unwrap_or(rest);
        let Some(rest) = rest.strip_prefix(' ') else { continue };
        let Some((first, len)) = rule_at(rest) else { continue };
        found.insert(first.to_string());
        if let Some((second, _)) = rest[len..].strip_prefix(" and ").and_then(rule_at) {
            found.insert(second.to_string());
        }
    }
    found
}

fn files_in(dir: &Path, keep: impl Fn(&str) -> bool) -> Vec<PathBuf> {
    let mut found: Vec<PathBuf> = fs::read_dir(dir)
        .map(|entries| {
            entries
                .filter_map(Result::ok)
                .filter(|e| e.path().is_file() && keep(&e.file_name().to_string_lossy()))
                .map(|e| e.path())
                .collect()
        })
        .unwrap_or_default();
    found.sort();
    found
}

/// Every rule a test names.
fn rules_tested(root: &Path) -> BTreeSet<String> {
    let (tests, mailbox) = (root.join("tests"), util::root().join("crates").join("mailbox"));
    let mut texts = Vec::new();
    let python = files_in(&tests, |n| n.starts_with("test_") && n.ends_with(".py"));
    let live = ["daz", "blender"].iter().flat_map(|d| files_in(&tests.join(d), |n| n.ends_with(".py")));
    let ferry = files_in(&util::bridge().join("tests").join("blender"), |n| n.ends_with(".py"));
    for path in python.into_iter().chain(live).chain(ferry) {
        texts.push(fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display())));
    }
    for dir in [root.join("rust").join("src"), mailbox.join("src")] {
        for path in files_in(&dir, |n| n.ends_with(".rs")) {
            let text = fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
            texts.push(text.find("#[cfg(test)]").map(|i| text[i..].to_string()).unwrap_or_default());
        }
    }
    let accept = util::root().join("xtask").join("src").join("accept");
    for dir in [root.join("rust").join("tests"), mailbox.join("tests"), accept.join("bridge"), accept] {
        for path in files_in(&dir, |n| n.ends_with(".rs")) {
            texts.push(fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display())));
        }
    }
    texts.iter().flat_map(|t| rules_named(t)).collect()
}

/// Both specifications' text: the mailbox's rules (M) and the MCP side's (S, D, B).
fn spec(root: &Path) -> String {
    [util::root().join("spec").join("MAILBOX.md"), root.join("protocol").join("SPEC.md")]
        .map(|path| fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))).join("\n")
}

#[test]
fn every_rule_is_tested() {
    let root = util::mcp();
    let defined = rules_defined(&spec(&root));
    let unique: BTreeSet<String> = defined.iter().cloned().collect();
    assert_eq!(defined.len(), unique.len(), "a rule number is used twice");
    assert!(defined.len() >= 30, "{defined:?}");
    let tested = rules_tested(&root);
    assert_eq!(unique.difference(&tested).collect::<Vec<_>>(), Vec::<&String>::new(), "rules no test names");
    assert_eq!(tested.difference(&unique).collect::<Vec<_>>(), Vec::<&String>::new(), "tests name rules no specification has");
}

#[test]
fn the_checks_see_a_change() {
    // guard for the guard: a rule without a test must show up
    let root = util::mcp();
    let extra = spec(&root) + "\n- **M99 Untested.** A rule nobody tests.\n- **D99 Untested.** Nor this one.\n";
    let defined: BTreeSet<String> = rules_defined(&extra).into_iter().collect();
    let tested = rules_tested(&root);
    let missing: Vec<&String> = defined.difference(&tested).collect();
    assert_eq!(missing, ["D99", "M99"]);
}

#[test]
fn the_patterns_read_as_the_python_ones() {
    assert_eq!(rules_defined("- **M7 Claims.** x\n- **S12** y\n  - **B3 Nested.**\n- **X1 Other.**\n"), ["M7"]);
    let named = rules_named("rule M7, rules M9 and S10; rules B1, B2 and D3; prerule M8; rule M; rule M12a");
    let want: BTreeSet<String> = ["M7", "M9", "S10", "B1", "M12"].iter().map(|s| s.to_string()).collect();
    assert_eq!(named, want);
}
