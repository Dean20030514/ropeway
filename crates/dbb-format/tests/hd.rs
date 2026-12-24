// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The binary HD shape file (spec/FORMAT.md "HD shapes", crates/dbb-format/src/hd.rs), rule 19 and the package checks.
//! (was tests/test_hd.py; dbb-synth's samples from common/samples.rs)

mod common;

use common::*;
use dbb_format::num::Num;
use dbb_format::subd::Quads;
use dbb_format::value::Value;
use dbb_format::{Error, Result, hd, join_path, package};
use std::io::Write;
use std::path::PathBuf;

const GROUP: &str = "hd";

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

/// The faces of a Mesh record as `hd.vertex_count(mesh, level)` reads them (crates/dbb-format-py's `subd.quads`):
/// every face up to the first that is not a quad, which is noted
fn quads(faces: &Value) -> Quads {
    let mut out = Vec::new();
    for (j, f) in faces.items().iter().enumerate() {
        let corners = f.items();
        if corners.len() != 4 {
            return Quads { faces: out, bad: Some((j, corners.len())) };
        }
        out.push(std::array::from_fn(|k| corners[k].as_int().expect("an int corner")));
    }
    Quads::new(out)
}

/// `os.path.join(folder, *file.split("/"))`
fn file_path(folder: &str, file: &str) -> String {
    join_path(folder, &file.split('/').collect::<Vec<_>>())
}

/// `hd.read(folder, obj)` as the binding calls it: the file of `obj["hd"]` in `folder`, checked against that record
fn read(folder: &str, obj: &Value) -> Result<Vec<f32>> {
    let rec = get(obj, "hd");
    let file = get(rec, "file").as_str().unwrap();
    hd::read(&file_path(folder, file), file, get(rec, "vertex_count").num().unwrap())
}

// ------------------------------------------------------------------ FileTest

#[test]
fn layout_is_little_endian_float32() {
    let values = [1.0f32, -2.5, 3.25, 0.0, 0.5, 7.0];
    let data = hd::pack(&values).unwrap();
    assert_eq!(Num::Int(data.len() as i64), hd::file_size(Num::Int(2)));
    // struct.unpack("<6f", data)
    assert_eq!(data.len(), 4 * 6);
    let floats: Vec<f32> = data.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    assert_eq!(floats, values);
    assert_eq!(hd::unpack(&data, Num::Int(2)).unwrap(), values);
}

#[test]
fn wrong_size() {
    let r = hd::unpack(&hd::pack(&[0.0; 6]).unwrap(), Num::Int(3));
    assert!(matches!(r, Err(Error::Hd(_))), "{r:?}");
    let r = hd::pack(&[0.0; 4]);
    assert!(matches!(r, Err(Error::Hd(_))), "{r:?}");
}

#[test]
fn vertex_count_follows_the_levels() {
    let fig = sample(GROUP, "cube_figure()");
    let mesh = get(&fig, "mesh");
    let (nv, faces) = (get(mesh, "vertex_count").num().unwrap(), quads(get(mesh, "faces")));
    let counts: Vec<Num> = [1, 2].iter().map(|&n| hd::vertex_count(nv, &faces, n).unwrap()).collect();
    assert!(matches!(counts[..], [Num::Int(42), Num::Int(162)]), "{counts:?}");
}

// test_cube_points_lie_on_the_faces_except_the_bump checks synth.cube_hd_points only (a synth test)

// ------------------------------------------------------------------ RuleTest

/// setUp: synth.cube_figure_package(hd_level=2) as a root {"manifest", "objects"}
fn rule_root() -> Value {
    sample(GROUP, "cube_figure_package(hd_level=2)")
}

/// `self.errors(objects)`: schema.validate_package_data(self.manifest, objects) (strict, its default)
fn errors(root: &Value) -> Vec<String> {
    validate_root(root, true)
}

#[test]
fn valid() {
    assert_eq!(errors(&rule_root()), Vec::<String>::new());
}

#[test]
fn rule_19() {
    let root = rule_root();
    let broken = |change: &dyn Fn(&mut Value)| {
        let mut r = root.clone();
        change(at(&mut r, "objects/CubeFigure"));
        errors(&r).join(" ")
    };
    assert_in("must be 'hd/CubeFigure.bin'", &broken(&|o| set(o, "hd/file", Value::str("hd/Other.bin"))));
    assert_in("outside 1..4", &broken(&|o| set(o, "hd/level", Value::Int(5))));
    assert_in("outside 1..4", &broken(&|o| set(o, "hd/level", Value::Int(0))));
    assert_in("level 2 of this mesh has 162", &broken(&|o| set(o, "hd/vertex_count", Value::Int(161))));
    let triangle = |o: &mut Value| {
        list(o, "mesh/faces/0").truncate(3);
        list(o, "mesh/uv_sets/0/face_indices/0").truncate(3);
    };
    assert_in("only quad meshes", &broken(&triangle));
    let mut hat = root.clone();
    set(&mut hat, "objects/Hat/hd", j(r#"{"file": "hd/Hat.bin", "level": 1, "vertex_count": 26}"#));
    assert_eq!(errors(&hat), Vec::<String>::new()); // props may have one too
    let mut shell = sample(GROUP, "cube_figure_package(shell=True)");
    set(&mut shell, "objects/CubePaint/hd", j(r#"{"file": "hd/CubePaint.bin", "level": 1, "vertex_count": 1}"#));
    assert_in("not a shell or strands", &errors(&shell).join(" "));
}

// ------------------------------------------------------------------ PackageTest

/// setUp: the package of synth.cube_figure_package(hd_level=2) written into a temporary folder (removed when dropped)
struct Pkg {
    tmp: PathBuf,
    root: Value,
}

impl Pkg {
    fn new(test: &str) -> Pkg {
        let tmp = std::env::temp_dir().join(format!("dbb-format-hd-{}-{test}", std::process::id()));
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

    /// `synth.write_cube_hd(self.dir, self.objects)`: hd.write of the figure's HD record with synth's points
    /// (`synth.cube_hd_points(level)`, through array('f')); the file's path
    fn write_cube_hd(&self) -> String {
        let path = file_path(self.dir(), get(&self.root, "objects/CubeFigure/hd/file").as_str().unwrap());
        let points: Vec<f32> =
            sample(GROUP, "cube_hd_points(level)").items().iter().map(|x| x.num().unwrap().f() as f32).collect();
        hd::write(&path, &points).unwrap();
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
    t.write_cube_hd();
    let pkg = package::read_package(t.dir(), true).unwrap();
    let pts = read(t.dir(), pkg.objects.get("CubeFigure").unwrap()).unwrap();
    assert_eq!(pts.len(), 3 * 162);
}

#[test]
fn missing_or_truncated_file() {
    let t = Pkg::new("missing_or_truncated_file");
    assert_in("hd/CubeFigure.bin is missing", &package_error(package::read_package(t.dir(), false)));
    let path = t.write_cube_hd();
    let size = std::fs::metadata(&path).unwrap().len();
    std::fs::OpenOptions::new().write(true).open(&path).unwrap().set_len(size - 12).unwrap();
    assert_in("expected 1944", &package_error(package::read_package(t.dir(), false)));
}

#[test]
fn reader_refuses_non_finite() {
    let t = Pkg::new("reader_refuses_non_finite");
    let path = t.write_cube_hd();
    std::fs::OpenOptions::new().write(true).open(&path).unwrap().write_all(&f32::NAN.to_le_bytes()).unwrap();
    let r = read(t.dir(), get(&t.root, "objects/CubeFigure"));
    assert!(matches!(r, Err(Error::Hd(_))), "{r:?}");
}
