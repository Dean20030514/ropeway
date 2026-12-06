"""Plan item 8.3 acceptance (HD shapes), Blender side: import pkg-hd of a tests/daz/export_hd.dsa run (Genesis 9 with
its HD morphs, level 3) and compare Blender's top Multires level with Daz's HD points.

Run: python -I tools/blender_run.py --version all tests/blender/check_hd.py -- --run work/daz-runs/<time>-Hd
Checks:
  - the figure has a Multires modifier at the HD level, no Subdivision Surface one;
  - Blender's subdivided faces are Daz's (subd.faces_at renumbered by subd.blender_order), so the vertex counts are
    equal and every point has its own place;
  - at rest every point of the top level within 0.001 cm of Daz's;
  - pkg-moved's HD file (the figure node moved and turned in Daz) equals pkg-hd's within 0.001 cm;
  - pkg-off (every HD morph at 0) has no HD record.
Negative control: Blender's own Catmull-Clark (Subdivision Surface at the level, no limit surface) on the same base,
which has no HD detail, is reported against the points too and must be off by more than 0.001 cm.
Writes hd-check-<version>.json into the run folder.
"""

import json
import os
import sys
import time

import numpy as np

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from dbb_format import hd, package, subd  # noqa: E402

TOL_CM = 0.001
# Daz's cached mesh is float32 in world space: 50 cm out and turned 30 degrees, then taken back, Genesis 9's points
# differ by up to 0.000107 cm from the export at the origin (run 20261205-222029-Hd); without taking them back by 50 cm
MOVED_TOL_CM = TOL_CM


def evaluated(obj, with_faces):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", co)
        faces = None
        if with_faces:
            loops = np.empty(len(me.loops), dtype=np.int32)
            me.loops.foreach_get("vertex_index", loops)
            faces = loops.reshape(-1, 4) if len(loops) == 4 * len(me.polygons) else None
    finally:
        ev.to_mesh_clear()
    return co.reshape(-1, 3).astype(np.float64) * 100.0, faces


def canonical(faces):
    f = np.sort(faces, axis=1)
    return f[np.lexsort(f.T[::-1])]


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    checks, info = {}, {}
    folder = os.path.join(run, "pkg-hd")
    pkg = package.read_package(folder, strict=True)
    rec = pkg.objects["Genesis9"]
    level = rec["hd"]["level"]
    info["hd_record"] = rec["hd"]
    info["hd_megabytes"] = round(os.path.getsize(os.path.join(folder, *rec["hd"]["file"].split("/"))) / 2 ** 20, 2)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    t = time.monotonic()
    report = importer.import_package(folder, bpy.context)
    info["import_seconds"] = round(time.monotonic() - t, 2)
    info["timings"] = report["timings"]
    info["hd_report"] = report["objects"]["Genesis9"].get("hd")
    info["warnings"] = report["warnings"]
    obj = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
    arm = bpy.data.objects[report["armatures"]["Genesis9"]]
    mod = obj.modifiers.get(importer.hdshape.MODIFIER)
    info["modifiers"] = [m.type for m in obj.modifiers]
    checks["multires"] = mod is not None and mod.total_levels == level and "SUBSURF" not in info["modifiers"]

    faces, nv = rec["mesh"]["faces"], rec["mesh"]["vertex_count"]
    edges = np.empty(2 * len(obj.data.edges), dtype=np.int32)
    obj.data.edges.foreach_get("vertices", edges)
    t = time.monotonic()
    perm = np.frombuffer(subd.blender_order(faces, nv, edges.reshape(-1, 2).tolist(), level), dtype=np.int32)
    info["order_seconds"] = round(time.monotonic() - t, 2)
    want = np.frombuffer(hd.to_blender(hd.read(folder, rec), perm.tolist()), dtype=np.float32)
    want = want.reshape(-1, 3).astype(np.float64) * 100.0

    saved = [(pb, pb.matrix_basis.copy()) for pb in arm.pose.bones]
    for pb, _ in saved:
        pb.matrix_basis.identity()
    shown = mod.levels
    mod.levels = level
    got, got_faces = evaluated(obj, True)
    info["vertices"] = [int(got.shape[0]), rec["hd"]["vertex_count"]]
    if got_faces is not None:
        daz = perm[np.frombuffer(subd.faces_at(faces, nv, level), dtype=np.int32)].reshape(-1, 4)
        checks["faces_match"] = got_faces.shape == daz.shape and bool((canonical(got_faces) == canonical(daz)).all())
    else:
        checks["faces_match"] = False
    if got.shape == want.shape:
        d = np.linalg.norm(got - want, axis=1)
        info["rest_error_cm"] = {"max": float(d.max()), "p99": float(np.percentile(d, 99)),
                                 "over_tolerance": int((d > TOL_CM).sum())}
        checks["rest_within_0.001cm"] = float(d.max()) <= TOL_CM
    else:
        checks["rest_within_0.001cm"] = False

    # negative control: Blender's own subdivision of the same base, no HD detail
    mod.show_viewport = False
    sub = obj.modifiers.new("Plain", "SUBSURF")
    sub.levels = level
    sub.use_limit_surface = False
    sub.boundary_smooth = "ALL"
    plain, _ = evaluated(obj, False)
    obj.modifiers.remove(sub)
    mod.show_viewport = True
    if plain.shape == want.shape:
        d = np.linalg.norm(plain - want, axis=1)
        info["negative_plain_subdivision_cm"] = {"max": float(d.max()), "over_tolerance": int((d > TOL_CM).sum())}
        checks["negative_plain_subdivision"] = float(d.max()) > TOL_CM
    else:
        checks["negative_plain_subdivision"] = False
    mod.levels = shown
    for pb, mb in saved:
        pb.matrix_basis = mb

    moved_pkg = package.read_package(os.path.join(run, "pkg-moved"), strict=True)
    moved = np.frombuffer(hd.read(os.path.join(run, "pkg-moved"), moved_pkg.objects["Genesis9"]), dtype=np.float32)
    here = np.frombuffer(hd.read(folder, rec), dtype=np.float32)
    info["moved_world_matrix"] = moved_pkg.objects["Genesis9"]["world_matrix"]
    info["mouth_hd_report"] = report["objects"].get("Genesis9Mouth", {}).get("hd")
    if moved.shape == here.shape:
        info["moved_difference_cm"] = float(np.linalg.norm((moved.astype(np.float64) - here).reshape(-1, 3), axis=1).max())
        checks["moved_figure_same_points"] = info["moved_difference_cm"] <= MOVED_TOL_CM
    else:
        checks["moved_figure_same_points"] = False
    off = package.read_package(os.path.join(run, "pkg-off"), strict=True)
    checks["off_has_no_hd"] = off.objects["Genesis9"].get("hd") is None

    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    info["daz"] = {"hdMorphs": daz["info"].get("hdMorphs"), "hdEffect": daz["info"].get("hdEffect"),
                   "subdBefore": daz["info"].get("subdBefore"), "subdAfter": daz["info"].get("subdAfter"),
                   "poseRestored": daz["info"].get("poseRestored"),
                   "export_hd_ms": daz["exports"]["pkg-hd"]["timings"].get("hd"),
                   "export_total_ms": daz["exports"]["pkg-hd"]["timings"].get("total")}
    checks["daz_state_restored"] = daz["info"].get("subdBefore") == daz["info"].get("subdAfter") and \
        daz["info"].get("poseRestored") is True

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": version}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"hd-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
