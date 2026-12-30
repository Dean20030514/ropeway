// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.arrays`: the array file of an Object (spec/FORMAT.md "Array files"), and its arrays as the buffers
//! Blender's `foreach_set` copies whole (plan item 29.2).

use crate::value::{arr_to_py, record_of};
use crate::{buffer, float, items, nums, ok, typed_array};
use dbb_format::buffers as B;
use dbb_format::material::smoothing_angle;
use dbb_format::value::Arr;
use pyo3::basic::CompareOp;
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyOverflowError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyIterator, PyList, PyTuple};
use std::collections::HashMap;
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
}

/// The array a Buffer holds, None for anything else
pub(crate) fn buffer_arr<'a, 'py>(o: &'a Bound<'py, PyAny>) -> Option<&'a Bound<'py, Buffer>> {
    o.cast::<Buffer>().ok()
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

/// Mesh.vertices (Daz cm) as Blender's `MeshVertex.co`: `axes.point_to_blender` of each in one buffer, float32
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
    let ints = ints(values)?;
    match typecode {
        "I" => typed_array(py, "I", &ints),
        "i" => typed_array(py, "i", &ok(py, B::to_i32(&ints))?),
        _ => Err(PyValueError::new_err(format!("typecode must be 'i' or 'I', not {typecode:?}"))),
    }
}

/// Which of Blender's edges stay hard in Daz Studio (root plan item 138), as `sharp_edge` takes them (array('b')):
/// `vertices`, `faces` and `face_materials` are the Mesh record's, `materials` its Material records, `edges` the two
/// vertices of each edge (`MeshEdge.vertices`, array('i')). None when none does.
#[pyfunction]
fn hard_edges<'py>(
    py: Python<'py>,
    vertices: &Bound<'py, PyAny>,
    faces: &Bound<'py, PyAny>,
    face_materials: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    edges: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let angle = |m: &Bound<'py, PyAny>| Ok(smoothing_angle(&record_of(m, &["properties"])?));
    let angles = items(materials)?.iter().map(angle).collect::<PyResult<Vec<f64>>>()?;
    let edges: Vec<u32> = buffer::<i32>(edges)?.iter().map(|&v| v as u32).collect();
    let (sizes, corners) = polys(faces)?;
    let hard = ok(py, B::hard_edges(&points(vertices)?, &sizes, &corners, &ints(face_materials)?, &angles, &edges))?;
    if !hard.contains(&true) {
        return Ok(None);
    }
    let bytes: Vec<u8> = hard.iter().map(|&h| u8::from(h)).collect();
    Ok(Some(py.import("array")?.getattr("array")?.call1(("b", PyBytes::new(py, &bytes)))?))
}

/// Mesh.face_materials or Mesh.face_group_indices: a Buffer or a list of ints
fn ints(values: &Bound<'_, PyAny>) -> PyResult<Vec<u32>> {
    match buffer_arr(values).map(|b| b.get().arr()) {
        Some(Arr::Ints(v)) => Ok(v.clone()),
        _ => items(values)?.iter().map(|x| x.extract::<u32>()).collect(),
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
/// rounded to float32 once (a vertex given twice takes its last delta).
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

/// A bone's Skin.weights (a Buffer or a list of [vertex, weight])
fn weights(o: &Bound<'_, PyAny>) -> PyResult<Vec<(usize, f64)>> {
    if let Some(b) = buffer_arr(o)
        && let Arr::Weights { indices, weights } = b.get().arr()
    {
        return Ok(indices.iter().zip(weights).map(|(&i, &w)| (i as usize, f64::from(w))).collect());
    }
    items(o)?.iter().map(|e| Ok((e.get_item(0)?.extract()?, float(&e.get_item(1)?)?))).collect()
}

/// A bone's Skin.weights as `VertexGroup.add` takes them: (weight, its vertices) for each weight, in the order met.
#[pyfunction]
fn weight_groups(entries: &Bound<'_, PyAny>) -> PyResult<Vec<(f64, Vec<usize>)>> {
    Ok(B::weight_groups(&weights(entries)?))
}

/// The rest shape of `follower` (Mesh.vertices as a Buffer) with Daz's follow offsets, and bone name -> its offset (cm);
/// None when no bone of the figure `root` it follows has another centre than the follower's own.
#[pyfunction]
fn follower_rest<'py>(
    py: Python<'py>,
    follower: &Bound<'py, PyAny>,
    root: &Bound<'py, PyAny>,
) -> PyResult<Option<(Buffer, Bound<'py, PyDict>)>> {
    let center = |bone: &Bound<'py, PyAny>| -> PyResult<[f64; 3]> { Ok(nums::<3>(&bone.get_item("center")?)?.map(|n| n.f())) };
    let mut targets: HashMap<String, [f64; 3]> = HashMap::new();
    for b in items(&root.get_item("skeleton")?)? {
        targets.insert(b.get_item("name")?.extract()?, center(&b)?);
    }
    let skin = follower.get_item("skin")?.get_item("weights")?;
    let (mut names, mut bones) = (Vec::new(), Vec::new());
    for b in items(&follower.get_item("skeleton")?)? {
        let name: String = b.get_item("name")?.extract()?;
        if let Some(&target) = targets.get(&name)
            && skin.contains(&name)?
        {
            bones.push(B::Follow { center: center(&b)?, target, weights: weights(&skin.get_item(&name)?)? });
            names.push(name);
        }
    }
    let vertices = points(&follower.get_item("mesh")?.get_item("vertices")?)?;
    let Some((moved, offsets)) = ok(py, B::follower_rest(&vertices, &bones))? else { return Ok(None) };
    let by_bone = PyDict::new(py);
    for (name, offset) in names.iter().zip(offsets) {
        if let Some(offset) = offset {
            by_bone.set_item(name, offset)?;
        }
    }
    Ok(Some((Buffer::new(Arr::Vec3(moved)), by_bone)))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "arrays")?;
    m.add("__doc__", "The array file of an Object: its large arrays in binary (spec/FORMAT.md \"Array files\"), and those \
                      arrays as the buffers Blender copies whole.")?;
    m.add_function(wrap_pyfunction!(blender_points, &m)?)?;
    m.add_function(wrap_pyfunction!(loops, &m)?)?;
    m.add_function(wrap_pyfunction!(uv_loops, &m)?)?;
    m.add_function(wrap_pyfunction!(face_values, &m)?)?;
    m.add_function(wrap_pyfunction!(hard_edges, &m)?)?;
    m.add_function(wrap_pyfunction!(key_coordinates, &m)?)?;
    m.add_function(wrap_pyfunction!(weight_groups, &m)?)?;
    m.add_function(wrap_pyfunction!(follower_rest, &m)?)?;
    Ok(m)
}
