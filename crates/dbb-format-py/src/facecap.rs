// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.facecap` (plan item 29.3): face capture recordings read as ARKit name curves (spec/FORMAT.md "ARKit
//! names"). Matrices are 3x3 row lists; `swap_sides` and `calibrate` copy the capture dict as `dict(cap, ...)` did.

use crate::{items, matrix_list, num, num_list, ok, py_num, rows};
use dbb_format::facecap as F;
use dbb_format::num::Num;
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFloat, PyList, PyTuple};

fn m3(o: &Bound<'_, PyAny>) -> PyResult<F::M> {
    rows::<3, 3>(o)
}

fn m3_py<'py>(py: Python<'py>, m: &F::M) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, m)
}

fn matrices<'py>(py: Python<'py>, ms: &[F::M]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, ms.iter().map(|m| m3_py(py, m)).collect::<PyResult<Vec<_>>>()?)
}

fn floats<'py>(py: Python<'py>, xs: &[f64]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|&x| PyFloat::new(py, x)))
}

/// An angle as `math.cos(a)` takes it ("must be real number, not str")
fn real(a: &Bound<'_, PyAny>) -> PyResult<Num> {
    Ok(Num::Float(a.extract::<f64>()?))
}

/// `-a` of an angle
fn negated(a: &Bound<'_, PyAny>) -> PyResult<Num> {
    num(a).map_err(|_| PyTypeError::new_err(format!("bad operand type for unary -: '{}'", crate::type_name(a))))
}

/// Daz-axes rotation of Live Link Face's head angles (radians).
#[pyfunction]
fn llf_rotation<'py>(py: Python<'py>, yaw: &Bound<'py, PyAny>, pitch: &Bound<'py, PyAny>, roll: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let (yaw, pitch) = (negated(yaw)?, negated(pitch)?);
    m3_py(py, &ok(py, F::llf_rotation(yaw, pitch, real(roll)?))?)
}

/// Daz-axes rotation of Face Cap's head Euler angles (degrees).
#[pyfunction]
fn facecap_rotation<'py>(py: Python<'py>, x: &Bound<'py, PyAny>, y: &Bound<'py, PyAny>, z: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    m3_py(py, &ok(py, F::facecap_rotation(real(x)?, real(y)?, real(z)?))?)
}

/// Rotations about m's own axis by each fraction of its angle: applied one after the other (in any order: they share
/// the axis) they give m exactly when the fractions add up to 1.
#[pyfunction]
fn split_rotation<'py>(py: Python<'py>, m: &Bound<'py, PyAny>, fractions: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let m = m3(m)?;
    let fs = items(fractions)?.iter().map(num).collect::<PyResult<Vec<_>>>()?;
    matrices(py, &ok(py, F::split_rotation(&m, &fs))?)
}

/// The neck and head bones that turn with a recorded head, lowest first, of a figure with bones of these names; None
/// when it has neither Genesis 9's nor those of Genesis 8.1, 8 and 3.
#[pyfunction]
fn head_bones(names: Vec<String>) -> Option<(&'static str, &'static str, &'static str)> {
    F::head_bones(&|b| names.iter().any(|n| n == b)).map(|[a, b, c]| (a, b, c))
}

/// The share of a turn each bone takes: `shares`, but what a bone's limits do not let it turn goes to the others.
/// `turns`: the whole turn as a rotation vector in each bone's own axes; `limits`: per bone and axis (lowest, highest)
/// in the same unit, or None.
#[pyfunction]
fn head_shares(turns: Vec<[f64; 3]>, limits: Vec<[Option<(f64, f64)>; 3]>, shares: Vec<f64>) -> Vec<f64> {
    F::head_shares(&turns, &limits, &shares)
}

fn capture_py<'py>(py: Python<'py>, cap: &F::Capture) -> PyResult<Bound<'py, PyDict>> {
    let names = PyDict::new(py);
    for (n, v) in &cap.names {
        names.set_item(n, floats(py, v)?)?;
    }
    let out = PyDict::new(py);
    out.set_item("format", cap.format)?;
    out.set_item("times", floats(py, &cap.times)?)?;
    out.set_item("names", names)?;
    out.set_item("head", matrices(py, &cap.head)?)?;
    out.set_item("eyes", cap.eyes)?;
    out.set_item("unknown", PyList::new(py, &cap.unknown)?)?;
    out.set_item("rate", cap.rate.map(|r| py_num(py, r)))?;
    Ok(out)
}

/// {"format": "llf" or "facecap", "times": [seconds from the first row], "names": {ARKit name: [values]},
/// "head": [Daz-axes rotation per row] (empty without head columns), "eyes": eye rotation columns present,
/// "unknown": [other columns], "rate": the timecode rate read (Live Link Face)}.
#[pyfunction]
fn read_capture<'py>(py: Python<'py>, text: &str) -> PyResult<Bound<'py, PyDict>> {
    capture_py(py, &ok(py, F::read_capture(text))?)
}

/// `dict(cap, **changes)`
fn copied<'py>(py: Python<'py>, cap: &Bound<'py, PyAny>, changes: &[(&str, Bound<'py, PyAny>)]) -> PyResult<Bound<'py, PyAny>> {
    let kw = PyDict::new(py);
    for (k, v) in changes {
        kw.set_item(k, v)?;
    }
    py.import("builtins")?.getattr("dict")?.call((cap,), Some(&kw))
}

/// The recording mirrored left to right: Left names drive Right ones, the head turns and tips the other way.
#[pyfunction]
fn swap_sides<'py>(py: Python<'py>, cap: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let names = PyDict::new(py);
    for kv in cap.get_item("names")?.call_method0("items")?.try_iter()? {
        let [n, v] = crate::unpack::<2>(&kv?)?;
        let n = n.extract::<&str>().map_err(|_| {
            PyTypeError::new_err(format!("expected string or bytes-like object, got '{}'", crate::type_name(&n)))
        })?;
        names.set_item(F::mirrored(n), v)?;
    }
    let head = items(&cap.get_item("head")?)?.iter().map(m3).collect::<PyResult<Vec<_>>>()?;
    copied(py, cap, &[("names", names.into_any()), ("head", matrices(py, &F::swap_head(&head))?.into_any())])
}

/// The recording measured from row `row` (0-based), the actor's neutral face: each name rescaled so that its neutral
/// value is 0 and 1 stays 1 (clamped to 0..1); the head rotation taken from the neutral one.
#[pyfunction]
fn calibrate<'py>(py: Python<'py>, cap: &Bound<'py, PyAny>, row: i64) -> PyResult<Bound<'py, PyAny>> {
    let count = cap.get_item("times")?.len()?;
    if row < 0 || row as usize >= count {
        return Err(PyValueError::new_err(format!("neutral row {} is not in the file ({count} rows)", row + 1)));
    }
    let row = row as usize;
    let names = PyDict::new(py);
    for kv in cap.get_item("names")?.call_method0("items")?.try_iter()? {
        let [n, vals] = crate::unpack::<2>(&kv?)?;
        let vs = items(&vals)?.iter().map(num).collect::<PyResult<Vec<_>>>()?;
        names.set_item(n, floats(py, &ok(py, F::calibrated(&vs, row))?)?)?;
    }
    let head = cap.get_item("head")?;
    let head = if head.is_truthy()? {
        let ms = items(&head)?.iter().map(m3).collect::<PyResult<Vec<_>>>()?;
        matrices(py, &ok(py, F::calibrated_head(&ms, row))?)?
    } else {
        PyList::empty(py)
    };
    copied(py, cap, &[("names", names.into_any()), ("head", head.into_any())])
}

/// Scene frames of the rows: the first at `start`, `fps` frames a second.
#[pyfunction]
fn frames<'py>(py: Python<'py>, times: &Bound<'py, PyAny>, fps: &Bound<'py, PyAny>, start: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let ts = items(times)?.iter().map(num).collect::<PyResult<Vec<_>>>()?;
    num_list(py, &F::frames(&ts, num(fps)?, num(start)?))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "facecap")?;
    m.add("__doc__", "Face capture recordings read as ARKit name curves (plan item 9.3b; spec/FORMAT.md \"ARKit names\").")?;
    m.add("HEAD_SHARES", PyTuple::new(py, F::HEAD_SHARES)?)?;
    m.add_function(wrap_pyfunction!(head_bones, &m)?)?;
    m.add_function(wrap_pyfunction!(head_shares, &m)?)?;
    m.add_function(wrap_pyfunction!(llf_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(facecap_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(split_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(read_capture, &m)?)?;
    m.add_function(wrap_pyfunction!(swap_sides, &m)?)?;
    m.add_function(wrap_pyfunction!(calibrate, &m)?)?;
    m.add_function(wrap_pyfunction!(frames, &m)?)?;
    Ok(m)
}
