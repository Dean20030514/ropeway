# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.2 acceptance, Blender side: animation made in Blender goes to Daz frame by frame.

Imports pkg-sliders of a tests/daz/sliders_g9.dsa export run (check_sliders_g9.Figure; the run's dbb_export.js must
write the figure node, format 0.10) and exports each scenario as an animated package of its own
(exporter.export_to_daz with `animation`, the scene's frame range, the current frame inside it):
  - static: random slider values, ARKit names and bone rotations, exported without animation (as before 10.2);
  - native (30 fps, frames 1-14): keys on body and face bones and on the hip's location, on sliders (an expression, a
    viseme, body controls; one below 0) and ARKit names, and the armature object's location and rotation, linear (the
    figure moves); then the same through the Export operator with "Send to Daz Studio" into a test mailbox where no
    Daz listens (the request waits);
  - limits (30 fps, frames 1-12): only the head, its Daz Y rotation held at 0 to frame 5, then linearly to 120 degrees
    at frame 12 (past Genesis 9's limit; Blender's limits are off, Figure turns them off as plan item 17.3 adds them);
  - driver-rig (30 fps, frames 5-18): another armature, keyed, turns body bones through Copy Rotation (local to local)
    and moves the hip through Copy Location; the sliders constant;
  - rigify (24 fps, frames 0-13), after "Add Rigify Control Rig": keys on every control (IK targets moved), the IK/FK
    switches keyed from one end to the other, body sliders and face bones keyed.
For every frame of every scenario it records what Blender evaluates (Figure.snapshot: vertices, bone points, morph and
driven values) with the sliders' own values as the pose preset carries them (the ARKit names added).

Run: cargo xtask blender-run --version all tests/blender/anim_to_daz_g9.py -- --run work/daz-runs/<export run>
Writes anim-combos-<Blender version>.json and anim-<Blender version>/ (packages, content directory, mailbox, .f32
files) into the run folder; then tests/daz/anim_to_daz_g9.dsa and `accept daz-check anim-to-daz-g9` compare with Daz.
"""

import importlib
import json
import math
import os
import random
import shutil
import sys

import addon_utils
import bpy
from bpy_extras import anim_utils
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from check_sliders_g9 import SKIP_PREFIXES, Figure  # noqa: E402

SEED = 20261207
BODY = ["pelvis", "spine1", "spine2", "neck1", "head", "l_upperarm", "l_forearm", "r_upperarm", "r_hand", "l_thigh",
        "l_shin", "r_thigh", "r_foot"]
MOCAP = ["l_upperarm", "l_forearm", "r_upperarm", "r_forearm", "l_thigh", "l_shin", "r_thigh", "r_shin", "neck1"]
ARKIT = ["jawOpen", "eyeBlinkLeft", "mouthSmileLeft"]
MIN_FRAMES = 12


def rotation_path(pb):
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(pb.rotation_mode,
                                                                                         "rotation_euler")


def make_linear(obj, paths):
    ad = obj.animation_data
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    n = 0
    for fc in bag.fcurves:
        if fc.data_path in paths:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
            fc.update()
            n += 1
    return n


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"anim-{version}")
    shutil.rmtree(out_dir, ignore_errors=True)
    content = os.path.join(out_dir, "content")
    mailbox = os.path.join(out_dir, "mailbox")
    os.makedirs(content)
    os.makedirs(mailbox)
    checks, info = {}, {"blender": bpy.app.version_string}
    rng = random.Random(SEED)

    fig = Figure(run, "pkg-sliders")
    exporter, importer, arm = fig.exporter, fig.importer, fig.arm
    sliders_mod = sys.modules[_ext.MODULE + ".dbb_format.sliders"]
    link = importlib.import_module(_ext.MODULE + ".link")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = content
    os.environ["ROPEWAY_MAILBOX"] = mailbox  # link.mailbox_root(): no mailbox preference since plan item 12.3
    scene = bpy.context.scene
    root = fig.root["id"] + "/"
    own_bones = [n for n in fig.slider_bones if fig.bones[n][0].startswith(root)]
    face = sorted(n for n in own_bones if n not in BODY)
    by_id = {s["id"]: s for s in fig.sliders}
    figure_name = str(arm.get("dbb_name") or "")
    arkit = [n for n in ARKIT if n in importer.arkit_layer(arm)["names"]]
    info["arkit_names"] = arkit
    node = arm.get("dbb_node")
    info["node"] = {k: (v if isinstance(v, str) else [float(x) for x in v]) for k, v in node.items()} if node else None
    checks["figure_node_imported"] = info["node"] is not None
    n_sliders = len(fig.sliders)
    entries, scenarios = [], []

    def own_values():
        """Slider id -> own value as the pose preset carries it (ARKit names added: exporter.slider_values)."""
        by_name, _ = exporter.slider_values(arm)
        out = {}
        for s in fig.sliders:
            name = sliders_mod.modifier_name(str(s["id"]), figure_name)
            if name in by_name:
                out[s["id"]] = by_name[name]
        return out

    def clean():
        fig.reset_pose()  # drops the action: bone, slider, ARKit and object keys
        fig.set_sliders({})
        for n in arkit:
            arm[n] = 0.0
        arm.rotation_mode = "XYZ"
        arm.location, arm.rotation_euler, arm.scale = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
        arm.update_tag()
        bpy.context.view_layer.update()

    def rotate(name, values, frame=None):
        """Daz rotation channels (degrees) of a Daz bone, keyed at `frame` when given."""
        _, b = fig.bones[name]
        pb = arm.pose.bones[name]
        cmap = importer.channel_map(b)
        for a, v in values.items():
            idx, sign = cmap[a]
            pb.rotation_euler[idx] = sign * math.radians(v)
            if frame is not None:
                pb.keyframe_insert("rotation_euler", index=idx, frame=frame)

    def free_axes(name):
        key = fig.bones[name][0]
        return [a for a in "xyz" if f"{key}/rotation/{a}" not in fig.driven_keys]

    def key_sliders(ids, frames):
        for sid in ids:
            s = by_id[sid]
            lo, hi = fig.ranges[sid]
            for f in frames:
                arm[s["prop"]] = rng.uniform(lo, hi)
                arm.keyframe_insert(importer.prop_path(s["prop"]), frame=f)

    def key_bones(names, frames, amp=25.0):
        for name in names:
            for f in frames:
                rotate(name, {a: rng.uniform(-amp, amp) for a in free_axes(name)}, frame=f)

    def export(label, fps, first, last, current, expect="pass", animation=True):
        scene.render.fps, scene.render.fps_base = fps, 1.0
        scene.frame_start, scene.frame_end = first, last
        scene.frame_set(current)
        r = exporter.export_to_daz(bpy.context, fig.mesh, content, os.path.join(out_dir, label), pose_name=label,
                                   animation=animation)
        manifest = os.path.join(r["package"], "manifest.json")
        with open(manifest, encoding="utf-8") as f:
            timeline = json.load(f).get("timeline")
        sc = {"label": label, "expect": expect, "manifest": manifest.replace("\\", "/"), "fps": fps, "first": first,
              "last": last, "current": current, "timeline": timeline, "report": r.get("animation"),
              "sliders": r.get("sliders"), "warnings": r["warnings"][:10], "frames": []}
        frames = range(first, last + 1) if animation else [current]
        for f in frames:
            scene.frame_set(f)
            name = f"{label}-f{f:03d}" if animation else label
            e, _ = fig.snapshot(out_dir, name, label)
            e["sliders"] = own_values()
            e["frame"] = f
            entries.append(e)
            sc["frames"].append(name)
        sc["ids"] = sorted(entries[-1]["values"])
        sc["own_ids"] = sorted(entries[-1]["sliders"])
        scene.frame_set(current)
        scenarios.append(sc)
        return sc

    # ---- static: as before plan item 10.2
    clean()
    fig.set_sliders(fig.pick(rng, 10, body=2))
    for n in arkit:
        arm[n] = rng.uniform(0.2, 0.8)
    for name in rng.sample(BODY, 8) + rng.sample(face, 4):
        rotate(name, {a: rng.uniform(-25.0, 25.0) for a in free_axes(name)})
    st = export("static", 30, 1, 14, 1, expect="static", animation=False)
    checks["static_without_timeline"] = st["timeline"] is None and st["report"] is None and not st["warnings"]

    # ---- native: bones, hip location, sliders, ARKit names, the figure's movement
    clean()
    keys = (1, 5, 10, 14)
    key_bones(BODY + rng.sample(face, 4), keys)
    _, hip_b = fig.bones["hip"]
    hip = arm.pose.bones["hip"]
    tmap = importer.translation_map(hip_b)
    for f in (1, 7, 14):
        tr = [rng.uniform(-4.0, 4.0), rng.uniform(-6.0, 2.0), rng.uniform(-4.0, 4.0)]  # Daz cm
        hip.location = [sum(tmap[i][k] * tr[k] for k in range(3)) for i in range(3)]
        hip.keyframe_insert("location", frame=f)
    native_sliders = list(fig.pick(rng, 4, body=2))
    key_sliders(native_sliders, (1, 6, 14))
    for n in arkit:
        for f in (1, 8, 14):
            arm[n] = rng.uniform(0.1, 0.9)
            arm.keyframe_insert(importer.prop_path(n), frame=f)
    for f, loc, rot in ((1, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)), (14, (0.3, -0.25, 0.05), (8.0, 0.0, 40.0))):
        arm.location = loc
        arm.rotation_euler = [math.radians(a) for a in rot]
        arm.keyframe_insert("location", frame=f)
        arm.keyframe_insert("rotation_euler", frame=f)
    info["native_linear_curves"] = make_linear(arm, {"location", "rotation_euler"})
    info["native_sliders"] = native_sliders
    nat = export("native", 30, 1, 14, 8)
    # the same through the Export operator with "Send to Daz Studio" (no Daz listens: the request waits)
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = fig.mesh
    fig.mesh.select_set(True)
    scene.frame_set(8)
    op = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=os.path.join(out_dir, "native-mailbox"),
                                         pose_name="native-mailbox", export_pose=True, animation=True,
                                         scene_range=True, send=True)
    last = link.last_sent()
    request = last.get("request")
    request_file = os.path.join(mailbox, "unsent", "daz", request["id"] + ".json") if request else None
    with open(os.path.join(out_dir, "native-mailbox", "manifest.json"), encoding="utf-8") as f:
        sent_timeline = json.load(f).get("timeline")
    info["mailbox"] = {"operator": sorted(op), "state": last.get("state"), "text": last.get("text"),
                       "request": request_file and request_file.replace("\\", "/")}
    checks["mailbox_request_waits"] = op == {"FINISHED"} and last.get("state") == "pending" \
        and request_file is not None and os.path.isfile(request_file) and sent_timeline == nat["timeline"]

    # ---- limits: the head past Genesis 9's limit from frame 6 on
    clean()
    for f, v in ((1, 0.0), (5, 0.0), (12, 120.0)):
        rotate("head", {"y": v}, frame=f)
    info["limits_linear_curves"] = make_linear(arm, {'pose.bones["head"].rotation_euler'})
    lim = export("limits", 30, 1, 12, 1, expect="limits")

    # ---- driver-rig: another armature turns body bones through constraints
    clean()
    mocap = arm.copy()
    mocap.data = arm.data.copy()
    mocap.name = mocap.data.name = "DBB Test Mocap"
    scene.collection.objects.link(mocap)
    mocap.animation_data_clear()
    mocap.data.animation_data_clear()
    for k in list(mocap.keys()):
        del mocap[k]
    for pb in mocap.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    added = []
    for name in MOCAP + ["hip"]:
        pb = arm.pose.bones[name]
        c = pb.constraints.new("COPY_LOCATION" if name == "hip" else "COPY_ROTATION")
        c.name, c.target, c.subtarget = "DBB Test Mocap", mocap, name
        c.owner_space = c.target_space = "LOCAL"
        added.append((pb, c))
    for f in (5, 9, 14, 18):
        for name in MOCAP:
            mpb = mocap.pose.bones[name]
            q = Euler([math.radians(rng.uniform(-30.0, 30.0)) for _ in range(3)]).to_quaternion()
            mpb.matrix_basis = Matrix.LocRotScale(None, q, None)
            mpb.keyframe_insert(rotation_path(mpb), frame=f)
        mhip = mocap.pose.bones["hip"]
        mhip.location = Vector([rng.uniform(-0.04, 0.04) for _ in range(3)])
        mhip.keyframe_insert("location", frame=f)
    fig.set_sliders(fig.pick(rng, 6, body=2))  # constant: one key each in the preset
    drv = export("driver-rig", 30, 5, 18, 11)
    for pb, c in added:
        pb.constraints.remove(c)
    data = mocap.data
    bpy.data.objects.remove(mocap)
    bpy.data.armatures.remove(data)

    # ---- rigify: controls, IK targets, IK/FK switches, body sliders, face bones
    clean()
    addon_utils.enable("rigify", default_set=True)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    result = rigify_rig.add_rigify(bpy.context, arm)
    info["rigify"] = {k: v for k, v in result.items() if k != "ik_stretch_off"}
    rig = bpy.data.objects[result["rig"]]
    _, follow = rigify_rig.plan()
    controls = [pb for pb in rig.pose.bones if not pb.name.startswith(SKIP_PREFIXES)]
    switches = [pb for pb in rig.pose.bones if "IK_FK" in pb]
    rest = {pb.name: pb.matrix_basis.copy() for pb in controls}
    for f in (0, 4, 9, 13):
        for pb in controls:
            q = Euler([math.radians(rng.uniform(-20.0, 20.0)) for _ in range(3)]).to_quaternion()
            loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
            pb.matrix_basis = rest[pb.name] @ Matrix.LocRotScale(loc, q, None)
            pb.keyframe_insert("location", frame=f)
            pb.keyframe_insert(rotation_path(pb), frame=f)
    switched = {}
    for pb in switches:
        a = float(rng.random() < 0.5)
        switched[pb.name] = [a, 1.0 - a]
        for f, v in ((0, a), (13, 1.0 - a)):
            pb["IK_FK"] = v
            pb.keyframe_insert('["IK_FK"]', frame=f)
    rig_face = [n for n in face if n not in follow]
    key_bones(rng.sample(rig_face, min(5, len(rig_face))), (0, 7, 13))
    key_sliders(list(fig.pick(rng, 4, body=3)), (0, 6, 13))
    info["rigify_controls"], info["rigify_switches"] = len(controls), switched
    rgf = export("rigify", 24, 0, 13, 6)

    # ---- checks on the Blender side
    animated = [nat, drv, rgf, lim]
    for sc in animated:
        tl, rep = sc["timeline"], sc["report"] or {}
        checks[f"{sc['label']}_timeline"] = tl == {"fps": float(sc["fps"]), "start_frame": sc["first"],
                                                   "frame_count": sc["last"] - sc["first"] + 1,
                                                   "current_frame": sc["current"]} \
            and rep.get("figure") == (sc["label"] == "native")
        checks[f"{sc['label']}_every_slider_no_warning"] = sc["sliders"] == n_sliders and not sc["warnings"]
        checks[f"{sc['label']}_frames"] = len(sc["frames"]) >= MIN_FRAMES
    frames_of = {sc["label"]: [e for e in entries if e["package"] == "pkg-sliders" and e["mode"] == sc["label"]]
                 for sc in scenarios}

    def moved(a, b):
        return max(max(abs(x - y) for x, y in zip(a["bones"][k], b["bones"][k])) for k in a["bones"])

    info["native_step_cm"] = min(moved(a, b) for a, b in zip(frames_of["native"], frames_of["native"][1:]))
    checks["native_moves_every_frame"] = info["native_step_cm"] > 0.05
    checks["rigify_switches_keyed"] = bool(switches) and any(a != b for a, b in switched.values())

    path = os.path.join(run, f"anim-combos-{version}.json")
    with open(path, "w", encoding="ascii") as f:
        json.dump({"kind": "roundtrip", "run": run, "blender": bpy.app.version_string,
                   "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                   "offsets": fig.offsets, "driven": fig.driven,
                   "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                   "scenarios": scenarios, "mailbox": {"root": mailbox.replace("\\", "/"),
                                                       "request": info["mailbox"]["request"],
                                                       "scenario": "native"},
                   "combos": entries, "info": info, "checks": checks}, f)
    info["written"] = path
    _ext.finish(args, checks, info)


main()
