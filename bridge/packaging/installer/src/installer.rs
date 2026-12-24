// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Installing Ferry from its release package (plan items 11.2 and 22). This is what `packaging/install.py` did until
//! plan item 22, step for step: the same steps, guards and messages, and the same record file, so an install made by
//! install.py (0.3.0, 0.4.0) is read and removed alike.
//!
//! Steps, each changing only what it owns:
//! - scripts: Content/Scripts/Ropeway of the package into Daz Studio's first content directory (ContentDir0 in
//!   HKCU\Software\DAZ\Studio6). Uninstall removes only the files it installed, and only while they are unchanged;
//!   anything else in that folder stays. An upgrade in the same folder also removes, while unchanged, the files only
//!   the earlier release had (plan candidate 14; install.py left them behind, unrecorded).
//! - plugin: daz/dsp_Ropeway.dll into Daz Studio's plugins folder (Program Files: the user answers UAC). DazBlenderMCP
//!   installs the same DLL (root plan item 70). It is refused while one of the two DLLs it replaced is there.
//! - blender: the extension ropeway into every Blender 5.2 or newer under Program Files, enabled. DazBlenderMCP installs
//!   the same one (root plan item 71). While one of the two extensions it replaced is enabled it does nothing: named
//!   here, removed by the user (by the installer from root plan item 72 on). Uninstall removes that extension only.
//!
//! A Daz step is skipped while Daz Studio runs, the Blender step while Blender runs. What was installed is recorded in
//! %LOCALAPPDATA%\Ferry\install.json. `status` says what is installed; `diagnose` (diagnose.rs, plan item 30), read
//! only too, also why it may not work.
//!
//! Tests pass --data <folder>: every step must then be redirected too (--content-dir, --daz-plugins,
//! BLENDER_USER_RESOURCES), or it is refused, so a test never reaches the user's real setup. Everything outside the
//! file system (the registry, the processes, the programs run, elevation, the console) goes through [`World`], which
//! the unit tests replace. Messages for users are Simplified Chinese.

use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{self, IsTerminal, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub const NAME: &str = "Ferry";
pub const EXT_ID: &str = "ropeway";
/// The two extensions it replaced (blender/ropeway/__init__.py OLD_EXTENSIONS): (id, the name the user knows)
const OLD_EXTENSIONS: [(&str, &str); 2] = [("dbb_bridge", "Ferry"), ("dazblender_mcp", "DazBlenderMCP")];
pub const DLL: &str = "dsp_Ropeway.dll";
/// The two plugins it replaced (Ferry's and DazBlenderMCP's, 0.4.0 and 0.2.0): Daz Studio cannot have them beside it,
/// they register the same actions and answer the same requests. Until root plan item 72 their own uninstallers go
/// first.
pub const OLD_DLLS: [&str; 2] = ["dsp_DazBlenderBridge.dll", "dsp_DazBlenderMCP.dll"];
const MIN_BLENDER: (u32, u32) = (5, 2);
pub const STEPS: [&str; 3] = ["scripts", "plugin", "blender"];
/// Daz Studio's settings (the user's real ones), read only.
const DAZ_KEY: &str = r"Software\DAZ\Studio6";
/// The hidden commands this program starts itself with as administrator, for the plugin DLL alone.
pub const COPY_PLUGIN: &str = "__copy-plugin";
pub const REMOVE_PLUGIN: &str = "__remove-plugin";
/// The environment variables the installer reads.
pub const VARS: [&str; 6] = ["APPDATA", "BLENDER_USER_RESOURCES", "LOCALAPPDATA", "ProgramFiles", "PUBLIC", "USERPROFILE"];

/// Where the scripts go under a content directory: Scripts/Ropeway.
fn scripts_rel() -> PathBuf {
    Path::new("Scripts").join("Ropeway")
}

fn show(path: &Path) -> String {
    path.display().to_string()
}

// ---- why a step stopped ---------------------------------------------------------------------------------------------

/// Why a step did not finish; the message says why (for the user).
#[derive(Debug)]
pub enum Stop {
    /// Left for later because the user has to do something first (close Daz Studio or Blender).
    Skipped(String),
    /// Cannot be done safely, or failed.
    Refused(String),
}

type Step<T> = Result<T, Stop>;

fn refused<T>(message: impl Into<String>) -> Step<T> {
    Err(Stop::Refused(message.into()))
}

fn skipped<T>(message: impl Into<String>) -> Step<T> {
    Err(Stop::Skipped(message.into()))
}

/// An error of the file system or of a program run, named as install.py named Python's: kind, text, path.
fn os_error(e: &io::Error, path: &Path) -> Stop {
    let kind = match e.kind() {
        io::ErrorKind::NotFound => "FileNotFoundError",
        io::ErrorKind::PermissionDenied => "PermissionError",
        io::ErrorKind::AlreadyExists => "FileExistsError",
        io::ErrorKind::TimedOut => "TimeoutExpired",
        _ => "OSError",
    };
    Stop::Refused(format!("{kind}: {e}: '{}'", show(path)))
}

trait At<T> {
    /// The error, if any, as a failed step that names `path`.
    fn at(self, path: &Path) -> Step<T>;
}

impl<T> At<T> for io::Result<T> {
    fn at(self, path: &Path) -> Step<T> {
        self.map_err(|e| os_error(&e, path))
    }
}

// ---- the outside world ----------------------------------------------------------------------------------------------

/// What a program printed and how it ended.
pub struct Ran {
    pub code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

/// Everything the installer reaches outside the file system: the unit tests replace it.
pub trait World {
    /// The text values of HKCU\Software\DAZ\Studio6 (the user's real Daz Studio settings), read only.
    fn daz_settings(&self) -> BTreeMap<String, String>;
    /// Lower-case image names of the running processes.
    fn processes(&self) -> BTreeSet<String>;
    /// Runs `program` with `args` and the extra environment `envs` (stdin from NUL), at most `timeout`.
    fn run(&self, program: &str, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran>;
    /// Runs this program again as administrator with `args` (the user answers the UAC prompt): Ok(Some(exit code)),
    /// Ok(None) when the user said no, Err(Windows error code) when Windows could not ask.
    fn elevate(&self, args: &[String]) -> Result<Option<u32>, u32>;
    /// Asks `prompt` on the console: the answer ("n" at the end of input), or None when nobody can answer there.
    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String>;
    /// Smart App Control's state (0 off, 1 on, 2 evaluation), or None when it cannot be read.
    fn smart_app_control(&self) -> Option<u32>;
    /// The newest block events (3077) of Code Integrity as XML, newest first; Err(Windows error code) when the log
    /// cannot be read.
    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32>;
    /// True when the two above read nothing of this computer (System in test mode), for what diagnose says.
    fn test_mode(&self) -> bool {
        false
    }
}

/// The real world. In test mode (--data) it reads nothing of the user's real setup: no Daz Studio settings (every step
/// needs its own folder then), no Smart App Control state, no Code Integrity events.
pub struct System {
    pub sandbox: bool,
}

impl World for System {
    fn daz_settings(&self) -> BTreeMap<String, String> {
        if self.sandbox { BTreeMap::new() } else { win::registry_text(DAZ_KEY) }
    }

    fn processes(&self) -> BTreeSet<String> {
        win::process_names()
    }

    fn run(&self, program: &str, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran> {
        run(program, args, envs, timeout)
    }

    fn elevate(&self, args: &[String]) -> Result<Option<u32>, u32> {
        let exe = std::env::current_exe().map_err(|e| e.raw_os_error().unwrap_or(1) as u32)?;
        win::elevate(&exe, &command_line(args))
    }

    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String> {
        // a console, not a pipe or NUL (Rust's terminal test asks the console mode, as install.py did)
        if !io::stdin().is_terminal() {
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

    fn smart_app_control(&self) -> Option<u32> {
        if self.sandbox {
            return None;
        }
        win::registry_values(true, diagnose::SAC_KEY).into_iter().find(|(n, _)| n == diagnose::SAC_VALUE).and_then(|(_, v)| {
            match v {
                win::RegValue::Number(n) => Some(n),
                _ => None,
            }
        })
    }

    fn test_mode(&self) -> bool {
        self.sandbox
    }

    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32> {
        if self.sandbox {
            return Err(50); // ERROR_NOT_SUPPORTED: not in test mode
        }
        win::events(diagnose::CI_LOG, diagnose::CI_BLOCKED, diagnose::CI_LOOKED_AT)
    }
}

/// Runs `program` with `args` and extra environment variables, at most `timeout` (then kills it); stdin from NUL.
/// Adapted from DazBlenderMCP's `rust/src/installer.rs` `run`.
pub fn run(program: &str, args: &[String], envs: &[(String, String)], timeout: Duration) -> io::Result<Ran> {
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
            return Err(io::Error::new(io::ErrorKind::TimedOut, format!("超过 {} 秒没有结束", timeout.as_secs())));
        }
        std::thread::sleep(Duration::from_millis(20));
    };
    Ok(Ran { code: status.code(), stdout: out.join().unwrap_or_default(), stderr: err.join().unwrap_or_default() })
}

/// One argument quoted for a Windows command line, as programs built with Microsoft's C runtime (and Rust's) read it.
fn quote(arg: &str) -> String {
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

fn command_line(args: &[String]) -> String {
    args.iter().map(|a| quote(a)).collect::<Vec<_>>().join(" ")
}

/// The exit code of a hidden command given a path that is not the plugin DLL: ERROR_INVALID_PARAMETER.
pub const NOT_THE_DLL: i32 = 87;

/// What this program does when [`World::elevate`] started it as administrator: copies or removes the plugin DLL, and
/// only a file of that name. None when `argv` is not one of these hidden commands; else the exit code: 0, the Windows
/// error code of what failed (the starting program puts it in its message), or [`NOT_THE_DLL`].
pub fn elevated(argv: &[String]) -> Option<i32> {
    let dll = |p: &str| Path::new(p).file_name().is_some_and(|n| n.to_string_lossy().eq_ignore_ascii_case(DLL));
    let code = |done: io::Result<()>| done.map_or_else(|e| e.raw_os_error().filter(|&c| c != 0).unwrap_or(1), |()| 0);
    match argv {
        [command, src, dst] if command == COPY_PLUGIN => {
            Some(if dll(src) && dll(dst) { code(copyfile(Path::new(src), Path::new(dst))) } else { NOT_THE_DLL })
        }
        [command, dst] if command == REMOVE_PLUGIN => {
            Some(if dll(dst) { code(force_remove(Path::new(dst))) } else { NOT_THE_DLL })
        }
        _ => None,
    }
}

/// What the administrator process said, for a message: its exit code read as a Windows error.
fn child_said(code: u32) -> String {
    if code == 0 {
        "管理员进程报告成功".into()
    } else {
        format!("管理员进程：{}", io::Error::from_raw_os_error(code as i32))
    }
}

// ---- paths ----------------------------------------------------------------------------------------------------------

/// Python's os.path.normpath on Windows: forward slashes turned back, `.` and `..` and doubled separators folded.
/// Elsewhere the path as it is. From DazBlenderMCP's `rust/src/installer.rs`.
pub fn normpath(path: &str) -> String {
    if !cfg!(windows) {
        return path.to_string();
    }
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

/// Python's os.path.abspath.
pub fn abspath(path: &str) -> PathBuf {
    let full = std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path));
    PathBuf::from(normpath(&full.to_string_lossy()))
}

/// Python's os.path.normcase: on Windows lower case with backslashes.
fn normcase(path: &str) -> String {
    if cfg!(windows) { path.replace('/', "\\").to_lowercase() } else { path.to_string() }
}

/// Whether `folder` is `root` or inside it (case and slashes ignored on Windows). install.py compared the start of
/// the text, which also let `<root>2` through.
fn inside(folder: &str, root: &Path) -> bool {
    let sep = if cfg!(windows) { '\\' } else { '/' };
    let (folder, root) = (normcase(folder), normcase(&show(root)));
    let root = root.trim_end_matches(sep);
    folder == root || folder.strip_prefix(root).is_some_and(|rest| rest.starts_with(sep))
}

/// A recorded script name install.py and this program write: a file name, never a path to follow.
fn plain_name(name: &str) -> bool {
    !name.is_empty() && name != "." && name != ".." && !name.contains(['/', '\\', ':'])
}

fn sha256(path: &Path) -> Step<String> {
    sha256::file(path).at(path)
}

/// Python's shutil.copyfile: the contents only (not the times or attributes, as fs::copy would on Windows).
fn copyfile(src: &Path, dst: &Path) -> io::Result<()> {
    let mut from = fs::File::open(src)?;
    let mut to = fs::File::create(dst)?;
    io::copy(&mut from, &mut to)?;
    Ok(())
}

/// Removes a file, read-only too (as `del /f` did for install.py).
fn force_remove(path: &Path) -> io::Result<()> {
    if let Ok(meta) = fs::metadata(path)
        && meta.permissions().readonly()
    {
        let mut permissions = meta.permissions();
        #[allow(clippy::permissions_set_readonly_false)] // Windows: clears the read-only attribute only
        permissions.set_readonly(false);
        let _ = fs::set_permissions(path, permissions);
    }
    fs::remove_file(path)
}

/// The last 600 characters of what a program printed, or its exit code.
fn tail(r: &Ran) -> String {
    let text = format!("{}{}", r.stdout, r.stderr);
    let text = text.trim();
    if text.is_empty() {
        return format!("退出码 {}", r.code.map_or_else(|| "None".to_string(), |c| c.to_string()));
    }
    let count = text.chars().count();
    text.chars().skip(count.saturating_sub(600)).collect()
}

/// The version in the package's VERSION file, or None.
fn package_version(package: &Path) -> Option<String> {
    let text = fs::read_to_string(package.join("VERSION")).ok()?;
    let text = text.trim();
    (!text.is_empty()).then(|| text.to_string())
}

/// Python's truth value of a JSON value.
fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// Python's str() of a JSON value read from the record.
fn py_str(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => "None".into(),
        Some(Value::String(s)) => s.clone(),
        Some(other) => py_repr(other),
    }
}

/// Python's repr() of a JSON value (as install.py printed Blender's state in a message).
fn py_repr(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::Number(n) => n.to_string(),
        Value::String(s) => {
            let q = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
            let mut out = String::from(q);
            for c in s.chars() {
                match c {
                    '\\' => out.push_str("\\\\"),
                    '\n' => out.push_str("\\n"),
                    '\r' => out.push_str("\\r"),
                    '\t' => out.push_str("\\t"),
                    c if c == q => {
                        out.push('\\');
                        out.push(c);
                    }
                    c => out.push(c),
                }
            }
            out.push(q);
            out
        }
        Value::Array(a) => format!("[{}]", a.iter().map(py_repr).collect::<Vec<_>>().join(", ")),
        Value::Object(m) => format!(
            "{{{}}}",
            m.iter().map(|(k, v)| format!("{}: {}", py_repr(&Value::from(k.as_str())), py_repr(v))).collect::<Vec<_>>().join(", ")
        ),
    }
}

// ---- where things are -----------------------------------------------------------------------------------------------

/// Where things are: tests redirect every part that reaches outside.
pub struct Env<'w> {
    pub world: &'w dyn World,
    /// --data was given (tests): every step must be redirected, or it is refused
    pub sandbox: bool,
    pub data: PathBuf,
    pub program_files: PathBuf,
    pub content_dir: Option<PathBuf>,
    pub daz_plugins: Option<PathBuf>,
    /// --appdata (tests): the folder standing for %APPDATA%, where Daz Studio's log is
    pub appdata: Option<PathBuf>,
    /// the environment variables in [`VARS`]; tests give their own
    pub vars: BTreeMap<String, String>,
}

/// [`VARS`] as this process has them.
pub fn process_vars() -> BTreeMap<String, String> {
    VARS.iter()
        .filter_map(|name| std::env::var_os(name).map(|v| (name.to_string(), v.to_string_lossy().into_owned())))
        .collect()
}

impl<'w> Env<'w> {
    pub fn new(world: &'w dyn World, vars: BTreeMap<String, String>, args: &Args) -> Env<'w> {
        let given = |v: &Option<String>| v.as_deref().filter(|s| !s.is_empty()).map(abspath);
        let mut env = Env {
            world,
            sandbox: args.data.is_some(),
            data: PathBuf::new(),
            program_files: PathBuf::new(),
            content_dir: given(&args.content_dir),
            daz_plugins: given(&args.daz_plugins),
            appdata: given(&args.appdata),
            vars,
        };
        let local = env.var("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(|| env.home().join("AppData").join("Local"));
        env.data = given(&args.data).unwrap_or_else(|| local.join(NAME));
        env.program_files = PathBuf::from(
            args.program_files
                .clone()
                .filter(|p| !p.is_empty())
                .or_else(|| env.vars.get("ProgramFiles").cloned())
                .unwrap_or_else(|| r"C:\Program Files".into()),
        );
        env
    }

    /// An environment variable of [`VARS`], when set and not empty.
    fn var(&self, name: &str) -> Option<&str> {
        self.vars.get(name).map(String::as_str).filter(|v| !v.is_empty())
    }

    /// `~`: %USERPROFILE%.
    fn home(&self) -> PathBuf {
        PathBuf::from(self.var("USERPROFILE").unwrap_or("~"))
    }

    /// The environment changes for one Blender version. In tests BLENDER_USER_RESOURCES stands for the folder that
    /// holds one profile per version (as %APPDATA%\Blender Foundation\Blender does), so each version keeps its own.
    fn blender_environ(&self, v: (u32, u32)) -> Step<Vec<(String, String)>> {
        match self.var("BLENDER_USER_RESOURCES") {
            Some(res) if self.sandbox => {
                let folder = Path::new(res).join(format!("{}.{}", v.0, v.1));
                // while it is missing Blender loads the user's real preferences
                fs::create_dir_all(&folder).at(&folder)?;
                Ok(vec![("BLENDER_USER_RESOURCES".into(), show(&folder))])
            }
            _ => Ok(Vec::new()),
        }
    }
}

// ---- guards: each one keeps a step away from something it must not touch --------------------------------------------

fn guard_content_redirected(env: &Env) -> Step<()> {
    if env.sandbox && env.content_dir.is_none() {
        return refused("测试模式（--data）下要同时给 --content-dir，否则会装进真实的 DAZ 内容目录");
    }
    Ok(())
}

fn guard_plugins_redirected(env: &Env) -> Step<()> {
    if env.sandbox && env.daz_plugins.is_none() {
        return refused("测试模式（--data）下要同时给 --daz-plugins，否则会装进真实的 DAZ Studio");
    }
    Ok(())
}

fn guard_blender_redirected(env: &Env) -> Step<()> {
    if env.sandbox && env.var("BLENDER_USER_RESOURCES").is_none() {
        return refused("测试模式（--data）下要同时设 BLENDER_USER_RESOURCES，否则会装进真实的 Blender 配置");
    }
    Ok(())
}

fn guard_daz_closed(env: &Env) -> Step<()> {
    if env.world.processes().contains("dazstudio.exe") {
        return skipped("DAZ Studio 正开着：关掉所有 DAZ Studio 后再运行一次");
    }
    Ok(())
}

/// After the plugin DLL could not be replaced or removed: a Daz Studio that started after [`guard_daz_closed`] looked
/// (while the UAC prompt was up, a sibling project's isolated test instance too) has it loaded, and a loaded DLL refuses
/// both, to an administrator as well (access denied, as when rights are missing). Then the step is left for later.
fn guard_daz_closed_since(env: &Env) -> Step<()> {
    guard_daz_closed(env)
}

fn guard_blender_closed(env: &Env) -> Step<()> {
    if env.world.processes().contains("blender.exe") {
        return skipped("Blender 正开着（它退出时会写回偏好设置）：关掉所有 Blender 后再运行一次");
    }
    Ok(())
}

// ---- the record -----------------------------------------------------------------------------------------------------

pub fn record_path(env: &Env) -> PathBuf {
    env.data.join("install.json")
}

/// The record, or an empty one when it is missing or not a JSON object.
pub fn read_record(env: &Env) -> Map<String, Value> {
    match fs::read_to_string(record_path(env)).ok().and_then(|t| serde_json::from_str(&t).ok()) {
        Some(Value::Object(record)) => record,
        _ => Map::new(),
    }
}

/// The record's text as install.py wrote it, `json.dump(record, ensure_ascii=False, indent=1)`: one space per level,
/// `": "` after a key, `","` at the end of a line, `{}` and `[]` when empty, no newline at the end.
pub fn record_text(record: &Map<String, Value>) -> String {
    fn dump(value: &Value, depth: usize, out: &mut String) {
        let line = |out: &mut String, depth: usize| {
            out.push('\n');
            out.push_str(&" ".repeat(depth));
        };
        match value {
            Value::Object(map) if !map.is_empty() => {
                out.push('{');
                for (i, (key, v)) in map.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    line(out, depth + 1);
                    out.push_str(&Value::from(key.as_str()).to_string());
                    out.push_str(": ");
                    dump(v, depth + 1, out);
                }
                line(out, depth);
                out.push('}');
            }
            Value::Array(items) if !items.is_empty() => {
                out.push('[');
                for (i, v) in items.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    line(out, depth + 1);
                    dump(v, depth + 1, out);
                }
                line(out, depth);
                out.push(']');
            }
            other => out.push_str(&other.to_string()),
        }
    }
    let mut out = String::new();
    dump(&Value::Object(record.clone()), 0, &mut out);
    out
}

/// Writes the record through a .tmp file, as install.py did.
pub fn write_record(env: &Env, record: &Map<String, Value>) -> io::Result<()> {
    fs::create_dir_all(&env.data)?;
    let path = record_path(env);
    let tmp = env.data.join("install.json.tmp");
    fs::write(&tmp, record_text(record))?;
    fs::rename(&tmp, &path)
}

// ---- Daz Studio: the scripts ----------------------------------------------------------------------------------------

/// Daz Studio's first content directory: the one the scripts go into.
fn content_dir(env: &Env) -> Step<PathBuf> {
    if let Some(dir) = &env.content_dir {
        return Ok(dir.clone());
    }
    guard_content_redirected(env)?;
    if let Some(first) = env.world.daz_settings().get("ContentDir0").filter(|v| !v.is_empty()) {
        return Ok(PathBuf::from(normpath(first)));
    }
    let public = env.var("PUBLIC").unwrap_or(r"C:\Users\Public");
    let defaults = [
        env.home().join("Documents").join("DAZ 3D").join("Studio").join("My Library"),
        Path::new(public).join("Documents").join("My DAZ 3D Library"),
    ];
    if let Some(dir) = defaults.into_iter().find(|d| d.is_dir()) {
        return Ok(dir);
    }
    skipped("没有找到 DAZ Studio 的内容目录（先运行一次 DAZ Studio）；也可以把发布包的 Content 文件夹手动复制进一个内容目录")
}

/// (file name, sha256) of each file of the package's Content/Scripts/Ropeway, by name.
fn package_scripts(package: &Path) -> Step<Vec<(String, String)>> {
    let folder = package.join("Content").join(scripts_rel());
    if !folder.is_dir() {
        return refused(format!("发布包里没有 {}", show(&Path::new("Content").join(scripts_rel()))));
    }
    let mut names = Vec::new();
    for entry in fs::read_dir(&folder).at(&folder)? {
        let entry = entry.at(&folder)?;
        if entry.path().is_file() {
            names.push(entry.file_name().to_string_lossy().into_owned());
        }
    }
    names.sort();
    names.into_iter().map(|name| Ok((name.clone(), sha256(&folder.join(&name))?))).collect()
}

/// One recorded install of the scripts: its folder and (file name, sha256) of the files put there, in record order.
struct Scripts {
    folder: String,
    files: Vec<(String, String)>,
}

fn scripts_entry(value: &Value) -> Step<Scripts> {
    let Some(folder) = value.get("folder").and_then(Value::as_str) else {
        return refused("安装记录坏了：有一条脚本记录没有 folder");
    };
    let files = value
        .get("files")
        .and_then(Value::as_object)
        .map(|m| m.iter().map(|(k, v)| (k.clone(), v.as_str().unwrap_or_default().to_string())).collect())
        .unwrap_or_default();
    Ok(Scripts { folder: folder.to_string(), files })
}

fn install_scripts(env: &Env, package: &Path, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let files = package_scripts(package)?;
    let root = content_dir(env)?;
    guard_daz_closed(env)?;
    let dest = root.join(scripts_rel());
    fs::create_dir_all(&dest).at(&dest)?;
    let from = package.join("Content").join(scripts_rel());
    for (name, _) in &files {
        copyfile(&from.join(name), &dest.join(name)).at(&dest.join(name))?;
    }
    let mut wrong = Vec::new();
    for (name, digest) in &files {
        if sha256(&dest.join(name))? != *digest {
            wrong.push(name.as_str());
        }
    }
    if !wrong.is_empty() {
        return refused(format!("这些脚本没有复制好：{}", wrong.join(", ")));
    }
    let mut notes = vec![format!("{}（{} 个文件）", show(&dest), files.len())];
    let old = record.get("scripts").filter(|v| truthy(v)).cloned();
    if let Some(old) = old
        && let Some(folder) = old.get("folder").and_then(Value::as_str).filter(|f| !f.is_empty())
    {
        if normcase(folder) != normcase(&show(&dest)) {
            // an earlier install elsewhere: uninstall cleans it too
            let list = record.entry("old_scripts").or_insert_with(|| Value::Array(Vec::new()));
            if !list.is_array() {
                *list = Value::Array(Vec::new());
            }
            if let Value::Array(items) = list {
                items.push(old);
            }
        } else {
            // the release before, here: what only it had goes too, while unchanged (plan candidate 14). Names are
            // compared as Windows compares them, so a file the new release spells differently is not taken for one.
            let new: BTreeSet<String> = files.iter().map(|(n, _)| normcase(n)).collect();
            let gone: Vec<(String, String)> =
                scripts_entry(&old)?.files.into_iter().filter(|(n, _)| !new.contains(&normcase(n))).collect();
            let (removed, kept) = remove_files(&dest, &gone)?;
            if !removed.is_empty() {
                notes.push(format!("删除上一版独有的 {} 个文件", removed.len()));
            }
            notes.extend(kept);
        }
    }
    let listed: Map<String, Value> = files.into_iter().map(|(n, d)| (n, Value::from(d))).collect();
    record.insert("scripts".into(), json!({"folder": show(&dest), "files": listed}));
    Ok(notes)
}

/// Removes the files of `files` under `folder` that are unchanged; (removed, notes on the ones kept).
fn remove_files(folder: &Path, files: &[(String, String)]) -> Step<(Vec<PathBuf>, Vec<String>)> {
    let mut files = files.to_vec();
    files.sort();
    let (mut removed, mut kept) = (Vec::new(), Vec::new());
    for (name, digest) in files {
        let path = folder.join(&name);
        if !plain_name(&name) || !path.is_file() {
            continue;
        }
        if sha256(&path)? != digest {
            kept.push(format!("{}（装好后被改过，留着）", show(&path)));
            continue;
        }
        fs::remove_file(&path).at(&path)?;
        removed.push(path);
    }
    Ok((removed, kept))
}

/// Removes the recorded files that are unchanged, then the folder when nothing else is in it; (removed, kept).
fn remove_scripts(entry: &Scripts) -> Step<(Vec<PathBuf>, Vec<String>)> {
    let folder = Path::new(&entry.folder);
    let (removed, mut kept) = remove_files(folder, &entry.files)?;
    if fs::remove_dir(folder).is_err() && folder.is_dir() && fs::read_dir(folder).is_ok_and(|mut d| d.next().is_some()) {
        kept.push(format!("{} 里还有别的文件，文件夹留着", entry.folder));
    }
    Ok((removed, kept))
}

fn uninstall_scripts(env: &Env, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let mut values: Vec<&Value> = record.get("scripts").into_iter().collect();
    if let Some(Value::Array(old)) = record.get("old_scripts") {
        values.extend(old);
    }
    let entries: Vec<Scripts> = values.into_iter().filter(|v| truthy(v)).map(scripts_entry).collect::<Step<_>>()?;
    if entries.is_empty() {
        return Ok(vec!["没有安装记录，没有删任何脚本".into()]);
    }
    match &env.content_dir {
        None => guard_content_redirected(env)?,
        Some(dir) => {
            if entries.iter().any(|e| !inside(&e.folder, dir)) {
                return refused(format!("安装记录里的脚本文件夹不在 {} 下，没有删除", show(dir)));
            }
        }
    }
    guard_daz_closed(env)?;
    let mut notes = Vec::new();
    for e in &entries {
        let (removed, kept) = remove_scripts(e)?;
        notes.push(format!("删除 {} 个文件（{}）", removed.len(), e.folder));
        notes.extend(kept);
    }
    record.shift_remove("scripts");
    record.shift_remove("old_scripts");
    Ok(notes)
}

// ---- Daz Studio: the plugin -----------------------------------------------------------------------------------------

fn daz_plugins(env: &Env) -> Step<PathBuf> {
    if let Some(dir) = &env.daz_plugins {
        return Ok(dir.clone());
    }
    guard_plugins_redirected(env)?;
    let root = match env.world.daz_settings().get("InstallPath-64").filter(|v| !v.is_empty()) {
        Some(path) => path.clone(),
        None => show(&env.program_files.join("DAZ 3D").join("DAZStudio6")),
    };
    let root = PathBuf::from(normpath(&root));
    if !root.join("DAZStudio.exe").is_file() {
        return skipped(format!("没有找到 DAZ Studio 6（{}）", show(&root)));
    }
    Ok(root.join("plugins"))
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

/// Runs a hidden command as administrator; `what` names the outcome in the refusal ("装上", "删掉"). Its exit code
/// (the result itself is checked on disk).
fn elevate(env: &Env, args: &[String], what: &str) -> Step<u32> {
    match env.world.elevate(args) {
        Ok(Some(code)) => Ok(code),
        Ok(None) => refused(format!("没有得到管理员权限（UAC 被拒绝），插件没有{what}")),
        Err(code) => refused(format!(
            "没能请求管理员权限（{}），插件没有{what}",
            io::Error::from_raw_os_error(code as i32)
        )),
    }
}

fn install_plugin(env: &Env, package: &Path, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let src = package.join("daz").join(DLL);
    if !src.is_file() {
        return refused(format!("发布包里没有 {}", show(&Path::new("daz").join(DLL))));
    }
    let plugins = daz_plugins(env)?;
    if let Some((what, next)) = old_plugins(&plugins) {
        return refused(format!("{what}：{next}"));
    }
    let dst = plugins.join(DLL);
    record.insert("plugin".into(), Value::from(show(&dst)));
    if dst.is_file() && sha256(&dst)? == sha256(&src)? {
        return Ok(vec![format!("{} 已是这个版本", show(&dst))]);
    }
    guard_daz_closed(env)?;
    let child = match copyfile(&src, &dst) {
        Ok(()) => None,
        Err(e) if e.kind() == io::ErrorKind::PermissionDenied => {
            Some(elevate(env, &[COPY_PLUGIN.into(), show(&src), show(&dst)], "装上")?)
        }
        Err(e) => {
            guard_daz_closed_since(env)?;
            return Err(os_error(&e, &dst));
        }
    };
    if !dst.is_file() || sha256(&dst)? != sha256(&src)? {
        guard_daz_closed_since(env)?;
        let why = child.map(|c| format!("（{}）", child_said(c))).unwrap_or_default();
        return refused(format!("插件没有复制到 {}{why}", show(&dst)));
    }
    Ok(vec![format!("{}（DAZ Studio 下次启动时加载）", show(&dst))])
}

fn uninstall_plugin(env: &Env, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let plugins = daz_plugins(env)?;
    let dst = plugins.join(DLL);
    let old = old_plugins(&plugins).map(|(what, _)| format!("{what}；它要用当初装它的那个发布包的 uninstall.cmd 卸掉"));
    if !dst.is_file() {
        record.shift_remove("plugin");
        return Ok(old.into_iter().collect());
    }
    guard_daz_closed(env)?;
    let child = match fs::remove_file(&dst) {
        Ok(()) => None,
        Err(e) if e.kind() == io::ErrorKind::PermissionDenied => Some(elevate(env, &[REMOVE_PLUGIN.into(), show(&dst)], "删掉")?),
        Err(e) => return Err(os_error(&e, &dst)),
    };
    if dst.is_file() {
        guard_daz_closed_since(env)?;
        let why = child.map(|c| format!("（{}）", child_said(c))).unwrap_or_default();
        return refused(format!("{} 没有删掉{why}", show(&dst)));
    }
    record.shift_remove("plugin");
    let shared = "DazBlenderMCP 用的也是这个插件：还要用它时，重新运行它的 install.cmd".to_string();
    Ok([show(&dst), shared].into_iter().chain(old).collect())
}

// ---- Blender --------------------------------------------------------------------------------------------------------

/// The Python a Blender runs to say where its extensions are, whether ours is installed and enabled, and which of the
/// ones it replaced are enabled.
fn blender_state_expr() -> String {
    state_expr("")
}

/// The same, also saying whether the extension is loaded (its module imported at startup: not when its compiled module
/// was blocked), for `diagnose` (plan item 30).
fn blender_loaded_expr() -> String {
    state_expr(&format!("'loaded': bool(__import__('addon_utils').check('bl_ext.user_default.{EXT_ID}')[1]), "))
}

/// blender_state_expr with `extra` (keys of the printed dict) before 'installed'.
fn state_expr(extra: &str) -> String {
    let old = OLD_EXTENSIONS.map(|(id, _)| format!("'{id}'")).join(", ");
    format!(
        "import bpy, json, os; d = bpy.utils.user_resource('EXTENSIONS', path='user_default'); \
         print('FERRY-STATE ' + json.dumps({{'enabled': 'bl_ext.user_default.{EXT_ID}' in \
         bpy.context.preferences.addons, {extra}'installed': os.path.isfile(os.path.join(d, '{EXT_ID}', \
         'blender_manifest.toml')), 'folder': d, 'user_data': os.path.join(bpy.utils.user_resource('EXTENSIONS'), \
         '.user', 'user_default', '{EXT_ID}'), 'old': [i for i in ({old}) if 'bl_ext.user_default.' + i in \
         bpy.context.preferences.addons]}}))"
    )
}

/// (major, minor) from the version folder next to blender.exe, or None.
fn blender_version(exe: &Path) -> Option<(u32, u32)> {
    let folder = exe.parent()?;
    let version = |name: &str| {
        let (a, b) = name.split_once('.')?;
        let digits = |s: &str| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit());
        if digits(a) && digits(b) { Some((a.parse().ok()?, b.parse().ok()?)) } else { None }
    };
    fs::read_dir(folder)
        .ok()?
        .filter_map(Result::ok)
        .filter(|e| e.path().is_dir())
        .filter_map(|e| version(&e.file_name().to_string_lossy()))
        .max()
}

/// `<Program Files>\Blender Foundation\*\blender.exe`, as Python's glob finds them (not the hidden folders), sorted.
fn blenders_under(program_files: &Path) -> Vec<String> {
    let root = program_files.join("Blender Foundation");
    let mut found: Vec<String> = fs::read_dir(&root)
        .into_iter()
        .flatten()
        .filter_map(Result::ok)
        .filter(|e| !e.file_name().to_string_lossy().starts_with('.'))
        .map(|e| root.join(e.file_name()).join("blender.exe"))
        .filter(|exe| fs::symlink_metadata(exe).is_ok())
        .map(|exe| show(&exe))
        .collect();
    found.sort();
    found
}

/// [(version, blender.exe)], one per version from 5.2 on: the ones given, else those under Program Files. A version
/// found twice keeps the one in the folder named "Blender X.Y".
pub fn find_blenders(env: &Env, explicit: &[String]) -> Vec<((u32, u32), String)> {
    let exes = if explicit.is_empty() { blenders_under(&env.program_files) } else { explicit.to_vec() };
    let mut found: BTreeMap<(u32, u32), String> = BTreeMap::new();
    for exe in exes {
        let Some(v) = blender_version(Path::new(&exe)) else { continue };
        if v < MIN_BLENDER {
            continue;
        }
        let named = Path::new(&exe)
            .parent()
            .and_then(Path::file_name)
            .is_some_and(|n| n.to_string_lossy() == format!("Blender {}.{}", v.0, v.1));
        if !found.contains_key(&v) || named {
            found.insert(v, exe);
        }
    }
    found.into_iter().collect()
}

/// What a Blender says about our extension.
struct State {
    enabled: bool,
    loaded: bool,
    installed: bool,
    folder: String,
    user_data: String,
    /// the names of the extensions it replaced that are still enabled
    old: Vec<&'static str>,
    /// as install.py printed it in a message: Python's repr of the dict
    shown: String,
}

fn blender_state(env: &Env, v: (u32, u32), exe: &str) -> Step<State> {
    blender_state_by(env, v, exe, blender_state_expr())
}

/// The state, asked with `expr` (blender_state_expr or blender_loaded_expr; `loaded` is false without it).
fn blender_state_by(env: &Env, v: (u32, u32), exe: &str, expr: String) -> Step<State> {
    // without --factory-startup: the preferences say whether the extension is enabled
    let envs = env.blender_environ(v)?;
    let args = ["--background".to_string(), "--python-expr".into(), expr];
    let r = env.world.run(exe, &args, &envs, Duration::from_secs(180)).at(Path::new(exe))?;
    for line in r.stdout.lines() {
        if let Some(rest) = line.strip_prefix("FERRY-STATE ") {
            let state: Value = serde_json::from_str(rest).map_err(|e| Stop::Refused(format!("ValueError: {e}")))?;
            let flag = |k: &str| state.get(k).and_then(Value::as_bool).unwrap_or(false);
            let text = |k: &str| state.get(k).and_then(Value::as_str).unwrap_or_default().to_string();
            let old = |id: &str| state["old"].as_array().is_some_and(|ids| ids.iter().any(|i| i == id));
            return Ok(State {
                enabled: flag("enabled"),
                loaded: flag("loaded"),
                installed: flag("installed"),
                folder: text("folder"),
                user_data: text("user_data"),
                old: OLD_EXTENSIONS.iter().filter(|(id, _)| old(id)).map(|(_, name)| *name).collect(),
                shown: py_repr(&state),
            });
        }
    }
    refused(format!("读不到 Blender {}.{} 的扩展状态：{}", v.0, v.1, tail(&r)))
}

/// What to say while extensions ours replaced (`names`) are enabled in a Blender: what is wrong, and what to do.
fn old_extensions(names: &[&str]) -> (String, String) {
    let names = names.join("、");
    (
        format!("旧扩展 {names} 还启用着，Ropeway 扩展在它停用前不工作"),
        format!("在 Blender 的 编辑 > 偏好设置 > 扩展 里卸载 {names}，再重启 Blender"),
    )
}

/// The extension zips of the package (`blender\ropeway-*.zip`, case ignored as on Windows), sorted.
fn package_zips(package: &Path) -> Vec<PathBuf> {
    let folder = package.join("blender");
    let prefix = format!("{EXT_ID}-");
    let mut zips: Vec<PathBuf> = fs::read_dir(&folder)
        .into_iter()
        .flatten()
        .filter_map(Result::ok)
        .filter(|e| {
            let name = e.file_name().to_string_lossy().to_lowercase();
            name.starts_with(&prefix) && name.ends_with(".zip")
        })
        .map(|e| folder.join(e.file_name()))
        .collect();
    zips.sort();
    zips
}

fn install_blender(
    env: &Env,
    package: &Path,
    blenders: &[((u32, u32), String)],
    record: &mut Map<String, Value>,
) -> Step<Vec<String>> {
    guard_blender_redirected(env)?;
    let Some(zip) = package_zips(package).pop() else {
        return refused(format!("发布包里没有 {}", show(&Path::new("blender").join(format!("{EXT_ID}-*.zip")))));
    };
    if blenders.is_empty() {
        return skipped("没有找到 Blender 5.2 或更新的版本；装好 Blender 后再运行一次（或用 --blender 指定）");
    }
    guard_blender_closed(env)?;
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        let envs = env.blender_environ(*v)?;
        let args: Vec<String> = ["--background", "--command", "extension", "install-file", "-r", "user_default", "-e"]
            .into_iter()
            .map(String::from)
            .chain([show(&zip)])
            .collect();
        let r = env.world.run(exe, &args, &envs, Duration::from_secs(300)).at(Path::new(exe))?;
        // install-file can end with 0 after a failure: look for ourselves
        let state = blender_state(env, *v, exe)?;
        if !(state.installed && state.enabled) {
            return refused(format!("Blender {}.{} 没装上扩展（{}）：{}", v.0, v.1, state.shown, tail(&r)));
        }
        let list = record.entry("blenders").or_insert_with(|| Value::Array(Vec::new()));
        if !list.is_array() {
            *list = Value::Array(Vec::new());
        }
        if let Value::Array(items) = list
            && !items.iter().any(|i| i.as_str() == Some(exe))
        {
            items.push(Value::from(exe.as_str()));
        }
        notes.push(format!("Blender {}.{}：已安装并启用（{}）", v.0, v.1, state.folder));
        if !state.old.is_empty() {
            let (what, next) = old_extensions(&state.old);
            notes.push(format!("Blender {}.{}：{what}：{next}", v.0, v.1));
        }
    }
    Ok(notes)
}

fn uninstall_blender(env: &Env, blenders: &[((u32, u32), String)], record: &mut Map<String, Value>) -> Step<Vec<String>> {
    guard_blender_redirected(env)?;
    guard_blender_closed(env)?;
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        let mut state = blender_state(env, *v, exe)?;
        if state.installed {
            let envs = env.blender_environ(*v)?;
            let args: Vec<String> = ["--background", "--command", "extension", "remove"]
                .into_iter()
                .map(String::from)
                .chain([format!("user_default.{EXT_ID}")])
                .collect();
            let r = env.world.run(exe, &args, &envs, Duration::from_secs(300)).at(Path::new(exe))?;
            state = blender_state(env, *v, exe)?;
            if state.installed {
                return refused(format!("Blender {}.{} 的扩展没删掉：{}", v.0, v.1, tail(&r)));
            }
            notes.push(format!("Blender {}.{}：已删除", v.0, v.1));
        }
        let user_data = Path::new(&state.user_data);
        if !state.user_data.is_empty() && user_data.is_dir() {
            // the extension's own user data, if Blender left it
            fs::remove_dir_all(user_data).at(user_data)?;
            notes.push(format!("Blender {}.{}：删除扩展的用户数据 {}", v.0, v.1, state.user_data));
        }
    }
    if !notes.is_empty() {
        notes.push("DazBlenderMCP 用的也是这个扩展：还要用它时，重新运行它的 install.cmd".to_string());
    }
    record.shift_remove("blenders");
    Ok(notes)
}

// ---- the commands ---------------------------------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Ok,
    Skip,
    Fail,
}

/// The lines a command prints: ✓ done, – skipped, ✗ failed, each with its notes.
struct Report<'o> {
    out: &'o mut dyn Write,
    kinds: Vec<Kind>,
}

impl Report<'_> {
    fn add(&mut self, kind: Kind, title: &str, notes: &[String]) {
        let mark = match kind {
            Kind::Ok => "✓",
            Kind::Skip => "–",
            Kind::Fail => "✗",
        };
        let _ = writeln!(self.out, "{mark} {title}");
        for note in notes {
            let _ = writeln!(self.out, "    {note}");
        }
        self.kinds.push(kind);
    }

    fn step(&mut self, title: &str, result: Step<Vec<String>>) {
        match result {
            Ok(notes) => self.add(Kind::Ok, title, &notes),
            Err(Stop::Skipped(why)) => self.add(Kind::Skip, &format!("{title}：跳过。{why}"), &[]),
            Err(Stop::Refused(why)) => self.add(Kind::Fail, &format!("{title}：没有完成。{why}"), &[]),
        }
    }

    fn count(&self, kind: Kind) -> usize {
        self.kinds.iter().filter(|k| **k == kind).count()
    }

    /// The closing line; 1 when a step failed.
    fn finish(&mut self, what: &str) -> u8 {
        let (failed, skipped) = (self.count(Kind::Fail), self.count(Kind::Skip));
        let line = if failed > 0 {
            format!("{what}有 {failed} 步没有完成，见上面的 ✗。")
        } else if skipped > 0 {
            format!("{what}完成，有 {skipped} 步跳过，见上面的 –；处理后再运行一次。")
        } else if what == "安装" {
            format!("{what}完成。重开 DAZ Studio 和 Blender 后就能用（DAZ：File > Send To；Blender：3D 视图侧栏 > Daz）。")
        } else {
            format!("{what}完成。")
        };
        let _ = writeln!(self.out, "{line}");
        u8::from(failed > 0)
    }
}

/// The steps to do: all but those --skip names. Err(the message) for a name it does not know (exit code 1).
fn chosen(skip: &Option<String>) -> Result<Vec<&'static str>, String> {
    let skip: BTreeSet<&str> = match skip.as_deref() {
        Some(s) if !s.is_empty() => s.split(',').collect(),
        _ => BTreeSet::new(),
    };
    let unknown: Vec<&str> = skip.iter().copied().filter(|s| !STEPS.contains(s)).collect();
    if !unknown.is_empty() {
        return Err(format!("--skip 只认 {}，不认识：{}", STEPS.join(","), unknown.join(",")));
    }
    Ok(STEPS.into_iter().filter(|s| !skip.contains(s)).collect())
}

pub fn install(env: &Env, args: &Args, package: &Path, out: &mut dyn Write) -> Result<u8, String> {
    let steps = chosen(&args.skip)?;
    let has = |s: &str| steps.contains(&s);
    let version = package_version(package).unwrap_or_else(|| "?".into());
    let blenders = if has("blender") { find_blenders(env, &args.blender) } else { Vec::new() };
    let _ = writeln!(out, "{NAME} {version} 安装");
    if has("scripts") {
        let _ = writeln!(out, "  DAZ 脚本：复制进 DAZ Studio 的第一个内容目录的 Scripts\\Ropeway");
    }
    if has("plugin") {
        let _ = writeln!(out, "  DAZ 插件：复制进 DAZ Studio 的 plugins 文件夹（需要时会弹出 UAC）");
    }
    if has("blender") {
        let versions: Vec<String> = blenders.iter().map(|((a, b), _)| format!("{a}.{b}")).collect();
        let found = if versions.is_empty() { "（没找到 Blender 5.2+）".to_string() } else { versions.join("、") };
        let _ = writeln!(out, "  Blender 扩展装到：{found}");
    }
    if !args.yes
        && let Some(answer) = env.world.ask(out, "继续吗？[Y/n] ")
        && !matches!(answer.trim().to_lowercase().as_str(), "" | "y" | "yes" | "是")
    {
        let _ = writeln!(out, "没有做任何改动。");
        return Ok(1);
    }
    let mut record = read_record(env);
    let mut report = Report { out, kinds: Vec::new() };
    if has("scripts") {
        report.step("DAZ 脚本", install_scripts(env, package, &mut record));
    }
    if has("plugin") {
        report.step("DAZ 插件", install_plugin(env, package, &mut record));
    }
    if has("blender") {
        report.step("Blender 扩展", install_blender(env, package, &blenders, &mut record));
    }
    record.insert("version".into(), Value::from(version));
    // the local time as install.py wrote it, %Y-%m-%d %H:%M:%S (status prints it as it is)
    let (y, mo, d, h, mi, s) = win::local_time();
    record.insert("installed".into(), Value::from(format!("{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}")));
    if let Err(e) = write_record(env, &record) {
        let _ = writeln!(report.out, "✗ 安装记录没有写好：{}", os_error_text(&e, &record_path(env)));
        return Ok(1);
    }
    Ok(report.finish("安装"))
}

fn os_error_text(e: &io::Error, path: &Path) -> String {
    match os_error(e, path) {
        Stop::Refused(text) | Stop::Skipped(text) => text,
    }
}

pub fn uninstall(env: &Env, args: &Args, out: &mut dyn Write) -> Result<u8, String> {
    let steps = chosen(&args.skip)?;
    let mut record = read_record(env);
    let mut report = Report { out, kinds: Vec::new() };
    if steps.contains(&"scripts") {
        report.step("DAZ 脚本", uninstall_scripts(env, &mut record));
    }
    if steps.contains(&"plugin") {
        report.step("DAZ 插件", uninstall_plugin(env, &mut record));
    }
    if steps.contains(&"blender") {
        let recorded: Vec<String> = match record.get("blenders") {
            Some(Value::Array(items)) => items.iter().filter_map(Value::as_str).map(String::from).collect(),
            _ => Vec::new(),
        };
        let blenders = find_blenders(env, if args.blender.is_empty() { &recorded } else { &args.blender });
        report.step("Blender 扩展", uninstall_blender(env, &blenders, &mut record));
    }
    let left = ["scripts", "old_scripts", "plugin", "blenders"].iter().any(|k| record.contains_key(*k));
    let done = if left {
        write_record(env, &record).map_err(|e| os_error_text(&e, &record_path(env)))
    } else if env.data.is_dir() {
        fs::remove_dir_all(&env.data).map_err(|e| os_error_text(&e, &env.data))
    } else {
        Ok(())
    };
    if let Err(text) = done {
        let _ = writeln!(report.out, "✗ 安装记录没有更新好：{text}");
        return Ok(1);
    }
    Ok(report.finish("卸载"))
}

pub fn status(env: &Env, args: &Args, package: &Path, out: &mut dyn Write) -> u8 {
    let record = read_record(env);
    if record.is_empty() {
        let _ = writeln!(out, "安装记录：没有");
    } else {
        let _ = writeln!(
            out,
            "安装记录：{}，版本 {}，{}",
            show(&record_path(env)),
            py_str(record.get("version")),
            py_str(record.get("installed"))
        );
    }
    match record.get("scripts").filter(|v| truthy(v)).map(scripts_entry) {
        Some(Ok(scripts)) => {
            let folder = Path::new(&scripts.folder);
            let present: Vec<&(String, String)> = scripts.files.iter().filter(|(n, _)| folder.join(n).is_file()).collect();
            let changed: Vec<&str> = present
                .iter()
                .filter(|(n, d)| sha256::file(&folder.join(n)).ok().as_ref() != Some(d))
                .map(|(n, _)| n.as_str())
                .collect();
            let changed = if changed.is_empty() { String::new() } else { format!("，改过的：{}", changed.join(", ")) };
            let _ = writeln!(
                out,
                "DAZ 脚本：{}，{}/{} 个文件在{changed}",
                scripts.folder,
                present.len(),
                scripts.files.len()
            );
        }
        Some(Err(Stop::Refused(why) | Stop::Skipped(why))) => {
            let _ = writeln!(out, "DAZ 脚本：{why}");
        }
        None => {
            let _ = writeln!(out, "DAZ 脚本：没有安装记录");
        }
    }
    match daz_plugins(env) {
        Ok(plugins) => {
            let (dst, src) = (plugins.join(DLL), package.join("daz").join(DLL));
            let same = src.is_file()
                && dst.is_file()
                && matches!((sha256::file(&dst), sha256::file(&src)), (Ok(a), Ok(b)) if a == b);
            let _ = writeln!(
                out,
                "DAZ 插件：{}（{}）{}",
                if dst.is_file() { "已安装" } else { "没有安装" },
                show(&dst),
                if same { "，与发布包里的相同" } else { "" }
            );
            if let Some((what, next)) = old_plugins(&plugins) {
                let _ = writeln!(out, "DAZ 插件：{what}：{next}");
            }
        }
        Err(Stop::Refused(why) | Stop::Skipped(why)) => {
            let _ = writeln!(out, "DAZ 插件：{why}");
        }
    }
    match guard_blender_redirected(env) {
        Err(Stop::Refused(why) | Stop::Skipped(why)) => {
            let _ = writeln!(out, "Blender：{why}");
        }
        Ok(()) => {
            let blenders = find_blenders(env, &args.blender);
            if blenders.is_empty() {
                let _ = writeln!(out, "Blender：没找到 5.2 或更新的版本");
            }
            for (v, exe) in &blenders {
                let text = match blender_state(env, *v, exe) {
                    Ok(s) if s.installed && s.enabled && !s.old.is_empty() => {
                        let (what, next) = old_extensions(&s.old);
                        format!("已安装并启用，但{what}：{next}")
                    }
                    Ok(s) if s.installed && s.enabled => "已安装并启用".to_string(),
                    Ok(s) if s.installed => "已安装、没启用".to_string(),
                    Ok(_) => "没有安装".to_string(),
                    Err(Stop::Refused(why) | Stop::Skipped(why)) => why,
                };
                let _ = writeln!(out, "Blender {}.{}：{text}", v.0, v.1);
            }
        }
    }
    0
}

// ---- the command line -----------------------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub enum Action {
    #[default]
    Install,
    Uninstall,
    Status,
    Diagnose,
}

#[derive(Debug, Default)]
pub struct Args {
    pub action: Action,
    pub skip: Option<String>,
    pub blender: Vec<String>,
    pub package: Option<String>,
    pub yes: bool,
    // tests only: keep everything inside temporary folders
    pub data: Option<String>,
    pub content_dir: Option<String>,
    pub daz_plugins: Option<String>,
    pub program_files: Option<String>,
    pub appdata: Option<String>,
}

/// Why the command line was not run: help asked for, or an error (exit code 2).
#[derive(Debug, PartialEq)]
pub enum ParseStop {
    Help,
    Usage(String),
}

pub const USAGE: &str = "用法：ferry-install.exe [install|uninstall|status|diagnose] [--skip 步骤] [--blender blender.exe] \
                         [--package 文件夹] [--yes]";

pub const HELP: &str = "用法：ferry-install.exe [install|uninstall|status|diagnose] [--skip 步骤] [--blender blender.exe] \
[--package 文件夹] [--yes]

Ferry 的安装、卸载、状态和诊断。

  install|uninstall|status|diagnose
                            要做的事（默认 install）；diagnose 只读，查出装不上或用不了的原因
  --skip 步骤               跳过这些步骤，逗号分隔：scripts,plugin,blender
  --blender blender.exe     只处理这个 blender.exe（可写多次）
  --package 文件夹          发布包文件夹（默认：ferry-install.exe 所在的文件夹）
  --yes                     不问，直接做
  -h, --help                显示这段说明
";

/// The command line as install.py's argparse read it: one action anywhere (default install), `--name value` or
/// `--name=value`, `--yes`; --data, --content-dir, --daz-plugins, --program-files and --appdata for tests, not in the
/// help.
pub fn parse(argv: &[String]) -> Result<Args, ParseStop> {
    const VALUED: [&str; 8] =
        ["--skip", "--blender", "--package", "--data", "--content-dir", "--daz-plugins", "--program-files", "--appdata"];
    let usage = |text: String| Err(ParseStop::Usage(text));
    let mut args = Args::default();
    let mut action = None;
    let mut rest = argv.iter();
    let mut positional_only = false;
    while let Some(arg) = rest.next() {
        if !positional_only && arg.starts_with('-') && arg.len() > 1 {
            if arg == "--" {
                positional_only = true;
                continue;
            }
            if arg == "-h" || arg == "--help" {
                return Err(ParseStop::Help);
            }
            let (name, inline) = match arg.split_once('=') {
                Some((name, value)) => (name, Some(value.to_string())),
                None => (arg.as_str(), None),
            };
            if name == "--yes" && inline.is_none() {
                args.yes = true;
                continue;
            }
            if !VALUED.contains(&name) {
                return usage(format!("不认识的参数：{arg}"));
            }
            let value = match inline {
                Some(v) => v,
                None => match rest.next() {
                    Some(v) if !(v.starts_with('-') && v.len() > 1) => v.clone(),
                    _ => return usage(format!("{name} 后面要跟一个值")),
                },
            };
            match name {
                "--skip" => args.skip = Some(value),
                "--blender" => args.blender.push(value),
                "--package" => args.package = Some(value),
                "--data" => args.data = Some(value),
                "--content-dir" => args.content_dir = Some(value),
                "--daz-plugins" => args.daz_plugins = Some(value),
                "--appdata" => args.appdata = Some(value),
                _ => args.program_files = Some(value),
            }
            continue;
        }
        if action.is_some() {
            return usage(format!("不认识的参数：{arg}"));
        }
        action = Some(match arg.as_str() {
            "install" => Action::Install,
            "uninstall" => Action::Uninstall,
            "status" => Action::Status,
            "diagnose" => Action::Diagnose,
            _ => return usage(format!("要做的事只能是 install、uninstall、status 或 diagnose，不认识：{arg}")),
        });
    }
    args.action = action.unwrap_or_default();
    Ok(args)
}

pub mod diagnose;

#[cfg(test)]
mod tests;
