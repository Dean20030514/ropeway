"""Plan item 8.1 acceptance, Blender side: import the packages of a tests/daz/export_graft.dsa run and compare the
welded meshes Blender shows with Daz's (truth.json).

Run: python -I tools/blender_run.py --version all tests/blender/check_graft.py -- --run work/daz-runs/<time>-Graft
Daz's welded mesh (format/SPEC.md "Geografts"): the host's cached vertices, then the graft's unpaired ones in order;
the host's faces Daz keeps, in its weld order; the graft's faces with paired corners on the host's vertices. Checks,
at rest and in 3 poses, for both grafts (Toon Eye Socket on Genesis 9, Toon Base Shorts graft on G9 Base Shorts):
  - the package's hidden faces are the faces Daz's weld drops, and the welded faces are Daz's;
  - every welded vertex within 0.001 cm of Daz's (paired vertices are the host's);
  - seam vertex normals within 1 degree of the normals of Daz's welded mesh (and the host alone is further off);
  - the graft object is hidden and the host draws it (Armature, Geografts, Subdivision).
Writes graft-check-<version>.json into the run folder.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import max_error  # noqa: E402
from dbb_format import axes, package  # noqa: E402

TOL_CM = 1e-3
TOL_NORMAL_DEG = 1.0
STATES = ("rest", "pose1", "pose2", "pose3")


def chunk(flat):
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def welded(obj):
    """(vertices in Daz cm, faces, vertex normals in Blender object space) of the evaluated mesh, no subdivision."""
    saved = [m for m in obj.modifiers if m.type == "SUBSURF" and m.show_viewport]
    for m in saved:
        m.show_viewport = False
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        verts = [axes.point_to_daz(tuple(ev.matrix_world @ v.co)) for v in me.vertices]
        faces = [list(p.vertices) for p in me.polygons]
        normals = [tuple(n.vector) for n in me.vertex_normals]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return verts, faces, normals


def normals_of(verts_daz, faces):
    me = bpy.data.meshes.new("dbb_normals")
    me.from_pydata([axes.point_to_blender(v) for v in verts_daz], [], faces)
    me.shade_smooth()
    me.update()
    out = [tuple(n.vector) for n in me.vertex_normals]
    bpy.data.meshes.remove(me)
    return out


def angle_deg(a, b):
    a, b = Vector(a), Vector(b)
    if a.length == 0.0 or b.length == 0.0:
        return 180.0
    return math.degrees(a.normalized().angle(b.normalized(), 0.0))


def daz_welded(host_rec, graft_rec, truth, state, gname):
    """Daz's welded mesh: (vertices, faces, seam vertices) from the cached meshes and the weld data."""
    g = truth["grafts"][gname]
    host_name = g["host"]
    pairs = dict(g["pairs"])
    host_v = chunk(truth["states"][state][host_name])
    graft_v = chunk(truth["states"][state][gname])
    index, verts = {}, list(host_v)
    for v in range(graft_rec["mesh"]["vertex_count"]):
        if v in pairs:
            index[v] = pairs[v]
        else:
            index[v] = len(verts)
            verts.append(graft_v[v])
    host_faces = host_rec["mesh"]["faces"]
    faces = [host_faces[k] for k in truth["hosts"][host_name]["weld_to_original"]]
    faces += [[index[v] for v in f] for f in graft_rec["mesh"]["faces"]]
    return verts, faces, sorted(set(pairs.values()))


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    version = bpy.app.version_string
    checks, info = {}, {"blender": version}

    for state in STATES:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        pkg_dir = os.path.join(run, "pkg-" + state)
        report = importer.import_package(pkg_dir, bpy.context)
        pkg = package.read_package(pkg_dir)
        by_name = {o["name"]: o for o in pkg.object_list()}
        objs = {bpy.data.objects[v["object"]].get("dbb_name"): bpy.data.objects[v["object"]]
                for v in report["objects"].values()}
        if state == "rest":
            info["import_warnings"] = report["warnings"]
            info["import_timings"] = report["timings"]
        for gname, g in truth["grafts"].items():
            key = f"{state}_{gname}"
            host_rec, graft_rec = by_name[g["host"]], by_name[gname]
            host, graft = objs[g["host"]], objs[gname]
            # the package's weld data is Daz's
            hidden_ok = graft_rec["graft"]["hidden_faces"] == sorted(truth["hosts"][g["host"]]["removed"]) \
                == sorted(g["hidden"])
            pairs_ok = sorted(map(tuple, graft_rec["graft"]["vertex_pairs"])) == sorted(map(tuple, g["pairs"]))
            checks[f"{key}_weld_data"] = hidden_ok and pairs_ok and graft_rec["conform_target"] == host_rec["id"]
            checks[f"{key}_objects"] = graft.hide_get() and graft.hide_render and \
                [m.type for m in host.modifiers] == ["ARMATURE", "NODES", "SUBSURF"] and \
                not any(m.type == "SUBSURF" for m in graft.modifiers)

            verts, faces, normals = welded(host)
            want_v, want_f, seam = daz_welded(host_rec, graft_rec, truth, state, gname)
            counts = [len(verts), len(want_v), len(faces), len(want_f)]
            info[f"{key}_counts"] = counts
            checks[f"{key}_faces"] = counts[0] == counts[1] and faces == want_f
            err = max_error(verts, want_v) if counts[0] == counts[1] else float("inf")
            info[f"{key}_vertex_error_cm"] = err
            checks[f"{key}_vertices"] = err < TOL_CM
            if not checks[f"{key}_faces"]:
                continue
            ref = normals_of(want_v, want_f)
            nh = host_rec["mesh"]["vertex_count"]
            kept = [host_rec["mesh"]["faces"][k] for k in truth["hosts"][g["host"]]["weld_to_original"]]
            alone = normals_of(want_v[:nh], kept)
            worst = max(angle_deg(normals[v], ref[v]) for v in seam)
            apart = max(angle_deg(alone[v], ref[v]) for v in seam)
            info[f"{key}_seam_normal_deg"] = {"welded": worst, "host_alone": apart, "seam_vertices": len(seam)}
            checks[f"{key}_seam_normals"] = worst < TOL_NORMAL_DEG and apart > TOL_NORMAL_DEG

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"graft-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
