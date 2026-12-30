// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.dson` (plan item 29.3): DSON assets Daz Studio loads, `.dsf` morph assets and `.duf` presets and props.
//! Records and values are read as [`Value`]s and the assets come back as plain Python data.

use crate::value::{to_py, to_value};
use crate::{buffer, float, items, nums, num, ok, unpack, DsonError, Given, MorphMismatch};
use dbb_format::dson as D;
use dbb_format::num::Num;
use dbb_format::value::Value;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PySlice, PyTuple};
use std::path::PathBuf;

fn path_text(p: &PathBuf) -> String {
    p.to_string_lossy().into_owned()
}

fn values_of(o: &Bound<'_, PyAny>) -> PyResult<Vec<Value>> {
    items(o)?.iter().map(to_value).collect()
}

fn opt_value(o: Option<&Bound<'_, PyAny>>) -> PyResult<Option<Value>> {
    o.filter(|o| !o.is_none()).map(to_value).transpose()
}

fn int_lists(o: &Bound<'_, PyAny>) -> PyResult<Vec<Vec<i64>>> {
    items(o)?.iter().map(|f| items(f)?.iter().map(|v| v.extract::<i64>()).collect()).collect()
}

fn int_rows<'py>(py: Python<'py>, xs: &[Vec<i64>]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, xs.iter().map(|r| PyList::new(py, r)).collect::<PyResult<Vec<_>>>()?)
}

/// `(p[0], p[1], p[2])` of each point
fn points(o: &Bound<'_, PyAny>) -> PyResult<Vec<[Num; 3]>> {
    items(o)?.iter().map(|p| Ok([num(&p.get_item(0)?)?, num(&p.get_item(1)?)?, num(&p.get_item(2)?)?])).collect()
}

/// URL-encode a DSON path or fragment the way Daz Studio writes them (`Daz 3D` -> `Daz%203D`).
#[pyfunction]
fn quote(path: &str) -> String {
    D::quote(path)
}

#[pyfunction]
fn unquote(url: &str) -> String {
    D::unquote(url)
}

/// Where a morph for the figure goes: (file path, asset id).
///
/// `<content dir>/data/<figure folder>/Morphs/<author>/<name>.dsf`; Daz Studio loads morphs from the figure's
/// Morphs folder when it loads the figure. `file_name` (without `.dsf`) replaces the morph name in the file name, for
/// two figures that share a folder and get a morph of the same name (a geograft and its target).
#[pyfunction]
#[pyo3(signature = (content_dir, geometry_url, name, author=Given(None), file_name=None),
       text_signature = "(content_dir, geometry_url, name, author='DazBlenderBridge', file_name=None)")]
fn morph_asset_location(
    py: Python<'_>,
    content_dir: PathBuf,
    geometry_url: &str,
    name: &Bound<'_, PyAny>,
    author: Given<'_>,
    file_name: Option<&Bound<'_, PyAny>>,
) -> PyResult<(String, String)> {
    let author = author_or_default(author)?;
    let file_name = opt_value(file_name)?;
    ok(py, D::morph_asset_location(&path_text(&content_dir), geometry_url, &to_value(name)?, &author, file_name.as_ref()))
}

/// Asset id of a file inside a content directory: '/People/My Poses/p.duf' (URL-encoded).
#[pyfunction]
fn content_asset_id(py: Python<'_>, content_dir: PathBuf, file_path: PathBuf) -> PyResult<String> {
    ok(py, D::content_asset_id(&path_text(&content_dir), &path_text(&file_path)))
}

/// SHA-1 (hex) of the vertex count and every face's vertex indices in order.
///
/// Two meshes with the same fingerprint have the same vertices in the same order as far as a morph can tell:
/// importers store it, exporters compare before writing a morph.
#[pyfunction]
fn topology_fingerprint(py: Python<'_>, vertex_count: i64, faces: &Bound<'_, PyAny>) -> PyResult<String> {
    let (sizes, corners) = crate::arrays::polys(faces)?;
    let mut out = Vec::with_capacity(sizes.len());
    let mut at = 0usize;
    for &n in &sizes {
        let n = n as usize;
        out.push(corners[at..at + n].iter().map(|&v| i64::from(v)).collect());
        at += n;
    }
    ok(py, D::topology_fingerprint(vertex_count, &out))
}

/// Sparse morph deltas [[index, dx, dy, dz], ...] from two vertex lists in Daz space (cm).
#[pyfunction]
#[pyo3(signature = (base, edited, threshold=Given(None)), text_signature = "(base, edited, threshold=1e-05)")]
fn compute_deltas<'py>(
    py: Python<'py>,
    base: &Bound<'py, PyAny>,
    edited: &Bound<'py, PyAny>,
    threshold: Given<'py>,
) -> PyResult<Bound<'py, PyList>> {
    let threshold = match threshold.0 {
        Some(t) => num(&t)?,
        None => Num::Float(D::DELTA_THRESHOLD),
    };
    let (base, edited) = (points(base)?, points(edited)?);
    let deltas = ok(py, D::compute_deltas(&base, &edited, threshold))?;
    let rows = deltas
        .iter()
        .map(|(i, d)| {
            let mut row = vec![i.into_pyobject(py)?.into_any()];
            row.extend(d.iter().map(|&x| crate::py_num(py, x)));
            PyList::new(py, row)
        })
        .collect::<PyResult<Vec<_>>>()?;
    PyList::new(py, rows)
}

fn author_or_default(author: Given<'_>) -> PyResult<Value> {
    match author.0 {
        Some(a) => to_value(&a),
        None => Ok(Value::Str(D::DEFAULT_AUTHOR.into())),
    }
}

fn modified_of(modified: Option<&Bound<'_, PyAny>>) -> PyResult<Value> {
    Ok(opt_value(modified)?.unwrap_or(Value::Null))
}

/// A DSON morph asset (dict) for `geometry_url` (the figure's Source.geometry_url).
#[pyfunction]
#[pyo3(
    signature = (asset_id, geometry_url, name, label, group, vertex_count, deltas, min_value=Given(None), max_value=Given(None), author=Given(None), modified=None),
    text_signature = "(asset_id, geometry_url, name, label, group, vertex_count, deltas, min_value=0.0, max_value=1.0, author='DazBlenderBridge', modified=None)"
)]
#[allow(clippy::too_many_arguments)]
fn morph_dsf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    geometry_url: &Bound<'py, PyAny>,
    name: &Bound<'py, PyAny>,
    label: &Bound<'py, PyAny>,
    group: &Bound<'py, PyAny>,
    vertex_count: &Bound<'py, PyAny>,
    deltas: &Bound<'py, PyAny>,
    min_value: Given<'py>,
    max_value: Given<'py>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let min_value = match min_value.0 {
        Some(v) => to_value(&v)?,
        None => Value::Float(0.0),
    };
    let max_value = match max_value.0 {
        Some(v) => to_value(&v)?,
        None => Value::Float(1.0),
    };
    let (asset_id, geometry_url, name, label) = (to_value(asset_id)?, to_value(geometry_url)?, to_value(name)?, to_value(label)?);
    let (group, vertex_count) = (to_value(group)?, to_value(vertex_count)?);
    let (author, modified) = (author_or_default(author)?, modified_of(modified)?);
    let m = D::Morph {
        asset_id: &asset_id,
        geometry_url: &geometry_url,
        name: &name,
        label: &label,
        group: &group,
        vertex_count: &vertex_count,
        min_value: &min_value,
        max_value: &max_value,
        author: &author,
        modified: &modified,
    };
    to_py(py, &ok(py, D::morph_dsf(&m, &values_of(deltas)?))?, None)
}

/// A DSON pose preset (dict).
///
/// `bones`: list of BonePose-like dicts (`bone` plus any of `rotation`, `translation`, `scale`, `general_scale`),
/// applied to the selected figure's bones. `figure`: the same channels for the figure node. `morphs`: modifier name
/// to value (any Daz modifier name: Genesis 9's own expression presets set "Manic EF 01" as `#Manic%20EF%2001`).
#[pyfunction]
#[pyo3(signature = (asset_id, bones, figure=None, morphs=None, author=Given(None), modified=None),
       text_signature = "(asset_id, bones, figure=None, morphs=None, author='DazBlenderBridge', modified=None)")]
fn pose_duf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    bones: &Bound<'py, PyAny>,
    figure: Option<&Bound<'py, PyAny>>,
    morphs: Option<&Bound<'py, PyAny>>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let (figure, morphs) = (opt_value(figure)?, opt_value(morphs)?);
    let out = D::pose_duf(
        &to_value(asset_id)?,
        &values_of(bones)?,
        figure.as_ref(),
        morphs.as_ref(),
        &author_or_default(author)?,
        &modified_of(modified)?,
    );
    to_py(py, &ok(py, out)?, None)
}

/// A DSON shape preset (dict; plan item 21.2c): `morphs`, modifier name to value, as Daz's own shape presets set them
/// (`asset_info.type` `preset_shape`, one `name://@selection#<modifier>:?value/value` entry each, 0 included).
#[pyfunction]
#[pyo3(signature = (asset_id, morphs, author=Given(None), modified=None),
       text_signature = "(asset_id, morphs, author='DazBlenderBridge', modified=None)")]
fn shape_duf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    morphs: &Bound<'py, PyAny>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let out = D::shape_duf(&to_value(asset_id)?, &to_value(morphs)?, &author_or_default(author)?, &modified_of(modified)?);
    to_py(py, &ok(py, out)?, None)
}

/// An animated DSON pose preset (dict; spec/FORMAT.md "Animation", plan item 10.2).
///
/// `frames`: per frame from `start_frame` on, a dict with the `pose_duf` arguments `bones`, `figure` (optional) and
/// `morphs`, every frame the same properties. Each property gets one key `[frame / fps, value]` per frame, or a
/// single key at `start_frame / fps` when its values stay within CONSTANT_TOLERANCE of the first.
#[pyfunction]
#[pyo3(signature = (asset_id, frames, fps, start_frame, author=Given(None), modified=None),
       text_signature = "(asset_id, frames, fps, start_frame, author='DazBlenderBridge', modified=None)")]
fn animated_pose_duf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    frames: &Bound<'py, PyAny>,
    fps: &Bound<'py, PyAny>,
    start_frame: &Bound<'py, PyAny>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let frames = if frames.is_truthy()? { values_of(frames)? } else { vec![] };
    let out = D::animated_pose_duf(
        &to_value(asset_id)?,
        &frames,
        &to_value(fps)?,
        num(start_frame)?,
        &author_or_default(author)?,
        &modified_of(modified)?,
    );
    to_py(py, &ok(py, out)?, None)
}

/// `AssetEntry.shown` of a pose preset (spec/FORMAT.md "DSON assets written by Blender to Daz"): preset URL -> what
/// Daz shows at each frame, for the channels whose own value (`own`) differs from it (`shown`) at some frame by more
/// than CONSTANT_TOLERANCE; a single value when it is the same at every frame. `shown` and `own`: frames as
/// `animated_pose_duf` takes them (`bones`, `figure`); a single pose is one frame.
#[pyfunction]
fn shown_values<'py>(py: Python<'py>, shown: &Bound<'py, PyAny>, own: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyDict>> {
    let out = ok(py, D::shown_values(&values_of(shown)?, &values_of(own)?))?;
    let d = PyDict::new(py);
    for (url, vals) in &out {
        d.set_item(url, PyList::new(py, vals.iter().map(|v| to_py(py, v, None)).collect::<PyResult<Vec<_>>>()?)?)?;
    }
    Ok(d)
}

/// DSON URL of a file outside the content directories, as Daz writes it: '/C%3A/Users/.../x.duf'. A Windows path
/// with a drive is absolute wherever this runs (on Linux `os.path.abspath` would put the working folder in front).
#[pyfunction]
fn file_url(py: Python<'_>, path: PathBuf) -> PyResult<String> {
    ok(py, D::file_url(&path_text(&path)))
}

/// Iray Uber channel values {id: {"value", "image"}} of a PBR metallic/roughness material: the inverse of
/// material's reading (Principled Specular IOR Level = Glossy Layered Weight x Glossy Reflectivity).
#[pyfunction]
#[pyo3(
    signature = (base_color=Given(None), base_image=None, metallic=Given(None), metallic_image=None, roughness=Given(None), roughness_image=None, specular=Given(None), normal_image=None, normal_strength=Given(None), alpha=Given(None), alpha_image=None),
    text_signature = "(base_color=(0.8, 0.8, 0.8), base_image=None, metallic=0.0, metallic_image=None, roughness=0.5, roughness_image=None, specular=0.5, normal_image=None, normal_strength=1.0, alpha=1.0, alpha_image=None)"
)]
#[allow(clippy::too_many_arguments)]
fn uber_channels<'py>(
    py: Python<'py>,
    base_color: Given<'py>,
    base_image: Option<&Bound<'py, PyAny>>,
    metallic: Given<'py>,
    metallic_image: Option<&Bound<'py, PyAny>>,
    roughness: Given<'py>,
    roughness_image: Option<&Bound<'py, PyAny>>,
    specular: Given<'py>,
    normal_image: Option<&Bound<'py, PyAny>>,
    normal_strength: Given<'py>,
    alpha: Given<'py>,
    alpha_image: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let d = D::Uber::default();
    let f = |o: Given<'py>, default: f64| -> PyResult<f64> {
        match o.0 {
            Some(o) => float(&o),
            None => Ok(default),
        }
    };
    let image = |o: Option<&Bound<'py, PyAny>>| -> PyResult<Value> { Ok(opt_value(o)?.unwrap_or(Value::Null)) };
    let base_color = match base_color.0 {
        // `[float(c) for c in base_color[:3]]`
        Some(c) => items(&c.get_item(PySlice::new(py, 0, 3, 1))?)?.iter().map(float).collect::<PyResult<Vec<_>>>()?,
        None => d.base_color.clone(),
    };
    let u = D::Uber {
        base_color,
        base_image: image(base_image)?,
        metallic: f(metallic, d.metallic)?,
        metallic_image: image(metallic_image)?,
        roughness: f(roughness, d.roughness)?,
        roughness_image: image(roughness_image)?,
        specular: f(specular, d.specular)?,
        normal_image: image(normal_image)?,
        normal_strength: f(normal_strength, d.normal_strength)?,
        alpha: f(alpha, d.alpha)?,
        alpha_image: image(alpha_image)?,
    };
    to_py(py, &D::uber_channels(&u), None)
}

/// Daz polygons have 3 or 4 corners: larger faces become as many triangles as `prop_duf` makes of them (here a fan from
/// their first corner). Returns (polygons, source face of each polygon).
#[pyfunction]
fn split_faces<'py>(py: Python<'py>, faces: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (polys, source) = ok(py, D::split_faces(&int_lists(faces)?, &D::Cuts::new()))?;
    PyTuple::new(py, [int_rows(py, &polys)?, PyList::new(py, source)?])
}

/// The mesh of `prop_duf` and `props_duf`, made by `shown_mesh`
#[pyclass(module = "dbb_format.dson", frozen)]
struct PropMesh(D::PropMesh);

/// The mesh of a prop from what `foreach_get` gives of a mesh as Blender shows it: `points` (float32 x, y, z of each
/// vertex, Blender's axes and units; the rows of `to_space` take them to the prop's space, `prop_duf` writes Daz's),
/// `starts` (int32, the first corner of each face), `corners` (int32, the vertex of each corner), `triangles` (int32, how
/// Blender draws the faces: three corners for each triangle), `slots` (int32, the
/// material slot of each face), `materials` (slot -> index into `materials` of `prop_duf`), `group` (the name of its face
/// group) and `uv` (the UV map's name and float32 u, v of each corner, or None).
#[pyfunction]
#[pyo3(signature = (points, to_space, starts, corners, triangles, slots, materials, group, uv=None))]
#[allow(clippy::too_many_arguments)]
fn shown_mesh<'py>(
    py: Python<'py>,
    points: &Bound<'py, PyAny>,
    to_space: &Bound<'py, PyAny>,
    starts: &Bound<'py, PyAny>,
    corners: &Bound<'py, PyAny>,
    triangles: &Bound<'py, PyAny>,
    slots: &Bound<'py, PyAny>,
    materials: Vec<i64>,
    group: &str,
    uv: Option<(String, Bound<'py, PyAny>)>,
) -> PyResult<PropMesh> {
    let rows = items(to_space)?.iter().take(3).map(|r| Ok(nums::<4>(r)?.map(|x| x.f() as f32))).collect::<PyResult<Vec<_>>>()?;
    let uv = uv.map(|(name, uv)| Ok::<_, PyErr>((name, buffer::<f32>(&uv)?))).transpose()?;
    let made = D::shown_mesh(&D::ShownMesh {
        points: &buffer::<f32>(points)?,
        to_space: rows.try_into().map_err(|_| pyo3::exceptions::PyValueError::new_err("to_space: expected 3 rows"))?,
        starts: &buffer::<i32>(starts)?,
        corners: &buffer::<i32>(corners)?,
        triangles: &buffer::<i32>(triangles)?,
        uv: uv.as_ref().map(|(name, uv)| (name.as_str(), uv.as_slice())),
        slots: &buffer::<i32>(slots)?,
        materials: &materials,
        group,
    });
    Ok(PropMesh(ok(py, made)?))
}

/// [(name, channels)]
fn prop_materials(materials: &Bound<'_, PyAny>) -> PyResult<Vec<(Value, Value)>> {
    items(materials)?
        .iter()
        .map(|pair| {
            let [m, ch] = unpack::<2>(pair)?;
            Ok((to_value(&m)?, to_value(&ch)?))
        })
        .collect()
}

/// A DSON scene file (dict) holding one static prop with its geometry, UVs and Iray Uber materials embedded, as Daz
/// Studio itself saves scenes (spec/FORMAT.md "DSON assets written by Blender to Daz").
///
/// `mesh`: from `shown_mesh`. `materials`: [(name, channels)] with channels from `uber_channels()`. Returns (dict, source
/// face of each Daz polygon).
#[pyfunction]
#[pyo3(signature = (asset_id, name, label, mesh, materials, author=Given(None), modified=None),
       text_signature = "(asset_id, name, label, mesh, materials, author='DazBlenderBridge', modified=None)")]
#[allow(clippy::too_many_arguments)]
fn prop_duf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    name: &Bound<'py, PyAny>,
    label: &Bound<'py, PyAny>,
    mesh: &Bound<'py, PropMesh>,
    materials: &Bound<'py, PyAny>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyTuple>> {
    let materials = prop_materials(materials)?;
    let (data, source) = ok(
        py,
        D::prop_duf(
            &to_value(asset_id)?,
            &to_value(name)?,
            &to_value(label)?,
            &mesh.get().0,
            &materials,
            &author_or_default(author)?,
            &modified_of(modified)?,
        ),
    )?;
    PyTuple::new(py, [to_py(py, &data, None)?, PyList::new(py, source)?.into_any()])
}

/// A DSON scene file (dict) like prop_duf's with several props, their materials and what is parented to what
/// (spec/FORMAT.md "Props").
///
/// `props`: dicts of `name`, `label`, `mesh` and `materials` (as prop_duf takes them, the mesh with the prop's origin at
/// 0), `parent` (the index of an earlier one, or None) and `matrix` (the rows of its place in its parent or in the world:
/// a rotation and a translation in cm).
#[pyfunction]
#[pyo3(signature = (asset_id, props, author=Given(None), modified=None),
       text_signature = "(asset_id, props, author='DazBlenderBridge', modified=None)")]
fn props_duf<'py>(
    py: Python<'py>,
    asset_id: &Bound<'py, PyAny>,
    props: &Bound<'py, PyAny>,
    author: Given<'py>,
    modified: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let props = items(props)?;
    let meshes = props.iter().map(|p| Ok(p.get_item("mesh")?.cast_into::<PropMesh>()?)).collect::<PyResult<Vec<_>>>()?;
    let props = props
        .iter()
        .zip(&meshes)
        .map(|(p, mesh)| {
            let matrix = items(&p.get_item("matrix")?)?.iter().map(|row| Ok(nums::<4>(row)?.map(|x| x.f()))).collect::<PyResult<Vec<_>>>()?;
            Ok(D::Prop {
                name: to_value(&p.get_item("name")?)?,
                label: to_value(&p.get_item("label")?)?,
                mesh: &mesh.get().0,
                materials: prop_materials(&p.get_item("materials")?)?,
                parent: p.get_item("parent")?.extract()?,
                matrix: matrix.try_into().map_err(|_| pyo3::exceptions::PyValueError::new_err("matrix: expected 3 rows"))?,
            })
        })
        .collect::<PyResult<Vec<_>>>()?;
    let data = ok(py, D::props_duf(&to_value(asset_id)?, &props, &author_or_default(author)?, &modified_of(modified)?))?;
    to_py(py, &data, None)
}

/// Write a DSON dict as UTF-8 JSON (gzip-compressed when `compress`, as Daz Studio does by default).
#[pyfunction]
#[pyo3(signature = (path, data, compress=None), text_signature = "(path, data, compress=False)")]
fn write_dson(py: Python<'_>, path: PathBuf, data: &Bound<'_, PyAny>, compress: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
    // `gzip.compress(raw) if compress else raw`: any true value
    let compress = match compress {
        Some(c) => c.is_truthy()?,
        None => false,
    };
    ok(py, D::write_dson(&path_text(&path), &to_value(data)?, compress))
}

/// Read a DSON file, compressed or not.
#[pyfunction]
fn read_dson<'py>(py: Python<'py>, path: PathBuf) -> PyResult<Bound<'py, PyAny>> {
    to_py(py, &ok(py, D::read_dson(&path_text(&path)))?, None)
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "dson")?;
    m.add(
        "__doc__",
        "Write DSON assets Daz Studio loads: `.dsf` morph assets and `.duf` pose presets.\n\nField shapes follow \
         spec/FORMAT.md \"DSON assets written by Blender to Daz\", taken from Genesis 9 morphs and pose presets that \
         Daz Studio ships and loads.",
    )?;
    m.add("DEFAULT_AUTHOR", D::DEFAULT_AUTHOR)?;
    m.add("DsonError", py.get_type::<DsonError>())?;
    m.add("MorphMismatch", py.get_type::<MorphMismatch>())?;
    m.add_function(wrap_pyfunction!(quote, &m)?)?;
    m.add_function(wrap_pyfunction!(unquote, &m)?)?;
    m.add_function(wrap_pyfunction!(morph_asset_location, &m)?)?;
    m.add_function(wrap_pyfunction!(content_asset_id, &m)?)?;
    m.add_function(wrap_pyfunction!(topology_fingerprint, &m)?)?;
    m.add_function(wrap_pyfunction!(compute_deltas, &m)?)?;
    m.add_function(wrap_pyfunction!(morph_dsf, &m)?)?;
    m.add_function(wrap_pyfunction!(pose_duf, &m)?)?;
    m.add_function(wrap_pyfunction!(shape_duf, &m)?)?;
    m.add_function(wrap_pyfunction!(animated_pose_duf, &m)?)?;
    m.add_function(wrap_pyfunction!(shown_values, &m)?)?;
    m.add_function(wrap_pyfunction!(file_url, &m)?)?;
    m.add_function(wrap_pyfunction!(uber_channels, &m)?)?;
    m.add_function(wrap_pyfunction!(split_faces, &m)?)?;
    m.add_function(wrap_pyfunction!(shown_mesh, &m)?)?;
    m.add_function(wrap_pyfunction!(prop_duf, &m)?)?;
    m.add_function(wrap_pyfunction!(props_duf, &m)?)?;
    m.add_function(wrap_pyfunction!(write_dson, &m)?)?;
    m.add_function(wrap_pyfunction!(read_dson, &m)?)?;
    Ok(m)
}
