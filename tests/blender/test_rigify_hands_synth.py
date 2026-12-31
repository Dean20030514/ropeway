# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 17.4 on generated data: the hands of Ropeway's Rigify rig (rigify_rig.add_rigify) take every pose of
Genesis 9's hand bones.

Run: cargo xtask blender-run --version all tests/blender/test_rigify_hands_synth.py
No Daz content involved (synth.person_*: the stick person, whose hands have Genesis 9's bones: four
metacarpals, three segments each, the thumb from the hand).
- The rig: version 3, the thumbs under ORG-hand, a "DBB finger twist" on the ten first segments.
- Each hand bone (both hands: the hand, the metacarpals, every segment of the fingers and thumbs) turned by +30 and
  -30 degrees about each of its axes alone, sent as a pose update: the pose goes onto the controls (match_pose) and
  the person shows what its Daz bones show without Rigify's constraints (1e-4 cm, float32 at 1.4 m). One update turns
  a bone of both hands, which share no chain, and each half of the person is measured for its own.
- A first segment twisted 30 degrees with the second bent 60 (index, pinky, thumb) as Daz shows it; negative
  control: the twist constraints muted (over 0.1 cm: the lost twist turns only the first segment's own vertices, the
  later segments follow their own controls).
- The index metacarpal's control turned in Blender leaves the thumb where it is (Genesis 9's thumb hangs from the
  hand); negative control: the thumb under palm.01 as Rigify's metarig has it (rigify_rig.THUMB_PARENT) goes with it
  (over 0.1 cm). Daz poses put on the controls come out right either way (the controls are placed in the rig's space);
  the parent matters for poses made in Blender.
- 20 random poses of every bone (10-35 degrees) and an animation of 5 such frames (baked onto the controls,
  transfer_animation) against whole imports of the same poses without Rigify (2e-4 cm: float32, RANDOM_TOL_CM).
"""

import math
import os
import random
import sys
import tempfile
import time

import addon_utils
import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import animation, package  # noqa: E402

TOL_CM = 1e-4  # see test_rigify_attach_synth.py: float32 at 1.4 m
# random poses of every bone: the fingertips are 1.6 m out at the end of the deepest chain of Rigify's constraints and
# Ropeway's helpers; measured 2026-12-08 (Blender 5.3.1) up to 1.43e-4 cm with the fingers posed and the same without
# (the fingers at rest on random arms), every bone's angle equal: float32 positions (about 12 steps of 1.2e-5 cm)
RANDOM_TOL_CM = 2e-4
TWIST_LOST_CM = 0.1  # the first segment's own vertices turned by the lost twist (0.25 cm on the 1 cm wide strip)
TURN = 30.0  # degrees: each hand bone about each axis
RANDOM_POSES = 20
AMPLITUDES = (10, 20, 35)
ANIM_FRAMES = 5
PERSON_BONES = [b["name"] for b in synth.person_figure()["skeleton"]]
HAND_BONES = [n for n in PERSON_BONES if n[2:] == "hand" or n[2:].startswith(
    ("thumb", "index", "mid", "ring", "pinky"))]


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    return importer


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def rigify_module():
    return sys.modules[_ext.MODULE + ".rigify_rig"]


def with_rigify(importer, folder):
    """(Daz armature, person mesh, Rigify rig, add_rigify's summary) of the person imported from `folder`."""
    r = importer.import_package(folder, bpy.context)
    arm = bpy.data.objects[r["armatures"]["StickPerson"]]
    body = bpy.data.objects[r["objects"]["StickPerson"]["object"]]
    added = rigify_module().add_rigify(bpy.context, arm)
    return arm, body, bpy.data.objects[added["rig"]], added


def random_rotations(seed, amplitude):
    """Random Daz rotations of every bone but the hip (the hands included)."""
    rng = random.Random(seed)
    return {n: [rng.uniform(-amplitude, amplitude) for _ in range(3)] for n in PERSON_BONES if n != "hip"}


def daz_only(arm, body):
    """The person's vertices with Rigify's constraints on the Daz bones muted: what the Daz bones' own pose (the
    update's) shows."""
    cons = [c for pb in arm.pose.bones for c in pb.constraints
            if c.name == rigify_module().CONSTRAINT and not c.mute]
    for c in cons:
        c.mute = True
    try:
        return evaluated_vertices(body)
    finally:
        for c in cons:
            c.mute = False


def sweep(importer, tmp, arm, body, poses, tag, parts=None):
    """{label: error cm} for each pose (label, bone -> Daz rotation) sent as an update onto the person with Rigify; with
    `parts` (side -> vertices of the person) an error for each of them, its side before the label."""
    out = {}
    for k, (label, rotations) in enumerate(poses):
        folder = write(tmp, f"{tag}-{k}", *synth.pose_update_package(*synth.person_package(rotations=rotations)))
        r = importer.import_package(folder, bpy.context)
        if (r["objects"]["StickPerson"].get("updated") or {}).get("rigify") is None:
            out.update({side + label: float("inf") for side in parts or [""]})
            continue
        got, want = evaluated_vertices(body), daz_only(arm, body)
        for side, vertices in (parts or {"": range(len(got))}).items():
            out[side + label] = max_error([got[i] for i in vertices], [want[i] for i in vertices])
    return out


def one_turn(bone, axis, deg):
    """The bone `bone` (its name without the side) turned in both hands."""
    rot = [0.0, 0.0, 0.0]
    rot["xyz".index(axis)] = deg
    return f"{bone} {axis} {deg:+.0f}", {side + bone: rot for side in ("l_", "r_")}


def halves(body):
    """{side: the vertices of that half of the person at rest}: every vertex is in one of the two."""
    x = [v[0] for v in evaluated_vertices(body)]
    return {"l_": [i for i, at in enumerate(x) if at >= 0.0], "r_": [i for i, at in enumerate(x) if at < 0.0]}


def where(body, got, want):
    """The worst vertex of `got` against `want` and the vertex group that weighs it most."""
    i = max(range(len(got)), key=lambda k: max(abs(a - b) for a, b in zip(got[k], want[k])))
    groups = sorted(body.data.vertices[i].groups, key=lambda g: -g.weight)
    return {"vertex": i, "bone": body.vertex_groups[groups[0].group].name if groups else None}


def palm_turn(rig, arm, degrees=30.0):
    """{Daz bone: how far its tail moved, cm} with the control that moves the left index metacarpal turned by
    `degrees` about its X, everything else at rest (then put back)."""
    control = rigify_module()._control_of(rig, "ORG-palm.01.L")[0]

    def tails():
        bpy.context.view_layer.update()
        return {n: arm.matrix_world @ arm.pose.bones[n].tail for n in ("l_thumb3", "l_index3")}

    before = tails()
    saved = control.matrix_basis.copy()
    control.matrix_basis = Matrix.Rotation(math.radians(degrees), 4, "X")
    after = tails()
    control.matrix_basis = saved
    bpy.context.view_layer.update()
    return {"control": control.name, **{n: (after[n] - before[n]).length * 100.0 for n in before}}


def worst(errors):
    key = max(errors, key=errors.get)
    return {"error_cm": errors[key], "where": key}


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        rest = write(tmp, "person", *synth.person_package())

        # ---- the rig
        importer = fresh()
        arm, body, rig, added = with_rigify(importer, rest)
        rigify_rig = rigify_module()
        info["added"] = {k: added[k] for k in ("followed", "finger_twist", "daz_limits_off")}
        cons = {pb.name: pb.constraints[rigify_rig.FINGER_TWIST] for pb in rig.pose.bones
                if rigify_rig.FINGER_TWIST in pb.constraints}
        checks["rig_version"] = rig.get("dbb_rigify_version") == rigify_rig.RIG_VERSION == 3
        checks["thumbs_from_hand"] = all(rig.data.bones["ORG-thumb.01" + s].parent.name == "ORG-hand" + s
                                         for s in (".L", ".R"))
        checks["ten_first_segments"] = added["finger_twist"] == 10 and sorted(cons) == sorted(
            f"ORG-{m}.01{s}" for m in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb") for s in (".L", ".R"))
        checks["twist_settings"] = all(
            c.subtarget == n[4:] and c.space_subtarget == "MCH-" + n[4:] and c.owner_space == c.target_space ==
            "CUSTOM" and (c.use_x, c.use_y, c.use_z) == (False, True, False) and c.euler_order == "YXZ"
            for n, c in cons.items())
        rest_error = max_error(evaluated_vertices(body), daz_only(arm, body))
        info["rest_error_cm"] = rest_error
        checks["rest_unchanged"] = rest_error < TOL_CM
        sides = halves(body)

        # ---- each hand bone about each axis, +-TURN; a first segment twisted with the second bent
        poses = [one_turn(b[2:], a, d) for b in HAND_BONES if b[:2] == "l_" for a in "xyz" for d in (TURN, -TURN)]
        t = time.monotonic()
        errors = sweep(importer, tmp, arm, body, poses, "sweep", sides)
        info["sweep"] = {"poses": len(poses), "errors": len(errors), "vertices": [len(s) for s in sides.values()],
                         "seconds": round(time.monotonic() - t, 1), **worst(errors)}
        turned = {f"{b} {a} {d:+.0f}" for b in HAND_BONES for a in "xyz" for d in (TURN, -TURN)}
        checks["each_hand_bone_each_axis"] = set(errors) == turned and len(errors) == 2 * len(poses) == 2 * 20 * 6 and \
            all(sides.values()) and max(errors.values()) < TOL_CM
        bent = [(f"{f}1 x {TURN:+.0f}, {f}2 z +60", {f + "1": [TURN, 0.0, 0.0], f + "2": [0.0, 0.0, 60.0]})
                for f in ("l_index", "r_pinky", "l_thumb")]
        twisted = sweep(importer, tmp, arm, body, bent, "bent")
        info["twisted_and_bent"] = twisted
        checks["twisted_and_bent"] = max(twisted.values()) < TOL_CM

        # negative control: the twist constraints muted
        for c in cons.values():
            c.mute = True
        neg = sweep(importer, tmp, arm, body, bent, "no-twist")
        for c in cons.values():
            c.mute = False
        info["negative_no_twist"] = neg
        checks["negative_no_twist"] = min(neg.values()) > TWIST_LOST_CM

        # the index metacarpal's control turned (a pose made in Blender): Genesis 9's thumb hangs from the hand, so
        # it stays; the index finger goes with the metacarpal
        moved = palm_turn(rig, arm)
        info["palm_turn"] = moved
        checks["palm_turn_leaves_thumb"] = moved["l_thumb3"] < 1e-4 and moved["l_index3"] > 1.0

        # ---- 20 random poses, against whole imports without Rigify
        rotations = [random_rotations(1740 + k, AMPLITUDES[k % len(AMPLITUDES)]) for k in range(RANDOM_POSES)]
        refs = []
        for k, rot in enumerate(rotations):
            importer = fresh()
            r = importer.import_package(write(tmp, f"posed{k}", *synth.person_package(rotations=rot)), bpy.context)
            refs.append(evaluated_vertices(bpy.data.objects[r["objects"]["StickPerson"]["object"]]))
        importer = fresh()
        arm, body, rig, _ = with_rigify(importer, rest)
        random_errors, worst_at = {}, None
        for k, rot in enumerate(rotations):
            importer.import_package(write(tmp, f"update{k}", *synth.pose_update_package(
                *synth.person_package(rotations=rot))), bpy.context)
            got = evaluated_vertices(body)
            random_errors[k] = max_error(got, refs[k])
            if random_errors[k] == max(random_errors.values()):
                worst_at = where(body, got, refs[k])
        info["random"] = {**worst(random_errors), **(worst_at or {})}
        checks["random_poses_as_without_rigify"] = max(random_errors.values()) < RANDOM_TOL_CM
        checks["random_poses_move"] = max_error(refs[0], refs[1]) > 1.0

        # ---- an animation of ANIM_FRAMES random poses, baked onto the controls
        frames = [random_rotations(1790 + k, 25) for k in range(ANIM_FRAMES)]
        manifest, objects = synth.person_package(rotations=frames[0])
        fig = objects["StickPerson"]
        static = animation.pose_properties(fig["pose"])
        per_frame = [animation.pose_properties(synth.person_figure(r)["pose"]) for r in frames]
        fig["animation"] = {"world_matrices": [fig["world_matrix"]],
                            "channels": animation.to_channels(static, per_frame)}
        manifest["timeline"] = {"fps": 24.0, "start_frame": 0, "frame_count": ANIM_FRAMES, "current_frame": 0}
        importer = fresh()
        r = importer.import_package(write(tmp, "anim", manifest, objects), bpy.context)
        ref_body = bpy.data.objects[r["objects"]["StickPerson"]["object"]]
        want = {}
        for f in range(ANIM_FRAMES):
            bpy.context.scene.frame_set(f)
            want[f] = evaluated_vertices(ref_body)
        importer = fresh()
        arm, body, rig, _ = with_rigify(importer, rest)
        r = importer.import_package(write(tmp, "anim-update", *synth.pose_update_package(manifest, objects)),
                                    bpy.context)
        baked = (r["objects"]["StickPerson"].get("updated") or {}).get("rigify") or {}
        anim_errors, worst_at = {}, None
        for f in range(ANIM_FRAMES):
            bpy.context.scene.frame_set(f)
            got = evaluated_vertices(body)
            anim_errors[f] = max_error(got, want[f])
            if anim_errors[f] == max(anim_errors.values()):
                worst_at = where(body, got, want[f])
        info["animation"] = {**worst(anim_errors), **(worst_at or {}),
                             "baked": {k: baked.get(k) for k in ("action", "frames")}}
        checks["animation_as_without_rigify"] = baked.get("frames") == ANIM_FRAMES and \
            max(anim_errors.values()) < RANDOM_TOL_CM

        # ---- negative control: the thumb under palm.01, as in Rigify's metarig and the rigs before plan item 17.4
        importer = fresh()
        rigify_rig = rigify_module()  # the module this install loaded
        saved = rigify_rig.THUMB_PARENT
        rigify_rig.THUMB_PARENT = "palm.01"
        try:
            arm, body, rig, _ = with_rigify(importer, rest)
        finally:
            rigify_rig.THUMB_PARENT = saved
        moved = palm_turn(rig, arm)
        info["negative_thumb_under_palm"] = moved
        checks["negative_thumb_under_palm"] = rig.data.bones["ORG-thumb.01.L"].parent.name == "ORG-palm.01.L" and \
            moved["l_thumb3"] > 0.1

    _ext.finish(args, checks, info)


main()
