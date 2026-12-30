// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What Blender's `foreach_set` takes, made from a record's arrays (plan item 29.2): flat float32 and 32-bit int buffers,
//! computed as the Python importer computed them from the lists `read_package` used to return, bit for bit. The
//! importer reads packages with `buffers=True` and hands these straight to Blender.

use crate::axes::DAZ_TO_BLENDER_SCALE;
use crate::{Error, Result};
use std::collections::HashMap;

/// Daz points (cm, Y up; x, y, z of each) as Blender coordinates (m, Z up), flat doubles:
/// `axes::point_to_blender` of each (x * s, -z * s, y * s)
pub fn points_to_blender(xyz: &[f64]) -> Vec<f64> {
    let s = DAZ_TO_BLENDER_SCALE;
    let mut out = Vec::with_capacity(xyz.len());
    for p in xyz.chunks_exact(3) {
        out.extend([p[0] * s, -p[2] * s, p[1] * s]);
    }
    out
}

/// Doubles rounded to float32, as `array("f", values)` rounds them
pub fn to_f32(xs: &[f64]) -> Vec<f32> {
    xs.iter().map(|&x| x as f32).collect()
}

/// `array("i", values)`: OverflowError past a C int
pub fn to_i32(values: &[u32]) -> Result<Vec<i32>> {
    values
        .iter()
        .map(|&v| i32::try_from(v).map_err(|_| Error::Overflow("signed integer is greater than maximum".into())))
        .collect()
}

/// The loop each face starts at in Blender (`MeshPolygon.loop_start`; `MeshLoop.vertex_index` is the faces' corners
/// one after another): `sizes` are the corner counts of the faces, summed (`accumulate(map(len, faces))`)
pub fn loop_starts(sizes: &[u32]) -> Result<Vec<u32>> {
    let mut starts = Vec::with_capacity(sizes.len());
    let mut at: u32 = 0;
    for &n in sizes {
        starts.push(at);
        at = at.checked_add(n).ok_or_else(|| Error::Overflow("unsigned int is greater than maximum".into()))?;
    }
    Ok(starts)
}

/// A UV set's coordinates for every loop: `coords[k]` (u, v) of each corner k of its face_indices, face after face,
/// as float32 (`array("f", chain.from_iterable(coords[k] for k in corners))`)
pub fn uv_loops<T: Copy + Into<f64>>(coords: &[T], corners: &[u32]) -> Result<Vec<f32>> {
    let n = coords.len() / 2;
    let mut out = Vec::with_capacity(corners.len() * 2);
    for &k in corners {
        let k = k as usize;
        if k >= n {
            return Err(Error::Index("list index out of range".into()));
        }
        out.push(coords[2 * k].into() as f32);
        out.push(coords[2 * k + 1].into() as f32);
    }
    Ok(out)
}

/// Which of Blender's `edges` (two vertices each) Daz Studio does not smooth over on a mesh without SubD
/// (platform-facts.md "Daz: which edges are hard"; root plan item 138): `angles` are the materials' smoothing angles
/// (`material::smoothing_angle`). Two faces share a normal when the angle between them is below both of theirs; a face's
/// own direction is that of its first three corners. An angle that is just the material's is hard: Daz Studio, which
/// compares in float32, was seen to do either then.
pub fn hard_edges(
    points: &[f64],
    sizes: &[u32],
    corners: &[u32],
    face_materials: &[u32],
    angles: &[f64],
    edges: &[u32],
) -> Result<Vec<bool>> {
    let missing = || Error::Index("list index out of range".into());
    let point = |v: u32| -> Result<[f64; 3]> {
        let p = points.get(3 * v as usize..3 * v as usize + 3).ok_or_else(missing)?;
        Ok([p[0], p[1], p[2]])
    };
    let mut normals = Vec::with_capacity(sizes.len());
    let mut sides: Vec<(u64, u32)> = Vec::with_capacity(corners.len()); // (edge, face)
    let edge = |a: u32, b: u32| (u64::from(a.min(b)) << 32) | u64::from(a.max(b));
    let mut at = 0;
    for (face, &n) in sizes.iter().enumerate() {
        let of = corners.get(at..at + n as usize).ok_or_else(missing)?;
        at += n as usize;
        normals.push(match of {
            [a, b, c, ..] => direction(point(*a)?, point(*b)?, point(*c)?),
            _ => [0.0; 3],
        });
        sides.extend((0..of.len()).map(|k| (edge(of[k], of[(k + 1) % of.len()]), face as u32)));
    }
    sides.sort_unstable();
    // the largest cosine two faces may have and still meet in a hard edge
    let cosine_of = |a: &f64| if *a <= 0.0 { 2.0 } else if *a >= 180.0 { -2.0 } else { a.to_radians().cos() + 1e-6 };
    let cosines: Vec<f64> = angles.iter().map(cosine_of).collect();
    let limit = |face: u32| -> Result<f64> {
        let m = *face_materials.get(face as usize).ok_or_else(missing)?;
        Ok(cosines.get(m as usize).copied().unwrap_or(-2.0))
    };
    let mut out = Vec::with_capacity(edges.len() / 2);
    for e in edges.chunks_exact(2) {
        let key = edge(e[0], e[1]);
        let from = sides.partition_point(|s| s.0 < key);
        let around = &sides[from..from + sides[from..].iter().take_while(|s| s.0 == key).count()];
        let mut hard = false;
        for (i, a) in around.iter().enumerate() {
            for b in &around[i + 1..] {
                let (m, n) = (normals[a.1 as usize], normals[b.1 as usize]);
                let cosine = m[0] * n[0] + m[1] * n[1] + m[2] * n[2];
                hard |= cosine <= limit(a.1)?.max(limit(b.1)?);
            }
        }
        out.push(hard);
    }
    Ok(out)
}

/// The unit normal of a triangle, 0 for one without an area
fn direction(a: [f64; 3], b: [f64; 3], c: [f64; 3]) -> [f64; 3] {
    let (u, v) = ([b[0] - a[0], b[1] - a[1], b[2] - a[2]], [c[0] - a[0], c[1] - a[1], c[2] - a[2]]);
    let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    let length = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
    if length > 0.0 { n.map(|x| x / length) } else { [0.0; 3] }
}

/// A shape key's coordinates: `basis` (flat Blender coordinates, doubles) plus Morph deltas (`indices` the vertices,
/// `offsets` their Daz cm x, y, z), each delta `axes.vector_to_blender` in metres, added in doubles and rounded to
/// float32 once (a vertex given twice takes its last delta alone)
pub fn key_coordinates<T: Copy + Into<f64>>(basis: &[f64], indices: &[i64], offsets: &[T]) -> Result<Vec<f32>> {
    if basis.len() % 3 != 0 {
        return Err(Error::Value(format!("cannot reshape array of size {} into shape (3)", basis.len())));
    }
    if offsets.len() != 3 * indices.len() {
        return Err(Error::Value(format!("{} offsets for {} vertices", offsets.len(), indices.len())));
    }
    let n = (basis.len() / 3) as i64;
    let s = DAZ_TO_BLENDER_SCALE;
    let mut co = basis.to_vec();
    for (j, &i) in indices.iter().enumerate() {
        // numpy's fancy index: a negative one counts from the end
        let at = if i < 0 { i + n } else { i };
        if !(0..n).contains(&at) {
            return Err(Error::Index(format!("index {i} is out of bounds for axis 0 with size {n}")));
        }
        let (at, d) = (3 * at as usize, &offsets[3 * j..3 * j + 3]);
        let (dx, dy, dz) = (d[0].into(), d[1].into(), d[2].into());
        co[at] = basis[at] + dx * s;
        co[at + 1] = basis[at + 1] + -(dz * s);
        co[at + 2] = basis[at + 2] + dy * s;
    }
    Ok(to_f32(&co))
}

/// cm; bone centres of a fitted figure and of the figure it follows this close are the same
pub const FOLLOWER_OFFSET_CM: f64 = 1e-5;

/// A bone of a fitted figure that the figure it follows has too: both centres (Daz cm) and the vertices it moves
pub struct Follow {
    pub center: [f64; 3],
    pub target: [f64; 3],
    pub weights: Vec<(usize, f64)>,
}

/// The rest shape of a fitted figure with Daz's follow offsets, and each bone's offset (the largest component, None for
/// a bone whose centres agree): a follower bone takes the target bone's transform about the follower's own centre, so
/// where the two centres differ Daz moves the weighted vertices by the difference. None: no bone differs.
#[allow(clippy::type_complexity)]
pub fn follower_rest(vertices: &[f64], bones: &[Follow]) -> Result<Option<(Vec<f64>, Vec<Option<f64>>)>> {
    let mut moved: Option<Vec<f64>> = None;
    let mut offsets = Vec::with_capacity(bones.len());
    for b in bones {
        let d: [f64; 3] = std::array::from_fn(|i| b.target[i] - b.center[i]);
        let offset = d.iter().fold(0.0, |m: f64, x| m.max(x.abs()));
        if offset <= FOLLOWER_OFFSET_CM {
            offsets.push(None);
            continue;
        }
        offsets.push(Some(offset));
        let out = moved.get_or_insert_with(|| vertices.to_vec());
        for &(i, w) in &b.weights {
            let v = out.get_mut(3 * i..3 * i + 3).ok_or_else(|| Error::Index("list index out of range".into()))?;
            for k in 0..3 {
                v[k] += w * d[k];
            }
        }
    }
    Ok(moved.map(|m| (m, offsets)))
}

/// A bone's weights as `VertexGroup.add` takes them: each weight once, in the order first met, with its vertices
pub fn weight_groups(entries: &[(usize, f64)]) -> Vec<(f64, Vec<usize>)> {
    let mut at: HashMap<u64, usize> = HashMap::new();
    let mut out: Vec<(f64, Vec<usize>)> = Vec::new();
    for &(i, w) in entries {
        // -0.0 is 0.0
        let k = *at.entry((w + 0.0).to_bits()).or_insert_with(|| {
            out.push((w, Vec::new()));
            out.len() - 1
        });
        out[k].1.push(i);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn points_and_keys_as_the_importer_made_them() {
        let p = points_to_blender(&[100.0, 50.0, -25.0, 1.0, 2.0, 3.0]);
        assert_eq!(p, vec![1.0, 0.25, 0.5, 0.01, -0.03, 0.02]);
        // a delta moves its vertex, converted like a vector; a vertex given twice takes its last delta alone
        let k = key_coordinates(&p, &[1, 0, 0], &[0.0f32, 0.0, 0.0, 10.0, 20.0, 30.0, 1.0, 2.0, 3.0]).unwrap();
        let want = [1.0 + 0.01, 0.25 + -(3.0f32 as f64 * 0.01), 0.5 + 2.0f32 as f64 * 0.01, 0.01, -0.03, 0.02];
        assert_eq!(k, want.map(|x| x as f32).to_vec());
        assert!(matches!(key_coordinates(&p, &[2], &[0.0f32; 3]), Err(Error::Index(_))));
        assert_eq!(key_coordinates(&p, &[-1], &[100.0f32, 0.0, 0.0]).unwrap()[3], 1.01f32);
    }

    #[test]
    fn loops_and_uvs() {
        assert_eq!(loop_starts(&[4, 3, 5]).unwrap(), vec![0, 4, 7]);
        assert!(matches!(loop_starts(&[u32::MAX, 1]), Err(Error::Overflow(_))));
        assert!(matches!(to_i32(&[u32::MAX]), Err(Error::Overflow(_))));
        let uv = uv_loops(&[0.0f32, 0.5, 1.0, 0.25], &[1, 0, 1]).unwrap();
        assert_eq!(uv, vec![1.0, 0.25, 0.0, 0.5, 1.0, 0.25]);
        assert!(matches!(uv_loops(&[0.0f32, 0.5], &[1]), Err(Error::Index(_))));
    }

    #[test]
    fn follower_moves_by_the_centres_difference() {
        let vertices = [0.0, 0.0, 0.0, 1.0, 2.0, 3.0];
        let follow = |target: [f64; 3], weights: &[(usize, f64)]| Follow { center: [0.0, 10.0, 0.0], target, weights: weights.to_vec() };
        // half of (0, 2, -4) for vertex 1, and all of a second bone's (1, 0, 0); a bone 1e-5 cm off moves nothing
        let bones = [
            follow([0.0, 12.0, -4.0], &[(1, 0.5)]),
            follow([1e-5, 10.0, 0.0], &[(0, 1.0)]),
            follow([1.0, 10.0, 0.0], &[(1, 1.0)]),
        ];
        let (moved, offsets) = follower_rest(&vertices, &bones).unwrap().unwrap();
        assert_eq!(moved, [0.0, 0.0, 0.0, 2.0, 3.0, 1.0]);
        assert_eq!(offsets, [Some(4.0), None, Some(1.0)]);
        assert!(follower_rest(&vertices, &bones[1..2]).unwrap().is_none());
        assert!(matches!(follower_rest(&vertices, &[follow([1.0, 0.0, 0.0], &[(2, 1.0)])]), Err(Error::Index(_))));
    }

    #[test]
    fn weights_grouped_in_the_order_met() {
        let groups = weight_groups(&[(4, 0.25), (1, 1.0), (0, 0.25), (7, 0.0), (8, -0.0), (2, 1.0)]);
        assert_eq!(groups, [(0.25, vec![4, 0]), (1.0, vec![1, 2]), (0.0, vec![7, 8])]);
    }
}
