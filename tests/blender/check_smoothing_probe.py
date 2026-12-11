# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.
"""Plan item 20 probe, Blender side: reads a run of tests/daz/probe_smoothing.dsa and records, for the G9 Base Shirt
and G9 Base Shorts at rest and in pose3, how many vertices lie more than 0.1 cm inside the body (as
check_clothing_g9.py counts them) in each recorded state: as loaded (Interactive Update off), Interactive Update on,
smoothing off, smoothing on with Interactive Update on; and whether the two packages (as loaded, Interactive Update
flipped) carry different garment shapes. Records only; nothing is checked. Writes smoothing-probe.json into the run.
Run: python -I tools/blender_run.py --version 5.3 tests/blender/check_smoothing_probe.py -- --run work/daz-runs/<run>
"""

import json
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

_ext.install()
from _checks import chunk  # noqa: E402
from dbb_format import package  # noqa: E402

POKE_CM = 0.1  # as check_clothing_g9.py (which runs when imported)


def inside_share(tree, points):
    """(share, count) of points more than POKE_CM inside the body: behind the nearest body face."""
    count = 0
    for p in points:
        loc, normal, _, dist = tree.find_nearest(Vector(p))
        if loc is not None and dist > POKE_CM and (Vector(p) - loc).dot(normal) < 0:
            count += 1
    return count / len(points), count


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    pkgs = {k: package.read_package(os.path.join(run, "pkg-pose3-" + k)) for k in ("loaded", "flipped")}
    recs = {k: {o["id"]: o for o in p.object_list()} for k, p in pkgs.items()}
    faces = recs["loaded"]["Genesis9"]["mesh"]["faces"]
    info = {"inside": {}, "package_moves": {}}
    for state, s in truth["states"].items():
        tree = BVHTree.FromPolygons([Vector(v) for v in chunk(s["Genesis9"])], faces)
        info["inside"][state] = {k: list(inside_share(tree, chunk(v))) for k, v in s.items() if k != "Genesis9"}
    for oid in ("G9BaseShirt", "EssentialShortsG9"):
        a = recs["loaded"][oid]["mesh"]["vertices"]
        b = recs["flipped"][oid]["mesh"]["vertices"]
        info["package_moves"][oid] = max(((x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2 + (x[2] - y[2]) ** 2) ** 0.5
                                         for x, y in zip(a, b))
    shots = ("off_a", "off_b", "on_iu_off", "on_iu_on", "on_iu_off_again")
    if all(os.path.exists(os.path.join(run, f"render-{s}.png")) for s in shots):
        pix = {}
        for s in shots:
            img = bpy.data.images.load(os.path.join(run, f"render-{s}.png"))
            px = [0.0] * (len(img.pixels))
            img.pixels.foreach_get(px)
            pix[s] = px
        info["renders"] = {}
        for a, b in (("off_a", "off_b"), ("off_a", "on_iu_off"), ("off_a", "on_iu_on"), ("on_iu_off", "on_iu_on"),
                     ("on_iu_off", "on_iu_off_again")):
            d = [abs(x - y) for i, (x, y) in enumerate(zip(pix[a], pix[b])) if i % 4 != 3]
            info["renders"][f"{a}_vs_{b}"] = {"mean": sum(d) / len(d), "over_0.1": sum(1 for x in d if x > 0.1)}
    print("SMOOTHING " + json.dumps(info))
    _ext.finish(args, {"recorded": True}, info, os.path.join(run, "smoothing-probe.json"))


main()
