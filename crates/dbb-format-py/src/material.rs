// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.material`: Daz material -> Principled BSDF recipe (plan item 5). The channel tree classes (`Value`,
//! `Texture`, `Product`, `OneMinus`, `Mix`, `Sum`, `Mono`, `Quotient`) are Python classes here: the importer reads
//! and makes them. For each call the crate gets a tree of its own made from them, whose textures and other objects
//! are indexes into the call's [`Objects`], and the result comes back as new ones. The classes compare by type and
//! fields and, as the Python ones (`__eq__` without `__hash__`), are unhashable: PyO3 makes a class with `__richcmp__`
//! so.

use crate::value::{to_py, to_value};
use crate::{Raised, float, items, ok, unpack};
use dbb_format::Result as CrateResult;
use dbb_format::material::{self as M, Channel, Const};
use dbb_format::value::Value;
use pyo3::basic::CompareOp;
use pyo3::exceptions::{PyRecursionError, PyTypeError};
use pyo3::PyClass;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyList, PyString, PyTuple};

type Ch = Channel<usize>;

/// The Python objects of one call's trees: texture images and anything in a tree that is no channel
#[derive(Default)]
struct Objects<'py>(Vec<Bound<'py, PyAny>>);

impl<'py> Objects<'py> {
    fn add(&mut self, o: Bound<'py, PyAny>) -> usize {
        self.0.push(o);
        self.0.len() - 1
    }
}

fn py_bool(py: Python<'_>, b: bool) -> Py<PyAny> {
    PyBool::new(py, b).to_owned().into_any().unbind()
}

/// `==` and `!=` of two nodes (`other` None: not one of this class, never equal); NotImplemented for the rest
fn compare(py: Python<'_>, eq: Option<bool>, op: CompareOp) -> Py<PyAny> {
    match op {
        CompareOp::Eq => py_bool(py, eq.unwrap_or(false)),
        CompareOp::Ne => py_bool(py, !eq.unwrap_or(false)),
        _ => py.NotImplemented(),
    }
}

/// The fields of two nodes compared as the Python classes did: one field by `==`, several as tuples
fn same(py: Python<'_>, a: &[&Py<PyAny>], b: &[&Py<PyAny>]) -> PyResult<bool> {
    if let ([x], [y]) = (a, b) {
        return x.bind(py).eq(y.bind(py));
    }
    PyTuple::new(py, a.iter().map(|x| x.bind(py)))?.eq(PyTuple::new(py, b.iter().map(|x| x.bind(py)))?)
}

/// `(type(self), (fields...))`: copy and pickle make the node again from its fields
fn reduce<'py, T: PyClass>(slf: &Bound<'py, T>, fields: &[&Py<PyAny>]) -> PyResult<Bound<'py, PyTuple>> {
    let py = slf.py();
    let args = PyTuple::new(py, fields.iter().map(|x| x.bind(py)))?;
    PyTuple::new(py, [slf.as_any().get_type().into_any(), args.into_any()])
}

fn repr(py: Python<'_>, x: &Py<PyAny>) -> PyResult<String> {
    Ok(x.bind(py).repr()?.to_str()?.to_string())
}

/// A constant channel value.
#[pyclass(name = "Value", module = "dbb_format.material")]
pub(crate) struct ValueNode {
    #[pyo3(get, set)]
    v: Py<PyAny>,
}

#[pymethods]
impl ValueNode {
    /// `tuple(float(x) for x in v)` for a list or tuple, else `float(v)`
    #[new]
    fn new(v: &Bound<'_, PyAny>) -> PyResult<ValueNode> {
        let py = v.py();
        let v = if v.cast::<PyList>().is_ok() || v.cast::<PyTuple>().is_ok() {
            let xs = items(v)?.iter().map(float).collect::<PyResult<Vec<f64>>>()?;
            PyTuple::new(py, xs)?.into_any()
        } else {
            PyFloat::new(py, float(v)?).into_any()
        };
        Ok(ValueNode { v: v.unbind() })
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<ValueNode>() {
            Ok(o) => Some(same(py, &[&self.v], &[&o.borrow().v])?),
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Value({})", repr(py, &self.v)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.v])
    }
}

/// An image map. `data` = True for non-colour data (weights, roughness, normals).
#[pyclass(name = "Texture", module = "dbb_format.material")]
pub(crate) struct TextureNode {
    #[pyo3(get, set)]
    path: Py<PyAny>,
    #[pyo3(get, set)]
    data: Py<PyAny>,
}

#[pymethods]
impl TextureNode {
    #[new]
    fn new(path: &Bound<'_, PyAny>, data: &Bound<'_, PyAny>) -> PyResult<TextureNode> {
        Ok(TextureNode { path: path.clone().unbind(), data: py_bool(path.py(), data.is_truthy()?) })
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<TextureNode>() {
            Ok(o) => {
                let o = o.borrow();
                Some(same(py, &[&self.path, &self.data], &[&o.path, &o.data])?)
            }
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Texture({}, data={})", repr(py, &self.path)?, self.data.bind(py).str()?.to_str()?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.path, &s.data])
    }
}

/// Value times textures (Daz: a property value multiplies its map).
#[pyclass(name = "Product", module = "dbb_format.material")]
pub(crate) struct ProductNode {
    #[pyo3(get, set)]
    factors: Py<PyAny>,
}

#[pymethods]
impl ProductNode {
    #[new]
    fn new(factors: &Bound<'_, PyAny>) -> PyResult<ProductNode> {
        Ok(ProductNode { factors: PyList::new(factors.py(), items(factors)?)?.into_any().unbind() })
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<ProductNode>() {
            Ok(o) => Some(same(py, &[&self.factors], &[&o.borrow().factors])?),
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Product({})", repr(py, &self.factors)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.factors])
    }
}

#[pyclass(name = "OneMinus", module = "dbb_format.material")]
pub(crate) struct OneMinusNode {
    #[pyo3(get, set)]
    x: Py<PyAny>,
}

#[pymethods]
impl OneMinusNode {
    #[new]
    fn new(x: Py<PyAny>) -> OneMinusNode {
        OneMinusNode { x }
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<OneMinusNode>() {
            Ok(o) => Some(same(py, &[&self.x], &[&o.borrow().x])?),
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("OneMinus({})", repr(py, &self.x)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.x])
    }
}

/// Linear blend a + (b - a) * fac.
#[pyclass(name = "Mix", module = "dbb_format.material")]
pub(crate) struct MixNode {
    #[pyo3(get, set)]
    fac: Py<PyAny>,
    #[pyo3(get, set)]
    a: Py<PyAny>,
    #[pyo3(get, set)]
    b: Py<PyAny>,
}

#[pymethods]
impl MixNode {
    #[new]
    fn new(fac: Py<PyAny>, a: Py<PyAny>, b: Py<PyAny>) -> MixNode {
        MixNode { fac, a, b }
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<MixNode>() {
            Ok(o) => {
                let o = o.borrow();
                Some(same(py, &[&self.fac, &self.a, &self.b], &[&o.fac, &o.a, &o.b])?)
            }
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Mix({}, {}, {})", repr(py, &self.fac)?, repr(py, &self.a)?, repr(py, &self.b)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.fac, &s.a, &s.b])
    }
}

#[pyclass(name = "Sum", module = "dbb_format.material")]
pub(crate) struct SumNode {
    #[pyo3(get, set)]
    terms: Py<PyAny>,
}

#[pymethods]
impl SumNode {
    #[new]
    fn new(terms: &Bound<'_, PyAny>) -> PyResult<SumNode> {
        Ok(SumNode { terms: PyList::new(terms.py(), items(terms)?)?.into_any().unbind() })
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<SumNode>() {
            Ok(o) => Some(same(py, &[&self.terms], &[&o.borrow().terms])?),
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Sum({})", repr(py, &self.terms)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.terms])
    }
}

/// A colour reduced to one value per pixel: "average" or "max" of R, G and B (MDL base::blend_color_layers'
/// mono_average; its color_layer_color mode keeps the HSV value, the largest channel).
#[pyclass(name = "Mono", module = "dbb_format.material")]
pub(crate) struct MonoNode {
    #[pyo3(get, set)]
    x: Py<PyAny>,
    #[pyo3(get, set)]
    mode: Py<PyAny>,
}

#[pymethods]
impl MonoNode {
    #[new]
    fn new(x: Py<PyAny>, mode: Py<PyAny>) -> MonoNode {
        MonoNode { x, mode }
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<MonoNode>() {
            Ok(o) => {
                let o = o.borrow();
                Some(same(py, &[&self.x, &self.mode], &[&o.x, &o.mode])?)
            }
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Mono({}, {})", repr(py, &self.x)?, repr(py, &self.mode)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.x, &s.mode])
    }
}

/// a / b, with b kept at QUOTIENT_FLOOR or above.
#[pyclass(name = "Quotient", module = "dbb_format.material")]
pub(crate) struct QuotientNode {
    #[pyo3(get, set)]
    a: Py<PyAny>,
    #[pyo3(get, set)]
    b: Py<PyAny>,
}

#[pymethods]
impl QuotientNode {
    #[new]
    fn new(a: Py<PyAny>, b: Py<PyAny>) -> QuotientNode {
        QuotientNode { a, b }
    }

    fn __richcmp__(&self, py: Python<'_>, other: &Bound<'_, PyAny>, op: CompareOp) -> PyResult<Py<PyAny>> {
        let eq = match other.cast::<QuotientNode>() {
            Ok(o) => {
                let o = o.borrow();
                Some(same(py, &[&self.a, &self.b], &[&o.a, &o.b])?)
            }
            Err(_) => None,
        };
        Ok(compare(py, eq, op))
    }

    fn __repr__(&self, py: Python<'_>) -> PyResult<String> {
        Ok(format!("Quotient({}, {})", repr(py, &self.a)?, repr(py, &self.b)?))
    }

    fn __reduce__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyTuple>> {
        let s = slf.borrow();
        reduce(slf, &[&s.a, &s.b])
    }
}

// ------------------------------------------------------------------ Python trees to the crate's and back

/// Trees deeper than this raise RecursionError (the importer's are below 20; the crate's functions recurse)
const DEPTH: usize = 200;

fn const_of(v: &Bound<'_, PyAny>) -> PyResult<Const> {
    if let Ok(t) = v.cast::<PyTuple>() {
        return Ok(Const::T(t.iter().map(|x| x.extract::<f64>()).collect::<PyResult<_>>()?));
    }
    Ok(Const::S(v.extract::<f64>()?))
}

fn const_py<'py>(py: Python<'py>, c: &Const) -> PyResult<Bound<'py, PyAny>> {
    Ok(match c {
        Const::S(x) => PyFloat::new(py, *x).into_any(),
        Const::T(v) => PyTuple::new(py, v)?.into_any(),
    })
}

fn channel<'py>(o: &Bound<'py, PyAny>, objs: &mut Objects<'py>, depth: usize) -> PyResult<Ch> {
    if depth > DEPTH {
        return Err(PyRecursionError::new_err("maximum recursion depth exceeded"));
    }
    let py = o.py();
    let sub = |x: &Py<PyAny>, objs: &mut Objects<'py>| channel(x.bind(py), objs, depth + 1).map(Box::new);
    if let Ok(n) = o.cast::<ValueNode>() {
        return Ok(Channel::Value(const_of(n.borrow().v.bind(py))?));
    }
    if let Ok(n) = o.cast::<TextureNode>() {
        let n = n.borrow();
        let data = n.data.bind(py).is_truthy()?;
        return Ok(Channel::Texture { path: objs.add(n.path.bind(py).clone()), data });
    }
    if let Ok(n) = o.cast::<ProductNode>() {
        let factors = items(n.borrow().factors.bind(py))?;
        return Ok(Channel::Product(factors.iter().map(|f| channel(f, objs, depth + 1)).collect::<PyResult<_>>()?));
    }
    if let Ok(n) = o.cast::<SumNode>() {
        let terms = items(n.borrow().terms.bind(py))?;
        return Ok(Channel::Sum(terms.iter().map(|t| channel(t, objs, depth + 1)).collect::<PyResult<_>>()?));
    }
    if let Ok(n) = o.cast::<OneMinusNode>() {
        return Ok(Channel::OneMinus(sub(&n.borrow().x, objs)?));
    }
    if let Ok(n) = o.cast::<MixNode>() {
        let n = n.borrow();
        return Ok(Channel::Mix(sub(&n.fac, objs)?, sub(&n.a, objs)?, sub(&n.b, objs)?));
    }
    if let Ok(n) = o.cast::<MonoNode>() {
        let n = n.borrow();
        let mode = n.mode.bind(py).cast::<PyString>().map_err(|_| PyTypeError::new_err("Mono.mode must be a str"))?;
        return Ok(Channel::Mono(sub(&n.x, objs)?, mode.to_str()?.to_string()));
    }
    if let Ok(n) = o.cast::<QuotientNode>() {
        let n = n.borrow();
        return Ok(Channel::Quotient(sub(&n.a, objs)?, sub(&n.b, objs)?));
    }
    Ok(Channel::Other(objs.add(o.clone())))
}

fn node<'py, T: PyClass + Into<PyClassInitializer<T>>>(py: Python<'py>, n: T) -> PyResult<Bound<'py, PyAny>> {
    Ok(Bound::new(py, n)?.into_any())
}

fn to_object<'py>(py: Python<'py>, ch: &Ch, objs: &Objects<'py>) -> PyResult<Bound<'py, PyAny>> {
    let sub = |x: &Ch| to_object(py, x, objs).map(Bound::unbind);
    let list = |xs: &[Ch]| -> PyResult<Py<PyAny>> {
        let items = xs.iter().map(|x| to_object(py, x, objs)).collect::<PyResult<Vec<_>>>()?;
        Ok(PyList::new(py, items)?.into_any().unbind())
    };
    match ch {
        Channel::Value(c) => node(py, ValueNode { v: const_py(py, c)?.unbind() }),
        Channel::Texture { path, data } => {
            node(py, TextureNode { path: objs.0[*path].clone().unbind(), data: py_bool(py, *data) })
        }
        Channel::Product(fs) => node(py, ProductNode { factors: list(fs)? }),
        Channel::Sum(ts) => node(py, SumNode { terms: list(ts)? }),
        Channel::OneMinus(x) => node(py, OneMinusNode { x: sub(x)? }),
        Channel::Mix(fac, a, b) => node(py, MixNode { fac: sub(fac)?, a: sub(a)?, b: sub(b)? }),
        Channel::Mono(x, mode) => node(py, MonoNode { x: sub(x)?, mode: PyString::new(py, mode).into_any().unbind() }),
        Channel::Quotient(a, b) => node(py, QuotientNode { a: sub(a)?, b: sub(b)? }),
        Channel::Other(i) => Ok(objs.0[*i].clone()),
    }
}

/// A function of the crate on channels, called on Python ones
fn on_channels<'py>(
    py: Python<'py>,
    chs: &[&Bound<'py, PyAny>],
    f: impl FnOnce(&[Ch]) -> CrateResult<Ch>,
) -> PyResult<Bound<'py, PyAny>> {
    let mut objs = Objects::default();
    let chs = chs.iter().map(|c| channel(c, &mut objs, 0)).collect::<PyResult<Vec<_>>>()?;
    to_object(py, &ok(py, f(&chs))?, &objs)
}

// ------------------------------------------------------------------ functions

/// The value of a channel without textures, or None when it depends on a texture.
#[pyfunction]
fn constant<'py>(py: Python<'py>, ch: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let c = channel(ch, &mut Objects::default(), 0)?;
    match ok(py, M::constant(&c))? {
        Some(c) => const_py(py, &c),
        None => Ok(py.None().into_bound(py)),
    }
}

/// A scalar size of the channel: its value with textures counted as 1 (decides which lobe dominates).
#[pyfunction]
fn nominal(py: Python<'_>, ch: &Bound<'_, PyAny>) -> PyResult<f64> {
    let c = channel(ch, &mut Objects::default(), 0)?;
    ok(py, M::nominal(&c))
}

/// Every Texture in a channel tree.
#[pyfunction]
fn textures<'py>(py: Python<'py>, ch: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    let mut objs = Objects::default();
    let c = channel(ch, &mut objs, 0)?;
    PyList::new(py, M::textures(&c).into_iter().map(|t| to_object(py, t, &objs)).collect::<PyResult<Vec<_>>>()?)
}

fn floats(t: &Bound<'_, PyTuple>) -> PyResult<Vec<f64>> {
    t.iter().map(|x| x.extract::<f64>()).collect()
}

/// `sum(v) / len(v)` of a tuple, anything else as it is
#[pyfunction(name = "_mean")]
fn mean<'py>(py: Python<'py>, v: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    match v.cast::<PyTuple>() {
        Ok(t) => Ok(PyFloat::new(py, ok(py, M::mean(&Const::T(floats(t)?)))?).into_any()),
        Err(_) => Ok(v.clone()),
    }
}

/// A tuple's largest value (`mode` "max") or its mean, anything else as it is
#[pyfunction(name = "_reduce")]
fn reduce_values<'py>(py: Python<'py>, v: &Bound<'py, PyAny>, mode: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    match v.cast::<PyTuple>() {
        Ok(t) => {
            let mode = if mode.eq("max")? { "max" } else { "average" };
            const_py(py, &ok(py, M::reduce(&Const::T(floats(t)?), mode))?)
        }
        Err(_) => Ok(v.clone()),
    }
}

/// Product of two channels, folding constants.
#[pyfunction(name = "_times")]
fn times<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    on_channels(py, &[a, b], |c| M::times(&c[0], &c[1]))
}

#[pyfunction(name = "_mix")]
fn mix<'py>(
    py: Python<'py>,
    fac: &Bound<'py, PyAny>,
    a: &Bound<'py, PyAny>,
    b: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    on_channels(py, &[fac, a, b], |c| M::mix(&c[0], &c[1], &c[2]))
}

#[pyfunction(name = "_one_minus")]
fn one_minus<'py>(py: Python<'py>, ch: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    on_channels(py, &[ch], |c| M::one_minus(&c[0]))
}

/// Sum of channels: constants folded, zero terms dropped.
#[pyfunction(name = "_sum", signature = (*terms))]
fn sum<'py>(py: Python<'py>, terms: &Bound<'py, PyTuple>) -> PyResult<Bound<'py, PyAny>> {
    let terms: Vec<Bound<'py, PyAny>> = terms.iter().collect();
    on_channels(py, &terms.iter().collect::<Vec<_>>(), |c| M::sum(c))
}

#[pyfunction(name = "_mono")]
fn mono<'py>(py: Python<'py>, ch: &Bound<'py, PyAny>, mode: &str) -> PyResult<Bound<'py, PyAny>> {
    on_channels(py, &[ch], |c| M::mono(&c[0], mode))
}

#[pyfunction(name = "_quotient")]
fn quotient<'py>(py: Python<'py>, a: &Bound<'py, PyAny>, b: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    on_channels(py, &[a, b], |c| M::quotient(&c[0], &c[1]))
}

#[pyfunction]
fn family(py: Python<'_>, shader: &Bound<'_, PyAny>) -> PyResult<&'static str> {
    ok(py, M::family(&to_value(shader)?))
}

/// Daz's root-to-tip curve (basic.mdl get_bias_and_gain: Schlick's bias, then gain built from it).
#[pyfunction]
fn bias_and_gain(t: f64, bias: f64, gain: f64) -> f64 {
    M::bias_and_gain(t, bias, gain)
}

/// How far towards the tip colour a hair is on average along its length (0 root, 1 tip).
#[pyfunction]
#[pyo3(signature = (bias, gain, samples = 256))]
fn root_to_tip_mean(py: Python<'_>, bias: f64, gain: f64, samples: i64) -> PyResult<f64> {
    ok(py, M::root_to_tip_mean(bias, gain, samples))
}

/// IOR of a dielectric whose normal reflectance is Iray's 0.08 * reflectivity (0.5 -> 4 %, IOR 1.5).
#[pyfunction]
fn ior_from_reflectivity(py: Python<'_>, r: f64) -> PyResult<f64> {
    ok(py, M::ior_from_reflectivity(r))
}

/// IOR of a dielectric with normal reflectance f0.
#[pyfunction]
fn ior_from_f0(py: Python<'_>, f0: f64) -> PyResult<f64> {
    ok(py, M::ior_from_f0(f0))
}

/// Share of the light entering the volume (sigma_a, reduced sigma_s per channel, per cm; None: none) that comes back
/// out through the same surface, per channel.
#[pyfunction]
fn interior_reflectance<'py>(py: Python<'py>, vol: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let vol = if vol.is_none() {
        None
    } else {
        let [sa, ss] = unpack::<2>(vol)?;
        let f = |s: &Bound<'py, PyAny>| items(s)?.iter().map(|x| x.extract::<f64>()).collect::<PyResult<Vec<_>>>();
        Some((f(&sa)?, f(&ss)?))
    };
    PyTuple::new(py, ok(py, M::interior_reflectance(vol.as_ref()))?)
}

fn opt<'py>(py: Python<'py>, d: Option<Bound<'py, PyDict>>) -> Bound<'py, PyAny> {
    d.map_or_else(|| py.None().into_bound(py), Bound::into_any)
}

fn recipe_dict<'py>(py: Python<'py>, r: &M::Recipe<usize>, objs: &Objects<'py>) -> PyResult<Bound<'py, PyDict>> {
    let ch = |c: &Ch| to_object(py, c, objs);
    let dict = |items: Vec<(&str, Bound<'py, PyAny>)>| -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        for (k, v) in items {
            d.set_item(k, v)?;
        }
        Ok(d)
    };
    let image = |i: usize| objs.0[i].clone();
    let float = |x: f64| PyFloat::new(py, x).into_any();
    let out = PyDict::new(py);
    out.set_item("family", r.family)?;
    out.set_item("surface", r.surface)?;
    let inputs = PyDict::new(py);
    for (k, v) in &r.inputs.0 {
        inputs.set_item(k, ch(v)?)?;
    }
    out.set_item("inputs", inputs)?;
    let specular = match &r.specular {
        None => None,
        Some(s) => {
            let second = match &s.second {
                None => None,
                Some(l) => Some(dict(vec![("roughness", ch(&l.roughness)?), ("share", ch(&l.share)?)])?),
            };
            Some(dict(vec![("weight", ch(&s.weight)?), ("level", ch(&s.level)?), ("second", opt(py, second))])?)
        }
    };
    out.set_item("specular", opt(py, specular))?;
    let normal = match &r.normal {
        None => None,
        Some(n) => {
            let mut items = vec![("image", image(n.image)), ("strength", float(n.strength))];
            if let Some((img, strength)) = n.detail {
                items.push(("detail", dict(vec![("image", image(img)), ("strength", float(strength))])?.into_any()));
            }
            Some(dict(items)?)
        }
    };
    out.set_item("normal", opt(py, normal))?;
    let bump = match &r.bump {
        None => None,
        Some(b) => Some(dict(vec![
            ("image", image(b.image)),
            ("strength", float(b.strength)),
            ("pixels", float(b.pixels)),
        ])?),
    };
    out.set_item("bump", opt(py, bump))?;
    out.set_item(
        "uv",
        dict(vec![
            ("set", r.uv.set.as_deref().into_pyobject(py)?.into_any()),
            ("tiles", r.uv.tiles.into_pyobject(py)?.into_any()),
            ("offset", r.uv.offset.into_pyobject(py)?.into_any()),
        ])?,
    )?;
    let thin_glass = match &r.thin_glass {
        None => None,
        Some((w, t)) => Some(dict(vec![("weight", ch(w)?), ("tint", ch(t)?)])?),
    };
    out.set_item("thin_glass", opt(py, thin_glass))?;
    out.set_item("thin_walled", r.thin_walled)?;
    let hair = match &r.hair {
        None => None,
        Some(h) => Some(dict(vec![
            ("highlight_weight", ch(&h.highlight_weight)?),
            ("highlight_color", ch(&h.highlight_color)?),
            ("highlight_roughness", ch(&h.highlight_roughness)?),
            ("glossy_weight", ch(&h.glossy_weight)?),
            ("glossy_color", ch(&h.glossy_color)?),
            ("glossy_roughness", ch(&h.glossy_roughness)?),
            ("base_color", ch(&h.base_color)?),
        ])?),
    };
    out.set_item("hair", opt(py, hair))?;
    out.set_item("warnings", PyList::new(py, &r.warnings)?)?;
    out.set_item("transparent", r.transparent)?;
    if r.emission_per_area {
        out.set_item("emission_per_area", true)?;
    }
    Ok(out)
}

/// The Principled recipe of a package Material record. `resolve` maps MaterialValue.image to a file path.
#[pyfunction]
#[pyo3(signature = (material, resolve = None))]
fn recipe<'py>(
    py: Python<'py>,
    material: &Bound<'py, PyAny>,
    resolve: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyDict>> {
    let material = to_value(material)?;
    let raised = Raised::default();
    let mut objs = Objects::default();
    let result = {
        let mut call = |path: &Value| -> CrateResult<Option<usize>> {
            let path = to_py(py, path, None).map_err(|e| raised.keep(e))?;
            let img = match resolve {
                Some(f) => f.call1((path,)).map_err(|e| raised.keep(e))?,
                None => path,
            };
            Ok(if img.is_truthy().map_err(|e| raised.keep(e))? { Some(objs.add(img)) } else { None })
        };
        M::recipe(&material, &mut call)
    };
    let r = result.map_err(|e| raised.err(py, e))?;
    recipe_dict(py, &r, &objs)
}

/// A short, name-independent signature of a recipe (tests compare it across renamed materials).
#[pyfunction]
fn describe(r: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(format!("{}/{}", r.get_item("family")?.str()?.to_str()?, r.get_item("surface")?.str()?.to_str()?))
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "material")?;
    m.add("__doc__", "Daz material -> Principled BSDF recipe (plan item 5).")?;
    m.add_class::<ValueNode>()?;
    m.add_class::<TextureNode>()?;
    m.add_class::<ProductNode>()?;
    m.add_class::<OneMinusNode>()?;
    m.add_class::<MixNode>()?;
    m.add_class::<SumNode>()?;
    m.add_class::<MonoNode>()?;
    m.add_class::<QuotientNode>()?;
    m.add("QUOTIENT_FLOOR", M::QUOTIENT_FLOOR)?;
    m.add("FAMILY_UBER", M::FAMILY_UBER)?;
    m.add("FAMILY_PBRSKIN", M::FAMILY_PBRSKIN)?;
    m.add("FAMILY_HAIR", M::FAMILY_HAIR)?;
    m.add("FAMILY_GENERIC", M::FAMILY_GENERIC)?;
    m.add("DEFAULT_RADIUS", PyTuple::new(py, M::DEFAULT_RADIUS)?)?;
    m.add("DEFAULT_SSS_SCALE_M", M::DEFAULT_SSS_SCALE_M)?;
    m.add("MIN_SSS_SCALE_M", M::MIN_SSS_SCALE_M)?;
    m.add("MAX_SSS_SCALE_M", M::MAX_SSS_SCALE_M)?;
    m.add("RECIPE_VERSION", M::RECIPE_VERSION)?;
    m.add("REFLECTIVITY_F0", M::REFLECTIVITY_F0)?;
    m.add("LAYER_DARKENING", M::LAYER_DARKENING)?;
    m.add("LAYER_DARKENING_PBRSKIN", M::LAYER_DARKENING_PBRSKIN)?;
    m.add("LAYER_DARKENING_PBRSKIN_COAT", M::LAYER_DARKENING_PBRSKIN_COAT)?;
    m.add("VOLUME_PASSES_SPECULAR", M::VOLUME_PASSES_SPECULAR)?;
    m.add("VOLUME_PASSES_PBRSKIN", M::VOLUME_PASSES_PBRSKIN)?;
    m.add("VOLUME_PASSES_COAT", M::VOLUME_PASSES_COAT)?;
    m.add("BUMP_PIXELS", M::BUMP_PIXELS)?;
    m.add_function(wrap_pyfunction!(constant, &m)?)?;
    m.add_function(wrap_pyfunction!(nominal, &m)?)?;
    m.add_function(wrap_pyfunction!(textures, &m)?)?;
    m.add_function(wrap_pyfunction!(mean, &m)?)?;
    m.add_function(wrap_pyfunction!(reduce_values, &m)?)?;
    m.add_function(wrap_pyfunction!(times, &m)?)?;
    m.add_function(wrap_pyfunction!(mix, &m)?)?;
    m.add_function(wrap_pyfunction!(one_minus, &m)?)?;
    m.add_function(wrap_pyfunction!(sum, &m)?)?;
    m.add_function(wrap_pyfunction!(mono, &m)?)?;
    m.add_function(wrap_pyfunction!(quotient, &m)?)?;
    m.add_function(wrap_pyfunction!(family, &m)?)?;
    m.add_function(wrap_pyfunction!(bias_and_gain, &m)?)?;
    m.add_function(wrap_pyfunction!(root_to_tip_mean, &m)?)?;
    m.add_function(wrap_pyfunction!(ior_from_reflectivity, &m)?)?;
    m.add_function(wrap_pyfunction!(ior_from_f0, &m)?)?;
    m.add_function(wrap_pyfunction!(interior_reflectance, &m)?)?;
    m.add_function(wrap_pyfunction!(recipe, &m)?)?;
    m.add_function(wrap_pyfunction!(describe, &m)?)?;
    Ok(m)
}
