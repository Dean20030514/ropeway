# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 98 on generated data (spec/FORMAT.md "Groups and instances").

- groups (turned, unequally scaled, one in the other) are empties: every vertex of their members is where the package
  puts it, skewed ones too, and moving a group's empty moves what is in it, lights, cameras and instances included;
- an instance of a prop, of props below one another, of a group and one with many items: linked copies whose every vertex
  is at `world * inverse(target) * node * shift`, with the originals' meshes and none of an import's marks; a target that was not
  selected is shown at its instances only; `single` leaves out what is below; hidden things are hidden there too;
- an instance of a figure shows it with its pose, clothing and what it holds, also after the pose changes, not what is
  hidden; alone with `single`; a pose update still finds the figure, and new clothing is worn at the instance too;
- a skewed instance on a bone is where Daz has it, a copy, a figure and one with items; one on nothing cannot be: its
  warning is the only one (root plan item 145);
- a figure in a group goes back to Daz Studio with the same channels wherever its group is;
- moves: a member's keys and those below an instance's target play, the target's own do not;
- import_daz_package names a group and an instance once each, not the objects that draw it;
- the time 1000 items take is printed.

Run: cargo xtask blender-run --version all tests/blender/test_groups_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import json
import math
import os
import sys
import tempfile
import time
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from _looks import Looker, looks  # noqa: E402
from dbb_format import axes, package  # noqa: E402

TOL_CM = 1e-3  # single precision, 3 m from the origin
UNIT = [[float(i == j) for j in range(4)] for i in range(4)]


def times(*matrices):
    out = UNIT
    for m in matrices:
        out = [[sum(out[i][k] * m[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    return out


def inverse(m):
    return [list(row) for row in Matrix(m).inverted()]


def at(x=0.0, y=0.0, z=0.0, turn=0.0, axis=1, scale=(1.0, 1.0, 1.0)):
    c, s, m = math.cos(math.radians(turn)), math.sin(math.radians(turn)), [list(row) for row in UNIT]
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m[i][i] = m[j][j] = c
    m[i][j], m[j][i] = -s, s
    place = times(m, [[scale[k] * float(k == n) if k < 3 else float(n == 3) for n in range(4)] for k in range(4)])
    for k, v in enumerate((x, y, z)):
        place[k][3] = v
    return place


def moved(m, points):
    return [[sum(m[i][j] * p[j] for j in range(3)) + m[i][3] for i in range(3)] for p in points]


def shown_by(empty):
    """original object's name -> its vertices (Daz cm), or its place when it is no mesh, as the collection instance
    `empty` shows it."""
    bpy.context.view_layer.update()
    out = {}
    for i in bpy.context.evaluated_depsgraph_get().object_instances:
        if i.is_instance and i.parent and i.parent.original == empty and i.show_self and i.object.type != "ARMATURE":
            at_ = [v.co for v in i.object.data.vertices] if i.object.type == "MESH" else [Vector()]
            out[i.object.name] = [axes.point_to_daz(tuple(i.matrix_world @ p)) for p in at_]
    return out


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-groups-")
    n = [0]
    bpy.utils.register_class(Looker)

    def write(objs):
        n[0] += 1
        folder = os.path.join(tmp, f"p{n[0]}")
        package.write_package(folder, *objs)
        if any(o.get("strands") for o in objs[1].values()):
            synth.write_cube_hair(folder, objs[1])
        return folder

    def fresh(objs, **options):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        return importer, importer.import_package(write(objs), bpy.context, **options)

    def obj(report, rid):
        for kind in ("objects", "groups", "instances", "cameras"):
            if rid in report[kind]:
                return bpy.data.objects[report[kind][rid]["object"]]
        return bpy.data.objects[report["lights"][rid]["objects"][0]]

    def off(o, points):
        return max_error(evaluated_vertices(o), points)

    def prop(objs, rid, world, **fields):
        rec = copy.deepcopy(hat)
        rec.update(id=rid, name=rid, label=rid, parent=None, world_matrix=world, **fields)
        objs[1][rid] = rec
        objs[0]["objects"].append({"id": rid, "type": "prop", "file": f"objects/{rid}.json", "label": rid})
        return rec

    def group(objs, rid, world, members, **fields):
        objs[0].setdefault("groups", []).append({"id": rid, "name": rid, "label": rid, "world_matrix": world,
                                                 "members": members, **fields})

    def instance(objs, rid, world, target, **fields):
        objs[0].setdefault("instances", []).append({"id": rid, "name": rid, "label": rid, "parent": None,
                                                    "world_matrix": world, "target": target,
                                                    "single": False, **fields})

    manifest, objects = synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package()))
    hat = objects.pop("Hat")
    points = hat["mesh"]["vertices"]
    manifest["objects"] = [e for e in manifest["objects"] if e["id"] != "Hat"]
    figure_alone = (manifest, objects)

    # ---- props, groups and copies
    objs = copy.deepcopy(figure_alone)
    g_set = at(30, 5, -20, 35, 1, (2.0, 1.0, 0.5))
    g_in = times(g_set, at(10, 0, 0, 50, 0, (1.0, 1.5, 1.0)))
    w = {"A": times(g_set, at(5, 2, 1, 40, 2)), "B": times(g_in, at(-7, 0, 3, 25, 0)), "D": at(-90, 0, 0, 10),
         "E": at(45, 0, 4, 25)}  # E: turned in Daz's world, so skewed in its unequally scaled group
    w["C"] = times(w["B"], at(0, 12, 0, 60, 2))
    prop(objs, "A", w["A"])
    prop(objs, "B", w["B"], hidden_render=True)
    prop(objs, "C", w["C"])["parent"] = "B"
    w["F"] = at(40, 20, -30, -50)
    prop(objs, "F", w["F"])["parent"] = "A"  # skewed on what it hangs on
    prop(objs, "D", w["D"], instanced_only=True)
    prop(objs, "E", w["E"])
    group(objs, "Set", g_set, ["A", "E", "Inner", "Bulb", "Shot", "InSet"])
    group(objs, "Inner", g_in, ["B"])
    places = {"OfA": at(100, 0, 0, 20, 0, (1.5, 1.5, 1.5)), "OfSet": at(-60, 40, 0, 70, 2), "InSet": times(g_set, at(0, 0, 9, 15)),
              "Only": at(0, 0, 150, 30), "OnB": at(12, -40, 0, 33, 2), "Alone": at(0, 80, 0), "Many": at(200, 0, 0, 30, 1, (0.5, 0.5, 0.5)), "Off": at(-30, 90, 40, 65)}
    items = [times(places["Many"], at(3 * k, 0, 0, k)) for k in range(100)]
    instance(objs, "OfA", places["OfA"], "A")
    instance(objs, "OfSet", places["OfSet"], "Set")
    instance(objs, "InSet", places["InSet"], "C", hidden_viewport=True, hidden_render=True)
    instance(objs, "Only", places["Only"], "D")
    instance(objs, "Alone", places["Alone"], "B", single=True)
    instance(objs, "OnB", places["OnB"], "D", parent="B")
    instance(objs, "Off", places["Off"], "Set", shift=[3.0, -8.0, 5.0])
    instance(objs, "Many", places["Many"], "B", items=[
        {"label": f"Item {k}", "world_matrix": m, **({"shift": [1.0, 2.0, 0.0]} if k % 2 else {})}
        for k, m in enumerate(items)])
    # the points of what is not only turned and moved: Daz Studio draws them all shifted alike
    shifts = {"Off": at(3, -8, 5)}
    items = [(m, at(1, 2, 0) if k % 2 else UNIT) for k, m in enumerate(items)]
    importer, r = fresh(objs, subdivision=False)
    info["warnings"] = r["warnings"]
    checks["members_in_place"] = max(off(obj(r, k), moved(w[k], points)) for k in "ABCEF") < TOL_CM
    many = obj(r, "Many")
    drawn = {}  # the copies' errors by instance
    for rid, target, nodes in (("OfA", "A", "AF"), ("OfSet", None, "ABCEF"), ("InSet", "C", "C"), ("Only", "D", "D"), ("Alone", "B", "B"),
                               ("OnB", "D", "D"), ("Off", None, "ABCEF")):
        top = obj(r, rid)
        tree = {o.name.split(".")[0]: o for o in [top, *top.children_recursive] if o.type == "MESH"}
        move = times(places[rid], inverse(w[target] if target else g_set))
        found = {k: tree.get(k) or top for k in nodes}
        drawn[rid] = [len(tree) == len(nodes), max(
            off(found[k], moved(times(move, w[k], shifts.get(rid, UNIT)), points)) for k in nodes)]
    item_objs = sorted(many.children, key=lambda o: int(o.name.split()[1].split(".")[0]))
    drawn["Many"] = [len(item_objs) == 100 and all(len(o.children) == 1 for o in item_objs), max(
        max(off(o, moved(times(m, s), points)),
            off(o.children[0], moved(times(m, inverse(w["B"]), w["C"], s), points))) for o, (m, s) in zip(item_objs, items))]
    info["drawn"] = drawn
    checks["copies_in_place"] = all(ok and e < TOL_CM for ok, e in drawn.values())
    copies = [o for o in bpy.data.objects if "dbb_instance_of" in o]
    props, clothing = (importlib.import_module(f"{_ext.MODULE}.{m}") for m in ("props", "clothing"))
    daz = importlib.import_module(_ext.MODULE + ".daz")
    transfer = importlib.import_module(_ext.MODULE + ".ai.transfer")
    copy_ = obj(r, "OfA")  # a copy came from Daz as what it is a copy of did: it never goes back as made in Blender

    def refused(call):
        try:
            call()
        except Exception as e:
            return str(e)
        return None
    info["a_copy_sent"] = [props.can_go(copy_), daz._is_own_mesh(copy_),
                           refused(lambda: clothing.plan_clothing(bpy.context, copy_, None, tmp, tmp)),
                           refused(lambda: transfer.prop_objects(bpy.context.scene, [copy_.name]))]
    checks["a_copy_is_not_made_in_blender"] = info["a_copy_sent"][:2] == [False, False] and \
        all(m and "came from Daz" in m for m in info["a_copy_sent"][2:])
    checks["linked_and_unmarked"] = obj(r, "OfA").data == obj(r, "A").data and len(copies) == 2 + 7 + 7 + 1 + 1 + 1 + 1 + 201 and \
        all(k == "dbb_instance_of" for o in copies for k in o.keys() if k.startswith("dbb_"))
    view, render = looks()
    checks["only_at_its_instances"] = "D" not in view and "D" not in render and "Only" in view and "Only" in render
    checks["hidden_at_the_instances_too"] = "InSet" not in view and "InSet" not in render and "Alone" in view and \
        "Alone" not in render and not any(k.startswith("Item") for k in render) and "Item 7" in view
    checks["said"] = [importer.what_imported(r).split(" with ", 1)[1], [x for x in r["warnings"] if "idden" in x]] == [
        "2 groups, 1 instances of A, 2 instances of Set, 1 instances of C, instances of 2 others",
        ["1 hidden, as in Daz Studio: InSet", "1 hidden in renders, as in Daz Studio: B"]]
    info["said"] = importer.what_imported(r)
    empty = obj(r, "Set")
    inside = [obj(r, k) for k in ("A", "B", "C", "E", "InSet", "OnB", "Bulb", "Shot")]
    outside = [obj(r, k) for k in ("OfA", "Many", "Key")]
    before = {o: o.matrix_world.copy() for o in inside + outside}
    empty.location.x += 1.0
    bpy.context.view_layer.update()
    gone = {o.name: (o.matrix_world.translation - before[o].translation - Vector((1.0, 0.0, 0.0))).length for o in inside}
    info["moved_with_the_group"] = gone
    checks["a_group_moves_what_is_in_it"] = max(gone.values()) < 1e-5 and \
        all((o.matrix_world.translation - before[o].translation).length < 1e-6 for o in outside)

    # ---- a figure: a collection instance
    objs = copy.deepcopy(synth.cube_posed_package(9))
    held = prop(objs, "Held", times(at(20, 10, 0, scale=(1.5, 1.0, 1.0)), at(turn=40, axis=2)))  # skewed too
    held["parent"], held["parent_bone"] = "CubeFigure", "upper"
    objs[1]["Hat"].update(hidden_viewport=True, hidden_render=True)
    fw = objs[1]["CubeFigure"]["world_matrix"]
    cast = at(0, 0, 60, 20)
    group(objs, "Cast", cast, ["CubeFigure", "CubeShirt"])
    fi = {"Twin": at(150, 0, 30, 80, 1, (1.2, 1.2, 1.2)), "Off": at(0, 200, 0, 45), "Body": at(-150, 0, 0), "OnBone": at(30, 20, 0, 40, 2)}
    instance(objs, "Twin", fi["Twin"], "CubeFigure")
    instance(objs, "Body", fi["Body"], "CubeFigure", single=True)
    instance(objs, "Off", fi["Off"], "CubeFigure", single=True, shift=[0.0, 6.0, 1.0])
    instance(objs, "OnBone", fi["OnBone"], "Held", parent="CubeFigure", parent_bone="upper")
    on_the_bone = {"parent": "CubeFigure", "parent_bone": "upper"}
    for k, rid in enumerate(("SkewCopy", "SkewFigure", "SkewItems", "Leaning")):
        fi[rid] = times(at(30, 20 * k, 40, scale=(1.5, 1.0, 1.0)), at(turn=40, axis=2))
    leaves = [times(fi["SkewItems"], at(7 * k, 0, 0, 10 * k)) for k in range(2)]
    instance(objs, "SkewCopy", fi["SkewCopy"], "Held", **on_the_bone)
    instance(objs, "SkewFigure", fi["SkewFigure"], "CubeFigure", **{**on_the_bone, "single": True})
    instance(objs, "SkewItems", fi["SkewItems"], "Held", **on_the_bone, items=[
        {"label": f"Leaf {k}", "world_matrix": m} for k, m in enumerate(leaves)])
    instance(objs, "Leaning", fi["Leaning"], "CubeFigure", single=True)
    importer, r = fresh(objs, subdivision=False)
    info["figure_warnings"] = r["warnings"]
    originals = [obj(r, k) for k in ("CubeFigure", "CubeShirt", "Held")]

    def figure_off(rid, objs_):
        got, move = shown_by(obj(r, rid)), times(fi[rid], inverse(fw))
        if set(got) != {o.name for o in objs_}:
            return sorted(got)
        return max(max_error(got[o.name], moved(move, evaluated_vertices(o))) for o in objs_)

    info["figure"] = [figure_off("Twin", originals), figure_off("Body", originals[:1])]
    fi["Off"] = times(fi["Off"], at(0, 6, 1))
    info["figure"].append(figure_off("Off", originals[:1]))
    checks["a_figure_with_what_it_wears_and_holds"] = max(info["figure"]) < TOL_CM
    on_bone = obj(r, "OnBone")
    info["on_the_bone"] = off(on_bone, moved(fi["OnBone"], points))
    checks["an_instance_on_a_bone"] = info["on_the_bone"] < TOL_CM and on_bone.parent_bone == "upper"
    hanging = sorted(obj(r, "SkewItems").children, key=lambda o: o.name)
    info["skewed_on_the_bone"] = [off(obj(r, "SkewCopy"), moved(fi["SkewCopy"], points)), figure_off("SkewFigure", originals[:1]),
                                  *(off(o, moved(m, points)) for o, m in zip(hanging, leaves))]
    checks["skewed_instances_on_a_bone"] = len(hanging) == 2 and max(info["skewed_on_the_bone"]) < TOL_CM and all(
        obj(r, rid).parent_bone == "upper" for rid in ("SkewCopy", "SkewFigure", "SkewItems"))
    checks["a_skew_that_is_lost_is_said"] = [w for w in r["warnings"] if "skewed" in w] == [
        "Leaning: skewed in Daz Studio, not in Blender"]
    twin = obj(r, "Twin")

    def hung(report, rids):  # how they hang on what holds them, whatever the figure does now
        return {rid: (o.parent.name, o.parent_type, o.parent_bone, o.matrix_parent_inverse @ o.matrix_basis)
                for rid, o in ((rid, obj(report, rid)) for rid in rids)}

    def apart(a, b):
        return max(9.0 if a[k][:3] != b[k][:3] else max(abs(x - y) for p, q in zip(a[k][3], b[k][3]) for x, y in zip(p, q))
                   for k in a)
    want = axes.point_to_blender([fi["Twin"][i][3] for i in range(3)])
    checks["the_empty_is_where_the_instance_is"] = (twin.matrix_world.translation - Vector(want)).length < 1e-5
    view, render = looks()
    hat_name = r["objects"]["Hat"]["object"]
    checks["hidden_hat_at_neither"] = hat_name not in view and hat_name not in render and \
        hat_name not in shown_by(twin) and originals[0].name in view
    obj(r, "Hat").hide_viewport = False
    checks["shown_again_at_both"] = hat_name in shown_by(twin) and hat_name in looks()[0]

    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    arm = bpy.data.objects[r["armatures"]["CubeFigure"]]
    channels = exporter.figure_matrix(bpy.context, arm)
    want = times(inverse(cast), fw)
    checks["channels_relative_to_the_group"] = max(abs(channels[i][j] - want[i][j]) for i in range(3) for j in range(4)) < TOL_CM
    obj(r, "Cast").location.y += 0.7
    bpy.context.view_layer.update()
    again = exporter.figure_matrix(bpy.context, arm)
    checks["clothing_stays_on_its_figure"] = originals[1].parent == arm and obj(r, "Hat").parent == arm
    checks["they_stay_when_it_moves"] = max(abs(channels[i][j] - again[i][j]) for i in range(3) for j in range(4)) < TOL_CM
    obj(r, "Cast").location.y -= 0.7

    before = evaluated_vertices(originals[0])
    u = importer.import_package(write(synth.pose_update_package(*synth.cube_posed_package(4))), bpy.context)
    info["pose_update"] = [u["warnings"], max_error(before, evaluated_vertices(originals[0]))]
    checks["the_pose_is_the_figures"] = info["pose_update"][1] > 1.0 and \
        max_error(shown_by(twin)[originals[1].name], moved(times(fi["Twin"], inverse(fw)), evaluated_vertices(originals[1]))) < TOL_CM
    u = importer.import_package(write(synth.cube_shirt_alone_package()), bpy.context)
    new = u["objects"]["CubeShirt"]["object"]
    checks["new_clothing_at_the_instance"] = u["objects"]["CubeShirt"]["attached_to"]["figure"] == originals[0].name and \
        new in shown_by(twin)

    # a figure that was not selected: at its instance only, posed
    objs = copy.deepcopy(synth.cube_posed_package(9))
    for rec in objs[1].values():
        rec["instanced_only"] = True
    instance(objs, "Twin", fi["Twin"], "CubeFigure")
    importer, r = fresh(objs, subdivision=False)
    plain = importer.import_package(write(synth.cube_posed_package(9)), bpy.context, subdivision=False)
    got = shown_by(obj(r, "Twin"))
    seen = [i.object.name for i in bpy.context.evaluated_depsgraph_get().object_instances if not i.is_instance]
    body = r["objects"]["CubeFigure"]["object"]
    checks["in_a_render_too"] = body in looks()[1]
    checks["a_figure_at_its_instance_only"] = r["objects"]["CubeFigure"]["object"] not in seen and max(
        max_error(got[r["objects"][k]["object"]], moved(times(fi["Twin"], inverse(fw)), evaluated_vertices(obj(plain, k))))
        for k in ("CubeFigure", "CubeShirt", "Hat")) < TOL_CM

    objs[0]["instances"][0]["hidden_render"] = True
    importer, r = fresh(objs, subdivision=False)
    checks["a_hidden_instance_of_a_figure"] = [r["objects"]["CubeFigure"]["object"] in seen for seen in looks()] == [True, False]
    before = shown_by(obj(r, "Twin"))[body]
    u = importer.import_package(write(synth.pose_update_package(*synth.cube_posed_package(4))), bpy.context)
    info["pose_update_unseen"] = [u["warnings"], max_error(before, shown_by(obj(r, "Twin"))[body])]
    checks["posed_while_not_selected"] = not u["warnings"] and info["pose_update_unseen"][1] > 1.0

    # what an instance hangs on may not stand as it did in Daz Studio: at rest (Apply Daz Pose off), or at another frame
    # (Use Daz Frame Rate off). It hangs there as it did in Daz all the same.
    for name, make, options in (("at_rest", lambda: synth.cube_posed_package(9, shirt=True), {"apply_daz_pose": False}),
                                ("another_frame_rate", lambda: synth.cube_figure_package(sliders=True, animated=True, shirt=True),
                                 {"set_timeline": False})):
        objs = copy.deepcopy(make())
        held = prop(objs, "Held", at(20, 10, 0, 40, 2))
        held["parent"], held["parent_bone"] = "CubeFigure", "upper"
        prop(objs, "Loose", at(50, 0, 0))
        instance(objs, "OnBone", at(30, 20, 0, 40, 2), "Loose", parent="CubeFigure", parent_bone="upper")
        instance(objs, "OnHeld", at(35, 20, 0, 10, 2), "Loose", parent="Held")
        instance(objs, "FigureOnBone", at(0, 60, 0, 10, 2), "CubeShirt", parent="CubeFigure", parent_bone="upper")
        rids = ("OnBone", "OnHeld", "FigureOnBone")
        want = hung(fresh(objs, subdivision=False)[1], rids)
        folder = write(objs)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        bpy.context.scene.render.fps = 10
        bpy.context.scene.frame_set(4)
        got = hung(importer.import_package(folder, bpy.context, subdivision=False, **options), rids)
        info["hung_" + name] = apart(want, got)
        checks["they_hang_as_in_daz_" + name] = info["hung_" + name] < 1e-5

    # a group in the hand: what is in it hangs on the bone, so it would be an empty with nothing on it
    objs = copy.deepcopy(synth.cube_figure_package())
    for rid in ("Sword", "Shield", "Cup"):
        prop(objs, rid, at(20, 10, 0))["parent"] = "CubeFigure"
    prop(objs, "Rock", at(50, 0, 0))
    instance(objs, "Rock2", at(60, 0, 0), "Rock")
    group(objs, "InHand", at(20, 10, 0), ["Sword"])
    group(objs, "AroundIt", at(20, 10, 0), ["InHand", "Shield"])
    group(objs, "Shown", at(20, 10, 0), ["Cup"])  # an instance shows it
    instance(objs, "Shown2", at(90, 10, 0), "Shown")
    group(objs, "Loose", at(), ["Rock2"])
    group(objs, "Outer", at(), ["Loose"])
    r = fresh(objs)[1]
    info["groups_made"] = sorted(r["groups"]), sorted(o.name for o in bpy.data.objects if o.type == "EMPTY")
    checks["no_empty_for_a_group_in_the_hand"] = info["groups_made"][0] == ["Loose", "Outer", "Shown"] and \
        not {"InHand", "AroundIt"} & set(info["groups_made"][1]) and obj(r, "Sword").parent is not None

    # geograft, shell and strands go along; the geograft's own object, drawn as part of the body, does not show
    objs = copy.deepcopy(synth.cube_figure_package(graft=True, shell=True, hair=True))
    instance(objs, "Twin", at(100, 0, 0), "CubeFigure")
    importer, r = fresh(objs, subdivision=False)
    got = shown_by(obj(r, "Twin"))
    body = obj(r, "CubeFigure")
    parts = {rid: r["objects"][rid]["object"] for rid in objs[1]}
    info["parts"] = [parts, {k: len(v) for k, v in got.items()}]
    checks["all_its_parts"] = set(got) == set(parts.values()) - {parts["CubeCap"]} and \
        max_error(got[body.name], moved(at(100, 0, 0), evaluated_vertices(body))) < TOL_CM

    # ---- moves
    objs = copy.deepcopy(synth.cube_figure_package(sliders=True, animated=True))
    objs[1]["Hat"].update(parent=None)
    hw = objs[1]["Hat"]["world_matrix"]
    prop(objs, "Ring", times(hw, at(9, 0, 0)))["parent"] = "Hat"
    group(objs, "Set", g_set, ["Hat"])
    instance(objs, "OfHat", at(100, 0, 0), "Hat")
    instance(objs, "OfSet", at(200, 0, 0), "Set")
    importer, r = fresh(objs, subdivision=False)
    scene = bpy.context.scene

    def worlds():
        bpy.context.view_layer.update()
        in_set = next(o for o in obj(r, "OfSet").children if o.name.startswith(obj(r, "Hat").name))
        return [o.matrix_world.copy() for o in (obj(r, "Hat"), obj(r, "OfHat"), in_set)]

    scene.frame_set(scene.frame_start)
    first = worlds()
    scene.frame_set(scene.frame_end)
    last = worlds()
    moves = [max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(4)) for a, b in zip(first, last)]
    want = times(at(200, 0, 0), inverse(g_set), axes.matrix_to_daz([list(row) for row in last[0]]))
    got = axes.matrix_to_daz([list(row) for row in last[2]])
    info["moves"] = moves
    checks["only_what_is_below_the_target_moves"] = moves[0] > 0.01 and moves[1] == 0.0 and moves[2] > 0.01 and \
        max(abs(want[i][j] - got[i][j]) for i in range(3) for j in range(4)) < TOL_CM

    # ---- the AI tool's result: one row for each (rule B13)
    objs = (copy.deepcopy(manifest), {})
    objs[0].update(objects=[], cameras=[], lights=[])
    prop(objs, "Chair", at())
    group(objs, "Set", at(), ["Chair"])
    instance(objs, "Row", at(), "Set", items=[{"label": f"Item {k}", "world_matrix": at(k)} for k in range(60)])
    instance(objs, "One", at(9), "Chair")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    said = json.loads(transfer.import_daz_package(SimpleNamespace(arguments={"manifest": write(objs)}))[0]["text"])
    info["tool"] = [[(o["name"], o.get("package_id"), o.get("instance_of")) for o in said["objects"]], said["instances"]]
    checks["the_tools_result"] = info["tool"] == [
        [("Chair", "Chair", None), ("One", "One", "Chair"), ("Row", "Row", "Set"), ("Set", "Set", None)], 61] and \
        said["objects_total"] == 4

    # ---- how long many take
    for count in (1000,) + ((10000,) if args.get("many") else ()):
        objs = (copy.deepcopy(manifest), {})
        objs[0].update(objects=[], cameras=[], lights=[])
        prop(objs, "Stone", at())
        instance(objs, "Field", at(), "Stone", items=[
            {"label": f"Stone {k}", "world_matrix": at(k % 100 * 20, 0, k // 100 * 20, k)} for k in range(count)])
        t = time.monotonic()
        _importer, r = fresh(objs)
        info[f"seconds_{count}"] = [round(time.monotonic() - t, 2), r["timings"]["instances"]]
    checks["a_thousand_in_seconds"] = info["seconds_1000"][1] < 10 and len(obj(r, "Field").children) == count

    bpy.utils.unregister_class(Looker)
    _ext.finish(args, checks, info)


main()
