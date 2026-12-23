// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Plan item 5c acceptance, Blender side (protocol/SPEC.md rule B13, exchange format 0.10's animation), ported from
//! tests/blender/accept_item5c.py (plan item 37).
//!
//! `cargo xtask accept blender 5c [--package <pkg-anim folder>] [--versions 5.2,5.3] [--bridge <repo>]`
//!
//! Blenders as crate::accept::blender5 starts them. The packages are pkg-anim and pkg-still of the newest Daz run of
//! `cargo xtask accept daz 5c`, or --package (pkg-still next to it). The scene's timeline is set to 24 fps, frames
//! 1-250, frame 7 first. Through the server:
//!   default: the armature is keyed over the package's frames, the scene takes 30 fps, frames 0-29 and frame 12, the
//!       result gives the animation and the timeline changes, one undo takes it all back;
//!   set_timeline: false keeps the timeline and re-times the keys to 24 fps; animation: false keys nothing; the
//!       package without animation changes no timeline;
//!   an importer that fails after it changed the timeline (a planted failure) leaves the timeline as it was; the same
//!       failure with DazBlenderBridge's importer called directly leaves it changed (the negative control).
//! Writes work/blender-runs/item5c-<time>/check.json and record.json.

use super::blender5::{
    BRIDGE, Options, STATE, Step, T5, catalog_order, listed, literal, newest, options, scene, window_run, write_record,
};
use super::scene::{Tester, allow_python, diff, first, num, path_text};
use crate::live::blender::Run;
use crate::live::{at, clip, data_of, get, is_error, nth, py_eq, py_sorted, py_str, round, text_of, truthy};
use serde_json::{Map, Value, json};
use std::path::PathBuf;

const TIMELINE_KEYS: [&str; 5] = ["fps", "fps_base", "frame_start", "frame_end", "frame_current"];

/// The scene's timeline before each import: fps, fps_base, start, end, current.
fn first_timeline() -> Value {
    json!([24, 1.0, 1, 250, 7])
}

/// What the package's timeline makes of it (xtask/src/accept/daz5c.rs).
pub fn package_timeline() -> Value {
    json!([30, 1.0, 0, 29, 12])
}

// item 5a's state with the timeline and the keys: every action's keys, and the new armatures' first and last
const STATE5C: &str = r#"
def _keys(action):
    frames = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    frames += [k.co.x for k in fc.keyframe_points]
    return frames

def _state5c():
    s = C.scene
    out = _state()
    out["timeline"] = [s.render.fps, round(s.render.fps_base, 6), s.frame_start, s.frame_end, s.frame_current]
    out["actions"] = {a.name: len(_keys(a)) for a in D.actions}
    out["armature_keys"] = {}
    for o in s.objects:
        if o.type == "ARMATURE" and o.animation_data and o.animation_data.action:
            f = _keys(o.animation_data.action)
            out["armature_keys"][o.name] = [len(f), round(min(f), 4), round(max(f), 4)] if f else [0]
    return out
"#;
const SET_FIRST: &str = "s = C.scene\ns.render.fps, s.render.fps_base = 24, 1.0\ns.frame_start, s.frame_end = 1, 250\n\
                         s.frame_current = 7\n[s.render.fps, s.frame_start, s.frame_end, s.frame_current]";

fn still(t: &T5) -> PathBuf {
    t.package.parent().map(|p| p.join("pkg-still")).unwrap_or_default()
}

/// (state before, the result, state after, state after one undo); the timeline set to the first one first.
fn import_and_undo(t: &T5, arguments: Value) -> (Value, Value, Value, Value) {
    t.py(SET_FIRST);
    let s0 = t.state(0, false);
    let r = t.tool("import_daz_package", arguments.clone(), 180.0);
    if is_error(&r) {
        panic!("Problem: import_daz_package {arguments}: {}", clip(&text_of(&r), 800));
    }
    let (after, back) = t.after_undo(1);
    (s0, data_of(&r), after, back)
}

fn new_keys(before: &Value, after: &Value) -> Value {
    let old = at(before, "actions").as_object().cloned().unwrap_or_default();
    let new: Map<String, Value> = at(after, "actions").as_object().cloned().unwrap_or_default().into_iter()
        .filter(|(k, _)| !old.contains_key(k)).collect();
    Value::Object(new)
}

/// The scene changes among the timeline's.
fn timeline_changes(d: &Value) -> Map<String, Value> {
    at(d, "scene_changes").as_object().cloned().unwrap_or_default().into_iter()
        .filter(|(k, _)| TIMELINE_KEYS.contains(&k.as_str())).collect()
}

fn armature_keys(after: &Value) -> Vec<Value> {
    at(after, "armature_keys").as_object().map(|m| m.values().cloned().collect()).unwrap_or_default()
}

/// anim.get(key, 0)
fn or0(anim: &Value, key: &str) -> f64 {
    let v = get(anim, key);
    if v.is_null() { 0.0 } else { num(&v) }
}

fn animation(d: &Value) -> Value {
    let anim = get(d, "animation");
    if truthy(&anim) { anim } else { json!({}) }
}

fn default(t: &mut T5) {
    let (s0, d, after, back) = import_and_undo(t, json!({"manifest": path_text(&t.package)}));
    t.keep(" default", json!({"result": d, "timeline": at(&after, "timeline"),
                              "armature_keys": at(&after, "armature_keys")}));
    let anim = animation(&d);
    t.check("import_daz_package keys the package's animation and says so: 30 fps, 30 frames, frames 0 to 29, its keys \
             (rule B13)",
        py_eq(at(&s0, "timeline"), &first_timeline())
            && py_eq(&get(&anim, "fps"), &json!(30))
            && py_eq(&get(&anim, "frames"), &json!(30))
            && py_eq(&get(&anim, "first"), &json!(0))
            && py_eq(&get(&anim, "last"), &json!(29))
            && or0(&anim, "keys") > 0.0,
        anim.clone());
    let arm = armature_keys(&after);
    let range = |a: &Value| json!(a.as_array().map(|v| v.iter().skip(1).cloned().collect::<Vec<_>>()));
    t.check("the figure's armature has keys from frame 0 to 29 (rule B13)",
        !arm.is_empty() && arm.iter().all(|a| num(nth(a, 0)) > 0.0 && py_eq(&range(a), &json!([0, 29]))),
        at(&after, "armature_keys").clone());
    let (f0, p0) = (first_timeline(), package_timeline());
    let want: Map<String, Value> = TIMELINE_KEYS.iter().enumerate()
        .filter(|(i, _)| !py_eq(&f0[*i], &p0[*i]))
        .map(|(i, k)| (k.to_string(), json!([f0[i], p0[i]]))).collect();
    let got = timeline_changes(&d);
    t.check("the scene takes the package's frame rate, frame range and current frame, and the result lists them among \
             the scene changes, before and after (rule B13)",
        py_eq(at(&after, "timeline"), &p0) && py_eq(&Value::Object(got.clone()), &Value::Object(want)),
        json!({"timeline": at(&after, "timeline"), "changes": got}));
    t.check("one undo takes the import back, the frame rate, frame range and current frame included (rule B13)",
        py_eq(&back, &s0), first(diff(&s0, &back, ""), 10));
}

fn keep_timeline(t: &mut T5) {
    let (s0, d, after, back) = import_and_undo(t, json!({"manifest": path_text(&t.package), "set_timeline": false}));
    let anim = animation(&d);
    let arm = armature_keys(&after);
    let last = round(29.0 * 24.0 / 30.0, 4);
    t.keep(" set_timeline false", json!({"result": d, "armature_keys": at(&after, "armature_keys")}));
    t.check(&format!("set_timeline: false keeps the scene's timeline and re-times the keys to its 24 fps: frames 0 to \
                      {last} (rule B13)"),
        py_eq(at(&after, "timeline"), &first_timeline())
            && timeline_changes(&d).is_empty()
            && or0(&anim, "keys") > 0.0
            && (or0(&anim, "last") - last).abs() < 1e-6
            && !arm.is_empty()
            && arm.iter().all(|a| num(nth(a, 0)) > 0.0 && num(nth(a, 1)) == 0.0 && (num(nth(a, 2)) - last).abs() < 1e-3),
        json!({"timeline": at(&after, "timeline"), "changes": at(&d, "scene_changes"), "animation": anim,
               "armature_keys": at(&after, "armature_keys")}));
    t.check("and one undo takes it back (rule B13)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 10));
}

fn no_animation(t: &mut T5) {
    let (s0, d, after, back) = import_and_undo(t, json!({"manifest": path_text(&t.package), "animation": false}));
    let new = new_keys(&s0, &after);
    t.check("animation: false keys nothing and keeps the timeline; the result's animation is null (rule B13; the \
             default import is the negative control)",
        at(&d, "animation").is_null()
            && py_eq(at(&after, "timeline"), &first_timeline())
            && !truthy(&new)
            && !truthy(at(&after, "armature_keys"))
            && timeline_changes(&d).is_empty(),
        json!({"animation": at(&d, "animation"), "timeline": at(&after, "timeline"), "new_actions": new,
               "changes": at(&d, "scene_changes")}));
    t.check("and one undo takes it back (rule B13)", py_eq(&back, &s0), first(diff(&s0, &back, ""), 10));
    let (s0, d, after, back) = import_and_undo(t, json!({"manifest": path_text(&still(t))}));
    t.check("a package without animation keys nothing and keeps the timeline (rule B13)",
        at(&d, "animation").is_null()
            && py_eq(at(&after, "timeline"), &first_timeline())
            && !truthy(&new_keys(&s0, &after))
            && py_eq(&back, &s0),
        json!({"animation": at(&d, "animation"), "timeline": at(&after, "timeline"),
               "undo": first(diff(&s0, &back, ""), 6)}));
}

fn failure(t: &mut T5) {
    // planted: DazBlenderBridge's importer fails after it changed the timeline and keyed the armature
    let planted = t.py(&format!(
        "import sys\n_an = sys.modules['{BRIDGE}.animation']\n_an._dbmcp_saved = _an.key_objects\n\
         def _boom(*a, **k):\n    raise RuntimeError('planted failure')\n_an.key_objects = _boom\nTrue"
    ));
    t.py(SET_FIRST);
    let s1 = t.state(0, false);
    let failed = t.refused("import_daz_package", json!({"manifest": path_text(&t.package)}),
        &["planted failure", "nothing was changed"], "failed");
    let s2 = t.state(0, false);
    t.check("an importer that fails after it changed the timeline leaves it as it was, and nothing else behind \
             (rule B13)",
        planted == json!(true) && failed.0 && py_eq(&s2, &s1) && py_eq(at(&s2, "timeline"), &first_timeline()),
        json!([failed.1, first(diff(&s1, &s2, ""), 8)]));
    // negative control: the same failure with DazBlenderBridge's importer called directly
    let direct = t.py(&format!(
        "import sys\ntry:\n    sys.modules['{BRIDGE}.importer'].import_package({}, C)\n    _r = 'no failure'\n\
         except Exception as e:\n    _r = str(e)\ns = C.scene\n[_r, [s.render.fps, round(s.render.fps_base, 6), \
         s.frame_start, s.frame_end, s.frame_current]]",
        literal(&t.package)
    ));
    t.check("the same failure with DazBlenderBridge's importer called directly leaves the timeline changed (the \
             negative control: the tool is what puts it back)",
        py_str(nth(&direct, 0)).contains("planted failure") && py_eq(nth(&direct, 1), &package_timeline()),
        direct.clone());
    t.py(&format!(
        "import sys\n_an = sys.modules['{BRIDGE}.animation']\n_an.key_objects = _an._dbmcp_saved\n\
         del _an._dbmcp_saved\nTrue"
    ));
}

/// The input schema's property names of a tool tools/list gives.
pub fn properties(tools: &[(String, Value)], name: &str) -> Map<String, Value> {
    tools.iter().find(|(n, _)| n == name)
        .and_then(|(_, t)| t.get("inputSchema")).and_then(|s| s.get("properties"))
        .and_then(Value::as_object).cloned().unwrap_or_default()
}

fn version(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, v: &str) {
    window_run(run, opts, record, v, "accept_item5c", |run, client, inst, label, record| {
        let tools = listed(client);
        let props = properties(&tools, "import_daz_package");
        run.check(&format!("{label}: tools/list offers import_daz_package with animation and set_timeline (rule S9)"),
            catalog_order(&tools) && props.contains_key("animation") && props.contains_key("set_timeline"),
            py_sorted(props.keys().map(|k| json!(k))));
        if !allow_python(run, inst, label) {
            return false;
        }
        let state = format!("{STATE}{STATE5C}");
        let mut t = T5::new(Tester::new(run, client, inst, label), opts, record).with_state("", state, "_state5c");
        let steps: [(&str, Step); 4] = [("default import", default), ("set_timeline false", keep_timeline),
            ("animation false and a package without it", no_animation),
            ("a failed import", failure)]; // last: the direct call leaves its half-import behind
        for (name, f) in steps {
            t.group(name, f);
        }
        true
    });
}

pub fn main(args: Vec<String>) -> u8 {
    let no_package = "no packages: run cargo xtask accept daz 5c first, or give --package <pkg-anim folder> (with \
                      pkg-still next to it)";
    let opts = match options(args, newest("Item5c", "pkg-anim"), no_package, "blender_ext.rs") {
        Ok(o) => o,
        Err(code) => return code,
    };
    if !opts.package.parent().is_some_and(|p| p.join("pkg-still").join("manifest.json").is_file()) {
        println!("{no_package}");
        return 2;
    }
    let mut run = Run::new("item5c", &scene());
    let mut record = Map::new();
    record.insert("package".into(), json!(path_text(&opts.package)));
    println!("package: {}", opts.package.display());
    let code = run.guarded(true, |run| {
        for v in &opts.versions {
            version(run, &opts, &mut record, v); // one at a time
        }
    });
    write_record(&run, record);
    code
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_timeline_changes_are_those_that_differ() {
        let (f0, p0) = (first_timeline(), package_timeline());
        let differ: Vec<&str> =
            TIMELINE_KEYS.iter().enumerate().filter(|(i, _)| !py_eq(&f0[*i], &p0[*i])).map(|(_, k)| *k).collect();
        assert_eq!(differ, ["fps", "frame_start", "frame_end", "frame_current"]);
        // the check's name, as Python's round(29 * 24 / 30, 4) prints
        assert_eq!(format!("{}", round(29.0 * 24.0 / 30.0, 4)), "23.2");
    }
}
