# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Sculpted detail to displacement maps on the generated cube (plan item 8.3, Blender to Daz; bake.py).

The cube is imported with its HD shape (a "Daz HD" Multires modifier); the test lays its faces out side by side in UV
(the fixture's faces all share one UV square), then sculpts a bump of BUMP_CM along the normal of the bottom face
(face 0, material Skin; the fixture's faces wind inwards, so that is +Y) by reshaping to the HD points plus the bump.
Checks:
- nothing sculpted: no map (the export says so; with the pose it is a warning);
- the export writes one 16-bit PNG for Skin and none for Cap: Daz's own HD bump on the top face is in the reference,
  so it is not baked again; the map holds the bump at the bottom face's centre and nothing on the other Skin faces;
  the asset has the range, level and material, and the manifest validates;
- the bake measures at rest with the shape keys as imported: a Daz morph turned up and a new shape key on change
  nothing, and the pose, shape key values and modifiers are put back; the pose channels exactly (a user's pose with
  values a matrix does not give back bit for bit), after the export and after hdshape.reshape;
- a figure that Daz sent again in another shape (its base mesh moved by up to a centimetre) bakes the same;
- without an HD shape (a Multires modifier of the user's own): an unsculpted modifier bakes to nothing (Blender's
  subdivision reference matches Multires), the bump comes out.
Negative controls: with Blender's subdivision as the reference on the HD import, Daz's bump and shape reach the maps;
without the rest pose, or without putting the shape keys back, the bake is off by centimetres.

Run: cargo xtask blender-run --version all tests/blender/test_bake_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import math
import os
import random
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import hd, package, png, schema, subd  # noqa: E402

LEVEL = 2
BUMP_CM = 0.2
SIZE = 512
TOL_CM = 0.005  # a pixel centre is up to half a pixel from the vertex at the bump's peak
CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")


def relayout_uvs(obj):
    """Each base face in its own cell of a 4 x 3 grid (0.2 x 0.2 of the tile), corners as in the fixture."""
    me = obj.data
    layer = me.uv_layers.active
    corner = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for f in me.polygons:
        u0, v0 = cell(f.index)
        for k, li in enumerate(f.loop_indices):
            layer.uv[li].vector = (u0 + 0.2 * corner[k][0], v0 + 0.2 * corner[k][1])
    me.update()


def cell(face):
    return ((face % 4) + 0.1) / 4.0, ((face // 4) + 0.1) / 4.0


def pixel(u, v, size=SIZE):
    return min(size - 1, int(v_to_row(v, size))), min(size - 1, int(u * size))


def v_to_row(v, size):
    return (1.0 - v) * size


def decode(path, asset):
    w, h, g = png.read_gray16(path)
    lo, hi = asset["displacement_min"], asset["displacement_max"]
    return w, lo + np.frombuffer(g.tobytes(), dtype=np.uint16).reshape(h, w) / 65535.0 * (hi - lo)


def cell_values(img, face, size=SIZE):
    u0, v0 = cell(face)
    r0, c0 = pixel(u0 + 0.02, v0 + 0.18, size)
    r1, c1 = pixel(u0 + 0.18, v0 + 0.02, size)
    return img[r0:r1 + 1, c0:c1 + 1]


def at_rest(arm):
    saved = [(pb, pb.matrix_basis.copy()) for pb in arm.pose.bones]
    for pb, _ in saved:
        pb.matrix_basis.identity()
    return saved


def channels(arm):
    return {pb.name: [tuple(getattr(pb, c)) for c in CHANNELS] for pb in arm.pose.bones}


def pose_by_hand(arm, rng):
    """Random values on every channel, each bone keeping its rotation mode, as a user's pose."""
    for pb in arm.pose.bones:
        pb.location = [rng.uniform(-0.02, 0.02) for _ in range(3)]
        pb.rotation_euler = [math.radians(rng.uniform(-35.0, 35.0)) for _ in range(3)]
        pb.rotation_quaternion = Quaternion([rng.uniform(-1.0, 1.0) for _ in range(4)]).normalized()
        pb.scale = [rng.uniform(0.9, 1.1) for _ in range(3)]
    bpy.context.view_layer.update()


def put_back(saved):
    for pb, mb in saved:
        pb.matrix_basis = mb


def reshape_to(obj, mod, points):
    """multires_reshape from points (n x 3, Blender order, metres), with the modifier at its top level."""
    me = bpy.data.meshes.new("target")
    me.vertices.add(len(points))
    me.vertices.foreach_set("co", points.astype(np.float32).ravel())
    src = bpy.data.objects.new("target", me)
    bpy.context.scene.collection.objects.link(src)
    levels = mod.levels
    mod.levels = mod.total_levels
    try:
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj, src],
                                       selected_editable_objects=[obj, src]):
            bpy.ops.object.multires_reshape(modifier=mod.name)
    finally:
        mod.levels = levels
        bpy.data.objects.remove(src)
        bpy.data.meshes.remove(me)


def face0_grid(rec, edges):
    """[(Blender index, u, v)] of the interior grid points of base face 0 at LEVEL."""
    faces, nv = rec["mesh"]["faces"], rec["mesh"]["vertex_count"]
    perm = subd.blender_order(faces, nv, edges, LEVEL)
    s, table, _ = subd.grid(faces, nv, LEVEL)
    w = s + 1
    return [(perm[table[y * w + x]], x / s, y / s) for y in range(1, s) for x in range(1, s)]


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(hd_level=LEVEL)
    rec = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        pkg, sculpt, content, out = (os.path.join(tmp, n) for n in ("pkg", "sculpt", "content", "out"))
        os.makedirs(content)
        package.write_package(pkg, manifest, objects)
        synth.write_cube_hd(pkg, objects)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(pkg, bpy.context)
        cube = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        bake = importlib.import_module(importer.__package__ + ".bake")
        exporter = importlib.import_module(importer.__package__ + ".exporter")
        hdshape = importer.hdshape
        mod = cube.modifiers[hdshape.MODIFIER]
        relayout_uvs(cube)
        ctx = bpy.context

        def export(**kw):
            try:
                return exporter.export_to_daz(ctx, cube, content, out, map_size=SIZE, bake_detail=True, **kw)
            except exporter.ExportError_ as e:
                return str(e)

        # nothing sculpted yet
        r0 = bake.bake(ctx, cube, arm, SIZE)
        info["unsculpted_max_cm"] = r0["max_cm"]
        e0 = export(export_pose=False)
        p0 = export(export_pose=True)
        info["unsculpted_export"] = e0
        checks["unsculpted_no_map"] = not r0["maps"] and r0["reference"] == "daz_hd" and \
            isinstance(e0, str) and "no sculpted detail" in e0 and isinstance(p0, dict) and \
            [a["type"] for a in p0["assets"]] == ["pose"] and any("no sculpted detail" in w for w in p0["warnings"])

        # sculpt: the HD points plus a bump along the bottom face's normal (Daz +Y: the faces wind inwards)
        pts = synth.cube_hd_points(LEVEL)
        s, table, _ = subd.grid(rec["mesh"]["faces"], rec["mesh"]["vertex_count"], LEVEL)
        w = s + 1
        for y in range(1, s):
            for x in range(1, s):
                pts[3 * table[y * w + x] + 1] += BUMP_CM * math.sin(math.pi * x / s) * math.sin(math.pi * y / s)
        hd.write(sculpt, rec["hd"], pts)
        pose_by_hand(arm, random.Random(20261206))
        posed = channels(arm)
        info["sculpt_reshape"] = hdshape.reshape(ctx, cube, rec, sculpt, rig=arm)
        checks["reshape_puts_pose_back_exactly"] = channels(arm) == posed

        # state before the export, to see it put back
        keys = cube.data.shape_keys.key_blocks
        stretch = keys["Stretch"]
        stretch.value = 1.0  # a Daz morph turned up after the import (imported at 0.5)
        extra = cube.shape_key_add(name="Extra", from_mix=False)
        co = np.empty(3 * len(extra.data), dtype=np.float32)
        extra.data.foreach_get("co", co)
        co[2::3] += 0.05
        extra.data.foreach_set("co", co)
        extra.value = 1.0
        pose_before = [pb.matrix_basis.copy() for pb in arm.pose.bones]
        channels_before = channels(arm)
        shown_before = [m.show_viewport for m in cube.modifiers]
        levels_before = mod.levels

        result = export(export_pose=False)
        info["export"] = {k: v for k, v in result.items() if k != "bake"} if isinstance(result, dict) else result
        ok = isinstance(result, dict)
        assets = result["assets"] if ok else []
        info["bake"] = {k: v for k, v in result["bake"].items()} if ok else None
        checks["one_map_for_skin"] = ok and [(a["type"], a["material"]) for a in assets] == [("displacement", "Skin")]
        asset = assets[0] if checks["one_map_for_skin"] else None
        if asset:
            checks["asset_fields"] = asset["detail_level"] == LEVEL and asset["displacement_min"] == \
                -asset["displacement_max"] and BUMP_CM <= asset["displacement_max"] < BUMP_CM * 1.01 and \
                asset["path"].startswith(content.replace("\\", "/") + "/Runtime/Textures/") and \
                os.path.isfile(asset["path"]) and asset["target_geometry_url"] == rec["source"]["geometry_url"]
            checks["manifest_valid"] = schema.validate_manifest(
                package.load_json(os.path.join(out, "manifest.json"))) == []
            size, img = decode(asset["path"], asset)
            u0, v0 = cell(0)
            centre = float(img[pixel(u0 + 0.1, v0 + 0.1)])
            others = max(float(np.abs(cell_values(img, f)).max()) for f in (2, 3, 4, 5))
            info.update(map_size=size, centre_cm=centre, peak_cm=float(img.max()), other_skin_faces_cm=others,
                        outside_cm=float(np.abs(img[0:8, -8:]).max()))
            checks["bump_in_map"] = size == SIZE and abs(centre - BUMP_CM) < TOL_CM and \
                abs(float(img.max()) - BUMP_CM) < TOL_CM
            checks["nothing_elsewhere"] = others < 1e-3 and info["outside_cm"] < 1e-3
        checks["state_put_back"] = stretch.value == 1.0 and extra.value == 1.0 and \
            [pb.matrix_basis for pb in arm.pose.bones] == pose_before and \
            [m.show_viewport for m in cube.modifiers] == shown_before and mod.levels == levels_before
        checks["export_puts_pose_back_exactly"] = channels(arm) == channels_before
        info["pose_channels_off"] = max((abs(a - b) for n, vs in channels(arm).items()
                                         for v, w in zip(vs, channels_before[n]) for a, b in zip(v, w)), default=0.0)
        bake_report = result["bake"] if ok else {}
        checks["measured_as_imported"] = ok and bake_report["reference"] == "daz_hd" and \
            bake_report["maps"][0]["max_cm"] < BUMP_CM + TOL_CM

        # Solo Active Shape Key shows the active key at 1, whatever its value: not in the map (root plan item 132)
        cube.active_shape_key_index, cube.show_only_shape_key = keys.find("Extra"), True
        solo = bake.bake(ctx, cube, arm, SIZE)
        info["solo_cm"] = [solo["max_cm"], bake_report.get("max_cm")]
        checks["the_key_shown_alone_is_not_baked"] = ok and abs(solo["max_cm"] - bake_report["max_cm"]) < 1e-6 and \
            cube.show_only_shape_key
        cube.show_only_shape_key = False

        # negative controls on the same sculpt
        mod.name = "Multires"
        neg = bake.bake(ctx, cube, arm, SIZE)
        mod.name = hdshape.MODIFIER
        info["negative_subdivision_reference"] = {"maps": [m["material"] for m in neg["maps"]],
                                                  "max_cm": neg["max_cm"]}
        checks["negative_subdivision_reference"] = neg["reference"] == "subdivision" and \
            "Cap" in info["negative_subdivision_reference"]["maps"] and neg["max_cm"] > 0.1
        rest_pose = hdshape._rest_pose
        hdshape._rest_pose = lambda rig: []
        try:
            neg_pose = bake.bake(ctx, cube, arm, SIZE)
        finally:
            hdshape._rest_pose = rest_pose
        info["negative_posed_max_cm"] = neg_pose["max_cm"]
        checks["negative_posed"] = neg_pose["max_cm"] > 1.0
        key_values = bake._shape_key_values
        bake._shape_key_values = lambda obj: []
        try:
            neg_keys = bake.bake(ctx, cube, arm, SIZE)
        finally:
            bake._shape_key_values = key_values
        info["negative_shape_keys_max_cm"] = neg_keys["max_cm"]
        checks["negative_shape_keys"] = neg_keys["max_cm"] > 1.0

        # the figure sent again in another shape (root plan item 83): measured where Daz's HD shape came in
        before = bake.bake(ctx, cube, arm, SIZE)
        manifest3, objects3 = synth.cube_figure_package()
        rng = random.Random(83)
        for v in objects3["CubeFigure"]["mesh"]["vertices"]:
            v[:] = [x + rng.uniform(-1.0, 1.0) for x in v]
        pkg3 = os.path.join(tmp, "pkg3")
        package.write_package(pkg3, manifest3, objects3)
        r3 = importer.import_package(pkg3, ctx, update_figure=True)
        rest, meshes = [v.co.copy() for v in cube.data.vertices], len(bpy.data.meshes)
        again = bake.bake(ctx, cube, arm, SIZE)
        info["updated"] = {"warnings": r3["warnings"], "max_cm": [before["max_cm"], again["max_cm"]]}
        checks["updated_bakes_the_same"] = r3.get("update") == "shape" and \
            [m["material"] for m in again["maps"]] == [m["material"] for m in before["maps"]] == ["Skin"] and \
            abs(again["max_cm"] - before["max_cm"]) < 1e-3
        checks["updated_put_back"] = [v.co for v in cube.data.vertices] == rest and len(bpy.data.meshes) == meshes
        sent = importer.sent
        noted = bytes(cube.data[sent.HD_REST])
        del cube.data[sent.HD_REST]
        neg_shape = bake.bake(ctx, cube, arm, SIZE)
        cube.data[sent.HD_REST] = noted
        info["negative_updated_max_cm"] = neg_shape["max_cm"]
        checks["negative_updated"] = neg_shape["max_cm"] - before["max_cm"] > 0.1

        # a Multires modifier of the user's own (no HD shape): Blender's subdivision is the reference
        manifest2, objects2 = synth.cube_figure_package()
        pkg2 = os.path.join(tmp, "pkg2")
        package.write_package(pkg2, manifest2, objects2)
        r2 = importer.import_package(pkg2, ctx, subdivision=False)
        cube2 = bpy.data.objects[r2["objects"]["CubeFigure"]["object"]]
        arm2 = bpy.data.objects[r2["armatures"]["CubeFigure"]]
        relayout_uvs(cube2)
        mod2 = hdshape.add_modifier(ctx, cube2, {"hd": {"level": LEVEL}}, 1)
        mod2.name = "Multires"
        plain = bake.bake(ctx, cube2, arm2, SIZE)
        info["user_multires_unsculpted_max_cm"] = plain["max_cm"]
        saved = at_rest(arm2)
        shown = [m.show_viewport for m in cube2.modifiers]
        for m in cube2.modifiers:
            m.show_viewport = m == mod2
        mod2.levels = LEVEL
        top = hdshape.evaluated_points(ctx, cube2).astype(np.float64)
        edges = [tuple(e.vertices) for e in cube2.data.edges]
        for i, u, v in face0_grid(objects2["CubeFigure"], edges):
            top[i, 2] += BUMP_CM / 100.0 * math.sin(math.pi * u) * math.sin(math.pi * v)  # the normal: Blender +Z
        reshape_to(cube2, mod2, top)
        for m, sh in zip(cube2.modifiers, shown):
            m.show_viewport = sh
        put_back(saved)
        user = bake.bake(ctx, cube2, arm2, SIZE)
        info["user_multires"] = {"maps": [(m["material"], m["max_cm"]) for m in user["maps"]],
                                 "max_cm": user["max_cm"], "tangential_cm": user["tangential_cm"]}
        checks["user_multires"] = plain["max_cm"] < 1e-3 and not plain["maps"] and \
            user["reference"] == "subdivision" and [m["material"] for m in user["maps"]] == ["Skin"] and \
            abs(user["maps"][0]["max_cm"] - BUMP_CM) < TOL_CM

    _ext.finish(args, checks, info)


main()
