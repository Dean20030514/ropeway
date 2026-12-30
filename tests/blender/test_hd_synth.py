# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""HD shapes on the generated cube (plan item 8.3): the cube gets a Multires modifier at the HD level instead of the
Subdivision Surface one, Blender's subdivided faces are exactly Daz's (subd.faces_at) through subd.blender_order(), the
top level is at the file's points (bump included) at rest, shape keys still pass the "Blender to Daz" mesh check (a
Multires modifier of another name does not), a geograft target keeps Subdivision Surface with a warning, and an update of
the shape leaves the HD detail and says so (plan item 153). Negative controls: the order with every edge reversed gives other faces; reshaping in the pose instead of at rest puts the shape
off.

Run: cargo xtask blender-run --version all tests/blender/test_hd_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import os
import sys
import tempfile

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import hd, package, subd  # noqa: E402

TOL_CM = 1e-4
LEVEL = 2


def evaluated(obj):
    """(points n x 3 in cm, faces as frozensets) of obj as evaluated now."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(3 * len(me.vertices), dtype=np.float32)
    me.vertices.foreach_get("co", co)
    loops = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", loops)
    sizes = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("loop_total", sizes)
    ev.to_mesh_clear()
    faces = {frozenset(f) for f in loops.reshape(-1, 4).tolist()} if (sizes == 4).all() else set()
    return co.reshape(-1, 3) * 100.0, faces


def daz_faces(rec, perm):
    flat = subd.faces_at(rec["mesh"]["faces"], rec["mesh"]["vertex_count"], LEVEL)
    return {frozenset(perm[i] for i in flat[c:c + 4]) for c in range(0, len(flat), 4)}


def at_rest(arm):
    saved = [(pb, pb.matrix_basis.copy()) for pb in arm.pose.bones]
    for pb, _ in saved:
        pb.matrix_basis.identity()
    return saved


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(hd_level=LEVEL)
    rec = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        synth.write_cube_hd(tmp, objects)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(tmp, bpy.context)  # posed as in Daz (upper at 30)
        info["warnings"] = report["warnings"]
        info["hd_report"] = report["objects"]["CubeFigure"].get("hd")
        info["timings"] = report["timings"]
        cube = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        hdshape = importer.hdshape
        mod = cube.modifiers.get(hdshape.MODIFIER)
        checks["modifiers"] = [m.type for m in cube.modifiers] == ["ARMATURE", "MULTIRES"] and \
            mod.total_levels == LEVEL and mod.render_levels == LEVEL and mod.sculpt_levels == LEVEL
        # "Blender to Daz" still writes shape keys as morphs with the import's own Multires modifier, not with another
        exporter = importlib.import_module(importer.__package__ + ".exporter")

        def refused():
            try:
                exporter.check_mesh(cube)
                return None
            except exporter.dson.MorphMismatch as e:
                return str(e)
        info["check_mesh_hd"] = refused()
        mod.name = "Multires"
        info["check_mesh_renamed"] = refused()
        mod.name = hdshape.MODIFIER
        checks["morph_export_allowed"] = info["check_mesh_hd"] is None and "Multiresolution" in (
            info["check_mesh_renamed"] or "")
        checks["report"] = bool(info["hd_report"]) and info["hd_report"]["max_error_cm"] < TOL_CM and \
            info["hd_report"]["vertices"] == rec["hd"]["vertex_count"] and \
            not [x for x in report["warnings"] if "HD" in x]

        edges = [tuple(e.vertices) for e in cube.data.edges]
        faces, nv = rec["mesh"]["faces"], rec["mesh"]["vertex_count"]
        perm = subd.blender_order(faces, nv, edges, LEVEL)
        want = np.frombuffer(hd.to_blender(hd.read(tmp, rec), perm), dtype=np.float32).reshape(-1, 3) * 100.0

        saved = at_rest(arm)
        shown = mod.levels
        mod.levels = LEVEL
        got, got_faces = evaluated(cube)
        # Blender's subdivided faces are Daz's, renumbered by the order: the order is right (corners pin each grid)
        checks["faces_match"] = len(got_faces) == 4 ** LEVEL * len(faces) and got_faces == daz_faces(rec, perm)
        info["rest_error_cm"] = float(np.linalg.norm(got - want, axis=1).max()) if got.shape == want.shape else None
        checks["rest_positions"] = info["rest_error_cm"] is not None and info["rest_error_cm"] < TOL_CM
        s, table, _ = subd.grid(faces, nv, LEVEL)
        w = s + 1
        top = table[(1 * w + s // 2) * w + s // 2]  # face 1 (the top) at its centre: the bump
        info["bump_top_cm"] = float(got[perm[top], 2])
        checks["bump"] = abs(info["bump_top_cm"] - (22.5 + synth.HD_BUMP_CM)) < TOL_CM

        # negative controls: every Blender edge reversed gives other faces; reshaped in the pose, the shape is off at
        # rest (the rest pose matters); then reshaped at rest again
        reversed_perm = subd.blender_order(faces, nv, [(b, a) for a, b in edges], LEVEL)
        checks["negative_reversed_edges"] = got_faces != daz_faces(rec, reversed_perm)
        for pb, mb in saved:
            pb.matrix_basis = mb
        hdshape.reshape(bpy.context, cube, rec, tmp, rig=None)  # in the pose
        saved = at_rest(arm)
        got_posed, _ = evaluated(cube)
        info["negative_posed_reshape_error_cm"] = float(np.linalg.norm(got_posed - want, axis=1).max())
        checks["negative_posed_reshape"] = info["negative_posed_reshape_error_cm"] > 0.1
        for pb, mb in saved:
            pb.matrix_basis = mb
        again = hdshape.reshape(bpy.context, cube, rec, tmp, rig=arm)
        checks["reshaped_again"] = again["max_error_cm"] < TOL_CM
        mod.levels = shown

        # an update of the shape (plan item 153): the detail stays and the report says so, whether the package brings the
        # figure's HD shape or not; nothing about it for a figure that has none
        def updated(level):
            with tempfile.TemporaryDirectory() as tmp3:
                manifest3, objects3 = synth.cube_figure_package(hd_level=level)
                package.write_package(tmp3, manifest3, objects3)
                if level:
                    synth.write_cube_hd(tmp3, objects3)
                r = importer.import_package(tmp3, bpy.context, update_figure=True)
            return r.get("update"), [x for x in r["warnings"] if "HD" in x], [x for x in r["notes"] if "HD" in x]
        info["update"] = {"with": updated(LEVEL), "without": updated(0)}
        cube.modifiers.remove(mod)
        info["update"]["none"] = updated(0)
        said = ["Cube Figure: Daz's HD detail is not updated; import the figure again to get what Daz Studio has now"]
        checks["update_says_hd_stays"] = info["update"]["with"] == info["update"]["without"] == ("shape", said, said)
        checks["negative_update_without_hd"] = info["update"]["none"] == ("shape", [], [])

        # a geograft target keeps Subdivision Surface (the weld comes before it), with a warning
        manifest2, objects2 = synth.cube_figure_package(graft=True, hd_level=LEVEL)
        with tempfile.TemporaryDirectory() as tmp2:
            package.write_package(tmp2, manifest2, objects2)
            synth.write_cube_hd(tmp2, objects2)
            r2 = importer.import_package(tmp2, bpy.context)
        cube2 = bpy.data.objects[r2["objects"]["CubeFigure"]["object"]]
        info["graft_warnings"] = r2["warnings"]
        checks["graft_target_skips_hd"] = "MULTIRES" not in [m.type for m in cube2.modifiers] and \
            "SUBSURF" in [m.type for m in cube2.modifiers] and any("HD shape not used" in x for x in r2["warnings"])

    _ext.finish(args, checks, info)


main()
