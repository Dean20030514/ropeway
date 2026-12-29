// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 104 [--repo-scripts]`: root plan item 104's acceptance in an isolated Daz Studio instance
//! (heavy: one Daz run with Genesis 9): set_parent and save_pose from the server through the plugin (rules D20 and D21).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem104, removed afterwards) with Daz's prompts on and with tests/daz/item9b_scene.dsa (ops state and undo: what Daz
//! Studio reads itself); the check is `accept daz-check 104`. A light goes onto Genesis 9's hand, over to the other one,
//! off again and back by undo; a pose is saved into the run folder, then over it with every guard of the confirmation
//! (S16) and the form (S24). What the two tools do to places, angles and frames, to a hundredth of a millimetre:
//! tests/daz/hand_and_pose.dsa, which needs no plugin. Nothing is written into a content directory.

use super::daz::{DazCheck, Step, Stop, app_tools, drive, record_start, repo_scripts_start, run_steps_with};
use super::daz4a::{FIGURE, created_id, ours};
use crate::live::{at, get, is_error, py_eq, py_str, truthy, wait_until};
use crate::util;
use serde_json::{Value, json};
use std::fs;

pub fn main(args: Vec<String>) -> u8 {
    let (repo_scripts, digest) = match repo_scripts_start(args, "104") {
        Ok(v) => v,
        Err(code) => return code,
    };
    let mut flags = vec!["--prompts"];
    if repo_scripts {
        flags.push("--repo-scripts");
    }
    let record = record_start(Some(repo_scripts), &digest);
    let mut d = match drive(record, "104", "item9b_scene.dsa", "Item104", &json!({"serveSeconds": 900}), 900, &flags) {
        Ok(d) => d,
        Err(code) => return code,
    };
    d.served_checks();
    d.cleanup_checks("real profile and DazScriptServer settings and token unchanged or put back");
    d.finish("item104", "item 104 acceptance")
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps_with(&args, "104", |_| Value::Null, |c, light| {
        start(c, light)?;
        hand(c, light)?;
        pose(c)
    }, |_, _| {})
}

/// The light's path and the undo step's name, as Daz Studio reads them.
fn seen(c: &mut DazCheck, light: &Value) -> Result<(String, String), Stop> {
    let st = c.daz("state", json!({"nodes": [light]}))?;
    let node = at(at(&st, "nodes"), &py_str(light)).clone();
    Ok((py_str(&get(&node, "path")), py_str(at(&st, "undo_caption"))))
}

fn start(c: &mut DazCheck, light: &mut Value) -> Step {
    let p = wait_until(|| c.idle(), 120.0, 0.1);
    let tools = p.as_ref().map_or(Value::Null, |p| get(p, "tools"));
    c.must("presence lists set_parent and save_pose with the other tools (rule D1)",
        py_eq(&tools, &json!(app_tools())), tools.clone())?;
    c.start_client();
    let loaded = c.called("load_content", json!({"path": FIGURE}), 300.0);
    c.must("Genesis 9 loaded", loaded.ok(), loaded.shown())?;
    let made = c.called("create_node", json!({"kind": "point_light", "label": "Torch", "position": [70, 40, 20]}), 120.0);
    *light = created_id(&made);
    c.must("a light to hold", truthy(light), made.shown())
}

fn hand(c: &mut DazCheck, light: &Value) -> Step {
    let torch = format!("#{}", py_str(light));
    let r = c.called("set_parent", json!({"node": torch, "parent": "Genesis9/r_hand", "position": [0, -7, 1],
        "rotation": [0, 0, 0]}), 120.0);
    let (path, step) = seen(c, light)?;
    let held = path.contains("/r_hand/");
    c.must("set_parent hangs the light on the hand as one undo step (rules D6 and D20)",
        held && step == ours("set_parent") && py_eq(&get(&r.d(), "position"), &json!([0, -7, 1])),
        json!({"result": r.shown(), "path": path, "undo": step}))?;
    let r = c.called("set_parent", json!({"node": torch, "parent": "Genesis9/l_hand"}), 120.0);
    let (path, _) = seen(c, light)?;
    c.check("and on the other one, saying where it was", path.contains("/l_hand/")
        && py_str(&get(&r.d(), "parent_before")).ends_with("/r_hand"), json!({"result": r.shown(), "path": path}));
    let r = c.called("set_parent", json!({"node": torch}), 120.0);
    let (off, _) = seen(c, light)?;
    c.daz("undo", json!({}))?;
    let (back, _) = seen(c, light)?;
    c.check("without parent it comes off; one undo gives it back", !off.contains('/') && back.contains("/l_hand/"),
        json!({"result": r.shown(), "off": off, "back": back}));
    let (ok, said) = c.refused("set_parent", json!({"node": "Genesis9", "parent": "Genesis9/r_hand"}), "a part of it");
    c.check("a figure is refused its own hand (rule D20)", ok, json!(said));
    Ok(())
}

fn pose(c: &mut DazCheck) -> Step {
    let file = util::slashes(&c.run.join("Held up.duf"));
    let args = json!({"file": file, "figure": "Genesis9"});
    let set = c.called("set_properties", json!({"changes": [{"node": "Genesis9/l_upperarm", "property": "ZRotate",
        "value": 30}]}), 120.0);
    let first = c.called("save_pose", args.clone(), 120.0);
    let text = fs::read_to_string(&file).unwrap_or_default();
    let preset: Value = serde_json::from_str(&text).unwrap_or_default();
    let arm = |p: &Value| at(at(p, "scene"), "animations").as_array().into_iter().flatten()
        .find(|a| at(a, "url") == "name://@selection/l_upperarm:?rotation/z/value").map(|a| at(a, "keys").clone());
    c.must("save_pose writes a pose preset at once when no file is there (rule D21)",
        set.ok() && at(at(&preset, "asset_info"), "type") == "preset_pose" && arm(&preset) == Some(json!([[0, 30]])),
        json!({"result": first.shown(), "arm": arm(&preset)}))?;

    c.called("set_properties", json!({"changes": [{"node": "Genesis9/l_upperarm", "property": "ZRotate", "value": -20}]}), 120.0);
    let (asked, r) = c.client().asks("save_pose", &args);
    let (message, _) = asked.unwrap_or_default();
    c.check("over a file, save_pose asks the user of a client that shows forms (rule S24)",
        message.contains("Held up.duf") && message.contains("Genesis9") && r.get("content").is_none(), json!(message));
    let preview = c.called("save_pose", args.clone(), 120.0);
    let token = get(&preview.d(), "confirm");
    let unchanged = fs::read_to_string(&file).unwrap_or_default() == text;
    c.must("without forms it answers a preview and a token, nothing written (rule S16)",
        get(&preview.d(), "executed") == false && truthy(&token) && unchanged, preview.shown())?;
    let mut sure = args;
    sure["confirm"] = json!("0123456789abcdef0123456789abcdef");
    let made_up = c.called("save_pose", sure.clone(), 120.0);
    sure["confirm"] = token;
    let done = c.called("save_pose", sure, 120.0);
    let preset: Value = serde_json::from_str(&fs::read_to_string(&file).unwrap_or_default()).unwrap_or_default();
    c.check("a made-up token does nothing, the right one saves over it (rule S16)",
        (is_error(&made_up.r) || get(&made_up.d(), "executed") == false) && get(&done.d(), "overwritten") == true
            && arm(&preset) == Some(json!([[0, -20]])),
        json!({"made_up": made_up.text, "done": done.shown(), "arm": arm(&preset)}));
    Ok(())
}
