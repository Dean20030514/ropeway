// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.retarget`: bone name tables of motion skeletons and figures (plan item 27).

use crate::{items, ok, type_name};
use dbb_format::retarget as T;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyTuple};
use std::collections::HashSet;

fn strings(o: &Bound<'_, PyAny>) -> PyResult<Vec<String>> {
    items(o)?.iter().map(|x| x.extract::<String>()).collect()
}

/// The str items of an iterable (others equal no bone name)
fn str_set(o: &Bound<'_, PyAny>) -> PyResult<HashSet<String>> {
    Ok(items(o)?.iter().filter_map(|x| x.cast::<PyString>().ok().map(|s| s.to_string())).collect())
}

/// A kind: a str, or "" for anything else (no table)
fn kind_of(o: &Bound<'_, PyAny>) -> String {
    o.cast::<PyString>().map(|s| s.to_string()).unwrap_or_default()
}

fn table_dict<'py>(py: Python<'py>, t: &T::Table) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (k, v) in t.items() {
        d.set_item(k, v)?;
    }
    Ok(d)
}

fn tables_dict<'py>(py: Python<'py>, list: &[(&'static str, T::Table)]) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for (k, t) in list {
        d.set_item(k, table_dict(py, t)?)?;
    }
    Ok(d)
}

fn pairs<'py>(py: Python<'py>, list: &[(&str, &str)]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, list.iter().copied())
}

fn labels<'py>(py: Python<'py>, list: &[(&str, &str)]) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    for &(k, v) in list {
        d.set_item(k, v)?;
    }
    Ok(d)
}

/// A bone name as the tables compare it: no namespace, no Mixamo prefix, no case or separators.
#[pyfunction]
fn normalize(name: &str) -> String {
    T::normalize(name)
}

/// An end bone that FBX files carry (Mixamo's HeadTop_End, LeftHandIndex4, LeftToe_End; 3ds Max's "Nub"): of no use
/// to the retargeting. Only a bone without children.
#[pyfunction]
#[pyo3(signature = (name, children=None), text_signature = "(name, children=0)")]
fn is_leaf(name: &Bound<'_, PyAny>, children: Option<&Bound<'_, PyAny>>) -> PyResult<bool> {
    if let Some(c) = children {
        if !c.eq(0)? {
            return Ok(false);
        }
    }
    Ok(T::is_leaf(&name.extract::<String>()?))
}

/// "genesis9" or "genesis38" for a figure with those bone names, else None.
#[pyfunction]
fn target_kind(names: &Bound<'_, PyAny>) -> PyResult<Option<&'static str>> {
    let have: Vec<String> = str_set(names)?.into_iter().collect();
    Ok(T::target_kind(&have))
}

/// The table that recognises the most of `names` (ties: the first in SOURCES), and how many: (kind, count).
#[pyfunction]
fn source_kind(names: &Bound<'_, PyAny>) -> PyResult<(Option<&'static str>, usize)> {
    Ok(T::source_kind(&strings(names)?))
}

/// How a motion's bones (`source_names`) map onto a figure's (`target_names`): {"source", "target", "map",
/// "unknown", "missing"}.
#[pyfunction]
#[pyo3(signature = (source_names, target_names, kind=None, leaves=None), text_signature = "(source_names, target_names, kind=None, leaves=())")]
fn bone_map<'py>(
    py: Python<'py>,
    source_names: &Bound<'py, PyAny>,
    target_names: &Bound<'py, PyAny>,
    kind: Option<&Bound<'py, PyAny>>,
    leaves: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let source = strings(source_names)?;
    let target: Vec<String> = str_set(target_names)?.into_iter().collect();
    let kind = match kind {
        Some(k) if !k.is_none() => Some(if k.is_truthy()? { k.extract::<String>()? } else { String::new() }),
        _ => None,
    };
    let leaves = match leaves {
        Some(l) => str_set(l)?,
        None => HashSet::new(),
    };
    let m = T::bone_map(&source, &target, kind.as_deref(), &leaves);
    let out = PyDict::new(py);
    out.set_item("source", m.source)?;
    out.set_item("target", m.target)?;
    let map = PyDict::new(py);
    for (s, t) in &m.map {
        map.set_item(s, t)?;
    }
    out.set_item("map", map)?;
    out.set_item("unknown", PyList::new(py, &m.unknown)?)?;
    out.set_item("missing", PyList::new(py, &m.missing)?)?;
    Ok(out)
}

/// canonical name -> (motion bone, figure bone) for the bones of `mapping` (bone_map's "map", maybe edited by the
/// user) that the retargeting places by name: the up and left directions, the hip height, the reference pose.
#[pyfunction]
fn canonical_pairs<'py>(
    py: Python<'py>,
    mapping: &Bound<'py, PyAny>,
    source_kind_: &Bound<'py, PyAny>,
    target_kind_: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyDict>> {
    let pairs: Vec<(Bound<'py, PyAny>, Bound<'py, PyAny>)> =
        items(&mapping.call_method0("items")?)?.iter().map(|p| p.extract()).collect::<PyResult<_>>()?;
    let names: Vec<(Result<String, String>, Option<Option<String>>)> = pairs
        .iter()
        .map(|(s, t)| {
            let s = s.cast::<PyString>().map(|s| s.to_string()).map_err(|_| type_name(s));
            let t = if t.is_none() { Some(None) } else { t.cast::<PyString>().ok().map(|t| Some(t.to_string())) };
            (s, t)
        })
        .collect();
    let view: Vec<(Result<&str, &str>, T::Bone)> = names
        .iter()
        .map(|(s, t)| {
            let s = s.as_deref().map_err(|e| e.as_str());
            let t = match t {
                Some(Some(t)) => T::Bone::Str(t),
                Some(None) => T::Bone::None,
                None => T::Bone::Other,
            };
            (s, t)
        })
        .collect();
    let found = ok(py, T::canonical_pairs(&view, &kind_of(source_kind_), &kind_of(target_kind_)))?;
    let out = PyDict::new(py);
    for (c, i) in found {
        let (s, t) = &pairs[i];
        out.set_item(c, (s, t))?;
    }
    Ok(out)
}

/// (Bend, Twist) bones of the figure whose Bend `mapping` drives and whose Twist it does not: the Bend's turn about
/// the limb goes to the Twist.
#[pyfunction]
fn twist_pairs(target_kind_: &Bound<'_, PyAny>, mapping: &Bound<'_, PyAny>) -> PyResult<Vec<(String, String)>> {
    let driven = str_set(&mapping.call_method0("values")?)?;
    Ok(T::twist_pairs(&kind_of(target_kind_), &driven))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "retarget")?;
    m.add("__doc__", "Bone name tables of motion skeletons and figures (plan item 27).")?;
    let t = T::tables();
    m.add("SIDES", PyTuple::new(py, T::SIDES)?)?;
    m.add("FINGERS", PyTuple::new(py, T::FINGERS)?)?;
    m.add("ESSENTIAL", PyTuple::new(py, T::ESSENTIAL)?)?;
    m.add("UP_FROM", PyTuple::new(py, T::UP_FROM)?)?;
    m.add("UP_TO", PyTuple::new(py, T::UP_TO)?)?;
    m.add("LEFT", pairs(py, &T::LEFT)?)?;
    m.add("CALIBRATED", pairs(py, &T::CALIBRATED)?)?;
    m.add("FEET", PyTuple::new(py, T::FEET)?)?;
    m.add("G38_MIDDLE", pairs(py, &T::G38_MIDDLE)?)?;
    m.add("G38_SIDE", pairs(py, &T::G38_SIDE)?)?;
    m.add("SOURCES", tables_dict(py, &t.sources)?)?;
    m.add("SOURCE_LABELS", labels(py, &T::SOURCE_LABELS)?)?;
    m.add("TARGETS", tables_dict(py, &t.targets)?)?;
    m.add("TARGET_LABELS", labels(py, &T::TARGET_LABELS)?)?;
    let fingerprints = PyDict::new(py);
    for (k, bones) in T::FINGERPRINTS {
        fingerprints.set_item(k, PyTuple::new(py, bones)?)?;
    }
    m.add("FINGERPRINTS", fingerprints)?;
    m.add("TWISTS", tables_dict(py, &t.twists)?)?;
    m.add_function(wrap_pyfunction!(normalize, &m)?)?;
    m.add_function(wrap_pyfunction!(is_leaf, &m)?)?;
    m.add_function(wrap_pyfunction!(target_kind, &m)?)?;
    m.add_function(wrap_pyfunction!(source_kind, &m)?)?;
    m.add_function(wrap_pyfunction!(bone_map, &m)?)?;
    m.add_function(wrap_pyfunction!(canonical_pairs, &m)?)?;
    m.add_function(wrap_pyfunction!(twist_pairs, &m)?)?;
    Ok(m)
}
