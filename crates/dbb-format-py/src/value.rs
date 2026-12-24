// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Python data to and from the crate's [`Value`] (plan item 29.2): what the record readers and the validator take
//! and give back. A Python object of another type than JSON's becomes [`Value::Other`] (a tuple keeps its items, as
//! json.dumps writes it as a list), which the validator reports where the format expects a JSON value.

use crate::arrays::Buffer;
use crate::type_name;
use dbb_format::num;
use dbb_format::value::{Arr, Dict, Other, Value};
use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};

/// A dict key as json.dumps writes it (str, int, float, bool or None)
fn key(k: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(s) = k.cast::<PyString>() {
        return Ok(s.to_str()?.to_string());
    }
    if k.is_none() {
        return Ok("null".into());
    }
    if let Ok(b) = k.cast::<PyBool>() {
        return Ok(if b.is_true() { "true" } else { "false" }.into());
    }
    if let Ok(f) = k.cast::<PyFloat>() {
        return Ok(num::repr(f.value()));
    }
    if k.cast::<PyInt>().is_ok() {
        return Ok(k.str()?.to_str()?.to_string());
    }
    Err(PyTypeError::new_err(format!("keys must be str, int, float, bool or None, not {}", type_name(k))))
}

fn other(o: &Bound<'_, PyAny>, items: Option<Vec<Value>>) -> PyResult<Value> {
    Ok(Value::Other(Box::new(Other { type_name: type_name(o), items, repr: o.repr()?.to_str()?.to_string() })))
}

/// The Value of a Python object
pub(crate) fn to_value(o: &Bound<'_, PyAny>) -> PyResult<Value> {
    if let Ok(f) = o.cast_exact::<PyFloat>() {
        return Ok(Value::Float(f.value()));
    }
    if let Ok(b) = o.cast::<Buffer>() {
        return Ok(Value::Arr(Box::new(b.get().arr().clone())));
    }
    if let Ok(s) = o.cast::<PyString>() {
        return Ok(Value::Str(s.to_str()?.to_string()));
    }
    if let Ok(l) = o.cast::<PyList>() {
        let mut out = Vec::with_capacity(l.len());
        for item in l.iter() {
            out.push(to_value(&item)?);
        }
        return Ok(Value::List(out));
    }
    if let Ok(d) = o.cast::<PyDict>() {
        let mut out = Dict(Vec::with_capacity(d.len()));
        for (k, v) in d.iter() {
            out.push(key(&k)?, to_value(&v)?);
        }
        return Ok(Value::Dict(out));
    }
    if o.is_none() {
        return Ok(Value::Null);
    }
    if let Ok(b) = o.cast::<PyBool>() {
        return Ok(Value::Bool(b.is_true()));
    }
    if let Ok(i) = o.cast::<PyInt>() {
        return match i.extract::<i64>() {
            Ok(v) => Ok(Value::Int(v)),
            Err(_) => other(o, None),
        };
    }
    if let Ok(f) = o.cast::<PyFloat>() {
        return Ok(Value::Float(f.value()));
    }
    if let Ok(t) = o.cast::<PyTuple>() {
        let items = t.iter().map(|x| to_value(&x)).collect::<PyResult<Vec<_>>>()?;
        return other(o, Some(items));
    }
    other(o, None)
}

/// A dict of str keys (the Object records of a package, id -> Object)
pub(crate) fn to_dict(o: &Bound<'_, PyAny>) -> PyResult<Dict> {
    match to_value(o)? {
        Value::Dict(d) => Ok(d),
        v => Err(PyTypeError::new_err(format!("expected a dict, got {}", v.type_name()))),
    }
}

fn floats<'py>(py: Python<'py>, xs: impl ExactSizeIterator<Item = f64>) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.map(|x| PyFloat::new(py, x)))
}

/// The lists the Python reader made of an array of an array file
pub(crate) fn arr_to_py<'py>(py: Python<'py>, a: &Arr) -> PyResult<Bound<'py, PyList>> {
    let rows: Vec<Bound<'py, PyList>> = match a {
        Arr::Vec3(v) => v.chunks_exact(3).map(|c| floats(py, c.iter().copied())).collect::<PyResult<_>>()?,
        Arr::Vec2(v) => v.chunks_exact(2).map(|c| floats(py, c.iter().map(|&x| f64::from(x)))).collect::<PyResult<_>>()?,
        Arr::Ints(v) => return PyList::new(py, v),
        Arr::Polys { sizes, corners } => {
            let mut out = Vec::with_capacity(sizes.len());
            let mut at = 0usize;
            for &n in sizes {
                let n = n as usize;
                out.push(PyList::new(py, &corners[at..at + n])?);
                at += n;
            }
            out
        }
        Arr::Weights { indices, weights } => indices
            .iter()
            .zip(weights)
            .map(|(&i, &w)| PyList::new(py, [i.into_pyobject(py)?.into_any(), PyFloat::new(py, w.into()).into_any()]))
            .collect::<PyResult<_>>()?,
        Arr::Deltas { indices, offsets } => indices
            .iter()
            .zip(offsets.chunks_exact(3))
            .map(|(&i, d)| {
                PyList::new(
                    py,
                    [
                        i.into_pyobject(py)?.into_any(),
                        PyFloat::new(py, d[0].into()).into_any(),
                        PyFloat::new(py, d[1].into()).into_any(),
                        PyFloat::new(py, d[2].into()).into_any(),
                    ],
                )
            })
            .collect::<PyResult<_>>()?,
    };
    PyList::new(py, rows)
}

/// A Value as Python data. `arr` turns an array of an array file into what the caller wants (None: the lists the
/// Python reader made; [`buffer`]: an arrays.Buffer).
pub(crate) fn to_py<'py>(
    py: Python<'py>,
    v: &Value,
    arr: Option<&dyn Fn(Python<'py>, &Arr) -> PyResult<Bound<'py, PyAny>>>,
) -> PyResult<Bound<'py, PyAny>> {
    Ok(match v {
        Value::Null => py.None().into_bound(py),
        Value::Bool(b) => PyBool::new(py, *b).to_owned().into_any(),
        Value::Int(i) => i.into_pyobject(py)?.into_any(),
        Value::Float(f) => PyFloat::new(py, *f).into_any(),
        Value::Str(s) => PyString::new(py, s).into_any(),
        Value::List(items) => {
            let out = PyList::empty(py);
            for item in items {
                out.append(to_py(py, item, arr)?)?;
            }
            out.into_any()
        }
        Value::Dict(d) => {
            let out = PyDict::new(py);
            for (k, item) in d.iter() {
                out.set_item(k, to_py(py, item, arr)?)?;
            }
            out.into_any()
        }
        Value::Arr(a) => match arr {
            Some(f) => f(py, a)?,
            None => arr_to_py(py, a)?.into_any(),
        },
        Value::Other(o) => match &o.items {
            Some(items) => {
                let items = items.iter().map(|x| to_py(py, x, arr)).collect::<PyResult<Vec<_>>>()?;
                PyTuple::new(py, items)?.into_any()
            }
            None => return Err(PyTypeError::new_err(format!("a {} cannot be given back", o.type_name))),
        },
    })
}

/// An array of an array file as an arrays.Buffer (`package.read_package(..., buffers=True)`, plan item 29.2)
pub(crate) fn buffer<'py>(py: Python<'py>, a: &Arr) -> PyResult<Bound<'py, PyAny>> {
    Ok(Bound::new(py, Buffer::new(a.clone()))?.into_any())
}

/// A record with only the fields a function reads (a missing one stays missing); anything but a dict whole
pub(crate) fn record_of(o: &Bound<'_, PyAny>, keys: &[&str]) -> PyResult<Value> {
    let Ok(d) = o.cast::<PyDict>() else { return to_value(o) };
    let mut out = Dict::new();
    for k in keys {
        if let Some(v) = d.get_item(k)? {
            out.insert(*k, to_value(&v)?);
        }
    }
    Ok(Value::Dict(out))
}
