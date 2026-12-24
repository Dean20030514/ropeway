// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Two checks of the UV sets of a figure (plan item 17.1) against the library's DSON UV set files (read only; the data
//! stays in work/).
//!
//! `accept daz-check uvsets <run>` (was tests/daz/check_uvsets.py), a tests/daz/probe_uvsets.dsa run: every UV set the
//! probe dumped (the sets the materials use, and getUVs()' set) gives each facet corner the UV the set's DSON file gives
//! it (within TOL), every material's getActiveUVSet is the set its "UV Set" property names, the facets' own uvwIdx belong
//! to getUVs()' set only, the mixed case switched Fingernails and Toenails to "Base Female", and the negative control
//! holds: the default set's corners differ from the material set's DSON by more than 0.01 on some corner (what the
//! exporter wrote before plan item 17.1).
//!
//! `accept daz-check export-uvsets <run>` (was tests/daz/check_export_uvsets.py), a tests/daz/export_uvsets.dsa run: in
//! pkg-g3f the figure carries "Base Female" (its default) and "Genevieve 7", the second active, each giving every corner
//! the UV its DSON file gives it (within TOL), and every material of every object reads a set its mesh carries; in
//! pkg-mixed Fingernails and Toenails read "Base Female" and both sets still match; pkg-g9's object files are the bytes
//! of pkg-g9-old's (Laura's surfaces all read the default set); and the negative control holds: the old exporter's
//! pkg-g3f-old has only the default set, more than 0.01 off the Genevieve 7 DSON on some corner. The old exporter's copy
//! writes today's format_version (nothing else is read).

use super::{items, num, read, run_folder, text};
use crate::live::{at, truthy};
use dbb_format::package::{self, Package};
use dbb_format::value::Value as Record;
use dbb_format::dson;
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::path::{Path, PathBuf};

const TOL: f64 = 1e-6;
/// What a negative control is off by at least.
const OFF: f64 = 0.01;
const G3F_VERTICES: i64 = 17418;
const NAILS: [&str; 2] = ["Fingernails", "Toenails"];
const BASE: &str = "Base Female";
const OTHER: &str = "Genevieve 7";

/// The UV of every facet corner, in the facets' corner order.
type Corners = Vec<Vec<[f64; 2]>>;

fn libraries() -> [PathBuf; 2] {
    let home = PathBuf::from(std::env::var_os("USERPROFILE").unwrap_or_default());
    ["C:/Users/Public/Documents/My DAZ 3D Library".into(), home.join(r"Documents\DAZ 3D\Studio\My Library")]
}

fn numbers(list: &Record) -> Vec<f64> {
    list.items().iter().map(|x| x.num().expect("a number").f()).collect()
}

fn indices(list: &Record) -> Vec<Vec<usize>> {
    list.items().iter().map(|f| numbers(f).into_iter().map(|i| i as usize).collect()).collect()
}

fn field<'a>(record: &'a Record, key: &str) -> &'a Record {
    record.get(key).unwrap_or_else(|| panic!("no {key}"))
}

fn name_of<'a>(record: &'a Record, key: &str) -> &'a str {
    field(record, key).as_str().unwrap_or_default()
}

/// The first file `name` below a folder "UV Sets" of `folder` whose uv_set has this many vertices.
fn uv_set_below(folder: &Path, name: &str, vertices: i64) -> Option<Record> {
    let entries: Vec<fs::DirEntry> = fs::read_dir(folder).ok()?.flatten().collect();
    let file = entries.iter().find(|e| e.file_name() == name).map(fs::DirEntry::path);
    if let Some(file) = file.filter(|_| folder.components().any(|c| c.as_os_str() == "UV Sets")) {
        let data = dson::read_dson(&file.to_string_lossy()).unwrap_or_else(|e| panic!("{}: {e}", file.display()));
        let sets = data.get("uv_set_library").map(|s| s.items().into_owned()).unwrap_or_default();
        let found = sets.into_iter().find(|s| s.get("vertex_count").and_then(|n| n.as_int()) == Some(vertices));
        if found.is_some() {
            return found;
        }
    }
    entries.iter().filter(|e| e.file_type().is_ok_and(|t| t.is_dir())).find_map(|e| uv_set_below(&e.path(), name, vertices))
}

/// The DSON uv_set of a set: from its asset URI (/data/...dsf#id) when Daz gave one, else the file named after its label
/// in a "UV Sets" folder of a library whose uv_set has the figure's vertex count (DzUVSet has no getAssetUri in DS 6.26,
/// measured 2026-12-08).
fn find_uv_set(uri: &str, label: &str, vertices: i64) -> Record {
    if !uri.is_empty() {
        let (path, id) = uri.split_once('#').unwrap_or((uri, ""));
        let path = dson::unquote(path);
        let file = libraries().map(|l| l.join(path.trim_start_matches('/'))).into_iter().find(|f| f.exists());
        let file = file.unwrap_or_else(|| panic!("{uri} is in no library"));
        let data = dson::read_dson(&file.to_string_lossy()).unwrap_or_else(|e| panic!("{}: {e}", file.display()));
        let sets = field(&data, "uv_set_library").items().into_owned();
        let id = dson::unquote(id);
        return sets.iter().find(|s| name_of(s, "id") == id).unwrap_or(&sets[0]).clone();
    }
    let name = format!("{label}.dsf");
    libraries().iter().find_map(|l| uv_set_below(&l.join("data"), &name, vertices))
        .unwrap_or_else(|| panic!("no DSON file of the UV set {label}"))
}

/// The corners a DSON uv_set gives these facets.
fn dson_corners(uv: &Record, faces: &[Vec<usize>]) -> Corners {
    let values: Vec<Vec<f64>> = field(field(uv, "uvs"), "values").items().iter().map(numbers).collect();
    let over: HashMap<(usize, usize), usize> = uv.get("polygon_vertex_indices").map(indices).unwrap_or_default()
        .into_iter().map(|t| ((t[0], t[1]), t[2])).collect();
    let corner = |p: usize, v: usize| {
        let uv = &values[*over.get(&(p, v)).unwrap_or(&v)];
        [uv[0], uv[1]]
    };
    faces.iter().enumerate().map(|(p, face)| face.iter().map(|&v| corner(p, v)).collect()).collect()
}

/// The largest difference of a set's corners from the DSON's.
fn worst(coords: &[Vec<f64>], faces: &[Vec<usize>], truth: &Corners) -> f64 {
    let corners = faces.iter().zip(truth).flat_map(|(f, t)| f.iter().zip(t));
    corners.flat_map(|(&i, t)| [(coords[i][0] - t[0]).abs(), (coords[i][1] - t[1]).abs()]).fold(0.0, f64::max)
}

/// What was measured and what failed, as the checks print them.
#[derive(Default)]
struct Notes {
    notes: Vec<String>,
    fails: Vec<String>,
}

impl Notes {
    fn note(&mut self, said: String) {
        self.notes.push(said);
    }

    fn fail(&mut self, said: String) {
        self.fails.push(said);
    }

    fn finish(self) -> u8 {
        self.notes.iter().for_each(|n| println!("{n}"));
        self.fails.iter().for_each(|f| println!("FAIL: {f}"));
        println!("{}", if self.fails.is_empty() { "ok".into() } else { format!("{} failure(s)", self.fails.len()) });
        u8::from(!self.fails.is_empty())
    }
}

// ---------------------------------------------------------------- uvsets

/// A dumped set: its label, URI, coordinates and the facets' indices into them.
struct Dump {
    label: String,
    uri: String,
    coords: Vec<Vec<f64>>,
    faces: Vec<Vec<usize>>,
}

fn ints(faces: &Value) -> Vec<Vec<usize>> {
    items(faces).iter().map(|f| items(f).iter().map(|i| num(i) as usize).collect()).collect()
}

impl Dump {
    fn read(run: &Path, file: &Value) -> Dump {
        let dump = read(run.join(text(file)));
        Dump { label: text(at(&dump, "label")).into(), uri: text(&dump["asset_uri"]).into(),
            coords: items(at(&dump, "coords")).iter().map(super::nums).collect(), faces: ints(at(&dump, "faces")) }
    }
}

pub fn probed(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let result = read(run.join("result.json"));
    let faces = ints(&read(run.join("mesh-faces.json")));
    let (info, mut n) = (at(&result, "info"), Notes::default());
    if !truthy(&result["ok"]) {
        n.fail(format!("probe errors: {}", result["errors"]));
    }
    let mut truths: BTreeMap<String, Corners> = BTreeMap::new();
    for tag in ["loaded", "mixed"] {
        if truthy(&info[tag]) {
            check_survey(&run, tag, &info[tag], &faces, &mut truths, &mut n);
        } else {
            n.fail(format!("{tag}: missing"));
        }
    }
    let switched: Map<String, Value> = items(&info["mixed"]["materials"]).iter()
        .filter(|m| NAILS.contains(&text(&m["name"]))).map(|m| (text(&m["name"]).into(), m["active_uv_set"].clone())).collect();
    if Value::from(switched.clone()) != json!({"Fingernails": BASE, "Toenails": BASE}) {
        n.fail(format!("mixed: Fingernails/Toenails are {}", Value::from(switched)));
    }
    // negative control: getUVs()' corners against the set the materials name
    let default = items(&info["loaded"]["sets"]).iter().find(|s| truthy(at(s, "is_get_uvs")) && truthy(&s["file"]));
    let used: BTreeSet<&str> = items(&info["loaded"]["materials"]).iter().map(|m| text(&m["active_uv_set"])).collect();
    let other = default.and_then(|d| used.into_iter().find(|l| *l != d["label"] && truths.contains_key(*l)));
    match (default, other) {
        (Some(default), Some(other)) => {
            let dump = Dump::read(&run, &default["file"]);
            let err = worst(&dump.coords, &dump.faces, &truths[other]);
            n.note(format!("negative control: {} against '{other}''s DSON: max {err:.3}", default["label"]));
            if err <= OFF {
                n.fail(format!("negative control: {} matches '{other}' ({err:.3})", default["label"]));
            }
        }
        _ => n.fail("negative control: no getUVs() set and material set to compare".into()),
    }
    n.finish()
}

fn check_survey(run: &Path, tag: &str, survey: &Value, faces: &[Vec<usize>], truths: &mut BTreeMap<String, Corners>,
                n: &mut Notes) {
    let sets = items(at(survey, "sets"));
    let one = |s: &Value| format!("{} ({} values, {}/{} corners as the facets', {} ms)", text(&s["label"]), s["values"],
        s["corners_agreeing_with_facets"], s["corners"], s["corner_ms"]);
    n.note(format!("{tag}: getUVs() = {}; sets: {}", survey["get_uvs"], sets.iter().map(one).collect::<Vec<_>>().join(", ")));
    for s in sets {
        if truthy(at(s, "is_get_uvs")) && s["corners_agreeing_with_facets"] != s["corners"] {
            n.fail(format!("{tag}: the facets' uvwIdx are not getUVs()' set {}", s["label"]));
        }
        if !truthy(&s["file"]) {
            continue;
        }
        let dump = Dump::read(run, &s["file"]);
        let truth = dson_corners(&find_uv_set(&dump.uri, &dump.label, num(at(s, "target_vertices")) as i64), faces);
        let err = worst(&dump.coords, &dump.faces, &truth);
        n.note(format!("{tag}: '{}' vs its DSON: max {err:.2e}", dump.label));
        if err > TOL {
            n.fail(format!("{tag}: '{}' differs from its DSON file by {err:.2e}", dump.label));
        }
        truths.insert(dump.label, truth);
    }
    for m in items(at(survey, "materials")) {
        let (active, named) = (at(m, "active_uv_set"), at(m, "uv_set_property"));
        if active != named {
            n.fail(format!("{tag}: {}: getActiveUVSet {active}, property {named}", text(&m["name"])));
        }
    }
}

// ---------------------------------------------------------------- export-uvsets

/// The UV set each material of an object reads.
fn reads(rec: &Record) -> BTreeMap<String, Record> {
    let set = |m: &Record| field(m, "properties").get_some("UV Set").and_then(|p| p.get("value")).cloned();
    field(rec, "materials").items().iter()
        .map(|m| (name_of(m, "name").to_string(), set(m).unwrap_or(Record::Null))).collect()
}

fn uv_sets(rec: &Record) -> Vec<Record> {
    field(field(rec, "mesh"), "uv_sets").items().into_owned()
}

/// The Genesis 3 Female of a package.
fn figure(pkg: &Package) -> &Record {
    let vertices = |r: &Record| field(field(r, "mesh"), "vertex_count").as_int();
    pkg.objects.iter().map(|(_, r)| r).find(|r| name_of(r, "type") == "figure" && vertices(r) == Some(G3F_VERTICES))
        .expect("the figure")
}

/// The corners of one set of a package against the DSON's.
fn set_error(set: &Record, truth: &Corners) -> f64 {
    let coords: Vec<Vec<f64>> = field(set, "coords").items().iter().map(numbers).collect();
    worst(&coords, &indices(field(set, "face_indices")), truth)
}

struct Exported {
    run: PathBuf,
    truths: BTreeMap<String, Corners>,
    n: Notes,
}

impl Exported {
    /// Every set of the figure against its DSON file; their names.
    fn sets(&mut self, tag: &str, rec: &Record) -> Vec<String> {
        let mesh = field(rec, "mesh");
        let (label, mut names) = (name_of(rec, "label"), Vec::new());
        for set in uv_sets(rec) {
            let name = name_of(&set, "name").to_string();
            let truth = self.truths.entry(name.clone()).or_insert_with(|| {
                let vertices = field(mesh, "vertex_count").as_int().expect("a count");
                dson_corners(&find_uv_set("", &name, vertices), &indices(field(mesh, "faces")))
            });
            let err = set_error(&set, truth);
            self.n.note(format!("{tag}: {label} '{name}' vs its DSON: max {err:.2e}"));
            if err > TOL {
                self.n.fail(format!("{tag}: {label} '{name}' differs from its DSON file by {err:.2e}"));
            }
            names.push(name);
        }
        names
    }

    /// Both sets carried, Genevieve 7's active.
    fn both_sets(&mut self, tag: &str, pkg: &Package) {
        let names = self.sets(tag, figure(pkg));
        let active = field(field(figure(pkg), "mesh"), "active_uv_set").py_str();
        if names != [BASE, OTHER] || active != OTHER {
            self.n.fail(format!("{tag}: sets {}, active '{active}'", json!(names)));
        }
        self.all_read_carried(tag, pkg);
    }

    /// Every material reads a set its mesh carries (a mesh with no UVs at all, strands or a shell's own, is left out).
    fn all_read_carried(&mut self, tag: &str, pkg: &Package) {
        for (_, rec) in pkg.objects.iter() {
            let names: BTreeSet<String> = uv_sets(rec).iter().map(|s| name_of(s, "name").to_string()).collect();
            let missing: BTreeMap<String, String> = reads(rec).into_iter().filter(|(_, v)| v.truthy())
                .map(|(m, v)| (m, v.py_str())).filter(|(_, v)| !names.contains(v)).collect();
            if !names.is_empty() && !missing.is_empty() {
                self.n.fail(format!("{tag}: {}: materials read sets the mesh lacks: {}", name_of(rec, "label"), json!(missing)));
            }
        }
    }

    /// The old exporter's figure: its default set only, far from the set the materials read.
    fn old_exporter(&mut self, pkg: &Package) {
        let Some(truth) = self.truths.get(OTHER) else {
            self.n.fail("negative control: no Genevieve 7 DSON corners to compare with".into());
            return;
        };
        let sets = uv_sets(figure(pkg));
        let names: Vec<&str> = sets.iter().map(|s| name_of(s, "name")).collect();
        let err = sets.first().map_or(0.0, |s| set_error(s, truth));
        self.n.note(format!("negative control: the old export's sets {}; its first against Genevieve 7's DSON: max {err:.3}",
            json!(names)));
        if names != [BASE] || err <= OFF {
            self.n.fail(format!("negative control: old export sets {}, off by {err:.3}", json!(names)));
        }
    }

    /// The object files are the old exporter's bytes.
    fn same_as_old(&mut self, name: &str, pkg: &Package) {
        let [ours, old] = [name, "pkg-g9-old"].map(|p| files_below(&self.run.join(p).join("objects"), r"objects\"));
        let differ: BTreeSet<&String> =
            ours.keys().chain(old.keys()).filter(|f| !matches!((ours.get(*f), old.get(*f)), (Some(a), Some(b))
                if fs::read(a).expect("a file") == fs::read(b).expect("a file"))).collect();
        self.n.note(format!("{name}: {} object files compared with the old exporter's, {} differ", ours.len(), differ.len()));
        if !differ.is_empty() || ours.is_empty() {
            self.n.fail(format!("{name}: object files differ from the old exporter's: {}",
                json!(differ.iter().take(10).collect::<Vec<_>>())));
        }
        self.all_read_carried(name, pkg);
    }
}

/// The files below a folder, by their path in it.
fn files_below(folder: &Path, prefix: &str) -> BTreeMap<String, PathBuf> {
    let mut out = BTreeMap::new();
    for entry in fs::read_dir(folder).into_iter().flatten().flatten() {
        let name = format!("{prefix}{}", entry.file_name().to_string_lossy());
        if entry.path().is_dir() {
            out.extend(files_below(&entry.path(), &format!("{name}\\")));
        } else {
            out.insert(name, entry.path());
        }
    }
    out
}

pub fn exported(args: Vec<String>) -> u8 {
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let result = read(run.join("result.json"));
    let exports = result["exports"].as_object().cloned().unwrap_or_default();
    let of = |key: &str| exports.iter().map(|(name, e)| (name.clone(), e[key].clone())).collect::<Map<_, _>>();
    let mut e = Exported { run: run.clone(), truths: BTreeMap::new(), n: Notes::default() };
    if !truthy(&result["ok"]) {
        e.n.fail(format!("run errors: {}; exports ok: {}", result["errors"], Value::from(of("ok"))));
    }
    let mut packages = HashMap::new();
    for name in ["pkg-g3f", "pkg-g3f-old", "pkg-mixed", "pkg-g9", "pkg-g9-old", "pkg-g9-again"] {
        match package::read_package(&run.join(name).to_string_lossy(), false) {
            Ok(pkg) => _ = packages.insert(name, pkg),
            Err(error) => e.n.fail(format!("{name}: {error}")),
        }
    }
    if let Some(pkg) = packages.get("pkg-g3f") {
        e.both_sets("g3f", pkg);
        let read: BTreeSet<String> = reads(figure(pkg)).values().map(Record::py_str).collect();
        if read != BTreeSet::from([OTHER.to_string()]) {
            e.n.fail(format!("g3f: materials read {}", json!(read)));
        }
    }
    if let Some(pkg) = packages.get("pkg-mixed") {
        e.both_sets("mixed", pkg);
        let read = reads(figure(pkg));
        let nails: Vec<String> = NAILS.iter().map(|n| read.get(*n).map(Record::py_str).unwrap_or_default()).collect();
        if nails != [BASE, BASE] {
            e.n.fail(format!("mixed: nails read {}", json!(nails)));
        }
    }
    if let Some(pkg) = packages.get("pkg-g3f-old") {
        e.old_exporter(pkg);
    }
    if packages.contains_key("pkg-g9-old") {
        for name in ["pkg-g9", "pkg-g9-again"] {
            if let Some(pkg) = packages.get(name) {
                e.same_as_old(name, pkg);
            }
        }
    }
    e.n.note(format!("export times (ms): {}", Value::from(of("total_ms"))));
    e.n.finish()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    /// Two triangles over four values: the second takes value 3 for vertex 1.
    fn uv_set(vertices: i64) -> Record {
        let set = json!({"id": "a", "vertex_count": vertices, "uvs": {"count": 4,
            "values": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.5, 0.25]]}, "polygon_vertex_indices": [[1, 1, 3]]});
        package::parse_json(set.to_string().as_bytes(), "a set").unwrap()
    }

    #[test]
    fn corners_come_from_the_vertex_or_the_facets_own_value() {
        let faces = [vec![0, 1, 2], vec![2, 1, 0]];
        let corners = dson_corners(&uv_set(3), &faces);
        assert_eq!(corners, [[[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]], [[0.0, 1.0], [0.5, 0.25], [0.0, 0.0]]]);
        // the same corners with the values in another order; then one moved by 0.125
        let mut coords = vec![vec![0.5, 0.25], vec![0.0, 0.0], vec![1.0, 0.0], vec![0.0, 1.0]];
        let other = [vec![1, 2, 3], vec![3, 0, 1]];
        assert_eq!(worst(&coords, &other, &corners), 0.0);
        coords[0][1] = 0.375;
        assert_eq!(worst(&coords, &other, &corners), 0.125);
    }

    #[test]
    fn a_set_is_found_by_name_in_a_uv_sets_folder_with_the_right_vertex_count() {
        let dir = TempDir::new("xtask-uvsets-").unwrap();
        let put = |folder: &str, vertices: i64| {
            let folder = dir.path().join(folder);
            fs::create_dir_all(&folder).unwrap();
            let library = Record::Dict(dbb_format::value::Dict(vec![("uv_set_library".into(),
                Record::List(vec![uv_set(vertices)]))]));
            dson::write_dson(&folder.join("Base.dsf").to_string_lossy(), &library, false).unwrap();
        };
        put(r"figure\Morphs", 3);
        put(r"figure\UV Sets\other", 5);
        assert!(uv_set_below(dir.path(), "Base.dsf", 3).is_none());
        put(r"second\UV Sets\DAZ 3D\Base", 3);
        assert_eq!(uv_set_below(dir.path(), "Base.dsf", 3).unwrap().get("vertex_count").unwrap().as_int(), Some(3));
    }

    #[test]
    fn files_are_compared_by_their_path_in_the_folder() {
        let dir = TempDir::new("xtask-uvsets-").unwrap();
        fs::create_dir_all(dir.path().join("a").join("b")).unwrap();
        fs::write(dir.path().join("a").join("x.json"), "1").unwrap();
        fs::write(dir.path().join("a").join("b").join("y.bin"), "2").unwrap();
        assert_eq!(files_below(&dir.path().join("a"), "").into_keys().collect::<Vec<_>>(), [r"b\y.bin", "x.json"]);
        assert!(files_below(&dir.path().join("gone"), "").is_empty());
    }
}
