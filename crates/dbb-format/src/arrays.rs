// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The array file of an Object: its large arrays in binary (spec/FORMAT.md "Array files"; plan item 15.3; was
//! `src/dbb_format/arrays.py`, plan item 29.2).
//!
//! `objects/<id>.bin` sits next to `objects/<id>.json`. In the JSON file each array listed in FIELDS holds a Block
//! (`{"offset": bytes into the array file, "count": items}`); readers put the array back in its place ([`Arr`]), so
//! everything after reading sees the Object record the tables describe. Little-endian, no header:
//!
//! - Mesh.vertices: count x 3 float64.
//! - Mesh.faces: count uint32 corner counts, then every corner's vertex index (uint32), face after face.
//! - Mesh.face_group_indices, Mesh.face_materials: count uint32.
//! - UVSet.coords: count x 2 float32.
//! - UVSet.face_indices: every corner's coordinate index (uint32), face after face; count is the number of faces,
//!   and Mesh.faces gives each face's corners.
//! - Skin.weights, each bone: count uint32 vertex indices, then count float32 weights.
//! - Morph.deltas: count uint32 vertex indices, then count x 3 float32 offsets.

use crate::schema;
use crate::value::{Arr, Dict, Value};
use crate::{Error, Result};

pub const SUFFIX: &str = ".bin";
/// every Block starts at a multiple of 4 bytes; Mesh.vertices (float64) at a multiple of 8
pub const ALIGN: i64 = 4;
pub const FIELDS: [&str; 8] = [
    "Mesh.vertices",
    "Mesh.faces",
    "Mesh.face_group_indices",
    "Mesh.face_materials",
    "UVSet.coords",
    "UVSet.face_indices",
    "Skin.weights",
    "Morph.deltas",
];

pub fn file_name(object_id: &str) -> String {
    format!("objects/{object_id}{SUFFIX}")
}

// ------------------------------------------------------------------ writing

/// What `array.array(code, ...)` raised for a value it cannot hold
fn unsigned(v: &Value) -> Result<u32> {
    match v {
        Value::Int(i) if *i < 0 => Err(Error::Overflow("unsigned int is less than minimum".into())),
        Value::Int(i) => u32::try_from(*i).map_err(|_| Error::Overflow("unsigned int is greater than maximum".into())),
        Value::Bool(b) => Ok(u32::from(*b)),
        other => Err(Error::Type(format!("'{}' object cannot be interpreted as an integer", other.type_name()))),
    }
}

fn double(v: &Value) -> Result<f64> {
    match v.num_or_bool() {
        Some(n) => Ok(n.f()),
        None => Err(Error::Type(format!("must be real number, not {}", v.type_name()))),
    }
}

fn single(v: &Value) -> Result<f32> {
    double(v).map(|x| x as f32)
}

/// The rows of a list (each a list), or TypeError
fn rows(v: &Value) -> Result<Vec<&[Value]>> {
    let Some(items) = v.as_list() else {
        return Err(Error::Type(format!("'{}' object is not iterable", v.type_name())));
    };
    items
        .iter()
        .map(|r| match r {
            Value::List(l) => Ok(l.as_slice()),
            Value::Other(o) if o.items.is_some() => Ok(o.items.as_deref().expect("items")),
            other => Err(Error::Type(format!("'{}' object is not iterable", other.type_name()))),
        })
        .collect()
}

fn flat<'a>(v: &'a Value) -> Result<&'a [Value]> {
    match v {
        Value::List(l) => Ok(l),
        Value::Other(o) if o.items.is_some() => Ok(o.items.as_deref().expect("items")),
        other => Err(Error::Type(format!("'{}' object is not iterable", other.type_name()))),
    }
}

struct Writer {
    out: Vec<u8>,
}

impl Writer {
    fn block(&self, offset: usize, count: usize) -> Value {
        let mut d = Dict::new();
        d.push("offset".into(), Value::Int(offset as i64));
        d.push("count".into(), Value::Int(count as i64));
        Value::Dict(d)
    }

    fn u32s(&mut self, xs: impl IntoIterator<Item = u32>) {
        for x in xs {
            self.out.extend_from_slice(&x.to_le_bytes());
        }
    }

    fn f32s(&mut self, xs: impl IntoIterator<Item = f32>) {
        for x in xs {
            self.out.extend_from_slice(&x.to_le_bytes());
        }
    }

    fn vertices(&mut self, v: &Value) -> Result<Value> {
        let pad = (8 - self.out.len() % 8) % 8;
        self.out.resize(self.out.len() + pad, 0);
        let offset = self.out.len();
        let count = match v {
            Value::Arr(a) => match &**a {
                Arr::Vec3(xs) => {
                    for x in xs {
                        self.out.extend_from_slice(&x.to_le_bytes());
                    }
                    xs.len() / 3
                }
                _ => return Err(Error::Type("Mesh.vertices holds another kind of array".into())),
            },
            _ => {
                let rs = rows(v)?;
                for r in &rs {
                    for x in *r {
                        self.out.extend_from_slice(&double(x)?.to_le_bytes());
                    }
                }
                rs.len()
            }
        };
        Ok(self.block(offset, count))
    }

    /// Mesh.faces (sizes, then corners) or UVSet.face_indices (corners only)
    fn polys(&mut self, v: &Value, with_sizes: bool) -> Result<Value> {
        let offset = self.out.len();
        let count = match v {
            Value::Arr(a) => match &**a {
                Arr::Polys { sizes, corners } => {
                    if with_sizes {
                        self.u32s(sizes.iter().copied());
                    }
                    self.u32s(corners.iter().copied());
                    sizes.len()
                }
                _ => return Err(Error::Type("a list of faces holds another kind of array".into())),
            },
            _ => {
                let rs = rows(v)?;
                if with_sizes {
                    for r in &rs {
                        let n = u32::try_from(r.len()).map_err(|_| Error::Overflow("unsigned int is greater than maximum".into()))?;
                        self.out.extend_from_slice(&n.to_le_bytes());
                    }
                }
                for r in &rs {
                    for x in *r {
                        self.out.extend_from_slice(&unsigned(x)?.to_le_bytes());
                    }
                }
                rs.len()
            }
        };
        Ok(self.block(offset, count))
    }

    fn ints(&mut self, v: &Value) -> Result<Value> {
        let offset = self.out.len();
        let count = match v {
            Value::Arr(a) => match &**a {
                Arr::Ints(xs) => {
                    self.u32s(xs.iter().copied());
                    xs.len()
                }
                _ => return Err(Error::Type("a list of indices holds another kind of array".into())),
            },
            _ => {
                let xs = flat(v)?;
                for x in xs {
                    self.out.extend_from_slice(&unsigned(x)?.to_le_bytes());
                }
                xs.len()
            }
        };
        Ok(self.block(offset, count))
    }

    fn coords(&mut self, v: &Value) -> Result<Value> {
        let offset = self.out.len();
        let count = match v {
            Value::Arr(a) => match &**a {
                Arr::Vec2(xs) => {
                    self.f32s(xs.iter().copied());
                    xs.len() / 2
                }
                _ => return Err(Error::Type("UVSet.coords holds another kind of array".into())),
            },
            _ => {
                let rs = rows(v)?;
                for r in &rs {
                    for x in *r {
                        self.out.extend_from_slice(&single(x)?.to_le_bytes());
                    }
                }
                rs.len()
            }
        };
        Ok(self.block(offset, count))
    }

    /// Skin.weights of a bone (`width` 1) or Morph.deltas (`width` 3): indices, then the numbers of each row
    fn indexed(&mut self, v: &Value, width: usize) -> Result<Value> {
        let offset = self.out.len();
        let count = match v {
            Value::Arr(a) => match (&**a, width) {
                (Arr::Weights { indices, weights }, 1) => {
                    self.u32s(indices.iter().copied());
                    self.f32s(weights.iter().copied());
                    indices.len()
                }
                (Arr::Deltas { indices, offsets }, 3) => {
                    self.u32s(indices.iter().copied());
                    self.f32s(offsets.iter().copied());
                    indices.len()
                }
                _ => return Err(Error::Type("an indexed list holds another kind of array".into())),
            },
            _ => {
                let rs = rows(v)?;
                for r in &rs {
                    let first = r.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
                    self.out.extend_from_slice(&unsigned(first)?.to_le_bytes());
                }
                for r in &rs {
                    if width == 1 && r.len() != 2 {
                        let what = if r.len() < 2 { "not enough" } else { "too many" };
                        return Err(Error::Value(format!("{what} values to unpack (expected 2, got {})", r.len())));
                    }
                    for x in &r[1..] {
                        self.out.extend_from_slice(&single(x)?.to_le_bytes());
                    }
                }
                rs.len()
            }
        };
        Ok(self.block(offset, count))
    }
}

fn take_dict(v: &mut Value) -> Result<&mut Dict> {
    let name = v.type_name().to_string();
    v.as_dict_mut().ok_or_else(|| Error::Type(format!("'{name}' object is not subscriptable")))
}

fn field<'a>(d: &'a mut Dict, key: &str) -> Result<&'a mut Value> {
    d.get_mut(key).ok_or_else(|| Error::Key(key.into()))
}

/// (record, bytes): the Object `obj` with its FIELDS as Blocks, and its array file. `obj` must be valid
/// (write_package validates first): indices fit uint32, numbers are finite.
pub fn encode(mut obj: Value) -> Result<(Value, Vec<u8>)> {
    let mut w = Writer { out: Vec::new() };
    let rec = take_dict(&mut obj)?;
    let mesh = take_dict(field(rec, "mesh")?)?;
    let v = w.vertices(field(mesh, "vertices")?)?;
    *field(mesh, "vertices")? = v;
    let v = w.polys(field(mesh, "faces")?, true)?;
    *field(mesh, "faces")? = v;
    for name in ["face_group_indices", "face_materials"] {
        let v = w.ints(field(mesh, name)?)?;
        *field(mesh, name)? = v;
    }
    let sets = field(mesh, "uv_sets")?;
    let n_sets = flat(sets)?.len();
    for k in 0..n_sets {
        let uv = match sets {
            Value::List(l) => take_dict(&mut l[k])?,
            _ => return Err(Error::Type("Mesh.uv_sets is not a list".into())),
        };
        let v = w.coords(field(uv, "coords")?)?;
        *field(uv, "coords")? = v;
        let v = w.polys(field(uv, "face_indices")?, false)?;
        *field(uv, "face_indices")? = v;
    }
    if let Some(skin @ Value::Dict(_)) = rec.get_mut("skin") {
        let weights = take_dict(field(take_dict(skin)?, "weights")?)?;
        for (_, ws) in weights.0.iter_mut() {
            *ws = w.indexed(ws, 1)?;
        }
    }
    let morphs = field(rec, "morphs")?;
    let n_morphs = flat(morphs)?.len();
    for k in 0..n_morphs {
        let m = match morphs {
            Value::List(l) => take_dict(&mut l[k])?,
            _ => return Err(Error::Type("Object.morphs is not a list".into())),
        };
        let v = w.indexed(field(m, "deltas")?, 3)?;
        *field(m, "deltas")? = v;
    }
    Ok((obj, w.out))
}

// ------------------------------------------------------------------ reading

struct Reader<'a> {
    data: &'a [u8],
    path: &'a str,
    errors: &'a mut Vec<String>,
    strict: bool,
}

impl Reader<'_> {
    /// (offset, count) of a valid Block whose `count` items of `item_bytes(count)` bytes lie inside the file, else
    /// None with the problem in errors.
    fn block(&mut self, value: &Value, where_: &str, item_bytes: impl Fn(i128) -> i128, align: i64) -> Option<(usize, usize)> {
        let path = format!("{}.{where_}", self.path);
        if !matches!(value, Value::Dict(_)) {
            let what = if value.is_list() { "an array" } else { value.type_name() };
            self.errors.push(format!("{path}: expected a Block (the array lives in the array file), found {what}"));
            return None;
        }
        let before = self.errors.len();
        schema::check_record(value, "Block", &path, self.errors, self.strict).expect("Block is a record");
        if self.errors.len() > before {
            return None;
        }
        let offset = value.get("offset").and_then(Value::as_int).expect("checked");
        let count = value.get("count").and_then(Value::as_int).expect("checked");
        if offset < 0 || count < 0 {
            self.errors.push(format!("{path}: offset and count must not be negative"));
            return None;
        }
        if offset % align != 0 {
            self.errors.push(format!("{path}: offset {offset} is not a multiple of {align}"));
            return None;
        }
        let size = item_bytes(i128::from(count));
        if i128::from(offset) + size > self.data.len() as i128 {
            self.errors.push(format!(
                "{path}: {size} bytes at {offset} run past the end of the array file ({} bytes)",
                self.data.len()
            ));
            return None;
        }
        Some((offset as usize, count as usize))
    }

    fn u32s(&self, offset: usize, n: usize) -> Vec<u32> {
        self.data[offset..offset + 4 * n].chunks_exact(4).map(|b| u32::from_le_bytes(b.try_into().expect("4"))).collect()
    }

    fn f32s(&self, offset: usize, n: usize) -> Vec<f32> {
        self.data[offset..offset + 4 * n].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().expect("4"))).collect()
    }

    fn f64s(&self, offset: usize, n: usize) -> Vec<f64> {
        self.data[offset..offset + 8 * n].chunks_exact(8).map(|b| f64::from_le_bytes(b.try_into().expect("8"))).collect()
    }
}

fn arr(a: Arr) -> Value {
    Value::Arr(Box::new(a))
}

/// Put the arrays of `data` (the array file) in place of the Blocks of `rec` (an Object read from its JSON file), in
/// place. A Block that cannot be read is left as it is, with the problem in `errors` (validation then reports the
/// field's type too). Records of the wrong shape are left to validation.
pub fn decode(rec: &mut Value, data: &[u8], path: &str, errors: &mut Vec<String>, strict: bool) {
    let mut r = Reader { data, path, errors, strict };
    // the corner count of each face, once Mesh.faces is read
    let mut sizes: Option<Vec<u32>> = None;
    if let Some(Value::Dict(mesh)) = rec.as_dict_mut().and_then(|d| d.get_mut("mesh")) {
        if let Some(v) = mesh.get_mut("vertices")
            && let Some((o, n)) = r.block(v, "mesh.vertices", |n| 24 * n, 8)
        {
            *v = arr(Arr::Vec3(r.f64s(o, 3 * n)));
        }
        if let Some(v) = mesh.get_mut("faces")
            && let Some((o, n)) = r.block(v, "mesh.faces", |n| 4 * n, ALIGN)
        {
            let counts = r.u32s(o, n);
            let corners: i128 = counts.iter().map(|&c| i128::from(c)).sum();
            if r.block(v, "mesh.faces", |n| 4 * (n + corners), ALIGN).is_some() {
                let flat = r.u32s(o + 4 * n, corners as usize);
                *v = arr(Arr::Polys { sizes: counts.clone(), corners: flat });
                sizes = Some(counts);
            }
        }
        for name in ["face_group_indices", "face_materials"] {
            if let Some(v) = mesh.get_mut(name)
                && let Some((o, n)) = r.block(v, &format!("mesh.{name}"), |n| 4 * n, ALIGN)
            {
                *v = arr(Arr::Ints(r.u32s(o, n)));
            }
        }
        if let Some(Value::List(sets)) = mesh.get_mut("uv_sets") {
            for (k, uv) in sets.iter_mut().enumerate() {
                let Value::Dict(uv) = uv else { continue };
                let where_ = format!("mesh.uv_sets[{k}]");
                if let Some(v) = uv.get_mut("coords")
                    && let Some((o, n)) = r.block(v, &format!("{where_}.coords"), |n| 8 * n, ALIGN)
                {
                    *v = arr(Arr::Vec2(r.f32s(o, 2 * n)));
                }
                if let Some(v) = uv.get_mut("face_indices") {
                    let Some(faces) = &sizes else {
                        r.errors.push(format!("{path}.{where_}.face_indices: cannot be read without mesh.faces"));
                        continue;
                    };
                    let total: i128 = faces.iter().map(|&c| i128::from(c)).sum();
                    let Some((o, n)) = r.block(v, &format!("{where_}.face_indices"), |_| 4 * total, ALIGN) else {
                        continue;
                    };
                    if n != faces.len() {
                        r.errors.push(format!(
                            "{path}.{where_}.face_indices: count {n}, but mesh.faces has {} faces",
                            faces.len()
                        ));
                        continue;
                    }
                    *v = arr(Arr::Polys { sizes: faces.clone(), corners: r.u32s(o, total as usize) });
                }
            }
        }
    }
    if let Some(Value::Dict(skin)) = rec.as_dict_mut().and_then(|d| d.get_mut("skin"))
        && let Some(Value::Dict(weights)) = skin.get_mut("weights")
    {
        for (bone, v) in weights.0.iter_mut() {
            let where_ = format!("skin.weights[{}]", crate::text::repr_str(bone));
            if let Some((o, n)) = r.block(v, &where_, |n| 8 * n, ALIGN) {
                *v = arr(Arr::Weights { indices: r.u32s(o, n), weights: r.f32s(o + 4 * n, n) });
            }
        }
    }
    if let Some(Value::List(morphs)) = rec.as_dict_mut().and_then(|d| d.get_mut("morphs")) {
        for (k, m) in morphs.iter_mut().enumerate() {
            let Value::Dict(m) = m else { continue };
            if let Some(v) = m.get_mut("deltas")
                && let Some((o, n)) = r.block(v, &format!("morphs[{k}].deltas"), |n| 16 * n, ALIGN)
            {
                *v = arr(Arr::Deltas { indices: r.u32s(o, n), offsets: r.f32s(o + 4 * n, 3 * n) });
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::json;

    fn parse(s: &str) -> Value {
        json::loads(s, &|n| n.to_string()).unwrap()
    }

    #[test]
    fn encoded_and_read_back() {
        let obj = parse(
            r#"{"id": "a", "mesh": {"vertices": [[0, 1, 2.5], [3, 4, 5]], "faces": [[0, 1, 0], [1, 0, 1, 0]],
            "face_group_indices": [0, 0], "face_materials": [0, 1],
            "uv_sets": [{"name": "m", "coords": [[0.5, 0.25]], "face_indices": [[0, 0, 0], [0, 0, 0, 0]]}]},
            "skin": {"weights": {"hip": [[0, 0.5], [1, 1.0]]}}, "morphs": [{"deltas": [[1, 0.5, 0, -1]]}]}"#,
        );
        let (rec, data) = encode(obj.clone()).unwrap();
        let mesh = rec.get("mesh").unwrap();
        assert_eq!(mesh.get("vertices").unwrap().repr(), "{'offset': 0, 'count': 2}");
        assert_eq!(mesh.get("faces").unwrap().repr(), "{'offset': 48, 'count': 2}");
        assert_eq!(data.len(), 48 + 4 * (2 + 7) + 8 + 8 + 8 + 4 * 7 + 16 + 16);
        let mut back = rec.clone();
        let mut errors = Vec::new();
        decode(&mut back, &data, "objects/a", &mut errors, true);
        assert!(errors.is_empty(), "{errors:?}");
        assert!(back.py_eq(&obj), "{}", back.repr());
        assert_eq!(back.get("mesh").unwrap().get("vertices").unwrap().repr(), "[[0.0, 1.0, 2.5], [3.0, 4.0, 5.0]]");
        // a second round writes the same bytes from the arrays read
        let (rec2, data2) = encode(back).unwrap();
        assert!(rec2.py_eq(&rec));
        assert_eq!(data2, data);
    }

    #[test]
    fn bad_blocks_are_named() {
        let mut rec = parse(
            r#"{"mesh": {"vertices": [], "faces": {"offset": 2, "count": 1}, "face_group_indices": {"offset": 0, "count": 9},
            "face_materials": {"offset": -4, "count": 1}, "uv_sets": [{"coords": {"offset": 0, "count": "x"},
            "face_indices": {"offset": 0, "count": 0}}]}}"#,
        );
        let mut errors = Vec::new();
        decode(&mut rec, &[0; 8], "objects/a", &mut errors, false);
        assert_eq!(
            errors,
            [
                "objects/a.mesh.vertices: expected a Block (the array lives in the array file), found an array",
                "objects/a.mesh.faces: offset 2 is not a multiple of 4",
                "objects/a.mesh.face_group_indices: 36 bytes at 0 run past the end of the array file (8 bytes)",
                "objects/a.mesh.face_materials: offset and count must not be negative",
                "objects/a.mesh.uv_sets[0].coords.count: expected integer",
                "objects/a.mesh.uv_sets[0].face_indices: cannot be read without mesh.faces",
            ]
        );
    }
}
