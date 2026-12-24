// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The cube figure: a box "figure" (bones `lower`, `upper` and a driven `tip`) and what goes on it: a prop, a cap
//! graft, a shirt, a paint shell, hair, an HD shape, sliders, limits.

use crate::records::*;
use crate::updates::add_cube_animation;
use crate::{dict, list};
use dbb_format::num::{self, Int, Num, PI};
use dbb_format::pose::{self, ByName, M4};
use dbb_format::record::{field, matrix_value, num_value, unpack_nums, vec3};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, hd, join_path, strands, subd};

pub const BEND_KEYS: [[f64; 2]; 3] = [[0.0, 0.0], [45.0, 0.6], [90.0, 1.0]];
pub const TIP_SCALAR: f64 = -0.5;

// sliders of the cube figure (spec/FORMAT.md "Sliders"): their own values as exported
pub const SMILE: f64 = 0.5;
pub const HAPPY: f64 = 0.25;
/// Smile = clamp(own + 0.8 * Happy, -1, 1), a preset driving a face control
pub const SMILE_FROM_HAPPY: f64 = 0.8;
pub const SQUINT_KEYS: [[f64; 2]; 3] = [[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]];
/// upper's Z rotation offset, degrees per Smile
pub const UPPER_Z_PER_SMILE: f64 = 20.0;
/// tip's Y translation offset, cm per Happy
pub const TIP_Y_PER_HAPPY: f64 = 1.5;
/// upper's centre: y = 10 + 2 * Smile, x = 1 * Happy (cm)
pub const UPPER_CENTER_PER_SMILE: f64 = 2.0;

/// Controls of the cube figure: corrective BendFix = Bend * Master, Bend a tcb spline of upper's X rotation, Master a
/// constant; tip's X rotation = -0.5 * upper's X rotation (like a twist bone).
///
/// With `sliders` also the sliders Smile and Happy (Smile reads Happy): expression morphs Grin (= Smile) and Squint (a
/// spline of Smile), an offset on upper's Z rotation (20 * Smile) and on tip's Y translation (1.5 * Happy), and
/// upper's centre moved by both (spec/FORMAT.md "Sliders"). `own`: the sliders' own values (id -> value; SMILE and
/// HAPPY when None).
pub fn cube_controls(sliders: bool, own: Option<&Value>) -> Value {
    let own_value = |id: &str, default: f64| own.and_then(|o| o.get(id)).map_or(Value::Float(default), Value::clone);
    let upper_x = || bone_source("upper", "x");
    let times = |id: &str, scalar: f64| add(id, scalar, 0.0);
    let rotation = "/General/Transforms/Rotation";
    let mut out = vec![
        ctl("CubeFigure:Master", "Correctives", 1.0, 0.0, 1.0, false, list![], TESTS, false),
        ctl("CubeFigure:Bend", "Bend", 0.0, 0.0, 1.0, true, [spline(upper_x(), &BEND_KEYS, "tcb")], TESTS, false),
        ctl("BendFix:Value", "Bend Fix", 0.0, 0.0, 1.0, true, list![
            times("CubeFigure:Bend", 1.0),
            dict! {
                "op" => "multiply", "source" => dict! { "control" => "CubeFigure:Master" }, "scalar" => 1.0,
                "addend" => 0.0,
            },
        ], TESTS, false),
        ctl("tip:XRotate", "Tip Twist", 0.0, -180.0, 180.0, true, list![
            dict! { "op" => "add", "source" => upper_x(), "scalar" => TIP_SCALAR, "addend" => 0.0 },
        ], rotation, false),
    ];
    if sliders {
        let (face, center) = (format!("{TESTS}/Face"), "/Joint Editor/Center Point");
        let smile = || dict! { "control" => "CubeFigure:Smile" };
        out.extend([
            ctl("CubeFigure:Happy", "Happy", own_value("CubeFigure:Happy", HAPPY), 0.0, 1.0, true, list![],
                format!("{TESTS}/Expressions"), true),
            ctl("CubeFigure:Smile", "Smile", own_value("CubeFigure:Smile", SMILE), -1.0, 1.0, true,
                [times("CubeFigure:Happy", SMILE_FROM_HAPPY)], face.as_str(), true),
            ctl("Grin:Value", "Grin", 0.0, 0.0, 1.0, true, [times("CubeFigure:Smile", 1.0)], face.as_str(), false),
            ctl("Squint:Value", "Squint", 0.0, 0.0, 1.0, true, [spline(smile(), &SQUINT_KEYS, "tcb")], face, false),
            ctl("upper:ZRotate", "Upper Bend", 0.0, -180.0, 180.0, false,
                [times("CubeFigure:Smile", UPPER_Z_PER_SMILE)], rotation, false),
            ctl("tip:YTranslate", "Tip Y", 0.0, -100.0, 100.0, false, [times("CubeFigure:Happy", TIP_Y_PER_HAPPY)],
                "/General/Transforms/Translation", false),
            ctl("upper:YOrigin", "Center Point Y", 10.0, -1000.0, 1000.0, false,
                [times("CubeFigure:Smile", UPPER_CENTER_PER_SMILE)], center, false),
            ctl("upper:XOrigin", "Center Point X", 0.0, -1000.0, 1000.0, false, [times("CubeFigure:Happy", 1.0)],
                center, false),
        ]);
    }
    Value::List(out)
}

/// the cube figure's pose: upper bent about X
pub const UPPER_X: f64 = 30.0;

/// Control id -> value of the cube figure's controls (with sliders) for upper's X rotation `upper_x` and the sliders'
/// own values `own` (id -> value; the exported values when None).
pub fn cube_slider_values(own: Option<&Value>, upper_x: Num) -> Result<Value> {
    // upper's X rotation is the only bone source
    evaluate(list_of(&cube_controls(true, None))?, &|_| Ok(upper_x), own)
}

/// The rotation channel a bone source reads, as the poses `shown` have it (0 for any other channel)
fn shown_rotation(shown: &[Value], src: &Value) -> Result<Num> {
    if at_str(src, "channel")? != "rotation" {
        return Ok(Num::Float(0.0));
    }
    num_in(find(shown, "bone", at_str(src, "bone")?)?, "rotation", axis_of(src)?)
}

/// (BonePose dicts, control values): what Daz shows once a pose preset set the own values `own_pose` and the sliders'
/// own values `slider_own` (id -> value; their `value` when None) on the figure record `fig` (plan items 17.2 and
/// 17.3, spec/FORMAT.md "Controls"): each channel its formulas drive clamp((own + what the formula adds) * its
/// multiply inputs), an offset channel's control `value` among what it adds and a driven channel clamped to its
/// control's limits, the inputs read from what Daz shows; other channels their own values; then each rotation channel
/// clamped to its bone's `rotation_limits` (not with `limits` false: Daz's limits off).
pub fn daz_preset_pose(fig: &Value, own_pose: &Value, slider_own: Option<&Value>, limits: bool) -> Result<(Value, Value)> {
    let controls = at_list(fig, "controls")?;
    let mut formulas = Formulas::new(controls)?;
    let mine = list_of(own_pose)?;
    let mut shown = mine.to_vec();
    // (what the control drives, whether it is a driven channel): an offset channel of the same place wins
    let entry = |bone: &str, channel: &str, axis: &str| -> Result<Option<(&Value, bool)>> {
        for (key, driven) in [("offset_channels", false), ("driven_channels", true)] {
            for d in at_list(fig, key)?.iter().rev() {
                if (at_str(d, "bone")?, at_str(d, "channel")?, at_str(d, "axis")?) == (bone, channel, axis) {
                    return Ok(Some((d, driven)));
                }
            }
        }
        Ok(None)
    };
    let clamp = |v: Num, lo: Num, hi: Num| num::min(num::max(v, lo), hi);
    for _ in 0..4 {
        // a channel's formula may read a channel another formula drives
        let values = formulas.evaluate(&|src| shown_rotation(&shown, src), slider_own, None)?;
        for i in 0..shown.len() {
            let bone = at_str(&mine[i], "bone")?;
            for channel in ["rotation", "translation"] {
                for (k, axis) in ["x", "y", "z"].into_iter().enumerate() {
                    let mut v = num_in(&mine[i], channel, k)?;
                    if let Some((d, driven)) = entry(bone, channel, axis)? {
                        let c = find(controls, "id", at_str(d, "control")?)?;
                        let mut add = if driven { Num::Float(0.0) } else { num_at(c, "value")? };
                        let mut factor = Num::Float(1.0);
                        for inp in at_list(c, "inputs")? {
                            let src = field(inp, "source")?;
                            let x = match src.get("control") {
                                Some(id) => num_at(&values, str_of(id)?)?,
                                None => shown_rotation(&shown, src)?,
                            };
                            let x = formulas.input_value(inp, x)?;
                            if at_str(inp, "op")? == "multiply" {
                                factor = factor * x;
                            } else {
                                add = add + x;
                            }
                        }
                        v = (v + add) * factor;
                        if driven && field(c, "clamped")?.truthy() {
                            v = clamp(v, num_at(c, "min")?, num_at(c, "max")?);
                        }
                    }
                    if limits && channel == "rotation" {
                        let b = find(at_list(fig, "skeleton")?, "name", bone).ok();
                        let lim = b.and_then(|b| b.get("rotation_limits")).and_then(|l| l.get(axis));
                        if let Some(lim) = lim.filter(|l| l.truthy()) {
                            let [lo, hi] = unpack_nums::<2>(lim)?;
                            v = clamp(v, lo, hi);
                        }
                    }
                    list_mut(&mut shown[i], channel)?[k] = num_value(v);
                }
            }
        }
    }
    let values = formulas.evaluate(&|src| shown_rotation(&shown, src), slider_own, None)?;
    Ok((Value::List(shown), values))
}

/// the cube figure's limits (plan item 17.3; [`add_rotation_limits`]): its pose lies inside them
pub fn cube_limits() -> Value {
    dict! {
        "lower" => dict! { "y" => [-95.0, 50.0] },
        "upper" => dict! { "x" => [-40.0, 50.0], "z" => [-15.0, 15.0] },
    }
}

/// Gives the cube figure record `fig` Daz limits on rotation channels (`limits`: bone -> axis -> [min, max];
/// [`cube_limits`] when None), its pose inside them.
pub fn add_rotation_limits(fig: &mut Value, limits: Option<&Value>) -> Result<()> {
    let default = cube_limits();
    let limits = limits.unwrap_or(&default);
    let shown = at_list(fig, "pose")?.to_vec();
    for b in list_mut(fig, "skeleton")? {
        let name = at_str(b, "name")?.to_string();
        let Some(lim) = limits.get(&name).filter(|l| l.truthy()) else { continue };
        for (axis, bounds) in dict_of(lim)?.iter() {
            let [lo, hi] = unpack_nums::<2>(bounds)?;
            let v = num_in(find(&shown, "bone", &name)?, "rotation", pose::axis_index(&Value::str(axis))?)?;
            if !(lo <= v && v <= hi) {
                return Err(Error::Value(format!(
                    "{name} {axis} {} outside {}..{}", v.py_str(), lo.py_str(), hi.py_str()
                )));
            }
        }
        set(b, "rotation_limits", lim)?;
    }
    Ok(())
}

/// degrees: lower's constant formula with `constant` (as Genesis 9's eyes turn -3 and +3 about Y)
pub const CONSTANT_Y: f64 = 3.0;

/// Gives the cube figure record `fig` a formula on lower's Y rotation that adds `degrees` in every pose (Genesis 9's
/// eyes): an offset channel with a constant control (spec/FORMAT.md "Sliders", plan item 17.2); the pose shows it.
pub fn add_constant_offset(fig: &mut Value, degrees: Num) -> Result<()> {
    list_mut(fig, "controls")?.push(ctl("lower:YRotate", "Lower Twist", degrees, -180.0, 180.0, false, list![],
        "/General/Transforms/Rotation", false));
    list_mut(fig, "offset_channels")?.push(offset("lower", "rotation", "y", "lower:YRotate"));
    add_to(find_mut(list_mut(fig, "pose")?, "bone", "lower")?, "rotation", 1, degrees)?;
    let shown = at_list(fig, "pose")?;
    let read = |s: &Value| num_in(find(shown, "bone", at_str(s, "bone")?)?, "rotation", axis_of(s)?);
    let values = evaluate(at_list(fig, "controls")?, &read, None)?;
    let skeleton = field(fig, "skeleton")?;
    let centers = current_centers(skeleton, field(fig, "driven_pivots")?, &values, "center")?;
    let world = world_matrices(skeleton, field(fig, "pose")?, None, Some(&centers))?;
    set_world(at_mut(fig, "pose")?, &world)
}

/// A DrivenChannel record
pub(crate) fn offset(bone: &str, channel: &str, axis: &str, control: &str) -> Value {
    dict! { "bone" => bone, "channel" => channel, "axis" => axis, "control" => control }
}

/// the cube figure node's (Object.node): not XYZ, so a wrong order shows
pub const NODE_ROTATION_ORDER: &str = "YZX";

/// Bones of the cube figure: [name, label, parent], centre and end height, rotation order, inherits scale
type CubeBone = (&'static str, &'static str, Option<&'static str>, f64, f64, &'static str, bool);
const CUBE_BONES: [CubeBone; 3] = [
    ("lower", "Lower", None, 0.0, 10.0, "YZX", true),
    ("upper", "Upper", Some("lower"), 10.0, 20.0, "XYZ", false),
    ("tip", "Tip", Some("upper"), 20.0, 22.0, "XYZ", true),
];

/// A box 'figure' 20 cm tall with bones `lower` and `upper` and a bone `tip` at the top that a control turns; `upper`
/// is bent 30 degrees about X. With `sliders`, the sliders of [`cube_controls`] at their exported values (or their own
/// values `own`, id -> value): expression morphs Grin and Squint, offsets on upper and tip, upper's centre moved.
pub fn cube_figure(sliders: bool, own: Option<&Value>) -> Result<Value> {
    let (corners, _) = cuboid(Num::Float(10.0), Num::Float(20.0), Num::Float(0.0));
    // split at the middle so the two bones have their own vertices
    let corners = list_of(&corners)?;
    let mut vertices = corners[..4].to_vec();
    for v in &corners[..4] {
        let [x, _, z] = vec3(v)?;
        vertices.push(list![x, 10.0, z]);
    }
    vertices.extend_from_slice(&corners[4..]);
    let faces = [
        [0, 3, 2, 1], [8, 9, 10, 11],
        [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7],
        [4, 5, 9, 8], [5, 6, 10, 9], [6, 7, 11, 10], [7, 4, 8, 11],
    ]
    .value();
    let (lower, middle, upper) = ([0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11]);
    let weighted = |a: [i32; 4], wa: f64, b: [i32; 4], wb: f64| -> Value {
        a.map(|v| (v, wa)).into_iter().chain(b.map(|v| (v, wb))).collect::<Vec<_>>().value()
    };
    let weights = dict! { "lower" => weighted(lower, 1.0, middle, 0.5), "upper" => weighted(middle, 0.5, upper, 1.0) };
    let identity_q = [1.0, 0.0, 0.0, 0.0];
    let skeleton = CUBE_BONES
        .map(|(name, label, parent, center, end, order, inherits)| dict! {
            "name" => name, "label" => label, "parent" => parent, "center" => [0.0, center, 0.0],
            "end" => [0.0, end, 0.0], "orientation" => identity_q, "rotation_order" => order,
            "inherits_scale" => inherits,
        })
        .value();
    let offsets = list![offset("upper", "rotation", "z", "upper:ZRotate"), offset("tip", "translation", "y", "tip:YTranslate")];
    let pivots = list![
        dict! { "bone" => "upper", "axis" => "y", "control" => "upper:YOrigin" },
        dict! { "bone" => "upper", "axis" => "x", "control" => "upper:XOrigin" },
    ];
    let (mut upper_z, mut tip_y, mut centers) = (Value::Float(0.0), Value::Float(0.0), None);
    if sliders {
        // what Daz shows: the user's own parts (0 here) plus the sliders' parts
        let values = cube_slider_values(own, Num::Float(UPPER_X))?;
        upper_z = field(&values, "upper:ZRotate")?.clone();
        tip_y = field(&values, "tip:YTranslate")?.clone();
        centers = Some(current_centers(&skeleton, &pivots, &values, "center")?);
    }
    let zero = || [0.0, 0.0, 0.0].value();
    let mut channels = [
        ("lower", zero(), zero()),
        ("upper", list![UPPER_X, 0.0, upper_z], zero()),
        ("tip", list![TIP_SCALAR * UPPER_X, 0.0, 0.0], list![0.0, tip_y, 0.0]),
    ]
    .map(|(bone, rotation, translation)| bone_pose(bone, rotation, translation, [1.0, 1.0, 1.0], 1.0))
    .value();
    let world = world_matrices(&skeleton, &channels, None, centers.as_ref())?;
    set_world(&mut channels, &world)?;
    let zero_to_one = [0.0, 1.0];
    let mut morphs = vec![
        stretch(&[8, 9, 10, 11]),
        morph("BendFix", "Bend Fix", TESTS, "corrective", zero_to_one, middle.map(|v| (v, 0.0, 0.0, 1.0)),
              Some("BendFix:Value")),
    ];
    if sliders {
        let face = format!("{TESTS}/Face");
        morphs.push(morph("Grin", "Grin", &face, "expression", zero_to_one,
                          [(8, -1.0, 0.0, 0.0), (9, 1.0, 0.0, 0.0)], Some("Grin:Value")));
        morphs.push(morph("Squint", "Squint", &face, "expression", zero_to_one,
                          [(10, 0.0, -2.0, 0.0), (11, 0.0, -2.0, 0.0)], Some("Squint:Value")));
    }
    let count = vertices.len();
    let uv_sets = list![uv_set("Default", &faces)?];
    let groups = [0, 1, 0, 0, 0, 0, 1, 1, 1, 1];
    let plain = |v: Value| dict! { "value" => v, "image" => Value::Null };
    Ok(dict! {
        "id" => "CubeFigure",
        "type" => "figure",
        "name" => "CubeFigure",
        "label" => "Cube Figure",
        "parent" => Value::Null,
        "conform_target" => Value::Null,
        "graft" => Value::Null,
        "source" => source("CubeFigure", count),
        "world_matrix" => identity(),
        "node" => dict! {
            "center" => [0.0, 0.0, 0.0], "orientation" => identity_q, "rotation_order" => NODE_ROTATION_ORDER,
        },
        "mesh" => dict! {
            "vertex_count" => count,
            "vertices" => vertices,
            "faces" => faces,
            "face_groups" => ["Lower", "Upper"],
            "face_group_indices" => groups,
            "face_materials" => groups,
            "uv_sets" => uv_sets,
            "active_uv_set" => "Default",
            "subd_viewport_level" => 1,
            "subd_render_level" => 2,
        },
        "materials" => [
            dict! {
                "name" => "Skin",
                "shader" => "PBRSkin",
                "properties" => dict! {
                    "Base Color" => plain([0.8, 0.6, 0.5].value()),
                    "Specular Lobe 1 Roughness" => plain(0.45.value()),
                    "Cutout Opacity" => plain(1.0.value()),
                },
            },
            dict! {
                "name" => "Cap",
                "shader" => "Iray Uber",
                "properties" => dict! {
                    "Base Color" => dict! { "value" => [0.2, 0.3, 0.9], "image" => "C:/Textures/cap_base.png" },
                    "Metallic Weight" => plain(0.0.value()),
                    "Thin Walled" => plain(false.value()),
                },
            },
        ],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => weights },
        "pose" => channels,
        "morphs" => morphs,
        "controls" => cube_controls(sliders, own),
        "driven_channels" => [offset("tip", "rotation", "x", "tip:XRotate")],
        "offset_channels" => if sliders { offsets } else { list![] },
        "driven_pivots" => if sliders { pivots } else { list![] },
    })
}

/// A BonePose record without its world matrix
pub(crate) fn bone_pose(
    bone: &str,
    rotation: impl IntoValue,
    translation: impl IntoValue,
    scale: impl IntoValue,
    general_scale: impl IntoValue,
) -> Value {
    dict! {
        "bone" => bone, "rotation" => rotation, "translation" => translation, "scale" => scale,
        "general_scale" => general_scale,
    }
}

/// The shape morph Stretch at 0.5: `vertices` 5 cm up
fn stretch(vertices: &[i32]) -> Value {
    dict! {
        "name" => "Stretch", "label" => "Stretch", "group" => "/Morphs/Tests", "kind" => "shape",
        "value" => 0.5, "min" => 0.0, "max" => 1.0, "source_url" => Value::Null,
        "deltas" => vertices.iter().map(|&v| (v, 0.0, 5.0, 0.0)).collect::<Vec<_>>(), "control" => Value::Null,
    }
}

pub fn box_prop() -> Value {
    let (vertices, faces) = cuboid(Num::Float(4.0), Num::Float(4.0), Num::Float(20.0));
    dict! {
        "id" => "Hat",
        "type" => "prop",
        "name" => "Hat",
        "label" => "Hat",
        "parent" => "CubeFigure",
        "conform_target" => Value::Null,
        "source" => dict! { "asset_url" => Value::Null, "geometry_url" => Value::Null, "vertex_count" => 8 },
        "world_matrix" => identity(),
        "mesh" => dict! {
            "vertex_count" => 8,
            "vertices" => vertices,
            "faces" => faces,
            "face_groups" => ["Hat"],
            "face_group_indices" => [0; 6],
            "face_materials" => [0; 6],
            "uv_sets" => list![],
            "active_uv_set" => Value::Null,
            "subd_viewport_level" => 0,
            "subd_render_level" => 0,
        },
        "materials" => [dict! { "name" => "Felt", "shader" => "Iray Uber", "properties" => dict! {} }],
        "morphs" => list![],
    }
}

/// the graft's own corners sit this far above the cube's top: Daz draws the cube's vertices
pub const GRAFT_GAP_CM: f64 = 0.01;
/// CapFix: linear in upper's X rotation
pub const CAP_FIX_KEYS: [[f64; 2]; 2] = [[0.0, 0.0], [90.0, 1.0]];

/// A pyramid cap grafted onto the cube's top: its 4 corners pair with the cube's top vertices (8-11), the cube's top
/// face (1) is hidden, and its apex is its own. Weighted to `upper`; follows the cube's Stretch and BendFix, and has a
/// corrective of its own, CapFix, driven by its `upper` bone (like G9 Base Shorts' own correctives).
pub fn cube_cap_graft(sliders: bool) -> Result<Value> {
    let fig = cube_figure(sliders, None)?;
    let mut vertices = Vec::new();
    for v in &at_list(&fig, "mesh/vertices")?[8..12] {
        let [x, y, z] = vec3(v)?;
        vertices.push(list![x, y + GRAFT_GAP_CM, z]);
    }
    vertices.push(list![0.0, 24.0, 0.0]);
    let faces = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]];
    let one = [0.0, 1.0];
    Ok(dict! {
        "id" => "CubeCap",
        "type" => "figure",
        "name" => "CubeCap",
        "label" => "Cube Cap",
        "parent" => "CubeFigure",
        "conform_target" => "CubeFigure",
        "graft" => dict! { "vertex_pairs" => [[0, 8], [1, 9], [2, 10], [3, 11]], "hidden_faces" => [1] },
        "source" => source("CubeCap", 5),
        "world_matrix" => identity(),
        "mesh" => dict! {
            "vertex_count" => 5,
            "vertices" => vertices,
            "faces" => faces,
            "face_groups" => ["Cap"],
            "face_group_indices" => [0; 4],
            "face_materials" => [0; 4],
            "uv_sets" => [dict! {
                "name" => "Cap UV",
                "coords" => [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.5, 0.5]],
                "face_indices" => faces,
            }],
            "active_uv_set" => "Cap UV",
            "subd_viewport_level" => 1,
            "subd_render_level" => 2,
        },
        "materials" => [material("Point", "Iray Uber", [0.9, 0.1, 0.1])],
        "skeleton" => field(&fig, "skeleton")?,
        "skin" => dict! {
            "method" => "linear", "weights" => dict! { "upper" => [0, 1, 2, 3, 4].map(|v| (v, 1.0)) },
        },
        "pose" => field(&fig, "pose")?,
        "morphs" => [
            stretch(&[0, 1, 2, 3, 4]),
            morph("BendFix", "Bend Fix", TESTS, "corrective", one, [(4, 0.0, 0.0, 1.0)], None),
            morph("CapFix", "Cap Fix", TESTS, "corrective", one, [(4, 2.0, 0.0, 0.0)], Some("CapFix:Value")),
        ],
        "controls" => [ctl("CapFix:Value", "Cap Fix", 0.0, 0.0, 1.0, true,
            [spline(bone_source("upper", "x"), &CAP_FIX_KEYS, "linear")], TESTS, false)],
        "driven_channels" => list![],
        "offset_channels" => list![],
        "driven_pivots" => list![],
    })
}

/// the shirt's own centre of `upper` (the cube's is at 10): Daz moves it by the difference
pub const SHIRT_UPPER_Y: f64 = 10.25;
/// the flap bone's own X rotation in the shirt's pose
pub const FLAP_X: f64 = 20.0;
/// ShirtFix: linear in `tip`'s X rotation, a bone the shirt does not have
pub const SHIRT_FIX_KEYS: [[f64; 2]; 2] = [[-90.0, 1.0], [0.0, 0.0]];

/// A shirt fitted to the cube (plan item 12.4), not a graft: a box 11 cm wide around it, weighted like it, with its own
/// `upper` centre 0.25 cm higher than the cube's and a bone of its own, `flap` (turned 20 degrees about X in the pose),
/// carrying a flap in front. Follows the cube's Stretch and BendFix (and with `grin` its expression morph Grin); its own
/// corrective ShirtFix reads `tip`, a bone of the cube only. Its bones' pose matrices are Daz's for a follower of the
/// cube figure record `fig` (the default cube figure): the cube bone's moved by the difference of the centres, `flap`
/// turned about its own centre below the shirt's `upper`.
pub fn cube_shirt(fig: Option<&Value>, grin: bool) -> Result<Value> {
    let default;
    let fig = match fig.filter(|f| f.truthy()) {
        Some(f) => f,
        None => {
            default = cube_figure(false, None)?;
            &default
        }
    };
    let mut vertices = Vec::new();
    for v in at_list(fig, "mesh/vertices")? {
        let [x, y, z] = vec3(v)?;
        vertices.push(list![x * 1.1, y, z * 1.1]);
    }
    vertices.extend([[-2.0, 14.0, 6.0], [2.0, 14.0, 6.0], [2.0, 18.0, 6.0], [-2.0, 18.0, 6.0]].map(IntoValue::value));
    let mut faces = at_list(fig, "mesh/faces")?.to_vec();
    faces.push(list![12, 13, 14, 15]);
    let mut weights = dict_of(at(fig, "skin/weights")?)?.clone();
    weights.insert("flap", [(12, 1.0), (13, 1.0)].value());
    match weights.get_mut("upper") {
        Some(Value::List(l)) => l.extend([(14, 1.0), (15, 1.0)].map(IntoValue::value)),
        _ => return Err(Error::Key("upper".into())),
    }
    let mut skeleton = Vec::new();
    for b in at_list(fig, "skeleton")? {
        if at_str(b, "name")? != "tip" {
            skeleton.push(b.clone());
        }
    }
    set(find_mut(&mut skeleton, "name", "upper")?, "center", [0.0, SHIRT_UPPER_Y, 0.0])?;
    skeleton.push(dict! {
        "name" => "flap", "label" => "Flap", "parent" => "upper", "center" => [0.0, 15.0, 6.0],
        "end" => [0.0, 12.0, 6.0], "orientation" => [1.0, 0.0, 0.0, 0.0], "rotation_order" => "XYZ",
        "inherits_scale" => true,
    });
    let (mut channels, mut world) = (Vec::new(), ByName::<M4>::default());
    for b in &skeleton {
        let name = at_str(b, "name")?;
        let (mut ch, m) = match find(at_list(fig, "pose")?, "bone", name) {
            Ok(c) => {
                let mut ch = c.clone();
                pop(&mut ch, "world_matrix");
                let cube = vec3(field(find(at_list(fig, "skeleton")?, "name", name)?, "center")?)?;
                let mine = vec3(field(b, "center")?)?;
                let d = std::array::from_fn(|k| cube[k] - mine[k]);
                (ch, pose::mat_mul(&m4(field(c, "world_matrix")?)?, &translate(d)))
            }
            Err(_) => {
                let ch = bone_pose(name, [FLAP_X, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], 1.0);
                let mut root = b.clone();
                set(&mut root, "parent", Value::Null)?;
                let local = world_matrices(&list![root], &list![&ch], None, None)?; // turned about its own centre
                (ch, pose::mat_mul(world.at(at_str(b, "parent")?)?, local.at(name)?))
            }
        };
        set(&mut ch, "world_matrix", matrix_value(&m))?;
        world.insert(name, m);
        channels.push(ch);
    }
    let one = [0.0, 1.0];
    let mut morphs = vec![
        stretch(&[8, 9, 10, 11]),
        morph("BendFix", "Bend Fix", TESTS, "corrective", one, [4, 5, 6, 7].map(|v| (v, 0.0, 0.0, 1.0)), None),
        morph("ShirtFix", "Shirt Fix", TESTS, "corrective", one, [(12, 0.0, 0.0, 2.0), (13, 0.0, 0.0, 2.0)],
              Some("ShirtFix:Value")),
    ];
    if grin {
        // float32 values, as array files store them (spec/FORMAT.md "Array files"), so they read back equal
        let deltas = [(8, -1.125, 0.0, 0.0), (9, 1.125, 0.0, 0.0)];
        morphs.push(morph("Grin", "Grin", &format!("{TESTS}/Face"), "expression", one, deltas, None));
    }
    Ok(dict! {
        "id" => "CubeShirt",
        "type" => "figure",
        "name" => "CubeShirt",
        "label" => "Cube Shirt",
        "parent" => "CubeFigure",
        "conform_target" => "CubeFigure",
        "graft" => Value::Null,
        "source" => source("CubeShirt", vertices.len()),
        "world_matrix" => identity(),
        "mesh" => mesh(Value::List(vertices), Value::List(faces), "Shirt", 1, 2)?,
        "materials" => [material("Cloth", "Iray Uber", [0.2, 0.5, 0.2])],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => weights },
        "pose" => channels,
        "morphs" => morphs,
        "controls" => [ctl("ShirtFix:Value", "Shirt Fix", 0.0, 0.0, 1.0, true,
            [spline(bone_source("tip", "x"), &SHIRT_FIX_KEYS, "linear")], TESTS, false)],
        "driven_channels" => list![],
        "offset_channels" => list![],
        "driven_pivots" => list![],
    })
}

/// Object.fitted_to naming the figure record `fig` (plan item 12.4): every bone centre and the rest-shape vertices
/// `samples` (indices; all by default).
pub fn fitted_to_of(fig: &Value, samples: Option<&[i64]>) -> Result<Value> {
    let verts = at_list(fig, "mesh/vertices")?;
    let mut idx: Vec<i64> = samples.map_or_else(|| (0..verts.len() as i64).collect(), <[i64]>::to_vec);
    idx.sort_unstable();
    let mut centers = Dict::new();
    for b in at_list(fig, "skeleton")? {
        centers.insert(at_str(b, "name")?, field(b, "center")?.clone());
    }
    let sample = |&i: &i64| -> Result<Value> {
        let mut row = vec![Value::Int(i)];
        row.extend(dbb_format::record::items(&dbb_format::record::index(verts, i)?)?);
        Ok(Value::List(row))
    };
    Ok(dict! {
        "name" => field(fig, "name")?, "label" => field(fig, "label")?, "asset_url" => at(fig, "source/asset_url")?,
        "vertex_count" => at(fig, "source/vertex_count")?, "centers" => centers,
        "samples" => idx.iter().map(sample).collect::<Result<Vec<_>>>()?,
    })
}

/// `fig` as a package of its own: no parent, fitted to `target`, which the package does not carry
pub(crate) fn alone(mut fig: Value, target: &Value) -> Result<Package> {
    set(&mut fig, "parent", Value::Null)?;
    set(&mut fig, "conform_target", Value::Null)?;
    set(&mut fig, "fitted_to", fitted_to_of(target, None)?)?;
    package_of(vec![fig])
}

/// (manifest, objects) with only the cube shirt, fitted to the cube figure `fig` (the default cube figure), which the
/// package does not carry (spec/FORMAT.md "Fitted to a figure not in the package").
pub fn cube_shirt_alone_package(fig: Option<&Value>) -> Result<Package> {
    let target = fig.filter(|f| f.truthy()).cloned().map_or_else(|| cube_figure(false, None), Ok)?;
    alone(cube_shirt(None, false)?, &target)
}

pub const SHELL_OFFSET_CM: f64 = 0.5;

/// A geometry shell on the cube (like a make-up layer): Daz draws the cube's deformed mesh 0.5 cm out along its normals
/// with the shell's own surfaces, which have the cube's material names; the Cap faces are hidden.
pub fn cube_shell() -> Value {
    dict! {
        "id" => "CubePaint",
        "type" => "prop",
        "name" => "CubePaint",
        "label" => "Cube Paint",
        "parent" => "CubeFigure",
        "conform_target" => Value::Null,
        "shell" => dict! {
            "target" => "CubeFigure", "offset" => SHELL_OFFSET_CM, "materials" => list![0, Value::Null],
            "face_groups" => [true, true],
        },
        "source" => dict! {
            "asset_url" => "/data/DazBlenderBridge/Tests/CubePaint.dsf#CubePaint", "geometry_url" => Value::Null,
            "vertex_count" => 0,
        },
        "world_matrix" => identity(),
        "mesh" => empty_mesh(),
        "materials" => [
            material("Skin", "Iray Uber", [0.1, 0.8, 0.2]),
            dict! { "name" => "Cap", "shader" => "DAZ Studio Default", "properties" => dict! {} },
        ],
        "morphs" => list![],
    }
}

pub const HAIR_POINTS: usize = 5;
pub const HAIR_STEP_CM: f64 = 1.5;

/// The cube's hair at rest with Stretch at 0.5 (the top face at y 22.5), as numbers: point count and material of each
/// strand, coordinates flat (x, y, z, x, ...)
pub struct HairStrands {
    pub counts: Vec<i64>,
    pub materials: Vec<i64>,
    pub points: Vec<f64>,
}

/// The cube's hair: a 3 x 3 grid of strands standing on the top face, two lying out of the +X side of the upper half
/// (one rooted 0.2 cm off the face), each curling a little; the second material on every other strand.
pub fn cube_hair_strands() -> HairStrands {
    let mut roots = Vec::new();
    for x in [-3.0, 0.0, 3.0] {
        for z in [-3.0, 0.0, 3.0] {
            roots.push(([x, 22.5, z], [0.0, 1.0]));
        }
    }
    roots.extend([([5.0, 15.0, -2.0], [1.0, 0.0]), ([5.2, 18.0, 2.0], [1.0, 0.0])]);
    let mut out = HairStrands { counts: vec![], materials: vec![], points: vec![] };
    for (i, (root, d)) in roots.into_iter().enumerate() {
        out.counts.push(HAIR_POINTS as i64);
        out.materials.push(i as i64 % 2);
        for k in 0..HAIR_POINTS {
            let k = k as f64;
            let curl = 0.1 * k * k;
            out.points.extend([
                root[0] + HAIR_STEP_CM * k * d[0],
                root[1] + HAIR_STEP_CM * k * d[1],
                root[2] + curl,
            ]);
        }
    }
    out
}

/// Hair on the cube written as strands (the binary file comes from [`cube_hair_strands`]).
pub fn cube_hair() -> Value {
    let counts = cube_hair_strands().counts;
    let plain = |v: f64| dict! { "value" => v, "image" => Value::Null };
    let color = |c: [f64; 3]| dict! { "value" => c, "image" => Value::Null };
    dict! {
        "id" => "CubeHair",
        "type" => "prop",
        "name" => "CubeHair",
        "label" => "Cube Hair",
        "parent" => "CubeFigure",
        "conform_target" => Value::Null,
        "strands" => dict! {
            "file" => "strands/CubeHair.bin", "strand_count" => counts.len(), "point_count" => counts.iter().sum::<i64>(),
            "surface" => "CubeFigure",
        },
        "source" => dict! {
            "asset_url" => "/data/DazBlenderBridge/Tests/CubeHair.dsf#CubeHair", "geometry_url" => Value::Null,
            "vertex_count" => 0,
        },
        "world_matrix" => identity(),
        "mesh" => empty_mesh(),
        "materials" => [
            // the labels of Iray Uber on dForce hair (HairA) and of Strand-Based Hair's materials (HairB, no unit)
            dict! {
                "name" => "HairA", "shader" => "Iray Uber",
                "properties" => dict! {
                    "Line Start Width (mm)" => plain(0.2), "Line End Width (mm)" => plain(0.05),
                    "Base Color" => color([0.3, 0.15, 0.05]),
                },
            },
            dict! {
                "name" => "HairB", "shader" => "Iray Uber",
                "properties" => dict! {
                    "Line Start Width" => plain(0.3), "Line End Width" => plain(0.1), "Base Color" => color([0.6, 0.5, 0.3]),
                },
            },
        ],
        "morphs" => list![],
    }
}

/// The path of the file a record names (`file`, "strands/X.bin") in a package folder
pub(crate) fn file_of(folder: &str, record: &Value) -> Result<String> {
    Ok(join_path(folder, &at_str(record, "file")?.split('/').collect::<Vec<_>>()))
}

/// Writes the strand file of `objects["CubeHair"]` into a package folder; its path.
pub fn write_cube_hair(folder: &str, objects: &Value) -> Result<String> {
    let path = file_of(folder, at(objects, "CubeHair/strands")?)?;
    let hair = cube_hair_strands();
    let words = |xs: &[i64]| xs.iter().map(|&x| x as u32).collect();
    let data = strands::Strands {
        counts: words(&hair.counts),
        materials: words(&hair.materials),
        points: hair.points.iter().map(|&x| x as f32).collect(),
    };
    strands::write(&path, &data)?;
    Ok(path)
}

pub const HD_LEVEL: i64 = 2;
pub const HD_BUMP_CM: f64 = 0.3;

/// The cube figure's rest vertices with every shape morph at its value (Stretch 0.5: the top at y 22.5).
pub fn cube_rest_with_morphs(fig: Option<&Value>) -> Result<Value> {
    let default;
    let fig = match fig.filter(|f| f.truthy()) {
        Some(f) => f,
        None => {
            default = cube_figure(false, None)?;
            &default
        }
    };
    let mut rest = at_list(fig, "mesh/vertices")?.to_vec();
    for mo in at_list(fig, "morphs")? {
        if at_str(mo, "kind")? != "shape" {
            continue;
        }
        let value = num_at(mo, "value")?;
        for d in at_list(mo, "deltas")? {
            let [i, dx, dy, dz] = unpack_nums::<4>(d)?;
            let Int(i) = i else { return Err(Error::Type("list indices must be integers".into())) };
            let row = rest.get_mut(i as usize).ok_or_else(|| Error::Index("list index out of range".into()))?;
            let mut v = vec3(row)?;
            for (x, d) in v.iter_mut().zip([dx, dy, dz]) {
                *x = *x + d * value;
            }
            *row = v.value();
        }
    }
    Ok(Value::List(rest))
}

/// Flat points (Daz order, subd::grid) of the cube figure's HD shape: every grid point on its base face (bilinear, with
/// the shape morphs at their values), and inside the top face a bump of up to HD_BUMP_CM along +Y, the "HD detail".
/// Not a Catmull-Clark surface: importers must carry any shape, so the points are easy to check.
pub fn cube_hd_points(level: i64) -> Result<Vec<f64>> {
    let fig = cube_figure(false, None)?;
    let rest = list_of(&cube_rest_with_morphs(Some(&fig))?)?
        .iter()
        .map(|v| Ok(vec3(v)?.map(Num::f)))
        .collect::<Result<Vec<[f64; 3]>>>()?;
    let faces = quads(&fig)?;
    let nv = rest.len() as i64;
    let (s, table, count) = subd::grid(&faces, nv, level, subd::INTERIOR_FROM_FACE, subd::HALVES_FROM_MID)?;
    let w = s + 1;
    let mut pts = vec![0.0; 3 * count as usize];
    for (fi, f) in faces.faces.iter().enumerate() {
        let p = f.map(|k| rest[k as usize]);
        let top = p.iter().all(|c| (c[1] - 22.5).abs() < 1e-9);
        for y in 0..w {
            for x in 0..w {
                let (u, v) = (x as f64 / s as f64, y as f64 / s as f64);
                let mut pos: [f64; 3] = std::array::from_fn(|c| {
                    (1.0 - u) * (1.0 - v) * p[0][c] + u * (1.0 - v) * p[1][c] + u * v * p[2][c] + (1.0 - u) * v * p[3][c]
                });
                if top && 0 < x && x < s && 0 < y && y < s {
                    pos[1] += HD_BUMP_CM * num::sin(PI * u)? * num::sin(PI * v)?;
                }
                let i = table[(fi * w + y) * w + x] as usize;
                pts[3 * i..3 * i + 3].copy_from_slice(&pos);
            }
        }
    }
    Ok(pts)
}

fn quads(fig: &Value) -> Result<subd::Quads> {
    let quad = |f: &Value| -> Result<[i64; 4]> {
        let mut out = [0; 4];
        for (slot, i) in out.iter_mut().zip(list_of(f)?) {
            *slot = i.as_int().ok_or_else(|| Error::Type("a face holds vertex indices".into()))?;
        }
        Ok(out)
    };
    Ok(subd::Quads::new(at_list(fig, "mesh/faces")?.iter().map(quad).collect::<Result<_>>()?))
}

/// Writes the HD file of `objects["CubeFigure"]` into a package folder; its path.
pub fn write_cube_hd(folder: &str, objects: &Value) -> Result<String> {
    let rec = at(objects, "CubeFigure/hd")?;
    let path = file_of(folder, rec)?;
    let level = field(rec, "level")?.as_int().ok_or_else(|| Error::Type("the HD level is an int".into()))?;
    let points: Vec<f32> = cube_hd_points(level)?.iter().map(|&x| x as f32).collect();
    hd::write(&path, &points)?;
    Ok(path)
}

/// What [`cube_figure_package`] has besides the cube figure and the hat
#[derive(Clone, Copy, Debug, Default)]
pub struct Cube {
    /// the cap graft
    pub graft: bool,
    /// the paint shell
    pub shell: bool,
    /// the hair: write its strand file with [`write_cube_hair`]
    pub hair: bool,
    /// an HD shape of the figure at this level: write its file with [`write_cube_hd`]
    pub hd_level: i64,
    /// the sliders of [`cube_controls`]
    pub sliders: bool,
    /// the animation of [`add_cube_animation`], which needs the sliders
    pub animated: bool,
    /// the shirt of [`cube_shirt`]
    pub shirt: bool,
    /// lower's constant formula of [`add_constant_offset`]
    pub constant: bool,
    /// the limits of [`add_rotation_limits`]
    pub limits: bool,
}

/// (manifest, objects) for a daz_to_blender package with the cube figure and the hat prop, and what `with` says.
pub fn cube_figure_package(with: Cube) -> Result<Package> {
    let mut fig = cube_figure(with.sliders, None)?;
    if with.constant {
        add_constant_offset(&mut fig, Num::Float(CONSTANT_Y))?;
    }
    if with.limits {
        add_rotation_limits(&mut fig, None)?;
    }
    if with.hd_level != 0 {
        let count = hd::vertex_count(num_at(at(&fig, "mesh")?, "vertex_count")?, &quads(&fig)?, with.hd_level)?;
        let rec = dict! { "file" => hd::file_name("CubeFigure"), "level" => with.hd_level, "vertex_count" => count };
        set(&mut fig, "hd", rec)?;
    }
    let mut objects = vec![fig, box_prop()];
    if with.graft {
        objects.push(cube_cap_graft(with.sliders)?);
    }
    if with.shell {
        objects.push(cube_shell());
    }
    if with.hair {
        objects.push(cube_hair());
    }
    if with.shirt {
        objects.push(cube_shirt(None, false)?);
    }
    let (mut manifest, mut objects) = package_of(objects)?;
    if with.animated {
        add_cube_animation(&mut manifest, &mut objects)?;
    }
    Ok((manifest, objects))
}
