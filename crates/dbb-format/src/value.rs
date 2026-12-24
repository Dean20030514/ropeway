// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Records as the Python code held them (plan item 29.2): JSON's values with Python's distinctions (an int is not a
//! float, a bool is neither), dicts in insertion order, and two kinds JSON does not have: an array read from an array
//! file ([`Arr`], where the Python reader made lists) and a Python object of another type ([`Other`], a tuple, a set,
//! numpy's int64...), which the validator reports where the format expects JSON, as the Python one did.

use crate::num::{self, Num};
use crate::text;

#[derive(Clone, Debug)]
pub enum Value {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(String),
    List(Vec<Value>),
    Dict(Dict),
    Arr(Box<Arr>),
    Other(Box<Other>),
}

/// A Python object that is no JSON value: its type's name, and for a tuple its items (json.dumps writes it as a list)
#[derive(Clone, Debug)]
pub struct Other {
    pub type_name: String,
    pub items: Option<Vec<Value>>,
    /// `repr(o)`, for messages
    pub repr: String,
}

/// A dict: keys in insertion order (a key set again keeps its place, as in Python)
#[derive(Clone, Debug, Default)]
pub struct Dict(pub Vec<(String, Value)>);

impl Dict {
    pub fn new() -> Dict {
        Dict(Vec::new())
    }

    pub fn get(&self, key: &str) -> Option<&Value> {
        self.0.iter().find(|(k, _)| k == key).map(|(_, v)| v)
    }

    pub fn get_mut(&mut self, key: &str) -> Option<&mut Value> {
        self.0.iter_mut().find(|(k, _)| k == key).map(|(_, v)| v)
    }

    pub fn contains(&self, key: &str) -> bool {
        self.0.iter().any(|(k, _)| k == key)
    }

    /// `d[key] = value`
    pub fn insert(&mut self, key: impl Into<String>, value: Value) {
        let key = key.into();
        match self.get_mut(&key) {
            Some(slot) => *slot = value,
            None => self.0.push((key, value)),
        }
    }

    /// A new key at the end, without looking for it first (a reader that already knows it is new)
    pub fn push(&mut self, key: String, value: Value) {
        self.0.push((key, value));
    }

    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    pub fn keys(&self) -> impl Iterator<Item = &str> {
        self.0.iter().map(|(k, _)| k.as_str())
    }

    pub fn iter(&self) -> impl Iterator<Item = (&str, &Value)> {
        self.0.iter().map(|(k, v)| (k.as_str(), v))
    }
}

/// An array of an array file (spec/FORMAT.md "Array files") where its Block was, as read: the Python reader made
/// lists of it (`Arr::to_lists` gives those), readers that want the bytes take them as they are.
#[derive(Clone, Debug)]
pub enum Arr {
    /// Mesh.vertices: x, y, z of each vertex
    Vec3(Vec<f64>),
    /// Mesh.faces, UVSet.face_indices: the corner count of each face, then every corner, face after face
    Polys { sizes: Vec<u32>, corners: Vec<u32> },
    /// Mesh.face_group_indices, Mesh.face_materials
    Ints(Vec<u32>),
    /// UVSet.coords: u, v of each coordinate
    Vec2(Vec<f32>),
    /// Skin.weights of a bone: vertex indices, weights
    Weights { indices: Vec<u32>, weights: Vec<f32> },
    /// Morph.deltas: vertex indices, x, y, z offsets of each
    Deltas { indices: Vec<u32>, offsets: Vec<f32> },
}

impl Arr {
    /// Items of the list it stands for
    pub fn len(&self) -> usize {
        match self {
            Arr::Vec3(v) => v.len() / 3,
            Arr::Polys { sizes, .. } => sizes.len(),
            Arr::Ints(v) => v.len(),
            Arr::Vec2(v) => v.len() / 2,
            Arr::Weights { indices, .. } | Arr::Deltas { indices, .. } => indices.len(),
        }
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// The list the Python reader made of it
    pub fn to_lists(&self) -> Vec<Value> {
        let floats = |xs: &[f64]| Value::List(xs.iter().map(|&x| Value::Float(x)).collect());
        match self {
            Arr::Vec3(v) => v.chunks_exact(3).map(floats).collect(),
            Arr::Polys { sizes, corners } => {
                let mut out = Vec::with_capacity(sizes.len());
                let mut at = 0usize;
                for &n in sizes {
                    let n = n as usize;
                    out.push(Value::List(corners[at..at + n].iter().map(|&c| Value::Int(c.into())).collect()));
                    at += n;
                }
                out
            }
            Arr::Ints(v) => v.iter().map(|&i| Value::Int(i.into())).collect(),
            Arr::Vec2(v) => v.chunks_exact(2).map(|c| floats(&[c[0].into(), c[1].into()])).collect(),
            Arr::Weights { indices, weights } => indices
                .iter()
                .zip(weights)
                .map(|(&i, &w)| Value::List(vec![Value::Int(i.into()), Value::Float(w.into())]))
                .collect(),
            Arr::Deltas { indices, offsets } => indices
                .iter()
                .zip(offsets.chunks_exact(3))
                .map(|(&i, d)| {
                    Value::List(vec![
                        Value::Int(i.into()),
                        Value::Float(d[0].into()),
                        Value::Float(d[1].into()),
                        Value::Float(d[2].into()),
                    ])
                })
                .collect(),
        }
    }
}

impl Value {
    pub fn str(s: impl Into<String>) -> Value {
        Value::Str(s.into())
    }

    /// `type(v).__name__`
    pub fn type_name(&self) -> &str {
        match self {
            Value::Null => "NoneType",
            Value::Bool(_) => "bool",
            Value::Int(_) => "int",
            Value::Float(_) => "float",
            Value::Str(_) => "str",
            Value::List(_) | Value::Arr(_) => "list",
            Value::Dict(_) => "dict",
            Value::Other(o) => &o.type_name,
        }
    }

    pub fn is_null(&self) -> bool {
        matches!(self, Value::Null)
    }

    pub fn as_str(&self) -> Option<&str> {
        match self {
            Value::Str(s) => Some(s),
            _ => None,
        }
    }

    pub fn as_dict(&self) -> Option<&Dict> {
        match self {
            Value::Dict(d) => Some(d),
            _ => None,
        }
    }

    pub fn as_dict_mut(&mut self) -> Option<&mut Dict> {
        match self {
            Value::Dict(d) => Some(d),
            _ => None,
        }
    }

    /// A list (not one read from an array file)
    pub fn as_list(&self) -> Option<&Vec<Value>> {
        match self {
            Value::List(l) => Some(l),
            _ => None,
        }
    }

    /// `isinstance(v, list)`
    pub fn is_list(&self) -> bool {
        matches!(self, Value::List(_) | Value::Arr(_))
    }

    /// An int (not a bool)
    pub fn as_int(&self) -> Option<i64> {
        match self {
            Value::Int(i) => Some(*i),
            _ => None,
        }
    }

    /// An int or a float (not a bool), as Python's arithmetic sees it
    pub fn num(&self) -> Option<Num> {
        match self {
            Value::Int(i) => Some(Num::Int(*i)),
            Value::Float(f) => Some(Num::Float(*f)),
            _ => None,
        }
    }

    /// A bool, an int or a float as a number (`True + 0`): comparisons in the rules see bools as ints, as Python does
    pub fn num_or_bool(&self) -> Option<Num> {
        match self {
            Value::Bool(b) => Some(Num::Int(i64::from(*b))),
            _ => self.num(),
        }
    }

    /// `d.get(key)` of a dict (None for anything else, and for a missing key)
    pub fn get(&self, key: &str) -> Option<&Value> {
        self.as_dict().and_then(|d| d.get(key))
    }

    /// `d.get(key)` with JSON null as missing (`d.get(key) is not None`)
    pub fn get_some(&self, key: &str) -> Option<&Value> {
        self.get(key).filter(|v| !v.is_null())
    }

    /// `len(v)` of a str, list or dict
    pub fn len(&self) -> usize {
        match self {
            Value::Str(s) => s.chars().count(),
            Value::List(l) => l.len(),
            Value::Dict(d) => d.len(),
            Value::Arr(a) => a.len(),
            Value::Other(o) => o.items.as_ref().map_or(0, Vec::len),
            _ => 0,
        }
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// `bool(v)`
    pub fn truthy(&self) -> bool {
        match self {
            Value::Null => false,
            Value::Bool(b) => *b,
            Value::Int(i) => *i != 0,
            Value::Float(f) => *f != 0.0,
            Value::Str(s) => !s.is_empty(),
            Value::List(l) => !l.is_empty(),
            Value::Dict(d) => !d.is_empty(),
            Value::Arr(a) => !a.is_empty(),
            Value::Other(o) => o.items.as_ref().is_none_or(|i| !i.is_empty()),
        }
    }

    /// `repr(v)`
    pub fn repr(&self) -> String {
        match self {
            Value::Null => "None".into(),
            Value::Bool(true) => "True".into(),
            Value::Bool(false) => "False".into(),
            Value::Int(i) => i.to_string(),
            Value::Float(f) => num::repr(*f),
            Value::Str(s) => text::repr_str(s),
            Value::List(l) => list_repr(l),
            Value::Arr(a) => list_repr(&a.to_lists()),
            Value::Dict(d) => {
                let items: Vec<String> = d.iter().map(|(k, v)| format!("{}: {}", text::repr_str(k), v.repr())).collect();
                format!("{{{}}}", items.join(", "))
            }
            Value::Other(o) => o.repr.clone(),
        }
    }

    /// `str(v)` (`f"{v}"`)
    pub fn py_str(&self) -> String {
        match self {
            Value::Str(s) => s.clone(),
            _ => self.repr(),
        }
    }

    /// `a == b` as Python compares JSON values: numbers by value (a bool as 0 or 1), lists item by item, dicts by
    /// their items
    pub fn py_eq(&self, other: &Value) -> bool {
        if let (Some(a), Some(b)) = (self.num_or_bool(), other.num_or_bool()) {
            return a == b;
        }
        match (self, other) {
            (Value::Null, Value::Null) => true,
            (Value::Str(a), Value::Str(b)) => a == b,
            (Value::List(_) | Value::Arr(_), Value::List(_) | Value::Arr(_)) => {
                let (a, b) = (self.items(), other.items());
                a.len() == b.len() && a.iter().zip(b.iter()).all(|(x, y)| x.py_eq(y))
            }
            (Value::Dict(a), Value::Dict(b)) => {
                a.len() == b.len() && a.iter().all(|(k, v)| b.get(k).is_some_and(|w| v.py_eq(w)))
            }
            _ => false,
        }
    }

    /// The items of a list (an array file's as the lists Python made of it)
    pub fn items(&self) -> std::borrow::Cow<'_, [Value]> {
        match self {
            Value::List(l) => std::borrow::Cow::Borrowed(l.as_slice()),
            Value::Arr(a) => std::borrow::Cow::Owned(a.to_lists()),
            _ => std::borrow::Cow::Owned(Vec::new()),
        }
    }
}

fn list_repr(items: &[Value]) -> String {
    let items: Vec<String> = items.iter().map(Value::repr).collect();
    format!("[{}]", items.join(", "))
}

/// `repr(xs)` of a list of str (`f"{sorted(...)}"` in messages)
pub fn str_list_repr<S: AsRef<str>>(xs: &[S]) -> String {
    let items: Vec<String> = xs.iter().map(|s| text::repr_str(s.as_ref())).collect();
    format!("[{}]", items.join(", "))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reprs_are_pythons() {
        let d = Value::Dict(Dict(vec![
            ("a".into(), Value::List(vec![Value::Int(1), Value::Float(2.0), Value::Float(1e-5)])),
            ("b'".into(), Value::Null),
            ("c".into(), Value::Bool(true)),
        ]));
        assert_eq!(d.repr(), "{'a': [1, 2.0, 1e-05], \"b'\": None, 'c': True}");
        assert_eq!(Value::str("it's").repr(), "\"it's\"");
        assert_eq!(Value::Float(1e16).py_str(), "1e+16");
        assert_eq!(Value::str("x").py_str(), "x");
        assert_eq!(str_list_repr(&["a", "b"]), "['a', 'b']");
        assert_eq!(str_list_repr::<&str>(&[]), "[]");
    }

    #[test]
    fn equality_and_truth_are_pythons() {
        assert!(Value::Int(1).py_eq(&Value::Float(1.0)));
        assert!(Value::Bool(true).py_eq(&Value::Int(1)));
        assert!(!Value::Int(1).py_eq(&Value::str("1")));
        let row = Value::List(vec![Value::Int(0), Value::Float(0.0), Value::Int(0), Value::Float(1.0)]);
        assert!(row.py_eq(&Value::List(vec![Value::Int(0), Value::Int(0), Value::Int(0), Value::Int(1)])));
        assert!(!Value::Float(0.0).truthy() && Value::str(" ").truthy() && !Value::Dict(Dict::new()).truthy());
        let mut d = Dict::new();
        d.insert("x", Value::Int(1));
        d.insert("y", Value::Int(2));
        d.insert("x", Value::Int(3));
        assert_eq!(d.keys().collect::<Vec<_>>(), ["x", "y"]);
        assert!(d.get("x").unwrap().py_eq(&Value::Int(3)));
    }

    #[test]
    fn arrays_read_back_as_pythons_lists() {
        let faces = Arr::Polys { sizes: vec![3, 4], corners: vec![0, 1, 2, 2, 1, 3, 4] };
        assert_eq!(Value::Arr(Box::new(faces)).repr(), "[[0, 1, 2], [2, 1, 3, 4]]");
        let deltas = Arr::Deltas { indices: vec![7], offsets: vec![0.5, -1.0, 0.25] };
        assert_eq!(Value::Arr(Box::new(deltas)).repr(), "[[7, 0.5, -1.0, 0.25]]");
        let uv = Arr::Vec2(vec![0.1, 0.5]);
        assert_eq!(uv.to_lists()[0].repr(), format!("[{}, 0.5]", num::repr(f64::from(0.1f32))));
        assert_eq!(Value::Arr(Box::new(Arr::Vec3(vec![0.0; 6]))).len(), 2);
    }
}
