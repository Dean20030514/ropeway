# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 8.4 acceptance, step 2 of 4: a top and a skirt made around Genesis 9 in Blender, exported as clothing.

Run: cargo xtask blender-run --version all tests/blender/make_clothing_g9.py --
         --src work/daz-runs/<time>-ClothFig/pkg-rest --out work/clothing-g9
Imports the Genesis 9 package of tests/daz/export_g9_rest.dsa, builds two tubes around its rest mesh (each ring's
radius per sector: the furthest body vertex of the torso, or torso and thighs, plus 0.6 cm; the skirt flares out),
with cylindrical UVs (a seam), two materials each and a Mirror-free plain mesh, and exports each with the add-on's
clothing export (top: the figure's own weights; skirt: the Dress Loose projection template), saved as an asset into a
temporary content directory. Writes <out>/<tag>/ (tag 52 or 53 from the Blender version): content/, pkg-<garment>/,
<Name>Obj.obj (the same mesh as the prop .duf, read back from it, for Daz's own Transfer Utility run on it) and
expected.json (what Blender has: vertices relative to the figure in Daz cm, faces, UVs per corner, material per face);
and <out>/job.json for tests/daz/fit_clothing_g9.dsa. Nothing here is Daz content; it all stays under work/.
"""

import gzip
import importlib
import json
import math
import os
import re
import shutil
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes  # noqa: E402

WORK = os.path.join(_ext.ROOT, "work")
SEGMENTS = 32
OFFSET_CM = 0.6
POKE_CM = 0.1
# the shoulders (clavicle bones) carry the upper back around the shoulder blades, where the top's upper edge is
TORSO = re.compile(r"^(hip|pelvis|abdomen\w*|spine\w*|chest\w*|[lr]_pectoral\w*|[lr]_shoulder\w*)$")
THIGHS = re.compile(r"^[lr]_thigh\w*$")
GARMENTS = (
    # below the armpits: Genesis 9's upper arms touch the torso at 128 cm in its rest pose
    {"name": "DbbTop", "projection": "figure", "top": 122.0, "bottom": 102.0, "rings": 11, "legs": False,
     "flare": 0.0, "materials": (("TopFabric", (0.6, 0.1, 0.1)), ("TopTrim", (0.9, 0.9, 0.85))), "trim_row": 0,
     "content_type": "Follower/Wardrobe/Shirt", "face_groups": "figure"},
    {"name": "DbbSkirt", "projection": "dress_loose", "top": 100.0, "bottom": 60.0, "rings": 17, "legs": True,
     "flare": 6.0, "materials": (("SkirtFabric", (0.1, 0.2, 0.5)), ("SkirtHem", (0.05, 0.05, 0.05))), "trim_row": -1,
     # plan item 20: the skirt keeps its own face group
     "content_type": "Follower/Wardrobe/Skirt", "face_groups": "blender"},
)


def body_points(mesh_obj, legs):
    """Rest vertices (Daz cm, the figure's space) whose strongest vertex group is a torso (or thigh) bone."""
    names = {g.index: g.name for g in mesh_obj.vertex_groups}
    out = []
    for v in mesh_obj.data.vertices:
        if not v.groups:
            continue
        name = names[max(v.groups, key=lambda g: g.weight).group]
        if TORSO.match(name) or (legs and THIGHS.match(name)):
            out.append(axes.point_to_daz(tuple(v.co)))
    return out


def rings(body, g):
    """[(y, radius per sector)] and the tube's axis (x, z): per sector the furthest body vertex near that height."""
    spacing = (g["top"] - g["bottom"]) / (g["rings"] - 1)
    near = [p for p in body if g["bottom"] - spacing <= p[1] <= g["top"] + spacing]
    if not near:
        raise RuntimeError(f"{g['name']}: no body vertices between {g['bottom']} and {g['top']} cm")
    cx = (min(p[0] for p in near) + max(p[0] for p in near)) / 2
    cz = (min(p[2] for p in near) + max(p[2] for p in near)) / 2
    out, prev = [], None
    for k in range(g["rings"]):
        y = g["top"] - spacing * k
        rmax = [0.0] * SEGMENTS
        for p in near:
            if abs(p[1] - y) <= spacing:
                a = math.atan2(p[2] - cz, p[0] - cx)
                s = int((a + math.pi) / (2 * math.pi) * SEGMENTS) % SEGMENTS
                rmax[s] = max(rmax[s], math.hypot(p[0] - cx, p[2] - cz))
        if not any(rmax):
            raise RuntimeError(f"{g['name']}: no body vertices near {y} cm")
        widest = max(rmax)
        rmax = [r or widest for r in rmax]
        r = [max(rmax[s - 1], rmax[s], rmax[(s + 1) % SEGMENTS]) for s in range(SEGMENTS)]
        if g["legs"] and prev is not None:
            r = [max(a, b) for a, b in zip(r, prev)]  # a skirt never narrows
        prev = r
        out.append((y, r))
    t_of = lambda k: k / (g["rings"] - 1)  # noqa: E731
    return [(y, [x + OFFSET_CM + g["flare"] * t_of(k) for x in r]) for k, (y, r) in enumerate(out)], (cx, cz)


def principled(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.6
    return mat


def make_garment(g, body, fig_mesh):
    """The tube as a Blender object placed in the figure's space (so its mesh coordinates are the figure's)."""
    ring_list, (cx, cz) = rings(body, g)
    verts = []
    for y, radius in ring_list:
        for s in range(SEGMENTS):
            a = -math.pi + (s + 0.5) * 2 * math.pi / SEGMENTS
            verts.append(axes.point_to_blender((cx + radius[s] * math.cos(a), y, cz + radius[s] * math.sin(a))))
    faces = []
    for k in range(len(ring_list) - 1):
        for s in range(SEGMENTS):
            s1 = (s + 1) % SEGMENTS
            # outward in Daz's right-handed Y-up space (angle grows from +X towards +Z)
            faces.append((k * SEGMENTS + s, k * SEGMENTS + s1, (k + 1) * SEGMENTS + s1, (k + 1) * SEGMENTS + s))
    me = bpy.data.meshes.new(g["name"])
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="Tube")
    last = len(ring_list) - 1
    for poly in me.polygons:
        s0 = poly.index % SEGMENTS
        for li in poly.loop_indices:
            v = me.loops[li].vertex_index
            s, k = v % SEGMENTS, v // SEGMENTS
            if s0 == SEGMENTS - 1 and s == 0:
                s = SEGMENTS  # the seam: the last column ends at u = 1
            uv.uv[li].vector = (s / SEGMENTS, 1.0 - k / last)
    for name, color in g["materials"]:
        me.materials.append(principled(name, color))
    trim_row = g["trim_row"] % (len(ring_list) - 1)
    me.polygons.foreach_set("material_index", [1 if p.index // SEGMENTS == trim_row else 0 for p in me.polygons])
    me.update()
    obj = bpy.data.objects.new(g["name"], me)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = fig_mesh.matrix_world.copy()
    bpy.context.view_layer.update()
    return obj, (cx, cz)


def expected_of(obj, fig_mesh, axis):
    """What Blender has, measured on the evaluated mesh: vertices relative to the figure (Daz cm), faces, UV per
    corner, material name per face; and whether every face points away from the tube's axis."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        to_fig = fig_mesh.evaluated_get(dg).matrix_world.inverted() @ ev.matrix_world
        verts = [axes.point_to_daz(tuple(to_fig @ v.co)) for v in me.vertices]
        faces = [list(p.vertices) for p in me.polygons]
        uvs = [[list(me.uv_layers.active.uv[li].vector) for li in p.loop_indices] for p in me.polygons]
        mats = [obj.material_slots[p.material_index].material.name for p in me.polygons]
        outward = 0
        for p in me.polygons:
            n = axes.vector_to_daz(tuple(to_fig.to_3x3() @ p.normal))
            c = axes.point_to_daz(tuple(to_fig @ p.center))
            outward += (n[0] * (c[0] - axis[0]) + n[2] * (c[2] - axis[1])) > 0
    finally:
        ev.to_mesh_clear()
    return {"vertex_count": len(verts), "vertices": verts, "faces": faces, "face_uvs": uvs, "face_materials": mats,
            "face_group": obj.name, "outward_faces": outward}


def inside_count(fig_mesh, points):
    """Points (Daz cm, the figure's space) more than POKE_CM behind the nearest face of the figure's rest mesh, the
    measure tests/blender/check_clothing_g9.py uses on Daz's meshes."""
    body = [Vector(axes.point_to_daz(tuple(v.co))) for v in fig_mesh.data.vertices]
    tree = BVHTree.FromPolygons(body, [list(p.vertices) for p in fig_mesh.data.polygons])
    count = 0
    for p in points:
        loc, normal, _, dist = tree.find_nearest(Vector(p))
        count += loc is not None and dist > POKE_CM and (Vector(p) - loc).dot(normal) < 0
    return count


def read_dson(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))


def obj_from_duf(duf, name):
    """The prop's mesh exactly as the .duf gives it to Daz, as OBJ text (cm, Y up): vertices, the UV set with its
    per-corner overrides, face groups and material groups."""
    geo = duf["geometry_library"][0]
    uvset = duf["uv_set_library"][0]
    override = {(p, v): u for p, v, u in uvset.get("polygon_vertex_indices", [])}
    groups = geo["polygon_groups"]["values"]
    mats = geo["polygon_material_groups"]["values"]
    lines = [f"# Ropeway acceptance: {name}, centimetres, Y up", f"o {name}"]
    lines += ["v %.17g %.17g %.17g" % tuple(v) for v in geo["vertices"]["values"]]
    lines += ["vt %.17g %.17g" % tuple(c) for c in uvset["uvs"]["values"]]
    group = mat = None
    for pi, poly in enumerate(geo["polylist"]["values"]):
        g, m, corners = poly[0], poly[1], poly[2:]
        if g != group:
            group = g
            lines.append("g " + groups[g])
        if m != mat:
            mat = m
            lines.append("usemtl " + mats[m])
        lines.append("f " + " ".join(f"{v + 1}/{override.get((pi, v), v) + 1}" for v in corners))
    return "\n".join(lines) + "\n"


def main():
    args = _ext.script_args()
    src, out_root = os.path.abspath(args["src"]), os.path.abspath(args["out"])
    tag = "%d%d" % bpy.app.version[:2]
    out = os.path.join(out_root, tag)
    if os.path.commonpath([out, WORK]) != WORK:
        raise RuntimeError(f"--out must be under {WORK}")
    shutil.rmtree(out, ignore_errors=True)
    content = os.path.join(out, "content")
    os.makedirs(content)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    clothing = importlib.import_module(_ext.MODULE + ".clothing")
    report = importer.import_package(src, bpy.context)
    arm = bpy.data.objects[report["armatures"]["Genesis9"]]
    fig_mesh = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
    info = {"blender": bpy.app.version_string, "import_warnings": report["warnings"],
            "vertex_groups": sorted(g.name for g in fig_mesh.vertex_groups if TORSO.match(g.name) or THIGHS.match(g.name))}
    garments = []
    for g in GARMENTS:
        body = body_points(fig_mesh, g["legs"])
        obj, axis = make_garment(g, body, fig_mesh)
        pkg = os.path.join(out, "pkg-" + g["name"])
        res = clothing.export_clothing(bpy.context, obj, arm, content, pkg, projection=g["projection"],
                                       save_asset=True, content_type=g["content_type"],
                                       face_groups=g["face_groups"])
        asset = res["assets"][0]
        obj_path = os.path.join(out, g["name"] + "Obj.obj")
        with open(obj_path, "w", encoding="ascii", newline="\n") as f:
            f.write(obj_from_duf(read_dson(asset["path"]), g["name"] + "Obj"))
        exp = expected_of(obj, fig_mesh, axis)
        exp.update({"name": asset["name"], "label": obj.name, "projection": g["projection"],
                    "manifest": os.path.join(pkg, "manifest.json").replace("\\", "/"),
                    "obj": obj_path.replace("\\", "/"), "saved_path": asset["saved_path"],
                    "body_vertices": len(body), "warnings": res["warnings"], "smoothing": asset["smoothing"],
                    "content_type": asset["content_type"], "face_groups": asset["face_groups"]})
        garments.append(exp)
        info[g["name"]] = {"faces": len(exp["faces"]), "vertices": exp["vertex_count"],
                           "outward_faces": exp["outward_faces"], "body_vertices": len(body),
                           "inside_at_rest": inside_count(fig_mesh, exp["vertices"]), "warnings": res["warnings"]}
    with open(os.path.join(out, "expected.json"), "w", encoding="ascii") as f:
        json.dump({"tag": tag, "blender": bpy.app.version_string, "content_dir": content.replace("\\", "/"),
                   "garments": garments}, f)
    tags = sorted(t for t in os.listdir(out_root) if os.path.isfile(os.path.join(out_root, t, "expected.json")))
    with open(os.path.join(out_root, "job.json"), "w", encoding="ascii") as f:
        json.dump({"root": out_root.replace("\\", "/"), "tags": tags}, f, indent=1)
    def expected_warning(g, w):
        # kept face groups with a projection template: the export says Daz deforms it differently (plan item 20)
        return g["face_groups"] == "blender" and g["projection"] != "figure" and "face groups kept" in w
    ok = all(info[g["name"]]["outward_faces"] == info[g["name"]]["faces"]
             and not [w for w in info[g["name"]]["warnings"] if not expected_warning(g, w)]
             and info[g["name"]]["inside_at_rest"] == 0 for g in GARMENTS)
    _ext.write_result(args["result"], {"ok": ok, "info": info})
    if not ok:
        raise RuntimeError(f"failed: {info}")


if __name__ == "__main__":  # send_twice_g9.py takes a garment from here
    main()
