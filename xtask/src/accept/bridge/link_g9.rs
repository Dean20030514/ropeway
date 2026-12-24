// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check link-g9 <Daz run folder>` (plan item 7): checks a tests/daz/link_g9.dsa run against what
//! tests/blender/link_g9.py expected; `accept link` starts it through daz-run --then-check. (was
//! tests/daz/check_link_g9.py)
//!
//! Per Blender version (5.2, 5.3):
//!   - Send to Blender reached a listening Blender, which imported the figure and replied (first round through the
//!     module: state "replied"; second round through the menu script; with job "quick" both rounds through the menu
//!     script's one-click way, plan item 12.1); nothing is left in Blender's inbox and no reply to Daz is left over;
//!   - the package lists the two content directories of the run the test gave (plan item 12.2), and Blender, with its
//!     content directory preference empty, saved the morph and pose into the first that exists;
//!   - Blender's Send to Daz left one request for Daz; Load from Blender (menu script, no dialog) claimed it, loaded it
//!     and replied ok; with job "plugin" the Ropeway plugin did that and the test script ran no Load from
//!     Blender;
//!   - what Daz shows, as in plan item 4 (`load-g9`): the morph's deltas, slider and one modifier, every bone of the
//!     pose, every preset channel reached, the only warning the "not a Daz content directory" one.
//!
//! Once: the instance's default mailbox is the test mailbox (ROPEWAY_MAILBOX from daz-run), its two old names say the
//! same and ROPEWAY_LISTEN is 0 unless the plugin is to listen, and without those the default would be in the user's
//! folder, found with and without USERPROFILE; the plugin is listed by Daz and has exactly one valid presence, which
//! offers packages and tool calls (job "plugin"), or none at all (otherwise); with nobody listening or only a stale
//! presence nothing is written ("not_listening"); a presence that never claims gets its request withdrawn; nothing
//! pending loads nothing; DAZ Script's claim marker is exclusive (a second claim and a withdrawal of a claimed request
//! fail, a withdrawn request cannot be claimed, nothing is left behind); a request older than a day and a file with
//! another name stay untouched; no content directory of Daz is under work/ (except job "content", the release's
//! content folder that installed mode maps for the session); nothing was written into the user's libraries. With job
//! "quick": the plugin's "Send to Blender" action is in the Bridges group under &File/Send To, and dbb_link.js
//! quietSend() lets the report dialog go only when the export and Blender's import went through without a warning from
//! the same release.

use super::load_g9::{libraries_untouched, morph_checks, one_modifier, only_the_content_directory_warning, pose_checks};
use super::{Checks, file_name, items, norm, read, run_folder, text, work};
use crate::live::{at, py_eq, py_sorted, truthy};
use dazblender_mailbox::{mailbox::reply_text, records};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::path::Path;

/// daz/plugin/CMakeLists.txt project(VERSION); build-release checks that every place agrees.
pub const PLUGIN_VERSION: &str = "0.5.0";

fn is_true(v: &Value) -> bool {
    *v == true
}

/// The file a request or its reply has in the mailbox.
fn file_of(request: &Value) -> String {
    format!("{}.json", text(at(request, "id")))
}

/// Round `k` against what its Blender expected; the tag of that Blender ("52").
fn check_round(c: &mut Checks, k: usize, rounds: &[Value], meas: &Value, out: &Path, plugin: bool, quick: bool) -> String {
    let rec = &rounds[k];
    let version: Vec<&str> = text(&rec["blender"]["version"]).split('.').take(2).collect();
    let tag = Some(version.concat()).filter(|t| !t.is_empty()).unwrap_or_else(|| format!("r{k}"));
    let p = format!("{tag}_");
    c.info(format!("{p}blender"), rec["blender"].clone());
    let path = out.join(&tag).join("expected.json");
    if !c.check(format!("{p}expected_written"), path.is_file()) {
        return tag;
    }
    let expected = read(&path);
    let request_id = text(at(&expected, "request_id"));

    // Daz -> Blender
    c.check(format!("{p}exported"), is_true(&rec["exported"]));
    if quick {
        // the one-click item's way (plan item 12.1); a dialog would have closed Daz before result.json
        c.info(format!("{p}quick_send"), json!({"execute": rec["quickSend"], "folder": rec["folder"], "ms": rec["sendMs"]}));
        c.check(format!("{p}quick_send"), rec["quickSend"] == "true");
    } else if k == 0 {
        let (send, reply) = (&rec["send"], &rec["send"]["reply"]);
        c.info(format!("{p}send"), json!({"state": send["state"], "message": reply_text(reply), "ms": rec["sendMs"]}));
        c.check(format!("{p}send_replied"), send["state"] == "replied" && is_true(&reply["ok"])
            && reply_text(reply).contains("imported"));
    } else {
        c.info(format!("{p}menu_send"), json!({"execute": rec["menuSend"], "ms": rec["sendMs"]}));
        c.check(format!("{p}menu_send"), rec["menuSend"] == "true");
    }
    // plan item 12.2: the package lists the run's folders (a missing one, then Blender's), and Blender, its preference
    // empty, saved into the first that exists
    let dirs = items(&rec["contentDirs"]);
    let saved_into = &expected["content"];
    c.info(format!("{p}content_dirs"), json!({"listed": rec["listedDirs"], "blender_saved_into": saved_into}));
    let work = work();
    c.check(format!("{p}content_dirs_listed"), dirs.len() == 2 && rec["listedDirs"] == rec["contentDirs"]
        && dirs.iter().all(|d| norm(text(d)).starts_with(&work)));
    c.check(format!("{p}saved_into_first_existing"), dirs.len() == 2 && norm(text(saved_into)) == norm(text(&dirs[1]))
        && expected["content_from"] == "package");
    c.check(format!("{p}blender_inbox_empty"), rec["toBlenderLeft"] == json!([]));
    let earlier: BTreeSet<String> = rounds[..k].iter().map(|r| &r["request"]).filter(|r| truthy(r)).map(file_of).collect();
    c.check(format!("{p}blender_reply_taken"), rec["repliesLeft"].is_array()
        && items(&rec["repliesLeft"]).iter().all(|n| earlier.contains(text(n))));

    // Blender -> Daz
    let request = &rec["request"];
    c.check(format!("{p}request_from_blender"), text(&request["id"]) == request_id
        && norm(text(&request["manifest"])) == norm(text(at(&expected, "manifest"))));
    let reply = &rec["reply"];
    c.info(format!("{p}daz_reply"), json!({"ok": reply["ok"], "message": reply_text(reply), "seconds": reply["seconds"]}));
    c.info(format!("{p}load_ms"), rec["loadMs"].clone());
    // Blender's Send to Daz: answered at once by the plugin ("loaded"), or left waiting for Load from Blender
    c.info(format!("{p}send_state"), expected["send_state"].clone());
    c.check(format!("{p}send_state"), expected["send_state"] == if plugin { "loaded" } else { "pending" });
    if plugin {
        // the plugin loaded it: this script never ran Load from Blender (its log lines: `accept link`)
        c.check(format!("{p}not_loaded_by_test"), rec.get("menuExecute").is_none());
    } else {
        c.check(format!("{p}menu_load"), rec["menuExecute"] == "true");
    }
    let key = at(&expected, "morph");
    c.check(format!("{p}daz_replied"), is_true(&reply["ok"]) && text(&reply["id"]) == request_id
        && reply_text(reply).contains(text(at(key, "label"))));
    c.check(format!("{p}daz_inbox_cleared"), rec["toDazLeft"].is_array()
        && !items(&rec["toDazLeft"]).iter().any(|n| text(n).starts_with(request_id)));

    // what Daz shows (plan item 4's criteria)
    let Some(vertices) = morph_checks(c, &p, rec, meas, key) else { return tag };
    c.check(format!("{p}one_modifier"), one_modifier(rec, key, vertices));
    pose_checks(c, &p, rec, meas, at(at(&expected, "pose"), "bones"));
    c.info(format!("{p}warnings"), json!(items(&reply["warnings"])));
    c.check(format!("{p}warnings"), only_the_content_directory_warning(&reply["warnings"]));
    tag
}

/// Plan item 12.1: the plugin's one-click item, and when the report dialog is left out.
fn check_quick(c: &mut Checks, info: &Value) {
    let action = &info["quickAction"];
    c.info("quick_action", action.clone());
    c.check("quick_action",
        py_eq(action, &json!({"text": "Send to Blender", "group": "Bridges", "menu": "&File/Send To"})));
    let quiet = info["quietSend"].as_object().cloned().unwrap_or_default();
    c.check("quiet_only_when_all_went_through", quiet.get("good").is_some_and(is_true) && quiet.len() == 9
        && quiet.iter().all(|(case, v)| case == "good" || *v == false));
    c.info("quiet_send", quiet);
}

/// DAZ Script's claim: one marker, exclusive; withdrawal by the same marker; nothing left behind.
fn exclusive_claim(cm: &Value) -> bool {
    let id = items(&cm["ids"]).first().map_or("?", |v| text(v));
    let files = json!([format!("{id}.claim"), format!("{id}.json")]);
    is_true(&cm["first"]) && cm["second"].is_null() && cm["whileClaimed"] == files && is_true(&cm["hidden"])
        && is_true(&cm["claimedCounts"]) && cm["withdrawClaimed"] == false && cm["afterFinish"] == json!([])
        && cm["unclaimedCounts"] == false && is_true(&cm["withdrawUnclaimed"]) && cm["claimWithdrawn"].is_null()
        && cm["left"] == json!([])
}

/// A dict that is there, {} for anything Python calls false.
fn dict(v: &Value) -> Value {
    if truthy(v) { v.clone() } else { json!({}) }
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (result, measured, job) =
        (read(run.join("result.json")), read(run.join("measured.json")), read(run.join("job.json")));
    let mut c = Checks::default();
    c.check("daz_steps", truthy(at(&result, "ok")));
    if truthy(at(&result, "errors")) {
        c.info("errors", result["errors"].clone());
    }
    c.info("timings_ms", result["timings"].clone());
    let (plugin, quick) = (truthy(&job["plugin"]), truthy(&job["quick"]));
    c.info("plugin_mode", plugin);
    c.info("quick_mode", quick);
    let (info, rounds) = (at(&result, "info"), items(&result["rounds"]));
    let out = Path::new(text(at(&job, "out")));
    let mut tags: Vec<String> = (0..rounds.len())
        .map(|k| check_round(&mut c, k, rounds, &measured["rounds"][k], out, plugin, quick))
        .collect();
    tags.sort();
    c.check("both_blenders", tags == ["52", "53"]);
    if quick {
        check_quick(&mut c, info);
    }

    // the plugin: listed by Daz, and announcing itself in the test mailbox only when the job wants it
    let listed = dict(&info["plugin"]);
    let presence = items(&listed["presence"]);
    if plugin {
        c.check("plugin_loaded", text(&listed["version"]).starts_with(PLUGIN_VERSION));
        c.check("plugin_presence", matches!(presence, [one] if records::validate(one, "Presence", true).is_empty()
            && py_eq(&one["program"], &json!({"app": "DAZ Studio", "app_version": one["program"]["app_version"],
                "plugin_version": PLUGIN_VERSION}))
            && one["actions"] == json!(["run_tool", "import_package"]) && one["busy"] == false
            && !items(&one["tools"]).is_empty()));
    } else {
        c.check("plugin_silent", presence.is_empty());
    }
    c.info("plugin", listed.clone());

    // daz-run points ROPEWAY_MAILBOX at the test mailbox, so the instance's default is never the user's
    let paths = dict(&info["paths"]);
    let path = |name: &str| norm(text(&paths[name]));
    let mailbox = norm(text(at(&job, "mailbox")));
    c.check("default_is_test_mailbox", truthy(&paths["envMailbox"])
        && ["envMailbox", "defaultRoot", "root"].iter().all(|name| path(name) == mailbox));
    // and keeps every plugin that is installed off the user's mailbox, by the old names too
    c.check("old_names_are_test_mailbox", items(&paths["envOldMailboxes"]).len() == 2
        && items(&paths["envOldMailboxes"]).iter().all(|m| norm(text(m)) == mailbox));
    // the plugin listens only when the job wants it
    let listen = if plugin { Value::Null } else { json!("0") };
    c.check("listens_as_asked", [&paths["envListen"], &paths["envDbmcpListen"]].iter().all(|v| **v == listen));
    // without them the default is in the user's folder (spec/MAILBOX.md M1), which Daz also knows without USERPROFILE
    c.check("fallback_in_home", truthy(&paths["envHome"]) && path("homePath") == path("envHome")
        && path("homeRoot") == norm(&format!("{}/.ropeway/mailbox", text(&paths["envHome"]))));
    c.info("paths", paths);

    // refusals and edge cases
    for key in ["notListening", "stalePresence"] {
        c.check(key, info[key]["state"] == "not_listening" && info[key]["written"] == json!([]));
        c.info(key, dict(&info[key]));
    }
    let silent = &info["silentListener"];
    c.info("silentListener", dict(silent));
    // rule M19: Daz Studio withdraws a request nobody claimed
    c.check("silent_listener_withdrawn", silent["state"] == "withdrawn" && silent["left"] == json!([])
        && silent["ms"].as_f64().is_some_and(|ms| (3000.0..10000.0).contains(&ms)));
    c.check("nothing_pending", is_true(&info["nothingPending"]));
    c.info("claimMarker", dict(&info["claimMarker"]));
    c.check("daz_script_claim_marker", exclusive_claim(&info["claimMarker"]));
    let after = &info["mailboxAfter"];
    c.info("mailbox_after", dict(after));
    let seeded = items(&job["seeded"]);
    let names = seeded.iter().map(|s| json!(file_name(text(s))));
    // rule M18: a request older than a day is not taken
    c.check("old_and_foreign_untouched", !seeded.is_empty() && after["toDaz"] == py_sorted(names)
        && seeded.iter().all(|s| Path::new(text(s)).is_file()));
    // Daz's replies stay for the check, unless Blender's Send to Daz read (and removed) them as the plugin answered
    let requests = rounds.iter().map(|r| &r["request"]).filter(|r| truthy(r) && !plugin);
    let replies = py_sorted(requests.map(|r| json!(file_of(r))));
    // while Daz still runs, only the plugin's own presence may be there (`accept link` checks it goes on exit)
    let own = match presence {
        [one] if plugin => json!([format!("daz-{}.json", at(one, "pid"))]),
        _ => json!([]),
    };
    c.check("mailbox_clean", after["toBlender"] == json!([]) && after["presence"] == own && after["replies"] == replies);

    // installed mode (accept link --installed) maps the release's content folder for this session on purpose
    let mapped = Some(text(&job["content"])).filter(|m| !m.is_empty()).map(norm);
    let (dirs, work) = (items(&info["contentDirs"]), work());
    let of_the_run = |d: &Value| Some(norm(text(d))).filter(|d| d.starts_with(&work)).is_some_and(|d| Some(d) != mapped);
    c.check("work_not_a_content_dir", !dirs.is_empty() && !dirs.iter().any(of_the_run));
    // plan item 12.2: without a test's own folders a package lists Daz's content directories, in Daz's order
    let in_order: Vec<String> =
        dirs.iter().map(|d| text(d).replace('\\', "/").trim_end_matches('/').to_string()).collect();
    c.check("package_lists_daz_content_dirs", !dirs.is_empty() && info["packageContentDirs"] == json!(in_order));
    libraries_untouched(&mut c);
    c.finish()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_claim_that_lets_a_second_one_in_is_seen() {
        let good = json!({"ids": ["a", "b"], "first": true, "whileClaimed": ["a.claim", "a.json"], "hidden": true,
            "claimedCounts": true, "withdrawClaimed": false, "afterFinish": [], "unclaimedCounts": false,
            "withdrawUnclaimed": true, "claimWithdrawn": null, "left": []});
        assert!(exclusive_claim(&good));
        for (field, wrong) in [("second", json!(true)), ("whileClaimed", json!(["b.claim", "b.json"])),
            ("withdrawClaimed", json!(true)), ("left", json!(["a.claim"])), ("claimWithdrawn", json!({"id": "b"}))] {
            let mut bad = good.clone();
            bad[field] = wrong;
            assert!(!exclusive_claim(&bad), "{field}");
        }
        assert!(!exclusive_claim(&Value::Null));
    }

    #[test]
    fn a_presence_is_checked_by_the_mailbox_crate() {
        // spec/MAILBOX.md's Presence, as the plugin writes one
        let good = json!({"format": "ropeway-mailbox", "format_version": "0.1",
            "pid": 4711, "started": "2026-12-23T10:00:00.000Z", "updated": "2026-12-23T10:00:05.000Z",
            "program": {"app": "DAZ Studio", "app_version": "6.26", "plugin_version": PLUGIN_VERSION},
            "actions": ["run_tool", "import_package"], "busy": false, "busy_reason": null, "tools": []});
        let problems = |message: &Value| records::validate(message, "Presence", true);
        assert_eq!(problems(&good), Vec::<String>::new());
        let mut bad = good.clone();
        bad["pid"] = json!("4711");
        assert!(!problems(&bad).is_empty());
        assert!(!problems(&Value::Null).is_empty());
    }
}
