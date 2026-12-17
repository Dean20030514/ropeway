// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Zip archives (PKWARE APPNOTE 6.3), the parts the release needs: writing one with deflated files and a fixed time
//! (1980-01-01 00:00, so two builds of the same files are the same bytes), and reading the names and contents of
//! one (the extension zip Blender builds). No ZIP64: a release is far below 4 GiB and 65535 files.

use flate2::Compression;
use flate2::write::DeflateEncoder;
use std::io::{self, Write};
use std::path::Path;

const LOCAL: u32 = 0x0403_4b50;
const CENTRAL: u32 = 0x0201_4b50;
const END: u32 = 0x0605_4b50;
const UTF8: u16 = 0x0800; // general purpose flag bit 11: the name is UTF-8
const DOS_DATE: u16 = (1 << 5) | 1; // 1980-01-01
const DOS_TIME: u16 = 0;

pub fn crc32(data: &[u8]) -> u32 {
    let mut crc = flate2::Crc::new();
    crc.update(data);
    crc.sum()
}

struct Written {
    name: String,
    crc: u32,
    compressed: u32,
    size: u32,
    offset: u32,
}

/// Writes a zip archive to `out`, one file at a time.
pub struct ZipWriter<W: Write> {
    out: W,
    offset: u64,
    entries: Vec<Written>,
}

fn too_big(what: &str) -> io::Error {
    io::Error::other(format!("{what} too large for a zip without ZIP64"))
}

impl<W: Write> ZipWriter<W> {
    pub fn new(out: W) -> ZipWriter<W> {
        ZipWriter { out, offset: 0, entries: Vec::new() }
    }

    fn put(&mut self, bytes: &[u8]) -> io::Result<()> {
        self.out.write_all(bytes)?;
        self.offset += bytes.len() as u64;
        Ok(())
    }

    /// Adds the file `name` (forward slashes) with `data`, deflated.
    pub fn add(&mut self, name: &str, data: &[u8]) -> io::Result<()> {
        self.add_with_crc(name, data, crc32(data))
    }

    /// As `add`, with the CRC-32 given (tests write a wrong one).
    pub(crate) fn add_with_crc(&mut self, name: &str, data: &[u8], crc: u32) -> io::Result<()> {
        let mut encoder = DeflateEncoder::new(Vec::new(), Compression::default());
        encoder.write_all(data)?;
        let packed = encoder.finish()?;
        let offset = u32::try_from(self.offset).map_err(|_| too_big("archive"))?;
        let size = u32::try_from(data.len()).map_err(|_| too_big(name))?;
        let compressed = u32::try_from(packed.len()).map_err(|_| too_big(name))?;
        let name_len = u16::try_from(name.len()).map_err(|_| too_big("file name"))?;
        let flags = if name.is_ascii() { 0 } else { UTF8 };
        let mut header = Vec::with_capacity(30 + name.len());
        header.extend(LOCAL.to_le_bytes());
        for v in [20u16, flags, 8, DOS_TIME, DOS_DATE] {
            header.extend(v.to_le_bytes());
        }
        for v in [crc, compressed, size] {
            header.extend(v.to_le_bytes());
        }
        header.extend(name_len.to_le_bytes());
        header.extend(0u16.to_le_bytes());
        header.extend(name.as_bytes());
        self.put(&header)?;
        self.put(&packed)?;
        self.entries.push(Written { name: name.to_string(), crc, compressed, size, offset });
        Ok(())
    }

    /// Writes the central directory; returns the writer.
    pub fn finish(mut self) -> io::Result<W> {
        let start = u32::try_from(self.offset).map_err(|_| too_big("archive"))?;
        let count = u16::try_from(self.entries.len()).map_err(|_| too_big("file count"))?;
        let mut central = Vec::new();
        for e in &self.entries {
            central.extend(CENTRAL.to_le_bytes());
            let flags = if e.name.is_ascii() { 0 } else { UTF8 };
            // made by: Unix (3), spec 2.0, so the permissions below are read on Linux too
            for v in [(3u16 << 8) | 20, 20, flags, 8, DOS_TIME, DOS_DATE] {
                central.extend(v.to_le_bytes());
            }
            for v in [e.crc, e.compressed, e.size] {
                central.extend(v.to_le_bytes());
            }
            for v in [e.name.len() as u16, 0, 0, 0, 0] {
                central.extend(v.to_le_bytes()); // name, extra and comment lengths, disk, internal attributes
            }
            central.extend((0o100_644u32 << 16).to_le_bytes()); // a regular file, rw-r--r--
            central.extend(e.offset.to_le_bytes());
            central.extend(e.name.as_bytes());
        }
        let size = u32::try_from(central.len()).map_err(|_| too_big("central directory"))?;
        self.put(&central)?;
        let mut end = Vec::with_capacity(22);
        end.extend(END.to_le_bytes());
        for v in [0u16, 0, count, count] {
            end.extend(v.to_le_bytes());
        }
        end.extend(size.to_le_bytes());
        end.extend(start.to_le_bytes());
        end.extend(0u16.to_le_bytes());
        self.put(&end)?;
        Ok(self.out)
    }
}

/// One file (or folder, its name ending in `/`) of an archive read with [`entries`].
#[derive(Debug, Clone)]
#[cfg_attr(not(test), allow(dead_code))] // only `read` (the tests') uses the rest
pub struct Entry {
    pub name: String,
    method: u16,
    crc: u32,
    compressed: usize,
    offset: usize,
}

fn u16_at(d: &[u8], i: usize) -> Result<u16, String> {
    d.get(i..i + 2).map(|b| u16::from_le_bytes([b[0], b[1]])).ok_or_else(|| "truncated zip".to_string())
}

fn u32_at(d: &[u8], i: usize) -> Result<u32, String> {
    d.get(i..i + 4).map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]])).ok_or_else(|| "truncated zip".to_string())
}

/// The entries of the archive `data`, in the central directory's order.
pub fn entries(data: &[u8]) -> Result<Vec<Entry>, String> {
    let lowest = data.len().saturating_sub(22 + 65_535);
    let end = (lowest..=data.len().saturating_sub(22))
        .rev()
        .find(|&i| u32_at(data, i) == Ok(END))
        .ok_or("not a zip file (no end of central directory)")?;
    let count = u16_at(data, end + 10)? as usize;
    let mut at = u32_at(data, end + 16)? as usize;
    if count == 0xFFFF || at == 0xFFFF_FFFF {
        return Err("ZIP64 archives are not read".into());
    }
    let mut out = Vec::with_capacity(count);
    for _ in 0..count {
        if u32_at(data, at)? != CENTRAL {
            return Err("bad central directory entry".into());
        }
        let (name_len, extra, comment) =
            (u16_at(data, at + 28)? as usize, u16_at(data, at + 30)? as usize, u16_at(data, at + 32)? as usize);
        let name = data.get(at + 46..at + 46 + name_len).ok_or("truncated zip")?;
        out.push(Entry {
            name: String::from_utf8_lossy(name).into_owned(),
            method: u16_at(data, at + 10)?,
            crc: u32_at(data, at + 16)?,
            compressed: u32_at(data, at + 20)? as usize,
            offset: u32_at(data, at + 42)? as usize,
        });
        at += 46 + name_len + extra + comment;
    }
    Ok(out)
}

/// The contents of one entry, checked against its CRC-32.
#[cfg(test)]
pub fn read(data: &[u8], e: &Entry) -> Result<Vec<u8>, String> {
    use flate2::read::DeflateDecoder;
    use std::io::Read;
    if u32_at(data, e.offset)? != LOCAL {
        return Err(format!("{}: bad local header", e.name));
    }
    let start = e.offset + 30 + u16_at(data, e.offset + 26)? as usize + u16_at(data, e.offset + 28)? as usize;
    let packed = data.get(start..start + e.compressed).ok_or("truncated zip")?;
    let contents = match e.method {
        0 => packed.to_vec(),
        8 => {
            let mut out = Vec::new();
            DeflateDecoder::new(packed).read_to_end(&mut out).map_err(|err| format!("{}: {err}", e.name))?;
            out
        }
        m => return Err(format!("{}: compression method {m} is not read", e.name)),
    };
    if crc32(&contents) != e.crc {
        return Err(format!("{}: CRC-32 does not match", e.name));
    }
    Ok(contents)
}

/// The names in the zip file at `path`.
pub fn names(path: &Path) -> Result<Vec<String>, String> {
    let data = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
    Ok(entries(&data)?.into_iter().map(|e| e.name).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util;
    use crate::util::tests::scratch;
    use std::process::Command;

    fn sample(crc_of_second: Option<u32>) -> Vec<u8> {
        let mut z = ZipWriter::new(Vec::new());
        z.add("Ferry-0.1.0/README.md", b"# Ferry\n").unwrap();
        let data = "安装与使用".repeat(500).into_bytes();
        z.add_with_crc("Ferry-0.1.0/安装与使用.md", &data, crc_of_second.unwrap_or(crc32(&data))).unwrap();
        z.add("Ferry-0.1.0/empty", b"").unwrap();
        z.finish().unwrap()
    }

    #[test]
    fn what_is_written_reads_back() {
        let data = sample(None);
        let found = entries(&data).unwrap();
        let names: Vec<&str> = found.iter().map(|e| e.name.as_str()).collect();
        assert_eq!(names, ["Ferry-0.1.0/README.md", "Ferry-0.1.0/安装与使用.md", "Ferry-0.1.0/empty"]);
        assert_eq!(read(&data, &found[0]).unwrap(), b"# Ferry\n");
        assert_eq!(read(&data, &found[1]).unwrap(), "安装与使用".repeat(500).into_bytes());
        assert!(read(&data, &found[2]).unwrap().is_empty());
        assert_eq!(sample(None), data, "the same files give the same bytes");
    }

    #[test]
    fn a_wrong_crc_is_caught() {
        let data = sample(Some(0x1234_5678));
        let found = entries(&data).unwrap();
        assert!(read(&data, &found[1]).unwrap_err().contains("CRC-32"));
        assert!(entries(b"not a zip").is_err());
    }

    /// Negative control (plan item 25 acceptance 2): Python's zipfile accepts what we write and reports a wrong CRC,
    /// so its acceptance of the release zip means the CRCs are right. Skipped without a Python on PATH.
    #[test]
    fn python_reads_it_and_catches_a_wrong_crc() {
        let Some(python) = util::python() else { return };
        let tmp = scratch("zip");
        let check = "import sys, zipfile\nz = zipfile.ZipFile(sys.argv[1])\nprint(z.testzip())\nprint(z.namelist()[1])";
        for (crc, expect) in [(None, "None"), (Some(0x1234_5678), "Ferry-0.1.0/安装与使用.md")] {
            let path = tmp.path().join("a.zip");
            std::fs::write(&path, sample(crc)).unwrap();
            let out = Command::new(&python).args(["-I", "-X", "utf8", "-c", check]).arg(&path).output().unwrap();
            assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
            let text = String::from_utf8_lossy(&out.stdout).replace('\r', "");
            let lines: Vec<&str> = text.lines().collect();
            assert_eq!(lines, [expect, "Ferry-0.1.0/安装与使用.md"], "crc {crc:?}");
        }
    }

    /// With DBB_ZIP_SAMPLES set to a folder: the assembled extension (build/dbb_bridge, from
    /// `python -I tools/build_blender_ext.py`) zipped as we zip, into good.zip, and twice with one CRC wrong
    /// (bad-crc-manifest.zip: blender_manifest.toml's, bad-crc-module.zip: the last .py file's), for
    /// `blender --command extension validate` (plan item 25 acceptance 2, acceptance-commands.md). Else does nothing.
    #[test]
    fn samples_for_blender() {
        let Some(out) = std::env::var_os("DBB_ZIP_SAMPLES").map(std::path::PathBuf::from) else { return };
        let source = util::root().join("build").join("dbb_bridge");
        let (files, _) = util::walk(&source).expect("build/dbb_bridge: run python -I tools/build_blender_ext.py");
        let module = files.iter().rfind(|f| f.ends_with(".py")).expect("a .py file").clone();
        std::fs::create_dir_all(&out).unwrap();
        for (name, wrong) in [("good.zip", None), ("bad-crc-manifest.zip", Some("blender_manifest.toml")),
            ("bad-crc-module.zip", Some(module.as_str()))] {
            let mut z = ZipWriter::new(Vec::new());
            for rel in &files {
                let data = std::fs::read(source.join(rel)).unwrap();
                let crc = if Some(rel.as_str()) == wrong { crc32(&data) ^ 1 } else { crc32(&data) };
                z.add_with_crc(rel, &data, crc).unwrap();
            }
            std::fs::write(out.join(name), z.finish().unwrap()).unwrap();
        }
    }
}
