// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.lights`: Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender lights,
//! world and exposure that light a scene as much. Records are read as JSON values ([`value`]): a float that is not
//! finite cannot be one (ValueError), where the Python version computed with it.

use crate::{at, float, float_tuple, items, matrix_list, num, ok, py_num, rows, type_name};
use dbb_format::lights as L;
use dbb_format::num::Num;
use pyo3::exceptions::{PyKeyError, PyTypeError, PyValueError};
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

#[pyfunction]
fn luminance(rgb: &Bound<'_, PyAny>) -> PyResult<f64> {
    Ok(L::luminance([num(&at(rgb, 0)?)?, num(&at(rgb, 1)?)?, num(&at(rgb, 2)?)?]))
}

/// A light's `color` (linear, as the package holds Daz's 8-bit colours), never negative.
#[pyfunction]
fn linear_color<'py>(py: Python<'py>, color: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    floats_list(py, &ok(py, L::linear_color(&value(color)?))?)
}

/// A black body's colour at `kelvin` in linear Rec.709, luminance 1.
#[pyfunction]
fn temperature_rgb<'py>(py: Python<'py>, kelvin: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    floats_list(py, &ok(py, L::temperature_rgb(float(kelvin)?))?)
}

/// The colour a Light record shines with (linear, luminance 1).
#[pyfunction]
fn light_rgb<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    floats_list(py, &ok(py, L::light_rgb(&value(light)?))?)
}

/// Lumen a photometric Light record emits as Iray counts them, or a non-photometric spot light's equivalent; None
/// for other non-photometric lights.
#[pyfunction]
fn flux<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(match ok(py, L::flux(&value(light)?))? {
        Some(n) => py_num(py, n),
        None => py.None().into_bound(py),
    })
}

/// A non-photometric light's Intensity x Intensity Scale (candela on its axis; a distant light's lux).
#[pyfunction]
fn candela<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, ok(py, L::candela(&value(light)?))?))
}

/// cos of a spot light's half spread (at least 0.05 degrees).
#[pyfunction]
fn spot_cos(py: Python<'_>, light: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, L::spot_cos(&value(light)?))
}

/// A spot light's intensity at `angle` degrees from its axis over its intensity on the axis.
#[pyfunction]
fn spot_profile(py: Python<'_>, light: &Bound<'_, PyAny>, angle: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, L::spot_profile(&value(light)?, num(angle)?))
}

/// The exponent of a spot light's falloff: its Beam Exponent, or SPOT_PLAIN_EXPONENT when not photometric.
#[pyfunction]
fn spot_exponent<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    py_value(py, &ok(py, L::spot_exponent(&value(light)?))?)
}

/// The Blender light for a Light record (see the crate's `blender_light`).
#[pyfunction]
fn blender_light<'py>(py: Python<'py>, light: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    py_dict(py, &ok(py, L::blender_light(&value(light)?))?)
}

/// Lumen of an IES (LM-63) profile's text; None when the text cannot be read or is not type C.
#[pyfunction]
fn ies_flux(py: Python<'_>, text: &str) -> PyResult<Option<f64>> {
    ok(py, L::ies_flux(text))
}

/// The factor on Cycles' IES output that gives a point light with an IES profile Iray's brightness.
#[pyfunction]
fn ies_scale(py: Python<'_>, text: &str, light: &Bound<'_, PyAny>) -> PyResult<Option<f64>> {
    ok(py, L::ies_scale(text, &value(light)?))
}

/// Blender's sky sun_rotation for a sun towards Blender's (x, y, ...).
#[pyfunction]
fn sky_rotation(x: &Bound<'_, PyAny>, y: &Bound<'_, PyAny>) -> PyResult<f64> {
    Ok(L::sky_rotation(float(x)?, float(y)?))
}

/// Blender's sky strength for a SunSky record: SKY_K, scaled by Daz's SS Multiplier.
#[pyfunction]
fn sky_strength(py: Python<'_>, sky: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, L::sky_strength(&value(sky)?))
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

#[pyfunction]
#[pyo3(name = "_rot")]
fn rot<'py>(py: Python<'py>, axis: &Bound<'py, PyAny>, degrees: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let d = num(degrees)?;
    let index = match axis.extract::<String>().as_deref() {
        Ok("x") => 0,
        Ok("y") => 1,
        Ok("z") => 2,
        _ => return Err(PyKeyError::new_err(axis.clone().unbind())),
    };
    matrix_list(py, &ok(py, L::rot(index, d))?)
}

#[pyfunction]
#[pyo3(name = "_mul")]
fn mul<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &L::mul(&rows::<3, 3>(a)?, &rows::<3, 3>(b)?))
}

/// M (Daz space): a view direction d sees the map where its own direction is M d.
#[pyfunction]
fn dome_matrix<'py>(py: Python<'py>, env: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &ok(py, L::dome_matrix(&value(env)?))?)
}

/// Blender's XYZ Euler angles (radians) of a rotation matrix (m = Rz Ry Rx).
#[pyfunction]
fn euler_xyz<'py>(py: Python<'py>, m: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    floats_list(py, &ok(py, L::euler_xyz(&rows::<3, 3>(m)?))?)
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

/// Pixel value per unit of radiance (Blender's world strength 1) that Iray's tone mapper gives, before its curve.
#[pyfunction]
fn exposure_scale<'py>(py: Python<'py>, tm: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, ok(py, L::exposure_scale(&value(tm)?))?))
}

/// Blender's view exposure (stops) for a ToneMapping record.
#[pyfunction]
fn exposure(py: Python<'_>, tm: &Bound<'_, PyAny>) -> PyResult<f64> {
    ok(py, L::exposure(&value(tm)?))
}

/// (strength, per_area) of Iray Uber's Luminance `value` in `units`: Blender's emission strength, to be divided by
/// the surface's area in m^2 when per_area; None for units Daz does not have.
#[pyfunction]
#[pyo3(signature = (units, value, efficacy=None), text_signature = "(units, value, efficacy=15.0)")]
fn emission_strength<'py>(
    py: Python<'py>,
    units: &Bound<'py, PyAny>,
    value: &Bound<'py, PyAny>,
    efficacy: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyTuple>> {
    let units = units.cast::<PyString>().ok().map(|s| s.to_string());
    let known = units.as_deref().is_some_and(|u| u == "lm" || u == "W" || L::EMISSION_UNITS.iter().any(|(k, _)| *k == u));
    let (strength, per_area) = if known {
        let efficacy = match (units.as_deref(), efficacy) {
            (Some("W"), Some(e)) => num(e)?,
            _ => Num::Float(15.0),
        };
        L::emission_strength(units.as_deref(), num(value)?, efficacy)
    } else {
        (None, false)
    };
    let strength = match strength {
        Some(n) => py_num(py, n),
        None => py.None().into_bound(py),
    };
    PyTuple::new(py, [strength, PyBool::new(py, per_area).to_owned().into_any()])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "lights")?;
    m.add("__doc__", "Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender lights, world and exposure that light a scene as much (plan item 19.2).")?;
    m.add("LUX", L::LUX)?;
    m.add("POINT_FLUX", L::POINT_FLUX)?;
    m.add("SPOT_PLAIN", L::SPOT_PLAIN)?;
    m.add("SPOT_PLAIN_EXPONENT", L::SPOT_PLAIN_EXPONENT)?;
    m.add("PLAIN_AREA", L::PLAIN_AREA)?;
    let power = PyDict::new(py);
    for (k, v) in L::SPOT_SHAPE_POWER {
        power.set_item(k, v)?;
    }
    m.add("SPOT_SHAPE_POWER", power)?;
    m.add("EMISSION_CD", L::EMISSION_CD)?;
    let units = PyDict::new(py);
    for (k, v) in L::EMISSION_UNITS {
        units.set_item(k, v)?;
    }
    m.add("EMISSION_UNITS", units)?;
    m.add("TONE_ISO", L::TONE_ISO)?;
    m.add("TONE_ISO0", L::TONE_ISO0)?;
    m.add("TONE_OFF", L::TONE_OFF)?;
    m.add("IES_K", L::IES_K)?;
    m.add("SKY_K", L::SKY_K)?;
    m.add("SKY_MULTIPLIER", L::SKY_MULTIPLIER)?;
    let table = L::SKY_TABLE
        .iter()
        .map(|(e, sky, sun)| PyTuple::new(py, [PyFloat::new(py, *e).into_any(), float_tuple(py, sky)?.into_any(), float_tuple(py, sun)?.into_any()]))
        .collect::<PyResult<Vec<_>>>()?;
    m.add("SKY_TABLE", PyTuple::new(py, table)?)?;
    m.add("_C", PyList::new(py, L::C.iter().map(|r| PyList::new(py, r)).collect::<PyResult<Vec<_>>>()?)?)?;
    m.add("_CT", PyList::new(py, L::CT.iter().map(|r| PyList::new(py, r)).collect::<PyResult<Vec<_>>>()?)?)?;
    m.add_function(wrap_pyfunction!(luminance, &m)?)?;
    m.add_function(wrap_pyfunction!(linear_color, &m)?)?;
    m.add_function(wrap_pyfunction!(temperature_rgb, &m)?)?;
    m.add_function(wrap_pyfunction!(light_rgb, &m)?)?;
    m.add_function(wrap_pyfunction!(flux, &m)?)?;
    m.add_function(wrap_pyfunction!(candela, &m)?)?;
    m.add_function(wrap_pyfunction!(spot_cos, &m)?)?;
    m.add_function(wrap_pyfunction!(spot_profile, &m)?)?;
    m.add_function(wrap_pyfunction!(spot_exponent, &m)?)?;
    m.add_function(wrap_pyfunction!(blender_light, &m)?)?;
    m.add_function(wrap_pyfunction!(ies_flux, &m)?)?;
    m.add_function(wrap_pyfunction!(ies_scale, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_rotation, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_strength, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_ratios, &m)?)?;
    m.add_function(wrap_pyfunction!(sky_world, &m)?)?;
    m.add_function(wrap_pyfunction!(rot, &m)?)?;
    m.add_function(wrap_pyfunction!(mul, &m)?)?;
    m.add_function(wrap_pyfunction!(dome_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(euler_xyz, &m)?)?;
    m.add_function(wrap_pyfunction!(dome_mapping, &m)?)?;
    m.add_function(wrap_pyfunction!(sun_direction, &m)?)?;
    m.add_function(wrap_pyfunction!(exposure_scale, &m)?)?;
    m.add_function(wrap_pyfunction!(exposure, &m)?)?;
    m.add_function(wrap_pyfunction!(emission_strength, &m)?)?;
    Ok(m)
}
