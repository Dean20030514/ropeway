// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `arkit`: the ARKit names and the sliders of Genesis 9, 8.1, 8 and 3 they reach (spec/FORMAT.md "ARKit names", plan
//! item 9.3, root plan item 107; was tests/test_arkit.py, plan item 29.3).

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

/// A table for figures with a slider made for each name, as (name, modifier, weight)
fn one_each(figure: &str) -> Vec<(&'static str, String, f64)> {
    let table = A::table_of(figure);
    let one = |name: &'static str| match &table.controls(name)[..] {
        [(modifier, weight)] => (name, modifier.clone(), *weight),
        terms => panic!("{figure} {name}: {terms:?}"),
    };
    A::NAMES.into_iter().map(one).collect()
}

/// What is wrong with an ARKit -> Genesis 9 table (name, modifier, weight): sides and signs
fn table_problems(table: &[(&str, String, f64)]) -> Vec<String> {
    let mut out = Vec::new();
    for (name, modifier, weight) in table {
        let (name, modifier, weight) = (*name, modifier.as_str(), *weight);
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
    A::layer(controls, figure, &|n| Ok(A::table_of(figure).controls(n))).unwrap()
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
    assert_eq!(one_each("Genesis9").iter().map(|(_, m, _)| m.as_str()).collect::<HashSet<_>>().len(), 46);
    // every row of every table is of a name (a misspelt one would be a name without a slider), and there is one only
    for table in &A::TABLES {
        let rows: Vec<&str> = table.rows.iter().map(|(n, _)| *n).collect();
        assert_eq!(rows.iter().collect::<HashSet<_>>().len(), rows.len(), "{}", table.figure);
        for row in rows {
            let of_row = |n: &&str| *n == row || side(n).is_some_and(|s| row == n.replace(s, "{side}"));
            assert!(A::NAMES.iter().any(of_row), "{}: {row}", table.figure);
        }
    }
}

#[test]
fn table_of_a_figure() {
    // Daz numbers a second figure's name; a figure of no known kind is looked up as Genesis 9, which finds what it has
    for (figure, want) in [
        ("Genesis9", "Genesis9"),
        ("Genesis9_2", "Genesis9"),
        ("Genesis8_1Female", "Genesis8_1"),
        ("Genesis8_1Male", "Genesis8_1"),
        ("Genesis8Female", "Genesis8"),
        ("Genesis8Male_2", "Genesis8"),
        ("Genesis3Female", "Genesis3"),
        ("Genesis3Male", "Genesis3"),
        ("Genesis2Female", "Genesis9"),
        ("", "Genesis9"),
    ] {
        assert_eq!(A::table_of(figure).figure, want, "{figure}");
    }
    let exact: Vec<&str> = A::TABLES.iter().filter(|t| t.exact).map(|t| t.figure).collect();
    assert_eq!(exact, ["Genesis9", "Genesis8_1"]);
}

#[test]
fn genesis9_table() {
    assert_eq!(table_problems(&one_each("Genesis9")), Vec::<String>::new());
}

/// Genesis 8.1: a slider made for each name (its own files, work/audit-20261225/research-g8g3.md 2.1), checked against
/// the words of the names: the eyes' and the jaw's controls, the tongue, and `facs_bs_<Name>_div2` for the rest.
#[test]
fn genesis81_table() {
    for (name, modifier, weight) in one_each("Genesis8_1Female") {
        let capital = format!("{}{}", name[..1].to_uppercase(), &name[1..]);
        let (want, sign) = match name {
            "eyeLookUpLeft" => ("facs_ctrl_EyeLookUp-DownLeft".to_string(), 1.0),
            "eyeLookDownLeft" => ("facs_ctrl_EyeLookUp-DownLeft".to_string(), -1.0),
            "eyeLookUpRight" => ("facs_ctrl_EyeLookUp-DownRight".to_string(), 1.0),
            "eyeLookDownRight" => ("facs_ctrl_EyeLookUp-DownRight".to_string(), -1.0),
            "eyeLookInLeft" => ("facs_ctrl_EyeLookSide-SideLeft".to_string(), 1.0),
            "eyeLookOutLeft" => ("facs_ctrl_EyeLookSide-SideLeft".to_string(), -1.0),
            "eyeLookInRight" => ("facs_ctrl_EyeLookSide-SideRight".to_string(), -1.0),
            "eyeLookOutRight" => ("facs_ctrl_EyeLookSide-SideRight".to_string(), 1.0),
            "browInnerUp" | "cheekPuff" => (format!("facs_ctrl_{capital}"), 1.0),
            "tongueOut" => ("facs_bs_TongueOut".to_string(), 1.0),
            n if ["eyeBlink", "eyeWide", "jaw"].iter().any(|p| n.starts_with(p)) => (format!("facs_jnt_{capital}"), 1.0),
            _ => (format!("facs_bs_{capital}_div2"), 1.0),
        };
        assert_eq!((modifier, weight), (want, sign), "{name}");
    }
}

/// Genesis 8 and 3: put together from their pose controls. Left and right are the same controls with the sides
/// changed, the same weights but for a control that turns to one side; the tongue and Genesis 3's mouthClose have none.
#[test]
fn older_tables() {
    let one_way = ["eCTRLEyesSideSide", "eCTRLJawSide-Side", "eCTRLMouthSide-Side"]; // to the figure's left or right
    for figure in ["Genesis8Female", "Genesis3Male"] {
        let table = A::table_of(figure);
        let none: Vec<&str> = A::NAMES.into_iter().filter(|n| table.controls(n).is_empty()).collect();
        assert_eq!(none, if figure.starts_with("Genesis3") { vec!["mouthClose", "tongueOut"] } else { vec!["tongueOut"] });
        for name in A::NAMES {
            let Some(base) = name.strip_suffix("Left") else { continue };
            let mirrored = |(m, w): &(String, f64)| match m.strip_suffix('L') {
                Some(m) => (format!("{m}R"), *w),
                None => (m.clone(), if one_way.contains(&m.as_str()) { -w } else { *w }),
            };
            let left: Vec<_> = table.controls(name).iter().map(mirrored).collect();
            assert_eq!(left, table.controls(&format!("{base}Right")), "{figure} {name}");
        }
        assert!(A::NAMES.iter().flat_map(|n| table.controls(n)).all(|(_, w)| w != 0.0 && w.abs() <= 1.0));
    }
    // opposite meanings of one name (research-g8g3.md 2.4)
    let of = |figure: &str, name: &str| A::table_of(figure).controls(name)[0].clone();
    for name in ["jawLeft", "jawRight", "mouthLowerDownLeft", "mouthShrugLower"] {
        let (eight, three) = (of("Genesis8Male", name), of("Genesis3Male", name));
        assert_eq!(eight.0, three.0, "{name}");
        assert!(eight.1 * three.1 < 0.0, "{name}");
    }
}

/// Genesis 8's and 3's eye controls turn both eyes (20 degrees to the figure's right, 25 degrees inwards, 16 up, from
/// their files); put together they turn one eye sideways alone, 30 degrees as Genesis 8.1 does.
#[test]
fn older_eyes() {
    for figure in ["Genesis8Female", "Genesis3Male"] {
        let turn = |names: &[(&str, f64)]| {
            let (mut left, mut right, mut up) = (0.0, 0.0, 0.0); // about their Y, positive to the figure's right; X
            let mut own: HashMap<String, f64> = HashMap::new();
            for (name, value) in names {
                for (control, weight) in A::table_of(figure).controls(name) {
                    *own.entry(control).or_default() += weight * value;
                }
            }
            for (control, v) in own {
                let v = v.clamp(-1.0, 1.0);
                match control.as_str() {
                    "eCTRLEyesSideSide" => (left, right) = (left + 20.0 * v, right + 20.0 * v),
                    "eCTRLEyesCrossed" => (left, right) = (left + 25.0 * v, right - 25.0 * v),
                    "eCTRLEyesUpDown" => up += 16.0 * v,
                    other => panic!("{other}"),
                }
            }
            [left, right, up].map(|a: f64| (a * 1e6).round() / 1e6)
        };
        assert_eq!(turn(&[("eyeLookInLeft", 1.0)]), [30.0, 0.0, 0.0]);
        assert_eq!(turn(&[("eyeLookOutLeft", 1.0)]), [-30.0, 0.0, 0.0]);
        assert_eq!(turn(&[("eyeLookInRight", 1.0)]), [0.0, -30.0, 0.0]);
        assert_eq!(turn(&[("eyeLookOutRight", 1.0)]), [0.0, 30.0, 0.0]);
        // both to one side: as far as the control goes
        assert_eq!(turn(&[("eyeLookInLeft", 0.5), ("eyeLookOutRight", 0.5)]), [15.0, 15.0, 0.0]);
        assert_eq!(turn(&[("eyeLookInLeft", 1.0), ("eyeLookOutRight", 1.0)]), [20.0, 20.0, 0.0]);
        // up and down: both eyes, the two names together
        assert_eq!(turn(&[("eyeLookUpLeft", 0.5), ("eyeLookUpRight", 0.5)]), [0.0, 0.0, 10.0]);
        assert_eq!(turn(&[("eyeLookDownLeft", 1.0), ("eyeLookDownRight", 1.0)]), [0.0, 0.0, -16.0]);
    }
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
    for (name, modifier, weight) in bad {
        let entry = (name, modifier.to_string(), weight);
        let table: Vec<_> = one_each("Genesis9").into_iter().map(|e| if e.0 == name { entry.clone() } else { e }).collect();
        assert!(!table_problems(&table).is_empty(), "{name}");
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
    assert!(lay.none.is_empty() && !lay.approximate);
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

/// A name of several controls needs them all, and a slider several names reach has them all (root plan item 107).
#[test]
fn several_controls() {
    let ids = ["eCTRLMouthSmileSimpleL", "eCTRLMouthCornerUp-DownL", "eCTRLLipsPucker-Pressed", "eCTRLMouthCornerUp-DownR"];
    let controls = ids.map(|m| control(&format!("Genesis8Female:{m}"), -1.0, 1.0, true));
    let lay = layer(&controls, "Genesis8Female");
    // mouthStretch also needs Wide-Narrow, the right smile its own Simple
    assert!(lay.approximate);
    assert_eq!(lay.names, ["mouthPucker", "mouthSmileLeft", "mouthFrownLeft", "mouthFrownRight", "mouthDimpleLeft",
        "mouthPressLeft", "mouthPressRight"]);
    assert!(lay.missing.iter().any(|n| n == "mouthSmileRight") && lay.missing.iter().any(|n| n == "mouthStretchLeft"));
    let corner = lay.targets.iter().find(|t| t.id.py_str() == "Genesis8Female:eCTRLMouthCornerUp-DownL").unwrap();
    let terms: Vec<_> = corner.terms.iter().map(|(n, w)| (n.as_str(), *w)).collect();
    assert_eq!(terms, [("mouthSmileLeft", 1.0), ("mouthFrownLeft", -0.6), ("mouthPressLeft", 0.79)]);
    // Genesis 3: the same words are other controls, and two names have none at all
    let lay = layer(&[control("Genesis3Male:eCTRLJawOut-In", -1.0, 1.0, true)], "Genesis3Male");
    assert_eq!((lay.names, lay.none), (vec!["jawForward".to_string()], ["mouthClose", "tongueOut"].map(String::from).to_vec()));
    assert_eq!(lay.missing.len(), 49);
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
