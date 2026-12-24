// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.rotation`: Daz rotation channels, quaternions and Euler angles.

use crate::{at, float, float_tuple, items, num, nums, num_tuple, ok, py_num};
use dbb_format::num::Num;
use dbb_format::rotation as R;
use pyo3::exceptions::{PyKeyError, PyValueError};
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

/// The channel values `dict(zip("XYZ", channels))` holds: at most three
fn channel_values(c: &Bound<'_, PyAny>) -> PyResult<Vec<Num>> {
    let mut out = Vec::with_capacity(3);
    for x in c.try_iter()? {
        out.push(num(&x?)?);
        if out.len() == 3 {
            break;
        }
    }
    Ok(out)
}

#[pyfunction]
fn quat_mul<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::quat_mul(nums(a)?, nums(b)?))
}

#[pyfunction]
fn quat_conj<'py>(py: Python<'py>, q: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::quat_conj(nums(q)?))
}

/// DzQuat [w, x, y, z] as Daz reports it -> Hamilton quaternion of the same rotation.
#[pyfunction]
fn quat_from_daz<'py>(py: Python<'py>, q: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::quat_from_daz(nums(q)?))
}

#[pyfunction]
fn quat_to_daz<'py>(py: Python<'py>, q: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::quat_to_daz(nums(q)?))
}

#[pyfunction]
fn axis_angle_quat<'py>(py: Python<'py>, axis: &Bound<'py, PyAny>, degrees: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let d = num(degrees)?;
    let index = match axis.extract::<String>().as_deref() {
        Ok("X") => 0,
        Ok("Y") => 1,
        Ok("Z") => 2,
        _ => return Err(PyKeyError::new_err(axis.clone().unbind())),
    };
    num_tuple(py, &ok(py, R::axis_angle_quat(index, d))?)
}

/// Rotate a vector by a Hamilton quaternion (q v q*).
#[pyfunction]
fn rotate_vector<'py>(py: Python<'py>, q: &Bound<'py, PyAny>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    num_tuple(py, &R::rotate_vector(nums(q)?, nums(v)?))
}

/// R from rotation channels (x, y, z degrees): the first axis of `rotation_order` is applied first.
#[pyfunction]
fn channel_rotation<'py>(py: Python<'py>, channels: &Bound<'py, PyAny>, rotation_order: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    num_tuple(py, &ok(py, R::channel_rotation(&channel_values(channels)?, o))?)
}

/// Local rotation (Hamilton) of a bone from its channels; `orientation` is Hamilton (Bone.orientation).
#[pyfunction]
fn local_rotation<'py>(
    py: Python<'py>,
    channels: &Bound<'py, PyAny>,
    rotation_order: &Bound<'py, PyAny>,
    orientation: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    let r = ok(py, R::channel_rotation(&channel_values(channels)?, o))?;
    let q = nums(orientation)?;
    num_tuple(py, &R::quat_mul(R::quat_mul(q, r), R::quat_conj(q)))
}

/// Inverse of `channel_rotation`: rotation channels (x, y, z degrees) of a 3x3 rotation matrix (rows of a
/// column-vector matrix; a 4x4 works too, its last row and column are ignored).
#[pyfunction]
fn channels_from_matrix<'py>(py: Python<'py>, r: &Bound<'py, PyAny>, rotation_order: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    float_tuple(py, &R::channels_from_matrix(&matrix3(r)?, o))
}

/// Both channel triples of a rotation matrix: `channels_from_matrix`'s and the other one.
#[pyfunction]
fn euler_solutions<'py>(py: Python<'py>, r: &Bound<'py, PyAny>, rotation_order: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let o = order(rotation_order)?;
    let (a, b) = R::euler_solutions(&matrix3(r)?, o);
    PyTuple::new(py, [float_tuple(py, &a)?, float_tuple(py, &b)?])
}

/// Blender's `compatible_eul` in degrees: `eul` shifted by whole turns toward `old`.
#[pyfunction]
fn compatible_euler<'py>(py: Python<'py>, eul: &Bound<'py, PyAny>, old: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let all = items(eul)?;
    let head = all.iter().take(3).map(num).collect::<PyResult<Vec<_>>>()?;
    let old = if head.len() < 3 { [Num::Int(0); 3] } else { indexed3(old)? };
    let done = ok(py, R::compatible_euler(&head, old))?;
    let mut out: Vec<Bound<'py, PyAny>> = done.iter().map(|&n| py_num(py, n)).collect();
    out.extend(all.into_iter().skip(3));
    PyTuple::new(py, out)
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
    m.add("AXES", axes)?;
    m.add("ORDERS", PyTuple::new(py, R::ORDERS)?)?;
    m.add_function(wrap_pyfunction!(quat_mul, &m)?)?;
    m.add_function(wrap_pyfunction!(quat_conj, &m)?)?;
    m.add_function(wrap_pyfunction!(quat_from_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(quat_to_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(axis_angle_quat, &m)?)?;
    m.add_function(wrap_pyfunction!(rotate_vector, &m)?)?;
    m.add_function(wrap_pyfunction!(channel_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(local_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(channels_from_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(euler_solutions, &m)?)?;
    m.add_function(wrap_pyfunction!(compatible_euler, &m)?)?;
    m.add_function(wrap_pyfunction!(channels_near, &m)?)?;
    Ok(m)
}
