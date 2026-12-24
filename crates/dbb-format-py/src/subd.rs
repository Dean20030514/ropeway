// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.subd`: Daz Studio's vertex and face order of a subdivided quad mesh (plan item 8.3).

use crate::{SubdError, at, items, num, ok, py_num, typed_array, unpack};
use dbb_format::subd as D;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

/// The faces as the Python code read them: every face up to the first that is not a quad, which is reported
pub(crate) fn quads(faces: &Bound<'_, PyAny>) -> PyResult<D::Quads> {
    if let Some(b) = crate::arrays::buffer_arr(faces)
        && let dbb_format::value::Arr::Polys { sizes, corners } = b.get().arr()
    {
        return Ok(buffer_quads(sizes, corners));
    }
    let mut out = Vec::new();
    for (j, f) in items(faces)?.iter().enumerate() {
        let n = f.len()?;
        if n != 4 {
            return Ok(D::Quads { faces: out, bad: Some((j, n)) });
        }
        let mut q = [0i64; 4];
        for (k, slot) in q.iter_mut().enumerate() {
            *slot = at(f, k)?.extract()?;
        }
        out.push(q);
    }
    Ok(D::Quads::new(out))
}

/// The faces of a Mesh.faces Buffer (arrays.Buffer), as [`quads`] reads the lists
fn buffer_quads(sizes: &[u32], corners: &[u32]) -> D::Quads {
    let mut out = Vec::with_capacity(sizes.len());
    let mut at = 0usize;
    for (j, &n) in sizes.iter().enumerate() {
        if n != 4 {
            return D::Quads { faces: out, bad: Some((j, n as usize)) };
        }
        let c = &corners[at..at + 4];
        out.push([c[0], c[1], c[2], c[3]].map(i64::from));
        at += 4;
    }
    D::Quads::new(out)
}

/// (vertices, faces, edges) of a quad mesh after `level` uniform Catmull-Clark steps.
#[pyfunction]
fn counts<'py>(
    py: Python<'py>,
    nv: &Bound<'py, PyAny>,
    nf: &Bound<'py, PyAny>,
    ne: &Bound<'py, PyAny>,
    level: i64,
) -> PyResult<Bound<'py, PyTuple>> {
    let (a, b, c) = D::counts(num(nv)?, num(nf)?, num(ne)?, level);
    PyTuple::new(py, [py_num(py, a), py_num(py, b), py_num(py, c)])
}

/// (face_edges, forward, edge_count) of a quad mesh: face_edges[4j + k] is the edge from corner k to corner k + 1
/// of face j, forward[4j + k] is 1 when corner k is that edge's first vertex.
#[pyfunction]
fn base_edges<'py>(py: Python<'py>, faces: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let q = quads(faces)?;
    let (fe, fwd, n) = ok(py, D::base_edges(&q))?;
    PyTuple::new(py, [typed_array(py, "i", &fe)?, typed_array(py, "b", &fwd)?, n.into_pyobject(py)?.into_any()])
}

/// (size, table, vertex_count): table[(i * (size + 1) + y) * (size + 1) + x] is Daz's index of the level-`level`
/// vertex at grid point (x, y) of base face i, size = 2^level.
#[pyfunction]
#[pyo3(signature = (faces, nv, level, interior_from_face=D::INTERIOR_FROM_FACE, halves_from_mid=D::HALVES_FROM_MID), text_signature = "(faces, nv, level, interior_from_face=True, halves_from_mid=True)")]
fn grid<'py>(
    py: Python<'py>,
    faces: &Bound<'py, PyAny>,
    nv: i64,
    level: i64,
    interior_from_face: bool,
    halves_from_mid: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let q = quads(faces)?;
    let (s, table, v) = ok(py, D::grid(&q, nv, level, interior_from_face, halves_from_mid))?;
    PyTuple::new(py, [s.into_pyobject(py)?.into_any(), typed_array(py, "i", &table)?, v.into_pyobject(py)?.into_any()])
}

/// perm[daz_index] = the index of the same vertex in Blender's subdivision of the base mesh at `level` (Subdivision
/// Surface and Multires): the base vertices, then 2^level - 1 points per base edge in Blender's edge order, running
/// from the edge's first vertex, then every face's (2^level - 1)^2 inner points row by row. `edges`: Blender's edges
/// as vertex pairs (`mesh.edges[i].vertices`), only the faces' edges.
#[pyfunction]
fn blender_order<'py>(
    py: Python<'py>,
    faces: &Bound<'py, PyAny>,
    nv: i64,
    edges: &Bound<'py, PyAny>,
    level: i64,
) -> PyResult<Bound<'py, PyAny>> {
    let q = quads(faces)?;
    let mut es = Vec::new();
    for e in items(edges)? {
        let [a, b] = unpack::<2>(&e)?;
        es.push([a.extract::<i64>()?, b.extract::<i64>()?]);
    }
    typed_array(py, "i", &ok(py, D::blender_order(&q, nv, &es, level))?)
}

/// The level-`level` faces in Daz's order (flat, 4 per face) from grid(): what Daz Studio's cached mesh lists.
#[pyfunction]
#[pyo3(signature = (faces, nv, level, interior_from_face=D::INTERIOR_FROM_FACE, halves_from_mid=D::HALVES_FROM_MID), text_signature = "(faces, nv, level, interior_from_face=True, halves_from_mid=True)")]
fn faces_at<'py>(
    py: Python<'py>,
    faces: &Bound<'py, PyAny>,
    nv: i64,
    level: i64,
    interior_from_face: bool,
    halves_from_mid: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let q = quads(faces)?;
    typed_array(py, "i", &ok(py, D::faces_at(&q, nv, level, interior_from_face, halves_from_mid))?)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "subd")?;
    m.add("__doc__", "Daz Studio's vertex and face order of a subdivided quad mesh (plan item 8.3).")?;
    m.add("MAX_LEVEL", D::MAX_LEVEL)?;
    m.add("INTERIOR_FROM_FACE", D::INTERIOR_FROM_FACE)?;
    m.add("HALVES_FROM_MID", D::HALVES_FROM_MID)?;
    m.add("CORNERS", PyTuple::new(py, D::CORNERS.iter().map(|&(x, y)| (x, y)))?)?;
    m.add("SubdError", py.get_type::<SubdError>())?;
    m.add_function(wrap_pyfunction!(counts, &m)?)?;
    m.add_function(wrap_pyfunction!(base_edges, &m)?)?;
    m.add_function(wrap_pyfunction!(grid, &m)?)?;
    m.add_function(wrap_pyfunction!(blender_order, &m)?)?;
    m.add_function(wrap_pyfunction!(faces_at, &m)?)?;
    Ok(m)
}
