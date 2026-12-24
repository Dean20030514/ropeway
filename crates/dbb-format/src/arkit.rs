// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! ARKit face-capture names on top of a figure's face sliders (spec/FORMAT.md "ARKit names", plan item 9.3; was
//! src/dbb_format/arkit.py, plan item 29.3).
//!
//! The 52 names are Apple's (ARFaceAnchor.BlendShapeLocation); Left and Right are the face's own sides, as in Genesis 9.
//! Each name adds `weight * value` to the own value of one Genesis 9 slider, named by its Daz modifier
//! ([`sliders::modifier_name`]): a one-sided ARKit shape to the visible one-sided morph, a two-sided one to the control
//! Daz itself uses to drive both sides, a direction to the signed control (positive = left, forward, up; the left eye's
//! side-to-side control is positive inwards, the right eye's outwards). The table was made from Apple's names, the
//! controls of a Genesis 9 exported from Daz Studio 6.26 and the signs in Genesis 9's own formulas, and compared with
//! Diffeomorphic's `data/facs/genesis9.json` (GPL-2.0-or-later) and daz3d/DazToRoblox (Apache-2.0); see
//! docs/调研.md part 3, 9.3.

use crate::num::{self, Float};
use crate::record::{compared, field, float, get, items, num_value, number, unpack};
use crate::sliders;
use crate::value::{Dict, Value};
use crate::{Error, Result};

pub const NAMES: [&str; 52] = [
    "eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeSquintLeft",
    "eyeWideLeft", "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight",
    "eyeSquintRight", "eyeWideRight", "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel",
    "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight", "browDownLeft", "browDownRight", "browInnerUp",
    "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "noseSneerLeft",
    "noseSneerRight", "tongueOut",
];

/// ARKit name -> (Daz modifier name, weight)
pub const GENESIS9: [(&str, &str, f64); 52] = [
    ("eyeBlinkLeft", "facs_bs_EyeBlinkLeft", 1.0),
    ("eyeLookDownLeft", "facs_ctrl_EyeLookUp-DownLeft", -1.0),
    ("eyeLookInLeft", "facs_ctrl_EyeLookSide-SideLeft", 1.0),
    ("eyeLookOutLeft", "facs_ctrl_EyeLookSide-SideLeft", -1.0),
    ("eyeLookUpLeft", "facs_ctrl_EyeLookUp-DownLeft", 1.0),
    ("eyeSquintLeft", "facs_bs_EyeSquintLeft", 1.0),
    ("eyeWideLeft", "facs_ctrl_EyeWideLeft", 1.0),
    ("eyeBlinkRight", "facs_bs_EyeBlinkRight", 1.0),
    ("eyeLookDownRight", "facs_ctrl_EyeLookUp-DownRight", -1.0),
    ("eyeLookInRight", "facs_ctrl_EyeLookSide-SideRight", -1.0),
    ("eyeLookOutRight", "facs_ctrl_EyeLookSide-SideRight", 1.0),
    ("eyeLookUpRight", "facs_ctrl_EyeLookUp-DownRight", 1.0),
    ("eyeSquintRight", "facs_bs_EyeSquintRight", 1.0),
    ("eyeWideRight", "facs_ctrl_EyeWideRight", 1.0),
    ("jawForward", "facs_ctrl_JawForward-Recess", 1.0),
    ("jawLeft", "facs_ctrl_JawLeft-Right", 1.0),
    ("jawRight", "facs_ctrl_JawLeft-Right", -1.0),
    ("jawOpen", "facs_bs_JawOpen", 1.0),
    ("mouthClose", "facs_ctrl_MouthClose", 1.0),
    ("mouthFunnel", "facs_ctrl_MouthFunnel", 1.0),
    ("mouthPucker", "facs_ctrl_MouthPucker", 1.0),
    ("mouthLeft", "facs_ctrl_MouthLeft-Right", 1.0),
    ("mouthRight", "facs_ctrl_MouthLeft-Right", -1.0),
    ("mouthSmileLeft", "facs_bs_MouthSmileLeft", 1.0),
    ("mouthSmileRight", "facs_bs_MouthSmileRight", 1.0),
    ("mouthFrownLeft", "facs_bs_MouthFrownLeft", 1.0),
    ("mouthFrownRight", "facs_bs_MouthFrownRight", 1.0),
    ("mouthDimpleLeft", "facs_bs_MouthDimpleLeft", 1.0),
    ("mouthDimpleRight", "facs_bs_MouthDimpleRight", 1.0),
    ("mouthStretchLeft", "facs_bs_MouthStretchLeft", 1.0),
    ("mouthStretchRight", "facs_bs_MouthStretchRight", 1.0),
    ("mouthRollLower", "facs_ctrl_MouthRollLower", 1.0),
    ("mouthRollUpper", "facs_ctrl_MouthRollUpper", 1.0),
    ("mouthShrugLower", "facs_ctrl_MouthShrugLower", 1.0),
    ("mouthShrugUpper", "facs_ctrl_MouthShrugUpper", 1.0),
    ("mouthPressLeft", "facs_ctrl_MouthPressLeft", 1.0),
    ("mouthPressRight", "facs_ctrl_MouthPressRight", 1.0),
    ("mouthLowerDownLeft", "facs_bs_MouthLowerDownLeft", 1.0),
    ("mouthLowerDownRight", "facs_bs_MouthLowerDownRight", 1.0),
    ("mouthUpperUpLeft", "facs_bs_MouthUpperUpLeft", 1.0),
    ("mouthUpperUpRight", "facs_bs_MouthUpperUpRight", 1.0),
    ("browDownLeft", "facs_bs_BrowDownLeft", 1.0),
    ("browDownRight", "facs_bs_BrowDownRight", 1.0),
    ("browInnerUp", "facs_ctrl_BrowInnerUp", 1.0),
    ("browOuterUpLeft", "facs_bs_BrowOuterUpLeft", 1.0),
    ("browOuterUpRight", "facs_bs_BrowOuterUpRight", 1.0),
    ("cheekPuff", "facs_ctrl_CheekPuff", 1.0),
    ("cheekSquintLeft", "facs_bs_CheekSquintLeft", 1.0),
    ("cheekSquintRight", "facs_bs_CheekSquintRight", 1.0),
    ("noseSneerLeft", "facs_bs_NoseSneerLeft", 1.0),
    ("noseSneerRight", "facs_bs_NoseSneerRight", 1.0),
    ("tongueOut", "facs_bs_TongueOut", 1.0),
];

/// An entry of a name table, `modifier, weight = table.get(name, (None, 0.0))`: the Daz modifier (None or empty: no
/// slider) and the weight (`float()` of it is read only for a name that reaches a slider)
pub type Entry = (Value, Value);

/// The Genesis 9 table as a lookup
pub fn genesis9(name: &str) -> Result<Entry> {
    Ok(match GENESIS9.iter().find(|(n, _, _)| *n == name) {
        Some((_, m, w)) => (Value::str(*m), Value::Float(*w)),
        None => (Value::Null, Value::Float(0.0)),
    })
}

/// A slider an ARKit name reaches: its control id (a Value: the caller's own id), range and terms
#[derive(Clone, Debug)]
pub struct Target {
    pub id: Value,
    pub min: f64,
    pub max: f64,
    pub clamped: bool,
    pub terms: Vec<(String, f64)>,
}

/// What [`layer`] gives
#[derive(Clone, Debug, Default)]
pub struct Layer {
    pub names: Vec<String>,
    pub targets: Vec<Target>,
    pub missing: Vec<String>,
}

impl Layer {
    /// As a record: {"names", "targets": [{"id", "min", "max", "clamped", "terms": [[name, weight]]}], "missing"}
    pub fn to_value(&self) -> Value {
        let strs = |xs: &[String]| Value::List(xs.iter().map(|s| Value::str(s.as_str())).collect());
        let targets = self
            .targets
            .iter()
            .map(|t| {
                let mut d = Dict::new();
                d.insert("id", t.id.clone());
                d.insert("min", Value::Float(t.min));
                d.insert("max", Value::Float(t.max));
                d.insert("clamped", Value::Bool(t.clamped));
                let terms = t.terms.iter().map(|(n, w)| Value::List(vec![Value::str(n.as_str()), Value::Float(*w)]));
                d.insert("terms", Value::List(terms.collect()));
                Value::Dict(d)
            })
            .collect();
        let mut out = Dict::new();
        out.insert("names", strs(&self.names));
        out.insert("targets", Value::List(targets));
        out.insert("missing", strs(&self.missing));
        Value::Dict(out)
    }
}

fn control_id(c: &Value) -> Result<&str> {
    let id = field(c, "id")?;
    id.as_str()
        .ok_or_else(|| Error::Attribute(format!("'{}' object has no attribute 'rpartition'", id.type_name())))
}

/// The ARKit layer of a figure whose slider Control records are `controls`: the ARKit names that reach a slider (in
/// NAMES order), the targets (in the order of `controls`; terms in NAMES order) and the names whose slider is not
/// among `controls`. `table` looks a name up (default [`genesis9`]). A modifier name that two sliders share goes to
/// the first.
pub fn layer(controls: &[Value], figure_name: &str, table: &dyn Fn(&str) -> Result<Entry>) -> Result<Layer> {
    let mut by_modifier: Vec<(String, usize)> = Vec::new();
    for (k, c) in controls.iter().enumerate() {
        if get(c, "slider")?.is_some_and(Value::truthy) {
            if let Some(name) = sliders::modifier_name(control_id(c)?, figure_name) {
                if !by_modifier.iter().any(|(m, _)| *m == name) {
                    by_modifier.push((name, k));
                }
            }
        }
    }
    // control id -> terms, keyed by the id's value as Python's dict keys it
    let mut terms: Vec<(Value, Vec<(String, f64)>)> = Vec::new();
    let mut out = Layer::default();
    for name in NAMES {
        let (modifier, weight) = table(name)?;
        // `by_modifier.get(modifier) if modifier else None`: its keys are str
        if matches!(modifier, Value::List(_) | Value::Dict(_) | Value::Arr(_)) {
            return Err(Error::Type(format!("unhashable type: '{}'", modifier.type_name())));
        }
        let c = modifier.as_str().filter(|m| !m.is_empty()).and_then(|m| by_modifier.iter().find(|(n, _)| n == m));
        let Some(&(_, k)) = c else {
            out.missing.push(name.to_string());
            continue;
        };
        out.names.push(name.to_string());
        let id = field(&controls[k], "id")?;
        let weight = float(&weight)?;
        match terms.iter_mut().find(|(i, _)| i.py_eq(id)) {
            Some((_, t)) => t.push((name.to_string(), weight)),
            None => terms.push((id.clone(), vec![(name.to_string(), weight)])),
        }
    }
    for c in controls {
        if !get(c, "slider")?.is_some_and(Value::truthy) {
            continue;
        }
        let id = field(c, "id")?;
        let Some((_, t)) = terms.iter().find(|(i, _)| i.py_eq(id)) else { continue };
        out.targets.push(Target {
            id: id.clone(),
            min: float(field(c, "min")?)?,
            max: float(field(c, "max")?)?,
            clamped: field(c, "clamped")?.truthy(),
            terms: t.clone(),
        });
    }
    Ok(out)
}

/// A target slider's own value with the ARKit names added: user + sum(weight * value), clamped to the slider's range
/// when it is clamped, as Daz clamps an own value it is given. `target` is a record (`terms`, `clamped`, `min`,
/// `max`, read as the old code read them); `values(name)` is `values.get(name, 0.0)` (ARKit name -> value). A clamped
/// value is `min(max(v, min), max)`: a bound that wins comes back as it was given (an int stays an int).
pub fn own_value(user: &Value, target: &Value, values: &dyn Fn(&Value) -> Result<Value>) -> Result<Value> {
    let user = float(user)?;
    let mut parts = Vec::new();
    for term in items(field(target, "terms")?)? {
        let [name, w] = unpack::<2>(&term)?;
        let x = float(&values(&name)?)?;
        let w = number(&w).map_err(|_| match w {
            Value::Str(_) | Value::List(_) | Value::Arr(_) => {
                Error::Type("can't multiply sequence by non-int of type 'float'".into())
            }
            Value::Other(ref o) if o.items.is_some() => {
                Error::Type("can't multiply sequence by non-int of type 'float'".into())
            }
            _ => Error::Type(format!("unsupported operand type(s) for *: '{}' and 'float'", w.type_name())),
        })?;
        parts.push(w * x);
    }
    let v = num_value(Float(user) + num::sum(parts));
    if !field(target, "clamped")?.truthy() {
        return Ok(v);
    }
    // max(v, lo) keeps v unless lo > v; min(r, hi) keeps r unless hi < r
    let lo = field(target, "min")?;
    let (lo_n, v_n) = compared(lo, ">", &v)?;
    let r = if lo_n > v_n { lo } else { &v };
    let hi = field(target, "max")?;
    let (hi_n, r_n) = compared(hi, "<", r)?;
    Ok(if hi_n < r_n { hi.clone() } else { r.clone() })
}

/// Slider id -> own value for every slider (`user`: slider id -> the user's value); `targets` get [`own_value`]
pub fn own_values(user: &Value, targets: &[Value], values: &dyn Fn(&Value) -> Result<Value>) -> Result<Value> {
    let Value::Dict(u) = user else {
        return Err(Error::Type(format!("'{}' object is not a mapping", user.type_name())));
    };
    let mut out = u.clone();
    for t in targets {
        let id = field(t, "id")?;
        // user.get(t["id"], 0.0): an unhashable id fails there
        if matches!(id, Value::List(_) | Value::Dict(_) | Value::Arr(_)) {
            return Err(Error::Type(format!("unhashable type: '{}'", id.type_name())));
        }
        let start = id.as_str().and_then(|s| u.get(s)).cloned().unwrap_or(Value::Float(0.0));
        let v = own_value(&start, t, values)?;
        let key = id.as_str().ok_or_else(|| Error::Type(format!("a slider id is a str, not '{}'", id.type_name())))?;
        out.insert(key, v);
    }
    Ok(Value::Dict(out))
}

/// The hidden property importers give a target slider's own value with the ARKit names added.
pub fn own_property(slider_id: &str) -> String {
    sliders::property_name(&format!("_dbb_own:{slider_id}"))
}

/// `dict(d, key=value)`
fn with(d: &Value, key: &str, value: Value) -> Result<Value> {
    let mut out = match d {
        Value::Dict(dict) => dict.clone(),
        v => return Err(Error::Type(format!("'{}' object is not a mapping", v.type_name()))),
    };
    out.insert(key, value);
    Ok(Value::Dict(out))
}

fn one(key: &str, value: Value) -> Dict {
    let mut d = Dict::new();
    d.insert(key, value);
    d
}

/// `layer`'s names and targets in a form Blender ID properties hold (no lists of strings): names and terms as lists of
/// dicts. `lay` is `layer`'s result as a record (its "names" and "targets"; a target keeps its other keys).
/// [`from_properties`] undoes it.
pub fn to_properties(lay: &Value) -> Result<Value> {
    let names = items(field(lay, "names")?)?.into_iter().map(|n| Value::Dict(one("name", n))).collect();
    let mut targets = Vec::new();
    for t in items(field(lay, "targets")?)? {
        let mut terms = Vec::new();
        for term in items(field(&t, "terms")?)? {
            let [n, w] = pair(&term)?;
            let mut d = one("name", n);
            d.insert("weight", w);
            terms.push(Value::Dict(d));
        }
        targets.push(with(&t, "terms", Value::List(terms))?);
    }
    let mut out = one("names", Value::List(names));
    out.insert("targets", Value::List(targets));
    Ok(Value::Dict(out))
}

/// `n, w = term`
fn pair(term: &Value) -> Result<[Value; 2]> {
    crate::record::unpack::<2>(term)
}

/// The names and targets of [`to_properties`]' result (as plain Python: an ID property's `to_dict()`); None or an empty
/// one gives no names and no targets.
pub fn from_properties(props: &Value) -> Result<Value> {
    let mut out = Dict::new();
    if !props.truthy() {
        out.insert("names", Value::List(Vec::new()));
        out.insert("targets", Value::List(Vec::new()));
        return Ok(Value::Dict(out));
    }
    let get = |key: &str| -> Result<Vec<Value>> {
        match props {
            Value::Dict(d) => d.get(key).map_or(Ok(Vec::new()), items),
            v => Err(Error::Attribute(format!("'{}' object has no attribute 'get'", v.type_name()))),
        }
    };
    let names = get("names")?.iter().map(|d| Ok(Value::str(field(d, "name")?.py_str()))).collect::<Result<_>>()?;
    let mut targets = Vec::new();
    for t in get("targets")? {
        // dict(t, id=str(t["id"]), min=float(t["min"]), max=..., clamped=..., terms=[...]): the keywords in order
        let id = Value::str(field(&t, "id")?.py_str());
        let min = Value::Float(float(field(&t, "min")?)?);
        let max = Value::Float(float(field(&t, "max")?)?);
        let clamped = Value::Bool(field(&t, "clamped")?.truthy());
        let mut terms = Vec::new();
        for d in items(field(&t, "terms")?)? {
            terms.push(Value::List(vec![
                Value::str(field(&d, "name")?.py_str()),
                Value::Float(float(field(&d, "weight")?)?),
            ]));
        }
        let mut r = with(&t, "id", id)?;
        r = with(&r, "min", min)?;
        r = with(&r, "max", max)?;
        r = with(&r, "clamped", clamped)?;
        targets.push(with(&r, "terms", Value::List(terms))?);
    }
    out.insert("names", Value::List(names));
    out.insert("targets", Value::List(targets));
    Ok(Value::Dict(out))
}
