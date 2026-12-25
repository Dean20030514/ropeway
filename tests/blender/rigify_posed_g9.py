# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 90 (R1) on Genesis 9: Add Rigify Control Rig on a posed figure of a random body shape leaves every
vertex where it was, on the five shapes of a tests/daz/shape_g9.dsa run in mode "apply" with `baked`, each in a random
pose: sent with no shape group ticked, as the dialog starts (pkg-baked-v<i>), within TOL_CM; with every shape group
adjustable (pkg-v<i>) within SHAPE_TOL_CM, the limit of the sliders' helper constraints (check_shape_g9.py), which
place the bones the rig then drives. Negative control: without putting the rig in the pose (rigify_rig.is_posed answers
no) every one is off by centimetres.

Run: cargo xtask blender-run --version all tests/blender/rigify_posed_g9.py -- --run work/daz-runs/<apply run>
Writes rigify-posed-<version>.json into the run folder.
"""

import os
import random
import sys

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from check_shape_g9 import SHAPE_TOL_CM, Figure, errors, random_pose  # noqa: E402

TOL_CM = 1e-3
AMPLITUDES = (10.0, 15.0, 25.0, 35.0, 45.0)
SEED = 90


def moved(run, name, rotations, matched=True):
    """The furthest a vertex moves (cm) when the rig is added (`matched` False: not put in the figure's pose)."""
    fig = Figure(run, name)
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    fig.put(None, rotations)
    before = fig.vertices()
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    real = rigify_rig.is_posed
    bpy.context.view_layer.objects.active = fig.arm
    for o in bpy.context.view_layer.objects:
        o.select_set(o is fig.arm)
    if not matched:
        rigify_rig.is_posed = lambda rig: False
    try:
        assert bpy.ops.object.dbb_add_rigify() == {"FINISHED"}
    finally:
        rigify_rig.is_posed = real
    return max(errors(fig.vertices(), before).values())


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    rng = random.Random(SEED)
    skel = Figure(run, "pkg-baked-v0").skel
    baked, adjustable, without = [], [], []
    for i, amplitude in enumerate(AMPLITUDES):
        pose = random_pose(rng, amplitude, skel)
        baked.append(moved(run, f"pkg-baked-v{i}", pose))
        adjustable.append(moved(run, f"pkg-v{i}", pose))
        without.append(moved(run, f"pkg-baked-v{i}", pose, matched=False))
        print(amplitude, baked[i], adjustable[i], without[i])
    checks = {"stays": max(baked) < TOL_CM, "stays_adjustable": max(adjustable) < SHAPE_TOL_CM,
              "negative_without_the_pose": min(without) > 1.0}
    _ext.finish(args, checks, {"baked_cm": baked, "adjustable_cm": adjustable, "without_cm": without},
                os.path.join(run, f"rigify-posed-{bpy.app.version_string}.json"))


main()
