# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 114, on generated figures: the FBX file for Unity or Unreal (engine.py, spec/ENGINE.md).

Run: cargo xtask blender-run --version all tests/blender/test_engine_synth.py
No Daz content involved. Two figures (crates/dbb-synth): the cube figure with a geograft, a shirt, a shell, sliders and
the 52 ARKit names, each with a shape of its own, scaled, moved, animated and with a hand-made pose its keys do not have; and the shape figure, whose
shape sliders move, turn and scale its bones, dialled away from the shape sent. `_engine.py` reads the files as an engine
does and never calls the extension. Checked for both engines:
  - the scene is exactly what it was, also when Blender's exporter fails, and a file that was there is still there;
  - the tree: the armature object `root` (turned by nothing for Unity), Daz's bones only and their parents, no scale, the
    meshes and their materials; geografts in their figure's mesh, without the faces they hide; no shell;
  - the shape keys: the ARKit names and the correctives, no other; each moves what it moves on the figure;
  - the file read by Blender's own importer: every ARKit name is there and moves what it moves on the figure (what 《参考》
    4.3 has the user do for other programs);
  - the figure at rest, and in random poses with the correctives the JSON file gives, against the figure in Blender
    without Preserve Volume; the JSON file's values against the figure's shape keys; every frame of the animation.
Negative controls: Blender's own export with its defaults keeps no shape key; a scene in metres makes the file 100 times
too large; without the correctives, and without `start`, the poses are off.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import arkit, package, sliders  # noqa: E402

TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
# the other names, each by a weight of its own on one of four sliders more (`face_sliders`)
TABLE.update({n: ((f"Face{i % 4}", 0.02 * (i + 1)),) for i, n in enumerate(n for n in arkit.NAMES if n not in TABLE)})
LAST = 4


def face_sliders(fig):
    """The sliders Face0 to Face3 for the figure `fig`: each turns `upper` by 20 degrees about Z, as Smile does"""
    controls = {c["id"]: c for c in fig["controls"]}
    turn = controls["upper:ZRotate"]
    for i in range(4):
        new = {**controls["CubeFigure:Smile"], "id": f"CubeFigure:Face{i}", "label": f"Face{i}", "value": 0.0, "inputs": []}
        fig["controls"].insert(0, new)
        turn["inputs"].append({**turn["inputs"][0], "source": {"control": new["id"]}})


def cube(importer, engine, folder, checks, info):
    manifest, objects = synth.cube_figure_package(sliders=True, graft=True, shirt=True, shell=True)
    face_sliders(objects["CubeFigure"])
    package.write_package(os.path.join(folder, "cube"), manifest, objects)
    report = importer.import_package(os.path.join(folder, "cube"), bpy.context)
    rig = bpy.data.objects[report["armatures"]["CubeFigure"]]
    of = lambda i: bpy.data.objects[report["objects"][i]["object"]]  # noqa: E731
    body, cap, shirt = of("CubeFigure"), of("CubeCap"), of("CubeShirt")
    parts = {body.name: [body, cap], shirt.name: [shirt]}

    # the user's scene: the figure moved, turned and scaled; keys; then a pose and a value no key has
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, LAST
    scene.render.fps = 24
    rig.location, rig.rotation_euler, rig.scale = (0.3, -0.2, 0.1), (0.0, 0.0, math.radians(30)), (1.25,) * 3
    pb = rig.pose.bones["upper"]
    happy = sliders.property_name("CubeFigure:Happy")
    for f, a in ((1, 5), (LAST, 60)):
        pb.rotation_euler[0], pb.rotation_euler[1] = math.radians(a), math.radians(80 - a)  # the second drives BendFix
        pb.keyframe_insert("rotation_euler", frame=f)
        rig["jawLeft"] = a / 100.0
        rig.keyframe_insert('["jawLeft"]', frame=f)
        rig.location[0] = 0.3 + a / 100.0
        rig.keyframe_insert("location", frame=f)
        rig.pose.bones["tip"].location[1] = a / 1000.0
        rig.pose.bones["tip"].keyframe_insert("location", frame=f)
    scene.frame_set(2)
    pb.rotation_euler[0] = math.radians(77)
    rig["jawLeft"], rig[happy] = 0.9, 0.3
    rig.update_tag()
    bpy.context.view_layer.objects.active = shirt
    shirt.select_set(True)
    bpy.context.view_layer.update()

    rng = random.Random(114)

    def poser(_i):
        for n in ("lower", "upper", "tip"):
            rig.pose.bones[n].rotation_euler = [math.radians(rng.uniform(-70, 70)) for _ in range(3)]

    for target in ("UNITY", "UNREAL"):
        r, file, data = E.check_file(engine, importer, rig, parts, target, {}, folder, checks, info, poser)
        back = info[f"{rig.name} {target}: read back, cm"]
        checks[f"cube {target}: 52 names, read back"] = back["names"] == 52
        checks[f"cube {target}: negative: another name's shape"] = back["another name's, least"] > 10 * E.TOL_CM
        info[f"cube {target}"] = {k: r[k] for k in ("shape_keys", "materials", "bones", "warnings")}
        checks[f"cube {target}: the shell and the reset sliders are reported"] = any(
            "Cube Paint" in w for w in r["warnings"]) and any("Happy" in w for w in r["warnings"])
        E.check_animation(engine, importer, rig, parts, target, folder, checks, info)

    # what is asked for only
    r = engine.export(bpy.context, rig, os.path.join(folder, "others.fbx"), "UNITY", others=True)
    info["others"] = [r["meshes"][0]["shapes"], r["warnings"]]
    checks["sliders that turn the body are left out"] = any("turn bones" in w for w in r["warnings"])

    # a hidden shirt stays out
    shirt.hide_set(True)
    before = E.snapshot(bpy.context)
    r = engine.export(bpy.context, rig, os.path.join(folder, "hidden.fbx"), "UNITY")
    checks["a hidden mesh stays out"] = [m["name"] for m in r["meshes"]] == [body.name] and any(
        shirt.name in w for w in r["warnings"]) and not E.changed(before, E.snapshot(bpy.context))
    shirt.hide_set(False)

    # Blender's exporter fails: the scene and the old file stay
    path = os.path.join(folder, "Unity Figure.fbx")
    old = open(path, "rb").read()
    before = E.snapshot(bpy.context)
    real = engine._write_fbx

    def broken(_context, _scene, part, _animation):
        open(part, "wb").write(b"half")
        raise engine.EngineError("no space left")

    engine._write_fbx = broken
    try:
        engine.export(bpy.context, rig, path, "UNITY", animation=True)
        checks["a failed export says so"] = False
    except engine.EngineError as e:
        checks["a failed export says so"] = "no space left" in str(e)
    finally:
        engine._write_fbx = real
    checks["a failed export changes nothing"] = not E.changed(before, E.snapshot(bpy.context)) and open(
        path, "rb").read() == old and not [n for n in os.listdir(folder) if n.endswith(".tmp")]
    try:
        engine.export(bpy.context, rig, os.path.join(folder, "nowhere", "x.fbx"))
        checks["no folder"] = False
    except engine.EngineError as e:
        checks["no folder"] = "does not exist" in str(e)
    addon_utils.disable("io_scene_fbx")
    try:
        engine.export(bpy.context, rig, path)
        checks["Blender's FBX add-on off"] = False
    except engine.EngineError as e:
        checks["Blender's FBX add-on off"] = "add-on is off" in str(e) and open(path, "rb").read() == old
    finally:
        addon_utils.enable("io_scene_fbx")

    # the button
    bpy.context.view_layer.objects.active = shirt
    by_button = os.path.join(folder, "button.fbx")
    checks["operator"] = bpy.ops.export_scene.dbb_engine.poll() and bpy.ops.export_scene.dbb_engine(
        filepath=by_button, target="UNREAL") == {"FINISHED"}
    checks["operator's file"] = len(E.File(by_button).bones) == 4 and os.path.isfile(engine.companion(by_button))
    try:
        bpy.ops.export_scene.dbb_engine(filepath=os.path.join(folder, "nowhere", "x.fbx"))
        checks["operator refuses"] = False
    except RuntimeError as e:
        checks["operator refuses"] = "does not exist" in str(e)
    bpy.context.view_layer.objects.active = None
    checks["operator needs a figure"] = not bpy.ops.export_scene.dbb_engine.poll()

    # negative controls
    own = os.path.join(folder, "own.fbx")
    for o in bpy.context.view_layer.objects:
        o.select_set(o in (rig, body, cap, shirt))
    bpy.ops.export_scene.fbx(filepath=own, use_selection=True, add_leaf_bones=False)
    checks["negative: Blender's own export has no shape key"] = not any(m["shapes"] for m in E.File(own).meshes.values())

    class Metres(engine._Copies):
        def __init__(self, title):
            super().__init__(title)
            self.scene.unit_settings.scale_length = 1.0

    copies, engine._Copies = engine._Copies, Metres
    try:
        engine.export(bpy.context, rig, os.path.join(folder, "metres.fbx"), "UNITY")
    finally:
        engine._Copies = copies
    metres = E.File(os.path.join(folder, "metres.fbx"))
    checks["negative: a scene in metres"] = max(metres.nodes["root"]["local"][2]) > 99.0


def shape(importer, engine, folder, checks, info):
    manifest, objects = synth.shape_figure_package()
    package.write_package(os.path.join(folder, "shape"), manifest, objects)
    report = importer.import_package(os.path.join(folder, "shape"), bpy.context)
    rig = bpy.data.objects[report["armatures"]["ShapeFigure"]]
    objs = [bpy.data.objects[report["objects"][i]["object"]] for i in ("ShapeFigure", "ShapeSleeve", "ShapeMouth")]
    parts = {o.name: [o] for o in sorted(objs, key=lambda o: o.name)}
    for s in rig["dbb_sliders"]:
        if s["shape"]:
            rig[s["prop"]] = float(rig[s["prop"]]) * 0.5 + 0.2
    rig.update_tag()
    bpy.context.view_layer.update()
    info["shape sliders"] = {s["label"]: rig[s["prop"]] for s in rig["dbb_sliders"]}
    rng = random.Random(1140)
    own = [b.name for b in rig.data.bones if "dbb_center" in b]

    def poser(_i):
        for n in own:
            rig.pose.bones[n].rotation_euler = [math.radians(rng.uniform(-50, 50)) for _ in range(3)]

    for target in ("UNITY", "UNREAL"):
        E.check_file(engine, importer, rig, parts, target, {}, folder, checks, info, poser)
        worst = info[f"{rig.name} {target}: poses"]
        checks[f"shape {target}: negative: without start"] = worst["without start"] > 10 * E.TOL_CM


def main():
    args = _ext.script_args()
    importer = _ext.install()
    engine = importlib.import_module(_ext.MODULE + ".engine")
    importer.arkit.TABLES["Genesis9"] = TABLE
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        cube(importer, engine, folder, checks, info)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        engine = importlib.import_module(_ext.MODULE + ".engine")
        shape(importer, engine, folder, checks, info)
    _ext.finish(args, checks, info)


main()
