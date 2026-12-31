// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Blenders for the live checks. Every Blender gets --factory-startup, a temporary BLENDER_USER_RESOURCES inside the
//! run folder (made before it starts: Blender ignores one that does not exist), its own TEMP and TMP (Blender saves
//! quit.blend and autosaves there, where they would replace the user's own), the run's mailbox and a presence log in
//! its folder (presence-log.jsonl through ROPEWAY_PRESENCE_LOG: who wrote each presence, when, the errors; plan item
//! 50). The extension is assembled once for the run (`blender_ext::build`) and named by ROPEWAY_EXTENSION: the scene
//! scripts copy it into the profile and start no cargo, so sources may be edited meanwhile (root plan item 163).
//! Each one runs in a job object, so a run that ends early leaves none of them, nor what they started, behind.
//! Blenders this run did not start are never touched; those that come or go meanwhile (other sessions) are a note, not
//! a failure.

use super::client::append;
use super::{Record, panic_text, read_json, tail, wait_until};
use crate::blender_ext;
use crate::util::{self, TempDir};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::ffi::OsString;
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// blender.exe of `version` (ROPEWAY_BLENDER_ROOT, else Program Files).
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

/// Of the running blender.exe `now` (pid, parent pid), the ones this run started (`ours`) and the ones they started
/// in turn, such as a long render's child Blender (plan item 46).
pub fn ours_among(now: &[(u32, u32)], ours: &BTreeSet<u32>) -> BTreeSet<u32> {
    let mut found: BTreeSet<u32> = now.iter().map(|(p, _)| *p).filter(|p| ours.contains(p)).collect();
    loop {
        let more: Vec<u32> = now
            .iter()
            .filter(|(p, parent)| !found.contains(p) && (ours.contains(parent) || found.contains(parent)))
            .map(|(p, _)| *p)
            .collect();
        if more.is_empty() {
            return found;
        }
        found.extend(more);
    }
}

/// A note on the Blenders this run did not start, when some went or came meanwhile (other sessions): `before` the
/// blender.exe running when the run began, `now` (pid, parent pid) those running at its end, `ours` its own.
pub fn others_note(before: &BTreeSet<u32>, now: &[(u32, u32)], ours: &BTreeSet<u32>) -> Option<String> {
    let mine = ours_among(now, ours);
    let after: BTreeSet<u32> = now.iter().map(|(p, _)| *p).filter(|p| !mine.contains(p)).collect();
    let went: Vec<u32> = before.difference(&after).copied().collect();
    let came: Vec<u32> = after.difference(before).copied().collect();
    let still: Vec<u32> = before.intersection(&after).copied().collect();
    let ours: Vec<u32> = ours.iter().copied().collect();
    (!went.is_empty() || !came.is_empty()).then(|| {
        format!("Blenders this run did not start changed meanwhile (other sessions; this run stops only the Blenders \
                 it started, pids {ours:?}): went {went:?}, came {came:?}; still running {still:?}")
    })
}

/// A Blender this run started, with everything it starts in turn.
pub struct Proc {
    child: Mutex<Child>,
    tree: Option<win::ProcessTree>,
    pid: u32,
}

impl Proc {
    pub fn start(cmd: &mut Command) -> Arc<Proc> {
        let child = cmd.spawn().unwrap_or_else(|e| panic!("starting {cmd:?}: {e}"));
        let tree = win::ProcessTree::of(&child).ok();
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

/// One Blender of a run: its folder (ROPEWAY_TEST_DIR, where its scene script writes truth.json and reads triggers).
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

/// work/blender-runs, where the Blender runs leave their records and the Daz checks look for the handoffs.
pub fn runs() -> PathBuf {
    util::root().join("work").join("blender-runs")
}

/// One run: its folder under work/blender-runs/, its checks and the Blenders it started.
pub struct Run {
    pub dir: PathBuf,
    pub record: Record,
    /// More environment for the Blenders launched from now on (a driver's own, such as the transfer's mailbox).
    pub env: Vec<(String, OsString)>,
    scene: PathBuf,
    /// The assembled extension and the temporary folder it is in, from the first launch on.
    extension: Option<(PathBuf, TempDir)>,
    procs: Vec<Arc<Proc>>,
}

impl Run {
    /// work/blender-runs/<item>-<local time>/, the scene script each Blender runs.
    pub fn new(item: &str, scene: &Path) -> Run {
        Run::at(&runs().join(format!("{item}-{}", win::local_compact())), scene)
    }

    /// A run in `dir` (made here), such as the Blender a Daz check starts inside the Daz run's folder (plan item 12).
    pub fn at(dir: &Path, scene: &Path) -> Run {
        fs::create_dir_all(dir).unwrap_or_else(|e| panic!("{}: {e}", dir.display()));
        Run { dir: dir.to_path_buf(), record: Record::default(), env: Vec::new(), scene: scene.to_path_buf(),
            extension: None, procs: Vec::new() }
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.record.check(name, ok, detail)
    }

    /// The repository's extension, assembled for the first Blender; failing to ends the run.
    fn extension(&mut self) -> PathBuf {
        let assemble = || {
            let folder = TempDir::new("dbb-ext-").unwrap_or_else(|e| panic!("no folder for the extension: {e}"));
            let path = blender_ext::build(folder.path());
            (path.unwrap_or_else(|e| panic!("assembling the extension failed: {e}")), folder)
        };
        self.extension.get_or_insert_with(assemble).0.clone()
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
            .envs(util::mailbox_env(root))
            .env(dazblender_mailbox::listener::PRESENCE_LOG, folder.join("presence-log.jsonl")) // plan item 50
            .env("ROPEWAY_TEST_DIR", &folder)
            .env("ROPEWAY_EXTENSION", self.extension())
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

    /// The Blenders this run started, by process id.
    pub fn pids(&self) -> BTreeSet<u32> {
        self.procs.iter().map(|p| p.pid()).collect()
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

    /// Ends every Blender this run started and checks that they, and what they started, have exited. Blenders of
    /// other sessions that went or came meanwhile (`before`: the blender.exe running when the run began) are only a
    /// note, returned for check.json: this run never touches them (plan item 49, as item 22's driver does).
    pub fn end_blenders(&mut self, before: &BTreeSet<u32>) -> Vec<String> {
        for p in &self.procs {
            p.kill(); // only processes this run started
        }
        let ours = self.pids();
        // what the killed job objects held can take a moment to go
        let settled = wait_until(
            || {
                let now = win::processes("blender.exe");
                ours_among(&now, &ours).is_empty().then_some(now)
            },
            10.0,
            0.25,
        );
        let now = settled.unwrap_or_else(|| win::processes("blender.exe"));
        let left: Vec<u32> = ours_among(&now, &ours).into_iter().collect();
        let detail = format!("pids {:?}; still running {left:?}", ours.iter().collect::<Vec<_>>());
        self.check("the Blenders this run started, and those they started, have all exited", left.is_empty(), json!(detail));
        let note = others_note(before, &now, &ours);
        if let Some(note) = &note {
            println!("note: {note}");
        }
        note.into_iter().collect()
    }

    /// Runs `phases`, then the checks every Blender run ends with: the user's profile untouched, with `quit` the
    /// system temp folder's quit.blend too, and every Blender this run started gone (Blenders of other sessions that
    /// went or came meanwhile are a note). A phase that panics (Python's uncaught exception) is a failed check.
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
        let notes = self.end_blenders(&others);
        self.finish(if notes.is_empty() { Vec::new() } else { vec![("notes", json!(notes))] })
    }
}

impl Drop for Run {
    fn drop(&mut self) {
        for p in &self.procs {
            p.kill();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn set(pids: &[u32]) -> BTreeSet<u32> {
        pids.iter().copied().collect()
    }

    #[test]
    fn the_runs_are_under_work() {
        assert!(runs().ends_with("work/blender-runs"), "{}", runs().display());
    }

    #[test]
    fn the_scene_scripts_start_no_cargo() {
        // it would rebuild this very program while it runs once a Rust source changed: "access denied" (2026-12-17)
        let mut seen = 0;
        for file in fs::read_dir(util::root().join("tests").join("blender")).unwrap().flatten().map(|e| e.path()) {
            if file.file_name().unwrap().to_string_lossy().ends_with("_scene.py") {
                let text = fs::read_to_string(&file).unwrap();
                assert!(text.contains("os.environ[\"ROPEWAY_EXTENSION\"]"), "{}", file.display());
                assert!(!text.contains("\"cargo\""), "{}", file.display());
                seen += 1;
            }
        }
        assert!(seen >= 5, "{seen}");
    }

    #[test]
    fn other_sessions_blenders_coming_and_going_are_a_note() {
        // 10 and 11 ran before; 11 went, 30 came (its parent is an Explorer), ours (20) has exited
        let (before, ours) = (set(&[10, 11]), set(&[20]));
        let now = [(10, 1), (30, 2)];
        assert!(ours_among(&now, &ours).is_empty());
        let note = others_note(&before, &now, &ours).expect("a note");
        assert!(note.contains("went [11], came [30]; still running [10]") && note.contains("pids [20]"), "{note}");
        // nothing came or went: no note
        assert_eq!(others_note(&before, &[(10, 1), (11, 1)], &ours), None);
        assert_eq!(others_note(&set(&[]), &[], &ours), None);
    }

    #[test]
    fn a_blender_of_this_run_still_running_is_ours_not_another_sessions() {
        let (before, ours) = (set(&[10]), set(&[20, 21]));
        // 21 still runs
        let now = [(10, 1), (21, 5)];
        assert_eq!(ours_among(&now, &ours), set(&[21]));
        assert_eq!(others_note(&before, &now, &ours), None);
        // 20 has exited, but its render child 40 and that one's child 41 still run (parent pids 20 and 40)
        let now = [(10, 1), (41, 40), (40, 20)];
        assert_eq!(ours_among(&now, &ours), set(&[40, 41]));
        assert_eq!(others_note(&before, &now, &ours), None);
    }
}
