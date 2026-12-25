# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 98 acceptance, Blender side: the groups and instances of tests/daz/groups_g9.dsa.

Every vertex of what was sent is where Daz Studio has it. Every instance (and each of the group of 100) shows what its
target is made of where Daz Studio's own matrices, centres and vertices put it (`drawn`); one of a single
box fills the box Daz Studio says it fills, the others are within theirs (Daz Studio puts it around their parts' boxes).
That this is where Daz Studio draws them: a render of Blender's covers the same pixels as Iray's. Moving a group's empty moves what is in it. A box that was not selected is seen at its instance
only, and so is all that only an instance brought. Prints the time the instances take.

Run: cargo xtask blender-run --version all tests/blender/check_groups_g9.py -- --run <run folder>
Works on the user's own Daz content as Daz sent it: only numbers leave the run folder.
"""

import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
from _checks import chunk, evaluated_vertices, max_error  # noqa: E402
from _looks import Looker, looks  # noqa: E402
from dbb_format import axes  # noqa: E402

TOL_CM = 0.01


def matrix(place):
    return Matrix([*place[0], (0, 0, 0, 1)])


def drawn(instance, target, node):
    """The world matrix with which Daz Studio draws the rest-shape points of `node` for an instance of `target`; each a
    [transform, centre] of Daz Studio's (measured 2026-12-25 in Iray's pictures of boxes with centres of all kinds)."""
    centre = Vector(target[1]) - Vector(instance[1]) - Vector(node[1])
    return matrix(instance) @ matrix(target).inverted() @ matrix(node) @ Matrix.Translation(centre)


def covered(path):
    """Which pixels of the picture are not empty."""
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    pixels = np.array(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
    return pixels[..., 3] > 0.5


def wider(mask):
    """`mask` and the pixels next to it."""
    out = mask.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            out |= np.roll(mask, (dy, dx), (0, 1))
    return out


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    checks, info = {}, {}
    bpy.utils.register_class(Looker)

    def load(name):
        with open(os.path.join(run, name), encoding="ascii") as f:
            return json.load(f)

    truth = load("truth.json")
    boxes = {k: chunk(v) for k, v in truth["boxes"].items()}
    people = {k: chunk(v) for k, v in load("pkg-groups.truth.json")["vertices"].items()}

    def fresh(name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        return importer, importer.import_package(os.path.join(run, name), bpy.context, subdivision=False)

    def obj(rid):
        return next(bpy.data.objects[r[kind][rid]["object"]] for kind in ("objects", "groups", "instances", "cameras")
                    if rid in r[kind])

    importer, r = fresh("pkg-groups")
    info["warnings"], info["said"] = r["warnings"], importer.what_imported(r)
    info["seconds"] = [r["timings"]["total"], r["timings"]["instances"]]
    ids = {o["dbb_name"]: o for o in bpy.data.objects if "dbb_name" in o and o.type == "MESH"}
    info["box_cm"] = {k: max_error(evaluated_vertices(ids[k]), v) for k, v in boxes.items()}
    info["people_cm"] = {k: max_error(evaluated_vertices(ids[k]), v) for k, v in people.items()}
    checks["sent_where_daz_has_it"] = max([*info["box_cm"].values(), *info["people_cm"].values()]) < TOL_CM
    lamp = bpy.data.objects[r["lights"]["Lamp"]["objects"][0]]
    places = truth["places"]
    where = {"Shot": obj("Shot").matrix_world.translation, "Lamp": lamp.matrix_world.translation}
    info["camera_and_light_cm"] = {k: (Vector(axes.point_to_daz(tuple(p))) - matrix(places[k]).translation).length
                                   for k, p in where.items()}
    checks["camera_and_light"] = max(info["camera_and_light_cm"].values()) < TOL_CM

    # what each instance shows: its copies, or what its collection instance draws
    collected = {}
    dg = bpy.context.evaluated_depsgraph_get()
    for i in dg.object_instances:
        if i.is_instance and i.show_self and i.object.type == "MESH":
            collected.setdefault(i.parent.original.name, {})[i.object.original["dbb_name"]] = \
                [axes.point_to_daz(tuple(i.matrix_world @ v.co)) for v in i.object.data.vertices]

    def shows(top):
        if top.name in collected:
            return collected[top.name]
        return {o.name.split(".")[0] if o != top else "": evaluated_vertices(o)
                for o in [top, *top.children_recursive] if o.type == "MESH"}

    every = {**boxes, **people}
    skin = ["Held", *people]
    targets = {"OfA": ("BoxA", ["BoxA"]), "OfStage": ("Stage", ["BoxA", "BoxB", "BoxC"]), "OfInner": ("Inner", ["BoxB", "BoxC"]),
               "OfOfA": ("BoxA", ["BoxA"]), "OfD": ("BoxD", ["BoxD"]), "OfB": ("BoxB", ["BoxB", "BoxC"]), "AsB": ("BoxB", ["BoxB", "BoxC"]),
               "OfFigure": ("Genesis9", skin), "OfCast": ("Cast", skin)}
    info["off_cm"], info["filled_cm"], info["names"] = {}, {}, {}

    def compare(shown, place, target, nodes):
        """The largest distance between `shown` and what an instance of `target` at `place` draws of `nodes`."""
        worst = 0.0
        for name in nodes:
            node = places.get(name) or places["Genesis9"]  # what it wears and holds: no centres to tell apart here
            rest = matrix(node) @ Matrix.Translation(-Vector(node[1]))
            move = drawn(place, places[target], node) @ rest.inverted()
            got = shown.get(name) or shown[""]
            worst = max(worst, max_error(got, [tuple(move @ Vector(v)) for v in every[name]]))
        return worst

    for rid, (target, nodes) in targets.items():
        shown = shows(obj(rid))
        info["names"][rid] = [len(shown), len(nodes)]
        info["off_cm"][rid] = compare(shown, places[rid], target, nodes)
        points = [p for v in shown.values() for p in v]
        box = [f(p[k] for p in points) for f in (min, max) for k in range(3)]
        apart = [(b - a) * (1 if k > 2 else -1) for k, (a, b) in enumerate(zip(box, truth["filled"][rid]))]
        info["filled_cm"][rid] = max(map(abs, apart)) if len(nodes) == 1 else max(0.0, *(-x for x in apart))
    checks["everything_is_shown"] = all(a == b for a, b in info["names"].values())
    checks["instances_where_daz_has_them"] = max(info["off_cm"].values()) < TOL_CM
    checks["they_fill_what_daz_says"] = max(info["filled_cm"].values()) < 0.05  # a figure's box: of its subdivided mesh
    many = sorted(obj("Many").children, key=lambda o: o.name)
    left, worst = list(truth["items"]), 0.0
    for top in many:
        shown = shows(top)
        k = min(range(len(left)), key=lambda k: compare(shown, left[k], "BoxB", ["BoxC"]))
        worst = max(worst, compare(shown, left.pop(k), "BoxB", ["BoxB", "BoxC"]))
    info["many"] = [len(many), len(left), worst]
    checks["the_hundred"] = info["many"][:2] == [100, 0] and worst < TOL_CM

    # the pictures: Iray's and Blender's through the same camera
    scene = bpy.context.scene
    engine = scene.render.engine
    scene.camera = obj("Look")
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1000, 600, 100

    def picture(name):
        scene.render.filepath = os.path.join(run, f"look-{name}-{bpy.app.version[0]}.{bpy.app.version[1]}.png")
        bpy.ops.render.render(write_still=True)
        return covered(scene.render.filepath)

    def differ(a, b):
        return int((a & ~wider(b)).sum() + (b & ~wider(a)).sum())

    iray, ours = covered(os.path.join(run, "look.png")), picture("cycles")
    of_d = obj("OfD")
    of_d.location.z += 0.07
    info["pixels"] = [int(iray.sum()), int(ours.sum()), differ(iray, ours), differ(iray, picture("moved"))]
    of_d.location.z -= 0.07
    checks["drawn_where_daz_draws_them"] = info["pixels"][0] > 20000 and info["pixels"][2] < 40
    checks["negative_a_moved_one_shows"] = info["pixels"][3] > info["pixels"][2] + 60
    scene.render.engine = engine

    view, render = looks()
    checks["only_at_its_instance"] = ids["BoxD"].name not in view and ids["BoxD"].name not in render and \
        obj("OfD").name in view and obj("OfD").name in render
    checks["the_hidden_box"] = ids["Unseen"].name not in view and ids["Unseen"].name not in render
    before = {o.name: o.matrix_world.translation.copy() for o in bpy.data.objects}
    obj("Stage").location.z += 0.5
    bpy.context.view_layer.update()
    went = {n for n, p in before.items() if (bpy.data.objects[n].matrix_world.translation - p - Vector((0, 0, 0.5))).length < 1e-5}
    stayed = {n for n, p in before.items() if (bpy.data.objects[n].matrix_world.translation - p).length < 1e-6}
    inside = {o.name for o in (obj("Stage"), obj("Inner"), ids["BoxA"], ids["BoxB"], ids["BoxC"], obj("Shot"), lamp, obj("OfB"))}
    checks["a_group_takes_its_members_along"] = inside <= went and went | stayed == set(before) and \
        not went & {obj("OfA").name, obj("OfStage").name, ids["Genesis9"].name}

    _importer, r = fresh("pkg-one")
    ids = {o["dbb_name"]: o for o in bpy.data.objects if "dbb_name" in o and o.type == "MESH"}
    info["alone"] = [sorted(ids), sorted(r["groups"]), sorted(r["instances"]), len(r["cameras"]), len(r["lights"])]
    checks["a_group_alone"] = info["alone"] == [["BoxA", "BoxB", "BoxC"], ["Inner", "Stage"], ["OfB"], 1, 1] and \
        max(max_error(evaluated_vertices(o), boxes[k]) for k, o in ids.items()) < TOL_CM
    bpy.utils.unregister_class(Looker)
    _ext.finish(args, checks, info)


main()
