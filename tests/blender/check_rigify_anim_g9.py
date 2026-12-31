# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.4 acceptance: bake an imported Daz animation onto the Rigify controls (rigify_rig.transfer_animation)
and compare every frame with what the Daz bones' own keys showed.

Run: cargo xtask blender-run tests/blender/check_rigify_anim_g9.py -- --run work/daz-runs/<time>-Anim
Uses pkg-anim of a tests/daz/anim_g9.dsa run: Genesis 9 with its followers and a shirt, 90 frames at 30 fps, random
keys on 14 body bones and the hip's translation, the figure moving and turning, slider, expression and shape morph
keys. "Add Rigify Control Rig" runs at the last frame, where the figure has moved and turned. Checks (user decisions
2026-12-07: FK is the measure, IK matches at the joints, to 0.01 cm):
  1. with the limbs at FK, as the transfer leaves them: every Daz bone's head, tail, end and a point off its axis at
     every frame, and the body's vertices at six frames, within 0.001 cm of the Daz bones' own animation;
  2. with the limbs at IK (IK stretch off, as Rigify starts here): the head of every bone the Rigify rig moves (the
     joints) at every frame within 0.01 cm (Blender's IK solver stops within about 0.00002 cm of its target, and a
     near-straight leg turns that into up to about 0.006 cm at the knee); the largest difference of any point at IK
     (the limbs' twist: Rigify's IK chains bend elbows and knees as hinges) is recorded;
  3. each control channel has one key or one per frame, on whole frames; the followed bones' own F-curves are muted,
     the other bones' are not; the IK/FK switches are at FK;
  4. negative controls, each off by more than 10 times its tolerance: one frame off, an FK control's keys muted (at
     FK), the IK controls' keys muted (at IK, joints);
  5. plan item 17.3: the import put Daz's limits on and "Add Rigify Control Rig" turned them off.
The transfer's time and its own error report are recorded. Writes rigify-anim-check-<version>.json into the run
folder.
"""

import json
import os
import sys
import time

import addon_utils
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import curves_of, evaluated_vertices, max_error, posed_bone_points, to_daz  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
TOL_IK_CM = 1e-2  # at IK, the joints only (user decision 2026-12-07)
NEGATIVE = 10 * TOL_CM
SWITCH = "IK_FK"


def bone_of(path):
    return path.split('"')[1] if path.startswith('pose.bones["') else None


def bone_points(arm, skeleton):
    """{Daz bone: (head, tail, end, side)} in Daz cm; `side` lies off the bone's axis (its X axis, one bone length
    from the head), so a bone turned about its own axis shows too."""
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    out = {}
    for b in skeleton:
        pb = arm.pose.bones.get(b["name"])
        if pb is None:
            continue
        side = to_daz(mw @ (pb.matrix @ Vector((max(pb.bone.length, 0.01), 0.0, 0.0))))
        out[b["name"]] = posed_bone_points(arm, b["name"], b["end"]) + (side,)
    return out


def worst(a, b):
    w, where = 0.0, None
    for k, pts in a.items():
        e = max_error(list(pts), list(b[k]))
        if e > w:
            w, where = e, k
    return w, where


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    folder = os.path.join(run, "pkg-anim")
    version = bpy.app.version_string
    checks, info = {}, {"blender": version}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    report = importer.import_package(folder, bpy.context)
    pkg = package.read_package(folder)
    root = next(r for r in pkg.object_list() if r["type"] == "figure" and not r["conform_target"])
    skeleton = root["skeleton"]
    arm = bpy.data.objects[report["armatures"][root["id"]]]
    body = bpy.data.objects[report["objects"][root["id"]]["object"]]
    scene = bpy.context.scene
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    vertex_frames = frames[::len(frames) // 4] + [frames[-1]]

    # --- the Daz bones' own animation
    native = {}
    for f in frames:
        scene.frame_set(f)
        native[f] = bone_points(arm, skeleton)
    native_vertices = {}
    for f in vertex_frames:
        scene.frame_set(f)
        native_vertices[f] = evaluated_vertices(body)
    own_before = {(fc.data_path, fc.array_index): fc.mute for fc in curves_of(arm)}

    # --- Rigify and the transfer
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    limited = importer.limits_state(arm)
    added = rigify_rig.add_rigify(bpy.context, arm)
    rig = bpy.data.objects[added["rig"]]
    # plan item 17.3: the import put Daz's limits on (a package exported since), Rigify turns them off, but for those of
    # the 30 finger bones (root plan item 162)
    info["daz_limits"] = [limited, added["daz_limits_off"], importer.limits_state(arm), importer.limits_state(arm, True)]
    checks["rigify_turns_daz_limits_off"] = (limited is True and added["daz_limits_off"] >= 108
                                             and info["daz_limits"][2:] == [False, True])
    switches = [pb for pb in rig.pose.bones if SWITCH in pb]
    info["switches_before"] = {pb.name: pb[SWITCH] for pb in switches}
    t = time.monotonic()
    transfer = rigify_rig.transfer_animation(bpy.context, arm)
    info["transfer_seconds"] = time.monotonic() - t
    info["transfer"] = transfer
    checks["switches_at_fk"] = bool(switches) and all(pb[SWITCH] == 1.0 for pb in switches)
    buttons = rigify_rig.snap_buttons(rig)
    info["snap_buttons"] = [[op, p.get("prop_bone")] for op, p in buttons]
    _, follow = rigify_rig.plan()

    def at(value):
        for pb in switches:
            pb[SWITCH] = value
        rig.update_tag()  # a custom property set from Python tags nothing: the drivers reading it would not follow

    def joints(points):
        """The heads of the bones the Rigify rig moves: the joints."""
        return {k: pts[:1] for k, pts in points.items() if k in follow}

    def compare(value, label, at_joints=False, tol=TOL_CM):
        at(value)
        rows, w, per_bone = {}, (0.0, None), {}
        for f in frames:
            scene.frame_set(f)
            got = bone_points(arm, skeleton)
            if at_joints:
                got = joints(got)
            e = worst(got, native[f])
            rows[f] = e[0]
            if e[0] > w[0]:
                w = (e[0], f"{e[1]}@{f}")
            for k, pts in got.items():
                per_bone[k] = max(per_bone.get(k, 0.0), max_error(list(pts), list(native[f][k])))
        bones = sorted(((round(v, 5), k) for k, v in per_bone.items() if v > tol), reverse=True)
        info[label] = {"worst": w, "bones_over": bones[:20], "frames": rows}
        print(f"{label}: worst {w[0]:.6f} cm at {w[1]}")
        return w[0]

    checks["every_frame_fk"] = compare(1.0, "fk") <= TOL_CM
    checks["every_frame_ik_joints"] = compare(0.0, "ik_joints", at_joints=True, tol=TOL_IK_CM) <= TOL_IK_CM
    compare(0.0, "ik_all_points")  # recorded: the limbs' twist at IK is Rigify's
    at(1.0)
    verts = {}
    for f in vertex_frames:
        scene.frame_set(f)
        verts[f] = max_error(evaluated_vertices(body), native_vertices[f])
    info["body_vertices_fk_cm"] = verts
    checks["body_vertices_fk"] = max(verts.values()) <= TOL_CM

    # --- the keys
    count = len(frames)
    curves = curves_of(rig)
    bad = [f"{fc.data_path}[{fc.array_index}]" for fc in curves if bone_of(fc.data_path) and (
        len(fc.keyframe_points) not in (1, count) or any(
            kp.co[0] != round(kp.co[0]) or not frames[0] <= kp.co[0] <= frames[-1] for kp in fc.keyframe_points))]
    info["curves"] = {"count": len(curves), "keys": sum(len(fc.keyframe_points) for fc in curves), "bad": bad[:10],
                      "bones": len({bone_of(fc.data_path) for fc in curves})}
    checks["keys_per_frame"] = bool(curves) and not bad
    own = curves_of(arm)
    followed = [fc for fc in own if bone_of(fc.data_path) in follow]
    others = [fc for fc in own if bone_of(fc.data_path) and bone_of(fc.data_path) not in follow]
    info["own_curves"] = {"followed": len(followed), "others": len(others)}
    checks["followed_muted_others_not"] = bool(followed) and all(fc.mute for fc in followed) and not any(
        fc.mute != own_before[(fc.data_path, fc.array_index)] for fc in others)

    # --- negative controls
    probe = frames[len(frames) // 2]
    scene.frame_set(probe)
    errs = [worst(bone_points(arm, skeleton), native[probe + 1])[0]]
    scene.frame_set(probe + 1)
    errs.append(worst(bone_points(arm, skeleton), native[probe])[0])
    info["negative_one_frame_off"] = errs
    checks["negative_one_frame_off"] = min(errs) > NEGATIVE

    def muted(label, names, value, at_joints=False, negative=NEGATIVE):
        group = [fc for fc in curves if bone_of(fc.data_path) in names and len(fc.keyframe_points) > 1]
        at(value)
        scene.frame_set(frames[0])
        for fc in group:
            fc.mute = True
        e = 0.0
        for f in frames[10::20]:
            scene.frame_set(f)
            got = bone_points(arm, skeleton)
            e = max(e, worst(joints(got) if at_joints else got, native[f])[0])
        for fc in group:
            fc.mute = False
        info[label] = {"curves": len(group), "error_cm": e}
        checks[label] = bool(group) and e > negative

    muted("negative_fk_control_muted", {"forearm_fk.L"}, 1.0)
    ik_controls = {b for _, p in buttons for k in ("ctrl_bones", "tail_bones", "extra_ctrls")
                   for b in json.loads(p.get(k) or "[]")}
    muted("negative_ik_controls_muted", ik_controls, 0.0, at_joints=True, negative=10 * TOL_IK_CM)
    at(1.0)
    scene.frame_set(frames[-1])
    checks["after_negatives"] = worst(bone_points(arm, skeleton), native[frames[-1]])[0] <= TOL_CM
    at(0.0)
    checks["after_negatives_ik"] = worst(joints(bone_points(arm, skeleton)), native[frames[-1]])[0] <= TOL_IK_CM

    _ext.finish(args, checks, info, os.path.join(run, f"rigify-anim-check-{version}.json"))


main()
