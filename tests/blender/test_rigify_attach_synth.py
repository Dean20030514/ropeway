# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 14.1 on generated data: a shirt Daz sends without its figure is attached to a figure that Ropeway's Rigify
control rig poses (rigify_rig.add_rigify), and follows the controls exactly as a shirt imported together with the
figure follows the same pose of the Daz bones: 3 poses of the controls (random rotations, IK and FK mixed). Its own
bone (l_cuff) follows the Daz bones, with a warning that the Rigify rig has no control for it. A figure deformed by a
Rigify rig Ropeway did not make is not attached, and the warning says why. Negative control: the shirt imported on its
own does not follow the controls.

Run: cargo xtask blender-run --version all tests/blender/test_rigify_attach_synth.py
No Daz content involved (synth.person_*).
"""

import os
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error, pose_matrices, random_rigify_pose, set_pose_matrices, to_daz  # noqa: E402
from dbb_format import package  # noqa: E402

# Blender keeps positions in single precision metres: at the shirt's height (1.4 m) one step of a float32 is 1.2e-5 cm,
# and the reference pose is copied through float32 matrices (2-3e-5 cm measured); the cube tests' 1e-5 cm holds for
# points within 0.25 m of the origin
TOL_CM = 1e-4
AMPLITUDES = (10, 20, 35)  # degrees: one pose of the controls each
FIGURE_BONES = [b["name"] for b in synth.person_figure()["skeleton"]]  # parents first


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    return importer


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def with_rigify(importer, figure):
    """The stick person imported and given Ropeway's Rigify rig: (armature, figure mesh, Rigify rig)."""
    r = importer.import_package(figure, bpy.context)
    arm = bpy.data.objects[r["armatures"]["StickPerson"]]
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    rig = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
    return arm, bpy.data.objects[r["objects"]["StickPerson"]["object"]], rig


def pose_controls(rig, k):
    random_rigify_pose(rig, 1400 + k, AMPLITUDES[k])


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        whole = write(tmp, "whole", *synth.person_package(shirt=True))
        figure = write(tmp, "figure", *synth.person_package())
        alone = write(tmp, "alone", *synth.person_shirt_alone_package())

        # A: the person with Ropeway's Rigify rig, then the shirt alone; the controls make 3 poses
        importer = fresh()
        arm, body, rig = with_rigify(importer, figure)
        r = importer.import_package(alone, bpy.context)
        shirt = bpy.data.objects[r["objects"]["PersonShirt"]["object"]]
        info["attach_report"] = {k: r[k] for k in ("warnings", "armatures", "collection")}
        checks["attached"] = r["objects"]["PersonShirt"].get("attached_to") == {
            "figure": body.name, "armature": arm.name} and r["armatures"] == {}
        checks["bound_to_daz_armature"] = shirt.parent == arm and [
            m.object for m in shirt.modifiers if m.type == "ARMATURE"] == [arm]
        checks["own_bone_added"] = "l_cuff" in arm.data.bones and "l_cuff" not in rig.data.bones
        checks["warns_own_bones_without_controls"] = any(
            "l_cuff" in w and "Rigify" in w for w in r["warnings"]) and len(r["warnings"]) == 1
        checks["rigify_still_drives"] = all(
            arm.pose.bones[n].constraints and arm.pose.bones[n].constraints[0].name == "DBB Rigify"
            for n in FIGURE_BONES)
        at_rest = evaluated_vertices(shirt)
        posed = []
        for k in range(len(AMPLITUDES)):
            pose_controls(rig, k)
            posed.append({"bones": pose_matrices(arm, FIGURE_BONES), "shirt": evaluated_vertices(shirt),
                          "sleeve_fix": shirt.data.shape_keys.key_blocks["SleeveFix"].value})
        moved = [max_error(p["shirt"], at_rest) for p in posed]
        info["shirt_moved_cm"] = moved
        checks["controls_move_the_shirt"] = min(moved) > 1.0
        info["sleeve_fix"] = [p["sleeve_fix"] for p in posed]
        checks["sleeve_fix_follows"] = max(info["sleeve_fix"]) > 0.05

        # B: the person and the shirt in one package, no Rigify, the Daz bones given the same 3 poses
        importer = fresh()
        r = importer.import_package(whole, bpy.context)
        arm_b = bpy.data.objects[r["armatures"]["StickPerson"]]
        shirt_b = bpy.data.objects[r["objects"]["PersonShirt"]["object"]]
        for k, p in enumerate(posed):
            copied = set_pose_matrices(arm_b, p["bones"])
            err = max_error(evaluated_vertices(shirt_b), p["shirt"])
            fix = shirt_b.data.shape_keys.key_blocks["SleeveFix"].value
            info[f"pose{k}"] = {"error_cm": err, "bone_copy_m": copied, "sleeve_fix": [fix, p["sleeve_fix"]]}
            checks[f"pose{k}_as_without_rigify"] = err < TOL_CM and copied < 1e-6 and abs(fix - p["sleeve_fix"]) < 1e-6

        # a figure deformed by a Rigify rig Ropeway did not make (its mesh bound to the generated rig): not attached
        importer = fresh()
        arm, body, rig = with_rigify(importer, figure)
        for m in body.modifiers:
            if m.type == "ARMATURE":
                m.object = rig
        r = importer.import_package(alone, bpy.context)
        info["foreign_rigify_warnings"] = r["warnings"]
        checks["foreign_rigify_not_attached"] = "attached_to" not in r["objects"]["PersonShirt"] and any(
            "imported on its own" in w and f"Rigify rig {rig.name}" in w for w in r["warnings"])

        # root plan item 108: a figure another one holds goes on following its hand, on a rig that is rebuilt too
        for rebuilt in (False, True):
            importer = fresh()
            hand = bpy.data.objects.new("Holder", bpy.data.armatures.new("Holder"))
            bpy.context.scene.collection.objects.link(hand)
            bpy.context.view_layer.objects.active = hand
            bpy.ops.object.mode_set(mode="EDIT")
            bone = hand.data.edit_bones.new("hand")
            bone.head, bone.tail = (0.2, 0, 1), (0.4, 0, 1.1)
            bpy.ops.object.mode_set(mode="OBJECT")
            r = importer.import_package(figure, bpy.context)
            arm = bpy.data.objects[r["armatures"]["StickPerson"]]
            body = bpy.data.objects[r["objects"]["StickPerson"]["object"]]
            world = Matrix.Translation((0.5, 0.1, 0.2)) @ Matrix.Rotation(0.4, 4, "Z")
            arm.parent, arm.parent_type, arm.parent_bone = hand, "BONE", "hand"
            bpy.context.view_layer.update()
            arm.matrix_world = world
            bpy.context.view_layer.update()
            held = evaluated_vertices(body)
            rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
            rig = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
            if rebuilt:
                rig = bpy.data.objects[rigify_rig.rebuild(bpy.context, arm)["rig"]]
            bpy.context.view_layer.update()
            there = max_error(evaluated_vertices(body), held)
            pb = hand.pose.bones["hand"]
            pb.rotation_mode = "XYZ"
            pb.location, pb.rotation_euler = (0.1, 0.2, 0.3), (0.5, 0.2, 0.9)
            bpy.context.view_layer.update()
            move = hand.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() @ hand.matrix_world.inverted()
            want = [to_daz(move @ (Vector((x, -z, y)) / 100)) for x, y, z in held]
            name = "held_rebuilt" if rebuilt else "held"
            info[name] = [there, max_error(evaluated_vertices(body), want), max_error(held, want)]
            checks[name + "_follows_the_hand"] = info[name][0] < 1e-3 and info[name][1] < 1e-3 and info[name][2] > 1.0

        # negative control: the shirt on its own (matching removed) does not follow the controls
        importer = fresh()
        arm, body, rig = with_rigify(importer, figure)
        saved = importer.find_fitted_figure
        importer.find_fitted_figure = lambda context, fitted: (None, None, "matching removed")
        try:
            r = importer.import_package(alone, bpy.context)
        finally:
            importer.find_fitted_figure = saved
        shirt = bpy.data.objects[r["objects"]["PersonShirt"]["object"]]
        pose_controls(rig, 0)
        info["negative_error_cm"] = max_error(evaluated_vertices(shirt), posed[0]["shirt"])
        checks["negative_on_its_own"] = info["negative_error_cm"] > 1.0

    _ext.finish(args, checks, info)


main()
