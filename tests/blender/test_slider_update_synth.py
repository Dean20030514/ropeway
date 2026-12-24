# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 14.3 on generated data: slider updates (spec/FORMAT.md "Slider updates") of figures already in the scene.

- Top-ups: the cube figure with its shirt imported whole with the slider groups W, then a slider update adding the
  groups T: (Expressions, then Face), (Face, then Expressions), (none, then both). Each gives what one whole import
  with both groups gives, at 3 slider values (1e-5 cm: the figure, the shirt and every bone), with one figure in the
  scene (no object added): Smile turns from a formula into a slider; Happy from a constant into a slider, with a new
  offset helper on tip and a new centre axis on upper's helpers; Grin and Squint new shape keys, the shirt's Grin
  following the cube's. The slider constraints end up in the order a whole import gives them. The new sliders get
  their values in Daz, the others keep the user's. The merged formulas are kept for the next update.
- Sending a group again rewrites its shape keys in place (no duplicate keys, same result).
- Refused, nothing changed: a mesh imported without kept formulas (an older version); a formula reading a bone the
  armature does not have; a figure sent whole with a slider of the new group not at 0 (Daz put its part into the
  joint centre: identity differs). Clothing not in the scene is reported and left out.
- One undo step takes a top-up back.
- Negative controls: merging that keeps the imported controls (no new sliders or formulas) gives other results
  (> 0.1 cm); a whole import with the groups W alone differs from the reference (the top-up changes something).

Run: cargo xtask blender-run --version all tests/blender/test_slider_update_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error, pose_matrices  # noqa: E402
from dbb_format import package, sliders  # noqa: E402

TOL_CM = 1e-5
BONES = [b["name"] for b in synth.cube_figure()["skeleton"]]
HAPPY, SMILE = (sliders.property_name(i) for i in ("CubeFigure:Happy", "CubeFigure:Smile"))
VALUES = ((0.25, 0.5), (0.7, -0.3), (1.0, 1.0))  # (Happy, Smile) own values the sliders are set to
CASES = {"expressions+face": ([synth.EXPRESSIONS], [synth.FACE]),
         "face+expressions": ([synth.FACE], [synth.EXPRESSIONS]),
         "none+both": ([], [synth.EXPRESSIONS, synth.FACE])}


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def whole(tmp, name, groups, mutate=None):
    split = synth.slider_split(synth.cube_slider_family(), groups)
    if mutate:
        mutate(split)
    return write(tmp, name, *synth.whole_package(split))


def figure(importer):
    """(armature, cube mesh, shirt mesh or None) of the cube figure in the scene."""
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = {o.get("dbb_name"): o for o in bpy.data.objects if o.type == "MESH"}
    return arm, meshes["CubeFigure"], meshes.get("CubeShirt")


def measure(arm, cube, shirt):
    """At each of VALUES: (cube vertices, shirt vertices, bone matrices), sliders set as the sidebar sets them."""
    out = []
    for happy, smile in VALUES:
        for prop, v in ((HAPPY, happy), (SMILE, smile)):
            if prop in arm:
                arm[prop] = v
        arm.update_tag()
        bpy.context.view_layer.update()
        out.append((evaluated_vertices(cube), evaluated_vertices(shirt) if shirt else [],
                    pose_matrices(arm, BONES)))
    return out


def error(a, b):
    worst = 0.0
    for (ca, sa, ma), (cb, sb, mb) in zip(a, b):
        worst = max(worst, max_error(ca, cb), max_error(sa, sb) if sa and sb else 0.0,
                    max(abs(x - y) for n in ma for ra, rb in zip(ma[n], mb[n]) for x, y in zip(ra, rb)))
    return worst


def constraint_order(arm):
    return {pb.name: [c.name for c in pb.constraints] for pb in arm.pose.bones if pb.constraints}


def state(arm, cube, shirt):
    """What a refused update must leave as it was."""
    keys = lambda o: [k.name for k in o.data.shape_keys.key_blocks] if o and o.data.shape_keys else []  # noqa: E731
    return (sorted(o.name for o in bpy.data.objects), sorted(arm.keys()), [b.name for b in arm.data.bones],
            keys(cube), keys(shirt), cube.get("dbb_formulas"), constraint_order(arm))


def refused(importer, folder, text):
    try:
        importer.import_package(folder, bpy.context)
    except importer.ImportError_ as e:
        return text in str(e), str(e)
    return False, "not refused"


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        both = [synth.EXPRESSIONS, synth.FACE]
        importer = fresh()
        importer.import_package(whole(tmp, "reference", both), bpy.context)
        arm, cube, shirt = figure(importer)
        ref = measure(arm, cube, shirt)
        ref_order = constraint_order(arm)
        ref_helpers = sorted(b.name for b in arm.data.bones if "dbb_center" not in b)
        ref_keys = ([k.name for k in cube.data.shape_keys.key_blocks], [k.name for k in shirt.data.shape_keys.key_blocks])

        for name, (w, t) in CASES.items():
            importer = fresh()
            importer.import_package(whole(tmp, f"whole-{name}", w), bpy.context)
            arm, cube, shirt = figure(importer)
            alone = error(measure(arm, cube, shirt), ref)  # negative control: W alone is not the reference
            objects = sorted(o.name for o in bpy.data.objects)
            r = importer.import_package(write(tmp, f"update-{name}", *synth.slider_update_package(
                synth.cube_slider_family(), t)), bpy.context)
            arm, cube, shirt = figure(importer)
            topped = measure(arm, cube, shirt)
            err = error(topped, ref)
            upd = r["objects"]["CubeFigure"]["updated"]
            info[name] = {"error_cm": err, "whole_alone_error_cm": alone, "new_sliders": upd["sliders"],
                          "added_keys": upd["added_keys"], "rewritten_keys": upd["rewritten_keys"],
                          "helper_bones": upd["helper_bones"], "warnings": r["warnings"]}
            kept = importer.kept_formulas(cube)
            checks[f"{name}_as_whole"] = err <= TOL_CM and alone > 0.1
            checks[f"{name}_nothing_imported"] = r["update"] == "sliders" and sorted(
                o.name for o in bpy.data.objects) == objects
            checks[f"{name}_rig_as_whole"] = constraint_order(arm) == ref_order and sorted(
                b.name for b in arm.data.bones if "dbb_center" not in b) == ref_helpers and (
                [k.name for k in cube.data.shape_keys.key_blocks],
                [k.name for k in shirt.data.shape_keys.key_blocks]) == ref_keys
            checks[f"{name}_formulas_kept"] = sorted(c["id"] for c in kept["controls"] if c["slider"]) == [
                "CubeFigure:Happy", "CubeFigure:Smile"]
            checks[f"{name}_new_sliders"] = sorted(upd["sliders"]) == sorted(
                c["id"] for c in synth.cube_slider_family()["CubeFigure"]["controls"]
                if c["slider"] and c["group"] in t and c["group"] not in w)

        # the new sliders take their values in Daz, the sliders the figure had keep the user's
        importer = fresh()
        importer.import_package(whole(tmp, "whole-values", [synth.EXPRESSIONS]), bpy.context)
        arm, cube, shirt = figure(importer)
        arm[HAPPY] = 0.6
        fam = synth.cube_slider_family()
        update = synth.slider_update_package(fam, [synth.FACE])
        next(c for c in update[1]["CubeFigure"]["controls"] if c["id"] == "CubeFigure:Smile")["value"] = 0.35
        importer.import_package(write(tmp, "update-values", *update), bpy.context)
        info["values"] = {"happy": float(arm[HAPPY]), "smile": float(arm[SMILE])}
        checks["slider_values"] = abs(arm[HAPPY] - 0.6) < 1e-9 and abs(arm[SMILE] - 0.35) < 1e-9

        # the same group again: keys rewritten in place, the same result
        importer = fresh()
        importer.import_package(whole(tmp, "whole-again", [synth.EXPRESSIONS]), bpy.context)
        upd_folder = write(tmp, "update-again", *synth.slider_update_package(fam, both))
        importer.import_package(upd_folder, bpy.context)
        r = importer.import_package(upd_folder, bpy.context)
        arm, cube, shirt = figure(importer)
        err = error(measure(arm, cube, shirt), ref)
        upd = r["objects"]["CubeFigure"]["updated"]
        info["again"] = {"error_cm": err, "added_keys": upd["added_keys"], "rewritten_keys": upd["rewritten_keys"]}
        checks["again_in_place"] = err <= TOL_CM and upd["added_keys"] == 0 and upd["sliders"] == [] and (
            [k.name for k in cube.data.shape_keys.key_blocks],
            [k.name for k in shirt.data.shape_keys.key_blocks]) == ref_keys and constraint_order(arm) == ref_order

        # refused, nothing changed
        update_both = write(tmp, "update-both", *synth.slider_update_package(fam, both))
        importer = fresh()
        importer.import_package(whole(tmp, "whole-old", []), bpy.context)
        arm, cube, shirt = figure(importer)
        del cube["dbb_formulas"]
        before = state(arm, cube, shirt)
        ok, msg = refused(importer, update_both, "Send the whole figure from Daz Studio once")
        info["refused_old"] = msg
        checks["refused_without_kept_formulas"] = ok and state(arm, cube, shirt) == before

        importer = fresh()
        importer.import_package(whole(tmp, "whole-bone", []), bpy.context)
        arm, cube, shirt = figure(importer)
        m, o = synth.slider_update_package(fam, both)
        tip = copy.deepcopy(o["CubeFigure"]["skeleton"][-1])  # a bone the figure in Daz has since
        tip.update(name="nose", label="Nose", parent="tip")
        o["CubeFigure"]["skeleton"].append(tip)
        pose = copy.deepcopy(o["CubeFigure"]["pose"][-1])
        pose["bone"] = "nose"
        o["CubeFigure"]["pose"].append(pose)
        next(c for c in o["CubeFigure"]["controls"] if c["id"] == "Squint:Value")["inputs"].append(
            {"op": "add", "source": {"bone": "nose", "channel": "rotation", "axis": "x"}, "scalar": 0.01, "addend": 0.0})
        before = state(arm, cube, shirt)
        ok, msg = refused(importer, write(tmp, "update-bone", m, o), "reads the bone nose")
        info["refused_bone"] = msg
        checks["refused_missing_bone"] = ok and state(arm, cube, shirt) == before

        def happy_built_in(split):  # Happy at 0.25 when sent whole without it: Daz moved upper's centre by it
            next(b for b in split["CubeFigure"]["skeleton"] if b["name"] == "upper")["center"][0] += 0.25

        importer = fresh()
        importer.import_package(whole(tmp, "whole-nonzero", [synth.FACE], happy_built_in), bpy.context)
        arm, cube, shirt = figure(importer)
        before = state(arm, cube, shirt)
        ok, msg = refused(importer, write(tmp, "update-expressions", *synth.slider_update_package(
            fam, [synth.EXPRESSIONS])), "another shape")
        info["refused_nonzero"] = msg
        checks["refused_slider_built_in"] = ok and state(arm, cube, shirt) == before

        # clothing not in the scene: reported, the figure topped up
        importer = fresh()
        importer.import_package(whole(tmp, "whole-noshirt", [], lambda s: s.pop("CubeShirt")), bpy.context)
        r = importer.import_package(update_both, bpy.context)
        arm, cube, _shirt = figure(importer)
        info["no_shirt"] = r["warnings"]
        checks["clothing_missing_reported"] = any("Cube Shirt: not on" in w for w in r["warnings"]) and \
            error(measure(arm, cube, None), [(c, [], b) for c, _s, b in ref]) <= TOL_CM

        # one undo step takes a top-up back
        importer = fresh()
        importer.import_package(whole(tmp, "whole-undo", []), bpy.context)
        arm, cube, shirt = figure(importer)
        names = (arm.name, cube.name, shirt.name)
        before = state(arm, cube, shirt)
        bpy.ops.ed.undo_push(message="whole")
        importer.import_package(update_both, bpy.context)
        bpy.ops.ed.undo_push(message="Import from Daz Studio")
        changed = state(*(bpy.data.objects[n] for n in names)) != before
        undone = str(bpy.ops.ed.undo())
        bpy.context.view_layer.update()
        info["undo"] = undone
        checks["one_undo_step"] = changed and state(*(bpy.data.objects[n] for n in names)) == before

        # negative control: merging that keeps what was imported does not give the whole import
        importer = fresh()
        upd_module = importlib.import_module(importer.__package__ + ".update")
        original = upd_module.merge_formulas
        upd_module.merge_formulas = lambda kept, rec: original(kept, dict(rec, controls=[]))
        try:
            importer.import_package(whole(tmp, "whole-neg", [synth.EXPRESSIONS]), bpy.context)
            importer.import_package(write(tmp, "update-neg", *synth.slider_update_package(fam, [synth.FACE])),
                                    bpy.context)
            arm, cube, shirt = figure(importer)
            neg = error(measure(arm, cube, shirt), ref)
        finally:
            upd_module.merge_formulas = original
        info["negative_merge_error_cm"] = neg
        checks["negative_merge_differs"] = neg > 0.1
    _ext.finish(args, checks, info)


main()
