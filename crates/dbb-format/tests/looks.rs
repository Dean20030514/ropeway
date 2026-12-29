// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Whether a material is still what an import built (`looks`, plan item 100). States as blender/ropeway/looks.py makes
//! them.

mod common;

use common::*;
use dbb_format::looks;
use dbb_format::value::Value;
use dbb_format::{Error, Result};

const PICTURE: &str = r#"{"file": "d:\\lib\\skin.png", "space": "sRGB", "alpha": "NONE", "size": 900, "packed": false, "painted": false}"#;

/// Output <- Principled <- two pictures of one Mapping node; a Value node stands loose.
fn state() -> String {
    format!(
        r#"{{"set": {{"thickness_mode": "SPHERE"}}, "nodes": [
        {{"type": "Output", "set": {{"is_active": true}}, "in": {{"Surface": {{"from": [1, "BSDF"]}}, "Thickness": 0.0}}}},
        {{"type": "Principled", "set": {{"distribution": "GGX"}}, "in": {{"Base Color": {{"from": [2, "Color"]}},
            "Roughness": {{"from": [3, "Color"]}}, "IOR": 1.5, "Tint": [1.0, 0.5, 0.25, 1.0]}}}},
        {{"type": "Image", "set": {{"image": {PICTURE}, "projection": "FLAT"}}, "in": {{"Vector": {{"from": [4, "Vector"]}}}}}},
        {{"type": "Image", "set": {{"image": null, "projection": "FLAT"}}, "in": {{"Vector": {{"from": [4, "Vector"]}}}}}},
        {{"type": "Mapping", "set": {{}}, "in": {{"Scale": [2.0, 2.0, 2.0]}}}},
        {{"type": "Value", "set": {{}}, "in": {{"> Value": 0.3}}}}]}}"#
    )
}

/// Asks nothing of a new node.
fn none(kind: &str, input: &str) -> Result<Value> {
    panic!("a new {kind}'s {input} was asked for")
}

fn same(a: &str, b: &str) -> bool {
    looks::same(&j(a), &j(b), &mut none).unwrap()
}

/// `state()` with `from` once replaced by `to`, against `state()`.
fn with(from: &str, to: &str) -> bool {
    let s = state();
    assert_eq!(s.matches(from).count(), 1, "{from}");
    same(&s, &s.replace(from, to))
}

#[test]
fn what_nobody_changed() {
    assert!(same(&state(), &state()));
    // a value within its size's rounding, a number instead of a flag, a setting another Blender added or dropped
    assert!(with(r#""IOR": 1.5"#, r#""IOR": 1.500014"#));
    assert!(with(r#""is_active": true"#, r#""is_active": 1"#));
    assert!(with(r#""distribution": "GGX""#, r#""distribution": "GGX", "new": 7"#));
    assert!(with(r#""distribution": "GGX""#, r#""new": 7"#));
    // the library moved: the same name and size elsewhere
    assert!(with(r"d:\\lib\\skin.png", r"e:/other/skin.png"));
    // the picture packed as it was
    assert!(with(r#""packed": false"#, r#""packed": true"#));
}

#[test]
fn what_somebody_changed() {
    for (from, to) in [
        (r#""IOR": 1.5"#, r#""IOR": 1.50002"#),
        (r#"[1.0, 0.5, 0.25, 1.0]"#, r#"[1.0, 0.5, 0.26, 1.0]"#),
        (r#"[1.0, 0.5, 0.25, 1.0]"#, r#"[1.0, 0.5, 0.25]"#),
        (r#""distribution": "GGX""#, r#""distribution": "MULTI""#),
        (r#""thickness_mode": "SPHERE""#, r#""thickness_mode": "SLAB""#),
        (r#""image": null"#, r#""image": "A picture""#),
        (r#""painted": false"#, r#""painted": true"#),
        (r#""space": "sRGB""#, r#""space": "Non-Color""#),
        (r#""alpha": "NONE""#, r#""alpha": "STRAIGHT""#),
        (r"d:\\lib\\skin.png", r"d:\\lib\\other.png"),
        (r#""size": 900, "packed": false"#, r#""size": 901, "packed": true"#),
        // a link cut, made, to another output, and to another node
        (r#""Surface": {"from": [1, "BSDF"]}, "#, r#""Surface": null, "#),
        (r#""IOR": 1.5"#, r#""IOR": {"from": [5, "Value"]}"#),
        (r#""Base Color": {"from": [2, "Color"]}"#, r#""Base Color": {"from": [2, "Alpha"]}"#),
        (r#""Base Color": {"from": [2, "Color"]}"#, r#""Base Color": {"from": [3, "Color"]}"#),
        // the loose node: its value, and what it is
        (r#""> Value": 0.3"#, r#""> Value": 0.4"#),
        (r#""type": "Value""#, r#""type": "RGB""#),
    ] {
        assert!(!with(from, to), "{from} -> {to}");
    }
    let more = state().replace(r#"{"type": "Value""#, r#"{"type": "Value", "set": {}, "in": {"> Value": 1.0}}, {"type": "Value""#);
    assert!(!same(&state(), &more) && !same(&more, &state()));
    // another file of the same name, or of the same size
    let at = |file: &str, size: &str| state().replace(r"d:\\lib\\skin.png", file).replace(r#""size": 900"#, size);
    assert!(!same(&state(), &at(r"e:\\skin.png", r#""size": 901"#)));
    assert!(same(&state(), &at(r"d:\\lib\\skin.png", r#""size": 901"#))); // saved anew where it is: the same picture
}

#[test]
fn the_order_of_the_nodes_does_not_count() {
    let nodes = [
        r#"{"type": "Mix", "set": {}, "in": {"A": {"from": [1, "Out"]}, "B": {"from": [2, "Out"]}}}"#,
        r#"{"type": "RGB", "set": {}, "in": {"> Color": 1.0}}"#,
        r#"{"type": "RGB", "set": {}, "in": {"> Color": 2.0}}"#,
    ];
    let state = |nodes: [&str; 3]| format!(r#"{{"set": {{}}, "nodes": [{}]}}"#, nodes.join(", "));
    let crossed = nodes[0].replace("[1,", "[9,").replace("[2,", "[1,").replace("[9,", "[2,");
    assert!(same(&state(nodes), &state([&crossed, nodes[2], nodes[1]])));
    assert!(!same(&state(nodes), &state([nodes[0], nodes[2], nodes[1]])));
    // one picture for both is not a picture each
    let once = nodes[0].replace("[2,", "[1,");
    assert!(!same(&state([&once, nodes[1], nodes[1]]), &state([nodes[0], nodes[1], nodes[1]])));
}

#[test]
fn an_input_a_later_blender_added() {
    let added = state().replace(r#""IOR": 1.5"#, r#""IOR": 1.5, "Haze": 0.25"#);
    let ask = |fresh: f64| {
        let mut asked = Vec::new();
        let same = looks::same(&j(&state()), &j(&added), &mut |kind, input| {
            asked.push(format!("{kind}/{input}"));
            Ok(Value::Float(fresh))
        });
        (same.unwrap(), asked.join(" "))
    };
    assert_eq!(ask(0.25), (true, "Principled/Haze".into()));
    assert_eq!(ask(0.5), (false, "Principled/Haze".into()));
    // one that is gone does not count; a linked one is an edit without asking
    assert!(looks::same(&j(&added), &j(&state()), &mut none).unwrap());
    assert!(!same(&state(), &added.replace(r#""Haze": 0.25"#, r#""Haze": {"from": [5, "Value"]}"#)));
    // what the question raises comes through
    let failed = looks::same(&j(&state()), &j(&added), &mut |_, _| Err(Error::Value("no such node".into())));
    assert!(matches!(failed, Err(Error::Value(m)) if m == "no such node"));
}
