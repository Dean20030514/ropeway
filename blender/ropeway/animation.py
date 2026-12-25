# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Animation of a daz_to_blender package (spec/FORMAT.md "Animation", plan item 10.1).

Keys, linear between whole frames: on the armature the bone channels as the user set them (Daz's values minus what
sliders add; channels Daz drives stay driven) and the slider properties, on the shape keys the shape morphs, on each
object its transform (world matrices per frame, relative to its Blender parent). The scene takes the package's frame
rate, frame range and current frame unless asked not to; then the keys are re-timed to the scene's frame rate.
"""

import math
import os

import bpy

from mathutils import Matrix, Vector

from . import cameras, capture, importer
from .dbb_format import axes, pose, sliders
from .dbb_format import animation as A

SAME = 1e-7  # Blender values (metres, radians, factors) closer than this are the same
HELD = 1e-5  # the same for what a bone holds: the bone's matrix is a product of single precision ones
POSE_REACH = 0.1  # metres from a joint where two poses of a bone are compared (_other_pose) ...
SAME_POSE = 0.001  # ... and how far apart they may be there (a turn of 0.6 degrees)


def _path(bone, prop):
    return f'pose.bones["{bpy.utils.escape_identifier(bone)}"].{prop}'


def scene_frames(scene, timeline, set_timeline, report):
    """The Blender frame of each package frame. With `set_timeline` the scene's frame rate, range and current frame
    become the package's (report.scene records what changed); else the keys are re-timed to the scene's frame rate."""
    fps = float(timeline["fps"])
    numbers = A.frames(timeline)
    if not set_timeline:
        rate = scene.render.fps / scene.render.fps_base
        return [n * rate / fps for n in numbers]
    rate = max(1, round(fps))
    wanted = (("fps", rate), ("fps_base", rate / fps), ("frame_start", numbers[0]), ("frame_end", numbers[-1]),
              ("frame_current", timeline["current_frame"]))
    for name, value in wanted:
        owner = scene.render if name.startswith("fps") else scene
        before = getattr(owner, name)
        if before != value:
            setattr(owner, name, value)
            report.scene[name] = [before, getattr(owner, name)]
    return [float(n) for n in numbers]


def _varies(values):
    return any(abs(v - values[0]) > SAME for v in values[1:])


def _key(owner, path, index, frames, values, current=None):
    """Keys `values` unless they are all `current` (the property's value without animation). Returns keys written."""
    if current is not None and all(abs(v - current) <= SAME for v in values):
        return 0
    return capture.write_keys(owner, path, index, frames, values)


def key_figure(rig, family, chains, frames, made, report):
    """Keys of a figure and the figures fitted to it (the root figure first) on its armature `rig` and meshes
    (`made`: record id -> object). Returns how many keys."""
    count = len(frames)
    keys = A.figure_keys(family, chains, count, family[0]["label"])
    for w in keys["warnings"]:
        report.warn(w)
    skeleton = {b["name"]: b for b in A.family_skeleton(family)}
    driven = keys["driven"]
    written = 0
    for (bone, kind), values in sorted(keys["bones"].items()):
        pb = rig.pose.bones.get(bone)
        if pb is None or bone not in skeleton:
            continue
        b = skeleton[bone]
        if kind == "translation":
            tmap = importer.translation_map(b)
            held = [a for a in "xyz" if (bone, "translation", a) in driven]
            for i in range(3):
                mixed = [k for k, a in enumerate("xyz") if abs(tmap[i][k]) >= 1e-12]
                if any("xyz"[k] in held for k in mixed):  # Blender's component is driven (importer.add_correctives)
                    if any("xyz"[k] not in held and _varies([v[k] for v in values]) for k in mixed):
                        report.warn(f"{family[0]['label']}: {bone}'s animated translation is lost where Daz drives "
                                    f"another of its axes")
                    continue
                written += _key(rig, _path(bone, "location"), i, frames,
                                [sum(tmap[i][k] * v[k] for k in range(3)) for v in values], pb.location[i])
            continue
        # all three Euler angles (or scales) together: the pose's own can be another triple for the same rotation
        cmap = importer.channel_map(b)
        prop = "rotation_euler" if kind == "rotation" else "scale"
        current = getattr(pb, prop)
        curves = {}
        for k, axis in enumerate("xyz"):
            if kind == "rotation" and (bone, "rotation", axis) in driven:
                continue
            idx, sign = cmap[axis]
            curves[idx] = [sign * v[k] / importer.DEG for v in values] if kind == "rotation" else [v[k] for v in values]
        if all(abs(v - current[idx]) <= SAME for idx, vals in curves.items() for v in vals):
            continue
        for idx, vals in sorted(curves.items()):
            written += _key(rig, _path(bone, prop), idx, frames, vals)
    for cid, values in sorted(keys["sliders"].items()):
        name = sliders.property_name(cid)
        if name not in rig.keys():
            report.warn(f"{family[0]['label']}: animated slider {cid} not imported")
            continue
        written += _key(rig, importer.prop_path(name), -1, frames, values)
    for (rid, name), values in sorted(keys["morphs"].items()):
        obj = made.get(rid)
        shape_keys = obj.data.shape_keys if obj is not None and obj.type == "MESH" else None
        kb = shape_keys.key_blocks.get(name) if shape_keys else None
        if kb is None:
            continue
        path = f'key_blocks["{bpy.utils.escape_identifier(name)}"].value'
        ad = shape_keys.animation_data
        if ad is not None and ad.drivers.find(path) is not None:
            continue  # it follows the figure's morph of the same name
        written += _key(shape_keys, path, -1, frames, values)
    return written


def _decompose(m, rotation_mode, previous):
    loc, quat, scale = m.decompose()
    if rotation_mode == "QUATERNION":
        if previous is not None and quat.dot(previous) < 0.0:
            quat.negate()
        return loc, quat, scale
    if rotation_mode == "AXIS_ANGLE":
        return loc, quat, scale
    euler = quat.to_euler(rotation_mode, previous) if previous is not None else quat.to_euler(rotation_mode)
    return loc, euler, scale


def blender_worlds(rec, count):
    """The object's world matrix at each of `count` frames, Blender's."""
    return [Matrix(axes.matrix_to_blender(m)) for m in A.world_series(rec, count)]


def _bones_above(obj):
    """How many bones hold `obj`, one above the other."""
    n = 0
    while obj.parent is not None:
        n += obj.parent_type == "BONE"
        obj = obj.parent
    return n


def _on_bones(scene, objs, frames, worlds):
    """obj -> the own matrix (matrix_basis) at each frame that puts it at its world matrix, whatever the bones that hold
    it do there: evaluated, so they have their keys already."""
    out = {obj: [] for obj in objs}
    now = scene.frame_current, scene.frame_subframe
    try:
        for i, f in enumerate(frames if objs else ()):
            whole = math.floor(f)
            scene.frame_set(int(whole), subframe=f - whole)
            for obj in objs:
                holder = obj.matrix_world @ obj.matrix_basis.inverted_safe()  # world = holder @ basis
                out[obj].append(holder.inverted_safe() @ worlds[obj][i])
    finally:
        if objs:
            scene.frame_set(now[0], subframe=now[1])
    return out


def key_objects(scene, worlds, frames, report):
    """Keys every object's transform so that it is at its world matrices: `worlds` object -> a matrix (Blender's) per
    frame (the armature for a figure). Objects follow their Blender parents; one on a bone (call after the figures are
    keyed) that only goes with it, as a thing held in the hand does, gets no keys. Returns keys written."""
    count = len(frames)
    memo = {}

    def world_at(obj, f):
        if obj in worlds:
            return worlds[obj][f]
        if (obj, f) not in memo:
            memo[(obj, f)] = (world_at(obj.parent, f) @ obj.matrix_parent_inverse @ obj.matrix_basis
                              if obj.parent is not None else obj.matrix_world.copy())
        return memo[(obj, f)]

    # what no bone holds first, then what the bones of those hold, and so on: a holder has its keys before the scene is
    # evaluated, once for all it holds
    levels = {}
    for obj in worlds:
        levels.setdefault(_bones_above(obj), []).append(obj)
    written = 0
    for _, objs in sorted(levels.items()):
        basis = {}
        for obj in objs:
            if obj.parent is None or obj.parent_type != "BONE":
                basis[obj] = [(world_at(obj.parent, f) @ obj.matrix_parent_inverse if obj.parent is not None
                               else Matrix()).inverted_safe() @ worlds[obj][f] for f in range(count)]
        basis.update(_on_bones(scene, [o for o in objs if o not in basis], frames, worlds))
        for obj in objs:
            written += _key_transform(obj, basis[obj], frames, report)
    return written


def _key_transform(obj, basis, frames, report):
    """Keys the object's own matrix at each frame, unless it has it already. Returns keys written."""
    now = obj.matrix_basis
    same = HELD if obj.parent is not None and obj.parent_type == "BONE" else SAME
    if all(abs(m[i][j] - now[i][j]) <= same for m in basis for i in range(4) for j in range(4)):
        return 0
    mode = obj.rotation_mode
    parts, prev = [], None
    for m in basis:
        parts.append(_decompose(m, mode, prev))
        prev = parts[-1][1]
    if mode == "AXIS_ANGLE":
        report.warn(f"{obj.name}: rotates by axis and angle; its animated rotation is keyed as a quaternion")
        obj.rotation_mode = mode = "QUATERNION"
    rot_path = "rotation_quaternion" if mode == "QUATERNION" else "rotation_euler"
    return sum(_key(obj, path, i, frames, [p[which][i] for p in parts], getattr(obj, path)[i])
               for path, which, size in (("location", 0, 3), (rot_path, 1, 4 if mode == "QUATERNION" else 3),
                                         ("scale", 2, 3)) for i in range(size))


def _other_pose(rec, rig, skeleton):
    """Whether the figure of the armature `rig` (`skeleton`: its bones, importer.attached_root) stands in the scene in
    another pose than in Daz Studio when the clothing `rec` was sent, by the bones `rec` is weighted to. A follower
    bone's Daz matrix is its figure bone's moved by the difference of the two centres (importer.pose_attached_bones)."""
    f_inv = importer.mat_inverse(rec["world_matrix"], rec["label"])
    world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
    own = {b["name"]: b["center"] for b in rec["skeleton"]}
    for b in skeleton:
        name, center = b["name"], b["center"]
        if name not in rec["skin"]["weights"] or name not in world or name not in own:
            continue
        moved = pose.translation([own[name][k] - center[k] for k in range(3)])
        there = Matrix(axes.matrix_to_blender(pose.mat_mul(f_inv, pose.mat_mul(world[name], moved))))
        pb = rig.pose.bones[name]
        here = pb.matrix @ pb.bone.matrix_local.inverted()
        joint = Vector(axes.point_to_blender(center))
        for offset in ((0.0, 0.0, 0.0), (POSE_REACH, 0.0, 0.0), (0.0, POSE_REACH, 0.0), (0.0, 0.0, POSE_REACH)):
            point = joint + Vector(offset)
            if (here @ point - there @ point).length > SAME_POSE:
                return True
    return False


def play_caches(folder, ordered, made, frames, grafts, report, attached):
    """Plays each object's vertex cache (spec/FORMAT.md "Vertex caches", plan item 10.3): a Mesh Cache modifier first
    in its stack replaces its vertices, the package's frame `start_frame + i` at Blender frame `frames[i]`, linear in
    between; its Armature modifier is turned off. `attached`: record id -> (armature, its bones) of clothing for a
    figure already in the scene, which shows the frame of the package's pose now: a figure in another pose stays
    without the cache. Returns [{object, frames, file}]."""
    out = []
    step = (frames[-1] - frames[0]) / (len(frames) - 1) if len(frames) > 1 else 1.0
    for rec in ordered:
        cache = rec.get("cache")
        obj = made.get(rec["id"]) if cache else None
        if obj is None or obj.type != "MESH":
            continue
        if rec["id"] in grafts:
            report.warn(f"{rec['label']}: simulation cache not played (a geograft is drawn as part of its target)")
            continue
        if len(obj.data.vertices) != cache["vertex_count"]:
            report.warn(f"{rec['label']}: simulation cache not played ({cache['vertex_count']} points for "
                        f"{len(obj.data.vertices)} vertices)")
            continue
        if rec["id"] in attached and _other_pose(rec, *attached[rec["id"]]):
            report.warn(f"{rec['label']}: the simulated shape is left out: {attached[rec['id']][0].name} stands in "
                        f"another pose than in Daz Studio (send its pose, then the clothing again)")
            continue
        mod = obj.modifiers.new(importer.CACHE_MODIFIER, "MESH_CACHE")
        mod.cache_format = "PC2"
        mod.filepath = os.path.join(os.path.abspath(folder), *cache["file"].split("/"))
        mod.deform_mode = "OVERWRITE"
        mod.interpolation = "LINEAR"
        mod.time_mode = "FRAME"
        mod.play_mode = "SCENE"
        # Blender reads sample frame_scale * frame - frame_start (MOD_meshcache.cc)
        mod.frame_scale = 1.0 / step
        mod.frame_start = frames[0] / step
        obj.modifiers.move(len(obj.modifiers) - 1, 0)
        for m in obj.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = m.show_render = False
        out.append({"object": obj.name, "frames": cache["frame_count"], "file": cache["file"]})
    return out


def is_still(manifest, ordered):
    """A package without an animation that carries simulated shapes: a timeline of one frame, and nothing but vertex
    caches for it (root plan item 84)."""
    timeline = manifest.get("timeline")
    return timeline is not None and timeline["frame_count"] == 1 and any(r.get("cache") for r in ordered) and \
        not any(r.get("animation") for r in ordered) and \
        not any(c.get("animation") for c in manifest.get("cameras") or [])


def import_animation(context, manifest, objects, ordered, rigs, made, family, roots, report, set_timeline=True,
                     folder=None, grafts=(), made_cameras=None, attached=()):
    """Keys the package's animation and plays its vertex caches (from `folder`). `objects` record id -> record,
    `ordered` the records, `rigs` root figure id -> armature, `made` record id -> object, `family` root id -> the
    figure and the figures fitted to it, `grafts` the ids of geografts, `made_cameras` Camera record id -> object,
    `attached` as play_caches takes it. Returns the report's "animation" entry."""
    timeline = manifest["timeline"]
    frames = scene_frames(context.scene, timeline, set_timeline, report)
    out = {"fps": timeline["fps"], "frames": len(frames), "first": frames[0], "last": frames[-1], "keys": 0}
    now = context.scene.frame_current
    if attached:
        step = (frames[-1] - frames[0]) / (len(frames) - 1) if len(frames) > 1 else 1.0
        at = frames[0] + (timeline["current_frame"] - timeline["start_frame"]) * step
        context.scene.frame_set(math.floor(at), subframe=at - math.floor(at))
    out["caches"] = play_caches(folder, ordered, made, frames, grafts, report, attached) if folder else []
    for rec in roots:
        chains = {r["id"]: importer._fitted_chain(r, objects) for r in family[rec["id"]]}
        if any(r.get("animation") for r in family[rec["id"]]):
            out["keys"] += key_figure(rigs[rec["id"]], family[rec["id"]], chains, frames, made, report)
        rigs[rec["id"]]["dbb_timeline"] = {"fps": float(timeline["fps"]), "start_frame": timeline["start_frame"],
                                           "frame_count": timeline["frame_count"], "first": frames[0],
                                           "last": frames[-1]}
    worlds = {}
    for rec in ordered:
        if rec["type"] == "figure":
            if rec["id"] not in rigs:
                continue  # a fitted figure goes with its figure's armature
            obj = rigs[rec["id"]]
        elif rec.get("strands") is not None:
            continue  # hair follows its surface (hair.py) and keeps its own transform
        else:
            obj = made[rec["id"]]
        worlds[obj] = blender_worlds(rec, len(frames))
    if made_cameras:
        out["cameras"], moving = cameras.key_cameras(manifest, made_cameras, frames)
        worlds.update(moving)
    out["keys"] += out.get("cameras", 0) + key_objects(context.scene, worlds, frames, report)
    context.scene.frame_set(now)
    return out
