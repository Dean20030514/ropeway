// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Installing DazBlenderMCP on Windows (plan items 6, 26; in Rust since item 30.2): `dbmcp install|uninstall|status`.
//! The server (this program, copied to `%USERPROFILE%\.dazblendermcp\server\dbmcp.exe`), its registration in MCP
//! clients, the Blender extension and the Daz Studio plugin, and taking them away again.
//!
//! Each step changes only what it owns:
//! - the registrations named `daz` and `blender`. An older registration under the same name, such as DazScriptServer's
//!   daz-mcp-server or this project's Python server, is replaced (user decision 2026-12-07).
//! - the extension `ropeway`, the plugin `dsp_Ropeway.dll`, and `~/.dazblendermcp`. Ferry installs the same two (root
//!   plan items 70 and 71). The plugin is refused while one of the two DLLs it replaced is there; the extension does
//!   nothing while one of the two it replaced is enabled: named here, removed by the user (by the installer from root
//!   plan item 72 on).
//!
//! Configuration files:
//! - A file is backed up before its first change of the day.
//! - The new text is written only after it parses and differs from the old text in those two entries alone.
//! - A file that does not parse is left alone.
//!
//! With `--home` (tests), every outside location must be redirected too, or the step is refused. Otherwise the
//! clients' own CLIs, Blender or the copy into Daz Studio's plugins folder would reach the user's real setup. Claude
//! desktop's folders are looked for under `<home>\AppData` then, never under the real %LOCALAPPDATA% or %APPDATA%.
//! Messages for users are Simplified Chinese.

use crate::toml::{self, Table, Toml};
use crate::text::{plain, pretty, truthy};
use crate::{mailbox, text};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{self, BufRead, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant, SystemTime};

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
pub const NAMES: [&str; 2] = ["daz", "blender"]; // the registered server names, one per app (`--app`)
const EXE: &str = "dbmcp.exe";
const OLD_SERVER_SCRIPT: &str = "dbmcp_server.py"; // the Python server, 0.2.0 and earlier
const EXT_ID: &str = "ropeway";
/// The two extensions it replaced (blender/ropeway/__init__.py OLD_EXTENSIONS): (id, the name the user knows)
const OLD_EXTENSIONS: [(&str, &str); 2] = [("dbb_bridge", "Ferry"), ("dazblender_mcp", "DazBlenderMCP")];
pub const DLL: &str = "dsp_Ropeway.dll";
/// The two plugins it replaced (Ferry's and ours, 0.4.0 and 0.2.0): Daz Studio cannot have them beside it, they
/// register the same actions and answer the same requests. Until root plan item 72 their own uninstallers go first.
const OLD_DLLS: [&str; 2] = ["dsp_DazBlenderBridge.dll", "dsp_DazBlenderMCP.dll"];
const MIN_BLENDER: (u32, u32) = (5, 2);
const TOOL_TIMEOUT_S: i128 = 120; // the server answers a call within about 50 s; longer ones become jobs (SPEC.md S17)
pub const BEGIN: &str = "# >>> DazBlenderMCP: written by its installer, removed by uninstall.cmd";
pub const END: &str = "# <<< DazBlenderMCP";
const FERRY_LEAST: [u128; 3] = [0, 2, 0]; // Ferry for the link tools
const FERRY_UPDATES: [u128; 3] = [0, 3, 0]; // for send_to_blender's `update`
pub const FERRY_SCRIPT: &str = r"Scripts\Ropeway\dbb_export.js"; // in a Daz content directory
const SAC_KEY: &str = r"SYSTEM\CurrentControlSet\Control\CI\Policy"; // Smart App Control's state (HKLM)
const CI_LOG: &str = "Microsoft-Windows-CodeIntegrity/Operational"; // Windows' Code Integrity events (plan item 29b)
const CI_BLOCKED: u32 = 3077; // "did not meet the signing level requirements or violated code integrity policy"
const CI_LOOKED_AT: usize = 200; // the newest block events the self-check reads
const SAC_POLICY: &str = "VerifiedAndReputable"; // how Smart App Control's policy names start (…Desktop: enforcing)

/// What a Blender's profile holds: our extension (installed, enabled, its version) and `old`, the ids of the extensions
/// it replaced (OLD_EXTENSIONS) that are enabled.
const BLENDER_SCRIPT: &str = r#"
import bpy, json, os, tomllib
d = bpy.utils.user_resource('EXTENSIONS', path='user_default')
def version(folder):
    try:
        with open(os.path.join(folder, 'blender_manifest.toml'), 'rb') as f:
            return str(tomllib.load(f).get('version'))
    except (OSError, ValueError):
        return None
addons = bpy.context.preferences.addons.keys()
print('DBMCP-STATE ' + json.dumps({
    'enabled': 'bl_ext.user_default.ropeway' in addons,
    'installed': os.path.isfile(os.path.join(d, 'ropeway', 'blender_manifest.toml')),
    'version': version(os.path.join(d, 'ropeway')), 'folder': d,
    'old': [i for i in ('dbb_bridge', 'dazblender_mcp') if any(k.rpartition('.')[2] == i for k in addons)]}))
"#;

fn blender_state_expr() -> String {
    format!("exec({})", text::quote(BLENDER_SCRIPT))
}

// ---- errors, text, files ---------------------------------------------------------------------------------------------

/// Why a step was not done: refused (it cannot be done safely, or it failed) or skipped (the user has to do something
/// first, such as close Daz Studio or Blender). The text is for the user.
#[derive(Debug, PartialEq)]
pub enum Problem {
    Refused(String),
    Skipped(String),
}
use Problem::{Refused, Skipped};

impl From<io::Error> for Problem {
    fn from(e: io::Error) -> Self {
        Refused(e.to_string())
    }
}

type Step<T> = Result<T, Problem>;

fn refused<T>(message: impl Into<String>) -> Step<T> {
    Err(Refused(message.into()))
}

fn show(path: &Path) -> String {
    path.display().to_string()
}

/// Python's `str.splitlines(keepends=True)`.
pub fn split_lines(text: &str) -> Vec<&str> {
    let mut lines = Vec::new();
    let mut start = 0;
    let mut chars = text.char_indices().peekable();
    while let Some((i, c)) = chars.next() {
        let end = match c {
            '\r' if chars.peek().is_some_and(|(_, n)| *n == '\n') => {
                chars.next();
                i + 2
            }
            '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}' => {
                i + c.len_utf8()
            }
            _ => continue,
        };
        lines.push(&text[start..end]);
        start = end;
    }
    if start < text.len() {
        lines.push(&text[start..]);
    }
    lines
}

fn bare(line: &str) -> &str {
    line.trim_end_matches(['\r', '\n'])
}

/// A line of split_lines() without its line break, as `str.splitlines()` gives it.
fn no_end(line: &str) -> &str {
    if let Some(l) = line.strip_suffix("\r\n") {
        return l;
    }
    match line.chars().last() {
        Some(
            c @ ('\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'),
        ) => &line[..line.len() - c.len_utf8()],
        _ => line,
    }
}

/// The last `n` characters of a program's output, or its exit code.
fn tail(r: &Ran, n: usize) -> String {
    let text = format!("{}{}", r.stdout, r.stderr);
    let text = text.trim();
    if text.is_empty() {
        return format!("退出码 {}", r.code.map_or("?".to_string(), |c| c.to_string()));
    }
    let count = text.chars().count();
    text.chars().skip(count.saturating_sub(n)).collect()
}

/// (text, had a BOM), or (None, false) when the file does not exist. Line endings are kept.
fn read_text(path: &Path) -> Step<(Option<String>, bool)> {
    let data = match fs::read(path) {
        Ok(d) => d,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok((None, false)),
        Err(e) => return Err(e.into()),
    };
    let bom = data.starts_with(b"\xef\xbb\xbf");
    match String::from_utf8(data[if bom { 3 } else { 0 }..].to_vec()) {
        Ok(text) => Ok((Some(text), bom)),
        Err(_) => refused(format!("{} 不是 UTF-8 文本，没有改动", show(path))),
    }
}

/// Write `new` over `old` (None: the file is new): back the old file up first, then replace it. Returns the backup.
fn write_text(env: &Env, path: &Path, old: Option<&str>, new: &str, bom: bool) -> Step<Option<PathBuf>> {
    if old == Some(new) {
        return Ok(None);
    }
    let mut backup = None;
    if old.is_some() {
        let b = PathBuf::from(format!("{}.bak-{}-dbmcp", show(path), env.today));
        if !b.exists() {
            // keep the day's first backup: it holds the state before any change
            fs::copy(path, &b)?;
        }
        backup = Some(b);
    }
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = PathBuf::from(format!("{}.dbmcp-tmp", show(path)));
    let mut bytes = if bom { b"\xef\xbb\xbf".to_vec() } else { Vec::new() };
    bytes.extend_from_slice(new.as_bytes());
    fs::write(&tmp, bytes)?;
    fs::rename(&tmp, path)?;
    Ok(backup)
}

fn newline_of(text: &str) -> &'static str {
    if text.contains("\r\n") { "\r\n" } else { "\n" }
}

/// (`text` without the installer's marked block and the blank line append_block() put before it, the lines inside
/// that block: "" when there is none).
pub fn split_block(text: &str) -> Step<(String, String)> {
    let (mut out, mut block, mut inside) = (Vec::<&str>::new(), String::new(), false);
    for line in split_lines(text) {
        if bare(line) == BEGIN {
            inside = true;
            if out.last().is_some_and(|l| l.trim().is_empty()) {
                out.pop();
            }
        } else if inside {
            inside = bare(line) != END;
            if inside {
                block.push_str(line);
            }
        } else {
            out.push(line);
        }
    }
    if inside {
        return refused("DazBlenderMCP 的标记行不成对（有人改过这一段），没有改动，请手动检查");
    }
    Ok((out.concat(), block))
}

fn append_block(text: &str, lines: &[String]) -> String {
    let nl = newline_of(text);
    let mut text = text.to_string();
    if !text.is_empty() && !text.ends_with(['\n', '\r']) {
        text.push_str(nl);
    }
    if !text.trim().is_empty() {
        text.push_str(nl);
    }
    let mut all = vec![BEGIN.to_string()];
    all.extend(lines.iter().cloned());
    all.push(END.to_string());
    text + &all.join(nl) + nl
}

/// `os.path.normpath` for Windows paths.
pub fn normpath(path: &str) -> String {
    let path = path.replace('/', "\\");
    let (drive, rest) = if let Some(unc) = path.strip_prefix("\\\\") {
        let parts: Vec<&str> = unc.splitn(3, '\\').collect();
        if parts.len() >= 2 {
            let drive = format!("\\\\{}\\{}", parts[0], parts[1]);
            let rest = path[drive.len()..].to_string();
            (drive, rest)
        } else {
            (String::new(), path.clone())
        }
    } else if path.len() >= 2 && path.as_bytes()[1] == b':' {
        (path[..2].to_string(), path[2..].to_string())
    } else {
        (String::new(), path.clone())
    };
    let root = rest.starts_with('\\');
    let mut parts: Vec<&str> = Vec::new();
    for part in rest.split('\\') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|p| *p != "..") => {
                parts.pop();
            }
            ".." if root => {}
            p => parts.push(p),
        }
    }
    let joined = format!("{drive}{}{}", if root { "\\" } else { "" }, parts.join("\\"));
    if joined.is_empty() { ".".to_string() } else { joined }
}

fn same_path(a: &str, b: &str) -> bool {
    normpath(a).to_lowercase() == normpath(b).to_lowercase()
}

/// Whether two paths name the same file (8.3 and long forms alike).
fn same_file(a: &Path, b: &Path) -> bool {
    match (fs::canonicalize(a), fs::canonicalize(b)) {
        (Ok(x), Ok(y)) => x == y,
        _ => same_path(&show(a), &show(b)),
    }
}

fn same_bytes(a: &Path, b: &Path) -> bool {
    match (fs::read(a), fs::read(b)) {
        (Ok(x), Ok(y)) => x == y,
        _ => false,
    }
}

/// '0.3.0-dev' -> [0, 3, 0, 0, 0, 0]; [] when it does not start with a number (Python's tuples compare the same way).
pub fn version_tuple(text: &str) -> Vec<u128> {
    let mut parts = Vec::new();
    let mut rest = text;
    loop {
        let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
        if digits.is_empty() {
            break;
        }
        parts.push(digits.parse().unwrap_or(u128::MAX));
        rest = &rest[digits.len()..];
        match rest.strip_prefix('.') {
            Some(r) if r.starts_with(|c: char| c.is_ascii_digit()) => rest = r,
            _ => break,
        }
    }
    if parts.is_empty() {
        return parts;
    }
    parts.extend([0, 0, 0]);
    parts
}

// ---- the environment ---------------------------------------------------------------------------------------------------

/// What a program printed and how it ended.
pub struct Ran {
    pub code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

/// Where things are and how programs run: tests redirect the parts that reach outside.
pub struct Env {
    pub sandbox: bool,
    pub home: PathBuf,
    pub program_files: PathBuf,
    pub daz_plugins: Option<PathBuf>,
    pub mailbox: Option<PathBuf>,
    pub content_dirs: Option<Vec<PathBuf>>,
    pub today: String,
    /// This program: what `install` copies.
    pub exe: PathBuf,
    // tests only (with --home)
    pub running: Option<BTreeSet<String>>,
    pub blender_state: Option<PathBuf>,
    pub sac: Option<Option<u32>>,
    pub desktop: Option<Option<SystemTime>>,
    pub ci_events: Option<PathBuf>, // a JSON list of event XML texts standing for Code Integrity's block events
}

fn var(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|v| !v.is_empty())
}

impl Env {
    pub fn new(home: Option<&str>) -> Env {
        let (y, m, d, ..) = win::local_time();
        Env {
            sandbox: home.is_some(),
            home: home.map(|h| mailbox::absolute(Path::new(h))).unwrap_or_else(mailbox::home),
            program_files: PathBuf::from(var("ProgramFiles").unwrap_or_else(|| r"C:\Program Files".to_string())),
            daz_plugins: None,
            mailbox: None,
            content_dirs: None,
            today: format!("{y:04}{m:02}{d:02}"),
            exe: std::env::current_exe().unwrap_or_else(|_| PathBuf::from(EXE)),
            running: None,
            blender_state: None,
            sac: None,
            desktop: None,
            ci_events: None,
        }
    }

    /// %LOCALAPPDATA% and %APPDATA%; in tests (--home) the folders under the home, so the real ones are never read.
    fn app_data(&self) -> (PathBuf, PathBuf) {
        let under = |sub: &str| self.home.join("AppData").join(sub);
        if self.sandbox {
            return (under("Local"), under("Roaming"));
        }
        (
            var("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| under("Local")),
            var("APPDATA").map(PathBuf::from).unwrap_or_else(|| under("Roaming")),
        )
    }

    /// When the Claude desktop app that runs now started (its first process), or None when it does not run. Never the
    /// real processes in tests.
    fn desktop_started(&self) -> Option<SystemTime> {
        if let Some(started) = self.desktop {
            return started;
        }
        if self.sandbox {
            return None;
        }
        let found: Vec<Option<SystemTime>> = win::processes_named("claude.exe")
            .into_iter()
            .filter(|(path, _)| is_desktop_exe(path))
            .map(|(_, started)| started)
            .collect();
        // a process whose start time cannot be read: as if it had started long ago
        found.iter().map(|t| t.unwrap_or(SystemTime::UNIX_EPOCH)).min()
    }

    /// The mailbox the registered servers use: --mailbox (tests), else as the server finds it (rule M1).
    fn mailbox_root(&self) -> PathBuf {
        self.mailbox
            .clone()
            .unwrap_or_else(|| mailbox::root_in(&self.home, |name| std::env::var_os(name)))
    }

    /// Daz Studio's content directories as Ferry's installer finds them: ContentDir0, 1, ... in
    /// HKCU\Software\DAZ\Studio6, else its two default libraries. Read only; tests give their own (none by default).
    fn daz_content_dirs(&self) -> Vec<PathBuf> {
        if self.content_dirs.is_some() || self.sandbox {
            return self.content_dirs.clone().unwrap_or_default();
        }
        let public = var("PUBLIC").unwrap_or_else(|| r"C:\Users\Public".to_string());
        content_dirs_from(&win::registry_values(false, r"Software\DAZ\Studio6"), &self.home, &public)
    }

    /// Smart App Control's state, 0 off, 1 on, 2 evaluation (VerifiedAndReputablePolicyState, as Microsoft's "Test
    /// your app with Smart App Control" names it), or None. Read only; never in tests.
    fn smart_app_control(&self) -> Option<u32> {
        if let Some(state) = self.sac {
            return state;
        }
        if self.sandbox {
            return None;
        }
        sac_from(&win::registry_values(true, SAC_KEY))
    }

    /// The newest Code Integrity block events (3077) as XML, newest first; none when the log cannot be read. Read
    /// only; in tests the ones `--test-ci-events` gives, else none.
    fn ci_blocks(&self) -> Vec<String> {
        if let Some(file) = &self.ci_events {
            return fs::read_to_string(file).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        }
        if self.sandbox {
            return Vec::new();
        }
        win::events(CI_LOG, CI_BLOCKED, CI_LOOKED_AT).unwrap_or_default()
    }

    fn data(&self) -> PathBuf {
        self.home.join(".dazblendermcp")
    }

    fn server_dir(&self) -> PathBuf {
        self.data().join("server")
    }

    fn installed_exe(&self) -> PathBuf {
        self.server_dir().join(EXE)
    }

    /// `shutil.which`: the first PATH folder holding `name` with one of PATHEXT's endings.
    fn which(&self, name: &str) -> Option<PathBuf> {
        let exts = var("PATHEXT").unwrap_or_else(|| ".COM;.EXE;.BAT;.CMD".to_string());
        let path = var("PATH")?;
        for dir in path.split(';').filter(|d| !d.is_empty()) {
            for ext in exts.split(';').filter(|e| !e.is_empty()) {
                let candidate = Path::new(dir).join(format!("{name}{}", ext.to_lowercase()));
                if candidate.is_file() {
                    return Some(candidate);
                }
            }
        }
        None
    }

    /// The environment changes for one Blender version. In tests BLENDER_USER_RESOURCES stands for the folder that
    /// holds one profile per version (as %APPDATA%\Blender Foundation\Blender does), so each version keeps its own.
    /// The folder is made first: Blender ignores a BLENDER_USER_RESOURCES that does not exist and reads the user's
    /// real preferences instead (measured with 5.2.5 and 5.3.0).
    pub fn blender_environ(&self, version: (u32, u32)) -> Vec<(String, String)> {
        match var("BLENDER_USER_RESOURCES") {
            Some(res) if self.sandbox => {
                let folder = Path::new(&res).join(format!("{}.{}", version.0, version.1));
                let _ = fs::create_dir_all(&folder);
                vec![("BLENDER_USER_RESOURCES".to_string(), show(&folder))]
            }
            _ => Vec::new(),
        }
    }

    /// Lower-case image names of the running processes.
    fn processes(&self) -> BTreeSet<String> {
        self.running.clone().unwrap_or_else(win::process_names)
    }

    /// Run cmd.exe with `parameters` as administrator (the user answers the UAC prompt).
    fn elevate(&self, parameters: &str) -> Result<Option<u32>, u32> {
        let root = var("SystemRoot").unwrap_or_else(|| r"C:\Windows".to_string());
        win::elevate(&Path::new(&root).join("System32").join("cmd.exe"), parameters)
    }
}

/// Run `program` with `args` and extra environment variables, at most `timeout`; stdin from NUL.
pub fn run(program: &Path, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran> {
    let mut child = Command::new(program)
        .args(args)
        .envs(envs.iter().map(|(k, v)| (k, v)))
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    let reader = |stream: Option<Box<dyn Read + Send>>| {
        std::thread::spawn(move || {
            let mut bytes = Vec::new();
            if let Some(mut s) = stream {
                let _ = s.read_to_end(&mut bytes);
            }
            String::from_utf8_lossy(&bytes).into_owned()
        })
    };
    let out = reader(child.stdout.take().map(|s| Box::new(s) as Box<dyn Read + Send>));
    let err = reader(child.stderr.take().map(|s| Box::new(s) as Box<dyn Read + Send>));
    let deadline = Instant::now() + timeout;
    let status = loop {
        if let Some(status) = child.try_wait()? {
            break status;
        }
        if Instant::now() >= deadline {
            let _ = child.kill();
            let _ = child.wait();
            return Err(io::Error::new(
                io::ErrorKind::TimedOut,
                format!("{} 超过 {} 秒没有结束", show(program), timeout.as_secs()),
            ));
        }
        std::thread::sleep(Duration::from_millis(20));
    };
    Ok(Ran { code: status.code(), stdout: out.join().unwrap_or_default(), stderr: err.join().unwrap_or_default() })
}

/// ContentDir<n> in number order (empty or non-text values skipped), else Daz's two default libraries.
pub fn content_dirs_from(values: &[(String, win::RegValue)], home: &Path, public: &str) -> Vec<PathBuf> {
    let mut found: Vec<(u128, String)> = values
        .iter()
        .filter_map(|(name, value)| {
            let n = name.strip_prefix("ContentDir")?;
            if n.is_empty() || !n.chars().all(|c| c.is_ascii_digit()) {
                return None;
            }
            match value {
                win::RegValue::Text(t) if !t.is_empty() => Some((n.parse().unwrap_or(u128::MAX), normpath(t))),
                _ => None,
            }
        })
        .collect();
    found.sort_by_key(|(n, _)| *n);
    if !found.is_empty() {
        return found.into_iter().map(|(_, d)| PathBuf::from(d)).collect();
    }
    vec![
        home.join("Documents").join("DAZ 3D").join("Studio").join("My Library"),
        Path::new(public).join("Documents").join("My DAZ 3D Library"),
    ]
}

/// VerifiedAndReputablePolicyState when it is a number.
pub fn sac_from(values: &[(String, win::RegValue)]) -> Option<u32> {
    values.iter().find(|(name, _)| name == "VerifiedAndReputablePolicyState").and_then(|(_, v)| match v {
        win::RegValue::Number(n) => Some(*n),
        _ => None,
    })
}

/// A Code Integrity block event (3077) as the self-check needs it (plan item 29b): when, the file Windows did not let
/// load (written `\Device\HarddiskVolumeN\…`), and the friendly name of the policy that blocked it (none in the
/// event's version 0).
#[derive(Debug, PartialEq)]
pub struct CiBlock {
    pub time: Option<SystemTime>,
    pub file: String,
    pub policy: String,
}

/// An event's XML as a CiBlock; None when it names no file.
pub fn ci_block(xml: &str) -> Option<CiBlock> {
    let time = xml.split("<TimeCreated SystemTime=").nth(1).and_then(|rest| {
        let quote = rest.chars().next()?;
        utc_time(rest[1..].split(quote).next()?)
    });
    Some(CiBlock {
        time,
        file: event_data(xml, "File Name")?,
        policy: event_data(xml, "PolicyName").unwrap_or_default(),
    })
}

/// The text of `<Data Name='name'>…</Data>` in an event's XML (either quote), entities undone.
fn event_data(xml: &str, name: &str) -> Option<String> {
    ['\'', '"'].iter().find_map(|q| {
        let open = format!("<Data Name={q}{name}{q}>");
        let rest = &xml[xml.find(&open)? + open.len()..];
        Some(xml_text(&rest[..rest.find("</Data>")?]))
    })
}

fn xml_text(text: &str) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(i) = rest.find('&') {
        out.push_str(&rest[..i]);
        let entity = rest[i + 1..].find(';').map(|e| &rest[i + 1..i + 1 + e]);
        let ch = entity.and_then(|e| match e {
            "lt" => Some('<'),
            "gt" => Some('>'),
            "amp" => Some('&'),
            "quot" => Some('"'),
            "apos" => Some('\''),
            _ => match e.strip_prefix("#x").or_else(|| e.strip_prefix("#X")) {
                Some(hex) => u32::from_str_radix(hex, 16).ok().and_then(char::from_u32),
                None => e.strip_prefix('#').and_then(|d| d.parse().ok()).and_then(char::from_u32),
            },
        });
        match (ch, entity) {
            (Some(c), Some(e)) => {
                out.push(c);
                rest = &rest[i + e.len() + 2..];
            }
            _ => {
                out.push('&');
                rest = &rest[i + 1..];
            }
        }
    }
    out.push_str(rest);
    out
}

/// An event's SystemTime ("2026-12-11T04:35:02.1234567Z", UTC) as a SystemTime.
pub fn utc_time(text: &str) -> Option<SystemTime> {
    let (date, clock) = text.strip_suffix('Z')?.split_once('T')?;
    let (hms, fraction) = clock.split_once('.').unwrap_or((clock, ""));
    let numbers = |s: &str, sep: char| -> Option<Vec<i64>> {
        s.split(sep).map(|n| n.parse().ok().filter(|_| n.bytes().all(|b| b.is_ascii_digit()))).collect()
    };
    let (date, hms) = (numbers(date, '-')?, numbers(hms, ':')?);
    let ([y, m, d], [h, mi, s]) = (<[i64; 3]>::try_from(date).ok()?, <[i64; 3]>::try_from(hms).ok()?);
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || h > 23 || mi > 59 || s > 60 {
        return None;
    }
    if !fraction.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let nanos: u32 = format!("{fraction:0<9}")[..9].parse().ok()?;
    let secs = u64::try_from(mailbox::days_from_civil(y, m, d) * 86400 + h * 3600 + mi * 60 + s).ok()?;
    Some(SystemTime::UNIX_EPOCH + Duration::new(secs, nanos))
}

/// `t` as the local "YYYY-MM-DD HH:MM", for messages.
fn shown_time(t: SystemTime) -> String {
    let secs = win::to_local(t).duration_since(SystemTime::UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0);
    let (y, m, d) = mailbox::civil(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}", s / 3600, s / 60 % 60)
}

// ---- registrations ---------------------------------------------------------------------------------------------------

/// What a client starts for one app.
#[derive(Debug, Clone, PartialEq)]
pub struct Entry {
    pub command: String,
    pub args: Vec<String>,
}

pub type Entries = Vec<(String, Entry)>;

fn entry(env: &Env, app: &str) -> Entry {
    let mut args = vec!["serve".to_string(), "--app".to_string(), app.to_string()];
    if let Some(m) = &env.mailbox {
        args.extend(["--mailbox".to_string(), show(m)]);
    }
    Entry { command: show(&env.installed_exe()), args }
}

fn entries(env: &Env) -> Entries {
    NAMES.iter().map(|n| (n.to_string(), entry(env, n))).collect()
}

fn args_of(server: &Value) -> Vec<String> {
    server.get("args").and_then(Value::as_array).map(|a| a.iter().map(plain).collect()).unwrap_or_default()
}

fn command_of(server: &Value) -> String {
    match server.get("command") {
        None | Some(Value::Null) | Some(Value::Bool(false)) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(other) => plain(other),
    }
}

/// A registration of the Python server this program replaced (0.2.0 and earlier).
fn is_old(server: &Value) -> bool {
    server.is_object() && args_of(server).iter().any(|a| a.ends_with(OLD_SERVER_SCRIPT))
}

/// A registration of this project's server, the exe or the Python one.
pub fn is_ours(server: &Value) -> bool {
    let command = command_of(server);
    let name = command.rsplit(['\\', '/']).next().unwrap_or_default();
    server.is_object() && (name.eq_ignore_ascii_case(EXE) || is_old(server))
}

// Codex: ~/.codex/config.toml

/// TOML_HEADER's key: `^\s*\[\[?\s*(.+?)\s*\]\]?\s*(?:#.*)?$`.
fn toml_header(line: &str) -> Option<String> {
    let s = line.trim_start().strip_prefix('[')?;
    let s = s.strip_prefix('[').unwrap_or(s).trim_start();
    for (i, c) in s.char_indices() {
        if c != ']' || i == 0 {
            continue;
        }
        let rest = &s[i + 1..];
        let rest = rest.strip_prefix(']').unwrap_or(rest).trim_start();
        if rest.is_empty() || rest.starts_with('#') {
            let group = &s[..i];
            let trimmed = group.trim_end();
            return Some(if trimmed.is_empty() { group } else { trimmed }.to_string());
        }
    }
    None
}

/// The parts of a header's key, quotes taken off (`re.findall(r'"[^"]*"|\'[^\']*\'|[^.]+', key)`).
fn toml_path(key: &str) -> Vec<String> {
    let chars: Vec<char> = key.chars().collect();
    let (mut parts, mut i) = (Vec::new(), 0);
    while i < chars.len() {
        let c = chars[i];
        let close = if c == '"' || c == '\'' { chars[i + 1..].iter().position(|x| *x == c) } else { None };
        let end = if let Some(j) = close {
            i + 1 + j + 1
        } else if c != '.' {
            i + chars[i..].iter().position(|x| *x == '.').unwrap_or(chars.len() - i)
        } else {
            i += 1;
            continue;
        };
        let part: String = chars[i..end].iter().collect();
        parts.push(part.trim().trim_matches('"').trim_matches('\'').to_string());
        i = end;
    }
    parts
}

fn toml_str(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c == '\u{7f}' => out.push_str(&format!("\\u{:04X}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn codex_expected(e: &Entry) -> Toml {
    Toml::Table(Table::from([
        ("command".to_string(), Toml::Str(e.command.clone())),
        ("args".to_string(), Toml::Array(e.args.iter().map(|a| Toml::Str(a.clone())).collect())),
        ("startup_timeout_sec".to_string(), Toml::Int(30)),
        ("tool_timeout_sec".to_string(), Toml::Int(TOOL_TIMEOUT_S)),
    ]))
}

/// `text` without the installer's block and without the tables of mcp_servers.<one of NAMES>, line by line (a line
/// inside a multi-line string can fool it: codex_text() checks the result).
pub fn toml_cut(text: &str) -> Step<String> {
    let rest = split_block(text)?.0;
    let mut out = String::new();
    let mut skip = false;
    for line in split_lines(&rest) {
        if let Some(key) = toml_header(bare(line)) {
            let path = toml_path(&key);
            skip = path.len() >= 2 && path[0] == "mcp_servers" && NAMES.contains(&path[1].as_str());
        }
        if !skip {
            out.push_str(line);
        }
    }
    Ok(out)
}

/// `text` (None: no file yet) with the given entries as the installer's block. Every other table named like an entry
/// is removed (replaced); with no entries only the block goes (uninstall). The result must parse to exactly the old
/// settings with those entries changed, or nothing is written.
pub fn codex_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    codex_text_with(text, entries, toml_cut)
}

fn codex_text_with(text: Option<&str>, entries: &Entries, cut: fn(&str) -> Step<String>) -> Step<String> {
    let text = text.unwrap_or("");
    let old = toml::parse(text).map_err(|e| Refused(format!("config.toml 解析不了（{e}），没有改动")))?;
    let (new, gone): (String, Vec<String>) = if entries.is_empty() {
        let (new, block) = split_block(text)?;
        let block = toml::parse(&block).map_err(|e| Refused(format!("config.toml 解析不了（{e}），没有改动")))?;
        let gone = match block.get("mcp_servers") {
            Some(Toml::Table(t)) => t.keys().cloned().collect(),
            _ => Vec::new(),
        };
        (new, gone)
    } else {
        let mut lines = Vec::new();
        for (name, e) in entries {
            lines.extend([
                format!("[mcp_servers.{name}]"),
                format!("command = {}", toml_str(&e.command)),
                format!("args = [{}]", e.args.iter().map(|a| toml_str(a)).collect::<Vec<_>>().join(", ")),
                "startup_timeout_sec = 30".to_string(),
                format!("tool_timeout_sec = {TOOL_TIMEOUT_S}"),
            ]);
        }
        (append_block(&cut(text)?, &lines), NAMES.iter().map(|n| n.to_string()).collect())
    };
    let parsed = toml::parse(&new).map_err(|e| Refused(format!("改完的 config.toml 解析不了（{e}），没有改动")))?;
    let unsafe_edit =
        "config.toml 的写法超出了安装脚本能安全修改的范围（例如用点号键写了 mcp_servers），没有改动；请手动登记";
    let mut expected = old;
    if let Some(Toml::Table(servers)) = expected.get_mut("mcp_servers") {
        for name in &gone {
            servers.remove(name);
        }
        if servers.is_empty() {
            expected.remove("mcp_servers");
        }
    }
    if !entries.is_empty() {
        let Toml::Table(servers) =
            expected.entry("mcp_servers".to_string()).or_insert_with(|| Toml::Table(Table::new()))
        else {
            return refused(unsafe_edit);
        };
        for (name, e) in entries {
            servers.insert(name.clone(), codex_expected(e));
        }
    }
    if parsed != expected {
        return refused(unsafe_edit);
    }
    Ok(new)
}

// Cursor (Grok Build): ~/.cursor/mcp.json

/// `text` with the given entries under mcpServers; with no entries, our own entries removed.
pub fn cursor_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    servers_json(text, entries, "mcp.json", true)
}

// Claude desktop: claude_desktop_config.json in one of the folders desktop_folders() lists

const DESKTOP_CONFIG: &str = "claude_desktop_config.json";

/// `text` with the given entries under mcpServers, as Anthropic documents them (command and args, no type); with no
/// entries, our own entries removed. Every other key stays.
pub fn desktop_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    servers_json(text, entries, DESKTOP_CONFIG, false)
}

/// Whether a claude.exe is the desktop app: the MSIX package's or the setup program's, not Claude Code's claude.exe
/// (which the desktop app also keeps, under Claude-Data\claude_<id>\claude-code).
pub fn is_desktop_exe(path: &str) -> bool {
    let path = path.to_lowercase().replace('/', "\\");
    path.ends_with("\\claude.exe") && (path.contains("\\windowsapps\\claude_") || path.contains("\\anthropicclaude\\"))
}

/// The folders, of those that exist, a Claude desktop app keeps its configuration in, in this order: the MSIX
/// app's %LOCALAPPDATA%\Claude-Data\claude_<id> (the one it reads, measured 2026-12-10), the package's
/// LocalCache\Roaming\Claude (where it kept it before), and %APPDATA%\Claude (the setup program's, as Anthropic
/// documents it).
fn desktop_folders(env: &Env) -> Vec<PathBuf> {
    let (local, roaming) = env.app_data();
    let starting = |folder: &Path, prefix: &str| -> Vec<PathBuf> {
        let mut found: Vec<PathBuf> = fs::read_dir(folder)
            .map(|entries| {
                entries
                    .filter_map(|e| e.ok())
                    .filter(|e| e.file_name().to_string_lossy().to_lowercase().starts_with(prefix))
                    .map(|e| e.path())
                    .filter(|p| p.is_dir())
                    .collect()
            })
            .unwrap_or_default();
        found.sort();
        found
    };
    let mut out = starting(&local.join("Claude-Data"), "claude_");
    out.extend(
        starting(&local.join("Packages"), "claude_")
            .into_iter()
            .map(|p| p.join("LocalCache").join("Roaming").join("Claude"))
            .filter(|p| p.is_dir()),
    );
    out.extend(Some(roaming.join("Claude")).filter(|p| p.is_dir()));
    out
}

fn modified(path: &Path) -> Option<SystemTime> {
    fs::metadata(path).and_then(|m| m.modified()).ok()
}

/// (the configuration the desktop app reads, the other ones there are): of the folders' files the one changed last
/// (the first in order of those changed last), with none yet the first folder's; None without a folder.
fn desktop_configs(env: &Env) -> Option<(PathBuf, Vec<PathBuf>)> {
    let folders = desktop_folders(env);
    let files: Vec<PathBuf> = folders.iter().map(|f| f.join(DESKTOP_CONFIG)).filter(|p| p.is_file()).collect();
    let chosen = files
        .iter()
        .rev()
        .max_by_key(|p| modified(p))
        .cloned()
        .or_else(|| Some(folders.first()?.join(DESKTOP_CONFIG)))?;
    let others = files.into_iter().filter(|p| *p != chosen).collect();
    Some((chosen, others))
}

const DESKTOP_RESTART: &str = "完全退出 Claude 桌面版（也退出任务栏通知区域里它的图标）再打开";

/// `text` with the given entries under mcpServers, `typed` with "type": "stdio"; with no entries, our own removed.
fn servers_json(text: Option<&str>, entries: &Entries, file: &str, typed: bool) -> Step<String> {
    let mut data: Value = match text.filter(|t| !t.trim().is_empty()) {
        Some(t) => serde_json::from_str(t)
            .map_err(|e| Refused(format!("{file} 不是标准 JSON（可能带注释：{e}），没有改动")))?,
        None => json!({}),
    };
    let shape = format!("{file} 的结构不是 {{\"mcpServers\": {{...}}}}，没有改动");
    let Some(object) = data.as_object_mut() else { return refused(shape) };
    let Some(servers) = object.entry("mcpServers").or_insert_with(|| json!({})).as_object_mut() else {
        return refused(shape);
    };
    if entries.is_empty() {
        let ours: Vec<&str> = NAMES.iter().copied().filter(|n| servers.get(*n).is_some_and(is_ours)).collect();
        if ours.is_empty() {
            return Ok(text.unwrap_or_default().to_string()); // nothing of ours: leave the file as it is
        }
        for name in ours {
            servers.shift_remove(name);
        }
    } else {
        for (name, e) in entries {
            let entry = if typed {
                json!({"type": "stdio", "command": e.command, "args": e.args})
            } else {
                json!({"command": e.command, "args": e.args})
            };
            servers.insert(name.clone(), entry);
        }
    }
    Ok(pretty(&data) + "\n")
}

// dsh: $DSH_HOME/profiles/<profile>/cordis.patch.yml, a YAML list of Cordis patch rows

/// YAML_SERVER's name: `^\s+serverName:\s*(['"]?)([A-Za-z0-9_-]+)\1\s*(?:#.*)?$`.
fn yaml_server(line: &str) -> Option<String> {
    let rest = line.trim_start();
    if rest.len() == line.len() {
        return None;
    }
    let rest = rest.strip_prefix("serverName:")?.trim_start();
    let quote = rest.chars().next().filter(|c| *c == '\'' || *c == '"');
    let rest = if quote.is_some() { &rest[1..] } else { rest };
    let name: String = rest.chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '_' || *c == '-').collect();
    if name.is_empty() {
        return None;
    }
    let mut rest = &rest[name.len()..];
    if let Some(q) = quote {
        rest = rest.strip_prefix(q)?;
    }
    let rest = rest.trim_start();
    (rest.is_empty() || rest.starts_with('#')).then_some(name)
}

fn yq(s: &str) -> String {
    format!("'{}'", s.replace('\'', "''"))
}

/// How many rows a top-level item holds: the items of `- insert:`, else one.
fn yaml_rows(lines: &[&str]) -> usize {
    let first = bare(lines[0]);
    let is_insert = first
        .strip_prefix('-')
        .map(|r| r.trim_start())
        .and_then(|r| r.strip_prefix("insert:"))
        .map(|r| r.trim_start())
        .is_some_and(|r| r.is_empty() || r.starts_with('#'));
    if !is_insert {
        return 1;
    }
    let nested: Vec<usize> = lines[1..]
        .iter()
        .filter_map(|line| {
            let indent = line.chars().take_while(|c| c.is_whitespace()).count();
            let rest: String = line.chars().skip(indent).collect();
            let mut after = rest.strip_prefix('-')?.chars();
            (indent > 0 && after.next().is_some_and(char::is_whitespace)).then_some(indent)
        })
        .collect();
    match nested.iter().min() {
        Some(least) => nested.iter().filter(|n| *n == least).count(),
        None => 0,
    }
}

/// `text` with the given entries as the installer's block. Every other top-level item that registers a server named
/// like an entry is removed with the comment lines right above it; an item that also registers something else is
/// refused (it cannot be cut safely). With no entries only the block goes (uninstall).
pub fn dsh_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    let kept = split_block(text.unwrap_or(""))?.0;
    let lines = split_lines(&kept);
    let new = if entries.is_empty() {
        lines.concat()
    } else {
        let starts: Vec<usize> = (0..lines.len()).filter(|i| lines[*i].starts_with('-')).collect();
        let mut remove = BTreeSet::new();
        for (k, &start) in starts.iter().enumerate() {
            let mut end = starts.get(k + 1).copied().unwrap_or(lines.len());
            while end > start + 1 && lines[end - 1].starts_with('#') {
                end -= 1; // comments above the next item are its own
            }
            let found: Vec<String> = lines[start..end].iter().filter_map(|l| yaml_server(bare(l))).collect();
            if !found.iter().any(|n| NAMES.contains(&n.as_str())) {
                continue;
            }
            if found.len() > 1 || yaml_rows(&lines[start..end]) > 1 {
                let ours: Vec<&str> = found.iter().map(String::as_str).filter(|n| NAMES.contains(n)).collect();
                return refused(format!(
                    "cordis.patch.yml 第 {} 行起的一段同时登记了别的东西，没法只删 {}；请手动删掉它再运行",
                    start + 1,
                    ours.join("/")
                ));
            }
            let mut lead = start;
            while lead > 0 && lines[lead - 1].starts_with('#') {
                lead -= 1;
            }
            remove.extend(lead..end);
        }
        let rest: String = lines.iter().enumerate().filter(|(i, _)| !remove.contains(i)).map(|(_, l)| *l).collect();
        let mut block = Vec::new();
        for (name, e) in entries {
            block.extend([
                "- insert:".to_string(),
                format!("    - id: mcp-{name}"),
                "      name: '@deepseek-ai/dsh-mcp-client'".to_string(),
                "      config:".to_string(),
                format!("        serverName: {name}"),
                "        transport: stdio".to_string(),
                format!("        command: {}", yq(&e.command)),
                format!("        args: [{}]", e.args.iter().map(|a| yq(a)).collect::<Vec<_>>().join(", ")),
                // dsh lists each tool by its description's first line and loads it when needed (plan item 14)
                "        toolLoading: on-demand".to_string(),
                format!("        toolCallTimeoutMs: {}", TOOL_TIMEOUT_S * 1000),
            ]);
        }
        append_block(&rest, &block)
    };
    let outside = split_block(&new)?.0;
    if !entries.is_empty()
        && split_lines(&outside).iter().filter_map(|l| yaml_server(no_end(l))).any(|n| NAMES.contains(&n.as_str()))
    {
        return refused("cordis.patch.yml 里还有同名的登记没删掉，没有改动");
    }
    Ok(new)
}

/// The quoted texts of a YAML flow list, `re.findall(r"'((?:[^']|'')*)'", text)`, with '' read as '.
fn yaml_quoted(text: &str) -> Vec<String> {
    let chars: Vec<char> = text.chars().collect();
    let (mut out, mut i) = (Vec::new(), 0);
    while i < chars.len() {
        if chars[i] != '\'' {
            i += 1;
            continue;
        }
        let (mut j, mut last_pair) = (i + 1, None);
        let close = loop {
            match (chars.get(j), chars.get(j + 1)) {
                (Some('\''), Some('\'')) => {
                    last_pair = Some(j);
                    j += 2;
                }
                (Some('\''), _) => break Some(j),
                (Some(_), _) => j += 1,
                (None, _) => break last_pair, // backtrack: the last '' ends it
            }
        };
        match close {
            Some(end) => {
                let inner: String = chars[i + 1..end].iter().collect();
                out.push(inner.replace("''", "'"));
                i = end + 1;
            }
            None => i += 1,
        }
    }
    out
}

/// {serverName: {"command", "args"}} as far as one-line values show them (enough for is_ours()).
fn dsh_servers(text: &str) -> Map<String, Value> {
    let mut servers = Map::new();
    let mut current: Option<String> = None;
    for line in split_lines(text) {
        let line = no_end(line);
        if line.starts_with('-') {
            current = None;
        }
        let indented = line.starts_with(char::is_whitespace);
        if let Some(name) = yaml_server(line) {
            servers.insert(name.clone(), json!({"command": null, "args": []}));
            current = Some(name);
        } else if let (Some(name), true) = (&current, indented) {
            let rest = line.trim_start();
            if let Some(raw) = rest.strip_prefix("command:") {
                let raw = raw.trim();
                let quoted = raw.chars().count() >= 2 && raw.starts_with('\'') && raw.ends_with('\'');
                let command =
                    if quoted { raw[1..raw.len() - 1].replace("''", "'") } else { raw.trim_matches('"').to_string() };
                servers[name]["command"] = json!(command);
            } else if let Some(raw) = rest.strip_prefix("args:") {
                let raw = raw.trim();
                if raw.starts_with('[') && raw.ends_with(']') && raw.len() >= 2 {
                    servers[name]["args"] = json!(yaml_quoted(&raw[1..raw.len() - 1]));
                }
            }
        }
    }
    servers
}

// ---- clients ---------------------------------------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Client {
    Claude,
    Desktop,
    Codex,
    Cursor,
    Dsh,
}

pub const CLIENTS: [Client; 5] = [Client::Claude, Client::Desktop, Client::Codex, Client::Cursor, Client::Dsh];

impl Client {
    pub fn key(self) -> &'static str {
        match self {
            Client::Claude => "claude",
            Client::Desktop => "claude-desktop",
            Client::Codex => "codex",
            Client::Cursor => "cursor",
            Client::Dsh => "dsh",
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Client::Claude => "Claude Code",
            Client::Desktop => "Claude 桌面版",
            Client::Codex => "Codex",
            Client::Cursor => "Cursor（Grok Build）",
            Client::Dsh => "dsh",
        }
    }

    fn folder(self, env: &Env) -> PathBuf {
        match self {
            Client::Codex => var("CODEX_HOME").map(PathBuf::from).unwrap_or_else(|| env.home.join(".codex")),
            Client::Dsh => var("DSH_HOME").map(PathBuf::from).unwrap_or_else(|| env.home.join(".dsh")),
            Client::Cursor => env.home.join(".cursor"),
            Client::Claude => var("CLAUDE_CONFIG_DIR").map(PathBuf::from).unwrap_or_else(|| env.home.clone()),
            Client::Desktop => env.app_data().0, // not used: desktop_folders() looks in several
        }
    }

    pub fn detect(self, env: &Env) -> bool {
        match self {
            Client::Claude => env.which("claude").is_some(),
            Client::Desktop => !desktop_folders(env).is_empty(),
            Client::Codex => self.folder(env).is_dir() || env.which("codex").is_some(),
            Client::Cursor => self.folder(env).is_dir() || env.which("cursor").is_some(),
            Client::Dsh => self.folder(env).is_dir(),
        }
    }

    /// The configuration files to change; with `create`, refuse when there is nowhere to register.
    fn paths(self, env: &Env, create: bool) -> Step<Vec<PathBuf>> {
        match self {
            Client::Codex => Ok(vec![self.folder(env).join("config.toml")]),
            Client::Cursor => Ok(vec![self.folder(env).join("mcp.json")]),
            Client::Claude => Ok(vec![self.folder(env).join(".claude.json")]),
            // install: the one it reads; uninstall: every one there is
            Client::Desktop => match desktop_configs(env) {
                Some((chosen, _)) if create => Ok(vec![chosen]),
                Some((chosen, others)) => Ok(Some(chosen).into_iter().chain(others).filter(|p| p.is_file()).collect()),
                None if create => refused("没找到 Claude 桌面版的配置文件夹：先打开一次 Claude 桌面版"),
                None => Ok(Vec::new()),
            },
            Client::Dsh => {
                let folder = self.folder(env);
                let mut profiles: Vec<String> = fs::read_dir(folder.join("profiles"))
                    .map(|entries| entries.filter_map(|e| e.ok()).map(|e| show(&e.path())).collect())
                    .unwrap_or_default();
                profiles.sort();
                let profiles: Vec<PathBuf> = profiles
                    .into_iter()
                    .map(PathBuf::from)
                    .filter(|d| d.join("cordis.yml").is_file() || d.join("cordis.patch.yml").is_file())
                    .collect();
                if create && profiles.is_empty() {
                    return refused(format!("{} 下没有 dsh 配置档（profiles\\<名字>\\cordis.yml）", show(&folder)));
                }
                Ok(profiles.into_iter().map(|d| d.join("cordis.patch.yml")).collect())
            }
        }
    }

    fn transform(self, text: Option<&str>, entries: &Entries) -> Step<String> {
        match self {
            Client::Codex => codex_text(text, entries),
            Client::Cursor => cursor_text(text, entries),
            Client::Desktop => desktop_text(text, entries),
            _ => dsh_text(text, entries),
        }
    }

    fn read_servers(self, text: &str) -> Map<String, Value> {
        let servers = match self {
            Client::Codex => match toml::parse(text).ok().and_then(|t| t.get("mcp_servers").cloned()) {
                Some(t @ Toml::Table(_)) => toml::to_json(&t),
                _ => Value::Null,
            },
            Client::Cursor | Client::Desktop => {
                serde_json::from_str::<Value>(text).ok().and_then(|d| d.get("mcpServers").cloned()).unwrap_or_default()
            }
            _ => return dsh_servers(text),
        };
        servers.as_object().cloned().unwrap_or_default()
    }

    /// The entries registered in `path`: none when it is missing or empty.
    fn servers_in(self, path: &Path) -> Step<Map<String, Value>> {
        let (text, _) = read_text(path)?;
        Ok(text.filter(|t| !t.is_empty()).map(|t| self.read_servers(&t)).unwrap_or_default())
    }

    /// Register the entries; returns notes for the user.
    fn install(self, env: &Env, entries: &Entries) -> Step<Vec<String>> {
        if self == Client::Claude {
            return claude_install(env, entries);
        }
        let mut entries = entries.clone();
        let mut notes = Vec::new();
        if self == Client::Cursor {
            // Cursor splits a command path at its spaces in some versions: give it the 8.3 form when there is one
            for (_, e) in entries.iter_mut() {
                if e.command.contains(' ') {
                    e.command = win::short_path(&e.command);
                }
            }
        }
        for path in self.paths(env, true)? {
            let (text, bom) = read_text(&path)?;
            let before = text.as_deref().filter(|t| !t.is_empty()).map(|t| self.read_servers(t)).unwrap_or_default();
            let new = self.transform(text.as_deref(), &entries)?;
            let backup = write_text(env, &path, text.as_deref(), &new, bom)?;
            let replaced: Vec<&str> = entries
                .iter()
                .map(|(n, _)| n.as_str())
                .filter(|n| before.get(*n).is_some_and(|s| !is_ours(s)))
                .collect();
            let mut note = show(&path);
            if !replaced.is_empty() {
                note += &format!("（替换了原来的 {}）", replaced.join(", "));
            }
            if let Some(b) = backup {
                note +=
                    &format!("，备份 {}", b.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default());
            }
            notes.push(note);
        }
        if self == Client::Cursor && entries.iter().any(|(_, e)| e.command.contains(' ')) {
            notes.push(
                "提醒：dbmcp.exe 的路径带空格，且没有 8.3 短路径；Cursor 若报找不到命令，请手动登记一个不带空格的路径"
                    .to_string(),
            );
        }
        if self == Client::Desktop && env.desktop_started().is_some() {
            notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会用上"));
        }
        Ok(notes)
    }

    fn uninstall(self, env: &Env) -> Step<Vec<String>> {
        if self == Client::Claude {
            return claude_uninstall(env);
        }
        let mut notes = Vec::new();
        for path in self.paths(env, false)? {
            let (Some(text), bom) = read_text(&path)? else { continue };
            let new = self.transform(Some(&text), &Vec::new())?;
            if new == text {
                continue;
            }
            if new.trim().is_empty() {
                fs::remove_file(&path)?; // nothing but our block was in it (the installer made the file)
            } else {
                write_text(env, &path, Some(&text), &new, bom)?;
            }
            notes.push(show(&path));
        }
        if self == Client::Desktop && !notes.is_empty() && env.desktop_started().is_some() {
            notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会去掉"));
        }
        Ok(notes)
    }

    /// [(configuration file, {name: its entry})], plus notes for the self-check.
    fn registered(self, env: &Env) -> Step<(Registered, Vec<String>)> {
        if self == Client::Claude {
            let data = claude_read(env)?;
            return Ok((vec![(claude_config(env), claude_servers(&data))], claude_shadows(&data)));
        }
        if self == Client::Desktop {
            let Some((chosen, others)) = desktop_configs(env) else { return Ok((Vec::new(), Vec::new())) };
            let servers = self.servers_in(&chosen)?;
            let mut notes: Vec<String> = others
                .iter()
                .map(|p| format!("另有一份 Claude 桌面版的配置 {}，比它读的那份旧，没有检查（桌面版不读它）", show(p)))
                .collect();
            if let (Some(started), Some(changed)) = (env.desktop_started(), modified(&chosen))
                && changed > started
            {
                notes.push(format!(
                    "Claude 桌面版是在 {} 改动之前打开的：{DESKTOP_RESTART}后才会用上现在的登记",
                    show(&chosen)
                ));
            }
            return Ok((vec![(chosen, servers)], notes));
        }
        let mut found = Vec::new();
        for path in self.paths(env, false)? {
            let servers = self.servers_in(&path)?;
            found.push((path, servers));
        }
        Ok((found, Vec::new()))
    }
}

/// [(configuration file, {name: its entry})].
type Registered = Vec<(PathBuf, Map<String, Value>)>;

// Claude Code keeps live state in .claude.json: registrations go through its own CLI (user scope).

fn claude_config(env: &Env) -> PathBuf {
    Client::Claude.folder(env).join(".claude.json")
}

fn claude_guard(env: &Env) -> Step<PathBuf> {
    if env.sandbox && var("CLAUDE_CONFIG_DIR").is_none() {
        return refused("测试模式（--home）下要同时设 CLAUDE_CONFIG_DIR，否则会写进真实的 Claude Code 配置");
    }
    env.which("claude").ok_or_else(|| Refused("没有找到 claude".to_string()))
}

fn claude_read(env: &Env) -> Step<Map<String, Value>> {
    for _ in 0..3 {
        // Claude Code may be rewriting it
        let (Some(text), _) = read_text(&claude_config(env))? else { return Ok(Map::new()) };
        match serde_json::from_str::<Value>(&text) {
            Ok(Value::Object(data)) => return Ok(data),
            Ok(_) => return Ok(Map::new()),
            Err(_) => std::thread::sleep(Duration::from_millis(500)),
        }
    }
    refused(format!("{} 解析不了", show(&claude_config(env))))
}

fn claude_servers(data: &Map<String, Value>) -> Map<String, Value> {
    data.get("mcpServers").and_then(Value::as_object).cloned().unwrap_or_default()
}

fn claude_shadows(data: &Map<String, Value>) -> Vec<String> {
    let mut out = Vec::new();
    for (path, project) in data.get("projects").and_then(Value::as_object).into_iter().flatten() {
        let servers = project.get("mcpServers").and_then(Value::as_object);
        for name in NAMES {
            if servers.is_some_and(|s| s.contains_key(name)) {
                out.push(format!(
                    "项目 {path} 的本地登记 {name} 会盖住这次的登记；不需要它时在该项目文件夹里运行 claude mcp remove {name} -s local"
                ));
            }
        }
    }
    out
}

fn claude_run(exe: &Path, args: &[&str]) -> Step<Ran> {
    let args: Vec<String> = args.iter().map(|a| a.to_string()).collect();
    Ok(run(exe, &args, &[], Duration::from_secs(120))?)
}

fn claude_install(env: &Env, entries: &Entries) -> Step<Vec<String>> {
    let exe = claude_guard(env)?;
    let mut notes = Vec::new();
    let before = claude_servers(&claude_read(env)?);
    for (name, e) in entries {
        if let Some(old) = before.get(name) {
            claude_run(&exe, &["mcp", "remove", name, "-s", "user"])?;
            if !is_ours(old) {
                notes.push(format!("替换了原来的 {name}"));
            }
        }
        let spec = json!({"type": "stdio", "command": e.command, "args": e.args}).to_string();
        let r = claude_run(&exe, &["mcp", "add-json", name, &spec, "-s", "user"])?;
        if r.code != Some(0) {
            return refused(format!("claude mcp add-json {name} 失败：{}", tail(&r, 600)));
        }
    }
    let data = claude_read(env)?;
    let after = claude_servers(&data);
    for (name, e) in entries {
        let got = after.get(name).cloned().unwrap_or(json!({}));
        if got.get("command").and_then(Value::as_str) != Some(e.command.as_str()) || args_of(&got) != e.args {
            return refused(format!(
                "登记后 {} 里的 {name} 和预期不符：{}",
                show(&claude_config(env)),
                got
            ));
        }
    }
    notes.extend(claude_shadows(&data));
    Ok(notes)
}

fn claude_uninstall(env: &Env) -> Step<Vec<String>> {
    let exe = claude_guard(env)?;
    let mut notes = Vec::new();
    let servers = claude_servers(&claude_read(env)?);
    for name in NAMES {
        if servers.get(name).is_some_and(is_ours) {
            let r = claude_run(&exe, &["mcp", "remove", name, "-s", "user"])?;
            if r.code != Some(0) {
                return refused(format!("claude mcp remove {name} 失败：{}", tail(&r, 600)));
            }
            notes.push(name.to_string());
        }
    }
    let left = claude_servers(&claude_read(env)?);
    if NAMES.iter().any(|n| left.get(*n).is_some_and(is_ours)) {
        return refused("移除后 Claude Code 里还有本项目的登记");
    }
    Ok(notes)
}

// ---- Blender ---------------------------------------------------------------------------------------------------------

/// (major, minor) from the version folder next to blender.exe, or None.
fn blender_version(exe: &Path) -> Option<(u32, u32)> {
    let folder = exe.parent()?;
    fs::read_dir(folder)
        .ok()?
        .filter_map(|e| e.ok())
        .filter(|e| e.path().is_dir())
        .filter_map(|e| {
            let name = e.file_name().into_string().ok()?;
            let (a, b) = name.split_once('.')?;
            let digits = |s: &str| !s.is_empty() && s.chars().all(|c| c.is_ascii_digit());
            (digits(a) && digits(b)).then(|| Some((a.parse().ok()?, b.parse().ok()?)))?
        })
        .max()
}

/// [(version, blender.exe)], one per version from 5.2 on: the ones given, else those under Program Files.
pub fn find_blenders(env: &Env, explicit: &[PathBuf]) -> Vec<((u32, u32), PathBuf)> {
    let exes: Vec<PathBuf> = if explicit.is_empty() {
        let root = env.program_files.join("Blender Foundation");
        let mut found: Vec<String> = fs::read_dir(&root)
            .map(|entries| {
                entries
                    .filter_map(|e| e.ok())
                    .filter(|e| !e.file_name().to_string_lossy().starts_with('.'))
                    .map(|e| e.path().join("blender.exe"))
                    .filter(|p| p.is_file())
                    .map(|p| show(&p))
                    .collect()
            })
            .unwrap_or_default();
        found.sort();
        found.into_iter().map(PathBuf::from).collect()
    } else {
        explicit.to_vec()
    };
    let mut found: BTreeMap<(u32, u32), PathBuf> = BTreeMap::new();
    for exe in exes {
        let Some(v) = blender_version(&exe).filter(|v| *v >= MIN_BLENDER) else { continue };
        let folder = exe.parent().and_then(Path::file_name).map(|n| n.to_string_lossy().into_owned());
        if !found.contains_key(&v) || folder.as_deref() == Some(&format!("Blender {}.{}", v.0, v.1)) {
            found.insert(v, exe);
        }
    }
    found.into_iter().collect()
}

fn label_of(v: (u32, u32)) -> String {
    format!("Blender {}.{}", v.0, v.1)
}

fn blender_state(env: &Env, version: (u32, u32), exe: &Path) -> Step<Value> {
    if let Some(file) = &env.blender_state {
        return serde_json::from_str(&fs::read_to_string(file)?).map_err(|e| Refused(e.to_string()));
    }
    let args = ["--background".to_string(), "--python-expr".to_string(), blender_state_expr()];
    let r = run(exe, &args, &env.blender_environ(version), Duration::from_secs(180))?;
    for line in r.stdout.lines() {
        if let Some(state) = line.strip_prefix("DBMCP-STATE ") {
            return serde_json::from_str(state).map_err(|e| Refused(e.to_string()));
        }
    }
    refused(format!("读不到 {} 的扩展状态：{}", show(exe), tail(&r, 600)))
}

/// While extensions ours replaced are enabled in a Blender (its state's `old`): what is wrong, and what to do.
fn old_extensions(state: &Value) -> Option<(String, String)> {
    let ids = state["old"].as_array()?;
    let names: Vec<&str> =
        OLD_EXTENSIONS.iter().filter(|(id, _)| ids.iter().any(|i| i == id)).map(|(_, name)| *name).collect();
    let names = Some(names.join("、")).filter(|n| !n.is_empty())?;
    Some((
        format!("旧扩展 {names} 还启用着，Ropeway 扩展在它停用前不工作"),
        format!("在 Blender 的 编辑 > 偏好设置 > 扩展 里卸载 {names}，再重启 Blender"),
    ))
}

fn blender_guard(env: &Env) -> Step<()> {
    if env.sandbox && var("BLENDER_USER_RESOURCES").is_none() {
        return refused("测试模式（--home）下要同时设 BLENDER_USER_RESOURCES，否则会装进真实的 Blender 配置");
    }
    if env.processes().contains("blender.exe") {
        return Err(Skipped("Blender 正开着（它退出时会写回偏好设置）：关掉所有 Blender 后再运行一次".to_string()));
    }
    Ok(())
}

/// `blender --background --command extension <args>` in that Blender's environment.
fn blender_extension(env: &Env, version: (u32, u32), exe: &Path, args: &[&str]) -> Step<Ran> {
    let args: Vec<String> =
        ["--background", "--command", "extension"].iter().chain(args).map(|a| a.to_string()).collect();
    Ok(run(exe, &args, &env.blender_environ(version), Duration::from_secs(300))?)
}

fn install_blender(env: &Env, package: &Path, blenders: &[((u32, u32), PathBuf)]) -> Step<Vec<String>> {
    blender_guard(env)?;
    let mut zips: Vec<String> = fs::read_dir(package.join("blender"))
        .map(|entries| {
            entries
                .filter_map(|e| e.ok())
                .map(|e| e.file_name().to_string_lossy().into_owned())
                .filter(|n| n.starts_with(&format!("{EXT_ID}-")) && n.to_lowercase().ends_with(".zip"))
                .collect()
        })
        .unwrap_or_default();
    zips.sort();
    let Some(zip) = zips.last() else { return refused(format!("发布包里没有 blender\\{EXT_ID}-*.zip")) };
    let zip = package.join("blender").join(zip);
    if blenders.is_empty() {
        return Err(Skipped(
            "没有找到 Blender 5.2 或更新的版本；装好 Blender 后再运行一次（或用 --blender 指定）".to_string(),
        ));
    }
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        let r = blender_extension(env, *v, exe, &["install-file", "-r", "user_default", "-e", &show(&zip)])?;
        let state = blender_state(env, *v, exe)?; // install-file can end with 0 after a failure: look for ourselves
        if !(truthy(&state["installed"]) && truthy(&state["enabled"])) {
            return refused(format!("{} 没装上扩展（{}）：{}", label_of(*v), state, tail(&r, 600)));
        }
        notes.push(format!("{}：已安装并启用（{}）", label_of(*v), plain(&state["folder"])));
        if let Some((what, next)) = old_extensions(&state) {
            notes.push(format!("{}：{what}：{next}", label_of(*v)));
        }
    }
    Ok(notes)
}

fn uninstall_blender(env: &Env, blenders: &[((u32, u32), PathBuf)]) -> Step<Vec<String>> {
    blender_guard(env)?;
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        if !truthy(&blender_state(env, *v, exe)?["installed"]) {
            continue;
        }
        let r = blender_extension(env, *v, exe, &["remove", &format!("user_default.{EXT_ID}")])?;
        if truthy(&blender_state(env, *v, exe)?["installed"]) {
            return refused(format!("{} 的扩展没删掉：{}", label_of(*v), tail(&r, 600)));
        }
        notes.push(label_of(*v));
    }
    if !notes.is_empty() {
        notes.push("Ferry 用的也是这个扩展：还要用它时，重新运行它的 install.cmd".to_string());
    }
    Ok(notes)
}

// ---- Daz Studio ------------------------------------------------------------------------------------------------------

fn registry_daz_dir() -> Option<String> {
    win::registry_values(false, r"Software\DAZ\Studio6").into_iter().find_map(|(name, value)| match value {
        win::RegValue::Text(t) if name == "InstallPath-64" => Some(normpath(&t)),
        _ => None,
    })
}

pub fn daz_plugins(env: &Env, daz_dir: Option<&str>) -> Step<PathBuf> {
    if let Some(p) = &env.daz_plugins {
        return Ok(p.clone());
    }
    if env.sandbox {
        return refused("测试模式（--home）下要同时给 --daz-plugins，否则会装进真实的 DAZ Studio");
    }
    let root = daz_dir
        .map(str::to_string)
        .or_else(registry_daz_dir)
        .map(PathBuf::from)
        .unwrap_or_else(|| env.program_files.join("DAZ 3D").join("DAZStudio6"));
    if !root.join("DAZStudio.exe").is_file() {
        return Err(Skipped(format!("没有找到 DAZ Studio 6（{}）；装在别处时用 --daz-dir 指定", show(&root))));
    }
    Ok(root.join("plugins"))
}

fn daz_guard(env: &Env) -> Step<()> {
    if env.processes().contains("dazstudio.exe") {
        return Err(Skipped(
            "DAZ Studio 正开着（它锁住了插件文件夹里的 DLL）：关掉所有 DAZ Studio 后再运行一次".to_string(),
        ));
    }
    Ok(())
}

/// What to say about the old plugins in `plugins`, when there is one, and what to do.
fn old_plugins(plugins: &Path) -> Option<(String, &'static str)> {
    let there: Vec<&str> = OLD_DLLS.into_iter().filter(|name| plugins.join(name).is_file()).collect();
    (!there.is_empty()).then(|| {
        (
            format!("{} 里还有旧插件 {}，不能和 {DLL} 同时装着", show(plugins), there.join("、")),
            "用当初装它的那个发布包的 uninstall.cmd 卸掉旧插件，再运行这个发布包的 install.cmd",
        )
    })
}

type Elevate<'a> = &'a dyn Fn(&str) -> Result<Option<u32>, u32>;

/// What `done` says, unless Windows refused it: then the same through `cmd.exe <parameters>` with administrator
/// rights, refused with `declined` when the user says no at the UAC prompt (Windows' refusal to ask told as such).
fn as_admin(done: io::Result<()>, elevate: Elevate, parameters: &str, declined: &str) -> Step<()> {
    let Err(e) = done else { return Ok(()) };
    if e.kind() != io::ErrorKind::PermissionDenied {
        return Err(e.into());
    }
    let asked = elevate(parameters).map_err(|code| {
        Refused(format!(
            "没能弹出 UAC 请求管理员权限（Windows 错误 {code}：{}）；在资源管理器里双击发布包的 install.cmd 再试",
            win::error_text(code)
        ))
    })?;
    if asked.is_none() {
        return refused(declined);
    }
    Ok(())
}

fn install_daz(env: &Env, package: &Path, plugins: &Path) -> Step<Vec<String>> {
    install_daz_with(env, package, plugins, &|s, d| fs::copy(s, d).map(|_| ()), &|p| env.elevate(p))
}

pub fn install_daz_with(
    env: &Env,
    package: &Path,
    plugins: &Path,
    copy: &dyn Fn(&Path, &Path) -> io::Result<()>,
    elevate: Elevate,
) -> Step<Vec<String>> {
    let src = package.join("daz").join(DLL);
    if !src.is_file() {
        return refused(format!("发布包里没有 daz\\{DLL}"));
    }
    if let Some((what, next)) = old_plugins(plugins) {
        return refused(format!("{what}：{next}"));
    }
    let dst = plugins.join(DLL);
    if dst.is_file() && same_bytes(&dst, &src) {
        return Ok(vec![format!("{} 已是这个版本", show(&dst))]);
    }
    daz_guard(env)?;
    let parameters = format!("/c copy /y \"{}\" \"{}\"", show(&src), show(&dst));
    as_admin(copy(&src, &dst), elevate, &parameters, "没有得到管理员权限（UAC 被拒绝），插件没有装上")?;
    if !dst.is_file() || !same_bytes(&dst, &src) {
        return refused(format!("插件没有复制到 {}", show(&dst)));
    }
    Ok(vec![format!("{}（DAZ Studio 下次启动时加载）", show(&dst))])
}

fn uninstall_daz(env: &Env, plugins: &Path) -> Step<Vec<String>> {
    uninstall_daz_with(env, plugins, &|p| fs::remove_file(p), &|p| env.elevate(p))
}

pub fn uninstall_daz_with(
    env: &Env,
    plugins: &Path,
    remove: &dyn Fn(&Path) -> io::Result<()>,
    elevate: Elevate,
) -> Step<Vec<String>> {
    let dst = plugins.join(DLL);
    let old = old_plugins(plugins).map(|(what, _)| format!("{what}；它要用当初装它的那个发布包的 uninstall.cmd 卸掉"));
    if !dst.is_file() {
        return Ok(old.into_iter().collect());
    }
    daz_guard(env)?;
    let parameters = format!("/c del /f /q \"{}\"", show(&dst));
    as_admin(remove(&dst), elevate, &parameters, "没有得到管理员权限（UAC 被拒绝），插件没有删掉")?;
    if dst.is_file() {
        return refused(format!("{} 没有删掉", show(&dst)));
    }
    let shared = "Ferry 用的也是这个插件：还要用它时，重新运行它的 install.cmd".to_string();
    Ok([show(&dst), shared].into_iter().chain(old).collect())
}

// ---- the server and the record ---------------------------------------------------------------------------------------

/// A free name `<prefix>-<time>-<pid>-<n>.exe` in `folder` for a file moved aside while a program still runs it.
fn aside(folder: &Path, prefix: &str) -> PathBuf {
    let (y, m, d, h, mi, s) = win::local_time();
    let stamp = format!("{y:04}{m:02}{d:02}{h:02}{mi:02}{s:02}");
    (0..)
        .map(|n| folder.join(format!("{prefix}-{stamp}-{}-{n}.exe", std::process::id())))
        .find(|p| !p.exists())
        .expect("a free name")
}

/// Copy this program into the server folder. A dbmcp.exe that an AI client is still running cannot be replaced or
/// deleted, only renamed: it is moved aside and removed by a later install. Whatever else is in the folder (the
/// Python server of 0.2.0) goes.
fn install_server(env: &Env) -> Step<Vec<String>> {
    let folder = env.server_dir();
    let dst = env.installed_exe();
    fs::create_dir_all(&folder)?;
    let mut notes = vec![show(&dst)];
    if !(dst.is_file() && same_bytes(&dst, &env.exe)) {
        if dst.exists() && fs::remove_file(&dst).is_err() {
            let moved = aside(&folder, "dbmcp-old");
            fs::rename(&dst, &moved)?;
            notes.push(format!(
                "旧的 dbmcp.exe 还有 AI 客户端在用，改名为 {}；重开客户端后再安装时删掉",
                moved.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
            ));
        }
        fs::copy(&env.exe, &dst)?;
    }
    for item in fs::read_dir(&folder)?.filter_map(|e| e.ok()) {
        let path = item.path();
        if path == dst {
            continue;
        }
        let gone = if path.is_dir() { fs::remove_dir_all(&path) } else { fs::remove_file(&path) };
        let in_use_aside = item.file_name().to_string_lossy().starts_with("dbmcp-old-");
        if let Err(e) = gone
            && !in_use_aside
        {
            return Err(e.into());
        }
    }
    if !same_bytes(&dst, &env.exe) {
        return refused(format!("服务器没有复制到 {}", show(&dst)));
    }
    Ok(notes)
}

fn record_path(env: &Env) -> PathBuf {
    env.data().join("install.json")
}

fn read_record(env: &Env) -> Map<String, Value> {
    fs::read_to_string(record_path(env))
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default()
}

/// The texts in the record's list key (clients, lenders).
fn listed<'a>(record: &'a Map<String, Value>, key: &str) -> impl Iterator<Item = String> + 'a {
    record.get(key).and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).map(String::from)
}

/// The version an installed dbmcp.exe says it is (`dbmcp --version`), or what went wrong running it.
fn server_version(exe: &Path) -> Result<String, String> {
    match run(exe, &["--version".to_string()], &[], Duration::from_secs(60)) {
        Ok(r) if r.code == Some(0) => match r.stdout.trim().strip_prefix("dbmcp ") {
            Some(v) if !v.is_empty() => Ok(v.to_string()),
            _ => Err(tail(&r, 300)),
        },
        Ok(r) => Err(tail(&r, 300)),
        Err(e) => Err(e.to_string()),
    }
}

// ---- the commands ----------------------------------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Ok,
    Skip,
    Fail,
    Info,
    Note,
}

#[derive(Default)]
struct Report {
    lines: Vec<(Kind, String)>,
}

impl Report {
    fn add(&mut self, kind: Kind, title: impl Into<String>, notes: &[String]) {
        let title = title.into();
        let mark = match kind {
            Kind::Ok => "✓",
            Kind::Skip => "–",
            Kind::Fail => "✗",
            Kind::Info => " ",
            Kind::Note => "!",
        };
        let mut out = io::stdout().lock();
        let _ = writeln!(out, "{mark} {title}");
        for note in notes {
            let _ = writeln!(out, "    {note}");
        }
        let _ = out.flush();
        self.lines.push((kind, title));
    }

    fn step(&mut self, title: &str, result: Step<Vec<String>>) -> bool {
        match result {
            Ok(notes) => {
                self.add(Kind::Ok, title, &notes);
                true
            }
            Err(Skipped(m)) => {
                self.add(Kind::Skip, format!("{title}：跳过。{m}"), &[]);
                false
            }
            Err(Refused(m)) => {
                self.add(Kind::Fail, format!("{title}：没有完成。{m}"), &[]);
                false
            }
        }
    }

    fn fail(&mut self, title: impl Into<String>, fix: impl Into<String>) {
        self.add(Kind::Fail, title, &[format!("修法：{}", fix.into())]);
    }

    fn count(&self, kind: Kind) -> usize {
        self.lines.iter().filter(|(k, _)| *k == kind).count()
    }
}

/// The command line of install, uninstall and status.
#[derive(Default)]
pub struct Args {
    pub action: String,
    pub skip: BTreeSet<String>,
    pub clients: Option<BTreeSet<String>>,
    pub blender: Vec<PathBuf>,
    pub daz_dir: Option<String>,
    pub package: Option<String>,
    pub yes: bool,
}

fn chosen_clients(args: &Args) -> Vec<Client> {
    CLIENTS.into_iter().filter(|c| args.clients.as_ref().is_none_or(|w| w.contains(c.key()))).collect()
}

fn say(line: &str) {
    let mut out = io::stdout().lock();
    let _ = writeln!(out, "{line}");
    let _ = out.flush();
}

fn install(env: &Env, args: &Args, package: &Path) -> u8 {
    let skip = &args.skip;
    let clients: Vec<Client> = if skip.contains("clients") { Vec::new() } else { chosen_clients(args) };
    let blenders = if skip.contains("blender") { Vec::new() } else { find_blenders(env, &args.blender) };
    say(&format!("DazBlenderMCP {VERSION} 安装"));
    say(&format!("  服务器装到 {}", show(&env.installed_exe())));
    if !skip.contains("clients") {
        // skipped: said in the step list, not as "none found"
        let found: Vec<&str> = clients.iter().filter(|c| c.detect(env)).map(|c| c.label()).collect();
        say(&format!(
            "  登记到：{}",
            if found.is_empty() { "（没检测到客户端）".to_string() } else { found.join("、") }
        ));
    }
    if !skip.contains("blender") {
        let found: Vec<String> = blenders.iter().map(|(v, _)| format!("{}.{}", v.0, v.1)).collect();
        say(&format!(
            "  Blender 扩展装到：{}",
            if found.is_empty() { "（没找到 Blender 5.2+）".to_string() } else { found.join("、") }
        ));
    }
    if !skip.contains("daz") {
        say("  DAZ Studio 插件：复制进 DAZ 的 plugins 文件夹（需要时会弹出 UAC）");
    }
    if !args.yes && win::stdin_is_console() {
        print!("继续吗？[Y/n] ");
        let _ = io::stdout().flush();
        let mut answer = String::new();
        let answer = match io::stdin().lock().read_line(&mut answer) {
            Ok(n) if n > 0 => answer,
            _ => "n".to_string(),
        };
        if !["", "y", "yes", "是"].contains(&answer.trim().to_lowercase().as_str()) {
            say("没有做任何改动。");
            return 1;
        }
    }
    let mut report = Report::default();
    if !report.step("服务器", install_server(env)) {
        return 1;
    }
    let entries = entries(env);
    let mut done = Vec::new();
    for client in clients {
        if !client.detect(env) {
            report.add(Kind::Info, format!("{}：没检测到，跳过", client.label()), &[]);
        } else if report.step(&format!("登记到 {}", client.label()), client.install(env, &entries)) {
            done.push(client.key().to_string());
        }
    }
    if !skip.contains("blender") {
        report.step("Blender 扩展", install_blender(env, package, &blenders));
    }
    if !skip.contains("daz") {
        let result = daz_plugins(env, args.daz_dir.as_deref()).and_then(|p| install_daz(env, package, &p));
        report.step("DAZ Studio 插件", result);
    }
    let mut record = read_record(env);
    let clients_done: BTreeSet<String> = listed(&record, "clients").chain(done).collect();
    let blenders_done: BTreeSet<String> =
        listed(&record, "blenders").chain(blenders.iter().map(|(_, e)| show(e))).collect();
    let (y, m, d, h, mi, s) = win::local_time();
    record.remove("python"); // the Python server's (0.2.0)
    record.insert("version".to_string(), json!(VERSION));
    record.insert("exe".to_string(), json!(show(&env.installed_exe())));
    record.insert("installed".to_string(), json!(format!("{y:04}-{m:02}-{d:02} {h:02}:{mi:02}:{s:02}")));
    record.insert("clients".to_string(), json!(clients_done));
    record.insert("blenders".to_string(), json!(blenders_done));
    if let Err(e) = fs::write(record_path(env), pretty(&Value::Object(record))) {
        report.add(Kind::Fail, format!("安装记录：没有写好。{e}"), &[]);
    }
    finish(&report, "安装")
}

fn uninstall(env: &Env, args: &Args) -> u8 {
    let record = read_record(env);
    let mut report = Report::default();
    if !args.skip.contains("clients") {
        for client in chosen_clients(args) {
            if client.detect(env) {
                report.step(&format!("从 {} 移除登记", client.label()), client.uninstall(env));
            }
        }
    }
    if !args.skip.contains("blender") {
        let from_record: Vec<PathBuf> = listed(&record, "blenders").map(PathBuf::from).collect();
        let explicit = if args.blender.is_empty() { from_record } else { args.blender.clone() };
        report.step("Blender 扩展", uninstall_blender(env, &find_blenders(env, &explicit)));
    }
    if !args.skip.contains("daz") {
        let result = daz_plugins(env, args.daz_dir.as_deref()).and_then(|p| uninstall_daz(env, &p));
        report.step("DAZ Studio 插件", result);
    }
    if report.count(Kind::Fail) == 0 && report.count(Kind::Skip) == 0 {
        report.step("本机文件", remove_data(env));
    } else {
        report.add(
            Kind::Info,
            format!("{} 先留着：上面有没做完的步骤，处理后再运行一次 uninstall.cmd", show(&env.data())),
            &[],
        );
    }
    finish(&report, "卸载")
}

/// Remove ~/.dazblendermcp. A dbmcp.exe still running (an AI client open, or this very program) cannot be deleted:
/// it is moved to the temporary folder first.
fn remove_data(env: &Env) -> Step<Vec<String>> {
    let data = env.data();
    if !data.is_dir() {
        return Ok(vec![show(&data)]);
    }
    let mut notes = vec![show(&data)];
    if fs::remove_dir_all(&data).is_err() {
        let server = env.server_dir();
        for item in fs::read_dir(&server).into_iter().flatten().filter_map(|e| e.ok()) {
            let path = item.path();
            if path.extension().is_some_and(|e| e.eq_ignore_ascii_case("exe")) && fs::remove_file(&path).is_err() {
                let moved = aside(&std::env::temp_dir(), "dbmcp-removed");
                if fs::rename(&path, &moved).is_ok() {
                    notes.push(format!(
                        "{} 还在运行，移到了 {}；关掉用它的 AI 客户端后可以删掉",
                        show(&path),
                        show(&moved)
                    ));
                }
            }
        }
        if let Err(e) = fs::remove_dir_all(&data) {
            return refused(format!(
                "{} 没删完（{e}）：关掉正在用 DazBlenderMCP 的 AI 客户端后再运行一次 uninstall.cmd",
                show(&data)
            ));
        }
    }
    Ok(notes)
}

// ---- the self-check (plan item 26) -----------------------------------------------------------------------------------

/// (what is wrong, how to fix it) with one client's entry `name`, or None when it starts the installed server.
fn registration_problem(env: &Env, server: Option<&Value>, name: &str) -> Option<(String, String)> {
    let Some(server) = server.filter(|s| s.is_object()) else {
        return Some(("没有登记".to_string(), "运行 install.cmd".to_string()));
    };
    let command = command_of(server);
    if !is_ours(server) {
        let shown: String = command.chars().take(200).collect();
        return Some((format!("登记的是别的程序（{shown}）"), "运行 install.cmd，会换成本项目的".to_string()));
    }
    if is_old(server) {
        return Some(("登记的是旧版（Python）的服务器".to_string(), "运行 install.cmd，会换成 dbmcp.exe".to_string()));
    }
    if !Path::new(&command).is_file() {
        return Some((format!("登记的服务器不存在：{command}"), "运行 install.cmd".to_string()));
    }
    let installed = env.installed_exe();
    if !same_file(Path::new(&command), &installed) {
        return Some((
            format!("登记的是另一份服务器：{command}"),
            format!("运行 install.cmd，改成装着的这份（{}）", show(&installed)),
        ));
    }
    let args = args_of(server);
    let want = entry(env, name).args;
    if args.len() != want.len() || args.iter().zip(&want).any(|(a, w)| a != w && !same_path(a, w)) {
        let shown: String = args.join(" ").chars().take(300).collect();
        return Some((format!("参数不对：{shown}"), "运行 install.cmd".to_string()));
    }
    None
}

fn check_server(env: &Env, report: &mut Report) -> Option<String> {
    let dst = env.installed_exe();
    let folder = env.server_dir();
    if !dst.is_file() {
        if folder.join(OLD_SERVER_SCRIPT).is_file() {
            report.fail(
                format!("服务器：装的是旧版（Python）（{}）", show(&folder)),
                "运行 install.cmd，会换成 dbmcp.exe",
            );
        } else {
            report.fail(format!("服务器：没有安装（{}）", show(&folder)), "运行 install.cmd");
        }
        return None;
    }
    let version = match server_version(&dst) {
        Ok(v) => v,
        Err(why) => {
            report.fail(
                format!("服务器：{} 运行不了（{why}）", show(&dst)),
                "运行 install.cmd；仍不行时看杀毒软件或智能应用控制有没有拦下它",
            );
            return None;
        }
    };
    if same_file(&env.exe, &dst) {
        report.add(Kind::Ok, format!("服务器 {version}（{}）", show(&dst)), &[]);
    } else if same_bytes(&env.exe, &dst) {
        report.add(Kind::Ok, format!("服务器 {version}：与发布包里的相同（{}）", show(&dst)), &[]);
    } else {
        report.fail(
            format!("服务器 {version}：和这个发布包（{VERSION}）里的不同（{}）", show(&dst)),
            "运行这个发布包的 install.cmd",
        );
    }
    Some(version)
}

fn check_client(env: &Env, report: &mut Report, client: Client) {
    if !client.detect(env) {
        report.add(Kind::Skip, format!("{}：没检测到，跳过", client.label()), &[]);
        return;
    }
    let (found, notes) = match client.registered(env) {
        Ok(x) => x,
        Err(Refused(e) | Skipped(e)) => {
            report.fail(format!("{}：{e}", client.label()), "改好这个文件后运行 install.cmd");
            return;
        }
    };
    if found.is_empty() {
        report.fail(format!("{}：没有配置文件，没有登记", client.label()), "运行 install.cmd");
    }
    for (path, servers) in &found {
        let where_ = if found.len() > 1 {
            format!("{}（{}）", client.label(), show(path))
        } else {
            client.label().to_string()
        };
        let problems: Vec<(&str, Option<(String, String)>)> =
            NAMES.iter().map(|n| (*n, registration_problem(env, servers.get(*n), n))).collect();
        for (name, problem) in &problems {
            if let Some((what, fix)) = problem {
                report.fail(format!("{where_}：{name} {what}"), fix.clone());
            }
        }
        if problems.iter().all(|(_, p)| p.is_none()) {
            let tail = if found.len() > 1 { String::new() } else { format!("（{}）", show(path)) };
            report.add(Kind::Ok, format!("{where_}：daz 和 blender 已登记{tail}"), &[]);
        }
    }
    for note in notes {
        report.add(Kind::Note, note, &[]);
    }
}

/// Ferry's (DazBlenderBridge's) scripts in Daz Studio: needed by the link tools only. Its end in Blender is part of the
/// extension.
fn check_ferry(report: &mut Report, where_: &str, version: Option<&str>, fix: &str) {
    match version {
        None => report.add(
            Kind::Skip,
            format!("{where_}：没有 Ferry（DazBlenderBridge）。DAZ 和 Blender 之间互传（send_to_blender 等）要它，不互传就不用装"),
            &[],
        ),
        Some(v) if version_tuple(v) < FERRY_LEAST.to_vec() => {
            report.fail(format!("{where_}：Ferry {v} 太旧，互传要 0.2.0 起"), fix)
        }
        Some(v) if version_tuple(v) < FERRY_UPDATES.to_vec() => report.add(
            Kind::Note,
            format!("{where_}：Ferry {v}。互传能用；只送姿势或滑杆（update）要 0.3.0 起"),
            &[],
        ),
        Some(v) => report.add(Kind::Ok, format!("{where_}：Ferry {v}"), &[]),
    }
}

fn check_blender(env: &Env, report: &mut Report, blenders: &[((u32, u32), PathBuf)], version: Option<&str>) {
    for (v, exe) in blenders {
        let label = label_of(*v);
        let s = match blender_state(env, *v, exe) {
            Ok(s) => s,
            Err(Refused(e) | Skipped(e)) => {
                report.fail(format!("{label}：{e}"), "确认这个 Blender 能正常打开，再运行一次");
                continue;
            }
        };
        let ext = plain(&s["version"]);
        if !truthy(&s["installed"]) {
            report.fail(format!("{label}：没装扩展"), "运行 install.cmd（装了新版本的 Blender 后要再运行一次）");
        } else if !truthy(&s["enabled"]) {
            report.fail(
                format!("{label}：扩展装了但没启用"),
                "在 Blender 的 编辑 > 偏好设置 > 扩展 里启用 Ropeway，或运行 install.cmd",
            );
        } else if let Some((what, next)) = old_extensions(&s) {
            report.fail(format!("{label}：{what}"), next);
        } else if let Some(server) = version.filter(|sv| s["version"].as_str() != Some(*sv)) {
            report.fail(format!("{label}：扩展是 {ext}，服务器是 {server}"), "关掉 Blender 后运行 install.cmd");
        } else {
            report.add(Kind::Ok, format!("{label}：扩展 {ext} 已安装并启用"), &[]);
        }
        // plan item 42: the extension's compiled module is a DLL that Code Integrity may block
        let module = Path::new(s["folder"].as_str().unwrap_or_default()).join(EXT_ID).join("dbb_format.pyd");
        if truthy(&s["installed"]) && module.is_file() {
            let what = format!("{label}：扩展的编译模块 dbb_format.pyd");
            let lost = "这个 Blender 不会监听，Blender 这边的工具都用不了";
            check_blocked(env, report, &module, &Loaded { label: &what, host: "Blender", lost });
        }
    }
}

/// (version, file) of Ferry's Daz scripts in the first content directory that has them.
fn ferry_in_daz(env: &Env) -> Option<(String, PathBuf)> {
    for folder in env.daz_content_dirs() {
        let path = folder.join(FERRY_SCRIPT);
        let Ok(bytes) = fs::read(&path) else { continue };
        let text = String::from_utf8_lossy(&bytes);
        let version = text.match_indices("PLUGIN_VERSION").find_map(|(i, _)| {
            let rest = text[i + "PLUGIN_VERSION".len()..].trim_start().strip_prefix('=')?.trim_start();
            let rest = rest.strip_prefix('"')?;
            let end = rest.find('"').filter(|e| *e > 0)?;
            Some(rest[..end].to_string())
        });
        return Some((version.unwrap_or_else(|| "?".to_string()), path));
    }
    None
}

fn check_daz(env: &Env, report: &mut Report, package: Option<&Path>, daz_dir: Option<&str>) {
    let plugins = match daz_plugins(env, daz_dir) {
        Ok(p) => p,
        Err(Refused(e) | Skipped(e)) => {
            report.add(Kind::Skip, format!("DAZ Studio：{e}"), &[]);
            return;
        }
    };
    let dst = plugins.join(DLL);
    let old = old_plugins(&plugins);
    let src = package.map(|p| p.join("daz").join(DLL)).filter(|s| s.is_file());
    if let Some((what, next)) = old {
        report.fail(format!("DAZ Studio 插件：{what}"), format!("关掉 DAZ Studio，{next}"));
    } else if !dst.is_file() {
        report.fail(format!("DAZ Studio 插件：没有安装（{}）", show(&dst)), "关掉 DAZ Studio 后运行 install.cmd");
    } else if src.as_ref().is_some_and(|s| !same_bytes(s, &dst)) {
        report.fail(
            format!("DAZ Studio 插件：和这个发布包里的不同（{}）", show(&dst)),
            "关掉 DAZ Studio 后运行这个发布包的 install.cmd",
        );
    } else {
        let same = if src.is_some() { "，与发布包里的相同" } else { "" };
        report.add(Kind::Ok, format!("DAZ Studio 插件：已安装（{}）{same}", show(&dst)), &[]);
    }
    if dst.is_file() {
        check_blocked(env, report, &dst, &Loaded { label: "DAZ Studio 插件", host: "DAZ Studio", lost: "DAZ 这边的工具都用不了" });
    }
    let found = ferry_in_daz(env);
    let where_ = match &found {
        Some((_, path)) => format!("DAZ Studio（{}）", show(path)),
        None => "DAZ Studio".to_string(),
    };
    check_ferry(
        report,
        &where_,
        found.as_ref().map(|(v, _)| v.as_str()),
        "装 Ferry 0.5.0 或更新的版本（它把 DAZ 脚本和 Blender 扩展一起装好）",
    );
}

/// A DLL of ours that a program loads, for check_blocked: what it is, the program, what is lost without it.
struct Loaded<'a> {
    label: &'a str,
    host: &'a str,
    lost: &'a str,
}

/// Plan item 29b: Code Integrity blocked an installed DLL (an event 3077 naming it, from when the file was put there
/// on), so its program could not load it: the Daz plugin, or the Blender extension's dbb_format.pyd (plan item 42).
/// Smart App Control's blocks no longer apply once it is off.
fn check_blocked(env: &Env, report: &mut Report, dll: &Path, what: &Loaded<'_>) {
    // a copy keeps the package's modification time; its creation time is when the install wrote it
    let written = fs::metadata(dll).ok().and_then(|m| m.modified().ok().max(m.created().ok()));
    let shown = show(dll);
    // the event writes the file as \Device\HarddiskVolumeN\…: compare what follows the drive
    let tail = match shown.as_bytes() {
        [_, b':', ..] => &shown[2..],
        _ => shown.as_str(),
    }
    .to_lowercase();
    let block =
        env.ci_blocks().iter().filter_map(|x| ci_block(x)).find(|b| {
            b.file.to_lowercase().ends_with(&tail) && !matches!((b.time, written), (Some(t), Some(w)) if t < w)
        });
    let Some(block) = block else { return };
    let sac = block.policy.starts_with(SAC_POLICY);
    if sac && env.smart_app_control() == Some(0) {
        return;
    }
    let when = block.time.map(|t| format!("{} ", shown_time(t))).unwrap_or_default();
    let by = match block.policy.as_str() {
        _ if sac => "智能应用控制".to_string(),
        "" => "Windows 的应用控制".to_string(),
        other => format!("应用控制策略 {other} "),
    };
    const SAC_FIX: &str = "智能应用控制不给单个程序开例外：要么等有数字签名的版本，要么在 Windows 安全中心 → 应用和浏览器控制 → \
                           智能应用控制设置里把它关掉（关掉后它也不再拦别的没签名的程序）";
    const ADMIN_FIX: &str = "请管理员放行这个文件，或者等有数字签名的版本";
    let Loaded { label, host, lost } = what;
    let fix = match block.policy.as_str() {
        _ if sac => format!("{SAC_FIX}；之后重开 {host}"),
        "" => format!("是智能应用控制拦的话，{SAC_FIX}；是别的应用控制策略的话，{ADMIN_FIX}。之后重开 {host}"),
        _ => format!("{ADMIN_FIX}；之后重开 {host}"),
    };
    report.fail(format!("{label}：{when}被{by}拦下，{host} 载入不了它，{lost}（代码完整性事件 {CI_BLOCKED}）"), fix);
}

fn check_running(env: &Env, report: &mut Report, version: Option<&str>) {
    let root = env.mailbox_root();
    for app in NAMES {
        let label = mailbox::app_name(app);
        let live = mailbox::listeners(&root, app, false);
        if live.is_empty() {
            report.add(Kind::Skip, format!("{label}：现在没有在监听（用的时候打开它就行）"), &[]);
        }
        for p in live {
            let plugin = &p["program"]["plugin_version"];
            let pid = plain(&p["pid"]);
            match version {
                Some(v) if plugin.as_str() != Some(v) => report.add(
                    Kind::Note,
                    format!(
                        "{label}（pid {pid}）在监听，但插件是 {}，服务器是 {v}：重开 {label} 才会用上新装的",
                        plain(plugin)
                    ),
                    &[],
                ),
                _ => report.add(Kind::Ok, format!("{label}（pid {pid}）在监听"), &[]),
            }
        }
    }
}

/// The self-check: read only, one ✓ or ✗ per item and a fix after each ✗ (! only worth knowing, – not there or not
/// needed). 1 when it found a problem.
fn status(env: &Env, args: &Args, package: Option<&Path>) -> u8 {
    let record = read_record(env);
    let mut report = Report::default();
    say(&format!("DazBlenderMCP {VERSION} 自检：只读，不改任何东西。"));
    let version = check_server(env, &mut report);
    for client in CLIENTS {
        check_client(env, &mut report, client);
    }
    let mut blenders: BTreeMap<(u32, u32), PathBuf> = find_blenders(env, &args.blender).into_iter().collect();
    if args.blender.is_empty() {
        // also the ones installed into earlier, wherever they are
        let from_record: Vec<PathBuf> = listed(&record, "blenders").map(PathBuf::from).collect();
        blenders.extend(find_blenders(env, &from_record));
    }
    let blenders: Vec<_> = blenders.into_iter().collect();
    check_blender(env, &mut report, &blenders, version.as_deref());
    check_daz(env, &mut report, package, args.daz_dir.as_deref());
    check_running(env, &mut report, version.as_deref());
    if env.smart_app_control() == Some(1) {
        report.add(
            Kind::Note,
            "Windows 的智能应用控制开着：它会拦下没有签名的程序和 DLL，DAZ Studio 可能载入不了本项目的插件，Blender 可能载入不了扩展的邮箱模块 mailbox.pyd，dbmcp.exe 也可能被拦",
            &[],
        );
    }
    let problems = report.count(Kind::Fail);
    say(&if problems > 0 {
        format!("发现 {problems} 个问题，修法见上面每个 ✗ 下面；修好后再运行一次自检。")
    } else {
        "没有发现问题。".to_string()
    });
    if problems > 0 { 1 } else { 0 }
}

fn finish(report: &Report, what: &str) -> u8 {
    let (failed, skipped) = (report.count(Kind::Fail), report.count(Kind::Skip));
    if failed > 0 {
        say(&format!("{what}有 {failed} 步没有完成，见上面的 ✗。"));
    } else if skipped > 0 {
        say(&format!("{what}完成，有 {skipped} 步跳过，见上面的 –。"));
    } else if what == "安装" {
        say(
            "安装完成。重开 AI 客户端（Claude Code、Claude 桌面版、Codex、Cursor、dsh）后就能用 daz 和 blender 两个服务器。",
        );
    } else {
        say(&format!("{what}完成。"));
    }
    if failed > 0 { 1 } else { 0 }
}

const USAGE: &str = "usage: dbmcp {install,uninstall,status} [--skip SKIP] [--clients CLIENTS] [--blender BLENDER] \
[--daz-dir DAZ_DIR] [--package PACKAGE] [--yes]";

const HELP: &str = "DazBlenderMCP 的安装、卸载和状态。

  --skip SKIP          跳过这些步骤，逗号分隔：clients,blender,daz
  --clients CLIENTS    只处理这些客户端，逗号分隔：claude,claude-desktop,codex,cursor,dsh
  --blender BLENDER    只处理这个 blender.exe（可写多次）
  --daz-dir DAZ_DIR    DAZ Studio 6 的安装文件夹（默认从注册表读）
  --package PACKAGE    发布包文件夹（默认：dbmcp.exe 所在的文件夹）
  --yes                不问，直接做";

fn usage_error(message: &str) -> u8 {
    eprintln!("{USAGE}\ndbmcp: error: {message}");
    2
}

fn list(value: &str) -> BTreeSet<String> {
    value.split(',').map(str::to_string).collect()
}

/// `dbmcp install|uninstall|status [options]`; the exit code.
pub fn main(argv: &[String]) -> u8 {
    let mut args = Args { action: argv[0].clone(), ..Args::default() };
    let mut env = Env::new(None);
    let (mut home, mut daz_plugins, mut mailbox, mut program_files) = (None, None, None, None);
    let (mut content, mut running, mut blender_state, mut sac, mut desktop) = (Vec::new(), None, None, None, None);
    let mut ci_events = None;
    let mut rest = argv[1..].iter();
    while let Some(arg) = rest.next() {
        let (flag, inline) = match arg.split_once('=') {
            Some((f, v)) if f.starts_with("--") => (f, Some(v.to_string())),
            _ => (arg.as_str(), None),
        };
        match flag {
            "-h" | "--help" => {
                say(&format!("{USAGE}\n\n{HELP}"));
                return 0;
            }
            "--yes" => {
                args.yes = true;
                continue;
            }
            _ => {}
        }
        let known = [
            "--skip",
            "--clients",
            "--blender",
            "--daz-dir",
            "--package",
            // tests only: keep everything inside a temporary folder
            "--home",
            "--daz-plugins",
            "--mailbox",
            "--program-files",
            "--content-dir",
            "--test-running",
            "--test-blender-state",
            "--test-sac",
            "--test-desktop",
            "--test-ci-events",
        ];
        if !known.contains(&flag) {
            return usage_error(&format!("unrecognized arguments: {arg}"));
        }
        let Some(value) = inline.or_else(|| rest.next().cloned()) else {
            return usage_error(&format!("argument {flag}: expected one argument"));
        };
        match flag {
            "--skip" => args.skip = list(&value),
            "--clients" => args.clients = Some(list(&value)),
            "--blender" => args.blender.push(PathBuf::from(value)),
            "--daz-dir" => args.daz_dir = Some(value),
            "--package" => args.package = Some(value),
            "--home" => home = Some(value),
            "--daz-plugins" => daz_plugins = Some(value),
            "--mailbox" => mailbox = Some(value),
            "--program-files" => program_files = Some(value),
            "--content-dir" => content.push(PathBuf::from(value)),
            "--test-running" => running = Some(list(&value).into_iter().filter(|n| !n.is_empty()).collect()),
            "--test-blender-state" => blender_state = Some(PathBuf::from(value)),
            "--test-ci-events" => ci_events = Some(PathBuf::from(value)), // a JSON list of event XML texts
            // when Claude desktop started, in seconds since 1970, or none: not running
            "--test-desktop" => match value.as_str() {
                "none" => desktop = Some(None),
                n => match n.parse::<u64>() {
                    Ok(s) => desktop = Some(Some(SystemTime::UNIX_EPOCH + Duration::from_secs(s))),
                    Err(_) => return usage_error(&format!("argument --test-desktop: invalid value: '{n}'")),
                },
            },
            _ => match value.as_str() {
                "none" => sac = Some(None),
                n => match n.parse() {
                    Ok(n) => sac = Some(Some(n)),
                    Err(_) => return usage_error(&format!("argument --test-sac: invalid value: '{n}'")),
                },
            },
        }
    }
    let tests_only = running.is_some() || blender_state.is_some() || sac.is_some() || desktop.is_some();
    if home.is_none() && (tests_only || ci_events.is_some()) {
        return usage_error("the --test-* options need --home");
    }
    if home.is_some() {
        env = Env::new(home.as_deref());
    }
    env.daz_plugins = daz_plugins.map(|p| mailbox::absolute(Path::new(&p)));
    env.mailbox = mailbox.map(|p| mailbox::absolute(Path::new(&p)));
    if let Some(pf) = program_files {
        env.program_files = PathBuf::from(pf);
    }
    if !content.is_empty() {
        env.content_dirs = Some(content);
    }
    (env.running, env.blender_state, env.sac, env.desktop) = (running, blender_state, sac, desktop);
    env.ci_events = ci_events;
    let package = match &args.package {
        Some(p) => mailbox::absolute(Path::new(p)),
        None => env.exe.parent().map(Path::to_path_buf).unwrap_or_default(),
    };
    match args.action.as_str() {
        "install" => install(&env, &args, &package),
        "uninstall" => uninstall(&env, &args),
        _ => status(&env, &args, Some(&package)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const PY: &str = r"C:\Program Files\Py 3\python.exe";
    const SERVER_EXE: &str = r"C:\Users\张 三\.dazblendermcp\server\dbmcp.exe";

    fn ours() -> Entries {
        NAMES
            .iter()
            .map(|n| {
                let args = vec!["serve".to_string(), "--app".to_string(), n.to_string()];
                (n.to_string(), Entry { command: SERVER_EXE.to_string(), args })
            })
            .collect()
    }

    fn none() -> Entries {
        Vec::new()
    }

    const CODEX: &str = "model = \"gpt-6\"

[mcp_servers.node_repl]
command = 'C:\\Tools\\node_repl.exe'
args = []

# the old Daz bridge
[mcp_servers.daz]
command = \"uvx\"
args = [\"daz-mcp-server@0.10.0\"]

[mcp_servers.daz.env]
DAZ_PORT = \"18811\"

[profiles.fast]
model = \"gpt-6-mini\"
";

    const CODEX_WITHOUT_DAZ: &str = "model = \"gpt-6\"

[mcp_servers.node_repl]
command = 'C:\\Tools\\node_repl.exe'
args = []

# the old Daz bridge
[profiles.fast]
model = \"gpt-6-mini\"
";

    const DSH: &str = "# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style
  config:
    brand: deepseek

# DAZ Studio bridge through DazScriptServer.
# Remove this entry to undo.
- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        transport: stdio
        command: 'C:\\Python314\\Scripts\\uvx.exe'
        args: [ 'daz-mcp-server@0.10.0' ]
        env:
          DAZ_PORT: '18811'

# OCR tools
- insert:
    - id: mcp-deepseek-tools
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: deepseek-tools
        command: 'C:\\Python314\\python.exe'
";

    const DSH_WITHOUT_DAZ: &str = "# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style
  config:
    brand: deepseek

# OCR tools
- insert:
    - id: mcp-deepseek-tools
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: deepseek-tools
        command: 'C:\\Python314\\python.exe'
";

    fn table(text: &str) -> Table {
        toml::parse(text).unwrap()
    }

    fn get<'a>(t: &'a Table, path: &[&str]) -> &'a Toml {
        let mut cur = t.get(path[0]).unwrap();
        for p in &path[1..] {
            let Toml::Table(inner) = cur else { panic!("{p}") };
            cur = inner.get(*p).unwrap();
        }
        cur
    }

    #[test]
    fn blender_state_is_the_python_expression() {
        // as installer.py passed it to Blender (0.2.0), pinned so the script and its quoting stay as measured
        let expr = blender_state_expr();
        assert!(expr.starts_with("exec(\"\\nimport bpy, json, os, tomllib\\nd = bpy.utils.user_resource("));
        assert!(expr.ends_with("if any(k.rpartition('.')[2] == i for k in addons)]}))\\n\")"));
        assert!(OLD_EXTENSIONS.iter().all(|(id, _)| expr.contains(&format!("'{id}'"))) && expr.contains(EXT_ID));
        assert!(!expr.contains('\n'));
    }

    #[test]
    fn codex_replaces_the_old_entry_and_keeps_the_rest() {
        let new = codex_text(Some(CODEX), &ours()).unwrap();
        let data = table(&new);
        for (name, e) in ours() {
            assert_eq!(get(&data, &["mcp_servers", &name]), &codex_expected(&e));
        }
        assert_eq!(get(&data, &["mcp_servers", "node_repl", "command"]), &Toml::Str(r"C:\Tools\node_repl.exe".into()));
        assert_eq!(get(&data, &["profiles", "fast", "model"]), &Toml::Str("gpt-6-mini".into()));
        let Toml::Table(daz) = get(&data, &["mcp_servers", "daz"]) else { panic!() };
        assert!(!daz.contains_key("env")); // the old table's subtable went with it
        assert_eq!(codex_text(Some(&new), &ours()).unwrap(), new); // installing again changes nothing
        assert_eq!(codex_text(Some(&new), &none()).unwrap(), CODEX_WITHOUT_DAZ); // uninstall: only the block goes
    }

    #[test]
    fn codex_paths_with_quotes_backslashes_and_chinese_round_trip() {
        let odd = vec![(
            "daz".to_string(),
            Entry { command: "C:\\a \"b\"\\py.exe".into(), args: vec!["C:\\张 三\\x.py".into(), "tab\there".into()] },
        )];
        let data = table(&codex_text(Some(""), &odd).unwrap());
        assert_eq!(get(&data, &["mcp_servers", "daz", "command"]), &Toml::Str("C:\\a \"b\"\\py.exe".into()));
        assert_eq!(
            get(&data, &["mcp_servers", "daz", "args"]),
            &Toml::Array(vec![Toml::Str("C:\\张 三\\x.py".into()), Toml::Str("tab\there".into())])
        );
    }

    #[test]
    fn codex_keeps_crlf_line_endings() {
        let crlf = CODEX.replace('\n', "\r\n");
        let new = codex_text(Some(&crlf), &ours()).unwrap();
        assert!(!new.replace("\r\n", "").contains('\n'));
        assert_eq!(codex_text(Some(&new), &none()).unwrap(), CODEX_WITHOUT_DAZ.replace('\n', "\r\n"));
    }

    #[test]
    fn codex_refuses_what_it_cannot_change_safely() {
        for (label, text) in [
            ("invalid", "model = \"gpt-6\n".to_string()),
            ("dotted keys", "mcp_servers.daz.command = \"uvx\"\n".to_string()),
            ("inline table", "[mcp_servers]\ndaz = { command = \"uvx\" }\n".to_string()),
            ("unpaired marker", format!("{BEGIN}\n[mcp_servers.daz]\ncommand = \"x\"\n")),
        ] {
            assert!(matches!(codex_text(Some(&text), &ours()), Err(Refused(_))), "{label}");
        }
    }

    #[test]
    fn codex_a_cut_that_still_parses_but_loses_settings_is_refused() {
        // what a line inside a multi-line string could do to the line-based cut: drop a table that is not ours
        let result = codex_text_with(Some(CODEX), &ours(), |_| Ok("model = \"gpt-6\"\n".to_string()));
        assert!(matches!(result, Err(Refused(_))));
        // and the real cut does not fall for a header inside a multi-line string: the check catches it
        let tricky = "notes = \"\"\"\n[mcp_servers.daz]\nnot a table\n\"\"\"\n[x]\ny = 1\n";
        assert!(matches!(codex_text(Some(tricky), &ours()), Err(Refused(_))));
    }

    #[test]
    fn codex_no_file_yet() {
        let data = table(&codex_text(None, &ours()).unwrap());
        let Toml::Table(servers) = data.get("mcp_servers").unwrap() else { panic!() };
        assert_eq!(servers.keys().collect::<Vec<_>>(), vec!["blender", "daz"]);
    }

    #[test]
    fn toml_headers_as_the_python_regex_reads_them() {
        assert_eq!(toml_header("[mcp_servers.daz]").as_deref(), Some("mcp_servers.daz"));
        assert_eq!(toml_header("  [[ a.b ]]  # c").as_deref(), Some("a.b"));
        assert_eq!(toml_header("[mcp_servers.\"a]b\"]").as_deref(), Some("mcp_servers.\"a]b\""));
        assert_eq!(toml_header("[a] x"), None);
        assert_eq!(toml_header("a = [1]"), None);
        assert_eq!(toml_path("mcp_servers . \"daz\""), vec!["mcp_servers", "daz"]);
        assert_eq!(toml_path("'a.b'.c"), vec!["a.b", "c"]);
    }

    #[test]
    fn cursor_adds_replaces_and_removes_only_its_own() {
        let old = r#"{"mcpServers": {"other": {"command": "x"}, "daz": {"command": "uvx", "args": ["daz-mcp"]}}, "theme": "dark"}"#;
        let data: Value = serde_json::from_str(&cursor_text(Some(old), &ours()).unwrap()).unwrap();
        assert_eq!(
            data["mcpServers"]["daz"],
            json!({"type": "stdio", "command": SERVER_EXE, "args": ["serve", "--app", "daz"]})
        );
        assert_eq!(data["mcpServers"]["other"], json!({"command": "x"}));
        assert_eq!(data["theme"], "dark");
        let removed = cursor_text(Some(&data.to_string()), &none()).unwrap();
        assert_eq!(
            removed,
            "{\n  \"mcpServers\": {\n    \"other\": {\n      \"command\": \"x\"\n    }\n  },\n  \"theme\": \"dark\"\n}\n"
        );
    }

    #[test]
    fn cursor_leaves_a_file_without_our_entries_untouched() {
        let old = r#"{ "mcpServers": {"daz": {"command": "uvx", "args": ["daz-mcp"]}} }"#;
        assert_eq!(cursor_text(Some(old), &none()).unwrap(), old);
    }

    #[test]
    fn cursor_refuses_comments_and_odd_structure() {
        for text in ["{ // mine\n \"mcpServers\": {} }", "[1, 2]", "{\"mcpServers\": []}"] {
            assert!(matches!(cursor_text(Some(text), &ours()), Err(Refused(_))), "{text}");
        }
    }

    #[test]
    fn desktop_adds_replaces_and_removes_only_its_own() {
        let old = r#"{"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}, "daz": {"command": "uvx", "args": ["daz-mcp"]}}, "preferences": {"menuBarEnabled": false}}"#;
        let new = desktop_text(Some(old), &ours()).unwrap();
        let data: Value = serde_json::from_str(&new).unwrap();
        // as Anthropic documents it: command and args, no type
        assert_eq!(data["mcpServers"]["daz"], json!({"command": SERVER_EXE, "args": ["serve", "--app", "daz"]}));
        assert_eq!(
            data["mcpServers"]["blender"],
            json!({"command": SERVER_EXE, "args": ["serve", "--app", "blender"]})
        );
        assert_eq!(data["mcpServers"]["other"], json!({"command": "x", "env": {"K": "v"}}));
        assert_eq!(
            (&data["globalShortcut"], &data["preferences"]),
            (&json!("Ctrl+Space"), &json!({"menuBarEnabled": false}))
        );
        let removed: Value = serde_json::from_str(&desktop_text(Some(&new), &none()).unwrap()).unwrap();
        let mut want: Value = serde_json::from_str(old).unwrap();
        want["mcpServers"].as_object_mut().unwrap().shift_remove("daz"); // the other program's daz was replaced
        assert_eq!(removed, want);
        let theirs = r#"{"mcpServers": {"daz": {"command": "uvx"}}}"#;
        assert_eq!(desktop_text(Some(theirs), &none()).unwrap(), theirs); // nothing of ours: untouched
        for text in ["{\"mcpServers\": []}", "[]", "{ // x\n}"] {
            assert!(matches!(desktop_text(Some(text), &ours()), Err(Refused(_))), "{text}");
        }
    }

    #[test]
    fn desktop_exe_is_told_from_claude_code() {
        assert!(is_desktop_exe(r"C:\Program Files\WindowsApps\Claude_18.57950.1.0_x64__pzs8sxrjxfjjc\app\Claude.exe"));
        assert!(is_desktop_exe(r"C:\Users\a\AppData\Local\AnthropicClaude\app-0.9.3\claude.exe"));
        // the desktop app keeps Claude Code's own claude.exe too
        assert!(!is_desktop_exe(
            r"C:\Users\a\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\claude-code\2.1.337\898e4a1935ae\claude.exe"
        ));
        assert!(!is_desktop_exe(r"C:\Users\a\.local\bin\claude.exe"));
        assert!(!is_desktop_exe(r"C:\Program Files\WindowsApps\Claude_1.0_x64__p\app\resources\helper.exe"));
    }

    fn set_file(path: &Path, seconds: u64) {
        fs::write(path, "{}").unwrap();
        let file = fs::File::options().write(true).open(path).unwrap();
        file.set_modified(SystemTime::UNIX_EPOCH + Duration::from_secs(seconds)).unwrap();
    }

    #[test]
    fn desktop_config_is_the_one_changed_last() {
        let home = temp("desktop");
        let env = sandbox(&home);
        let local = home.join("AppData").join("Local");
        let data = local.join("Claude-Data").join("claude_pzs8");
        let package = local.join("Packages").join("Claude_pzs8").join("LocalCache").join("Roaming").join("Claude");
        let classic = home.join("AppData").join("Roaming").join("Claude");
        assert_eq!(desktop_configs(&env), None);
        assert!(!Client::Desktop.detect(&env));
        // a package without LocalCache\Roaming\Claude, another app's package: no folder of Claude desktop
        fs::create_dir_all(local.join("Packages").join("Claude_pzs8")).unwrap();
        fs::create_dir_all(local.join("Packages").join("Other_x").join("LocalCache").join("Roaming").join("Claude"))
            .unwrap();
        assert_eq!(desktop_configs(&env), None);
        for folder in [&classic, &package, &data] {
            fs::create_dir_all(folder).unwrap();
        }
        assert!(Client::Desktop.detect(&env));
        assert_eq!(desktop_configs(&env), Some((data.join(DESKTOP_CONFIG), vec![]))); // no file yet: the first folder
        set_file(&classic.join(DESKTOP_CONFIG), 3_000);
        assert_eq!(desktop_configs(&env), Some((classic.join(DESKTOP_CONFIG), vec![])));
        set_file(&package.join(DESKTOP_CONFIG), 1_000);
        set_file(&data.join(DESKTOP_CONFIG), 2_000);
        let others = vec![data.join(DESKTOP_CONFIG), package.join(DESKTOP_CONFIG)];
        assert_eq!(desktop_configs(&env), Some((classic.join(DESKTOP_CONFIG), others)));
        set_file(&data.join(DESKTOP_CONFIG), 3_000); // as recent as %APPDATA%'s: the first in order
        assert_eq!(desktop_configs(&env).unwrap().0, data.join(DESKTOP_CONFIG));
        set_file(&package.join(DESKTOP_CONFIG), 4_000);
        assert_eq!(desktop_configs(&env).unwrap().0, package.join(DESKTOP_CONFIG));
        // install changes the one it reads; uninstall every one there is
        assert_eq!(Client::Desktop.paths(&env, true).unwrap(), vec![package.join(DESKTOP_CONFIG)]);
        assert_eq!(Client::Desktop.paths(&env, false).unwrap().len(), 3);
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn desktop_opened_before_the_change_is_said() {
        let home = temp("desktop open");
        let mut env = sandbox(&home);
        let folder = home.join("AppData").join("Local").join("Claude-Data").join("claude_x");
        fs::create_dir_all(&folder).unwrap();
        let config = folder.join(DESKTOP_CONFIG);
        set_file(&config, 5_000);
        let changed = modified(&config).unwrap();
        let minute = Duration::from_secs(60);
        for (started, said) in [(None, false), (Some(changed - minute), true), (Some(changed + minute), false)] {
            env.desktop = Some(started);
            let (found, notes) = Client::Desktop.registered(&env).unwrap();
            assert_eq!(found.len(), 1);
            assert_eq!(notes.iter().any(|n| n.contains("改动之前打开的")), said, "{started:?}");
        }
        env.desktop = Some(Some(changed));
        let notes = Client::Desktop.install(&env, &ours()).unwrap();
        assert!(notes.last().unwrap().starts_with("Claude 桌面版开着"), "{notes:?}");
        env.desktop = Some(None);
        let notes = Client::Desktop.uninstall(&env).unwrap();
        assert_eq!(notes, vec![show(&config)]);
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn our_registrations_old_and_new() {
        assert!(is_ours(&json!({"command": SERVER_EXE, "args": ["serve", "--app", "daz"]})));
        assert!(is_ours(&json!({"command": r"C:\USERS\ZHANG~1\.DAZBL~1\server\DBMCP.EXE"})));
        let python = json!({"command": PY, "args": ["-I", r"C:\x\server\dbmcp_server.py", "--app", "daz"]});
        assert!(is_ours(&python) && is_old(&python));
        assert!(!is_ours(&json!({"command": "uvx", "args": ["daz-mcp-server"]})));
        assert!(!is_ours(&json!("dbmcp.exe")));
    }

    #[test]
    fn dsh_replaces_the_old_entry_and_keeps_the_rest_byte_for_byte() {
        let new = dsh_text(Some(DSH), &ours()).unwrap();
        assert!(new.starts_with(DSH_WITHOUT_DAZ));
        let servers = dsh_servers(&new);
        assert_eq!(
            servers.keys().collect::<BTreeSet<_>>(),
            BTreeSet::from([&"blender".to_string(), &"daz".to_string(), &"deepseek-tools".to_string()])
        );
        assert!(is_ours(&servers["daz"]) && is_ours(&servers["blender"]));
        assert_eq!(servers["daz"]["command"], SERVER_EXE);
        assert_eq!(servers["daz"]["args"], json!(["serve", "--app", "daz"]));
        // plan item 14: dsh lists our tools by their first lines and loads them on demand
        assert_eq!(new[DSH_WITHOUT_DAZ.len()..].matches("\n        toolLoading: on-demand\n").count(), NAMES.len());
        assert_eq!(dsh_text(Some(&new), &ours()).unwrap(), new);
        assert_eq!(dsh_text(Some(&new), &none()).unwrap(), DSH_WITHOUT_DAZ);
    }

    #[test]
    fn dsh_quotes_in_paths() {
        let odd = vec![(
            "daz".to_string(),
            Entry { command: "C:\\it's\\py.exe".into(), args: vec!["C:\\张 三\\o'k\\dbmcp.exe".into()] },
        )];
        let servers = dsh_servers(&dsh_text(Some(""), &odd).unwrap());
        assert_eq!(servers["daz"], json!({"command": "C:\\it's\\py.exe", "args": ["C:\\张 三\\o'k\\dbmcp.exe"]}));
        assert_eq!(yaml_quoted("'a''",), vec!["a"]); // as re.findall: the last '' ends an unclosed one
    }

    #[test]
    fn dsh_refuses_an_item_that_also_registers_something_else() {
        let both = "- insert:\n    - id: a\n      config:\n        serverName: daz\n    - id: b\n      config:\n        serverName: other\n";
        assert!(matches!(dsh_text(Some(both), &ours()), Err(Refused(_))));
    }

    #[test]
    fn lines_split_as_python_does() {
        assert_eq!(split_lines("a\r\nb\rc\nd"), vec!["a\r\n", "b\r", "c\n", "d"]);
        assert_eq!(split_lines("a\u{2028}b\x0c"), vec!["a\u{2028}", "b\x0c"]);
        assert_eq!(split_lines(""), Vec::<&str>::new());
    }

    fn temp(label: &str) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("dbmcp-unit {label} {}-{}", std::process::id(), mailbox::random_hex(4)));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn sandbox(home: &Path) -> Env {
        let mut env = Env::new(Some(&show(home)));
        env.running = Some(BTreeSet::new());
        env
    }

    #[test]
    fn sandbox_needs_every_outside_location_redirected() {
        let home = temp("guard");
        let env = sandbox(&home);
        if var("CLAUDE_CONFIG_DIR").is_none() {
            assert!(matches!(claude_guard(&env), Err(Refused(_))));
        }
        if var("BLENDER_USER_RESOURCES").is_none() {
            assert!(matches!(blender_guard(&env), Err(Refused(_))));
        }
        assert!(matches!(daz_plugins(&env, None), Err(Refused(_))));
        assert_eq!(env.smart_app_control(), None); // the real registry is not read in tests
        assert_eq!(env.daz_content_dirs(), Vec::<PathBuf>::new());
        // Claude desktop: its folders only under the home's AppData, and never the real processes
        let (local, roaming) = env.app_data();
        assert!(local.starts_with(&home) && roaming.starts_with(&home), "{local:?} {roaming:?}");
        assert_eq!(env.desktop_started(), None);
        fs::remove_dir_all(home).unwrap();
    }

    fn package_with_plugin(bytes: &[u8]) -> PathBuf {
        let package = temp("pkg");
        fs::create_dir_all(package.join("daz")).unwrap();
        fs::write(package.join("daz").join(DLL), bytes).unwrap();
        package
    }

    #[test]
    fn skips_while_daz_runs() {
        let (home, package) = (temp("home"), package_with_plugin(b"new plugin"));
        let mut env = sandbox(&home);
        env.running = Some(BTreeSet::from(["dazstudio.exe".to_string(), "blender.exe".to_string()]));
        assert!(matches!(install_daz(&env, &package, &home), Err(Skipped(_))));
        assert!(!home.join(DLL).exists());
        env.running = Some(BTreeSet::new());
        assert!(install_daz(&env, &package, &home).is_ok());
        assert!(home.join(DLL).is_file());
        let notes = uninstall_daz(&env, &home).unwrap();
        assert_eq!(notes, [show(&home.join(DLL)), "Ferry 用的也是这个插件：还要用它时，重新运行它的 install.cmd".into()]);
        assert!(!home.join(DLL).exists());
        for d in [home, package] {
            fs::remove_dir_all(d).unwrap();
        }
    }

    #[test]
    fn elevation_failures_say_which() {
        // the real install of 2026-12-09 said "UAC 被拒绝" for any failure to elevate: a no and Windows' refusal to
        // ask are told apart
        let (home, package) = (temp("home"), package_with_plugin(b"new plugin"));
        let env = sandbox(&home);
        let denied = |_: &Path, _: &Path| -> io::Result<()> { Err(io::ErrorKind::PermissionDenied.into()) };
        let said_no = |_: &str| -> Result<Option<u32>, u32> { Ok(None) };
        let cannot_ask = |_: &str| -> Result<Option<u32>, u32> { Err(5) };
        for (elevate, words) in [(&said_no as Elevate, "UAC 被拒绝"), (&cannot_ask as Elevate, "Windows 错误 5")] {
            let Err(Refused(m)) = install_daz_with(&env, &package, &home, &denied, elevate) else { panic!() };
            assert!(m.contains(words), "{m}");
        }
        fs::write(home.join(DLL), b"old plugin").unwrap();
        let cannot_remove = |_: &Path| -> io::Result<()> { Err(io::ErrorKind::PermissionDenied.into()) };
        let Err(Refused(m)) = uninstall_daz_with(&env, &home, &cannot_remove, &cannot_ask) else { panic!() };
        assert!(m.contains("Windows 错误 5"), "{m}");
        for d in [home, package] {
            fs::remove_dir_all(d).unwrap();
        }
    }

    #[test]
    fn one_blender_per_version_from_5_2_on() {
        let pf = temp("pf");
        for (folder, version) in [
            ("Blender 5.1", "5.1"),
            ("Blender 5.2.3-old", "5.2"),
            ("Blender 5.2", "5.2"),
            ("Blender 5.3", "5.3"),
            ("Blender junk", "scripts"),
        ] {
            fs::create_dir_all(pf.join("Blender Foundation").join(folder).join(version)).unwrap();
            fs::write(pf.join("Blender Foundation").join(folder).join("blender.exe"), b"").unwrap();
        }
        let mut env = sandbox(&pf);
        env.program_files = pf.clone();
        let found: Vec<((u32, u32), String)> = find_blenders(&env, &[])
            .into_iter()
            .map(|(v, exe)| (v, exe.parent().unwrap().file_name().unwrap().to_string_lossy().into_owned()))
            .collect();
        assert_eq!(found, vec![((5, 2), "Blender 5.2".to_string()), ((5, 3), "Blender 5.3".to_string())]);
        fs::remove_dir_all(pf).unwrap();
    }

    #[test]
    fn content_dirs_from_the_registry() {
        // Studio6 holds many other values (a real one crashed the Python sort): ContentDir<n> in number order, empty or
        // non-text ones skipped; none at all gives Daz's two default libraries
        use win::RegValue::{Number, Text};
        let values: Vec<(String, win::RegValue)> = [
            ("ContentDir10", Text(r"D:\Ten".into())),
            ("Language", Text("zh".into())),
            ("ContentDir", Text("x".into())),
            ("ContentDirs", Text("y".into())),
            ("ContentDir2", Text(String::new())),
            ("ContentDir0", Text(r"C:/Zero".into())),
            ("ContentDir1", Number(5)),
            ("LastPath", Text(r"C:\x".into())),
        ]
        .into_iter()
        .map(|(k, v)| (k.to_string(), v))
        .collect();
        let home = Path::new(r"C:\Users\me");
        assert_eq!(content_dirs_from(&values, home, "P"), vec![PathBuf::from(r"C:\Zero"), PathBuf::from(r"D:\Ten")]);
        let dirs = content_dirs_from(&[("Language".to_string(), Text("zh".into()))], home, r"C:\Users\Public");
        assert_eq!(dirs[1], PathBuf::from(r"C:\Users\Public\Documents\My DAZ 3D Library"));
    }

    #[test]
    fn smart_app_control_from_the_registry() {
        use win::RegValue::{Number, Text};
        let state = |values: Vec<(&str, win::RegValue)>| {
            sac_from(&values.into_iter().map(|(k, v)| (k.to_string(), v)).collect::<Vec<_>>())
        };
        assert_eq!(state(vec![("VerifiedAndReputablePolicyState", Number(1)), ("Other", Text("x".into()))]), Some(1));
        assert_eq!(state(vec![]), None);
        assert_eq!(state(vec![("VerifiedAndReputablePolicyState", Text("1".into()))]), None);
    }

    const UNIX_EPOCH: SystemTime = SystemTime::UNIX_EPOCH;

    /// A Code Integrity block event as Windows writes it (made after this machine's template of event 3077: version 5
    /// with PolicyName, version 0 without), `q` its attribute quote. Not a real event: Smart App Control is off here.
    fn block_xml(file: &str, policy: Option<&str>, time: &str, q: char) -> String {
        let data = |name: &str, value: &str| format!("<Data Name={q}{name}{q}>{value}</Data>");
        let mut fields = vec![data("FileNameLength", "70"), data("File Name", file), data("Status", "0xc0e90002")];
        if let Some(p) = policy {
            fields.extend([data("PolicyNameLength", "27"), data("PolicyName", p), data("PolicyIDLength", "4")]);
        }
        format!(
            "<Event xmlns={q}http://schemas.microsoft.com/win/2004/08/events/event{q}><System><Provider \
             Name={q}Microsoft-Windows-CodeIntegrity{q}/><EventID>3077</EventID><Version>{}</Version>\
             <TimeCreated SystemTime={q}{time}{q}/></System><EventData>{}</EventData></Event>",
            if policy.is_some() { 5 } else { 0 },
            fields.join("")
        )
    }

    #[test]
    fn code_integrity_blocks_are_read_from_their_xml() {
        // plan item 29b
        let file = r"\Device\HarddiskVolume3\Program Files\DAZ 3D &amp; co\plugins\dsp_Ropeway.dll";
        let at = UNIX_EPOCH + Duration::new(1_796_963_702, 123_456_700); // 2026-12-11 is day 20798
        for q in ['\'', '"'] {
            let block =
                ci_block(&block_xml(file, Some("VerifiedAndReputableDesktop"), "2026-12-11T04:35:02.1234567Z", q));
            assert_eq!(
                block,
                Some(CiBlock {
                    time: Some(at),
                    file: r"\Device\HarddiskVolume3\Program Files\DAZ 3D & co\plugins\dsp_Ropeway.dll".into(),
                    policy: "VerifiedAndReputableDesktop".into()
                })
            );
        }
        let old = ci_block(&block_xml("x.dll", None, "bad", '\'')).unwrap(); // version 0, a time it cannot read
        assert_eq!((old.file.as_str(), old.policy.as_str(), old.time), ("x.dll", "", None));
        assert_eq!(ci_block("<Event><EventData><Data Name='Status'>0</Data></EventData></Event>"), None);
        assert_eq!(xml_text("a &lt;b&gt; &amp;amp; &#x41;&#66; &bogus; &"), "a <b> &amp; AB &bogus; &");
    }

    #[test]
    fn event_times_and_dates() {
        assert_eq!(utc_time("1970-01-01T00:00:00Z"), Some(UNIX_EPOCH));
        assert_eq!(utc_time("2026-12-11T04:35:02.5Z"), Some(UNIX_EPOCH + Duration::new(1_796_963_702, 500_000_000)));
        for bad in [
            "2026-13-01T00:00:00Z",
            "2026-12-11 04:35:02Z",
            "2026-12-11T04:35:02",
            "2026-12-11T04:35:02.1a3Z",
            "2026-12-11T04:35Z",
            "-2026-12-11T04:35:02Z",
            "1969-12-31T23:59:59Z",
        ] {
            assert_eq!(utc_time(bad), None, "{bad}");
        }
    }

    #[test]
    fn the_record_lists_its_texts() {
        let record = json!({"clients": ["claude", 3, null, "codex"], "blenders": "C:\\b.exe", "version": "0.2.0"});
        let record = record.as_object().unwrap();
        assert_eq!(listed(record, "clients").collect::<Vec<_>>(), ["claude", "codex"]);
        assert_eq!(listed(record, "blenders").count(), 0); // not a list
        assert_eq!(listed(record, "missing").count(), 0);
    }

    #[test]
    fn versions_compare_as_python_tuples() {
        assert_eq!(version_tuple("0.3.0-dev"), vec![0, 3, 0, 0, 0, 0]);
        assert_eq!(version_tuple("x"), Vec::<u128>::new());
        assert!(version_tuple("0.1.5") < FERRY_LEAST.to_vec());
        assert!(version_tuple("0.2.1") < FERRY_UPDATES.to_vec() && version_tuple("0.2.1") >= FERRY_LEAST.to_vec());
        assert!(version_tuple("0.3.0") >= FERRY_UPDATES.to_vec());
        assert!(version_tuple("?") < FERRY_LEAST.to_vec());
    }

    #[test]
    fn paths_normalise_as_ntpath() {
        assert_eq!(normpath(r"C:/a/./b/../c\"), r"C:\a\c");
        assert_eq!(normpath(r"\\srv\share\x\..\y"), r"\\srv\share\y");
        assert!(same_path(r"C:\A\b", "c:/a/B/"));
    }
}
