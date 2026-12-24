# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Edits a user might make to an imported Genesis 9 before sending it back to Daz, and what Daz must then show.

Shared by tests/blender/export_g9_to_daz.py (plan item 4) and tests/blender/link_roundtrip.py (plan item 7).
"""

import math

import bpy
from mathutils import Quaternion

from dbb_format import axes


def daz_from_blender(co):
    """Blender metres, Z up -> Daz cm, Y up (written out here, not taken from dbb_format.axes)."""
    return (co[0] * 100.0, co[2] * 100.0, -co[1] * 100.0)


def sculpt(mesh, key_name):
    """A belly bulge on a new shape key: forward (Daz +Z), a little up and outwards. Returns {vertex: delta cm}."""
    kb = mesh.shape_key_add(name=key_name, from_mix=False)
    points = getattr(kb, "points", None) or kb.data
    expected = {}
    for i, p in enumerate(points):
        x, y, z = daz_from_blender(p.co)
        if not (95.0 <= y <= 125.0 and z > 3.0 and abs(x) < 15.0):
            continue
        w = math.sin(math.pi * (y - 95.0) / 30.0) ** 2 * (1.0 - abs(x) / 15.0)
        d = (0.2 * w * (1.0 if x >= 0 else -1.0), 0.3 * w, 1.2 * w)  # cm, Daz axes
        if max(abs(c) for c in d) < 1e-3:
            continue
        p.co.x += d[0] / 100.0
        p.co.y -= d[2] / 100.0
        p.co.z += d[1] / 100.0
        expected[i] = d
    kb.value = 0.8
    return kb, expected


def halve_rotation(pb):
    """What a user might do: turn the bone halfway back to rest, in quaternion mode."""
    q = pb.matrix_basis.to_quaternion()
    loc = pb.matrix_basis.to_translation()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q, 0.5)
    pb.location = loc


def figure_bones(arm):
    return [b for b in arm.data.bones if "dbb_rotation_order" in b and "dbb_follower" not in b]


def posed_bones(arm):
    """Bone -> rest-to-posed matrix (figure space, Daz cm) and posed head (Daz cm)."""
    bpy.context.view_layer.update()
    out = {}
    for bone in figure_bones(arm):
        pb = arm.pose.bones[bone.name]
        moved = pb.matrix @ bone.matrix_local.inverted()
        out[bone.name] = {
            "W": axes.matrix_to_daz([[float(moved[i][j]) for j in range(4)] for i in range(4)]),
            "head": list(daz_from_blender(pb.head)),
        }
    return out
