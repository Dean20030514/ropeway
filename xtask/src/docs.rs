// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the documents and the comments point at can be found by searching (root plan item 127). Before it, 159 lines of
//! docs/ai/agents/history.md were longer than the search tool of Claude Code shows (it leaves out what a line has over 500
//! characters), and eight comments sent their reader to the user's answers in plan.md, which had moved to history.md.
//!
//! Looked at: the answers ("已答复" and a number or letter), the plan items (`plan item N`, `mcp N`, `Ferry N`, and the
//! shared ones in Chinese) and the archive files that the repository's text files name. The files in
//! docs/ai/agents/archive say what they said then: only their lines are measured.

use crate::{license_headers, util};
use std::collections::BTreeSet;
use std::fs;

const LONGEST_LINE: usize = 500;
const HISTORY: &str = "docs/ai/agents/history.md";
const PLAN: &str = "docs/ai/agents/plan.md";
const ARCHIVE: &str = "docs/ai/agents/archive/";
const TEXTS: [&str; 10] = [".md", ".rs", ".py", ".js", ".dsa", ".cpp", ".h", ".toml", ".yml", ".ps1"];
/// The numbers from here on are the shared plan's; lower ones are of the AI tools' plan (mcp) or the transfer's (Ferry).
const SHARED_FROM: u32 = 55;

/// What the citations may name.
#[derive(Default)]
struct Known {
    shared: BTreeSet<String>,
    mcp: BTreeSet<String>,
    ferry: BTreeSet<String>,
    answers: BTreeSet<String>,
}

/// The number of a plan item at the start of `text`: "21", "21.2", "9.3a", "29d". None for none and for a version (0.4.0).
fn number(text: &str) -> Option<&str> {
    let digits = |t: &str| t.bytes().take_while(u8::is_ascii_digit).count();
    let mut end = digits(text);
    if end == 0 || end > 3 || text.starts_with('0') {
        return None;
    }
    if text[end..].starts_with('.') && digits(&text[end + 1..]) > 0 {
        end += 1 + digits(&text[end + 1..]);
        if text[end..].starts_with('.') && digits(&text[end + 1..]) > 0 {
            return None;
        }
    }
    let rest = &text.as_bytes()[end..];
    let letter = rest.first().is_some_and(|c| (b'a'..=b'd').contains(c));
    if letter && !rest.get(1).is_some_and(|c| c.is_ascii_alphanumeric()) {
        end += 1;
    } else if rest.first().is_some_and(u8::is_ascii_alphanumeric) {
        return None;
    }
    Some(&text[..end])
}

/// The whole number an item's number starts with.
fn whole(item: &str) -> &str {
    &item[..item.bytes().take_while(u8::is_ascii_digit).count()]
}

/// The number or the letters of an answer at the start of `text` ("29", "AQ").
fn answer(text: &str) -> Option<&str> {
    let letters = text.bytes().take_while(u8::is_ascii_uppercase).count();
    let end = if letters > 0 { letters } else { text.bytes().take_while(u8::is_ascii_digit).count() };
    let ends = !text.as_bytes().get(end).is_some_and(u8::is_ascii_alphanumeric);
    ((1..=2).contains(&end) && ends).then(|| &text[..end])
}

/// Where `word` occurs in `line`: what is before it and what is after it.
fn around<'a>(line: &'a str, word: &'a str) -> impl Iterator<Item = (&'a str, &'a str)> {
    line.match_indices(word).map(move |(at, _)| (&line[..at], &line[at + word.len()..]))
}

fn known(history: &str, plan: &str) -> Known {
    let mut k = Known::default();
    for line in history.lines() {
        for (mark, items) in [("**第 ", &mut k.shared), ("**mcp ", &mut k.mcp), ("**Ferry ", &mut k.ferry)] {
            items.extend(around(line, mark).filter_map(|(_, after)| number(after)).map(String::from));
        }
        if line.starts_with("####") {
            k.answers.extend(around(line, "已答复 ").filter_map(|(_, after)| answer(after)).map(String::from));
        }
    }
    k.shared.extend(plan.lines().filter_map(|l| number(l.strip_prefix("### ")?)).map(String::from));
    k
}

/// What `line` cites that is not there, or not where it says.
fn dangling(line: &str, k: &Known) -> Vec<String> {
    let mut bad = Vec::new();
    for (before, after) in around(line, "\"已答复\"") {
        if before.ends_with("plan.md ") {
            bad.push("the answers are in history.md, not in plan.md".to_string());
        }
        if let Some(a) = after.strip_prefix(' ').and_then(answer).filter(|a| !k.answers.contains(*a)) {
            bad.push(format!("no answer {a} in {HISTORY}"));
        }
    }
    let has = |items: &BTreeSet<String>, n: &str| items.contains(n) || items.contains(whole(n));
    let shared = |n: &str| whole(n).parse::<u32>().is_ok_and(|n| n >= SHARED_FROM);
    let mut item = |n: &str, name: &str, found: bool| {
        if !found {
            bad.push(format!("no {name}{n} in {HISTORY} or {PLAN}"));
        }
    };
    for word in ["plan item ", "plan items "] {
        for (before, after) in around(line, word) {
            let Some(n) = number(after) else { continue };
            if before.ends_with("mcp ") || before.ends_with("Ferry ") {
                continue; // read below
            } else if shared(n) {
                item(n, "plan item ", has(&k.shared, n));
            } else {
                item(n, "plan item ", has(&k.mcp, n) || has(&k.ferry, n));
            }
        }
    }
    for (word, items) in [("mcp ", &k.mcp), ("Ferry ", &k.ferry)] {
        for (before, after) in around(line, word) {
            let starts = !before.ends_with(|c: char| c.is_ascii_alphanumeric() || "_-.".contains(c));
            let after = after.strip_prefix("plan item ").unwrap_or(after);
            if let Some(n) = number(after).filter(|_| starts) {
                // 59 to 64 were written into the AI tools' plan before there was a shared one
                item(n, word, has(if shared(n) { &k.shared } else { items }, n));
            }
        }
    }
    for (_, after) in around(line, "第 ") {
        if let Some(n) = number(after).filter(|n| shared(n) && after[n.len()..].starts_with(" 项")) {
            item(n, "第 ", has(&k.shared, n));
        }
    }
    bad
}

/// The files of the archive that `text` names: `archive/<name>.md`.
fn archived(text: &str) -> BTreeSet<&str> {
    around(text, "archive/")
        .filter_map(|(_, after)| after.split_once(".md"))
        .map(|(name, _)| name)
        .filter(|name| !name.is_empty() && !name.contains(|c: char| c.is_whitespace() || "`/*<>N".contains(c)))
        .collect()
}

/// The repository's text files: (path, text).
fn texts() -> Vec<(String, String)> {
    let root = util::root();
    let files = license_headers::repository_files(&root);
    files
        .into_iter()
        .filter(|f| TEXTS.iter().any(|e| f.ends_with(e)) && f != "xtask/src/docs.rs")
        .filter_map(|f| fs::read_to_string(root.join(&f)).ok().map(|text| (f, text)))
        .collect()
}

#[test]
fn no_line_is_too_long_to_be_found() {
    let mut bad = Vec::new();
    for (path, text) in texts().iter().filter(|(p, _)| p.ends_with(".md")) {
        for (i, line) in text.lines().enumerate().filter(|(_, l)| l.chars().count() > LONGEST_LINE) {
            bad.push(format!("{path}:{}: {} characters", i + 1, line.chars().count()));
        }
    }
    assert!(bad.is_empty(), "{} lines over {LONGEST_LINE} characters:\n{}", bad.len(), bad.join("\n"));
}

#[test]
fn what_is_cited_is_there() {
    let files = texts();
    let text = |name: &str| files.iter().find(|(p, _)| p == name).unwrap_or_else(|| panic!("no {name}")).1.as_str();
    let k = known(text(HISTORY), text(PLAN));
    // the index was read: some of each kind
    assert!(k.shared.contains("116") && k.mcp.contains("29d") && k.ferry.contains("21.2"));
    assert!(k.answers.contains("AQ") && k.answers.contains("K") && k.answers.contains("57"));
    let mut bad = Vec::new();
    for (path, text) in files.iter().filter(|(p, _)| !p.starts_with(ARCHIVE)) {
        for (i, line) in text.lines().enumerate() {
            bad.extend(dangling(line, &k).into_iter().map(|b| format!("{path}:{}: {b}", i + 1)));
        }
    }
    let root = util::root();
    for name in archived(text(HISTORY)).into_iter().filter(|n| !root.join(format!("{ARCHIVE}{n}.md")).is_file()) {
        bad.push(format!("{HISTORY}: no archive/{name}.md"));
    }
    assert!(bad.is_empty(), "{} citations:\n{}", bad.len(), bad.join("\n"));
}

/// The users' two guides (root plan item 129).
const GUIDES: [&str; 2] = ["docs/安装与使用.md", "docs/参考.md"];
/// Where the words on the screen come from.
const SCREENS: [&str; 4] = ["blender/ropeway/", "daz/scripts/", "daz/plugin/src/", "crates/installer/src/"];

/// What `text` writes between 「 and 」: the names of buttons, menus and options.
fn names(text: &str) -> BTreeSet<&str> {
    around(text, "「").filter_map(|(_, after)| after.split_once('」')).map(|(name, _)| name).collect()
}

/// The rows (Chinese, English) of the table of names at the end of the reference.
fn translated(text: &str) -> Vec<(&str, &str)> {
    let table = text.split_once("| 本文里 | 英文界面 |\n|---|---|\n").map_or("", |(_, t)| t);
    table.lines().filter_map(|l| l.strip_prefix("| ")?.strip_suffix(" |")?.split_once(" | ")).collect()
}

/// The names among `names` that no literal of the programs starts with (`&` marks a button's key).
fn not_on_the_screen<'a>(names: &BTreeSet<&'a str>, sources: &str) -> Vec<&'a str> {
    let there = |n: &str| ["\"", "'", "\"&"].iter().any(|q| sources.contains(&format!("{q}{n}")));
    names.iter().copied().filter(|n| !there(n)).collect()
}

/// The review of 2026-12-29 found four names in the guide that the programs no longer had.
#[test]
fn the_guides_name_what_is_on_the_screen() {
    let files = texts();
    let sources: String =
        files.iter().filter(|(p, _)| SCREENS.iter().any(|s| p.starts_with(s))).map(|(_, t)| t.as_str()).collect();
    // "English":\n    "Chinese" as on one line
    let flat = sources.split_whitespace().collect::<Vec<_>>().join(" ");
    for guide in GUIDES {
        let text = &files.iter().find(|(p, _)| p == guide).unwrap_or_else(|| panic!("no {guide}")).1;
        let names = names(text);
        assert!(names.len() > 20, "{guide}: {} names", names.len());
        assert_eq!(not_on_the_screen(&names, &sources), Vec::<&str>::new(), "{guide}");
    }
    let table = translated(&files.iter().find(|(p, _)| p == GUIDES[1]).unwrap().1);
    assert!(table.len() > 50, "{}", table.len());
    let wrong: Vec<_> = table.iter().filter(|(zh, en)| !flat.contains(&format!("\"{en}\": \"{zh}\""))).collect();
    assert!(wrong.is_empty(), "not translated so: {wrong:?}");
}

#[test]
fn a_name_the_programs_do_not_have_is_named() {
    let text = "点「发送到 DAZ」，再点「&Load」以外的「Load」和「姿势名称」。\n| 本文里 | 英文界面 |\n|---|---|\n| 动画 | Animation |\n";
    let names = names(text);
    assert_eq!(names.len(), 4);
    let sources = "\"发送到 DAZ\", \"&Load\", \"姿态名称\"";
    assert_eq!(not_on_the_screen(&names, sources), ["姿势名称"]);
    assert_eq!(translated(text), [("动画", "Animation")]);
}

/// The names the environment variables had in the two products before this one. A clean-up from a list missed one of the
/// five and about twenty places (root plan item 120); a test instance that sets only an old one listens on the user's own
/// mailbox.
const OLD_VARIABLES: [&str; 5] = ["DBB_MAILBOX", "DBB_SCRIPTS", "DBMCP_MAILBOX", "DBMCP_LISTEN", "DBMCP_SCRIPTS"];

#[test]
fn no_old_variable_name_is_left() {
    let records = |p: &str| p.starts_with(ARCHIVE) || [HISTORY, PLAN, "CHANGELOG.md"].contains(&p);
    let mut bad = Vec::new();
    for (path, text) in texts().iter().filter(|(p, _)| !records(p)) {
        for (i, line) in text.lines().enumerate() {
            bad.extend(OLD_VARIABLES.iter().filter(|v| line.contains(**v)).map(|v| format!("{path}:{}: {v}", i + 1)));
        }
    }
    assert!(bad.is_empty(), "{} old names:\n{}", bad.len(), bad.join("\n"));
}

#[test]
fn numbers_are_read_as_they_are_written() {
    let read = ["21 ", "21.2), ", "9.3a;", "29d's", "116"].map(number);
    assert_eq!(read, [Some("21"), Some("21.2"), Some("9.3a"), Some("29d"), Some("116")]);
    assert_eq!(["0.4.0", "5.2.6", "27x", "1234", "", "a"].map(number), [None; 6]);
    assert_eq!(["29)", "AQ and", "K,", "Daz", "123"].map(answer), [Some("29"), Some("AQ"), Some("K"), None, None]);
}

#[test]
fn a_citation_of_nothing_is_named() {
    let history = "- **第 60 项** a\n- **mcp 5** b\n- **Ferry 21.2** c `archive/ferry-21.md`\n#### Ferry 已答复 29：d\n已答复 30：e\n";
    let k = known(history, "### 61. f\n");
    let good = ["root plan item 60, plan items 61 and 62", "mcp plan item 5a, mcp 60, Ferry 21.2, Ferry 0.4.0, dbmcp 7", "第 61 项，第 99 个",
        "history.md \"已答复\" 29", "plan item 5"];
    for line in good {
        assert_eq!(dangling(line, &k), Vec::<String>::new(), "{line}");
    }
    let wrong = ["root plan item 62", "mcp plan item 21.2", "Ferry 5", "第 62 项", "history.md \"已答复\" 30", "plan item 6",
        "plan.md \"已答复\" 29"];
    for line in wrong {
        assert_eq!(dangling(line, &k).len(), 1, "{line}");
    }
    assert_eq!(archived(history), BTreeSet::from(["ferry-21"]));
}
