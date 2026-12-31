# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan items 161 and 162 on generated data: Ropeway's Rigify rig bends the elbows and fingers about Daz's axes, and
the fingers keep Daz's limits.

The stick person (crates/dbb-synth) with its elbows a little behind the line, as Genesis rests, its forearms, fingers and
thumbs turned TURNED degrees about their own length, so that no axis is one Rigify finds by itself, and Daz's limits on them.

- Each finger's own control scaled to 0.7 (which bends the second and third segments) and turned 40 degrees about its X
  axis (the first): every segment turns about its bend channel in Daz, to the side its limits leave more room on; the forearm bent in Daz is the same at IK. Negative control: a rig of version 2, as it was before.
- A rig of version 2 with keys on its controls, the figure sent again: the same at every frame, still version 2, its fingers
  without limits. Negative control: made again with the axes new rigs have.
- Add Rigify turns the limits off but the fingers'; the figure or its pose sent again, and the sidebar's button pressed
  twice, leave it so. A figure whose limits were off keeps none.
- A finger turned too far stops at the limit; what Daz has beyond a limit goes onto the controls and comes back whole
  (match_pose, bake_to_daz): the limit comes after both. Negative control: the limits left on while it is read.

Run: cargo xtask blender-run --version all tests/blender/test_rigify_axes_synth.py
No Daz content involved.
"""

import importlib
import math
import os
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import armature_op, evaluated_vertices, frames_state, kept_error, key_random_rigify, max_error, switch_all  # noqa: E402
from dbb_format import package, pose  # noqa: E402

TURNED = 40.0
FINGERS = {"index": "f_index", "mid": "f_middle", "ring": "f_ring", "pinky": "f_pinky", "thumb": "thumb"}
SEGMENTS = [f"{p}{f}{j}" for p in ("l_", "r_") for f in FINGERS for j in (1, 2, 3)]
FRAMES = 4
TOL_CM = 1e-3
ID = "StickPerson"


def channel_of(name):
    return "y" if "thumb" in name else "z"


def limits_of(name):
    """Daz's, as on Genesis 9: the bend channel to one side mostly, mirrored from hand to hand."""
    lo, hi = (-95.0, 50.0) if "thumb" not in name else (-20.0, 80.0)
    if name.startswith("r_"):
        lo, hi = -hi, -lo
    twist = [-5.0, 5.0]
    return {"x": twist, "y": [lo, hi] if "thumb" in name else [-20.0, 20.0], "z": [-20.0, 20.0] if "thumb" in name else [lo, hi]}


def person(rotations=None):
    """(manifest, objects)."""
    manifest, objects = synth.person_shape_package(None)
    fig = objects[ID]
    bones = {b["name"]: b for b in fig["skeleton"]}
    for p in ("l_", "r_"):
        at = [bones[p + "forearm"]["center"][0], bones[p + "forearm"]["center"][1], -1.0]
        bones[p + "upperarm"]["end"] = bones[p + "forearm"]["center"] = at
    for n in [*SEGMENTS, "l_forearm", "r_forearm"]:
        b = bones[n]
        along = Vector([e - c for e, c in zip(b["end"], b["center"])])
        x = Vector((math.copysign(1.0, along[0]), 0.0, 0.0))  # Daz's X lies along the bone, a thumb's too
        b["orientation"] = list(x.rotation_difference(along) @ Quaternion(x, math.radians(TURNED)))
        if n in SEGMENTS:
            b["rotation_limits"] = limits_of(n)
    for n in ("l_forearm", "l_shin"):
        bones[n]["rotation_limits"] = {"y": [-135.0, 20.0]} if n == "l_forearm" else {"x": [-10.0, 150.0]}
    for c in fig["pose"]:
        c["rotation"] = list((rotations or {}).get(c["bone"], (0.0, 0.0, 0.0)))
    world = pose.world_matrices(fig["skeleton"], fig["pose"], fig["world_matrix"])
    for c in fig["pose"]:
        c["world_matrix"] = [list(row) for row in world[c["bone"]]]
    return manifest, objects


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    scene = bpy.context.scene
    count = [0]
    with tempfile.TemporaryDirectory() as tmp:
        def write(made):
            count[0] += 1
            folder = os.path.join(tmp, f"package-{count[0]}")
            package.write_package(folder, *made)
            return folder

        def load(rotations=None, limits=True, version=None):
            """(importer, rigify_rig, Daz armature, mesh, rig) of a new file."""
            bpy.ops.wm.read_factory_settings(use_empty=True)
            importer = _ext.install()
            addon_utils.enable("rigify", default_set=True)
            rr = importlib.import_module(_ext.MODULE + ".rigify_rig")
            r = importer.import_package(write(person(rotations)), bpy.context)
            arm = bpy.data.objects[r["armatures"][ID]]
            if not limits:
                importer.set_limits(arm, False)
            now = rr.RIG_VERSION
            rr.RIG_VERSION = version or now
            try:
                added = rr.add_rigify(bpy.context, arm)
            finally:
                rr.RIG_VERSION = now
            if bpy.context.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            info.setdefault("daz_limits_off", added["daz_limits_off"])
            return importer, rr, arm, bpy.data.objects[r["objects"][ID]["object"]], bpy.data.objects[added["rig"]]

        def turn(arm, name):
            """The turn of the Daz bone `name` against its parent, in its own rest axes."""
            pb = arm.pose.bones[name]
            at_rest = pb.parent.bone.matrix_local.inverted() @ pb.bone.matrix_local
            return (at_rest.inverted() @ pb.parent.matrix.inverted() @ pb.matrix).to_quaternion()

        def channel(arm, name, letter):
            b = arm.data.bones[name]
            return pose.rest_channel_map([float(v) for v in b["dbb_orientation"]], b.matrix_local.to_3x3())[letter]

        def daz_angle(arm, name, letter):
            """Degrees on Daz's channel `letter`, as the bone is shown."""
            i, sign = channel(arm, name, letter)
            return sign * math.degrees(turn(arm, name).to_euler(arm.pose.bones[name].rotation_mode)[i])

        def curl(arm, rig, size, turned):
            for m in FINGERS.values():
                for s in (".L", ".R"):
                    pb = rig.pose.bones[f"{m}.01_master{s}"]
                    pb.rotation_mode = "XYZ"
                    pb.scale, pb.rotation_euler = (1.0, size, 1.0), (math.radians(turned), 0.0, 0.0)
            bpy.context.view_layer.update()

        def off_axis(arm):
            """(the most degrees a segment turns beside its bend channel, segments that turn the wrong way or not at all)."""
            most, wrong = (0.0, ""), []
            for n in SEGMENTS:
                axis, angle = turn(arm, n).to_axis_angle()
                if angle > math.pi:
                    axis, angle = -axis, 2 * math.pi - angle
                i, sign = channel(arm, n, channel_of(n))
                most = max(most, (math.degrees(math.acos(min(1.0, abs(axis[i])))), n))
                lo, hi = limits_of(n)[channel_of(n)]
                if angle < math.radians(3) or (axis[i] * sign > 0.0) != (hi > -lo):
                    wrong.append(n)
            return [round(most[0], 3), most[1]], wrong

        def elbow(rr, arm, mesh, rig):
            """How far (cm) the skin is at IK from where Daz's elbows, bent 50 degrees, have it."""
            for n, deg in (("l_forearm", -50.0), ("r_forearm", 50.0)):
                i, sign = channel(arm, n, "y")
                arm.pose.bones[n].rotation_euler[i] = math.radians(deg) * sign
            cons = [c for pb in arm.pose.bones for c in pb.constraints if c.name == rr.CONSTRAINT]
            for c in cons:
                c.mute = True
            want = evaluated_vertices(mesh)
            for c in cons:
                c.mute = False
            rr.match_pose(bpy.context, arm)
            switch_all(rig, rr, 0.0)
            bpy.context.view_layer.update()
            return max_error(evaluated_vertices(mesh), want)

        # ---- the axes, and what the rigs before had
        importer, rr, arm, mesh, rig = load()
        checks["version"] = rig["dbb_rigify_version"] == rr.RIG_VERSION == 3
        curl(arm, rig, 0.7, 40.0)
        info["off_axis"], info["wrong_way"] = off_axis(arm)
        checks["fingers_about_daz_axis"] = info["off_axis"][0] < 1.0 and not info["wrong_way"]
        curl(arm, rig, 1.0, 0.0)
        info["elbow_cm"] = elbow(rr, arm, mesh, rig)
        checks["elbow_as_daz"] = info["elbow_cm"] < 0.03
        importer, rr, arm, mesh, rig = load(version=2)
        curl(arm, rig, 0.7, 40.0)
        info["negative_off_axis"], info["negative_wrong_way"] = off_axis(arm)
        curl(arm, rig, 1.0, 0.0)
        info["negative_elbow_cm"] = elbow(rr, arm, mesh, rig)
        checks["negative_axes"] = info["negative_off_axis"][0] > 20.0 and info["negative_elbow_cm"] > 0.1

        # ---- a rig from before, with keys, sent again
        def again(keep):
            importer, rr, arm, mesh, rig = load(version=2)
            importer.set_limits(arm, False)  # as Add Rigify left them then
            frames = list(range(1, FRAMES + 1))
            key_random_rigify(rig, rr, 161, frames, 15.0)
            for k in frames:
                for f, m in enumerate(FINGERS.values()):
                    for s in (".L", ".R"):
                        pb = rig.pose.bones[f"{m}.01_master{s}"]
                        pb.scale = (1.0, 0.65 + 0.07 * ((k + f) % 4), 1.0)
                        pb.keyframe_insert("scale", frame=k)
            scene = bpy.context.scene
            before = frames_state(arm, mesh, scene, frames)
            real = rr.rebuild
            if not keep:
                rr.rebuild = lambda context, daz_rig, same_axes=False: real(context, daz_rig)
            try:
                r = importer.import_package(write(person()), bpy.context, update_figure=True)
            finally:
                rr.rebuild = real
            return (r.get("update"), rig["dbb_rigify_version"], importer.limits_state(arm, True)), kept_error(
                arm, before, frames_state(arm, mesh, scene, frames))

        info["sent_again"], info["sent_again_error"] = again(True)
        checks["old_rig_sent_again"] = info["sent_again"] == ("shape", 2, False) and info["sent_again_error"]["vertices"] < TOL_CM
        info["negative_sent_again"], info["negative_sent_again_error"] = again(False)
        checks["negative_sent_again"] = info["negative_sent_again_error"]["vertices"] > 0.1

        # ---- which limits are on
        importer, rr, arm, mesh, rig = load()

        def states():
            return importer.limits_state(arm), importer.limits_state(arm, False), importer.limits_state(arm, True)

        fingers_only = (False, False, True)
        seen = info["states"] = {"added": states()}
        importer.import_package(write(synth.pose_update_package(*person())), bpy.context)
        seen["pose sent"] = states()
        importer.import_package(write(person()), bpy.context, update_figure=True)
        seen["sent again"] = states()
        armature_op(arm, "dbb_toggle_limits")
        seen["button"] = states()
        armature_op(arm, "dbb_toggle_limits")
        seen["button again"] = states()
        checks["only_the_fingers_limits"] = seen.pop("button") == (True, True, True) and set(seen.values()) == {fingers_only}
        checks["limits_off_counted"] = info["daz_limits_off"] == 2

        # ---- a finger past its limit
        name, m = "l_index2", "f_index.02.L"
        control = rig.pose.bones[m]
        switch_all(rig, rr, 1.0)
        control.rotation_mode = "XYZ"
        control.rotation_euler = (math.radians(120), 0.0, 0.0)
        bpy.context.view_layer.update()
        info["stops_at"] = daz_angle(arm, name, "z")
        checks["stops_at_the_limit"] = abs(info["stops_at"] + 95.0) < 0.01
        control.rotation_euler = (0.0, 0.0, 0.0)

        def beyond():
            """Daz's channel at 110 degrees (limit 95), onto the controls and back: what the bone's own channel has then."""
            i, sign = channel(arm, name, "z")
            pb = arm.pose.bones[name]
            pb.rotation_euler = (0.0, 0.0, 0.0)
            pb.rotation_euler[i] = math.radians(-110.0) * sign
            rr.match_pose(bpy.context, arm)
            pb.rotation_euler = (0.0, 0.0, 0.0)
            shown = daz_angle(arm, name, "z")
            rr.bake_to_daz(bpy.context, arm)
            return round(shown, 3), round(sign * math.degrees(pb.rotation_euler[i]), 3)

        info["beyond"] = beyond()
        checks["beyond_the_limit_and_back"] = abs(info["beyond"][0] + 95.0) < 0.01 and abs(info["beyond"][1] + 110.0) < 0.01
        real = importer.LIMITS_CONSTRAINT
        for c in [c for pb in arm.pose.bones for c in pb.constraints if c.name == real]:
            c.name = "Another"
        info["negative_beyond"] = beyond()
        checks["negative_beyond"] = abs(info["negative_beyond"][1] + 110.0) > 1.0

        # ---- limits off before: none stay
        importer, rr, arm, mesh, rig = load(limits=False)
        info["off_before"] = states_of = importer.limits_state(arm), importer.limits_state(arm, True)
        checks["off_before_stays_off"] = states_of == (False, False)

    _ext.finish(args, checks, info)


main()
