// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.axes`: Daz (cm, Y up) and Blender (m, Z up) axes.

use crate::{at, matrix_list, num, nums, num_tuple, rows};
use dbb_format::axes as A;
use dbb_format::num::Num;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyTuple};

/// Direction or offset without unit change (e.g. a normal).
#[pyfunction]
fn vector_to_blender<'py>(py: Python<'py>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &A::vector_to_blender(nums(v)?))
}

#[pyfunction]
fn vector_to_daz<'py>(py: Python<'py>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &A::vector_to_daz(nums(v)?))
}

/// Position or offset in cm to metres.
#[pyfunction]
fn point_to_blender<'py>(py: Python<'py>, p: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &A::point_to_blender(nums(p)?))
}

#[pyfunction]
fn point_to_daz<'py>(py: Python<'py>, p: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &A::point_to_daz(nums(p)?))
}

/// 4x4 row-major transform (column vectors) from Daz space to Blender space.
#[pyfunction]
fn matrix_to_blender<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &A::matrix_to_blender(&rows::<3, 4>(m)?))
}

#[pyfunction]
fn matrix_to_daz<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &A::matrix_to_daz(&rows::<3, 4>(m)?))
}

/// Apply a 4x4 row-major matrix to a point.
#[pyfunction]
fn transform_point<'py>(py: Python<'py>, m: &Bound<'py, PyAny>, p: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let m = rows::<3, 4>(m)?;
    let mut q = [Num::Int(0); 3];
    for (k, slot) in q.iter_mut().enumerate() {
        *slot = num(&at(p, k)?)?;
    }
    num_tuple(py, &A::transform_point(&m, q))
}

/// Unit quaternion [w, x, y, z] to a 4x4 rotation matrix (row-major, column vectors).
#[pyfunction]
fn quat_to_matrix<'py>(py: Python<'py>, q: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &A::quat_to_matrix(nums(q)?))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "axes")?;
    m.add("__doc__", "Daz (cm, Y up) and Blender (m, Z up) axes.")?;
    m.add("DAZ_TO_BLENDER_SCALE", A::DAZ_TO_BLENDER_SCALE)?;
    m.add_function(wrap_pyfunction!(vector_to_blender, &m)?)?;
    m.add_function(wrap_pyfunction!(vector_to_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(point_to_blender, &m)?)?;
    m.add_function(wrap_pyfunction!(point_to_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(matrix_to_blender, &m)?)?;
    m.add_function(wrap_pyfunction!(matrix_to_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(transform_point, &m)?)?;
    m.add_function(wrap_pyfunction!(quat_to_matrix, &m)?)?;
    Ok(m)
}
