// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz Studio rotation semantics in standard math (Hamilton quaternions [w, x, y, z], column vectors).
//!
//! Measured in Daz Studio 6.26 (docs/ai/agents/platform-facts.md "Daz Script", rotations):
//!
//! - A DzQuat rotates vectors as q* v q: it is the conjugate of the Hamilton quaternion for the same rotation.
//!   `quat_from_daz` converts; DzMatrix3 from getWSTransform() already acts on column vectors.
//! - A bone's local rotation from its rotation channels (degrees) is O * R * O^-1, where O is the bone orientation
//!   (Hamilton) and R applies the axis rotations in the order of `rotation_order`, first letter first:
//!   for "YZX", R = Rx(x) * Rz(z) * Ry(y).
//! - World rotation = parent world rotation * local rotation.

use crate::num::{self, Float, Num};
use crate::{Error, Result};

pub type Quat = [Num; 4];

pub const ORDERS: [&str; 6] = ["XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"];
pub const AXES: [(&str, [f64; 3]); 3] = [("X", [1.0, 0.0, 0.0]), ("Y", [0.0, 1.0, 0.0]), ("Z", [0.0, 0.0, 1.0])];

/// A rotation order of `ORDERS`: its axes, first applied first (0 = X)
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Order(pub [usize; 3]);

impl Order {
    pub fn parse(order: &str) -> Option<Order> {
        if !ORDERS.contains(&order) {
            return None;
        }
        let b = order.as_bytes();
        Some(Order([0, 1, 2].map(|i| (b[i] - b'X') as usize)))
    }
}

pub fn quat_mul([aw, ax, ay, az]: Quat, [bw, bx, by, bz]: Quat) -> Quat {
    [
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ]
}

pub fn quat_conj([w, x, y, z]: Quat) -> Quat {
    [w, -x, -y, -z]
}

/// DzQuat [w, x, y, z] as Daz reports it -> Hamilton quaternion of the same rotation.
pub fn quat_from_daz(q: Quat) -> Quat {
    quat_conj(q)
}

/// axis 0, 1, 2 = X, Y, Z
pub fn axis_angle_quat(axis: usize, degrees: Num) -> Result<Quat> {
    let h = num::radians(degrees.f()) / 2.0;
    let s = num::sin(h)?;
    let [x, y, z] = AXES[axis].1;
    Ok([Float(num::cos(h)?), Float(x * s), Float(y * s), Float(z * s)])
}

/// Rotate a vector by a Hamilton quaternion (q v q*).
pub fn rotate_vector(q: Quat, [x, y, z]: [Num; 3]) -> [Num; 3] {
    let r = quat_mul(quat_mul(q, [Float(0.0), x, y, z]), quat_conj(q));
    [r[1], r[2], r[3]]
}

/// R from rotation channels (x, y, z degrees; Python's zip: the ones given): the first axis of `order` is applied
/// first. A KeyError names an axis of the order without a channel.
pub fn channel_rotation(channels: &[Num], order: Order) -> Result<Quat> {
    let mut r = [Float(1.0), Float(0.0), Float(0.0), Float(0.0)];
    for axis in order.0 {
        let Some(&value) = channels.get(axis) else {
            return Err(Error::Key(AXES[axis].0.into()));
        };
        r = quat_mul(axis_angle_quat(axis, value)?, r);
    }
    Ok(r)
}

/// Local rotation (Hamilton) of a bone from its channels; `orientation` is Hamilton (Bone.orientation).
pub fn local_rotation(channels: &[Num], order: Order, orientation: Quat) -> Result<Quat> {
    let r = channel_rotation(channels, order)?;
    Ok(quat_mul(quat_mul(orientation, r), quat_conj(orientation)))
}

/// Inverse of `channel_rotation`: rotation channels (x, y, z degrees) of a 3x3 rotation matrix (rows of a
/// column-vector matrix).
///
/// With order "ijk" the matrix is R = Rk * Rj * Ri. The middle angle is kept within [-90, 90]; at +-90 degrees
/// (gimbal lock) the last axis gets 0 and the first axis takes the whole remaining rotation.
pub fn channels_from_matrix(r: &[[f64; 3]; 3], order: Order) -> [f64; 3] {
    let [i, j, k] = order.0;
    let e = if (j as i64 - i as i64).rem_euclid(3) == 1 { 1.0 } else { -1.0 }; // +1 for cyclic orders
    let s = -e * r[k][i];
    // Near +-90 degrees a matrix's float noise must not grow (plan item 17.4's 9.1 rerun: l_upperarm at 89.88 degrees
    // came to Daz 0.005 degrees off; test_rotation). So the middle angle is atan2 with cos(b) from the same row, not
    // asin(s), which multiplies the noise by 1/cos(b); and the last angle comes from full-size elements given the
    // first (Eigen's EulerAngles), not from elements scaled by cos(b) like the first, so it takes up the first one's
    // noise instead of adding its own. Gimbal lock is told by cos(b), not by s: noise takes s past 1 at 89.99 degrees,
    // and the branch below assumes b is +-90 (an error about cos(b), here at most 1e-6, as Blender's 16 FLT_EPSILON).
    let cy = num::hypot(&[r[k][j], r[k][k]]);
    let b = num::atan2(s, cy);
    let (a, c);
    if cy > 1e-6 {
        a = num::atan2(e * r[k][j], r[k][k]);
        let (sa, ca) = (num::sin(a).unwrap_or(f64::NAN), num::cos(a).unwrap_or(f64::NAN));
        c = num::atan2(sa * r[i][k] - e * ca * r[i][j], ca * r[j][j] - e * sa * r[j][k]);
    } else {
        a = num::atan2(-e * r[j][k], r[j][j]);
        c = 0.0;
    }
    let mut values = [0.0; 3];
    values[i] = a;
    values[j] = b;
    values[k] = c;
    values.map(num::degrees)
}

fn wrap(deg: f64) -> f64 {
    num::fmod(deg + 180.0, 360.0).expect("360 is not 0") - 180.0
}

/// Both channel triples of a rotation matrix: `channels_from_matrix`'s (middle angle within [-90, 90]) and the other
/// one (first and last angle turned half a turn, middle angle 180 - b).
pub fn euler_solutions(r: &[[f64; 3]; 3], order: Order) -> ([f64; 3], [f64; 3]) {
    let first = channels_from_matrix(r, order);
    let [i, j, k] = order.0;
    let mut other = [0.0; 3];
    other[i] = wrap(first[i] + 180.0);
    other[j] = wrap(180.0 - first[j]);
    other[k] = wrap(first[k] + 180.0);
    (first, other)
}

/// Blender's `compatible_eul` in degrees (since Blender 3.6, !104856: half-turn thresholds): `eul` shifted by whole
/// turns toward `old`. `eul` keeps any items past the third, as Python's `tuple(eul)` did.
pub fn compatible_euler(eul: &[Num], old: [Num; 3]) -> Result<Vec<Num>> {
    let mut eul = eul.to_vec();
    if eul.len() < 3 {
        return Err(Error::Index("list index out of range".into()));
    }
    let mut d = [Num::Float(0.0); 3];
    for i in 0..3 {
        d[i] = eul[i] - old[i];
        if d[i] > 180.0 {
            eul[i] = eul[i] - num::floor(d[i].f() / 360.0 + 0.5)? * 360.0;
        } else if d[i] < -180.0 {
            eul[i] = eul[i] + num::floor(-d[i].f() / 360.0 + 0.5)? * 360.0;
        }
        d[i] = eul[i] - old[i];
    }
    for i in 0..3 {
        let (j, k) = ((i + 1) % 3, (i + 2) % 3);
        if d[i].abs() > 180.0 && d[j].abs() < 90.0 && d[k].abs() < 90.0 {
            eul[i] = eul[i] + if d[i] > 0.0 { -360.0 } else { 360.0 };
        }
    }
    Ok(eul)
}

/// The cosine of the middle angle under which single precision matrices leave the first and the last angle apart by
/// hundredths of a degree and more: 0.01 degrees from 90
const LOCKED: f64 = 2e-4;

/// The channels of `r` that Blender's drivers read for a bone whose own Euler channels are `near` (driver variables
/// with rotation mode Auto): of the two solutions the one with the smaller sum of absolute angles (a tie keeps the
/// first, Blender's `mat3_normalized_to_eulO`), shifted by whole turns toward `near` (`compatible_euler`). Measured in
/// Blender 5.2.5 and 5.3.0 against 600 bones turned by a constraint away from their own channels
/// (tests/blender/test_driver_euler.py). With the middle angle at 90 degrees the first and the last turn about one axis,
/// and the matrix only holds what they add up to: there the first stays as in `near`, where Blender makes the last 0.
pub fn channels_near(r: &[[f64; 3]; 3], order: Order, near: [Num; 3]) -> Result<Vec<Num>> {
    let (first, other) = euler_solutions(r, order);
    let size = |v: &[f64; 3]| num::sum_f(v.iter().map(|x| x.abs()));
    let mut best = if size(&first) > size(&other) { other } else { first };
    let [i, j, k] = order.0;
    if best[j].to_radians().cos().abs() < LOCKED {
        let sign = if (i + 1) % 3 == j { best[j].signum() } else { -best[j].signum() };
        let first = near[i].f();
        best[k] = wrap(best[k] + sign * (first - best[i]));
        best[i] = first;
    }
    compatible_euler(&best.map(Float), near)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::axes;
    use crate::num::Int;

    fn close(a: &[Num], b: &[f64], tol: f64) -> bool {
        a.iter().zip(b).all(|(x, y)| (x.f() - y).abs() <= tol)
    }

    fn matrix(ch: [f64; 3], order: &str) -> [[f64; 3]; 3] {
        let m = axes::quat_to_matrix(channel_rotation(&ch.map(Float), Order::parse(order).unwrap()).unwrap());
        std::array::from_fn(|i| std::array::from_fn(|j| m[i][j].f()))
    }

    #[test]
    fn single_axes_and_orders() {
        let xyz = Order::parse("XYZ").unwrap();
        let q = channel_rotation(&[Int(0), Int(0), Int(90)], xyz).unwrap();
        assert!(close(&rotate_vector(q, [Int(1), Int(0), Int(0)]), &[0.0, 1.0, 0.0], 1e-9));
        let q = channel_rotation(&[Int(90), Int(90), Int(0)], xyz).unwrap();
        assert!(close(&rotate_vector(q, [Int(0), Int(1), Int(0)]), &[1.0, 0.0, 0.0], 1e-9));
        assert!(Order::parse("XXY").is_none());
        assert!(matches!(channel_rotation(&[Int(1), Int(2)], xyz), Err(Error::Key(k)) if k == "Z"));
        let o = axis_angle_quat(2, Int(90)).unwrap();
        let q = local_rotation(&[Int(90), Int(0), Int(0)], xyz, o).unwrap();
        assert!(close(&rotate_vector(q, [Int(0), Int(0), Int(1)]), &[1.0, 0.0, 0.0], 1e-9));
    }

    #[test]
    fn a_middle_angle_of_90_degrees_keeps_the_first_channel() {
        // single precision, as Blender's matrices are: at 90 degrees the first and the last angle add up to one turn, and
        // only the bone's own channels tell them apart (Genesis 8's Bend bones have the first one locked)
        let single = |m: [[f64; 3]; 3]| m.map(|r| r.map(|x| f64::from(x as f32)));
        for order in ORDERS {
            let o = Order::parse(order).unwrap();
            let [i, j, k] = o.0;
            for middle in [-90.0, 90.0, 89.999, -90.004, 89.9, 60.0] {
                let mut ch = [0.0; 3];
                (ch[i], ch[j], ch[k]) = (-15.0, middle, 30.0);
                let got = channels_near(&single(matrix(ch, order)), o, ch.map(Float)).unwrap();
                assert!(close(&got, &ch, 0.02), "{order} {middle} {got:?}");
            }
        }
    }

    #[test]
    fn matrices_round_trip() {
        for order in ORDERS {
            let o = Order::parse(order).unwrap();
            for ch in [[10.0, -20.0, 35.0], [45.0, -60.0, -45.0]] {
                let got = channels_from_matrix(&matrix(ch, order), o);
                assert!(close(&got.map(Float), &ch, 1e-9), "{order} {got:?}");
                let (_, other) = euler_solutions(&matrix(ch, order), o);
                let back = matrix(other, order);
                let m = matrix(ch, order);
                assert!((0..3).all(|i| close(&back[i].map(Float), &m[i], 1e-12)));
            }
        }
        let got = channels_near(&matrix([0.0, 0.0, 190.0], "XYZ"), Order::parse("XYZ").unwrap(), [Int(0), Int(0), Int(185)]);
        assert!(close(&got.unwrap(), &[0.0, 0.0, 190.0], 1e-9));
        let e = compatible_euler(&[Int(30), Float(725.0), Int(-10)], [Int(0), Int(0), Int(0)]).unwrap();
        assert!(matches!(e[..], [Int(30), Float(x), Int(-10)] if x == 5.0));
    }
}
