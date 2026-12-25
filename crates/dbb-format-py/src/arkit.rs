// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.arkit` (plan item 29.3): ARKit face-capture names on top of a figure's face sliders (spec/FORMAT.md
//! "ARKit names"). `TABLES` is a plain dict, the start of a figure's Daz name -> {ARKit name: ((Daz modifier, weight),
//! ...)}: `layer` without a table reads it when called, so a caller that changes it (the synthetic Blender tests do) gets
//! its own table.

use crate::value::{to_py, to_value};
use crate::{items, ok, Raised};
use dbb_format::arkit as A;
use dbb_format::value::Value;
use pyo3::exceptions::PyAttributeError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyString, PyTuple};

fn values_of(o: &Bound<'_, PyAny>) -> PyResult<Vec<Value>> {
    items(o)?.iter().map(to_value).collect()
}

/// The ARKit layer of a figure whose slider Control records are `controls`: {"names": ARKit names that reach a
/// slider, in NAMES order; "targets": [{"id": slider id, "min", "max", "clamped", "terms": [[ARKit name, weight]]}]
/// in the order of `controls`; "missing": ARKit names with a slider that is not among `controls`; "none": those the
/// figure has nothing for; "approximate": whether its sliders only come close to the names' shapes}. `table` defaults
/// to the figure's one in TABLES. A modifier name that two sliders share goes to the first.
#[pyfunction(pass_module)]
#[pyo3(signature = (controls, figure_name, table=None))]
fn layer<'py>(
    module: &Bound<'py, PyModule>,
    controls: &Bound<'py, PyAny>,
    figure_name: &Bound<'py, PyAny>,
    table: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let py = module.py();
    let controls = values_of(controls)?;
    // a figure name that is not a str equals no owner (sliders.modifier_name)
    let figure = match figure_name.cast::<PyString>() {
        Ok(s) => s.to_str()?.to_string(),
        Err(_) => String::new(),
    };
    let table = match table {
        Some(t) if !t.is_none() => t.clone(),
        _ => module.getattr("TABLES")?.get_item(A::table_of(&figure).figure)?,
    };
    let raised = Raised::default();
    let lookup = |name: &str| -> dbb_format::Result<Vec<(String, f64)>> {
        let got = || table.call_method1("get", (name, PyTuple::empty(py)))?.extract::<Vec<(String, f64)>>();
        got().map_err(|e| raised.keep(e))
    };
    let lay = A::layer(&controls, &figure, &lookup).map_err(|e| raised.err(py, e))?;
    to_py(py, &A::Layer::to_value(&lay), None)
}

/// `values.get(name, 0.0)`, a Python error kept in `raised`
fn getter<'a, 'py>(
    py: Python<'py>,
    values: &'a Bound<'py, PyAny>,
    raised: &'a Raised,
) -> impl Fn(&Value) -> dbb_format::Result<Value> + 'a {
    move |name: &Value| {
        let got = to_py(py, name, None).and_then(|k| values.call_method1("get", (k, 0.0))).and_then(|v| to_value(&v));
        got.map_err(|e| raised.keep(e))
    }
}

/// A target slider's own value with the ARKit names added: user + sum(weight * value), clamped to the slider's
/// range when it is clamped, as Daz clamps an own value it is given (`values`: ARKit name -> value, missing = 0).
#[pyfunction]
fn own_value<'py>(
    py: Python<'py>,
    user: &Bound<'py, PyAny>,
    target: &Bound<'py, PyAny>,
    values: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let raised = Raised::default();
    let v = A::own_value(&to_value(user)?, &to_value(target)?, &getter(py, values, &raised));
    to_py(py, &v.map_err(|e| raised.err(py, e))?, None)
}

/// Slider id -> own value for every slider (`user`: slider id -> the user's value); targets get `own_value`.
#[pyfunction]
fn own_values<'py>(
    py: Python<'py>,
    user: &Bound<'py, PyAny>,
    targets: &Bound<'py, PyAny>,
    values: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    // dict(user) first, then user.get(...) for each target
    let base = py.import("builtins")?.getattr("dict")?.call1((user,))?;
    let targets = values_of(targets)?;
    if !targets.is_empty() && !user.hasattr("get")? {
        return Err(PyAttributeError::new_err(format!("'{}' object has no attribute 'get'", crate::type_name(user))));
    }
    let raised = Raised::default();
    let out = A::own_values(&to_value(&base)?, &targets, &getter(py, values, &raised));
    to_py(py, &out.map_err(|e| raised.err(py, e))?, None)
}

/// `layer`'s names and targets in a form Blender ID properties hold (no lists of strings): names and terms as
/// lists of dicts. `from_properties` undoes it.
#[pyfunction]
fn to_properties<'py>(py: Python<'py>, lay: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    to_py(py, &ok(py, A::to_properties(&to_value(lay)?))?, None)
}

/// The names and targets of `to_properties`' result (as plain Python: an ID property's `to_dict()`).
#[pyfunction]
fn from_properties<'py>(py: Python<'py>, props: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    to_py(py, &ok(py, A::from_properties(&to_value(props)?))?, None)
}

/// The hidden property importers give a target slider's own value with the ARKit names added.
#[pyfunction]
fn own_property(slider_id: &str) -> String {
    A::own_property(slider_id)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "arkit")?;
    m.add(
        "__doc__",
        "ARKit face-capture names on top of a figure's face sliders (spec/FORMAT.md \"ARKit names\", plan item 9.3).",
    )?;
    m.add("NAMES", PyTuple::new(py, A::NAMES)?)?;
    let tables = PyDict::new(py);
    for table in &A::TABLES {
        let names = PyDict::new(py);
        for name in A::NAMES {
            let controls = table.controls(name);
            if !controls.is_empty() {
                names.set_item(name, PyTuple::new(py, controls)?)?;
            }
        }
        tables.set_item(table.figure, names)?;
    }
    m.add("TABLES", tables)?;
    m.add_function(wrap_pyfunction!(layer, &m)?)?;
    m.add_function(wrap_pyfunction!(own_value, &m)?)?;
    m.add_function(wrap_pyfunction!(own_values, &m)?)?;
    m.add_function(wrap_pyfunction!(to_properties, &m)?)?;
    m.add_function(wrap_pyfunction!(from_properties, &m)?)?;
    m.add_function(wrap_pyfunction!(own_property, &m)?)?;
    Ok(m)
}
