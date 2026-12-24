// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check shape-g9 <check run>` (plan item 21.1 acceptance 2): compares what Blender evaluates for shape
//! slider combinations with what Daz shows. (was tests/daz/check_shape_g9.py)
//!
//! Reads a tests/daz/shape_g9.dsa run in mode "check" (job.json lists the combination files
//! tests/blender/check_shape_g9.py wrote into an export run; ds-<file>/<label>.json hold Daz's records) and the export
//! run's pkg-shape. For every combination of every file:
//!   - every vertex of every object within TOL_CM of Daz's cached base-resolution geometry, except those Blender's
//!     dual-quaternion skinning blends from bones of different scales (listed by the combination; Daz blends scale
//!     otherwise, plan item 21.0): their largest difference is reported apart, and at rest (pose p0) they pass as well;
//!   - every Daz bone's rest centre and end (pkg-shape), carried by its posed transform, within TOL_CM of Daz's (a rest
//!     point p lands at M (p - o) in Daz: M the bone's world transform, o its current centre);
//!   - the root's corrective and expression morph controls within TOL_VALUE of Daz's values.
//!
//! TOL_CM is 0.02 cm, not the 0.001 cm first planned: the float32 error of Blender's local-space helper constraints
//! along Genesis 9's deep chains (0.0175 cm worst, about the same in every combination; the plan's answer 32).
//! Writes shape-daz-check.json into the run.

use super::evaluated::{compare, listed, mark, problems, skeleton};
use super::{file_stem, items, read, run_folder, text};
use crate::live::{at, write_json};
use serde_json::{Map, Value, json};
use std::path::Path;

pub const TOL_CM: f64 = 0.02;
const TOL_VALUE: f64 = 1e-3;
const COMBOS: usize = 25;

/// One file of combinations: its report, and whether it passed.
fn check_file(run: &Path, base: &str, data: &Value, info: &Value) -> (Value, bool) {
    let export_run = Path::new(text(at(data, "run")));
    let bones = skeleton(&export_run.join(text(at(data, "package"))));
    let mut problems = problems(data, info);
    let (mut rows, mut failed, mut worst) = (Vec::new(), Vec::new(), [0.0f64; 4]);
    for entry in items(at(data, "combos")) {
        let label = text(at(entry, "label"));
        let record = run.join(format!("ds-{base}")).join(format!("{label}.json"));
        if !record.is_file() {
            problems.push(format!("{label}: no Daz record"));
            continue;
        }
        let c = compare(entry, &read(record), export_run, data, &bones);
        let (vertex, rest) = (c.vertex(), label.ends_with("-p0"));
        let passed = c.missing.is_empty() && vertex <= TOL_CM && c.bone_cm <= TOL_CM && c.value <= TOL_VALUE
            && (!rest || c.mixed_cm <= TOL_CM);
        for (most, now) in worst.iter_mut().zip([vertex, c.mixed_cm, c.bone_cm, c.value]) {
            *most = most.max(now);
        }
        if !passed {
            failed.push(label.to_string());
        }
        println!("{base} {label:8} {} vertex={vertex:.6} mixed={:.6} ({}) bone={:.6} value={:.6}{}", mark(passed),
            c.mixed_cm, c.mixed, c.bone_cm, c.value, listed("missing", c.missing(3)));
        rows.push(json!({"label": label, "passed": passed, "vertex_cm": c.vertex_cm, "mixed_cm": c.mixed_cm,
            "mixed": c.mixed, "bone_cm": c.bone_cm, "bone_where": c.bone_where, "value": c.value,
            "value_where": c.value_where, "missing": c.missing(10)}));
    }
    let (all, count) = (failed.is_empty() && problems.is_empty(), rows.len() == COMBOS);
    let checks = json!({"all_pass": all, "combinations": count});
    let [vertex, mixed, bone, value] = worst;
    let worst = json!({"vertex_cm": vertex, "mixed_cm": mixed, "bone_cm": bone, "value": value});
    println!("{base}: {checks} worst={worst}{}{}", listed("failed", &failed), listed("problems", &problems));
    (json!({"checks": checks, "failed": failed, "problems": problems, "worst": worst, "rows": rows}), all && count)
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (job, result) = (read(run.join("job.json")), read(run.join("result.json")));
    let combos = items(at(&job, "combos"));
    let (mut report, mut ok) = (Map::new(), !combos.is_empty());
    for path in combos.iter().map(text) {
        let base = file_stem(path);
        let (file, good) = check_file(&run, base, &read(path), &at(&result, "info")[base]);
        report.insert(base.into(), file);
        ok &= good;
    }
    write_json(&run.join("shape-daz-check.json"), &json!({"ok": ok, "files": report}));
    u8::from(!ok)
}
