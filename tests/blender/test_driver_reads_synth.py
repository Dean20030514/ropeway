# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A formula that turns a bone from a bone hanging below it (Genesis 8's metatarsals follow their toes), on generated
data (found in plan item 27).

Run: cargo xtask blender-run --version all tests/blender/test_driver_reads_synth.py
The cube figure (crates/dbb-synth) gets one more control: lower's Z rotation = 0.5 * upper's Z rotation, upper hanging
from lower (tip's own formula reads upper, above tip). Blender evaluates a driver variable that reads a bone's
transform after that bone's whole pose, so a parent it turns lags one evaluation; the importer makes that variable read
upper's own channel (importer.read_channels_below). Checks: the variable reads the channel, tip's driver still reads
the transform, Blender logs no dependency cycle, and after one evaluation (a change, a frame of keys) lower turns as
the formula says and its pose follows its channels. Negative control: the package imported as before (the variable
reads the transform, LOCAL_SPACE) makes Blender log the cycle.
"""

import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

LOWER_PER_UPPER = 0.5
TOL_DEG = 1e-4


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package()
    fig = objects["CubeFigure"]
    fig["controls"].append(synth._ctl("lower:ZRotate", "Lower Bend", 0.0, -180.0, 180.0, True, [
        {"op": "add", "source": {"bone": "upper", "channel": "rotation", "axis": "z"}, "scalar": LOWER_PER_UPPER,
         "addend": 0.0}], "/General/Transforms/Rotation"))
    fig["driven_channels"].append({"bone": "lower", "channel": "rotation", "axis": "z", "control": "lower:ZRotate"})

    def import_logged(manifest, objects):
        """Import the package; returns (its report, the dependency cycles Blender logged building its relations)."""
        with tempfile.TemporaryDirectory() as tmp:
            package.write_package(tmp, manifest, objects)
            log = os.path.join(tmp, "log.txt")
            sys.stdout.flush()
            sys.stderr.flush()
            saved = {fd: os.dup(fd) for fd in (1, 2)}
            with open(log, "wb") as fh:
                for fd in saved:  # Blender's depsgraph writes its warnings to the process's own output
                    os.dup2(fh.fileno(), fd)
                try:
                    rep = importer.import_package(tmp, bpy.context)
                    bpy.context.view_layer.update()
                finally:
                    for fd, keep in saved.items():
                        os.dup2(keep, fd)
                        os.close(keep)
            with open(log, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        return rep, [line.strip() for line in text.splitlines() if "Dependency cycle" in line]

    report, cycles = import_logged(manifest, objects)
    info["cycle_reports"] = cycles
    info["warnings"] = report["warnings"]
    info["drivers"] = report["objects"]["CubeFigure"]["drivers"]
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    bones = {b["name"]: b for b in fig["skeleton"]}
    pbs = arm.pose.bones
    lower, upper = pbs["lower"], pbs["upper"]
    li, ls = importer.channel_map(bones["lower"])["z"]
    ui, us = importer.channel_map(bones["upper"])["z"]
    fc = next(f for f in arm.animation_data.drivers
              if f.data_path == 'pose.bones["lower"].rotation_euler' and f.array_index == li)
    var = fc.driver.variables[0]
    tip_fc = next(f for f in arm.animation_data.drivers if f.data_path == 'pose.bones["tip"].rotation_euler')
    info["lower_variable"] = [var.type, var.targets[0].data_path]
    info["tip_variable"] = [tip_fc.driver.variables[0].type, tip_fc.driver.variables[0].targets[0].transform_space]
    checks["channel_reads_counted"] = info["drivers"].get("channel_reads") == 1
    checks["reads_upper_channel"] = (var.type, var.targets[0].data_path) == (
        "SINGLE_PROP", f'pose.bones["upper"].rotation_euler[{ui}]')
    checks["tip_driver_reads_transform"] = info["tip_variable"] == ["TRANSFORMS", "LOCAL_SPACE"]
    rest = arm.data.bones["lower"].matrix_local  # lower is a root bone

    def lag():  # degrees between lower's pose and the one its channels give
        d = (rest @ lower.matrix_basis).to_quaternion().rotation_difference(lower.matrix.to_quaternion())
        return math.degrees(2.0 * math.atan2(math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z), abs(d.w)))

    def follows(deg):  # lower's channel as the formula says, in Blender's sign
        return abs(lower.rotation_euler[li] - ls * math.radians(LOWER_PER_UPPER * deg)) < math.radians(TOL_DEG)

    rows = []
    for deg in (12.0, -9.0, 5.0):  # within upper's Z limits
        upper.rotation_euler[ui] = us * math.radians(deg)
        bpy.context.view_layer.update()
        rows.append({"upper_deg": deg, "lower_deg": round(math.degrees(lower.rotation_euler[li]), 6),
                     "lag_deg": lag(), "follows": follows(deg)})
    for f, deg in ((1, 0.0), (2, 10.0), (3, -14.0)):
        upper.rotation_euler[ui] = us * math.radians(deg)
        upper.keyframe_insert("rotation_euler", index=ui, frame=f)
    for f, deg in ((1, 0.0), (2, 10.0), (3, -14.0), (2, 10.0)):
        bpy.context.scene.frame_set(f)
        rows.append({"frame": f, "upper_deg": deg, "lag_deg": lag(), "follows": follows(deg)})
    info["in_time"] = rows
    checks["in_time"] = all(r["follows"] and r["lag_deg"] < TOL_DEG for r in rows)

    checks["no_cycle"] = not cycles

    # negative control: the same package imported as before (the variable reads the transform, LOCAL_SPACE): Blender
    # reports the cycle (which bone it then evaluates first is its own choice: the lag shows on Genesis 8, not always)
    fix = importer.read_channels_below
    importer.read_channels_below = lambda rig: 0
    try:
        _report, cycles = import_logged(manifest, objects)
    finally:
        importer.read_channels_below = fix
    info["negative_cycle_reports"] = cycles
    checks["negative_cycle"] = bool(cycles)
    _ext.finish(args, checks, info)


main()
