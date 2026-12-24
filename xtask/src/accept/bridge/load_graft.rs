// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check load-graft <run folder>` (plan item 8.1): compares a tests/daz/load_graft.dsa run with the
//! expected.json files that tests/blender/export_graft_to_daz.py wrote, one per Blender version. (was
//! tests/daz/check_load_graft.py)
//!
//! Per package (one per geograft and Blender version):
//!   - the morph is on the target and on the graft, labelled with the shape key's name, at the shape key's value;
//!   - Daz's welded mesh (the target's vertices, then the graft's unpaired ones: format/SPEC.md "Geografts") moves as
//!     Blender's did, within 0.001 cm; as a negative control, leaving out either side's movement is further off than
//!     that;
//!   - both morphs back at 0 give the shape from before loading.
//!
//! And once: no content directory of Daz is under work/. Writes check.json into the run.

use super::load_g9::{Moved, largest_difference, moved, wanted};
use super::{Checks, items, norm, num, read, run_folder, text, work};
use crate::live::{at, indented, py_eq, truthy, write_json};
use serde_json::{Value, json};
use std::collections::BTreeMap;

const TOL_CM: f64 = 1e-3;

/// How the welded mesh moved, from Daz's movements of the target (`host`) and the graft.
fn welded(measured: &Value, expected: &Value, host: bool, graft: bool) -> Moved {
    let mut out = if host { moved(&measured["host"]) } else { Moved::new() };
    if graft {
        let first = num(at(expected, "host_vertices")) as i64;
        let unpaired = items(at(expected, "graft_unpaired"));
        let place: BTreeMap<i64, i64> = unpaired.iter().zip(first..).map(|(v, k)| (num(v) as i64, k)).collect();
        for (vertex, d) in moved(&measured["graft"]) {
            if let Some(&k) = place.get(&vertex) {
                out.insert(k, d);
            }
        }
    }
    out
}

fn check_package(c: &mut Checks, rec: &Value, measured: &Value, tag: &str, expected: &Value) {
    if !c.check(format!("{tag}_found"), rec["found"] == json!([true, true])) {
        return;
    }
    let (key, value) = (at(expected, "key"), num(at(expected, "value")));
    c.check(format!("{tag}_slider"), *at(rec, "labels") == json!([key, key])
        && items(at(rec, "values")).iter().all(|v| (num(v) - value).abs() < 1e-6));
    let want = wanted(at(expected, "deltas"));
    let off = |got: &Moved| largest_difference(got, &want).unwrap_or(0.0);
    let got = welded(measured, expected, true, true);
    let err = off(&got);
    c.info(format!("{tag}_welded_error_cm"), err);
    c.info(format!("{tag}_moved"), json!([got.len(), want.len()]));
    c.check(format!("{tag}_welded"), err <= TOL_CM);
    // negative controls: each side's movement matters
    let (no_host, no_graft) =
        (off(&welded(measured, expected, false, true)), off(&welded(measured, expected, true, false)));
    c.info(format!("{tag}_without_side_cm"), json!({"target": no_host, "graft": no_graft}));
    c.check(format!("{tag}_negative_controls"), no_host > TOL_CM && no_graft > TOL_CM);
    c.check(format!("{tag}_back_to_start"), py_eq(at(rec, "backToStart"), &json!([0, 0])));
    c.info(format!("{tag}_follow"), json!({"graftFollow": rec["graftFollow"],
        "graftWhenTargetAtZero": rec["graftWhenTargetAtZero"], "valuesAfter": rec["valuesAfter"]}));
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (result, measured) = (read(run.join("result.json")), read(run.join("measured.json")));
    let mut c = Checks::default();
    c.check("daz_script_ok", truthy(at(&result, "ok")));
    c.info("errors", at(&result, "errors").clone());
    let packages = items(at(&result, "packages"));
    for (rec, meas) in packages.iter().zip(items(at(&measured, "packages"))) {
        let file = read(text(at(rec, "expected")));
        let graft = at(rec, "graft");
        let expected = items(at(&file, "packages")).iter().find(|p| p["graft"] == *graft)
            .unwrap_or_else(|| panic!("no {graft} in {}", text(&rec["expected"])));
        check_package(&mut c, rec, meas, &format!("{}_{}", text(at(&file, "tag")), text(graft)), expected);
    }
    let work = work();
    c.check("no_content_dir_under_work",
        !items(&at(&result, "info")["contentDirs"]).iter().any(|d| norm(text(d)).starts_with(&work)));
    c.check("packages_checked", packages.len() >= 4);
    let failed = c.failed();
    let ok = failed.is_empty();
    write_json(&run.join("check.json"), &json!({"ok": ok, "checks": c.checks, "info": c.info}));
    println!("{}", indented(&json!({"ok": ok, "failed": failed, "info": c.info})));
    u8::from(!ok)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_grafts_unpaired_vertices_follow_the_targets() {
        // a target of 10 vertices; the graft's 0 and 2 are paired, 1 and 3 become 10 and 11
        let expected = json!({"host_vertices": 10, "graft_unpaired": [1, 3], "key": "K", "value": 1.0,
            "deltas": {"4": [1.0, 0.0, 0.0], "11": [0.0, 2.0, 0.0]}});
        let measured = json!({"host": [[4, 1.0, 0.0, 0.0]], "graft": [[2, 9.0, 9.0, 9.0], [3, 0.0, 2.0, 0.0]]});
        let both = welded(&measured, &expected, true, true);
        assert_eq!(both.keys().copied().collect::<Vec<_>>(), [4, 11]);
        let rec = json!({"found": [true, true], "labels": ["K", "K"], "values": [1.0, 1.0], "backToStart": [0, 0]});
        let failed = |rec: &Value, measured: &Value| -> Vec<String> {
            let mut c = Checks::default();
            check_package(&mut c, rec, measured, "52_g", &expected);
            c.failed().iter().map(|s| s.to_string()).collect()
        };
        assert!(failed(&rec, &measured).is_empty());
        let mut other = measured.clone();
        other["graft"][1][2] = json!(2.002);
        assert_eq!(failed(&rec, &other), ["52_g_welded"]);
        other["graft"] = json!([]);
        assert_eq!(failed(&rec, &other), ["52_g_welded"]);
        let mut moved = rec.clone();
        moved["backToStart"] = json!([0, 1]);
        moved["values"] = json!([1.0, 0.9]);
        assert_eq!(failed(&moved, &measured), ["52_g_slider", "52_g_back_to_start"]);
        moved["found"] = json!([true, false]);
        assert_eq!(failed(&moved, &measured), ["52_g_found"]);
    }
}
