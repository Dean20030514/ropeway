// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.formula`: Daz ERC formulas, their evaluation and Blender driver expressions (spec/FORMAT.md
//! "Controls"). The caller's ids (any hashable, as its dicts key them) are interned; its records are read field by
//! field, an error reading one raised where the Python version used the field; callbacks are called with the objects
//! the Python version passed (the caller's own source records, `{"slider": id}`, `{"control": id}`).

use crate::{FormulaError, at, err, float, items, num, py_num, unpack};
use dbb_format::Error;
use dbb_format::formula::{self as F, FErr, FNode, Id, Input, Interp, Names, Op, Source};
use dbb_format::num::Num;
use pyo3::exceptions::{
    PyIndexError, PyKeyError, PyOverflowError, PyValueError, PyZeroDivisionError,
};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFloat, PyList, PyString, PyTuple};
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

/// A Python error as the crate keeps it in a field (its type and message)
fn to_error(py: Python<'_>, e: PyErr) -> Error {
    let v = e.value(py);
    let msg = v.str().map(|s| s.to_string()).unwrap_or_default();
    if e.is_instance_of::<PyKeyError>(py) {
        let arg = v.getattr("args").and_then(|a| a.get_item(0)).and_then(|a| a.str()).map(|s| s.to_string());
        Error::Key(arg.unwrap_or(msg))
    } else if e.is_instance_of::<FormulaError>(py) {
        Error::Formula(msg)
    } else if e.is_instance_of::<PyValueError>(py) {
        Error::Value(msg)
    } else if e.is_instance_of::<PyIndexError>(py) {
        Error::Index(msg)
    } else if e.is_instance_of::<PyZeroDivisionError>(py) {
        Error::ZeroDivision(msg)
    } else if e.is_instance_of::<PyOverflowError>(py) {
        Error::Overflow(msg)
    } else {
        Error::Type(msg)
    }
}

/// What one call works with: the interned ids, the caller's source and input records by index, and the error a
/// callback raised
struct State<'py> {
    py: Python<'py>,
    objs: RefCell<Vec<Bound<'py, PyAny>>>,
    index: Bound<'py, PyDict>,
    sources: RefCell<Vec<Bound<'py, PyAny>>>,
    inputs: RefCell<Vec<Bound<'py, PyAny>>>,
    raised: RefCell<Option<PyErr>>,
}

impl<'py> State<'py> {
    fn new(py: Python<'py>) -> State<'py> {
        State {
            py,
            objs: RefCell::new(Vec::new()),
            index: PyDict::new(py),
            sources: RefCell::new(Vec::new()),
            inputs: RefCell::new(Vec::new()),
            raised: RefCell::new(None),
        }
    }

    /// The id of a key (equal keys, as a dict sees them, share one)
    fn intern(&self, o: &Bound<'py, PyAny>) -> PyResult<Id> {
        if let Some(i) = self.index.get_item(o)? {
            return i.extract();
        }
        let mut objs = self.objs.borrow_mut();
        let id = objs.len();
        self.index.set_item(o, id)?;
        objs.push(o.clone());
        Ok(id)
    }

    fn obj(&self, id: Id) -> Bound<'py, PyAny> {
        self.objs.borrow()[id].clone()
    }

    /// Keep a Python error to raise once the crate returns
    fn keep(&self, e: PyErr) -> FErr {
        *self.raised.borrow_mut() = Some(e);
        FErr::Callback
    }

    fn raise(&self, e: FErr) -> PyErr {
        match e {
            FErr::E(e) => err(self.py, e),
            FErr::Key(id) => PyKeyError::new_err(self.obj(id).unbind()),
            FErr::Callback => self.raised.borrow_mut().take().unwrap_or_else(|| PyValueError::new_err("formula: lost error")),
        }
    }

    fn done<T>(&self, r: F::FResult<T>) -> PyResult<T> {
        r.map_err(|e| self.raise(e))
    }

    fn f<T>(&self, r: PyResult<T>) -> F::F<T> {
        r.map_err(|e| to_error(self.py, e))
    }

    fn source(&self, s: &Bound<'py, PyAny>) -> PyResult<Source> {
        if s.contains("control")? {
            return Ok(Source::Control(self.intern(&s.get_item("control")?)?));
        }
        let mut v = self.sources.borrow_mut();
        v.push(s.clone());
        Ok(Source::Other(v.len() - 1))
    }

    fn input(&self, o: &Bound<'py, PyAny>) -> Input {
        let origin = {
            let mut v = self.inputs.borrow_mut();
            v.push(o.clone());
            v.len() - 1
        };
        Input {
            origin: Some(origin),
            op: self.f(o.get_item("op").and_then(|x| op_of(&x))),
            source: self.f(o.get_item("source").and_then(|s| self.source(&s))),
            scalar: self.f(o.get_item("scalar").and_then(|x| num(&x))),
            addend: self.f(o.get_item("addend").and_then(|x| num(&x))),
            keys: self.f(o.get_item("keys")).and_then(|k| self.keys(&k)),
            interpolation: self.f(o.get_item("interpolation").and_then(|x| interp_of(&x))),
        }
    }

    fn inputs(&self, o: &Bound<'py, PyAny>) -> F::F<Vec<Input>> {
        let list = self.f(o.get_item("inputs").and_then(|l| items(&l)))?;
        Ok(list.iter().map(|i| self.input(i)).collect())
    }

    /// A spline's keys: [float(k[0]), float(k[1])] each, none for a value that is not true
    fn keys(&self, k: &Bound<'py, PyAny>) -> F::F<Vec<F::Key>> {
        if !self.f(k.is_truthy())? {
            return Ok(vec![]);
        }
        let list = self.f(items(k))?;
        Ok(list
            .iter()
            .map(|key| [self.f(at(key, 0).and_then(|x| float(&x))), self.f(at(key, 1).and_then(|x| float(&x)))])
            .collect())
    }

    fn control(&self, o: &Bound<'py, PyAny>) -> F::Control {
        F::Control {
            value: self.f(o.get_item("value").and_then(|x| num(&x))),
            clamped: self.f(o.get_item("clamped").and_then(|x| x.is_truthy())),
            min: self.f(o.get_item("min").and_then(|x| num(&x))),
            max: self.f(o.get_item("max").and_then(|x| num(&x))),
            inputs: self.inputs(o),
        }
    }

    fn node(&self, o: &Bound<'py, PyAny>) -> FNode {
        if let Ok(f) = o.cast::<PyFloat>() {
            return FNode::Const(f.value());
        }
        FNode::Node(F::Node {
            value: self.f(o.get_item("value").and_then(|x| num(&x))),
            own: self.f(o.call_method1("get", ("own",)).and_then(|x| x.is_truthy())),
            factor: self.f(o.get_item("factor").and_then(|x| num(&x))),
            clamped: self.f(o.get_item("clamped").and_then(|x| x.is_truthy())),
            min: self.f(o.get_item("min").and_then(|x| num(&x))),
            max: self.f(o.get_item("max").and_then(|x| num(&x))),
            inputs: self.inputs(o),
        })
    }

    fn ids(&self, o: &Bound<'py, PyAny>) -> PyResult<Vec<Id>> {
        items(o)?.iter().map(|x| self.intern(x)).collect()
    }

    fn id_set(&self, o: Option<&Bound<'py, PyAny>>) -> PyResult<HashSet<Id>> {
        Ok(match o {
            Some(o) => self.ids(o)?.into_iter().collect(),
            None => HashSet::new(),
        })
    }

    /// `{name: obj}`
    fn tagged(&self, name: &str, id: Id) -> PyResult<Bound<'py, PyAny>> {
        let d = PyDict::new(self.py);
        d.set_item(name, self.obj(id))?;
        Ok(d.into_any())
    }
}

impl Names for State<'_> {
    fn repr(&self, id: Id) -> String {
        self.obj(id).repr().map(|s| s.to_string()).unwrap_or_else(|_| "<?>".into())
    }
    fn str(&self, id: Id) -> String {
        self.obj(id).str().map(|s| s.to_string()).unwrap_or_else(|_| "<?>".into())
    }
}

fn op_of(x: &Bound<'_, PyAny>) -> PyResult<Op> {
    if let Ok(s) = x.extract::<String>() {
        if let Some(op) = Op::parse(&s) {
            return Ok(op);
        }
    }
    Ok(Op::Other(x.repr()?.to_string()))
}

fn interp_of(x: &Bound<'_, PyAny>) -> PyResult<Interp> {
    if let Ok(s) = x.extract::<String>() {
        if let Some(i) = Interp::parse(&s) {
            return Ok(i);
        }
    }
    Ok(Interp::Other(x.repr()?.to_string()))
}

/// The caller's controls: a mapping of id -> Control record
struct PyControls<'a, 'py> {
    st: &'a State<'py>,
    map: Bound<'py, PyAny>,
    cache: HashMap<Id, Option<Rc<F::Control>>>,
}

impl F::Controls for PyControls<'_, '_> {
    fn ids(&mut self) -> F::FResult<Vec<Id>> {
        self.st.ids(&self.map).map_err(|e| self.st.keep(e))
    }

    fn get(&mut self, id: Id) -> F::FResult<Option<Rc<F::Control>>> {
        if let Some(c) = self.cache.get(&id) {
            return Ok(c.clone());
        }
        let o = self.st.obj(id);
        let found = match self.map.contains(&o) {
            Ok(true) => match self.map.get_item(&o) {
                Ok(rec) => Some(Rc::new(self.st.control(&rec))),
                Err(e) => return Err(self.st.keep(e)),
            },
            Ok(false) => None,
            Err(e) => return Err(self.st.keep(e)),
        };
        self.cache.insert(id, found.clone());
        Ok(found)
    }
}

/// The caller's nodes: a mapping of id -> node of `fold`
struct PyFolded<'a, 'py> {
    st: &'a State<'py>,
    map: Bound<'py, PyAny>,
    cache: HashMap<Id, Rc<FNode>>,
}

impl F::Folded for PyFolded<'_, '_> {
    fn node(&mut self, id: Id) -> F::FResult<Rc<FNode>> {
        if let Some(n) = self.cache.get(&id) {
            return Ok(n.clone());
        }
        let n = match self.map.get_item(self.st.obj(id)) {
            Ok(n) => Rc::new(self.st.node(&n)),
            Err(e) => return Err(self.st.keep(e)),
        };
        self.cache.insert(id, n.clone());
        Ok(n)
    }
}

fn py_controls<'a, 'py>(st: &'a State<'py>, map: &Bound<'py, PyAny>) -> PyControls<'a, 'py> {
    PyControls { st, map: map.clone(), cache: HashMap::new() }
}

fn py_folded<'a, 'py>(st: &'a State<'py>, map: &Bound<'py, PyAny>) -> PyFolded<'a, 'py> {
    PyFolded { st, map: map.clone(), cache: HashMap::new() }
}

/// `digits`: None, or an int (0 rounds nothing, as Python's `if digits:`)
fn digits_of(d: Option<&Bound<'_, PyAny>>) -> PyResult<Option<i64>> {
    match d {
        Some(d) if !d.is_none() => {
            if !d.is_truthy()? {
                return Ok(Some(0));
            }
            Ok(Some(d.extract()?))
        }
        _ => Ok(None),
    }
}

fn key_list<'py>(st: &State<'py>, keys: &Bound<'py, PyAny>) -> F::F<Vec<F::Key>> {
    st.keys(keys)
}

// ------------------------------------------------------------------ splines

/// Polynomial pieces of a spline: [(x0, x1, (c0, c1, c2, c3))], value c0 + c1 u + c2 u^2 + c3 u^3, u = x - x0.
#[pyfunction]
fn segments<'py>(py: Python<'py>, keys: &Bound<'py, PyAny>, interpolation: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let st = State::new(py);
    let interp = interp_of(interpolation)?;
    let pieces = crate::ok(py, F::segments(&key_list(&st, keys), &Ok(interp)))?;
    PyList::new(
        py,
        pieces.iter().map(|(x0, x1, c)| (*x0, *x1, (c[0], c[1], c[2], c[3]))),
    )
}

#[pyfunction]
fn spline(py: Python<'_>, keys: &Bound<'_, PyAny>, interpolation: &Bound<'_, PyAny>, x: &Bound<'_, PyAny>) -> PyResult<f64> {
    let st = State::new(py);
    let interp = interp_of(interpolation)?;
    crate::ok(py, F::spline(&key_list(&st, keys), &Ok(interp), num(x)?))
}

// ------------------------------------------------------------------ evaluation

/// What one input contributes when its source has the value x.
#[pyfunction]
fn input_value<'py>(py: Python<'py>, inp: &Bound<'py, PyAny>, x: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let st = State::new(py);
    let input = st.input(inp);
    Ok(py_num(py, crate::ok(py, F::input_value(&input, num(x)?))?))
}

/// A control's value from its inputs' contributions (same order as control["inputs"]).
#[pyfunction]
fn combine<'py>(py: Python<'py>, control: &Bound<'py, PyAny>, contributions: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let st = State::new(py);
    let c = st.control(control);
    let value = crate::ok(py, c.value.clone())?;
    let contributions = items(contributions)?.iter().map(num).collect::<PyResult<Vec<_>>>()?;
    Ok(py_num(py, crate::ok(py, F::combine(value, &c, &contributions))?))
}

/// Values of every control, or with `roots` (control ids) of those and the controls they read. `controls` maps id
/// to Control records; `read_source(source)` gives the value of a source that is not a control (a bone channel);
/// `own` maps control ids to own values that replace their `value` (sliders set to other values). Raises FormulaError
/// on cycles and unknown controls.
#[pyfunction]
#[pyo3(signature = (controls, read_source, own=None, roots=None))]
fn evaluate<'py>(
    py: Python<'py>,
    controls: &Bound<'py, PyAny>,
    read_source: &Bound<'py, PyAny>,
    own: Option<&Bound<'py, PyAny>>,
    roots: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let st = State::new(py);
    let mut owns: HashMap<Id, F::F<Num>> = HashMap::new();
    if let Some(own) = own.filter(|o| o.is_truthy().unwrap_or(true)) {
        for pair in items(&own.call_method0("items")?)? {
            let [k, v] = unpack::<2>(&pair)?;
            owns.insert(st.intern(&k)?, st.f(num(&v)));
        }
    }
    let roots = match roots {
        Some(r) if !r.is_none() => Some(st.ids(r)?),
        _ => None,
    };
    let mut c = py_controls(&st, controls);
    let mut read = |i: usize| -> F::FResult<Num> {
        let src = st.sources.borrow()[i].clone();
        read_source.call1((src,)).and_then(|v| num(&v)).map_err(|e| st.keep(e))
    };
    let values = st.done(F::evaluate(&mut c, &mut read, &owns, roots.as_deref(), &st))?;
    let out = PyDict::new(py);
    for (id, v) in values {
        out.set_item(st.obj(id), py_num(py, v))?;
    }
    Ok(out)
}

/// Control ids with every control after the controls it reads (raises FormulaError on cycles).
#[pyfunction]
fn order<'py>(py: Python<'py>, controls: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let st = State::new(py);
    let mut c = py_controls(&st, controls);
    let ids = st.done(F::order(&mut c, &st))?;
    PyList::new(py, ids.into_iter().map(|id| st.obj(id)))
}

// ------------------------------------------------------------------ folding

fn node_dict<'py>(
    py: Python<'py>,
    value: f64,
    own: bool,
    factor: f64,
    clamped: bool,
    min: f64,
    max: f64,
    inputs: Vec<Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("value", value)?;
    d.set_item("own", own)?;
    d.set_item("factor", factor)?;
    d.set_item("clamped", clamped)?;
    d.set_item("min", min)?;
    d.set_item("max", max)?;
    d.set_item("inputs", PyList::new(py, inputs)?)?;
    Ok(d)
}

/// Fold what depends neither on the pose nor on a slider. Returns {id: node} for the roots and every control they
/// read, where a node is a float (a constant) or a dict {"value", "own", "factor", "clamped", "min", "max",
/// "inputs"}. `sliders`: ids of the slider controls.
#[pyfunction]
#[pyo3(signature = (controls, roots, sliders=None), text_signature = "(controls, roots, sliders=())")]
fn fold<'py>(
    py: Python<'py>,
    controls: &Bound<'py, PyAny>,
    roots: &Bound<'py, PyAny>,
    sliders: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let st = State::new(py);
    let sliders = st.id_set(sliders)?;
    let roots = st.ids(roots)?;
    let mut c = py_controls(&st, controls);
    let nodes = st.done(F::fold(&mut c, &roots, &sliders, &st))?;
    let out = PyDict::new(py);
    for (id, n) in nodes {
        match n {
            F::Folding::Const(v) => out.set_item(st.obj(id), v)?,
            F::Folding::Node { value, own, factor, clamped, min, max, inputs } => {
                let objs = st.inputs.borrow();
                let live = inputs.iter().map(|&i| objs[i].clone()).collect();
                out.set_item(st.obj(id), node_dict(py, value, own, factor, clamped, min, max, live)?)?
            }
        }
    }
    Ok(out)
}

// ------------------------------------------------------------------ Blender expressions

/// A number for a simple expression: no exponent notation, negative numbers in parentheses. With `digits`, rounded
/// to that many significant digits.
#[pyfunction]
#[pyo3(name = "num", signature = (x, digits=None))]
fn num_(py: Python<'_>, x: &Bound<'_, PyAny>, digits: Option<&Bound<'_, PyAny>>) -> PyResult<String> {
    let x = float(x)?;
    crate::ok(py, F::num_expr(x, digits_of(digits)?))
}

/// The spline of a source whose Daz value is `scale * var`, as an expression in `var`.
#[pyfunction]
#[pyo3(signature = (keys, interpolation, var, scale=None, digits=None), text_signature = "(keys, interpolation, var, scale=1.0, digits=None)")]
fn spline_expression(
    py: Python<'_>,
    keys: &Bound<'_, PyAny>,
    interpolation: &Bound<'_, PyAny>,
    var: &Bound<'_, PyAny>,
    scale: Option<&Bound<'_, PyAny>>,
    digits: Option<&Bound<'_, PyAny>>,
) -> PyResult<String> {
    let st = State::new(py);
    let scale = match scale {
        Some(s) => num(s)?,
        None => Num::Float(1.0),
    };
    let interp = interp_of(interpolation)?;
    let var = var.str()?.to_string();
    crate::ok(py, F::spline_expression(&key_list(&st, keys), &Ok(interp), &var, scale, digits_of(digits)?))
}

#[pyfunction]
#[pyo3(signature = (inp, var, scale=None, digits=None), text_signature = "(inp, var, scale=1.0, digits=None)")]
fn input_expression(
    py: Python<'_>,
    inp: &Bound<'_, PyAny>,
    var: &Bound<'_, PyAny>,
    scale: Option<&Bound<'_, PyAny>>,
    digits: Option<&Bound<'_, PyAny>>,
) -> PyResult<String> {
    let st = State::new(py);
    let input = st.input(inp);
    let scale = match scale {
        Some(s) => num(s)?,
        None => Num::Float(1.0),
    };
    let var = var.str()?.to_string();
    crate::ok(py, F::input_expression(&input, &var, scale, digits_of(digits)?))
}

/// `s` as an operand: unchanged when it is a name, a number or wholly enclosed in one pair of parentheses (a
/// function call included), else parenthesized.
#[pyfunction]
fn atom(s: &str) -> String {
    F::atom(s)
}

/// `(var, scale)` from a callback's result
fn var_scale(r: &Bound<'_, PyAny>) -> PyResult<(String, Num)> {
    let [v, s] = unpack::<2>(r)?;
    Ok((v.extract::<String>()?, num(&s)?))
}

/// The value of `cid` (a node of `fold`) as one simple expression, the controls it reads inlined except those in
/// `cut`. `var_of(source)` gives (variable name, scale) with the source's Daz value = scale * variable, for a bone
/// source, `{"slider": id}` and `{"control": id}` (a control in `cut`).
#[pyfunction]
#[pyo3(signature = (folded, cid, var_of, digits=Some(F::DIGITS), cut=None), text_signature = "(folded, cid, var_of, digits=10, cut=None)")]
fn folded_expression<'py>(
    py: Python<'py>,
    folded: &Bound<'py, PyAny>,
    cid: &Bound<'py, PyAny>,
    var_of: &Bound<'py, PyAny>,
    digits: Option<i64>,
    cut: Option<&Bound<'py, PyAny>>,
) -> PyResult<String> {
    let st = State::new(py);
    let cut = st.id_set(cut)?;
    let cid = st.intern(cid)?;
    let mut f = py_folded(&st, folded);
    let mut var = |req: F::VarReq| -> F::FResult<(String, Num)> {
        let arg = match req {
            F::VarReq::Slider(id) => st.tagged("slider", id),
            F::VarReq::Control(id) => st.tagged("control", id),
            F::VarReq::Source(i) => Ok(st.sources.borrow()[i].clone()),
        };
        arg.and_then(|a| var_of.call1((a,))).and_then(|r| var_scale(&r)).map_err(|e| st.keep(e))
    };
    st.done(F::folded_expression(&mut f, cid, &mut var, digits, &cut, &st))
}

fn input_dict<'py>(py: Python<'py>, op: &str, cid: Bound<'py, PyAny>, scalar: f64) -> PyResult<Bound<'py, PyAny>> {
    let d = PyDict::new(py);
    d.set_item("op", op)?;
    let src = PyDict::new(py);
    src.set_item("control", cid)?;
    d.set_item("source", src)?;
    d.set_item("scalar", scalar)?;
    d.set_item("addend", 0.0)?;
    Ok(d.into_any())
}

/// A node like those of `fold` for `constant + sum of scalar * control` over `terms` [(scalar, control id)]: a float
/// when nothing is live.
#[pyfunction]
#[pyo3(signature = (folded, terms, constant=None), text_signature = "(folded, terms, constant=0.0)")]
fn sum_node<'py>(
    py: Python<'py>,
    folded: &Bound<'py, PyAny>,
    terms: &Bound<'py, PyAny>,
    constant: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let st = State::new(py);
    let mut ts = Vec::new();
    for t in items(terms)? {
        let [scalar, cid] = unpack::<2>(&t)?;
        ts.push((num(&scalar)?, st.intern(&cid)?));
    }
    let constant = match constant {
        Some(c) => num(c)?,
        None => Num::Float(0.0),
    };
    let mut f = py_folded(&st, folded);
    Ok(match st.done(F::sum_node(&mut f, &ts, constant))? {
        F::Summed::Const(v) => PyFloat::new(py, v).into_any(),
        F::Summed::Node { value, inputs } => {
            let live = inputs.into_iter().map(|(id, s)| input_dict(py, "add", st.obj(id), s)).collect::<PyResult<Vec<_>>>()?;
            node_dict(py, value, false, 1.0, false, 0.0, 0.0, live)?.into_any()
        }
    })
}

/// A node like those of `fold` for the product of the controls `factors` divided by the controls `divisors` (ids):
/// a float when nothing is live. Its inputs use the op "divide", which only such nodes have.
#[pyfunction]
#[pyo3(signature = (folded, factors, divisors=None), text_signature = "(folded, factors, divisors=())")]
fn product_node<'py>(
    py: Python<'py>,
    folded: &Bound<'py, PyAny>,
    factors: &Bound<'py, PyAny>,
    divisors: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let st = State::new(py);
    let fs = st.ids(factors)?;
    let ds = match divisors {
        Some(d) => st.ids(d)?,
        None => vec![],
    };
    let mut f = py_folded(&st, folded);
    Ok(match st.done(F::product_node(&mut f, &fs, &ds, &st))? {
        F::Product::Const(v) => PyFloat::new(py, v).into_any(),
        F::Product::Node { factor, inputs } => {
            let live = inputs
                .into_iter()
                .map(|(divide, id)| input_dict(py, if divide { "divide" } else { "multiply" }, st.obj(id), 1.0))
                .collect::<PyResult<Vec<_>>>()?;
            node_dict(py, 1.0, false, factor, false, 0.0, 0.0, live)?.into_any()
        }
    })
}

/// The value of a node of `fold` (or `sum_node`, `product_node`) for control values `values` (id -> value) and
/// bone sources read as 0: what a driver made from it gives. Splines of bones are not supported (ValueError).
#[pyfunction]
fn node_value<'py>(py: Python<'py>, node: &Bound<'py, PyAny>, values: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let st = State::new(py);
    let n = st.node(node);
    let mut read = |id: Id| -> F::FResult<Num> { values.get_item(st.obj(id)).and_then(|v| num(&v)).map_err(|e| st.keep(e)) };
    Ok(py_num(py, st.done(F::node_value(&n, &mut read))?))
}

#[pyfunction]
fn variable_name(py: Python<'_>, i: i64) -> PyResult<String> {
    crate::ok(py, F::variable_name(i))
}

/// Simple expressions for Blender drivers of `targets`, each at most `limit` characters (see the crate's
/// `plan_drivers`). `keyof(source)` gives (key, scale) for a bone source or `{"slider": id}`. Returns (drivers, cut):
/// `drivers` maps every target and every cut control to (expression, {variable: key}), the key of a cut control being
/// ("control", id); `cut` lists the cut controls, each after the cut controls it reads.
#[pyfunction]
#[pyo3(signature = (folded, targets, keyof, limit=F::EXPRESSION_LIMIT), text_signature = "(folded, targets, keyof, limit=255)")]
fn plan_drivers<'py>(
    py: Python<'py>,
    folded: &Bound<'py, PyAny>,
    targets: &Bound<'py, PyAny>,
    keyof: &Bound<'py, PyAny>,
    limit: i64,
) -> PyResult<Bound<'py, PyTuple>> {
    let st = State::new(py);
    let ts = st.ids(targets)?;
    let mut f = py_folded(&st, folded);
    let mut key_of = |req: F::KeyReq| -> F::FResult<(Id, Num)> {
        let arg = match req {
            F::KeyReq::Slider(id) => st.tagged("slider", id),
            F::KeyReq::Source(i) => Ok(st.sources.borrow()[i].clone()),
        };
        arg.and_then(|a| keyof.call1((a,)))
            .and_then(|r| {
                let [k, s] = unpack::<2>(&r)?;
                Ok((st.intern(&k)?, num(&s)?))
            })
            .map_err(|e| st.keep(e))
    };
    let mut control_key = |id: Id| -> F::FResult<Id> {
        PyTuple::new(py, [PyString::new(py, "control").into_any(), st.obj(id)])
            .and_then(|t| st.intern(t.as_any()))
            .map_err(|e| st.keep(e))
    };
    let mut split_id = |cid: Id, k: usize| -> F::FResult<Id> {
        let o = st.obj(cid);
        let base = match o.cast::<PyString>() {
            Ok(s) => Ok(s.to_string()),
            Err(_) => items(&o).and_then(|xs| {
                xs.iter().map(|x| x.str().map(|s| s.to_string())).collect::<PyResult<Vec<_>>>().map(|v| v.join("/"))
            }),
        };
        base.and_then(|b| st.intern(PyString::new(py, &format!("{b}#{k}")).as_any())).map_err(|e| st.keep(e))
    };
    let mut keys = F::DriverKeys { keyof: &mut key_of, control_key: &mut control_key, split_id: &mut split_id };
    let (drivers, cut) = st.done(F::plan_drivers(&mut f, &ts, &mut keys, limit, &st))?;
    let out = PyDict::new(py);
    for (id, (expr, vars)) in drivers {
        let names = PyDict::new(py);
        for (v, key) in vars {
            names.set_item(v, st.obj(key))?;
        }
        out.set_item(st.obj(id), (expr, names))?;
    }
    let cut = PyList::new(py, cut.into_iter().map(|id| st.obj(id)))?;
    PyTuple::new(py, [out.into_any(), cut.into_any()])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "formula")?;
    m.add("__doc__", "Daz ERC formulas: evaluation, and the same formulas as Blender driver expressions (spec/FORMAT.md \"Controls\").")?;
    m.add("OPS", PyTuple::new(py, F::OPS)?)?;
    m.add("INTERPOLATIONS", PyTuple::new(py, F::INTERPOLATIONS)?)?;
    m.add("DIGITS", F::DIGITS)?;
    m.add("EXPRESSION_LIMIT", F::EXPRESSION_LIMIT)?;
    m.add("EXPAND_LIMIT", F::EXPAND_LIMIT)?;
    m.add("FormulaError", py.get_type::<FormulaError>())?;
    m.add_function(wrap_pyfunction!(segments, &m)?)?;
    m.add_function(wrap_pyfunction!(spline, &m)?)?;
    m.add_function(wrap_pyfunction!(input_value, &m)?)?;
    m.add_function(wrap_pyfunction!(combine, &m)?)?;
    m.add_function(wrap_pyfunction!(evaluate, &m)?)?;
    m.add_function(wrap_pyfunction!(order, &m)?)?;
    m.add_function(wrap_pyfunction!(fold, &m)?)?;
    m.add_function(wrap_pyfunction!(num_, &m)?)?;
    m.add_function(wrap_pyfunction!(spline_expression, &m)?)?;
    m.add_function(wrap_pyfunction!(input_expression, &m)?)?;
    m.add_function(wrap_pyfunction!(atom, &m)?)?;
    m.add_function(wrap_pyfunction!(folded_expression, &m)?)?;
    m.add_function(wrap_pyfunction!(sum_node, &m)?)?;
    m.add_function(wrap_pyfunction!(product_node, &m)?)?;
    m.add_function(wrap_pyfunction!(node_value, &m)?)?;
    m.add_function(wrap_pyfunction!(variable_name, &m)?)?;
    m.add_function(wrap_pyfunction!(plan_drivers, &m)?)?;
    Ok(m)
}
