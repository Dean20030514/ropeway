// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept install 6 [--package <release folder>] [--no-daz] [--keep]`: plan item 6's acceptance,
//! install, use and uninstall the release package in a throwaway home (heavy: Blender 5.2 and 5.3 several times in the
//! background, one isolated Daz Studio run). Ported from tests/install/accept_item6.py and check_item6_daz.py (plan
//! item 37).
//!
//! The release folder (default release/DazBlenderMCP-<version>, from cargo xtask build-release) is copied into a folder
//! whose path has spaces and Chinese, under work/install-runs/, next to a throwaway home and the folders the clients,
//! Blender and Daz Studio are pointed at (CLAUDE_CONFIG_DIR, CODEX_HOME, DSH_HOME, BLENDER_USER_RESOURCES,
//! --daz-plugins; Claude desktop's configuration is under the throwaway home's AppData). Old `daz` registrations
//! (DazScriptServer's) and other entries are put there first. Then, through install.cmd and uninstall.cmd as a user
//! runs them:
//!   refusals   a package without dbmcp.exe (an antivirus took it); config files that do not parse; --home without
//!              the other locations redirected
//!   blender    a running Blender makes the Blender step skip, installing nothing
//!   install    dbmcp.exe copied and all five clients registered with it, old `daz` replaced, other entries kept,
//!              backups made, the Claude Code project-local `daz` reported; `claude mcp list` connects; Blender 5.2 and
//!              5.3 have the extension; status.cmd, the self-check, finds nothing wrong (plan item 26)
//!   use        each client's registered command reaches a background Blender 5.2 and 5.3 (`--command dbmcp`, which the
//!              installed extension provides) and an isolated Daz Studio (cargo xtask daz-run, its check
//!              `accept daz-check 6`) that loads the installed plugin, the same file as the release's; get_app_info
//!              answers with that program's pid. While Daz runs, the Daz step skips.
//!   uninstall  every registration, extension, the plugin and .dazblendermcp gone; the files equal their originals
//!              without the old `daz`; the project-local `daz` kept
//! The user's real Claude Code, Claude desktop, Codex, Cursor and dsh registrations, Blender profiles, Daz plugins folder
//! and ~/.dazblendermcp are compared before and after. --no-daz leaves out the Daz Studio run (it needs the release's DLL
//! installed in Program Files, which needs the user's approval). --keep keeps the throwaway folders.
//! Writes work/install-runs/item6-<time>.json; exit 0 = every check passed, 2 = usage, 3 = Daz or Blender is open.

// dbmcp.exe's TOML reader (a port of tomllib), compiled here too to read the Codex configuration the installer wrote
#[allow(dead_code)]
#[path = "../../../mcp/rust/src/toml.rs"]
mod toml;

use super::daz::{INSTALLED, daz_run, run_json};
use super::daz5a::list;
use crate::live::client::Client;
use crate::live::{at, clip, data_of, get, is_error, panic_text, py_eq, py_str, tail, text_of, wait_until, write_json};
use crate::util;
use dazblender_mailbox::mailbox;
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;
use std::ffi::OsString;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::Duration;

// The old registrations the installer replaces and what it keeps, the same as rust/tests/installer.rs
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

const DLL: &str = "dsp_DazBlenderMCP.dll";
const EXT_ID: &str = "dazblender_mcp";
const NAMES: [&str; 2] = ["daz", "blender"];
const SANDBOX_REFUSAL: &str = "测试模式（--home）下要同时";
const USAGE: &str = "usage: cargo xtask accept install 6 [--package <release folder>] [--no-daz] [--keep]";

/// Claude desktop's configuration: other settings and servers the installer keeps.
fn desktop() -> Value {
    json!({"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}},
        "preferences": {"menuBarEnabled": false, "名字": "张三"}})
}

/// Claude desktop (plan item 28): its other settings and servers, and an old `daz`.
fn desktop_old() -> Value {
    let mut d = desktop();
    d["mcpServers"]["daz"] = json!({"command": "npx", "args": ["daz-mcp-server"]});
    d
}

fn old() -> Value {
    json!({"type": "stdio", "command": "npx", "args": ["-y", "daz-mcp-server@0.10.0"]})
}

fn other() -> Value {
    json!({"type": "stdio", "command": r"C:\nonexistent\other-server.exe", "args": []})
}

fn cursor() -> Value {
    json!({"mcpServers": {"daz": {"command": "npx", "args": ["daz-mcp-server"]}, "other": {"command": "other.exe"}}})
}

/// Python's json.dumps(value, indent=2): `ascii` escapes what is not ASCII (its default), else it is kept.
fn dumps(value: &Value, ascii: bool) -> String {
    if ascii { util::ascii_json(value) } else { serde_json::to_string_pretty(value).expect("JSON serializes") }
}

/// The server's version: `__version__` in src/dbmcp/__init__.py.
fn version() -> String {
    let init = fs::read_to_string(util::mcp().join("src").join("dbmcp").join("__init__.py")).unwrap_or_default();
    crate::release::server_version(&init).expect("src/dbmcp/__init__.py names __version__")
}

fn digest(path: &Path) -> String {
    sha256::file(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

/// The file as text, None when it is not there.
fn read(path: &Path) -> Option<String> {
    match fs::read(path) {
        Ok(bytes) => Some(String::from_utf8(bytes).unwrap_or_else(|e| panic!("{}: {e}", path.display()))),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(e) => panic!("{}: {e}", path.display()),
    }
}

fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).expect("the folder");
    fs::write(path, text).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

/// A JSON file, None when it is not there; one that does not parse is read again (a running Claude Code may be
/// rewriting it).
fn load_json(path: &Path) -> Option<Value> {
    for _ in 0..5 {
        let text = read(path)?;
        if let Ok(v) = serde_json::from_str(&text) {
            return Some(v);
        }
        std::thread::sleep(Duration::from_millis(500));
    }
    panic!("{} does not parse", path.display())
}

/// Python's `x or {}`.
fn or_empty(v: Value) -> Value {
    if crate::live::truthy(&v) { v } else { json!({}) }
}

/// The names in a folder, sorted; None when it is not a folder.
fn names(dir: &Path) -> Option<Vec<String>> {
    let entries = fs::read_dir(dir).ok()?;
    let mut found: Vec<String> = entries.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    found.sort();
    Some(found)
}

/// Python's glob of `dir/<prefix>*/<rest>` (case ignored, as on Windows; `*` leaves out names starting with a dot).
fn glob(dir: &Path, prefix: &str, rest: &[&str]) -> Vec<PathBuf> {
    let mut found: Vec<PathBuf> = names(dir).unwrap_or_default().into_iter()
        .filter(|n| n.to_lowercase().starts_with(&prefix.to_lowercase()) && (!prefix.is_empty() || !n.starts_with('.')))
        .map(|n| rest.iter().fold(dir.join(n), |p, part| p.join(part)))
        .filter(|p| p.exists())
        .collect();
    found.sort();
    found
}

fn shown(path: &Path) -> String {
    path.display().to_string()
}

fn same_file(a: &Path, b: &Path) -> bool {
    matches!((fs::canonicalize(a), fs::canonicalize(b)), (Ok(x), Ok(y)) if x == y)
}

fn yaml_scalar(text: &str) -> String {
    let t = text.trim();
    if t.starts_with('\'') && t.ends_with('\'') {
        return if t.len() < 2 { String::new() } else { t[1..t.len() - 1].replace("''", "'") };
    }
    t.trim_matches('"').to_string()
}

/// The items of a YAML flow sequence as Python's `'(?:[^']|'')*'|"[^"]*"|[^,\[\]\s]+` finds them.
fn flow_items(value: &str) -> Vec<String> {
    let c: Vec<char> = value.chars().collect();
    let plain = |ch: char| !matches!(ch, ',' | '[' | ']') && !ch.is_whitespace();
    let (mut out, mut i) = (Vec::new(), 0);
    while i < c.len() {
        let mut end = None;
        if c[i] == '\'' {
            // greedy over '' pairs; without a closing quote the last pair's first quote closes it (backtracking)
            let (mut j, mut last_pair) = (i + 1, None);
            while j < c.len() {
                if c[j] != '\'' {
                    j += 1;
                } else if j + 1 < c.len() && c[j + 1] == '\'' {
                    last_pair = Some(j);
                    j += 2;
                } else {
                    end = Some(j + 1);
                    break;
                }
            }
            end = end.or(last_pair.map(|p| p + 1));
        } else if c[i] == '"' {
            end = c[i + 1..].iter().position(|&ch| ch == '"').map(|k| i + k + 2);
        }
        if end.is_none() && plain(c[i]) {
            end = Some(c[i..].iter().position(|&ch| !plain(ch)).map_or(c.len(), |k| i + k));
        }
        match end {
            Some(e) => {
                out.push(c[i..e].iter().collect());
                i = e;
            }
            None => i += 1,
        }
    }
    out
}

/// {name: {"command", "args"}} of the MCP rows of a dsh cordis.patch.yml, written as the installer writes them.
fn dsh_servers(text: &str) -> Value {
    let (mut found, mut name): (Map<String, Value>, Option<String>) = (Map::new(), None);
    for line in text.lines() {
        let line = line.trim();
        let (key, value) = line.split_once(": ").unwrap_or((line, ""));
        if key == "serverName" {
            let n = yaml_scalar(value);
            found.insert(n.clone(), json!({}));
            name = Some(n);
        } else if let Some(n) = &name {
            if key == "command" {
                found[n.as_str()]["command"] = json!(yaml_scalar(value));
            } else if key == "args" {
                found[n.as_str()]["args"] = json!(flow_items(value).iter().map(|a| yaml_scalar(a)).collect::<Vec<_>>());
            }
        }
    }
    Value::Object(found)
}

/// Python's text=True output: `\r\n` and a lone `\r` read as `\n` (cmd's echo ends lines with `\r\n`).
fn universal(text: String) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n")
}

fn failed_steps(out: &str) -> usize {
    out.lines().filter(|l| l.starts_with("✗ ")).count()
}

fn running(name: &str) -> bool {
    !win::process_ids(name).is_empty()
}

/// [((major, minor), blender.exe)] from 5.2 on under Program Files, one per version, as the installer finds them.
fn find_blenders() -> Vec<((u32, u32), PathBuf)> {
    let program_files = util::env_nonempty("ProgramFiles").unwrap_or_else(|| r"C:\Program Files".into());
    let mut found: BTreeMap<(u32, u32), PathBuf> = BTreeMap::new();
    for exe in glob(&Path::new(&program_files).join("Blender Foundation"), "", &["blender.exe"]) {
        let folder = exe.parent().unwrap().to_path_buf();
        for n in names(&folder).unwrap_or_default() {
            let Some((a, b)) = n.split_once('.') else { continue };
            let digits = |s: &str| !s.is_empty() && s.chars().all(|c| c.is_ascii_digit());
            if !(digits(a) && digits(b)) {
                continue;
            }
            let (Ok(a), Ok(b)) = (a.parse(), b.parse()) else { continue };
            let named = folder.file_name().is_some_and(|f| f.to_string_lossy() == format!("Blender {a}.{b}"));
            if (a, b) >= (5, 2) && (!found.contains_key(&(a, b)) || named) {
                found.insert((a, b), exe.clone());
            }
        }
    }
    found.into_iter().collect()
}

/// What this run must not change in the user's real setup.
fn real_state() -> Map<String, Value> {
    let home = PathBuf::from(util::env_nonempty("USERPROFILE").unwrap_or_default());
    let mut state = Map::new();
    let claude = or_empty(load_json(&home.join(".claude.json")).unwrap_or(Value::Null));
    state.insert("claude user".into(), get(&claude, "mcpServers"));
    let projects: Map<String, Value> = get(&claude, "projects").as_object().into_iter().flatten()
        .filter(|(_, v)| v.is_object() && crate::live::truthy(&get(v, "mcpServers")))
        .map(|(k, v)| (k.clone(), get(v, "mcpServers")))
        .collect();
    state.insert("claude projects".into(), Value::Object(projects));
    let mut files = vec![home.join(".codex").join("config.toml"), home.join(".cursor").join("mcp.json")];
    files.extend(glob(&home.join(".dsh").join("profiles"), "", &["cordis.patch.yml"]));
    let files: Map<String, Value> =
        files.iter().map(|f| (shown(f), if f.is_file() { json!(digest(f)) } else { Value::Null })).collect();
    state.insert("files".into(), Value::Object(files));
    // Claude desktop rewrites its own configuration while it runs: compare the servers only
    let local = util::env_nonempty("LOCALAPPDATA").map_or_else(|| home.join("AppData").join("Local"), PathBuf::from);
    let roaming = util::env_nonempty("APPDATA").map_or_else(|| home.join("AppData").join("Roaming"), PathBuf::from);
    let mut desktops = glob(&local.join("Claude-Data"), "claude_", &["claude_desktop_config.json"]);
    desktops.extend(glob(&local.join("Packages"), "Claude_",
        &["LocalCache", "Roaming", "Claude", "claude_desktop_config.json"]));
    desktops.extend([roaming.join("Claude").join("claude_desktop_config.json")].into_iter().filter(|p| p.exists()));
    let mut desktops: Vec<String> = desktops.iter().map(|p| shown(p)).collect();
    desktops.sort();
    let servers: Map<String, Value> = desktops.into_iter()
        .map(|f| {
            let servers = get(&or_empty(load_json(Path::new(&f)).unwrap_or(Value::Null)), "mcpServers");
            (f, servers)
        })
        .collect();
    state.insert("claude desktop".into(), Value::Object(servers));
    for v in ["5.2", "5.3"] {
        let folder = roaming.join("Blender Foundation").join("Blender").join(v);
        let prefs = folder.join("config").join("userpref.blend");
        state.insert(format!("blender {v}"), json!({
            "extensions": names(&folder.join("extensions").join("user_default")),
            "userpref": if prefs.is_file() { json!(digest(&prefs)) } else { Value::Null }}));
    }
    let dll = Path::new(INSTALLED);
    state.insert("daz plugins".into(), json!(names(dll.parent().unwrap())));
    state.insert("daz dll".into(), if dll.is_file() { json!(digest(dll)) } else { Value::Null });
    state.insert("dazblendermcp".into(), json!(names(&home.join(".dazblendermcp"))));
    state
}

// ---------------------------------------------------------------- the throwaway folders

struct Paths {
    base: PathBuf,
    package: PathBuf,
    home: PathBuf,
    claude: PathBuf,
    codex: PathBuf,
    dsh: PathBuf,
    blender: PathBuf,
    plugins: PathBuf,
    temp: PathBuf,
    mailbox: PathBuf,
}

/// Variables to set (Some) or remove (None) for a program this run starts.
type Env = Vec<(String, Option<OsString>)>;

fn apply(cmd: &mut Command, env: &Env) {
    for (name, value) in env {
        match value {
            Some(v) => cmd.env(name, v),
            None => cmd.env_remove(name),
        };
    }
}

impl Paths {
    fn new(base: &Path, name: &str) -> Paths {
        let j = |n: &str| base.join(n);
        let p = Paths { base: base.to_path_buf(), package: j("下载 目录").join(name), home: j("家 目录"),
            claude: j("claude 配置"), codex: j("codex 配置"), dsh: j("dsh 配置"), blender: j("blender 配置"),
            plugins: j("daz plugins"), temp: j("temp"), mailbox: j("mailbox") };
        for folder in [&p.home, &p.claude, &p.codex, &p.dsh, &p.blender, &p.plugins, &p.temp] {
            fs::create_dir_all(folder).expect("a throwaway folder");
        }
        p
    }

    fn environ(&self, changes: &[(&str, Option<OsString>)]) -> Env {
        let mut env: Env = [("CLAUDE_CONFIG_DIR", &self.claude), ("CODEX_HOME", &self.codex), ("DSH_HOME", &self.dsh),
            ("BLENDER_USER_RESOURCES", &self.blender), ("TEMP", &self.temp), ("TMP", &self.temp)]
            .iter().map(|(n, p)| (n.to_string(), Some(p.as_os_str().to_owned()))).collect();
        env.push(("DBMCP_NO_PAUSE".into(), Some("1".into())));
        env.extend(["DBMCP_ACTION"].into_iter().chain(mailbox::ENVS).map(|n| (n.to_string(), None)));
        env.extend(changes.iter().map(|(n, v)| (n.to_string(), v.clone())));
        env
    }

    fn sandbox_args(&self) -> Vec<String> {
        vec!["--home".into(), shown(&self.home), "--daz-plugins".into(), shown(&self.plugins)]
    }

    fn claude_json(&self) -> PathBuf {
        self.claude.join(".claude.json")
    }

    fn codex_toml(&self) -> PathBuf {
        self.codex.join("config.toml")
    }

    fn cursor_json(&self) -> PathBuf {
        self.home.join(".cursor").join("mcp.json")
    }

    fn dsh_patch(&self, profile: &str) -> PathBuf {
        self.dsh.join("profiles").join(profile).join("cordis.patch.yml")
    }

    /// With --home the installer looks for Claude desktop under the home's AppData only.
    fn desktop_json(&self) -> PathBuf {
        self.home.join("AppData").join("Local").join("Claude-Data").join("claude_item6").join("claude_desktop_config.json")
    }
}

/// The state before the install: old `daz` registrations (DazScriptServer's) and entries of other servers.
fn seed(p: &Paths) {
    // Claude Code 2.1.337 checks servers in `claude mcp list` only in a trusted folder: trust the one it runs in
    let mut projects = Map::new();
    projects.insert("E:/game".into(), json!({"mcpServers": {"daz": old()}}));
    projects.insert(util::slashes(&p.base), json!({"hasTrustDialogAccepted": true}));
    write(&p.claude_json(), &dumps(&json!({"mcpServers": {"daz": old(), "other": other()}, "projects": projects}), true));
    write(&p.codex_toml(), CODEX);
    write(&p.cursor_json(), &dumps(&cursor(), true));
    write(&p.desktop_json(), &dumps(&desktop_old(), false));
    for profile in ["desktop", "web"] {
        write(&p.dsh.join("profiles").join(profile).join("cordis.yml"), "brand: deepseek\n");
    }
    write(&p.dsh_patch("desktop"), DSH);
}

/// Run install.cmd or uninstall.cmd from `package` the way a console does; (exit code, output).
fn run_script(package: &Path, cwd: &Path, script: &str, args: &[String], env: &Env, timeout_s: u64) -> (Value, String) {
    let quote = |a: &str| if a.contains(' ') || a.is_empty() { format!("\"{a}\"") } else { a.to_string() };
    let words: Vec<String> = std::iter::once(format!("\"{}\"", shown(&package.join(script))))
        .chain(args.iter().map(|a| quote(a))).collect();
    let mut cmd = Command::new("cmd");
    std::os::windows::process::CommandExt::raw_arg(&mut cmd, format!("/d /s /c \"{}\"", words.join(" ")));
    cmd.current_dir(cwd);
    apply(&mut cmd, env);
    let o = util::run_captured(&mut cmd, Duration::from_secs(timeout_s)).unwrap_or_else(|e| panic!("cmd: {e}"));
    (json!(o.code), universal(o.stdout) + &universal(o.stderr))
}

/// A program this run started, killed when it goes out of scope.
struct Killed(Child);

impl Drop for Killed {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

impl Killed {
    /// Python's proc.poll(): its exit code, or None while it runs.
    fn poll(&mut self) -> String {
        match self.0.try_wait() {
            Ok(Some(s)) => s.code().map_or_else(|| "None".into(), |c| c.to_string()),
            _ => "None".into(),
        }
    }
}

// ---------------------------------------------------------------- the run

struct Run {
    p: Paths,
    version: String,
    record: Map<String, Value>,
}

impl Run {
    fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        if let Some(Value::Array(all)) = self.record.get_mut("checks") {
            all.push(json!({"check": name, "ok": ok, "detail": detail}));
        }
        let tail = if ok { String::new() } else { format!(": {}", py_str(&detail)) };
        println!("{}{name}{tail}", if ok { "ok   " } else { "FAIL " });
        ok
    }

    fn output(&mut self, label: &str, code: &Value, out: &str) {
        if let Some(Value::Array(all)) = self.record.get_mut("outputs") {
            all.push(json!({"step": label, "exit": code, "output": out}));
        }
    }

    fn script(&self, script: &str, args: &[String], env: &Env, timeout_s: u64) -> (Value, String) {
        run_script(&self.p.package, &self.p.base, script, args, env, timeout_s)
    }

    // ---- refusals and the running-Blender skip

    fn refusals(&mut self) {
        let p = &self.p;
        // an antivirus or Smart App Control may take the unsigned dbmcp.exe out of the package
        let gutted = p.base.join("缺 exe").join(p.package.file_name().unwrap());
        util::copy_tree(&p.package, &gutted, &|n| n == "dbmcp.exe").expect("a copy of the package");
        let (code, out) = run_script(&gutted, &p.base, "install.cmd", &p.sandbox_args(), &p.environ(&[]), 900);
        let home_data = p.home.join(".dazblendermcp");
        self.output("no dbmcp.exe", &code, &out);
        self.check("a package without dbmcp.exe: install.cmd says so before any change (exit 2)",
            code == 2 && out.contains("发布包里没有 dbmcp.exe") && !home_data.exists(), json!(tail(&out, 800)));

        let p = &self.p;
        let (bad_home, bad_codex) = (p.base.join("坏 配置"), p.base.join("坏 codex"));
        let (bad_json, bad_toml) = ("{\n  // a comment\n  \"mcpServers\": {}\n}\n", "model = \"gpt-6\n");
        write(&bad_home.join(".cursor").join("mcp.json"), bad_json);
        write(&bad_codex.join("config.toml"), bad_toml);
        let args: Vec<String> = ["--home", &shown(&bad_home), "--clients", "cursor,codex", "--skip", "blender,daz"]
            .iter().map(|s| s.to_string()).collect();
        let (code, out) = self.script("install.cmd", &args, &p.environ(&[("CODEX_HOME", Some(bad_codex.clone().into()))]), 900);
        self.output("bad config files", &code, &out);
        let mut left = names(&bad_home.join(".cursor")).unwrap_or_default();
        left.extend(names(&bad_codex).unwrap_or_default());
        self.check("mcp.json with a comment and a broken config.toml: both left alone, no backup, reported (exit 1)",
            code == 1 && read(&bad_home.join(".cursor").join("mcp.json")).as_deref() == Some(bad_json)
                && read(&bad_codex.join("config.toml")).as_deref() == Some(bad_toml)
                && left == ["mcp.json", "config.toml"] && failed_steps(&out) == 2,
            json!(format!("{left:?} {}", tail(&out, 1200))));

        let p = &self.p;
        let stub = p.base.join("stub bin");
        let marker = stub.join("claude was run");
        write(&stub.join("claude.cmd"), &format!("@echo off\r\necho run> \"{}\"\r\nexit /b 1\r\n", shown(&marker)));
        let fake_blender = p.base.join("fake blender").join("blender.exe");
        fs::create_dir_all(fake_blender.parent().unwrap().join("5.2")).expect("a folder");
        write(&fake_blender, "");
        let fake_daz = p.base.join("fake daz");
        fs::create_dir_all(fake_daz.join("plugins")).expect("a folder");
        write(&fake_daz.join("DAZStudio.exe"), "");
        let unguarded = p.base.join("没 重定向 家目录");
        let mut path = stub.as_os_str().to_owned();
        path.push(";");
        path.push(std::env::var_os("PATH").unwrap_or_default());
        let env = p.environ(&[("CLAUDE_CONFIG_DIR", None), ("BLENDER_USER_RESOURCES", None), ("PATH", Some(path))]);
        let args: Vec<String> = ["--home", &shown(&unguarded), "--clients", "claude", "--blender", &shown(&fake_blender),
            "--daz-dir", &shown(&fake_daz)].iter().map(|s| s.to_string()).collect();
        let (code, out) = self.script("install.cmd", &args, &env, 900);
        self.output("--home without the other locations", &code, &out);
        self.check("--home without CLAUDE_CONFIG_DIR, BLENDER_USER_RESOURCES and --daz-plugins: each of the three \
            steps refused, nothing run or copied (exit 1)",
            code == 1 && out.matches(SANDBOX_REFUSAL).count() == 3 && !marker.exists()
                && names(&fake_daz.join("plugins")).is_some_and(|n| n.is_empty()),
            json!(tail(&out, 1500)));
    }

    fn blender_running(&mut self, blenders: &[((u32, u32), PathBuf)]) {
        let p = &self.p;
        let idle_profile = p.base.join("idle blender");
        fs::create_dir_all(&idle_profile).expect("a folder"); // Blender ignores a profile folder that does not exist
        let mut cmd = Command::new(&blenders[0].1);
        cmd.args(["-b", "--factory-startup", "--python-expr", "import time; time.sleep(180)"])
            .env("BLENDER_USER_RESOURCES", &idle_profile).env("TEMP", &p.temp).env("TMP", &p.temp)
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        let idle = Killed(cmd.spawn().unwrap_or_else(|e| panic!("starting Blender: {e}")));
        let _ = wait_until(|| running("blender.exe").then_some(()), 30.0, 0.5);
        let mut args = vec!["--skip".to_string(), "clients,daz".into()];
        args.extend(p.sandbox_args());
        let (code, out) = self.script("install.cmd", &args, &p.environ(&[]), 900);
        drop(idle);
        self.output("blender running", &code, &out);
        let installed = glob(&self.p.blender, "", &["extensions", "user_default", EXT_ID]);
        self.check("a running Blender makes the Blender step skip and say why; nothing installed",
            code == 0 && out.contains("Blender 扩展：跳过。Blender 正开着") && installed.is_empty(), json!(tail(&out, 800)));
    }

    // ---- install

    /// {app: [{"client", "command", "args"}]} as each client's configuration has it now.
    fn registered(&self) -> Value {
        let p = &self.p;
        let servers = |v: Option<Value>| or_empty(get(&or_empty(v.unwrap_or(Value::Null)), "mcpServers"));
        let codex = toml::parse(&read(&p.codex_toml()).unwrap_or_default())
            .unwrap_or_else(|e| panic!("{}: {e}", p.codex_toml().display()));
        let mut sources = vec![("claude".to_string(), servers(load_json(&p.claude_json()))),
            ("codex".to_string(), or_empty(get(&toml::to_json(&toml::Toml::Table(codex)), "mcp_servers"))),
            ("cursor".to_string(), servers(load_json(&p.cursor_json()))),
            ("claude desktop".to_string(), servers(load_json(&p.desktop_json())))];
        for profile in ["desktop", "web"] {
            sources.push((format!("dsh {profile}"), dsh_servers(&read(&p.dsh_patch(profile)).unwrap_or_default())));
        }
        let mut found = Map::new();
        for app in NAMES {
            let rows: Vec<Value> = sources.iter().filter(|(_, s)| s.get(app).is_some())
                .map(|(client, s)| json!({"client": client, "command": get(&s[app], "command"),
                    "args": list(&get(&s[app], "args"))}))
                .collect();
            found.insert(app.into(), json!(rows));
        }
        Value::Object(found)
    }

    fn install(&mut self, blenders: &[((u32, u32), PathBuf)]) -> Value {
        let (code, out) = self.script("install.cmd", &self.p.sandbox_args(), &self.p.environ(&[]), 1200);
        self.output("install", &code, &out);
        self.check("install.cmd: every step done (exit 0)",
            code == 0 && out.contains("安装完成。") && !out.contains('✗') && !out.contains('–'), json!(tail(&out, 2500)));
        self.check("the Claude Code project-local `daz` that hides the new one is reported with its fix",
            out.contains("项目 E:/game 的本地登记 daz 会盖住这次的登记") && out.contains("claude mcp remove daz -s local"),
            json!(tail(&out, 1500)));
        let p = &self.p;
        let server = p.home.join(".dazblendermcp").join("server").join("dbmcp.exe");
        let record = or_empty(load_json(&p.home.join(".dazblendermcp").join("install.json")).unwrap_or(Value::Null));
        let same = server.is_file() && digest(&server) == digest(&p.package.join("dbmcp.exe"));
        let version = self.version.clone();
        self.check("dbmcp.exe copied into ~/.dazblendermcp/server, the release's file; the record names it",
            same && get(&record, "exe") == shown(&server) && get(&record, "version") == version.as_str(), record);

        let reg = self.registered();
        self.record.insert("registered".into(), reg.clone());
        for app in NAMES {
            let rows = list(&reg[app]);
            let mut clients: Vec<String> = rows.iter().map(|r| py_str(at(r, "client"))).collect();
            clients.sort();
            // Cursor gets the 8.3 form of a path with spaces: compare files, not paths
            let ok = clients == ["claude", "claude desktop", "codex", "cursor", "dsh desktop", "dsh web"]
                && rows.iter().all(|r| {
                    let command = PathBuf::from(r["command"].as_str().unwrap_or(""));
                    r["args"] == json!(["serve", "--app", app]) && command.is_file() && same_file(&command, &server)
                });
            self.check(&format!("`{app}` registered in Claude Code, Claude desktop, Codex, Cursor and both dsh profiles \
                with that dbmcp.exe"), ok, reg[app].clone());
        }

        let p = &self.p;
        let claude = or_empty(load_json(&p.claude_json()).unwrap_or(Value::Null));
        let servers = get(&claude, "mcpServers");
        let local = get(&get(&get(&claude, "projects"), "E:/game"), "mcpServers");
        self.check("Claude Code: the old `daz` replaced, `other` and the project-local `daz` kept",
            py_eq(&get(&servers, "other"), &other()) && py_eq(&local, &json!({"daz": old()})), servers);
        let p = &self.p;
        let parse = |text: &str| toml::to_json(&toml::Toml::Table(toml::parse(text).expect("TOML")));
        let codex = parse(&read(&p.codex_toml()).unwrap_or_default());
        let servers = get(&codex, "mcp_servers");
        let mut rest = codex.clone();
        rest["mcp_servers"] = Value::Object(servers.as_object().into_iter().flatten()
            .filter(|(k, _)| !NAMES.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect());
        let timeouts = NAMES.iter().all(|n| {
            py_eq(&get(&get(&servers, n), "startup_timeout_sec"), &json!(30))
                && py_eq(&get(&get(&servers, n), "tool_timeout_sec"), &json!(120))
        });
        self.check("Codex: timeouts set, everything else as it was without the old `daz`",
            py_eq(&rest, &parse(CODEX_WITHOUT_DAZ)) && timeouts, servers);
        let cursor_now = or_empty(load_json(&self.p.cursor_json()).unwrap_or(Value::Null));
        self.check("Cursor: `other` kept",
            py_eq(&get(&get(&cursor_now, "mcpServers"), "other"), &cursor()["mcpServers"]["other"]), cursor_now);
        let claude_desktop = or_empty(load_json(&self.p.desktop_json()).unwrap_or(Value::Null));
        let servers = get(&claude_desktop, "mcpServers");
        let without = |v: &Value| {
            let mut v = v.clone();
            v["mcpServers"] = Value::Null;
            v
        };
        let shapes = NAMES.iter().all(|n| {
            let mut keys: Vec<&String> = servers.get(n).and_then(Value::as_object).into_iter().flatten().map(|(k, _)| k)
                .collect();
            keys.sort();
            keys == ["args", "command"]
        });
        self.check("Claude desktop: the old `daz` replaced (command and args, no type), `other` and the other \
            settings kept (plan item 28)",
            py_eq(&without(&claude_desktop), &without(&desktop()))
                && py_eq(&get(&servers, "other"), &desktop()["mcpServers"]["other"]) && shapes,
            claude_desktop);
        let patch = read(&self.p.dsh_patch("desktop")).unwrap_or_default();
        self.check("dsh: the other rows kept, the tool-call timeout set, tools loaded on demand (plan item 14)",
            patch.starts_with(DSH_WITHOUT_DAZ.trim_end_matches('\n')) && !patch.contains("daz-mcp-server")
                && patch.contains("toolCallTimeoutMs: 120000")
                && patch.matches("\n        toolLoading: on-demand\n").count() == NAMES.len(),
            json!(patch));
        let today: String = win::local_compact().chars().take(8).collect();
        let p = &self.p;
        let originals = [(p.codex_toml(), CODEX.to_string()), (p.cursor_json(), dumps(&cursor(), true)),
            (p.dsh_patch("desktop"), DSH.to_string()), (p.desktop_json(), dumps(&desktop_old(), false))];
        let backups: Map<String, Value> = originals.iter().map(|(path, original)| {
            let mut backup = path.as_os_str().to_owned();
            backup.push(format!(".bak-{today}-dbmcp"));
            (shown(path), json!(read(Path::new(&backup)).as_deref() == Some(original.as_str())))
        }).collect();
        self.check("a backup of each file that was there before, equal to the original",
            backups.values().all(|v| *v == true), Value::Object(backups));

        for ((a, b), _) in blenders {
            let folder = self.p.blender.join(format!("{a}.{b}"));
            let manifest = folder.join("extensions").join("user_default").join(EXT_ID).join("blender_manifest.toml");
            self.check(&format!("Blender {a}.{b}: the extension is in its own profile"), manifest.is_file(),
                json!(shown(&folder)));
        }
        let dll = self.p.plugins.join(DLL);
        let copied = dll.is_file() && digest(&dll) == digest(&self.p.package.join("daz").join(DLL));
        self.check("Daz Studio plugin copied, the release's file", copied, json!(shown(&dll)));

        let mut cmd = Command::new(util::which("claude").unwrap_or_else(|| "claude".into()));
        cmd.args(["mcp", "list"]).current_dir(&self.p.base);
        apply(&mut cmd, &self.p.environ(&[]));
        let o = util::run_captured(&mut cmd, Duration::from_secs(300)).unwrap_or_else(|e| panic!("claude: {e}"));
        let listed = universal(o.stdout) + &universal(o.stderr);
        self.output("claude mcp list", &json!(o.code), &listed);
        let connects = NAMES.iter().all(|app| {
            let start = format!("{app}: ");
            listed.lines().any(|l| l.strip_prefix(&start).is_some_and(|rest| rest.contains("Connected")))
        });
        self.check("`claude mcp list` connects to daz and blender", connects, json!(tail(&listed, 1500)));

        let (code, out) = self.script("status.cmd", &self.p.sandbox_args(), &self.p.environ(&[]), 600);
        self.output("status", &code, &out);
        let mut wanted: Vec<String> = ["✓ Claude Code：daz 和 blender 已登记", "✓ Claude 桌面版：daz 和 blender 已登记",
            "✓ Codex：daz 和 blender 已登记", "✓ Cursor（Grok Build）：daz 和 blender 已登记", "✓ dsh（",
            "与发布包里的相同", "✓ DAZ Studio 插件：已安装"].iter().map(|s| s.to_string()).collect();
        wanted.extend(blenders.iter().map(|((a, b), _)| format!("✓ Blender {a}.{b}：扩展 {version} 已安装并启用")));
        wanted.extend(["! 项目 ".to_string(), "没有发现问题。".to_string()]);
        let missing: Vec<&String> = wanted.iter().filter(|w| !out.contains(w.as_str())).collect();
        self.check("status.cmd, the self-check, finds nothing wrong: the server, each client, each Blender and the \
            plugin pass, the Claude Code project-local daz is noted (plan item 26)",
            code == 0 && !out.contains('✗') && missing.is_empty(),
            if missing.is_empty() { json!(tail(&out, 1500)) } else { json!(missing) });
        reg
    }

    // ---- use

    fn use_blender(&mut self, reg: &Value, blenders: &[((u32, u32), PathBuf)]) {
        for ((a, b), exe) in blenders {
            let name = format!("{a}.{b}");
            let root = self.p.mailbox.join(format!("blender {name}"));
            let log = fs::File::create(self.p.base.join(format!("blender {name}.txt"))).expect("the Blender log");
            let mut cmd = Command::new(exe);
            cmd.args(["-b", "--command", "dbmcp", "--max-seconds", "300"])
                .env("BLENDER_USER_RESOURCES", self.p.blender.join(&name)).envs(util::mailbox_env(&root))
                .env("TEMP", &self.p.temp).env("TMP", &self.p.temp).env_remove("BLENDER_USER_SCRIPTS")
                .stdin(Stdio::null()).stdout(log.try_clone().expect("the log")).stderr(log);
            let mut proc = Killed(cmd.spawn().unwrap_or_else(|e| panic!("starting Blender {name}: {e}")));
            let pid = proc.0.id();
            let listening = || mailbox::is_listening(&root, "blender", i64::from(pid));
            let _ = wait_until(|| (listening() || matches!(proc.0.try_wait(), Ok(Some(_)))).then_some(()), 90.0, 0.5);
            let up = listening();
            let poll = proc.poll();
            self.check(&format!("Blender {name}: `--command dbmcp` from the installed extension listens"), up,
                json!(format!("exit {poll}")));
            if up {
                for r in list(&reg["blender"]) {
                    self.call(&r, &root, "blender", pid, &format!("Blender {name}"));
                }
            }
        }
    }

    fn call(&mut self, reg: &Value, root: &Path, app: &str, pid: u32, label: &str) -> bool {
        let client_name = py_str(at(reg, "client"));
        let name = format!("{client_name}: the registered {app} command reaches {label} (pid {pid})");
        let log = self.p.base.join(format!("server {client_name} {app}.txt"));
        match reach(reg, root, &log, "item6") {
            Err(what) => self.check(&name, false, json!(what)),
            Ok((server_info, r, seconds)) => {
                let info = if is_error(&r) { json!({}) } else { data_of(&r) };
                let ok = get(&server_info, "name") == format!("dazblender-mcp-{app}").as_str()
                    && info.get("pid").and_then(Value::as_i64) == Some(i64::from(pid));
                self.check(&name, ok, json!(format!("{server_info} {} ({seconds} s)", clip(&text_of(&r), 300))))
            }
        }
    }

    fn use_daz(&mut self, reg: &Value) {
        let p = &self.p;
        let release_dll = p.package.join("daz").join(DLL);
        if !(Path::new(INSTALLED).is_file() && digest(Path::new(INSTALLED)) == digest(&release_dll)) {
            self.check("the plugin Daz Studio loads is the release's (installing it needs the user's approval)", false,
                json!(INSTALLED));
            return;
        }
        let job = p.base.join("job.json");
        fs::write(&job, util::ascii_json(&json!({"registered": reg["daz"], "negative": {
            "exe": shown(&p.package.join("dbmcp.exe")), "home": shown(&p.base.join("daz 开着 家目录")),
            "plugins": shown(&p.base.join("daz 开着 plugins"))}}))).expect("job.json");
        let script = util::mcp().join("tests").join("install").join("item6_daz.dsa");
        let args: Vec<String> = ["--script", &shown(&script), "--instance", "Item6", "--job", &shown(&job), "--timeout",
            "300", "--then-check", "6", "--then-timeout", "300"].iter().map(|s| s.to_string()).collect();
        let r = daz_run(&args);
        let Some(run) = r.run.clone().filter(|_| r.exit != 3) else {
            let driver = r.output();
            self.record.insert("daz_driver".into(), json!(driver));
            self.check("isolated Daz Studio run", false, json!(driver));
            return;
        };
        self.record.insert("daz_run".into(), json!(shown(&run)));
        let summary = or_empty(run_json(&run.join("summary.json")).unwrap_or(Value::Null));
        match run_json(&run.join("check.json")) {
            Some(inner) => {
                for c in list(&get(&inner, "checks")) {
                    self.check(&py_str(at(&c, "check")), at(&c, "ok") == true, at(&c, "detail").clone());
                }
            }
            None => {
                self.check("the Daz check (accept daz-check 6) ran", false, get(&summary, "thenExit"));
            }
        }
        let profile = get(&summary, "realProfile");
        let unchanged = profile.as_object().is_some_and(|m| {
            !m.is_empty() && m.values().all(|v| v == "unchanged" || v == "changed, restored")
        });
        self.check("Daz: real profile and DazScriptServer settings and token unchanged", unchanged, profile);
        let removed = crate::live::truthy(&get(&summary, "instanceRemoved"))
            && !crate::live::truthy(&get(&summary, "leftAfterCleanup"));
        self.check("Daz: instance folder and key removed", removed,
            json!({"created": get(&summary, "instanceCreated"), "left": get(&summary, "leftAfterCleanup")}));
    }

    // ---- uninstall

    fn uninstall(&mut self, blenders: &[((u32, u32), PathBuf)]) {
        let (code, out) = self.script("uninstall.cmd", &self.p.sandbox_args(), &self.p.environ(&[]), 900);
        self.output("uninstall", &code, &out);
        self.check("uninstall.cmd: every step done (exit 0)",
            code == 0 && out.contains("卸载完成。") && !out.contains('✗'), json!(tail(&out, 2500)));
        let claude = or_empty(load_json(&self.p.claude_json()).unwrap_or(Value::Null));
        let local = get(&get(&get(&claude, "projects"), "E:/game"), "mcpServers");
        self.check("Claude Code: only `other` left; the project-local `daz` kept",
            py_eq(&get(&claude, "mcpServers"), &json!({"other": other()})) && py_eq(&local, &json!({"daz": old()})),
            json!({"user": get(&claude, "mcpServers"), "projects": get(&claude, "projects")}));
        let codex = read(&self.p.codex_toml());
        self.check("Codex: config.toml is the original without the old `daz`",
            codex.as_deref() == Some(CODEX_WITHOUT_DAZ), json!(codex));
        let cursor_now = or_empty(load_json(&self.p.cursor_json()).unwrap_or(Value::Null));
        self.check("Cursor: only `other` left",
            py_eq(&get(&cursor_now, "mcpServers"), &json!({"other": cursor()["mcpServers"]["other"]})), cursor_now);
        let desktop_now = load_json(&self.p.desktop_json()).unwrap_or(Value::Null);
        self.check("Claude desktop: the configuration is the original without the old `daz`",
            py_eq(&desktop_now, &desktop()), desktop_now.clone());
        let patch = read(&self.p.dsh_patch("desktop"));
        self.check("dsh: the desktop patch is the original without the old `daz`; the one the installer made is gone",
            patch.as_deref() == Some(DSH_WITHOUT_DAZ) && !self.p.dsh_patch("web").exists(), json!(patch));
        let left: Vec<String> =
            glob(&self.p.blender, "", &["extensions", "user_default", EXT_ID]).iter().map(|p| shown(p)).collect();
        self.check("Blender 5.2 and 5.3: the extension removed", left.is_empty() && blenders.len() == 2, json!(left));
        let gone = !self.p.plugins.join(DLL).exists();
        self.check("Daz Studio plugin removed", gone, json!(""));
        let gone = !self.p.home.join(".dazblendermcp").exists();
        self.check("~/.dazblendermcp removed", gone, json!(""));
    }
}

/// The registered command `reg` started as its client would start it, on the mailbox `root`, asked for get_app_info:
/// (its serverInfo, the result, seconds); what stopped it, said.
fn reach(reg: &Value, root: &Path, log: &Path, name: &str) -> Result<(Value, Value, f64), String> {
    catch_unwind(AssertUnwindSafe(|| {
        let mut cmd = Command::new(py_str(at(reg, "command")));
        cmd.args(list(at(reg, "args")).iter().map(py_str)).envs(util::mailbox_env(root));
        let client = Client::command(&mut cmd, log, name);
        let asked = catch_unwind(AssertUnwindSafe(|| client.tool_with("get_app_info", json!({}), 60.0, None)));
        client.close();
        match asked {
            Ok((r, seconds)) => (client.server_info.clone(), r, seconds),
            Err(payload) => std::panic::resume_unwind(payload),
        }
    }))
    .map_err(|payload| panic_text(&*payload))
}

pub fn main(mut args: Vec<String>) -> u8 {
    let package = match util::take_value(&mut args, "--package") {
        Ok(v) => v,
        Err(_) => {
            println!("{USAGE}");
            return 2;
        }
    };
    let (no_daz, keep) = (util::take_flag(&mut args, "--no-daz"), util::take_flag(&mut args, "--keep"));
    if !args.is_empty() {
        println!("{USAGE}");
        return 2;
    }
    let version = version();
    let name = format!("DazBlenderMCP-{version}");
    let package = package.map_or_else(|| util::mcp().join("release").join(&name), PathBuf::from);
    if !package.join("install.cmd").is_file() {
        println!("no release at {}: cargo xtask build-release first", shown(&package));
        return 2;
    }
    let open: Vec<&str> = ["blender.exe", "dazstudio.exe"].into_iter().filter(|n| running(n)).collect();
    if !open.is_empty() {
        println!("{} is running: the acceptance needs every Daz Studio and Blender closed (it never closes one it did \
            not start)", open.join(", "));
        return 3;
    }
    let blenders = find_blenders();
    if blenders.iter().map(|(v, _)| *v).collect::<Vec<_>>() != [(5, 2), (5, 3)] {
        println!("needs Blender 5.2 and 5.3 under Program Files, found {blenders:?}");
        return 2;
    }
    let started = win::local_compact();
    let base = util::mcp().join("work").join("install-runs").join(format!("item6 验收 {started}"));
    let p = Paths::new(&base, &name);
    util::copy_tree(&package, &p.package, &|_| false).expect("a copy of the package");
    let mut record = Map::new();
    record.insert("started".into(), json!(started));
    record.insert("package".into(), json!(shown(&package)));
    record.insert("base".into(), json!(shown(&base)));
    record.insert("checks".into(), json!([]));
    record.insert("outputs".into(), json!([]));
    let before = real_state();
    let mut run = Run { p, version, record };
    let sums = read(&run.p.package.join("SHA256SUMS.txt")).unwrap_or_default();
    let bad: Vec<&str> = sums.lines().filter(|line| {
        let (sum, file) = line.split_once("  ").unwrap_or((line, ""));
        digest(&run.p.package.join(file)) != sum
    }).collect();
    let all_match = !sums.is_empty() && bad.is_empty();
    run.check("SHA256SUMS.txt matches every file of the package", all_match, json!(bad));
    seed(&run.p);
    let steps = catch_unwind(AssertUnwindSafe(|| {
        run.refusals();
        run.blender_running(&blenders);
        let reg = run.install(&blenders);
        run.use_blender(&reg, &blenders);
        if !no_daz {
            run.use_daz(&reg);
        }
        run.uninstall(&blenders);
    }));
    let after = real_state();
    let changed: Map<String, Value> = before.iter().filter(|(k, v)| after.get(*k) != Some(*v))
        .map(|(k, v)| (k.clone(), json!({"before": v, "after": after.get(k)}))).collect();
    run.check("the user's real registrations, Blender profiles, Daz plugins and ~/.dazblendermcp unchanged",
        changed.is_empty(), Value::Object(changed));
    if !keep {
        for _ in 0..10 {
            let _ = fs::remove_dir_all(&base);
            if !base.exists() {
                break;
            }
            std::thread::sleep(Duration::from_secs(1));
        }
        run.check("throwaway folders removed", !base.exists(), json!(shown(&base)));
    }
    let stopped = steps.err().map(|payload| panic_text(&*payload));
    if let Some(what) = &stopped {
        println!("the acceptance stopped: {what}");
        run.record.insert("error".into(), json!(what));
    }
    let path = util::mcp().join("work").join("install-runs").join(format!("item6-{started}.json"));
    let _ = fs::create_dir_all(path.parent().unwrap());
    let ok = stopped.is_none() && list(&run.record["checks"]).iter().all(|c| c["ok"] == true);
    write_json(&path, &Value::Object(run.record));
    println!("record: {}", shown(&path));
    println!("item 6 acceptance: {}", if ok { "PASS" } else { "FAIL" });
    if ok { 0 } else { 1 }
}

// ---------------------------------------------------------------- the check while Daz Studio runs

/// `accept daz-check 6 <run folder>` (daz-run --then-check, outside the MSIX package): job.json lists the `daz`
/// command each client got from the installer ({"registered": [{"client", "command", "args"}]}). Each command is
/// started as the client would start it, with ROPEWAY_MAILBOX set to the run's mailbox (<run>/dazblender-mailbox, where the
/// instance's plugin listens), and asked for get_app_info: the answer must come from this Daz Studio (daz.pid). Then,
/// with job.json's "negative" folders, the package's installer runs once more while this Daz Studio is open and must
/// skip the Daz step. Writes check.json into the run folder; exit code 0 = every check passed.
pub fn check_main(args: Vec<String>) -> u8 {
    let Some(run) = args.first().map(PathBuf::from) else {
        println!("usage: cargo xtask accept daz-check 6 <run folder>");
        return 2;
    };
    let job = run_json(&run.join("job.json")).expect("job.json");
    let pid: i64 = fs::read_to_string(run.join("daz.pid")).expect("daz.pid").trim().parse().expect("daz.pid");
    let root = run.join("dazblender-mailbox");
    let mut checks = Vec::new();
    for reg in list(&get(&job, "registered")) {
        let client = py_str(at(&reg, "client"));
        let name = format!("{client}: the registered daz command reaches this Daz Studio (pid {pid})");
        let (ok, detail) = match reach(&reg, &root, &run.join(format!("server-{client}-stderr.txt")), "item6-check") {
            Err(what) => (false, what),
            Ok((server_info, r, seconds)) => {
                let info = if is_error(&r) { json!({}) } else { data_of(&r) };
                let ok = get(&server_info, "name") == "dazblender-mcp-daz"
                    && info.get("pid").and_then(Value::as_i64) == Some(pid);
                let detail = if ok {
                    format!("{}, pid {}, {seconds} s", py_str(&get(&server_info, "name")), py_str(&get(&info, "pid")))
                } else {
                    clip(&text_of(&r), 500)
                };
                (ok, detail)
            }
        };
        println!("{}{name}: {detail}", if ok { "ok   " } else { "FAIL " });
        checks.push(json!({"check": name, "ok": ok, "detail": detail}));
    }
    let neg = get(&job, "negative");
    if crate::live::truthy(&neg) {
        // the package's installer while this Daz Studio runs: the Daz step waits, nothing is copied
        let plugins = PathBuf::from(py_str(at(&neg, "plugins")));
        fs::create_dir_all(&plugins).expect("the plugins folder");
        let mut cmd = Command::new(py_str(at(&neg, "exe")));
        cmd.args(["install", "--skip", "clients,blender", "--home"]).arg(py_str(at(&neg, "home")))
            .arg("--daz-plugins").arg(&plugins);
        let o = util::run_captured(&mut cmd, Duration::from_secs(300)).unwrap_or_else(|e| panic!("the installer: {e}"));
        let out = universal(o.stdout) + &universal(o.stderr);
        let ok = o.code == Some(0) && out.contains("DAZ Studio 插件：跳过。DAZ Studio 正开着") && !plugins.join(DLL).exists();
        let name = "with Daz Studio open the installer skips the Daz step, says why and copies nothing";
        println!("{}{name}", if ok { "ok   " } else { "FAIL " });
        checks.push(json!({"check": name, "ok": ok, "detail": tail(&out, 1500)}));
    }
    let ok = !checks.is_empty() && checks.iter().all(|c| c["ok"] == true);
    write_json(&run.join("check.json"), &json!({"checks": checks}));
    if ok { 0 } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dsh_rows_are_read_as_python_read_them() {
        let text = "- insert:\n    - id: mcp-daz\n      config:\n        serverName: daz\n        command: 'C:\\x y\\dbmcp.exe'\n\
            \x20       args: [ 'serve', '--app', 'daz' ]\n    - id: mcp-blender\n      config:\n        serverName: \"blender\"\n\
            \x20       args: [serve, \"--app\", 'it''s']\n";
        assert_eq!(dsh_servers(text), json!({"daz": {"command": "C:\\x y\\dbmcp.exe", "args": ["serve", "--app", "daz"]},
            "blender": {"args": ["serve", "--app", "it's"]}}));
        assert_eq!(dsh_servers("command: x\n"), json!({}));
    }

    #[test]
    fn flow_items_follow_the_regular_expression() {
        assert_eq!(flow_items("[ 'a', \"b c\", d ]"), ["'a'", "\"b c\"", "d"]);
        assert_eq!(flow_items("['it''s', 'x']"), ["'it''s'", "'x'"]);
        // no closing quote: the regular expression backtracks to the last pair, or takes the run of plain characters
        assert_eq!(flow_items("'ab''"), ["'ab'", "'"]);
        assert_eq!(flow_items("'ab"), ["'ab"]);
        assert_eq!(flow_items("\"ab"), ["\"ab"]);
        assert_eq!(yaml_scalar(" 'it''s' "), "it's");
        assert_eq!(yaml_scalar("'"), "");
        assert_eq!(yaml_scalar("\"x\"\""), "x");
    }

    #[test]
    fn the_seeded_files_are_written_as_python_wrote_them() {
        assert_eq!(dumps(&cursor(), true), "{\n  \"mcpServers\": {\n    \"daz\": {\n      \"command\": \"npx\",\n      \
            \"args\": [\n        \"daz-mcp-server\"\n      ]\n    },\n    \"other\": {\n      \"command\": \"other.exe\"\n    \
            }\n  }\n}");
        assert!(dumps(&desktop_old(), false).contains("\"名字\": \"张三\""));
        let parsed = toml::to_json(&toml::Toml::Table(toml::parse(CODEX).unwrap()));
        assert_eq!(parsed["mcp_servers"]["node_repl"]["command"], r"C:\Tools\node_repl.exe");
        assert_eq!(parsed["mcp_servers"]["daz"]["env"]["DAZ_PORT"], "18811");
        assert_eq!(failed_steps("✗ a\n✓ b\n ✗ c\n✗ d"), 2);
        assert_eq!(universal("a\r\nb\rc\n".into()), "a\nb\nc\n");
    }
}
