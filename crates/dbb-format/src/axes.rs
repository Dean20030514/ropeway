// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Conversions between Daz Studio space (cm, Y up, facing +Z) and Blender space (m, Z up, facing -Y).
//!
//! A Daz vector (x, y, z) is the Blender vector (x, -z, y); lengths are divided by 100. The axis change is the proper
//! rotation C = [[1, 0, 0], [0, 0, -1], [0, 1, 0]] (90 degrees about X), so handedness is kept.

use crate::num::{self, Num};

pub const DAZ_TO_BLENDER_SCALE: f64 = 0.01;
pub const BLENDER_TO_DAZ_SCALE: f64 = 100.0;

pub type M3 = [[f64; 3]; 3];

pub const C: M3 = [[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]];
pub const CT: M3 = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]];

/// Direction or offset without unit change (e.g. a normal).
pub fn vector_to_blender([x, y, z]: [Num; 3]) -> [Num; 3] {
    [x, -z, y]
}

pub fn vector_to_daz([x, y, z]: [Num; 3]) -> [Num; 3] {
    [x, z, -y]
}

/// Position or offset in cm to metres.
pub fn point_to_blender([x, y, z]: [Num; 3]) -> [Num; 3] {
    let s = DAZ_TO_BLENDER_SCALE;
    [x * s, -z * s, y * s]
}

pub fn point_to_daz([x, y, z]: [Num; 3]) -> [Num; 3] {
    let s = BLENDER_TO_DAZ_SCALE;
    [x * s, z * s, -y * s]
}

/// point_to_blender of every point, flattened: [x0, y0, z0, x1, ...] (the same doubles)
pub fn points_to_blender_flat(points: &[[Num; 3]]) -> Vec<f64> {
    let mut out = Vec::with_capacity(points.len() * 3);
    for p in points {
        out.extend(point_to_blender(*p).map(Num::f));
    }
    out
}

/// Quaternion [w, x, y, z]: the rotation axis changes like a vector.
pub fn quat_to_blender([w, x, y, z]: [Num; 4]) -> [Num; 4] {
    [w, x, -z, y]
}

pub fn quat_to_daz([w, x, y, z]: [Num; 4]) -> [Num; 4] {
    [w, x, z, -y]
}

/// `sum(a[i][k] * b[k][j] for k in range(3))` with Python's sum
fn mul3(a: &[[Num; 3]; 3], b: &[[Num; 3]; 3]) -> [[Num; 3]; 3] {
    std::array::from_fn(|i| std::array::from_fn(|j| num::sum((0..3).map(|k| a[i][k] * b[k][j]))))
}

fn nums(m: &M3) -> [[Num; 3]; 3] {
    m.map(|row| row.map(Num::Float))
}

fn convert_matrix(m: &[[Num; 4]; 3], c: &M3, ct: &M3, scale: f64) -> [[Num; 4]; 4] {
    let r: [[Num; 3]; 3] = std::array::from_fn(|i| std::array::from_fn(|j| m[i][j]));
    let (c, ct) = (nums(c), nums(ct));
    let r2 = mul3(&mul3(&c, &r), &ct);
    let t = [m[0][3], m[1][3], m[2][3]];
    let t2: [Num; 3] = std::array::from_fn(|i| num::sum((0..3).map(|k| c[i][k] * t[k])) * scale);
    let z = Num::Float(0.0);
    [
        [r2[0][0], r2[0][1], r2[0][2], t2[0]],
        [r2[1][0], r2[1][1], r2[1][2], t2[1]],
        [r2[2][0], r2[2][1], r2[2][2], t2[2]],
        [z, z, z, Num::Float(1.0)],
    ]
}

/// 4x4 row-major transform (column vectors) from Daz space to Blender space; reads the first three rows of `m`.
pub fn matrix_to_blender(m: &[[Num; 4]; 3]) -> [[Num; 4]; 4] {
    convert_matrix(m, &C, &CT, DAZ_TO_BLENDER_SCALE)
}

pub fn matrix_to_daz(m: &[[Num; 4]; 3]) -> [[Num; 4]; 4] {
    convert_matrix(m, &CT, &C, BLENDER_TO_DAZ_SCALE)
}

/// Apply a 4x4 row-major matrix (its first three rows) to a point.
pub fn transform_point(m: &[[Num; 4]; 3], p: [Num; 3]) -> [Num; 3] {
    std::array::from_fn(|i| m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3])
}

/// Unit quaternion [w, x, y, z] to a 4x4 rotation matrix (row-major, column vectors).
pub fn quat_to_matrix([w, x, y, z]: [Num; 4]) -> [[Num; 4]; 4] {
    let (one, two, zero) = (Num::Int(1), Num::Int(2), Num::Float(0.0));
    [
        [one - two * (y * y + z * z), two * (x * y - w * z), two * (x * z + w * y), zero],
        [two * (x * y + w * z), one - two * (x * x + z * z), two * (y * z - w * x), zero],
        [two * (x * z - w * y), two * (y * z + w * x), one - two * (x * x + y * y), zero],
        [zero, zero, zero, Num::Float(1.0)],
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::num::{Float, Int};

    fn f3(v: [f64; 3]) -> [Num; 3] {
        v.map(Float)
    }

    fn close(a: &[Num], b: &[f64]) -> bool {
        a.len() == b.len() && a.iter().zip(b).all(|(x, y)| (x.f() - y).abs() < 1e-9)
    }

    #[test]
    fn known_values() {
        assert!(close(&point_to_blender(f3([0.0, 100.0, 0.0])), &[0.0, 0.0, 1.0]));
        assert!(close(&point_to_blender(f3([0.0, 0.0, 100.0])), &[0.0, -1.0, 0.0]));
        assert!(close(&point_to_blender(f3([1.0, 2.0, 3.0])), &[0.01, -0.03, 0.02]));
        assert!(close(&vector_to_blender(f3([1.0, 2.0, 3.0])), &[1.0, -3.0, 2.0]));
        // Python's ints: -0 is 0, so the scaled value is +0.0
        let p = point_to_blender([Int(0), Int(0), Int(0)]);
        assert!(p.iter().all(|c| matches!(c, Float(x) if *x == 0.0 && x.is_sign_positive())));
        let p = point_to_blender(f3([0.0, 0.0, 0.0]));
        assert!(matches!(p[1], Float(x) if x.is_sign_negative()));
        assert!(matches!(vector_to_blender([Int(1), Int(2), Int(3)]), [Int(1), Int(-3), Int(2)]));
    }

    #[test]
    fn matrices() {
        let s = 0.5f64.sqrt();
        let q = [Float(s), Float(s), Float(0.0), Float(0.0)];
        let m = quat_to_matrix(q);
        let m3 = [m[0], m[1], m[2]];
        let via_quat = quat_to_matrix(quat_to_blender(q));
        let via_matrix = matrix_to_blender(&m3);
        for i in 0..4 {
            assert!(close(&via_quat[i], &via_matrix[i].map(Num::f)));
        }
        let back = matrix_to_daz(&[via_matrix[0], via_matrix[1], via_matrix[2]]);
        for i in 0..3 {
            assert!(close(&back[i], &m[i].map(Num::f)));
        }
        let p = transform_point(&m3, f3([1.0, 2.0, 3.0]));
        assert!(close(&p, &[1.0, -3.0, 2.0]));
    }
}
