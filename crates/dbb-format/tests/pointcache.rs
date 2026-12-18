// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The PC2 vertex cache (format/SPEC.md "Vertex caches", crates/dbb-format/src/pointcache.rs), rule 23 and the package
//! checks (plan item 10.3). (was tests/test_pointcache.py; synth's samples from tests/fixture_pointcache.py)

mod common;

use common::*;
use dbb_format::num::{self, Num};
use dbb_format::pointcache as P;
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, axes, join_path, package};
use std::io::{Seek, SeekFrom, Write};
use std::path::PathBuf;

const GROUP: &str = "pointcache";

// ------------------------------------------------------------------ helpers

/// assertIn(part, text)
#[track_caller]
fn assert_in(part: &str, text: &str) {
    assert!(text.contains(part), "{part:?} not in {text:?}");
}

/// `str()` of the PackageError `r` is
#[track_caller]
fn package_error<T>(r: Result<T>) -> String {
    match r {
        Err(e @ Error::Package { .. }) => e.to_string(),
        Err(e) => panic!("expected a PackageError, got {e:?}"),
        Ok(_) => panic!("no PackageError raised"),
    }
}

#[track_caller]
fn cache_error<T: std::fmt::Debug>(r: Result<T>, what: &str) {
    assert!(matches!(r, Err(Error::Cache(_))), "{what}: {r:?}");
}

/// Python's `round(x, n)` of a float
fn py_round(x: f64, n: usize) -> f64 {
    num::fixed(x, n).parse().unwrap()
}

/// `struct.unpack("<i", data[at:at + 4])[0]`
fn i32_at(data: &[u8], at: usize) -> i32 {
    i32::from_le_bytes(data[at..at + 4].try_into().unwrap())
}

/// `struct.unpack("<f", data[at:at + 4])[0]`
fn f32_at(data: &[u8], at: usize) -> f32 {
    f32::from_le_bytes(data[at..at + 4].try_into().unwrap())
}

fn doubles(v: &Value) -> Vec<f64> {
    v.items().iter().map(|x| x.num().expect("a number").f()).collect()
}

/// synth.ANIM_FRAMES
fn anim_frames() -> i64 {
    sample(GROUP, "ANIM_FRAMES").as_int().unwrap()
}

/// `os.path.join(folder, *file.split("/"))`
fn file_path(folder: &str, file: &str) -> String {
    join_path(folder, &file.split('/').collect::<Vec<_>>())
}

/// `pointcache.read(folder, obj)` as the binding calls it: the file of `obj["cache"]` in `folder`, checked against that
/// record
fn read(folder: &str, obj: &Value) -> Result<Vec<f32>> {
    let rec = get(obj, "cache");
    let file = get(rec, "file").as_str().unwrap();
    let (n, frames) = (get(rec, "vertex_count").num().unwrap(), get(rec, "frame_count").num().unwrap());
    P::read(&file_path(folder, file), file, n, frames)
}

// ------------------------------------------------------------------ FileTest

#[test]
fn layout_is_pc2() {
    // what Blender's Mesh Cache modifier reads (MOD_meshcache_pc2.cc PC2Head): 'POINTCACHE2\0', int version,
    // int vertex count, float start, float sampling, int frame count, then the frames
    let values = [1.0f32, -2.5, 3.25, 0.0, 0.5, 7.0];
    let data = P::pack(&values, 1, 2, 5.0).unwrap();
    assert_eq!(Num::Int(data.len() as i64), P::file_size(Num::Int(1), Num::Int(2)));
    assert_eq!(data.len(), 32 + 24);
    assert_eq!(&data[..12], b"POINTCACHE2\x00");
    // struct.unpack("<iiffi", data[12:32])
    let head = (i32_at(&data, 12), i32_at(&data, 16), f32_at(&data, 20), f32_at(&data, 24), i32_at(&data, 28));
    assert_eq!(head, (1, 1, 5.0, 1.0, 2));
    // struct.unpack("<6f", data[32:])
    assert_eq!(data[32..].len(), 4 * 6);
    let frames: Vec<f32> = (0..6).map(|k| f32_at(&data, 32 + 4 * k)).collect();
    assert_eq!(frames, values);
    assert_eq!(P::unpack(&data, Num::Int(1), Num::Int(2)).unwrap(), values);
    assert_eq!(P::read_header(&data).unwrap(), (1, 2, 5.0, 1.0));
}

#[test]
fn refuses_what_does_not_match() {
    let data = P::pack(&[0.0; 12], 2, 2, 0.0).unwrap();
    cache_error(P::unpack(&data, Num::Int(2), Num::Int(3)), "counts other than the record's");
    cache_error(P::unpack(&data[..data.len() - 4], Num::Int(2), Num::Int(2)), "short");
    let other = [b"POINTCACHE3\x00".as_slice(), &data[12..]].concat();
    cache_error(P::unpack(&other, Num::Int(2), Num::Int(2)), "POINTCACHE3");
    let v2 = [&data[..12], &2i32.to_le_bytes(), &data[16..]].concat();
    cache_error(P::unpack(&v2, Num::Int(2), Num::Int(2)), "version 2");
    cache_error(P::read_header(&data[..20]), "a 20-byte header");
    cache_error(P::pack(&[0.0; 9], 2, 2, 0.0), "9 coordinates for 2 x 2");
}

#[test]
fn blender_frame() {
    // Daz (x, y, z) cm is Blender (x, -z, y) / 100, the importer's rule for Mesh.vertices (axes.point_to_blender)
    let daz = [10.0, 20.0, 30.0, -1.5, 2.25, -4.0];
    let out = P::from_daz(&daz).unwrap();
    for i in 0..2 {
        let want = axes::point_to_blender(f([daz[3 * i], daz[3 * i + 1], daz[3 * i + 2]]));
        let got: Vec<f64> = out[3 * i..3 * i + 3].iter().map(|&v| py_round(f64::from(v), 6)).collect();
        let want: Vec<f64> = want.iter().map(|v| py_round(v.f(), 6)).collect();
        assert_eq!(got, want, "point {i}");
    }
    let back = P::to_daz(&out.iter().map(|&v| f64::from(v)).collect::<Vec<_>>()).unwrap();
    assert_eq!(back.iter().map(|&v| py_round(v, 4)).collect::<Vec<_>>(), daz);
}

// test_cube_cache_moves_with_the_figure checks synth's simulated cache only (a synth test)

// ------------------------------------------------------------------ RuleTest

/// setUp: synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True)) as a root
/// {"manifest", "objects"}
fn rule_root() -> Value {
    sample(GROUP, "add_cube_cache(cube_figure_package(sliders, animated))")
}

/// `self.errors(objects, manifest)`: " ".join(schema.validate_package_data(manifest, objects)) (strict, its default)
fn errors(root: &Value) -> String {
    validate_root(root, true).join(" ")
}

/// The errors of a copy of `root` whose figure is changed by `change` and whose manifest by `manifest_change`
fn broken(root: &Value, change: impl Fn(&mut Value), manifest_change: impl Fn(&mut Value)) -> String {
    let mut r = root.clone();
    change(at(&mut r, "objects/CubeFigure"));
    manifest_change(at(&mut r, "manifest"));
    errors(&r)
}

#[test]
fn valid() {
    let root = rule_root();
    assert_eq!(errors(&root), "");
    let want = j(&format!(
        r#"{{"file": "cache/CubeFigure.pc2", "vertex_count": 12, "frame_count": {}}}"#,
        anim_frames()
    ));
    let cache = get(&root, "objects/CubeFigure/cache");
    assert!(cache.py_eq(&want), "{}", cache.repr());
}

#[test]
fn rule_23() {
    let root = rule_root();
    let frames = anim_frames();
    let same = |_: &mut Value| {};
    let e = broken(&root, |o| set(o, "cache/file", Value::str("cache/Other.pc2")), same);
    assert_in("must be 'cache/CubeFigure.pc2'", &e);
    let e = broken(&root, |o| set(o, "cache/vertex_count", Value::Int(7)), same);
    assert_in("vertex_count: 7, the mesh has 12", &e);
    assert_in("needs at least one frame", &broken(&root, |o| set(o, "cache/frame_count", Value::Int(0)), same));
    let e = broken(&root, |o| set(o, "cache/frame_count", Value::Int(12)), same);
    assert_in(&format!("12 for {frames} frames"), &e);
    let no_timeline = |m: &mut Value| {
        remove(m, "timeline");
    };
    assert_in("the manifest has no timeline", &broken(&root, same, no_timeline));
    assert_in("expected integer", &broken(&root, |o| set(o, "cache/frame_count", Value::Float(1.5)), same));
    let mut hair = sample(GROUP, "cube_figure_package(hair, sliders, animated)");
    let cache = j(r#"{"file": "cache/CubeHair.pc2", "vertex_count": 0, "frame_count": 13}"#);
    set(&mut hair, "objects/CubeHair/cache", cache);
    assert_in("not a shell or strands", &errors(&hair));
    // a prop may have one too; null is the same as none
    let mut hat = root.clone();
    let mut cache = Dict::new();
    cache.insert("file", Value::str("cache/Hat.pc2"));
    cache.insert("vertex_count", get(&hat, "objects/Hat/mesh/vertex_count").clone());
    cache.insert("frame_count", Value::Int(frames));
    set(&mut hat, "objects/Hat/cache", Value::Dict(cache));
    assert_eq!(errors(&hat), "");
    let mut none = root.clone();
    set(&mut none, "objects/CubeFigure/cache", Value::Null);
    assert_eq!(errors(&none), "");
}

#[test]
fn only_daz_to_blender() {
    let mut root = rule_root();
    set(&mut root, "manifest/direction", Value::str("blender_to_daz"));
    set(&mut root, "manifest/generator/app", Value::str("Blender"));
    set(&mut root, "manifest/generator/app_version", Value::str("5.2.5"));
    set(&mut root, "manifest/assets", sample(GROUP, "blender_to_daz_manifest()[assets]"));
    assert_in("only a daz_to_blender package carries vertex caches", &errors(&root));
}

// ------------------------------------------------------------------ PackageTest

/// setUp: the package of the RuleTest root written into a temporary folder (removed when dropped)
struct Pkg {
    tmp: PathBuf,
    root: Value,
}

impl Pkg {
    fn new(test: &str) -> Pkg {
        let tmp = std::env::temp_dir().join(format!("dbb-format-pointcache-{}-{test}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();
        let t = Pkg { tmp, root: rule_root() };
        let objects = get(&t.root, "objects").as_dict().unwrap().clone();
        package::write_package(t.dir(), get(&t.root, "manifest"), objects, true).unwrap();
        t
    }

    fn dir(&self) -> &str {
        self.tmp.to_str().expect("a UTF-8 temporary folder")
    }

    /// `synth.write_cube_cache(self.dir, self.manifest, self.objects)`: pointcache.write of the figure's cache record
    /// with `synth.cube_cache_points(timeline)` (pointcache.from_daz of synth's Daz-space points, frame after frame)
    /// from the timeline's start frame; the file's path
    fn write_cube_cache(&self) -> String {
        let rec = get(&self.root, "objects/CubeFigure/cache");
        let path = file_path(self.dir(), get(rec, "file").as_str().unwrap());
        let points = P::from_daz(&doubles(&sample(GROUP, "cube_cache_points(timeline) in Daz space"))).unwrap();
        let (n, frames) = (get(rec, "vertex_count").as_int().unwrap(), get(rec, "frame_count").as_int().unwrap());
        let start = get(&self.root, "manifest/timeline/start_frame").num().unwrap().f();
        P::write(&path, &points, n, frames, start).unwrap();
        path
    }
}

impl Drop for Pkg {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.tmp);
    }
}

#[test]
fn read_back() {
    let t = Pkg::new("read_back");
    t.write_cube_cache();
    let pkg = package::read_package(t.dir(), true).unwrap();
    let pts = read(t.dir(), pkg.objects.get("CubeFigure").unwrap()).unwrap();
    let frames = anim_frames() as usize;
    assert_eq!(pts.len(), 3 * 12 * frames);
    // last = synth.ANIM_START + synth.ANIM_FRAMES - 1
    let want = sample(GROUP, "cube_cache_object_points(ANIM_START + ANIM_FRAMES - 1)");
    let got = P::to_daz(&pts[3 * 12 * (frames - 1)..].iter().map(|&x| f64::from(x)).collect::<Vec<_>>()).unwrap();
    let worst = (0..12)
        .flat_map(|i| (0..3).map(move |k| (i, k)))
        .map(|(i, k)| (got[3 * i + k] - get(&want, &format!("{i}/{k}")).num().unwrap().f()).abs())
        .fold(f64::NEG_INFINITY, f64::max);
    assert!(worst < 1e-5, "{worst}");
}

#[test]
fn missing_truncated_or_other_file() {
    let t = Pkg::new("missing_truncated_or_other_file");
    let frames = anim_frames();
    assert_in("cache/CubeFigure.pc2 is missing", &package_error(package::read_package(t.dir(), false)));
    let path = t.write_cube_cache();
    let size = std::fs::metadata(&path).unwrap().len();
    std::fs::OpenOptions::new().write(true).open(&path).unwrap().set_len(size - 12).unwrap();
    let e = package_error(package::read_package(t.dir(), false));
    assert_in(&format!("expected {}", 32 + 12 * 12 * frames), &e);
    // a cache of another object: its counts in the header
    std::fs::write(&path, P::pack(&vec![0.0; 3 * 13 * frames as usize], 13, frames, 0.0).unwrap()).unwrap();
    assert_in("the header has 13 vertices", &package_error(package::read_package(t.dir(), false)));
}

#[test]
fn reader_refuses_non_finite() {
    let t = Pkg::new("reader_refuses_non_finite");
    let path = t.write_cube_cache();
    let mut f = std::fs::OpenOptions::new().write(true).open(&path).unwrap();
    f.seek(SeekFrom::Start(40)).unwrap();
    f.write_all(&f32::INFINITY.to_le_bytes()).unwrap();
    drop(f);
    cache_error(read(t.dir(), get(&t.root, "objects/CubeFigure")), "an infinite coordinate");
}
