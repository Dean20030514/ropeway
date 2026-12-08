"""Plan item 8.2 acceptance (dForce strands), Blender side: import the packages of a tests/daz/export_strands.dsa run
and compare the hair curves Blender draws with the render strands Daz draws (truth-<state>.bin).

Run: python -I tools/blender_run.py --version all tests/blender/check_strands.py -- --run work/daz-runs/<time>-Strands
  [--roots strict]  (Strand-Based Hair: every root within 0.05 cm in every pose, plan item 8.2's original criterion)
Checks, for G9 Base dForce Pixie Hair on Genesis 9 or the G8F Strand-Based Hair Mohawk on Genesis 8 Female (imported
with subdivision, the Daz pose applied):
  - the package's strands are Daz's: the same number of strands, points per strand and material groups;
  - at rest every point of every strand within 0.01 cm of Daz's;
  - in 3 random poses 99% of the roots within 0.05 cm of Daz's and every root within 0.5 cm (the tips follow each
    program's own way and are only reported). Relaxed from "every root within 0.05 cm" by the user on 2026-12-05
    (plan.md "已答复" 11): Daz moves the 8 render strands of each guide as one rigid block with a transform no surface frame
    tried reproduces (tests/daz/probe_guides.dsa); binding each strand to its root's triangle gives a median of
    0.00005 cm and a maximum of 0.36 cm.
Writes strands-check-<version>.json into the run folder.
"""

import os
import sys
import time

import numpy as np

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from dbb_format import package, strands  # noqa: E402

REST_TOL_CM = 0.01
ROOT_P99_TOL_CM = 0.05
ROOT_MAX_TOL_CM = 0.5
STATES = ("rest", "pose1", "pose2", "pose3")


def read_truth(path, n, all_points):
    """(counts, groups, points in Daz cm, k x 3) of a truth file with `n` strands: every point, or one root each.
    None when its size does not fit `n` strands (Daz drew another number)."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 8 * n:
        return None
    counts = np.frombuffer(data, dtype="<u4", count=n)
    groups = np.frombuffer(data, dtype="<u4", count=n, offset=4 * n)
    if len(data) != 8 * n + 12 * (int(counts.sum()) if all_points else n):
        return None
    return counts, groups, np.frombuffer(data, dtype="<f4", offset=8 * n).reshape(-1, 3).astype(np.float64)


def curve_points_daz(obj):
    """Evaluated points of a curves object in Daz world space (cm), n x 3."""
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pos = ev.data.attributes["position"]
    flat = np.empty(3 * len(pos.data), dtype=np.float32)
    pos.data.foreach_get("vector", flat)
    p = flat.astype(np.float64).reshape(-1, 3)
    mw = np.array(ev.matrix_world, dtype=np.float64)
    p = p @ mw[:3, :3].T + mw[:3, 3]
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1) * 100.0


def stats(d):
    d = np.sort(d)
    return {"max": float(d[-1]), "median": float(d[len(d) // 2]), "p99": float(d[int(len(d) * 0.99)]),
            "count": int(len(d))}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    strict = args.get("roots", "relaxed") == "strict"
    version = bpy.app.version_string
    checks, info = {}, {"blender": version}
    rest_counts = None
    for state in STATES:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        pkg_dir = os.path.join(run, "pkg-" + state)
        t = time.monotonic()
        report = importer.import_package(pkg_dir, bpy.context)
        info[f"{state}_import_s"] = round(time.monotonic() - t, 2)
        info[f"{state}_timings"] = report["timings"]
        pkg = package.read_package(pkg_dir)
        hair_recs = [o for o in pkg.object_list() if o.get("strands")]
        checks[f"{state}_one_strands_object"] = len(hair_recs) == 1
        if len(hair_recs) != 1:
            continue
        rec = hair_recs[0]
        entry = report["objects"][rec["id"]]
        info[f"{state}_strands_report"] = entry.get("strands")
        obj = bpy.data.objects[entry["object"]]
        truth = read_truth(os.path.join(run, f"truth-{state}.bin"), rec["strands"]["strand_count"], state == "rest")
        checks[f"{state}_strand_count"] = truth is not None
        if truth is None:
            continue
        counts, groups, want = truth
        pcounts, pmats, _ = strands.read(pkg_dir, rec)
        got_counts = np.array([len(c.points) for c in obj.data.curves])
        checks[f"{state}_counts"] = len(got_counts) == len(counts) and bool((got_counts == counts).all()) and \
            bool((np.frombuffer(pcounts, dtype=np.uint32) == counts).all())
        if state != "rest":  # Daz draws the same strands in every pose
            checks[f"{state}_same_strands_as_rest"] = rest_counts is not None and len(counts) == len(rest_counts) \
                and bool((counts == rest_counts).all())
        else:
            rest_counts = counts
            # the package's material indices are Daz's material groups mapped to its materials
            names = [m["name"] for m in rec["materials"]]
            info["materials"] = names
            info["groups_to_materials"] = sorted({(int(g), int(m)) for g, m in zip(groups, pmats)})
            checks["materials_consistent"] = len({int(g) for g in groups}) == len({(int(g), int(m)) for g, m
                                                                                  in zip(groups, pmats)})
            # radius from the first strand's material's "Line Start/End Width [(mm)]": half the width, in metres
            want_r = [0.0005 * w for w in importer.hair.material_widths(rec["materials"][int(pmats[0])])]
            info["widths_mm"] = [importer.hair.material_widths(m) for m in rec["materials"]]
            radius = np.empty(len(obj.data.points), dtype=np.float32)
            obj.data.attributes["radius"].data.foreach_get("value", radius)
            got_r = [float(radius[0]), float(radius[int(counts[0]) - 1])]
            info["radius_first_strand_m"] = {"got": got_r, "want": want_r}
            checks["radius"] = all(abs(g - w) < 1e-9 for g, w in zip(got_r, want_r))
        if not checks[f"{state}_counts"]:
            info[f"{state}_counts"] = [len(got_counts), len(counts), int(got_counts.sum()), int(counts.sum())]
            continue
        got = curve_points_daz(obj)
        starts = np.cumsum(got_counts) - got_counts
        if state == "rest":
            d = np.linalg.norm(got - want, axis=1)
            info["rest_error_cm"] = stats(d)
            checks["rest_points"] = float(d.max()) <= REST_TOL_CM
        else:
            d = np.linalg.norm(got[starts] - want, axis=1)
            s = info[f"{state}_root_error_cm"] = stats(d)
            if strict:  # Strand-Based Hair: plan item 8.2's original criterion
                checks[f"{state}_roots"] = s["max"] <= ROOT_P99_TOL_CM
            else:
                checks[f"{state}_roots"] = s["p99"] <= ROOT_P99_TOL_CM and s["max"] <= ROOT_MAX_TOL_CM
        surface = obj.get("dbb_strand_surface")
        info[f"{state}_surface"] = surface.name if surface else None
        checks[f"{state}_bound"] = surface is not None and [m.name for m in obj.modifiers] == ["Daz Strands"]

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"strands-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
