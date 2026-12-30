// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Validator: the cross-field rules of FORMAT.md from rule 18 on, and lists checked as a whole (plan item 15.1).
//! The rules before 18 are in schema.rs.
//!
//! Test names drop Python's `test_`; RuleTest's `test_<n>_<what>` is `rule_<n>_<what>` (a Rust name cannot start
//! with a digit), as in schema.rs. Its test_30_look_at checks look_at alone: it is in
//! crates/dbb-synth/tests/cube.rs. dbb-synth's samples come from common/samples.rs.

mod common;

use common::*;
use dbb_format::arrays;
use dbb_format::schema;
use dbb_format::value::{Arr, Dict, Other, Value};
use std::fmt::Display;

const GROUP: &str = "schema_rules";
/// RuleTest's `self.fig` in its root
const FIG: &str = "objects/CubeFigure";

fn fx(name: &str) -> Value {
    sample(GROUP, name)
}

/// `sample_d2b()` (common/samples.rs), RuleTest.setUp's root
fn d2b() -> Value {
    fx("d2b")
}

/// A pose update (plan item 14.2, rule 26): the animated cube figure and the shirt that follows it
fn update_sample() -> Value {
    fx("update")
}

/// A slider update (plan item 14.3, rule 26): the Face sliders of the cube figure and the shirt's Grin
fn slider_update_sample() -> Value {
    fx("slider_update")
}

fn st(text: &str) -> Value {
    Value::str(text)
}

fn fl(x: f64) -> Value {
    Value::Float(x)
}

/// A change to a record (a subTest's lambda), and the text an error must contain
type Case = (Box<dyn Fn(&mut Value)>, &'static str);

fn case(change: impl Fn(&mut Value) + 'static, text: &'static str) -> Case {
    (Box::new(change), text)
}

/// Some error contains `text` (`any(text in e for e in errors)`), the panic naming the case
#[track_caller]
fn reported_in(errors: &[String], text: &str, case: impl Display) {
    assert!(errors.iter().any(|e| e.contains(text)), "{case}: {text:?} not in {errors:#?}");
}

/// RuleTest.assertReported
#[track_caller]
fn assert_reported(root: &Value, text: &str) {
    reported(&validate_root(root, true), text);
}

/// RuleTest.assertReported inside a subTest
#[track_caller]
fn assert_reported_in(root: &Value, text: &str, case: impl Display) {
    reported_in(&validate_root(root, true), text, case);
}

/// `assertEqual(_support.validate_root(root), [])`
#[track_caller]
fn assert_valid(root: &Value, case: impl Display) {
    let errors = validate_root(root, true);
    assert!(errors.is_empty(), "{case}: {errors:#?}");
}

/// `schema.validate_manifest(m)`
fn manifest_errors(m: &Value) -> Vec<String> {
    schema::validate_manifest(m, true).expect("validate_manifest raised")
}

/// `assertEqual(schema.validate_manifest(m), [])`
#[track_caller]
fn assert_manifest_valid(m: &Value, case: impl Display) {
    let errors = manifest_errors(m);
    assert!(errors.is_empty(), "{case}: {errors:#?}");
}

/// `d.pop(key, None)` of the dict a path names (its last step the key)
fn discard(root: &mut Value, path: &str) {
    let (parent, key) = path.rsplit_once('/').unwrap_or(("", path));
    dict(root, parent).0.retain(|(k, _)| k != key);
}

/// `d.update(other)` of the dict at `path`
fn update(root: &mut Value, path: &str, other: &Value) {
    let d = dict(root, path);
    for (k, v) in other.as_dict().expect("a dict").iter() {
        d.insert(k, v.clone());
    }
}

/// `s = s[:-4] + suffix` of the str at `path`
fn new_suffix(root: &mut Value, path: &str, suffix: &str) {
    let old: Vec<char> = get(root, path).as_str().expect("a str").chars().collect();
    let new: String = old[..old.len() - 4].iter().collect();
    set(root, path, Value::str(new + suffix));
}

/// `[x[key] for x in root[path]]` of str values
fn strs(root: &Value, path: &str, key: &str) -> Vec<String> {
    get(root, path).items().iter().map(|x| get(x, key).as_str().expect("a str").to_string()).collect()
}

// ------------------------------------------------------------------ RuleTest: FORMAT.md "Rules across fields", one
// test per rule

#[test]
fn rule_34_an_object_on_a_bone() {
    const HAT: &str = "objects/Hat";
    let mut root = d2b();
    assert_valid(&root, "on the figure");
    set(&mut root, "objects/Hat/parent_bone", Value::Null);
    assert_valid(&root, "null");
    set(&mut root, "objects/Hat/parent_bone", st("upper"));
    assert_valid(&root, "on a bone");
    let cases = [
        case(|r| set(r, &format!("{HAT}/parent_bone"), st("elbow")), "objects/Hat.parent_bone: 'elbow' is not a bone of 'CubeFigure'"),
        case(|r| set(r, &format!("{HAT}/parent"), Value::Null), "objects/Hat.parent_bone: needs a parent"),
        case(
            |r| {
                // a prop has no bones
                set(r, &format!("{HAT}/parent"), Value::Null);
                set(r, &format!("{HAT}/parent_bone"), Value::Null);
                set(r, &format!("{FIG}/parent"), st("Hat"));
                set(r, &format!("{FIG}/parent_bone"), st("upper"));
            },
            "objects/CubeFigure.parent_bone: 'Hat' is not a figure",
        ),
    ];
    for (i, (change, text)) in cases.iter().enumerate() {
        let mut r = root.clone();
        change(&mut r);
        assert_reported_in(&r, text, i);
    }
}

#[test]
fn rule_35_sculpts() {
    let sculpts = |rows: &[(&str, f64)]| {
        Value::List(rows.iter().map(|(name, value)| {
            let mut d = Dict::new();
            d.insert("name", st(name));
            d.insert("value", Value::Float(*value));
            Value::Dict(d)
        }).collect())
    };
    let mut root = d2b();
    let morphs = get(&root, &format!("{FIG}/morphs")).items();
    let shape = morphs.iter().find(|m| get(m, "kind").as_str() == Some("shape")).expect("a shape");
    let name = get(shape, "name").as_str().expect("a str").to_string();
    let value = get(shape, "value").num().expect("a number").f();
    let at = format!("{FIG}/sculpts");
    set(&mut root, &at, sculpts(&[(&name, value), ("NotInThePackage", 0.5)]));
    assert_valid(&root, "one with its morph, one without");
    set(&mut root, &at, sculpts(&[("A", 0.0), ("A", 1.0)]));
    assert_reported(&root, "objects/CubeFigure.sculpts[1]: duplicate sculpt 'A'");
    set(&mut root, &at, sculpts(&[(&name, value + 0.25)]));
    assert_reported(&root, &format!("objects/CubeFigure.sculpts[0]: the morph '{name}' is not a shape at that value"));
}

#[test]
fn rule_36_hidden() {
    let faces = |rows: &[i64]| Value::List(rows.iter().map(|i| Value::Int(*i)).collect());
    let mut root = d2b();
    let count = get(&root, &format!("{FIG}/mesh/faces")).items().len() as i64;
    let (always, render) = (format!("{FIG}/hidden_faces"), format!("{FIG}/hidden_faces_render"));
    set(&mut root, &format!("{FIG}/hidden_render"), Value::Bool(true));
    set(&mut root, &always, faces(&[0, count - 1]));
    set(&mut root, &render, faces(&[1]));
    assert_valid(&root, "hidden in renders, with hidden faces");
    set(&mut root, &render, faces(&[1, 0]));
    assert_reported(&root, "objects/CubeFigure.hidden_faces_render[1]: face 0 is listed already");
    set(&mut root, &render, faces(&[count]));
    assert_reported(&root, &format!("objects/CubeFigure.hidden_faces_render[0]: no face {count}"));
    for key in ["hidden_viewport", "hidden_faces"] {
        let mut wrong = update_sample();
        set(&mut wrong, &format!("{FIG}/{key}"), if key == "hidden_faces" { faces(&[]) } else { Value::Bool(false) });
        assert_reported(&wrong, &format!("objects/CubeFigure.{key}: an update has none"));
    }
}

#[test]
fn rule_37_groups_and_instances() {
    const UNIT: &str = "[[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]";
    let mut root = d2b();
    let groups = r#"[{"id": "Set", "name": "Set", "label": "Set", "world_matrix": UNIT, "members": ["CubeFigure", "Inner"]},
        {"id": "Inner", "name": "Inner", "label": "Inner", "world_matrix": UNIT, "members": []}]"#;
    let instances = r#"[{"id": "Copy", "name": "Copy", "label": "Copy", "parent": null, "world_matrix": UNIT,
        "target": "Set", "single": false}, {"id": "Copy-2", "name": "Copy", "label": "Copy",
        "parent": "CubeFigure", "parent_bone": "upper", "world_matrix": UNIT, "target": "CubeFigure",
        "single": true, "items": []}]"#;
    set(&mut root, "manifest/groups", j(&groups.replace("UNIT", UNIT)));
    set(&mut root, "manifest/instances", j(&instances.replace("UNIT", UNIT)));
    assert_valid(&root, "groups and instances");
    for (path, value, want) in [
        ("groups/0/id", r#""CubeFigure""#, "groups[0].id: duplicate id 'CubeFigure'"),
        ("groups/0/id", r#""a b""#, "groups[0].id: 'a b' may use only"),
        ("instances/0/id", r#""Inner""#, "instances[0].id: duplicate id 'Inner'"),
        ("groups/0/members/0", r#""Nobody""#, "groups[0].members[0]: 'Nobody' is not in the package"),
        ("groups/1/members", r#"["CubeFigure"]"#, "groups[1].members[0]: 'CubeFigure' is in a group already"),
        ("groups/1/members", r#"["Set"]"#, "groups[0]: 'Set' is inside itself"),
        ("instances/0/target", r#""Copy-2""#, "instances[0].target: 'Copy-2' is not an object or group in the package"),
        ("instances/0/parent", r#""Set""#, "instances[0].parent: 'Set' is not an object in the package"),
        ("instances/1/parent", "null", "instances[1].parent_bone: needs a parent"),
        ("instances/1/parent_bone", r#""tail""#, "instances[1].parent_bone: 'tail' is not a bone of 'CubeFigure'"),
        ("direction", r#""blender_to_daz""#, "groups, instances: only a daz_to_blender package carries them"),
    ] {
        let mut wrong = root.clone();
        set(&mut wrong, &format!("manifest/{path}"), j(value));
        assert_reported(&wrong, want);
    }
    let mut update = update_sample();
    set(&mut update, "manifest/groups", get(&root, "manifest/groups").clone());
    assert_reported(&update, "groups, instances: a package with an update holds none");
}

#[test]
fn rule_18_strands() {
    let box_mesh = get(&fx("box_prop"), "mesh").clone();
    let figure = fx("cube_figure");
    // as_figure: the hair made a figure (synth.cube_figure()'s fields but id and name), its strands kept
    let as_figure = move |o: &mut Value| {
        let strands = get(o, "strands").clone();
        let d = o.as_dict_mut().expect("a dict");
        for (k, v) in figure.as_dict().expect("a dict").iter() {
            if k != "id" && k != "name" {
                d.insert(k, v.clone());
            }
        }
        d.insert("strands", strands);
    };
    let cases = [
        case(
            move |o| {
                update(o, "mesh", &box_mesh);
                set(o, "source/vertex_count", Value::Int(8));
            },
            "strands belong to a prop without vertices that is not a shell",
        ),
        case(as_figure, "strands belong to a prop without vertices that is not a shell"),
        case(|o| set(o, "materials", j("[]")), "strands need at least one material"),
        case(|o| set(o, "strands/file", st("strands/Other.bin")), "must be 'strands/CubeHair.bin'"),
        case(|o| set(o, "strands/strand_count", Value::Int(0)), "0 strands with"),
        case(|o| set(o, "strands/point_count", Value::Int(21)), "11 strands with 21 points"),
        case(|o| set(o, "strands/surface", st("CubeHair")), "strands cannot follow their own object"),
        case(|o| set(o, "strands/surface", st("Nope")), "'Nope' is not an object in the package"),
        case(|o| set(o, "strands/surface", st("CubePaint")), "'CubePaint' has no faces"),
        case(|o| set(o, "strands/strand_count", fl(1.5)), "expected integer"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        change(at(&mut root, "objects/CubeHair"));
        assert_reported_in(&root, text, format!("case {k}"));
    }
    let mut root = d2b();
    set(&mut root, "objects/CubeHair/strands/surface", Value::Null); // free strands are fine
    assert_valid(&root, "free strands");
}

#[test]
fn rule_20_assets() {
    let cases = [
        case(
            |m| {
                remove(m, "assets/0/material");
            },
            "a displacement asset needs material",
        ),
        case(
            |m| {
                remove(m, "assets/0/displacement_min");
                remove(m, "assets/0/detail_level");
            },
            "needs displacement_min, detail_level",
        ),
        case(|m| set(m, "assets/0/target_geometry_url", Value::Null), "has a target_geometry_url and value null"),
        case(|m| set(m, "assets/0/value", fl(1.0)), "has a target_geometry_url and value null"),
        case(|m| new_suffix(m, "assets/0/path", ".jpg"), "a displacement map is a .png file"),
        case(|m| set(m, "assets/0/displacement_max", fl(-0.25)), "displacement_min must be less than"),
        case(|m| set(m, "assets/0/detail_level", Value::Int(0)), "detail_level: expected 1 to 12"),
        case(|m| set(m, "assets/0/detail_level", Value::Int(13)), "detail_level: expected 1 to 12"),
        case(|m| set(m, "assets/1/material", st("Skin")), "material is only for displacement assets"),
        case(|m| set(m, "assets/2/detail_level", Value::Int(2)), "detail_level is only for displacement assets"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut m = fx("b2d_displacement");
        change(&mut m);
        reported_in(&manifest_errors(&m), text, format!("case {k}"));
    }
    let mut m = fx("b2d_displacement");
    list(&mut m, "assets").truncate(1); // a package of maps alone is fine
    assert_manifest_valid(&m, "maps alone");
}

#[test]
fn rule_32_shape() {
    assert_manifest_valid(&fx("b2d_shape"), "shape");
    let cases = [
        case(|a| set(a, "target_geometry_url", st("/data/x.dsf#x")), "has target_geometry_url and value null"),
        case(|a| set(a, "value", fl(1.0)), "has target_geometry_url and value null"),
        case(|a| new_suffix(a, "path", ".dsf"), "a shape preset is a .duf file"),
        case(|a| set(a, "material", st("Skin")), "material is only for displacement assets"),
        case(|a| set(a, "shown", j("{}")), "shown is only for pose assets"),
        case(|a| set(a, "type", st("shapes")), "type"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut m = fx("b2d_shape");
        change(at(&mut m, "assets/0"));
        reported_in(&manifest_errors(&m), text, format!("case {k}"));
    }
}

#[test]
fn rule_21_clothing() {
    /// `a["saved_path"] = a["content_dir"] + rest`
    fn in_content_dir(m: &mut Value, rest: &str) {
        let dir = get(m, "assets/0/content_dir").as_str().expect("a str").to_string();
        set(m, "assets/0/saved_path", Value::str(dir + rest));
    }
    let cases = [
        case(
            |m| {
                remove(m, "assets/0/projection");
            },
            "a clothing asset needs projection",
        ),
        case(
            |m| {
                remove(m, "assets/0/projection");
                remove(m, "assets/0/saved_path");
            },
            "needs projection, saved_path",
        ),
        case(|m| set(m, "assets/0/target_geometry_url", Value::Null), "has a target_geometry_url and value null"),
        case(|m| set(m, "assets/0/value", fl(0.0)), "has a target_geometry_url and value null"),
        case(|m| set(m, "assets/0/name", st("My Skirt")), "letters, digits and '_' only"),
        case(|m| new_suffix(m, "assets/0/path", ".obj"), "clothing is a .duf file"),
        case(|m| set(m, "assets/0/saved_path", st("D:/Elsewhere/Skirt.duf")), "inside content_dir"),
        case(|m| in_content_dir(m, "/../Skirt.duf"), "inside content_dir"),
        case(|m| in_content_dir(m, "x/Skirt.duf"), "inside content_dir"),
        case(|m| new_suffix(m, "assets/0/saved_path", ".dsf"), "inside content_dir"),
        case(|m| set(m, "assets/1/projection", st("figure")), "projection is only for clothing"),
        case(|m| set(m, "assets/2/saved_path", Value::Null), "saved_path is only for clothing"),
        case(|m| set(m, "assets/0/material", st("Skin")), "material is only for displacement assets"),
        case(|m| set(m, "assets/1/smoothing", Value::Null), "smoothing is only for clothing"),
        case(|m| set(m, "assets/2/content_type", st("Follower/Wardrobe")), "content_type is only for clothing"),
        case(|m| set(m, "assets/0/smoothing/iterations", Value::Int(0)), "smoothing.iterations: expected 1 to 100"),
        case(|m| set(m, "assets/0/smoothing/collision_iterations", Value::Int(0)), "at least 1 when collide"),
        case(|m| set(m, "assets/0/smoothing/collision_iterations", Value::Int(101)), "expected 0 to 100"),
        case(|m| set(m, "assets/0/smoothing/type", st("laplacian")), "smoothing.type"),
        case(
            |m| {
                remove(m, "assets/0/smoothing/collide");
            },
            "collide",
        ),
        case(|m| set(m, "assets/0/face_groups", st("none")), "face_groups"),
        case(|m| set(m, "assets/0/content_type", st("Prop")), "content_type: expected Follower/Wardrobe"),
        case(|m| set(m, "assets/0/content_type", st("Follower/Wardrobe/")), "content_type: expected"),
        case(|m| set(m, "assets/0/content_type", st("Follower/Wardrobe/../Prop")), "content_type: expected"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut m = fx("b2d_clothing");
        change(&mut m);
        reported_in(&manifest_errors(&m), text, format!("case {k}"));
    }
    // clothing alone, saved or not, is fine
    for (saved, asset) in [(true, "clothing_asset_saved"), (false, "clothing_asset_unsaved")] {
        let mut m = fx("b2d_clothing");
        set(&mut m, "assets", Value::List(vec![fx(asset)]));
        assert_manifest_valid(&m, format!("saved={saved}"));
    }
    // smoothing null, no collision, no optional fields: fine (m: the last one above, its assets replaced again)
    let mut m = fx("b2d_clothing");
    let mut a = fx("clothing_asset");
    set(&mut a, "smoothing", j(r#"{"type": "generic", "iterations": 1, "collide": false, "collision_iterations": 0}"#));
    set(&mut m, "assets", Value::List(vec![a]));
    assert_manifest_valid(&m, "generic smoothing without collision");
    for k in ["smoothing", "face_groups", "content_type"] {
        remove(&mut m, &format!("assets/0/{k}"));
    }
    set(&mut m, "assets/0/smoothing", Value::Null);
    assert_manifest_valid(&m, "no optional fields");
}

/// Root plan item 101: objects made in Blender as props
#[test]
fn rule_38_props() {
    let prop = |name: &str, more: &str| {
        j(&format!(
            r#"{{"type": "prop", "path": "C:/Pkg/props/Crate-1.duf", "name": "{name}", "target_geometry_url": null,
                "target_label": "My {name}", "value": null, {more}}}"#
        ))
    };
    let free = r#""content_dir": "", "saved_path": null"#;
    let kept = r#""content_dir": "C:/Lib", "saved_path": "C:/Lib/Props/Me/Crate.duf""#;
    let package = |assets: Vec<Value>| {
        let mut m = fx("b2d_shape");
        set(&mut m, "assets", Value::List(assets));
        m
    };
    assert_manifest_valid(&package(vec![prop("Crate", free), prop("Lid", free)]), "two in a file");
    assert_manifest_valid(&package(vec![prop("Crate", kept)]), "saved");
    // root plan item 149: which of Blender's objects it is
    let mut known = prop("Crate", free);
    set(&mut known, "owner", st("0123456789abcdef0123456789abcdef"));
    assert_manifest_valid(&package(vec![known]), "with an owner");
    let mut morph = get(&fx("b2d_shape"), "assets/0").clone();
    set(&mut morph, "owner", st("0123456789abcdef0123456789abcdef"));
    reported_in(&manifest_errors(&package(vec![morph])), "owner is only for prop assets", "another asset's owner");
    let mut other = prop("Crate", free);
    set(&mut other, "path", st("C:/Pkg/props/Crate-2.duf"));
    assert_manifest_valid(&package(vec![prop("Crate", free), other]), "one name in two files");
    let cases = [
        case(|a| set(a, "target_geometry_url", st("/data/x.dsf#x")), "has target_geometry_url and value null"),
        case(|a| set(a, "value", fl(1.0)), "has target_geometry_url and value null"),
        case(|a| set(a, "name", st("My Crate")), "letters, digits and '_' only"),
        case(|a| new_suffix(a, "path", ".obj"), "a prop is in a .duf file"),
        case(|a| set(a, "saved_path", st("D:/Elsewhere/Crate.duf")), "a .duf file inside content_dir"),
        case(|a| set(a, "saved_path", st("C:/Lib/../Crate.duf")), "a .duf file inside content_dir"),
        case(|a| set(a, "saved_path", st("C:/Lib/Crate.dsf")), "a .duf file inside content_dir"),
        case(|a| set(a, "saved_path", Value::Null), "content_dir: empty for a prop that is not saved"),
        case(
            |a| {
                remove(a, "saved_path");
            },
            "a prop asset needs saved_path",
        ),
        case(|a| set(a, "projection", st("figure")), "projection is only for clothing"),
        case(|a| set(a, "material", st("Skin")), "material is only for displacement assets"),
        case(|a| set(a, "shown", j("{}")), "shown is only for pose assets"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut a = prop("Crate", kept);
        change(&mut a);
        reported_in(&manifest_errors(&package(vec![a])), text, format!("case {k}"));
    }
    let twice = manifest_errors(&package(vec![prop("Crate", free), prop("Crate", free)]));
    reported_in(&twice, "assets: two props of C:/Pkg/props/Crate-1.duf are named Crate", "twice");
}

/// Root plan item 85: the smoothing an exported item has in Daz Studio
#[test]
fn rule_33_object_smoothing() {
    const SHIRT: &str = "objects/CubeShirt/smoothing";
    let smoothing = || j(r#"{"type": "base_shape_matching", "iterations": 2, "collide": true, "collision_iterations": 3}"#);
    let with = |path: &str, change: &dyn Fn(&mut Value)| {
        let mut root = d2b();
        let mut s = smoothing();
        change(&mut s);
        set(&mut root, path, s);
        root
    };
    // fitted (here to a figure not in the package): it collides with that figure, another object, one that was not
    // sent, or nothing
    assert_valid(&with(SHIRT, &|_| {}), "with its figure");
    assert_valid(&with(SHIRT, &|s| set(s, "collision_item", st("Hat"))), "with another object");
    assert_valid(&with(SHIRT, &|s| set(s, "collision_item", Value::Null)), "with one that was not sent");
    assert_valid(&with(SHIRT, &|s| {
        set(s, "collide", Value::Bool(false));
        set(s, "collision_iterations", Value::Int(0));
    }), "no collision");
    let mut root = d2b();
    set(&mut root, SHIRT, Value::Null);
    assert_valid(&root, "null");
    let cases: [(&str, Case); 9] = [
        (SHIRT, case(|s| set(s, "iterations", Value::Int(0)), "smoothing.iterations: expected 1 to 100")),
        (SHIRT, case(|s| set(s, "collision_iterations", Value::Int(0)), "at least 1 when collide")),
        (SHIRT, case(|s| set(s, "collision_item", st("Nope")), "'Nope' is not an object with vertices")),
        (SHIRT, case(|s| set(s, "collision_item", st("CubePaint")), "'CubePaint' is not an object with vertices")),
        (SHIRT, case(|s| set(s, "collision_item", st("CubeShirt")), "cannot refer to itself")),
        (SHIRT, case(
            |s| {
                set(s, "collision_item", Value::Null);
                set(s, "collide", Value::Bool(false));
            },
            "only with collide",
        )),
        ("objects/Hat/smoothing", case(|_| {}, "needed, the object is not fitted to a figure")),
        ("objects/CubePaint/smoothing", case(|s| set(s, "collision_item", st("Hat")), "not a shell or strands")),
        ("objects/CubeShirt/smoothing", case(|s| set(s, "type", st("laplacian")), "smoothing.type")),
    ];
    for (k, (path, (change, text))) in cases.iter().enumerate() {
        assert_reported_in(&with(path, change), text, format!("case {k}"));
    }
    // an update sends no geometry, so none of this
    let mut root = update_sample();
    set(&mut root, "objects/CubeFigure/smoothing", smoothing());
    assert_reported(&root, "smoothing: an update has none");
    // clothing on its way to Daz Studio collides with its figure or nothing
    let mut m = fx("b2d_clothing");
    set(&mut m, "assets/0/smoothing/collision_item", Value::Null);
    reported_in(&manifest_errors(&m), "only an object of a daz_to_blender package has one", "clothing asset");
}

#[test]
fn rule_22_animation() {
    // a bone rotation channel, one value per frame
    const FIRST: &str = "objects/CubeFigure/animation/channels/0";
    const CHANNELS: &str = "objects/CubeFigure/animation/channels";
    let cases = [
        case(
            |r| {
                remove(r, "manifest/timeline");
            },
            "the manifest has no timeline",
        ),
        case(|r| set(r, "manifest/timeline/fps", Value::Int(0)), "timeline.fps: must be positive"),
        case(|r| set(r, "manifest/timeline/frame_count", Value::Int(0)), "frame_count: must be at least 1"),
        case(|r| set(r, "objects/Hat/animation/world_matrices", j("[]")), "needs at least one matrix"),
        case(
            |r| {
                list(r, "objects/Hat/animation/world_matrices").pop();
            },
            "12 entries for 13 frames",
        ),
        case(
            |r| {
                list(r, &format!("{FIRST}/values")).pop();
            },
            "12 entries for 13 frames",
        ),
        case(|r| set(r, &format!("{FIRST}/values"), j("[]")), "needs at least one value"),
        case(|r| set(r, &format!("{FIRST}/control"), st("CubeFigure:Smile")), "names exactly one of bone, control"),
        case(
            |r| {
                for k in ["bone", "channel", "axis"] {
                    remove(r, &format!("{FIRST}/{k}"));
                }
            },
            "names exactly one of bone, control",
        ),
        case(
            |r| {
                remove(r, &format!("{FIRST}/channel"));
            },
            "a bone channel needs channel",
        ),
        case(
            |r| {
                remove(r, &format!("{FIRST}/axis"));
            },
            "axis goes with every bone channel but general_scale",
        ),
        case(
            |r| set(r, &format!("{FIRST}/channel"), st("general_scale")),
            "axis goes with every bone channel but general_scale",
        ),
        case(|r| set(r, &format!("{FIRST}/bone"), st("nope")), "'nope' is not a bone of the object"),
        case(
            |r| list(r, CHANNELS).push(j(r#"{"control": "CubeFigure:Master", "values": [1.0]}"#)),
            "'CubeFigure:Master' is not a slider",
        ),
        case(
            |r| list(r, CHANNELS).push(j(r#"{"morph": "BendFix", "values": [1.0]}"#)),
            "'BendFix' is not a shape morph",
        ),
        case(
            |r| {
                let channel = j(r#"{"morph": "Stretch", "axis": "x", "values": [1.0]}"#);
                list(r, CHANNELS).push(channel);
            },
            "channel and axis go with bone only",
        ),
        case(
            |r| {
                let first = get(r, FIRST).clone();
                list(r, CHANNELS).push(first);
            },
            "the same property twice",
        ),
        case(
            |r| {
                let channel = j(r#"{"control": "CubeFigure:Smile", "values": [1.0]}"#);
                list(r, "objects/Hat/animation/channels").push(channel);
            },
            "'CubeFigure:Smile' is not a slider",
        ),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        change(&mut root);
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // one value for a property the same at every frame, one matrix for an object that does not move
    let mut root = d2b();
    list(&mut root, "objects/CubeFigure/animation/channels/0/values").truncate(1);
    list(&mut root, "objects/CubeFigure/animation/world_matrices").truncate(1);
    assert_valid(&root, "one value, one matrix");
    // a timeline alone is fine; so is a package without one
    for (_, obj) in dict(&mut root, "objects").0.iter_mut() {
        discard(obj, "animation");
        discard(obj, "cache");
    }
    for cam in list(&mut root, "manifest/cameras") {
        discard(cam, "animation"); // rule 30: an animated camera needs the timeline too
    }
    assert_valid(&root, "a timeline alone");
    remove(&mut root, "manifest/timeline");
    assert_valid(&root, "no timeline");
}

#[test]
fn rule_22_blender_to_daz_timeline() {
    // plan item 10.2: animated pose presets; Daz's timeline has no negative frames
    let mut m = fx("b2d");
    set(&mut m, "timeline", j(r#"{"fps": 24.0, "start_frame": 1, "frame_count": 250, "current_frame": 1}"#));
    assert_manifest_valid(&m, "start_frame 1");
    set(&mut m, "timeline/start_frame", Value::Int(0));
    assert_manifest_valid(&m, "start_frame 0");
    set(&mut m, "timeline/start_frame", Value::Int(-1));
    reported(&manifest_errors(&m), "timeline.start_frame");
    // Daz writes its own negative frames' timeline as it is (a daz_to_blender package is read, not loaded in Daz)
    let mut root = d2b();
    set(&mut root, "manifest/timeline/start_frame", Value::Int(-1));
    assert_valid(&root, "daz_to_blender start_frame -1");
}

#[test]
fn rule_28_shown() {
    // plan item 17.2: what Daz should show where formulas add to a pose preset's own values
    const TWIST: &str = "name://@selection/tip:?rotation/x/value";
    const EYE: &str = "name://@selection/l_eye:?rotation/y/value";
    /// A Pose asset's `shown`: channel URL -> values (JSON)
    fn shown(pairs: &[(&str, &str)]) -> Value {
        let mut d = Dict::new();
        for (url, values) in pairs {
            d.insert(*url, j(values));
        }
        Value::Dict(d)
    }
    let mut m = fx("b2d");
    let general = "name://@selection:?scale/general/value";
    set(&mut m, "assets/1/shown", shown(&[(TWIST, "[-15.0]"), (EYE, "[-3.0]"), (general, "[1.0]")]));
    assert_manifest_valid(&m, "one value each");
    set(&mut m, "timeline", j(r#"{"fps": 24.0, "start_frame": 1, "frame_count": 3, "current_frame": 1}"#));
    dict(&mut m, "assets/1/shown").insert(TWIST, j("[-15.0, -14.0, -13.0]")); // one per frame, or one for all
    assert_manifest_valid(&m, "one per frame");
    let mut world = m.clone();
    set(&mut world, "assets/1/in_world", Value::Bool(true));
    assert_manifest_valid(&world, "the figure's place in the world");
    set(&mut world, "timeline", Value::Null);
    dict(&mut world, "assets/1/shown").insert(TWIST, j("[-15.0]"));
    assert_manifest_valid(&world, "of one pose too");
    set(&mut m, "assets/0/in_world", Value::Bool(true));
    reported(&manifest_errors(&m), "assets[0]: in_world is only for pose assets");
    remove(&mut m, "assets/0/in_world");
    let cases = [
        case(|m| dict(m, "assets/1/shown").insert(TWIST, j("[-15.0, -14.0]")), "expected 1 or 3 values, got 2"),
        case(|m| dict(m, "assets/1/shown").insert(TWIST, j("[]")), "expected 1 or 3 values, got 0"),
        case(
            |m| dict(m, "assets/1/shown").insert("name://@selection#Smile:?value/value", j("[1.0]")),
            "is not a bone's or the figure's channel URL",
        ),
        case(
            |m| dict(m, "assets/1/shown").insert("name://@selection/a/b:?rotation/x/value", j("[1.0]")),
            "is not a bone's or the figure's channel URL",
        ),
        case(|m| set(m, "assets/0/shown", shown(&[(TWIST, "[1.0]")])), "shown is only for pose assets"),
        case(|m| dict(m, "assets/1/shown").insert(EYE, j(r#"["x"]"#)), "expected number"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut m = fx("b2d");
        set(&mut m, "timeline", j(r#"{"fps": 24.0, "start_frame": 1, "frame_count": 3, "current_frame": 1}"#));
        set(&mut m, "assets/1/shown", shown(&[(TWIST, "[-15.0]"), (EYE, "[-3.0]")]));
        change(&mut m);
        reported_in(&manifest_errors(&m), text, format!("case {k}"));
    }
    let mut m = fx("b2d");
    set(&mut m, "assets/1/shown", shown(&[(TWIST, "[-15.0, -14.0]")])); // no timeline: one value
    reported(&manifest_errors(&m), "expected 1 values, got 2");
}

#[test]
fn rule_29_rotation_limits() {
    // plan item 17.3: the rotation channels Daz limits, axis -> [min, max]
    const BONE: &str = "objects/CubeFigure/skeleton/0/rotation_limits";
    let mut root = d2b();
    set(&mut root, BONE, j(r#"{"x": [-30.0, 60.0], "z": [0, 0]}"#));
    assert_valid(&root, "limits");
    let cases = [
        (r#"{"w": [0.0, 1.0]}"#, "not an axis"),
        (r#"{"x": [0.0]}"#, "expected [min, max]"),
        (r#"{"x": [0.0, 1.0, 2.0]}"#, "expected [min, max]"),
        (r#"{"y": [10.0, -10.0]}"#, "min 10.0 is above max -10.0"),
        (r#"{"x": ["a", 1.0]}"#, "expected number"),
        ("[[0.0, 1.0]]", "expected map"),
    ];
    for (limits, text) in cases {
        let mut root = d2b();
        set(&mut root, BONE, j(limits));
        assert_reported_in(&root, text, limits);
    }
}

#[test]
fn rule_24_content_dirs() {
    // plan item 12.2: Daz Studio's content directories, for "Blender to Daz" to save into without asking
    let cases = [
        (r#"["Daz Library"]"#, "absolute path"),
        (r#"["C:\\Daz Library"]"#, "absolute path"),
        (r#"["C:/Daz Library", "C:/Daz Library"]"#, "listed twice"),
    ];
    for (dirs, text) in cases {
        let mut root = d2b();
        set(&mut root, "manifest/content_dirs", j(dirs));
        assert_reported_in(&root, text, dirs);
    }
    for absent in [false, true] {
        // none mapped, and packages written before the field
        let mut root = d2b();
        if absent {
            remove(&mut root, "manifest/content_dirs");
        } else {
            set(&mut root, "manifest/content_dirs", j("[]"));
        }
        assert_valid(&root, if absent { "absent" } else { "[]" });
    }
    let mut m = fx("b2d");
    set(&mut m, "content_dirs", j(r#"["C:/Daz Library"]"#));
    reported(&manifest_errors(&m), "only a daz_to_blender package");
}

#[test]
fn rule_25_fitted_to() {
    // plan item 12.4: a figure fitted to a figure the package does not carry
    let cases = [
        case(|s| set(s, "conform_target", st("CubeFigure")), "conform_target or a graft has no fitted_to"),
        case(
            |s| set(s, "graft", j(r#"{"vertex_pairs": [], "hidden_faces": []}"#)),
            "conform_target or a graft has no fitted_to",
        ),
        case(|s| set(s, "fitted_to/vertex_count", Value::Int(0)), "vertex_count: must be at least 1"),
        case(|s| set(s, "fitted_to/centers", j("{}")), "needs at least one bone"),
        case(|s| set(s, "fitted_to/samples", j("[]")), "needs at least one vertex"),
        case(|s| list(s, "fitted_to/samples").reverse(), "ascending, unique and below vertex_count"),
        case(
            |s| {
                let last = get(s, "fitted_to/samples/-1").clone();
                list(s, "fitted_to/samples").push(last);
            },
            "ascending, unique and below vertex_count",
        ),
        case(|s| set(s, "fitted_to/samples/-1/0", Value::Int(12)), "ascending, unique and below vertex_count"),
        case(|s| set(s, "controls/0/inputs/0/source/bone", st("elbow")), "'elbow' is not a bone"),
        case(
            |s| {
                remove(s, "fitted_to");
            },
            "needs a control unless its object is fitted to a figure",
        ),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        change(at(&mut root, "objects/CubeShirt"));
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // a prop has no fitted_to, and only a daz_to_blender package carries one
    let mut root = d2b();
    let fitted = get(&root, "objects/CubeShirt/fitted_to").clone();
    set(&mut root, "objects/Hat/fitted_to", fitted);
    assert_reported(&root, "only a figure is fitted to a figure");
    let mut root = d2b();
    set(&mut root, "manifest/direction", st("blender_to_daz"));
    set(&mut root, "manifest/assets", get(&fx("b2d"), "assets").clone());
    remove(&mut root, "manifest/content_dirs"); // rules 24 and 30 would stop the check at the manifest
    remove(&mut root, "manifest/cameras");
    assert_reported(&root, "only a daz_to_blender package carries it");
    // its controls may read the figure's bones (tip is not the shirt's), and its correctives follow that figure's
    let root = d2b();
    assert!(!strs(&root, "objects/CubeShirt/skeleton", "name").iter().any(|b| b == "tip"));
    let morphs = get(&root, "objects/CubeShirt/morphs").items();
    let fix = morphs.iter().find(|m| get(m, "name").as_str() == Some("BendFix")).expect("BendFix");
    assert!(get(fix, "control").is_null(), "{}", get(fix, "control").repr());
    for absent in [false, true] {
        let mut root = d2b();
        if absent {
            discard(&mut root, "objects/Hat/fitted_to");
        } else {
            set(&mut root, "objects/Hat/fitted_to", Value::Null);
        }
        assert_valid(&root, if absent { "absent" } else { "None" });
    }
}

#[test]
fn rule_26_updates() {
    // plan item 14.2: a pose update carries the pose of figures already in Blender, nothing else
    const F: &str = "objects/CubeFigure";
    const S: &str = "objects/CubeShirt";
    let cache = get(&d2b(), "objects/CubeFigure/cache").clone();
    let one_morph = Value::List(get(&fx("cube_figure"), "morphs").items()[..1].to_vec());
    let cases = [
        case(
            |r| {
                remove(r, &format!("{S}/update"));
            },
            "1 of 2 objects are updates; a package with an update holds updates only",
        ),
        case(
            |r| set(r, &format!("{F}/skin/weights"), j(r#"{"hip": [[0, 1.0]]}"#)),
            "an update has no vertices, materials, morphs or skin weights",
        ),
        case(
            move |r| set(r, &format!("{F}/morphs"), one_morph.clone()),
            "an update has no vertices, materials, morphs or skin weights",
        ),
        case(|r| set(r, &format!("{S}/parent"), st("CubeFigure")), "an update has parent and graft null"),
        case(move |r| set(r, &format!("{F}/cache"), cache.clone()), "cache: an update has none"),
        case(
            |r| set(r, &format!("{F}/update_of"), Value::Null),
            "an update has it exactly when its conform_target is null",
        ),
        case(
            |r| {
                let of = get(r, &format!("{F}/update_of")).clone();
                set(r, &format!("{S}/update_of"), of);
            },
            "an update has it exactly when its conform_target is null",
        ),
        case(|r| set(r, &format!("{F}/update_of/samples"), j("[]")), "needs at least one vertex"),
        case(|r| set(r, &format!("{F}/update_of/centers"), j("{}")), "needs at least one bone"),
        case(|r| set(r, &format!("{F}/update"), st("shape")), "update"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = update_sample();
        assert_valid(&root, format!("case {k} before the change"));
        change(&mut root);
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // only an update names a figure, only a figure is updated, and only towards Blender
    let mut root = d2b();
    set(&mut root, "objects/Hat/update_of", fx("fitted_to_of_cube"));
    assert_reported(&root, "only an update names the figure it updates");
    let mut root = d2b();
    set(&mut root, "objects/Hat/update", st("pose"));
    assert_reported(&root, "only a figure is updated");
    let mut root = update_sample();
    set(&mut root, "manifest/direction", st("blender_to_daz"));
    set(&mut root, "manifest/assets", get(&fx("b2d"), "assets").clone());
    assert_reported(&root, "only a daz_to_blender package carries updates");
    // null and absent mean "not an update"
    for absent in [false, true] {
        let mut root = d2b();
        for key in ["update", "update_of"] {
            if absent {
                discard(&mut root, &format!("objects/Hat/{key}"));
            } else {
                set(&mut root, &format!("objects/Hat/{key}"), Value::Null);
            }
        }
        assert_valid(&root, if absent { "absent" } else { "None" });
    }
}

#[test]
fn rule_26_slider_updates() {
    // plan item 14.3: a slider update carries the expression morphs and controls of the sliders it adds
    const F: &str = "objects/CubeFigure";
    const S: &str = "objects/CubeShirt";
    let materials = fx("slider_family_materials");
    let corrective = fx("slider_family_corrective");
    let pose = fx("pose_update_shirt");
    let cases = [
        case(
            move |r| set(r, &format!("{F}/materials"), materials.clone()),
            "an update has no vertices, materials or skin weights",
        ),
        case(
            |r| set(r, &format!("{S}/skin/weights"), j(r#"{"upper": [[0, 1.0]]}"#)),
            "an update has no vertices, materials or skin weights",
        ),
        case(
            move |r| list(r, &format!("{F}/morphs")).push(corrective.clone()),
            "a slider update carries expression morphs only",
        ),
        case(|r| set(r, &format!("{F}/source/vertex_count"), Value::Int(0)), "names the vertex count of its mesh"),
        case(|r| set(r, &format!("{F}/source/vertex_count"), Value::Int(10)), "vertex"), // Grin moves vertices 8-11
        case(
            |r| set(r, &format!("{F}/animation"), j(r#"{"world_matrices": [], "channels": []}"#)),
            "a slider update has none",
        ),
        case(
            |r| {
                for c in list(r, &format!("{F}/controls")) {
                    set(c, "slider", Value::Bool(false));
                }
            },
            "a slider update of a figure has at least one slider",
        ),
        case(
            |r| {
                let of = get(r, &format!("{F}/update_of")).clone();
                set(r, &format!("{S}/update_of"), of);
            },
            "an update has it exactly when its conform_target is null",
        ),
        case(move |r| update(r, S, &pose), "updates of kinds pose, sliders; a package holds one kind"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = slider_update_sample();
        assert_valid(&root, format!("case {k} before the change"));
        change(&mut root);
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // a fitted figure's update may have no slider of its own (it reads the figure's)
    let root = slider_update_sample();
    assert!(!get(&root, "objects/CubeShirt/controls").items().iter().any(|c| get(c, "slider").truthy()));
    assert_valid(&root, "the shirt without sliders");
}

#[test]
fn rule_30_cameras() {
    // plan item 19.1: Daz's cameras, alone or with objects
    const C: &str = "manifest/cameras";
    let cases = [
        case(|r| set(r, &format!("{C}/0/parent"), st("Nobody")), "'Nobody' is not an object in the package"),
        case(|r| set(r, &format!("{C}/0/id"), st("Hat")), "duplicate id 'Hat'"),
        case(
            |r| {
                let id = get(r, &format!("{C}/0/id")).clone();
                set(r, &format!("{C}/1/id"), id);
            },
            "duplicate id",
        ),
        case(|r| set(r, &format!("{C}/0/id"), st("a/b")), "may use only"),
        case(|r| set(r, &format!("{C}/0/focal_length"), fl(0.0)), "focal_length: must be positive"),
        case(|r| set(r, &format!("{C}/0/frame_width"), fl(-36.0)), "frame_width: must be positive"),
        case(|r| set(r, &format!("{C}/0/f_stop"), fl(0.0)), "f_stop: must be positive"),
        case(|r| set(r, &format!("{C}/0/focal_distance"), fl(0.0)), "focal_distance: must be positive"),
        case(|r| set(r, &format!("{C}/0/render_size"), j("[800]")), "render_size: expected two integers"),
        case(|r| set(r, &format!("{C}/0/render_size"), j("[800, 0]")), "render_size: expected two integers"),
        case(|r| set(r, &format!("{C}/0/render_size"), j("[800.0, 450.0]")), "expected integer"),
        case(|r| set(r, &format!("{C}/0/aperture_blades"), Value::Int(-1)), "aperture_blades: must not be negative"),
        case(|r| set(r, &format!("{C}/1/active"), Value::Bool(true)), "more than one is active"), // two_active
        case(|r| set(r, &format!("{C}/1/parent_bone"), st("elbow")), "'elbow' is not a bone of 'CubeFigure'"),
        case(|r| set(r, &format!("{C}/1/parent"), st("Hat")), "'Hat' is not a figure"),
        case(|r| set(r, &format!("{C}/1/parent"), Value::Null), "parent_bone: needs a parent"),
        case(
            |r| {
                list(r, &format!("{C}/2/animation/world_matrices")).pop();
            },
            "12 entries for 13 frames",
        ),
        case(
            |r| {
                list(r, &format!("{C}/2/animation/focal_length")).pop();
            },
            "12 entries for 13 frames",
        ),
        case(|r| set(r, &format!("{C}/2/animation/f_stop"), j("[2.8, 2.8]")), "2 entries for 13 frames"),
        case(|r| set(r, &format!("{C}/2/animation/focal_length/3"), fl(0.0)), "values must be positive"),
        case(|r| list(r, &format!("{C}/0/world_matrix")).truncate(3), "world_matrix: expected mat4"),
        case(|r| set(r, &format!("{C}/0/lens"), fl(1.0)), "unknown field"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        assert_eq!(strs(&root, C, "id"), ["Shot", "Follow", "Orbit"]);
        change(&mut root);
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // an animated camera needs the timeline
    let mut root = d2b();
    remove(&mut root, "manifest/timeline");
    for (_, obj) in dict(&mut root, "objects").0.iter_mut() {
        discard(obj, "animation");
        discard(obj, "cache");
    }
    assert_reported(&root, "cameras[2].animation: the manifest has no timeline");
    // cameras alone; none in updates
    let mut root = d2b();
    set(&mut root, "manifest/objects", j("[]"));
    set(&mut root, "objects", j("{}"));
    for key in ["manifest/cameras", "manifest/lights"] {
        for c in list(&mut root, key) {
            set(c, "parent", Value::Null);
            discard(c, "parent_bone");
        }
    }
    assert_valid(&root, "cameras alone");
    set(&mut root, "manifest/cameras", j("[]"));
    remove(&mut root, "manifest/lights");
    remove(&mut root, "manifest/environment");
    assert_reported(&root, "at least one object, camera, light or an environment");
    let mut root = update_sample();
    set(&mut root, "manifest/cameras", Value::List(vec![fx("camera_shot")]));
    assert_reported(&root, "a package with updates holds no cameras");
    let mut root = d2b();
    set(&mut root, "manifest/cameras/0/owner", st("5d41402abc4b2a76b9719d911017c592"));
    assert_reported(&root, "cameras[0].owner: only a blender_to_daz camera has one");
    let mut root = d2b();
    set(&mut root, "manifest/cameras/0/name", st(""));
    assert_reported(&root, "cameras[0].name: must not be empty");
    // towards Daz (plan item 19.3): with assets or alone, never parented (world matrices place them)
    let mut b2d = fx("b2d");
    set(&mut b2d, "cameras", Value::List(vec![fx("camera_shot")]));
    assert_manifest_valid(&b2d, "a camera with assets");
    set(&mut b2d, "assets", j("[]"));
    assert_manifest_valid(&b2d, "a camera alone");
    set(&mut b2d, "cameras/0/owner", st("5d41402abc4b2a76b9719d911017c592"));
    assert_manifest_valid(&b2d, "a camera made in Blender");
    set(&mut b2d, "cameras/0/parent", st("Hat"));
    let errors = manifest_errors(&b2d);
    let want = "cameras[0].parent: a blender_to_daz camera has none (its world_matrix places it)";
    assert!(errors.iter().any(|e| e == want), "{want:?} not in {errors:#?}");
    set(&mut b2d, "cameras", j("[]"));
    let errors = manifest_errors(&b2d);
    let want = "assets: blender_to_daz needs at least one asset or camera";
    assert!(errors.iter().any(|e| e == want), "{want:?} not in {errors:#?}");
}

#[test]
fn rule_31_lights() {
    // plan item 19.2: Daz's lights, environment and tone mapping
    let cases = [
        case(|m| set(m, "lights/0/parent", st("Nobody")), "'Nobody' is not an object in the package"),
        case(|m| set(m, "lights/1/id", st("Shot")), "duplicate id 'Shot'"),
        case(|m| set(m, "lights/1/id", st("Hat")), "duplicate id 'Hat'"),
        case(
            |m| {
                let id = get(m, "lights/1/id").clone();
                set(m, "lights/2/id", id);
            },
            "duplicate id",
        ),
        case(|m| set(m, "lights/1/id", st("a b")), "may use only"),
        case(|m| set(m, "lights/0/parent_bone", st("elbow")), "'elbow' is not a bone of 'CubeFigure'"),
        case(|m| set(m, "lights/0/parent", Value::Null), "lights[0].parent_bone: needs a parent"),
        case(|m| set(m, "lights/1/flux", fl(-1.0)), "lights[1].flux: must not be negative"),
        case(|m| set(m, "lights/1/width", fl(-1.0)), "lights[1].width: must not be negative"),
        case(|m| set(m, "lights/2/temperature", fl(0.0)), "temperature: must be positive"),
        case(|m| set(m, "lights/2/color", j("[1.0, -0.1, 0.0]")), "color: channels must not be negative"),
        case(
            |m| {
                remove(m, "lights/0/spread_angle");
            },
            "lights[0].spread_angle: a spot light needs it",
        ),
        case(|m| set(m, "lights/0/spread_angle", fl(200.0)), "spread_angle: expected 0-180 degrees"),
        case(|m| set(m, "lights/1/beam_exponent", fl(4.0)), "are for spot lights"),
        case(|m| set(m, "lights/1/kind", st("area")), "lights[1].kind"),
        case(|m| set(m, "lights/1/shape", st("box")), "lights[1].shape"),
        case(|m| set(m, "lights/1/illumination", st("half")), "lights[1].illumination"),
        case(|m| set(m, "lights/1/ies", st("../x.ies")), "lights[1].ies: a relative path must stay"),
        case(|m| set(m, "lights/1/ies", st("C:\\x.ies")), "lights[1].ies: must be non-empty and use '/'"),
        case(|m| set(m, "environment/map", st("sky.hdr")), "environment.map: a relative path"),
        case(|m| set(m, "environment/mode", st("sky")), "environment.mode"),
        case(|m| set(m, "environment/intensity", fl(-1.0)), "intensity and tint must not be negative"),
        case(|m| set(m, "tone_mapping/shutter_speed", fl(0.0)), "shutter_speed: must be positive"),
        case(|m| set(m, "tone_mapping/film_iso", fl(-1.0)), "film_iso: must not be negative"),
        case(|m| set(m, "environment", j(r#"{"mode": "dome_only"}"#)), "environment.intensity"), // manifest(m, ...)
        case(|m| set(m, "environment/sun_sky/latitude", fl(91.0)), "latitude must be within"),
        case(|m| set(m, "environment/sun_sky/time", fl(86400.0)), "time must be within"),
        case(|m| set(m, "environment/sun_sky/day", fl(1.5)), "sun_sky.day"),
        case(|m| set(m, "environment/sun_sky/sun_disk_intensity", fl(-0.5)), "sun_disk_intensity not negative"),
        case(|m| set(m, "lights/1/glow", fl(1.0)), "unknown field"),
    ];
    for (k, (change, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        assert_eq!(strs(&root, "manifest/lights", "id"), ["Key", "Panel", "Bulb", "Sun"]);
        change(at(&mut root, "manifest"));
        assert_reported_in(&root, text, format!("case {k}"));
    }
    // lights alone make a package; none in updates or towards Daz
    let mut root = d2b();
    set(&mut root, "manifest/objects", j("[]"));
    set(&mut root, "objects", j("{}"));
    set(&mut root, "manifest/cameras", j("[]"));
    for x in list(&mut root, "manifest/lights") {
        set(x, "parent", Value::Null);
        discard(x, "parent_bone");
    }
    assert_valid(&root, "lights alone");
    let holds = [
        ("lights", "holds no lights"),
        ("environment", "holds no environment"),
        ("tone_mapping", "holds no tone mapping"),
    ];
    for (key, text) in holds {
        let mut root = update_sample();
        let mut value = get(&d2b(), &format!("manifest/{key}")).clone();
        if key == "lights" {
            for x in list(&mut value, "") {
                set(x, "parent", Value::Null);
                discard(x, "parent_bone");
            }
        }
        set(&mut root, &format!("manifest/{key}"), value.clone());
        assert_reported_in(&root, text, key);
        let mut b2d = fx("b2d");
        set(&mut b2d, key, value);
        reported_in(&manifest_errors(&b2d), &format!("{key}: only a daz_to_blender package carries it"), key);
    }
}

#[test]
fn node() {
    let root = d2b();
    assert_eq!(get(&root, "objects/CubeFigure/node/rotation_order").as_str(), fx("node_rotation_order").as_str());
    let cases = [
        case(|n| set(n, "rotation_order", st("XXY")), "rotation_order"),
        case(
            |n| {
                remove(n, "center");
            },
            "center",
        ),
        case(|n| set(n, "orientation", j("[1.0, 0.0, 0.0]")), "orientation"),
    ];
    for (change, text) in &cases {
        let mut root = d2b();
        change(at(&mut root, "objects/CubeFigure/node"));
        assert_reported_in(&root, text, text);
    }
    for absent in [false, true] {
        // packages written before Object.node
        let mut root = d2b();
        if absent {
            remove(&mut root, "objects/CubeFigure/node");
        } else {
            set(&mut root, "objects/CubeFigure/node", Value::Null);
        }
        assert_valid(&root, if absent { "absent" } else { "None" });
    }
}

#[test]
fn numbers_reject_bool_and_nan() {
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/morphs/0/value", Value::Bool(true));
    assert_reported(&root, "expected number");
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/morphs/0/value", fl(f64::NAN));
    assert_reported(&root, "expected number");
}

// ------------------------------------------------------------------ BlockCheckTest: plan item 15.1, lists checked
// as a whole give the errors the item-by-item checks give.
//
// A plain list is checked item by item; what is checked as a whole is an array read from an array file
// (`Value::Arr`: item by item only when the whole-array check finds a problem). So each test gives
// the cube figure's arrays both ways, as lists and as the arrays the reader gives for the same values (where an array
// file can hold them), and the errors must be the same.

/// BlockCheckTest.BAD
fn bad_values() -> Vec<Value> {
    // 10 ** 400: beyond 64 bits, as the binding passes such an int
    let big = Other { type_name: "int".into(), items: None, repr: format!("1{}", "0".repeat(400)) };
    vec![
        Value::Bool(true),
        Value::Bool(false),
        Value::Null,
        st("x"),
        fl(f64::INFINITY),
        fl(f64::NEG_INFINITY),
        fl(f64::NAN),
        Value::Other(Box::new(big)),
        Value::Int(-1),
        fl(-0.5),
        fl(1.5),
        Value::Int(2),
        j("[]"),
        j("[1.0]"),
        j("[1, 2, 3, 4, 5]"),
        j(r#"{"a": 1}"#),
    ]
}

/// BlockCheckTest._arrays: (path in the cube figure, type) of the sample's lists of a type checked as a whole
fn block_arrays(root: &Value) -> Vec<(String, &'static str)> {
    let fig = get(root, FIG);
    let mut out: Vec<(String, &'static str)> = [
        ("mesh/vertices", "vec3"),
        ("mesh/faces", "polygon"),
        ("mesh/face_group_indices", "integer"),
        ("mesh/face_materials", "integer"),
        ("mesh/face_groups", "string"),
        ("mesh/uv_sets/0/coords", "vec2"),
        ("mesh/uv_sets/0/face_indices", "array<integer>"),
    ]
    .iter()
    .map(|&(p, t)| (p.to_string(), t))
    .collect();
    for bone in get(fig, "skin/weights").as_dict().expect("a dict").keys() {
        out.push((format!("skin/weights/{bone}"), "weight"));
    }
    for (i, m) in get(fig, "morphs").items().iter().enumerate() {
        if get(m, "deltas").truthy() {
            out.push((format!("morphs/{i}/deltas"), "delta"));
        }
    }
    assert!(!get(fig, "mesh/uv_sets").is_empty() && !out.is_empty());
    out
}

/// A fixture's path (a list of keys and indices) as a path for `get`
fn path_of(keys: &Value) -> String {
    let steps: Vec<String> = keys.items().iter().map(Value::py_str).collect();
    steps.join("/")
}

/// An index an array file holds (uint32)
fn index(v: &Value) -> Option<u32> {
    v.as_int().and_then(|i| u32::try_from(i).ok())
}

/// A number as the float64 the reader gives for it
fn double(v: &Value) -> Option<f64> {
    match v {
        Value::Int(i) => Some(*i as f64).filter(|x| *x as i64 == *i),
        Value::Float(x) => Some(*x),
        _ => None,
    }
}

/// A number an array file holds exactly as float32
fn single(v: &Value) -> Option<f32> {
    let x = double(v)?;
    let y = x as f32;
    (f64::from(y) == x || x.is_nan()).then_some(y)
}

/// The rows of a list of lists, each of `n` items (when given)
fn rows(values: &Value, n: Option<usize>) -> Option<Vec<&[Value]>> {
    let rows = values.as_list()?.iter().map(|r| r.as_list().map(Vec::as_slice));
    rows.map(|r| r.filter(|r| n.is_none_or(|n| r.len() == n))).collect()
}

/// `values`, a list of `type_` items, as the reader gives it from an array file (spec/FORMAT.md "Array files"); None
/// when an array file cannot hold them (a bool, null, a str or a dict, a negative or fractional index, a row of
/// another length, an int beyond 64 bits, a number float32 does not hold exactly; names stay in the JSON file)
fn as_arr(values: &Value, type_: &str) -> Option<Value> {
    let arr = match type_ {
        "vec3" => Arr::Vec3(rows(values, Some(3))?.iter().flat_map(|r| r.iter()).map(double).collect::<Option<_>>()?),
        "polygon" | "array<integer>" => {
            let rs = rows(values, None)?;
            Arr::Polys {
                sizes: rs.iter().map(|r| u32::try_from(r.len()).ok()).collect::<Option<_>>()?,
                corners: rs.iter().flat_map(|r| r.iter()).map(index).collect::<Option<_>>()?,
            }
        }
        "integer" => Arr::Ints(values.as_list()?.iter().map(index).collect::<Option<_>>()?),
        "vec2" => Arr::Vec2(rows(values, Some(2))?.iter().flat_map(|r| r.iter()).map(single).collect::<Option<_>>()?),
        "weight" => {
            let rs = rows(values, Some(2))?;
            Arr::Weights {
                indices: rs.iter().map(|r| index(&r[0])).collect::<Option<_>>()?,
                weights: rs.iter().map(|r| single(&r[1])).collect::<Option<_>>()?,
            }
        }
        "delta" => {
            let rs = rows(values, Some(4))?;
            Arr::Deltas {
                indices: rs.iter().map(|r| index(&r[0])).collect::<Option<_>>()?,
                offsets: rs.iter().flat_map(|r| r[1..].iter()).map(single).collect::<Option<_>>()?,
            }
        }
        _ => return None,
    };
    Some(Value::Arr(Box::new(arr)))
}

/// `root` with each of the cube figure's arrays that an array file can hold given as the reader gives it, and the
/// paths (in the figure) given so
fn as_read(root: &Value) -> (Value, Vec<String>) {
    let mut read = root.clone();
    let mut given = Vec::new();
    for (path, type_) in block_arrays(root) {
        let full = format!("{FIG}/{path}");
        if let Some(a) = as_arr(get(root, &full), type_) {
            set(&mut read, &full, a);
            given.push(path);
        }
    }
    (read, given)
}

#[test]
fn valid_lists_pass_as_a_whole() {
    let root = d2b();
    let fig = get(&root, FIG);
    let lists = block_arrays(&root);
    assert_valid(&root, "as lists (item by item)");
    // as the reader gives them: the figure's array file written and read back
    let (rec, data) = arrays::encode(fig.clone()).expect("encode raised");
    let mut back = rec;
    let mut errors = Vec::new();
    arrays::decode(&mut back, &data, FIG, &mut errors, true);
    assert!(errors.is_empty(), "{errors:#?}");
    let (read, given) = as_read(&root);
    for (path, type_) in &lists {
        let v = get(&back, path);
        if *type_ == "string" {
            assert!(matches!(v, Value::List(_)), "{path}: face group names stay in the JSON file");
            continue;
        }
        assert!(matches!(v, Value::Arr(_)) && v.py_eq(get(fig, path)), "{path}: read back as {}", v.repr());
        // what the tests below give as read is what the reader gives
        assert_eq!(format!("{:?}", get(&read, &format!("{FIG}/{path}"))), format!("{v:?}"), "{path}");
    }
    assert_eq!(given.len(), lists.len() - 1);
    let mut from_file = root.clone();
    set(&mut from_file, FIG, back);
    assert_valid(&from_file, "read from the array file (as a whole)");
}

#[test]
fn same_errors_as_item_by_item() {
    let base = d2b();
    let bad = bad_values();
    let arrays = block_arrays(&base);
    // the fixture drew its cases from this list, with random.Random(1501), as the Python test did
    let drawn: Vec<(String, String)> = fx("block_arrays")
        .items()
        .iter()
        .map(|a| (path_of(get(a, "0")), get(a, "1").as_str().expect("a type").to_string()))
        .collect();
    assert_eq!(drawn, arrays.iter().map(|(p, t)| (p.clone(), t.to_string())).collect::<Vec<_>>());
    let int = |v: &Value| v.as_int().expect("an int");
    let mut reported = 0;
    let mut given = 0;
    for (n, case) in fx("block_cases").items().iter().enumerate() {
        let path = path_of(get(case, "0"));
        let i = int(get(case, "1")) as usize;
        let b = &bad[int(get(case, "2")) as usize];
        let how = int(get(case, "3"));
        let mut root = base.clone();
        let values = list(&mut root, &format!("{FIG}/{path}"));
        match &mut values[i] {
            Value::List(item) if how != 0 && !item.is_empty() => match how {
                1 => item[int(get(case, "4")) as usize] = b.clone(),
                2 => item.push(b.clone()),
                _ => {
                    item.pop();
                }
            },
            other => *other = b.clone(),
        }
        let label = format!("n={n} path={path} how={how} bad={}", b.repr().chars().take(20).collect::<String>());
        let errors = validate_root(&root, true);
        let (read, as_arrays) = as_read(&root);
        given += usize::from(as_arrays.contains(&path));
        assert_eq!(validate_root(&read, true), errors, "{label}");
        reported += usize::from(!errors.is_empty());
    }
    assert!(reported > 400, "{reported} of 600 changes reported");
    // some changed lists are still arrays an array file holds (the others, as lists, beside the figure's other arrays)
    assert!(given > 0);
}

/// The index checks of rules 5, 7 and 9 that look at a whole list first still name the first bad item.
#[test]
fn whole_list_ranges() {
    let cases = [
        case(|f| set(f, "mesh/face_group_indices/1", Value::Int(-1)), ".mesh.face_group_indices[1]: -1 out of"),
        case(|f| set(f, "mesh/face_materials/2", Value::Int(9)), ".mesh.face_materials[2]: 9 out of range"),
        case(|f| set(f, "mesh/faces/3/1", Value::Int(999)), ".mesh.faces[3]: vertex index 999 out of range"),
        case(
            |f| set(f, "mesh/uv_sets/0/face_indices/2/0", Value::Int(-1)),
            ".mesh.uv_sets[0].face_indices[2]: index out of range",
        ),
        case(
            |f| list(f, "mesh/uv_sets/0/face_indices/4").push(Value::Int(0)),
            ".mesh.uv_sets[0].face_indices[4]: 5 corners",
        ),
        case(|f| list(f, "skin/weights/lower").push(j("[500, 0.5]")), "vertex index 500 out of range"),
        case(|f| list(f, "morphs/0/deltas").push(j("[500, 0.0, 0.0, 0.0]")), ".deltas: vertex index out of range"),
    ];
    for (change, text) in &cases {
        let mut root = d2b();
        change(at(&mut root, FIG));
        let errors = validate_root(&root, true);
        reported_in(&errors, text, text);
        // the same when the reader gives the lists (those an array file can hold)
        assert_eq!(validate_root(&as_read(&root).0, true), errors, "{text}");
    }
}
