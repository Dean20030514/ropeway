# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 97 on generated data (spec/FORMAT.md "Hidden things"): what Daz Studio does not show stays hidden.

- clothing, a prop and lights hidden everywhere, in the viewport or in renders only are so in Blender (asked of the
  scene as the viewport and as a render engine see it, so a hidden light gives no light), and a warning names them; a
  package without the fields imports as before;
- hidden faces are left out in both, or in renders only, on a subdivided mesh that keeps all its own faces, and a shape
  key still goes back to Daz Studio; a hidden geograft is left out of its figure's mesh;
- a hidden figure hides its armature, not its clothing, which still follows; clothing gets no collision with a body
  that has hidden parts, and a body strands grow on shows all of it;
- updates leave what Blender shows as it is, whatever the package says or the user changed.

Run: cargo xtask blender-run --version all tests/blender/test_hidden_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from _looks import Looker, looks  # noqa: E402
from dbb_format import package  # noqa: E402


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-hidden-")
    n = [0]
    bpy.utils.register_class(Looker)

    def write(objs):
        n[0] += 1
        folder = os.path.join(tmp, f"p{n[0]}")
        package.write_package(folder, *objs)
        if "CubeHair" in objs[1]:
            synth.write_cube_hair(folder, objs[1])
        return folder

    def fresh(objs, **options):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        return importer, importer.import_package(write(objs), bpy.context, **options)

    def obj(report, rid):
        return bpy.data.objects[report["objects"][rid]["object"]]

    def said(report):
        return [w for w in report["warnings"] if "idden" in w]

    def flagged(objs, flags, lights=None):
        manifest, objects = copy.deepcopy(objs)
        for rid, fields in flags.items():
            objects[rid].update(fields)
        for rec in manifest.get("lights", []):
            rec.update((lights or {}).get(rec["id"], {}))
        return manifest, objects

    both, view_only, render_only = ({"hidden_viewport": True, "hidden_render": True}, {"hidden_viewport": True},
                                    {"hidden_render": True})

    # ---- things and faces
    base = synth.add_cube_lights(*synth.cube_figure_package(sliders=True, shirt=True))
    base[1]["CubeShirt"]["smoothing"] = {"type": "base_shape_matching", "iterations": 2, "collide": True,
                                         "collision_iterations": 3}
    for rid in ("CubeFigure",):
        base[1][rid]["mesh"].update({"subd_viewport_level": 1, "subd_render_level": 1})
    prop = next(rid for rid, o in base[1].items() if o["type"] == "prop")
    _importer, plain = fresh(base)
    everything = looks()
    names = {rid: o["object"] for rid, o in plain["objects"].items()}
    lamps = {rid: x["objects"] for rid, x in plain["lights"].items()}
    info["everything"] = everything
    checks["nothing_hidden_without_the_fields"] = everything[0].keys() >= set(names.values()) and \
        everything[0].keys() | {"Test Camera"} == everything[1].keys() | {"Test Camera"} and not said(plain) and \
        "Daz Collision" in [m.name for m in obj(plain, "CubeShirt").modifiers] and \
        all(x in everything[1] for objs in lamps.values() for x in objs)
    faces = len(base[1]["CubeFigure"]["mesh"]["faces"])

    importer, r = fresh(flagged(base, {
        "CubeShirt": both, prop: render_only, "CubeFigure": {"hidden_faces": [0, 3], "hidden_faces_render": [5]}},
        {"Key": both, "Panel": view_only, "Bulb": render_only}))
    view, render = looks()
    info["said"] = said(r)
    gone_view = {names["CubeShirt"], *lamps["Key"], *lamps["Panel"]}
    gone_render = {names["CubeShirt"], names[prop], *lamps["Key"], *lamps["Bulb"]}
    checks["things_in_the_viewport"] = set(everything[0]) - set(view) == gone_view
    checks["things_in_renders"] = set(everything[1]) - set(render) == gone_render
    checks["faces"] = [view[names["CubeFigure"]], render[names["CubeFigure"]]] == [
        everything[0][names["CubeFigure"]] * (faces - 2) // faces, everything[1][names["CubeFigure"]] * (faces - 3) // faces]
    cube = obj(r, "CubeFigure")
    checks["the_mesh_is_whole"] = len(cube.data.polygons) == faces
    label = base[1][prop]["label"]
    checks["said"] = {"2 hidden, as in Daz Studio: Cube Shirt, Key", "1 hidden in the viewport, as in Daz Studio: Panel",
                      f"2 hidden in renders, as in Daz Studio: {label}, Bulb", "Cube Figure: 3 faces hidden, as in Daz Studio",
                      f"Cube Shirt: not kept out of {cube.name}, parts of which are hidden"} == set(said(r))
    checks["no_collision_with_holes"] = "Daz Collision" not in [m.name for m in obj(r, "CubeShirt").modifiers]
    kb = cube.shape_key_add(name="Mine", from_mix=False)
    kb.points[0].co.z += 0.01
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    content = os.path.join(tmp, "content")
    os.makedirs(content)
    sent = exporter.export_to_daz(bpy.context, cube, content, os.path.join(tmp, "to-daz"), shape_keys=["Mine"])
    checks["goes_back"] = [a["name"] for a in sent["assets"] if a["type"] == "morph"] == ["Mine"]

    # ---- updates change nothing of it
    shirt = obj(r, "CubeShirt")
    shirt.hide_set(False)
    cube.hide_render = True
    state = [(o.name, o.hide_get(), o.hide_render) for o in bpy.context.scene.objects]
    importer.import_package(write(synth.pose_update_package(*synth.cube_posed_package(9))), bpy.context)
    r = importer.import_package(write(flagged(base, {"CubeFigure": both, "CubeShirt": both})), bpy.context,
                                update_figure=True)
    checks["updates_leave_it"] = [(o.name, o.hide_get(), o.hide_render) for o in bpy.context.scene.objects] == state and \
        r["update"] == "shape" and not said(r)

    # ---- a hidden figure, its clothing shown
    posed = synth.cube_posed_package(9)
    _importer, r = fresh(posed)
    want = evaluated_vertices(obj(r, "CubeShirt"))
    _importer, r = fresh(flagged(posed, {"CubeFigure": both}))
    arm = bpy.data.objects[r["armatures"]["CubeFigure"]]
    view, render = looks()
    checks["a_hidden_figure"] = arm.hide_get() and arm.hide_render and obj(r, "CubeFigure").name not in view.keys() | \
        render.keys() and obj(r, "CubeShirt").name in view.keys() & render.keys()
    checks["its_clothing_follows"] = max_error(evaluated_vertices(obj(r, "CubeShirt")), want) == 0.0
    checks["a_hidden_figure_said"] = said(r) == ["1 hidden, as in Daz Studio: Cube Figure"]

    # ---- clothing alone, onto a figure in the scene
    importer, r = fresh(synth.cube_figure_package())
    r = importer.import_package(write(flagged(synth.cube_shirt_alone_package(), {"CubeShirt": both})), bpy.context)
    checks["clothing_alone"] = obj(r, "CubeShirt").hide_get() and obj(r, "CubeShirt").hide_render and \
        not any(o.hide_get() for o in bpy.context.scene.objects if o.type == "ARMATURE")

    # ---- a hidden geograft
    grafted = synth.cube_figure_package(graft=True)
    cap = len(grafted[1]["CubeCap"]["mesh"]["faces"])
    counts = []
    for flags in ({}, both, render_only, {"hidden_faces": [0]}):
        _importer, r = fresh(flagged(grafted, {"CubeCap": flags}), subdivision=False)
        views = looks()
        counts.append([v[obj(r, "CubeFigure").name] for v in views])
        checks.setdefault("graft_object_stays_hidden", True)
        checks["graft_object_stays_hidden"] &= obj(r, "CubeCap").hide_get() and obj(r, "CubeCap").hide_render
    info["graft"] = [cap, counts]
    whole_mesh = counts[0][0]
    checks["graft"] = counts == [[whole_mesh] * 2, [whole_mesh - cap] * 2, [whole_mesh, whole_mesh - cap],
                                 [whole_mesh - 1] * 2]

    # ---- strands need the whole surface
    hairy = synth.cube_figure_package(hair=True)
    surface = next(o["strands"]["surface"] for o in hairy[1].values() if o.get("strands"))
    _importer, r = fresh(flagged(hairy, {surface: {"hidden_faces": [0]}}))
    checks["strands_keep_the_surface"] = said(r) == [
        f"{obj(r, surface).name}: the parts hidden in Daz Studio are shown, strands grow on it"] and \
        not any(m.name.startswith("Daz Hidden") for m in obj(r, surface).modifiers)

    bpy.utils.unregister_class(Looker)
    _ext.finish(args, checks, info)


main()
