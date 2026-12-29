// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Whether a Blender material is still what an import built (plan item 100; blender/ropeway/looks.py reads the material
//! and says what a state holds).

use crate::record::field;
use crate::value::{Dict, Value};
use crate::{Error, Result};

/// Values this close, for their size, are the same
const CLOSE: f64 = 1e-5;

/// The file name of a path of this or another system
fn file_name(path: &str) -> &str {
    path.rsplit(['/', '\\']).next().unwrap_or(path)
}

/// Whether the picture `b` is the one `a` was: the same file, or one of its name and size elsewhere; a painted one never
fn same_picture(a: &Value, b: &Value) -> Result<bool> {
    let equal = |key: &str| -> Result<bool> { Ok(field(a, key)?.py_eq(field(b, key)?)) };
    if field(b, "painted")?.truthy() || !equal("space")? || !equal("alpha")? {
        return Ok(false);
    }
    if field(b, "packed")?.truthy() && !equal("size")? {
        return Ok(false); // painted, then packed
    }
    let name = |v: &Value| -> Result<String> { Ok(file_name(field(v, "file")?.as_str().unwrap_or_default()).to_string()) };
    Ok(equal("file")? || equal("size")? && name(a)? == name(b)?)
}

/// Whether two values of states are the same; keys only one of them has do not count (another Blender's).
fn alike(a: &Value, b: &Value) -> Result<bool> {
    if let (Some(x), Some(y)) = (a.as_dict(), b.as_dict()) {
        if x.contains("file") && y.contains("file") {
            return same_picture(a, b);
        }
        for (k, v) in x.iter() {
            if let Some(w) = y.get(k)
                && !alike(v, w)?
            {
                return Ok(false);
            }
        }
        return Ok(true);
    }
    if a.is_list() && b.is_list() {
        let (x, y) = (a.items(), b.items());
        if x.len() != y.len() {
            return Ok(false);
        }
        for (v, w) in x.iter().zip(y.iter()) {
            if !alike(v, w)? {
                return Ok(false);
            }
        }
        return Ok(true);
    }
    if let (Some(x), Some(y)) = (a.num_or_bool(), b.num_or_bool()) {
        let (x, y) = (x.f(), y.f());
        return Ok((x - y).abs() <= CLOSE * 1f64.max(x.abs()).max(y.abs()));
    }
    Ok(a.py_eq(b))
}

/// A node of a state
struct Node<'a> {
    kind: &'a str,
    settings: &'a Value,
    inputs: &'a Dict,
}

/// (index of the node, identifier of its output) of an input that is linked
fn link(v: &Value) -> Result<Option<(usize, &Value)>> {
    let Some(from) = v.as_dict().and_then(|d| d.get("from")) else { return Ok(None) };
    match from.as_list().map(Vec::as_slice) {
        Some([i, socket]) if i.as_int().is_some_and(|i| i >= 0) => Ok(Some((i.as_int().unwrap_or(0) as usize, socket))),
        _ => Err(Error::Value("a link of a state is not [index, socket]".into())),
    }
}

fn nodes(state: &Value) -> Result<Vec<Node<'_>>> {
    let Some(list) = field(state, "nodes")?.as_list() else { return Err(Error::Type("nodes is not a list".into())) };
    let read = |n| -> Result<Node<'_>> {
        let inputs = field(n, "in")?.as_dict().ok_or_else(|| Error::Type("in is not a dict".into()))?;
        Ok(Node { kind: field(n, "type")?.as_str().unwrap_or_default(), settings: field(n, "set")?, inputs })
    };
    let out = list.iter().map(read).collect::<Result<Vec<_>>>()?;
    for n in &out {
        for (_, v) in n.inputs.iter() {
            if link(v)?.is_some_and(|(i, _)| i >= out.len()) {
                return Err(Error::Index("a link of a state goes to no node".into()));
            }
        }
    }
    Ok(out)
}

/// What no other node reads, the output and anything left loose, by type.
fn ends(nodes: &[Node]) -> Result<Vec<usize>> {
    let mut read = vec![false; nodes.len()];
    for n in nodes {
        for (_, v) in n.inputs.iter() {
            if let Some((i, _)) = link(v)? {
                read[i] = true;
            }
        }
    }
    let mut out: Vec<usize> = (0..nodes.len()).filter(|&i| !read[i]).collect();
    out.sort_by_key(|&i| (nodes[i].kind, i));
    Ok(out)
}

/// Whether the state `now` is what was built, `was`. Nodes are told by their place in the tree, not by name: a node's
/// name depends on the language Blender runs in. `fresh(type, input)`: the value of an input of a new node, for one that
/// only `now` has (an older Blender did not).
pub fn same(was: &Value, now: &Value, fresh: &mut dyn FnMut(&str, &str) -> Result<Value>) -> Result<bool> {
    let (a, b) = (nodes(was)?, nodes(now)?);
    let kinds = |nodes: &[Node]| {
        let mut out: Vec<String> = nodes.iter().map(|n| n.kind.to_string()).collect();
        out.sort();
        out
    };
    if !alike(field(was, "set")?, field(now, "set")?)? || kinds(&a) != kinds(&b) {
        return Ok(false);
    }
    let (mut pair, mut back) = (vec![None; a.len()], vec![None; b.len()]);
    let mut todo: Vec<(usize, usize)> = ends(&a)?.into_iter().zip(ends(&b)?).collect();
    while let Some((i, j)) = todo.pop() {
        if pair[i].is_some() || back[j].is_some() {
            if pair[i] != Some(j) || back[j] != Some(i) {
                return Ok(false);
            }
            continue;
        }
        (pair[i], back[j]) = (Some(j), Some(i));
        let (x, y) = (&a[i], &b[j]);
        if x.kind != y.kind || !alike(x.settings, y.settings)? {
            return Ok(false);
        }
        for (key, v) in x.inputs.iter() {
            let w = y.inputs.get(key);
            match (link(v)?, w.map(link).transpose()?.flatten()) {
                (Some((from, socket)), Some((to, other))) => {
                    if !socket.py_eq(other) {
                        return Ok(false);
                    }
                    todo.push((from, to));
                }
                (None, None) => {
                    if let Some(w) = w
                        && !alike(v, w)?
                    {
                        return Ok(false);
                    }
                }
                _ => return Ok(false),
            }
        }
        for (key, w) in y.inputs.iter().filter(|(key, _)| !x.inputs.contains(key)) {
            if link(w)?.is_some() || !alike(&fresh(y.kind, key)?, w)? {
                return Ok(false);
            }
        }
    }
    Ok(pair.iter().all(Option::is_some))
}
