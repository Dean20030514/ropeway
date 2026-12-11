# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.1 acceptance 2 and 3, Blender side, on a tests/daz/shape_g9.dsa export run (Genesis 9 with the G9
Base Shorts and Base Shirt, a character controller, Base Feminine and two Proportion controls dialled; every shape
group kept adjustable in pkg-shape).

Acceptance 2:
  - the import of pkg-shape at the shape sent, at rest and in a pose, within SHAPE_TOL_CM of pkg-old (the exporter
    before plan item 21.1: the shape baked), vertices of every object and the posed centre and end of every bone; and
    pkg-baked (this exporter, no shape group) within REGRESSION_CM; at rest within SHAPE_TOL_CM of what Daz showed
    (truth-export.json);
  - 25 combinations, 5 shapes (the shape sent, others with characters, Base Feminine/Masculine and the Proportion
    controls set, one random) times 5 poses (rest and 4 random ones), written for Daz to reproduce: the shape
    sliders' own values, the own rotations, and what Blender evaluates (every object's vertices, every bone's posed
    centre and end, the values of the corrective and expression morphs' controls); vertices that dual-quaternion
    skinning blends from bones of different scales are listed per combination (Daz blends scale otherwise, plan item
    21.0); then tests/daz/shape_g9.dsa (mode "check") and tests/daz/check_shape_g9.py compare;
  - import times, package sizes and the frame rate (a shape slider and a few bones animated; pkg-old with the bones).
Acceptance 3, with the shape dialled in Blender first:
  - 14.2: pkg-pose updates the figure, keeps the shape dialled, and with the shape set back as sent shows what Daz
    showed in that pose (truth-pose.json) within SHAPE_TOL_CM;
  - 12.4: pkg-attach (the shirt alone) attaches to the figure of pkg-figure and, shape and pose set, puts the shirt
    within TOL_CM of the shirt of pkg-shape in the same state;
  - 14.3: pkg-topup adds its pose control group, keeps the shape dialled, and with the added sliders, the shape and
    a pose set matches pkg-full (the whole family with that group) within TOL_CM; the Daz side refused a slider
    update with a shape group (result.json info.refusedAsExpected).

Run: python -I tools/blender_run.py --version all tests/blender/check_shape_g9.py -- --run work/daz-runs/<export run>
Writes shape-combos-<Blender version>.json, shape-<Blender version>/<label>.f32 and shape-check-<Blender version>.json
into the run folder.
"""

import array
import json
import math
import os
import random
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import chunk, evaluated_vertices, folder_size, max_error, posed_bone_points  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3  # Blender against Blender through the same helpers (12.4, 14.3)
REGRESSION_CM = 5e-4  # no shape group ticked (pkg-baked) against the version before plan item 21.1
# Blender against Daz or against the version before, through the shape sliders' helper constraints: float32 error of
# Blender's local-space constraints along Genesis 9's deep chains, 0.014 cm at the shape sent (the tongue), 0.0175 cm
# worst over the 25 combinations; muting the centre pairs and moving the helper scales onto the bones leaves 6e-5 cm
# (plan.md "已答复" 32, platform-facts.md "Blender: shape sliders")
SHAPE_TOL_CM = 0.02
SEED = 20261211
FPS_FRAMES = 60
POSED = ("hip", "pelvis", "spine1", "spine2", "spine3", "neck1", "head", "l_shoulder", "l_upperarm", "l_forearm",
         "l_hand", "r_shoulder", "r_upperarm", "r_forearm", "r_hand", "l_thigh", "l_shin", "l_foot", "r_thigh",
         "r_shin", "r_foot")
AMPLITUDES = (0.0, 15.0, 25.0, 35.0, 45.0)  # degrees; the first pose is the rest pose
KAT = "Genesis9:Kat_figure_ctrl_Character"
LAURA = "Genesis9:Laura_figure_ctrl_Character"
AMALA = "Genesis9:Amala_figure_ctrl_Character"
TY = "Genesis9:Ty_figure_ctrl_Character"
FEM = "Genesis9:BaseFeminine_figure_ctrl_Character"
MASC = "Genesis9:BaseMasculine_figure_ctrl_Character"
HEAD = "Genesis9:head_ctrl_ProportionHeadSize_scl"
FOOT = "Genesis9:body_ctrl_ProportionFootSize"
HAND = "Genesis9:body_ctrl_ProportionHandSize"
CHEST = "Genesis9:body_ctrl_ProportionChestSize_scl"
SHAPES = (
    {},  # as sent
    {KAT: 0.0, FEM: 0.0, HEAD: 0.0, FOOT: 0.0, LAURA: 0.8},
    {KAT: 1.0, HEAD: -0.5, HAND: 0.7, AMALA: 0.4},  # Amala scales the figure up, Kat down
    {KAT: 0.0, FEM: 0.0, MASC: 0.7, TY: 0.5, CHEST: 0.6, FOOT: 0.5},
    None,  # random
)


class Figure:
    """An imported package (fresh scene): the root figure's armature, its family's objects and Daz bones."""

    def __init__(self, run, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.name = name
        folder = os.path.join(run, name)
        t = time.monotonic()
        self.report = self.importer.import_package(folder, bpy.context, subdivision=False)
        self.seconds = round(time.monotonic() - t, 2)
        self.size = folder_size(folder)
        recs = [r for r in package.read_package(folder).object_list() if r["type"] == "figure"]
        self.root = next(r for r in recs if not r["conform_target"])
        self.arm = bpy.data.objects[self.report["armatures"][self.root["id"]]]
        self.importer.set_limits(self.arm, False)  # Daz's are off on the bones the combinations turn
        self.objects = [(oid, bpy.data.objects[e["object"]]) for oid, e in sorted(self.report["objects"].items())]
        self.skel = {b["name"]: b for b in self.root["skeleton"] if b["name"] in self.arm.data.bones}
        # copies: a slider update rewrites the armature's dbb_sliders, freeing the ID properties read here
        self.shape = {s["id"]: s.to_dict() for s in self.arm.get("dbb_sliders", []) if s.get("shape")}
        controls = {c["id"]: c for c in self.root.get("controls", [])}
        self.sent = {cid: float(controls[cid]["value"]) for cid in self.shape}
        self.ranges = {cid: (max(float(controls[cid]["min"]), -1.0), min(float(controls[cid]["max"]), 1.0))
                       for cid in self.shape}
        self.morphs = {m["name"]: (m["control"], float(m.get("base", 0.0))) for m in self.root["morphs"]
                       if m["kind"] in ("corrective", "expression") and m["control"]}
        self.mesh = dict(self.objects)[self.root["id"]]

    def set_shape(self, shape=None):
        """Shape sliders at `shape`'s values, the others as sent."""
        for cid, s in self.shape.items():
            self.arm[s["prop"]] = float((shape or {}).get(cid, self.sent[cid]))
        self.arm.update_tag()
        bpy.context.view_layer.update()

    def put(self, shape=None, rotations=None):
        """Shape sliders at `shape`'s values (the others as sent) and the own rotations (Daz degrees; others 0)."""
        self.set_shape(shape)
        for name, b in self.skel.items():
            pb = self.arm.pose.bones[name]
            if pb.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
                continue
            r = (rotations or {}).get(name, (0.0, 0.0, 0.0))
            euler = [0.0, 0.0, 0.0]
            for k, a in enumerate("xyz"):
                idx, sign = self.importer.channel_map(b)[a]
                euler[idx] = sign * math.radians(r[k])
            pb.rotation_euler = euler
        self.arm.update_tag()
        bpy.context.view_layer.update()

    def shape_values(self):
        return {cid: float(self.arm[s["prop"]]) for cid, s in self.shape.items()}

    def vertices(self):
        bpy.context.view_layer.update()
        return {oid: evaluated_vertices(o) for oid, o in self.objects}

    def bones(self):
        out = {}
        for name, b in self.skel.items():
            head, _, end = posed_bone_points(self.arm, name, b["end"])
            out[f"{self.root['id']}/{name}"] = list(head) + list(end)
        return out

    def values(self):
        """Control values of the root's corrective and expression morphs: the shape key's value plus its base."""
        bpy.context.view_layer.update()
        key = self.mesh.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return {cid: float(key.key_blocks[name].value) + base for name, (cid, base) in self.morphs.items()
                if name in key.key_blocks}

    def mixed(self):
        """oid -> vertices that dual-quaternion skinning blends from bones of different scales now."""
        scale = {pb.name: sum(pb.matrix.to_scale()) / 3.0 for pb in self.arm.pose.bones}
        out = {}
        for oid, o in self.objects:
            mod = next((m for m in o.modifiers if m.type == "ARMATURE" and m.object == self.arm), None)
            if mod is None or not mod.use_deform_preserve_volume:
                continue
            names = {g.index: g.name for g in o.vertex_groups}
            idx = []
            for v in o.data.vertices:
                ss = [scale[names[g.group]] for g in v.groups if g.weight > 0 and names.get(g.group) in scale]
                if ss and max(ss) - min(ss) > 1e-6 * max(ss):
                    idx.append(v.index)
            if idx:
                out[oid] = idx
        return out

    def fps(self, prop=None):
        """Playback rate with the posed bones (and the shape slider `prop`, from 0 to 1) keyed over FPS_FRAMES."""
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, FPS_FRAMES
        rng = random.Random(SEED)
        for frame in (1, FPS_FRAMES):
            self.put(None, {n: [rng.uniform(-30, 30) for _ in range(3)] for n in POSED if n in self.skel})
            for n in POSED:
                if n in self.skel:
                    self.arm.pose.bones[n].keyframe_insert("rotation_euler", frame=frame)
            if prop:
                self.arm[prop] = 0.0 if frame == 1 else 1.0
                self.arm.keyframe_insert(f'["{prop}"]', frame=frame)
        t = time.perf_counter()
        for f in range(1, FPS_FRAMES + 1):
            scene.frame_set(f)
        rate = round(FPS_FRAMES / (time.perf_counter() - t), 1)
        self.arm.animation_data.action = None
        scene.frame_set(1)
        self.put()
        return rate


def errors(a, b):
    """Largest difference per object of two {oid: [[x, y, z], ...]}; missing or different counts: inf."""
    return {oid: (max_error(a[oid], b[oid]) if oid in b and len(a[oid]) == len(b[oid]) else float("inf"))
            for oid in a}


def bone_errors(a, b):
    return max((max(abs(x - y) for x, y in zip(a[k], b[k])) if k in b else float("inf")) for k in a)


def daz_vertices(path):
    with open(path, encoding="ascii") as f:
        return {k: chunk(v) for k, v in json.load(f)["vertices"].items()}


def random_pose(rng, amplitude, skel):
    return {n: [round(rng.uniform(-amplitude, amplitude), 3) for _ in range(3)] for n in POSED if n in skel} \
        if amplitude else {}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    checks, info = {}, {"blender": version, "daz_shape_groups": daz["info"].get("shapeGroups"),
                        "daz_dialog": daz["info"].get("dialogTexts"), "daz_exports": {
                            k: {"ok": v["ok"], "total_ms": v["timings"].get("total"), "warnings": v["warnings"][:12]}
                            for k, v in daz["exports"].items() if v}}
    rng = random.Random(SEED)
    pose2 = None

    # ---- regression at the shape sent: the exporter before plan item 21.1, and this one without shape groups
    old = Figure(run, "pkg-old")
    skel = old.skel
    pose2 = random_pose(rng, AMPLITUDES[2], skel)
    old.put(None, {})
    old_rest = (old.vertices(), old.bones())
    old.put(None, pose2)
    old_posed = (old.vertices(), old.bones())
    old.put()
    info["old"] = {"import_s": old.seconds, "package_bytes": old.size, "fps_bones": old.fps(),
                   "warnings": old.report["warnings"][:12]}
    baked = Figure(run, "pkg-baked")
    baked.put(None, {})
    e = errors(baked.vertices(), old_rest[0])
    info["baked_vs_old_cm"] = {"vertices": max(e.values()), "bones": bone_errors(baked.bones(), old_rest[1])}
    checks["baked_as_before"] = max(info["baked_vs_old_cm"].values()) <= REGRESSION_CM

    fig = Figure(run, "pkg-shape")
    info["shape"] = {"import_s": fig.seconds, "package_bytes": fig.size, "warnings": fig.report["warnings"][:20],
                     "sliders": fig.report.get("sliders", {}).get(fig.root["id"]),
                     "drivers": fig.report["objects"][fig.root["id"]].get("drivers"),
                     "shape_sliders": len(fig.shape), "sent": fig.sent}
    checks["shape_sliders_imported"] = len(fig.shape) >= 20 and all(
        abs(fig.sent[k] - v) < 1e-6 for k, v in daz["info"]["dialled"].items() if k in fig.sent) and all(
        k in fig.sent for k in daz["info"]["dialled"])
    fig.put(None, {})
    rest = (fig.vertices(), fig.bones())
    e_rest = errors(rest[0], old_rest[0])
    fig.put(None, pose2)
    e_posed = errors(fig.vertices(), old_posed[0])
    info["shape_vs_old_cm"] = {"rest": max(e_rest.values()), "rest_bones": bone_errors(rest[1], old_rest[1]),
                               "posed": max(e_posed.values()), "posed_bones": bone_errors(fig.bones(), old_posed[1]),
                               "per_object_rest": e_rest}
    checks["shape_as_sent_as_before"] = max(v for k, v in info["shape_vs_old_cm"].items()
                                            if k != "per_object_rest") <= SHAPE_TOL_CM
    truth = daz_vertices(os.path.join(run, "truth-export.json"))
    e_truth = {oid: (max_error(rest[0][oid], truth[oid]) if oid in truth else float("inf")) for oid in rest[0]}
    info["shape_vs_daz_export_cm"] = e_truth
    checks["shape_as_sent_as_daz"] = max(e_truth.values()) <= SHAPE_TOL_CM

    # ---- 25 combinations for Daz
    out_dir = os.path.join(run, f"shape-{version}")
    os.makedirs(out_dir, exist_ok=True)
    shapes = []
    for s in SHAPES:
        if s is None:
            ids = rng.sample(sorted(fig.shape), min(8, len(fig.shape)))
            s = {cid: round(rng.uniform(*fig.ranges[cid]), 3) for cid in ids}
        shapes.append({k: v for k, v in s.items() if k in fig.shape})
    info["missing_shape_ids"] = sorted({k for s in SHAPES if s for k in s if k not in fig.shape})
    poses = [random_pose(rng, a, fig.skel) for a in AMPLITUDES]
    combos, objects = [], [[oid, len(o.data.vertices)] for oid, o in fig.objects]
    for si, shape in enumerate(shapes):
        for pi, rot in enumerate(poses):
            label = f"s{si}-p{pi}"
            fig.put(shape, rot)
            verts = array.array("f")
            got = fig.vertices()
            for oid, _ in objects:
                for p in got[oid]:
                    verts.extend(p)
            with open(os.path.join(out_dir, label + ".f32"), "wb") as f:
                verts.tofile(f)
            combos.append({"label": label, "sliders": fig.shape_values(), "rotations": rot, "values": fig.values(),
                           "bones": fig.bones(), "mixed": fig.mixed(),
                           "vertex_file": os.path.join(os.path.basename(out_dir), label + ".f32")})
    fig.put()
    with open(os.path.join(run, f"shape-combos-{version}.json"), "w", encoding="utf-8") as f:
        json.dump({"run": run, "package": "pkg-shape", "objects": objects, "combos": combos}, f)
    info["combos"] = len(combos)
    info["mixed_vertices"] = {c["label"]: sum(len(v) for v in c["mixed"].values()) for c in combos}
    checks["combos_written"] = len(combos) == 25 and not info["missing_shape_ids"]
    info["shape"]["fps_bones_and_shape"] = fig.fps(fig.shape[KAT]["prop"] if KAT in fig.shape else None)
    info["shape"]["fps_bones"] = fig.fps()
    dialled = shapes[2]

    # ---- 14.2: a pose update onto the dialled figure
    fig = Figure(run, "pkg-shape")
    fig.put(dialled, {})
    try:
        r = fig.importer.import_package(os.path.join(run, "pkg-pose"), bpy.context, subdivision=False)
        upd = r.get("update")
        kept = all(abs(fig.shape_values()[k] - v) < 1e-9 for k, v in dialled.items())
        fig.set_shape(None)  # the shape as sent; the pose stays the update's
    except fig.importer.ImportError_ as ex:
        upd, kept, r = f"refused: {ex}", False, {"warnings": []}
    if upd == "pose":
        got = fig.vertices()
        mixed = fig.mixed()
        truth = daz_vertices(os.path.join(run, "truth-pose.json"))
        main_err, mixed_err = 0.0, 0.0
        for oid, verts in got.items():
            skip = set(mixed.get(oid, ()))
            for i, (p, q) in enumerate(zip(verts, truth.get(oid, []))):
                d = max(abs(x - y) for x, y in zip(p, q))
                if i in skip:
                    mixed_err = max(mixed_err, d)
                else:
                    main_err = max(main_err, d)
        info["pose_update"] = {"update": upd, "shape_kept": kept, "error_cm": main_err, "mixed_cm": mixed_err,
                               "mixed": sum(len(v) for v in mixed.values()), "warnings": r["warnings"][:8]}
        checks["pose_update"] = kept and main_err <= SHAPE_TOL_CM and all(oid in truth for oid in got)
    else:
        info["pose_update"] = {"update": upd}
        checks["pose_update"] = False

    # ---- 12.4: the shirt alone, attached to the dialled figure
    ref = Figure(run, "pkg-shape")
    ref.put(dialled, poses[2])
    shirt_id = next(oid for oid, _ in ref.objects if "Shirt" in oid)
    want = ref.vertices()[shirt_id]
    base = Figure(run, "pkg-figure")
    base.put(dialled, poses[2])
    try:
        r = base.importer.import_package(os.path.join(run, "pkg-attach"), bpy.context, subdivision=False)
        e = r["objects"].get(shirt_id, {})
        attached = (e.get("attached_to") or {}).get("armature") == base.arm.name
        bpy.context.view_layer.update()
        got = evaluated_vertices(bpy.data.objects[e["object"]]) if e else []
        err = max_error(got, want) if len(got) == len(want) else float("inf")
        info["attach"] = {"attached": attached, "error_cm": err, "warnings": r["warnings"][:8]}
        checks["attach_to_dialled"] = attached and err <= TOL_CM
    except base.importer.ImportError_ as ex:
        info["attach"] = {"refused": str(ex)}
        checks["attach_to_dialled"] = False

    # ---- 14.3: a pose control group added to the dialled figure
    group = daz["info"].get("topupGroup")
    full = Figure(run, "pkg-full")
    added = sorted(s["id"] for s in full.arm["dbb_sliders"] if s["key"] == group)
    props = {s["id"]: s["prop"] for s in full.arm["dbb_sliders"]}
    state = {cid: round(rng.uniform(-0.8, 0.8), 3) for cid in added}
    for cid, v in state.items():
        full.arm[props[cid]] = v
    full.put(dialled, poses[3])
    want = full.vertices()
    fig = Figure(run, "pkg-shape")
    fig.put(dialled, {})
    try:
        r = fig.importer.import_package(os.path.join(run, "pkg-topup"), bpy.context, subdivision=False)
        kept = all(abs(fig.shape_values()[k] - v) < 1e-9 for k, v in dialled.items())
        new = {s["id"]: s["prop"] for s in fig.arm["dbb_sliders"]}
        for cid, v in state.items():
            fig.arm[new[cid]] = v
        fig.put(dialled, poses[3])
        e = errors(fig.vertices(), want)
        info["topup"] = {"group": group, "added": len(added), "update": r.get("update"), "shape_kept": kept,
                         "error_cm": max(e.values()), "warnings": r["warnings"][:8]}
        checks["topup_on_dialled"] = r.get("update") == "sliders" and kept and bool(added) and \
            all(cid in new for cid in added) and max(e.values()) <= TOL_CM
    except fig.importer.ImportError_ as ex:
        info["topup"] = {"group": group, "refused": str(ex)}
        checks["topup_on_dialled"] = False
    checks["topup_with_shape_refused_in_daz"] = bool(daz["info"].get("refusedAsExpected"))
    _ext.finish(args, checks, info, os.path.join(run, f"shape-check-{version}.json"))


if __name__ == "__main__":  # apply_shape_g9.py imports Figure from here
    main()
