// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.bake`: sculpted detail as displacement maps (the calculation of blender/ropeway/bake.py).

use crate::{buffer, ok, py_num};
use dbb_format::bake as B;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyTuple};

/// (max_cm, tangential_cm, maps, no_area) of the mesh `points` over `reference` (float32, metres) with its `quads`
/// (int32 point indices), their corners' `uv` (float32) and `materials` (an int32 per quad): how far it lies from the
/// reference along the normals and beside them, a (material index, limit_cm, max_cm, pixels, PNG bytes) per material
/// with detail, and the indices of those with detail but no UV area.
#[pyfunction]
fn displacement<'py>(
    py: Python<'py>,
    points: &Bound<'py, PyAny>,
    reference: &Bound<'py, PyAny>,
    quads: &Bound<'py, PyAny>,
    uv: &Bound<'py, PyAny>,
    materials: &Bound<'py, PyAny>,
    size: usize,
) -> PyResult<Bound<'py, PyTuple>> {
    let (points, reference, uv) = (buffer::<f32>(points)?, buffer::<f32>(reference)?, buffer::<f32>(uv)?);
    let (quads, materials) = (buffer::<i32>(quads)?, buffer::<i32>(materials)?);
    let found = py.detach(|| B::displacement(&points, &reference, &quads, &uv, &materials, size));
    let found = ok(py, found)?;
    let maps: Vec<_> = found
        .maps
        .iter()
        .map(|m| (m.material, py_num(py, m.limit_cm), m.max_cm, m.pixels, PyBytes::new(py, &m.png)))
        .collect();
    (found.max_cm, found.tangential_cm, maps, found.no_area).into_pyobject(py)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "bake")?;
    m.add("__doc__", "Sculpted detail as displacement maps (spec/FORMAT.md \"Displacement maps\").")?;
    m.add_function(wrap_pyfunction!(displacement, &m)?)?;
    Ok(m)
}
