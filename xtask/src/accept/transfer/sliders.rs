// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What Blender evaluates for Genesis 9's sliders against what Daz Studio shows: three checks of a
//! tests/daz/sliders_g9.dsa run (job.json lists the combination files a Blender script wrote into an export run;
//! ds-<file>/<label>.json hold Daz's records). For every combination: every vertex of every object within TOL (cm) of
//! Daz's cached base-resolution geometry; every Daz bone's rest centre and end, carried by its posed transform, within
//! TOL of Daz's (a rest point p lands at M (p - o) in Daz: M the bone's world transform, o its current centre); the
//! root's corrective and expression morph values within TOL, its driven rotation channels within TOL of max(1, |value|)
//! degrees (as in plan item 6); negative controls (expect "fail") off by more than NEGATIVE. In mode "roundtrip" each
//! combination was loaded in Daz from its own package by Load from Blender's loader: every slider's own value in Daz
//! equals Blender's within TOL_OWN too, and every load reports neither a failure nor a warning.
//!
//! `accept daz-check sliders-g9 <run>` (plan items 9.1, 9.2; was tests/daz/check_sliders_g9.py), files of
//! tests/blender/check_sliders_g9.py or roundtrip_sliders_g9.py. "plain" and "export" (the regression at the export
//! values) are compared with truth-export.json. Plan item 17.3: "limits-on" (bones past Daz's limits, the limits on in
//! Blender and Daz) and "limits-off" (off in both) pass; Blender without its limits fails against Daz's "limits-on".
//! Plan item 17.2: the same presets loaded as a double click loads them (ds-<file>-direct/), nothing corrected: every
//! combination passes as above except the negative controls ("expect_direct"), which include a preset of the values
//! Blender shows (the exporter before plan item 17.2); Load from Blender's loader still corrects that one. Writes
//! sliders-check.json into the run.
//!
//! `accept daz-check arkit-g9 <run>` (plan item 9.3a; was tests/daz/check_arkit_g9.py), files of
//! tests/blender/check_arkit_g9.py: Blender's ARKit name combinations. Besides:
//!   - sign: in each sign record Genesis 9's own formulas show the name's direction (hidden left/right jaw and mouth
//!     morphs, the eye bones' rotations, the hidden lid controls); the same evidence fails on the records of the
//!     opposite direction and of the other side (negative controls: a table with a sign or a side swapped would put the
//!     name on those);
//!   - native and Rigify: at least 20 combinations each, half with sliders set by the user, half with bones posed by
//!     hand; jawLeft with jawRight (mouthLeft with mouthRight) in one; sums that clamp;
//!   - zero: every name at 0 matches Daz (regression);
//!   - negative controls fail: the names left out and the names mirrored (check), the package without the layer
//!     (roundtrip).
//!
//! Writes arkit-check.json into the run.
//!
//! `accept daz-check arkit-bake-g9 <run>` (plan item 9.3d; was tests/daz/check_arkit_bake_g9.py), files of
//! tests/blender/check_arkit_bake_g9.py: the baked ARKit shape keys. Each record is Genesis 9 at rest with the sliders'
//! own values the name gives (arkit.own_values), and each entry's vertices are the bake's copies with that key at 1 (the
//! others 0; "bake-neutral": the Basis). Besides: all 52 names and the Basis are there, in each file; negative controls
//! fail (the eyeBlinkLeft key against eyeBlinkRight's record, the Basis against jawOpen's); the Blender side's own checks
//! in the file passed. Writes arkit-bake-check.json into the run.

use super::evaluated::{Compared, Skeleton, all_hold, compare, failed, listed, mark, measured, problems, size, skeletons};
use super::{file_stem, items, num, read, run_folder, text};
use crate::live::{at, truthy, write_json};
use dbb_format::arkit;
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashMap};
use std::path::{Path, PathBuf};

pub const TOL: f64 = 1e-3;
/// What a negative control is off by at least.
pub const NEGATIVE: f64 = 10.0 * TOL;
/// A slider's own value (Daz keeps single precision).
pub const TOL_OWN: f64 = 1e-6;

/// One file of combinations: read, with the bones of its packages.
struct File {
    base: String,
    data: Value,
    export_run: PathBuf,
    roundtrip: bool,
    skeletons: HashMap<String, Skeleton>,
}

impl File {
    fn open(path: &str) -> File {
        let data = read(path);
        File { base: file_stem(path).into(), export_run: text(at(&data, "run")).into(), roundtrip: data["kind"] == "roundtrip",
            skeletons: skeletons(&data), data }
    }

    fn combos(&self) -> &[Value] {
        items(at(&self.data, "combos"))
    }

    /// An entry against a record of Daz's.
    fn compare(&self, entry: &Value, daz: &Value) -> Compared {
        compare(entry, daz, &self.export_run, &self.data, &self.skeletons[text(at(entry, "package"))])
    }

    /// Prints a file's checks and what failed; its report: `more` after them.
    fn report(&self, checks: Map<String, Value>, worst: Value, more: Value, rows: &[Value], problems: &[String],
              said: &str) -> (Value, bool) {
        let (checks, failed) = (Value::from(checks), failed(rows));
        println!("{}: {checks} worst={worst}{said}{}{}", self.base, listed("failed", &failed), listed("problems", problems));
        let good = all_hold(&checks);
        let mut report = json!({"checks": checks, "failed": failed, "problems": problems, "worst_cm": worst, "rows": rows});
        for (key, value) in more.as_object().into_iter().flatten() {
            report[key] = value.clone();
        }
        (report, good)
    }
}

/// Checks each file of the run's job with `check` (given what the Daz script noted of the file: `result.info`), writes
/// the reports as `out` into the run; the exit code.
fn main_of(args: Vec<String>, out: &str, check: fn(&Path, &File, &Value) -> (Value, bool)) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (job, result) = (read(run.join("job.json")), read(run.join("result.json")));
    let combos = items(at(&job, "combos"));
    let (mut files, mut ok) = (Map::new(), !combos.is_empty());
    for path in combos.iter().map(text) {
        let file = File::open(path);
        let (report, good) = check(&run, &file, &at(&result, "info")[&file.base]);
        files.insert(file.base, report);
        ok &= good;
    }
    write_json(&run.join(out), &json!({"ok": ok, "files": files}));
    u8::from(!ok)
}

/// The rows a check of the file has under these names.
fn count(rows: &[Value], of: impl Fn(&Value) -> bool) -> usize {
    rows.iter().filter(|r| of(r)).count()
}

fn passed(row: &Value) -> bool {
    truthy(&row["passed"])
}

/// The rows of the negative controls: `n` of them, each off by enough.
fn negatives_fail(rows: &[Value], n: usize) -> bool {
    count(rows, |r| r["expect"] == "fail") == n && rows.iter().all(|r| r["expect"] != "fail" || passed(r))
}

/// At least 20 rows of a kind, half of them (10) with `key` set.
fn twenty_half(rows: &[&Value], key: &str) -> bool {
    rows.len() >= 20 && rows.iter().filter(|r| truthy(&r[key])).count() >= 10
}

// ---------------------------------------------------------------- sliders-g9

pub fn sliders(args: Vec<String>) -> u8 {
    main_of(args, "sliders-check.json", check_sliders)
}

/// The worst passing distance by kind of combination, and where.
type Worst = Map<String, Value>;

fn worse(worst: &mut Worst, mode: &str, geo: f64, label: &str) {
    if geo > worst.get(mode).map_or(0.0, |w| num(&w[0])) {
        worst.insert(mode.into(), json!([geo, label]));
    }
}

/// Rows comparing Daz's records in `folder` with Blender, each expecting what the entry has under `key`.
fn sliders_leg(run: &Path, file: &File, (folder, key, prefix): (&str, &str, &str), truth: &Value,
               problems: &mut Vec<String>) -> (Vec<Value>, Worst) {
    let mut worst: Worst =
        ["native", "rigify", "regression", "limits"].map(|mode| (mode.to_string(), json!([0.0, null]))).into_iter().collect();
    let mut rows = Vec::new();
    for entry in file.combos() {
        let (label, record) = (text(at(entry, "label")), text(at(entry, "daz")));
        let path = run.join(folder).join(format!("{record}.json"));
        let c = if record == "truth" {
            file.compare(entry, truth)
        } else if path.is_file() {
            file.compare(entry, &read(path))
        } else {
            problems.push(format!("{prefix}{label}: no Daz record {record}"));
            continue;
        };
        let expect = text(entry.get(key).unwrap_or(at(entry, "expect")));
        let passed = if expect == "pass" {
            worse(&mut worst, text(at(entry, "mode")), c.geo(), label);
            c.within(TOL, TOL_OWN)
        } else {
            c.missing.is_empty() && c.geo() > NEGATIVE
        };
        println!("{} {prefix}{label:32} {} {}", file.base, mark(passed), measured(&c, expect, file.roundtrip));
        let set = at(entry, "sliders").as_object().map_or(0, |s| s.values().filter(|v| truthy(v)).count());
        rows.push(json!({"label": label, "expect": expect, "passed": passed, "vertex_cm": c.vertex_cm, "bone_cm": c.bone_cm,
            "bone_where": c.bone_where, "value": c.value, "value_where": c.value_where, "own": c.own,
            "own_where": c.own_where, "missing": c.missing(10), "posed_bones": size(&entry["posed"]), "sliders_set": set}));
    }
    (rows, worst)
}

fn check_sliders(run: &Path, file: &File, info: &Value) -> (Value, bool) {
    let truth = if file.roundtrip { Value::Null } else { read(file.export_run.join("truth-export.json")) };
    let mut problems = problems(&file.data, info);
    let folder = format!("ds-{}", file.base);
    let (rows, worst) = sliders_leg(run, file, (&folder, "expect", ""), &truth, &mut problems);
    // plan item 17.2: the presets loaded as a double click loads them, nothing corrected
    let (direct, direct_worst) = if file.roundtrip {
        sliders_leg(run, file, (&format!("{folder}-direct"), "expect_direct", "direct:"), &truth, &mut problems)
    } else {
        Default::default()
    };
    let mut checks = Map::new();
    let mut check = |name: &str, ok: bool| _ = checks.insert(name.into(), json!(ok));
    check("all_pass", failed(&rows).is_empty() && problems.is_empty());
    for of in ["native", "rigify"] {
        let of_kind: Vec<&Value> =
            rows.iter().filter(|r| text(&r["label"]).starts_with(of) && r["expect"] == "pass").collect();
        check(&format!("{of}_20_half_posed"), twenty_half(&of_kind, "posed_bones"));
    }
    check("negatives_fail", negatives_fail(&rows, if file.roundtrip { 2 } else { 4 }));
    let direct_failed = failed(&direct);
    if file.roundtrip {
        check("direct_all_pass", direct.len() == rows.len() && direct_failed.is_empty());
        check("direct_negatives_fail", count(&direct, |r| r["expect"] == "fail") == 3);
        check("shown_values_corrected_by_loader",
            rows.iter().any(|r| r["label"] == "native-shown-values" && r["expect"] == "pass" && passed(r)));
    } else {
        check("regression", rows.iter().all(|r| !["plain", "export"].contains(&text(&r["label"])) || passed(r)));
        // plan item 17.3
        let mut limits: Vec<&str> = rows.iter().filter(|r| r["expect"] == "pass" && passed(r)).map(|r| text(&r["label"]))
            .filter(|label| label.starts_with("limits")).collect();
        limits.sort_unstable();
        check("limits_on_and_off", limits == ["limits-off", "limits-on"]);
    }
    let more = if file.roundtrip {
        json!({"direct_failed": direct_failed, "direct_worst_cm": direct_worst, "direct_rows": direct})
    } else {
        Value::Null
    };
    file.report(checks, worst.into(), more, &rows, &problems, "")
}

// ---------------------------------------------------------------- arkit-g9

/// "+" and "-": beyond this (morph and control values, degrees).
const SIGN_MIN: f64 = 0.01;
/// "0": within this; "off": not above this.
const ZERO_MAX: f64 = 1e-3;
const SIGNED: usize = 13;

pub fn arkit_names(args: Vec<String>) -> u8 {
    main_of(args, "arkit-check.json", check_arkit)
}

/// What is wrong in one record against a sign combination's evidence, and what is not in it, each value measured from
/// the neutral record (Genesis 9's eye bones rest 3 degrees off about Y): [id, change, wanted].
fn evidence_problems(evidence: &Value, record: Option<&Value>, neutral: &Value) -> (Vec<Value>, Vec<String>) {
    let Some(values) = record else {
        return (Vec::new(), vec!["no record".into()]);
    };
    let (mut wrong, mut missing) = (Vec::new(), Vec::new());
    for ev in items(evidence) {
        let ids = items(at(ev, "ids"));
        let Some(id) = ids.iter().map(text).find(|id| !values[id].is_null() && !neutral[id].is_null()) else {
            missing.push(text(&ids[0]).to_string());
            continue;
        };
        let (v, want) = (num(&values[id]) - num(&neutral[id]), text(at(ev, "want")));
        let holds = match want {
            "+" => v > SIGN_MIN,
            "-" => v < -SIGN_MIN,
            "off" => v <= ZERO_MAX,
            _ => v.abs() <= ZERO_MAX,
        };
        if !holds {
            wrong.push(json!([id, v, want]));
        }
    }
    (wrong, missing)
}

/// The directions: each sign entry's evidence holds on its own record and fails on the opposite and mirrored ones.
fn signs(file: &File, records: &HashMap<String, Value>) -> Vec<Value> {
    let neutral = records.get("sign-neutral").unwrap_or(&Value::Null);
    let mut out = Vec::new();
    for entry in file.combos().iter().filter(|e| e.get("evidence").is_some()) {
        let label = text(at(entry, "label"));
        let evidence = &entry["evidence"];
        let (wrong, missing) = evidence_problems(evidence, records.get(label), neutral);
        let (mut against, mut fails) = (Map::new(), Map::new());
        for other in items(at(entry, "against")).iter().map(text) {
            let (w, m) = evidence_problems(evidence, records.get(other), neutral);
            let off = !w.is_empty() && m.is_empty();
            against.insert(other.into(), json!({"fails": off, "wrong": w[..w.len().min(3)], "missing": m}));
            fails.insert(other.into(), json!(off));
        }
        let holds = wrong.is_empty() && missing.is_empty();
        let first = if wrong.is_empty() { String::new() } else { format!(" wrong={}", json!(wrong[..wrong.len().min(3)])) };
        println!("{} {label:34} sign {} against={}{first}{}", file.base, mark(holds), Value::from(fails),
            listed("missing", &missing));
        out.push(json!({"label": label, "holds": holds, "wrong": wrong, "missing": missing, "against": against}));
    }
    out
}

fn check_arkit(run: &Path, file: &File, info: &Value) -> (Value, bool) {
    let mut problems = problems(&file.data, info);
    let (mut records, mut rows, mut worst) = (HashMap::new(), Vec::new(), Worst::new());
    for entry in file.combos() {
        let (label, record) = (text(at(entry, "label")), text(at(entry, "daz")));
        let path = run.join(format!("ds-{}", file.base)).join(format!("{record}.json"));
        if !path.is_file() {
            problems.push(format!("{label}: no Daz record {record}"));
            continue;
        }
        let daz = read(path);
        let (c, expect, mode) = (file.compare(entry, &daz), text(at(entry, "expect")), text(at(entry, "mode")));
        records.insert(record.to_string(), at(&daz, "values").clone()); // for the direction evidence
        let passed = if expect == "pass" {
            worse(&mut worst, mode, c.geo(), label);
            c.within(TOL, TOL_OWN)
        } else {
            c.missing.is_empty() && c.geo() > NEGATIVE
        };
        println!("{} {label:34} {} {}", file.base, mark(passed), measured(&c, expect, file.roundtrip));
        rows.push(json!({"label": label, "mode": mode, "expect": expect, "passed": passed, "vertex_cm": c.vertex_cm,
            "bone_cm": c.bone_cm, "bone_where": c.bone_where, "value": c.value, "value_where": c.value_where, "own": c.own,
            "own_where": c.own_where, "missing": c.missing(10), "posed_bones": size(&entry["posed"]),
            "user_set": truthy(&entry["user_set"]), "names": size(&entry["arkit"]), "clamped": items(&entry["clamped"])}));
    }
    let signs = signs(file, &records);
    let passing: Vec<&Value> = rows.iter().filter(|r| r["expect"] == "pass").collect();
    let mut checks = Map::new();
    let mut check = |name: &str, ok: bool| _ = checks.insert(name.into(), json!(ok));
    check("all_pass", failed(&rows).is_empty() && problems.is_empty());
    if file.roundtrip {
        let with = |key: &str| passing.iter().filter(|r| truthy(&r[key])).count();
        check("roundtrip_12_half_posed_half_sliders",
            passing.len() >= 12 && with("posed_bones") >= 6 && with("user_set") >= 6);
        check("negatives_fail", negatives_fail(&rows, 1));
    } else {
        for mode in ["native", "rigify"] {
            let of_mode: Vec<&Value> = passing.iter().copied().filter(|r| r["mode"] == mode).collect();
            check(&format!("{mode}_20_half_posed_half_sliders"),
                twenty_half(&of_mode, "posed_bones") && twenty_half(&of_mode, "user_set"));
        }
        let sides = ["jawLeft", "jawRight", "mouthLeft", "mouthRight"];
        let both: BTreeSet<&str> = file.combos().iter()
            .filter(|e| e["expect"] == "pass" && sides.iter().all(|s| e["arkit"].get(s).is_some()))
            .map(|e| text(&e["label"])).collect();
        check("jaw_and_mouth_both_sides",
            !both.is_empty() && rows.iter().all(|r| !both.contains(text(&r["label"])) || self::passed(r)));
        check("sums_clamp", passing.iter().map(|r| items(&r["clamped"]).len()).sum::<usize>() >= 4);
        let zero: Vec<&Value> = rows.iter().filter(|r| r["mode"] == "zero").collect();
        check("zero_regression", zero.len() >= 6 && zero.into_iter().all(self::passed));
        check("signs", count(&signs, |s| s["label"] != "sign-jawRecess") == SIGNED
            && signs.iter().all(|s| truthy(&s["holds"])));
        check("signs_fail_when_swapped", signs.iter().all(|s| {
            let against = s["against"].as_object().expect("a record");
            !against.is_empty() && against.values().all(|a| truthy(&a["fails"]))
        }));
        check("negatives_fail", negatives_fail(&rows, 2));
    }
    file.report(checks, worst.into(), json!({"signs": signs}), &rows, &problems, "")
}

// ---------------------------------------------------------------- arkit-bake-g9

pub fn arkit_bake(args: Vec<String>) -> u8 {
    main_of(args, "arkit-bake-check.json", check_bake)
}

fn check_bake(run: &Path, file: &File, info: &Value) -> (Value, bool) {
    let mut problems = problems(&file.data, info);
    let (mut rows, mut worst) = (Vec::new(), (0.0, Value::Null));
    for entry in file.combos() {
        let (label, record) = (text(at(entry, "label")), text(at(entry, "daz")));
        let path = run.join(format!("ds-{}", file.base)).join(format!("{record}.json"));
        if !path.is_file() {
            problems.push(format!("{label}: no Daz record {record}"));
            continue;
        }
        let (c, expect) = (file.compare(entry, &read(path)), text(at(entry, "expect")));
        let passed = if expect == "pass" {
            if c.geo() > worst.0 {
                worst = (c.geo(), json!(label));
            }
            c.within(TOL, f64::INFINITY)
        } else {
            c.missing.is_empty() && c.vertex() > NEGATIVE
        };
        println!("{} {label:30} {} {}", file.base, mark(passed), measured(&c, expect, false));
        rows.push(json!({"label": label, "daz": record, "expect": expect, "passed": passed, "vertex_cm": c.vertex_cm,
            "bone_cm": c.bone_cm, "bone_where": c.bone_where, "value": c.value, "value_where": c.value_where,
            "missing": c.missing(10)}));
    }
    let passing: BTreeSet<String> =
        rows.iter().filter(|r| r["expect"] == "pass").map(|r| text(&r["label"]).to_string()).collect();
    let mut wanted: BTreeSet<String> = arkit::NAMES.iter().map(|n| format!("bake-{n}")).collect();
    wanted.insert("bake-neutral".into());
    let checks = Map::from_iter([
        ("all_pass".to_string(), json!(failed(&rows).is_empty() && problems.is_empty())),
        ("basis_and_52_names".to_string(), json!(passing == wanted)),
        ("negatives_fail".to_string(), json!(negatives_fail(&rows, 2))),
        ("blender_checks".to_string(), json!(all_hold(&file.data["checks"]))),
    ]);
    let sums = &at(&file.data, "info")["sums_max_cm"];
    file.report(checks, json!([worst.0, worst.1]), json!({"sums_max_cm": sums}), &rows, &problems,
        &format!(" sums_max_cm={sums}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn evidence_holds_only_on_its_own_direction() {
        let evidence = json!([{"ids": ["gone", "jaw_l"], "want": "+"}, {"ids": ["eye"], "want": "-"},
            {"ids": ["lid"], "want": "0"}, {"ids": ["jaw_r"], "want": "off"}]);
        let neutral = json!({"jaw_l": 0.0, "eye": 3.0, "lid": 0.5, "jaw_r": 0.0});
        // the eye turns from its 3 degrees at rest to 1: down by 2; a hidden morph may be below 0 for "off"
        let own = json!({"jaw_l": 0.8, "eye": 1.0, "lid": 0.5005, "jaw_r": -0.8});
        assert_eq!(evidence_problems(&evidence, Some(&own), &neutral), (vec![], vec![]));
        let swapped = json!({"jaw_l": -0.8, "eye": 5.0, "lid": 0.5, "jaw_r": 0.8});
        let (wrong, missing) = evidence_problems(&evidence, Some(&swapped), &neutral);
        assert_eq!((wrong.len(), missing.len()), (3, 0));
        assert_eq!(wrong[0], json!(["jaw_l", -0.8, "+"]));
        assert_eq!(evidence_problems(&evidence, None, &neutral).1, ["no record"]);
        assert_eq!(evidence_problems(&evidence, Some(&json!({})), &neutral).1, ["gone", "eye", "lid", "jaw_r"]);
    }

    #[test]
    fn half_of_twenty_rows_are_posed() {
        let rows: Vec<Value> = (0..20).map(|i| json!({"posed_bones": if i < 10 { 3 } else { 0 }})).collect();
        let all: Vec<&Value> = rows.iter().collect();
        assert!(twenty_half(&all, "posed_bones") && !twenty_half(&all[1..], "posed_bones"));
        assert!(!twenty_half(&all, "user_set"));
    }

    #[test]
    fn negatives_are_counted_and_must_be_off() {
        let row = |expect: &str, passed: bool| json!({"expect": expect, "passed": passed});
        assert!(negatives_fail(&[row("pass", false), row("fail", true)], 1));
        assert!(!negatives_fail(&[row("fail", true)], 2) && !negatives_fail(&[row("fail", true), row("fail", false)], 2));
    }
}
