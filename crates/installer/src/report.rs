// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What a step answers and what the commands print.

use std::io::{self, Write};
use std::path::Path;

/// Why a step was not done; the text is for the user.
#[derive(Debug, PartialEq)]
pub enum Problem {
    /// It cannot be done safely, or it failed.
    Refused(String),
    /// Left for later: the user has to do something first, such as close Daz Studio or Blender.
    Skipped(String),
    /// Some of its parts: why the others were not done, and the notes of those that were.
    Partly { failed: Vec<String>, done: Vec<String> },
}
pub use Problem::{Partly, Refused, Skipped};

pub type Step<T> = Result<T, Problem>;

impl Problem {
    pub fn text(&self) -> String {
        match self {
            Refused(text) | Skipped(text) => text.clone(),
            Partly { failed, .. } => failed.join("；"),
        }
    }
}

/// The outcome of a step with several parts, all of them tried: the notes of all, or what went wrong with some. Parts
/// that all wait for the user make all of it wait.
pub fn together(parts: impl IntoIterator<Item = Step<Vec<String>>>) -> Step<Vec<String>> {
    let (mut done, mut problems) = (Vec::new(), Vec::new());
    for part in parts {
        match part {
            Ok(notes) => done.extend(notes),
            Err(problem) => problems.push(problem),
        }
    }
    let waiting = problems.iter().all(|p| matches!(p, Skipped(_)));
    match problems.len() {
        0 => Ok(done),
        n if done.is_empty() && (n == 1 || waiting) => Err(problems.remove(0)),
        _ => Err(Partly { failed: problems.iter().map(Problem::text).collect(), done }),
    }
}

impl From<io::Error> for Problem {
    fn from(e: io::Error) -> Self {
        Refused(e.to_string())
    }
}

pub fn refused<T>(message: impl Into<String>) -> Step<T> {
    Err(Refused(message.into()))
}

pub fn skipped<T>(message: impl Into<String>) -> Step<T> {
    Err(Skipped(message.into()))
}

pub trait At<T> {
    /// The error, if any, as a failed step that names `path`.
    fn at(self, path: &Path) -> Step<T>;
}

impl<T> At<T> for io::Result<T> {
    fn at(self, path: &Path) -> Step<T> {
        self.map_err(|e| Refused(format!("{}：{e}", path.display())))
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind {
    Ok,
    Skip,
    Fail,
    /// Nothing to do here.
    Info,
    /// Worth knowing.
    Note,
}

/// The lines a command prints: ✓ done or fine, – skipped or not checked, ✗ failed or a problem, ! worth knowing, each
/// with its notes.
pub struct Report<'o> {
    pub out: &'o mut dyn Write,
    kinds: Vec<Kind>,
    /// What failed: the titles up to the colon.
    pub failed: Vec<String>,
}

impl<'o> Report<'o> {
    pub fn new(out: &'o mut dyn Write) -> Report<'o> {
        Report { out, kinds: Vec::new(), failed: Vec::new() }
    }

    pub fn say(&mut self, line: &str) {
        let _ = writeln!(self.out, "{line}");
        let _ = self.out.flush();
    }

    pub fn add(&mut self, kind: Kind, title: impl AsRef<str>, notes: &[String]) {
        let mark = match kind {
            Kind::Ok => "✓",
            Kind::Skip => "–",
            Kind::Fail => "✗",
            Kind::Info => " ",
            Kind::Note => "!",
        };
        self.say(&format!("{mark} {}", title.as_ref()));
        for note in notes {
            self.say(&format!("    {note}"));
        }
        self.kinds.push(kind);
        if kind == Kind::Fail {
            self.failed.extend(title.as_ref().split('：').next().map(String::from));
        }
    }

    /// Whether the step was done.
    pub fn step(&mut self, title: &str, result: Step<Vec<String>>) -> bool {
        match result {
            Ok(notes) => {
                self.add(Kind::Ok, title, &notes);
                true
            }
            Err(Skipped(why)) => {
                self.add(Kind::Skip, format!("{title}：跳过。{why}"), &[]);
                false
            }
            Err(Refused(why)) => {
                self.add(Kind::Fail, format!("{title}：没有完成。{why}"), &[]);
                false
            }
            Err(Partly { failed, done }) => {
                let notes = failed.iter().map(|why| format!("没有完成：{why}"));
                let notes: Vec<String> = notes.chain(done.iter().map(|note| format!("完成了：{note}"))).collect();
                self.add(Kind::Fail, format!("{title}：没有全部完成"), &notes);
                false
            }
        }
    }

    /// A problem the check found, and how to fix it.
    pub fn fail(&mut self, title: impl AsRef<str>, fix: impl AsRef<str>) {
        self.add(Kind::Fail, title, &[format!("修法：{}", fix.as_ref())]);
    }

    pub fn count(&self, kind: Kind) -> usize {
        self.kinds.iter().filter(|k| **k == kind).count()
    }
}
