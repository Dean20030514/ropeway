# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 153, Blender side: four cases that users of other bridges reported and nobody here had measured, on a
run of tests/daz/reported.dsa in mode "send". Every vertex against what Daz showed, in Daz cm; `--case` one of

  scale  the figure's own Scale at 100, 110 and 90 %: the posed figure, clothes sent alone onto it, the hip moved on by a
         pose update, a box in the hand and one on the figure, a second figure in the hand; the Rigify rig on it (nothing
         moves, no bone stretched, hands and feet reach IK controls moved 10 cm); for Daz: that pose, the figure made 120 %
         in Blender, shoes made around it;
  hands  the hand dials before and after Add Rigify Control Rig on Genesis 9, 8, 8.1 and 3, one dialled before the rig
         is added, with the hand turned and the forearm twisted, at FK and IK; the palm controls; for Daz: the dial and the
         controls' part;
  moved  the figure in clothes with its boxes moved 1, 10 and 100 m and turned 90 degrees, by its armature, its hip and
         the Rigify rig's object, root and torso, the armature alone while there is a rig, and both objects: nothing may
         stretch (a mesh of the same vertices on one bone says what single precision does at that distance), and the box on
         the figure itself goes with the armature object, never with the hip or the rig; a hip that walks 2 m, with the rig
         too; for Daz: the figure moved each way;
  uv     Genesis 8.1 with HD expressions and two UV sets: both maps corner by corner against the library's DSON files,
         which map each material reads, the top Multires level against Daz's points, also after going down to level 0; the
         figure's shape sent again (the base is Daz's, the HD detail stays and the report says so), and a shell on it;
  axes   root plan items 161 and 162, on the packages of `hands`: both elbows bent as in Daz from -135 to 10 degrees, at IK
         without and with the pole control (the skin as the Daz bones give it), the wrist bent too (the hand where the
         control is); every finger's own control turned 40 degrees about its X axis, 5 to the side, and scaled down to 0.7
         (each segment turns about Daz's bend channel, the way Hand Fist turns it), and the skin the same with and without
         the limits as long as no segment is past them.

Negative controls: the scale divided out of the armature, the slider constraints muted, a Stretch To from the chest to a
fixed point, the second UV map deleted, the rig with the axes from before item 161.

Run: cargo xtask blender-run --version all tests/blender/check_reported.py -- --run work/daz-runs/<send run> --case scale
     [--only g9,g8f]
What goes to Daz is in <run>/reported-<version>/<case>.json; then
     cargo xtask daz-run transfer --script tests/daz/reported.dsa --instance ReportedBack --job <job.json>, job.json
     {"mode": "back", "combos": ["<run>/reported-5.3/scale.json", ...]}
Last, what Daz made of the shoes: --case shoes --back work/daz-runs/<back run>.
"""

import gzip
import importlib
import json
import math
import os
import shutil
import sys

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
from _checks import switch_all  # noqa: E402
from dbb_format import hd, package, pose, subd  # noqa: E402

TOL_CM = 0.01
# Hand Grasp at -1 bends the palm bones of Genesis 8.1, 8 and 3 past their limits, which Add Rigify turns off with all but
# the fingers' (their controls turn about other axes): measured 0.096, 5.5 without the fingers'
PALM_TOL_CM = {"HandGrasp -1": 0.12}
# a forearm twisted by 60 degrees and bent by 45: Rigify's hinge leaves 0.086 on Genesis 9 (1.12 before item 161)
TWISTED_IK_TOL_CM = {"g9": 0.1}
WRAPPED_TOL_CM = 0.05  # measured: 0.027 on eight vertices of the ring fingers with Hand Fist at 1
HALF_ROUND = math.radians(150)
RED_CM = 1.0  # what a negative control is off by at least
# moved that far (metres), the most a vertex may be off a rigid move. Single precision is 0.0008 cm at 100 m for one
# number; measured at 100 m: a mesh on one bone 0.0014 cm, the figures, whose bones hang one from the other, 0.013
# single precision, bone upon bone; measured 0.0008, 0.0021 (Genesis 9 with the rig's object moved) and 0.017
MOVED_TOL_CM = {1: 0.001, 10: 0.003, 100: 0.02}
LENGTH_TOL = 1e-3  # of a bone's length or scale: 0.04 cm on a thigh; measured 0.0004 at 100 m
UV_TOL = 1e-6
SCALES = (100, 110, 90)
LIBRARY = "C:/Users/Public/Documents/My DAZ 3D Library/data/DAZ 3D/Genesis 8"
UV_FILES = {"Base Female": "Female/UV Sets/DAZ 3D/Base/Base Female.dsf",
            "Base 8.1 Female": "Female 8_1/UV Sets/DAZ 3D/Base/Base 8.1 Female.dsf"}


def world(obj):
    """The evaluated vertices of `obj` in the world, in Daz cm, as Blender has them (double precision from there on)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", co)
        at = co.reshape(-1, 3).astype(np.float64) @ np.array(ev.matrix_world.to_3x3()).T + np.array(ev.matrix_world.translation)
    finally:
        ev.to_mesh_clear()
    return np.stack([at[:, 0], at[:, 2], -at[:, 1]], axis=1) * 100.0


def far(a, b):
    """The largest distance (cm) between points of `a` and `b` in the same places."""
    assert a.shape == b.shape, (a.shape, b.shape)
    return float(np.linalg.norm(a - b, axis=1).max())


class Sent:
    """What a package of the run gives in an empty file; `take` adds another."""

    def __init__(self, run, name, **options):
        self.run = run
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        addon_utils.enable("rigify", default_set=True)
        self.rr, self.exporter, self.clothing = (importlib.import_module(f"{_ext.MODULE}.{m}")
                                                 for m in ("rigify_rig", "exporter", "clothing"))
        self.objects = {}  # node label -> mesh object
        self.warnings = {}
        report = self.take(name, **options)
        recs = self.package.object_list()
        self.record = next(r for r in recs if r["type"] == "figure" and not r["conform_target"])
        self.arm = bpy.data.objects[report["armatures"][self.record["id"]]]
        self.mesh = self.objects[self.record["label"]]
        self.on = [[g.group for g in v.groups if g.weight > 0] for v in self.mesh.data.vertices]
        self.wrapped = 0.0

    def take(self, name, update=False, **options):
        folder = os.path.join(self.run, name)
        options = {"subdivision": False, "collision": False, **options}
        report = self.importer.import_package(folder, bpy.context, **options)
        self.warnings[name] = report["warnings"][:8]
        if not update:
            self.package = package.read_package(folder)
            for r in self.package.object_list():
                entry = report["objects"].get(r["id"])
                if entry and entry.get("object"):
                    self.objects[r["label"]] = bpy.data.objects[entry["object"]]
        bpy.context.view_layer.update()
        return report

    def seen(self):
        bpy.context.view_layer.update()
        return {label: world(o) for label, o in self.objects.items()}

    def half_round(self):
        """Which of the figure's vertices hang on two bones turned nearly half round from each other."""
        turned_ = [turned(self.arm.pose.bones[g.name]) if g.name in self.arm.pose.bones else None
                   for g in self.mesh.vertex_groups]
        pairs = {(a, b) for a, x in enumerate(turned_) for b, y in enumerate(turned_)
                 if a < b and x is not None and y is not None and x.rotation_difference(y).angle > HALF_ROUND}
        return np.array([any((min(a, b), max(a, b)) in pairs for a in v for b in v) for v in self.on] if pairs
                        else np.zeros(len(self.on)), dtype=bool)

    def off(self, name):
        """{label: cm} from what Daz showed as `name`. The figure's vertices between two bones turned nearly half round
        from each other are in `self.wrapped` instead: dual quaternion skinning goes the other way about there."""
        with open(os.path.join(self.run, name + ".truth.json"), encoding="ascii") as f:
            truth = json.load(f)
        got, out = self.seen(), {}
        for n, want in truth.items():
            want, at = np.array(want).reshape(-1, 3), got[n]
            if n == self.record["label"]:
                over = self.half_round()
                if over.any():
                    self.wrapped = max(self.wrapped, far(at[over], want[over]))
                    at, want = at[~over], want[~over]
            out[n] = far(at, want)
        return out

    def rigify(self):
        """The panel's button; the rig."""
        bpy.context.view_layer.objects.active = self.arm
        for o in bpy.context.view_layer.objects:
            o.select_set(o is self.arm)
        assert bpy.ops.object.dbb_add_rigify() == {"FINISHED"}
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()
        return self.rr.control_rig(self.arm)

    def dial(self, name, value):
        """The slider Daz calls `name` (pCTRLlHandFist) at `value`."""
        prop = next(str(s["prop"]) for s in self.arm["dbb_sliders"] if name in str(s["id"]).split(":"))
        self.arm[prop] = float(value)
        self.arm.update_tag()
        bpy.context.view_layer.update()

    def at_rest(self):
        for pb in self.arm.pose.bones:
            pb.matrix_basis = Matrix()
        for s in self.arm.get("dbb_sliders", []):
            self.arm[str(s["prop"])] = 0.0
        self.arm.update_tag()
        bpy.context.view_layer.update()


def worst(off):
    return max(off.values())


def switch(rig, rr, value):
    switch_all(rig, rr, value)
    bpy.context.view_layer.update()


class Back:
    """What goes to Daz Studio: <run>/reported-<version>/<case>.json for reported.dsa's mode "back"."""

    def __init__(self, run, version, case):
        self.out = os.path.join(run, "reported-" + version, case)
        self.tag, self.figures = version, {}
        shutil.rmtree(self.out, ignore_errors=True)
        os.makedirs(self.out)

    def add(self, key, pct, name, manifest, sent=None, **more):
        item = {"name": name, "manifest": manifest.replace("\\", "/"), **more}
        if sent is not None:
            path = os.path.join(self.out, f"{key}-{pct}-{name}.expected.json")
            with open(path, "w", encoding="ascii") as f:
                json.dump({"vertices": [round(float(c), 5) for c in world(sent.mesh).ravel()],
                           "half_round": np.flatnonzero(sent.half_round()).tolist()}, f)
            item["expected"] = path.replace("\\", "/")
        self.figures.setdefault(f"{key}|{pct}", []).append(item)

    def pose(self, sent, key, pct, name, info):
        """The pose as it is now."""
        bpy.context.view_layer.update()
        content = os.path.join(self.out, "content", f"{key}-{pct}-{name}")
        os.makedirs(content)
        r = sent.exporter.export_to_daz(bpy.context, sent.mesh, content, os.path.join(self.out, f"{key}-{pct}-{name}"),
                                        export_pose=True, pose_name=name)
        info[f"{name}_sent_warnings"] = r["warnings"][:6]
        self.add(key, pct, name, os.path.join(r["package"], "manifest.json"), sent)

    def write(self):
        with open(self.out + ".json", "w", encoding="ascii") as f:
            json.dump({"tag": self.tag, "figures": self.figures}, f)


# ---------------------------------------------------------------- the figure's own Scale

def stretched(rig):
    """The largest difference from 1 of a bone's length over its rest length, of the rig's bones with a Stretch To."""
    bpy.context.view_layer.update()
    rows = [(abs((pb.tail - pb.head).length / pb.bone.length - 1.0), pb.name) for pb in rig.pose.bones
            if not pb.name.startswith("VIS_")  # the lines to the pole controls
            and any(c.type == "STRETCH_TO" and not c.mute and c.influence > 0 for c in pb.constraints)]
    return max(rows), len(rows)


LIMBS = (("hand_ik", "ORG-upper_arm", "ORG-forearm", "ORG-hand", ("hand", "Hand")),
         ("foot_ik", "ORG-thigh", "ORG-shin", "ORG-foot", ("foot", "Foot")))


def reach(s, rig, scale):
    """Every hand and foot IK control moved 10 cm (in the world) toward the limb's root: how far (cm) the Rigify hands and
    feet are from their controls, the Daz ones from Rigify's, and the largest change of a limb bone's length."""
    pbs, out = rig.pose.bones, {"control": 0.0, "daz": 0.0, "length": 0.0}
    names = s.arm.pose.bones
    for side in (".L", ".R"):
        for control, upper, lower, end, daz in LIMBS:
            c = pbs[control + side]
            to_root = (pbs[upper + side].head - c.matrix.translation).normalized()
            c.matrix = Matrix.Translation(to_root * (0.10 / scale)) @ c.matrix
            bpy.context.view_layer.update()
            for bone in (upper, lower):
                pb = pbs[bone + side]
                out["length"] = max(out["length"], abs((pb.tail - pb.head).length - pb.bone.length) * 100.0)
            out["control"] = max(out["control"], (pbs[end + side].head - pbs[control + side].head).length * 100.0)
            old, new = side[1].lower() + daz[1], f"{side[1].lower()}_{daz[0]}"
            hand = names[new if new in names else old]
            out["daz"] = max(out["daz"], (s.arm.matrix_world @ hand.head - rig.matrix_world @ pbs[end + side].head).length * 100.0)
    return {k: round(v, 6) for k, v in out.items()}


def shoes_of(mesh, arm):
    """A shell 0.6 cm (of the figure at 100 %) around both feet, as an object of its own."""
    names = {g.index: g.name for g in mesh.vertex_groups}
    feet = {v.index for v in mesh.data.vertices if v.groups and any(
        k in names[max(v.groups, key=lambda g: g.weight).group].lower() for k in ("foot", "toe", "metatarsal"))}
    faces = [p for p in mesh.data.polygons if all(i in feet for i in p.vertices)]
    used = sorted({i for p in faces for i in p.vertices})
    at = {i: k for k, i in enumerate(used)}
    me = bpy.data.meshes.new("Shoes")
    me.from_pydata([mesh.data.vertices[i].co + mesh.data.vertices[i].normal * 0.006 for i in used], [],
                   [[at[i] for i in p.vertices] for p in faces])
    me.uv_layers.new(name="UV")
    me.materials.append(bpy.data.materials.new("Leather"))
    obj = bpy.data.objects.new("Shoes", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = arm.matrix_world.copy()
    bpy.context.view_layer.update()
    return obj


def scale_case(run, keys, back, checks, info):
    for key in keys:
        for pct in SCALES:
            tag, factor = f"{key}-{pct}", pct / 100.0
            told, off = info.setdefault(tag, {}), {}
            told["off_cm"] = off
            s = Sent(run, tag + "-bare")
            told["armature_scale"] = [round(v, 7) for v in s.arm.matrix_world.to_scale()]
            checks[f"{tag}_scale_once"] = max(abs(v - factor) for v in told["armature_scale"]) < 1e-6
            off["bare"] = worst(s.off(tag + "-bare"))
            hip = s.arm.matrix_world @ s.arm.pose.bones["hip"].head
            s.take(tag + "-wear")
            wear = [o for label, o in s.objects.items() if label in told.setdefault("wear", s_labels(run, tag))]
            checks[f"{tag}_wear_attached"] = bool(wear) and all(o.find_armature() == s.arm for o in wear)
            off["wear_alone"] = worst(s.off(tag + "-whole"))
            s.take(tag + "-next", update=True)
            off["next"] = worst(s.off(tag + "-next"))
            travel = (s.arm.matrix_world @ s.arm.pose.bones["hip"].head - hip).length * 100.0
            told["hip_went_cm"] = round(travel, 5)
            checks[f"{tag}_hip_travel"] = abs(travel - 20.0 * factor) < 1e-3

            s = Sent(run, tag + "-whole")
            told["warnings"] = s.warnings[tag + "-whole"]
            off["whole"] = worst(s.off(tag + "-whole"))
            keep = s.arm.scale.copy()
            if pct != 100:
                s.arm.scale = keep / factor
                told["negative_no_scale_cm"] = round(worst(s.off(tag + "-whole")), 3)
                checks[f"{tag}_negative_no_scale"] = told["negative_no_scale_cm"] > RED_CM
                s.arm.scale = keep
            rig = s.rigify()
            told["rig_scale"] = [round(v, 7) for v in rig.matrix_world.to_scale()]
            off["rigify"] = worst(s.off(tag + "-whole"))
            s.take(tag + "-next", update=True)
            off["rigify_next"] = worst(s.off(tag + "-next"))
            switch(rig, s.rr, 0.0)
            told["ik_next_cm"] = round(worst(s.off(tag + "-next")), 5)
            checks[f"{tag}_as_daz_at_ik"] = told["ik_next_cm"] <= TOL_CM
            told["reach_cm"] = reach(s, rig, factor)
            checks[f"{tag}_ik_reaches"] = max(told["reach_cm"]["control"], told["reach_cm"]["length"]) < TOL_CM
            back.pose(s, key, pct, "posed", told)

            s = Sent(run, tag + "-whole")
            s.at_rest()
            rest = s.seen()
            rig = s.rigify()
            (told["stretched"], told["stretch_bones"]) = stretched(rig)
            checks[f"{tag}_nothing_stretched"] = told["stretched"][0] < LENGTH_TOL
            told["rest_ik_cm"] = {n: round(far(v, rest[n]), 5) for n, v in s.seen().items()}
            switch(rig, s.rr, 1.0)
            off["rest_rigify_fk"] = max(far(v, rest[n]) for n, v in s.seen().items())
            if pct == 110:
                s = Sent(run, tag + "-whole")
                s.arm.scale = s.arm.scale * (1.2 / 1.1)
                back.pose(s, key, pct, "bigger", told)
                s = Sent(run, tag + "-bare")
                s.at_rest()
                shoes = shoes_of(s.mesh, s.arm)
                content = os.path.join(back.out, "content", f"{key}-{pct}-shoes")
                os.makedirs(content)
                r = s.clothing.export_clothing(bpy.context, shoes, s.arm, content,
                                               os.path.join(back.out, f"{key}-{pct}-shoes"), projection="figure",
                                               content_type="Follower/Wardrobe/Footwear")
                back.add(key, pct, "shoes", os.path.join(r["package"], "manifest.json"), made=[r["assets"][0]["name"]])
                np.save(os.path.join(back.out, f"{key}-{pct}-shoes.npy"), world(shoes))
            if os.path.isdir(os.path.join(run, tag + "-rider")):
                s = Sent(run, tag + "-rider")
                off["rider"] = worst(s.off(tag + "-rider"))
                s.take(tag + "-rider-next", update=True)
                off["rider_next"] = worst(s.off(tag + "-rider-next"))
            told["off_cm"] = {k: round(v, 6) for k, v in off.items()}
            checks[f"{tag}_as_daz"] = worst(off) <= TOL_CM


def s_labels(run, tag):
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        return json.load(f)["info"][tag]["wear"]


def shoes_case(run, back_run, checks, info):
    """What Daz fitted: the shoes where Blender made them, still on the feet with the figure at 100 %, and sent back alone
    onto the figure in Blender."""
    names = sorted(n[:-len("-made.truth.json")] for n in os.listdir(back_run) if n.endswith("-made.truth.json"))
    for name in names:
        version, key, pct = name.split("-")
        with open(os.path.join(back_run, name + "-made.truth.json"), encoding="ascii") as f:
            fitted = {n: np.array(v).reshape(-1, 3) for n, v in json.load(f).items()}
        with open(os.path.join(back_run, name + "-made@100.truth.json"), encoding="ascii") as f:
            smaller = {n: np.array(v).reshape(-1, 3) for n, v in json.load(f).items()}
        with open(os.path.join(back_run, "result.json"), encoding="utf-8") as f:
            label = json.load(f)["info"][name + "-shoes"]["made"][0]
        made = np.load(os.path.join(run, "reported-" + version, "scale", f"{key}-{pct}-shoes.npy"))
        told = info[name] = {"where_made_cm": round(far(fitted[label], made), 5),
                             "at_100_cm": round(far(smaller[label] * (int(pct) / 100.0), fitted[label]), 5)}
        s = Sent(run, f"{key}-{pct}-bare")
        s.at_rest()
        before = set(bpy.data.objects)
        report = s.importer.import_package(os.path.join(back_run, name + "-made"), bpy.context, subdivision=False, collision=False)
        told["warnings"] = report["warnings"][:6]
        shoes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        checks[f"{name}_attached"] = len(shoes) == 1 and shoes[0].find_armature() == s.arm
        told["sent_alone_cm"] = round(far(world(shoes[0]), fitted[label]), 5)
        checks[f"{name}_stays_on"] = told["at_100_cm"] <= TOL_CM and told["sent_alone_cm"] <= TOL_CM
        checks[f"{name}_where_made"] = told["where_made_cm"] <= 0.1
    checks["there_are_some"] = bool(names)


# ---------------------------------------------------------------- hand dials

def turned(pb):
    return (pb.matrix @ pb.bone.matrix_local.inverted()).to_quaternion()


def hands_case(run, keys, back, checks, info):
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)["info"]
    for key in keys:
        name, told = key + "-hands", info.setdefault(key, {})
        dials = daz[name]["dials"]
        told["missing"] = daz[name]["missing"]
        of = (lambda d, s: f"body_ctrl_{s}{d}") if key == "g9" else (lambda d, s: f"pCTRL{s}{d}")

        def every_dial(s):
            out = {}
            for d, v in dials:
                for side in "lr":
                    s.dial(of(d, side), v)
                out[f"{d} {v}"] = round(worst(s.off(f"{name}@{d}@{v}")), 5)
                for side in "lr":
                    s.dial(of(d, side), 0)
            return out

        s = Sent(run, name)
        rest = s.seen()[s.record["label"]]
        told["before_rigify_cm"] = every_dial(s)
        wrapped = s.wrapped
        rig = s.rigify()
        told["at_rest_cm"] = round(far(s.seen()[s.record["label"]], rest), 5)
        switch(rig, s.rr, 1.0)
        told["after_rigify_cm"] = every_dial(s)
        # Add Rigify leaves the limits of the fingers on, which stop a dial that bends one too far; without them, as before
        # item 162, only what they stop differs
        s.importer.set_limits(s.arm, False)
        told["without_limits_cm"] = every_dial(s)
        s.importer.set_limits(s.arm, True)
        told["all_limits_cm"] = every_dial(s)
        s.importer.set_limits(s.arm, False, fingers=False)
        switch(rig, s.rr, 0.0)
        told["after_rigify_ik_cm"] = every_dial(s)
        switch(rig, s.rr, 1.0)
        cons = [c for pb in s.arm.pose.bones for c in pb.constraints if c.name.startswith(s.importer.SLIDER_CONSTRAINT)]
        for c in cons:
            c.mute = True
        told["negative_muted_cm"] = every_dial(s)
        fists = [v for k, v in told["negative_muted_cm"].items() if k.startswith("HandFist")]
        checks[f"{key}_negative_muted"] = min(fists) > RED_CM

        # with the hand turned, the forearm twisted and a finger bent; the rig takes the pose
        s = Sent(run, name)
        s.take(name + "-pose", update=True)
        posed = told["posed_cm"] = {"daz_bones": worst(s.off(name + "-pose"))}
        rig = s.rigify()
        for value in (0.5, 0, 1):
            s.dial(of("HandFist", "l"), value)
            posed[f"rigify {value}"] = worst(s.off(f"{name}-pose@{value}"))
            s.importer.set_limits(s.arm, True)
            posed[f"with limits {value}"] = worst(s.off(f"{name}-pose@{value}"))
            s.importer.set_limits(s.arm, False, fingers=False)
        s.dial(of("HandFist", "l"), 0.5)
        switch(rig, s.rr, 0.0)
        told["posed_ik_cm"] = round(worst(s.off(name + "-pose")), 5)
        checks[f"{key}_as_daz_at_ik"] = told["posed_ik_cm"] <= TWISTED_IK_TOL_CM.get(key, TOL_CM)
        switch(rig, s.rr, 1.0)

        # the palm's own controls: every Daz bone of the palm turns with them
        follow = s.rr.plan(s.arm)[1]
        palms = {d: o for d, o in follow.items() if o.startswith("ORG-palm")}
        controls = [pb for pb in rig.pose.bones if pb.name.startswith("palm")]
        s.dial(of("HandFist", "l"), 0)  # it turns them too
        was = s.seen()[s.record["label"]]
        start = {d: turned(s.arm.pose.bones[d]) for d in palms}
        for k, pb in enumerate(controls):
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = (math.radians(6 + k), 0.0, math.radians(8 - 2 * k))
        bpy.context.view_layer.update()
        turns = {d: math.degrees(turned(s.arm.pose.bones[d]).rotation_difference(start[d]).angle) for d in palms}
        apart = {d: math.degrees(turned(s.arm.pose.bones[d]).rotation_difference(turned(rig.pose.bones[o])).angle)
                 for d, o in palms.items()}
        told["palm"] = {"controls": len(controls), "turned": {d: round(v, 3) for d, v in turns.items()},
                        "off_rigify_deg": round(max(apart.values(), default=0.0), 5),
                        "skin_moved_cm": round(far(s.seen()[s.record["label"]], was), 3)}
        s.dial(of("HandFist", "l"), 0.5)
        checks[f"{key}_palm_follows"] = bool(palms) and min(turns.values()) > 1.0 and max(apart.values()) < 0.05
        back.pose(s, key, 100, "hand", told)

        # a fist made before the rig is added
        s = Sent(run, name)
        for side in "lr":
            s.dial(of("HandFist", side), 1)
        rig = s.rigify()
        first = told["fist_first_cm"] = {"after": worst(s.off(f"{name}@HandFist@1"))}
        for side in "lr":
            s.dial(of("HandFist", side), 0)
        first["opened"] = far(s.seen()[s.record["label"]], rest)

        for part in ("posed_cm", "fist_first_cm"):
            told[part] = {k: round(v, 5) for k, v in told[part].items()}
        told["wrapped_cm"] = round(wrapped, 5)
        palm = PALM_TOL_CM if key != "g9" else {}
        checks[f"{key}_as_daz"] = all(v <= palm.get(k, TOL_CM) for k, v in told["after_rigify_cm"].items()) and max(
            worst(p) for p in (told["before_rigify_cm"], told["all_limits_cm"], told["posed_cm"],
                               told["fist_first_cm"])) <= TOL_CM
        checks[f"{key}_wrapped"] = wrapped <= WRAPPED_TOL_CM
        past = told["past_the_limits"] = sorted(k for k, v in told["without_limits_cm"].items() if v > TOL_CM)
        checks[f"{key}_only_past_limits"] = all(k.endswith("-1") or k.startswith("HandGrasp") for k in past)


# ---------------------------------------------------------------- the axes of the elbows and fingers

ELBOWS = (-135, -90, -45, -15, 0, 5, 10)
ELBOW_TOL_CM = {-135: 0.1}  # else 0.03
# Genesis 8 and 3 with the pole control: it puts the upper arm's X axis square to the plane of the three joints, which the
# elbow's axis is not quite there, so the further it bends the further the upper arm is twisted (measured 1.1 degrees at -90)
POLE_TOL_CM = {-135: 0.25, -90: 0.1}
FINGERS = {"index": "f_index", "mid": "f_middle", "ring": "f_ring", "pinky": "f_pinky", "thumb": "thumb"}


def channel(pb, name):
    """(Euler index, sign) of the bone's Daz rotation channel `name`."""
    return pose.rest_channel_map([float(v) for v in pb.bone["dbb_orientation"]], pb.bone.matrix_local.to_3x3())[name]


def against_parent(pb):
    """The turn of a Daz bone against its parent, in its own rest axes."""
    at_rest = pb.parent.bone.matrix_local.inverted() @ pb.bone.matrix_local
    return (at_rest.inverted() @ pb.parent.matrix.inverted() @ pb.matrix).to_quaternion()


def axes_case(run, keys, checks, info):
    for key in keys:
        told = info.setdefault(key, {})
        of = (lambda d, side: f"body_ctrl_{side}{d}") if key == "g9" else (lambda d, side: f"pCTRL{side}{d}")

        def bend(s, deg, wrist=0.0):
            for p in ("l_", "r_"):
                for daz, name, value in (("forearm", "y", deg), ("hand", "z", wrist)):
                    pb = s.arm.pose.bones[s.rr.bone_name(p + daz, s.rr.older(s.arm))]
                    i, sign = channel(pb, name)
                    pb.rotation_euler[i] = math.radians(value) * sign * (1.0 if p == "l_" else -1.0)
            bpy.context.view_layer.update()

        def elbows(s, rig, pole, want):
            """{bend: how far the skin is at IK from where Daz's bones have it}."""
            out = {}
            for pb in rig.pose.bones:
                if "pole_vector" in pb:
                    pb["pole_vector"] = pole
            for deg, (points, wrist) in want.items():
                bend(s, deg, wrist)
                s.rr.match_pose(bpy.context, s.arm)
                switch(rig, s.rr, 0.0)
                out[deg] = round(far(s.seen()[s.record["label"]], points), 4)
            return out

        s = Sent(run, key + "-hands")
        s.at_rest()
        want = {}
        for deg in ELBOWS:
            bend(s, deg)
            want[deg] = s.seen()[s.record["label"]], 0.0
        bend(s, -60, 40.0)
        want["wrist"] = s.seen()[s.record["label"]], 40.0
        bend(s, 0)
        want["wrist"], bends = want.pop("wrist"), dict(want)

        # which way Hand Fist turns each segment: Daz's own fist
        fist = {}
        for side in "lr":
            s.dial(of("HandFist", side), 1)
        for f in FINGERS:
            for p in ("l_", "r_"):
                for j in (1, 2, 3):
                    pb = s.arm.pose.bones[s.rr.bone_name(f"{p}{f}{j}", s.rr.older(s.arm))]
                    i, _sign = channel(pb, "y" if f == "thumb" else "z")
                    fist[pb.name] = against_parent(pb).to_euler(pb.rotation_mode)[i]
        for side in "lr":
            s.dial(of("HandFist", side), 0)

        rig = s.rigify()
        checks[f"{key}_only_finger_limits"] = s.importer.limits_state(s.arm) is False and s.importer.limits_state(s.arm, True) is True
        ik = told["elbow_ik_cm"] = {"no_pole": elbows(s, rig, False, bends), "pole": elbows(s, rig, True, bends)}
        most = {"no_pole": ELBOW_TOL_CM, "pole": ELBOW_TOL_CM if key == "g9" else POLE_TOL_CM}
        checks[f"{key}_elbow_as_daz"] = all(v <= most[how].get(deg, 0.03) for how, row in ik.items() for deg, v in row.items())
        s.arm.pose.bones[s.rr.bone_name("l_forearm", s.rr.older(s.arm))].rotation_euler = (0, 0, 0)
        points, wrist = want["wrist"]
        for pole in (False, True):
            for pb in rig.pose.bones:
                if "pole_vector" in pb:
                    pb["pole_vector"] = pole
            bend(s, -60, wrist)
            s.rr.match_pose(bpy.context, s.arm)
            switch(rig, s.rr, 0.0)
            told[f"wrist_ik_cm_{'pole' if pole else 'no_pole'}"] = round(far(s.seen()[s.record["label"]], points), 4)
        checks[f"{key}_wrist_as_daz"] = told["wrist_ik_cm_no_pole"] <= 0.03 and told["wrist_ik_cm_pole"] <= (
            0.03 if key == "g9" else 0.05)

        # the fingers
        def fingers(s, rig, size, turn=40.0, aside=0.0):
            """{segment: (degrees turned, degrees off Daz's bend axis, the way of the fist)}, and how much the limits move the
            skin."""
            rows = {}
            bend(s, 0)
            s.rr.match_pose(bpy.context, s.arm)
            switch(rig, s.rr, 1.0)
            masters = [rig.pose.bones[f"{meta}.01_master{side}"] for meta in FINGERS.values() for side in (".L", ".R")]
            for pb in masters:
                pb.rotation_mode = "XYZ"
                pb.scale, pb.rotation_euler = (1.0, size, 1.0), (math.radians(turn), 0.0, math.radians(aside))
            s.importer.set_limits(s.arm, False)
            bpy.context.view_layer.update()
            free = s.seen()[s.record["label"]]
            for n in fist:
                pb = s.arm.pose.bones[n]
                axis, angle = against_parent(pb).to_axis_angle()
                if angle > math.pi:
                    axis, angle = -axis, 2 * math.pi - angle
                i, _sign = channel(pb, "y" if "humb" in n else "z")
                off = math.degrees(math.acos(min(1.0, abs(axis[i]))))
                rows[n] = round(math.degrees(angle), 1), round(off, 2), bool(axis[i] * fist[n] > 0.0)
            s.importer.set_limits(s.arm, True)
            s.importer.set_limits(s.arm, False, fingers=False)
            held = s.seen()[s.record["label"]]
            for pb in masters:
                pb.scale, pb.rotation_euler = (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)
            return rows, round(far(held, free), 4)

        rows, moved = fingers(s, rig, 0.7)
        told["curled"] = {"most_off_axis": max((r[1], n) for n, r in rows.items()), "least_turned": min((r[0], n) for n, r in rows.items()),
                          "segments": rows, "limits_move_cm": moved}
        checks[f"{key}_fingers_about_daz_axis"] = len(rows) == 30 and all(r[1] <= 1.0 and r[0] > 1.0 for r in rows.values())
        checks[f"{key}_fingers_into_the_hand"] = all(r[2] for r in rows.values())
        # the skin leaves the control only where a segment is past its limit. Rigify's segments run from joint to joint, up to
        # half a degree beside Daz's: that much the limits of the other two channels take off
        told["limits_move_cm"] = {f"{size} {turn} {aside}": fingers(s, rig, size, turn, aside)[1] for size, turn, aside in (
            (1.0, 20.0, 0.0), (1.0, 40.0, 0.0), (1.0, 20.0, 5.0), (1.0, 20.0, -5.0), (0.9, 0.0, 0.0), (0.8, 0.0, 0.0),
            (0.7, 0.0, 0.0), (0.6, 0.0, 0.0), (0.5, 0.0, 0.0))}
        checks[f"{key}_skin_on_the_control"] = all(told["limits_move_cm"][k] <= 0.05 for k in ("1.0 20.0 0.0", "0.8 0.0 0.0"))

        # as the rigs were before
        s.rr.RIG_VERSION, now = 2, s.rr.RIG_VERSION
        try:
            s.rr.rebuild(bpy.context, s.arm)
            rows, _moved = fingers(s, rig, 0.7)
            told["negative_off_axis"] = max((r[1], n) for n, r in rows.items())
            checks[f"{key}_negative_axes"] = told["negative_off_axis"][0] > 20
            before = told["elbow_ik_before_cm"] = {"no_pole": elbows(s, rig, False, bends), "pole": elbows(s, rig, True, bends)}
            if key == "g9":
                checks[f"{key}_negative_elbow"] = min(row[-45] for row in before.values()) > 0.5
            else:  # item 106 gave those Daz's axes: the same as they were
                checks[f"{key}_elbow_as_before"] = all(abs(before[how][deg] - v) < 0.005 for how in ik for deg, v in ik[how].items())
        finally:
            s.rr.RIG_VERSION = now


# ---------------------------------------------------------------- the whole figure moved

def moved_case(run, keys, back, checks, info):
    def rigid(before, after, move):
        """{label: cm} from where the move takes the points."""
        r, t = np.array(move.to_3x3()), np.array(move.translation) * 100.0
        out = {}
        for n, v in before.items():
            at = np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1) @ r.T + t
            out[n] = far(after[n], np.stack([at[:, 0], at[:, 2], -at[:, 1]], axis=1))
        return out

    def scales(*armatures):
        """The largest difference from 1 of a posed bone's scale."""
        return max(abs(v - 1.0) for a in armatures for pb in a.pose.bones
                   if not pb.name.startswith("VIS_") for v in pb.matrix.to_scale())

    def bone(arm, name, move):
        pb = arm.pose.bones[name]
        pb.matrix = arm.matrix_world.inverted() @ move @ arm.matrix_world @ pb.matrix

    def one_bone(s):
        """An armature of one bone where the figure's is, and the figure's vertices on it: what single precision does."""
        arm = bpy.data.objects.new("Free", bpy.data.armatures.new("Free"))
        mesh = bpy.data.objects.new("Plain", bpy.data.meshes.new("Plain"))
        mesh.data.from_pydata([v.co for v in s.mesh.data.vertices], [], [])
        for o in (arm, mesh):
            bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        arm.data.edit_bones.new("Bone").tail = (0, 0, 1)
        bpy.ops.object.mode_set(mode="OBJECT")
        mesh.vertex_groups.new(name="Bone").add(range(len(mesh.data.vertices)), 1.0, "REPLACE")
        mesh.parent = arm
        mod = mesh.modifiers.new("Armature", "ARMATURE")
        mod.object, mod.use_deform_preserve_volume = arm, True
        arm.matrix_world = s.arm.matrix_world.copy()
        bpy.context.view_layer.update()
        return arm, mesh

    ways = {
        "object": lambda s, rig, m: setattr(s.arm, "matrix_world", m @ s.arm.matrix_world),
        "hip": lambda s, rig, m: bone(s.arm, "hip", m),
        "rig object": lambda s, rig, m: setattr(rig, "matrix_world", m @ rig.matrix_world),
        "rig root": lambda s, rig, m: bone(rig, "root", m),
        "rig torso": lambda s, rig, m: bone(rig, "torso", m),
        "armature alone": lambda s, rig, m: setattr(s.arm, "matrix_world", m @ s.arm.matrix_world),
        "both objects": lambda s, rig, m: [setattr(o, "matrix_world", m @ o.matrix_world) for o in (s.arm, rig)],
    }
    with_armature = ("object", "armature alone", "both objects")
    for key in keys:
        for pct in (100, 110):
            tag = f"{key}-{pct}"
            told = info.setdefault(tag, {})
            for way, act in ways.items():
                s = Sent(run, tag + "-whole")
                rig = s.rigify() if way not in ("object", "hip") else None
                limbs = {}
                if way == "rig torso":
                    limbs = {"feet at IK": 0.0, "limbs at FK": 1.0}
                before = s.seen()
                free, plain = one_bone(s)
                still = {"plain": world(plain)}
                state = [(o, o.matrix_world.copy()) for o in (s.arm, rig, free) if o is not None]
                basis = [(pb, pb.matrix_basis.copy()) for a in (s.arm, rig, free) if a is not None for pb in a.pose.bones
                         if pb.name in ("hip", "root", "torso", "Bone")]
                rows = told[way] = {}
                for metres in (1, 10, 100):
                    move = Matrix.Translation((metres, 0, 0)) @ Matrix.Rotation(math.radians(90), 4, "Z")
                    act(s, rig, move)
                    if way in with_armature:
                        free.matrix_world = move @ free.matrix_world
                    else:
                        bone(free, "Bone", move)
                    bpy.context.view_layer.update()
                    after = s.seen()
                    off = rigid(before, after, move)
                    row = rows[f"{metres} m"] = {
                        "body": round(off.pop(s.record["label"]), 5), "held box": round(off.pop("Held Box"), 5),
                        "own box": round(off.pop("Own Box"), 5), "clothes and parts": round(max(off.values()), 5),
                        "single precision": round(rigid(still, {"plain": world(plain)}, move)["plain"], 5),
                        "bone scale": round(scales(*(a for a in (s.arm, rig) if a is not None)), 7)}
                    if way == "armature alone":
                        row["stays"] = {n: round(far(after[n], v), 5) for n, v in before.items()}
                    for what, value in limbs.items():
                        switch(rig, s.rr, value)
                        head = s.mesh.vertex_groups["head"].index
                        on = [v.index for v in s.mesh.data.vertices if any(g.group == head and g.weight > 0.99 for g in v.groups)]
                        now = world(s.mesh)
                        row["head, " + what] = round(rigid({"h": before[s.record["label"]][on]}, {"h": now[on]}, move)["h"], 5)
                    if metres == 10 and way != "armature alone" and way != "rig torso":
                        back.pose(s, key, pct, "moved-" + way.replace(" ", "-"), told)
                        s.arm.update_tag()
                    if metres == 1 and way == "object":
                        fixed = bpy.data.objects.new("Fixed", None)
                        bpy.context.scene.collection.objects.link(fixed)
                        chest = next(s.arm.pose.bones[n] for n in ("spine4", "chestUpper") if n in s.arm.pose.bones)
                        fixed.matrix_world = s.arm.matrix_world @ chest.matrix @ Matrix.Translation((0, chest.length, 0))
                        con = chest.constraints.new("STRETCH_TO")
                        con.target = fixed
                        act(s, rig, move)
                        told["negative_stretch_cm"] = round(rigid(before, s.seen(), move @ move)[s.record["label"]], 3)
                        checks[f"{tag}_negative_stretch"] = told["negative_stretch_cm"] > RED_CM
                        chest.constraints.remove(con)
                    for o, m in state:
                        o.matrix_world = m
                    for pb, m in basis:
                        pb.matrix_basis = m
                    bpy.context.view_layer.update()
                parts = {"rig torso": [k for k in rows["1 m"] if k.startswith("head, ")]}.get(
                    way, ["body", "clothes and parts", "held box"])
                checks[f"{tag}_{way}_own_box"] = all((rows[f"{m} m"]["own box"] <= tol) == (way in with_armature)
                                                     for m, tol in MOVED_TOL_CM.items())
                if way == "armature alone":  # the figure stays with its rig; what hangs from the armature goes with that
                    checks[f"{tag}_{way}_stays"] = all(
                        max(v for n, v in rows[f"{m} m"]["stays"].items() if n != "Own Box") <= tol
                        for m, tol in MOVED_TOL_CM.items())
                else:
                    checks[f"{tag}_{way}_rigid"] = all(max(rows[f"{m} m"][p] for p in parts) <= tol and
                                                       rows[f"{m} m"]["bone scale"] < LENGTH_TOL
                                                       for m, tol in MOVED_TOL_CM.items())
        folder = os.path.join(run, key + "-walk")
        if os.path.isdir(folder):
            s = Sent(run, key + "-walk")
            scene = bpy.context.scene
            frames = sorted(int(n.split("@")[1].split(".")[0]) for n in os.listdir(run) if n.startswith(key + "-walk@"))
            walk = info[key + "-walk"] = {}
            for what in ("daz bones", "rigify"):
                if what == "rigify":
                    rig = s.rigify()
                most, scale = 0.0, 0.0
                for f in frames:
                    scene.frame_set(f)
                    most = max(most, worst(s.off(f"{key}-walk@{f}")))
                    scale = max(scale, scales(s.arm, *([rig] if what == "rigify" else [])))
                walk[what] = {"off_cm": round(most, 5), "bone scale": round(scale, 7)}
                checks[f"{key}_walk_{what}"] = most <= TOL_CM and scale < LENGTH_TOL
            walk["frames"] = frames


# ---------------------------------------------------------------- HD and two UV sets

def corners(name, faces):
    """UV of every corner of `faces` as the library's DSON file `name` gives it."""
    with open(os.path.join(LIBRARY, UV_FILES[name]), "rb") as f:
        data = f.read()
    uv = json.loads(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data)["uv_set_library"][0]
    values = uv["uvs"]["values"]
    over = {(p, v): i for p, v, i in uv.get("polygon_vertex_indices", [])}
    return [[values[over.get((p, v), v)] for v in face] for p, face in enumerate(faces)]


def uv_case(run, keys, checks, info):
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)["info"]

    def maps_off(mesh, truth):
        """{set: the largest difference of its map from the library's}; infinite when the map is not there."""
        out = {}
        for name, want in truth.items():
            layer = mesh.data.uv_layers.get(name)
            if layer is None:
                out[name] = math.inf
                continue
            most = 0.0
            for p, face_uv in zip(mesh.data.polygons, want):
                of = dict(zip(faces[p.index], face_uv))
                for li in p.loop_indices:
                    got, uv = layer.uv[li].vector, of[mesh.data.loops[li].vertex_index]
                    most = max(most, abs(got[0] - uv[0]), abs(got[1] - uv[1]))
            out[name] = most
        return out

    def read_maps(obj):
        """{material: the UV maps its image nodes read}; "" is the map that is active for rendering."""
        out = {}
        for slot in obj.material_slots:
            tree = slot.material.node_tree
            names = {n.uv_map for n in tree.nodes if n.type in ("UVMAP", "NORMAL_MAP")} if tree else set()
            for n in tree.nodes if tree else []:
                if n.type == "GROUP" and n.node_tree:
                    names |= {m.uv_map for m in n.node_tree.nodes if m.type in ("UVMAP", "NORMAL_MAP")}
            out[slot.material.get("dbb_name") or slot.material.name.split(".")[0]] = sorted(names)
        return out

    def detail_off(s, folder):
        """The largest distance (cm) of the top Multires level from Daz's points, its level, and the base's distance."""
        obj, rec = s.mesh, package.read_package(folder, strict=True).objects[s.record["id"]]
        level, faces_, nv = rec["hd"]["level"], rec["mesh"]["faces"], rec["mesh"]["vertex_count"]
        edges = np.empty(2 * len(obj.data.edges), dtype=np.int32)
        obj.data.edges.foreach_get("vertices", edges)
        order = np.frombuffer(subd.blender_order(faces_, nv, edges.reshape(-1, 2).tolist(), level), dtype=np.int32)
        want = np.frombuffer(hd.to_blender(hd.read(folder, rec), order.tolist()), dtype=np.float32).reshape(-1, 3)
        mod = obj.modifiers.get(s.importer.hdshape.MODIFIER)
        assert mod is not None and mod.total_levels == level, (mod, level)
        saved, shown = s.importer.hdshape._rest_pose(s.arm), mod.levels
        out, base = [], np.array(rec["mesh"]["vertices"], dtype=np.float64).reshape(-1, 3)
        for levels in (level, 0, level):  # up, down to the base and up again
            mod.levels = levels
            bpy.context.view_layer.update()
            ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = ev.to_mesh()
            co = np.empty(3 * len(me.vertices), dtype=np.float32)
            me.vertices.foreach_get("co", co)
            ev.to_mesh_clear()
            co = co.reshape(-1, 3)
            if levels:
                out.append(far(co.astype(np.float64) * 100, want.astype(np.float64) * 100))
            else:
                out.append(far(np.stack([co[:, 0], co[:, 2], -co[:, 1]], axis=1).astype(np.float64) * 100, base))
        mod.levels = shown
        s.importer.hdshape._put_back_pose(saved)
        return {"level": level, "points": len(want), "top_cm": round(out[0], 6), "base_cm": round(out[1], 6),
                "top_again_cm": round(out[2], 6)}

    for key in keys:
        told = info.setdefault(key, {})
        folder = os.path.join(run, key + "-uv")
        s = Sent(run, key + "-uv", subdivision=True)
        faces = [list(f) for f in s.record["mesh"]["faces"]]
        truth = {n: corners(n, faces) for n in UV_FILES}
        told["maps"] = [layer.name for layer in s.mesh.data.uv_layers]
        told["sets_apart"] = round(max(abs(a - b) for p, q in zip(*truth.values()) for u, v in zip(p, q) for a, b in zip(u, v)), 3)
        told["corners_off"] = {n: float(v) for n, v in maps_off(s.mesh, truth).items()}
        checks[f"{key}_both_maps"] = max(told["corners_off"].values()) <= UV_TOL
        want = daz[key + "-uv"]["now"]
        read = told["read"] = read_maps(s.mesh)
        told["textured"] = sum(1 for v in read.values() if v)
        wrong = told["wrong_map"] = {m: [v, want.get(m)] for m, v in read.items() if v and v != [want.get(m)]}
        checks[f"{key}_each_material_its_own"] = told["textured"] > 5 and not wrong and len({want[m] for m, v in read.items() if v}) == 2
        told["detail"] = detail_off(s, folder)
        checks[f"{key}_detail"] = max(told["detail"]["top_cm"], told["detail"]["top_again_cm"], told["detail"]["base_cm"]) <= 0.001
        s.take(key + "-uv-again", subdivision=True, update_figure=True)
        s.mesh = s.objects[s.record["label"]]
        told["again"] = {"warnings": s.warnings[key + "-uv-again"], "corners_off": {n: float(v) for n, v in maps_off(s.mesh, truth).items()},
                         "detail": detail_off(s, folder + "-again"), "figures": len([o for o in bpy.data.objects if o.type == "ARMATURE"])}
        checks[f"{key}_again"] = (max(told["again"]["corners_off"].values()) <= UV_TOL and told["again"]["figures"] == 1
                                  and told["again"]["detail"]["base_cm"] <= 0.001 and not {
                                      m: v for m, v in read_maps(s.mesh).items() if v and v != [want.get(m)]})
        checks[f"{key}_again_says_hd_stays"] = told["again"]["detail"]["top_cm"] > 0.1 and any(
            "HD detail is not updated" in w for w in told["again"]["warnings"])
        s.mesh.data.uv_layers.remove(s.mesh.data.uv_layers[1])
        told["negative_without_the_second"] = {n: str(v) for n, v in maps_off(s.mesh, truth).items()}
        checks[f"{key}_negative_map_deleted"] = max(maps_off(s.mesh, truth).values()) > UV_TOL
        s = Sent(run, key + "-uv-shell", subdivision=True)
        told["shell"] = {"warnings": s.warnings[key + "-uv-shell"], "objects": sorted(s.objects)}
        shell = next((o for label, o in s.objects.items() if "Shell" in label), None)
        checks[f"{key}_shell"] = shell is not None and not told["shell"]["warnings"]
        if shell is not None:
            ev = shell.evaluated_get(bpy.context.evaluated_depsgraph_get())
            told["shell"]["maps"] = [a.name for a in ev.data.attributes if a.domain == "CORNER" and a.data_type == "FLOAT2"]
            checks[f"{key}_shell"] = checks[f"{key}_shell"] and set(UV_FILES) <= set(told["shell"]["maps"])


def main():
    args = _ext.script_args()
    run, case = os.path.abspath(args["run"]), args["case"]
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    checks, info = {}, {}
    if case == "shoes":
        shoes_case(run, os.path.abspath(args["back"]), checks, info)
    else:
        first = {"scale": "-100-bare", "hands": "-hands", "axes": "-hands", "moved": "-100-whole", "uv": "-uv"}[case]
        keys = sorted(n[:-len(first)] for n in os.listdir(run) if n.endswith(first) and os.path.isdir(os.path.join(run, n)))
        keys = [k for k in keys if (not args.get("only") or k in args["only"].split(",")) and (case != "moved" or k in ("g9", "g8f"))]
        if case in ("uv", "axes"):
            {"uv": uv_case, "axes": axes_case}[case](run, keys, checks, info)
        else:
            back = Back(run, version, case)
            {"scale": scale_case, "hands": hands_case, "moved": moved_case}[case](run, keys, back, checks, info)
            back.write()
        checks["there_are_some"] = bool(keys)
    _ext.finish(args, checks, info, os.path.join(run, f"reported-{case}-{version}.json"))


main()
