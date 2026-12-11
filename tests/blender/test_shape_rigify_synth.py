# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.2 acceptance 1 (21.2b): the shape applied to a figure posed by Ferry's Rigify rig.

Run: python -I tools/blender_run.py --version all tests/blender/test_shape_rigify_synth.py
No Daz content involved: the stick person with shape sliders (dbb_format.synth.person_shape_package), sent at
synth.PERSON_SHAPE_OWN, given Ferry's Rigify rig (rigify_rig.add_rigify), whose controls are keyed at random over
FRAMES frames (each limb at IK or FK at random). Unlock Shape, a random shape v1, Apply Shape to Rest Pose:
- the animation converted back (the acceptance): at every frame the Daz bones as the rebuilt rig moves them are where
  their own keys put them (its constraints muted), at each bone's head, tail and a point one length off its axis
  (ANIM_TOL_CM, plan item 10.4's FK measure);
- the animation kept: at every frame the Daz bones deform as before (the matrix each bone moves its vertices by, same
  points) and so do the meshes (KEPT_TOL_CM). The stick person's forearm axes miss the wrists (its elbows are bent),
  so this also holds the Daz hands still on their forearms under Rigify's wrist twist (rigify_rig.attach);
- the rig is the same object, made again: its rest bones, helpers included, and its world matrix are those of the rig
  add_rigify makes for the figure sent at v1 (REST_TOL_CM; Rigify's own bones: RIGIFY_TOL_CM, ROLL_TOL_DEG);
  one metarig; the shape locked again at v1; the old action kept;
- with the controls at rest the Daz bones are at rest (ALIGN_TOL_CM): the controls are aligned with the new joints;
- a figure posed without keys keeps its pose (match_pose), and one undo step takes the whole apply back;
- negative controls: the rig not made again (rigify_rig.rebuild left out): the controls at rest leave the Daz bones off
  their rest; the wrist twist about the Daz forearm's own axis (as before 0.4.0): the pose is not kept.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, random_rigify_pose  # noqa: E402
from dbb_format import package, sliders, synth  # noqa: E402

ANIM_TOL_CM = 1e-3  # plan.md 21.2 acceptance 1 (10.4's FK measure)
# before applying, the figure scale a Size other than the one sent gives comes from a helper bone at the root, and
# Blender's float32 evaluation loses about 2e-7 of it at each bone level down the chain (Size alone, no pose: 0.0013 cm
# at a fingertip); after, the armature object holds it. Measured up to 0.0018 cm over 8 seeds; a lost or wrong pose
# is a centimetre (the negative controls)
KEPT_TOL_CM = 5e-3
REST_TOL_CM = 1e-4  # the rig made again against a fresh one: the Ferry helpers' whole frames, the rig's world matrix
# Rigify's own bones (head, turn): with 3 of 8 seeds its foot bones come out 0.034 degrees turned, their heads up to
# 5e-4 cm apart, when it makes the rig again in place (the metarigs the same to 1e-6 degrees; also with the rig's
# transform reset before generating; the cause is not found). The Daz bones follow the helpers
RIGIFY_TOL_CM = 1e-3
ROLL_TOL_DEG = 0.1
ALIGN_TOL_CM = 1e-3
RED = 10 * ANIM_TOL_CM
FRAMES = 6
AMPLITUDE = 20.0


def main():
    args = _ext.script_args()
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    rigify_rig = importlib.import_module(_ext.MODULE + ".rigify_rig")
    checks, info = {}, {}
    props = {cid: sliders.property_name(cid) for cid in synth.PERSON_SHAPE_OWN}
    tmp = tempfile.mkdtemp(prefix="dbb-shape-rigify-")
    seed = int(args.get("seed", 2122))  # -- --seed N: other random shapes and poses
    rng = random.Random(seed)
    v1 = {cid: rng.uniform(-1.0, 1.0) for cid in synth.PERSON_SHAPE_OWN}
    info["v1"] = v1
    scene = bpy.context.scene

    def load(own, name, rigify=True):
        folder = os.path.join(tmp, name)
        package.write_package(folder, *synth.person_shape_package(own))
        r = importer.import_package(folder, bpy.context)
        arm = bpy.data.objects[r["armatures"]["StickPerson"]]
        f = {"arm": arm, "mesh": bpy.data.objects[r["objects"]["StickPerson"]["object"]], "warnings": r["warnings"],
             "collection": r["collection"]}
        if rigify:
            f["rig"] = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
        return f

    def remove(f):
        for o in list(bpy.data.collections[f["collection"]].objects):
            bpy.data.objects.remove(o)

    def op(f, name):
        # as the panel's button: the armature active, no context override (Rigify's metarig operator would take the
        # overridden object for the one it adds)
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.objects.active = f["arm"]
        return getattr(bpy.ops.object, name)()

    def dial(f, shape):
        for cid, v in shape.items():
            f["arm"][props[cid]] = v
        f["arm"].update_tag()
        bpy.context.view_layer.update()

    def deform(f):
        """Daz bone -> the matrix it moves its vertices by (world), now."""
        arm = f["arm"]
        return {pb.name: arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() for pb in arm.pose.bones
                if pb.bone.use_deform}

    def deform_error(f, a, b):
        """Largest distance (cm) between where the matrices `a` and `b` (deform) put each bone's head, tail and a point
        one length along its X axis (10.4's FK measure, rigify_rig._points)."""
        worst, where = 0.0, None
        for name, m in a.items():
            bone = f["arm"].data.bones[name]
            for p in (bone.matrix_local @ Vector(v) for v in ((0, 0, 0), (0, bone.length, 0), (bone.length, 0, 0))):
                d = ((m @ p) - (b[name] @ p)).length * 100.0
                if d > worst:
                    worst, where = d, name
        return worst, where

    def converted_error(f, frames):
        """10.4's FK measure: at each frame, the Daz bones as the Rigify rig moves them against their own keys (which
        the conversion muted: transfer_animation's mute_native)."""
        cons = [c for pb in f["arm"].pose.bones for c in pb.constraints if c.name == rigify_rig.CONSTRAINT]
        bag = rigify_rig._channelbag(f["arm"])
        muted = [fc for fc in (bag.fcurves if bag else []) if fc.mute]
        worst = (0.0, None)
        for k in frames:
            scene.frame_set(k)
            driven = deform(f)
            for c in cons + muted:
                c.mute = not c.mute
            scene.frame_set(k)
            own = deform(f)
            for c in cons + muted:
                c.mute = not c.mute
            scene.frame_set(k)
            e = deform_error(f, own, driven)
            if e[0] > worst[0]:
                worst = (e[0], f"{e[1]}@{k}")
        return worst

    def frames_state(f, frames):
        out = {}
        for k in frames:
            scene.frame_set(k)
            out[k] = (deform(f), evaluated_vertices(f["mesh"]))
        return out

    def rest_error(f):
        """With the rig's action off and every control at rest: how far (cm) the Daz bones are from their rest."""
        rig = f["rig"]
        if rig.animation_data:
            rig.animation_data.action = None
        for pb in rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        worst = 0.0
        for pb in f["arm"].pose.bones:
            for p in (Vector((0, 0, 0)), Vector((0, 0.1, 0)), Vector((0.1, 0, 0))):
                worst = max(worst, ((pb.matrix - pb.bone.matrix_local) @ p).length * 100.0)
        return worst

    def rig_rest(rig):
        out = {"world": rig.matrix_world.copy()}
        for b in rig.data.bones:
            out[b.name] = b.matrix_local.copy()
        return out

    def rig_error(a, b, strict=False):
        """Between two rig_rest records: {"helpers": (cm, bone): whole frames (points 10 cm along each axis) of the
        world matrix and the Ferry helpers (DBB-, DBL-, the twist controls; of every bone when `strict`), "rigify":
        (cm, bone, degrees, bone): head and turn of every other bone}."""
        if sorted(a) != sorted(b):
            return {"bones": sorted(set(a) ^ set(b))[:5]}
        exact, own = (0.0, None), (0.0, None, 0.0, None)
        for name in a:
            ma, mb = a[name], b[name]
            if strict or name == "world" or name.startswith((rigify_rig.HELPER_PREFIX, rigify_rig.LOCAL_PREFIX,
                                                             rigify_rig.TWIST)):
                d = max(((ma @ Vector(p)) - (mb @ Vector(p))).length * 100.0
                        for p in ((0, 0, 0), (0.1, 0, 0), (0, 0.1, 0), (0, 0, 0.1)))
                exact = max(exact, (d, name), key=lambda e: e[0])
                continue
            d = (ma.translation - mb.translation).length * 100.0
            ra, rb = ma.to_3x3().normalized(), mb.to_3x3().normalized()
            t = math.degrees(max((ra.col[i] - rb.col[i]).length for i in range(3)))  # chord ~ angle
            own = (max(own[0], d), name if d > own[0] else own[1], max(own[2], t), name if t > own[2] else own[3])
        return {"helpers": exact, "rigify": own}

    def rig_ok(e, tol=REST_TOL_CM):
        return "bones" not in e and e["helpers"][0] < tol and e["rigify"][0] < RIGIFY_TOL_CM and \
            e["rigify"][2] < ROLL_TOL_DEG

    # A: an animated Rigify rig
    f = load(None, "anim")
    checks["imported"] = not f["warnings"]
    rig = f["rig"]
    for k in range(1, FRAMES + 1):
        random_rigify_pose(rig, seed - 22 + k, AMPLITUDE)
        for pb in rig.pose.bones:
            if pb.name.startswith(rigify_rig.MECHANISM):
                continue
            rigify_rig._key(pb, k)
            if "IK_FK" in pb:
                pb.keyframe_insert('["IK_FK"]', frame=k)
    old_action = rig.animation_data.action.name
    scene.frame_set(1)
    checks["locked_at_first"] = importer.shape_lock(f["arm"]) == rig.name
    checks["unlocked"] = op(f, "dbb_unlock_shape") == {"FINISHED"} and importer.shape_lock(f["arm"]) is None
    dial(f, v1)
    frames = list(range(1, FRAMES + 1))
    before = frames_state(f, frames)
    scene.frame_set(3)
    checks["apply_finished"] = op(f, "dbb_apply_shape") == {"FINISHED"}
    info["frame_after_apply"] = scene.frame_current
    checks["same_rig_object"] = f["arm"].get("dbb_rigify") == rig.name and bpy.data.objects.get(rig.name) is rig
    after = frames_state(f, frames)
    worst = {"bones": (0.0, None), "vertices": 0.0}
    for k in frames:
        e = deform_error(f, before[k][0], after[k][0])
        if e[0] > worst["bones"][0]:
            worst["bones"] = (e[0], f"{e[1]}@{k}")
        worst["vertices"] = max(worst["vertices"], max_error(before[k][1], after[k][1]))
    info["animation_cm"] = worst
    checks["animation_kept"] = worst["bones"][0] < KEPT_TOL_CM and worst["vertices"] < KEPT_TOL_CM
    info["converted_cm"] = converted_error(f, frames)
    checks["animation_converted"] = info["converted_cm"][0] < ANIM_TOL_CM
    checks["locked_at_v1"] = importer.shape_lock(f["arm"]) == rig.name and all(
        abs(f["arm"][props[c]] - v) < 1e-9 for c, v in v1.items())
    metarigs = [o.name for o in bpy.data.objects if o.type == "ARMATURE"
                and getattr(o.data, "rigify_target_rig", None) is rig]
    info["metarigs"] = metarigs
    checks["one_metarig"] = len(metarigs) == 1
    kept = bpy.data.actions.get(old_action)
    checks["old_action_kept"] = kept is not None and kept.use_fake_user
    checks["new_action"] = rig.animation_data is not None and rig.animation_data.action is not None and \
        rig.animation_data.action.name != old_action

    # B: the same rig as add_rigify makes for the figure sent at v1
    g = load(v1, "fresh-v1")
    info["rig_vs_fresh"] = rig_error(rig_rest(rig), rig_rest(g["rig"]))
    checks["rig_as_fresh"] = rig_ok(info["rig_vs_fresh"])
    remove(g)
    info["rest_alignment_cm"] = rest_error(f)
    checks["controls_aligned"] = info["rest_alignment_cm"] < ALIGN_TOL_CM
    remove(f)

    # C: a pose without keys (match_pose), and one undo step
    s = load(None, "static")
    random_rigify_pose(s["rig"], seed + 78, AMPLITUDE)
    op(s, "dbb_unlock_shape")
    dial(s, v1)
    pose_before = deform(s)
    rest_before = {b.name: b.head_local.copy() for b in s["arm"].data.bones}
    rig_before = rig_rest(s["rig"])
    names = {"arm": s["arm"].name, "rig": s["rig"].name}
    bpy.ops.ed.undo_push(message="dialled")
    checks["apply_static_finished"] = op(s, "dbb_apply_shape") == {"FINISHED"}
    bpy.ops.ed.undo_push(message="Apply Shape to Rest Pose")
    info["static_pose_cm"] = deform_error(s, pose_before, deform(s))
    checks["static_pose_kept"] = info["static_pose_cm"][0] < KEPT_TOL_CM
    info["static_converted_cm"] = converted_error(s, [scene.frame_current])
    checks["static_pose_converted"] = info["static_converted_cm"][0] < ANIM_TOL_CM
    moved = max((s["arm"].data.bones[n].head_local - h).length for n, h in rest_before.items()) * 100.0
    info["undo"] = str(bpy.ops.ed.undo())
    bpy.context.view_layer.update()
    arm, rig = bpy.data.objects[names["arm"]], bpy.data.objects[names["rig"]]
    back = max((arm.data.bones[n].head_local - h).length for n, h in rest_before.items()) * 100.0
    info["undo_rest_cm"] = [moved, back]
    info["undo_rig_cm"] = rig_error(rig_rest(rig), rig_before, strict=True)
    checks["one_undo_step"] = moved > RED and back == 0.0 and "bones" not in info["undo_rig_cm"] and \
        info["undo_rig_cm"]["helpers"][0] < 1e-9 and importer.shape_lock(arm) is None
    remove({"collection": s["collection"]})

    # D: negative control, the rig not made again
    n = load(None, "negative")
    op(n, "dbb_unlock_shape")
    dial(n, v1)
    real = rigify_rig.rebuild
    rigify_rig.rebuild = lambda context, daz_rig: {"rig": rigify_rig.control_rig(daz_rig).name, "kept_actions": []}
    try:
        ok = op(n, "dbb_apply_shape") == {"FINISHED"}
    finally:
        rigify_rig.rebuild = real
    info["negative_not_rebuilt_cm"] = rest_error(n)
    checks["negative_not_rebuilt"] = ok and info["negative_not_rebuilt_cm"] > RED
    remove(n)

    # E: negative control, the wrist twist about the Daz forearm's own axis (as before 0.4.0): the hands move on their
    # forearms in the pose Rigify gives, which the rig made for the new shape cannot give back
    real_attach = rigify_rig.attach

    def attach_old_twist(context, daz_rig, rig):
        result = real_attach(context, daz_rig, rig)
        for p, s in rigify_rig.SIDES:
            pb = rig.pose.bones[rigify_rig.HELPER_PREFIX + p + "forearm"]
            for name, mix in (("DBB wrist twist", "REPLACE"), (rigify_rig.TWIST_CONSTRAINT, "ADD")):
                pb.constraints[name].owner_space, pb.constraints[name].mix_mode = "LOCAL", mix
        return result

    rigify_rig.attach = attach_old_twist
    try:
        t = load(None, "old-twist")
        random_rigify_pose(t["rig"], 2200, AMPLITUDE)
        op(t, "dbb_unlock_shape")
        dial(t, v1)
        pose_before = deform(t)
        ok = op(t, "dbb_apply_shape") == {"FINISHED"}
    finally:
        rigify_rig.attach = real_attach
    info["negative_old_twist_cm"] = deform_error(t, pose_before, deform(t))
    checks["negative_old_twist"] = ok and info["negative_old_twist_cm"][0] > RED
    remove(t)

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
