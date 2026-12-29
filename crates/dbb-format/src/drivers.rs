// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What an importer into Blender drives by a figure's controls (spec/FORMAT.md "Controls", "Sliders"): the shape keys
//! of its correctives and expression morphs, its driven bone channels, and on the helper bones (`sliders::helper_name`)
//! what its controls add to its bone channels, its moved joint centres and its scales. The plan holds expressions and
//! constants; writing them is the caller's.

use crate::formula::{self as F, FErr, FNode, FResult, Id, Interner, KeyReq, Names, Node, Records};
use crate::num::{self, Float, Num};
use crate::pose::{self, M3, axis_index};
use crate::record::{field, float, items, list_of};
use crate::sliders as S;
use crate::value::{Other, Value};
use crate::{Error, Result};
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

const DEG: f64 = 180.0 / std::f64::consts::PI;

/// What is in Blender: the armature's Daz bones (`name`, `parent`, `inherits_scale`), the names of all its bones,
/// helpers included, and those of the mesh's shape keys
pub struct Have<'a> {
    pub bones: &'a [Value],
    pub posed: &'a HashSet<String>,
    pub keys: &'a HashSet<String>,
}

/// What a variable of a driver reads
#[derive(Clone, Debug)]
pub enum Reads {
    /// a bone's Euler channel (0 to 2)
    Bone(String, usize),
    /// a slider's own value
    Slider(Value),
    /// a hidden property: a control with a driver of its own
    Control(Value),
}

/// A driver's expression and its variables
pub type Driver = (String, Vec<(String, Reads)>);

/// What a job sets: a constant, or a driver
#[derive(Clone, Debug)]
pub enum Set {
    To(f64),
    By(Driver),
}

/// The property a job sets
#[derive(Clone, Debug, PartialEq)]
pub enum Place {
    /// a shape key's value
    Key(String),
    /// a pose bone's `scale`, `rotation_euler` or `location` component
    Bone(String, &'static str, usize),
}

#[derive(Clone, Debug)]
pub struct Job {
    pub place: Place,
    /// what it is, for messages
    pub label: String,
    /// what it counts as (a scale's three components count once)
    pub count: Option<&'static str>,
    pub set: Set,
}

#[derive(Clone, Debug, Default)]
pub struct Plan {
    /// what is not driven and why
    pub problems: Vec<String>,
    /// the figure's scale as sent, which its "figure" helpers' drivers divide by (None: not driven)
    pub figure_scale: Option<f64>,
    /// the controls computed in a hidden property, each after those it reads
    pub hidden: Vec<(Value, Driver)>,
    pub jobs: Vec<Job>,
}

/// A node's key: a tuple, which no control's id is
fn key(parts: &[&str], index: Option<usize>) -> Value {
    let mut items: Vec<Value> = parts.iter().map(|p| Value::str(*p)).collect();
    items.extend(index.map(|i| Value::Int(i as i64)));
    let repr = format!("({})", items.iter().map(Value::repr).collect::<Vec<_>>().join(", "));
    Value::Other(Box::new(Other { type_name: "tuple".into(), items: Some(items), repr }))
}

/// The interned ids, shared by the nodes and the callbacks of `plan_drivers`
#[derive(Default)]
struct Ids(RefCell<Interner>);

impl Ids {
    fn of(&self, v: &Value) -> Id {
        self.0.borrow_mut().intern(v)
    }
    fn value(&self, id: Id) -> Value {
        self.0.borrow().value(id).clone()
    }
    fn error(&self, e: FErr) -> Error {
        F::error_of(e, &self.0.borrow(), None)
    }
}

impl Names for Ids {
    fn repr(&self, id: Id) -> String {
        self.value(id).repr()
    }
    fn str(&self, id: Id) -> String {
        self.value(id).py_str()
    }
}

#[derive(Default)]
struct Nodes(HashMap<Id, Rc<FNode>>);

impl F::Folded for Nodes {
    fn node(&mut self, id: Id) -> FResult<Rc<FNode>> {
        self.0.get(&id).cloned().ok_or(FErr::Key(id))
    }
}

/// Bone name -> entry of the skeletons of `chain`, the nearest record's first
pub(crate) fn skeleton_of(chain: &[Value]) -> Result<HashMap<String, Value>> {
    let mut out = HashMap::new();
    for r in chain.iter().rev() {
        for b in items(field(r, "skeleton")?)? {
            out.insert(field(&b, "name")?.py_str(), b);
        }
    }
    Ok(out)
}

/// `scale_helpers` of the bones the figure `chain[0]` owns, from the scale channels of `chain`: its skeleton's bones,
/// for a fitted figure those the figures it is fitted to lack (theirs follow them). A fitted figure's own bone under a
/// bone its figure scales divides by that scale (Genesis 9 Mouth's tongue, plan item Ferry 21.1); each helper is made
/// from one figure's controls, as the last driver made on it would win. `bones`: the armature's Daz bones.
pub fn owned_scale_helpers(chain: &[Value], bones: &[Value]) -> Result<Vec<(String, S::Helper)>> {
    let mut channels = Vec::new();
    for r in chain {
        channels.extend(list_of(r, "scale_channels", false)?);
    }
    let Some((first, rest)) = chain.split_first().filter(|_| !channels.is_empty()) else { return Ok(vec![]) };
    let names = |r: &Value| items(field(r, "skeleton")?)?.iter().map(|b| Ok(field(b, "name")?.py_str())).collect::<Result<Vec<_>>>();
    let mut own: HashSet<String> = names(first)?.into_iter().collect();
    for r in rest {
        for n in names(r)? {
            own.remove(&n);
        }
    }
    Ok(S::scale_helpers(bones, &channels)?.into_iter().filter(|(n, _)| own.contains(n)).collect())
}

/// A bone's channel map and translation map, worked out once per bone
struct Maps {
    bones: HashMap<String, Value>,
    rotation: HashMap<String, [(usize, f64); 3]>,
}

impl Maps {
    fn bone(&self, name: &str) -> Result<pose::Bone> {
        pose::Bone::from_value(self.bones.get(name).ok_or_else(|| Error::Key(name.to_string()))?)
    }
    fn channels(&mut self, name: &str) -> Result<[(usize, f64); 3]> {
        if let Some(m) = self.rotation.get(name) {
            return Ok(*m);
        }
        let m = pose::channel_map(&self.bone(name)?)?;
        self.rotation.insert(name.to_string(), m);
        Ok(m)
    }
    fn translation(&self, name: &str) -> Result<M3> {
        pose::translation_map(&self.bone(name)?)
    }
}

/// The drivers of what the controls of the figure `chain[0]` drive (`chain`: with the figures it is fitted to, nearest
/// first, whose bones and controls a fitted figure's formulas may read); None when they drive nothing. With
/// `driven_only` (a pose update) only its driven bone channels. An error of the formulas themselves is an error; what
/// cannot be driven for another reason is left out and named in `problems`.
pub fn plan(chain: &[Value], have: &Have, driven_only: bool) -> Result<Option<Plan>> {
    let rec = chain.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
    let list = |name: &str| list_of(rec, name, false);
    let mut keyed = items(field(rec, "morphs")?)?;
    keyed.retain(|m| matches!(m.get("kind").and_then(Value::as_str), Some("corrective" | "expression")) && m.get("control").is_some_and(Value::truthy));
    let driven = list("driven_channels")?;
    let mut offsets = list("offset_channels")?;
    let mut pivots = list("driven_pivots")?;
    pivots.retain(|p| p.get("point").is_none_or(|p| p.as_str() == Some("center"))); // ends: Ferry 21.2
    let mut scales = list("scale_channels")?;
    let mut owned = Vec::new();
    if driven_only {
        (keyed, offsets, pivots, scales) = Default::default();
    } else {
        owned = owned_scale_helpers(chain, have.bones)?;
    }
    if [&keyed, &driven, &offsets, &pivots, &scales].iter().all(|l| l.is_empty()) && owned.is_empty() {
        return Ok(None);
    }

    let ids = Ids::default();
    let scale_ids: Vec<Value> = owned.iter().flat_map(|(_, (f, d))| f.iter().chain(d)).cloned().collect();
    let mut records = list("controls")?;
    let has: HashSet<String> = records.iter().map(|c| Ok(field(c, "id")?.py_str())).collect::<Result<_>>()?;
    if scale_ids.iter().any(|c| !has.contains(&c.py_str())) {
        records = S::chain_controls(chain)?; // a fitted figure's own bones divide by its figure's scales
    }
    let mut controls = Records::new(&records, &mut ids.0.borrow_mut())?;
    let mut roots = Vec::new();
    for x in keyed.iter().chain(&driven).chain(&offsets).chain(&pivots).chain(&scales) {
        roots.push(ids.of(field(x, "control")?));
    }
    roots.extend(scale_ids.iter().map(|c| ids.of(c)));
    let sliders: HashSet<Id> = S::slider_ids(&records)?.iter().map(|c| ids.of(c)).collect();
    let folded = F::fold(&mut controls, &roots, &sliders, &ids).map_err(|e| ids.error(e))?;
    let mut nodes = Nodes(folded.into_iter().collect());
    let sources = controls.sources;

    let mut out = Plan::default();
    let mut maps = Maps { bones: skeleton_of(chain)?, rotation: HashMap::new() };
    let mut jobs: Vec<(Id, Place, String, Option<&'static str>)> = Vec::new();
    // a node of its own for something driven: its id
    fn add(nodes: &mut Nodes, ids: &Ids, k: Value, terms: &[(f64, Id)], constant: f64) -> Result<Id> {
        let node = F::sum_node(nodes, terms, constant).map_err(|e| ids.error(e))?;
        let id = ids.of(&k);
        nodes.0.insert(id, Rc::new(node));
        Ok(id)
    }

    for m in &keyed {
        let name = field(m, "name")?.py_str();
        if !have.keys.contains(&name) {
            continue;
        }
        let (kind, count) = match field(m, "kind")?.as_str() {
            Some("corrective") => ("corrective", "correctives"),
            _ => ("expression", "expressions"),
        };
        let mut id = ids.of(field(m, "control")?);
        if let Some(base) = m.get("base").filter(|b| b.truthy()) {
            // in the rest shape at its base (a shape slider's morph, spec/FORMAT.md "Sliders")
            id = add(&mut nodes, &ids, key(&["key", &name], None), &[(1.0, id)], -float(base)?)?;
        }
        jobs.push((id, Place::Key(name.clone()), format!("{kind} {name}"), Some(count)));
    }

    // scales (Ferry 21.1): each helper's from the scale controls, the figure's on its root bones' "figure" helpers
    for (name, (factors, divisors)) in &owned {
        let owner = S::helper_name(name, "offset");
        if !have.posed.contains(&owner) {
            continue;
        }
        let of = |l: &[Value]| l.iter().map(|c| ids.of(c)).collect::<Vec<_>>();
        let node = match F::product_node(&mut nodes, &of(factors), &of(divisors), &ids).map_err(|e| ids.error(e)) {
            Err(Error::Formula(e)) => {
                out.problems.push(format!("{name} scale not driven: {e}"));
                continue;
            }
            r => r?,
        };
        let id = ids.of(&key(&["scale", name], None));
        nodes.0.insert(id, Rc::new(node));
        for i in 0..3 {
            jobs.push((id, Place::Bone(owner.clone(), "scale", i), format!("{name} scale"), (i == 0).then_some("scales")));
        }
    }
    if let Some(s) = scales.iter().find(|s| s.get("bone").is_some_and(Value::is_null)) {
        // the armature object holds the scale as sent: the helpers scale by the control's value over that
        let control = field(s, "control")?;
        let values = S::control_values(chain, None)?;
        let sent = values.iter().find(|(id, _)| id.py_str() == control.py_str()).map_or(0.0, |(_, v)| v.f());
        let mut helpers = Vec::new();
        for b in have.bones {
            if field(b, "parent")?.is_null() {
                helpers.push(S::helper_name(&field(b, "name")?.py_str(), "figure"));
            }
        }
        helpers.retain(|h| have.posed.contains(h));
        if sent.abs() > 1e-9 && !helpers.is_empty() {
            out.figure_scale = Some(sent);
            let node = match F::product_node(&mut nodes, &[ids.of(control)], &[], &ids).map_err(|e| ids.error(e))? {
                FNode::Const(v) => FNode::Const(v / sent),
                FNode::Node(n) => FNode::Node(Node { factor: n.factor.map(|f| Float(f.f() / sent)), ..n }),
            };
            let id = ids.of(&key(&["figure scale"], None));
            nodes.0.insert(id, Rc::new(node));
            for (k, owner) in helpers.iter().enumerate() {
                for i in 0..3 {
                    let count = (i == 0 && k == 0).then_some("scales");
                    jobs.push((id, Place::Bone(owner.clone(), "scale", i), "figure scale".into(), count));
                }
            }
        } else if !helpers.is_empty() {
            out.problems.push("the figure's scale is 0 and is not driven".into());
        }
    }

    // bone channels and joint centres: (axis, control id) of each (kind, bone, channel), in the order first met
    let mut groups: Vec<((&str, String, String), Vec<(usize, Id)>)> = Vec::new();
    let mut at: HashMap<(&str, String, String), usize> = HashMap::new();
    for (kind, list) in [("driven", &driven), ("offset", &offsets), ("pivot", &pivots)] {
        for d in list {
            let channel = if kind == "pivot" { "centre".to_string() } else { field(d, "channel")?.py_str() };
            let k = (kind, field(d, "bone")?.py_str(), channel);
            let i = *at.entry(k.clone()).or_insert_with(|| {
                groups.push((k, Vec::new()));
                groups.len() - 1
            });
            let (axis, control) = (axis_index(field(d, "axis")?)?, ids.of(field(d, "control")?));
            match groups[i].1.iter_mut().find(|(a, _)| *a == axis) {
                Some(slot) => slot.1 = control,
                None => groups[i].1.push((axis, control)),
            }
        }
    }
    let mut posed: HashMap<String, Value> = HashMap::new();
    for p in items(field(rec, "pose")?)? {
        posed.insert(field(&p, "bone")?.py_str(), p);
    }
    for ((kind, bone, channel), controls) in &groups {
        let (kind, count, owner) = match *kind {
            "driven" => ("driven", "channels", bone.clone()),
            "offset" => ("offset", "offsets", S::helper_name(bone, "offset")),
            _ => ("pivot", "pivots", S::helper_name(bone, "pivot+")),
        };
        let Some(entry) = maps.bones.get(bone).cloned().filter(|_| have.posed.contains(&owner)) else { continue };
        let label = format!("{bone} {kind} {channel}");
        if channel == "rotation" {
            let map = maps.channels(bone)?;
            for &(a, control) in controls {
                let (index, sign) = map[a];
                let k = key(&[kind, bone, "rotation"], Some(index));
                let id = add(&mut nodes, &ids, k, &[(sign / DEG, control)], 0.0)?;
                jobs.push((id, Place::Bone(owner.clone(), "rotation_euler", index), format!("{label} {}", ["x", "y", "z"][a]), Some(count)));
            }
            continue;
        }
        // a Blender location component mixes the Daz axes: driven translations keep their other axes' current values, a
        // centre moved by d = (control - centre) on its axes moves there (pivot+) and back (pivot-)
        let map = maps.translation(bone)?;
        for (i, row) in map.iter().enumerate() {
            let given = |k: usize| controls.iter().find(|(a, _)| *a == k).map(|(_, c)| *c);
            let terms: Vec<(f64, Id)> =
                (0..3).filter(|&k| row[k].abs() >= 1e-12).filter_map(|k| given(k).map(|c| (row[k], c))).collect();
            if terms.is_empty() {
                continue;
            }
            let of = |record: &Value, name: &str, driven: bool| -> Result<f64> {
                let v = field(record, name)?;
                let mut products = Vec::new();
                for k in (0..3).filter(|&k| given(k).is_some() == driven) {
                    products.push(Float(row[k]) * crate::record::num_item(v, k as i64)?);
                }
                Ok(num::sum(products).f())
            };
            let constant = match kind {
                "driven" => of(posed.get(bone).ok_or_else(|| Error::Key(bone.clone()))?, "translation", false)?,
                "pivot" => -of(&entry, "center", true)?,
                _ => 0.0,
            };
            let id = add(&mut nodes, &ids, key(&[kind, bone, "location"], Some(i)), &terms, constant)?;
            let axis = ["X", "Y", "Z"][i];
            jobs.push((id, Place::Bone(owner.clone(), "location", i), format!("{label} (Blender {axis})"), Some(count)));
            let back = S::helper_name(bone, "pivot-");
            if kind == "pivot" && have.posed.contains(&back) {
                let terms: Vec<(f64, Id)> = terms.iter().map(|&(s, c)| (-s, c)).collect();
                let id = add(&mut nodes, &ids, key(&["pivot-", bone, "location"], Some(i)), &terms, -constant)?;
                jobs.push((id, Place::Bone(back, "location", i), format!("{label} back (Blender {axis})"), None));
            }
        }
    }

    // the drivers: variables standing for a bone's channel, a slider or a hidden property
    let reads: RefCell<HashMap<Id, Reads>> = Default::default();
    let read_id = |r: Reads| -> Id {
        let id = ids.of(&match &r {
            Reads::Bone(b, i) => key(&["bone", b], Some(*i)),
            Reads::Slider(c) => key(&["slider", &c.repr()], None),
            Reads::Control(c) => key(&["control", &c.repr()], None),
        });
        reads.borrow_mut().entry(id).or_insert(r);
        id
    };
    let mut keyof = |req: KeyReq| -> FResult<(Id, Num)> {
        let src = match req {
            KeyReq::Slider(id) => return Ok((read_id(Reads::Slider(ids.value(id))), Float(1.0))),
            KeyReq::Source(i) => &sources[i],
        };
        let bone = field(src, "bone")?.py_str();
        let (index, sign) = maps.channels(&bone)?[axis_index(field(src, "axis")?)?];
        Ok((read_id(Reads::Bone(bone, index)), Float(sign * DEG)))
    };
    let mut control_key = |id: Id| -> FResult<Id> { Ok(read_id(Reads::Control(ids.value(id)))) };
    let mut split_id = |cid: Id, k: usize| -> FResult<Id> {
        let name = match ids.value(cid) {
            Value::Other(o) => o.items.unwrap_or_default().iter().map(Value::py_str).collect::<Vec<_>>().join("/"),
            v => v.py_str(),
        };
        Ok(ids.of(&Value::str(&format!("{name}#{k}"))))
    };
    let mut keys = F::DriverKeys { keyof: &mut keyof, control_key: &mut control_key, split_id: &mut split_id };
    let targets: Vec<Id> = jobs.iter().map(|j| j.0).collect();
    let mut drivers: HashMap<Id, F::Driver> = HashMap::new();
    let mut cut: Vec<Id> = Vec::new();
    match F::plan_drivers(&mut nodes, &targets, &mut keys, F::EXPRESSION_LIMIT, &ids).map_err(|e| ids.error(e)) {
        Ok((d, c)) => {
            drivers.extend(d);
            cut = c;
        }
        Err(Error::Formula(_)) => {
            // plan one at a time and leave out what cannot be driven
            for (id, _, label, _) in &jobs {
                match F::plan_drivers(&mut nodes, &[*id], &mut keys, F::EXPRESSION_LIMIT, &ids).map_err(|e| ids.error(e)) {
                    Ok((d, c)) => {
                        drivers.extend(d);
                        for x in c {
                            if !cut.contains(&x) {
                                cut.push(x);
                            }
                        }
                    }
                    Err(Error::Formula(e)) => out.problems.push(format!("{label} not driven: {e}")),
                    Err(e) => return Err(e),
                }
            }
        }
        Err(e) => return Err(e),
    }

    let reads = reads.into_inner();
    let driver = |(expression, variables): &F::Driver| -> Driver {
        (expression.clone(), variables.iter().map(|(name, id)| (name.clone(), reads[id].clone())).collect())
    };
    out.hidden = cut.iter().map(|c| (ids.value(*c), driver(&drivers[c]))).collect();
    for (id, place, label, count) in jobs {
        let Some(d) = drivers.get(&id) else { continue };
        let set = match &*nodes.0[&id] {
            FNode::Const(v) => Set::To(*v),
            FNode::Node(_) => Set::By(driver(d)),
        };
        out.jobs.push(Job { place, label, count, set });
    }
    Ok(Some(out))
}
