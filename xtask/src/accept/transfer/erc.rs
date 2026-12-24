// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check erc <run> [--negative]` (plan item 6): checks the ERC rules of crates/dbb-format/src/formula.rs
//! against Daz Studio. (was tests/daz/check_erc.py)
//!
//! Reads a tests/daz/probe_erc.dsa run (work/daz-runs/<run>: erc_graph.json, samples.json), evaluates every property of
//! Genesis 9 the graph reaches from the raw values alone (bone channels and controls as set in each sample) and compares
//! with the value Daz computed. Properties of fitted figures are left out (they follow the figure's properties by name).
//! Also compares every spline with Daz's own evaluation of it (getKeyOpValue at 121 points per link).
//!
//! Known Daz anomaly, reported apart: Daz Studio 6.26 reads twice the formula's value for some Genesis 9 Flex morphs
//! that have an alias on a bone (and for the alias), which ones depending on what the script did before
//! (docs/ai/agents/platform-facts.md). Only exact doubling of body_bs_Flex* morphs and their aliases is set aside; any
//! other difference fails.
//!
//! --negative checks that two wrong rules fail: chord slopes at the ends of a two-key spline, and multiplying before
//! adding. Both are the same evaluator on controls written so that it computes the wrong rule (`Rule`).

use super::{items, num, nums, read, run_folder, text};
use crate::live::{at, truthy};
use crate::util::take_flag;
use dbb_format::num::Float;
use dbb_format::{Error, formula};
use formula::{Control, FResult, Id, Input, Interp, Key, Op, Source};
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::rc::Rc;

const FIGURE: &str = "Genesis9/";
/// Daz evaluates in single precision; relative to max(1, |value|).
const TOL: f64 = 1e-5;
const SPLINE_TOL: f64 = 1e-9;

/// Which rule the controls are made for: Daz's, or one of the two that must fail.
#[derive(Clone, Copy, PartialEq)]
enum Rule {
    Daz,
    /// A spline of two keys joined by a line instead of slope 0 at both ends.
    ChordSlopes,
    /// own value * factors + added inputs, instead of (own value + added inputs) * factors.
    MultiplyFirst,
}

/// The figure's properties as controls (format/SPEC.md "Controls").
#[derive(Default)]
struct Graph {
    names: Vec<String>,
    ids: HashMap<String, Id>,
    controls: Vec<Rc<Control>>,
    /// Where a control's own value goes, when not into the control itself.
    own: HashMap<Id, Id>,
}

fn interp(fields: &Value) -> Interp {
    match num(at(fields, "keyInterpolation")) as i64 {
        0 => Interp::Linear,
        1 => Interp::Constant,
        2 => Interp::Tcb,
        other => panic!("unknown key interpolation {other}"),
    }
}

fn keys(link: &Value) -> Vec<Key> {
    items(at(link, "keys")).iter().map(|k| nums(k)).map(|k| [Ok(k[0]), Ok(k[1])]).collect()
}

fn add(source: Id) -> Input {
    let none = || Error::Key("keys".into());
    Input { origin: None, op: Ok(Op::Add), source: Ok(Source::Control(source)), scalar: Ok(Float(1.0)),
        addend: Ok(Float(0.0)), keys: Err(none()), interpolation: Err(none()) }
}

impl Graph {
    /// Every property of the figure; a link of an unknown kind or from another figure ends the check.
    fn new(nodes: &Map<String, Value>, rule: Rule) -> Graph {
        let mut g = Graph::default();
        for name in nodes.keys().filter(|n| n.starts_with(FIGURE)) {
            g.ids.insert(name.clone(), g.names.len());
            g.names.push(name.clone());
        }
        let mut extra = Vec::new();
        for (id, name) in g.names.iter().enumerate() {
            let node = &nodes[name];
            let inputs: Vec<Input> = items(at(node, "links")).iter().map(|l| g.input(name, l, rule)).collect();
            let raw = at(node, "raw");
            let mut control = Control { value: Ok(Float(if raw.is_null() { 0.0 } else { num(raw) })),
                clamped: Ok(truthy(at(node, "clamped"))), min: Ok(Float(num(at(node, "min")))),
                max: Ok(Float(num(at(node, "max")))), inputs: Ok(Vec::new()) };
            let (factors, terms): (Vec<Input>, Vec<Input>) =
                inputs.iter().cloned().partition(|i| matches!(i.op, Ok(Op::Multiply)));
            if rule == Rule::MultiplyFirst && !factors.is_empty() && !terms.is_empty() {
                // the own value and its factors in a control of their own, added to the rest
                let first = g.names.len() + extra.len();
                extra.push(Rc::new(Control { clamped: Ok(false), inputs: Ok(factors), ..control.clone() }));
                g.own.insert(id, first);
                control.value = Ok(Float(0.0));
                control.inputs = Ok(std::iter::once(add(first)).chain(terms).collect());
            } else {
                control.inputs = Ok(inputs);
            }
            g.controls.push(Rc::new(control));
        }
        g.controls.extend(extra);
        g
    }

    fn input(&self, name: &str, link: &Value, rule: Rule) -> Input {
        let fields = at(link, "fields");
        let op = match num(at(fields, "type")) as i64 {
            0 | 5 => Op::Add,
            3 => Op::Multiply,
            6 => Op::Spline,
            other => panic!("{name}: unsupported ERC type {other}"),
        };
        let from = text(at(link, "from"));
        let source = *self.ids.get(from).unwrap_or_else(|| panic!("{name}: input from outside the figure: {from}"));
        let mut input = Input { op: Ok(op.clone()), scalar: Ok(Float(num(at(fields, "scalar")))),
            addend: Ok(Float(num(at(fields, "addend")))), ..add(source) };
        if op == Op::Spline {
            let keys = keys(link);
            let interp = interp(fields);
            let line = rule == Rule::ChordSlopes && keys.len() == 2 && interp == Interp::Tcb;
            input.interpolation = Ok(if line { Interp::Linear } else { interp });
            input.keys = Ok(keys);
        }
        input
    }

    /// Every property's value, with the own values `settings` instead of the raw ones.
    fn evaluate(&mut self, settings: &HashMap<Id, f64>) -> Vec<(Id, f64)> {
        let own = settings.iter().map(|(id, v)| (self.own.get(id).copied().unwrap_or(*id), Ok(Float(*v)))).collect();
        let names = Names(self.names.clone());
        let mut no_channel = |_: usize| Ok(Float(0.0));
        let values = formula::evaluate(self, &mut no_channel, &own, None, &names);
        values.unwrap_or_else(|e| panic!("evaluating the figure: {e:?}")).into_iter().map(|(id, v)| (id, v.f())).collect()
    }
}

impl formula::Controls for Graph {
    fn ids(&mut self) -> FResult<Vec<Id>> {
        Ok((0..self.controls.len()).collect())
    }

    fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>> {
        Ok(self.controls.get(id).cloned())
    }
}

struct Names(Vec<String>);

impl formula::Names for Names {
    fn repr(&self, id: Id) -> String {
        format!("{:?}", self.0.get(id))
    }

    fn str(&self, id: Id) -> String {
        self.0.get(id).cloned().unwrap_or_default()
    }
}

/// A Flex morph's own value on the figure, or its alias on a bone.
fn is_flex(name: &str) -> bool {
    let word = |s: &str| !s.is_empty() && s.chars().all(|c| c.is_alphanumeric() || c == '_');
    let flex = |s: &str| s.strip_prefix("body_bs_Flex").is_some_and(word);
    let Some((node, property)) = name.strip_prefix(FIGURE).and_then(|rest| rest.split_once(':')) else { return false };
    !node.is_empty() && flex(property) || flex(node) && property == "Value"
}

/// The worst relative error outside the known anomaly, where it was, how many values were compared, and the Flex
/// properties Daz read at exactly twice the formula with how often.
struct Compared {
    worst: f64,
    place: Value,
    checked: usize,
    doubled: BTreeMap<String, usize>,
}

fn compare(nodes: &Map<String, Value>, samples: &Value, rule: Rule) -> Compared {
    let mut graph = Graph::new(nodes, rule);
    let index: HashMap<&str, usize> =
        items(at(samples, "ids")).iter().enumerate().map(|(i, id)| (text(id), i)).collect();
    let aliased: HashSet<&str> = nodes.iter().filter(|(_, n)| truthy(&n["alias"])).map(|(k, _)| k.as_str())
        .chain(nodes.values().map(|n| text(&n["alias_target"])).filter(|t| !t.is_empty())).collect();
    let mut c = Compared { worst: 0.0, place: Value::Null, checked: 0, doubled: BTreeMap::new() };
    // a value set for one sample stays until another sets it
    let mut own: HashMap<Id, f64> = HashMap::new();
    for pose in items(at(samples, "poses")) {
        for setting in items(at(pose, "settings")) {
            if let Some(&id) = graph.ids.get(text(&setting[0])) {
                own.insert(id, num(&setting[1]));
            }
        }
        for (id, v) in graph.evaluate(&own) {
            let Some(name) = graph.names.get(id) else { continue };
            let Some(daz) = index.get(name.as_str()).map(|&i| &at(pose, "values")[i]).filter(|d| !d.is_null()) else {
                continue;
            };
            let d = num(daz);
            let (scale, err) = (d.abs().max(1.0), (v - d).abs() / d.abs().max(1.0));
            c.checked += 1;
            if err > TOL && aliased.contains(name.as_str()) && is_flex(name) {
                let node = &nodes[name];
                let twice = (2.0 * v).max(num(at(node, "min"))).min(num(at(node, "max")));
                if (d - twice).abs() <= TOL * scale {
                    *c.doubled.entry(name.clone()).or_default() += 1;
                    continue;
                }
            }
            if err > c.worst {
                (c.worst, c.place) = (err, json!([name, at(pose, "label"), v, d]));
            }
        }
    }
    c
}

/// The worst difference between formula::spline and Daz's getKeyOpValue samples of every keyed link, where, how many.
fn compare_splines(nodes: &Map<String, Value>) -> (f64, Value, usize) {
    let (mut worst, mut place, mut n) = (0.0, Value::Null, 0);
    for (name, node) in nodes {
        for link in items(at(node, "links")).iter().filter(|l| truthy(&l["op_samples"])) {
            let (keys, interp) = (Ok(keys(link)), Ok(interp(at(link, "fields"))));
            for sample in items(&link["op_samples"]) {
                let (x, d) = (num(&sample[0]), num(&sample[1]));
                let ours = formula::spline(&keys, &interp, Float(x)).unwrap_or_else(|e| panic!("{name}: {e:?}"));
                n += 1;
                if (ours - d).abs() > worst {
                    (worst, place) = ((ours - d).abs(), json!([name, x, d]));
                }
            }
        }
    }
    (worst, place, n)
}

pub fn main(mut args: Vec<String>) -> u8 {
    let negative = take_flag(&mut args, "--negative");
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let (graph, samples) = (read(run.join("erc_graph.json")), read(run.join("samples.json")));
    let nodes = at(&graph, "nodes").as_object().expect("the graph's nodes");
    if !nodes.values().any(|n| n.get("alias").is_some()) {
        println!("this run has no alias or getKeyOpValue data: run the current tests/daz/probe_erc.dsa");
        return 1;
    }
    let c = compare(nodes, &samples, Rule::Daz);
    println!("rules: {} values in {} samples, worst relative error {:.2e} at {}", c.checked,
        items(&samples["poses"]).len(), c.worst, c.place);
    println!("known Daz anomaly (Flex morph read at twice the formula): {} properties, {} values: {}", c.doubled.len(),
        c.doubled.values().sum::<usize>(), json!(c.doubled.keys().collect::<Vec<_>>()));
    let (worst, place, n) = compare_splines(nodes);
    println!("splines: {n} getKeyOpValue samples, worst difference {worst:.2e} at {place}");
    let mut ok = c.worst <= TOL && worst <= SPLINE_TOL && n > 0;
    if negative {
        for (name, rule) in [("chord slopes", Rule::ChordSlopes), ("multiply first", Rule::MultiplyFirst)] {
            let c = compare(nodes, &samples, rule);
            let fails = c.worst > TOL;
            println!("negative control '{name}': worst {:.2e} at {} -> {}", c.worst, c.place,
                if fails { "fails as it should" } else { "PASSES (bad)" });
            ok &= fails;
        }
    }
    println!("{}", if ok { "OK" } else { "FAILED" });
    u8::from(!ok)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn node(raw: f64, links: Value) -> Value {
        json!({"raw": raw, "min": -10.0, "max": 10.0, "clamped": true, "links": links})
    }

    fn link(from: &str, kind: i64, scalar: f64, addend: f64) -> Value {
        json!({"from": from, "fields": {"type": kind, "scalar": scalar, "addend": addend}})
    }

    /// d = clamp((0.5 + (2 a + 1)) * b, -10, 10), s = a two-key tcb spline of a from (0, 0) to (1, 4).
    fn nodes() -> Map<String, Value> {
        let spline = json!({"from": "Genesis9/a", "fields": {"type": 6, "scalar": 1.0, "addend": 0.0,
            "keyInterpolation": 2}, "keys": [[0.0, 0.0], [1.0, 4.0]], "op_samples": [[0.25, 0.625], [2.0, 4.0]]});
        let v = json!({"Genesis9/a": node(1.0, json!([])), "Genesis9/b": node(3.0, json!([])),
            "Genesis9/d": node(0.5, json!([link("Genesis9/a", 0, 2.0, 1.0), link("Genesis9/b", 3, 1.0, 0.0)])),
            "Genesis9/s": node(0.0, json!([spline])), "Other/x": {"links": []}});
        v.as_object().unwrap().clone()
    }

    fn samples(d: f64, s: f64) -> Value {
        // a set to 0.25: d = (0.5 + 1.5) * 3 = 6; the spline with slope 0 at both ends is 4 (3 x^2 - 2 x^3) = 0.625
        json!({"ids": ["Genesis9/d", "Genesis9/s", "Other/x"],
            "poses": [{"label": "p", "settings": [["Genesis9/a", 0.25]], "values": [d, s, 9.0]}]})
    }

    #[test]
    fn the_formula_and_the_two_wrong_rules() {
        let c = compare(&nodes(), &samples(6.0, 0.625), Rule::Daz);
        assert_eq!((c.checked, c.worst), (2, 0.0), "{}", c.place);
        assert!(compare(&nodes(), &samples(6.001, 0.625), Rule::Daz).worst > TOL);
        // 0.5 * 3 + 1.5 = 3, and the line at 0.25 is 1
        assert_eq!(compare(&nodes(), &samples(3.0, 0.625), Rule::MultiplyFirst).worst, 0.0);
        assert!(compare(&nodes(), &samples(6.0, 0.625), Rule::MultiplyFirst).worst > TOL);
        assert_eq!(compare(&nodes(), &samples(6.0, 1.0), Rule::ChordSlopes).worst, 0.0);
        assert!(compare(&nodes(), &samples(6.0, 0.625), Rule::ChordSlopes).worst > TOL);
        assert_eq!(compare_splines(&nodes()), (0.0, Value::Null, 2));
    }

    #[test]
    fn a_value_set_stays_for_the_next_sample() {
        let mut s = samples(6.0, 0.625);
        s["poses"].as_array_mut().unwrap().push(json!({"label": "q", "settings": [], "values": [6.0, 0.625, null]}));
        assert_eq!(compare(&nodes(), &s, Rule::Daz).worst, 0.0);
    }

    #[test]
    fn only_a_doubled_flex_morph_with_an_alias_is_set_aside() {
        let of = |name: &str, alias: bool, daz: f64| {
            let mut n = node(1.5, json!([]));
            n["alias"] = json!(alias);
            let nodes = Map::from_iter([(name.to_string(), n)]);
            let c = compare(&nodes, &json!({"ids": [name], "poses": [{"label": "p", "settings": [], "values": [daz]}]}),
                Rule::Daz);
            (c.doubled.len(), c.worst > TOL)
        };
        let flex = "Genesis9/l_upperarm:body_bs_FlexBicep_l";
        assert_eq!(of(flex, true, 3.0), (1, false));
        assert_eq!(of(flex, true, 3.1), (0, true));
        assert_eq!(of(flex, false, 3.0), (0, true));
        assert_eq!(of("Genesis9/l_upperarm:body_bs_Other", true, 3.0), (0, true));
        assert_eq!(of("Genesis9/body_bs_FlexBicep_l:Value", true, 3.0), (1, false));
        for other in ["Genesis9/body_bs_Flex:Value", "Genesis9/body_bs_FlexA:Other", "Other/a:body_bs_FlexA",
            "Genesis9/a:body_bs_Flex-A"] {
            assert!(!is_flex(other), "{other}");
        }
    }
}
