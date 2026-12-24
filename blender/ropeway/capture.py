# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Face capture recordings on a figure's ARKit names (plan item 9.3b): a Live Link Face CSV or a Face Cap TXT
(dbb_format.facecap) keyed on the armature's ARKit name properties (format/SPEC.md "ARKit names"), and on request the
head rotation on Genesis 9's neck and head.

Rows become keys at their own times in scene frames (the first row at the start frame, so a 60 fps recording in a
24 fps scene keys between frames), linear between rows; keys already there in that span are replaced. The head
rotation, relative to the chest, is shared out over neck1, neck2 and head (facecap.HEAD_SPLIT) as turns about one
axis, which put together give the recorded rotation exactly: each bone's own rotation is that turn seen in its rest
frame (B^-1 R B), whatever the bones above it do.
"""

import math
import os

import bpy
from bpy_extras import anim_utils
from mathutils import Matrix

from . import importer, rigify_rig
from .dbb_format import facecap

LINEAR = 1  # Keyframe.interpolation 'LINEAR' as foreach_set takes it
DAZ_TO_BLENDER = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))  # Daz +Y up, +Z forward


def write_keys(obj, path, index, frames, values):
    """Key obj's `path`[index] at `frames` with `values`, linear, replacing keys between the first and last frame."""
    obj.keyframe_insert(path, index=index, frame=frames[0])  # makes the action, its slot and the curve if needed
    ad = obj.animation_data
    fc = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves.find(path, index=max(index, 0))
    points = fc.keyframe_points
    lo, hi = min(frames) - 1e-6, max(frames) + 1e-6
    for k in range(len(points) - 1, -1, -1):
        if lo <= points[k].co[0] <= hi:
            points.remove(points[k], fast=True)
    start = len(points)
    points.add(len(frames))
    co = [0.0] * (2 * len(points))
    points.foreach_get("co", co)
    interpolation = [0] * len(points)
    points.foreach_get("interpolation", interpolation)
    for k, (f, v) in enumerate(zip(frames, values)):
        co[2 * (start + k)], co[2 * (start + k) + 1] = f, v
        interpolation[start + k] = LINEAR
    points.foreach_set("co", co)
    points.foreach_set("interpolation", interpolation)
    fc.update()
    return len(frames)


def _shown(items, limit=6):
    return ", ".join(items[:limit]) + (", ..." if len(items) > limit else "")


def head_channels(rig, rotations):
    """{bone: (data path, [values per channel])} turning neck1, neck2 and head by the Daz-axes `rotations` relative
    to the chest; or a reason why not."""
    names = [b for b, _ in facecap.HEAD_SPLIT]
    missing = [b for b in names if b not in rig.pose.bones]
    if missing:
        return f"no {_shown(missing)} bones: head rotation needs Genesis 9's neck1, neck2 and head"
    if any(rig.pose.bones[b].constraints.get(rigify_rig.CONSTRAINT) for b in names):
        return "a Rigify rig poses the neck and head: head rotation is left out (key its neck and head controls)"
    fractions = [f for _, f in facecap.HEAD_SPLIT]
    rest = {b: rig.data.bones[b].matrix_local.to_quaternion() for b in names}
    out = {b: [] for b in names}
    for r in rotations:
        blender = DAZ_TO_BLENDER @ Matrix(r) @ DAZ_TO_BLENDER.transposed()
        for b, part in zip(names, facecap.split_rotation([list(row) for row in blender], fractions)):
            out[b].append(rest[b].inverted() @ Matrix(part).to_quaternion() @ rest[b])
    channels = {}
    for b in names:
        pb = rig.pose.bones[b]
        if pb.rotation_mode == "QUATERNION":
            channels[b] = ("rotation_quaternion", [[q[i] for q in out[b]] for i in range(4)])
            continue
        if pb.rotation_mode == "AXIS_ANGLE":
            return f"{b} rotates by axis and angle: head rotation needs Euler or quaternion bones"
        eulers, prev = [], None
        for q in out[b]:
            e = q.to_euler(pb.rotation_mode, prev) if prev is not None else q.to_euler(pb.rotation_mode)
            eulers.append(e)
            prev = e
        channels[b] = ("rotation_euler", [[e[i] for e in eulers] for i in range(3)])
    return channels


def import_capture(context, rig, path, start_frame, swap_sides=False, neutral_row=0, head=False):
    """Key the figure's ARKit names (and with `head` its neck and head) from the recording at `path`, its first row
    at `start_frame`. `neutral_row`: 1-based row of the actor's neutral face to measure from (0: none). Returns
    {"format", "rows", "names", "keys", "first_frame", "last_frame", "head_bones", "warnings"}; refusals raise
    ValueError (OSError for the file)."""
    layer = set(importer.arkit_layer(rig)["names"])
    if not layer:
        raise ValueError(f"{rig.name} has no ARKit names (send its face slider groups from Daz)")
    with open(path, encoding="utf-8-sig") as f:
        cap = facecap.read_capture(f.read())
    if neutral_row:
        cap = facecap.calibrate(cap, neutral_row - 1)
    if swap_sides:
        cap = facecap.swap_sides(cap)
    warnings = []
    if cap["unknown"]:
        warnings.append(f"{len(cap['unknown'])} columns are not ARKit names, left out: {_shown(cap['unknown'])}")
    absent = sorted(n for n in cap["names"] if n not in layer)
    if absent:
        warnings.append(f"{len(absent)} names have no slider on {rig.name}, left out: {_shown(absent)}")
    if cap["eyes"]:
        warnings.append("Eye rotation columns are not used: the eyes follow the eyeLook names")
    scene = context.scene
    fps = scene.render.fps / scene.render.fps_base
    frames = facecap.frames(cap["times"], fps, start_frame)
    keys, keyed = 0, 0
    for name in sorted(n for n in cap["names"] if n in layer):
        keys += write_keys(rig, importer.prop_path(name), -1, frames, cap["names"][name])
        keyed += 1
    head_bones = []
    if head:
        channels = head_channels(rig, cap["head"]) if cap["head"] else "the file has no head rotation"
        if isinstance(channels, str):
            warnings.append(channels)
        else:
            for b, (prop, values) in channels.items():
                bone_path = f'pose.bones["{bpy.utils.escape_identifier(b)}"].{prop}'
                for i, vals in enumerate(values):
                    keys += write_keys(rig, bone_path, i, frames, vals)
                head_bones.append(b)
    if frames[-1] > scene.frame_end:
        scene.frame_end = math.ceil(frames[-1])
    rig.update_tag()
    return {"format": cap["format"], "file": os.path.basename(path), "rows": len(frames), "names": keyed,
            "keys": keys, "first_frame": frames[0], "last_frame": frames[-1], "head_bones": head_bones,
            "warnings": warnings}
