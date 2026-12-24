// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The parts `ferry`, `mcp` and `both` of `accept install`: the release installed over the last builds of the two
//! products it replaced, each put there by its own installer.

use super::clients::{dumps, load_json, read, write};
use super::{EXTENSION, Home, Run, VERSIONS, captured, fresh, names, registered, shown};
use crate::live::{py_eq, tail};
use crate::util;
use dazblender_mailbox::mailbox;
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread::JoinHandle;
use std::time::Duration;

/// What a path of theirs has in it, in small letters.
const OLD_NAMES: [&str; 6] = ["dazblenderbridge", "dazblendermcp", "dbmcp", "dbb_bridge", "dazblender_mcp", r"\ferry"];
/// A script of Ferry's that the user changed, in `both`.
const CHANGED: &str = "dbb_export.js";

pub fn run(run: &mut Run, part: &str) {
    let (ferry, mcp) = (part != "mcp", part != "ferry");
    let what = format!("over {}", match part {
        "ferry" => "Ferry 0.4.0",
        "mcp" => "DazBlenderMCP 0.2.0",
        _ => "both",
    });
    let h = Home::new(run.base.join(format!("迁移 {part}")));
    fresh::seed(&h);
    let old_scripts = h.content.join("Scripts").join("DazBlenderBridge");
    if ferry {
        ferry_installed(run, &h);
    }
    if mcp {
        mcp_installed(run, &h);
    }
    // the preferences the user set in the old extensions, as `ropeway` names them too
    let mut theirs = json!({"content_dir": "", "listen_for_daz": true, "listen_for_ai": true});
    let mut set = json!({});
    if ferry {
        theirs["content_dir"] = json!(util::slashes(&h.base));
        theirs["listen_for_daz"] = json!(false);
        set["dbb_bridge"] = json!({"content_dir": theirs["content_dir"], "listen_for_daz": false});
    }
    if mcp {
        theirs["listen_for_ai"] = json!(false);
        set["dazblender_mcp"] = json!({"listen_for_ai": false});
    }
    for v in VERSIONS {
        let seen = run.preferences(&h, v, &set);
        let ids: Vec<&String> = seen["addons"].as_object().into_iter().flatten().map(|(id, _)| id).collect();
        run.check(&format!("{what}: Blender {v} has the old extensions, their preferences set"),
            ids.len() == usize::from(ferry) + usize::from(mcp) && py_eq(&seen["addons"], &set), seen);
    }
    // what the last check looks for is there now
    let (old_dlls, seen) = (names(&h.plugins).unwrap_or_default(), left_behind(&h));
    let all = [(ferry, "dsp_DazBlenderBridge.dll"), (ferry, "\\Local\\Ferry\\install.json"),
        (ferry, "\\DazBlenderBridge\\Send to Blender.dsa"), (ferry, "\\dbb_bridge\\blender_manifest.toml"),
        (mcp, "dsp_DazBlenderMCP.dll"), (mcp, "\\.dazblendermcp\\server\\dbmcp.exe"),
        (mcp, "\\dazblender_mcp\\blender_manifest.toml"), (mcp, "\\config.toml")];
    let missed: Vec<&str> =
        all.iter().filter(|(there, end)| *there != seen.iter().any(|p| p.ends_with(end))).map(|(_, end)| *end).collect();
    run.check(&format!("{what}: the old plugins, records, scripts, extensions and registrations are there"),
        old_dlls.len() == usize::from(ferry) + usize::from(mcp) && missed.is_empty(), json!([old_dlls, missed]));

    let (code, out) = run.ropeway(&h, &["status"]);
    run.check(&format!("{what}: ropeway status reports the old version (exit 1)"),
        code == Some(1) && (!ferry || out.contains("✗ 旧版 Ferry 还没有清理完"))
            && (!mcp || out.contains("✗ 旧版 DazBlenderMCP 还没有清理完")), json!(tail(&out, 2500)));

    if part == "both" {
        // the user changed a script, and a Blender with the old version still runs somewhere
        let script = old_scripts.join(CHANGED);
        let text = read(&script).expect("a script of Ferry 0.4.0");
        write(&script, &(text + "// mine\n"));
        let listening = Listening::start(&h);
        let (code, out) = run.ropeway(&h, &["install", "--yes"]);
        drop(listening);
        run.check("over both: while a program of the old version listens, Ferry's own files stay and the result says why",
            code == Some(0) && out.contains("– 清理旧版 Ferry：跳过。Blender（进程 4711）还载入着旧版") && ferry_mailbox(&h).is_dir(),
            json!(tail(&out, 2500)));
        run.check("over both: a script the user changed is kept, and named", out.contains(&format!("{CHANGED}（装好后被改过，留着）")),
            json!(tail(&out, 2500)));
        presence(&presence_file(&h), mailbox::now() - 600.0);
        let (code, out) = run.ropeway(&h, &["install", "--yes", "--skip", "server,scripts,plugin,blender"]);
        run.check("over both: once it has ended, running the installer again removes them",
            code == Some(0) && out.contains("✓ 清理旧版 Ferry"), json!(tail(&out, 2500)));
    } else {
        if ferry {
            presence(&presence_file(&h), mailbox::now() - 600.0);
        }
        run.install(&h, &what);
    }
    run.installed(&h, &what);
    for v in VERSIONS {
        let seen = run.preferences(&h, v, &json!({}));
        run.check(&format!("{what}: Blender {v} has `{EXTENSION}` alone, with the preferences set in the old extensions"),
            py_eq(&seen["addons"], &json!({EXTENSION: theirs})), seen);
    }
    if mcp {
        // Cursor's and Claude Code's entries had an argument and a variable the user added (mcp_installed)
        let reg = registered(&h);
        let entries = ["claude", "cursor"].map(|client| {
            reg["daz"].as_array().into_iter().flatten().find(|r| r["client"] == client).cloned().unwrap_or(Value::Null)
        });
        let kept = entries.iter().all(|e| {
            py_eq(&e["env"], &json!({"MINE": "1"})) && py_eq(&e["args"], &json!(["serve", "--app", "daz", "--mine"]))
        });
        run.check(&format!("{what}: what the user added to the registrations goes with them"), kept, json!(entries));
    }
    let left = left_behind(&h);
    let expected: Vec<String> = if part == "both" { vec![shown(&old_scripts), shown(&old_scripts.join(CHANGED))] }
        else { Vec::new() };
    run.check(&format!("{what}: nothing of the old version is left{}",
        if part == "both" { " but the script the user changed" } else { "" }), left == expected, json!(left));
    run.healthy(&h, &what, &[]);
    run.uninstalled(&h, &what);
}

/// `<release>\install.cmd --yes` of Ferry 0.4.0 (install.py), kept in `h`.
fn ferry_installed(run: &mut Run, h: &Home) {
    let script = util::bridge().join("release").join("Ferry-0.4.0").join("install.cmd");
    let mut line = format!("\"{}\" --yes", shown(&script));
    for (option, folder) in [("--data", h.home.join("AppData").join("Local").join("Ferry")),
        ("--content-dir", h.content.clone()), ("--daz-plugins", h.plugins.clone())] {
        line += &format!(" {option} \"{}\"", shown(&folder));
    }
    let mut cmd = Command::new("cmd");
    std::os::windows::process::CommandExt::raw_arg(&mut cmd, format!("/d /s /c \"{line}\""));
    cmd.current_dir(&h.base);
    let (code, out) = captured(&mut cmd, &h.environ(&[("FERRY_NO_PAUSE", Some("1".into()))]), 900);
    run.output("Ferry 0.4.0 install.cmd", code, &out);
    run.check("Ferry 0.4.0's own installer puts it there", code == Some(0) && !out.contains('✗') && !out.contains('–'),
        json!(tail(&out, 2500)));
}

/// `dbmcp.exe install --yes` of DazBlenderMCP's last build, kept in `h`; then an argument and a variable of the user's
/// in two registrations.
fn mcp_installed(run: &mut Run, h: &Home) {
    let package = util::mcp().join("work").join("real-install").join("20261216-cd7af55");
    let mut cmd = Command::new(package.join("dbmcp.exe"));
    cmd.args(["install", "--yes", "--home"]).arg(&h.home).arg("--daz-plugins").arg(&h.plugins).current_dir(&h.base);
    let (code, out) = captured(&mut cmd, &h.environ(&[]), 900);
    run.output("DazBlenderMCP 0.2.0 dbmcp.exe install", code, &out);
    run.check("DazBlenderMCP 0.2.0's own installer puts it there", code == Some(0) && !out.contains('✗') && !out.contains('–'),
        json!(tail(&out, 2500)));
    edit_registrations(h, &mut |entry| {
        entry["env"] = json!({"MINE": "1"});
        entry["args"].as_array_mut().expect("args").push(json!("--mine"));
    });
}

/// Changes the `daz` entry in Claude Code's and Cursor's configuration.
fn edit_registrations(h: &Home, edit: &mut dyn FnMut(&mut Value)) {
    for path in [h.claude_json(), h.cursor_json()] {
        let mut config = load_json(&path).unwrap_or_else(|| panic!("no {}", path.display()));
        edit(&mut config["mcpServers"]["daz"]);
        write(&path, &dumps(&config, true));
    }
}

fn ferry_mailbox(h: &Home) -> PathBuf {
    h.temp.join("DazBlenderBridge").join("mailbox")
}

fn presence_file(h: &Home) -> PathBuf {
    ferry_mailbox(h).join("presence").join("blender-4711.json")
}

/// A Blender with Ferry 0.4.0 that said at `at` that it is there.
fn presence(file: &Path, at: f64) {
    write(file, &json!({"app": "blender", "pid": 4711, "updated": mailbox::utc(at)}).to_string());
}

/// That Blender as long as it runs: it says so every few seconds, and a record of 20 s ago counts as ended.
struct Listening {
    end: Arc<AtomicBool>,
    beats: Option<JoinHandle<()>>,
}

impl Listening {
    fn start(h: &Home) -> Listening {
        let end = Arc::new(AtomicBool::new(false));
        let (stop, file) = (end.clone(), presence_file(h));
        presence(&file, mailbox::now());
        let beats = std::thread::spawn(move || {
            while !stop.load(Ordering::Relaxed) {
                presence(&file, mailbox::now());
                std::thread::sleep(Duration::from_secs(2));
            }
        });
        Listening { end, beats: Some(beats) }
    }
}

impl Drop for Listening {
    fn drop(&mut self) {
        self.end.store(true, Ordering::Relaxed);
        let _ = self.beats.take().map(JoinHandle::join);
    }
}

/// What is left of the old products in `h`, besides backups: the paths named as theirs, and the clients'
/// configurations that name their server.
fn left_behind(h: &Home) -> Vec<String> {
    let theirs = |path: &str| {
        let path = path.to_lowercase().replace('/', r"\");
        OLD_NAMES.iter().any(|n| path.contains(n)) && !path.contains(".bak-")
    };
    let mut left = Vec::new();
    for root in [&h.home, &h.content, &h.plugins, &h.blender, &h.claude, &h.codex, &h.dsh] {
        let (files, folders) = util::walk(root).unwrap_or_default();
        let named = files.iter().chain(&folders).filter(|rel| theirs(&format!(r"\{rel}")));
        left.extend(named.map(|rel| shown(&root.join(rel.trim_end_matches('/').replace('/', r"\")))));
    }
    let configs = [h.claude_json(), h.codex_toml(), h.cursor_json(), h.desktop_json(), h.dsh_patch("desktop"),
        h.dsh_patch("web")];
    let old_server = |p: &Path| read(p).is_some_and(|t| t.to_lowercase().contains("dbmcp") || t.contains("dazblendermcp"));
    left.extend(configs.iter().filter(|p| old_server(p)).map(|p| shown(p)));
    left.sort();
    left
}
