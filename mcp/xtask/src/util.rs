// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the commands share: the repository root, finding programs, temporary folders, arguments, running a program
//! with a time limit, copying folders, dates. Adapted from Ferry's xtask (same author, GPL-3.0-or-later).

use std::ffi::OsString;
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use std::{env, fs, thread};

/// The repository root (the folder above this crate).
pub fn root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).parent().expect("xtask is a folder of the repository").to_path_buf()
}

/// The Cargo workspace: the DazBlender folder above this side's, with the Cargo.toml, Cargo.lock and
/// .cargo\config.toml both sides share (root plan item 56).
pub fn workspace_root() -> PathBuf {
    root().parent().expect("this side is a folder of the DazBlender repository").to_path_buf()
}

/// Where cargo puts what it builds: CARGO_TARGET_DIR when set, else the workspace's `target` folder (the
/// `target-dir` of its .cargo\config.toml).
pub fn target_dir() -> PathBuf {
    env_nonempty("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|| workspace_root().join("target"))
}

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

/// A folder under the system temporary folder, removed (with everything in it) when dropped.
pub struct TempDir(PathBuf);

impl TempDir {
    pub fn new(prefix: &str) -> io::Result<TempDir> {
        static COUNT: AtomicU32 = AtomicU32::new(0);
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().subsec_nanos();
        loop {
            let n = COUNT.fetch_add(1, Ordering::Relaxed);
            let path = env::temp_dir().join(format!("{prefix}{}-{nanos}-{n}", std::process::id()));
            match fs::create_dir(&path) {
                Ok(()) => return Ok(TempDir(path)),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            }
        }
    }

    pub fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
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

/// How a program run with [`run_captured`] ended.
pub struct Outcome {
    /// None: killed after the time limit.
    pub code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

fn reader(stream: Option<impl Read + Send + 'static>) -> thread::JoinHandle<Vec<u8>> {
    thread::spawn(move || {
        let mut buf = Vec::new();
        if let Some(mut s) = stream {
            let _ = s.read_to_end(&mut buf);
        }
        buf
    })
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

/// Runs `cmd` with its output captured (decoded as UTF-8, bad bytes replaced) and kills it after `limit`.
pub fn run_captured(cmd: &mut Command, limit: Duration) -> io::Result<Outcome> {
    run_fed(cmd, None, limit)
}

/// [`run_captured`], with `input` written to the program's standard input (closed after it; none: no input).
pub fn run_fed(cmd: &mut Command, input: Option<Vec<u8>>, limit: Duration) -> io::Result<Outcome> {
    let stdin = if input.is_some() { Stdio::piped() } else { Stdio::null() };
    let mut child = cmd.stdin(stdin).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
    if let (Some(bytes), Some(mut pipe)) = (input, child.stdin.take()) {
        // a thread: a program that answers before it has read everything must not wait for us forever
        thread::spawn(move || {
            use std::io::Write;
            let _ = pipe.write_all(&bytes);
        });
    }
    let (out, err) = (reader(child.stdout.take()), reader(child.stderr.take()));
    let mut code = None;
    if !wait_for(&mut child, limit, &mut code)? {
        let _ = child.kill();
        let _ = child.wait();
    }
    let text = |h: thread::JoinHandle<Vec<u8>>| String::from_utf8_lossy(&h.join().unwrap_or_default()).into_owned();
    Ok(Outcome { code, stdout: text(out), stderr: text(err) })
}

/// Copies the folder `src` to `dst` (created), leaving out every file or folder whose name `skip` accepts.
pub fn copy_tree(src: &Path, dst: &Path, skip: &dyn Fn(&str) -> bool) -> io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let name = entry.file_name().to_string_lossy().into_owned();
        if skip(&name) {
            continue;
        }
        if entry.file_type()?.is_dir() {
            copy_tree(&entry.path(), &dst.join(&name), skip)?;
        } else {
            fs::copy(entry.path(), dst.join(&name))?;
        }
    }
    Ok(())
}

/// Every file under `dir`, as paths relative to it with `/` between folders, sorted; and every folder, ending in `/`.
pub fn walk(dir: &Path) -> io::Result<(Vec<String>, Vec<String>)> {
    fn go(dir: &Path, prefix: &str, files: &mut Vec<String>, dirs: &mut Vec<String>) -> io::Result<()> {
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            let name = format!("{prefix}{}", entry.file_name().to_string_lossy());
            if entry.file_type()?.is_dir() {
                dirs.push(format!("{name}/"));
                go(&entry.path(), &format!("{name}/"), files, dirs)?;
            } else {
                files.push(name);
            }
        }
        Ok(())
    }
    let (mut files, mut dirs) = (Vec::new(), Vec::new());
    go(dir, "", &mut files, &mut dirs)?;
    files.sort();
    dirs.sort();
    Ok((files, dirs))
}

/// (year, month, day) of a day counted from 1970-01-01 (Howard Hinnant's civil_from_days).
pub fn civil(days: i64) -> (i64, u32, u32) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let month = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    (yoe + era * 400 + i64::from(month <= 2), month, day)
}

/// `t` in UTC as ISO 8601 with seven decimals, as .NET's round-trip format writes it: 2026-12-04T10:20:30.1234567Z.
pub fn iso_utc(t: SystemTime) -> String {
    let since = t.duration_since(UNIX_EPOCH).unwrap_or_default();
    let secs = since.as_secs() as i64;
    let (y, mo, d) = civil(secs.div_euclid(86_400));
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
pub mod tests {
    use super::*;

    /// A scratch folder for one test.
    pub fn scratch(name: &str) -> TempDir {
        TempDir::new(&format!("dbmcp-xtask-{name}-")).unwrap()
    }

    #[test]
    fn cargo_builds_into_the_target_dir() {
        // root plan item 56: this test program is itself in the folder target_dir() names
        let exe = env::current_exe().unwrap();
        assert!(exe.starts_with(target_dir()), "{} is not under {}", exe.display(), target_dir().display());
    }

    #[test]
    fn dates_are_read_from_days_since_1970() {
        assert_eq!(civil(0), (1970, 1, 1));
        assert_eq!(civil(20_803), (2026, 12, 16));
        assert_eq!(civil(-1), (1969, 12, 31));
        assert_eq!(civil(11_016), (2000, 2, 29));
        let t = UNIX_EPOCH + Duration::from_secs(1_797_033_600) + Duration::from_nanos(123_456_789);
        assert_eq!(iso_utc(t), "2026-12-12T00:00:00.1234567Z");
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

    #[test]
    fn a_program_past_its_time_is_killed() {
        let (program, args): (&str, &[&str]) =
            if cfg!(windows) { ("powershell", &["-NoProfile", "-Command", "Start-Sleep 30"]) } else { ("sleep", &["30"]) };
        let start = Instant::now();
        let out = run_captured(Command::new(program).args(args), Duration::from_millis(300)).unwrap();
        assert_eq!(out.code, None);
        assert!(start.elapsed() < Duration::from_secs(20));
    }
}
