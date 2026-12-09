# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 6 acceptance, Blender side: pose an imported Genesis 9 and record what its correctives read.

Imports pkg-rest of a tests/daz/jcm_g9.dsa export run, then records poses for tests/daz/jcm_g9.dsa (mode "check")
to apply in Daz: native poses (Daz channels set on the Daz bones: random poses, and one pose per spline key reading a
bone, at the key with the largest value) and Rigify poses (random rotations of the controls, random IK/FK and IK
targets, after "Add Rigify Control Rig"). For each pose it writes the Daz channels of every figure bone (from the
evaluated armature, constraints and drivers included) and the value of every exported root control: the shape key
of each corrective, the channel of each driven channel. Blender's limits are off, as jcm_g9.dsa turns Daz's off on the
channels it sets (plan item 17.3 adds them to the import).

Run: python -I tools/blender_run.py tests/blender/check_jcm.py -- --run work/daz-runs/<export run>
Writes jcm-poses-<Blender version>.json into the run folder.
"""

import json
import math
import os
import random
import sys

import addon_utils
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes, package, pose  # noqa: E402

RANDOM_NATIVE = 16
RIGIFY_POSES = 24
SKIP_PREFIXES = ("ORG-", "MCH-", "DEF-", "DBB-", "VIS_")


def spline_targets(controls):
    """(bone, axis, x) per spline input that reads a bone: x the key with the largest |value| (degrees)."""
    out = []
    for c in controls:
        for inp in c["inputs"]:
            src = inp["source"]
            if inp["op"] == "spline" and "bone" in src:
                x, _ = max(inp["keys"], key=lambda k: abs(k[1]))
                if (src["bone"], src["axis"], x) not in out:
                    out.append((src["bone"], src["axis"], x))
    return out


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    importer = _ext.install()
    exporter = sys.modules[_ext.MODULE + ".exporter"]
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    checks, info = {}, {}
    folder = os.path.join(run, "pkg-rest")
    rec = next(o for o in package.read_package(folder).object_list()
               if o["type"] == "figure" and not o["conform_target"])
    report = importer.import_package(folder, bpy.context)
    # jcm_g9.dsa turns Daz's limits off on the channels it sets; Blender's too (plan item 17.3)
    info["limits_off"] = importer.set_limits(bpy.data.objects[report["armatures"][rec["id"]]], False)
    info["drivers"] = report["objects"][rec["id"]].get("drivers")
    info["warnings"] = report["warnings"][:40]
    info["timings"] = report["timings"]
    arm = bpy.data.objects[report["armatures"][rec["id"]]]
    mesh = bpy.data.objects[report["objects"][rec["id"]]["object"]]
    bones = {b["name"]: b for b in rec["skeleton"]}
    driven = {(d["bone"], d["channel"], d["axis"]) for d in rec["driven_channels"]}
    correctives = {m["name"]: m["control"] for m in rec["morphs"] if m["kind"] == "corrective" and m["control"]}
    info["correctives"] = len(correctives)
    info["driven_channels"] = len(driven)
    checks["drivers_made"] = bool(info["drivers"]) and info["drivers"]["correctives"] > 0

    def record(label, mode):
        bpy.context.view_layer.update()
        channels = exporter.pose_channels(bpy.context, arm)
        by_bone = {c["bone"]: c for c in channels}
        key = mesh.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        values = {cid: float(key.key_blocks[name].value) for name, cid in correctives.items()}
        for d in rec["driven_channels"]:
            values[d["control"]] = float(by_bone[d["bone"]][d["channel"]]["xyz".index(d["axis"])])
        return {"label": label, "mode": mode, "values": values,
                "channels": {c["bone"]: {k: c[k] for k in ("rotation", "translation", "scale", "general_scale")}
                             for c in channels}}

    poses = []

    # --- native: Daz channels on the Daz bones ---
    maps = {name: importer.channel_map(b) for name, b in bones.items()}
    # the exporter works the channel map out without the Daz end points: the same for every bone
    checks["exporter_channel_map_matches"] = all(
        exporter.daz_channel_map(arm.data.bones[name]) == {a: (i, float(s)) for a, (i, s) in m.items()}
        for name, m in maps.items())

    def set_native(rotations):
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        for name, rot in rotations.items():
            pb = arm.pose.bones.get(name)
            if pb is None:
                continue
            for k, axis in enumerate("xyz"):
                if (name, "rotation", axis) in driven:
                    continue
                idx, sign = maps[name][axis]
                pb.rotation_euler[idx] = sign * math.radians(rot[k])

    rng = random.Random(20261205)
    worst_round_trip = 0.0
    for k in range(RANDOM_NATIVE):
        amp = (15, 30, 60, 90)[k % 4]
        rotations = {name: [rng.uniform(-amp, amp) for _ in range(3)] for name in bones}
        set_native(rotations)
        p = record(f"native-random-{k}-amp{amp}", "native")
        for name, rot in rotations.items():
            for i, axis in enumerate("xyz"):
                if (name, "rotation", axis) not in driven:
                    worst_round_trip = max(worst_round_trip, abs(p["channels"][name]["rotation"][i] - rot[i]))
        poses.append(p)
    # past 90 degrees on the middle axis (Genesis 9's upper arm bends to Y -110): the channels must come back as posed
    for name, rot in (("l_upperarm", [10.0, -110.0, 20.0]), ("r_upperarm", [-15.0, 105.0, -25.0]),
                      ("l_thigh", [20.0, 15.0, 95.0])):
        set_native({name: rot})
        p = record(f"native-past90-{name}", "native")
        checks[f"native_past_90_{name}"] = max(abs(a - b) for a, b in zip(p["channels"][name]["rotation"], rot)) < 1e-2
        poses.append(p)
    for bone, axis, x in spline_targets(rec["controls"]):
        rot = [0.0, 0.0, 0.0]
        rot["xyz".index(axis)] = x
        set_native({bone: rot})
        poses.append(record(f"native-key-{bone}-{axis}{x:g}", "native"))
    set_native({})
    info["native_channel_round_trip_deg"] = worst_round_trip
    checks["native_channels_round_trip"] = worst_round_trip < 1e-2  # float32 matrices: about 0.002 at 90 degrees

    # --- Rigify ---
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    result = rigify_rig.add_rigify(bpy.context, arm)
    info["rigify"] = result
    rig = bpy.data.objects[result["rig"]]
    controls = [pb for pb in rig.pose.bones if not pb.name.startswith(SKIP_PREFIXES)]
    switches = [pb for pb in rig.pose.bones if "IK_FK" in pb]
    info["rigify_controls"] = len(controls)
    info["rigify_ik_fk_switches"] = [pb.name for pb in switches]
    bpy.context.view_layer.update()
    at_rest = exporter.pose_channels(bpy.context, arm)
    rest_dev = max(max(abs(v) for v in c["rotation"] + c["translation"]) for c in at_rest)
    info["rigify_rest_channel_max"] = rest_dev
    checks["rigify_rest_is_daz_rest"] = rest_dev < 1e-3
    moved_hand = []
    for k in range(RIGIFY_POSES):
        amp = (10, 20, 35)[k % 3]
        for pb in controls:
            rot = Euler([math.radians(rng.uniform(-amp, amp)) for _ in range(3)]).to_quaternion()
            loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
            pb.matrix_basis = Matrix.LocRotScale(loc, rot, None)
        for pb in switches:
            pb["IK_FK"] = float(rng.random() < 0.5)
        p = record(f"rigify-{k}-amp{amp}", "rigify")
        poses.append(p)
        moved_hand.append(max(abs(v) for v in p["channels"]["l_hand"]["rotation"]))
    checks["rigify_moves_the_daz_bones"] = min(moved_hand) > 1.0

    # the channels rebuild Blender's posed Daz bones (Daz is given only the channels): last Rigify pose
    model = pose.world_matrices(rec["skeleton"], [dict(bone=n, **c) for n, c in poses[-1]["channels"].items()])
    worst = 0.0
    for b in rec["skeleton"]:
        daz_head = axes.transform_point(model[b["name"]], b["center"])
        worst = max(worst, (Vector(axes.point_to_blender(daz_head)) - arm.pose.bones[b["name"]].head).length * 100.0)
    info["rigify_channel_model_error_cm"] = worst
    checks["rigify_channels_rebuild_pose"] = worst < 1e-3

    counts = {m: sum(1 for p in poses if p["mode"] == m) for m in ("native", "rigify")}
    info["poses"] = counts
    checks["at_least_20_poses_each"] = min(counts.values()) >= 20
    active = sum(1 for cid in set(correctives.values()) if max(abs(p["values"][cid]) for p in poses) > 0.05)
    info["correctives_reaching_0.05"] = active
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out = os.path.join(run, f"jcm-poses-{version}.json")
    with open(out, "w", encoding="ascii") as f:
        json.dump({"package": folder, "blender": bpy.app.version_string, "figure": rec["id"],
                   "driven": sorted(list(d) for d in driven),
                   "driven_controls": sorted(d["control"] for d in rec["driven_channels"]), "poses": poses}, f)
    info["written"] = out
    _ext.finish(args, checks, info)


main()
