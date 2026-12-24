// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `pose`: posed bone transforms from Daz channels (was tests/test_pose.py; plan item 29.3). dbb-synth's figures
//! come from `common/samples.rs`.

mod common;

use common::*;
use dbb_format::axes;
use dbb_format::num::{Float, Int, Num};
use dbb_format::pose::{self as P, Bone, BonePose, ByName, M4, IDENTITY};
use dbb_format::rotation::{self as R, Order};
use dbb_format::value::Value;

fn close(a: &M4, b: &M4, tol: f64) -> bool {
    a.iter().zip(b).all(|(ra, rb)| ra.iter().zip(rb).all(|(x, y)| (x.f() - y.f()).abs() <= tol))
}

fn close3(a: [Num; 3], b: [f64; 3], tol: f64) -> bool {
    a.iter().zip(b).all(|(x, y)| (x.f() - y).abs() <= tol)
}

/// `assertAlmostEqual(a, b, delta=tol)`
#[track_caller]
fn near(a: f64, b: f64, tol: f64, msg: &str) {
    assert!((a - b).abs() <= tol, "{msg}: {a} vs {b}");
}

fn quat(axis: usize, degrees: f64) -> [f64; 4] {
    R::axis_angle_quat(axis, Float(degrees)).unwrap().map(|x| x.f())
}

const NO_TURN: [f64; 4] = [1.0, 0.0, 0.0, 0.0];

/// A Bone record (spec/FORMAT.md "Bone")
fn bone(name: &str, parent: Option<&str>, center: [f64; 3], end: [f64; 3], orientation: [f64; 4], order: &str) -> Value {
    let parent = parent.map_or("null".to_string(), |p| format!("{p:?}"));
    j(&format!(
        r#"{{"name": {name:?}, "label": {name:?}, "parent": {parent}, "center": {center:?}, "end": {end:?},
            "orientation": {orientation:?}, "rotation_order": {order:?}, "inherits_scale": true}}"#
    ))
}

fn plain(name: &str, parent: Option<&str>, center: [f64; 3], end: [f64; 3]) -> Value {
    bone(name, parent, center, end, NO_TURN, "XYZ")
}

/// A BonePose record at rest but for `rot` and `trans`, its world matrix the identity
fn bone_pose(name: &str, rot: [f64; 3], trans: [f64; 3]) -> Value {
    j(&format!(
        r#"{{"bone": {name:?}, "rotation": {rot:?}, "translation": {trans:?}, "scale": [1.0, 1.0, 1.0],
            "general_scale": 1.0, "world_matrix": [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0]]}}"#
    ))
}

fn with(mut v: Value, key: &str, value: &str) -> Value {
    set(&mut v, key, j(value));
    v
}

fn skeleton(bones: Vec<Value>) -> Vec<Bone> {
    P::skeleton(&Value::List(bones)).unwrap()
}

fn poses(ps: Vec<Value>) -> Vec<BonePose> {
    P::poses(&Value::List(ps)).unwrap()
}

fn no_centers(_: &str) -> Option<[Num; 3]> {
    None
}

fn world(sk: &[Bone], ps: &[BonePose], object: Option<&M4>) -> ByName<M4> {
    P::world_matrices(sk, ps, object, &no_centers).unwrap()
}

fn point(m: &M4, p: [f64; 3]) -> [Num; 3] {
    P::transform_point(m, f(p))
}

fn diag(s: [f64; 3]) -> M4 {
    let mut m = IDENTITY;
    for k in 0..3 {
        m[k][k] = Float(s[k]);
    }
    m
}

fn mat_mul_all(ms: &[M4]) -> M4 {
    ms[1..].iter().fold(ms[0], |out, m| P::mat_mul(&out, m))
}

fn quat_matrix(q: [f64; 4]) -> M4 {
    axes::quat_to_matrix(f(q))
}

fn max_of(dev: &ByName<Num>) -> f64 {
    dev.items.iter().map(|(_, d)| d.f()).fold(f64::NEG_INFINITY, f64::max)
}

// ------------------------------------------------------------------ PoseTest

#[test]
fn synthetic_figure_matches_its_world_matrices() {
    let fig = sample("pose", "cube_figure()");
    let sk = P::skeleton(get(&fig, "skeleton")).unwrap();
    let ps = P::poses(get(&fig, "pose")).unwrap();
    let model = world(&sk, &ps, None);
    for p in &ps {
        assert!(close(model.get(p.bone().unwrap()).unwrap(), &p.world_matrix().unwrap(), 1e-9), "{:?}", p.bone);
    }
    let dev = P::deviation(&sk, &ps, None, &no_centers).unwrap();
    assert!(max_of(&dev) < 1e-9);
}

#[test]
fn rotation_about_the_joint_centre() {
    let sk = skeleton(vec![plain("a", None, [0.0, 10.0, 0.0], [0.0, 20.0, 0.0])]);
    let m = *world(&sk, &poses(vec![bone_pose("a", [0.0, 0.0, 90.0], [0.0; 3])]), None).get("a").unwrap();
    // a point 10 cm above the centre swings to -X (right-handed rotation about +Z)
    assert!(close3(point(&m, [0.0, 20.0, 0.0]), [-10.0, 10.0, 0.0], 1e-9));
    assert!(close3(point(&m, [0.0, 10.0, 0.0]), [0.0, 10.0, 0.0], 1e-12));
}

#[test]
fn translation_is_in_the_parent_frame() {
    let sk = skeleton(vec![
        plain("root", None, [0.0; 3], [0.0, 10.0, 0.0]),
        plain("child", Some("root"), [0.0, 10.0, 0.0], [0.0, 20.0, 0.0]),
    ]);
    let ps = poses(vec![bone_pose("root", [0.0, 0.0, 90.0], [0.0; 3]), bone_pose("child", [0.0; 3], [1.0, 0.0, 0.0])]);
    let m = world(&sk, &ps, None);
    // the child's +X translation is turned by the root's 90 degrees about Z into +Y
    assert!(close3(point(m.get("child").unwrap(), [0.0, 10.0, 0.0]), [-10.0, 1.0, 0.0], 1e-9));
}

#[test]
fn orientation_and_order_follow_rotation_module() {
    let q = quat(2, 30.0);
    let sk = skeleton(vec![bone("a", None, [1.0, 2.0, 3.0], [1.0, 12.0, 3.0], q, "YZX")]);
    let channels = [10.0, -20.0, 35.0];
    let m = *world(&sk, &poses(vec![bone_pose("a", channels, [0.0; 3])]), None).get("a").unwrap();
    let r = axes::quat_to_matrix(R::local_rotation(&f(channels), Order::parse("YZX").unwrap(), f(q)).unwrap());
    let v = [0.0, 10.0, 0.0];
    let expected: [f64; 3] = std::array::from_fn(|i| (0..3).map(|k| r[i][k].f() * v[k]).sum::<f64>() + [1.0, 2.0, 3.0][i]);
    assert!(close3(point(&m, [1.0, 12.0, 3.0]), expected, 1e-9));
}

#[test]
fn object_matrix_is_applied_to_roots() {
    let sk = skeleton(vec![plain("a", None, [0.0; 3], [0.0, 10.0, 0.0])]);
    let obj = P::translation(i([5, 0, 0]));
    let m = *world(&sk, &poses(vec![bone_pose("a", [0.0; 3], [0.0; 3])]), Some(&obj)).get("a").unwrap();
    assert!(close3(point(&m, [0.0, 10.0, 0.0]), [5.0, 10.0, 0.0], 1e-9));
}

#[test]
fn deviation_reports_a_wrong_world_matrix() {
    let mut fig = sample("pose", "cube_figure()");
    set(&mut fig, "pose/1/rotation", j("[25.0, 0.0, 0.0]")); // world_matrix still says 30 degrees
    let sk = P::skeleton(get(&fig, "skeleton")).unwrap();
    let dev = P::deviation(&sk, &P::poses(get(&fig, "pose")).unwrap(), None, &no_centers).unwrap();
    assert!(dev.get("upper").unwrap().f() > 0.5);
    assert!(dev.get("lower").unwrap().f() < 1e-9);
}

#[test]
fn channels_from_world_round_trip() {
    let sk = skeleton(vec![
        bone("hip", None, [0.0, 100.0, 0.0], [0.0, 90.0, 0.0], NO_TURN, "YZX"),
        bone("thigh", Some("hip"), [10.0, 95.0, 0.0], [10.0, 50.0, 0.0], quat(2, 30.0), "XZY"),
        bone("shin", Some("thigh"), [10.0, 50.0, 0.0], [10.0, 10.0, 0.0], quat(0, -12.0), "ZYX"),
    ]);
    let records = vec![
        bone_pose("hip", [5.0, -12.0, 7.0], [3.0, -4.0, 2.0]),
        bone_pose("thigh", [-40.0, 15.0, 22.0], [0.0; 3]),
        with(bone_pose("shin", [60.0, -5.0, 3.0], [0.5, 0.0, -0.25]), "scale", "[1.0, 1.2, 0.9]"),
    ];
    let ps = poses(records);
    let obj = mat_mul_all(&[P::translation(f([20.0, 0.0, -10.0])), quat_matrix(quat(1, 30.0))]);
    let w = world(&sk, &ps, Some(&obj));
    let got = P::channels_from_world(&sk, &|n| w.get(n).copied(), Some(&obj), &no_centers).unwrap();
    for p in &ps {
        let name = p.bone().unwrap();
        let g = got.get(name).unwrap();
        let want = |xs: &[Num]| fs(xs);
        for (field, have, want) in [
            ("rotation", g.rotation.clone(), want(p.rotation().unwrap())),
            ("translation", g.translation.to_vec(), want(&p.translation().unwrap())),
            ("scale", g.scale.to_vec(), want(p.scale().unwrap())),
        ] {
            for (x, y) in have.iter().zip(&want) {
                near(*x, *y, 1e-9, &format!("{name} {field}"));
            }
        }
    }
    assert_eq!(got.get("hip").unwrap().scale, [1.0, 1.0, 1.0]); // float noise cleaned to round values
}

#[test]
fn channels_from_world_missing_bone_stays_at_rest() {
    let sk = skeleton(vec![
        plain("a", None, [0.0; 3], [0.0, 10.0, 0.0]),
        plain("b", Some("a"), [0.0, 10.0, 0.0], [0.0, 20.0, 0.0]),
    ]);
    let w = world(&sk, &poses(vec![bone_pose("a", [0.0, 0.0, 45.0], [0.0; 3]), bone_pose("b", [0.0; 3], [0.0; 3])]), None);
    let only_a = |n: &str| if n == "a" { w.get("a").copied() } else { None };
    let got = P::channels_from_world(&sk, &only_a, None, &no_centers).unwrap();
    assert_eq!(got.get("b").unwrap().rotation, vec![0.0, 0.0, 0.0]);
    near(got.get("a").unwrap().rotation[2], 45.0, 1e-9, "a z");
}

#[test]
fn channels_from_local_rejects_mirroring() {
    let b = &skeleton(vec![plain("a", None, [0.0; 3], [0.0, 10.0, 0.0])])[0];
    let mirror = diag([-1.0, 1.0, 1.0]);
    assert!(matches!(P::channels_from_local(b, &mirror, None), Err(dbb_format::Error::Value(_))));
}

#[test]
fn mat_inverse() {
    let m = mat_mul_all(&[P::translation(i([1, 2, 3])), quat_matrix(quat(0, 40.0)), diag([2.0, 0.5, 3.0])]);
    let inv = P::nums4(&P::mat_inverse(&m).unwrap());
    assert!(close(&P::mat_mul(&inv, &m), &IDENTITY, 1e-12));
    // negative control: a singular matrix has none
    assert!(P::mat_inverse(&diag([1.0, 0.0, 1.0])).is_err());
}

#[test]
fn uniform_scale_scales_about_the_centre() {
    let sk = skeleton(vec![plain("a", None, [0.0, 10.0, 0.0], [0.0, 20.0, 0.0])]);
    let p = with(bone_pose("a", [0.0; 3], [0.0; 3]), "general_scale", "2.0");
    let m = *world(&sk, &poses(vec![p]), None).get("a").unwrap();
    assert!(close3(point(&m, [0.0, 20.0, 0.0]), [0.0, 30.0, 0.0], 1e-9));
    near(point(&m, [0.0, 10.0, 0.0])[1].f(), 10.0, 1e-9, "centre");
}

// ------------------------------------------------------------------ InheritsScaleTest: bones with inherits_scale
// false (every Genesis 9 bone but the hip; spec/FORMAT.md "Space and units")

fn chain(inherits: bool) -> Vec<Bone> {
    let b = with(plain("b", Some("a"), [0.0, 10.0, 0.0], [0.0, 20.0, 0.0]), "inherits_scale", &inherits.to_string());
    skeleton(vec![plain("a", None, [0.0; 3], [0.0, 10.0, 0.0]), b])
}

#[test]
fn scaled_parent_moves_the_child_without_scaling_it() {
    let pa = with(bone_pose("a", [0.0, 0.0, 90.0], [0.0; 3]), "general_scale", "2.0");
    let ps = poses(vec![pa, bone_pose("b", [0.0; 3], [0.0; 3])]);
    let m = *world(&chain(false), &ps, None).get("b").unwrap();
    assert!(close3(point(&m, [0.0, 10.0, 0.0]), [-20.0, 0.0, 0.0], 1e-9)); // centre: scaled
    assert!(close3(point(&m, [0.0, 20.0, 0.0]), [-30.0, 0.0, 0.0], 1e-9)); // length: not
    // negative control: an inheriting child is scaled too
    let full = *world(&chain(true), &ps, None).get("b").unwrap();
    assert!(close3(point(&full, [0.0, 20.0, 0.0]), [-40.0, 0.0, 0.0], 1e-9));
}

#[test]
fn child_keeps_its_own_scale_and_translation() {
    let pa = with(bone_pose("a", [10.0, -20.0, 30.0], [0.0; 3]), "scale", "[1.5, 0.8, 1.2]");
    let pb = with(bone_pose("b", [0.0, 0.0, 40.0], [1.0, 0.5, 0.0]), "scale", "[0.9, 1.1, 1.0]");
    let w = world(&chain(false), &poses(vec![pa, pb]), None);
    // the centre goes where the parent takes centre + translation; the linear part is rotation only times own
    let want_c = fs(&point(w.get("a").unwrap(), [1.0, 10.5, 0.0]));
    assert!(close3(point(w.get("b").unwrap(), [0.0, 10.0, 0.0]), [want_c[0], want_c[1], want_c[2]], 1e-9));
    let xyz = Order::parse("XYZ").unwrap();
    let rot = axes::quat_to_matrix(R::local_rotation(&f([10.0, -20.0, 30.0]), xyz, f(NO_TURN)).unwrap());
    let own = P::mat_mul(
        &axes::quat_to_matrix(R::local_rotation(&f([0.0, 0.0, 40.0]), xyz, f(NO_TURN)).unwrap()),
        &diag([0.9, 1.1, 1.0]),
    );
    let want = P::mat_mul(&rot, &own);
    let b = w.get("b").unwrap();
    for r in 0..3 {
        common::close(&fs(&b[r][..3]), &fs(&want[r][..3]), 1e-9);
    }
}

#[test]
fn inherits_scale_channels_from_world_round_trip() {
    let no = |v: Value| with(v, "inherits_scale", "false");
    let sk = skeleton(vec![
        bone("hip", None, [0.0, 100.0, 0.0], [0.0, 90.0, 0.0], NO_TURN, "YZX"),
        no(bone("thigh", Some("hip"), [10.0, 95.0, 0.0], [10.0, 50.0, 0.0], quat(2, 30.0), "XZY")),
        no(bone("shin", Some("thigh"), [10.0, 50.0, 0.0], [10.0, 10.0, 0.0], quat(0, -12.0), "ZYX")),
        no(plain("foot", Some("shin"), [10.0, 10.0, 0.0], [10.0, 5.0, 8.0])),
    ]);
    let ps = poses(vec![
        with(bone_pose("hip", [5.0, -12.0, 7.0], [3.0, -4.0, 2.0]), "scale", "[1.1, 0.95, 1.05]"),
        with(bone_pose("thigh", [-40.0, 15.0, 22.0], [0.5, 0.0, -1.0]), "scale", "[1.2, 1.0, 0.9]"),
        with(bone_pose("shin", [60.0, -5.0, 3.0], [0.0; 3]), "general_scale", "1.08"),
        bone_pose("foot", [10.0, 0.0, -5.0], [0.0; 3]),
    ]);
    let w = world(&sk, &ps, None);
    let got = P::channels_from_world(&sk, &|n| w.get(n).copied(), None, &no_centers).unwrap();
    for p in &ps {
        let name = p.bone().unwrap();
        let g = got.get(name).unwrap();
        for (x, y) in g.rotation.iter().zip(fs(p.rotation().unwrap())) {
            near(*x, y, 1e-9, &format!("{name} rotation"));
        }
        for (x, y) in g.translation.iter().zip(fs(&p.translation().unwrap())) {
            near(*x, y, 1e-9, &format!("{name} translation"));
        }
        for (x, y) in g.scale.iter().zip(fs(p.scale().unwrap())) {
            near(*x, y * p.general_scale().unwrap().f(), 1e-9, &format!("{name} scale"));
        }
    }
    // a bone left out stays at rest under its scaled parent
    let some = |n: &str| if n == "foot" { None } else { w.get(n).copied() };
    let rest = P::channels_from_world(&sk, &some, None, &no_centers).unwrap();
    assert_eq!(rest.get("foot").unwrap().rotation, vec![0.0, 0.0, 0.0]);
    assert_eq!(rest.get("foot").unwrap().scale, [1.0, 1.0, 1.0]);
}

#[test]
fn figure_scale_reaches_every_bone() {
    // Daz Studio 6.26 (2026-12-11): Genesis 9 scaled to 0.9 has every bone, those that do not inherit scale too, at
    // world scale 0.9; only a parent bone's own scale stays out of a child that does not inherit it
    let sk = chain(false);
    let pa = with(bone_pose("a", [0.0, 0.0, 90.0], [0.0; 3]), "general_scale", "2.0");
    let obj = mat_mul_all(&[P::translation(f([5.0, 0.0, 0.0])), diag([0.9, 0.9, 0.9])]);
    let w = world(&sk, &poses(vec![pa, bone_pose("b", [0.0; 3], [0.0; 3])]), Some(&obj));
    assert!(close3(point(w.get("b").unwrap(), [0.0, 10.0, 0.0]), [5.0 - 18.0, 0.0, 0.0], 1e-9));
    assert!(close3(point(w.get("b").unwrap(), [0.0, 20.0, 0.0]), [5.0 - 27.0, 0.0, 0.0], 1e-9));
    let got = P::channels_from_world(&sk, &|n| w.get(n).copied(), Some(&obj), &no_centers).unwrap();
    near(got.get("a").unwrap().scale[0], 2.0, 1e-9, "a scale");
    assert_eq!(got.get("b").unwrap().scale, [1.0, 1.0, 1.0]);
}

// ------------------------------------------------------------------ PivotTest: joint centres that sliders move
// (spec/FORMAT.md "Sliders")

#[test]
fn moved_centre_is_conjugated_local_part() {
    // W_parent * T(c + d + t) L S T(-c - d) == W_parent * T(c) [T(d) (T(t) L S) T(-d)] T(-c)
    let b = &skeleton(vec![bone("a", None, [1.0, 12.0, -2.0], [1.0, 20.0, -2.0], quat(0, 25.0), "ZXY")])[0];
    let p = &poses(vec![with(bone_pose("a", [15.0, -40.0, 70.0], [0.3, -1.2, 2.0]), "scale", "[1.1, 0.9, 1.0]")])[0];
    let d = [0.4, -0.25, 0.7];
    let c = fs(&b.center().unwrap());
    let moved = P::local_matrix(b, p, Some(f(std::array::from_fn(|k| c[k] + d[k])))).unwrap();
    let neg = |v: [f64; 3]| f(v.map(|x| -x));
    let c3 = [c[0], c[1], c[2]];
    let local = P::local_matrix(b, p, None).unwrap();
    let inner = P::mat_mul(&P::translation(neg(c3)), &P::mat_mul(&local, &P::translation(f(c3)))); // T(t) L S about the origin
    let want = mat_mul_all(&[P::translation(f(c3)), P::translation(f(d)), inner, P::translation(neg(d)), P::translation(neg(c3))]);
    assert!(close(&moved, &want, 1e-12));
    assert!(!close(&moved, &local, 1e-3)); // negative control: the move matters
}

/// `values[cid]` of a dict of control values
fn reader(values: &Value) -> impl Fn(&Value) -> dbb_format::Result<f64> + '_ {
    move |cid: &Value| Ok(values.get(cid.as_str().unwrap()).unwrap().num().unwrap().f())
}

#[test]
fn synthetic_sliders_figure() {
    let fig = sample("pose", "cube_figure(sliders=True)");
    let values = sample("pose", "cube_slider_values()");
    let sk = P::skeleton(get(&fig, "skeleton")).unwrap();
    let ps = P::poses(get(&fig, "pose")).unwrap();
    let pivots = get(&fig, "driven_pivots").as_list().unwrap().clone();
    let centers = P::current_centers(&sk, &pivots, &reader(&values), "center").unwrap();
    let v = |cid: &str| get(&values, cid).num().unwrap().f();
    assert_eq!(centers.items, vec![("upper".to_string(), vec![v("upper:XOrigin"), v("upper:YOrigin"), 0.0])]);
    places(centers.get("upper").unwrap()[1], 10.0 + 2.0 * (0.5 + 0.8 * 0.25));
    let at_centers = |n: &str| centers.get(n).map(|c| f([c[0], c[1], c[2]]));
    assert!(max_of(&P::deviation(&sk, &ps, None, &at_centers).unwrap()) < 1e-9);
    // without the moved centre the channels do not give Daz's matrices
    assert!(max_of(&P::deviation(&sk, &ps, None, &no_centers).unwrap()) > 0.1);
    // with the sliders' own values at 0 the centres are the skeleton's
    let zero = sample("pose", "cube_slider_values(own 0)");
    for (b, c) in &P::current_centers(&sk, &pivots, &reader(&zero), "center").unwrap().items {
        let rest = sk.iter().find(|x| x.name().unwrap() == b).unwrap();
        assert_eq!(c, &fs(&rest.center().unwrap()), "{b}");
    }
}

/// `assertAlmostEqual(a, b)`: equal to 7 places
#[track_caller]
fn places(a: f64, b: f64) {
    assert!(((a - b) * 1e7).round() == 0.0, "{a} vs {b}");
}

#[test]
fn identity_and_int_inputs() {
    // the identity is exact, and int inputs stay ints where Python kept them
    assert_eq!(fs(&P::translation(i([1, 2, 3]))[0]), vec![1.0, 0.0, 0.0, 1.0]);
    assert!(matches!(P::translation(i([1, 2, 3]))[0][3], Int(1)));
    assert!(close(&P::mat_mul(&IDENTITY, &IDENTITY), &IDENTITY, 0.0));
}

#[test]
fn fields_are_read_where_used() {
    // tests/blender/test_animation_export_synth.py: the figure node as a bone without `parent`, `end` or
    // `inherits_scale`, its channels without `bone` and `world_matrix`; Python read each field only where it used it
    let b = Bone::from_value(&j(r#"{"name": "figure", "center": [0.0, 0.0, 0.0], "orientation": [1.0, 0.0, 0.0, 0.0],
        "rotation_order": "XYZ"}"#))
    .unwrap();
    let ch = BonePose::from_value(&j(r#"{"rotation": [0.0, 0.0, 90.0], "translation": [1.0, 2.0, 3.0],
        "scale": [1.0, 1.0, 1.0], "general_scale": 1.0}"#))
    .unwrap();
    let m = P::local_matrix(&b, &ch, None).unwrap();
    assert!(close3(point(&m, [0.0, 0.0, 0.0]), [1.0, 2.0, 3.0], 1e-12));
    // where a function reads the missing field, its KeyError
    let err = |r: dbb_format::Result<ByName<M4>>| match r {
        Err(dbb_format::Error::Key(k)) => k,
        other => panic!("{other:?}"),
    };
    let ps = poses(vec![bone_pose("figure", [0.0; 3], [0.0; 3])]);
    assert_eq!(err(P::world_matrices(std::slice::from_ref(&b), &ps, None, &no_centers)), "parent");
    // a bad rotation order raises only where it is used, after the orientation is read
    let bad = Bone::from_value(&j(r#"{"name": "a", "parent": null, "center": [0.0, 0.0, 0.0], "rotation_order": "ABC"}"#))
        .unwrap();
    assert!(matches!(P::local_matrix(&bad, &ch, None), Err(dbb_format::Error::Key(k)) if k == "orientation"));
    let mut fixed = bad.clone();
    fixed.orientation = Ok([Float(1.0), Float(0.0), Float(0.0), Float(0.0)]);
    assert!(matches!(P::local_matrix(&fixed, &ch, None), Err(dbb_format::Error::Value(m)) if m.contains("unknown rotation order")));
}

// ------------------------------------------------------------------ Blender's rest frames (root plan item 78)

const ORDERS: [&str; 6] = ["XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"];

/// The bones the frame tests try: every rotation order, its end on either side of its twist axis, a turned orientation
fn framed_bones() -> Vec<(Value, Order)> {
    let mut out = Vec::new();
    for (k, order) in ORDERS.iter().enumerate() {
        for side in [12.0, -7.0] {
            let q = R::quat_mul(quat(k % 3, 25.0 + 10.0 * k as f64).map(Float), quat((k + 1) % 3, -40.0).map(Float));
            let o = Order::parse(order).unwrap();
            let along = axes::quat_to_matrix(q);
            let center = [3.0, 90.0, -2.0];
            // off the axis by a little: a Daz bone's end point is seldom exactly on it
            let end = [0, 1, 2].map(|i| center[i] + side * along[i][o.0[0]].f() + 0.1 * along[i][(o.0[0] + 1) % 3].f());
            out.push((bone("b", None, center, end, q.map(|n| n.f()), order), o));
        }
    }
    out
}

/// `B * m * B^T`, B the matrix whose columns are a frame's axes
fn in_armature(axes: &P::M3, m: &M4) -> [[f64; 3]; 3] {
    std::array::from_fn(|i| {
        std::array::from_fn(|j| (0..3).flat_map(|k| (0..3).map(move |l| (k, l))).map(|(k, l)| axes[k][i] * m[k][l].f() * axes[l][j]).sum())
    })
}

#[test]
fn blender_euler_angles_are_the_daz_channels() {
    // what the frame, the Euler order and the channel map are for: Blender's rotation in the bone's frame is Daz's
    let channels = [31.0, -52.0, 17.0];
    for (value, order) in framed_bones() {
        let b = Bone::from_value(&value).unwrap();
        let daz = R::local_rotation(&channels.map(Float), order, b.orientation().unwrap()).unwrap();
        let m = axes::quat_to_matrix(daz);
        let want = axes::matrix_to_blender(&[m[0], m[1], m[2]]);
        let mut euler = [Float(0.0); 3];
        for (a, (index, sign)) in P::channel_map(&b).unwrap().into_iter().enumerate() {
            euler[index] = Float(sign * channels[a]);
        }
        let mode = Order::parse(&P::rotation_mode(&b).unwrap()).unwrap();
        let none = [1.0, 0.0, 0.0, 0.0].map(Float);
        let turned = axes::quat_to_matrix(R::local_rotation(&euler, mode, none).unwrap());
        let got = in_armature(&P::bone_frame(&b).unwrap().axes, &turned);
        for i in 0..3 {
            for j in 0..3 {
                near(got[i][j], want[i][j].f(), 1e-12, &format!("{} [{i}][{j}]", value.repr()));
            }
        }
    }
}

#[test]
fn frame_holds_the_bone() {
    for (value, order) in framed_bones() {
        let b = Bone::from_value(&value).unwrap();
        let P::Frame { head, tail, axes: [x, y, z] } = P::bone_frame(&b).unwrap();
        let (c, e) = (b.center().unwrap(), b.end().unwrap());
        assert_eq!(head, axes::point_to_blender(c).map(|n| n.f()));
        let length = (0..3).map(|i| (e[i] - c[i]).f().powi(2)).sum::<f64>().sqrt() / 100.0;
        for i in 0..3 {
            near(tail[i] - head[i], y[i] * length, 1e-12, "the tail lies on the bone's Y at the bone's length");
            // a right-handed frame of unit axes
            near(x[(i + 1) % 3] * y[(i + 2) % 3] - x[(i + 2) % 3] * y[(i + 1) % 3], z[i], 1e-12, "z = x cross y");
        }
        // Y is the twist axis, on the side of the end point
        let o = axes::quat_to_matrix(b.orientation().unwrap());
        let twist = axes::vector_to_blender([0, 1, 2].map(|i| o[i][order.0[0]])).map(|n| n.f());
        near((0..3).map(|i| twist[i] * y[i]).sum::<f64>().abs(), 1.0, 1e-12, "bone Y is the twist axis");
        let ends = axes::point_to_blender(e).map(|n| n.f());
        assert!((0..3).map(|i| (ends[i] - head[i]) * y[i]).sum::<f64>() > 0.0, "{}", value.repr());
        // a translation channel moves the bone as Daz does, in the parent's axes
        let map = P::translation_map(&b).unwrap();
        let t = [4.0, -5.0, 6.0];
        let loc = map.map(|row| row[0] * t[0] + row[1] * t[1] + row[2] * t[2]);
        let moved: [f64; 3] = [0, 1, 2].map(|i| x[i] * loc[0] + y[i] * loc[1] + z[i] * loc[2]);
        for (got, want) in moved.into_iter().zip([0.04, -0.06, -0.05]) {
            near(got, want, 1e-12, "translation channels");
        }
        // the exporter reads the same map off the armature
        let rest: P::M3 = [0, 1, 2].map(|i| [x[i], y[i], z[i]]);
        assert_eq!(P::rest_channel_map(b.orientation().unwrap(), &rest), P::channel_map(&b).unwrap(), "{}", value.repr());
    }
}

#[test]
fn frames_by_hand() {
    // an unturned bone along +Y, order YZX: Blender's Y is Daz's Y (up: Blender's Z), and nothing is relabelled
    let b = |end: [f64; 3], order: &str| Bone::from_value(&plain_order(end, order)).unwrap();
    let up = b([0.0, 110.0, 0.0], "YZX");
    let f = P::bone_frame(&up).unwrap();
    assert_eq!((f.head, f.tail), ([0.0, 0.0, 1.0], [0.0, 0.0, 1.1]));
    assert_eq!(f.axes, [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]);
    assert_eq!(P::rotation_mode(&up).unwrap(), "YZX");
    assert_eq!(P::channel_map(&up).unwrap(), [(0, 1.0), (1, 1.0), (2, 1.0)]);
    // along -X with order XYZ (a right arm): X is the twist and becomes Blender's -Y, Daz's Y Blender's X
    let arm = b([-10.0, 100.0, 0.0], "XYZ");
    assert_eq!(P::rotation_mode(&arm).unwrap(), "YXZ");
    assert_eq!(P::channel_map(&arm).unwrap(), [(1, -1.0), (0, 1.0), (2, 1.0)]);
    // a bone without length gets one, on the positive side
    let point = P::bone_frame(&b([0.0, 100.0, 0.0], "ZXY")).unwrap();
    near((0..3).map(|i| (point.tail[i] - point.head[i]).powi(2)).sum::<f64>().sqrt(), P::MIN_BONE_CM / 100.0, 1e-15, "length");
    assert_eq!(P::channel_map(&b([0.0, 100.0, 0.0], "ZXY")).unwrap(), [(0, 1.0), (2, -1.0), (1, 1.0)]);
}

fn plain_order(end: [f64; 3], order: &str) -> Value {
    bone("b", None, [0.0, 100.0, 0.0], end, [1.0, 0.0, 0.0, 0.0], order)
}
