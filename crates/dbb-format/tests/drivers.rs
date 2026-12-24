// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `drivers`: what an importer into Blender drives by a figure's controls (spec/FORMAT.md "Controls", "Sliders"),
//! worked out by hand for a bone or two. How Blender's drivers then move the figure is tested in Blender
//! (tests/blender/test_sliders_synth.py, check_shape_scale.py).

mod common;

use common::*;
use dbb_format::drivers::{self as D, Place, Reads, Set};
use dbb_format::value::Value;
use std::collections::HashSet;

/// A slider at `value`
fn slider(id: &str, value: f64) -> String {
    format!(r#"{{"id": "{id}", "slider": true, "value": {value:?}, "clamped": false, "min": 0.0, "max": 1.0, "inputs": []}}"#)
}

/// A bone along Daz's Y (Blender's Z) whose twist axis is Y: its frame is Daz's, X and Y as they are and Z towards the
/// viewer, so each of its Daz channels is the Blender channel of the same letter
fn bone(name: &str, parent: &str, inherits_scale: bool) -> String {
    format!(
        r#"{{"name": "{name}", "parent": {parent}, "center": [0.0, 10.0, 0.0], "end": [0.0, 20.0, 0.0],
            "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "YXZ", "inherits_scale": {inherits_scale}}}"#
    )
}

/// A figure with `bones` and `controls`, and `more` fields (JSON, each followed by a comma)
fn figure(bones: &[String], controls: &[String], more: &str) -> Value {
    j(&format!(
        r#"{{{more} "skeleton": [{}], "controls": [{}], "morphs": [],
            "pose": [{{"bone": "arm", "rotation": [0.0, 0.0, 0.0], "translation": [2.0, 5.0, 7.0]}}]}}"#,
        bones.join(", "),
        controls.join(", ")
    ))
}

fn names(l: &[&str]) -> HashSet<String> {
    l.iter().map(|s| s.to_string()).collect()
}

/// "what = expression {variable: what it reads}" for each job, "what = number" for a constant
fn jobs(plan: &D::Plan) -> Vec<String> {
    plan.jobs
        .iter()
        .map(|job| {
            let place = match &job.place {
                Place::Key(key) => format!("key {key}"),
                Place::Bone(bone, path, i) => format!("{bone} {path}[{i}]"),
            };
            let set = match &job.set {
                Set::To(v) => format!("{v:?}"),
                Set::By(d) => driver(d),
            };
            format!("{place} = {set}")
        })
        .collect()
}

fn driver((expression, variables): &D::Driver) -> String {
    let reads: Vec<String> = variables
        .iter()
        .map(|(name, r)| match r {
            Reads::Bone(b, i) => format!("{name}: bone {b}[{i}]"),
            Reads::Slider(id) => format!("{name}: slider {}", id.py_str()),
            Reads::Control(id) => format!("{name}: control {}", id.py_str()),
        })
        .collect();
    format!("{expression} {{{}}}", reads.join(", "))
}

/// The plan for `chain` on a rig with the bones of its last figure and the helper bones `helpers`, and a mesh with the
/// shape keys `keys`
fn plan(chain: &[Value], helpers: &[&str], keys: &[&str], driven_only: bool) -> D::Plan {
    let bones = get(chain.last().unwrap(), "skeleton").as_list().unwrap().clone();
    let mut posed = names(helpers);
    posed.extend(bones.iter().map(|b| get(b, "name").py_str()));
    let have = D::Have { bones: &bones, posed: &posed, keys: &names(keys) };
    D::plan(chain, &have, driven_only).unwrap().unwrap_or_default()
}

#[test]
fn shape_keys() {
    let mut fig = figure(&[], &[slider("s", 0.5), slider("t", 0.5)], "");
    set(&mut fig, "controls/1/slider", Value::Bool(false)); // a constant
    set(&mut fig, "morphs", j(r#"[
        {"name": "Smile", "kind": "expression", "control": "s"},
        {"name": "Belly", "kind": "expression", "control": "s", "base": 0.25},
        {"name": "Bend", "kind": "corrective", "control": "t"},
        {"name": "No key", "kind": "corrective", "control": "s"},
        {"name": "Mine", "kind": "user", "control": null}]"#));
    let got = plan(&[fig.clone()], &[], &["Smile", "Belly", "Bend", "Mine"], false);
    assert_eq!(jobs(&got), ["key Smile = a {a: slider s}", "key Belly = (-0.25)+a {a: slider s}", "key Bend = 0.5"]);
    let labels: Vec<_> = got.jobs.iter().map(|j| (j.label.as_str(), j.count)).collect();
    assert_eq!(labels, [("expression Smile", Some("expressions")), ("expression Belly", Some("expressions")),
                        ("corrective Bend", Some("correctives"))]);
    // a pose update leaves the keys alone, so nothing is left to drive
    let have = D::Have { bones: &[], posed: &names(&[]), keys: &names(&["Smile"]) };
    assert!(D::plan(&[fig], &have, true).unwrap().is_none());
}

#[test]
fn bone_channels() {
    let channel = |channel: &str, axis: &str| {
        format!(r#"{{"bone": "arm", "channel": "{channel}", "axis": "{axis}", "control": "s"}}"#)
    };
    let more = format!(
        r#""driven_channels": [{}, {}], "offset_channels": [{}],
           "driven_pivots": [{{"bone": "arm", "axis": "y", "control": "s"}}, {{"bone": "arm", "axis": "y", "point": "end", "control": "s"}}],"#,
        channel("rotation", "x"),
        channel("translation", "y"),
        channel("rotation", "z")
    );
    let mut fig = figure(&[bone("arm", "null", true)], &[slider("s", 0.0)], &more);
    let helpers = ["arm.dbb_offset", "arm.dbb_pivot+", "arm.dbb_pivot-"];
    // degrees to radians; cm to metres; a centre 10 cm up goes from there to where the control says, and back
    let want = [
        "arm rotation_euler[0] = 0.01745329252*a {a: slider s}",
        "arm location[1] = 0.01*a {a: slider s}",
        "arm.dbb_offset rotation_euler[2] = 0.01745329252*a {a: slider s}",
        "arm.dbb_pivot+ location[1] = (-0.1)+0.01*a {a: slider s}",
        "arm.dbb_pivot- location[1] = 0.1+(-0.01)*a {a: slider s}",
    ];
    let got = plan(&[fig.clone()], &helpers, &[], false);
    assert_eq!(jobs(&got), want);
    let counts: Vec<_> = got.jobs.iter().filter_map(|j| j.count).collect();
    assert_eq!(counts, ["channels", "channels", "offsets", "pivots"]);
    assert_eq!(jobs(&plan(&[fig.clone()], &helpers, &[], true)), want[..2]); // a pose update
    assert_eq!(jobs(&plan(&[fig.clone()], &helpers[..2], &[], false)), want[..4]);
    assert_eq!(jobs(&plan(&[fig.clone()], &[], &[], false)), want[..2]);

    // turned about Z by the angle of a 3-4-5 triangle: Blender's X is (0.6, 0.8) of Daz's X and Y, its Y (-0.8, 0.6).
    // Daz's X is driven; the 5 cm on Y stay, 0.8 and 0.6 of them on the two
    let turned = "[0.8944271909999159, 0.0, 0.0, 0.4472135954999579]";
    set(&mut fig, "skeleton/0/orientation", j(turned));
    set(&mut fig, "skeleton/0/end", j("[-8.0, 16.0, 0.0]"));
    set(&mut fig, "driven_channels", j(&format!("[{}]", channel("translation", "x"))));
    let want = ["arm location[0] = 0.04+0.006*a {a: slider s}", "arm location[1] = 0.03+(-0.008)*a {a: slider s}"];
    assert_eq!(jobs(&plan(&[fig], &[], &[], false)), want);
}

#[test]
fn a_formula_reads_a_bone() {
    // twice the arm's X rotation in degrees: 2 * 180 / pi of Blender's radians
    let half = r#"{"id": "c", "slider": false, "value": 0.0, "clamped": false, "min": 0.0, "max": 1.0, "inputs": [
        {"op": "add", "source": {"bone": "arm", "channel": "rotation", "axis": "x"}, "scalar": 2.0, "addend": 0.0}]}"#;
    let mut fig = figure(&[bone("arm", "null", true)], &[half.into()], "");
    set(&mut fig, "morphs", j(r#"[{"name": "Bend", "kind": "corrective", "control": "c"}]"#));
    assert_eq!(jobs(&plan(&[fig], &[], &["Bend"], false)), ["key Bend = 114.591559*a {a: bone arm[0]}"]);
}

#[test]
fn scales() {
    let bones = [bone("arm", "null", true), bone("hand", r#""arm""#, false)];
    let more = r#""scale_channels": [{"bone": "arm", "control": "s"}],"#;
    let body = figure(&bones, &[slider("s", 1.0)], more);
    let helpers = ["arm.dbb_offset", "hand.dbb_offset", "arm.dbb_figure"];
    // the arm by its control; the hand does not inherit that
    let arm: Vec<String> = (0..3).map(|i| format!("arm.dbb_offset scale[{i}] = a {{a: slider s}}")).collect();
    let hand: Vec<String> = (0..3).map(|i| format!("hand.dbb_offset scale[{i}] = 1.0/a {{a: slider s}}")).collect();
    let got = plan(&[body.clone()], &helpers, &[], false);
    assert_eq!(jobs(&got), [arm.clone(), hand.clone()].concat());
    assert_eq!(got.jobs.iter().filter_map(|j| j.count).collect::<Vec<_>>(), ["scales"; 2]);
    // a dress with a hand and a ribbon of its own: the hand is the figure's to scale, the ribbon divides by its arm
    let ribbon = bone("ribbon", r#""arm""#, false);
    let dress = figure(&[bones[0].clone(), bones[1].clone(), ribbon.clone()], &[], "");
    let mut rig = body.clone();
    list(&mut rig, "skeleton").push(j(&ribbon));
    let have = D::Have {
        bones: get(&rig, "skeleton").as_list().unwrap(),
        posed: &names(&["hand.dbb_offset", "ribbon.dbb_offset"]),
        keys: &names(&[]),
    };
    let own: Vec<String> = D::owned_scale_helpers(&[dress.clone(), body.clone()], have.bones).unwrap().into_iter().map(|h| h.0).collect();
    assert_eq!(own, ["ribbon"]);
    let got = D::plan(&[dress, body.clone()], &have, false).unwrap().unwrap();
    assert_eq!(jobs(&got)[0], "ribbon.dbb_offset scale[0] = 1.0/a {a: slider s}");
    // the figure's own scale, sent as 0.8: its root bones' helpers scale by the control over that
    let more = r#""scale_channels": [{"bone": null, "control": "s"}],"#;
    let mut whole = figure(&bones, &[slider("s", 0.8)], more);
    let got = plan(&[whole.clone()], &helpers, &[], false);
    let want: Vec<String> = (0..3).map(|i| format!("arm.dbb_figure scale[{i}] = 1.25*a {{a: slider s}}")).collect();
    assert_eq!((jobs(&got), got.figure_scale), (want, Some(0.8)));
    set(&mut whole, "controls/0/value", Value::Float(0.0));
    let got = plan(&[whole], &helpers, &[], false);
    assert_eq!((jobs(&got), got.figure_scale), (vec![], None));
    assert_eq!(got.problems, ["the figure's scale is 0 and is not driven"]);
    // a bone scaled by a constant 0 leaves what divides by it out
    let mut fixed = body;
    set(&mut fixed, "controls/0/slider", Value::Bool(false));
    set(&mut fixed, "controls/0/value", Value::Float(0.0));
    let got = plan(&[fixed], &helpers, &[], false);
    assert_eq!(jobs(&got), (0..3).map(|i| format!("arm.dbb_offset scale[{i}] = 0.0")).collect::<Vec<_>>());
    assert_eq!(got.problems, ["hand scale not driven: control 's' is 0 and divides"]);
}

#[test]
fn controls_of_their_own() {
    // a sum of 40 sliders is too long for one expression: it is shared out to hidden properties, made before their reader
    let ids: Vec<String> = (0..40).map(|i| format!("slider number {i}")).collect();
    let inputs: Vec<String> = ids
        .iter()
        .map(|id| format!(r#"{{"op": "add", "source": {{"control": "{id}"}}, "scalar": 0.123456789, "addend": 0.0}}"#))
        .collect();
    let sum = format!(
        r#"{{"id": "sum", "slider": false, "value": 0.0, "clamped": false, "min": 0.0, "max": 1.0, "inputs": [{}]}}"#,
        inputs.join(", ")
    );
    let mut controls: Vec<String> = ids.iter().map(|id| slider(id, 0.0)).collect();
    controls.push(sum);
    let mut fig = figure(&[], &controls, "");
    set(&mut fig, "morphs", j(r#"[{"name": "Bend", "kind": "corrective", "control": "sum"}]"#));
    let got = plan(&[fig], &[], &["Bend"], false);
    assert_eq!(got.problems.len(), 0);
    assert!(got.hidden.len() >= 2, "{}", got.hidden.len());
    let mut made = HashSet::new();
    let mut read = HashSet::new();
    let all = got.hidden.iter().map(|(id, d)| (Some(id.py_str()), d)).chain(got.jobs.iter().map(|j| match &j.set {
        Set::By(d) => (None, d),
        set => panic!("{set:?}"),
    }));
    for (id, (expression, variables)) in all {
        assert!(expression.len() <= 255, "{expression}");
        for (_, reads) in variables {
            match reads {
                Reads::Control(id) => assert!(made.contains(&id.py_str()), "{id:?} is read before it is made"),
                Reads::Slider(id) => assert!(read.insert(id.py_str()), "{id:?} is read twice"),
                reads => panic!("{reads:?}"),
            }
        }
        made.extend(id);
    }
    assert_eq!(read, ids.into_iter().collect());
    assert!(made.iter().all(|id| id == "sum" || id.contains('#')), "{made:?}");
}
