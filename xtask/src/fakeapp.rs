// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] [--stdin-stop]
//! [--render-seconds N] [--content-dir <folder>]`:
//! a stand-in for Daz Studio or Blender, for tests and manual tries only (plan item 42; it replaces
//! tests/fakeapp.py). It listens on the mailbox through the mailbox crate's listener and answers with the fake tools
//! of crates/ropeway/tests/common/fake.rs, every 20 ms, until the stop file appears, N seconds pass (default 60) or, with
//! --stdin-stop, stdin closes. With --render-seconds it has a render_image too, which takes that long or until it is
//! asked to stop (rule M17) and only says which. With --content-dir its get_app_info names that content directory, which
//! the server's search_content then searches (rule S15).

use crate::fake::{self, TOOLS, program};
use crate::util::{self, take_flag, take_value};
use dazblender_mailbox::listener::{Aborted, Busy, Call, Listener, Outcome};
use dazblender_mailbox::mailbox;
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

/// ropeway.exe's version (crates/ropeway/Cargo.toml): the fake plugins are of the server's version, so that no call
/// gets the note of rule S21.
pub fn server_version() -> String {
    crate::release::crate_version(&util::root().join("crates").join("ropeway").join("Cargo.toml"))
}

/// A render of `seconds`, or as long as nobody asks to stop it.
fn render(call: &Call<'_>, seconds: f64) -> Outcome {
    let (marker, end) = (call.stop_file(), Instant::now() + Duration::from_secs_f64(seconds));
    while Instant::now() < end {
        if marker.exists() {
            let _ = std::fs::remove_file(&marker);
            return Outcome::Content(json!([fake::text("stopped")]));
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    Outcome::Content(json!([fake::text("rendered")]))
}

/// The fake tools (crates/ropeway/tests/common/fake.rs, shared with the black-box tests).
pub fn run(program: &Value, call: &Call<'_>) -> Result<Outcome, Aborted> {
    Ok(fake::run(program, call).unwrap_or_else(|| Outcome::Error("unknown_tool".into(), format!("unknown tool {}", call.tool))))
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
        let render_s = match take_value(&mut args, "--render-seconds")? {
            Some(s) => Some(s.parse::<f64>().ok().filter(|s| (0.0..=3600.0).contains(s)).ok_or("--render-seconds: 0 to 3600")?),
            None => None,
        };
        let content_dir = take_value(&mut args, "--content-dir")?;
        if !args.is_empty() || !["daz", "blender"].contains(&app.as_str()) {
            return Err(String::new());
        }
        Ok((app, PathBuf::from(root), stop_file, max_seconds, render_s, content_dir))
    })();
    let (app, root, stop_file, max_seconds, render_s, content_dir) = match parsed {
        Ok(p) => p,
        Err(e) => {
            if !e.is_empty() {
                println!("{e}");
            }
            println!(
                "usage: cargo xtask fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] \
                 [--stdin-stop] [--render-seconds N] [--content-dir <folder>]"
            );
            return 2;
        }
    };
    let program = program(&app, &server_version());
    let tools: Vec<String> = TOOLS.iter().copied().chain(render_s.map(|_| "render_image")).map(str::to_string).collect();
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
        if let Err(e) = listener.tick(mailbox::now(), &mut || Ok(Busy::Free), &mut |call| match render_s {
            Some(s) if call.tool == "render_image" => Ok(render(call, s)),
            _ if call.tool == "get_app_info" && content_dir.is_some() => {
                let info = json!({"app": program["app"], "pid": std::process::id(), "content_directories": [content_dir]});
                Ok(Outcome::Content(json!([fake::text(&info.to_string())])))
            }
            _ => run(&program, call),
        }) {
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
    use crate::fake::{text, tiny_png};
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
        let sender = json!({"app": "Ropeway", "app_version": "0.1.0", "plugin_version": "0.1.0"});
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
        assert_ne!(server_version(), "0.0.0", "crates/ropeway/Cargo.toml's version was not found");
    }
}
