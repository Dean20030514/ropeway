// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `facecap`: Live Link Face CSV and Face Cap TXT recordings as ARKit name curves (plan item 9.3b). The recordings
//! dbb-synth makes come from `common/samples.rs`.

mod common;

use common::*;
use dbb_format::arkit;
use dbb_format::facecap::{self as F, Capture, M};
use dbb_format::num::{Float, Num};
use dbb_format::value::Value;
use dbb_format::Error;
use std::collections::HashSet;
use std::f64::consts::PI;

/// Daz: +Z forward, +Y up, +X the figure's left
const FORWARD: [f64; 3] = [0.0, 0.0, 1.0];
const UP: [f64; 3] = [0.0, 1.0, 0.0];

/// Angle (radians) of the rotation from a to b.
fn angle_between(a: &M, b: &M) -> f64 {
    F::axis_angle(&F::matmul(b, &F::transpose(a))).unwrap().1
}

fn floats(v: &Value) -> Vec<f64> {
    v.as_list().unwrap().iter().map(|x| x.num().unwrap().f()).collect()
}

fn close(a: &[f64], b: &[f64], tol: f64) -> bool {
    a.len() == b.len() && a.iter().zip(b).all(|(x, y)| (x - y).abs() <= tol)
}

fn matrix_close(a: &M, b: &M, tol: f64) -> bool {
    a.iter().zip(b).all(|(r, s)| close(&fs(r), &fs(s), tol))
}

fn apply(m: &M, v: [f64; 3]) -> [f64; 3] {
    F::apply(m, &f(v)).map(|x| x.f())
}

fn llf(yaw: f64, pitch: f64, roll: f64) -> M {
    F::llf_rotation(Float(yaw), Float(pitch), Float(roll)).unwrap()
}

fn fc(x: f64, y: f64, z: f64) -> M {
    F::facecap_rotation(Float(x), Float(y), Float(z)).unwrap()
}

fn read(text: &str) -> Capture {
    F::read_capture(text).unwrap_or_else(|e| panic!("{e:?}"))
}

fn refused(text: &str) {
    match F::read_capture(text) {
        Err(Error::Value(_)) => {}
        other => panic!("not a ValueError: {:?}", other.map(|c| c.format)),
    }
}

/// What is wrong with the head conventions (spec/FORMAT.md "ARKit names"): Live Link Face yaw to the figure's right,
/// pitch chin up, roll top to the right; Face Cap x chin down, y to the figure's left, z top to the right
fn axis_problems(llf: &dyn Fn(f64, f64, f64) -> M, fc: &dyn Fn(f64, f64, f64) -> M) -> Vec<&'static str> {
    let mut out = Vec::new();
    let a = 20.0_f64;
    let r = a.to_radians();
    let checks: [(&str, bool); 6] = [
        ("LLF yaw", apply(&llf(r, 0.0, 0.0), FORWARD)[0] < -0.3),
        ("LLF pitch", apply(&llf(0.0, r, 0.0), FORWARD)[1] > 0.3),
        ("LLF roll", apply(&llf(0.0, 0.0, r), UP)[0] < -0.3),
        ("Face Cap x", apply(&fc(a, 0.0, 0.0), FORWARD)[1] < -0.3),
        ("Face Cap y", apply(&fc(0.0, a, 0.0), FORWARD)[0] > 0.3),
        ("Face Cap z", apply(&fc(0.0, 0.0, a), UP)[0] < -0.3),
    ];
    for (name, ok) in checks {
        if !ok {
            out.push(name);
        }
    }
    out
}

fn names(cap: &Capture) -> HashSet<&str> {
    cap.names.iter().map(|(n, _)| *n).collect()
}

fn curve<'a>(cap: &'a Capture, name: &str) -> &'a [f64] {
    &cap.names.iter().find(|(n, _)| *n == name).unwrap_or_else(|| panic!("no {name}")).1
}

fn check_names(cap: &Capture, fx: &Value) {
    assert_eq!(names(cap), arkit::NAMES.iter().copied().collect());
    for n in arkit::NAMES {
        assert!(close(curve(cap, n), &floats(get(fx, &format!("values/{n}"))), 1e-6), "{n}");
    }
}

fn head(fx: &Value, k: usize) -> [f64; 3] {
    floats(get(fx, &format!("head/{k}"))).try_into().unwrap()
}

#[test]
fn columns() {
    for (column, name) in [
        ("EyeBlinkLeft", "eyeBlinkLeft"),
        ("eyeBlink_L", "eyeBlinkLeft"),
        ("EYEBLINK_l", "eyeBlinkLeft"),
        ("mouthSmile_R", "mouthSmileRight"),
        ("jawOpen", "jawOpen"),
        (" TongueOut ", "tongueOut"),
        ("MouthLeft", "mouthLeft"),
    ] {
        assert_eq!(F::arkit_name(column), Some(name), "{column}");
    }
    for column in ["HeadYaw", "Foo_L", "Timecode", "", "eyeBlink_X"] {
        assert_eq!(F::arkit_name(column), None, "{column}");
    }
    let fx = fixture("facecap");
    let all: HashSet<&str> = arkit::NAMES.iter().copied().collect();
    let of = |key: &str| -> HashSet<&str> {
        get(&fx, key).as_list().unwrap().iter().map(|c| F::arkit_name(c.as_str().unwrap()).unwrap_or("")).collect()
    };
    assert_eq!(of("LLF_COLUMNS"), all);
    assert_eq!(of("facecap_names"), all);
}

#[test]
fn mirrored() {
    assert_eq!(F::mirrored("eyeBlinkLeft"), "eyeBlinkRight");
    assert_eq!(F::mirrored("jawRight"), "jawLeft");
    assert_eq!(F::mirrored("jawOpen"), "jawOpen");
}

#[test]
fn live_link_face() {
    // crosses midnight, quarter frames on odd rows
    let fx = fixture("facecap");
    let cap = read(get(&fx, "llf/text").as_str().unwrap());
    let extra = get(&fx, "CAPTURE_EXTRA").py_str();
    assert_eq!((cap.format, cap.rate.map(|r| r.f()), cap.eyes), ("llf", Some(60.0), true));
    assert_eq!(cap.unknown, [extra]);
    assert!(close(&cap.times, &floats(get(&fx, "llf/secs")), 1e-8));
    check_names(&cap, &fx);
    for k in [0, 37, 129] {
        let [y, p, r] = head(&fx, k).map(f64::to_radians);
        assert!(matrix_close(&cap.head[k], &llf(y, p, r), 1e-6), "{k}");
    }
}

#[test]
fn live_link_face_names_any_case() {
    let fx = fixture("facecap");
    let text = get(&fx, "llf/text").py_str();
    let (header, rest) = text.split_once('\n').unwrap();
    let header = header.replace(",JawOpen,", ",jawopen,").replace(",MouthSmileLeft,", ",mouthSmile_L,");
    assert_ne!(header, text.split_once('\n').unwrap().0);
    check_names(&read(&format!("{header}\n{rest}")), &fx);
}

#[test]
fn live_link_face_30() {
    let fx = fixture("facecap");
    let cap = read(&format!("\u{feff}{}", get(&fx, "llf_30/text").py_str()));
    assert_eq!(cap.rate.map(|r| r.f()), Some(30.0));
    assert!(close(&cap.times, &floats(get(&fx, "llf_30/secs")), 1e-8));
}

#[test]
fn face_cap() {
    let fx = fixture("facecap");
    let cap = read(get(&fx, "facecap/text").as_str().unwrap());
    assert_eq!((cap.format, cap.eyes), ("facecap", true));
    assert_eq!(cap.unknown, [get(&fx, "CAPTURE_EXTRA").py_str()]);
    assert!(close(&cap.times, &floats(get(&fx, "facecap/secs")), 1e-9));
    check_names(&cap, &fx);
    for k in [0, 64, 129] {
        let [x, y, z] = head(&fx, k);
        assert!(matrix_close(&cap.head[k], &fc(x, y, z), 1e-6), "{k}");
    }
}

#[test]
fn refused_files() {
    let fx = fixture("facecap");
    refused("hello,world\n1,2\n");
    let text = get(&fx, "llf/text").py_str();
    let lines: Vec<&str> = text.lines().collect();
    let cut: String = lines[5].chars().take(40).collect();
    refused(&[&lines[..5], &[cut.as_str()]].concat().join("\n")); // a row cut short
    refused(lines[0]); // header only
    let fc_text = get(&fx, "facecap/text").py_str();
    refused(&fc_text.lines().filter(|x| !x.starts_with("bs,")).collect::<Vec<_>>().join("\n")); // no bs line
    refused(&format!("{fc_text}zz,1,2\n"));
}

#[test]
fn axes() {
    assert_eq!(axis_problems(&llf, &fc), Vec::<&str>::new());
}

#[test]
fn axes_check_catches_flips() {
    // negative controls: each sign or axis mistake makes the check above fail
    let llfs: [&dyn Fn(f64, f64, f64) -> M; 3] =
        [&|y, p, r| llf(-y, p, r), &|y, p, r| llf(p, y, r), &|y, p, r| llf(y, p, -r)];
    for bad in llfs {
        assert!(!axis_problems(bad, &fc).is_empty());
    }
    let fcs: [&dyn Fn(f64, f64, f64) -> M; 3] = [&|x, y, z| fc(-x, y, z), &|x, y, z| fc(y, x, z), &|x, y, z| fc(x, y, -z)];
    for bad in fcs {
        assert!(!axis_problems(&llf, bad).is_empty());
    }
}

#[test]
fn axes_through_files() {
    // each head column read as its axis: one angle at a time in a file of each kind
    let fx = fixture("facecap");
    for (k, (axis, vec, sign)) in [(0, FORWARD, -1.0), (1, FORWARD, 1.0), (0, UP, -1.0)].into_iter().enumerate() {
        let cap = read(get(&fx, &format!("llf_one_angle/{k}")).as_str().unwrap());
        assert!(sign * apply(&cap.head[1], vec)[axis] > 0.3, "llf {k}");
    }
    for (k, (axis, vec, sign)) in [(1, FORWARD, -1.0), (0, FORWARD, 1.0), (0, UP, -1.0)].into_iter().enumerate() {
        let cap = read(get(&fx, &format!("facecap_one_angle/{k}")).as_str().unwrap());
        assert!(sign * apply(&cap.head[1], vec)[axis] > 0.3, "facecap {k}");
    }
}

#[test]
fn split() {
    let m = llf(0.5, -0.3, 0.2);
    let fractions = f(F::HEAD_SHARES);
    let parts = F::split_rotation(&m, &fractions).unwrap();
    assert!((F::HEAD_SHARES.iter().sum::<f64>() - 1.0).abs() < 5e-8);
    let total = parts[1..].iter().fold(parts[0], |t, p| F::matmul(&t, p));
    assert!(angle_between(&total, &m) < 1e-9);
    let reversed_total = F::matmul(&F::matmul(&parts[2], &parts[1]), &parts[0]); // the parts share the axis
    assert!(angle_between(&reversed_total, &m) < 1e-9);
    // negative control: shares not adding up to 1
    let short = F::split_rotation(&m, &f([0.4, 0.4, 0.1])).unwrap();
    let total = F::matmul(&F::matmul(&short[0], &short[1]), &short[2]);
    assert!(angle_between(&total, &m).to_degrees() > 0.5);
    let half = F::rotation([0.0, 1.0, 0.0], PI).unwrap(); // about pi
    let (axis, angle) = F::axis_angle(&half).unwrap();
    assert!((angle - PI).abs() < 5e-8);
    assert!(close(&axis.map(f64::abs), &[0.0, 1.0, 0.0], 1e-6));
}

/// What a bone's limits do not let it turn goes to the others (root plan item 107): Genesis 8's upper neck nods 12
/// degrees forward where Genesis 9's nods 24, its other limits are Genesis 9's.
#[test]
fn head_shares() {
    let free = [None; 3];
    let nod = |lo: f64, hi: f64| [Some((lo, hi)), None, None];
    let limits = [nod(-25.0, 40.0), nod(-27.0, 12.0), nod(-30.0, 25.0)];
    let shares = |x: f64, limits: &[[Option<(f64, f64)>; 3]; 3]| F::head_shares(&[[x, 0.0, 0.0]; 3], limits, &F::HEAD_SHARES);
    let near = |got: Vec<f64>, want: [f64; 3]| assert!(got.iter().zip(want).all(|(a, b)| (a - b).abs() < 1e-9), "{got:?} {want:?}");
    near(shares(30.0, &limits), [0.4, 0.4, 0.2]); // 12, 12 and 6 degrees: just inside
    near(shares(45.0, &limits), [22.0 / 45.0, 12.0 / 45.0, 11.0 / 45.0]); // 6 left over, 2 to 1
    near(shares(75.0, &limits), [40.0 / 75.0, 12.0 / 75.0, 23.0 / 75.0]); // the lower neck stops too
    near(shares(-60.0, &limits), [24.0 / 60.0, 24.0 / 60.0, 12.0 / 60.0]); // backwards
    near(shares(-75.0, &limits), [25.0 / 75.0, 27.0 / 75.0, 23.0 / 75.0]); // both parts of the neck stop
    // further than all three go: the rest by the shares, so that nothing is lost while the limits are off
    let far = shares(97.0, &limits);
    near(far.clone(), [(40.0 + 8.0) / 97.0, (12.0 + 8.0) / 97.0, (25.0 + 4.0) / 97.0]);
    assert!((far.iter().sum::<f64>() - 1.0).abs() < 1e-12);
    near(shares(200.0, &[free; 3]), [0.4, 0.4, 0.2]);
    // each bone sees the turn in its own axes, and the axis that stops first counts
    let turns = [[0.0, 0.0, 45.0], [45.0, 30.0, 0.0], [0.0, -45.0, 0.0]];
    let limits = [free, [Some((-27.0, 12.0)), Some((-9.0, 6.0)), None], [None, Some((-22.0, 22.0)), None]];
    near(F::head_shares(&turns, &limits, &F::HEAD_SHARES), [(1.0 - 0.2) * 2.0 / 3.0, 0.2, (1.0 - 0.2) / 3.0]);
    near(shares(0.0, &[nod(0.0, 0.0); 3]), [0.4, 0.4, 0.2]); // no turn: nothing stops it
}

#[test]
fn head_bones() {
    let bones = |names: &[&str]| F::head_bones(&|b| names.contains(&b));
    assert_eq!(bones(&["neck1", "neck2", "head", "spine4"]), Some(["neck1", "neck2", "head"]));
    assert_eq!(bones(&["head", "neckUpper", "neckLower"]), Some(["neckLower", "neckUpper", "head"]));
    assert_eq!(bones(&["neckLower", "neck2", "head"]), None);
}

fn capture_40() -> Capture {
    read(get(&fixture("facecap"), "llf_40").as_str().unwrap())
}

#[test]
fn swap_sides() {
    let cap = capture_40();
    // swap_sides puts each curve under its mirrored name
    let swapped: Vec<(String, &[f64])> = cap.names.iter().map(|(n, v)| (F::mirrored(n), &v[..])).collect();
    let of = |name: &str| swapped.iter().find(|(n, _)| n == name).unwrap().1;
    assert_eq!(of("eyeBlinkRight"), curve(&cap, "eyeBlinkLeft"));
    assert_eq!(of("jawLeft"), curve(&cap, "jawRight"));
    assert_eq!(of("jawOpen"), curve(&cap, "jawOpen"));
    assert_ne!(curve(&cap, "eyeBlinkRight"), curve(&cap, "eyeBlinkLeft")); // the sides differ in this recording
    let yaw = read(get(&fixture("facecap"), "llf_yaw_roll").as_str().unwrap());
    let m = F::swap_head(&yaw.head)[0];
    assert!(apply(&m, FORWARD)[0] > 0.3); // turns to the left instead
    assert!(apply(&m, UP)[0] > 0.2); // tips to the left instead
    assert!(apply(&yaw.head[0], FORWARD)[0] < -0.3); // negative control: the unswapped head turns right
}

#[test]
fn calibrate() {
    let cap = capture_40();
    let row = 7;
    for (n, orig) in &cap.names {
        let cal = F::calibrated(&orig.iter().map(|&v| Float(v)).collect::<Vec<_>>(), row).unwrap();
        assert_eq!(cal[row], 0.0, "{n}");
        assert!(cal.iter().all(|v| (0.0..=1.0).contains(v)), "{n}");
        let base = orig[row];
        // the first largest value, as Python's max
        let k = (0..orig.len()).fold(0, |best, i| if orig[i] > orig[best] { i } else { best });
        if base < 1.0 - 1e-6 {
            assert!((cal[k] - (orig[k] - base) / (1.0 - base)).abs() < 5e-8, "{n}");
        }
    }
    let head = F::calibrated_head(&cap.head, row).unwrap();
    assert!(angle_between(&head[row], &F::rotation([1.0, 0.0, 0.0], 0.0).unwrap()) < 1e-9);
    let k = 20; // the others: the neutral turn taken away
    let back = F::matmul(&head[k], &cap.head[row]);
    assert!(angle_between(&back, &cap.head[k]) < 1e-9);
    assert!(matches!(F::calibrated(&[Float(0.5)], 1), Err(Error::Index(_))));
}

#[test]
fn frames() {
    let got = F::frames(&f([0.0, 0.5, 1.25]), Num::Int(24), Num::Int(10));
    assert_eq!(fs(&got), [10.0, 22.0, 40.0]);
}
