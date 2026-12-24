// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The PC2 file of a VertexCache record: an object's shape at every frame (spec/FORMAT.md "Vertex caches"; plan item
//! 10.3; was `src/dbb_format/pointcache.py`, plan item 29.2).
//!
//! Layout, little-endian: a 32-byte header (`POINTCACHE2` and a zero byte, int32 version 1, int32 vertex count,
//! float32 start frame, float32 sampling 1.0, int32 frame count), then frame after frame `vertex_count` x 3 float32
//! coordinates in Blender's frame (metres, Z up: Daz (x, y, z) cm is (x, -z, y) / 100) and in Daz's vertex order, so
//! that Blender's Mesh Cache modifier plays the file as it is.

use crate::num::Num;
use crate::{Error, Result, axes};

pub const CACHE_DIR: &str = "cache";
pub const MAGIC: &[u8; 12] = b"POINTCACHE2\0";
pub const VERSION: i32 = 1;
pub const HEADER_SIZE: usize = 32;

pub fn file_name(object_id: &str) -> String {
    format!("{CACHE_DIR}/{object_id}.pc2")
}

pub fn file_size(vertex_count: Num, frame_count: Num) -> Num {
    Num::Int(HEADER_SIZE as i64) + Num::Int(12) * vertex_count * frame_count
}

/// `struct.pack("<i", v)`'s range check
fn int32(v: i64) -> Result<i32> {
    i32::try_from(v).map_err(|_| Error::Struct("'i' format requires -2147483648 <= number <= 2147483647".into()))
}

/// `struct.pack("<f", v)`'s range check
fn float32(v: f64) -> Result<f32> {
    let f = v as f32;
    if f.is_infinite() && v.is_finite() {
        return Err(Error::Overflow("float too large to pack with f format".into()));
    }
    Ok(f)
}

pub fn header(vertex_count: i64, frame_count: i64, start_frame: f64) -> Result<Vec<u8>> {
    let mut out = Vec::with_capacity(HEADER_SIZE);
    out.extend_from_slice(MAGIC);
    out.extend_from_slice(&VERSION.to_le_bytes());
    out.extend_from_slice(&int32(vertex_count)?.to_le_bytes());
    out.extend_from_slice(&float32(start_frame)?.to_le_bytes());
    out.extend_from_slice(&1f32.to_le_bytes());
    out.extend_from_slice(&int32(frame_count)?.to_le_bytes());
    Ok(out)
}

/// (vertex_count, frame_count, start_frame, sampling) from the first bytes of a file; CacheError.
pub fn read_header(data: &[u8]) -> Result<(i64, i64, f64, f64)> {
    if data.len() < HEADER_SIZE {
        return Err(Error::Cache(format!("{} bytes, shorter than the {HEADER_SIZE}-byte header", data.len())));
    }
    let i = |at: usize| i32::from_le_bytes(data[at..at + 4].try_into().expect("4"));
    let f = |at: usize| f64::from(f32::from_le_bytes(data[at..at + 4].try_into().expect("4")));
    if &data[..12] != MAGIC {
        return Err(Error::Cache("not a PC2 file (no POINTCACHE2 header)".into()));
    }
    let version = i(12);
    if version != VERSION {
        return Err(Error::Cache(format!("PC2 version {version}, expected {VERSION}")));
    }
    let (n, start, sampling, frames) = (i(16), f(20), f(24), i(28));
    if n < 1 || frames < 1 {
        return Err(Error::Cache(format!("{n} vertices, {frames} frames")));
    }
    Ok((n.into(), frames.into(), start, sampling))
}

/// Bytes of the file from flat Blender-frame coordinates, frame after frame (x, y, z, x, ...).
pub fn pack(points: &[f32], vertex_count: i64, frame_count: i64, start_frame: f64) -> Result<Vec<u8>> {
    if points.len() as i128 != 3 * i128::from(vertex_count) * i128::from(frame_count) {
        return Err(Error::Cache(format!(
            "{} coordinates for {vertex_count} vertices x {frame_count} frames",
            points.len()
        )));
    }
    let mut out = header(vertex_count, frame_count, start_frame)?;
    out.extend(points.iter().flat_map(|x| x.to_le_bytes()));
    Ok(out)
}

/// The points (Blender frame) from the file's bytes, checked against the record's counts.
pub fn unpack(data: &[u8], vertex_count: Num, frame_count: Num) -> Result<Vec<f32>> {
    let (n, frames, _, _) = read_header(data)?;
    if Num::Int(n) != vertex_count || Num::Int(frames) != frame_count {
        return Err(Error::Cache(format!(
            "the header has {n} vertices x {frames} frames, the record {} x {}",
            vertex_count.py_str(),
            frame_count.py_str()
        )));
    }
    let want = file_size(vertex_count, frame_count);
    if Num::Int(data.len() as i64) != want {
        return Err(Error::Cache(format!("{} bytes, expected {}", data.len(), want.py_str())));
    }
    Ok(data[HEADER_SIZE..].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().expect("4"))).collect())
}

/// The ValueError of `a[k::3] = b` when the sizes differ (`sequence` for a list, `array` for an array)
fn slices<T: Copy>(out: &mut [T], parts: [Vec<T>; 3], what: &str) -> Result<()> {
    for (k, part) in parts.into_iter().enumerate() {
        let slots = out.len().saturating_sub(k).div_ceil(3);
        if slots != part.len() {
            return Err(Error::Value(format!(
                "attempt to assign {what} of size {} to extended slice of size {slots}",
                part.len()
            )));
        }
        for (j, v) in part.into_iter().enumerate() {
            out[k + 3 * j] = v;
        }
    }
    Ok(())
}

fn every_third(points: &[f64], k: usize) -> impl Iterator<Item = f64> + '_ {
    points.iter().skip(k).step_by(3).copied()
}

/// Flat points in Blender's frame (float32) from flat Daz-space points (cm, Y up).
pub fn from_daz(points: &[f64]) -> Result<Vec<f32>> {
    let s = axes::DAZ_TO_BLENDER_SCALE;
    let mut out = vec![0f32; points.len()];
    let xs = every_third(points, 0).map(|x| (x * s) as f32).collect();
    let ys = every_third(points, 2).map(|z| (-z * s) as f32).collect();
    let zs = every_third(points, 1).map(|y| (y * s) as f32).collect();
    slices(&mut out, [xs, ys, zs], "array")?;
    Ok(out)
}

/// Flat Daz-space points (cm, Y up) from flat Blender-frame points.
pub fn to_daz(points: &[f64]) -> Result<Vec<f64>> {
    let s = axes::BLENDER_TO_DAZ_SCALE;
    let mut out = vec![0f64; points.len()];
    let xs = every_third(points, 0).map(|x| x * s).collect();
    let ys = every_third(points, 2).map(|z| z * s).collect();
    let zs = every_third(points, 1).map(|y| -y * s).collect();
    slices(&mut out, [xs, ys, zs], "sequence")?;
    Ok(out)
}

/// Writes the file at `path` from flat Blender-frame points (its folder made first).
pub fn write(path: &str, points: &[f32], vertex_count: i64, frame_count: i64, start_frame: f64) -> Result<()> {
    let data = pack(points, vertex_count, frame_count, start_frame)?;
    if let Some(dir) = std::path::Path::new(path).parent() {
        std::fs::create_dir_all(dir).map_err(|e| crate::io_error(e, &dir.display().to_string()))?;
    }
    std::fs::write(path, data).map_err(|e| crate::io_error(e, path))
}

/// None when the file at `path` has the header and size the record says (`file` its name in the package, the record's
/// counts as `str()` writes them), else what is wrong (reads 32 bytes).
pub fn check_file(path: &str, file: &str, vertex_count: &crate::value::Value, frame_count: &crate::value::Value) -> Result<Option<String>> {
    use std::io::Read;
    let p = std::path::Path::new(path);
    if !p.is_file() {
        return Ok(Some(format!("{file} is missing")));
    }
    let mut head = Vec::with_capacity(HEADER_SIZE);
    std::fs::File::open(p)
        .and_then(|f| f.take(HEADER_SIZE as u64).read_to_end(&mut head))
        .map_err(|e| crate::io_error(e, path))?;
    let (n, frames) = match read_header(&head) {
        Ok((n, frames, _, _)) => (n, frames),
        Err(e) => return Ok(Some(format!("{file}: {e}"))),
    };
    if !(vertex_count.py_eq(&crate::value::Value::Int(n)) && frame_count.py_eq(&crate::value::Value::Int(frames))) {
        return Ok(Some(format!(
            "{file}: the header has {n} vertices x {frames} frames, the record {} x {}",
            vertex_count.py_str(),
            frame_count.py_str()
        )));
    }
    let want = 32 + 12 * i128::from(n) * i128::from(frames);
    let size = std::fs::metadata(p).map_err(|e| crate::io_error(e, path))?.len();
    if i128::from(size) != want {
        return Ok(Some(format!("{file}: {size} bytes, expected {want}")));
    }
    Ok(None)
}

/// The cache of an Object from the file at `path` (`file` its name in the package), checked against its record.
pub fn read(path: &str, file: &str, vertex_count: Num, frame_count: Num) -> Result<Vec<f32>> {
    let data = std::fs::read(path).map_err(|e| crate::io_error(e, path))?;
    let points = unpack(&data, vertex_count, frame_count)?;
    if !points.iter().all(|x| x.is_finite()) {
        return Err(Error::Cache(format!("{file}: a coordinate is not finite")));
    }
    Ok(points)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_and_points() {
        let data = pack(&[1.0, 2.0, 3.0], 1, 1, 5.0).unwrap();
        assert_eq!(data.len(), 44);
        assert_eq!(read_header(&data).unwrap(), (1, 1, 5.0, 1.0));
        assert_eq!(unpack(&data, Num::Int(1), Num::Int(1)).unwrap(), [1.0, 2.0, 3.0]);
        let e = unpack(&data, Num::Int(2), Num::Int(1)).unwrap_err().to_string();
        assert_eq!(e, "the header has 1 vertices x 1 frames, the record 2 x 1");
        assert_eq!(read_header(&data[..10]).unwrap_err().to_string(), "10 bytes, shorter than the 32-byte header");
        assert_eq!(pack(&[1.0], 1, 1, 0.0).unwrap_err().to_string(), "1 coordinates for 1 vertices x 1 frames");
        assert!(matches!(header(1, 1 << 40, 0.0), Err(Error::Struct(_))));
        assert!(matches!(header(1, 1, 1e40), Err(Error::Overflow(_))));
    }

    #[test]
    fn frames_of_axes() {
        assert_eq!(from_daz(&[100.0, 200.0, 300.0]).unwrap(), [1.0, -3.0, 2.0]);
        assert_eq!(to_daz(&[1.0, -3.0, 2.0]).unwrap(), [100.0, 200.0, 300.0]);
        assert!(from_daz(&[0.0; 4]).is_ok());
        let e = from_daz(&[0.0; 5]).unwrap_err().to_string();
        assert_eq!(e, "attempt to assign array of size 1 to extended slice of size 2");
    }
}
