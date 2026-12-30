# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Cameras of a daz_to_blender package (plan item 19.1, spec/FORMAT.md "Cameras"): Blender cameras that render what
Iray renders through the Daz cameras (dbb_format.camera holds the measured model), parented as in Daz, keyed when
they move or zoom, and optionally the scene's camera at the package's render size.

The other way (plan item 19.3): `camera_records` gives the Camera records of Blender cameras for a blender_to_daz
package, at the current frame and, given frames, with what Daz can key of them over those frames."""

import re

import bpy

from mathutils import Matrix

from . import capture, sent
from .dbb_format import camera as C

CLIP_START = 0.01  # m. Iray does not clip; Blender has to, as little as works for a scene of figures
CLIP_END = 10000.0
SAME = 1e-7
SKEW = 1e-5  # of a matrix's largest entry: more than single precision leaves of a place without a skew
# what C.daz_camera reads of a Blender camera (the keys C.blender_settings gives)
SETTINGS = ("type", "lens", "sensor_fit", "sensor_width", "sensor_height", "shift_x", "shift_y", "ortho_scale",
            "dof.use_dof", "dof.focus_distance", "dof.aperture_fstop", "dof.aperture_blades", "dof.aperture_rotation")
KEYABLE = ("focal_length", "focal_distance", "f_stop")  # CameraAnimation: what Daz can key besides the transform
FIXED = ("perspective", "frame_width", "lens_shift", "depth_of_field", "aperture_blades", "aperture_rotation",
         "render_size")  # what Daz cannot key: the record's value holds for every frame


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
        sent.owner(obj)
        collection.objects.link(obj)
        place(obj, rec, parent_of, report)
        out[rec["id"]] = obj
        report.cameras[rec["id"]] = {"object": obj.name, "active": bool(rec["active"]),
                                     "render_size": list(rec["render_size"]), **parent_entry(obj)}
    return out


def holder_matrix(rec, parent_of):
    """The world matrix of what the record `rec` hangs on, as last evaluated or set: of the end of its bone, which is what
    Blender hangs a child on, or of the object."""
    target, bone = parent_of(rec["parent"]), rec.get("parent_bone")
    if bone and target.type == "ARMATURE" and bone in target.data.bones:
        pb = target.pose.bones[bone]
        return target.matrix_world @ pb.matrix @ Matrix.Translation((0.0, pb.bone.length, 0.0))
    return target.matrix_world.copy()


def place(obj, rec, parent_of, report, world=None, holder=None):
    """Parent the camera, light or object `obj` as its record `rec` says (to the object `parent_of` gives for the
    parent's id; to its bone when that is an armature that has it, warned otherwise), then put it at the record's world
    matrix, or at `world` (Blender's), while what it hangs on is at `holder` (without it, at its holder_matrix)."""
    target = parent_of(rec["parent"]) if rec.get("parent") else None
    bone = rec.get("parent_bone")
    if target is not None:
        obj.parent = target
        if bone and target.type == "ARMATURE" and bone in target.data.bones:
            obj.parent_type = "BONE"
            obj.parent_bone = bone
        elif bone:
            report.warn(f"{rec['label']}: parented to {target.name}, which has no bone {bone}")
    if world is None:
        world = Matrix(C.blender_matrix(rec["world_matrix"]))
    if holder is None:
        obj.matrix_world = world  # it stands there at once, for what is hung on it next
    if target is None:
        return
    local = (holder or holder_matrix(rec, parent_of)).inverted_safe() @ world
    if skewed(local):
        obj.matrix_parent_inverse, obj.matrix_basis = local, Matrix.Identity(4)
    elif holder is not None:
        obj.matrix_basis = local


def skewed(m):
    """Whether location, rotation and scale cannot hold the matrix `m`: a turned thing below an unequally scaled one."""
    plain = Matrix.LocRotScale(*m.decompose())
    size = max(abs(v) for row in m.to_3x3() for v in row)
    return any(abs(plain[i][j] - m[i][j]) > SKEW * size for i in range(3) for j in range(3))


def parent_entry(obj):
    """The `parent` and `parent_bone` of a camera's or light's report entry."""
    return {"parent": obj.parent.name if obj.parent else None,
            "parent_bone": obj.parent_bone if obj.parent_type == "BONE" else None}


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


def key_cameras(manifest, made, frames):
    """Keys the values of the cameras that zoom: the camera data's that change (focal length, the shift that follows it,
    the orthographic scale, the depth of field). `made` record id -> camera object. Returns keys written, and for the
    cameras that move object -> its world matrix (Blender's) at each frame, for animation.key_objects."""
    written, moving = 0, {}
    count = len(frames)
    for rec in manifest.get("cameras") or []:
        anim = rec.get("animation")
        if not anim or rec["id"] not in made:
            continue
        obj = made[rec["id"]]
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
        moving[obj] = [Matrix(C.blender_matrix(worlds[0 if len(worlds) == 1 else f])) for f in range(count)]
    return written, moving


# ------------------------------------------------------------------ Blender to Daz (plan item 19.3)

def focus_distance(obj, depsgraph):
    """The distance (m) Blender focuses the camera object `obj` (evaluated) at, as BKE_camera_object_dof_distance
    works it out: with a focus object, the distance to it (to its bone's head when Focus on Bone names one) along the
    camera's view axis; else Focus Distance; at least 1e-5 m."""
    dof = obj.data.dof
    target = dof.focus_object
    if target is None:
        return max(dof.focus_distance, 1e-5)
    target = target.evaluated_get(depsgraph)
    bone = getattr(dof, "focus_subtarget", "")
    pb = target.pose.bones.get(bone) if bone and target.type == "ARMATURE" and target.pose else None
    pos = (target.matrix_world @ pb.matrix).translation if pb is not None else target.matrix_world.translation
    view = obj.matrix_world.col[2].xyz.normalized()
    return max(abs(view.dot(obj.matrix_world.translation - pos)), 1e-5)


def blender_camera(obj, depsgraph):
    """(C.daz_camera's settings, world matrix as nested lists) of the camera object at the depsgraph's frame."""
    ev = obj.evaluated_get(depsgraph)
    settings = {path: _get(ev.data, path) for path in SETTINGS}
    settings["dof.focus_distance"] = focus_distance(ev, depsgraph)
    return settings, [list(row) for row in ev.matrix_world]


def _id(text, taken):
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_.") or "camera"
    out, n = base, 1
    while out in taken:
        n += 1
        out = f"{base}.{n}"
    taken.add(out)
    return out


def _differs(a, b, eps=1e-6):
    if isinstance(a, (list, tuple)):
        return len(a) != len(b) or any(_differs(x, y, eps) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) != bool(b)
    return abs(a - b) > eps * max(1.0, abs(a), abs(b))


def _in_daz(obj):
    """(the name of the camera `obj` in Daz Studio, None when it came from there, else who it is: Daz Studio notes that on
    the camera it makes of it). A copy of one that came from Daz is one made here."""
    copy = sent.is_copy(obj)
    owner = sent.owner(obj)
    if "dbb_camera" not in obj:
        return obj.name, owner
    if not copy:
        return str(obj["dbb_camera"]), None
    if obj.library is None:
        del obj["dbb_camera"]
    return obj.name, owner


def camera_records(context, objs, frames=None):
    """Camera records (spec/FORMAT.md "Cameras", direction blender_to_daz) of the camera objects `objs` as they are at
    the current frame, at the scene's render size; with `frames` (scene frames) also `animation` over them, for the
    cameras where anything Daz can key changes. Daz names: a camera that came from Daz keeps its Daz node name (Load
    from Blender updates that camera), any other is named and labelled as the object and has an `owner`, by which
    Daz Studio knows it again. Returns (records, warnings): what
    Daz cannot show as Blender does (non-square pixels, a shift Daz's Lens Shift cannot carry, skewed axes, something
    Daz cannot key changing over the frames) and the cameras left out (a panoramic camera)."""
    scene = context.scene
    render = scene.render
    size = (int(render.resolution_x), int(render.resolution_y))
    warnings = []
    if abs(render.pixel_aspect_x - render.pixel_aspect_y) > 1e-6:
        warnings.append(f"the render's pixels are not square ({render.pixel_aspect_x:g}:{render.pixel_aspect_y:g}); "
                        "Daz renders square ones: its image is framed as if they were")
    cams = [o for o in objs if o is not None and o.type == "CAMERA"]
    depsgraph = context.evaluated_depsgraph_get()
    recs, taken, problems = [], set(), {}
    for obj in cams:
        settings, matrix = blender_camera(obj, depsgraph)
        try:
            fields, found = C.daz_camera(settings, matrix, size)
        except ValueError as e:
            warnings.append(f"{obj.name}: not exported ({e})")
            continue
        problems[obj.name] = list(found)
        name, owner = _in_daz(obj)
        rec = {"id": _id(obj.name, taken), "name": name, "label": obj.name, "parent": None, **fields,
               "active": obj == scene.camera, **({"owner": owner} if owner else {})}
        recs.append((obj, rec))
    if frames and recs:
        per = {obj.name: [] for obj, _ in recs}
        now = scene.frame_current, scene.frame_subframe
        try:
            for f in frames:
                scene.frame_set(int(f))
                for obj, _ in recs:
                    settings, matrix = blender_camera(obj, depsgraph)
                    fields, found = C.daz_camera(settings, matrix, size)
                    per[obj.name].append(fields)
                    problems[obj.name] += [p for p in found if p not in problems[obj.name]]
        finally:
            scene.frame_set(now[0], subframe=now[1])
        for obj, rec in recs:
            seq = per[obj.name]
            anim = {"world_matrices": [s["world_matrix"] for s in seq]}
            anim.update({k: [s[k] for s in seq] for k in KEYABLE})
            moves = False
            for k, values in anim.items():
                if all(not _differs(v, values[0], 1e-9) for v in values):
                    anim[k] = values[:1]
                moves = moves or len(anim[k]) > 1 or _differs(anim[k][0], rec[k if k != "world_matrices"
                                                                               else "world_matrix"], 1e-9)
            if moves:
                rec["animation"] = anim
            changed = [k for k in FIXED if any(_differs(s[k], rec[k]) for s in seq)]
            if changed:
                warnings.append(f"{obj.name}: {', '.join(changed)} change over the frames and Daz cannot key them: the "
                                f"values at frame {now[0]} hold for every frame")
    for obj, _ in recs:
        warnings += [f"{obj.name}: {p}" for p in problems[obj.name]]
    return [r for _, r in recs], warnings
