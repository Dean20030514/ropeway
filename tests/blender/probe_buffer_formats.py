# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Probe (plan item 36): which buffer formats foreach_get/foreach_set copy whole for the properties the extension
reads and writes, and how much slower the others are.

Run: cargo xtask blender-run --version all tests/blender/probe_buffer_formats.py [-- --out <file with {version}>]
Builds a 500 x 500 grid (250,000 faces, 1,000,000 corners) with a UV map, a shape key and INT, FLOAT and FLOAT_VECTOR
attributes, then for each property times foreach_get (and foreach_set where it is writable) with 32-bit buffers of
every format letter (array 'i'/'I'/'f'/'d', numpy intc, uintc, int32, int64, float32), the fastest of 3. Every buffer
must read back the same values. The RNA type and subtype of each property and each buffer's format go in the result.
"""

import os
import sys
import time
from array import array

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

GRID = 500
RUNS = 3

INTS = {"array i": lambda n: array("i", bytes(4 * n)), "array I": lambda n: array("I", bytes(4 * n)),
        "np.intc": lambda n: np.zeros(n, np.intc), "np.uintc": lambda n: np.zeros(n, np.uintc),
        "np.int32": lambda n: np.zeros(n, np.int32), "np.int64": lambda n: np.zeros(n, np.int64)}
FLOATS = {"array f": lambda n: array("f", bytes(4 * n)), "np.float32": lambda n: np.zeros(n, np.float32),
          "array d": lambda n: array("d", bytes(8 * n))}


def build():
    me = bpy.data.meshes.new("probe")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=GRID, y_segments=GRID, size=1.0)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("probe", me)
    bpy.context.scene.collection.objects.link(obj)
    me.uv_layers.new(name="UV")
    me.calc_loop_triangles()
    obj.shape_key_add(name="Basis")
    kb = obj.shape_key_add(name="Key")
    me.attributes.new("int_face", "INT", "FACE")
    me.attributes.new("float_point", "FLOAT", "POINT")
    me.attributes.new("vector_point", "FLOAT_VECTOR", "POINT")
    nf, nv = len(me.polygons), len(me.vertices)  # values that differ from item to item
    me.polygons.foreach_set("material_index", array("I", (np.arange(nf) % 3).astype(np.uintc).tobytes()))
    me.attributes["int_face"].data.foreach_set("value", array("i", np.arange(nf, dtype=np.intc).tobytes()))
    me.attributes["float_point"].data.foreach_set("value", np.arange(nv, dtype=np.float32) * 0.25)
    me.attributes["vector_point"].data.foreach_set("vector", np.arange(3 * nv, dtype=np.float32) * 0.125)
    return me, kb


def fastest(fn):
    best = None
    for _ in range(RUNS):
        t = time.perf_counter()
        fn()
        dt = time.perf_counter() - t
        best = dt if best is None or dt < best else best
    return round(best * 1000, 3)


def probe(name, seq, attr, width):
    rna = seq[0].bl_rna
    prop = rna.properties[attr]
    n = width * len(seq)
    kinds = INTS if prop.type in ("INT", "ENUM", "BOOLEAN") else FLOATS
    out = {"struct": rna.identifier, "type": prop.type, "subtype": prop.subtype, "readonly": prop.is_readonly,
           "items": n, "buffers": {}}
    reference = None
    for label, make in kinds.items():
        buf = make(n)
        row = {"format": memoryview(buf).format, "get_ms": fastest(lambda: seq.foreach_get(attr, buf))}
        got = np.asarray(buf, dtype=np.float64)
        reference = got if reference is None else reference
        row["same_get"] = bool(np.array_equal(got, reference))
        if not prop.is_readonly:
            # other values than the ones there (offsets stay as they are: changing them breaks the faces)
            want = reference if attr == "loop_start" else reference[::-1] if kinds is INTS else reference * 0.5
            src = array(buf.typecode, want.astype(np.dtype(buf.typecode)).tobytes()) if isinstance(buf, array) \
                else want.astype(buf.dtype)
            row["set_ms"] = fastest(lambda: seq.foreach_set(attr, src))
            back = make(n)
            seq.foreach_get(attr, back)
            row["same_set"] = bool(np.array_equal(np.asarray(back, dtype=np.float64), want))
            seq.foreach_set(attr, array("i" if kinds is INTS else "f", reference.astype(
                np.intc if kinds is INTS else np.float32).tobytes()))
        out["buffers"][label] = row
    return name, out


def main():
    args = _ext.script_args()
    me, kb = build()
    cases = [("MeshVertex.co", me.vertices, "co", 3), ("MeshEdge.vertices", me.edges, "vertices", 2),
             ("MeshLoop.vertex_index", me.loops, "vertex_index", 1),
             ("MeshPolygon.loop_start", me.polygons, "loop_start", 1),
             ("MeshPolygon.loop_total", me.polygons, "loop_total", 1),
             ("MeshPolygon.material_index", me.polygons, "material_index", 1),
             ("MeshPolygon.area", me.polygons, "area", 1),
             ("MeshLoopTriangle.vertices", me.loop_triangles, "vertices", 3),
             ("MeshUVLoop.vector", me.uv_layers["UV"].uv, "vector", 2),
             ("ShapeKeyPoint.co", getattr(kb, "points", None) or kb.data, "co", 3),
             ("IntAttributeValue.value", me.attributes["int_face"].data, "value", 1),
             ("FloatAttributeValue.value", me.attributes["float_point"].data, "value", 1),
             ("FloatVectorAttributeValue.vector", me.attributes["vector_point"].data, "vector", 3)]
    info = {"version": bpy.app.version_string, "grid": GRID, "properties": dict(probe(*c) for c in cases)}
    checks = {f"{k} {b}": r["same_get"] and r.get("same_set", True)
              for k, p in info["properties"].items() for b, r in p["buffers"].items()}
    also = [args["out"].format(version=".".join(map(str, bpy.app.version)))] if args.get("out") else []
    _ext.finish(args, checks, info, *also)


main()
