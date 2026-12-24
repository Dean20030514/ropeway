// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Array files: the large arrays of an Object in objects/<id>.bin (spec/FORMAT.md "Array files"; plan item 15.3).
//! (was tests/test_arrays.py; dbb-synth's samples from common/samples.rs)

mod common;

use common::*;
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, arrays, json, package};
use std::io::{Seek, SeekFrom, Write};
use std::path::PathBuf;

const GROUP: &str = "arrays";

// ------------------------------------------------------------------ helpers

/// `obj` as a reader gets it back from an array file.
#[track_caller]
fn stored(obj: &Value) -> Value {
    let (rec, data) = arrays::encode(obj.clone()).expect("encode");
    let mut errors = Vec::new();
    let mut out = rec.clone();
    arrays::decode(&mut out, &data, "x", &mut errors, false);
    assert!(errors.is_empty(), "{errors:?}");
    out
}

/// `array.array("f", [x])[0]`
fn as_f32(x: f64) -> f64 {
    f64::from(x as f32)
}

fn floats(xs: &[f64]) -> Value {
    Value::List(xs.iter().map(|&x| Value::Float(x)).collect())
}

/// `v` with every array read from an array file as the lists the Python reader made of it (so that paths reach into
/// it)
fn lists(v: &Value) -> Value {
    match v {
        Value::Arr(a) => Value::List(a.to_lists()),
        Value::List(l) => Value::List(l.iter().map(lists).collect()),
        Value::Dict(d) => Value::Dict(Dict(d.iter().map(|(k, v)| (k.to_string(), lists(v))).collect())),
        other => other.clone(),
    }
}

/// assertIn(part, text)
#[track_caller]
fn assert_in(part: &str, text: &str) {
    assert!(text.contains(part), "{part:?} not in {text:?}");
}

/// `struct.unpack_from("<{n}I", data, at)`
fn u32s(data: &[u8], at: usize, n: usize) -> Vec<u32> {
    data[at..at + 4 * n].chunks_exact(4).map(|b| u32::from_le_bytes(b.try_into().unwrap())).collect()
}

/// `struct.unpack_from("<{n}f", data, at)`
fn f32s(data: &[u8], at: usize, n: usize) -> Vec<f32> {
    data[at..at + 4 * n].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect()
}

/// `struct.unpack_from("<{n}d", data, at)`
fn f64s(data: &[u8], at: usize, n: usize) -> Vec<f64> {
    data[at..at + 8 * n].chunks_exact(8).map(|b| f64::from_le_bytes(b.try_into().unwrap())).collect()
}

/// `block["offset"]` of a Block
#[track_caller]
fn offset(block: &Value) -> usize {
    get(block, "offset").as_int().expect("an int offset") as usize
}

/// `block["count"]` of a Block
#[track_caller]
fn count(block: &Value) -> i64 {
    get(block, "count").as_int().expect("an int count")
}

// ------------------------------------------------------------------ RoundTripTest

/// Synthetic data uses float32 values where the file stores float32, so tests compare it with what they read.
#[test]
fn synth_objects_are_stored_exactly() {
    let samples = sample(GROUP, "stored");
    for (name, objects) in samples.as_dict().unwrap().iter() {
        for (oid, obj) in objects.as_dict().unwrap().iter() {
            assert!(stored(obj).py_eq(obj), "{name}: {oid}");
        }
    }
}

#[test]
fn values_and_shapes() {
    let mut obj = get(&sample(GROUP, "cube_figure_package()"), "objects/CubeFigure").clone();
    set(&mut obj, "mesh/vertices/0", floats(&[0.1, 1.0 / 3.0, -2e-7])); // float64 kept as they are
    list(&mut obj, "mesh/faces/0").truncate(3); // a triangle among quads
    list(&mut obj, "mesh/uv_sets/0/face_indices/0").truncate(3);
    set(&mut obj, "mesh/uv_sets/0/coords/1", floats(&[0.1, 0.7]));
    let bone = get(&obj, "skin/weights").as_dict().unwrap().keys().next().unwrap().to_string();
    set(dict(&mut obj, "skin/weights").get_mut(&bone).unwrap(), "0/1", Value::Float(0.3));
    let delta = list(&mut obj, "morphs/0/deltas/0");
    delta.truncate(1);
    delta.extend([Value::Float(0.1), Value::Float(-1e-3), Value::Float(2.5)]);
    let mut empty = get(&obj, "morphs/0").clone();
    set(&mut empty, "name", Value::str("Empty"));
    set(&mut empty, "deltas", Value::List(Vec::new()));
    list(&mut obj, "morphs").push(empty);
    let out = lists(&stored(&obj));
    let v0 = get(&out, "mesh/vertices/0");
    assert!(v0.py_eq(&floats(&[0.1, 1.0 / 3.0, -2e-7])), "{}", v0.repr());
    let lens = |faces: &Value| faces.items().iter().map(Value::len).collect::<Vec<_>>();
    assert_eq!(lens(get(&out, "mesh/faces")), lens(get(&obj, "mesh/faces")));
    assert!(get(&out, "mesh/faces").py_eq(get(&obj, "mesh/faces")));
    assert!(get(&out, "mesh/uv_sets/0/face_indices").py_eq(get(&obj, "mesh/uv_sets/0/face_indices")));
    assert!(get(&out, "mesh/uv_sets/0/coords/1").py_eq(&floats(&[as_f32(0.1), as_f32(0.7)])));
    let weights = get(&out, "skin/weights").get(&bone).unwrap();
    assert!(get(weights, "0/1").py_eq(&Value::Float(as_f32(0.3))), "{}", get(weights, "0/1").repr());
    let want = Value::List(vec![
        get(&obj, "morphs/0/deltas/0/0").clone(),
        Value::Float(as_f32(0.1)),
        Value::Float(as_f32(-1e-3)),
        Value::Float(2.5),
    ]);
    assert!(get(&out, "morphs/0/deltas/0").py_eq(&want), "{}", get(&out, "morphs/0/deltas/0").repr());
    assert!(get(&out, "morphs/-1/deltas").py_eq(&Value::List(Vec::new())));
    // type(...) is int / float: the lists the reader makes hold ints for indices, floats for coordinates
    assert!(matches!(get(&out, "mesh/faces/0/0"), Value::Int(_)));
    assert!(matches!(get(&out, "morphs/0/deltas/0/0"), Value::Int(_)));
    assert!(matches!(get(&out, "mesh/vertices/0/0"), Value::Float(_)));
}

/// The bytes are what spec/FORMAT.md "Array files" says (the Daz writer is read by the same reader).
#[test]
fn layout() {
    let obj = j(r#"{"mesh": {"vertices": [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], "faces": [[0, 1, 0], [1, 0, 1, 0]],
                    "face_group_indices": [0, 7], "face_materials": [1, 2],
                    "uv_sets": [{"name": "UV", "coords": [[0.5, 0.25]], "face_indices": [[0, 0, 0], [0, 0, 0, 0]]}]},
           "skin": {"method": "linear", "weights": {"b": [[1, 0.5]]}},
           "morphs": [{"name": "M", "deltas": [[1, 0.5, -1.0, 2.0]]}]}"#);
    let (rec, data) = arrays::encode(obj).unwrap();
    let mesh = get(&rec, "mesh");
    assert!(get(mesh, "vertices").py_eq(&j(r#"{"offset": 0, "count": 2}"#)), "{}", get(mesh, "vertices").repr());
    assert_eq!(f64s(&data, 0, 6), [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]);
    assert!(get(mesh, "faces").py_eq(&j(r#"{"offset": 48, "count": 2}"#)), "{}", get(mesh, "faces").repr());
    assert_eq!(u32s(&data, 48, 2 + 7), [3, 4, 0, 1, 0, 1, 0, 1, 0]);
    assert_eq!(u32s(&data, offset(get(mesh, "face_group_indices")), 2), [0, 7]);
    assert_eq!(u32s(&data, offset(get(mesh, "face_materials")), 2), [1, 2]);
    let uv = get(mesh, "uv_sets/0");
    assert_eq!(count(get(uv, "coords")), 1);
    assert_eq!(f32s(&data, offset(get(uv, "coords")), 2), [0.5, 0.25]);
    assert_eq!(count(get(uv, "face_indices")), 2);
    assert_eq!(u32s(&data, offset(get(uv, "face_indices")), 7), [0; 7]);
    let w = get(&rec, "skin/weights/b");
    assert_eq!((count(w), u32s(&data, offset(w), 1)[0], f32s(&data, offset(w) + 4, 1)[0]), (1, 1, 0.5));
    let d = get(&rec, "morphs/0/deltas");
    assert_eq!((count(d), u32s(&data, offset(d), 1)[0], f32s(&data, offset(d) + 4, 3)), (1, 1, vec![0.5, -1.0, 2.0]));
    assert_eq!(data.len(), offset(d) + 16);
    // every Block starts at a multiple of 4 and the vertices at a multiple of 8, wherever they are
    let blocks = [
        get(mesh, "faces"),
        get(mesh, "face_group_indices"),
        get(mesh, "face_materials"),
        get(uv, "coords"),
        get(uv, "face_indices"),
        w,
        d,
    ];
    assert!(blocks.iter().all(|b| offset(b) % 4 == 0));
    let text = json::dumps(&rec, false).unwrap();
    assert!(json::loads(&text, &|c| c.to_string()).unwrap().py_eq(&rec), "{text}");
}

// ------------------------------------------------------------------ ReadTest

/// setUp: the package of synth.cube_figure_package() written into a temporary folder (removed when dropped)
struct Read {
    tmp: PathBuf,
    dir: String,
    root: Value,
    json: String,
    bin: String,
}

impl Read {
    fn new(test: &str) -> Read {
        let tmp = std::env::temp_dir().join(format!("dbb-format-arrays-{}-{test}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();
        let dir = tmp.join("pkg").to_str().expect("a UTF-8 temporary folder").to_string();
        let sep = std::path::MAIN_SEPARATOR;
        let t = Read {
            json: format!("{dir}{sep}objects{sep}CubeFigure.json"),
            bin: format!("{dir}{sep}objects{sep}CubeFigure.bin"),
            tmp,
            dir,
            root: sample(GROUP, "cube_figure_package()"),
        };
        t.write();
        t
    }

    fn objects(&self) -> Dict {
        get(&self.root, "objects").as_dict().unwrap().clone()
    }

    /// package.write_package(self.dir, self.manifest, self.objects)
    fn write(&self) {
        package::write_package(&self.dir, get(&self.root, "manifest"), self.objects(), true).unwrap();
    }

    /// The figure's JSON file changed by `change`, written back; the record as changed
    fn edit(&self, change: impl FnOnce(&mut Value)) -> Value {
        let mut rec = package::load_json(&self.json).unwrap();
        change(&mut rec);
        std::fs::write(&self.json, json::dumps(&rec, false).unwrap()).unwrap();
        rec
    }

    /// `bytes` written over the figure's array file at `offset`
    fn edit_bin(&self, offset: usize, bytes: &[u8]) {
        let mut f = std::fs::OpenOptions::new().write(true).open(&self.bin).unwrap();
        f.seek(SeekFrom::Start(offset as u64)).unwrap();
        f.write_all(bytes).unwrap();
    }

    /// `str()` of the PackageError read_package raises
    #[track_caller]
    fn problem(&self, strict: bool) -> String {
        match package::read_package(&self.dir, strict) {
            Err(e @ Error::Package { .. }) => e.to_string(),
            Err(e) => panic!("expected a PackageError, got {e:?}"),
            Ok(_) => panic!("read_package raised no PackageError"),
        }
    }
}

impl Drop for Read {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.tmp);
    }
}

#[test]
fn reads_back() {
    let t = Read::new("reads_back");
    let pkg = package::read_package(&t.dir, true).unwrap();
    assert!(Value::Dict(pkg.objects).py_eq(get(&t.root, "objects")));
    let hat = package::read_object(&t.dir, "Hat", None, false).unwrap();
    assert!(hat.py_eq(get(&t.root, "objects/Hat")));
}

#[test]
fn inline_array_refused() {
    let t = Read::new("inline_array_refused");
    let vertices = get(&t.root, "objects/CubeFigure/mesh/vertices").clone();
    t.edit(|r| set(r, "mesh/vertices", vertices));
    assert_in(
        "objects/CubeFigure.mesh.vertices: expected a Block (the array lives in the array file), found an array",
        &t.problem(false),
    );
}

#[test]
fn block_fields() {
    let t = Read::new("block_fields");
    let cases: [(fn(&mut Value), &str); 7] = [
        (
            |r| {
                remove(r, "mesh/faces/count");
            },
            "objects/CubeFigure.mesh.faces.count: missing",
        ),
        (|r| set(r, "mesh/faces/offset", Value::str("8")), "mesh.faces.offset: expected integer"),
        (|r| set(r, "morphs/0/deltas/count", Value::Int(-1)), "must not be negative"),
        (
            |r| {
                let o = get(r, "mesh/face_materials/offset").as_int().unwrap();
                set(r, "mesh/face_materials/offset", Value::Int(o + 2));
            },
            "mesh.face_materials: offset",
        ),
        (|r| set(r, "mesh/vertices/offset", Value::Int(4)), "mesh.vertices: offset 4 is not a multiple of 8"),
        (|r| set(r, "skin/weights/upper/count", Value::Int(10i64.pow(6))), "run past the end of the array file"),
        (|r| set(r, "mesh/uv_sets/0/face_indices/count", Value::Int(1)), "face_indices: count 1, but mesh.faces has"),
    ];
    for (change, message) in cases {
        t.write();
        t.edit(change);
        let problem = t.problem(false);
        assert!(problem.contains(message), "subTest {message:?}: not in {problem:?}");
    }
}

#[test]
fn unknown_block_field_only_strict() {
    let t = Read::new("unknown_block_field_only_strict");
    t.edit(|r| dict(r, "mesh/vertices").insert("dtype", Value::str("f8")));
    package::read_package(&t.dir, false).unwrap();
    assert_in("mesh.vertices.dtype: unknown field", &t.problem(true));
}

#[test]
fn corner_counts_past_the_end() {
    let t = Read::new("corner_counts_past_the_end");
    let rec = t.edit(|_| {});
    t.edit_bin(offset(get(&rec, "mesh/faces")), &10u32.pow(6).to_le_bytes());
    assert_in("objects/CubeFigure.mesh.faces: ", &t.problem(false));
    assert_in("run past the end", &t.problem(false));
}

#[test]
fn values_are_validated() {
    let t = Read::new("values_are_validated");
    let rec = t.edit(|_| {});
    t.edit_bin(0, &f64::NAN.to_le_bytes());
    assert_in("objects/CubeFigure.mesh.vertices[0]: expected vec3", &t.problem(false));
    t.write();
    let w = get(&rec, "skin/weights/upper");
    t.edit_bin(offset(w) + 4 * count(w) as usize, &1.5f32.to_le_bytes());
    assert_in("objects/CubeFigure.skin.weights['upper'][0]: expected weight", &t.problem(false));
    t.write();
    t.edit_bin(offset(get(&rec, "morphs/0/deltas")), &999u32.to_le_bytes());
    assert_in("morphs[0].deltas: vertex index out of range", &t.problem(false));
}

#[test]
fn missing_array_file() {
    let t = Read::new("missing_array_file");
    std::fs::remove_file(&t.bin).unwrap();
    assert_in("objects/CubeFigure.bin is missing", &t.problem(false));
}

#[test]
fn read_object_raises_on_a_bad_block() {
    let t = Read::new("read_object_raises_on_a_bad_block");
    t.edit(|r| set(r, "mesh/faces/count", Value::Int(10i64.pow(6))));
    match package::read_object(&t.dir, "CubeFigure", None, false) {
        Err(e @ Error::Package { .. }) => assert_in("invalid array file objects/CubeFigure.bin", &e.to_string()),
        Err(e) => panic!("expected a PackageError, got {e:?}"),
        Ok(_) => panic!("read_object raised no PackageError"),
    }
}
