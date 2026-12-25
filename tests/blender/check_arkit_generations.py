# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 107, Blender side: the ARKit names on Genesis 8, 8.1 and 3, on a run of tests/daz/generations.dsa in
mode "send" (the female and male base figures with every pose control group).

Per figure: every control of its table (crates/dbb-format/src/arkit.rs) is there, on both sexes, and reaches the values
it is given; each name at 1, mouthClose with the jaw open too, and four random mixes, evaluated; the eyes turn as the
names say. The sliders' own values go into <run>/faces.json for generations.dsa in mode "faces", where every vertex lies
into <run>/faces-<version>/. How close Genesis 8's and 3's put-together shapes come to Genesis 8.1's own, by the moves
of the vertices of the face and the lips: direction (1: every point moves the same way) and size, per name; a sign or a
side that is wrong has a direction below 0.

With --back <faces run>: each combination against what Daz showed (TOL_CM; the tongue apart, TONGUE_TOL_CM: its bones
are scaled, a known limit of Blender's skinning), and as the negative control against one of the mixes.
With --pictures <a Genesis 9 package with its face controls>: one recording with head rotation, imported on Genesis 9 and on the six figures, their
faces side by side at its expressions in <run>/faces-<version>.png.

Run: cargo xtask blender-run --version all tests/blender/check_arkit_generations.py -- --run work/daz-runs/<send run>
     [--only g8f,g3m] [--back work/daz-runs/<faces run>] [--pictures work/daz-runs/<looks run>/pkg-first]
"""

import array
import importlib
import json
import math
import os
import random
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, write_f32  # noqa: E402
from check_generations import TONGUE_TOL_CM, TOL_CM, Sent  # noqa: E402
from dbb_format import arkit  # noqa: E402

FACE = ("Face", "Lips")
OWN = {"g81": "Genesis8_1", "g8": "Genesis8", "g3": "Genesis3"}  # key without its sex -> arkit.TABLES
NONE = {"g81": [], "g8": ["tongueOut"], "g3": ["mouthClose", "tongueOut"]}  # the names a figure has nothing for
DIRECTION = 0.6  # the least alike of the put-together shapes measured 0.64 (docs/ai/agents/platform-facts.md)
EXPRESSIONS = [  # (what the pictures show, the names, the head's Face Cap angles: chin down, to its left, top to the right)
    ("neutral", {}, (0, 0, 0)),
    ("smile", {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9, "cheekSquintLeft": 0.5, "cheekSquintRight": 0.5,
               "eyeSquintLeft": 0.4, "eyeSquintRight": 0.4}, (0, 0, 0)),
    ("surprise", {"jawOpen": 0.7, "browInnerUp": 0.9, "browOuterUpLeft": 0.8, "browOuterUpRight": 0.8,
                  "eyeWideLeft": 0.8, "eyeWideRight": 0.8}, (-8, 0, 0)),
    ("wink, mouth left", {"eyeBlinkLeft": 1.0, "mouthLeft": 0.8, "mouthPucker": 0.3, "browDownLeft": 0.6}, (0, 0, 8)),
    ("frown", {"browDownLeft": 1.0, "browDownRight": 1.0, "mouthFrownLeft": 0.9, "mouthFrownRight": 0.9,
               "noseSneerLeft": 0.6, "noseSneerRight": 0.6, "mouthShrugLower": 0.4}, (10, 0, 0)),
    ("kiss, looks up", {"mouthPucker": 1.0, "eyeLookUpLeft": 0.7, "eyeLookUpRight": 0.7}, (0, 0, 0)),
    ("oo, eyes to its right", {"mouthFunnel": 0.9, "jawOpen": 0.3, "eyeLookInLeft": 0.6, "eyeLookOutRight": 0.6},
     (0, 25, 0)),
    ("tongue", {"tongueOut": 1.0, "jawOpen": 0.6, "eyeBlinkLeft": 0.6, "eyeBlinkRight": 0.6}, (0, -25, 0)),
]


def combinations(names):
    """[(label, {ARKit name: value})]: each name at 1, mouthClose with the jaw open, four random mixes."""
    rng = random.Random(107)
    out = [(n, {n: 1.0}) for n in names]
    if "mouthClose" in names:
        out.append(("mouthClose+jawOpen", {"mouthClose": 1.0, "jawOpen": 1.0}))
    for k in range(4):
        out.append((f"mix{k}", {n: round(rng.uniform(0.1, 0.9), 3) for n in sorted(rng.sample(sorted(names), 12))}))
    return out


class Face:
    """A figure of the run with all its sliders."""

    def __init__(self, run, key):
        self.s = Sent(run, key, "worn")
        self.warnings = self.s.take("topup")["warnings"] + self.s.report["warnings"]
        self.arm, self.mesh, self.importer = self.s.arm, self.s.mesh, self.s.importer
        self.layer = self.importer.arkit_layer(self.arm)
        me = self.mesh.data
        slots = {i for i, m in enumerate(me.materials) if m and (m.get("dbb_material") or m.name) in FACE}
        self.face = sorted({v for p in me.polygons if p.material_index in slots for v in p.vertices})

    def set(self, values):
        for n in self.layer["names"]:
            self.arm[n] = float(values.get(n, 0.0))
        self.arm.update_tag()
        bpy.context.view_layer.update()

    def points(self):
        return np.array(evaluated_vertices(self.mesh))

    def eyes(self):
        """The turn of the left and right eye in degrees: to the figure's left, up (relative to the head)."""
        out = []
        for name in ("lEye", "rEye"):
            def turn(n):
                pb = self.arm.pose.bones[n]
                return pb.matrix.to_3x3().normalized() @ pb.bone.matrix_local.to_3x3().normalized().inverted()
            look = turn("head").inverted() @ turn(name) @ Vector((0.0, -1.0, 0.0))  # Blender: forward is -Y
            out.append((math.degrees(math.atan2(look.x, -look.y)), math.degrees(math.asin(look.z))))
        return out


def eye_checks(face, key, checks, info):
    """Genesis 8.1 turns each eye by itself, 30 degrees sideways, 20 up and down; 8 and 3 sideways alike, both eyes up
    and down (16 degrees with the two names)."""
    one = key.startswith("g81")
    up = 20.0 if one else 10.0  # one name alone: 0.625 of the control's 16 degrees
    want = {"eyeLookInLeft": ((-30, 0), (0, 0)), "eyeLookOutLeft": ((30, 0), (0, 0)),
            "eyeLookInRight": ((0, 0), (30, 0)), "eyeLookOutRight": ((0, 0), (-30, 0)),
            "eyeLookUpLeft": ((0, up), (0, 0 if one else up)), "eyeLookDownRight": ((0, 0 if one else -up), (0, -up))}
    worst = 0.0
    face.set({})
    rest = face.eyes()
    for name, eyes in want.items():
        face.set({name: 1.0})
        got = face.eyes()
        worst = max([worst] + [abs(g - r - w) for a, b, c in zip(got, rest, eyes) for g, r, w in zip(a, b, c)])
    info["eyes_off_deg"] = worst
    checks["eyes_turn"] = worst < 0.05


def like(a, b):
    """(direction, size) of the moves `a` against `b`, point for point."""
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    return (round(float((a * b).sum() / (na * nb)), 3), round(na / nb, 3)) if na and nb else (0.0, 0.0)


def closeness(shapes, key, checks, info):
    """The put-together shapes of `key` against Genesis 8.1's of the same sex."""
    face, rest, points = shapes[key]
    face1, rest1, points1 = shapes["g81" + key[-1]]
    if key.startswith("g8"):
        pairs = [(i, i) for i in face1]
    else:  # another mesh of the same face: the nearest points once both are centred
        shift = rest1[face1].mean(axis=0) - rest[face].mean(axis=0)
        tree = KDTree(len(face))
        for k, i in enumerate(face):
            tree.insert(rest[i] + shift, k)
        tree.balance()
        near = [(i, *tree.find(rest1[i])[1:]) for i in face1]
        pairs = [(face[k], i) for i, k, d in near if d < 0.15]
        info["paired"] = [len(pairs), len(face1)]
        checks["faces_paired"] = len(pairs) > 0.9 * len(face1)
    mine, its = [a for a, _ in pairs], [b for _, b in pairs]
    out = {}
    for name in arkit.NAMES:
        if name not in points or name.startswith("eyeLook"):
            continue
        a, b, c, d = name, rest, points1, rest1
        if name == "mouthClose":  # it acts on an open jaw only
            a, b, d = "mouthClose+jawOpen", points["jawOpen"], points1["jawOpen"]
        out[name] = like(points[a][mine] - b[mine], c[a][its] - d[its])
    info["closeness"] = out
    info["least_alike"] = sorted((v[0], n) for n, v in out.items())[:12]
    checks["alike"] = min(v[0] for v in out.values()) > DIRECTION


def record(run, keys, version, checks, info):
    out = os.path.join(run, "faces-" + version)
    os.makedirs(out, exist_ok=True)
    figures, shapes = {}, {}
    for key in keys:
        mine, told = {}, info.setdefault(key, {})
        face = Face(run, key)
        table = arkit.TABLES[OWN[key[:-1]]]
        names = face.layer["names"]
        none = NONE[key[:-1]]
        mine["every_name"] = sorted(names) == sorted(table) == sorted(n for n in arkit.NAMES if n not in none)
        said = [w for w in face.warnings if "ARKit" in w]
        told["said"] = sorted(set(said))
        mine["said"] = any("only come close" in w for w in said) == (not key.startswith("g81")) and \
            [w.rsplit(": ", 1)[1] for w in said if "no counterpart" in w] == ([", ".join(none)] if none else [])
        targets = face.layer["targets"]
        mine["in_range"] = all(not t["clamped"] or t["min"] <= w <= t["max"] for t in targets for _n, w in t["terms"])
        eye_checks(face, key, mine, told)
        face.set({})
        rest, points, combos, others = face.points(), {}, [], {}
        for label, values in combinations(names):
            face.set(values)
            own = arkit.own_values({t["id"]: 0.0 for t in targets}, targets, values)
            combos.append({"label": label, "sliders": {k: v for k, v in own.items() if v}})
            points[label] = face.points()
            others = {n: evaluated_vertices(o) for n, o in face.s.objects.items()
                      if o != face.mesh and not o.get("dbb_props")}
            write_f32(os.path.join(out, f"{key}@{label}.f32"), [points[label], *others.values()])
        told["objects"] = [[face.mesh["dbb_name"], len(rest)], *([n, len(v)] for n, v in others.items())]
        with open(os.path.join(out, f"{key}.json"), "w", encoding="ascii") as f:
            json.dump({"objects": told["objects"], "tongue": sorted(face.s.tongue),
                       "labels": [c["label"] for c in combos]}, f)
        figures[key], shapes[key] = combos, (face.face, rest, points)
        checks.update({f"{key}_{n}": v for n, v in mine.items()})
    for key in keys:
        if not key.startswith("g81") and "g81" + key[-1] in shapes:
            mine = {}
            closeness(shapes, key, mine, info[key])
            checks.update({f"{key}_{n}": v for n, v in mine.items()})
    with open(os.path.join(run, f"faces-{version}.json"), "w", encoding="ascii") as f:
        json.dump({"figures": figures}, f)


def compare(run, back, keys, version, checks, info):
    out = os.path.join(run, "faces-" + version)
    for key in keys:
        with open(os.path.join(out, key + ".json"), encoding="ascii") as f:
            made = json.load(f)
        shown = {}
        for label in made["labels"]:
            with open(os.path.join(back, f"{key}@{label}.truth.json"), encoding="ascii") as f:
                shown[label] = {n: np.array(v).reshape(-1, 3) for n, v in json.load(f)["vertices"].items()}
        worst, tongue, compared, least = [0.0, ""], [0.0, ""], set(), [math.inf, ""]
        for label in made["labels"]:
            flat = array.array("f")
            with open(os.path.join(out, f"{key}@{label}.f32"), "rb") as f:
                flat.frombytes(f.read())
            points, at = np.array(flat).reshape(-1, 3), 0
            another = shown["mix3" if label != "mix3" else "mix2"]
            for i, (name, count) in enumerate(made["objects"]):
                got, at = points[at:at + count], at + count
                if name not in shown[label]:
                    continue  # the clothes: Daz loaded the bare figure
                compared.add(name)
                off = np.abs(got - shown[label][name]).max(axis=1)
                if i == 0:
                    of_tongue = np.isin(np.arange(count), made["tongue"])
                    if of_tongue.any():
                        tongue = max(tongue, [float(off[of_tongue].max()), label])
                    off = off[~of_tongue]
                    least = min(least, [float(np.abs(got - another[name]).max(axis=1)[~of_tongue].max()), label])
                worst = max(worst, [float(off.max()), label])
        info[key] = {"worst_cm": worst, "tongue_cm": tongue, "another_combination_cm": least, "objects": sorted(compared),
                     "combinations": len(made["labels"])}
        checks[f"{key}_matches_daz"] = worst[0] <= TOL_CM and tongue[0] <= TONGUE_TOL_CM
        checks[f"{key}_negative"] = least[0] > 5 * TOL_CM


def recording(path):
    """A Face Cap recording of the EXPRESSIONS, one a second."""
    values = {n: [float(e.get(n, 0.0)) for _w, e, _h in EXPRESSIONS] for n in arkit.NAMES}
    text, seconds = synth.facecap_txt(values, [list(map(float, h)) for _w, _e, h in EXPRESSIONS], rate=1)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return seconds


def picture(arm, eyes, path):
    """The face from the front, the camera still while the head turns."""
    scene = bpy.context.scene
    scene.frame_set(1)
    at = arm.matrix_world @ (sum((arm.pose.bones[e].head for e in eyes), Vector()) / 2)
    cam = bpy.data.objects.new("Look", bpy.data.cameras.new("Look"))
    scene.collection.objects.link(cam)
    cam.data.lens = 85.0
    cam.location = at + Vector((0.0, -1.0, -0.03))
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    for name, place, power in (("Key", (-0.8, -1.2, 0.7), 30.0), ("Fill", (1.0, -1.0, 0.1), 14.0)):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        light.data.energy, light.data.size = power, 0.8
        scene.collection.objects.link(light)
        light.location = at + Vector(place)
        light.rotation_euler = (at - light.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 260, 330, 100
    scene.render.engine = "BLENDER_EEVEE"
    world = bpy.data.worlds.new("Grey")
    world.color = (0.25, 0.25, 0.27)
    scene.world = world
    scene.view_settings.view_transform = "Standard"
    out = []
    for k in range(len(EXPRESSIONS)):
        scene.frame_set(1 + k * scene.render.fps)
        scene.render.filepath = f"{path}-{k}.png"
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(scene.render.filepath)
        w, h = img.size
        flat = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(flat)
        out.append(flat.reshape(h, w, 4))
        bpy.data.images.remove(img)
    return np.concatenate(out, axis=1)


def pictures(run, nine, keys, version, checks, info):
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        take = os.path.join(tmp, "take.txt")
        recording(take)
        for key in ["g9"] + sorted(keys, key=lambda k: (["g81", "g8", "g3"].index(k[:-1]), k)):
            if key == "g9":
                bpy.ops.wm.read_factory_settings(use_empty=True)
                importer = _ext.install()
                report = importer.import_package(nine, bpy.context)
                arm = bpy.data.objects[next(iter(report["armatures"].values()))]
            else:
                arm = Face(run, key).arm
            scene = bpy.context.scene
            scene.render.fps, scene.render.fps_base = 24, 1.0
            capture = importlib.import_module(_ext.MODULE + ".capture")
            r = capture.import_capture(bpy.context, arm, take, 1, head=True)
            info["capture_" + key] = [r["names"], r["head_bones"], r["warnings"]]
            checks["capture_" + key] = r["names"] == 52 - len(NONE.get(key[:-1], [])) and len(r["head_bones"]) == 3
            # the head turns as recorded, on every generation
            worst, blend = 0.0, capture.DAZ_TO_BLENDER
            chest = arm.data.bones[r["head_bones"][0]].parent.name

            def turn(name):
                pb = arm.pose.bones[name]
                return pb.matrix.to_3x3().normalized() @ pb.bone.matrix_local.to_3x3().normalized().inverted()
            for k, (_what, _names, angles) in enumerate(EXPRESSIONS):
                scene.frame_set(1 + k * 24)
                want = blend @ Matrix(capture.facecap.facecap_rotation(*map(float, angles))) @ blend.transposed()
                got = turn(chest).inverted() @ turn("head")
                worst = max(worst, math.degrees((got @ want.transposed()).to_quaternion().angle))
            info["head_off_deg_" + key] = worst
            checks["head_" + key] = worst < 0.5
            rows.append(picture(arm, ("l_eye", "r_eye") if key == "g9" else ("lEye", "rEye"), os.path.join(tmp, key)))
        sheet = np.concatenate(rows[::-1], axis=0)  # Blender's rows go upwards
        img = bpy.data.images.new("Sheet", sheet.shape[1], sheet.shape[0])
        img.pixels.foreach_set(sheet.ravel())
        img.filepath_raw, img.file_format = os.path.join(run, f"faces-{version}.png"), "PNG"
        img.save()
    info["sheet"] = img.filepath_raw


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    keys = sorted({n.split("-")[0] for n in os.listdir(run) if n.endswith("-worn")})
    if args.get("only"):
        keys = [k for k in keys if k in args["only"].split(",")]
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    checks, info = {}, {}
    if args.get("pictures"):
        pictures(run, os.path.abspath(args["pictures"]), keys, version, checks, info)
    elif args.get("back"):
        compare(run, os.path.abspath(args["back"]), keys, version, checks, info)
    else:
        record(run, keys, version, checks, info)
    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
