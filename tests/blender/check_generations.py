# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 105, Blender side: Genesis 8, 8.1 and 3 through everything but the plain import, on a run of
tests/daz/generations.dsa in mode "send".

Per figure: the figure in its clothes, a slider update, a pose update with sliders and a pose, the figure sent again in
another shape and an animation, each against what Daz showed (every vertex of the figure and its clothes, TOL_CM; the
tongue apart, TONGUE_TOL_CM: visemes scale its bones, a known limit of Blender's skinning). Then
what goes back: a sculpt with a pose, keys on its bones, a motion file (generated, Mixamo's names) and a garment made
from the body's own faces; written to <run>/back-<version>/ with where Blender has every vertex, for mode "back".

Run: cargo xtask blender-run --version all tests/blender/check_generations.py -- --run work/daz-runs/<send run>
     [--only g8f,g3m]
Then: daz-run transfer --script tests/daz/generations.dsa --instance GenBack --job <job.json>, job.json
     {"mode": "back", "combos": ["<run>/back-5.2/combos.json", "<run>/back-5.3/combos.json"]}
Last: the same command with --back work/daz-runs/<back run>: the garments, as Daz fitted them, stay outside the body.
"""

import importlib
import json
import math
import os
import random
import re
import shutil
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import chunk, evaluated_vertices, inside_share, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM, TONGUE_TOL_CM = 0.01, 0.2
KEYS = (0, 5, 9, 14)
TORSO = re.compile(r"^(hip|pelvis|abdomen\w*|chest\w*|[lr]Pectoral|[lr]Collar)$")
POSED = ("pelvis", "abdomenLower", "abdomenUpper", "chestLower", "chestUpper", "neckLower", "head", "lCollar",
         "lShldrBend", "lShldrTwist", "lForearmBend", "lForearmTwist", "rShldrBend", "rForearmBend", "rHand", "lIndex1",
         "lThighBend", "lThighTwist", "lShin", "rThighBend", "rShin", "rFoot", "lToe")


def flat(points):
    return [round(c, 5) for p in points for c in p]


class Sent:
    """A figure of the run, imported from <key>-<part> into an empty file."""

    def __init__(self, run, key, part):
        self.run, self.key = run, key
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        folder = os.path.join(run, f"{key}-{part}")
        self.report = self.importer.import_package(folder, bpy.context)
        recs = package.read_package(folder).object_list()
        self.record = next(r for r in recs if r["type"] == "figure" and not r["conform_target"])
        self.arm = bpy.data.objects[self.report["armatures"][self.record["id"]]]
        made = [bpy.data.objects[v["object"]] for v in self.report["objects"].values()]
        self.objects = {o["dbb_name"]: o for o in made if o.get("dbb_name")}
        self.mesh = bpy.data.objects[self.report["objects"][self.record["id"]]["object"]]
        names = {g.index: g.name for g in self.mesh.vertex_groups}
        self.tongue = {v.index for v in self.mesh.data.vertices
                       if any(names[g.group].startswith("tongue") for g in v.groups)}

    def take(self, part, **options):
        return self.importer.import_package(os.path.join(self.run, f"{self.key}-{part}"), bpy.context, **options)

    def off(self, part):
        """The largest distance from what Daz showed, per object, the figure's tongue as one of its own."""
        with open(os.path.join(self.run, f"{self.key}-{part}.truth.json"), encoding="ascii") as f:
            truth = json.load(f)["vertices"]
        out = {}
        for name, o in self.objects.items():
            got, want = evaluated_vertices(o), chunk(truth[name])
            assert len(got) == len(want), (name, len(got), len(want))
            if o == self.mesh:
                out["tongue"] = max_error([got[i] for i in self.tongue], [want[i] for i in self.tongue])
                got, want = ([v for i, v in enumerate(vs) if i not in self.tongue] for vs in (got, want))
            out[name] = max_error(got, want)
        return out

    def turn(self, rng, amount, frame=None):
        """Random rotations of POSED on the axes Daz turns them about, within its limits."""
        bones = {b["name"]: b for b in self.record["skeleton"]}
        for name in POSED:
            b, pb = bones[name], self.arm.pose.bones[name]
            axes_of = self.importer.channel_map(b)
            for axis, (lo, hi) in b["rotation_limits"].items():
                index, sign = axes_of[axis]
                most = 3 * amount if name.endswith("Shin") else amount
                pb.rotation_euler[index] = sign * math.radians(rng.uniform(max(lo, -amount), min(hi, most)))
                if frame is not None:
                    pb.keyframe_insert("rotation_euler", index=index, frame=frame)


def sculpt(mesh):
    """A bump of 1.5 cm on the belly, on a shape key at 0.7."""
    kb = mesh.shape_key_add(name="Belly", from_mix=False)
    group = mesh.vertex_groups["abdomenUpper"].index
    for v in mesh.data.vertices:
        w = next((g.weight for g in v.groups if g.group == group), 0.0)
        if w and v.normal.y < 0.0:  # the front
            kb.data[v.index].co = v.co + v.normal * 0.015 * w
    kb.value = 0.7


def garment_of(mesh, arm):
    """The body's own torso faces 0.8 cm outside of it, as a mesh of its own: a shirt made the quick way."""
    names = {g.index: g.name for g in mesh.vertex_groups}
    torso = {v.index for v in mesh.data.vertices
             if v.groups and TORSO.match(names[max(v.groups, key=lambda g: g.weight).group])}
    faces = [p for p in mesh.data.polygons if all(i in torso for i in p.vertices)]
    used = sorted({i for p in faces for i in p.vertices})
    at = {i: k for k, i in enumerate(used)}
    me = bpy.data.meshes.new("Shirt")
    me.from_pydata([mesh.data.vertices[i].co + mesh.data.vertices[i].normal * 0.008 for i in used], [],
                   [[at[i] for i in p.vertices] for p in faces])
    uv, body_uv = me.uv_layers.new(name="UV"), mesh.data.uv_layers.active
    for q, p in zip(me.polygons, faces):
        for a, b in zip(q.loop_indices, p.loop_indices):
            uv.uv[a].vector = body_uv.uv[b].vector
    mat = bpy.data.materials.new("Cloth")
    mat.use_nodes = True
    me.materials.append(mat)
    obj = bpy.data.objects.new("Shirt", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = arm.matrix_world.copy()
    bpy.context.view_layer.update()
    return obj


def from_daz(run, key, checks, info):
    s = Sent(run, key, "worn")
    info["objects"] = {n: len(o.data.vertices) for n, o in s.objects.items()}
    info["warnings"] = s.report["warnings"][:8]
    off = info["off_cm"] = {"worn": s.off("worn")}
    checks["clothes_came"] = len(s.objects) >= 2 and all(o.find_armature() == s.arm for o in s.objects.values())
    sliders = len(s.arm["dbb_sliders"])
    s.take("topup")
    info["sliders"] = [sliders, len(s.arm["dbb_sliders"])]
    checks["sliders_added"] = info["sliders"][1] > sliders
    off["topup"] = s.off("worn")
    info["pose_warnings"] = s.take("pose")["warnings"][:8]
    off["pose"] = s.off("pose")
    s = Sent(run, key, "worn")
    if os.path.isdir(os.path.join(run, f"{key}-shaped")):
        info["other_shape_cm"] = max(s.off("shaped").values())  # the negative control: another shape than the first
        info["shape_warnings"] = s.take("shaped", update_figure=True)["warnings"][:8]
        off["shaped"] = s.off("shaped")
        checks["shape_differs"] = info["other_shape_cm"] > 0.3
    s = Sent(run, key, "anim")
    frames = sorted(int(n.split("@")[1].split(".")[0]) for n in os.listdir(run) if n.startswith(f"{key}-anim@"))
    for f in frames:
        bpy.context.scene.frame_set(f)
        off[f"anim@{f}"] = s.off(f"anim@{f}")
    checks["animation_covered"] = len(frames) >= 7
    info["worst_cm"] = max(v for part in off.values() for n, v in part.items() if n != "tongue")
    info["tongue_cm"] = max(part["tongue"] for part in off.values())
    checks["matches_daz"] = info["worst_cm"] <= TOL_CM and info["tongue_cm"] <= TONGUE_TOL_CM


def to_daz(run, key, out, checks, info):
    s = Sent(run, key, "worn")
    s.take("topup")
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    clothing = importlib.import_module(_ext.MODULE + ".clothing")
    mo = importlib.import_module(_ext.MODULE + ".motion")
    rng, scene, want = random.Random(105), bpy.context.scene, {"tongue": sorted(s.tongue)}
    scene.render.fps, scene.render.fps_base = 30, 1.0
    content = os.path.join(out, key, "content")
    os.makedirs(content)

    def write(label, value):
        path = os.path.join(out, key, label + ".expected.json")
        with open(path, "w", encoding="ascii") as f:
            json.dump(value, f)
        want[label]["expected"] = path.replace("\\", "/")

    def export(label, **options):
        r = exporter.export_to_daz(bpy.context, s.mesh, content, os.path.join(out, key, label), export_pose=True,
                                   pose_name=label, **options)
        info[label + "_warnings"] = r["warnings"][:8]
        want[label] = {"manifest": os.path.join(r["package"], "manifest.json").replace("\\", "/")}

    obj = garment_of(s.mesh, s.arm)
    r = clothing.export_clothing(bpy.context, obj, s.arm, content, os.path.join(out, key, "garment"),
                                 projection="figure", content_type="Follower/Wardrobe/Shirt", face_groups="figure")
    want["garment"] = {"manifest": os.path.join(r["package"], "manifest.json").replace("\\", "/"),
                       "name": r["assets"][0]["name"]}
    info["garment"] = {"vertices": len(obj.data.vertices), "warnings": r["warnings"][:8]}
    bpy.data.objects.remove(obj)

    sculpt(s.mesh)
    s.turn(rng, 25.0)
    ids = list(s.arm["dbb_sliders"])
    for sl in rng.sample(ids, 6):
        if "ongue" not in sl["prop"]:
            s.arm[sl["prop"]] = rng.uniform(0.2, 0.6)
    s.arm.update_tag()
    export("sculpt", shape_keys=["Belly"])
    write("sculpt", {"vertices": flat(evaluated_vertices(s.mesh))})
    s.mesh.shape_key_remove(s.mesh.data.shape_keys.key_blocks["Belly"])

    def animated(label, first, last):
        scene.frame_start, scene.frame_end = first, last
        scene.frame_set(first)
        export(label, animation=True)
        frames = {}
        for f in sorted({first, last, *range(first, last + 1, max(1, (last - first) // 4))}):
            scene.frame_set(f)
            frames[f] = flat(evaluated_vertices(s.mesh))
        write(label, {"frames": frames})

    for f in KEYS:
        s.turn(rng, 25.0, f)
    animated("keys", KEYS[0], KEYS[-1])
    s.arm.animation_data.action = None  # its drivers stay
    skeleton = synth.mixamo_skeleton("mixamorig:")
    bvh = os.path.join(out, key, "motion.bvh")
    with open(bvh, "w", encoding="utf-8", newline="\n") as f:
        f.write(synth.bvh_text(skeleton, synth.random_motion(skeleton, rng)))
    scene.frame_start = 1
    source, _ = mo.load_motion(bpy.context, bvh)
    m = mo.match_bones(source, s.arm)
    r = mo.apply_motion(bpy.context, source, s.arm)
    info["motion"] = {"matched": len(m["map"]), "missing": m["missing"], "twist": r["twist_bones"],
                      "warnings": r["warnings"][:8], "frames": [r["first"], r["last"]]}
    checks["motion_matched"] = not m["missing"] and len(r["twist_bones"]) == 6
    animated("motion", r["first"], min(r["last"], r["first"] + 24))
    return want


def garments(run, checks, info):
    """What mode "back" recorded: the share of each garment, as Daz poses it, more than 0.1 cm inside the body."""
    for name in sorted(n for n in os.listdir(run) if n.endswith("-garment.json")):
        with open(os.path.join(run, name), encoding="ascii") as f:
            d = json.load(f)
        tag, key, _ = name.split("-")
        faces = info["faces"][key]
        tree = BVHTree.FromPolygons([Vector(p) for p in chunk(d["body"])], faces)
        share, count = inside_share(tree, chunk(d["garment"]), 0.1)
        info[f"{tag}-{key}"] = [round(share, 4), count]
        checks[f"{tag}-{key}_outside"] = share < 0.02
    info.pop("faces")


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    keys = sorted({n.split("-")[0] for n in os.listdir(run) if n.endswith("-worn")})
    if args.get("only"):
        keys = [k for k in keys if k in args["only"].split(",")]
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    checks, info = {}, {}
    if args.get("back"):
        info["faces"] = {}
        for k in keys:
            rec = next(r for r in package.read_package(os.path.join(run, k + "-worn")).object_list()
                       if r["type"] == "figure" and not r["conform_target"])
            info["faces"][k] = [list(f) for f in rec["mesh"]["faces"]]
        garments(os.path.abspath(args["back"]), checks, info)
        checks["there_are_some"] = bool(checks)
        _ext.finish(args, checks, info)
        return
    out = os.path.join(run, "back-" + version)
    combos = os.path.join(out, "combos.json")
    figures = {}
    if args.get("only") and os.path.isfile(combos):  # the other figures' stay
        with open(combos, encoding="ascii") as f:
            figures = json.load(f)["figures"]
    for key in keys:
        shutil.rmtree(os.path.join(out, key), ignore_errors=True)
        mine, told = {}, info.setdefault(key, {})
        from_daz(run, key, mine, told)
        figures[key] = to_daz(run, key, out, mine, told)
        checks.update({f"{key}_{n}": v for n, v in mine.items()})
    with open(combos, "w", encoding="ascii") as f:
        json.dump({"tag": version, "figures": figures}, f)
    _ext.finish(args, checks, info, os.path.join(run, f"generations-{version}.json"))


if __name__ == "__main__":
    main()
