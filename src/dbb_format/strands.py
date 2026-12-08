# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The binary strand file of a Strands record (format/SPEC.md "Strands"; plan item 8.2).

Layout, little-endian, no header: `strand_count` uint32 point counts, `strand_count` uint32 material indices, then
`point_count` x 3 float32 coordinates (Daz cm, Y up), strand after strand, root first.
"""

import array
import math
import os
import sys

STRAND_DIR = "strands"
MIN_POINTS = 2


class StrandsError(Exception):
    pass


def file_name(object_id):
    return f"{STRAND_DIR}/{object_id}.bin"


def file_size(strand_count, point_count):
    return 8 * strand_count + 12 * point_count


def _le(a):
    if sys.byteorder != "little":
        a = array.array(a.typecode, a)
        a.byteswap()
    return a


def pack(counts, materials, points):
    """Bytes of the file: `counts` and `materials` per strand, `points` flat (x, y, z, x, ...)."""
    c, m, p = array.array("I", counts), array.array("I", materials), array.array("f", points)
    if len(c) != len(m) or len(p) != 3 * sum(c):
        raise StrandsError(f"{len(c)} counts, {len(m)} materials, {len(p)} coordinates for {sum(c)} points")
    return _le(c).tobytes() + _le(m).tobytes() + _le(p).tobytes()


def unpack(data, strand_count, point_count):
    """(counts, materials, points) arrays ('I', 'I', 'f' flat) from the file's bytes."""
    want = file_size(strand_count, point_count)
    if len(data) != want:
        raise StrandsError(f"{len(data)} bytes, expected {want} for {strand_count} strands, {point_count} points")
    s = 4 * strand_count
    out = []
    for code, lo, hi in (("I", 0, s), ("I", s, 2 * s), ("f", 2 * s, len(data))):
        a = array.array(code)
        a.frombytes(data[lo:hi])
        out.append(_le(a))
    return tuple(out)


def check(counts, materials, points, n_materials):
    """Problems with the file's contents (empty when fine)."""
    errors = []
    if counts and min(counts) < MIN_POINTS:
        errors.append(f"a strand has fewer than {MIN_POINTS} points")
    if sum(counts) * 3 != len(points):
        errors.append(f"point counts add up to {sum(counts)}, the file has {len(points) // 3} points")
    if materials and max(materials) >= n_materials:
        errors.append(f"a material index is out of range ({n_materials} materials)")
    if not all(map(math.isfinite, points)):
        errors.append("a coordinate is not finite")
    return errors


def write(folder, record, counts, materials, points):
    path = os.path.join(folder, *record["file"].split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(pack(counts, materials, points))
    return path


def read(folder, obj):
    """(counts, materials, points) of an Object's strands, checked against its record and materials."""
    rec = obj["strands"]
    path = os.path.join(folder, *rec["file"].split("/"))
    with open(path, "rb") as f:
        data = f.read()
    counts, materials, points = unpack(data, rec["strand_count"], rec["point_count"])
    errors = check(counts, materials, points, len(obj["materials"]))
    if errors:
        raise StrandsError(f"{rec['file']}: " + "; ".join(errors))
    return counts, materials, points
