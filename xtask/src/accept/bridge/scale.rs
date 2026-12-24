// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check scale <run>`: checks the scale and inherits_scale rule of dbb-format's pose.rs against a
//! tests/daz/probe_scale.dsa run (live Daz data; the data stays in work/). (was tests/daz/check_scale.py)
//!
//! For every pose, pose::world_matrices puts every bone's centre and end within TOL of Daz's, the channels
//! pose::channels_from_world reads back from Daz's matrices give Daz's matrices again and Daz's own scale values, and the
//! old rule (every bone inherits its parent's scale) is off by more than 1 cm (negative control).

use super::run_folder;
use dbb_format::num::{Num, sum_f};
use dbb_format::package;
use dbb_format::pose::{self, Bone, BonePose, ByName, M4};
use dbb_format::value::{Dict, Value as Record};
use std::path::Path;

/// cm
const TOL: f64 = 1e-4;

fn record(fields: Vec<(&str, Record)>) -> Record {
    Record::Dict(Dict(fields.into_iter().map(|(k, v)| (k.to_string(), v)).collect()))
}

fn field<'a>(record: &'a Record, key: &str) -> &'a Record {
    record.get(key).unwrap_or_else(|| panic!("no {key}"))
}

fn numbers(list: &Record) -> Vec<f64> {
    list.items().iter().map(|x| x.num().expect("a number").f()).collect()
}

/// Rest to world from a record [m11..m34, ox, oy, oz] (Daz: a rest point p goes to M (p - o)).
fn daz_world(rec: &[f64]) -> M4 {
    let mut m = [[Num::Float(0.0); 4]; 4];
    for r in 0..3 {
        for c in 0..3 {
            m[r][c] = rec[4 * r + c].into();
        }
        m[r][3] = (rec[4 * r + 3] - sum_f((0..3).map(|k| rec[4 * r + k] * rec[12 + k]))).into();
    }
    m[3][3] = Num::Float(1.0);
    m
}

/// The largest difference of a bone's centre or end between two poses, and the bone.
fn worst(skeleton: &[Bone], model: &ByName<M4>, truth: &ByName<M4>) -> (f64, String) {
    let mut most = (f64::NEG_INFINITY, String::new());
    for bone in skeleton {
        let name = bone.name().expect("a name");
        for p in [bone.center().expect("a centre"), bone.end().expect("an end")] {
            let [a, b] = [model, truth].map(|m| pose::transform_point(m.get(name).expect("a bone"), p));
            let d = (0..3).map(|i| (a[i].f() - b[i].f()).abs()).fold(0.0, f64::max);
            // as Python's max of (distance, name): of equal distances the later name
            if d > most.0 || (d == most.0 && name > most.1.as_str()) {
                most = (d, name.to_string());
            }
        }
    }
    most
}

fn world(skeleton: &[Bone], channels: &[BonePose]) -> ByName<M4> {
    pose::world_matrices(skeleton, channels, None, &|_| None).expect("a pose")
}

/// One pose of the run: what it measured, printed, and whether it passed.
fn check_pose(name: &str, bones: &Record, skeleton: &[Bone]) -> bool {
    let (mut channels, mut truth) = (Vec::new(), ByName::default());
    for bone in skeleton {
        let bone = bone.name().expect("a name");
        let rec = field(bones, bone);
        let keys = ["rotation", "translation", "scale", "general_scale"];
        let mut fields = vec![("bone", Record::str(bone))];
        fields.extend(keys.map(|k| (k, field(rec, k).clone())));
        channels.push(BonePose::from_value(&record(fields)).expect("a bone's channels"));
        truth.insert(bone, daz_world(&numbers(field(rec, "ws"))));
    }
    let model = worst(skeleton, &world(skeleton, &channels), &truth);
    let inheriting: Vec<Bone> = skeleton.iter().map(|b| Bone { inherits_scale: true, ..b.clone() }).collect();
    let old = worst(&inheriting, &world(&inheriting, &channels), &truth);
    let back = pose::channels_from_world(skeleton, &|bone| truth.get(bone).copied(), None, &|_| None).expect("channels");
    let floats = |v: &[f64]| Record::List(v.iter().map(|&x| Record::Float(x)).collect());
    let again: Vec<BonePose> = back.items.iter().map(|(bone, c)| BonePose::from_value(&record(vec![
        ("bone", Record::str(bone.as_str())), ("rotation", floats(&c.rotation)), ("translation", floats(&c.translation)),
        ("scale", floats(&c.scale)), ("general_scale", Record::Float(1.0))])).expect("a bone's channels")).collect();
    let round_trip = worst(skeleton, &world(skeleton, &again), &truth);
    let scale = back.items.iter().map(|(bone, c)| {
        let rec = field(bones, bone);
        let general = field(rec, "general_scale").num().expect("a number").f();
        numbers(field(rec, "scale")).iter().zip(c.scale).map(|(s, b)| (b - s * general).abs()).fold(0.0, f64::max)
    }).fold(0.0, f64::max);
    let passed = model.0 <= TOL && round_trip.0 <= TOL && scale <= 1e-5 && old.0 > 1.0;
    println!("{name}: model {:.2e} cm ({}), round trip {:.2e} cm, scale channels {scale:.1e}, every bone inheriting {:.2} cm \
        ({}) -> {}", model.0, model.1, round_trip.0, old.0, old.1, if passed { "ok" } else { "FAIL" });
    passed
}

fn check(result: &Path) -> bool {
    let text = std::fs::read(result).unwrap_or_else(|e| panic!("{}: {e}", result.display()));
    let data = package::parse_json(&text, &result.to_string_lossy()).unwrap_or_else(|e| panic!("{e}"));
    let skeleton = pose::skeleton(field(&data, "skeleton")).expect("a skeleton");
    let inheriting: Vec<&str> = skeleton.iter().filter(|b| b.inherits_scale).map(|b| b.name().expect("a name")).collect();
    println!("{} bones, inherits_scale true: {}", skeleton.len(), serde_json::json!(inheriting));
    let poses = field(&data, "poses").as_dict().expect("poses");
    let mut ok = field(&data, "ok").truthy() && skeleton.len() > 100 && !poses.is_empty();
    for (name, bones) in poses.iter() {
        ok &= check_pose(name, bones, &skeleton);
    }
    ok
}

pub fn main(args: Vec<String>) -> u8 {
    match run_folder(args) {
        Ok(run) => u8::from(!check(&run.join("result.json"))),
        Err(code) => code,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dazs_record_turns_about_the_bones_centre() {
        // a quarter turn about Z that puts the centre (1, 2, 3) at (10, 20, 30): (2, 2, 3) lands at (10, 21, 30)
        let m = daz_world(&[0.0, -1.0, 0.0, 10.0, 1.0, 0.0, 0.0, 20.0, 0.0, 0.0, 1.0, 30.0, 1.0, 2.0, 3.0]);
        let at = |p: [f64; 3]| pose::transform_point(&m, p.map(Num::Float)).map(Num::f);
        assert_eq!((at([1.0, 2.0, 3.0]), at([2.0, 2.0, 3.0])), ([10.0, 20.0, 30.0], [10.0, 21.0, 30.0]));
    }
}
