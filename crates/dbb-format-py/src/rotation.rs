// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.rotation`: Daz rotation channels, quaternions and Euler angles.

use crate::{at, float, float_tuple, num, nums, num_tuple, ok};
use dbb_format::num::Num;
use dbb_format::rotation as R;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyTuple};

/// A rotation order of ORDERS, else ValueError as the Python code raised it
fn order(o: &Bound<'_, PyAny>) -> PyResult<R::Order> {
    if let Ok(s) = o.extract::<String>() {
        if let Some(order) = R::Order::parse(&s) {
            return Ok(order);
        }
    }
    Err(PyValueError::new_err(format!("unknown rotation order {}", o.repr()?)))
}

/// `r[i][j]` for i, j < 3, as floats
fn matrix3(r: &Bound<'_, PyAny>) -> PyResult<[[f64; 3]; 3]> {
    let mut m = [[0.0; 3]; 3];
    for (i, row) in m.iter_mut().enumerate() {
        let ri = at(r, i)?;
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = float(&at(&ri, j)?)?;
        }
    }
    Ok(m)
}

/// `old[i]` for i < 3
pub(crate) fn indexed3(o: &Bound<'_, PyAny>) -> PyResult<[Num; 3]> {
    Ok([num(&at(o, 0)?)?, num(&at(o, 1)?)?, num(&at(o, 2)?)?])
}

/// Rotate a vector by a Hamilton quaternion (q v q*).
#[pyfunction]
fn rotate_vector<'py>(py: Python<'py>, q: &Bound<'py, PyAny>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::rotate_vector(nums(q)?, nums(v)?))
}

/// Both channel triples of a rotation matrix: `channels_from_matrix`'s and the other one.
#[pyfunction]
fn euler_solutions<'py>(py: Python<'py>, r: &Bound<'py, PyAny>, rotation_order: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    let (a, b) = R::euler_solutions(&matrix3(r)?, o);
    PyTuple::new(py, [float_tuple(py, &a)?, float_tuple(py, &b)?])
}

/// The channels of `r` that Blender's drivers read for a bone whose own Euler channels are `near`.
#[pyfunction]
fn channels_near<'py>(
    py: Python<'py>,
    r: &Bound<'py, PyAny>,
    rotation_order: &Bound<'py, PyAny>,
    near: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    let m = matrix3(r)?;
    num_tuple(py, &ok(py, R::channels_near(&m, o, indexed3(near)?))?)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "rotation")?;
    m.add("__doc__", "Daz rotation channels, quaternions and Euler angles.")?;
    let axes = PyDict::new(py);
    for (name, v) in R::AXES {
        axes.set_item(name, float_tuple(py, &v)?)?;
    }
    m.add_function(wrap_pyfunction!(rotate_vector, &m)?)?;
    m.add_function(wrap_pyfunction!(euler_solutions, &m)?)?;
    m.add_function(wrap_pyfunction!(channels_near, &m)?)?;
    Ok(m)
}
