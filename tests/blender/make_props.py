# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan items 101 and 149, acceptance, step 1 of 2: the objects of tests/blender/_props.py exported as props, once as
they are, once saved into a temporary content directory and once more after changes, and what Daz Studio must show.

Run: cargo xtask blender-run --version all tests/blender/make_props.py -- --out work/props
Writes <out>/<52 or 53>/: pkg/, pkg-saved/ and pkg-later/ (packages), content/, expected.json (parent, origin, vertices,
faces with UVs, material per face, in Daz's world, and the materials' values) and <out>/job.json for tests/daz/props.dsa and
props_again.dsa.
"""

import importlib
import json
import os
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tag = "".join(str(v) for v in bpy.app.version[:2])
    top = os.path.abspath(args["out"])
    out = os.path.join(top, tag)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "content"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    props = importlib.import_module(_ext.MODULE + ".props")
    objects = _props.make(os.path.join(out, "pictures"))
    first = props.export_props(bpy.context, list(objects.values()), "", os.path.join(out, "pkg"))
    saved = props.export_props(bpy.context, list(objects.values()), os.path.join(out, "content"),
                               os.path.join(out, "pkg-saved"), save_asset=True)
    info["warnings"] = first["warnings"], saved["warnings"]
    expected = _props.expected(objects)
    # the same ones changed in Blender and sent again (root plan item 149): moved, turned, another shape, another material
    crate, lid, stool = (objects[n] for n in ("Crate", "Lid.001", "Stool"))
    crate.location.x += 0.3
    crate.rotation_euler.z += 0.4
    lid.location.z += 0.1
    stool.location.y -= 0.25
    crate.data.vertices[6].co *= 0.8
    wood = next(n for n in bpy.data.materials["Wood"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    wood.inputs["Roughness"].default_value = 0.35
    bpy.context.view_layer.update()
    later = props.export_props(bpy.context, list(objects.values()), "", os.path.join(out, "pkg-later"))
    checks["two_files_each"] = all(len({a["path"] for a in r["assets"]}) == 2 for r in (first, saved, later))
    checks["the_same_ones"] = [a["owner"] for a in first["assets"]] == [a["owner"] for a in later["assets"]]
    slash = lambda p: p.replace("\\", "/")  # noqa: E731
    with open(os.path.join(out, "expected.json"), "w", encoding="utf-8") as f:
        json.dump({"props": expected, "later": _props.expected(objects), "later_roughness": 0.35,
                   "packages": {"pkg": slash(os.path.join(out, "pkg", "manifest.json")),
                                "saved": slash(os.path.join(out, "pkg-saved", "manifest.json")),
                                "later": slash(os.path.join(out, "pkg-later", "manifest.json"))},
                   "content": slash(os.path.join(out, "content")),
                   "saved_files": sorted({a["saved_path"] for a in saved["assets"]}),
                   # Daz's colour channels are 8-bit with gamma 2.2: worked out by hand from the linear values
                   "materials": {
                       "Wood": {"Diffuse Color": [255, 255, 255], "Metallic Weight": 0.0, "Glossy Roughness": 0.6,
                                "Cutout Opacity": 1.0, "picture": ["Diffuse Color", "/wood_"]},
                       "Iron": {"Diffuse Color": [123, 148, 186], "Metallic Weight": 1.0, "Glossy Roughness": 0.25,
                                "Cutout Opacity": 1.0},
                       "Cloth": {"Diffuse Color": [230, 90, 65], "Metallic Weight": 0.0, "Glossy Roughness": 0.9,
                                 "Cutout Opacity": 0.5, "picture": ["Normal Map", "/weave.png"]}}}, f)
    job = os.path.join(top, "job.json")
    known = {}
    if os.path.isfile(job):
        with open(job, encoding="utf-8") as f:
            known = json.load(f)
    tags = sorted({t for t in known.get("tags", []) if os.path.isdir(os.path.join(top, t))} | {tag})
    with open(job, "w", encoding="utf-8") as f:
        json.dump({"root": slash(top), "tags": tags}, f)
    _ext.finish(args, checks, info)


main()
