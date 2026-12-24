// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.formula`: numbers for Blender driver expressions, and the error of Daz's formulas (spec/FORMAT.md
//! "Controls"). Their evaluation is in `sliders`, their drivers in `drivers`.

use crate::{FormulaError, float, ok};
use dbb_format::formula::num_expr;
use pyo3::prelude::*;

/// A number for a simple expression: no exponent notation, negative numbers in parentheses.
#[pyfunction]
fn num(py: Python<'_>, x: &Bound<'_, PyAny>) -> PyResult<String> {
    ok(py, num_expr(float(x)?, None))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "formula")?;
    m.add("__doc__", "Numbers for Blender driver expressions, and the error of Daz's formulas (spec/FORMAT.md \"Controls\").")?;
    m.add("FormulaError", py.get_type::<FormulaError>())?;
    m.add_function(wrap_pyfunction!(num, &m)?)?;
    Ok(m)
}
