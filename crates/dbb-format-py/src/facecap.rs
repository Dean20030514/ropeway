// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.facecap` (plan item 29.3): face capture recordings read as ARKit name curves (spec/FORMAT.md "ARKit
//! names"). Matrices are 3x3 row lists; `swap_sides` and `calibrate` copy the capture dict as `dict(cap, ...)` did.

use crate::{at, float, items, matrix_list, num, num_list, ok, py_num, rows};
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

/// `v[0], v[1], v[2]` of numbers
fn vec3(v: &Bound<'_, PyAny>) -> PyResult<[Num; 3]> {
    Ok([num(&at(v, 0)?)?, num(&at(v, 1)?)?, num(&at(v, 2)?)?])
}

fn floats<'py>(py: Python<'py>, xs: &[f64]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|&x| PyFloat::new(py, x)))
}

/// The ARKit name a column stands for (case-insensitive, `_L`/`_R` for Left/Right), or None.
#[pyfunction]
fn arkit_name(column: &str) -> Option<&'static str> {
    F::arkit_name(column)
}

/// The ARKit name of the other side (eyeBlinkLeft -> eyeBlinkRight); names without a side stay.
#[pyfunction]
fn mirrored(name: &str) -> String {
    F::mirrored(name)
}

#[pyfunction]
fn matmul<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    m3_py(py, &F::matmul(&m3(a)?, &m3(b)?))
}

#[pyfunction]
fn transpose<'py>(py: Python<'py>, a: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    // any items, as the old list comprehension took them
    let rows = (0..3)
        .map(|j| (0..3).map(|i| at(&at(a, j)?, i)).collect::<PyResult<Vec<_>>>())
        .collect::<PyResult<Vec<_>>>()?;
    PyList::new(py, (0..3).map(|i| PyList::new(py, (0..3).map(|j| rows[j][i].clone()))).collect::<PyResult<Vec<_>>>()?)
}

#[pyfunction]
fn apply<'py>(py: Python<'py>, m: &Bound<'py, PyAny>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    num_list(py, &F::apply(&m3(m)?, &vec3(v)?))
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

/// (unit axis, angle in radians) of a rotation matrix; angle in [0, pi].
#[pyfunction]
fn axis_angle<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (axis, angle) = ok(py, F::axis_angle(&m3(m)?))?;
    PyTuple::new(py, [floats(py, &axis)?.into_any(), PyFloat::new(py, angle).into_any()])
}

/// Rotation matrix about a unit axis (right hand).
#[pyfunction]
fn rotation<'py>(py: Python<'py>, axis: &Bound<'py, PyAny>, angle: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let [x, y, z] = crate::unpack::<3>(axis)?;
    let angle = real(angle)?.f();
    m3_py(py, &ok(py, F::rotation([real(&x)?.f(), real(&y)?.f(), real(&z)?.f()], angle))?)
}

/// Rotations about m's own axis by each fraction of its angle: applied one after the other (in any order: they share
/// the axis) they give m exactly when the fractions add up to 1.
#[pyfunction]
fn split_rotation<'py>(py: Python<'py>, m: &Bound<'py, PyAny>, fractions: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let m = m3(m)?;
    let fs = items(fractions)?.iter().map(num).collect::<PyResult<Vec<_>>>()?;
    matrices(py, &ok(py, F::split_rotation(&m, &fs))?)
}

/// Angle (radians) of the rotation from a to b.
#[pyfunction]
fn angle_between(py: Python<'_>, a: &Bound<'_, PyAny>, b: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, F::angle_between(&m3(a)?, &m3(b)?))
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

#[pyfunction]
fn read_llf<'py>(py: Python<'py>, text: &str) -> PyResult<Bound<'py, PyDict>> {
    capture_py(py, &ok(py, F::read_llf(text))?)
}

#[pyfunction]
fn read_facecap<'py>(py: Python<'py>, text: &str) -> PyResult<Bound<'py, PyDict>> {
    capture_py(py, &ok(py, F::read_facecap(text))?)
}

#[pyfunction]
fn timecode_parts<'py>(py: Python<'py>, tc: &str) -> PyResult<Bound<'py, PyTuple>> {
    let (h, m, s, f) = ok(py, F::timecode_parts(tc))?;
    PyTuple::new(py, [h.into_pyobject(py)?.into_any(), m.into_pyobject(py)?.into_any(), s.into_pyobject(py)?.into_any(), PyFloat::new(py, f).into_any()])
}

/// The smallest common rate above every frame field (FF < rate).
#[pyfunction]
fn timecode_rate<'py>(py: Python<'py>, frame_fields: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let fs = items(frame_fields)?.iter().map(float).collect::<PyResult<Vec<_>>>()?;
    Ok(py_num(py, ok(py, F::timecode_rate(&fs))?))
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
    m.add("LLF_FIXED", PyTuple::new(py, F::LLF_FIXED)?)?;
    m.add("LLF_HEAD", PyTuple::new(py, F::LLF_HEAD)?)?;
    m.add("LLF_EYES", PyTuple::new(py, F::LLF_EYES)?)?;
    m.add("FACECAP_FIXED", F::FACECAP_FIXED)?;
    m.add("RATES", PyTuple::new(py, F::RATES)?)?;
    m.add("HEAD_SPLIT", PyTuple::new(py, F::HEAD_SPLIT.iter().map(|&(b, f)| (b, f)))?)?;
    m.add_function(wrap_pyfunction!(arkit_name, &m)?)?;
    m.add_function(wrap_pyfunction!(mirrored, &m)?)?;
    m.add_function(wrap_pyfunction!(matmul, &m)?)?;
    m.add_function(wrap_pyfunction!(transpose, &m)?)?;
    m.add_function(wrap_pyfunction!(apply, &m)?)?;
    m.add_function(wrap_pyfunction!(llf_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(facecap_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(axis_angle, &m)?)?;
    m.add_function(wrap_pyfunction!(rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(split_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(angle_between, &m)?)?;
    m.add_function(wrap_pyfunction!(read_capture, &m)?)?;
    m.add_function(wrap_pyfunction!(read_llf, &m)?)?;
    m.add_function(wrap_pyfunction!(read_facecap, &m)?)?;
    m.add_function(wrap_pyfunction!(timecode_parts, &m)?)?;
    m.add_function(wrap_pyfunction!(timecode_rate, &m)?)?;
    m.add_function(wrap_pyfunction!(swap_sides, &m)?)?;
    m.add_function(wrap_pyfunction!(calibrate, &m)?)?;
    m.add_function(wrap_pyfunction!(frames, &m)?)?;
    Ok(m)
}
