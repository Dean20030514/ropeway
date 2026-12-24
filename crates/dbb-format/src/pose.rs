// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Posed bone transforms from Daz rotation, translation and scale channels (spec/FORMAT.md "Space and units"; was
//! src/dbb_format/pose.py, plan item 29.3).
//!
//! A bone's posed transform maps rest-space points (figure space at the rest shape) to posed world positions:
//!
//! ```text
//! W_bone = W_parent * T(center + translation) * L * S * T(-center)
//! ```
//!
//! with W_parent the parent bone's transform (identity for root bones), L the local rotation `O R O^-1`
//! (`rotation::local_rotation`) and S the scale `O diag(scale * general_scale) O^-1`. A bone that does not inherit
//! scale (`inherits_scale` false: every Genesis 9 bone but the hip) keeps where this puts its centre, but its linear
//! part is the rotation of W_parent's (polar decomposition) times L * S: the parent's scale moves it without scaling
//! it. The figure's own transform (`Object.world_matrix`, its scale included) then applies to every bone: a figure
//! scaled to 0.9 keeps every Genesis 9 bone at world scale 0.9 (measured in Daz Studio 6.26,
//! 2026-12-11). This is what `BonePose.world_matrix` holds as Daz evaluates it; `deviation`
//! compares the two. `channels_from_world` goes the other way ("Blender to Daz" pose presets).
//!
//! Numbers keep Python's int/float distinction ([`Num`]) and sums are Python's `sum` ([`num::sum`]), so results are
//! the old module's to the bit.

use crate::axes;
use crate::num::{self, Float, Num};
use crate::rotation::{self, Order, Quat};
use crate::record::{field, items, number, numbers, rows, unpack_nums, vec3};
use crate::value::Value;
use crate::{Error, Result};
use std::collections::HashMap;

pub type M4 = [[Num; 4]; 4];
pub type M3 = [[f64; 3]; 3];

const fn f(x: f64) -> Num {
    Float(x)
}

pub const IDENTITY: M4 = [
    [f(1.0), f(0.0), f(0.0), f(0.0)],
    [f(0.0), f(1.0), f(0.0), f(0.0)],
    [f(0.0), f(0.0), f(1.0), f(0.0)],
    [f(0.0), f(0.0), f(0.0), f(1.0)],
];

/// Values by name in the order they were first set (a Python dict keyed by bone name)
#[derive(Clone, Debug)]
pub struct ByName<T> {
    pub items: Vec<(String, T)>,
    index: HashMap<String, usize>,
}

impl<T> Default for ByName<T> {
    fn default() -> Self {
        ByName { items: Vec::new(), index: HashMap::new() }
    }
}

impl<T> ByName<T> {
    pub fn get(&self, name: &str) -> Option<&T> {
        self.index.get(name).map(|&i| &self.items[i].1)
    }

    pub fn get_mut(&mut self, name: &str) -> Option<&mut T> {
        self.index.get(name).map(|&i| &mut self.items[i].1)
    }

    /// `d[name] = value`: a name set again keeps its place
    pub fn insert(&mut self, name: &str, value: T) {
        match self.index.get(name) {
            Some(&i) => self.items[i].1 = value,
            None => {
                self.index.insert(name.to_string(), self.items.len());
                self.items.push((name.to_string(), value));
            }
        }
    }

    /// `d[name]`: KeyError(name)
    pub fn at(&self, name: &str) -> Result<&T> {
        self.get(name).ok_or_else(|| Error::Key(name.to_string()))
    }

    pub fn len(&self) -> usize {
        self.items.len()
    }

    pub fn is_empty(&self) -> bool {
        self.items.is_empty()
    }
}

// ------------------------------------------------------------------ records

/// A name as Python's f-strings and dict keys see it (a str stays itself)
fn name_of(v: &Value) -> String {
    v.py_str()
}

/// A field of a record as the Python code read it, where it read it: its value, or the error reading it raised
/// (`bone["parent"]` raises KeyError only in the functions that read it: `local_matrix` takes a bone without one)
pub type Lazy<T> = std::result::Result<T, Error>;

/// A Bone record (spec/FORMAT.md "Figure"), the fields this module reads
#[derive(Clone, Debug)]
pub struct Bone {
    pub name: Lazy<String>,
    /// None for a root bone (`parent` None)
    pub parent: Lazy<Option<String>>,
    pub center: Lazy<[Num; 3]>,
    pub end: Lazy<[Num; 3]>,
    pub orientation: Lazy<Quat>,
    /// `bone["rotation_order"]`: the order, or the ValueError a bad one raises where it is used
    pub order: Lazy<std::result::Result<Order, String>>,
    /// `bone.get("inherits_scale", True)` as a truth value
    pub inherits_scale: bool,
}

impl Bone {
    pub fn from_value(b: &Value) -> Result<Bone> {
        let order = field(b, "rotation_order").map(|o| match o {
            Value::Str(s) => Order::parse(s).ok_or_else(|| format!("unknown rotation order {}", Value::str(s.clone()).repr())),
            v => Err(format!("unknown rotation order {}", v.repr())),
        });
        Ok(Bone {
            name: field(b, "name").map(name_of),
            parent: field(b, "parent").map(|v| match v {
                Value::Null => None,
                v => Some(name_of(v)),
            }),
            center: field(b, "center").and_then(vec3),
            end: field(b, "end").and_then(vec3),
            orientation: field(b, "orientation").and_then(unpack_nums::<4>),
            order,
            inherits_scale: b.get("inherits_scale").is_none_or(Value::truthy),
        })
    }

    /// `bone["name"]`
    pub fn name(&self) -> Result<&str> {
        self.name.as_deref().map_err(Clone::clone)
    }

    /// `bone["parent"]` (None: a root bone)
    pub fn parent(&self) -> Result<Option<&str>> {
        self.parent.as_ref().map(|p| p.as_deref()).map_err(Clone::clone)
    }

    pub fn center(&self) -> Result<[Num; 3]> {
        self.center.clone()
    }

    pub fn end(&self) -> Result<[Num; 3]> {
        self.end.clone()
    }

    pub fn orientation(&self) -> Result<Quat> {
        self.orientation.clone()
    }

    fn order(&self) -> Result<Order> {
        self.order.clone()?.map_err(Error::Value)
    }
}

/// A BonePose record (spec/FORMAT.md "Figure"), the fields this module reads
#[derive(Clone, Debug)]
pub struct BonePose {
    pub bone: Lazy<String>,
    /// `dict(zip("XYZ", channels))`: the first three channels
    pub rotation: Lazy<Vec<Num>>,
    pub translation: Lazy<[Num; 3]>,
    pub scale: Lazy<Vec<Num>>,
    pub general_scale: Lazy<Num>,
    pub world_matrix: Lazy<M4>,
}

impl BonePose {
    pub fn from_value(p: &Value) -> Result<BonePose> {
        Ok(BonePose {
            bone: field(p, "bone").map(name_of),
            rotation: field(p, "rotation").and_then(numbers).map(|mut r| {
                r.truncate(3);
                r
            }),
            translation: field(p, "translation").and_then(vec3),
            scale: field(p, "scale").and_then(numbers),
            general_scale: field(p, "general_scale").and_then(number),
            world_matrix: field(p, "world_matrix").and_then(rows::<4, 4>),
        })
    }

    /// `bone_pose["bone"]`
    pub fn bone(&self) -> Result<&str> {
        self.bone.as_deref().map_err(Clone::clone)
    }

    pub fn rotation(&self) -> Result<&[Num]> {
        self.rotation.as_deref().map_err(Clone::clone)
    }

    pub fn translation(&self) -> Result<[Num; 3]> {
        self.translation.clone()
    }

    pub fn scale(&self) -> Result<&[Num]> {
        self.scale.as_deref().map_err(Clone::clone)
    }

    pub fn general_scale(&self) -> Result<Num> {
        self.general_scale.clone()
    }

    pub fn world_matrix(&self) -> Result<M4> {
        self.world_matrix.clone()
    }
}
pub fn skeleton(v: &Value) -> Result<Vec<Bone>> {
    items(v)?.iter().map(Bone::from_value).collect()
}

pub fn poses(v: &Value) -> Result<Vec<BonePose>> {
    items(v)?.iter().map(BonePose::from_value).collect()
}

// ------------------------------------------------------------------ Blender's rest frames

/// cm; Blender removes zero-length bones
pub const MIN_BONE_CM: f64 = 0.1;

/// Blender's rest frame of a Daz bone, in armature space (metres)
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Frame {
    pub head: [f64; 3],
    pub tail: [f64; 3],
    /// the bone's X, Y and Z axes
    pub axes: M3,
}

/// Blender bone axis of each Daz axis, by twist axis (the first letter of the rotation order)
const AXIS_MAP: [[usize; 3]; 3] = [[1, 0, 2], [0, 1, 2], [0, 2, 1]];

/// The bone's Daz axes in figure space, its twist axis, and whether its end point lies on that axis's positive side
fn daz_frame(bone: &Bone) -> Result<([[Num; 3]; 3], usize, bool)> {
    let (c, e, o) = (bone.center()?, bone.end()?, axes::quat_to_matrix(bone.orientation()?));
    let columns: [[Num; 3]; 3] = std::array::from_fn(|k| std::array::from_fn(|i| o[i][k]));
    let twist = bone.order()?.0[0];
    let along = num::sum((0..3).map(|i| (e[i] - c[i]) * columns[twist][i]));
    Ok((columns, twist, along >= 0.0))
}

/// Blender rest frame of a Daz bone: the Daz orientation with its twist axis turned onto Blender's bone Y. With it a
/// Blender Euler rotation in [`rotation_mode`] holds the Daz rotation channels (relabelled axes, some negated:
/// [`channel_map`]). The tail lies on the twist axis at the length of the Daz bone (centre to end point).
pub fn bone_frame(bone: &Bone) -> Result<Frame> {
    let ([x, y, z], twist, positive) = daz_frame(bone)?;
    let neg = |v: [Num; 3]| v.map(|n| -n);
    let signed = |v, keep: bool| if keep { v } else { neg(v) };
    let frame = match twist {
        0 => [signed(y, !positive), signed(x, positive), z],
        1 => [signed(x, positive), signed(y, positive), z],
        _ => [x, signed(z, positive), signed(y, !positive)],
    }
    .map(axes::vector_to_blender);
    let (c, e) = (bone.center()?, bone.end()?);
    let long = num::sqrt(num::sum((0..3).map(|i| (e[i] - c[i]) * (e[i] - c[i]))).f())?;
    let length = num::max_f(long, MIN_BONE_CM);
    let head = axes::point_to_blender(c);
    let tail: [Num; 3] = std::array::from_fn(|i| head[i] + frame[1][i] * length * axes::DAZ_TO_BLENDER_SCALE);
    Ok(Frame { head: head.map(Num::f), tail: tail.map(Num::f), axes: frame.map(|a| a.map(Num::f)) })
}

/// Blender's Euler order of a Daz bone's rotation order in its [`bone_frame`]
pub fn rotation_mode(bone: &Bone) -> Result<String> {
    let Order(order) = bone.order()?;
    Ok(order.iter().map(|&a| ["X", "Y", "Z"][AXIS_MAP[order[0]][a]]).collect())
}

/// Daz rotation channel x, y, z -> (Blender Euler index, sign): Daz channel = sign * Blender Euler angle (same unit).
/// Follows [`bone_frame`]: with twist sign s, twist X maps X->+-Y (s), Y->X (-s), Z->Z; twist Y maps X->X (s), Y->Y (s),
/// Z->Z; twist Z maps X->X, Y->Z (-s), Z->Y (s).
pub fn channel_map(bone: &Bone) -> Result<[(usize, f64); 3]> {
    let (_, twist, positive) = daz_frame(bone)?;
    let s = if positive { 1.0 } else { -1.0 };
    let signs = [[s, -s, 1.0], [s, s, 1.0], [1.0, -s, s]][twist];
    Ok(std::array::from_fn(|a| (AXIS_MAP[twist][a], signs[a])))
}

/// [`channel_map`] of a bone that is in Blender already, from its Daz orientation and its rest frame (rows of the
/// matrix whose columns are its axes in armature space): the end point the twist sign comes from is not kept there.
pub fn rest_channel_map(orientation: Quat, rest: &M3) -> [(usize, f64); 3] {
    let o = axes::quat_to_matrix(orientation);
    std::array::from_fn(|a| {
        let axis = axes::vector_to_blender([o[0][a], o[1][a], o[2][a]]).map(Num::f);
        let local: [f64; 3] = std::array::from_fn(|i| (0..3).map(|k| rest[k][i] * axis[k]).sum());
        let mut largest = 0;
        for i in 1..3 {
            if local[i].abs() > local[largest].abs() {
                largest = i;
            }
        }
        (largest, if local[largest] > 0.0 { 1.0 } else { -1.0 })
    })
}

/// 3x3 rows: Blender pose location component i (metres, bone rest frame) = sum over Daz axes a of row[i][a] * Daz
/// translation channel a (cm, the parent's rest axes, spec/FORMAT.md "Space and units").
pub fn translation_map(bone: &Bone) -> Result<M3> {
    let frame = bone_frame(bone)?;
    let daz = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]].map(|e| axes::vector_to_blender(e.map(Float)).map(Num::f));
    Ok(frame.axes.map(|row| daz.map(|d| axes::DAZ_TO_BLENDER_SCALE * num::sum_f((0..3).map(|k| row[k] * d[k])))))
}

// ------------------------------------------------------------------ matrices

pub fn mat_mul(a: &M4, b: &M4) -> M4 {
    std::array::from_fn(|i| std::array::from_fn(|j| num::sum((0..4).map(|k| a[i][k] * b[k][j]))))
}

pub fn translation(t: [Num; 3]) -> M4 {
    [
        [f(1.0), f(0.0), f(0.0), t[0]],
        [f(0.0), f(1.0), f(0.0), t[1]],
        [f(0.0), f(0.0), f(1.0), t[2]],
        [f(0.0), f(0.0), f(0.0), f(1.0)],
    ]
}

fn rows3(m: &M4) -> [[Num; 4]; 3] {
    [m[0], m[1], m[2]]
}

/// `axes.transform_point(m, p)`
pub fn transform_point(m: &M4, p: [Num; 3]) -> [Num; 3] {
    axes::transform_point(&rows3(m), p)
}

/// A matrix of floats as numbers
pub fn nums4(m: &[[f64; 4]; 4]) -> M4 {
    m.map(|r| r.map(Float))
}

/// General 4x4 inverse (Gauss-Jordan with partial pivoting).
pub fn mat_inverse(m: &M4) -> Result<[[f64; 4]; 4]> {
    let mut a: [[f64; 8]; 4] =
        std::array::from_fn(|i| std::array::from_fn(|j| if j < 4 { m[i][j].f() } else if j - 4 == i { 1.0 } else { 0.0 }));
    for col in 0..4 {
        // max(range(col, 4), key=...): the first of the largest
        let mut piv = col;
        for r in col + 1..4 {
            if a[r][col].abs() > a[piv][col].abs() {
                piv = r;
            }
        }
        if a[piv][col].abs() < 1e-15 {
            return Err(Error::Value("singular matrix".into()));
        }
        a.swap(col, piv);
        let p = a[col][col];
        a[col] = a[col].map(|v| v / p);
        for r in 0..4 {
            if r != col && a[r][col] != 0.0 {
                let fct = a[r][col];
                let row = a[col];
                for (x, y) in a[r].iter_mut().zip(row) {
                    *x -= fct * y;
                }
            }
        }
    }
    Ok(std::array::from_fn(|i| std::array::from_fn(|j| a[i][j + 4])))
}

fn scale_matrix(orientation: Quat, s: &[Num]) -> Result<M4> {
    let o = axes::quat_to_matrix(orientation);
    let oi = axes::quat_to_matrix(rotation::quat_conj(orientation));
    let at = |i: usize| s.get(i).copied().ok_or_else(|| Error::Index("list index out of range".into()));
    let z = f(0.0);
    let d = [[at(0)?, z, z, z], [z, at(1)?, z, z], [z, z, at(2)?, z], [z, z, z, f(1.0)]];
    Ok(mat_mul(&mat_mul(&o, &d), &oi))
}

/// T(center + translation) * L * S * T(-center) for one bone (its transform relative to its parent's); `center`
/// replaces `Bone.center` (a centre that sliders moved, spec/FORMAT.md "Sliders").
pub fn local_matrix(bone: &Bone, pose: &BonePose, center: Option<[Num; 3]>) -> Result<M4> {
    let c = match center {
        Some(c) => c,
        None => bone.center()?,
    };
    let t = pose.translation()?;
    // the arguments of `rotation.local_rotation`, read in order; a bad order raises in it
    let channels = pose.rotation()?;
    let order = bone.order.clone()?;
    let orientation = bone.orientation()?;
    let q = rotation::local_rotation(channels, order.map_err(Error::Value)?, orientation)?;
    let mut m = mat_mul(&translation(std::array::from_fn(|i| c[i] + t[i])), &axes::quat_to_matrix(q));
    let g = pose.general_scale()?;
    let s: Vec<Num> = pose.scale()?.iter().map(|&v| v * g).collect();
    if s.iter().any(|&v| (v - 1.0).abs() > 1e-12) {
        m = mat_mul(&m, &scale_matrix(orientation, &s)?);
    }
    Ok(mat_mul(&m, &translation(c.map(|v| -v))))
}

fn linear(m: &M4) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| m[i][j].f()))
}

/// `a[0][0] * (a[1][1] * a[2][2] - ...) - ... + ...`, as the Python code wrote it
fn det3(a: &M3) -> f64 {
    a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
        + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0])
}

fn inverse_transpose3(a: &M3) -> Result<M3> {
    let det = det3(a);
    if det.abs() < 1e-15 {
        return Err(Error::Value("singular matrix".into()));
    }
    Ok(std::array::from_fn(|i| {
        std::array::from_fn(|j| {
            (a[(i + 1) % 3][(j + 1) % 3] * a[(i + 2) % 3][(j + 2) % 3]
                - a[(i + 1) % 3][(j + 2) % 3] * a[(i + 2) % 3][(j + 1) % 3])
                / det
        })
    }))
}

/// `max(xs)` of floats as Python's max takes it: an item replaces the one kept only when it is larger
fn max_of(xs: impl IntoIterator<Item = f64>) -> f64 {
    let mut it = xs.into_iter();
    let first = it.next().expect("max() of an empty sequence");
    it.fold(first, num::max_f)
}

fn min_of(xs: impl IntoIterator<Item = f64>) -> f64 {
    let mut it = xs.into_iter();
    let first = it.next().expect("min() of an empty sequence");
    it.fold(first, num::min_f)
}

/// The rotation of a 4x4 matrix's linear part (polar decomposition M = R P, P symmetric), or None when that part
/// is a rotation already (no scale to take out).
pub fn scale_free(m: &M4) -> Result<Option<M3>> {
    let a = linear(m);
    let off = max_of((0..3).flat_map(|i| (0..3).map(move |j| (i, j))).map(|(i, j)| {
        (num::sum_f((0..3).map(|k| a[k][i] * a[k][j])) - if i == j { 1.0 } else { 0.0 }).abs()
    }));
    if off < 1e-12 {
        return Ok(None);
    }
    let mut r = a;
    for _ in 0..100 {
        // Newton's polar iteration: R <- (R + R^-T) / 2
        let it = inverse_transpose3(&r)?;
        let nxt: M3 = std::array::from_fn(|i| std::array::from_fn(|j| 0.5 * (r[i][j] + it[i][j])));
        let step = max_of((0..3).flat_map(|i| (0..3).map(move |j| (i, j))).map(|(i, j)| (nxt[i][j] - r[i][j]).abs()));
        r = nxt;
        if step < 1e-15 {
            break;
        }
    }
    Ok(Some(r))
}

/// The 4x4 matrix with linear part `a` that maps `point` to `image`.
fn with_linear(a: &M3, point: [Num; 3], image: [Num; 3]) -> M4 {
    let off: [Num; 3] = std::array::from_fn(|i| image[i] - num::sum((0..3).map(|k| a[i][k] * point[k])));
    [
        [f(a[0][0]), f(a[0][1]), f(a[0][2]), off[0]],
        [f(a[1][0]), f(a[1][1]), f(a[1][2]), off[1]],
        [f(a[2][0]), f(a[2][1]), f(a[2][2]), off[2]],
        [f(0.0), f(0.0), f(0.0), f(1.0)],
    ]
}

/// The bone's transform from its parent's and its local one (`local_matrix`): parent * local, or for a bone that
/// does not inherit scale the same centre with the parent's rotation in place of its linear part (measured in Daz
/// Studio 6.26 on Genesis 9, 2026-12-06: within 2.7e-5 cm with scaled parents, full inheritance up to 17.7 cm off).
fn compose(bone: &Bone, parent: &M4, local: &M4, center: Option<[Num; 3]>) -> Result<M4> {
    let full = mat_mul(parent, local);
    if bone.inherits_scale {
        return Ok(full);
    }
    let Some(rot) = scale_free(parent)? else { return Ok(full) };
    let c = match center {
        Some(c) => c,
        None => bone.center()?,
    };
    let lin = linear(local);
    let a: M3 = std::array::from_fn(|i| std::array::from_fn(|j| num::sum_f((0..3).map(|k| rot[i][k] * lin[k][j]))));
    Ok(with_linear(&a, c, transform_point(&full, c)))
}

/// `{p["bone"]: p for p in pose}`
fn by_bone(pose: &[BonePose]) -> Result<ByName<&BonePose>> {
    let mut out = ByName::default();
    for p in pose {
        out.insert(p.bone()?, p);
    }
    Ok(out)
}

/// Bone name -> posed rest-to-world matrix computed from the channels. `skeleton` lists parents first; `centers`
/// (bone name -> centre) replaces `Bone.center` where sliders moved it (`current_centers`); `object` (None: the
/// identity) is the figure's world matrix.
pub fn world_matrices(
    skeleton: &[Bone],
    pose: &[BonePose],
    object: Option<&M4>,
    centers: &dyn Fn(&str) -> Option<[Num; 3]>,
) -> Result<ByName<M4>> {
    let by = by_bone(pose)?;
    let mut out: ByName<M4> = ByName::default();
    for bone in skeleton {
        let parent = match bone.parent()? {
            Some(p) => *out.at(p)?,
            None => IDENTITY,
        };
        let name = bone.name()?;
        let c = centers(name);
        let local = local_matrix(bone, by.at(name)?, c)?;
        let m = compose(bone, &parent, &local, c)?;
        out.insert(name, m);
    }
    if let Some(obj) = object {
        for (_, m) in out.items.iter_mut() {
            *m = mat_mul(obj, m);
        }
    }
    Ok(out)
}

/// Inverse of `compose`: the local transform (`local_matrix` with `Bone.center`) that puts the bone at `world`.
fn local_from_world(bone: &Bone, parent: &M4, world: &M4) -> Result<M4> {
    let rot = if bone.inherits_scale { None } else { scale_free(parent)? };
    let Some(rot) = rot else { return Ok(mat_mul(&nums4(&mat_inverse(parent)?), world)) };
    let c = bone.center()?;
    let moved = transform_point(&nums4(&mat_inverse(parent)?), transform_point(world, c)); // center + translation
    let w = linear(world);
    let a: M3 = std::array::from_fn(|i| std::array::from_fn(|j| num::sum_f((0..3).map(|k| rot[k][i] * w[k][j]))));
    Ok(with_linear(&a, c, moved))
}

/// `"xyz".index(axis)`
pub fn axis_index(axis: &Value) -> Result<usize> {
    match axis {
        Value::Str(s) => "xyz".find(s.as_str()).ok_or_else(|| Error::Value("substring not found".into())),
        v => Err(Error::Type(format!("must be str, not {}", v.type_name()))),
    }
}

/// Bone name -> joint centre (`point` "end": bone end) as `values` (control id -> value) put it, for the bones of
/// `driven_pivots` (spec/FORMAT.md "Sliders"); other bones keep `Bone.center` (`Bone.end`). Ends move no vertex.
pub fn current_centers(
    skeleton: &[Bone],
    driven_pivots: &[Value],
    values: &dyn Fn(&Value) -> Result<f64>,
    point: &str,
) -> Result<ByName<Vec<f64>>> {
    let mut by_name: ByName<&Bone> = ByName::default();
    for b in skeleton {
        by_name.insert(b.name()?, b);
    }
    let mut out: ByName<Vec<f64>> = ByName::default();
    for p in driven_pivots {
        let wanted = match p.get("point") {
            None => point == "center",
            Some(Value::Str(s)) => s == point,
            Some(_) => false,
        };
        if !wanted {
            continue;
        }
        let bone = name_of(field(p, "bone")?);
        // `out.setdefault(p["bone"], [...])` reads the default every time
        let b = by_name.at(&bone)?;
        let start = match point {
            "center" => b.center()?,
            "end" => b.end()?,
            other => return Err(Error::Key(other.to_string())),
        };
        if out.get(&bone).is_none() {
            out.insert(&bone, start.map(Num::f).to_vec());
        }
        // `c["xyz".index(axis)] = float(values[control])`: the value first
        let v = values(field(p, "control")?)?;
        let k = axis_index(field(p, "axis")?)?;
        let c = out.get_mut(&bone).expect("set above");
        *c.get_mut(k).ok_or_else(|| Error::Index("list assignment index out of range".into()))? = v;
    }
    Ok(out)
}

/// The channels of one bone: `BonePose` fields without `bone` and `world_matrix` (`general_scale` is 1)
#[derive(Clone, Debug)]
pub struct Channels {
    pub rotation: Vec<f64>,
    pub translation: [f64; 3],
    pub scale: [f64; 3],
}

/// Drop float noise around round values (0, 1) so written presets stay readable.
fn clean(v: Num) -> Result<f64> {
    let x = v.f();
    if x.is_nan() {
        return Err(Error::Value("cannot convert float NaN to integer".into()));
    }
    if x.is_infinite() {
        return Err(Error::Overflow("cannot convert float infinity to integer".into()));
    }
    let r = x.round_ties_even() + 0.0; // round() gives an int: -0.4 rounds to 0, never -0
    Ok(if (x - r).abs() < 1e-9 { r } else { x })
}

/// Inverse of `local_matrix`: the channels of one bone.
///
/// The translation is where the joint centre moved; the scale is per axis of the bone orientation with
/// `general_scale` 1. ValueError for mirrored (negative) or sheared transforms that channels cannot hold. A rotation
/// has two channel triples: without `near` the one with the middle angle within [-90, 90], with `near` (rotation
/// channels) the one Blender's drivers read for a bone whose Euler channels are `near` (`rotation::channels_near`).
pub fn channels_from_local(bone: &Bone, local: &M4, near: Option<[Num; 3]>) -> Result<Channels> {
    let c = bone.center()?;
    let moved = transform_point(local, c);
    let t: [Num; 3] = std::array::from_fn(|i| moved[i] - c[i]);
    let o = axes::quat_to_matrix(bone.orientation()?);
    // K = O^-1 M O = R S with S diagonal: column norms of K are the scales
    let mut k = [[Num::Int(0); 3]; 3];
    for (i, row) in k.iter_mut().enumerate() {
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = num::sum((0..3).flat_map(|a| (0..3).map(move |b| (a, b))).map(|(a, b)| o[a][i] * local[a][b] * o[b][j]));
        }
    }
    let mut s = [0.0f64; 3];
    for (j, slot) in s.iter_mut().enumerate() {
        let squares = (0..3).map(|i| num::pow(k[i][j], Num::Int(2))).collect::<Result<Vec<_>>>()?;
        *slot = num::sqrt(num::sum(squares).f())?;
    }
    if min_of(s) < 1e-12 {
        return Err(Error::Value(format!("{}: zero scale", bone.name()?)));
    }
    let r: M3 = std::array::from_fn(|i| std::array::from_fn(|j| k[i][j].f() / s[j]));
    let det = det3(&r);
    let shear = max_of([(0, 1), (0, 2), (1, 2)].map(|(i, j)| num::sum_f((0..3).map(|a| r[a][i] * r[a][j])).abs()));
    if det < 0.0 || shear > 1e-4 {
        return Err(Error::Value(format!(
            "{}: the transform is mirrored or sheared; Daz channels cannot hold it",
            bone.name()?
        )));
    }
    let rot: Vec<Num> = match near {
        None => rotation::channels_from_matrix(&r, bone.order()?).map(Float).to_vec(),
        Some(near) => rotation::channels_near(&r, bone.order()?, near)?,
    };
    Ok(Channels {
        rotation: rot.into_iter().map(clean).collect::<Result<_>>()?,
        translation: [clean(t[0])?, clean(t[1])?, clean(t[2])?],
        scale: [clean(Float(s[0]))?, clean(Float(s[1]))?, clean(Float(s[2]))?],
    })
}

/// Bone name -> channels (see `channels_from_local`) that reproduce rest-to-world matrices; bones missing from
/// `world_by_bone` keep their rest transform. `skeleton` lists parents first. `near`: bone name -> rotation channels
/// to pick each rotation's solution by (see `channels_from_local`).
pub fn channels_from_world(
    skeleton: &[Bone],
    world_by_bone: &dyn Fn(&str) -> Option<M4>,
    object: Option<&M4>,
    near: &dyn Fn(&str) -> Option<[Num; 3]>,
) -> Result<ByName<Channels>> {
    let mut out = ByName::default();
    let mut world: ByName<M4> = ByName::default();
    let to_figure = match object {
        Some(m) => Some(nums4(&mat_inverse(m)?)),
        None => None,
    };
    for bone in skeleton {
        let parent = match bone.parent()? {
            Some(p) => *world.at(p)?,
            None => IDENTITY,
        };
        let name = bone.name()?;
        let w = match (world_by_bone(name), &to_figure) {
            (Some(w), Some(t)) => mat_mul(t, &w),
            (Some(w), None) => w,
            (None, _) => compose(bone, &parent, &IDENTITY, None)?,
        };
        world.insert(name, w);
        out.insert(name, channels_from_local(bone, &local_from_world(bone, &parent, &w)?, near(name))?);
    }
    Ok(out)
}

/// Bone name -> largest distance (cm) between the channel model and `BonePose.world_matrix`, at the bone's center
/// and end. Small values mean the channels alone reproduce Daz's pose. `centers`: see `world_matrices`.
pub fn deviation(
    skeleton: &[Bone],
    pose: &[BonePose],
    object: Option<&M4>,
    centers: &dyn Fn(&str) -> Option<[Num; 3]>,
) -> Result<ByName<Num>> {
    let model = world_matrices(skeleton, pose, object, centers)?;
    let by = by_bone(pose)?;
    let mut out = ByName::default();
    for bone in skeleton {
        let name = bone.name()?;
        let a = model.at(name)?;
        let b = by.at(name)?.world_matrix()?;
        let mut worst = Float(0.0);
        for p in [bone.center()?, bone.end()?] {
            let (pa, pb) = (transform_point(a, p), transform_point(&b, p));
            let mut far = (pa[0] - pb[0]).abs();
            for i in 1..3 {
                far = num::max(far, (pa[i] - pb[i]).abs());
            }
            worst = num::max(worst, far);
        }
        out.insert(name, worst);
    }
    Ok(out)
}
