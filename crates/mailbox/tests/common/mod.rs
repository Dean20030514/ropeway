// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What the mailbox's integration tests share. They use the crate as its users do, through its public functions.
#![allow(dead_code)] // each test program uses its part

use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime};

/// A new mailbox folder under the temp dir, removed when dropped (also on a failure). Its name has a space and Chinese
/// characters: users have such folders.
pub struct Root(PathBuf);

impl Root {
    pub fn new() -> Root {
        let path = std::env::temp_dir().join(format!("ropeway-信箱 {}", dazblender_mailbox::mailbox::random_hex(6)));
        fs::create_dir(&path).unwrap();
        Root(path)
    }

    /// The names in `sub`, sorted (none when it is missing).
    pub fn names(&self, sub: &str) -> Vec<String> {
        let Ok(entries) = fs::read_dir(self.0.join(sub)) else {
            return Vec::new();
        };
        let mut names: Vec<String> = entries.map(|e| e.unwrap().file_name().into_string().unwrap()).collect();
        names.sort();
        names
    }

    pub fn json(&self, path: &str) -> Value {
        serde_json::from_str(&fs::read_to_string(self.0.join(path)).unwrap_or_else(|e| panic!("{path}: {e}"))).unwrap()
    }
}

impl std::ops::Deref for Root {
    type Target = Path;
    fn deref(&self) -> &Path {
        &self.0
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

pub fn blender() -> Value {
    json!({"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.4.0"})
}

pub fn daz() -> Value {
    json!({"app": "DAZ Studio", "app_version": "6.26.2026.30901", "plugin_version": "0.4.0"})
}

pub fn set_age(path: &Path, seconds: u64) {
    let time = SystemTime::now() - Duration::from_secs(seconds);
    fs::OpenOptions::new().write(true).open(path).unwrap().set_modified(time).unwrap();
}

/// Waits until `done` says so, at most 5 s.
pub fn until(what: &str, done: impl Fn() -> bool) {
    let t0 = Instant::now();
    while !done() {
        assert!(t0.elapsed() < Duration::from_secs(5), "not in 5 s: {what}");
        std::thread::sleep(Duration::from_millis(10));
    }
}
