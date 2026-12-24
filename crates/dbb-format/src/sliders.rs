// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Sliders (spec/FORMAT.md "Sliders"): the names importers give their properties, and what they add to bone channels
//! (was src/dbb_format/sliders.py, plan item 29.3).

use crate::formula::{self as F, Id, Interner, Op, Records, Source};
use crate::num::{Float, Num};
use crate::pose::axis_index;
use crate::record::{field, items, num_value, number};
use crate::sha1;
use crate::value::{Dict, Value};
use crate::{Error, Result};
use std::collections::HashMap;

/// a Blender ID property name holds at most 63 bytes
pub const NAME_BYTES: usize = 63;
/// degrees or cm: a channel value this close to another is the same (Blender's float32 matrices: ~1e-5)
pub const SAME: f64 = 1e-4;

/// `name` (a control id) as a Blender property name: unchanged when it fits, else cut and made unique with a hash of
/// the whole name.
pub fn property_name(name: &str) -> String {
    let raw = name.as_bytes();
    if raw.len() <= NAME_BYTES {
        return name.to_string();
    }
    // raw[:54].decode("utf-8", "ignore"): a character the cut splits is left out
    let head = name.floor_char_boundary(NAME_BYTES - 9);
    format!("{}~{}", &name[..head], &sha1::hexdigest(raw)[..8])
}

/// The property that holds an intermediate control's value (one too long to inline into the expressions that read
/// it); Blender's Custom Properties panel does not list names that start with "_".
pub fn hidden_name(cid: &str) -> String {
    property_name(&format!("_dbb:{cid}"))
}

/// The hidden helper bone importers give `bone` for its slider parts: role "offset" (added to its channels), "pivot+"
/// and "pivot-" (its centre moved by the sliders, and back).
pub fn helper_name(bone: &str, role: &str) -> String {
    property_name(&format!("{bone}.dbb_{role}"))
}

/// The Daz modifier a pose preset sets a slider's own value through (`name://@selection#<modifier>:?value/value`, as
/// Daz's own expression presets do): `<figure>:<property>` (a property of the figure node) -> the property,
/// `<modifier>:Value` (a morph's value) -> the modifier; None for other owners (a bone's property) and for names a
/// preset URL cannot hold.
pub fn modifier_name(control_id: &str, figure_name: &str) -> Option<String> {
    let (owner, prop) = control_id.rsplit_once(':')?;
    if owner.is_empty() || prop.is_empty() {
        return None;
    }
    let name = if owner == figure_name {
        prop
    } else if prop == "Value" {
        owner
    } else {
        return None;
    };
    (!name.is_empty() && !name.contains([':', '/', '?', '#'])).then(|| name.to_string())
}

/// The group a slider is listed under (its Daz property path, `Control.group`): /Pose Controls/Head/<group> for the
/// face, /Pose Controls/<group> for the body, the whole path elsewhere. "Send to Blender" offers the same groups.
pub fn group_key(path: &str) -> String {
    let parts: Vec<&str> = path.split('/').collect();
    if parts.len() < 3 || parts[1] != "Pose Controls" {
        return path.to_string();
    }
    let n = if parts[2] == "Head" && parts.len() > 3 { 4 } else { 3 };
    parts[..n].join("/")
}

/// Ids of the slider controls among Control records.
pub fn slider_ids(controls: &[Value]) -> Result<Vec<Value>> {
    let mut out = Vec::new();
    for c in controls {
        if field(c, "slider")?.truthy() {
            out.push(field(c, "id")?.clone());
        }
    }
    Ok(out)
}

/// `float(values[cid])` of the caller's control values
pub type Values<'a> = &'a dyn Fn(&Value) -> Result<f64>;

/// (bone, channel) -> [x, y, z]: what the controls add to the user's own channel values (`values`: control id ->
/// value, from `formula.evaluate`).
pub fn channel_offsets(offset_channels: &[Value], values: Values) -> Result<Vec<((Value, Value), [f64; 3])>> {
    let mut out: Vec<((Value, Value), [f64; 3])> = Vec::new();
    for d in offset_channels {
        let key = (field(d, "bone")?.clone(), field(d, "channel")?.clone());
        let at = match out.iter().position(|(k, _)| k.0.py_eq(&key.0) && k.1.py_eq(&key.1)) {
            Some(i) => i,
            None => {
                out.push((key, [0.0; 3]));
                out.len() - 1
            }
        };
        let k = axis_index(field(d, "axis")?)?;
        let v = values(field(d, "control")?)?;
        let slot = out[at].1.get_mut(k).ok_or_else(|| Error::Index("list index out of range".into()))?;
        *slot += v;
    }
    Ok(out)
}

/// (factors, divisors) of `scale_helpers`: control ids
pub type Helper = (Vec<Value>, Vec<Value>);

/// Bone name -> (factors, divisors): control ids whose product divided by the divisors' product a bone is scaled by
/// in an application whose bones inherit their parent's scale fully, so that it shows Daz's general scales
/// (spec/FORMAT.md "Sliders"): a bone of `scale_channels` (bone not None) by its control; a bone that does not
/// inherit scale divided by its parent's scale, the product of the scale controls of the parent and, while they
/// inherit scale, of its ancestors. Only bones with a factor or a divisor are listed; constant parts are left out (an
/// importer puts the scale as sent on the bone itself and divides it by the helper's then). `bones`: dicts with
/// `name`, `parent` and `inherits_scale` (parents first or not).
pub fn scale_helpers(bones: &[Value], scale_channels: &[Value]) -> Result<Vec<(String, Helper)>> {
    let mut sc: HashMap<String, Value> = HashMap::new();
    for s in scale_channels {
        let bone = field(s, "bone")?;
        if !bone.is_null() {
            let control = field(s, "control")?.clone();
            sc.insert(bone.py_str(), control);
        }
    }
    if sc.is_empty() {
        return Ok(vec![]);
    }
    let mut by: HashMap<String, &Value> = HashMap::new();
    for b in bones {
        by.insert(field(b, "name")?.py_str(), b);
    }
    // `b["parent"] if b["parent"] in by else None`
    let parent_of = |b: &Value| -> Result<Option<String>> {
        Ok(match field(b, "parent")? {
            Value::Null => None,
            p => Some(p.py_str()).filter(|p| by.contains_key(p)),
        })
    };
    struct Of<'a> {
        by: &'a HashMap<String, &'a Value>,
        sc: &'a HashMap<String, Value>,
        dynamic: HashMap<String, Vec<Value>>,
    }
    // bone -> scale controls in its scale relative to the figure
    fn of(st: &mut Of, name: &str, seen: &[String], parent_of: &dyn Fn(&Value) -> Result<Option<String>>) -> Result<Vec<Value>> {
        if let Some(d) = st.dynamic.get(name) {
            return Ok(d.clone());
        }
        let Some(b) = st.by.get(name).copied() else { return Ok(vec![]) };
        if seen.iter().any(|s| s == name) {
            return Ok(vec![]);
        }
        let parent = parent_of(b)?;
        let mut up = match parent {
            Some(p) if !p.is_empty() && field(b, "inherits_scale")?.truthy() => {
                let mut seen = seen.to_vec();
                seen.push(name.to_string());
                of(st, &p, &seen, parent_of)?
            }
            _ => vec![],
        };
        if let Some(c) = st.sc.get(name) {
            up.push(c.clone());
        }
        st.dynamic.insert(name.to_string(), up.clone());
        Ok(up)
    }
    let mut st = Of { by: &by, sc: &sc, dynamic: HashMap::new() };
    let mut out: Vec<(String, Helper)> = Vec::new();
    for b in bones {
        let name = field(b, "name")?.py_str();
        let parent = parent_of(b)?;
        let factors: Vec<Value> = sc.get(&name).cloned().into_iter().collect();
        let divisors = match parent {
            Some(p) if !p.is_empty() && !field(b, "inherits_scale")?.truthy() => of(&mut st, &p, &[], &parent_of)?,
            _ => vec![],
        };
        if !factors.is_empty() || !divisors.is_empty() {
            match out.iter_mut().find(|(n, _)| *n == name) {
                Some(slot) => slot.1 = (factors, divisors),
                None => out.push((name, (factors, divisors))),
            }
        }
    }
    Ok(out)
}

/// The value of a `scale_helpers` entry (factors, divisors) for control values `values` (id -> value).
pub fn helper_scale(entry: &Helper, values: Values) -> Result<f64> {
    let mut v = 1.0;
    for cid in &entry.0 {
        v *= values(cid)?;
    }
    for cid in &entry.1 {
        let d = values(cid)?;
        if d == 0.0 {
            return Err(Error::ZeroDivision("float division by zero".into()));
        }
        v /= d;
    }
    Ok(v)
}

/// `d.get(key, [])` (or `d.get(key) or []`) as a list of records
fn list_of(d: &Value, key: &str, or_empty: bool) -> Result<Vec<Value>> {
    match d.get(key) {
        None => Ok(vec![]),
        Some(v) if or_empty && !v.truthy() => Ok(vec![]),
        Some(v) => items(v),
    }
}

/// `own` as formula.evaluate takes it: control id -> own value
fn owns(own: Option<&Value>, ids: &mut Interner) -> Result<HashMap<Id, F::F<Num>>> {
    let mut out = HashMap::new();
    if let Some(Value::Dict(d)) = own {
        for (k, v) in d.iter() {
            out.insert(ids.intern(&Value::str(k)), number(v));
        }
    }
    Ok(out)
}

/// Bone name (None: the figure) -> (value, own value) of each of the figure's scale channels (`formulas`: `controls`
/// and `scale_channels`, spec/FORMAT.md "Sliders"): the general scale Daz shows for the sliders' own values `own` (id
/// -> value; their `value` when None), and the channel's own value (its control's `value`). Scale controls read no
/// bone.
pub fn scale_values(formulas: &Value, own: Option<&Value>) -> Result<Vec<(Value, (f64, f64))>> {
    let channels = list_of(formulas, "scale_channels", true)?;
    if channels.is_empty() {
        return Ok(vec![]);
    }
    let mut ids = Interner::default();
    let mut controls = Records::new(&list_of(formulas, "controls", false)?, &mut ids)?;
    let roots = channels.iter().map(|s| Ok(ids.intern(field(s, "control")?))).collect::<Result<Vec<_>>>()?;
    let owns = owns(own, &mut ids)?;
    let mut read = |_: usize| -> F::FResult<Num> { Ok(Float(0.0)) };
    let values = F::evaluate(&mut controls, &mut read, &owns, Some(&roots), &ids).map_err(|e| F::error_of(e, &ids, None))?;
    let values: HashMap<Id, Num> = values.into_iter().collect();
    let mut out: Vec<(Value, (f64, f64))> = Vec::new();
    for (s, &id) in channels.iter().zip(&roots) {
        let bone = field(s, "bone")?.clone();
        let v = values.get(&id).ok_or_else(|| Error::Key(ids.value(id).py_str()))?.f();
        let rec = controls.records.get(&id).ok_or_else(|| Error::Key(ids.value(id).py_str()))?;
        let own_value = number(field(rec, "value")?)?.f();
        match out.iter_mut().find(|(b, _)| b.py_eq(&bone)) {
            Some(slot) => slot.1 = (v, own_value),
            None => out.push((bone, (v, own_value))),
        }
    }
    Ok(out)
}

/// BonePose-like `channels` (`scale`, `general_scale`) with the own values a pose preset holds for a channel whose
/// general scale a scale channel gives, `scale` = (value, own value) of `scale_values`: the per-axis scale divided by
/// the value (what Daz's shape gives it comes on top), the general scale its own value.
pub fn own_scale(channels: &Value, (value, own_value): (Num, Num)) -> Result<Value> {
    let Value::Dict(d) = channels else {
        return Err(Error::Type(format!("'{}' object is not iterable", channels.type_name())));
    };
    let mut out = d.clone();
    if value.abs() > 1e-12 {
        let scale = items(field(channels, "scale")?)?
            .iter()
            .map(|s| Ok(Value::Float(number(s)?.f() / value.f())))
            .collect::<Result<Vec<_>>>()?;
        out.insert("scale", Value::List(scale));
    }
    out.insert("general_scale", num_value(own_value));
    Ok(Value::Dict(out))
}

/// The own values of a pose, as a pose preset holds them (spec/FORMAT.md "DSON assets written by Blender to Daz"):
/// Daz takes a preset's channel values as the channels' own values and adds what their formulas give. `pose`:
/// BonePose-like dicts (`bone`, `rotation`, `translation`, ...) with what Daz shows; `formulas`: `controls`,
/// `driven_channels` and `offset_channels` of the figure (spec/FORMAT.md "Controls", "Sliders"); `own`: slider id ->
/// own value. A channel a formula drives gets the own value at which Daz shows the pose's value, clamp((own + sum of
/// the other inputs) * product of the multiply inputs), the inputs read from `pose` (bone rotations as Daz shows them)
/// and the sliders at `own` (an offset channel's control `value` counts as an input: a constant's); a driven channel
/// whose control shows the value with its own `value` (the user's part as exported) keeps that; a bone of
/// `scale_channels` its scale as `own_scale` gives it. Returns (new BonePose dicts, number of channel values
/// changed); FormulaError on a cycle, an unknown control or a bone source `pose` lacks.
pub fn own_pose(pose: &[Value], formulas: &Value, own: Option<&Value>) -> Result<(Vec<Value>, i64)> {
    let mut ids = Interner::default();
    let mut controls = Records::new(&list_of(formulas, "controls", false)?, &mut ids)?;
    let mut by_bone: HashMap<String, &Value> = HashMap::new();
    for p in pose {
        by_bone.insert(field(p, "bone")?.py_str(), p);
    }
    let read = |src: &Value| -> Result<f64> {
        let bone = field(src, "bone")?;
        let Some(p) = by_bone.get(&bone.py_str()) else {
            return Err(Error::Formula(format!("a control reads bone {}, which the pose does not have", bone.repr())));
        };
        if field(src, "channel")?.as_str() != Some("rotation") {
            return Ok(0.0);
        }
        Ok(number(&crate::record::item(field(p, "rotation")?, axis_index(field(src, "axis")?)? as i64)?)?.f())
    };
    let mut channels: Vec<(Value, bool)> = Vec::new();
    for (key, driven) in [("driven_channels", true), ("offset_channels", false)] {
        for d in list_of(formulas, key, false)? {
            if by_bone.contains_key(&field(&d, "bone")?.py_str()) {
                channels.push((d, driven));
            }
        }
    }
    let roots = channels.iter().map(|(d, _)| Ok(ids.intern(field(d, "control")?))).collect::<Result<Vec<_>>>()?;
    let owns = owns(own, &mut ids)?;
    let sources = std::mem::take(&mut controls.sources);
    let raised: std::cell::RefCell<Option<Error>> = Default::default();
    // Records::new read every input, so `sources` holds every source evaluate can ask for
    let mut read_source = |i: usize| -> F::FResult<Num> {
        read(&sources[i]).map(Float).map_err(|e| {
            *raised.borrow_mut() = Some(e);
            F::FErr::Callback
        })
    };
    let values = F::evaluate(&mut controls, &mut read_source, &owns, Some(&roots), &ids)
        .map_err(|e| F::error_of(e, &ids, raised.borrow_mut().take()))?;
    let values: HashMap<Id, Num> = values.into_iter().collect();
    // out = {p["bone"]: dict(p, rotation=list(...), translation=list(...)) for p in pose}
    let mut out: Vec<(String, Dict)> = Vec::new();
    for p in pose {
        let Value::Dict(d) = p else { return Err(Error::Type("a BonePose is a dict".into())) };
        let name = field(p, "bone")?.py_str();
        match out.iter_mut().find(|(n, _)| *n == name) {
            Some(slot) => slot.1 = d.clone(),
            None => out.push((name, d.clone())),
        }
    }
    let mut changed = 0i64;
    for ((d, driven), &id) in channels.iter().zip(&roots) {
        let c = controls.get_control(id).cloned().ok_or_else(|| Error::Key(ids.value(id).py_str()))?;
        // an offset channel's control is what Daz adds, its `value` included (0, or a constant's value); a driven
        // channel's `value` is the user's part
        let own_value = c.value.clone()?;
        let mut add = if *driven { Float(0.0) } else { own_value.float() };
        let mut factor = Float(1.0);
        for inp in &c.inputs.clone()? {
            let x = match inp.source.clone()? {
                Source::Control(sub) => *values.get(&sub).ok_or_else(|| Error::Key(ids.value(sub).py_str()))?,
                Source::Other(i) => Float(read(&sources[i])?),
            };
            let v = F::input_value(inp, x)?;
            if inp.op.clone()? == Op::Multiply {
                factor = factor * v;
            } else {
                add = add + v;
            }
        }
        let k = axis_index(field(d, "axis")?)?;
        let bone = field(d, "bone")?.py_str();
        let channel = field(d, "channel")?.py_str();
        let shown = number(&crate::record::item(field(by_bone[&bone], &channel)?, k as i64)?)?.f();
        let mine = *values.get(&id).ok_or_else(|| Error::Key(ids.value(id).py_str()))?;
        let raw = if *driven && (mine - shown).abs() <= SAME {
            own_value.f() // the formula shows the value with the user's part as exported
        } else if factor.abs() > 1e-12 {
            (Float(shown).div(factor)? - add).f()
        } else {
            (Float(shown) - add).f() // Daz shows 0 whatever the own value; keep the user's part apart from the formula's
        };
        if (raw - shown).abs() > SAME {
            changed += 1;
        }
        let rec = &mut out.iter_mut().find(|(n, _)| *n == bone).expect("every bone of the pose").1;
        let list = rec.get_mut(&channel).ok_or_else(|| Error::Key(channel.clone()))?;
        let mut values_list = items(list)?;
        *values_list.get_mut(k).ok_or_else(|| Error::Index("list assignment index out of range".into()))? =
            Value::Float(raw);
        *list = Value::List(values_list);
    }
    for (bone, (value, own_value)) in scale_values(formulas, own)? {
        // shape sliders' scales (plan item 21.1)
        if bone.is_null() {
            continue;
        }
        let name = bone.py_str();
        let Some(slot) = out.iter_mut().find(|(n, _)| *n == name) else { continue };
        let Some(before) = slot.1.get("scale").cloned() else { continue };
        let after = own_scale(&Value::Dict(slot.1.clone()), (Float(value), Float(own_value)))?;
        let a = items(&before)?;
        let b = items(field(&after, "scale")?)?;
        for (x, y) in a.iter().zip(&b) {
            if (number(x)? - number(y)?).abs() > SAME {
                changed += 1;
                break;
            }
        }
        if let Value::Dict(d) = after {
            slot.1 = d;
        }
    }
    let result = pose
        .iter()
        .map(|p| {
            let name = field(p, "bone")?.py_str();
            Ok(Value::Dict(out.iter().find(|(n, _)| *n == name).expect("every bone").1.clone()))
        })
        .collect::<Result<Vec<_>>>()?;
    Ok((result, changed))
}
