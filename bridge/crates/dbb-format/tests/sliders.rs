// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `sliders`: property names, channel offsets and the own values a pose preset holds (format/SPEC.md "Sliders"; was
//! tests/test_sliders.py, plan item 29.3). synth's figures come from `tests/fixture_sliders.py`; `daz_preset_pose`
//! here is synth.daz_preset_pose (what Daz shows for a preset's own values), written again on `formula`.

mod common;

use common::*;
use dbb_format::formula::{self as F, Interner, Records};
use dbb_format::num::{Float, Num};
use dbb_format::sliders as S;
use dbb_format::value::Value;
use std::collections::HashMap;

/// A figure's controls for `formula.evaluate` and `formula.input_value`
struct Formulas {
    ids: Interner,
    recs: Records,
    sources: Vec<Value>,
}

impl Formulas {
    fn new(fig: &Value) -> Formulas {
        let mut ids = Interner::default();
        let mut recs = Records::new(get(fig, "controls").as_list().unwrap(), &mut ids).unwrap();
        let sources = std::mem::take(&mut recs.sources);
        Formulas { ids, recs, sources }
    }

    /// `formula.evaluate(controls, read, own)`: control id -> value
    fn evaluate(&mut self, read: &dyn Fn(&Value) -> f64, own: Option<&Value>) -> HashMap<String, f64> {
        let mut owns = HashMap::new();
        if let Some(Value::Dict(d)) = own {
            for (k, v) in d.iter() {
                owns.insert(self.ids.intern(&Value::str(k)), Ok(v.num().unwrap()));
            }
        }
        let sources = &self.sources;
        let mut read_source = |i: usize| -> F::FResult<Num> { Ok(Float(read(&sources[i]))) };
        let values = F::evaluate(&mut self.recs, &mut read_source, &owns, None, &self.ids)
            .unwrap_or_else(|e| panic!("evaluate: {e:?}"));
        values.into_iter().map(|(id, v)| (self.ids.value(id).py_str(), v.f())).collect()
    }

    /// `formula.input_value(inp, x)` of an input record
    fn input_value(&mut self, inp: &Value, x: f64) -> f64 {
        let inp = self.recs.input(inp, &mut self.ids);
        F::input_value(&inp, Float(x)).unwrap().f()
    }
}

fn axis_index(axis: &str) -> usize {
    "xyz".find(axis).unwrap()
}

fn num(v: &Value, path: &str) -> f64 {
    get(v, path).num_or_bool().unwrap_or_else(|| panic!("{path}: not a number")).f()
}

fn bone_of(p: &Value) -> String {
    get(p, "bone").py_str()
}

/// synth.daz_preset_pose(fig, own_pose, slider_own): the BonePose dicts Daz shows once a pose preset set the own
/// values `own_pose` and the sliders' own values `slider_own` on the figure `fig`, Daz's rotation limits on
fn daz_preset_pose(fig: &Value, own_pose: &[Value], slider_own: Option<&Value>) -> Vec<Value> {
    let mut formulas = Formulas::new(fig);
    let controls: HashMap<String, Value> =
        get(fig, "controls").as_list().unwrap().iter().map(|c| (get(c, "id").py_str(), c.clone())).collect();
    let mine: HashMap<String, Value> = own_pose.iter().map(|p| (bone_of(p), p.clone())).collect();
    let mut shown: Vec<Value> = own_pose.to_vec();
    let mut entries: HashMap<(String, String, String), (Value, bool)> = HashMap::new();
    for (key, driven) in [("driven_channels", true), ("offset_channels", false)] {
        for d in get(fig, key).as_list().unwrap() {
            entries.insert((get(d, "bone").py_str(), get(d, "channel").py_str(), get(d, "axis").py_str()), (d.clone(), driven));
        }
    }
    let bounds: HashMap<String, Value> = get(fig, "skeleton")
        .as_list()
        .unwrap()
        .iter()
        .map(|b| (get(b, "name").py_str(), b.get("rotation_limits").cloned().unwrap_or(Value::Null)))
        .collect();
    let read = |shown: &[Value], src: &Value| -> f64 {
        if get(src, "channel").as_str() != Some("rotation") {
            return 0.0;
        }
        let p = shown.iter().find(|p| bone_of(p) == get(src, "bone").py_str()).unwrap();
        num(p, &format!("rotation/{}", axis_index(get(src, "axis").as_str().unwrap())))
    };
    for _ in 0..4 {
        // a channel's formula may read a channel another formula drives
        let values = {
            let now = shown.clone();
            formulas.evaluate(&|src| read(&now, src), slider_own)
        };
        for pi in 0..shown.len() {
            let bone = bone_of(&shown[pi]);
            for channel in ["rotation", "translation"] {
                for (k, axis) in ["x", "y", "z"].into_iter().enumerate() {
                    let mut v = num(&mine[&bone], &format!("{channel}/{k}"));
                    if let Some((d, driven)) = entries.get(&(bone.clone(), channel.to_string(), axis.to_string())) {
                        let c = &controls[&get(d, "control").py_str()];
                        let (mut add, mut factor) = (if *driven { 0.0 } else { num(c, "value") }, 1.0);
                        for inp in get(c, "inputs").as_list().unwrap() {
                            let src = get(inp, "source");
                            let x = match src.get("control") {
                                Some(cid) => values[&cid.py_str()],
                                None => read(&shown, src),
                            };
                            let x = formulas.input_value(inp, x);
                            if get(inp, "op").as_str() == Some("multiply") {
                                factor *= x;
                            } else {
                                add += x;
                            }
                        }
                        v = (v + add) * factor;
                        if *driven && get(c, "clamped").truthy() {
                            v = v.max(num(c, "min")).min(num(c, "max"));
                        }
                    }
                    if channel == "rotation" {
                        if let Some(lim) = bounds[&bone].get(axis) {
                            v = v.max(num(lim, "0")).min(num(lim, "1"));
                        }
                    }
                    set(&mut shown[pi], &format!("{channel}/{k}"), Value::Float(v));
                }
            }
        }
    }
    shown
}

/// Daz, given the own values `got` (daz_preset_pose), shows the figure's pose
#[track_caller]
fn shows_pose(fig: &Value, got: &[Value], own: &Value) {
    let shows = daz_preset_pose(fig, got, Some(own));
    for (p, q) in shows.iter().zip(get(fig, "pose").as_list().unwrap()) {
        for k in ["rotation", "translation"] {
            for a in 0..3 {
                let (x, y) = (num(p, &format!("{k}/{a}")), num(q, &format!("{k}/{a}")));
                assert!(((x - y) * 1e9).round() == 0.0, "{} {k}: {x} vs {y}", bone_of(p));
            }
        }
    }
}

/// `next(p for p in pose if p["bone"] == bone)[channel]["xyz".index(axis)]`
fn channel(pose: &[Value], bone: &str, channel: &str, axis: &str) -> f64 {
    let p = pose.iter().find(|p| bone_of(p) == bone).unwrap();
    num(p, &format!("{channel}/{}", axis_index(axis)))
}

fn constant(name: &str) -> f64 {
    num(&sample("sliders", "constants"), name)
}

fn own() -> Value {
    j(&format!(r#"{{"CubeFigure:Smile": {:?}, "CubeFigure:Happy": {:?}}}"#, constant("SMILE"), constant("HAPPY")))
}

fn pose_of(fig: &Value) -> Vec<Value> {
    get(fig, "pose").as_list().unwrap().clone()
}

/// `assertAlmostEqual(a, b, places=n)`
#[track_caller]
fn places(a: f64, b: f64, n: i32) {
    assert!(((a - b) * 10f64.powi(n)).round() == 0.0, "{a} vs {b} ({n} places)");
}

fn bytes(s: &str) -> usize {
    s.len()
}

// ------------------------------------------------------------------ SlidersTest

#[test]
fn property_names() {
    assert_eq!(S::property_name("facs_ctrl_MouthSmile:Value"), "facs_ctrl_MouthSmile:Value");
    let long_a = format!("head_ctrl_{}:Value", "a".repeat(60));
    let long_b = format!("head_ctrl_{}:Other", "a".repeat(60));
    let (na, nb) = (S::property_name(&long_a), S::property_name(&long_b));
    assert!(bytes(&na) <= S::NAME_BYTES);
    assert_ne!(na, nb); // same first 54 bytes, told apart by the hash
    assert_eq!(na, S::property_name(&long_a));
    // the hash is SHA-1's first 8 hex digits, as Python's hashlib made them (Blender files keep these names)
    assert_eq!(na, format!("head_ctrl_{}~fbcbe6c5", "a".repeat(44)));
    let wide = "é".repeat(40); // 80 bytes: not cut inside a character
    assert!(bytes(&S::property_name(&wide)) <= S::NAME_BYTES);
    assert_eq!(S::property_name(&wide), format!("{}~bf062a63", "é".repeat(27)));
}

#[test]
fn hidden_names_and_groups() {
    assert_eq!(S::hidden_name("a:Value"), "_dbb:a:Value");
    assert!(bytes(&S::hidden_name(&"x".repeat(70))) <= S::NAME_BYTES);
    assert_eq!(S::group_key("/Pose Controls/Head/Mouth/Lips"), "/Pose Controls/Head/Mouth");
    assert_eq!(S::group_key("/Pose Controls/Head"), "/Pose Controls/Head");
    assert_eq!(S::group_key("/Pose Controls/Hands/Left"), "/Pose Controls/Hands");
    assert_eq!(S::group_key("/Pose Controls/Tests"), "/Pose Controls/Tests");
    assert_eq!(S::group_key("/Morphs/Other"), "/Morphs/Other");
}

#[test]
fn ids_and_offsets() {
    let fig = sample("sliders", "cube_figure(sliders=True)");
    let ids = S::slider_ids(get(&fig, "controls").as_list().unwrap()).unwrap();
    assert!(Value::List(ids).py_eq(&j(r#"["CubeFigure:Happy", "CubeFigure:Smile"]"#)));
    let values = sample("sliders", "cube_slider_values()");
    let read = |cid: &Value| Ok(num(&values, &cid.py_str()));
    let off = S::channel_offsets(get(&fig, "offset_channels").as_list().unwrap(), &read).unwrap();
    let at = |bone: &str, ch: &str| off.iter().find(|((b, c), _)| b.py_str() == bone && c.py_str() == ch).unwrap().1;
    assert_eq!(at("upper", "rotation"), [0.0, 0.0, num(&values, "upper:ZRotate")]);
    assert_eq!(at("tip", "translation"), [0.0, num(&values, "tip:YTranslate"), 0.0]);
    places(num(&values, "upper:ZRotate"), 20.0 * 0.7, 7);
}

#[test]
fn helper_and_modifier_names() {
    assert_eq!(S::helper_name("upper", "pivot+"), "upper.dbb_pivot+");
    assert!(bytes(&S::helper_name(&"b".repeat(70), "offset")) <= S::NAME_BYTES);
    // ids as Genesis 9's sliders have them (format/SPEC.md Control.id): a property of the figure node, a morph's value;
    // Daz's own expression presets set both kinds by modifier name
    assert_eq!(S::modifier_name("Genesis9:Manic EF 10", "Genesis9").as_deref(), Some("Manic EF 10"));
    assert_eq!(S::modifier_name("Genesis9:facs_ctrl_vW", "Genesis9").as_deref(), Some("facs_ctrl_vW"));
    assert_eq!(S::modifier_name("facs_bs_MouthWidenRight:Value", "Genesis9").as_deref(), Some("facs_bs_MouthWidenRight"));
    for cid in ["l_eye:YRotate", "Value", ":Value", "Genesis9:", "Other:facs_ctrl_vW", "a:b:Value", "a/b:Value"] {
        assert_eq!(S::modifier_name(cid, "Genesis9"), None, "{cid}");
    }
}

// ------------------------------------------------------------------ OwnPoseTest: the own values a pose preset holds
// (format/SPEC.md "DSON assets written by Blender to Daz", plan item 17.2)

#[test]
fn own_pose_cube_figure() {
    let fig = sample("sliders", "add_constant_offset(cube_figure(sliders=True))");
    let own = own();
    let (got, changed) = S::own_pose(&pose_of(&fig), &fig, Some(&own)).unwrap();
    let (upper_x, tip_scalar, constant_y) = (constant("UPPER_X"), constant("TIP_SCALAR"), constant("CONSTANT_Y"));
    // the twist bone: the user's part (0); the sliders' parts and the constant: what the user posed (0)
    assert_eq!(channel(&got, "tip", "rotation", "x"), 0.0);
    places(channel(&got, "upper", "rotation", "z"), 0.0, 12);
    places(channel(&got, "tip", "translation", "y"), 0.0, 12);
    places(channel(&got, "lower", "rotation", "y"), 0.0, 12);
    assert_eq!(channel(&got, "upper", "rotation", "x"), upper_x); // no formula
    assert_eq!(changed, 4);
    assert_eq!(channel(&pose_of(&fig), "tip", "rotation", "x"), tip_scalar * upper_x); // kept
    shows_pose(&fig, &got, &own);
    // negative control: a preset of what Daz shows (before plan item 17.2) gets the formulas' parts twice
    let old = daz_preset_pose(&fig, &pose_of(&fig), Some(&own));
    places(channel(&old, "tip", "rotation", "x"), 2.0 * tip_scalar * upper_x, 7);
    places(channel(&old, "lower", "rotation", "y"), 2.0 * constant_y, 7);
    places(channel(&old, "upper", "rotation", "z"), 2.0 * 20.0 * 0.7, 7);
}

#[test]
fn own_pose_daz_shows_the_pose() {
    // random user parts on every channel, sliders and the twist's own part: Daz's rule gives back what was shown
    let mut rng = Rng::new(17);
    let base = sample("sliders", "add_constant_offset(cube_figure(sliders=True))");
    let tip_control = get(&base, "controls").as_list().unwrap().iter().position(|c| get(c, "id").as_str() == Some("tip:XRotate")).unwrap();
    for _ in 0..20 {
        let mut fig = base.clone();
        let own = j(&format!(
            r#"{{"CubeFigure:Smile": {:?}, "CubeFigure:Happy": {:?}}}"#,
            rng.uniform(-1.0, 1.0),
            rng.uniform(-1.0, 1.0)
        ));
        let upper_x = rng.uniform(-60.0, 60.0);
        let twist_own = rng.uniform(-5.0, 5.0);
        set(&mut fig, &format!("controls/{tip_control}/value"), Value::Float(twist_own));
        let values = Formulas::new(&fig).evaluate(&|_| upper_x, Some(&own));
        let mut user: HashMap<&str, [f64; 3]> = HashMap::new();
        for b in ["lower", "upper", "tip"] {
            user.insert(b, rng.floats(-20.0, 20.0));
        }
        let index = |fig: &Value, bone: &str| pose_of(fig).iter().position(|p| bone_of(p) == bone).unwrap();
        for p in list(&mut fig, "pose") {
            let b = bone_of(p);
            set(p, "rotation", Value::List(user[b.as_str()].iter().map(|&x| Value::Float(x)).collect()));
        }
        let (u, t, l) = (index(&fig, "upper"), index(&fig, "tip"), index(&fig, "lower"));
        set(&mut fig, &format!("pose/{u}/rotation/0"), Value::Float(upper_x));
        set(&mut fig, &format!("pose/{u}/rotation/2"), Value::Float(user["upper"][2] + values["upper:ZRotate"]));
        set(&mut fig, &format!("pose/{t}/rotation/0"), Value::Float(values["tip:XRotate"])); // driven: with the user's part
        let tip_y = values["tip:YTranslate"] + user["tip"][1];
        set(&mut fig, &format!("pose/{t}/translation/1"), Value::Float(tip_y));
        set(&mut fig, &format!("pose/{l}/rotation/1"), Value::Float(user["lower"][1] + 3.0));
        let (got, _changed) = S::own_pose(&pose_of(&fig), &fig, Some(&own)).unwrap();
        places(channel(&got, "tip", "rotation", "x"), twist_own, 12);
        places(channel(&got, "upper", "rotation", "z"), user["upper"][2], 9);
        places(channel(&got, "lower", "rotation", "y"), user["lower"][1], 9);
        places(channel(&got, "tip", "translation", "y"), user["tip"][1], 9);
        shows_pose(&fig, &got, &own);
    }
}

fn control_index(fig: &Value, id: &str) -> usize {
    get(fig, "controls").as_list().unwrap().iter().position(|c| get(c, "id").as_str() == Some(id)).unwrap()
}

fn pose_index(fig: &Value, bone: &str) -> usize {
    pose_of(fig).iter().position(|p| bone_of(p) == bone).unwrap()
}

#[test]
fn own_pose_driven_channel_moved_by_something_else() {
    // a constraint (a Rigify rig, IK) turned the twist bone elsewhere: the own value Daz needs for that
    let mut fig = sample("sliders", "cube_figure(sliders=True)");
    let t = pose_index(&fig, "tip");
    set(&mut fig, &format!("pose/{t}/rotation/0"), Value::Float(-10.0));
    let (got, _) = S::own_pose(&pose_of(&fig), &fig, Some(&own())).unwrap();
    places(channel(&got, "tip", "rotation", "x"), -10.0 - constant("TIP_SCALAR") * constant("UPPER_X"), 7);
}

#[test]
fn own_pose_limit_and_multiply() {
    // at its limit the driven channel keeps the user's part: Daz shows the limit with it as well
    let mut fig = sample("sliders", "cube_figure(sliders=True)");
    let tip = control_index(&fig, "tip:XRotate");
    set(&mut fig, &format!("controls/{tip}/min"), Value::Float(-10.0));
    set(&mut fig, &format!("controls/{tip}/max"), Value::Float(10.0));
    let t = pose_index(&fig, "tip");
    set(&mut fig, &format!("pose/{t}/rotation/0"), Value::Float(-10.0));
    let (got, _) = S::own_pose(&pose_of(&fig), &fig, Some(&own())).unwrap();
    assert_eq!(channel(&got, "tip", "rotation", "x"), 0.0);
    shows_pose(&fig, &got, &own());
    // an offset with a multiply input: (own + add) * factor
    let mut fig = sample("sliders", "cube_figure(sliders=True)");
    let z = control_index(&fig, "upper:ZRotate");
    list(&mut fig, &format!("controls/{z}/inputs"))
        .push(j(r#"{"op": "multiply", "source": {"control": "CubeFigure:Master"}, "scalar": 0.0, "addend": 2.0}"#));
    let u = pose_index(&fig, "upper");
    set(&mut fig, &format!("pose/{u}/rotation/2"), Value::Float((7.0 + 20.0 * 0.7) * 2.0)); // the user's 7, Smile 0.7
    let (got, _) = S::own_pose(&pose_of(&fig), &fig, Some(&own())).unwrap();
    places(channel(&got, "upper", "rotation", "z"), 7.0, 7);
}

#[test]
fn own_pose_no_formulas_and_missing_bone() {
    let fig = sample("sliders", "cube_figure()");
    let (got, changed) = S::own_pose(&pose_of(&fig), &j(r#"{"controls": []}"#), Some(&j("{}"))).unwrap();
    assert!(Value::List(got).py_eq(get(&fig, "pose")));
    assert_eq!(changed, 0);
    // a channel of a bone the pose lacks is left out (tip's); a source the pose lacks is an error
    let fig = sample("sliders", "cube_figure(sliders=True)");
    let without = |bone: &str| pose_of(&fig).into_iter().filter(|p| bone_of(p) != bone).collect::<Vec<_>>();
    let (got, changed) = S::own_pose(&without("tip"), &fig, Some(&j("{}"))).unwrap();
    assert_eq!((got.len(), changed), (2, 1)); // upper's Z: the sliders at their exported values
    assert!(matches!(S::own_pose(&without("upper"), &fig, Some(&j("{}"))), Err(dbb_format::Error::Formula(_))));
}

#[test]
fn scale_helpers_and_own_scale() {
    // no scale channel of a bone: no helpers
    let bones = j(r#"[{"name": "a", "parent": null, "inherits_scale": true}]"#);
    let figure_only = [j(r#"{"bone": null, "control": "s"}"#)];
    assert!(S::scale_helpers(bones.as_list().unwrap(), &figure_only).unwrap().is_empty());
    // a helper's value: its factors' product divided by its divisors'
    let values = j(r#"{"a": 2.0, "b": 4.0, "c": 0.5}"#);
    let read = |cid: &Value| Ok(num(&values, &cid.py_str()));
    let entry = (vec![Value::str("a"), Value::str("b")], vec![Value::str("c")]);
    assert_eq!(S::helper_scale(&entry, &read).unwrap(), 16.0);
    // own_scale: the per-axis scale divided by the value, the general scale its own value; a zero value leaves the scale
    let ch = j(r#"{"scale": [1.5, 3.0, 0.75], "general_scale": 1.5}"#);
    let own = S::own_scale(&ch, (Float(1.5), Float(1.0))).unwrap();
    assert!(get(&own, "scale").py_eq(&j("[1.0, 2.0, 0.5]")));
    assert_eq!(num(&own, "general_scale"), 1.0);
    let zero = S::own_scale(&ch, (Float(0.0), Float(1.0))).unwrap();
    assert!(get(&zero, "scale").py_eq(get(&ch, "scale")));
}