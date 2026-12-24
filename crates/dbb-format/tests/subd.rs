// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz Studio's subdivided vertex order on the generated cube figure. (was tests/test_subd.py)
//!
//! The order itself was measured on Genesis 9 (`accept daz-check hd-order` compares every facet Daz lists at levels
//! 1-3); these tests pin it on the generated cube figure and check the grid's own consistency.

use dbb_format::num::Num;
use dbb_format::subd as S;
use dbb_format::subd::Quads;
use dbb_format::Error;
use std::collections::{HashMap, HashSet};

/// SHA-256 prefixes of the cube figure's level-3 faces in Daz's order (each index a little-endian i32, the bytes of
/// the Python version's `array('i')`; the digests come from that old implementation, which also reproduced the SHA-1
/// prefixes tests/test_subd.py pinned); the other three rules for the orientation of a refined level's edges give
/// different faces (that is what makes the Genesis 9 check able to tell them apart)
const CUBE_L3: [((bool, bool), &str); 4] = [
    ((true, true), "4f374565525a4659"),
    ((true, false), "35eb1857f61a60f2"),
    ((false, true), "7831dc42966bcd05"),
    ((false, false), "deb59d9710b3c105"),
];

// synth.cube_figure()["mesh"]: faces, vertex_count, vertices
const CUBE_FACES: [[i64; 4]; 10] = [
    [0, 3, 2, 1],
    [8, 9, 10, 11],
    [0, 1, 5, 4],
    [1, 2, 6, 5],
    [2, 3, 7, 6],
    [3, 0, 4, 7],
    [4, 5, 9, 8],
    [5, 6, 10, 9],
    [6, 7, 11, 10],
    [7, 4, 8, 11],
];
const CUBE_NV: i64 = 12;
const CUBE_VERTICES: [[f64; 3]; 12] = [
    [-5.0, 0.0, -5.0],
    [5.0, 0.0, -5.0],
    [5.0, 0.0, 5.0],
    [-5.0, 0.0, 5.0],
    [-5.0, 10.0, -5.0],
    [5.0, 10.0, -5.0],
    [5.0, 10.0, 5.0],
    [-5.0, 10.0, 5.0],
    [-5.0, 20.0, -5.0],
    [5.0, 20.0, -5.0],
    [5.0, 20.0, 5.0],
    [-5.0, 20.0, 5.0],
];

fn cube() -> (Quads, i64, [[f64; 3]; 12]) {
    (Quads::new(CUBE_FACES.to_vec()), CUBE_NV, CUBE_VERTICES)
}

fn digest(a: &[i32]) -> String {
    let bytes: Vec<u8> = a.iter().flat_map(|v| v.to_le_bytes()).collect();
    sha256::hex(&bytes)[..16].to_string()
}

fn grid(faces: &Quads, nv: i64, level: i64) -> dbb_format::Result<(usize, Vec<i32>, i64)> {
    S::grid(faces, nv, level, S::INTERIOR_FROM_FACE, S::HALVES_FROM_MID)
}

/// Python's `round(x, 9)`, as an exact key (the cube's grid positions are exact binary fractions)
fn round9(x: f64) -> i64 {
    (x * 1e9).round() as i64
}

#[test]
fn counts() {
    let (faces, nv, _) = cube();
    let (_, _, ne) = S::base_edges(&faces).unwrap();
    assert_eq!(ne, 20); // a closed box: V - E + F = 2
    let nf = faces.faces.len() as i64;
    assert_eq!(
        S::counts(Num::Int(nv), Num::Int(nf), Num::Int(ne as i64), 1),
        (Num::Int(42), Num::Int(40), Num::Int(80))
    );
    assert_eq!(S::counts(Num::Int(nv), Num::Int(nf), Num::Int(ne as i64), 3).0, Num::Int(grid(&faces, nv, 3).unwrap().2));
}

#[test]
fn base_edges_in_visit_order_each_forward_once() {
    let (faces, _, _) = cube();
    let (fe, fwd, ne) = S::base_edges(&faces).unwrap();
    assert_eq!(&fe[..4], &[0, 1, 2, 3]); // face 0's edges are the first ones met
    let mut forward = vec![0i64; ne];
    for (&e, &f) in fe.iter().zip(&fwd) {
        forward[e as usize] += f as i64;
    }
    assert_eq!(forward, vec![1; ne]); // a consistently wound closed mesh meets each edge once each way
}

#[test]
fn level_1_children_keep_the_parent_orientation() {
    let (faces, nv, _) = cube();
    let f = S::faces_at(&faces, nv, 1, S::INTERIOR_FROM_FACE, S::HALVES_FROM_MID).unwrap();
    let [v0, v1, v2, v3] = faces.faces[0];
    let face_pt = nv; // face 0's point
    let nf = faces.faces.len() as i64;
    let e: Vec<i64> = (0..4).map(|k| nv + nf + k).collect(); // face 0's edges are edges 0..3
    let got: Vec<i64> = f[0..16].iter().map(|&x| x as i64).collect();
    #[rustfmt::skip]
    let want = vec![v0, e[0], face_pt, e[3],
                    e[0], v1, e[1], face_pt,
                    face_pt, e[1], v2, e[2],
                    e[3], face_pt, e[2], v3];
    assert_eq!(got, want);
}

#[test]
fn level_3_order_is_pinned() {
    let (faces, nv, _) = cube();
    for ((inner, halves), want) in CUBE_L3 {
        assert_eq!(digest(&S::faces_at(&faces, nv, 3, inner, halves).unwrap()), want, "{:?}", (inner, halves));
    }
    assert_eq!(CUBE_L3.iter().map(|&(_, d)| d).collect::<HashSet<_>>().len(), 4);
    let default = CUBE_L3.iter().find(|&&(k, _)| k == (S::INTERIOR_FROM_FACE, S::HALVES_FROM_MID)).unwrap().1;
    assert_eq!(default, "4f374565525a4659");
}

#[test]
fn grid_covers_every_vertex_once_per_place() {
    // every Daz vertex of the level sits at one place of the base surface: grid points that share an index (on
    // shared edges and corners) are the same point of the base faces' bilinear surface
    let (faces, nv, verts) = cube();
    for level in [1, 2, 3] {
        let (s, table, count) = grid(&faces, nv, level).unwrap();
        let w = s + 1;
        let mut at: HashMap<i32, [i64; 3]> = HashMap::new();
        for (i, f) in faces.faces.iter().enumerate() {
            let p: Vec<[f64; 3]> = f.iter().map(|&k| verts[k as usize]).collect();
            for y in 0..w {
                for x in 0..w {
                    let (u, v) = (x as f64 / s as f64, y as f64 / s as f64);
                    let pos: [i64; 3] = std::array::from_fn(|c| {
                        round9(
                            (1.0 - u) * (1.0 - v) * p[0][c] + u * (1.0 - v) * p[1][c] + u * v * p[2][c]
                                + (1.0 - u) * v * p[3][c],
                        )
                    });
                    let idx = table[(i * w + y) * w + x];
                    assert_ne!(idx, -1);
                    assert_eq!(*at.entry(idx).or_insert(pos), pos, "{:?}", (level, i, x, y));
                }
            }
        }
        let mut keys: Vec<i64> = at.keys().map(|&k| k as i64).collect();
        keys.sort();
        assert_eq!(keys, (0..count).collect::<Vec<_>>(), "{level}");
    }
}

#[test]
fn refuses_non_quads_and_deep_levels() {
    // [(0, 1, 2)] as the binding reads it: no quads before face 0, which has 3 corners
    let tri = Quads { faces: vec![], bad: Some((0, 3)) };
    assert!(matches!(grid(&tri, 3, 1), Err(Error::Subd(_))));
    let (faces, nv, _) = cube();
    assert!(matches!(grid(&faces, nv, S::MAX_LEVEL + 1), Err(Error::Subd(_))));
}

// subd::blender_order() on its own; tests/blender/test_hd_synth.py checks it against Blender's subdivision

/// the faces' edges in the order they are met, each from its lower vertex (or reversed: from the higher one, the list
/// backwards)
fn edges(faces: &Quads, reverse: bool) -> Vec<[i64; 2]> {
    let mut seen = HashSet::new();
    let mut out = Vec::new();
    for f in &faces.faces {
        for k in 0..4 {
            let (a, b) = (f[k], f[(k + 1) & 3]);
            let key = (a.min(b), a.max(b));
            if seen.insert(key) {
                out.push(if reverse { [key.1, key.0] } else { [key.0, key.1] });
            }
        }
    }
    if reverse {
        out.reverse();
    }
    out
}

#[test]
fn permutation() {
    let (faces, nv, _) = cube();
    for reverse in [false, true] {
        for level in [1, 2, 3] {
            let perm = S::blender_order(&faces, nv, &edges(&faces, reverse), level).unwrap();
            let mut sorted = perm.clone();
            sorted.sort();
            assert_eq!(sorted, (0..perm.len() as i32).collect::<Vec<_>>());
            assert_eq!(&perm[..nv as usize], &(0..nv as i32).collect::<Vec<_>>()[..]);
        }
    }
}

#[test]
fn edge_points_follow_the_edge() {
    let (faces, nv, _) = cube();
    let edges = edges(&faces, false);
    let (s, table, _) = grid(&faces, nv, 2).unwrap();
    let w = s + 1;
    let f = faces.faces[0];
    let e = edges.iter().position(|&x| x == [f[0].min(f[1]), f[0].max(f[1])]).unwrap() as i64;
    let fwd = f[0] < f[1];
    let perm = S::blender_order(&faces, nv, &edges, 2).unwrap();
    let got: Vec<i64> = (1..s).map(|x| perm[table[x] as usize] as i64).collect(); // face 0, y = 0: from corner 0 to corner 1
    let mut want: Vec<i64> = (0..3).map(|t| nv + 3 * e + t).collect();
    if !fwd {
        want.reverse();
    }
    assert_eq!(got, want);
    let inner = nv + 3 * edges.len() as i64;
    assert_eq!(perm[table[w + 1] as usize] as i64, inner); // face 0's first inner point
    assert_eq!(perm[table[3 * w + 3] as usize] as i64, inner + 8);
}

#[test]
fn refuses_other_edges() {
    let (faces, nv, _) = cube();
    let edges = edges(&faces, false);
    let short = &edges[..edges.len() - 1];
    assert!(matches!(S::blender_order(&faces, nv, short, 1), Err(Error::Subd(_))));
    let mut other = short.to_vec();
    other.push([0, 99]);
    assert!(matches!(S::blender_order(&faces, nv, &other, 1), Err(Error::Subd(_))));
}
