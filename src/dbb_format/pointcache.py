# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The PC2 file of a VertexCache record: an object's shape at every frame (format/SPEC.md "Vertex caches"; plan item
10.3).

Layout, little-endian: a 32-byte header (`POINTCACHE2` and a zero byte, int32 version 1, int32 vertex count, float32
start frame, float32 sampling 1.0, int32 frame count), then frame after frame `vertex_count` x 3 float32 coordinates in
Blender's frame (metres, Z up: Daz (x, y, z) cm is (x, -z, y) / 100) and in Daz's vertex order, so that Blender's Mesh
Cache modifier plays the file as it is.
"""

import array
import math
import os
import struct
import sys

from . import axes

CACHE_DIR = "cache"
MAGIC = b"POINTCACHE2\x00"
VERSION = 1
HEADER = struct.Struct("<12siiffi")


class CacheError(Exception):
    pass


def file_name(object_id):
    return f"{CACHE_DIR}/{object_id}.pc2"


def file_size(vertex_count, frame_count):
    return HEADER.size + 12 * vertex_count * frame_count


def _le(a):
    if sys.byteorder != "little":
        a = array.array(a.typecode, a)
        a.byteswap()
    return a


def header(vertex_count, frame_count, start_frame):
    return HEADER.pack(MAGIC, VERSION, vertex_count, float(start_frame), 1.0, frame_count)


def read_header(data):
    """(vertex_count, frame_count, start_frame, sampling) from the first bytes of a file; raises CacheError."""
    if len(data) < HEADER.size:
        raise CacheError(f"{len(data)} bytes, shorter than the {HEADER.size}-byte header")
    magic, version, n, start, sampling, frames = HEADER.unpack_from(data)
    if magic != MAGIC:
        raise CacheError("not a PC2 file (no POINTCACHE2 header)")
    if version != VERSION:
        raise CacheError(f"PC2 version {version}, expected {VERSION}")
    if n < 1 or frames < 1:
        raise CacheError(f"{n} vertices, {frames} frames")
    return n, frames, start, sampling


def pack(points, vertex_count, frame_count, start_frame):
    """Bytes of the file from flat Blender-frame coordinates, frame after frame (x, y, z, x, ...)."""
    p = array.array("f", points)
    if len(p) != 3 * vertex_count * frame_count:
        raise CacheError(f"{len(p)} coordinates for {vertex_count} vertices x {frame_count} frames")
    return header(vertex_count, frame_count, start_frame) + _le(p).tobytes()


def unpack(data, vertex_count, frame_count):
    """Flat 'f' array of the points (Blender frame) from the file's bytes, checked against the record's counts."""
    n, frames, _, _ = read_header(data)
    if (n, frames) != (vertex_count, frame_count):
        raise CacheError(f"the header has {n} vertices x {frames} frames, the record {vertex_count} x {frame_count}")
    if len(data) != file_size(vertex_count, frame_count):
        raise CacheError(f"{len(data)} bytes, expected {file_size(vertex_count, frame_count)}")
    a = array.array("f")
    a.frombytes(data[HEADER.size:])
    return _le(a)


def from_daz(points):
    """Flat 'f' array in Blender's frame from flat Daz-space points (cm, Y up)."""
    s = axes.DAZ_TO_BLENDER_SCALE
    out = array.array("f", bytes(4 * len(points)))
    out[0::3] = array.array("f", (x * s for x in points[0::3]))
    out[1::3] = array.array("f", (-z * s for z in points[2::3]))
    out[2::3] = array.array("f", (y * s for y in points[1::3]))
    return out


def to_daz(points):
    """Flat list of Daz-space points (cm, Y up) from flat Blender-frame points."""
    s = axes.BLENDER_TO_DAZ_SCALE
    out = [0.0] * len(points)
    out[0::3] = [x * s for x in points[0::3]]
    out[1::3] = [z * s for z in points[2::3]]
    out[2::3] = [-y * s for y in points[1::3]]
    return out


def write(folder, record, points, start_frame):
    """Writes the file of `record` (a VertexCache) from flat Blender-frame points; returns its path."""
    path = os.path.join(folder, *record["file"].split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(pack(points, record["vertex_count"], record["frame_count"], start_frame))
    return path


def check_file(path, record):
    """None when the file at `path` has the header and size `record` says, else what is wrong (reads 32 bytes)."""
    if not os.path.isfile(path):
        return f"{record['file']} is missing"
    with open(path, "rb") as f:
        head = f.read(HEADER.size)
    try:
        n, frames, _, _ = read_header(head)
    except CacheError as e:
        return f"{record['file']}: {e}"
    if (n, frames) != (record["vertex_count"], record["frame_count"]):
        return f"{record['file']}: the header has {n} vertices x {frames} frames, the record " \
               f"{record['vertex_count']} x {record['frame_count']}"
    want = file_size(n, frames)
    if os.path.getsize(path) != want:
        return f"{record['file']}: {os.path.getsize(path)} bytes, expected {want}"
    return None


def read(folder, obj):
    """Flat 'f' array (Blender frame) of an Object's cache, checked against its record."""
    rec = obj["cache"]
    path = os.path.join(folder, *rec["file"].split("/"))
    with open(path, "rb") as f:
        points = unpack(f.read(), rec["vertex_count"], rec["frame_count"])
    if not all(map(math.isfinite, points)):
        raise CacheError(f"{rec['file']}: a coordinate is not finite")
    return points
