// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz ERC formulas: evaluation, and the same formulas as Blender driver expressions (spec/FORMAT.md "Controls").
//!
//! Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_erc.dsa`, `accept daz-check erc`): a property's value
//! is
//!
//! ```text
//! clamp((own value + sum of additive inputs) * product of multiplicative inputs, min, max)    (clamp if clamped)
//! ```
//!
//! where an additive input is `scalar * source + addend` (Daz DeltaAdd and Add) or a spline of the source (Keyed), and
//! a multiplicative input is `scalar * source + addend` (Multiply). A "tcb" spline (tension, continuity and bias 0, the
//! only kind Genesis 9 uses) is cubic Hermite per segment with slope 0 at the first and the last key and slope
//! `(y[i+1] - y[i-1]) / (x[i+1] - x[i-1])` at the keys between; a "linear" spline joins the keys with lines; outside
//! its keys a spline holds the end values.
//!
//! The expressions use only what Blender evaluates without Python ("simple expressions": arithmetic, comparisons, the
//! conditional operator, clamp, degrees), so drivers run with script auto-execution off.
//!
//! The callers' data stays theirs: control ids are interned to [`Id`]s, records are read through [`Controls`] and
//! [`Folded`] when needed (a field that is missing or of the wrong kind is an error where the Python version raised
//! it, kept in the field until then), sources that are not controls are handed back by index.

use crate::num::{self, Float, Num};
use crate::value::Value;
use crate::{Error, Result};
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

pub const OPS: [&str; 3] = ["add", "multiply", "spline"];
pub const INTERPOLATIONS: [&str; 3] = ["linear", "tcb", "constant"];
/// significant digits written into expressions (Blender stores at most 255 characters)
pub const DIGITS: i64 = 10;
pub const EXPRESSION_LIMIT: i64 = 255;
/// expand pieces into powers of the variable only near 0 (radians), where no precision is lost
pub const EXPAND_LIMIT: f64 = 4.0;

/// an interned control id (or other key) of the caller's
pub type Id = usize;

/// a field as read from the caller's record: its value, or the error reading it raised
pub type F<T> = std::result::Result<T, Error>;

/// What fails: an error, a missing key of the caller's (KeyError with the caller's own key), or a callback that raised
/// (the caller keeps what it raised)
#[derive(Clone, Debug)]
pub enum FErr {
    E(Error),
    Key(Id),
    Callback,
}

impl From<Error> for FErr {
    fn from(e: Error) -> FErr {
        FErr::E(e)
    }
}

pub type FResult<T> = std::result::Result<T, FErr>;

fn formula_err(m: String) -> FErr {
    FErr::E(Error::Formula(m))
}

/// The caller's names of its ids: `repr(id)` and `str(id)`, for messages
pub trait Names {
    fn repr(&self, id: Id) -> String;
    fn str(&self, id: Id) -> String;
}

#[derive(Clone, Debug, PartialEq)]
pub enum Op {
    Add,
    Multiply,
    Divide,
    Spline,
    /// any other value: its repr
    Other(String),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Interp {
    Linear,
    Tcb,
    Constant,
    Other(String),
}

impl Interp {
    pub fn parse(s: &str) -> Option<Interp> {
        match s {
            "linear" => Some(Interp::Linear),
            "tcb" => Some(Interp::Tcb),
            "constant" => Some(Interp::Constant),
            _ => None,
        }
    }
}

impl Op {
    pub fn parse(s: &str) -> Option<Op> {
        match s {
            "add" => Some(Op::Add),
            "multiply" => Some(Op::Multiply),
            "divide" => Some(Op::Divide),
            "spline" => Some(Op::Spline),
            _ => None,
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Source {
    /// `{"control": id}`
    Control(Id),
    /// any other source (a bone channel): the caller's index of it
    Other(usize),
}

/// one key of a spline, `[float(k[0]), float(k[1])]`
pub type Key = [F<f64>; 2];

/// An input of a control or node, as its record has it.
#[derive(Clone, Debug)]
pub struct Input {
    /// the caller's index of the input record (None: made here)
    pub origin: Option<usize>,
    pub op: F<Op>,
    pub source: F<Source>,
    pub scalar: F<Num>,
    pub addend: F<Num>,
    /// the keys (an empty list for no keys or a value that is not true)
    pub keys: F<Vec<Key>>,
    pub interpolation: F<Interp>,
}

impl Input {
    fn made(op: Op, cid: Id, scalar: f64) -> Input {
        Input {
            origin: None,
            op: Ok(op),
            source: Ok(Source::Control(cid)),
            scalar: Ok(Float(scalar)),
            addend: Ok(Float(0.0)),
            keys: Err(Error::Key("keys".into())),
            interpolation: Err(Error::Key("interpolation".into())),
        }
    }
}

/// A Control record.
#[derive(Clone, Debug)]
pub struct Control {
    pub value: F<Num>,
    pub clamped: F<bool>,
    pub min: F<Num>,
    pub max: F<Num>,
    pub inputs: F<Vec<Input>>,
}

/// A node of `fold` (or of `sum_node`, `product_node`, or the caller's own copy of one): a constant (a float), or a
/// record whose value is clamp((own variable + value + added inputs) * factor * multiplied inputs / divided inputs).
#[derive(Clone, Debug)]
pub enum FNode {
    Const(f64),
    Node(Node),
}

#[derive(Clone, Debug)]
pub struct Node {
    pub value: F<Num>,
    /// `node.get("own")`: false when missing
    pub own: F<bool>,
    pub factor: F<Num>,
    pub clamped: F<bool>,
    pub min: F<Num>,
    pub max: F<Num>,
    pub inputs: F<Vec<Input>>,
}

/// The caller's controls (`controls` of evaluate, order, fold)
pub trait Controls {
    /// the ids in the caller's order (`for cid in controls`)
    fn ids(&mut self) -> FResult<Vec<Id>>;
    /// `controls[cid]`, None when `cid not in controls`
    fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>>;
}

/// The caller's nodes (`folded`)
pub trait Folded {
    /// `folded[cid]`: FErr::Key when missing
    fn node(&mut self, id: Id) -> FResult<Rc<FNode>>;
}

// ------------------------------------------------------------------ splines

/// a piece of a spline: (x0, x1, (c0, c1, c2, c3)), value c0 + c1 u + c2 u^2 + c3 u^3, u = x - x0
pub type Piece = (f64, f64, [f64; 4]);

fn fdiv(a: f64, b: f64) -> Result<f64> {
    if b == 0.0 {
        return Err(Error::ZeroDivision("float division by zero".into()));
    }
    Ok(a / b)
}

fn interp_of(interpolation: &F<Interp>) -> Result<&Interp> {
    match interpolation {
        Ok(Interp::Other(r)) => Err(Error::Formula(format!("unknown interpolation {r}"))),
        Ok(i) => Ok(i),
        Err(e) => Err(e.clone()),
    }
}

/// Polynomial pieces of a spline.
pub fn segments(keys: &F<Vec<Key>>, interpolation: &F<Interp>) -> Result<Vec<Piece>> {
    let interp = interp_of(interpolation)?;
    let keys = keys.as_ref().map_err(Clone::clone)?;
    if keys.is_empty() {
        return Err(Error::Formula("a spline needs at least one key".into()));
    }
    let xs: Vec<f64> = keys.iter().map(|k| k[0].clone()).collect::<Result<_>>()?;
    let ys: Vec<f64> = keys.iter().map(|k| k[1].clone()).collect::<Result<_>>()?;
    if xs.windows(2).any(|w| w[1] <= w[0]) {
        return Err(Error::Formula("spline keys must have increasing x".into()));
    }
    let n = keys.len();
    let mut m = vec![0.0; n];
    if *interp == Interp::Tcb {
        for i in 1..n.saturating_sub(1) {
            m[i] = fdiv(ys[i + 1] - ys[i - 1], xs[i + 1] - xs[i - 1])?;
        }
    }
    let mut out = Vec::with_capacity(n.saturating_sub(1));
    for i in 0..n - 1 {
        let h = xs[i + 1] - xs[i];
        let dy = ys[i + 1] - ys[i];
        let c = match interp {
            Interp::Constant => [ys[i], 0.0, 0.0, 0.0],
            Interp::Linear => [ys[i], fdiv(dy, h)?, 0.0, 0.0],
            _ => [
                ys[i],
                m[i],
                fdiv(fdiv(3.0 * dy, h)? - 2.0 * m[i] - m[i + 1], h)?,
                fdiv(m[i] + m[i + 1] - fdiv(2.0 * dy, h)?, h * h)?,
            ],
        };
        out.push((xs[i], xs[i + 1], c));
    }
    Ok(out)
}

fn key_at(keys: &F<Vec<Key>>, last: bool, j: usize) -> Result<f64> {
    let keys = keys.as_ref().map_err(Clone::clone)?;
    let k = if last { keys.last() } else { keys.first() };
    k.ok_or_else(|| Error::Index("list index out of range".into()))?[j].clone()
}

pub fn spline(keys: &F<Vec<Key>>, interpolation: &F<Interp>, x: Num) -> Result<f64> {
    let pieces = segments(keys, interpolation)?;
    if x <= key_at(keys, false, 0)? {
        return key_at(keys, false, 1);
    }
    if x >= key_at(keys, true, 0)? {
        return key_at(keys, true, 1);
    }
    for (x0, x1, [c0, c1, c2, c3]) in pieces {
        if x <= x1 {
            let u = (x - x0).f();
            return Ok(c0 + u * (c1 + u * (c2 + u * c3)));
        }
    }
    key_at(keys, true, 1)
}

// ------------------------------------------------------------------ evaluation

fn op_of(inp: &Input) -> Result<&Op> {
    inp.op.as_ref().map_err(Clone::clone)
}

fn unknown_op(op: &Op) -> Error {
    let r = match op {
        Op::Add => "'add'".to_string(),
        Op::Multiply => "'multiply'".into(),
        Op::Divide => "'divide'".into(),
        Op::Spline => "'spline'".into(),
        Op::Other(r) => r.clone(),
    };
    Error::Formula(format!("unknown op {r}"))
}

fn field<T: Clone>(f: &F<T>) -> Result<T> {
    f.clone()
}

/// What one input contributes when its source has the value x.
pub fn input_value(inp: &Input, x: Num) -> Result<Num> {
    match op_of(inp)? {
        Op::Spline => Ok(Float(spline(&inp.keys, &inp.interpolation, x)?)),
        Op::Add | Op::Multiply => Ok(field(&inp.scalar)? * x + field(&inp.addend)?),
        other => Err(unknown_op(other)),
    }
}

/// `min(max(v, lo), hi)`
fn clamp(v: Num, lo: Num, hi: Num) -> Num {
    num::min(num::max(v, lo), hi)
}

/// A control's value from its inputs' contributions (same order as its inputs); `value`: its own value.
pub fn combine(value: Num, control: &Control, contributions: &[Num]) -> Result<Num> {
    let mut total = value;
    let mut factor = Float(1.0);
    for (inp, &c) in field(&control.inputs)?.iter().zip(contributions) {
        if *op_of(inp)? == Op::Multiply {
            factor = factor * c;
        } else {
            total = total + c;
        }
    }
    let mut v = total * factor;
    if field(&control.clamped)? {
        v = clamp(v, field(&control.min)?, field(&control.max)?);
    }
    Ok(v)
}

fn unknown(names: &dyn Names, cid: Id) -> FErr {
    formula_err(format!("unknown control {}", names.repr(cid)))
}

fn cycle(names: &dyn Names, cid: Id) -> FErr {
    formula_err(format!("cycle through control {}", names.repr(cid)))
}

/// Values of every control, or with `roots` (control ids) of those and the controls they read, in the order they
/// were found. `read_source(index)` gives the value of a source that is not a control (a bone channel); `own` maps
/// control ids to own values that replace their `value` (sliders set to other values). FormulaError on cycles and
/// unknown controls.
pub fn evaluate(
    controls: &mut dyn Controls,
    read_source: &mut dyn FnMut(usize) -> FResult<Num>,
    own: &HashMap<Id, F<Num>>,
    roots: Option<&[Id]>,
    names: &dyn Names,
) -> FResult<Vec<(Id, Num)>> {
    struct St<'a> {
        values: HashMap<Id, Num>,
        out: Vec<(Id, Num)>,
        active: HashSet<Id>,
        own: &'a HashMap<Id, F<Num>>,
    }
    fn value_of(
        st: &mut St,
        cid: Id,
        controls: &mut dyn Controls,
        read_source: &mut dyn FnMut(usize) -> FResult<Num>,
        names: &dyn Names,
    ) -> FResult<Num> {
        if let Some(&v) = st.values.get(&cid) {
            return Ok(v);
        }
        let Some(c) = controls.get(cid)? else { return Err(unknown(names, cid)) };
        if !st.active.insert(cid) {
            return Err(cycle(names, cid));
        }
        let inputs = field(&c.inputs)?;
        let mut contributions = Vec::with_capacity(inputs.len());
        for inp in &inputs {
            let x = match field(&inp.source)? {
                Source::Control(sub) => value_of(st, sub, controls, read_source, names)?,
                Source::Other(i) => read_source(i)?,
            };
            contributions.push(input_value(inp, x)?);
        }
        st.active.remove(&cid);
        let value = match st.own.get(&cid) {
            Some(v) => v.clone()?,
            None => field(&c.value)?,
        };
        let v = combine(value, &c, &contributions)?;
        st.values.insert(cid, v);
        st.out.push((cid, v));
        Ok(v)
    }
    let mut st = St { values: HashMap::new(), out: Vec::new(), active: HashSet::new(), own };
    let ids = match roots {
        Some(r) => r.to_vec(),
        None => controls.ids()?,
    };
    for cid in ids {
        value_of(&mut st, cid, controls, read_source, names)?;
    }
    Ok(st.out)
}

/// Control ids with every control after the controls it reads (FormulaError on cycles).
pub fn order(controls: &mut dyn Controls, names: &dyn Names) -> FResult<Vec<Id>> {
    fn visit(
        cid: Id,
        controls: &mut dyn Controls,
        done: &mut HashSet<Id>,
        active: &mut HashSet<Id>,
        out: &mut Vec<Id>,
        names: &dyn Names,
    ) -> FResult<()> {
        if done.contains(&cid) {
            return Ok(());
        }
        if !active.insert(cid) {
            return Err(cycle(names, cid));
        }
        let c = controls.get(cid)?.ok_or(FErr::Key(cid))?;
        for inp in field(&c.inputs)? {
            if let Source::Control(sub) = field(&inp.source)? {
                if controls.get(sub)?.is_none() {
                    return Err(unknown(names, sub));
                }
                visit(sub, controls, done, active, out, names)?;
            }
        }
        active.remove(&cid);
        done.insert(cid);
        out.push(cid);
        Ok(())
    }
    let (mut done, mut active, mut out) = (HashSet::new(), HashSet::new(), Vec::new());
    for cid in controls.ids()? {
        visit(cid, controls, &mut done, &mut active, &mut out, names)?;
    }
    Ok(out)
}

// ------------------------------------------------------------------ folding

/// A node as `fold` makes it: a constant, or the record (its inputs the caller's input records, by index)
#[derive(Clone, Debug, PartialEq)]
pub enum Folding {
    Const(f64),
    Node { value: f64, own: bool, factor: f64, clamped: bool, min: f64, max: f64, inputs: Vec<usize> },
}

/// Fold what depends neither on the pose nor on a slider: the node of each root and of every control they read, in
/// the order they were found. A node is a constant (the control reads no bone and no slider, or a constant factor of
/// 0 cancels what it reads) or own value (0 for a slider) plus constant additive inputs, whether the slider's own
/// value is added as a variable (`own`, see spec/FORMAT.md "Sliders"), product of the constant multiplicative inputs,
/// and the inputs that are still live (sources: bones or non-constant controls). Its value is
/// clamp((own variable + value + live additive inputs) * factor * live multiplicative inputs). `sliders`: the ids of
/// the slider controls.
pub fn fold(controls: &mut dyn Controls, roots: &[Id], sliders: &HashSet<Id>, names: &dyn Names) -> FResult<Vec<(Id, Folding)>> {
    struct St {
        memo: HashMap<Id, Folding>,
        out: Vec<Id>,
        active: HashSet<Id>,
    }
    fn node(st: &mut St, cid: Id, controls: &mut dyn Controls, sliders: &HashSet<Id>, names: &dyn Names) -> FResult<Folding> {
        if let Some(n) = st.memo.get(&cid) {
            return Ok(n.clone());
        }
        let Some(c) = controls.get(cid)? else { return Err(unknown(names, cid)) };
        if !st.active.insert(cid) {
            return Err(cycle(names, cid));
        }
        let own = sliders.contains(&cid);
        let mut base = if own { 0.0 } else { field(&c.value)?.f() };
        let mut factor = 1.0f64;
        let mut live = Vec::new();
        for inp in field(&c.inputs)? {
            if let Source::Control(sub) = field(&inp.source)? {
                if let Folding::Const(s) = node(st, sub, controls, sliders, names)? {
                    let v = input_value(&inp, Float(s))?.f();
                    if *op_of(&inp)? == Op::Multiply {
                        factor *= v;
                    } else {
                        base += v;
                    }
                    continue;
                }
            }
            live.push(inp.origin.expect("a control's inputs are the caller's"));
        }
        st.active.remove(&cid);
        let n = if factor == 0.0 || !(!live.is_empty() || own) {
            let mut v = if factor == 0.0 { 0.0 } else { base * factor };
            if field(&c.clamped)? {
                v = num::min_f(num::max_f(v, field(&c.min)?.f()), field(&c.max)?.f());
            }
            Folding::Const(v)
        } else {
            Folding::Node {
                value: base,
                own,
                factor,
                clamped: field(&c.clamped)?,
                min: field(&c.min)?.f(),
                max: field(&c.max)?.f(),
                inputs: live,
            }
        };
        st.memo.insert(cid, n.clone());
        st.out.push(cid);
        Ok(n)
    }
    let mut st = St { memo: HashMap::new(), out: Vec::new(), active: HashSet::new() };
    for &cid in roots {
        node(&mut st, cid, controls, sliders, names)?;
    }
    Ok(st.out.into_iter().map(|id| (id, st.memo[&id].clone())).collect())
}

// ------------------------------------------------------------------ Blender expressions

/// A number for a simple expression: no exponent notation, negative numbers in parentheses. With `digits` (Python's
/// truthy: not 0), rounded to that many significant digits.
pub fn num_expr(x: f64, digits: Option<i64>) -> Result<String> {
    if x == 0.0 {
        return Ok("0.0".into());
    }
    let mut x = x;
    match digits {
        Some(d) if d < 0 => return Err(Error::Value("Format specifier missing precision".into())),
        Some(d) if d > 0 => x = num::round_digits(x, d as usize),
        _ => {}
    }
    let mut s = num::repr(x);
    if s.contains('e') || s.contains('E') {
        s = num::fixed(x, 20).trim_end_matches('0').to_string();
        if s.ends_with('.') {
            s.push('0');
        }
    }
    Ok(if x < 0.0 { format!("({s})") } else { s })
}

/// `s` as an operand: unchanged when it is a name, a number or wholly enclosed in one pair of parentheses (a
/// function call included), else parenthesized.
pub fn atom(s: &str) -> String {
    // str.isalnum() of `t` with "_" as a letter (and "." as a digit when `dots`)
    let alnum = |t: &str, dots: bool| !t.is_empty() && t.chars().all(|c| c == '_' || (dots && c == '.') || c.is_alphanumeric());
    if alnum(s, true) {
        return s.to_string();
    }
    let chars: Vec<char> = s.chars().collect();
    let Some(start) = chars.iter().position(|&c| c == '(') else {
        return format!("({s})");
    };
    let prefix: String = chars[..start].iter().collect();
    if !s.ends_with(')') || (!alnum(&prefix, false) && start != 0) {
        return format!("({s})");
    }
    let mut depth = 0i64;
    for (i, &ch) in chars.iter().enumerate().skip(start) {
        if ch == '(' {
            depth += 1;
        } else if ch == ')' {
            depth -= 1;
            if depth == 0 && i != chars.len() - 1 {
                return format!("({s})");
            }
        }
    }
    s.to_string()
}

/// Coefficients of c0 + c1 u + c2 u^2 + c3 u^3, u = v - b, as a polynomial in v (v within `width` of b).
fn expand(c: [f64; 4], b: f64, width: f64) -> Result<[f64; 4]> {
    let [c0, c1, c2, c3] = c;
    let b3 = num::float_pow(b, 3.0)?;
    let p = [c0 - c1 * b + c2 * b * b - c3 * b3, c1 - 2.0 * c2 * b + 3.0 * c3 * b * b, c2 - 3.0 * c3 * b, c3];
    let reach = num::max_f(1.0, b.abs() + width);
    let mut size = f64::NAN;
    for (k, x) in c.iter().enumerate() {
        let t = x.abs() * num::float_pow(reach, k as f64)?;
        size = if k == 0 { t } else { num::max_f(size, t) };
    }
    // rounding left over from cancelled terms: a term that stays below 1e-12 of the largest over the piece
    let mut out = p;
    for (k, x) in p.iter().enumerate() {
        if x.abs() * num::float_pow(reach, k as f64)? <= 1e-12 * size {
            out[k] = 0.0;
        }
    }
    Ok(out)
}

/// p[0] + p[1] v + p[2] v^2 + p[3] v^3 in Horner form, zero coefficients left out.
fn horner(p: &[f64; 4], var: &str, digits: Option<i64>) -> Result<String> {
    let d = (0..4).filter(|&k| p[k] != 0.0).max().unwrap_or(0);
    let mut expr = num_expr(p[d], digits)?;
    for k in (0..d).rev() {
        let inner = format!("{var}*{}", atom(&expr));
        expr = if p[k] == 0.0 { inner } else { format!("{}+{inner}", num_expr(p[k], digits)?) };
    }
    Ok(atom(&expr))
}

/// The spline of a source whose Daz value is `scale * var`, as an expression in `var` (exact: the knots and slopes
/// are rescaled, the pieces stay the same cubics; `digits` rounds the numbers written).
pub fn spline_expression(keys: &F<Vec<Key>>, interpolation: &F<Interp>, var: &str, scale: Num, digits: Option<i64>) -> Result<String> {
    if scale == 0.0 {
        return Err(Error::Formula("scale must not be 0".into()));
    }
    let pieces = segments(keys, interpolation)?;
    let first = key_at(keys, false, 1)?;
    let last = key_at(keys, true, 1)?;
    let n = |x: f64| num_expr(x, digits);
    if pieces.is_empty() {
        return n(first);
    }
    // var = x / scale and u = x - x0 = scale * (var - x0 / scale), so c_k u^k = c_k scale^k (var - x0 / scale)^k
    let s = scale.f();
    let s3 = num::pow(scale, Num::Int(3))?;
    let conv: Vec<(f64, f64, [f64; 4])> = pieces
        .iter()
        .map(|&(x0, x1, [c0, c1, c2, c3])| (x0 / s, x1 / s, [c0, (c1 * scale).f(), (c2 * scale * scale).f(), (c3 * s3).f()]))
        .collect();
    let (ordered, low_value, high_value, start): (Vec<(f64, f64, [f64; 4])>, f64, f64, f64) = if scale > 0.0 {
        (conv.clone(), first, last, conv[0].0)
    } else {
        // a piece's upper var bound is x0 / scale
        (conv.iter().rev().map(|&(base, _, c)| (base, base, c)).collect(), last, first, conv[conv.len() - 1].1)
    };
    let mut expr = n(high_value)?;
    for &(base, hi, c) in ordered.iter().rev() {
        let piece = if base.abs() <= EXPAND_LIMIT {
            horner(&expand(c, base, (hi - base).abs())?, var, digits)?
        } else {
            let u = format!("({var}-{})", n(base)?);
            horner(&c, &u, digits)?
        };
        expr = format!("({piece} if {var}<={} else {expr})", n(hi)?);
    }
    Ok(format!("({} if {var}<={} else {expr})", n(low_value)?, n(start)?))
}

pub fn input_expression(inp: &Input, var: &str, scale: Num, digits: Option<i64>) -> Result<String> {
    match op_of(inp)? {
        Op::Spline => spline_expression(&inp.keys, &inp.interpolation, var, scale, digits),
        Op::Add | Op::Multiply | Op::Divide => {
            let k = field(&inp.scalar)? * scale;
            let term = if k == 1.0 { var.to_string() } else { format!("{}*{var}", num_expr(k.f(), digits)?) };
            let addend = field(&inp.addend)?;
            Ok(if addend == Num::Int(0) { term } else { format!("({term}+{})", num_expr(addend.f(), digits)?) })
        }
        other => Err(unknown_op(other)),
    }
}

/// What `var_of` is asked for: a slider's own value, a cut control, or a source that is not a control (by index)
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum VarReq {
    Slider(Id),
    Control(Id),
    Source(usize),
}

fn node_of(folded: &mut dyn Folded, local: &HashMap<Id, Rc<FNode>>, id: Id) -> FResult<Rc<FNode>> {
    match local.get(&id) {
        Some(n) => Ok(n.clone()),
        None => folded.node(id),
    }
}

/// The value of `cid` (a node of `fold`) as one simple expression, the controls it reads inlined except those in
/// `cut`. `var_of(request)` gives (variable name, scale) with the source's Daz value = scale * variable, for a bone
/// source, a slider's own value and a control in `cut` (computed elsewhere). A spline must read a bone, a constant or
/// a cut control (its variable appears in every piece); FormulaError otherwise.
pub fn folded_expression(
    folded: &mut dyn Folded,
    cid: Id,
    var_of: &mut dyn FnMut(VarReq) -> FResult<(String, Num)>,
    digits: Option<i64>,
    cut: &HashSet<Id>,
    names: &dyn Names,
) -> FResult<String> {
    expression(folded, &HashMap::new(), cid, var_of, digits, cut, names)
}

fn expression(
    folded: &mut dyn Folded,
    local: &HashMap<Id, Rc<FNode>>,
    cid: Id,
    var_of: &mut dyn FnMut(VarReq) -> FResult<(String, Num)>,
    digits: Option<i64>,
    cut: &HashSet<Id>,
    names: &dyn Names,
) -> FResult<String> {
    let node = node_of(folded, local, cid)?;
    let n = match &*node {
        FNode::Const(x) => return Ok(num_expr(*x, digits)?),
        FNode::Node(n) => n,
    };
    let (mut adds, mut mults, mut divs) = (Vec::new(), Vec::new(), Vec::new());
    if field(&n.own)? {
        let (var, scale) = var_of(VarReq::Slider(cid))?;
        adds.push(if scale == 1.0 { var } else { format!("{}*{var}", num_expr(scale.f(), digits)?) });
    }
    for inp in field(&n.inputs)? {
        let (var, scale) = match field(&inp.source)? {
            Source::Control(sub) if cut.contains(&sub) => var_of(VarReq::Control(sub))?,
            Source::Control(sub) => {
                if *op_of(&inp)? == Op::Spline {
                    return Err(formula_err(format!(
                        "{}: a spline of control {} cannot be inlined",
                        names.str(cid),
                        names.repr(sub)
                    )));
                }
                (atom(&expression(folded, local, sub, var_of, digits, cut, names)?), Float(1.0))
            }
            Source::Other(i) => var_of(VarReq::Source(i))?,
        };
        let e = input_expression(&inp, &var, scale, digits)?;
        match op_of(&inp)? {
            Op::Divide => divs.push(e),
            Op::Multiply => mults.push(e),
            _ => adds.push(e),
        }
    }
    let value = field(&n.value)?;
    let mut parts = if value != Num::Int(0) { vec![num_expr(value.f(), digits)?] } else { vec![] };
    parts.extend(adds);
    let mut expr = if parts.is_empty() { "0.0".to_string() } else { parts.join("+") };
    let factor = field(&n.factor)?;
    let mut factors = if factor != 1.0 { vec![num_expr(factor.f(), digits)?] } else { vec![] };
    factors.extend(mults);
    if !factors.is_empty() && expr == "1.0" {
        // a product (product_node)
        expr = factors.iter().map(|f| atom(f)).collect::<Vec<_>>().join("*");
    } else if !factors.is_empty() {
        expr = std::iter::once(atom(&expr)).chain(factors.iter().map(|f| atom(f))).collect::<Vec<_>>().join("*");
    }
    if !divs.is_empty() {
        expr = atom(&expr) + &divs.iter().map(|d| format!("/{}", atom(d))).collect::<String>();
    }
    if field(&n.clamped)? {
        expr = format!("clamp({expr},{},{})", num_expr(field(&n.min)?.f(), digits)?, num_expr(field(&n.max)?.f(), digits)?);
    }
    Ok(expr)
}

/// `sum_node`'s result: a constant, or a node's value and its added inputs (control id, scalar)
#[derive(Clone, Debug, PartialEq)]
pub enum Summed {
    Const(f64),
    Node { value: f64, inputs: Vec<(Id, f64)> },
}

/// A node like those of `fold` for `constant + sum of scalar * control` over `terms` [(scalar, control id)]: what an
/// importer drives from several controls (a Blender channel made of Daz channels, units converted). Constant controls
/// are added to the constant; a constant when nothing is live.
pub fn sum_node(folded: &mut dyn Folded, terms: &[(Num, Id)], constant: Num) -> FResult<Summed> {
    let mut constant = constant;
    let mut inputs = Vec::new();
    for &(scalar, cid) in terms {
        match &*folded.node(cid)? {
            FNode::Const(n) => constant = constant + scalar * *n,
            FNode::Node(_) if scalar != 0.0 => inputs.push((cid, scalar.f())),
            FNode::Node(_) => {}
        }
    }
    Ok(if inputs.is_empty() { Summed::Const(constant.f()) } else { Summed::Node { value: constant.f(), inputs } })
}

/// `product_node`'s result: a constant, or a node's factor and its inputs (op multiply or divide, control id)
#[derive(Clone, Debug, PartialEq)]
pub enum Product {
    Const(f64),
    Node { factor: f64, inputs: Vec<(bool, Id)> },
}

/// A node like those of `fold` for the product of the controls `factors` divided by the controls `divisors`: what an
/// importer scales a bone by (spec/FORMAT.md "Sliders", scale channels). Constant controls are folded into a constant
/// factor; a constant when nothing is live. Its inputs use the op "divide" (`true` here), which only such nodes have.
pub fn product_node(folded: &mut dyn Folded, factors: &[Id], divisors: &[Id], names: &dyn Names) -> FResult<Product> {
    let mut k = 1.0f64;
    let mut inputs = Vec::new();
    for (divide, ids) in [(false, factors), (true, divisors)] {
        for &cid in ids {
            match &*folded.node(cid)? {
                FNode::Const(n) => {
                    if divide && *n == 0.0 {
                        return Err(formula_err(format!("control {} is 0 and divides", names.repr(cid))));
                    }
                    k = if divide { k / n } else { k * n };
                }
                FNode::Node(_) => inputs.push((divide, cid)),
            }
        }
    }
    Ok(if inputs.is_empty() { Product::Const(k) } else { Product::Node { factor: k, inputs } })
}

/// The value of a node for control values `values(id)` and bone sources read as 0: what a driver made from it gives.
/// Splines of bones are not supported (ValueError).
pub fn node_value(node: &FNode, values: &mut dyn FnMut(Id) -> FResult<Num>) -> FResult<Num> {
    let n = match node {
        FNode::Const(x) => return Ok(Float(*x)),
        FNode::Node(n) => n,
    };
    let mut total = field(&n.value)?;
    let mut factor = field(&n.factor)?;
    if field(&n.own)? {
        return Err(FErr::E(Error::Value("a slider's own node: read its value from `values`".into())));
    }
    for inp in field(&n.inputs)? {
        let Source::Control(sub) = field(&inp.source)? else {
            return Err(FErr::E(Error::Value("node_value reads controls only".into())));
        };
        let op = op_of(&inp)?.clone();
        let x = if op != Op::Divide {
            input_value(&inp, values(sub)?)?
        } else {
            field(&inp.scalar)? * values(sub)? + field(&inp.addend)?
        };
        match op {
            Op::Multiply => factor = factor * x,
            Op::Divide => factor = factor.div(x)?,
            _ => total = total + x,
        }
    }
    let mut v = total * factor;
    if field(&n.clamped)? {
        v = clamp(v, field(&n.min)?, field(&n.max)?);
    }
    Ok(v)
}

pub fn variable_name(i: i64) -> Result<String> {
    const LETTERS: &[u8; 26] = b"abcdefghijklmnopqrstuvwxyz";
    if i < 26 {
        if i < -26 {
            return Err(Error::Index("string index out of range".into()));
        }
        return Ok((LETTERS[i.rem_euclid(26) as usize] as char).to_string());
    }
    Ok(format!("v{i}"))
}

/// What `keyof` is asked for: a slider's own value or a source that is not a control (by index)
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum KeyReq {
    Slider(Id),
    Source(usize),
}

/// A driver: its expression and {variable: key}
pub type Driver = (String, Vec<(String, Id)>);

/// The callbacks of `plan_drivers`: `keyof(request)` gives (key, scale) for a bone source or a slider's own value,
/// the variable standing for the key and the source's Daz value = scale * variable; `control_key(id)` interns the
/// key of a cut control, ("control", id); `split_id(cid, k)` the id of `cid`'s partial sum k, "<cid>#<k>"
pub struct DriverKeys<'a> {
    pub keyof: &'a mut dyn FnMut(KeyReq) -> FResult<(Id, Num)>,
    pub control_key: &'a mut dyn FnMut(Id) -> FResult<Id>,
    pub split_id: &'a mut dyn FnMut(Id, usize) -> FResult<Id>,
}

/// (expression, {variable: key}) for `cid`, its variables named a, b, ... in the order they appear.
fn named(
    folded: &mut dyn Folded,
    local: &HashMap<Id, Rc<FNode>>,
    cid: Id,
    keys: &mut DriverKeys,
    digits: Option<i64>,
    cut: &HashSet<Id>,
    names: &dyn Names,
) -> FResult<Driver> {
    let mut found: Vec<(Id, String)> = Vec::new();
    let mut var_of = |req: VarReq| -> FResult<(String, Num)> {
        let (key, scale) = match req {
            VarReq::Control(id) => ((keys.control_key)(id)?, Float(1.0)),
            VarReq::Slider(id) => (keys.keyof)(KeyReq::Slider(id))?,
            VarReq::Source(i) => (keys.keyof)(KeyReq::Source(i))?,
        };
        if let Some((_, v)) = found.iter().find(|(k, _)| *k == key) {
            return Ok((v.clone(), scale));
        }
        let v = variable_name(found.len() as i64)?;
        found.push((key, v.clone()));
        Ok((v, scale))
    };
    let expr = expression(folded, local, cid, &mut var_of, digits, cut, names)?;
    Ok((expr, found.into_iter().map(|(k, v)| (v, k)).collect()))
}

/// Share the added inputs of node `cid` out to 2 new nodes "<cid>#1", "<cid>#2" (partial sums) and make `cid` read
/// those instead; its own value, constant, factor, multiply inputs and clamp stay. Returns the new ids, [] when there
/// is nothing to share out. Changes `local` (plan_drivers' own copy).
fn split(
    folded: &mut dyn Folded,
    local: &mut HashMap<Id, Rc<FNode>>,
    cid: Id,
    keys: &mut DriverKeys,
) -> FResult<Vec<Id>> {
    let node = node_of(folded, local, cid)?;
    let FNode::Node(n) = &*node else {
        return Err(FErr::E(Error::Type("'float' object is not subscriptable".into())));
    };
    let all = field(&n.inputs)?;
    let mut adds = Vec::new();
    let mut inputs = Vec::new();
    for inp in &all {
        if matches!(op_of(inp)?, Op::Multiply | Op::Divide) {
            inputs.push(inp.clone());
        } else {
            adds.push(inp.clone());
        }
    }
    if adds.len() < 2 {
        return Ok(vec![]);
    }
    let size = adds.len().div_ceil(2);
    let mut ids = Vec::new();
    for (k, chunk) in adds.chunks(size).enumerate() {
        let pid = (keys.split_id)(cid, k + 1)?;
        let part = Node {
            value: Ok(Float(0.0)),
            own: Ok(false),
            factor: Ok(Float(1.0)),
            clamped: Ok(false),
            min: Ok(Float(0.0)),
            max: Ok(Float(0.0)),
            inputs: Ok(chunk.to_vec()),
        };
        local.insert(pid, Rc::new(FNode::Node(part)));
        ids.push(pid);
        inputs.push(Input::made(Op::Add, pid, 1.0));
    }
    let mut changed = n.clone();
    changed.inputs = Ok(inputs);
    local.insert(cid, Rc::new(FNode::Node(changed)));
    Ok(ids)
}

/// Simple expressions for Blender drivers of `targets` (ids of nodes in `folded`, controls or `sum_node`s added to it),
/// each at most `limit` characters. The controls a target reads are inlined, with 10, 8 or 7 significant digits; when
/// even 7 are too long, or a spline reads a control, that control is "cut": computed by a driver of its own and read
/// as a variable (the longest one first, until the expression fits). A node that is still too long with every control
/// it reads cut (Genesis 9's lip centres read some 25 sliders) gets its added inputs shared out to partial sums
/// "<id>#1", "<id>#2", ..., cut controls like the others (`split`, again as long as needed).
///
/// Returns (drivers, cut): `drivers` maps every target and every cut control to (expression, {variable: key}), the
/// key of a cut control being ("control", id); `cut` lists the cut controls, each after the cut controls it reads.
/// FormulaError when an expression cannot be made short enough (a single input longer than `limit`, such as a spline
/// with many keys).
pub fn plan_drivers(
    folded: &mut dyn Folded,
    targets: &[Id],
    keys: &mut DriverKeys,
    limit: i64,
    names: &dyn Names,
) -> FResult<(Vec<(Id, Driver)>, Vec<Id>)> {
    struct St {
        local: HashMap<Id, Rc<FNode>>,
        order: Vec<Id>,
        seen: HashSet<Id>,
        done: HashMap<Id, Driver>,
        cut: HashSet<Id>,
    }
    fn is_const(folded: &mut dyn Folded, st: &St, id: Id) -> FResult<bool> {
        Ok(matches!(&*node_of(folded, &st.local, id)?, FNode::Const(_)))
    }
    fn inputs_of(folded: &mut dyn Folded, st: &St, id: Id) -> FResult<Vec<Input>> {
        match &*node_of(folded, &st.local, id)? {
            FNode::Node(n) => Ok(field(&n.inputs)?),
            FNode::Const(_) => Err(FErr::E(Error::Type("'float' object is not subscriptable".into()))),
        }
    }
    fn control_of(inp: &Input) -> FResult<Option<Id>> {
        Ok(match field(&inp.source)? {
            Source::Control(id) => Some(id),
            Source::Other(_) => None,
        })
    }
    fn kids_of(folded: &mut dyn Folded, st: &St, cid: Id) -> FResult<Vec<Id>> {
        let mut out = Vec::new();
        for inp in inputs_of(folded, st, cid)? {
            if let Some(sub) = control_of(&inp)? {
                if !is_const(folded, st, sub)? && !out.contains(&sub) {
                    out.push(sub);
                }
            }
        }
        Ok(out)
    }
    fn solve(folded: &mut dyn Folded, st: &mut St, cid: Id, keys: &mut DriverKeys, limit: i64, names: &dyn Names) -> FResult<()> {
        if !st.seen.insert(cid) {
            return Ok(());
        }
        if is_const(folded, st, cid)? {
            return Ok(());
        }
        for sub in kids_of(folded, st, cid)? {
            solve(folded, st, sub, keys, limit, names)?;
        }
        for inp in inputs_of(folded, st, cid)? {
            if let Some(sub) = control_of(&inp)? {
                if *op_of(&inp)? == Op::Spline && !is_const(folded, st, sub)? {
                    st.cut.insert(sub);
                }
            }
        }
        let driver = loop {
            let mut fits = None;
            let mut last_len = 0;
            for digits in [DIGITS, 8, 7] {
                let d = named(folded, &st.local, cid, keys, Some(digits), &st.cut, names)?;
                last_len = d.0.chars().count();
                if last_len as i64 <= limit {
                    fits = Some(d);
                    break;
                }
            }
            if let Some(d) = fits {
                break d;
            }
            // cutting a control that inlines as one variable gains nothing
            let mut best: Option<(Id, usize)> = None;
            for k in kids_of(folded, st, cid)? {
                if st.cut.contains(&k) {
                    continue;
                }
                let len = st.done.get(&k).ok_or(FErr::Key(k))?.0.chars().count();
                if len > 3 && best.is_none_or(|(_, b)| len > b) {
                    best = Some((k, len));
                }
            }
            if let Some((k, _)) = best {
                st.cut.insert(k);
                continue;
            }
            let parts = split(folded, &mut st.local, cid, keys)?;
            if parts.is_empty() {
                return Err(formula_err(format!(
                    "{}: expression of {last_len} characters is longer than {limit}",
                    names.str(cid)
                )));
            }
            for p in parts {
                solve(folded, st, p, keys, limit, names)?;
                st.cut.insert(p);
            }
        };
        st.done.insert(cid, driver);
        st.order.push(cid);
        Ok(())
    }
    let mut st = St { local: HashMap::new(), order: Vec::new(), seen: HashSet::new(), done: HashMap::new(), cut: HashSet::new() };
    for &t in targets {
        solve(folded, &mut st, t, keys, limit, names)?;
    }
    let mut drivers: Vec<(Id, Driver)> = Vec::new();
    let put = |drivers: &mut Vec<(Id, Driver)>, id: Id, d: Driver| match drivers.iter_mut().find(|(k, _)| *k == id) {
        Some(item) => item.1 = d,
        None => drivers.push((id, d)),
    };
    for &t in targets {
        let d = match &*node_of(folded, &st.local, t)? {
            FNode::Const(x) => (num_expr(*x, None)?, vec![]),
            FNode::Node(_) => st.done.get(&t).cloned().ok_or(FErr::Key(t))?,
        };
        put(&mut drivers, t, d);
    }
    let order: Vec<Id> = st.order.iter().copied().filter(|c| st.cut.contains(c)).collect();
    for &c in &order {
        put(&mut drivers, c, st.done[&c].clone());
    }
    Ok((drivers, order))
}

// ------------------------------------------------------------------ records, for callers in Rust (plan item 29.3)

/// Ids interned by value, as a Python dict keys them (a str by its text; equal numbers share one)
#[derive(Default)]
pub struct Interner {
    keys: Vec<Value>,
    index: HashMap<String, Id>,
}

impl Interner {
    fn key(v: &Value) -> String {
        match v {
            Value::Str(s) => format!("s{s}"),
            v => match v.num_or_bool() {
                Some(n) => format!("n{}", num::repr(n.f())),
                None => format!("r{}", v.repr()),
            },
        }
    }

    pub fn intern(&mut self, v: &Value) -> Id {
        let k = Interner::key(v);
        if let Some(&id) = self.index.get(&k) {
            return id;
        }
        let id = self.keys.len();
        self.keys.push(v.clone());
        self.index.insert(k, id);
        id
    }

    /// The id of a key already interned
    pub fn find(&self, v: &Value) -> Option<Id> {
        self.index.get(&Interner::key(v)).copied()
    }

    pub fn value(&self, id: Id) -> &Value {
        &self.keys[id]
    }
}

impl Names for Interner {
    fn repr(&self, id: Id) -> String {
        self.keys[id].repr()
    }
    fn str(&self, id: Id) -> String {
        self.keys[id].py_str()
    }
}

/// Controls as records: `{c["id"]: c for c in controls}` (a later record of an id replaces the earlier one and keeps
/// its place), fields read as the binding reads a Python record's, an error reading one raised where it is used.
/// Sources that are not controls (bone channels) are kept in `sources`, by the index `Source::Other` holds.
#[derive(Default)]
pub struct Records {
    order: Vec<Id>,
    map: HashMap<Id, Rc<Control>>,
    pub records: HashMap<Id, Value>,
    pub sources: Vec<Value>,
}

fn rec_field<'a>(d: &'a Value, key: &str) -> Result<&'a Value> {
    match d {
        Value::Dict(dict) => dict.get(key).ok_or_else(|| Error::Key(key.to_string())),
        v => Err(Error::Type(format!("'{}' object is not subscriptable", v.type_name()))),
    }
}

fn rec_num(v: &Value) -> Result<Num> {
    v.num_or_bool().ok_or_else(|| Error::Type(format!("unsupported operand type for arithmetic: '{}'", v.type_name())))
}

fn rec_items(v: &Value) -> Result<Vec<Value>> {
    match v {
        Value::List(_) | Value::Arr(_) => Ok(v.items().into_owned()),
        Value::Other(o) if o.items.is_some() => Ok(o.items.clone().unwrap_or_default()),
        v => Err(Error::Type(format!("'{}' object is not iterable", v.type_name()))),
    }
}

impl Records {
    /// The controls of a list of Control records
    pub fn new(controls: &[Value], ids: &mut Interner) -> Result<Records> {
        let mut out = Records::default();
        for c in controls {
            let id = ids.intern(rec_field(c, "id")?);
            let control = out.control(c, ids);
            if !out.map.contains_key(&id) {
                out.order.push(id);
            }
            out.map.insert(id, Rc::new(control));
            out.records.insert(id, c.clone());
        }
        Ok(out)
    }

    /// An input record as the crate takes it (`source` interned or kept)
    pub fn input(&mut self, o: &Value, ids: &mut Interner) -> Input {
        let source = rec_field(o, "source").map(|s| match s.get("control") {
            Some(c) => Source::Control(ids.intern(c)),
            None => {
                self.sources.push(s.clone());
                Source::Other(self.sources.len() - 1)
            }
        });
        let parse_op = |v: &Value| match v.as_str().and_then(Op::parse) {
            Some(op) => op,
            None => Op::Other(v.repr()),
        };
        let parse_interp = |v: &Value| match v.as_str().and_then(Interp::parse) {
            Some(i) => i,
            None => Interp::Other(v.repr()),
        };
        let keys = rec_field(o, "keys").cloned().and_then(|k| {
            if !k.truthy() {
                return Ok(vec![]);
            }
            Ok(rec_items(&k)?
                .iter()
                .map(|key| {
                    let at = |i: usize| -> Result<f64> {
                        let xs = rec_items(key)?;
                        Ok(rec_num(xs.get(i).ok_or_else(|| Error::Index("list index out of range".into()))?)?.f())
                    };
                    [at(0), at(1)]
                })
                .collect())
        });
        Input {
            origin: None,
            op: rec_field(o, "op").map(parse_op),
            source,
            scalar: rec_field(o, "scalar").and_then(rec_num),
            addend: rec_field(o, "addend").and_then(rec_num),
            keys,
            interpolation: rec_field(o, "interpolation").map(parse_interp),
        }
    }

    fn control(&mut self, c: &Value, ids: &mut Interner) -> Control {
        let inputs = rec_field(c, "inputs").and_then(rec_items).map(|l| l.iter().map(|i| self.input(i, ids)).collect());
        Control {
            value: rec_field(c, "value").and_then(rec_num),
            clamped: rec_field(c, "clamped").map(Value::truthy),
            min: rec_field(c, "min").and_then(rec_num),
            max: rec_field(c, "max").and_then(rec_num),
            inputs,
        }
    }

    /// `controls[id]`
    pub fn get_control(&self, id: Id) -> Option<&Rc<Control>> {
        self.map.get(&id)
    }
}

impl Controls for Records {
    fn ids(&mut self) -> FResult<Vec<Id>> {
        Ok(self.order.clone())
    }

    fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>> {
        Ok(self.map.get(&id).cloned())
    }
}

/// An FErr as the error it stands for (a KeyError names the caller's key)
pub fn error_of(e: FErr, ids: &Interner, raised: Option<Error>) -> Error {
    match e {
        FErr::E(e) => e,
        FErr::Key(id) => Error::Key(ids.value(id).py_str()),
        FErr::Callback => raised.unwrap_or_else(|| Error::Value("formula: lost error".into())),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::num::Int;

    struct Ids(Vec<String>);

    impl Names for Ids {
        fn repr(&self, id: Id) -> String {
            format!("'{}'", self.0[id])
        }
        fn str(&self, id: Id) -> String {
            self.0[id].clone()
        }
    }

    struct Map(Vec<Id>, HashMap<Id, Rc<Control>>);

    impl Controls for Map {
        fn ids(&mut self) -> FResult<Vec<Id>> {
            Ok(self.0.clone())
        }
        fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>> {
            Ok(self.1.get(&id).cloned())
        }
    }

    fn add(src: Source, scalar: f64, origin: usize) -> Input {
        Input {
            origin: Some(origin),
            op: Ok(Op::Add),
            source: Ok(src),
            scalar: Ok(Float(scalar)),
            addend: Ok(Int(0)),
            keys: Err(Error::Key("keys".into())),
            interpolation: Err(Error::Key("interpolation".into())),
        }
    }

    fn control(value: f64, inputs: Vec<Input>) -> Rc<Control> {
        Rc::new(Control { value: Ok(Float(value)), clamped: Ok(false), min: Ok(Int(0)), max: Ok(Int(1)), inputs: Ok(inputs) })
    }

    #[test]
    fn splines() {
        let keys: F<Vec<Key>> = Ok(vec![[Ok(0.0), Ok(0.0)], [Ok(1.0), Ok(1.0)], [Ok(2.0), Ok(0.0)]]);
        let tcb = Ok(Interp::Tcb);
        assert_eq!(spline(&keys, &tcb, Float(1.0)).unwrap(), 1.0);
        assert_eq!(spline(&keys, &tcb, Float(-1.0)).unwrap(), 0.0);
        assert_eq!(spline(&keys, &Ok(Interp::Linear), Float(0.5)).unwrap(), 0.5);
        let bad = Ok(Interp::Other("'cubic'".into()));
        assert!(matches!(segments(&keys, &bad), Err(Error::Formula(m)) if m == "unknown interpolation 'cubic'"));
        assert!(segments(&Ok(vec![]), &tcb).is_err());
        let e = spline_expression(&keys, &Ok(Interp::Linear), "a", Float(1.0), None).unwrap();
        assert_eq!(e, "(0.0 if a<=0.0 else ((a*1.0) if a<=1.0 else ((2.0+a*(-1.0)) if a<=2.0 else 0.0)))");
    }

    #[test]
    fn numbers_and_atoms() {
        assert_eq!(num_expr(0.0, None).unwrap(), "0.0");
        assert_eq!(num_expr(-2.5, None).unwrap(), "(-2.5)");
        assert_eq!(num_expr(1.25e-7, None).unwrap(), "0.000000125");
        assert!(!num_expr(1e20, None).unwrap().contains('e'));
        assert_eq!(num_expr(1.0 / 3.0, Some(10)).unwrap(), "0.3333333333");
        for (s, want) in [("a", "a"), ("1.5", "1.5"), ("a+b", "(a+b)"), ("(a+b)", "(a+b)"), ("(a)+(b)", "((a)+(b))"),
            ("clamp(a,0.0,1.0)", "clamp(a,0.0,1.0)"), ("x_1", "x_1"), ("-a", "(-a)"), ("a+(b)", "(a+(b))")]
        {
            assert_eq!(atom(s), want, "{s}");
        }
        assert_eq!(variable_name(0).unwrap(), "a");
        assert_eq!(variable_name(26).unwrap(), "v26");
    }

    #[test]
    fn evaluate_fold_and_drivers() {
        let names = Ids(vec!["x".into(), "y".into(), "z".into()]);
        let mut c = Map(
            vec![0, 1, 2],
            HashMap::from([
                (0, control(0.5, vec![])),
                (1, control(0.0, vec![add(Source::Control(0), 2.0, 0), add(Source::Other(0), 1.0, 1)])),
                (2, control(1.0, vec![add(Source::Control(2), 1.0, 2)])),
            ]),
        );
        let mut read = |_i: usize| Ok(Int(0));
        let v = evaluate(&mut c, &mut read, &HashMap::new(), Some(&[1]), &names).unwrap();
        assert_eq!(v.iter().map(|(id, n)| (*id, n.f())).collect::<Vec<_>>(), vec![(0, 0.5), (1, 1.0)]);
        assert!(matches!(evaluate(&mut c, &mut read, &HashMap::new(), Some(&[2]), &names), Err(FErr::E(Error::Formula(m))) if m == "cycle through control 'z'"));
        let f = fold(&mut c, &[1], &HashSet::new(), &names).unwrap();
        assert_eq!(f[0], (0, Folding::Const(0.5)));
        assert_eq!(f[1], (1, Folding::Node { value: 1.0, own: false, factor: 1.0, clamped: false, min: 0.0, max: 1.0, inputs: vec![1] }));
        assert_eq!(order(&mut Map(vec![0, 1], HashMap::from([(0, control(0.0, vec![])), (1, control(0.0, vec![add(Source::Control(0), 1.0, 0)]))])), &names).unwrap(), vec![0, 1]);
    }
}
