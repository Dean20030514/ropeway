// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What dbb-synth makes, checked against itself: the cube's HD points and simulated vertex cache, a camera's frame, and
//! the slider split. (was tests/test_synth.py)

// the helpers of dbb-format's integration tests: paths into records, closeness, validating
#[path = "../../dbb-format/tests/common/mod.rs"]
mod common;

use common::{fs, get};
use dbb_format::num::Num;
use dbb_format::subd::{self, HALVES_FROM_MID, INTERIOR_FROM_FACE, Quads};
use dbb_format::value::Value;
use dbb_format::{Error, animation, axes};
use dbb_synth::cube::{self, Cube};
use dbb_synth::dict;
use dbb_synth::scene;
use dbb_synth::updates::{self, FACE};

fn rows(v: &Value) -> Vec<Vec<Num>> {
    let row = |r: &Value| r.items().iter().map(|x| x.num().expect("a number")).collect();
    v.items().iter().map(row).collect()
}

/// `assertAlmostEqual(a, b)`: equal to 7 places
#[track_caller]
fn places(a: f64, b: f64) {
    assert!(((a - b) * 1e7).round() == 0.0, "{a} vs {b}");
}

#[test]
fn cube_points_lie_on_the_faces_except_the_bump() {
    let fig = cube::cube_figure(false, None).unwrap();
    let pts = cube::cube_hd_points(2).unwrap();
    let corners = |f: &Value| std::array::from_fn(|i| f.items()[i].as_int().expect("an index"));
    let faces = Quads::new(get(&fig, "mesh/faces").items().iter().map(corners).collect());
    let vertices = get(&fig, "mesh/vertex_count").as_int().unwrap();
    let (s, table, count) = subd::grid(&faces, vertices, 2, INTERIOR_FROM_FACE, HALVES_FROM_MID).unwrap();
    assert_eq!(pts.len() as i64, 3 * count);
    let rest = rows(&cube::cube_rest_with_morphs(Some(&fig)).unwrap());
    assert_eq!(rest.len() as i64, vertices);
    for (v, p) in rest.iter().enumerate() {
        assert_eq!(&pts[3 * v..3 * v + 3], fs(p)); // base vertices keep their index and place
    }
    let top_mid = table[(s + 1 + s / 2) * (s + 1) + s / 2] as usize; // face 1 is the top
    places(pts[3 * top_mid + 1], 22.5 + cube::HD_BUMP_CM);
}

#[test]
fn cube_cache_moves_with_the_figure() {
    // the synthetic simulation: object-space points with a wobble, carried by the figure's world matrix
    let with = Cube { sliders: true, animated: true, ..Cube::default() };
    let (manifest, objects) = cube::cube_figure_package(with).unwrap();
    let rest = rows(&cube::cube_rest_with_morphs(Some(get(&objects, "CubeFigure"))).unwrap());
    let frames = animation::frames(get(&manifest, "timeline")).unwrap();
    assert!(!frames.is_empty());
    for f in frames {
        let f = f as f64;
        let object = updates::cube_cache_object_points(f, None).unwrap();
        let world = updates::cube_cache_world_points(f, None).unwrap();
        let apart = object.iter().flatten().zip(rest.iter().flatten()).map(|(a, b)| (a.f() - b.f()).abs());
        let wobble = apart.fold(0.0, f64::max);
        assert!(wobble <= updates::CACHE_WOBBLE_CM + 1e-12, "{wobble}");
        assert!(wobble > 0.3 * updates::CACHE_WOBBLE_CM, "{wobble}");
        let m = rows(get(&updates::cube_frame(f).unwrap(), "world"));
        let m = std::array::from_fn(|r| m[r].as_slice().try_into().expect("a matrix row"));
        assert_eq!(fs(&world[0]), fs(&axes::transform_point(&m, object[0])));
    }
}

/// An orthonormal frame at the eye, -Z towards the target, X level without roll (from test_schema.py)
#[test]
fn look_at() {
    let (eye, target) = ([30.0, 40.0, 120.0], [0.0, 10.0, 0.0]);
    let frame = |roll: f64| scene::look_at(eye.map(Num::from), target.map(Num::from), roll.into()).unwrap();
    let m = frame(0.0);
    let column = |c: usize| -> [f64; 3] { std::array::from_fn(|r| m[r][c].f()) };
    let dot = |a: [f64; 3], b: [f64; 3]| a.iter().zip(b).map(|(x, y)| x * y).sum::<f64>();
    for i in 0..3 {
        for j in 0..3 {
            places(dot(column(i), column(j)), if i == j { 1.0 } else { 0.0 });
        }
    }
    let d = [0.0 - 30.0, 10.0 - 40.0, 0.0 - 120.0];
    let n = dot(d, d).sqrt();
    for (z, d) in column(2).iter().zip(d) {
        places(-z, d / n);
    }
    places(column(0)[1], 0.0);
    assert_eq!(column(3), [30.0, 40.0, 120.0]);
    let rolled = frame(90.0);
    for k in 0..3 {
        places(rolled[k][0].f(), m[k][1].f()); // 90 degrees: X becomes the old Y
    }
}

#[test]
fn slider_split_needs_the_left_out_sliders_at_0() {
    // Daz would build a left-out slider not at 0 into the rest shape (from test_package.py)
    let split = |happy: f64| {
        let own = dict! { "CubeFigure:Happy" => happy, "CubeFigure:Smile" => 0.0 };
        updates::slider_split(&updates::cube_slider_family(Some(&own)).unwrap(), &[FACE])
    };
    assert!(matches!(split(0.25), Err(Error::Value(_))));
    assert!(split(0.0).is_ok());
}
