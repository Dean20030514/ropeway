// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A figure as a game engine takes it (plan item 114, spec/ENGINE.md): what drives its corrective shapes once its
//! shape is fixed, its geografts and hidden faces worked into one mesh, its bone weights, and its bones at rest and
//! posed. Blender's side (blender/ropeway/engine.py) measures the figure and writes the file.

use crate::drivers::skeleton_of;
use crate::formula::{self as F, FNode, Interner, Interp, Op, Records, Source};
use crate::num::Float;
use crate::pose::{self, axis_index};
use crate::record::{field, items};
use crate::sliders::chain_controls;
use crate::value::{Dict, Value};
use crate::{Error, Result};
use std::collections::{HashMap, HashSet};

// ------------------------------------------------------------------ what drives the shapes

/// A shape key whose value the figure's formulas give
#[derive(Clone, Debug, PartialEq)]
pub struct Shape {
    pub name: String,
    /// the id of the control it follows, None when that is the same in every pose
    pub control: Option<String>,
    /// what is taken off the control's value (the rest shape holds it), or the value itself without a control
    pub less: f64,
}

/// The shape keys of a figure's meshes and the controls they follow
#[derive(Clone, Debug, Default)]
pub struct Driven {
    /// for each chain given, its driven keys
    pub shapes: Vec<Vec<Shape>>,
    /// Control records of the file (spec/ENGINE.md), each after those it reads
    pub controls: Vec<Value>,
    /// the bones they read
    pub bones: Vec<String>,
}

/// The driven shape keys of the figures `chains` (each with those it is fitted to, nearest first: the kept formulas
/// `skeleton`, `controls`, `morphs`) with the sliders fixed at `sliders` (id -> value, 0 for one it lacks). An id that
/// stands for another formula in another chain has a number after it there.
pub fn driven(chains: &[Vec<Value>], sliders: &HashMap<String, f64>) -> Result<Driven> {
    let mut out = Driven::default();
    let mut bones = HashSet::new();
    let all = chains.iter().map(|c| chain_controls(c)).collect::<Result<Vec<_>>>()?;
    let mut taken = HashSet::new(); // the ids there are
    for c in all.iter().flatten() {
        taken.insert(field(c, "id")?.py_str());
    }
    let mut written: HashMap<String, Vec<(String, String)>> = HashMap::new(); // id -> [(what a record says, its id in the file)]
    for (chain, mut records) in chains.iter().zip(all) {
        let first = chain.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
        let mut keys = Vec::new(); // (name, control, base)
        for m in items(field(first, "morphs")?)? {
            let name = field(&m, "name")?.py_str();
            let mut from = Some(m.clone());
            if !field(&m, "control")?.truthy() {
                // it follows the key of the same name of the nearest figure it is fitted to that drives one
                from = None;
                for r in &chain[1..] {
                    let theirs = items(field(r, "morphs")?)?;
                    from = theirs.into_iter().find(|t| {
                        t.get("name").is_some_and(|n| n.py_str() == name) && t.get("control").is_some_and(Value::truthy)
                    });
                    if from.is_some() {
                        break;
                    }
                }
            }
            if let Some(m) = from {
                let base = m.get("base").map(crate::record::float).transpose()?.unwrap_or(0.0);
                keys.push((name, field(&m, "control")?.clone(), base));
            }
        }
        for c in &mut records {
            let own = sliders.get(&field(c, "id")?.py_str()).copied().unwrap_or(0.0);
            if let Value::Dict(d) = c
                && d.get("slider").is_some_and(Value::truthy)
            {
                d.insert("value", Value::Float(own));
            }
        }
        let mut ids = Interner::default();
        let mut controls = Records::new(&records, &mut ids)?;
        let roots: Vec<_> = keys.iter().map(|k| ids.intern(&k.1)).collect();
        let nodes = F::fold(&mut controls, &roots, &HashSet::new(), &ids).map_err(|e| F::error_of(e, &ids, None))?;
        let skeleton = skeleton_of(chain)?;
        let mut called: HashMap<_, String> = HashMap::new(); // a node -> its id in the file
        for (id, node) in &nodes {
            let FNode::Node(n) = &**node else { continue };
            let name = ids.value(*id).py_str();
            let mut d = Dict::new();
            d.insert("value", Value::Float(n.value.clone()?.f()));
            d.insert("factor", Value::Float(n.factor.clone()?.f()));
            if n.clamped.clone()? {
                d.insert("min", Value::Float(n.min.clone()?.f()));
                d.insert("max", Value::Float(n.max.clone()?.f()));
            }
            let mut inputs = Vec::new();
            for i in n.inputs.clone()? {
                let mut e = Dict::new();
                match i.source.clone()? {
                    Source::Control(c) => e.insert("control", Value::str(&called[&c])),
                    Source::Other(k) => {
                        let source = &controls.sources[k];
                        let bone = field(source, "bone")?.py_str();
                        let record = skeleton.get(&bone).ok_or_else(|| Error::Key(bone.clone()))?;
                        let (index, sign) = pose::channel_map(&pose::Bone::from_value(record)?)?[axis_index(field(source, "axis")?)?];
                        e.insert("bone", Value::str(&bone));
                        e.insert("axis", Value::str(["x", "y", "z"][index]));
                        e.insert("sign", Value::Float(sign));
                        if bones.insert(bone.clone()) {
                            out.bones.push(bone);
                        }
                    }
                }
                let op = i.op.clone()?;
                e.insert("op", Value::str(match op {
                    Op::Add => "add",
                    Op::Multiply => "multiply",
                    Op::Spline => "spline",
                    Op::Divide | Op::Other(_) => return Err(Error::Formula(format!("a formula of {name} cannot be written"))),
                }));
                if op == Op::Spline {
                    e.insert("keys", curve(&i.keys, &i.interpolation)?);
                    if matches!(i.interpolation, Ok(Interp::Constant)) {
                        e.insert("step", Value::Bool(true));
                    }
                } else {
                    e.insert("scalar", Value::Float(i.scalar.clone()?.f()));
                    e.insert("addend", Value::Float(i.addend.clone()?.f()));
                }
                inputs.push(Value::Dict(e));
            }
            d.insert("inputs", Value::List(inputs));
            let mut record = Value::Dict(d);
            let says = format!("{record:?}");
            let theirs = written.entry(name.clone()).or_default();
            if let Some((_, own)) = theirs.iter().find(|(s, _)| *s == says) {
                called.insert(*id, own.clone()); // the figure's, read by what it wears too
                continue;
            }
            let mut own = name.clone();
            if !theirs.is_empty() {
                own = (2..).map(|n| format!("{name} {n}")).find(|x| !taken.contains(x)).unwrap();
                taken.insert(own.clone());
            }
            theirs.push((says, own.clone()));
            if let Value::Dict(d) = &mut record {
                d.0.insert(0, ("id".into(), Value::str(&own)));
            }
            out.controls.push(record);
            called.insert(*id, own);
        }
        let nodes: HashMap<_, _> = nodes.into_iter().collect();
        out.shapes.push(
            keys.into_iter()
                .zip(&roots)
                .map(|((name, _, base), id)| match &*nodes[id] {
                    FNode::Const(v) => Shape { name, control: None, less: v - base },
                    FNode::Node(_) => Shape { name, control: Some(called[id].clone()), less: base },
                })
                .collect(),
        );
    }
    Ok(out)
}

/// The keys [x, y, slope before, slope after] of a spline, a cubic between two of them (Unity's and Unreal's curves are
/// the same); flat before the first and after the last
fn curve(keys: &F::F<Vec<F::Key>>, interpolation: &F::F<Interp>) -> Result<Value> {
    let points: Vec<[f64; 2]> =
        keys.clone()?.into_iter().map(|[x, y]| Ok([x?, y?])).collect::<Result<_>>()?;
    let mut slopes = vec![[0.0; 2]; points.len()];
    for (i, (from, to, c)) in F::segments(keys, interpolation)?.into_iter().enumerate() {
        let h = to - from;
        slopes[i][1] = c[1];
        slopes[i + 1][0] = c[1] + 2.0 * c[2] * h + 3.0 * c[3] * h * h;
    }
    let row = |p: &[f64; 2], m: &[f64; 2]| Value::List([p[0], p[1], m[0], m[1]].map(Value::Float).into());
    Ok(Value::List(points.iter().zip(&slopes).map(|(p, m)| row(p, m)).collect()))
}

// ------------------------------------------------------------------ names and pictures

/// What Unreal puts `_` in the place of when it imports a name (its InterchangeHelper and NameTypes, 5.9); the last five
/// when it makes the material's asset (InterchangeTaskImportObject)
const UNREAL_REPLACES: &str = " \"',/.:|&!~@#(){}[]=;^%$`\n\r\t\\*?<>";

/// What a file for the engine calls the `n`th thing of the name `name`: with a number from the second on, cut to `room`
/// bytes of UTF-8 with it, and for Unreal without the characters it replaces
pub fn name_in_file(name: &str, n: usize, unreal: bool, room: usize) -> String {
    let number = match n {
        0 | 1 => String::new(),
        _ if unreal => format!("_{n}"),
        _ => format!(" {n}"),
    };
    let clean: String =
        name.chars().map(|c| if unreal && UNREAL_REPLACES.contains(c) { '_' } else { c }).collect();
    let end = (0..=room.saturating_sub(number.len()).min(clean.len())).rev().find(|&i| clean.is_char_boundary(i)).unwrap_or(0);
    format!("{}{number}", &clean[..end])
}

/// The pictures the text of a `.materials.json` (spec/ENGINE.md) lists, as their names in the folder `Textures`; None when
/// it is no such file. Only names as the export makes them: anything else the text says could be a file of the user's.
pub fn listed_pictures(text: &str) -> Result<Option<Vec<String>>> {
    let data = crate::json::loads_any(text).map_err(Error::Value)?;
    if data.get("format").and_then(Value::as_str) != Some("ropeway-engine-materials") {
        return Ok(None);
    }
    let ours = |path: &str| {
        let name = path.strip_prefix("Textures/")?;
        let stem = ["BaseMap", "MaskMap", "Normal", "BaseColor", "ORM"]
            .iter()
            .find_map(|kind| name.strip_suffix(".png")?.strip_suffix(kind)?.strip_suffix('_'))?;
        let plain = !stem.is_empty() && stem.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_');
        plain.then(|| name.to_string())
    };
    let Some(Value::List(rows)) = data.get("materials") else { return Ok(Some(vec![])) };
    let listed = rows.iter().flat_map(|m| ["color", "mask", "normal"].map(|what| m.get(what)));
    Ok(Some(listed.filter_map(|v| ours(v?.as_str()?)).collect()))
}

// ------------------------------------------------------------------ one mesh

/// A mesh made of parts of others: which of their vertices, faces and face corners it has
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Joined {
    pub verts: Vec<u32>,
    pub faces: Vec<u32>,
    pub sizes: Vec<u32>,
    pub loops: Vec<u32>,
    /// the new vertex of each corner
    pub corners: Vec<u32>,
}

/// The faces (`sizes`, `corners`: vertex indices) not in `drop`, over the vertices they use, where a vertex `same`
/// names another one for (not negative) is that one: a geograft's edge on its figure's. A face that keeps fewer than
/// three corners goes.
pub fn join(sizes: &[u32], corners: &[u32], same: &[i32], drop: &[bool]) -> Result<Joined> {
    let bad = || Error::Index("a face corner without a vertex".into());
    if drop.len() != sizes.len() || sizes.iter().map(|&n| n as usize).sum::<usize>() != corners.len() {
        return Err(bad());
    }
    let root = |v: u32| -> Result<u32> {
        let mut v = v;
        for _ in 0..same.len() {
            match u32::try_from(*same.get(v as usize).ok_or_else(bad)?) {
                Ok(next) if next != v => v = next,
                _ => return Ok(v),
            }
        }
        Err(Error::Value("vertices welded in a circle".into()))
    };
    let mut out = Joined::default();
    let mut used = vec![false; same.len()];
    let mut at = 0usize;
    for (f, &n) in sizes.iter().enumerate() {
        let from = at;
        at += n as usize;
        if drop[f] {
            continue;
        }
        let mut kept: Vec<(u32, u32)> = Vec::with_capacity(n as usize);
        for (l, &v) in corners[from..at].iter().enumerate() {
            let v = root(v)?;
            if kept.last().is_none_or(|k| k.1 != v) {
                kept.push(((from + l) as u32, v));
            }
        }
        if kept.len() > 1 && kept[0].1 == kept[kept.len() - 1].1 {
            kept.pop();
        }
        if kept.len() < 3 {
            continue;
        }
        out.faces.push(f as u32);
        out.sizes.push(kept.len() as u32);
        for (l, v) in kept {
            used[v as usize] = true;
            out.loops.push(l);
            out.corners.push(v);
        }
    }
    let mut index = vec![0u32; same.len()];
    for (v, _) in used.iter().enumerate().filter(|(_, u)| **u) {
        index[v] = out.verts.len() as u32;
        out.verts.push(v as u32);
    }
    for c in &mut out.corners {
        *c = index[*c as usize];
    }
    Ok(out)
}

// ------------------------------------------------------------------ pictures

/// How the materials of a mesh share baked pictures (plan item 115): Daz lays a body out over several UV tiles, one or
/// more materials on each, and a picture holds the tile 0 to 1
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Tiles {
    /// the UVs of the file: each face moved by whole tiles into 0 to 1, a material that repeats its picture as a whole
    pub uv: Vec<f32>,
    /// the picture of each material
    pub pictures: Vec<u32>,
    /// whether faces of a material reach over the edge of a tile, so that its picture has to repeat
    pub repeats: Vec<bool>,
    /// whether a material's faces lie on several tiles, each of which its one picture shows
    pub several: Vec<bool>,
    /// the faces to paint, one as often as it reaches into a tile, and by how many tiles its UVs of the file move for it
    pub faces: Vec<u32>,
    pub moves: Vec<[i32; 2]>,
}

/// A UV this little over the edge of a tile is on it
const TILE_EDGE: f64 = 1e-3;
/// Points across a tile where materials are looked for that lie over each other
const COVER: usize = 1024;
/// Tiles across which one face is painted at most
const REACH: i32 = 8;

/// Shares pictures among the materials of a mesh with the UVs `uv` (of the corners of its faces, `sizes` corners each),
/// `slots` being the material of each face and `kinds` what a material's pictures hold: those of one kind on one tile
/// share one, unless they lie over each other.
pub fn tiles(uv: &[f32], sizes: &[u32], slots: &[u32], kinds: &[u32]) -> Result<Tiles> {
    let bad = || Error::Index("a face corner without a UV or a face without a material".into());
    let corners: usize = sizes.iter().map(|&n| n as usize).sum();
    if uv.len() != 2 * corners || slots.len() != sizes.len() || slots.iter().any(|&m| m as usize >= kinds.len()) {
        return Err(bad());
    }
    let mut out = Tiles { uv: uv.to_vec(), repeats: vec![false; kinds.len()], ..Default::default() };
    // each face's corners and the tile it is on
    let mut spans = Vec::with_capacity(sizes.len());
    let mut at = 0usize;
    for (&n, &m) in sizes.iter().zip(slots) {
        let to = at + n as usize;
        let (mut low, mut high) = ([f64::MAX; 2], [f64::MIN; 2]);
        for c in uv[2 * at..2 * to].chunks_exact(2) {
            for i in 0..2 {
                low[i] = low[i].min(f64::from(c[i]));
                high[i] = high[i].max(f64::from(c[i]));
            }
        }
        let tile: [f64; 2] = std::array::from_fn(|i| (0.5 * (low[i] + high[i])).floor());
        out.repeats[m as usize] |= (0..2).any(|i| low[i] < tile[i] - TILE_EDGE || high[i] > tile[i] + 1.0 + TILE_EDGE);
        spans.push((at, to, low, high, tile));
        at = to;
    }
    // where a material starts, and its one tile
    let mut first = vec![[f64::MAX; 2]; kinds.len()];
    let mut only: Vec<Option<Option<[i64; 2]>>> = vec![None; kinds.len()];
    for (s, &m) in spans.iter().zip(slots) {
        let m = m as usize;
        let tile = s.4.map(|x| x as i64);
        for i in 0..2 {
            first[m][i] = first[m][i].min((s.2[i] + TILE_EDGE).floor());
        }
        only[m] = Some(match only[m] {
            None => Some(tile),
            Some(t) => t.filter(|&t| t == tile),
        });
    }
    out.several = only.iter().map(|t| *t == Some(None)).collect();
    let mut covers: Vec<Vec<u64>> = vec![Vec::new(); kinds.len()];
    for (f, (&(from, to, low, high, tile), &m)) in spans.iter().zip(slots).enumerate() {
        let m = m as usize;
        let back = if out.repeats[m] { first[m] } else { tile };
        for c in out.uv[2 * from..2 * to].chunks_exact_mut(2) {
            for i in 0..2 {
                c[i] = (f64::from(c[i]) - back[i]) as f32;
            }
        }
        let range = |i: usize| -> std::ops::RangeInclusive<i32> {
            if !out.repeats[m] {
                return 0..=0;
            }
            let from = (low[i] - back[i] + TILE_EDGE).floor() as i32;
            let to = ((high[i] - back[i] - TILE_EDGE).ceil() as i32 - 1).max(from);
            if to - from < REACH {
                return from..=to;
            }
            let middle = from + (to - from) / 2 - REACH / 2; // a face over so many tiles fills the ones in its middle
            middle..=middle + REACH - 1
        };
        for v in range(1) {
            for u in range(0) {
                out.faces.push(f as u32);
                out.moves.push([-u, -v]);
            }
        }
        if !out.repeats[m] && only[m].flatten().is_some() {
            if covers[m].is_empty() {
                covers[m] = vec![0; COVER * COVER / 64];
            }
            cover(&mut covers[m], &out.uv[2 * from..2 * to]);
        }
    }
    let count = |c: &[u64]| c.iter().map(|w| w.count_ones() as usize).sum::<usize>();
    let mut shared: Vec<(u32, [i64; 2], u32, Vec<u64>)> = Vec::new(); // kind, tile, picture, what is on it
    let mut pictures = 0u32;
    for m in 0..kinds.len() {
        let mine = std::mem::take(&mut covers[m]);
        let tile = if out.repeats[m] { None } else { only[m].flatten() };
        let with = tile.and_then(|t| {
            shared.iter_mut().find(|(kind, at, _, theirs)| {
                let both: usize = mine.iter().zip(theirs.iter()).map(|(a, b)| (a & b).count_ones() as usize).sum();
                (*kind, *at) == (kinds[m], t) && 100 * both <= count(&mine).min(count(theirs))
            })
        });
        if let Some((_, _, picture, theirs)) = with {
            out.pictures.push(*picture);
            theirs.iter_mut().zip(&mine).for_each(|(a, b)| *a |= b);
            continue;
        }
        out.pictures.push(pictures);
        if let Some(t) = tile {
            shared.push((kinds[m], t, pictures, mine));
        }
        pictures += 1;
    }
    Ok(out)
}

/// Marks in `grid` the points of a tile that the face with the corners `uv` lies over
fn cover(grid: &mut [u64], uv: &[f32]) {
    let p = |i: usize| [f64::from(uv[2 * i]) * COVER as f64 - 0.5, f64::from(uv[2 * i + 1]) * COVER as f64 - 0.5];
    for i in 1..(uv.len() / 2).saturating_sub(1) {
        let t = [p(0), p(i), p(i + 1)];
        let range = |k: usize| {
            let low = t.iter().map(|c| c[k]).fold(f64::MAX, f64::min).ceil().max(0.0);
            let high = t.iter().map(|c| c[k]).fold(f64::MIN, f64::max).floor().min(COVER as f64 - 1.0);
            (low as usize, if high < low { None } else { Some(high as usize) })
        };
        let ((x0, Some(x1)), (y0, Some(y1))) = (range(0), range(1)) else { continue };
        for y in y0..=y1 {
            for x in x0..=x1 {
                let side = |a: [f64; 2], b: [f64; 2]| (b[0] - a[0]) * (y as f64 - a[1]) - (b[1] - a[1]) * (x as f64 - a[0]);
                let s = [side(t[0], t[1]), side(t[1], t[2]), side(t[2], t[0])];
                if s.iter().all(|&s| s >= 0.0) || s.iter().all(|&s| s <= 0.0) {
                    grid[(y * COVER + x) / 64] |= 1 << ((y * COVER + x) % 64);
                }
            }
        }
    }
}

// ------------------------------------------------------------------ weights

/// The bone weights of a mesh: (vertex, bone, weight) by vertex, the heaviest first, each vertex's adding up to 1
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Weights {
    pub verts: Vec<u32>,
    pub bones: Vec<u32>,
    pub weights: Vec<f32>,
    /// the most bones on one vertex before the limit
    pub most: usize,
    /// the largest part of a vertex's weight the limit took
    pub lost: f64,
    /// how many of the mesh's vertices have none
    pub bare: usize,
}

/// `given` (vertex, bone, weight) of a mesh of `count` vertices, at most `limit` bones on each (0: all)
pub fn weights(given: impl Iterator<Item = (u32, u32, f32)>, count: usize, limit: usize) -> Result<Weights> {
    let mut by: Vec<Vec<(u32, f64)>> = vec![Vec::new(); count];
    for (v, b, w) in given {
        let row = by.get_mut(v as usize).ok_or_else(|| Error::Index("a weight without a vertex".into()))?;
        if w > 0.0 {
            row.push((b, f64::from(w)));
        }
    }
    let mut out = Weights::default();
    for (v, row) in by.iter_mut().enumerate() {
        row.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
        out.most = out.most.max(row.len());
        let all: f64 = row.iter().map(|r| r.1).sum();
        if row.is_empty() {
            out.bare += 1;
            continue;
        }
        if limit > 0 {
            row.truncate(limit);
        }
        let kept: f64 = row.iter().map(|r| r.1).sum();
        out.lost = out.lost.max(1.0 - kept / all);
        for &(b, w) in row.iter() {
            out.verts.push(v as u32);
            out.bones.push(b);
            out.weights.push((w / kept) as f32);
        }
    }
    Ok(out)
}

/// `deltas` (x, y, z of each vertex) as the bones carry them: turned and scaled by each vertex's weighted mean of `moves`
/// (what each bone does to the skin), as an Armature modifier turns a shape key's.
pub fn carried(deltas: &[f32], w: &Weights, moves: &[M4]) -> Result<Vec<f32>> {
    let mut out = vec![0.0f64; deltas.len()];
    let mut held = vec![false; deltas.len() / 3];
    let bad = || Error::Index("a weight without a vertex or a bone".into());
    for ((&v, &b), &weight) in w.verts.iter().zip(&w.bones).zip(&w.weights) {
        let v = v as usize;
        let d = deltas.get(3 * v..3 * v + 3).ok_or_else(bad)?;
        let m = moves.get(b as usize).ok_or_else(bad)?;
        held[v] = true;
        for i in 0..3 {
            out[3 * v + i] += f64::from(weight) * (0..3).map(|k| m[i][k] * f64::from(d[k])).sum::<f64>();
        }
    }
    Ok(out.iter().enumerate().map(|(i, &x)| if held[i / 3] { x as f32 } else { deltas[i] }).collect())
}

// ------------------------------------------------------------------ bones

pub type M4 = [[f64; 4]; 4];

fn mul(a: &M4, b: &M4) -> M4 {
    std::array::from_fn(|i| std::array::from_fn(|j| (0..4).map(|k| a[i][k] * b[k][j]).sum()))
}

fn inverse(m: &M4) -> Result<M4> {
    pose::mat_inverse(&m.map(|r| r.map(Float)))
}

/// `m` without its scale, shear and mirroring: its Y axis (along the bone) as it is, X square to it; `head` its place
fn frame(m: &M4, head: [f64; 3]) -> Result<M4> {
    let axis = |j: usize| -> [f64; 3] { std::array::from_fn(|i| m[i][j]) };
    let dot = |a: [f64; 3], b: [f64; 3]| (0..3).map(|i| a[i] * b[i]).sum::<f64>();
    let unit = |v: [f64; 3]| {
        let n = dot(v, v).sqrt();
        if n < 1e-12 { Err(Error::Value("a bone scaled to nothing".into())) } else { Ok(v.map(|x| x / n)) }
    };
    let y = unit(axis(1))?;
    let x = axis(0);
    let along = dot(x, y);
    let x = unit(std::array::from_fn(|i| x[i] - along * y[i]))?;
    let z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]];
    let mut out = [[0.0; 4]; 4];
    for i in 0..3 {
        out[i] = [x[i], y[i], z[i], head[i]];
    }
    out[3][3] = 1.0;
    Ok(out)
}

/// The bones of the file at rest. `posed`: each bone's matrix in the armature as the figure stands at rest with its
/// shape, `centre` its joint in the bone's own space there (0 unless a shape slider moves it).
pub fn rests(posed: &[M4], centre: &[[f64; 3]]) -> Result<Vec<M4>> {
    posed
        .iter()
        .zip(centre)
        .map(|(p, c)| frame(p, std::array::from_fn(|i| p[i][3] + (0..3).map(|k| p[i][k] * c[k]).sum::<f64>())))
        .collect()
}

/// How each bone of the file is already turned at rest, against the bone Daz has: (w, x, y, z) in the bone's own axes.
/// A formula reads that turn and then the bone's own. `parents`: index of each bone's parent, negative for none.
pub fn starts(parents: &[i32], rest: &[M4], made: &[M4]) -> Result<Vec<[f64; 4]>> {
    let local = |all: &[M4], i: usize| -> Result<M4> {
        match usize::try_from(parents[i]) {
            Ok(p) => Ok(mul(&inverse(&all[p])?, &all[i])),
            Err(_) => Ok(all[i]),
        }
    };
    (0..made.len())
        .map(|i| {
            let m = mul(&inverse(&local(rest, i)?)?, &local(made, i)?);
            Ok(quaternion(&m))
        })
        .collect()
}

/// The unit quaternion (w, x, y, z), w not negative, of a rotation matrix
fn quaternion(m: &M4) -> [f64; 4] {
    let t = [
        1.0 + m[0][0] + m[1][1] + m[2][2],
        1.0 + m[0][0] - m[1][1] - m[2][2],
        1.0 - m[0][0] + m[1][1] - m[2][2],
        1.0 - m[0][0] - m[1][1] + m[2][2],
    ];
    let k = (1..4).fold(0, |best, i| if t[i] > t[best] { i } else { best });
    let (a, b, c) = (m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]);
    let (d, e, f) = (m[1][0] + m[0][1], m[0][2] + m[2][0], m[2][1] + m[1][2]);
    let q = match k {
        0 => [t[0], a, b, c],
        1 => [a, t[1], d, e],
        2 => [b, d, t[2], f],
        _ => [c, e, f, t[3]],
    };
    let n = q.iter().map(|x| x * x).sum::<f64>().sqrt() * if q[0] < 0.0 { -1.0 } else { 1.0 };
    q.map(|x| x / n)
}

/// What each bone of the file (`made`, at rest) is moved by from its rest, in its own space, so that it carries the
/// skin as Blender's does: `posed` and `now`, its matrix in the armature as the figure stands at rest and now.
pub fn moves(parents: &[i32], posed: &[M4], made: &[M4], now: &[M4]) -> Result<Vec<M4>> {
    let mut at = Vec::with_capacity(made.len());
    for i in 0..made.len() {
        at.push(mul(&mul(&now[i], &inverse(&posed[i])?), &made[i]));
    }
    (0..made.len())
        .map(|i| {
            let (rest, now) = match usize::try_from(parents[i]) {
                Ok(p) => (mul(&inverse(&made[p])?, &made[i]), mul(&inverse(&at[p])?, &at[i])),
                Err(_) => (made[i], at[i]),
            };
            Ok(mul(&inverse(&rest)?, &now))
        })
        .collect()
}

/// `m`, a move or a frame in metres with Z up, in centimetres (`scale` times larger); with `y_up` its place and axes
/// turned so that Y is up
pub fn turned(m: &M4, scale: f64, y_up: bool) -> M4 {
    let mut out = *m;
    for row in out.iter_mut().take(3) {
        row[3] *= scale;
    }
    if y_up { [out[0], out[2], out[1].map(|v| -v), out[3]] } else { out }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_graft_takes_the_place_of_the_faces_it_hides() {
        // a figure of two quads side by side, 0 1 2 3 and 1 4 5 2; the second hidden; a graft quad 6 7 8 9 whose edge
        // 6 9 is the figure's 1 2
        let same = [-1, -1, -1, -1, -1, -1, 1, -1, -1, 2];
        let j = join(&[4, 4, 4], &[0, 1, 2, 3, 1, 4, 5, 2, 6, 7, 8, 9], &same, &[false, true, false]).unwrap();
        assert_eq!(j.verts, [0, 1, 2, 3, 7, 8]);
        assert_eq!((j.faces, j.sizes), (vec![0, 2], vec![4, 4]));
        assert_eq!(j.loops, [0, 1, 2, 3, 8, 9, 10, 11]);
        assert_eq!(j.corners, [0, 1, 2, 3, 1, 4, 5, 2]);
        // a face whose corners fall together loses one, or goes
        let j = join(&[4, 3], &[0, 1, 2, 3, 1, 2, 3], &[-1, -1, 1, -1], &[false, false]).unwrap();
        assert_eq!((j.sizes, j.corners, j.loops), (vec![3], vec![0, 1, 2], vec![0, 1, 3]));
        assert!(join(&[3], &[0, 1, 2], &[1, 0, -1], &[false]).is_err());
        assert!(join(&[3], &[0, 1, 9], &[-1, -1, -1], &[false]).is_err());
    }

    /// the corners of a square from (u, v), `size` across
    fn square(u: f32, v: f32, size: f32) -> [f32; 8] {
        [u, v, u + size, v, u + size, v + size, u, v + size]
    }

    #[test]
    fn materials_of_one_tile_share_a_picture() {
        // 0 and 1 side by side on the tile 3, 2 over 0, 3 of another kind, 4 on the tile 0
        let uv = [
            square(3.0, 0.0, 0.5),
            square(3.5, 0.0, 0.5),
            square(3.25, 0.25, 0.25),
            square(3.0, 0.5, 0.25),
            square(0.0, 0.5, 0.25),
        ]
        .concat();
        let t = tiles(&uv, &[4; 5], &[0, 1, 2, 3, 4], &[0, 0, 0, 1, 0]).unwrap();
        assert_eq!(t.pictures, [0, 0, 1, 2, 3]);
        assert_eq!(t.uv[..8], square(0.0, 0.0, 0.5));
        assert_eq!(t.uv[8..16], square(0.5, 0.0, 0.5));
        assert_eq!(t.uv[32..], square(0.0, 0.5, 0.25));
        assert_eq!((t.faces, t.moves, t.repeats), (vec![0, 1, 2, 3, 4], vec![[0, 0]; 5], vec![false; 5]));
        assert_eq!(t.several, [false; 5]);
        // the faces 0 and 4 of one material: on the tiles 3 and 0
        assert_eq!(tiles(&uv, &[4; 5], &[0, 1, 1, 1, 0], &[0; 2]).unwrap().several, [true, false]);
        assert!(tiles(&uv, &[4; 5], &[0, 1, 2, 3, 5], &[0; 5]).is_err());
        assert!(tiles(&uv, &[4; 4], &[0; 4], &[0]).is_err());
    }

    #[test]
    fn a_picture_that_repeats_is_painted_whole() {
        // one face from -1.5 to 0.5 across and 2 to 3 up: it reaches into three tiles; another inside its last one
        let uv = [[-1.5, 2.0, 0.5, 2.0, 0.5, 3.0, -1.5, 3.0], square(0.25, 2.25, 0.5)].concat();
        let t = tiles(&uv, &[4, 4], &[0, 0], &[0]).unwrap();
        assert_eq!((&t.repeats[..], &t.pictures[..]), (&[true][..], &[0][..]));
        assert_eq!(t.uv, [[0.5, 0.0, 2.5, 0.0, 2.5, 1.0, 0.5, 1.0], square(2.25, 0.25, 0.5)].concat());
        assert_eq!((t.faces, t.moves), (vec![0, 0, 0, 1], vec![[0, 0], [-1, 0], [-2, 0], [-2, 0]]));
        // 20 tiles across: the eight in the middle
        let t = tiles(&[0.0, 0.0, 20.0, 0.0, 20.0, 1.0, 0.0, 1.0], &[4], &[0], &[0]).unwrap();
        assert_eq!((t.moves.len(), t.moves[0], t.moves[7]), (8, [-5, 0], [-12, 0]));
    }

    #[test]
    fn weights_add_up_to_one_within_the_limit() {
        let given = [(0, 5, 0.5f32), (0, 6, 0.3), (0, 7, 0.2), (2, 5, 0.25), (2, 6, 0.0)];
        let all = weights(given.into_iter(), 3, 0).unwrap();
        assert_eq!((all.most, all.bare, all.lost), (3, 1, 0.0));
        assert_eq!((all.verts, all.bones), (vec![0, 0, 0, 2], vec![5, 6, 7, 5]));
        assert_eq!(all.weights[3], 1.0);
        let two = weights(given.into_iter(), 3, 2).unwrap();
        assert_eq!(two.bones, [5, 6, 5]);
        assert!((two.lost - 0.2).abs() < 1e-7 && (two.weights[0] - 0.625).abs() < 1e-7);
        assert!(weights([(3, 0, 1.0)].into_iter(), 3, 0).is_err());
    }

    fn turn_z(degrees: f64, at: [f64; 3]) -> M4 {
        let (s, c) = degrees.to_radians().sin_cos();
        [[c, -s, 0.0, at[0]], [s, c, 0.0, at[1]], [0.0, 0.0, 1.0, at[2]], [0.0, 0.0, 0.0, 1.0]]
    }

    fn close(a: &M4, b: &M4) -> bool {
        a.iter().flatten().zip(b.iter().flatten()).all(|(x, y)| (x - y).abs() < 1e-12)
    }

    #[test]
    fn bones_carry_the_skin_and_say_how_they_are_turned() {
        // a parent at the origin, a child 1 above it; at rest the figure stands with the child turned 10 degrees and
        // twice as large, its joint moved by 0.1 along the bone
        let rest = [turn_z(0.0, [0.0; 3]), turn_z(0.0, [0.0, 1.0, 0.0])];
        let big = mul(&rest[1], &mul(&turn_z(10.0, [0.0; 3]), &[[2.0, 0.0, 0.0, 0.0], [0.0, 2.0, 0.0, 0.0], [0.0, 0.0, 2.0, 0.0], [0.0, 0.0, 0.0, 1.0]]));
        let posed = [rest[0], big];
        let made = rests(&posed, &[[0.0; 3], [0.0, 0.05, 0.0]]).unwrap();
        let (s, c) = 10f64.to_radians().sin_cos();
        assert!(close(&made[1], &turn_z(10.0, [-0.1 * s, 1.0 + 0.1 * c, 0.0])));
        let start = starts(&[-1, 0], &rest, &made).unwrap();
        assert!((start[1][3] - 5f64.to_radians().sin()).abs() < 1e-12 && start[0] == [1.0, 0.0, 0.0, 0.0]);
        // both turn: the skin the child carries goes where `now` takes it
        let now = [turn_z(30.0, [0.0; 3]), mul(&turn_z(70.0, [0.3, 0.2, 0.0]), &posed[1])];
        let moved = moves(&[-1, 0], &posed, &made, &now).unwrap();
        let parent = mul(&made[0], &moved[0]);
        let child = mul(&parent, &mul(&mul(&inverse(&made[0]).unwrap(), &made[1]), &moved[1]));
        assert!(close(&mul(&child, &inverse(&made[1]).unwrap()), &turn_z(70.0, [0.3, 0.2, 0.0])));
        assert!(close(&parent, &now[0]));
        // up is Y, in centimetres: Blender's (1, 2, 3) is Daz's (100, 300, -200)
        let t = turned(&turn_z(0.0, [1.0, 2.0, 3.0]), 100.0, true);
        assert_eq!([t[0][3], t[1][3], t[2][3]], [100.0, 300.0, -200.0]);
    }

    fn record(json: &str) -> Value {
        crate::json::loads_any(json).unwrap()
    }

    #[test]
    fn curves_have_slopes() {
        // 0 at 0, 2 at 1, 3 at 3: a straight curve's slopes are 2 and 0.5; a smooth one has none at its ends and
        // (3 - 0) / (3 - 0) = 1 in the middle; a stepped one has none
        let keys: F::F<Vec<F::Key>> = Ok(vec![[Ok(0.0), Ok(0.0)], [Ok(1.0), Ok(2.0)], [Ok(3.0), Ok(3.0)]]);
        let of = |i: Interp| crate::json::dumps(&curve(&keys, &Ok(i)).unwrap(), false).unwrap().replace(' ', "");
        assert_eq!(of(Interp::Linear), "[[0.0,0.0,0.0,2.0],[1.0,2.0,2.0,0.5],[3.0,3.0,0.5,0.0]]");
        assert_eq!(of(Interp::Tcb), "[[0.0,0.0,0.0,0.0],[1.0,2.0,1.0,1.0],[3.0,3.0,0.0,0.0]]");
        assert_eq!(of(Interp::Constant), "[[0.0,0.0,0.0,0.0],[1.0,2.0,0.0,0.0],[3.0,3.0,0.0,0.0]]");
    }

    #[test]
    fn a_shape_turns_with_the_bones() {
        // half of a bone turned 90 degrees, half of one that stands still: (1, 0, 0) becomes (0.5, 0.5, 0)
        let w = weights([(0, 0, 0.5f32), (0, 1, 0.5)].into_iter(), 2, 0).unwrap();
        let moves = [turn_z(90.0, [5.0, 5.0, 5.0]), turn_z(0.0, [0.0; 3])];
        let got = carried(&[1.0, 0.0, 0.0, 7.0, 8.0, 9.0], &w, &moves).unwrap();
        assert!(got.iter().zip([0.5, 0.5, 0.0, 7.0, 8.0, 9.0]).all(|(a, b): (&f32, f32)| (a - b).abs() < 1e-6));
    }

    #[test]
    fn correctives_keep_what_the_pose_drives() {
        // a corrective from a bone, one from a bone times a shape slider, one from a pose slider, and a shirt's that
        // follows the figure's
        let bone = r#"{"name":"b","label":"b","parent":null,"center":[0,0,0],"end":[0,10,0],"orientation":[1,0,0,0],
            "rotation_order":"YXZ","inherits_scale":true}"#;
        let figure = record(&format!(
            r#"{{"skeleton":[{bone}],"morphs":[{{"name":"bend","kind":"corrective","control":"F:bend"}},
              {{"name":"fat","kind":"expression","control":"F:fat","base":0.25}},
              {{"name":"smile","kind":"expression","control":"F:Smile"}}],
            "controls":[
              {{"id":"F:bend","value":0,"clamped":true,"min":0,"max":1,"slider":false,"inputs":[
                {{"op":"spline","source":{{"bone":"b","channel":"rotation","axis":"x"}},"interpolation":"linear","keys":[[0,0],[90,1]]}}]}},
              {{"id":"F:Heavy","value":0.7,"clamped":false,"min":0,"max":1,"slider":true,"shape":true,"inputs":[]}},
              {{"id":"F:fat","value":0,"clamped":false,"min":0,"max":1,"slider":false,"inputs":[
                {{"op":"add","source":{{"control":"F:bend"}},"scalar":2,"addend":0}},
                {{"op":"multiply","source":{{"control":"F:Heavy"}},"scalar":1,"addend":0}}]}},
              {{"id":"F:Smile","value":0.4,"clamped":true,"min":0,"max":1,"slider":true,"inputs":[]}}]}}"#
        ));
        let shirt = record(
            r#"{"skeleton":[],"controls":[],"morphs":[{"name":"bend","kind":"corrective","control":null},
            {"name":"own","kind":"corrective","control":null}]}"#,
        );
        let sliders = HashMap::from([("F:Heavy".to_string(), 0.5)]);
        let d = driven(&[vec![figure.clone()], vec![shirt, figure]], &sliders).unwrap();
        let shape = |name: &str, control: Option<&str>, less| Shape { name: name.into(), control: control.map(Into::into), less };
        assert_eq!(d.shapes[0], [shape("bend", Some("F:bend"), 0.0), shape("fat", Some("F:fat"), 0.25), shape("smile", None, 0.0)]);
        assert_eq!(d.shapes[1], [shape("bend", Some("F:bend"), 0.0)]);
        assert_eq!(d.bones, ["b"]);
        let ids: Vec<String> = d.controls.iter().map(|c| c.get("id").unwrap().py_str()).collect();
        assert_eq!(ids, ["F:bend", "F:fat"]);
        assert_eq!(d.controls[1].get("factor").and_then(|v| v.num_or_bool()).map(|n| n.f()), Some(0.5));
        assert!(d.controls[0].get("min").is_some() && d.controls[1].get("min").is_none());
        let input = &items(d.controls[0].get("inputs").unwrap()).unwrap()[0];
        assert_eq!((input.get("bone").unwrap().py_str(), input.get("axis").unwrap().py_str()), ("b".into(), "x".into()));
    }

    #[test]
    fn one_id_with_two_formulas_is_two_controls() {
        // three shirts of the user's own with a control `S:fix`, full at 90, 45 and 90 degrees, and one that doubles it,
        // whose record is the same in all three; the first has a `S:fix 2` already
        let shirt = |full: i32, more: &str| {
            record(&format!(
                r#"{{"skeleton":[{{"name":"b","label":"b","parent":null,"center":[0,0,0],"end":[0,10,0],"orientation":[1,0,0,0],
                "rotation_order":"YXZ","inherits_scale":true}}],
                "morphs":[{{"name":"fix","kind":"corrective","control":"S:fix"}},{{"name":"twice","kind":"corrective","control":"S:twice"}}
                {}],
                "controls":[
                  {{"id":"S:fix","value":0,"clamped":false,"min":0,"max":1,"slider":false,"inputs":[
                    {{"op":"spline","source":{{"bone":"b","channel":"rotation","axis":"x"}},"interpolation":"linear","keys":[[0,0],[{full},1]]}}]}},
                  {{"id":"S:fix 2","value":0,"clamped":false,"min":0,"max":1,"slider":false,"inputs":[
                    {{"op":"add","source":{{"bone":"b","channel":"rotation","axis":"y"}},"scalar":1,"addend":0}}]}},
                  {{"id":"S:twice","value":0,"clamped":false,"min":0,"max":1,"slider":false,"inputs":[
                    {{"op":"add","source":{{"control":"S:fix"}},"scalar":2,"addend":0}}]}}]}}"#,
                more
            ))
        };
        let own = r#",{"name":"other","kind":"corrective","control":"S:fix 2"}"#;
        let d = driven(&[vec![shirt(90, own)], vec![shirt(45, "")], vec![shirt(90, "")]], &HashMap::new()).unwrap();
        let of = |i: usize| -> Vec<_> { d.shapes[i].iter().map(|s| s.control.clone().unwrap()).collect() };
        assert_eq!(of(0), ["S:fix", "S:twice", "S:fix 2"]);
        assert_eq!(of(1), ["S:fix 3", "S:twice 2"]);
        assert_eq!(of(2), ["S:fix", "S:twice"]);
        let input = |id: &str| {
            let c = d.controls.iter().find(|c| c.get("id").unwrap().py_str() == id).unwrap();
            items(c.get("inputs").unwrap()).unwrap()[0].clone()
        };
        assert_eq!(d.controls.len(), 5);
        assert_eq!(crate::json::dumps(input("S:fix 3").get("keys").unwrap(), false).unwrap().replace(' ', "").split(',').nth(4), Some("[45.0"));
        assert_eq!(input("S:twice 2").get("control").unwrap().py_str(), "S:fix 3");
        assert_eq!(input("S:twice").get("control").unwrap().py_str(), "S:fix");
    }

    #[test]
    fn names_fit_the_file_and_the_engine() {
        assert_eq!(name_in_file("Smile Full Face", 1, false, 63), "Smile Full Face");
        assert_eq!(name_in_file("Smile Full Face", 2, false, 63), "Smile Full Face 2");
        // Unreal has `_` for a space and for these; a letter of another script stays
        assert_eq!(name_in_file("Smile Full Face", 2, true, 63), "Smile_Full_Face_2");
        assert_eq!(name_in_file("a\"b'c,d/e.f:g|h&i!j~k@l#m(n)o{p}q[r]s=t;u^v%w$x`y\tz-1_\u{7b11}", 1, true, 63),
                   "a_b_c_d_e_f_g_h_i_j_k_l_m_n_o_p_q_r_s_t_u_v_w_x_y_z-1_\u{7b11}");
        assert_eq!(name_in_file(r"a\b*c?d<e>f", 1, true, 63), "a_b_c_d_e_f");
        assert_eq!(name_in_file("a.b:c?", 1, false, 63), "a.b:c?");
        // 63 bytes: 21 characters of three; with a number one fewer, as " 2" takes two bytes
        let long = "\u{7b11}".repeat(30);
        assert_eq!(name_in_file(&long, 1, false, 63), "\u{7b11}".repeat(21));
        assert_eq!(name_in_file(&long, 2, false, 63), "\u{7b11}".repeat(20) + " 2");
        assert_eq!(name_in_file(&long, 100, true, 63), "\u{7b11}".repeat(19) + "_100");
        assert_eq!(name_in_file(&"x".repeat(63), 1, false, 63), "x".repeat(63));
        assert_eq!(name_in_file(&"x".repeat(64), 12, false, 63), "x".repeat(60) + " 12");
    }

    #[test]
    fn only_pictures_of_ours_are_listed() {
        let of = |names: &[&str]| {
            let rows: Vec<String> = names.iter().map(|n| format!(r#"{{"material":"m","of":["m"],"color":{n}}}"#)).collect();
            listed_pictures(&format!(r#"{{"format":"ropeway-engine-materials","version":1,"materials":[{}]}}"#, rows.join(",")))
        };
        let all = r#"{"format":"ropeway-engine-materials","materials":[{"material":"Skin","of":["Skin"],
            "color":"Textures/Eve_Skin_BaseMap.png","mask":"Textures/Eve_Skin_MaskMap.png","normal":"Textures/Eve_Skin_Normal.png"},
            {"color":"Textures/Eve_Skin_BaseColor.png","mask":"Textures/Eve_Skin_ORM.png"}]}"#;
        assert_eq!(listed_pictures(all).unwrap().unwrap(), [
            "Eve_Skin_BaseMap.png", "Eve_Skin_MaskMap.png", "Eve_Skin_Normal.png", "Eve_Skin_BaseColor.png", "Eve_Skin_ORM.png"]);
        // what a file may say to reach another one, or one that is not ours
        assert_eq!(of(&[
            r#""Textures/../Eve_Normal.png""#, r#""Textures\\Eve_Normal.png""#, r#""Textures/sub/Eve_Normal.png""#, r#""Textures/.._Normal.png""#,
            r#""../Eve_Normal.png""#, r#""C:/Textures/Eve_Normal.png""#, r#""Textures/C:Eve_Normal.png""#, r#""Textures/Eve_Normal.png:x""#,
            r#""/Textures/Eve_Normal.png""#, r#""Eve_Normal.png""#, r#""Textures/Eve.png""#, r#""Textures/Eve_Normal.png.meta""#,
            r#""Textures/_Normal.png""#, r#""Textures/Eve_Normal.jpg""#, r#""Textures/E\u0000ve_Normal.png""#, "7", "null", r#"["Textures/Eve_Normal.png"]"#,
        ]).unwrap(), Some(vec![]));
        // none of ours, and one that is broken
        assert_eq!(listed_pictures(r#"{"format":"other","materials":[{"color":"Textures/Eve_Normal.png"}]}"#).unwrap(), None);
        assert_eq!(listed_pictures("[1]").unwrap(), None);
        assert_eq!(listed_pictures(r#"{"format":"ropeway-engine-materials","materials":7}"#).unwrap(), Some(vec![]));
        assert!(listed_pictures(r#"{"format":"ropeway-engine-materials","#).is_err());
    }
}
