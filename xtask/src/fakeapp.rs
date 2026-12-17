// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] [--stdin-stop]`:
//! a stand-in for Daz Studio or Blender, for tests and manual tries only (plan item 42; it replaces
//! tests/fakeapp.py). It listens on the mailbox through the mailbox crate's listener and answers with fake tools,
//! every 20 ms, until the stop file appears, N seconds pass (default 60) or, with --stdin-stop, stdin closes.

use crate::util::{self, take_flag, take_value};
use dbmcp_mailbox::listener::{Aborted, Busy, Call, Listener, Outcome};
use dbmcp_mailbox::mailbox;
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

pub const TOOLS: [&str; 8] = ["bad_result", "big", "crash", "echo", "fail", "get_app_info", "sleep", "snapshot"];

/// dbmcp.exe's version (rust/Cargo.toml): the fake plugins are of the server's version, so that no call gets the
/// note of rule S21.
pub fn server_version(root: &Path) -> String {
    let manifest = std::fs::read_to_string(root.join("rust").join("Cargo.toml")).unwrap_or_default();
    manifest
        .lines()
        .find_map(|l| l.strip_prefix("version = \"").and_then(|v| v.strip_suffix('"')))
        .unwrap_or("0.0.0")
        .to_string()
}

/// The Program record of the fake `app`.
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

fn text(value: &str) -> Value {
    json!({"type": "text", "text": value})
}

/// The fake tools of a program whose Program record is `program`.
pub fn run(program: &Value, call: &Call<'_>) -> Result<Outcome, Aborted> {
    let a = call.arguments;
    let content = |blocks: Value| Ok(Outcome::Content(blocks));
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
                Ok(()) => content(json!([text("viewport"), {"type": "image", "file": "shot.png", "mime_type": "image/png"}])),
                Err(e) => Ok(Outcome::Error("failed".into(), format!("OSError: {e}"))),
            }
        }
        "fail" => Ok(Outcome::Error("failed".into(), a["message"].as_str().unwrap_or("the fake tool failed").into())),
        "crash" => Ok(Outcome::Error("failed".into(), "RuntimeError: boom".into())),
        "bad_result" => content(json!([{"type": "image", "file": "../outside.png", "mime_type": "image/png"}])),
        "big" => content(json!([text(&"x".repeat(a["chars"].as_u64().unwrap_or(100_000) as usize))])),
        other => Ok(Outcome::Error("unknown_tool".into(), format!("unknown tool {other}"))),
    }
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let stdin_stop = take_flag(&mut args, "--stdin-stop");
    let parsed = (|| -> Result<_, String> {
        let app = take_value(&mut args, "--app")?.unwrap_or_else(|| "daz".into());
        let root = take_value(&mut args, "--root")?.ok_or("--root is required")?;
        let stop_file = take_value(&mut args, "--stop-file")?.map(PathBuf::from);
        let max_seconds = match take_value(&mut args, "--max-seconds")? {
            Some(s) => s.parse::<f64>().map_err(|_| format!("--max-seconds {s}: not a number"))?,
            None => 60.0,
        };
        if !args.is_empty() || !["daz", "blender"].contains(&app.as_str()) {
            return Err(String::new());
        }
        Ok((app, PathBuf::from(root), stop_file, max_seconds))
    })();
    let (app, root, stop_file, max_seconds) = match parsed {
        Ok(p) => p,
        Err(e) => {
            if !e.is_empty() {
                println!("{e}");
            }
            println!(
                "usage: cargo xtask fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] \
                 [--stdin-stop]"
            );
            return 2;
        }
    };
    let program = program(&app, &server_version(&util::root()));
    let tools: Vec<String> = TOOLS.iter().map(|t| t.to_string()).collect();
    let listener = match Listener::new(&mailbox::absolute(&root), &app, program.clone(), &tools, i64::from(std::process::id())) {
        Ok(l) => l,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    listener.set_max_per_tick(4);
    if let Err(e) = listener.start(mailbox::now()) {
        println!("{e}");
        return 1;
    }
    let stop = Arc::new(AtomicBool::new(false));
    if stdin_stop {
        let stop = Arc::clone(&stop);
        std::thread::spawn(move || {
            let _ = std::io::stdin().read_to_end(&mut Vec::new());
            stop.store(true, Ordering::Relaxed);
        });
    }
    println!("listening pid={}", std::process::id());
    let _ = std::io::stdout().flush();
    let end = Instant::now() + Duration::from_secs_f64(max_seconds.max(0.0));
    let mut code = 0;
    while !stop.load(Ordering::Relaxed) && Instant::now() < end {
        if stop_file.as_ref().is_some_and(|f| f.exists()) {
            break;
        }
        if let Err(e) = listener.tick(mailbox::now(), &mut || Ok(Busy::Free), &mut |call| run(&program, call)) {
            println!("listener error: {e}");
            code = 1;
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    listener.stop();
    code
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

    #[test]
    fn the_png_is_one_colour_and_valid() {
        let png = tiny_png(2, 2, [255, 0, 0]);
        assert!(png.starts_with(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\0\x02\0\0\0\x02\x08\x02"));
        assert!(png.ends_with(b"\0\0\0\0IEND\xaeB`\x82"), "the IEND chunk with its CRC");
        let idat = png.windows(4).position(|w| w == b"IDAT").unwrap();
        let length = u32::from_be_bytes(png[idat - 4..idat].try_into().unwrap()) as usize;
        let mut pixels = Vec::new();
        flate2::read::ZlibDecoder::new(&png[idat + 4..idat + 4 + length]).read_to_end(&mut pixels).unwrap();
        assert_eq!(pixels, [0, 255, 0, 0, 255, 0, 0, 0, 255, 0, 0, 255, 0, 0]);
    }

    #[test]
    fn the_fake_answers_through_the_mailbox() {
        let tmp = scratch("fakeapp");
        let root = tmp.path();
        let program = program("blender", "9.9.9");
        let tools: Vec<String> = TOOLS.iter().map(|t| t.to_string()).collect();
        let listener = Listener::new(root, "blender", program.clone(), &tools, 777).unwrap();
        listener.set_max_per_tick(10);
        listener.start(mailbox::now()).unwrap();
        let sender = json!({"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "0.1.0"});
        let send = |tool: &str, arguments: Value| {
            let request = mailbox::send(root, "blender", 777, tool, &arguments, &sender, 30.0).unwrap();
            request["id"].as_str().unwrap().to_string()
        };
        let ids = [send("get_app_info", json!({})), send("echo", json!({"text": "hi"})), send("snapshot", json!({})),
            send("crash", json!({}))];
        assert_eq!(listener.tick(mailbox::now(), &mut || Ok(Busy::Free), &mut |c| run(&program, c)).unwrap(), 4);
        let reply = |id: &str| mailbox::take_reply(root, id).unwrap().unwrap();
        let info: Value = serde_json::from_str(reply(&ids[0])["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!((info["app"].as_str(), info["plugin_version"].as_str()), (Some("Blender"), Some("9.9.9")));
        assert_eq!(reply(&ids[1])["content"], json!([text("hi")]));
        let shot = reply(&ids[2]);
        assert_eq!(mailbox::read_result(root, &ids[2], shot["content"][1]["file"].as_str().unwrap()).unwrap(),
            tiny_png(2, 2, [255, 0, 0]));
        assert_eq!(reply(&ids[3])["error"], json!({"code": "failed", "message": "RuntimeError: boom"}));
        assert_ne!(server_version(&util::root()), "0.0.0", "rust/Cargo.toml's version was not found");
    }
}
