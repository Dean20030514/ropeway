// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept install [--zip <zip>] [--g9 <package>] [--only fresh,ferry,mcp,both,window] [--no-daz] [--keep]`,
//! from any folder: root plan item 72's acceptance, the release zip installed, used, moved to and removed in throwaway
//! homes (heavy: Blender 5.2 and 5.3 many times in the background; without --no-daz three isolated Daz Studio runs).
//!
//! The zip (default release/Ropeway-<version>.zip) is checked against its .sha256 and unzipped into a folder whose path
//! has spaces and Chinese, under bridge/work/install-runs/. Each part below has a home of its own there, and every
//! location the installer writes to is redirected into it: --home (Claude desktop's configuration and the temporary
//! folder are under its AppData), --content-dir, --daz-plugins, BLENDER_USER_RESOURCES (one profile per version),
//! CLAUDE_CONFIG_DIR, CODEX_HOME, DSH_HOME.
//!   fresh    (fresh.rs) nothing of ours before; the clients hold DazScriptServer's old `daz` and other entries.
//!            Refusals: a package without its other files, configurations that do not parse, a location not redirected.
//!            A running Blender makes the Blender step skip. Installed: every file the package's, every client
//!            registered with everything else kept and backed up, `claude mcp list` connects, `status` finds nothing.
//!            Used: each client's command reaches Blender 5.2 and 5.3 and (daz.rs) an isolated Daz Studio, the menu
//!            items and a G9 round trip work with the installed files only; the installed extension imports a G9
//!            package exactly as the repository's. A compiled module that does not load is found by `status` and
//!            mended by installing again, which keeps the preferences. Uninstalled: nothing left.
//!   ferry    (migrate.rs) over Ferry 0.4.0 (bridge/release/Ferry-0.4.0), installed by its own install.cmd
//!   mcp      over DazBlenderMCP 0.2.0's last build (mcp/work/real-install/20261216-cd7af55), by its own installer
//!   both     over both together, as in the user's real setup, with a script the user changed and a program of the old
//!            version still listening
//!            After each: nothing of the old one left, its preferences, registrations' env and arguments moved over.
//!   window   (window.rs) ropeway.exe opened by Explorer as a double click does: it gets a window of its own, shows the
//!            menu, does what is typed and stays until Enter
//! The user's real registrations, Blender profiles, Daz plugins and scripts folders, ~/.ropeway, ~/.dazblendermcp and
//! %LOCALAPPDATA%\Ferry are compared before and after. Without --no-daz the release's DLL must be the one in Daz's
//! plugins folder (putting it there needs the user's approval) and our scripts in no real content directory
//! (`real_daz`). --keep keeps the throwaway folders.
//!
//! Writes bridge/work/install-runs/<time>.json; exit 0 = every check passed, 1 = one failed, 2 = usage or something
//! missing, 3 = Daz Studio or Blender is open (never closed here).

mod clients;
mod daz;
mod fresh;
mod migrate;
mod window;

pub use daz::check_main;
pub use window::main as window_main;

use super::bridge::{self, SCRIPTS_FOLDER};
use super::daz::{INSTALLED, run_json};
use super::daz5a::list;
use crate::blender_ext::ID as EXTENSION;
use crate::daz_plugin::DLL;
use crate::live::client::Client;
use crate::live::{at, clip, data_of, get, is_error, panic_text, py_str, tail, text_of, truthy, write_json};
use crate::release;
use crate::util::{self, take_flag, take_value};
use clients::{load_json, or_empty, read};
use dazblender_mailbox::mailbox;
use dbb_format::schema::FORMAT_VERSION;
use serde_json::{Map, Value, json};
use std::ffi::OsString;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

const USAGE: &str = "usage: cargo xtask accept install [--zip <release zip>] [--g9 <package folder>] \
                     [--only fresh,ferry,mcp,both,window] [--no-daz] [--keep]";
const PARTS: [&str; 5] = ["fresh", "ferry", "mcp", "both", "window"];
const EXE: &str = "ropeway.exe";
/// The MCP servers' names in the clients.
const NAMES: [&str; 2] = ["daz", "blender"];
const VERSIONS: [&str; 2] = crate::blender::VERSIONS;

// ---------------------------------------------------------------- files

fn digest(path: &Path) -> Option<String> {
    path.is_file().then(|| sha256::file(path).unwrap_or_else(|e| panic!("{}: {e}", path.display())))
}

/// Both files there with the same content.
fn same_content(a: &Path, b: &Path) -> bool {
    digest(a).is_some_and(|a| Some(a) == digest(b))
}

/// Both paths there, naming the same file.
fn same_file(a: &Path, b: &Path) -> bool {
    matches!((fs::canonicalize(a), fs::canonicalize(b)), (Ok(x), Ok(y)) if x == y)
}

/// The names in a folder, sorted; None when it is not there.
fn names(folder: &Path) -> Option<Vec<String>> {
    let entries = fs::read_dir(folder).ok()?;
    let mut found: Vec<String> = entries.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    found.sort();
    Some(found)
}

fn shown(path: &Path) -> String {
    path.display().to_string()
}

/// `dir/<name starting with prefix>/<rest>` for each that exists.
fn below(dir: &Path, prefix: &str, rest: &[&str]) -> Vec<PathBuf> {
    let starts = |n: &String| n.to_lowercase().starts_with(&prefix.to_lowercase());
    let found = names(dir).unwrap_or_default().into_iter().filter(starts);
    found.map(|n| rest.iter().fold(dir.join(n), |p, part| p.join(part))).filter(|p| p.exists()).collect()
}

fn unzip(zip_file: &Path, folder: &Path) -> Result<(), String> {
    let data = fs::read(zip_file).map_err(|e| format!("{}: {e}", zip_file.display()))?;
    for entry in zip::entries(&data)? {
        let name = Path::new(&entry.name);
        if !name.components().all(|c| matches!(c, Component::Normal(_))) {
            return Err(format!("{}: a path that leaves the folder: {}", zip_file.display(), entry.name));
        }
        let path = folder.join(name);
        let write = |path: &Path, bytes: Vec<u8>| -> std::io::Result<()> {
            fs::create_dir_all(path.parent().expect("in the folder"))?;
            fs::write(path, bytes)
        };
        let done = if entry.name.ends_with('/') { fs::create_dir_all(&path) } else { write(&path, zip::read(&data, &entry)?) };
        done.map_err(|e| format!("{}: {e}", path.display()))?;
    }
    Ok(())
}

/// Python's text=True output: `\r\n` and a lone `\r` read as `\n`.
fn universal(text: &str) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n")
}

fn running(name: &str) -> bool {
    !win::process_ids(name).is_empty()
}

// ---------------------------------------------------------------- what must not change

/// The user's real setup where an installer that is not redirected would write: the registrations, and names and
/// checksums of files.
fn real_state() -> Map<String, Value> {
    let folder = |name: &str| PathBuf::from(util::env_nonempty(name).unwrap_or_default());
    let (home, local, roaming) = (folder("USERPROFILE"), folder("LOCALAPPDATA"), folder("APPDATA"));
    let mut state = Map::new();
    let claude = or_empty(load_json(&home.join(".claude.json")).unwrap_or(Value::Null));
    state.insert("claude user".into(), get(&claude, "mcpServers"));
    let projects: Map<String, Value> = get(&claude, "projects").as_object().into_iter().flatten()
        .filter(|(_, v)| v.is_object() && truthy(&get(v, "mcpServers")))
        .map(|(k, v)| (k.clone(), get(v, "mcpServers")))
        .collect();
    state.insert("claude projects".into(), Value::Object(projects));
    // Claude desktop rewrites its own configuration while it runs: compare the servers only
    let mut desktops = below(&local.join("Claude-Data"), "claude_", &["claude_desktop_config.json"]);
    desktops.extend(below(&local.join("Packages"), "Claude_",
        &["LocalCache", "Roaming", "Claude", "claude_desktop_config.json"]));
    desktops.push(roaming.join("Claude").join("claude_desktop_config.json"));
    for file in desktops {
        state.insert(shown(&file), get(&or_empty(load_json(&file).unwrap_or(Value::Null)), "mcpServers"));
    }
    let mut files = vec![home.join(".codex").join("config.toml"), home.join(".cursor").join("mcp.json"),
        PathBuf::from(INSTALLED)];
    files.extend(below(&home.join(".dsh").join("profiles"), "", &["cordis.patch.yml"]));
    let plugins = files[2].parent().expect("the plugins folder").to_path_buf();
    let mut folders = vec![plugins, home.join(".ropeway"), home.join(".ropeway").join("server"),
        home.join(".dazblendermcp"), home.join(".dazblendermcp").join("server"), local.join("Ferry")];
    for dir in bridge::real_content_dirs() {
        folders.extend(["Ropeway", "DazBlenderBridge"].map(|n| dir.join("Scripts").join(n)));
    }
    for v in VERSIONS {
        let profile = roaming.join("Blender Foundation").join("Blender").join(v);
        folders.push(profile.join("extensions").join("user_default"));
        files.push(profile.join("config").join("userpref.blend"));
    }
    state.extend(files.iter().map(|f| (shown(f), json!(digest(f)))));
    state.extend(folders.iter().map(|f| (shown(f), json!(names(f)))));
    state
}

// ---------------------------------------------------------------- a throwaway home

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

/// The folders one part's installer and programs are pointed at.
struct Home {
    base: PathBuf,
    /// Stands for %USERPROFILE%.
    home: PathBuf,
    /// Stands for %TEMP%, where it is in a real profile.
    temp: PathBuf,
    claude: PathBuf,
    codex: PathBuf,
    dsh: PathBuf,
    /// A folder with a Blender profile per version.
    blender: PathBuf,
    plugins: PathBuf,
    content: PathBuf,
}

impl Home {
    fn new(base: PathBuf) -> Home {
        let j = |n: &str| base.join(n);
        let home = j("家 目录");
        let h = Home { temp: home.join("AppData").join("Local").join("Temp"), home, claude: j("claude 配置"),
            codex: j("codex 配置"), dsh: j("dsh 配置"), blender: j("blender 配置"), plugins: j("daz plugins"),
            content: j("内容 目录"), base };
        for folder in [&h.temp, &h.claude, &h.codex, &h.dsh, &h.blender, &h.plugins, &h.content] {
            fs::create_dir_all(folder).expect("a throwaway folder");
        }
        h
    }

    fn environ(&self, changes: &[(&str, Option<OsString>)]) -> Env {
        let mut env: Env = [("CLAUDE_CONFIG_DIR", &self.claude), ("CODEX_HOME", &self.codex), ("DSH_HOME", &self.dsh),
            ("BLENDER_USER_RESOURCES", &self.blender), ("TEMP", &self.temp), ("TMP", &self.temp)]
            .iter().map(|(n, p)| (n.to_string(), Some(p.as_os_str().to_owned()))).collect();
        env.extend(mailbox::ENVS.map(|n| (n.to_string(), None)));
        env.extend(changes.iter().map(|(n, v)| (n.to_string(), v.clone())));
        env
    }

    /// The options that keep the installer in here.
    fn options(&self) -> Vec<String> {
        [("--home", &self.home), ("--content-dir", &self.content), ("--daz-plugins", &self.plugins)]
            .into_iter().flat_map(|(option, folder)| [option.to_string(), shown(folder)]).collect()
    }

    fn data(&self) -> PathBuf {
        self.home.join(".ropeway")
    }

    fn server(&self) -> PathBuf {
        self.data().join("server").join(EXE)
    }

    fn scripts(&self) -> PathBuf {
        self.content.join(SCRIPTS_FOLDER)
    }

    fn extensions(&self, version: &str) -> PathBuf {
        self.blender.join(version).join("extensions").join("user_default")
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

    fn desktop_json(&self) -> PathBuf {
        self.home.join("AppData").join("Local").join("Claude-Data").join("claude_item6").join("claude_desktop_config.json")
    }
}

/// A program run to its end: (exit code, what it wrote).
fn captured(cmd: &mut Command, env: &Env, timeout_s: u64) -> (Option<i32>, String) {
    apply(cmd, env);
    cmd.stdin(Stdio::null());
    let program = cmd.get_program().to_owned();
    let o = util::run_captured(cmd, Duration::from_secs(timeout_s)).unwrap_or_else(|e| panic!("{program:?}: {e}"));
    (o.code, universal(&o.stdout) + &universal(&o.stderr))
}

// ---------------------------------------------------------------- the run

struct Run {
    /// A folder of this run's own, under bridge/work.
    base: PathBuf,
    /// The release, unzipped.
    package: PathBuf,
    version: String,
    blender: crate::blender::Blenders,
    g9: PathBuf,
    record: Map<String, Value>,
}

impl Run {
    fn note(&mut self, list: &str, item: Value) {
        if let Some(Value::Array(all)) = self.record.get_mut(list) {
            all.push(item);
        }
    }

    fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.note("checks", json!({"check": name, "ok": ok, "detail": detail}));
        let tail = if ok { String::new() } else { format!(": {}", py_str(&detail)) };
        println!("{}{name}{tail}", if ok { "ok   " } else { "FAIL " });
        ok
    }

    /// `ropeway.exe <command> <options>` of the package `from`, kept in `h`.
    fn ropeway_of(&mut self, from: &Path, h: &Home, words: &[&str], env: &Env) -> (Option<i32>, String) {
        let mut cmd = Command::new(from.join(EXE));
        cmd.args(words).args(h.options()).current_dir(&h.base);
        let (code, out) = captured(&mut cmd, env, 1200);
        self.output(&words.join(" "), code, &out);
        (code, out)
    }

    fn ropeway(&mut self, h: &Home, words: &[&str]) -> (Option<i32>, String) {
        self.ropeway_of(&self.package.clone(), h, words, &h.environ(&[]))
    }

    fn output(&mut self, step: &str, code: Option<i32>, out: &str) {
        self.note("outputs", json!({"step": step, "exit": code, "output": out}));
    }

    /// `ropeway install`: every step done, nothing skipped.
    fn install(&mut self, h: &Home, what: &str) -> String {
        let (code, out) = self.ropeway(h, &["install", "--yes"]);
        self.check(&format!("{what}: ropeway install does every step (exit 0)"),
            code == Some(0) && out.contains("安装完成。") && !out.contains('✗') && !out.contains('–'),
            json!(tail(&out, 2500)));
        out
    }

    /// Every file and registration the install leaves in `h`; the registrations.
    fn installed(&mut self, h: &Home, what: &str) -> Value {
        let record = or_empty(load_json(&h.data().join("install.json")).unwrap_or(Value::Null));
        let recorded = get(&record, "exe") == shown(&h.server()) && get(&record, "version") == self.version.as_str();
        self.check(&format!("{what}: the server in ~/.ropeway/server is the release's; the record names it"),
            same_content(&h.server(), &self.package.join(EXE)) && recorded, record);
        let reg = registered(h);
        for app in NAMES {
            let rows = reg[app].as_array().cloned().unwrap_or_default();
            let mut clients: Vec<String> = rows.iter().map(|r| py_str(&r["client"])).collect();
            clients.sort();
            // Cursor gets the 8.3 form of a path with spaces: compare files, not paths
            let ok = clients == ["claude", "claude desktop", "codex", "cursor", "dsh desktop", "dsh web"]
                && rows.iter().all(|r| {
                    let starts = json!(["serve", "--app", app]);
                    let args = r["args"].as_array().cloned().unwrap_or_default();
                    json!(args.iter().take(3).collect::<Vec<_>>()) == starts
                        && same_file(Path::new(r["command"].as_str().unwrap_or("")), &h.server())
                });
            self.check(&format!("{what}: `{app}` is that server in Claude Code, Claude desktop, Codex, Cursor and both \
                dsh profiles"), ok, reg[app].clone());
        }
        let shipped = self.package.join("Content").join(SCRIPTS_FOLDER);
        let files = names(&shipped).unwrap_or_default();
        let same = files.iter().all(|f| same_content(&h.scripts().join(f), &shipped.join(f)));
        self.check(&format!("{what}: Scripts/Ropeway in the content directory is the release's"),
            !files.is_empty() && same && names(&h.scripts()) == Some(files), json!(names(&h.scripts())));
        self.check(&format!("{what}: dsp_Ropeway.dll is the release's, and alone in the plugins folder"),
            same_content(&h.plugins.join(DLL), &self.package.join("daz").join(DLL))
                && names(&h.plugins) == Some(vec![DLL.to_string()]), json!(names(&h.plugins)));
        for v in VERSIONS {
            let found = names(&h.extensions(v)).unwrap_or_default();
            let ours = found.iter().filter(|n| !n.starts_with('.')).collect::<Vec<_>>();
            self.check(&format!("{what}: Blender {v}'s profile has the extension, and no other"), ours == [EXTENSION],
                json!(found));
        }
        reg
    }

    /// `ropeway status` finds nothing wrong.
    fn healthy(&mut self, h: &Home, what: &str, also: &[&str]) {
        let (code, out) = self.ropeway(h, &["status"]);
        let version = &self.version;
        let mut wanted: Vec<String> = ["✓ Claude Code：daz 和 blender 已登记", "✓ Claude 桌面版：daz 和 blender 已登记",
            "✓ Codex：daz 和 blender 已登记", "✓ Cursor（Grok Build）：daz 和 blender 已登记", "✓ dsh（",
            "：与发布包里的相同（", "✓ DAZ 脚本：", "✓ DAZ 插件：已安装", "没有发现问题。"]
            .iter().chain(also).map(|s| s.to_string()).collect();
        wanted.push(format!("✓ AI 服务器 {version}"));
        wanted.extend(VERSIONS.map(|v| format!("✓ Blender {v}：扩展 {version} 已安装、启用并载入")));
        let missing: Vec<&String> = wanted.iter().filter(|w| !out.contains(w.as_str())).collect();
        self.check(&format!("{what}: ropeway status finds nothing wrong: the server, each client, the scripts, the \
            plugin and each Blender pass"), code == Some(0) && !out.contains('✗') && missing.is_empty(),
            if missing.is_empty() { json!(tail(&out, 2500)) } else { json!(missing) });
    }

    /// tests/blender/ext_prefs.py in `h`'s profile of `version`: the preferences of the extensions there, after `set`
    /// ({extension: {preference: value}}).
    fn preferences(&self, h: &Home, version: &str, set: &Value) -> Value {
        let (given, out) = (h.base.join("prefs-set.json"), h.base.join("prefs.json"));
        let _ = fs::remove_file(&out);
        fs::write(&given, util::ascii_json(set)).expect("the preferences to set");
        let mut cmd = bridge::blender_run(version, "ext_prefs.py", &["--set", &shown(&given), "--out", &shown(&out)]);
        cmd.env("ROPEWAY_BLENDER_PROFILES", &h.blender).stdin(Stdio::null());
        let o = cmd.output().expect("starting blender-run");
        run_json(&out).filter(|_| o.status.success()).unwrap_or_else(|| json!(tail(&String::from_utf8_lossy(&o.stdout), 1500)))
    }

    /// `ropeway uninstall`: nothing of ours left in `h`, what the clients had besides kept.
    fn uninstalled(&mut self, h: &Home, what: &str) {
        let (code, out) = self.ropeway(h, &["uninstall", "--yes"]);
        self.check(&format!("{what}: ropeway uninstall does every step (exit 0)"),
            code == Some(0) && out.contains("卸载完成。") && !out.contains('✗') && !out.contains('–'),
            json!(tail(&out, 2500)));
        fresh::clients_restored(self, h, what);
        let mut left: Vec<String> = [h.data(), h.scripts(), h.plugins.join(DLL)].iter().filter(|p| p.exists())
            .map(|p| shown(p)).collect();
        for v in VERSIONS {
            let user = h.blender.join(v).join("extensions").join(".user").join("user_default");
            left.extend([h.extensions(v).join(EXTENSION), user.join(EXTENSION)].iter().filter(|p| p.exists())
                .map(|p| shown(p)));
        }
        self.check(&format!("{what}: ~/.ropeway, the scripts, the plugin and both extensions with their data are gone"),
            left.is_empty(), json!(left));
    }
}

/// {app: [{"client", "command", "args", "env"}]} as each client's configuration has it now.
fn registered(h: &Home) -> Value {
    let servers = |v: Option<Value>| or_empty(get(&or_empty(v.unwrap_or(Value::Null)), "mcpServers"));
    let codex = clients::toml_json(&read(&h.codex_toml()).unwrap_or_default());
    let mut sources = vec![("claude".to_string(), servers(load_json(&h.claude_json()))),
        ("codex".to_string(), or_empty(get(&codex, "mcp_servers"))),
        ("cursor".to_string(), servers(load_json(&h.cursor_json()))),
        ("claude desktop".to_string(), servers(load_json(&h.desktop_json())))];
    for profile in ["desktop", "web"] {
        sources.push((format!("dsh {profile}"), clients::dsh_servers(&read(&h.dsh_patch(profile)).unwrap_or_default())));
    }
    let rows = |app: &str| -> Vec<Value> {
        let here = sources.iter().filter(|(_, s)| s.get(app).is_some());
        here.map(|(client, s)| json!({"client": client, "command": get(&s[app], "command"),
            "args": get(&s[app], "args"), "env": get(&s[app], "env")})).collect()
    };
    json!({"daz": rows("daz"), "blender": rows("blender")})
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

/// Whether the server `reg` starts answers as `app` from process `pid`, and what it said.
fn reaches(reg: &Value, root: &Path, log: &Path, app: &str, pid: i64) -> (bool, String) {
    match reach(reg, root, log, "install") {
        Err(what) => (false, what),
        Ok((server_info, r, seconds)) => {
            let info = if is_error(&r) { json!({}) } else { data_of(&r) };
            let ok = get(&server_info, "name") == format!("dazblender-mcp-{app}").as_str()
                && info.get("pid").and_then(Value::as_i64) == Some(pid);
            (ok, format!("{server_info} {} ({seconds} s)", clip(&text_of(&r), 300)))
        }
    }
}

// ---------------------------------------------------------------- the command

/// The newest G9 package of a live run (dForce simulation, else animation) in the repository's format version: an older
/// one the release cannot read.
fn default_g9() -> Option<PathBuf> {
    let runs = util::bridge().join("work").join("daz-runs");
    [("-Sim", "pkg-sim"), ("-Anim", "pkg-anim")].iter().find_map(|(of, package)| {
        let mut found: Vec<(std::time::SystemTime, PathBuf)> = names(&runs).unwrap_or_default().iter()
            .filter(|name| name.contains(of))
            .map(|name| runs.join(name).join(package))
            .filter_map(|p| Some((fs::metadata(p.join("manifest.json")).ok()?.modified().ok()?, p)))
            .collect();
        found.sort_by_key(|f| std::cmp::Reverse(f.0));
        let readable = |p: &Path| run_json(&p.join("manifest.json")).is_some_and(|m| m["format_version"] == FORMAT_VERSION);
        found.into_iter().map(|(_, p)| p).find(|p| readable(p))
    })
}

/// The options; Err(2), said, when one is wrong.
#[derive(Debug, PartialEq)]
struct Options {
    zip: Option<PathBuf>,
    g9: Option<PathBuf>,
    parts: Vec<String>,
    no_daz: bool,
    keep: bool,
}

fn options(mut args: Vec<String>) -> Result<Options, u8> {
    let usage = |_| {
        println!("{USAGE}");
        2
    };
    let mut path = |name: &str| -> Result<Option<PathBuf>, u8> {
        let given = take_value(&mut args, name).map_err(usage)?;
        Ok(given.map(|p| std::path::absolute(&p).unwrap_or_else(|_| PathBuf::from(p))))
    };
    let (zip, g9) = (path("--zip")?, path("--g9")?);
    let parts = super::list(&mut args, "--only", &PARTS).map_err(usage)?;
    let (no_daz, keep) = (take_flag(&mut args, "--no-daz"), take_flag(&mut args, "--keep"));
    if !args.is_empty() || !parts.iter().all(|p| PARTS.contains(&p.as_str())) {
        return Err(usage(String::new()));
    }
    Ok(Options { zip, g9, parts, no_daz, keep })
}

fn refuse(why: &str) -> u8 {
    println!("{why}");
    2
}

pub fn main(args: Vec<String>) -> u8 {
    let Options { zip, g9, parts, no_daz, keep } = match options(args) {
        Ok(options) => options,
        Err(code) => return code,
    };
    let version = release::crate_version(&util::root().join("crates").join("installer").join("Cargo.toml"));
    let wants = |part: &str| parts.iter().any(|p| p == part);
    let zip_file = zip.unwrap_or_else(|| release::package(&version).with_added_extension("zip"));
    if !zip_file.is_file() {
        return refuse(&format!("no release at {}: cargo xtask build-release first", shown(&zip_file)));
    }
    let Some(g9) = g9.or_else(default_g9).filter(|p| p.join("manifest.json").is_file()) else {
        return refuse("no G9 package in the repository's format in bridge/work/daz-runs: give one with --g9");
    };
    let blender = crate::blender::Blenders::here();
    if let Some(v) = VERSIONS.iter().find(|v| !blender.executable(v).is_file()) {
        return refuse(&format!("no Blender {v} at {}", shown(&blender.executable(v))));
    }
    let open: Vec<&str> = ["blender.exe", "dazstudio.exe"].into_iter().filter(|n| running(n)).collect();
    if !open.is_empty() {
        println!("{} is running: the acceptance needs every Daz Studio and Blender closed (it never closes one it did \
            not start)", open.join(", "));
        return 3;
    }
    let started = win::local_compact();
    let runs = util::bridge().join("work").join("install-runs");
    let base = runs.join(format!("验收 {started}"));
    let unzipped = base.join("下载 目录");
    unzip(&zip_file, &unzipped).unwrap_or_else(|e| panic!("{e}"));
    let package = unzipped.join(names(&unzipped).unwrap_or_default().first().expect("a folder in the zip"));
    if !no_daz && wants("fresh") {
        let real = bridge::installed_scripts();
        let theirs = same_content(Path::new(INSTALLED), &package.join("daz").join(DLL));
        if !real.is_empty() || !theirs {
            let _ = fs::remove_dir_all(&base);
            return refuse(&if theirs { bridge::refusal(&real) } else { format!("{INSTALLED} is not the \
                release's: installing it needs the user's approval; or leave Daz Studio out with --no-daz") });
        }
    }
    println!("run: {}\nzip: {}\nG9 package: {}", shown(&base), shown(&zip_file), shown(&g9));
    let mut record = Map::new();
    for (key, value) in [("started", json!(started)), ("zip", json!(shown(&zip_file))), ("g9", json!(shown(&g9))),
        ("parts", json!(parts)), ("checks", json!([])), ("outputs", json!([]))] {
        record.insert(key.into(), value);
    }
    let before = real_state();
    let mut run = Run { base, package, version, blender, g9, record };
    run.package_whole(&zip_file);
    let steps = catch_unwind(AssertUnwindSafe(|| {
        if wants("fresh") {
            fresh::run(&mut run, !no_daz);
        }
        for part in ["ferry", "mcp", "both"].into_iter().filter(|p| wants(p)) {
            migrate::run(&mut run, part);
        }
        if wants("window") {
            window::run(&mut run);
        }
    }));
    let after = real_state();
    let changed: Map<String, Value> = before.iter().filter(|(k, v)| after.get(*k) != Some(*v))
        .map(|(k, v)| (k.clone(), json!({"before": v, "after": after.get(k)}))).collect();
    run.check("the user's real registrations, Blender profiles, Daz plugins, scripts and program folders unchanged",
        changed.is_empty() && before.len() == after.len(), Value::Object(changed));
    if !keep {
        let gone = crate::live::wait_until(|| {
            let _ = fs::remove_dir_all(&run.base);
            (!run.base.exists()).then_some(())
        }, 15.0, 1.0);
        run.check("throwaway folders removed", gone.is_some(), json!(shown(&run.base)));
    }
    let stopped = steps.err().map(|payload| panic_text(&*payload));
    if let Some(what) = &stopped {
        println!("the acceptance stopped: {what}");
        run.record.insert("error".into(), json!(what));
    }
    let failed = run.record["checks"].as_array().into_iter().flatten().filter(|c| c["ok"] != true).count();
    let path = runs.join(format!("{started}.json"));
    write_json(&path, &Value::Object(run.record));
    println!("record: {}", shown(&path));
    let ok = stopped.is_none() && failed == 0;
    println!("install acceptance: {}", if ok { "PASS".to_string() } else { format!("FAIL ({failed} checks)") });
    u8::from(!ok)
}

impl Run {
    /// The zip against its .sha256, and every unzipped file against SHA256SUMS.txt.
    fn package_whole(&mut self, zip_file: &Path) {
        let sum = read(&zip_file.with_added_extension("sha256")).unwrap_or_default();
        self.check("the zip matches its .sha256", sum.split_whitespace().next() == digest(zip_file).as_deref(), json!(sum));
        let sums = read(&self.package.join("SHA256SUMS.txt")).unwrap_or_default();
        let bad: Vec<&str> = sums.lines().filter(|line| {
            let (sum, file) = line.split_once("  ").unwrap_or((line, ""));
            digest(&self.package.join(file)).as_deref() != Some(sum)
        }).collect();
        self.check("SHA256SUMS.txt matches every file of the package", !sums.is_empty() && bad.is_empty(), json!(bad));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    #[test]
    fn a_zip_comes_out_as_it_went_in_and_stays_in_its_folder() {
        let dir = TempDir::new("xtask-install-").unwrap();
        let file = dir.path().join("a.zip");
        let zipped = |names: &[&str]| {
            let mut z = zip::ZipWriter::new(Vec::new());
            for name in names {
                z.add(name, name.as_bytes()).unwrap();
            }
            fs::write(&file, z.finish().unwrap()).unwrap();
            unzip(&file, &dir.path().join("out"))
        };
        zipped(&["Ropeway-1/VERSION", "Ropeway-1/daz/说明.txt"]).unwrap();
        let package = dir.path().join("out").join("Ropeway-1");
        assert_eq!(fs::read_to_string(package.join("daz").join("说明.txt")).unwrap(), "Ropeway-1/daz/说明.txt");
        assert!(zipped(&["../out-of-it"]).is_err() && !dir.path().join("out-of-it").exists());
    }

    #[test]
    fn options_are_taken_by_name() {
        let args = |list: &[&str]| list.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        let o = options(args(&["--no-daz", "--g9", r"C:\g", "--only", "ferry,window"])).unwrap();
        assert_eq!(o, Options { zip: None, g9: Some(PathBuf::from(r"C:\g")), parts: args(&["ferry", "window"]),
            no_daz: true, keep: false });
        assert_eq!(options(Vec::new()).unwrap().parts, PARTS);
        for wrong in [&["--zip"][..], &["--no-blender"], &["--only", "fresh,daz"]] {
            assert_eq!(options(args(wrong)).unwrap_err(), 2, "{wrong:?}");
        }
    }

    #[test]
    fn output_reads_with_one_kind_of_line_end() {
        assert_eq!(universal("a\r\nb\rc\n"), "a\nb\nc\n");
    }
}
