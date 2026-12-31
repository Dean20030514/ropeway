# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 83 with Ropeway's Rigify rig: a figure sent again with another shape, posed by its controls.

Run: cargo xtask blender-run --version all tests/blender/test_resend_rigify_synth.py
No Daz content involved: the stick person with shape sliders (synth.person_shape_package) given Ropeway's Rigify rig,
its controls keyed at random over FRAMES frames (each limb at IK or FK at random), then updated to a random shape:
- A: the rig is the same object with its action, key for key, and what the user did on it: a constraint, a property
  and its driver, a hidden bone collection, an NLA track, an object on a control, the rig object moved; at every frame
  the figure shows what the figure imported at the new shape shows with a new Rigify rig playing the same action
  (KEPT_TOL_CM);
- B: the rig is the one add_rigify makes for the figure sent at that shape (as test_shape_rigify_synth.py measures);
  one metarig, the shape locked;
- C: with bones Daz scales (a character's proportions, baked in): at FK every Daz bone is turned as before, scaled as
  Daz has it, and where a whole import at the same turns puts it;
- D: one undo step takes the update back;
- negative controls: the rig not made again; the controls not given their part of the new scales.
"""

import importlib
import os
import random
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import (curves_of, deform_error, deform_matrices, frames_state, kept_error, key_random_rigify,  # noqa: E402
                     random_rigify_pose, switch_all)
from dbb_format import package, pose  # noqa: E402

KEPT_TOL_CM = 5e-3  # as test_shape_rigify_synth.py: Rigify's own bones differ by up to 1e-3 cm when made again
REST_TOL_CM = 1e-3
RED = 0.1
FRAMES = 6
AMPLITUDE = 20.0
SCALES = {"head": 1.2, "l_forearm": 0.9, "r_forearm": 0.9, "l_hand": 1.1, "r_hand": 1.1, "l_shin": 1.08, "r_shin": 1.08}


def main():
    args = _ext.script_args()
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    rigify_rig = importlib.import_module(_ext.MODULE + ".rigify_rig")
    resend = importlib.import_module(_ext.MODULE + ".resend")
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-resend-rigify-")
    seed = int(args.get("seed", 83))  # -- --seed N: other random shapes and poses
    rng = random.Random(seed)
    v1 = {cid: rng.uniform(-1.0, 1.0) for cid in synth.PERSON_SHAPE_OWN}
    info["v1"] = v1
    scene = bpy.context.scene
    count = [0]

    def write(own, scales=None):
        """The package of the stick person at `own`; with `scales` (bone -> general scale) baked, as Daz sends it
        without the shape groups."""
        manifest, objects = synth.person_shape_package(own)
        if scales is not None:
            fig = objects["StickPerson"]
            fig.update(morphs=[], controls=[], driven_pivots=[], scale_channels=[], offset_channels=[])
            for p in fig["pose"]:
                p["general_scale"] = scales.get(p["bone"], 1.0)
            world = pose.world_matrices(fig["skeleton"], fig["pose"], fig["world_matrix"])
            for p in fig["pose"]:
                p["world_matrix"] = [list(row) for row in world[p["bone"]]]
        count[0] += 1
        folder = os.path.join(tmp, f"package-{count[0]}")
        package.write_package(folder, manifest, objects)
        return folder

    def load(own, scales=None, rigify=True):
        r = importer.import_package(write(own, scales), bpy.context)
        arm = bpy.data.objects[r["armatures"]["StickPerson"]]
        f = {"arm": arm, "mesh": bpy.data.objects[r["objects"]["StickPerson"]["object"]], "warnings": r["warnings"],
             "collection": r["collection"]}
        if rigify:
            f["rig"] = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
            bpy.ops.object.mode_set(mode="OBJECT")
        return f

    def update(own, scales=None):
        return importer.import_package(write(own, scales), bpy.context, update_figure=True)

    def remove(f):
        for o in list(bpy.data.collections[f["collection"]].objects):
            bpy.data.objects.remove(o)

    def used():
        """How many data-blocks with users (Rigify leaves a copy of its metarig without any each time)."""
        return {n: sum(x.users > 0 for x in getattr(bpy.data, n)) for n in ("objects", "meshes", "armatures", "actions",
                                                                            "collections")}

    def rest_error(f):
        """With every control at rest and no action: how far (cm) the Daz bones are from their rest."""
        rig = f["rig"]
        if rig.animation_data:
            rig.animation_data.action = None
            for t in rig.animation_data.nla_tracks:
                t.mute = True
        for pb in rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        return max(((pb.matrix - pb.bone.matrix_local) @ Vector(p)).length * 100.0 for pb in f["arm"].pose.bones
                   for p in ((0, 0, 0), (0, 0.1, 0), (0.1, 0, 0)))

    def rig_error(a, b):
        """How far (cm) points 10 cm along the axes of the rest bones of the rigs `a` and `b` are apart, and where."""
        names = set(a.data.bones.keys())
        if names != set(b.data.bones.keys()):
            return float("inf"), sorted(names ^ set(b.data.bones.keys()))[:5]
        return max((max(((a.matrix_world @ a.data.bones[n].matrix_local) @ Vector(p)
                         - (b.matrix_world @ b.data.bones[n].matrix_local) @ Vector(p)).length * 100.0
                        for p in ((0, 0, 0), (0, 0.01, 0), (0.01, 0, 0))), n) for n in names)

    def curves(id_data):
        return [(fc.data_path, fc.array_index, [list(kp.co) for kp in fc.keyframe_points]) for fc in curves_of(id_data)]

    def rigify_state(rig):
        """What the user did on the controls, item by item."""
        ad = rig.animation_data
        head, prop = rig.pose.bones["head"], bpy.data.objects["Held"]
        c = head.constraints.get("Mine")
        return {"action": ad.action.name, "fake": ad.action.use_fake_user, "curves": curves(rig),
                "constraint": [head.constraints.find("Mine") == len(head.constraints) - 1, c and c.type,
                               c and c.target and c.target.name, c and c.subtarget, c and round(c.influence, 6)],
                "property": [rig.pose.bones["torso"].get("mine"),
                             rig.pose.bones["torso"].id_properties_ui("mine").as_dict()["max"]],
                "driver": [(fc.driver.expression, fc.driver.variables[0].targets[0].id.name) for fc in ad.drivers
                           if fc.data_path.endswith('["mine"]')],
                "nla": [(t.name, t.mute, [(s.name, s.frame_start, s.frame_end, s.blend_type, s.influence, s.action.name)
                                          for s in t.strips]) for t in ad.nla_tracks],
                "blend": [ad.action_blend_type, ad.action_influence],
                "collections": {x.name: x.is_visible for x in rig.data.collections_all},
                "held": [prop.parent.name, prop.parent_bone, [list(r) for r in prop.matrix_basis],
                         [list(r) for r in prop.matrix_parent_inverse]],
                "lock": list(head.lock_location), "note": rig.get("note"), "hidden": rig.hide_get(),
                "modes": {pb.name: pb.rotation_mode for pb in rig.pose.bones}}

    def make_mine(rig):
        head, torso = rig.pose.bones["head"], rig.pose.bones["torso"]
        c = head.constraints.new("COPY_ROTATION")
        c.name, c.target, c.subtarget, c.influence = "Mine", rig, "torso", 0.0
        head.lock_location = (True, False, True)
        torso["mine"] = 0.7
        torso.id_properties_ui("mine").update(min=0.0, max=3.0)
        d = torso.driver_add('["mine"]').driver
        v = d.variables.new()
        v.name = "a"
        v.targets[0].id, v.targets[0].data_path = rig, 'pose.bones["head"].location[0]'
        d.expression = "a + 0.25"
        next(x for x in rig.data.collections_all if x.is_visible).is_visible = False
        ad = rig.animation_data
        ad.action.name = "Mine"
        t = ad.nla_tracks.new()
        t.name = "Mine"
        s = t.strips.new("Mine", 40, ad.action)
        s.blend_type, s.influence = "ADD", 0.5
        s.use_animated_influence = False
        t.mute = True
        rig["note"] = "mine"
        o = bpy.data.objects.new("Held", None)
        scene.collection.objects.link(o)
        o.parent, o.parent_type, o.parent_bone = rig, "BONE", "head"
        o.location = (0.1, 0.0, 0.2)

    # A: an animated rig
    f = load(None)
    rig = f["rig"]
    frames = list(range(1, FRAMES + 1))
    key_random_rigify(rig, rigify_rig, seed, frames, AMPLITUDE)
    make_mine(rig)
    scene.frame_set(3)
    before = rigify_state(rig)
    start = frames_state(f["arm"], f["mesh"], scene, frames)
    scene.frame_set(3)
    counts = used()
    r = update(v1)
    info["warnings"] = r["warnings"]
    checks["updated"] = r.get("update") == "shape" and not r["warnings"]
    checks["same_rig_object"] = f["arm"].get("dbb_rigify") == rig.name and bpy.data.objects.get(rig.name) is rig
    after = rigify_state(rig)
    info["rigify_changed"] = {k: [str(before[k])[:200], str(after[k])[:200]] for k in before if before[k] != after[k]}
    checks["rigify_kept"] = not info["rigify_changed"]
    info["counts"] = {n: [v, used()[n]] for n, v in counts.items() if v != used()[n]}
    checks["nothing_more"] = not info["counts"]
    checks["locked"] = importer.shape_lock(f["arm"]) == rig.name
    checks["one_metarig"] = sum(o.type == "ARMATURE" and getattr(o.data, "rigify_target_rig", None) is rig
                                for o in bpy.data.objects) == 1
    got = frames_state(f["arm"], f["mesh"], scene, frames)
    g = load(v1)
    g["rig"].animation_data_create().action = rig.animation_data.action
    g["rig"].animation_data.action_slot = rig.animation_data.action_slot
    want = frames_state(g["arm"], g["mesh"], scene, frames)
    info["as_imported"] = kept_error(f["arm"], want, got)
    checks["as_imported"] = info["as_imported"]["bones"][0] < KEPT_TOL_CM and \
        info["as_imported"]["vertices"] < KEPT_TOL_CM
    info["shape_matters_cm"] = kept_error(f["arm"], start, got)["vertices"]
    checks["shape_matters"] = info["shape_matters_cm"] > RED
    info["rig_vs_import"] = rig_error(rig, g["rig"])
    checks["rig_as_imported"] = info["rig_vs_import"][0] < REST_TOL_CM
    remove(g)
    # the rig object moved by the user: it, and the figure with it, stays moved
    rig.location.x += 0.5
    scene.frame_set(2)
    was = deform_matrices(f["arm"])
    update(v1)
    scene.frame_set(2)
    info["moved_rig_cm"] = deform_error(f["arm"], was, deform_matrices(f["arm"]))
    checks["moved_rig_stays"] = info["moved_rig_cm"][0] < KEPT_TOL_CM and abs(rig.location.x - 0.5) < 1e-6
    rig.location.x -= 0.5
    info["rest_cm"] = rest_error(f)
    checks["controls_at_rest"] = info["rest_cm"] < KEPT_TOL_CM
    remove(f)

    # C: bones Daz scales
    def joints(arm):
        """Daz bone -> what moves it from its parent, both at rest in armature space: (its turn, its scale, how far its
        head leaves its joint, cm)."""
        deform = {pb.name: pb.matrix @ pb.bone.matrix_local.inverted() for pb in arm.pose.bones}
        out = {}
        for pb in arm.pose.bones:
            m = deform[pb.name] if pb.parent is None else deform[pb.parent.name].inverted() @ deform[pb.name]
            head = pb.bone.head_local
            out[pb.name] = m.to_quaternion().to_matrix(), sum(m.to_scale()) / 3.0, (m @ head - head) * 100.0
        return out

    def apart(a, b, scales):
        """The largest difference of two joints() records: turn (matrix element), scale (`b`'s against `scales`; the
        stick person's bones inherit their parent's), head (cm), each with its bone."""
        return [max((max(abs(x - y) for p, q in zip(a[n][0], b[n][0]) for x, y in zip(p, q)), n) for n in a),
                max((abs(b[n][1] - scales.get(n, 1.0)), n) for n in a), max(((a[n][2] - b[n][2]).length, n) for n in a)]

    def scaled(scales, label):
        """The figure `f` at v1, posed at random at FK, updated to the bone scales `scales`, then back: joints() records
        apart."""
        random_rigify_pose(f["rig"], seed + 5, AMPLITUDE)
        switch_all(f["rig"], rigify_rig, 1.0)
        for pb in f["rig"].pose.bones:
            pb.location = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        before = joints(f["arm"])
        r = update(v1, scales)
        info[label + "_controls"] = r["objects"]["StickPerson"]["updated"]["rigify"]["moved_controls"]
        bpy.context.view_layer.update()
        info[label] = apart(before, joints(f["arm"]), scales)
        update(v1, {})
        bpy.context.view_layer.update()
        info[label + "_back"] = apart(before, joints(f["arm"]), {})
        return info[label]

    f = load(v1, {})
    turn, scale, head = scaled(SCALES, "scaled")
    checks["scaled_as_posed"] = turn[0] < 1e-4 and scale[0] < 1e-4 and head[0] < KEPT_TOL_CM
    turn, scale, head = info["scaled_back"]
    checks["scaled_and_back"] = turn[0] < 1e-4 and scale[0] < 1e-4 and head[0] < KEPT_TOL_CM
    # Rigify bends its neck between the neck and head controls: scaled while bent, it comes out turned a little
    turn, scale, head = scaled(dict(SCALES, neck1=1.05), "scaled_neck")
    checks["scaled_neck_near"] = turn[0] < 0.05 and scale[0] < 1e-3 and head[0] < KEPT_TOL_CM
    real = resend._Rigify._for_scales
    resend._Rigify._for_scales = lambda self, context, old, new: {}
    try:
        turn, scale, head = scaled(SCALES, "negative_scales")
    finally:
        resend._Rigify._for_scales = real
    checks["negative_scales"] = scale[0] > 0.05
    remove(f)

    # D: one undo step, and the rig not made again
    s = load(None)
    random_rigify_pose(s["rig"], seed + 7, AMPLITUDE)
    names = [s["arm"].name, s["rig"].name]
    pose_before = deform_matrices(s["arm"])
    heads = {b.name: b.head_local.copy() for b in s["rig"].data.bones}
    bpy.ops.ed.undo_push(message="before")
    update(v1)
    bpy.ops.ed.undo_push(message="Update")
    moved = max((s["rig"].data.bones[n].head_local - h).length for n, h in heads.items()) * 100.0
    bpy.ops.ed.undo()
    arm, rig = (bpy.data.objects[n] for n in names)
    bpy.context.view_layer.update()
    back = max((rig.data.bones[n].head_local - h).length for n, h in heads.items()) * 100.0
    info["undo"] = [moved, back, deform_error(arm, pose_before, deform_matrices(arm))]
    checks["one_undo_step"] = moved > RED and back == 0.0 and info["undo"][2][0] < 1e-6
    n = {"arm": arm, "rig": rig}
    real = rigify_rig.rebuild
    rigify_rig.rebuild = lambda context, daz_rig, same_axes=False: {}
    try:
        update(v1)
    finally:
        rigify_rig.rebuild = real
    info["negative_not_rebuilt_cm"] = rest_error(n)
    checks["negative_not_rebuilt"] = info["negative_not_rebuilt_cm"] > RED

    _ext.finish(args, checks, info, *([args["out"]] if "out" in args else []))


if __name__ == "__main__":
    main()
