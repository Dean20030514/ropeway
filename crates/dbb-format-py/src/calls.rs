// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.calls`: what the arguments of a Blender tool call mean (spec/SERVER.md rules B8 and B14).

use crate::ok;
use crate::value::to_value;
use dbb_format::calls as C;
use pyo3::prelude::*;

/// (head, name, index or None) of a property path; ValueError when it does not end in a property name.
#[pyfunction]
fn split_path<'a>(py: Python<'_>, path: &'a str) -> PyResult<(&'a str, &'a str, Option<u64>)> {
    let p = ok(py, C::split_path(path))?;
    Ok((p.head, p.name, p.index))
}

/// The name in a path that is a custom property of the object itself (`["name"]`), None for any other path.
#[pyfunction]
fn own_property(path: &str) -> Option<String> {
    C::own_property(path)
}

/// "clothing", "figure", "cameras" or "props" for the arguments of an export_to_daz call and the options that go only
/// with a figure's changes, with clothing, with cameras alone, and with props; ValueError for arguments that do not go
/// together.
#[pyfunction]
fn export_kind(
    py: Python<'_>,
    arguments: &Bound<'_, PyAny>,
    figure: Vec<String>,
    clothing: Vec<String>,
    cameras: Vec<String>,
    props: Vec<String>,
) -> PyResult<&'static str> {
    let options = C::ExportOptions { figure: &figure, clothing: &clothing, cameras: &cameras, props: &props };
    ok(py, C::export_kind(&to_value(arguments)?, &options))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "calls")?;
    m.add("__doc__", "What the arguments of a Blender tool call mean (spec/SERVER.md rules B8, B14 and B23).")?;
    m.add_function(wrap_pyfunction!(split_path, &m)?)?;
    m.add_function(wrap_pyfunction!(own_property, &m)?)?;
    m.add_function(wrap_pyfunction!(export_kind, &m)?)?;
    Ok(m)
}
