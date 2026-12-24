// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `animation` (plan item 10.1): what importers key for an animated package, checked against the cube figure's
//! animation as dbb-synth models it (spec/FORMAT.md "Animation"; was tests/test_animation.py, plan item 29.3). The
//! package and what Daz shows at each frame come from `common/samples.rs`.

mod common;

use common::*;
use dbb_format::animation::{self as A, Keys, Ordered};
use dbb_format::num::Num;
use dbb_format::pose::{self as P, M4};
use dbb_format::record::rows;
use dbb_format::value::Value;
use dbb_format::{Error, Result};
use std::collections::HashSet;

const TOL: f64 = 1e-9;

fn close(a: &Value, b: &Value, tol: f64) -> bool {
    A::same(a, b, tol).unwrap()
}

fn floats_value(xs: &[f64]) -> Value {
    Value::List(xs.iter().map(|&x| Value::Float(x)).collect())
}

fn m4_value(m: &M4) -> Value {
    Value::List(m.iter().map(|r| Value::List(r.iter().map(|x| Value::Float(x.f())).collect())).collect())
}

struct Anim {
    fx: Value,
    family: Vec<Value>,
    count: i64,
    keys: Keys,
}

/// `chains[id]`: CubeFigure -> [CubeFigure], CubeCap -> [CubeCap, CubeFigure] (KeyError for another id)
fn chains(objects: &Value) -> impl Fn(&Value) -> Result<Value> + '_ {
    move |id: &Value| match id.as_str() {
        Some("CubeFigure") => Ok(Value::List(vec![get(objects, "CubeFigure").clone()])),
        Some("CubeCap") => Ok(Value::List(vec![get(objects, "CubeCap").clone(), get(objects, "CubeFigure").clone()])),
        _ => Err(Error::Key(id.py_str())),
    }
}

fn keys_of(objects: &Value, count: i64) -> Keys {
    let family = [get(objects, "CubeFigure").clone(), get(objects, "CubeCap").clone()];
    A::figure_keys(&family, &chains(objects), &Value::Int(count), None).unwrap_or_else(|e| panic!("{e:?}"))
}

fn anim() -> Anim {
    let fx = fixture("animation");
    let count = get(&fx, "timeline/frame_count").as_int().unwrap();
    let objects = get(&fx, "objects");
    let family = vec![get(objects, "CubeFigure").clone(), get(objects, "CubeCap").clone()];
    let keys = keys_of(objects, count);
    Anim { fx, family, count, keys }
}

impl Anim {
    fn frames(&self) -> &[Value] {
        get(&self.fx, "frames").as_list().unwrap()
    }

    fn constant(&self, name: &str) -> f64 {
        get(&self.fx, &format!("constants/{name}")).num().unwrap().f()
    }
}

fn bone<'a>(keys: &'a Keys, name: &str, kind: &str) -> &'a [Vec<f64>] {
    &keys
        .bones
        .items
        .iter()
        .find(|((b, k), _)| b.as_str() == Some(name) && k.as_str() == Some(kind))
        .unwrap_or_else(|| panic!("no keys for ({name}, {kind})"))
        .1
}

fn pose_of<'a>(poses: &'a Ordered<Value, Value>, name: &str) -> &'a Value {
    &poses.items.iter().find(|(b, _)| b.as_str() == Some(name)).unwrap_or_else(|| panic!("no pose of {name}")).1
}

/// BonePose dicts by bone
fn by_bone(poses: &Value) -> Vec<(String, &Value)> {
    poses.as_list().unwrap().iter().map(|p| (get(p, "bone").py_str(), p)).collect()
}

fn find<'a>(by: &'a [(String, &'a Value)], name: &str) -> &'a Value {
    by.iter().find(|(b, _)| b == name).unwrap_or_else(|| panic!("no {name}")).1
}

#[test]
fn timeline() {
    let a = anim();
    assert_eq!(A::frames(get(&a.fx, "timeline")).unwrap(), (0..13).collect::<Vec<i64>>());
    let s = A::series(&j("[4.0]"), &Value::Int(3)).unwrap();
    assert!(Value::List(s).py_eq(&j("[4.0, 4.0, 4.0]")));
}

#[test]
fn poses_are_what_daz_shows() {
    let a = anim();
    for (f, fr) in a.frames().iter().enumerate() {
        let want = by_bone(get(fr, "pose"));
        for (name, p) in &a.keys.poses[f].items {
            for k in ["rotation", "translation", "scale", "general_scale"] {
                assert!(close(get(p, k), get(find(&want, &name.py_str()), k), TOL), "{f} {} {k}", name.py_str());
            }
        }
        let centers = get(fr, "centers").as_dict().unwrap();
        let got: HashSet<&str> = a.keys.centers[f].items.iter().map(|(n, _)| n.as_str()).collect();
        assert_eq!(got, centers.keys().collect());
        for (name, c) in centers.iter() {
            assert!(close(&floats_value(a.keys.centers[f].get(name).unwrap()), c, TOL), "{f} {name}");
        }
    }
}

#[test]
fn user_part_on_bone_keys() {
    let a = anim();
    let upper_x = a.constant("UPPER_X");
    let b = |name, kind| bone(&a.keys, name, kind);
    for f in 0..a.count as usize {
        let t = get(&a.fx, &format!("anim_t/{f}")).num().unwrap().f();
        let at = |xs: &[f64], want: [f64; 3]| assert!(close(&floats_value(xs), &floats_value(&want), TOL), "{f}");
        // upper's Z: the user's 5t, Smile's part taken out; X and Y as shown
        at(&b("upper", "rotation")[f], [upper_x + 30.0 * t, 10.0 * t, 5.0 * t]);
        at(&b("tip", "translation")[f], [0.0, 0.0, 0.0]); // all Happy's part
        at(&b("lower", "translation")[f], [3.0 * t, 0.0, 0.0]);
        at(&b("lower", "scale")[f], [1.0 + 0.1 * t; 3]);
        at(&b("tip", "scale")[f], [1.0, 1.0 + 0.25 * t, 1.0]);
        // upper does not inherit lower's scale; Blender's bones do: its own scale over lower's
        at(&b("upper", "scale")[f], [1.0 / (1.0 + 0.1 * t); 3]);
    }
    let got: HashSet<(String, String)> =
        a.keys.bones.items.iter().map(|((b, k), _)| (b.py_str(), k.py_str())).collect();
    let want: HashSet<(String, String)> = [
        ("lower", "rotation"),
        ("lower", "translation"),
        ("lower", "scale"),
        ("upper", "rotation"),
        ("upper", "scale"),
        ("tip", "rotation"),
        ("tip", "translation"),
        ("tip", "scale"),
    ]
    .into_iter()
    .map(|(b, k)| (b.to_string(), k.to_string()))
    .collect();
    assert_eq!(got, want);
    let driven: Vec<(String, String, String)> =
        a.keys.driven.items.iter().map(|((b, c, x), _)| (b.py_str(), c.py_str(), x.py_str())).collect();
    assert!(driven.contains(&("tip".into(), "rotation".into(), "x".into())), "{driven:?}");
    assert!(a.keys.warnings.is_empty(), "{:?}", a.keys.warnings);
}

#[test]
fn sliders_and_morphs() {
    let a = anim();
    for (f, fr) in a.frames().iter().enumerate() {
        for (cid, v) in get(fr, "own").as_dict().unwrap().iter() {
            let got = &a.keys.sliders.items.iter().find(|(c, _)| c.as_str() == Some(cid)).unwrap().1;
            assert!((got[f] - v.num().unwrap().f()).abs() < 5e-13, "{f} {cid}");
        }
        let stretch = &a.keys.morphs.items[0].1;
        assert!((stretch[f] - get(fr, "stretch").num().unwrap().f()).abs() < 5e-13, "{f}");
    }
    let morphs: Vec<(String, String)> = a.keys.morphs.items.iter().map(|((r, m), _)| (r.py_str(), m.py_str())).collect();
    assert_eq!(morphs, [("CubeFigure".to_string(), "Stretch".to_string())]);
}

#[test]
fn blender_chain_with_compensation_matches_daz() {
    // bones that all inherit scale, with the keyed scales, put every bone where Daz's rule puts it
    let a = anim();
    let fig = &a.family[0];
    let skeleton = P::skeleton(get(fig, "skeleton")).unwrap();
    let mut inheriting_v = get(fig, "skeleton").clone();
    for b in list(&mut inheriting_v, "") {
        set(b, "inherits_scale", Value::Bool(true));
    }
    let inheriting = P::skeleton(&inheriting_v).unwrap();
    let upper_scale = bone(&a.keys, "upper", "scale");
    let mut negative_checked = 0;
    for (f, fr) in a.frames().iter().enumerate() {
        let world: M4 = rows::<4, 4>(get(fr, "world")).unwrap();
        let centers = get(fr, "centers");
        let centers = |name: &str| -> Option<[Num; 3]> { centers.get(name).map(|c| rows::<1, 3>(&Value::List(vec![c.clone()])).unwrap()[0]) };
        let daz = P::world_matrices(&skeleton, &P::poses(get(fr, "pose")).unwrap(), Some(&world), &centers).unwrap();
        let mut blender_pose = get(fr, "pose").clone();
        for p in list(&mut blender_pose, "") {
            if get(p, "bone").as_str() == Some("upper") {
                set(p, "scale", floats_value(&upper_scale[f]));
                set(p, "general_scale", Value::Float(1.0));
            }
        }
        let model = P::world_matrices(&inheriting, &P::poses(&blender_pose).unwrap(), Some(&world), &centers).unwrap();
        for b in get(fig, "skeleton").as_list().unwrap() {
            let name = get(b, "name").py_str();
            let (m, d) = (model.get(&name).unwrap(), daz.get(&name).unwrap());
            assert!(close(&m4_value(m), &m4_value(d), 1e-9), "{f} {name}");
        }
        // negative control: without the compensation upper and tip are off
        let plain = P::world_matrices(&inheriting, &P::poses(get(fr, "pose")).unwrap(), Some(&world), &centers).unwrap();
        if get(&a.fx, &format!("anim_t/{f}")).num().unwrap().f().abs() > 0.1 {
            assert!(!close(&m4_value(plain.get("tip").unwrap()), &m4_value(daz.get("tip").unwrap()), 1e-3), "{f}");
            negative_checked += 1;
        }
    }
    assert!(negative_checked > 0);
}

/// An Ordered dict keyed by property keys
fn props(entries: Vec<(Value, Value)>) -> Ordered<Vec<Value>, Value> {
    let mut out = Ordered::default();
    for (k, v) in entries {
        let k = k.as_list().unwrap().clone();
        out.insert(A::tuple_key(&k).unwrap(), k, v);
    }
    out
}

#[test]
fn unlisted_and_constant_properties() {
    let static_ = props(vec![
        (j(r#"["control", "A"]"#), Value::Float(1.0)),
        (j(r#"["morph", "M"]"#), Value::Float(0.0)),
        (j(r#"["bone", "b", "rotation", "x"]"#), Value::Float(5.0)),
    ]);
    let per_frame: Vec<_> = (0..3)
        .map(|i| {
            props(vec![
                (j(r#"["control", "A"]"#), Value::Float(1.0)),
                (j(r#"["morph", "M"]"#), Value::Float(0.5)),
                (j(r#"["bone", "b", "rotation", "x"]"#), Value::Float(i as f64)),
            ])
        })
        .collect();
    let got = Value::List(A::to_channels(&static_, &per_frame).unwrap());
    let want = j(r#"[{"morph": "M", "values": [0.5]},
                     {"bone": "b", "channel": "rotation", "axis": "x", "values": [0.0, 1.0, 2.0]}]"#);
    assert!(got.py_eq(&want), "{}", got.repr());
    let rec = A::channel_record(&j(r#"["bone", "b", "general_scale", null]"#).as_list().unwrap()[..], &j("[1.0]")).unwrap();
    assert!(rec.py_eq(&j(r#"{"bone": "b", "channel": "general_scale", "values": [1.0]}"#)), "{}", rec.repr());
}

#[test]
fn world_series() {
    let a = anim();
    let objects = get(&a.fx, "objects");
    let count = Value::Int(a.count);
    let hat = A::world_series(get(objects, "Hat"), &count).unwrap();
    assert!(close(&hat[0], get(&a.frames()[0], "hat"), TOL));
    let cap = A::world_series(get(objects, "CubeCap"), &count).unwrap();
    assert_eq!(cap.len() as i64, a.count);
    assert!(close(&cap[5], get(objects, "CubeCap/world_matrix"), TOL));
}

#[test]
fn fitted_figure_lists_only_its_own_bones() {
    let a = anim();
    let mut objects = get(&a.fx, "objects").clone();
    let world = get(&objects, "CubeCap/world_matrix").clone();
    let animation = j(r#"{"world_matrices": [], "channels": [{"bone": "upper", "channel": "rotation", "axis": "x", "values": [99.0]}]}"#);
    set(&mut objects, "CubeCap/animation", animation);
    list(&mut objects, "CubeCap/animation/world_matrices").push(world);
    let keys = keys_of(&objects, a.count);
    let upper = pose_of(&keys.poses[0], "upper");
    let x = get(upper, "rotation/0").num().unwrap().f();
    assert!((x - (a.constant("UPPER_X") - 30.0)).abs() <= TOL, "{x}");
}

#[test]
fn static_frame_is_the_package() {
    // at ANIM_CURRENT the keys are what the importer's static pose sets
    let a = anim();
    let f = (a.constant("ANIM_CURRENT") - a.constant("ANIM_START")) as usize;
    let p = by_bone(get(&a.family[0], "pose"));
    let upper = pose_of(&a.keys.poses[f], "upper");
    assert!(close(get(upper, "rotation"), get(find(&p, "upper"), "rotation"), TOL));
    assert!(close(&floats_value(&bone(&a.keys, "upper", "scale")[f]), &j("[1.0, 1.0, 1.0]"), TOL));
}
