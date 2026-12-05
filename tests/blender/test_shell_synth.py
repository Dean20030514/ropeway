"""Geometry shells on the generated cube (plan item 8.2): the paint shell draws the cube as it is deformed, pushed out
along the vertex normals by its offset, without the faces of the hidden Cap material, with its own material; it
follows a new pose and a shape key, and the cube's subdivision.

Run: python -I tools/blender_run.py --version all tests/blender/test_shell_synth.py
No Daz content involved (dbb_format.synth).
"""

import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import max_error  # noqa: E402
from dbb_format import axes, package, synth  # noqa: E402

TOL_CM = 1e-4


def evaluated(obj, without_subdivision=True):
    """(vertices in Daz cm, vertex normals as Daz unit vectors, faces, material name per face) of the evaluated mesh,
    with every subdivision modifier in the scene off when asked."""
    saved = []
    if without_subdivision:
        for o in bpy.data.objects:
            for m in o.modifiers:
                if m.type == "SUBSURF" and m.show_viewport:
                    m.show_viewport = False
                    saved.append(m)
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world
        rot = mw.to_3x3()
        verts = [axes.point_to_daz(tuple(mw @ v.co)) for v in me.vertices]
        normals = [axes.vector_to_daz(tuple((rot @ n.vector).normalized())) for n in me.vertex_normals]
        faces = [list(p.vertices) for p in me.polygons]
        names = [me.materials[p.material_index].name if me.materials else None for p in me.polygons]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return verts, normals, faces, names


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(shell=True)
    cube_rec = objects["CubeFigure"]
    skin_faces = [f for f, m in zip(cube_rec["mesh"]["faces"], cube_rec["mesh"]["face_materials"]) if m == 0]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(tmp, bpy.context)
        info["warnings"] = report["warnings"]
        info["shell_report"] = report["objects"]["CubePaint"].get("shell")
        cube = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        paint = bpy.data.objects[report["objects"]["CubePaint"]["object"]]
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        checks["shell_modifier"] = [m.name for m in paint.modifiers] == [importer.SHELL_MODIFIER] and \
            paint["dbb_shell_target"] == cube and len(paint.data.vertices) == 0
        checks["shell_materials"] = [m.name.split(".")[0] for m in paint.data.materials] == ["Skin", "Cap"]

        def shell_checks(label, without_subdivision=True):
            verts, _, faces, names = evaluated(paint, without_subdivision)
            cube_verts, cube_normals, cube_faces, _ = evaluated(cube, without_subdivision)
            info[f"{label}_counts"] = [len(verts), len(faces), len(cube_verts), len(cube_faces)]
            checks[f"{label}_vertex_count"] = len(verts) == len(cube_verts) > 0
            want = [[p + synth.SHELL_OFFSET_CM * n for p, n in zip(v, nv)] for v, nv in zip(cube_verts, cube_normals)]
            err = max_error(verts, want) if len(verts) == len(want) else float("inf")
            info[f"{label}_error_cm"] = err
            checks[f"{label}_pushed_along_normals"] = err < TOL_CM
            # the faces of the Skin material only, each with the shell's own Skin material
            if without_subdivision:
                checks[f"{label}_hidden_faces_gone"] = sorted(map(sorted, faces)) == sorted(map(sorted, skin_faces))
            else:
                checks[f"{label}_hidden_faces_gone"] = 0 < len(faces) < len(cube_faces)
            checks[f"{label}_shell_material"] = set(names) == {paint.data.materials[0].name}
            return err

        shell_checks("imported")
        shell_checks("imported_subdivided", without_subdivision=False)

        # the cube's own materials replaced (by a user, or a render test's masks): the shell stays, with its material
        saved_mats = list(cube.data.materials)
        for i in range(len(cube.data.materials)):
            cube.data.materials[i] = bpy.data.materials.new(f"Replacement{i}")
        shell_checks("target_material_replaced")
        for i, m in enumerate(saved_mats):
            cube.data.materials[i] = m

        # a new pose and a shape key: the shell follows
        idx, sign = importer.channel_map(next(b for b in cube_rec["skeleton"] if b["name"] == "upper"))["x"]
        arm.pose.bones["upper"].rotation_euler[idx] = sign * math.radians(70.0)
        cube.data.shape_keys.key_blocks["Stretch"].value = 1.0
        shell_checks("reposed")

        # negative controls: without the push the shell lies on the cube; without the modifier there is nothing
        scale = next(n for n in paint.modifiers[0].node_group.nodes if n.bl_idname == "ShaderNodeVectorMath")
        saved = scale.inputs["Scale"].default_value
        scale.inputs["Scale"].default_value = 0.0
        verts, *_ = evaluated(paint)
        cube_verts, *_ = evaluated(cube)
        gap = max_error(verts, cube_verts)
        info["negative_no_push_gap_cm"] = gap
        scale.inputs["Scale"].default_value = saved
        bpy.context.view_layer.update()
        err = shell_checks("restored")
        checks["negative_no_push"] = gap < TOL_CM and err < TOL_CM
        paint.modifiers[0].show_viewport = False
        verts, *_ = evaluated(paint)
        checks["negative_without_modifier"] = len(verts) == 0
        paint.modifiers[0].show_viewport = True

    # a hidden face group: both materials shown, the Lower group hidden -> only the Upper faces (all Cap), with the
    # shell's material for Cap
    objects["CubePaint"]["shell"].update(materials=[0, 1], face_groups=[False, True])
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(tmp, bpy.context, subdivision=False)
        paint = bpy.data.objects[report["objects"]["CubePaint"]["object"]]
        _, _, faces, names = evaluated(paint)
        upper = [f for f, g in zip(cube_rec["mesh"]["faces"], cube_rec["mesh"]["face_group_indices"]) if g == 1]
        info["face_group_faces"] = [len(faces), sorted(set(names))]
        checks["face_group_hidden"] = sorted(map(sorted, faces)) == sorted(map(sorted, upper)) and \
            set(names) == {paint.data.materials[1].name}

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
