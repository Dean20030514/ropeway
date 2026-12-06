"""Plan item 8.4 acceptance, step 4 of 4: what Daz made of the clothing (tests/daz/fit_clothing_g9.dsa) against what
Blender had (tests/blender/make_clothing_g9.py), for this Blender version's output.

Run: python -I tools/blender_run.py --version all tests/blender/check_clothing_g9.py --
         --run work/daz-runs/<time>-ClothFit --root work/clothing-g9
Checks, for the top and the skirt (<Name>: fitted by the plugin; <Name>Obj: Daz's own Transfer Utility on the same
mesh from an OBJ, the same settings):
  - loaded: the package loaded, the item was fitted (bones in the loader's report and on the node, a skin binding,
    follows Genesis 9) and saved as an asset;
  - daz_mesh: vertex count, faces, the UV of every face corner and the material of every face as Blender had them
    (read from the package Daz exported of the fitted item);
  - rest_fit: how far the fitted item at rest is from where Blender modelled it is recorded, and the loader reports
    that distance (fit_error); "Reverse Source Shape From Target" moves it where the figure's own shape differs from
    its base (not a bound of the plan's acceptance; compared with Daz's own result below);
  - moves: in each of the 3 poses it moves (more than 1 cm somewhere);
  - same_as_daz_tu: in every state within 0.001 cm of <Name>Obj, and the share of vertices more than 0.1 cm inside
    the body (nearest body face, signed) the same; both recorded;
  - follows_morph: with the body shape BaseMasculine_body_bs_Body at 1 it moves with the body (more than 0.5 cm);
  - reexport: imported into Blender from Daz's package of each state, within 0.001 cm of Daz (both items);
  - reload: the saved asset loaded onto Genesis 9 in a new scene follows it and matches the fitted item at rest and in
    pose 1 (0.001 cm), and with the body shape within 0.01 cm (auto-follow morphs are not saved with the asset: Daz
    projects the body shape onto it again when it is loaded).
Writes clothing-check-<version>.json into the run folder.
"""

import json
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
RELOAD_MORPH_CM = 1e-2
POKE_CM = 0.1
MOVE_CM = 1.0
MORPH_CM = 0.5
UV_TOL = 1e-6
POSES = ("pose1", "pose2", "pose3")
STATES = ("rest",) + POSES + ("morph",)


def chunk(flat):
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def inside_share(tree, points):
    """(share, count) of points more than POKE_CM inside the body: behind the nearest body face."""
    count = 0
    for p in points:
        loc, normal, _, dist = tree.find_nearest(Vector(p))
        if loc is not None and dist > POKE_CM and (Vector(p) - loc).dot(normal) < 0:
            count += 1
    return count / len(points), count


def displacement(a, b):
    return max(((x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2 + (x[2] - y[2]) ** 2) ** 0.5 for x, y in zip(a, b))


def mesh_checks(rec, exp):
    """The fitted item as Daz has it (its record in Daz's package) against Blender's mesh."""
    m = rec["mesh"]
    out = {"vertex_count": m["vertex_count"] == exp["vertex_count"], "faces": m["faces"] == exp["faces"]}
    uv = m["uv_sets"][0] if m["uv_sets"] else None
    worst = float("inf")
    if uv and out["faces"]:
        worst = 0.0
        for fi, corners in enumerate(exp["face_uvs"]):
            for c, want in enumerate(corners):
                got = uv["coords"][uv["face_indices"][fi][c]]
                worst = max(worst, abs(got[0] - want[0]), abs(got[1] - want[1]))
    out["uvs"] = worst < UV_TOL
    names = [rec["materials"][i]["name"] for i in m["face_materials"]]
    out["materials"] = names == exp["face_materials"]
    groups = sorted({m["face_groups"][i] for i in m["face_group_indices"]})
    return out, {"uv_error": worst, "face_groups": groups, "materials": sorted(set(names))}


def main():
    args = _ext.script_args()
    run, root = os.path.abspath(args["run"]), os.path.abspath(args["root"])
    version = bpy.app.version_string
    tag = "%d%d" % bpy.app.version[:2]
    with open(os.path.join(root, tag, "expected.json"), encoding="ascii") as f:
        expected = json.load(f)
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)["tags"][tag]
    with open(os.path.join(run, tag, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    states = {s: {k: chunk(v) for k, v in truth["states"][s].items()} for s in STATES}
    checks, info = {}, {"blender": version, "tag": tag, "content": daz["content"], "morph": daz["morph"]}

    rest_pkg = package.read_package(os.path.join(run, tag, "pkg-rest"))
    recs = {o["id"]: o for o in rest_pkg.object_list()}
    body_faces = recs["Genesis9"]["mesh"]["faces"]
    trees = {s: BVHTree.FromPolygons([Vector(v) for v in states[s]["Genesis9"]], body_faces) for s in STATES}
    loaded = {item["name"]: item for item in daz["loaded"]}

    for exp in expected["garments"]:
        n, base = exp["name"], exp["name"] + "Obj"
        lr = loaded.get(n, {})
        fitted = (lr.get("clothing") or [{}])[0]
        d = daz["describe"].get(n, {})
        info[f"{n}_loaded"] = {"fitted": fitted, "warnings": lr.get("warnings"), "describe": d,
                               "baseline": daz["baseline"].get(n), "describe_baseline": daz["describe"].get(base)}
        checks[f"{n}_loaded"] = bool(lr.get("ok")) and fitted.get("saved") == exp["saved_path"] \
            and d.get("follows") == "Genesis9" and d.get("bones", 0) > 0 and d.get("skin", {}).get("used", 0) > 0
        checks[f"{n}_loaded_report"] = fitted.get("bones") == d.get("bones") and fitted.get("vertices") == \
            exp["vertex_count"] and fitted.get("label") == exp["label"]

        mc, mi = mesh_checks(recs[n], exp)
        info[f"{n}_daz_mesh"] = mi
        info[f"{n}_daz_tu_mesh"] = mesh_checks(recs[base], exp)[1]
        for k, v in mc.items():
            checks[f"{n}_daz_mesh_{k}"] = v

        rest = states["rest"][n]
        offsets = sorted(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
                         for a, b in zip(rest, exp["vertices"]))
        info[f"{n}_rest_fit_cm"] = {"max": offsets[-1], "median": offsets[len(offsets) // 2],
                                    "over_0.01": sum(o > 0.01 for o in offsets), "loader_fit_error": fitted.get("fit_error")}
        checks[f"{n}_rest_fit_reported"] = fitted.get("fit_error") is not None \
            and abs(fitted["fit_error"] - offsets[-1]) < TOL_CM

        for s in POSES:
            moved = displacement(states[s][n], rest)
            info[f"{n}_{s}_moved_cm"] = moved
            checks[f"{n}_moves_{s}"] = moved > MOVE_CM

        for s in STATES:
            ours, theirs = states[s][n], states[s][base]
            gap = max_error(ours, theirs) if len(ours) == len(theirs) else float("inf")
            share, count = inside_share(trees[s], ours)
            share_tu, count_tu = inside_share(trees[s], theirs)
            info[f"{n}_{s}_inside"] = {"plugin": share, "plugin_vertices": count, "daz_tu": share_tu,
                                       "daz_tu_vertices": count_tu, "vertices": len(ours), "gap_to_daz_tu_cm": gap}
            checks[f"{n}_same_as_daz_tu_{s}"] = gap < TOL_CM and count == count_tu
        # the tube was made outside the body: at rest nothing is inside (also shows the sign test points outwards)
        checks[f"{n}_rest_outside"] = info[f"{n}_rest_inside"]["plugin_vertices"] == 0

        morphed = displacement(states["morph"][n], rest)
        info[f"{n}_morph_moved_cm"] = morphed
        checks[f"{n}_follows_morph"] = morphed > MORPH_CM

        rl = daz["reload"].get(n, {})
        info[f"{n}_reload"] = rl
        checks[f"{n}_reload"] = not rl.get("error") and rl.get("describe", {}).get("follows") == "Genesis9" \
            and all(rl.get(k) is not None and rl[k] < tol for k, tol in
                    (("rest", TOL_CM), ("pose1", TOL_CM), ("morph", RELOAD_MORPH_CM)))

    # back to Blender: each state's package, evaluated as Blender shows it
    names = [e["name"] for e in expected["garments"]]
    names += [n + "Obj" for n in names]
    for s in STATES:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(os.path.join(run, tag, "pkg-" + s), bpy.context)
        if s == "rest":
            info["import_warnings"] = report["warnings"]
        for n in names:
            obj = bpy.data.objects[report["objects"][n]["object"]]
            got = evaluated_vertices(obj)
            err = max_error(got, states[s][n]) if len(got) == len(states[s][n]) else float("inf")
            info[f"{n}_reexport_{s}_cm"] = err
            checks[f"{n}_reexport_{s}"] = err < TOL_CM

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"clothing-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
