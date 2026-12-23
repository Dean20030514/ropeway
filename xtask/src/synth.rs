// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask synth <command>`: the generated test data (crates/dbb-synth) for the tests that are not Rust and for
//! DazBlenderMCP's checks (plan item 29.4). Exit code 0 = done, 1 = failed (the error on stderr), 2 = usage error.
//!
//! - `call <function>`: one generator by its name, as bridge/tests/_synth.py calls it. Reads
//!   `{"args": [...], "kwargs": {...}, "rng": state or null}` from stdin and writes `{"result": ..., "rng": ...}`. The
//!   state is `list(random.Random.getstate())`; the `rng` argument itself is null among `args`. An error is written as
//!   Python writes the exception's last line: `ValueError: ...`.
//! - `constants`: every constant by name, as JSON.
//! - `bvh <file>`: random motion on a Mixamo-named skeleton as a BVH file; prints its counts as JSON.
//! - `package cameras|lights <folder>`: an exchange package with two cameras and nothing else, or with the cube figure,
//!   four lights, the environment and tone mapping; prints `written`.
//! - `phone`: a fake iPhone running iFacialMocap (`synth_phone.rs`).

use crate::synth_phone;
use crate::util::take_value;
use dbb_format::num::{Float, Num};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, json, package};
use dbb_synth::cube::{Cube, cube_figure_package};
use dbb_synth::motion::{self, Motion};
use dbb_synth::{Random, dict, list, scene};
use std::io::Read;

const USAGE: &str = "usage: cargo xtask synth call <function>
           a generator by name: {\"args\": [], \"kwargs\": {}, \"rng\": state or null} on stdin,
           {\"result\": ..., \"rng\": ...} on stdout
       cargo xtask synth constants
       cargo xtask synth bvh <file> [--seed 51] [--prefix mixamorig:] [--frames 24]
       cargo xtask synth package cameras|lights <folder>
       cargo xtask synth phone [--host 127.0.0.1] [--port 49984] [--pc-port 49983] [--seconds 60] [--fps 60]
           [--pause-at S] [--pause-for S] [--wait 60] [--seed 0] [--record <file.json>]";

/// What a command ends with: what to print, or an error; None: not a command
type Done = Option<Result<String>>;

pub fn main(args: &[String]) -> u8 {
    let rest = args.get(1..).unwrap_or_default().to_vec();
    let done: Done = match args.first().map(String::as_str) {
        Some("call") => match rest.as_slice() {
            [name] if !name.starts_with("--") => Some(call_from_stdin(name)),
            _ => None,
        },
        Some("constants") if rest.is_empty() => Some(json::dumps(&dbb_synth::constants(), false)),
        Some("bvh") => bvh(rest),
        Some("package") => match rest.as_slice() {
            [what, folder] if !folder.starts_with("--") => write_package(what, folder),
            _ => None,
        },
        Some("phone") => match synth_phone::Options::read(rest) {
            Ok(options) => return synth_phone::main(options),
            Err(problem) => {
                println!("{problem}");
                None
            }
        },
        _ => None,
    };
    match done {
        Some(Ok(text)) => {
            println!("{text}");
            0
        }
        Some(Err(e)) => {
            eprintln!("{}", python_error(&e));
            1
        }
        None => {
            println!("{USAGE}");
            2
        }
    }
}

/// An error as the last line of a Python traceback: the exception Python would have raised, and its text
fn python_error(e: &Error) -> String {
    let class = match e {
        Error::Type(_) => "TypeError",
        Error::Attribute(_) => "AttributeError",
        Error::Key(_) => "KeyError",
        Error::Index(_) => "IndexError",
        Error::ZeroDivision(_) => "ZeroDivisionError",
        Error::Overflow(_) => "OverflowError",
        Error::Io { .. } => "OSError",
        _ => "ValueError", // the exchange format's own exceptions are ValueErrors too
    };
    format!("{class}: {e}")
}

fn call_from_stdin(name: &str) -> Result<String> {
    let mut text = String::new();
    std::io::stdin().read_to_string(&mut text).map_err(|e| Error::Value(format!("stdin: {e}")))?;
    call(name, &text)
}

/// `synth call`: the request's text to the answer's
fn call(name: &str, request: &str) -> Result<String> {
    let request = json::loads_any(request).map_err(|e| Error::Value(format!("the request is not JSON: {e}")))?;
    let args = match request.get_some("args") {
        None => &[][..],
        Some(Value::List(l)) => l,
        Some(_) => return Err(Error::Value("the request's args are a list".into())),
    };
    let none = Dict::new();
    let kwargs = match request.get_some("kwargs") {
        None => &none,
        Some(v) => v.as_dict().ok_or_else(|| Error::Value("the request's kwargs are an object".into()))?,
    };
    let rng = request.get_some("rng").map(Random::from_state).transpose()?;
    let (result, rng) = dbb_synth::call(name, args, kwargs, rng)?;
    json::dumps(&dict! { "result" => result, "rng" => rng.map(|r| r.state()) }, false)
}

/// `synth bvh`: what the check of DazBlenderMCP's BVH import opens
fn bvh(mut args: Vec<String>) -> Done {
    let prefix = take_value(&mut args, "--prefix").ok()?;
    let seed = take_value(&mut args, "--seed").ok()?.map_or(Ok(51), |v| v.parse()).ok()?;
    let frames = take_value(&mut args, "--frames").ok()?.map_or(Ok(motion::MOTION_FRAMES), |v| v.parse()).ok()?;
    let [file] = args.as_slice() else { return None };
    if file.starts_with("--") || frames < 1 {
        return None;
    }
    Some(write_bvh(file, seed, prefix.as_deref().unwrap_or(motion::MIXAMO_PREFIX), frames))
}

fn write_bvh(file: &str, seed: i64, prefix: &str, frames: i64) -> Result<String> {
    let skeleton = motion::mixamo_skeleton(prefix, Float(motion::MOTION_SIZE));
    let mut rng = Random::new(seed);
    let moves = motion::random_motion(&skeleton, &mut rng, Motion { frames, ..Motion::default() })?;
    let fps = Num::Float(motion::MOTION_FPS);
    let text = motion::bvh_text(&skeleton, &moves, fps, motion::BVH_ORDER)?;
    std::fs::write(file, text).map_err(|e| Error::Io { error: e.into(), path: file.to_string() })?;
    json::dumps(&dict! { "joints" => skeleton.len(), "frames" => moves.len(), "fps" => fps }, false)
}

/// `synth package`: what the checks of DazBlenderMCP's scene tools import
fn write_package(what: &str, folder: &str) -> Done {
    let made = match what {
        "cameras" => scene::two_cameras_package().map(|manifest| (manifest, dict! {})),
        "lights" => cube_figure_package(Cube::default()).and_then(|(mut manifest, objects)| {
            scene::add_cube_lights(&mut manifest)?;
            Ok((manifest, objects))
        }),
        _ => return None,
    };
    Some(made.and_then(|(manifest, objects)| {
        let Value::Dict(objects) = objects else { return Err(Error::Type("objects are a dict".into())) };
        package::write_package(folder, &manifest, objects, false)?;
        Ok("written".to_string())
    }))
}

/// A recording's frame as the phone writes it to a file: [text, values]
pub fn frame_value(text: &str, sent: &[(String, f64)]) -> Value {
    let mut values = Dict::new();
    for (name, v) in sent {
        values.insert(name.as_str(), Value::Float(*v));
    }
    list![text, values]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

    fn args(words: &[&str]) -> Vec<String> {
        words.iter().map(|w| w.to_string()).collect()
    }

    #[test]
    fn a_call_reads_and_writes_json() {
        let text = call("_ctl", r#"{"args": ["a", "A", 1, 0.0, 2], "kwargs": {"clamped": true}}"#).unwrap();
        let want = concat!(
            r#"{"result":{"id":"a","label":"A","group":"/Pose Controls/Tests","value":1,"min":0.0,"max":2,"#,
            r#""clamped":true,"slider":false,"inputs":[]},"rng":null}"#
        );
        assert_eq!(text, want); // 1 stays an int, 0.0 a float, the keys in order
    }

    #[test]
    fn a_call_goes_on_with_the_generator_given() {
        // random.Random(51): 0.243517762709337, 0.502208989503156, 0.16193751429080594 (CPython)
        let request = |rng: &Random| format!(
            r#"{{"args": [null], "kwargs": {{}}, "rng": {}}}"#, json::dumps(&rng.state(), false).unwrap()
        );
        let mut rng = Random::new(51);
        let answer = json::loads_any(&call("random_shape", &request(&rng)).unwrap()).unwrap();
        let drawn = [0.243517762709337, 0.502208989503156, 0.16193751429080594].map(|x: f64| -1.0 + 2.0 * x);
        let got: Vec<f64> = ["ShapeFigure:Tall", "ShapeFigure:HeadSize", "ShapeFigure:Size"]
            .iter()
            .map(|id| answer.get("result").unwrap().get(id).unwrap().num().unwrap().f())
            .collect();
        assert_eq!(got, drawn);
        for _ in 0..3 {
            rng.random();
        }
        assert_eq!(Random::from_state(answer.get("rng").unwrap()).unwrap(), rng);
    }

    #[test]
    fn errors_name_pythons_exception() {
        let problem = |name: &str, request: &str| python_error(&call(name, request).unwrap_err());
        let slider = r#"{"args": [{"CubeFigure": 1}, []]}"#;
        assert!(problem("slider_split", slider).starts_with("TypeError: "));
        assert_eq!(problem("nothing", "{}"), r#"KeyError: "no generator named nothing""#);
        assert!(problem("random_shape", r#"{"args": [null]}"#).contains("needs the state of a random.Random"));
        assert!(problem("box_prop", "[").starts_with("ValueError: the request is not JSON"));
        assert!(problem("cube_frame", "{}").contains("missing 1 required argument: 'f'"));
        assert!(problem("cube_frame", r#"{"args": [1], "kwargs": {"f": 1}}"#).contains("multiple values"));
        assert!(problem("cube_figure", r#"{"kwargs": {"slider": true}}"#).contains("unexpected keyword argument"));
        assert!(problem("cube_figure", r#"{"args": [1]}"#).contains("'sliders' is a bool here, not int"));
    }

    #[test]
    fn usage_errors() {
        for words in [
            &[][..], &["nothing"], &["call"], &["call", "a", "b"], &["constants", "x"], &["bvh"],
            &["bvh", "a.bvh", "--seed", "x"], &["bvh", "a.bvh", "--frames", "0"], &["package", "cameras"],
            &["package", "chairs", "folder"], &["phone", "extra"], &["phone", "--fps", "0"], &["phone", "--port"],
        ] {
            assert_eq!(main(&args(words)), 2, "{words:?}");
        }
    }

    #[test]
    fn the_files_of_the_mcp_checks() {
        let tmp = scratch("synth");
        let path = |name: &str| tmp.path().join(name).to_str().unwrap().to_string();
        let bvh = path("walk.bvh");
        assert_eq!(main(&args(&["bvh", &bvh])), 0);
        let text = std::fs::read_to_string(&bvh).unwrap();
        assert_eq!(text.matches("JOINT ").count() + text.matches("ROOT ").count(), 52);
        assert!(text.contains("ROOT mixamorig:Hips\n") && text.contains("\nFrames: 24\n") && !text.contains('\r'));
        for (what, key, names) in
            [("cameras", "cameras", &["Cam_A", "Cam_B"][..]), ("lights", "lights", &["Key", "Panel", "Bulb", "Sun"])]
        {
            let folder = path(what);
            assert_eq!(main(&args(&["package", what, &folder])), 0);
            let p = package::read_package(&folder, true).unwrap();
            let got: Vec<String> =
                p.manifest.get(key).unwrap().items().iter().map(|r| r.get("id").unwrap().py_str()).collect();
            assert_eq!(got, names);
        }
    }
}
