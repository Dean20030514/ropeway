// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The binary strand file of a Strands record (spec/FORMAT.md "Strands"; plan item 8.2).
//!
//! Layout, little-endian, no header: `strand_count` uint32 point counts, `strand_count` uint32 material indices, then
//! `point_count` x 3 float32 coordinates (Daz cm, Y up), strand after strand, root first.

use crate::num::{self, Num};
use crate::{Error, Result, slice_bounds};

pub const STRAND_DIR: &str = "strands";
pub const MIN_POINTS: i64 = 2;

/// A strand file's contents: point counts and material indices per strand, coordinates flat (x, y, z, x, ...).
#[derive(Debug, Default, PartialEq)]
pub struct Strands {
    pub counts: Vec<u32>,
    pub materials: Vec<u32>,
    pub points: Vec<f32>,
}

pub fn file_name(object_id: &str) -> String {
    format!("{STRAND_DIR}/{object_id}.bin")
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
