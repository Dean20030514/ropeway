// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check probe <run folder>`: checks crates/dbb-format/src/rotation.rs against a tests/daz/probe_api.dsa run
//! (live Daz data; the data stays in work/). Exit code 0 = every probed bone and the child-position check match within
//! tolerance. (was tests/daz/check_probe.py)

use super::{items, nums, read, run_folder, text};
use crate::live::{at, truthy};
use dbb_format::num::{Float, Num};
use dbb_format::rotation::{Order, Quat, local_rotation, quat_from_daz, quat_mul, rotate_vector};
use serde_json::Value;

const TOL: f64 = 1e-5;

fn floats<const N: usize>(v: &Value) -> [Num; N] {
    let v: Vec<Num> = nums(v).into_iter().map(Float).collect();
    v.try_into().unwrap_or_else(|v: Vec<Num>| panic!("{} numbers, not {N}", v.len()))
}

/// The largest difference; q and -q are the same rotation.
fn quat_error(a: Quat, b: Quat) -> f64 {
    let largest = |d: &dyn Fn(Num, Num) -> Num| a.iter().zip(b).map(|(&x, y)| d(x, y).f().abs()).fold(0.0, f64::max);
    largest(&|x, y| x - y).min(largest(&|x, y| x + y))
}

fn point_error(a: [Num; 3], b: [Num; 3]) -> f64 {
    a.iter().zip(b).map(|(&x, y)| (x - y).f().abs()).fold(0.0, f64::max)
}

/// How far a probed bone's world rotation is from its channels composed with its parent's.
fn bone_error(bone: &Value) -> f64 {
    let quat = |key: &str| quat_from_daz(floats(at(bone, key)));
    let order = Order::parse(text(at(bone, "rotationOrder"))).expect("a rotation order");
    let channels: [Num; 3] = floats(at(bone, "channels"));
    let local = local_rotation(&channels, order, quat("orientation")).expect("the local rotation");
    quat_error(quat_mul(quat("parentWsRot"), local), quat("wsRot"))
}

/// How far (the forearm's place through the upper arm's rotation, in cm; DzQuat.multVec's result) are from ours.
fn convention_errors(c: &Value) -> (f64, f64) {
    let q = quat_from_daz(floats(at(c, "armWsRot")));
    let point = |key: &str| floats::<3>(at(c, key));
    let (child, parent, place) = (point("foreOrigin"), point("armOrigin"), point("armWsPos"));
    let turned = rotate_vector(q, [0, 1, 2].map(|i| child[i] - parent[i]));
    let x = rotate_vector(q, [Float(1.0), Float(0.0), Float(0.0)]);
    (point_error([0, 1, 2].map(|i| place[i] + turned[i]), point("foreWsPos")), point_error(x, point("multVecX")))
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let result = read(run.join("result.json"));
    let data = at(&result, "data");
    let mut failures = 0;
    for bone in items(at(data, "posedBones")).iter().filter(|b| !truthy(&b["missing"])) {
        let e = bone_error(bone);
        failures += usize::from(e > TOL);
        println!("{:12} {} channels {}: error {e:.2e}", text(at(bone, "name")), text(at(bone, "rotationOrder")),
            at(bone, "channels"));
    }
    let conventions = &data["conventions"];
    if truthy(conventions) {
        let (place, vector) = convention_errors(conventions);
        failures += usize::from(place > 1e-3) + usize::from(vector > TOL);
        println!("child position through the parent rotation: error {place:.2e} cm");
        println!("DzQuat.multVec agrees with quat_from_daz: error {vector:.2e}");
    }
    println!("{}", if failures == 0 { "OK".into() } else { format!("{failures} FAILED") });
    u8::from(failures > 0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_quarter_turn_about_x() {
        // Daz reports the conjugate: a turn of +90 degrees about X is [cos 45, -sin 45, 0, 0] there
        let h = 0.5f64.sqrt();
        let bone = json!({"rotationOrder": "XYZ", "channels": [90.0, 0.0, 0.0], "orientation": [1.0, 0.0, 0.0, 0.0],
            "parentWsRot": [1.0, 0.0, 0.0, 0.0], "wsRot": [h, -h, 0.0, 0.0]});
        assert!(bone_error(&bone) < 1e-12);
        let with = |key: &str, value: Value| {
            let mut other = bone.clone();
            other[key] = value;
            bone_error(&other)
        };
        assert!(with("wsRot", json!([-h, h, 0.0, 0.0])) < 1e-12, "the same rotation");
        assert!(with("wsRot", json!([h, h, 0.0, 0.0])) > 0.5, "the other way round");
        assert!(with("channels", json!([90.01, 0.0, 0.0])) > TOL);
    }

    #[test]
    fn a_child_is_carried_by_its_parents_rotation() {
        // +90 degrees about X carries +Y to +Z, and leaves X
        let h = 0.5f64.sqrt();
        let c = json!({"armWsRot": [h, -h, 0.0, 0.0], "armOrigin": [1.0, 1.0, 1.0], "foreOrigin": [1.0, 3.0, 1.0],
            "armWsPos": [5.0, 5.0, 5.0], "foreWsPos": [5.0, 5.0, 7.0], "multVecX": [1.0, 0.0, 0.0]});
        let (place, vector) = convention_errors(&c);
        assert!(place < 1e-12 && vector < 1e-12, "{place} {vector}");
    }
}
