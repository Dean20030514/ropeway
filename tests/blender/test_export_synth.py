# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender to Daz on the generated cube figure: a shape key becomes a .dsf morph, the pose a .duf preset, and
meshes that lost Daz's vertices are refused with the reason.

Run: cargo xtask blender-run --version all tests/blender/test_export_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import math
import os
import sys
import tempfile

import bmesh
import bpy
from mathutils import Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import files_under, max_error, posed_bone_points  # noqa: E402
from dbb_format import axes, dson, package, pose  # noqa: E402

TOL_CM = 1e-4
TOL_DEG = 1e-4


def fresh(pkg_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    report = importer.import_package(pkg_dir, bpy.context)
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    return exporter, mesh, arm


def add_bulge(mesh):
    """A shape key moving the top ring 3 cm up (Daz +Y) and vertex 0 1 cm along +X; returns the expected deltas."""
    kb = mesh.shape_key_add(name="Bulge", from_mix=False)
    points = getattr(kb, "points", None) or kb.data
    for i in (8, 9, 10, 11):
        points[i].co.z += 0.03
    points[0].co.x += 0.01
    kb.value = 1.0
    return {i: (0.0, 3.0, 0.0) for i in (8, 9, 10, 11)} | {0: (1.0, 0.0, 0.0)}


def refusal(exporter, mesh, content, pkg, key="Bulge"):
    """The error message of an export that must fail, and whether anything was written."""
    try:
        exporter.export_to_daz(bpy.context, mesh, content, pkg, shape_keys=[key], export_pose=False)
    except (exporter.ExportError_, exporter.dson.MorphMismatch) as e:  # the extension's own copy of dbb_format
        return str(e), bool(files_under(content)) or os.path.exists(pkg)
    return None, True


def preset_channels(fig, values):
    """The bone channels a pose preset (url -> value) sets, BonePose-like."""
    out = []
    for b in fig["skeleton"]:
        pre = f"name://@selection/{b['name']}:?"
        out.append({"bone": b["name"],
                    "rotation": [values[pre + f"rotation/{a}/value"] for a in "xyz"],
                    "translation": [values[pre + f"translation/{a}/value"] for a in "xyz"],
                    "scale": [values[pre + f"scale/{a}/value"] for a in "xyz"],
                    "general_scale": values[pre + "scale/general/value"]})
    return out


def edit_mode(obj, fn):
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package()
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)

        # --- round trip: the imported pose comes back as the channels Daz exported: own values (the twist bone tip's
        # 0), Daz adding what formulas give (plan item 17.2) ---
        exporter, mesh, arm = fresh(src)
        content = os.path.join(tmp, "content-a")
        os.makedirs(content)
        r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, "pkg-a"), pose_name="Round trip")
        duf = dson.read_dson(r["assets"][0]["path"])
        values = {a["url"]: a["keys"][0][1] for a in duf["scene"]["animations"]}
        shows, _v = synth.daz_preset_pose(fig, preset_channels(fig, values))
        worst = 0.0
        for p, q in zip(fig["pose"], shows):
            worst = max(worst, max(abs(a - b) for a, b in zip(p["rotation"], q["rotation"])))
        info["round_trip_rotation_error_deg"] = worst
        checks["round_trip_pose"] = worst < TOL_DEG
        info["round_trip_tip_x"] = values["name://@selection/tip:?rotation/x/value"]
        checks["round_trip_own_twist"] = abs(info["round_trip_tip_x"]) < TOL_DEG
        shown = r["assets"][0].get("shown", {})
        info["round_trip_shown"] = shown
        checks["round_trip_shown"] = list(shown) == ["name://@selection/tip:?rotation/x/value"] and abs(
            shown["name://@selection/tip:?rotation/x/value"][0] - fig["pose"][2]["rotation"][0]) < TOL_DEG
        checks["pose_preset_location"] = r["assets"][0]["path"].endswith(
            "/People/Cube Figure/Poses/DazBlenderBridge/Round_trip.duf")
        checks["pose_preset_type"] = duf["asset_info"]["type"] == "preset_pose" and \
            duf["asset_info"]["id"] == "/People/Cube%20Figure/Poses/DazBlenderBridge/Round_trip.duf"

        # --- a sculpted shape key and a new pose (one bone in quaternion mode, one moved) ---
        expected = add_bulge(mesh)
        lower, upper = arm.pose.bones["lower"], arm.pose.bones["upper"]
        lower.rotation_euler = (math.radians(12.0), math.radians(-25.0), math.radians(40.0))
        lower.location = (0.01, -0.02, 0.005)
        upper.rotation_mode = "QUATERNION"
        upper.rotation_quaternion = Quaternion((0.3, 1.0, -0.2), math.radians(50.0))
        bpy.context.view_layer.update()
        content = os.path.join(tmp, "content-b")
        os.makedirs(content)
        pkg = os.path.join(tmp, "pkg-b")
        r = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=pkg, shape_key="Bulge",
                                            group="/Morphs/Tests", export_pose=True, pose_name="Bent", send=False)
        checks["operator_finished"] = r == {"FINISHED"}
        out = package.read_package(pkg, strict=True)
        checks["package_valid"] = out.manifest["direction"] == "blender_to_daz" and \
            [a["type"] for a in out.manifest["assets"]] == ["morph", "pose"]
        morph_asset, pose_asset = out.manifest["assets"]

        dsf = dson.read_dson(morph_asset["path"])
        mod = dsf["modifier_library"][0]
        got = {d[0]: d[1:] for d in mod["morph"]["deltas"]["values"]}
        checks["morph_vertices"] = sorted(got) == sorted(expected)
        err = max(max(abs(a - b) for a, b in zip(got.get(i, (9, 9, 9)), d)) for i, d in expected.items())
        info["morph_delta_error_cm"] = err
        checks["morph_deltas"] = err < TOL_CM
        checks["morph_fields"] = (mod["parent"] == fig["source"]["geometry_url"] and mod["group"] == "/Morphs/Tests"
                                  and mod["channel"]["label"] == "Bulge" and mod["morph"]["vertex_count"] == 12
                                  and morph_asset["value"] == 1.0 and morph_asset["target_label"] == "Cube Figure")
        checks["morph_location"] = morph_asset["path"].endswith(
            "/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf") and \
            dsf["asset_info"]["id"] == "/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf"

        # the preset's channels, with what Daz adds, put every bone where Blender shows it
        duf = dson.read_dson(pose_asset["path"])
        values = {a["url"]: a["keys"][0][1] for a in duf["scene"]["animations"]}
        channels, _v = synth.daz_preset_pose(fig, preset_channels(fig, values))
        world = pose.world_matrices(fig["skeleton"], channels)
        worst = 0.0
        for b in fig["skeleton"]:
            head, _tail, end = posed_bone_points(arm, b["name"], b["end"])
            worst = max(worst, max_error([head, end], [axes.transform_point(world[b["name"]], b["center"]),
                                                       axes.transform_point(world[b["name"]], b["end"])]))
        info["pose_bone_error_cm"] = worst
        info["pose_channels"] = channels
        checks["pose_reproduced"] = worst < TOL_CM
        # a pose bone's location is in the bone's rest frame; `lower` (twist axis Y, no orientation) has Daz's axes
        info["lower_translation_cm"] = channels[0]["translation"]
        checks["pose_translation"] = max(abs(a - b) for a, b in zip(
            channels[0]["translation"], (1.0, -2.0, 0.5))) < TOL_CM

        # --- refusals: nothing is written ---
        content = os.path.join(tmp, "content-c")
        os.makedirs(content)
        pkg = os.path.join(tmp, "pkg-c")
        msg, wrote = refusal(exporter, mesh, content, pkg, key="Stretch")
        info["refuse_daz_name"] = msg
        checks["refuse_daz_morph_name"] = bool(msg) and "already a Daz morph" in msg and not wrote

        try:
            exporter.export_to_daz(bpy.context, mesh, content, os.path.join(content, "pkg"), shape_keys=["Bulge"])
            msg = None
        except exporter.ExportError_ as e:
            msg = str(e)
        checks["refuse_package_inside_content"] = bool(msg) and "outside the content directory" in msg

        def sort_reverse():
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.sort_elements(type="REVERSE", elements={"VERT"})
        edit_mode(mesh, sort_reverse)
        msg, wrote = refusal(exporter, mesh, content, pkg)
        info["refuse_order"] = msg
        checks["refuse_vertex_order"] = bool(msg) and "vertex order changed" in msg and not wrote

        exporter, mesh, arm = fresh(src)
        add_bulge(mesh)
        bm = bmesh.new()
        bm.from_mesh(mesh.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[11]], context="VERTS")
        bm.to_mesh(mesh.data)
        bm.free()
        msg, wrote = refusal(exporter, mesh, content, pkg)
        info["refuse_removed"] = msg
        checks["refuse_removed_vertices"] = bool(msg) and "11 vertices but the Daz figure has 12" in msg and \
            "removed" in msg and not wrote

        # an applied Subdivision (shape keys are lost when it is applied, then a new one is sculpted)
        exporter, mesh, arm = fresh(src)
        bpy.context.view_layer.objects.active = mesh
        mesh.shape_key_clear()
        for m in list(mesh.modifiers):
            if m.type == "SUBSURF":
                m.levels = 1
                bpy.ops.object.modifier_apply(modifier=m.name)
        mesh.shape_key_add(name="Basis", from_mix=False)
        mesh.shape_key_add(name="Bulge", from_mix=False).data[0].co.x += 0.01
        msg, wrote = refusal(exporter, mesh, content, pkg)
        info["refuse_subdivided"] = msg
        checks["refuse_subdivision"] = bool(msg) and "1 applied Subdivision level" in msg and not wrote

        exporter, mesh, arm = fresh(src)
        add_bulge(mesh)
        multires = mesh.modifiers.new("Multires", "MULTIRES")
        bpy.context.view_layer.objects.active = mesh
        sub = bpy.ops.object.multires_subdivide(modifier=multires.name, mode="CATMULL_CLARK")
        info["multires_subdivide"] = list(sub)
        msg, wrote = refusal(exporter, mesh, content, pkg)
        info["refuse_multires"] = msg
        checks["refuse_multires"] = sub == {"FINISHED"} and bool(msg) and "Multiresolution" in msg and not wrote

        # negative control: an unchanged mesh with the same key exports
        exporter, mesh, arm = fresh(src)
        add_bulge(mesh)
        msg, wrote = refusal(exporter, mesh, content, pkg)
        checks["control_exports"] = msg is None and wrote

        # a change still in Edit mode is exported (the exporter leaves Edit mode first)
        exporter, mesh, arm = fresh(src)
        add_bulge(mesh)
        mesh.active_shape_key_index = list(mesh.data.shape_keys.key_blocks.keys()).index("Bulge")
        for o in bpy.context.view_layer.objects.selected:
            o.select_set(False)
        bpy.context.view_layer.objects.active = mesh
        mesh.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(mesh.data)
        bm.verts.ensure_lookup_table()
        bm.verts[1].co.x += 0.02  # 2 cm along Daz +X, on the active key
        bmesh.update_edit_mesh(mesh.data)
        content_e = os.path.join(tmp, "content-e")
        os.makedirs(content_e)
        r = exporter.export_to_daz(bpy.context, mesh, content_e, os.path.join(tmp, "pkg-e"), shape_keys=["Bulge"],
                                   export_pose=False)
        got = {d[0]: d[1:] for d in dson.read_dson(r["assets"][0]["path"])["modifier_library"][0]["morph"]["deltas"]["values"]}
        info["edit_mode_delta_v1"] = got.get(1)
        checks["edit_mode_change_exported"] = 1 in got and abs(got[1][0] - 2.0) < TOL_CM and mesh.mode == "OBJECT"

    _ext.finish(args, checks, info)


main()
