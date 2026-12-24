// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.schema`: the records of the exchange package format and their validator (spec/FORMAT.md).

use crate::ok;
use crate::value::{to_dict, to_value};
use dbb_format::schema as S;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

/// True when a reader of version `own` accepts `version` (FORMAT.md "Versions").
#[pyfunction]
// the shown default is FORMAT_VERSION; tests/test_core.py checks the two agree
#[pyo3(signature = (version, own = S::FORMAT_VERSION.to_string()), text_signature = "(version, own='0.12')")]
fn is_compatible(version: &Bound<'_, PyAny>, own: String) -> PyResult<bool> {
    if S::version_numbers(&own).is_none() {
        return Err(PyValueError::new_err(format!("not a version: {}", dbb_format::text::repr_str(&own))));
    }
    let version = version.extract::<String>().ok();
    Ok(S::is_compatible(version.as_deref(), &own))
}

/// Table checks plus the rules that need only the manifest.
#[pyfunction]
#[pyo3(signature = (manifest, strict = true))]
fn validate_manifest(py: Python<'_>, manifest: &Bound<'_, PyAny>, strict: bool) -> PyResult<Vec<String>> {
    ok(py, S::validate_manifest(&to_value(manifest)?, strict))
}

/// Validate a manifest and its Object records (id -> Object). Returns the error strings.
#[pyfunction]
#[pyo3(signature = (manifest, objects, strict = true))]
fn validate_package_data(py: Python<'_>, manifest: &Bound<'_, PyAny>, objects: &Bound<'_, PyAny>, strict: bool) -> PyResult<Vec<String>> {
    ok(py, S::validate_package_data(&to_value(manifest)?, &to_dict(objects)?, strict))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "schema")?;
    m.add("__doc__", "Records of the exchange package format and their validator (spec/FORMAT.md).")?;
    m.add("FORMAT", S::FORMAT)?;
    m.add("FORMAT_VERSION", S::FORMAT_VERSION)?;
    m.add("PROJECTIONS", PyTuple::new(py, S::PROJECTIONS)?)?;
    m.add("SMOOTHING_TYPES", PyTuple::new(py, S::SMOOTHING_TYPES)?)?;
    m.add_function(wrap_pyfunction!(is_compatible, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_manifest, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_package_data, &m)?)?;
    Ok(m)
}
