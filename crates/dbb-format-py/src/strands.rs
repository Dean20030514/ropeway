// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.strands`: the binary strand file of a Strands record (spec/FORMAT.md "Strands").

use crate::{StrandsError, bytes_of, float, items, num, ok, py_num, typed_array, typed_values};
use dbb_format::strands as S;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyTuple};

#[pyfunction]
fn file_name(object_id: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(S::file_name(&object_id.str()?.to_cow()?))
}

#[pyfunction]
fn file_size<'py>(py: Python<'py>, strand_count: &Bound<'py, PyAny>, point_count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, S::file_size(num(strand_count)?, num(point_count)?)))
}

fn strands_of(counts: &Bound<'_, PyAny>, materials: &Bound<'_, PyAny>, points: &Bound<'_, PyAny>) -> PyResult<S::Strands> {
    Ok(S::Strands {
        counts: typed_values::<u32>(counts, "I")?,
        materials: typed_values::<u32>(materials, "I")?,
        points: typed_values::<f32>(points, "f")?,
    })
}

/// Bytes of the file: `counts` and `materials` per strand, `points` flat (x, y, z, x, ...).
#[pyfunction]
fn pack<'py>(
    py: Python<'py>,
    counts: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, pyo3::types::PyBytes>> {
    let s = strands_of(counts, materials, points)?;
    Ok(pyo3::types::PyBytes::new(py, &ok(py, S::pack(&s))?))
}

fn arrays<'py>(py: Python<'py>, s: &S::Strands) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, [typed_array(py, "I", &s.counts)?, typed_array(py, "I", &s.materials)?, typed_array(py, "f", &s.points)?])
}

/// (counts, materials, points) arrays ('I', 'I', 'f' flat) from the file's bytes.
#[pyfunction]
fn unpack<'py>(py: Python<'py>, data: &Bound<'py, PyAny>, strand_count: i64, point_count: i64) -> PyResult<Bound<'py, PyTuple>> {
    let data = bytes_of(data)?;
    let s = ok(py, S::unpack(&data, strand_count, point_count))?;
    arrays(py, &s)
}

/// Problems with the file's contents (empty when fine).
#[pyfunction]
fn check<'py>(
    py: Python<'py>,
    counts: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
    n_materials: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyList>> {
    let nums = |o: &Bound<'py, PyAny>| items(o)?.iter().map(num).collect::<PyResult<Vec<_>>>();
    let c = nums(counts)?;
    let m = nums(materials)?;
    let p = items(points)?.iter().map(float).collect::<PyResult<Vec<_>>>()?;
    PyList::new(py, S::check(&c, &m, &p, num(n_materials)?))
}

/// `os.path.join(folder, *record_file.split("/"))`
fn file_path(folder: &Bound<'_, PyAny>, file: &Bound<'_, PyAny>) -> PyResult<String> {
    let py = folder.py();
    let folder = py.import("os")?.call_method1("fspath", (folder,))?;
    let folder: String = folder.extract()?;
    let file: String = file.extract()?;
    Ok(dbb_format::join_path(&folder, &file.split('/').collect::<Vec<_>>()))
}

#[pyfunction]
fn write<'py>(
    py: Python<'py>,
    folder: &Bound<'py, PyAny>,
    record: &Bound<'py, PyAny>,
    counts: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
) -> PyResult<String> {
    let path = file_path(folder, &record.get_item("file")?)?;
    let s = strands_of(counts, materials, points)?;
    ok(py, S::write(&path, &s))?;
    Ok(path)
}

/// (counts, materials, points) of an Object's strands, checked against its record and materials.
#[pyfunction]
fn read<'py>(py: Python<'py>, folder: &Bound<'py, PyAny>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let rec = obj.get_item("strands")?;
    let file = rec.get_item("file")?;
    let path = file_path(folder, &file)?;
    let data = std::fs::read(&path).map_err(|e| crate::err(py, dbb_format::io_error(e, &path)))?;
    let sc: i64 = rec.get_item("strand_count")?.extract()?;
    let pc: i64 = rec.get_item("point_count")?.extract()?;
    let s = ok(py, S::unpack(&data, sc, pc))?;
    let errors = S::check_read(&s, obj.get_item("materials")?.len()?);
    if !errors.is_empty() {
        return Err(StrandsError::new_err(format!("{}: {}", file.str()?, errors.join("; "))));
    }
    arrays(py, &s)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "strands")?;
    m.add("__doc__", "The binary strand file of a Strands record (spec/FORMAT.md \"Strands\"; plan item 8.2).")?;
    m.add("STRAND_DIR", S::STRAND_DIR)?;
    m.add("MIN_POINTS", S::MIN_POINTS)?;
    m.add("StrandsError", py.get_type::<StrandsError>())?;
    m.add_function(wrap_pyfunction!(file_name, &m)?)?;
    m.add_function(wrap_pyfunction!(file_size, &m)?)?;
    m.add_function(wrap_pyfunction!(pack, &m)?)?;
    m.add_function(wrap_pyfunction!(unpack, &m)?)?;
    m.add_function(wrap_pyfunction!(check, &m)?)?;
    m.add_function(wrap_pyfunction!(write, &m)?)?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    Ok(m)
}
