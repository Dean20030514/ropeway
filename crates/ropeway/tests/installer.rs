// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The installer in ropeway.exe (plan item 30.2, root plan item 72): `ropeway install|uninstall|status` and the program
//! without arguments, driven from outside, in temporary homes whose paths have spaces and Chinese. Claude Code is a
//! stand-in `claude.cmd` on PATH (it runs this test program's `stub_claude`), so the JSON the exe hands to a batch file
//! goes through cmd.exe as it would to the real npm shim. No Blender, no Daz Studio: Blender's state comes from
//! `--test-blender-state`, running processes from `--test-running`, a running Claude desktop from `--test-desktop`,
//! Windows' Code Integrity block events from `--test-ci-events`; Claude desktop's folders are under the temporary
//! home's AppData. The steps themselves are tested in crates/installer. Ported from tests/test_installer.py (plan item
//! 37).

mod common;

use common::{EXE, Fake, TempDir, VERSION, fake};
use dazblender_mailbox::listener::Listener;
use dazblender_mailbox::mailbox;
use serde_json::{Map, Value, json};
use std::ffi::{OsStr, OsString};
use std::fs::{self, FileTimes, OpenOptions};
use std::io::{Read, Write};
use std::panic::AssertUnwindSafe;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const BEGIN: &str = "# >>> Ropeway: written by its installer, removed by its uninstaller";
const END: &str = "# <<< Ropeway";
const DLL: &str = "dsp_Ropeway.dll";
const OLD_DLLS: [&str; 2] = ["dsp_DazBlenderBridge.dll", "dsp_DazBlenderMCP.dll"];
const NAMES: [&str; 2] = ["daz", "blender"];
const HOME_PREFIX: &str = "ropeway 安装 ";
/// What claude.cmd sets for `stub_claude`: the folder of claude.cmd, where it logs the calls.
const STUB: &str = "ROPEWAY_STUB_CLAUDE";

fn scripts_folder(content: &Path) -> PathBuf {
    content.join("Scripts").join("Ropeway")
}

fn read(path: &Path) -> String {
    fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, text).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

fn parse(text: &str) -> Value {
    serde_json::from_str(text).unwrap_or_else(|e| panic!("{e}: {text}"))
}

fn names_in(folder: &Path) -> Vec<String> {
    let mut names: Vec<String> =
        fs::read_dir(folder).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    names
}

fn ps(path: &Path) -> &str {
    path.to_str().expect("a Unicode path")
}

/// A new temporary folder, kept in `dirs` (removed when they are dropped).
fn temp(dirs: &mut Vec<TempDir>, prefix: &str) -> PathBuf {
    dirs.push(TempDir::new(prefix));
    dirs.last().unwrap().path().to_path_buf()
}

/// Set a file's access and modification times to `seconds` after 1970 (Python's os.utime).
fn utime(path: &Path, seconds: f64) {
    let t = UNIX_EPOCH + Duration::from_secs_f64(seconds);
    let file = OpenOptions::new().write(true).open(path).unwrap();
    file.set_times(FileTimes::new().set_accessed(t).set_modified(t)).unwrap();
}

fn now_s() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs_f64()
}

fn seconds_of(t: SystemTime) -> f64 {
    t.duration_since(UNIX_EPOCH).unwrap().as_secs_f64()
}

fn same_file(a: &Path, b: &Path) -> bool {
    fs::canonicalize(a).unwrap() == fs::canonicalize(b).unwrap()
}

// ---------------------------------------------------------------- dates (Python's time and datetime)

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let doy = (153 * ((m + 9) % 12) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn civil_from_days(z: i64) -> (i64, i64, i64) {
    let z = z + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + i64::from(m <= 2), m, d)
}

/// The local clock now: (year, month, day, hour, minute, second).
fn local_now() -> [i64; 6] {
    // SAFETY: a plain out parameter.
    let t = unsafe {
        let mut t = std::mem::zeroed();
        windows_sys::Win32::System::SystemInformation::GetLocalTime(&mut t);
        t
    };
    [t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond].map(i64::from)
}

/// How far the local clock is ahead of UTC, in whole minutes (as seconds).
fn local_offset_s() -> i64 {
    let [y, mo, d, h, mi, sec] = local_now();
    let local = days_from_civil(y, mo, d) * 86_400 + h * 3600 + mi * 60 + sec;
    ((local as f64 - now_s()) / 60.0).round() as i64 * 60
}

/// time.strftime("%Y%m%d"): today's local date.
fn today() -> String {
    let [y, m, d, ..] = local_now();
    format!("{y:04}{m:02}{d:02}")
}

/// time.strftime("%Y-%m-%d %H:%M", time.localtime(at)).
fn local_minute(at: f64) -> String {
    let t = at.floor() as i64 + local_offset_s();
    let (y, m, d) = civil_from_days(t.div_euclid(86_400));
    let secs = t.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}", secs / 3600, secs % 3600 / 60)
}

/// datetime.fromtimestamp(at, utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z": an event's SystemTime.
fn event_time(at: f64) -> String {
    let micros = (at * 1e6).round() as i64;
    let (secs, frac) = (micros.div_euclid(1_000_000), micros.rem_euclid(1_000_000));
    let (y, m, d) = civil_from_days(secs.div_euclid(86_400));
    let day = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}.{frac:06}0Z", day / 3600, day % 3600 / 60, day % 60)
}

// ---------------------------------------------------------------- the exe and its environment

/// The exe's version (`ropeway --version`).
fn version() -> String {
    let out = Command::new(EXE).arg("--version").output().unwrap();
    String::from_utf8(out.stdout).unwrap().split_whitespace().last().unwrap().to_string()
}

const CODEX: &str = r#"model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\Tools\node_repl.exe'
args = []

# the old Daz bridge
[mcp_servers.daz]
command = "uvx"
args = ["daz-mcp-server@0.10.0"]

[mcp_servers.daz.env]
DAZ_PORT = "18811"
"#;

const CODEX_WITHOUT_DAZ: &str = r#"model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\Tools\node_repl.exe'
args = []

# the old Daz bridge
"#;

const DSH: &str = r"# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

# DAZ Studio bridge through DazScriptServer.
- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        command: 'C:\Python314\Scripts\uvx.exe'
        args: [ 'daz-mcp-server@0.10.0' ]
";

const DSH_WITHOUT_DAZ: &str = "# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

";

/// Claude desktop's configuration: other settings and servers the installer keeps.
fn desktop_config() -> Value {
    json!({"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}},
        "preferences": {"menuBarEnabled": false, "名字": "张三"}})
}

/// Claude desktop's folder that it reads (the MSIX app's Claude-Data) and the package's older one.
fn desktop_folders(home: &Path) -> (PathBuf, PathBuf) {
    let local = home.join("AppData").join("Local");
    (local.join("Claude-Data").join("claude_pzs8sxrjxfjjc"),
        local.join("Packages").join("Claude_pzs8sxrjxfjjc").join("LocalCache").join("Roaming").join("Claude"))
}

/// claude.cmd's stand-in for the `claude` CLI: edits <CLAUDE_CONFIG_DIR>/.claude.json the way `claude mcp
/// add-json/remove -s user` does, and logs each call's arguments as it received them next to claude.cmd. It does
/// nothing unless claude.cmd started this test program for it (see `stub_bin`).
#[test]
fn stub_claude() {
    let Some(folder) = std::env::var_os(STUB) else { return };
    let args: Vec<String> = std::env::args().skip_while(|a| a != "--").skip(1).collect();
    let mut log = OpenOptions::new().create(true).append(true).open(Path::new(&folder).join("calls.jsonl")).unwrap();
    writeln!(log, "{}", serde_json::to_string(&args).unwrap()).unwrap();
    let path = Path::new(&std::env::var_os("CLAUDE_CONFIG_DIR").expect("CLAUDE_CONFIG_DIR")).join(".claude.json");
    let mut data = if path.exists() { parse(&read(&path)) } else { json!({}) };
    let servers = data.as_object_mut().unwrap().entry("mcpServers").or_insert_with(|| json!({}));
    let servers = servers.as_object_mut().unwrap();
    match args.get(..2) {
        Some([a, b]) if a == "mcp" && b == "add-json" => {
            servers.insert(args[2].clone(), parse(&args[3]));
        }
        Some([a, b]) if a == "mcp" && b == "remove" => {
            servers.shift_remove(&args[2]);
        }
        _ => {}
    }
    fs::write(&path, serde_json::to_string(&data).unwrap()).unwrap();
}

/// A PATH folder (ASCII: cmd.exe reads a batch file in the console's code page) holding claude.cmd, which runs this
/// test program's `stub_claude` with the arguments it got.
fn stub_bin(dirs: &mut Vec<TempDir>) -> PathBuf {
    let folder = temp(dirs, "ropeway-bin-");
    let me = std::env::current_exe().unwrap();
    assert!(ps(&me).is_ascii() && ps(&folder).is_ascii(), "claude.cmd needs ASCII paths: {}", me.display());
    let script = format!("@echo off\r\nset \"{STUB}=%~dp0\"\r\n\"{}\" --exact stub_claude --quiet -- %*\r\n", me.display());
    fs::write(folder.join("claude.cmd"), script).unwrap();
    folder
}

/// The exe's environment: no variable that would lead it to the user's real setup, PATH without the user's tools,
/// TEMP inside `home`.
#[derive(Clone)]
struct Env(Vec<(String, OsString)>);

const DROP: [&str; 8] = ["CODEX_HOME", "DSH_HOME", "ROPEWAY_MAILBOX", "DBMCP_MAILBOX", "DBB_MAILBOX", "CLAUDE_CONFIG_DIR",
    "BLENDER_USER_RESOURCES", "PATH"];

impl Env {
    fn with(mut self, key: &str, value: impl Into<OsString>) -> Env {
        self.0.push((key.to_string(), value.into()));
        self
    }

    fn command(&self, program: impl AsRef<OsStr>) -> Command {
        let mut command = Command::new(program);
        for key in DROP {
            command.env_remove(key); // case-insensitive on Windows, as Python's k.upper() was
        }
        command.envs(self.0.iter().map(|(k, v)| (k, v)));
        command
    }
}

fn environ(home: &Path, claude: Option<&Path>, blender: bool, path: &[&Path]) -> Env {
    let root = std::env::var_os("SystemRoot").map_or_else(|| PathBuf::from(r"C:\Windows"), PathBuf::from);
    let tmp = home.join("tmp");
    fs::create_dir_all(&tmp).unwrap();
    let mut parts: Vec<PathBuf> = path.iter().map(|p| p.to_path_buf()).collect();
    parts.extend([root.join("System32"), root]);
    let mut env = Env(Vec::new()).with("PATH", std::env::join_paths(parts).unwrap()).with("TEMP", &tmp).with("TMP", &tmp);
    if let Some(claude) = claude {
        env = env.with("CLAUDE_CONFIG_DIR", claude);
    }
    if blender {
        env = env.with("BLENDER_USER_RESOURCES", home.join("blender-profiles"));
    }
    env
}

/// (exit code, stdout, stderr) of `command`, with stdin from NUL, within `wait`.
fn finish(mut command: Command, wait: Duration) -> (i32, String, String) {
    command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = command.spawn().expect("starting the program");
    let (mut out, mut err) = (child.stdout.take().unwrap(), child.stderr.take().unwrap());
    let out = std::thread::spawn(move || {
        let mut b = Vec::new();
        let _ = out.read_to_end(&mut b);
        b
    });
    let err = std::thread::spawn(move || {
        let mut b = Vec::new();
        let _ = err.read_to_end(&mut b);
        b
    });
    let end = Instant::now() + wait;
    let status = loop {
        if let Some(status) = child.try_wait().unwrap() {
            break status;
        }
        if Instant::now() >= end {
            let _ = child.kill();
            let _ = child.wait();
            panic!("{command:?} did not end within {wait:?}");
        }
        std::thread::sleep(Duration::from_millis(10));
    };
    // stdout must be UTF-8 (the installer's); stderr may also hold cmd.exe's messages, in the console's code page
    let out = String::from_utf8(out.join().unwrap()).expect("UTF-8 output");
    (status.code().unwrap_or(-1), out, String::from_utf8_lossy(&err.join().unwrap()).into_owned())
}

/// (exit code, stdout, stderr) of the exe.
fn run<A: AsRef<OsStr>>(args: &[A], env: &Env) -> (i32, String, String) {
    let mut command = env.command(EXE);
    command.args(args);
    finish(command, Duration::from_secs(120))
}

fn a(x: impl AsRef<OsStr>) -> OsString {
    x.as_ref().to_os_string()
}

/// Start a registered server and return its answer to `initialize` (MCP 2025-11-25).
fn initialize(command: &Path, args: &[&str]) -> Value {
    let mut child = Command::new(command)
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("starting the registered server");
    let request = json!({"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t"}}});
    let mut stdin = child.stdin.take().unwrap();
    stdin.write_all(format!("{request}\n").as_bytes()).unwrap();
    drop(stdin);
    let mut stdout = child.stdout.take().unwrap();
    let reader = std::thread::spawn(move || {
        let mut b = Vec::new();
        let _ = stdout.read_to_end(&mut b);
        b
    });
    let end = Instant::now() + Duration::from_secs(30);
    while child.try_wait().unwrap().is_none() && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(10));
    }
    if child.try_wait().unwrap().is_none() {
        let _ = child.kill();
    }
    let _ = child.wait();
    let out = String::from_utf8(reader.join().unwrap()).unwrap();
    parse(out.lines().next().expect("an answer"))
}

/// The lines of the installer's dsh block that say what `name` starts.
fn dsh_lines(name: &str, command: &str, args: &[&str]) -> [String; 3] {
    let quoted: Vec<String> = args.iter().map(|a| format!("'{}'", a.replace('\'', "''"))).collect();
    [format!("        serverName: {name}"), format!("        command: '{command}'"),
        format!("        args: [{}]", quoted.join(", "))]
}

/// A TOML basic string (the spec's escapes for `"`, `\` and control characters).
fn toml_string(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c == '\u{7f}' => out.push_str(&format!("\\u{:04X}", c as u32)),
            c => out.push(c),
        }
    }
    out + "\""
}

/// Python's subTest: run `check` on every case, then fail naming the cases that failed (each one's panic message is
/// printed as it happens).
fn sub_tests<T>(cases: impl IntoIterator<Item = (String, T)>, mut check: impl FnMut(T)) {
    let mut failed = Vec::new();
    for (name, case) in cases {
        if std::panic::catch_unwind(AssertUnwindSafe(|| check(case))).is_err() {
            failed.push(name);
        }
    }
    assert!(failed.is_empty(), "failed: {failed:?}");
}

/// sub_tests for cases that share nothing, four at once (most of the time goes into the programs they start).
fn sub_tests_at_once<T: Send>(cases: Vec<(String, T)>, check: impl Fn(T) + Sync) {
    let queue = std::sync::Mutex::new(cases.into_iter());
    let next = || queue.lock().unwrap().next();
    let one_by_one = || sub_tests(std::iter::from_fn(next), |case| check(case));
    let passed = std::thread::scope(|s| {
        let threads: Vec<_> = (0..4).map(|_| s.spawn(one_by_one)).collect();
        threads.into_iter().map(|t| t.join().is_ok()).collect::<Vec<_>>()
    });
    assert_eq!(passed, [true; 4], "the cases that failed are named above");
}

// ---------------------------------------------------------------- the command line

#[test]
fn version_and_usage_errors() {
    let r = Command::new(EXE).arg("--version").output().unwrap();
    let stdout = String::from_utf8(r.stdout).unwrap();
    assert_eq!((r.status.code(), stdout.split_whitespace().next()), (Some(0), Some("ropeway")));
    // ^ropeway \d+\.\d+\.\d+
    let rest = stdout.trim().strip_prefix("ropeway ").unwrap_or_else(|| panic!("{stdout}"));
    let numbers: Vec<&str> = rest.splitn(3, '.').collect();
    let digits = |p: &str| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit());
    let lead = |p: &str| p.bytes().take_while(u8::is_ascii_digit).count() > 0;
    assert!(numbers.len() == 3 && digits(numbers[0]) && digits(numbers[1]) && lead(numbers[2]), "{stdout}");
    let mut dirs = Vec::new();
    let home = temp(&mut dirs, HOME_PREFIX);
    for (args, says) in [(vec!["status", "--nonsense"], "不认识的参数：--nonsense"),
        (vec!["status", "--skip"], "--skip 后面要跟一个值"),
        (vec!["install", "--skip", "nonsense"], "--skip 只认 server,clients,scripts,plugin,blender，不认识：nonsense"),
        (vec!["status", "--test-sac", "1"], "--test-* 要和 --home 一起用"),
        (vec!["status", "--test-desktop", "1"], "--test-* 要和 --home 一起用"),
        (vec!["status", "--test-ci-events", "x.json"], "--test-* 要和 --home 一起用")] {
        let (code, out, err) = run(&args, &environ(&home, None, true, &[]));
        assert_eq!(code, 2, "{args:?} {out} {err}");
        assert!(err.contains(says), "{args:?} {err}");
    }
    let (code, out, _) = run(&["install", "--help"], &environ(&home, None, true, &[]));
    assert_eq!(code, 0);
    assert!(out.contains("--skip 部分"), "{out}");
}

#[test]
fn stdin_from_nul_is_nobody_to_ask() {
    // Windows calls NUL a tty: the Python installer asked "继续吗" there and died on EOF (item 6 acceptance)
    let mut dirs = Vec::new();
    let home = temp(&mut dirs, HOME_PREFIX);
    let args = [a("install"), a("--home"), a(&home), a("--skip"), a("clients,scripts,plugin,blender"), a("--test-running"), a("")];
    let (code, out, err) = run(&args, &environ(&home, None, true, &[]));
    assert_eq!(code, 0, "{out}{err}");
    assert!(!out.contains("继续吗"), "{out}");
    assert!(home.join(".ropeway").join("server").join("ropeway.exe").is_file());
}

// ---------------------------------------------------------------- the program in its package

/// ropeway.exe in a package whose path has spaces and Chinese, as a user's Downloads folder might: the package is the
/// folder of the program that runs.
struct Unzipped {
    exe: PathBuf,
    home: PathBuf,
    env: Env,
    common: Vec<OsString>,
    _dirs: Vec<TempDir>,
}

impl Unzipped {
    fn new() -> Unzipped {
        let mut dirs = Vec::new();
        let exe = temp(&mut dirs, "下载 ").join("Ropeway 0.x").join("ropeway.exe");
        fs::create_dir_all(exe.parent().unwrap()).unwrap();
        fs::copy(EXE, &exe).unwrap();
        let home = temp(&mut dirs, HOME_PREFIX);
        let env = environ(&home, None, true, &[]);
        let pf = temp(&mut dirs, HOME_PREFIX); // no Blender in it
        let common = vec![a("--home"), a(&home), a("--program-files"), a(&pf), a("--test-running"), a("")];
        Unzipped { exe, home, env, common, _dirs: dirs }
    }

    fn run(&self, args: &[&str]) -> (i32, String) {
        let mut command = self.env.command(&self.exe);
        command.args(args).args(if args.is_empty() { &[] } else { self.common.as_slice() });
        let (code, out, err) = finish(command, Duration::from_secs(120));
        (code, out + &err)
    }
}

#[test]
fn the_program_installs_itself_from_its_package() {
    let t = Unzipped::new();
    let installed = t.home.join(".ropeway").join("server").join("ropeway.exe");
    let server_only = ["--skip", "clients,scripts,plugin,blender"];
    let (code, out) = t.run(&["install", "--yes", server_only[0], server_only[1]]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("安装完成。"), "{out}");
    assert!(installed.is_file());
    for name in ["status", "diagnose"] {
        let (_, out) = t.run(&[name]);
        assert!(out.contains("检查：只读，不改任何东西。"), "{name} {out}");
        assert!(out.contains("与发布包里的相同"), "{name} {out}"); // the package is the folder of the exe that ran
    }
    let (code, out) = t.run(&["uninstall", "--content-dir", ps(&t.home), "--daz-plugins", ps(&t.home)]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("卸载完成。"), "{out}");
    assert!(!installed.exists());
}

#[test]
fn started_from_inside_the_zip_it_says_to_unzip() {
    // Explorer unpacks only the file that is opened: no Content, daz or blender beside it
    let t = Unzipped::new();
    let (code, out) = t.run(&["install", "--yes"]);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("先把整个 zip 解压出来，再双击解压出来的 ropeway.exe"), "{out}");
    assert_eq!(names_in(&t.home), ["tmp"]);
}

#[test]
fn without_arguments_and_without_a_console_there_is_no_menu() {
    // a double click has a console of its own (the acceptance `install` starts one); an AI client configured without
    // "serve" has not, and must get the usage error, not a question on stdout
    let t = Unzipped::new();
    let (code, out) = t.run(&[]);
    assert_eq!(code, 2, "{out}");
    assert!(!out.contains("输入数字"), "{out}");
    assert_eq!(names_in(&t.home), ["tmp"]);
}

// ---------------------------------------------------------------- guards

#[test]
fn sandbox_needs_every_outside_location_redirected() {
    // with --home (tests), a step whose outside location is not redirected too is refused, before anything runs
    let mut dirs = Vec::new();
    let (home, bin) = (temp(&mut dirs, HOME_PREFIX), stub_bin(&mut dirs));
    let pf = temp(&mut dirs, HOME_PREFIX);
    fs::create_dir_all(pf.join("Blender Foundation").join("Blender 5.3").join("5.3")).unwrap();
    fs::write(pf.join("Blender Foundation").join("Blender 5.3").join("blender.exe"), "").unwrap();
    let package = temp(&mut dirs, "ropeway-pkg ");
    write(&package.join("blender").join(format!("ropeway-{VERSION}.zip")), "");
    write(&package.join("Content").join("Scripts").join("Ropeway").join("dbb_export.js"), "");
    write(&package.join("daz").join(DLL), "");
    let common = [a("install"), a("--yes"), a("--home"), a(&home), a("--program-files"), a(&pf), a("--package"),
        a(&package), a("--test-running"), a("")];
    let cases = [(["--skip", "scripts,plugin,blender", "--clients", "claude"].as_slice(), environ(&home, None, false, &[&bin]),
        "要同时设 CLAUDE_CONFIG_DIR"),
        (["--skip", "clients,scripts,plugin"].as_slice(), environ(&home, None, false, &[]), "要同时设 BLENDER_USER_RESOURCES"),
        (["--skip", "clients,scripts,blender"].as_slice(), environ(&home, None, true, &[]), "要同时给 --daz-plugins"),
        (["--skip", "clients,plugin,blender"].as_slice(), environ(&home, None, true, &[]), "要同时给 --content-dir")];
    sub_tests(cases.into_iter().map(|c| (c.2.to_string(), c)), |(args, env, says)| {
        let all: Vec<OsString> = common.iter().cloned().chain(args.iter().map(a)).collect();
        let (code, out, err) = run(&all, &env);
        assert_eq!(code, 1, "{out}{err}");
        assert!(out.lines().any(|x| x.starts_with("✗ ") && x.contains(says)), "{out}");
    });
    assert!(!bin.join("calls.jsonl").exists()); // claude was never run
}

#[test]
fn skips_while_blender_or_daz_runs() {
    let mut dirs = Vec::new();
    let (home, plugins) = (temp(&mut dirs, HOME_PREFIX), temp(&mut dirs, HOME_PREFIX));
    let package = temp(&mut dirs, "ropeway-pkg ");
    write(&package.join("daz").join(DLL), "new plugin");
    let common = [a("--yes"), a("--home"), a(&home), a("--daz-plugins"), a(&plugins), a("--package"), a(&package),
        a("--skip"), a("clients,scripts,blender")];
    let with = |action: &str, running: &str| -> Vec<OsString> {
        [a(action)].into_iter().chain(common.iter().cloned()).chain([a("--test-running"), a(running)]).collect()
    };
    let env = environ(&home, None, true, &[]);
    let (code, out, err) = run(&with("install", "dazstudio.exe,blender.exe"), &env);
    assert_eq!(code, 0, "{out}{err}");
    assert!(out.contains("– DAZ 插件：跳过。DAZ Studio 正开着"), "{out}");
    assert!(out.contains("安装完成，有 1 步跳过"), "{out}");
    assert!(!plugins.join(DLL).exists());
    // root plan item 70: one plugin took the place of two, which Daz Studio cannot have beside it; item 72: it removes them
    for old in OLD_DLLS {
        write(&plugins.join(old), "old plugin");
    }
    let (code, out, err) = run(&with("install", ""), &env);
    assert_eq!(code, 0, "{out}{err}");
    assert!(out.contains("✓ DAZ 插件"), "{out}");
    assert_eq!(names_in(&plugins), [DLL]);
    assert_eq!(read(&plugins.join(DLL)), "new plugin");
    let (code, out, err) = run(&with("uninstall", ""), &env);
    assert_eq!(code, 0, "{out}{err}");
    assert!(!plugins.join(DLL).exists());
    assert!(home.join(".ropeway").exists()); // parts were left out: the record stays for them
    let mut all = with("uninstall", "");
    all.retain(|x| x != "--skip" && x != "clients,scripts,blender");
    all.extend([a("--content-dir"), a(&home), a("--program-files"), a(&home)]);
    let (code, out, err) = run(&all, &env);
    assert_eq!(code, 0, "{out}{err}");
    assert!(!home.join(".ropeway").exists());
}

// ---------------------------------------------------------------- install and uninstall

/// The whole flow with old registrations to replace; Claude Code through claude.cmd.
struct Flow {
    home: PathBuf,
    claude: PathBuf,
    codex: PathBuf,
    cursor: PathBuf,
    dsh: PathBuf,
    desktop: PathBuf,
    desktop_old: PathBuf,
    server: PathBuf,
    installed: PathBuf,
    bin: PathBuf,
    env: Env,
    common: Vec<OsString>,
    out: String,
    _dirs: Vec<TempDir>,
}

impl Flow {
    fn new() -> Flow {
        let mut dirs = Vec::new();
        let home = temp(&mut dirs, HOME_PREFIX);
        let claude = home.join("claude-config");
        write(&claude.join(".claude.json"), &json!({
            "mcpServers": {"daz": {"type": "stdio", "command": "uvx", "args": ["daz-mcp-server"]}},
            "projects": {"E:/game": {"mcpServers": {"daz": {"command": "uvx"}}}}}).to_string());
        let codex = home.join(".codex").join("config.toml");
        let cursor = home.join(".cursor").join("mcp.json");
        let dsh = home.join(".dsh").join("profiles").join("desktop").join("cordis.patch.yml");
        let (reads, older) = desktop_folders(&home);
        let desktop = reads.join("claude_desktop_config.json");
        let desktop_old = older.join("claude_desktop_config.json"); // the desktop app no longer reads it
        for (path, text) in [(codex.clone(), CODEX.to_string()),
            (cursor.clone(), r#"{"mcpServers": {"other": {"command": "x"}}}"#.to_string()), (dsh.clone(), DSH.to_string()),
            (dsh.parent().unwrap().join("cordis.yml"), "[]\n".to_string()),
            (desktop.clone(), serde_json::to_string_pretty(&desktop_config()).unwrap()),
            (desktop_old.clone(), r#"{"mcpServers": {}}"#.to_string())] {
            write(&path, &text);
        }
        utime(&desktop_old, now_s() - 86_400.0 * 40.0);
        let server = home.join(".ropeway").join("server");
        let installed = server.join("ropeway.exe");
        let bin = stub_bin(&mut dirs);
        let env = environ(&home, Some(&claude), true, &[&bin]);
        // an empty Program Files: status would otherwise run the Blenders it finds there
        let empty = temp(&mut dirs, HOME_PREFIX);
        let common = vec![a("--home"), a(&home), a("--program-files"), a(&empty), a("--content-dir"), a(&empty),
            a("--daz-plugins"), a(&empty), a("--test-running"), a("")];
        Flow { home, claude, codex, cursor, dsh, desktop, desktop_old, server, installed, bin, env, common,
            out: String::new(), _dirs: dirs }
    }

    fn action(&mut self, name: &str, more: &[&str]) -> (i32, String) {
        // the server and the registrations; an uninstall of every part takes the folder too
        let skip = if name == "install" { vec![a("--skip"), a("scripts,plugin,blender")] } else { Vec::new() };
        let args: Vec<OsString> = [a(name), a("--yes")].into_iter().chain(self.common.iter().cloned()).chain(skip)
            .chain(more.iter().map(a)).collect();
        let (code, out, err) = run(&args, &self.env);
        self.out = out.clone();
        (code, out + &err)
    }

    fn status(&self, more: &[&str]) -> (i32, String, String) {
        let args: Vec<OsString> =
            [a("status")].into_iter().chain(self.common.iter().cloned()).chain(more.iter().map(a)).collect();
        run(&args, &self.env)
    }

    fn configs(&self) -> Vec<String> {
        [&self.codex, &self.cursor, &self.dsh, &self.claude.join(".claude.json"), &self.desktop, &self.desktop_old]
            .iter().map(|p| read(p)).collect()
    }
}

#[test]
fn install_registers_everywhere_and_uninstall_takes_it_away() {
    let mut t = Flow::new();
    let (code, shown) = t.action("install", &[]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("  登记到：Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）、dsh"), "{}", t.out);
    assert!(t.out.contains("项目 E:/game 的本地登记 daz 会盖住这次的登记"), "{}", t.out);
    assert_eq!(names_in(&t.server), ["ropeway.exe"]);
    assert!(fs::read(&t.installed).unwrap() == fs::read(EXE).unwrap());
    let record = parse(&read(&t.home.join(".ropeway").join("install.json")));
    assert_eq!((&record["version"], &record["exe"]), (&json!(version()), &json!(ps(&t.installed))));
    let mut clients: Vec<&str> = record["clients"].as_array().unwrap().iter().map(|c| c.as_str().unwrap()).collect();
    clients.sort();
    assert_eq!(clients, ["claude", "claude-desktop", "codex", "cursor", "dsh"]);
    let today = today();
    // Codex: the old daz tables go and the installer's block follows the rest, byte for byte (tests/test_installer.py
    // read it with tomllib: command, args and the two timeouts of each server)
    let mut block = vec![BEGIN.to_string()];
    for name in NAMES {
        block.extend([format!("[mcp_servers.{name}]"), format!("command = {}", toml_string(ps(&t.installed))),
            format!("args = [\"serve\", \"--app\", \"{name}\"]"), "startup_timeout_sec = 30".into(),
            "tool_timeout_sec = 120".into()]);
    }
    block.push(END.to_string());
    assert_eq!(read(&t.codex), format!("{CODEX_WITHOUT_DAZ}\n{}\n", block.join("\n")));
    let cursor = parse(&read(&t.cursor))["mcpServers"].clone();
    let claude = parse(&read(&t.claude.join(".claude.json")))["mcpServers"].clone();
    let desktop = parse(&read(&t.desktop));
    let dsh = read(&t.dsh);
    for name in NAMES {
        let args = json!(["serve", "--app", name]);
        assert_eq!(claude[name], json!({"type": "stdio", "command": ps(&t.installed), "args": args}));
        assert_eq!(desktop["mcpServers"][name], json!({"command": ps(&t.installed), "args": args}));
        assert_eq!((&cursor[name]["type"], &cursor[name]["args"]), (&json!("stdio"), &args));
        // Cursor gets the 8.3 form of a path with spaces, when the volume has one
        assert!(same_file(Path::new(cursor[name]["command"].as_str().unwrap()), &t.installed));
        for line in dsh_lines(name, ps(&t.installed), &["serve", "--app", name]) {
            assert!(dsh.contains(&format!("{line}\n")), "{line}\n{dsh}");
        }
    }
    assert_eq!(cursor["other"], json!({"command": "x"}));
    let without = |v: &Value| {
        let mut m = v.as_object().unwrap().clone();
        m.shift_remove("mcpServers");
        m
    };
    assert_eq!(without(&desktop), without(&desktop_config()));
    assert_eq!(desktop["mcpServers"]["other"], desktop_config()["mcpServers"]["other"]);
    assert_eq!(read(&t.desktop_old), r#"{"mcpServers": {}}"#); // only the one it reads
    assert!(t.out.contains("替换了原来的 daz"), "{}", t.out);
    for path in [&t.codex, &t.cursor, &t.dsh, &t.desktop] {
        // backups of the files that changed
        assert!(PathBuf::from(format!("{}.bak-{today}-ropeway", path.display())).is_file(), "{}", path.display());
    }
    assert!(!PathBuf::from(format!("{}.bak-{today}-ropeway", t.desktop_old.display())).exists());
    // the JSON reached claude.cmd intact through cmd.exe: quotes, backslashes, spaces and Chinese
    let calls: Vec<Vec<String>> = read(&t.bin.join("calls.jsonl")).lines().map(|l| serde_json::from_str(l).unwrap()).collect();
    let adds: Vec<&Vec<String>> = calls.iter().filter(|c| c.len() >= 2 && c[0] == "mcp" && c[1] == "add-json").collect();
    assert_eq!(adds.iter().map(|c| c[2].as_str()).collect::<Vec<_>>(), NAMES);
    assert_eq!(parse(&adds[0][3]), json!({"type": "stdio", "command": ps(&t.installed), "args": ["serve", "--app", "daz"]}));
    // the registered command starts the copied server from a path with spaces and Chinese
    let r = initialize(&t.installed, &["serve", "--app", "blender"]);
    assert_eq!(r["result"]["serverInfo"]["name"], "ropeway-blender");
    let before = t.configs();
    assert_eq!(t.action("install", &[]).0, 0); // again: nothing changes
    assert_eq!(t.configs(), before);
    let (code, shown) = t.action("uninstall", &[]);
    assert_eq!(code, 0, "{shown}");
    assert!(!t.home.join(".ropeway").exists());
    assert_eq!(read(&t.codex), CODEX_WITHOUT_DAZ);
    assert_eq!(read(&t.dsh), DSH_WITHOUT_DAZ);
    assert_eq!(parse(&read(&t.cursor)), json!({"mcpServers": {"other": {"command": "x"}}}));
    assert_eq!(parse(&read(&t.desktop)), desktop_config());
    assert_eq!(read(&t.desktop_old), r#"{"mcpServers": {}}"#);
    let data = parse(&read(&t.claude.join(".claude.json")));
    assert_eq!(data["mcpServers"], json!({}));
    assert!(data["projects"]["E:/game"]["mcpServers"].get("daz").is_some()); // a project's own entry is only reported
}

/// A stand-in for the Python that DazBlenderMCP's first installer registered: the installer tells the old server by its
/// script, so only the path matters.
fn python_exe(home: &Path) -> PathBuf {
    let python = home.join("Python 3.15").join("python.exe");
    write(&python, "");
    python
}

#[test]
fn an_old_dazblendermcp_is_replaced() {
    // what DazBlenderMCP's installer left: its server (dbmcp.exe, or the Python one before) and its registrations
    let python_server = |home: &Path, folder: &Path| {
        let (python, script) = (python_exe(home), folder.join("dbmcp_server.py"));
        write(&script, "# the Python server\n");
        write(&folder.join("dbmcp").join("server.py"), "\n");
        (python, vec!["-I".to_string(), pstring(&script)])
    };
    let exe_server = |_: &Path, folder: &Path| {
        let exe = folder.join("dbmcp.exe");
        write(&exe, "the old server");
        (exe, vec!["serve".to_string()])
    };
    type Old = Box<dyn Fn(&Path, &Path) -> (PathBuf, Vec<String>)>;
    let cases: [(&str, Old); 2] = [("Python", Box::new(python_server)), ("dbmcp.exe", Box::new(exe_server))];
    sub_tests(cases.into_iter().map(|(name, make)| (name.to_string(), make)), |make| {
        let mut t = Flow::new();
        let old = t.home.join(".dazblendermcp");
        let (command, args) = make(&t.home, &old.join("server"));
        let servers: Map<String, Value> = NAMES
            .iter()
            .map(|n| {
                let args: Vec<&str> = args.iter().map(String::as_str).chain(["--app", n, "--allow-something"]).collect();
                (n.to_string(), json!({"command": ps(&command), "args": args, "env": {"MINE": "1"}}))
            })
            .collect();
        write(&t.cursor, &json!({"mcpServers": servers}).to_string());
        write(&old.join("install.json"),
            &json!({"version": "0.2.0", "clients": ["cursor"], "blenders": []}).to_string());
        let (code, out, err) = t.status(&[]);
        assert_eq!(code, 1, "{out}{err}");
        assert!(out.contains("✗ Cursor（Grok Build）：daz 登记的是旧版 DazBlenderMCP 的服务器"), "{out}");
        assert!(out.contains("✗ 旧版 DazBlenderMCP 还没有清理完"), "{out}");
        let (code, shown) = t.action("install", &[]);
        assert_eq!(code, 0, "{shown}");
        let lines: Vec<&str> = t.out.lines().collect();
        let at = lines.iter().position(|l| *l == "✓ 登记到 Cursor（Grok Build）").unwrap_or_else(|| panic!("{}", t.out));
        assert!(!lines[at + 1].contains("替换了原来的"), "{}", t.out); // it was ours
        assert_eq!(names_in(&t.server), ["ropeway.exe"]);
        assert!(!old.exists(), "{}", t.out);
        let cursor = parse(&read(&t.cursor))["mcpServers"].clone();
        let mut names: Vec<&String> = cursor.as_object().unwrap().keys().collect();
        names.sort();
        assert_eq!(names, ["blender", "daz"]);
        for name in NAMES {
            assert!(same_file(Path::new(cursor[name]["command"].as_str().unwrap()), &t.installed));
            // what the user had added goes with it
            assert_eq!(cursor[name]["args"], json!(["serve", "--app", name, "--allow-something"]));
            assert_eq!(cursor[name]["env"], json!({"MINE": "1"}));
        }
        let (_, out, _) = t.status(&[]);
        assert!(!out.contains("DazBlenderMCP"), "{out}");
    });
}

/// A process killed when dropped.
struct Running(Child);

impl Running {
    fn stop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
        self.0.stdin = None;
    }
}

impl Drop for Running {
    fn drop(&mut self) {
        self.stop();
    }
}

#[test]
fn a_running_server_is_moved_aside() {
    // an AI client keeps ropeway.exe running, and Windows refuses to replace or delete a running program, but not to
    // rename it (measured 2026-12-11)
    let mut t = Flow::new();
    let temporary = t.home.join("AppData").join("Local").join("Temp"); // where it is in every Windows profile
    fs::create_dir_all(&temporary).unwrap();
    assert_eq!(t.action("install", &["--clients", "codex"]).0, 0);
    OpenOptions::new().append(true).open(&t.installed).unwrap().write_all(b"\0").unwrap(); // older, as far as install can tell
    let mut proc = Running(Command::new(&t.installed).args(["serve", "--app", "daz", "--mailbox"])
        .arg(t.home.join("mailbox")).stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().unwrap());
    let (code, shown) = t.action("install", &["--clients", "codex"]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("旧的 ropeway.exe 还有 AI 客户端在用，改名为 ropeway-old-"), "{}", t.out);
    let aside = names_in(&t.server).into_iter().filter(|n| n.starts_with("ropeway-old-")).count();
    assert_eq!(aside, 1);
    assert!(fs::read(&t.installed).unwrap() == fs::read(EXE).unwrap());
    let (code, shown) = t.action("uninstall", &[]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("还在运行，移到了"), "{}", t.out);
    assert!(!t.home.join(".ropeway").exists());
    let moved = names_in(&temporary);
    assert_eq!(moved.len(), 1);
    assert!(moved[0].starts_with("ropeway-removed-"), "{moved:?}");
    proc.stop();
    assert_eq!(t.action("install", &["--clients", "codex"]).0, 0);
    fs::remove_file(&t.installed).unwrap(); // a stopped one goes at the next install
    fs::write(t.server.join("ropeway-old-1.exe"), "").unwrap();
    assert_eq!(t.action("install", &["--clients", "codex"]).0, 0);
    assert_eq!(names_in(&t.server), ["ropeway.exe"]);
}

#[test]
fn claude_desktop_open_is_told_to_restart() {
    // plan item 28: the desktop app reads its configuration when it starts
    let mut t = Flow::new();
    let started = (now_s() as i64 - 3600).to_string();
    let (code, shown) = t.action("install", &["--clients", "claude-desktop", "--test-desktop", &started]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("Claude 桌面版开着：完全退出 Claude 桌面版"), "{}", t.out);
    let (_, out, _) = t.status(&["--test-desktop", &started]);
    assert!(out.contains("! Claude 桌面版是在 "), "{out}");
    assert!(out.contains("改动之前打开的"), "{out}");
    assert!(out.contains("✓ Claude 桌面版：daz 和 blender 已登记"), "{out}");
    assert!(out.contains("! 另有一份 Claude 桌面版的配置"), "{out}"); // the package's older one
    let (_, out, _) = t.status(&["--test-desktop", &(now_s() as i64 + 3600).to_string()]);
    assert!(!out.contains("改动之前打开的"), "{out}"); // opened after the change
    // the desktop app rewrites this file for its own preferences too, seconds after it starts: no change of ours
    utime(&t.desktop, now_s() + 7200.0);
    let (_, out, _) = t.status(&["--test-desktop", &(now_s() as i64 + 3600).to_string()]);
    assert!(!out.contains("改动之前打开的"), "{out}");
    let (code, shown) = t.action("uninstall", &["--clients", "claude-desktop", "--test-desktop", &started]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("后才会去掉"), "{}", t.out);
    assert_eq!(parse(&read(&t.desktop)), desktop_config());
}

#[test]
fn claude_desktop_without_a_configuration_yet() {
    // installed from the setup program and never configured: %APPDATA%\Claude, no file
    let mut t = Flow::new();
    fs::remove_dir_all(t.home.join("AppData")).unwrap();
    let folder = t.home.join("AppData").join("Roaming").join("Claude");
    fs::create_dir_all(&folder).unwrap();
    let (code, shown) = t.action("install", &["--clients", "claude-desktop"]);
    assert_eq!(code, 0, "{shown}");
    let data = parse(&read(&folder.join("claude_desktop_config.json")));
    let mut names: Vec<&String> = data["mcpServers"].as_object().unwrap().keys().collect();
    names.sort();
    assert_eq!(names, ["blender", "daz"]);
    assert_eq!(t.action("uninstall", &["--clients", "claude-desktop"]).0, 0);
    assert_eq!(parse(&read(&folder.join("claude_desktop_config.json"))), json!({"mcpServers": {}}));
    fs::remove_dir_all(t.home.join("AppData")).unwrap(); // no Claude desktop: not detected, nothing written
    let (code, shown) = t.action("install", &["--clients", "claude-desktop"]);
    assert_eq!(code, 0, "{shown}");
    assert!(t.out.contains("没检测到 Claude 桌面版，没有登记"), "{}", t.out);
    assert!(!t.home.join("AppData").exists());
}

#[test]
fn a_file_that_does_not_parse_is_left_alone() {
    let mut t = Flow::new();
    write(&t.cursor, "{ // comment\n}");
    let (code, shown) = t.action("install", &[]);
    assert_eq!(code, 1, "{shown}");
    assert!(t.out.contains("mcp.json 不是标准 JSON"), "{}", t.out);
    assert_eq!(read(&t.cursor), "{ // comment\n}");
    assert!(!PathBuf::from(format!("{}.bak-{}-ropeway", t.cursor.display(), today())).exists());
}

// ---------------------------------------------------------------- status, the check

/// A whole installation in temporary folders, as the check (status) expects it: the server and the five clients'
/// registrations by install, a Blender 5.3 with the extension, the Daz plugin and scripts. Each field is a path or
/// state the tests break.
struct Setup {
    listeners: Vec<Fake>, // dropped first: they stop before their mailbox goes
    home: PathBuf,
    claude: PathBuf,
    plugins: PathBuf,
    script: PathBuf,
    mailbox: PathBuf,
    server: PathBuf,
    installed: PathBuf,
    version: String,
    blender: Value,
    sac: Option<String>,      // --test-sac
    desktop: Option<String>,  // --test-desktop
    ci: Option<Vec<String>>,  // --test-ci-events: Code Integrity block events, as XML
    env: Env,
    common: Vec<OsString>,
    dirs: Vec<TempDir>,
}

impl Setup {
    fn new() -> Setup {
        let mut dirs = Vec::new();
        let home = temp(&mut dirs, HOME_PREFIX);
        let claude = home.join("claude-config");
        for folder in [claude.clone(), home.join(".codex"), home.join(".cursor")] {
            fs::create_dir_all(folder).unwrap();
        }
        write(&home.join(".dsh").join("profiles").join("desktop").join("cordis.yml"), "[]\n");
        fs::create_dir_all(desktop_folders(&home).0).unwrap();
        let package = temp(&mut dirs, "ropeway-pkg ");
        write(&package.join("daz").join(DLL), "the plugin");
        write(&scripts_folder(&package.join("Content")).join("dbb_export.js"), "// the scripts\n");
        let pf = temp(&mut dirs, HOME_PREFIX);
        fs::create_dir_all(pf.join("Blender Foundation").join("Blender 5.3").join("5.3")).unwrap();
        fs::write(pf.join("Blender Foundation").join("Blender 5.3").join("blender.exe"), "").unwrap();
        let plugins = temp(&mut dirs, HOME_PREFIX);
        fs::copy(package.join("daz").join(DLL), plugins.join(DLL)).unwrap();
        let content = temp(&mut dirs, HOME_PREFIX);
        let script = scripts_folder(&content).join("dbb_export.js");
        let mailbox = temp(&mut dirs, HOME_PREFIX);
        let server = home.join(".ropeway").join("server");
        let installed = server.join("ropeway.exe");
        let version = version();
        let blender = json!({"installed": true, "enabled": true, "loaded": true, "version": version, "folder": "x",
            "user_data": "", "old": []});
        let bin = stub_bin(&mut dirs);
        let env = environ(&home, Some(&claude), true, &[&bin]);
        let common = vec![a("--home"), a(&home), a("--program-files"), a(&pf), a("--daz-plugins"), a(&plugins),
            a("--mailbox"), a(&mailbox), a("--content-dir"), a(&content), a("--package"), a(&package),
            a("--test-running"), a("")];
        let s = Setup { listeners: Vec::new(), home, claude, plugins, script, mailbox, server, installed, version,
            blender, sac: None, desktop: None, ci: None, env, common, dirs };
        write(&s.script, "// the scripts\n");
        let args: Vec<OsString> = [a("install"), a("--yes"), a("--skip"), a("scripts,plugin,blender")].into_iter()
            .chain(s.common.iter().cloned()).collect();
        let (code, out, err) = run(&args, &s.env);
        assert_eq!(code, 0, "{out}{err}");
        s
    }

    fn path(&self, client: &str) -> PathBuf {
        match client {
            "codex" => self.home.join(".codex").join("config.toml"),
            "cursor" => self.home.join(".cursor").join("mcp.json"),
            "dsh" => self.home.join(".dsh").join("profiles").join("desktop").join("cordis.patch.yml"),
            "claude" => self.claude.join(".claude.json"),
            "desktop" => desktop_folders(&self.home).0.join("claude_desktop_config.json"),
            _ => panic!("no client {client}"),
        }
    }

    fn edit_json(&self, client: &str, change: impl FnOnce(&mut Map<String, Value>)) {
        let mut data = parse(&read(&self.path(client)));
        change(data["mcpServers"].as_object_mut().unwrap());
        write(&self.path(client), &data.to_string());
    }

    fn replace(&self, path: &Path, old: &str, new: &str) {
        let text = read(path);
        assert!(text.contains(old), "{old:?} {text:?}");
        write(path, &text.replace(old, new));
    }

    fn copy_of_the_server(&self) -> PathBuf {
        let exe = self.home.join("checkout").join("ropeway.exe");
        fs::create_dir_all(exe.parent().unwrap()).unwrap();
        fs::copy(&self.installed, &exe).unwrap();
        exe
    }

    fn listen(&mut self, plugin_version: &str) {
        let mut program = fake::program("daz", VERSION);
        program["plugin_version"] = json!(plugin_version);
        let listener = Listener::new(&self.mailbox, "daz", program, &[], 4242).unwrap();
        listener.start(mailbox::now()).unwrap();
        self.listeners.push(Fake::idle(Arc::new(listener)));
    }

    fn temp(&mut self) -> PathBuf {
        temp(&mut self.dirs, HOME_PREFIX)
    }

    /// (exit code, lines printed) of the check.
    fn status(&self) -> (i32, Vec<String>) {
        let state = self.home.join("blender-state.json");
        write(&state, &self.blender.to_string());
        let mut args: Vec<OsString> = [a("status")].into_iter().chain(self.common.iter().cloned())
            .chain([a("--test-blender-state"), a(&state)]).collect();
        if let Some(sac) = &self.sac {
            args.extend([a("--test-sac"), a(sac)]);
        }
        if let Some(desktop) = &self.desktop {
            args.extend([a("--test-desktop"), a(desktop)]);
        }
        if let Some(ci) = &self.ci {
            let events = self.home.join("ci-events.json");
            write(&events, &json!(ci).to_string());
            args.extend([a("--test-ci-events"), a(&events)]);
        }
        let (code, out, err) = run(&args, &self.env);
        assert_eq!(err, "");
        (code, out.lines().map(str::to_string).collect())
    }
}

const SAC_POLICY: &str = "VerifiedAndReputableDesktop"; // Smart App Control's policy while it enforces

/// xml.sax.saxutils.escape.
fn escape(text: &str) -> String {
    text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// (XML, when) of a Code Integrity block event (3077) naming the installed Daz plugin (or `dll`) `after_s` after the
/// file was written (plan item 29b). Made after this machine's template of the event, not a real one: Smart App Control
/// is off here. Windows writes the file as \Device\HarddiskVolumeN\ and the rest of the path.
fn ci_block(s: &Setup, policy: &str, after_s: f64, file: Option<&str>, dll: Option<&Path>) -> (String, f64) {
    let dll = dll.map_or_else(|| s.plugins.join(DLL), Path::to_path_buf);
    let meta = fs::metadata(&dll).unwrap();
    // created(): when it was created, as Python's getctime on Windows
    let at = seconds_of(meta.modified().unwrap()).max(seconds_of(meta.created().unwrap())) + after_s;
    let file = file.map_or_else(|| format!("\\Device\\HarddiskVolume3{}", &ps(&dll)[2..]), str::to_string);
    let fields = [("FileNameLength", "77"), ("File Name", file.as_str()), ("Status", "0xc0e90002"), ("PolicyName", policy)];
    let data: String = fields.iter().map(|(k, v)| format!("<Data Name='{k}'>{}</Data>", escape(v))).collect();
    (format!("<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>3077</EventID>\
        <Version>5</Version><TimeCreated SystemTime='{}'/></System><EventData>{data}</EventData></Event>",
        event_time(at)), at)
}

fn sac_block(s: &Setup) -> String {
    ci_block(s, SAC_POLICY, 60.0, None, None).0
}

/// Plan item 42: Blender's extension folder holds its compiled module, and Code Integrity blocked that file.
fn blocked_module(s: &mut Setup) {
    let folder = s.temp();
    let module = folder.join("ropeway").join("dbb_format.pyd");
    write(&module, "a module");
    s.blender["folder"] = json!(pstring(&folder));
    s.ci = Some(vec![ci_block(s, SAC_POLICY, 60.0, None, Some(&module)).0]);
}

fn pstring(path: &Path) -> String {
    ps(path).to_string()
}

fn no_codex_block(s: &mut Setup) {
    let path = s.path("codex");
    let text = read(&path);
    let before = text.split(BEGIN).next().unwrap().trim_end_matches('\n');
    let after = text.split(END).nth(1).expect("the block's end").trim_start_matches('\n');
    s.replace(&path, &text, &format!("{before}{after}"));
}

fn append_byte(path: &Path) {
    OpenOptions::new().append(true).open(path).unwrap().write_all(b"\0").unwrap();
}

type Change = Box<dyn Fn(&mut Setup) + Send>;

fn change(f: impl Fn(&mut Setup) + Send + 'static) -> Change {
    Box::new(f)
}

/// (what is broken, how, the ✗ line says, its fix says); each on a fresh setup (plan item 26)
fn problems() -> Vec<(&'static str, Change, &'static str, &'static str)> {
    const INSTALL: &str = "双击发布包里的 ropeway.exe，选“安装”";
    let uvx = || json!({"command": "uvx", "args": ["daz-mcp-server"]});
    vec![
        ("the installed server differs from the package's", change(|s| append_byte(&s.installed)), "和这个发布包",
            "（用这个发布包）"),
        ("no server installed", change(|s| fs::remove_dir_all(&s.server).unwrap()), "AI 服务器：没有安装", INSTALL),
        ("the installed server does not run", change(|s| write(&s.installed, "not a program")), "运行不了", "智能应用控制"),
        ("Codex has no registration", change(no_codex_block), "Codex：daz 没有登记", INSTALL),
        ("Cursor's daz is another program", change(move |s| s.edit_json("cursor", |v| {
            v.insert("daz".into(), uvx());
        })), "Cursor（Grok Build）：daz 登记的是别的程序（uvx）", "会换成 Ropeway 的"),
        ("dsh's server is gone", change(|s| {
            let gone = s.home.join("gone").join("ropeway.exe");
            s.replace(&s.path("dsh"), ps(&s.installed), ps(&gone));
        }), "dsh：daz 登记的服务器不存在", INSTALL),
        ("Claude Code's daz starts the other app", change(|s| s.edit_json("claude", |v| {
            v["daz"]["args"] = json!(["serve", "--app", "blender"]);
        })), "Claude Code：daz 参数不对", INSTALL),
        ("Claude Code's blender starts another copy of the server", change(|s| {
            let copy = s.copy_of_the_server();
            s.edit_json("claude", |v| v["blender"]["command"] = json!(pstring(&copy)));
        }), "Claude Code：blender 登记的是另一份服务器", "改成装着的这份"),
        ("Claude desktop's daz is another program", change(move |s| s.edit_json("desktop", |v| {
            v.insert("daz".into(), uvx());
        })), "Claude 桌面版：daz 登记的是别的程序（uvx）", "会换成 Ropeway 的"),
        ("Claude desktop's blender is gone", change(|s| s.edit_json("desktop", |v| {
            v.shift_remove("blender").expect("blender");
        })), "Claude 桌面版：blender 没有登记", INSTALL),
        ("Cursor's blender is the old Python server", change(|s| {
            let python = python_exe(&s.home);
            let script = s.home.join("old").join("dbmcp_server.py");
            s.edit_json("cursor", |v| {
                v["blender"]["command"] = json!(pstring(&python));
                v["blender"]["args"] = json!(["-I", pstring(&script), "--app", "blender"]);
            });
        }), "Cursor（Grok Build）：blender 登记的是旧版 DazBlenderMCP 的服务器", "会换成 ropeway.exe"),
        ("Blender 5.3 has no extension", change(|s| {
            for key in ["installed", "enabled", "loaded"] {
                s.blender[key] = json!(false);
            }
        }), "Blender 5.3：没有安装扩展", "装了新版本的 Blender 后要再运行一次"),
        ("Blender 5.3's extension is off", change(|s| {
            s.blender["enabled"] = json!(false);
            s.blender["loaded"] = json!(false);
        }), "Blender 5.3：扩展已安装，没有启用", "启用 Ropeway"),
        ("Blender 5.3's extension did not load", change(|s| s.blender["loaded"] = json!(false)),
            "Blender 5.3：扩展已启用，但载入失败", "Ropeway could not load"),
        ("Blender 5.3 has an older extension", change(|s| s.blender["version"] = json!("0.1.0")),
            "Blender 5.3：扩展是 0.1.0，应该是 ", INSTALL),
        ("Blender 5.3 still has both old extensions", change(|s| s.blender["old"] = json!([
            {"repo": "user_default", "id": "dazblender_mcp", "enabled": true},
            {"repo": "user_default", "id": "dbb_bridge", "enabled": false}])),
            "还启用着，Ropeway 扩展在它停用前不工作", "会把它换掉"),
        ("the Daz scripts are not there", change(|s| fs::remove_file(&s.script).unwrap()), "DAZ 脚本：DAZ Studio 的内容目录（",
            INSTALL),
        ("the Daz scripts are of another version", change(|s| write(&s.script, "// others\n")), "DAZ 脚本：",
            "用同一个发布包"),
        ("the Daz plugin is not there", change(|s| fs::remove_file(s.plugins.join(DLL)).unwrap()),
            "DAZ 插件：没有安装", "弹出 UAC 时点“是”"),
        ("an old Daz plugin is there too", change(|s| write(&s.plugins.join(OLD_DLLS[0]), "old")),
            "里还有旧插件 dsp_DazBlenderBridge.dll", INSTALL),
        ("the Daz plugin differs", change(|s| s.replace(&s.plugins.join(DLL), "the", "an old")),
            "与发布包里的不同（别的版本）", "用同一个发布包"),
        ("Ferry's files are left", change(|s| {
            write(&s.home.join("AppData").join("Local").join("Ferry").join("install.json"), "{}");
        }), "旧版 Ferry 还没有清理完", "会把它换掉"),
        // plan item 29b: sample events only, Smart App Control is off on this machine
        ("Smart App Control blocked the Daz plugin", change(|s| s.ci = Some(vec![sac_block(s)])),
            "被智能应用控制拦下，DAZ Studio 载入不了它", "它不给单个程序开例外"),
        ("an App Control policy blocked the Daz plugin",
            change(|s| s.ci = Some(vec![ci_block(s, "Contoso & Lockdown", 60.0, None, None).0])),
            "被应用控制策略 Contoso & Lockdown 拦下", "请管理员放行这个文件"),
        ("an unnamed policy blocked the Daz plugin", change(|s| s.ci = Some(vec![ci_block(s, "", 60.0, None, None).0])),
            "被Windows 的应用控制拦下", "是别的应用控制策略的话，请管理员放行"),
        ("Smart App Control blocked Blender's compiled module", change(blocked_module),
            "被智能应用控制拦下，Blender 5.3 载入不了它", "之后重开 Blender 5.3"),
    ]
}

/// (what, how, the line that is printed): worth knowing, not a problem (exit 0)
fn notes() -> Vec<(&'static str, Change, &'static str, &'static str)> {
    vec![
        ("a Daz with an older plugin listens", change(|s| s.listen("0.1.0")),
            "! DAZ Studio（进程 4242）在监听，但它载入的是 0.1.0", "重开 DAZ Studio"),
        ("Smart App Control on, and it let the extension load", change(|s| s.sac = Some("1".into())),
            "! 智能应用控制：开着", "更新之后可能会"),
        ("Claude desktop opened before the change", change(|s| s.desktop = Some("1000".into())), "! Claude 桌面版是在 ",
            "后才会用上现在的登记"),
        ("an older Claude desktop configuration", change(|s| {
            let older = desktop_folders(&s.home).1.join("claude_desktop_config.json");
            write(&older, "{}");
            utime(&older, 1000.0);
        }), "! 另有一份 Claude 桌面版的配置", "桌面版不读它"),
        ("a Claude Code project registers its own daz", change(|s| {
            s.replace(&s.path("claude"), "\"mcpServers\"", r#""projects": {"E:/game": {"mcpServers": {"daz": {}}}}, "mcpServers""#);
        }), "! 项目 E:/game 的本地登记 daz 会盖住这次的登记", "claude mcp remove daz -s local"),
        ("the plugin was installed after Daz Studio's last start", change(|s| {
            let log = s.home.join("AppData").join("Roaming").join("DAZ 3D").join("Studio6").join("log.txt");
            write(&log, "2026-12-17 16:04:59 [INFO] :: +++ Daz Studio 6.26 starting +++\n");
            utime(&log, 1_800_000_000.0 - 86_400.0 * 400.0);
        }), "! DAZ 日志：插件是在", "重开 DAZ Studio 才会载入"),
        ("an old variable's name", change(|s| s.env = s.env.clone().with("DBB_SCRIPTS", "x")),
            "! 环境变量 DBB_SCRIPTS 是旧名字，现在还认", "ROPEWAY_SCRIPTS"),
    ]
}

#[test]
fn all_fine() {
    let mut s = Setup::new();
    let version = s.version.clone();
    s.listen(&version);
    let paths: Vec<PathBuf> = ["codex", "cursor", "dsh", "claude", "desktop"].iter().map(|c| s.path(c)).collect();
    let before: Vec<String> = paths.iter().map(|p| read(p)).collect();
    let (code, lines) = s.status();
    let shown = lines.join("\n");
    assert_eq!(code, 0, "{shown}");
    assert_eq!(lines.last().map(String::as_str), Some("没有发现问题。"));
    assert!(!lines.iter().any(|x| x.starts_with('✗') || x.starts_with('!')), "{shown}");
    for start in [format!("✓ AI 服务器 {version}：与发布包里的相同"), "✓ Claude Code：daz 和 blender 已登记".into(),
        "✓ Claude 桌面版：daz 和 blender 已登记".into(), "✓ Codex：daz 和 blender 已登记".into(),
        "✓ Cursor（Grok Build）：daz 和 blender 已登记".into(), "✓ dsh：daz 和 blender 已登记".into(),
        format!("✓ Blender 5.3：扩展 {version} 已安装、启用并载入"),
        "✓ DAZ 脚本：".into(), "✓ DAZ 插件：已安装".into(), "✓ 代码完整性：".into(), "✓ DAZ Studio（进程 4242）在监听".into(),
        "– Blender：现在没有在监听".into()] {
        assert!(lines.iter().any(|x| x.starts_with(&start)), "{start}\n{shown}");
    }
    assert_eq!(paths.iter().map(|p| read(p)).collect::<Vec<_>>(), before); // read only
}

#[test]
fn each_problem_is_reported_with_its_fix() {
    let cases = problems().into_iter().map(|p| (p.0.to_string(), p)).collect();
    sub_tests_at_once(cases, |(_, breaks, says, fix)| {
        let mut s = Setup::new();
        breaks(&mut s);
        let (code, lines) = s.status();
        let shown = lines.join("\n");
        let found: Vec<usize> = (0..lines.len()).filter(|&i| lines[i].starts_with("✗ ") && lines[i].contains(says)).collect();
        assert!(!found.is_empty(), "{shown}");
        let next = lines.get(found[0] + 1).map_or("", String::as_str);
        assert!(next.starts_with("    修法：") && next.contains(fix), "{shown}");
        assert_eq!(code, 1, "{shown}");
        let problems = lines.iter().filter(|x| x.starts_with("✗ ")).count();
        assert_eq!(lines.last().unwrap(), &format!("发现 {problems} 个问题，修法见上面每个 ✗ 下面；修好后再检查一次。"));
    });
}

#[test]
fn what_is_only_worth_knowing() {
    sub_tests(notes().into_iter().map(|n| (n.0.to_string(), n)), |(_, change, start, says)| {
        let mut s = Setup::new();
        change(&mut s);
        let (code, lines) = s.status();
        let shown = lines.join("\n");
        assert!(lines.iter().any(|x| x.starts_with(start) && x.contains(says)), "{shown}");
        assert_eq!((code, lines.last().map(String::as_str)), (0, Some("没有发现问题。")), "{shown}");
    });
}

#[test]
fn a_blocked_plugin_is_told_only_while_it_applies() {
    // plan item 29b: Code Integrity's block event (3077) naming the installed plugin, with its local time
    let mut s = Setup::new();
    let (xml, at) = ci_block(&s, SAC_POLICY, 60.0, None, None);
    let other = ci_block(&s, SAC_POLICY, 60.0, Some(&format!("\\Device\\HarddiskVolume3\\Other\\plugins\\{DLL}")), None).0;
    let before = ci_block(&s, SAC_POLICY, -60.0, None, None).0;
    s.ci = Some(vec![other.clone(), before.clone(), xml.clone()]);
    let (code, lines) = s.status();
    let shown = lines.join("\n");
    let told: Vec<&String> = lines.iter().filter(|x| x.contains("拦下，")).collect();
    let when = local_minute(at);
    assert_eq!(told, [&format!("✗ 代码完整性：DAZ 插件 {when} 被智能应用控制拦下，DAZ Studio 载入不了它（事件 3077）")], "{shown}");
    assert_eq!(code, 1, "{shown}");
    let cases = [("before the plugin was written", vec![before], None), ("another copy of the plugin", vec![other], None),
        ("Smart App Control turned off since", vec![xml.clone()], Some("0")),
        ("an event naming no file", vec![xml.replace("'File Name'", "'Other'")], None), ("no events", vec![], None)];
    sub_tests(cases.into_iter().map(|c| (c.0.to_string(), c)), |(_, events, sac)| {
        s.ci = Some(events);
        s.sac = sac.map(str::to_string);
        let (code, lines) = s.status();
        let told: Vec<&String> = lines.iter().filter(|x| x.contains("拦下，")).collect();
        assert_eq!((code, told), (0, Vec::<&String>::new()), "{}", lines.join("\n"));
    });
    // another policy's block stands with Smart App Control off
    s.ci = Some(vec![ci_block(&s, "Contoso", 60.0, None, None).0]);
    s.sac = Some("0".into());
    let (code, lines) = s.status();
    let told = lines.iter().filter(|x| x.contains("被应用控制策略 Contoso 拦下")).count();
    assert_eq!((code, told), (1, 1), "{}", lines.join("\n"));
}

#[test]
fn smart_app_control_state() {
    // Microsoft's "Test your app with Smart App Control": 0 off, 1 on (enforcement), 2 evaluation (blocks nothing)
    let mut s = Setup::new();
    let mut told = |state: &str, starts: &str| {
        s.sac = Some(state.into());
        let (_, lines) = s.status();
        assert!(lines.iter().any(|x| x.starts_with(starts)), "{state} {lines:?}");
    };
    for (state, starts) in [("0", "✓ 智能应用控制：关着"), ("1", "! 智能应用控制：开着"), ("2", "! 智能应用控制：评估模式"),
        ("none", "– 智能应用控制：读不到状态")] {
        told(state, starts);
    }
    s.blender["loaded"] = json!(false); // nothing of ours loads: it stands in the way
    s.sac = Some("1".into());
    assert!(s.status().1.iter().any(|x| x.starts_with("✗ 智能应用控制：开着")));
}

#[test]
fn the_dates_read_as_pythons() {
    // what the expectations above build on: days to dates and back (1970, a leap day, 2026), Python's formats
    for (days, date) in [(0, (1970, 1, 1)), (11_016, (2000, 2, 29)), (20_804, (2026, 12, 17))] {
        assert_eq!(civil_from_days(days), date);
        assert_eq!(days_from_civil(date.0, date.1, date.2), days);
    }
    // datetime.fromtimestamp(1797498111.1234567, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z"
    assert_eq!(event_time(1_797_498_111.123_456_7), "2026-12-17T09:01:51.1234570Z");
    assert_eq!(local_offset_s() % 60, 0);
    assert_eq!(today().len(), 8);
}
