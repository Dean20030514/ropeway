// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The fake tools of a stand-in Daz Studio or Blender: the black-box tests' (crates/ropeway/tests) and `cargo xtask fakeapp`'s,
//! which includes this file (plan items 37, 42), and the pictures the tests make and read. serde_json, flate2 and the mailbox crate only: both crates have them.

use dazblender_mailbox::listener::{Call, Outcome};
use serde_json::{Value, json};
use std::io::Write;
use std::time::Duration;

pub const TOOLS: [&str; 8] = ["bad_result", "big", "crash", "echo", "fail", "get_app_info", "sleep", "snapshot"];

/// The Program record of the fake `app` with plugin version `version`.
pub fn program(app: &str, version: &str) -> Value {
    match app {
        "daz" => json!({"app": "DAZ Studio", "app_version": "6.26.0.0", "plugin_version": version}),
        _ => json!({"app": "Blender", "app_version": "5.2.0", "plugin_version": version}),
    }
}

/// A PNG of 8-bit samples: `color` 0 is grey, 2 RGB, 6 RGBA; `rows` hold the samples of one row each, not filtered.
pub fn png(width: u32, color: u8, rows: &[Vec<u8>]) -> Vec<u8> {
    let mut encoder = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::default());
    for row in rows {
        encoder.write_all(&[0]).and_then(|()| encoder.write_all(row)).expect("writing to memory");
    }
    let header = [&width.to_be_bytes()[..], &(rows.len() as u32).to_be_bytes(), &[8, color, 0, 0, 0]].concat();
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    for (kind, data) in [(b"IHDR", header), (b"IDAT", encoder.finish().expect("writing to memory")), (b"IEND", vec![])] {
        let mut crc = flate2::Crc::new();
        crc.update(kind);
        crc.update(&data);
        out.extend((data.len() as u32).to_be_bytes());
        out.extend(kind);
        out.extend(data);
        out.extend(crc.sum().to_be_bytes());
    }
    out
}

/// A PNG of one colour.
pub fn tiny_png(width: u32, height: u32, rgb: [u8; 3]) -> Vec<u8> {
    png(width, 2, &vec![rgb.repeat(width as usize); height as usize])
}

/// Standard base64 (RFC 4648, padding optional) decoded; anything else is a panic.
pub fn b64decode(text: &str) -> Vec<u8> {
    let value = |c: u8| match c {
        b'A'..=b'Z' => c - b'A',
        b'a'..=b'z' => c - b'a' + 26,
        b'0'..=b'9' => c - b'0' + 52,
        b'+' => 62,
        b'/' => 63,
        _ => panic!("not base64: {:?}", c as char),
    };
    let bytes: Vec<u8> = text.bytes().filter(|&c| c != b'=').collect();
    let mut out = Vec::with_capacity(bytes.len() * 3 / 4);
    for chunk in bytes.chunks(4) {
        let v: Vec<u32> = chunk.iter().map(|&c| u32::from(value(c))).collect();
        let n = v.iter().enumerate().fold(0u32, |n, (i, x)| n | (x << (18 - 6 * i)));
        out.push((n >> 16) as u8);
        if v.len() > 2 {
            out.push((n >> 8) as u8);
        }
        if v.len() > 3 {
            out.push(n as u8);
        }
    }
    out
}

/// A text Content block.
pub fn text(value: &str) -> Value {
    json!({"type": "text", "text": value})
}

/// An image Content block naming a file the tool wrote into its results folder.
pub fn image(file: &str) -> Value {
    json!({"type": "image", "file": file, "mime_type": "image/png"})
}

/// The fake tools of a program whose Program record is `program`; None for a tool it does not have.
pub fn run(program: &Value, call: &Call<'_>) -> Option<Outcome> {
    let a = call.arguments;
    let content = |blocks: Value| Some(Outcome::Content(blocks));
    match call.tool {
        "get_app_info" => {
            let info = json!({"app": program["app"], "app_version": program["app_version"],
                "plugin_version": program["plugin_version"], "pid": std::process::id(), "scene": "fake-scene.duf",
                "raw_script": false});
            content(json!([text(&info.to_string())]))
        }
        "echo" => content(json!([text(a["text"].as_str().unwrap_or(""))])),
        "sleep" => {
            std::thread::sleep(Duration::from_secs_f64(a["seconds"].as_f64().unwrap_or(1.0).max(0.0)));
            content(json!([text("slept")]))
        }
        "snapshot" => {
            let written = call.results_dir().and_then(|d| std::fs::write(d.join("shot.png"), tiny_png(2, 2, [255, 0, 0])));
            match written {
                Ok(()) => content(json!([text("viewport"), image("shot.png")])),
                Err(e) => Some(Outcome::Error("failed".into(), format!("OSError: {e}"))),
            }
        }
        "fail" => Some(Outcome::Error("failed".into(), a["message"].as_str().unwrap_or("the fake tool failed").into())),
        "crash" => Some(Outcome::Error("failed".into(), "RuntimeError: boom".into())),
        "bad_result" => content(json!([{"type": "image", "file": "../outside.png", "mime_type": "image/png"}])),
        "big" => content(json!([text(&"x".repeat(a["chars"].as_u64().unwrap_or(100_000) as usize))])),
        _ => None,
    }
}
