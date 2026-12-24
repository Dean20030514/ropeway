// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.strands`: the binary strand file of a Strands record (spec/FORMAT.md "Strands").

use crate::{StrandsError, ok, typed_array};
use crate::hd::file_path;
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

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "strands")?;
    m.add("__doc__", "The binary strand file of a Strands record (spec/FORMAT.md \"Strands\"; plan item 8.2).")?;
    m.add_function(wrap_pyfunction!(read, &m)?)?;
    Ok(m)
}
