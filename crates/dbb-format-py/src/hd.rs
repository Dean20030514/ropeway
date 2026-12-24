// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.hd`: the HD shape file of an Object (spec/FORMAT.md "HD shapes").

use crate::{HDError, bytes_of, num, ok, py_num, typed_array, typed_values};
use dbb_format::hd as H;
use pyo3::prelude::*;

#[pyfunction]
fn file_name(object_id: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(H::file_name(&object_id.str()?.to_cow()?))
}

#[pyfunction]
fn file_size<'py>(py: Python<'py>, vertex_count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, H::file_size(num(vertex_count)?)))
}

/// Points of `mesh` (a Mesh record) after `level` Catmull-Clark steps; raises subd.SubdError unless all quads.
#[pyfunction]
fn vertex_count<'py>(py: Python<'py>, mesh: &Bound<'py, PyAny>, level: i64) -> PyResult<Bound<'py, PyAny>> {
    let faces = crate::subd::quads(&mesh.get_item("faces")?)?;
    let nv = num(&mesh.get_item("vertex_count")?)?;
    Ok(py_num(py, ok(py, H::vertex_count(nv, &faces, level))?))
}

/// Bytes of the file from flat coordinates (x, y, z, x, ...).
#[pyfunction]
fn pack<'py>(py: Python<'py>, points: &Bound<'py, PyAny>) -> PyResult<Bound<'py, pyo3::types::PyBytes>> {
    let p = typed_values::<f32>(points, "f")?;
    Ok(pyo3::types::PyBytes::new(py, &ok(py, H::pack(&p))?))
}

/// Flat 'f' array of the points from the file's bytes.
#[pyfunction]
fn unpack<'py>(py: Python<'py>, data: &Bound<'py, PyAny>, count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let points = ok(py, H::unpack(&bytes_of(data)?, num(count)?))?;
    typed_array(py, "f", &points)
}

/// `os.path.join(folder, *record_file.split("/"))`
pub(crate) fn file_path(folder: &Bound<'_, PyAny>, file: &Bound<'_, PyAny>) -> PyResult<String> {
    let folder: String = folder.py().import("os")?.call_method1("fspath", (folder,))?.extract()?;
    let file: String = file.extract()?;
    Ok(dbb_format::join_path(&folder, &file.split('/').collect::<Vec<_>>()))
}

#[pyfunction]
fn write<'py>(py: Python<'py>, folder: &Bound<'py, PyAny>, record: &Bound<'py, PyAny>, points: &Bound<'py, PyAny>) -> PyResult<String> {
    let path = file_path(folder, &record.get_item("file")?)?;
    let p = typed_values::<f32>(points, "f")?;
    ok(py, H::write(&path, &p))?;
    Ok(path)
}

/// Flat 'f' array of the points in Blender space (metres, Z up) and in Blender's order (perm from
/// subd.blender_order(): Daz index -> Blender index).
#[pyfunction]
fn to_blender<'py>(py: Python<'py>, points: &Bound<'py, PyAny>, perm: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let p = typed_values::<f32>(points, "f")?;
    let perm = typed_values::<i64>(perm, "q")?;
    typed_array(py, "f", &ok(py, H::to_blender(&p, &perm))?)
}

/// Flat 'f' array of an Object's HD points, checked against its record.
#[pyfunction]
fn read<'py>(py: Python<'py>, folder: &Bound<'py, PyAny>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let rec = obj.get_item("hd")?;
    let file = rec.get_item("file")?;
    let path = file_path(folder, &file)?;
    let points = ok(py, H::read(&path, &file.extract::<String>()?, num(&rec.get_item("vertex_count")?)?))?;
    typed_array(py, "f", &points)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "hd")?;
    m.add("__doc__", "The HD shape file of an Object (spec/FORMAT.md \"HD shapes\"; plan item 8.3).")?;
    m.add("HD_DIR", H::HD_DIR)?;
    m.add("HDError", py.get_type::<HDError>())?;
    m.add_function(wrap_pyfunction!(file_name, &m)?)?;
    m.add_function(wrap_pyfunction!(file_size, &m)?)?;
    m.add_function(wrap_pyfunction!(vertex_count, &m)?)?;
    m.add_function(wrap_pyfunction!(pack, &m)?)?;
    m.add_function(wrap_pyfunction!(unpack, &m)?)?;
    m.add_function(wrap_pyfunction!(write, &m)?)?;
    m.add_function(wrap_pyfunction!(to_blender, &m)?)?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    Ok(m)
}
