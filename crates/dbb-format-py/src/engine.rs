// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.engine`: a figure as a game engine takes it (spec/ENGINE.md; the calculation of
//! blender/ropeway/engine.py). Matrices go in and out as flat rows, 16 numbers (array('d')) each.

use crate::sliders::records_of;
use crate::value::to_py;
use crate::{buffer, items, ok, typed_array};
use dbb_format::engine::{self as E, M4};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};
use std::collections::HashMap;

fn matrices(o: &Bound<'_, PyAny>) -> PyResult<Vec<M4>> {
    let flat = buffer::<f64>(o)?;
    if !flat.len().is_multiple_of(16) {
        return Err(PyValueError::new_err("a matrix has 16 numbers"));
    }
    Ok(flat.chunks_exact(16).map(|m| std::array::from_fn(|i| std::array::from_fn(|j| m[4 * i + j]))).collect())
}

fn matrices_py<'py>(py: Python<'py>, m: &[M4]) -> PyResult<Bound<'py, PyAny>> {
    typed_array(py, "d", m.as_flattened().as_flattened())
}

/// What drives the shape keys of the figures `chains` (each a list: its kept formulas and those of the figures it is
/// fitted to, nearest first) with the sliders fixed at `sliders` (id -> value): (for each chain [(key, control id or None,
/// what is taken off the control's value)], the Control records of the file, the bones they read).
#[pyfunction]
fn driven<'py>(py: Python<'py>, chains: &Bound<'py, PyAny>, sliders: HashMap<String, f64>) -> PyResult<Bound<'py, PyTuple>> {
    const FIELDS: [&str; 3] = ["skeleton", "controls", "morphs"];
    let chains = items(chains)?.iter().map(|c| records_of(c, &FIELDS)).collect::<PyResult<Vec<_>>>()?;
    let found = ok(py, E::driven(&chains, &sliders))?;
    let shapes: Vec<Vec<_>> =
        found.shapes.iter().map(|s| s.iter().map(|s| (&s.name, &s.control, s.less)).collect()).collect();
    let controls = found.controls.iter().map(|c| to_py(py, c, None)).collect::<PyResult<Vec<_>>>()?;
    (shapes, PyList::new(py, controls)?, found.bones).into_pyobject(py)
}

/// What a file for the engine calls the `n`th thing of the name `name`: with a number from the second on, cut to `room`
/// bytes of UTF-8 with it, and for Unreal without the characters it replaces.
#[pyfunction]
fn name_in_file(name: &str, n: usize, unreal: bool, room: usize) -> String {
    E::name_in_file(name, n, unreal, room)
}

/// The pictures the text of a .materials.json lists, as their names in the folder Textures (only such as the export
/// makes); None when it is no such file. ValueError when it is broken.
#[pyfunction]
fn listed_pictures(py: Python<'_>, text: &str) -> PyResult<Option<Vec<String>>> {
    ok(py, E::listed_pictures(text))
}

/// The faces (`sizes`, `corners`) not in `drop`, over the vertices they use, where `same` names another vertex for one (not
/// negative) that one: a dict of array('I') "verts", "faces", "sizes", "loops" (what each came from) and "corners" (the
/// new vertex of each corner).
#[pyfunction]
fn join<'py>(
    py: Python<'py>,
    sizes: &Bound<'py, PyAny>,
    corners: &Bound<'py, PyAny>,
    same: &Bound<'py, PyAny>,
    drop: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyDict>> {
    let (sizes, corners, same) = (buffer::<u32>(sizes)?, buffer::<u32>(corners)?, buffer::<i32>(same)?);
    let drop: Vec<bool> = buffer::<u8>(drop)?.into_iter().map(|x| x != 0).collect();
    let j = ok(py, py.detach(|| E::join(&sizes, &corners, &same, &drop)))?;
    let d = PyDict::new(py);
    for (name, xs) in
        [("verts", &j.verts), ("faces", &j.faces), ("sizes", &j.sizes), ("loops", &j.loops), ("corners", &j.corners)]
    {
        d.set_item(name, typed_array(py, "I", xs)?)?;
    }
    Ok(d)
}

/// How the materials of a mesh share baked pictures: a dict with "uv" (array('f'): the UVs of the file), "pictures" (of
/// each material), "repeats" (whether its picture has to repeat), and "faces" (array('I')) and "moves" (array('i'), u and v
/// of each): the faces to paint and by how many tiles. `uv`: of the corners of the faces, `sizes` corners each; `slots`:
/// the material of each face; `kinds`: what a material's pictures hold, only those of one kind share one.
#[pyfunction]
fn tiles<'py>(
    py: Python<'py>,
    uv: &Bound<'py, PyAny>,
    sizes: &Bound<'py, PyAny>,
    slots: &Bound<'py, PyAny>,
    kinds: Vec<u32>,
) -> PyResult<Bound<'py, PyDict>> {
    let (uv, sizes, slots) = (buffer::<f32>(uv)?, buffer::<u32>(sizes)?, buffer::<u32>(slots)?);
    let t = ok(py, py.detach(|| E::tiles(&uv, &sizes, &slots, &kinds)))?;
    let d = PyDict::new(py);
    d.set_item("uv", typed_array(py, "f", &t.uv)?)?;
    d.set_item("pictures", t.pictures)?;
    d.set_item("repeats", t.repeats)?;
    d.set_item("several", t.several)?;
    d.set_item("faces", typed_array(py, "I", &t.faces)?)?;
    d.set_item("moves", typed_array(py, "i", t.moves.as_flattened())?)?;
    Ok(d)
}

/// The weights of a mesh of `count` vertices, each vertex's adding up to 1 on at most `limit` bones (0: all): a dict with
/// "verts" and "bones" (array('I')), "weights" (array('f')), "most" (the most bones on a vertex before), "lost" (the
/// largest part of a vertex's weight the limit took) and "bare" (how many vertices have none).
#[pyfunction]
fn weights<'py>(
    py: Python<'py>,
    verts: &Bound<'py, PyAny>,
    bones: &Bound<'py, PyAny>,
    weights: &Bound<'py, PyAny>,
    count: usize,
    limit: usize,
) -> PyResult<Bound<'py, PyDict>> {
    let (verts, bones, weights) = (buffer::<u32>(verts)?, buffer::<u32>(bones)?, buffer::<f32>(weights)?);
    let rows = verts.into_iter().zip(bones).zip(weights).map(|((v, b), w)| (v, b, w));
    let w = ok(py, E::weights(rows, count, limit))?;
    let d = PyDict::new(py);
    d.set_item("verts", typed_array(py, "I", &w.verts)?)?;
    d.set_item("bones", typed_array(py, "I", &w.bones)?)?;
    d.set_item("weights", typed_array(py, "f", &w.weights)?)?;
    d.set_item("most", w.most)?;
    d.set_item("lost", w.lost)?;
    d.set_item("bare", w.bare)?;
    Ok(d)
}

/// The flat `deltas` (float32) of a shape as bones that move the skin by `moves` carry them, `held` being the dict of
/// `weights`: array('f').
#[pyfunction]
fn carried<'py>(
    py: Python<'py>,
    deltas: &Bound<'py, PyAny>,
    held: &Bound<'py, PyDict>,
    moves: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let w = E::Weights {
        verts: buffer(&held.as_any().get_item("verts")?)?,
        bones: buffer(&held.as_any().get_item("bones")?)?,
        weights: buffer(&held.as_any().get_item("weights")?)?,
        ..Default::default()
    };
    typed_array(py, "f", &ok(py, E::carried(&buffer::<f32>(deltas)?, &w, &matrices(moves)?))?)
}

/// (each bone's matrix in the file at rest, how it is turned there against Daz's: w, x, y, z) of the bones with `parents`
/// (array('i'), negative for none), `rest` (their matrices in the armature), `posed` (the same as the figure stands at
/// rest with its shape) and `centres` (x, y, z of their joint in their own space there). Both array('d').
#[pyfunction]
fn skeleton<'py>(
    py: Python<'py>,
    parents: &Bound<'py, PyAny>,
    rest: &Bound<'py, PyAny>,
    posed: &Bound<'py, PyAny>,
    centres: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyTuple>> {
    let centres: Vec<[f64; 3]> = buffer::<f64>(centres)?.chunks_exact(3).map(|c| [c[0], c[1], c[2]]).collect();
    let made = ok(py, E::rests(&matrices(posed)?, &centres))?;
    let starts = ok(py, E::starts(&buffer::<i32>(parents)?, &matrices(rest)?, &made))?;
    (matrices_py(py, &made)?, typed_array(py, "d", starts.as_flattened())?).into_pyobject(py)
}

/// What each bone is moved by from its rest in the file, in its own space, so that it carries the skin as the bones
/// `now` do: array('d'). `posed`, `made`: as `skeleton` takes and gives them.
#[pyfunction]
fn moves<'py>(
    py: Python<'py>,
    parents: &Bound<'py, PyAny>,
    posed: &Bound<'py, PyAny>,
    made: &Bound<'py, PyAny>,
    now: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let found = E::moves(&buffer::<i32>(parents)?, &matrices(posed)?, &matrices(made)?, &matrices(now)?);
    matrices_py(py, &ok(py, found)?)
}

/// Matrices in metres with their places `scale` times larger, and with `y_up` turned from Z up to Y up: array('d')
#[pyfunction]
fn turned<'py>(py: Python<'py>, m: &Bound<'py, PyAny>, scale: f64, y_up: bool) -> PyResult<Bound<'py, PyAny>> {
    matrices_py(py, &matrices(m)?.iter().map(|m| E::turned(m, scale, y_up)).collect::<Vec<_>>())
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "engine")?;
    m.add("__doc__", "A figure as a game engine takes it (spec/ENGINE.md).")?;
    m.add_function(wrap_pyfunction!(driven, &m)?)?;
    m.add_function(wrap_pyfunction!(name_in_file, &m)?)?;
    m.add_function(wrap_pyfunction!(listed_pictures, &m)?)?;
    m.add_function(wrap_pyfunction!(join, &m)?)?;
    m.add_function(wrap_pyfunction!(tiles, &m)?)?;
    m.add_function(wrap_pyfunction!(weights, &m)?)?;
    m.add_function(wrap_pyfunction!(carried, &m)?)?;
    m.add_function(wrap_pyfunction!(skeleton, &m)?)?;
    m.add_function(wrap_pyfunction!(moves, &m)?)?;
    m.add_function(wrap_pyfunction!(turned, &m)?)?;
    Ok(m)
}
