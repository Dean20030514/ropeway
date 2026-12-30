# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 96 on generated data (spec/FORMAT.md "Sculpts"): a shape key sent to Daz Studio stays the user's shape
key when the figure is sent back.

- names: two keys with Chinese names become two morphs with their names as labels, a Latin name stays as it is, and a key
  whose Daz name is another sent key's is refused;
- after the send, a pose update, a shape update and clothing on its own, all with the sculpt at 0 in the rest shape and
  in `sculpts`: the figure is found, the key keeps its deltas, is there once and takes the value Daz changed, not one
  Daz left alone; one the user moved too stays and is named; the clothing's projected morph follows the key, whose name
  is another. Negative control: the rest shape with the sculpt in it, as before this item, is refused;
- a figure that comes in with its sculpt: the key can be edited and sent again, one of Daz's own cannot;
- the Basis: what is sculpted there goes as a new shape key at 1; the mesh looks the same, its Basis is Daz's, other keys
  keep their deltas, and a pose update still fits; an export that fails leaves every coordinate as it was; the name
  offered is free in the scene and in the content directory; the one-click operator does all of it, and leaves the Basis
  alone when told to.

Run: cargo xtask blender-run --version all tests/blender/test_sculpts_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import json
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, files_under, max_error  # noqa: E402
from dbb_format import axes, package  # noqa: E402

TOL_CM = 1e-5
RED_CM = 0.1
BELLY, HIP = "肚子", "胯 2"
LIFT = {8: 0.03, 9: 0.01}  # vertex -> metres up (Daz +Y)


def write(tmp, name, objs):
    folder = os.path.join(tmp, name)
    package.write_package(folder, *objs)
    return folder


def whole():
    return synth.cube_figure_package(sliders=True, shirt=True)


def returned(objs, sculpts, morphs=False, rest=0.0, baked=0.0):
    """The package `objs` as Daz sends it with `sculpts` ({name: value}) on the figure: listed, with `morphs` as shape
    Morphs too (the shirt's lift vertex 1), `rest` cm more on vertex 0 of the rest shape; `baked`: the first sculpt in
    the rest shape at that value, as before root plan item 96."""
    manifest, objects = copy.deepcopy(objs)
    for oid, lift in (("CubeFigure", LIFT), ("CubeShirt", {1: 0.02})):
        rec = objects.get(oid)
        if rec is None:
            continue
        if sculpts and not baked:
            rec["sculpts"] = [{"name": n, "value": v} for n, v in sculpts.items()]
        if morphs:
            rec["morphs"] += [{"name": n, "label": n + " label", "group": "/Morphs/DazBlenderBridge", "kind": "shape",
                               "value": v, "min": 0.0, "max": 1.0, "source_url": None, "control": None,
                               "deltas": [[i, 0.0, 100.0 * up, 0.0] for i, up in lift.items()]}
                              for n, v in sculpts.items() if v]
        if rec["mesh"]["vertices"] and oid == "CubeFigure":
            rec["mesh"]["vertices"][0][0] += rest
            for i, up in lift.items():
                rec["mesh"]["vertices"][i][1] += baked * 100.0 * up
    return manifest, objects


def scene(tmp, objs, name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    r = importer.import_package(write(tmp, name, objs), bpy.context)
    return importer, bpy.data.objects[r["objects"]["CubeFigure"]["object"]], \
        bpy.data.objects[r["objects"]["CubeShirt"]["object"]]


def add_key(mesh, name, value, lift=None):
    kb = mesh.shape_key_add(name=name, from_mix=False)
    for i, up in (lift or LIFT).items():
        kb.points[i].co.z += up
    kb.value = value
    return kb


def lifts(mesh, name):
    keys = mesh.data.shape_keys
    kb = keys.key_blocks[name]
    return {i: round(p.co.z - q.co.z, 6) for i, (p, q) in enumerate(zip(kb.points, keys.reference_key.points))
            if (p.co - q.co).length > 1e-6}


def coordinates(mesh):
    keys = mesh.data.shape_keys
    return [[tuple(p.co) for p in kb.points] for kb in (keys.key_blocks if keys else [])] + \
        [[tuple(v.co) for v in mesh.data.vertices]]


def cm(mesh):
    return [axes.point_to_daz(tuple(v)) for v in evaluated_vertices(mesh)]


def message(fn):
    try:
        fn()
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return None


def said(r):
    """Its warnings but the one that names the hat, which a shape update leaves out."""
    return [w for w in r["warnings"] if not w.endswith("left out: Hat")]


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-sculpts-")
    n = [0]

    def content():
        n[0] += 1
        folder = os.path.join(tmp, f"content{n[0]}")
        os.makedirs(folder)
        return folder, os.path.join(tmp, f"to-daz{n[0]}")

    # ---- names
    importer, mesh, shirt = scene(tmp, whole(), "whole")
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    add_key(mesh, BELLY, 0.7)
    add_key(mesh, HIP, 0.25, {10: 0.02})
    add_key(mesh, "Belly fat", 0.5, {11: 0.02})
    add_key(mesh, "Belly.fat", 0.5, {11: 0.01})
    lib, out = content()
    sent = exporter.export_to_daz(bpy.context, mesh, lib, out, shape_keys=[BELLY], export_pose=False)
    names = {BELLY: sent["assets"][0]["name"]}
    for key in (HIP, "Belly fat"):
        names[key] = exporter.export_to_daz(bpy.context, mesh, lib, content()[1], shape_keys=[key],
                                            export_pose=False)["assets"][0]["name"]
    labels = {}
    for path in files_under(lib):
        if path.endswith(".dsf"):
            with open(os.path.join(lib, path), encoding="utf-8") as f:
                m = json.load(f)["modifier_library"][0]
            labels[m["id"]] = m["channel"]["label"]
    info["names"] = [names, labels]
    checks["three_morphs"] = labels == {names[k]: k for k in (BELLY, HIP, "Belly fat")} and len(labels) == 3
    checks["names"] = names["Belly fat"] == "Belly_fat" and names[BELLY].startswith("Morph_") and \
        names[HIP].startswith("2_") and all(c.isascii() and (c.isalnum() or c == "_") for v in names.values() for c in v)
    why = message(lambda: exporter.export_to_daz(bpy.context, mesh, lib, content()[1], shape_keys=["Belly.fat"],
                                                 export_pose=False))
    info["same_name"] = why
    checks["same_name_refused"] = "'Belly.fat' would replace 'Belly fat'" in str(why)
    daz = names[BELLY]

    # ---- back from Daz: poses
    def key(name=BELLY):
        return mesh.data.shape_keys.key_blocks[name]

    def pose(value, name, **options):
        objs = synth.pose_update_package(*returned(synth.cube_posed_package(9), {daz: value}, **options))
        if not options:  # the generator knows no sculpts
            for oid in ("CubeFigure", "CubeShirt"):
                objs[1][oid]["sculpts"] = [{"name": daz, "value": value}]
        return importer.import_package(write(tmp, name, objs), bpy.context)

    count = len(mesh.data.shape_keys.key_blocks)
    before = cm(mesh)
    why = message(lambda: pose(0.7, "baked", baked=0.7))
    info["baked"] = why
    checks["baked_refused"] = "another shape" in str(why) and max_error(cm(mesh), before) == 0.0  # negative control
    r = pose(0.7, "same")
    checks["pose_fits"] = r["update"] == "pose" and not r["warnings"] and abs(key().value - 0.7) < 1e-6 and \
        max_error(cm(mesh), before) > RED_CM
    pose(0.3, "changed")
    checks["daz_changed_the_value"] = abs(key().value - 0.3) < 1e-6 and lifts(mesh, BELLY) == LIFT
    key().value = 0.9
    r = pose(0.3, "daz_left_alone")
    checks["daz_left_it_alone"] = abs(key().value - 0.9) < 1e-6 and not r["warnings"]
    r = pose(0.4, "both")
    info["both"] = r["warnings"]
    checks["both_changed"] = abs(key().value - 0.9) < 1e-6 and \
        [w for w in r["warnings"] if "keep the values you gave them" in w and BELLY in w] == r["warnings"] and \
        len(r["warnings"]) == 1
    key().value = 0.4

    # ---- a shape update, then clothing on its own
    r = importer.import_package(write(tmp, "shape", returned(whole(), {daz: 0.6}, morphs=True, rest=1.0)), bpy.context,
                                update_figure=True)
    info["shape"] = r["warnings"]
    rest = [axes.point_to_daz(tuple(p.co)) for p in mesh.data.shape_keys.reference_key.points]
    want = returned(whole(), {}, rest=1.0)[1]["CubeFigure"]["mesh"]["vertices"]
    checks["shape_update"] = not said(r) and max_error(rest, want) < TOL_CM and \
        len(mesh.data.shape_keys.key_blocks) == count and daz not in mesh.data.shape_keys.key_blocks and \
        lifts(mesh, BELLY) == LIFT and abs(key().value - 0.6) < 1e-6

    def follows(cloth):
        bpy.context.view_layer.update()
        kb = cloth.data.shape_keys.key_blocks[daz]
        a = kb.value if cloth.data.shape_keys.animation_data else None
        key().value = 0.2
        bpy.context.view_layer.update()
        b = cloth.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get()).key_blocks[daz].value
        key().value = 0.6
        bpy.context.view_layer.update()
        return [a, b]

    info["shirt_follows"] = follows(shirt)
    checks["shirt_follows"] = lifts(shirt, daz) == {1: 0.02} and abs(info["shirt_follows"][1] - 0.2) < 1e-6
    alone = synth.cube_shirt_alone_package(returned(whole(), {}, rest=1.0)[1]["CubeFigure"])
    r = importer.import_package(write(tmp, "alone", returned(alone, {daz: 0.6}, morphs=True)), bpy.context)
    second = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
    info["alone"] = follows(second)
    bpy.data.objects.remove(second)  # an update refuses two shirts of one Daz object
    checks["clothing_alone_follows"] = abs(info["alone"][1] - 0.2) < 1e-6
    r = importer.import_package(write(tmp, "off", returned(whole(), {daz: 0.0}, morphs=True, rest=1.0)), bpy.context,
                                update_figure=True)
    checks["turned_off_in_daz"] = key().value == 0.0 and not said(r)
    clothing = importlib.import_module(_ext.MODULE + ".clothing")
    checks["clothing_knows_daz_values"] = BELLY not in exporter.changed_shape_keys(mesh)
    key().value = 0.5
    checks["clothing_sees_a_change"] = BELLY in exporter.changed_shape_keys(mesh)

    # ---- a figure that comes in with its sculpt
    importer, mesh, shirt = scene(tmp, returned(whole(), {"Belly": 0.5}, morphs=True), "with_sculpt")
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    own = next(m["name"] for m in mesh["dbb_morphs"] if m["name"] != "Belly")
    mesh.data.shape_keys.key_blocks["Belly"].points[8].co.z += 0.01
    lib, out = content()
    assets = exporter.export_to_daz(bpy.context, mesh, lib, out, shape_keys=["Belly"], export_pose=False)["assets"]
    with open(assets[0]["path"], encoding="utf-8") as f:
        m = json.load(f)["modifier_library"][0]
    checks["edited_and_sent_again"] = m["id"] == "Belly" and m["channel"]["label"] == "Belly label" and \
        abs(dict((d[0], d[2]) for d in m["morph"]["deltas"]["values"])[8] - 4.0) < 1e-4
    why = message(lambda: exporter.export_to_daz(bpy.context, mesh, lib, out, shape_keys=[own], export_pose=False))
    checks["daz_morph_refused"] = "is already a Daz morph" in str(why)
    daz = "Belly"
    pose(0.8, "with_sculpt_pose")
    checks["its_value_follows"] = abs(key("Belly").value - 0.8) < 1e-6

    # ---- sculpted on the Basis
    def sculpted(name):
        importer, mesh, _shirt = scene(tmp, whole(), name)
        exporter = importlib.import_module(_ext.MODULE + ".exporter")
        sculpts = importlib.import_module(_ext.MODULE + ".sculpts")
        assert sculpts.on_basis(mesh) is None
        diff = sculpts.np.zeros(3 * len(mesh.data.vertices))
        for i, up in LIFT.items():
            diff[3 * i + 2] = up
        importer.move_mesh(mesh, diff)
        return importer, exporter, sculpts, mesh

    importer, exporter, sculpts, mesh = sculpted("basis")
    looks, was = cm(mesh), coordinates(mesh)
    deltas = {kb.name: lifts(mesh, kb.name) for kb in mesh.data.shape_keys.key_blocks[1:]}
    lib, out = content()
    bad = message(lambda: exporter.export_to_daz(bpy.context, mesh, lib, out, basis_name="Sculpt",
                                                 shape_keys=[mesh["dbb_morphs"][0]["name"]]))
    info["failed"] = bad
    checks["failed_export_changes_nothing"] = bad is not None and coordinates(mesh) == was and not files_under(lib) and \
        "Sculpt" not in mesh.data.shape_keys.key_blocks and "dbb_sent_keys" not in mesh
    r = exporter.export_to_daz(bpy.context, mesh, lib, out, basis_name="Sculpt")
    kb = mesh.data.shape_keys.key_blocks["Sculpt"]
    morph = next(a for a in r["assets"] if a["type"] == "morph")
    basis = [axes.point_to_daz(tuple(p.co)) for p in mesh.data.shape_keys.reference_key.points]
    info["basis"] = {"looks_cm": max_error(cm(mesh), looks), "warnings": r["warnings"]}
    checks["basis_became_a_key"] = lifts(mesh, "Sculpt") == LIFT and kb.value == 1.0 and morph["value"] == 1.0 and \
        max_error(basis, whole()[1]["CubeFigure"]["mesh"]["vertices"]) < TOL_CM and mesh.active_shape_key == kb and \
        info["basis"]["looks_cm"] < TOL_CM and \
        {k: lifts(mesh, k) for k in deltas} == deltas and sculpts.on_basis(mesh) is None
    daz = "Sculpt"
    r = pose(1.0, "after_basis")
    checks["basis_pose_fits"] = not r["warnings"]

    module = importlib.import_module(_ext.MODULE + ".daz")
    importer, exporter, sculpts, mesh = sculpted("click")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = lib
    bpy.context.view_layer.objects.active = mesh
    checks["free_name"] = module.export_defaults(bpy.context, mesh, prefs)["basis_name"] == "Sculpt 2"  # its file exists
    package_dir = content()[1]
    looks = cm(mesh)
    bpy.ops.export_scene.dbb_to_daz("EXEC_DEFAULT", content_dir=lib, package_dir=package_dir, send=False)
    checks["left_alone_when_told"] = sculpts.on_basis(mesh) is not None and \
        "Sculpt 2" not in mesh.data.shape_keys.key_blocks
    link = importlib.import_module(_ext.MODULE + ".link")
    asked = []
    link.send_to_daz = lambda root, manifest, **_: asked.append(manifest) or ("waiting", "")
    bpy.ops.export_scene.dbb_send_to_daz("EXEC_DEFAULT")
    checks["one_click"] = lifts(mesh, "Sculpt 2") == LIFT and max_error(cm(mesh), looks) < TOL_CM and len(asked) == 1
    with open(asked[0], encoding="utf-8") as f:
        checks["one_click_sends_it"] = [a["name"] for a in json.load(f)["assets"] if a["type"] == "morph"] == ["Sculpt_2"]

    _ext.finish(args, checks, info)


main()
