// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.schema`: the records of the exchange package format and their validator (format/SPEC.md).

use crate::ok;
use crate::value::{to_dict, to_value};
use dbb_format::schema as S;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};

/// A field of a record table: its type, whether it is required ("yes", "figure" or "no") and the values it may take
#[pyclass(module = "dbb_format.schema", frozen)]
pub(crate) struct Field {
    #[pyo3(get, name = "type")]
    type_: String,
    #[pyo3(get)]
    required: String,
    #[pyo3(get)]
    values: Py<PyTuple>,
}

#[pymethods]
impl Field {
    #[new]
    #[pyo3(signature = (type_, required = "yes".to_string(), values = None))]
    fn new(py: Python<'_>, type_: String, required: String, values: Option<&Bound<'_, PyAny>>) -> PyResult<Field> {
        let values = match values {
            Some(v) => PyTuple::new(py, crate::items(v)?)?.unbind(),
            None => PyTuple::empty(py).unbind(),
        };
        Ok(Field { type_, required, values })
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!(
            "Field({}, {}, {})",
            dbb_format::text::repr_str(&self.type_),
            dbb_format::text::repr_str(&self.required),
            self.values.bind(py).repr()?
        ))
    }
}

/// `RECORDS`: record name -> field name -> Field, in format/SPEC.md's order
fn records(py: Python<'_>) -> PyResult<Bound<'_, PyDict>> {
    let out = PyDict::new(py);
    for (name, fields) in S::RECORDS {
        let d = PyDict::new(py);
        for f in *fields {
            let field = Field {
                type_: f.type_.to_string(),
                required: f.required.name().to_string(),
                values: PyTuple::new(py, f.values)?.unbind(),
            };
            d.set_item(f.name, Bound::new(py, field)?)?;
        }
        out.set_item(name, d)?;
    }
    Ok(out)
}

/// Appends `found` to the caller's list
fn extend(errors: &Bound<'_, PyList>, found: Vec<String>) -> PyResult<()> {
    for e in found {
        errors.append(e)?;
    }
    Ok(())
}

/// True when a reader of version `own` accepts `version` (SPEC.md "Versions").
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

#[pyfunction]
fn check_type(
    py: Python<'_>,
    value: &Bound<'_, PyAny>,
    type_: &str,
    path: &str,
    errors: &Bound<'_, PyList>,
    strict: bool,
) -> PyResult<()> {
    let mut found = Vec::new();
    ok(py, S::check_type(&to_value(value)?, type_, path, &mut found, strict))?;
    extend(errors, found)
}

#[pyfunction]
fn check_record(
    py: Python<'_>,
    value: &Bound<'_, PyAny>,
    record: &str,
    path: &str,
    errors: &Bound<'_, PyList>,
    strict: bool,
) -> PyResult<()> {
    let mut found = Vec::new();
    ok(py, S::check_record(&to_value(value)?, record, path, &mut found, strict))?;
    extend(errors, found)
}

/// Rule 11: why `image` (MaterialValue.image) is not allowed, or None when it is.
#[pyfunction]
fn image_path_problem(image: Option<String>) -> Option<String> {
    S::image_path_problem(image.as_deref())
}

#[pyfunction]
#[pyo3(signature = (obj, strict = true, path = "object"))]
fn validate_object(py: Python<'_>, obj: &Bound<'_, PyAny>, strict: bool, path: &str) -> PyResult<Vec<String>> {
    ok(py, S::validate_object(&to_value(obj)?, strict, path))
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

/// Table checks plus rule 15 for a MailboxPresence, MailboxRequest or MailboxReply. Returns error strings.
#[pyfunction]
#[pyo3(signature = (message, record, strict = true))]
fn validate_mailbox_message(py: Python<'_>, message: &Bound<'_, PyAny>, record: &str, strict: bool) -> PyResult<Vec<String>> {
    ok(py, S::validate_mailbox_message(&to_value(message)?, record, strict))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "schema")?;
    m.add("__doc__", "Records of the exchange package format and their validator (format/SPEC.md).")?;
    for (name, value) in [
        ("FORMAT", S::FORMAT),
        ("FORMAT_VERSION", S::FORMAT_VERSION),
        ("MAILBOX_FORMAT", S::MAILBOX_FORMAT),
        ("MAILBOX_VERSION", S::MAILBOX_VERSION),
        ("TEXTURE_DIR", S::TEXTURE_DIR),
        ("CONTENT_TYPE_ROOT", S::CONTENT_TYPE_ROOT),
    ] {
        m.add(name, value)?;
    }
    let tuples: [(&str, &[&str]); 14] = [
        ("PROJECTIONS", &S::PROJECTIONS),
        ("SMOOTHING_TYPES", &S::SMOOTHING_TYPES),
        ("FACE_GROUPS", &S::FACE_GROUPS),
        ("ANIMATED_BONE_CHANNELS", &S::ANIMATED_BONE_CHANNELS),
        ("ROTATION_ORDERS", &S::ROTATION_ORDERS),
        ("LIGHT_KINDS", &S::LIGHT_KINDS),
        ("LIGHT_SHAPES", &S::LIGHT_SHAPES),
        ("ENVIRONMENT_MODES", &S::ENVIRONMENT_MODES),
        ("UPDATES", &S::UPDATES),
        ("DISPLACEMENT_FIELDS", &S::DISPLACEMENT_FIELDS),
        ("CLOTHING_FIELDS", &S::CLOTHING_FIELDS),
        ("CLOTHING_OPTIONAL", &S::CLOTHING_OPTIONAL),
        ("MAILBOX_RECORDS", &S::MAILBOX_RECORDS),
        ("BASE_TYPES", &S::BASE_TYPES),
    ];
    for (name, values) in tuples {
        m.add(name, PyTuple::new(py, values)?)?;
    }
    m.add("MAX_DETAIL_LEVEL", S::MAX_DETAIL_LEVEL)?;
    m.add("RECORDS", records(py)?)?;
    m.add("Field", py.get_type::<Field>())?;
    m.add("F", py.get_type::<Field>())?;
    // the two patterns callers match against (mailbox ids and times), as the Python module had them
    let re = py.import("re")?;
    m.add("ID_PATTERN", re.call_method1("compile", (r"^[A-Za-z0-9_.-]+$",))?)?;
    m.add("CREATED_PATTERN", re.call_method1("compile", (r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$",))?)?;
    m.add_function(wrap_pyfunction!(is_compatible, &m)?)?;
    m.add_function(wrap_pyfunction!(check_type, &m)?)?;
    m.add_function(wrap_pyfunction!(check_record, &m)?)?;
    m.add_function(wrap_pyfunction!(image_path_problem, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_object, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_manifest, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_package_data, &m)?)?;
    m.add_function(wrap_pyfunction!(validate_mailbox_message, &m)?)?;
    Ok(m)
}
