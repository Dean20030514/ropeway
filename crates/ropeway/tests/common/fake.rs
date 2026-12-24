// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The fake tools of a stand-in Daz Studio or Blender: the black-box tests' (crates/ropeway/tests) and `cargo xtask fakeapp`'s,
//! which includes this file (plan items 37, 42). serde_json, flate2 and the mailbox crate only: both crates have them.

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

/// A valid PNG of one colour.
pub fn tiny_png(width: u32, height: u32, rgb: [u8; 3]) -> Vec<u8> {
    fn chunk(out: &mut Vec<u8>, kind: &[u8], data: &[u8]) {
        out.extend((data.len() as u32).to_be_bytes());
        let mut crc = flate2::Crc::new();
        crc.update(kind);
        crc.update(data);
        out.extend(kind);
        out.extend(data);
        out.extend(crc.sum().to_be_bytes());
    }
    let mut header = Vec::new();
    header.extend(width.to_be_bytes());
    header.extend(height.to_be_bytes());
    header.extend([8, 2, 0, 0, 0]);
    let mut row = vec![0u8];
    for _ in 0..width {
        row.extend(rgb);
    }
    let mut encoder = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::default());
    for _ in 0..height {
        encoder.write_all(&row).expect("writing to memory");
    }
    let mut png = b"\x89PNG\r\n\x1a\n".to_vec();
    chunk(&mut png, b"IHDR", &header);
    chunk(&mut png, b"IDAT", &encoder.finish().expect("writing to memory"));
    chunk(&mut png, b"IEND", b"");
    png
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
