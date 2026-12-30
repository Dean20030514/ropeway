# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 138: a surface's Smooth and Angle leave the same edges hard in Blender as in Daz Studio.

Run: cargo xtask blender-run --version all tests/blender/test_hard_edges_synth.py [-- --run work/daz-runs/<time>-Angles]
Imports a box and a cylinder of 12 sides made here, with the angles Daz Studio gives them, with others and with Smooth off:
as many different corner normals as Daz Studio 6.26 made for the same meshes (tests/daz/probe_surface_angles.dsa); with SubD
nothing is marked. With --run also every mesh that probe measured, Genesis 9 at base resolution among them: where Daz
Studio's corners share a normal, Blender's do, and nowhere else.
"""

import collections
import json
import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

BOX = ([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [0, 0, 10], [10, 0, 10], [10, 10, 10], [0, 10, 10]],
       [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [2, 3, 7, 6], [1, 2, 6, 5], [3, 0, 4, 7]], [0] * 6)
# mesh, (smooth, angle) of its surfaces, the normals Daz Studio made for it: run 20261229-205511-Angles
MEASURED = [("box", [(True, 89.9)], 24), ("box", [(True, 90.0)], 24), ("box", [(True, 90.1)], 8),
            ("box", [(False, 90.1)], 24),  # 6 there, one per face: the corners of a flat face share it
            ("cylinder", [(True, 89.9), (True, 89.9)], 50), ("cylinder", [(True, 29.0), (True, 89.9)], 74),
            ("cylinder", [(True, 180.0), (True, 89.9)], 50), ("cylinder", [(True, 89.9), (True, 180.0)], 50)]


def cylinder(n=12):
    points, faces, surfaces = [], [], []
    for i in range(n):
        t = 2 * math.pi * i / n
        points += [[10 * math.cos(t), 0, 10 * math.sin(t)], [10 * math.cos(t), 20, 10 * math.sin(t)]]
    points += [[0, 0, 0], [0, 20, 0]]
    for i in range(n):
        a, b = 2 * i, 2 * ((i + 1) % n)
        faces += [[a, a + 1, b + 1, b], [2 * n, a, b], [2 * n + 1, b + 1, a + 1]]
        surfaces += [0, 1, 1]
    return points, faces, surfaces


def imported(tmp, mesh, settings, subd=0):
    """The Blender mesh of a prop with these points, faces and surfaces, and the import's seconds."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    points, faces, surfaces = mesh
    manifest, objects = synth.cube_figure_package()
    entry = next(e for e in manifest["objects"] if e["type"] == "prop")
    rec = objects[entry["id"]]
    prop = rec["materials"][0]
    rec["materials"] = [{**prop, "name": f"surface {i}", "properties": {
        **prop["properties"], "Smooth": {"value": smooth, "image": None}, "Angle": {"value": angle, "image": None}}}
        for i, (smooth, angle) in enumerate(settings)]
    rec["mesh"] = {"vertex_count": len(points), "vertices": points, "faces": faces, "face_groups": ["All"],
                   "face_group_indices": [0] * len(faces), "face_materials": surfaces, "uv_sets": [], "active_uv_set": None,
                   "subd_viewport_level": subd, "subd_render_level": subd}
    rec["source"]["vertex_count"], rec["parent"], rec["morphs"] = len(points), None, []
    manifest["objects"] = [entry]
    folder = os.path.join(tmp, "pkg")
    package.write_package(folder, manifest, {entry["id"]: rec})
    t = time.perf_counter()
    report = importer.import_package(folder, bpy.context)
    return bpy.data.objects[report["objects"][rec["id"]]["object"]].data, time.perf_counter() - t


def corners(me):
    """(vertex, its corner's normal) of every corner, in the faces' order."""
    at, n = np.empty(len(me.loops), dtype=np.int32), np.empty(3 * len(me.loops), dtype=np.float32)
    me.loops.foreach_get("vertex_index", at)
    me.corner_normals.foreach_get("vector", n)
    return at, n.reshape(-1, 3)


def different(at, n):
    """How many different normals the corners of each vertex have, summed."""
    seen = collections.defaultdict(list)
    for v, x in zip(at.tolist(), n):
        if not any(np.abs(x - y).max() < 1e-4 for y in seen[v]):
            seen[v].append(x)
    return sum(map(len, seen.values()))


def apart(me, groups):
    """How many corners have another normal than the others Daz Studio lets share one, and how many have the same normal as a
    corner of the same vertex that Daz Studio keeps apart although the faces look elsewhere."""
    at, n = corners(me)
    face = np.empty(3 * len(me.polygons), dtype=np.float32)
    me.polygons.foreach_get("normal", face)
    face, of = face.reshape(-1, 3), np.repeat(np.arange(len(me.polygons)), [p.loop_total for p in me.polygons])
    group = np.concatenate([np.array(g) for g in groups])
    by_vertex, split, joined = collections.defaultdict(list), 0, 0
    for i, v in enumerate(at.tolist()):
        for j in by_vertex[v]:
            close = np.abs(n[i] - n[j]).max() < 1e-4
            if group[i] == group[j]:
                split += not close
            else:
                joined += close and np.abs(face[of[i]] - face[of[j]]).max() > 1e-2
        by_vertex[v].append(i)
    return int(split), int(joined)


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    meshes = {"box": BOX, "cylinder": cylinder()}
    with tempfile.TemporaryDirectory() as tmp:
        for name, settings, want in MEASURED:
            me, _ = imported(tmp, meshes[name], settings)
            got = different(*corners(me))
            key = f"{name} {settings}"
            info[key] = [got, want]
            checks[key] = bool(got == want)
        smooth, _ = imported(tmp, meshes["box"], [(True, 89.9)], subd=1)
        checks["with_subd_nothing_is_marked"] = "sharp_edge" not in smooth.attributes and \
            different(*corners(smooth)) == 8
        round_, _ = imported(tmp, meshes["box"], [(True, 90.1)])
        checks["nothing_marked_makes_no_attribute"] = "sharp_edge" not in round_.attributes
        if args.get("run"):
            with open(os.path.join(args["run"], "meshes.json"), encoding="utf-8") as f:
                measured = json.load(f)
            for name, m in measured.items():
                if name == "genesis9_subd":
                    continue
                points = m["points"]
                me, seconds = imported(tmp, (points, m["faces"], m["surfaces"]),
                                       [(s["smooth"], s["angle"]) for s in m["materials"]])
                r = info[f"daz {name}"] = {"seconds": round(seconds, 2)}
                if m.get("cached"):
                    r["split"], r["joined"] = apart(me, m["cached"]["groups"])
                    checks[f"daz {name}"] = r["split"] == r["joined"] == 0
                elif name != "hinge_30_angle_30.00":  # at just the angle Daz Studio's last digit decides
                    got = different(*corners(me))
                    r["normals"] = [got, m["cached_normals"]]
                    checks[f"daz {name}"] = got == m["cached_normals"]
    _ext.finish(args, checks, info)


main()
