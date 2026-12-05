"""Hair strands on the generated cube (plan item 8.2): the hair curves have the file's strands and points at rest, the
strands on the cube's top face move rigidly with the `upper` bone when posed and with the Stretch shape key, roots on
a side face that bends stay on it, with the cube subdivided (the binding reads vertices from before subdivision);
materials, radius, one surface for Cycles and EEVEE, and EEVEE's ray tracing switched on.

Run: python -I tools/blender_run.py --version all tests/blender/test_strands_synth.py
No Daz content involved (dbb_format.synth).
"""

import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes, package, synth  # noqa: E402

TOL_CM = 1e-4
TOP = 9  # the first 9 strands stand on the top face (all `upper`, weight 1)


def curve_points(obj):
    """Evaluated points of a curves object, world space, Blender metres."""
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pos = ev.data.attributes["position"]
    flat = [0.0] * (3 * len(pos.data))
    pos.data.foreach_get("vector", flat)
    mw = ev.matrix_world
    return [mw @ Vector(flat[i:i + 3]) for i in range(0, len(flat), 3)]


def mesh_vertices(obj, subdivision):
    saved = []
    if not subdivision:
        for m in obj.modifiers:
            if m.type == "SUBSURF" and m.show_viewport:
                m.show_viewport = False
                saved.append(m)
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    out = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    for m in saved:
        m.show_viewport = True
    return out


def err_cm(a, b):
    return max((p - q).length for p, q in zip(a, b)) * 100.0 if len(a) == len(b) and a else float("inf")


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(hair=True)
    counts, mats, points = synth.cube_hair_strands()
    starts = [sum(counts[:i]) for i in range(len(counts))]
    rest = [Vector(axes.point_to_blender(points[i:i + 3])) for i in range(0, len(points), 3)]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        synth.write_cube_hair(tmp, objects)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(tmp, bpy.context)  # subdivided, the cube posed as in Daz (upper at 30)
        info["warnings"] = report["warnings"]
        info["strands_report"] = report["objects"]["CubeHair"].get("strands")
        hair = bpy.data.objects[report["objects"]["CubeHair"]["object"]]
        cube = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        hair_mod = importer.hair
        cd = hair.data
        checks["curves"] = hair.type == "CURVES" and [len(c.points) for c in cd.curves] == counts
        # POLY like Daz's polylines (Catmull-Rom would be drawn 12 times denser in EEVEE)
        curve_type = cd.attributes.get("curve_type")
        types = [0] * len(counts)
        if curve_type is not None:
            curve_type.data.foreach_get("value", types)
        checks["poly"] = curve_type is not None and set(types) == {1}
        checks["modifiers"] = [m.name for m in hair.modifiers] == [hair_mod.STRANDS_MODIFIER] and \
            [m.name for m in cube.modifiers][-2:] == [hair_mod.ANCHOR_MODIFIER, "Subdivision"]
        mi = [0] * len(counts)
        cd.attributes["material_index"].data.foreach_get("value", mi)
        radius = [0.0] * len(rest)
        cd.attributes["radius"].data.foreach_get("value", radius)
        checks["materials"] = mi == mats and [m.name.split(".")[0] for m in cd.materials] == ["HairA", "HairB"]
        # HairA "Line Start/End Width (mm)" 0.2/0.05, HairB (strand 1) "Line Start/End Width" 0.3/0.1: half, in metres
        b0 = counts[0]
        checks["radius"] = abs(radius[0] - 0.0001) < 1e-9 and abs(radius[counts[0] - 1] - 0.000025) < 1e-9 and \
            abs(radius[b0] - 0.00015) < 1e-9 and abs(radius[b0 + counts[1] - 1] - 0.00005) < 1e-9
        # one set of surface nodes for Cycles and EEVEE, no Principled Hair BSDF (plan item 8.2, 2026-12-05), and EEVEE's
        # ray tracing switched on by the import
        outputs = [n.target for m in cd.materials for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
        checks["surface_for_all_engines"] = outputs == ["ALL"] * len(cd.materials) and not any(
            n.bl_idname == "ShaderNodeBsdfHairPrincipled" for m in cd.materials for n in m.node_tree.nodes)
        info["scene"] = report.get("scene", {})
        checks["eevee_raytracing"] = bpy.context.scene.eevee.use_raytracing and \
            info["scene"].get("eevee_use_raytracing") == [False, True]
        sr = info["strands_report"] or {}
        checks["root_distance"] = abs(sr.get("root_distance_max_cm", 0.0) - 0.2) < 1e-4

        upper = arm.pose.bones["upper"]

        def rigid():
            """Where the top strands belong: the rest points carried by `upper`'s deformation (weight 1)."""
            deform = arm.matrix_world @ upper.matrix @ upper.bone.matrix_local.inverted() @ arm.matrix_world.inverted()
            return deform

        def top_check(label, shift=Vector()):
            got = curve_points(hair)
            deform = rigid()
            n = starts[TOP]
            want = [deform @ (p + shift) for p in rest[:n]]
            e = err_cm(got[:n], want)
            info[f"{label}_top_error_cm"] = e
            checks[f"{label}_top_rigid"] = e < TOL_CM
            return got

        def side_check(label):
            """Roots of the side strands: on their triangle of the deformed (unsubdivided) cube."""
            got = curve_points(hair)
            verts = mesh_vertices(cube, subdivision=False)
            tri = {}
            for name in hair_mod.TRIANGLE:
                vals = [0] * len(counts)
                cd.attributes[name].data.foreach_get("value", vals)
                tri[name] = vals
            bary = [0.0] * (3 * len(counts))
            cd.attributes[hair_mod.BARY].data.foreach_get("vector", bary)
            errs = []
            for s in range(TOP, len(counts)):
                if s == len(counts) - 1:
                    continue  # rooted 0.2 cm off the face: not on it
                w = bary[3 * s:3 * s + 3]
                want = sum((verts[tri[n][s]] * w[k] for k, n in enumerate(hair_mod.TRIANGLE)), Vector())
                errs.append((got[starts[s]] - want).length * 100.0)
            info[f"{label}_side_root_error_cm"] = max(errs)
            checks[f"{label}_side_roots"] = max(errs) < TOL_CM

        top_check("imported")
        side_check("imported")

        # another pose, then the shape key: the strands follow
        idx, sign = importer.channel_map(next(b for b in objects["CubeFigure"]["skeleton"] if b["name"] == "upper"))["x"]
        upper.rotation_euler[idx] = sign * math.radians(70.0)
        top_check("posed")
        side_check("posed")
        cube.data.shape_keys.key_blocks["Stretch"].value = 1.0
        top_check("stretched", Vector(axes.point_to_blender((0.0, 2.5, 0.0))))
        cube.data.shape_keys.key_blocks["Stretch"].value = 0.5

        # at rest (every channel at 0, so the corrective is off too) the curves are where the file puts them
        upper.rotation_euler[idx] = 0.0
        info["rest_error_cm"] = err_cm(curve_points(hair), rest)
        checks["rest_positions"] = info["rest_error_cm"] < TOL_CM
        upper.rotation_euler[idx] = sign * math.radians(70.0)

        # negative controls: the subdivided positions instead of the anchors (what the vertex indices would point at
        # without them), and without the modifier (strands left at rest)
        name_node = next(n for n in hair.modifiers[0].node_group.nodes
                         if n.bl_idname == "GeometryNodeInputNamedAttribute"
                         and n.inputs["Name"].default_value == hair_mod.ANCHOR)
        name_node.inputs["Name"].default_value = "position"
        info["negative_no_anchor_error_cm"] = err_cm(curve_points(hair)[:starts[TOP]],
                                                     [rigid() @ p for p in rest[:starts[TOP]]])
        name_node.inputs["Name"].default_value = hair_mod.ANCHOR
        hair.modifiers[0].show_viewport = False
        info["negative_no_modifier_error_cm"] = err_cm(curve_points(hair)[:starts[TOP]],
                                                       [rigid() @ p for p in rest[:starts[TOP]]])
        hair.modifiers[0].show_viewport = True
        checks["negative_controls"] = info["negative_no_anchor_error_cm"] > 0.1 and \
            info["negative_no_modifier_error_cm"] > 0.1
        top_check("restored")

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
