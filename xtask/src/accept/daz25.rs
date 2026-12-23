// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 25 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`: plan item 25's acceptance, pose
//! and slider updates through send_to_blender with both programs open (heavy: one Daz run with Genesis 9, and Blender
//! 5.3, or 5.2 with --blender 5.2, started from its check). Ported from tests/daz/accept_item25.py and check_item25.py
//! (plan item 37). The driver, install check and isolation are item 12's (instance McItem25); --bridge must hold
//! DazBlenderBridge 0.3.0 or later (its Daz scripts and Blender extension).
//!
//! The check (rules D11, B13, S18; DazBlenderBridge's "Pose updates" and "Slider updates"):
//!   Genesis 9 with a shirt goes to Blender whole (send_to_blender);
//!   in Daz Studio set_properties poses it (forearm, head, the figure moved), and send_to_blender with update "pose"
//!       poses the same figure in Blender: no new object, mesh or shape key, the bones and the armature moved, the
//!       results say what was updated; one undo in Blender puts the pose back; import_daz_package of the same package
//!       poses it again; the bones then match those of the posed figure sent whole (imported next to it, then undone);
//!   send_to_blender with update "sliders" adds the expression sliders to it: more sliders and shape keys on the same
//!       objects; one undo takes them back.
//! Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders). What the checks
//! of items 33 and 34 build on is here too.

use super::daz::{DazCheck, Step, Stop};
use super::daz12::{FIGURE_NODE, Side, blender_long, daz_long, drive_item, folder, pick, quit_blender, run_check, shown};
use super::daz5a::{list, load};
use super::scene::{diff, first};
use crate::live::{at, get, py_eq, py_str, read_json, round, truthy};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::path::Path;

/// What a pose update moves in Daz Studio (set_properties): two bones and the figure itself.
pub fn pose() -> Value {
    json!([{"node": "Genesis9/l_forearm", "property": "YRotate", "value": 20},
        {"node": "Genesis9/head", "property": "YRotate", "value": 25},
        {"node": FIGURE_NODE, "property": "XTranslate", "value": 30}])
}
const MOVED: [&str; 2] = ["l_forearm", "head"];
/// Matrix entries: the rotation part, the translation part (metres).
pub const ROT: f64 = 1e-3;
pub const MOVE: f64 = 1e-3;
const EXPORT_SAME: [&str; 5] = ["objects", "objects_total", "format_version", "bridge_version", "warnings_total"];
// A Blender armature's world matrix, its bones' pose matrices (armature space) and its sliders, written into a file:
// Genesis 9's bones are more than run_blender_python's value may hold (20,000 characters, rule B5)
const READ: &str = r#"
import json as _json
def _pose(name, out):
    r = D.objects[name]
    flat = lambda m: [round(x, 6) for row in m for x in row]
    with open(out, "w", encoding="utf-8") as f:
        _json.dump({"world": flat(r.matrix_world), "bones": {b.name: flat(b.matrix) for b in r.pose.bones},
                    "sliders": len(r.get("dbb_sliders", []))}, f)
    return out
"#;

pub fn main(args: Vec<String>) -> u8 {
    drive_item(args, "25")
}

/// A Python string literal (a JSON string is one too).
pub fn lit(text: &str) -> String {
    json!(text).to_string()
}

/// Blender code giving the armature a mesh of the import is deformed by.
fn rig_of(mesh: &str) -> String {
    format!("_m = D.objects[{}]\n_r = _m.parent if _m.parent and _m.parent.type == 'ARMATURE' else next(\
        (x.object for x in _m.modifiers if x.type == 'ARMATURE' and x.object), None)\n_r.name if _r else None\n", lit(mesh))
}

fn numbers(v: &Value) -> Vec<f64> {
    list(v).iter().map(|x| x.as_f64().unwrap_or_else(|| panic!("not a number: {x}"))).collect()
}

/// The largest difference between two flattened 4x4 matrices' rotation and translation entries.
pub fn largest(a: &Value, b: &Value) -> (f64, f64) {
    let (a, b) = (numbers(a), numbers(b));
    let most = |idx: &[usize]| idx.iter().map(|&i| (a[i] - b[i]).abs()).fold(0.0, f64::max);
    (most(&[0, 1, 2, 4, 5, 6, 8, 9, 10]), most(&[3, 7, 11]))
}

/// (largest rotation difference, largest translation difference, bones only one has) between two poses.
pub fn compare(p: &Value, q: &Value) -> (f64, f64, Vec<String>) {
    let names = |v: &Value| -> BTreeSet<String> { at(v, "bones").as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default() };
    let (pn, qn) = (names(p), names(q));
    let (mut rot, mut mv) = (0.0, 0.0);
    for name in pn.intersection(&qn) {
        let (r, m) = largest(&at(p, "bones")[name.as_str()], &at(q, "bones")[name.as_str()]);
        (rot, mv) = (f64::max(rot, r), f64::max(mv, m));
    }
    let (r, m) = largest(at(p, "world"), at(q, "world"));
    (f64::max(rot, r), f64::max(mv, m), pn.symmetric_difference(&qn).cloned().collect())
}

/// What the checks of items 25, 33 and 34 keep about the figure sent whole.
#[derive(Default)]
pub struct Fig {
    /// The whole send's export (its objects name Genesis 9's package id).
    pub whole_export: Value,
    pub mesh: String,
    pub rig: String,
    poses: usize,
}

impl Fig {
    /// The import's Genesis 9 mesh (the package object that is a figure without a target) and its armature; null for
    /// one not found.
    pub fn figure(&self, side: &Side, data: &Value) -> (Value, Value) {
        let ids: Vec<Value> = list(&get(&self.whole_export, "objects")).iter()
            .filter(|o| get(o, "label") == "Genesis 9").map(|o| at(o, "id").clone()).collect();
        let mesh = list(&get(data, "objects")).iter()
            .find(|r| get(r, "type") == "MESH" && ids.iter().any(|id| py_eq(id, &get(r, "package_id"))))
            .map_or(Value::Null, |r| at(r, "name").clone());
        let rig = if mesh.is_null() { Value::Null } else { side.py(&rig_of(&py_str(&mesh))) };
        (mesh, rig)
    }

    /// The figure of a whole send's import kept: must have its mesh and armature.
    pub fn keep(&mut self, c: &mut DazCheck, side: &Side, export: Value, import: &Value) -> Step {
        self.whole_export = export;
        let (mesh, rig) = self.figure(side, import);
        c.must("Blender has its mesh and armature", truthy(&mesh) && truthy(&rig), json!([mesh, rig]))?;
        (self.mesh, self.rig) = (py_str(&mesh), py_str(&rig));
        Ok(())
    }

    /// The pose of armature `rig`, written by Blender into <run>/pose-<n>.json.
    pub fn pose(&mut self, c: &DazCheck, side: &Side, rig: &str) -> Value {
        self.poses += 1;
        let out = folder(c, &format!("pose-{}.json", self.poses));
        let path = side.py(&format!("{READ}_pose({}, {})", lit(rig), lit(&out)));
        read_json(Path::new(&py_str(&path))).unwrap_or_else(|| panic!("{}: missing or not JSON", py_str(&path)))
    }
}

/// (state, state after undoing the last send): each run_blender_python call since the send (`reads`) is an undo step
/// of its own (rule B5) and is undone first.
pub fn undo_send(side: &Side, reads: usize) -> (Value, Value) {
    side.after_undo(reads + 1)
}

// ---------------------------------------------------------------- item 25's check

struct State {
    fig: Fig,
    state0: Value,
    pose0: Value,
    pose1: Value,
    state1: Value,
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_check(&args, "25", |c, side| {
        let g9 = load(c)?;
        let mut s = whole(c, side, &g9)?;
        pose_update(c, side, &mut s)?;
        same_as_whole(c, side, &mut s)?;
        sliders_update(c, side, &mut s)?;
        quit_blender(c, side);
        Ok(())
    })
}

fn whole(c: &mut DazCheck, side: &Side, g9: &Value) -> Result<State, Stop> {
    c.daz("select", json!({"ids": [g9]}))?;
    let folder = folder(c, "pkg-whole");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder}}));
    let d = call.d();
    c.must("Genesis 9 with its shirt goes to Blender whole (rule S18)", truthy(&get(&d, "import")), shown(&call, 800))?;
    let mut fig = Fig::default();
    fig.keep(c, side, at(&d, "export").clone(), at(&d, "import"))?;
    let rig = fig.rig.clone();
    let (state0, pose0) = (side.state(), fig.pose(c, side, &rig));
    c.data.insert("whole".into(), json!({"mesh": fig.mesh, "rig": fig.rig,
        "export": pick(at(&d, "export"), &EXPORT_SAME)}));
    Ok(State { fig, state0, pose0, pose1: Value::Null, state1: Value::Null })
}

fn pose_update(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    let call = daz_long(c, "set_properties", json!({"changes": pose()}));
    c.must("Daz Studio: set_properties poses Genesis 9 (forearm, head) and moves it", call.ok(), shown(&call, 600))?;
    let folder = folder(c, "pkg-pose");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}}));
    c.data.insert("pose_update".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 800)}));
    let d = call.d();
    c.must("send_to_blender with update 'pose' sends the pose to the same figure in Blender (rules D11, S18)",
        truthy(&get(&d, "import")), shown(&call, 800))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let updated = list(&get(i, "updated"));
    let rig = s.fig.rig.clone();
    c.check("the results say it is a pose update of that figure: the export's update, the import's update and updated \
        naming its mesh and armature (rules D11, B13)",
        get(e, "update") == "pose" && get(i, "update") == "pose" && updated.len() == 1
            && get(&updated[0], "figure") == s.fig.mesh.as_str() && get(&updated[0], "armature") == rig.as_str(),
        json!({"export": get(e, "update"), "import": get(i, "update"), "updated": updated}));
    let (s1, p1) = (side.state(), s.fig.pose(c, side, &rig));
    let (o0, o1) = (at(&s.state0, "objects"), at(&s1, "objects"));
    c.check("no new object, mesh, vertex, shape key or material in Blender: the same objects as before", py_eq(o1, o0),
        first(diff(o0, o1, ""), 10));
    let moved: Vec<(&str, f64)> =
        MOVED.iter().map(|b| (*b, largest(&at(&s.pose0, "bones")[*b], &at(&p1, "bones")[*b]).0)).collect();
    let world = largest(at(&s.pose0, "world"), at(&p1, "world")).1;
    c.check("the forearm and the head turned and the armature moved about 30 cm, as in Daz Studio",
        moved.iter().all(|(_, v)| *v > 0.1) && 0.25 < world && world < 0.35,
        json!({"bones": moved.iter().map(|(b, v)| (b.to_string(), json!(v))).collect::<serde_json::Map<_, _>>(),
            "world": world}));
    let (_after, back) = undo_send(side, 2); // state, pose
    let p_back = s.fig.pose(c, side, &rig);
    let (rot, mv, odd) = compare(&p_back, &s.pose0);
    c.check("one undo in Blender puts the pose and the armature back (rule B13)",
        py_eq(&back, &s.state0) && rot < ROT && mv < MOVE && odd.is_empty(),
        json!({"rot": rot, "move": mv, "odd": odd.iter().take(5).collect::<Vec<_>>(),
            "state": first(diff(&s.state0, &back, ""), 5)}));
    let i2 = blender_long(c, side, "import_daz_package", json!({"manifest": get(e, "manifest")}));
    let p2 = s.fig.pose(c, side, &rig);
    let (rot, mv, odd) = compare(&p2, &p1);
    c.check("import_daz_package of the same package poses it again, as the send did (rule B13)",
        i2.ok() && get(&i2.d(), "update") == "pose" && rot < ROT && mv < MOVE && odd.is_empty(),
        json!({"rot": rot, "move": mv, "odd": odd.iter().take(5).collect::<Vec<_>>(),
            "result": if i2.ok() { Value::Null } else { json!(crate::live::clip(&i2.text, 400)) }}));
    s.pose1 = p1;
    s.state1 = side.state();
    Ok(())
}

fn same_as_whole(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    let folder = folder(c, "pkg-posed");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder}}));
    let d = call.d();
    c.must("the posed Genesis 9 goes to Blender whole, next to the updated one", truthy(&get(&d, "import")),
        shown(&call, 800))?;
    let (mesh, rig) = s.fig.figure(side, at(&d, "import"));
    let compared = truthy(&rig).then(|| {
        let p = s.fig.pose(c, side, &py_str(&rig));
        compare(&p, &s.pose1)
    });
    let (rot, mv) = compared.as_ref().map_or((Value::Null, Value::Null), |(r, m, _)| (json!(r), json!(m)));
    c.data.insert("same_as_whole".into(), json!({"mesh": mesh, "rig": rig, "rot": rot, "move": mv}));
    let odd: Vec<String> = compared.as_ref().map(|(_, _, o)| o.iter().take(5).cloned().collect()).unwrap_or_default();
    c.check("the updated figure's bones and armature match the posed figure sent whole (DazBlenderBridge's 'Pose \
        updates')", compared.as_ref().is_some_and(|(r, m, o)| *r < ROT && *m < MOVE && o.is_empty()),
        json!({"rig": rig, "rot": rot, "move": mv, "odd": odd}));
    let (_, back) = undo_send(side, 2); // rig_of, pose
    c.check("one undo takes the whole one back", py_eq(&back, &s.state1), first(diff(&s.state1, &back, ""), 10));
    Ok(())
}

/// The groups an unknown slider group's refusal lists after "the figures have " (the rest of that line).
fn slider_groups(text: &str) -> Vec<String> {
    let Some((_, rest)) = text.split_once("the figures have ") else { return Vec::new() };
    let line = rest.split('\n').next().unwrap_or_default();
    line.split(',').map(|g| g.trim().trim_end_matches(['"', '\'', '}']).to_string()).collect()
}

fn sliders_update(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    let folder = folder(c, "pkg-sliders");
    // the figure's slider groups, as an unknown one lists them (before anything is written)
    let call = daz_long(c, "export_to_blender", json!({"nodes": [FIGURE_NODE], "folder": folder,
        "sliders": ["No Such Group"]}));
    let expressions: Vec<String> = slider_groups(&call.text).into_iter().filter(|g| g.contains("Expressions")).take(1).collect();
    c.must("Genesis 9 has an expressions slider group", !expressions.is_empty(), json!(crate::live::clip(&call.text, 600)))?;
    let rig = s.fig.rig.clone();
    let (s0, p0) = (side.state(), s.fig.pose(c, side, &rig));
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder,
        "update": "sliders", "sliders": expressions}}));
    c.data.insert("sliders_update".into(), json!({"group": expressions, "seconds": round(call.seconds, 1),
        "result": shown(&call, 800)}));
    let d = call.d();
    c.must("send_to_blender with update 'sliders' adds the expression sliders to the same figure (rules D11, S18)",
        truthy(&get(&d, "import")), shown(&call, 800))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let updated = list(&get(i, "updated"));
    let (s1, p1) = (side.state(), s.fig.pose(c, side, &rig));
    let shape_keys = |state: &Value| get(at(at(state, "objects"), &s.fig.mesh), "shape_keys");
    let (keys0, keys1) = (shape_keys(&s0), shape_keys(&s1));
    c.check("the results say it is a slider update naming the new sliders (rules D11, B13)",
        get(e, "update") == "sliders" && get(i, "update") == "sliders" && updated.len() == 1
            && get(&updated[0], "armature") == rig.as_str() && truthy(&get(&updated[0], "sliders")),
        json!({"export": get(e, "update"), "import": get(i, "update"), "updated": updated}));
    let objects = |state: &Value| -> Vec<String> { super::daz12::keys(at(state, "objects")) };
    let number = |v: &Value| v.as_f64().unwrap_or_else(|| panic!("not a number: {v}"));
    c.check("Blender: the same objects, the armature has more sliders and the mesh more shape keys",
        objects(&s1) == objects(&s0) && number(at(&p1, "sliders")) > number(at(&p0, "sliders"))
            && number(&keys1) > number(&keys0),
        json!({"sliders": [at(&p0, "sliders"), at(&p1, "sliders")], "shape_keys": [keys0, keys1]}));
    let (_, back) = undo_send(side, 2); // state, pose
    let sliders_back = py_eq(at(&s.fig.pose(c, side, &rig), "sliders"), at(&p0, "sliders"));
    c.check("one undo takes the sliders back (rule B13)", py_eq(&back, &s0) && sliders_back, first(diff(&s0, &back, ""), 10));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_slider_groups_are_read_from_the_refusal() {
        let text = "invalid_arguments: sliders: no group \"No Such Group\": the figures have /Pose Controls/Head, \
                    /Pose Controls/Head/Expressions\"}\nmore";
        assert_eq!(slider_groups(text), ["/Pose Controls/Head", "/Pose Controls/Head/Expressions"]);
        assert!(slider_groups("nothing").is_empty());
    }

    #[test]
    fn poses_are_compared_by_their_rotation_and_translation_parts() {
        let m = |x: f64, t: f64| json!([1.0, x, 0, t, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
        let p = json!({"world": m(0.0, 0.0), "bones": {"a": m(0.0, 0.0), "b": m(0.0, 0.0)}});
        let q = json!({"world": m(0.0, 0.3), "bones": {"a": m(0.2, 0.0), "c": m(0.0, 0.0)}});
        let (rot, mv, odd) = compare(&p, &q);
        assert!((rot - 0.2).abs() < 1e-12 && (mv - 0.3).abs() < 1e-12, "{rot} {mv}");
        assert_eq!(odd, ["b", "c"]);
    }
}
