// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Package transfers through the mailbox (spec/MAILBOX.md), function by function, as Ropeway's Blender extension uses it.

mod common;

use common::{Root, blender, daz, set_age};
use dazblender_mailbox::mailbox::{self as mb, Outcome};
use dazblender_mailbox::records::{self, IMPORT_PACKAGE, RUN_TOOL};
use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Barrier;
use std::thread::scope;

/// A rename-based claim lost about half of these on Windows (history.md, Ferry item 7, 2026-12-05).
const RACE_TRIALS: usize = 1000;

fn id_of(message: &Value) -> String {
    message["id"].as_str().unwrap().to_string()
}

/// A request for `app` about the package in `<root>/pkg`: its id and file.
fn send(root: &Root, app: &str) -> (String, PathBuf) {
    let sender = if app == "blender" { daz() } else { blender() };
    let id = id_of(&mb::send_package(root, app, &root.join("pkg"), &json!({}), &sender).unwrap());
    let path = root.join("inbox").join(app).join(format!("{id}.json"));
    assert!(path.is_file());
    (id, path)
}

fn pending(root: &Path, app: &str) -> Vec<PathBuf> {
    mb::unclaimed(&mb::package_inbox(root, app), Some(mb::MAX_AGE_S))
}

fn presence(root: &Path, app: &str, program: Value, pid: i64, actions: Value, age_s: f64) -> PathBuf {
    let now = mb::now() - age_s;
    let message = json!({"format": records::FORMAT, "format_version": records::VERSION, "program": program, "pid": pid,
        "started": mb::utc(now), "updated": mb::utc(now), "actions": actions, "busy": false, "busy_reason": null, "tools": []});
    let path = mb::presence_path(root, app, pid);
    mb::write_message(&path, "Presence", &message).unwrap();
    path
}

fn pids(found: Vec<Value>) -> Vec<i64> {
    found.iter().map(|p| p["pid"].as_i64().unwrap()).collect()
}

#[test]
fn round_trip() {
    // rules M4, M7, M9, M11, M18: a package goes into the inbox all instances share; the first receiver takes it,
    // answers and removes it
    let root = Root::new();
    let options = json!({"subdivision": false});
    let sent = mb::send_package(&root, "blender", &root.join("pkg"), &options, &daz()).unwrap();
    let id = id_of(&sent);
    assert_eq!(root.names("inbox/blender"), [format!("{id}.json")], "no .tmp left behind");
    assert_eq!((&sent["action"], &sent["options"]), (&json!("import_package"), &options));
    let paths = pending(&root, "blender");
    assert_eq!(paths, [root.join("inbox").join("blender").join(format!("{id}.json"))]);
    assert!(pending(&root, "daz").is_empty());

    assert!(!mb::is_claimed_file(&paths[0]));
    assert!(mb::claim(&paths[0]), "the first receiver wins");
    assert_eq!(root.names("inbox/blender"), [format!("{id}.claim"), format!("{id}.json")], "the request stays in place");
    assert!(!mb::claim(&paths[0]), "a second receiver must lose");
    assert!(pending(&root, "blender").is_empty());
    assert!(mb::is_claimed_file(&paths[0]));
    assert_eq!(mb::read_message(&paths[0], "Request").unwrap(), sent);
    assert!(!mb::withdraw_file(&paths[0]), "claimed requests cannot be withdrawn");
    assert_eq!(root.names("inbox/blender"), [format!("{id}.claim"), format!("{id}.json")]);

    assert_eq!(mb::read_reply(&root, &id).unwrap(), None);
    let outcome = Outcome::line(true, "Blender imported 7 objects");
    let written = mb::reply(&id, IMPORT_PACKAGE, &blender(), 77, &outcome, &["w1".into()], 1.25);
    mb::write_reply(&root, &written).unwrap();
    mb::release(&paths[0]);
    assert!(root.names("inbox/blender").is_empty());
    assert!(mb::is_claimed_file(&paths[0]), "a handled request counts as claimed");
    assert!(!mb::claim(&paths[0]), "a handled request cannot be claimed again");
    assert!(root.names("inbox/blender").is_empty(), "a failed claim leaves no marker");
    let kept = mb::read_reply(&root, &id).unwrap().unwrap();
    assert_eq!(root.names("replies"), [format!("{id}.json")], "reading keeps it");
    assert_eq!(mb::take_reply(&root, &id).unwrap().as_ref(), Some(&kept));
    assert!(root.names("replies").is_empty(), "taking removes it");
    assert_eq!(kept["content"], json!([{"type": "text", "text": "Blender imported 7 objects"}]));
    assert_eq!((&kept["ok"], &kept["error"], &kept["warnings"]), (&json!(true), &Value::Null, &json!(["w1"])));
    assert_eq!((&kept["seconds"], &kept["program"]["app"]), (&json!(1.25), &json!("Blender")));
    assert_eq!(mb::reply_text(&kept), "Blender imported 7 objects");
}

#[test]
fn a_failure_says_why() {
    // rule M18: a package that cannot be brought in gets a `failed` error, whose message is the line for the user
    let outcome = Outcome::line(false, "not a daz_to_blender package");
    let reply = mb::reply("r1", IMPORT_PACKAGE, &blender(), 77, &outcome, &[], 0.0);
    assert_eq!(reply["error"], json!({"code": "failed", "message": "not a daz_to_blender package"}));
    assert_eq!((&reply["ok"], &reply["content"], &reply["warnings"]), (&json!(false), &json!([]), &json!([])));
    assert_eq!(mb::reply_text(&reply), "not a daz_to_blender package");
    assert_eq!(records::validate(&reply, "Reply", true), Vec::<String>::new());
    // a tool call's reply has no warnings
    let reply = mb::reply("r1", RUN_TOOL, &blender(), 77, &outcome, &["w".into()], 0.0);
    assert_eq!(reply.get("warnings"), None);
}

#[test]
fn manifest_paths_are_normalised() {
    // rule M18: whatever names the package, the request has the manifest's absolute path with "/"
    let root = Root::new();
    let base = root.to_string_lossy().replace('\\', "/");
    let want = format!("{base}/pkg/manifest.json");
    let mut given = vec![format!("{base}/pkg"), format!("{base}/pkg/"), want.clone(), format!("{base}/a/../pkg")];
    if cfg!(windows) {
        given.push(want.replace('/', "\\"));
    } else {
        given.pop(); // ".." stays: a link could lead elsewhere
    }
    for path in given {
        let request = mb::send_package(&root, "daz", Path::new(&path), &json!({}), &blender()).unwrap();
        assert_eq!(request["manifest"], want, "{path}");
    }
}

#[test]
fn withdrawing() {
    // rule M9
    let root = Root::new();
    let (_, path) = send(&root, "daz");
    assert!(mb::withdraw_file(&path));
    assert!(root.names("inbox/daz").is_empty(), "the request and the sender's marker are gone");
    assert!(!mb::withdraw_file(&path));
    assert!(!mb::claim(&path), "a withdrawn request cannot be claimed");
    assert!(root.names("inbox/daz").is_empty());
}

#[test]
fn a_package_nobody_took_is_set_aside() {
    // rule M20: out of the listeners' reach, for the user of the other program
    let root = Root::new();
    let manifest = root.join("pkg").join("manifest.json");
    let (id, path) = send(&root, "daz");
    let sent = mb::read_message(&path, "Request").unwrap();
    assert!(mb::set_aside(&root, "daz", &id, false));
    assert!(root.names("inbox/daz").is_empty(), "no listener finds it");
    assert_eq!(root.names("unsent/daz"), [format!("{id}.json")]);
    assert_eq!(mb::read_message(&root.join(format!("unsent/daz/{id}.json")), "Request").unwrap(), sent);
    assert!(!mb::set_aside(&root, "daz", &id, false), "gone from the inbox");
    assert!(root.names("inbox/daz").is_empty(), "no marker stays");

    // one a receiver has stays with it, unless that receiver is gone
    let (id, path) = send(&root, "daz");
    assert!(mb::claim(&path));
    assert!(!mb::set_aside(&root, "daz", &id, false));
    assert_eq!(root.names("inbox/daz"), [format!("{id}.claim"), format!("{id}.json")]);
    assert!(mb::set_aside(&root, "daz", &id, true));
    assert!(root.names("inbox/daz").is_empty());
    assert_eq!(root.names("unsent/daz").len(), 2);

    // both name the same package: written again, neither is offered; one that is being loaded stays
    let being_loaded = mb::unclaimed(&mb::unsent_box(&root, "daz"), None).remove(0);
    assert!(mb::claim(&being_loaded));
    assert_eq!(mb::forget_unsent(&root, "daz", &root.join("other").join("manifest.json")), 0);
    assert_eq!(mb::forget_unsent(&root, "daz", &manifest), 1);
    assert!(being_loaded.exists());
    mb::release(&being_loaded);
    assert!(root.names("unsent/daz").is_empty());
}

#[test]
fn a_marker_left_behind() {
    // rule M9: a program that ended between creating a marker and removing it keeps the request claimed (never run
    // twice)
    let root = Root::new();
    let (_, path) = send(&root, "daz");
    fs::write(mb::marker_path(&path), "").unwrap();
    assert!(pending(&root, "daz").is_empty());
    assert!(!mb::claim(&path));
    assert!(!mb::withdraw_file(&path));
    assert!(path.exists());
    // a marker without its request hides nothing
    let (_, other) = send(&root, "daz");
    fs::write(root.join("inbox/daz/20261205T000000-blender-gone.claim"), "").unwrap();
    assert_eq!(pending(&root, "daz"), [other]);
}

/// Runs `first` and `second` at the same moment on a fresh request, RACE_TRIALS times. Returns how many trials both and
/// how many neither won.
fn race(first: fn(&Path) -> bool, second: fn(&Path) -> bool) -> (usize, usize) {
    let root = Root::new();
    let inbox = mb::package_inbox(&root, "daz");
    fs::create_dir_all(&inbox).unwrap();
    let paths: Vec<PathBuf> = (0..RACE_TRIALS).map(|i| inbox.join(format!("20261205T000000-race-{i:05}.json"))).collect();
    for path in &paths {
        fs::write(path, "{}").unwrap();
    }
    let start = Barrier::new(2);
    let run = |op: fn(&Path) -> bool| {
        let (paths, start) = (&paths, &start);
        move || {
            let one = |path: &PathBuf| {
                start.wait();
                op(path)
            };
            paths.iter().map(one).collect::<Vec<bool>>()
        }
    };
    let (a, b) = scope(|s| {
        let (a, b) = (s.spawn(run(first)), s.spawn(run(second)));
        (a.join().unwrap(), b.join().unwrap())
    });
    let count = |both: bool| a.iter().zip(&b).filter(|(a, b)| **a == both && **b == both).count();
    (count(true), count(false))
}

#[test]
fn concurrent_claims_are_exclusive() {
    // rule M7
    assert_eq!(race(mb::claim, mb::claim), (0, 0), "two receivers at once: (both, neither)");
}

#[test]
fn claim_and_withdraw_are_exclusive() {
    // rules M7 and M9
    assert_eq!(race(mb::claim, mb::withdraw_file), (0, 0), "a receiver and a withdrawing sender: (both, neither)");
    // negative control: a claim that is not exclusive is seen
    let (both, _) = race(|path| fs::write(mb::marker_path(path), "").is_ok(), |_| true);
    assert_eq!(both, RACE_TRIALS);
}

#[test]
fn pending_order_age_and_names() {
    // rules M7 and M18: oldest first, by name when the time is the same; none older than a day; only plain files named
    // like a request
    let root = Root::new();
    let (old, new) = (send(&root, "daz").1, send(&root, "daz").1);
    set_age(&old, 100);
    set_age(&new, 10);
    let (_, claimed) = send(&root, "daz");
    assert!(mb::claim(&claimed));
    let inbox = mb::package_inbox(&root, "daz");
    for junk in ["x.json.tmp", "y.json.claimed", "z.claim", "bad name!.json", "notes.txt", "..json", ".json"] {
        fs::write(inbox.join(junk), "{}").unwrap();
    }
    fs::create_dir(inbox.join("20261205T000000-blender-adir.json")).unwrap();
    assert_eq!(pending(&root, "daz"), [old.clone(), new.clone()]);
    assert_eq!(mb::unclaimed(&inbox, Some(50.0)), std::slice::from_ref(&new));
    set_age(&old, 25 * 3600);
    assert_eq!(pending(&root, "daz"), std::slice::from_ref(&new));
    assert_eq!(mb::unclaimed(&inbox, None), [old.clone(), new.clone()], "without a limit");
    let time = fs::metadata(&new).unwrap().modified().unwrap();
    fs::OpenOptions::new().write(true).open(&old).unwrap().set_modified(time).unwrap();
    let mut by_name = [old, new];
    by_name.sort();
    assert_eq!(pending(&root, "daz"), by_name);
    assert!(pending(&root.join("missing"), "daz").is_empty());
}

#[cfg(windows)]
#[test]
fn hidden_files_are_no_requests() {
    // DAZ Script's folder listing leaves them out, so every receiver does
    use std::os::windows::fs::OpenOptionsExt;
    let root = Root::new();
    let (_, shown) = send(&root, "daz");
    let hidden = root.join("inbox/daz/20261205T000000-blender-hide.json");
    fs::OpenOptions::new().write(true).create_new(true).attributes(2).open(&hidden).unwrap();
    assert_eq!(pending(&root, "daz"), [shown]);
}

#[test]
fn presences_that_take_packages() {
    // rule M6: a sender looks for the action it wants; stale, unreadable and misnamed presences do not count
    let root = Root::new();
    let all = |app| pids(mb::package_listeners(&root, app, true));
    assert!(all("blender").is_empty());
    let packages = json!(["import_package"]);
    presence(&root, "blender", blender(), 1234, packages.clone(), 0.0);
    presence(&root, "daz", daz(), 99, json!(["run_tool", "import_package"]), 0.0);
    assert_eq!(all("blender"), [1234]);
    assert_eq!(all("daz"), [99]);
    // one that only takes packages is no target for a tool call, and the other way round
    assert!(mb::listeners(&root, "blender", false).is_empty());
    assert_eq!(pids(mb::listeners(&root, "daz", false)), [99]);
    presence(&root, "blender", blender(), 5, json!(["run_tool"]), 0.0);
    assert_eq!(all("blender"), [1234]);
    assert_eq!(pids(mb::listeners(&root, "blender", false)), [5]);
    // stale: ignored, and removed only when cleaning
    let stale = presence(&root, "blender", blender(), 1234, packages.clone(), 25.0);
    assert!(mb::package_listeners(&root, "blender", false).is_empty());
    assert!(stale.exists());
    assert!(all("blender").is_empty());
    assert!(!stale.exists());
    // unreadable, invalid and misnamed ones
    let folder = root.join("presence");
    fs::write(folder.join("blender-6.json"), "{").unwrap();
    fs::write(folder.join("blender-7.json"), r#"{"format": "ropeway-mailbox"}"#).unwrap();
    fs::create_dir(folder.join("blender-8.json")).unwrap();
    let fresh = presence(&root, "blender", blender(), 9, packages.clone(), 0.0);
    fs::copy(&fresh, folder.join("blender-10.json")).unwrap(); // another process's name
    fs::copy(&fresh, folder.join("blender-9-packages.json")).unwrap(); // a second listener's, before item 71
    presence(&root, "blender", daz(), 11, packages, 0.0); // another program
    assert_eq!(all("blender"), [9]);
}

#[test]
fn other_versions() {
    // Ferry plan item 11.1: the other end's plugin versions, named only when they differ from ours
    let of = |version: &str| json!({"program": {"plugin_version": version}});
    assert!(mb::other_versions(&[], "0.1.0").is_empty());
    assert!(mb::other_versions(&[of("0.1.0")], "0.1.0").is_empty());
    let found = [of("0.3.0"), of("0.1.0"), of("0.3.0")];
    assert_eq!(mb::other_versions(&found, "0.1.0"), ["0.3.0"]);
    assert_eq!(mb::other_versions(&found, "0.2.0"), ["0.1.0", "0.3.0"]);
}

#[test]
fn nothing_invalid_is_written() {
    // rule M3: the sender is checked before anything is written
    let root = Root::new();
    let refused = mb::send_package(&root, "daz", &root.join("pkg"), &json!({}), &json!({"app": "Blender"}));
    let error = refused.unwrap_err().to_string();
    assert!(error.starts_with("refusing to write an invalid Request: sender.app_version: missing"), "{error}");
    let refused = mb::send_package(&root, "daz", &root.join("pkg"), &json!([1]), &blender());
    assert!(refused.unwrap_err().to_string().contains("options"));
    // rule M5: a reply goes nowhere but into replies/
    let reply = mb::reply("../escape", IMPORT_PACKAGE, &daz(), 7, &Outcome::line(true, "x"), &[], 0.0);
    assert_eq!(mb::write_reply(&root, &reply).unwrap_err().to_string(), "not a request id: ../escape");
    assert_eq!(root.names(""), Vec::<String>::new());
}

#[test]
fn a_request_that_cannot_be_read() {
    let root = Root::new();
    let path = root.join("inbox/blender/20261205T000000-daz-0000.json");
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    // a sender from before this format: its folder is another one, but someone may point both at one folder
    fs::write(&path, r#"{"format": "dazblender-mailbox", "format_version": "0.2"}"#).unwrap();
    let error = |path: &Path| mb::read_message(path, "Request").unwrap_err().to_string();
    assert!(error(&path).starts_with(&format!("{}: invalid Request: format: ", path.display())), "{}", error(&path));
    fs::write(&path, "{").unwrap();
    assert!(error(&path).starts_with(&format!("{}: not UTF-8 JSON: ", path.display())));
    let missing = root.join("gone.json");
    assert!(error(&missing).starts_with(&format!("cannot read {}: ", missing.display())));
}
