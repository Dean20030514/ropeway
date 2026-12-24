// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.pointcache`: the PC2 file of a VertexCache record (spec/FORMAT.md "Vertex caches").

use crate::hd::file_path;
use crate::value::to_value;
use crate::{CacheError, bytes_of, float, num, ok, py_num, typed_array, typed_values};
use dbb_format::pointcache as P;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyList, PyTuple};

#[pyfunction]
fn file_name(object_id: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(P::file_name(&object_id.str()?.to_cow()?))
}

#[pyfunction]
fn file_size<'py>(py: Python<'py>, vertex_count: &Bound<'py, PyAny>, frame_count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, P::file_size(num(vertex_count)?, num(frame_count)?)))
}

#[pyfunction]
fn header<'py>(py: Python<'py>, vertex_count: i64, frame_count: i64, start_frame: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    Ok(PyBytes::new(py, &ok(py, P::header(vertex_count, frame_count, float(start_frame)?))?))
}

/// (vertex_count, frame_count, start_frame, sampling) from the first bytes of a file; raises CacheError.
#[pyfunction]
fn read_header<'py>(py: Python<'py>, data: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (n, frames, start, sampling) = ok(py, P::read_header(&bytes_of(data)?))?;
    PyTuple::new(
        py,
        [n.into_pyobject(py)?.into_any(), frames.into_pyobject(py)?.into_any(), start.into_pyobject(py)?.into_any(), sampling.into_pyobject(py)?.into_any()],
    )
}

/// Bytes of the file from flat Blender-frame coordinates, frame after frame (x, y, z, x, ...).
#[pyfunction]
fn pack<'py>(
    py: Python<'py>,
    points: &Bound<'py, PyAny>,
    vertex_count: i64,
    frame_count: i64,
    start_frame: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyBytes>> {
    let p = typed_values::<f32>(points, "f")?;
    Ok(PyBytes::new(py, &ok(py, P::pack(&p, vertex_count, frame_count, float(start_frame)?))?))
}

/// Flat 'f' array of the points (Blender frame) from the file's bytes, checked against the record's counts.
#[pyfunction]
fn unpack<'py>(py: Python<'py>, data: &Bound<'py, PyAny>, vertex_count: &Bound<'py, PyAny>, frame_count: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let points = ok(py, P::unpack(&bytes_of(data)?, num(vertex_count)?, num(frame_count)?))?;
    typed_array(py, "f", &points)
}

fn doubles(points: &Bound<'_, PyAny>) -> PyResult<Vec<f64>> {
    crate::items(points)?.iter().map(float).collect()
}

/// Flat 'f' array in Blender's frame from flat Daz-space points (cm, Y up).
#[pyfunction]
fn from_daz<'py>(py: Python<'py>, points: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    typed_array(py, "f", &ok(py, P::from_daz(&doubles(points)?))?)
}

/// Flat list of Daz-space points (cm, Y up) from flat Blender-frame points.
#[pyfunction]
fn to_daz<'py>(py: Python<'py>, points: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, ok(py, P::to_daz(&doubles(points)?))?)
}

/// Writes the file of `record` (a VertexCache) from flat Blender-frame points; returns its path.
#[pyfunction]
fn write<'py>(
    py: Python<'py>,
    folder: &Bound<'py, PyAny>,
    record: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
    start_frame: &Bound<'py, PyAny>,
) -> PyResult<String> {
    let path = file_path(folder, &record.get_item("file")?)?;
    let p = typed_values::<f32>(points, "f")?;
    let (n, frames): (i64, i64) = (record.get_item("vertex_count")?.extract()?, record.get_item("frame_count")?.extract()?);
    ok(py, P::write(&path, &p, n, frames, float(start_frame)?))?;
    Ok(path)
}

/// None when the file at `path` has the header and size `record` says, else what is wrong (reads 32 bytes).
#[pyfunction]
fn check_file(py: Python<'_>, path: &Bound<'_, PyAny>, record: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    let path: String = py.import("os")?.call_method1("fspath", (path,))?.extract()?;
    let file = record.get_item("file")?.str()?.to_string();
    let (n, frames) = (to_value(&record.get_item("vertex_count")?)?, to_value(&record.get_item("frame_count")?)?);
    ok(py, P::check_file(&path, &file, &n, &frames))
}

/// Flat 'f' array (Blender frame) of an Object's cache, checked against its record.
#[pyfunction]
fn read<'py>(py: Python<'py>, folder: &Bound<'py, PyAny>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let rec = obj.get_item("cache")?;
    let file = rec.get_item("file")?;
    let path = file_path(folder, &file)?;
    let (n, frames) = (num(&rec.get_item("vertex_count")?)?, num(&rec.get_item("frame_count")?)?);
    typed_array(py, "f", &ok(py, P::read(&path, &file.extract::<String>()?, n, frames))?)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "pointcache")?;
    m.add("__doc__", "The PC2 file of a VertexCache record (spec/FORMAT.md \"Vertex caches\"; plan item 10.3).")?;
    m.add("CACHE_DIR", P::CACHE_DIR)?;
    m.add("MAGIC", PyBytes::new(py, P::MAGIC))?;
    m.add("VERSION", P::VERSION)?;
    m.add("CacheError", py.get_type::<CacheError>())?;
    m.add_function(wrap_pyfunction!(file_name, &m)?)?;
    m.add_function(wrap_pyfunction!(file_size, &m)?)?;
    m.add_function(wrap_pyfunction!(header, &m)?)?;
    m.add_function(wrap_pyfunction!(read_header, &m)?)?;
    m.add_function(wrap_pyfunction!(pack, &m)?)?;
    m.add_function(wrap_pyfunction!(unpack, &m)?)?;
    m.add_function(wrap_pyfunction!(from_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(to_daz, &m)?)?;
    m.add_function(wrap_pyfunction!(write, &m)?)?;
    m.add_function(wrap_pyfunction!(check_file, &m)?)?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    Ok(m)
}
