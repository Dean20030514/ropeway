# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.0 probe, step 2 of 2: Daz's bone scaling shape controls (tests/daz/probe_shape_scale.dsa) on
Blender's import of the same Genesis 9.

Run: python -I tools/blender_run.py --version all tests/blender/check_shape_scale.py -- --run work/daz-runs/<run>
For each control: the pose bones get the scales Daz's formulas gave each bone, compensated for Blender's scale
inheritance (Blender bones inherit their parent's scale, 137 of Genesis 9's 138 Daz bones do not: own scale divided by
the parent's, exact for uniform scales), then the evaluated mesh is compared with Daz's, with dual-quaternion skinning
(as imported) and with linear blend skinning. Vertices are split by their bones: one bone, bones of one scale, bones of
different scales. Also times frame changes with every pose bone's location and scale driven by an animated property
(the cost 21.1's shape sliders would add on the bones). Writes shape-scale-<version>.json into the run folder; a probe:
no pass or fail beyond the rest pose matching Daz.
"""

import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, evaluated_vertices  # noqa: E402

TOL_CM = 1e-3


def errors(got, want):
    return [max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(got, want)]


def stats(errs, idx):
    e = sorted(errs[i] for i in idx)
    if not e:
        return {"vertices": 0}
    return {"vertices": len(e), "max": e[-1], "median": e[len(e) // 2], "p99": e[int(0.99 * (len(e) - 1))],
            "over_0.001": sum(x > TOL_CM for x in e), "over_0.01": sum(x > 0.01 for x in e),
            "over_0.1": sum(x > 0.1 for x in e)}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = {k: chunk(v) for k, v in json.load(f)["states"].items()}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    report = importer.import_package(os.path.join(run, "pkg-rest"), bpy.context)
    arm = bpy.data.objects[report["armatures"]["Genesis9"]]
    body = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
    mod = next(m for m in body.modifiers if m.type == "ARMATURE")
    checks, info = {}, {"blender": version, "import_warnings": report["warnings"],
                        "preserve_volume_as_imported": mod.use_deform_preserve_volume}

    rest = evaluated_vertices(body)
    info["rest_cm"] = max(errors(rest, truth["rest"]))
    checks["rest_matches_daz"] = info["rest_cm"] < TOL_CM

    # each vertex's deforming bones
    groups = {g.index: g.name for g in body.vertex_groups if g.name in arm.pose.bones}
    influences = [[groups[g.group] for g in v.groups if g.group in groups and g.weight > 0] for v in body.data.vertices]
    parents = {pb.name: (pb.parent.name if pb.parent else None) for pb in arm.pose.bones}
    saved = {pb.name: tuple(pb.scale) for pb in arm.pose.bones}

    for name, state in daz["states"].items():
        if name == "rest":
            continue
        scales = {b: v["general_scale"] for b, v in state["bones"].items()}
        per_axis = [b for b, v in state["bones"].items() if any(abs(s - 1) > 1e-9 for s in v["scale"])]
        for pb in arm.pose.bones:
            own = scales.get(pb.name, 1.0)
            par = scales.get(parents[pb.name], 1.0) if parents[pb.name] else 1.0
            pb.scale = (own / par,) * 3
        bpy.context.view_layer.update()
        res = {"label": state["label"], "scaled_bones": sum(abs(s - 1) > 1e-9 for s in scales.values()),
               "scale_range": [min(scales.values()), max(scales.values())], "per_axis_scaled": per_axis,
               "figure_scale": state["figure_scale"]}
        want = truth[name]
        single = [i for i, b in enumerate(influences) if len(b) == 1]
        same = [i for i, b in enumerate(influences) if len(b) > 1 and len({round(scales.get(x, 1.0), 9) for x in b}) == 1]
        mixed = [i for i, b in enumerate(influences) if len({round(scales.get(x, 1.0), 9) for x in b}) > 1]
        moved = [i for i, (a, b) in enumerate(zip(want, truth["rest"])) if max(abs(x - y) for x, y in zip(a, b)) > TOL_CM]
        res["daz_moved_vertices"] = len(moved)
        for skinning, dq in (("dual_quaternion", True), ("linear_blend", False)):
            mod.use_deform_preserve_volume = dq
            errs = errors(evaluated_vertices(body), want)
            res[skinning] = {"all": stats(errs, range(len(errs))), "one_bone": stats(errs, single),
                             "bones_of_one_scale": stats(errs, same), "bones_of_different_scales": stats(errs, mixed)}
        mod.use_deform_preserve_volume = info["preserve_volume_as_imported"]
        info[name] = res
        for pb in arm.pose.bones:
            pb.scale = saved[pb.name]
        bpy.context.view_layer.update()
        # negative control: without the compensation (each bone its own scale under Blender's inheritance)
        if name == "head_ctrl_ProportionHeadSize_scl":
            for pb in arm.pose.bones:
                pb.scale = (scales.get(pb.name, 1.0),) * 3
            bpy.context.view_layer.update()
            info[name]["without_compensation_max_cm"] = max(errors(evaluated_vertices(body), want))
            for pb in arm.pose.bones:
                pb.scale = saved[pb.name]
            bpy.context.view_layer.update()

    # frame rate with every pose bone's location and scale driven by one animated property
    scene = bpy.context.scene
    arm["dbb_probe_shape"] = 0.0
    arm.keyframe_insert('["dbb_probe_shape"]', frame=1)
    arm["dbb_probe_shape"] = 1.0
    arm.keyframe_insert('["dbb_probe_shape"]', frame=60)

    def fps():
        scene.frame_set(1)
        t = time.perf_counter()
        for f in range(1, 61):
            scene.frame_set(f)
        return 60 / (time.perf_counter() - t)

    info["fps_without_drivers"] = fps()
    drivers = 0
    for pb in arm.pose.bones:
        for path, expr in (("location", "0.01 * s"), ("scale", "1 + 0.01 * s")):
            for axis in range(3):
                fc = pb.driver_add(path, axis)
                fc.driver.type = "SCRIPTED"
                fc.driver.expression = expr
                var = fc.driver.variables.new()
                var.name = "s"
                var.targets[0].id = arm
                var.targets[0].data_path = '["dbb_probe_shape"]'
                drivers += 1
    info["driven_channels"] = drivers
    info["fps_with_drivers"] = fps()
    info["bones"] = len(arm.pose.bones)
    _ext.finish(args, checks, info, os.path.join(run, f"shape-scale-{version}.json"))


main()
