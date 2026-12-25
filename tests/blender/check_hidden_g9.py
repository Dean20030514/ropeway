# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 97 acceptance, Blender side: what tests/daz/hidden_g9.dsa hid on Genesis 9 and around it.

Every box and light is hidden in Blender where Daz Studio's own switches say so, in the viewport and in renders (asked
of what each of the two shows); the faces that are gone are those of the hidden bones' face groups; a pose update changes
none of it; the shirt of a hidden figure is shown and where Daz Studio has it. The two Iray renders: faces hidden in the
Geometry Editor are left out of renders in Daz Studio too.

Run: cargo xtask blender-run --version all tests/blender/check_hidden_g9.py -- --run <run folder>
Works on the user's own Daz content as Daz sent it: only numbers leave the run folder.
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
from _checks import chunk, evaluated_vertices, max_error  # noqa: E402
from _looks import Looker, looks  # noqa: E402

TOL_CM = 0.01


def mean(path):
    image = bpy.data.images.load(path)
    values = image.pixels[:]
    return sum(v for i, v in enumerate(values) if i % 4 != 3) / (len(values) * 0.75)


def marked(mesh, name):
    attr = mesh.data.attributes.get(name)
    return {i for i, a in enumerate(attr.data) if a.value} if attr else set()


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    checks, info = {}, {}
    bpy.utils.register_class(Looker)
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)

    def fresh(name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        return importer, importer.import_package(os.path.join(run, name), bpy.context, subdivision=False)

    importer, r = fresh("pkg-hidden")
    info["said"] = [w for w in r["warnings"] if "idden" in w]
    by_label = {o["dbb_label"] if "dbb_label" in o else o.name: o for o in bpy.data.objects}
    view, render = looks()
    wrong = {}
    for label, (visible, viewport, rendered) in truth["things"].items():
        o = by_label.get(label) or bpy.data.objects[label]
        got = [o.name in view, o.name in render, not o.hide_get(), not o.hide_render]
        want = [visible and viewport, visible and rendered] * 2
        if got != want:
            wrong[label] = [got, want]
    info["wrong"], info["things"] = wrong, len(truth["things"])
    checks["things_as_in_daz"] = not wrong and len(truth["things"]) == 12 and \
        len({tuple(v) for v in truth["things"].values()}) == 4
    body = bpy.data.objects[r["objects"]["Genesis9"]["object"]]
    shirt = next(bpy.data.objects[o["object"]] for k, o in r["objects"].items() if "Shirt" in k)
    faces = {how: set(ids) for how, _n, ids in truth["bones"].values()}
    total = len(body.data.polygons)
    info["faces"] = {b: [how, n] for b, (how, n, _ids) in truth["bones"].items()}
    checks["faces_as_in_daz"] = marked(body, "dbb_hidden_faces") == faces["all"] and \
        marked(body, "dbb_hidden_faces_render") == faces["render"] and min(map(len, faces.values())) > 100
    info["shown_faces"] = [total - view[body.name], total - render[body.name]]
    checks["faces_shown"] = info["shown_faces"] == [len(faces["all"]), len(faces["all"]) + len(faces["render"])]
    checks["geometry_editor"] = len(shirt.data.polygons) - view[shirt.name] == truth["shirt"][1] > 0
    state = [(o.name, o.hide_get(), o.hide_render) for o in bpy.context.scene.objects]
    importer.import_package(os.path.join(run, "pkg-hidden-pose"), bpy.context)
    checks["a_pose_update_leaves_it"] = state == [(o.name, o.hide_get(), o.hide_render) for o in bpy.context.scene.objects]

    _importer, r = fresh("pkg-figure")
    with open(os.path.join(run, "pkg-figure.truth.json"), encoding="ascii") as f:
        vertices = json.load(f)["vertices"]
    shirt = next(bpy.data.objects[o["object"]] for k, o in r["objects"].items() if "Shirt" in k)
    view, render = looks()
    body, arm = r["objects"]["Genesis9"]["object"], r["armatures"]["Genesis9"]
    checks["the_figure_is_hidden"] = not {body, arm} & (view.keys() | render.keys())
    checks["its_shirt_is_not"] = shirt.name in view and shirt.name in render
    info["shirt_cm"] = max_error(evaluated_vertices(shirt), chunk(vertices[shirt["dbb_name"]]))
    checks["and_follows"] = info["shirt_cm"] < TOL_CM

    info["iray"] = [round(mean(os.path.join(run, f"geometry-{n}.png")), 4) for n in ("shown", "hidden")]
    checks["iray_leaves_hidden_faces_out"] = info["iray"][0] > 0.02 and info["iray"][1] < info["iray"][0] / 20
    bpy.utils.unregister_class(Looker)
    _ext.finish(args, checks, info)


main()
