// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.drivers`: what an importer into Blender drives by a figure's controls (spec/FORMAT.md "Controls",
//! "Sliders").

use crate::sliders::{helpers_py, records_of, values_of};
use crate::value::to_py;
use crate::ok;
use dbb_format::drivers::{self as D, Driver, Place, Reads, Set};
use dbb_format::value::Value;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};
use std::collections::HashSet;

fn driver_py<'py>(py: Python<'py>, (expression, variables): &Driver) -> PyResult<Bound<'py, PyTuple>> {
    let names = PyDict::new(py);
    for (name, reads) in variables {
        let key = match reads {
            Reads::Bone(bone, index) => ("bone", bone, *index).into_pyobject(py)?.into_any(),
            Reads::Slider(id) => ("slider", to_py(py, id, None)?).into_pyobject(py)?.into_any(),
            Reads::Control(id) => ("control", to_py(py, id, None)?).into_pyobject(py)?.into_any(),
        };
        names.set_item(name, key)?;
    }
    (expression, names).into_pyobject(py)
}

/// What the controls of the figure `chain[0]` drive (`chain`: with the figures it is fitted to, nearest first), or None
/// when they drive nothing; raises FormulaError when its formulas cannot be worked out. `bones`: the armature's Daz bones
/// as `sliders.scale_helpers` takes them; `posed`: the names of all its bones, helpers included; `keys`: those of the
/// mesh's shape keys; `driven_only` (a pose update): only the driven bone channels.
///
/// A dict: "problems" (what is not driven and why); "figure_scale" (the figure's scale as sent, which its "figure"
/// helpers' drivers divide by, or None); "hidden" [(control id, driver)] (controls with a hidden property of their own,
/// each after those it reads); "jobs" [(name, path, index, label, count, to)]: the "value" of the shape key `name`
/// (index None) or a component of a property of the bone `name`, set to a constant (a float) or by a driver; `label` for
/// messages, `count` what it counts as or None. A driver is (expression, variable name -> key), a key ("bone", bone,
/// Euler index), ("slider", control id) or ("control", control id), the last a hidden property.
#[pyfunction]
fn plan<'py>(
    py: Python<'py>,
    chain: &Bound<'py, PyAny>,
    bones: &Bound<'py, PyAny>,
    posed: HashSet<String>,
    keys: HashSet<String>,
    driven_only: bool,
) -> PyResult<Option<Bound<'py, PyDict>>> {
    const FIELDS: [&str; 7] =
        ["skeleton", "controls", "driven_channels", "offset_channels", "driven_pivots", "scale_channels", "pose"];
    let mut records = records_of(chain, &FIELDS)?;
    if let Some(Value::Dict(first)) = records.first_mut() {
        // without their deltas
        let morphs = records_of(&chain.get_item(0)?.get_item("morphs")?, &["name", "kind", "control", "base"])?;
        first.insert("morphs", Value::List(morphs));
    }
    let bones = values_of(bones)?;
    let have = D::Have { bones: &bones, posed: &posed, keys: &keys };
    let Some(plan) = ok(py, D::plan(&records, &have, driven_only))? else { return Ok(None) };
    let hidden = PyList::empty(py);
    for (id, driver) in &plan.hidden {
        hidden.append((to_py(py, id, None)?, driver_py(py, driver)?))?;
    }
    let jobs = PyList::empty(py);
    for job in &plan.jobs {
        let (name, path, index) = match &job.place {
            Place::Key(name) => (name, "value", None),
            Place::Bone(name, path, index) => (name, *path, Some(*index)),
        };
        let to = match &job.set {
            Set::To(v) => v.into_pyobject(py)?.into_any(),
            Set::By(driver) => driver_py(py, driver)?.into_any(),
        };
        jobs.append((name, path, index, &job.label, job.count, to))?;
    }
    let d = PyDict::new(py);
    d.set_item("problems", &plan.problems)?;
    d.set_item("figure_scale", plan.figure_scale)?;
    d.set_item("hidden", hidden)?;
    d.set_item("jobs", jobs)?;
    Ok(Some(d))
}

/// `sliders.scale_helpers` of the bones the figure `chain[0]` owns, from the scale channels of `chain`: its skeleton's
/// bones, for a fitted figure those the figures it is fitted to lack (theirs follow them). A fitted figure's own bone
/// under a bone its figure scales divides by that scale (Genesis 9 Mouth's tongue, plan item Ferry 21.1).
#[pyfunction]
fn owned_scale_helpers<'py>(py: Python<'py>, chain: &Bound<'py, PyAny>, bones: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let chain = records_of(chain, &["skeleton", "scale_channels"])?;
    helpers_py(py, &ok(py, D::owned_scale_helpers(&chain, &values_of(bones)?))?)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "drivers")?;
    m.add("__doc__", "What an importer into Blender drives by a figure's controls (spec/FORMAT.md \"Controls\", \"Sliders\").")?;
    m.add_function(wrap_pyfunction!(plan, &m)?)?;
    m.add_function(wrap_pyfunction!(owned_scale_helpers, &m)?)?;
    Ok(m)
}
