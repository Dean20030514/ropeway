// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What daz-run shares with the rest of both sides' xtask: finding programs, taking options out of the arguments,
//! waiting for a program, dates, JSON for Daz, Windows command lines. Both xtasks' `util` re-export these.

use std::ffi::OsString;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Child;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use std::{env, thread};

/// The first `name` on PATH (with `.exe` on Windows), as a shell finds it.
pub fn which(name: &str) -> Option<PathBuf> {
    let names: Vec<String> = if cfg!(windows) && Path::new(name).extension().is_none() {
        vec![format!("{name}.exe"), name.to_string()]
    } else {
        vec![name.to_string()]
    };
    env::split_paths(&env::var_os("PATH")?)
        .flat_map(|dir| names.iter().map(move |n| dir.join(n)).collect::<Vec<_>>())
        .find(|p| p.is_file())
}

/// The Python the tests run with: `python` on PATH, else `python3` (Linux without a `python`).
pub fn python() -> Option<PathBuf> {
    which("python").or_else(|| which("python3"))
}

/// The Python a command needs, or a message saying it is missing.
pub fn require_python(why: &str) -> Result<PathBuf, String> {
    python().ok_or_else(|| format!("python not found on PATH (needed for {why})"))
}

/// Removes `--name` from `args`; whether it was there.
pub fn take_flag(args: &mut Vec<String>, name: &str) -> bool {
    let before = args.len();
    args.retain(|a| a != name);
    args.len() != before
}

/// Removes `--name <value>` from `args` and returns the value; Err when the value is missing.
pub fn take_value(args: &mut Vec<String>, name: &str) -> Result<Option<String>, String> {
    let Some(i) = args.iter().position(|a| a == name) else { return Ok(None) };
    if i + 1 >= args.len() {
        return Err(format!("{name} needs a value"));
    }
    let value = args.remove(i + 1);
    args.remove(i);
    Ok(Some(value))
}

/// Waits for `child` up to `limit`; true when it exited (its code in `code`), false when the time ran out.
pub fn wait_for(child: &mut Child, limit: Duration, code: &mut Option<i32>) -> io::Result<bool> {
    let deadline = Instant::now() + limit;
    loop {
        if let Some(status) = child.try_wait()? {
            *code = Some(status.code().unwrap_or(-1));
            return Ok(true);
        }
        if Instant::now() >= deadline {
            return Ok(false);
        }
        thread::sleep(Duration::from_millis(50));
    }
}

/// `t` in UTC as ISO 8601 with seven decimals, as .NET's round-trip format writes it: 2026-12-04T10:20:30.1234567Z.
pub fn iso_utc(t: SystemTime) -> String {
    let since = t.duration_since(UNIX_EPOCH).unwrap_or_default();
    let secs = since.as_secs() as i64;
    let (y, mo, d) = win::civil(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{mo:02}-{d:02}T{:02}:{:02}:{:02}.{:07}Z", s / 3600, s / 60 % 60, s % 60, since.subsec_nanos() / 100)
}

/// JSON with every character outside ASCII written as `\uXXXX` (Daz's DzFile reads text as Latin-1).
pub fn ascii_json(value: &serde_json::Value) -> String {
    let text = serde_json::to_string_pretty(value).expect("a JSON value serializes");
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        if c.is_ascii() {
            out.push(c);
        } else {
            let mut units = [0u16; 2];
            for u in c.encode_utf16(&mut units) {
                out.push_str(&format!("\\u{u:04x}"));
            }
        }
    }
    out
}

/// One argument quoted for a Windows command line (the rules CommandLineToArgvW reads back).
pub fn quote_arg(arg: &str) -> String {
    if !arg.is_empty() && !arg.contains([' ', '\t', '"']) {
        return arg.to_string();
    }
    let mut out = String::from("\"");
    let mut slashes = 0;
    for c in arg.chars() {
        match c {
            '\\' => slashes += 1,
            '"' => {
                out.push_str(&"\\".repeat(slashes * 2 + 1));
                slashes = 0;
            }
            _ => {
                out.push_str(&"\\".repeat(slashes));
                slashes = 0;
            }
        }
        if c != '\\' {
            out.push(c);
        }
    }
    out.push_str(&"\\".repeat(slashes * 2));
    out.push('"');
    out
}

/// `path` as text with forward slashes (for messages and JSON a Daz script reads).
pub fn slashes(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}

/// An environment variable's value, None when unset or empty.
pub fn env_nonempty(name: &str) -> Option<OsString> {
    env::var_os(name).filter(|v| !v.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn times_are_written_as_dotnet_writes_them() {
        let t = UNIX_EPOCH + Duration::from_secs(1_797_033_600) + Duration::from_nanos(123_456_789);
        assert_eq!(iso_utc(t), "2026-12-12T00:00:00.1234567Z");
        assert_eq!(iso_utc(UNIX_EPOCH - Duration::from_secs(1)), "1970-01-01T00:00:00.0000000Z", "before 1970: none");
        assert_eq!(iso_utc(UNIX_EPOCH + Duration::from_secs(951_782_400 + 86_399)), "2000-02-29T23:59:59.0000000Z");
    }

    #[test]
    fn json_for_daz_is_ascii() {
        let v = serde_json::json!({"name": "安装", "face": "😀", "plain": "a/b"});
        let text = ascii_json(&v);
        assert!(text.is_ascii(), "{text}");
        assert!(text.contains("\\u5b89\\u88c5") && text.contains("\\ud83d\\ude00"), "{text}");
        assert_eq!(serde_json::from_str::<serde_json::Value>(&text).unwrap(), v);
    }

    #[test]
    fn arguments_are_quoted_for_windows() {
        assert_eq!(quote_arg("plain"), "plain");
        assert_eq!(quote_arg(""), "\"\"");
        assert_eq!(quote_arg(r"C:\Program Files\x"), r#""C:\Program Files\x""#);
        assert_eq!(quote_arg(r"C:\a b\"), r#""C:\a b\\""#);
        assert_eq!(quote_arg(r#"say "hi""#), r#""say \"hi\"""#);
        assert_eq!(slashes(Path::new(r"C:\a\b")), "C:/a/b");
    }

    #[test]
    fn options_are_taken_out_of_the_arguments() {
        let mut args: Vec<String> = ["a", "--keep", "--instance", "X", "b"].map(String::from).to_vec();
        assert!(take_flag(&mut args, "--keep"));
        assert!(!take_flag(&mut args, "--keep"));
        assert_eq!(take_value(&mut args, "--instance").unwrap().as_deref(), Some("X"));
        assert_eq!(args, ["a", "b"]);
        let mut short: Vec<String> = vec!["--job".into()];
        assert!(take_value(&mut short, "--job").is_err());
    }
}
