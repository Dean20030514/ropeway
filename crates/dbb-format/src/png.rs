// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! 16-bit greyscale PNG files (the displacement maps "Blender to Daz" writes; plan item 8.3).
//!
//! One IDAT stream, filter type 0 on every row, no interlacing. [`decode_gray16`] reads only files of this shape (what
//! [`encode_gray16`] writes), for tests and checks. The zlib stream is flate2's at level 6: the same image as the
//! Python version's `zlib.compress(body, 6)`, not always the same compressed bytes.

use crate::{Error, Result};
use flate2::{Compression, Crc, Decompress, FlushDecompress, Status, write::ZlibEncoder};
use std::io::Write;

pub const SIGNATURE: &[u8; 8] = b"\x89PNG\r\n\x1a\n";

fn chunk(out: &mut Vec<u8>, kind: &[u8; 4], data: &[u8]) {
    out.extend_from_slice(&(data.len() as u32).to_be_bytes());
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let mut crc = Crc::new();
    crc.update(kind);
    crc.update(data);
    out.extend_from_slice(&crc.sum().to_be_bytes());
}

/// The size check of `encode_gray16`: `n` values for a `width` x `height` image
pub fn check_values(width: i64, height: i64, n: usize) -> Result<()> {
    if width <= 0 || height <= 0 || n as i128 != width as i128 * height as i128 {
        return Err(Error::Png(format!("{n} values for {width} x {height}")));
    }
    Ok(())
}

/// PNG bytes of a width x height image; values: width * height samples, rows top to bottom.
pub fn encode_gray16(width: i64, height: i64, values: &[u16]) -> Result<Vec<u8>> {
    check_values(width, height, values.len())?;
    let raw: Vec<u8> = values.iter().flat_map(|v| v.to_be_bytes()).collect();
    encode_gray16_raw(width, height, &raw)
}

/// The size check of `encode_gray16_raw`: `n` bytes of samples
pub fn check_raw(width: i64, height: i64, n: usize) -> Result<()> {
    if width <= 0 || height <= 0 || n as i128 != 2 * width as i128 * height as i128 {
        return Err(Error::Png(format!("{n} bytes of samples for {width} x {height}")));
    }
    Ok(())
}

/// `encode_gray16` from the samples as big-endian bytes.
pub fn encode_gray16_raw(width: i64, height: i64, raw: &[u8]) -> Result<Vec<u8>> {
    check_raw(width, height, raw.len())?;
    let (w, h) = match (u32::try_from(width), u32::try_from(height)) {
        (Ok(w), Ok(h)) => (w, h),
        _ => return Err(Error::Struct("'I' format requires 0 <= number <= 4294967295".into())),
    };
    let row = 2 * w as usize;
    let mut body = Vec::with_capacity(raw.len() + h as usize);
    for line in raw.chunks_exact(row) {
        body.push(0);
        body.extend_from_slice(line);
    }
    let mut z = ZlibEncoder::new(Vec::with_capacity(body.len() / 2 + 64), Compression::new(6));
    z.write_all(&body).and_then(|_| z.flush()).map_err(|e| Error::Zlib(e.to_string()))?;
    let compressed = z.finish().map_err(|e| Error::Zlib(e.to_string()))?;
    let mut header = Vec::with_capacity(13);
    header.extend_from_slice(&w.to_be_bytes());
    header.extend_from_slice(&h.to_be_bytes());
    header.extend_from_slice(&[16, 0, 0, 0, 0]); // 16-bit greyscale
    let mut out = Vec::with_capacity(compressed.len() + 64);
    out.extend_from_slice(SIGNATURE);
    chunk(&mut out, b"IHDR", &header);
    chunk(&mut out, b"IDAT", &compressed);
    chunk(&mut out, b"IEND", b"");
    Ok(out)
}

/// `zlib.decompress(data)`: the first zlib stream (data after its end is not read)
fn zlib_decompress(data: &[u8]) -> Result<Vec<u8>> {
    let mut d = Decompress::new(true);
    let mut out = Vec::with_capacity(data.len().saturating_mul(4).max(64));
    loop {
        if out.len() == out.capacity() {
            out.reserve(out.len().max(64));
        }
        let consumed = d.total_in() as usize;
        let status = d
            .decompress_vec(&data[consumed..], &mut out, FlushDecompress::None)
            .map_err(|e| Error::Zlib(format!("Error -3 while decompressing data: {e}")))?;
        match status {
            Status::StreamEnd => return Ok(out),
            _ if d.total_in() as usize == data.len() && out.len() < out.capacity() => {
                return Err(Error::Zlib("Error -5 while decompressing data: incomplete or truncated stream".into()));
            }
            _ => {}
        }
    }
}

/// (width, height, values) of the bytes of a file `encode_gray16` wrote; `name` (the path) starts each message.
pub fn decode_gray16(data: &[u8], name: &str) -> Result<(u32, u32, Vec<u16>)> {
    if !data.starts_with(SIGNATURE) {
        return Err(Error::Png(format!("{name}: not a PNG file")));
    }
    let (mut pos, mut idat, mut header) = (8usize, Vec::new(), None);
    while pos < data.len() {
        let head = data.get(pos..pos + 8).ok_or_else(|| Error::Struct("unpack requires a buffer of 8 bytes".into()))?;
        let n = u32::from_be_bytes([head[0], head[1], head[2], head[3]]) as usize;
        let kind = &head[4..8];
        let start = (pos + 8).min(data.len());
        let body = &data[start..(pos + 8).saturating_add(n).min(data.len())];
        if kind == b"IHDR" {
            if body.len() != 13 {
                return Err(Error::Struct("unpack requires a buffer of 13 bytes".into()));
            }
            let w = u32::from_be_bytes([body[0], body[1], body[2], body[3]]);
            let h = u32::from_be_bytes([body[4], body[5], body[6], body[7]]);
            header = Some((w, h, [body[8], body[9], body[10], body[11], body[12]]));
        } else if kind == b"IDAT" {
            idat.extend_from_slice(body);
        }
        pos = pos.saturating_add(12).saturating_add(n);
    }
    let (width, height) = match header {
        Some((w, h, [16, 0, 0, 0, 0])) => (w, h),
        _ => return Err(Error::Png(format!("{name}: not a 16-bit greyscale PNG without interlacing"))),
    };
    let raw = zlib_decompress(&idat)?;
    let row = 2 * width as u64 + 1;
    if raw.len() as u64 != row * height as u64 || (0..height as u64).any(|y| raw[(y * row) as usize] != 0) {
        return Err(Error::Png(format!("{name}: rows are not filter type 0")));
    }
    let row = row as usize;
    let mut values = Vec::with_capacity(width as usize * height as usize);
    for line in raw.chunks_exact(row) {
        values.extend(line[1..].chunks_exact(2).map(|s| u16::from_be_bytes([s[0], s[1]])));
    }
    Ok((width, height, values))
}

pub fn write_gray16(path: &str, width: i64, height: i64, values: &[u16]) -> Result<()> {
    let data = encode_gray16(width, height, values)?;
    std::fs::write(path, data).map_err(|error| crate::io_error(error, &path.to_string()))
}

pub fn read_gray16(path: &str, name: &str) -> Result<(u32, u32, Vec<u16>)> {
    let data = std::fs::read(path).map_err(|error| crate::io_error(error, &path.to_string()))?;
    decode_gray16(&data, name)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn layout_and_round_trip() {
        let data = encode_gray16(2, 1, &[0x0102, 0xFFFE]).unwrap();
        assert!(data.starts_with(SIGNATURE));
        assert_eq!(&data[8..16], b"\x00\x00\x00\x0dIHDR");
        assert_eq!(&data[16..29], &[0, 0, 0, 2, 0, 0, 0, 1, 16, 0, 0, 0, 0]);
        assert!(data.ends_with(b"IEND\xaeB`\x82"));
        let n = u32::from_be_bytes(data[33..37].try_into().unwrap()) as usize;
        assert_eq!(&data[37..41], b"IDAT");
        assert_eq!(zlib_decompress(&data[41..41 + n]).unwrap(), b"\x00\x01\x02\xff\xfe");
        assert_eq!(encode_gray16_raw(2, 1, b"\x01\x02\xff\xfe").unwrap(), data);
        let values = [0, 1, 255, 256, 32768, 65535];
        let d = encode_gray16(3, 2, &values).unwrap();
        assert_eq!(decode_gray16(&d, "a.png").unwrap(), (3, 2, values.to_vec()));
        assert!(encode_gray16(2, 2, &[0, 0, 0]).is_err());
        assert!(encode_gray16_raw(2, 1, b"\x00\x01\x02").is_err());
        assert!(matches!(decode_gray16(b"GIF89a", "x"), Err(Error::Png(m)) if m == "x: not a PNG file"));
        let mut cut = d.clone();
        cut.truncate(50);
        assert!(decode_gray16(&cut, "x").is_err());
    }
}
