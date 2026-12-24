// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.png`: 16-bit greyscale PNG files (the displacement maps "Blender to Daz" writes).

use crate::{PNGError, bytes_of, ok, typed_array, typed_values};
use dbb_format::png as P;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyTuple};

fn encoded(width: i64, height: i64, values: &Bound<'_, PyAny>) -> PyResult<Vec<u8>> {
    let py = values.py();
    ok(py, P::check_values(width, height, values.len()?))?;
    let v = typed_values::<u16>(values, "H")?;
    ok(py, P::encode_gray16(width, height, &v))
}

/// PNG bytes of a width x height image; values: width * height integers 0..65535, rows top to bottom.
#[pyfunction]
fn encode_gray16<'py>(py: Python<'py>, width: i64, height: i64, values: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    Ok(PyBytes::new(py, &encoded(width, height, values)?))
}

/// encode_gray16() from the samples as big-endian bytes (numpy: values.astype(">u2").tobytes()).
#[pyfunction]
fn encode_gray16_raw<'py>(py: Python<'py>, width: i64, height: i64, raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    ok(py, P::check_raw(width, height, raw.len()?))?;
    let raw = bytes_of(raw)?;
    Ok(PyBytes::new(py, &ok(py, P::encode_gray16_raw(width, height, &raw))?))
}

fn fspath(path: &Bound<'_, PyAny>) -> PyResult<String> {
    path.py().import("os")?.call_method1("fspath", (path,))?.extract()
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
    let data = encoded(width, height, values)?;
    std::fs::write(&p, data).map_err(|e| crate::err(py, dbb_format::io_error(e, &p)))?;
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
    m.add("SIGNATURE", PyBytes::new(py, P::SIGNATURE))?;
    m.add("PNGError", py.get_type::<PNGError>())?;
    m.add_function(wrap_pyfunction!(encode_gray16, &m)?)?;
    m.add_function(wrap_pyfunction!(encode_gray16_raw, &m)?)?;
    m.add_function(wrap_pyfunction!(write_gray16, &m)?)?;
    m.add_function(wrap_pyfunction!(read_gray16, &m)?)?;
    Ok(m)
}
