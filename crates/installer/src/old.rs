// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The two products this one replaced, Ferry (to 0.4.0) and DazBlenderMCP (to 0.2.0): what is left of them, and
//! removing their own files once every part has moved over. The parts move with the step of the same name: the
//! registrations in clients.rs, the scripts and the plugins in daz.rs, the extensions in blender.rs.

use crate::blender::{self, OLD_EXTENSIONS};
use crate::clients::{self, CLIENTS};
use crate::daz::{self, OLD_DLLS, Scripts};
use crate::env::{Env, read_json, remove_program_folder, show};
use crate::mailbox;
use crate::report::{At, Step, skipped};
use serde_json::{Map, Value};
use std::fs;
use std::path::{Path, PathBuf};

/// Environment variables of theirs that still work, and their names now.
pub const RENAMED: [(&str, &str); 4] = [
    ("DBB_MAILBOX", "ROPEWAY_MAILBOX"),
    ("DBMCP_MAILBOX", "ROPEWAY_MAILBOX"),
    ("DBB_SCRIPTS", "ROPEWAY_SCRIPTS"),
    ("DBMCP_LISTEN", "ROPEWAY_LISTEN"),
];

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Product {
    Ferry,
    Mcp,
}
pub const PRODUCTS: [Product; 2] = [Product::Ferry, Product::Mcp];

impl Product {
    pub fn name(self) -> &'static str {
        match self {
            Product::Ferry => "Ferry",
            Product::Mcp => "DazBlenderMCP",
        }
    }

    /// Where it kept its record (and DazBlenderMCP its server).
    pub fn folder(self, env: &Env) -> PathBuf {
        match self {
            Product::Ferry => env.local().join("Ferry"),
            Product::Mcp => env.home.join(".dazblendermcp"),
        }
    }

    /// Its default mailbox. One that DBB_MAILBOX or DBMCP_MAILBOX names is ours too, and stays.
    pub fn mailbox(self, env: &Env) -> PathBuf {
        match self {
            Product::Ferry => env.temp().join("DazBlenderBridge").join("mailbox"),
            Product::Mcp => self.folder(env).join("mailbox"),
        }
    }
}

pub fn ferry_record(env: &Env) -> Map<String, Value> {
    read_json(&Product::Ferry.folder(env).join("install.json"))
}

pub fn mcp_record(env: &Env) -> Map<String, Value> {
    read_json(&Product::Mcp.folder(env).join("install.json"))
}

/// The programs listening on the mailbox `root`, of any version: ("DAZ Studio", process id) of each presence updated in
/// the last 20 s.
pub fn listeners(root: &Path) -> Vec<(&'static str, i64)> {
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
pub fn said(listeners: &[(&str, i64)]) -> String {
    listeners.iter().map(|(app, pid)| format!("{app}（进程 {pid}）")).collect::<Vec<_>>().join("、")
}

/// What is left of `product` besides its own files, as the disk shows it: each a phrase for the user.
pub fn parts(env: &Env, product: Product) -> Vec<String> {
    let (mut found, plugins) = (Vec::new(), daz::plugins(env).ok());
    let index = PRODUCTS.iter().position(|p| *p == product).unwrap_or_default();
    if let Some(dll) = plugins.map(|p| p.join(OLD_DLLS[index])).filter(|p| p.is_file()) {
        found.push(format!("DAZ 插件 {}", show(&dll)));
    }
    if product == Product::Ferry {
        for s in Scripts::all(&ferry_record(env)).unwrap_or_default() {
            let (missing, changed) = s.compare();
            if missing.len() + changed.len() < s.files.len() {
                found.push(format!("DAZ 脚本 {}", s.folder)); // files the user changed stay theirs
            }
        }
    }
    let id = OLD_EXTENSIONS[index].0;
    for version in blender::with_extension(env, id) {
        found.push(format!("{} 的扩展 {}", blender::label(version), product.name()));
    }
    if product == Product::Mcp {
        for client in CLIENTS {
            let registered = client.registered(env).map(|(files, _)| files).unwrap_or_default();
            if registered
                .iter()
                .any(|(_, servers)| clients::NAMES.iter().any(|name| servers.get(*name).is_some_and(clients::is_old)))
            {
                found.push(format!("{} 里的登记", client.label()));
            }
        }
    }
    found
}

/// Its own files that are there: its folder and its mailbox.
pub fn files(env: &Env, product: Product) -> Vec<PathBuf> {
    let folder = product.folder(env);
    let mailbox = product.mailbox(env);
    let own = !mailbox.starts_with(&folder);
    [Some(folder), own.then_some(mailbox)].into_iter().flatten().filter(|p| p.is_dir()).collect()
}

/// Removes `product`'s own files, when no part of it is left and none of its programs listens on its mailbox any more.
pub fn clean(env: &Env, product: Product) -> Step<Vec<String>> {
    let files = files(env, product);
    let left = parts(env, product);
    if !left.is_empty() {
        let files: Vec<String> = files.iter().map(|p| show(p)).collect();
        return skipped(format!("{} 还没有都换掉，{} 先留着；处理后再运行一次", left.join("、"), files.join("、")));
    }
    let live = listeners(&product.mailbox(env));
    if !live.is_empty() {
        return skipped(format!("{}还载入着旧版：关掉后再运行一次", said(&live)));
    }
    let mut notes = Vec::new();
    for path in files {
        notes.push(format!("删除 {}", show(&path)));
        if path == product.mailbox(env) {
            fs::remove_dir_all(&path).at(&path)?;
            let _ = path.parent().map(fs::remove_dir); // Ferry's temporary folder, unless packages are still in it
        } else {
            notes.extend(remove_program_folder(&path, &env.temp())?);
        }
    }
    Ok(notes)
}
