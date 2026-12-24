// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check load-g9 <run folder>` (plan item 4): compares a tests/daz/load_g9.dsa run with the expected.json
//! files that tests/blender/export_g9_to_daz.py wrote, one per Blender version. (was tests/daz/check_load_g9.py)
//!
//! Per package:
//!   - the morph at 1 moves every vertex as the Blender shape key did, within 0.01 mm (0.001 cm);
//!   - slider label and group are the shape key's name and the exporter's group; limits 0..1; value carried over;
//!   - loading the same package again (the menu script, without its dialog) replaces the morph in place: one modifier,
//!     same deltas;
//!   - after the pose, every Genesis 9 bone's rotation is within 0.1 degrees of Blender's and its head within 0.01 cm;
//!     every channel shows what Blender showed (the manifest's `shown`, else the preset's value; plan item 17.2);
//!   - the only warning is the "not a Daz content directory" one.
//!
//! And once: the loader refuses a morph for another vertex count and one for a figure that is not in the scene, loading
//! nothing; a daz_to_blender package is refused; no content directory of Daz is under work/; nothing was written into
//! the user's libraries (the folders the exporter would use there do not exist).
//!
//! The comparisons of the morph and the pose are shared with `link-g9`.

use super::{Checks, apart, items, norm, num, nums, read, run_folder, text, work};
use crate::live::{at, py_eq, py_str, truthy};
use dbb_format::num::{atan2, degrees, sum_f};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

const TOL_DELTA_CM: f64 = 1e-3;
const TOL_DEG: f64 = 0.1;
const TOL_HEAD_CM: f64 = 1e-2;
/// Where the exporter would write in a content directory.
const OUR_FOLDERS: [&str; 2] =
    ["data/Daz 3D/Genesis 9/Base/Morphs/DazBlenderBridge", "People/Genesis 9/Poses/DazBlenderBridge"];

/// Checks that nothing was written into the user's two default libraries.
pub fn libraries_untouched(c: &mut Checks) {
    let home = PathBuf::from(std::env::var_os("USERPROFILE").unwrap_or_default());
    let libraries = [PathBuf::from("C:/Users/Public/Documents/My DAZ 3D Library"),
        home.join("Documents").join("DAZ 3D").join("Studio").join("My Library")];
    let written: Vec<String> = libraries
        .iter()
        .flat_map(|library| OUR_FOLDERS.map(|folder| library.join(folder)))
        .filter(|folder| folder.exists())
        .map(|folder| super::slashes(&folder))
        .collect();
    if !c.check("libraries_untouched", written.is_empty()) {
        c.info("written_into_libraries", written);
    }
}

/// Angle of the rotation between the 3x3 parts of two 4x4 matrices.
///
/// atan2 of the antisymmetric part and the trace: acos of the trace alone turns float32 rounding in Daz's matrices
/// (1e-7) into errors of several hundredths of a degree near 0.
fn rotation_error_deg(a: &Value, b: &Value) -> f64 {
    let rows = |m: &Value| -> Vec<Vec<f64>> { items(m).iter().map(nums).collect() };
    let (a, b) = (rows(a), rows(b));
    let r = |i: usize, j: usize| sum_f((0..3).map(|k| a[i][k] * b[j][k])); // A * B^T
    let s = ((r(2, 1) - r(1, 2)).powi(2) + (r(0, 2) - r(2, 0)).powi(2) + (r(1, 0) - r(0, 1)).powi(2)).sqrt() / 2.0;
    let c = (r(0, 0) + r(1, 1) + r(2, 2) - 1.0) / 2.0;
    degrees(atan2(s, c))
}

/// How far each vertex moved.
pub type Moved = BTreeMap<i64, Vec<f64>>;

/// Daz's `[[vertex, dx, dy, dz], ...]`.
pub fn moved(list: &Value) -> Moved {
    items(list).iter().map(|d| (num(&d[0]) as i64, items(d)[1..].iter().map(num).collect())).collect()
}

/// expected.json's `{"<vertex>": [dx, dy, dz]}`.
pub fn wanted(deltas: &Value) -> Moved {
    let deltas = deltas.as_object().expect("the expected deltas");
    deltas.iter().map(|(vertex, d)| (vertex.parse().expect("a vertex number"), nums(d))).collect()
}

/// The largest coordinate difference over every vertex either side moved; None when neither moved one.
pub fn largest_difference(a: &Moved, b: &Moved) -> Option<f64> {
    let vertices: BTreeSet<&i64> = a.keys().chain(b.keys()).collect();
    let still = [0.0; 3];
    let of = |m: &'_ Moved, v: &i64| m.get(v).cloned().unwrap_or(still.to_vec());
    vertices.into_iter().map(|v| apart(&of(a, v), &of(b, v))).reduce(f64::max)
}

/// The item of `list` called `name`.
fn named<'a>(list: &'a Value, name: &Value) -> Option<&'a Value> {
    items(list).iter().find(|m| py_eq(at(m, "name"), name))
}

/// What Daz lists for the morph after it was loaded again: one modifier with every delta.
pub fn one_modifier(rec: &Value, key: &Value, vertices: usize) -> bool {
    named(&rec["afterMenu"], at(key, "name"))
        .is_some_and(|after| py_eq(&after["modifiers"], &json!(1)) && py_eq(&after["deltas"], &json!(vertices)))
}

/// The morph Daz loaded against the shape key Blender sent (`key`: expected.json's `morph`): found, its deltas, its
/// slider. How many vertices the shape key moves; None when the morph is not there.
pub fn morph_checks(c: &mut Checks, p: &str, rec: &Value, meas: &Value, key: &Value) -> Option<usize> {
    let found = named(&rec["morphs"], at(key, "name")).filter(|m| truthy(at(m, "found")));
    c.check(format!("{p}morph_loaded"), found.is_some());
    let morph = found?;
    let (got, want) = (moved(&meas["deltas"][text(at(key, "name"))]), wanted(at(key, "deltas")));
    let worst = largest_difference(&got, &want).expect("the morph moves nothing on either side");
    c.info(format!("{p}delta_error_cm"), worst);
    c.info(format!("{p}moved_vertices"), json!([got.len(), want.len()]));
    c.check(format!("{p}morph_deltas"), worst <= TOL_DELTA_CM && py_eq(at(morph, "vertexCount"), at(key, "vertex_count")));
    let slider: serde_json::Map<String, Value> =
        ["label", "group", "min", "max", "value"].iter().map(|k| (k.to_string(), at(morph, k).clone())).collect();
    c.info(format!("{p}slider"), slider);
    c.check(format!("{p}slider"), py_eq(at(morph, "label"), at(key, "label")) && py_eq(at(morph, "group"), at(key, "group"))
        && num(at(morph, "min")) == 0.0 && num(at(morph, "max")) == 1.0
        && (num(at(morph, "value")) - num(at(key, "value"))).abs() < 1e-6);
    Some(want.len())
}

/// Every bone of Blender's pose (`bones`: expected.json's) against Daz's posed one, and the preset's channels.
pub fn pose_checks(c: &mut Checks, p: &str, rec: &Value, meas: &Value, bones: &Value) {
    let (mut rotation, mut head, mut worst_bone) = (0.0, 0.0f64, Value::Null);
    let posed = &meas["posed"];
    let bones = bones.as_object().expect("the expected pose's bones");
    for (name, b) in bones {
        let Some(d) = posed.get(name) else {
            c.check(format!("{p}bone_{name}_present"), false);
            continue;
        };
        let e = rotation_error_deg(at(d, "W"), at(b, "W"));
        if e > rotation {
            (rotation, worst_bone) = (e, json!(name));
        }
        head = head.max(apart(&nums(at(d, "head")), &nums(at(b, "head"))));
    }
    c.info(format!("{p}pose"), json!({"bones": bones.len(), "rotation_error_deg": rotation, "worst_bone": worst_bone,
        "head_error_cm": head}));
    c.check(format!("{p}pose_rotations"), truthy(posed) && rotation <= TOL_DEG);
    c.check(format!("{p}pose_heads"), truthy(posed) && head <= TOL_HEAD_CM);
    let channels = rec.get("channels").cloned().unwrap_or(json!({}));
    c.check(format!("{p}channels_reached"), py_eq(&channels["missing"], &json!(0)) && !truthy(&channels["off"]));
    c.info(format!("{p}channels"), channels);
}

/// The one warning a load gives here: the package's folder is no content directory of Daz.
pub fn only_the_content_directory_warning(warnings: &Value) -> bool {
    matches!(items(warnings), [one] if text(one).contains("is not a Daz content directory"))
}

fn check_package(c: &mut Checks, rec: &Value, meas: &Value, expected: &Value) {
    let p = format!("{}_", text(at(expected, "tag")));
    let key = at(expected, "morph");
    let Some(vertices) = morph_checks(c, &p, rec, meas, key) else { return };
    let module = &rec["module"];
    c.check(format!("{p}module_report"), module["ok"] == true && items(&module["morphs"]).len() == 1
        && module["morphs"][0]["updated"] == false && module["morphs"][0]["mapped"] == false);
    c.check(format!("{p}reloaded_in_place"), rec["menuExecute"] == "true" && one_modifier(rec, key, vertices));
    // DzScript.result() gave null in Daz Studio 6.26: recorded, not checked (callers that need the report use the module)
    c.info(format!("{p}menu_result"), rec["menuResult"].clone());
    pose_checks(c, &p, rec, meas, at(at(expected, "pose"), "bones"));
    c.info(format!("{p}warnings"), json!(items(&module["warnings"])));
    c.check(format!("{p}warnings"), only_the_content_directory_warning(&module["warnings"]));
    // one loader per figure since plan item 8.1 (dbb_import.js loadMorph: <morph>-<figure node name>.duf)
    let package = Path::new(text(at(rec, "manifest"))).parent().expect("the package's folder");
    let loader = package.join("loaders").join(format!("{}-Genesis9.duf", text(at(key, "name"))));
    c.check(format!("{p}loader_in_package"), loader.is_file());
}

/// How far each bone's rest transform is from the identity, the furthest first.
fn rest_deviations(rest: &Value) -> Vec<(f64, String)> {
    let deviation = |w: &Value| {
        let rows = items(w).iter().enumerate();
        rows.flat_map(|(i, row)| nums(row).into_iter().enumerate().map(move |(j, x)| (x - f64::from(u8::from(i == j))).abs()))
            .fold(0.0, f64::max)
    };
    let mut found: Vec<(f64, String)> =
        rest.as_object().into_iter().flatten().map(|(name, b)| (deviation(at(b, "W")), name.clone())).collect();
    found.sort_by(|a, b| b.partial_cmp(a).expect("a number"));
    found
}

pub fn main(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (result, measured) = (read(run.join("result.json")), read(run.join("measured.json")));
    let mut c = Checks::default();
    c.check("daz_steps", truthy(at(&result, "ok")));
    if truthy(at(&result, "errors")) {
        c.info("errors", result["errors"].clone());
    }
    // at rest every bone's transform is the identity, except the eyes (Genesis 9 turns them 3 degrees by ERC)
    let rest = rest_deviations(at(&measured, "rest"));
    c.info("rest_largest_deviations", json!(rest.iter().take(3).collect::<Vec<_>>()));
    c.check("rest_is_identity", !rest.is_empty()
        && rest.iter().all(|(d, name)| *d < 1e-5 || name == "l_eye" || name == "r_eye"));
    let info = at(&result, "info");
    c.info("source_morphs", info["sourceMorphs"].clone());
    let (packages, measurements) = (items(at(&result, "packages")), items(at(&measured, "packages")));
    for (rec, meas) in packages.iter().zip(measurements) {
        let manifest = Path::new(text(at(rec, "manifest")));
        let folder = manifest.parent().and_then(Path::parent).expect("the package's parent folder");
        check_package(&mut c, rec, meas, &read(folder.join("expected.json")));
    }
    c.check("packages", packages.len() == 2 && measurements.len() == 2);

    let refused = &info["refusedMorphs"];
    c.info("refused_morphs", if truthy(refused) { refused.clone() } else { json!({}) });
    let said = |test: &dyn Fn(&str) -> bool| items(&refused["warnings"]).iter().any(|w| test(text(w)));
    c.check("refuses_wrong_vertex_count", said(&|w| w.starts_with("DBB_BadCount: made for 25183 vertices")));
    c.check("refuses_missing_figure", said(&|w| w.contains("DBB_NoFigure: no figure in the scene matches")));
    c.check("refused_nothing_loaded", refused["ok"] == false && py_eq(&refused["loaded"], &json!(0))
        && py_eq(&refused["onFigure"], &json!(0)) && refused["loaders"] == false);
    c.check("wrong_direction_refused", py_str(&info["wrongDirection"]).contains("not for Daz"));

    let (dirs, work) = (items(&info["contentDirs"]), work());
    c.check("work_not_a_content_dir", !dirs.is_empty() && !dirs.iter().any(|d| norm(text(d)).starts_with(&work)));
    libraries_untouched(&mut c);
    c.finish()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A turn of `degrees` about Z, as a 4x4 matrix.
    fn turned(degrees: f64) -> Value {
        let (s, c) = degrees.to_radians().sin_cos();
        json!([[c, -s, 0.0, 5.0], [s, c, 0.0, 6.0], [0.0, 0.0, 1.0, 7.0], [0.0, 0.0, 0.0, 1.0]])
    }

    #[test]
    fn the_angle_between_two_turns() {
        for (a, b, want) in [(10.0, 10.0, 0.0), (10.0, 10.1, 0.1), (-20.0, 100.0, 120.0), (0.0, 0.001, 0.001)] {
            let got = rotation_error_deg(&turned(a), &turned(b));
            assert!((got - want).abs() < 1e-9, "{a} {b}: {got}");
        }
    }

    #[test]
    fn a_vertex_only_one_side_moved_counts() {
        let daz = moved(&json!([[3, 0.0, 1.0, 0.0], [5, 0.25, 0.0, 0.0]]));
        assert_eq!(largest_difference(&daz, &wanted(&json!({"3": [0.0, 1.0, 0.0], "5": [0.25, 0.0, 0.0]}))), Some(0.0));
        assert_eq!(largest_difference(&daz, &wanted(&json!({"3": [0.0, 1.0, 0.0]}))), Some(0.25));
        assert_eq!(largest_difference(&daz, &wanted(&json!({"3": [0, 1, 0], "5": [0.25, 0, 0], "9": [0, 0, -2]}))), Some(2.0));
        assert_eq!(largest_difference(&Moved::new(), &Moved::new()), None);
    }

    #[test]
    fn rest_deviations_come_furthest_first() {
        let rest = json!({"a": {"W": [[1.0, 0.0], [0.0, 1.0]]}, "b": {"W": [[1.0, 0.5], [0.0, 1.0]]},
            "c": {"W": [[0.9, 0.0], [0.0, 1.0]]}});
        let got: Vec<String> = rest_deviations(&rest).into_iter().map(|(_, name)| name).collect();
        assert_eq!(got, ["b", "c", "a"]);
        assert!(rest_deviations(&Value::Null).is_empty());
    }

    #[test]
    fn one_warning_and_no_other() {
        let known = "C:/x is not a Daz content directory: loaded from there";
        assert!(only_the_content_directory_warning(&json!([known])));
        for other in [json!([]), json!(null), json!([known, known]), json!(["something else"])] {
            assert!(!only_the_content_directory_warning(&other), "{other}");
        }
    }
}
