// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.animation` (plan item 29.3): what importers key for an animated package, and AnimatedChannel records
//! from per-frame values (spec/FORMAT.md "Animation"). Dicts keyed by tuples come and go as Python dicts with tuple
//! keys; `figure_keys` converts only the record fields it reads.

use crate::value::{to_py, to_value};
use crate::{items, ok, Raised};
use dbb_format::animation as A;
use dbb_format::value::{Dict, Value};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFloat, PyList, PySet, PyTuple};

/// A tuple key's items
fn tuple_of(o: &Bound<'_, PyAny>) -> PyResult<Vec<Value>> {
    items(o)?.iter().map(to_value).collect()
}

fn tuple_py<'py>(py: Python<'py>, xs: &[Value]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, xs.iter().map(|x| to_py(py, x, None)).collect::<PyResult<Vec<_>>>()?)
}

fn floats<'py>(py: Python<'py>, xs: &[f64]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|&x| PyFloat::new(py, x)))
}

fn rows<'py>(py: Python<'py>, xs: &[Vec<f64>]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|r| floats(py, r)).collect::<PyResult<Vec<_>>>()?)
}

fn values_py<'py>(py: Python<'py>, xs: &[Value]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|x| to_py(py, x, None)).collect::<PyResult<Vec<_>>>()?)
}

/// A dict keyed by tuples (property keys) as an [`A::Ordered`]
fn keyed(py: Python<'_>, o: &Bound<'_, PyAny>) -> PyResult<A::Ordered<Vec<Value>, Value>> {
    let mut out = A::Ordered::default();
    for kv in o.call_method0("items")?.try_iter()? {
        let [k, v] = crate::unpack::<2>(&kv?)?;
        let key = tuple_of(&k)?;
        out.insert(ok(py, A::tuple_key(&key))?, key, to_value(&v)?);
    }
    Ok(out)
}

/// A record with only the fields a function reads (a missing one stays missing); anything but a dict whole
fn record_of(o: &Bound<'_, PyAny>, keys: &[&str]) -> PyResult<Value> {
    let Ok(d) = o.cast::<PyDict>() else { return to_value(o) };
    let mut out = Dict::new();
    for k in keys {
        if let Some(v) = d.get_item(k)? {
            out.insert(*k, to_value(&v)?);
        }
    }
    Ok(Value::Dict(out))
}

/// The timeline's frame numbers.
#[pyfunction]
fn frames<'py>(py: Python<'py>, timeline: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, ok(py, A::frames(&to_value(timeline)?))?)
}

/// Object.world_matrix at each of `count` frames.
#[pyfunction]
fn world_series<'py>(py: Python<'py>, obj: &Bound<'py, PyAny>, count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let rec = record_of(obj, &["animation", "world_matrix"])?;
    values_py(py, &ok(py, A::world_series(&rec, &to_value(count)?))?)
}

/// property_key -> value for BonePose records (every channel of every bone).
#[pyfunction]
fn pose_properties<'py>(py: Python<'py>, bone_poses: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let ps = items(bone_poses)?.iter().map(to_value).collect::<PyResult<Vec<_>>>()?;
    let out = PyDict::new(py);
    for (k, v) in ok(py, A::pose_properties(&ps))?.items {
        out.set_item(tuple_py(py, &k)?, v)?;
    }
    Ok(out)
}

/// AnimatedChannel records for the properties (property_key -> value) whose value at some frame differs from
/// `static` (the value the rest of the package has); `per_frame`: one such dict per frame. A property the same at every
/// frame gets one value.
#[pyfunction]
#[pyo3(signature = (static_, per_frame), text_signature = "(static, per_frame)")]
fn to_channels<'py>(py: Python<'py>, static_: &Bound<'py, PyAny>, per_frame: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let st = keyed(py, static_)?;
    let frames = items(per_frame)?.iter().map(|f| keyed(py, f)).collect::<PyResult<Vec<_>>>()?;
    values_py(py, &ok(py, A::to_channels(&st, &frames))?)
}

/// The bones of a figure and the figures fitted to it (their own bones the figure lacks), parents first.
#[pyfunction]
fn family_skeleton<'py>(py: Python<'py>, family: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let recs = items(family)?.iter().map(|r| record_of(r, &["skeleton"])).collect::<PyResult<Vec<_>>>()?;
    values_py(py, &ok(py, A::family_skeleton(&recs))?)
}

/// The record fields `figure_keys` reads
const FAMILY_FIELDS: &[&str] = &[
    "label", "id", "skeleton", "pose", "animation", "offset_channels", "driven_pivots", "controls", "driven_channels",
];

/// What an importer keys for a figure family: `family` the root figure and the figures fitted to it (root first),
/// `chains` record id -> the record and the figures it is fitted to, nearest first; `count` frames. Returns a dict:
///
/// - "bones": (bone, kind) -> [x, y, z] per frame, Daz axes: the user's channel values (sliders' parts taken out);
///   "scale" is scale * general_scale, over the parent's scale for a bone that does not inherit it (Blender's bones
///   inherit it). Kinds with no animated channel, no changing slider part and no changing parent scale are left out.
/// - "driven": {(bone, kind, axis)} channels Daz drives (spec/FORMAT.md "Controls"): importers drive them, not key them.
/// - "sliders": control id -> own values; "morphs": (record id, morph name) -> values.
/// - "poses": per frame, bone name -> BonePose-like dict as Daz shows it; "centers": per frame, moved joint centres.
/// - "warnings": what is approximated.
#[pyfunction]
#[pyo3(signature = (family, chains, count, label=None))]
fn figure_keys<'py>(
    py: Python<'py>,
    family: &Bound<'py, PyAny>,
    chains: &Bound<'py, PyAny>,
    count: &Bound<'py, PyAny>,
    label: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let fam = items(family)?.iter().map(|r| record_of(r, FAMILY_FIELDS)).collect::<PyResult<Vec<_>>>()?;
    let label = label.map(to_value).transpose()?;
    let raised = Raised::default();
    let chain = |id: &Value| -> dbb_format::Result<Value> {
        let got = || -> PyResult<Value> {
            let recs = chains.get_item(to_py(py, id, None)?)?;
            Ok(Value::List(items(&recs)?.iter().map(|r| record_of(r, &["skeleton", "pose"])).collect::<PyResult<_>>()?))
        };
        got().map_err(|e| raised.keep(e))
    };
    let keys = A::figure_keys(&fam, &chain, &to_value(count)?, label.as_ref()).map_err(|e| raised.err(py, e))?;
    let bones = PyDict::new(py);
    for ((bone, kind), v) in &keys.bones.items {
        bones.set_item(tuple_py(py, &[bone.clone(), kind.clone()])?, rows(py, v)?)?;
    }
    let driven = PySet::empty(py)?;
    for ((b, c, a), ()) in &keys.driven.items {
        driven.add(tuple_py(py, &[b.clone(), c.clone(), a.clone()])?)?;
    }
    let sliders = PyDict::new(py);
    for (cid, v) in &keys.sliders.items {
        sliders.set_item(to_py(py, cid, None)?, floats(py, v)?)?;
    }
    let morphs = PyDict::new(py);
    for ((rid, name), v) in &keys.morphs.items {
        morphs.set_item(tuple_py(py, &[rid.clone(), name.clone()])?, floats(py, v)?)?;
    }
    let poses = PyList::empty(py);
    for frame in &keys.poses {
        let d = PyDict::new(py);
        for (name, p) in &frame.items {
            d.set_item(to_py(py, name, None)?, to_py(py, p, None)?)?;
        }
        poses.append(d)?;
    }
    let centers = PyList::empty(py);
    for frame in &keys.centers {
        let d = PyDict::new(py);
        for (name, c) in &frame.items {
            d.set_item(name, floats(py, c)?)?;
        }
        centers.append(d)?;
    }
    let out = PyDict::new(py);
    out.set_item("bones", bones)?;
    out.set_item("driven", driven)?;
    out.set_item("sliders", sliders)?;
    out.set_item("morphs", morphs)?;
    out.set_item("poses", poses)?;
    out.set_item("centers", centers)?;
    out.set_item("warnings", PyList::new(py, &keys.warnings)?)?;
    Ok(out)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "animation")?;
    m.add("__doc__", "Animation of a daz_to_blender package (spec/FORMAT.md \"Animation\", plan item 10.1), one value per frame.")?;
    m.add_function(wrap_pyfunction!(frames, &m)?)?;
    m.add_function(wrap_pyfunction!(world_series, &m)?)?;
    m.add_function(wrap_pyfunction!(pose_properties, &m)?)?;
    m.add_function(wrap_pyfunction!(to_channels, &m)?)?;
    m.add_function(wrap_pyfunction!(family_skeleton, &m)?)?;
    m.add_function(wrap_pyfunction!(figure_keys, &m)?)?;
    Ok(m)
}
