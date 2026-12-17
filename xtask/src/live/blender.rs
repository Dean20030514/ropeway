// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Blenders for the live checks (ported from the Run and Instance of tests/blender/accept_item3.py, plan item 37).
//! Every Blender gets --factory-startup, a temporary BLENDER_USER_RESOURCES inside the run folder (made before it
//! starts: Blender ignores one that does not exist), its own TEMP and TMP (Blender saves quit.blend and autosaves
//! there, where they would replace the user's own) and the run's mailbox. Each one runs in a job object, so a run
//! that ends early leaves none of them, nor what they started, behind. Blenders this run did not start are only
//! listed, never touched.

use super::client::append;
use super::{Record, panic_text, read_json, tail, wait_until};
use crate::{job, util, win};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::ffi::OsString;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// blender.exe of `version` (DBMCP_BLENDER_ROOT, else Program Files).
pub fn blender_exe(version: &str) -> PathBuf {
    crate::blender::Blenders::here().executable(version)
}

/// The user's own Blender profile folder.
pub fn profile() -> PathBuf {
    PathBuf::from(std::env::var_os("APPDATA").unwrap_or_default()).join("Blender Foundation").join("Blender")
}

/// (size, modification time) of every file in the user's Blender profile, by its path inside it.
pub fn profile_snapshot() -> BTreeMap<String, (u64, i128)> {
    fn walk(dir: &Path, base: &Path, found: &mut BTreeMap<String, (u64, i128)>) {
        let Ok(entries) = fs::read_dir(dir) else { return };
        for e in entries.flatten() {
            let path = e.path();
            let Ok(meta) = fs::metadata(&path) else { continue };
            if meta.is_dir() {
                walk(&path, base, found);
            } else {
                let modified = meta.modified().ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok());
                let rel = path.strip_prefix(base).unwrap_or(&path).display().to_string();
                found.insert(rel, (meta.len(), modified.map_or(0, |d| d.as_nanos() as i128)));
            }
        }
    }
    let mut found = BTreeMap::new();
    let base = profile();
    walk(&base, &base, &mut found);
    found
}

/// The files that differ between two profile snapshots.
pub fn changed(before: &BTreeMap<String, (u64, i128)>, after: &BTreeMap<String, (u64, i128)>) -> Vec<String> {
    let keys: BTreeSet<&String> = before.keys().chain(after.keys()).collect();
    keys.into_iter().filter(|k| before.get(*k) != after.get(*k)).cloned().collect()
}

/// The system temp folder's quit.blend: the user's "Recover Last Session" file, which a Blender with a window
/// writes when it quits.
pub fn system_quit() -> PathBuf {
    PathBuf::from(std::env::var_os("TEMP").unwrap_or_default()).join("quit.blend")
}

/// (size, modification time) of a file, None when it is not there.
pub fn stat_or_none(path: &Path) -> Option<(u64, i128)> {
    let meta = fs::metadata(path).ok()?;
    let modified = meta.modified().ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok());
    Some((meta.len(), modified.map_or(0, |d| d.as_nanos() as i128)))
}

/// The process ids of the running blender.exe.
pub fn blender_pids() -> BTreeSet<u32> {
    win::process_ids("blender.exe").into_iter().collect()
}

/// A Blender this run started, with everything it starts in turn.
pub struct Proc {
    child: Mutex<Child>,
    tree: Option<job::Tree>,
    pid: u32,
}

impl Proc {
    pub fn start(cmd: &mut Command) -> Arc<Proc> {
        let child = cmd.spawn().unwrap_or_else(|e| panic!("starting {cmd:?}: {e}"));
        let tree = job::Tree::of(&child).ok();
        let pid = child.id();
        Arc::new(Proc { child: Mutex::new(child), tree, pid })
    }

    pub fn pid(&self) -> u32 {
        self.pid
    }

    /// Its exit code once it has ended.
    pub fn poll(&self) -> Option<i32> {
        self.child.lock().unwrap().try_wait().ok().flatten().map(|s| s.code().unwrap_or(-1))
    }

    /// Its exit code, waiting up to `seconds`; None if it still runs.
    pub fn wait(&self, seconds: f64) -> Option<i32> {
        let mut code = None;
        let mut child = self.child.lock().unwrap();
        util::wait_for(&mut child, Duration::from_secs_f64(seconds), &mut code).ok()?;
        code
    }

    /// Ends it, and what it started, if it still runs.
    pub fn kill(&self) {
        if self.poll().is_none() {
            match &self.tree {
                Some(tree) => tree.kill(),
                None => {
                    let _ = self.child.lock().unwrap().kill();
                }
            }
            let _ = self.child.lock().unwrap().wait();
        }
    }
}

/// One Blender of a run: its folder (DBMCP_TEST_DIR, where its scene script writes truth.json and reads triggers).
pub struct Instance {
    pub version: String,
    pub folder: PathBuf,
    pub root: PathBuf,
    pub proc: Arc<Proc>,
}

impl Instance {
    pub fn pid(&self) -> u32 {
        self.proc.pid()
    }

    pub fn file(&self, name: &str) -> PathBuf {
        self.folder.join(name)
    }

    /// What this Blender read itself (truth.json); not being there ends the run.
    pub fn truth(&self) -> Value {
        read_json(&self.file("truth.json")).unwrap_or_else(|| panic!("no truth.json in {}", self.folder.display()))
    }

    /// Its presence file, None when it is not there.
    pub fn presence(&self) -> Option<Value> {
        read_json(&self.root.join("presence").join(format!("blender-{}.json", self.pid())))
    }

    /// The presence's `busy` is exactly `value`.
    pub fn busy_is(&self, value: bool) -> bool {
        self.presence().is_some_and(|p| p["busy"] == value)
    }

    /// An empty file the scene script's test timer acts on.
    pub fn trigger(&self, name: &str) {
        fs::write(self.file(name), "").unwrap_or_else(|e| panic!("{name}: {e}"));
    }
}

/// One run: its folder under work/blender-runs/, its checks and the Blenders it started.
pub struct Run {
    pub dir: PathBuf,
    pub record: Record,
    /// More environment for the Blenders launched from now on (a driver's own, such as DazBlenderBridge's mailbox).
    pub env: Vec<(String, OsString)>,
    scene: PathBuf,
    procs: Vec<Arc<Proc>>,
}

impl Run {
    /// work/blender-runs/<item>-<local time>/, the scene script each Blender runs.
    pub fn new(item: &str, scene: &Path) -> Run {
        let dir = util::root().join("work").join("blender-runs").join(format!("{item}-{}", win::local_compact()));
        fs::create_dir_all(&dir).unwrap_or_else(|e| panic!("{}: {e}", dir.display()));
        Run { dir, record: Record::default(), env: Vec::new(), scene: scene.to_path_buf(), procs: Vec::new() }
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.record.check(name, ok, detail)
    }

    /// Starts Blender `version` in <run>/<tag>/ on the mailbox `root`: with a window placed `place` steps from the
    /// top left corner (opened behind other windows, without focus), or in background mode; `extra` after the script.
    pub fn launch(&mut self, version: &str, tag: &str, root: &Path, background: bool, extra: &[&str], place: u32)
        -> Instance {
        let folder = self.dir.join(tag);
        let temp = folder.join("temp");
        fs::create_dir_all(&temp).unwrap();
        fs::create_dir_all(folder.join("user")).unwrap();
        let mut args: Vec<OsString> = Vec::new();
        if background {
            args.extend(["-b", "--factory-startup", "--python"].map(OsString::from));
        } else {
            let (x, y) = (60 + 80 * place, 60 + 60 * place);
            args.extend(["--factory-startup", "--no-window-focus", "-p"].map(OsString::from));
            args.extend([x.to_string(), y.to_string(), "1100".into(), "700".into(), "--python".into()].map(OsString::from));
        }
        args.push(self.scene.clone().into());
        args.extend(extra.iter().map(OsString::from));
        let log = append(&folder.join("log.txt"));
        let err = log.try_clone().unwrap();
        let mut cmd = Command::new(blender_exe(version));
        cmd.args(args)
            .env("BLENDER_USER_RESOURCES", folder.join("user"))
            .env("DBMCP_MAILBOX", root)
            .env("DBMCP_TEST_DIR", &folder)
            .env("TEMP", &temp)
            .env("TMP", &temp)
            .envs(self.env.iter().map(|(k, v)| (k, v)))
            .stdin(Stdio::null())
            .stdout(log)
            .stderr(err);
        let proc = Proc::start(&mut cmd);
        self.procs.push(Arc::clone(&proc));
        Instance { version: version.into(), folder, root: root.to_path_buf(), proc }
    }

    /// Waits until the Blender's scene script wrote truth.json and it listens (rule B1), checks it.
    pub fn ready(&mut self, inst: &Instance, timeout_s: f64) -> bool {
        let got = wait_until(
            || {
                if inst.file("setup.error").exists() {
                    Some("error")
                } else if inst.proc.poll().is_some() {
                    Some("exited")
                } else if inst.file("truth.json").exists() && inst.presence().is_some() {
                    Some("ready")
                } else {
                    None
                }
            },
            timeout_s,
            0.25,
        );
        let detail = match got {
            Some("ready") => format!("pid {}", inst.pid()),
            Some("error") => tail(&fs::read_to_string(inst.file("setup.error")).unwrap_or_default(), 1500),
            Some(other) => other.to_string(),
            None => "timeout".into(),
        };
        let name = format!("Blender {} starts, installs the extension and listens (rule B1)", inst.version);
        self.check(&name, got == Some("ready"), json!(detail))
    }

    /// Ends every Blender this run started that still runs, writes check.json (and `more`); exit code 1 if a check
    /// failed.
    pub fn finish(&mut self, more: Vec<(&str, Value)>) -> u8 {
        for p in &self.procs {
            p.kill(); // only processes this run started
        }
        self.record.write(&self.dir.join("check.json"), more);
        let failed = self.record.failed();
        println!("{} passed, {failed} failed; {}", self.record.results.len() - failed, self.dir.display());
        u8::from(failed > 0)
    }

    /// Runs `phases`, then the checks every Blender run ends with: the user's profile untouched, with `quit` the
    /// system temp folder's quit.blend too, the Blenders this run did not start still running. A phase that panics
    /// (Python's uncaught exception) is a failed check.
    pub fn guarded(&mut self, quit: bool, phases: impl FnOnce(&mut Run)) -> u8 {
        let before = profile_snapshot();
        let before_quit = stat_or_none(&system_quit());
        let others = blender_pids();
        if let Err(payload) = catch_unwind(AssertUnwindSafe(|| phases(self))) {
            self.check("the run ends without an error", false, json!(panic_text(&*payload)));
        }
        let gone = changed(&before, &profile_snapshot());
        self.check("the user's Blender profile folder is unchanged", gone.is_empty(), json!(gone.iter().take(10).collect::<Vec<_>>()));
        if quit {
            let name = "the system temp folder's quit.blend (the user's Recover Last Session) is untouched";
            self.check(name, stat_or_none(&system_quit()) == before_quit, json!(system_quit().display().to_string()));
        }
        let still = blender_pids();
        let list = |s: &BTreeSet<u32>| format!("{:?}", s.iter().collect::<Vec<_>>());
        let detail = format!("before {}, after {}", list(&others), list(&still));
        self.check("Blenders this run did not start are still running, untouched", others.is_subset(&still), json!(detail));
        self.finish(Vec::new())
    }
}

impl Drop for Run {
    fn drop(&mut self) {
        for p in &self.procs {
            p.kill();
        }
    }
}
