# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12.4 on generated data: a shirt Daz sends without its figure (Object.fitted_to) is attached to the figure
already in the scene, and moves exactly as it does when both come in one package: at the package's pose, in a new
pose, at rest, and when the figure was posed in Blender before the shirt came. What does not fit (no such figure,
another shape, a moved joint, a figure deformed by a Rigify rig Ropeway did not make, two candidates) comes in on its own
with a warning (Ropeway's own Rigify rig: test_rigify_attach_synth.py); without the matching the shirt gets an armature
of its own (negative control). A shirt with a simulated shape (plan item 88) shows it only on a figure in the pose the
simulation saw.

Run: cargo xtask blender-run --version all tests/blender/test_attach_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import math
import os
import struct
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-5
NEW_POSE = {"upper": ("x", 70.0), "lower": ("z", 15.0)}  # bone -> (Daz axis, degrees)
SKELETON = {b["name"]: b for b in synth.cube_figure()["skeleton"]}


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def armatures():
    return [o for o in bpy.data.objects if o.type == "ARMATURE"]


def set_pose(importer, arm, pose):
    for name, (axis, deg) in pose.items():
        idx, sign = importer.channel_map(SKELETON[name])[axis]
        arm.pose.bones[name].rotation_euler[idx] = sign * math.radians(deg)
    bpy.context.view_layer.update()


def states(importer, arm, shirt):
    """Shirt vertices (Daz cm) and its corrective values: at the pose it has now, in NEW_POSE, at rest."""
    keys = shirt.data.shape_keys.key_blocks
    out = {}
    bpy.context.view_layer.update()
    out["now"] = (evaluated_vertices(shirt), keys["ShirtFix"].value, keys["BendFix"].value)
    set_pose(importer, arm, NEW_POSE)
    out["new_pose"] = (evaluated_vertices(shirt), keys["ShirtFix"].value, keys["BendFix"].value)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    out["rest"] = (evaluated_vertices(shirt), keys["ShirtFix"].value, keys["BendFix"].value)
    arm.data.pose_position = "POSE"
    bpy.context.view_layer.update()
    return out


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def simulated(tmp, name, frames=1):
    """The shirt alone with a vertex cache (spec/FORMAT.md "Vertex caches"): point i is at x = i cm at every frame, y
    and z 0. One frame, or frame 0 to `frames - 1` with frame 2 as the package's pose."""
    manifest, objects = synth.cube_shirt_alone_package()
    count = objects["CubeShirt"]["mesh"]["vertex_count"]
    manifest["timeline"] = {"fps": 30.0, "start_frame": 0, "frame_count": frames, "current_frame": min(2, frames - 1)}
    objects["CubeShirt"]["cache"] = {"file": "cache/CubeShirt.pc2", "vertex_count": count, "frame_count": frames}
    folder = write(tmp, name, manifest, objects)
    os.makedirs(os.path.join(folder, "cache"), exist_ok=True)
    with open(os.path.join(folder, "cache", "CubeShirt.pc2"), "wb") as f:
        f.write(struct.pack("<12siiffi", b"POINTCACHE2", 1, count, 0.0, 1.0, frames))
        f.write(b"".join(struct.pack("<3f", i / 100.0, 0.0, 0.0) for i in range(count)) * frames)
    return folder


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        whole = write(tmp, "whole", *synth.cube_figure_package(shirt=True))
        figure = write(tmp, "figure", *synth.cube_figure_package())
        alone = write(tmp, "alone", *synth.cube_shirt_alone_package())
        checks["alone_package_valid"] = package.read_package(alone, strict=True) is not None

        # A: figure and shirt in one package
        importer = fresh()
        r = importer.import_package(whole, bpy.context)
        arm_a = bpy.data.objects[r["armatures"]["CubeFigure"]]
        shirt_a = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
        want = states(importer, arm_a, shirt_a)
        info["whole_follower_offsets"] = r["follower_offsets"]
        checks["whole_moves_flap"] = max_error(want["now"][0][12:14], want["rest"][0][12:14]) > 0.5

        # B: the figure, then the shirt alone
        importer = fresh()
        rf = importer.import_package(figure, bpy.context)
        arm = bpy.data.objects[rf["armatures"]["CubeFigure"]]
        cube = bpy.data.objects[rf["objects"]["CubeFigure"]["object"]]
        bones_before = len(arm.data.bones)
        r = importer.import_package(alone, bpy.context)
        info["attach_report"] = {k: r[k] for k in ("warnings", "armatures", "collection", "follower_offsets")}
        info["attached_to"] = r["objects"]["CubeShirt"].get("attached_to")
        shirt = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
        checks["one_armature"] = armatures() == [arm] and r["armatures"] == {}
        checks["reported_attached"] = r["objects"]["CubeShirt"].get("attached_to") == {
            "figure": cube.name, "armature": arm.name} and not r["warnings"]
        checks["bound_to_figure_armature"] = shirt.parent == arm and [
            m.object for m in shirt.modifiers if m.type == "ARMATURE"] == [arm]
        checks["in_figure_collection"] = list(shirt.users_collection) == list(cube.users_collection) and \
            r["collection"] == cube.users_collection[0].name and len(bpy.data.collections) == 1
        checks["own_bone_added"] = "flap" in arm.data.bones and len(arm.data.bones) == bones_before + 1 and \
            arm.data.bones["flap"].get("dbb_follower") == "CubeShirt"
        drivers = {fc.data_path for fc in shirt.data.shape_keys.animation_data.drivers} \
            if shirt.data.shape_keys.animation_data else set()
        info["shirt_key_drivers"] = sorted(drivers)
        checks["keys_follow_figure"] = {'key_blocks["Stretch"].value', 'key_blocks["BendFix"].value',
                                        'key_blocks["ShirtFix"].value'} <= drivers
        checks["same_follower_offsets"] = r["follower_offsets"] == info["whole_follower_offsets"]
        got = states(importer, arm, shirt)
        for k in want:
            err = max_error(got[k][0], want[k][0])
            info[f"{k}_error_cm"] = err
            info[f"{k}_correctives"] = [got[k][1:], want[k][1:]]
            checks[f"{k}_vertices_as_whole"] = err < TOL_CM
            checks[f"{k}_correctives_as_whole"] = max_error([got[k][1:]], [want[k][1:]]) < 1e-6
        checks["shirtfix_moves"] = want["new_pose"][1] > want["now"][1] > 0.0  # tip turns with upper

        # C: the figure posed in Blender first: the shirt takes that pose
        importer = fresh()
        rf = importer.import_package(figure, bpy.context)
        arm = bpy.data.objects[rf["armatures"]["CubeFigure"]]
        set_pose(importer, arm, NEW_POSE)
        r = importer.import_package(alone, bpy.context)
        shirt = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
        err = max_error(evaluated_vertices(shirt), want["new_pose"][0])
        info["posed_first_error_cm"] = err
        checks["posed_first_takes_current_pose"] = err < TOL_CM and armatures() == [arm]

        # D: a simulated shirt shows its shape on the figure in the pose it was simulated in, also one a little off
        # (0.2 degrees), else its own mesh follows the figure's armature and the import says so
        drape, moving = simulated(tmp, "drape"), simulated(tmp, "moving", 5)

        def put_on(folder, pose=None, **options):
            """(shirt, its Mesh Cache modifiers, armature modifier shown, warnings) on a figure in `pose`."""
            importer = fresh()
            rf = importer.import_package(figure, bpy.context)
            if pose:
                set_pose(importer, bpy.data.objects[rf["armatures"]["CubeFigure"]], pose)
            r = importer.import_package(folder, bpy.context, **options)
            shirt = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
            return shirt, [m for m in shirt.modifiers if m.type == "MESH_CACHE"], \
                all(m.show_viewport and m.show_render for m in shirt.modifiers if m.type == "ARMATURE"), r["warnings"]

        row = [(float(i), 0.0, 0.0) for i in range(16)]
        near = {"upper": ("x", 30.2)}  # the package's pose: upper turned 30 degrees, lower not
        for label, folder, pose, options in (("drape", drape, None, {}), ("drape_near", drape, near, {}),
                                             ("moving", moving, None, {}),
                                             ("moving_retimed", moving, None, {"set_timeline": False})):
            shirt, caches, shown, warnings = put_on(folder, pose, **options)
            info[label] = {"warnings": warnings, "error_cm": max_error(evaluated_vertices(shirt), row)}
            checks[f"{label}_shown"] = len(caches) == 1 and not shown and info[label]["error_cm"] < TOL_CM and \
                not [w for w in warnings if "simulated" in w]
        for label, folder in (("drape_posed", drape), ("moving_posed", moving)):
            shirt, caches, shown, warnings = put_on(folder, NEW_POSE)
            info[label] = {"warnings": warnings, "error_cm": max_error(evaluated_vertices(shirt), want["new_pose"][0])}
            checks[f"{label}_left_out"] = not caches and shown and info[label]["error_cm"] < TOL_CM and \
                len([w for w in warnings if "the simulated shape is left out" in w and "another pose" in w]) == 1

        # what does not fit comes in on its own, with a warning
        def on_own(label, prepare=None, fig_change=None, expect=""):
            importer = fresh()
            if fig_change != "none":
                rf = importer.import_package(figure, bpy.context)
                if prepare:
                    prepare(importer, bpy.data.objects[rf["armatures"]["CubeFigure"]])
            fig = synth.cube_figure()
            if callable(fig_change):
                fig_change(fig)
            folder = write(tmp, f"alone-{label}", *synth.cube_shirt_alone_package(fig))
            r = importer.import_package(folder, bpy.context)
            ok = "attached_to" not in r["objects"]["CubeShirt"] and r["armatures"] == {"CubeShirt": r["armatures"].get(
                "CubeShirt")} and any(expect in w and "imported on its own" in w for w in r["warnings"])
            info[f"on_own_{label}"] = r["warnings"]
            checks[f"on_own_{label}"] = ok
            return importer

        on_own("no_figure", fig_change="none", expect="no Cube Figure from Daz Studio in this scene")
        on_own("other_shape", fig_change=lambda f: f["mesh"]["vertices"][9].__setitem__(1, 10.002),
               expect="another shape (another rest shape)")
        on_own("moved_joint", fig_change=lambda f: f["skeleton"][1]["center"].__setitem__(1, 10.002),
               expect="joint upper moved")
        def foreign_rigify(importer, arm):  # the cube deformed by a rig Rigify generated, not by its Daz bones
            rig = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
            rig.data["rig_id"] = "a1b2c3"  # what Rigify marks a generated rig with
            bpy.context.scene.collection.objects.link(rig)
            for o in bpy.data.objects:
                for m in (o.modifiers if o.get("dbb_name") == "CubeFigure" else []):
                    if m.type == "ARMATURE":
                        m.object = rig

        on_own("foreign_rigify", prepare=foreign_rigify, expect="deformed by the Rigify rig rig, not by its Daz bones")

        def second_figure(importer, arm):
            importer.import_package(figure, bpy.context)
            for o in bpy.context.view_layer.objects.selected:
                o.select_set(False)
            bpy.context.view_layer.objects.active = None

        on_own("two_figures", prepare=second_figure, expect="2 figures Cube Figure fit")
        # two that fit, one selected: that one
        importer = fresh()
        importer.import_package(figure, bpy.context)
        rf = importer.import_package(figure, bpy.context)
        chosen = bpy.data.objects[rf["armatures"]["CubeFigure"]]
        for o in bpy.context.view_layer.objects.selected:
            o.select_set(False)
        chosen.select_set(True)
        r = importer.import_package(alone, bpy.context)
        checks["two_figures_selected_one"] = (r["objects"]["CubeShirt"].get("attached_to") or {}).get(
            "armature") == chosen.name and len(armatures()) == 2
        # within the tolerance it still fits (a rest-shape sample 0.0005 cm off)
        importer = fresh()
        importer.import_package(figure, bpy.context)
        fig = synth.cube_figure()
        fig["mesh"]["vertices"][9][1] += 0.0005
        r = importer.import_package(write(tmp, "alone-near", *synth.cube_shirt_alone_package(fig)), bpy.context)
        checks["fits_within_tolerance"] = "attached_to" in r["objects"]["CubeShirt"]
        # a package without fitted_to (written before plan item 12.4): on its own, no warning about it
        importer = fresh()
        importer.import_package(figure, bpy.context)
        m, o = synth.cube_shirt_alone_package()
        o = copy.deepcopy(o)
        o["CubeShirt"].pop("fitted_to")
        for mo in o["CubeShirt"]["morphs"]:  # rule 13: without a figure to follow, a corrective needs a control
            if mo["control"] is None and mo["kind"] != "shape":
                mo["kind"] = "shape"
        o["CubeShirt"]["controls"][0]["inputs"][0]["source"]["bone"] = "upper"  # rule 12: its own bones only
        r = importer.import_package(write(tmp, "alone-old", m, o), bpy.context)
        checks["without_fitted_to_on_own"] = "attached_to" not in r["objects"]["CubeShirt"] and len(armatures()) == 2
        # a slider the figure came without (sent again with other slider groups): on its own, saying which
        importer = fresh()
        importer.import_package(figure, bpy.context)
        m, o = synth.cube_shirt_alone_package()
        o = copy.deepcopy(o)
        o["CubeShirt"]["controls"].append({"id": "Smile", "label": "Smile", "group": "Pose Controls/Head", "value": 0.0,
                                           "min": 0.0, "max": 1.0, "clamped": True, "slider": True, "inputs": []})
        o["CubeShirt"]["controls"][0]["inputs"].append(
            {"op": "add", "source": {"control": "Smile"}, "scalar": 1.0, "addend": 0.0})
        next(mo for mo in o["CubeShirt"]["morphs"] if mo["name"] == "ShirtFix")["kind"] = "expression"
        r = importer.import_package(write(tmp, "alone-slider", m, o), bpy.context)
        info["on_own_missing_slider"] = r["warnings"]
        checks["on_own_missing_slider"] = "attached_to" not in r["objects"]["CubeShirt"] and any(
            "has no slider Smile" in w and "imported on its own" in w for w in r["warnings"])

        # negative control: without the matching the shirt gets an armature of its own
        importer = fresh()
        rf = importer.import_package(figure, bpy.context)
        saved = importer.find_fitted_figure
        importer.find_fitted_figure = lambda context, fitted: (None, None, "matching removed")
        try:
            r = importer.import_package(alone, bpy.context)
        finally:
            importer.find_fitted_figure = saved
        shirt = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
        info["negative_error_cm"] = max_error(evaluated_vertices(shirt), want["now"][0])
        checks["negative_without_matching"] = len(armatures()) == 2 and "attached_to" not in r["objects"][
            "CubeShirt"] and shirt.parent != bpy.data.objects[rf["armatures"]["CubeFigure"]]
        # negative control: without its own pose the flap bone (turned 20 degrees in Daz) is off
        importer = fresh()
        importer.import_package(figure, bpy.context)
        saved = importer.pose_attached_bones
        importer.pose_attached_bones = lambda rig, rec, root, names: None
        try:
            r = importer.import_package(alone, bpy.context)
        finally:
            importer.pose_attached_bones = saved
        shirt = bpy.data.objects[r["objects"]["CubeShirt"]["object"]]
        info["negative_flap_error_cm"] = max_error(evaluated_vertices(shirt), want["now"][0])
        checks["negative_without_own_pose"] = info["negative_flap_error_cm"] > 0.1

    _ext.finish(args, checks, info)


main()
