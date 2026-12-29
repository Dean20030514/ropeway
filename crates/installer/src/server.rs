// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The server's files: this program copied to `%USERPROFILE%\.ropeway\server`, where the AI clients start it.

use crate::env::{Env, aside, read_json, remove_program_folder, same_bytes, show};
use crate::report::{At, Step, refused, skipped};
use crate::{EXE, NAME_EXE, mailbox};
use serde_json::Value;
use std::fs;
use std::path::Path;
use std::time::Duration;

/// Copies this program into the server folder. One that an AI client is still running cannot be replaced or deleted,
/// only renamed: it is moved aside and removed by a later install. Whatever else is in the folder goes.
pub fn install(env: &Env) -> Step<Vec<String>> {
    let (folder, dst) = (env.server_dir(), env.installed_exe());
    fs::create_dir_all(&folder).at(&folder)?;
    let mut notes = vec![show(&dst)];
    if !same_bytes(&dst, &env.exe) {
        if dst.exists() && fs::remove_file(&dst).is_err() {
            let moved = aside(&folder, "ropeway-old");
            fs::rename(&dst, &moved).at(&dst)?;
            notes.push(format!(
                "旧的 {EXE} 还有 AI 客户端在用，改名为 {}；重开客户端后再安装时删掉",
                moved.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
            ));
        }
        fs::copy(&env.exe, &dst).at(&dst)?;
    }
    for item in fs::read_dir(&folder).at(&folder)?.filter_map(Result::ok) {
        let path = item.path();
        if path == dst {
            continue;
        }
        let gone = if path.is_dir() { fs::remove_dir_all(&path) } else { fs::remove_file(&path) };
        if !item.file_name().to_string_lossy().starts_with("ropeway-old-") {
            gone.at(&path)?;
        }
    }
    if !same_bytes(&dst, &env.exe) {
        return refused(format!("服务器没有复制到 {}", show(&dst)));
    }
    Ok(notes)
}

/// The version an installed server says it is (`ropeway --version`), or what went wrong running it.
pub fn version(env: &Env, exe: &Path) -> Result<String, String> {
    match env.world.run(exe, &["--version".to_string()], &[], Duration::from_secs(60)) {
        Ok(r) if r.code == Some(0) => match r.stdout.trim().strip_prefix(NAME_EXE).map(str::trim) {
            Some(v) if !v.is_empty() => Ok(v.to_string()),
            _ => Err(r.tail(300)),
        },
        Ok(r) => Err(r.tail(300)),
        Err(e) => Err(e.to_string()),
    }
}

/// The programs listening on the mailbox `root`, of any version: ("DAZ Studio", process id) of each presence updated in
/// the last 20 s.
fn listeners(root: &Path) -> Vec<(&'static str, i64)> {
    let files = fs::read_dir(root.join("presence")).into_iter().flatten().filter_map(Result::ok);
    let mut found: Vec<(&str, i64)> = files
        .filter_map(|e| {
            let name = e.file_name().into_string().ok()?;
            let (app, pid) = name.strip_suffix(".json")?.split_once('-')?;
            let (_, label) = mailbox::APPS.iter().find(|(a, _)| *a == app)?;
            let updated = read_json(&e.path()).get("updated").and_then(Value::as_str).and_then(mailbox::parse_utc)?;
            (mailbox::now() - updated <= mailbox::STALE_S).then_some((*label, pid.parse().ok()?))
        })
        .collect();
    found.sort();
    found
}

/// "DAZ Studio（进程 12）、Blender（进程 34）".
fn said(listeners: &[(&str, i64)]) -> String {
    listeners.iter().map(|(app, pid)| format!("{app}（进程 {pid}）")).collect::<Vec<_>>().join("、")
}

/// Removes everything under `%USERPROFILE%\.ropeway`, the mailbox too, once nothing listens on it.
pub fn remove_data(env: &Env) -> Step<Vec<String>> {
    let data = env.data();
    let live = listeners(&data.join("mailbox"));
    if !live.is_empty() {
        return skipped(format!("{}还在用 {}：关掉后再运行一次", said(&live), show(&data)));
    }
    let mut notes = vec![show(&data)];
    notes.extend(remove_program_folder(&data, &env.temp())?);
    Ok(notes)
}
