// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.pose` (plan item 29.3): Daz's bone channels to rest-to-world matrices and back. Bone and BonePose
//! records are read as [`Value`]s; matrices by indexing (lists, tuples, mathutils.Matrix); matrices come back as lists
//! of lists, name maps as dicts. `object_matrix` left at `IDENTITY` (that tuple itself, as the Python code tested with
//! `is`) multiplies nothing.

use crate::rotation::indexed3;
use crate::value::{to_py, to_value};
use crate::{float, items, matrix_list, ok, py_num, rows, Raised};
use dbb_format::num::Num;
use dbb_format::pose::{self as P, Bone, BonePose, ByName, Channels, M4};
use dbb_format::value::Value;
use pyo3::prelude::*;
use pyo3::sync::PyOnceLock;
use pyo3::types::{PyDict, PyFloat, PyList, PyString, PyTuple};
use std::collections::HashMap;

static IDENTITY: PyOnceLock<Py<PyTuple>> = PyOnceLock::new();

fn identity(py: Python<'_>) -> PyResult<&Py<PyTuple>> {
    IDENTITY.get_or_try_init(py, || {
        let rows = P::IDENTITY
            .iter()
            .map(|r| PyTuple::new(py, r.iter().map(|x| x.f())))
            .collect::<PyResult<Vec<_>>>()?;
        Ok(PyTuple::new(py, rows)?.unbind())
    })
}

/// `object_matrix`: None for IDENTITY itself (the Python code skipped it with `is`) or when left out
fn object_of(o: Option<&Bound<'_, PyAny>>) -> PyResult<Option<M4>> {
    match o {
        None => Ok(None),
        Some(o) if o.as_ptr() == identity(o.py())?.as_ptr() => Ok(None),
        Some(o) => Ok(Some(rows::<4, 4>(o)?)),
    }
}

fn bone(py: Python<'_>, o: &Bound<'_, PyAny>) -> PyResult<Bone> {
    ok(py, Bone::from_value(&to_value(o)?))
}

fn bone_pose(py: Python<'_>, o: &Bound<'_, PyAny>) -> PyResult<BonePose> {
    ok(py, BonePose::from_value(&to_value(o)?))
}

fn skeleton(py: Python<'_>, o: &Bound<'_, PyAny>) -> PyResult<Vec<Bone>> {
    items(o)?.iter().map(|b| bone(py, b)).collect()
}

fn poses(py: Python<'_>, o: &Bound<'_, PyAny>) -> PyResult<Vec<BonePose>> {
    items(o)?.iter().map(|p| bone_pose(py, p)).collect()
}

/// `{name: read(m.get(name))}` for the skeleton's bones that `m` (`m or {}`) has a value that is not None for
fn by_bone<T>(
    skeleton: &[Bone],
    m: Option<&Bound<'_, PyAny>>,
    read: impl Fn(&Bound<'_, PyAny>) -> PyResult<T>,
) -> PyResult<HashMap<String, T>> {
    let mut out = HashMap::new();
    let Some(m) = m else { return Ok(out) };
    if !m.is_truthy()? {
        return Ok(out);
    }
    // a bone without a name: the function raises KeyError where it reads it
    for name in skeleton.iter().filter_map(|b| b.name.as_ref().ok()) {
        let v = m.call_method1("get", (name.as_str(),))?;
        if !v.is_none() {
            out.insert(name.clone(), read(&v)?);
        }
    }
    Ok(out)
}

fn matrices<'py>(py: Python<'py>, m: &ByName<M4>) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    for (name, x) in &m.items {
        out.set_item(name, matrix_list(py, x)?)?;
    }
    Ok(out)
}

fn channels<'py>(py: Python<'py>, c: &Channels) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    out.set_item("rotation", PyList::new(py, &c.rotation)?)?;
    out.set_item("translation", PyList::new(py, c.translation)?)?;
    out.set_item("scale", PyList::new(py, c.scale)?)?;
    out.set_item("general_scale", 1.0)?;
    Ok(out)
}

#[pyfunction]
fn mat_mul<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &P::mat_mul(&rows::<4, 4>(a)?, &rows::<4, 4>(b)?))
}

#[pyfunction]
fn translation<'py>(py: Python<'py>, t: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    // t's items as they are, as the Python code put them in
    let one = || PyFloat::new(py, 1.0).into_any();
    let zero = || PyFloat::new(py, 0.0).into_any();
    let rows = [
        vec![one(), zero(), zero(), t.get_item(0)?],
        vec![zero(), one(), zero(), t.get_item(1)?],
        vec![zero(), zero(), one(), t.get_item(2)?],
        vec![zero(), zero(), zero(), one()],
    ];
    PyList::new(py, rows.into_iter().map(|r| PyList::new(py, r)).collect::<PyResult<Vec<_>>>()?)
}

/// General 4x4 inverse (Gauss-Jordan with partial pivoting).
#[pyfunction]
fn mat_inverse<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let mut a = [[Num::Float(0.0); 4]; 4];
    let rows_in = items(m)?;
    for (i, row) in a.iter_mut().enumerate() {
        let r = rows_in.get(i).ok_or_else(|| pyo3::exceptions::PyIndexError::new_err("list index out of range"))?;
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = Num::Float(float(&r.get_item(j)?)?);
        }
    }
    matrix_list(py, &P::nums4(&ok(py, P::mat_inverse(&a))?))
}

/// Inverse of a rotation + translation matrix.
#[pyfunction]
fn rigid_inverse<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &P::rigid_inverse(&rows::<4, 4>(m)?))
}

/// T(center + translation) * L * S * T(-center) for one bone (its transform relative to its parent's); `center`
/// replaces `Bone.center` (a centre that sliders moved, format/SPEC.md "Sliders").
#[pyfunction]
#[pyo3(signature = (bone, bone_pose, center=None))]
fn local_matrix<'py>(
    py: Python<'py>,
    bone: &Bound<'py, PyAny>,
    bone_pose: &Bound<'py, PyAny>,
    center: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyList>> {
    let c = center.filter(|c| !c.is_none()).map(indexed3).transpose()?;
    let m = ok(py, P::local_matrix(&self::bone(py, bone)?, &self::bone_pose(py, bone_pose)?, c))?;
    matrix_list(py, &m)
}

/// The bone's rest-to-world matrix for its local matrix and its parent's.
#[pyfunction]
#[pyo3(signature = (bone, parent, local, center=None))]
fn compose<'py>(
    py: Python<'py>,
    bone: &Bound<'py, PyAny>,
    parent: &Bound<'py, PyAny>,
    local: &Bound<'py, PyAny>,
    center: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyList>> {
    let c = center.filter(|c| !c.is_none()).map(indexed3).transpose()?;
    let m = ok(py, P::compose(&self::bone(py, bone)?, &rows::<4, 4>(parent)?, &rows::<4, 4>(local)?, c))?;
    matrix_list(py, &m)
}

/// Bone name -> posed rest-to-world matrix computed from the channels. `skeleton` lists parents first; `centers`
/// (bone name -> centre) replaces `Bone.center` where sliders moved it (`current_centers`).
#[pyfunction]
#[pyo3(
    signature = (skeleton, pose, object_matrix=None, centers=None),
    text_signature = "(skeleton, pose, object_matrix=((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)), centers=None)"
)]
fn world_matrices<'py>(
    py: Python<'py>,
    skeleton: &Bound<'py, PyAny>,
    pose: &Bound<'py, PyAny>,
    object_matrix: Option<&Bound<'py, PyAny>>,
    centers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let sk = self::skeleton(py, skeleton)?;
    let ps = poses(py, pose)?;
    let obj = object_of(object_matrix)?;
    let cs = by_bone(&sk, centers, indexed3)?;
    matrices(py, &ok(py, P::world_matrices(&sk, &ps, obj.as_ref(), &|n| cs.get(n).copied()))?)
}

/// Inverse of `compose`: the local transform (`local_matrix` with `Bone.center`) that puts the bone at `world`.
#[pyfunction]
fn local_from_world<'py>(
    py: Python<'py>,
    bone: &Bound<'py, PyAny>,
    parent: &Bound<'py, PyAny>,
    world: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyList>> {
    let m = ok(py, P::local_from_world(&self::bone(py, bone)?, &rows::<4, 4>(parent)?, &rows::<4, 4>(world)?))?;
    matrix_list(py, &m)
}

/// Bone name -> joint centre (`point` "end": bone end) as `values` (control id -> value) put it, for the bones of
/// `driven_pivots` (format/SPEC.md "Sliders"); other bones keep `Bone.center` (`Bone.end`). Ends move no vertex.
#[pyfunction]
#[pyo3(signature = (skeleton, driven_pivots, values, point="center"))]
fn current_centers<'py>(
    py: Python<'py>,
    skeleton: &Bound<'py, PyAny>,
    driven_pivots: &Bound<'py, PyAny>,
    values: &Bound<'py, PyAny>,
    point: &str,
) -> PyResult<Bound<'py, PyDict>> {
    let sk = self::skeleton(py, skeleton)?;
    let pivots = items(driven_pivots)?.iter().map(to_value).collect::<PyResult<Vec<Value>>>()?;
    let raised = Raised::default();
    let read = |control: &Value| -> dbb_format::Result<f64> {
        let found = to_py(py, control, None).and_then(|k| values.get_item(k)).and_then(|v| float(&v));
        found.map_err(|e| raised.keep(e))
    };
    let out = P::current_centers(&sk, &pivots, &read, point).map_err(|e| raised.err(py, e))?;
    let d = PyDict::new(py);
    for (name, c) in &out.items {
        d.set_item(name, PyList::new(py, c)?)?;
    }
    Ok(d)
}

/// Inverse of `local_matrix`: the channels of one bone (BonePose fields without `bone` and `world_matrix`).
///
/// The translation is where the joint centre moved; the scale is per axis of the bone orientation with
/// `general_scale` 1. Raises ValueError for mirrored (negative) or sheared transforms that channels cannot hold.
/// A rotation has two channel triples: without `near` the one with the middle angle within [-90, 90], with `near`
/// (rotation channels) the one Blender's drivers read for a bone whose Euler channels are `near`
/// (`rotation.channels_near`).
#[pyfunction]
#[pyo3(signature = (bone, local, near=None))]
fn channels_from_local<'py>(
    py: Python<'py>,
    bone: &Bound<'py, PyAny>,
    local: &Bound<'py, PyAny>,
    near: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let near = near.filter(|n| !n.is_none()).map(indexed3).transpose()?;
    channels(py, &ok(py, P::channels_from_local(&self::bone(py, bone)?, &rows::<4, 4>(local)?, near))?)
}

/// Bone name -> channels (see `channels_from_local`) that reproduce rest-to-world matrices; bones missing from
/// `world_by_bone` keep their rest transform. `skeleton` lists parents first. `near`: bone name -> rotation channels
/// to pick each rotation's solution by (see `channels_from_local`).
#[pyfunction]
#[pyo3(
    signature = (skeleton, world_by_bone, object_matrix=None, near=None),
    text_signature = "(skeleton, world_by_bone, object_matrix=((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)), near=None)"
)]
fn channels_from_world<'py>(
    py: Python<'py>,
    skeleton: &Bound<'py, PyAny>,
    world_by_bone: &Bound<'py, PyAny>,
    object_matrix: Option<&Bound<'py, PyAny>>,
    near: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let sk = self::skeleton(py, skeleton)?;
    let obj = object_of(object_matrix)?;
    let mut world: HashMap<String, M4> = HashMap::new();
    for name in sk.iter().filter_map(|b| b.name.as_ref().ok()) {
        let w = world_by_bone.call_method1("get", (name.as_str(),))?;
        if !w.is_none() {
            world.insert(name.clone(), rows::<4, 4>(&w)?);
        }
    }
    let near = by_bone(&sk, near, indexed3)?;
    let out = ok(py, P::channels_from_world(&sk, &|n| world.get(n).copied(), obj.as_ref(), &|n| near.get(n).copied()))?;
    let d = PyDict::new(py);
    for (name, c) in &out.items {
        d.set_item(name, channels(py, c)?)?;
    }
    Ok(d)
}

/// Bone name -> largest distance (cm) between the channel model and `BonePose.world_matrix`, at the bone's center
/// and end. Small values mean the channels alone reproduce Daz's pose. `centers`: see `world_matrices`.
#[pyfunction]
#[pyo3(
    signature = (skeleton, pose, object_matrix=None, centers=None),
    text_signature = "(skeleton, pose, object_matrix=((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)), centers=None)"
)]
fn deviation<'py>(
    py: Python<'py>,
    skeleton: &Bound<'py, PyAny>,
    pose: &Bound<'py, PyAny>,
    object_matrix: Option<&Bound<'py, PyAny>>,
    centers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let sk = self::skeleton(py, skeleton)?;
    let ps = poses(py, pose)?;
    let obj = object_of(object_matrix)?;
    let cs = by_bone(&sk, centers, indexed3)?;
    let out = ok(py, P::deviation(&sk, &ps, obj.as_ref(), &|n| cs.get(n).copied()))?;
    let d = PyDict::new(py);
    for (name, x) in &out.items {
        d.set_item(PyString::new(py, name), py_num(py, *x))?;
    }
    Ok(d)
}

/// The rotation of a 4x4 matrix's linear part (polar decomposition M = R P, P symmetric), or None when that part
/// is a rotation already (no scale to take out). Kept for nimation (still Python until plan item 29.3's second
/// commit), as the Python module had it.
#[pyfunction]
fn _scale_free<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyList>>> {
    let a = rows::<3, 3>(m)?;
    let zero = Num::Float(0.0);
    let full: M4 = std::array::from_fn(|i| std::array::from_fn(|j| if i < 3 && j < 3 { a[i][j] } else { zero }));
    match ok(py, P::scale_free(&full))? {
        Some(r) => Ok(Some(PyList::new(py, r.iter().map(|row| PyList::new(py, row)).collect::<PyResult<Vec<_>>>()?)?)),
        None => Ok(None),
    }
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "pose")?;
    m.add(
        "__doc__",
        "Pose math shared by both plugins: Daz bone channels <-> rest-to-world matrices (format/SPEC.md \"Figure\").",
    )?;
    m.add("IDENTITY", identity(py)?.bind(py))?;
    m.add_function(wrap_pyfunction!(mat_mul, &m)?)?;
    m.add_function(wrap_pyfunction!(translation, &m)?)?;
    m.add_function(wrap_pyfunction!(mat_inverse, &m)?)?;
    m.add_function(wrap_pyfunction!(rigid_inverse, &m)?)?;
    m.add_function(wrap_pyfunction!(local_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(compose, &m)?)?;
    m.add_function(wrap_pyfunction!(world_matrices, &m)?)?;
    m.add_function(wrap_pyfunction!(local_from_world, &m)?)?;
    m.add_function(wrap_pyfunction!(current_centers, &m)?)?;
    m.add_function(wrap_pyfunction!(channels_from_local, &m)?)?;
    m.add_function(wrap_pyfunction!(channels_from_world, &m)?)?;
    m.add_function(wrap_pyfunction!(deviation, &m)?)?;
    m.add_function(wrap_pyfunction!(_scale_free, &m)?)?;
    Ok(m)
}
