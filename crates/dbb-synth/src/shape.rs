// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Figures with shape sliders (plan item 21, spec/FORMAT.md "Sliders"): the shape figure, its sleeve and its mouth,
//! and the stick person with sliders of its own.

use crate::cube::{bone_pose, offset};
use crate::person::{FINGERS, SIDES, node, person_figure, posed};
use crate::records::*;
use crate::rng::Random;
use crate::updates::whole_package;
use crate::{dict, list};
use dbb_format::num::{self, Float, Num};
use dbb_format::pose::{self, ByName, M4};
use dbb_format::record::{field, matrix_value, number, unpack_nums, vec3};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, axes};
use std::collections::{BTreeMap, HashMap, HashSet};

pub const SHAPE_PEOPLE: &str = "/Actor/People/Tests";
pub const SHAPE_PROPORTIONS: &str = "/Actor/Proportions/Tests";
pub const TALL: &str = "ShapeFigure:Tall";
pub const HEAD_SIZE: &str = "ShapeFigure:HeadSize";
pub const SIZE: &str = "ShapeFigure:Size";

/// the shape sliders' own values when sent
pub fn shape_own() -> Value {
    dict! { TALL => 0.4, HEAD_SIZE => 0.2, SIZE => 0.5 }
}

/// A ring of 4 vertices: half width, base height at Tall 0, its bones with their weights, and how far Tall raises it
/// (cm per unit)
#[derive(Clone, Debug)]
pub struct Ring {
    pub half: Num,
    pub y: Num,
    pub bones: Vec<(String, Num)>,
    pub raise: Num,
}

pub fn shape_rings() -> Vec<Ring> {
    let ring = |half: f64, y: f64, bones: &[(&str, f64)], raise: f64| Ring {
        half: Float(half),
        y: Float(y),
        bones: bones.iter().map(|&(b, w)| (b.to_string(), Float(w))).collect(),
        raise: Float(raise),
    };
    vec![
        ring(4.0, 0.0, &[("hip", 1.0)], 0.0),
        ring(4.0, 10.0, &[("hip", 1.0)], 0.0),
        ring(4.0, 20.0, &[("hip", 0.5), ("spine", 0.5)], 2.0),
        ring(4.0, 30.0, &[("spine", 0.5), ("head", 0.5)], 4.0),
        ring(3.0, 34.0, &[("head", 0.5), ("jaw", 0.5)], 4.0),
        ring(2.0, 36.0, &[("eye", 1.0)], 4.0),
        ring(3.0, 38.0, &[("head", 1.0)], 4.0),
    ]
}

/// A bone of the shape figure
#[derive(Clone, Copy, Debug)]
pub struct ShapeBone {
    pub name: &'static str,
    pub parent: Option<&'static str>,
    /// at Tall 0
    pub center: [f64; 3],
    pub end: [f64; 3],
    /// how far Tall raises the centre, the end (cm per unit)
    pub center_per: f64,
    pub end_per: f64,
    pub inherits_scale: bool,
    /// degrees its axes are turned about X
    pub turn: Option<f64>,
    pub order: &'static str,
}

const fn shape_bone(name: &'static str, parent: Option<&'static str>, center: [f64; 3], end: [f64; 3]) -> ShapeBone {
    ShapeBone {
        name, parent, center, end, center_per: 4.0, end_per: 4.0, inherits_scale: false, turn: None, order: "YZX",
    }
}

pub const SHAPE_BONES: [ShapeBone; 5] = [
    ShapeBone {
        center_per: 0.0,
        end_per: 2.0,
        inherits_scale: true,
        ..shape_bone("hip", None, [0.0, 10.0, 0.0], [0.0, 20.0, 0.0])
    },
    ShapeBone { center_per: 2.0, ..shape_bone("spine", Some("hip"), [0.0, 20.0, 0.0], [0.0, 30.0, 0.0]) },
    shape_bone("head", Some("spine"), [0.0, 30.0, 0.0], [0.0, 38.0, 0.0]),
    ShapeBone { turn: Some(20.0), order: "XYZ", ..shape_bone("jaw", Some("head"), [0.0, 33.0, 2.0], [0.0, 33.0, 6.0]) },
    ShapeBone { order: "XYZ", ..shape_bone("eye", Some("head"), [2.0, 36.0, 3.0], [2.0, 36.0, 5.0]) },
];

/// the hip's Y translation, cm per Tall (as Genesis 9's LegsLength moves the hip)
pub const HIP_Y_PER_TALL: f64 = 2.0;
/// general scales: 1 + this * HeadSize (eye: none, under head)
pub const HEAD_SCALE_PER_SIZE: f64 = 0.5;
pub const JAW_SCALE_PER_SIZE: f64 = 0.25;
/// the figure's general scale: 1 + this * Size
pub const FIGURE_SCALE_PER_SIZE: f64 = -0.125;
/// BendFixTall = spine's X rotation / 45 * Tall: a corrective gated by a shape
pub const BEND_FIX_PER_DEGREE: f64 = 1.0 / 45.0;
/// the eye turns 3 degrees about Y at rest, a constant offset channel (as Genesis 9's eyes); LookTall = the eye's Y
/// rotation as shown / 30 * Tall, so its base reads that turn (as Genesis 9's BaseAnime_facs_cbs_EyeLookOutRight)
pub const EYE_TURN: f64 = 3.0;
pub const LOOK_PER_DEGREE: f64 = 1.0 / 30.0;
/// the head's ring
pub const LOOK_DELTAS: [(i64, f64, f64, f64); 4] =
    [(24, 2.0, 0.0, 0.0), (25, 2.0, 0.0, 0.0), (26, 2.0, 0.0, 0.0), (27, 2.0, 0.0, 0.0)];

/// the user's pose: rotations by bone, the hip's own translation
pub fn shape_user() -> Value {
    dict! {
        "rotation" => dict! {
            "hip" => [0.0, 10.0, 0.0], "spine" => [15.0, 0.0, 5.0], "head" => [-10.0, 20.0, 0.0],
            "jaw" => [12.0, 0.0, 0.0], "eye" => [0.0, 0.0, 8.0],
        },
        "hip" => [0.5, 0.0, 0.0],
    }
}

/// Random values in [-1, 1] for the three shape sliders (drawn TALL, HEAD_SIZE, SIZE).
pub fn random_shape(rng: &mut Random) -> Value {
    dict! {
        TALL => rng.uniform(-1.0, 1.0), HEAD_SIZE => rng.uniform(-1.0, 1.0), SIZE => rng.uniform(-1.0, 1.0),
    }
}

/// A random pose as [`shape_user`] has it: each of its bones turned by up to `amplitude` degrees about each axis, the
/// hip moved by up to 3 cm.
pub fn random_shape_pose(rng: &mut Random, amplitude: f64) -> Value {
    let mut three = |a: f64| [rng.uniform(-a, a), rng.uniform(-a, a), rng.uniform(-a, a)];
    let mut rotation = Dict::new();
    for b in SHAPE_BONES {
        rotation.insert(b.name, three(amplitude).value());
    }
    dict! { "rotation" => rotation, "hip" => three(3.0) }
}

/// The shape figure's world matrix: moved and turned 30 degrees about Y, scaled by its general scale `scale` about its
/// origin.
pub fn shape_object_matrix(scale: Num) -> Result<M4> {
    let half = num::radians(15.0);
    let turn = axes::quat_to_matrix([num::cos(half)?, 0.0, num::sin(half)?, 0.0].map(Float));
    let place = translate([3.0, 0.0, -2.0].map(Float));
    Ok(pose::mat_mul(&pose::mat_mul(&place, &turn), &scaling(scale)))
}

fn scaling(scale: Num) -> M4 {
    let (o, one) = (Float(0.0), Float(1.0));
    [[scale, o, o, o], [o, scale, o, o], [o, o, scale, o], [o, o, o, one]]
}

/// `own or {}` over the default own values
fn with_own(default: Value, own: Option<&Value>) -> Result<Value> {
    merged(&default, own.filter(|o| o.truthy()))
}

/// A shape slider's Control record: its value `own[id]`
fn shape_slider(id: &str, label: &str, own: &Value, group: &str) -> Result<Value> {
    let mut c = ctl(id, label, field(own, id)?, -1.0, 1.0, true, list![], group, true);
    set(&mut c, "shape", true)?;
    Ok(c)
}

/// The Control record of a general scale: 1 + `per` * the slider `id`
fn scale_control(id: &str, slider: &str, per: f64) -> Value {
    ctl(id, "Scale", 1.0, 0.0, 10.0, false, [add(slider, per, 0.0)], "/General/Transforms/Scale", false)
}

/// Controls of the shape figure: the shape sliders Tall, HeadSize and Size at their own values `own` (id -> value;
/// [`shape_own`] when None); the expression morph TallShape (= Tall); centres and ends that Tall moves; the hip's Y
/// offset; the general scales of head, jaw and the figure; BendFixTall, spine's X rotation times Tall; the eye's
/// constant Y turn and LookTall, which reads it.
pub fn shape_controls(own: Option<&Value>) -> Result<Vec<Value>> {
    let own = with_own(shape_own(), own)?;
    // what a bone's rotation gives, times Tall
    let times_tall = |bone: &str, axis: &str, per: f64| {
        list![
            dict! { "op" => "add", "source" => bone_source(bone, axis), "scalar" => per, "addend" => 0.0 },
            dict! { "op" => "multiply", "source" => dict! { "control" => TALL }, "scalar" => 1.0, "addend" => 0.0 },
        ]
    };
    let mut out = vec![
        shape_slider(TALL, "Tall", &own, SHAPE_PEOPLE)?,
        shape_slider(HEAD_SIZE, "Head Size", &own, SHAPE_PROPORTIONS)?,
        shape_slider(SIZE, "Size", &own, SHAPE_PROPORTIONS)?,
        ctl("TallShape:Value", "Tall Shape", 0.0, 0.0, 1.0, false, [add(TALL, 1.0, 0.0)], "/Morphs/Tests", false),
        ctl("BendFixTall:Value", "Bend Fix Tall", 0.0, -10.0, 10.0, false,
            times_tall("spine", "x", BEND_FIX_PER_DEGREE), TESTS, false),
        ctl("hip:YTranslate", "Y Translate", 0.0, -100.0, 100.0, false, [add(TALL, HIP_Y_PER_TALL, 0.0)],
            "/General/Transforms/Translation", false),
        scale_control("head:Scale", HEAD_SIZE, HEAD_SCALE_PER_SIZE),
        scale_control("jaw:Scale", HEAD_SIZE, JAW_SCALE_PER_SIZE),
        scale_control("ShapeFigure:Scale", SIZE, FIGURE_SCALE_PER_SIZE),
        ctl("eye:YRotate", "Y Rotate", EYE_TURN, -180.0, 180.0, false, list![], "/General/Transforms/Rotation", false),
        ctl("LookTall:Value", "Look Tall", 0.0, -10.0, 10.0, false, times_tall("eye", "y", LOOK_PER_DEGREE), TESTS,
            false),
    ];
    for b in SHAPE_BONES {
        if b.center_per != 0.0 {
            out.push(ctl(format!("{}:YOrigin", b.name), "Center Point Y", b.center[1], -1000.0, 1000.0, false,
                         [add(TALL, b.center_per, 0.0)], "/Joint Editor/Center Point", false));
        }
        out.push(ctl(format!("{}:YEnd", b.name), "End Point Y", b.end[1], -1000.0, 1000.0, false,
                     [add(TALL, b.end_per, 0.0)], "/Joint Editor/End Point", false));
    }
    Ok(out)
}

/// The user's pose: [`shape_user`] when None or empty
fn user_of(user: Option<&Value>) -> Value {
    user.filter(|u| u.truthy()).map_or_else(shape_user, Value::clone)
}

/// The rotation channels `user` gives a bone
fn user_rotation<'a>(user: &'a Value, bone: &str) -> Result<&'a Value> {
    field(field(user, "rotation")?, bone)
}

/// Control id -> value of the shape figure for the shape sliders' own values `own` and the user's pose `user`
/// ([`shape_user`] when None): bone sources read the rotations as Daz shows them, the eye's constant turn added.
pub fn shape_values(own: Option<&Value>, user: Option<&Value>, controls: Option<&[Value]>) -> Result<Value> {
    let user = user_of(user);
    let controls = match controls.filter(|c| !c.is_empty()) {
        Some(c) => c.to_vec(),
        None => shape_controls(None)?,
    };
    let own = with_own(shape_own(), own)?;
    let mut formulas = Formulas::new(&controls)?;
    let turn = match find(&controls, "id", "eye:YRotate") {
        Ok(_) => num_at(&formulas.evaluate(&|_| Ok(Float(0.0)), Some(&own), Some(&["eye:YRotate"]))?, "eye:YRotate")?,
        Err(_) => Float(0.0),
    };
    let read = |s: &Value| -> Result<Num> {
        let (bone, k) = (at_str(s, "bone")?, axis_of(s)?);
        let turned = if (bone, k) == ("eye", 1) { turn } else { Float(0.0) };
        Ok(num_in(field(&user, "rotation")?, bone, k)? + turned)
    };
    formulas.evaluate(&read, Some(&own), None)
}

/// What Daz shows of a shape figure
pub struct Shown {
    /// BonePose records without world matrices
    pub pose: Vec<Value>,
    /// bone name -> centre moved by the shape
    pub centers: Value,
    pub object: M4,
    /// control id -> value
    pub values: Value,
}

/// bone (None: the figure) -> general scale, of a figure's scale channels
fn scales(fig: &Value, values: &Value) -> Result<HashMap<Option<String>, Value>> {
    let mut out = HashMap::new();
    for s in fig.get("scale_channels").map_or(Ok(&[][..]), list_of)? {
        out.insert(field(s, "bone")?.as_str().map(str::to_string), field(values, at_str(s, "control")?)?.clone());
    }
    Ok(out)
}

fn scale_of(scales: &HashMap<Option<String>, Value>, bone: Option<&str>) -> Value {
    scales.get(&bone.map(str::to_string)).map_or(Value::Float(1.0), Value::clone)
}

const ONES: [f64; 3] = [1.0; 3];
const ZERO: [f64; 3] = [0.0; 3];

/// What Daz shows of the shape figure record `fig` once its shape sliders have the own values `own` and the user posed
/// `user` (spec/FORMAT.md "Sliders": offsets added, general scales from their controls, centres from their controls).
pub fn shape_daz_pose(fig: &Value, own: Option<&Value>, user: Option<&Value>) -> Result<Shown> {
    let user = user_of(user);
    let values = shape_values(own, Some(&user), Some(at_list(fig, "controls")?))?;
    let scales = scales(fig, &values)?;
    let mut shown = Vec::new();
    for b in at_list(fig, "skeleton")? {
        let name = at_str(b, "name")?;
        let translation = if name == "hip" { field(&user, "hip")?.clone() } else { ZERO.value() };
        let mut p = bone_pose(name, user_rotation(&user, name)?, translation, ONES, scale_of(&scales, Some(name)));
        for d in at_list(fig, "offset_channels")? {
            if at_str(d, "bone")? == name {
                let channel = if at_str(d, "channel")? == "translation" { "translation" } else { "rotation" };
                add_to(&mut p, channel, axis_of(d)?, num_at(&values, at_str(d, "control")?)?)?;
            }
        }
        shown.push(p);
    }
    let centers = current_centers(field(fig, "skeleton")?, field(fig, "driven_pivots")?, &values, "center")?;
    let object = shape_object_matrix(number(&scale_of(&scales, None))?)?;
    Ok(Shown { pose: shown, centers, object, values })
}

/// (bone name -> world matrix, control values of the shape figure): what Daz shows of the bones of the shape figure and
/// of the bones its fitted figures (`objects`) have of their own (the mouth's tongue: posed by `user` where it names
/// them, its general scale from its own figure's scale channel and controls), for the own values `own`.
pub fn shape_daz_world(objects: &Value, own: Option<&Value>, user: Option<&Value>) -> Result<(ByName<M4>, Value)> {
    let user = user_of(user);
    let fig = field(objects, "ShapeFigure")?;
    let mut shown = shape_daz_pose(fig, own, Some(&user))?;
    let mut skeleton = at_list(fig, "skeleton")?.to_vec();
    let mut have = HashSet::new();
    for b in &skeleton {
        have.insert(at_str(b, "name")?.to_string());
    }
    for (id, o) in dict_of(objects)?.iter() {
        let mut extra = Vec::new();
        for b in at_list(o, "skeleton")? {
            if id != at_str(fig, "id")? && !have.contains(at_str(b, "name")?) {
                extra.push(b);
            }
        }
        if extra.is_empty() {
            continue;
        }
        let own_values = evaluate(at_list(o, "controls")?, &|_| Ok(Float(0.0)), Some(&with_own(shape_own(), own)?))?;
        let scales = scales(o, &own_values)?;
        for b in extra {
            let name = at_str(b, "name")?;
            skeleton.push(b.clone());
            have.insert(name.to_string());
            let rotation = field(&user, "rotation")?.get(name).map_or_else(|| ZERO.value(), Value::clone);
            shown.pose.push(bone_pose(name, rotation, ZERO, ONES, scale_of(&scales, Some(name))));
        }
    }
    let pose = Value::List(shown.pose);
    let world = world_matrices(&Value::List(skeleton), &pose, Some(&shown.object), Some(&shown.centers))?;
    Ok((world, shown.values))
}

/// Object id -> what Daz shows (cm, world space) of the shape figure and its fitted figures (`objects`, as
/// [`shape_figure_package`] gives them) for the shape sliders' own values `own` and the user's pose `user`: each rest
/// shape with its expression morphs at their control's value less `base` (a follower's from its figure's), moved by
/// linear blend skinning with the world matrices of dbb-format's pose ([`shape_daz_world`]). Also the world matrices by
/// bone.
pub fn shape_daz_vertices(objects: &Value, own: Option<&Value>, user: Option<&Value>) -> Result<(Value, ByName<M4>)> {
    let fig = field(objects, "ShapeFigure")?;
    let (world, values) = shape_daz_world(objects, own, user)?;
    let mut controls: HashMap<&str, &str> = HashMap::new();
    for m in at_list(fig, "morphs")? {
        if let Some(id) = field(m, "control")?.as_str().filter(|id| !id.is_empty()) {
            controls.insert(at_str(m, "name")?, id);
        }
    }
    let mut out = Dict::new();
    for (id, o) in dict_of(objects)?.iter() {
        let mut verts = at_list(o, "mesh/vertices")?.iter().map(vec3).collect::<Result<Vec<_>>>()?;
        for m in at_list(o, "morphs")? {
            let own_control = field(m, "control")?.as_str().filter(|id| !id.is_empty());
            let control = match own_control {
                Some(id) => id,
                None => {
                    let name = at_str(m, "name")?;
                    controls.get(name).copied().ok_or_else(|| Error::Key(name.to_string()))?
                }
            };
            let base = m.get("base").map_or(Ok(Float(0.0)), number)?;
            let v = num_at(&values, control)? - base;
            for d in at_list(m, "deltas")? {
                let [i, d @ ..] = unpack_nums::<4>(d)?;
                let vert = verts.get_mut(i.f() as usize).ok_or_else(|| Error::Index("list index out of range".into()))?;
                for (x, d) in vert.iter_mut().zip(d) {
                    *x = *x + v * d;
                }
            }
        }
        let mut posed = vec![[Float(0.0); 3]; verts.len()];
        for (bone, entries) in dict_of(at(o, "skin/weights")?)?.iter() {
            let world = world.at(bone)?;
            for entry in list_of(entries)? {
                let [i, w] = unpack_nums::<2>(entry)?;
                let i = i.f() as usize;
                let v = *verts.get(i).ok_or_else(|| Error::Index("list index out of range".into()))?;
                for (x, q) in posed[i].iter_mut().zip(pose::transform_point(world, v)) {
                    *x = *x + w * q;
                }
            }
        }
        out.insert(id, posed.value());
    }
    Ok((Value::Dict(out), world))
}

/// Vertices, faces and weights of rings
pub struct RingMesh {
    pub vertices: Vec<[Num; 3]>,
    pub faces: Vec<[usize; 4]>,
    pub weights: Dict,
}

/// The tube through `rings`, `scale` times as wide
pub fn ring_mesh(rings: &[Ring], scale: Num) -> RingMesh {
    let (mut vertices, mut weights) = (Vec::new(), Dict::new());
    for (r, ring) in rings.iter().enumerate() {
        let h = ring.half;
        for (k, (x, z)) in [(-h, -h), (h, -h), (h, h), (-h, h)].into_iter().enumerate() {
            vertices.push([x * scale, ring.y, z * scale]);
            for (bone, w) in &ring.bones {
                if !weights.contains(bone) {
                    weights.insert(bone.as_str(), list![]);
                }
                if let Some(Value::List(l)) = weights.get_mut(bone) {
                    l.push(list![4 * r + k, *w]);
                }
            }
        }
    }
    let faces = (0..rings.len().saturating_sub(1))
        .flat_map(|r| (0..4).map(move |k| [4 * r + k, 4 * r + (k + 1) % 4, 4 * r + 4 + (k + 1) % 4, 4 * r + 4 + k]))
        .collect();
    RingMesh { vertices, faces, weights }
}

/// The mesh of a shape figure's part: one face group and material, not subdivided
pub fn shape_mesh(vertices: Value, faces: Value, name: &str) -> Result<Value> {
    mesh(vertices, faces, name, 0, 0)
}

/// An expression morph of a shape figure, in the rest shape at `base`
fn expression(name: &str, label: &str, group: &str, limits: [f64; 2], deltas: Value, control: &str) -> Value {
    morph(name, label, group, "expression", limits, deltas, Some(control))
}

fn with_base(mut morph: Value, base: Num) -> Result<Value> {
    set(&mut morph, "base", base)?;
    Ok(morph)
}

/// The four deltas of each ring that `raise` moves up, `first` the index of its first vertex
fn raised(rings: &[Ring]) -> Value {
    let up = rings.iter().enumerate().filter(|(_, ring)| ring.raise.f() != 0.0);
    up.flat_map(|(r, ring)| (0..4).map(move |k| (4 * r + k, 0.0, ring.raise, 0.0))).collect::<Vec<_>>().value()
}

/// BonePose records with their world matrices
fn with_world(shown: Vec<Value>, world: &ByName<M4>) -> Result<Value> {
    let mut shown = Value::List(shown);
    set_world(&mut shown, world)?;
    Ok(shown)
}

/// The shape figure (plan item 21.1 acceptance 1) as Daz exports it with its shape sliders at the own values `own`
/// ([`shape_own`] when None) and posed `user` ([`shape_user`] when None): a column of rings with bones hip (inherits
/// scale), spine, head, jaw (turned 20 degrees about X) and eye (none of them inherit scale). Tall raises the rings (the
/// expression morph TallShape, in the rest shape at its value: `base`), the centres and ends, and the hip (an offset);
/// HeadSize scales head and jaw (the eye keeps its scale under the head); Size scales the figure; BendFixTall is a
/// corrective gated by Tall; the eye turns EYE_TURN degrees about Y (a constant offset channel) and LookTall reads that
/// turn, in the rest shape at its value there (`base`). The rest shape and the skeleton are at `own` (spec/FORMAT.md
/// "Sliders").
pub fn shape_figure(own: Option<&Value>, user: Option<&Value>) -> Result<Value> {
    let own = with_own(shape_own(), own)?;
    let user = user_of(user);
    let tall = num_at(&own, TALL)?;
    let look = EYE_TURN * LOOK_PER_DEGREE * tall; // LookTall at the rest pose, where the eye shows its turn
    let rings = shape_rings();
    let RingMesh { mut vertices, faces, weights } = ring_mesh(&rings, Float(1.0));
    for (i, v) in vertices.iter_mut().enumerate() {
        v[1] = v[1] + tall * rings[i / 4].raise;
    }
    for (i, dx, dy, dz) in LOOK_DELTAS {
        for (x, d) in vertices[i as usize].iter_mut().zip([dx, dy, dz]) {
            *x = *x + look * d;
        }
    }
    let raise = |[x, y, z]: [f64; 3], per: f64| list![x, y + tall * per, z];
    let (mut skeleton, mut pivots) = (Vec::new(), Vec::new());
    for b in SHAPE_BONES {
        let mut orientation = [1.0, 0.0, 0.0, 0.0];
        if let Some(degrees) = b.turn {
            let a = num::radians(degrees) / 2.0;
            orientation = [num::cos(a)?, num::sin(a)?, 0.0, 0.0];
        }
        skeleton.push(dict! {
            "name" => b.name, "label" => format!("{}{}", b.name[..1].to_uppercase(), &b.name[1..]),
            "parent" => b.parent, "center" => raise(b.center, b.center_per), "end" => raise(b.end, b.end_per),
            "orientation" => orientation, "rotation_order" => b.order, "inherits_scale" => b.inherits_scale,
        });
        if b.center_per != 0.0 {
            pivots.push(dict! { "bone" => b.name, "axis" => "y", "control" => format!("{}:YOrigin", b.name) });
        }
        pivots.push(dict! {
            "bone" => b.name, "axis" => "y", "control" => format!("{}:YEnd", b.name), "point" => "end",
        });
    }
    let ten = [-10.0, 10.0];
    let bend = (0..4).map(|k| (8 + k, 0.0, 0.0, 1.5)).collect::<Vec<_>>().value();
    let mut fig = dict! {
        "id" => "ShapeFigure", "type" => "figure", "name" => "ShapeFigure", "label" => "Shape Figure",
        "parent" => Value::Null, "conform_target" => Value::Null, "graft" => Value::Null,
        "source" => source("ShapeFigure", vertices.len()),
        "world_matrix" => Value::Null,
        "node" => node(),
        "mesh" => shape_mesh(vertices.value(), faces.value(), "Body")?,
        "materials" => [material("Skin", "PBRSkin", [0.8, 0.6, 0.5])],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => weights },
        "pose" => list![],
        "morphs" => [
            with_base(expression("TallShape", "Tall Shape", "/Morphs/Tests", [0.0, 1.0], raised(&rings),
                                 "TallShape:Value"), tall)?,
            expression("BendFixTall", "Bend Fix Tall", TESTS, ten, bend, "BendFixTall:Value"),
            with_base(expression("LookTall", "Look Tall", TESTS, ten, LOOK_DELTAS.value(), "LookTall:Value"), look)?,
        ],
        "controls" => shape_controls(Some(&own))?,
        "driven_channels" => list![],
        "offset_channels" => [offset("hip", "translation", "y", "hip:YTranslate"),
                              offset("eye", "rotation", "y", "eye:YRotate")],
        "scale_channels" => [
            dict! { "bone" => "head", "control" => "head:Scale" }, dict! { "bone" => "jaw", "control" => "jaw:Scale" },
            dict! { "bone" => Value::Null, "control" => "ShapeFigure:Scale" },
        ],
        "driven_pivots" => pivots,
    };
    let shown = shape_daz_pose(&fig, Some(&own), Some(&user))?;
    let bare = Value::List(shown.pose.clone());
    let world = world_matrices(field(&fig, "skeleton")?, &bare, Some(&shown.object), Some(&shown.centers))?;
    set(&mut fig, "world_matrix", matrix_value(&shown.object))?;
    set(&mut fig, "pose", with_world(shown.pose, &world)?)?;
    Ok(fig)
}

/// The records of `records` whose `key` is one of `names`
fn of_bones(records: &[Value], key: &str, names: &[&str]) -> Result<Vec<Value>> {
    let mut out = Vec::new();
    for r in records {
        if names.contains(&at_str(r, key)?) {
            out.push(r.clone());
        }
    }
    Ok(out)
}

/// A sleeve fitted to the shape figure record `fig`: rings 2 and 3 of it, 1.25 times as wide, on the hip, spine and
/// head; it follows TallShape (with the same `base`) and BendFixTall.
pub fn shape_sleeve(fig: &Value) -> Result<Value> {
    let mut rings = shape_rings()[2..4].to_vec();
    for ring in &mut rings {
        ring.half = ring.half * 1.25;
    }
    let RingMesh { mut vertices, faces, weights } = ring_mesh(&rings, Float(1.0));
    let tall = field(find(at_list(fig, "morphs")?, "name", "TallShape")?, "base")?;
    let by = number(tall)?;
    for (i, v) in vertices.iter_mut().enumerate() {
        v[1] = v[1] + by * rings[i / 4].raise;
    }
    let names = ["hip", "spine", "head"];
    Ok(dict! {
        "id" => "ShapeSleeve", "type" => "figure", "name" => "ShapeSleeve", "label" => "Shape Sleeve",
        "parent" => "ShapeFigure", "conform_target" => "ShapeFigure", "graft" => Value::Null,
        "source" => source("ShapeSleeve", vertices.len()),
        "world_matrix" => field(fig, "world_matrix")?,
        "mesh" => shape_mesh(vertices.value(), faces.value(), "Sleeve")?,
        "materials" => [material("Cloth", "Iray Uber", [0.2, 0.5, 0.2])],
        "skeleton" => of_bones(at_list(fig, "skeleton")?, "name", &names)?,
        "skin" => dict! { "method" => "linear", "weights" => weights },
        "pose" => of_bones(at_list(fig, "pose")?, "bone", &names)?,
        "morphs" => [
            dict! {
                "name" => "TallShape", "label" => "Tall Shape", "group" => "/Morphs/Tests", "kind" => "expression",
                "value" => 0.0, "min" => 0.0, "max" => 1.0, "source_url" => Value::Null, "control" => Value::Null,
                "base" => tall, "deltas" => raised(&rings),
            },
            dict! {
                "name" => "BendFixTall", "label" => "Bend Fix Tall", "group" => TESTS, "kind" => "expression",
                "value" => 0.0, "min" => -10.0, "max" => 10.0, "source_url" => Value::Null, "control" => Value::Null,
                "deltas" => [0, 1, 2, 3].map(|k| (k, 0.0, 0.0, 1.5)),
            },
        ],
        "controls" => list![], "driven_channels" => list![], "offset_channels" => list![], "driven_pivots" => list![],
    })
}

/// the mouth's own bone: name, parent, centre, end
pub const MOUTH_TONGUE: (&str, &str, [f64; 3], [f64; 3]) = ("tongue", "jaw", [0.0, 33.0, 3.0], [0.0, 33.0, 5.5]);
/// its general scale: 1 + this * HeadSize, through a control of the mouth's own
pub const TONGUE_SCALE_PER_SIZE: f64 = 0.5;

/// A mouth fitted to the shape figure record `fig`, as Genesis 9 Mouth is: hip, spine, head and jaw follow the figure's;
/// a bone of its own, tongue (under the jaw, not inheriting scale), with a scale channel of its own that reads the
/// figure's HeadSize (copied into its controls, as Daz exports a fitted figure's sliders); a quad on the tongue. Its own
/// bone divides by the jaw's scale in Blender, which only the figure's controls give.
pub fn shape_mouth(fig: &Value, own: Option<&Value>, user: Option<&Value>) -> Result<Value> {
    let (name, parent, c, e) = MOUTH_TONGUE;
    let names = ["hip", "spine", "head", "jaw"];
    let mut skeleton = of_bones(at_list(fig, "skeleton")?, "name", &names)?;
    skeleton.push(dict! {
        "name" => name, "label" => "Tongue", "parent" => parent, "center" => c, "end" => e,
        "orientation" => [1.0, 0.0, 0.0, 0.0], "rotation_order" => "XYZ", "inherits_scale" => false,
    });
    let controls = [
        find(at_list(fig, "controls")?, "id", HEAD_SIZE)?.clone(),
        scale_control("tongue:Scale", HEAD_SIZE, TONGUE_SCALE_PER_SIZE),
    ];
    let corners = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)];
    let vertices = corners.map(|(x, z)| [x, c[1], c[2] + 1.0 + z]);
    let weights = [0, 1, 2, 3].map(|i| (i, 1.0));
    let mut mouth = dict! {
        "id" => "ShapeMouth", "type" => "figure", "name" => "ShapeMouth", "label" => "Shape Mouth",
        "parent" => "ShapeFigure", "conform_target" => "ShapeFigure", "graft" => Value::Null,
        "source" => source("ShapeMouth", vertices.len()),
        "world_matrix" => field(fig, "world_matrix")?,
        "mesh" => shape_mesh(vertices.value(), list![[0, 1, 2, 3]], "Mouth")?,
        "materials" => [material("Tongue", "PBRSkin", [0.7, 0.3, 0.3])],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => dict! { name => weights } },
        "pose" => of_bones(at_list(fig, "pose")?, "bone", &names)?,
        "morphs" => list![], "controls" => controls, "driven_channels" => list![], "offset_channels" => list![],
        "driven_pivots" => list![],
        "scale_channels" => [dict! { "bone" => name, "control" => "tongue:Scale" }],
    };
    let (world, _) = shape_daz_world(&by_id(vec![fig.clone(), mouth.clone()])?, own, user)?;
    let scale = 1.0 + TONGUE_SCALE_PER_SIZE * num_at(&with_own(shape_own(), own)?, HEAD_SIZE)?;
    let user = user_of(user);
    let rotation = field(&user, "rotation")?.get(name).map_or_else(|| ZERO.value(), Value::clone);
    let mut p = bone_pose(name, rotation, ZERO, ONES, scale);
    set(&mut p, "world_matrix", matrix_value(world.at(name)?))?;
    list_mut(&mut mouth, "pose")?.push(p);
    Ok(mouth)
}

/// (manifest, objects) of the shape figure, its sleeve and its mouth as Daz exports them with the shape sliders at
/// `own`.
pub fn shape_figure_package(own: Option<&Value>, user: Option<&Value>) -> Result<Package> {
    let fig = shape_figure(own, user)?;
    let (sleeve, mouth) = (shape_sleeve(&fig)?, shape_mouth(&fig, own, user)?);
    whole_package(&by_id(vec![fig, sleeve, mouth])?)
}

// ------------------------------------------------------------------ the stick person with shape sliders

// plan item 21.2b: Ropeway's Rigify rig rebuilt at a new shape, on generated data
pub const PERSON_ARMS: &str = "StickPerson:Arms";
pub const PERSON_HEIGHT: &str = "StickPerson:Height";
pub const PERSON_SIZE: &str = "StickPerson:Size";

/// their own values when sent
pub fn person_shape_own() -> Value {
    dict! { PERSON_ARMS => 0.3, PERSON_HEIGHT => -0.4, PERSON_SIZE => 0.5 }
}

/// Arms lengthens each upper arm: what hangs from it moves out by this (cm per unit)
pub const PERSON_ARMS_CM: f64 = 6.0;
/// Height raises each torso joint by this times its place above spine1's centre (cm per unit)
pub const PERSON_HEIGHT_CM: f64 = 1.5;
/// and moves the elbow back by this (cm per unit): the forearm's axis then misses the wrist
pub const PERSON_ELBOW_CM: f64 = -0.5;
/// the figure's general scale: 1 + this * Size
pub const PERSON_SCALE_PER_SIZE: f64 = 0.1;
pub const PERSON_TORSO: [&str; 7] = ["spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head"];
/// elbows back and knees forward at every shape (cm): Rigify's limbs find no bend in a straight limb, and one straight
/// but for rounding gives them a pole that a shape's last digits turn anywhere
pub const PERSON_BENDS: [(&str, f64); 2] = [("elbow", -2.0), ("knee", 1.0)];

/// (bone, axis, cm at its centre, cm at its end; of a slider: per unit)
pub type Move = (String, &'static str, f64, f64);

/// The bent elbows and knees of the stick person with shape sliders ([`PERSON_BENDS`]).
pub fn person_bends() -> Vec<Move> {
    let [(_, elbow), (_, knee)] = PERSON_BENDS;
    let bend = |(p, _): (&str, f64)| {
        [("upperarm", 0.0, elbow), ("forearm", elbow, 0.0), ("thigh", 0.0, knee), ("shin", knee, 0.0)]
            .map(|(bone, at_c, at_e)| (format!("{p}{bone}"), "z", at_c, at_e))
    };
    SIDES.into_iter().flat_map(bend).collect()
}

/// What each shape slider moves: Arms moves the forearm and everything below it out along X (each side outward), the
/// upper arm's end with it, and the elbow back along Z; Height raises the torso, neck and head joints one step more
/// each.
pub fn person_shape_moves() -> [(&'static str, Vec<Move>); 2] {
    let (mut arms, mut height) = (Vec::new(), Vec::new());
    for (p, s) in SIDES {
        arms.extend([
            (format!("{p}upperarm"), "x", 0.0, s * PERSON_ARMS_CM),
            (format!("{p}upperarm"), "z", 0.0, PERSON_ELBOW_CM),
            (format!("{p}forearm"), "z", PERSON_ELBOW_CM, 0.0),
        ]);
        let mut out = |name: String| arms.push((name, "x", s * PERSON_ARMS_CM, s * PERSON_ARMS_CM));
        for name in ["forearm", "hand", "thumb1", "thumb2", "thumb3"] {
            out(format!("{p}{name}"));
        }
        for (f, _) in FINGERS {
            for j in ["metacarpal", "1", "2", "3"] {
                out(format!("{p}{f}{j}"));
            }
        }
    }
    for (i, name) in PERSON_TORSO.into_iter().enumerate() {
        height.push((name.to_string(), "y", i as f64 * PERSON_HEIGHT_CM, (i + 1) as f64 * PERSON_HEIGHT_CM));
    }
    [(PERSON_ARMS, arms), (PERSON_HEIGHT, height)]
}

/// The stick person ([`person_figure`], at rest, elbows and knees bent: [`person_bends`]) with shape sliders, as Daz
/// exports it with their own values `own` ([`person_shape_own`] when None): Arms and Height move joint centres and ends
/// ([`person_shape_moves`]) and the strips with them (the expression morphs ArmsShape and HeightShape, in the rest shape
/// at their value: `base`); Size scales the figure. The rest shape and the skeleton are at `own` (spec/FORMAT.md
/// "Sliders").
pub fn person_shape_figure(own: Option<&Value>) -> Result<Value> {
    let own = with_own(person_shape_own(), own)?;
    let mut fig = person_figure(None)?;
    let mut controls = vec![
        shape_slider(PERSON_ARMS, "Arms Length", &own, SHAPE_PROPORTIONS)?,
        shape_slider(PERSON_HEIGHT, "Height", &own, SHAPE_PEOPLE)?,
        shape_slider(PERSON_SIZE, "Size", &own, SHAPE_PROPORTIONS)?,
        scale_control("StickPerson:Scale", PERSON_SIZE, PERSON_SCALE_PER_SIZE),
    ];
    let mut verts = at_list(&fig, "mesh/vertices")?.iter().map(vec3).collect::<Result<Vec<_>>>()?;
    let mut skeleton = at_list(&fig, "skeleton")?.to_vec();
    let mut index = HashMap::new(); // person_figure: 4 vertices a bone, c e e c
    for (i, b) in skeleton.iter().enumerate() {
        index.insert(at_str(b, "name")?.to_string(), i);
    }
    let place = |name: &str, axis: &str| -> Result<(usize, usize)> {
        let bone = *index.get(name).ok_or_else(|| Error::Key(name.to_string()))?;
        Ok((bone, pose::axis_index(&Value::str(axis))?))
    };
    for (name, axis, at_c, at_e) in person_bends() {
        let (b, a) = place(&name, axis)?;
        for (k, cm) in [at_c, at_e, at_e, at_c].into_iter().enumerate() {
            verts[4 * b + k][a] = verts[4 * b + k][a] + cm;
        }
        add_to(&mut skeleton[b], "center", a, Float(at_c))?;
        add_to(&mut skeleton[b], "end", a, Float(at_e))?;
    }
    let (mut morphs, mut pivots) = (Vec::new(), Vec::new());
    for ((slider, moves), label) in person_shape_moves().into_iter().zip(["Arms", "Height"]) {
        let value = num_at(&own, slider)?;
        let mut moved: BTreeMap<usize, [f64; 3]> = BTreeMap::new(); // vertex -> its delta per unit
        for (name, axis, at_c, at_e) in &moves {
            let (b, a) = place(name, axis)?;
            for (k, per) in [*at_c, *at_e, *at_e, *at_c].into_iter().enumerate() {
                if per != 0.0 {
                    let i = 4 * b + k;
                    moved.entry(i).or_default()[a] += per;
                    verts[i][a] = verts[i][a] + value * per;
                }
            }
            for (point, per, word, tag) in [("center", *at_c, "Center", "Origin"), ("end", *at_e, "End", "End")] {
                if per == 0.0 {
                    continue;
                }
                let upper = axis.to_uppercase();
                let id = format!("{name}:{upper}{tag}");
                let at = num_in(&skeleton[b], point, a)?;
                controls.push(ctl(id.as_str(), format!("{word} Point {upper}"), at, -1000.0, 1000.0, false,
                                  [add(slider, per, 0.0)], format!("/Joint Editor/{word} Point"), false));
                let mut pivot = dict! { "bone" => name.as_str(), "axis" => *axis, "control" => id };
                if point == "end" {
                    set(&mut pivot, "point", "end")?;
                }
                pivots.push(pivot);
            }
        }
        for (name, axis, at_c, at_e) in &moves {
            let (b, a) = place(name, axis)?;
            add_to(&mut skeleton[b], "center", a, value * *at_c)?;
            add_to(&mut skeleton[b], "end", a, value * *at_e)?;
        }
        let deltas = moved.iter().map(|(&i, &[x, y, z])| (i, x, y, z)).collect::<Vec<_>>().value();
        let (name, shown, control) = (format!("{label}Shape"), format!("{label} Shape"), format!("{label}Shape:Value"));
        let m = expression(&name, &shown, "/Morphs/Tests", [0.0, 1.0], deltas, &control);
        morphs.push(with_base(m, value)?);
        controls.push(ctl(control, shown, 0.0, 0.0, 1.0, false, [add(slider, 1.0, 0.0)], "/Morphs/Tests", false));
    }
    let skeleton = Value::List(skeleton);
    let object = scaling(1.0 + PERSON_SCALE_PER_SIZE * num_at(&own, PERSON_SIZE)?);
    let mut shown = posed(&skeleton, None)?;
    let world = world_matrices(&skeleton, &shown, Some(&object), None)?;
    set_world(&mut shown, &world)?;
    let faces = at(&fig, "mesh/faces")?.clone();
    for (key, v) in [
        ("skeleton", skeleton), ("mesh", mesh(verts.value(), faces, "Body", 1, 2)?),
        ("world_matrix", matrix_value(&object)), ("morphs", morphs.value()), ("controls", controls.value()),
        ("driven_pivots", pivots.value()),
        ("scale_channels", list![dict! { "bone" => Value::Null, "control" => "StickPerson:Scale" }]),
        ("pose", shown),
    ] {
        set(&mut fig, key, v)?;
    }
    Ok(fig)
}

/// (manifest, objects) of the stick person with shape sliders ([`person_shape_figure`]) at `own`, at rest.
pub fn person_shape_package(own: Option<&Value>) -> Result<Package> {
    package_of(vec![person_shape_figure(own)?])
}
