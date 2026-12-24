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
