// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.png`: 16-bit greyscale PNG files (the displacement and opacity maps "Blender to Daz" writes).

use crate::{fspath, ok, typed_array, typed_values};
use dbb_format::png as P;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyTuple};

/// PNG bytes of a width x height image; values: width * height samples, rows top to bottom.
#[pyfunction]
fn encode_gray16<'py>(py: Python<'py>, width: i64, height: i64, values: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    Ok(PyBytes::new(py, &ok(py, P::encode_gray16(width, height, &typed_values::<u16>(values, "H")?))?))
}

#[pyfunction]
fn write_gray16<'py>(
    py: Python<'py>,
    path: &Bound<'py, PyAny>,
    width: i64,
    height: i64,
    values: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let p = fspath(path)?;
    ok(py, P::check_values(width, height, values.len()?))?;
    ok(py, P::write_gray16(&p, width, height, &typed_values::<u16>(values, "H")?))?;
    Ok(path.clone())
}

/// (width, height, values) of a file write_gray16() wrote.
#[pyfunction]
fn read_gray16<'py>(py: Python<'py>, path: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let p = fspath(path)?;
    let name = path.str()?.to_string();
    let (w, h, values) = ok(py, P::read_gray16(&p, &name))?;
    PyTuple::new(py, [w.into_pyobject(py)?.into_any(), h.into_pyobject(py)?.into_any(), typed_array(py, "H", &values)?])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "png")?;
    m.add("__doc__", "16-bit greyscale PNG files (the displacement and opacity maps \"Blender to Daz\" writes; plan item 8.3).")?;
    m.add_function(wrap_pyfunction!(encode_gray16, &m)?)?;
    m.add_function(wrap_pyfunction!(write_gray16, &m)?)?;
    m.add_function(wrap_pyfunction!(read_gray16, &m)?)?;
    Ok(m)
}
