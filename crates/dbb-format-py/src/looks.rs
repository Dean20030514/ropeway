// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.looks`: whether a Blender material is still what an import built (blender/ropeway/looks.py).

use crate::ok;
use crate::value::to_value;
use dbb_format::Error;
use dbb_format::looks as L;
use pyo3::prelude::*;

/// Whether the state `now` is what was built, `was` (states: `state()` of blender/ropeway/looks.py). `fresh(type, input)`
/// gives the value of an input of a new node.
#[pyfunction]
fn same(py: Python<'_>, was: &Bound<'_, PyAny>, now: &Bound<'_, PyAny>, fresh: &Bound<'_, PyAny>) -> PyResult<bool> {
    let mut failed = None; // what `fresh` raised, to raise that and no other
    let mut ask = |kind: &str, input: &str| {
        fresh.call1((kind, input)).and_then(|v| to_value(&v)).map_err(|e| {
            failed = Some(e);
            Error::Value("fresh failed".into())
        })
    };
    let same = L::same(&to_value(was)?, &to_value(now)?, &mut ask);
    match failed {
        Some(e) => Err(e),
        None => ok(py, same),
    }
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "looks")?;
    m.add("__doc__", "Whether a Blender material is still what an import built (plan item 100).")?;
    m.add_function(wrap_pyfunction!(same, &m)?)?;
    Ok(m)
}
