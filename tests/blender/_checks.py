# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Measurements shared by the Blender test scripts: what Blender evaluates, in Daz space (cm, Y up)."""

import math
import os
import random

import bpy
from mathutils import Euler, Matrix, Vector

from dbb_format import axes


def to_daz(world_co):
    return axes.point_to_daz(tuple(world_co))


def max_error(a, b):
    return max(max(abs(x - y) for x, y in zip(p, q)) for p, q in zip(a, b)) if a else 0.0


def chunk(flat):
    """[x, y, z, x, y, z, ...] -> [[x, y, z], ...] (Daz's flat vertex lists in truth files)."""
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def files_under(folder):
    """Every file below `folder`, full paths, sorted."""
    return sorted(os.path.join(d, f) for d, _, names in os.walk(folder) for f in names)


def folder_size(path):
    return sum(os.path.getsize(p) for p in files_under(path))


def curves_of(id_data):
    """The F-curves of the action slot `id_data` uses (none without animation)."""
    ad = id_data.animation_data if id_data else None
    if ad is None or ad.action is None:
        return []
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def evaluated_vertices(obj, without_subdivision=True):
    """World-space vertex positions of the evaluated mesh (shape keys, armature), in Daz cm."""
    saved = []
    if without_subdivision:
        for m in obj.modifiers:
            if m.type == "SUBSURF" and m.show_viewport:
                m.show_viewport = False
                saved.append(m)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world
        out = [to_daz(mw @ v.co) for v in me.vertices]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return out


def posed_bone_points(arm_obj, name, daz_end):
    """(head, tail, end) of a posed bone in Daz cm; `end` is the Daz end point carried by the bone's transform."""
    pb = arm_obj.pose.bones[name]
    mw = arm_obj.matrix_world
    rest_inv = pb.bone.matrix_local.inverted()
    end_rest = Vector(axes.point_to_blender(daz_end))
    end = mw @ (pb.matrix @ (rest_inv @ end_rest))
    return to_daz(mw @ pb.head), to_daz(mw @ pb.tail), to_daz(end)


RIGIFY_MECHANISM = ("ORG-", "MCH-", "DEF-", "DBB-", "DBL-", "VIS_")  # bone name prefixes that are not controls


def random_rigify_pose(rig, seed, amplitude):
    """Every control of the Rigify rig `rig` turned at random by up to `amplitude` degrees, the IK targets moved by up
    to 5 cm, each limb at IK or FK at random."""
    rng = random.Random(seed)
    for pb in rig.pose.bones:
        if pb.name.startswith(RIGIFY_MECHANISM):
            continue
        rot = Euler([math.radians(rng.uniform(-amplitude, amplitude)) for _ in range(3)]).to_quaternion()
        loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
        pb.matrix_basis = Matrix.LocRotScale(loc, rot, None)
    for pb in rig.pose.bones:
        if "IK_FK" in pb:
            pb["IK_FK"] = float(rng.random() < 0.5)
    bpy.context.view_layer.update()


def pose_matrices(arm_obj, names):
    """Bone -> armature-space pose matrix (rows) of the bones `names`."""
    return {n: [list(row) for row in arm_obj.pose.bones[n].matrix] for n in names}


def set_pose_matrices(arm_obj, matrices):
    """Give the bones of `arm_obj` the pose matrices `matrices` (from pose_matrices; parents before children).
    Returns the largest distance (m) left between a bone's head and where `matrices` put it."""
    for name, rows in matrices.items():
        arm_obj.pose.bones[name].matrix = Matrix(rows)
        bpy.context.view_layer.update()  # the next bone's parent must be in place
    return max(max_error([list(arm_obj.pose.bones[n].matrix.translation)], [[r[3] for r in rows[:3]]])
               for n, rows in matrices.items())


def rest_tail_daz(importer, bone):
    """The rest position (Daz space, cm) of the Blender bone's tail (importer.bone_frame)."""
    return axes.point_to_daz(importer.bone_frame(bone)[1])


def bone_error(arm_obj, skeleton, world, importer=None):
    """Largest distance (cm) of a posed bone's head and Daz end point (and, given the importer, its tail) from where
    the world matrices `world` (bone -> rest to posed, Daz space) put the Daz centre, end and the rest tail."""
    worst = 0.0
    for b in skeleton:
        head, tail, end = posed_bone_points(arm_obj, b["name"], b["end"])
        got, want = [head, end], [b["center"], b["end"]]
        if importer is not None:
            got.append(tail)
            want.append(rest_tail_daz(importer, b))
        worst = max(worst, max_error(got, [axes.transform_point(world[b["name"]], p) for p in want]))
    return worst


def daz_skinned(fig, world, morph_value):
    """What Daz shows (cm): the rest shape with each morph m at morph_value(m), moved by linear blend skinning with the
    world matrices `world` (bone -> rest to posed, Daz space). Returns (morphed rest vertices, posed vertices)."""
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    for m in fig["morphs"]:
        v = morph_value(m)
        for i, dx, dy, dz in m["deltas"]:
            verts[i][0] += v * dx
            verts[i][1] += v * dy
            verts[i][2] += v * dz
    out = [[0.0, 0.0, 0.0] for _ in verts]
    for bone, entries in fig["skin"]["weights"].items():
        for i, w in entries:
            q = axes.transform_point(world[bone], verts[i])
            for k in range(3):
                out[i][k] += w * q[k]
    return verts, out
