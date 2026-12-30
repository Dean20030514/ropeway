// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Reading and writing package folders.
//!
//! dbb-synth's samples come from `common/samples.rs`. Files the Python test wrote with `json.dump` in
//! text mode are written here as it wrote them ([`py_json_dumps`], [`write_text`]).

mod common;
use common::*;

use dbb_format::num::{self, Num};
use dbb_format::package as P;
use dbb_format::strands::{self as S, Strands};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, join_path, json, text};
use std::collections::BTreeSet;
use std::sync::atomic::{AtomicUsize, Ordering};

/// A temporary folder, removed when dropped (`tempfile.TemporaryDirectory`)
struct Tmp(String);

impl Tmp {
    fn new(test: &str) -> Tmp {
        static N: AtomicUsize = AtomicUsize::new(0);
        let name = format!("dbb-package-{test}-{}-{}", std::process::id(), N.fetch_add(1, Ordering::Relaxed));
        let path = std::env::temp_dir().join(name);
        std::fs::create_dir_all(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        Tmp(path.to_str().expect("a UTF-8 temporary folder").to_string())
    }

    /// `os.path.join(tmp.name, *parts)`
    fn join(&self, parts: &[&str]) -> String {
        join_path(&self.0, parts)
    }
}

impl Drop for Tmp {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// PackageTest.setUp: a temporary folder and `self.dir`, its "pkg" (not made)
fn set_up(test: &str) -> (Tmp, String) {
    let tmp = Tmp::new(test);
    let dir = tmp.join(&["pkg"]);
    (tmp, dir)
}

/// `root["objects"]` (id -> Object) of a sample {"manifest", "objects"}
fn objects(root: &Value) -> Dict {
    get(root, "objects").as_dict().expect("objects: a dict").clone()
}

/// `package.write_package(folder, manifest, objects)` (strict, as its default)
fn write_root(folder: &str, root: &Value) -> dbb_format::Result<()> {
    P::write_package(folder, get(root, "manifest"), objects(root), true)
}

/// PackageTest.write_sample: synth.cube_figure_package() written into `dir`
fn write_sample(dir: &str) -> Value {
    let root = sample("package", "cube");
    write_root(dir, &root).unwrap_or_else(|e| panic!("{e}"));
    root
}

/// The text of the PackageError a call raised (`str(cm.exception)` of `assertRaises(PackageError)`)
#[track_caller]
fn package_error<T>(r: dbb_format::Result<T>) -> String {
    match r {
        Err(e @ Error::Package { .. }) => e.to_string(),
        Err(e) => panic!("expected a PackageError, got {e:?}"),
        Ok(_) => panic!("PackageError not raised"),
    }
}

/// Where `a == b` (Python's) fails, for messages: None when equal
fn difference(a: &Value, b: &Value, path: &str) -> Option<String> {
    if a.py_eq(b) {
        return None;
    }
    match (a, b) {
        (Value::Dict(x), Value::Dict(y)) => {
            for (k, v) in x.iter() {
                match y.get(k) {
                    None => return Some(format!("{path}/{k}: only in the first")),
                    Some(w) => {
                        if let Some(d) = difference(v, w, &format!("{path}/{k}")) {
                            return Some(d);
                        }
                    }
                }
            }
            Some(match y.keys().find(|k| !x.contains(k)) {
                Some(k) => format!("{path}/{k}: only in the second"),
                None => path.to_string(),
            })
        }
        (Value::List(_) | Value::Arr(_), Value::List(_) | Value::Arr(_)) => {
            let (x, y) = (a.items(), b.items());
            if x.len() != y.len() {
                return Some(format!("{path}: {} vs {} items", x.len(), y.len()));
            }
            for (i, (v, w)) in x.iter().zip(y.iter()).enumerate() {
                if let Some(d) = difference(v, w, &format!("{path}/{i}")) {
                    return Some(d);
                }
            }
            Some(path.to_string())
        }
        _ => Some(format!("{path}: {} vs {}", a.repr(), b.repr())),
    }
}

/// `assertEqual(got, want)` of records
#[track_caller]
fn assert_same(got: &Value, want: &Value, what: &str) {
    if let Some(d) = difference(got, want, "") {
        panic!("{what}: not equal at {d}");
    }
}

/// `open(path, encoding="utf-8").read()`: text mode reads "\r\n" and "\r" as "\n"
fn read_text(path: &str) -> String {
    let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path}: {e}"));
    text.replace("\r\n", "\n").replace('\r', "\n")
}

/// `open(path, "w", encoding="utf-8").write(text)`: text mode writes "\n" as the platform's line end
fn write_text(path: &str, text: &str) {
    let text = if cfg!(windows) { text.replace('\n', "\r\n") } else { text.to_string() };
    std::fs::write(path, text).unwrap_or_else(|e| panic!("{path}: {e}"));
}

/// `json.load(open(path, encoding="utf-8"))`
fn py_json_load(path: &str) -> Value {
    json::loads(&read_text(path), &|c| format!("{c} in {path}")).unwrap_or_else(|e| panic!("{path}: {e}"))
}

/// `json.dumps(v, ensure_ascii=ensure_ascii)`, json.dump's default separators ", " and ": " and no indent
fn py_json_dumps(v: &Value, ensure_ascii: bool) -> String {
    let mut out = String::new();
    dump(&mut out, v, ensure_ascii);
    out
}

fn dump(out: &mut String, v: &Value, ascii: bool) {
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Float(f) if f.is_nan() => out.push_str("NaN"),
        Value::Float(f) if f.is_infinite() => out.push_str(if *f > 0.0 { "Infinity" } else { "-Infinity" }),
        Value::Float(f) => out.push_str(&num::repr(*f)),
        Value::Str(s) => dump_str(out, s, ascii),
        Value::List(items) => {
            out.push('[');
            for (n, item) in items.iter().enumerate() {
                if n > 0 {
                    out.push_str(", ");
                }
                dump(out, item, ascii);
            }
            out.push(']');
        }
        Value::Dict(d) => {
            out.push('{');
            for (n, (k, item)) in d.iter().enumerate() {
                if n > 0 {
                    out.push_str(", ");
                }
                dump_str(out, k, ascii);
                out.push_str(": ");
                dump(out, item, ascii);
            }
            out.push('}');
        }
        other => panic!("not a JSON value: {}", other.type_name()),
    }
}

/// A str as json.dumps writes it: with `ascii` everything outside ' '..='~' escaped, else only the controls
fn dump_str(out: &mut String, s: &str, ascii: bool) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            c if !ascii && c >= ' ' => out.push(c),
            c => {
                let mut units = [0u16; 2];
                for u in c.encode_utf16(&mut units) {
                    out.push_str(&format!("\\u{u:04x}"));
                }
            }
        }
    }
    out.push('"');
}

/// `re.search(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", s)` (`\d` any decimal digit, `$` also before a final "\n")
fn created_like(s: &str) -> bool {
    let s = s.strip_suffix('\n').unwrap_or(s);
    let pattern = "dddd-dd-ddTdd:dd:ddZ";
    s.chars().count() == pattern.len()
        && s.chars().zip(pattern.chars()).all(|(c, p)| if p == 'd' { text::is_decimal(c) } else { c == p })
}

fn str_set<'a>(items: impl IntoIterator<Item = &'a Value>, key: &str) -> BTreeSet<String> {
    items.into_iter().map(|v| get(v, key).as_str().unwrap_or_else(|| panic!("{key}: not a str")).to_string()).collect()
}

#[test]
fn round_trip() {
    let (_tmp, dir) = set_up("round_trip");
    let root = write_sample(&dir);
    let objects_dir = join_path(&dir, &["objects"]);
    let mut names: Vec<String> = std::fs::read_dir(&objects_dir)
        .unwrap_or_else(|e| panic!("{objects_dir}: {e}"))
        .map(|e| e.unwrap().file_name().into_string().unwrap())
        .collect();
    names.sort();
    assert_eq!(names, ["CubeFigure.bin", "CubeFigure.json", "Hat.bin", "Hat.json"]);
    let pkg = P::read_package(&dir, true).unwrap_or_else(|e| panic!("{e}"));
    assert_same(&pkg.manifest, get(&root, "manifest"), "manifest");
    assert_same(&Value::Dict(pkg.objects.clone()), get(&root, "objects"), "objects");
    let ids: Vec<&str> = pkg.object_list().iter().map(|o| get(o, "id").as_str().unwrap()).collect();
    assert_eq!(ids, ["CubeFigure", "Hat"]);
}

/// The generated Genesis 9 stand-in of plan item 14.1: the person, the person with its shirt, the shirt alone.
#[test]
fn stick_person_packages() {
    let tmp = Tmp::new("stick_person_packages");
    let persons = sample("package", "persons");
    for (i, root) in persons.items().iter().enumerate() {
        let folder = tmp.join(&[&format!("person{i}")]);
        write_root(&folder, root).unwrap_or_else(|e| panic!("person{i}: {e}"));
        let pkg = P::read_package(&folder, true).unwrap_or_else(|e| panic!("person{i}: {e}"));
        assert_same(&Value::Dict(pkg.objects), get(root, "objects"), &format!("person{i}"));
    }
    let names = str_set(sample("package", "person_figure_skeleton").items().iter(), "name");
    assert_eq!(names.len(), 63);
    for name in ["hip", "pelvis", "head", "l_pinky3", "r_thumb3", "r_toes"] {
        assert!(names.contains(name), "{name} not among the person's bones");
    }
    let shirt = str_set(sample("package", "person_shirt_skeleton").items().iter(), "name");
    let only_shirt: Vec<&String> = shirt.difference(&names).collect();
    assert_eq!(only_shirt, ["l_cuff"]);
}

/// Plan item 14.2: pose updates of a posed cube figure, of an animated one and of the person with its shirt
/// are written, read back strictly and carry no geometry.
#[test]
fn pose_update_packages() {
    let tmp = Tmp::new("pose_update_packages");
    let samples = sample("package", "pose_updates");
    let samples = samples.as_list().expect("a list");
    for (i, root) in samples.iter().enumerate() {
        let folder = tmp.join(&[&format!("update{i}")]);
        write_root(&folder, root).unwrap_or_else(|e| panic!("update{i}: {e}"));
        let pkg = P::read_package(&folder, true).unwrap_or_else(|e| panic!("update{i}: {e}"));
        assert_same(&Value::Dict(pkg.objects), get(root, "objects"), &format!("update{i}"));
        let objs = objects(root);
        let mut ids: Vec<&str> = objs.keys().collect();
        ids.sort();
        let mut figures: Vec<&str> =
            objs.iter().filter(|(_, o)| get(o, "type").py_eq(&Value::str("figure"))).map(|(k, _)| k).collect();
        figures.sort();
        assert_eq!(ids, figures, "update{i}");
        for (oid, o) in objs.iter() {
            let got = Value::List(vec![
                get(o, "update").clone(),
                get(o, "mesh/vertex_count").clone(),
                get(o, "materials").clone(),
                get(o, "morphs").clone(),
            ]);
            assert!(got.py_eq(&j(r#"["pose", 0, [], []]"#)), "update{i} {oid}: {}", got.repr());
            assert_eq!(get(o, "update_of").is_null(), !get(o, "conform_target").is_null(), "update{i} {oid}");
        }
    }
    let mut ids: Vec<&str> = get(&samples[0], "objects").as_dict().unwrap().keys().collect();
    ids.sort();
    assert_eq!(ids, ["CubeFigure", "CubeShirt"]);
    assert!(get(&samples[1], "manifest").get_some("timeline").is_some());
    assert!(get(&samples[0], "manifest").get_some("timeline").is_none());
}

/// Plan item 14.3: slider updates of the cube figure and its shirt are written, read back strictly and carry
/// the expression morphs and controls of the sliders they add, no geometry.
#[test]
fn slider_update_packages() {
    let tmp = Tmp::new("slider_update_packages");
    let fam = sample("package", "slider_family");
    let updates = sample("package", "slider_updates");
    let updates = updates.as_list().expect("a list");
    let groups_of = |u: &Value| -> Vec<String> {
        get(u, "groups").items().iter().map(|g| g.as_str().expect("a group").to_string()).collect()
    };
    for u in updates {
        let groups = groups_of(u);
        let tails: Vec<&str> = groups.iter().map(|g| g.rsplit_once('/').expect("a group with '/'").1).collect();
        let case = format!("sliders-{}", tails.join("-"));
        let folder = tmp.join(&[&case]);
        write_root(&folder, u).unwrap_or_else(|e| panic!("{case}: {e}"));
        let pkg = P::read_package(&folder, true).unwrap_or_else(|e| panic!("{case}: {e}"));
        assert_same(&Value::Dict(pkg.objects), get(u, "objects"), &case);
        let (fig, shirt) = (get(u, "objects/CubeFigure"), get(u, "objects/CubeShirt"));
        let controls = get(fig, "controls").items();
        let slider_groups = str_set(controls.iter().filter(|c| get(c, "slider").truthy()), "group");
        assert_eq!(slider_groups, groups.iter().cloned().collect::<BTreeSet<_>>(), "{case}");
        for o in [fig, shirt] {
            let id = get(o, "id").as_str().expect("an id");
            let got = Value::List(vec![
                get(o, "update").clone(),
                get(o, "mesh/vertex_count").clone(),
                get(o, "materials").clone(),
                get(o, "skin/weights").clone(),
            ]);
            assert!(got.py_eq(&j(r#"["sliders", 0, [], {}]"#)), "{case} {id}: {}", got.repr());
            let want = get(fam.get(id).unwrap_or_else(|| panic!("{case}: no {id} in the family")), "mesh/vertex_count");
            assert!(get(o, "source/vertex_count").py_eq(want), "{case} {id}");
            let kinds = str_set(get(o, "morphs").items().iter(), "kind");
            assert_eq!(kinds, BTreeSet::from(["expression".to_string()]), "{case} {id}");
        }
        let names: Vec<Value> = get(shirt, "morphs").items().iter().map(|m| get(m, "name").clone()).collect();
        assert!(Value::List(names).py_eq(&j(r#"["Grin"]"#)), "{case}");
    }
    // with only the Face sliders the Expressions slider is a constant the Face formulas read
    let face = sample("package", "slider_face").as_str().expect("synth.FACE").to_string();
    let objects = get(updates.iter().find(|u| groups_of(u) == [face.clone()]).expect("the Face update"), "objects");
    let controls = get(objects, "CubeFigure/controls").items();
    let happy = controls.iter().find(|c| get(c, "id").py_eq(&Value::str("CubeFigure:Happy"))).expect("StopIteration");
    let got = Value::List(["slider", "inputs", "value"].map(|k| get(happy, k).clone()).to_vec());
    assert!(got.py_eq(&j("[false, [], 0.0]")), "{}", got.repr());
    let channels: Vec<Value> =
        get(objects, "CubeFigure/offset_channels").items().iter().map(|d| get(d, "control").clone()).collect();
    assert!(Value::List(channels).py_eq(&j(r#"["upper:ZRotate"]"#)));
    // a split needs the sliders left out at 0: crates/dbb-synth/tests/cube.rs checks slider_split's error
}

#[test]
fn files_are_utf8_json_without_bom_and_lf() {
    let (_tmp, dir) = set_up("files_are_utf8_json_without_bom_and_lf");
    write_sample(&dir);
    let path = join_path(&dir, &["manifest.json"]);
    let raw = std::fs::read(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    assert!(!raw.starts_with(b"\xef\xbb\xbf"));
    assert!(!raw.windows(2).any(|w| w == b"\r\n"));
    let text = std::str::from_utf8(&raw).expect("UTF-8");
    json::loads(text, &|c| format!("{c} in manifest.json")).unwrap_or_else(|e| panic!("{e}"));
}

#[test]
fn non_ascii_text_is_escaped() {
    let (_tmp, dir) = set_up("non_ascii_text_is_escaped");
    let mut root = sample("package", "cube");
    let label = "帽子 Hüt 🎩";
    set(&mut root, "objects/Hat/label", Value::str(label));
    write_root(&dir, &root).unwrap_or_else(|e| panic!("{e}"));
    let path = join_path(&dir, &["objects", "Hat.json"]);
    let raw = std::fs::read(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    assert!(raw.is_ascii(), "a writer must escape non-ASCII text");
    assert!(raw.windows(6).any(|w| w == b"\\u5e3d"));
    let pkg = P::read_package(&dir, false).unwrap_or_else(|e| panic!("{e}"));
    assert_eq!(pkg.objects.get("Hat").and_then(|o| o.get("label")).and_then(Value::as_str), Some(label));
}

#[test]
fn reader_accepts_raw_utf8() {
    let (_tmp, dir) = set_up("reader_accepts_raw_utf8");
    write_sample(&dir);
    let path = join_path(&dir, &["objects", "Hat.json"]);
    let mut data = py_json_load(&path);
    set(&mut data, "label", Value::str("帽子"));
    write_text(&path, &py_json_dumps(&data, false));
    let pkg = P::read_package(&dir, false).unwrap_or_else(|e| panic!("{e}"));
    assert_eq!(pkg.objects.get("Hat").and_then(|o| o.get("label")).and_then(Value::as_str), Some("帽子"));
}

/// Root plan item 145: Blender cuts a shape key's name at 63 bytes, so a longer one becomes the name of its key when the
/// package is read, the same in the figure, in the shirt fitted to it and in the animation. A sculpt keeps its name.
#[test]
fn names_fit_shape_keys() {
    let (_tmp, dir) = set_up("names_fit_shape_keys");
    let side = |end| format!("corrective of a very long name, as some products have it, for the shoulder on the {end}");
    let laugh = |end: &str| "笑".repeat(30) + end;
    // the key's name: at most 54 bytes, no character cut in two, and what hashlib.sha1 of the whole name starts with
    let names = [
        ("Stretch", side("left"), "corrective of a very long name, as some products have ~2abf0205"),
        ("BendFix", side("right"), "corrective of a very long name, as some products have ~87e0b238"),
        ("Grin", laugh("左"), "笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑~eddc1fbb"),
        ("Squint", laugh("右"), "笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑笑~2b4399ab"),
    ];
    let mut root = sample("package", "animated");
    let whole = |v: &mut Value| {
        let (_, name, _) = names.iter().find(|n| v.as_str() == Some(n.0)).unwrap_or_else(|| panic!("{}", v.repr()));
        *v = Value::str(name.as_str());
    };
    for records in ["CubeFigure/morphs", "CubeShirt/morphs"] {
        for morph in list(&mut root, &format!("objects/{records}")) {
            if get(morph, "name").as_str() != Some("ShirtFix") {
                whole(at(morph, "name"));
            }
        }
    }
    for channel in list(&mut root, "objects/CubeFigure/animation/channels") {
        if channel.get("morph").is_some() {
            whole(at(channel, "morph"));
        }
    }
    let [stretch, bend, grin, squint] = names.each_ref().map(|n| n.2);
    for (own, sculpts) in [(stretch, vec![]), (names[0].1.as_str(), vec![names[0].1.as_str()])] {
        let value = get(&root, "objects/CubeFigure/morphs/0/value").clone();
        let mut listed = Vec::new();
        for name in &sculpts {
            let mut sculpt = j(r#"{"name": "", "value": 0}"#);
            set(&mut sculpt, "name", Value::str(*name));
            set(&mut sculpt, "value", value.clone());
            listed.push(sculpt);
        }
        set(&mut root, "objects/CubeFigure/sculpts", Value::List(listed));
        write_root(&dir, &root).unwrap_or_else(|e| panic!("{e}"));
        let pkg = P::read_package(&dir, true).unwrap_or_else(|e| panic!("{e}"));
        let read = Value::Dict(pkg.objects);
        let named = |records: &str, field: &str| -> Vec<String> {
            let found = get(&read, records).items();
            found.iter().filter_map(|r| r.get(field)).map(|n| n.as_str().expect("a name").to_string()).collect()
        };
        assert_eq!(named("CubeFigure/morphs", "name"), [own, bend, grin, squint]);
        assert_eq!(named("CubeShirt/morphs", "name"), [stretch, bend, "ShirtFix"]);
        assert_eq!(named("CubeFigure/sculpts", "name"), sculpts);
        assert_eq!(named("CubeFigure/animation/channels", "morph"), [own]);
    }
}

#[test]
fn unknown_fields_allowed_unless_strict() {
    let (_tmp, dir) = set_up("unknown_fields_allowed_unless_strict");
    write_sample(&dir);
    let path = join_path(&dir, &["objects", "Hat.json"]);
    let mut data = py_json_load(&path);
    set(&mut data, "future_field", j(r#"{"x": 1}"#));
    write_text(&path, &py_json_dumps(&data, true));
    P::read_package(&dir, false).unwrap_or_else(|e| panic!("{e}"));
    let e = package_error(P::read_package(&dir, true));
    assert!(e.contains("future_field"), "{e}");
}

#[test]
fn nan_rejected_on_read() {
    let (_tmp, dir) = set_up("nan_rejected_on_read");
    write_sample(&dir);
    let path = join_path(&dir, &["objects", "Hat.json"]);
    let text = read_text(&path);
    assert!(text.contains(r#""world_matrix":[[1.0,"#));
    write_text(&path, &text.replacen(r#""world_matrix":[[1.0,"#, r#""world_matrix":[[NaN,"#, 1));
    let e = package_error(P::read_package(&dir, false));
    assert!(e.contains("NaN"), "{e}");
}

#[test]
fn bom_rejected() {
    let (_tmp, dir) = set_up("bom_rejected");
    write_sample(&dir);
    let path = join_path(&dir, &["manifest.json"]);
    let raw = std::fs::read(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    std::fs::write(&path, [&b"\xef\xbb\xbf"[..], &raw].concat()).unwrap_or_else(|e| panic!("{path}: {e}"));
    let e = package_error(P::read_package(&dir, false));
    assert!(e.contains("byte order mark"), "{e}");
}

#[test]
fn incompatible_version_message() {
    let (_tmp, dir) = set_up("incompatible_version_message");
    write_sample(&dir);
    let path = join_path(&dir, &["manifest.json"]);
    let mut data = py_json_load(&path);
    set(&mut data, "format_version", Value::str("0.8"));
    write_text(&path, &py_json_dumps(&data, true));
    let e = package_error(P::read_package(&dir, false));
    assert!(e.contains("'0.8' cannot be read"), "{e}");
}

#[test]
fn not_a_package() {
    let (_tmp, dir) = set_up("not_a_package");
    std::fs::create_dir_all(&dir).unwrap_or_else(|e| panic!("{dir}: {e}"));
    write_text(&join_path(&dir, &["manifest.json"]), &py_json_dumps(&j(r#"{"hello": 1}"#), true));
    let e = package_error(P::read_package(&dir, false));
    assert!(e.contains("not an exchange package"), "{e}");
}

#[test]
fn missing_object_file() {
    let (_tmp, dir) = set_up("missing_object_file");
    write_sample(&dir);
    let path = join_path(&dir, &["objects", "Hat.json"]);
    std::fs::remove_file(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    let e = package_error(P::read_package(&dir, false));
    assert!(e.contains("objects/Hat.json is missing"), "{e}");
}

#[test]
fn invalid_package_is_not_written() {
    let (_tmp, dir) = set_up("invalid_package_is_not_written");
    let mut root = sample("package", "cube");
    list(&mut root, "objects/CubeFigure/mesh/vertices").pop().expect("pop from empty list");
    let e = package_error(write_root(&dir, &root));
    assert!(e.contains("vertex_count"), "{e}");
    assert!(!std::path::Path::new(&dir).exists());
}

#[test]
fn objects_not_in_manifest_are_refused() {
    let (_tmp, dir) = set_up("objects_not_in_manifest_are_refused");
    let mut root = sample("package", "cube");
    let mut extra = sample("package", "box_prop");
    set(&mut extra, "id", Value::str("Extra"));
    set(&mut root, "objects/Extra", extra);
    let e = package_error(write_root(&dir, &root));
    assert!(e.contains("not listed in the manifest"), "{e}");
}

#[test]
fn nan_refused_on_write() {
    let (_tmp, dir) = set_up("nan_refused_on_write");
    let mut root = sample("package", "cube");
    set(&mut root, "objects/CubeFigure/morphs/0/value", Value::Float(f64::INFINITY));
    package_error(write_root(&dir, &root));
}

#[test]
fn new_manifest_entries() {
    let prop = sample("package", "box_prop");
    let entry = [get(&prop, "id").clone(), get(&prop, "type").clone(), get(&prop, "label").clone()];
    let manifest = P::new_manifest(
        Value::str("daz_to_blender"),
        Value::str("DAZ Studio"),
        Value::str("6.26"),
        Value::str("0.1.0"),
        vec![entry],
        Vec::new(),
        None,
    );
    let want = j(r#"[{"id": "Hat", "type": "prop", "file": "objects/Hat.json", "label": "Hat"}]"#);
    assert_same(get(&manifest, "objects"), &want, "objects");
    let created = get(&manifest, "created");
    assert!(created.as_str().is_some_and(created_like), "{}", created.repr());
}

/// A package's strand file (spec/FORMAT.md "Strands"; moved here from test_strands.py when dbb_format.strands moved
/// to Rust, plan item 29.1). (StrandsPackageTest)
mod strands_package {
    use super::*;

    /// setUp: synth.cube_figure_package(hair=True) written into a temporary folder
    fn set_up(test: &str) -> (Tmp, Value) {
        let tmp = Tmp::new(test);
        let root = sample("package", "hair");
        write_root(&tmp.0, &root).unwrap_or_else(|e| panic!("{e}"));
        (tmp, root)
    }

    /// `os.path.join(folder, *obj["strands"]["file"].split("/"))` and the file
    fn strand_path<'a>(folder: &str, obj: &'a Value) -> (String, &'a str) {
        let file = get(obj, "strands/file").as_str().expect("strands.file: a str");
        (join_path(folder, &file.split('/').collect::<Vec<_>>()), file)
    }

    /// synth.write_cube_hair(folder, objects): writes the strand file of objects["CubeHair"]; its path
    fn write_cube_hair(folder: &str, root: &Value) -> String {
        let (path, _) = strand_path(folder, get(root, "objects/CubeHair"));
        let hair = sample("package", "hair_strands");
        let words = |key: &str| -> Vec<u32> {
            get(&hair, key).items().iter().map(|v| u32::try_from(v.as_int().expect("an int")).unwrap()).collect()
        };
        // array('f') of the binding: each coordinate rounded to float32
        let points = get(&hair, "points").items().iter().map(|v| v.num().expect("a number").f() as f32).collect();
        S::write(&path, &Strands { counts: words("counts"), materials: words("materials"), points })
            .unwrap_or_else(|e| panic!("{e}"));
        path
    }

    /// `strands.read(folder, obj)`: (counts, materials, points), checked against the record and the object's materials
    fn read(folder: &str, obj: &Value) -> dbb_format::Result<Strands> {
        let (path, file) = strand_path(folder, obj);
        let count = |key: &str| get(obj, key).as_int().unwrap_or_else(|| panic!("{key}: not an int"));
        S::read(&path, file, count("strands/strand_count"), count("strands/point_count"), get(obj, "materials").len())
    }

    #[test]
    fn read_back() {
        let (tmp, root) = set_up("read_back");
        write_cube_hair(&tmp.0, &root);
        let pkg = P::read_package(&tmp.0, true).unwrap_or_else(|e| panic!("{e}"));
        let hair = pkg.objects.get("CubeHair").expect("CubeHair");
        let s = read(&tmp.0, hair).unwrap_or_else(|e| panic!("{e}"));
        assert!(Value::Int(s.counts.len() as i64).py_eq(get(hair, "strands/strand_count")), "{}", s.counts.len());
        let points = Num::Int(3) * get(hair, "strands/point_count").num().expect("a number");
        assert!(Num::Int(s.points.len() as i64) == points, "{} vs {}", s.points.len(), points.py_str());
    }

    #[test]
    fn missing_or_truncated_file() {
        let (tmp, root) = set_up("missing_or_truncated_file");
        let e = package_error(P::read_package(&tmp.0, false));
        assert!(e.contains("strands/CubeHair.bin is missing"), "{e}");
        let path = write_cube_hair(&tmp.0, &root);
        let size = std::fs::metadata(&path).unwrap_or_else(|e| panic!("{path}: {e}")).len();
        let f = std::fs::OpenOptions::new().write(true).open(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
        f.set_len(size - 4).unwrap_or_else(|e| panic!("{path}: {e}"));
        drop(f);
        let e = package_error(P::read_package(&tmp.0, false));
        assert!(e.contains("expected"), "{e}");
    }

    #[test]
    fn reader_checks_contents() {
        let (tmp, root) = set_up("reader_checks_contents");
        write_cube_hair(&tmp.0, &root);
        let mut obj = get(&root, "objects/CubeHair").clone();
        let first: Vec<Value> = get(&obj, "materials").items().iter().take(1).cloned().collect();
        set(&mut obj, "materials", Value::List(first));
        let r = read(&tmp.0, &obj); // material 1 out of range with one material
        assert!(matches!(r, Err(Error::Strands(_))), "{r:?}");
    }
}
