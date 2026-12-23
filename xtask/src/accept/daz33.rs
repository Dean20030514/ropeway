// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 33 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`: plan item 33's acceptance, shape
//! groups to Blender and the shape back to Daz Studio with both programs open (heavy: one Daz run with Genesis 9, and
//! Blender 5.3, or 5.2 with --blender 5.2, started from its check). Ported from tests/daz/accept_item33.py and
//! check_item33.py (plan item 37). The driver, install check and isolation are item 12's (instance McItem33); --bridge
//! must hold DazBlenderBridge 0.4.0 or later (shapeGroups, shape_sent, the loader's shape option): use a committed
//! snapshot, such as `git archive`, when its working tree is being changed.
//!
//! The check (rules D11, D12, B14, S18; DazBlenderBridge's plan items 21.1 and 21.2c):
//!   an unknown slider group lists the figure's shape groups; update "sliders" with a shape group is refused;
//!   Genesis 9 with a shirt goes to Blender with one shape group (send_to_blender, sliders): the armature has its shape
//!       sliders, and dialling one moves the mesh;
//!   in Blender two of them that move the mesh are picked; the first is dialled to 1 and send_to_daz sends the figure's
//!       pose back: the export's result names the shape it sent, the package holds a shape preset, load_from_blender
//!       lists the shape it loaded and Daz Studio reads every value of the preset (the first slider at 1);
//!   export_to_daz again, nothing changed: no shape preset (shape_sent noted it on the armature);
//!   send_to_blender with update "pose" from Daz Studio is refused while the shape is only dialled in Blender, with
//!       DazBlenderBridge's reason, and Blender is left as it was (Ferry 21.2: Blender's rest shape is not Daz's);
//!   the shape is applied in Blender (DazBlenderBridge's "Apply Shape to Rest Pose"): the same pose update is taken now
//!       (Blender knows the shape Daz Studio has, from shape_sent);
//!   in Blender the first slider goes back to 0 and the second to 1, send_to_daz again: Daz Studio reads the first at 0
//!       (the preset writes zeros) and the second at 1.
//! Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders).

use super::daz::{DazCheck, Step, Stop};
use super::daz12::{FIGURE_NODE, Side, blender_long, daz_long, drive_item, folder, keys, quit_blender, root_of, run_check, shown};
use super::daz25::{Fig, lit};
use super::daz5a::{list, load, op};
use super::daz5b::{Who, lookup, pose_values};
use super::scene::{diff, first};
use crate::live::{at, clip, get, is_error, py_eq, py_str, read_json, round, truthy};
use serde_json::{Map, Value, json};
use std::fs;
use std::path::Path;

/// Five character shapes on Genesis 9 that move its mesh and bones (Ferry 21.0).
const PREFERRED: &str = "/Actor/People/Feminine";
/// Metres: a shape slider dialled to 1 moves some vertex at least this far.
const MOVES: f64 = 1e-3;
/// A slider value read back in Daz Studio.
const VALUE: f64 = 1e-4;
// Blender code: the armature's shape sliders, and how far dialling them moves the evaluated mesh (world space)
const SHAPES: &str = r#"
def _shape(rig):
    r = D.objects[rig]
    return [{"prop": s["prop"], "id": str(s["id"]), "label": s["label"], "key": s["key"], "value": float(s["value"]),
             "now": float(r[s["prop"]])} for s in r.get("dbb_sliders", []) if s.get("shape")]
def _verts(mesh):
    C.view_layer.update()
    ev = D.objects[mesh].evaluated_get(C.evaluated_depsgraph_get())
    m = ev.to_mesh()
    out = [ev.matrix_world @ v.co for v in m.vertices]
    ev.to_mesh_clear()
    return out
def _set(rig, values):
    r = D.objects[rig]
    for p, v in values.items():
        r[p] = float(v)
    r.update_tag()  # a custom property set from Python tags nothing (Ferry's platform-facts.md)
    C.view_layer.update()
def _moved(a, b):
    return round(max((x - y).length for x, y in zip(a, b)), 6) if a and len(a) == len(b) else None
def _try(rig, mesh, props):
    base = _verts(mesh)
    out = {}
    for p in props:
        old = float(D.objects[rig][p])
        _set(rig, {p: 1.0})
        out[p] = _moved(_verts(mesh), base)
        _set(rig, {p: old})
    return out
"#;

pub fn main(args: Vec<String>) -> u8 {
    drive_item(args, "33")
}

/// Python's \W: not a letter, digit or underscore.
fn non_word(c: char) -> bool {
    !(c.is_alphanumeric() || c == '_')
}

/// What follows 1 to 3 non-word characters and then `next` at the start of `s`, the fewest such characters first (the
/// regex's backtracking).
fn after_non_word<'s>(s: &'s str, next: &str) -> Option<&'s str> {
    let mut chars = s.char_indices();
    for _ in 0..3 {
        let (_, ch) = chars.next()?;
        if !non_word(ch) {
            return None;
        }
        let at = chars.clone().next().map_or(s.len(), |(i, _)| i);
        if let Some(rest) = s[at..].strip_prefix(next) {
            return Some(rest);
        }
    }
    None
}

/// The shape group keys an unknown slider group's refusal lists (dbmcp_tools.dsa sliderKeys): the regex
/// `shape groups \(never in \W{1,3}all\W{1,3}\): ([^"}]*)`, split at ", ".
fn shape_groups(text: &str) -> Vec<String> {
    const START: &str = "shape groups (never in ";
    for (pos, _) in text.match_indices(START) {
        let rest = &text[pos + START.len()..];
        let Some(rest) = after_non_word(rest, "all").and_then(|r| after_non_word(r, "): ")) else { continue };
        let found = &rest[..rest.find(['"', '}']).unwrap_or(rest.len())];
        return found.split(", ").map(str::trim).filter(|g| !g.is_empty()).map(str::to_string).collect();
    }
    Vec::new()
}

const APPLY: &str = r#"
if C.object and C.object.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
C.view_layer.objects.active = D.objects[RIG]
sorted(bpy.ops.object.dbb_apply_shape())
"#;

/// What Daz Studio shows for a shape preset's `#name` on the figure: a morph's value, or a property of the figure node
/// itself (Genesis 9's character controls, `<character>_figure_ctrl_Character`).
fn daz_value(values: &Map<String, Value>, root: &str, name: &str) -> Value {
    let v = lookup(values, root, &(Who::Morph, name.to_string()));
    if v.is_null() { values.get(&format!("{root}/{name}")).cloned().unwrap_or(Value::Null) } else { v }
}

fn assets(manifest: &Value) -> Vec<Value> {
    let m = read_json(Path::new(&py_str(manifest))).unwrap_or_else(|| panic!("{}: missing or not JSON", py_str(manifest)));
    list(&get(&m, "assets"))
}

fn number(v: &Value) -> f64 {
    v.as_f64().or_else(|| v.as_str().and_then(|s| s.trim().parse().ok()))
        .unwrap_or_else(|| panic!("not a number: {v}"))
}

struct State {
    g9: Value,
    fig: Fig,
    group: String,
    shapes: Vec<Value>,
    first: Value,
    second: Value,
}

impl State {
    fn shape_code(&self, call: &str) -> String {
        format!("{SHAPES}{call}")
    }
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_check(&args, "33", |c, side| {
        let g9 = load(c)?;
        let group = groups(c)?;
        let mut s = State { g9, fig: Fig::default(), group, shapes: Vec::new(), first: Value::Null, second: Value::Null };
        whole(c, side, &mut s)?;
        dial(c, side, &mut s)?;
        let first = s.first.clone();
        set_shape(side, &s, &[(&first, 1.0)]);
        send_back(c, side, &s, 1, &[(first, 1.0)])?;
        again(c, side, &s);
        pose_refused(c, side);
        apply(c, side, &s)?;
        pose_update(c, side, &s);
        let (first, second) = (s.first.clone(), s.second.clone());
        set_shape(side, &s, &[(&first, 0.0), (&second, 1.0)]);
        send_back(c, side, &s, 2, &[(first, 0.0), (second, 1.0)])?;
        quit_blender(c, side);
        Ok(())
    })
}

fn groups(c: &mut DazCheck) -> Result<String, Stop> {
    let none = folder(c, "pkg-none");
    let call = daz_long(c, "export_to_blender", json!({"nodes": [FIGURE_NODE], "folder": none, "sliders": ["No Such Group"]}));
    let shapes = shape_groups(&call.text);
    c.data.insert("shape_groups".into(), json!(shapes));
    c.must("an unknown slider group's refusal lists Genesis 9's shape groups (rule D11)", !shapes.is_empty(),
        json!(clip(&call.text, 800)))?;
    let group = if shapes.iter().any(|g| g == PREFERRED) { PREFERRED.to_string() } else { shapes[0].clone() };
    let refused = folder(c, "pkg-refused");
    let call = daz_long(c, "export_to_blender", json!({"nodes": [FIGURE_NODE], "folder": refused, "update": "sliders",
        "sliders": [group]}));
    c.check("update 'sliders' with a shape group is refused before anything is written (rule D11)",
        is_error(&call.r) && call.text.contains("invalid_arguments") && call.text.contains("cannot add shape groups")
            && !Path::new(&refused).exists(), json!(clip(&call.text, 600)));
    Ok(group)
}

fn whole(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    c.daz("select", json!({"ids": [s.g9]}))?;
    let folder = folder(c, "pkg-whole");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder,
        "sliders": [s.group]}}));
    c.data.insert("whole".into(), json!({"group": s.group, "seconds": round(call.seconds, 1), "result": shown(&call, 800)}));
    let d = call.d();
    c.must(&format!("Genesis 9 with its shirt goes to Blender with the shape group {} (rules D11, S18)", s.group),
        truthy(&get(&d, "import")), shown(&call, 800))?;
    s.fig.keep(c, side, at(&d, "export").clone(), at(&d, "import"))?;
    s.shapes = list(&side.py(&s.shape_code(&format!("_shape({})", lit(&s.fig.rig)))));
    let ok = s.shapes.len() >= 2 && s.shapes.iter().all(|x| {
        py_str(at(x, "key")).starts_with(&s.group) && (number(at(x, "now")) - number(at(x, "value"))).abs() < 1e-6
    });
    c.must("the armature has the group's shape sliders, at their Daz Studio values", ok,
        json!(s.shapes.iter().take(10).collect::<Vec<_>>()))
}

fn dial(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    let at_zero: Vec<Value> = s.shapes.iter().filter(|x| number(at(x, "value")).abs() < 1e-6).cloned().collect();
    let props: Vec<Value> = at_zero.iter().map(|x| at(x, "prop").clone()).collect();
    let moved = side.py(&s.shape_code(&format!("_try({}, {}, {})", lit(&s.fig.rig), lit(&s.fig.mesh), json!(props))));
    let dialled: Map<String, Value> = at_zero.iter().map(|x| (py_str(at(x, "label")), get(&moved, &py_str(at(x, "prop"))))).collect();
    c.data.insert("dial".into(), Value::Object(dialled.clone()));
    let moving: Vec<Value> = at_zero.iter()
        .filter(|x| get(&moved, &py_str(at(x, "prop"))).as_f64().unwrap_or(0.0) > MOVES).cloned().collect();
    c.must("in Blender dialling a shape slider of the group to 1 moves Genesis 9's mesh (two of them at least)",
        moving.len() >= 2, Value::Object(dialled))?;
    (s.first, s.second) = (moving[0].clone(), moving[1].clone());
    c.data.insert("picked".into(), json!([at(&s.first, "label"), at(&s.second, "label")]));
    Ok(())
}

/// The shape sliders (each slider's prop) set to these values in Blender.
fn set_shape(side: &Side, s: &State, to: &[(&Value, f64)]) {
    let values: Map<String, Value> = to.iter().map(|(x, v)| (py_str(at(x, "prop")), json!(v))).collect();
    let values = Value::Object(values);
    let rig = lit(&s.fig.rig);
    side.py(&s.shape_code(&format!("_set({rig}, {values})\n_shape({rig})")));
}

/// send_to_daz of the figure's pose with the shape sliders at `want` (slider, value); the checks of what Daz Studio
/// reads.
fn send_back(c: &mut DazCheck, side: &Side, s: &State, n: u32, want: &[(Value, f64)]) -> Step {
    let content = c.run.join(format!("content-{n}"));
    fs::create_dir_all(&content).expect("the content folder");
    let folder = folder(c, &format!("pkg-back-{n}"));
    let fp0 = op(c, "fingerprint")?;
    let call = blender_long(c, side, "send_to_daz", json!({
        "export": {"object": s.fig.mesh, "pose": true, "content_dir": crate::util::slashes(&content), "folder": folder},
        "import": {"figure": FIGURE_NODE}}));
    let fp1 = op(c, "fingerprint")?;
    let key = format!("to_daz_{n}");
    c.data.insert(key.clone(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 800)}));
    let d = call.d();
    c.must(&format!("send {n}: send_to_daz sends the figure's pose and shape back in one call (rules B14, D12, S18)"),
        call.ok() && keys(&d) == ["daz_pid", "export", "import"], shown(&call, 800))?;
    let (e, i) = (at(&d, "export"), at(&d, "import"));
    let shape = get(e, "shape");
    let shape = if truthy(&shape) { shape } else { json!({}) };
    let rows = list(&get(i, "shapes"));
    let sent = get(&shape, "sent");
    let sent_ok = want.iter().all(|(x, v)| {
        let got = get(&sent, &py_str(at(x, "id")));
        (if got.is_null() { 0.0 } else { number(&got) } - v).abs() < 1e-4
    });
    let wanted: Map<String, Value> = want.iter().map(|(x, v)| (py_str(at(x, "id")), json!(v))).collect();
    c.check(&format!("send {n}: the export's result names the shape it sent: every shape slider, the dialled ones at \
        their Blender values (rule B14)"), py_eq(&get(&shape, "sliders"), &json!(s.shapes.len())) && sent_ok,
        json!({"shape": shape, "want": wanted}));
    let all = assets(&get(e, "manifest"));
    let kinds: Vec<Value> = all.iter().map(|a| get(a, "type")).collect();
    let preset = all.iter().find(|a| get(a, "type") == "shape").cloned();
    let index = |kind: &str| kinds.iter().position(|k| k == kind);
    c.check(&format!("send {n}: the package holds a shape preset, before the pose (DazBlenderBridge 21.2c)"),
        preset.as_ref().is_some_and(|p| get(p, "path").as_str().is_some_and(|path| Path::new(path).is_file()))
            && index("pose").is_some() && index("shape") < index("pose"), json!(kinds));
    if let Some(Value::Object(rec)) = c.data.get_mut(&key) {
        rec.insert("shapes".into(), json!(rows));
    }
    // changed and unlocked (how many controls Ferry's loader found locked or clamped) are recorded, not judged
    c.check(&format!("send {n}: load_from_blender lists the shape it loaded on Genesis 9 (rule D12)"),
        rows.len() == 1 && truthy(&get(&rows[0], "sliders")) && truthy(&get(&rows[0], "name"))
            && truthy(&get(&rows[0], "figure")), json!(rows));
    let root = root_of(&op(c, "state")?, &s.g9);
    let values = preset.as_ref().map(|p| pose_values(&get(p, "path"), &json!({}))).unwrap_or_default();
    let (v0, v1) = (get(&fp0, "values"), get(&fp1, "values"));
    let (v0, v1) = (v0.as_object().cloned().unwrap_or_default(), v1.as_object().cloned().unwrap_or_default());
    // name -> [the preset's value, what Daz Studio showed before, after]
    let mut read = Map::new();
    for ((who, name), v) in &values {
        if *who == Who::Morph {
            read.insert(name.clone(), json!([v, daz_value(&v0, &root, name), daz_value(&v1, &root, name)]));
        }
    }
    let off: Map<String, Value> = read.iter().filter(|(_, r)| {
        r[2].is_null() || (number(&r[2]) - number(&r[0])).abs() > VALUE
    }).map(|(k, r)| (k.clone(), r.clone())).collect();
    if let Some(Value::Object(rec)) = c.data.get_mut(&key) {
        rec.insert("daz_reads".into(), Value::Object(read.clone()));
        if !off.is_empty() {
            // where Daz Studio keeps them, for the record
            let found: Map<String, Value> = off.keys().map(|k| {
                (k.clone(), json!(v1.keys().filter(|x| x.contains(k.as_str())).take(6).collect::<Vec<_>>()))
            }).collect();
            rec.insert("keys".into(), Value::Object(found));
        }
    }
    c.check(&format!("send {n}: Daz Studio reads every value of the shape preset on Genesis 9 (rule D12)"),
        !read.is_empty() && off.is_empty(), json!({"off": off, "count": read.len()}));
    Ok(())
}

fn again(c: &mut DazCheck, side: &Side, s: &State) {
    let content = c.run.join("content-again");
    fs::create_dir_all(&content).expect("the content folder");
    let folder = folder(c, "pkg-again");
    let call = blender_long(c, side, "export_to_daz", json!({"object": s.fig.mesh, "pose": true,
        "content_dir": crate::util::slashes(&content), "folder": folder}));
    let e = call.data.clone().filter(truthy);
    let kinds: Vec<Value> = e.as_ref().map(|e| assets(&get(e, "manifest")).iter().map(|a| get(a, "type")).collect())
        .unwrap_or_default();
    c.data.insert("again".into(), json!({"result": shown(&call, 800), "kinds": kinds}));
    let has = |kind: &str| kinds.iter().any(|k| k == kind);
    c.check("export_to_daz again with nothing changed sends no shape preset: the first send noted it on the armature \
        (rule B14, DazBlenderBridge's shape_sent)",
        e.as_ref().is_some_and(|e| e.get("shape").is_none()) && has("pose") && !has("shape"),
        json!({"kinds": kinds, "e": e}));
}

fn pose_refused(c: &mut DazCheck, side: &Side) {
    let s0 = side.state();
    let folder = folder(c, "pkg-pose-dialled");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}}));
    c.data.insert("pose_refused".into(), shown(&call, 1200));
    let s1 = side.state();
    c.check("send_to_blender with update 'pose' while the shape is only dialled in Blender is refused with \
        DazBlenderBridge's reason, and Blender is left as it was (rules B13, S18)",
        is_error(&call.r) && call.text.contains("applied in Blender") && py_eq(&s1, &s0),
        json!({"text": clip(&call.text, 800), "state": first(diff(&s0, &s1, ""), 5)}));
}

fn apply(c: &mut DazCheck, side: &Side, s: &State) -> Step {
    let done = side.py(&APPLY.replace("RIG", &lit(&s.fig.rig)));
    c.data.insert("apply".into(), done.clone());
    c.must("Blender: DazBlenderBridge's Apply Shape to Rest Pose makes the dialled shape the rest shape",
        done == json!(["FINISHED"]), done)
}

fn pose_update(c: &mut DazCheck, side: &Side, s: &State) {
    let read = s.shape_code(&format!("_shape({})", lit(&s.fig.rig)));
    let before = side.py(&read);
    let folder = folder(c, "pkg-pose");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}}));
    c.data.insert("pose_update".into(), json!({"seconds": round(call.seconds, 1), "result": shown(&call, 800),
        "shapes": before}));
    let i = get(&call.d(), "import");
    let updated = list(&get(&i, "updated"));
    c.check("send_to_blender with update 'pose' at the shape Blender applied and sent is not refused: it updates the \
        same figure (rules D11, B13)",
        get(&i, "update") == "pose" && updated.len() == 1 && get(&updated[0], "armature") == s.fig.rig.as_str(),
        shown(&call, 800));
    let after = side.py(&read);
    let now = |v: &Value| -> Vec<Value> { list(v).iter().map(|x| get(x, "now")).collect() };
    c.check("the shape sliders in Blender are as before the pose update", py_eq(&json!(now(&after)), &json!(now(&before))),
        first(diff(&before, &after, ""), 5));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_shape_groups_are_read_as_the_regex_read_them() {
        let text = r#"invalid_arguments: sliders: no group "No Such Group"; shape groups (never in \"all\"): /Actor/People/Feminine, /Actor/Bodies"}"#;
        assert_eq!(shape_groups(text), ["/Actor/People/Feminine", "/Actor/Bodies"]);
        let text = "shape groups (never in 'all'): /A, /B\nnext";
        assert_eq!(shape_groups(text), ["/A", "/B\nnext"]);
        // more than three characters around "all", or none: not the list
        assert!(shape_groups("shape groups (never in ''''all'): /A").is_empty());
        assert!(shape_groups("shape groups (never in all): /A").is_empty());
    }

    #[test]
    fn a_shape_preset_name_is_read_from_a_morph_or_the_figure_node() {
        let values: Map<String, Value> = serde_json::from_value(json!({"Genesis9~Feminine/Value": 1.0,
            "Genesis9/Feminine_figure_ctrl": 0.5})).unwrap();
        assert_eq!(daz_value(&values, "Genesis9", "Feminine"), json!(1.0));
        assert_eq!(daz_value(&values, "Genesis9", "Feminine_figure_ctrl"), json!(0.5));
        assert_eq!(daz_value(&values, "Genesis9", "None"), Value::Null);
    }
}
