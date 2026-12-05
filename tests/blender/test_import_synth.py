"""Import the generated cube package with the installed extension and check what Blender builds.

Run: python -I tools/blender_run.py tests/blender/test_import_synth.py
No Daz content involved (dbb_format.synth).
"""

import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import axes, package, synth  # noqa: E402

TOL_CM = 1e-4


def expected_posed(fig):
    """Linear blend skinning of the rest shape with shape keys at their values (what Daz shows)."""
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    for m in fig["morphs"]:
        for i, dx, dy, dz in m["deltas"]:
            verts[i][0] += m["value"] * dx
            verts[i][1] += m["value"] * dy
            verts[i][2] += m["value"] * dz
    world = {p["bone"]: p["world_matrix"] for p in fig["pose"]}
    out = [[0.0, 0.0, 0.0] for _ in verts]
    for bone, entries in fig["skin"]["weights"].items():
        for i, w in entries:
            q = axes.transform_point(world[bone], verts[i])
            for k in range(3):
                out[i][k] += w * q[k]
    return verts, out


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

    bpy.context.view_layer.update()
    world = {p["bone"]: p["world_matrix"] for p in fig["pose"]}
    worst = 0.0
    for b in fig["skeleton"]:
        head, tail, end = posed_bone_points(arm, b["name"], b["end"])
        w = world[b["name"]]
        worst = max(worst, max_error([head, tail, end], [
            axes.transform_point(w, b["center"]),
            axes.transform_point(w, importer.rest_tail_daz(b)),
            axes.transform_point(w, b["end"]),
        ]))
    info["bone_error_cm"] = worst
    checks["bones_posed"] = worst < TOL_CM

    rest, posed = expected_posed(fig)
    err = max_error(evaluated_vertices(mesh_obj), posed)
    info["posed_vertex_error_cm"] = err
    checks["vertices_posed"] = err < TOL_CM
    arm.data.pose_position = "REST"
    err = max_error(evaluated_vertices(mesh_obj), rest)
    info["rest_vertex_error_cm"] = err
    checks["vertices_rest"] = err < TOL_CM

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
