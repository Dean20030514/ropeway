# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Cameras of a daz_to_blender package (plan item 19.1, format/SPEC.md "Cameras"): Blender cameras that render what
Iray renders through the Daz cameras (dbb_format.camera holds the measured model), parented as in Daz, keyed when
they move or zoom, and optionally the scene's camera at the package's render size."""

import math

import bpy

from mathutils import Matrix

from . import capture
from .dbb_format import camera as C

CLIP_START = 0.01  # m. Iray does not clip; Blender has to, as little as works for a scene of figures
CLIP_END = 10000.0
SAME = 1e-7


def _set(data, path, value):
    owner = data
    *head, name = path.split(".")
    for h in head:
        owner = getattr(owner, h)
    setattr(owner, name, value)


def _get(data, path):
    owner = data
    for h in path.split("."):
        owner = getattr(owner, h)
    return owner


def build_cameras(context, manifest, collection, parent_of, report):
    """Camera objects for manifest["cameras"], in `collection`. `parent_of(record id)` gives the Blender object a
    package object is held by (its armature for a figure), or None. A camera keeps its world matrix (call after the
    figures are posed). Returns record id -> camera object; fills report.cameras."""
    out = {}
    recs = manifest.get("cameras") or []
    if not recs:
        return out
    context.view_layer.update()  # posed bones, for cameras parented to one
    for rec in recs:
        data = bpy.data.cameras.new(rec["label"])
        for path, value in C.blender_settings(rec).items():
            _set(data, path, value)
        data.clip_start, data.clip_end = CLIP_START, CLIP_END
        obj = bpy.data.objects.new(rec["label"], data)
        obj["dbb_camera"] = rec["name"]
        collection.objects.link(obj)
        target = parent_of(rec["parent"]) if rec.get("parent") else None
        bone = rec.get("parent_bone")
        if target is not None:
            obj.parent = target
            if bone and target.type == "ARMATURE" and bone in target.data.bones:
                obj.parent_type = "BONE"
                obj.parent_bone = bone
            elif bone:
                report.warn(f"{rec['label']}: parented to {target.name}, which has no bone {bone}")
        obj.matrix_world = Matrix(C.blender_matrix(rec["world_matrix"]))
        out[rec["id"]] = obj
        report.cameras[rec["id"]] = {"object": obj.name, "active": bool(rec["active"]),
                                     "render_size": list(rec["render_size"]),
                                     "parent": obj.parent.name if obj.parent else None,
                                     "parent_bone": obj.parent_bone if obj.parent_type == "BONE" else None}
    return out


def set_scene_camera(context, manifest, made, report):
    """Make the package's active camera (the one Daz's viewport looked through, else the first) the scene's camera and
    its render size the scene's (report.scene records what changed). Returns the camera object or None."""
    recs = [r for r in manifest.get("cameras") or [] if r["id"] in made]
    if not recs:
        return None
    rec = next((r for r in recs if r["active"]), recs[0])
    scene = context.scene
    render = scene.render
    wanted = ((scene, "camera", made[rec["id"]]), (render, "resolution_x", rec["render_size"][0]),
              (render, "resolution_y", rec["render_size"][1]), (render, "pixel_aspect_x", 1.0),
              (render, "pixel_aspect_y", 1.0))
    for owner, name, value in wanted:
        before = getattr(owner, name)
        if before != value:
            setattr(owner, name, value)
            after = getattr(owner, name)
            report.scene[name] = [before.name if hasattr(before, "name") else before,
                                  after.name if hasattr(after, "name") else after]
    return made[rec["id"]]


def key_cameras(context, manifest, made, frames, report):
    """Keys the cameras that move or zoom: the object at its world matrices (relative to its parent, evaluated at each
    frame for a camera on a bone), the camera data's values that change (focal length, the shift that follows it, the
    orthographic scale, the depth of field). `made` record id -> camera object; call after the figures are keyed.
    Returns keys written."""
    written = 0
    scene = context.scene
    animated = [(r, made[r["id"]]) for r in manifest.get("cameras") or [] if r.get("animation") and r["id"] in made]
    if not animated:
        return 0
    count = len(frames)
    for rec, obj in animated:
        anim = rec["animation"]
        data = obj.data
        per_frame = [C.blender_settings(rec, f) for f in range(count)]
        unused = {"ortho_scale"} if rec["perspective"] else {"lens", "shift_x", "shift_y", "dof.aperture_fstop"}
        if not rec["depth_of_field"]:
            unused |= {"dof.focus_distance", "dof.aperture_fstop"}
        for path, value in per_frame[0].items():
            if isinstance(value, (bool, str)) or path in unused:
                continue
            values = [s[path] for s in per_frame]
            if all(abs(v - values[0]) <= SAME for v in values) and abs(values[0] - _get(data, path)) <= SAME:
                continue
            written += capture.write_keys(data, path, -1, frames, values)
        worlds = anim["world_matrices"]
        if len(worlds) == 1 and worlds[0] == rec["world_matrix"]:
            continue
        targets = [Matrix(C.blender_matrix(worlds[0 if len(worlds) == 1 else f])) for f in range(count)]
        # what the parent (a bone, an animated figure) does at each frame, evaluated: world = P @ basis
        parents = [Matrix.Identity(4)] * count
        if obj.parent is not None:
            parents = []
            now = scene.frame_current, scene.frame_subframe
            try:
                for f in frames:
                    whole = math.floor(f)
                    scene.frame_set(int(whole), subframe=f - whole)
                    parents.append(obj.matrix_world @ obj.matrix_basis.inverted_safe())
            finally:
                scene.frame_set(now[0], subframe=now[1])
        basis = [parents[f].inverted_safe() @ targets[f] for f in range(count)]
        mode = obj.rotation_mode
        parts, prev = [], None
        for m in basis:
            loc, quat, scale = m.decompose()
            if mode == "QUATERNION":
                if prev is not None and quat.dot(prev) < 0.0:
                    quat.negate()
                rot = quat
            else:
                rot = quat.to_euler(mode, prev) if prev is not None else quat.to_euler(mode)
            parts.append((loc, rot, scale))
            prev = rot
        rot_path = "rotation_quaternion" if mode == "QUATERNION" else "rotation_euler"
        for path, which, size in (("location", 0, 3), (rot_path, 1, 4 if mode == "QUATERNION" else 3),
                                  ("scale", 2, 3)):
            for i in range(size):
                values = [p[which][i] for p in parts]
                if all(abs(v - values[0]) <= SAME for v in values) and \
                        abs(values[0] - getattr(obj, path)[i]) <= SAME:
                    continue
                written += capture.write_keys(obj, path, i, frames, values)
    return written
