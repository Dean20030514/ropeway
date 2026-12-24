// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The 16-bit greyscale PNG writer and reader. (was tests/test_png.py)

use dbb_format::Error;
use dbb_format::png as P;
use flate2::read::ZlibDecoder;
use std::io::Read;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

/// `tempfile.mkdtemp()` with its cleanup: a new folder under the temp dir, removed when dropped (also on a failure)
struct TempDir(PathBuf);

impl TempDir {
    fn new() -> TempDir {
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("dbb-format-png-test-{}-{nanos}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        TempDir(dir)
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn be32(b: &[u8]) -> u32 {
    u32::from_be_bytes(b.try_into().unwrap())
}

/// `zlib.decompress(data)`
fn zlib_decompress(data: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    ZlibDecoder::new(data).read_to_end(&mut out).unwrap();
    out
}

#[test]
fn round_trip() {
    let dir = TempDir::new();
    let values = [0, 1, 255, 256, 32768, 65535];
    let path = dir.0.join("a.png");
    let path = path.to_str().unwrap();
    P::write_gray16(path, 3, 2, &values).unwrap();
    assert_eq!(P::read_gray16(path, path).unwrap(), (3, 2, values.to_vec()));
}

#[test]
fn layout() {
    let data = P::encode_gray16(2, 1, &[0x0102, 0xFFFE]).unwrap();
    assert!(data.starts_with(P::SIGNATURE));
    // struct.unpack(">I4s", data[8:16])
    assert_eq!((be32(&data[8..12]), &data[12..16]), (13, &b"IHDR"[..]));
    // struct.unpack(">IIBBBBB", data[16:29])
    assert_eq!((be32(&data[16..20]), be32(&data[20..24]), &data[24..29]), (2, 1, &[16u8, 0, 0, 0, 0][..]));
    let idat = &data[33..];
    let n = be32(&idat[..4]) as usize;
    assert_eq!(&idat[4..8], b"IDAT");
    // the IDAT payload is flate2's stream (Python's was zlib's, maybe other bytes): compared decompressed, as in Python
    assert_eq!(zlib_decompress(&idat[8..8 + n]), b"\x00\x01\x02\xff\xfe"); // big-endian samples
    assert!(data.ends_with(b"IEND\xaeB`\x82"));
}

#[test]
fn refuses_wrong_size() {
    assert!(matches!(P::encode_gray16(2, 2, &[0, 0, 0]), Err(Error::Png(_))));
    assert!(matches!(P::encode_gray16_raw(2, 1, b"\x00\x01\x02"), Err(Error::Png(_))));
}

#[test]
fn raw_samples() {
    // exact bytes as in Python: both sides come from this crate's encoder, so flate2 vs zlib does not enter
    assert_eq!(P::encode_gray16_raw(2, 1, b"\x01\x02\xff\xfe").unwrap(), P::encode_gray16(2, 1, &[0x0102, 0xFFFE]).unwrap());
}
