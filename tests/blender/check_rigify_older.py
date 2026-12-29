# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 106 acceptance: the Rigify rig on Genesis 8, 8.1 and 3 (rigify_rig.py), whose limb bones are cut into Bend
and Twist bones, on a run of tests/daz/generations.dsa in mode "send" (test_rigify_older_synth.py: generated data).

Per figure in its clothes: POSES random poses over the whole of Daz's limits on every bone the rig moves and on the
metatarsals, keyed one a frame, so that they are an animation as well; then the control rig, the keys moved onto it:
  - at FK every vertex of the figure and its clothes as the Daz bones had it (FK_TOL_CM);
  - at IK each limb bone turned as its Rigify bone is (ANGLE_TOL), and on the HINGED poses as Daz has it (HINGE_TOL);
    elbows, wrists and knees no further from Rigify's than the twists make it (Daz's Twist bones turn about an axis
    beside the joint: `away_at_90`);
  - each Daz bone turned about the axes Daz lets it turn about only (ANGLE_TOL), at FK and at IK;
  - baked back onto the Daz bones, every channel as it was keyed (BAKE_TOL);
  - one more pose without keys (`match_pose`), and the same after `rebuild`.
IK by hand, from rest: each foot raised and each hand brought closer: knees and elbows bend the way Daz bends them, with
the pole control and without. Negative control: without the start bend a knee that rests behind the line from hip to
ankle bends backwards.
Written for the way back: <run>/rigify-<version>/combos.json with a pose made with the controls at IK and the baked keys,
which tests/daz/generations.dsa puts on a fresh figure in Daz Studio and compares vertex by vertex: a job {"mode": "back",
"combos": ["<run>/rigify-5.2/combos.json", "<run>/rigify-5.3/combos.json"]}.

Run: cargo xtask blender-run --version all tests/blender/check_rigify_older.py -- --run work/daz-runs/<send run>
     [--only g8f,g3m]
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import evaluated_vertices, max_error, random_rigify_pose  # noqa: E402
from dbb_format import package, pose  # noqa: E402

POSES = 25
FK_TOL_CM, ANGLE_TOL = 0.01, 0.01
HINGED = 10  # poses more whose elbows and knees bend as hinges, forwards: what IK can do
HINGE_TOL = 0.1  # degrees more than `beside_hinge` explains
BAKE_TOL = 0.02  # degrees: angles read from single precision matrices
AWAY_TOL_CM = 0.01


def flat(points):
    return [round(c, 5) for p in points for c in p]


def chord(radius, angle):
    """How far a point `radius` beside an axis goes in a turn of `angle` degrees about it."""
    return 2.0 * radius * math.sin(math.radians(abs(angle)) / 2.0)


def degrees_between(a, b):
    d = a.rotation_difference(b)
    return math.degrees(2.0 * math.atan2(math.hypot(d.x, d.y, d.z), abs(d.w)))


def apart(a, b):
    """The angle between how two pose bones are turned from rest (degrees)."""
    return degrees_between(*((pb.matrix @ pb.bone.matrix_local.inverted()).to_quaternion() for pb in (a, b)))


class Figure:
    def __init__(self, run, key):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        addon_utils.enable("rigify", default_set=True)
        self.rr = importlib.import_module(_ext.MODULE + ".rigify_rig")
        folder = os.path.join(run, f"{key}-worn")
        report = self.importer.import_package(folder, bpy.context)
        recs = package.read_package(folder).object_list()
        record = next(r for r in recs if r["type"] == "figure" and not r["conform_target"])
        self.arm = bpy.data.objects[report["armatures"][record["id"]]]
        self.mesh = bpy.data.objects[report["objects"][record["id"]]["object"]]
        self.meshes = [bpy.data.objects[v["object"]] for v in report["objects"].values()]
        self.bones = {b["name"]: b for b in record["skeleton"]}
        self.scene = bpy.context.scene
        self.moved = [n for n in self.rr.plan(self.arm)[1] if n != "hip"] + ["lMetatarsals", "rMetatarsals"]

    def pose(self, rng, frame=None, hinged=False):
        """Random channels over the whole of Daz's limits; the metatarsals' Z is their toes' (Daz's formula). `hinged`:
        elbows and knees bent forwards only, by 10 degrees or more, and the knees about one axis."""
        for name in self.moved:
            axes = self.importer.channel_map(self.bones[name])
            pb = self.arm.pose.bones[name]
            for axis, (lo, hi) in self.bones[name]["rotation_limits"].items():
                if name.endswith("Metatarsals") and axis == "z":
                    continue
                if hinged and name[1:] in ("Shin", "ForearmBend"):
                    if (name[1:], axis) not in (("Shin", "x"), ("ForearmBend", "y")):
                        lo = hi = 0.0
                    elif hi > -lo:
                        lo = 10.0
                    else:
                        hi = -10.0
                index, sign = axes[axis]
                pb.rotation_euler[index] = sign * math.radians(rng.uniform(lo, hi))
            if frame is not None:
                pb.keyframe_insert("rotation_euler", frame=frame)

    def vertices(self):
        return [evaluated_vertices(o) for o in self.meshes]

    def matrices(self):
        bpy.context.view_layer.update()
        return {n: self.arm.pose.bones[n].matrix.copy() for n in self.moved}

    def local(self, name):
        """The Daz bone's turn from its parent, as Daz's channels x, y, z (degrees), as Blender shows it."""
        pb = self.arm.pose.bones[name]
        m = self.arm.convert_space(pose_bone=pb, matrix=pb.matrix, from_space="POSE", to_space="LOCAL")
        e = m.to_euler(pb.rotation_mode)
        axes = self.importer.channel_map(self.bones[name])
        return [math.degrees(axes[a][1] * e[axes[a][0]]) for a in "xyz"]

    def off_axes(self, hinges=False):
        """The largest value (degrees, bone) on a channel Daz locks, of the limb bones cut in two; without `hinges` not
        the forearm's Bend bone's Z: at IK Rigify's elbow is a hinge square to its own forearm, up to a degree beside
        Daz's."""
        worst = (0.0, "")
        for name in self.moved:
            if name.endswith(("Bend", "Twist")):
                for axis, v in zip("xyz", self.local(name)):
                    if axis not in self.bones[name]["rotation_limits"] and (hinges or name[1:] + axis != "ForearmBendz"):
                        worst = max(worst, (abs(v), f"{name} {axis}"))
        return worst

    def turned_as_rigify(self, rig):
        """The largest angle between a limb bone's turn from rest and that of the Rigify bone it follows."""
        worst = (0.0, "")
        follow, halves = self.rr.plan(self.arm)[1], self.rr.twist_of(True)
        for name in self.rr.turned_only(self.arm) - set(halves.values()) - {"lForearmTwist", "rForearmTwist"}:
            worst = max(worst, (apart(self.arm.pose.bones[name], rig.pose.bones[follow[name]]), name))
        return worst

    def aside(self, twist, joint):
        """How far (cm) `joint` rests beside the axis Twist bone `twist` turns about."""
        axis = self.arm.data.bones[twist].matrix_local.to_3x3().col[1].normalized()
        d = self.arm.data.bones[joint].head_local - self.arm.data.bones[twist].head_local
        return (d - axis * d.dot(axis)).length * 100.0

    def beside_hinge(self, rig):
        """{limb bone: (d, degrees allowed)}: how far IK has a limb turned otherwise than Daz, now.
        Rigify's elbow or knee is a hinge square to its lower bone, Daz's axis lies d beside that: with both joints where
        Daz has them the limb is off by d * tan(bend / 2) about its length. A Bend bone alone is off by more near 90
        degrees, where its angles change quickly with the limb's; its Twist bone has the limb's whole turn."""
        out, pbs = {}, rig.pose.bones
        for p in "lr":
            s = "." + p.upper()
            for hinge, upper, lower, bones in (
                    ("ForearmBend", "ORG-upper_arm", "ORG-forearm", ("ShldrTwist", "ForearmBend", "ForearmTwist")),
                    ("Shin", "ORG-thigh", "ORG-shin", ("ThighTwist", "Shin"))):
                axis = self.arm.data.bones[p + hinge].matrix_local.to_3x3().col[0].normalized()
                beside = math.degrees(math.asin(abs(axis.dot(rig.data.bones[lower + s].matrix_local.to_3x3().col[1].normalized()))))
                bent = (pbs[upper + s].tail - pbs[upper + s].head).angle(pbs[lower + s].tail - pbs[lower + s].head)
                out.update({p + b: (beside, beside * max(1.0, math.tan(bent / 2.0))) for b in bones})
        return out

    def away_at_90(self):
        """How far Daz's own turn of a Twist bone by 90 degrees leaves the next joint from where one bone from joint to
        joint has it: {joint: cm}. The wrist moves about the Twist bone's axis, elbow and knee by the root's place."""
        return {j: math.sqrt(2.0) * max(self.aside(p + t, p + n) for p in "lr") for j, t, n in (
            ("elbow", "ShldrTwist", "ShldrBend"), ("wrist", "ForearmTwist", "Hand"), ("knee", "ThighTwist", "ThighBend"))}

    def away_from_rigify(self, rig):
        """[(bone, cm, cm allowed)]: how far the Daz joints are from Rigify's, and how far the twists account for."""
        out, pbs = [], self.arm.pose.bones
        for side in "lr":
            s = "." + side.upper()
            twist = {n: self.local(f"{side}{n}Twist") for n in ("Shldr", "Forearm", "Thigh")}
            elbow = chord(self.aside(f"{side}ShldrTwist", f"{side}ShldrBend"), twist["Shldr"][0])
            knee = chord(self.aside(f"{side}ThighTwist", f"{side}ThighBend"), twist["Thigh"][1])
            wrist = apart(pbs[f"{side}ForearmTwist"], rig.pose.bones["ORG-forearm" + s])
            wrist = elbow + chord(self.aside(f"{side}ForearmTwist", f"{side}Hand"), wrist) + chord(
                self.aside(f"{side}ForearmTwist", f"{side}ForearmBend"), wrist - abs(twist["Forearm"][0]))
            for bone, org, most in ((f"{side}ForearmBend", "ORG-forearm", elbow), (f"{side}Hand", "ORG-hand", wrist),
                                    (f"{side}Shin", "ORG-shin", knee), (f"{side}Foot", "ORG-foot", knee)):
                d = (pbs[bone].head - rig.pose.bones[org + s].head).length * 100.0
                out.append((bone, d, most))
        return out


def switch(fig, rig, value):
    for pb in rig.pose.bones:
        if "IK_FK" in pb:
            pb["IK_FK"] = value
    rig.update_tag()
    bpy.context.view_layer.update()


def bend(fig, side, limb):
    """How far the elbow or knee is bent the way Daz bends it (degrees): the signed angle of the two limb bones about the
    axis Daz bends them about, as the upper one carries it."""
    pbs = fig.arm.pose.bones
    if limb == "arm":
        a, b, c, hinge = f"{side}ShldrBend", f"{side}ForearmBend", f"{side}Hand", f"{side}ForearmBend"
        axis, sign, carrier = 1, -1.0 if side == "l" else 1.0, f"{side}ShldrTwist"
    else:
        a, b, c, hinge = f"{side}ThighBend", f"{side}Shin", f"{side}Foot", f"{side}Shin"
        axis, sign, carrier = 0, 1.0, f"{side}ThighTwist"
    rest = pbs[hinge].bone.matrix_local.to_3x3()
    q = [float(v) for v in pbs[hinge].bone["dbb_orientation"]]
    index, s = pose.rest_channel_map(q, rest)["xyz"[axis]]
    v = pbs[carrier].matrix.to_3x3() @ pbs[carrier].bone.matrix_local.to_3x3().inverted() @ rest.col[index] * s * sign
    u, w = pbs[b].head - pbs[a].head, pbs[c].head - pbs[b].head
    v.normalize()
    u, w = u - v * u.dot(v), w - v * w.dot(v)
    return math.degrees(math.atan2(v.dot(u.cross(w)), u.dot(w)))


def by_hand(fig, rig):
    """Feet raised and hands brought closer with the IK controls, from rest: {what: degrees of bend}, pole off and on."""
    out = {}
    for pole in (False, True):
        for pb in rig.pose.bones:
            if "pole_vector" in pb:
                pb["pole_vector"] = pole
        for name, limb, joints in (("foot_ik", "leg", ("thigh_fk", "foot_fk")), ("hand_ik", "arm", ("upper_arm_fk", "hand_fk"))):
            for s in (".L", ".R"):
                pb = rig.pose.bones[name + s]
                rest = pb.bone.matrix_local
                line = rig.data.bones[joints[0] + s].head_local - rig.data.bones[joints[1] + s].head_local
                for share in (0.0, 0.02, 0.1, 0.3, 0.5):
                    m = rest.copy()
                    m.translation = rest.translation + line * share
                    pb.matrix = m
                    rig.update_tag()
                    bpy.context.view_layer.update()
                    out[f"{name}{s} {share} {'pole' if pole else 'free'}"] = round(bend(fig, s[1].lower(), limb), 3)
                pb.matrix_basis.identity()
    for pb in rig.pose.bones:
        if "pole_vector" in pb:
            pb["pole_vector"] = False
    rig.update_tag()
    bpy.context.view_layer.update()
    return out


def bent_right(rows):
    """Whether every limb bends the way Daz's does, the more the closer its end is brought."""
    by = {}
    for k, v in rows.items():
        name, share, kind = k.split()
        by.setdefault((name, kind), []).append((float(share), v))
    return all(all(b[1] > a[1] for a, b in zip(sorted(r), sorted(r)[1:])) and max(r)[1] > 60.0 for r in by.values())


def check(run, key, out, checks, info):
    fig = Figure(run, key)
    arm, rr, scene = fig.arm, fig.rr, fig.scene
    ctx = bpy.context
    rest = fig.vertices()

    # --- IK by hand, from rest, then the same without what `knees_forward` does
    added = rr.add_rigify(ctx, arm)
    rig = bpy.data.objects[added["rig"]]
    info["added"] = {k: added[k] for k in ("followed", "knee_start", "ik_stretch_off", "finger_twist")}
    switch(fig, rig, 1.0)
    info["rest_fk_cm"] = max(max_error(a, b) for a, b in zip(fig.vertices(), rest))
    checks["at_rest_fk"] = info["rest_fk_cm"] <= FK_TOL_CM
    switch(fig, rig, 0.0)
    info["rest_ik_cm"] = max(max_error(a, b) for a, b in zip(fig.vertices(), rest))
    rows = info["ik_by_hand"] = by_hand(fig, rig)
    checks["ik_bends_right"] = bent_right(rows)
    if key[-1] == "m":
        checks["knee_starts"] = added["knee_start"] == ["thigh.L", "thigh.R"]
        for s in (".L", ".R"):
            rig.pose.bones["MCH-shin_ik" + s].constraints[rr.KNEE_START].mute = True
        info["ik_without_start"] = {k: v for k, v in by_hand(fig, rig).items() if "foot" in k}
        checks["negative_no_start_bend"] = not bent_right(info["ik_without_start"])

    # --- random poses, one a frame
    fig = Figure(run, key)
    arm, rr, scene, ctx = fig.arm, fig.rr, fig.scene, bpy.context
    rng = random.Random(106)
    frames = list(range(1, POSES + HINGED + 1))
    scene.frame_start, scene.frame_end = 1, frames[-1]
    for f in frames:
        fig.pose(rng, f, f > POSES)
    info["away_at_90_cm"] = fig.away_at_90()
    native, turns, keyed = {}, {}, {}
    for f in frames:
        scene.frame_set(f)
        native[f], turns[f] = fig.vertices(), fig.matrices()
        keyed[f] = {n: fig.local(n) for n in fig.moved}
    added = rr.add_rigify(ctx, arm)
    rig = bpy.data.objects[added["rig"]]
    report = info["transfer"] = rr.transfer_animation(ctx, arm)
    fk, locked = {}, (0.0, "")
    for f in frames:
        scene.frame_set(f)
        fk[f] = max(max_error(a, b) for a, b in zip(fig.vertices(), native[f]))
        locked = max(locked, fig.off_axes(hinges=True))
    info["fk_cm"], info["fk_worst_cm"], info["locked_fk"] = fk, max(fk.values()), locked
    checks["fk_every_vertex"] = info["fk_worst_cm"] <= FK_TOL_CM
    checks["locked_axes_fk"] = locked[0] <= ANGLE_TOL

    switch(fig, rig, 0.0)
    angle, locked, away, off, hinge = (0.0, ""), (0.0, ""), [], {}, []
    for f in frames:
        scene.frame_set(f)
        angle = max(angle, fig.turned_as_rigify(rig))
        locked = max(locked, fig.off_axes())
        away += [(d - most, d, most, f"{bone}@{f}") for bone, d, most in fig.away_from_rigify(rig)]
        now = fig.matrices()
        for n in fig.moved:
            off.setdefault(n, {})[f] = degrees_between(turns[f][n].to_quaternion(), now[n].to_quaternion())
        if f > POSES:
            allowed = fig.beside_hinge(rig)
            hinge += [(off[n][f] - allowed.get(n, (0.0, 0.0))[1], off[n][f], f"{n}@{f}") for n in fig.moved
                      if n[1:] not in ("ShldrBend", "ThighBend")]
    info["ik_as_rigify"], info["locked_ik"] = angle, locked
    info["ik_away"] = {"over": max(away), "most": max(away, key=lambda t: t[1])}
    # any pose: median, most; hinged: most
    info["ik_turns_off"] = {n: [round(sorted(v.values())[len(v) // 2], 3), round(max(v.values()), 3),
                                round(max(v[f] for f in frames[POSES:]), 3)] for n, v in off.items() if max(v.values()) > 0.01}
    info["beside_hinge_deg"] = {n: round(v[0], 3) for n, v in fig.beside_hinge(rig).items() if n in ("lShldrTwist", "lShin")}
    info["ik_beyond_hinge"] = max(hinge)
    checks["ik_turned_as_daz"] = max(hinge)[0] <= HINGE_TOL
    checks["ik_turned_as_rigify"] = angle[0] <= ANGLE_TOL
    checks["ik_joints_within"] = max(away)[0] <= AWAY_TOL_CM
    checks["locked_axes_ik"] = locked[0] <= ANGLE_TOL
    switch(fig, rig, 1.0)

    # --- back onto the Daz bones
    rr.bake_to_daz(ctx, arm)
    worst = (0.0, "")
    for f in frames:
        scene.frame_set(f)
        for n in fig.moved:
            pb = arm.pose.bones[n]
            axes = fig.importer.channel_map(fig.bones[n])
            for a, before in zip("xyz", keyed[f][n]):
                index, sign = axes[a]
                d = abs(math.degrees(sign * pb.rotation_euler[index]) - before)
                worst = max(worst, (d, f"{n} {a}@{f}"))
    info["baked_back"] = worst
    checks["baked_back"] = worst[0] <= BAKE_TOL

    # --- for Daz Studio: the baked keys, on the Daz bones alone
    for pb in rr.followed_bones(arm):
        pb.constraints[rr.CONSTRAINT].mute = True
    want = {"tongue": []}
    scene.render.fps, scene.render.fps_base = 30, 1.0
    to_daz(fig, out, key, "keys", want, {f: native[f] for f in frames[::5]}, info, animation=True)
    for pb in rr.followed_bones(arm):
        pb.constraints[rr.CONSTRAINT].mute = False

    # --- made again, and one pose without keys
    rr.rebuild(ctx, arm)
    rr.transfer_animation(ctx, arm)
    scene.frame_set(frames[3])
    info["rebuilt_cm"] = max(max_error(a, b) for a, b in zip(fig.vertices(), native[frames[3]]))
    checks["rebuilt"] = info["rebuilt_cm"] <= FK_TOL_CM
    fig = Figure(run, key)
    fig.pose(random.Random(107))
    before = fig.vertices()
    added = fig.rr.add_rigify(bpy.context, fig.arm)
    fig.rr.match_pose(bpy.context, fig.arm)
    info["one_pose_cm"] = max(max_error(a, b) for a, b in zip(fig.vertices(), before))
    checks["one_pose"] = info["one_pose_cm"] <= FK_TOL_CM

    # --- for Daz Studio: a pose made with the controls, the limbs at IK
    rig = bpy.data.objects[added["rig"]]
    random_rigify_pose(rig, 108, 20.0)
    switch(fig, rig, 0.0)
    to_daz(fig, out, key, "sculpt", want, None, info)
    return want


def to_daz(fig, out, key, label, want, frames, info, **options):
    """Export the figure's pose (or its keys) as `label` and what its mesh (at `frames`) should be in Daz Studio."""
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    content = os.path.join(out, key, "content")
    os.makedirs(content, exist_ok=True)
    r = exporter.export_to_daz(bpy.context, fig.mesh, content, os.path.join(out, key, label), export_pose=True,
                               pose_name=label, **options)
    path = os.path.join(out, key, label + ".expected.json")
    body = fig.meshes.index(fig.mesh)
    with open(path, "w", encoding="ascii") as f:
        json.dump({"frames": {n: flat(v[body]) for n, v in frames.items()}} if frames else
                  {"vertices": flat(evaluated_vertices(fig.mesh))}, f)
    info[label + "_warnings"] = r["warnings"][:8]
    want[label] = {"manifest": os.path.join(r["package"], "manifest.json").replace("\\", "/"),
                   "expected": path.replace("\\", "/")}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    keys = sorted({n.split("-")[0] for n in os.listdir(run) if n.endswith("-worn")})
    if args.get("only"):
        keys = [k for k in keys if k in args["only"].split(",")]
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out = os.path.join(run, f"rigify-{version}")
    shutil.rmtree(out, ignore_errors=True)
    checks, info, figures = {}, {}, {}
    for key in keys:
        c, i = {}, info.setdefault(key, {})
        figures[key] = check(run, key, out, c, i)
        checks.update({f"{key} {k}": v for k, v in c.items()})
        print(key, [k for k, v in c.items() if not v])
    with open(os.path.join(out, "combos.json"), "w", encoding="ascii") as f:
        json.dump({"tag": "rigify" + version, "figures": figures}, f)
    _ext.finish(args, checks, info, os.path.join(run, f"rigify-older-{version}.json"))


main()
