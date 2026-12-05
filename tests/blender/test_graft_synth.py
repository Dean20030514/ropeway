"""Geografts on the generated cube (plan item 8.1): the cap graft is welded into the cube as Daz draws it (paired
vertices at the cube's, the hidden face left out, normals across the seam), its correctives follow the pose (its own
formula, and the cube's corrective it follows), and a shape key goes back to Daz as a morph of the same name on both
objects.

Run: python -I tools/blender_run.py --version all tests/blender/test_graft_synth.py
No Daz content involved (dbb_format.synth).
"""

import importlib
import math
import os
import sys
import tempfile

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import axes, dson, package, synth  # noqa: E402

TOL_CM = 1e-4
TOL_NORMAL_DEG = 1.0
HIDDEN = (8, 9, 10, 11)  # the cube's top face, which the cap hides


def evaluated(obj, without_subdivision=True):
    """(vertices in Daz cm, faces, vertex normals, {attribute: corner values}, material names) of the evaluated mesh."""
    saved = []
    if without_subdivision:
        for m in obj.modifiers:
            if m.type == "SUBSURF" and m.show_viewport:
                m.show_viewport = False
                saved.append(m)
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        verts = [axes.point_to_daz(tuple(ev.matrix_world @ v.co)) for v in me.vertices]
        faces = [list(p.vertices) for p in me.polygons]
        normals = [tuple(n.vector) for n in me.vertex_normals]
        uvs = {}
        for name in ("Default", "Cap UV"):
            attr = me.attributes.get(name)
            if attr is not None and attr.domain == "CORNER":
                uvs[name] = [tuple(d.vector) for d in attr.data]
        mats = [m.name if m else None for m in me.materials]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return verts, faces, normals, uvs, mats


def normals_of(verts_daz, faces):
    """Vertex normals Blender computes for a mesh (Daz cm in, Blender axes out)."""
    me = bpy.data.meshes.new("dbb_normals")
    me.from_pydata([axes.point_to_blender(v) for v in verts_daz], [], faces)
    me.shade_smooth()
    me.update()
    out = [tuple(n.vector) for n in me.vertex_normals]
    bpy.data.meshes.remove(me)
    return out


def angle_deg(a, b):
    a, b = Vector(a).normalized(), Vector(b).normalized()
    return math.degrees(a.angle(b, 0.0))


def fresh(pkg_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    report = importer.import_package(pkg_dir, bpy.context)
    cube = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    cap = bpy.data.objects[report["objects"]["CubeCap"]["object"]]
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    return importer, exporter, report, cube, cap, arm


def morph_assets(manifest):
    out = {}
    for a in manifest["assets"]:
        dsf = dson.read_dson(a["path"])
        mod = dsf["modifier_library"][0]
        out[a["target_label"]] = (a, mod, {d[0]: tuple(d[1:]) for d in mod["morph"]["deltas"]["values"]})
    return out


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(graft=True)
    cap_rec = objects["CubeCap"]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)
        importer, exporter, report, cube, cap, arm = fresh(src)
        info["warnings"] = report["warnings"]
        info["graft_report"] = report["objects"]["CubeCap"].get("graft")

        # --- import: one welded mesh on the cube, the cap object hidden ---
        checks["cube_modifiers"] = [m.type for m in cube.modifiers] == ["ARMATURE", "NODES", "SUBSURF"]
        checks["cap_modifiers"] = [m.type for m in cap.modifiers] == ["ARMATURE"]
        checks["cap_hidden"] = cap.hide_get() and cap.hide_render and cap["dbb_graft_target"] == cube
        checks["cap_keeps_its_vertices"] = len(cap.data.vertices) == 5 and len(cube.data.vertices) == 12

        def weld_checks(label):
            verts, faces, normals, uvs, mats = evaluated(cube)
            gn = cube.modifiers["Daz Geografts"]
            gn.show_viewport = False
            own = evaluated_vertices(cube)
            gn.show_viewport = True
            cap_verts = evaluated_vertices(cap)
            info[f"{label}_counts"] = [len(verts), len(faces)]
            checks[f"{label}_counts"] = (len(verts), len(faces)) == (12 + 5 - 4, 10 - 1 + 4)
            # the cube's vertices as the cube alone has them, the apex where the cap has it
            err = max(max_error(verts[:12], own), max_error([verts[12]], [cap_verts[4]]))
            info[f"{label}_vertex_error_cm"] = err
            checks[f"{label}_vertices"] = err < TOL_CM
            # the cap's own corners are off by the gap (rest) and are not used: its faces use the cube's top
            gap = max_error(cap_verts[:4], own[8:12])
            info[f"{label}_cap_corner_offset_cm"] = gap
            checks[f"{label}_cap_corners_not_used"] = gap > 0.5 * synth.GRAFT_GAP_CM and all(
                set(f) - {12} <= set(HIDDEN) for f in faces if 12 in f) and sum(12 in f for f in faces) == 4
            checks[f"{label}_hidden_face_gone"] = all(set(f) != set(HIDDEN) for f in faces)
            # normals across the seam: as if the two were one mesh, and not as the cube alone
            welded = [f for i, f in enumerate(objects["CubeFigure"]["mesh"]["faces"]) if i not in (1,)]
            pair = dict(cap_rec["graft"]["vertex_pairs"])
            welded += [[pair.get(v, 12) for v in f] for f in cap_rec["mesh"]["faces"]]
            ref = normals_of(verts, welded)
            alone = normals_of(verts[:12], welded[:9])
            worst = max(angle_deg(normals[v], ref[v]) for v in HIDDEN)
            apart = min(angle_deg(alone[v], ref[v]) for v in HIDDEN)
            info[f"{label}_seam_normal_deg"] = [worst, apart]
            checks[f"{label}_seam_normals"] = worst < TOL_NORMAL_DEG and apart > TOL_NORMAL_DEG
            return uvs, mats, faces

        def cap_correctives(label, degrees):
            """The graft's own corrective (CapFix, from its upper bone) and the one it follows (the cube's BendFix)."""
            bpy.context.view_layer.update()
            cap_keys, cube_keys = cap.data.shape_keys.key_blocks, cube.data.shape_keys.key_blocks
            want = degrees / synth.CAP_FIX_KEYS[1][0]
            info[f"{label}_capfix"] = [cap_keys["CapFix"].value, want]
            checks[f"{label}_cap_own_corrective"] = abs(cap_keys["CapFix"].value - want) < 1e-5
            info[f"{label}_bendfix"] = [cap_keys["BendFix"].value, cube_keys["BendFix"].value]
            checks[f"{label}_cap_follows_bendfix"] = cube_keys["BendFix"].value > 0.1 and \
                abs(cap_keys["BendFix"].value - cube_keys["BendFix"].value) < 1e-6

        uvs, mats, faces = weld_checks("imported")
        cap_correctives("imported", 30.0)
        # the cap's UVs also under the cube's UV name (materials that read the active UV map)
        coords = cap_rec["mesh"]["uv_sets"][0]["coords"]
        want = sorted(tuple(coords[k]) for f in cap_rec["mesh"]["uv_sets"][0]["face_indices"] for k in f)
        corners, start = [], 0
        for f in faces:
            if 12 in f:
                corners.extend(range(start, start + len(f)))
            start += len(f)
        got = sorted(tuple(round(x, 6) for x in uvs.get("Default", [(9, 9)] * start)[c]) for c in corners)
        info["cap_uv_under_default"] = got
        checks["cap_uv_under_default"] = got == [tuple(round(x, 6) for x in w) for w in want]
        info["materials"] = mats
        checks["materials_joined"] = len(mats) == 3 and cap.data.materials[0].name in mats

        # a new pose: the weld follows
        idx, sign = importer.channel_map(next(b for b in objects["CubeFigure"]["skeleton"] if b["name"] == "upper"))["x"]
        arm.pose.bones["upper"].rotation_euler[idx] = sign * math.radians(70.0)
        weld_checks("reposed")
        cap_correctives("reposed", 70.0)

        # negative control: without the geometry nodes the cube is not welded
        cube.modifiers["Daz Geografts"].show_viewport = False
        verts, faces, *_ = evaluated(cube)
        checks["negative_without_weld"] = len(verts) == 12 and any(set(f) == set(HIDDEN) for f in faces)
        cube.modifiers["Daz Geografts"].show_viewport = True

        # --- Blender to Daz: a shape key on the cube only ---
        content = os.path.join(tmp, "content")
        os.makedirs(content)
        kb = cube.shape_key_add(name="Seam", from_mix=False)
        for i in HIDDEN:
            kb.data[i].co.x += 0.02  # 2 cm along Daz +X
        kb.value = 1.0
        r = exporter.export_to_daz(bpy.context, cube, content, os.path.join(tmp, "pkg-a"), shape_keys=["Seam"],
                                   export_pose=False)
        out = package.read_package(r["package"], strict=True)
        got = morph_assets(out.manifest)
        info["assets_a"] = {k: [v[0]["path"], v[2]] for k, v in got.items()}
        cube_a, cap_a = got.get("Cube Figure"), got.get("Cube Cap")
        checks["two_morphs"] = cube_a is not None and cap_a is not None and len(out.manifest["assets"]) == 2
        if checks["two_morphs"]:
            checks["cube_deltas"] = set(cube_a[2]) == set(HIDDEN) and max_error(
                list(cube_a[2].values()), [(2.0, 0.0, 0.0)] * 4) < TOL_CM
            checks["cap_paired_only"] = set(cap_a[2]) == {0, 1, 2, 3} and max_error(
                list(cap_a[2].values()), [(2.0, 0.0, 0.0)] * 4) < TOL_CM
            checks["same_name_own_parent"] = cube_a[1]["id"] == cap_a[1]["id"] == "Seam" and \
                cap_a[1]["parent"] == cap_rec["source"]["geometry_url"] and cap_a[1]["morph"]["vertex_count"] == 5
            checks["shared_folder_file_names"] = cube_a[0]["path"].endswith("/Morphs/DazBlenderBridge/Seam.dsf") and \
                cap_a[0]["path"].endswith("/Morphs/DazBlenderBridge/Seam_CubeCap.dsf")

        # the cap has the key too (sculpted across the seam), exported with the cap selected
        kb = cap.shape_key_add(name="Seam", from_mix=False)
        kb.data[4].co.z += 0.01  # apex 1 cm along Daz +Y
        kb.value = 1.0
        r = exporter.export_to_daz(bpy.context, cap, content, os.path.join(tmp, "pkg-b"), shape_keys=["Seam"],
                                   export_pose=False)
        got = morph_assets(package.read_package(r["package"], strict=True).manifest)
        info["assets_b"] = {k: v[2] for k, v in got.items()}
        cap_b = got.get("Cube Cap")
        checks["cap_own_key"] = "Cube Figure" in got and cap_b is not None and set(cap_b[2]) == {4} and \
            max_error([cap_b[2][4]], [(0.0, 1.0, 0.0)]) < TOL_CM

        # negative control: without the welded group only the selected object gets a morph
        saved = exporter.welded_group
        exporter.welded_group = lambda m: [m]
        try:
            r = exporter.export_to_daz(bpy.context, cube, content, os.path.join(tmp, "pkg-c"), shape_keys=["Seam"],
                                       export_pose=False)
            n = len(package.read_package(r["package"], strict=True).manifest["assets"])
        finally:
            exporter.welded_group = saved
        checks["negative_single_object"] = n == 1

        # the graft's topology changed: exporting the welded group is refused and nothing is written
        def files_under(folder):
            return sorted(os.path.join(r, f) for r, _, names in os.walk(folder) for f in names)

        before = files_under(content)
        bm = bmesh.new()
        bm.from_mesh(cap.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[4]], context="VERTS")
        bm.to_mesh(cap.data)
        bm.free()
        cap.data.update()
        refused = None
        try:
            exporter.export_to_daz(bpy.context, cube, content, os.path.join(tmp, "pkg-d"), shape_keys=["Seam"],
                                   export_pose=False)
        except (exporter.ExportError_, exporter.dson.MorphMismatch) as e:
            refused = str(e)
        info["refused_graft_topology"] = refused
        checks["refuses_changed_graft"] = bool(refused) and "Cube Cap" in refused and \
            files_under(content) == before and not os.path.exists(os.path.join(tmp, "pkg-d"))

    result ={"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
