// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.sliders` (plan item 29.3): the names importers give slider properties, and what sliders add to bone
//! channels (spec/FORMAT.md "Sliders"). Records are read as [`Value`]s; `values` maps are read with Python's own
//! `values[id]` and `float()`.

use crate::value::{record_of, to_py, to_value};
use crate::{float, items, nums, ok, py_num, Raised};
use dbb_format::num::Num;
use dbb_format::sliders as S;
use dbb_format::value::Value;
use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyTuple};
use std::collections::HashSet;

pub(crate) fn values_of(o: &Bound<'_, PyAny>) -> PyResult<Vec<Value>> {
    items(o)?.iter().map(to_value).collect()
}

/// `float(values[cid])`, a Python error kept in `raised`
fn reader<'a, 'py>(
    py: Python<'py>,
    values: &'a Bound<'py, PyAny>,
    raised: &'a Raised,
) -> impl Fn(&Value) -> dbb_format::Result<f64> + 'a {
    move |cid: &Value| {
        let got = to_py(py, cid, None).and_then(|k| values.get_item(k)).and_then(|v| float(&v));
        got.map_err(|e| raised.keep(e))
    }
}

/// `name` (a control id) as a Blender property name: unchanged when it fits, else cut and made unique with a hash of
/// the whole name.
#[pyfunction]
fn property_name(name: &str) -> String {
    S::property_name(name)
}

/// The property that holds an intermediate control's value (one too long to inline into the expressions that read
/// it); Blender's Custom Properties panel does not list names that start with "_".
#[pyfunction]
fn hidden_name(cid: &str) -> String {
    S::hidden_name(cid)
}

/// The hidden helper bone importers give `bone` for its slider parts: role "offset" (added to its channels), "pivot+"
/// and "pivot-" (its centre moved by the sliders, and back).
#[pyfunction]
fn helper_name(bone: &Bound<'_, PyAny>, role: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(S::helper_name(bone.str()?.to_str()?, role.str()?.to_str()?))
}

/// The Daz modifier a pose preset sets a slider's own value through (`name://@selection#<modifier>:?value/value`, as
/// Daz's own expression presets do): `<figure>:<property>` (a property of the figure node) -> the property,
/// `<modifier>:Value` (a morph's value) -> the modifier; None for other owners (a bone's property) and for names a
/// preset URL cannot hold.
#[pyfunction]
fn modifier_name(control_id: &str, figure_name: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    // a figure name that is not a str equals no owner; "" equals none either (an empty owner gives None first)
    let figure = match figure_name.cast::<PyString>() {
        Ok(s) => s.to_str()?.to_string(),
        Err(_) => String::new(),
    };
    Ok(S::modifier_name(control_id, &figure))
}

/// The group a slider is listed under (its Daz property path, `Control.group`): /Pose Controls/Head/<group> for the
/// face, /Pose Controls/<group> for the body, the whole path elsewhere. "Send to Blender" offers the same groups.
#[pyfunction]
fn group_key(path: &str) -> String {
    S::group_key(path)
}

/// (bone, channel) -> [x, y, z]: what the controls add to the user's own channel values (`values`: control id ->
/// value, from `control_values`).
#[pyfunction]
fn channel_offsets<'py>(
    py: Python<'py>,
    offset_channels: &Bound<'py, PyAny>,
    values: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyDict>> {
    let channels = values_of(offset_channels)?;
    let raised = Raised::default();
    let out = S::channel_offsets(&channels, &reader(py, values, &raised)).map_err(|e| raised.err(py, e))?;
    let d = PyDict::new(py);
    for ((bone, channel), v) in &out {
        let key = PyTuple::new(py, [to_py(py, bone, None)?, to_py(py, channel, None)?])?;
        d.set_item(key, PyList::new(py, v)?)?;
    }
    Ok(d)
}

pub(crate) fn helpers_py<'py>(py: Python<'py>, helpers: &[(String, S::Helper)]) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    let ids = |xs: &[Value]| -> PyResult<Bound<'py, PyList>> {
        PyList::new(py, xs.iter().map(|v| to_py(py, v, None)).collect::<PyResult<Vec<_>>>()?)
    };
    for (name, (factors, divisors)) in helpers {
        d.set_item(name, PyTuple::new(py, [ids(factors)?, ids(divisors)?])?)?;
    }
    Ok(d)
}

/// Bone name -> (factors, divisors): control ids whose product divided by the divisors' product a bone is scaled by
/// in an application whose bones inherit their parent's scale fully, so that it shows Daz's general scales
/// (spec/FORMAT.md "Sliders"): a bone of `scale_channels` (bone not None) by its control; a bone that does not
/// inherit scale divided by its parent's scale, the product of the scale controls of the parent and, while they
/// inherit scale, of its ancestors. Only bones with a factor or a divisor are listed; constant parts are left out (an
/// importer puts the scale as sent on the bone itself and divides it by the helper's then). `bones`: dicts with
/// `name`, `parent` and `inherits_scale` (parents first or not).
#[pyfunction]
fn scale_helpers<'py>(
    py: Python<'py>,
    bones: &Bound<'py, PyAny>,
    scale_channels: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyDict>> {
    helpers_py(py, &ok(py, S::scale_helpers(&values_of(bones)?, &values_of(scale_channels)?))?)
}

/// The value of a `scale_helpers` entry (factors, divisors) for control values `values` (id -> value).
#[pyfunction]
fn helper_scale<'py>(py: Python<'py>, entry: &Bound<'py, PyAny>, values: &Bound<'py, PyAny>) -> PyResult<f64> {
    let factors = values_of(&entry.get_item(0)?)?;
    let divisors = values_of(&entry.get_item(1)?)?;
    let raised = Raised::default();
    S::helper_scale(&(factors, divisors), &reader(py, values, &raised)).map_err(|e| raised.err(py, e))
}

fn own_of(own: Option<&Bound<'_, PyAny>>) -> PyResult<Option<Value>> {
    own.filter(|o| !o.is_none()).map(to_value).transpose()
}

/// Bone name (None: the figure) -> (value, own value) of each of the figure's scale channels (`formulas`: `controls`
/// and `scale_channels`, spec/FORMAT.md "Sliders"): the general scale Daz shows for the sliders' own values `own` (id
/// -> value; their `value` when None), and the channel's own value (its control's `value`). Scale controls read no
/// bone.
#[pyfunction]
#[pyo3(signature = (formulas, own=None))]
fn scale_values<'py>(
    py: Python<'py>,
    formulas: &Bound<'py, PyAny>,
    own: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let out = ok(py, S::scale_values(&to_value(formulas)?, own_of(own)?.as_ref()))?;
    let d = PyDict::new(py);
    for (bone, (value, own_value)) in &out {
        d.set_item(to_py(py, bone, None)?, PyTuple::new(py, [*value, *own_value])?)?;
    }
    Ok(d)
}

/// BonePose-like `channels` (`scale`, `general_scale`) with the own values a pose preset holds for a channel whose
/// general scale a scale channel gives, `scale` = (value, own value) of `scale_values`: the per-axis scale divided by
/// the value (what Daz's shape gives it comes on top), the general scale its own value.
#[pyfunction]
fn own_scale<'py>(py: Python<'py>, channels: &Bound<'py, PyAny>, scale: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let [value, own_value] = nums::<2>(scale)?;
    let out = ok(py, S::own_scale(&to_value(channels)?, (value, own_value)))?;
    to_py(py, &out, None)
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
/// changed); raises FormulaError on a cycle, an unknown control or a bone source `pose` lacks.
#[pyfunction]
#[pyo3(signature = (pose, formulas, own=None))]
fn own_pose<'py>(
    py: Python<'py>,
    pose: &Bound<'py, PyAny>,
    formulas: &Bound<'py, PyAny>,
    own: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (poses, changed) = ok(py, S::own_pose(&values_of(pose)?, &to_value(formulas)?, own_of(own)?.as_ref()))?;
    let list = PyList::new(py, poses.iter().map(|p| to_py(py, p, None)).collect::<PyResult<Vec<_>>>()?)?;
    PyTuple::new(py, [list.into_any(), changed.into_pyobject(py)?.into_any()])
}

/// `[record_of(r, keys) for r in o]`
pub(crate) fn records_of(o: &Bound<'_, PyAny>, keys: &[&str]) -> PyResult<Vec<Value>> {
    items(o)?.iter().map(|r| record_of(r, keys)).collect()
}

fn numbers_py<'py>(py: Python<'py>, values: &[(Value, Num)]) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (id, v) in values {
        d.set_item(to_py(py, id, None)?, py_num(py, *v))?;
    }
    Ok(d)
}

/// Control id -> value of every control of the figure `chain[0]` in the package's pose (bone sources read from its
/// rotation channels; a fitted figure's also from the figures it is fitted to, the rest of `chain`, nearest first).
/// With `roots` (ids): those and what they read, also controls of the figures it is fitted to.
#[pyfunction]
#[pyo3(signature = (chain, roots=None))]
fn control_values<'py>(
    py: Python<'py>,
    chain: &Bound<'py, PyAny>,
    roots: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let roots = roots.map(values_of).transpose()?;
    let chain = records_of(chain, &["controls", "pose"])?;
    numbers_py(py, &ok(py, S::control_values(&chain, roots.as_deref()))?)
}

/// Control id -> value at the rest pose with the shape sliders at `shape` (id -> value) and every other slider at 0, for
/// the figure `chain[0]` (`chain`: see `control_values`); raises FormulaError when the bones they read do not settle.
#[pyfunction]
fn rest_values<'py>(py: Python<'py>, chain: &Bound<'py, PyAny>, shape: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let chain = records_of(chain, &["controls", "offset_channels", "driven_channels"])?;
    numbers_py(py, &ok(py, S::rest_values(&chain, &to_value(shape)?))?)
}

/// Control records by id (spec/FORMAT.md "Slider updates"): a kept slider stays one; else a slider of `new` comes in;
/// else a formula of `new` replaces a kept formula (keeping its own value: what the figure was imported with) or a kept
/// constant; else the kept one stays. `pose` (a pose update): only formulas replace kept formulas, with their own
/// values (a driven channel's holds the user's part of the new pose), when every control they read is kept.
#[pyfunction]
#[pyo3(signature = (kept, new, pose=false))]
fn merge_controls<'py>(
    py: Python<'py>,
    kept: &Bound<'py, PyAny>,
    new: &Bound<'py, PyAny>,
    pose: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let out = ok(py, S::merge_controls(&values_of(kept)?, &values_of(new)?, pose))?;
    to_py(py, &Value::List(out), None)
}

/// The formulas kept on a mesh (importer.kept_formulas) with those of the slider update `rec` merged in, as a record
/// add_correctives reads (with rec's id, name, label and conform_target). The kept scale channels and bone ends stay
/// (a slider update has none, rule 26).
#[pyfunction]
fn merge_formulas<'py>(py: Python<'py>, kept: &Bound<'py, PyAny>, rec: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let keys = ["controls", "driven_channels", "offset_channels", "driven_pivots", "id", "name", "label", "conform_target"];
    let Value::Dict(mut new) = record_of(rec, &keys)? else {
        return Err(PyTypeError::new_err("a slider update's record is a dict"));
    };
    // without their deltas
    new.insert("morphs", Value::List(records_of(&rec.get_item("morphs")?, &["name", "kind", "control", "base"])?));
    to_py(py, &ok(py, S::merge_formulas(&to_value(kept)?, &Value::Dict(new)))?, None)
}

/// Why merged formulas cannot be driven on the rig named `rig` (a control or bone they read is missing), or None.
/// `bones`: its bones' names; `sliders`: ids of the sliders it has; `members`: (label, merged formulas), the figure's
/// first.
#[pyfunction]
fn formula_problem(
    py: Python<'_>,
    rig: &str,
    bones: HashSet<String>,
    sliders: HashSet<String>,
    members: Vec<(String, Bound<'_, PyAny>)>,
) -> PyResult<Option<String>> {
    let members = members.iter().map(|(label, m)| Ok((label.clone(), to_value(m)?))).collect::<PyResult<Vec<_>>>()?;
    ok(py, S::formula_problem(rig, &bones, &sliders, &members))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "sliders")?;
    m.add(
        "__doc__",
        "Sliders (spec/FORMAT.md \"Sliders\"): the names importers give their properties, and what they add to bone \
         channels.",
    )?;
    m.add_function(wrap_pyfunction!(property_name, &m)?)?;
    m.add_function(wrap_pyfunction!(hidden_name, &m)?)?;
    m.add_function(wrap_pyfunction!(helper_name, &m)?)?;
    m.add_function(wrap_pyfunction!(modifier_name, &m)?)?;
    m.add_function(wrap_pyfunction!(group_key, &m)?)?;
    m.add_function(wrap_pyfunction!(channel_offsets, &m)?)?;
    m.add_function(wrap_pyfunction!(scale_helpers, &m)?)?;
    m.add_function(wrap_pyfunction!(helper_scale, &m)?)?;
    m.add_function(wrap_pyfunction!(scale_values, &m)?)?;
    m.add_function(wrap_pyfunction!(own_scale, &m)?)?;
    m.add_function(wrap_pyfunction!(own_pose, &m)?)?;
    m.add_function(wrap_pyfunction!(control_values, &m)?)?;
    m.add_function(wrap_pyfunction!(rest_values, &m)?)?;
    m.add_function(wrap_pyfunction!(merge_controls, &m)?)?;
    m.add_function(wrap_pyfunction!(merge_formulas, &m)?)?;
    m.add_function(wrap_pyfunction!(formula_problem, &m)?)?;
    Ok(m)
}
