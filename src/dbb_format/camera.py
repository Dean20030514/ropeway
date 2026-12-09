# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz Studio's cameras as Iray renders them, and the Blender camera that gives the same image (plan item 19.1;
format/SPEC.md "Cameras").

Measured with tests/daz/camera_compare.dsa (Iray renders of markers, DS 6.26; platform-facts.md "Cameras"): a Daz
camera looks down its local -Z axis with +Y up; Frame Width is the height of the image whatever its aspect; Lens
Shift moves the image (X right, Y up) by `shift_offset` mm of the frame per mm; an orthographic camera's view is
`ORTHO_VIEW` x Focal Distance / Focal Length cm tall, whatever the Frame Width and aspect, and Lens Shift does not
move it; Iray's depth of field blurs as Cycles' thin lens does at F/Stop / `DOF_FSTOP_SCALE` (both put the image
plane at the focal length).

The other way (plan item 19.3): `daz_camera` gives the Camera record of a Blender camera, from its data values (the
paths `blender_settings` gives, any sensor fit), its world matrix and the render size, using Blender's view plane
(`BKE_camera_params_compute_viewplane`: the sensor fit picks the dimension the sensor size and the shift are measured
along; Auto picks the longer one and uses the sensor width) and the model above backwards.
"""

import math

from . import axes

ORTHO_VIEW = 34.0  # cm of view height per (Focal Distance in cm / Focal Length in mm)
DOF_FSTOP_SCALE = 10.0  # Daz's F/Stop over the Cycles f-stop that blurs as much (measured 9.99 at f/16 and f/32)
SHIFT_PER_FOCAL = 1.0 / 20.0  # frame mm per Lens Shift mm: this much per focal length mm ...
SHIFT_PER_FRAME = 1.0 / 2160.0  # ... less this much per Frame Width mm (measured 1.7333, 2.4833, 4.2333 at 35, 50
# and 85 mm with a 36 mm frame, 2.4889 at 50 mm with a 24 mm frame; all within 0.001)
_C = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # axes: Daz to Blender


def shift_offset(focal, frame_width):
    """How many mm the image moves on the frame (Frame Width tall) per mm of Lens Shift."""
    return focal * SHIFT_PER_FOCAL - frame_width * SHIFT_PER_FRAME


def ortho_height(focal, focal_distance):
    """The view height (cm) of an orthographic camera."""
    return ORTHO_VIEW * focal_distance / focal


def _inverse(m):
    """Inverse of an affine 4x4 row-major matrix (rotation, scale and translation; last row 0 0 0 1)."""
    a = [[m[i][j] for j in range(3)] for i in range(3)]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    inv = [[(a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3]
             - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3]) / det for j in range(3)] for i in range(3)]
    t = [-sum(inv[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [inv[0] + [t[0]], inv[1] + [t[1]], inv[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def frame_values(cam, frame=None):
    """(world matrix, focal length, focal distance, f-stop) of a Camera record at index `frame` of its animation (None:
    the record's own values)."""
    anim = cam.get("animation") if frame is not None else None
    if not anim:
        return cam["world_matrix"], cam["focal_length"], cam["focal_distance"], cam["f_stop"]

    def at(values):
        return values[0] if len(values) == 1 else values[frame]

    return at(anim["world_matrices"]), at(anim["focal_length"]), at(anim["focal_distance"]), at(anim["f_stop"])


def project(cam, point, frame=None, size=None):
    """Where Daz's camera (a Camera record) images the Daz-space point (cm): (x, y) in pixels from the image's left and
    top edges (a pixel's centre at +0.5), for its `render_size` or `size`; None behind a perspective camera."""
    matrix, focal, distance, _ = frame_values(cam, frame)
    w, h = size or cam["render_size"]
    c = axes.transform_point(_inverse(matrix), point)
    if cam["perspective"]:
        if c[2] >= 0.0:
            return None
        per_mm = h / cam["frame_width"]
        x, y = focal * c[0] / -c[2], focal * c[1] / -c[2]
        k = shift_offset(focal, cam["frame_width"])
        return (w / 2.0 + (x + k * cam["lens_shift"][0]) * per_mm, h / 2.0 - (y + k * cam["lens_shift"][1]) * per_mm)
    per_cm = h / ortho_height(focal, distance)  # Lens Shift does not move an orthographic camera's image
    return w / 2.0 + c[0] * per_cm, h / 2.0 - c[1] * per_cm


def object_matrix(matrix):
    """The Daz-space matrix whose axes.matrix_to_blender is the Blender camera object's world matrix: a camera keeps its
    own axes through the change of axes (Blender's cameras look down -Z with +Y up too), so that object's rotation is
    C @ R rather than C @ R @ C^T, which is matrix_to_blender of R @ C."""
    r = [[sum(matrix[i][k] * _C[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return [r[0] + [matrix[0][3]], r[1] + [matrix[1][3]], r[2] + [matrix[2][3]], [0.0, 0.0, 0.0, 1.0]]


def blender_matrix(matrix):
    """The Blender camera object's world matrix for a Daz camera's world matrix."""
    return axes.matrix_to_blender(object_matrix(matrix))


def blender_settings(cam, frame=None):
    """Blender camera data values (attribute path -> value) that render as Iray renders the Camera record (at index
    `frame` of its animation): vertical sensor fit, the Frame Width as the sensor's height, the shift in image heights
    (Blender's are opposite to Daz's), metres, and the depth of field's f-stop scaled."""
    _, focal, distance, f_stop = frame_values(cam, frame)
    fw = cam["frame_width"]
    k = shift_offset(focal, fw) if cam["perspective"] else 0.0  # Iray's orthographic cameras ignore Lens Shift
    out = {
        "type": "PERSP" if cam["perspective"] else "ORTHO",
        "lens": focal,
        "sensor_fit": "VERTICAL",
        "sensor_height": fw,
        "sensor_width": fw,
        "shift_x": -k * cam["lens_shift"][0] / fw,
        "shift_y": -k * cam["lens_shift"][1] / fw,
        "ortho_scale": ortho_height(focal, distance) * axes.DAZ_TO_BLENDER_SCALE,
        "dof.use_dof": bool(cam["depth_of_field"]),
        "dof.focus_distance": distance * axes.DAZ_TO_BLENDER_SCALE,
        "dof.aperture_fstop": f_stop / DOF_FSTOP_SCALE,
        "dof.aperture_blades": cam["aperture_blades"] if cam["aperture_blades"] >= 3 else 0,
        "dof.aperture_rotation": math.radians(cam["aperture_rotation"]),
    }
    return out


SHIFT_MIN = 1e-6  # mm of image per mm of Lens Shift below which Daz's Lens Shift cannot carry a shift
SKEW = 1e-6  # how far from orthogonal a camera's axes may be before daz_matrix says it straightened them


def _unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return [c / n for c in v] if n > 0.0 else list(v)


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def daz_matrix(matrix):
    """Inverse of `blender_matrix`: (the Daz camera's world matrix, skewed) for a Blender camera object's world matrix
    (metres, Z up). Blender and Cycles render a scaled camera as an unscaled one, so the axes are normalised; axes that
    are not orthogonal (a camera under a parent scaled unevenly), or a mirrored camera, are straightened keeping the
    view direction (-Z) and then +Y, and `skewed` is True."""
    cols = [[matrix[i][j] for i in range(3)] for j in range(3)]
    x, y, z = (_unit(c) for c in cols)
    skewed = (abs(_dot(x, y)) > SKEW or abs(_dot(x, z)) > SKEW or abs(_dot(y, z)) > SKEW
              or _dot(_cross(x, y), z) < 0.0)
    y = _unit([y[i] - _dot(y, z) * z[i] for i in range(3)])
    x = _cross(y, z)
    rot = [[x[i], y[i], z[i], matrix[i][3]] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]
    d = axes.matrix_to_daz(rot)
    # object_matrix backwards: its rotation is R @ C, so R = that @ C^T (C is a rotation)
    r = [[sum(d[i][k] * _C[j][k] for k in range(3)) for j in range(3)] for i in range(3)]
    return [r[0] + [d[0][3]], r[1] + [d[1][3]], r[2] + [d[2][3]], [0.0, 0.0, 0.0, 1.0]], skewed


def fitted(settings, size):
    """(sensor mm the image's height spans, image heights per unit of Blender's shift) of a Blender camera rendering
    `size` (width, height) in square pixels. Blender's shift and sensor size are measured along the fitted dimension:
    Horizontal the width, Vertical the height, Auto the longer one (the width when square) with the sensor width."""
    w, h = size
    fit = settings["sensor_fit"]
    if fit == "AUTO":
        fit, sensor = ("HORIZONTAL" if w >= h else "VERTICAL"), settings["sensor_width"]
    else:
        sensor = settings["sensor_height"] if fit == "VERTICAL" else settings["sensor_width"]
    if fit == "VERTICAL":
        return sensor, 1.0
    return sensor * h / w, w / h


def daz_camera(settings, matrix, size):
    """The Camera record's view fields for a Blender camera: `settings` its data values (attribute path -> value, the
    keys `blender_settings` gives; `dof.focus_distance` the distance Blender focuses at, a focus object's already
    worked out), `matrix` its world matrix, `size` the render's (width, height) in square pixels. Returns (fields,
    problems): fields `world_matrix`, `perspective`, `focal_length`, `frame_width`, `lens_shift`, `depth_of_field`,
    `focal_distance`, `f_stop`, `aperture_blades`, `aperture_rotation`, `render_size`; problems what Daz cannot show
    as Blender does (the rest is as close as it gets).

    Orthographic: Daz's view height is ORTHO_VIEW x Focal Distance / Focal Length, so with depth of field the focus
    distance is kept and the focal length follows, without it the focal length is kept; Daz ignores Lens Shift there,
    so Blender's shift moves the camera instead (exact: an orthographic view moves with its camera)."""
    world, skewed = daz_matrix(matrix)
    problems = ["its axes are skewed or mirrored (a parent scaled unevenly?): Daz gets them straightened"] if skewed \
        else []
    frame, per_shift = fitted(settings, size)
    shift = [settings["shift_x"] * per_shift, settings["shift_y"] * per_shift]  # image heights
    dof = bool(settings["dof.use_dof"])
    focus = max(settings["dof.focus_distance"], 1e-5) * axes.BLENDER_TO_DAZ_SCALE  # Blender's own floor, 1e-5 m
    out = {"perspective": settings["type"] == "PERSP", "frame_width": frame, "depth_of_field": dof,
           "f_stop": max(settings["dof.aperture_fstop"], 1e-4) * DOF_FSTOP_SCALE,
           "aperture_blades": int(settings["dof.aperture_blades"]) if settings["dof.aperture_blades"] >= 3 else 0,
           "aperture_rotation": math.degrees(settings["dof.aperture_rotation"]), "render_size": [int(v) for v in size]}
    if settings["type"] == "PERSP":
        focal = settings["lens"]
        k = shift_offset(focal, frame)
        lens_shift = [0.0, 0.0]
        if any(shift):
            if k > SHIFT_MIN:
                lens_shift = [-s * frame / k for s in shift]
            else:
                problems.append(f"Daz's Lens Shift cannot shift a {focal:g} mm lens on a {frame:g} mm frame: no shift")
        out.update(focal_length=focal, focal_distance=focus, lens_shift=lens_shift)
    elif settings["type"] == "ORTHO":
        # ortho_scale spans the fitted dimension, as the shift does: the view's height in cm
        height = settings["ortho_scale"] / per_shift * axes.BLENDER_TO_DAZ_SCALE
        if dof:
            focal = ORTHO_VIEW * focus / height
            distance = focus
        else:
            focal = settings["lens"]
            distance = height * focal / ORTHO_VIEW
        out.update(focal_length=focal, focal_distance=distance, lens_shift=[0.0, 0.0])
        if any(shift):
            # the view moves by shift x the view height (shift is in image heights here)
            dx, dy = (s * height for s in shift)
            for i in range(3):
                world[i][3] += world[i][0] * dx + world[i][1] * dy
    else:
        raise ValueError(f"a {settings['type'].lower()} camera has no Daz counterpart")
    out["world_matrix"] = world
    return out, problems
