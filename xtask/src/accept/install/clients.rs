// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What the AI clients' configurations hold before the installer runs in `accept install`, and how they are read after
//! it: JSON, Codex's TOML and dsh's YAML patch rows.

use crate::live::truthy;
use crate::util;
use installer::toml;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::Path;
use std::time::Duration;

// The old registrations the installer replaces and what it keeps, the same as mcp/rust/tests/installer.rs
pub const CODEX: &str = r#"model = "gpt-6"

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

pub const CODEX_WITHOUT_DAZ: &str = r#"model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\Tools\node_repl.exe'
args = []

# the old Daz bridge
"#;

pub const DSH: &str = r"# Cordis patch rows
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

pub const DSH_WITHOUT_DAZ: &str = "# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

";

/// Claude desktop's configuration: other settings and servers the installer keeps.
pub fn desktop() -> Value {
    json!({"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}},
        "preferences": {"menuBarEnabled": false, "名字": "张三"}})
}

/// Claude desktop (plan item 28): its other settings and servers, and an old `daz`.
pub fn desktop_old() -> Value {
    let mut d = desktop();
    d["mcpServers"]["daz"] = json!({"command": "npx", "args": ["daz-mcp-server"]});
    d
}

pub fn old() -> Value {
    json!({"type": "stdio", "command": "npx", "args": ["-y", "daz-mcp-server@0.10.0"]})
}

pub fn other() -> Value {
    json!({"type": "stdio", "command": r"C:\nonexistent\other-server.exe", "args": []})
}

pub fn cursor() -> Value {
    json!({"mcpServers": {"daz": {"command": "npx", "args": ["daz-mcp-server"]}, "other": {"command": "other.exe"}}})
}

/// Python's json.dumps(value, indent=2): `ascii` escapes what is not ASCII (its default), else it is kept.
pub fn dumps(value: &Value, ascii: bool) -> String {
    if ascii { util::ascii_json(value) } else { serde_json::to_string_pretty(value).expect("JSON serializes") }
}

/// The file as text, None when it is not there.
pub fn read(path: &Path) -> Option<String> {
    match fs::read(path) {
        Ok(bytes) => Some(String::from_utf8(bytes).unwrap_or_else(|e| panic!("{}: {e}", path.display()))),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(e) => panic!("{}: {e}", path.display()),
    }
}

pub fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).expect("the folder");
    fs::write(path, text).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

/// A JSON file, None when it is not there; one that does not parse is read again (a running Claude Code may be
/// rewriting it).
pub fn load_json(path: &Path) -> Option<Value> {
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
pub fn or_empty(v: Value) -> Value {
    if truthy(&v) { v } else { json!({}) }
}

/// The tables of a TOML text, as JSON.
pub fn toml_json(text: &str) -> Value {
    toml::to_json(&toml::Toml::Table(toml::parse(text).unwrap_or_else(|e| panic!("TOML: {e}\n{text}"))))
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
pub fn dsh_servers(text: &str) -> Value {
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dsh_rows_are_read_as_python_read_them() {
        let text = "- insert:\n    - id: mcp-daz\n      config:\n        serverName: daz\n        command: 'C:\\x y\\ropeway.exe'\n\
            \x20       args: [ 'serve', '--app', 'daz' ]\n    - id: mcp-blender\n      config:\n        serverName: \"blender\"\n\
            \x20       args: [serve, \"--app\", 'it''s']\n";
        assert_eq!(dsh_servers(text), json!({"daz": {"command": "C:\\x y\\ropeway.exe", "args": ["serve", "--app", "daz"]},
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
    }
}
