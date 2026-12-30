# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 132 acceptance, step 1 of 2: what tests/daz/as_shown.dsa loads into Daz Studio, per Blender version
into <out>/<version>/: a floor in the shape of an L (one face of six corners, once from each corner), and a camera from Daz
Studio copied in Blender: the copy sent, moved, and sent again. Writes <out>/job.json. Generated data only.

Run: cargo xtask blender-run --version all tests/blender/make_as_shown.py -- --out work/as-shown
"""

import importlib
import json
import os
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

FLOOR = [(0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0), (1.0, 2.0), (0.0, 2.0)]  # m, the inner corner is the fourth
WHERE = [0.0, 100.0, 400.0]  # cm, of Daz Studio's camera


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    top = os.path.abspath(args["out"])
    tag = "".join(str(v) for v in bpy.app.version[:2])
    out = os.path.join(top, tag)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    slash = lambda *p: os.path.join(out, *p).replace("\\", "/")  # noqa: E731
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    props, exporter = (importlib.import_module(f"{_ext.MODULE}.{n}") for n in ("props", "exporter"))
    scene = bpy.context.scene

    floors = []
    for turn in range(len(FLOOR)):
        me = bpy.data.meshes.new(f"Floor {turn}")
        me.from_pydata([(x, y, 0.0) for x, y in FLOOR[turn:] + FLOOR[:turn]], [], [tuple(range(len(FLOOR)))])
        me.uv_layers.new(name="Map")
        obj = bpy.data.objects.new(f"Floor {turn}", me)
        scene.collection.objects.link(obj)
        floors.append(obj)
    bpy.context.view_layer.update()
    info["floor"] = props.export_props(bpy.context, floors, "", slash("floor"))["warnings"]

    manifest, objects = synth.cube_figure_package()
    manifest["cameras"] = [synth.camera("Cam", synth.look_at(WHERE, [0, 100, 0]))]
    package.write_package(slash("from-daz"), manifest, objects)
    report = importer.import_package(slash("from-daz"), bpy.context, set_camera=False)
    cam = bpy.data.objects[report["cameras"]["Cam"]["object"]]
    copy = cam.copy()
    copy.data = cam.data.copy()
    scene.collection.objects.link(copy)
    copy.location.x += 1.0
    bpy.context.view_layer.update()
    first = exporter.export_cameras(bpy.context, [copy], slash("copy"))
    copy.location.x += 1.0
    bpy.context.view_layer.update()
    again = exporter.export_cameras(bpy.context, [copy], slash("moved"))
    info["cameras"] = [first["warnings"], again["warnings"]]
    checks["nothing_to_say"] = not info["floor"] and not first["warnings"] and not again["warnings"]

    with open(os.path.join(out, "expected.json"), "w", encoding="utf-8") as f:
        json.dump({"floor": slash("floor", "manifest.json"), "copy": slash("copy", "manifest.json"),
                   "moved": slash("moved", "manifest.json"), "copy_label": copy.name}, f)
    tags = sorted(t for t in os.listdir(top) if os.path.isfile(os.path.join(top, t, "expected.json")))
    with open(os.path.join(top, "job.json"), "w", encoding="utf-8") as f:
        json.dump({"root": top.replace("\\", "/"), "tags": tags, "outline": [[x * 100, y * 100] for x, y in FLOOR],
                   "where": WHERE}, f)
    _ext.finish(args, checks, info)


main()
