# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 26.1 probe: where the Rigify IK error on random animation comes from (no Daz content).

Run: cargo xtask blender-run --version 5.3 tests/blender/probe_rigify_ik.py [-- --seed N] [--amplitude A] [--rounds R]
The stick person (dbb_format.synth.person_shape_package) with Ferry's Rigify rig, keyed at random over FRAMES frames as
tests/blender/apply_shape_g9.py makes its baseline (_checks.random_rigify_pose: every control turned by up to A
degrees, the "_ik" controls moved by up to 5 cm, each limb at IK or FK at random), baked to the Daz bones, the rig made
again and the animation converted back (rigify_rig.bake_to_daz, rebuild, transfer_animation; `_align_ik` given R
rounds). Records, nothing judged: per frame the worst Daz bone heads at FK and at IK, each limb's bend, what the random
source pose did (switch, first IK control moved, Rigify's Limit Distance on the target), every alignment's rounds and
distance left, the hinge angles of FK and IK, the side the IK chain bent to, and the Daz bones at IK with the controls at
rest. The acceptance is tests/blender/test_rigify_ik_synth.py.
"""

import importlib
import math
import os
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import random_rigify_pose  # noqa: E402
from dbb_format import package, synth  # noqa: E402

FRAMES = 6
AMPLITUDE = 15.0  # apply_shape_g9.py's RIGIFY_AMPLITUDE


def main():
    args = _ext.script_args()
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)
    rr = importlib.import_module(_ext.MODULE + ".rigify_rig")
    seed = int(args.get("seed", 20261212))
    tmp = tempfile.mkdtemp(prefix="dbb-probe-ik-")
    folder = os.path.join(tmp, "anim")
    package.write_package(folder, *synth.person_shape_package(None))
    r = importer.import_package(folder, bpy.context)
    arm = bpy.data.objects[r["armatures"]["StickPerson"]]
    rig = bpy.data.objects[rr.add_rigify(bpy.context, arm)["rig"]]
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, FRAMES
    info: dict = {"seed": seed}

    buttons = rr.snap_buttons(rig)
    limbs = []
    for _op, props in buttons:
        import json
        limbs.append({"prop_bone": props.get("prop_bone"), "fk": json.loads(props.get("fk_bones") or "[]"),
                      "ik": json.loads(props.get("ik_bones") or "[]"), "ctrl": json.loads(props.get("ctrl_bones") or "[]"),
                      "extra": json.loads(props.get("extra_ctrls") or "[]")})
    info["limbs"] = limbs
    pb = rig.pose.bones
    info["ik_controls"] = {n.name: {"lock_location": list(n.lock_location), "parent": n.parent.name if n.parent else None}
                           for n in pb if "_ik" in n.name and not n.name.startswith(rr.MECHANISM)}

    # what moving each limb's first IK control does at IK: the chain root's head moves with it?
    root_moves = {}
    for limb in limbs:
        sw = pb[limb["prop_bone"]]
        old = sw[rr.SWITCH]
        sw[rr.SWITCH] = 0.0
        rig.update_tag()
        bpy.context.view_layer.update()
        org = pb["ORG-" + limb["fk"][0].replace("_fk", "")] if ("ORG-" + limb["fk"][0].replace("_fk", "")) in pb \
            else None
        before = org.head.copy() if org else None
        c0 = pb[limb["ctrl"][0]]
        c0.location = Vector((0.03, 0.0, 0.0))
        bpy.context.view_layer.update()
        after = org.head.copy() if org else None
        c0.location = Vector()
        sw[rr.SWITCH] = old
        rig.update_tag()
        bpy.context.view_layer.update()
        root_moves[limb["ctrl"][0]] = None if org is None else (after - before).length * 100.0
    info["root_moves_cm_for_3cm"] = root_moves

    # the random animation, as apply_shape_g9.py's baseline makes it
    frames = list(range(1, FRAMES + 1))
    source = {}
    for k in frames:
        random_rigify_pose(rig, seed + k, float(args.get("amplitude", AMPLITUDE)))
        state = {}
        for limb in limbs:
            c0 = pb[limb["ctrl"][0]]
            org = pb.get("ORG-" + limb["fk"][0].replace("_fk", ""))
            fk0 = pb[limb["fk"][0]]
            state[limb["prop_bone"]] = {
                "switch": pb[limb["prop_bone"]][rr.SWITCH],
                "ctrl0_loc_cm": c0.location.length * 100.0,
                # the ORG chain root (what the Daz bone follows) against the FK chain's root
                "root_off_fk_cm": (org.head - fk0.head).length * 100.0 if org else None,
            }
            tgt = pb[limb["ik"][-1]]
            for con in tgt.constraints:
                if con.type == "LIMIT_DISTANCE" and con.subtarget in pb:
                    socket = pb[con.subtarget].head
                    lower = pb[limb["ik"][1]]
                    state[limb["prop_bone"]].update({
                        "limit_influence": round(con.influence, 4), "limit_cm": round(con.distance * 100.0, 3),
                        "target_from_socket_cm": round((tgt.head - socket).length * 100.0, 4),
                        "ik_tip_from_socket_cm": round((lower.tail - socket).length * 100.0, 4),
                        "ik_tip_off_target_cm": round((lower.tail - tgt.head).length * 100.0, 4)})
        source[k] = state
        for b in pb:
            if b.name.startswith(rr.MECHANISM):
                continue
            rr._key(b, k)
            if rr.SWITCH in b:
                b.keyframe_insert(f'["{rr.SWITCH}"]', frame=k)
    info["source"] = source
    scene.frame_set(1)

    baked = rr.bake_to_daz(bpy.context, arm)
    rr.rebuild(bpy.context, arm)
    # -- --rounds N: _align_ik's rounds; every alignment's (rounds taken, distance left in cm) is recorded
    real_align = rr._align_ik
    rounds = int(args.get("rounds", 12))
    aligned = []

    def align(context, rig_, props, rounds=rounds, tolerance=2e-6):
        done, left = real_align(context, rig_, props, rounds=rounds, tolerance=tolerance)
        # the same distance measured again once the call has returned (the round kept put back)
        import json as _json
        bones_ = rig_.pose.bones
        fk_ = [bones_[n] for n in _json.loads(props.get("fk_bones") or "[]")]
        ik_ = [bones_[n] for n in _json.loads(props.get("ik_bones") or "[]")]
        context.view_layer.update()
        again = max((ik_[0].head - fk_[0].head).length, (ik_[0].tail - fk_[0].tail).length,
                    (ik_[1].tail - fk_[1].tail).length)
        aligned.append([props.get("prop_bone"), done, round(left * 100.0, 6), round(again * 100.0, 6)])
        return done, left

    rr._align_ik = align
    try:
        report = rr.transfer_animation(bpy.context, arm, *baked["frames"])
    finally:
        rr._align_ik = real_align
    info["rounds"] = rounds
    info["aligned"] = aligned
    info["report"] = {k: report[k] for k in ("fk_error_cm", "fk_error_where", "ik_joint_error_cm",
                                             "ik_joint_error_where", "ik_rounds") if k in report}

    # per frame and followed bone: the Daz bone heads at IK against their own keys
    cons = [c for b in arm.pose.bones for c in b.constraints if c.name == rr.CONSTRAINT]
    bag = rr._channelbag(arm)
    muted = [fc for fc in (bag.fcurves if bag else []) if fc.mute]
    followed = {b.name for b in rr.followed_bones(arm)}

    def heads():
        return {b.name: (arm.matrix_world @ b.head) for b in arm.pose.bones if b.name in followed}

    def switch_all(value):
        for b in rig.pose.bones:
            if rr.SWITCH in b:
                b[rr.SWITCH] = value
        rig.update_tag()

    per_frame = {}
    for value, label in ((1.0, "fk"), (0.0, "ik")):
        switch_all(value)
        for k in frames:
            scene.frame_set(k)
            driven = heads()
            for c in cons + muted:
                c.mute = not c.mute
            scene.frame_set(k)
            own = heads()
            for c in cons + muted:
                c.mute = not c.mute
            scene.frame_set(k)
            errs = sorted(((driven[n] - own[n]).length * 100.0, n) for n in own)[-4:]
            per_frame.setdefault(str(k), {})[label] = [[round(e, 4), n] for e, n in reversed(errs)]
    info["per_frame_heads_cm"] = per_frame

    # at IK: does a frame's result depend on the frame evaluated before it (the IK solver starting from the last
    # result)? And how bent is each limb (degrees between its two bones, from the Daz bones' own pose)?
    chains = {"l_arm": ("l_upperarm", "l_forearm", "l_hand"), "r_arm": ("r_upperarm", "r_forearm", "r_hand"),
              "l_leg": ("l_thigh", "l_shin", "l_foot"), "r_leg": ("r_thigh", "r_shin", "r_foot")}
    switch_all(0.0)
    spread, bend = {}, {}
    for k in frames:
        seen = {}
        for prev in frames:
            scene.frame_set(prev)
            scene.frame_set(k)
            for c, (a, b, _t) in chains.items():
                if b in arm.pose.bones:
                    seen.setdefault(c, []).append(arm.matrix_world @ arm.pose.bones[b].head)
        spread[str(k)] = {c: round(max((p - v[0]).length for p in v) * 100.0, 5) for c, v in seen.items()}
        for c in cons + muted:
            c.mute = not c.mute
        scene.frame_set(k)
        pbs = arm.pose.bones
        bend[str(k)] = {c: round(math.degrees((pbs[b].head - pbs[a].head).angle(pbs[t].head - pbs[b].head)), 2)
                        for c, (a, b, t) in chains.items() if t in pbs}
        for c in cons + muted:
            c.mute = not c.mute
    # the MCH IK chain's middle joint against the FK chain's, with the switches at FK and at IK, at every frame
    mch = {}
    for value in (1.0, 0.0):
        switch_all(value)
        for k in frames:
            scene.frame_set(k)
            for limb in limbs:
                ik0, fk0 = pb[limb["ik"][0]], pb[limb["fk"][0]]
                mch.setdefault(str(k), {}).setdefault(limb["prop_bone"], []).append(
                    round((ik0.tail - fk0.tail).length * 100.0, 5))
    info["mch_middle_vs_fk_cm_at_fk_ik"] = mch

    # the lower IK bone's hinge settings, and per frame and limb how the lower bone sits in the upper bone's frame
    # (degrees about the upper's X: the bend; about its Z: sideways), for FK and for the IK chain
    def hinge(upper, lower):
        d = upper.matrix.to_3x3().inverted() @ (lower.tail - lower.head)
        return [round(math.degrees(math.atan2(d.z, d.y)), 3), round(math.degrees(math.atan2(-d.x, d.y)), 3)]

    info["ik_limits"] = {}
    for limb in limbs:
        lo = pb[limb["ik"][1]]
        info["ik_limits"][limb["prop_bone"]] = {
            "lock": [lo.lock_ik_x, lo.lock_ik_y, lo.lock_ik_z],
            "limit_x": [lo.use_ik_limit_x, round(math.degrees(lo.ik_min_x), 2), round(math.degrees(lo.ik_max_x), 2)],
            "stiffness": [lo.ik_stiffness_x, lo.ik_stiffness_y, lo.ik_stiffness_z]}
    hinges = {}
    for k in frames:
        scene.frame_set(k)
        for limb in limbs:
            hinges.setdefault(str(k), {})[limb["prop_bone"]] = {
                "fk": hinge(pb[limb["fk"][0]], pb[limb["fk"][1]]), "ik": hinge(pb[limb["ik"][0]], pb[limb["ik"][1]])}
    info["hinges_deg"] = hinges

    # at IK: the side the middle joint lies off the line from root to tip, solved, against the side the lower IK bone's
    # start (rest and its own rotation) leans to: the cosine between them, the solved bend, the parent of the lower bone
    switch_all(0.0)
    sides = {}
    for k in frames:
        scene.frame_set(k)
        for limb in limbs:
            up, lo = pb[limb["ik"][0]], pb[limb["ik"][1]]
            rel = (lo.parent.bone.matrix_local.inverted() @ lo.bone.matrix_local @ lo.matrix_basis).to_3x3()
            lean = rel @ Vector((0.0, 1.0, 0.0))
            lean.y = 0.0
            pred = -(lo.parent.matrix.to_3x3().normalized() @ lean)
            axis = (lo.tail - up.head).normalized()
            off = up.tail - up.head
            off -= axis * off.dot(axis)
            pred -= axis * pred.dot(axis)
            cos = off.normalized().dot(pred.normalized()) if off.length > 1e-9 and pred.length > 1e-9 else None
            sides.setdefault(str(k), {})[limb["prop_bone"]] = [None if cos is None else round(cos, 3),
                                                               hinge(up, lo)[0], lo.parent.name]
    switch_all(1.0)
    info["sides"] = sides

    # the Daz bones' own pose (the conversion muted): how far each limb's last bone (hand, foot) sits from where its
    # parent's frame puts it at rest (cm): a dislocated wrist or ankle, which a chain without stretch cannot show
    for c in cons + muted:
        c.mute = not c.mute
    apb = arm.pose.bones
    dislocated = {}
    for k in frames:
        scene.frame_set(k)
        for c, (a, b, t) in chains.items():
            if t not in apb:
                continue
            parent, child = apb[b], apb[t]
            rest = parent.bone.matrix_local.inverted() @ child.bone.head_local
            posed = parent.matrix.inverted() @ child.head
            dislocated.setdefault(str(k), {})[c] = round((posed - rest).length * 100.0, 4)
    for c in cons + muted:
        c.mute = not c.mute
    scene.frame_set(1)
    info["dislocated_cm"] = dislocated

    # at rest, at IK: the rig's action off, every control (not the mechanism) at rest, the limbs at IK: how far the
    # Daz bones' heads are from where they rest without the rig (cm, bone)
    from mathutils import Matrix
    rig.animation_data.action = None
    for b in rig.pose.bones:
        if not b.name.startswith(rr.MECHANISM):
            b.matrix_basis = Matrix.Identity(4)
    switch_all(0.0)
    bpy.context.view_layer.update()
    driven = heads()
    for c in cons:
        c.mute = True
    for c in muted:
        c.mute = True
    for b in arm.pose.bones:
        if b.name in followed:
            b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    own = heads()
    info["rest_at_ik_cm"] = sorted(((round((driven[n] - own[n]).length * 100.0, 5), n) for n in own))[-3:]
    switch_all(1.0)
    info["ik_middle_joint_spread_cm"] = spread
    info["bend_deg"] = bend
    _ext.finish(args, {"ran": True}, info)


if __name__ == "__main__":
    main()
