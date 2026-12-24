// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `arkit`: the ARKit names and their Genesis 9 sliders (spec/FORMAT.md "ARKit names", plan item 9.3; was
//! tests/test_arkit.py, plan item 29.3).

mod common;

use common::*;
use dbb_format::arkit as A;
use dbb_format::sliders;
use dbb_format::value::Value;
use std::collections::{HashMap, HashSet};

/// Directions of Genesis 9's signed controls: the word before the dash is the positive side (Genesis 9's formulas,
/// docs/调研.md part 3, 9.3); the eyes' side-to-side controls are per eye: left positive inwards, right outwards
const SIGNED: [(&str, &str, &str); 7] = [
    ("facs_ctrl_JawLeft-Right", "Left", "Right"),
    ("facs_ctrl_MouthLeft-Right", "Left", "Right"),
    ("facs_ctrl_JawForward-Recess", "Forward", "Recess"),
    ("facs_ctrl_EyeLookUp-DownLeft", "Up", "Down"),
    ("facs_ctrl_EyeLookUp-DownRight", "Up", "Down"),
    ("facs_ctrl_EyeLookSide-SideLeft", "In", "Out"),
    ("facs_ctrl_EyeLookSide-SideRight", "Out", "In"),
];

fn side(name: &str) -> Option<&'static str> {
    if name.ends_with("Left") {
        Some("Left")
    } else if name.ends_with("Right") {
        Some("Right")
    } else {
        None
    }
}

/// What is wrong with an ARKit -> Genesis 9 table (name, modifier, weight): names, sides and signs
fn table_problems(table: &[(&str, &str, f64)]) -> Vec<String> {
    let mut out = Vec::new();
    let names: HashSet<&str> = table.iter().map(|(n, _, _)| *n).collect();
    if names != A::NAMES.iter().copied().collect() || names.len() != table.len() {
        out.push("names differ from Apple's".to_string());
    }
    for &(name, modifier, weight) in table {
        if weight != 1.0 && weight != -1.0 {
            out.push(format!("{name}: weight {weight}"));
        }
        if let Some(&(_, pos, neg)) = SIGNED.iter().find(|(m, _, _)| *m == modifier) {
            let mut word = ["jaw", "mouth", "eyeLook"].iter().find_map(|p| name.strip_prefix(p)).unwrap_or(name);
            let per_eye = modifier.starts_with("facs_ctrl_EyeLook");
            if per_eye {
                // per eye: the side is the eye, the word the direction
                word = word.strip_suffix("Left").or_else(|| word.strip_suffix("Right")).unwrap_or(word);
            }
            let want = if word == pos {
                Some(1.0)
            } else if word == neg {
                Some(-1.0)
            } else {
                None
            };
            if want != Some(weight) {
                out.push(format!("{name}: sign {weight} on {modifier}"));
            }
            if per_eye && side(modifier) != side(name) {
                out.push(format!("{name}: other eye's control {modifier}"));
            }
        } else {
            if weight != 1.0 {
                out.push(format!("{name}: negative weight on one-way {modifier}"));
            }
            if side(name) != side(modifier) {
                out.push(format!("{name}: side of {modifier}"));
            }
            if modifier.splitn(3, '_').nth(2).map(str::to_lowercase) != Some(name.to_lowercase()) {
                out.push(format!("{name}: modifier {modifier}"));
            }
        }
    }
    out
}

fn control(cid: &str, lo: f64, hi: f64, slider: bool) -> Value {
    j(&format!(
        r#"{{"id": "{cid}", "label": "{cid}", "group": "/Pose Controls/Head", "value": 0.0, "min": {lo:?}, "max": {hi:?},
            "clamped": true, "slider": {slider}, "inputs": []}}"#
    ))
}

fn layer(controls: &[Value], figure: &str) -> A::Layer {
    A::layer(controls, figure, &A::genesis9).unwrap()
}

/// `values.get(name, 0.0)` of a dict of ARKit values
fn values<'a>(of: &'a [(&'a str, f64)]) -> impl Fn(&Value) -> dbb_format::Result<Value> + 'a {
    move |n: &Value| {
        let v = of.iter().find(|(k, _)| Some(*k) == n.as_str()).map_or(0.0, |(_, v)| *v);
        Ok(Value::Float(v))
    }
}

fn own_value(user: f64, target: &Value, of: &[(&str, f64)]) -> f64 {
    A::own_value(&Value::Float(user), target, &values(of)).unwrap().num().unwrap().f()
}

fn near(a: f64, b: f64) {
    assert!((a - b).abs() < 5e-8, "{a} != {b}");
}

#[test]
fn names() {
    assert_eq!(A::NAMES.len(), 52);
    assert_eq!(A::NAMES.iter().collect::<HashSet<_>>().len(), 52);
    let table: HashSet<&str> = A::GENESIS9.iter().map(|(n, _, _)| *n).collect();
    assert_eq!(table, A::NAMES.iter().copied().collect());
    assert_eq!(A::GENESIS9.iter().map(|(_, m, _)| *m).collect::<HashSet<_>>().len(), 46);
}

#[test]
fn genesis9_table() {
    assert_eq!(table_problems(&A::GENESIS9), Vec::<String>::new());
}

#[test]
fn table_check_catches_mistakes() {
    // negative controls: sides swapped, a sign flipped, the other eye's control, a misnamed morph
    let bad = [
        ("eyeBlinkLeft", "facs_bs_EyeBlinkRight", 1.0),
        ("jawLeft", "facs_ctrl_JawLeft-Right", -1.0),
        ("eyeLookInLeft", "facs_ctrl_EyeLookSide-SideLeft", -1.0),
        ("eyeLookOutRight", "facs_ctrl_EyeLookSide-SideRight", -1.0),
        ("eyeLookUpLeft", "facs_ctrl_EyeLookUp-DownRight", 1.0),
        ("mouthFrownLeft", "facs_bs_MouthStretchLeft", 1.0),
    ];
    for entry in bad {
        let table: Vec<_> = A::GENESIS9.iter().map(|e| if e.0 == entry.0 { entry } else { *e }).collect();
        assert!(!table_problems(&table).is_empty(), "{}", entry.0);
    }
}

#[test]
fn layer_of_a_figure() {
    let controls = [
        control("Genesis9:facs_ctrl_JawLeft-Right", -1.0, 1.0, true),
        control("facs_bs_JawOpen:Value", 0.0, 1.0, true),
        control("facs_ctrl_EyeLookSide-SideLeft:Value", -1.0, 1.0, true),
        control("facs_bs_EyeBlinkLeft:Value", 0.0, 1.0, false),
        control("Genesis9:facs_ctrl_Other", 0.0, 1.0, true),
    ];
    let lay = layer(&controls, "Genesis9");
    assert_eq!(lay.names, ["eyeLookInLeft", "eyeLookOutLeft", "jawLeft", "jawRight", "jawOpen"]);
    assert_eq!(lay.missing.len(), 47);
    assert!(lay.missing.iter().any(|n| n == "eyeBlinkLeft")); // not a slider
    let ids: Vec<String> = lay.targets.iter().map(|t| t.id.py_str()).collect();
    assert_eq!(ids, ["Genesis9:facs_ctrl_JawLeft-Right", "facs_bs_JawOpen:Value", "facs_ctrl_EyeLookSide-SideLeft:Value"]);
    let by_id: HashMap<String, &A::Target> = lay.targets.iter().map(|t| (t.id.py_str(), t)).collect();
    let terms = |id: &str| by_id[id].terms.iter().map(|(n, w)| (n.as_str(), *w)).collect::<Vec<_>>();
    assert_eq!(terms("Genesis9:facs_ctrl_JawLeft-Right"), [("jawLeft", 1.0), ("jawRight", -1.0)]);
    assert_eq!(terms("facs_ctrl_EyeLookSide-SideLeft:Value"), [("eyeLookInLeft", 1.0), ("eyeLookOutLeft", -1.0)]);
    let jaw = by_id["Genesis9:facs_ctrl_JawLeft-Right"];
    assert_eq!((jaw.min, jaw.clamped), (-1.0, true));
    // the figure's node name does not matter, a property of another node is not the figure's
    let renamed: Vec<Value> = controls
        .iter()
        .map(|c| {
            let mut c = c.clone();
            let id = get(&c, "id").py_str().replace("Genesis9:", "Genesis9_2:");
            set(&mut c, "id", Value::str(id));
            c
        })
        .collect();
    assert_eq!(layer(&renamed, "Genesis9_2").names, lay.names);
    assert_eq!(layer(&controls, "Other").names, ["eyeLookInLeft", "eyeLookOutLeft", "jawOpen"]);
    assert!(layer(&[], "Genesis9").names.is_empty());
}

#[test]
fn own_values() {
    let jaw = j(r#"{"id": "J", "min": -1.0, "max": 1.0, "clamped": true, "terms": [["jawLeft", 1.0], ["jawRight", -1.0]]}"#);
    near(own_value(0.0, &jaw, &[("jawLeft", 0.3), ("jawRight", 0.8)]), -0.5);
    near(own_value(0.5, &jaw, &[("jawLeft", 1.0)]), 1.0); // clamped as Daz clamps it
    near(own_value(-0.25, &jaw, &[]), -0.25);
    let mut free = jaw.clone();
    set(&mut free, "clamped", Value::Bool(false));
    near(own_value(0.5, &free, &[("jawLeft", 1.0)]), 1.5);
    // a bound that wins comes back as given: an int stays an int
    let int_max = j(r#"{"id": "J", "min": 0, "max": 1, "clamped": true, "terms": [["jawLeft", 1.0]]}"#);
    assert!(A::own_value(&Value::Float(0.5), &int_max, &values(&[("jawLeft", 1.0)])).unwrap().py_eq(&Value::Int(1)));
    let out = A::own_values(&j(r#"{"J": 0.1, "K": 0.7}"#), &[jaw], &values(&[("jawRight", 0.4)])).unwrap();
    near(get(&out, "J").num().unwrap().f(), -0.3);
    assert!(get(&out, "K").py_eq(&Value::Float(0.7)));
}

/// What Blender ID properties refuse: a list of strings anywhere
fn no_string_lists(x: &Value) -> bool {
    match x {
        Value::Dict(d) => d.iter().all(|(_, v)| no_string_lists(v)),
        Value::List(l) => l
            .iter()
            .all(|v| matches!(v, Value::Dict(_) | Value::Int(_) | Value::Float(_) | Value::Bool(_)) && no_string_lists(v)),
        _ => true,
    }
}

#[test]
fn properties_round_trip() {
    let lay = layer(
        &[control("Genesis9:facs_ctrl_JawLeft-Right", -1.0, 1.0, true), control("facs_bs_JawOpen:Value", 0.0, 1.0, true)],
        "Genesis9",
    )
    .to_value();
    let props = A::to_properties(&lay).unwrap();
    assert!(no_string_lists(&props), "{}", props.repr());
    let back = A::from_properties(&props).unwrap();
    assert!(get(&back, "names").py_eq(get(&lay, "names")), "{}", back.repr());
    assert!(get(&back, "targets").py_eq(get(&lay, "targets")), "{}", back.repr());
    assert!(A::from_properties(&Value::Null).unwrap().py_eq(&j(r#"{"names": [], "targets": []}"#)));
}

#[test]
fn own_property() {
    assert!(A::own_property("Genesis9:facs_ctrl_JawLeft-Right").starts_with("_dbb_own:")); // hidden from the panel
    assert!(A::own_property(&"x".repeat(80)).len() <= sliders::NAME_BYTES);
}
