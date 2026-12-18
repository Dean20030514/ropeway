// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The vertex order of Daz Studio's subdivided mesh (format/SPEC.md "HD shapes"; plan item 8.3).
//!
//! Daz Studio 6.26 subdivides with OpenSubdiv's Catmark scheme and numbers each level the way OpenSubdiv's uniform
//! refinement does. Measured on Genesis 9 at levels 1-3 (`tests/daz/probe_hd2.dsa`, `tests/daz/check_hd_order.py`):
//!
//! - vertices: the parent level's vertices (same indices), then one per parent face (in face order), then one per
//!   parent edge (in edge order);
//! - faces: the children of each parent face in a row, child k at the parent's corner k, and every child keeps its
//!   parent's orientation (its corner m lies towards the parent's corner m);
//! - edges of the base mesh: numbered as the faces and their corners first visit them, and oriented that way; edges of
//!   a refined level: for each parent face its 4 interior edges (face point to the point of the face's edge k), then
//!   for each parent edge its two halves, the one at the edge's first vertex first.
//!
//! [`grid`] gives, for every base face, Daz's vertex index at each point of its (2^level + 1) x (2^level + 1) grid; any
//! other subdivided mesh of the same base (Blender's) can be matched to Daz's through those grid points. Quad meshes
//! only (Daz figures are all quads). Tables are 32-bit, as the Python version's `array('i')`: a value outside that
//! range is an OverflowError, an index outside a table an IndexError (negative indices count from the end).

use crate::num::Num;
use crate::{Error, Result};
use std::collections::HashMap;

pub const MAX_LEVEL: i64 = 4;
/// the first vertex of a refined level's interior edge: its face point (true) or its edge point (false)
pub const INTERIOR_FROM_FACE: bool = true;
/// and of each half of a parent edge: the parent's edge point (true) or the parent's end (false)
pub const HALVES_FROM_MID: bool = true;
/// corner m of a face sits at these grid positions (x along corner 0 -> 1, y along corner 0 -> 3), in units of its size
pub const CORNERS: [(usize, usize); 4] = [(0, 0), (1, 0), (1, 1), (0, 1)];

/// A mesh's faces as the caller read them: the faces up to the first that is not a quad, and that face's index and
/// corner count (every function here refuses such a mesh).
#[derive(Debug, Default)]
pub struct Quads {
    pub faces: Vec<[i64; 4]>,
    pub bad: Option<(usize, usize)>,
}

impl Quads {
    pub fn new(faces: Vec<[i64; 4]>) -> Quads {
        Quads { faces, bad: None }
    }

    fn check(&self) -> Result<&[[i64; 4]]> {
        match self.bad {
            Some((j, n)) => Err(Error::Subd(format!("face {j} has {n} corners; only quad meshes are supported"))),
            None => Ok(&self.faces),
        }
    }
}

/// a value stored into an `array('i')`
fn st(v: i64) -> Result<i32> {
    i32::try_from(v).map_err(|_| {
        Error::Overflow(if v > 0 { "signed integer is greater than maximum" } else { "signed integer is less than minimum" }.into())
    })
}

/// `table[i] = v` with Python's indexing
fn set(table: &mut [i32], i: i32, v: i64) -> Result<()> {
    let n = table.len() as i64;
    let k = if i < 0 { i as i64 + n } else { i as i64 };
    if !(0..n).contains(&k) {
        return Err(Error::Index("array assignment index out of range".into()));
    }
    table[k as usize] = st(v)?;
    Ok(())
}

/// (vertices, faces, edges) of a quad mesh after `level` uniform Catmull-Clark steps.
pub fn counts(nv: Num, nf: Num, ne: Num, level: i64) -> (Num, Num, Num) {
    let (mut nv, mut nf, mut ne) = (nv, nf, ne);
    for _ in 0..level.max(0) {
        (nv, nf, ne) = (nv + nf + ne, Num::Int(4) * nf, Num::Int(4) * nf + Num::Int(2) * ne);
    }
    (nv, nf, ne)
}

fn edges_of(faces: &[[i64; 4]]) -> (Vec<i32>, Vec<i8>, usize) {
    let nf = faces.len();
    let mut fe = vec![0i32; 4 * nf];
    let mut fwd = vec![0i8; 4 * nf];
    let mut ids: HashMap<(i64, i64), usize> = HashMap::with_capacity(2 * nf + 8);
    let mut first: Vec<i64> = Vec::with_capacity(2 * nf + 8);
    for (j, f) in faces.iter().enumerate() {
        for k in 0..4 {
            let (a, b) = (f[k], f[(k + 1) & 3]);
            let key = if a < b { (a, b) } else { (b, a) };
            let e = *ids.entry(key).or_insert_with(|| {
                first.push(a);
                first.len() - 1
            });
            fe[4 * j + k] = e as i32;
            fwd[4 * j + k] = (first[e] == a) as i8;
        }
    }
    (fe, fwd, first.len())
}

/// (face_edges, forward, edge_count) of a quad mesh: face_edges[4j + k] is the edge from corner k to corner k + 1 of
/// face j, forward[4j + k] is 1 when corner k is that edge's first vertex.
pub fn base_edges(faces: &Quads) -> Result<(Vec<i32>, Vec<i8>, usize)> {
    Ok(edges_of(faces.check()?))
}

/// face_edges and forward of the next level (faces 4j + q).
fn refine_edges(nf: usize, fe: &[i32], fwd: &[i8], interior_from_face: bool, halves_from_mid: bool) -> Result<(Vec<i32>, Vec<i8>)> {
    let mut fe2 = vec![0i32; 16 * nf];
    let mut fw2 = vec![0i8; 16 * nf];
    let half = 4 * nf as i64; // id of the first half edge
    let inner_fwd: i8 = if interior_from_face { 0 } else { 1 }; // child corner q + 1 is the edge point
    for j in 0..nf {
        let b = 4 * j;
        for q in 0..4 {
            let c = 4 * (b + q);
            let p = (q + 3) & 3;
            let (eq, fq) = (fe[b + q] as i64, fwd[b + q]);
            let (ep, fp) = (fe[b + p] as i64, fwd[b + p]);
            // child edge at its corner q: half of the parent's edge q next to the parent's corner q
            fe2[c + q] = st(half + 2 * eq + if fq != 0 { 0 } else { 1 })?;
            fw2[c + q] = if halves_from_mid { 0 } else { fq };
            // at corner q + 1: interior edge q (edge point -> face point)
            fe2[c + ((q + 1) & 3)] = st((b + q) as i64)?;
            fw2[c + ((q + 1) & 3)] = inner_fwd;
            // at corner q + 2: interior edge q - 1 (face point -> edge point)
            fe2[c + ((q + 2) & 3)] = st((b + p) as i64)?;
            fw2[c + ((q + 2) & 3)] = 1 - inner_fwd;
            // at corner q + 3: half of the parent's edge q - 1 next to the parent's corner q
            fe2[c + p] = st(half + 2 * ep + if fp != 0 { 1 } else { 0 })?;
            fw2[c + p] = if halves_from_mid { 1 } else { fp };
        }
    }
    Ok((fe2, fw2))
}

/// (size, table, vertex_count): table[(i * (size + 1) + y) * (size + 1) + x] is Daz's index of the level-`level`
/// vertex at grid point (x, y) of base face i, size = 2^level.
pub fn grid(faces: &Quads, nv: i64, level: i64, interior_from_face: bool, halves_from_mid: bool) -> Result<(usize, Vec<i32>, i64)> {
    if !(0..=MAX_LEVEL).contains(&level) {
        return Err(Error::Subd(format!("level {level} outside 0..{MAX_LEVEL}")));
    }
    let faces = faces.check()?;
    let nf0 = faces.len();
    let s = 1usize << level;
    let w = s + 1;
    let mut table = vec![-1i32; nf0 * w * w];
    for (i, f) in faces.iter().enumerate() {
        let o = i * w * w;
        for (m, &(cx, cy)) in CORNERS.iter().enumerate() {
            table[o + cy * s * w + cx * s] = st(f[m])?;
        }
    }
    let (mut fe, mut fwd, ne) = edges_of(faces);
    let mut ox = vec![0usize; nf0];
    let mut oy = vec![0usize; nf0];
    let (mut v, mut nf, mut ne, mut size) = (nv, nf0, ne as i64, s);
    for lev in 0..level as usize {
        let h = size / 2;
        let shift = 2 * lev;
        for j in 0..nf {
            let o = (j >> shift) * w * w;
            let (x, y) = (ox[j], oy[j]);
            table[o + (y + h) * w + x + h] = st(v + j as i64)?;
            let e = v + nf as i64;
            let b = 4 * j;
            table[o + y * w + x + h] = st(e + fe[b] as i64)?;
            table[o + (y + h) * w + x + size] = st(e + fe[b + 1] as i64)?;
            table[o + (y + size) * w + x + h] = st(e + fe[b + 2] as i64)?;
            table[o + (y + h) * w + x] = st(e + fe[b + 3] as i64)?;
        }
        if (lev as i64) + 1 < level {
            (fe, fwd) = refine_edges(nf, &fe, &fwd, interior_from_face, halves_from_mid)?;
            let mut ox2 = vec![0usize; 4 * nf];
            let mut oy2 = vec![0usize; 4 * nf];
            for j in 0..nf {
                for (q, &(cx, cy)) in CORNERS.iter().enumerate() {
                    ox2[4 * j + q] = ox[j] + cx * h;
                    oy2[4 * j + q] = oy[j] + cy * h;
                }
            }
            (ox, oy) = (ox2, oy2);
        }
        (v, nf, ne, size) = (v + nf as i64 + ne, 4 * nf, 4 * nf as i64 + 2 * ne, h);
    }
    Ok((s, table, v))
}

/// perm[daz_index] = the index of the same vertex in Blender's subdivision of the base mesh at `level`: the order its
/// Subdivision Surface and Multires modifiers build and `bpy.ops.object.multires_reshape` reads. That is the base
/// vertices, then 2^level - 1 points per base edge in Blender's edge order, running from the edge's first vertex, then
/// every face's (2^level - 1)^2 inner points row by row (x along corner 0 -> 1, y along corner 0 -> 3). `edges`:
/// Blender's edges as vertex pairs (`mesh.edges[i].vertices`), only the faces' edges. Checked against Blender 5.2 and
/// 5.3 by tests/blender/test_hd_synth.py.
pub fn blender_order(faces: &Quads, nv: i64, edges: &[[i64; 2]], level: i64) -> Result<Vec<i32>> {
    let (s, table, count) = grid(faces, nv, level, INTERIOR_FROM_FACE, HALVES_FROM_MID)?;
    let faces = &faces.faces;
    let w = s as i64 + 1;
    let n = s as i64 - 1;
    let mut edge_of: HashMap<(i64, i64), i64> = HashMap::with_capacity(2 * edges.len());
    for (e, &[a, b]) in edges.iter().enumerate() {
        edge_of.insert((a, b), e as i64);
        edge_of.insert((b, a), !(e as i64)); // runs the other way
    }
    let (ne, nf) = (edges.len() as i64, faces.len() as i64);
    if count != nv + ne * n + nf * n * n {
        return Err(Error::Subd(format!("{ne} edges: not the edges of these faces")));
    }
    let inner = nv + ne * n;
    let mut perm = vec![-1i32; count.max(0) as usize];
    let si = s as i64;
    for (i, f) in faces.iter().enumerate() {
        let o = i as i64 * w * w;
        let at = |k: i64| table[k as usize];
        for k in 0..4 {
            let (cx, cy) = (CORNERS[k].0 as i64, CORNERS[k].1 as i64);
            let (nx, ny) = (CORNERS[(k + 1) & 3].0 as i64, CORNERS[(k + 1) & 3].1 as i64);
            let (dx, dy) = (nx - cx, ny - cy);
            set(&mut perm, at(o + cy * si * w + cx * si), f[k])?;
            let (a, b) = (f[k], f[(k + 1) & 3]);
            let Some(&e) = edge_of.get(&(a, b)) else {
                return Err(Error::Subd(format!("face {i}: edge {a}-{b} is not in the edge list")));
            };
            let (start, step) = if e >= 0 { (nv + e * n - 1, 1) } else { (nv + !e * n + n, -1) };
            for t in 1..si {
                set(&mut perm, at(o + (cy * si + dy * t) * w + cx * si + dx * t), start + step * t)?;
            }
        }
        for y in 1..si {
            let row = o + y * w;
            let first = inner + i as i64 * n * n + (y - 1) * n - 1; // inner point (x, y) is first + x
            for x in 1..si {
                set(&mut perm, at(row + x), first + x)?;
            }
        }
    }
    Ok(perm)
}

/// The level-`level` faces in Daz's order (flat, 4 per face) from `grid`: what Daz Studio's cached mesh lists.
pub fn faces_at(faces: &Quads, nv: i64, level: i64, interior_from_face: bool, halves_from_mid: bool) -> Result<Vec<i32>> {
    let (s, table, _) = grid(faces, nv, level, interior_from_face, halves_from_mid)?;
    let w = s + 1;
    let nf0 = faces.faces.len();
    // face index -> (base face, x, y): children of face j are 4j + q at corner q's quadrant
    let mut origins = vec![(0usize, 0usize)];
    let mut size = s;
    for _ in 0..level {
        let h = size / 2;
        origins = origins.iter().flat_map(|&(x, y)| CORNERS.iter().map(move |&(cx, cy)| (x + cx * h, y + cy * h))).collect();
        size = h;
    }
    let per = origins.len();
    let mut out = vec![0i32; 4 * nf0 * per];
    for i in 0..nf0 {
        let o = i * w * w;
        for (k, &(x, y)) in origins.iter().enumerate() {
            let c = 4 * (i * per + k);
            for (m, &(cx, cy)) in CORNERS.iter().enumerate() {
                out[c + m] = table[o + (y + cy) * w + x + cx];
            }
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// a unit cube, consistently wound
    fn cube() -> Quads {
        Quads::new(vec![[0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]])
    }

    #[test]
    fn counts_and_edges() {
        let (fe, fwd, ne) = base_edges(&cube()).unwrap();
        assert_eq!(ne, 12);
        assert_eq!(&fe[..4], &[0, 1, 2, 3]);
        let mut forward = vec![0; ne];
        for (e, f) in fe.iter().zip(&fwd) {
            forward[*e as usize] += *f as i32;
        }
        assert_eq!(forward, vec![1; ne]);
        let c = counts(Num::Int(8), Num::Int(6), Num::Int(12), 1);
        assert!(matches!(c, (Num::Int(26), Num::Int(24), Num::Int(48))));
        let (_, _, v) = grid(&cube(), 8, 3, true, true).unwrap();
        assert!(matches!(counts(Num::Int(8), Num::Int(6), Num::Int(12), 3).0, Num::Int(x) if x == v));
    }

    #[test]
    fn grid_and_orders() {
        for level in 1..=3 {
            let (s, table, count) = grid(&cube(), 8, level, true, true).unwrap();
            assert!(table.iter().all(|&v| v >= 0 && (v as i64) < count));
            let mut seen = vec![false; count as usize];
            for &v in &table {
                seen[v as usize] = true;
            }
            assert!(seen.iter().all(|&b| b), "level {level}, size {s}");
            let faces = faces_at(&cube(), 8, level, true, true).unwrap();
            assert_eq!(faces.len(), 6 * 4 * (1 << (2 * level)));
            let mut edges = Vec::new();
            for f in &cube().faces {
                for k in 0..4 {
                    let (a, b) = (f[k].min(f[(k + 1) & 3]), f[k].max(f[(k + 1) & 3]));
                    if !edges.contains(&[a, b]) {
                        edges.push([a, b]);
                    }
                }
            }
            let mut perm = blender_order(&cube(), 8, &edges, level).unwrap();
            assert_eq!(&perm[..8], &[0, 1, 2, 3, 4, 5, 6, 7]);
            perm.sort();
            assert!(perm.iter().enumerate().all(|(i, &p)| p == i as i32));
            assert!(blender_order(&cube(), 8, &edges[..11], level).is_err());
        }
        let level1 = faces_at(&cube(), 8, 1, true, true).unwrap();
        // face 0's children keep its orientation: corner 0, edge 0's point, face point, edge 3's point
        assert_eq!(&level1[..4], &[0, 8 + 6, 8, 8 + 6 + 3]);
    }

    #[test]
    fn refusals() {
        let tri = Quads { faces: vec![], bad: Some((0, 3)) };
        assert!(matches!(grid(&tri, 3, 1, true, true), Err(Error::Subd(m)) if m == "face 0 has 3 corners; only quad meshes are supported"));
        assert!(matches!(grid(&tri, 3, 5, true, true), Err(Error::Subd(m)) if m == "level 5 outside 0..4"));
        assert!(base_edges(&tri).is_err());
    }
}
