// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The binary strand file of a Strands record (spec/FORMAT.md "Strands"; plan item 8.2), and what Blender's curves
//! need besides: radii, and each strand's place on the surface it moves with.
//!
//! Layout, little-endian, no header: `strand_count` uint32 point counts, `strand_count` uint32 material indices, then
//! `point_count` x 3 float32 coordinates (Daz cm, Y up), strand after strand, root first.

use crate::num::{self, Num};
use crate::{Error, Result, buffers, slice_bounds};
use std::array::from_fn;

const MIN_POINTS: i64 = 2;
/// Daz line widths are in millimetres.
const LINE_WIDTH_TO_M: f64 = 0.001;
/// What a length or a determinant below it counts as, so that nothing is divided by 0
const EPS: f64 = 1e-12;

/// A strand file's contents: point counts and material indices per strand, coordinates flat (x, y, z, x, ...).
#[derive(Debug, Default, PartialEq)]
pub struct Strands {
    pub counts: Vec<u32>,
    pub materials: Vec<u32>,
    pub points: Vec<f32>,
}

pub fn file_size(strand_count: Num, point_count: Num) -> Num {
    Num::Int(8) * strand_count + Num::Int(12) * point_count
}

/// Bytes of the file.
pub fn pack(s: &Strands) -> Result<Vec<u8>> {
    let total: u64 = s.counts.iter().map(|&c| c as u64).sum();
    if s.counts.len() != s.materials.len() || s.points.len() as u64 != 3 * total {
        return Err(Error::Strands(format!(
            "{} counts, {} materials, {} coordinates for {} points",
            s.counts.len(),
            s.materials.len(),
            s.points.len(),
            total
        )));
    }
    let mut out = Vec::with_capacity(4 * (2 * s.counts.len() + s.points.len()));
    for v in s.counts.iter().chain(&s.materials) {
        out.extend_from_slice(&v.to_le_bytes());
    }
    for v in &s.points {
        out.extend_from_slice(&v.to_le_bytes());
    }
    Ok(out)
}

fn words(data: &[u8]) -> Result<impl Iterator<Item = [u8; 4]> + '_> {
    if data.len() % 4 != 0 {
        return Err(Error::Value("bytes length not a multiple of item size".into()));
    }
    Ok(data.chunks_exact(4).map(|c| [c[0], c[1], c[2], c[3]]))
}

/// The file's contents from its bytes, which must be the size the counts give (Python's slicing for odd counts).
pub fn unpack(data: &[u8], strand_count: i64, point_count: i64) -> Result<Strands> {
    let want = 8 * strand_count as i128 + 12 * point_count as i128;
    if data.len() as i128 != want {
        return Err(Error::Strands(format!(
            "{} bytes, expected {want} for {strand_count} strands, {point_count} points",
            data.len()
        )));
    }
    let s = 4 * strand_count as i128;
    let n = data.len() as i128;
    let part = |lo: i128, hi: i128| {
        let (a, b) = slice_bounds(data.len(), lo, hi);
        &data[a..b]
    };
    Ok(Strands {
        counts: words(part(0, s))?.map(u32::from_le_bytes).collect(),
        materials: words(part(s, 2 * s))?.map(u32::from_le_bytes).collect(),
        points: words(part(2 * s, n))?.map(f32::from_le_bytes).collect(),
    })
}

/// `min` or `max` of numbers as Python finds it (the first of equals; `better(item, best)` replaces)
fn extreme(items: &[Num], better: impl Fn(Num, Num) -> bool) -> Num {
    let mut best = items[0];
    for &item in &items[1..] {
        if better(item, best) {
            best = item;
        }
    }
    best
}

/// Problems with the file's contents (empty when fine). Numbers as the caller has them (Python's lists or arrays).
pub fn check(counts: &[Num], materials: &[Num], points: &[f64], n_materials: Num) -> Vec<String> {
    let mut errors = Vec::new();
    if !counts.is_empty() && extreme(counts, |a, b| a < b) < Num::Int(MIN_POINTS) {
        errors.push(format!("a strand has fewer than {MIN_POINTS} points"));
    }
    let total = num::sum(counts.iter().copied());
    if total * Num::Int(3) != Num::Int(points.len() as i64) {
        errors.push(format!("point counts add up to {}, the file has {} points", total.py_str(), points.len() / 3));
    }
    if !materials.is_empty() && extreme(materials, |a, b| a > b) >= n_materials {
        errors.push(format!("a material index is out of range ({} materials)", n_materials.py_str()));
    }
    if !points.iter().all(|p| p.is_finite()) {
        errors.push("a coordinate is not finite".into());
    }
    errors
}

/// `check` of a file as read
pub fn check_read(s: &Strands, n_materials: usize) -> Vec<String> {
    let ints = |v: &[u32]| v.iter().map(|&c| Num::Int(c as i64)).collect::<Vec<_>>();
    let points: Vec<f64> = s.points.iter().map(|&p| p as f64).collect();
    check(&ints(&s.counts), &ints(&s.materials), &points, Num::Int(n_materials as i64))
}

/// Writes the file at `path`, making its folder.
pub fn write(path: &str, s: &Strands) -> Result<()> {
    let data = pack(s)?;
    let p = std::path::Path::new(path);
    if let Some(dir) = p.parent().filter(|d| !d.as_os_str().is_empty()) {
        std::fs::create_dir_all(dir).map_err(|error| crate::io_error(error, &dir.display().to_string()))?;
    }
    std::fs::write(p, data).map_err(|error| crate::io_error(error, &path.to_string()))
}

/// Reads the file at `path` (record `file`, its counts and the object's material count), checked.
pub fn read(path: &str, file: &str, strand_count: i64, point_count: i64, n_materials: usize) -> Result<Strands> {
    let data = std::fs::read(path).map_err(|error| crate::io_error(error, &path.to_string()))?;
    let s = unpack(&data, strand_count, point_count)?;
    let errors = check_read(&s, n_materials);
    if !errors.is_empty() {
        return Err(Error::Strands(format!("{file}: {}", errors.join("; "))));
    }
    Ok(s)
}

/// The radius (metres) of every point: half the line width, from its strand's material's at the root to that at the tip.
/// `widths`: a material's (root, tip) line widths in millimetres.
pub fn radii(counts: &[u32], materials: &[u32], widths: &[[f64; 2]]) -> Result<Vec<f32>> {
    let mut out = Vec::with_capacity(counts.iter().map(|&c| c as usize).sum());
    for (&count, &material) in counts.iter().zip(materials) {
        let [root, tip] = *widths.get(material as usize).ok_or_else(|| Error::Index("list index out of range".into()))?;
        for i in 0..count {
            let t = f64::from(i) / f64::from(count.max(2) - 1);
            let width = root * (1.0 - t) + tip * t;
            out.push((0.5 * width * LINE_WIDTH_TO_M) as f32);
        }
    }
    Ok(out)
}

// ------------------------------------------------------------------ strands on their surface

pub type Vec3 = [f64; 3];
/// The first three rows of a 4 x 4 matrix
pub type Affine = [[f64; 4]; 3];

/// The surface strands move with, at rest
pub struct Surface<'a> {
    /// x, y, z of each vertex, in the surface's own space
    pub vertices: &'a [f32],
    pub triangles: &'a [[i32; 3]],
    pub to_world: Affine,
}

/// Where strands are on a surface
#[derive(Debug, PartialEq)]
pub struct Bound {
    /// per strand: the vertices of the triangle its root is nearest to, one list per corner
    pub corners: [Vec<i32>; 3],
    /// per strand: the barycentric coordinates in it of the spot nearest to the root
    pub barycentric: Vec<f32>,
    /// per point: x, y, z in the triangle's frame (origin at that spot, X along the first edge, Z the face normal)
    pub local: Vec<f32>,
}

/// Binds strands (`points` as in the file, Daz cm in world space) to `surface`; `to_object` brings Blender's world
/// space into that of the curves. `nearest(vertices, triangles, roots)`, all in the curves' space, finds for each root
/// the triangle it is nearest to and the spot in it (Blender's BVH tree).
pub fn bind(
    counts: &[u32],
    points: &[f32],
    to_object: &Affine,
    surface: &Surface,
    nearest: impl FnOnce(&[Vec3], &[[i32; 3]], &[Vec3]) -> Result<Vec<(usize, Vec3)>>,
) -> Result<Bound> {
    let vertices: Vec<Vec3> = surface
        .vertices
        .as_chunks::<3>()
        .0
        .iter()
        .map(|v| place(to_object, place(&surface.to_world, v.map(f64::from))))
        .collect();
    let points: Vec<f64> = points.iter().map(|&x| f64::from(x)).collect();
    let points: Vec<Vec3> = buffers::points_to_blender(&points).as_chunks::<3>().0.iter().map(|&p| place(to_object, p)).collect();
    let mut strands = Vec::with_capacity(counts.len());
    let mut rest = &points[..];
    for &count in counts {
        let (strand, after) = rest
            .split_at_checked(count as usize)
            .filter(|(strand, _)| !strand.is_empty())
            .ok_or_else(|| Error::Strands("the points do not fit the point counts".into()))?;
        strands.push(strand);
        rest = after;
    }
    let roots: Vec<Vec3> = strands.iter().map(|s| s[0]).collect();
    let found = nearest(&vertices, surface.triangles, &roots)?;
    if found.len() != strands.len() {
        return Err(Error::Value(format!("{} spots for {} strands", found.len(), strands.len())));
    }

    let mut out = Bound {
        corners: from_fn(|_| Vec::with_capacity(strands.len())),
        barycentric: Vec::with_capacity(3 * strands.len()),
        local: Vec::with_capacity(3 * points.len()),
    };
    let outside = || Error::Index("list index out of range".into());
    for (strand, (index, spot)) in strands.iter().zip(found) {
        let triangle = *surface.triangles.get(index).ok_or_else(outside)?;
        let mut at = [[0.0; 3]; 3];
        for ((corner, list), v) in at.iter_mut().zip(&mut out.corners).zip(triangle) {
            *corner = *usize::try_from(v).ok().and_then(|v| vertices.get(v)).ok_or_else(outside)?;
            list.push(v);
        }
        let weights = barycentric(spot, at);
        let [a, b, c] = at;
        let origin: Vec3 = from_fn(|k| weights[0] * a[k] + weights[1] * b[k] + weights[2] * c[k]);
        let frame = frame(at);
        out.barycentric.extend(weights.map(|w| w as f32));
        for p in *strand {
            let d = minus(*p, origin);
            out.local.extend(frame.map(|axis| dot(d, axis) as f32));
        }
    }
    Ok(out)
}

fn place(m: &Affine, p: Vec3) -> Vec3 {
    from_fn(|k| 0.0 + p[0] * m[k][0] + p[1] * m[k][1] + p[2] * m[k][2] + m[k][3])
}

fn minus(a: Vec3, b: Vec3) -> Vec3 {
    from_fn(|k| a[k] - b[k])
}

/// From 0.0 on, so that it is never -0.0
fn dot(a: Vec3, b: Vec3) -> f64 {
    0.0 + a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn cross(a: Vec3, b: Vec3) -> Vec3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn unit(a: Vec3) -> Vec3 {
    let length = dot(a, a).sqrt().max(EPS);
    a.map(|x| x / length)
}

/// The axes of a triangle: X along its first edge, Y, Z its normal. The nodes of blender/ropeway/hair.py work out the
/// same from the surface as it moves.
fn frame([a, b, c]: [Vec3; 3]) -> [Vec3; 3] {
    let edge = minus(b, a);
    let z = unit(cross(edge, minus(c, a)));
    let x = unit(edge);
    [x, cross(z, x), z]
}

fn barycentric(p: Vec3, [a, b, c]: [Vec3; 3]) -> Vec3 {
    let (ab, ac, ap) = (minus(b, a), minus(c, a), minus(p, a));
    let (d00, d01, d11) = (dot(ab, ab), dot(ab, ac), dot(ac, ac));
    let (d20, d21) = (dot(ap, ab), dot(ap, ac));
    let area = d00 * d11 - d01 * d01;
    let area = if area.abs() < EPS { EPS } else { area };
    let (v, w) = ((d11 * d20 - d01 * d21) / area, (d00 * d21 - d01 * d20) / area);
    [1.0 - v - w, v, w]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn layout_and_checks() {
        let s = Strands { counts: vec![2, 3], materials: vec![1, 0], points: (0..15).map(|i| i as f32).collect() };
        let data = pack(&s).unwrap();
        assert_eq!(data.len() as i64, file_size(Num::Int(2), Num::Int(5)).f() as i64);
        assert_eq!(&data[..8], &[2, 0, 0, 0, 3, 0, 0, 0]);
        assert_eq!(unpack(&data, 2, 5).unwrap(), s);
        assert!(matches!(unpack(&data, 2, 4), Err(Error::Strands(m)) if m == "76 bytes, expected 64 for 2 strands, 4 points"));
        let s1 = Strands { counts: vec![2], materials: vec![0, 0], points: vec![0.0; 6] };
        assert!(pack(&s1).is_err());
        let i = |v: &[i64]| v.iter().map(|&c| Num::Int(c)).collect::<Vec<_>>();
        assert!(check(&i(&[1, 3]), &i(&[0, 0]), &[0.0; 12], Num::Int(1))[0].contains("fewer than 2 points"));
        assert!(check(&i(&[2]), &i(&[2]), &[0.0; 6], Num::Int(2))[0].contains("out of range (2 materials)"));
        let mut nan = vec![0.0; 5];
        nan.push(f64::NAN);
        assert!(check(&i(&[2]), &i(&[0]), &nan, Num::Int(1))[0].contains("not finite"));
        assert_eq!(check(&i(&[2]), &i(&[0]), &[0.0; 9], Num::Int(1))[0], "point counts add up to 2, the file has 3 points");
        assert!(check(&[], &[], &[], Num::Int(0)).is_empty());
    }
}
