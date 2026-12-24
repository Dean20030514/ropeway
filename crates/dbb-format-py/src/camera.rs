// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `dbb_format.camera` (plan item 29.3): Daz Studio's cameras as Iray renders them, and the Blender cameras that
//! render as much. Camera records and settings are read as [`Value`]s, matrices by indexing (lists, tuples,
//! mathutils.Matrix).

use crate::value::{to_py, to_value};
use crate::{matrix_list, nums, num, ok, py_num, rows};
use dbb_format::camera as C;
use dbb_format::value::Value;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyList, PyTuple};

fn frame_of(frame: Option<&Bound<'_, PyAny>>) -> PyResult<Option<i64>> {
    frame.filter(|f| !f.is_none()).map(|f| f.extract::<i64>()).transpose()
}

/// How many mm the image moves on the frame (Frame Width tall) per mm of Lens Shift.
#[pyfunction]
fn shift_offset<'py>(py: Python<'py>, focal: &Bound<'py, PyAny>, frame_width: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, C::shift_offset(num(focal)?, num(frame_width)?)))
}

/// The view height (cm) of an orthographic camera.
#[pyfunction]
fn ortho_height<'py>(
    py: Python<'py>,
    focal: &Bound<'py, PyAny>,
    focal_distance: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    Ok(py_num(py, ok(py, C::ortho_height(num(focal)?, num(focal_distance)?))?))
}

/// (world matrix, focal length, focal distance, f-stop) of a Camera record at index `frame` of its animation (None:
/// the record's own values).
#[pyfunction]
#[pyo3(signature = (cam, frame=None))]
fn frame_values<'py>(py: Python<'py>, cam: &Bound<'py, PyAny>, frame: Option<&Bound<'py, PyAny>>) -> PyResult<Bound<'py, PyTuple>> {
    let (m, f, d, s) = ok(py, C::frame_values(&to_value(cam)?, frame_of(frame)?))?;
    PyTuple::new(py, [to_py(py, &m, None)?, to_py(py, &f, None)?, to_py(py, &d, None)?, to_py(py, &s, None)?])
}

/// Where Daz's camera (a Camera record) images the Daz-space point (cm): (x, y) in pixels from the image's left and
/// top edges (a pixel's centre at +0.5), for its `render_size` or `size`; None behind a perspective camera.
#[pyfunction]
#[pyo3(signature = (cam, point, frame=None, size=None))]
fn project<'py>(
    py: Python<'py>,
    cam: &Bound<'py, PyAny>,
    point: &Bound<'py, PyAny>,
    frame: Option<&Bound<'py, PyAny>>,
    size: Option<&Bound<'py, PyAny>>,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    let size = match size {
        Some(s) if s.is_truthy()? => Some(nums::<2>(s)?),
        _ => None,
    };
    let cam = to_value(cam)?;
    let p = [crate::num(&point.get_item(0)?)?, crate::num(&point.get_item(1)?)?, crate::num(&point.get_item(2)?)?];
    match ok(py, C::project(&cam, p, frame_of(frame)?, size))? {
        Some([x, y]) => Ok(Some(PyTuple::new(py, [py_num(py, x), py_num(py, y)])?)),
        None => Ok(None),
    }
}

/// The Daz-space matrix whose axes.matrix_to_blender is the Blender camera object's world matrix: a camera keeps its
/// own axes through the change of axes (Blender's cameras look down -Z with +Y up too), so that object's rotation is
/// C @ R rather than C @ R @ C^T, which is matrix_to_blender of R @ C.
#[pyfunction]
fn object_matrix<'py>(py: Python<'py>, matrix: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &C::object_matrix(&rows::<3, 4>(matrix)?))
}

/// The Blender camera object's world matrix for a Daz camera's world matrix.
#[pyfunction]
fn blender_matrix<'py>(py: Python<'py>, matrix: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyList>> {
    matrix_list(py, &C::blender_matrix(&rows::<3, 4>(matrix)?))
}

/// Blender camera data values (attribute path -> value) that render as Iray renders the Camera record (at index
/// `frame` of its animation): vertical sensor fit, the Frame Width as the sensor's height, the shift in image heights
/// (Blender's are opposite to Daz's), metres, and the depth of field's f-stop scaled.
#[pyfunction]
#[pyo3(signature = (cam, frame=None))]
fn blender_settings<'py>(py: Python<'py>, cam: &Bound<'py, PyAny>, frame: Option<&Bound<'py, PyAny>>) -> PyResult<Bound<'py, PyAny>> {
    let out = ok(py, C::blender_settings(&to_value(cam)?, frame_of(frame)?))?;
    to_py(py, &Value::Dict(out), None)
}

/// Inverse of `blender_matrix`: (the Daz camera's world matrix, skewed) for a Blender camera object's world matrix
/// (metres, Z up). Blender and Cycles render a scaled camera as an unscaled one, so the axes are normalised; axes that
/// are not orthogonal (a camera under a parent scaled unevenly), or a mirrored camera, are straightened keeping the
/// view direction (-Z) and then +Y, and `skewed` is True.
#[pyfunction]
fn daz_matrix<'py>(py: Python<'py>, matrix: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let (m, skewed) = C::daz_matrix(&rows::<3, 4>(matrix)?);
    PyTuple::new(py, [matrix_list(py, &m)?.into_any(), PyBool::new(py, skewed).to_owned().into_any()])
}

/// (sensor mm the image's height spans, image heights per unit of Blender's shift) of a Blender camera rendering
/// `size` (width, height) in square pixels. Blender's shift and sensor size are measured along the fitted dimension:
/// Horizontal the width, Vertical the height, Auto the longer one (the width when square) with the sensor width.
#[pyfunction]
fn fitted<'py>(py: Python<'py>, settings: &Bound<'py, PyAny>, size: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyTuple>> {
    let size = nums::<2>(size)?;
    let (a, b) = ok(py, C::fitted(&to_value(settings)?, size))?;
    PyTuple::new(py, [py_num(py, a), py_num(py, b)])
}

/// The Camera record's view fields for a Blender camera: `settings` its data values (attribute path -> value, the
/// keys `blender_settings` gives; `dof.focus_distance` the distance Blender focuses at, a focus object's already
/// worked out), `matrix` its world matrix, `size` the render's (width, height) in square pixels. Returns (fields,
/// problems): fields `world_matrix`, `perspective`, `focal_length`, `frame_width`, `lens_shift`, `depth_of_field`,
/// `focal_distance`, `f_stop`, `aperture_blades`, `aperture_rotation`, `render_size`; problems what Daz cannot show
/// as Blender does (the rest is as close as it gets).
///
/// Orthographic: Daz's view height is ORTHO_VIEW x Focal Distance / Focal Length, so with depth of field the focus
/// distance is kept and the focal length follows, without it the focal length is kept; Daz ignores Lens Shift there,
/// so Blender's shift moves the camera instead (exact: an orthographic view moves with its camera).
#[pyfunction]
fn daz_camera<'py>(
    py: Python<'py>,
    settings: &Bound<'py, PyAny>,
    matrix: &Bound<'py, PyAny>,
    size: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyTuple>> {
    let settings = to_value(settings)?;
    let matrix = rows::<3, 4>(matrix)?;
    let (fields, problems) = ok(py, C::daz_camera(&settings, &matrix, nums::<2>(size)?))?;
    PyTuple::new(py, [to_py(py, &Value::Dict(fields), None)?, PyList::new(py, problems)?.into_any()])
}

pub(crate) fn module(py: Python<'_>) -> PyResult<Bound<'_, PyModule>> {
    let m = PyModule::new(py, "camera")?;
    m.add("__doc__", "Daz Studio's cameras as Iray renders them, and the Blender cameras that render as much.")?;
    m.add("ORTHO_VIEW", C::ORTHO_VIEW)?;
    m.add("DOF_FSTOP_SCALE", C::DOF_FSTOP_SCALE)?;
    m.add("SHIFT_PER_FOCAL", C::SHIFT_PER_FOCAL)?;
    m.add("SHIFT_PER_FRAME", C::SHIFT_PER_FRAME)?;
    m.add("SHIFT_MIN", C::SHIFT_MIN)?;
    m.add("SKEW", C::SKEW)?;
    m.add_function(wrap_pyfunction!(shift_offset, &m)?)?;
    m.add_function(wrap_pyfunction!(ortho_height, &m)?)?;
    m.add_function(wrap_pyfunction!(frame_values, &m)?)?;
    m.add_function(wrap_pyfunction!(project, &m)?)?;
    m.add_function(wrap_pyfunction!(object_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(blender_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(blender_settings, &m)?)?;
    m.add_function(wrap_pyfunction!(daz_matrix, &m)?)?;
    m.add_function(wrap_pyfunction!(fitted, &m)?)?;
    m.add_function(wrap_pyfunction!(daz_camera, &m)?)?;
    Ok(m)
}
