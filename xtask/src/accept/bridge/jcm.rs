// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check jcm <check run>` (plan item 6): compares Blender's corrective and driven-channel values with Daz's
//! for the same poses. (was tests/daz/check_jcm.py)
//!
//! Reads a tests/daz/jcm_g9.dsa run in mode "check" (job.json lists the pose files of tests/blender/check_jcm.py,
//! ds_values.json holds what Daz computed) and checks every value: |Blender - Daz| <= 0.001 for correctives (shape key
//! values); driven channels are angles in degrees (or cm) and get 0.001 of their own scale, max(1, |value|).
//! Needs at least 20 native and 20 Rigify poses per pose file. Negative control: each pose's Blender values against the
//! Daz values of the next pose must fail.

use super::{file_name, items, num, read, run_folder, text};
use crate::live::at;
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::path::Path;

const TOL: f64 = 1e-3;
const MIN_POSES: usize = 20;

/// The worst error of a comparison, where it was, and how many values were compared.
struct Compared {
    worst: f64,
    place: Value,
    count: usize,
    failures: usize,
}

fn values(pose: &Value) -> impl Iterator<Item = (&String, &Value)> {
    at(pose, "values").as_object().into_iter().flatten()
}

/// Compares pose by pose; `shift` pairs pose i with Daz's pose i + shift.
fn compare(blender: &[&Value], daz: &[&Value], driven: &BTreeSet<&str>, shift: usize) -> Compared {
    let mut c = Compared { worst: 0.0, place: Value::Null, count: 0, failures: 0 };
    for (i, pose) in blender.iter().enumerate() {
        let theirs = at(daz[(i + shift) % blender.len()], "values");
        for (id, v) in values(pose) {
            let seen = theirs.get(id).filter(|d| !d.is_null()).unwrap_or_else(|| panic!("Daz has no value for {id}"));
            let scale = if driven.contains(id.as_str()) { num(seen).abs().max(1.0) } else { 1.0 };
            let err = (num(v) - num(seen)).abs() / scale;
            c.count += 1;
            c.failures += usize::from(err > TOL);
            if err > c.worst {
                (c.worst, c.place) = (err, json!([at(pose, "label"), id, v, seen]));
            }
        }
    }
    c
}

/// One pose file against Daz's values for it, native and Rigify; whether both are good.
fn check_file(name: &str, data: &Value, daz: &Value) -> bool {
    let poses = items(at(data, "poses"));
    if items(daz).is_empty() || items(daz).len() != poses.len() {
        println!("{name}: Daz values missing or incomplete");
        return false;
    }
    let driven: BTreeSet<&str> = items(at(data, "driven_controls")).iter().map(text).collect();
    let ids: BTreeSet<&str> = poses.iter().flat_map(|p| values(p).map(|(id, _)| id.as_str())).collect();
    let correctives: Vec<&str> = ids.difference(&driven).copied().collect();
    let mut ok = true;
    for mode in ["native", "rigify"] {
        let of_mode = |list: &'_ [Value]| -> Vec<usize> {
            list.iter().enumerate().filter(|(_, p)| at(p, "mode") == mode).map(|(i, _)| i).collect()
        };
        let blender: Vec<&Value> = of_mode(poses).into_iter().map(|i| &poses[i]).collect();
        let theirs: Vec<&Value> = of_mode(items(daz)).into_iter().map(|i| &items(daz)[i]).collect();
        let c = compare(&blender, &theirs, &driven, 0);
        let strongest = |id: &str| theirs.iter().map(|d| num(at(at(d, "values"), id)).abs()).fold(0.0, f64::max);
        let active = correctives.iter().filter(|id| strongest(id) > 0.05).count();
        let shifted = compare(&blender, &theirs, &driven, 1).worst;
        let good = blender.len() >= MIN_POSES && c.worst <= TOL && shifted > TOL;
        ok &= good;
        println!("{name} {mode}: {} poses, {} values ({} correctives, {} driven channels), worst {:.2e} at {}, {} over \
                  {TOL}; {active} correctives reach 0.05 in Daz; negative control (poses shifted): worst {shifted:.2e} -> \
                  {} => {}", blender.len(), c.count, correctives.len(), driven.len(), c.worst, c.place, c.failures,
            if shifted > TOL { "fails as it should" } else { "PASSES (bad)" }, if good { "OK" } else { "FAILED" });
    }
    ok
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (job, daz) = (read(run.join("job.json")), read(run.join("ds_values.json")));
    let mut ok = true;
    for path in items(at(&job, "poses")) {
        let name = file_name(text(path));
        ok &= check_file(name, &read(Path::new(text(path))), &daz[name]);
    }
    println!("{}", if ok { "OK" } else { "FAILED" });
    u8::from(!ok)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `n` poses of each mode whose corrective and driven channel grow with the pose.
    fn poses(n: usize, off: f64) -> Value {
        let pose = |mode: &str, i: usize| json!({"mode": mode, "label": format!("{mode}-{i}"),
            "values": {"jcm": i as f64 / 10.0 + off, "angle": 100.0 * i as f64 + off}});
        Value::Array(["native", "rigify"].iter().flat_map(|mode| (0..n).map(move |i| pose(mode, i))).collect())
    }

    fn data(n: usize) -> Value {
        json!({"driven_controls": ["angle"], "poses": poses(n, 0.0)})
    }

    #[test]
    fn a_value_off_by_more_than_the_tolerance_fails() {
        assert!(check_file("f", &data(20), &poses(20, 0.0)));
        assert!(check_file("f", &data(20), &poses(20, 0.0009)));
        assert!(!check_file("f", &data(20), &poses(20, 0.0011)));
        assert!(!check_file("f", &data(20), &poses(19, 0.0)), "a pose Daz did not record");
        assert!(!check_file("f", &data(19), &poses(19, 0.0)), "too few poses");
        assert!(!check_file("f", &data(20), &Value::Null));
    }

    #[test]
    fn a_driven_channel_is_measured_on_its_own_scale() {
        let (blender, daz) = (json!({"label": "p", "values": {"a": 1000.5}}), json!({"values": {"a": 1000.0}}));
        let driven = BTreeSet::from(["a"]);
        assert!((compare(&[&blender], &[&daz], &driven, 0).worst - 0.0005).abs() < 1e-12);
        let c = compare(&[&blender], &[&daz], &BTreeSet::new(), 0);
        assert_eq!((c.worst, c.failures, c.count), (0.5, 1, 1));
        assert_eq!(c.place, json!(["p", "a", 1000.5, 1000.0]));
    }

    #[test]
    fn poses_that_are_all_alike_do_not_pass_the_negative_control() {
        let same = |v: f64| Value::Array(vec![json!({"mode": "native", "label": "p", "values": {"jcm": v}}); 20]);
        assert!(!check_file("f", &json!({"driven_controls": [], "poses": same(0.5)}), &same(0.5)));
    }
}
