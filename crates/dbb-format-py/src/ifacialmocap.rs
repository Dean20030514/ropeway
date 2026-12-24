// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.ifacialmocap` (plan item 29.3): iFacialMocap live frames as ARKit name values (spec/FORMAT.md "ARKit
//! names").

use crate::ok;
use dbb_format::ifacialmocap as I;
use pyo3::prelude::*;
use pyo3::types::{PyByteArray, PyBytes, PyDict, PyList};

/// 1/RATE-second slots of `count` frames read together at `now` seconds: the last at the slot nearest `now`, the
/// others one slot apart before it (they waited in the socket), each after `previous` (the last slot given; None
/// before the first).
#[pyfunction]
fn slots(py: Python<'_>, previous: Option<i64>, count: i64, now: f64) -> PyResult<Vec<i64>> {
    ok(py, I::slots(previous, count, now))
}

/// {"names": {ARKit name: value 0..1}, "head": [rot x, y, z, pos x, y, z] or None, "eyes": eye entries present,
/// "unknown": [entries naming no ARKit name], "bad": [entries that could not be read]} of one frame (bytes or text).
/// Values outside 0..100 are clamped.
#[pyfunction]
fn parse_frame<'py>(py: Python<'py>, data: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let text = if data.is_instance_of::<PyBytes>() || data.is_instance_of::<PyByteArray>() {
        data.call_method1("decode", ("utf-8", "replace"))?
    } else {
        data.clone()
    };
    let f = I::parse_frame(text.extract::<&str>()?);
    let names = PyDict::new(py);
    for (n, v) in &f.names {
        names.set_item(n, v)?;
    }
    let out = PyDict::new(py);
    out.set_item("names", names)?;
    out.set_item("head", f.head)?;
    out.set_item("eyes", f.eyes)?;
    out.set_item("unknown", PyList::new(py, &f.unknown)?)?;
    out.set_item("bad", PyList::new(py, &f.bad)?)?;
    Ok(out)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "ifacialmocap")?;
    m.add("__doc__", "iFacialMocap live frames as ARKit name values (plan item 9.3c; spec/FORMAT.md \"ARKit names\").")?;
    m.add("PORT", I::PORT)?;
    m.add("RATE", I::RATE)?;
    m.add("TOKEN", I::TOKEN)?;
    m.add("START", I::START)?;
    m.add("TCP_END", I::TCP_END)?;
    m.add("MAX_DATAGRAM", I::MAX_DATAGRAM)?;
    m.add_function(wrap_pyfunction!(slots, &m)?)?;
    m.add_function(wrap_pyfunction!(parse_frame, &m)?)?;
    Ok(m)
}
