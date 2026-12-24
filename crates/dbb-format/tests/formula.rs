// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz ERC formulas: evaluation rules and the Blender expressions built from them. (was tests/test_formula.py)

// Keys and graphs here are made up; the rules themselves were measured on Genesis 9 (`accept daz-check erc`). The
// graphs are written as the Python test wrote its dicts (`Graph`, `C`, `In`) and handed to the crate the way the binding
// (crates/dbb-format-py/src/formula.rs) hands Python records over: control ids interned, bone sources by index, fold's
// nodes holding the caller's input records.

mod common;

use common::*;
use dbb_format::Error;
use dbb_format::formula::{
    self as F, Control, Controls, DriverKeys, FErr, FNode, FResult, Folded, Folding, Id, Input, Interp, KeyReq, Names,
    Node, Op, Product, Source, Summed, VarReq,
};
use dbb_format::num::{Float, Int, Num, degrees, float_pow, max_f, min_f};
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::fmt::Debug;
use std::rc::Rc;

// ------------------------------------------------------------------ checks

/// `assertAlmostEqual(a, b, places=n)`: equal, or round(|a - b|, n) == 0
#[track_caller]
fn places(a: f64, b: f64, n: i32, msg: &str) {
    assert!(a == b || (a - b).abs() < 0.5 * 10f64.powi(-n), "{a} != {b} within {n} places: {msg}");
}

/// `assertAlmostEqual(a, b, delta=d)`
#[track_caller]
fn within(a: f64, b: f64, d: f64, msg: &str) {
    assert!(a == b || (a - b).abs() <= d, "{a} != {b} within {d}: {msg}");
}

/// `assertRaises(F.FormulaError)`
#[track_caller]
fn formula_error<T: Debug>(r: FResult<T>) {
    assert!(matches!(r, Err(FErr::E(Error::Formula(_)))), "expected FormulaError, got {r:?}");
}

/// `len(s)`
fn len(s: &str) -> i64 {
    s.chars().count() as i64
}

// ------------------------------------------------------------------ Blender's simple expressions

#[derive(Clone, Debug)]
enum Tok {
    Num(f64),
    Name(String),
    Op(&'static str),
}

const OPS2: [&str; 4] = ["<=", ">=", "==", "!="];
const OPS1: [&str; 9] = ["+", "-", "*", "/", "(", ")", ",", "<", ">"];
const COMPARISONS: [&str; 6] = ["<", ">", "<=", ">=", "==", "!="];

fn tokens(s: &str) -> Vec<Tok> {
    let b = s.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < b.len() {
        let c = b[i];
        if c == b' ' {
            i += 1;
        } else if c.is_ascii_digit() || c == b'.' {
            let start = i;
            while i < b.len() && (b[i].is_ascii_digit() || b[i] == b'.') {
                i += 1;
            }
            // an exponent, which Python reads too (only_simple_expression_syntax checks there is none)
            if i < b.len() && matches!(b[i], b'e' | b'E') {
                let mut j = i + 1;
                if j < b.len() && matches!(b[j], b'+' | b'-') {
                    j += 1;
                }
                if j < b.len() && b[j].is_ascii_digit() {
                    while j < b.len() && b[j].is_ascii_digit() {
                        j += 1;
                    }
                    i = j;
                }
            }
            out.push(Tok::Num(s[start..i].parse().unwrap_or_else(|e| panic!("{e}: {s}"))));
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let start = i;
            while i < b.len() && (b[i].is_ascii_alphanumeric() || b[i] == b'_') {
                i += 1;
            }
            out.push(Tok::Name(s[start..i].to_string()));
        } else if let Some(op) = OPS2.iter().copied().find(|o| s[i..].starts_with(o)) {
            out.push(Tok::Op(op));
            i += 2;
        } else if let Some(op) = OPS1.iter().copied().find(|o| s[i..].starts_with(o)) {
            out.push(Tok::Op(op));
            i += 1;
        } else {
            panic!("invalid syntax at {i}: {s}");
        }
    }
    out
}

enum E {
    Num(f64),
    Var(String),
    Neg(Box<E>),
    Bin(&'static str, Box<E>, Box<E>),
    /// a comparison chain: first operand, then (operator, operand)
    Cmp(Box<E>, Vec<(&'static str, E)>),
    /// `then if cond else other`
    If(Box<E>, Box<E>, Box<E>),
    Call(String, Vec<E>),
}

/// Python's grammar for what formula writes: conditional < comparison < + - < * / < unary - < call, name, number
struct Parser {
    t: Vec<Tok>,
    i: usize,
}

impl Parser {
    fn peek_op(&self) -> Option<&'static str> {
        match self.t.get(self.i) {
            Some(Tok::Op(o)) => Some(*o),
            _ => None,
        }
    }

    fn eat(&mut self, op: &str) -> bool {
        let found = self.peek_op() == Some(op);
        if found {
            self.i += 1;
        }
        found
    }

    fn keyword(&mut self, kw: &str) -> bool {
        let found = matches!(self.t.get(self.i), Some(Tok::Name(n)) if n == kw);
        if found {
            self.i += 1;
        }
        found
    }

    fn test(&mut self) -> E {
        let then = self.comparison();
        if !self.keyword("if") {
            return then;
        }
        let cond = self.comparison();
        assert!(self.keyword("else"), "invalid syntax: expected else");
        let other = self.test();
        E::If(Box::new(then), Box::new(cond), Box::new(other))
    }

    fn comparison(&mut self) -> E {
        let first = self.arith();
        let mut rest = Vec::new();
        while let Some(op) = self.peek_op().filter(|o| COMPARISONS.contains(o)) {
            self.i += 1;
            rest.push((op, self.arith()));
        }
        if rest.is_empty() { first } else { E::Cmp(Box::new(first), rest) }
    }

    fn arith(&mut self) -> E {
        let mut e = self.term();
        while let Some(op) = self.peek_op().filter(|o| *o == "+" || *o == "-") {
            self.i += 1;
            e = E::Bin(op, Box::new(e), Box::new(self.term()));
        }
        e
    }

    fn term(&mut self) -> E {
        let mut e = self.factor();
        while let Some(op) = self.peek_op().filter(|o| *o == "*" || *o == "/") {
            self.i += 1;
            e = E::Bin(op, Box::new(e), Box::new(self.factor()));
        }
        e
    }

    fn factor(&mut self) -> E {
        if self.eat("-") {
            return E::Neg(Box::new(self.factor()));
        }
        if self.eat("+") {
            return self.factor();
        }
        self.primary()
    }

    fn primary(&mut self) -> E {
        let tok = self.t.get(self.i).cloned().expect("invalid syntax: unexpected end");
        self.i += 1;
        match tok {
            Tok::Num(x) => E::Num(x),
            Tok::Name(n) => {
                assert!(n != "if" && n != "else", "invalid syntax: {n}");
                if !self.eat("(") {
                    return E::Var(n);
                }
                let mut args = Vec::new();
                if !self.eat(")") {
                    loop {
                        args.push(self.test());
                        if self.eat(")") {
                            break;
                        }
                        assert!(self.eat(","), "invalid syntax: expected , or )");
                    }
                }
                E::Call(n, args)
            }
            Tok::Op("(") => {
                let e = self.test();
                assert!(self.eat(")"), "invalid syntax: expected )");
                e
            }
            other => panic!("invalid syntax: {other:?}"),
        }
    }
}

fn eval(e: &E, vars: &HashMap<String, f64>) -> f64 {
    match e {
        E::Num(x) => *x,
        E::Var(n) => *vars.get(n).unwrap_or_else(|| panic!("name '{n}' is not defined")),
        E::Neg(a) => -eval(a, vars),
        E::Bin(op, a, b) => {
            let (x, y) = (eval(a, vars), eval(b, vars));
            match *op {
                "+" => x + y,
                "-" => x - y,
                "*" => x * y,
                _ => {
                    assert!(y != 0.0, "float division by zero");
                    x / y
                }
            }
        }
        E::Cmp(first, rest) => {
            let mut left = eval(first, vars);
            for (op, r) in rest {
                let right = eval(r, vars);
                let holds = match *op {
                    "<" => left < right,
                    ">" => left > right,
                    "<=" => left <= right,
                    ">=" => left >= right,
                    "==" => left == right,
                    _ => left != right,
                };
                if !holds {
                    return 0.0;
                }
                left = right;
            }
            1.0
        }
        E::If(then, cond, other) => {
            if eval(cond, vars) != 0.0 {
                eval(then, vars)
            } else {
                eval(other, vars)
            }
        }
        E::Call(f, args) => {
            let a: Vec<f64> = args.iter().map(|x| eval(x, vars)).collect();
            match (f.as_str(), a.as_slice()) {
                // min(max(v, lo), hi)
                ("clamp", &[v, lo, hi]) => min_f(max_f(v, lo), hi),
                ("degrees", &[x]) => degrees(x),
                _ => panic!("unknown call {f}({a:?})"),
            }
        }
    }
}

/// Evaluate a simple expression the way Blender does (Python's syntax and float arithmetic for what formula writes).
#[track_caller]
fn run_expression(expr: &str, vars: &HashMap<String, f64>) -> f64 {
    assert!(expr.chars().all(|c| c.is_ascii_alphanumeric() || "_.+-*/(),<>=! ".contains(c)), "{expr}");
    let mut p = Parser { t: tokens(expr), i: 0 };
    let e = p.test();
    assert_eq!(p.i, p.t.len(), "invalid syntax: {expr}");
    eval(&e, vars)
}

fn vars(pairs: &[(&str, f64)]) -> HashMap<String, f64> {
    pairs.iter().map(|(k, v)| (k.to_string(), *v)).collect()
}

/// `re.search(r"\d[eE][+-]?\d", e)`
fn has_exponent(e: &str) -> bool {
    let b = e.as_bytes();
    (0..b.len()).any(|i| {
        b[i].is_ascii_digit() && b.get(i + 1).is_some_and(|c| matches!(c, b'e' | b'E')) && {
            let j = if b.get(i + 2).is_some_and(|c| matches!(c, b'+' | b'-')) { i + 3 } else { i + 2 };
            b.get(j).is_some_and(|c| c.is_ascii_digit())
        }
    })
}

/// `re.search(rf"\b{w}\b", s).start()`
fn word_at(s: &str, w: &str) -> Option<usize> {
    let b = s.as_bytes();
    let word = |c: u8| c.is_ascii_alphanumeric() || c == b'_';
    let mut from = 0;
    while let Some(k) = s[from..].find(w) {
        let (i, j) = (from + k, from + k + w.len());
        if (i == 0 || !word(b[i - 1])) && (j == b.len() || !word(b[j])) {
            return Some(i);
        }
        from = i + 1;
    }
    None
}

// ------------------------------------------------------------------ graphs as the Python test wrote them

/// a control's source: `{"control": id}` or a bone channel
#[derive(Clone, Debug)]
enum Src {
    C(String),
    Bone(&'static str, &'static str),
}

fn ctl(id: &str) -> Src {
    Src::C(id.to_string())
}

/// `bone(name, axis)`
fn bone(name: &'static str, axis: &'static str) -> Src {
    Src::Bone(name, axis)
}

/// an input record; None: the key is missing
#[derive(Clone, Debug)]
struct In {
    op: &'static str,
    src: Src,
    scalar: Option<Num>,
    addend: Option<Num>,
    keys: Option<Vec<[f64; 2]>>,
    interp: Option<&'static str>,
}

/// `{"op": op, "source": src, "scalar": scalar, "addend": addend}`
fn op(op: &'static str, src: Src, scalar: f64, addend: f64) -> In {
    In { op, src, scalar: Some(Float(scalar)), addend: Some(Float(addend)), keys: None, interp: None }
}

/// `add(cid, scalar, addend)`
fn add(cid: &str, scalar: f64, addend: f64) -> In {
    op("add", ctl(cid), scalar, addend)
}

/// `{"op": "spline", "source": src, "keys": keys, "interpolation": interp}`
fn spl(src: Src, keys: &[[f64; 2]], interp: &'static str) -> In {
    In { op: "spline", src, scalar: None, addend: None, keys: Some(keys.to_vec()), interp: Some(interp) }
}

impl In {
    /// with "scalar" and "addend" too
    fn with(mut self, scalar: f64, addend: f64) -> In {
        self.scalar = Some(Float(scalar));
        self.addend = Some(Float(addend));
        self
    }
}

/// a Control record
#[derive(Clone, Debug)]
struct C {
    value: Num,
    lo: Num,
    hi: Num,
    clamped: bool,
    inputs: Vec<In>,
}

/// `control(value, inputs)` (lo 0.0, hi 1.0, clamped)
fn control(value: f64, inputs: Vec<In>) -> C {
    C { value: Float(value), lo: Float(0.0), hi: Float(1.0), clamped: true, inputs }
}

impl C {
    fn range(mut self, lo: f64, hi: f64) -> C {
        (self.lo, self.hi) = (Float(lo), Float(hi));
        self
    }

    /// lo and hi as Python ints
    fn irange(mut self, lo: i64, hi: i64) -> C {
        (self.lo, self.hi) = (Int(lo), Int(hi));
        self
    }

    fn unclamped(mut self) -> C {
        self.clamped = false;
        self
    }
}

/// `{id: control}` in insertion order
#[derive(Clone, Debug, Default)]
struct Graph(Vec<(String, C)>);

impl Graph {
    fn of(items: Vec<(&str, C)>) -> Graph {
        let mut g = Graph::default();
        for (k, c) in items {
            g.set(k, c);
        }
        g
    }

    /// `g[id] = c`
    fn set(&mut self, id: &str, c: C) {
        match self.0.iter_mut().find(|(k, _)| k == id) {
            Some(slot) => slot.1 = c,
            None => self.0.push((id.to_string(), c)),
        }
    }

    /// `g[id]`
    fn c(&mut self, id: &str) -> &mut C {
        &mut self.0.iter_mut().find(|(k, _)| k == id).unwrap_or_else(|| panic!("KeyError {id}")).1
    }
}

/// `[[float(x), float(y)], ...]`
fn keys(k: &[[f64; 2]]) -> F::F<Vec<F::Key>> {
    Ok(k.iter().map(|&[x, y]| [Ok(x), Ok(y)]).collect())
}

/// an interpolation as the binding reads it (any other value: its repr)
fn interp(s: &str) -> F::F<Interp> {
    Ok(Interp::parse(s).unwrap_or_else(|| Interp::Other(format!("'{s}'"))))
}

// ------------------------------------------------------------------ the caller's side of the crate

/// What the binding interns: a control id (a str), and the keys `slider_key` and plan_drivers make
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
enum Obj {
    Name(String),
    /// ("slider", id)
    Slider(String),
    /// ("control", id)
    Control(String),
    /// ("bone", bone, axis)
    Bone(String, String),
}

type Bone = (&'static str, &'static str);
type Vars = Vec<(String, Obj)>;

const BONES: [Bone; 3] = [("forearm", "y"), ("upperarm", "x"), ("thigh", "z")];

/// `SCALES[(bone, axis)]`
fn scale(b: &str, a: &str) -> f64 {
    match (b, a) {
        ("forearm", "y") | ("thigh", "z") => -degrees(1.0),
        ("upperarm", "x") => degrees(1.0),
        _ => panic!("KeyError ({b}, {a})"),
    }
}

/// `NAMES[(bone, axis)]`: one letter, as the importer names them
fn bone_name(b: &str, a: &str) -> &'static str {
    match (b, a) {
        ("forearm", "y") => "a",
        ("upperarm", "x") => "b",
        ("thigh", "z") => "c",
        _ => panic!("KeyError ({b}, {a})"),
    }
}

/// `pose[(bone, axis)]`
fn at(pose: &[(Bone, f64)], b: &str, a: &str) -> f64 {
    pose.iter().find(|((pb, pa), _)| *pb == b && *pa == a).unwrap_or_else(|| panic!("KeyError ({b}, {a})")).1
}

/// `{id: value}`
fn own(pairs: &[(&str, f64)]) -> Vec<(String, f64)> {
    pairs.iter().map(|(k, v)| (k.to_string(), *v)).collect()
}

fn lookup(own: &[(String, f64)], id: &str) -> f64 {
    own.iter().find(|(k, _)| k == id).unwrap_or_else(|| panic!("KeyError {id}")).1
}

/// `{"preset": ..., "smile": ..., "wide": ...}` drawn in that order
fn face_own(rng: &mut Rng) -> Vec<(String, f64)> {
    vec![
        ("preset".into(), rng.uniform(0.0, 1.0)),
        ("smile".into(), rng.uniform(-1.0, 1.0)),
        ("wide".into(), rng.uniform(-1.5, 1.5)),
    ]
}

/// the caller's controls
struct Ctl {
    ids: Vec<Id>,
    map: HashMap<Id, Rc<Control>>,
}

impl Controls for Ctl {
    fn ids(&mut self) -> FResult<Vec<Id>> {
        Ok(self.ids.clone())
    }

    fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>> {
        Ok(self.map.get(&id).cloned())
    }
}

/// the caller's nodes (`folded`)
#[derive(Default)]
struct Nodes(HashMap<Id, Rc<FNode>>);

impl Nodes {
    fn insert(&mut self, id: Id, n: FNode) {
        self.0.insert(id, Rc::new(n));
    }
}

impl Folded for Nodes {
    fn node(&mut self, id: Id) -> FResult<Rc<FNode>> {
        self.0.get(&id).cloned().ok_or(FErr::Key(id))
    }
}

/// `fold`'s result by control id
#[derive(Debug)]
struct Folds(Vec<(String, Folding)>);

impl Folds {
    fn get(&self, id: &str) -> &Folding {
        &self.0.iter().find(|(k, _)| k == id).unwrap_or_else(|| panic!("KeyError {id}")).1
    }
}

/// `plan_drivers`' result: {id: (expression, {variable: key})} and the cut controls
#[derive(Clone, Debug)]
struct Plan {
    drivers: HashMap<String, (String, Vars)>,
    cut: Vec<String>,
}

/// One test's interned ids, bone sources and input records (what the binding's State holds for one call; kept for
/// the whole test here, so that fold's nodes can be handed to plan_drivers)
#[derive(Default)]
struct Session {
    objs: RefCell<Vec<Obj>>,
    index: RefCell<HashMap<Obj, Id>>,
    sources: RefCell<Vec<(String, String)>>,
    inputs: RefCell<Vec<Input>>,
}

impl Names for Session {
    fn repr(&self, id: Id) -> String {
        match self.obj(id) {
            Obj::Name(n) => format!("'{n}'"),
            Obj::Slider(n) => format!("('slider', '{n}')"),
            Obj::Control(n) => format!("('control', '{n}')"),
            Obj::Bone(b, a) => format!("('bone', '{b}', '{a}')"),
        }
    }

    fn str(&self, id: Id) -> String {
        match self.obj(id) {
            Obj::Name(n) => n,
            _ => self.repr(id),
        }
    }
}

impl Session {
    fn id(&self, o: Obj) -> Id {
        let found = self.index.borrow().get(&o).copied();
        if let Some(i) = found {
            return i;
        }
        let mut objs = self.objs.borrow_mut();
        objs.push(o.clone());
        self.index.borrow_mut().insert(o, objs.len() - 1);
        objs.len() - 1
    }

    fn name_id(&self, id: &str) -> Id {
        self.id(Obj::Name(id.to_string()))
    }

    fn obj(&self, id: Id) -> Obj {
        self.objs.borrow()[id].clone()
    }

    /// the control id an Id stands for
    fn name(&self, id: Id) -> String {
        match self.obj(id) {
            Obj::Name(n) => n,
            o => panic!("{o:?} is not a control id"),
        }
    }

    fn source(&self, i: usize) -> (String, String) {
        self.sources.borrow()[i].clone()
    }

    /// An input record as the binding reads it: a bone source by index, a missing key an error kept in its field
    fn input(&self, r: &In) -> Input {
        let source = match &r.src {
            Src::C(id) => Source::Control(self.name_id(id)),
            Src::Bone(b, a) => {
                let mut s = self.sources.borrow_mut();
                s.push((b.to_string(), a.to_string()));
                Source::Other(s.len() - 1)
            }
        };
        let missing = |k: &str| Error::Key(k.to_string());
        let input = Input {
            origin: Some(self.inputs.borrow().len()),
            op: Ok(Op::parse(r.op).unwrap_or_else(|| Op::Other(format!("'{}'", r.op)))),
            source: Ok(source),
            scalar: r.scalar.ok_or_else(|| missing("scalar")),
            addend: r.addend.ok_or_else(|| missing("addend")),
            keys: match &r.keys {
                Some(k) => keys(k),
                None => Err(missing("keys")),
            },
            interpolation: match r.interp {
                Some(s) => interp(s),
                None => Err(missing("interpolation")),
            },
        };
        self.inputs.borrow_mut().push(input.clone());
        input
    }

    fn controls(&self, g: &Graph) -> Ctl {
        let mut ctl = Ctl { ids: Vec::new(), map: HashMap::new() };
        for (name, c) in &g.0 {
            let id = self.name_id(name);
            let record = Control {
                value: Ok(c.value),
                clamped: Ok(c.clamped),
                min: Ok(c.lo),
                max: Ok(c.hi),
                inputs: Ok(c.inputs.iter().map(|r| self.input(r)).collect()),
            };
            ctl.ids.push(id);
            ctl.map.insert(id, Rc::new(record));
        }
        ctl
    }

    /// `F.evaluate(controls, read_source, own)`: `read(bone, axis)` reads a bone source
    fn evaluate_with(
        &self,
        c: &mut Ctl,
        read: &dyn Fn(&str, &str) -> Num,
        own: &[(String, f64)],
    ) -> FResult<HashMap<String, Num>> {
        let owns: HashMap<Id, F::F<Num>> = own.iter().map(|(k, v)| (self.name_id(k), Ok(Float(*v)))).collect();
        let mut read_source = |i: usize| -> FResult<Num> {
            let (b, a) = self.source(i);
            Ok(read(&b, &a))
        };
        let values = F::evaluate(c, &mut read_source, &owns, None, self)?;
        Ok(values.into_iter().map(|(id, v)| (self.name(id), v)).collect())
    }

    fn evaluate(&self, g: &Graph, read: &dyn Fn(&str, &str) -> Num, own: &[(String, f64)]) -> FResult<HashMap<String, Num>> {
        self.evaluate_with(&mut self.controls(g), read, own)
    }

    fn order(&self, g: &Graph) -> FResult<Vec<String>> {
        let ids = F::order(&mut self.controls(g), self)?;
        Ok(ids.into_iter().map(|id| self.name(id)).collect())
    }

    /// `F.fold(controls, roots, sliders)`
    fn fold(&self, g: &Graph, roots: &[&str], sliders: &[&str]) -> FResult<Folds> {
        let sliders: HashSet<Id> = sliders.iter().map(|s| self.name_id(s)).collect();
        let roots: Vec<Id> = roots.iter().map(|r| self.name_id(r)).collect();
        let nodes = F::fold(&mut self.controls(g), &roots, &sliders, self)?;
        Ok(Folds(nodes.into_iter().map(|(id, n)| (self.name(id), n)).collect()))
    }

    /// the sources of the caller's input records `origins`
    fn sources_of(&self, origins: &[usize]) -> Vec<Source> {
        origins.iter().map(|&o| self.inputs.borrow()[o].source.clone().expect("source")).collect()
    }

    /// a node of `fold` as the caller keeps it: a float, or a record holding its own input records
    fn fnode(&self, n: &Folding) -> FNode {
        match n {
            Folding::Const(v) => FNode::Const(*v),
            Folding::Node { value, own, factor, clamped, min, max, inputs } => FNode::Node(Node {
                value: Ok(Float(*value)),
                own: Ok(*own),
                factor: Ok(Float(*factor)),
                clamped: Ok(*clamped),
                min: Ok(Float(*min)),
                max: Ok(Float(*max)),
                inputs: Ok(inputs.iter().map(|&o| self.inputs.borrow()[o].clone()).collect()),
            }),
        }
    }

    fn nodes(&self, f: &Folds) -> Nodes {
        let mut nodes = Nodes::default();
        for (id, n) in &f.0 {
            nodes.insert(self.name_id(id), self.fnode(n));
        }
        nodes
    }

    /// the binding's node_dict for sum_node and product_node: unclamped, inputs of controls with addend 0.0
    fn made(&self, value: f64, factor: f64, inputs: Vec<(&'static str, Id, f64)>) -> FNode {
        let inputs = inputs.into_iter().map(|(o, id, k)| self.input(&op(o, ctl(&self.name(id)), k, 0.0))).collect();
        FNode::Node(Node {
            value: Ok(Float(value)),
            own: Ok(false),
            factor: Ok(Float(factor)),
            clamped: Ok(false),
            min: Ok(Float(0.0)),
            max: Ok(Float(0.0)),
            inputs: Ok(inputs),
        })
    }

    fn sum(&self, nodes: &mut Nodes, terms: &[(f64, &str)], constant: f64) -> FResult<Summed> {
        let terms: Vec<(Num, Id)> = terms.iter().map(|&(k, id)| (Float(k), self.name_id(id))).collect();
        F::sum_node(nodes, &terms, Float(constant))
    }

    fn summed(&self, s: &Summed) -> FNode {
        match s {
            Summed::Const(v) => FNode::Const(*v),
            Summed::Node { value, inputs } => self.made(*value, 1.0, inputs.iter().map(|&(id, k)| ("add", id, k)).collect()),
        }
    }

    fn product(&self, nodes: &mut Nodes, factors: &[&str], divisors: &[&str]) -> FResult<Product> {
        let ids = |v: &[&str]| v.iter().map(|id| self.name_id(id)).collect::<Vec<_>>();
        F::product_node(nodes, &ids(factors), &ids(divisors), self)
    }

    fn producted(&self, p: &Product) -> FNode {
        match p {
            Product::Const(v) => FNode::Const(*v),
            Product::Node { factor, inputs } => self.made(
                1.0,
                *factor,
                inputs.iter().map(|&(divide, id)| (if divide { "divide" } else { "multiply" }, id, 1.0)).collect(),
            ),
        }
    }

    /// `F.folded_expression(folded, cid, bone_var)`
    fn bone_expression(&self, nodes: &mut Nodes, cid: &str) -> FResult<String> {
        let mut bone_var = |req: VarReq| -> FResult<(String, Num)> {
            match req {
                VarReq::Source(i) => {
                    let (b, a) = self.source(i);
                    Ok((bone_name(&b, &a).to_string(), Float(scale(&b, &a))))
                }
                // src["bone"] of {"slider": id} or {"control": id}
                _ => Err(FErr::E(Error::Key("bone".into()))),
            }
        };
        F::folded_expression(nodes, self.name_id(cid), &mut bone_var, Some(F::DIGITS), &HashSet::new(), self)
    }

    /// `F.plan_drivers(folded, targets, slider_key)`
    fn plan(&self, nodes: &mut Nodes, targets: &[&str]) -> FResult<Plan> {
        let ts: Vec<Id> = targets.iter().map(|t| self.name_id(t)).collect();
        let mut keyof = |req: KeyReq| -> FResult<(Id, Num)> {
            Ok(match req {
                KeyReq::Slider(id) => (self.id(Obj::Slider(self.name(id))), Float(1.0)),
                KeyReq::Source(i) => {
                    let (b, a) = self.source(i);
                    let k = scale(&b, &a);
                    (self.id(Obj::Bone(b, a)), Float(k))
                }
            })
        };
        let mut control_key = |id: Id| -> FResult<Id> { Ok(self.id(Obj::Control(self.name(id)))) };
        let mut split_id = |cid: Id, k: usize| -> FResult<Id> { Ok(self.name_id(&format!("{}#{k}", self.name(cid)))) };
        let mut keys = DriverKeys { keyof: &mut keyof, control_key: &mut control_key, split_id: &mut split_id };
        let (drivers, cut) = F::plan_drivers(nodes, &ts, &mut keys, F::EXPRESSION_LIMIT, self)?;
        Ok(Plan {
            drivers: drivers
                .into_iter()
                .map(|(id, (e, vs))| (self.name(id), (e, vs.into_iter().map(|(v, k)| (v, self.obj(k))).collect())))
                .collect(),
            cut: cut.into_iter().map(|id| self.name(id)).collect(),
        })
    }
}

/// Values of the targets as Blender would compute them: cut controls first, each driver from its variables.
fn run_drivers(p: &Plan, targets: &[&str], sliders: &[(String, f64)], pose: &[(Bone, f64)]) -> HashMap<String, f64> {
    fn env(vs: &Vars, computed: &HashMap<String, f64>, sliders: &[(String, f64)], pose: &[(Bone, f64)]) -> HashMap<String, f64> {
        vs.iter()
            .map(|(v, key)| {
                let x = match key {
                    Obj::Slider(id) => lookup(sliders, id),
                    Obj::Control(id) => computed[id],
                    Obj::Bone(b, a) => at(pose, b, a) / scale(b, a),
                    Obj::Name(n) => panic!("{n} is not a key"),
                };
                (v.clone(), x)
            })
            .collect()
    }
    let mut computed = HashMap::new();
    for c in &p.cut {
        let (expr, vs) = &p.drivers[c];
        let v = run_expression(expr, &env(vs, &computed, sliders, pose));
        computed.insert(c.clone(), v);
    }
    targets
        .iter()
        .map(|t| {
            let (expr, vs) = &p.drivers[*t];
            (t.to_string(), run_expression(expr, &env(vs, &computed, sliders, pose)))
        })
        .collect()
}

/// every driver within the expression limit
#[track_caller]
fn fits(p: &Plan) {
    for (cid, (e, _)) in &p.drivers {
        assert!(len(e) <= F::EXPRESSION_LIMIT, "{cid}: {e}");
    }
}

/// each cut control after the cut controls it reads
#[track_caller]
fn cut_in_order(p: &Plan) {
    let index = |c: &str| p.cut.iter().position(|x| x == c).unwrap_or_else(|| panic!("{c} not in cut"));
    for c in &p.cut {
        for (_, key) in &p.drivers[c].1 {
            if let Obj::Control(r) = key {
                assert!(index(r) < index(c), "{c}");
            }
        }
    }
}

// ------------------------------------------------------------------ the graphs

const JCM_KEYS: [[f64; 2]; 3] = [[-135.0, 1.0], [-75.0, 0.0], [0.5, 0.0]];

/// EvaluateTest.graph: a corrective (spline of a bone channel) times a switch; a second one reads the first
/// (character variant)
fn graph() -> Graph {
    Graph::of(vec![
        ("switch", control(1.0, vec![])),
        (
            "jcm",
            control(0.0, vec![
                spl(bone("forearm", "y"), &JCM_KEYS, "tcb").with(1.0, 0.0),
                op("multiply", ctl("switch"), 1.0, 0.0),
            ]),
        ),
        ("variant", control(0.0, vec![add("jcm", 1.0, 0.0), op("multiply", ctl("character"), 1.0, 0.0)])),
        ("character", control(0.4, vec![])),
        ("twist", control(0.0, vec![op("add", bone("upperarm", "x"), -0.75, 0.0)]).irange(-180, 180)),
        (
            "linear",
            control(0.0, vec![op("add", bone("thigh", "z"), 1.0 / 90.0, 0.0), op("add", ctl("twist"), 0.0, 0.25)]),
        ),
    ])
}

const ROOTS: [&str; 4] = ["jcm", "variant", "twist", "linear"];

/// Sliders (spec/FORMAT.md "Sliders"): a preset driving face controls, a face control read by a spline, a morph that
/// also depends on the pose, a long sum of sliders, and a control that is constant (not exported as a slider).
fn slider_graph() -> Graph {
    let mut g = Graph::of(vec![
        ("preset", control(0.0, vec![]).range(0.0, 1.0)),
        ("smile", control(0.0, vec![add("preset", 0.8, 0.0)]).range(-1.0, 1.0)),
        ("wide", control(0.0, vec![add("preset", -0.5, 0.1)]).range(-1.0, 1.0).unclamped()),
        ("dial", control(0.3, vec![])), // not a slider: folded into a constant
        ("grin", control(0.0, vec![add("smile", 1.0, 0.0), add("dial", 2.0, 0.0)]).range(0.0, 1.0)),
        ("squint", control(0.0, vec![spl(ctl("smile"), &[[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]], "tcb")])),
        (
            "jcm",
            control(0.0, vec![spl(bone("forearm", "y"), &JCM_KEYS, "tcb"), op("multiply", ctl("wide"), 1.0, 0.5)])
                .irange(0, 2),
        ),
        ("jaw", control(0.0, vec![add("smile", 12.5, 0.0), add("wide", -7.25, 0.0)]).irange(-180, 180).unclamped()),
        (
            "pivot",
            control(10.0, vec![add("smile", 0.35, 0.0), add("preset", -0.125, 0.0)]).irange(-1000, 1000).unclamped(),
        ),
    ]);
    for k in 0..9i64 {
        // long: a sum of every slider many times; Python's k / 7, 1 / 3 + k, -k / 11
        let inputs =
            vec![add("preset", 0.1 + k as f64 / 7.0, 0.0), add("smile", 1.0 / 3.0 + k as f64, 0.0), add("wide", (-k) as f64 / 11.0, 0.0)];
        g.set(&format!("s{k}"), control(0.0, inputs).irange(-50, 50).unclamped());
    }
    let inputs = (0..9i64).map(|k| add(&format!("s{k}"), 1.0 / (k + 3) as f64, 0.0)).collect();
    g.set("long", control(0.0, inputs).irange(-50, 50).unclamped());
    g
}

const SLIDERS: [&str; 3] = ["preset", "smile", "wide"];
const TARGETS: [&str; 7] = ["grin", "squint", "jcm", "jaw", "pivot", "long", "smile"];

// ------------------------------------------------------------------ SplineTest

#[test]
fn two_key_tcb_is_smoothstep() {
    let k = keys(&[[0.0, 0.0], [90.0, 1.0]]);
    for x in [0.0, 10.0, 22.5, 45.0, 80.0, 90.0] {
        let t = x / 90.0;
        let want = 3.0 * t * t - 2.0 * float_pow(t, 3.0).unwrap();
        places(F::spline(&k, &interp("tcb"), Float(x)).unwrap(), want, 12, &format!("{x}"));
    }
}

#[test]
fn tcb_slope_at_inner_keys() {
    let k = keys(&[[0.0, 0.0], [90.0, 0.0], [155.0, 1.0]]);
    let tcb = interp("tcb");
    let s = |x: Num| F::spline(&k, &tcb, x).unwrap();
    let h = 1e-6;
    let slope = (s(Float(90.0 + h)) - s(Float(90.0 - h))) / (2.0 * h);
    places(slope, 1.0 / 155.0, 6, "");
    // zero slope at the ends, so the first piece dips below 0 before the inner key
    assert!(s(Int(45)) < 0.0);
    let end = (s(Int(155)) - s(Float(155.0 - h))) / h;
    places(end, 0.0, 4, "");
}

#[test]
fn holds_end_values_outside_keys() {
    let k = keys(&JCM_KEYS);
    for it in F::INTERPOLATIONS {
        assert_eq!(F::spline(&k, &interp(it), Int(-200)).unwrap(), 1.0, "{it}");
        assert_eq!(F::spline(&k, &interp(it), Int(30)).unwrap(), 0.0, "{it}");
    }
}

#[test]
fn linear_and_constant() {
    let k = keys(&[[0.0, 0.0], [10.0, 1.0], [20.0, 3.0]]);
    places(F::spline(&k, &interp("linear"), Int(15)).unwrap(), 2.0, 7, "");
    places(F::spline(&k, &interp("constant"), Int(15)).unwrap(), 1.0, 7, "");
    places(F::spline(&k, &interp("constant"), Float(9.99)).unwrap(), 0.0, 7, "");
}

#[test]
fn pieces_join() {
    let k = keys(&[[-30.0, 0.2], [0.0, 1.0], [25.0, -0.5], [60.0, 0.75]]);
    for it in ["linear", "tcb"] {
        let pieces = F::segments(&k, &interp(it)).unwrap();
        for &(_, x1, _) in &pieces[..pieces.len() - 1] {
            let s = |x: f64| F::spline(&k, &interp(it), Float(x)).unwrap();
            places(s(x1 - 1e-9), s(x1 + 1e-9), 6, &format!("{it} {x1}"));
        }
    }
}

#[test]
fn bad_keys() {
    assert!(matches!(F::segments(&keys(&[[0.0, 0.0], [0.0, 1.0]]), &interp("tcb")), Err(Error::Formula(_))));
    assert!(matches!(F::segments(&keys(&[[0.0, 0.0], [1.0, 1.0]]), &interp("bezier")), Err(Error::Formula(_))));
    assert!(matches!(F::segments(&keys(&[]), &interp("linear")), Err(Error::Formula(_))));
}

// ------------------------------------------------------------------ EvaluateTest

#[test]
fn values() {
    let s = Session::default();
    let pose = [(("forearm", "y"), -105.0), (("upperarm", "x"), 40.0), (("thigh", "z"), 99.0)];
    let v = s.evaluate(&graph(), &|b, a| Float(at(&pose, b, a)), &[]).unwrap();
    let jcm = F::spline(&keys(&JCM_KEYS), &interp("tcb"), Float(-105.0)).unwrap();
    places(v["jcm"].f(), jcm, 7, "jcm");
    places(v["variant"].f(), 0.4 * jcm, 7, "variant");
    places(v["twist"].f(), -30.0, 7, "twist");
    assert_eq!(v["linear"], 1.0); // 1.1 + 0.25 clamped
}

#[test]
fn switch_off() {
    let s = Session::default();
    let mut g = graph();
    g.c("switch").value = Float(0.0);
    let v = s.evaluate(&g, &|_, _| Float(-120.0), &[]).unwrap();
    assert_eq!(v["jcm"], 0.0);
}

#[test]
fn unclamped_and_own_value() {
    let s = Session::default();
    let g = Graph::of(vec![("c", control(0.5, vec![op("add", bone("a", "x"), 2.0, 1.0)]).unclamped())]);
    assert_eq!(s.evaluate(&g, &|_, _| Float(3.0), &[]).unwrap()["c"], 7.5);
}

#[test]
fn cycle_and_unknown() {
    // Python's control(0, [{"op": "add", "source": {"control": cid}, "scalar": 1, "addend": 0}]): ints
    let reads = |cid: &str| C {
        value: Int(0),
        ..control(0.0, vec![In { scalar: Some(Int(1)), addend: Some(Int(0)), ..add(cid, 1.0, 0.0) }])
    };
    let s = Session::default();
    let g = Graph::of(vec![("a", reads("b")), ("b", reads("a"))]);
    formula_error(s.evaluate(&g, &|_, _| Int(0), &[]));
    formula_error(s.order(&g));
    formula_error(s.evaluate(&Graph::of(vec![("a", reads("zz"))]), &|_, _| Int(0), &[]));
}

#[test]
fn order() {
    let s = Session::default();
    let ids = s.order(&graph()).unwrap();
    let index = |c: &str| ids.iter().position(|x| x == c).unwrap_or_else(|| panic!("{c} not in {ids:?}"));
    assert!(index("switch") < index("jcm"));
    assert!(index("jcm") < index("variant"));
    assert!(index("twist") < index("linear"));
}

// ------------------------------------------------------------------ ExpressionTest

#[test]
fn num() {
    assert_eq!(F::num_expr(0.0, None).unwrap(), "0.0");
    assert_eq!(F::num_expr(-2.5, None).unwrap(), "(-2.5)");
    assert_eq!(F::num_expr(1.25e-7, None).unwrap(), "0.000000125");
    assert!(!F::num_expr(1e20, None).unwrap().contains('e'));
    assert_eq!(F::num_expr(0.1, None).unwrap().parse::<f64>().unwrap(), 0.1);
}

#[test]
fn spline_expression_matches_with_any_scale() {
    let mut rng = Rng::new(5);
    let cases: [(&[[f64; 2]], &str); 6] = [
        (&[[0.0, 0.0], [90.0, 1.0]], "tcb"),
        (&[[0.0, 0.0], [90.0, 0.0], [155.0, 1.0]], "tcb"),
        (&JCM_KEYS, "tcb"),
        (&[[-30.0, 0.2], [0.0, 1.0], [25.0, -0.5], [60.0, 0.75]], "linear"),
        (&[[0.0, 0.0], [10.0, 1.0], [20.0, 3.0]], "constant"),
        (&[[5.0, 0.3]], "tcb"),
    ];
    for (k, it) in cases {
        for scale in [1.0, -1.0, degrees(1.0), -degrees(1.0), 0.37] {
            let expr = F::spline_expression(&keys(k), &interp(it), "v", Float(scale), None).unwrap();
            for _ in 0..200 {
                let x = rng.uniform(-200.0, 200.0);
                let got = run_expression(&expr, &vars(&[("v", x / scale)]));
                let want = F::spline(&keys(k), &interp(it), Float(x)).unwrap();
                if it == "constant" && k.iter().any(|key| (x - key[0]).abs() < 1e-9) {
                    continue;
                }
                places(got, want, 9, &format!("{k:?} {it} {scale} {x}"));
            }
        }
    }
}

#[test]
fn negative_control_wrong_sign_fails() {
    // reading a negated channel without its sign must give other values
    let k = keys(&JCM_KEYS);
    let expr = F::spline_expression(&k, &interp("tcb"), "v", Float(1.0), None).unwrap();
    let want = F::spline(&k, &interp("tcb"), Float(-105.0)).unwrap();
    assert!((run_expression(&expr, &vars(&[("v", 105.0)])) - want).abs() > 0.1);
}

#[test]
fn only_simple_expression_syntax() {
    let s = Session::default();
    let mut nodes = s.nodes(&s.fold(&slider_graph(), &TARGETS, &SLIDERS).unwrap());
    let p = s.plan(&mut nodes, &TARGETS).unwrap();
    for (e, _) in p.drivers.values() {
        assert!(!has_exponent(e), "{e}");
        // re.search(r"[\[\]{}'\"]|\*\*|lambda|import", e)
        assert!(!e.chars().any(|c| "[]{}'\"".contains(c)), "{e}");
        assert!(!e.contains("**") && !e.contains("lambda") && !e.contains("import"), "{e}");
    }
}

#[test]
fn atom() {
    for s in ["a", "0.5", "(-0.5)", "clamp(a,0.0,1.0)", "((-0.5)+a)", "(1.0 if a<=0.0 else 2.0)"] {
        assert_eq!(F::atom(s), s);
    }
    for s in ["(-0.5)+a", "a*b", "clamp(a,0.0,1.0)*2.0", "(a)+(b)", "0.5*(a)"] {
        assert_eq!(F::atom(s), format!("({s})"));
    }
}

// ------------------------------------------------------------------ FoldTest: constant controls folded away, the rest
// inlined into one expression per root

#[test]
fn constants_fold() {
    let s = Session::default();
    let f = s.fold(&graph(), &ROOTS, &[]).unwrap();
    assert_eq!(*f.get("switch"), Folding::Const(1.0));
    assert_eq!(*f.get("character"), Folding::Const(0.4));
    let Folding::Node { factor, inputs, .. } = f.get("variant") else { panic!("{:?}", f.get("variant")) };
    assert_eq!(*factor, 0.4);
    assert_eq!(s.sources_of(inputs), vec![Source::Control(s.name_id("jcm"))]);
    let Folding::Node { inputs, .. } = f.get("jcm") else { panic!("{:?}", f.get("jcm")) };
    assert_eq!(inputs.len(), 1); // the switch became a factor of 1
}

#[test]
fn zero_factor_is_a_constant() {
    let s = Session::default();
    let mut g = graph();
    g.c("switch").value = Float(0.0);
    let f = s.fold(&g, &ROOTS, &[]).unwrap();
    assert_eq!(*f.get("jcm"), Folding::Const(0.0));
    assert_eq!(*f.get("variant"), Folding::Const(0.0)); // reads only jcm: pruned too
    assert!(matches!(f.get("twist"), Folding::Node { .. }));
}

#[test]
fn expressions_match_evaluate() {
    let s = Session::default();
    let g = graph();
    let mut nodes = s.nodes(&s.fold(&g, &ROOTS, &[]).unwrap());
    let p = s.plan(&mut nodes, &ROOTS).unwrap();
    for cid in ROOTS {
        assert!(len(&p.drivers[cid].0) <= F::EXPRESSION_LIMIT, "{cid}");
    }
    let mut rng = Rng::new(3);
    for _ in 0..300 {
        let pose = BONES.map(|b| (b, rng.uniform(-150.0, 130.0)));
        let values = s.evaluate(&g, &|b, a| Float(at(&pose, b, a)), &[]).unwrap();
        let got = run_drivers(&p, &ROOTS, &[], &pose);
        for cid in ROOTS {
            // long ones fall back to 8 significant digits: about 1e-7 here, against the 0.001 of plan item 6
            within(got[cid], values[cid].f(), 1e-6, &format!("{cid} {}", p.drivers[cid].0));
        }
    }
}

#[test]
fn negative_control_changed_constant_fails() {
    // the expressions carry the constants: folding with another character value must give other values
    let s = Session::default();
    let mut g = graph();
    let mut nodes = s.nodes(&s.fold(&g, &["variant"], &[]).unwrap());
    let p = s.plan(&mut nodes, &["variant"]).unwrap();
    g.c("character").value = Float(1.0);
    let want = s.evaluate(&g, &|_, _| Float(-110.0), &[]).unwrap()["variant"].f();
    let got = run_drivers(&p, &["variant"], &[], &BONES.map(|b| (b, -110.0)))["variant"];
    assert!((got - want).abs() > 0.1, "{got} {want}");
}

#[test]
fn spline_of_a_control_is_refused() {
    let s = Session::default();
    let mut g = graph();
    g.c("linear").inputs.push(spl(ctl("twist"), &[[0.0, 0.0], [1.0, 1.0]], "linear"));
    let mut nodes = s.nodes(&s.fold(&g, &["linear"], &[]).unwrap());
    formula_error(s.bone_expression(&mut nodes, "linear"));
}

#[test]
fn long_expressions_use_fewer_digits() {
    let s = Session::default();
    let inputs = (0..20).map(|k| op("add", bone("upperarm", "x"), 1.0 / 7.0 + k as f64, 0.0)).collect();
    let adds = Graph::of(vec![("c", control(0.0, inputs).unclamped())]);
    let mut nodes = s.nodes(&s.fold(&adds, &["c"], &[]).unwrap());
    assert!(len(&s.bone_expression(&mut nodes, "c").unwrap()) > F::EXPRESSION_LIMIT);
    let p = s.plan(&mut nodes, &["c"]).unwrap();
    assert_eq!(p.cut, Vec::<String>::new()); // fewer digits were enough: nothing shared out
    assert!(len(&p.drivers["c"].0) <= F::EXPRESSION_LIMIT);
    let want = s.evaluate(&adds, &|_, _| Float(degrees(0.5)), &[]).unwrap()["c"].f();
    // math.degrees(0.5) * (k == ("upperarm", "x"))
    let pose = BONES.map(|b| (b, degrees(0.5) * if b == ("upperarm", "x") { 1.0 } else { 0.0 }));
    let got = run_drivers(&p, &["c"], &[], &pose);
    within(got["c"], want, 1e-6 * want.abs(), "c");
}

// ------------------------------------------------------------------ SliderTest

#[test]
fn fold_keeps_sliders_live() {
    let s = Session::default();
    let f = s.fold(&slider_graph(), &TARGETS, &SLIDERS).unwrap();
    assert_eq!(*f.get("dial"), Folding::Const(0.3));
    let Folding::Node { own, value, .. } = f.get("preset") else { panic!("{:?}", f.get("preset")) };
    assert!(*own); // a slider without inputs is still a variable
    assert_eq!(*value, 0.0);
    let Folding::Node { own, value, .. } = f.get("grin") else { panic!("{:?}", f.get("grin")) };
    assert!(!*own);
    places(*value, 0.6, 7, "grin"); // the constant dial folded in
    // without sliders everything here but the pose-driven corrective is a constant
    let plain = s.fold(&slider_graph(), &TARGETS, &[]).unwrap();
    assert!(matches!(plain.get("grin"), Folding::Const(_)));
    assert!(matches!(plain.get("jcm"), Folding::Node { .. }));
}

#[test]
fn evaluate_own_values() {
    let s = Session::default();
    let g = slider_graph();
    let mut c = s.controls(&g);
    let v = s.evaluate_with(&mut c, &|_, _| Float(0.0), &own(&[("preset", 0.5), ("smile", 0.25)])).unwrap();
    places(v["smile"].f(), 0.25 + 0.4, 7, "smile");
    places(v["grin"].f(), 1.0, 7, "grin"); // 0.65 + 0.6 clamped
    // the records are not changed
    assert_eq!(c.map[&s.name_id("smile")].value.clone().unwrap(), 0.0);
}

#[test]
fn planned_drivers_match_evaluate() {
    let s = Session::default();
    let g = slider_graph();
    let mut nodes = s.nodes(&s.fold(&g, &TARGETS, &SLIDERS).unwrap());
    let p = s.plan(&mut nodes, &TARGETS).unwrap();
    assert!(p.cut.iter().any(|c| c == "smile"), "{:?}", p.cut); // read by a spline
    assert!(!p.cut.is_empty());
    fits(&p);
    cut_in_order(&p);
    let mut rng = Rng::new(9);
    for _ in 0..300 {
        let own = face_own(&mut rng);
        let pose = BONES.map(|b| (b, rng.uniform(-150.0, 130.0)));
        let want = s.evaluate(&g, &|b, a| Float(at(&pose, b, a)), &own).unwrap();
        let got = run_drivers(&p, &TARGETS, &own, &pose);
        for t in TARGETS {
            // long ones fall back to 8 or 7 significant digits before anything is cut (as in FoldTest)
            let w = want[t].f();
            within(got[t], w, 1e-5 * max_f(1.0, w.abs()), t);
        }
    }
}

#[test]
fn negative_control_wrong_slider_value_fails() {
    let s = Session::default();
    let g = slider_graph();
    let mut nodes = s.nodes(&s.fold(&g, &TARGETS, &SLIDERS).unwrap());
    let p = s.plan(&mut nodes, &TARGETS).unwrap();
    let pose = BONES.map(|b| (b, 0.0));
    let want = s.evaluate(&g, &|_, _| Float(0.0), &own(&[("preset", 0.5), ("smile", 0.2), ("wide", 0.0)])).unwrap();
    let got = run_drivers(&p, &TARGETS, &own(&[("preset", 0.5), ("smile", 0.0), ("wide", 0.0)]), &pose);
    assert!((got["jaw"] - want["jaw"].f()).abs() > 1.0);
}

#[test]
fn nothing_cut_when_it_fits() {
    let s = Session::default();
    let mut nodes = s.nodes(&s.fold(&graph(), &ROOTS, &[]).unwrap());
    let p = s.plan(&mut nodes, &ROOTS).unwrap();
    assert_eq!(p.cut, Vec::<String>::new());
    for cid in ROOTS {
        // variables named a, b, ... in order of appearance
        let (expr, names) = &p.drivers[cid];
        let mut first: Vec<(&str, usize)> =
            names.iter().filter_map(|(v, _)| word_at(expr, v).map(|i| (v.as_str(), i))).collect();
        first.sort_by_key(|&(_, i)| i);
        let order: Vec<&str> = first.iter().map(|&(v, _)| v).collect();
        let want: Vec<String> = (0..names.len() as i64).map(|k| F::variable_name(k).unwrap()).collect();
        assert_eq!(order, want, "{expr}");
    }
}

#[test]
fn many_sliders_shared_out_to_partial_sums() {
    // a control reading 60 sliders (Genesis 9's lip centres read some 25): too long even with every control cut
    let s = Session::default();
    let names: Vec<String> = (0..60).map(|k| format!("x{k}")).collect();
    let mut g = Graph::default();
    for n in &names {
        g.set(n, control(0.0, vec![]).irange(-1, 1));
    }
    let inputs = names.iter().enumerate().map(|(k, n)| add(n, 1.0 / 7.0 + k as f64, 0.0)).collect();
    g.set("y", control(0.25, inputs).irange(-500, 500));
    g.set("z", control(0.0, vec![add("y", 0.5, 0.0), op("multiply", ctl("x0"), 2.0, 1.0)]).irange(-500, 500).unclamped());
    let sliders: Vec<&str> = names.iter().map(String::as_str).collect();
    let mut nodes = s.nodes(&s.fold(&g, &["y", "z"], &sliders).unwrap());
    let before = nodes.0.len();
    let p = s.plan(&mut nodes, &["y", "z"]).unwrap();
    assert!(p.cut.iter().any(|c| c.starts_with("y#")), "{:?}", p.cut);
    // the caller's nodes are left as they were
    assert!(!nodes.0.contains_key(&s.name_id("y#1")));
    assert_eq!(nodes.0.len(), before);
    fits(&p);
    cut_in_order(&p);
    let mut rng = Rng::new(12);
    for _ in 0..200 {
        let own: Vec<(String, f64)> = names.iter().map(|n| (n.clone(), rng.uniform(-1.0, 1.0))).collect();
        let want = s.evaluate(&g, &|_, _| Float(0.0), &own).unwrap();
        let got = run_drivers(&p, &["y", "z"], &own, &[]);
        for t in ["y", "z"] {
            // clamp of y kept on y itself, after the partial sums
            let w = want[t].f();
            within(got[t], w, 1e-5 * max_f(1.0, w.abs()), t);
        }
    }
    // negative control: the same sliders with one partial sum left out are off
    let part = p.cut.iter().find(|c| c.starts_with("y#")).unwrap().clone();
    let mut broken = p.clone();
    broken.drivers.insert(part, ("0.0".into(), vec![]));
    let own: Vec<(String, f64)> = names.iter().map(|n| (n.clone(), 0.01)).collect(); // within y's range: about 18
    let got = run_drivers(&broken, &["y"], &own, &[])["y"];
    let want = s.evaluate(&g, &|_, _| Float(0.0), &own).unwrap()["y"].f();
    assert!((got - want).abs() > 1.0, "{got} {want}");
}

#[test]
fn product_node() {
    // a bone's scale over its parent's (plan item 21.1): a product of controls divided by others
    let s = Session::default();
    let mut g = slider_graph();
    g.set("head", control(1.0, vec![add("preset", 0.5, 0.0)]).irange(0, 10).unclamped());
    g.set("jaw", control(1.0, vec![add("smile", 0.25, 0.0), add("long", 0.01, 0.0)]).irange(0, 10).unclamped());
    let mut nodes = s.nodes(&s.fold(&g, &["head", "jaw", "dial"], &SLIDERS).unwrap());
    let made = [
        ("jaw/head", s.product(&mut nodes, &["jaw", "dial"], &["head"]).unwrap()),
        ("1/head", s.product(&mut nodes, &[], &["head"]).unwrap()),
        ("dial", s.product(&mut nodes, &["dial"], &[]).unwrap()),
    ];
    assert_eq!(made[2].1, Product::Const(0.3));
    for (id, n) in &made {
        nodes.insert(s.name_id(id), s.producted(n));
    }
    let targets = ["jaw/head", "1/head"];
    let p = s.plan(&mut nodes, &targets).unwrap();
    assert!(p.drivers["1/head"].0.starts_with("1.0/"), "{}", p.drivers["1/head"].0);
    let jaw_head = nodes.0[&s.name_id("jaw/head")].clone();
    let mut rng = Rng::new(4);
    for _ in 0..100 {
        let own = face_own(&mut rng);
        let want = s.evaluate(&g, &|_, _| Float(0.0), &own).unwrap();
        let got = run_drivers(&p, &targets, &own, &BONES.map(|b| (b, 0.0)));
        let ratio = want["jaw"].f() * 0.3 / want["head"].f();
        within(got["jaw/head"], ratio, 1e-6, "jaw/head");
        within(got["1/head"], 1.0 / want["head"].f(), 1e-9, "1/head");
        let v = F::node_value(&jaw_head, &mut |id| Ok(want[&s.name(id)])).unwrap();
        within(v.f(), ratio, 1e-9, "node_value");
    }
    let mut zero = Nodes::default();
    zero.insert(s.name_id("z"), FNode::Const(0.0));
    formula_error(s.product(&mut zero, &[], &["z"]));
}

#[test]
fn single_input_too_long_fails() {
    let s = Session::default();
    let k: Vec<[f64; 2]> = (0..41).map(|k| [k as f64 * 3.0 - 60.0, (k % 7) as f64 / 7.0 + k as f64 / 1000.0]).collect();
    let g = Graph::of(vec![("y", control(0.0, vec![spl(bone("forearm", "y"), &k, "tcb")]).irange(0, 2))]);
    let mut nodes = s.nodes(&s.fold(&g, &["y"], &[]).unwrap());
    formula_error(s.plan(&mut nodes, &["y"]));
}

#[test]
fn sum_node() {
    let s = Session::default();
    let g = slider_graph();
    let mut nodes = s.nodes(&s.fold(&g, &TARGETS, &SLIDERS).unwrap());
    let loc = s.sum(&mut nodes, &[(0.01, "jaw"), (-0.02, "pivot"), (5.0, "dial")], 0.1).unwrap();
    nodes.insert(s.name_id("#loc"), s.summed(&loc));
    let constant = s.sum(&mut nodes, &[(2.0, "dial")], 1.0).unwrap();
    nodes.insert(s.name_id("#const"), s.summed(&constant));
    assert_eq!(constant, Summed::Const(1.6));
    let p = s.plan(&mut nodes, &["#loc", "#const"]).unwrap();
    let own = own(&[("preset", 0.3), ("smile", -0.4), ("wide", 0.7)]);
    let want = s.evaluate(&g, &|_, _| Float(0.0), &own).unwrap();
    let got = run_drivers(&p, &["#loc", "#const"], &own, &BONES.map(|b| (b, 0.0)));
    places(got["#loc"], 0.1 + 0.01 * want["jaw"].f() - 0.02 * want["pivot"].f() + 1.5, 9, "#loc");
    assert_eq!(got["#const"], 1.6);
}
