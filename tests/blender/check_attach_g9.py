# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12.4 acceptance (2) and (3), Blender side: the packages of a tests/daz/attach_g9.dsa run.

Run: python -I tools/blender_run.py --version all tests/blender/check_attach_g9.py -- --run work/daz-runs/<time>-Attach
Checks:
  - pkg-shirt, pkg-hair and pkg-shirt-changed hold one object each, pkg-both the two, with fitted_to naming Genesis 9;
  - pkg-both (the shirt and the hair sent together) attaches both, at rest within 0.001 cm of Daz;
  - at rest and in 3 poses: Genesis 9 imported alone in that pose, then the shirt and the hair each alone: both attach
    to its armature (no new armature, parented to it), and their vertices equal what Daz computed within 0.001 cm (the
    hair every hair_step-th vertex);
  - the shirt sent after a body morph was dialled on Genesis 9 (pkg-shirt-changed) comes in on its own with a warning;
  - plan item 14.1: Genesis 9 at rest given Ferry's Rigify rig, then the shirt alone: it attaches to the Daz armature,
    and in 3 random poses of the controls its vertices equal, within 0.001 cm, those of the shirt attached without
    Rigify when the Daz bones the rig poses are given the same pose, with the Daz limits off as the rig turns them
    off (plan item 17.3; negative control: with them on the random poses get clamped, more than 0.01 cm off).
For comparison (reported, not checked): the whole family imported in each pose, against Daz and against the attached
objects. Writes attach-check-<version>.json into the run folder.
"""

import json
import os
import sys

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import (chunk, evaluated_vertices, max_error, pose_matrices, random_rigify_pose,  # noqa: E402
                     set_pose_matrices)
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
POSES = ("rest", "pose1", "pose2", "pose3")
RIGIFY_AMPLITUDES = (10, 20, 35)  # degrees: one pose of the Rigify controls each


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def armatures():
    return [o for o in bpy.data.objects if o.type == "ARMATURE"]


def error(got, want):
    return max_error(got, want) if len(got) == len(want) else float("inf")


def only_object(report):
    (entry,) = report["objects"].values()
    return bpy.data.objects[entry["object"]], entry


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    names, step = truth["names"], truth["hair_step"]
    checks, info = {}, {}

    fitted = {}
    for name in ("pkg-shirt", "pkg-hair", "pkg-shirt-changed", "pkg-both"):
        if not os.path.isfile(os.path.join(run, name, "manifest.json")):
            fitted[name], info[name] = None, "missing"
            checks[f"{name}_fitted_to_figure"] = False
            continue
        pkg = package.read_package(os.path.join(run, name), strict=True)
        recs = pkg.object_list()
        ft = recs[0].get("fitted_to") if recs else None
        fitted[name] = ft
        checks[f"{name}_fitted_to_figure"] = len(recs) == (2 if name == "pkg-both" else 1) and all(
            (r.get("fitted_to") or {}).get("name") == names["figure"] for r in recs)
        info[name] = {"objects": [r["id"] for r in recs], "bones": len(ft["centers"]) if ft else 0,
                      "samples": len(ft["samples"]) if ft else 0, "vertex_count": ft["vertex_count"] if ft else 0}
    if fitted["pkg-shirt"] and fitted["pkg-shirt-changed"]:  # how many samples the negative control's morph moves
        before = {s[0]: s[1:] for s in fitted["pkg-shirt"]["samples"]}
        info["changed_samples_moved"] = sum(
            1 for s in fitted["pkg-shirt-changed"]["samples"] if s[0] in before and max_error([s[1:]], [before[s[0]]]) > TOL_CM)

    attached_vertices = {}
    for p in POSES:
        importer = fresh()
        rf = importer.import_package(os.path.join(run, f"pkg-figure-{p}"), bpy.context, subdivision=False)
        (rig,) = armatures()
        rs = importer.import_package(os.path.join(run, "pkg-shirt"), bpy.context, subdivision=False)
        rh = importer.import_package(os.path.join(run, "pkg-hair"), bpy.context, subdivision=False)
        shirt, es = only_object(rs)
        hair, eh = only_object(rh)
        attached = all((e.get("attached_to") or {}).get("armature") == rig.name for e in (es, eh))
        checks[f"{p}_attached"] = attached and armatures() == [rig] and shirt.parent == rig and hair.parent == rig
        vs, vh = evaluated_vertices(shirt), evaluated_vertices(hair)[::step]
        attached_vertices[p] = (vs, vh)
        err_s, err_h = error(vs, chunk(truth["shirt"][p])), error(vh, chunk(truth["hair"][p]))
        checks[f"{p}_shirt_as_daz"] = err_s <= TOL_CM
        checks[f"{p}_hair_as_daz"] = err_h <= TOL_CM
        info[p] = {"shirt_cm": err_s, "hair_cm": err_h, "warnings": (rf["warnings"] + rs["warnings"] + rh["warnings"])[:12],
                   "attached_to": [es.get("attached_to"), eh.get("attached_to")],
                   "seconds": [rf["timings"]["total"], rs["timings"]["total"], rh["timings"]["total"]]}

    for p in POSES[1:]:  # the whole family in that pose, for comparison
        importer = fresh()
        rw = importer.import_package(os.path.join(run, f"pkg-whole-{p}"), bpy.context, subdivision=False)
        objs = {bpy.data.objects[e["object"]].get("dbb_name"): bpy.data.objects[e["object"]]
                for e in rw["objects"].values()}
        ws, wh = evaluated_vertices(objs[names["shirt"]]), evaluated_vertices(objs[names["hair"]])[::step]
        info[f"{p}_whole"] = {"shirt_cm": error(ws, chunk(truth["shirt"][p])),
                              "hair_cm": error(wh, chunk(truth["hair"][p])),
                              "attached_vs_whole_shirt_cm": error(attached_vertices[p][0], ws),
                              "attached_vs_whole_hair_cm": error(attached_vertices[p][1], wh)}

    # the shirt and the hair sent together without their figure: both attach, at rest as Daz has them
    checks["both_attached_as_daz"] = False
    importer = fresh()
    importer.import_package(os.path.join(run, "pkg-figure-rest"), bpy.context, subdivision=False)
    (rig,) = armatures()
    if fitted["pkg-both"] is not None:
        rb = importer.import_package(os.path.join(run, "pkg-both"), bpy.context, subdivision=False)
        objs = {bpy.data.objects[e["object"]].get("dbb_name"): bpy.data.objects[e["object"]]
                for e in rb["objects"].values()}
        both_s = error(evaluated_vertices(objs[names["shirt"]]), chunk(truth["shirt"]["rest"]))
        both_h = error(evaluated_vertices(objs[names["hair"]])[::step], chunk(truth["hair"]["rest"]))
        info["both"] = {"shirt_cm": both_s, "hair_cm": both_h, "warnings": rb["warnings"][:6]}
        checks["both_attached_as_daz"] = len(rb["objects"]) == 2 and armatures() == [rig] and all(
            (e.get("attached_to") or {}).get("armature") == rig.name for e in rb["objects"].values()) and \
            both_s <= TOL_CM and both_h <= TOL_CM

    # negative control: Genesis 9 changed in Daz since it was sent
    importer = fresh()
    importer.import_package(os.path.join(run, "pkg-figure-rest"), bpy.context, subdivision=False)
    rc = importer.import_package(os.path.join(run, "pkg-shirt-changed"), bpy.context, subdivision=False)
    _obj, ec = only_object(rc)
    info["changed_warnings"] = rc["warnings"][:6]
    checks["changed_shape_on_own"] = "attached_to" not in ec and len(armatures()) == 2 and any(
        "imported on its own" in w and "another shape" in w for w in rc["warnings"])

    # plan item 14.1: Genesis 9 given Ferry's Rigify rig, then the shirt alone: it attaches and follows the controls as
    # the shirt attached to Genesis 9 without Rigify (checked against Daz above) follows the same pose of the Daz bones
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    follow = list(rigify_rig.plan()[1])  # the Daz bones the Rigify rig poses, parents first
    importer = fresh()
    addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    importer.import_package(os.path.join(run, "pkg-figure-rest"), bpy.context, subdivision=False)
    (arm,) = armatures()
    control = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
    rr = importer.import_package(os.path.join(run, "pkg-shirt"), bpy.context, subdivision=False)
    shirt, er = only_object(rr)
    info["rigify"] = {"warnings": rr["warnings"][:6], "attached_to": er.get("attached_to")}
    checks["rigify_shirt_attached"] = (er.get("attached_to") or {}).get("armature") == arm.name and \
        shirt.parent == arm and rr["armatures"] == {}
    at_rest = evaluated_vertices(shirt)
    posed = []
    for k, amplitude in enumerate(RIGIFY_AMPLITUDES):
        random_rigify_pose(control, 1410 + k, amplitude)
        posed.append((pose_matrices(arm, follow), evaluated_vertices(shirt)))
    info["rigify"]["shirt_moved_cm"] = [max_error(v, at_rest) for _, v in posed]
    checks["rigify_controls_move_shirt"] = min(info["rigify"]["shirt_moved_cm"]) > 1.0
    info["rigify"]["daz_limits_off"] = importer.limits_state(arm) is False
    importer = fresh()
    importer.import_package(os.path.join(run, "pkg-figure-rest"), bpy.context, subdivision=False)
    (arm,) = armatures()
    shirt_ref, _ = only_object(importer.import_package(os.path.join(run, "pkg-shirt"), bpy.context, subdivision=False))
    # the Rigify rig turns the Daz bones' limits off (plan item 17.3), so the same pose of the Daz bones is compared
    # with them off; with them on (negative control) the random control poses get clamped
    clamped = []
    for on in (True, False):
        importer.set_limits(arm, on)
        for k, (matrices, want) in enumerate(posed):
            copied = set_pose_matrices(arm, matrices)
            err = error(evaluated_vertices(shirt_ref), want)
            if on:
                clamped.append(err)
                continue
            info["rigify"][f"pose{k}"] = {"shirt_cm": err, "bone_copy_m": copied}
            checks[f"rigify_pose{k}_as_without_rigify"] = err <= TOL_CM and copied < 1e-5
    info["rigify"]["negative_limits_on_cm"] = clamped
    checks["rigify_limits_off_like_the_reference"] = info["rigify"]["daz_limits_off"]
    checks["negative_rigify_reference_with_limits"] = max(clamped) > 10 * TOL_CM

    version = ".".join(str(n) for n in bpy.app.version)
    _ext.finish(args, checks, info, os.path.join(run, f"attach-check-{version}.json"))


main()
