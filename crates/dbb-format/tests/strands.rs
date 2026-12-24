// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The binary strand file (spec/FORMAT.md "Strands"). (was tests/test_strands.py)
//!
//! Its class PackageTest (strand files in a package) is in tests/package.rs, `strands_package`.

use dbb_format::Error;
use dbb_format::num::Num;
use dbb_format::strands::{self as S, Strands};

// synth.cube_hair_strands(): (counts, materials, points)
const HAIR_COUNTS: [u32; 11] = [5; 11];
const HAIR_MATERIALS: [u32; 11] = [0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0];
#[rustfmt::skip]
const HAIR_POINTS: [f64; 165] = [
    -3.0, 22.5, -3.0, -3.0, 24.0, -2.9, -3.0, 25.5, -2.6, -3.0, 27.0, -2.0999999999999996, -3.0, 28.5, -1.4,
    -3.0, 22.5, 0.0, -3.0, 24.0, 0.1, -3.0, 25.5, 0.4, -3.0, 27.0, 0.9000000000000001, -3.0, 28.5, 1.6,
    -3.0, 22.5, 3.0, -3.0, 24.0, 3.1, -3.0, 25.5, 3.4, -3.0, 27.0, 3.9000000000000004, -3.0, 28.5, 4.6,
    0.0, 22.5, -3.0, 0.0, 24.0, -2.9, 0.0, 25.5, -2.6, 0.0, 27.0, -2.0999999999999996, 0.0, 28.5, -1.4,
    0.0, 22.5, 0.0, 0.0, 24.0, 0.1, 0.0, 25.5, 0.4, 0.0, 27.0, 0.9000000000000001, 0.0, 28.5, 1.6,
    0.0, 22.5, 3.0, 0.0, 24.0, 3.1, 0.0, 25.5, 3.4, 0.0, 27.0, 3.9000000000000004, 0.0, 28.5, 4.6,
    3.0, 22.5, -3.0, 3.0, 24.0, -2.9, 3.0, 25.5, -2.6, 3.0, 27.0, -2.0999999999999996, 3.0, 28.5, -1.4,
    3.0, 22.5, 0.0, 3.0, 24.0, 0.1, 3.0, 25.5, 0.4, 3.0, 27.0, 0.9000000000000001, 3.0, 28.5, 1.6,
    3.0, 22.5, 3.0, 3.0, 24.0, 3.1, 3.0, 25.5, 3.4, 3.0, 27.0, 3.9000000000000004, 3.0, 28.5, 4.6,
    5.0, 15.0, -2.0, 6.5, 15.0, -1.9, 8.0, 15.0, -1.6, 9.5, 15.0, -1.0999999999999999, 11.0, 15.0, -0.3999999999999999,
    5.2, 18.0, 2.0, 6.7, 18.0, 2.1, 8.2, 18.0, 2.4, 9.7, 18.0, 2.9000000000000004, 11.2, 18.0, 3.6,
];

/// What `strands.pack(counts, materials, points)` packs: the binding stores Python floats as float32 (array 'f')
fn strands(counts: &[u32], materials: &[u32], points: &[f64]) -> Strands {
    Strands { counts: counts.to_vec(), materials: materials.to_vec(), points: points.iter().map(|&x| x as f32).collect() }
}

fn ints(v: &[i64]) -> Vec<Num> {
    v.iter().map(|&c| Num::Int(c)).collect()
}

#[test]
fn layout_is_little_endian_counts_materials_points() {
    let points: Vec<f64> = (0..15).map(f64::from).collect();
    let data = S::pack(&strands(&[2, 3], &[1, 0], &points)).unwrap();
    assert_eq!(Num::Int(data.len() as i64), S::file_size(Num::Int(2), Num::Int(5)));
    // struct.unpack("<2I2I15f", data)
    assert_eq!(data.len(), 4 * (2 + 2 + 15));
    let words: Vec<[u8; 4]> = data.chunks_exact(4).map(|w| w.try_into().unwrap()).collect();
    let head: Vec<u32> = words[..4].iter().map(|&w| u32::from_le_bytes(w)).collect();
    let coords: Vec<f32> = words[4..].iter().map(|&w| f32::from_le_bytes(w)).collect();
    assert_eq!(head, [2, 3, 1, 0]);
    assert_eq!(coords, (0..15).map(|i| i as f32).collect::<Vec<_>>());
}

#[test]
fn round_trip() {
    let point_count: u32 = HAIR_COUNTS.iter().sum();
    let data = S::pack(&strands(&HAIR_COUNTS, &HAIR_MATERIALS, &HAIR_POINTS)).unwrap();
    let got = S::unpack(&data, HAIR_COUNTS.len() as i64, point_count as i64).unwrap();
    assert_eq!((got.counts, got.materials), (HAIR_COUNTS.to_vec(), HAIR_MATERIALS.to_vec()));
    // struct.unpack("<f", struct.pack("<f", x)): each coordinate rounded to float32
    assert_eq!(got.points, HAIR_POINTS.iter().map(|&x| x as f32).collect::<Vec<_>>());
}

#[test]
fn wrong_size_and_contents() {
    let data = S::pack(&strands(&[2], &[0], &[0.0; 6])).unwrap();
    assert!(matches!(S::unpack(&data, 1, 3), Err(Error::Strands(_))));
    assert!(matches!(S::pack(&strands(&[2], &[0, 0], &[0.0; 6])), Err(Error::Strands(_))));
    assert!(S::check(&ints(&[1, 3]), &ints(&[0, 0]), &[0.0; 12], Num::Int(1))[0].contains("fewer than 2 points"));
    assert!(S::check(&ints(&[2]), &ints(&[2]), &[0.0; 6], Num::Int(2))[0].contains("out of range"));
    let mut nan = vec![0.0; 5];
    nan.push(f64::NAN);
    assert!(S::check(&ints(&[2]), &ints(&[0]), &nan, Num::Int(1))[0].contains("not finite"));
    assert!(S::check(&ints(&[2]), &ints(&[0]), &[0.0; 9], Num::Int(1))[0].contains("add up to 2"));
}

#[test]
fn radii_are_half_the_line_width() {
    // 0.2 mm at the root, 0.1 mm at the tip; the second material is as wide all along
    let radii = S::radii(&[3, 2], &[0, 1], &[[0.2, 0.1], [0.3, 0.3]]).unwrap();
    assert_eq!(radii, [0.0001f32, 0.000075, 0.00005, 0.00015, 0.00015]);
    assert!(matches!(S::radii(&[2], &[1], &[[0.1, 0.1]]), Err(Error::Index(_))));
}

/// Moves by (x, y, z)
fn moved(x: f64, y: f64, z: f64) -> S::Affine {
    [[1.0, 0.0, 0.0, x], [0.0, 1.0, 0.0, y], [0.0, 0.0, 1.0, z]]
}

#[test]
fn strands_in_the_frame_of_their_triangle() {
    // Blender metres: a triangle in the plane z = 1 (the surface stands 1 m up), edges 4 m along X and 2 m along Y,
    // and one that is not hit. The curves' object stands at x = 1.
    let vertices = [0.0, 0.0, 0.0, 4.0, 0.0, 0.0, 0.0, 2.0, 0.0, 9.0, 9.0, 9.0];
    let surface = S::Surface { vertices: &vertices, triangles: &[[3, 1, 2], [1, 2, 0]], to_world: moved(0.0, 0.0, 1.0) };
    // Daz cm, Y up: a strand from (1, 0.5, 1.25) in Blender's world, straight up, then one that leans along Y
    let points = [100.0, 125.0, -50.0, 100.0, 225.0, -50.0, 100.0, 150.0, -50.0, 100.0, 150.0, -150.0];
    let mut asked = Vec::new();
    let bound = S::bind(&[2, 2], &points, &moved(-1.0, 0.0, 0.0), &surface, |vertices, triangles, roots| {
        asked = [vertices, roots].concat();
        assert_eq!(triangles, surface.triangles);
        Ok(roots.iter().map(|r| (1, [r[0], r[1], 1.0])).collect())
    })
    .unwrap();
    let near = |a: &[f64], b: &[f64]| a.len() == b.len() && a.iter().zip(b).all(|(x, y)| (x - y).abs() < 1e-6);
    // what is searched is in the curves' space
    let places = [[-1.0, 0.0, 1.0], [3.0, 0.0, 1.0], [-1.0, 2.0, 1.0], [8.0, 9.0, 10.0], [0.0, 0.5, 1.25], [0.0, 0.5, 1.5]];
    assert!(near(&asked.concat(), &places.concat()), "{asked:?}");
    assert_eq!(bound.corners, [vec![1, 1], vec![2, 2], vec![0, 0]]);
    let wide = |v: &[f32]| v.iter().map(|&x| f64::from(x)).collect::<Vec<_>>();
    // the spot (1, 0.5) is a quarter of the way along both edges from vertex 0, which is the last corner
    assert!(near(&wide(&bound.barycentric), &[0.25, 0.25, 0.5].repeat(2)), "{:?}", bound.barycentric);
    // X runs from vertex 1 to 2: (-2, 1) / sqrt(5); Z is up; Y = Z x X = (-1, -2) / sqrt(5)
    let (x, y) = (1.0 / 5f64.sqrt(), -2.0 / 5f64.sqrt());
    let want = [0.0, 0.0, 0.25, 0.0, 0.0, 1.25, 0.0, 0.0, 0.5, x, y, 0.5];
    assert!(near(&wide(&bound.local), &want), "{:?}", bound.local);
}

#[test]
fn what_does_not_fit_a_surface_is_refused() {
    let surface = S::Surface { vertices: &[0.0; 9], triangles: &[[0, 1, 2], [0, 1, 3]], to_world: moved(0.0, 0.0, 0.0) };
    let bind = |counts: &[u32], found: &[(usize, S::Vec3)]| {
        let found = found.to_vec();
        S::bind(counts, &[0.0; 6], &moved(0.0, 0.0, 0.0), &surface, |_, _, _| Ok(found))
    };
    let spot = [0.0; 3];
    // a triangle without an area: every frame axis is 0, no NaN
    assert_eq!(bind(&[2], &[(0, spot)]).unwrap().local, [0.0; 6]);
    assert!(matches!(bind(&[3], &[(0, spot)]), Err(Error::Strands(_)))); // more points than there are
    assert!(matches!(bind(&[0, 2], &[(0, spot); 2]), Err(Error::Strands(_)))); // a strand without a root
    assert!(matches!(bind(&[2], &[]), Err(Error::Value(_))));
    assert!(matches!(bind(&[2], &[(2, spot)]), Err(Error::Index(_)))); // no such triangle
    assert!(matches!(bind(&[2], &[(1, spot)]), Err(Error::Index(_)))); // a triangle without its vertex
}
