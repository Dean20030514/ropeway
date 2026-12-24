# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Import the generated cube package with the installed extension and check what Blender builds.

Run: cargo xtask blender-run tests/blender/test_import_synth.py
No Daz content involved (crates/dbb-synth).
"""

import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import bone_error, daz_skinned, evaluated_vertices, max_error  # noqa: E402
from dbb_format import formula, package, pose  # noqa: E402

TOL_CM = 1e-4
TOL_VALUE = 1e-6


def control_values(fig, channels):
    """Every control's value for the Daz rotation channels in `channels` (spec/FORMAT.md "Controls")."""
    rot = {c["bone"]: c["rotation"] for c in channels}
    return formula.evaluate({c["id"]: c for c in fig["controls"]},
                            lambda s: rot[s["bone"]]["xyz".index(s["axis"])])


def posed_channels(fig, rotations):
    """Pose channels with the given rotations, driven channels set by their controls, and world matrices."""
    channels = [dict(c, rotation=list(rotations.get(c["bone"], c["rotation"]))) for c in fig["pose"]]
    values = control_values(fig, channels)
    by_bone = {c["bone"]: c for c in channels}
    for d in fig["driven_channels"]:
        by_bone[d["bone"]][d["channel"]]["xyz".index(d["axis"])] = values[d["control"]]
    world = pose.world_matrices(fig["skeleton"], channels)
    for c in channels:
        c["world_matrix"] = [list(r) for r in world[c["bone"]]]
    return channels


def expected_posed(fig, channels=None):
    """Linear blend skinning of the rest shape with shape keys at their values and correctives at their controls'
    values (what Daz shows)."""
    channels = channels or fig["pose"]
    values = control_values(fig, channels)
    return daz_skinned(fig, {p["bone"]: p["world_matrix"] for p in channels},
                       lambda m: values[m["control"]] if m["kind"] == "corrective" else m["value"])


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package()
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        r = bpy.ops.import_scene.dbb_package(filepath=os.path.join(tmp, "manifest.json"))
        checks["operator_finished"] = r == {"FINISHED"}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(tmp, bpy.context)
    info["warnings"] = report["warnings"]
    fig = objects["CubeFigure"]
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh_obj = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    hat = bpy.data.objects[report["objects"]["Hat"]["object"]]

    checks["vertex_count"] = len(mesh_obj.data.vertices) == fig["mesh"]["vertex_count"]
    checks["shape_key_value"] = abs(mesh_obj.data.shape_keys.key_blocks["Stretch"].value - 0.5) < 1e-6
    checks["armature_modifier_first"] = [m.type for m in mesh_obj.modifiers] == ["ARMATURE", "SUBSURF"]
    checks["subdivision_levels"] = (mesh_obj.modifiers["Subdivision"].levels,
                                    mesh_obj.modifiers["Subdivision"].render_levels) == (1, 2)
    checks["materials"] = [m["dbb_shader"] for m in mesh_obj.data.materials] == ["PBRSkin", "Iray Uber"]
    checks["missing_texture_reported"] = any("cap_base.png" in w for w in report["warnings"])
    checks["uv_layer"] = mesh_obj.data.uv_layers.active.name == "Default"
    checks["hat_parented"] = hat.parent == arm
    checks["metadata"] = mesh_obj["dbb_geometry_url"] == fig["source"]["geometry_url"]
    checks["pose_model_matches"] = report["pose_deviation_cm"]["CubeFigure"] < 1e-9

    # bones: Daz rotation channels land in Blender Euler channels (relabelled axes)
    upper = arm.pose.bones["upper"]
    checks["upper_rotation_mode"] = upper.rotation_mode == "YXZ"
    checks["upper_euler_holds_daz_x"] = abs(upper.rotation_euler[1] - math.radians(30.0)) < 1e-5 and \
        abs(upper.rotation_euler[0]) < 1e-5 and abs(upper.rotation_euler[2]) < 1e-5
    checks["lower_rotation_mode"] = arm.pose.bones["lower"].rotation_mode == "YZX"

    def bones_error(channels):
        bpy.context.view_layer.update()
        return bone_error(arm, fig["skeleton"], {p["bone"]: p["world_matrix"] for p in channels}, importer)

    info["bone_error_cm"] = bones_error(fig["pose"])
    checks["bones_posed"] = info["bone_error_cm"] < TOL_CM

    _, posed = expected_posed(fig)
    err = max_error(evaluated_vertices(mesh_obj), posed)
    info["posed_vertex_error_cm"] = err
    checks["vertices_posed"] = err < TOL_CM

    # pose-driven corrective and driven channel (plan item 6): values as Daz computes them, also after re-posing
    bones = {b["name"]: b for b in fig["skeleton"]}
    kb = mesh_obj.data.shape_keys.key_blocks["BendFix"]

    def key_value(name):
        bpy.context.view_layer.update()
        key = mesh_obj.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return key.key_blocks[name].value

    def daz_rotation(bone, axis):
        bpy.context.view_layer.update()
        idx, sign = importer.channel_map(bones[bone])[axis]
        ev = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return sign * math.degrees(ev.pose.bones[bone].rotation_euler[idx])

    info["drivers"] = report["objects"]["CubeFigure"].get("drivers")
    checks["drivers_made"] = {k: v for k, v in info["drivers"].items() if v} == {"correctives": 1, "channels": 1}
    expressions = {fc.data_path: fc.driver.expression for fc in mesh_obj.data.shape_keys.animation_data.drivers}
    expressions.update({f"{fc.data_path}[{fc.array_index}]": fc.driver.expression
                        for fc in arm.animation_data.drivers})
    info["expressions"] = expressions
    for label, rotations in (("imported", {}), ("reposed", {"upper": [60.0, 0.0, 0.0]})):
        if rotations:
            idx, sign = importer.channel_map(bones["upper"])["x"]
            arm.pose.bones["upper"].rotation_euler[idx] = sign * math.radians(rotations["upper"][0])
        channels = posed_channels(fig, rotations)
        values = control_values(fig, channels)
        got = key_value("BendFix")
        info[f"{label}_bendfix"] = [got, values["BendFix:Value"]]
        checks[f"{label}_corrective_value"] = abs(got - values["BendFix:Value"]) < TOL_VALUE \
            and values["BendFix:Value"] > 0.1
        got = daz_rotation("tip", "x")
        info[f"{label}_tip_x"] = [got, values["tip:XRotate"]]
        checks[f"{label}_driven_channel"] = abs(got - values["tip:XRotate"]) < 1e-4
        err = bones_error(channels)
        info[f"{label}_bone_error_cm"] = err
        checks[f"{label}_bones"] = err < TOL_CM
        err = max_error(evaluated_vertices(mesh_obj), expected_posed(fig, channels)[1])
        info[f"{label}_vertex_error_cm"] = err
        checks[f"{label}_vertices"] = err < TOL_CM
    reposed = channels

    # rest position: Daz's rest shape, correctives at their values for the rest pose
    rest = expected_posed(fig, posed_channels(fig, {b: [0.0, 0.0, 0.0] for b in bones}))[0]
    arm.data.pose_position = "REST"
    err = max_error(evaluated_vertices(mesh_obj), rest)
    info["rest_vertex_error_cm"] = err
    checks["vertices_rest"] = err < TOL_CM
    arm.data.pose_position = "POSE"

    # negative controls: without the drivers the same checks fail
    kb.driver_remove("value")
    kb.value = 0.0
    err = max_error(evaluated_vertices(mesh_obj), expected_posed(fig, reposed)[1])
    info["negative_vertex_error_cm"] = err
    checks["negative_without_corrective_fails"] = err > 100 * TOL_CM
    idx, _ = importer.channel_map(bones["tip"])["x"]
    arm.pose.bones["tip"].driver_remove("rotation_euler", idx)
    arm.pose.bones["tip"].rotation_euler[idx] = 0.0
    err = bones_error(reposed)
    info["negative_bone_error_cm"] = err
    checks["negative_without_driven_channel_fails"] = err > 100 * TOL_CM

    checks.update(shape_keys_exact())
    _ext.finish(args, checks, info)


def shape_keys_exact():
    """Plan item 15.2: the coordinates put_shape_key gives a shape key (arrays.key_coordinates since plan item 29.2,
    importer.key_coordinates before) are the float32 it got before (a delta at a time through axes.vector_to_blender,
    a list of doubles handed to foreach_set), bit for bit."""
    from array import array
    import random
    from dbb_format import arrays, axes
    rnd = random.Random(1502)
    n = 3000
    points = [[rnd.uniform(-90, 90), rnd.uniform(0, 180), rnd.uniform(-40, 40)] for _ in range(n)]
    deltas = [[i, rnd.uniform(-2, 2), rnd.uniform(-2, 2), rnd.uniform(-2, 2)] for i in rnd.sample(range(n), 1200)]
    deltas += [[i, 1e-7, -0.0, 3.0] for i in sorted(set(range(n)) - {d[0] for d in deltas})[:50]]
    me = bpy.data.meshes.new("exact")
    me.vertices.add(n)
    obj = bpy.data.objects.new("exact", me)
    basis = [c for p in points for c in axes.point_to_blender(p)]
    old = list(basis)
    s = axes.DAZ_TO_BLENDER_SCALE
    for i, dx, dy, dz in deltas:  # importer.put_shape_key before plan item 15.2
        bx, by, bz = axes.vector_to_blender((dx * s, dy * s, dz * s))
        old[i * 3] += bx
        old[i * 3 + 1] += by
        old[i * 3 + 2] += bz
    got = {}
    for name, co in (("old", old), ("new", arrays.key_coordinates(basis, deltas))):
        kb = obj.shape_key_add(name=name, from_mix=False)
        kb.data.foreach_set("co", co)
        back = array("f", bytes(4 * 3 * n))
        kb.data.foreach_get("co", back)
        got[name] = back.tobytes()
    nudged = list(deltas)
    nudged[0] = [nudged[0][0], nudged[0][1] + 1e-4, nudged[0][2], nudged[0][3]]  # 1e-6 m: above float32's step
    off = arrays.key_coordinates(basis, nudged).tobytes()
    bpy.data.objects.remove(obj)
    return {"shape_keys_exact": got["old"] == got["new"],
            "negative_shape_key_nudged_differs": off != got["new"]}


main()
