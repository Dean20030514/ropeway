// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `accept make-job <job> <folder>`: the inputs of Daz runs, written here (no Daz content in them), with the job.json
//! `daz-run --job` takes:
//! - clothing-probe (tests/daz/probe_clothing.dsa, plan item 8.4): a generated skirt as a static prop .duf, the same
//!   with bare materials, and as an OBJ;
//! - undo (tests/daz/undo_clothing.dsa, tests/daz/probe_undo.dsa): blender_to_daz packages for Genesis 9, `pkg` with a
//!   pose preset of five bones and the skirt as clothing fitted to it and not saved, `pkg-cloth` with the clothing alone;
//! - failed-load (tests/daz/failed_load.dsa, plan item 75): packages for Genesis 9 that change all a load can change:
//!   `pkg-first` a morph, `pkg-good` that morph with other deltas, a new one, a displacement map, a pose over a
//!   timeline, clothing and two cameras, `pkg-bad` the same and a morph for another mesh, which Daz refuses;
//! - load-probe (tests/daz/probe_load.dsa, plan item 4): morphs and a pose preset for the Genesis 9 of a package, and
//!   the loader variants, in a content folder Daz never maps;
//! - camera, light, render: camera_job.rs, light_job.rs, render_job.rs.

use super::{camera_job, light_job, render_job, slashes, usage, write_job};
use dbb_format::num::{cos, sin};
use dbb_format::value::Value as Record;
use dbb_format::{Result, dson, package};
use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};

pub fn main(args: Vec<String>) -> u8 {
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        ["camera", ..] => camera_job::main(&args[1..]),
        ["light", ..] => light_job::main(&args[1..]),
        ["render", ..] => render_job::main(&args[1..]),
        ["clothing-probe", out] if !out.starts_with("--") => clothing_probe(&folder(out)),
        ["undo", out] if !out.starts_with("--") => undo(&folder(out)),
        ["failed-load", out] if !out.starts_with("--") => failed_load(&folder(out)),
        ["load-probe", pkg, out] => load_probe(&folder(pkg), &folder(out), "A"),
        ["load-probe", pkg, out, tag] => load_probe(&folder(pkg), &folder(out), tag),
        _ => usage(),
    }
}

/// `path` made absolute.
pub fn folder(path: &str) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|e| panic!("{path}: {e}"))
}

/// What the format library gives; its refusal ends the run.
fn must<T>(made: Result<T>) -> T {
    made.unwrap_or_else(|e| panic!("{e:?}"))
}

/// `v` as the format library's records are.
fn record(v: &Value) -> Record {
    must(package::parse_json(v.to_string().as_bytes(), "a generated record"))
}

fn path_text(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}

fn write_dson(path: &Path, data: &Record) {
    must(dson::write_dson(&path_text(path), data, false));
}

fn author() -> Record {
    Record::str(dson::DEFAULT_AUTHOR)
}

// ---------------------------------------------------------------- the skirt

const SEGMENTS: usize = 32;
/// Rows of faces; the last row is the hem.
const RINGS: usize = 12;
const GROUPS: [&str; 2] = ["Skirt", "Hem"];

/// A flared tube around Genesis 9's hips (Daz cm, Y up): two face groups, two materials, a UV seam.
struct Skirt {
    vertices: Vec<[f64; 3]>,
    faces: Vec<Vec<i64>>,
    /// Of each face: its group, and its material too.
    groups: Vec<usize>,
    coords: Vec<[f64; 2]>,
    uv_faces: Vec<Vec<i64>>,
}

fn skirt() -> Skirt {
    let mut vertices = Vec::new();
    for r in 0..=RINGS {
        let t = r as f64 / RINGS as f64;
        let (y, rx, rz) = (104.0 - 42.0 * t, 16.5 + 8.0 * t, 13.0 + 9.0 * t);
        for s in 0..SEGMENTS {
            let a = 2.0 * std::f64::consts::PI * s as f64 / SEGMENTS as f64;
            vertices.push([rx * must(sin(a)), y, rz * must(cos(a)) + 0.5]);
        }
    }
    let coords = (0..=RINGS).flat_map(|r| {
        (0..=SEGMENTS).map(move |s| [s as f64 / SEGMENTS as f64, 1.0 - r as f64 / RINGS as f64])
    }).collect();
    let quad = |r: usize, s: usize, next: usize, row: usize| {
        [r * row + s, (r + 1) * row + s, (r + 1) * row + next, r * row + next].map(|i| i as i64).to_vec()
    };
    let (mut faces, mut uv_faces, mut groups) = (Vec::new(), Vec::new(), Vec::new());
    for r in 0..RINGS {
        for s in 0..SEGMENTS {
            faces.push(quad(r, s, (s + 1) % SEGMENTS, SEGMENTS));
            // the seam: the last column takes UV column SEGMENTS, not 0
            uv_faces.push(quad(r, s, s + 1, SEGMENTS + 1));
            groups.push(usize::from(r == RINGS - 1));
        }
    }
    Skirt { vertices, faces, groups, coords, uv_faces }
}

impl Skirt {
    fn prop(&self) -> dson::PropMesh {
        let of_faces = || self.groups.iter().map(|&g| Record::Int(g as i64)).collect();
        dson::PropMesh {
            vertices: self.vertices.iter().map(|v| v.map(Into::into)).collect(),
            faces: self.faces.clone(),
            face_groups: GROUPS.map(Record::str).to_vec(),
            face_group_indices: of_faces(),
            face_materials: of_faces(),
            uv: Some((
                Record::str("Blender UVs"),
                self.coords.iter().map(|c| Record::List(c.map(Record::Float).to_vec())).collect(),
                self.uv_faces.clone(),
            )),
            cuts: dson::Cuts::new(),
        }
    }

    /// Writes it as a static prop.
    fn write_prop(&self, path: &Path, name: &str, label: &str, materials: &[(Record, Record)]) {
        let url = Record::str(must(dson::file_url(&path_text(path))));
        let (data, _) = must(dson::prop_duf(&url, &Record::str(name), &Record::str(label), &self.prop(), materials,
            &author(), &Record::Null));
        write_dson(path, &data);
    }

    fn obj(&self) -> String {
        let mut out = String::from("# Ropeway probe skirt, centimetres, Y up\no DbbObjSkirt\n");
        out.extend(self.vertices.iter().map(|[x, y, z]| format!("v {x:.6} {y:.6} {z:.6}\n")));
        out.extend(self.coords.iter().map(|[u, v]| format!("vt {u:.6} {v:.6}\n")));
        let mut group = None;
        for ((face, uv), &g) in self.faces.iter().zip(&self.uv_faces).zip(&self.groups) {
            if group.replace(g) != Some(g) {
                out.push_str(&format!("g {}\nusemtl {}\n", GROUPS[g], MATERIALS[g]));
            }
            let corners: Vec<String> = face.iter().zip(uv).map(|(v, u)| format!("{}/{}", v + 1, u + 1)).collect();
            out.push_str(&format!("f {}\n", corners.join(" ")));
        }
        out
    }
}

const MATERIALS: [&str; 2] = ["Fabric", "Trim"];

/// The skirt's materials: Fabric, and Trim on the hem.
fn materials() -> Vec<(Record, Record)> {
    let fabric = dson::Uber { base_color: vec![0.1, 0.2, 0.6], roughness: 0.7, ..Default::default() };
    let trim = dson::Uber {
        base_color: vec![0.6, 0.1, 0.1], roughness: 0.3, metallic: 0.2, specular: 0.4, alpha: 0.9, ..Default::default()
    };
    MATERIALS.into_iter().zip([fabric, trim]).map(|(n, u)| (Record::str(n), dson::uber_channels(&u))).collect()
}

// ---------------------------------------------------------------- the jobs

fn wrote(out: &Path, job: &Value) -> u8 {
    write_job(out, job);
    println!("wrote {}", out.display());
    0
}

fn clothing_probe(out: &Path) -> u8 {
    let mesh = skirt();
    let bare: Vec<_> = MATERIALS.map(|n| (Record::str(n), record(&json!({})))).to_vec();
    let prop = |name: &str, label: &str, materials: &[(Record, Record)]| {
        let path = out.join(format!("{name}.duf"));
        mesh.write_prop(&path, name, label, materials);
        slashes(&path)
    };
    let duf = prop("DbbProbeSkirt", "DBB ProbeSkirt", &materials());
    let bare = prop("DbbProbeSkirtBare", "DBB ProbeSkirtBare", &bare);
    let obj = out.join("DbbObjSkirt.obj");
    fs::write(&obj, mesh.obj()).unwrap_or_else(|e| panic!("{}: {e}", obj.display()));
    let ends = [&mesh.vertices[..5], &mesh.vertices[mesh.vertices.len() - 2..]].concat();
    wrote(out, &json!({
        "duf": duf, "bare": bare, "obj": slashes(&obj), "vertices": ends, "vertex_count": mesh.vertices.len(),
        "face_count": mesh.faces.len(), "first_faces": mesh.faces[..3], "uv_count": mesh.coords.len(),
        "template": "/data/DAZ 3D/Genesis 9/Base/Tools/Projection Templates/G9 Dress Loose/G9LooseDressTemplate.dsf",
        "content": slashes(&out.join("content")),
    }))
}

fn undo(out: &Path) -> u8 {
    let (name, pose_name) = ("DbbUndoSkirt", "DbbUndoPose");
    let (content, pkg, cloth_pkg) = (out.join("content"), out.join("pkg"), out.join("pkg-cloth"));
    let mesh = skirt();
    let duf = pkg.join("clothing").join(format!("{name}.duf"));
    mesh.write_prop(&duf, name, "DBB Undo Skirt", &materials());
    // degrees; the channels the preset sets, which the test compares after loading
    let bones = json!([
        {"bone": "l_upperarm", "rotation": [5.0, -10.0, -40.0]},
        {"bone": "r_upperarm", "rotation": [-5.0, 10.0, 40.0]},
        {"bone": "spine2", "rotation": [12.0, 0.0, 3.0]},
        {"bone": "l_thigh", "rotation": [-20.0, 0.0, 6.0]},
        {"bone": "head", "rotation": [8.0, 15.0, 0.0]},
    ]);
    let pose_path = content.join("People").join("DazBlenderBridge").join(format!("{pose_name}.duf"));
    write_pose(&pose_path, must(dson::file_url(&path_text(&pose_path))), &bones);
    let clothing = asset("clothing", name, &duf, &content, json!({"projection": "figure", "saved_path": null}));
    let pose = asset("pose", pose_name, &pose_path, &content, json!({}));
    write_package(&pkg, &[&pose, &clothing], json!({}));
    write_package(&cloth_pkg, &[&clothing], json!({}));
    wrote(out, &json!({
        "manifest": slashes(&pkg.join("manifest.json")), "clothOnly": slashes(&cloth_pkg.join("manifest.json")),
        "prop": slashes(&duf), "name": name, "vertex_count": mesh.vertices.len(), "bones": bones,
    }))
}

const G9_GEOMETRY: &str = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1";
const G9_VERTICES: i64 = 25182;

/// An AssetEntry for Genesis 9, with what `more` adds or changes.
fn asset(kind: &str, name: &str, path: &Path, content: &Path, more: Value) -> Value {
    let geometry = (kind != "pose").then_some(G9_GEOMETRY);
    let mut entry = json!({
        "type": kind, "path": slashes(path), "content_dir": slashes(content), "name": name,
        "target_geometry_url": geometry, "target_label": "Genesis 9", "value": null,
    });
    entry.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
    entry
}

/// A blender_to_daz package of `assets`, with what `more` adds to its manifest.
fn write_package(folder: &Path, assets: &[&Value], more: Value) {
    let [direction, app, version, plugin] = ["blender_to_daz", "Blender", "5.3.0", "0.0.0-test"].map(Record::str);
    let assets = assets.iter().map(|a| record(a)).collect();
    let mut manifest = package::new_manifest(direction, app, version, plugin, Vec::new(), assets, None);
    for (key, value) in more.as_object().unwrap() {
        manifest.as_dict_mut().unwrap().insert(key, record(value));
    }
    must(package::write_package(&path_text(folder), &manifest, Default::default(), true));
}

/// A morph of a mesh of `count` vertices, every 50th of them moved by DELTA times `scale`: its file and what it holds.
fn morph(content: &Path, geometry: &str, count: i64, name: &str, scale: f64) -> (PathBuf, Record) {
    let deltas: Vec<Record> = (0..count).step_by(50).map(|i| {
        Record::List([Record::Int(i)].into_iter().chain(DELTA.map(|d| Record::Float(scale * d))).collect())
    }).collect();
    let name = Record::str(name);
    let (path, asset_id) = must(dson::morph_asset_location(&path_text(content), geometry, &name, &author(), None));
    let data = must(dson::morph_dsf(&dson::Morph {
        asset_id: &Record::Str(asset_id), geometry_url: &Record::str(geometry), name: &name, label: &name,
        group: &Record::str("/Morphs/DazBlenderBridge"), vertex_count: &Record::Int(count),
        min_value: &Record::Float(0.0), max_value: &Record::Float(1.0), author: &author(), modified: &Record::Null,
    }, &deltas));
    (PathBuf::from(path), data)
}

fn failed_load(out: &Path) -> u8 {
    let [first, second] = ["content-first", "content"].map(|f| out.join(f));
    let morph_asset = |content: &Path, name: &str, count: i64, scale: f64, value: f64| {
        let (path, data) = morph(content, G9_GEOMETRY, count, name, scale);
        write_dson(&path, &data);
        asset("morph", name, &path, content, json!({"value": value}))
    };
    let known = morph_asset(&first, "DbbFailKnown", G9_VERTICES, 1.0, 0.5);
    let again = morph_asset(&second, "DbbFailKnown", G9_VERTICES, 2.0, 0.8);
    let new = morph_asset(&second, "DbbFailNew", G9_VERTICES, 1.0, 1.0);
    let bad = morph_asset(&second, "DbbFailBad", 3, 1.0, 1.0);
    let map = second.join("Runtime").join("Textures").join("DazBlenderBridge").join("DbbFailMap.png");
    fs::create_dir_all(map.parent().unwrap()).unwrap_or_else(|e| panic!("{}: {e}", map.display()));
    super::job_files::write_png_grey(&map, &[vec![0, 128], vec![128, 255]]);
    let map = asset("displacement", "DbbFailMap", &map, &second, json!({
        "material": "Body", "displacement_min": -0.1, "displacement_max": 0.1, "detail_level": 2,
    }));
    let pose_path = second.join("People").join("DazBlenderBridge").join("DbbFailPose.duf");
    write_pose(&pose_path, must(dson::file_url(&path_text(&pose_path))),
        &json!([{"bone": "l_upperarm", "rotation": [0.0, 0.0, -40.0]}, {"bone": "head", "rotation": [8.0, 15.0, 0.0]}]));
    let pose = asset("pose", "DbbFailPose", &pose_path, &second, json!({}));
    let duf = out.join("pkg-good").join("clothing").join("DbbFailSkirt.duf");
    skirt().write_prop(&duf, "DbbFailSkirt", "DBB Fail Skirt", &materials());
    let saved = second.join("People").join("Genesis 9").join("Clothing").join("DbbFailSkirt.duf");
    let clothing = asset("clothing", "DbbFailSkirt", &duf, &second,
        json!({"projection": "figure", "saved_path": slashes(&saved)}));
    let camera = |name: &str, x: f64, active: bool| json!({
        "id": name, "name": name, "label": name, "parent": null,
        "world_matrix": [[1.0, 0.0, 0.0, x], [0.0, 1.0, 0.0, 120.0], [0.0, 0.0, 1.0, 300.0], [0.0, 0.0, 0.0, 1.0]],
        "perspective": true, "focal_length": 50.0, "frame_width": 36.0, "lens_shift": [0.0, 0.0],
        "depth_of_field": false, "focal_distance": 150.0, "f_stop": 2.8, "aperture_blades": 0, "aperture_rotation": 0.0,
        "render_size": [640, 360], "active": active,
    });
    // the scene has a camera of the first name already (failed_load.dsa)
    let more = json!({
        "timeline": {"fps": 24, "start_frame": 5, "frame_count": 3, "current_frame": 6},
        "cameras": [camera("DbbFailOldCam", 40.0, false), camera("DbbFailCam", 0.0, true)],
    });
    let good = [&again, &new, &map, &pose, &clothing];
    write_package(&out.join("pkg-first"), &[&known], json!({}));
    write_package(&out.join("pkg-good"), &good, more.clone());
    write_package(&out.join("pkg-bad"), &[&good[..], &[&bad]].concat(), more);
    let [first, good, bad] = ["pkg-first", "pkg-good", "pkg-bad"].map(|p| slashes(&out.join(p).join("manifest.json")));
    wrote(out, &json!({"first": first, "good": good, "bad": bad, "prop": slashes(&duf), "saved": slashes(&saved)}))
}

fn write_pose(path: &Path, asset_id: String, bones: &Value) {
    let bones = record(bones);
    let bones = bones.as_list().expect("a list of bones");
    write_dson(path, &must(dson::pose_duf(&Record::Str(asset_id), bones, None, None, &author(), &Record::Null)));
}

/// cm, on every 50th vertex
const DELTA: [f64; 3] = [0.5, 1.0, -0.25];

fn load_probe(pkg: &Path, out: &Path, tag: &str) -> u8 {
    let objects = must(package::read_package(&path_text(pkg), false)).objects;
    let source = objects.get("Genesis9").and_then(|g9| g9.get("source"));
    let Some((url, count)) = source.and_then(|s| Some((s.get("geometry_url")?, s.get("vertex_count")?))) else {
        return super::refuse(&format!("{} has no Genesis9 with its source", pkg.display()));
    };
    let n = count.as_int().expect("a vertex count");
    let content = out.join("content");
    let geometry = url.as_str().expect("a geometry URL");
    let morph = |name: &str, scale: f64| morph(&content, geometry, n, name, scale);

    // A: the morph file itself, its scene instance attached to the selected node
    let name = format!("dbbProbe{tag}A");
    let (path, mut data) = morph(&name, 1.0);
    let instance = data.as_dict_mut().and_then(|d| d.get_mut("scene")).and_then(|s| s.as_dict_mut()?.get_mut("modifiers"));
    match instance {
        Some(Record::List(l)) => l[0].as_dict_mut().expect("a modifier").insert("parent", Record::str("name://@selection:")),
        _ => panic!("the morph file has no scene instance"),
    }
    write_dson(&path, &data);
    let mut variants = vec![json!({"variant": "A instance parent in the .dsf", "morph": name, "open": slashes(&path)})];
    // B: the morph file as Daz writes its own; a loader .duf outside the content folder references it by file URL
    for (suffix, kind) in [("B1", "scene_subset"), ("B2", "preset_properties")] {
        let name = format!("dbbProbe{tag}{suffix}");
        let (path, data) = morph(&name, 1.0);
        write_dson(&path, &data);
        let loader = out.join("loaders").join(format!("{name}.duf"));
        write_dson(&loader, &record(&json!({
            "file_version": dson::DUF_FILE_VERSION,
            "asset_info": {"id": must(dson::file_url(&path_text(&loader))), "type": kind,
                           "contributor": {"author": dson::DEFAULT_AUTHOR}},
            "scene": {"modifiers": [{"id": format!("{name}-1"),
                                     "url": format!("{}#{name}", must(dson::file_url(&path_text(&path)))),
                                     "parent": "name://@selection:"}]},
        })));
        variants.push(json!({
            "variant": format!("{suffix} loader .duf ({kind}) with file URL"), "morph": name, "open": slashes(&loader),
        }));
    }

    let pose_path = ["People", "Genesis 9", "Poses", "DazBlenderBridge", "dbbProbePose.duf"].iter()
        .fold(content.clone(), |p, part| p.join(part));
    let bones = json!([
        {"bone": "spine2", "rotation": [5.0, -3.0, 2.0]},
        {"bone": "head", "rotation": [-4.0, 6.0, 0.0]},
        {"bone": "hip", "rotation": [0.0, 0.0, 0.0], "translation": [1.0, -2.0, 0.5]},
        {"bone": "l_eye", "rotation": [0.0, 1.0, 0.0]},
    ]);
    write_pose(&pose_path, must(dson::content_asset_id(&path_text(&content), &path_text(&pose_path))), &bones);
    // the B1 morph again with every delta doubled, for the reload check (the probe copies it over the original)
    let name = format!("dbbProbe{tag}B1");
    let (path, doubled) = morph(&name, 2.0);
    let new_file = out.join("reload").join(format!("{name}.dsf"));
    write_dson(&new_file, &doubled);
    let said: Vec<Value> = variants.iter().map(|v| v["variant"].clone()).collect();
    write_job(out, &json!({
        "content": slashes(&content), "variants": variants, "duf": slashes(&pose_path), "delta": DELTA, "pose": bones,
        "reload": {"dsf": slashes(&path), "newFile": slashes(&new_file)},
    }));
    println!("{}", json!({"variants": said, "deltas": (0..n).step_by(50).count()}));
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    fn job(dir: &Path) -> Value {
        super::super::read(dir.join("job.json"))
    }

    #[test]
    fn the_skirt_is_a_closed_ring_with_a_uv_seam_and_a_hem() {
        let dir = TempDir::new("xtask-skirt-").unwrap();
        assert_eq!(clothing_probe(dir.path()), 0);
        let job = job(dir.path());
        // 32 segments, 13 rows of vertices, 12 of faces; the UV rows have the seam's column twice
        assert_eq!((&job["vertex_count"], &job["face_count"], &job["uv_count"]), (&json!(416), &json!(384), &json!(429)));
        assert_eq!(job["vertices"][0], json!([0.0, 104.0, 13.5]));
        assert_eq!(job["first_faces"][0], json!([0, 32, 33, 1]));
        let obj = fs::read_to_string(dir.path().join("DbbObjSkirt.obj")).unwrap();
        let of = |kind: &str| obj.lines().filter(|l| l.split(' ').next() == Some(kind)).collect::<Vec<_>>();
        assert_eq!((of("v").len(), of("vt").len(), of("f").len()), (416, 429, 384));
        assert_eq!((of("g"), of("usemtl")), (vec!["g Skirt", "g Hem"], vec!["usemtl Fabric", "usemtl Trim"]));
        // the ring closes on the first vertices, the UVs do not go back to the first column
        assert_eq!(of("f")[31], "f 32/32 64/65 33/66 1/33");
        for file in ["duf", "bare"] {
            let text = fs::read_to_string(job[file].as_str().unwrap()).unwrap();
            assert_eq!((text.contains("Glossy Roughness"), text.contains("Trim")), (file == "duf", true), "{file}");
        }
    }

    #[test]
    fn the_undo_job_has_a_package_with_the_pose_and_one_without() {
        let dir = TempDir::new("xtask-undo-").unwrap();
        assert_eq!(undo(dir.path()), 0);
        let job = job(dir.path());
        let kinds = |package: &str| {
            let read = package::read_package(&path_text(&dir.path().join(package)), true).unwrap();
            let assets = read.manifest.get("assets").unwrap().items().into_owned();
            assets.iter().map(|a| a.get("type").unwrap().py_str()).collect::<Vec<_>>()
        };
        assert_eq!((kinds("pkg"), kinds("pkg-cloth")), (vec!["pose".into(), "clothing".into()], vec!["clothing".to_string()]));
        assert!(Path::new(job["prop"].as_str().unwrap()).is_file());
        assert_eq!((job["bones"].as_array().unwrap().len(), &job["vertex_count"]), (5, &json!(416)));
    }

    #[test]
    fn the_failed_load_job_differs_by_the_morph_daz_refuses() {
        let dir = TempDir::new("xtask-failed-").unwrap();
        assert_eq!(failed_load(dir.path()), 0);
        let job = job(dir.path());
        let names = |package: &str| {
            let read = package::read_package(&path_text(Path::new(job[package].as_str().unwrap()).parent().unwrap()), true).unwrap();
            let assets = read.manifest.get("assets").unwrap().items().into_owned();
            assets.iter().map(|a| a.get("name").unwrap().py_str()).collect::<Vec<_>>()
        };
        let good = ["DbbFailKnown", "DbbFailNew", "DbbFailMap", "DbbFailPose", "DbbFailSkirt"];
        assert_eq!((names("first"), names("good")), (good[..1].to_vec().into_iter().map(String::from).collect(),
            good.map(String::from).to_vec()));
        assert_eq!(names("bad"), [&good[..], &["DbbFailBad"]].concat());
        assert!(Path::new(job["prop"].as_str().unwrap()).is_file() && !Path::new(job["saved"].as_str().unwrap()).exists());
    }

    #[test]
    fn a_job_needs_its_folder() {
        for args in [vec![], vec!["undo"], vec!["undo", "--x"], vec!["load-probe", "p"], vec!["other", "o"]] {
            assert_eq!(main(args.iter().map(|a| a.to_string()).collect()), 2, "{args:?}");
        }
    }
}
