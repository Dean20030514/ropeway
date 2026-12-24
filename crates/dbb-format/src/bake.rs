// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Sculpted detail as displacement maps (spec/FORMAT.md "Displacement maps"; Ferry plan item 8.3): how far a mesh of
//! quads lies from its reference along the reference's normals, rasterized per material into 16-bit greyscale PNG
//! files. `blender/ropeway/bake.py` makes the two shapes; until root plan item 78 it did this too, with numpy.
//!
//! The arithmetic is numpy's in the same order, so the maps are the same bit for bit: float64, except the pictures and
//! their encoding (float32). A comment says where another order would change them.

use crate::num::{self, Num};
use crate::{Error, Result, png};
use std::array::from_fn;
use std::collections::BTreeSet;

/// A material whose detail (cm) stays below this has none (Genesis 9's HD shape comes back within 4e-5).
const NOTHING_CM: f64 = 0.001;
/// Pixels the maps are grown past the UV islands, against seams under mip-mapping
const DILATE_PX: usize = 8;
/// The least and the most a "small" triangle may be wide, in pixels (`rasterize`)
const SMALL_PX: (f64, f64) = (4.0, 16.0);
/// A pixel is in a triangle when none of its barycentric weights is below this.
const EDGE: f64 = -1e-6;

type Vec3 = [f64; 3];

/// The map of one material
pub struct Map {
    pub material: i32,
    /// Grey 0 stands for minus this, 65535 for plus this; an int from 1 m on, as Python's `10 ** e` made it.
    pub limit_cm: Num,
    /// The largest distance at the material's points; the map's values lie between those.
    pub max_cm: f64,
    /// Filled pixels, the margin around the UV islands included
    pub pixels: usize,
    pub png: Vec<u8>,
}

/// What [`displacement`] measured, in cm
pub struct Detail {
    /// The largest distance of any point along its normal, and beside it
    pub max_cm: f64,
    pub tangential_cm: f64,
    /// The materials with detail, by index
    pub maps: Vec<Map>,
    /// The materials with detail but no UV area to bake it into, by index
    pub no_area: Vec<i32>,
}

/// The detail of `points` over `reference` (x, y, z of each, metres) and its maps, `size` x `size` pixels each.
/// Per quad: `quads` the points of its four corners, `uv` their u, v, `materials` its material index.
pub fn displacement(
    points: &[f32],
    reference: &[f32],
    quads: &[i32],
    uv: &[f32],
    materials: &[i32],
    size: usize,
) -> Result<Detail> {
    if points.len() != reference.len() || quads.len() != 4 * materials.len() || uv.len() != 2 * quads.len() {
        return Err(Error::Value("the arrays of the mesh do not fit together".into()));
    }
    let (points, reference) = (points.as_chunks::<3>().0, reference.as_chunks::<3>().0);
    if let Some(i) = quads.iter().find(|&&i| i < 0 || i as usize >= points.len()) {
        return Err(Error::Index(format!("index {i} is out of bounds for axis 0 with size {}", points.len())));
    }
    let (quads, uv) = (quads.as_chunks::<4>().0, uv.as_chunks::<2>().0.as_chunks::<4>().0);

    let mut found = Detail { max_cm: 0.0, tangential_cm: 0.0, maps: Vec::new(), no_area: Vec::new() };
    let mut height = Vec::with_capacity(points.len());
    for ((p, r), n) in points.iter().zip(reference).zip(vertex_normals(reference, quads)) {
        let d: Vec3 = from_fn(|k| (f64::from(p[k]) - f64::from(r[k])) * 100.0);
        let h = dot(d, n);
        let beside: Vec3 = from_fn(|k| d[k] - h * n[k]);
        found.max_cm = larger(found.max_cm, h.abs());
        found.tangential_cm = larger(found.tangential_cm, dot(beside, beside).sqrt());
        height.push(h);
    }

    for material in materials.iter().copied().collect::<BTreeSet<i32>>() {
        let own: Vec<usize> = (0..quads.len()).filter(|&q| materials[q] == material).collect();
        let heights = |q: usize| quads[q].map(|i| height[i as usize]);
        let max_cm = own.iter().flat_map(|&q| heights(q)).fold(0.0, |m, h| larger(m, h.abs()));
        if max_cm < NOTHING_CM {
            continue;
        }
        let tile: [f64; 2] = from_fn(|k| median(own.iter().flat_map(|&q| uv[q].map(|c| c[k])).collect()).floor());
        let pixel = |[u, v]: [f32; 2]| {
            let (u, v) = (f64::from(u) - tile[0], f64::from(v) - tile[1]);
            [u * size as f64 - 0.5, (1.0 - v) * size as f64 - 0.5]
        };
        // the first triangle of every quad, then the second of every quad: where they overlap the last one stays
        let triangles = [[0, 1, 2], [0, 2, 3]].into_iter().flat_map(|corners: [usize; 3]| {
            let (own, pixel, heights) = (&own, &pixel, &heights);
            own.iter().map(move |&q| Triangle {
                at: corners.map(|c| pixel(uv[q][c])),
                value: corners.map(|c| heights(q)[c]),
            })
        });
        let (mut img, mut mask) = rasterize(triangles, size);
        if !mask.contains(&true) {
            found.no_area.push(material);
            continue;
        }
        dilate(&mut img, &mut mask, size);
        let limit_cm = nice_range(max_cm)?;
        found.maps.push(Map {
            material,
            limit_cm,
            max_cm,
            pixels: mask.iter().filter(|&&m| m).count(),
            png: png::encode_gray16_raw(size as i64, size as i64, &encode(&img, limit_cm.f()))?,
        });
    }
    Ok(found)
}

fn dot(a: Vec3, b: Vec3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// The larger one, NaN when one of them is (`numpy.maximum`)
fn larger(a: f64, b: f64) -> f64 {
    if b > a || b.is_nan() { b } else { a }
}

/// The median of an even number of values, NaN when one of them is (`numpy.median`)
fn median(mut values: Vec<f32>) -> f64 {
    if values.iter().any(|v| v.is_nan()) {
        return f64::NAN;
    }
    values.sort_unstable_by(f32::total_cmp);
    let at = values.len() / 2;
    (f64::from(values[at - 1]) + f64::from(values[at])) / 2.0
}

/// `numpy.percentile(values, 99)`; 0 when there are none
fn percentile_99(mut values: Vec<f64>) -> f64 {
    if values.is_empty() {
        return 0.0;
    }
    values.sort_unstable_by(f64::total_cmp);
    let at = (values.len() - 1) as f64 * 0.99;
    let (a, b) = (values[at as usize], values[(at as usize + 1).min(values.len() - 1)]);
    let t = at.fract();
    if t < 0.5 { a + (b - a) * t } else { b - (b - a) * (1.0 - t) }
}

/// Area-weighted unit normals of the points of a quad mesh, 0 at a point without a quad
fn vertex_normals(points: &[[f32; 3]], quads: &[[i32; 4]]) -> Vec<Vec3> {
    let faces: Vec<Vec3> = quads
        .iter()
        .map(|q| {
            let [a, b, c, d] = q.map(|i| points[i as usize].map(f64::from));
            let (u, v): (Vec3, Vec3) = (from_fn(|k| c[k] - a[k]), from_fn(|k| d[k] - b[k]));
            [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        })
        .collect();
    let mut normals = vec![[0.0; 3]; points.len()];
    for corner in 0..4 {
        // a sum of its own per corner: adding the quads straight into `normals` rounds differently
        let mut sum = vec![[0.0; 3]; points.len()];
        for (quad, face) in quads.iter().zip(&faces) {
            add(&mut sum[quad[corner] as usize], face);
        }
        for (n, s) in normals.iter_mut().zip(&sum) {
            add(n, s);
        }
    }
    for n in &mut normals {
        let length = dot(*n, *n).sqrt();
        if length != 0.0 {
            *n = n.map(|x| x / length);
        }
    }
    normals
}

fn add(to: &mut Vec3, v: &Vec3) {
    for k in 0..3 {
        to[k] += v[k];
    }
}

/// A triangle on a map: its corners in pixels (the centre of the top left pixel is 0, 0) and the value at each
#[derive(Clone, Copy)]
struct Triangle {
    at: [[f64; 2]; 3],
    value: Vec3,
}

/// The values interpolated over the triangles at the pixel centres in them, and which pixels are filled; of triangles
/// on the same pixel the last one drawn stays.
///
/// Small triangles are drawn before the others and tested over a box of `small` x `small` pixels, which can reach past
/// their last pixel to one that is outside by less than EDGE; the others only from their first to their last pixel.
/// numpy took most of a subdivided figure's triangles together that way: both rules show in the maps.
fn rasterize(triangles: impl Iterator<Item = Triangle> + Clone, size: usize) -> (Vec<f32>, Vec<bool>) {
    let (mut img, mut mask) = (vec![0.0f32; size * size], vec![false; size * size]);
    // with the first and the last pixel (x, y) between its corners and the larger side of that box, unless it has none
    let drawn = triangles.filter_map(|t| {
        let [a, b, c] = t.at;
        let first: [f64; 2] = from_fn(|k| a[k].min(b[k]).min(c[k]).ceil());
        let last: [f64; 2] = from_fn(|k| a[k].max(b[k]).max(c[k]).floor());
        let widest = (last[0] - first[0]).max(last[1] - first[1]) + 1.0;
        (last[0] >= first[0] && last[1] >= first[1]).then_some((t, first, last, widest))
    });
    let widths = drawn.clone().map(|(.., widest)| widest).collect();
    let small = percentile_99(widths).clamp(SMALL_PX.0, SMALL_PX.1).trunc();
    for small_ones in [true, false] {
        for (t, first, last, widest) in drawn.clone() {
            if (widest <= small) != small_ones {
                continue;
            }
            let end = if small_ones { first.map(|p| p + small) } else { last.map(|p| p + 1.0) };
            let [columns, rows] = from_fn(|k| first[k].max(0.0) as usize..end[k].clamp(0.0, size as f64) as usize);
            let ([a, b, c], [va, vb, vc]) = (t.at, t.value);
            let area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
            for row in rows {
                for column in columns.clone() {
                    let (x, y) = (column as f64, row as f64);
                    let wa = ((c[0] - b[0]) * (y - b[1]) - (c[1] - b[1]) * (x - b[0])) / area;
                    let wb = ((a[0] - c[0]) * (y - c[1]) - (a[1] - c[1]) * (x - c[0])) / area;
                    let wc = 1.0 - wa - wb;
                    // never when the area is 0: then one of them is NaN or minus infinity
                    if wa >= EDGE && wb >= EDGE && wc >= EDGE {
                        img[row * size + column] = (wa * va + wb * vb + wc * vc) as f32;
                        mask[row * size + column] = true;
                    }
                }
            }
        }
    }
    (img, mask)
}

/// Grows the filled pixels by DILATE_PX, one pixel a round: each new pixel is the mean of the neighbours that were
/// filled before the round, added up row by row.
fn dilate(img: &mut [f32], mask: &mut [bool], size: usize) {
    let near = |i: usize| i.saturating_sub(1)..(i + 2).min(size);
    for _ in 0..DILATE_PX {
        let mut grown = Vec::new();
        for i in (0..mask.len()).filter(|&i| !mask[i]) {
            let (mut total, mut count) = (0.0, 0);
            for row in near(i / size) {
                for j in near(i % size).map(|column| row * size + column) {
                    if mask[j] {
                        total += f64::from(img[j]);
                        count += 1;
                    }
                }
            }
            if count > 0 {
                grown.push((i, (total / f64::from(count)) as f32));
            }
        }
        for (i, value) in grown {
            (img[i], mask[i]) = (value, true);
        }
    }
}

/// A round-ish limit above `m` (3 significant digits), so that the range reads well in Daz
fn nice_range(m: f64) -> Result<Num> {
    let e = num::floor(num::log10(m)?)? as i64 - 2;
    let step = num::pow(Num::Int(10), Num::Int(e))?;
    Ok(Num::Int((m / step.f() * 1.0001).ceil() as i64) * step)
}

/// The 16-bit grey values (big-endian) of displacements in [-limit, limit]
fn encode(img: &[f32], limit: f64) -> Vec<u8> {
    let range = (2.0 * limit) as f32;
    img.iter()
        .flat_map(|v| {
            let grey = ((0.5 + v / range) * 65535.0).round_ties_even();
            (grey.clamp(0.0, 65535.0) as u16).to_be_bytes()
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The unit square (metres, counterclockwise from 0, 0 seen from +Z) at height z
    fn square(z: f32) -> [f32; 12] {
        [0.0, 0.0, z, 1.0, 0.0, z, 1.0, 1.0, z, 0.0, 1.0, z]
    }

    /// The whole tile: the same four corners as UVs
    const TILE: [f32; 8] = [0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0];

    fn triangle(at: [[f64; 2]; 3], value: f64) -> Triangle {
        Triangle { at, value: [value; 3] }
    }

    fn filled(mask: &[bool]) -> Vec<usize> {
        (0..mask.len()).filter(|&i| mask[i]).collect()
    }

    fn grey(map: &Map) -> Vec<u16> {
        png::decode_gray16(&map.png, "map").unwrap().2
    }

    #[test]
    fn normals_are_weighted_by_area() {
        // two quads on the edge 0-1: 1 x 3 in the plane z = 0 (twice its area along +Z: 6) and 1 x 4 in y = 0 (8, -Y)
        // (point 6 is in neither)
        let up = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 3.0, 0.0], [0.0, 3.0, 0.0]];
        let front = [[1.0, 0.0, 4.0], [0.0, 0.0, 4.0]];
        let points = [&up[..], &front, &[[9.0, 9.0, 9.0]]].concat();
        let n = vertex_normals(&points, &[[0, 1, 2, 3], [0, 1, 4, 5]]);
        let (edge, up, front) = ([0.0, -0.8, 0.6], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]);
        assert_eq!(n, [edge, edge, up, up, front, front, [0.0; 3]]);
    }

    #[test]
    fn a_square_in_two_triangles() {
        // 4 x 4 pixels: the tile's corners are half a pixel outside the outer pixels' centres; the value is 4 u
        let (nw, ne, se, sw) = ([-0.5, -0.5], [3.5, -0.5], [3.5, 3.5], [-0.5, 3.5]);
        let two = [([sw, se, ne], [0.0, 4.0, 4.0]), ([sw, ne, nw], [0.0, 4.0, 0.0])];
        let two = two.map(|(at, value)| Triangle { at, value });
        let (img, mask) = rasterize(two.into_iter(), 4);
        assert_eq!(img, [0.5, 1.5, 2.5, 3.5].repeat(4));
        assert!(mask.iter().all(|&m| m));
        // the pixels on the shared edge are in both triangles: the second one's value stays
        let two = [triangle([sw, se, ne], 1.0), triangle([sw, ne, nw], 2.0)];
        let (img, _) = rasterize(two.into_iter(), 4);
        assert_eq!(img, [2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 1.0, 2.0, 2.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0]);
    }

    #[test]
    fn triangles_around_one_pixel_or_none() {
        // the centre of pixel 1, 1 is a quarter of the way to b and to c: 8 / 2 + 16 / 4 + 32 / 4
        let one = Triangle { at: [[0.75, 0.75], [1.75, 0.75], [0.75, 1.75]], value: [8.0, 16.0, 32.0] };
        let (img, mask) = rasterize([one].into_iter(), 4);
        assert_eq!((filled(&mask), img[5]), (vec![5], 16.0));
        // between the centres, outside the picture, without an area
        let none = [
            triangle([[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]], 1.0),
            triangle([[-9.0, -9.0], [-5.0, -9.0], [-9.0, -5.0]], 1.0),
            triangle([[0.0, 0.0], [1.0, 1.0], [2.0, 2.0]], 1.0),
        ];
        assert!(filled(&rasterize(none.into_iter(), 4).1).is_empty());
    }

    #[test]
    fn small_triangles_first_and_a_hair_wider() {
        // the right edge is 2^-22 pixels left of the centres of column n, less than EDGE of the width
        let short_of = |n: f64| [[-0.5, -0.5], [n - 0.5f64.powi(22), -0.5], [n - 0.5f64.powi(22), 1.5]];
        let reaches = |n: f64| rasterize([triangle(short_of(n), 1.0)].into_iter(), 32).1[n as usize];
        assert!(reaches(3.0)); // 3 pixels wide: a box of 4
        assert!(!reaches(20.0)); // 20 pixels wide: clipped to its last pixel, 19
        // 20 pixels wide and 1 pixel wide: the box is 16 pixels (percentile 99 of the widths: 20 - 19 * 0.01), so the
        // wide one is drawn last, although it comes first
        let corner = |width: f64| [[-0.5, -0.5], [width - 0.5, -0.5], [-0.5, width - 0.5]];
        let two = [triangle(corner(20.0), 1.0), triangle(corner(1.0), 2.0)];
        assert_eq!(rasterize(two.into_iter(), 32).0[0], 1.0);
    }

    #[test]
    fn numpys_statistics() {
        assert_eq!(median(vec![10.0, 1.0, 3.0, 2.0]), 2.5);
        assert!(median(vec![1.0, -f32::NAN, 3.0, 2.0]).is_nan());
        assert_eq!(percentile_99((0..=100).rev().map(f64::from).collect()), 99.0);
        assert_eq!(percentile_99(vec![7.0]), 7.0);
        assert_eq!(percentile_99(vec![]), 0.0);
        // 51 values: 49.5 of the way, half between the last two; 21 values: 19.8, 0.8 of the way from 4 to 14
        assert_eq!(percentile_99([vec![4.0; 50], vec![5.0]].concat()), 4.5);
        assert!((percentile_99([vec![4.0; 20], vec![14.0]].concat()) - 12.0).abs() < 1e-12);
        assert_eq!((larger(1.0, 2.0), larger(2.0, 1.0)), (2.0, 2.0));
        assert!(larger(1.0, f64::NAN).is_nan() && larger(f64::NAN, 1.0).is_nan());
    }

    #[test]
    fn dilation_averages_what_was_there_before_the_round() {
        // pixels 20, 20 and 20, 21 of 40 x 40 hold 1 and 4
        let (mut img, mut mask) = (vec![0.0; 1600], vec![false; 1600]);
        (img[820], mask[820], img[821], mask[821]) = (1.0, true, 4.0, true);
        dilate(&mut img, &mut mask, 40);
        assert_eq!(filled(&mask).len(), (1 + 16) * (2 + 16));
        assert_eq!(img[820 - 40 - 1..=820 - 40 + 2], [1.0, 2.5, 2.5, 4.0]); // the row above: one neighbour or both
        assert_eq!(img[820 - 80], 2.0); // two rows above: 1, 2.5 and 2.5
        assert_eq!((img[820 - 8 * 40 - 8], mask[820 - 9 * 40], mask[820 - 9]), (1.0, false, false));
        // at the edge of the picture nothing wraps around
        let (mut img, mut mask) = (vec![0.0; 400], vec![false; 400]);
        (img[19], mask[19]) = (3.0, true);
        dilate(&mut img, &mut mask, 20);
        assert_eq!((filled(&mask).len(), mask[20]), (9 * 9, false));
        assert_eq!((img[11], img[8 * 20 + 19], img[0]), (3.0, 3.0, 0.0));
    }

    #[test]
    fn ranges_and_grey_values() {
        assert!(matches!(nice_range(0.3), Ok(Num::Float(x)) if x == 301.0 * 0.001)); // 300.03 thousandths, rounded up
        assert!(matches!(nice_range(99.0), Ok(Num::Float(x)) if x == 991.0 * 0.1));
        // from 1 m on 10 ** e is an int in Python, and so is the range
        assert!(matches!(nice_range(100.0), Ok(Num::Int(101))));
        assert!(matches!(nice_range(150.0), Ok(Num::Int(151))));
        assert!(matches!(nice_range(1234.0), Ok(Num::Int(1240))));
        assert!(matches!(nice_range(f64::NAN), Err(Error::Value(_))));
        // 32767.5 to the even one, 16383.75 up, past the range clipped
        let want = [32768u16, 16384, 65535, 0, 65535, 0].map(u16::to_be_bytes).concat();
        assert_eq!(encode(&[0.0, -0.5, 1.0, -1.0, 2.0, -2.0], 1.0), want);
    }

    #[test]
    fn two_materials() {
        // one square lifted by 2^-9 m, one lowered by 2^-8 m, on UV tiles 1001 and 1013
        let points = [square(1.0 / 512.0), square(-1.0 / 256.0)].concat();
        let reference = [square(0.0), square(0.0)].concat();
        let moved: Vec<f32> = TILE.chunks(2).flat_map(|c| [c[0] + 2.0, c[1] + 1.0]).collect();
        let uv = [TILE.to_vec(), moved].concat();
        let d = displacement(&points, &reference, &[0, 1, 2, 3, 4, 5, 6, 7], &uv, &[3, 1], 8).unwrap();
        assert_eq!((d.max_cm, d.tangential_cm, d.no_area.len(), d.maps.len()), (0.390625, 0.0, 0, 2));
        let (low, high) = (&d.maps[0], &d.maps[1]);
        // 390.625 * 1.0001 = 390.66 thousandths; 65535 * (0.5 - 0.390625 / 0.782) = 31.4
        assert_eq!((low.material, low.max_cm, low.pixels), (1, 0.390625, 64));
        assert_eq!((low.limit_cm, grey(low)), (Num::Float(391.0 * 0.001), vec![31; 64]));
        // 195.3125 * 1.0001 = 195.33 thousandths; 65535 * (0.5 + 0.1953125 / 0.392) = 65420.06
        assert_eq!((high.material, high.max_cm, high.pixels), (3, 0.1953125, 64));
        assert_eq!((high.limit_cm, grey(high)), (Num::Float(196.0 * 0.001), vec![65420; 64]));
    }

    #[test]
    fn nothing_to_bake() {
        let flat = square(0.0);
        let quad = [0, 1, 2, 3];
        // no detail at all; detail along the surface only (2^-9 m); less than NOTHING_CM (2^-17 m = 0.00076 cm)
        let slid: Vec<f32> = flat.chunks(3).flat_map(|p| [p[0] + 1.0 / 512.0, p[1], p[2]]).collect();
        let low = square(1.0 / 131072.0);
        for (points, max_cm, tangential_cm) in
            [(&flat[..], 0.0, 0.0), (&slid, 0.0, 0.1953125), (&low, 100.0 / 131072.0, 0.0)]
        {
            let d = displacement(points, &flat, &quad, &TILE, &[0], 8).unwrap();
            assert_eq!((d.max_cm, d.tangential_cm, d.maps.len(), d.no_area.len()), (max_cm, tangential_cm, 0, 0));
        }
        // detail, but all four corners on one UV point, or a UV that is no number
        for uv in [[0.25; 8], [0.0, 0.0, 1.0, 0.0, 1.0, f32::NAN, 0.0, 1.0]] {
            let d = displacement(&square(0.5), &flat, &quad, &uv, &[2], 8).unwrap();
            assert_eq!((d.max_cm, d.maps.len(), d.no_area), (50.0, 0, vec![2]));
        }
        assert_eq!(displacement(&[], &[], &[], &[], &[], 8).unwrap().maps.len(), 0);
        assert!(matches!(displacement(&flat, &flat, &[0, 1, 2, 4], &TILE, &[0], 8), Err(Error::Index(_))));
        assert!(matches!(displacement(&flat, &flat[3..], &quad, &TILE, &[0], 8), Err(Error::Value(_))));
    }
}
