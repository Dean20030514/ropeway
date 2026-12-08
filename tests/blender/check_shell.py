"""Plan item 8.2 acceptance (shells), Blender side: import the packages of a tests/daz/export_shell.dsa run and compare
the shells Blender draws with Daz's cached shells (truth.json).

Run: python -I tools/blender_run.py --version all tests/blender/check_shell.py -- --run work/daz-runs/<time>-Shell
Checks, at rest and in 3 poses, for BJ Shaved Hair V3 (on Genesis 9) and the Toon Base Anime Hair outline (on the
hair), imported without subdivision:
  - the package's shell names its target and maps exactly Daz's visible surfaces and face groups;
  - the shell has its target's vertex count; over the drawn vertices the largest distance from Daz's is at most twice
    the offset plus 0.001 cm and the median at most 0.005 cm, a quarter of the bare target's median or less (plan item
    8.2's acceptance as the user changed it on 2026-12-05: Daz pushes along normals of its own that Blender's normals
    do not reproduce, see docs/ai/agents/platform-facts.md);
  - the shell shows exactly the target faces whose surface and face group are both visible in Daz.
Writes shell-check-<version>.json into the run folder.
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import evaluated_vertices  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
MEDIAN_CM = 5e-3
STATES = ("rest", "pose1", "pose2", "pose3")


def chunk(flat):
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def face_count(obj):
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return len(me.polygons)
    finally:
        ev.to_mesh_clear()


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
        report = importer.import_package(pkg_dir, bpy.context, subdivision=False)
        pkg = package.read_package(pkg_dir)
        by_name = {o["name"]: o for o in pkg.object_list()}
        objs = {bpy.data.objects[v["object"]].get("dbb_name"): bpy.data.objects[v["object"]]
                for v in report["objects"].values()}
        if state == "rest":
            info["import_warnings"] = report["warnings"]
            info["import_timings"] = report["timings"]
        for sname, s in truth["shells"].items():
            key = f"{state}_{sname}"
            rec, target_rec = by_name[sname], by_name[s["target"]]
            shell, target = objs[sname], objs[s["target"]]
            # the package's shell is Daz's
            mapped = [m is not None for m in rec["shell"]["materials"]]
            checks[f"{key}_shell_data"] = rec["shell"]["target"] == target_rec["id"] and \
                mapped == [v for _, v in s["visible"]] and \
                [m["name"] for m in target_rec["materials"]] == [n for n, _ in s["visible"]] and \
                rec["shell"]["face_groups"] == [v for _, v in s["groups"]] and \
                target_rec["mesh"]["face_groups"] == [n for n, _ in s["groups"]]
            if state == "rest":
                info[f"{sname}_offset_cm"] = rec["shell"]["offset"]
                info[f"{sname}_visible"] = [n for n, v in s["visible"] if v]
                info[f"{sname}_visible_face_groups"] = [n for n, v in s["groups"] if v]
            # Daz's switches give the faces it draws: a face's surface and its face group both shown
            vis_m = [v for _, v in s["visible"]]
            vis_g = [v for _, v in s["groups"]]
            drawn_v = sorted({v for f, m, g in zip(target_rec["mesh"]["faces"], target_rec["mesh"]["face_materials"],
                                                   target_rec["mesh"]["face_group_indices"]) if vis_m[m] and vis_g[g]
                              for v in f})
            verts = evaluated_vertices(shell)
            want = chunk(truth["states"][state][sname])
            counts = [len(verts), len(want), target_rec["mesh"]["vertex_count"]]
            info[f"{key}_counts"] = counts
            checks[f"{key}_vertex_count"] = counts[0] == counts[1] == counts[2]
            off = abs(rec["shell"]["offset"])
            if counts[0] == counts[1]:
                bare_v = evaluated_vertices(target)
                errs = sorted(max(abs(a - b) for a, b in zip(verts[v], want[v])) for v in drawn_v)
                bare = sorted(max(abs(a - b) for a, b in zip(bare_v[v], want[v])) for v in drawn_v)
                err, median, bare_median = errs[-1], errs[len(errs) // 2], bare[len(bare) // 2]
                info[f"{key}_vertex_error_cm"] = {
                    "max": err, "median": median, "p99": errs[int(len(errs) * 0.99)],
                    "over_0.001": sum(1 for e in errs if e > 1e-3), "drawn_vertices": len(drawn_v),
                    "target_without_push_median": bare_median}
            else:
                err = median = float("inf")
                bare_median = 0.0
            # plan item 8.2 as changed on 2026-12-05: Daz pushes along normals of its own that Blender's do not
            # reproduce, so every drawn vertex within twice the offset plus TOL_CM and the median within MEDIAN_CM; the
            # push must explain the displacement (the bare target's median is far off)
            checks[f"{key}_vertices"] = err <= 2 * off + TOL_CM and median <= MEDIAN_CM and median < 0.25 * bare_median
            shown = sum(1 for m, g in zip(target_rec["mesh"]["face_materials"], target_rec["mesh"]["face_group_indices"])
                        if vis_m[m] and vis_g[g])
            by_material = sum(1 for m in target_rec["mesh"]["face_materials"] if vis_m[m])
            info[f"{key}_faces"] = {"shell": face_count(shell), "daz_shown": shown, "surfaces_only": by_material,
                                    "target": len(target_rec["mesh"]["faces"])}
            checks[f"{key}_faces"] = face_count(shell) == shown

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"shell-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
