# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 35.0: how far planted feet slide, and sink into the ground, when a walk is retargeted (motion.py) onto a
figure of other proportions. Generated data only.

Run: cargo xtask blender-run --version all tests/blender/check_foot_slide.py
The walk (class Walk) has known footprints: in every stance the heel strikes, the sole lies flat, then the foot rolls
off about the toe joint, which stays exactly where it is; the knees follow by two-bone inverse kinematics. It is
written as a BVH file with Mixamo's names (synth.bvh_text) and put on Genesis 9 and Genesis 8 stick people
(synth.genesis_person) whose legs are changed one measure at a time, or have the joint centres of the real figures
(rounded to 0.1 cm). Contact comes from the walk itself, not from height or speed limits: those count low swing frames
as contact, and call an exact walk sliding (docs/调研.md, part 3, section 20).
Measured per complete stance: how far the ankle moves horizontally while the sole is flat and the toe joint from sole
flat to toe-off (cm), the toe joint's speed, and how far the sole goes below the ground it stands on at rest. Also what
the slide would be with the hip scaled by leg length instead of hip height (the whole figure moves by the difference,
so this needs no second run).
Checks: the walk's own contact points stay put; a figure of the walk's proportions does not slide; without the hip's
scaling it slides by exactly (1 - ratio) * the hip's travel; contact taken 3 frames late is noticed. The slides
themselves are the result, not checks.
"""

import importlib
import math
import os
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package, retarget, rotation  # noqa: E402

FPS = int(synth.MOTION_FPS)
CYCLE, FLAT, HEEL_OFF, TOE_OFF, CYCLES = 32, 3, 13, 19, 3  # frames from heel strike; 112.5 steps a minute
STRIKE, PUSH = math.radians(-25.0), math.radians(40.0)  # the sole's pitch at heel strike and at toe-off
SIZE = synth.MOTION_SIZE
SIDES = (("l_", "Left", 1.0), ("r_", "Right", -1.0))

# Joints of a body at rest, its left side (cm; X left, Y up, Z forward), and the points of its sole under the heel and
# under the toe joint. The stick person's are synth's; the others were read from the user's figures and from three.js's
# X Bot (Mixamo) on 2026-12-23, their soles from the lowest vertices.
STICK = {"hip": (0, 100, 0), "thigh": (10, 95, 0), "shin": (10, 52, 0), "foot": (10, 9, 0), "toes": (10, 2, 12),
         "heel": (10, 0, -5), "ball": (10, 0, 12)}
GENESIS9 = {"hip": (0, 97.1, 0.5), "thigh": (7.6, 88.7, -0.4), "shin": (9.3, 48.2, -1.8), "foot": (11.0, 6.4, -4.6),
            "toes": (14.4, 1.7, 8.3), "heel": (10.2, -0.1, -7.9), "ball": (14.4, -0.1, 8.3)}
GENESIS8 = {"hip": (0, 105.2, 1.8), "thigh": (7.9, 96.4, 0.4), "shin": (14.3, 50.6, -1.8), "foot": (20.5, 8.3, -4.6),
            "toes": (24.6, 3.1, 7.0), "heel": (19.0, 0.8, -9.0), "ball": (24.6, 0.8, 7.0)}
X_BOT = {"hip": (0, 104.0, 2.1), "thigh": (8.2, 97.2, 0.5), "shin": (8.2, 52.9, 0.8), "foot": (8.2, 8.4, -2.2),
         "toes": (8.2, -0.3, 8.5), "heel": (8.2, -0.3, -7.0), "ball": (8.2, -0.3, 8.5)}


def scaled(body, k):
    return {n: tuple(k * v for v in p) for n, p in body.items()}


def moved(body, **by):
    """`body` with joints moved: name -> (x, y, z)."""
    return {n: tuple(a + b for a, b in zip(p, by.get(n, (0, 0, 0)))) for n, p in body.items()}


def side(body, sign):
    return {n: Vector((sign * p[0], p[1], p[2])) for n, p in body.items()}


def leg_length(body):
    b = side(body, 1.0)
    return (b["shin"] - b["thigh"]).length + (b["foot"] - b["shin"]).length


def variants():
    """name -> body: the stick person with one measure changed at a time."""
    out = {"same": STICK}
    turn = Matrix.Rotation(math.radians(synth.A_POSE_LEG), 3, "Z")
    thigh = Vector(STICK["thigh"])
    out["legs spread as synth's"] = {n: tuple(thigh + turn @ (Vector(p) - thigh)) if n not in ("hip", "thigh") else p
                                     for n, p in STICK.items()}
    for share in (0.47, 0.53):
        out[f"thigh {share:.2f} of the leg"] = dict(STICK, shin=(10, 95 - 86 * share, 0))
    for d in (-3, 3):
        out[f"hips {d:+d} cm a side"] = moved(STICK, **{n: (d, 0, 0) for n in STICK if n != "hip"})
        out[f"legs {d:+d} cm"] = moved(STICK, hip=(0, 0, 0), thigh=(0, d, 0), shin=(0, d / 2, 0))
    for d in (-2, 2):
        out[f"feet {d:+d} cm"] = moved(STICK, toes=(0, 0, d), ball=(0, 0, d))
        out[f"ankles {d:+d} cm"] = moved(STICK, foot=(0, d, 0), shin=(0, d / 2, 0))
    return out


def smooth(x):
    return x * x * (3.0 - 2.0 * x)


def pitch(a):
    return Matrix.Rotation(a, 3, "X")


class Walk:
    """A walk of `body` (its joints at rest): frame f -> the hip and each foot, the knees by inverse kinematics."""

    def __init__(self, body):
        self.body = body
        self.leg = leg_length(body)
        self.step = 0.76 * self.leg
        self.drop = 0.0  # the hips are lowered until no leg is stretched past 99.5% of its length
        while max((self.thigh(f, s) - self.foot(f, s)[0]).length for f in range(CYCLE) for s in (1.0, -1.0)) > \
                0.995 * self.leg:
            self.drop += 0.1

    def hip(self, f):
        """(position, rotation) of the hip."""
        turn = 2.0 * math.pi * f / CYCLE
        rot = Matrix.Rotation(-math.radians(5.0) * math.cos(turn), 3, "Y") @ \
            Matrix.Rotation(math.radians(4.0) * math.sin(turn), 3, "Z")
        move = Vector((2.0 * math.sin(turn), -self.drop - 2.2 * math.cos(2.0 * turn), 2.0 * self.step * f / CYCLE))
        return Vector(self.body["hip"]) + move, rot

    def thigh(self, f, sign):
        at, rot = self.hip(f)
        return at + rot @ (side(self.body, sign)["thigh"] - Vector(self.body["hip"]))

    def planted(self, t, sign):
        """(ankle, sole pitch) `t` frames after the heel strike, for the footprint at rest."""
        b = side(self.body, sign)
        if t < FLAT:
            a, about = STRIKE * (1.0 - smooth(t / FLAT)), b["heel"]
        else:
            a, about = PUSH * (max(t - HEEL_OFF, 0.0) / (TOE_OFF - HEEL_OFF)) ** 2, b["toes"]
        return about + pitch(a) @ (b["foot"] - about), a

    def foot(self, f, sign):
        """(ankle, the foot's pitch, the toes' pitch)."""
        half = 0.0 if sign > 0 else 0.5
        cycle = math.floor(f / CYCLE - half)
        t = (f / CYCLE - half - cycle) * CYCLE
        print_at = Vector((0.0, 0.0, (2.0 * (cycle + half) + 0.5) * self.step + self.body["hip"][2]
                           - self.body["foot"][2]))
        if t <= TOE_OFF:
            ankle, a = self.planted(t, sign)
            return print_at + ankle, a, a if t < FLAT else 0.0
        s = (t - TOE_OFF) / (CYCLE - TOE_OFF)  # the swing: a cubic from the toe-off's speed to the heel strike's
        (p0, a0), (p1, a1) = self.planted(TOE_OFF, sign), self.planted(0.0, sign)
        d, span = 0.01, CYCLE - TOE_OFF
        v0 = (p0 - self.planted(TOE_OFF - d, sign)[0]) * (span / d)
        v1 = (self.planted(d, sign)[0] - p1) * (span / d)
        p1 = p1 + Vector((0.0, 0.0, 2.0 * self.step))
        ankle = p0 * (2 * s ** 3 - 3 * s ** 2 + 1) + v0 * (s ** 3 - 2 * s ** 2 + s) + p1 * (3 * s ** 2 - 2 * s ** 3) + \
            v1 * (s ** 3 - s ** 2) + Vector((0.0, 6.0 * s * (1.0 - s), 0.0))
        a = a0 + (a1 - a0) * smooth(s)
        return print_at + ankle, a, a * smooth(min(1.0, 3.0 * s))

    def frame(self, f):
        """The frame as synth.random_motion gives one, for the joints it turns (joint -> world rotation inside)."""
        at, hip = self.hip(f)
        world = {"Hips": hip}
        forward = hip @ Vector((0.0, 0.0, 1.0))
        for _p, name, sign in SIDES:
            b = side(self.body, sign)
            top, (ankle, foot, toes) = self.thigh(f, sign), self.foot(f, sign)
            l1, l2 = (b["shin"] - b["thigh"]).length, (b["foot"] - b["shin"]).length
            line = ankle - top
            n = line.length
            down = line / n
            front = (forward - down * forward.dot(down)).normalized()
            along = (l1 * l1 + n * n - l2 * l2) / (2.0 * l1 * n)
            knee = top + down * (l1 * along) + front * (l1 * math.sqrt(1.0 - along * along))
            left = -front.cross(down)  # the knee's axis, about which nothing twists
            for joint, rest, now in (("UpLeg", b["shin"] - b["thigh"], knee - top),
                                     ("Leg", b["foot"] - b["shin"], ankle - knee)):
                world[name + joint] = basis(left, now) @ basis(Vector((1.0, 0.0, 0.0)), rest).transposed()
            world[name + "Foot"], world[name + "ToeBase"] = pitch(foot), pitch(toes)
        return at, world


def basis(x, y):
    """The rotation whose Y axis is along `y` and whose X axis is as near `x` as that allows."""
    y = y.normalized()
    x = (x - y * x.dot(y)).normalized()
    return Matrix((x, y, x.cross(y))).transposed()


def source(body):
    """(skeleton, motion) for synth.bvh_text: synth.mixamo_skeleton with the hip and legs of `body`, walking."""
    skeleton = synth.mixamo_skeleton("mixamorig:", SIZE)
    parent = {j["name"].split(":")[1]: (j["parent"] or ":").split(":")[1] for j in skeleton}
    joints = {j["name"].split(":")[1]: j for j in skeleton}
    joints["Hips"]["offset"] = [float(v) for v in body["hip"]]
    for _p, name, sign in SIDES:
        b = side(body, sign)
        for joint, at, before in (("UpLeg", "thigh", "hip"), ("Leg", "shin", "thigh"), ("Foot", "foot", "shin"),
                                  ("ToeBase", "toes", "foot")):
            joints[name + joint]["offset"] = list(b[at] - b[before])
    walk, motion = Walk(body), []
    for f in range(CYCLE * CYCLES + 1):
        at, world = walk.frame(f)
        rotations = {j["name"]: [0.0, 0.0, 0.0] for j in skeleton}
        for name, rot in world.items():
            above = world.get(parent[name], Matrix.Identity(3))
            # written Zrotation Xrotation Yrotation, so applied Y first (synth.BVH_ORDER)
            rotations["mixamorig:" + name] = [math.degrees(a) for a in (above.transposed() @ rot).to_euler("YXZ")]
        motion.append({"root": list(at), "rotations": rotations})
    return skeleton, motion


def figure(kind, body):
    """synth.genesis_person in a T pose with the hip and legs of `body`, the rest moved with the hip; the leg bones'
    twist axes along them, as Genesis's."""
    bones = synth.genesis_person(kind, a_pose=False)["skeleton"]
    shift = [body["hip"][i] - STICK["hip"][i] for i in range(3)]
    names = retarget.TARGETS[kind]
    legs = {}
    for p, _name, sign in SIDES:
        b = side(body, sign)
        ends = {"thigh": (b["thigh"], b["shin"]), "shin": (b["shin"], b["foot"]), "foot": (b["foot"], b["toes"]),
                "toes": (b["toes"], b["toes"] + Vector((0.0, 0.0, 6.0)))}
        for part, (c, e) in ends.items():
            turn = Vector((0.0, -1.0, 0.0)).rotation_difference(e - c) if part in ("thigh", "shin") else (1, 0, 0, 0)
            if part == "thigh" and kind == "genesis38":  # split into a Bend and a Twist half
                bend = names[p + part]
                legs[bend], legs[bend.replace("Bend", "Twist")] = (c, (c + e) / 2, turn), ((c + e) / 2, e, turn)
            else:
                legs[names[p + part]] = (c, e, turn)
    for bone in bones:
        c, e, turn = legs.get(bone["name"]) or ([v + s for v, s in zip(bone["center"], shift)],
                                                [v + s for v, s in zip(bone["end"], shift)], bone["orientation"])
        bone.update(center=[float(v) for v in c], end=[float(v) for v in e], orientation=[float(v) for v in turn])
    return synth._stick_figure(bones, "Walker", "Walker")


def points(arm, kind, body, frames):
    """Per side: what each frame puts the ankle, the toe joint and the two sole points at (cm, Blender's axes)."""
    names, scene = retarget.TARGETS[kind], bpy.context.scene
    out = {sign: [] for _p, _n, sign in SIDES}
    rest = {}
    for p, _name, sign in SIDES:
        b = side(body, sign)
        foot = arm.data.bones[names[p + "foot"]].matrix_local.inverted()
        rest[sign] = {n: foot @ (Vector((b[n].x, -b[n].z, b[n].y)) * 0.01) for n in ("foot", "toes", "heel", "ball")}
    for f in frames:
        scene.frame_set(f)
        for p, _name, sign in SIDES:
            m = arm.matrix_world @ arm.pose.bones[names[p + "foot"]].matrix
            at = {n: (m @ v) * 100.0 for n, v in rest[sign].items()}
            at["toes"] = (arm.matrix_world @ arm.pose.bones[names[p + "toes"]].head) * 100.0
            out[sign].append(at)
    return out


def flat(v):
    return Vector((v.x, v.y))


def travel(track):
    """The largest horizontal distance between any two points of `track`."""
    return max((flat(a) - flat(b)).length for a in track for b in track)


def stances(late=0):
    """(side, heel strike frame) of the complete stances."""
    for _p, _name, sign in SIDES:
        for c in range(CYCLES):
            start = c * CYCLE + (0 if sign > 0 else CYCLE // 2) + late
            if start + TOE_OFF <= CYCLE * CYCLES:
                yield sign, start


def slide(track, late=0, push=None):
    """The worst stance of `track` (points): the ankle while the sole is flat, the toe joint until toe-off (cm).
    `push`: a further move of the whole figure per frame."""
    push = push or [Vector((0.0, 0.0, 0.0))] * (CYCLE * CYCLES + 1)
    ankle = toe = 0.0
    for sign, t in stances(late):
        ankle = max(ankle, travel([track[sign][f]["foot"] + push[f] for f in range(t + FLAT, t + HEEL_OFF + 1)]))
        toe = max(toe, travel([track[sign][f]["toes"] + push[f] for f in range(t + FLAT, t + TOE_OFF + 1)]))
    return ankle, toe


def measure(track, body):
    """What the module says it measures, over all complete stances."""
    ground = min(body["heel"][1], body["ball"][1])
    ankle, toe = slide(track)
    speeds, low = [], {"heel strike": 0.0, "flat": 0.0, "push-off": 0.0}
    for sign, t in stances():
        toes = [track[sign][f]["toes"] for f in range(t + FLAT, t + TOE_OFF + 1)]
        speeds += [(flat(a) - flat(b)).length * FPS for a, b in zip(toes, toes[1:])]
        for f in range(t, t + TOE_OFF + 1):
            part = "heel strike" if f < t + FLAT else "flat" if f <= t + HEEL_OFF else "push-off"
            depth = ground - min(track[sign][f][n].z for n in ("heel", "ball"))
            low[part] = max(low[part], depth)
    return {"ankle_flat_cm": round(ankle, 3), "toe_contact_cm": round(toe, 3),
            "toe_speed_cm_s": [round(sum(speeds) / len(speeds), 1), round(max(speeds), 1)],
            "sole_below_ground_cm": {k: round(v, 2) for k, v in low.items()}}


def main():
    args = _ext.script_args()
    importer = _ext.install()
    mo = importlib.import_module(_ext.MODULE + ".motion")
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    checks: dict = {}
    info: dict = {"slides": {}}
    bodies = {"stick": scaled(STICK, SIZE), "x bot": X_BOT}
    with tempfile.TemporaryDirectory() as tmp:
        walks = {}
        for name, body in bodies.items():
            skeleton, motion = source(body)
            path = os.path.join(tmp, name + ".bvh")
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(synth.bvh_text(skeleton, motion))
            # the walk's own contact, from the numbers in the file
            track = {sign: [] for _p, _n, sign in SIDES}
            for fr in motion:
                at = synth.bvh_pose(skeleton, fr)
                for _p, joint, sign in SIDES:
                    b = side(body, sign)
                    q, ankle = at[f"mixamorig:{joint}Foot"]
                    row = {"foot": ankle, "toes": at[f"mixamorig:{joint}ToeBase"][1]}
                    for n in ("heel", "ball"):
                        d = rotation.rotate_vector(q, list(b[n] - b["foot"]))
                        row[n] = [ankle[i] + d[i] for i in range(3)]
                    track[sign].append({n: Vector((v[0], -v[2], v[1])) for n, v in row.items()})
            own = measure(track, body)
            info[f"walk_{name}"] = own
            checks[f"walk_{name}_is_planted"] = max(own["ankle_flat_cm"], own["toe_contact_cm"],
                                                    own["sole_below_ground_cm"]["flat"]) < 1e-3
            loaded, _w = mo.load_motion(bpy.context, path)
            root = [Vector((fr["root"][0], -fr["root"][2], 0.0)) - Vector((body["hip"][0], -body["hip"][2], 0.0))
                    for fr in motion]
            walks[name] = (loaded, body, root)

        def run(kind, body, walk, **options):
            """(points, report) of `walk` on a figure of `kind` with `body`."""
            fig = figure(kind, body)
            manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", synth.PLUGIN_VERSION,
                                            objects=[fig], created=synth.CREATED)
            folder = tempfile.mkdtemp(dir=tmp)
            package.write_package(folder, manifest, {fig["id"]: fig})
            rep = importer.import_package(folder, bpy.context)
            arm = bpy.data.objects[rep["armatures"][fig["id"]]]
            mo.match_bones(walk, arm)
            r = mo.apply_motion(bpy.context, walk, arm, **options)
            track = points(arm, kind, body, range(r["first"], r["first"] + CYCLE * CYCLES + 1))
            for o in list(arm.children) + [arm]:
                bpy.data.objects.remove(o)
            return track, r

        for kind, real in (("genesis9", GENESIS9), ("genesis38", GENESIS8)):
            cases = [("stick", n, b) for n, b in variants().items()]
            cases += [("stick", "real joint centres", real), ("x bot", "real joint centres", real)]
            for name, label, body in cases:
                loaded, own, root = walks[name]
                track, r = run(kind, body, loaded)
                m = measure(track, body)
                by_leg = leg_length(body) / leg_length(own)
                leg = slide(track, push=[d * (by_leg - r["scale"]) for d in root])
                m["scale"], m["by_leg_length"] = round(r["scale"], 5), [round(by_leg, 5)] + [round(v, 3) for v in leg]
                info["slides"][f"{kind}: {name} walk on {label}"] = m
                if label == "same":
                    checks[f"{kind}_same_proportions_no_slide"] = max(m["ankle_flat_cm"], m["toe_contact_cm"]) <= 0.02
                    late = slide(track, late=3)
                    info[f"{kind}_negative_contact_3_frames_late"] = [round(v, 3) for v in late]
                    checks[f"{kind}_negative_contact_3_frames_late"] = min(late) > 1.0
                    track, r = run(kind, body, loaded, scale=False)
                    got = slide(track)
                    want = [(1.0 - 1.0 / SIZE) * max(travel(root[t + FLAT:t + end + 1]) for _s, t in stances())
                            for end in (HEEL_OFF, TOE_OFF)]
                    info[f"{kind}_negative_no_scale"] = {"slide_cm": got, "expected_cm": want}
                    checks[f"{kind}_negative_no_scale"] = all(abs(a - b) < 0.02 for a, b in zip(got, want)) and \
                        min(got) > 3.0
    _ext.finish(args, checks, info)


main()
