// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the tests share: a temporary folder, files with a given time, reading JSON back.

use crate::mailbox::clean_path;
use std::fs::{self, File};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub fn now_ms() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_millis() as i64
}

/// A new folder under the system temp folder, removed with everything in it when dropped
pub struct TempDir(String);

impl TempDir {
    pub fn new() -> Self {
        static COUNT: AtomicUsize = AtomicUsize::new(0);
        let name = format!(
            "dbb-mailbox-test-{}-{}-{}",
            std::process::id(),
            COUNT.fetch_add(1, Ordering::SeqCst),
            SystemTime::now().duration_since(UNIX_EPOCH).unwrap().subsec_nanos()
        );
        let path = std::env::temp_dir().join(name);
        fs::create_dir_all(&path).unwrap();
        Self(clean_path(&path.to_string_lossy()))
    }

    /// The folder, with "/" separators
    pub fn path(&self) -> &str {
        &self.0
    }

    /// The names in its subfolder `sub`, sorted (none when it does not exist)
    pub fn names(&self, sub: &str) -> Vec<String> {
        let mut names: Vec<String> = fs::read_dir(format!("{}/{sub}", self.0))
            .map(|entries| entries.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect())
            .unwrap_or_default();
        names.sort();
        names
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Write `data` to `path` (making its folder), with modification time `time` when given
pub fn write_file(path: &str, data: &[u8], time: Option<SystemTime>) {
    if let Some((folder, _)) = path.rsplit_once('/') {
        fs::create_dir_all(folder).unwrap();
    }
    fs::write(path, data).unwrap();
    if let Some(time) = time {
        File::options().write(true).open(path).unwrap().set_modified(time).unwrap();
    }
}

pub fn read_json(path: &str) -> serde_json::Value {
    serde_json::from_slice(&fs::read(path).unwrap_or_else(|e| panic!("{path}: {e}")))
        .unwrap_or_else(|e| panic!("{path}: {e}"))
}
