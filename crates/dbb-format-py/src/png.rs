// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.png`: 16-bit greyscale PNG files (the displacement maps "Blender to Daz" writes).

use crate::{bytes_of, fspath, ok, typed_array, typed_values};
use dbb_format::png as P;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyTuple};

/// The file's bytes from the samples as big-endian bytes (numpy: values.astype(">u2").tobytes()).
#[pyfunction]
fn encode_gray16_raw<'py>(py: Python<'py>, width: i64, height: i64, raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    ok(py, P::check_raw(width, height, raw.len()?))?;
    let raw = bytes_of(raw)?;
    Ok(PyBytes::new(py, &ok(py, P::encode_gray16_raw(width, height, &raw))?))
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
    m.add("__doc__", "16-bit greyscale PNG files (the displacement maps \"Blender to Daz\" writes; plan item 8.3).")?;
    m.add_function(wrap_pyfunction!(encode_gray16_raw, &m)?)?;
    m.add_function(wrap_pyfunction!(write_gray16, &m)?)?;
    m.add_function(wrap_pyfunction!(read_gray16, &m)?)?;
    Ok(m)
}
