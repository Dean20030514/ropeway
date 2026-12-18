// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.arrays`: the array file of an Object (format/SPEC.md "Array files").

use crate::value::{to_py, to_value};
use crate::{bytes_of, ok};
use dbb_format::arrays as A;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyList, PyTuple};

#[pyfunction]
fn file_name(object_id: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(A::file_name(&object_id.str()?.to_cow()?))
}

/// (record, bytes): a copy of the Object `obj` with its FIELDS as Blocks, and its array file. `obj` must be valid
/// (write_package validates first): indices fit uint32, numbers are finite.
#[pyfunction]
fn encode<'py>(py: Python<'py>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (rec, data) = ok(py, A::encode(to_value(obj)?))?;
    PyTuple::new(py, [to_py(py, &rec, None)?, PyBytes::new(py, &data).into_any()])
}

/// Put the arrays of `data` (the array file) in place of the Blocks of `rec` (an Object read from its JSON file), in
/// place. A Block that cannot be read is left as it is, with the problem in `errors`.
#[pyfunction]
#[pyo3(signature = (rec, data, path, errors, strict = false))]
fn decode<'py>(
    py: Python<'py>,
    rec: &Bound<'py, PyDict>,
    data: &Bound<'py, PyAny>,
    path: &str,
    errors: &Bound<'py, PyList>,
    strict: bool,
) -> PyResult<Bound<'py, PyDict>> {
    let mut value = to_value(rec.as_any())?;
    let mut found = Vec::new();
    A::decode(&mut value, &bytes_of(data)?, path, &mut found, strict);
    for e in found {
        errors.append(e)?;
    }
    // the record keeps its identity (the old code changed it in place)
    let back = to_py(py, &value, None)?;
    rec.clear();
    rec.update(back.cast::<PyDict>()?.as_mapping())?;
    Ok(rec.clone())
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "arrays")?;
    m.add("__doc__", "The array file of an Object: its large arrays in binary (format/SPEC.md \"Array files\").")?;
    m.add("SUFFIX", A::SUFFIX)?;
    m.add("ALIGN", A::ALIGN)?;
    m.add("FIELDS", PyTuple::new(py, A::FIELDS)?)?;
    m.add_function(wrap_pyfunction!(file_name, &m)?)?;
    m.add_function(wrap_pyfunction!(encode, &m)?)?;
    m.add_function(wrap_pyfunction!(decode, &m)?)?;
    Ok(m)
}
