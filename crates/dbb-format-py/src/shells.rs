// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.shells`: geometry shells (spec/FORMAT.md "Shells").

use crate::items;
use dbb_format::shells as S;
use pyo3::prelude::*;
use pyo3::types::PyList;

fn ints(o: &Bound<'_, PyAny>) -> PyResult<Vec<i64>> {
    if let Some(b) = crate::arrays::buffer_arr(o)
        && let dbb_format::value::Arr::Ints(v) = b.get().arr()
    {
        return Ok(v.iter().map(|&x| i64::from(x)).collect());
    }
    items(o)?.iter().map(|x| x.extract::<i64>()).collect()
}

/// Per face of the target Object's mesh: True when the shell draws it, i.e. both the face's material and its face
/// group are shown (`shell.materials` entry not null, `shell.face_groups` entry true).
#[pyfunction]
fn drawn_faces<'py>(py: Python<'py>, target: &Bound<'py, PyAny>, shell: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let mats = shell.get_item("materials")?;
    let groups = shell.get_item("face_groups")?;
    let mesh = target.get_item("mesh")?;
    let mats: Vec<bool> = items(&mats)?.iter().map(|m| !m.is_none()).collect();
    let groups: Vec<bool> = items(&groups)?.iter().map(|g| g.is_truthy()).collect::<PyResult<_>>()?;
    let fm = ints(&mesh.get_item("face_materials")?)?;
    let fg = ints(&mesh.get_item("face_group_indices")?)?;
    PyList::new(py, S::drawn_faces(&mats, &groups, &fm, &fg))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "shells")?;
    m.add("__doc__", "Geometry shells (spec/FORMAT.md \"Shells\"): which faces of its target a shell draws.")?;
    m.add_function(wrap_pyfunction!(drawn_faces, &m)?)?;
    Ok(m)
}
