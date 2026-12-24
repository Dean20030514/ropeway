// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the generators share: records as [`Value`]s ([`dict!`](crate::dict), [`list!`](crate::list)), paths into
//! them, the parts most records have, and `pose` and `formula` of dbb-format on them.

use dbb_format::formula::{self as F, FErr, FResult, Id, Interner, Records};
use dbb_format::num::Num;
use dbb_format::pose::{self, ByName, M4};
use dbb_format::record::{field, item, matrix_value, num_value, number, rows, vec3};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, package};
use std::cell::RefCell;
use std::collections::HashMap;

/// (manifest, objects): a package's Manifest record and its Object records by id
pub type Package = (Value, Value);

pub const PLUGIN_VERSION: &str = "0.0.0-test";
pub const CREATED: &str = "2026-12-04T00:00:00Z";
pub const TESTS: &str = "/Pose Controls/Tests";

// ------------------------------------------------------------------ writing records

/// What a record holds, as a [`Value`]: an int is an int, a float a float, a tuple a list
pub trait IntoValue {
    fn value(self) -> Value;
}

impl IntoValue for Value {
    fn value(self) -> Value {
        self
    }
}

impl IntoValue for &Value {
    fn value(self) -> Value {
        self.clone()
    }
}

impl IntoValue for Dict {
    fn value(self) -> Value {
        Value::Dict(self)
    }
}

impl IntoValue for bool {
    fn value(self) -> Value {
        Value::Bool(self)
    }
}

impl IntoValue for i32 {
    fn value(self) -> Value {
        Value::Int(self.into())
    }
}

impl IntoValue for i64 {
    fn value(self) -> Value {
        Value::Int(self)
    }
}

impl IntoValue for usize {
    fn value(self) -> Value {
        Value::Int(self as i64)
    }
}

impl IntoValue for f64 {
    fn value(self) -> Value {
        Value::Float(self)
    }
}

impl IntoValue for Num {
    fn value(self) -> Value {
        num_value(self)
    }
}

impl IntoValue for &str {
    fn value(self) -> Value {
        Value::str(self)
    }
}

impl IntoValue for String {
    fn value(self) -> Value {
        Value::Str(self)
    }
}

impl<T: IntoValue> IntoValue for Option<T> {
    fn value(self) -> Value {
        self.map_or(Value::Null, T::value)
    }
}

impl<T: IntoValue> IntoValue for Vec<T> {
    fn value(self) -> Value {
        Value::List(self.into_iter().map(T::value).collect())
    }
}

impl<T: IntoValue, const N: usize> IntoValue for [T; N] {
    fn value(self) -> Value {
        Value::List(self.into_iter().map(T::value).collect())
    }
}

impl<T: IntoValue + Clone> IntoValue for &[T] {
    fn value(self) -> Value {
        Value::List(self.iter().cloned().map(T::value).collect())
    }
}

macro_rules! tuples {
    ($($($t:ident)+;)+) => {
        $(impl<$($t: IntoValue),+> IntoValue for ($($t,)+) {
            #[allow(non_snake_case)]
            fn value(self) -> Value {
                let ($($t,)+) = self;
                Value::List(vec![$($t.value()),+])
            }
        })+
    };
}

tuples! { A B; A B C; A B C D; A B C D E; }

/// A dict: `dict! { "key" => value, ... }`, keys in this order
#[macro_export]
macro_rules! dict {
    ($($k:expr => $v:expr),* $(,)?) => {{
        #[allow(unused_mut)]
        let mut d = dbb_format::value::Dict::new();
        $(d.insert($k, $crate::records::IntoValue::value($v));)*
        dbb_format::value::Value::Dict(d)
    }};
}

/// A list of values of any kinds: `list![1, 0.5, "x"]`
#[macro_export]
macro_rules! list {
    ($($v:expr),* $(,)?) => {
        dbb_format::value::Value::List(vec![$($crate::records::IntoValue::value($v)),*])
    };
}

/// `{r["id"]: r for r in records}`
pub(crate) fn by_id(records: Vec<Value>) -> Result<Value> {
    let mut out = Dict::new();
    for r in records {
        out.insert(field(&r, "id")?.py_str(), r);
    }
    Ok(Value::Dict(out))
}

/// `dict(base, **over)`: `base` with the keys of `over` set
pub(crate) fn merged(base: &Value, over: Option<&Value>) -> Result<Value> {
    let mut out = dict_of(base)?.clone();
    for (k, v) in over.map(dict_of).transpose()?.into_iter().flat_map(|d| d.iter()) {
        out.insert(k, v.clone());
    }
    Ok(Value::Dict(out))
}

/// `record.pop(key, None)`
pub(crate) fn pop(record: &mut Value, key: &str) {
    if let Some(d) = record.as_dict_mut() {
        d.0.retain(|(k, _)| k != key);
    }
}

// ------------------------------------------------------------------ reading and changing records

pub(crate) fn dict_of(v: &Value) -> Result<&Dict> {
    v.as_dict().ok_or_else(|| Error::Type(format!("a dict is needed, not '{}'", v.type_name())))
}

pub(crate) fn list_of(v: &Value) -> Result<&[Value]> {
    match v {
        Value::List(l) => Ok(l),
        v => Err(Error::Type(format!("a list is needed, not '{}'", v.type_name()))),
    }
}

pub(crate) fn str_of(v: &Value) -> Result<&str> {
    v.as_str().ok_or_else(|| Error::Type(format!("a str is needed, not '{}'", v.type_name())))
}

/// `record[a][b]` for the path "a/b": keys only
pub(crate) fn at<'a>(record: &'a Value, path: &str) -> Result<&'a Value> {
    path.split('/').try_fold(record, field)
}

/// `record[a][b]` for the path "a/b", a list: its items
pub(crate) fn at_list<'a>(record: &'a Value, path: &str) -> Result<&'a [Value]> {
    list_of(at(record, path)?)
}

pub(crate) fn at_str<'a>(record: &'a Value, path: &str) -> Result<&'a str> {
    str_of(at(record, path)?)
}

/// `record[a][b]` for the path "a/b", to change
pub(crate) fn at_mut<'a>(record: &'a mut Value, path: &str) -> Result<&'a mut Value> {
    let mut v = record;
    for key in path.split('/') {
        v = match v {
            Value::Dict(d) => d.get_mut(key).ok_or_else(|| Error::Key(key.to_string()))?,
            v => return Err(Error::Type(format!("'{}' object is not subscriptable", v.type_name()))),
        };
    }
    Ok(v)
}

/// `record[a][b]` for the path "a/b", a list to change
pub(crate) fn list_mut<'a>(record: &'a mut Value, path: &str) -> Result<&'a mut Vec<Value>> {
    match at_mut(record, path)? {
        Value::List(l) => Ok(l),
        v => Err(Error::Type(format!("a list is needed, not '{}'", v.type_name()))),
    }
}

/// `record[key] = value`
pub(crate) fn set(record: &mut Value, key: &str, value: impl IntoValue) -> Result<()> {
    match record {
        Value::Dict(d) => d.insert(key, value.value()),
        v => return Err(Error::Type(format!("'{}' object does not support item assignment", v.type_name()))),
    }
    Ok(())
}

/// `record["channel"][i] += by`
pub(crate) fn add_to(record: &mut Value, path: &str, i: usize, by: Num) -> Result<()> {
    let slot = list_mut(record, path)?
        .get_mut(i)
        .ok_or_else(|| Error::Index("list index out of range".into()))?;
    *slot = num_value(number(slot)? + by);
    Ok(())
}

/// `next(r for r in records if r[key] == value)`
pub(crate) fn find<'a>(records: &'a [Value], key: &str, value: &str) -> Result<&'a Value> {
    for r in records {
        if field(r, key)?.as_str() == Some(value) {
            return Ok(r);
        }
    }
    Err(Error::Key(value.to_string()))
}

/// `next(r for r in records if r[key] == value)`, to change
pub(crate) fn find_mut<'a>(records: &'a mut [Value], key: &str, value: &str) -> Result<&'a mut Value> {
    records
        .iter_mut()
        .find(|r| r.get(key).and_then(Value::as_str) == Some(value))
        .ok_or_else(|| Error::Key(value.to_string()))
}

/// `"xyz".index(record["axis"])`
pub(crate) fn axis_of(record: &Value) -> Result<usize> {
    pose::axis_index(field(record, "axis")?)
}

// ------------------------------------------------------------------ parts of records

pub(crate) fn identity() -> Value {
    matrix_value(&pose::IDENTITY)
}

/// (vertices, faces) of a box `size` cm wide and deep, `height` tall, its bottom at `y0`
pub(crate) fn cuboid(size: Num, height: Num, y0: Num) -> (Value, Value) {
    let h = Num::Float(size.f() / 2.0);
    let top = y0 + height;
    let vertices = list![
        [-h, y0, -h], [h, y0, -h], [h, y0, h], [-h, y0, h],
        [-h, top, -h], [h, top, -h], [h, top, h], [-h, top, h],
    ];
    let faces = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]].value();
    (vertices, faces)
}

/// A UV set that puts every face on the whole unit square
pub fn uv_set(name: &str, faces: &Value) -> Result<Value> {
    let corners = [0, 1, 2, 3];
    let of = |f: &Value| Ok(corners[..list_of(f)?.len().min(4)].value());
    let indices = list_of(faces)?.iter().map(of).collect::<Result<Vec<Value>>>()?;
    Ok(dict! {
        "name" => name,
        "coords" => [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        "face_indices" => indices,
    })
}

/// A Mesh record of one face group and material, subdivided `viewport` and `render` times
pub(crate) fn mesh(vertices: Value, faces: Value, group: &str, viewport: i64, render: i64) -> Result<Value> {
    let (nv, nf) = (list_of(&vertices)?.len(), list_of(&faces)?.len());
    let uv_sets = list![uv_set("Default", &faces)?];
    Ok(dict! {
        "vertex_count" => nv, "vertices" => vertices, "faces" => faces, "face_groups" => [group],
        "face_group_indices" => vec![0; nf], "face_materials" => vec![0; nf], "uv_sets" => uv_sets,
        "active_uv_set" => "Default", "subd_viewport_level" => viewport, "subd_render_level" => render,
    })
}

/// The Mesh record of an object without geometry
pub(crate) fn empty_mesh() -> Value {
    dict! {
        "vertex_count" => 0, "vertices" => list![], "faces" => list![], "face_groups" => list![],
        "face_group_indices" => list![], "face_materials" => list![], "uv_sets" => list![],
        "active_uv_set" => Value::Null, "subd_viewport_level" => 0, "subd_render_level" => 0,
    }
}

/// The `source` of a generated figure
pub(crate) fn source(name: &str, vertex_count: usize) -> Value {
    let url = format!("/data/DazBlenderBridge/Tests/{name}.dsf#{name}");
    dict! { "asset_url" => url.as_str(), "geometry_url" => format!("{url}-1"), "vertex_count" => vertex_count }
}

/// A Material record with a base colour only
pub(crate) fn material(name: &str, shader: &str, color: [f64; 3]) -> Value {
    let properties = dict! { "Base Color" => dict! { "value" => color, "image" => Value::Null } };
    dict! { "name" => name, "shader" => shader, "properties" => properties }
}

/// A Morph record at 0 (`control`: a control's id or None)
pub(crate) fn morph(
    name: &str,
    label: &str,
    group: &str,
    kind: &str,
    [lo, hi]: [f64; 2],
    deltas: impl IntoValue,
    control: Option<&str>,
) -> Value {
    dict! {
        "name" => name, "label" => label, "group" => group, "kind" => kind, "value" => 0.0, "min" => lo, "max" => hi,
        "source_url" => Value::Null, "deltas" => deltas, "control" => control,
    }
}

/// A Control record
#[allow(clippy::too_many_arguments)]
pub fn ctl(
    id: impl IntoValue,
    label: impl IntoValue,
    value: impl IntoValue,
    lo: impl IntoValue,
    hi: impl IntoValue,
    clamped: impl IntoValue,
    inputs: impl IntoValue,
    group: impl IntoValue,
    slider: impl IntoValue,
) -> Value {
    dict! {
        "id" => id, "label" => label, "group" => group, "value" => value, "min" => lo, "max" => hi,
        "clamped" => clamped, "slider" => slider, "inputs" => inputs,
    }
}

/// An input that adds `scalar` times the control `id` (and `addend`)
pub fn add(id: impl IntoValue, scalar: impl IntoValue, addend: impl IntoValue) -> Value {
    dict! { "op" => "add", "source" => dict! { "control" => id }, "scalar" => scalar, "addend" => addend }
}

/// The bone channel a formula reads
pub(crate) fn bone_source(bone: &str, axis: &str) -> Value {
    dict! { "bone" => bone, "channel" => "rotation", "axis" => axis }
}

/// An input that adds a spline of `source`
pub(crate) fn spline(source: Value, keys: &[[f64; 2]], interpolation: &str) -> Value {
    dict! { "op" => "spline", "source" => source, "keys" => keys, "interpolation" => interpolation }
}

/// A Manifest record of a daz_to_blender package with `objects`
pub(crate) fn manifest_of(objects: &[Value]) -> Result<Value> {
    let entry = |o: &Value| Ok([field(o, "id")?.clone(), field(o, "type")?.clone(), field(o, "label")?.clone()]);
    Ok(package::new_manifest(
        "daz_to_blender".value(),
        "DAZ Studio".value(),
        "6.26.2026.30901".value(),
        PLUGIN_VERSION.value(),
        objects.iter().map(entry).collect::<Result<_>>()?,
        vec![],
        Some(CREATED.value()),
    ))
}

/// A daz_to_blender package with the records `objects`
pub(crate) fn package_of(objects: Vec<Value>) -> Result<Package> {
    Ok((manifest_of(&objects)?, by_id(objects)?))
}

// ------------------------------------------------------------------ poses

/// Daz's matrix moving by `d`
pub(crate) fn translate(d: [Num; 3]) -> M4 {
    pose::translation(d)
}

/// A matrix record (4 rows of 4) as numbers
pub(crate) fn m4(v: &Value) -> Result<M4> {
    rows::<4, 4>(v)
}

/// `pose.world_matrices(skeleton, pose, object, centers)` of records
pub(crate) fn world_matrices(
    skeleton: &Value,
    shown: &Value,
    object: Option<&M4>,
    centers: Option<&Value>,
) -> Result<ByName<M4>> {
    let mut at: HashMap<&str, [Num; 3]> = HashMap::new();
    for (name, c) in centers.map(dict_of).transpose()?.into_iter().flat_map(|d| d.iter()) {
        at.insert(name, vec3(c)?);
    }
    pose::world_matrices(&pose::skeleton(skeleton)?, &pose::poses(shown)?, object, &|name| at.get(name).copied())
}

/// `p["world_matrix"] = world[p["bone"]]` for each BonePose record of `shown`
pub(crate) fn set_world(shown: &mut Value, world: &ByName<M4>) -> Result<()> {
    let Value::List(records) = shown else {
        return Err(Error::Type(format!("a list is needed, not '{}'", shown.type_name())));
    };
    for p in records {
        let m = matrix_value(world.at(&field(p, "bone")?.py_str())?);
        set(p, "world_matrix", m)?;
    }
    Ok(())
}

/// `pose.current_centers(skeleton, driven_pivots, values)` (`values`: control id -> value) as a dict
pub fn current_centers(skeleton: &Value, driven_pivots: &Value, values: &Value, point: &str) -> Result<Value> {
    let read = |id: &Value| Ok(number(field(values, &id.py_str())?)?.f());
    let found = pose::current_centers(&pose::skeleton(skeleton)?, list_of(driven_pivots)?, &read, point)?;
    let mut out = Dict::new();
    for (name, c) in found.items {
        out.insert(name, c.value());
    }
    Ok(Value::Dict(out))
}

// ------------------------------------------------------------------ formulas

/// Control records for `formula.evaluate` and `formula.input_value`
pub(crate) struct Formulas {
    ids: Interner,
    records: Records,
    sources: Vec<Value>,
}

impl Formulas {
    pub(crate) fn new(controls: &[Value]) -> Result<Formulas> {
        let mut ids = Interner::default();
        let mut records = Records::new(controls, &mut ids)?;
        let sources = std::mem::take(&mut records.sources);
        Ok(Formulas { ids, records, sources })
    }

    /// `formula.evaluate(controls, read, own, roots)`: control id -> value (`read`: a bone channel's value)
    pub(crate) fn evaluate(
        &mut self,
        read: &dyn Fn(&Value) -> Result<Num>,
        own: Option<&Value>,
        roots: Option<&[&str]>,
    ) -> Result<Value> {
        let mut owns = HashMap::new();
        for (k, v) in own.map(dict_of).transpose()?.into_iter().flat_map(|d| d.iter()) {
            owns.insert(self.ids.intern(&Value::str(k)), number(v));
        }
        let roots: Option<Vec<Id>> =
            roots.map(|r| r.iter().map(|id| self.ids.intern(&Value::str(*id))).collect());
        let raised = RefCell::new(None);
        let sources = &self.sources;
        let mut read_source = |i: usize| -> FResult<Num> {
            read(&sources[i]).map_err(|e| {
                raised.borrow_mut().get_or_insert(e);
                FErr::Callback
            })
        };
        let found = F::evaluate(&mut self.records, &mut read_source, &owns, roots.as_deref(), &self.ids)
            .map_err(|e| F::error_of(e, &self.ids, raised.borrow_mut().take()))?;
        let mut out = Dict::new();
        for (id, v) in found {
            out.insert(self.ids.value(id).py_str(), num_value(v));
        }
        Ok(Value::Dict(out))
    }

    /// `formula.input_value(inp, x)` of an input record
    pub(crate) fn input_value(&mut self, inp: &Value, x: Num) -> Result<Num> {
        let inp = self.records.input(inp, &mut self.ids);
        F::input_value(&inp, x)
    }
}

/// `formula.evaluate(controls, read, own)` once
pub(crate) fn evaluate(controls: &[Value], read: &dyn Fn(&Value) -> Result<Num>, own: Option<&Value>) -> Result<Value> {
    Formulas::new(controls)?.evaluate(read, own, None)
}

/// `values[id]` as a number
pub(crate) fn num_at(values: &Value, id: &str) -> Result<Num> {
    number(field(values, id)?)
}

/// `record[key][i]` as a number
pub(crate) fn num_in(record: &Value, key: &str, i: usize) -> Result<Num> {
    number(&item(field(record, key)?, i as i64)?)
}
