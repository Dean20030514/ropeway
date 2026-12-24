// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The shape figure of plan item 21.1 (`shape::shape_figure_package`) and its reference (`pose`, `formula`): a package
//! sent with the shape sliders at A and dialled to B shows what one sent at B shows (spec/FORMAT.md "Sliders": the rest
//! shape and the skeleton at the values sent, `base`, centres and ends absolute). (was tests/test_shape_synth.py)

// the helpers of dbb-format's integration tests: paths into records, closeness, validating
#[path = "../../dbb-format/tests/common/mod.rs"]
mod common;

use common::{fs, get, list, remove, reported, set, validate_root};
use dbb_format::pose::{self, ByName, M4};
use dbb_format::value::Value;
use dbb_format::{Result, schema, sliders};
use dbb_synth::records::{TESTS, ctl};
use dbb_synth::shape::{self, HEAD_SIZE, SIZE, TALL};
use dbb_synth::{dict, list as values};

fn a() -> Value {
    shape::shape_own()
}

fn b() -> Value {
    dict! { TALL => -0.6, HEAD_SIZE => 0.7, SIZE => -0.4 }
}

fn pose_b() -> Value {
    dict! {
        "rotation" => dict! {
            "hip" => [5.0, -20.0, 3.0], "spine" => [40.0, 10.0, -5.0], "head" => [0.0, -15.0, 25.0],
            "jaw" => [-8.0, 4.0, 0.0], "eye" => [10.0, 0.0, -12.0],
        },
        "hip" => [0.0, 1.0, -0.5],
    }
}

/// `assertAlmostEqual(a, b)`: equal to 7 places
#[track_caller]
fn places(a: f64, b: f64) {
    assert!(((a - b) * 1e7).round() == 0.0, "{a} vs {b}");
}

fn number(v: &Value, path: &str) -> f64 {
    get(v, path).num().unwrap_or_else(|| panic!("{path}: no number")).f()
}

/// The value of a control in {control id: value}
fn value(values: &Value, control: &str) -> f64 {
    values.get(control).and_then(Value::num).unwrap_or_else(|| panic!("no value of {control}")).f()
}

/// The numbers of nested lists, one after another
fn flat(v: &Value) -> Vec<f64> {
    match v {
        Value::List(l) => l.iter().flat_map(flat).collect(),
        v => vec![v.num().expect("a number").f()],
    }
}

/// The largest difference of a coordinate between two {object id: vertices}
fn worst(a: &Value, b: &Value) -> f64 {
    let (a, b) = (a.as_dict().expect("a dict"), b.as_dict().expect("a dict"));
    assert_eq!(a.keys().collect::<Vec<_>>(), b.keys().collect::<Vec<_>>());
    let mut most = 0.0f64;
    for (id, p) in a.iter() {
        let (p, q) = (flat(p), flat(b.get(id).unwrap()));
        assert_eq!(p.len(), q.len(), "{id}");
        most = p.iter().zip(q).fold(most, |m, (x, y)| m.max((x - y).abs()));
    }
    most
}

fn package_at(own: &Value) -> Value {
    shape::shape_figure_package(Some(own), None).unwrap().1
}

/// What Daz shows of these objects at B
fn at_b(objects: &Value) -> Value {
    shape::shape_daz_vertices(objects, Some(&b()), Some(&pose_b())).unwrap().0
}

/// Two matrices of a world: `m` and a record's rows
fn matrix_apart(m: &M4, rows: &Value) -> f64 {
    let rows = rows.items();
    rows.iter().zip(m).flat_map(|(r, s)| flat(r).into_iter().zip(fs(s))).fold(0.0, |w, (x, y)| w.max((x - y).abs()))
}

#[test]
fn package_is_valid() {
    let (manifest, objects) = shape::shape_figure_package(None, None).unwrap();
    assert_eq!(validate_root(&dict! { "manifest" => manifest, "objects" => objects }, true), [""; 0]);
}

#[test]
fn world_matrices_are_the_models() {
    let fig = shape::shape_figure(None, None).unwrap();
    let (_, world): (Value, ByName<M4>) =
        shape::shape_daz_vertices(&dict! { "ShapeFigure" => &fig }, None, None).unwrap();
    assert!(!get(&fig, "pose").is_empty());
    for p in get(&fig, "pose").items().iter() {
        let bone = get(p, "bone").as_str().unwrap();
        assert!(matrix_apart(world.get(bone).unwrap(), get(p, "world_matrix")) < 1e-12, "{bone}");
    }
    let mut object = pose::IDENTITY;
    for (r, row) in get(&fig, "world_matrix").items().iter().enumerate() {
        object[r] = std::array::from_fn(|c| row.items()[c].num().unwrap());
    }
    let (skeleton, poses) = (pose::skeleton(get(&fig, "skeleton")).unwrap(), pose::poses(get(&fig, "pose")).unwrap());
    let apart = pose::deviation(&skeleton, &poses, Some(&object), &|_| None).unwrap();
    assert_eq!(apart.items.len(), skeleton.len());
    for (bone, d) in &apart.items {
        assert!(d.f() < 1e-9, "{bone}: {d:?}");
    }
}

#[test]
fn sent_at_a_dialled_to_b_is_sent_at_b() {
    let sent_at_a = package_at(&a());
    let (got, want) = (at_b(&sent_at_a), at_b(&package_at(&b())));
    assert!(worst(&got, &want) < 1e-9);
    // and the dial moves something: centres, ends, scale and the morph all change between A and B
    let same = shape::shape_daz_vertices(&sent_at_a, Some(&a()), Some(&pose_b())).unwrap().0;
    assert!(worst(&got, &same) > 1.0);
}

#[test]
fn the_shape_moves_the_bones_and_scales() {
    let fig = shape::shape_figure(None, None).unwrap();
    let shown = shape::shape_daz_pose(&fig, Some(&b()), Some(&pose_b())).unwrap();
    let bone = |name: &str| {
        let found = shown.pose.iter().rfind(|p| get(p, "bone").as_str() == Some(name));
        found.unwrap_or_else(|| panic!("no pose of {name}"))
    };
    places(number(bone("head"), "general_scale"), 1.0 + 0.7 * shape::HEAD_SCALE_PER_SIZE);
    places(number(bone("jaw"), "general_scale"), 1.0 + 0.7 * shape::JAW_SCALE_PER_SIZE);
    assert_eq!(number(bone("eye"), "general_scale"), 1.0);
    places(number(bone("hip"), "translation/1"), 1.0 + shape::HIP_Y_PER_TALL * -0.6);
    places(number(&shown.centers, "head/1"), 30.0 + 4.0 * -0.6);
    places(shown.object[1][1].f(), 1.0 + shape::FIGURE_SCALE_PER_SIZE * -0.4);
    places(value(&shown.values, "BendFixTall:Value"), 40.0 / 45.0 * -0.6);
    // the eye shows its constant turn on top of the user's, and LookTall reads the eye as shown
    places(number(bone("eye"), "rotation/1"), shape::EYE_TURN);
    places(value(&shown.values, "LookTall:Value"), shape::EYE_TURN * shape::LOOK_PER_DEGREE * -0.6);
    let morphs = get(&fig, "morphs").items();
    let look = morphs.iter().find(|m| get(m, "name").as_str() == Some("LookTall")).expect("StopIteration");
    places(number(look, "base"), shape::EYE_TURN * shape::LOOK_PER_DEGREE * value(&a(), TALL));
}

#[test]
fn negative_controls() {
    let sent_at_a = package_at(&a());
    let want = at_b(&sent_at_a);
    // without base the morph is counted twice
    let mut no_base = sent_at_a.clone();
    let mut taken = 0;
    for id in sent_at_a.as_dict().unwrap().keys() {
        for m in list(&mut no_base, &format!("{id}/morphs")) {
            if m.get("base").is_some() {
                remove(m, "base");
                taken += 1;
            }
        }
    }
    assert!(taken > 0);
    assert!(worst(&at_b(&no_base), &want) > 0.5);
    // without the centres the shape moves
    let mut fixed = sent_at_a.clone();
    let pivots = list(&mut fixed, "ShapeFigure/driven_pivots");
    pivots.retain(|p| p.get("point").and_then(Value::as_str) == Some("end"));
    assert!(worst(&at_b(&fixed), &want) > 0.5);
}

#[test]
fn rules() {
    let (_, objects) = shape::shape_figure_package(None, None).unwrap();
    let errors = |change: &dyn Fn(&mut Value)| -> Vec<String> {
        let mut o = get(&objects, "ShapeFigure").clone();
        change(&mut o);
        schema::validate_object(&o, true, "object").unwrap()
    };
    assert_eq!(errors(&|_| ()), [""; 0]);
    let scale = |bone: Value, control: &'static str| {
        move |o: &mut Value| list(o, "scale_channels").push(dict! { "bone" => &bone, "control" => control })
    };
    reported(
        &errors(&|o| {
            set(o, "morphs/1/kind", Value::str("corrective"));
            set(o, "morphs/1/base", Value::Float(1.0));
        }),
        "only an expression morph has a base",
    );
    reported(&errors(&|o| set(o, "controls/3/shape", Value::Bool(true))), "only a slider is a shape slider");
    reported(&errors(&scale(Value::Null, "head:Scale")), "appears twice");
    reported(&errors(&scale(Value::str("eye"), "BendFixTall:Value")), "reads a slider and no bone");
    reported(&errors(&scale(Value::str("nose"), "head:Scale")), "is not a bone");
    let constant_end = |o: &mut Value| {
        let control = ctl("Const:Value", "c", 1.0, 0.0, 1.0, false, values![], TESTS, false);
        list(o, "controls").push(control);
        let pivot = dict! { "bone" => "eye", "axis" => "x", "control" => "Const:Value", "point" => "end" };
        list(o, "driven_pivots").push(pivot);
    };
    reported(&errors(&constant_end), "a bone end's control reads a slider");
}

/// (factors, divisors) of a bone's helper
fn helper(factors: &[&str], divisors: &[&str]) -> sliders::Helper {
    let ids = |names: &[&str]| names.iter().map(|n| Value::str(*n)).collect();
    (ids(factors), ids(divisors))
}

#[track_caller]
fn assert_helper(got: Option<&sliders::Helper>, want: sliders::Helper) {
    let as_value = |h: &sliders::Helper| values![h.0.clone(), h.1.clone()];
    let got = got.expect("a helper");
    assert!(as_value(got).py_eq(&as_value(&want)), "{} != {}", as_value(got).repr(), as_value(&want).repr());
}

#[test]
fn scale_helpers() {
    let fig = shape::shape_figure(None, None).unwrap();
    let channels = get(&fig, "scale_channels").as_list().unwrap();
    let got = sliders::scale_helpers(get(&fig, "skeleton").as_list().unwrap(), channels).unwrap();
    let of = |got: &[(String, sliders::Helper)], bone: &str| got.iter().find(|(b, _)| b == bone).map(|(_, h)| h.clone());
    let mut names: Vec<&str> = got.iter().map(|(b, _)| b.as_str()).collect();
    names.sort();
    assert_eq!(names, ["eye", "head", "jaw"]);
    assert_helper(of(&got, "head").as_ref(), helper(&["head:Scale"], &[]));
    assert_helper(of(&got, "jaw").as_ref(), helper(&["jaw:Scale"], &["head:Scale"]));
    assert_helper(of(&got, "eye").as_ref(), helper(&[], &["head:Scale"]));
    // a bone that inherits scale takes its parent's from the application; one below it that does not is divided by both
    let mut bones = Vec::new();
    for b in get(&fig, "skeleton").items().iter() {
        let name = get(b, "name").as_str().unwrap();
        let inherits = ["head", "jaw", "eye"].contains(&name);
        bones.push(dict! { "name" => name, "parent" => get(b, "parent"), "inherits_scale" => inherits });
    }
    bones.push(dict! { "name" => "lid", "parent" => "jaw", "inherits_scale" => false });
    let got = sliders::scale_helpers(&bones, channels).unwrap();
    assert_helper(of(&got, "jaw").as_ref(), helper(&["jaw:Scale"], &[]));
    let lid = of(&got, "lid").expect("the lid's helper");
    assert_helper(Some(&lid), helper(&[], &["head:Scale", "jaw:Scale"]));
    assert!(of(&got, "eye").is_none()); // inherits from the head as Daz does
    let dialled = dict! { "head:Scale" => 2.0, "jaw:Scale" => 0.5 };
    let read = |cid: &Value| Ok(value(&dialled, cid.as_str().unwrap()));
    places(sliders::helper_scale(&lid, &read).unwrap(), 1.0);
    let figure_only = [dict! { "bone" => Value::Null, "control" => "ShapeFigure:Scale" }];
    assert!(sliders::scale_helpers(&bones, &figure_only).unwrap().is_empty());
}

#[test]
fn ends_move_no_centre() {
    let fig = shape::shape_figure(None, None).unwrap();
    let controls = get(&fig, "controls").as_list().unwrap();
    let values = shape::shape_values(Some(&b()), Some(&pose_b()), Some(controls)).unwrap();
    let skeleton = pose::skeleton(get(&fig, "skeleton")).unwrap();
    let pivots = get(&fig, "driven_pivots").as_list().unwrap();
    let read = |cid: &Value| -> Result<f64> { Ok(value(&values, cid.as_str().unwrap())) };
    let ends = pose::current_centers(&skeleton, pivots, &read, "end").unwrap();
    let centers = pose::current_centers(&skeleton, pivots, &read, "center").unwrap();
    places(ends.get("head").unwrap()[1], 38.0 + 4.0 * -0.6);
    places(centers.get("head").unwrap()[1], 30.0 + 4.0 * -0.6);
    assert!(centers.get("hip").is_none()); // the hip's centre has no control, its end has
    assert!(ends.get("hip").is_some());
}
