// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! A listener used as the Daz Studio plugins use it: `keep`, `set_busy`, `next` and `finish` (spec/MAILBOX.md).

mod common;

use common::{Root, blender, daz, set_age, until};
use dazblender_mailbox::listener::{Busy, Listener, Note, Outcome, Serves, Taken};
use dazblender_mailbox::mailbox::{self as mb};
use dazblender_mailbox::records;
use serde_json::{Value, json};
use std::fs;
use std::path::Path;
use std::time::{Duration, Instant};

const PID: i64 = 4242;

fn server() -> Value {
    json!({"app": "DazBlenderMCP", "app_version": "0.2.0", "plugin_version": "0.2.0"})
}

fn tools(root: &Path) -> Listener {
    Listener::new(root, "daz", daz(), &["render_image".into(), "get_app_info".into()], PID).unwrap()
}

fn packages(root: &Path) -> Listener {
    let serves = Serves { tools: None, packages: true, part: Some("packages".into()) };
    Listener::serving(root, "daz", daz(), serves, PID).unwrap()
}

/// A listener whose first presence is on disk.
fn kept(listener: Listener) -> Listener {
    listener.keep().unwrap();
    until("the first presence", || listener.is_written());
    listener
}

fn call(root: &Path, tool: &str, arguments: Value, timeout_s: f64) -> String {
    let request = mb::send(root, "daz", PID, tool, &arguments, &server(), timeout_s).unwrap();
    request["id"].as_str().unwrap().to_string()
}

fn text(text: &str) -> Outcome {
    Outcome::Content(json!([{"type": "text", "text": text}]))
}

fn reply(root: &Root, id: &str) -> Value {
    mb::read_reply(root, id).unwrap().unwrap_or_else(|| panic!("no reply to {id}"))
}

fn presence(root: &Root) -> Value {
    mb::read_message(&mb::presence_path(root, "daz", PID), "Presence").unwrap()
}

fn next(listener: &Listener) -> Taken {
    listener.next().expect("a request to run")
}

#[test]
fn a_tool_call_from_start_to_stop() {
    // rules M6, M7, M11, M13
    let root = Root::new();
    let listener = tools(&root);
    assert!(!listener.is_written());
    let listener = kept(listener);
    assert_eq!(root.names("presence"), ["daz-4242.json"], "no .tmp left");
    let p = presence(&root);
    assert_eq!((&p["busy"], &p["busy_reason"], &p["pid"]), (&json!(false), &Value::Null, &json!(PID)));
    assert_eq!((&p["actions"], &p["tools"]), (&json!(["run_tool"]), &json!(["get_app_info", "render_image"])));
    assert!(listener.next().is_none());

    let id = call(&root, "render_image", json!({"z": 1, "a": 2.0}), 30.0);
    let taken = next(&listener);
    assert_eq!((taken.id.as_str(), taken.action), (id.as_str(), "run_tool"));
    assert_eq!(taken.request["arguments"].to_string(), r#"{"z":1,"a":2.0}"#, "as the client wrote them");
    assert_eq!(root.names("inbox/daz-4242"), [format!("{id}.claim"), format!("{id}.json")], "until it is answered");
    until("busy with the tool", || presence(&root)["busy_reason"] == json!({"kind": "tool", "tool": "render_image"}));
    assert!(listener.next().is_none(), "nothing else waits");

    listener.settle(Busy::Free);
    assert_eq!(presence(&root)["busy"], false, "before the reply");
    listener.finish(&taken, Some(&text("done")), &[]).unwrap();
    let r = reply(&root, &id);
    assert_eq!((&r["ok"], &r["content"][0]["text"], &r["pid"]), (&json!(true), &json!("done"), &json!(PID)));
    assert_eq!(root.names("inbox/daz-4242"), Vec::<String>::new());
    listener.stop();
    assert_eq!((root.names("presence"), root.names("inbox")), (vec![], vec![]), "the presence and the empty inbox");
    assert_eq!(listener.take_note(), None);
}

#[test]
fn an_inbox_with_a_request_stays() {
    // rule M6: only an empty inbox goes with the presence
    let root = Root::new();
    let listener = kept(tools(&root));
    let id = call(&root, "get_app_info", json!({}), 30.0);
    listener.stop();
    assert_eq!(root.names("inbox/daz-4242"), [format!("{id}.json")]);
    assert!(root.names("presence").is_empty());
}

#[test]
fn why_the_program_is_busy() {
    // rules M6 and M13: written when it changes, cut to the limits; a program that is not busy gives no reason
    let root = Root::new();
    let listener = kept(tools(&root));
    let dialog = json!({"kind": "dialog", "title": "Missing Files", "text": "x".repeat(600), "buttons": ["Yes", "No"],
        "class": "DzMessageBox"});
    let t0 = Instant::now();
    listener.settle(Busy::Reason(dialog.clone()));
    assert!(t0.elapsed() < Duration::from_secs(1), "at once, not at the next refresh");
    let p = presence(&root);
    let expected = json!({"kind": "dialog", "title": "Missing Files", "text": format!("{}…", "x".repeat(499)),
        "buttons": ["Yes", "No"]});
    assert_eq!((&p["busy"], &p["busy_reason"]), (&json!(true), &expected));
    listener.set_busy(Busy::Reason(dialog)); // the same again: nothing to write
    std::thread::sleep(Duration::from_millis(50));
    assert_eq!(presence(&root)["updated"], p["updated"]);
    listener.settle(Busy::Plain);
    assert_eq!((&presence(&root)["busy"], &presence(&root)["busy_reason"]), (&json!(true), &Value::Null));
    listener.settle(Busy::Free);
    assert_eq!((&presence(&root)["busy"], &presence(&root)["busy_reason"]), (&json!(false), &Value::Null));
}

#[test]
fn the_presence_stays_fresh_by_itself() {
    // rule M6: rewritten at least every 5 s while the host does nothing
    let root = Root::new();
    let listener = kept(tools(&root));
    let first = mb::parse_utc(presence(&root)["updated"].as_str().unwrap()).unwrap();
    std::thread::sleep(Duration::from_millis(5300));
    let second = mb::parse_utc(presence(&root)["updated"].as_str().unwrap()).unwrap();
    assert!((4.5..=5.2).contains(&(second - first)), "{}", second - first);
    drop(listener); // a host that forgets to stop leaves no thread and no presence
    assert!(root.names("presence").is_empty());
}

#[test]
fn a_presence_that_cannot_be_written() {
    // told once, not at every try, and written once it can be
    let root = Root::new();
    fs::write(root.join("presence"), "a file where the folder should be").unwrap();
    let listener = tools(&root);
    listener.keep().unwrap();
    std::thread::sleep(Duration::from_millis(500));
    assert!(!listener.is_written());
    let Some(Note { warning: true, text }) = listener.take_note() else { panic!("no warning") };
    assert!(text.starts_with("cannot write "), "{text}");
    assert_eq!(listener.take_note(), None);
    fs::remove_file(root.join("presence")).unwrap();
    until("the presence", || listener.is_written());
}

#[test]
fn requests_the_host_never_sees() {
    // rules M4, M10, M11 and M15: unreadable, misnamed, unknown or misplaced ones are answered, expired ones dropped
    let root = Root::new();
    let listener = kept(tools(&root));
    let inbox = root.join("inbox/daz-4242");
    let gone = call(&root, "get_app_info", json!({}), -1.0);
    let unknown = call(&root, "format_disk", json!({}), 30.0);
    fs::write(inbox.join("broken.json"), "{").unwrap();
    let other = call(&root, "get_app_info", json!({}), 30.0);
    fs::rename(inbox.join(format!("{other}.json")), inbox.join("renamed.json")).unwrap();
    let package = mb::send_package(&root, "daz", &root.join("pkg"), &json!({}), &blender()).unwrap();
    let moved = package["id"].as_str().unwrap();
    fs::rename(root.join(format!("inbox/daz/{moved}.json")), inbox.join(format!("{moved}.json"))).unwrap();
    let good = call(&root, "get_app_info", json!({}), 30.0);
    set_age(&inbox.join(format!("{good}.json")), 0); // the newest: the others come first
    let taken = next(&listener);
    assert_eq!(taken.id, good);
    listener.finish(&taken, Some(&text("ok")), &[]).unwrap();
    assert_eq!(mb::read_reply(&root, &gone).unwrap(), None);
    let error = |id: &str| reply(&root, id)["error"].clone();
    assert_eq!(error(&unknown), json!({"code": "unknown_tool", "message": "unknown tool \"format_disk\""}));
    assert_eq!(error("broken")["code"], "internal");
    assert!(error("broken")["message"].as_str().unwrap().starts_with("unreadable request: "));
    assert_eq!(error("renamed"), json!({"code": "internal", "message": "the request id does not match its file name"}));
    let misplaced = "a request for \"import_package\" in the inbox for run_tool";
    assert_eq!(error(moved), json!({"code": "internal", "message": misplaced}));
    assert_eq!(root.names("inbox/daz-4242"), Vec::<String>::new());
    let dropped = Note { warning: false, text: format!("request {gone} (get_app_info) dropped: its deadline passed") };
    assert_eq!(listener.take_note(), Some(dropped));
    assert_eq!(listener.take_note(), None);
}

#[test]
fn results_of_tool_scripts() {
    // rules M12 and M15: what a script wrote becomes a reply, its image files checked, its error codes only its own
    let root = Root::new();
    let listener = kept(tools(&root));
    call(&root, "render_image", json!({}), 30.0);
    let taken = next(&listener);
    let results = mb::results_dir(&root, &taken.id);
    fs::create_dir_all(&results).unwrap();
    fs::write(results.join("a.png"), "x").unwrap();
    let of = |result: Value| listener.outcome_of(&taken, &result);
    let image = json!({"type": "image", "file": "a.png", "mime_type": "image/png"});
    let content = json!([{"type": "text", "text": "ä中", "more": 1}, image]);
    assert_eq!(of(json!({"ok": true, "content": content})),
        Outcome::Content(json!([{"type": "text", "text": "ä中"}, image])), "known fields only");
    let invalid = |why: &str| Outcome::Error("internal".into(), format!("the tool returned an invalid result: {why}"));
    assert_eq!(of(json!({"ok": true})), invalid("content is not an array"));
    let block = "content block 1 is not a text block or an image file in the results folder";
    for bad in [
        json!({"type": "image", "file": "b.png", "mime_type": "image/png"}), // missing
        json!({"type": "image", "file": "../a.png", "mime_type": "image/png"}),
        json!({"type": "image", "file": "a.png", "mime_type": "image/gif"}),
        json!({"type": "text"}),
        json!(3),
    ] {
        assert_eq!(of(json!({"ok": true, "content": [{"type": "text", "text": ""}, bad]})), invalid(block), "{bad}");
    }
    let failed = |code: &str, message: &str| Outcome::Error(code.into(), message.into());
    let error = |code: &str, message: &str| of(json!({"ok": false, "error": {"code": code, "message": message}}));
    for code in ["invalid_arguments", "disabled", "busy", "failed"] {
        assert_eq!(error(code, "m"), failed(code, "m"));
    }
    assert_eq!(error("internal", "m"), failed("failed", "m"), "the mailbox's own code");
    assert_eq!(error("failed", ""), failed("failed", "the tool failed without a message"));
    assert_eq!(of(Value::Null), failed("failed", "the tool failed without a message"));
    // the results folder stays for the server when there is something in it, else it goes
    listener.finish(&taken, Some(&of(json!({"ok": true, "content": [image]}))), &[]).unwrap();
    assert_eq!(root.names("results"), std::slice::from_ref(&taken.id));
    call(&root, "render_image", json!({}), 30.0);
    let empty = next(&listener);
    fs::create_dir_all(mb::results_dir(&root, &empty.id)).unwrap();
    listener.finish(&empty, Some(&text("")), &[]).unwrap();
    assert_eq!(root.names("results"), std::slice::from_ref(&taken.id));
}

#[test]
fn a_listener_for_packages_only() {
    // rules M4, M6, M13 and M18: its presence has a name of its own; it takes what waits for any instance
    let root = Root::new();
    let both = kept(tools(&root)); // the other listener of the same process
    let listener = kept(packages(&root));
    assert_eq!(root.names("presence"), ["daz-4242-packages.json", "daz-4242.json"]);
    let p = root.json("presence/daz-4242-packages.json");
    assert_eq!((&p["actions"], &p["tools"], &p["busy"]), (&json!(["import_package"]), &json!([]), &json!(false)));
    assert_eq!(records::validate(&p, "Presence", true), Vec::<String>::new());
    listener.settle(Busy::Reason(json!({"kind": "render"}))); // no tools: packages wait without a limit
    assert_eq!(root.json("presence/daz-4242-packages.json")["busy"], false);

    let request = mb::send_package(&root, "daz", &root.join("pkg"), &json!({"pose": false}), &blender()).unwrap();
    assert!(both.next().is_none(), "not a tool call");
    let taken = next(&listener);
    assert_eq!((taken.action, &taken.request), ("import_package", &request));
    assert_eq!(taken.path, root.join("inbox").join("daz").join(format!("{}.json", taken.id)));
    listener.finish(&taken, Some(&Outcome::line(true, "Daz Studio loaded it")), &["w".into()]).unwrap();
    let r = reply(&root, &taken.id);
    assert_eq!((&r["action"], &r["warnings"], mb::reply_text(&r).as_str()), (&json!("import_package"), &json!(["w"]), "Daz Studio loaded it"));

    // one the host's script answered itself: nothing is written, and nothing left behind
    let request = mb::send_package(&root, "daz", &root.join("pkg"), &json!({}), &blender()).unwrap();
    let taken = next(&listener);
    listener.finish(&taken, None, &[]).unwrap();
    assert_eq!(mb::read_reply(&root, request["id"].as_str().unwrap()).unwrap(), None);
    assert_eq!(root.names("inbox/daz"), Vec::<String>::new());

    listener.stop();
    assert_eq!(root.names("presence"), ["daz-4242.json"], "each removes its own");
    assert_eq!(root.names("inbox"), ["daz", "daz-4242"], "the shared inbox stays");
}

#[test]
fn old_packages_are_left_alone() {
    // rule M18: a request older than a day is not taken; M14 removes it later
    let root = Root::new();
    let listener = kept(packages(&root));
    let request = mb::send_package(&root, "daz", &root.join("pkg"), &json!({}), &blender()).unwrap();
    let path = root.join(format!("inbox/daz/{}.json", request["id"].as_str().unwrap()));
    set_age(&path, 24 * 3600 + 60);
    assert!(listener.next().is_none());
    set_age(&path, 24 * 3600 - 60);
    assert_eq!(next(&listener).path, path);
}

#[test]
fn leftovers_go_when_it_starts() {
    // rule M14
    let root = Root::new();
    fs::create_dir_all(root.join("replies")).unwrap();
    fs::write(root.join("replies/old.json"), "{}").unwrap();
    set_age(&root.join("replies/old.json"), 3 * 3600);
    let _listener = kept(packages(&root));
    assert_eq!(root.names("replies"), Vec::<String>::new());
}
