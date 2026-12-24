// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.strands`: the binary strand file of a Strands record (spec/FORMAT.md "Strands"), its radii, and its
//! strands' places on the surface they move with.

use crate::{Raised, StrandsError, buffer, items, nums, ok, rows, typed_array, unpack};
use crate::hd::file_path;
use dbb_format::buffers as B;
use dbb_format::strands as S;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

fn arrays<'py>(py: Python<'py>, s: &S::Strands) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, [typed_array(py, "I", &s.counts)?, typed_array(py, "I", &s.materials)?, typed_array(py, "f", &s.points)?])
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

/// (positions, radii) of the points as Blender's curves take them, metres, array('f'): `counts`, `materials`, `points` as
/// `read` gives them, `widths` each material's (root, tip) line widths in millimetres.
#[pyfunction]
fn curves<'py>(
    py: Python<'py>,
    counts: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
    widths: Vec<[f64; 2]>,
) -> PyResult<Bound<'py, PyTuple>> {
    let points: Vec<f64> = buffer::<f32>(points)?.into_iter().map(f64::from).collect();
    let radii = ok(py, S::radii(&buffer::<u32>(counts)?, &buffer::<u32>(materials)?, &widths))?;
    PyTuple::new(py, [typed_array(py, "f", &B::to_f32(&B::points_to_blender(&points)))?, typed_array(py, "f", &radii)?])
}

fn affine(m: &Bound<'_, PyAny>) -> PyResult<S::Affine> {
    Ok(rows::<3, 4>(m)?.map(|row| row.map(|n| n.f())))
}

/// Each strand's place on `surface` (its vertices, array('f'); the vertices of its triangles, array('i'); its
/// matrix_world), both at rest: (three array('i') with the vertices of each root's triangle, the root's barycentric
/// coordinates in it, every point in the triangle's frame), array('f') both. `to_object`: the curves' inverted
/// matrix_world. `nearest(vertices, triangles, roots)` gives (triangle, spot) for each root.
#[pyfunction]
fn bind<'py>(
    py: Python<'py>,
    counts: &Bound<'py, PyAny>,
    points: &Bound<'py, PyAny>,
    to_object: &Bound<'py, PyAny>,
    surface: &Bound<'py, PyAny>,
    nearest: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyTuple>> {
    let [vertices, triangles, to_world] = unpack::<3>(surface)?;
    let (vertices, triangles) = (buffer::<f32>(&vertices)?, buffer::<i32>(&triangles)?);
    let surface = S::Surface { vertices: &vertices, triangles: triangles.as_chunks::<3>().0, to_world: affine(&to_world)? };
    let raised = Raised::default();
    let find = |vertices: &[S::Vec3], triangles: &[[i32; 3]], roots: &[S::Vec3]| {
        let found = nearest.call1((vertices.to_vec(), triangles.to_vec(), roots.to_vec()));
        let read = found.and_then(|found| {
            let spot = |x: Bound<'py, PyAny>| -> PyResult<(usize, S::Vec3)> {
                let [index, spot] = unpack::<2>(&x)?;
                Ok((index.extract()?, nums::<3>(&spot)?.map(|n| n.f())))
            };
            items(&found)?.into_iter().map(spot).collect::<PyResult<Vec<_>>>()
        });
        read.map_err(|e| raised.keep(e))
    };
    let bound = S::bind(&buffer::<u32>(counts)?, &buffer::<f32>(points)?, &affine(to_object)?, &surface, find);
    let bound = bound.map_err(|e| raised.err(py, e))?;
    let corners = bound.corners.iter().map(|c| typed_array(py, "i", c)).collect::<PyResult<Vec<_>>>()?;
    let corners = PyTuple::new(py, corners)?.into_any();
    PyTuple::new(py, [corners, typed_array(py, "f", &bound.barycentric)?, typed_array(py, "f", &bound.local)?])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "strands")?;
    m.add("__doc__", "The binary strand file of a Strands record (spec/FORMAT.md \"Strands\"; plan item 8.2).")?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    m.add_function(wrap_pyfunction!(curves, &m)?)?;
    m.add_function(wrap_pyfunction!(bind, &m)?)?;
    Ok(m)
}
