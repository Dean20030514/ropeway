// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check apply-g9 <back run>` (plan item 21.2 acceptance 2): shapes applied in Blender and sent back to Daz
//! (a shape preset and a pose preset) against what Blender showed. (was tests/daz/check_apply_g9.py)
//!
//! Reads a tests/daz/shape_g9.dsa run in mode "back" (job.json lists the files tests/blender/apply_shape_g9.py wrote
//! into an apply run; ds-<file>/<label>.json hold what Daz showed after Load from Blender's loader,
//! ds-<file>-direct/<label>.json after double clicks on the two presets). For every combination:
//!   - every shape slider's own value in Daz within TOL_OWN of Blender's;
//!   - every vertex within TOL_CM of Blender's, except those Blender's dual-quaternion skinning blends from bones of
//!     different scales (reported apart, as in 21.1: `shape-g9`), and every Daz bone's centre and end (from pkg-v<i>,
//!     the figure Daz sent at that shape) carried by its posed transform within TOL_CM;
//!   - the load: ok, one shape preset with every shape slider, one pose, no warning;
//!   - the double clicks: what the loader gave (DIRECT_CM, own values TOL_OWN), and so within the same of Blender.
//!
//! Writes apply-daz-check.json into the run.

use super::evaluated::{Skeleton, compare, listed, mark, skeleton};
use super::shape_g9::TOL_CM;
use super::{apart, file_stem, items, num, nums, read, run_folder, text};
use crate::live::{at, py_eq, truthy, write_json};
use serde_json::{Map, Value, json};
use std::collections::HashMap;
use std::path::Path;

/// The plan's 21.2 acceptance 2 (Daz keeps single precision).
const TOL_OWN: f64 = 1e-6;
const DIRECT_CM: f64 = 1e-4;

/// The worst difference of the sliders' own values, where, and the sliders Daz has no value for.
fn own_error(entry: &Value, daz: &Value) -> (f64, Value, Vec<String>) {
    let (mut worst, mut place, mut missing) = (0.0, Value::Null, Vec::new());
    for (id, v) in at(entry, "sliders").as_object().into_iter().flatten() {
        let theirs = &daz["own"][id];
        if theirs.is_null() {
            missing.push(id.clone());
        } else if (num(v) - num(theirs)).abs() > worst {
            (worst, place) = ((num(v) - num(theirs)).abs(), json!([id, v, theirs]));
        }
    }
    (worst, place, missing)
}

/// The largest differences of two Daz records: vertices (cm), bone transforms and centres, own values.
#[derive(Default)]
struct RecordError {
    vertex_cm: f64,
    bone: f64,
    own: f64,
    missing: Vec<String>,
}

impl RecordError {
    fn same(&self) -> bool {
        self.missing.is_empty() && self.vertex_cm <= DIRECT_CM && self.bone <= DIRECT_CM && self.own <= TOL_OWN
    }
}

fn record_error(a: &Value, b: &Value) -> RecordError {
    let mut out = RecordError::default();
    for (id, va) in at(a, "vertices").as_object().into_iter().flatten() {
        let vb = &at(b, "vertices")[id];
        if vb.is_null() || items(vb).len() != items(va).len() {
            out.missing.push(id.clone());
        } else {
            out.vertex_cm = out.vertex_cm.max(apart(&nums(va), &nums(vb)));
        }
    }
    for (key, ra) in at(a, "bones").as_object().into_iter().flatten() {
        let rb = &at(b, "bones")[key];
        if rb.is_null() {
            out.missing.push(key.clone());
        } else {
            out.bone = out.bone.max(apart(&nums(ra), &nums(rb)));
        }
    }
    for (id, v) in a["own"].as_object().into_iter().flatten() {
        let w = &b["own"][id];
        if v.is_null() || w.is_null() {
            out.missing.push(id.clone());
        } else {
            out.own = out.own.max((num(v) - num(w)).abs());
        }
    }
    out
}

/// The load of a combination: ok, no warning, one pose and one shape preset with every shape slider.
fn load_ok(load: &Value, shape_sliders: &Value) -> bool {
    truthy(load) && truthy(at(load, "ok")) && !truthy(at(load, "warningCount")) && items(&load["poses"]).len() == 1
        && matches!(items(&load["shapes"]), [one] if py_eq(&one["sliders"], shape_sliders))
}

/// A combination in Daz after one of the two ways of loading it, against Blender's; its row and whether it passed.
fn check_leg(what: &str, entry: &Value, daz: &Value, export_run: &Path, data: &Value, bones: &Skeleton) -> Value {
    let c = compare(entry, daz, export_run, data, bones);
    let (own, own_where, own_missing) = own_error(entry, daz);
    let vertex = c.vertex();
    let missing: Vec<String> = c.missing.iter().chain(&own_missing).take(10).cloned().collect();
    let passed = missing.is_empty() && vertex <= TOL_CM && c.bone_cm <= TOL_CM && own <= TOL_OWN;
    println!("{what} {} vertex={vertex:.6} mixed={:.6} ({}) bone={:.6} own={own:.2e}{}", mark(passed), c.mixed_cm,
        c.mixed, c.bone_cm, listed("missing", &missing[..missing.len().min(3)]));
    json!({"passed": passed, "vertex_cm": c.vertex_cm, "mixed_cm": c.mixed_cm, "mixed": c.mixed, "bone_cm": c.bone_cm,
        "bone_where": c.bone_where, "own": own, "own_where": own_where, "missing": missing})
}

/// One file of combinations: its report, and whether it passed.
fn check_file(run: &Path, base: &str, data: &Value, info: &Value) -> (Value, bool) {
    let export_run = Path::new(text(at(data, "run")));
    let mut skeletons: HashMap<&str, Skeleton> = HashMap::new();
    let (mut rows, mut problems): (Vec<Value>, Vec<String>) = (Vec::new(), Vec::new());
    for entry in items(at(data, "combos")) {
        let (label, package) = (text(at(entry, "label")), text(at(entry, "package")));
        let bones = &*skeletons.entry(package).or_insert_with(|| skeleton(&export_run.join(package)));
        // the last load of that label, as a later run of it replaces an earlier one
        let load = items(&info["loads"]).iter().rfind(|l| at(l, "label") == label).unwrap_or(&Value::Null);
        let loaded = load_ok(load, at(at(entry, "export"), "shape_sliders"));
        if !loaded {
            problems.push(format!("{label}: load {}",
                json!({"ok": load["ok"], "warnings": load["warnings"], "shapes": load["shapes"]})));
        }
        let mut row = json!({"label": label, "load_ok": loaded, "ms": load["ms"]});
        let mut records = Vec::new();
        for (leg, folder) in [("loader", format!("ds-{base}")), ("direct", format!("ds-{base}-direct"))] {
            let path = run.join(folder).join(format!("{label}.json"));
            if !path.is_file() {
                problems.push(format!("{leg} {label}: no Daz record"));
                continue;
            }
            let daz = read(path);
            row[leg] = check_leg(&format!("{base} {leg:6} {label:4}"), entry, &daz, export_run, data, bones);
            records.push(daz);
        }
        if let [loader, direct] = &records[..] {
            let d = record_error(loader, direct);
            row["direct_vs_loader"] =
                json!({"vertex_cm": d.vertex_cm, "bone": d.bone, "own": d.own, "missing": d.missing});
            row["same"] = json!(d.same());
            println!("{base} same   {label:4} {} vertex={:.2e} bone={:.2e} own={:.2e}", mark(d.same()), d.vertex_cm,
                d.bone, d.own);
        }
        rows.push(row);
    }
    let all = |passed: &dyn Fn(&Value) -> bool| !rows.is_empty() && rows.iter().all(passed);
    let checks = json!({
        "loads_ok": all(&|r| r["load_ok"] == true),
        "loader_as_blender": all(&|r| r["loader"]["passed"] == true),
        "double_click_as_blender": all(&|r| r["direct"]["passed"] == true),
        "double_click_as_loader": all(&|r| r["same"] == true),
        "five_shapes": rows.len() == 5,
    });
    println!("{base}: {checks}{}", listed("problems", &problems));
    let ok = checks.as_object().expect("the checks").values().all(truthy) && problems.is_empty();
    (json!({"checks": checks, "problems": problems, "rows": rows}), ok)
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (job, result) = (read(run.join("job.json")), read(run.join("result.json")));
    let (combos, info) = (items(at(&job, "combos")), at(&result, "info"));
    let (mut report, mut ok) = (Map::new(), !combos.is_empty() && !truthy(&info["missingSliders"]));
    for path in combos.iter().map(text) {
        let base = file_stem(path);
        let (file, good) = check_file(&run, base, &read(path), &info[base]);
        report.insert(base.into(), file);
        ok &= good;
    }
    write_json(&run.join("apply-daz-check.json"), &json!({"ok": ok, "files": report}));
    u8::from(!ok)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_load_is_one_shape_and_one_pose_without_a_warning() {
        let good = json!({"ok": true, "warningCount": 0, "poses": [1], "shapes": [{"sliders": 7}]});
        assert!(load_ok(&good, &json!(7)));
        assert!(!load_ok(&good, &json!(8)) && !load_ok(&Value::Null, &json!(7)));
        for (key, value) in [("ok", json!(false)), ("warningCount", json!(1)), ("poses", json!([])), ("shapes", json!([]))] {
            let mut bad = good.clone();
            bad[key] = value;
            assert!(!load_ok(&bad, &json!(7)), "{key}");
        }
    }

    #[test]
    fn two_records_differ_where_they_differ() {
        let a = json!({"vertices": {"A": [0.0, 1.0]}, "bones": {"A/hip": [1.0, 2.0]}, "own": {"s": 0.5}});
        assert!(record_error(&a, &a).same());
        for (pointer, off, still_same) in [("/vertices/A/1", 1.00005, true), ("/vertices/A/1", 1.0002, false),
            ("/bones/A~1hip/0", 1.0002, false), ("/own/s", 0.500002, false)] {
            let mut b = a.clone();
            *b.pointer_mut(pointer).unwrap() = json!(off);
            assert_eq!(record_error(&a, &b).same(), still_same, "{pointer}");
        }
        let gone = record_error(&a, &json!({"vertices": {"A": [0.0]}, "bones": {}, "own": {"s": null}}));
        assert_eq!(gone.missing, ["A", "A/hip", "s"]);
    }

    #[test]
    fn an_own_value_off_or_missing_shows() {
        let entry = json!({"sliders": {"a": 0.5, "b": 1.0}});
        let (worst, place, missing) = own_error(&entry, &json!({"own": {"a": 0.25}}));
        assert_eq!((worst, place, missing), (0.25, json!(["a", 0.5, 0.25]), vec!["b".to_string()]));
    }
}
