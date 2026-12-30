// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! send_to_blender and send_to_daz: one call exports in one app and imports in the other (spec/SERVER.md S18).
//!
//! A fake Daz Studio and a fake Blender listen on one mailbox; their export and import tools record the requests they
//! get, so a composite call can be compared with the two separate calls it stands for.

mod common;

use common::harness::{AppOpts, BusyState, Handler, Harness, handler, is_error, names_in, ok, parsed, text, text_of, wait_for};
use dazblender_mailbox::listener::{Busy, Outcome};
use dazblender_mailbox::mailbox;
use serde_json::{Value, json};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const DAZ_PID: i64 = 4242;
const BLENDER_PID: i64 = 5252;
const MANIFEST: &str = "C:/exports/G9-1/manifest.json";

type Seen = Arc<Mutex<Vec<Value>>>;

/// A fake tool that keeps each request it gets, as read from its inbox, and answers `answer(call)`.
fn recorder(answer: Handler) -> (Handler, Seen) {
    let seen: Seen = Arc::default();
    let s = Arc::clone(&seen);
    let record = handler(move |call| {
        let inbox = call.root.join("inbox");
        let path = names_in(&inbox).into_iter().map(|b| inbox.join(b).join(format!("{}.json", call.id))).find(|p| p.is_file());
        let request = std::fs::read_to_string(path.expect("the request in its inbox")).unwrap();
        s.lock().unwrap().push(parsed(&request));
        answer(call)
    });
    (record, seen)
}

fn exported() -> Handler {
    handler(|_| {
        text(json!({"manifest": MANIFEST, "folder": &MANIFEST[..MANIFEST.len() - 14], "assets": 2,
            "next": "Blender: import_daz_package with this manifest"}).to_string())
    })
}

fn imported() -> Handler {
    handler(|_| text(json!({"objects": ["Genesis 9", "Genesis 9 Mesh"], "collection": "G9"}).to_string()))
}

fn failing(code: &'static str, message: &'static str) -> Handler {
    handler(move |_| Outcome::Error(code.into(), message.into()))
}

/// A fake tool answering `data` with the transfer's version `version`.
fn versioned(version: &'static str, data: Value) -> Handler {
    let mut answer = data;
    answer["bridge_version"] = json!(version);
    handler(move |_| text(answer.to_string()))
}

/// Two requests are the same but for their id and times (the deadline as far after its creation) and the sending
/// process, which the tests check on their own (`sender`).
fn same_request(a: &Value, b: &Value) -> bool {
    let span = |r: &Value| {
        let at = |k: &str| mailbox::parse_utc(r[k].as_str().unwrap()).unwrap();
        at("deadline") - at("created")
    };
    let strip = |r: &Value| {
        let mut r = r.as_object().unwrap().clone();
        for k in ["id", "created", "deadline", "sender_pid"] {
            r.shift_remove(k);
        }
        r
    };
    strip(a) == strip(b) && (span(a) - span(b)).abs() < 0.5
}

struct Send {
    daz: Harness,
    blender: Harness,
}

impl Send {
    fn new() -> Send {
        let daz = Harness::with(2.0, "daz", None);
        let blender = Harness::with(0.3, "blender", Some(&daz.root));
        Send { daz, blender }
    }

    /// The fake Daz Studio (`daz`'s tools, or the fake ones) and, with `blender`, the fake Blender.
    fn apps(&mut self, daz: Option<Vec<(&'static str, Handler)>>, blender: Option<Vec<(&'static str, Handler)>>, busy: Option<BusyState>) {
        self.daz.app(AppOpts { pid: DAZ_PID, tools: daz, ..Default::default() });
        if let Some(tools) = blender {
            self.blender.app(AppOpts { pid: BLENDER_PID, tools: Some(tools), app: "blender", busy, ..Default::default() });
        }
    }

    fn blender_app(&mut self, pid: i64, tools: Vec<(&'static str, Handler)>) {
        self.blender.app(AppOpts { pid, tools: Some(tools), app: "blender", ..Default::default() });
    }

    /// The process that sends the requests of a harness's server: ropeway.exe's own.
    fn senders(&self) -> (Value, Value) {
        (json!(self.daz.server.pid()), json!(self.blender.server.pid()))
    }

    fn wait_blender_busy(&self) {
        let busy = || mailbox::listeners(&self.daz.root, "blender", false).iter().all(|p| p["busy"] == true);
        wait_for(Duration::from_secs(3), busy); // the fake Blender's next tick writes busy into its presence
    }
}


fn seen(s: &Seen) -> Vec<Value> {
    s.lock().unwrap().clone()
}

#[test]
fn send_to_blender_is_the_two_calls() {
    // rule S18: the requests are those of the separate calls, word for word; one result for both steps
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    let (load, got) = recorder(imported());
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", load)]), None);
    let args = json!({"export": {"nodes": ["Genesis 9"], "animation": true}, "import": {"subdivision": false}});
    let r = t.daz.tool("send_to_blender", args.clone(), 1);
    assert!(ok(&r), "{}", text_of(&r));
    let data = parsed(&text_of(&r));
    assert_eq!(data["export"]["manifest"], MANIFEST);
    assert!(data["export"].get("next").is_none()); // the second step is done: no hint to do it by hand
    assert_eq!(data["import"]["collection"], "G9");
    assert_eq!(data["blender_pid"], BLENDER_PID);
    assert!(data.get("note").is_none()); // no versions to compare
    t.daz.tool("export_to_blender", args["export"].clone(), 2);
    t.blender.tool("import_daz_package", json!({"manifest": MANIFEST, "subdivision": false}), 3);
    let (sent, got) = (seen(&sent), seen(&got));
    assert_eq!((sent.len(), got.len()), (2, 2));
    assert!(same_request(&sent[0], &sent[1]), "{} {}", sent[0], sent[1]);
    assert!(same_request(&got[0], &got[1]), "{} {}", got[0], got[1]);
    // both steps come from the Daz server; the direct call to Blender from the Blender server
    let (daz, blender) = t.senders();
    let senders: Vec<&Value> = [&sent[0], &sent[1], &got[0], &got[1]].iter().map(|r| &r["sender_pid"]).collect();
    assert_eq!(senders, [&daz, &daz, &daz, &blender]);
    assert_eq!(got[0]["arguments"], json!({"manifest": MANIFEST, "subdivision": false}));
}

#[test]
fn send_to_daz_is_the_two_calls() {
    // rule S18, the other way
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    let (load, got) = recorder(imported());
    t.daz.app(AppOpts { pid: DAZ_PID, tools: Some(vec![("load_from_blender", load)]), ..Default::default() });
    t.blender_app(BLENDER_PID, vec![("export_to_daz", export)]);
    let args = json!({"export": {"object": "Genesis 9", "shape_keys": ["Smile"], "content_dir": "C:/Daz/Mine"},
        "import": {"figure": "Genesis9"}});
    let r = t.blender.tool("send_to_daz", args.clone(), 1);
    assert!(ok(&r), "{}", text_of(&r));
    assert_eq!(parsed(&text_of(&r))["daz_pid"], DAZ_PID);
    t.blender.tool("export_to_daz", args["export"].clone(), 2);
    t.daz.tool("load_from_blender", json!({"manifest": MANIFEST, "figure": "Genesis9"}), 3);
    let (sent, got) = (seen(&sent), seen(&got));
    assert!(same_request(&sent[0], &sent[1]), "{} {}", sent[0], sent[1]);
    assert!(same_request(&got[0], &got[1]), "{} {}", got[0], got[1]);
    let (daz, blender) = t.senders();
    let senders: Vec<&Value> = [&sent[0], &sent[1], &got[0], &got[1]].iter().map(|r| &r["sender_pid"]).collect();
    assert_eq!(senders, [&blender, &blender, &blender, &daz]);
}

#[test]
fn a_whole_send_says_what_a_pose_update_needs() {
    // rule S18: Blender knows a figure by the shape it was sent with, so the sliders and morphs of a whole send go
    // with every pose update after it; the result repeats them (root plan item 148)
    let mut t = Send::new();
    t.apps(Some(vec![("export_to_blender", exported())]), Some(vec![("import_daz_package", imported())]), None);
    for (key, export, later) in [
        ("sliders", json!({"nodes": ["Genesis 9"], "sliders": ["all"], "folder": "C:/exports/G9-1", "animation": true}),
            json!({"nodes": ["Genesis 9"], "update": "pose", "sliders": ["all"]})),
        ("morphs", json!({"morphs": ["Belly"], "active_morphs": true, "hd": true}),
            json!({"update": "pose", "morphs": ["Belly"], "active_morphs": true})),
    ] {
        let r = t.daz.tool("send_to_blender", json!({"export": export}), key);
        assert!(ok(&r), "{}", text_of(&r));
        let data = parsed(&text_of(&r));
        assert_eq!(data["pose_update"]["export"], later, "{key}");
        let said = data["pose_update"]["note"].as_str().unwrap();
        assert!(said.contains("sliders") && said.contains("Blender"), "{said}");
    }
    // nothing to repeat: a send without any, the defaults written out, and an update itself
    for (key, export) in [
        ("plain", json!({"nodes": ["Genesis 9"]})),
        ("defaults", json!({"active_morphs": false, "morphs": []})),
        ("update", json!({"update": "pose", "sliders": ["all"]})),
    ] {
        let r = t.daz.tool("send_to_blender", json!({"export": export}), key);
        assert!(ok(&r), "{}", text_of(&r));
        assert!(parsed(&text_of(&r)).get("pose_update").is_none(), "{key}");
    }
}

#[test]
fn send_to_daz_needs_no_arguments() {
    // rule S18: `export` may be left out: Blender's export_to_daz then sends what the user changed (rule B14)
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    let (load, got) = recorder(imported());
    t.daz.app(AppOpts { pid: DAZ_PID, tools: Some(vec![("load_from_blender", load)]), ..Default::default() });
    t.blender_app(BLENDER_PID, vec![("export_to_daz", export)]);
    let r = t.blender.tool("send_to_daz", json!({}), 1);
    assert!(ok(&r), "{}", text_of(&r));
    assert_eq!(seen(&sent)[0]["arguments"], json!({}));
    assert_eq!(seen(&got)[0]["arguments"], json!({"manifest": MANIFEST}));
    assert!(parsed(&text_of(&r)).get("pose_update").is_none());
}

#[test]
fn different_bridge_versions() {
    // rule S18: when both steps name the transfer's version and they differ, the result tells the user to install
    // both sides from one release
    let mut t = Send::new();
    t.apps(Some(vec![("export_to_blender", versioned("0.2.0", json!({"manifest": MANIFEST})))]),
        Some(vec![("import_daz_package", versioned("0.3.0", json!({"collection": "G9"})))]), None);
    let r = t.daz.tool("send_to_blender", json!({}), 1);
    assert!(ok(&r), "{}", text_of(&r));
    let note = parsed(&text_of(&r))["note"].as_str().unwrap().to_string();
    assert!(note.contains("0.2.0") && note.contains("0.3.0") && note.contains("Ropeway") && note.contains("同一个发布包"), "{note}");
}

#[test]
fn same_bridge_version_gives_no_note() {
    // rule S18: the same version on both sides adds nothing (the other way round, send_to_daz)
    let mut t = Send::new();
    t.daz.app(AppOpts { pid: DAZ_PID, tools: Some(vec![("load_from_blender", versioned("0.2.0", json!({"morphs": []})))]),
        ..Default::default() });
    t.blender_app(BLENDER_PID, vec![("export_to_daz", versioned("0.2.0", json!({"manifest": MANIFEST})))]);
    let r = t.blender.tool("send_to_daz", json!({"export": {"shape_keys": ["Smile"], "content_dir": "C:/Daz/Mine"}}), 1);
    assert!(ok(&r), "{}", text_of(&r));
    assert!(parsed(&text_of(&r)).get("note").is_none());
}

#[test]
fn the_other_app_is_checked_before_exporting() {
    // rule S18: no other app, several without a pid, a pid that is not listening, a busy one, one without the import
    // tool: refused before the first step, which never runs
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    t.apps(Some(vec![("export_to_blender", export)]), None, None);
    let (load, _got) = recorder(imported());
    for (words, extra) in [("没有找到正在监听的 Blender", json!({})), ("pid 7777", json!({"blender_pid": 7777}))] {
        let mut arguments = json!({"export": {}});
        arguments.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
        let r = t.daz.tool("send_to_blender", arguments, words);
        assert!(is_error(&r), "{}", text_of(&r));
        assert!(text_of(&r).contains(words) && text_of(&r).contains("没有导出"), "{}", text_of(&r));
    }
    t.blender_app(BLENDER_PID, vec![("import_daz_package", load.clone())]);
    t.blender_app(6262, vec![("import_daz_package", load)]);
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), "several");
    assert!(is_error(&r));
    assert!(text_of(&r).contains("blender_pid") && text_of(&r).contains(&BLENDER_PID.to_string()), "{}", text_of(&r));
    assert_eq!(seen(&sent), Vec::<Value>::new());
    let r = t.daz.tool("send_to_blender", json!({"export": {}, "blender_pid": 6262}), "chosen");
    assert!(ok(&r), "{}", text_of(&r));
    assert_eq!(parsed(&text_of(&r))["blender_pid"], 6262);
}

#[test]
fn busy_or_old_other_app() {
    // rule S18 (with M13 and S11): a busy Blender, or one whose plugin lacks the import tool
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", imported())]),
        Some(Arc::new(|| Busy::Plain)));
    t.wait_blender_busy();
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    assert!(text_of(&r).contains("正忙"));
    assert!(is_error(&r));
    t.blender_app(6262, vec![("get_app_info", imported())]);
    let r = t.daz.tool("send_to_blender", json!({"export": {}, "blender_pid": 6262}), 2);
    assert!(text_of(&r).contains("import_daz_package"));
    assert!(is_error(&r));
    assert_eq!(seen(&sent), Vec::<Value>::new());
}

#[test]
fn busy_other_app_says_why() {
    // rule S18 (with M13): the other app's busy_reason is in the refusal, and nothing is exported
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    let reason = json!({"kind": "modal_operator", "operator": "WM_OT_open_mainfile"});
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", imported())]),
        Some(Arc::new(move || Busy::Reason(reason.clone()))));
    t.wait_blender_busy();
    let r = text_of(&t.daz.tool("send_to_blender", json!({"export": {}}), 1));
    for words in ["Blender（pid 5252） 正忙", "\"WM_OT_open_mainfile\"", "在 Blender 里完成或取消", "没有导出"] {
        assert!(r.contains(words), "{words}: {r}");
    }
    assert_eq!(seen(&sent), Vec::<Value>::new());
}

#[test]
fn arguments_are_checked_against_the_tools() {
    // rule S18 (with S10): each group by its own tool's schema, named export.<key> / import.<key>; nothing sent
    let mut t = Send::new();
    let (export, sent) = recorder(exported());
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", imported())]), None);
    let r = t.daz.tool("send_to_blender", json!({"export": {"nodes": "Genesis 9", "colour": 1},
        "import": {"subdivision": "yes"}}), 1);
    assert!(is_error(&r));
    for words in ["export.nodes", "export.colour", "import.subdivision"] {
        assert!(text_of(&r).contains(words), "{words}");
    }
    let r = t.daz.tool("send_to_blender", json!({"export": {}, "import": {"manifest": "C:/x"}}), 2);
    assert!(text_of(&r).contains("import.manifest")); // the server fills it in from the first step
    assert_eq!(seen(&sent), Vec::<Value>::new());
}

#[test]
fn a_failed_step() {
    // rule S18: the first step fails: nothing goes to Blender; the second fails: the package and how to retry
    let mut t = Send::new();
    let (load, got) = recorder(imported());
    t.apps(Some(vec![("export_to_blender", failing("failed", "Ropeway's Daz scripts are missing"))]),
        Some(vec![("import_daz_package", load)]), None);
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    assert!(is_error(&r));
    assert!(text_of(&r).contains("第一步"));
    assert!(text_of(&r).contains("Ropeway's Daz scripts are missing"));
    assert_eq!(seen(&got), Vec::<Value>::new());
    t.daz.app(AppOpts { pid: 4343, tools: Some(vec![("export_to_blender", exported())]), ..Default::default() });
    assert!(ok(&t.daz.tool("use_instance", json!({"pid": 4343}), "use")));
    t.blender_app(6262, vec![("import_daz_package", failing("failed", "not in Object Mode"))]);
    let r = t.daz.tool("send_to_blender", json!({"export": {}, "blender_pid": 6262}), 2);
    assert!(is_error(&r));
    for words in ["第二步", "not in Object Mode", MANIFEST, "import_daz_package"] {
        assert!(text_of(&r).contains(words), "{words}: {}", text_of(&r));
    }
}

#[test]
fn a_dialog_that_comes_up_between_the_steps() {
    // rule S18 (with M13): Blender free before the export and at a dialog after it: the package is there, so the answer
    // must not end as the check before the first step does
    let mut t = Send::new();
    let up = Arc::new(Mutex::new(false));
    let (u, root) = (Arc::clone(&up), t.daz.root.clone());
    let answer = exported();
    let export = handler(move |call| {
        *u.lock().unwrap() = true;
        let busy = || mailbox::listeners(&root, "blender", false).iter().all(|p| p["busy"] == true);
        assert!(wait_for(Duration::from_secs(3), busy));
        answer(call)
    });
    let (load, got) = recorder(imported());
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", load)]),
        Some(Arc::new(move || if *up.lock().unwrap() { Busy::Reason(json!({"kind": "dialog"})) } else { Busy::Free })));
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    assert!(is_error(&r));
    for words in ["第二步 import_daz_package 失败", "对话框", "没有执行", "第一步 export_to_blender 已完成", MANIFEST] {
        assert!(text_of(&r).contains(words), "{words}: {}", text_of(&r));
    }
    assert!(!text_of(&r).contains("没有导出"), "{}", text_of(&r));
    assert_eq!(seen(&got), Vec::<Value>::new());
}

#[test]
fn a_blender_busy_for_a_moment_gets_the_package() {
    // rule S18 (with M13): what passes by itself is waited for before anything is exported, too
    let mut t = Send::new();
    let t0 = std::time::Instant::now();
    let busy = move || if t0.elapsed() < Duration::from_millis(1200) { Busy::Reason(json!({"kind": "progress"})) } else { Busy::Free };
    let (export, sent) = recorder(exported());
    t.apps(Some(vec![("export_to_blender", export)]), Some(vec![("import_daz_package", imported())]), Some(Arc::new(busy)));
    t.wait_blender_busy();
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    assert!(ok(&r), "{}", text_of(&r));
    assert_eq!(seen(&sent).len(), 1);
}

#[test]
fn a_long_send_becomes_a_job() {
    // rule S18 with S17: a send still running after detach_s is answered with a job; wait_for_job gives the result of
    // both steps
    let mut t = Send::new();
    let answer = imported();
    let slow = handler(move |call| {
        std::thread::sleep(Duration::from_secs(1));
        answer(call)
    });
    t.apps(Some(vec![("export_to_blender", exported())]), Some(vec![("import_daz_package", slow)]), None);
    t.daz.server.set_detach_s(0.3);
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    let running = parsed(&text_of(&r));
    assert_eq!((&running["status"], &running["tool"]), (&json!("running"), &json!("send_to_blender")), "{running}");
    let r = t.daz.tool("wait_for_job", json!({"job": running["job"], "wait_s": 5}), 2);
    assert!(ok(&r), "{}", text_of(&r));
    let data = parsed(&text_of(&r));
    assert_eq!((&data["export"]["manifest"], &data["import"]["collection"], &data["blender_pid"]),
        (&json!(MANIFEST), &json!("G9"), &json!(BLENDER_PID)));
}

#[test]
fn an_export_without_a_manifest() {
    // rule S18: the first step's result must name the package
    let mut t = Send::new();
    t.apps(Some(vec![("export_to_blender", handler(|_| text("done")))]), Some(vec![("import_daz_package", imported())]), None);
    let r = t.daz.tool("send_to_blender", json!({"export": {}}), 1);
    assert!(is_error(&r));
    assert!(text_of(&r).contains("manifest"));
}
