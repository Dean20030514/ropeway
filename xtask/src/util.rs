// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the commands share: the repository root, finding programs, temporary folders, arguments,
//! running a program with a time limit, copying folders, JSON for Daz.

use std::ffi::OsString;
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use std::{env, fs, thread};

/// The repository root (the folder above this crate), which is the Cargo workspace.
pub fn root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).parent().expect("xtask is a folder of the repository").to_path_buf()
}

/// The cargo that runs this program, else the one on PATH.
pub fn cargo() -> OsString {
    env::var_os("CARGO").unwrap_or_else(|| "cargo".into())
}

/// The variables that move the mailbox (spec/MAILBOX.md M1), all to `folder`, for a program a check starts: a build
/// from before root plan item 69 reads only one of the two old names.
pub fn mailbox_env(folder: &Path) -> [(String, OsString); 3] {
    dazblender_mailbox::mailbox::ENVS.map(|name| (name.to_string(), folder.into()))
}

/// The variables whose value 0 keeps the Daz plugin from listening (spec/SERVER.md D1): the name since root
/// plan item 69, and the one before it. This and the two below are always set under both names: an installed plugin
/// from before item 70 reads only the old ones.
#[cfg(windows)]
pub const LISTEN: [&str; 2] = ["ROPEWAY_LISTEN", "DBMCP_LISTEN"];
/// The variables that name the folder of the transfer's Daz scripts (`daz_scripts`).
#[cfg(windows)]
pub const SCRIPTS: [&str; 2] = ["ROPEWAY_SCRIPTS", "DBB_SCRIPTS"];
/// The variables that name a folder whose dbmcp_tools.dsa runs in place of the plugin's built-in one.
#[cfg(windows)]
pub const TOOL_SCRIPTS: [&str; 2] = ["ROPEWAY_TOOL_SCRIPTS", "DBMCP_SCRIPTS"];

/// The transfer's Daz scripts, installed as Scripts\Ropeway in a content directory (root plan item 70).
#[cfg(windows)]
pub fn daz_scripts() -> PathBuf {
    root().join("daz").join("scripts")
}

/// Where cargo puts what it builds: CARGO_TARGET_DIR when set, else the workspace's `target` folder (the
/// `target-dir` of its .cargo\config.toml).
pub fn target_dir() -> PathBuf {
    env_nonempty("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|| root().join("target"))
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

/// An environment variable's value, None when unset or empty.
pub fn env_nonempty(name: &str) -> Option<OsString> {
    env::var_os(name).filter(|v| !v.is_empty())
}

/// JSON with every character outside ASCII written as `\uXXXX` (Daz's DzFile reads text as Latin-1).
#[cfg(windows)]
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

/// `path` as text with forward slashes (for messages and JSON a Daz script reads).
#[cfg(windows)]
pub fn slashes(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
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

#[cfg(test)]
pub mod tests {
    use super::*;

    /// A scratch folder for one test.
    pub fn scratch(name: &str) -> TempDir {
        TempDir::new(&format!("xtask-{name}-")).unwrap()
    }

    #[test]
    fn cargo_builds_into_the_target_dir() {
        // root plan item 56: this test program is itself in the folder target_dir() names
        let exe = env::current_exe().unwrap();
        assert!(exe.starts_with(target_dir()), "{} is not under {}", exe.display(), target_dir().display());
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

    #[cfg(windows)]
    #[test]
    fn json_for_daz_is_ascii() {
        let v = serde_json::json!({"name": "安装", "face": "😀", "plain": "a/b"});
        let text = ascii_json(&v);
        assert!(text.is_ascii(), "{text}");
        assert!(text.contains("\\u5b89\\u88c5") && text.contains("\\ud83d\\ude00"), "{text}");
        assert_eq!(slashes(Path::new(r"C:\a\b")), "C:/a/b");
        assert_eq!(serde_json::from_str::<serde_json::Value>(&text).unwrap(), v);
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
