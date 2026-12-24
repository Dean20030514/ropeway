// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.lights`: Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender lights,
//! world and exposure that light a scene as much. Records are read as JSON values ([`value`]): a float that is not
//! finite cannot be one (ValueError), where the Python version computed with it.

use crate::{float_tuple, items, num, ok, py_num, type_name};
use dbb_format::lights as L;
use dbb_format::num::Num;
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple};
use serde_json::{Map, Number, Value};

fn finite(f: f64) -> PyResult<Value> {
    Number::from_f64(f)
        .map(Value::Number)
        .ok_or_else(|| PyValueError::new_err(format!("lights: a record holds {f}, not a finite number")))
}

/// A record (or a value in it) as JSON: dicts (str keys), lists and tuples, str, int, float, bool, None
pub(crate) fn value(o: &Bound<'_, PyAny>) -> PyResult<Value> {
    if o.is_none() {
        return Ok(Value::Null);
    }
    if let Ok(b) = o.cast::<PyBool>() {
        return Ok(Value::Bool(b.is_true()));
    }
    if let Ok(i) = o.cast::<PyInt>() {
        return match i.extract::<i64>() {
            Ok(v) => Ok(Value::from(v)),
            Err(_) => finite(i.extract::<f64>()?),
        };
    }
    if let Ok(f) = o.cast::<PyFloat>() {
        return finite(f.value());
    }
    if let Ok(s) = o.cast::<PyString>() {
        return Ok(Value::String(s.to_cow()?.into_owned()));
    }
    if let Ok(d) = o.cast::<PyDict>() {
        let mut m = Map::new();
        for (k, v) in d.iter() {
            // a key that is not a str is never looked up
            if let Ok(k) = k.cast::<PyString>() {
                m.insert(k.to_string(), value(&v)?);
            }
        }
        return Ok(Value::Object(m));
    }
    if o.cast::<PyList>().is_ok() || o.cast::<PyTuple>().is_ok() {
        return Ok(Value::Array(items(o)?.iter().map(value).collect::<PyResult<_>>()?));
    }
    if o.hasattr("__index__")? || o.hasattr("__float__")? {
        return match num(o)? {
            Num::Int(i) => Ok(Value::from(i)),
            Num::Float(f) => finite(f),
        };
    }
    if o.hasattr("keys")? {
        let mut m = Map::new();
        for k in items(&o.call_method0("keys")?)? {
            if let Ok(s) = k.cast::<PyString>() {
                m.insert(s.to_string(), value(&o.get_item(&k)?)?);
            }
        }
        return Ok(Value::Object(m));
    }
    if o.hasattr("__iter__")? {
        return Ok(Value::Array(items(o)?.iter().map(value).collect::<PyResult<_>>()?));
    }
    Err(PyTypeError::new_err(format!("lights: a record cannot hold a '{}'", type_name(o))))
}

/// A JSON value back in Python
fn py_value<'py>(py: Python<'py>, v: &Value) -> PyResult<Bound<'py, PyAny>> {
    Ok(match v {
        Value::Null => py.None().into_bound(py),
        Value::Bool(b) => PyBool::new(py, *b).to_owned().into_any(),
        Value::Number(n) => match n.as_i64() {
            Some(i) => i.into_pyobject(py)?.into_any(),
            None => PyFloat::new(py, n.as_f64().unwrap_or(f64::NAN)).into_any(),
        },
        Value::String(s) => PyString::new(py, s).into_any(),
        Value::Array(a) => PyList::new(py, a.iter().map(|x| py_value(py, x)).collect::<PyResult<Vec<_>>>()?)?.into_any(),
        Value::Object(m) => {
            let d = PyDict::new(py);
            for (k, x) in m {
                d.set_item(k, py_value(py, x)?)?;
            }
            d.into_any()
        }
    })
}

fn py_out<'py>(py: Python<'py>, o: &L::Out) -> PyResult<Bound<'py, PyAny>> {
    Ok(match o {
        L::Out::None => py.None().into_bound(py),
        L::Out::Bool(b) => PyBool::new(py, *b).to_owned().into_any(),
        L::Out::F(f) => PyFloat::new(py, *f).into_any(),
        L::Out::N(n) => py_num(py, *n),
        L::Out::Floats(v) => PyList::new(py, v)?.into_any(),
        L::Out::Str(s) => PyString::new(py, s).into_any(),
        L::Out::Val(v) => py_value(py, v)?,
    })
}

fn py_dict<'py>(py: Python<'py>, d: &L::Dict) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    for (k, v) in &d.0 {
        out.set_item(k, py_out(py, v)?)?;
    }
    Ok(out)
}

fn floats_list<'py>(py: Python<'py>, v: &[f64]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, v)
}

/// The Blender light for a Light record (see the crate's `blender_light`).
#[pyfunction]
fn blender_light<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    py_dict(py, &ok(py, L::blender_light(&value(light)?))?)
}

/// The factor on Cycles' IES output that gives a point light with an IES profile Iray's brightness.
#[pyfunction]
fn ies_scale(py: Python<'_>, text: &str, light: &Bound<'_, PyAny>) -> PyResult<Option<f64>> {
    ok(py, L::ies_scale(text, &value(light)?))
}

/// (sky, sun) per channel at a sun elevation (degrees): SKY_TABLE, linear between its rows, held beyond them.
#[pyfunction]
fn sky_ratios<'py>(py: Python<'py>, elevation: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (a, b) = L::sky_ratios(num(elevation)?);
    PyTuple::new(py, [floats_list(py, &a)?, floats_list(py, &b)?])
}

/// The importer's world for a SunSky record.
#[pyfunction]
fn sky_world<'py>(py: Python<'py>, sky: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    py_dict(py, &ok(py, L::sky_world(&value(sky)?))?)
}

/// The rotation (XYZ Euler, radians) of a Vector Mapping node between the world's direction and an equirectangular
/// Environment Texture in Blender, for an Environment record.
#[pyfunction]
fn dome_mapping<'py>(py: Python<'py>, env: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    floats_list(py, &ok(py, L::dome_mapping(&value(env)?))?)
}

/// The direction towards the sun (Daz space, unit) for a SunSky record.
#[pyfunction]
fn sun_direction<'py>(py: Python<'py>, sky: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    crate::num_list(py, &ok(py, L::sun_direction(&value(sky)?))?)
}

/// Blender's view exposure (stops) for a ToneMapping record.
#[pyfunction]
fn exposure(py: Python<'_>, tm: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, L::exposure(&value(tm)?))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "lights")?;
    m.add("__doc__", "Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender lights, world and exposure that light a scene as much (plan item 19.2).")?;
    let power = PyDict::new(py);
    for (k, v) in L::SPOT_SHAPE_POWER {
        power.set_item(k, v)?;
    }
    m.add("EMISSION_CD", L::EMISSION_CD)?;
    let units = PyDict::new(py);
    for (k, v) in L::EMISSION_UNITS {
        units.set_item(k, v)?;
    }
    let _table = L::SKY_TABLE
        .iter()
        .map(|(e, sky, sun)| PyTuple::new(py, [PyFloat::new(py, *e).into_any(), float_tuple(py, sky)?.into_any(), float_tuple(py, sun)?.into_any()]))
        .collect::<PyResult<Vec<_>>>()?;
    m.add_function(wrap_pyfunction!(blender_light, &m)?)?;
    m.add_function(wrap_pyfunction!(ies_scale, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_ratios, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_world, &m)?)?;
    m.add_function(wrap_pyfunction!(dome_mapping, &m)?)?;
    m.add_function(wrap_pyfunction!(sun_direction, &m)?)?;
    m.add_function(wrap_pyfunction!(exposure, &m)?)?;
    Ok(m)
}
