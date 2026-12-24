# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 26.1 acceptance: the joints of Ropeway's Rigify rig at IK on random animation (no Daz content).

Run: cargo xtask blender-run --version all tests/blender/test_rigify_ik_synth.py [-- --seed N [--amplitude A]]
For each of SEEDS, the stick person (synth.person_shape_package) with Ropeway's Rigify rig, keyed at random
over FRAMES frames as tests/blender/apply_shape_g9.py makes its baseline (_checks.random_rigify_pose: every control
turned by up to the seed's amplitude in degrees, the "_ik" controls moved by up to 5 cm, each limb at IK or FK at
random), baked to the Daz bones, the rig made again and the animation converted back (rigify_rig.bake_to_daz,
rebuild, transfer_animation). Then at every frame the Daz bones as the rig moves them, against their own keys:
- with the limbs at FK, within FK_TOL_CM (10.4's FK measure, transfer_animation's report);
- with the limbs at IK, the heads of each limb's bones (the joints: at IK the limbs' twist is Rigify's) within
  IK_TOL_CM where the Daz bones bend that limb by STRAIGHT_DEG or more, within STRAIGHT_TOL_CM where they hold it
  straighter: Blender's IK solver stops short near a straight chain (0.099 cm at a knee bent 0.02 degrees), and such
  poses come from a limb at IK whose target Rigify held at the limb's reach; the other bones within IK_TOL_CM;
- the same animation converted again, the limbs bent STRAIGHT_DEG or more, gives the same joints (SAME_TOL_CM): the
  alignment does not start from the keys the controls had before;
- negative control: the IK controls not aligned (rigify_rig._align_ik left out): a limb centimetres off.
Before plan item 26.1 `_align_ik` set the chain's first control before the main one, so the first control started from
wherever the controls' earlier keys left the target: SEEDS left joints 1.8, 9.8 and 6.3 cm off, and seed 3000's
second conversion put an elbow 9.8 cm from where the first had it (history.md, item 26.1). SEEDS: apply_shape_g9.py's,
3000, and 1 (a knee bent 0.02 degrees). Not here, a known limitation: from the chain at FK's upper bone the solver can
stop with the chain straight where the pose bends it the other way round from how the rig rests (seed 1500 at 45
degrees, frame 1: an elbow bent 61 degrees, 15 cm off).
"""

import importlib
import json
import os
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import (IK_BENT_TOL_CM, IK_STRAIGHT_TOL_CM, STRAIGHT_DEG, OwnPose, ik_joints_by_bend,  # noqa: E402
                     judged_by_bend, key_random_rigify, rigify_limb_of)
from dbb_format import package  # noqa: E402

SEEDS = ((20261212, 15.0), (3000, 15.0), (1, 15.0))  # (seed, amplitude in degrees); 15 is apply_shape_g9.py's
FRAMES = 6
FK_TOL_CM = 1e-3
IK_TOL_CM = IK_BENT_TOL_CM  # plan item 26.1: 10.4's measure on Daz's own animation
STRAIGHT_TOL_CM = IK_STRAIGHT_TOL_CM
# converted twice: the alignment's own rounds end apart by up to 0.001 cm (SEEDS), as the FK controls under them
# differ by float noise; before 26.1, 9.8 cm
SAME_TOL_CM = IK_TOL_CM
RED_CM = 1.0


def main():
    args = _ext.script_args()
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    rr = importlib.import_module(_ext.MODULE + ".rigify_rig")
    checks, info = {}, {}
    seeds = ((int(args["seed"]), float(args.get("amplitude", 15.0))),) if "seed" in args else SEEDS  # -- --seed N
    tmp = tempfile.mkdtemp(prefix="dbb-rigify-ik-")
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, FRAMES
    frames = list(range(1, FRAMES + 1))

    def animated(seed, amplitude):
        """The stick person with its Rigify rig keyed at random, baked to the Daz bones, the rig made again."""
        folder = os.path.join(tmp, f"seed{seed}")
        package.write_package(folder, *synth.person_shape_package(None))
        r = importer.import_package(folder, bpy.context)
        arm = bpy.data.objects[r["armatures"]["StickPerson"]]
        rig = bpy.data.objects[rr.add_rigify(bpy.context, arm)["rig"]]
        key_random_rigify(rig, rr, seed, frames, amplitude)
        scene.frame_set(1)
        baked = rr.bake_to_daz(bpy.context, arm)
        rr.rebuild(bpy.context, arm)
        return arm, rig, r["collection"], baked["frames"]

    def at_ik(arm, rig):
        return ik_joints_by_bend(arm, rig, rr, scene, frames)

    def judged(rows):
        j = judged_by_bend(rows)
        return j["bent"], j["straight"]

    def again(arm, span, align=None):
        """Convert the Daz bones' animation once more (their keys unmuted first), `_align_ik` replaced by `align`."""
        for fc in OwnPose(arm, rr).muted:
            fc.mute = False
        was = rr._align_ik
        rr._align_ik = align or was
        try:
            return rr.transfer_animation(bpy.context, arm, *span)
        finally:
            rr._align_ik = was

    def worse(a, b, seed):
        return max(a, (b[0], f"{b[1]} seed {seed}"), key=lambda t: t[0])

    def at_rest(_context, rig, props, **_kw):
        # the negative control's `_align_ik`: the limb's IK controls at rest (left as they were, they would keep the
        # keys the conversion before gave them)
        for key in ("ctrl_bones", "tail_bones", "extra_ctrls"):
            for name in json.loads(props.get(key) or "[]"):
                if name in rig.pose.bones:
                    rig.pose.bones[name].matrix_basis = Matrix.Identity(4)
        return 0, 0.0

    def moved_bent(arm, rows, heads, heads2):
        """Worst distance (cm, where) between two conversions' heads, the limbs held straighter than STRAIGHT_DEG left
        out (their joints vary with where the solver starts by up to STRAIGHT_TOL_CM, as the judged error does)."""
        limb_of = rigify_limb_of(arm)
        worst = (0.0, None)
        for k in frames:
            straight = {limb for limb, (bend, _e, _b) in rows[str(k)].items() if limb != "other" and bend < STRAIGHT_DEG}
            for n in heads[k]:
                if limb_of.get(n) not in straight:
                    worst = max(worst, ((heads[k][n] - heads2[k][n]).length * 100.0, f"{n}@{k}"), key=lambda t: t[0])
        return worst

    fk, bent, straight, same, red = ((0.0, None),) * 5
    for seed, amplitude in seeds:
        arm, rig, collection, span = animated(seed, amplitude)
        report = rr.transfer_animation(bpy.context, arm, *span)
        rows, heads = at_ik(arm, rig)
        b, s = judged(rows)
        fk = worse(fk, (report["fk_error_cm"], report["fk_error_where"]), seed)
        bent, straight = worse(bent, b, seed), worse(straight, s, seed)
        # converted again: the rig now holds the first conversion's keys where it held the random ones
        again(arm, span)
        moved = moved_bent(arm, rows, heads, at_ik(arm, rig)[1])
        same = worse(same, moved, seed)
        # the negative control: the IK controls not aligned
        again(arm, span, align=at_rest)
        nb, _ = judged(at_ik(arm, rig)[0])
        red = worse(red, nb, seed)
        info[str(seed)] = {"fk_error": [report["fk_error_cm"], report["fk_error_where"]], "ik_rounds": report["ik_rounds"],
                           "bent": b, "straight": s, "again_moved": moved, "negative_not_aligned": nb, "per_frame": rows}
        meta = rr.metarig_of(rig)
        names = {o.name for o in bpy.data.collections[collection].objects} | {rig.name} | ({meta.name} if meta else set())
        for name in names:
            if name in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[name])
    info["worst"] = {"fk": fk, "bent": bent, "straight": straight, "again_moved": same, "negative_not_aligned": red}
    checks["fk"] = fk[0] <= FK_TOL_CM
    checks["ik_joints_bent"] = bent[0] <= IK_TOL_CM
    checks["ik_joints_straight"] = straight[0] <= STRAIGHT_TOL_CM
    checks["converted_again_same"] = same[0] <= SAME_TOL_CM
    checks["negative_not_aligned_red"] = red[0] > RED_CM
    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
