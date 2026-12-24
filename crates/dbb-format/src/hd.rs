// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The HD shape file of an Object (spec/FORMAT.md "HD shapes"; plan item 8.3; was `src/dbb_format/hd.py`, plan item
//! 29.2): the points of its mesh after `level` Catmull-Clark steps, in Daz space (cm, Y up) and in Daz's order of the
//! subdivided points, as little-endian float32 x, y, z.

use crate::num::Num;
use crate::{Error, Result, axes, subd};

pub const HD_DIR: &str = "hd";

pub fn file_name(object_id: &str) -> String {
    format!("{HD_DIR}/{object_id}.bin")
}

pub fn file_size(vertex_count: Num) -> Num {
    Num::Int(12) * vertex_count
}

/// Points of a mesh (`nv` vertices, its faces) after `level` Catmull-Clark steps; SubdError unless all quads.
pub fn vertex_count(nv: Num, faces: &subd::Quads, level: i64) -> Result<Num> {
    let (_, _, ne) = subd::base_edges(faces)?;
    Ok(subd::counts(nv, Num::Int(faces.faces.len() as i64), Num::Int(ne as i64), level).0)
}

/// Bytes of the file from flat coordinates (x, y, z, x, ...).
pub fn pack(points: &[f32]) -> Result<Vec<u8>> {
    if points.len() % 3 != 0 {
        return Err(Error::Hd(format!("{} coordinates is not a whole number of points", points.len())));
    }
    Ok(points.iter().flat_map(|x| x.to_le_bytes()).collect())
}

/// The points from the file's bytes.
pub fn unpack(data: &[u8], count: Num) -> Result<Vec<f32>> {
    let want = file_size(count);
    if Num::Int(data.len() as i64) != want {
        return Err(Error::Hd(format!("{} bytes, expected {} for {} points", data.len(), want.py_str(), count.py_str())));
    }
    Ok(data.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().expect("4"))).collect())
}

/// Writes the file at `path` (its folder made first).
pub fn write(path: &str, points: &[f32]) -> Result<()> {
    let data = pack(points)?;
    if let Some(dir) = std::path::Path::new(path).parent() {
        std::fs::create_dir_all(dir).map_err(|e| crate::io_error(e, &dir.display().to_string()))?;
    }
    std::fs::write(path, data).map_err(|e| crate::io_error(e, path))
}

/// `out[i] = v` of an `array('f')` with Python's indexing
fn set(out: &mut [f32], i: i64, v: f64) -> Result<()> {
    let n = out.len() as i64;
    let k = if i < 0 { i + n } else { i };
    if !(0..n).contains(&k) {
        return Err(Error::Index("array assignment index out of range".into()));
    }
    out[k as usize] = v as f32;
    Ok(())
}

/// The points in Blender space (metres, Z up) and in Blender's order (`perm` from subd.blender_order(): Daz index ->
/// Blender index).
pub fn to_blender(points: &[f32], perm: &[i64]) -> Result<Vec<f32>> {
    if points.len() != 3 * perm.len() {
        return Err(Error::Hd(format!("{} points for an order of {}", points.len() / 3, perm.len())));
    }
    let s = axes::DAZ_TO_BLENDER_SCALE;
    let mut out = vec![0f32; points.len()];
    for (d, &b) in perm.iter().enumerate() {
        let b = b.checked_mul(3).ok_or_else(|| Error::Index("array assignment index out of range".into()))?;
        let (x, y, z) = (f64::from(points[3 * d]), f64::from(points[3 * d + 1]), f64::from(points[3 * d + 2]));
        set(&mut out, b, x * s)?;
        set(&mut out, b + 1, -z * s)?;
        set(&mut out, b + 2, y * s)?;
    }
    Ok(out)
}

/// The HD points of an Object from the file at `path` (`file` its name in the package), checked against its record.
pub fn read(path: &str, file: &str, count: Num) -> Result<Vec<f32>> {
    let data = std::fs::read(path).map_err(|e| crate::io_error(e, path))?;
    let points = unpack(&data, count)?;
    if !points.iter().all(|x| x.is_finite()) {
        return Err(Error::Hd(format!("{file}: a coordinate is not finite")));
    }
    Ok(points)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn packs_and_orders() {
        let data = pack(&[1.0, 2.0, 3.0, 4.0, 5.0, 6.0]).unwrap();
        assert_eq!(data.len(), 24);
        assert_eq!(unpack(&data, Num::Int(2)).unwrap(), [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]);
        assert!(matches!(unpack(&data, Num::Int(3)), Err(Error::Hd(m)) if m == "24 bytes, expected 36 for 3 points"));
        assert!(matches!(pack(&[1.0]), Err(Error::Hd(m)) if m == "1 coordinates is not a whole number of points"));
        let out = to_blender(&[100.0, 200.0, 300.0, 1.0, 2.0, 3.0], &[1, 0]).unwrap();
        assert_eq!(out, [0.01, -0.03, 0.02, 1.0, -3.0, 2.0]);
        assert!(matches!(to_blender(&[0.0; 3], &[1]), Err(Error::Index(_))));
        assert!(to_blender(&[0.0; 3], &[-1]).is_ok());
        assert!(matches!(to_blender(&[0.0; 6], &[0]), Err(Error::Hd(m)) if m == "2 points for an order of 1"));
    }
}
