// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz rotation semantics on hand-made cases. (was tests/test_rotation.py)

mod common;

use common::*;
use dbb_format::axes as A;
use dbb_format::num::{self, Int, Num};
use dbb_format::rotation::{self as R, Order};

/// A rotation order string as the binding parses it (it raises ValueError where this is None)
fn order(s: &str) -> Order {
    Order::parse(s).unwrap_or_else(|| panic!("unknown rotation order {s:?}"))
}

/// The test's `_matrix`: axes.quat_to_matrix(channel_rotation(channels, order)), its 3x3 rotation part as the floats
/// the binding reads of a matrix (the tests only compare and decompose that part)
fn matrix(channels: &[Num], o: &str) -> [[f64; 3]; 3] {
    let m = A::quat_to_matrix(R::channel_rotation(channels, order(o)).unwrap());
    std::array::from_fn(|r| std::array::from_fn(|c| m[r][c].f()))
}

fn matrix_f(channels: [f64; 3], o: &str) -> [[f64; 3]; 3] {
    matrix(&f(channels), o)
}

/// `assertVec(a[i][:3], b[i][:3], tol)` for i in range(3)
#[track_caller]
fn same_rotation(a: &[[f64; 3]; 3], b: &[[f64; 3]; 3], tol: f64) {
    for r in 0..3 {
        close(&a[r], &b[r], tol);
    }
}

#[test]
fn single_axis_is_right_handed() {
    let q = R::channel_rotation(&i([0, 0, 90]), order("XYZ")).unwrap();
    close_n(&R::rotate_vector(q, i([1, 0, 0])), &i([0, 1, 0]), 1e-9);
    let q = R::channel_rotation(&i([90, 0, 0]), order("YZX")).unwrap();
    close_n(&R::rotate_vector(q, i([0, 1, 0])), &i([0, 0, 1]), 1e-9);
}

#[test]
fn first_axis_of_order_applies_first() {
    // XYZ: X first: (0,1,0) -X90-> (0,0,1) -Y90-> (1,0,0)
    let q = R::channel_rotation(&i([90, 90, 0]), order("XYZ")).unwrap();
    close_n(&R::rotate_vector(q, i([0, 1, 0])), &i([1, 0, 0]), 1e-9);
    // YXZ: Y first: (0,1,0) -Y90-> (0,1,0) -X90-> (0,0,1)
    let q = R::channel_rotation(&i([90, 90, 0]), order("YXZ")).unwrap();
    close_n(&R::rotate_vector(q, i([0, 1, 0])), &i([0, 0, 1]), 1e-9);
}

#[test]
fn orientation_conjugates_the_axes() {
    // orientation turns the bone's local X onto world Y (90 degrees about Z)
    let o = R::axis_angle_quat(2, Int(90)).unwrap();
    let q = R::local_rotation(&i([90, 0, 0]), order("XYZ"), o).unwrap();
    // a 90 degree turn about the bone's X is a 90 degree turn about world Y
    close_n(&R::rotate_vector(q, i([0, 0, 1])), &i([1, 0, 0]), 1e-9);
    close_n(&R::rotate_vector(q, i([0, 1, 0])), &i([0, 1, 0]), 1e-9);
}

#[test]
fn daz_quaternion_is_conjugate() {
    let q = R::axis_angle_quat(1, Int(30)).unwrap();
    assert_eq!(R::quat_from_daz(q), [q[0], -q[1], -q[2], -q[3]]);
    assert_eq!(R::quat_to_daz(R::quat_from_daz(q)), q);
}

#[test]
fn unknown_order() {
    // channel_rotation((0, 0, 0), "XXY") raised ValueError: the order does not parse
    assert_eq!(Order::parse("XXY"), None);
}

#[test]
fn unit_length() {
    let q = R::local_rotation(&i([12, -40, 77]), order("ZXY"), R::axis_angle_quat(0, Int(33)).unwrap()).unwrap();
    let n = num::sqrt(num::sum(q.iter().map(|&c| c * c)).f()).unwrap();
    assert!((n - 1.0).abs() <= 1e-12, "{n}");
}

#[test]
fn channels_from_matrix_round_trip_every_order() {
    let cases = [
        [10.0, -20.0, 35.0],
        [-170.0, 80.0, 120.0],
        [0.0, 0.0, 0.0],
        [45.0, -89.0, -45.0],
        [179.0, 5.0, -179.0],
    ];
    for o in R::ORDERS {
        for ch in cases {
            let got = R::channels_from_matrix(&matrix_f(ch, o), order(o));
            let mid = order(o).0[1];
            if ch[mid].abs() < 90.0 {
                // unique solution: the same channels come back
                close(&got, &ch, 1e-9);
            }
            // always: the channels rebuild the same rotation
            same_rotation(&matrix_f(got, o), &matrix_f(ch, o), 1e-12);
        }
    }
}

#[test]
fn channels_from_matrix_gimbal_lock() {
    for o in R::ORDERS {
        let [first, middle, last] = order(o).0;
        for mid in [90.0, -90.0] {
            let mut ch = [0.0; 3];
            ch[first] = 30.0;
            ch[middle] = mid;
            ch[last] = 20.0;
            let got = R::channels_from_matrix(&matrix_f(ch, o), order(o));
            same_rotation(&matrix_f(got, o), &matrix_f(ch, o), 1e-6);
            assert_eq!(got[last], 0.0, "{o} {mid} {got:?}");
        }
    }
}

#[test]
fn channels_from_matrix_near_gimbal_lock_keeps_the_noise_small() {
    // A matrix read from a pose carries float noise (Blender evaluates in single precision). Near a middle angle
    // of +-90 degrees the channels must still rebuild it to about the size of that noise: plan item 17.4's 9.1
    // rerun, rigify-14, l_upperarm at 89.88 degrees, came to Daz 0.005 degrees off when the middle angle was
    // asin(s), which multiplies the noise by 1/cos(b) (about 500 there).
    let mut rng = Rng::new(17);
    let mut worst = 0.0;
    for o in R::ORDERS {
        let [first, middle, last] = order(o).0;
        for mid in [89.9, -89.878, 89.99] {
            for _ in 0..10 {
                let mut ch = [0.0; 3];
                ch[first] = rng.uniform(-40.0, 40.0);
                ch[middle] = mid;
                ch[last] = rng.uniform(-40.0, 40.0);
                let mut m = matrix_f(ch, o);
                for row in m.iter_mut() {
                    for x in row.iter_mut() {
                        *x += rng.uniform(-1e-7, 1e-7);
                    }
                }
                let back = matrix_f(R::channels_from_matrix(&m, order(o)), o);
                let largest = (0..9).map(|k| (back[k / 3][k % 3] - m[k / 3][k % 3]).abs()).reduce(num::max_f).unwrap();
                worst = num::max_f(worst, largest);
            }
        }
    }
    assert!(worst < 1e-6, "{worst}");
}

#[test]
fn channels_from_matrix_wrong_order_does_not_round_trip() {
    // negative control: decomposing with another order gives other channels
    let ch = [10.0, -20.0, 35.0];
    let got = R::channels_from_matrix(&matrix_f(ch, "YZX"), order("XYZ"));
    let largest = got.iter().zip(&ch).map(|(x, y)| (x - y).abs()).reduce(num::max_f).unwrap();
    assert!(largest > 1.0, "{got:?}");
}

#[test]
fn channels_from_matrix_unknown_order() {
    // channels_from_matrix(<a matrix>, "XYY") raised ValueError: the order does not parse
    assert_eq!(Order::parse("XYY"), None);
}

#[test]
fn euler_solutions_are_the_same_rotation() {
    for o in R::ORDERS {
        for ch in [[10.0, -20.0, 35.0], [-170.0, 80.0, 120.0], [45.0, -60.0, -45.0]] {
            let m = matrix_f(ch, o);
            let (first, other) = R::euler_solutions(&m, order(o));
            let mid = order(o).0[1];
            assert!(other[mid].abs() > 90.0, "{o} {ch:?} {other:?}");
            for sol in [first, other] {
                same_rotation(&matrix_f(sol, o), &m, 1e-12);
            }
        }
    }
}

#[test]
fn channels_near_keeps_a_middle_angle_past_90() {
    // Genesis 9's upper arm bends to Y -110 (its middle axis): the posed channels come back, not the other triple
    for (o, ch) in [("XYZ", [20.0, -110.0, 30.0]), ("YZX", [35.0, 15.0, 100.0])] {
        let m = matrix_f(ch, o);
        close(&fs(&R::channels_near(&m, order(o), f(ch)).unwrap()), &ch, 1e-9);
        // negative control: without the hint the middle angle is folded back below 90
        assert!(R::channels_from_matrix(&m, order(o))[order(o).0[1]].abs() < 90.0);
    }
}

#[test]
fn channels_near_picks_the_closer_solution() {
    // a rotation whose other solution is closer to 0 in sum (Blender's choice for a bone at rest channels)
    let m = matrix_f([68.0, 30.0, 110.0], "YZX");
    let (first, _other) = R::euler_solutions(&m, order("YZX"));
    let got = R::channels_near(&m, order("YZX"), f([0.0, 0.0, 0.0])).unwrap();
    close(&fs(&got), &[68.0, 30.0, 110.0], 1e-9);
    assert!(first[2].abs() < 90.0, "{first:?}");
    let first_size = num::sum_f(first.iter().map(|v| v.abs()));
    let got_size = num::sum(got.iter().map(|v| v.abs())).f();
    assert!(first_size > got_size, "{first_size} {got_size}");
}

#[test]
fn compatible_euler_whole_turns() {
    let e = R::compatible_euler(&f([-175.0, 0.0, 0.0]), f([170.0, 0.0, 0.0])).unwrap();
    close_n(&e, &f([185.0, 0.0, 0.0]), 1e-9);
    let e = R::compatible_euler(&f([30.0, 725.0, -10.0]), f([0.0, 0.0, 0.0])).unwrap();
    close_n(&e, &f([30.0, 5.0, -10.0]), 1e-9);
    // unwrap near the reference: a channel kept past 180 when the bone's own channel is there
    let m = matrix_f([0.0, 0.0, 190.0], "XYZ");
    close_n(&R::channels_near(&m, order("XYZ"), f([0.0, 0.0, 185.0])).unwrap(), &f([0.0, 0.0, 190.0]), 1e-9);
}
