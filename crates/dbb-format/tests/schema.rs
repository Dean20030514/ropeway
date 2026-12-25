// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Validator: every field of every record (generated), and the cross-field rules of FORMAT.md up to rule 17
//! (schema_rules.rs has the others). (was tests/test_schema.py; dbb-synth's samples come from common/samples.rs)

mod common;
use common::*;

use dbb_format::schema::{self, Field, RECORDS, Required};
use dbb_format::value::{Dict, Value};
use std::collections::{BTreeSet, HashSet};

/// The fixture group of this file
const G: &str = "schema";

// ---- samples

/// How a root is validated (the `validate` of `_roots()`), strict unless told otherwise
#[derive(Clone, Copy)]
enum Validate {
    /// `_support.validate_root`: `schema.validate_package_data(root["manifest"], root["objects"], strict)`
    Package,
    /// `schema.validate_manifest(root["manifest"], strict)`
    Manifest,
}

impl Validate {
    fn run(self, root: &Value, strict: bool) -> dbb_format::Result<Vec<String>> {
        match self {
            Validate::Package => {
                let Some(Value::Dict(objects)) = root.get("objects") else { panic!("a package root without objects") };
                schema::validate_package_data(get(root, "manifest"), objects, strict)
            }
            Validate::Manifest => schema::validate_manifest(get(root, "manifest"), strict),
        }
    }

    #[track_caller]
    fn errors(self, root: &Value, strict: bool) -> Vec<String> {
        self.run(root, strict).unwrap_or_else(|e| panic!("the validator raised {e:?}"))
    }
}

/// One of `_roots()`: (label, root, validate, key, record)
struct Root {
    label: &'static str,
    root: Value,
    validate: Validate,
    top: &'static str,
    top_record: &'static str,
}

/// the generated packages have no groups and instances: those of the rule 37 sample
const UNIT: &str = "[[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]";
const GROUPS: &str = r#"[{"id": "Set", "name": "Set", "label": "Set", "world_matrix": UNIT, "members": ["CubeFigure"],
    "instanced_only": false}]"#;
const INSTANCES: &str = r#"[{"id": "Copy", "name": "Copy", "label": "Copy", "parent": "CubeFigure", "parent_bone": "upper",
    "world_matrix": UNIT, "target": "Set", "single": false,
    "items": [{"label": "One", "world_matrix": UNIT}], "hidden_viewport": false, "hidden_render": false}]"#;

/// `_roots()`: (label, root, validate, key, record) for both package directions and a pose update. The pose update (plan item 14.2, rule 26) is the animated cube figure and the shirt that follows it, the
/// slider update (plan item 14.3, rule 26) the Face sliders of the cube figure and the shirt's Grin, the shape sliders
/// (plan item 21.1) the shape figure and its sleeve; blender_to_daz has the displacement map first (its fields get
/// checked) and then the clothing.
fn roots() -> Vec<Root> {
    let package = |label, name| Root {
        label,
        root: sample(G, name),
        validate: Validate::Package,
        top: "manifest",
        top_record: "Manifest",
    };
    let manifest = |label, name| Root {
        label,
        root: sample(G, name),
        validate: Validate::Manifest,
        top: "manifest",
        top_record: "Manifest",
    };
    let mut whole = package("daz_to_blender", "d2b");
    // what Blender sent and Daz Studio sends back (rule 35): not in the generated figure, which was never in Blender
    let figure = record_at(&mut whole.root, &[Key::K("objects".into()), Key::K("CubeFigure".into())]);
    figure.insert("sculpts", j(r#"[{"name": "Belly", "value": 0.5}]"#));
    for (key, value) in [("hidden_viewport", "true"), ("hidden_render", "false"), ("hidden_faces", "[0, 2]"),
        ("hidden_faces_render", "[1]")] {
        figure.insert(key, j(value)); // rule 36
    }
    figure.insert("instanced_only", j("false"));
    let manifest_of = record_at(&mut whole.root, &[Key::K("manifest".into())]);
    for (key, value) in [("groups", GROUPS), ("instances", INSTANCES)] { // rule 37
        manifest_of.insert(key, j(&value.replace("UNIT", UNIT)));
    }
    vec![
        whole,
        package("daz_to_blender pose update", "pose_update"),
        package("daz_to_blender slider update", "slider_update"),
        package("daz_to_blender shape sliders", "shape_sliders"),
        manifest("blender_to_daz", "b2d_displacement"),
        manifest("blender_to_daz clothing", "b2d_clothing"),
    ]
}

/// A step of a key path (`_support.get_path`'s keys): a dict key or a list index
#[derive(Clone, Debug)]
enum Key {
    K(String),
    I(usize),
}

/// `'/'.join(map(str, keys))`
fn show(keys: &[Key]) -> String {
    let steps: Vec<String> = keys
        .iter()
        .map(|k| match k {
            Key::K(s) => s.clone(),
            Key::I(i) => i.to_string(),
        })
        .collect();
    steps.join("/")
}

/// `_support.get_path(root, keys)`
#[track_caller]
fn get_keys<'a>(root: &'a Value, keys: &[Key]) -> &'a Value {
    let mut v = root;
    for k in keys {
        v = match (v, k) {
            (Value::Dict(d), Key::K(s)) => d.get(s).unwrap_or_else(|| panic!("{}: no key {s:?}", show(keys))),
            (Value::List(l), Key::I(i)) => &l[*i],
            (other, _) => panic!("{}: {k:?} inside a {}", show(keys), other.type_name()),
        };
    }
    v
}

/// The record at `keys`, to change it in place
#[track_caller]
fn record_at<'a>(root: &'a mut Value, keys: &[Key]) -> &'a mut Dict {
    let mut v = root;
    for k in keys {
        v = match (v, k) {
            (Value::Dict(d), Key::K(s)) => d.get_mut(s).unwrap_or_else(|| panic!("{}: no key {s:?}", show(keys))),
            (Value::List(l), Key::I(i)) => &mut l[*i],
            (other, _) => panic!("{}: {k:?} inside a {}", show(keys), other.type_name()),
        };
    }
    match v {
        Value::Dict(d) => d,
        other => panic!("{}: a {}, not a record", show(keys), other.type_name()),
    }
}

/// What a field's type holds, for walking (`_support.strip_type`: 'record', 'array', 'map' or 'base')
enum Kind<'a> {
    Record(&'static str, &'static [Field]),
    Array(&'a str),
    Map(&'a str),
    Base,
}

fn strip_type(type_: &str) -> Kind<'_> {
    let t = type_.strip_suffix("|null").unwrap_or(type_);
    if let Some(inner) = t.strip_prefix("array<") {
        return Kind::Array(&inner[..inner.len() - 1]);
    }
    if let Some(inner) = t.strip_prefix("map<") {
        return Kind::Map(&inner[..inner.len() - 1]);
    }
    match RECORDS.iter().find(|(name, _)| *name == t) {
        Some((name, fields)) => Kind::Record(name, fields),
        None => Kind::Base,
    }
}

/// `_support.iter_records`: (record name, key path) for every record instance inside `value` of type `type_`, walked
/// by the field types of `RECORDS`
fn iter_records(value: &Value, type_: &str, keys: &[Key], out: &mut Vec<(&'static str, Vec<Key>)>) {
    let kind = strip_type(type_);
    if value.is_null() {
        return;
    }
    let with = |k: Key| {
        let mut v = keys.to_vec();
        v.push(k);
        v
    };
    match kind {
        Kind::Record(name, fields) => {
            out.push((name, keys.to_vec()));
            let d = value.as_dict().unwrap_or_else(|| panic!("{}: a {} as {name}", show(keys), value.type_name()));
            for f in fields {
                if let Some(v) = d.get(f.name) {
                    iter_records(v, f.type_, &with(Key::K(f.name.to_string())), out);
                }
            }
        }
        Kind::Array(inner) => {
            assert!(value.is_list(), "{}: a {} as {type_}", show(keys), value.type_name());
            for (i, item) in value.items().iter().enumerate() {
                iter_records(item, inner, &with(Key::I(i)), out);
            }
        }
        Kind::Map(inner) => {
            let d = value.as_dict().unwrap_or_else(|| panic!("{}: a {} as {type_}", show(keys), value.type_name()));
            for (k, item) in d.iter() {
                iter_records(item, inner, &with(Key::K(k.to_string())), out);
            }
        }
        Kind::Base => {}
    }
}

/// One of `_instances()`: (label, root, validate, record, key path), the root as its index in `roots()`
struct Instance {
    root: usize,
    record: &'static str,
    keys: Vec<Key>,
}

/// `_instances()`: the first instance of each record in each sample (of an Object: of each type)
fn instances(roots: &[Root]) -> Vec<Instance> {
    let mut out = Vec::new();
    for (n, r) in roots.iter().enumerate() {
        let mut walk = Vec::new();
        iter_records(get(&r.root, r.top), r.top_record, &[Key::K(r.top.to_string())], &mut walk);
        if let Some(objects) = r.root.get("objects") {
            for (oid, obj) in objects.as_dict().expect("objects: a dict").iter() {
                iter_records(obj, "Object", &[Key::K("objects".into()), Key::K(oid.to_string())], &mut walk);
            }
        }
        let mut seen = HashSet::new();
        for (record, keys) in walk {
            let type_ = (record == "Object").then(|| get_keys(&r.root, &keys).get_some("type").map(Value::repr));
            if seen.insert((record, type_.flatten())) {
                out.push(Instance { root: n, record, keys });
            }
        }
    }
    out
}

/// `_wrong_value`: a value of the wrong type for `field`
fn wrong_value(field: &Field) -> Value {
    let base = field.type_.replace("|null", "");
    if base == "string" || base == "value" || base.starts_with("map<") {
        return if base == "value" { j(r#"[{"wrong": true}]"#) } else { Value::Int(12345) };
    }
    Value::str("wrong")
}

/// `d.pop(key)`
#[track_caller]
fn pop(d: &mut Dict, key: &str) -> Value {
    let i = d.0.iter().position(|(k, _)| k == key).unwrap_or_else(|| panic!("KeyError: {key:?}"));
    d.0.remove(i).1
}

// ---- SampleTest

#[test]
fn samples_are_valid_in_strict_mode() {
    for r in roots() {
        let errors = r.validate.errors(&r.root, true);
        assert!(errors.is_empty(), "{}: {errors:#?}", r.label);
    }
}

#[test]
fn samples_use_every_record() {
    // Block is the form of some arrays inside object files (spec/FORMAT.md "Array files"); readers replace it
    // before validating, so the array tests check it (was tests/test_arrays.py)
    let roots = roots();
    let used: BTreeSet<&str> = instances(&roots).iter().map(|i| i.record).collect();
    let all: BTreeSet<&str> = RECORDS.iter().map(|(name, _)| *name).filter(|name| *name != "Block").collect();
    assert_eq!(used, all);
}

// ---- FieldTest

/// FieldTest._check: `mutate` the record at `keys` in a copy of the root; the validator must report the change and
/// name the field (what fails goes into `failures`, so that one run lists every case, as the subtests did)
fn check(
    r: &Root,
    record: &str,
    keys: &[Key],
    field_name: &str,
    mutate: impl FnOnce(&mut Dict),
    failures: &mut Vec<String>,
) {
    let mut changed = r.root.clone();
    mutate(record_at(&mut changed, keys));
    let where_ = format!("{} {record} {}.{field_name}", r.label, show(keys));
    match r.validate.run(&changed, true) {
        Err(e) => failures.push(format!("{where_}: the validator raised {e:?}")),
        Ok(errors) if errors.is_empty() => failures.push(format!("{where_}: change not reported")),
        Ok(errors) if !errors.iter().any(|e| e.contains(field_name)) => {
            failures.push(format!("{where_}: errors do not name it: {:?}", &errors[..errors.len().min(3)]))
        }
        Ok(_) => {}
    }
}

/// For every field: missing, wrong type, value outside its list, and unknown neighbours are reported.
#[test]
fn fields() {
    let roots = roots();
    let figure = sample(G, "cube_figure");
    let mut failures = Vec::new();
    let mut checked = 0;
    for inst in instances(&roots) {
        let (r, record, keys) = (&roots[inst.root], inst.record, &inst.keys[..]);
        let target = get_keys(&r.root, keys).as_dict().expect("a record");
        let is_figure = target.get("type").is_some_and(|t| t.py_eq(&Value::str("figure")));
        for field in schema::record(record).expect("a record of RECORDS") {
            let name = field.name;
            if field.required == Required::Yes || (field.required == Required::Figure && is_figure) {
                check(r, record, keys, name, |d| drop(pop(d, name)), &mut failures);
            }
            if field.required == Required::Figure && !is_figure {
                let figure_value = get(&figure, name).clone();
                check(r, record, keys, name, |d| d.insert(name, figure_value), &mut failures);
                continue;
            }
            if !target.contains(name) {
                continue;
            }
            check(r, record, keys, name, |d| d.insert(name, wrong_value(field)), &mut failures);
            if !field.values.is_empty() {
                check(r, record, keys, name, |d| d.insert(name, Value::str("not-allowed")), &mut failures);
            }
            checked += 1;
        }
        // unknown field: reported in strict mode only
        let case = format!("{} {record} <unknown>", r.label);
        let mut changed = r.root.clone();
        record_at(&mut changed, keys).insert("zz_unknown", Value::Int(1));
        let strict = r.validate.errors(&changed, true);
        if !strict.iter().any(|e| e.contains("zz_unknown")) {
            failures.push(format!("{case}: not reported in strict mode: {strict:?}"));
        }
        let lax = r.validate.errors(&changed, false);
        if !lax.is_empty() {
            failures.push(format!("{case}: reported when not strict: {lax:?}"));
        }
    }
    assert!(failures.is_empty(), "{} failed:\n{}", failures.len(), failures.join("\n"));
    assert!(checked > 60, "{checked} fields checked");
}

// ---- RuleTest: FORMAT.md "Rules across fields", one test per rule

/// RuleTest.setUp's root (and RuleTest._fresh's): a fresh `_support.sample_d2b()`
fn d2b() -> Value {
    sample(G, "d2b")
}

/// RuleTest.assertReported
#[track_caller]
fn assert_reported(root: &Value, text: &str) {
    reported(&validate_root(root, true), text);
}

/// assertReported in a subtest: the message names the case
#[track_caller]
fn reported_in(root: &Value, text: &str, case: &str) {
    let errors = validate_root(root, true);
    assert!(errors.iter().any(|e| e.contains(text)), "{case}: {text:?} not in {errors:#?}");
}

/// `assertEqual(_support.validate_root(root), [])`
#[track_caller]
fn valid(root: &Value, case: &str) {
    let errors = validate_root(root, true);
    assert!(errors.is_empty(), "{case}: {errors:#?}");
}

/// `target.update(items)`: an old key keeps its place, a new one goes last
#[track_caller]
fn update(target: &mut Value, items: Value) {
    let Value::Dict(items) = items else { panic!("update with a {}", items.type_name()) };
    let Value::Dict(d) = target else { panic!("update of a {}", target.type_name()) };
    for (k, v) in items.0 {
        d.insert(k, v);
    }
}

/// `v[key] == s`
fn is(v: &Value, key: &str, s: &str) -> bool {
    v.get(key).is_some_and(|x| x.py_eq(&Value::str(s)))
}

/// A figure's control by id (RuleTest._fresh's `{c["id"]: c for c in fig["controls"]}`, `next(c for c in
/// f["controls"] if c["id"] == id)`: the sample's ids are unique)
#[track_caller]
fn control<'a>(fig: &'a mut Value, id: &str) -> &'a mut Value {
    list(fig, "controls").iter_mut().find(|c| is(c, "id", id)).unwrap_or_else(|| panic!("no control {id:?}"))
}

/// A case of a subtest loop: a change and the text an error must contain
type Case = (fn(&mut Value), &'static str);

#[test]
fn rule_1_version() {
    let own = schema::FORMAT_VERSION;
    assert!(schema::is_compatible(Some(own), own));
    // None and 1 are no str: is_compatible gets None for both
    let bad = [
        ("0.1", Some("0.1")),
        ("0.9", Some("0.9")),
        ("0.10", Some("0.10")),
        ("0.11", Some("0.11")),
        ("0.13", Some("0.13")),
        ("1.12", Some("1.12")),
        ("0", Some("0")),
        ("0.12.0", Some("0.12.0")),
        ("x.y", Some("x.y")),
        ("None", None),
        ("1", None),
    ];
    for (label, version) in bad {
        assert!(!schema::is_compatible(version, own), "{label}");
    }
    let mut root = d2b();
    set(&mut root, "manifest/format_version", Value::str("0.1"));
    assert_reported(&root, "format_version");
}

#[test]
fn rule_1_created() {
    let mut root = d2b();
    set(&mut root, "manifest/created", Value::str("2026-12-04 10:00"));
    assert_reported(&root, "created");
}

#[test]
fn rule_2_direction() {
    let mut root = d2b();
    set(&mut root, "manifest/assets", get(&sample(G, "b2d"), "assets").clone());
    assert_reported(&root, "must be empty for daz_to_blender");
    let mut root = d2b();
    set(&mut root, "manifest/objects", j("[]"));
    set(&mut root, "objects", j("{}"));
    for key in ["cameras", "lights", "environment"] {
        // each alone makes a package (tests 30, 31)
        remove(&mut root, &format!("manifest/{key}"));
    }
    assert_reported(&root, "at least one object");
    let mut b2d = sample(G, "b2d");
    set(&mut b2d, "assets", j("[]"));
    reported(&schema::validate_manifest(&b2d, true).expect("validate_manifest raised"), "at least one asset");
}

#[test]
fn rule_3_ids_and_files() {
    let mut root = d2b();
    set(&mut root, "manifest/objects/1/id", Value::str("../Hat"));
    assert_reported(&root, "may use only");
    let mut root = d2b();
    set(&mut root, "manifest/objects/1/id", Value::str("CubeFigure"));
    assert_reported(&root, "duplicate id");
    let mut root = d2b();
    set(&mut root, "manifest/objects/1/file", Value::str("objects/Other.json"));
    assert_reported(&root, "must be 'objects/Hat.json'");
    let mut root = d2b();
    set(&mut root, "objects/Hat/id", Value::str("Other"));
    assert_reported(&root, "differ from the manifest entry");
    let mut root = d2b();
    remove(&mut root, "objects/Hat");
    assert_reported(&root, "is missing");
}

#[test]
fn rule_4_references() {
    let mut root = d2b();
    set(&mut root, "objects/Hat/parent", Value::str("Nobody"));
    assert_reported(&root, "not an object in the package");
    set(&mut root, "objects/Hat/parent", Value::str("Hat"));
    assert_reported(&root, "cannot refer to itself");
    set(&mut root, "objects/Hat/parent", Value::Null);
    set(&mut root, "objects/CubeFigure/conform_target", Value::str("Hat"));
    assert_reported(&root, "is not a figure");
}

#[test]
fn rule_5_mesh() {
    // each case changes the figure's mesh of a fresh root (the Python test put a saved copy back)
    let cases: &[Case] = &[
        (|m| drop(list(m, "vertices").pop().expect("pop from an empty list")), "vertices"),
        (|m| set(m, "faces/0/0", Value::Int(99)), "out of range"),
        (|m| drop(list(m, "face_group_indices").pop().expect("pop from an empty list")), "face_group_indices"),
        (|m| set(m, "face_materials/0", Value::Int(5)), "face_materials"),
        (|m| drop(list(m, "uv_sets/0/face_indices").pop().expect("pop from an empty list")), "face_indices"),
        (|m| drop(list(m, "uv_sets/0/face_indices/0").pop().expect("pop from an empty list")), "corners"),
        (|m| set(m, "uv_sets/0/face_indices/0/0", Value::Int(9)), "coords"),
        (|m| set(m, "active_uv_set", Value::str("Missing")), "is not a UV set"),
        (|m| set(m, "active_uv_set", Value::Null), "null exactly"),
        (
            |m| {
                let uv_set = get(m, "uv_sets/0").clone();
                list(m, "uv_sets").push(uv_set);
            },
            "duplicate UV set",
        ),
    ];
    for (i, (mutate, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        mutate(at(&mut root, "objects/CubeFigure/mesh"));
        reported_in(&root, text, &format!("case {i} (text={text:?})"));
    }
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/source/vertex_count", Value::Int(3));
    assert_reported(&root, "differs from mesh.vertex_count");
}

#[test]
fn rule_6_skeleton() {
    let mut root = d2b();
    list(&mut root, "objects/CubeFigure/skeleton").reverse();
    assert_reported(&root, "is not an earlier bone");
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/skeleton/1/name", Value::str("lower"));
    assert_reported(&root, "duplicate bone");
}

#[test]
fn rule_7_skin() {
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/skin/weights/ghost", j("[[0, 1.0]]"));
    assert_reported(&root, "not a bone");
    let mut root = d2b();
    list(&mut root, "objects/CubeFigure/skin/weights/lower").push(j("[99, 0.5]"));
    assert_reported(&root, "out of range");
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/skin/weights/lower/0/1", Value::Float(1.5));
    assert_reported(&root, "expected weight");
}

#[test]
fn rule_8_pose() {
    let mut root = d2b();
    list(&mut root, "objects/CubeFigure/pose").pop().expect("pop from an empty list");
    assert_reported(&root, "one entry per bone");
    let mut root = d2b();
    let first = get(&root, "objects/CubeFigure/pose/0").clone();
    list(&mut root, "objects/CubeFigure/pose").push(first);
    assert_reported(&root, "one entry per bone");
}

#[test]
fn rule_9_morphs() {
    let mut root = d2b();
    let morph = get(&root, "objects/CubeFigure/morphs/0").clone();
    list(&mut root, "objects/CubeFigure/morphs").push(morph);
    assert_reported(&root, "duplicate morph name");
    list(&mut root, "objects/CubeFigure/morphs").pop();
    set(&mut root, "objects/CubeFigure/morphs/0/min", Value::Float(1.0));
    set(&mut root, "objects/CubeFigure/morphs/0/max", Value::Float(0.0));
    assert_reported(&root, "min is greater than max");
    set(&mut root, "objects/CubeFigure/morphs/0/min", Value::Float(0.0));
    set(&mut root, "objects/CubeFigure/morphs/0/max", Value::Float(1.0));
    let delta = get(&root, "objects/CubeFigure/morphs/0/deltas/0").clone();
    list(&mut root, "objects/CubeFigure/morphs/0/deltas").push(delta);
    assert_reported(&root, "more than once");
    list(&mut root, "objects/CubeFigure/morphs/0/deltas").pop();
    list(&mut root, "objects/CubeFigure/morphs/0/deltas").push(j("[99, 0.0, 1.0, 0.0]"));
    assert_reported(&root, "out of range");
}

#[test]
fn rule_10_quat_and_mat4() {
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/skeleton/0/orientation", j("[1.0, 1.0, 0.0, 0.0]"));
    assert_reported(&root, "not unit length");
    let mut root = d2b();
    set(&mut root, "objects/CubeFigure/world_matrix/3", j("[0, 0, 1, 1]"));
    assert_reported(&root, "last row");
}

#[test]
fn rule_11_image_paths() {
    const IMAGE: &str = "objects/CubeFigure/materials/1/properties/Base Color/image";
    let mut root = d2b();
    for good in [
        Some("C:/Textures/a.png"),
        Some("/Volumes/T/a.png"),
        Some("textures/a.png"),
        Some("textures/sub/a b.png"),
        None,
    ] {
        set(&mut root, IMAGE, good.map_or(Value::Null, Value::str));
        valid(&root, &format!("{good:?}"));
    }
    for bad in [
        "textures/../a.png",
        "../a.png",
        "a.png",
        "textures/",
        "textures",
        "C:\\T\\a.png",
        "",
        "textures//a.png",
        "./textures/a.png",
    ] {
        set(&mut root, IMAGE, Value::str(bad));
        reported_in(&root, "image", &format!("image={bad:?}"));
    }
}

#[test]
fn rule_12_controls() {
    let mut root = d2b();
    let first = get(&root, "objects/CubeFigure/controls/0").clone();
    list(&mut root, "objects/CubeFigure/controls").push(first);
    assert_reported(&root, "duplicate control id");
    let mut root = d2b();
    set(control(at(&mut root, "objects/CubeFigure"), "CubeFigure:Bend"), "min", Value::Float(2.0));
    assert_reported(&root, "min is greater than max");
    // each case changes the controls of a fresh root's figure
    let cases: &[Case] = &[
        (|f| set(control(f, "BendFix:Value"), "inputs/0/source/control", Value::str("Nope")), "is not a control"),
        (|f| set(control(f, "CubeFigure:Bend"), "inputs/0/source/bone", Value::str("nope")), "is not a bone"),
        (|f| drop(remove(control(f, "CubeFigure:Bend"), "inputs/0/source/axis")), "needs either control"),
        (|f| set(control(f, "BendFix:Value"), "inputs/0/source/bone", Value::str("upper")), "has no bone"),
        (|f| set(control(f, "CubeFigure:Bend"), "inputs/0/scalar", Value::Float(1.0)), "spline takes keys"),
        (|f| drop(remove(control(f, "CubeFigure:Bend"), "inputs/0/interpolation")), "spline takes keys"),
        (|f| drop(remove(control(f, "tip:XRotate"), "inputs/0/addend")), "add takes scalar"),
        (|f| set(control(f, "tip:XRotate"), "inputs/0/keys", j("[[0, 0]]")), "add takes scalar"),
        (|f| set(control(f, "CubeFigure:Bend"), "inputs/0/keys", j("[]")), "at least one key"),
        (|f| list(control(f, "CubeFigure:Bend"), "inputs/0/keys").reverse(), "x increasing"),
        (
            |f| {
                list(control(f, "CubeFigure:Master"), "inputs").push(j(
                    r#"{"op": "add", "source": {"control": "BendFix:Value"}, "scalar": 1.0, "addend": 0.0}"#,
                ))
            },
            "cycle",
        ),
    ];
    for (i, (mutate, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        mutate(at(&mut root, "objects/CubeFigure"));
        reported_in(&root, text, &format!("case {i} (text={text:?})"));
    }
}

#[test]
fn rule_13_morph_control() {
    // stretch, fix, grin = fig["morphs"][:3]
    const STRETCH: &str = "objects/CubeFigure/morphs/0/control";
    const FIX: &str = "objects/CubeFigure/morphs/1/control";
    const GRIN: &str = "objects/CubeFigure/morphs/2/control";
    let mut root = d2b();
    set(&mut root, STRETCH, Value::str("BendFix:Value"));
    assert_reported(&root, "a shape morph has no control");
    set(&mut root, STRETCH, Value::Null);
    set(&mut root, FIX, Value::str("Nope"));
    assert_reported(&root, "is not a control of the object");
    set(&mut root, FIX, Value::Null);
    assert_reported(&root, "needs a control unless");
    // an expression morph's control reads a slider, a corrective's does not
    set(&mut root, FIX, Value::str("Grin:Value"));
    assert_reported(&root, "an expression morph's control reads a slider");
    set(&mut root, FIX, Value::str("BendFix:Value"));
    set(&mut root, GRIN, Value::str("BendFix:Value"));
    assert_reported(&root, "an expression morph's control reads a slider");
    set(&mut root, GRIN, Value::str("CubeFigure:Smile")); // a slider itself
    valid(&root, "grin read the slider CubeFigure:Smile");
    // a fitted figure's corrective or expression morph follows the figure's morph of the same name
    for name in ["BendFix", "Grin"] {
        let case = format!("morph={name:?}");
        let mut root = d2b();
        let mut shirt = get(&root, "objects/CubeFigure").clone();
        update(
            &mut shirt,
            j(r#"{"id": "Shirt", "name": "Shirt", "label": "Shirt", "conform_target": "CubeFigure", "controls": [],
                  "driven_channels": [], "offset_channels": [], "driven_pivots": [], "hd": null, "animation": null,
                  "cache": null}"#),
        );
        let morphs = get(&root, "objects/CubeFigure/morphs").as_list().expect("morphs: a list");
        let mut morph = morphs.iter().find(|m| is(m, "name", name)).expect("the figure's morph").clone();
        update(&mut morph, j(r#"{"control": null}"#));
        set(&mut shirt, "morphs", Value::List(vec![morph]));
        set(&mut root, "objects/Shirt", shirt);
        list(&mut root, "manifest/objects")
            .push(j(r#"{"id": "Shirt", "type": "figure", "file": "objects/Shirt.json", "label": "Shirt"}"#));
        valid(&root, &case);
        set(&mut root, "objects/Shirt/morphs/0/name", Value::str("Other"));
        reported_in(&root, "has no morph 'Other' to follow", &case);
    }
}

#[test]
fn rule_14_driven_channels() {
    const CHANNELS: &str = "objects/CubeFigure/driven_channels";
    let mut root = d2b();
    let first = get(&root, "objects/CubeFigure/driven_channels/0").clone();
    list(&mut root, CHANNELS).push(first);
    assert_reported(&root, "appears twice");
    list(&mut root, CHANNELS).pop();
    set(&mut root, "objects/CubeFigure/driven_channels/0/bone", Value::str("nope"));
    assert_reported(&root, "is not a bone");
    set(&mut root, "objects/CubeFigure/driven_channels/0/bone", Value::str("tip"));
    set(&mut root, "objects/CubeFigure/driven_channels/0/control", Value::str("Nope"));
    assert_reported(&root, "is not a control");
}

#[test]
fn rule_14_offset_channels_and_pivots() {
    // each case changes a fresh root's figure
    let cases: &[Case] = &[
        (
            |f| {
                let channel = get(f, "driven_channels/0").clone();
                list(f, "offset_channels").push(channel);
            },
            "appears twice in driven_channels",
        ),
        (
            |f| {
                let channel = get(f, "offset_channels/0").clone();
                list(f, "offset_channels").push(channel);
            },
            "appears twice",
        ),
        (|f| set(f, "offset_channels/0/bone", Value::str("nope")), "is not a bone"),
        (|f| set(f, "offset_channels/0/control", Value::str("Nope")), "is not a control"),
        (|f| set(f, "offset_channels/0/control", Value::str("tip:XRotate")), "reads no bone"),
        // through others: the slider Happy, which Smile and so upper's offset read, made to read a bone
        (
            |f| {
                list(control(f, "CubeFigure:Happy"), "inputs").push(j(
                    r#"{"op": "add", "source": {"bone": "lower", "channel": "rotation", "axis": "y"}, "scalar": 1.0,
                        "addend": 0.0}"#,
                ))
            },
            "reads no bone",
        ),
        (
            |f| {
                let pivot = get(f, "driven_pivots/0").clone();
                list(f, "driven_pivots").push(pivot);
            },
            "appears twice",
        ),
        (|f| set(f, "driven_pivots/0/bone", Value::str("nope")), "is not a bone"),
        (|f| set(f, "driven_pivots/0/control", Value::str("Nope")), "is not a control"),
    ];
    for (i, (mutate, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        mutate(at(&mut root, "objects/CubeFigure"));
        reported_in(&root, text, &format!("case {i} (text={text:?})"));
    }
    let mut root = d2b();
    valid(&root, "the sample");
    // a driven pivot's control may read bones (Genesis 9 Mouth's tongue centres read body_cbs_head_x25p)
    set(&mut root, "objects/CubeFigure/driven_pivots/0/control", Value::str("CubeFigure:Bend"));
    valid(&root, "a pivot driven by CubeFigure:Bend");
}

#[test]
fn rule_12_fitted_bone_sources() {
    // a fitted figure's controls may read the bones of the figure it is fitted to, not others
    let mut root = d2b();
    let mut shirt = get(&root, "objects/CubeFigure").clone();
    update(
        &mut shirt,
        j(r#"{"id": "Shirt", "name": "Shirt", "label": "Shirt", "conform_target": "CubeFigure", "driven_channels": [],
              "offset_channels": [], "driven_pivots": [], "hd": null, "morphs": [], "animation": null,
              "cache": null}"#),
    );
    list(&mut shirt, "skeleton").retain(|b| !is(b, "name", "tip"));
    list(&mut shirt, "pose").retain(|p| !is(p, "bone", "tip"));
    dict(&mut shirt, "skin/weights").0.retain(|(k, _)| k != "tip");
    set(
        &mut shirt,
        "controls",
        j(r#"[{"id": "Shirt:Fix", "label": "Fix", "group": "", "value": 0.0, "min": 0.0, "max": 1.0,
               "clamped": true, "slider": false,
               "inputs": [{"op": "add", "source": {"bone": "tip", "channel": "rotation", "axis": "x"},
                           "scalar": 1.0, "addend": 0.0}]}]"#),
    );
    set(&mut root, "objects/Shirt", shirt);
    list(&mut root, "manifest/objects")
        .push(j(r#"{"id": "Shirt", "type": "figure", "file": "objects/Shirt.json", "label": "Shirt"}"#));
    valid(&root, "the shirt's control reads the cube figure's bone tip");
    set(&mut root, "objects/Shirt/controls/0/inputs/0/source/bone", Value::str("elbow"));
    assert_reported(&root, "'elbow' is not a bone of the object or of the figures it is fitted to");
}

#[test]
fn rule_16_grafts() {
    let setup = d2b(); // RuleTest.setUp's root, which the cases leave alone
    // each case changes the cap (and its graft) of a fresh root
    let cases: &[Case] = &[
        (|c| set(c, "conform_target", Value::Null), "needs a conform_target"),
        (
            |c| drop(list(c, "graft/vertex_pairs/0").pop().expect("pop from an empty list")),
            "expected [own vertex, target vertex]",
        ),
        (|c| set(c, "graft/vertex_pairs/0/1", Value::Int(-1)), "expected [own vertex, target vertex]"),
        (|c| set(c, "graft/vertex_pairs/0/0", Value::Int(5)), "vertex 5 out of range"),
        (|c| set(c, "graft/vertex_pairs/1/0", Value::Int(0)), "appears in two pairs"),
        (|c| set(c, "graft/vertex_pairs/1/1", Value::Int(8)), "appears in two pairs"),
        (|c| set(c, "graft/vertex_pairs/0/1", Value::Int(12)), "target vertex 12 out of range"),
        (|c| list(c, "graft/hidden_faces").push(Value::Int(1)), "distinct"),
        (|c| list(c, "graft/hidden_faces").push(Value::Int(-1)), "not negative"),
        (|c| list(c, "graft/hidden_faces").push(Value::Int(10)), "face 10 out of range"),
    ];
    for (i, (mutate, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        mutate(at(&mut root, "objects/CubeCap"));
        reported_in(&root, text, &format!("case {i} (text={text:?})"));
    }
    // a graft's target-side checks use the target's mesh: the cube has 12 vertices and 10 faces
    let mut root = d2b();
    set(&mut root, "objects/CubeCap/graft/vertex_pairs/0/1", Value::Int(11));
    set(&mut root, "objects/CubeCap/graft/vertex_pairs/3/1", Value::Int(8));
    set(&mut root, "objects/CubeCap/graft/hidden_faces", j("[9, 0]"));
    valid(&root, "pairs to target vertices 11 and 8, hidden faces [9, 0]");
    let pair = get(&setup, "objects/CubeCap/graft/vertex_pairs/0");
    assert!(pair.py_eq(&j("[0, 8]")), "{}", pair.repr());
}

/// rule_17_shells' as_figure: the shell's object takes a figure's fields but its id and name, and keeps its shell
fn as_figure(o: &mut Value) {
    let shell = get(o, "shell").clone();
    let figure = sample(G, "cube_figure");
    let d = o.as_dict_mut().expect("an object");
    for (k, v) in figure.as_dict().expect("a figure").iter() {
        if k != "id" && k != "name" {
            d.insert(k, v.clone());
        }
    }
    d.insert("shell", shell);
}

#[test]
fn rule_17_shells() {
    // each case changes the paint (and its shell) of a fresh root
    let cases: &[Case] = &[
        (
            |o| {
                update(at(o, "mesh"), get(&sample(G, "box_prop"), "mesh").clone());
                update(at(o, "source"), j(r#"{"vertex_count": 8}"#));
            },
            "a shell is a prop without vertices",
        ),
        (as_figure, "a shell is a prop without vertices"),
        (|o| set(o, "shell/target", Value::str("CubePaint")), "a shell cannot copy itself"),
        (|o| set(o, "shell/materials/1", Value::Int(2)), "2 out of range (2 materials)"),
        (|o| set(o, "shell/materials/0", Value::Int(-1)), "-1 out of range"),
        (|o| set(o, "shell/target", Value::str("Nope")), "'Nope' is not an object in the package"),
        (
            |o| drop(list(o, "shell/materials").pop().expect("pop from an empty list")),
            "1 entries for 2 materials of 'CubeFigure'",
        ),
        (|o| list(o, "shell/face_groups").push(Value::Bool(true)), "3 entries for 2 face_groups of 'CubeFigure'"),
        (|o| set(o, "shell/offset", Value::Null), "expected number"),
    ];
    for (i, (mutate, text)) in cases.iter().enumerate() {
        let mut root = d2b();
        mutate(at(&mut root, "objects/CubePaint"));
        reported_in(&root, text, &format!("case {i} (text={text:?})"));
    }
    // a shell's target may not be a shell; hidden surfaces and remapped ones are fine
    let mut root = d2b();
    let mut other = get(&root, "objects/CubePaint").clone();
    update(&mut other, j(r#"{"id": "Paint2", "name": "Paint2"}"#));
    set(&mut other, "shell/target", Value::str("CubePaint"));
    set(&mut other, "shell/materials", j("[1, 0]"));
    set(&mut root, "objects/Paint2", other);
    list(&mut root, "manifest/objects")
        .push(j(r#"{"id": "Paint2", "type": "prop", "file": "objects/Paint2.json", "label": "Paint 2"}"#));
    assert_reported(&root, "'CubePaint' is itself a shell");
    set(&mut root, "objects/Paint2/shell/target", Value::str("CubeFigure"));
    valid(&root, "Paint2 a shell of CubeFigure");
}
