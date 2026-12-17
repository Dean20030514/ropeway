# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.2 acceptance 2 and 3, Blender side, on a tests/daz/shape_g9.dsa run in mode "apply" (Genesis 9 with
the G9 Base Shorts and Base Shirt, the shape sent dialled, every shape group kept adjustable; pkg-v<i> sent by Daz at
the random shapes of result.json info.shapes).

Acceptance 2, for each shape v<i>: pkg-shape imported, its shape sliders set to the values Daz sent in pkg-v<i>, and
"Apply Shape to Rest Pose" (timed):
  - its rest bones (helpers too; world space, heads and tails) within REST_TOL_CM of pkg-v<i>'s import;
  - in 3 random poses its vertices (every object) and posed bone centres and ends within SHAPE_TOL_CM of pkg-v<i>'s;
  - in the last pose, exported back to Daz (exporter.export_to_daz: a shape preset with every shape slider, and the
    pose) into apply-<Blender version>/v<i>/ (content directory apply-<Blender version>/content-v<i>: a figure's shape
    preset has the figure's name, so each shape needs a directory of its own here), what Blender shows written to apply-combos-<Blender version>.json for tests/daz/shape_g9.dsa mode "back" and
    tests/daz/check_apply_g9.py; once written, Blender takes the shape for Daz's;
  - the .blend size before and after applying (v0; the files are removed).
  Rigify (v1): pkg-shape with Ferry's Rigify rig, its controls keyed at random over FRAMES frames; Unlock Shape, v1,
  Apply (timed): the motion kept (SHAPE_TOL_CM), the shape locked again; the animation converted back, by 10.4's
  measure at every frame against the baseline (the same bake, rig made again and conversion on pkg-v1's import, the
  shape not changed): with every limb at FK within ANIM_TOL_CM beyond the baseline's (the hands' deepest chains carry
  float32 there), at IK (the joints) by plan item 26.1's limits, after the apply and in the baseline (plan.md "已答复"
  41, replacing 35's "within SHAPE_TOL_CM of the baseline's"): within IK_BENT_TOL_CM where a limb's Daz bones bend
  STRAIGHT_DEG or more (and on the bones outside the limbs), within IK_STRAIGHT_TOL_CM where they are straighter (the
  IK solver stops short near straight, platform-facts.md "Rigify and Daz animation"); each limb's main IK control
  moves it at IK and not at FK; with the controls at rest the Daz bones where they rest without the rig
  (ALIGN_TOL_CM).
Acceptance 3, with v0 applied:
  - 14.2: pkg-pose-sent (Daz at the shape sent) refused, saying the shape was applied in Blender; pkg-pose-v0 taken,
    the shape kept, and what Daz showed in that pose (truth-pose-v0.json) within SHAPE_TOL_CM (vertices that
    dual-quaternion skinning blends from bones of different scales apart, as in 21.1);
  - 12.4: on pkg-figure (the figure before the shirt) with v0 applied, pkg-attach-sent (the shirt alone, Daz at the
    shape sent) imported on its own, not attached, with a warning that the shape was applied in Blender; pkg-attach-v0
    attached, and posed it puts the shirt within SHAPE_TOL_CM of pkg-v0's;
  - 14.3: pkg-topup-v0 adds its pose control group and keeps the shape; with the added sliders and a pose set the
    figure matches pkg-full-v0's within SHAPE_TOL_CM.
  A pose sent back from Blender always takes the shape along (plan item 21.2c), so no pose preset leaves Daz with
  another shape; a slider a shape preset cannot name is warned about (tests/blender/test_shape_preset_synth.py).

Run: cargo xtask blender-run --version all tests/blender/apply_shape_g9.py -- --run work/daz-runs/<apply run>
(set DBB_BLENDER_TIMEOUT=2400). Writes apply-combos-<version>.json, apply-<version>/ and apply-check-<version>.json into
the run folder.
"""

import array
import importlib
import json
import math
import os
import random
import sys
import time

import addon_utils
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, random_rigify_pose, to_daz  # noqa: E402
from check_shape_g9 import SHAPE_TOL_CM, Figure, bone_errors, daz_vertices, errors, random_pose  # noqa: E402

REST_TOL_CM = 1e-3  # plan.md 21.2 acceptance 2: the rest bones against the figure Daz sends at that shape
ANIM_TOL_CM = 1e-3  # 10.4's FK measure
ALIGN_TOL_CM = 1e-3
MOVED_CM = 1.0  # an IK control moved 5 cm moves its limb by more than this
STILL_CM = 1e-4
STRAIGHT_DEG = 0.5  # plan item 26.1's limits, as tests/blender/test_rigify_ik_synth.py has them
IK_BENT_TOL_CM = 1e-2
IK_STRAIGHT_TOL_CM = 0.2
LIMBS = {"l_arm": ("l_upperarm", "l_forearm", "l_hand"), "r_arm": ("r_upperarm", "r_forearm", "r_hand"),
         "l_leg": ("l_thigh", "l_shin", "l_foot"), "r_leg": ("r_thigh", "r_shin", "r_foot")}
SEED = 20261212
AMPLITUDES = (15.0, 25.0, 35.0)
FRAMES = 6
RIGIFY_AMPLITUDE = 15.0


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def op(fig, name):
    """An operator of the Daz armature, as the panel's button runs it (the armature active, no override)."""
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = fig.arm
    return getattr(bpy.ops.object, name)()


def rest_points(arm):
    mw = arm.matrix_world
    return {b.name: to_daz(mw @ b.head_local) + to_daz(mw @ b.tail_local) for b in arm.data.bones}


def rest_error(a, b):
    """Largest distance (cm) of rest heads and tails, with the bone; a bone missing on either side: inf."""
    worst = (0.0, None)
    for name in set(a) | set(b):
        d = max(abs(x - y) for x, y in zip(a[name], b[name])) if name in a and name in b else float("inf")
        if d > worst[0]:
            worst = (d, name)
    return worst


def heads(arm):
    mw = arm.matrix_world
    return {pb.name: Vector(to_daz(mw @ pb.head)) for pb in arm.pose.bones}


def moved(a, b):
    return max((a[n] - b[n]).length for n in a)


def blend_size(folder, name):
    path = os.path.join(folder, name + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    size = os.path.getsize(path)
    os.remove(path)
    return size


def pose_update(fig, folder):
    """(update, "imported" for a package that is neither, or "refused: <message>"; report)."""
    try:
        r = fig.importer.import_package(folder, bpy.context, subdivision=False)
        return r.get("update") or "imported", r
    except fig.importer.ImportError_ as ex:
        return f"refused: {ex}", {"warnings": []}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    checks, info = {}, {"blender": version, "daz_shapes": daz["info"].get("shapes")}
    rng = random.Random(SEED)
    out_dir = os.path.join(run, f"apply-{version}")
    os.makedirs(out_dir, exist_ok=True)
    count = len(daz["info"].get("shapes") or [])
    checks["shapes_from_daz"] = count == 5

    # ---- acceptance 2: each shape applied against the figure Daz sends at it, and sent back
    sents, skels, truth_v0, poses, rows, combos, objects = [], [], None, None, [], [], None
    for i in range(count):
        truth = Figure(run, f"pkg-v{i}")
        if poses is None:
            poses = [random_pose(rng, a, truth.skel) for a in AMPLITUDES]
        sent, skel = dict(truth.sent), truth.skel
        sents.append(sent)
        skels.append(skel)
        want_rest = rest_points(truth.arm)
        want = []
        for rot in poses:
            truth.put(None, rot)
            want.append((truth.vertices(), truth.bones()))
        if i == 0:
            truth_v0 = want
        fig = Figure(run, "pkg-shape")
        fig.set_shape(sent)
        if i == 0:
            before_bytes = blend_size(out_dir, "before")
        t = time.monotonic()
        applied = op(fig, "dbb_apply_shape") == {"FINISHED"}
        row = {"label": f"v{i}", "applied": applied, "apply_s": round(time.monotonic() - t, 2)}
        if i == 0:
            info["blend_bytes"] = {"dialled": before_bytes, "applied": blend_size(out_dir, "after")}
        row["rest_cm"] = rest_error(rest_points(fig.arm), want_rest)
        fig.skel = skel  # the rest centres and ends are v<i>'s now
        posed = {"vertices": 0.0, "bones": 0.0}
        for k, rot in enumerate(poses):
            fig.put(sent, rot)
            e = errors(fig.vertices(), want[k][0])
            posed["vertices"] = max(posed["vertices"], max(e.values()))
            posed["bones"] = max(posed["bones"], bone_errors(fig.bones(), want[k][1]))
        row["posed_cm"] = posed
        # in the last pose, back to Daz
        exporter = module("exporter")
        pkg, content = os.path.join(out_dir, f"v{i}"), os.path.join(out_dir, f"content-v{i}")
        os.makedirs(content, exist_ok=True)
        rep = exporter.export_to_daz(bpy.context, fig.mesh, content, pkg, pose_name=f"Apply v{i}")
        row["export"] = {"shape_sliders": rep.get("shape", {}).get("sliders"), "warnings": rep.get("warnings", [])[:8],
                         "noted": fig.importer.shapes_not_in_daz(fig.arm) == []}
        if objects is None:
            objects = [[oid, len(o.data.vertices)] for oid, o in fig.objects]
        verts = array.array("f")
        got = fig.vertices()
        for oid, _ in objects:
            for p in got[oid]:
                verts.extend(p)
        vertex_file = os.path.join(os.path.basename(out_dir), f"v{i}.f32")
        with open(os.path.join(run, vertex_file), "wb") as f:
            verts.tofile(f)
        combos.append({"label": f"v{i}", "package": f"pkg-v{i}", "manifest": os.path.join(pkg, "manifest.json"),
                       "sliders": fig.shape_values(), "rotations": poses[-1], "values": {}, "bones": fig.bones(),
                       "mixed": fig.mixed(), "vertex_file": vertex_file,
                       "export": {"shape_sliders": row["export"]["shape_sliders"]}})
        rows.append(row)
        print(f"v{i}: {row}")
    with open(os.path.join(run, f"apply-combos-{version}.json"), "w", encoding="utf-8") as f:
        json.dump({"run": run, "kind": "apply", "objects": objects, "combos": combos}, f)
    info["native"] = rows
    checks["applied"] = bool(rows) and all(r["applied"] for r in rows)
    checks["rest_bones_as_daz_sends"] = bool(rows) and all(r["rest_cm"][0] <= REST_TOL_CM for r in rows)
    checks["posed_as_daz_sends"] = bool(rows) and all(max(r["posed_cm"].values()) <= SHAPE_TOL_CM for r in rows)
    checks["sent_back_with_every_shape_slider"] = bool(rows) and all(
        r["export"]["shape_sliders"] == len(combos[0]["sliders"]) and r["export"]["noted"]
        and not any("shape" in w.lower() for w in r["export"]["warnings"]) for r in rows)
    if count < 2:
        _ext.finish(args, checks, info, os.path.join(run, f"apply-check-{version}.json"))
        return

    # ---- acceptance 2: Rigify, v1
    frames = list(range(1, FRAMES + 1))

    def animated_rigify(name):
        """The figure of package `name` (a fresh scene) with a Rigify rig keyed at random over FRAMES, IK/FK switches
        keyed too: (Figure, rig, rigify_rig module, scene)."""
        f = Figure(run, name)
        addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
        rr = module("rigify_rig")
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 1, FRAMES
        r = bpy.data.objects[rr.add_rigify(bpy.context, f.arm)["rig"]]
        for k in frames:
            random_rigify_pose(r, SEED + k, RIGIFY_AMPLITUDE)
            for pb in r.pose.bones:
                if pb.name.startswith(rr.MECHANISM):
                    continue
                rr._key(pb, k)
                if rr.SWITCH in pb:
                    pb.keyframe_insert(f'["{rr.SWITCH}"]', frame=k)
        sc.frame_set(1)
        return f, r, rr, sc

    def deform(arm):
        return {pb.name: arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() for pb in arm.pose.bones
                if pb.bone.use_deform}

    def deform_error(arm, a, b, joints=None):
        """Largest distance (cm, bone) of points on the bones (head, tail, a side point) between two `deform` records;
        with `joints` (bone names) only those bones' heads."""
        worst = (0.0, None)
        for name, m in a.items():
            if joints is not None and name not in joints:
                continue
            bone = arm.data.bones[name]
            pts = ((0, 0, 0),) if joints is not None else ((0, 0, 0), (0, bone.length, 0), (bone.length, 0, 0))
            for p in (bone.matrix_local @ Vector(v) for v in pts):
                d = ((m @ p) - (b[name] @ p)).length * 100.0
                if d > worst[0]:
                    worst = (d, name)
        return worst

    def switch_all(r, rr, value):
        for pb in r.pose.bones:
            if rr.SWITCH in pb:
                pb[rr.SWITCH] = value
        r.update_tag()  # a custom property set from Python tags nothing (platform-facts.md, Rigify)

    def converted_error(arm, r, rr, sc, value):
        """10.4's measure, every limb at `value` (1 FK, 0 IK): the Daz bones as the rig moves them against their own
        keys (muted by the conversion) at every frame; at IK the heads of the bones the rig moves (the joints: the
        limbs' twist at IK is Rigify's). ((worst cm, where), number of muted curves)."""
        switch_all(r, rr, value)
        joints = {pb.name for pb in rr.followed_bones(arm)} if value == 0.0 else None
        cons = [c for pb in arm.pose.bones for c in pb.constraints if c.name == rr.CONSTRAINT]
        bag = rr._channelbag(arm)
        muted = [fc for fc in (bag.fcurves if bag else []) if fc.mute]
        worst = (0.0, None)
        for k in frames:
            sc.frame_set(k)
            driven = deform(arm)
            for c in cons + muted:
                c.mute = not c.mute
            sc.frame_set(k)
            own = deform(arm)
            for c in cons + muted:
                c.mute = not c.mute
            sc.frame_set(k)
            e = deform_error(arm, own, driven, joints)
            if e[0] > worst[0]:
                worst = (e[0], f"{e[1]}@{k}")
        switch_all(r, rr, 1.0)
        return worst, len(muted)

    def ik_by_bend(arm, r, rr, sc):
        """Recorded, not judged (plan item 26.1's split): at IK the worst joint (cm, where) of the limbs the Daz bones
        bend by STRAIGHT_DEG or more (and of the bones outside the limbs), and of the limbs they hold straighter, where
        Blender's IK solver stops short (platform-facts.md "Rigify and Daz animation")."""
        switch_all(r, rr, 0.0)
        followed = {pb.name for pb in rr.followed_bones(arm)}
        limb_of = {}
        for limb, (up, lo, end) in LIMBS.items():
            for n in (up, lo, end) + tuple(c.name for c in arm.data.bones[end].children_recursive):
                limb_of[n] = limb
        cons = [c for pb in arm.pose.bones for c in pb.constraints if c.name == rr.CONSTRAINT]
        bag = rr._channelbag(arm)
        muted = [fc for fc in (bag.fcurves if bag else []) if fc.mute]
        out = {"bent": (0.0, None), "straight": (0.0, None)}
        for k in frames:
            sc.frame_set(k)
            driven = {n: arm.matrix_world @ arm.pose.bones[n].head for n in followed}
            for c in cons + muted:
                c.mute = not c.mute
            sc.frame_set(k)
            p = arm.pose.bones
            mine = {n: arm.matrix_world @ p[n].head for n in followed}
            straight = {limb for limb, (up, lo, end) in LIMBS.items()
                        if math.degrees((p[lo].head - p[up].head).angle(p[end].head - p[lo].head)) < STRAIGHT_DEG}
            for c in cons + muted:
                c.mute = not c.mute
            for n in followed:
                key = "straight" if limb_of.get(n) in straight else "bent"
                e = (driven[n] - mine[n]).length * 100.0
                if e > out[key][0]:
                    out[key] = (e, f"{n}@{k}")
        sc.frame_set(1)
        switch_all(r, rr, 1.0)
        return out

    def rest_alignment(arm, r, rr):
        """With the rig's action off and every control at rest: how far (cm, bone) the Daz bones are from where they
        rest without the rig (its constraints muted, their own channels at rest; the bones' Daz scales stay on the
        helpers): the controls lined up with the joints."""
        if r.animation_data:
            r.animation_data.action = None
        for pb in r.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        switch_all(r, rr, 1.0)
        bpy.context.view_layer.update()
        with_rig = deform(arm)
        cons = [c for pb in arm.pose.bones for c in pb.constraints if c.name == rr.CONSTRAINT]
        followed = rr.followed_bones(arm)
        saved = [(pb, pb.matrix_basis.copy()) for pb in followed]
        for c in cons:
            c.mute = True
        for pb in followed:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        without = deform(arm)
        for c in cons:
            c.mute = False
        for pb, m in saved:
            pb.matrix_basis = m
        bpy.context.view_layer.update()
        return deform_error(arm, without, with_rig)

    # the baseline: what Apply does to the Rigify rig (bake to the Daz bones, make the rig again, convert back) on the
    # figure Daz sends at v1, the shape not changed
    base_fig, base_rig, rigify_rig, scene = animated_rigify("pkg-v1")
    baked = rigify_rig.bake_to_daz(bpy.context, base_fig.arm)
    rigify_rig.rebuild(bpy.context, base_fig.arm)
    rigify_rig.transfer_animation(bpy.context, base_fig.arm, *baked["frames"])
    baseline = {"fk": converted_error(base_fig.arm, base_rig, rigify_rig, scene, 1.0)[0],
                "ik_joints": converted_error(base_fig.arm, base_rig, rigify_rig, scene, 0.0)[0],
                "ik_by_bend": ik_by_bend(base_fig.arm, base_rig, rigify_rig, scene),
                "rest_alignment": rest_alignment(base_fig.arm, base_rig, rigify_rig)}

    fig, rig, rigify_rig, scene = animated_rigify("pkg-shape")

    def frames_state():
        out = {}
        for k in frames:
            scene.frame_set(k)
            out[k] = (deform(fig.arm), evaluated_vertices(fig.mesh))
        return out

    rig_info = {"unlocked": op(fig, "dbb_unlock_shape") == {"FINISHED"}, "baseline_cm": baseline}
    fig.set_shape(sents[1])
    before = frames_state()
    scene.frame_set(3)
    t = time.monotonic()
    rig_info["applied"] = op(fig, "dbb_apply_shape") == {"FINISHED"}
    rig_info["apply_s"] = round(time.monotonic() - t, 2)
    after = frames_state()
    kept = {"bones": (0.0, None), "vertices": 0.0}
    for k in frames:
        e = deform_error(fig.arm, before[k][0], after[k][0])
        if e[0] > kept["bones"][0]:
            kept["bones"] = (e[0], f"{e[1]}@{k}")
        kept["vertices"] = max(kept["vertices"], max_error(before[k][1], after[k][1]))
    rig_info["kept_cm"] = kept
    converted, rig_info["muted_curves"] = converted_error(fig.arm, rig, rigify_rig, scene, 1.0)
    rig_info["converted_cm"] = converted
    rig_info["ik_joints_cm"] = converted_error(fig.arm, rig, rigify_rig, scene, 0.0)[0]
    rig_info["ik_by_bend_cm"] = ik_by_bend(fig.arm, rig, rigify_rig, scene)
    rig_info["locked"] = fig.importer.shape_lock(fig.arm) == rig.name
    rig_info["blend_bytes"] = blend_size(out_dir, "rigify")
    # IK/FK switching on the rig made again: each limb's main IK control moves it at IK and not at FK
    pbs = rig.pose.bones
    buttons = rigify_rig.snap_buttons(rig)
    scene.frame_set(3)
    rig.animation_data.action = None  # the pose of frame 3 stays; no key puts a moved control back
    limbs = {}
    for _op, props in buttons:
        main_ik = pbs[json.loads(props["ctrl_bones"])[-1]]
        got = {}
        for name, switch in (("ik", 0.0), ("fk", 1.0)):
            pbs[props["prop_bone"]][rigify_rig.SWITCH] = switch
            rig.update_tag()
            bpy.context.view_layer.update()
            h0 = heads(fig.arm)
            saved = main_ik.location.copy()
            main_ik.location = saved + Vector((0.05, 0.0, 0.0))
            bpy.context.view_layer.update()
            got[name] = moved(heads(fig.arm), h0)
            main_ik.location = saved
        limbs[props["prop_bone"]] = got
    switch_all(rig, rigify_rig, 1.0)
    rig_info["limbs_cm"] = limbs
    alignment = rig_info["rest_alignment_cm"] = rest_alignment(fig.arm, rig, rigify_rig)
    info["rigify"] = rig_info
    checks["rigify_applied"] = rig_info["unlocked"] and rig_info["applied"] and rig_info["locked"]
    # after the apply within 10.4's tolerances of what the same bake, rig and conversion give on the figure Daz sends at
    # v1 (the hands' deepest chains carry float32 there, platform-facts.md "Rigify")
    checks["rigify_animation_converted"] = converted[0] <= baseline["fk"][0] + ANIM_TOL_CM and \
        rig_info["muted_curves"] > 0
    checks["rigify_motion_kept"] = kept["bones"][0] <= SHAPE_TOL_CM and kept["vertices"] <= SHAPE_TOL_CM
    # at IK the joints by plan item 26.1's limits, after the apply and in the baseline (plan.md "已答复" 41)
    ik_ok = all(b["bent"][0] <= IK_BENT_TOL_CM and b["straight"][0] <= IK_STRAIGHT_TOL_CM
                for b in (rig_info["ik_by_bend_cm"], baseline["ik_by_bend"]))
    checks["rigify_ik_fk"] = len(buttons) == 4 and ik_ok and \
        all(g["ik"] > MOVED_CM and g["fk"] < STILL_CM for g in limbs.values())
    checks["rigify_controls_aligned"] = alignment[0] <= ALIGN_TOL_CM

    # ---- acceptance 3 with v0 applied: 14.2
    v0 = sents[0]
    fig = Figure(run, "pkg-shape")
    fig.set_shape(v0)
    op(fig, "dbb_apply_shape")
    refused, _r = pose_update(fig, os.path.join(run, "pkg-pose-sent"))
    upd, r = pose_update(fig, os.path.join(run, "pkg-pose-v0"))
    kept = all(abs(fig.shape_values()[k] - v) < 1e-9 for k, v in v0.items())
    entry = {"at_sent": refused[:400], "update": upd, "shape_kept": kept, "warnings": r["warnings"][:8]}
    if upd == "pose":
        got, mixed = fig.vertices(), fig.mixed()
        truth = daz_vertices(os.path.join(run, "truth-pose-v0.json"))
        main_err, mixed_err = 0.0, 0.0
        for oid, verts in got.items():
            skip = set(mixed.get(oid, ()))
            for j, (p, q) in enumerate(zip(verts, truth.get(oid, []))):
                d = max(abs(x - y) for x, y in zip(p, q))
                if j in skip:
                    mixed_err = max(mixed_err, d)
                else:
                    main_err = max(main_err, d)
        entry.update({"error_cm": main_err, "mixed_cm": mixed_err, "mixed": sum(len(v) for v in mixed.values()),
                      "all_objects": all(oid in truth for oid in got)})
    info["pose_update"] = entry
    checks["pose_at_shape_sent_refused"] = refused.startswith("refused:") and "applied in Blender" in refused
    checks["pose_at_v0_taken"] = upd == "pose" and kept and entry.get("all_objects", False) and \
        entry.get("error_cm", float("inf")) <= SHAPE_TOL_CM

    # 12.4: the shirt alone onto the figure with v0 applied
    shirt_id = next(oid for oid, _ in fig.objects if "Shirt" in oid)
    base = Figure(run, "pkg-figure")
    base.set_shape(v0)
    op(base, "dbb_apply_shape")
    # at the shape sent first the shirt is imported on its own, not attached, with a warning naming the apply
    r = base.importer.import_package(os.path.join(run, "pkg-attach-sent"), bpy.context, subdivision=False)
    e = r["objects"].get(shirt_id, {})
    entry = {"at_sent_attached": bool(e.get("attached_to")), "at_sent_warnings": r["warnings"][:4]}
    refused = not e.get("attached_to") and any("not attached" in w and "applied in Blender" in w
                                               for w in r["warnings"])
    if e.get("object") in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[e["object"]])
    try:
        r = base.importer.import_package(os.path.join(run, "pkg-attach-v0"), bpy.context, subdivision=False)
        e = r["objects"].get(shirt_id, {})
        entry["attached"] = (e.get("attached_to") or {}).get("armature") == base.arm.name
        base.put(v0, poses[1])
        shirt = evaluated_vertices(bpy.data.objects[e["object"]]) if e else []
        want = truth_v0[1][0][shirt_id]
        entry["error_cm"] = max_error(shirt, want) if len(shirt) == len(want) else float("inf")
        entry["warnings"] = r["warnings"][:8]
    except base.importer.ImportError_ as ex:
        entry["refused"] = str(ex)[:400]
    info["attach"] = entry
    checks["attach_at_shape_sent_refused"] = refused
    checks["attach_at_v0"] = entry.get("attached", False) and entry.get("error_cm", float("inf")) <= SHAPE_TOL_CM

    # 14.3: a pose control group added to the figure with v0 applied
    group = daz["info"].get("topupGroup")
    full = Figure(run, "pkg-full-v0")
    added = sorted(s["id"] for s in full.arm["dbb_sliders"] if s["key"] == group)
    props = {s["id"]: s["prop"] for s in full.arm["dbb_sliders"]}
    state = {cid: round(rng.uniform(-0.8, 0.8), 3) for cid in added}
    for cid, v in state.items():
        full.arm[props[cid]] = v
    full.put(None, poses[2])
    want = full.vertices()
    fig = Figure(run, "pkg-shape")
    fig.set_shape(v0)
    op(fig, "dbb_apply_shape")
    upd, r = pose_update(fig, os.path.join(run, "pkg-topup-v0"))
    entry = {"group": group, "added": len(added), "update": upd, "warnings": r["warnings"][:8]}
    if upd == "sliders":
        entry["shape_kept"] = all(abs(fig.shape_values()[k] - v) < 1e-9 for k, v in v0.items())
        new = {s["id"]: s["prop"] for s in fig.arm["dbb_sliders"]}
        entry["all_added"] = all(cid in new for cid in added)
        for cid, v in state.items():
            if cid in new:
                fig.arm[new[cid]] = v
        fig.put(v0, poses[2])
        e = errors(fig.vertices(), want)
        entry["error_cm"] = max(e.values())
    info["topup"] = entry
    checks["topup_at_v0"] = upd == "sliders" and bool(added) and entry.get("shape_kept", False) and \
        entry.get("all_added", False) and entry.get("error_cm", float("inf")) <= SHAPE_TOL_CM
    _ext.finish(args, checks, info, os.path.join(run, f"apply-check-{version}.json"))


if __name__ == "__main__":
    main()
