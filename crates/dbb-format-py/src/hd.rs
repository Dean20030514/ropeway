// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.hd`: the HD shape file of an Object (spec/FORMAT.md "HD shapes").

use crate::{fspath, num, ok, typed_array, typed_values};
use dbb_format::hd as H;
use pyo3::prelude::*;

/// `os.path.join(folder, *record_file.split("/"))`
pub(crate) fn file_path(folder: &Bound<'_, PyAny>, file: &Bound<'_, PyAny>) -> PyResult<String> {
    let folder = fspath(folder)?;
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
    m.add_function(wrap_pyfunction!(write, &m)?)?;
    m.add_function(wrap_pyfunction!(to_blender, &m)?)?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    Ok(m)
}
