// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The AI clients: which of them are here, and the `daz` and `blender` servers in their configurations. Every edit
//! keeps what is not ours (a JSON file is laid out anew), is checked before it is written, and backs the file up first.

use crate::EXE;
use crate::env::{self, Env, show};
use crate::report::{At, Problem, Refused, Step, refused, together};
use crate::text::{plain, pretty};
use crate::toml::{self, Table, Toml};
use crate::world::Ran;
use serde_json::{Map, Value, json};
use std::cmp::Ordering;
use std::fs;
use std::io::{self, Write};
use std::ops::Range;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

/// The registered server names, one per app (`--app`).
pub const NAMES: [&str; 2] = ["daz", "blender"];
/// The server answers a call within about 50 s; longer ones become jobs (SERVER.md S17).
const TOOL_TIMEOUT_S: i128 = 120;
/// What an earlier release wrote around our entries in a configuration that is no JSON. Other programs put theirs in
/// between and take one of the two away, so the markers do not tell whose an entry is: every edit takes them out.
const BEGIN: &str = "# >>> Ropeway: written by its installer, removed by its uninstaller";
const END: &str = "# <<< Ropeway";

// ---- text and files -------------------------------------------------------------------------------------------------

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
        Err(_) => refused("不是 UTF-8 文本"),
    }
}

/// The file `path` stands for: where it leads when it is a link, as in a folder of dotfiles.
fn linked(path: &Path) -> PathBuf {
    let mut path = path.to_path_buf();
    for _ in 0..40 {
        let Ok(to) = fs::read_link(&path) else { break };
        path = path.parent().map(|folder| folder.join(&to)).unwrap_or(to);
    }
    path
}

/// Saves `data` beside `config` as `first`, or as the next free one of `first`-2, `first`-3 and so on, unless one of
/// them has it already. It may hold keys as `config` does, so it gets the same permissions.
fn save(config: &Path, first: PathBuf, data: &[u8]) -> Step<PathBuf> {
    let permissions = fs::metadata(config).at(config)?.permissions();
    let name = show(&first);
    let mut path = first;
    for n in 2.. {
        match fs::File::create_new(&path) {
            Ok(mut file) => {
                let written = file.set_permissions(permissions).and_then(|()| file.write_all(data));
                if written.is_err() {
                    let _ = fs::remove_file(&path); // half of a backup would be taken for the day's first one
                }
                written.at(&path)?;
                break;
            }
            Err(e) if e.kind() != io::ErrorKind::AlreadyExists => return Err(e).at(&path),
            Err(_) if fs::read(&path).is_ok_and(|there| there == data) => break,
            Err(_) => path = PathBuf::from(format!("{name}-{n}")),
        }
    }
    Ok(path)
}

/// Writes `new` over `old` (None: the file is new), which is backed up first. Returns the backup: the day's first one,
/// which holds the state before any change, or one that holds `old` when `new` `replaces` what is not ours.
fn write_text(
    env: &Env,
    path: &Path,
    old: Option<&str>,
    new: &str,
    bom: bool,
    replaces: bool,
) -> Step<Option<PathBuf>> {
    let whole = |text: &str| format!("{}{text}", if bom { "\u{feff}" } else { "" });
    let mut backup = None;
    if let Some(old) = old {
        let first = PathBuf::from(format!("{}.bak-{}-ropeway", show(path), env.today));
        let enough = !replaces && first.exists();
        backup = Some(if enough { first } else { save(path, first, whole(old).as_bytes())? });
    }
    env::write_whole(&linked(path), &whole(new))?;
    Ok(backup)
}

fn newline_of(text: &str) -> &'static str {
    if text.contains("\r\n") { "\r\n" } else { "\n" }
}

fn is_blank(line: &str) -> bool {
    line.trim().is_empty()
}

/// Neither blank nor a comment (TOML and YAML write one alike).
fn is_content(line: &str) -> bool {
    !is_blank(line) && !line.trim_start().starts_with('#')
}

fn is_marker(line: &str) -> bool {
    [BEGIN, END].contains(&line.trim())
}

/// `lines` without the markers and without the `gone` ones. Blank lines between two that go away do too, and around
/// what was `gone` one more: the one below, at the end of the file the one above.
fn without(lines: &[&str], gone: &[bool]) -> String {
    let goes = |i: &usize| !is_blank(lines[*i]) && (gone[*i] || is_marker(lines[*i]));
    let (mut out, mut i) = (Vec::new(), 0);
    while i < lines.len() {
        if !goes(&i) {
            out.push(lines[i]);
            i += 1;
            continue;
        }
        let start = i;
        while let Some(next) = (i..lines.len()).find(|j| !is_blank(lines[*j])).filter(goes) {
            i = next + 1;
        }
        if !gone[start..i].contains(&true) {
            out.extend(lines[start..i].iter().copied().filter(|l| is_blank(l)));
        } else if i == lines.len() {
            out.pop_if(|l| is_blank(l));
        } else if is_blank(lines[i]) {
            i += 1;
        }
    }
    out.concat()
}

/// `text` with its last line ended.
fn ended(text: &str) -> String {
    let nl = if text.is_empty() || text.ends_with(['\n', '\r']) { "" } else { newline_of(text) };
    format!("{text}{nl}")
}

/// `text` with `lines` at its end, after a blank line.
fn append(text: &str, lines: &[String]) -> String {
    if lines.is_empty() {
        return text.to_string();
    }
    let nl = newline_of(text);
    let gap = if is_blank(text) { "" } else { nl };
    ended(text) + gap + &lines.join(nl) + nl
}

// ---- registrations ---------------------------------------------------------------------------------------------------

/// What a client starts for one app; `more`: the other keys of its entry, the user's (env, ...).
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Entry {
    pub command: String,
    pub args: Vec<String>,
    pub more: Map<String, Value>,
}

pub type Entries = Vec<(String, Entry)>;

pub fn entry(env: &Env, app: &str) -> Entry {
    let mut args = vec!["serve".to_string(), "--app".to_string(), app.to_string()];
    if let Some(m) = &env.mailbox {
        args.extend(["--mailbox".to_string(), show(m)]);
    }
    Entry { command: show(&env.installed_exe()), args, more: Map::new() }
}

pub fn entries(env: &Env) -> Entries {
    NAMES.iter().map(|n| (n.to_string(), entry(env, n))).collect()
}

pub fn args_of(server: &Value) -> Vec<String> {
    server.get("args").and_then(Value::as_array).map(|a| a.iter().map(plain).collect()).unwrap_or_default()
}

pub fn command_of(server: &Value) -> String {
    match server.get("command") {
        None | Some(Value::Null) | Some(Value::Bool(false)) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(other) => plain(other),
    }
}

/// A registration of this project's server.
pub fn is_ours(server: &Value) -> bool {
    let command = command_of(server);
    server.is_object() && command.rsplit(['\\', '/']).next().unwrap_or_default().eq_ignore_ascii_case(EXE)
}

/// The arguments of one of our registrations that the user added: all but `serve` and `--app <app>`.
pub fn added_args(server: &Value) -> Vec<String> {
    let args = args_of(server);
    let mut added = Vec::new();
    let mut rest = args.iter().peekable();
    rest.next_if(|a| *a == "serve");
    while let Some(arg) = rest.next() {
        if arg == "--app" {
            rest.next();
        } else if !arg.starts_with("--app=") {
            added.push(arg.clone());
        }
    }
    added
}

/// `entries` as they go into a configuration that has `before`: what the user added to an entry of ours (arguments,
/// env, any other key) stays, but for the keys in `ours`, which the installer sets. Another program's entry is
/// replaced whole.
fn carry_over(entries: &Entries, before: &Map<String, Value>, ours: &[&str]) -> Entries {
    let mut entries = entries.clone();
    for (name, e) in &mut entries {
        let Some(old) = before.get(name).filter(|old| is_ours(old)) else { continue };
        let mailbox = e.args.iter().any(|a| a == "--mailbox");
        let mut added = added_args(old).into_iter();
        while let Some(arg) = added.next() {
            if mailbox && arg == "--mailbox" {
                added.next();
            } else {
                e.args.push(arg);
            }
        }
        let more = old.as_object().into_iter().flatten().filter(|(k, _)| !ours.contains(&k.as_str()));
        e.more = more.map(|(k, v)| (k.clone(), v.clone())).collect();
    }
    entries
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

/// The keys of an entry the installer sets for Codex.
const CODEX_KEYS: [&str; 4] = ["command", "args", "startup_timeout_sec", "tool_timeout_sec"];

/// `e` as Codex's table, with the keys of `old`, our earlier entry, that the installer does not set.
fn codex_table(e: &Entry, old: Option<&Toml>) -> Table {
    let mut table = match old {
        Some(Toml::Table(old)) if is_ours(&toml::to_json(&Toml::Table(old.clone()))) => old.clone(),
        _ => Table::new(),
    };
    table.extend([
        ("command".to_string(), Toml::Str(e.command.clone())),
        ("args".to_string(), Toml::Array(e.args.iter().map(|a| Toml::Str(a.clone())).collect())),
        ("startup_timeout_sec".to_string(), Toml::Int(30)),
        ("tool_timeout_sec".to_string(), Toml::Int(TOOL_TIMEOUT_S)),
    ]);
    table
}

/// A key as TOML writes it.
fn toml_key(key: &str) -> String {
    let plain = !key.is_empty() && key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-');
    if plain { key.to_string() } else { toml_str(key) }
}

/// A value on one line.
fn toml_value(value: &Toml) -> String {
    let join = |items: Vec<String>| items.join(", ");
    match value {
        Toml::Str(s) => toml_str(s),
        Toml::Int(i) => i.to_string(),
        Toml::Float(x) if x.is_nan() => "nan".to_string(),
        Toml::Float(x) => format!("{x:?}"), // 1.0, 1e300, inf: as TOML reads them
        Toml::Bool(b) => b.to_string(),
        Toml::Datetime(s) => s.clone(),
        Toml::Array(items) => format!("[{}]", join(items.iter().map(toml_value).collect())),
        Toml::Table(t) => {
            format!("{{ {} }}", join(t.iter().map(|(k, v)| format!("{} = {}", toml_key(k), toml_value(v))).collect()))
        }
    }
}

/// The lines of the table `[path]`: the installer's keys first, tables after the values, each under its own header (as
/// Codex writes the approvals of single tools).
fn toml_lines(path: &str, table: &Table, lines: &mut Vec<String>) {
    lines.push(format!("[{path}]"));
    let rank = |k: &str| CODEX_KEYS.iter().position(|c| *c == k).unwrap_or(CODEX_KEYS.len());
    let mut keys: Vec<&String> = table.keys().collect();
    keys.sort_by_key(|k| rank(k));
    let (tables, values): (Vec<&String>, Vec<&String>) =
        keys.into_iter().partition(|k| matches!(table[*k], Toml::Table(_)));
    lines.extend(values.into_iter().map(|k| format!("{} = {}", toml_key(k), toml_value(&table[k]))));
    for key in tables {
        if let Toml::Table(inner) = &table[key] {
            toml_lines(&format!("{path}.{}", toml_key(key)), inner, lines);
        }
    }
}

/// `text` without the markers and without the tables of mcp_servers.<one of `names`>, line by line (a line inside a
/// multi-line string can fool it: codex_text() checks the result). A table ends with its last setting: the comments
/// after that are about the next one.
fn toml_cut(text: &str, names: &[&str]) -> String {
    let lines = split_lines(text);
    let (mut gone, mut from) = (vec![false; lines.len()], None);
    for (i, line) in lines.iter().enumerate() {
        if let Some(key) = toml_header(bare(line)) {
            let path = toml_path(&key);
            let named = path.len() >= 2 && path[0] == "mcp_servers" && names.contains(&path[1].as_str());
            from = named.then_some(i);
        }
        if let Some(from) = from
            && is_content(line)
        {
            gone[from..=i].fill(true);
        }
    }
    without(&lines, &gone)
}

/// `text` (None: no file yet) with the given entries, each in its table at the end; the tables named like one go, and
/// ours without an entry here (uninstall: all of ours). A file that has the entries as they are only loses the
/// markers. The result must parse to exactly the old settings with those entries changed, or nothing is written.
pub fn codex_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    codex_text_with(text, entries, toml_cut)
}

fn codex_text_with(text: Option<&str>, entries: &Entries, cut: fn(&str, &[&str]) -> String) -> Step<String> {
    let text = text.unwrap_or("");
    let old = codex_config(text)?;
    let mut servers = match old.get("mcp_servers") {
        Some(Toml::Table(t)) => t.clone(),
        _ => Table::new(),
    };
    let before = servers_of(&old);
    let entries = carry_over(entries, &before, &[]);
    let given = |name: &str| entries.iter().any(|(n, _)| n == name);
    let gone: Vec<&str> = NAMES.into_iter().filter(|n| given(n) || before.get(*n).is_some_and(is_ours)).collect();
    let mut lines = Vec::new();
    let mut same = gone.len() == entries.len();
    for (name, e) in &entries {
        let table = codex_table(e, servers.get(name));
        toml_lines(&format!("mcp_servers.{name}"), &table, &mut lines);
        let table = Toml::Table(table);
        same &= servers.get(name) == Some(&table);
        servers.insert(name.clone(), table);
    }
    let new = if same { cut(text, &[]) } else { append(&cut(text, &gone), &lines) };
    servers.retain(|name, _| !gone.contains(&name.as_str()) || given(name));
    let mut parsed = toml::parse(&new).map_err(|e| Refused(format!("改完的 config.toml 解析不了（{e}）")))?;
    let mut expected = old;
    if matches!(expected.get("mcp_servers"), None | Some(Toml::Table(_))) {
        expected.insert("mcp_servers".to_string(), Toml::Table(servers));
    }
    for config in [&mut parsed, &mut expected] {
        config.retain(|key, value| key != "mcp_servers" || *value != Toml::Table(Table::new()));
    }
    if parsed != expected {
        return refused("config.toml 的写法超出了安装程序能安全修改的范围（例如用点号键写了 mcp_servers）");
    }
    Ok(new)
}

fn codex_config(text: &str) -> Step<Table> {
    toml::parse(text).map_err(|e| Refused(format!("config.toml 解析不了（{e}）")))
}

/// The servers of a Codex configuration as JSON.
fn servers_of(config: &Table) -> Map<String, Value> {
    let servers = config.get("mcp_servers").map(toml::to_json).unwrap_or_default();
    servers.as_object().cloned().unwrap_or_default()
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
/// LocalCache\Roaming\Claude (where it kept it before; since 19.56994.1 of 2026-12-22 it starts the servers in there
/// too, says its change log), and %APPDATA%\Claude (the setup program's, as Anthropic documents it).
fn desktop_folders(env: &Env) -> Vec<PathBuf> {
    let (local, roaming) = (env.local(), env.roaming());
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

pub fn modified(path: &Path) -> Option<SystemTime> {
    fs::metadata(path).and_then(|m| m.modified()).ok()
}

/// (the configuration to register in, the other ones there are): of the folders' files the one changed last
/// (the first in order of those changed last), with none yet the first folder's; None without a folder.
pub fn desktop_configs(env: &Env) -> Option<(PathBuf, Vec<PathBuf>)> {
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

/// The install record's key for when `install` last changed the desktop app's registrations or the program they start,
/// in Unix seconds. The file's own time does not tell: the app rewrites it for its preferences, also seconds after it
/// starts.
const DESKTOP_REGISTERED: &str = "desktop_registered";

const DESKTOP_RESTART: &str = "完全退出 Claude 桌面版（也退出任务栏通知区域里它的图标）再打开";

/// The keys of an entry the installer sets in a JSON configuration.
const JSON_KEYS: [&str; 3] = ["type", "command", "args"];

/// `e` for a JSON configuration, `typed` with "type": "stdio".
fn json_entry(e: &Entry, typed: bool) -> Value {
    let mut entry = Map::new();
    if typed {
        entry.insert("type".to_string(), json!("stdio"));
    }
    entry.insert("command".to_string(), json!(e.command));
    entry.insert("args".to_string(), json!(e.args));
    entry.extend(e.more.clone());
    Value::Object(entry)
}

/// A JSON configuration and its servers; `file`: its name, for the messages.
fn json_config(text: &str, file: &str) -> Step<(Map<String, Value>, Map<String, Value>)> {
    let data = if is_blank(text) { Ok(json!({})) } else { serde_json::from_str(text) };
    let data = data.map_err(|e| Refused(format!("{file} 不是标准 JSON（可能带注释：{e}）")))?;
    if let Value::Object(data) = data
        && let Value::Object(servers) = data.get("mcpServers").unwrap_or(&json!({}))
    {
        return Ok((data.clone(), servers.clone()));
    }
    refused(format!("{file} 的结构不是 {{\"mcpServers\": {{...}}}}"))
}

/// `text` with the given entries under mcpServers, `typed` with "type": "stdio"; with no entries, our own removed. The
/// text as it is when that changes no entry: a client lays its file out in its own way.
fn servers_json(text: Option<&str>, entries: &Entries, file: &str, typed: bool) -> Step<String> {
    let text = text.unwrap_or_default();
    let (mut data, before) = json_config(text, file)?;
    let mut servers = before.clone();
    if entries.is_empty() {
        servers.retain(|name, server| !(NAMES.contains(&name.as_str()) && is_ours(server)));
    }
    for (name, e) in carry_over(entries, &before, &JSON_KEYS) {
        servers.insert(name, json_entry(&e, typed));
    }
    if servers == before {
        return Ok(text.to_string());
    }
    data.insert("mcpServers".to_string(), Value::Object(servers));
    let end = if is_blank(text) || text.ends_with('\n') { "\n" } else { "" };
    Ok(pretty(&Value::Object(data)) + end)
}

// dsh: $DSH_HOME/profiles/<profile>/cordis.patch.yml, a YAML list of Cordis patch rows

/// The key of a line of a YAML mapping.
fn yaml_key(line: &str) -> Option<&str> {
    let (key, rest) = line.trim().split_once(':')?;
    let ends = rest.is_empty() || rest.starts_with(char::is_whitespace);
    (ends && !key.starts_with(['-', '#'])).then(|| key.trim_end().trim_matches(['\'', '"']))
}

/// What follows the `-` of an item of a YAML list.
fn yaml_item(line: &str) -> Option<&str> {
    line.trim().strip_prefix('-').filter(|rest| rest.is_empty() || rest.starts_with(char::is_whitespace)).map(str::trim)
}

/// A YAML text, or a list of texts, as dsh and people write them: quoted or not, over several lines, a list in
/// brackets or with a line per item. Null for anything else.
fn yaml_value(text: &str) -> Value {
    let mut reader = Yaml { chars: text.replace("\r\n", "\n").chars().collect(), at: 0 };
    reader.space();
    let value = match reader.peek() {
        Some('[') => reader.flow_list().map(Value::from),
        Some('-') if reader.at_item() => reader.block_list().map(Value::from),
        _ => reader.text(&[]).map(Value::from),
    };
    value.unwrap_or_default()
}

struct Yaml {
    chars: Vec<char>,
    at: usize,
}

impl Yaml {
    fn peek(&self) -> Option<char> {
        self.chars.get(self.at).copied()
    }

    fn next(&mut self) -> Option<char> {
        self.at += 1;
        self.chars.get(self.at - 1).copied()
    }

    /// Whether a `-` here starts an item of a list.
    fn at_item(&self) -> bool {
        self.peek() == Some('-') && self.chars.get(self.at + 1).is_none_or(|c| c.is_whitespace())
    }

    /// Skips white space and comments.
    fn space(&mut self) {
        while let Some(c) = self.peek().filter(|c| c.is_whitespace() || *c == '#') {
            if c == '#' {
                self.at += self.chars[self.at..].iter().take_while(|c| **c != '\n').count();
            } else {
                self.at += 1;
            }
        }
    }

    fn flow_list(&mut self) -> Option<Vec<String>> {
        let mut items = Vec::new();
        self.at += 1;
        loop {
            self.space();
            match self.peek()? {
                ']' => return Some(items),
                ',' => self.at += 1,
                _ => items.push(self.text(&[',', ']'])?),
            }
        }
    }

    fn block_list(&mut self) -> Option<Vec<String>> {
        let mut items = Vec::new();
        while self.at_item() {
            self.at += 1;
            items.push(self.text(&[])?);
            self.space();
        }
        Some(items)
    }

    /// The text here; one without quotes also ends at one of `ends`.
    fn text(&mut self, ends: &[char]) -> Option<String> {
        self.space();
        let mut out = String::new();
        let quote = self.peek()?;
        if quote == '\'' || quote == '"' {
            self.at += 1;
            loop {
                match self.next()? {
                    '\'' if quote == '\'' && self.peek() == Some('\'') => {
                        self.at += 1;
                        out.push('\'');
                    }
                    c if c == quote => return Some(out),
                    '\\' if quote == '"' => out.extend(self.escaped()?),
                    '\n' => self.fold(&mut out),
                    c => out.push(c),
                }
            }
        }
        if "|>&*!%@`{}[],".contains(quote) {
            return None; // a block of lines, a reference, a mapping, ...
        }
        while let Some(c) = self.peek().filter(|c| !ends.contains(c)) {
            if c == '#' && out.ends_with(char::is_whitespace) {
                break;
            }
            self.at += 1;
            if c == '\n' {
                self.fold(&mut out);
                if self.at_item() || self.peek().is_none_or(|c| c == '#') {
                    break;
                }
            } else {
                out.push(c);
            }
        }
        Some(out.trim_end().to_string())
    }

    /// A line break inside a text is one space.
    fn fold(&mut self, out: &mut String) {
        out.truncate(out.trim_end().len());
        out.push(' ');
        self.at += self.chars[self.at..].iter().take_while(|c| c.is_whitespace()).count();
    }

    /// What stands for after a backslash in double quotes; nothing for a line break.
    fn escaped(&mut self) -> Option<Option<char>> {
        let digits = match self.next()? {
            '\n' => {
                self.at += self.chars[self.at..].iter().take_while(|c| c.is_whitespace()).count();
                return Some(None);
            }
            'x' => 2,
            'u' => 4,
            'U' => 8,
            c => {
                let known = "0abtnvfre\"/\\ ".find(c)?;
                let means = ['\0', '\x07', '\x08', '\t', '\n', '\x0b', '\x0c', '\r', '\x1b', '"', '/', '\\', ' '];
                return Some(Some(means[known]));
            }
        };
        let code: String = self.chars.get(self.at..self.at + digits)?.iter().collect();
        self.at += digits;
        Some(Some(char::from_u32(u32::from_str_radix(&code, 16).ok()?)?))
    }
}

fn yq(s: &str) -> String {
    format!("'{}'", s.replace('\'', "''"))
}

fn indent(line: &str) -> usize {
    line.len() - line.trim_start_matches(' ').len()
}

/// `line` from the column `own` on; a comment that starts further left from its start on.
fn from_column(line: &str, own: usize) -> &str {
    match line.get(..own) {
        Some(before) if !before.contains('#') => &line[own..],
        _ => line.trim_start(),
    }
}

/// The settings of one mapping in a row: the column of their keys, and (key, its lines in the row).
type Settings<'t> = (usize, Vec<(&'t str, Range<usize>)>);

/// The settings in the lines `of` a row whose keys stand at the column `own`.
fn yaml_settings<'t>(row: &[&'t str], own: usize, of: Range<usize>) -> Settings<'t> {
    let mut settings: Vec<(&str, Range<usize>)> = Vec::new();
    for i in of.filter(|i| is_content(row[*i])) {
        // a row's first line has its first setting after the `-`
        let at_own = i == 0 || indent(row[i]) == own;
        if let Some(key) = at_own.then(|| from_column(row[i], own)).and_then(yaml_key) {
            settings.push((key, i..i + 1));
        } else if let Some((_, lines)) = settings.last_mut() {
            lines.end = i + 1;
        }
    }
    (own, settings)
}

/// The settings beside a row's `serverName`, itself among them.
fn dsh_settings<'t>(row: &[&'t str]) -> Settings<'t> {
    let Some(at) = row.iter().position(|l| yaml_key(l) == Some("serverName")) else { return (0, Vec::new()) };
    let own = indent(row[at]);
    let beside = |i: &usize| !is_content(row[*i]) || indent(row[*i]) >= own;
    let first = at - (0..at).rev().take_while(beside).count();
    let end = at + (at..row.len()).take_while(beside).count();
    yaml_settings(row, own, first..end)
}

/// A row's own settings: `id`, `name`, `config`, `disabled`, ... The first stands after the `-`, or below one alone.
fn dsh_beside<'t>(row: &[&'t str]) -> Settings<'t> {
    let Some(first) = row.first() else { return (0, Vec::new()) };
    let after = indent(first) + 1;
    let rest = first.get(after..).unwrap_or_default();
    let below = || row[1..].iter().find(|l| is_content(l)).map_or(after, |l| indent(l));
    let own = if is_content(rest) { after + indent(rest) } else { below() };
    yaml_settings(row, own, 0..row.len())
}

/// The value of the setting `key` of a row.
fn dsh_value(row: &[&str], (_, settings): &Settings<'_>, key: &str) -> Option<Value> {
    let (_, of) = settings.iter().find(|(k, _)| *k == key)?;
    Some(yaml_value(row[of.clone()].concat().split_once(':')?.1))
}

/// A server of dsh's patch list.
struct DshServer {
    name: String,
    /// {"command", "args"}
    entry: Value,
    /// The item it is in, and which of its rows it is.
    item: usize,
    row: usize,
}

/// An item of the list; its lines and its rows' go to the last one with content.
struct DshItem {
    lines: Range<usize>,
    /// The rows of an `- insert:`; another item is a row itself.
    rows: Vec<Range<usize>>,
    /// Whether an `- insert:` has other settings beside its rows.
    more: bool,
}

impl DshItem {
    /// Whether it is an `- insert:`, not a row that changes another one.
    fn inserts(&self) -> bool {
        self.rows[0] != self.lines
    }
}

struct DshList<'t> {
    lines: Vec<&'t str>,
    /// How far the items are indented.
    indent: usize,
    items: Vec<DshItem>,
    servers: Vec<DshServer>,
    /// Whether there is a list at all: items, or `[]`. dsh does not start with a file without one.
    is_list: bool,
}

/// dsh's patch file, when it is what dsh and the installer write: a list with a line of its own for every item, row and
/// setting. Refused when it is not, and when it registers one of our names in another way.
fn dsh_list(text: &str) -> Step<DshList<'_>> {
    let lines = split_lines(text);
    let content = |r: Range<usize>| r.filter(|i| is_content(lines[*i])).collect::<Vec<usize>>();
    let mut rest = content(0..lines.len());
    let mut list = DshList { lines: Vec::new(), indent: 0, items: Vec::new(), servers: Vec::new(), is_list: false };
    if rest.first().is_some_and(|i| lines[*i].trim().strip_prefix("---").is_some_and(|l| !is_content(l))) {
        rest.remove(0);
    }
    let odd = |i: usize| Refused(format!("cordis.patch.yml 第 {} 行不是安装程序认得的写法", i + 1));
    if let [only] = rest[..]
        && lines[only].trim().strip_prefix("[]").is_some_and(|after| !is_content(after))
    {
        list.is_list = true;
        rest.clear();
    }
    let Some(&first) = rest.first() else { return Ok(DshList { lines, ..list }) };
    list.is_list = true;
    list.indent = indent(lines[first]);
    for &i in &rest {
        match indent(lines[i]).cmp(&list.indent) {
            Ordering::Equal if yaml_item(lines[i]).is_some() => {
                list.items.push(DshItem { lines: i..i + 1, rows: Vec::new(), more: false });
            }
            Ordering::Greater => list.items.last_mut().ok_or_else(|| odd(i))?.lines.end = i + 1,
            _ => return Err(odd(i)),
        }
    }
    for item in &mut list.items {
        let head = yaml_item(lines[item.lines.start]).and_then(|l| l.strip_prefix("insert:"));
        let inner = content(item.lines.start + 1..item.lines.end);
        let rows_at = inner.first().filter(|i| yaml_item(lines[**i]).is_some()).map(|i| indent(lines[*i]));
        let (Some(rows_at), true) = (rows_at, head.is_some_and(|h| !is_content(h))) else {
            item.rows.push(item.lines.clone());
            continue;
        };
        for i in inner {
            if indent(lines[i]) == rows_at && yaml_item(lines[i]).is_some() && !item.more {
                item.rows.push(i..i + 1);
            } else if indent(lines[i]) > rows_at && !item.more {
                item.rows.last_mut().expect("the first line is a row's").end = i + 1;
            } else {
                item.more = true;
            }
        }
    }
    for (at, item) in list.items.iter().enumerate() {
        let from = list.servers.len();
        for (row, range) in item.rows.iter().enumerate() {
            let row_lines = &lines[range.clone()];
            let settings = dsh_settings(row_lines);
            let value = |key: &str| dsh_value(row_lines, &settings, key);
            if let Some(Value::String(name)) = value("serverName") {
                let entry = json!({"command": value("command"), "args": value("args").unwrap_or(json!([]))});
                list.servers.push(DshServer { name, entry, item: at, row });
            }
        }
        let known = list.servers[from..].iter().filter(|s| NAMES.contains(&s.name.as_str())).count();
        if known != dsh_named(&lines[item.lines.clone()]) {
            let line = item.lines.start + 1;
            return refused(format!(
                "cordis.patch.yml 第 {line} 行起的一段登记了 daz 或 blender，但不是安装程序认得的写法"
            ));
        }
    }
    Ok(DshList { lines, ..list })
}

/// How often `lines` name a server like one of ours, in whatever way YAML allows.
fn dsh_named(lines: &[&str]) -> usize {
    let word = |c: char| c.is_ascii_alphanumeric() || c == '_' || c == '-';
    let ours = |after: &str| {
        let value = after.trim_start_matches(['"', '\'']).trim_start().strip_prefix(':').map(str::trim_start);
        let value = value.map(|v| v.trim_start_matches(['"', '\'']));
        NAMES.iter().any(|n| value.and_then(|v| v.strip_prefix(n)).is_some_and(|rest| !rest.starts_with(word)))
    };
    let named = |line: &&str| line.split("serverName").skip(1).filter(|after| ours(after)).count();
    lines.iter().filter(|l| is_content(l)).map(named).sum()
}

impl DshList<'_> {
    fn row(&self, server: &DshServer) -> &[&str] {
        &self.lines[self.items[server.item].rows[server.row].clone()]
    }

    /// The items that only turn one of the rows `gone` on or off, as dsh's own switch does: an `id` and `disabled`.
    fn switches(&self, gone: &[&DshServer]) -> Vec<usize> {
        let id = |row: &[&str]| dsh_value(row, &dsh_beside(row), "id");
        let ids: Vec<Value> = gone.iter().filter_map(|s| id(self.row(s))).collect();
        let switches = |item: &DshItem| {
            let row = &self.lines[item.lines.clone()];
            let (_, settings) = dsh_beside(row);
            settings.len() == 2
                && settings.iter().any(|(key, _)| *key == "disabled")
                && id(row).is_some_and(|id| ids.contains(&id))
        };
        self.items.iter().enumerate().filter(|(_, item)| switches(item)).map(|(at, _)| at).collect()
    }

    /// The lines with content but for the servers' that `go`, an item's that has only those, and the items' `off`.
    fn others(&self, go: impl Fn(&DshServer) -> bool, off: &[usize]) -> Vec<&str> {
        let mut out: Vec<&str> = Vec::new();
        for (at, item) in self.items.iter().enumerate().filter(|(at, _)| !off.contains(at)) {
            let gone: Vec<&Range<usize>> =
                self.servers.iter().filter(|s| s.item == at && go(s)).map(|s| &item.rows[s.row]).collect();
            if gone.len() < item.rows.len() || item.more {
                let stays = |i: &usize| is_content(self.lines[*i]) && !gone.iter().any(|r| r.contains(i));
                out.extend(item.lines.clone().filter(stays).map(|i| bare(self.lines[i])));
            }
        }
        out
    }
}

/// The settings the installer writes for dsh, in a row and in its `config`; the others in an entry of ours are the
/// user's.
const DSH_ROW_KEYS: [&str; 3] = ["id", "name", "config"];
const DSH_KEYS: [&str; 6] = ["serverName", "transport", "command", "args", "toolLoading", "toolCallTimeoutMs"];

/// The lines of the entry `e`, an item of its own; `old`: the lines of our earlier one, whose other settings (env,
/// disabled, ...) stay.
fn dsh_lines(name: &str, e: &Entry, old: &[&str]) -> Vec<String> {
    let mut lines = vec![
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
    ];
    let mut keep = |(own, settings): Settings<'_>, ours: &[&str], column: usize| {
        for (_, of) in settings.into_iter().filter(|(key, _)| !ours.contains(key)) {
            lines.extend(old[of].iter().map(|l| " ".repeat(column) + from_column(no_end(l), own)));
        }
    };
    keep(dsh_settings(old), &DSH_KEYS, 8);
    keep(dsh_beside(old), &DSH_ROW_KEYS, 6);
    lines
}

/// What a row says of the settings the installer writes, however it is laid out: dsh writes the file anew.
fn dsh_says(row: &[&str]) -> Vec<Option<Value>> {
    let (beside, settings) = (dsh_beside(row), dsh_settings(row));
    let config = DSH_KEYS.iter().map(|key| dsh_value(row, &settings, key));
    ["id", "name"].iter().map(|key| dsh_value(row, &beside, key)).chain(config).collect()
}

/// `text` with the given entries. A row of ours stays where it is, and is written anew only when it says something
/// else: dsh goes through the list from top to bottom, and an item that turns a server off counts only below its row.
/// An entry without a row is an item at the end. The other rows named like an entry go, and ours without an entry here
/// (uninstall: all of ours, with the items that turn them off). Another program's row goes with its item and the
/// comment lines right above it, and is refused when the item has something else too. A file that has the entries as
/// they are only loses the markers.
pub fn dsh_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    dsh_text_with(text, entries, without)
}

fn dsh_text_with(text: Option<&str>, entries: &Entries, cut: fn(&[&str], &[bool]) -> String) -> Step<String> {
    let text = text.unwrap_or("");
    let list = dsh_list(text)?;
    let before = list.servers.iter().map(|s| (s.name.clone(), s.entry.clone())).collect();
    let entries = carry_over(entries, &before, &[]);
    let given = |name: &str| entries.iter().any(|(n, _)| n == name);
    let goes = |s: &DshServer| given(&s.name) || (NAMES.contains(&s.name.as_str()) && is_ours(&s.entry));
    let gone: Vec<&DshServer> = list.servers.iter().filter(|s| goes(s)).collect();
    let (mut stay, mut anew, mut block) = (Vec::new(), Vec::new(), Vec::new());
    for (name, e) in &entries {
        let ours: Vec<&DshServer> = gone.iter().copied().filter(|s| s.name == *name && is_ours(&s.entry)).collect();
        let here = ours.iter().copied().find(|s| list.items[s.item].inserts());
        let old = here.or(ours.first().copied()).map(|s| list.row(s)).unwrap_or_default();
        let lines = dsh_lines(name, e, old);
        let Some(here) = here else {
            block.extend(lines.into_iter().map(|l| " ".repeat(list.indent) + &l));
            continue;
        };
        stay.push((here.item, here.row));
        let row: Vec<&str> = lines[1..].iter().map(|l| &l[4..]).collect();
        if dsh_says(&row) != dsh_says(old) {
            let (dash, last) = (" ".repeat(indent(old[0])), old[old.len() - 1]);
            let row: Vec<String> = row.iter().map(|l| format!("{dash}{l}")).collect();
            let row = row.join(newline_of(text)) + &last[no_end(last).len()..];
            anew.push((list.items[here.item].rows[here.row].clone(), row));
        }
    }
    let off = if entries.is_empty() { list.switches(&gone) } else { Vec::new() };
    let mut cuts = vec![false; list.lines.len()];
    off.iter().for_each(|at| cuts[list.items[*at].lines.clone()].fill(true));
    for (at, item) in list.items.iter().enumerate() {
        let of_item = gone.iter().copied().filter(|s| s.item == at);
        let all = of_item.clone().count() == item.rows.len();
        let going: Vec<&DshServer> = of_item.filter(|s| !stay.contains(&(at, s.row))).collect();
        if going.is_empty() {
            continue;
        }
        let foreign = going.iter().any(|s| !is_ours(&s.entry));
        let shared = if all { item.more } else { foreign };
        if shared {
            return refused(format!(
                "cordis.patch.yml 第 {} 行起的一段同时登记了别的东西，没法只删 {}",
                item.lines.start + 1,
                going.iter().map(|s| s.name.as_str()).collect::<Vec<_>>().join("/")
            ));
        }
        if going.len() < item.rows.len() {
            going.iter().for_each(|s| cuts[item.rows[s.row].clone()].fill(true));
            continue;
        }
        let about = |l: &&&str| foreign && l.trim_start().starts_with('#') && !is_marker(l);
        let lead = list.lines[..item.lines.start].iter().rev().take_while(about).count();
        cuts[item.lines.start - lead..item.lines.end].fill(true);
    }
    let mut lines = list.lines.clone();
    anew.sort_by_key(|(of, _)| std::cmp::Reverse(of.start)); // the last first: the lines above keep their numbers
    for (of, row) in &anew {
        lines.splice(of.clone(), [row.as_str()]);
        cuts.splice(of.clone(), [false]);
    }
    let mut new = cut(&lines, &cuts);
    if !entries.is_empty() && list.items.is_empty() {
        // no item can follow `[]`: only its comment stays
        let item = |l: &str| l.trim_start().strip_prefix("[]").map_or(l, |l| l.trim_start()).to_string();
        new = split_lines(&new).into_iter().map(item).collect();
    }
    new = append(&new, &block);
    if new != text && !dsh_list(&new)?.is_list {
        new = ended(&new) + "[]" + newline_of(text);
    }
    let after = dsh_list(&new)?;
    let ours: Vec<&DshServer> = after.servers.iter().filter(|s| goes(s)).collect();
    let as_given = |(name, e): &(String, Entry)| {
        ours.iter().any(|s| s.name == *name && command_of(&s.entry) == e.command && args_of(&s.entry) == e.args)
    };
    if after.others(goes, &[]) != list.others(goes, &off)
        || ours.len() != entries.len()
        || !entries.iter().all(as_given)
    {
        return refused("cordis.patch.yml 的写法超出了安装程序能安全修改的范围");
    }
    Ok(new)
}

/// {serverName: {"command", "args"}}.
fn dsh_servers(text: &str) -> Step<Map<String, Value>> {
    Ok(dsh_list(text)?.servers.into_iter().map(|s| (s.name, s.entry)).collect())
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
            Client::Codex => env.var("CODEX_HOME").map(PathBuf::from).unwrap_or_else(|| env.home.join(".codex")),
            Client::Dsh => env.var("DSH_HOME").map(PathBuf::from).unwrap_or_else(|| env.home.join(".dsh")),
            Client::Cursor => env.home.join(".cursor"),
            Client::Claude => env.var("CLAUDE_CONFIG_DIR").map(PathBuf::from).unwrap_or_else(|| env.home.clone()),
            Client::Desktop => env.local(), // not used: desktop_folders() looks in several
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
            // install: the one changed last; uninstall: every one there is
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
        let new = match self {
            Client::Codex => codex_text(text, entries),
            Client::Cursor => cursor_text(text, entries),
            Client::Desktop => desktop_text(text, entries),
            _ => dsh_text(text, entries),
        };
        // taking ours out of a file that cannot be read, or not changed safely: nothing to do when none is in it
        let theirs = text.filter(|t| entries.is_empty() && !t.to_ascii_lowercase().contains(EXE));
        new.or_else(|why| theirs.map(String::from).ok_or(why))
    }

    fn read_servers(self, text: &str) -> Step<Map<String, Value>> {
        match self {
            Client::Codex => Ok(servers_of(&codex_config(text)?)),
            Client::Cursor => Ok(json_config(text, "mcp.json")?.1),
            Client::Desktop => Ok(json_config(text, DESKTOP_CONFIG)?.1),
            _ => dsh_servers(text),
        }
    }

    /// The entries registered in `path`: none when it is missing or empty.
    fn servers_in(self, path: &Path) -> Step<Map<String, Value>> {
        self.read_servers(&read_text(path)?.0.unwrap_or_default())
    }

    /// Why `path` was not changed, and what to do in it by hand to get `entries`, or to be rid of ours without any.
    fn by_hand(self, path: &Path, entries: &Entries, why: Problem) -> Problem {
        let (why, file) = (why.text(), show(path));
        if entries.is_empty() {
            return Refused(format!("{why}，没有改动。请手动把 {file} 里的 daz 和 blender 两处登记删掉"));
        }
        let end = "把下面几行加到这个文件的末尾，里面原来就有的 daz 和 blender 先删掉";
        let (how, lines) = match self {
            Client::Codex => {
                let mut lines = Vec::new();
                for (name, e) in entries {
                    toml_lines(&format!("mcp_servers.{name}"), &codex_table(e, None), &mut lines);
                }
                (end, lines.join("\n"))
            }
            Client::Dsh => {
                let lines: Vec<String> = entries.iter().flat_map(|(name, e)| dsh_lines(name, e, &[])).collect();
                (end, lines.join("\n"))
            }
            _ => {
                let typed = self != Client::Desktop;
                let servers: Map<String, Value> =
                    entries.iter().map(|(name, e)| (name.clone(), json_entry(e, typed))).collect();
                ("把下面的 daz 和 blender 写进这个文件的 mcpServers 里", pretty(&json!({"mcpServers": servers})))
            }
        };
        Refused(format!("{why}，没有改动。\n    要手动登记就打开 {file}，{how}：\n{lines}"))
    }

    /// Register the entries; returns notes for the user. `new_exe`: this run replaces the program they start.
    pub fn install(
        self,
        env: &Env,
        entries: &Entries,
        new_exe: bool,
        record: &mut Map<String, Value>,
    ) -> Step<Vec<String>> {
        if self == Client::Claude {
            return claude_install(env, entries);
        }
        let mut entries = entries.clone();
        if self == Client::Cursor {
            // Cursor splits a command path at its spaces in some versions: give it the 8.3 form when there is one
            for (_, e) in entries.iter_mut() {
                if e.command.contains(' ') {
                    e.command = win::short_path(&e.command);
                }
            }
        }
        let paths = self.paths(env, true)?;
        let mut notes = together(paths.iter().map(|path| self.register(env, path, &entries, new_exe, record)))?;
        if self == Client::Cursor && entries.iter().any(|(_, e)| e.command.contains(' ')) {
            notes.push(
                "提醒：ropeway.exe 的路径带空格，且没有 8.3 短路径；Cursor 若报找不到命令，请手动登记一个不带空格的路径"
                    .to_string(),
            );
        }
        Ok(notes)
    }

    /// Registers the entries in one configuration, which is left alone when it has them already; what to say about it.
    fn register(
        self,
        env: &Env,
        path: &Path,
        entries: &Entries,
        new_exe: bool,
        record: &mut Map<String, Value>,
    ) -> Step<Vec<String>> {
        let read = read_text(path).and_then(|(text, bom)| Ok((self.transform(text.as_deref(), entries)?, text, bom)));
        let (new, text, bom) = read.map_err(|why| self.by_hand(path, entries, why))?;
        let file = show(path);
        let same = text.as_ref() == Some(&new);
        let mut notes = if same {
            vec![unchanged(path)]
        } else {
            let before = self.read_servers(text.as_deref().unwrap_or_default())?;
            let theirs = |name: &&str| before.get(*name).is_some_and(|s| !is_ours(s));
            let replaced = entries.iter().map(|(n, _)| n.as_str()).filter(theirs).collect::<Vec<_>>().join(", ");
            let backup = write_text(env, path, text.as_deref(), &new, bom, !replaced.is_empty())?;
            let backup = backup.and_then(|b| Some(b.file_name()?.to_string_lossy().into_owned()));
            vec![match backup {
                Some(b) if replaced.is_empty() => format!("{file}，备份 {b}"),
                Some(b) => format!("{file}（替换了原来的 {replaced}，原来的登记存在 {b}）"),
                None => file,
            }]
        };
        // an open app goes on with the servers it has started, those of the old program too
        if self == Client::Desktop && (new_exe || !same) {
            let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).unwrap_or_default();
            record.insert(DESKTOP_REGISTERED.to_string(), json!(now.as_secs()));
            if env.world.desktop_started().is_some() {
                notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会用上"));
            }
        }
        Ok(notes)
    }

    pub fn uninstall(self, env: &Env) -> Step<Vec<String>> {
        if self == Client::Claude {
            return claude_uninstall(env);
        }
        let paths = self.paths(env, false)?;
        let mut notes = together(paths.iter().map(|path| self.unregister(env, path)))?;
        if self == Client::Desktop && !notes.is_empty() && env.world.desktop_started().is_some() {
            notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会去掉"));
        }
        Ok(notes)
    }

    /// Takes our entries out of one configuration: its path when there were any. A file with nothing but ours, which
    /// the installer made, goes; a link stays and leads to an empty one.
    fn unregister(self, env: &Env, path: &Path) -> Step<Vec<String>> {
        let none = Vec::new();
        let read = read_text(path).and_then(|(text, bom)| {
            Ok((text.as_deref().map(|t| self.transform(Some(t), &none)).transpose()?.unwrap_or_default(), text, bom))
        });
        let (new, text, bom) = read.map_err(|why| self.by_hand(path, &none, why))?;
        let Some(text) = text.filter(|t| *t != new) else { return Ok(Vec::new()) };
        // dsh does not start with an empty file: what is left of one the installer made is `[]`
        let nothing = is_blank(&new) || self == Client::Dsh && new.trim() == "[]" && !self.had_others(path);
        if nothing && fs::read_link(path).is_err() {
            fs::remove_file(path).at(path)?;
        } else {
            write_text(env, path, Some(&text), &new, bom, false)?;
        }
        Ok(vec![show(path)])
    }

    /// Whether `path` was there before we registered in it: one of the installer's backups beside it has none of ours.
    fn had_others(self, path: &Path) -> bool {
        let start = format!("{}.bak-", path.file_name().unwrap_or_default().to_string_lossy());
        let beside = path.parent().and_then(|folder| fs::read_dir(folder).ok()).into_iter().flatten().flatten();
        let backups = beside.filter(|e| {
            let name = e.file_name().to_string_lossy().into_owned();
            name.starts_with(&start) && name.ends_with("-ropeway")
        });
        backups.into_iter().any(|e| {
            let servers = self.servers_in(&e.path()).unwrap_or_default();
            !NAMES.iter().any(|n| servers.get(*n).is_some_and(is_ours))
        })
    }

    /// [(configuration file, {name: its entry} or why it cannot be read)], plus notes for the self-check.
    pub fn registered(self, env: &Env) -> Step<(Registered, Vec<String>)> {
        if self == Client::Claude {
            let data = claude_read(env)?;
            return Ok((vec![(claude_config(env), Ok(claude_servers(&data)))], claude_shadows(&data)));
        }
        if self == Client::Desktop {
            let Some((chosen, others)) = desktop_configs(env) else { return Ok((Vec::new(), Vec::new())) };
            let servers = self.servers_in(&chosen);
            let mut notes: Vec<String> = others.iter().map(|path| self.another(path)).collect();
            let changed = env.read_record().get(DESKTOP_REGISTERED).and_then(Value::as_u64);
            if let (Some(started), Some(changed)) = (env.world.desktop_started(), changed)
                && SystemTime::UNIX_EPOCH + Duration::from_secs(changed) > started
            {
                notes.push(format!(
                    "Claude 桌面版是在 {} 或 {EXE} 改动之前打开的：{DESKTOP_RESTART}后才会用上现在的登记和程序",
                    show(&chosen)
                ));
            }
            return Ok((vec![(chosen, servers)], notes));
        }
        let read = |path: PathBuf| {
            let servers = self.servers_in(&path);
            (path, servers)
        };
        Ok((self.paths(env, false)?.into_iter().map(read).collect(), Vec::new()))
    }

    /// What the self-check says of a configuration that is not the one changed last: the app may start its servers too.
    fn another(self, path: &Path) -> String {
        let start = format!("另有一份 {}的配置 {}，不是最近改过的那份", self.label(), show(path));
        let servers = match self.servers_in(path) {
            Ok(servers) => servers,
            Err(why) => return format!("{start}，没有检查：{}", why.text()),
        };
        let ours = NAMES.into_iter().filter(|n| servers.get(*n).is_some_and(is_ours)).collect::<Vec<_>>().join("、");
        if ours.is_empty() {
            return format!("{start}，里面没有 Ropeway 的登记，不用处理");
        }
        format!(
            "{start}，里面还登记着 Ropeway 的 {ours}：桌面版从 19.56994.1 起也会启动那里的服务器。打开这个文件，\
             删掉 mcpServers 里的 {ours}，再{DESKTOP_RESTART}"
        )
    }
}

/// What `install` says of a configuration that has the entries already.
fn unchanged(path: &Path) -> String {
    format!("{}（登记没有变，没有动它）", show(path))
}

/// [(configuration file, {name: its entry} or why it cannot be read)].
type Registered = Vec<(PathBuf, Step<Map<String, Value>>)>;

// Claude Code keeps live state in .claude.json: registrations go through its own CLI (user scope).

fn claude_config(env: &Env) -> PathBuf {
    Client::Claude.folder(env).join(".claude.json")
}

fn claude_guard(env: &Env) -> Step<PathBuf> {
    env.claude_redirected()?;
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

fn claude_server(env: &Env, name: &str) -> Step<Option<Value>> {
    Ok(claude_servers(&claude_read(env)?).get(name).cloned())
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

fn claude_run(env: &Env, exe: &Path, args: &[&str]) -> Step<Ran> {
    let args: Vec<String> = args.iter().map(|a| a.to_string()).collect();
    Ok(env.world.run(exe, &args, &[], Duration::from_secs(120))?)
}

/// `r`'s last words without the values that stand in `server`'s environment and headers: keys and passwords.
fn claude_said(r: &Ran, server: &Value) -> String {
    let secret = |key: &str| server.get(key).and_then(Value::as_object).into_iter().flat_map(|all| all.values());
    let mut said = r.tail(600);
    for value in secret("env").chain(secret("headers")).map(plain).filter(|v| v.len() > 3) {
        said = said.replace(&value, "***");
    }
    said
}

/// Takes `name` out, when it is there.
fn claude_remove(env: &Env, exe: &Path, name: &str) -> Step<()> {
    let Some(old) = claude_server(env, name)? else { return Ok(()) };
    let r = claude_run(env, exe, &["mcp", "remove", name, "-s", "user"])?;
    if r.code != Some(0) || claude_server(env, name)?.is_some() {
        return refused(format!("claude mcp remove {name} 失败：{}", claude_said(&r, &old)));
    }
    Ok(())
}

/// Registers `server` as `name` and looks for it: some versions of the CLI end with 0 without having saved it.
fn claude_add(env: &Env, exe: &Path, name: &str, server: &Value) -> Step<()> {
    let r = claude_run(env, exe, &["mcp", "add-json", name, &server.to_string(), "-s", "user"])?;
    if r.code != Some(0) {
        return refused(format!("claude mcp add-json {name} 失败：{}", claude_said(&r, server)));
    }
    let same = |got: &Value| {
        let of = |s: &Value| (command_of(s), args_of(s), s.get("url").cloned());
        of(got) == of(server)
    };
    if !claude_server(env, name)?.is_some_and(|got| same(&got)) {
        return refused(format!("登记后 {} 里的 {name} 和预期不符", show(&claude_config(env))));
    }
    Ok(())
}

/// Saves the entry `old` whole beside Claude Code's configuration, in the same form. It may have keys in it: no message
/// shows it.
fn claude_save(env: &Env, name: &str, old: &Value) -> Step<PathBuf> {
    let text = pretty(&json!({"mcpServers": {name: old}})) + "\n";
    let config = claude_config(env);
    let first = PathBuf::from(format!("{}.{name}.bak-{}-ropeway", show(&config), env.today));
    save(&config, first, text.as_bytes())
}

/// Registers `e` as `name` in place of the entry `old`. When that fails, `old` comes back.
fn claude_replace(env: &Env, exe: &Path, name: &str, e: &Entry, old: Option<&Value>) -> Step<Vec<String>> {
    let saved = old.filter(|old| !is_ours(old)).map(|old| claude_save(env, name, old)).transpose()?;
    let done = claude_remove(env, exe, name).and_then(|()| claude_add(env, exe, name, &json_entry(e, true)));
    let Err(why) = done else {
        return Ok(saved.map(|file| format!("替换了原来的 {name}，原来那条存在 {}", show(&file))).into_iter().collect());
    };
    let Some(old) = old else { return Err(why) };
    let why = why.text();
    let there = claude_server(env, name).ok().flatten().as_ref() == Some(old);
    let back = there || claude_remove(env, exe, name).and_then(|()| claude_add(env, exe, name, old)).is_ok();
    if back {
        return refused(format!("{why}。原来的 {name} 登记没有丢，还是原样"));
    }
    let file = saved.map_or_else(|| claude_save(env, name, old), Ok)?;
    refused(format!("{why}。原来的 {name} 登记也没能放回去，它完整地存在 {}", show(&file)))
}

fn claude_install(env: &Env, entries: &Entries) -> Step<Vec<String>> {
    let exe = claude_guard(env)?;
    let before = claude_servers(&claude_read(env)?);
    let mut entries = carry_over(entries, &before, &JSON_KEYS);
    // the CLI saves an entry as it is given (2.1.358), so one that is there can be told. Registered anew it would leave
    // the servers of open sessions running (anthropics/claude-code#79740)
    entries.retain(|(name, e)| before.get(name) != Some(&json_entry(e, true)));
    let mut notes =
        together(entries.iter().map(|(name, e)| claude_replace(env, &exe, name, e, before.get(name))))?;
    if entries.is_empty() {
        notes.push(unchanged(&claude_config(env)));
    }
    notes.extend(claude_shadows(&claude_read(env)?));
    Ok(notes)
}

fn claude_uninstall(env: &Env) -> Step<Vec<String>> {
    let exe = claude_guard(env)?;
    let servers = claude_servers(&claude_read(env)?);
    let ours = NAMES.iter().filter(|n| servers.get(**n).is_some_and(is_ours));
    together(ours.map(|name| claude_remove(env, &exe, name).map(|()| vec![name.to_string()])))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::report::Partly;
    use crate::tests::{Fake, temp};
    use std::cell::RefCell;
    use std::collections::BTreeSet;
    use std::rc::Rc;

    const SERVER_EXE: &str = r"C:\Users\张 三\.ropeway\server\ropeway.exe";

    fn ours() -> Entries {
        NAMES
            .iter()
            .map(|n| {
                let args = vec!["serve".to_string(), "--app".to_string(), n.to_string()];
                (n.to_string(), Entry { command: SERVER_EXE.to_string(), args, more: Map::new() })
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
    fn codex_replaces_the_old_entry_and_keeps_the_rest() {
        let new = codex_text(Some(CODEX), &ours()).unwrap();
        let data = table(&new);
        for (name, e) in ours() {
            assert_eq!(get(&data, &["mcp_servers", &name]), &Toml::Table(codex_table(&e, None)));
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
            Entry {
                command: "C:\\a \"b\"\\py.exe".into(),
                args: vec!["C:\\张 三\\x.py".into(), "tab\there".into()],
                ..Entry::default()
            },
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
        ] {
            assert!(matches!(codex_text(Some(&text), &ours()), Err(Refused(_))), "{label}");
        }
    }

    #[test]
    fn codex_a_cut_that_still_parses_but_loses_settings_is_refused() {
        // what a line inside a multi-line string could do to the line-based cut: drop a table that is not ours
        let result = codex_text_with(Some(CODEX), &ours(), |_, _| "model = \"gpt-6\"\n".to_string());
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
            "{\n  \"mcpServers\": {\n    \"other\": {\n      \"command\": \"x\"\n    }\n  },\n  \"theme\": \"dark\"\n}"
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
        let world = Fake::default();
        let env = crate::tests::home_env(&world, &home);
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
        let folder = home.join("AppData").join("Local").join("Claude-Data").join("claude_x");
        fs::create_dir_all(&folder).unwrap();
        let config = folder.join(DESKTOP_CONFIG);
        set_file(&config, 5_000);
        let (now, minute) = (SystemTime::now(), Duration::from_secs(60));
        let with = |started: Option<SystemTime>, check: &dyn Fn(&Env)| {
            let world = Fake { desktop: started, ..Fake::default() };
            check(&crate::tests::home_env(&world, &home));
        };
        let said = |env: &Env| {
            let (found, notes) = Client::Desktop.registered(env).unwrap();
            assert_eq!(found.len(), 1);
            notes.iter().any(|n| n.contains("改动之前打开的"))
        };
        with(Some(now - minute), &|env| assert!(!said(env))); // no record of ours: nothing to compare with
        with(Some(now - minute), &|env| {
            let mut record = Map::new();
            let notes = Client::Desktop.install(env, &ours(), false, &mut record).unwrap();
            assert!(notes.last().unwrap().starts_with("Claude 桌面版开着"), "{notes:?}");
            env.write_record(&record).unwrap();
            // the same registrations again: the app has them, whenever it started
            let mut again = Map::new();
            let notes = Client::Desktop.install(env, &ours(), false, &mut again).unwrap();
            assert_eq!((notes, again), (vec![format!("{}（登记没有变，没有动它）", show(&config))], Map::new()));
        });
        // the app's own later write of the file changes nothing
        for later in [Duration::ZERO, 2 * minute] {
            let file = fs::File::options().write(true).open(&config).unwrap();
            file.set_modified(now + later).unwrap();
            for (started, expected) in [(None, false), (Some(now - minute), true), (Some(now + minute), false)] {
                with(started, &|env| assert_eq!(said(env), expected, "{started:?} {later:?}"));
            }
        }
        with(None, &|env| assert_eq!(Client::Desktop.uninstall(env).unwrap(), vec![show(&config)]));
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn desktop_configurations_beside_the_newest_are_looked_into() {
        let home = temp("desktop older");
        let (world, app_data) = (Fake::default(), home.join("AppData"));
        let env = crate::tests::home_env(&world, &home);
        let chosen = app_data.join("Local").join("Claude-Data").join("claude_x").join(DESKTOP_CONFIG);
        let package = app_data.join("Local").join("Packages").join("Claude_x").join("LocalCache").join("Roaming");
        let (package, classic) = (package.join("Claude").join(DESKTOP_CONFIG), app_data.join("Roaming").join("Claude"));
        put(&chosen, "{}");
        let said = |text: &str| {
            put(&package, text);
            fs::File::options().write(true).open(&package).unwrap().set_modified(SystemTime::UNIX_EPOCH).unwrap();
            let (found, notes) = Client::Desktop.registered(&env).unwrap();
            assert_eq!(found.iter().map(|(path, _)| path).collect::<Vec<_>>(), [&chosen]);
            assert!(notes.len() == 1 && notes[0].contains(&show(&package)), "{notes:?}");
            assert!(!notes[0].contains("不读它"), "{notes:?}");
            notes[0].clone()
        };
        // ours from an earlier release beside another program's
        let left = json!({"mcpServers": {"daz": {"command": EARLIER}, "blender": blender_mcp()}}).to_string();
        let note = said(&left);
        assert!(note.contains("还登记着 Ropeway 的 daz：") && note.contains("删掉 mcpServers 里的 daz，"), "{note}");
        assert!(!note.contains("不用处理"), "{note}");
        let note = said(&desktop_text(None, &ours()).unwrap());
        assert!(note.contains("删掉 mcpServers 里的 daz、blender，"), "{note}");
        // none of ours, and one that cannot be read
        assert!(said(&json!({"mcpServers": {"daz": blender_mcp()}}).to_string()).ends_with("，不用处理"));
        assert!(said("{ // mine\n}").contains("，没有检查："));
        assert!(!classic.exists());
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn our_registrations_are_known_by_their_program() {
        assert!(is_ours(&json!({"command": SERVER_EXE, "args": ["serve", "--app", "daz"]})));
        assert!(is_ours(&json!({"command": EARLIER, "args": ["serve", "--app", "daz"]})));
        assert!(is_ours(&json!({"command": r"C:\USERS\ZHANG~1\ROPEWA~1\server\ROPEWAY.EXE"})));
        assert!(!is_ours(&json!({"command": "uvx", "args": ["daz-mcp-server"]})));
        assert!(!is_ours(&json!("ropeway.exe")));
    }

    #[test]
    fn arguments_the_user_added() {
        let added = |args: Value| added_args(&json!({"command": "ropeway.exe", "args": args}));
        assert_eq!(added(json!(["serve", "--app", "daz"])), Vec::<String>::new());
        assert_eq!(added(json!(["--app=daz"])), Vec::<String>::new());
        assert_eq!(added(json!(["serve", "--app", "daz", "--mailbox", "D:\\m"])), ["--mailbox", "D:\\m"]);
    }

    /// Where an earlier Ropeway had its server.
    const EARLIER: &str = r"D:\张 三\Ropeway 0.4\ropeway.exe";

    /// What an earlier Ropeway wrote into a configuration with markers, `lines` its own.
    fn earlier_block(lines: &str) -> String {
        format!("{BEGIN}\n{lines}{END}\n")
    }

    #[test]
    fn codex_takes_an_earlier_entry_over_with_what_the_user_added() {
        let old = format!(
            "model = \"gpt-6\"\n\n{}\n[mcp_servers.daz.tools.run_daz_script]\napproval_mode = \"approve\"\n",
            earlier_block(&format!(
                "[mcp_servers.daz]\ncommand = {0}\nargs = [\"serve\", \"--app\", \"daz\", \"--mailbox\", \"D:\\\\m\"]\n\
                 startup_timeout_sec = 30\ntool_timeout_sec = 120\nenabled_tools = [\"a\", \"b\"]\n\
                 env = {{ \"MINE\" = \"1\" }}\n\
                 [mcp_servers.blender]\ncommand = {0}\nargs = [\"serve\", \"--app\", \"blender\"]\n",
                toml_str(EARLIER)
            ))
        );
        let new = codex_text(Some(&old), &ours()).unwrap();
        assert!(!new.contains(BEGIN) && !new.contains(END) && !new.contains("Ropeway 0.4"), "{new}");
        let data = table(&new);
        let server = |name: &str| toml::to_json(get(&data, &["mcp_servers", name]));
        assert_eq!(
            server("daz"),
            json!({
                "command": SERVER_EXE, "args": ["serve", "--app", "daz", "--mailbox", "D:\\m"],
                "startup_timeout_sec": 30, "tool_timeout_sec": 120, "enabled_tools": ["a", "b"],
                "env": {"MINE": "1"}, "tools": {"run_daz_script": {"approval_mode": "approve"}},
            })
        );
        assert_eq!(server("blender")["args"], json!(["serve", "--app", "blender"]));
        assert_eq!(codex_text(Some(&new), &ours()).unwrap(), new); // again: the same
        assert_eq!(codex_text(Some(&new), &none()).unwrap(), "model = \"gpt-6\"\n");
        assert_eq!(codex_text(Some(&old), &none()).unwrap(), "model = \"gpt-6\"\n"); // without an install in between
        // a setting Codex put outside the block goes with its server
        let outside = format!("{new}\n[mcp_servers.daz.tools.x]\napproval_mode = \"approve\"\n");
        assert_eq!(table(&codex_text(Some(&outside), &none()).unwrap()), table("model = \"gpt-6\"\n"));
    }

    #[test]
    fn json_clients_take_an_earlier_entry_over_with_what_the_user_added() {
        let old = json!({"mcpServers": {
            "blender": {"type": "stdio", "command": EARLIER, "args": ["serve", "--app", "blender", "--mailbox", "m"],
                        "env": {"K": "v"}, "disabled": true},
            "daz": {"command": "uvx", "args": ["daz-mcp"], "env": {"DAZ_PORT": "18811"}},
        }});
        let data: Value = serde_json::from_str(&cursor_text(Some(&old.to_string()), &ours()).unwrap()).unwrap();
        assert_eq!(
            data["mcpServers"]["blender"],
            json!({"type": "stdio", "command": SERVER_EXE, "args": ["serve", "--app", "blender", "--mailbox", "m"],
                   "env": {"K": "v"}, "disabled": true})
        );
        // another program's env is its own
        assert_eq!(
            data["mcpServers"]["daz"],
            json!({"type": "stdio", "command": SERVER_EXE, "args": ["serve", "--app", "daz"]})
        );
        // a mailbox given now wins, and is there once
        let mut given = ours();
        for (_, e) in &mut given {
            e.args.extend(["--mailbox".to_string(), "new".to_string()]);
        }
        let text = cursor_text(Some(&data.to_string()), &given).unwrap();
        let data: Value = serde_json::from_str(&text).unwrap();
        assert_eq!(data["mcpServers"]["blender"]["args"], json!(["serve", "--app", "blender", "--mailbox", "new"]));
        assert_eq!(
            serde_json::from_str::<Value>(&cursor_text(Some(&text), &none()).unwrap()).unwrap()["mcpServers"],
            json!({})
        );
    }

    #[test]
    fn dsh_takes_an_earlier_entry_over_with_what_the_user_added() {
        let item = |name: &str, more: &str| {
            format!(
                "- insert:\n    - id: mcp-{name}\n      name: '@deepseek-ai/dsh-mcp-client'\n      config:\n        \
                 serverName: {name}\n        transport: stdio\n        command: '{EARLIER}'\n        args: ['serve', \
                 '--app', '{name}']\n        toolLoading: on-demand\n        toolCallTimeoutMs: 120000\n{more}"
            )
        };
        let env = "        env:\n          MINE: '1'\n          Y: 'two words'\n";
        let old = format!("{DSH_WITHOUT_DAZ}\n{}", earlier_block(&(item("daz", env) + &item("blender", ""))));
        let new = dsh_text(Some(&old), &ours()).unwrap();
        assert_eq!((new.matches(BEGIN).count(), new.matches(env).count()), (0, 1), "{new}");
        assert!(new.find(env).unwrap() < new.find("serverName: blender").unwrap());
        let servers = dsh_servers(&new).unwrap();
        assert!(NAMES.iter().all(|n| servers[*n]["command"] == SERVER_EXE), "{new}");
        assert_eq!(dsh_text(Some(&new), &ours()).unwrap(), new);
        assert_eq!(dsh_text(Some(&new), &none()).unwrap(), DSH_WITHOUT_DAZ);
        assert_eq!(dsh_text(Some(&old), &none()).unwrap(), DSH_WITHOUT_DAZ); // without an install in between too
    }

    #[test]
    fn dsh_replaces_the_old_entry_and_keeps_the_rest_byte_for_byte() {
        let new = dsh_text(Some(DSH), &ours()).unwrap();
        assert!(new.starts_with(DSH_WITHOUT_DAZ));
        let servers = dsh_servers(&new).unwrap();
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
            Entry {
                command: "C:\\it's\\py.exe".into(),
                args: vec!["C:\\张 三\\o'k\\x.exe".into()],
                ..Entry::default()
            },
        )];
        let servers = dsh_servers(&dsh_text(Some(""), &odd).unwrap()).unwrap();
        assert_eq!(servers["daz"], json!({"command": "C:\\it's\\py.exe", "args": ["C:\\张 三\\o'k\\x.exe"]}));
    }

    #[test]
    fn yaml_texts_and_lists_as_yaml_reads_them() {
        for (text, want) in [
            (" 'it''s' # x", json!("it's")),
            (r#" "a\tb \"c\" \\ \x41\u4e2d\U0001F600""#, json!("a\tb \"c\" \\ A中😀")),
            (" \"C:\\\\long \\\n    path\\\\x.exe\"", json!("C:\\long path\\x.exe")), // a line ending with a backslash
            (" C:\\a b#c\\x.exe # y\n", json!("C:\\a b#c\\x.exe")),
            (" plain\n    over two lines\n    # y\n", json!("plain over two lines")),
            (" [ a b, 'c, d' , \"]\", ]", json!(["a b", "c, d", "]"])),
            (" []", json!([])),
            ("\n  - a # x\n  # y\n  - 'b'\n  - c - d\n", json!(["a", "b", "c - d"])),
            (" 'a''", Value::Null), // no end
            (r#" "\q""#, Value::Null),
            (" [a, [b]]", Value::Null),
            (" {a: b}", Value::Null),
            (" |\n  block\n", Value::Null),
            (" *anchor", Value::Null),
            ("", Value::Null),
        ] {
            assert_eq!(yaml_value(text), want, "{text:?}");
        }
    }

    #[test]
    fn dsh_refuses_an_item_that_also_registers_something_else() {
        let both = "- insert:\n    - id: a\n      config:\n        serverName: daz\n    - id: b\n      config:\n        serverName: other\n";
        assert!(matches!(dsh_text(Some(both), &ours()), Err(Refused(_))));
    }

    /// Our row stays when it is the other one in its item that goes, or that is rewritten (root plan item 146).
    #[test]
    fn dsh_changes_a_row_of_ours_in_its_place() {
        let (daz, blender) = DSH_OURS.split_at(DSH_OURS.find("- insert:\n    - id: mcp-blender").unwrap());
        let theirs = "    - id: blender-mcp\n      config:\n        serverName: blender\n        command: uvx\n";
        assert_eq!(dsh_text(Some(&format!("{daz}{theirs}")), &ours()).unwrap(), format!("{daz}\n{blender}"));
        // written by hand: a `-` alone, a comment further left than its setting
        let old = r"- insert:
    -
      disabled: true
      id: mcp-daz
      config:
        serverName: daz
        command: 'D:\old\ropeway.exe'
        env:
# mine
          K: v
";
        let new = dsh_text(Some(old), &ours()[..1].to_vec()).unwrap();
        assert_eq!(new, format!("{daz}        env:\n        # mine\n          K: v\n      disabled: true\n"));
    }

    // ---- somebody else's entries beside ours (root plan item 135) ----

    /// Our two servers in Codex's file, as the installer writes them.
    const CODEX_OURS: &str = r#"[mcp_servers.daz]
command = "C:\\Users\\张 三\\.ropeway\\server\\ropeway.exe"
args = ["serve", "--app", "daz"]
startup_timeout_sec = 30
tool_timeout_sec = 120
[mcp_servers.blender]
command = "C:\\Users\\张 三\\.ropeway\\server\\ropeway.exe"
args = ["serve", "--app", "blender"]
startup_timeout_sec = 30
tool_timeout_sec = 120
"#;

    /// (what happened, Codex's file since, what is left of it without us). An earlier release wrote markers around our
    /// tables; Codex (toml_edit) puts a new server after the last one and a first table of another kind at the end,
    /// both before the closing marker, and removes a table with the comments above it, a marker too.
    fn codex_cases() -> Vec<(&'static str, String, &'static str)> {
        let blender = &CODEX_OURS[CODEX_OURS.find("[mcp_servers.blender]").unwrap()..];
        vec![
            (
                "a server added later",
                format!(
                    "model = \"gpt-6\"\n\n{BEGIN}\n{CODEX_OURS}\n[mcp_servers.context7]\ncommand = \"npx\"\n\
                     args = [\"-y\", \"@upstash/context7-mcp\"]\n{END}\n"
                ),
                "model = \"gpt-6\"\n\n[mcp_servers.context7]\ncommand = \"npx\"\nargs = [\"-y\", \"@upstash/context7-mcp\"]\n",
            ),
            (
                "the first trusted project",
                format!(
                    "model = \"gpt-6\"\n\n{BEGIN}\n{CODEX_OURS}\n[projects.'C:\\work']\ntrust_level = \"trusted\"\n{END}\n"
                ),
                "model = \"gpt-6\"\n\n[projects.'C:\\work']\ntrust_level = \"trusted\"\n",
            ),
            (
                "no opening marker: `codex mcp remove daz` took it",
                format!("model = \"gpt-6\"\n\n[mcp_servers.other]\ncommand = \"x\"\n{blender}{END}\n"),
                "model = \"gpt-6\"\n\n[mcp_servers.other]\ncommand = \"x\"\n",
            ),
            (
                "no closing marker",
                format!("model = \"gpt-6\"\n\n{BEGIN}\n{CODEX_OURS}\n[mcp_servers.other]\ncommand = \"x\"\n"),
                "model = \"gpt-6\"\n\n[mcp_servers.other]\ncommand = \"x\"\n",
            ),
            (
                "comments above the next table",
                format!(
                    "model = \"gpt-6\"\n\n{BEGIN}\n{CODEX_OURS}\n# my fast profile\n# for small questions\n\
                     [profiles.fast]\nmodel = \"gpt-6-mini\"\n{END}\n"
                ),
                "model = \"gpt-6\"\n\n# my fast profile\n# for small questions\n[profiles.fast]\nmodel = \"gpt-6-mini\"\n",
            ),
            (
                "no marker, ours between two others",
                format!("[mcp_servers.a]\ncommand = \"a\"\n\n{CODEX_OURS}\n# b's\n[mcp_servers.b]\ncommand = \"b\"\n"),
                "[mcp_servers.a]\ncommand = \"a\"\n\n# b's\n[mcp_servers.b]\ncommand = \"b\"\n",
            ),
            ("nothing but ours", format!("{BEGIN}\n{CODEX_OURS}{END}\n"), ""),
        ]
    }

    /// Takes `old` through every way our entries come and go, with `edit` (codex_text, dsh_text): `installed` is the
    /// file with ours in it, `others` without. Returns what came out otherwise.
    fn round(
        edit: fn(Option<&str>, &Entries) -> Step<String>,
        (what, old, others, installed): (&str, &str, &str, &str),
    ) -> Vec<String> {
        let mut wrong = Vec::new();
        let mut look = |step: &str, got: Step<String>, want: &str| {
            if got.as_deref() != Ok(want) {
                wrong.push(format!("{what}, {step}: {got:?}\n  not {want:?}"));
            }
            got.unwrap_or_default()
        };
        look("uninstalled at once", edit(Some(old), &none()), others);
        // an older server first, from another folder; then the update, the same again, the uninstall
        let doubled = |exe: &str| exe.replace('\\', "\\\\"); // as TOML writes it
        let moved = installed.replace(&doubled(SERVER_EXE), &doubled(EARLIER)).replace(SERVER_EXE, EARLIER);
        let older = look("an older one", edit(Some(old), &from(EARLIER)), &moved);
        let new = look("updated", edit(Some(&older), &ours()), installed);
        let new = look("installed again", edit(Some(&new), &ours()), installed);
        look("uninstalled", edit(Some(&new), &none()), others);
        wrong
    }

    /// [`ours`], started from another place.
    fn from(exe: &str) -> Entries {
        let mut entries = ours();
        entries.iter_mut().for_each(|(_, e)| e.command = exe.to_string());
        entries
    }

    fn crlf(text: &str) -> String {
        text.replace('\n', "\r\n")
    }

    #[test]
    fn codex_keeps_what_others_put_beside_ours() {
        let mut wrong = Vec::new();
        for (what, old, others) in codex_cases() {
            let gap = if others.is_empty() { "" } else { "\n" };
            let installed = format!("{others}{gap}{CODEX_OURS}");
            wrong.extend(round(codex_text, (what, &old, others, &installed)));
            if !others.is_empty() {
                wrong.extend(round(codex_text, (what, &crlf(&old), &crlf(others), &crlf(&installed))));
            }
        }
        assert!(wrong.is_empty(), "{}", wrong.join("\n"));
    }

    /// Our two items in dsh's patch list, as the installer writes them.
    const DSH_OURS: &str = r"- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        transport: stdio
        command: 'C:\Users\张 三\.ropeway\server\ropeway.exe'
        args: ['serve', '--app', 'daz']
        toolLoading: on-demand
        toolCallTimeoutMs: 120000
- insert:
    - id: mcp-blender
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: blender
        transport: stdio
        command: 'C:\Users\张 三\.ropeway\server\ropeway.exe'
        args: ['serve', '--app', 'blender']
        toolLoading: on-demand
        toolCallTimeoutMs: 120000
";

    /// A row as dsh's plugin page adds one: to the list's last `- insert:` item.
    const DSH_ROW: &str = "    - id: mcp-notes
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: notes
        command: notes-mcp
";

    /// (what is in dsh's patch file, the file, what is left of it without us). dsh stops at an empty file and at one
    /// with comments alone; `[]` is its empty list.
    fn dsh_cases() -> Vec<(&'static str, String, String)> {
        const SKIN: &str = "# Cordis patch rows\n- id: ui-skin\n  name: dsh-claude-style\n";
        let case = |what, old: String, others: String| (what, old, others);
        vec![
            case(
                "somebody else's row in our list",
                format!("{SKIN}\n{BEGIN}\n{DSH_OURS}{DSH_ROW}{END}\n"),
                format!("{SKIN}\n- insert:\n{DSH_ROW}"),
            ),
            case(
                "the same, and dsh wrote the file without comments",
                format!("- id: ui-skin\n{DSH_OURS}{DSH_ROW}"),
                format!("- id: ui-skin\n- insert:\n{DSH_ROW}"),
            ),
            case(
                "an item between the markers",
                format!("{SKIN}\n{BEGIN}\n{DSH_OURS}# not now\n- id: theme\n  disabled: true\n{END}\n"),
                format!("{SKIN}\n# not now\n- id: theme\n  disabled: true\n"),
            ),
            case("no opening marker", format!("{SKIN}{DSH_OURS}{END}\n"), SKIN.to_string()),
            case("no closing marker", format!("{SKIN}\n{BEGIN}\n{DSH_OURS}"), SKIN.to_string()),
            case("no comments", format!("- id: ui-skin\n{DSH_OURS}"), "- id: ui-skin\n".to_string()),
            case("an empty list", "[]\n".to_string(), "[]\n".to_string()),
            case("an empty list and comments", "# mine\n[]\n".to_string(), "# mine\n[]\n".to_string()),
            case("nothing but ours", format!("{BEGIN}\n{DSH_OURS}{END}\n"), "[]\n".to_string()),
            case("ours and a comment", format!("# mine\n\n{BEGIN}\n{DSH_OURS}{END}\n"), "# mine\n[]\n".to_string()),
            case(
                "items indented by spaces",
                "  - id: ui-skin\n    name: dsh-claude-style\n".to_string(),
                "  - id: ui-skin\n    name: dsh-claude-style\n".to_string(),
            ),
        ]
    }

    #[test]
    fn dsh_keeps_what_others_put_beside_ours() {
        let mut wrong = Vec::new();
        for (what, old, others) in dsh_cases() {
            let indent = &others[..others.len() - others.trim_start_matches(' ').len()];
            let mine: String = DSH_OURS.lines().map(|l| format!("{indent}{l}\n")).collect();
            let kept = others.strip_suffix("[]\n").unwrap_or(&others);
            let gap = if kept.is_empty() { "" } else { "\n" };
            // ours stays where it is, without an earlier release's markers; else it comes at the end
            let installed: String = if old.contains(DSH_OURS) {
                old.split_inclusive('\n').filter(|l| !is_marker(l)).collect()
            } else {
                format!("{kept}{gap}{mine}")
            };
            wrong.extend(round(dsh_text, (what, &old, &others, &installed)));
            if !kept.is_empty() {
                wrong.extend(round(dsh_text, (what, &crlf(&old), &crlf(&others), &crlf(&installed))));
            }
        }
        assert!(wrong.is_empty(), "{}", wrong.join("\n"));
    }

    #[test]
    fn dsh_refuses_a_file_it_does_not_understand() {
        for text in [
            "rows: 1\n",                                                          // no list
            "[{ id: ui-skin }]\n",                                                // a list in one line
            "- id: a\nb: 1\n",                                                    // something after the list
            "- id: a\n---\n- id: b\n",                                            // two documents
            "- insert: [{ id: x, config: { serverName: daz, command: y } }]\n",   // our name, but not where
            "- insert:\n    - id: x\n      config: { \"serverName\": 'blender' }\n",
            "- insert:\n    - id: x\n      config:\n        serverName: daz\n  before: ui-skin\n", // more than its row
        ] {
            let edit = |entries: &Entries| Client::Dsh.transform(Some(text), entries);
            assert!(matches!(edit(&ours()), Err(Refused(_))), "{text}");
            assert_eq!(edit(&none()), Ok(text.to_string()), "nothing of ours in it: {text}");
        }
        // and one with a server of ours it cannot take out
        let ours_in_one_line = "- insert: [{ config: { serverName: daz, command: 'C:\\x\\ropeway.exe' } }]\n";
        assert!(matches!(Client::Dsh.transform(Some(ours_in_one_line), &none()), Err(Refused(_))));
        // other people's lists in one line are none of our business
        let theirs = "- insert: [{ id: x, config: { serverName: notes } }]\n";
        assert_eq!(dsh_text(Some(theirs), &ours()).unwrap(), format!("{theirs}\n{DSH_OURS}"));
    }

    /// dsh writes the file anew with a YAML library: quotes of its own, long values over several lines.
    #[test]
    fn dsh_entries_are_known_however_yaml_writes_them() {
        let args = json!(["serve", "--app", "daz", "--mailbox", "D:\\my mail"]);
        for config in [
            r#"        serverName: "daz"
        command: "C:\\my tools\\ropeway.exe"
        args: [ serve, --app, daz, --mailbox, "D:\\my mail" ] # mine
"#,
            r"        command: 'C:\my
          tools\ropeway.exe'
        args:
          [
            'serve',
            '--app',
            'daz',
            '--mailbox',
            'D:\my mail'
          ]
        serverName: 'daz' # ours
",
            r"        serverName: daz
        command: C:\my tools\ropeway.exe
        args:
        - serve
        - --app
        - daz
        - --mailbox
        - D:\my mail
",
        ] {
            let text = format!("- insert:\n    - id: mcp-daz\n      config:\n{config}- id: ui-skin\n");
            assert_eq!(
                Value::Object(dsh_servers(&text).unwrap()),
                json!({"daz": {"command": "C:\\my tools\\ropeway.exe", "args": args}}),
                "{text}"
            );
            assert_eq!(dsh_text(Some(&text), &none()).unwrap(), "- id: ui-skin\n");
        }
    }

    #[test]
    fn dsh_a_cut_that_loses_a_row_is_refused() {
        let old = format!("{DSH_WITHOUT_DAZ}{DSH_OURS}");
        let result = dsh_text_with(Some(&old), &none(), |_, _| "- id: ui-skin\n".to_string());
        assert!(matches!(result, Err(Refused(_))), "{result:?}");
    }

    // ---- the files ----

    /// A home with an Env of its own; the rest of the folder is the test's.
    fn at_home(label: &str, check: impl FnOnce(&Env, &Path)) {
        let (home, world) = (temp(label), Fake::default());
        check(&crate::tests::home_env(&world, &home), &home);
        fs::remove_dir_all(home).unwrap();
    }

    fn put(path: &Path, text: &str) {
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, text).unwrap();
    }

    fn names_in(folder: &Path) -> Vec<String> {
        let mut names: Vec<String> =
            fs::read_dir(folder).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
        names.sort();
        names
    }

    #[test]
    fn a_refused_file_stays_and_the_lines_to_paste_are_said() {
        at_home("by hand", |env, home| {
            let json = |typed: &str| {
                let server = |name: &str| {
                    format!(
                        "    \"{name}\": {{\n{typed}      \"command\": \"C:\\\\Users\\\\张 三\\\\.ropeway\\\\server\\\\ropeway.exe\",\n      \
                         \"args\": [\n        \"serve\",\n        \"--app\",\n        \"{name}\"\n      ]\n    }}"
                    )
                };
                format!("{{\n  \"mcpServers\": {{\n{},\n{}\n  }}\n}}", server("daz"), server("blender"))
            };
            let (codex, cursor) = (home.join(".codex").join("config.toml"), home.join(".cursor").join("mcp.json"));
            let desktop = home.join("AppData").join("Roaming").join("Claude").join(DESKTOP_CONFIG);
            let dsh = home.join(".dsh").join("profiles").join("web").join("cordis.patch.yml");
            let (toml, typed) = (CODEX_OURS.to_string(), json("      \"type\": \"stdio\",\n"));
            for (client, path, text, lines) in [
                (Client::Codex, codex.clone(), "model = \"ropeway.exe\n", toml.clone()),
                (Client::Codex, codex, "mcp_servers.daz.command = \"ropeway.exe\"\n", toml),
                (Client::Cursor, cursor, "{\n  // ropeway.exe\n}\n", typed),
                (Client::Desktop, desktop, "{\"mcpServers\": [\"ropeway.exe\"]}", json("")),
                (Client::Dsh, dsh, "rows: ropeway.exe\n", DSH_OURS.to_string()),
            ] {
                put(&path, text);
                let Err(Refused(why)) = client.install(env, &ours(), false, &mut Map::new()) else { panic!("{text}") };
                assert!(why.contains("，没有改动。") && why.contains(&show(&path)), "{why}");
                assert_eq!(why.split_once("：\n").unwrap().1, lines.trim_end(), "{text}");
                // a file that names our program cannot be taken for one without us
                let Err(Refused(why)) = client.uninstall(env) else { panic!("{text}") };
                assert!(why.contains(&format!("请手动把 {} 里的 daz 和 blender", show(&path))), "{why}");
                assert_eq!(fs::read_to_string(&path).unwrap(), text);
                // the check says that it cannot read the file, not that nothing is registered
                let (found, _) = client.registered(env).unwrap();
                assert_eq!(found[0].1.is_err(), !text.starts_with("mcp_servers"), "{found:?}");
                // without our program in it there is nothing to take out
                let text = text.replace("ropeway.exe", "x");
                put(&path, &text);
                assert_eq!(client.uninstall(env), Ok(vec![]), "{text}");
                assert_eq!(fs::read_to_string(&path).unwrap(), text);
                assert_eq!(names_in(path.parent().unwrap()).len(), 1); // no backup, no temporary file
            }
        });
    }

    #[test]
    fn a_bad_profile_does_not_keep_the_others_from_being_done() {
        at_home("profiles", |env, home| {
            let patch = |name: &str| home.join(".dsh").join("profiles").join(name).join("cordis.patch.yml");
            for name in ["a", "b", "c"] {
                put(&patch(name), "- id: ui-skin\n");
            }
            put(&patch("b"), "rows: ropeway.exe\n");
            let Err(Partly { failed, done }) = Client::Dsh.install(env, &ours(), false, &mut Map::new()) else {
                panic!()
            };
            assert!(failed.len() == 1 && failed[0].contains(&show(&patch("b"))), "{failed:?}");
            assert!(done[0].starts_with(&show(&patch("a"))) && done[1].starts_with(&show(&patch("c"))), "{done:?}");
            for name in ["a", "c"] {
                assert_eq!(fs::read_to_string(patch(name)).unwrap(), format!("- id: ui-skin\n\n{DSH_OURS}"));
            }
            let Err(Partly { failed, done }) = Client::Dsh.uninstall(env) else { panic!() };
            assert_eq!((failed.len(), done), (1, vec![show(&patch("a")), show(&patch("c"))]));
            for name in ["a", "c"] {
                assert_eq!(fs::read_to_string(patch(name)).unwrap(), "- id: ui-skin\n");
            }
        });
    }

    #[test]
    fn dsh_has_no_empty_patch_file_afterwards() {
        at_home("empty patch", |env, home| {
            let profiles = home.join(".dsh").join("profiles");
            let patch = |name: &str| profiles.join(name).join("cordis.patch.yml");
            put(&profiles.join("new").join("cordis.yml"), "plugins: []\n");
            put(&patch("empty"), "[]\n");
            put(&patch("comments"), "# mine\n[]\n");
            for entries in [from(EARLIER), ours()] {
                // the second time there is one to back up
                Client::Dsh.install(env, &entries, false, &mut Map::new()).unwrap();
            }
            assert_eq!(fs::read_to_string(patch("new")).unwrap(), DSH_OURS);
            assert_eq!(Client::Dsh.uninstall(env).unwrap().len(), 3);
            assert!(!patch("new").exists()); // the installer made it
            assert_eq!(fs::read_to_string(patch("empty")).unwrap(), "[]\n");
            assert_eq!(fs::read_to_string(patch("comments")).unwrap(), "# mine\n[]\n");
        });
    }

    #[test]
    fn a_linked_configuration_stays_a_link() {
        #[cfg(windows)]
        use std::os::windows::fs::symlink_file as symlink;
        #[cfg(not(windows))]
        use std::os::unix::fs::symlink;
        at_home("linked", |env, home| {
            let (link, file) = (home.join(".codex").join("config.toml"), home.join("dotfiles").join("codex.toml"));
            put(&file, "model = \"gpt-6\"\n");
            fs::create_dir_all(link.parent().unwrap()).unwrap();
            if symlink(Path::new("..").join("dotfiles").join("codex.toml"), &link).is_err() {
                return eprintln!("not tested: this user may not make links (Windows: developer mode)");
            }
            let is_link = |path: &Path| fs::symlink_metadata(path).unwrap().file_type().is_symlink();
            Client::Codex.install(env, &ours(), false, &mut Map::new()).unwrap();
            assert!(is_link(&link));
            assert_eq!(fs::read_to_string(&file).unwrap(), format!("model = \"gpt-6\"\n\n{CODEX_OURS}"));
            assert_eq!(names_in(file.parent().unwrap()), ["codex.toml"]); // no temporary file left
            assert_eq!(names_in(link.parent().unwrap()).len(), 2); // the backup is beside what the client reads
            Client::Codex.uninstall(env).unwrap();
            assert_eq!(fs::read_to_string(&file).unwrap(), "model = \"gpt-6\"\n");
            // a link to a file that is not there yet, and nothing but ours in it afterwards
            fs::remove_file(&file).unwrap();
            Client::Codex.install(env, &ours(), false, &mut Map::new()).unwrap();
            assert_eq!(fs::read_to_string(&file).unwrap(), CODEX_OURS);
            Client::Codex.uninstall(env).unwrap();
            assert!(is_link(&link));
            assert_eq!(fs::read_to_string(&file).unwrap(), "");
        });
    }

    #[cfg(windows)]
    #[test]
    fn a_link_is_followed_to_its_end() {
        let home = temp("junctions"); // which anybody may make, unlike a link to a file
        let (first, second, end) = (home.join("first"), home.join("second"), home.join("end"));
        fs::create_dir(&end).unwrap();
        for (link, to) in [(&second, &end), (&first, &second)] {
            let mut make = std::process::Command::new("cmd");
            let made = make.args(["/c", "mklink", "/J"]).args([link, to]).output().unwrap();
            assert!(made.status.success(), "{made:?}");
        }
        assert_eq!((linked(&first), linked(&second), linked(&end)), (end.clone(), end.clone(), end));
        assert_eq!(linked(&home.join("missing")), home.join("missing"));
        fs::remove_dir_all(home).unwrap();
    }

    #[cfg(windows)]
    #[test]
    fn a_configuration_that_cannot_be_replaced_is_named_and_left() {
        use std::os::windows::fs::OpenOptionsExt;
        at_home("held", |env, home| {
            let path = home.join(".codex").join("config.toml");
            put(&path, "model = \"gpt-6\"\n");
            let held = fs::File::options().read(true).share_mode(1).open(&path).unwrap(); // others may read it
            let Err(Refused(why)) = Client::Codex.install(env, &ours(), false, &mut Map::new()) else { panic!() };
            assert!(why.starts_with(&show(&path)), "{why}");
            drop(held);
            assert_eq!(fs::read_to_string(&path).unwrap(), "model = \"gpt-6\"\n");
            assert!(!names_in(path.parent().unwrap()).iter().any(|n| n.ends_with("-tmp")));
        });
    }

    // ---- Claude Code ----

    /// What the CLI does with one call.
    #[derive(Clone, Copy, PartialEq)]
    enum Cli {
        Works,
        /// Ends with 1 and prints what it was given.
        Fails,
        /// Ends with 0 and saves nothing, as versions before 2.1.283 could.
        Forgets,
        Hangs,
    }

    /// Claude Code with `servers` in its configuration, and a CLI that does with (verb, name, given entry) what `how`
    /// says. `check` gets the Env, the configuration and the servers it holds.
    fn with_claude(
        servers: Value,
        how: impl Fn(&str, &str, &str) -> Cli + 'static,
        check: impl FnOnce(&Env, &Path, &dyn Fn() -> Value),
    ) {
        let (home, world) = (temp("claude"), Fake::default());
        let folder = home.join("claude");
        let config = folder.join(".claude.json");
        put(&config, &json!({"numStartups": 7, "mcpServers": servers}).to_string());
        put(&home.join("bin").join("claude.cmd"), "");
        let read = |config: &Path| serde_json::from_str::<Value>(&fs::read_to_string(config).unwrap()).unwrap();
        let file = config.clone();
        *world.claude.borrow_mut() = Some(Box::new(move |args: &[String]| {
            let (verb, name) = (args[1].as_str(), args[2].as_str());
            let given = if verb == "add-json" { args[3].as_str() } else { "" };
            assert_eq!(args[args.len() - 2..], ["-s", "user"]);
            let how = how(verb, name, given);
            let mut data = read(&file);
            let servers = data["mcpServers"].as_object_mut().unwrap();
            let done = match verb {
                "add-json" if servers.contains_key(name) => false, // it does not replace one
                "add-json" => servers.insert(name.to_string(), serde_json::from_str(given).unwrap()).is_none(),
                "remove" => servers.shift_remove(name).is_some(),
                _ => panic!("{args:?}"),
            };
            match how {
                Cli::Hangs => return Err(io::Error::new(io::ErrorKind::TimedOut, "claude 超过 120 秒没有结束")),
                Cli::Works if done => fs::write(&file, data.to_string()).unwrap(),
                _ => {}
            }
            let code = i32::from(!done || how == Cli::Fails);
            Ok(Ran { code: Some(code), stdout: format!("{verb} {name} {given}"), stderr: String::new() })
        }));
        let mut env = crate::tests::home_env(&world, &home);
        env.vars.insert("CLAUDE_CONFIG_DIR".to_string(), show(&folder));
        env.vars.insert("PATH".to_string(), show(&home.join("bin")));
        check(&env, &config, &|| read(&config)["mcpServers"].clone());
        assert_eq!(read(&config)["numStartups"], 7);
        fs::remove_dir_all(home).unwrap();
    }

    /// Another program's server, with a key in it.
    fn blender_mcp() -> Value {
        json!({"type": "stdio", "command": "uvx", "args": ["blender-mcp"], "env": {"RODIN_KEY": "sk-1234567890"}})
    }

    fn typed(name: &str) -> Value {
        json!({"type": "stdio", "command": SERVER_EXE, "args": ["serve", "--app", name]})
    }

    #[test]
    fn claude_saves_another_programs_entry_before_it_goes() {
        with_claude(json!({"blender": blender_mcp()}), |_, _, _| Cli::Works, |env, config, servers| {
            let notes = claude_install(env, &ours()).unwrap();
            assert_eq!(servers(), json!({"daz": typed("daz"), "blender": typed("blender")}));
            let saved = |n: &str| PathBuf::from(format!("{}.blender.bak-{}-ropeway{n}", show(config), env.today));
            assert_eq!(notes, [format!("替换了原来的 blender，原来那条存在 {}", show(&saved("")))]);
            let entry = |path: &Path| serde_json::from_str::<Value>(&fs::read_to_string(path).unwrap()).unwrap();
            assert_eq!(entry(&saved("")), json!({"mcpServers": {"blender": blender_mcp()}}));
            // ours is no loss: installing again saves nothing
            assert_eq!(claude_install(env, &ours()), Ok(vec![unchanged(config)]));
            assert_eq!(names_in(config.parent().unwrap()).len(), 2);
            // another one on the same day does not go over the first; the same one is saved once
            for (other, last) in [(json!({"command": "x"}), "-2"), (blender_mcp(), "")] {
                put(config, &json!({"numStartups": 7, "mcpServers": {"blender": other}}).to_string());
                let notes = claude_install(env, &ours()).unwrap();
                assert!(notes[0].ends_with(&show(&saved(last))), "{notes:?}");
                assert_eq!(entry(&saved(last)), json!({"mcpServers": {"blender": other}}));
            }
            assert_eq!(names_in(config.parent().unwrap()).len(), 3);
        });
    }

    #[test]
    fn claude_is_left_alone_with_an_entry_it_has() {
        // the CLI is not run for it: open sessions keep their servers
        let calls = Rc::new(RefCell::new(Vec::new()));
        let log = calls.clone();
        let cli = move |verb: &str, name: &str, _: &str| {
            log.borrow_mut().push(format!("{verb} {name}"));
            Cli::Works
        };
        // as Claude Code may lay it out, with a variable the user added
        let args = ["serve", "--app", "daz"];
        let daz = json!({"args": args, "env": {"K": "v"}, "command": SERVER_EXE, "type": "stdio"});
        let earlier = json!({"type": "stdio", "command": EARLIER, "args": ["serve", "--app", "blender"]});
        with_claude(json!({"daz": daz, "blender": earlier}), cli, |env, config, servers| {
            assert_eq!(claude_install(env, &ours()), Ok(vec![]));
            assert_eq!(calls.take(), ["remove blender", "add-json blender"]); // the one that says something else
            assert_eq!(servers(), json!({"daz": daz, "blender": typed("blender")}));
            assert_eq!(claude_install(env, &ours()), Ok(vec![unchanged(config)]));
            assert_eq!(calls.take(), Vec::<String>::new());
        });
    }

    #[test]
    fn claude_gets_the_old_entry_back_when_ours_does_not_take() {
        let args = ["serve", "--app", "blender"];
        let mine = json!({"type": "stdio", "command": EARLIER, "args": args, "env": {"K": "v"}});
        for old in [blender_mcp(), mine] {
            for fault in [Cli::Fails, Cli::Forgets, Cli::Hangs] {
                let ours_fails = move |_: &str, name: &str, given: &str| {
                    if name == "blender" && given.contains("server\\\\ropeway.exe") { fault } else { Cli::Works }
                };
                with_claude(json!({"other": {"command": "x"}, "blender": old}), ours_fails, |env, config, servers| {
                    let Err(why) = claude_install(env, &ours()) else { panic!() };
                    let text = why.text();
                    assert!(text.contains("原来的 blender 登记没有丢"), "{text}");
                    assert!(!text.contains("sk-1234567890"), "{text}");
                    assert_eq!(servers(), json!({"other": {"command": "x"}, "daz": typed("daz"), "blender": old}));
                    // what is ours is saved only when it does not come back
                    assert_eq!(names_in(config.parent().unwrap()).len(), if old == blender_mcp() { 2 } else { 1 });
                });
            }
        }
    }

    #[test]
    fn claude_says_where_an_entry_is_that_does_not_come_back() {
        let broken = |verb: &str, _: &str, _: &str| if verb == "remove" { Cli::Works } else { Cli::Fails };
        with_claude(json!({"blender": blender_mcp()}), broken, |env, config, servers| {
            let Err(why) = claude_install(env, &ours()) else { panic!() };
            let (text, saved) = (why.text(), format!("{}.blender.bak-{}-ropeway", show(config), env.today));
            assert_eq!(servers(), json!({}));
            assert!(text.contains(&format!("也没能放回去，它完整地存在 {saved}")), "{text}");
            assert!(!text.contains("sk-1234567890"), "{text}");
            assert!(fs::read_to_string(saved).unwrap().contains("sk-1234567890"));
        });
        // the CLI repeats what it was given: the user's own key in an entry of ours is not shown either
        let mine = json!({"command": EARLIER, "args": ["serve", "--app", "daz"], "env": {"K": "secret-key"}});
        with_claude(json!({"daz": mine}), broken, |env, _, _| {
            let text = claude_install(env, &ours()).unwrap_err().text();
            assert!(text.contains("\"K\":\"***\"") && !text.contains("secret-key"), "{text}");
        });
    }

    #[test]
    fn claude_uninstall_takes_each_of_ours_and_only_those() {
        with_claude(json!({"daz": typed("daz"), "blender": blender_mcp()}), |_, _, _| Cli::Works, |env, _, servers| {
            assert_eq!(claude_uninstall(env), Ok(vec!["daz".to_string()]));
            assert_eq!(servers(), json!({"blender": blender_mcp()}));
            assert_eq!(claude_uninstall(env), Ok(vec![]));
        });
        for fault in [Cli::Fails, Cli::Forgets, Cli::Hangs] {
            let daz_stays = move |_: &str, name: &str, _: &str| if name == "daz" { fault } else { Cli::Works };
            with_claude(json!({"daz": typed("daz"), "blender": typed("blender")}), daz_stays, |env, _, servers| {
                let Err(Partly { failed, done }) = claude_uninstall(env) else { panic!() };
                assert!(failed.len() == 1 && failed[0].starts_with("claude"), "{failed:?}");
                assert_eq!((done, servers()), (vec!["blender".to_string()], json!({"daz": typed("daz")})));
            });
        }
    }

    #[test]
    fn lines_split_as_python_does() {
        assert_eq!(split_lines("a\r\nb\rc\nd"), vec!["a\r\n", "b\r", "c\n", "d"]);
        assert_eq!(split_lines("a\u{2028}b\x0c"), vec!["a\u{2028}", "b\x0c"]);
        assert_eq!(split_lines(""), Vec::<&str>::new());
    }
}
