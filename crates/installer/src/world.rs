// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Everything the installer reaches outside the file system: the registry, the processes, the programs it runs,
//! administrator rights, the console. The tests replace it.

use crate::text;
use std::collections::{BTreeMap, BTreeSet};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::sync::{Arc, Mutex, PoisonError};
use std::time::{Duration, Instant, SystemTime};

/// Daz Studio's settings (the user's real ones), read only.
const DAZ_KEY: &str = r"Software\DAZ\Studio6";
/// Where a Blender registers itself, for all users (HKLM) or this one (HKCU): `blender.<X.Y>\shell\open\command`.
const CLASSES: &str = r"Software\Classes";
/// Steam's settings: `SteamPath`, its folder.
const STEAM_KEY: &str = r"Software\Valve\Steam";
/// The packages from the Microsoft Store that are installed for this user, a key each, and how Blender's names start
/// (`BlenderFoundation.Blender_5.3.1.0_x64__<publisher>`, `BlenderFoundation.Blender5.2LTS_...`).
const STORE_KEY: &str =
    r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages";
pub const STORE_BLENDER: &str = "BlenderFoundation.Blender";
/// Smart App Control's state: HKLM\<this> VerifiedAndReputablePolicyState, 0 off, 1 on, 2 evaluation (as Microsoft's
/// "Test your app with Smart App Control" names it).
const SAC_KEY: &str = r"SYSTEM\CurrentControlSet\Control\CI\Policy";
const SAC_VALUE: &str = "VerifiedAndReputablePolicyState";
/// Windows' Code Integrity events, the one for a file it did not let load, and how many of the newest are looked at.
pub const CI_LOG: &str = "Microsoft-Windows-CodeIntegrity/Operational";
pub const CI_BLOCKED: u32 = 3077;
const CI_LOOKED_AT: usize = 200;
/// How a Blender prints its state (`blender.rs`).
pub const STATE: &str = "ROPEWAY-STATE ";

/// What a program printed and how it ended.
pub struct Ran {
    pub code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

impl Ran {
    /// The last `n` characters it printed, or its exit code.
    pub fn tail(&self, n: usize) -> String {
        let text = format!("{}{}", self.stdout, self.stderr);
        let text = text.trim();
        if text.is_empty() {
            return format!("退出码 {}", self.code.map_or("?".to_string(), |c| c.to_string()));
        }
        text.chars().skip(text::len(text).saturating_sub(n)).collect()
    }
}

pub trait World {
    /// The text values of HKCU\Software\DAZ\Studio6 (the user's real Daz Studio settings), read only.
    fn daz_settings(&self) -> BTreeMap<String, String>;
    /// Lower-case image names of the running processes.
    fn processes(&self) -> BTreeSet<String>;
    /// When the Claude desktop app that runs now started (its first process), or None when it does not run.
    fn desktop_started(&self) -> Option<SystemTime>;
    /// Runs `program` with `args` and the extra environment `envs` (stdin from NUL), at most `timeout`.
    fn run(&self, program: &Path, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran>;
    /// Runs this program again as administrator with `args` (the user answers the UAC prompt): Ok(Some(exit code)),
    /// Ok(None) when the user said no, Err(Windows error code) when Windows could not ask.
    fn elevate(&self, args: &[String]) -> Result<Option<u32>, u32>;
    /// Asks `prompt` on the console: the answer ("n" at the end of input), or None when nobody can answer there.
    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String>;
    /// Waits `time` before a program is looked for again.
    fn pause(&self, time: Duration);
    /// The commands that open a .blend file, as the Blenders registered them: `"<folder>\blender-launcher.exe" "%1"`.
    fn blender_commands(&self) -> Vec<String>;
    /// Steam's folder.
    fn steam(&self) -> Option<PathBuf>;
    /// The full names of the Blender packages from the Microsoft Store.
    fn store_blenders(&self) -> Vec<String>;
    /// Smart App Control's state (0 off, 1 on, 2 evaluation), or None when it cannot be read.
    fn smart_app_control(&self) -> Option<u32>;
    /// The newest block events (3077) of Code Integrity as XML, newest first; Err(Windows error code) when the log
    /// cannot be read.
    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32>;
}

/// The real world. With `sandbox` (--home) it reads nothing of the user's real setup: no Daz Studio settings, no
/// Claude desktop process, no registered, Steam or Store Blender, no Smart App Control state, no Code Integrity events,
/// only what the --test-* options give.
#[derive(Debug, Default)]
pub struct System {
    pub sandbox: bool,
    /// tests: the running processes' names
    pub running: Option<BTreeSet<String>>,
    /// tests: a file with the state every Blender is to report, instead of running it
    pub blender_state: Option<PathBuf>,
    pub sac: Option<Option<u32>>,
    pub desktop: Option<Option<SystemTime>>,
    /// tests: a file with a JSON list of event XML texts standing for Code Integrity's block events
    pub ci_events: Option<PathBuf>,
}

impl World for System {
    fn daz_settings(&self) -> BTreeMap<String, String> {
        if self.sandbox { BTreeMap::new() } else { win::registry_text(DAZ_KEY) }
    }

    fn processes(&self) -> BTreeSet<String> {
        self.running.clone().unwrap_or_else(win::process_names)
    }

    fn desktop_started(&self) -> Option<SystemTime> {
        if let Some(started) = self.desktop {
            return started;
        }
        if self.sandbox {
            return None;
        }
        // a process whose start time cannot be read: as if it had started long ago
        win::processes_named("claude.exe")
            .into_iter()
            .filter(|(path, _)| crate::clients::is_desktop_exe(path))
            .map(|(_, started)| started.unwrap_or(SystemTime::UNIX_EPOCH))
            .min()
    }

    fn run(&self, program: &Path, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran> {
        if let Some(file) = self.blender_state.as_ref().filter(|_| args.iter().any(|a| a == "--python-expr")) {
            let stdout = format!("{STATE}{}\n", std::fs::read_to_string(file)?.replace('\n', " "));
            return Ok(Ran { code: Some(0), stdout, stderr: String::new() });
        }
        run(program, args, envs, timeout)
    }

    fn elevate(&self, args: &[String]) -> Result<Option<u32>, u32> {
        let exe = std::env::current_exe().map_err(|e| e.raw_os_error().unwrap_or(1) as u32)?;
        win::elevate(&exe, &command_line(args))
    }

    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String> {
        if !win::stdin_is_console() {
            return None;
        }
        let _ = write!(out, "{prompt}");
        let _ = out.flush();
        let mut line = String::new();
        match io::stdin().read_line(&mut line) {
            Ok(0) | Err(_) => Some("n".into()),
            Ok(_) => Some(line),
        }
    }

    fn pause(&self, time: Duration) {
        std::thread::sleep(time);
    }

    fn blender_commands(&self) -> Vec<String> {
        if self.sandbox {
            return Vec::new();
        }
        let command = |machine: bool, class: &str| {
            let values = win::registry_values(machine, &format!(r"{CLASSES}\{class}\shell\open\command"));
            values.into_iter().find_map(|(name, value)| match value {
                win::RegValue::Text(text) if name.is_empty() => Some(text), // the key's default value
                _ => None,
            })
        };
        let classes = |machine: bool| win::subkeys_in(machine, CLASSES).into_iter().map(move |class| (machine, class));
        let blenders = [false, true].into_iter().flat_map(classes).filter(|(_, class)| class.starts_with("blender."));
        blenders.filter_map(|(machine, class)| command(machine, &class)).collect()
    }

    fn steam(&self) -> Option<PathBuf> {
        if self.sandbox {
            return None;
        }
        win::registry_text(STEAM_KEY).get("SteamPath").filter(|p| !p.is_empty()).map(|p| crate::env::normpath(p).into())
    }

    fn store_blenders(&self) -> Vec<String> {
        if self.sandbox {
            return Vec::new();
        }
        win::subkeys(STORE_KEY).into_iter().filter(|name| name.starts_with(STORE_BLENDER)).collect()
    }

    fn smart_app_control(&self) -> Option<u32> {
        if let Some(state) = self.sac {
            return state;
        }
        if self.sandbox { None } else { sac_from(&win::registry_values(true, SAC_KEY)) }
    }

    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32> {
        if let Some(file) = &self.ci_events {
            let text = std::fs::read_to_string(file).unwrap_or_default();
            return Ok(serde_json::from_str(&text).unwrap_or_default());
        }
        if self.sandbox { Ok(Vec::new()) } else { win::events(CI_LOG, CI_BLOCKED, CI_LOOKED_AT) }
    }
}

/// VerifiedAndReputablePolicyState when it is a number.
pub fn sac_from(values: &[(String, win::RegValue)]) -> Option<u32> {
    values.iter().find(|(name, _)| name == SAC_VALUE).and_then(|(_, v)| match v {
        win::RegValue::Number(n) => Some(*n),
        _ => None,
    })
}

/// How long after a program's end its output is still waited for: one it started and left running holds it open.
const LAST_WORDS: Duration = Duration::from_secs(3);

/// Reads `stream` on a thread of its own: what has come so far, and a channel that closes at its end.
fn reader(stream: Option<impl Read + Send + 'static>) -> (Arc<Mutex<Vec<u8>>>, Receiver<()>) {
    let (read, (open, closed)) = (Arc::new(Mutex::new(Vec::new())), mpsc::channel());
    let into = read.clone();
    std::thread::spawn(move || {
        let _open = open;
        let (Some(mut stream), mut chunk) = (stream, [0; 8192]) else { return };
        loop {
            match stream.read(&mut chunk) {
                Ok(0) => return,
                Ok(n) => into.lock().unwrap_or_else(PoisonError::into_inner).extend_from_slice(&chunk[..n]),
                Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
                Err(_) => return,
            }
        }
    });
    (read, closed)
}

/// Runs `program` with `args` and extra environment variables, at most `timeout` (then kills it and what it started);
/// stdin from NUL.
pub fn run(program: &Path, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran> {
    let mut child = Command::new(program)
        .args(args)
        .envs(envs.iter().map(|(k, v)| (k, v)))
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    let tree = win::ProcessTree::of(&child).ok(); // claude.cmd starts the program that does the work
    let (out, err) = (reader(child.stdout.take()), reader(child.stderr.take()));
    let deadline = Instant::now() + timeout;
    let status = loop {
        if let Some(status) = child.try_wait()? {
            break status;
        }
        if Instant::now() >= deadline {
            if let Some(tree) = tree {
                tree.kill();
            }
            let _ = child.kill();
            let _ = child.wait();
            return Err(io::Error::new(
                io::ErrorKind::TimedOut,
                format!("{} 超过 {} 秒没有结束", program.display(), timeout.as_secs()),
            ));
        }
        std::thread::sleep(Duration::from_millis(20));
    };
    let last = Instant::now() + LAST_WORDS;
    let said = |(read, closed): (Arc<Mutex<Vec<u8>>>, Receiver<()>)| {
        let _ = closed.recv_timeout(last.saturating_duration_since(Instant::now()));
        String::from_utf8_lossy(&read.lock().unwrap_or_else(PoisonError::into_inner)).into_owned()
    };
    Ok(Ran { code: status.code(), stdout: said(out), stderr: said(err) })
}

/// One argument quoted for a Windows command line, as programs built with Microsoft's C runtime (and Rust's) read it.
pub fn quote(arg: &str) -> String {
    if !arg.is_empty() && !arg.contains([' ', '\t', '"']) {
        return arg.to_string();
    }
    let mut quoted = String::from('"');
    let mut backslashes = 0;
    for c in arg.chars() {
        match c {
            '\\' => backslashes += 1,
            '"' => {
                quoted.push_str(&"\\".repeat(backslashes * 2 + 1));
                quoted.push('"');
                backslashes = 0;
            }
            _ => {
                quoted.push_str(&"\\".repeat(backslashes));
                quoted.push(c);
                backslashes = 0;
            }
        }
    }
    quoted.push_str(&"\\".repeat(backslashes * 2));
    quoted.push('"');
    quoted
}

pub fn command_line(args: &[String]) -> String {
    args.iter().map(|a| quote(a)).collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Runs a command line of this system's shell.
    fn shell(line: &str, timeout: Duration) -> io::Result<Ran> {
        let (shell, how) = if cfg!(windows) { ("cmd", "/c") } else { ("sh", "-c") };
        run(Path::new(shell), &[how.to_string(), line.to_string()], &[], timeout)
    }

    #[test]
    fn a_program_left_running_does_not_hold_up_the_one_that_started_it() {
        let line = if cfg!(windows) { "echo hi& start /b ping -n 20 127.0.0.1" } else { "echo hi; sleep 20 &" };
        let start = Instant::now();
        let ran = shell(line, Duration::from_secs(60)).unwrap();
        assert!(start.elapsed() < Duration::from_secs(10), "{:?}", start.elapsed());
        assert!(ran.code == Some(0) && ran.stdout.starts_with("hi"), "{:?} {}", ran.code, ran.stdout);
    }

    /// What a program that takes too long has started ends with it: claude.cmd only starts the one that does the work.
    #[cfg(windows)]
    #[test]
    fn a_program_that_takes_too_long_ends_with_what_it_started() {
        let folder = crate::tests::temp("too long");
        let late = folder.join("late.cmd");
        std::fs::write(&late, "@ping -n 4 127.0.0.1 >nul\r\n@echo late>\"%~dp0late.txt\"\r\n").unwrap();
        let args = ["/c", "cmd", "/c", &crate::env::show(&late)].map(String::from);
        let start = Instant::now();
        let ran = run(Path::new("cmd"), &args, &[], Duration::from_secs(1));
        assert_eq!(ran.err().map(|e| e.kind()), Some(io::ErrorKind::TimedOut));
        assert!(start.elapsed() < Duration::from_secs(3));
        std::thread::sleep(Duration::from_secs(4));
        assert!(!folder.join("late.txt").exists());
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn smart_app_control_from_the_registry() {
        use win::RegValue::{Number, Text};
        let state = |values: Vec<(&str, win::RegValue)>| {
            sac_from(&values.into_iter().map(|(k, v)| (k.to_string(), v)).collect::<Vec<_>>())
        };
        assert_eq!(state(vec![(SAC_VALUE, Number(1)), ("Other", Text("x".into()))]), Some(1));
        assert_eq!(state(vec![]), None);
        assert_eq!(state(vec![(SAC_VALUE, Text("1".into()))]), None);
    }
}
