// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz and Blender axes (was tests/test_axes.py).

mod common;

use common::*;
use dbb_format::axes as A;
use dbb_format::num::Num;

fn rows3(m: &[[Num; 4]; 4]) -> [[Num; 4]; 3] {
    [m[0], m[1], m[2]]
}

#[test]
fn known_values() {
    // Daz up (+Y) is Blender up (+Z); a Daz figure faces +Z, a Blender one faces -Y
    close_n(&A::point_to_blender(i([0, 100, 0])), &i([0, 0, 1]), 1e-9);
    close_n(&A::point_to_blender(i([0, 0, 100])), &i([0, -1, 0]), 1e-9);
    close_n(&A::point_to_blender(i([100, 0, 0])), &i([1, 0, 0]), 1e-9);
    close_n(&A::point_to_blender(i([1, 2, 3])), &f([0.01, -0.03, 0.02]), 1e-9);
    // ints stay ints where Python kept them
    assert_eq!(A::vector_to_blender(i([1, 2, 3])), i([1, -3, 2]));
}

#[test]
fn round_trips() {
    let mut rng = Rng::new(20261204);
    for _ in 0..100 {
        let p = f(rng.floats(-200.0, 200.0));
        close_n(&A::point_to_daz(A::point_to_blender(p)), &p, 1e-9);
        close_n(&A::vector_to_daz(A::vector_to_blender(p)), &p, 1e-9);
        let q = unit_quat(&mut rng);
        close_n(&A::quat_to_daz(A::quat_to_blender(q)), &q, 1e-9);
    }
}

#[test]
fn quaternion_matches_matrix_conversion() {
    let mut rng = Rng::new(2);
    for _ in 0..50 {
        let q = unit_quat(&mut rng);
        let via_quat = A::quat_to_matrix(A::quat_to_blender(q));
        let via_matrix = A::matrix_to_blender(&rows3(&A::quat_to_matrix(q)));
        close_rows(&via_quat, &via_matrix, 1e-9);
    }
}

#[test]
fn matrix_conversion_commutes_with_points() {
    let mut rng = Rng::new(3);
    for _ in 0..50 {
        let mut m = rows3(&A::quat_to_matrix(unit_quat(&mut rng)));
        for k in 0..3 {
            m[k][3] = Num::Float(rng.uniform(-100.0, 100.0));
            m[k][k] = m[k][k] * rng.uniform(0.5, 2.0);
        }
        let p = f(rng.floats(-50.0, 50.0));
        let in_daz = A::point_to_blender(A::transform_point(&m, p));
        let in_blender = A::transform_point(&rows3(&A::matrix_to_blender(&m)), A::point_to_blender(p));
        close_n(&in_daz, &in_blender, 1e-9);
        let back = A::matrix_to_daz(&rows3(&A::matrix_to_blender(&m)));
        close_rows(&rows3(&back), &m, 1e-9);
    }
}

#[test]
fn handedness_kept() {
    // the axis change is a proper rotation: a right-handed basis stays right-handed
    let [x, y, z] = [i([1, 0, 0]), i([0, 1, 0]), i([0, 0, 1])].map(A::vector_to_blender);
    let cross = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]];
    close_n(&cross, &z, 1e-12);
}

#[test]
fn flat_points_are_exact() {
    // plan item 15.2: points_to_blender_flat gives the doubles of point_to_blender, bit for bit
    let mut rng = Rng::new(1502);
    let mut points: Vec<[Num; 3]> = (0..2000).map(|_| f(rng.floats(-200.0, 200.0))).collect();
    points.push(f([0.0, -0.0, 1e-30]));
    points.push(f([123456.789, -1e-7, 3.0]));
    let old: Vec<u64> = points.iter().flat_map(|&p| A::point_to_blender(p)).map(|n| n.f().to_bits()).collect();
    let flat: Vec<u64> = A::points_to_blender_flat(&points).iter().map(|x| x.to_bits()).collect();
    assert_eq!(flat, old);
}
