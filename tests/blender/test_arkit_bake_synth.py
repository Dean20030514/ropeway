# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.3d, Blender side: 52 ARKit shape keys baked from the ARKit names (arkit_bake.py) on the cube figure.

Run: cargo xtask blender-run --version all tests/blender/test_arkit_bake_synth.py
No Daz content involved (crates/dbb-synth, `sliders=True`); the cube figure gets three ARKit names as in
test_arkit_synth.py (jawLeft +1 and jawRight -1 on Smile, jawOpen on Happy; Smile turns bones). Before the bake the
user has set sliders, posed a bone by hand, keyed a name and a bone in an action, and set the names. Checked:
  - each key at 1 (the others 0) on the copy equals the figure at Daz's rest pose with that name at 1 and the user's
    sliders, as Blender shows it and as dbb_format models Daz (test_sliders_synth.daz_model); the Basis likewise with
    every name at 0. Negative controls: jawLeft's key against jawRight on the figure, and against the figure with its
    Armature modifier off (the bone part left out);
  - the figure ends exactly as it was: its evaluated vertices, pose, names, sliders, action and slot, constraints,
    modifiers;
  - the copies: Basis and the names, no drivers, only an Armature modifier on the plain armature, no custom
    properties; the plain armature: the Daz bones only, no constraints, drivers or custom properties, at rest;
  - a turn a formula gives a bone in every pose (3 degrees, with no slider on it) is in the Basis and the keys, also when
    the mesh is hidden, which it stays;
  - Blender's own FBX export and import keep every name; a second bake makes a second collection; a figure without
    names is refused and the operator is not offered.
"""

import importlib
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import arkit, package, sliders  # noqa: E402
from test_sliders_synth import daz_model  # noqa: E402

TOL_CM = 1e-4
NEGATIVE_CM = 1e-2
TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
SMILE, HAPPY = "CubeFigure:Smile", "CubeFigure:Happy"
USER = {SMILE: -0.3, HAPPY: 0.2}


def state(arm, objs):
    """Everything about the figure the bake must leave alone."""
    bpy.context.view_layer.update()
    ad = arm.animation_data
    return {"verts": [evaluated_vertices(o) for o in objs],
            "basis": {pb.name: [list(r) for r in pb.matrix_basis] for pb in arm.pose.bones},
            "props": {k: (arm[k] if isinstance(arm[k], (int, float, str)) else None) for k in arm.keys()},
            "action": (ad.action.name if ad and ad.action else None, ad.action_slot.identifier if ad and
                       ad.action_slot else None, ad.use_nla if ad else None),
            "constraints": [(pb.name, c.name, c.mute) for pb in arm.pose.bones for c in pb.constraints],
            "modifiers": [(o.name, m.name, m.show_viewport, getattr(m, "object", None) and m.object.name)
                          for o in objs for m in o.modifiers],
            "objects": sorted(o.name for o in bpy.data.objects)}


def fixed_turn_checks(importer, bake, checks, info):
    """A figure of its own whose bone `lower` a formula turns by 3 degrees in every pose"""
    manifest, objects = synth.cube_figure_package(sliders=True, constant=True)
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        report = importer.import_package(tmp, bpy.context)
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    targets = arkit.layer(fig["controls"], fig["name"], TABLE)["targets"]
    errors = {}
    for hidden in (False, True):
        mesh.hide_viewport = hidden
        baked = bpy.data.objects[bake.bake(bpy.context, arm)["objects"][mesh.name]]
        baked.hide_viewport = False
        for name in (None, "jawLeft", "jawOpen"):
            for kb in baked.data.shape_keys.key_blocks[1:]:
                kb.value = float(kb.name == name)
            own = arkit.own_values({SMILE: arm[sliders.property_name(SMILE)], HAPPY: arm[sliders.property_name(HAPPY)]},
                                   targets, {name: 1.0} if name else {})
            got = evaluated_vertices(baked)
            errors[f"{name or 'Basis'}{', hidden' * hidden}"] = [max_error(got, daz_model(fig, own, 0.0, y)[1])
                                                                 for y in (3.0, 0.0)]
    info["fixed_turn_cm"] = errors  # against Daz's model with the turn, and without it
    checks["fixed_turn_stays"] = all(e[0] < TOL_CM for e in errors.values())
    checks["negative_fixed_turn_left_out"] = all(e[1] > NEGATIVE_CM for e in errors.values())
    checks["hidden_stays_hidden"] = mesh.hide_viewport


def main():
    args = _ext.script_args()
    importer = _ext.install()
    bake = importlib.import_module(_ext.MODULE + ".arkit_bake")
    importer.arkit.TABLES["Genesis9"] = TABLE
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True)
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(os.path.join(tmp, "pkg"), manifest, objects)
        report = importer.import_package(os.path.join(tmp, "pkg"), bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        targets = arkit.layer(fig["controls"], fig["name"], TABLE)["targets"]
        objs = bake.members(arm)
        info["members"] = [o.name for o in objs]
        checks["members"] = mesh in objs

        # the user's state: sliders, a bone posed by hand, an action keying a name and a bone, the names set
        for cid, v in USER.items():
            arm[sliders.property_name(cid)] = v
        upper = arm.pose.bones["upper"]
        upper.rotation_euler[0] += math.radians(25)
        upper.keyframe_insert("rotation_euler", frame=1)
        arm["jawOpen"] = 0.4
        arm.keyframe_insert('["jawOpen"]', frame=1)
        arm["jawLeft"] = 0.7
        bpy.context.scene.frame_set(1)
        upper.rotation_euler[0] += math.radians(10)  # changed since, and not keyed
        arm["jawOpen"] = 0.6
        arm.update_tag()
        before = state(arm, objs)

        with bpy.context.temp_override(active_object=mesh, object=mesh):
            result = bpy.ops.object.dbb_bake_arkit()
        checks["operator"] = result == {"FINISHED"}
        after = state(arm, objs)
        coll = bpy.data.collections.get(arm.name + bake.SUFFIX)
        plain = bpy.data.objects.get(arm.name + bake.SUFFIX)
        copies = [o for o in coll.objects if o.type == "MESH"] if coll else []
        info["copies"] = [o.name for o in copies]
        unchanged = {k: before[k] == after[k] for k in before if k != "objects"}
        unchanged["objects"] = set(before["objects"]) <= set(after["objects"])
        info["unchanged"] = unchanged
        checks["figure_unchanged"] = all(unchanged.values())

        # the copies and the plain armature
        copy = bpy.data.objects.get(mesh.name + bake.SUFFIX)
        names = list(TABLE)
        checks["copies"] = plain is not None and copy is not None and len(copies) == len(objs) and all(
            [k.name for k in o.data.shape_keys.key_blocks] == ["Basis"] + names for o in copies)
        checks["copies_have_no_drivers"] = all(
            o.animation_data is None and o.data.animation_data is None and o.data.shape_keys.animation_data is None
            for o in copies)
        checks["copies_only_armature"] = all(
            [m.type for m in o.modifiers] == ["ARMATURE"] and o.modifiers[0].object == plain and o.parent == plain
            for o in copies)
        checks["copies_no_custom_properties"] = all(not o.keys() and not o.data.keys() for o in copies)
        daz_bones = {b["name"] for b in fig["skeleton"]}
        checks["plain_armature"] = plain is not None and set(plain.data.bones.keys()) == daz_bones and not plain.keys() \
            and plain.animation_data is None and not any(pb.constraints for pb in plain.pose.bones) and all(
            pb.matrix_basis == pb.matrix_basis.Identity(4) for pb in plain.pose.bones) and not any(
            b.keys() for b in plain.data.bones)
        info["plain_bones"] = sorted(plain.data.bones.keys()) if plain else None

        # the keys against the figure at rest (the user's pose cleared, no action), each name at 1 alone
        def figure_at_rest(values):
            saved_action = arm.animation_data.action
            saved_slot = arm.animation_data.action_slot
            saved = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
            saved_names = {n: arm[n] for n in names}
            arm.animation_data.action = None
            for pb in arm.pose.bones:
                pb.matrix_basis = pb.matrix_basis.Identity(4)
            for n in names:
                arm[n] = values.get(n, 0.0)
            arm.update_tag()
            verts = evaluated_vertices(mesh)
            armature = mesh.modifiers["Armature"]
            armature.show_viewport = False
            unposed = evaluated_vertices(mesh)
            armature.show_viewport = True
            arm.animation_data.action = saved_action
            arm.animation_data.action_slot = saved_slot
            for pb in arm.pose.bones:
                pb.matrix_basis = saved[pb.name]
            for n, v in saved_names.items():
                arm[n] = v
            arm.update_tag()
            bpy.context.view_layer.update()
            return verts, unposed

        def copy_with(values):
            for kb in copy.data.shape_keys.key_blocks[1:]:
                kb.value = values.get(kb.name, 0.0)
            return evaluated_vertices(copy)

        errors, model = {}, {}
        for label, values in [("Basis", {})] + [(n, {n: 1.0}) for n in names]:
            got = copy_with(values)
            want, _ = figure_at_rest(values)
            errors[label] = max_error(got, want)
            _, daz_verts, _ = daz_model(fig, arkit.own_values(USER, targets, values), 0.0)
            model[label] = max_error(got, daz_verts)
        info["key_vs_figure_cm"], info["key_vs_daz_model_cm"] = errors, model
        checks["keys_equal_figure"] = max(errors.values()) < TOL_CM
        checks["keys_equal_daz_model"] = max(model.values()) < TOL_CM
        left = copy_with({"jawLeft": 1.0})
        mirrored = max_error(left, figure_at_rest({"jawRight": 1.0})[0])
        no_bones = max_error(left, figure_at_rest({"jawLeft": 1.0})[1])
        info["negative_cm"] = {"jawLeft_key_vs_jawRight": mirrored, "jawLeft_key_vs_figure_without_bones": no_bones}
        checks["negative_mirrored_fails"] = mirrored > NEGATIVE_CM
        checks["negative_bones_left_out_fails"] = no_bones > NEGATIVE_CM
        copy_with({})

        # Blender's own FBX export and import keep the names
        fbx = os.path.join(tmp, "arkit.fbx")
        for o in bpy.context.view_layer.objects:
            o.select_set(o in copies or o == plain)
        bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, add_leaf_bones=False)
        known = set(bpy.data.objects)
        if hasattr(bpy.ops.wm, "fbx_import"):
            bpy.ops.wm.fbx_import(filepath=fbx)
            info["fbx_importer"] = "wm.fbx_import"
        else:
            bpy.ops.import_scene.fbx(filepath=fbx)
            info["fbx_importer"] = "import_scene.fbx"
        imported = [o for o in bpy.data.objects if o not in known and o.type == "MESH"]
        got = {o.name: [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else [] for o in imported}
        info["fbx_shape_keys"] = got
        checks["fbx_keeps_names"] = bool(got) and set(names) <= {k for ks in got.values() for k in ks}

        # a second bake; a figure without names
        bpy.context.view_layer.objects.active = mesh
        second = bake.bake(bpy.context, arm)
        info["second"] = {k: second[k] for k in ("collection", "armature", "seconds")}
        checks["second_bake"] = second["collection"] != coll.name and len(second["objects"]) == len(objs)
        # the figure's mesh is the active object, as after a click on it
        info["second_bones"] = sorted(bpy.data.objects[second["armature"]].data.bones.keys())
        checks["second_plain_armature"] = set(info["second_bones"]) == daz_bones
        saved = arm["dbb_arkit"].to_dict()
        del arm["dbb_arkit"]
        try:
            bake.bake(bpy.context, arm)
            refused = None
        except ValueError as e:
            refused = str(e)
        with bpy.context.temp_override(active_object=mesh, object=mesh):
            checks["operator_needs_names"] = not bpy.ops.object.dbb_bake_arkit.poll()
        arm["dbb_arkit"] = saved
        checks["refused_without_names"] = refused is not None and "no ARKit names" in refused
    fixed_turn_checks(importer, bake, checks, info)

    _ext.finish(args, checks, info)


main()
