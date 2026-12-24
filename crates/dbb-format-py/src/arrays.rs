// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.arrays`: the array file of an Object (spec/FORMAT.md "Array files"), and its arrays as the buffers
//! Blender's `foreach_set` copies whole (plan item 29.2).

use crate::value::{arr_to_py, to_py, to_value};
use crate::{bytes_of, float, items, nums, ok, typed_array};
use dbb_format::arrays as A;
use dbb_format::buffers as B;
use dbb_format::value::Arr;
use pyo3::basic::CompareOp;
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyOverflowError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyIterator, PyList, PyTuple};
use std::sync::OnceLock;

/// An array of an array file as it was read (`package.read_package(..., buffers=True)`). It reads as the list the
/// reader gives by default (len, items and slices, iteration, ==; that list is made on first use), and the functions
/// of this module take it whole without making it. Read-only.
#[pyclass(module = "dbb_format.arrays", frozen, sequence)]
pub(crate) struct Buffer {
    arr: Arr,
    list: OnceLock<Py<PyList>>,
}

impl Buffer {
    pub(crate) fn new(arr: Arr) -> Buffer {
        Buffer { arr, list: OnceLock::new() }
    }

    pub(crate) fn arr(&self) -> &Arr {
        &self.arr
    }

    fn list<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        if let Some(l) = self.list.get() {
            return Ok(l.bind(py).clone());
        }
        let made = arr_to_py(py, &self.arr)?;
        Ok(self.list.get_or_init(|| made.unbind()).bind(py).clone())
    }
}

#[pymethods]
impl Buffer {
    fn __len__(&self) -> usize {
        self.arr.len()
    }

    fn __getitem__<'py>(&self, py: Python<'py>, index: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
        self.list(py)?.as_any().get_item(index)
    }

    fn __iter__<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyIterator>> {
        self.list(py)?.as_any().try_iter()
    }

    fn __richcmp__<'py>(&self, py: Python<'py>, other: &Bound<'py, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        if !matches!(op, CompareOp::Eq | CompareOp::Ne) {
            return Ok(py.NotImplemented());
        }
        let other = match other.cast::<Buffer>() {
            Ok(b) => b.get().list(py)?.into_any(),
            Err(_) => other.clone(),
        };
        Ok(self.list(py)?.as_any().rich_compare(other, op)?.unbind())
    }

    /// The list the reader gives by default (a new one each call).
    fn tolist<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        arr_to_py(py, &self.arr)
    }

    fn __repr__(&self) -> String {
        format!("<dbb_format.arrays.Buffer of {} items>", self.arr.len())
    }

    fn __copy__(slf: Bound<'_, Self>) -> Bound<'_, Self> {
        slf
    }

    fn __deepcopy__<'py>(slf: Bound<'py, Self>, _memo: &Bound<'py, PyAny>) -> Bound<'py, Self> {
        slf
    }
}

/// The array a Buffer holds, None for anything else
pub(crate) fn buffer_arr<'a, 'py>(o: &'a Bound<'py, PyAny>) -> Option<&'a Bound<'py, Buffer>> {
    o.cast::<Buffer>().ok()
}

#[pyfunction]
fn file_name(object_id: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(A::file_name(&object_id.str()?.to_cow()?))
}

/// (record, bytes): a copy of the Object `obj` with its FIELDS as Blocks, and its array file. `obj` must be valid
/// (write_package validates first): indices fit uint32, numbers are finite.
#[pyfunction]
fn encode<'py>(py: Python<'py>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (rec, data) = ok(py, A::encode(to_value(obj)?))?;
    PyTuple::new(py, [to_py(py, &rec, None)?, PyBytes::new(py, &data).into_any()])
}

/// Put the arrays of `data` (the array file) in place of the Blocks of `rec` (an Object read from its JSON file), in
/// place. A Block that cannot be read is left as it is, with the problem in `errors`.
#[pyfunction]
#[pyo3(signature = (rec, data, path, errors, strict = false))]
fn decode<'py>(
    py: Python<'py>,
    rec: &Bound<'py, PyDict>,
    data: &Bound<'py, PyAny>,
    path: &str,
    errors: &Bound<'py, PyList>,
    strict: bool,
) -> PyResult<Bound<'py, PyDict>> {
    let mut value = to_value(rec.as_any())?;
    let mut found = Vec::new();
    A::decode(&mut value, &bytes_of(data)?, path, &mut found, strict);
    for e in found {
        errors.append(e)?;
    }
    // the record keeps its identity (the old code changed it in place)
    let back = to_py(py, &value, None)?;
    rec.clear();
    rec.update(back.cast::<PyDict>()?.as_mapping())?;
    Ok(rec.clone())
}

/// Flat x, y, z of a Mesh.vertices (a Buffer, or a list of [x, y, z])
fn points(o: &Bound<'_, PyAny>) -> PyResult<Vec<f64>> {
    if let Some(b) = buffer_arr(o)
        && let Arr::Vec3(v) = b.get().arr()
    {
        return Ok(v.clone());
    }
    let mut out = Vec::new();
    for p in items(o)? {
        out.extend(nums::<3>(&p)?.map(|n| n.f()));
    }
    Ok(out)
}

/// Mesh.vertices (Daz cm) as Blender's `MeshVertex.co`: `axes.points_to_blender_flat` in one buffer, float32
/// (array('f')), or with `double` the doubles themselves (array('d'), the basis of key_coordinates).
#[pyfunction]
#[pyo3(signature = (vertices, double = false))]
fn blender_points<'py>(py: Python<'py>, vertices: &Bound<'py, PyAny>, double: bool) -> PyResult<Bound<'py, PyAny>> {
    let flat = B::points_to_blender(&points(vertices)?);
    if double {
        typed_array(py, "d", &flat)
    } else {
        typed_array(py, "f", &B::to_f32(&flat))
    }
}

/// (sizes, corners) of a list of faces (Mesh.faces, UVSet.face_indices: a Buffer or lists of indices)
pub(crate) fn polys(o: &Bound<'_, PyAny>) -> PyResult<(Vec<u32>, Vec<u32>)> {
    if let Some(b) = buffer_arr(o)
        && let Arr::Polys { sizes, corners } = b.get().arr()
    {
        return Ok((sizes.clone(), corners.clone()));
    }
    let (mut sizes, mut corners) = (Vec::new(), Vec::new());
    for f in items(o)? {
        let face = items(&f)?;
        sizes.push(u32::try_from(face.len()).map_err(|_| PyOverflowError::new_err("face too large"))?);
        for k in face {
            corners.push(k.extract::<u32>()?);
        }
    }
    Ok((sizes, corners))
}

/// Mesh.faces as Blender's loops: (`MeshLoop.vertex_index`, `MeshPolygon.loop_start`), array('I') both, the format
/// Blender copies whole for these properties (plan item 36).
#[pyfunction]
fn loops<'py>(py: Python<'py>, faces: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (sizes, corners) = polys(faces)?;
    let starts = ok(py, B::loop_starts(&sizes))?;
    PyTuple::new(py, [typed_array(py, "I", &corners)?, typed_array(py, "I", &starts)?])
}

/// A UV set's coordinates for every loop (`Float2AttributeValue.vector`, array('f')): `coords[k]` of every corner k
/// of `face_indices`, face after face.
#[pyfunction]
fn uv_loops<'py>(py: Python<'py>, coords: &Bound<'py, PyAny>, face_indices: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let (_, corners) = polys(face_indices)?;
    let out = match buffer_arr(coords).map(|b| b.get().arr()) {
        Some(Arr::Vec2(v)) => ok(py, B::uv_loops(v, &corners))?,
        _ => {
            let mut flat = Vec::new();
            for c in items(coords)? {
                let [u, v] = nums::<2>(&c)?;
                flat.extend([u.f(), v.f()]);
            }
            ok(py, B::uv_loops(&flat, &corners))?
        }
    };
    typed_array(py, "f", &out)
}

/// Mesh.face_materials or Mesh.face_group_indices (a Buffer or a list of ints) as array(`typecode`): 'I' for
/// `MeshPolygon.material_index`, 'i' for an INT attribute (plan item 36).
#[pyfunction]
fn face_values<'py>(py: Python<'py>, values: &Bound<'py, PyAny>, typecode: &str) -> PyResult<Bound<'py, PyAny>> {
    let ints = match buffer_arr(values).map(|b| b.get().arr()) {
        Some(Arr::Ints(v)) => v.clone(),
        _ => items(values)?.iter().map(|x| x.extract::<u32>()).collect::<PyResult<_>>()?,
    };
    match typecode {
        "I" => typed_array(py, "I", &ints),
        "i" => typed_array(py, "i", &ok(py, B::to_i32(&ints))?),
        _ => Err(PyValueError::new_err(format!("typecode must be 'i' or 'I', not {typecode:?}"))),
    }
}

/// Doubles of a basis: a buffer of doubles (numpy float64, array('d')) read as it is, else a sequence of numbers
fn doubles(o: &Bound<'_, PyAny>) -> PyResult<Vec<f64>> {
    if let Ok(buf) = PyBuffer::<f64>::get(o)
        && buf.is_c_contiguous()
    {
        return buf.to_vec(o.py());
    }
    items(o)?.iter().map(float).collect()
}

/// A shape key's `ShapeKeyPoint.co` (array('f')): `basis` (flat Blender coordinates, doubles) plus Morph.deltas (a
/// Buffer or a list of [vertex, dx, dy, dz], Daz cm), each `axes.vector_to_blender` in metres, summed in doubles and
/// rounded to float32 once, as importer.key_coordinates did with numpy (a vertex given twice takes its last delta).
#[pyfunction]
fn key_coordinates<'py>(py: Python<'py>, basis: &Bound<'py, PyAny>, deltas: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let basis = doubles(basis)?;
    let out = match buffer_arr(deltas).map(|b| b.get().arr()) {
        Some(Arr::Deltas { indices, offsets }) => {
            let indices: Vec<i64> = indices.iter().map(|&i| i64::from(i)).collect();
            ok(py, B::key_coordinates(&basis, &indices, offsets))?
        }
        _ => {
            let (mut indices, mut offsets) = (Vec::new(), Vec::new());
            for d in items(deltas)? {
                let [i, x, y, z] = nums::<4>(&d)?;
                // numpy: the index went through float64, then to an integer (truncated)
                indices.push(i.f() as i64);
                offsets.extend([x.f(), y.f(), z.f()]);
            }
            ok(py, B::key_coordinates(&basis, &indices, &offsets))?
        }
    };
    typed_array(py, "f", &out)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "arrays")?;
    m.add("__doc__", "The array file of an Object: its large arrays in binary (spec/FORMAT.md \"Array files\"), and those \
                      arrays as the buffers Blender copies whole.")?;
    m.add("SUFFIX", A::SUFFIX)?;
    m.add("ALIGN", A::ALIGN)?;
    m.add("FIELDS", PyTuple::new(py, A::FIELDS)?)?;
    m.add("Buffer", py.get_type::<Buffer>())?;
    m.add_function(wrap_pyfunction!(file_name, &m)?)?;
    m.add_function(wrap_pyfunction!(encode, &m)?)?;
    m.add_function(wrap_pyfunction!(decode, &m)?)?;
    m.add_function(wrap_pyfunction!(blender_points, &m)?)?;
    m.add_function(wrap_pyfunction!(loops, &m)?)?;
    m.add_function(wrap_pyfunction!(uv_loops, &m)?)?;
    m.add_function(wrap_pyfunction!(face_values, &m)?)?;
    m.add_function(wrap_pyfunction!(key_coordinates, &m)?)?;
    Ok(m)
}
