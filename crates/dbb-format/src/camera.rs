// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz Studio's cameras as Iray renders them, and the Blender camera that gives the same image (plan item 19.1;
//! spec/FORMAT.md "Cameras"; was src/dbb_format/camera.py, plan item 29.3).
//!
//! Measured with tests/daz/camera_compare.dsa (Iray renders of markers, DS 6.26; platform-facts.md "Cameras"): a Daz
//! camera looks down its local -Z axis with +Y up; Frame Width is the height of the image whatever its aspect; Lens
//! Shift moves the image (X right, Y up) by `shift_offset` mm of the frame per mm; an orthographic camera's view is
//! `ORTHO_VIEW` x Focal Distance / Focal Length cm tall, whatever the Frame Width and aspect, and Lens Shift does not
//! move it; Iray's depth of field blurs as Cycles' thin lens does at F/Stop / `DOF_FSTOP_SCALE` (both put the image
//! plane at the focal length).
//!
//! The other way (plan item 19.3): `daz_camera` gives the Camera record of a Blender camera, from its data values
//! (the paths `blender_settings` gives, any sensor fit), its world matrix and the render size, using Blender's view
//! plane (`BKE_camera_params_compute_viewplane`: the sensor fit picks the dimension the sensor size and the shift are
//! measured along; Auto picks the longer one and uses the sensor width) and the model above backwards.

use crate::axes::{self, C};
use crate::num::{self, Float, Int, Num};
use crate::record::{field, index, items, num_field, num_item, num_value, number, rows, unpack_nums};
use crate::value::{Dict, Value};
use crate::{Error, Result};

/// cm of view height per (Focal Distance in cm / Focal Length in mm)
pub const ORTHO_VIEW: f64 = 34.0;
/// Daz's F/Stop over the Cycles f-stop that blurs as much (measured 9.99 at f/16 and f/32)
pub const DOF_FSTOP_SCALE: f64 = 10.0;
/// frame mm per Lens Shift mm: this much per focal length mm ...
pub const SHIFT_PER_FOCAL: f64 = 1.0 / 20.0;
/// ... less this much per Frame Width mm (measured 1.7333, 2.4833, 4.2333 at 35, 50 and 85 mm with a 36 mm frame,
/// 2.4889 at 50 mm with a 24 mm frame; all within 0.001)
pub const SHIFT_PER_FRAME: f64 = 1.0 / 2160.0;
/// mm of image per mm of Lens Shift below which Daz's Lens Shift cannot carry a shift
pub const SHIFT_MIN: f64 = 1e-6;
/// how far from orthogonal a camera's axes may be before daz_matrix says it straightened them
pub const SKEW: f64 = 1e-6;

pub type Rows = [[Num; 4]; 3];
pub type M4 = [[Num; 4]; 4];

const LAST: [Num; 4] = [Float(0.0), Float(0.0), Float(0.0), Float(1.0)];

/// How many mm the image moves on the frame (Frame Width tall) per mm of Lens Shift.
pub fn shift_offset(focal: Num, frame_width: Num) -> Num {
    focal * SHIFT_PER_FOCAL - frame_width * SHIFT_PER_FRAME
}

/// The view height (cm) of an orthographic camera.
pub fn ortho_height(focal: Num, focal_distance: Num) -> Result<Num> {
    (Float(ORTHO_VIEW) * focal_distance).div(focal)
}

/// Inverse of an affine 4x4 row-major matrix (rotation, scale and translation; last row 0 0 0 1).
fn inverse(m: &Rows) -> Result<M4> {
    let a: [[Num; 3]; 3] = std::array::from_fn(|i| std::array::from_fn(|j| m[i][j]));
    let det = a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
        + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]);
    let mut inv = [[Int(0); 3]; 3];
    for (i, row) in inv.iter_mut().enumerate() {
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = (a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3]
                - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3])
                .div(det)?;
        }
    }
    let t: [Num; 3] = std::array::from_fn(|i| -num::sum((0..3).map(|k| inv[i][k] * m[k][3])));
    Ok([
        [inv[0][0], inv[0][1], inv[0][2], t[0]],
        [inv[1][0], inv[1][1], inv[1][2], t[1]],
        [inv[2][0], inv[2][1], inv[2][2], t[2]],
        LAST,
    ])
}

/// (world matrix, focal length, focal distance, f-stop) of a Camera record at index `frame` of its animation (None:
/// the record's own values).
pub fn frame_values(cam: &Value, frame: Option<i64>) -> Result<(Value, Value, Value, Value)> {
    let anim = frame.and(cam.get("animation")).filter(|a| a.truthy());
    let (Some(anim), Some(frame)) = (anim, frame) else {
        return Ok((
            field(cam, "world_matrix")?.clone(),
            field(cam, "focal_length")?.clone(),
            field(cam, "focal_distance")?.clone(),
            field(cam, "f_stop")?.clone(),
        ));
    };
    let at = |key: &str| -> Result<Value> {
        let values = items(field(anim, key)?)?;
        if values.len() == 1 { Ok(values[0].clone()) } else { index(&values, frame) }
    };
    Ok((at("world_matrices")?, at("focal_length")?, at("focal_distance")?, at("f_stop")?))
}

fn rows3(m: &M4) -> Rows {
    [m[0], m[1], m[2]]
}

/// Where Daz's camera (a Camera record) images the Daz-space point (cm): (x, y) in pixels from the image's left and
/// top edges (a pixel's centre at +0.5), for its `render_size` or `size`; None behind a perspective camera.
pub fn project(cam: &Value, point: [Num; 3], frame: Option<i64>, size: Option<[Num; 2]>) -> Result<Option<[Num; 2]>> {
    let (matrix, focal, distance, _) = frame_values(cam, frame)?;
    let [w, h] = match size {
        Some(s) => s,
        None => unpack_nums::<2>(field(cam, "render_size")?)?,
    };
    let c = axes::transform_point(&rows3(&inverse(&rows::<3, 4>(&matrix)?)?), point);
    let (focal, distance) = (number(&focal)?, number(&distance)?);
    let half = |v: Num| Float(v.f() / 2.0);
    if field(cam, "perspective")?.truthy() {
        if c[2] >= 0.0 {
            return Ok(None);
        }
        let fw = num_field(cam, "frame_width")?;
        let per_mm = h.div(fw)?;
        let (x, y) = ((focal * c[0]).div(-c[2])?, (focal * c[1]).div(-c[2])?);
        let k = shift_offset(focal, fw);
        let shift = field(cam, "lens_shift")?;
        let (sx, sy) = (num_item(shift, 0)?, num_item(shift, 1)?);
        return Ok(Some([half(w) + (x + k * sx) * per_mm, half(h) - (y + k * sy) * per_mm]));
    }
    let per_cm = h.div(ortho_height(focal, distance)?)?; // Lens Shift does not move an orthographic camera's image
    Ok(Some([half(w) + c[0] * per_cm, half(h) - c[1] * per_cm]))
}

/// The Daz-space matrix whose axes.matrix_to_blender is the Blender camera object's world matrix: a camera keeps its
/// own axes through the change of axes (Blender's cameras look down -Z with +Y up too), so that object's rotation is
/// C @ R rather than C @ R @ C^T, which is matrix_to_blender of R @ C.
pub fn object_matrix(matrix: &Rows) -> M4 {
    let r: [[Num; 3]; 3] =
        std::array::from_fn(|i| std::array::from_fn(|j| num::sum((0..3).map(|k| matrix[i][k] * C[k][j]))));
    [
        [r[0][0], r[0][1], r[0][2], matrix[0][3]],
        [r[1][0], r[1][1], r[1][2], matrix[1][3]],
        [r[2][0], r[2][1], r[2][2], matrix[2][3]],
        LAST,
    ]
}

/// The Blender camera object's world matrix for a Daz camera's world matrix.
pub fn blender_matrix(matrix: &Rows) -> M4 {
    axes::matrix_to_blender(&rows3(&object_matrix(matrix)))
}

/// Blender camera data values (attribute path -> value) that render as Iray renders the Camera record (at index
/// `frame` of its animation): vertical sensor fit, the Frame Width as the sensor's height, the shift in image heights
/// (Blender's are opposite to Daz's), metres, and the depth of field's f-stop scaled.
pub fn blender_settings(cam: &Value, frame: Option<i64>) -> Result<Dict> {
    let (_, focal_v, distance, f_stop) = frame_values(cam, frame)?;
    let fw_v = field(cam, "frame_width")?.clone();
    let (focal, fw) = (number(&focal_v)?, number(&fw_v)?);
    let perspective = field(cam, "perspective")?.truthy();
    // Iray's orthographic cameras ignore Lens Shift
    let k = if perspective { shift_offset(focal, fw) } else { Float(0.0) };
    let shift = field(cam, "lens_shift")?;
    let blades = field(cam, "aperture_blades")?;
    let mut out = Dict::new();
    out.insert("type", Value::str(if perspective { "PERSP" } else { "ORTHO" }));
    out.insert("lens", focal_v);
    out.insert("sensor_fit", Value::str("VERTICAL"));
    out.insert("sensor_height", fw_v.clone());
    out.insert("sensor_width", fw_v);
    out.insert("shift_x", num_value((-k * num_item(shift, 0)?).div(fw)?));
    out.insert("shift_y", num_value((-k * num_item(shift, 1)?).div(fw)?));
    out.insert("ortho_scale", num_value(ortho_height(focal, number(&distance)?)? * axes::DAZ_TO_BLENDER_SCALE));
    out.insert("dof.use_dof", Value::Bool(field(cam, "depth_of_field")?.truthy()));
    out.insert("dof.focus_distance", num_value(number(&distance)? * axes::DAZ_TO_BLENDER_SCALE));
    out.insert("dof.aperture_fstop", num_value(number(&f_stop)?.div(Float(DOF_FSTOP_SCALE))?));
    out.insert("dof.aperture_blades", if number(blades)? >= Int(3) { blades.clone() } else { Value::Int(0) });
    out.insert("dof.aperture_rotation", Value::Float(num::radians(num_field(cam, "aperture_rotation")?.f())));
    Ok(out)
}

fn unit(v: [Num; 3]) -> [Num; 3] {
    let n = num::sqrt(num::sum(v.iter().map(|&c| c * c)).f()).unwrap_or(f64::NAN);
    if n > 0.0 { v.map(|c| Float(c.f() / n)) } else { v }
}

fn cross(a: [Num; 3], b: [Num; 3]) -> [Num; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn dot(a: [Num; 3], b: [Num; 3]) -> Num {
    num::sum((0..3).map(|i| a[i] * b[i]))
}

/// Inverse of `blender_matrix`: (the Daz camera's world matrix, skewed) for a Blender camera object's world matrix
/// (metres, Z up). Blender and Cycles render a scaled camera as an unscaled one, so the axes are normalised; axes
/// that are not orthogonal (a camera under a parent scaled unevenly), or a mirrored camera, are straightened keeping
/// the view direction (-Z) and then +Y, and `skewed` is true.
pub fn daz_matrix(matrix: &Rows) -> (M4, bool) {
    let col = |j: usize| [matrix[0][j], matrix[1][j], matrix[2][j]];
    let (x, y, z) = (unit(col(0)), unit(col(1)), unit(col(2)));
    let skewed = dot(x, y).abs() > SKEW || dot(x, z).abs() > SKEW || dot(y, z).abs() > SKEW || dot(cross(x, y), z) < 0.0;
    let y = unit(std::array::from_fn(|i| y[i] - dot(y, z) * z[i]));
    let x = cross(y, z);
    let rot: Rows = std::array::from_fn(|i| [x[i], y[i], z[i], matrix[i][3]]);
    let d = axes::matrix_to_daz(&rot);
    // object_matrix backwards: its rotation is R @ C, so R = that @ C^T (C is a rotation)
    let r: [[Num; 3]; 3] = std::array::from_fn(|i| std::array::from_fn(|j| num::sum((0..3).map(|k| d[i][k] * C[j][k]))));
    (
        [
            [r[0][0], r[0][1], r[0][2], d[0][3]],
            [r[1][0], r[1][1], r[1][2], d[1][3]],
            [r[2][0], r[2][1], r[2][2], d[2][3]],
            LAST,
        ],
        skewed,
    )
}

/// (sensor mm the image's height spans, image heights per unit of Blender's shift) of a Blender camera rendering
/// `size` (width, height) in square pixels. Blender's shift and sensor size are measured along the fitted dimension:
/// Horizontal the width, Vertical the height, Auto the longer one (the width when square) with the sensor width.
pub fn fitted(settings: &Value, [w, h]: [Num; 2]) -> Result<(Num, Num)> {
    let fit = field(settings, "sensor_fit")?;
    let (vertical, sensor) = if fit.as_str() == Some("AUTO") {
        (!(w >= h), field(settings, "sensor_width")?) // HORIZONTAL if w >= h
    } else if fit.as_str() == Some("VERTICAL") {
        (true, field(settings, "sensor_height")?)
    } else {
        (false, field(settings, "sensor_width")?)
    };
    let sensor = number(sensor)?;
    if vertical {
        return Ok((sensor, Float(1.0)));
    }
    Ok(((sensor * h).div(w)?, w.div(h)?))
}

/// The Camera record's view fields for a Blender camera: `settings` its data values (attribute path -> value, the
/// keys `blender_settings` gives; `dof.focus_distance` the distance Blender focuses at, a focus object's already
/// worked out), `matrix` its world matrix, `size` the render's (width, height) in square pixels. Returns (fields,
/// problems): fields `world_matrix`, `perspective`, `focal_length`, `frame_width`, `lens_shift`, `depth_of_field`,
/// `focal_distance`, `f_stop`, `aperture_blades`, `aperture_rotation`, `render_size`; problems what Daz cannot show as
/// Blender does (the rest is as close as it gets).
///
/// Orthographic: Daz's view height is ORTHO_VIEW x Focal Distance / Focal Length, so with depth of field the focus
/// distance is kept and the focal length follows, without it the focal length is kept; Daz ignores Lens Shift there,
/// so Blender's shift moves the camera instead (exact: an orthographic view moves with its camera).
pub fn daz_camera(settings: &Value, matrix: &Rows, size: [Num; 2]) -> Result<(Dict, Vec<String>)> {
    let (mut world, skewed) = daz_matrix(matrix);
    let mut problems = Vec::new();
    if skewed {
        problems.push("its axes are skewed or mirrored (a parent scaled unevenly?): Daz gets them straightened".into());
    }
    let (frame, per_shift) = fitted(settings, size)?;
    let shift = [num_field(settings, "shift_x")? * per_shift, num_field(settings, "shift_y")? * per_shift]; // heights
    let dof = field(settings, "dof.use_dof")?.truthy();
    // Blender's own floor, 1e-5 m
    let focus = num::max(num_field(settings, "dof.focus_distance")?, Float(1e-5)) * axes::BLENDER_TO_DAZ_SCALE;
    let kind = field(settings, "type")?;
    let blades = num_field(settings, "dof.aperture_blades")?;
    let mut out = Dict::new();
    out.insert("perspective", Value::Bool(kind.as_str() == Some("PERSP")));
    out.insert("frame_width", num_value(frame));
    out.insert("depth_of_field", Value::Bool(dof));
    out.insert(
        "f_stop",
        num_value(num::max(num_field(settings, "dof.aperture_fstop")?, Float(1e-4)) * DOF_FSTOP_SCALE),
    );
    out.insert("aperture_blades", if blades >= Int(3) { Value::Int(int(blades)?) } else { Value::Int(0) });
    out.insert("aperture_rotation", Value::Float(num::degrees(num_field(settings, "dof.aperture_rotation")?.f())));
    out.insert("render_size", Value::List(vec![Value::Int(int(size[0])?), Value::Int(int(size[1])?)]));
    let shifted = shift.iter().any(|s| s.truthy());
    match kind.as_str() {
        Some("PERSP") => {
            let focal = num_field(settings, "lens")?;
            let k = shift_offset(focal, frame);
            let mut lens_shift = [Float(0.0), Float(0.0)];
            if shifted {
                if k > SHIFT_MIN {
                    lens_shift = [(-shift[0] * frame).div(k)?, (-shift[1] * frame).div(k)?];
                } else {
                    problems.push(format!(
                        "Daz's Lens Shift cannot shift a {} mm lens on a {} mm frame: no shift",
                        num::format_g(focal.f()),
                        num::format_g(frame.f())
                    ));
                }
            }
            out.insert("focal_length", num_value(focal));
            out.insert("focal_distance", num_value(focus));
            out.insert("lens_shift", Value::List(lens_shift.map(num_value).to_vec()));
        }
        Some("ORTHO") => {
            // ortho_scale spans the fitted dimension, as the shift does: the view's height in cm
            let height = num_field(settings, "ortho_scale")?.div(per_shift)? * axes::BLENDER_TO_DAZ_SCALE;
            let (focal, distance) = if dof {
                ((Float(ORTHO_VIEW) * focus).div(height)?, focus)
            } else {
                let focal = num_field(settings, "lens")?;
                (focal, (height * focal).div(Float(ORTHO_VIEW))?)
            };
            out.insert("focal_length", num_value(focal));
            out.insert("focal_distance", num_value(distance));
            out.insert("lens_shift", Value::List(vec![Value::Float(0.0), Value::Float(0.0)]));
            if shifted {
                // the view moves by shift x the view height (shift is in image heights here)
                let (dx, dy) = (shift[0] * height, shift[1] * height);
                for row in world.iter_mut().take(3) {
                    row[3] = row[3] + (row[0] * dx + row[1] * dy);
                }
            }
        }
        _ => {
            let name = match kind {
                Value::Str(s) => s.to_lowercase(),
                v => return Err(Error::Attribute(format!("'{}' object has no attribute 'lower'", v.type_name()))),
            };
            return Err(Error::Value(format!("a {name} camera has no Daz counterpart")));
        }
    }
    out.insert("world_matrix", Value::List(world.iter().map(|r| Value::List(r.map(num_value).to_vec())).collect()));
    Ok((out, problems))
}

/// `int(x)` of a number
fn int(n: Num) -> Result<i64> {
    match n {
        Int(i) => Ok(i),
        Float(f) => {
            let i = num::int_of(f)?;
            i64::try_from(i).map_err(|_| Error::Overflow("int too large".into()))
        }
    }
}

