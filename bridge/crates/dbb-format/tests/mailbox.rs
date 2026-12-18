// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The one-click send mailbox (format/SPEC.md "Mailbox"). (was tests/test_mailbox.py)
//!
//! The times and texts expected here are the old Python module's, measured on Blender 5.2's Python 3.13.13.

mod common;

use common::j;
use dbb_format::Error;
use dbb_format::mailbox as M;
use dbb_format::value::Value;
use std::cell::Cell;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Barrier, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

/// a rename-based claim lost about half of these on Windows (history.md item 7, 2026-12-05)
const RACE_TRIALS: usize = 1000;

const BLENDER: &str = r#"{"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.0.0-test"}"#;
const DAZ: &str = r#"{"app": "DAZ Studio", "app_version": "6.26.2026.30901", "plugin_version": "0.0.0-test"}"#;

/// A new mailbox folder under the temp dir, removed when dropped (also on a failure)
struct Root(PathBuf);

impl Root {
    fn new(test: &str) -> Root {
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("dbb-mailbox-{test}-{}-{nanos}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        Root(dir)
    }

    fn s(&self) -> String {
        self.0.to_string_lossy().into_owned()
    }

    /// The root with "/" separators, as the manifest paths of requests are written
    fn slashed(&self) -> String {
        self.s().replace('\\', "/")
    }

    fn manifest(&self) -> String {
        format!("{}/pkg/manifest.json", self.slashed())
    }

    /// The names in `sub`, sorted (none when it is missing)
    fn files(&self, sub: &str) -> Vec<String> {
        let Ok(entries) = fs::read_dir(self.0.join(sub)) else {
            return Vec::new();
        };
        let mut names: Vec<String> = entries.map(|e| e.unwrap().file_name().into_string().unwrap()).collect();
        names.sort();
        names
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn id_of(request: &Value) -> String {
    request.get("id").and_then(Value::as_str).unwrap().to_string()
}

fn send(root: &Root, to: &str, sender: &str) -> Value {
    let app = if to == "blender" { "daz" } else { "blender" };
    M::send_request(&root.s(), to, &root.manifest(), j(sender), j("{}"), app).unwrap()
}

fn int(v: &Value, key: &str) -> i64 {
    match v.get(key) {
        Some(Value::Int(n)) => *n,
        other => panic!("{key}: {other:?}"),
    }
}

fn set_mtime(path: &str, t: SystemTime) {
    fs::OpenOptions::new().write(true).open(path).unwrap().set_modified(t).unwrap();
}

fn ago(seconds: u64) -> SystemTime {
    SystemTime::now() - Duration::from_secs(seconds)
}

/// `^\d{8}T\d{6}-<app>-[0-9a-f]{8}$`
fn id_shaped(id: &str, app: &str) -> bool {
    let b = id.as_bytes();
    let tail = format!("-{app}-");
    b.len() == 15 + tail.len() + 8
        && b[..8].iter().all(u8::is_ascii_digit)
        && b[8] == b'T'
        && b[9..15].iter().all(u8::is_ascii_digit)
        && id[15..].starts_with(&tail)
        && id[15 + tail.len()..].bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

#[test]
fn default_root() {
    let root = Root::new("default");
    assert_eq!(M::default_root(Some(root.0.clone().into_os_string())), root.slashed());
    let shared = M::default_root(None);
    assert!(shared.ends_with("/DazBlenderBridge/mailbox"), "{shared}");
    assert!(!shared.contains('\\'), "{shared}");
    assert_eq!(M::default_root(Some("".into())), shared, "an empty DBB_MAILBOX counts as not set");
}

#[test]
fn round_trip() {
    let root = Root::new("round");
    let r = root.s();
    let mut options = j("{}");
    common::set(&mut options, "subdivision", Value::Bool(false));
    let req = M::send_request(&r, "blender", &root.manifest(), j(DAZ), options, "daz").unwrap();
    let id = id_of(&req);
    assert_eq!(root.files("to-blender"), [format!("{id}.json")], "no .tmp left behind");
    assert!(id_shaped(&id, "daz"), "{id}");
    let paths = M::pending(&r, "blender", M::now(), M::MAX_AGE_S, false).unwrap();
    assert_eq!(paths, [M::request_path(&r, "blender", &id).unwrap()]);
    assert!(M::pending(&r, "daz", M::now(), M::MAX_AGE_S, false).unwrap().is_empty());

    assert!(!M::is_claimed(&r, "blender", &id).unwrap());
    assert!(M::claim(&paths[0]), "the first receiver wins");
    assert_eq!(root.files("to-blender"), [format!("{id}.claim"), format!("{id}.json")], "the request stays in place");
    assert!(!M::claim(&paths[0]), "a second receiver must lose");
    assert!(M::pending(&r, "blender", M::now(), M::MAX_AGE_S, false).unwrap().is_empty());
    assert!(M::is_claimed(&r, "blender", &id).unwrap());
    let got = M::read_claimed(&paths[0]).unwrap();
    assert!(got.py_eq(&req));
    assert_eq!(M::request_id_of(&paths[0]), id);
    assert_eq!(M::request_id_of(&M::marker_path(&paths[0])), id);
    assert!(!M::withdraw(&r, "blender", &id).unwrap(), "claimed requests cannot be withdrawn");
    assert_eq!(root.files("to-blender"), [format!("{id}.claim"), format!("{id}.json")]);

    assert!(M::read_reply(&r, &id, true).unwrap().is_none());
    M::write_reply(&r, &id, j(BLENDER), true, "Imported 7 objects", &["w1".into()], 1.25).unwrap();
    M::finish(&paths[0]);
    assert!(root.files("to-blender").is_empty());
    assert!(M::is_claimed(&r, "blender", &id).unwrap(), "a handled request counts as claimed");
    assert!(!M::claim(&paths[0]), "a handled request cannot be claimed again");
    assert!(root.files("to-blender").is_empty(), "a failed claim leaves no marker");
    let kept = M::read_reply(&r, &id, false).unwrap().unwrap();
    assert_eq!(root.files("replies"), [format!("{id}.json")], "kept when not removed");
    let reply = M::read_reply(&r, &id, true).unwrap().unwrap();
    assert!(kept.py_eq(&reply));
    assert!(matches!(reply.get("ok"), Some(Value::Bool(true))));
    assert_eq!(reply.get("message").and_then(Value::as_str), Some("Imported 7 objects"));
    assert!(reply.get("warnings").unwrap().py_eq(&j(r#"["w1"]"#)));
    assert!(matches!(reply.get("seconds"), Some(Value::Float(s)) if *s == 1.25));
    assert!(root.files("replies").is_empty(), "a read reply is removed");
}

#[test]
fn manifest_path_normalized() {
    let root = Root::new("manifest");
    let want = format!("{}/pkg/manifest.json", root.slashed());
    for given in [format!("{}/pkg", root.s()), format!("{}/pkg/", root.s()), root.manifest()] {
        let req = M::new_request(&given, j(BLENDER), j("{}"), Value::str("import_package"), "blender").unwrap();
        assert_eq!(req.get("manifest").and_then(Value::as_str), Some(want.as_str()), "{given}");
        assert!(id_shaped(&id_of(&req), "blender"));
    }
    let r = root.s();
    let req = M::send_request(&r, "daz", &format!("{r}/pkg"), j(BLENDER), j("{}"), "blender").unwrap();
    assert_eq!(req.get("manifest").and_then(Value::as_str), Some(want.as_str()));
}

#[test]
fn ids_differ() {
    let a = M::new_id("daz");
    let b = M::new_id("daz");
    assert!(id_shaped(&a, "daz") && id_shaped(&b, "daz"), "{a} {b}");
    assert_ne!(a, b);
}

#[test]
fn withdraw_unclaimed() {
    let root = Root::new("withdraw");
    let r = root.s();
    let id = id_of(&send(&root, "daz", BLENDER));
    let path = M::request_path(&r, "daz", &id).unwrap();
    assert!(M::withdraw(&r, "daz", &id).unwrap());
    assert!(root.files("to-daz").is_empty(), "the request and the sender's marker are gone");
    assert!(!M::withdraw(&r, "daz", &id).unwrap());
    assert!(!M::claim(&path), "a withdrawn request cannot be claimed");
    assert!(root.files("to-daz").is_empty());
}

#[test]
fn marker_left_behind() {
    // a program that ended between creating a marker and removing it: the request stays claimed (never run twice)
    let root = Root::new("marker");
    let r = root.s();
    let id = id_of(&send(&root, "daz", BLENDER));
    let path = M::request_path(&r, "daz", &id).unwrap();
    fs::write(M::marker_path(&path), "").unwrap();
    assert!(M::pending(&r, "daz", M::now(), M::MAX_AGE_S, false).unwrap().is_empty());
    assert!(!M::claim(&path));
    assert!(!M::withdraw(&r, "daz", &id).unwrap());
    assert!(Path::new(&path).exists());
    // a marker without its request hides nothing
    let other = id_of(&send(&root, "daz", BLENDER));
    fs::write(root.0.join("to-daz").join("20261205T000000-blender-gone.claim"), "").unwrap();
    let found = M::pending(&r, "daz", M::now(), M::MAX_AGE_S, false).unwrap();
    assert_eq!(found, [M::request_path(&r, "daz", &other).unwrap()]);
}

type Op = Box<dyn Fn(&str) -> dbb_format::Result<bool> + Send>;

/// Run `first(id)` and `second(id)` at the same moment on a fresh request for Daz, RACE_TRIALS times. Each returns
/// true when it won the request. Returns (both, neither, errors): how many trials both or neither won, and the errors.
fn race(root: &Root, first: Op, second: Op) -> (usize, usize, Vec<String>) {
    let r = root.s();
    fs::create_dir_all(M::inbox_path(&r, "daz").unwrap()).unwrap();
    let start = Arc::new(Barrier::new(3));
    let end = Arc::new(Barrier::new(3));
    let current: Arc<Mutex<Option<String>>> = Arc::default();
    let won: Arc<Mutex<[Option<dbb_format::Result<bool>>; 2]>> = Arc::new(Mutex::new([None, None]));
    let workers: Vec<_> = [first, second]
        .into_iter()
        .enumerate()
        .map(|(slot, op)| {
            let (start, end, current, won) = (start.clone(), end.clone(), current.clone(), won.clone());
            std::thread::spawn(move || {
                loop {
                    start.wait();
                    let Some(id) = current.lock().unwrap().clone() else {
                        return;
                    };
                    let result = op(&id);
                    won.lock().unwrap()[slot] = Some(result);
                    end.wait();
                }
            })
        })
        .collect();
    let (mut both, mut neither, mut errors) = (0, 0, Vec::new());
    for i in 0..RACE_TRIALS {
        let id = format!("20261205T000000-race-{i:05}");
        fs::write(M::request_path(&r, "daz", &id).unwrap(), "{}").unwrap();
        *current.lock().unwrap() = Some(id);
        start.wait();
        end.wait();
        let results = std::mem::take(&mut *won.lock().unwrap());
        let wins: Vec<bool> = results
            .into_iter()
            .map(|w| match w {
                Some(Ok(w)) => w,
                Some(Err(e)) => {
                    errors.push(e.to_string()); // a crash is a defect too: reported, counted as a loss
                    false
                }
                None => false,
            })
            .collect();
        both += usize::from(wins.iter().all(|w| *w));
        neither += usize::from(!wins.iter().any(|w| *w));
    }
    *current.lock().unwrap() = None;
    start.wait();
    for w in workers {
        w.join().unwrap();
    }
    (both, neither, errors)
}

fn claimer(root: &Root) -> Op {
    let r = root.s();
    Box::new(move |id| Ok(M::claim(&M::request_path(&r, "daz", id)?)))
}

#[test]
fn concurrent_claims_are_exclusive() {
    let root = Root::new("race-claims");
    let result = race(&root, claimer(&root), claimer(&root));
    assert_eq!(result, (0, 0, vec![]), "two receivers at once, {RACE_TRIALS} trials: (both, neither, errors)");
}

#[test]
fn claim_and_withdraw_are_exclusive() {
    let root = Root::new("race-withdraw");
    let r = root.s();
    let withdraw: Op = Box::new(move |id| M::withdraw(&r, "daz", id));
    let result = race(&root, claimer(&root), withdraw);
    assert_eq!(result, (0, 0, vec![]), "a receiver and a withdrawing sender, {RACE_TRIALS} trials");
}

/// wait() with a fake clock: `sleep` adds 0.1 s (the poll) and then runs `then` with the time
fn wait_fake(root: &Root, id: &str, claim_timeout: f64, reply_timeout: f64, then: &dyn Fn(f64))
-> (dbb_format::Result<M::Fate>, f64) {
    let t = Cell::new(0.0);
    let fate = M::wait(&root.s(), "blender", id, claim_timeout, reply_timeout, &mut || Ok(t.get()), &mut || {
        t.set(t.get() + 0.1);
        then(t.get());
        Ok(())
    });
    (fate, t.get())
}

#[test]
fn wait_withdraws_when_nobody_claims() {
    let root = Root::new("wait-withdraw");
    let id = id_of(&send(&root, "blender", DAZ));
    let (fate, t) = wait_fake(&root, &id, 2.0, 5.0, &|_| {});
    assert!(matches!(fate, Ok(M::Fate::Withdrawn)), "{fate:?}");
    assert!(root.files("to-blender").is_empty());
    assert!(t > 2.0, "{t}");
}

#[test]
fn wait_reply_and_no_reply() {
    let root = Root::new("wait-reply");
    let r = root.s();
    let id = id_of(&send(&root, "blender", DAZ));
    let path = M::request_path(&r, "blender", &id).unwrap();
    assert!(M::claim(&path));
    let (fate, t) = wait_fake(&root, &id, 1.0, 3.0, &|_| {});
    assert!(matches!(fate, Ok(M::Fate::NoReply)), "{fate:?}");
    assert!(t > 3.0, "{t}");
    assert!(Path::new(&path).exists() && Path::new(&M::marker_path(&path)).exists(), "the receiver's to remove");

    let replied = Cell::new(false);
    let (fate, _) = wait_fake(&root, &id, M::CLAIM_WAIT_S, 300.0, &|t| {
        if t > 0.5 && !replied.get() {
            replied.set(true);
            M::write_reply(&r, &id, j(BLENDER), false, "not a daz_to_blender package", &[], 0.0).unwrap();
        }
    });
    let Ok(M::Fate::Replied(reply)) = fate else { panic!("{fate:?}") };
    assert!(matches!(reply.get("ok"), Some(Value::Bool(false))));
    assert!(root.files("replies").is_empty(), "wait removes the reply it read");
}

#[test]
fn wait_ends_on_a_clock_error() {
    let root = Root::new("wait-error");
    let id = id_of(&send(&root, "blender", DAZ));
    let no_clock = &mut || Err(Error::Value("no clock".into()));
    let fate = M::wait(&root.s(), "blender", &id, 1.0, 1.0, no_clock, &mut || Ok(()));
    assert!(matches!(fate, Err(Error::Value(ref m)) if m == "no clock"), "{fate:?}");
    let sleeps = Cell::new(0);
    let fate = M::wait(&root.s(), "blender", &id, 1.0, 1.0, &mut || Ok(0.0), &mut || {
        sleeps.set(sleeps.get() + 1);
        Err(Error::Value("woken".into()))
    });
    assert!(matches!(fate, Err(Error::Value(ref m)) if m == "woken"), "{fate:?}");
    assert_eq!(sleeps.get(), 1);
}

#[test]
fn pending_order_age_and_names() {
    let root = Root::new("pending");
    let r = root.s();
    let old = id_of(&send(&root, "daz", BLENDER));
    let new = id_of(&send(&root, "daz", BLENDER));
    set_mtime(&M::request_path(&r, "daz", &old).unwrap(), ago(100));
    set_mtime(&M::request_path(&r, "daz", &new).unwrap(), ago(10));
    let claimed = id_of(&send(&root, "daz", BLENDER));
    assert!(M::claim(&M::request_path(&r, "daz", &claimed).unwrap()));
    let folder = root.0.join("to-daz");
    for junk in ["x.json.tmp", "y.json.claimed", "z.claim", "bad name!.json", "notes.txt", "..json", ".json"] {
        fs::write(folder.join(junk), "{}").unwrap();
    }
    fs::create_dir(folder.join("20261205T000000-blender-adir.json")).unwrap();
    let ids = |newest_first, max_age_s| -> Vec<String> {
        let found = M::pending(&r, "daz", M::now(), max_age_s, newest_first).unwrap();
        found.iter().map(|p| M::request_id_of(p)).collect()
    };
    assert_eq!(ids(false, M::MAX_AGE_S), [old.clone(), new.clone()]);
    assert_eq!(ids(true, M::MAX_AGE_S), [new.clone(), old.clone()]);
    assert_eq!(ids(false, 50.0), std::slice::from_ref(&new));
    // the same file time: by name
    let t = ago(30);
    set_mtime(&M::request_path(&r, "daz", &old).unwrap(), t);
    set_mtime(&M::request_path(&r, "daz", &new).unwrap(), t);
    let mut by_name = [old.clone(), new.clone()];
    by_name.sort();
    assert_eq!(ids(false, M::MAX_AGE_S), by_name);
    assert!(M::pending(&format!("{r}/missing"), "daz", M::now(), M::MAX_AGE_S, false).unwrap().is_empty());
}

#[cfg(windows)]
#[test]
fn pending_skips_hidden_files() {
    // the plugin's rule (Qt's QDir::Files leaves hidden files out), plan item 29.3 C4
    use std::os::windows::fs::OpenOptionsExt;
    let root = Root::new("hidden");
    let r = root.s();
    let shown = id_of(&send(&root, "daz", BLENDER));
    let hidden = root.0.join("to-daz").join("20261205T000000-blender-hide.json");
    fs::OpenOptions::new().write(true).create_new(true).attributes(2).open(&hidden).unwrap();
    let found = M::pending(&r, "daz", M::now(), M::MAX_AGE_S, false).unwrap();
    assert_eq!(found, [M::request_path(&r, "daz", &shown).unwrap()]);
}

#[test]
fn presence() {
    let root = Root::new("presence");
    let r = root.s();
    let listeners = |app, now| M::listeners(&r, app, now, M::STALE_S, true).unwrap();
    let pids = |found: Vec<Value>| -> Vec<i64> { found.iter().map(|p| int(p, "pid")).collect() };
    assert!(listeners("blender", M::now()).is_empty());
    let written = M::write_presence(&r, "blender", j(BLENDER), 1234, None, M::default_actions()).unwrap();
    assert_eq!(written.get("started").and_then(Value::as_str), written.get("updated").and_then(Value::as_str));
    M::write_presence(&r, "daz", j(DAZ), 99, None, M::default_actions()).unwrap();
    assert_eq!(pids(listeners("blender", M::now())), [1234]);
    assert_eq!(pids(listeners("daz", M::now())), [99]);
    // stale: ignored and cleaned up (only when cleaning)
    let path = M::presence_path(&r, "blender", 1234).unwrap();
    assert!(M::listeners(&r, "blender", M::now() + 25.0, M::STALE_S, false).unwrap().is_empty());
    assert!(Path::new(&path).exists());
    assert!(listeners("blender", M::now() + 25.0).is_empty());
    assert!(!Path::new(&path).exists());
    // a listener that does not import packages does not count
    M::write_presence(&r, "blender", j(BLENDER), 5, Some(Value::str("2026-12-05T13:15:30.592Z")),
                      j(r#"["something_else"]"#)).unwrap();
    assert!(listeners("blender", M::now()).is_empty());
    assert!(M::remove_presence(&r, "blender", 5).unwrap());
    assert!(!M::remove_presence(&r, "blender", 5).unwrap());
    // unreadable and invalid presences are left out
    let folder = root.0.join("presence");
    fs::write(folder.join("blender-6.json"), "{").unwrap();
    fs::write(folder.join("blender-7.json"), r#"{"format": "dazblender-mailbox"}"#).unwrap();
    fs::create_dir(folder.join("blender-8.json")).unwrap();
    M::write_presence(&r, "blender", j(BLENDER), 9, None, M::default_actions()).unwrap();
    assert_eq!(pids(listeners("blender", M::now())), [9]);
    assert!(matches!(M::presence_path(&r, "maya", 1), Err(Error::Value(ref m))
        if m == "app must be one of ('blender', 'daz'), not 'maya'"));
}

#[test]
fn other_versions() {
    // plan item 11.1: the other side's plugin version, named only when it differs from ours
    let root = Root::new("versions");
    let r = root.s();
    let daz = |version: &str| {
        let mut d = j(DAZ);
        common::set(&mut d, "plugin_version", Value::str(version));
        d
    };
    let found = || M::listeners(&r, "daz", M::now(), M::STALE_S, true).unwrap();
    let mine = |v: &str| Value::str(v);
    M::write_presence(&r, "daz", daz("0.1.0"), 1, None, M::default_actions()).unwrap();
    assert!(M::other_versions(&found(), &mine("0.1.0")).unwrap().is_empty());
    assert_eq!(M::other_versions(&found(), &mine("0.2.0")).unwrap(), ["0.1.0"]);
    M::write_presence(&r, "daz", daz("0.3.0"), 2, None, M::default_actions()).unwrap();
    M::write_presence(&r, "daz", daz("0.1.0"), 3, None, M::default_actions()).unwrap();
    assert_eq!(M::other_versions(&found(), &mine("0.1.0")).unwrap(), ["0.3.0"]);
    assert_eq!(M::other_versions(&found(), &mine("0.2.0")).unwrap(), ["0.1.0", "0.3.0"]);
    assert!(M::other_versions(&[], &mine("0.1.0")).unwrap().is_empty());
}

#[test]
fn utc() {
    let t = 1_796_476_530.592;
    assert_eq!(M::utc(Some(t)).unwrap(), "2026-12-05T13:15:30.592Z");
    assert!((M::parse_utc(&M::utc(Some(t)).unwrap()).unwrap() - t).abs() < 5e-4);
    // microseconds rounded half to even, then cut to milliseconds
    assert_eq!(M::utc(Some(1_796_476_530.592_5)).unwrap(), "2026-12-05T13:15:30.592Z");
    assert_eq!(M::utc(Some(0.0015)).unwrap(), "1970-01-01T00:00:00.001Z");
    assert_eq!(M::utc(Some(-0.5)).unwrap(), "1969-12-31T23:59:59.500Z");
    assert_eq!(M::utc(Some(-62_135_596_800.0)).unwrap(), "0001-01-01T00:00:00.000Z");
    assert_eq!(M::utc(Some(253_402_300_799.999)).unwrap(), "9999-12-31T23:59:59.998Z");
    assert!(matches!(M::utc(Some(253_402_300_800.0)), Err(Error::Value(_))));
    assert!(matches!(M::utc(Some(-62_135_596_801.0)), Err(Error::Value(_))));
    assert!(matches!(M::utc(Some(-(2f64.powi(63)))), Err(Error::Value(_))), "time_t holds -2**63");
    assert!(matches!(M::utc(Some(f64::NAN)), Err(Error::Value(ref m)) if m == "Invalid value NaN (not a number)"));
    for t in [f64::INFINITY, f64::NEG_INFINITY, 2f64.powi(63), 2f64.powi(70), -(2f64.powi(63)) * (1.0 + f64::EPSILON)] {
        let overflow = M::utc(Some(t));
        assert!(matches!(overflow, Err(Error::Overflow(ref m)) if m == "timestamp out of range for platform time_t"),
                "{t}: {overflow:?}");
    }
    let now = M::utc(None).unwrap();
    assert!(dbb_format::schema::created_ok(&now), "{now}");
}

#[test]
fn parse_utc() {
    let close = |text: &str, want: f64| {
        let got = M::parse_utc(text).unwrap();
        assert!((got - want).abs() < 1e-6, "{text}: {got} != {want}");
    };
    close("2026-12-05T13:15:30.592Z", 1_796_476_530.592); // JavaScript's toISOString()
    close("2026-12-05T13:15:30Z", 1_796_476_530.0);
    close("2026-12-05T13:15Z", 1_796_476_500.0);
    close("2026-12-05T13Z", 1_796_475_600.0);
    close("2026-12-05 13:15:30,5Z", 1_796_476_530.5);
    close("2026-12-05T13:15:30.Z", 1_796_476_530.0);
    close("2026-12-05T13:15:30.1234567Z", 1_796_476_530.123_456); // beyond 6 digits cut
    close("2026-12-05T13:15:30+01:00", 1_796_472_930.0);
    close("2026-12-05T13:15:30-0130", 1_796_481_930.0);
    close("2024-02-29T00:00:00Z", 1_709_164_800.0);
    close("0001-01-01T00:00:00Z", -62_135_596_800.0);
    let refused = |text: &str, message: &str| match M::parse_utc(text) {
        Err(Error::Value(m)) => assert_eq!(m, message, "{text}"),
        other => panic!("{text}: {other:?}"),
    };
    refused("2026-02-30T00:00:00Z", "day is out of range for month");
    refused("2023-02-29T00:00:00Z", "day is out of range for month");
    refused("2026-12-05T24:00:00Z", "hour must be in 0..23");
    refused("2026-12-05T23:59:60Z", "second must be in 0..59");
    refused("2026-12-05T13:15:30", "Invalid isoformat string: '2026-12-05T13:15:30'"); // no offset: local time
    refused("2026-12-05T13:15:30ZZ", "Invalid isoformat string: '2026-12-05T13:15:30+00:00+00:00'");
    refused("2026-12-05T13:15:30z", "Invalid isoformat string: '2026-12-05T13:15:30z'");
    refused("2026-12-05T13:15:30Z\n", "Invalid isoformat string: '2026-12-05T13:15:30+00:00\\n'");
    refused("\u{0662}026-12-05T13:15:30Z", "Invalid isoformat string: '\u{0662}026-12-05T13:15:30+00:00'");
}

#[test]
fn request_ids_of_paths() {
    assert_eq!(M::request_id_of("C:/m/to-daz/20261205T000000-daz-0a0a.json"), "20261205T000000-daz-0a0a");
    assert_eq!(M::request_id_of("C:/m/to-daz/x.claim"), "x");
    assert_eq!(M::request_id_of("x"), "x");
    assert_eq!(M::marker_path("C:/m/to-daz/x.json"), "C:/m/to-daz/x.claim");
    if cfg!(windows) {
        assert_eq!(M::request_id_of("a\\b.json"), "b");
        assert_eq!(M::request_id_of("C:x.json"), "x");
    }
}

#[test]
fn validation() {
    let root = Root::new("validation");
    let r = root.s();
    let req = M::new_request(&root.manifest(), j(DAZ), j("{}"), Value::str("import_package"), "daz").unwrap();
    assert!(dbb_format::schema::validate_mailbox_message(&req, "MailboxRequest", true).unwrap().is_empty());
    // the sender is checked before anything is written
    let refused = M::send_request(&r, "daz", &root.manifest(), j(r#"{"app": "Blender"}"#), j("{}"), "blender");
    match refused {
        Err(Error::Mailbox(m)) => assert!(m.starts_with("refusing to write an invalid MailboxRequest: "), "{m}"),
        other => panic!("{other:?}"),
    }
    assert!(!root.0.join("to-daz").exists());
    let refused = M::write_presence(&r, "blender", j(r#"{"app": 1}"#), 7, None, M::default_actions());
    assert!(matches!(refused, Err(Error::Mailbox(_))), "{refused:?}");
    assert!(!root.0.join("presence").exists());
}

#[test]
fn invalid_claimed_request_is_reported() {
    let root = Root::new("invalid");
    let r = root.s();
    let folder = root.0.join("to-blender");
    fs::create_dir(&folder).unwrap();
    fs::write(folder.join("20261205T000000-daz-0000.json"), r#"{"format": "dazblender-mailbox"}"#).unwrap();
    let path = M::pending(&r, "blender", M::now(), M::MAX_AGE_S, false).unwrap().remove(0);
    assert!(M::claim(&path));
    match M::read_claimed(&path) {
        Err(Error::Mailbox(m)) => assert!(m.starts_with(&format!("{path}: invalid MailboxRequest: ")), "{m}"),
        other => panic!("{other:?}"),
    }
    assert_eq!(M::request_id_of(&path), "20261205T000000-daz-0000");
    // a request that cannot be read at all
    fs::write(&path, "{").unwrap();
    assert!(matches!(M::read_claimed(&path), Err(Error::MailboxRead { .. })));
    let missing = format!("{r}/to-blender/gone.json");
    match M::read_message(&missing, "MailboxRequest") {
        Err(e @ Error::MailboxRead { .. }) => assert!(e.to_string().starts_with(&format!("cannot read {missing}: "))),
        other => panic!("{other:?}"),
    }
}
