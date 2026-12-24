// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.package`: read and write exchange packages (spec/FORMAT.md "Package layout").

use crate::ok;
use crate::value::{buffer, to_dict, to_py, to_value};
use dbb_format::package as P;
use dbb_format::value::{Dict, Value};
use pyo3::exceptions::{PyException, PyTypeError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};

/// A package that cannot be read or written; `errors` lists every problem found.
#[pyclass(extends = PyException, module = "dbb_format.package", subclass)]
pub(crate) struct PackageError {
    #[pyo3(get, set)]
    errors: Py<PyList>,
    text: String,
}

#[pymethods]
impl PackageError {
    #[new]
    #[pyo3(signature = (message, errors = None))]
    fn new(py: Python<'_>, message: String, errors: Option<&Bound<'_, PyAny>>) -> PyResult<PackageError> {
        let list = match errors {
            Some(e) => PyList::new(py, crate::items(e)?)?,
            None => PyList::empty(py),
        };
        let mut found = Vec::with_capacity(list.len());
        for e in list.iter() {
            found.push(e.str()?.to_string());
        }
        let text = P::error(message, found).to_string();
        Ok(PackageError { errors: list.unbind(), text })
    }

    fn __str__(&self) -> String {
        self.text.clone()
    }
}

/// The PackageError of a crate error
pub(crate) fn package_error(py: Python<'_>, message: String, errors: Vec<String>) -> PyErr {
    let made = || -> PyResult<PyErr> {
        let e = py.get_type::<PackageError>().call1((message.clone(), PyList::new(py, &errors)?))?;
        Ok(PyErr::from_value(e))
    };
    made().unwrap_or_else(|e| e)
}

#[pyclass(module = "dbb_format.package")]
pub(crate) struct Package {
    #[pyo3(get, set)]
    manifest: Py<PyAny>,
    #[pyo3(get, set)]
    objects: Py<PyAny>,
}

#[pymethods]
impl Package {
    #[new]
    fn new(manifest: Py<PyAny>, objects: Py<PyAny>) -> Package {
        Package { manifest, objects }
    }

    /// Objects in manifest order.
    fn object_list<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        let objects = self.objects.bind(py);
        let out = PyList::empty(py);
        for e in crate::items(&self.manifest.bind(py).get_item("objects")?)? {
            out.append(objects.get_item(e.get_item("id")?)?)?;
        }
        Ok(out)
    }
}

fn fspath(o: &Bound<'_, PyAny>) -> PyResult<String> {
    o.py().import("os")?.call_method1("fspath", (o,))?.extract()
}

/// Absolute OS path of a MaterialValue.image: package-relative paths (rule 11) are joined to `folder`.
#[pyfunction]
fn resolve_image(folder: &Bound<'_, PyAny>, image: Option<String>) -> PyResult<Option<String>> {
    match image {
        None => Ok(None),
        Some(image) => Ok(Some(P::resolve_image(&fspath(folder)?, &image))),
    }
}

#[pyfunction]
fn utc_now() -> String {
    P::utc_now()
}

/// A Manifest record. `objects` are Object records (entries are derived) or ObjectEntry records.
#[pyfunction]
#[pyo3(signature = (direction, app, app_version, plugin_version, objects = None, assets = None, created = None),
    text_signature = "(direction, app, app_version, plugin_version, objects=(), assets=(), created=None)")]
#[allow(clippy::too_many_arguments)]
fn new_manifest<'py>(
    py: Python<'py>,
    direction: &Bound<'py, PyAny>,
    app: &Bound<'py, PyAny>,
    app_version: &Bound<'py, PyAny>,
    plugin_version: &Bound<'py, PyAny>,
    objects: Option<&Bound<'py, PyAny>>,
    assets: Option<&Bound<'py, PyAny>>,
    created: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let mut entries = Vec::new();
    if let Some(objects) = objects {
        for obj in crate::items(objects)? {
            let field = |k: &str| -> PyResult<Value> { to_value(&obj.get_item(k)?) };
            entries.push([field("id")?, field("type")?, field("label")?]);
        }
    }
    let assets = match assets {
        Some(a) => crate::items(a)?,
        None => Vec::new(),
    };
    // the assets as given (the old code kept the same objects in the manifest)
    let created = created.map(to_value).transpose()?;
    let m = P::new_manifest(to_value(direction)?, to_value(app)?, to_value(app_version)?, to_value(plugin_version)?,
                            entries, Vec::new(), created);
    let out = to_py(py, &m, None)?;
    out.set_item("assets", PyList::new(py, assets)?)?;
    Ok(out)
}

/// The crate result, a crate PackageError as the Python one
pub(crate) fn pk<T>(py: Python<'_>, r: dbb_format::Result<T>) -> PyResult<T> {
    match r {
        Err(dbb_format::Error::Package { message, errors }) => Err(package_error(py, message, errors)),
        r => ok(py, r),
    }
}

#[pyfunction]
fn load_json<'py>(py: Python<'py>, path: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let v = pk(py, P::load_json(&fspath(path)?))?;
    to_py(py, &v, None)
}

#[pyfunction]
#[pyo3(signature = (data, path, pretty = false))]
fn dump_json(py: Python<'_>, data: &Bound<'_, PyAny>, path: &Bound<'_, PyAny>, pretty: bool) -> PyResult<()> {
    let path = path.extract::<String>().map_err(|_| PyTypeError::new_err(format!(
        "unsupported operand type(s) for +: '{}' and 'str'", crate::type_name(path))))?;
    pk(py, P::dump_json(&to_value(data)?, &path, pretty))
}

#[pyfunction]
fn write_bytes(py: Python<'_>, data: &Bound<'_, PyAny>, path: &Bound<'_, PyAny>) -> PyResult<()> {
    let path = path.extract::<String>().map_err(|_| PyTypeError::new_err(format!(
        "unsupported operand type(s) for +: '{}' and 'str'", crate::type_name(path))))?;
    pk(py, P::write_bytes(&crate::bytes_of(data)?, &path))
}

/// Validate, then write `manifest` and the Object records (dict id -> Object or list) into `folder`. Nothing is
/// written when validation fails.
#[pyfunction]
#[pyo3(signature = (folder, manifest, objects, strict = true))]
fn write_package(py: Python<'_>, folder: &Bound<'_, PyAny>, manifest: &Bound<'_, PyAny>, objects: &Bound<'_, PyAny>, strict: bool) -> PyResult<()> {
    let objects = if objects.cast::<PyList>().is_ok() || objects.cast::<PyTuple>().is_ok() {
        let d = PyDict::new(py);
        for o in crate::items(objects)? {
            d.set_item(o.get_item("id")?, o)?;
        }
        to_dict(d.as_any())?
    } else {
        to_dict(objects)?
    };
    pk(py, P::write_package(&fspath(folder)?, &to_value(manifest)?, objects, strict))
}

/// The Object `object_id` of the package in `folder` with its arrays in place (spec/FORMAT.md "Array files"), not
/// validated. Problems with its array file go into `errors` (a list), or raise PackageError when it is None. With
/// `buffers` its arrays are arrays.Buffer (as read_package's).
#[pyfunction]
#[pyo3(signature = (folder, object_id, errors = None, strict = false, buffers = false))]
fn read_object<'py>(
    py: Python<'py>,
    folder: &Bound<'py, PyAny>,
    object_id: &str,
    errors: Option<&Bound<'py, PyList>>,
    strict: bool,
    buffers: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let folder = fspath(folder)?;
    let v = match errors {
        Some(list) => {
            let mut found = Vec::new();
            let v = pk(py, P::read_object(&folder, object_id, Some(&mut found), strict))?;
            for e in found {
                list.append(e)?;
            }
            v
        }
        None => pk(py, P::read_object(&folder, object_id, None, strict))?,
    };
    to_py(py, &v, if buffers { Some(&buffer) } else { None })
}

fn objects_to_py<'py>(py: Python<'py>, objects: &Dict, buffers: bool) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    for (id, obj) in objects.iter() {
        // an array of an array file: arrays.Buffer with `buffers`, else lists
        out.set_item(id, to_py(py, obj, if buffers { Some(&buffer) } else { None })?)?;
    }
    Ok(out)
}

/// Read and validate a package. Unknown fields are allowed unless `strict`. With `buffers` the arrays of the array
/// files are arrays.Buffer: they read as the lists given without it, and the arrays functions make Blender's buffers
/// of them whole (plan item 29.2).
#[pyfunction]
#[pyo3(signature = (folder, strict = false, buffers = false))]
fn read_package(py: Python<'_>, folder: &Bound<'_, PyAny>, strict: bool, buffers: bool) -> PyResult<Package> {
    let p = pk(py, P::read_package(&fspath(folder)?, strict))?;
    Ok(Package { manifest: to_py(py, &p.manifest, None)?.unbind(), objects: objects_to_py(py, &p.objects, buffers)?.into_any().unbind() })
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "package")?;
    m.add("__doc__", "Read and write exchange packages (spec/FORMAT.md \"Package layout\").")?;
    m.add("PackageError", py.get_type::<PackageError>())?;
    m.add("Package", py.get_type::<Package>())?;
    m.add_function(wrap_pyfunction!(resolve_image, &m)?)?;
    m.add_function(wrap_pyfunction!(utc_now, &m)?)?;
    m.add_function(wrap_pyfunction!(new_manifest, &m)?)?;
    m.add_function(wrap_pyfunction!(load_json, &m)?)?;
    m.add_function(wrap_pyfunction!(dump_json, &m)?)?;
    m.add_function(wrap_pyfunction!(write_bytes, &m)?)?;
    m.add_function(wrap_pyfunction!(write_package, &m)?)?;
    m.add_function(wrap_pyfunction!(read_object, &m)?)?;
    m.add_function(wrap_pyfunction!(read_package, &m)?)?;
    Ok(m)
}
