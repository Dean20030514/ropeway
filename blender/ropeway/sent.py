# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What Daz Studio last sent of a figure's shape, kept in the .blend (root plan item 83), so that what the user did to
the figure since can be told from it:

- on the mesh, REST: the rest shape as Daz has it. Sculpted on the Basis, the mesh differs from it by the sculpt;
- in the entries of obj["dbb_morphs"], "sent": a checksum of the morph's deltas (importer.put_shape_key);
- on the armature, SCALES: the figure's scale and the scales of its bones, as Daz's shape gives them (a character's
  proportions; those that shape sliders drive are on helper bones and left out, importer.apply_user_channels);
- on a mesh with an HD shape whose rest shape changed since, HD_REST: the one the HD shape came with (bake.py measures
  sculpted detail there).

Figures from before that have none of it: resend.py reads it from the package they came from.
"""

import json
import zlib

import numpy as np

from .dbb_format import arrays

REST = "dbb_rest"  # on a mesh: float32 x, y, z of every vertex (Blender metres), as bytes
HD_REST = "dbb_rest_hd"
SCALES = "dbb_sent_scales"  # on an armature: JSON {"figure": [x, y, z], "bones": {name: [x, y, z]}}, 1 left out


def put_rest(me, points):
    """Note `points` (flat Blender coordinates) as the rest shape of the mesh `me` in Daz Studio."""
    if REST in me:  # bytes written over bytes end at their first zero (Blender 5.2.6, 5.3.1)
        del me[REST]
    me[REST] = np.asarray(points, dtype=np.float32).tobytes()


def change_rest(obj, points, was):
    """put_rest for a mesh whose rest shape in Daz Studio was `was` until now."""
    if HD_REST not in obj.data and any(m.type == "MULTIRES" for m in obj.modifiers):
        obj.data[HD_REST] = np.asarray(was, dtype=np.float32).tobytes()
    put_rest(obj.data, points)


def rest(me, key=REST):
    """The rest shape noted on `me` (flat float32 array), or None when there is none for its vertices. `key` HD_REST:
    the one its HD shape came with, when it changed since."""
    raw = me.get(key)
    if not isinstance(raw, bytes) or len(raw) != 12 * len(me.vertices):
        return None
    return np.frombuffer(raw, dtype=np.float32)


def deltas_of(count, morph):
    """The deltas of a Morph record as a flat float32 array over all `count` vertices (Blender metres)."""
    return np.frombuffer(arrays.key_coordinates(np.zeros(3 * count), morph["deltas"]), dtype=np.float32)


def checksum(count, morph):
    """A checksum of the deltas of a Morph record of a mesh with `count` vertices."""
    return f"{zlib.crc32(deltas_of(count, morph)):08x}"


def put_scales(rig, figure, bones):
    """Note the scale of the figure (3 numbers) and of its bones (name -> 3 numbers; those not at 1)."""
    rig[SCALES] = json.dumps({"figure": [float(v) for v in figure],
                              "bones": {n: [float(v) for v in s] for n, s in bones.items()
                                        if max(abs(v - 1.0) for v in s) > 1e-7}}, separators=(",", ":"))


def scales(rig):
    """What put_scales noted on `rig` ({"figure", "bones"}), or None."""
    raw = rig.get(SCALES)
    return json.loads(raw) if raw else None
