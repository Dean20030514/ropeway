// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The AI clients: which of them are here, and the `daz` and `blender` servers in their configurations. Every edit
//! keeps the rest of the file as it is, is checked before it is written, and backs the file up first.

use crate::EXE;
use crate::env::{Env, show};
use crate::report::{Refused, Step, refused};
use crate::text::{plain, pretty};
use crate::toml::{self, Table, Toml};
use crate::world::Ran;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

/// The registered server names, one per app (`--app`).
pub const NAMES: [&str; 2] = ["daz", "blender"];
/// The programs of ours before this one: DazBlenderMCP's server and, until its 0.2.0, the Python one.
const OLD_EXE: &str = "dbmcp.exe";
const OLD_SERVER_SCRIPT: &str = "dbmcp_server.py";
/// The server answers a call within about 50 s; longer ones become jobs (SERVER.md S17).
const TOOL_TIMEOUT_S: i128 = 120;
/// The lines around what the installer writes into a configuration that is no JSON.
pub const BEGIN: &str = "# >>> Ropeway: written by its installer, removed by its uninstaller";
pub const END: &str = "# <<< Ropeway";
/// DazBlenderMCP's.
pub const OLD_BEGIN: &str = "# >>> DazBlenderMCP: written by its installer, removed by uninstall.cmd";
pub const OLD_END: &str = "# <<< DazBlenderMCP";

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
        let b = PathBuf::from(format!("{}.bak-{}-ropeway", show(path), env.today));
        if !b.exists() {
            // keep the day's first backup: it holds the state before any change
            fs::copy(path, &b)?;
        }
        backup = Some(b);
    }
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = PathBuf::from(format!("{}.ropeway-tmp", show(path)));
    let mut bytes = if bom { b"\xef\xbb\xbf".to_vec() } else { Vec::new() };
    bytes.extend_from_slice(new.as_bytes());
    fs::write(&tmp, bytes)?;
    fs::rename(&tmp, path)?;
    Ok(backup)
}

fn newline_of(text: &str) -> &'static str {
    if text.contains("\r\n") { "\r\n" } else { "\n" }
}

/// (`text` without the installer's marked block, DazBlenderMCP's too, and the blank line append_block() put before it,
/// the lines inside that block: "" when there is none).
pub fn split_block(text: &str) -> Step<(String, String)> {
    let (mut out, mut block, mut inside) = (Vec::<&str>::new(), String::new(), None);
    for line in split_lines(text) {
        let end = [(BEGIN, END), (OLD_BEGIN, OLD_END)].into_iter().find(|(begin, _)| bare(line) == *begin);
        if let Some((_, end)) = end {
            inside = Some(end);
            if out.last().is_some_and(|l| l.trim().is_empty()) {
                out.pop();
            }
        } else if let Some(end) = inside {
            if bare(line) == end {
                inside = None;
            } else {
                block.push_str(line);
            }
        } else {
            out.push(line);
        }
    }
    if inside.is_some() {
        return refused("安装程序的标记行（# >>> 和 # <<<）不成对（有人改过这一段），没有改动，请手动检查");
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

fn runs(server: &Value, exe: &str) -> bool {
    let command = command_of(server);
    server.is_object() && command.rsplit(['\\', '/']).next().unwrap_or_default().eq_ignore_ascii_case(exe)
}

/// A registration of DazBlenderMCP's server: dbmcp.exe, or the Python one before it.
pub fn is_old(server: &Value) -> bool {
    runs(server, OLD_EXE) || server.is_object() && args_of(server).iter().any(|a| a.ends_with(OLD_SERVER_SCRIPT))
}

/// A registration of this project's server, an old one too.
pub fn is_ours(server: &Value) -> bool {
    runs(server, EXE) || is_old(server)
}

/// The arguments of one of our registrations that the user added: all but `serve`, `--app <app>` and what started the
/// Python server.
pub fn added_args(server: &Value) -> Vec<String> {
    let args = args_of(server);
    let script = args.iter().position(|a| a.ends_with(OLD_SERVER_SCRIPT)).map_or(0, |i| i + 1);
    let mut added = Vec::new();
    let mut rest = args[script..].iter().peekable();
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

/// `text` without the installer's block and without the tables of mcp_servers.<one of `names`>, line by line (a line
/// inside a multi-line string can fool it: codex_text() checks the result).
pub fn toml_cut(text: &str, names: &[String]) -> Step<String> {
    let rest = split_block(text)?.0;
    let mut out = String::new();
    let mut skip = false;
    for line in split_lines(&rest) {
        if let Some(key) = toml_header(bare(line)) {
            let path = toml_path(&key);
            skip = path.len() >= 2 && path[0] == "mcp_servers" && names.contains(&path[1]);
        }
        if !skip {
            out.push_str(line);
        }
    }
    Ok(out)
}

/// `text` (None: no file yet) with the given entries as the installer's block. Every other table named like an entry
/// is removed (replaced); with no entries the block goes and what else belongs to its entries (uninstall). The result
/// must parse to exactly the old settings with those entries changed, or nothing is written.
pub fn codex_text(text: Option<&str>, entries: &Entries) -> Step<String> {
    codex_text_with(text, entries, toml_cut)
}

fn codex_text_with(text: Option<&str>, entries: &Entries, cut: fn(&str, &[String]) -> Step<String>) -> Step<String> {
    let text = text.unwrap_or("");
    let unreadable = |e| Refused(format!("config.toml 解析不了（{e}），没有改动"));
    let old = toml::parse(text).map_err(unreadable)?;
    let mut servers = match old.get("mcp_servers") {
        Some(Toml::Table(t)) => t.clone(),
        _ => Table::new(),
    };
    let entries = carry_over(entries, &servers_of(&old), &[]);
    let gone: Vec<String> = if entries.is_empty() {
        let block = toml::parse(&split_block(text)?.1).map_err(unreadable)?;
        let mut in_block: Vec<String> = servers_of(&block).keys().cloned().collect();
        // and ours outside it, for one, when Codex wrote the file anew without its comments
        in_block.extend(
            servers_of(&old).into_iter().filter(|(n, s)| NAMES.contains(&n.as_str()) && is_ours(s)).map(|(n, _)| n),
        );
        in_block
    } else {
        NAMES.iter().map(|n| n.to_string()).collect()
    };
    let mut lines = Vec::new();
    for (name, e) in &entries {
        let table = codex_table(e, servers.get(name));
        toml_lines(&format!("mcp_servers.{name}"), &table, &mut lines);
        servers.insert(name.clone(), Toml::Table(table));
    }
    let rest = cut(text, &gone)?;
    let new = if entries.is_empty() { rest } else { append_block(&rest, &lines) };
    servers.retain(|name, _| !gone.contains(name) || entries.iter().any(|(n, _)| n == name));
    let mut parsed = toml::parse(&new).map_err(|e| Refused(format!("改完的 config.toml 解析不了（{e}），没有改动")))?;
    let mut expected = old;
    if matches!(expected.get("mcp_servers"), None | Some(Toml::Table(_))) {
        expected.insert("mcp_servers".to_string(), Toml::Table(servers));
    }
    for config in [&mut parsed, &mut expected] {
        config.retain(|key, value| key != "mcp_servers" || *value != Toml::Table(Table::new()));
    }
    if parsed != expected {
        return refused(
            "config.toml 的写法超出了安装程序能安全修改的范围（例如用点号键写了 mcp_servers），没有改动；请手动登记",
        );
    }
    Ok(new)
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
/// LocalCache\Roaming\Claude (where it kept it before), and %APPDATA%\Claude (the setup program's, as Anthropic
/// documents it).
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

/// (the configuration the desktop app reads, the other ones there are): of the folders' files the one changed last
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

/// The install record's key for when `install` last changed the desktop app's registrations, in Unix seconds. The file's
/// own time does not tell: the app rewrites it for its preferences, also seconds after it starts.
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
        for (name, e) in carry_over(entries, servers, &JSON_KEYS) {
            servers.insert(name, json_entry(&e, typed));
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

/// The settings the installer writes for dsh; the others in an entry of ours are the user's.
const DSH_KEYS: [&str; 6] = ["serverName", "transport", "command", "args", "toolLoading", "toolCallTimeoutMs"];

/// The lines of the other settings (env, ...) in our entry `name` of `text`, indented as the installer writes them;
/// none when the entry is another program's.
fn dsh_added(text: &str, name: &str) -> Vec<String> {
    if !dsh_servers(text).get(name).is_some_and(is_ours) {
        return Vec::new();
    }
    let lines: Vec<&str> = split_lines(text).into_iter().map(no_end).collect();
    let Some(at) = lines.iter().position(|l| yaml_server(l).as_deref() == Some(name)) else { return Vec::new() };
    let indent = |l: &str| l.len() - l.trim_start().len();
    let own = indent(lines[at]);
    let inside = |l: &&&str| indent(l) >= own && !l.trim().is_empty();
    let before = lines[..at].iter().rev().take_while(inside).count();
    let after = lines[at..].iter().take_while(inside).count();
    let (mut added, mut keep) = (Vec::new(), false);
    for line in &lines[at - before..at + after] {
        if indent(line) == own {
            let key = line.trim_start().split(':').next().unwrap_or_default();
            keep = !key.starts_with('#') && !DSH_KEYS.contains(&key);
        }
        if keep {
            added.push(format!("        {}", &line[own..]));
        }
    }
    added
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
        let entries = carry_over(entries, &dsh_servers(text.unwrap_or("")), &[]);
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
        for (name, e) in &entries {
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
            block.extend(dsh_added(text.unwrap_or(""), name));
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
            Client::Codex => return toml::parse(text).map(|t| servers_of(&t)).unwrap_or_default(),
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
    pub fn install(self, env: &Env, entries: &Entries, record: &mut Map<String, Value>) -> Step<Vec<String>> {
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
            if self == Client::Desktop && self.read_servers(&new) != before {
                let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).unwrap_or_default();
                record.insert(DESKTOP_REGISTERED.to_string(), json!(now.as_secs()));
            }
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
                "提醒：ropeway.exe 的路径带空格，且没有 8.3 短路径；Cursor 若报找不到命令，请手动登记一个不带空格的路径"
                    .to_string(),
            );
        }
        if self == Client::Desktop && env.world.desktop_started().is_some() {
            notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会用上"));
        }
        Ok(notes)
    }

    pub fn uninstall(self, env: &Env) -> Step<Vec<String>> {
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
        if self == Client::Desktop && !notes.is_empty() && env.world.desktop_started().is_some() {
            notes.push(format!("Claude 桌面版开着：{DESKTOP_RESTART}后才会去掉"));
        }
        Ok(notes)
    }

    /// [(configuration file, {name: its entry})], plus notes for the self-check.
    pub fn registered(self, env: &Env) -> Step<(Registered, Vec<String>)> {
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
            let changed = env.read_record().get(DESKTOP_REGISTERED).and_then(Value::as_u64);
            if let (Some(started), Some(changed)) = (env.world.desktop_started(), changed)
                && SystemTime::UNIX_EPOCH + Duration::from_secs(changed) > started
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

fn claude_install(env: &Env, entries: &Entries) -> Step<Vec<String>> {
    let exe = claude_guard(env)?;
    let mut notes = Vec::new();
    let before = claude_servers(&claude_read(env)?);
    let entries = &carry_over(entries, &before, &JSON_KEYS);
    for (name, e) in entries {
        if let Some(old) = before.get(name) {
            claude_run(env, &exe, &["mcp", "remove", name, "-s", "user"])?;
            if !is_ours(old) {
                notes.push(format!("替换了原来的 {name}"));
            }
        }
        let spec = json_entry(e, true).to_string();
        let r = claude_run(env, &exe, &["mcp", "add-json", name, &spec, "-s", "user"])?;
        if r.code != Some(0) {
            return refused(format!("claude mcp add-json {name} 失败：{}", r.tail(600)));
        }
    }
    let data = claude_read(env)?;
    let after = claude_servers(&data);
    for (name, e) in entries {
        let got = after.get(name).cloned().unwrap_or(json!({}));
        if got.get("command").and_then(Value::as_str) != Some(e.command.as_str()) || args_of(&got) != e.args {
            return refused(format!("登记后 {} 里的 {name} 和预期不符：{}", show(&claude_config(env)), got));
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
            let r = claude_run(env, &exe, &["mcp", "remove", name, "-s", "user"])?;
            if r.code != Some(0) {
                return refused(format!("claude mcp remove {name} 失败：{}", r.tail(600)));
            }
            notes.push(name.to_string());
        }
    }
    let left = claude_servers(&claude_read(env)?);
    if NAMES.iter().any(|n| left.get(*n).is_some_and(is_ours)) {
        return refused("移除后 Claude Code 里还有 Ropeway 的登记");
    }
    Ok(notes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tests::{Fake, temp};

    const PY: &str = r"C:\Program Files\Py 3\python.exe";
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
            ("unpaired marker", format!("{BEGIN}\n[mcp_servers.daz]\ncommand = \"x\"\n")),
            ("unpaired old marker", format!("{OLD_BEGIN}\n[mcp_servers.daz]\ncommand = \"x\"\n{END}\n")),
        ] {
            assert!(matches!(codex_text(Some(&text), &ours()), Err(Refused(_))), "{label}");
        }
    }

    #[test]
    fn codex_a_cut_that_still_parses_but_loses_settings_is_refused() {
        // what a line inside a multi-line string could do to the line-based cut: drop a table that is not ours
        let result = codex_text_with(Some(CODEX), &ours(), |_, _| Ok("model = \"gpt-6\"\n".to_string()));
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
            let notes = Client::Desktop.install(env, &ours(), &mut record).unwrap();
            assert!(notes.last().unwrap().starts_with("Claude 桌面版开着"), "{notes:?}");
            env.write_record(&record).unwrap();
            // the same registrations again: the app has them, whenever it started
            let mut again = Map::new();
            Client::Desktop.install(env, &ours(), &mut again).unwrap();
            assert!(again.is_empty(), "{again:?}");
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
    fn our_registrations_old_and_new() {
        let new = json!({"command": SERVER_EXE, "args": ["serve", "--app", "daz"]});
        assert!(is_ours(&new) && !is_old(&new));
        assert!(is_ours(&json!({"command": r"C:\USERS\ZHANG~1\ROPEWA~1\server\ROPEWAY.EXE"})));
        for old in [
            json!({"command": r"C:\Users\x\.dazblendermcp\server\dbmcp.exe", "args": ["serve", "--app", "daz"]}),
            json!({"command": r"C:\USERS\ZHANG~1\DAZBLE~1\server\DBMCP.EXE"}),
            json!({"command": PY, "args": ["-I", r"C:\x\server\dbmcp_server.py", "--app", "daz"]}),
        ] {
            assert!(is_ours(&old) && is_old(&old), "{old}");
        }
        assert!(!is_ours(&json!({"command": "uvx", "args": ["daz-mcp-server"]})));
        assert!(!is_ours(&json!("ropeway.exe")) && !is_ours(&json!("dbmcp.exe")));
    }

    #[test]
    fn arguments_the_user_added() {
        let added = |args: Value| added_args(&json!({"command": "ropeway.exe", "args": args}));
        assert_eq!(added(json!(["serve", "--app", "daz"])), Vec::<String>::new());
        assert_eq!(added(json!(["--app=daz"])), Vec::<String>::new());
        assert_eq!(added(json!(["serve", "--app", "daz", "--mailbox", "D:\\m"])), ["--mailbox", "D:\\m"]);
        assert_eq!(
            added(json!(["-I", "C:\\x\\dbmcp_server.py", "--app", "daz", "--mailbox", "m"])),
            ["--mailbox", "m"]
        );
    }

    const OLD_SERVER: &str = r"C:\Users\张 三\.dazblendermcp\server\dbmcp.exe";

    /// What DazBlenderMCP 0.2.0 wrote into a configuration with markers, `lines` its own.
    fn old_block(lines: &str) -> String {
        format!("{OLD_BEGIN}\n{lines}{OLD_END}\n")
    }

    #[test]
    fn codex_takes_an_old_entry_over_with_what_the_user_added() {
        let old = format!(
            "model = \"gpt-6\"\n\n{}\n[mcp_servers.daz.tools.run_daz_script]\napproval_mode = \"approve\"\n",
            old_block(&format!(
                "[mcp_servers.daz]\ncommand = {0}\nargs = [\"serve\", \"--app\", \"daz\", \"--mailbox\", \"D:\\\\m\"]\n\
                 startup_timeout_sec = 30\ntool_timeout_sec = 120\nenabled_tools = [\"a\", \"b\"]\n\
                 env = {{ \"DBMCP_X\" = \"1\" }}\n\
                 [mcp_servers.blender]\ncommand = {0}\nargs = [\"serve\", \"--app\", \"blender\"]\n",
                toml_str(OLD_SERVER)
            ))
        );
        let new = codex_text(Some(&old), &ours()).unwrap();
        assert!(new.contains(BEGIN) && !new.contains(OLD_BEGIN), "{new}");
        let data = table(&new);
        let server = |name: &str| toml::to_json(get(&data, &["mcp_servers", name]));
        assert_eq!(
            server("daz"),
            json!({
                "command": SERVER_EXE, "args": ["serve", "--app", "daz", "--mailbox", "D:\\m"],
                "startup_timeout_sec": 30, "tool_timeout_sec": 120, "enabled_tools": ["a", "b"],
                "env": {"DBMCP_X": "1"}, "tools": {"run_daz_script": {"approval_mode": "approve"}},
            })
        );
        assert_eq!(server("blender")["args"], json!(["serve", "--app", "blender"]));
        assert_eq!(codex_text(Some(&new), &ours()).unwrap(), new); // again: the same
        // the empty line Codex put before its own table is all that stays
        assert_eq!(codex_text(Some(&new), &none()).unwrap(), "model = \"gpt-6\"\n\n");
        // without the comments our servers are still known by their program
        let bare: String = new.lines().filter(|l| !l.starts_with('#')).map(|l| format!("{l}\n")).collect();
        assert_eq!(table(&codex_text(Some(&bare), &none()).unwrap()), table("model = \"gpt-6\"\n"));
        // a setting Codex put outside the block goes with its server
        let outside = format!("{new}\n[mcp_servers.daz.tools.x]\napproval_mode = \"approve\"\n");
        assert_eq!(table(&codex_text(Some(&outside), &none()).unwrap()), table("model = \"gpt-6\"\n"));
    }

    #[test]
    fn json_clients_take_an_old_entry_over_with_what_the_user_added() {
        let old = json!({"mcpServers": {
            "blender": {"type": "stdio", "command": OLD_SERVER, "args": ["serve", "--app", "blender", "--mailbox", "m"],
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
    fn dsh_takes_an_old_entry_over_with_what_the_user_added() {
        let item = |name: &str, more: &str| {
            format!(
                "- insert:\n    - id: mcp-{name}\n      name: '@deepseek-ai/dsh-mcp-client'\n      config:\n        \
                 serverName: {name}\n        transport: stdio\n        command: '{OLD_SERVER}'\n        args: ['serve', \
                 '--app', '{name}']\n        toolLoading: on-demand\n        toolCallTimeoutMs: 120000\n{more}"
            )
        };
        let env = "        env:\n          DBMCP_X: '1'\n          Y: 'two words'\n";
        let old = format!("{DSH_WITHOUT_DAZ}\n{}", old_block(&(item("daz", env) + &item("blender", ""))));
        let new = dsh_text(Some(&old), &ours()).unwrap();
        assert!(new.contains(BEGIN) && !new.contains(OLD_BEGIN), "{new}");
        assert_eq!(new.matches(env).count(), 1, "{new}");
        assert!(new.find(env).unwrap() < new.find("serverName: blender").unwrap());
        assert!(dsh_servers(&new).iter().filter(|(n, _)| NAMES.contains(&n.as_str())).all(|(_, s)| !is_old(s)));
        assert_eq!(dsh_text(Some(&new), &ours()).unwrap(), new);
        assert_eq!(dsh_text(Some(&new), &none()).unwrap(), DSH_WITHOUT_DAZ);
        assert_eq!(dsh_text(Some(&old), &none()).unwrap(), DSH_WITHOUT_DAZ); // the uninstaller knows the old block too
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
            Entry {
                command: "C:\\it's\\py.exe".into(),
                args: vec!["C:\\张 三\\o'k\\x.exe".into()],
                ..Entry::default()
            },
        )];
        let servers = dsh_servers(&dsh_text(Some(""), &odd).unwrap());
        assert_eq!(servers["daz"], json!({"command": "C:\\it's\\py.exe", "args": ["C:\\张 三\\o'k\\x.exe"]}));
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
}
