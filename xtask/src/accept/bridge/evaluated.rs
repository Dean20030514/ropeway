// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What Blender evaluates for a combination of sliders and pose against what Daz Studio shows for it: shared by the
//! checks of the sliders, the ARKit names, the shapes and the animations. A Blender script of tests/blender writes a
//! file of combinations (`combos`, their vertices in files next to it), a Daz script of tests/daz sets the same ones and
//! records each in ds-<file>/<label>.json.

use super::{apart, items, num, nums, text};
use crate::live::{at, truthy};
use dbb_format::package;
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::fs;
use std::path::Path;

/// Each bone's rest centre and end, by `<object>/<bone>`.
pub type Skeleton = HashMap<String, [Vec<f64>; 2]>;

/// The bones of a package's figures.
pub fn skeleton(folder: &Path) -> Skeleton {
    let folder = folder.to_string_lossy();
    let pkg = package::read_package(&folder, false).unwrap_or_else(|e| panic!("{folder}: {e}"));
    let field = |v: &dbb_format::value::Value, key: &str| -> String {
        v.get(key).and_then(|v| v.as_str()).unwrap_or_else(|| panic!("no {key} in {folder}")).to_string()
    };
    let mut out = Skeleton::new();
    for object in pkg.object_list().into_iter().filter(|o| field(o, "type") == "figure") {
        for bone in object.get("skeleton").and_then(|s| s.as_list()).expect("a figure's skeleton") {
            let point = |key: &str| -> Vec<f64> {
                bone.get(key).and_then(|p| p.as_list()).expect("a bone's point").iter()
                    .map(|x| x.num().expect("a number").f()).collect()
            };
            out.insert(format!("{}/{}", field(object, "id"), field(bone, "name")), [point("center"), point("end")]);
        }
    }
    out
}

/// The bones of every package the combinations of a file name.
pub fn skeletons(data: &Value) -> HashMap<String, Skeleton> {
    let run = Path::new(text(at(data, "run")));
    let names: BTreeSet<&str> = items(at(data, "combos")).iter().map(|e| text(at(e, "package"))).collect();
    names.into_iter().map(|name| (name.to_string(), skeleton(&run.join(name)))).collect()
}

/// Daz: rest point `p` (cm, figure rest space) under a bone's record [m11..m34, ox, oy, oz].
fn carried(rec: &[f64], p: &[f64]) -> [f64; 3] {
    let d = [p[0] - rec[12], p[1] - rec[13], p[2] - rec[14]];
    [0, 4, 8].map(|r| rec[r] * d[0] + rec[r + 1] * d[1] + rec[r + 2] * d[2] + rec[r + 3])
}

/// How far one combination in Blender is from Daz's record of it.
#[derive(Default)]
pub struct Compared {
    /// Each object's worst vertex, without the mixed ones.
    pub vertex_cm: Map<String, Value>,
    /// The worst mixed vertex (listed by the combination, blended otherwise in Daz), and how many there are.
    pub mixed_cm: f64,
    pub mixed: usize,
    pub bone_cm: f64,
    pub bone_where: Value,
    /// The worst control's value: relative to max(1, |value|) for one that drives bones.
    pub value: f64,
    pub value_where: Value,
    /// The worst own value of a slider, in a file of kind "roundtrip" only.
    pub own: f64,
    pub own_where: Value,
    pub missing: Vec<String>,
}

impl Compared {
    /// The worst vertex of any object, infinite when none was compared.
    pub fn vertex(&self) -> f64 {
        self.vertex_cm.values().map(num).reduce(f64::max).unwrap_or(f64::INFINITY)
    }

    /// The worst vertex or bone point.
    pub fn geo(&self) -> f64 {
        self.vertex().max(self.bone_cm)
    }

    /// Nothing missing and everything within `tol` (cm, values), own values within `own`.
    pub fn within(&self, tol: f64, own: f64) -> bool {
        self.missing.is_empty() && self.geo() <= tol && self.value <= tol && self.own <= own
    }

    /// The first `n` things missing.
    pub fn missing(&self, n: usize) -> &[String] {
        &self.missing[..self.missing.len().min(n)]
    }
}

/// `entry`: a combination as Blender wrote it (`data`: its file, `export_run`: the folder of its vertex files). One with
/// `daz` "truth" is compared with what the exporter saw, which has no control values.
pub fn compare(entry: &Value, daz: &Value, export_run: &Path, data: &Value, skeleton: &Skeleton) -> Compared {
    let mut out = Compared::default();
    let path = export_run.join(text(at(entry, "vertex_file")));
    let bytes = fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let vertices: Vec<f64> =
        bytes.chunks_exact(4).map(|b| f64::from(f32::from_le_bytes(b.try_into().expect("4 bytes")))).collect();
    let mut start = 0;
    for object in items(at(data, "objects")) {
        let (id, count) = (text(&object[0]), num(&object[1]) as usize);
        let ours = &vertices[start..start + 3 * count];
        start += 3 * count;
        let theirs = items(&at(daz, "vertices")[id]);
        if theirs.len() != 3 * count {
            out.missing.push(format!("vertices of {id}"));
            continue;
        }
        let mixed: HashSet<usize> = items(&entry["mixed"][id]).iter().map(|i| num(i) as usize).collect();
        let mut worst = 0.0f64;
        for i in 0..count {
            let d = (3 * i..3 * i + 3).map(|k| (ours[k] - num(&theirs[k])).abs()).fold(0.0, f64::max);
            let group = if mixed.contains(&i) { &mut out.mixed_cm } else { &mut worst };
            *group = group.max(d);
        }
        out.mixed += mixed.len();
        out.vertex_cm.insert(id.into(), json!(worst));
    }
    for (key, points) in at(entry, "bones").as_object().into_iter().flatten() {
        let rec = nums(&at(daz, "bones")[key]);
        let Some([center, end]) = skeleton.get(key).filter(|_| !rec.is_empty()) else {
            out.missing.push(format!("bone {key}"));
            continue;
        };
        let err = apart(&nums(points), &[carried(&rec, center), carried(&rec, end)].concat());
        if err > out.bone_cm {
            (out.bone_cm, out.bone_where) = (err, json!(key));
        }
    }
    if entry["daz"] != "truth" {
        let driven: HashSet<&str> = items(&data["driven_controls"]).iter().map(text).collect();
        for (id, v) in at(entry, "values").as_object().into_iter().flatten() {
            let theirs = &at(daz, "values")[id];
            if theirs.is_null() {
                out.missing.push(format!("value {id}"));
                continue;
            }
            let scale = if driven.contains(id.as_str()) { num(theirs).abs().max(1.0) } else { 1.0 };
            let err = (num(v) - num(theirs)).abs() / scale;
            if err > out.value {
                (out.value, out.value_where) = (err, json!([id, v, theirs]));
            }
        }
    }
    if data["kind"] == "roundtrip" {
        for (id, v) in at(entry, "sliders").as_object().into_iter().flatten() {
            let theirs = &daz["own"][id];
            if theirs.is_null() {
                out.missing.push(format!("own value {id}"));
                continue;
            }
            let err = (num(v) - num(theirs)).abs();
            if err > out.own {
                (out.own, out.own_where) = (err, json!([id, v, theirs]));
            }
        }
    }
    out
}

// ---------------------------------------------------------------- one file of combinations

/// What kept a file's combinations from being compared: sliders and bones Daz did not find (`info`: what the Daz script
/// noted of the file) and, for a round trip, loads that were not clean or set another number of sliders than exported.
pub fn problems(data: &Value, info: &Value) -> Vec<String> {
    let mut out: Vec<String> = ["missingSliders", "missingBones"].into_iter().filter(|k| truthy(&info[k]))
        .map(|k| format!("Daz could not find {k}: {}", json!(items(&info[k]).iter().take(5).collect::<Vec<_>>()))).collect();
    if data["kind"] == "roundtrip" {
        for entry in items(at(data, "combos")) {
            let label = text(at(entry, "label"));
            let Some(load) = items(&info["loads"]).iter().rfind(|l| l["label"] == label) else {
                out.push(format!("{label}: not loaded"));
                continue;
            };
            let sliders: Vec<&Value> = items(&load["poses"]).iter().map(|p| &p["sliders"]).collect();
            if !truthy(at(load, "ok")) || truthy(at(load, "warningCount")) || sliders != [&entry["export"]["sliders"]] {
                out.push(format!("{label}: ok={} sliders={} warnings={}", at(load, "ok"), json!(sliders),
                    json!(items(&load["warnings"]).iter().take(3).collect::<Vec<_>>())));
            }
        }
    }
    out
}

/// How many entries a record has, 0 when it is not there.
pub fn size(v: &Value) -> usize {
    v.as_object().map_or_else(|| items(v).len(), Map::len)
}

/// ` <name>=<list>` for a line of the report, nothing when the list is empty.
pub fn listed(name: &str, list: &[String]) -> String {
    if list.is_empty() { String::new() } else { format!(" {name}={}", json!(list)) }
}

/// `ok ` or `BAD`.
pub fn mark(passed: bool) -> &'static str {
    if passed { "ok " } else { "BAD" }
}

/// `expect=<expect> vertex=... bone=... value=...`, with `own` the own values too, and the first things missing.
pub fn measured(c: &Compared, expect: &str, own: bool) -> String {
    let own = if own { format!(" own={:.2e}", c.own) } else { String::new() };
    format!("expect={expect:4} vertex={:.6} bone={:.6} value={:.6}{own}{}", c.vertex(), c.bone_cm, c.value,
        listed("missing", c.missing(3)))
}

/// The labels of the rows that did not pass.
pub fn failed(rows: &[Value]) -> Vec<String> {
    rows.iter().filter(|r| !truthy(&r["passed"])).map(|r| text(&r["label"]).to_string()).collect()
}

/// Every value of a record holds, and there is one.
pub fn all_hold(checks: &Value) -> bool {
    checks.as_object().is_some_and(|c| !c.is_empty() && c.values().all(truthy))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    #[test]
    fn a_rest_point_is_carried_about_the_bones_centre() {
        // a quarter turn about Z that puts the centre (1, 2, 3) at (10, 20, 30): (2, 2, 3) lands at (10, 21, 30)
        let rec = [0.0, -1.0, 0.0, 10.0, 1.0, 0.0, 0.0, 20.0, 0.0, 0.0, 1.0, 30.0, 1.0, 2.0, 3.0];
        assert_eq!(carried(&rec, &[2.0, 2.0, 3.0]), [10.0, 21.0, 30.0]);
        assert_eq!(carried(&rec, &[1.0, 2.0, 3.0]), [10.0, 20.0, 30.0]);
    }

    #[test]
    fn each_part_of_a_combination_is_measured_apart() {
        let dir = TempDir::new("xtask-evaluated-").unwrap();
        let vertices: Vec<u8> = [0.0f32, 0.0, 0.0, 1.0, 1.0, 1.0].iter().flat_map(|x| x.to_le_bytes()).collect();
        fs::write(dir.path().join("v.bin"), vertices).unwrap();
        let mut entry = json!({"vertex_file": "v.bin", "mixed": {"A": [1]}, "sliders": {"s": 0.75},
            "bones": {"A/hip": [0.0, 0.0, 0.0, 0.0, 1.0, 0.0]}, "values": {"turn": 21.0, "v": 0.5}});
        let mut still = vec![0.0; 15];
        (still[0], still[5], still[10]) = (1.0, 1.0, 1.0);
        let daz = json!({"vertices": {"A": [0.0, 0.0, 0.25, 1.0, 1.0, 1.5]}, "bones": {"A/hip": still},
            "values": {"turn": 20.0, "v": 0.5}, "own": {"s": 0.5}});
        let bones = Skeleton::from([("A/hip".to_string(), [vec![0.0; 3], vec![0.0, 1.5, 0.0]])]);
        let mut data = json!({"objects": [["A", 2]]});
        let c = compare(&entry, &daz, dir.path(), &data, &bones);
        assert_eq!((c.vertex(), c.mixed_cm, c.mixed, c.bone_cm, c.value, c.own), (0.25, 0.5, 1, 0.5, 1.0, 0.0));
        assert_eq!((c.bone_where, c.value_where, c.missing.len()), (json!("A/hip"), json!(["turn", 21.0, 20.0]), 0));
        // a driven rotation counts relative to its size; a round trip compares the sliders' own values too
        (data["driven_controls"], data["kind"]) = (json!(["turn"]), json!("roundtrip"));
        let c = compare(&entry, &daz, dir.path(), &data, &bones);
        assert_eq!((c.value, c.own, c.own_where.clone()), (0.05, 0.25, json!(["s", 0.75, 0.5])));
        assert!(c.within(0.5, 0.25) && !c.within(0.5, 0.2) && !c.within(0.4, 0.25));
        let c = compare(&entry, &json!({"vertices": {}, "bones": {}, "values": {}}), dir.path(), &data, &bones);
        assert_eq!(c.missing, ["vertices of A", "bone A/hip", "value turn", "value v", "own value s"]);
        assert!(c.vertex() == f64::INFINITY && !c.within(1e9, 1e9));
        // the exporter's own record has no control values
        entry["daz"] = json!("truth");
        assert_eq!(compare(&entry, &daz, dir.path(), &json!({"objects": [["A", 2]]}), &bones).value, 0.0);
    }

    #[test]
    fn a_round_trips_loads_are_clean_and_set_every_slider() {
        let data = json!({"kind": "roundtrip", "combos": [{"label": "a", "export": {"sliders": 3}},
            {"label": "b", "export": {"sliders": 3}}, {"label": "c", "export": {"sliders": 3}}]});
        let load = |label: &str, sliders: i64, warnings: usize| json!({"label": label, "ok": true,
            "poses": [{"sliders": sliders}], "warningCount": warnings, "warnings": vec!["w"; warnings]});
        assert_eq!(problems(&data, &json!({"loads": [load("a", 3, 0), load("b", 3, 0), load("c", 3, 0)]})).len(), 0);
        assert_eq!(problems(&data, &json!({"loads": [load("a", 2, 0), load("b", 3, 1)], "missingBones": ["x"]})), [
            r#"Daz could not find missingBones: ["x"]"#, "a: ok=true sliders=[2] warnings=[]",
            r#"b: ok=true sliders=[3] warnings=["w"]"#, "c: not loaded"]);
        assert_eq!(problems(&json!({"combos": [{"label": "a"}]}), &Value::Null).len(), 0);
    }
}
