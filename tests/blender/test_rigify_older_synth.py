# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 106 on generated data: Ropeway's Rigify rig on a figure whose limb bones are cut into Bend and Twist
bones, as Genesis 8's and 3's are (synth.genesis_person "genesis38"; here each Twist bone's axis misses the Bend bone's
by TWIST_OFF cm and TWIST_TILT degrees, and metatarsals lie between foot and toe, as on Daz's figures).

- Random poses of the controls: the Bend bones have no turn about their own length and the Twist bones no other, each
  Twist bone, hand, shin, foot and toe is turned as its Rigify bone is, and no limb bone is moved or scaled.
- Random Daz channels, keyed: `transfer_animation` gives every bone the turn and the place it had, `bake_to_daz` the
  channels back, also with the upper arms at or beside 90 degrees; negative control: without what the transfer notes
  down there (rigify_rig.SIDE) some of them are turned otherwise.
- The metatarsals keep their own channels and the toe still turns as its control does.
- The knees, which rest straight here, bend forwards at IK; negative control: without the start bend they do not.
- A figure without these bones is refused, and says for which figures the rig is.

Run: cargo xtask blender-run --version all tests/blender/test_rigify_older_synth.py
No Daz content involved.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import random_rigify_pose, switch_all  # noqa: E402
from dbb_format import package  # noqa: E402

TWIST_OFF, TWIST_TILT = 0.4, 0.4  # cm, degrees: the most measured on Genesis 8 and 3
AMPLITUDES = (10, 25, 45)
STRAIGHT = (90.0, 89.9, 90.2, 89.5, 90.7, 60.0)  # the upper arms' middle angle, a frame each
FRAMES = len(STRAIGHT)
TOL_DEG, TOL_CM = 0.01, 1e-3
LIMBS = ("ShldrBend", "ShldrTwist", "ForearmBend", "ForearmTwist", "Hand", "ThighBend", "ThighTwist", "Shin", "Foot", "Toe")
FREE = {"Bend": "xz", "Twist": "y"}  # the Blender Euler axes a cut bone turns about: Y is along it


def figure():
    """(manifest, objects): the generated Genesis 8 person with Daz's small faults in it."""
    manifest, objects = synth.genesis_person_package("genesis38", a_pose=True)
    fig = next(iter(objects.values()))
    bones, pose = fig["skeleton"], fig["pose"]
    at = {b["name"]: b for b in bones}
    for b in bones:
        if b["name"].endswith("Twist"):
            b["center"] = [b["center"][0], b["center"][1], b["center"][2] + TWIST_OFF]
            aside = (0.0, 0.6, 0.8) if "Thigh" not in b["name"] else (0.6, 0.0, 0.8)
            q = Quaternion(b["orientation"]) @ Quaternion(aside, math.radians(TWIST_TILT))
            b["orientation"] = list(q)
    for s in "lr":
        toe, foot = at[s + "Toe"], at[s + "Foot"]
        middle = [(a + b) / 2.0 for a, b in zip(foot["center"], toe["center"])]
        new = dict(toe, name=s + "Metatarsals", label=s + "Metatarsals", center=middle, end=list(toe["center"]))
        toe["parent"] = new["name"]
        bones.insert(bones.index(toe), new)
        channel = next(p for p in pose if p["bone"] == toe["name"])
        pose.insert(pose.index(channel), dict(channel, bone=new["name"]))
    return manifest, objects


def angle(a, b):
    d = a.to_quaternion().rotation_difference(b.to_quaternion())
    return math.degrees(2.0 * math.atan2(math.hypot(d.x, d.y, d.z), abs(d.w)))


def turn(pb):
    return pb.matrix @ pb.bone.matrix_local.inverted()


def channels(arm, name):
    pb = arm.pose.bones[name]
    m = arm.convert_space(pose_bone=pb, matrix=pb.matrix, from_space="POSE", to_space="LOCAL")
    return m.to_translation(), [math.degrees(v) for v in m.to_euler(pb.rotation_mode)], m.to_scale()


def worst(pairs):
    return max(pairs, key=lambda t: t[0])


def bends(arm, rig, step=0.15):
    """How far forward (cm, -Y in Blender) each knee goes from its line hip to ankle when its foot is raised at IK."""
    out = {}
    for s in (".L", ".R"):
        foot = rig.pose.bones["foot_ik" + s]
        m = foot.bone.matrix_local.copy()
        m.translation.z += step
        foot.matrix = m
        bpy.context.view_layer.update()
        p = s[1].lower()
        hip, knee, ankle = (arm.pose.bones[p + n].head for n in ("ThighBend", "Shin", "Foot"))
        line = ankle - hip
        off = knee - (hip + line * ((knee - hip).dot(line) / line.length_squared))
        out[s] = -off.y * 100.0
        foot.matrix_basis.identity()
    return out


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, "person")
        package.write_package(folder, *figure())

        def fresh():
            bpy.ops.wm.read_factory_settings(use_empty=True)
            importer = _ext.install()
            addon_utils.enable("rigify", default_set=True)
            r = importer.import_package(folder, bpy.context)
            rr = importlib.import_module(_ext.MODULE + ".rigify_rig")
            return rr, bpy.data.objects[next(iter(r["armatures"].values()))]

        # --- poses made with the controls
        rr, arm = fresh()
        added = rr.add_rigify(bpy.context, arm)
        rig = bpy.data.objects[added["rig"]]
        _, follow = rr.plan(arm)
        limbs = [s + n for s in "lr" for n in LIMBS]
        info["knee_start"] = added["knee_start"]
        checks["knees_started"] = added["knee_start"] == ["thigh.L", "thigh.R"]
        locked, turned, still = [], [], []
        for k, amplitude in enumerate(AMPLITUDES):
            random_rigify_pose(rig, 10600 + k, amplitude)
            for s in "lr":  # the metatarsals' own channels stay, under a toe that turns as its control
                arm.pose.bones[s + "Metatarsals"].rotation_euler = (0.2, 0.0, -0.15)
            bpy.context.view_layer.update()
            for n in limbs:
                loc, euler, scale = channels(arm, n)
                kind = n[-4:] if n.endswith("Bend") else n[-5:]
                locked += [(abs(v), f"{n} {a}@{k}") for a, v in zip("xyz", euler) if kind in FREE and a not in FREE[kind]]
                still.append((max(loc.length * 100.0, max(abs(v - 1.0) for v in scale)), f"{n}@{k}"))
                if not n.endswith(("Bend", "ForearmTwist")):
                    turned.append((angle(turn(arm.pose.bones[n]), turn(rig.pose.bones[follow[n]])), f"{n}@{k}"))
        info["locked_axes_deg"], info["turned_off_deg"], info["moved"] = worst(locked), worst(turned), worst(still)
        checks["locked_axes_at_zero"] = worst(locked)[0] <= TOL_DEG
        checks["turned_as_the_controls"] = worst(turned)[0] <= TOL_DEG
        checks["nothing_moved"] = worst(still)[0] <= 1e-4
        euler = arm.pose.bones["lMetatarsals"].rotation_euler
        checks["metatarsals_keep_theirs"] = max(abs(a - b) for a, b in zip(euler, (0.2, 0.0, -0.15))) < 1e-6

        # --- the knees at IK
        rr, arm = fresh()
        rig = bpy.data.objects[rr.add_rigify(bpy.context, arm)["rig"]]
        switch_all(rig, rr, 0.0)
        info["knees_forward_cm"] = bends(arm, rig)
        checks["knees_bend_forward"] = min(info["knees_forward_cm"].values()) > 5.0
        for s in (".L", ".R"):
            rig.pose.bones["MCH-shin_ik" + s].constraints[rr.KNEE_START].mute = True
        info["knees_without_start_cm"] = bends(arm, rig)
        checks["negative_no_start_bend"] = min(info["knees_without_start_cm"].values()) < 1.0

        # --- Daz's channels onto the controls and back
        rr, arm = fresh()
        rng, keyed, before = random.Random(106), {}, {}
        moved = [n for n in rr.plan(arm)[1] if n != "hip"]
        for f in range(1, FRAMES + 1):
            for n in moved:
                pb = arm.pose.bones[n]
                kind = n[-4:] if n.endswith("Bend") else n[-5:]
                pb.rotation_euler = [math.radians(rng.uniform(-40, 40)) if a in FREE.get(kind, "xyz") else 0.0
                                     for a in "xyz"]
                if n.endswith("ShldrBend"):  # an arm turned to the front or back: Daz has two sets of channels for it
                    middle = "XYZ".index(pb.rotation_mode[1])
                    pb.rotation_euler[middle] = math.radians(rng.choice((-1, 1)) * STRAIGHT[f - 1])
                pb.keyframe_insert("rotation_euler", frame=f)
        for f in range(1, FRAMES + 1):
            bpy.context.scene.frame_set(f)
            before[f] = {n: arm.pose.bones[n].matrix.copy() for n in moved}
            keyed[f] = {n: list(arm.pose.bones[n].rotation_euler) for n in moved}
        rig = bpy.data.objects[rr.add_rigify(bpy.context, arm)["rig"]]
        report = rr.transfer_animation(bpy.context, arm)
        info["fk_error_cm"] = [report["fk_error_cm"], report["fk_error_where"]]
        apart = []
        for f in range(1, FRAMES + 1):
            bpy.context.scene.frame_set(f)
            for n in moved:
                a, b = arm.pose.bones[n].matrix, before[f][n]
                apart.append((max(angle(a, b), (a.translation - b.translation).length * 100.0 / TOL_CM * TOL_DEG), f"{n}@{f}"))
        info["transferred_off"] = worst(apart)
        checks["transferred"] = worst(apart)[0] <= TOL_DEG
        sides = [fc for fc in rr._curves(rig) if fc.data_path.endswith(f'["{rr.SIDE}"]')]
        info["side_curves"] = len(sides)
        bpy.context.scene.frame_set(FRAMES)  # nothing to choose there
        for fc in sides:
            fc.mute = True
        for s in "lr":
            rig.pose.bones[f"DBS-{s}ShldrTwist"][rr.SIDE] = 0.0
        alike = []
        for f in range(1, FRAMES + 1):
            bpy.context.scene.frame_set(f)
            alike.append(max(angle(arm.pose.bones[s + "ShldrBend"].matrix, before[f][s + "ShldrBend"]) for s in "lr"))
        for fc in sides:
            fc.mute = False
        info["without_side_deg"] = alike
        checks["negative_no_side"] = max(alike) > 10.0 and alike[-1] <= TOL_DEG
        rr.bake_to_daz(bpy.context, arm)
        back = []
        for f in range(1, FRAMES + 1):
            bpy.context.scene.frame_set(f)
            back += [(math.degrees(abs(a - b)), f"{n}@{f}") for n in moved
                     for a, b in zip(arm.pose.bones[n].rotation_euler, keyed[f][n])]
        info["baked_back_deg"] = worst(back)
        checks["baked_back"] = worst(back)[0] <= TOL_DEG

        # --- a figure that is none of these
        rr, arm = fresh()
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        arm.data.edit_bones.remove(arm.data.edit_bones["lForearmTwist"])
        bpy.ops.object.mode_set(mode="OBJECT")
        info["refused"] = rr.check(arm)
        checks["refused"] = any("not a Genesis 9, 8, 8.1 or 3 armature" in p and "lForearmTwist" in p for p in info["refused"])
    _ext.finish(args, checks, info)


main()
