// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept make-job camera <folder> [--export] [--only <shot>,<shot>]` (Ferry plan item 19.1, Iray side): the job for
//! tests/daz/camera_compare.dsa and the geometry it renders (generated here, no Daz content); tests/blender/camera_back.py
//! takes its markers.obj and uniform.hdr too.
//!
//! Markers: small white spheres under a uniform dome on a black background (Iray's dome not drawn), a lattice of two
//! layers 40 cm apart; every shot's camera looks at the lattice from a distance that keeps it inside the frame whatever
//! Daz's Frame Width turns out to measure. Shots cover the plan's acceptance: 18/50/135 mm, two frame widths, square,
//! landscape and portrait images, lens shift, a camera parented to another object, an animated camera (3 frames), a
//! camera with its own render dimensions, a rolled camera, orthographic cameras, and depth of field (four small markers
//! at 100-400 cm from a camera focused at 150 cm, with and without depth of field, at two f-stops).
//! `--export`: the Daz run also writes the packages.

use super::job_files::{Mesh, Point, box_corners, cosine, sine, write_constant_hdr};
use super::jobs::folder;
use super::render_job::props;
use super::{slashes, text, usage, write_job};
use dbb_format::num::sum_f;
use dbb_synth::Random;
use serde_json::{Value, json};
use std::f64::consts::PI;
use std::fs;
use std::path::Path;

/// cm
const MARKER_RADIUS: f64 = 1.0;
const DOF_MARKER_RADIUS: f64 = 0.5;
/// The lattice's centre.
const TARGET: Point = [0.0, 100.0, -20.0];
/// cm, x extent of the front layer
const LATTICE_WIDTH: f64 = 96.0;
/// The depth of field camera, far below the lattice (neither sees the other's markers).
const DOF_ORIGIN: Point = [0.0, -3000.0, 0.0];
const DOF_FOCUS: f64 = 150.0;
/// (cm in front, x offset / distance)
const DOF_DISTANCES: [(f64, f64); 4] = [(100.0, -0.12), (150.0, -0.04), (250.0, 0.04), (400.0, 0.12)];

/// 60 markers scattered at random (a fixed seed) over the lattice's box, 96 x 64 cm and 40 cm deep, at least 9 cm apart:
/// a regular grid let a camera's image shifted by one spacing match its markers as well as the true one.
fn lattice() -> Vec<Point> {
    let mut rng = Random::new(19);
    let mut points: Vec<Point> = Vec::new();
    while points.len() < 60 {
        let p = [(-48.0, 48.0), (68.0, 132.0), (-40.0, 0.0)].map(|(a, b)| rng.uniform(a, b));
        if points.iter().all(|q| sum_f((0..3).map(|i| (p[i] - q[i]) * (p[i] - q[i]))) >= 81.0) {
            points.push(p.map(|c| format!("{c:.3}").parse().expect("a number")));
        }
    }
    points
}

fn dof_markers() -> Vec<Point> {
    DOF_DISTANCES.iter().map(|(d, k)| [DOF_ORIGIN[0] + k * d, DOF_ORIGIN[1], DOF_ORIGIN[2] - d]).collect()
}

fn spheres(centres: &[Point], radius: f64, seg: usize, rings: usize) -> Mesh {
    let mut m = Mesh { uvs: vec![[0.5, 0.5]], ..Mesh::default() };
    for [x, y, z] in centres {
        let base = m.verts.len();
        m.verts.push([*x, y + radius, *z]);
        for r in 1..rings {
            let theta = PI * r as f64 / rings as f64;
            for s in 0..seg {
                let phi = 2.0 * PI * s as f64 / seg as f64;
                m.verts.push([x + radius * sine(theta) * cosine(phi), y + radius * cosine(theta),
                              z + radius * sine(theta) * sine(phi)]);
            }
        }
        m.verts.push([*x, y - radius, *z]);
        let last = m.verts.len() - 1;
        let ring = |r: usize, s: usize| base + 1 + (r - 1) * seg + s % seg;
        let mut face = |corners: &[usize]| m.faces.push(corners.iter().map(|&i| (i, 0)).collect());
        for s in 0..seg {
            face(&[base, ring(1, s + 1), ring(1, s)]);
            for r in 1..rings - 1 {
                face(&[ring(r, s), ring(r, s + 1), ring(r + 1, s + 1), ring(r + 1, s)]);
            }
            face(&[ring(rings - 1, s), ring(rings - 1, s + 1), last]);
        }
    }
    m
}

/// A cube at the origin.
fn cube(size: f64) -> Mesh {
    let (corners, quads) = box_corners([0.0; 3], [size / 2.0; 3]);
    Mesh {
        verts: corners.to_vec(),
        uvs: vec![[0.5, 0.5]],
        faces: quads.iter().map(|q| q.iter().map(|&i| (i, 0)).collect()).collect(),
    }
}

fn unit(v: Point) -> Point {
    let n = sum_f(v.map(|c| c * c)).sqrt();
    v.map(|c| c / n)
}

/// `distance` cm from `from` along `direction`.
fn along(from: Point, direction: Point, distance: f64) -> Point {
    let u = unit(direction);
    [0, 1, 2].map(|i| from[i] + distance * u[i])
}

/// Camera position looking at TARGET from `direction`, at a distance where the lattice's front layer spans 1/2.2 of the
/// extent Frame Width measures (so it fits whichever image side that is, portrait included).
fn place(focal: f64, frame: f64, direction: Point) -> Point {
    along(TARGET, direction, 2.2 * focal / frame * LATTICE_WIDTH)
}

type Size = [u32; 2];
const LAND: Size = [800, 450];
const PORT: Size = [450, 800];
const SQUARE: Size = [600, 600];
const AHEAD: Point = [0.0, 0.0, 1.0];

/// A shot of TARGET from `direction`, with the values of `more` set.
fn shot(name: &str, size: Size, focal: f64, frame: f64, direction: Point, more: Value) -> Value {
    let mut s = props(json!({
        "name": name, "size": size, "focal": focal, "frame_width": frame, "pos": place(focal, frame, direction),
        "target": TARGET, "roll": 0.0, "shift": [0.0, 0.0],
    }));
    s.extend(props(more));
    Value::Object(s)
}

fn shots() -> Vec<Value> {
    let ahead = |name, size, focal, frame, more| shot(name, size, focal, frame, AHEAD, more);
    let key = |frame: u32, focal: f64, direction| {
        json!({"frame": frame, "focal": focal, "pos": place(focal, 36.0, direction)})
    };
    let mut r = vec![
        ahead("square50", SQUARE, 50.0, 36.0, json!({})),
        ahead("land50", LAND, 50.0, 36.0, json!({})),
        ahead("port50", PORT, 50.0, 36.0, json!({})),
        shot("land18", LAND, 18.0, 36.0, [0.2, 0.1, 1.0], json!({})),
        shot("port135", PORT, 135.0, 36.0, [-0.15, 0.05, 1.0], json!({})),
        ahead("land50fw24", LAND, 50.0, 24.0, json!({})),
        ahead("port50fw24", PORT, 50.0, 24.0, json!({})),
        ahead("shift", LAND, 50.0, 36.0, json!({"shift": [5.0, -3.0]})),
        ahead("shiftx", LAND, 50.0, 36.0, json!({"shift": [4.0, 0.0]})),
        ahead("shifty", LAND, 50.0, 36.0, json!({"shift": [0.0, 3.0]})),
        ahead("shiftsq", SQUARE, 50.0, 36.0, json!({"shift": [3.0, -2.0]})),
        ahead("shiftport", PORT, 50.0, 36.0, json!({"shift": [1.0, 2.0]})),
        ahead("shift35", LAND, 35.0, 36.0, json!({"shift": [3.0, 1.0]})),
        ahead("shift85", LAND, 85.0, 36.0, json!({"shift": [3.0, 1.0]})),
        ahead("shift24", LAND, 50.0, 24.0, json!({"shift": [3.0, 1.0]})),
        shot("roll", SQUARE, 35.0, 36.0, [0.3, -0.2, 1.0], json!({"roll": 25.0})),
        // parented: the camera is made, then put under a rotated box 30 cm behind it (its world transform kept)
        shot("parented", LAND, 35.0, 36.0, CARRIED_FROM, json!({"parent": {
            "size": CARRIER_SIZE, "behind": 30.0, "rotation": [10.0, -30.0, 5.0],
            "centre": along(place(35.0, 36.0, CARRIED_FROM), CARRIED_FROM, 30.0),
        }})),
        // the camera's own dimensions (Use Local Dimensions) instead of the render settings' 800 x 450
        ahead("local", [500, 700], 50.0, 36.0, json!({"local": true})),
        // keys at frames 0, 5 and 10 (position, aim, focal length), rendered at each
        ahead("anim", LAND, 35.0, 36.0, json!({"keys": [
            key(0, 35.0, [-0.2, 0.0, 1.0]), key(5, 50.0, [0.0, 0.1, 1.0]), key(10, 85.0, [0.25, -0.05, 1.0]),
        ]})),
    ];
    // orthographic: what the view's size follows is measured (focal length, focal distance)
    let ortho = |name, size, focal, frame, distance: f64, shift: [f64; 2]| {
        ahead(name, size, focal, frame, json!({
            "perspective": false, "focal_distance": distance, "pos": [TARGET[0], TARGET[1], TARGET[2] + 400.0],
            "shift": shift,
        }))
    };
    r.extend([
        ortho("ortho50", SQUARE, 50.0, 36.0, 300.0, [0.0, 0.0]),
        ortho("ortho100", SQUARE, 100.0, 36.0, 300.0, [0.0, 0.0]),
        ortho("ortho50far", SQUARE, 50.0, 36.0, 600.0, [0.0, 0.0]),
        ortho("ortho24land", LAND, 50.0, 24.0, 300.0, [0.0, 0.0]),
        ortho("orthoport", PORT, 50.0, 36.0, 300.0, [0.0, 0.0]),
        ortho("orthoshift", LAND, 50.0, 36.0, 300.0, [3.0, 2.0]),
    ]);
    let dof = |name, dof: Value| {
        ahead(name, LAND, 85.0, 36.0, json!({
            "pos": DOF_ORIGIN, "target": [DOF_ORIGIN[0], DOF_ORIGIN[1], DOF_ORIGIN[2] - DOF_FOCUS], "set": "dof",
            "dof": dof,
        }))
    };
    r.extend([
        dof("dof_off", Value::Null),
        dof("dof_f16", json!({"focal_distance": DOF_FOCUS, "fstop": 16.0})),
        dof("dof_f32", json!({"focal_distance": DOF_FOCUS, "fstop": 32.0})),
    ]);
    r
}

const CARRIED_FROM: Point = [-0.25, 0.15, 1.0];
/// cm, the box the parented camera is under
const CARRIER_SIZE: f64 = 10.0;

/// Takes `--only <name>,<name>` out of `args`; Err when its names are missing.
pub fn take_only(args: &mut Vec<String>) -> Result<Option<Vec<String>>, ()> {
    let Some(i) = args.iter().position(|a| a == "--only") else {
        return Ok(None);
    };
    if i + 1 >= args.len() {
        return Err(());
    }
    let names = args.drain(i..i + 2).next_back().expect("the names");
    Ok(Some(names.split(',').map(str::to_string).collect()))
}

/// Takes `flag` out of `args`.
pub fn take_flag(args: &mut Vec<String>, flag: &str) -> bool {
    let before = args.len();
    args.retain(|a| a != flag);
    args.len() < before
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let export = take_flag(&mut args, "--export");
    let Ok(only) = take_only(&mut args) else {
        return usage();
    };
    match args.as_slice() {
        [out] if !out.starts_with("--") => make(&folder(out), export, only),
        _ => usage(),
    }
}

fn make(out: &Path, export: bool, only: Option<Vec<String>>) -> u8 {
    fs::create_dir_all(out).unwrap_or_else(|e| panic!("{}: {e}", out.display()));
    let (hdr, markers_obj) = (out.join("uniform.hdr"), out.join("markers.obj"));
    let (dof_obj, carrier_obj) = (out.join("dof.obj"), out.join("carrier.obj"));
    write_constant_hdr(&hdr);
    let (markers, dof) = (lattice(), dof_markers());
    spheres(&markers, MARKER_RADIUS, 12, 6).write(&markers_obj);
    spheres(&dof, DOF_MARKER_RADIUS, 16, 8).write(&dof_obj);
    cube(CARRIER_SIZE).write(&carrier_obj);
    let mut shots = shots();
    shots.retain(|s| only.as_ref().is_none_or(|names| names.iter().any(|n| n == text(&s["name"]))));
    let job = write_job(out, &json!({
        "hdr": slashes(&hdr),
        "environment": 0.75,
        "cm2Factor": 5e-5, // as render_job.rs: the dome at 0.75 comes out at about 0.75
        "maxSamples": 64,
        "maxSamplesDof": 512,
        "maxTimeSec": 60,
        "markers": {"file": slashes(&markers_obj), "centres": markers, "radius": MARKER_RADIUS},
        "dof": {"file": slashes(&dof_obj), "centres": dof, "radius": DOF_MARKER_RADIUS},
        "carrier": slashes(&carrier_obj),
        "shots": shots,
        "export": export,
    }));
    println!("{}", job.display());
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;
    use std::collections::HashSet;

    #[test]
    fn markers_keep_their_distance_inside_the_box() {
        let m = lattice();
        assert_eq!(m.len(), 60);
        for (i, p) in m.iter().enumerate() {
            assert!((-48.0..=48.0).contains(&p[0]) && (68.0..=132.0).contains(&p[1]) && (-40.0..=0.0).contains(&p[2]));
            assert!(m[..i].iter().all(|q| (0..3).map(|k| (p[k] - q[k]).powi(2)).sum::<f64>().sqrt() > 8.99), "{i}");
        }
        // what random.Random(19) of Python 3.14 gives first (the runs before plan item 38 rendered these)
        assert_eq!(m[0], [17.004, 118.234, -19.181]);
    }

    #[test]
    fn a_shot_frames_the_lattice_and_each_has_its_name() {
        // 2.2 x 50/36 x 96 cm in front of the target
        assert!((place(50.0, 36.0, AHEAD)[2] - (-20.0 + 293.333_333_333)).abs() < 1e-6);
        let all = shots();
        let names: HashSet<&str> = all.iter().map(|s| text(&s["name"])).collect();
        assert_eq!((all.len(), names.len()), (28, 28));
        let parent = &all.iter().find(|s| s["name"] == "parented").unwrap();
        let (centre, pos) = (&parent["parent"]["centre"], &parent["pos"]);
        let behind: f64 = (0..3).map(|i| (centre[i].as_f64().unwrap() - pos[i].as_f64().unwrap()).powi(2)).sum();
        assert!((behind.sqrt() - 30.0).abs() < 1e-9);
    }

    #[test]
    fn only_the_shots_asked_for() {
        let dir = TempDir::new("xtask-camera-").unwrap();
        let out = dir.path().to_string_lossy().into_owned();
        let run = |more: &[&str]| main(&[&[out.as_str()], more].concat().iter().map(|s| s.to_string()).collect::<Vec<_>>());
        assert_eq!(run(&["--only", "anim,land50", "--export"]), 0);
        let job = super::super::read(dir.path().join("job.json"));
        let names: Vec<&str> = job["shots"].as_array().unwrap().iter().map(|s| text(&s["name"])).collect();
        assert_eq!((names, &job["export"]), (vec!["land50", "anim"], &json!(true)));
        for (file, vertices, faces) in [("markers.obj", 60 * 62, 60 * 72), ("dof.obj", 4 * 114, 4 * 128), ("carrier.obj", 8, 6)] {
            let obj = fs::read_to_string(dir.path().join(file)).unwrap();
            let count = |kind: &str| obj.lines().filter(|l| l.starts_with(kind)).count();
            assert_eq!((count("v "), count("f ")), (vertices, faces), "{file}");
        }
        assert_eq!((run(&["--only"]), run(&["more"]), main(&[])), (2, 2, 2));
    }
}
