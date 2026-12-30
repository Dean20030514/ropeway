# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 114 acceptance on real figures: the FBX files for Unity and Unreal of the figures of packages from Daz
Studio (test_engine_synth.py: the same on generated ones, with what must stay as it was).

Run: cargo xtask blender-run --version all tests/blender/check_engine.py -- --packages <folder>[+<update>...][;<folder>...]
     [--out <folder for the files>] [--animate 6]
Each package (with the updates after it: a top-up brings the sliders) is imported, and its figures with an armature are exported with their ARKit names and correctives, and compared with the figure
in Blender (`_engine.check_file`): at rest, each shape, 20 random poses within the bones' limits, the values of the JSON
file; then a walk through random poses, frame by frame (`check_animation`). Recorded: seconds, sizes, the report.
"""

import importlib
import math
import os
import random
import sys
import tempfile
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402


def parts_of(rig, measure):
    """{mesh of the file: [the objects it is made of]}: what the armature deforms, geografts with their figure's mesh"""
    members = [o for o in measure.members(rig) if o.data.polygons and o.visible_get() and not o.hide_render]
    out = {}
    for o in members:
        top = o
        while top.get("dbb_graft_target") in members:
            top = top["dbb_graft_target"]
        out.setdefault(top.name, []).insert(0 if o is top else len(out.get(top.name, ())), o)
    return out


def main():
    args = _ext.script_args()
    frames = int(args.get("animate", 6))
    checks, info = {}, {}
    out = os.path.abspath(args.get("out") or tempfile.mkdtemp(prefix="dbb-engine-"))
    os.makedirs(out, exist_ok=True)
    for folders in args["packages"].split(";"):
        folder, *updates = folders.split("+")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        engine = importlib.import_module(_ext.MODULE + ".engine")
        measure = importlib.import_module(_ext.MODULE + ".measure")
        name = "-".join(os.path.normpath(folder).split(os.sep)[-2:])
        report = importer.import_package(os.path.abspath(folder), bpy.context)
        for update in updates:
            importer.import_package(os.path.abspath(update), bpy.context)
        for rig_name in sorted(set(report["armatures"].values())):
            rig = bpy.data.objects[rig_name]
            rig.name = f"{name} {rig.name}"
            parts = parts_of(rig, measure)
            rng = random.Random(114)
            own = [pb for pb in rig.pose.bones if "dbb_center" in pb.bone]

            def poser(_i, share=0.6):
                for pb in own:
                    c = pb.constraints.get(importer.LIMITS_CONSTRAINT)
                    ends = [(getattr(c, f"min_{a}"), getattr(c, f"max_{a}")) if c is not None and getattr(
                        c, f"use_limit_{a}") else (math.radians(-20), math.radians(20)) for a in "xyz"]
                    pb.rotation_euler = [share * rng.uniform(max(lo, -2.0), min(hi, 2.0)) for lo, hi in ends]

            for target in ("UNITY", "UNREAL"):
                r, file, data = E.check_file(engine, importer, rig, parts, target, {}, out, checks, info, poser)
                tag = f"{rig.name} {target}"
                info[tag] = dict(r, bytes=[os.path.getsize(r["path"]), os.path.getsize(r["correctives"])],
                                 controls=len(data["controls"]), bones_read=len(data["bones"]))
            if frames:
                scene = bpy.context.scene
                scene.frame_start, scene.frame_end = 1, frames
                names = list(importer.arkit_layer(rig)["names"])[:3]
                for f in (1, frames):
                    poser(0)
                    for pb in own:
                        pb.keyframe_insert("rotation_euler", frame=f)
                    for n in names:
                        rig[n] = rng.uniform(0.0, 1.0)
                        rig.keyframe_insert(importer.prop_path(n), frame=f)
                scene.frame_set(1)
                t = time.perf_counter()
                E.check_animation(engine, importer, rig, parts, "UNITY", out, checks, info)
                info[f"{rig.name} animation, export and check, s"] = round(time.perf_counter() - t, 1)
    _ext.finish(args, checks, info, os.path.join(out, f"check-engine-{bpy.app.version_string}.json"))


main()
