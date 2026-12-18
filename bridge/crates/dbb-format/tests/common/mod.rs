// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the integration tests share: a seeded random generator, closeness checks, numbers; synth's samples, paths
//! into records and validating them (plan item 29.2).

#![allow(dead_code)]

use dbb_format::json;
use dbb_format::num::Num;
use dbb_format::schema;
use dbb_format::value::{Dict, Value};
use std::collections::HashMap;
use std::path::Path;
use std::sync::{Mutex, OnceLock};

/// splitmix64: the same numbers on every platform
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Rng {
        Rng(seed)
    }

    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// in [0, 1)
    pub fn random(&mut self) -> f64 {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64
    }

    pub fn uniform(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.random()
    }

    /// in [lo, hi]
    pub fn int(&mut self, lo: i64, hi: i64) -> i64 {
        lo + (self.next() % ((hi - lo + 1) as u64)) as i64
    }

    pub fn floats<const N: usize>(&mut self, a: f64, b: f64) -> [f64; N] {
        std::array::from_fn(|_| self.uniform(a, b))
    }
}

pub fn f<const N: usize>(xs: [f64; N]) -> [Num; N] {
    xs.map(Num::Float)
}

pub fn i<const N: usize>(xs: [i64; N]) -> [Num; N] {
    xs.map(Num::Int)
}

pub fn fs(ns: &[Num]) -> Vec<f64> {
    ns.iter().map(|n| n.f()).collect()
}

#[track_caller]
pub fn close(a: &[f64], b: &[f64], tol: f64) {
    assert_eq!(a.len(), b.len(), "{a:?} vs {b:?}");
    for (x, y) in a.iter().zip(b) {
        assert!((x - y).abs() <= tol, "{a:?} vs {b:?} (tolerance {tol})");
    }
}

#[track_caller]
pub fn close_n(a: &[Num], b: &[Num], tol: f64) {
    close(&fs(a), &fs(b), tol)
}

#[track_caller]
pub fn close_rows<const C: usize>(a: &[[Num; C]], b: &[[Num; C]], tol: f64) {
    assert_eq!(a.len(), b.len());
    for (x, y) in a.iter().zip(b) {
        close_n(x, y, tol);
    }
}

pub fn unit_quat(rng: &mut Rng) -> [Num; 4] {
    let q: [f64; 4] = rng.floats(-1.0, 1.0);
    let n = q.iter().map(|x| x * x).sum::<f64>().sqrt();
    f(q.map(|x| x / n))
}

// ---- records (plan item 29.2): synth's samples, paths into records, validating ----

/// The JSON synth wrote for a group: `target/synth-fixtures/<group>.json` in the Cargo workspace (the repository root
/// above `bridge`, root plan item 56), written by `tests/synth_fixtures.py` from `tests/fixture_<group>.py` (synth
/// stays Python until plan item 29.4). Parsed once per test binary, cloned per call.
pub fn fixture(group: &str) -> Value {
    static CACHE: OnceLock<Mutex<HashMap<String, Value>>> = OnceLock::new();
    let mut cache = CACHE.get_or_init(Default::default).lock().unwrap_or_else(|e| e.into_inner());
    if let Some(v) = cache.get(group) {
        return v.clone();
    }
    let fixtures = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../target/synth-fixtures");
    let path = fixtures.join(format!("{group}.json"));
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| {
        panic!(
            "{}: {e}; write it with `python -I tests/synth_fixtures.py {group}` (cargo xtask check does this before \
             cargo test)",
            path.display()
        )
    });
    let v = json::loads(&text, &|c| format!("{c} in a fixture")).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    cache.insert(group.to_string(), v.clone());
    v
}

/// One sample of a group's fixture: `fixture(group)[name]`
#[track_caller]
pub fn sample(group: &str, name: &str) -> Value {
    fixture(group).get(name).unwrap_or_else(|| panic!("no sample {name:?} in fixture {group:?}")).clone()
}

/// A JSON literal as a record value: `j(r#"{"op": "add", "scalar": 1.0}"#)` (1 is an int, 1.0 a float, as in Python)
#[track_caller]
pub fn j(text: &str) -> Value {
    json::loads(text, &|c| format!("{c} is not JSON")).unwrap_or_else(|e| panic!("{e}: {text}"))
}

/// The steps of a path: keys and list indexes separated by '/', a negative index counts from the end
/// ("objects/CubeFigure/mesh/faces/0", "objects/CubeFigure/morphs/-1")
fn steps(path: &str) -> impl Iterator<Item = &str> {
    path.split('/').filter(|s| !s.is_empty())
}

fn index(list_len: usize, step: &str, path: &str) -> usize {
    let i: i64 = step.parse().unwrap_or_else(|_| panic!("{path}: {step:?} is no list index"));
    let at = if i < 0 { list_len as i64 + i } else { i };
    assert!(0 <= at && (at as usize) < list_len, "{path}: index {i} out of range ({list_len} items)");
    at as usize
}

/// `root[a][b]...` by a path (see `steps`); the root for ""
#[track_caller]
pub fn get<'a>(root: &'a Value, path: &str) -> &'a Value {
    let mut v = root;
    for step in steps(path) {
        v = match v {
            Value::Dict(d) => d.get(step).unwrap_or_else(|| panic!("{path}: no key {step:?}")),
            Value::List(l) => &l[index(l.len(), step, path)],
            other => panic!("{path}: {step:?} inside a {}", other.type_name()),
        };
    }
    v
}

/// The value at a path, to change it in place
#[track_caller]
pub fn at<'a>(root: &'a mut Value, path: &str) -> &'a mut Value {
    let mut v = root;
    for step in steps(path) {
        v = match v {
            Value::Dict(d) => d.get_mut(step).unwrap_or_else(|| panic!("{path}: no key {step:?}")),
            Value::List(l) => {
                let i = index(l.len(), step, path);
                &mut l[i]
            }
            other => panic!("{path}: {step:?} inside a {}", other.type_name()),
        };
    }
    v
}

fn split_last(path: &str) -> (&str, &str) {
    let path = path.trim_end_matches('/');
    match path.rfind('/') {
        Some(i) => (&path[..i], &path[i + 1..]),
        None => ("", path),
    }
}

/// `parent[key] = value`: a dict key (a new one goes last, an old one keeps its place) or a list item
#[track_caller]
pub fn set(root: &mut Value, path: &str, value: Value) {
    let (parent, last) = split_last(path);
    match at(root, parent) {
        Value::Dict(d) => d.insert(last, value),
        Value::List(l) => {
            let i = index(l.len(), last, path);
            l[i] = value;
        }
        other => panic!("{path}: cannot set inside a {}", other.type_name()),
    }
}

/// `del parent[key]` (dict) or `parent.pop(index)` (list): the value taken away
#[track_caller]
pub fn remove(root: &mut Value, path: &str) -> Value {
    let (parent, last) = split_last(path);
    match at(root, parent) {
        Value::Dict(d) => {
            let i = d.0.iter().position(|(k, _)| k == last).unwrap_or_else(|| panic!("{path}: no key {last:?}"));
            d.0.remove(i).1
        }
        Value::List(l) => {
            let i = index(l.len(), last, path);
            l.remove(i)
        }
        other => panic!("{path}: cannot remove from a {}", other.type_name()),
    }
}

/// The list at a path, to push, pop, reverse... it
#[track_caller]
pub fn list<'a>(root: &'a mut Value, path: &str) -> &'a mut Vec<Value> {
    match at(root, path) {
        Value::List(l) => l,
        other => panic!("{path}: a {}, not a list", other.type_name()),
    }
}

/// The dict at a path
#[track_caller]
pub fn dict<'a>(root: &'a mut Value, path: &str) -> &'a mut Dict {
    match at(root, path) {
        Value::Dict(d) => d,
        other => panic!("{path}: a {}, not a dict", other.type_name()),
    }
}

/// `schema.validate_package_data(root["manifest"], root["objects"], strict)` for a root {"manifest", "objects"}
/// (tests/_support.py's validate_root)
#[track_caller]
pub fn validate_root(root: &Value, strict: bool) -> Vec<String> {
    let objects = match root.get("objects") {
        Some(Value::Dict(d)) => d.clone(),
        None => Dict::new(),
        Some(other) => panic!("objects: a {}", other.type_name()),
    };
    schema::validate_package_data(get(root, "manifest"), &objects, strict).expect("validate_package_data raised")
}

/// Some error contains `text` (Python's `any(text in e for e in errors)`)
#[track_caller]
pub fn reported(errors: &[String], text: &str) {
    assert!(errors.iter().any(|e| e.contains(text)), "{text:?} not in {errors:#?}");
}
