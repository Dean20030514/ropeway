# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 132 on generated data: what goes to Daz Studio is what Blender shows.

- Rest Position: the pose is sent as it is in Pose Position, a camera that hangs on the figure where that pose has it, and
  the armature and its Rigify rig are back at Rest Position after it;
- shape keys: with a vertex group, with one that is not there, relative to another key: what a key adds to the evaluated
  mesh at 1 is what its morph moves, point by point; a muted key and one at 0 go with 0, which is said;
- the figure moved as a whole: a pose alone takes it along once, with a sentence; a package Daz does not get takes that
  back; where Daz sends it next and the scale its shape gives do not count; one size in every direction is Daz's Scale,
  another one along an axis that axis's (plan item 153);
- what is not sent is named: Daz's own morphs with another value; a sculpt on the Basis of a geograft goes with the body;
- with the shirt active the pose and the package are the figure's;
- a morph keeps the slider group the user chose when it is sent again without one;
- a floor in the shape of an L, an arrowhead: the outline and the area Blender draws, not a fan's;
- cameras: one from Daz keeps its name and is no one's, a copy of it and one made here have an owner, each its own.

Run: cargo xtask blender-run --version all tests/blender/test_send_as_shown_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import json
import math
import os
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices  # noqa: E402
from dbb_format import dson, package  # noqa: E402

TOL_CM = 2e-5
RED_CM = 0.5
FIGURE = "name://@selection:?"


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


class Scene:
    """A fresh Blender with the package `made` in it."""

    def __init__(self, tmp, name, made, figure="CubeFigure"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.exporter, self.sent = module("exporter"), module("sent")
        self.tmp, self.name, self.runs = tmp, name, 0
        self.content = os.path.join(tmp, name + " content")
        os.makedirs(self.content)
        self.report = self.take(made)
        self.mesh = bpy.data.objects[self.report["objects"][figure]["object"]]
        self.arm = bpy.data.objects[self.report["armatures"][figure]]

    def take(self, made):
        self.runs += 1
        folder = os.path.join(self.tmp, f"{self.name} {self.runs}")
        package.write_package(folder, *made)
        return self.importer.import_package(folder, bpy.context, set_camera=False)

    def send(self, obj=None, **options):
        self.runs += 1
        r = self.exporter.export_to_daz(bpy.context, obj or self.mesh, self.content,
                                        os.path.join(self.tmp, f"{self.name} {self.runs}"), **options)
        return r, package.read_package(r["package"], strict=True).manifest


def values(asset):
    """URL -> value of the preset `asset`"""
    return {a["url"]: a["keys"][0][1] for a in dson.read_dson(asset["path"])["scene"]["animations"]}


def camera(name, parent=None):
    obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (0.3, -4.0, 1.0)
    if parent is not None:
        obj.parent, obj.parent_type, obj.parent_bone = parent, "BONE", "upper"
    return obj


def rest_position(tmp, checks, info):
    s = Scene(tmp, "rest", synth.cube_figure_package(sliders=True))
    s.arm.pose.bones["upper"].rotation_euler.x += math.radians(25.0)
    on_bone = camera("OnBone", s.arm)
    r, m = s.send(cameras=[on_bone])
    want, at = values(r["assets"][0]), m["cameras"][0]["world_matrix"]
    s.arm.data.pose_position = "REST"
    r, m = s.send(cameras=[on_bone])
    got = values(r["assets"][0])
    info["rest_position"] = max(abs(got[u] - v) for u, v in want.items())
    checks["at_rest_position_the_pose_goes"] = got.keys() == want.keys() and info["rest_position"] < 1e-4
    checks["and_the_camera_where_the_pose_has_it"] = max(
        abs(a - b) for x, y in zip(at, m["cameras"][0]["world_matrix"]) for a, b in zip(x, y)) < 1e-3
    checks["it_is_a_pose"] = max(abs(v) for u, v in want.items() if "rotation" in u) > 5.0
    checks["and_rest_position_is_back"] = s.arm.data.pose_position == "REST"

    s = Scene(tmp, "rigify", synth.person_package(shirt=False), "StickPerson")
    addon_utils.enable("rigify", default_set=True)
    rig = bpy.data.objects[module("rigify_rig").add_rigify(bpy.context, s.arm)["rig"]]
    rig.pose.bones["chest"].rotation_mode = "XYZ"
    rig.pose.bones["chest"].rotation_euler.x = math.radians(20.0)
    want = values(s.send(rig)[0]["assets"][0])
    for data in (rig.data, s.arm.data):
        data.pose_position = "REST"
        got = values(s.send(rig)[0]["assets"][0])
        off = max(abs(got[u] - v) for u, v in want.items())
        checks[f"rigify_too_{data.name}"] = off < 1e-3 and data.pose_position == "REST"
        data.pose_position = "POSE"


def only(mesh, name=None):
    for kb in mesh.data.shape_keys.key_blocks[1:]:
        kb.value = float(kb.name == name)
    bpy.context.view_layer.update()
    return evaluated_vertices(mesh)


def shape_keys(tmp, checks, info):
    s = Scene(tmp, "keys", synth.cube_figure_package())
    for pb in s.arm.pose.bones:
        pb.matrix_basis.identity()
    s.arm.matrix_world = Matrix.Identity(4)
    count = len(s.mesh.data.vertices)
    group = s.mesh.vertex_groups.new(name="Mask")
    for i in range(count):
        if i % 3:
            group.add([i], 0.25 * (i % 5), "REPLACE")

    def key(name, by, **values_):
        kb = s.mesh.shape_key_add(name=name, from_mix=False)
        for i, p in enumerate(kb.points):
            p.co = [a + b * (1 + i % 4) for a, b in zip(p.co, by)]
        for k, v in values_.items():
            setattr(kb, k, v)
        return kb

    first = key("First", (0.01, 0.0, 0.02))
    key("Masked", (0.0, 0.03, 0.01), vertex_group="Mask")
    key("No such group", (0.0, 0.01, 0.0), vertex_group="Gone")
    key("On top", (0.02, 0.01, 0.0), relative_key=first)
    names = ["First", "Masked", "No such group", "On top"]
    at_zero = only(s.mesh)
    want = {n: [[b - a for a, b in zip(p, q)] for p, q in zip(at_zero, only(s.mesh, n))] for n in names}
    key("Muted", (0.0, 0.0, 0.01), value=0.7).mute = True
    key("At zero", (0.0, 0.0, 0.02), value=0.0)
    r, m = s.send(shape_keys=[*names, "Muted", "At zero"], export_pose=False)
    worst, plain = {}, {}
    points = {kb.name: [tuple(p.co) for p in kb.points] for kb in s.mesh.data.shape_keys.key_blocks}
    for name, asset in zip(names, r["assets"]):
        moved = {d[0]: d[1:] for d in
                 dson.read_dson(asset["path"])["modifier_library"][0]["morph"]["deltas"]["values"]}
        worst[name] = max(abs(a - b) for i, w in enumerate(want[name]) for a, b in zip(w, moved.get(i, (0, 0, 0))))
        # as before this item: minus the reference key, whatever the group says
        base = points["First" if name == "On top" else "Basis"]
        plain[name] = max(abs(100.0 * (q[0] - p[0]) - w[0]) for p, q, w in zip(base, points[name], want[name]))
    info["shape_keys_cm"] = worst, plain
    checks["a_morph_moves_what_blender_shows"] = max(worst.values()) < TOL_CM
    by_name = {a["name"]: a["value"] for a in r["assets"]}
    checks["muted_and_zero_are_0"] = by_name["Muted"] == by_name["At_zero"] == 0.0
    checks["and_that_is_said"] = [any(w.startswith(f"Shape key '{n}' is {how}") for w in r["warnings"])
                                  for n, how in (("Muted", "muted"), ("At zero", "at 0"))] == [True, True]
    checks["not_of_the_others"] = not any("'On top'" in w for w in r["warnings"])
    group.remove(range(count))  # the key is the same, its mask is not
    checks["another_mask_is_a_change"] = "Masked" not in s.exporter.unsent_keys(s.mesh) \
        and "First" not in s.exporter.unsent_keys(s.mesh)  # nothing left of Masked, First as sent
    group.add(range(count), 1.0, "REPLACE")
    checks["and_goes_again"] = s.exporter.unsent_keys(s.mesh) == ["Masked"]


def place(tmp, checks, info):
    made = synth.cube_figure_package(sliders=True)
    s = Scene(tmp, "place", made)

    def channels():
        r, m = s.send()
        a = next(a for a in r["assets"] if a["type"] == "pose")
        said = any("moved as a whole" in w for w in r["warnings"])
        return {u.removeprefix(FIGURE): v for u, v in values(a).items() if u.startswith(FIGURE)}, said, a.get("in_world")

    checks["not_moved_not_sent"] = channels() == ({}, False, None)
    before = s.exporter.figure_matrix(bpy.context, s.arm)
    s.arm.location.x += 2.0
    marks = s.sent.marks(bpy.data.objects)
    got, said, world = channels()
    info["moved"] = got
    checks["moved_goes_along"] = said and world is True and got.keys() >= {f"translation/{a}/value" for a in "xyz"}
    checks["by_two_metres"] = abs(got.get("translation/x/value", 0.0) - (before[0][3] + 200.0)
                                  - (channels_offset(s, got, before))) < 1e-2
    noted = s.sent.marks(bpy.data.objects)
    checks["once"] = channels() == ({}, False, None)
    s.sent.take_back(bpy.data.objects, marks, noted)
    checks["again_when_daz_did_not_get_it"] = channels()[0].keys() == got.keys()
    r, m = s.send(animation=True, frame_start=1, frame_end=3)
    checks["standing_still_over_an_animation"] = r["animation"]["figure"] is False
    s.arm.location.y += 1.0
    r, m = s.send(animation=True, frame_start=1, frame_end=3)
    checks["moved_before_an_animation"] = r["animation"]["figure"] is True
    # what Daz sends moves it back: that is where Daz has it
    s.arm.location.x += 1.0
    was = s.arm[s.sent.PLACE]
    s.take(synth.pose_update_package(*synth.cube_posed_package(9)))
    checks["where_daz_sends_it_next"] = s.arm[s.sent.PLACE] != was and channels() == ({}, False, None)
    # its size: Daz's Scale is one number, the three axes stay at 100 % (plan item 153)
    s = Scene(tmp, "sized", made)
    size = s.exporter.figure_matrix(bpy.context, s.arm)
    size = math.sqrt(sum(size[i][0] ** 2 for i in range(3)))
    s.arm.scale = s.arm.scale * 1.5
    got = channels()[0]
    info["sized"] = [got.get(f"scale/{a}/value") for a in ("general", "x", "y", "z")]
    checks["one_size_is_dazs_scale"] = abs(info["sized"][0] - 1.5 * size) < 1e-6 and info["sized"][1:] == [1.0] * 3
    s.arm.scale.z *= 1.2
    got = channels()[0]
    info["taller"] = [got.get(f"scale/{a}/value") for a in ("general", "x", "y", "z")]
    checks["along_an_axis_is_that_axis"] = info["taller"][0] == 1.0 and max(
        abs(v - 1.5 * size * k) for v, k in zip(info["taller"][1:], (1.0, 1.2, 1.0))) < 1e-6
    # its scale from the shape is no move
    s = Scene(tmp, "scaled", made)
    s.arm.scale = s.arm.scale * 1.5
    noted = s.sent.scales(s.arm)
    s.sent.put_scales(s.arm, [v * 1.5 for v in noted["figure"]], noted["bones"])
    bpy.context.view_layer.update()
    checks["a_shapes_scale_is_no_move"] = not s.importer.moved_in_blender(bpy.context, s.arm)
    s.arm.scale = s.arm.scale * 1.5
    bpy.context.view_layer.update()
    checks["a_scale_of_the_users_is"] = s.importer.moved_in_blender(bpy.context, s.arm)
    del s.arm[s.sent.PLACE]
    checks["unknown_is_no_move"] = not s.importer.moved_in_blender(bpy.context, s.arm)


def channels_offset(s, got, before):
    """How far the figure node's channels are from its place in the world before the move: its centre is not 0."""
    from dbb_format import pose
    was = pose.channels_from_world(s.exporter._node_skeleton(s.arm), {"figure": before})["figure"]
    return was["translation"][0] - before[0][3]


def left_out(tmp, checks, info):
    s = Scene(tmp, "left", synth.cube_figure_package(graft=True))
    cap = bpy.data.objects[s.report["objects"]["CubeCap"]["object"]]
    r, _ = s.send()
    checks["nothing_changed_nothing_said"] = not any("own morphs" in w for w in r["warnings"])
    s.mesh.data.shape_keys.key_blocks["Stretch"].value += 0.25
    r, _ = s.send()
    info["left_out"] = r["warnings"]
    checks["daz_morph_with_another_value_is_named"] = any("own morphs" in w and "Stretch" in w for w in r["warnings"])
    cap.data.vertices[4].co.z += 0.05
    if cap.data.shape_keys:
        cap.data.shape_keys.reference_key.points[4].co.z += 0.05
    daz, prefs = module("daz"), bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = s.content
    name = daz.export_defaults(bpy.context, s.mesh, prefs)["basis_name"]
    checks["a_sculpt_on_the_grafts_basis_is_seen"] = name == "Sculpt"
    r, _ = s.send(basis_name=name or "Sculpt", export_pose=False)
    checks["and_goes"] = [(a["target_label"], a["name"]) for a in r["assets"]] == [(cap["dbb_label"], "Sculpt")]
    cap.shape_key_add(name="Dent", from_mix=False).points[4].co.z -= 0.02
    checks["a_key_of_the_graft_alone_can_go"] = s.exporter.unsent_keys(s.mesh) == ["Dent"] and \
        s.exporter.sendable_keys(s.mesh) == ["Sculpt", "Dent"]

    s = Scene(tmp, "shirt", synth.cube_figure_package(shirt=True))
    shirt = bpy.data.objects[s.report["objects"]["CubeShirt"]["object"]]
    r, _ = s.send(shirt)
    checks["with_the_shirt_active_the_figures_pose"] = [a["target_label"] for a in r["assets"]] == [s.mesh["dbb_label"]] \
        and f"/People/{s.mesh['dbb_label']}/Poses/" in r["assets"][0]["path"]
    checks["and_its_name"] = module("daz").export_defaults(bpy.context, shirt, None)["pose_name"] \
        == s.mesh["dbb_label"] + " pose"


def groups(tmp, checks, info):
    s = Scene(tmp, "groups", synth.cube_figure_package())
    s.mesh.shape_key_add(name="Dent", from_mix=False).points[3].co.z += 0.02

    def sent_into(**options):
        r, _ = s.send(shape_keys=["Dent"], export_pose=False, **options)
        return dson.read_dson(r["assets"][0]["path"])["modifier_library"][0]["group"]

    checks["a_group_of_ours_at_first"] = sent_into() == s.exporter.DEFAULT_GROUP
    checks["the_users_group"] = sent_into(group="/Mine/Dents") == "/Mine/Dents"
    checks["stays_when_none_is_given"] = sent_into() == "/Mine/Dents"


def floors(tmp, checks, info):
    _ext.install()
    props = module("props")
    shapes = {"L floor": ([(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)], 3.0),
              "Arrowhead": ([(0, 0), (2, -1), (0, 2), (-2, -1)], 4.0), "Square": ([(0, 0), (1, 0), (1, 1), (0, 1)], 1.0)}
    for at, (name, (corners, area)) in enumerate(shapes.items()):
        for turn in range(len(corners)):  # whichever corner comes first
            me = bpy.data.meshes.new(name)
            me.from_pydata([(x, y, 0.0) for x, y in corners[turn:] + corners[:turn]], [], [tuple(range(len(corners)))])
            obj = bpy.data.objects.new(f"{name} {turn}", me)
            bpy.context.scene.collection.objects.link(obj)
            bpy.context.view_layer.update()
            files = props.plan_props(bpy.context, [obj], "", os.path.join(tmp, f"floor {at} {turn}"))[0]
            geo = next(d for _p, d in files if isinstance(d, dict) and d.get("geometry_library"))["geometry_library"][0]
            points = [Vector(v) for v in geo["vertices"]["values"]]
            up = Vector((0.0, 1.0, 0.0))
            signed = []
            for poly in geo["polylist"]["values"]:
                c = [points[i] for i in poly[2:]]
                signed.append(sum(((c[i] - c[0]).cross(c[i + 1] - c[0]).dot(up) for i in range(1, len(c) - 1)), 0.0) / 2e4)
            info[f"{name} {turn}"] = signed
            # each piece faces up, so pieces that overlap or leave the outline would make the sum larger
            checks[f"{name}_{turn}"] = min(signed) > 0 and abs(sum(signed) - area) < 1e-5 and \
                (name != "Square" or len(signed) == 1)


def cameras(tmp, checks, info):
    manifest, objects = synth.cube_figure_package()
    manifest["cameras"] = [synth.camera("Cam", synth.look_at([0, 100, 400], [0, 100, 0]))]
    s = Scene(tmp, "cameras", (manifest, objects))
    cam = bpy.data.objects[s.report["cameras"]["Cam"]["object"]]
    copy = cam.copy()
    copy.data = cam.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    mine = camera("Cam mine")
    kept = cam.name
    records = module("cameras").camera_records

    def who(*objs):
        return [(r["name"], r.get("owner")) for r in records(bpy.context, objs)[0]]

    first = who(cam, copy, mine)
    info["cameras"] = first
    checks["daz_camera_by_its_name"] = first[0] == ("Cam", None)
    checks["a_copy_is_a_new_one"] = first[1][0] == copy.name != "Cam" and bool(first[1][1])
    checks["one_made_here_too"] = first[2][0] == "Cam mine" and first[2][1] not in (None, first[1][1])
    cam.name, copy.name = "Front", kept
    checks["also_under_other_names"] = [o for _n, o in who(cam, copy, mine)] == [None, first[1][1], first[2][1]] and \
        who(cam)[0][0] == "Cam"
    again = mine.copy()
    bpy.context.scene.collection.objects.link(again)
    checks["a_copy_of_mine_is_its_own"] = who(again)[0][1] not in (None, first[2][1]) and who(mine)[0][1] == first[2][1]


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for part in (rest_position, shape_keys, place, left_out, groups, floors, cameras):
            part(tmp, checks, info)
    json.dumps(info)
    _ext.finish(args, checks, info)


main()
