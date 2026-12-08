# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The array file of an Object: its large arrays in binary (format/SPEC.md "Array files"; plan item 15.3).

`objects/<id>.bin` sits next to `objects/<id>.json`. In the JSON file each array listed in FIELDS holds a Block
(`{"offset": bytes into the array file, "count": items}`); readers put the array back in its place, so everything
after reading sees the Object record the tables describe. Little-endian, no header:

- Mesh.vertices: count x 3 float64.
- Mesh.faces: count uint32 corner counts, then every corner's vertex index (uint32), face after face.
- Mesh.face_group_indices, Mesh.face_materials: count uint32.
- UVSet.coords: count x 2 float32.
- UVSet.face_indices: every corner's coordinate index (uint32), face after face; count is the number of faces, and
  Mesh.faces gives each face's corners.
- Skin.weights, each bone: count uint32 vertex indices, then count float32 weights.
- Morph.deltas: count uint32 vertex indices, then count x 3 float32 offsets.
"""

import array
import sys
from itertools import accumulate, chain

from . import schema

SUFFIX = ".bin"
ALIGN = 4  # every Block starts at a multiple of 4 bytes; Mesh.vertices (float64) at a multiple of 8
FIELDS = ("Mesh.vertices", "Mesh.faces", "Mesh.face_group_indices", "Mesh.face_materials", "UVSet.coords",
          "UVSet.face_indices", "Skin.weights", "Morph.deltas")

for _code, _size in (("I", 4), ("f", 4), ("d", 8)):
    if array.array(_code).itemsize != _size:  # pragma: no cover - every platform Blender runs on
        raise ImportError(f"array type {_code!r} is not {_size} bytes here")


def file_name(object_id):
    return f"objects/{object_id}{SUFFIX}"


def _le(a):
    if sys.byteorder != "little":
        a = array.array(a.typecode, a)
        a.byteswap()
    return a


class _Writer:
    def __init__(self):
        self.parts = []
        self.size = 0

    def block(self, count, *arrays):
        if arrays and arrays[0].typecode == "d" and self.size % 8:
            self.parts.append(bytes(8 - self.size % 8))
            self.size += 8 - self.size % 8
        offset = self.size
        for a in arrays:
            b = _le(a).tobytes()
            self.parts.append(b)
            self.size += len(b)
        return {"offset": offset, "count": count}


def encode(obj):
    """(record, bytes): a copy of the Object `obj` with its FIELDS as Blocks, and its array file. `obj` must be valid
    (write_package validates first): indices fit uint32, numbers are finite."""
    w = _Writer()
    rec = dict(obj)
    mesh = rec["mesh"] = dict(obj["mesh"])
    verts = mesh["vertices"]
    mesh["vertices"] = w.block(len(verts), array.array("d", chain.from_iterable(verts)))
    faces = mesh["faces"]
    mesh["faces"] = w.block(len(faces), array.array("I", map(len, faces)), array.array("I", chain.from_iterable(faces)))
    for name in ("face_group_indices", "face_materials"):
        mesh[name] = w.block(len(mesh[name]), array.array("I", mesh[name]))
    sets = []
    for uv in mesh["uv_sets"]:
        uv = dict(uv)
        uv["coords"] = w.block(len(uv["coords"]), array.array("f", chain.from_iterable(uv["coords"])))
        uv["face_indices"] = w.block(len(uv["face_indices"]), array.array("I", chain.from_iterable(uv["face_indices"])))
        sets.append(uv)
    mesh["uv_sets"] = sets
    if isinstance(obj.get("skin"), dict):
        skin = rec["skin"] = dict(obj["skin"])
        skin["weights"] = {
            bone: w.block(len(ws), array.array("I", (i for i, _ in ws)), array.array("f", (x for _, x in ws)))
            for bone, ws in obj["skin"]["weights"].items()
        }
    morphs = []
    for m in obj["morphs"]:
        m = dict(m)
        d = m["deltas"]
        m["deltas"] = w.block(len(d), array.array("I", (x[0] for x in d)),
                              array.array("f", chain.from_iterable(x[1:] for x in d)))
        morphs.append(m)
    rec["morphs"] = morphs
    return rec, b"".join(w.parts)


class _Reader:
    def __init__(self, data, path, errors, strict):
        self.data = memoryview(data)
        self.path = path
        self.errors = errors
        self.strict = strict

    def block(self, value, where, item_bytes, align=ALIGN):
        """(offset, count) of a valid Block whose `count` items of `item_bytes` (a number, or a function of the count
        giving the bytes) lie inside the file, else None with the problem in errors."""
        path = f"{self.path}.{where}"
        if not isinstance(value, dict):
            what = "an array" if isinstance(value, list) else type(value).__name__
            self.errors.append(f"{path}: expected a Block (the array lives in the array file), found {what}")
            return None
        before = len(self.errors)
        schema.check_record(value, "Block", path, self.errors, self.strict)
        if len(self.errors) > before:
            return None
        offset, count = value["offset"], value["count"]
        if offset < 0 or count < 0:
            self.errors.append(f"{path}: offset and count must not be negative")
            return None
        if offset % align:
            self.errors.append(f"{path}: offset {offset} is not a multiple of {align}")
            return None
        size = item_bytes(count) if callable(item_bytes) else item_bytes * count
        if offset + size > len(self.data):
            self.errors.append(f"{path}: {size} bytes at {offset} run past the end of the array file "
                               f"({len(self.data)} bytes)")
            return None
        return offset, count

    def take(self, offset, typecode, n):
        a = array.array(typecode)
        a.frombytes(self.data[offset:offset + n * a.itemsize])
        return _le(a)


def _rows(flat, size):
    it = iter(flat)
    return list(map(list, zip(*[it] * size)))


def _split(flat, ends):
    starts = chain((0,), ends)
    return list(map(flat.__getitem__, map(slice, starts, ends)))


def decode(rec, data, path, errors, strict=False):
    """Put the arrays of `data` (the array file) in place of the Blocks of `rec` (an Object read from its JSON file),
    in place. A Block that cannot be read is left as it is, with the problem in `errors` (validation then reports the
    field's type too). Records of the wrong shape are left to validation."""
    r = _Reader(data, path, errors, strict)
    mesh = rec.get("mesh")
    ends = None
    if isinstance(mesh, dict):
        if "vertices" in mesh:
            b = r.block(mesh["vertices"], "mesh.vertices", 24, align=8)
            if b:
                mesh["vertices"] = _rows(r.take(b[0], "d", 3 * b[1]), 3)
        if "faces" in mesh:
            b = r.block(mesh["faces"], "mesh.faces", 4)
            if b:
                sizes = r.take(b[0], "I", b[1])
                corners = sum(sizes)
                if r.block(mesh["faces"], "mesh.faces", lambda n: 4 * (n + corners)):
                    ends = list(accumulate(sizes))
                    mesh["faces"] = _split(r.take(b[0] + 4 * b[1], "I", corners).tolist(), ends)
        for name in ("face_group_indices", "face_materials"):
            if name in mesh:
                b = r.block(mesh[name], f"mesh.{name}", 4)
                if b:
                    mesh[name] = r.take(b[0], "I", b[1]).tolist()
        sets = mesh.get("uv_sets")
        for k, uv in enumerate(sets if isinstance(sets, list) else ()):
            if not isinstance(uv, dict):
                continue
            where = f"mesh.uv_sets[{k}]"
            if "coords" in uv:
                b = r.block(uv["coords"], f"{where}.coords", 8)
                if b:
                    uv["coords"] = _rows(r.take(b[0], "f", 2 * b[1]), 2)
            if "face_indices" in uv:
                if ends is None:
                    errors.append(f"{path}.{where}.face_indices: cannot be read without mesh.faces")
                    continue
                b = r.block(uv["face_indices"], f"{where}.face_indices", lambda _count: 4 * (ends[-1] if ends else 0))
                if not b:
                    continue
                if b[1] != len(ends):
                    errors.append(f"{path}.{where}.face_indices: count {b[1]}, but mesh.faces has {len(ends)} faces")
                    continue
                uv["face_indices"] = _split(r.take(b[0], "I", ends[-1] if ends else 0).tolist(), ends)
    skin = rec.get("skin")
    weights = skin.get("weights") if isinstance(skin, dict) else None
    if isinstance(weights, dict):
        for bone, value in weights.items():
            b = r.block(value, f"skin.weights[{bone!r}]", 8)
            if b:
                weights[bone] = list(map(list, zip(r.take(b[0], "I", b[1]), r.take(b[0] + 4 * b[1], "f", b[1]))))
    morphs = rec.get("morphs")
    for k, m in enumerate(morphs if isinstance(morphs, list) else ()):
        if isinstance(m, dict) and "deltas" in m:
            b = r.block(m["deltas"], f"morphs[{k}].deltas", 16)
            if b:
                it = iter(r.take(b[0] + 4 * b[1], "f", 3 * b[1]))
                m["deltas"] = list(map(list, zip(r.take(b[0], "I", b[1]), it, it, it)))
    return rec
