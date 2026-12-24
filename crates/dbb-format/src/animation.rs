// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Animation of a daz_to_blender package (spec/FORMAT.md "Animation", plan item 10.1), one value per frame (was
//! src/dbb_format/animation.py, plan item 29.3).
//!
//! `figure_keys` turns a figure and the figures fitted to it into what an importer keys: the bone channels as the
//! user set them (Daz's values minus what sliders add), slider own values and shape morph values. `world_series`
//! gives an object's world matrix per frame. `to_channels` goes the other way: AnimatedChannel records from per-frame
//! values (writers and tests).
//!
//! Python dicts keyed by tuples are [`Ordered`] maps here, keyed as Python hashes them ([`key_of`]); records are read
//! field by field where the old code read them, so a missing field raises the same KeyError at the same point.

use crate::formula::{self as F, FErr, FResult, Id, Interner, Records};
use crate::num::{self, Float, Num};
use crate::pose::{self as P, ByName, M4};
use crate::record::{field, float, item, items, number};
use crate::sliders;
use crate::value::{Dict, Value};
use crate::{Error, Result};
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};

/// What importers key per bone; "scale" holds scale * general_scale
pub const KINDS: [&str; 3] = ["rotation", "translation", "scale"];
/// Values closer than this are the same
pub const SAME: f64 = 1e-9;
/// A parent scale whose axes differ by more than this (relative) is not uniform
pub const UNIFORM: f64 = 1e-6;

// ------------------------------------------------------------------ Python dicts

/// A value as a Python dict or set keys it: a str by its text, equal numbers (bools too) as one; TypeError for a
/// list or dict (unhashable)
pub fn key_of(v: &Value) -> Result<String> {
    Ok(match v {
        Value::Str(s) => format!("s{s}"),
        Value::Null => "N".into(),
        Value::List(_) | Value::Arr(_) | Value::Dict(_) => {
            return Err(Error::Type(format!("unhashable type: '{}'", v.type_name())));
        }
        v => match v.num_or_bool() {
            Some(n) => format!("n{}", num::repr(n.f())),
            None => format!("r{}", v.repr()),
        },
    })
}

/// A tuple's key: its items' keys
pub fn tuple_key(t: &[Value]) -> Result<String> {
    let mut out = String::from("t");
    for v in t {
        out.push('\u{1f}');
        out.push_str(&key_of(v)?);
    }
    Ok(out)
}

/// A Python dict: values by key ([`key_of`], [`tuple_key`]) in the order keys were first set; a key set again keeps
/// its place and its first key object
#[derive(Clone, Debug)]
pub struct Ordered<K, V> {
    pub items: Vec<(K, V)>,
    index: HashMap<String, usize>,
}

impl<K, V> Default for Ordered<K, V> {
    fn default() -> Self {
        Ordered { items: Vec::new(), index: HashMap::new() }
    }
}

impl<K, V> Ordered<K, V> {
    pub fn get(&self, h: &str) -> Option<&V> {
        self.index.get(h).map(|&i| &self.items[i].1)
    }

    pub fn get_mut(&mut self, h: &str) -> Option<&mut V> {
        self.index.get(h).map(|&i| &mut self.items[i].1)
    }

    pub fn contains(&self, h: &str) -> bool {
        self.index.contains_key(h)
    }

    /// `d[k] = v`
    pub fn insert(&mut self, h: String, k: K, v: V) {
        match self.index.get(&h) {
            Some(&i) => self.items[i].1 = v,
            None => {
                self.index.insert(h, self.items.len());
                self.items.push((k, v));
            }
        }
    }

    /// `d.setdefault(k, v)` (`v` made only when `k` is new)
    pub fn setdefault(&mut self, h: String, k: K, v: impl FnOnce() -> V) -> &mut V {
        let i = match self.index.get(&h) {
            Some(&i) => i,
            None => {
                self.index.insert(h, self.items.len());
                self.items.push((k, v()));
                self.items.len() - 1
            }
        };
        &mut self.items[i].1
    }

    pub fn len(&self) -> usize {
        self.items.len()
    }

    pub fn is_empty(&self) -> bool {
        self.items.is_empty()
    }
}

/// `d.get(key, [])` of a record, iterated: missing is empty, None is not iterable (TypeError)
fn listed_items(d: &Value, key: &str) -> Result<Vec<Value>> {
    match d {
        Value::Dict(dict) => match dict.get(key) {
            None => Ok(vec![]),
            Some(v) => items(v),
        },
        v => Err(Error::Attribute(format!("'{}' object has no attribute 'get'", v.type_name()))),
    }
}

/// `key in d` of a record: a dict's keys, a list's items, a str's substrings
fn contains(d: &Value, key: &str) -> Result<bool> {
    match d {
        Value::Dict(dict) => Ok(dict.contains(key)),
        Value::Str(s) => Ok(s.contains(key)),
        Value::List(_) | Value::Arr(_) => Ok(d.items().iter().any(|v| v.as_str() == Some(key))),
        v => Err(Error::Type(format!("argument of type '{}' is not iterable", v.type_name()))),
    }
}

/// An int as `range()` and sequence repetition take it
fn as_index(v: &Value, what: &str) -> Result<i64> {
    match v {
        Value::Int(i) => Ok(*i),
        Value::Bool(b) => Ok(*b as i64),
        v if what == "repeat" => {
            Err(Error::Type(format!("can't multiply sequence by non-int of type '{}'", v.type_name())))
        }
        v => Err(Error::Type(format!("'{}' object cannot be interpreted as an integer", v.type_name()))),
    }
}

/// `[x] * count`
fn repeat<T: Clone>(x: T, count: &Value) -> Result<Vec<T>> {
    let n = as_index(count, "repeat")?.max(0) as usize;
    Ok(vec![x; n])
}

// ------------------------------------------------------------------ frames and values

/// The timeline's frame numbers
pub fn frames(timeline: &Value) -> Result<Vec<i64>> {
    let start = field(timeline, "start_frame")?;
    let first = field(timeline, "start_frame")?;
    let count = field(timeline, "frame_count")?;
    let end = match (first.num_or_bool(), count.num_or_bool()) {
        (Some(a), Some(b)) => num_value_of(a + b),
        _ => {
            return Err(Error::Type(format!(
                "unsupported operand type(s) for +: '{}' and '{}'",
                first.type_name(),
                count.type_name()
            )));
        }
    };
    let (start, end) = (as_index(start, "range")?, as_index(&end, "range")?);
    Ok((start..end.max(start)).collect())
}

fn num_value_of(n: Num) -> Value {
    match n {
        Num::Int(i) => Value::Int(i),
        Num::Float(f) => Value::Float(f),
    }
}

/// `count` entries from AnimatedChannel.values or Animation.world_matrices (one entry: the same at every frame)
pub fn series(values: &Value, count: &Value) -> Result<Vec<Value>> {
    let xs = match values {
        Value::List(_) | Value::Arr(_) | Value::Other(_) => items(values)?,
        v => return Err(Error::Type(format!("object of type '{}' has no len()", v.type_name()))),
    };
    if xs.len() == 1 {
        return repeat(xs[0].clone(), count);
    }
    Ok(xs)
}

/// Object.world_matrix at each of `count` frames
pub fn world_series(obj: &Value, count: &Value) -> Result<Vec<Value>> {
    let Value::Dict(d) = obj else {
        return Err(Error::Attribute(format!("'{}' object has no attribute 'get'", obj.type_name())));
    };
    match d.get("animation") {
        Some(anim) if anim.truthy() => series(field(anim, "world_matrices")?, count),
        _ => repeat(field(obj, "world_matrix")?.clone(), count),
    }
}

/// The numbers of a number, vector or matrix, flattened (`float()` of each)
fn flat(v: &Value, out: &mut Vec<f64>) -> Result<()> {
    match v {
        Value::Int(_) | Value::Float(_) | Value::Bool(_) => out.push(number(v)?.f()),
        Value::List(_) | Value::Arr(_) => {
            for x in v.items().iter() {
                flat(x, out)?;
            }
        }
        Value::Other(o) if o.items.is_some() => {
            for x in o.items.as_deref().unwrap_or_default() {
                flat(x, out)?;
            }
        }
        // the old code recursed into a str without end (RecursionError), but for an empty one
        Value::Str(s) if s.is_empty() => {}
        Value::Dict(d) if d.keys().all(str::is_empty) => {}
        v => return Err(Error::Type(format!("same() takes numbers and sequences of them, not '{}'", v.type_name()))),
    }
    Ok(())
}

/// True when two numbers, vectors or matrices differ by at most `eps` everywhere
pub fn same(a: &Value, b: &Value, eps: f64) -> Result<bool> {
    let (mut fa, mut fb) = (Vec::new(), Vec::new());
    flat(a, &mut fa)?;
    flat(b, &mut fb)?;
    Ok(same_floats(&fa, &fb, eps))
}

/// [`same`] of two numbers, vectors or matrices already flattened (`float()` of every number, in order)
pub fn same_floats(fa: &[f64], fb: &[f64], eps: f64) -> bool {
    fa.len() == fb.len() && fa.iter().zip(fb).all(|(x, y)| (x - y).abs() <= eps)
}

/// True when the entries of `values` are not all the same
pub fn varies(values: &[Value], eps: f64) -> Result<bool> {
    for v in values.iter().skip(1) {
        if !same(&values[0], v, eps)? {
            return Ok(true);
        }
    }
    Ok(false)
}

fn same3(a: &[f64], b: &[f64]) -> bool {
    a.len() == b.len() && a.iter().zip(b).all(|(x, y)| (x - y).abs() <= SAME)
}

fn varies3(values: &[[f64; 3]]) -> bool {
    values.iter().skip(1).any(|v| !same3(&values[0], v))
}

// ------------------------------------------------------------------ writing

/// A key for an AnimatedChannel: ("bone", bone, channel, axis or None), ("control", id), ("morph", name)
pub fn property_key(ch: &Value) -> Result<Vec<Value>> {
    if contains(ch, "bone")? {
        let (bone, channel) = (field(ch, "bone")?.clone(), field(ch, "channel")?.clone());
        let axis = match ch {
            Value::Dict(d) => d.get("axis").cloned().unwrap_or(Value::Null),
            v => return Err(Error::Attribute(format!("'{}' object has no attribute 'get'", v.type_name()))),
        };
        return Ok(vec![Value::str("bone"), bone, channel, axis]);
    }
    if contains(ch, "control")? {
        return Ok(vec![Value::str("control"), field(ch, "control")?.clone()]);
    }
    Ok(vec![Value::str("morph"), field(ch, "morph")?.clone()])
}

fn at(key: &[Value], i: usize) -> Result<&Value> {
    key.get(i).ok_or_else(|| Error::Index("tuple index out of range".into()))
}

/// The AnimatedChannel of `property_key` `key` with `values`
pub fn channel_record(key: &[Value], values: &Value) -> Result<Value> {
    let kind = at(key, 0)?;
    let mut out = Dict::new();
    if kind.as_str() == Some("bone") {
        out.insert("bone", at(key, 1)?.clone());
        out.insert("channel", at(key, 2)?.clone());
        let axis = at(key, 3)?;
        if !axis.is_null() {
            out.insert("axis", axis.clone());
        }
        out.insert("values", Value::List(items(values)?));
        return Ok(Value::Dict(out));
    }
    let Value::Str(kind) = kind else {
        return Err(Error::Type(format!("a property key's kind is a str, not '{}'", kind.type_name())));
    };
    out.insert(kind.clone(), at(key, 1)?.clone());
    out.insert("values", Value::List(items(values)?));
    Ok(Value::Dict(out))
}

/// property_key -> value for BonePose records (every channel of every bone)
pub fn pose_properties(bone_poses: &[Value]) -> Result<Ordered<Vec<Value>, f64>> {
    let mut out = Ordered::default();
    for p in bone_poses {
        for channel in ["rotation", "translation", "scale"] {
            for (k, axis) in ["x", "y", "z"].into_iter().enumerate() {
                let v = float(&item(field(p, channel)?, k as i64)?)?;
                let key = vec![Value::str("bone"), field(p, "bone")?.clone(), Value::str(channel), Value::str(axis)];
                out.insert(tuple_key(&key)?, key, v);
            }
        }
        let v = float(field(p, "general_scale")?)?;
        let key = vec![Value::str("bone"), field(p, "bone")?.clone(), Value::str("general_scale"), Value::Null];
        out.insert(tuple_key(&key)?, key, v);
    }
    Ok(out)
}

/// AnimatedChannel records for the properties (property_key -> value) whose value at some frame differs from
/// `static_` (the value the rest of the package has); `per_frame`: one such dict per frame. A property the same at
/// every frame gets one value.
pub fn to_channels(static_: &Ordered<Vec<Value>, Value>, per_frame: &[Ordered<Vec<Value>, Value>]) -> Result<Vec<Value>> {
    let mut out = Vec::new();
    for (key, value) in &static_.items {
        let h = tuple_key(key)?;
        let values: Vec<Value> = per_frame.iter().map(|f| f.get(&h).unwrap_or(value).clone()).collect();
        let mut all_same = true;
        for v in &values {
            if !same(v, value, SAME)? {
                all_same = false;
                break;
            }
        }
        if all_same {
            continue;
        }
        let kept = if varies(&values, SAME)? { values } else { values[..1].to_vec() };
        out.push(channel_record(key, &Value::List(kept))?);
    }
    Ok(out)
}

// ------------------------------------------------------------------ reading

/// property_key -> values per frame of the record's AnimatedChannels
pub fn animated(rec: &Value, count: &Value) -> Result<Ordered<Vec<Value>, Vec<Value>>> {
    let Value::Dict(d) = rec else {
        return Err(Error::Attribute(format!("'{}' object has no attribute 'get'", rec.type_name())));
    };
    let mut out = Ordered::default();
    let anim = match d.get("animation") {
        Some(a) if a.truthy() => a,
        _ => return Ok(out),
    };
    for ch in listed_items(anim, "channels")? {
        let key = property_key(&ch)?;
        let values = series(field(&ch, "values")?, count)?;
        out.insert(tuple_key(&key)?, key, values);
    }
    Ok(out)
}

/// The controls `ids` read, directly or not, themselves included, in the order the old code found them
fn closure(controls: &Ordered<Value, Value>, ids: &[Value]) -> Result<Vec<Value>> {
    let mut out: Ordered<Value, Value> = Ordered::default();
    let mut stack: Vec<Value> = Vec::new();
    for i in ids {
        if controls.contains(&key_of(i)?) {
            stack.push(i.clone());
        }
    }
    while let Some(cid) = stack.pop() {
        let h = key_of(&cid)?;
        if out.contains(&h) {
            continue;
        }
        let c = controls.get(&h).expect("on the stack only when a control").clone();
        out.insert(h.clone(), cid, c.clone());
        for i in items(field(&c, "inputs")?)? {
            let source = field(&i, "source")?;
            if contains(source, "control")? {
                let sub = field(source, "control")?;
                if controls.contains(&key_of(sub)?) {
                    stack.push(sub.clone());
                }
            }
        }
    }
    Ok(out.items.into_iter().map(|(_, c)| c).collect())
}

/// (s, uniform) for the linear part of a 4x4 matrix: R * P with P near s * I
pub fn uniform_scale(m: &M4) -> Result<(f64, bool)> {
    let Some(rot) = P::scale_free(m)? else { return Ok((1.0, true)) };
    let a: [[f64; 3]; 3] = std::array::from_fn(|i| std::array::from_fn(|j| m[i][j].f()));
    let p: [[f64; 3]; 3] =
        std::array::from_fn(|i| std::array::from_fn(|j| num::sum_f((0..3).map(|k| rot[k][i] * a[k][j])))); // rot^T a
    let s = (p[0][0] + p[1][1] + p[2][2]) / 3.0;
    let mut off: Option<f64> = None;
    for (i, row) in p.iter().enumerate() {
        for (j, &x) in row.iter().enumerate() {
            let d = (x - if i == j { s } else { 0.0 }).abs();
            off = Some(match off {
                None => d,
                Some(o) => num::max_f(o, d),
            });
        }
    }
    Ok((s, off.expect("nine entries") <= UNIFORM * num::max_f(s.abs(), 1e-12)))
}

/// The bones of a figure and the figures fitted to it (their own bones the figure lacks), parents first
pub fn family_skeleton(family: &[Value]) -> Result<Vec<Value>> {
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for rec in family {
        for b in items(field(rec, "skeleton")?)? {
            if seen.insert(key_of(field(&b, "name")?)?) {
                out.push(b);
            }
        }
    }
    Ok(out)
}

/// What an importer keys for a figure family (see [`figure_keys`])
#[derive(Clone, Debug, Default)]
pub struct Keys {
    /// (bone, kind) -> [x, y, z] per frame, Daz axes: the user's channel values (sliders' parts taken out); "scale"
    /// is scale * general_scale, over the parent's scale for a bone that does not inherit it
    pub bones: Ordered<(Value, Value), Vec<Vec<f64>>>,
    /// (bone, channel, axis) of the channels Daz drives (spec/FORMAT.md "Controls"): importers drive them
    pub driven: Ordered<(Value, Value, Value), ()>,
    /// control id -> own values
    pub sliders: Ordered<Value, Vec<f64>>,
    /// (record id, morph name) -> values
    pub morphs: Ordered<(Value, Value), Vec<f64>>,
    /// per frame, bone name -> BonePose-like dict as Daz shows it
    pub poses: Vec<Ordered<Value, Value>>,
    /// per frame, moved joint centres
    pub centers: Vec<ByName<Vec<f64>>>,
    /// what is approximated
    pub warnings: Vec<String>,
}

/// A control id's value from `formula.evaluate`'s result (`values[cid]`: KeyError when missing)
fn value_of(values: &HashMap<Id, Num>, ids: &Interner, cid: &Value) -> Result<f64> {
    ids.find(cid).and_then(|id| values.get(&id)).map(|v| v.f()).ok_or_else(|| Error::Key(cid.py_str()))
}

/// The bone poses of a frame (or of the package) as `pose` takes them, with moved centres
fn world_of(skeleton: &[P::Bone], poses: Vec<Value>, centers: &ByName<Vec<f64>>) -> Result<ByName<M4>> {
    let ps = P::poses(&Value::List(poses))?;
    let at = |n: &str| centers.get(n).map(|c| std::array::from_fn(|i| Float(c.get(i).copied().unwrap_or(f64::NAN))));
    P::world_matrices(skeleton, &ps, None, &at)
}

/// What an importer keys for a figure family: `family` the root figure and the figures fitted to it (root first),
/// `chains(record id)` the record and the figures it is fitted to, nearest first (KeyError for another id); `count`
/// frames; `label` (None or empty: the root's) names the figure in warnings. See [`Keys`].
pub fn figure_keys(
    family: &[Value],
    chains: &dyn Fn(&Value) -> Result<Value>,
    count: &Value,
    label: Option<&Value>,
) -> Result<Keys> {
    let root = family.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
    let label = match label {
        Some(l) if l.truthy() => l.py_str(),
        _ => field(root, "label")?.py_str(),
    };
    let skeleton = family_skeleton(family)?;
    let mut own_bones: Ordered<Value, Value> = Ordered::default(); // bone name -> the record holding its channels
    for rec in family {
        for b in items(field(rec, "skeleton")?)? {
            let name = field(&b, "name")?;
            let id = field(rec, "id")?;
            own_bones.setdefault(key_of(name)?, name.clone(), || id.clone());
        }
    }
    let mut base: Ordered<Value, Value> = Ordered::default();
    for rec in family {
        for p in items(field(rec, "pose")?)? {
            let bone = field(&p, "bone")?.clone();
            base.setdefault(key_of(&bone)?, bone, || p.clone());
        }
    }
    let n = as_index(count, "range")?.max(0) as usize;
    let mut poses: Vec<Ordered<Value, Value>> = Vec::with_capacity(n);
    if n > 0 {
        let mut frame: Ordered<Value, Value> = Ordered::default();
        for (name, p) in &base.items {
            let mut d = Dict::new();
            d.insert("bone", name.clone());
            for k in ["rotation", "translation", "scale"] {
                d.insert(k, Value::List(items(field(p, k)?)?));
            }
            d.insert("general_scale", Value::Float(float(field(p, "general_scale")?)?));
            frame.insert(key_of(name)?, name.clone(), Value::Dict(d));
        }
        poses = vec![frame; n];
    }
    let mut listed: Ordered<(Value, Value), ()> = Ordered::default();
    let mut own: Ordered<Value, Vec<f64>> = Ordered::default();
    let mut morphs: Ordered<(Value, Value), Vec<f64>> = Ordered::default();
    for rec in family {
        for (key, values) in animated(rec, count)?.items {
            if at(&key, 0)?.as_str() == Some("bone") {
                let (bone, channel, axis) = (&key[1], &key[2], &key[3]);
                let hb = key_of(bone)?;
                let owner = own_bones.get(&hb).cloned().unwrap_or(Value::Null);
                if !owner.py_eq(field(rec, "id")?) || !base.contains(&hb) {
                    continue; // a fitted figure lists only the bones its figure lacks
                }
                for (f, v) in values.iter().enumerate() {
                    let v = float(v)?;
                    let frame = poses.get_mut(f).ok_or_else(|| Error::Index("list index out of range".into()))?;
                    let p = frame.get_mut(&hb).expect("every base bone").as_dict_mut().expect("a dict");
                    if channel.as_str() == Some("general_scale") {
                        p.insert("general_scale", Value::Float(v));
                        continue;
                    }
                    let name = channel.as_str().ok_or_else(|| Error::Key(channel.py_str()))?;
                    let slot = p.get_mut(name).ok_or_else(|| Error::Key(name.to_string()))?;
                    let k = P::axis_index(axis)?;
                    let Value::List(xs) = slot else {
                        return Err(Error::Type(format!("'{}' object does not support item assignment", slot.type_name())));
                    };
                    *xs.get_mut(k).ok_or_else(|| Error::Index("list assignment index out of range".into()))? =
                        Value::Float(v);
                }
                let kind = match channel.as_str() {
                    Some(c @ ("rotation" | "translation")) => c,
                    _ => "scale",
                };
                let k = (bone.clone(), Value::str(kind));
                listed.insert(tuple_key(&[k.0.clone(), k.1.clone()])?, k, ());
            } else if at(&key, 0)?.as_str() == Some("control") {
                let vs = values.iter().map(float).collect::<Result<Vec<_>>>()?;
                own.insert(key_of(&key[1])?, key[1].clone(), vs);
            } else {
                let vs = values.iter().map(float).collect::<Result<Vec<_>>>()?;
                let k = (field(rec, "id")?.clone(), at(&key, 1)?.clone());
                morphs.insert(tuple_key(&[k.0.clone(), k.1.clone()])?, k, vs);
            }
        }
    }
    let mut warnings = Vec::new();

    // control values per frame: the ones offsets and moved centres read
    let mut offsets: Ordered<(Value, Value), Vec<[f64; 3]>> = Ordered::default(); // (bone, channel) -> per frame
    let mut centers: Vec<ByName<Vec<f64>>> = vec![ByName::default(); n];
    let mut static_centers: ByName<Vec<f64>> = ByName::default();
    for rec in family {
        let mut need = Vec::new();
        for d in listed_items(rec, "offset_channels")? {
            need.push(field(&d, "control")?.clone());
        }
        for p in listed_items(rec, "driven_pivots")? {
            need.push(field(&p, "control")?.clone());
        }
        if need.is_empty() {
            continue;
        }
        let mut by_id: Ordered<Value, Value> = Ordered::default();
        for c in listed_items(rec, "controls")? {
            let id = field(&c, "id")?.clone();
            by_id.insert(key_of(&id)?, id, c);
        }
        let controls = closure(&by_id, &need)?;
        let rec_id = field(rec, "id")?;
        let mut chain_bones = HashSet::new();
        for r in items(&chains(rec_id)?)? {
            for b in items(field(&r, "skeleton")?)? {
                chain_bones.insert(key_of(field(&b, "name")?)?);
            }
        }
        let mut ids = Interner::default();
        let mut records = Records::new(&controls, &mut ids)?;
        let sources = std::mem::take(&mut records.sources);
        let raised: RefCell<Option<Error>> = Default::default();
        let caught = |r: Result<Num>| -> FResult<Num> {
            r.map_err(|e| {
                *raised.borrow_mut() = Some(e);
                FErr::Callback
            })
        };
        let evaluated = (|| -> std::result::Result<(Vec<HashMap<Id, Num>>, HashMap<Id, Num>), Error> {
            let failed = |e: FErr| F::error_of(e, &ids, raised.borrow_mut().take());
            let mut per_frame = Vec::with_capacity(n);
            for rot in &poses {
                let mut own_f: HashMap<Id, F::F<Num>> = HashMap::new();
                for (cid, vals) in &own.items {
                    if let Some(id) = ids.find(cid).filter(|&id| records.get_control(id).is_some()) {
                        let v = vals.get(per_frame.len()).ok_or_else(|| Error::Index("list index out of range".into()))?;
                        own_f.insert(id, Ok(Float(*v)));
                    }
                }
                let mut read = |i: usize| -> FResult<Num> {
                    caught((|| {
                        let s = &sources[i];
                        if !field(s, "channel")?.py_eq(&Value::str("rotation")) {
                            return Ok(Float(0.0));
                        }
                        let hb = key_of(field(s, "bone")?)?;
                        let Some(p) = rot.get(&hb).filter(|_| chain_bones.contains(&hb)) else {
                            return Ok(Float(0.0));
                        };
                        let r = field(p, "rotation")?;
                        number(&item(r, P::axis_index(field(s, "axis")?)? as i64)?)
                    })())
                };
                let values = F::evaluate(&mut records, &mut read, &own_f, None, &ids).map_err(failed)?;
                per_frame.push(values.into_iter().collect());
            }
            let mut static_rot: Ordered<Value, Value> = Ordered::default();
            for r in items(&chains(rec_id)?)?.iter().rev() {
                for p in items(field(r, "pose")?)? {
                    let bone = field(&p, "bone")?.clone();
                    static_rot.insert(key_of(&bone)?, bone, p);
                }
            }
            let mut read = |i: usize| -> FResult<Num> {
                caught((|| {
                    let s = &sources[i];
                    if !field(s, "channel")?.py_eq(&Value::str("rotation")) {
                        return Ok(Float(0.0));
                    }
                    let Some(p) = static_rot.get(&key_of(field(s, "bone")?)?) else { return Ok(Float(0.0)) };
                    let r = field(p, "rotation")?;
                    number(&item(r, P::axis_index(field(s, "axis")?)? as i64)?)
                })())
            };
            let values = F::evaluate(&mut records, &mut read, &HashMap::new(), None, &ids).map_err(failed)?;
            Ok((per_frame, values.into_iter().collect()))
        })();
        let (per_frame, static_values) = match evaluated {
            Ok(v) => v,
            Err(Error::Formula(e)) => {
                warnings.push(format!("{}: animated slider parts not worked out: {e}", field(rec, "label")?.py_str()));
                continue;
            }
            Err(e) => return Err(e),
        };
        let offset_channels = listed_items(rec, "offset_channels")?;
        for (f, values) in per_frame.iter().enumerate() {
            let read = |cid: &Value| value_of(values, &ids, cid);
            for ((bone, channel), v) in sliders::channel_offsets(&offset_channels, &read)? {
                let h = tuple_key(&[bone.clone(), channel.clone()])?;
                offsets.setdefault(h, (bone, channel), || vec![[0.0; 3]; n])[f] = v;
            }
            let sk = P::skeleton(field(rec, "skeleton")?)?;
            for (name, c) in P::current_centers(&sk, &listed_items(rec, "driven_pivots")?, &read, "center")?.items {
                centers[f].insert(&name, c);
            }
        }
        let read = |cid: &Value| value_of(&static_values, &ids, cid);
        let sk = P::skeleton(field(rec, "skeleton")?)?;
        for (name, c) in P::current_centers(&sk, &listed_items(rec, "driven_pivots")?, &read, "center")?.items {
            static_centers.insert(&name, c);
        }
    }

    // keys: the listed channels, then the ones whose slider part changes
    let mut keys: Ordered<(Value, Value), ()> = listed;
    for ((bone, channel), v) in &offsets.items {
        if varies3(v) {
            keys.insert(tuple_key(&[bone.clone(), channel.clone()])?, (bone.clone(), channel.clone()), ());
        }
    }
    let mut bones: Ordered<(Value, Value), Vec<Vec<f64>>> = Ordered::default();
    for ((bone, kind), ()) in &keys.items {
        let hb = key_of(bone)?;
        if !base.contains(&hb) {
            continue;
        }
        let mut per: Vec<Vec<f64>> = Vec::with_capacity(n);
        if kind.as_str() == Some("scale") {
            for frame in &poses {
                let p = frame.get(&hb).expect("every base bone");
                let g = number(field(p, "general_scale")?)?.f();
                per.push(items(field(p, "scale")?)?.iter().map(|s| Ok(number(s)?.f() * g)).collect::<Result<_>>()?);
            }
        } else {
            let off = offsets.get(&tuple_key(&[bone.clone(), kind.clone()])?);
            for (f, frame) in poses.iter().enumerate() {
                let p = frame.get(&hb).expect("every base bone");
                let name = kind.as_str().ok_or_else(|| Error::Key(kind.py_str()))?;
                let xs = items(field(p, name)?)?;
                let o = off.map_or([0.0; 3], |o| o[f]);
                per.push(xs.iter().zip(o).map(|(a, b)| Ok(number(a)?.f() - b)).collect::<Result<_>>()?);
            }
        }
        bones.insert(tuple_key(&[bone.clone(), kind.clone()])?, (bone.clone(), kind.clone()), per);
    }

    // bones that do not inherit their parent's scale: Blender's do, so their own scale is divided by it
    let one3 = Value::List(vec![Value::Float(1.0); 3]);
    let one = Value::Float(1.0);
    let scaled = |p: &Value| -> Result<bool> {
        Ok(!same(field(p, "scale")?, &one3, SAME)? || !same(field(p, "general_scale")?, &one, SAME)?)
    };
    let mut any_scaled = false;
    'frames: for frame in &poses {
        for (_, p) in &frame.items {
            if scaled(p)? {
                any_scaled = true;
                break 'frames;
            }
        }
    }
    if !any_scaled {
        for (_, p) in &base.items {
            if scaled(p)? {
                any_scaled = true;
                break;
            }
        }
    }
    if any_scaled {
        let sk = P::skeleton(&Value::List(skeleton.clone()))?;
        let static_world = world_of(&sk, base.items.iter().map(|(_, p)| p.clone()).collect(), &static_centers)?;
        let worlds = poses
            .iter()
            .zip(&centers)
            .map(|(frame, c)| world_of(&sk, frame.items.iter().map(|(_, p)| p.clone()).collect(), c))
            .collect::<Result<Vec<_>>>()?;
        for b in &skeleton {
            let Value::Dict(d) = b else {
                return Err(Error::Attribute(format!("'{}' object has no attribute 'get'", b.type_name())));
            };
            if d.get("inherits_scale").is_none_or(Value::truthy) {
                continue;
            }
            let parent = field(b, "parent")?;
            if parent.is_null() {
                continue;
            }
            let parent = parent.py_str();
            let (s_static, _) = uniform_scale(static_world.at(&parent)?)?;
            let scales = worlds.iter().map(|w| uniform_scale(w.at(&parent)?)).collect::<Result<Vec<_>>>()?;
            let name = field(b, "name")?;
            let key = [name.clone(), Value::str("scale")];
            let h = tuple_key(&key)?;
            if !bones.contains(&h) && scales.iter().all(|(s, _)| (s - s_static).abs() <= SAME) {
                continue;
            }
            if !scales.iter().all(|&(_, u)| u) {
                warnings.push(format!(
                    "{label}: {} does not inherit its parent's scale, which is not the same on every axis: approximated",
                    name.py_str()
                ));
            }
            let p = base.get(&key_of(name)?).ok_or_else(|| Error::Key(name.py_str()))?;
            let own_scale = match bones.get(&h).filter(|v| !v.is_empty()) {
                Some(v) => v.clone(),
                None => {
                    // `[[s * p["general_scale"] for s in p["scale"]]] * count`: made once, even for no frame
                    let row = items(field(p, "scale")?)?
                        .iter()
                        .map(|s| {
                            let g = field(p, "general_scale")?;
                            Ok((number(s)? * number(g)?).f())
                        })
                        .collect::<Result<Vec<_>>>()?;
                    vec![row; n]
                }
            };
            let mut per = Vec::with_capacity(n);
            for (f, row) in own_scale.iter().enumerate().take(n) {
                let s = scales[f].0;
                if s == 0.0 && !row.is_empty() {
                    return Err(Error::ZeroDivision("float division by zero".into()));
                }
                per.push(row.iter().map(|v| v / s).collect());
            }
            let [k0, k1] = key;
            bones.insert(h, (k0, k1), per);
        }
    }

    let mut driven: Ordered<(Value, Value, Value), ()> = Ordered::default();
    for rec in family {
        for d in listed_items(rec, "driven_channels")? {
            let t = (field(&d, "bone")?.clone(), field(&d, "channel")?.clone(), field(&d, "axis")?.clone());
            driven.insert(tuple_key(&[t.0.clone(), t.1.clone(), t.2.clone()])?, t, ());
        }
    }
    Ok(Keys { bones, driven, sliders: own, morphs, poses, centers, warnings })
}
