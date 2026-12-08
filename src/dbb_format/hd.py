# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The binary file of an HD record: a subdivided shape (format/SPEC.md "HD shapes"; plan item 8.3).

Layout, little-endian, no header: `vertex_count` x 3 float32 coordinates (Daz cm, Y up, object space), in Daz Studio's
order of the subdivided mesh (`subd.py`).
"""

import array
import math
import os
import sys

from . import axes, subd

HD_DIR = "hd"


class HDError(Exception):
    pass


def file_name(object_id):
    return f"{HD_DIR}/{object_id}.bin"


def file_size(vertex_count):
    return 12 * vertex_count


def vertex_count(mesh, level):
    """Points of `mesh` (a Mesh record) after `level` Catmull-Clark steps; raises subd.SubdError unless all quads."""
    faces = mesh["faces"]
    _, _, ne = subd.base_edges(faces)
    return subd.counts(mesh["vertex_count"], len(faces), ne, level)[0]


def _le(a):
    if sys.byteorder != "little":
        a = array.array(a.typecode, a)
        a.byteswap()
    return a


def pack(points):
    """Bytes of the file from flat coordinates (x, y, z, x, ...)."""
    p = array.array("f", points)
    if len(p) % 3:
        raise HDError(f"{len(p)} coordinates is not a whole number of points")
    return _le(p).tobytes()


def unpack(data, count):
    """Flat 'f' array of the points from the file's bytes."""
    if len(data) != file_size(count):
        raise HDError(f"{len(data)} bytes, expected {file_size(count)} for {count} points")
    a = array.array("f")
    a.frombytes(data)
    return _le(a)


def write(folder, record, points):
    path = os.path.join(folder, *record["file"].split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(pack(points))
    return path


def to_blender(points, perm):
    """Flat 'f' array of the points in Blender space (metres, Z up) and in Blender's order (perm from
    subd.blender_order(): Daz index -> Blender index)."""
    if len(points) != 3 * len(perm):
        raise HDError(f"{len(points) // 3} points for an order of {len(perm)}")
    s = axes.DAZ_TO_BLENDER_SCALE
    out = array.array("f", bytes(4 * len(points)))
    xs, ys, zs = points[0::3], points[1::3], points[2::3]
    for d, b in enumerate(perm):
        b *= 3
        out[b] = xs[d] * s
        out[b + 1] = -zs[d] * s
        out[b + 2] = ys[d] * s
    return out


def read(folder, obj):
    """Flat 'f' array of an Object's HD points, checked against its record."""
    rec = obj["hd"]
    path = os.path.join(folder, *rec["file"].split("/"))
    with open(path, "rb") as f:
        points = unpack(f.read(), rec["vertex_count"])
    if not all(map(math.isfinite, points)):
        raise HDError(f"{rec['file']}: a coordinate is not finite")
    return points
