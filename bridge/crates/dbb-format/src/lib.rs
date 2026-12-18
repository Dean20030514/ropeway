// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Ferry's exchange format library (plan item 29): what `src/dbb_format` did in Python, moved to Rust one batch at a
//! time; `crates/dbb-format-py` makes it the Python module `dbb_format._core`, with the old module names and functions.
//!
//! The modules keep the Python modules' names and do their arithmetic as Python did ([`num`]: Python's int and float,
//! `sum()`, `**`, `%`, `min`/`max`, the `math` functions through the same C library, the same float formatting), in
//! the same order, so their results are the old ones bit for bit, ints where Python gave ints. Errors carry the
//! Python exception they stand for ([`Error`]).

use std::fmt;

pub mod animation;
pub mod arkit;
pub mod arrays;
pub mod axes;
pub mod buffers;
pub mod camera;
pub mod dson;
pub mod facecap;
pub mod formula;
pub mod hd;
pub mod ifacialmocap;
pub mod json;
pub mod lights;
pub mod mailbox;
pub mod material;
pub mod num;
pub mod package;
pub mod png;
pub mod pointcache;
pub mod pose;
pub mod record;
pub mod retarget;
pub mod rotation;
pub mod schema;
pub mod sha1;
pub mod shells;
pub mod sliders;
pub mod strands;
pub mod subd;
pub mod text;
pub mod value;

/// An error as the Python code raised it: each kind is the Python exception the binding raises.
#[derive(Clone, Debug)]
pub enum Error {
    Value(String),
    Type(String),
    /// AttributeError: a method the old code called on a record of the wrong type (`d.get` on a list, ...)
    Attribute(String),
    /// KeyError for a missing record key (a str)
    Key(String),
    Index(String),
    ZeroDivision(String),
    Overflow(String),
    /// the modules' own exceptions
    Formula(String),
    Subd(String),
    Png(String),
    Strands(String),
    Hd(String),
    Cache(String),
    /// dson.DsonError (a ValueError) and its MorphMismatch
    Dson(String),
    MorphMismatch(String),
    /// PackageError: the message and every problem found (its text lists the first 50)
    Package { message: String, errors: Vec<String> },
    /// `struct.error` and `zlib.error`, which the old code let through on a damaged file
    Struct(String),
    Zlib(String),
    /// `csv.Error` (`_csv.Error`): a capture file the csv module could not read
    Csv(String),
    /// a file that could not be read or written (OSError, FileNotFoundError, ...)
    Io { error: IoError, path: String },
    /// mailbox.MailboxError: a message that cannot be written or read
    Mailbox(String),
    /// mailbox.MailboxError for a message file that could not be read: "cannot read <path>: <the error>"
    MailboxRead { path: String, cause: Box<Error> },
}

/// What an `std::io::Error` says, kept so that errors can be copied (formula keeps some to raise later)
#[derive(Clone, Debug)]
pub struct IoError {
    pub kind: std::io::ErrorKind,
    pub code: Option<i32>,
    pub message: String,
}

impl From<std::io::Error> for IoError {
    fn from(e: std::io::Error) -> IoError {
        let message = e.to_string();
        // without Rust's " (os error N)": the system's own words, as Python's strerror
        let message = match message.rfind(" (os error ") {
            Some(i) if message.ends_with(')') => message[..i].to_string(),
            _ => message,
        };
        IoError { kind: e.kind(), code: e.raw_os_error(), message }
    }
}

impl fmt::Display for IoError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

/// An I/O error at `path`
pub fn io_error(error: std::io::Error, path: &str) -> Error {
    Error::Io { error: error.into(), path: path.to_string() }
}

pub type Result<T> = std::result::Result<T, Error>;

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Value(m)
            | Error::Type(m)
            | Error::Attribute(m)
            | Error::Index(m)
            | Error::ZeroDivision(m)
            | Error::Overflow(m)
            | Error::Formula(m)
            | Error::Subd(m)
            | Error::Png(m)
            | Error::Strands(m)
            | Error::Hd(m)
            | Error::Cache(m)
            | Error::Dson(m)
            | Error::MorphMismatch(m)
            | Error::Struct(m)
            | Error::Zlib(m)
            | Error::Csv(m)
            | Error::Mailbox(m) => f.write_str(m),
            Error::Key(k) => write!(f, "{k:?}"),
            Error::Package { message, errors } => {
                f.write_str(message)?;
                for e in errors.iter().take(50) {
                    write!(f, "\n  - {e}")?;
                }
                if errors.len() > 50 {
                    write!(f, "\n  ... and {} more", errors.len() - 50)?;
                }
                Ok(())
            }
            Error::Io { error, path } => write!(f, "{path}: {error}"),
            Error::MailboxRead { path, cause } => write!(f, "cannot read {path}: {cause}"),
        }
    }
}

impl std::error::Error for Error {}

/// `os.path.join(folder, *parts)` for the plain relative names a package uses ("strands/X.bin" split at "/"): each
/// part added after a separator unless the path already ends with one, or (Windows) is a bare drive: `C:` + `data`
/// is `C:data`, as `ntpath.join` makes it.
pub fn join_path(folder: &str, parts: &[&str]) -> String {
    let mut out = folder.to_string();
    for part in parts {
        let ends_sep = out.ends_with('/') || (cfg!(windows) && out.ends_with('\\'));
        let bare_drive = cfg!(windows) && {
            let mut c = out.chars();
            c.next().is_some() && c.next() == Some(':') && c.next().is_none()
        };
        if !out.is_empty() && !ends_sep && !bare_drive {
            out.push(std::path::MAIN_SEPARATOR);
        }
        out.push_str(part);
    }
    out
}

/// Python's `data[lo:hi]` bounds for a sequence of `len` items (negative bounds count from the end; clamped).
pub fn slice_bounds(len: usize, lo: i128, hi: i128) -> (usize, usize) {
    let n = len as i128;
    let fix = |i: i128| {
        let i = if i < 0 { i + n } else { i };
        i.clamp(0, n) as usize
    };
    let (a, b) = (fix(lo), fix(hi));
    (a, b.max(a))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn join_and_slices() {
        let sep = std::path::MAIN_SEPARATOR;
        assert_eq!(join_path("C:/pkg", &["strands", "a.bin"]), format!("C:/pkg{sep}strands{sep}a.bin"));
        assert_eq!(join_path("pkg/", &["a.bin"]), "pkg/a.bin");
        let drive = if cfg!(windows) { "C:data\\x" } else { "C:/data/x" };
        assert_eq!(join_path("C:", &["data", "x"]), drive);
        assert_eq!(slice_bounds(10, 2, 5), (2, 5));
        assert_eq!(slice_bounds(10, -3, 100), (7, 10));
        assert_eq!(slice_bounds(10, 8, 3), (8, 8));
        assert_eq!(slice_bounds(10, -30, -20), (0, 0));
    }
}
