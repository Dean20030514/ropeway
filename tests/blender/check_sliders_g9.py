# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.1 acceptance, Blender side: slider combinations for tests/daz/sliders_g9.dsa (mode "check").

Imports pkg-plain and pkg-sliders of a tests/daz/sliders_g9.dsa export run. Regression: at the export values the
sliders import evaluates to what the plain one (every control baked, as before plan item 9) evaluates to. Then it makes
the combinations Daz is asked to reproduce:
  - native: random slider values (an expression preset, a viseme, the tongue, a body control and others; negative
    values; one combination with every slider set), half of them with bones the sliders drive posed by hand through
    keyframes (rotations, and translations where the sliders move the channel);
  - limits (plan item 17.3): the head, an upper arm and a finger turned 20 degrees past the limits Daz exported and
    sliders that drive an eyelid to its limit; once with the limits on in Blender and Daz, once off in both;
  - Rigify, after "Add Rigify Control Rig" (IK Stretch off, as the command leaves it; checked): random control poses
    and IK/FK switches with body sliders in every combination, half of them with face bones posed by hand; one
    combination at rest without sliders.
Blender's limits are off except in the limits combinations, as Daz's are (tests/daz/sliders_g9.dsa "unlimit").
For each it writes the sliders' own values, the user's own part of every Daz bone's channels (what Daz is given: read
with the slider constraints muted; a rotation with slider offsets as Blender's drivers read it, minus their part), and
what Blender evaluates: the vertices of every object (float32 files), the
posed rest centre and end of every Daz bone, the values of the root's corrective and expression morphs and of its
driven rotation channels. Negative controls, compared with the record of the combination they vary: the largest
joint-centre move without the centre constraints, and body sliders with the Rigify copy in world space (the design
before plan item 9, where a parent's slider part does not carry its children); and, with its own Daz record, IK
Stretch on with the hand and foot targets beyond reach (scaled limbs: Daz's skinning blends scale differently); and
Blender without its limits compared with Daz's record with them.
Also records import times, package and .blend sizes and the playback frame rate of slider and bone animation.

Run: python -I tools/blender_run.py tests/blender/check_sliders_g9.py -- --run work/daz-runs/<export run>
Writes sliders-combos-<Blender version>.json and sliders-<Blender version>/<label>.f32 into the run folder; then
tests/daz/sliders_g9.dsa (mode "check") and tests/daz/check_sliders_g9.py compare with Daz.
"""

import array
import json
import math
import os
import random
import sys
import time

import addon_utils
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, folder_size, posed_bone_points  # noqa: E402
from dbb_format import axes, package, pose, sliders  # noqa: E402

TOL_CM = 1e-3
NATIVE, RIGIFY = 24, 24
SEED = 20261206
SKIP_PREFIXES = ("ORG-", "MCH-", "DEF-", "DBB-", "DBL-", "VIS_")
HEAD = "/Pose Controls/Head"
SLIDER = "DBB Slider"  # importer.SLIDER_CONSTRAINT: the slider constraints' names start with it
LIMITS = "DBB Limits"  # importer.LIMITS_CONSTRAINT
LIMIT_POSES = (("head", "y"), ("l_upperarm", "z"), ("l_index2", "z"))  # plan item 17.3: bone, Daz axis
LIMIT_MARGIN = 20.0  # degrees past the upper limit
FPS_FRAMES = 60


def blend_size(path):
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    size = os.path.getsize(path)
    os.remove(path)
    return size


def topo(arm, names):
    """`names` (Daz bones of the armature) ordered parents first by their Daz parents."""
    out, done = [], set()
    while len(out) < len(names):
        before = len(out)
        for n in names:
            parent = arm.data.bones[n].get("dbb_parent") or None
            if n not in done and (parent is None or parent not in names or parent in done):
                out.append(n)
                done.add(n)
        if len(out) == before:
            raise RuntimeError("cycle in dbb_parent")
    return out


class Figure:
    """An imported package: the armature, the family's mesh objects (root first) and the Daz bone records."""

    def __init__(self, run, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.exporter = sys.modules[_ext.MODULE + ".exporter"]
        self.name = name
        self.folder = os.path.join(run, name)
        t = time.monotonic()
        self.report = self.importer.import_package(self.folder, bpy.context)
        self.seconds = time.monotonic() - t
        pkg = package.read_package(self.folder)
        recs = [r for r in pkg.object_list() if r["type"] == "figure"]
        self.root = next(r for r in recs if not r["conform_target"])
        self.recs = [self.root] + sorted((r for r in recs if r is not self.root), key=lambda r: r["id"])
        self.arm = bpy.data.objects[self.report["armatures"][self.root["id"]]]
        # Daz's limits are off in these checks (sliders_g9.dsa "unlimit"); plan item 17.3's combinations turn them on
        self.limited = self.importer.set_limits(self.arm, False)
        self.objects = [(r["id"], bpy.data.objects[self.report["objects"][r["id"]]["object"]])
                        for r in self.recs if r["id"] in self.report["objects"]]
        for _, o in self.objects:  # base resolution, as Daz's cached geometry is read
            for m in o.modifiers:
                if m.type == "SUBSURF":
                    m.show_viewport = False
        self.mesh = self.objects[0][1]
        self.bones = {}  # Blender bone name -> ("figure/bone", Daz bone record)
        for r in self.recs:
            for b in r["skeleton"]:
                if b["name"] not in self.bones and b["name"] in self.arm.data.bones:
                    self.bones[b["name"]] = (f"{r['id']}/{b['name']}", b)
        self.order = topo(self.arm, set(self.bones))
        self.morphs = {m["name"]: m["control"] for m in self.root["morphs"]
                       if m["kind"] in ("corrective", "expression") and m["control"]}

        def keyed(field):
            """[figure, bone, channel, axis, control] of each record's channels on bones of its own."""
            return [[r["id"], d["bone"], d["channel"], d["axis"], d["control"]] for r in self.recs
                    for d in r.get(field, [])
                    if d["bone"] in self.bones and self.bones[d["bone"]][0] == f"{r['id']}/{d['bone']}"]

        offsets, driven = keyed("offset_channels"), keyed("driven_channels")
        self.offsets, self.driven = [d[:4] for d in offsets], [d[:4] for d in driven]
        self.driven_keys = {"/".join(d) for d in self.driven}
        self.offset_keys = {"/".join(d) for d in self.offsets}
        self.driven_rotations = [(f"{d[0]}/{d[1]}", d[3], d[4]) for d in driven if d[2] == "rotation"]
        self.slider_bones = sorted({d[1] for d in self.offsets} | {p["bone"] for r in self.recs
                                                                 for p in r.get("driven_pivots", [])
                                                                 if p["bone"] in self.bones})
        self.sliders = list(self.arm.get("dbb_sliders", []))
        self.ranges = {}
        for r in self.recs:
            for c in r.get("controls", []):
                if c["slider"]:
                    lo, hi = float(c["min"]), float(c["max"])
                    lo, hi = (max(lo, -1.0), min(hi, 1.0)) if hi > lo else (-1.0, 1.0)
                    self.ranges[c["id"]] = (lo, hi)
        self.initial = {pb.name: (pb.rotation_euler.copy(), pb.location.copy(), pb.rotation_quaternion.copy(),
                                  pb.scale.copy()) for pb in self.arm.pose.bones}

    # ---- state
    def set_sliders(self, values):
        for s in self.sliders:
            self.arm[s["prop"]] = float(values.get(s["id"], 0.0))
        self.arm.update_tag()

    def reset_pose(self):
        if self.arm.animation_data:
            self.arm.animation_data.action = None
        for pb in self.arm.pose.bones:
            e, loc, q, s = self.initial[pb.name]
            pb.rotation_euler, pb.location, pb.rotation_quaternion, pb.scale = e, loc, q, s
        bpy.context.scene.frame_set(1)

    def muted(self, prefix):
        cons = [c for pb in self.arm.pose.bones for c in pb.constraints if c.name.startswith(prefix) and not c.mute]
        for c in cons:
            c.mute = True
        return cons

    # ---- measurements
    def channels(self):
        """Daz channels of every Daz bone as Blender evaluates it now: "figure/bone" -> {rotation, translation}."""
        bpy.context.view_layer.update()
        skeleton, world, near = [], {}, {}
        for name in self.order:
            bone = self.arm.data.bones[name]
            parent = bone.get("dbb_parent") or None
            skeleton.append({"name": name, "parent": parent if parent in world else None,
                             "center": list(bone["dbb_center"]), "orientation": list(bone["dbb_orientation"]),
                             "rotation_order": str(bone["dbb_rotation_order"]),
                             "inherits_scale": bool(bone["dbb_inherits_scale"])})
            pb = self.arm.pose.bones[name]
            world[name] = axes.matrix_to_daz([list(r) for r in pb.matrix @ bone.matrix_local.inverted()])
            if pb.rotation_mode in self.exporter.EULER_MODES:
                cmap = self.exporter.daz_channel_map(bone)
                near[name] = [cmap[a][1] * math.degrees(pb.rotation_euler[cmap[a][0]]) for a in "xyz"]
        ch = pose.channels_from_world(skeleton, world, near=near)
        return {self.bones[n][0]: {k: (list(ch[n][k]) if k != "general_scale" else ch[n][k])
                                   for k in ("rotation", "translation", "scale", "general_scale")} for n in ch}

    def user_channels(self):
        """What Daz is given: the channels with the slider constraints muted (offset channels: the user's own part),
        except the rotation of a bone with slider offsets: the total Blender's drivers read minus what its "offset"
        helper adds, as the Daz loader sets it from an exported pose (format/SPEC.md "DSON assets written by Blender to
        Daz", Sliders), so that Daz shows that total. Read muted instead, a total past 180 degrees comes to Daz as an
        unwrapped sum its correctives read while Blender's drivers read it wrapped: a bone a constraint turns (Rigify)
        has no own channels to keep the reading near (plan item 9.3a rerun after 10.4, rigify-20: l_thigh X -136.3 with
        Knees Up Left adding -44.8, -181.1 in Daz and 178.9 in Blender)."""
        limits = self.muted(LIMITS)  # Daz is given the own values and clamps them itself (plan item 17.3)
        try:
            total = self.channels()
            cons = self.muted(SLIDER)
            try:
                out = self.channels()
            finally:
                for c in cons:
                    c.mute = False
        finally:
            for c in limits:
                c.mute = False
            bpy.context.view_layer.update()
        ev = self.arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for name, (key, _) in self.bones.items():
            helper = ev.pose.bones.get(sliders.helper_name(name, "offset"))
            if helper is None or not any(f"{key}/rotation/{a}" in self.offset_keys for a in "xyz"):
                continue
            cmap = self.exporter.daz_channel_map(self.arm.data.bones[name])
            out[key]["rotation"] = [t - cmap[a][1] * math.degrees(helper.rotation_euler[cmap[a][0]])
                                    for t, a in zip(total[key]["rotation"], "xyz")]
        return out

    def values(self):
        bpy.context.view_layer.update()
        key = self.mesh.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        out = {cid: float(key.key_blocks[name].value) for name, cid in self.morphs.items() if name in key.key_blocks}
        if self.driven_rotations:
            ch = self.channels()
            for k, axis, cid in self.driven_rotations:
                out[cid] = ch[k]["rotation"]["xyz".index(axis)]
        return out

    def snapshot(self, out_dir, label, mode, daz=None, expect="pass", posed=None):
        bpy.context.view_layer.update()
        verts = array.array("f")
        for _, o in self.objects:
            for p in evaluated_vertices(o):
                verts.extend(p)
        with open(os.path.join(out_dir, label + ".f32"), "wb") as f:
            verts.tofile(f)
        points = {}
        for name, (key, b) in self.bones.items():
            head, _, end = posed_bone_points(self.arm, name, b["end"])
            points[key] = list(head) + list(end)
        entry = {"label": label, "mode": mode, "daz": daz or label, "expect": expect, "package": self.name,
                 "limits": bool(self.importer.limits_state(self.arm)),
                 "sliders": {s["id"]: float(self.arm[s["prop"]]) for s in self.sliders},
                 "posed": posed or {}, "channels": self.user_channels(), "values": self.values(), "bones": points,
                 "vertex_file": os.path.join(os.path.basename(out_dir), label + ".f32")}
        return entry, verts

    def fps(self):
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, FPS_FRAMES
        t = time.perf_counter()
        for f in range(1, FPS_FRAMES + 1):
            scene.frame_set(f)
        return round(FPS_FRAMES / (time.perf_counter() - t), 2)

    # ---- posing
    def pose_by_hand(self, rng, names, frame=11):
        """Random own values on the given Daz bones, keyed at frame 1 (as imported) and `frame`; the scene is left at
        `frame`. Returns what was set (Daz degrees and cm)."""
        posed = {}
        for name in names:
            key, b = self.bones[name]
            pb = self.arm.pose.bones[name]
            cmap = self.importer.channel_map(b)
            rot = {}
            for a in "xyz":
                if f"{key}/rotation/{a}" in self.driven_keys:
                    continue
                idx, sign = cmap[a]
                pb.keyframe_insert("rotation_euler", index=idx, frame=1)
                v = rng.uniform(-25.0, 25.0)
                pb.rotation_euler[idx] = sign * math.radians(v)
                pb.keyframe_insert("rotation_euler", index=idx, frame=frame)
                rot[a] = v
            tr = [0.0, 0.0, 0.0]
            axes_moved = [k for k, a in enumerate("xyz") if f"{key}/translation/{a}" in self.offset_keys]
            if axes_moved:
                pb.keyframe_insert("location", frame=1)
                for k in axes_moved:
                    tr[k] = rng.uniform(-0.3, 0.3)
                tmap = self.importer.translation_map(b)
                pb.location = [sum(tmap[i][k] * tr[k] for k in range(3)) for i in range(3)]
                pb.keyframe_insert("location", frame=frame)
            posed[key] = {"rotation": rot, "translation": tr}
        bpy.context.scene.frame_set(1)
        bpy.context.scene.frame_set(frame)
        return posed

    def pick(self, rng, n, body):
        """Random own values for n sliders: an expression preset, a viseme, the tongue, `body` body controls, others;
        the first one that can go below 0 does."""
        chosen = []

        def take(cands):
            have = {c["id"] for c in chosen}
            cands = [s for s in cands if s["id"] not in have and s["id"] in self.ranges]
            if cands:
                chosen.append(rng.choice(cands))

        take([s for s in self.sliders if s["key"].endswith("/Expressions")])
        take([s for s in self.sliders if s["key"].endswith("/Visemes")])
        take([s for s in self.sliders if "tongue" in s["label"].lower()])
        for _ in range(body):
            take([s for s in self.sliders if not s["key"].startswith(HEAD)])
        while len(chosen) < n:
            take(self.sliders)
        values, negative = {}, False
        for s in chosen:
            lo, hi = self.ranges[s["id"]]
            if not negative and lo < 0.0:
                values[s["id"]] = rng.uniform(lo, min(hi, 0.0))
                negative = True
            else:
                values[s["id"]] = rng.uniform(lo, hi)
        return values

    def past_limit(self, name, axis, margin):
        """Turns bone `name` about Daz `axis` to `margin` degrees past the upper limit its record gives (the own value
        set so that the total, with what the sliders add, is there). Returns {axis, bound, total, own}."""
        key, b = self.bones[name]
        _lo, hi = b["rotation_limits"][axis]
        cons = self.muted(LIMITS)
        try:
            now = self.channels()[key]["rotation"]["xyz".index(axis)]
        finally:
            for c in cons:
                c.mute = False
        pb = self.arm.pose.bones[name]
        idx, sign = self.importer.channel_map(b)[axis]
        own = sign * math.degrees(pb.rotation_euler[idx]) + hi + margin - now
        pb.rotation_euler[idx] = sign * math.radians(own)
        return {"axis": axis, "bound": hi, "total": hi + margin, "own": own}

    def eyelid_past_limit(self, most=6):
        """Head sliders that drive an eyelid's rotation to its limit (the eyelids' rotations are channels only
        formulas drive, clamped to their limits): each slider at either end on its own, then the ones pushing one
        eyelid channel furthest toward a limit together (at most `most`). Returns {sliders, control, value, bound} or
        None; the sliders are left at 0."""
        controls = {c["id"]: c for r in self.recs for c in r.get("controls", [])}
        lids = []
        for key, axis, cid in self.driven_rotations:
            bone = key.split("/", 1)[1]
            c = controls.get(cid)
            if "eyelid" in bone and c and c["clamped"]:
                idx, sign = self.importer.channel_map(self.bones[bone][1])[axis]
                lids.append((bone, idx, sign, cid, float(c["min"]), float(c["max"])))

        def read():
            bpy.context.view_layer.update()
            ev = self.arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
            return [sign * math.degrees(ev.pose.bones[bone].rotation_euler[idx]) for bone, idx, sign, *_ in lids]

        def at_bound(values):
            for (_b, _i, _s, cid, lo, hi), v in zip(lids, values):
                for bound in (lo, hi):
                    if abs(v - bound) < 1e-6:
                        return cid, v, bound
            return None

        self.set_sliders({})
        base = read()
        moves = []  # (slider id, value, change of each eyelid channel)
        for s in self.sliders:
            if not s["key"].startswith(HEAD) or s["id"] not in self.ranges:
                continue
            for v in self.ranges[s["id"]]:
                if v == 0.0:
                    continue
                self.set_sliders({s["id"]: v})
                got = read()
                hit = at_bound(got)
                if hit:
                    self.set_sliders({})
                    return {"sliders": {s["id"]: v}, "control": hit[0], "value": hit[1], "bound": hit[2]}
                moves.append((s["id"], v, [g - b for g, b in zip(got, base)]))
        for k, (_b, _i, _s, cid, lo, hi) in enumerate(lids):
            for direction in (1.0, -1.0):
                chosen = {}
                for sid, v, d in sorted(moves, key=lambda m: -direction * m[2][k]):
                    if direction * d[k] <= 0.0 or sid in chosen or len(chosen) >= most:
                        continue
                    chosen[sid] = v
                    self.set_sliders(chosen)
                    hit = at_bound(read())
                    if hit:
                        self.set_sliders({})
                        return {"sliders": chosen, "control": hit[0], "value": hit[1], "bound": hit[2]}
        self.set_sliders({})
        return None

    def find_slider(self, *needles):
        for needle in needles:
            for s in self.sliders:
                if s["id"] == needle or needle in s["id"]:
                    return s
        return None


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"sliders-{version}")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    checks, info, entries = {}, {"blender": bpy.app.version_string}, []
    rng = random.Random(SEED)

    # ---- regression: the plain package (every control baked) and the sliders package at the export values
    plain = Figure(run, "pkg-plain")
    info["import_plain"] = {"seconds": round(plain.seconds, 2), "timings": plain.report["timings"]}
    e, plain_verts = plain.snapshot(out_dir, "plain", "regression", daz="truth")
    entries.append(e)
    info["package_bytes"] = {"pkg-plain": folder_size(plain.folder),
                             "pkg-sliders": folder_size(os.path.join(run, "pkg-sliders"))}
    info["blend_bytes"] = {"pkg-plain": blend_size(os.path.join(run, f"plain-{version}.blend"))}
    hip = plain.arm.pose.bones["hip"]
    for f, angle in ((1, 0.0), (30, 0.5), (60, -0.3)):
        hip.rotation_euler = (angle, angle, 0.0)
        hip.keyframe_insert("rotation_euler", frame=f)
    info["fps"] = {"pkg-plain bone animation": plain.fps()}

    fig = Figure(run, "pkg-sliders")
    rep = fig.report
    info["import_sliders"] = {"seconds": round(fig.seconds, 2), "timings": rep["timings"],
                              "drivers": rep["objects"][fig.root["id"]].get("drivers"), "sliders": rep["sliders"],
                              "warnings": rep["warnings"][:40], "warning_count": len(rep["warnings"])}
    e, slider_verts = fig.snapshot(out_dir, "export", "regression", daz="truth")
    entries.append(e)
    info["blend_bytes"]["pkg-sliders"] = blend_size(os.path.join(run, f"sliders-{version}.blend"))
    worst = max(abs(a - b) for a, b in zip(plain_verts, slider_verts)) if len(plain_verts) == len(slider_verts) else 1e9
    info["regression_plain_vs_sliders_cm"] = worst
    checks["regression_same_as_plain"] = worst < TOL_CM

    groups = {g["key"]: g["count"] for g in daz["info"]["groups"]}
    keys = {}
    for s in fig.sliders:
        keys[s["key"]] = keys.get(s["key"], 0) + 1
    info["slider_count"] = len(fig.sliders)
    info["slider_groups"] = keys
    checks["slider_groups_as_in_daz"] = keys == groups
    exported = {s["id"]: s["value"] for s in fig.sliders}
    checks["sliders_at_export_values"] = all(abs(float(fig.arm[s["prop"]]) - s["value"]) < 1e-9 for s in fig.sliders)
    dialled = daz["info"]["dialled"]
    info["dialled"] = {k: [v, exported.get(k)] for k, v in dialled.items()}
    checks["dialled_controls_exported"] = all(isinstance(v, (int, float)) and k in exported
                                              and abs(exported[k] - v) < 1e-6 for k, v in dialled.items())
    drivers = info["import_sliders"]["drivers"] or {}
    checks["drivers_made"] = all(drivers.get(k, 0) > 0 for k in ("expressions", "offsets", "pivots"))
    bad = [w for w in rep["warnings"] if any(s in w.lower() for s in ("not driven", "longer than", "formula"))]
    info["driver_warnings"] = bad[:20]
    checks["everything_driven"] = not bad

    names = [s["id"] for s in fig.sliders]
    for f in (1, 21, 41, FPS_FRAMES):
        for cid in rng.sample(names, 12):
            prop = next(s["prop"] for s in fig.sliders if s["id"] == cid)
            fig.arm[prop] = rng.uniform(*fig.ranges[cid])
            fig.arm.keyframe_insert(fig.importer.prop_path(prop), frame=f)
    info["fps"]["pkg-sliders slider animation"] = fig.fps()
    fig.reset_pose()

    # ---- native combinations
    native_posed = 0
    for k in range(NATIVE):
        fig.reset_pose()
        if k == 0:
            values = {s["id"]: rng.uniform(*fig.ranges[s["id"]]) * 0.3 for s in fig.sliders if s["id"] in fig.ranges}
        else:
            values = fig.pick(rng, rng.randint(8, 16), body=2)
        fig.set_sliders(values)
        posed = None
        if k % 2 == 1:
            posed = fig.pose_by_hand(rng, rng.sample(fig.slider_bones, min(8, len(fig.slider_bones))))
            native_posed += 1
        label = f"native-{k:02d}" + ("-posed" if posed else "")
        e, _ = fig.snapshot(out_dir, label, "native", posed=posed)
        entries.append(e)
    # negative control: the largest joint-centre move without the centre constraints
    fig.reset_pose()
    s = fig.find_slider("Genesis9:Manic EF 09", "/Expressions")
    pivot_slider = s or next(x for x in fig.sliders if x["key"].endswith("/Expressions"))
    fig.set_sliders({pivot_slider["id"]: fig.ranges[pivot_slider["id"]][1]})
    e, _ = fig.snapshot(out_dir, "native-pivot", "native")
    entries.append(e)
    cons = fig.muted(f"{SLIDER} Centre")
    info["centre_constraints_muted"] = len(cons)
    e, _ = fig.snapshot(out_dir, "native-pivot-no-centres", "native", daz="native-pivot", expect="fail")
    entries.append(e)
    for c in cons:
        c.mute = False
    info["native"] = {"combinations": NATIVE, "posed_by_hand": native_posed, "pivot_slider": pivot_slider["id"]}

    # ---- plan item 17.3: bones past Daz's limits, the limits on in Blender and Daz, then off in both
    fig.reset_pose()
    have = all(axis in (fig.bones[n][1].get("rotation_limits") or {}) for n, axis in LIMIT_POSES if n in fig.bones)
    checks["limits_in_package"] = have and fig.limited >= 138 and all(n in fig.bones for n, _ in LIMIT_POSES)
    info["limited_bones"] = fig.limited
    if checks["limits_in_package"]:
        eyelid = fig.eyelid_past_limit()
        info["limits_eyelid"] = eyelid
        checks["limits_eyelid_at_limit"] = eyelid is not None
        fig.set_sliders(eyelid["sliders"] if eyelid else {})
        past = {n: fig.past_limit(n, axis, LIMIT_MARGIN) for n, axis in LIMIT_POSES}
        posed = {fig.bones[n][0]: {"rotation": {p["axis"]: p["own"]}, "translation": [0.0, 0.0, 0.0]}
                 for n, p in past.items()}
        fig.importer.set_limits(fig.arm, True)
        shown = fig.channels()
        for n, p in past.items():
            p["blender"] = shown[fig.bones[n][0]]["rotation"]["xyz".index(p["axis"])]
        info["limits_posed"] = past
        checks["limits_clamp_in_blender"] = all(abs(p["blender"] - p["bound"]) < 1e-3 for p in past.values())
        e, _ = fig.snapshot(out_dir, "limits-on", "limits", posed=posed)
        entries.append(e)
        fig.importer.set_limits(fig.arm, False)
        e, _ = fig.snapshot(out_dir, "limits-off", "limits", posed=posed)
        entries.append(e)
        # negative control: Blender without its limits against Daz with them
        e, _ = fig.snapshot(out_dir, "limits-off-vs-daz-on", "limits", daz="limits-on", expect="fail", posed=posed)
        entries.append(e)
    fig.reset_pose()
    fig.set_sliders({})

    # ---- Rigify
    fig.reset_pose()
    fig.set_sliders({})
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    result = rigify_rig.add_rigify(bpy.context, fig.arm)
    info["rigify"] = result
    rig = bpy.data.objects[result["rig"]]
    _, follow = rigify_rig.plan()
    controls = [pb for pb in rig.pose.bones if not pb.name.startswith(SKIP_PREFIXES)]
    switches = [pb for pb in rig.pose.bones if "IK_FK" in pb]
    # IK stretch starts off (user decision 2026-12-06): the switch at 0 and no IK bone may stretch
    bpy.context.view_layer.update()
    stretchy = {}  # every bone of an IK chain -> its IK stretch as evaluated
    for pb in rig.pose.bones:
        for c in pb.constraints:
            b = pb if c.type == "IK" else None
            for _ in range(c.chain_count or 1) if b else ():
                if b is None:
                    break
                stretchy[b.name] = b.ik_stretch
                b = b.parent
    info["rigify_ik_stretch"] = {"switches": {n: rig.pose.bones[n]["IK_Stretch"] for n in result["ik_stretch_off"]},
                                 "ik_bones": stretchy}
    checks["rigify_ik_stretch_off"] = (len(result["ik_stretch_off"]) == 4
                                       and all(rig.pose.bones[n]["IK_Stretch"] == 0.0 for n in result["ik_stretch_off"])
                                       and len(stretchy) >= 8 and all(v == 0.0 for v in stretchy.values()))
    rest = {pb.name: pb.matrix_basis.copy() for pb in controls}
    face = [n for n in fig.slider_bones if n not in follow]
    info["rigify_face_bones"] = len(face)

    def rigify_rest():
        for pb in controls:
            pb.matrix_basis = rest[pb.name]

    rigify_rest()
    e, _ = fig.snapshot(out_dir, "rigify-rest", "rigify")
    entries.append(e)
    followed = [e["channels"][fig.bones[n][0]] for n in follow if n in fig.bones]
    dev = max(max(abs(v) for v in c["rotation"] + c["translation"]) for c in followed)
    info["rigify_rest_channel_max"] = dev
    checks["rigify_rest_is_daz_rest"] = dev < 1e-3
    rigify_posed = 0
    for k in range(1, RIGIFY):
        fig.reset_pose()
        amp = (10, 20, 30)[k % 3]
        for pb in controls:
            rot = Euler([math.radians(rng.uniform(-amp, amp)) for _ in range(3)]).to_quaternion()
            loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
            pb.matrix_basis = rest[pb.name] @ Matrix.LocRotScale(loc, rot, None)
        for pb in switches:
            pb["IK_FK"] = float(rng.random() < 0.5)
        if k == 1:
            values = {s["id"]: rng.uniform(*fig.ranges[s["id"]]) * 0.3 for s in fig.sliders if s["id"] in fig.ranges}
        else:
            values = fig.pick(rng, rng.randint(8, 16), body=3)
        fig.set_sliders(values)
        posed = None
        if k % 2 == 0 and face:
            posed = fig.pose_by_hand(rng, rng.sample(face, min(8, len(face))))
            rigify_posed += 1
        label = f"rigify-{k:02d}-amp{amp}" + ("-posed" if posed else "")
        e, _ = fig.snapshot(out_dir, label, "rigify", posed=posed)
        entries.append(e)
    # negative control: body sliders with the Daz bones copying the Rigify helpers in world space
    fig.reset_pose()
    rigify_rest()
    body = {}
    for needle in ("body_ctrl_WaistBend", "Fist", "body_ctrl_NeckHeadSide"):
        s = fig.find_slider(needle)
        if s:
            body[s["id"]] = fig.ranges[s["id"]][1]
    fig.set_sliders(body)
    e, _ = fig.snapshot(out_dir, "rigify-body", "rigify")
    entries.append(e)
    switched = []
    for pb in fig.arm.pose.bones:
        c = pb.constraints.get(rigify_rig.CONSTRAINT)
        if c is not None and c.subtarget.startswith(rigify_rig.LOCAL_PREFIX):
            switched.append((c, c.subtarget))
            c.subtarget = rigify_rig.HELPER_PREFIX + pb.name
            c.owner_space = c.target_space = "WORLD"
    e, _ = fig.snapshot(out_dir, "rigify-body-world-copy", "rigify", daz="rigify-body", expect="fail")
    entries.append(e)
    for c, sub in switched:
        c.subtarget = sub
        c.owner_space = c.target_space = "LOCAL"
    # negative control: IK Stretch on and the hand and foot targets beyond reach, so Rigify scales the limbs (Daz's
    # dual-quaternion skinning blends scale differently)
    fig.reset_pose()
    rigify_rest()
    fig.set_sliders({})
    stretch = [rig.pose.bones[n] for n in result["ik_stretch_off"]]
    for pb in stretch:
        pb["IK_Stretch"] = 1.0
        pb["IK_FK"] = 0.0
    bpy.context.view_layer.update()
    for target, base in (("hand_ik", "ORG-upper_arm"), ("foot_ik", "ORG-thigh")):
        for s in (".L", ".R"):
            pb, head = rig.pose.bones[target + s], rig.pose.bones[base + s].head.copy()
            m = pb.matrix.copy()
            m.translation = head + (m.translation - head) * 1.3
            pb.matrix = m
            bpy.context.view_layer.update()
    e, _ = fig.snapshot(out_dir, "rigify-stretch", "rigify", expect="fail")
    entries.append(e)
    stretched = max(max(abs(v * c["general_scale"] - 1.0) for v in c["scale"]) for c in e["channels"].values())
    info["rigify_stretch_scale"] = stretched
    for pb in stretch:
        pb["IK_Stretch"] = 0.0
    rigify_rest()
    info["rigify_combinations"] = {"combinations": RIGIFY, "posed_by_hand": rigify_posed, "body_sliders": body,
                                   "world_copy_switched": len(switched), "stretch_scale": stretched}

    native = [x for x in entries if x["mode"] == "native" and x["expect"] == "pass"]
    rigify = [x for x in entries if x["mode"] == "rigify" and x["expect"] == "pass"]
    checks["native_20_combinations_half_posed"] = len(native) >= 20 and native_posed >= 10
    checks["rigify_20_combinations_half_posed"] = len(rigify) >= 20 and rigify_posed >= 10
    checks["negative_controls_made"] = (info["centre_constraints_muted"] > 0 and len(switched) > 0 and len(body) >= 2
                                        and stretched > 0.05)

    path = os.path.join(run, f"sliders-combos-{version}.json")
    with open(path, "w", encoding="ascii") as f:
        json.dump({"run": run, "blender": bpy.app.version_string,
                   "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                   "offsets": fig.offsets, "driven": fig.driven,
                   "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                   "combos": entries, "info": info, "checks": checks}, f)
    info["written"] = path
    _ext.finish(args, checks, info)


if __name__ == "__main__":  # tests/blender/roundtrip_sliders_g9.py imports Figure
    main()
