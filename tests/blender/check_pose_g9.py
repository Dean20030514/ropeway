# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 14.2 acceptance (2), Blender side: the packages of a tests/daz/pose_g9.dsa run.

Run: python -I tools/blender_run.py --version all tests/blender/check_pose_g9.py -- --run work/daz-runs/<time>-Pose
Checks (tolerance 0.01 mm = 0.001 cm):
  - every pose update package reads strictly (format rule 26: no mesh), updates Genesis 9 (with figures of its family
    fitted to it) and is under a twentieth of pkg-whole; Send to Blender.dsa (no dialog, poseOnly) wrote pkg-pose1's object files;
  - Genesis 9 imported whole at rest (pkg-whole), then pkg-pose1, pkg-pose2 (sent with only the shirt selected) and
    pkg-pose3 (the hip, a shoulder and the figure node moved too) one after the other: each time nothing is imported,
    the armature is the one there, no bone or slider is reported missing, the three sliders take Daz's values, and
    every vertex of every object of the family (the shirt included) is within 0.001 cm of what Daz showed;
  - pkg-anim (pose only, 30 frames) onto Genesis 9 imported whole at rest: a new action, and at 5 frames every vertex
    within 0.001 cm of Daz;
  - pkg-pose-changed (a body morph dialled in Daz since pkg-whole) is refused, and the scene is left as it was;
  - pkg-pose1 onto Genesis 9 given Ferry's Rigify rig: the pose goes onto the controls and every vertex is within
    0.001 cm of Daz (the random pose turns every bone, the fingers' first segments, thumbs and metacarpals included:
    plan item 17.4; before it this was only reported, 0.31 cm);
  - negative controls, each off by more than 10 times the tolerance: Genesis 9 at rest against pose1; the animation
    at one frame against the truth of another.
Reported, not checked: the update import times. Writes pose-check-<version>.json into the run folder.
"""

import json
import os
import sys
import time

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, evaluated_vertices, folder_size, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
NEGATIVE = 10 * TOL_CM
POSES = ("pose1", "pose2", "pose3")
SLIDER_VALUES = {"Genesis9:body_ctrl_WaistBend": 0.3, "Genesis9:facs_ctrl_vW": 0.4,
                 "Genesis9:body_ctrl_rThumbFist": 0.7}  # pose k: value * k / 3, as pose_g9.dsa dials them


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fresh(rigify=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    if rigify:
        addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
    return importer


def armatures():
    return [o for o in bpy.data.objects if o.type == "ARMATURE"]


def meshes():
    """{Daz node name: mesh object} of what is in the scene."""
    return {o.get("dbb_name"): o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name")}


def compare(truth):
    """{error_cm, where, objects, absent}: every object of the family Daz showed against the scene's."""
    objs = meshes()
    out = {"error_cm": 0.0, "where": None, "objects": {}, "absent": []}
    for name, flat in truth.items():
        o = objs.get(name)
        if o is None:
            out["absent"].append(name)
            continue
        got = evaluated_vertices(o)
        e = max_error(got, chunk(flat)) if 3 * len(got) == len(flat) else float("inf")
        out["objects"][name] = e
        if e > out["error_cm"]:
            out["error_cm"], out["where"] = e, name
    return out


def same_objects(a, b):
    """The object files of two packages are byte for byte the same."""
    a, b = os.path.join(a, "objects"), os.path.join(b, "objects")
    if not (os.path.isdir(a) and os.path.isdir(b)) or sorted(os.listdir(a)) != sorted(os.listdir(b)):
        return False
    for name in os.listdir(a):
        with open(os.path.join(a, name), "rb") as fa, open(os.path.join(b, name), "rb") as fb:
            if fa.read() != fb.read():
                return False
    return True


def slider_values(arm):
    props = {x["id"]: x["prop"] for x in arm.get("dbb_sliders", [])}
    return {cid: (float(arm[props[cid]]) if cid in props and props[cid] in arm else None) for cid in SLIDER_VALUES}


def missing_warnings(report):
    """Bones or sliders the update left out (not in the armature, or a fitted figure's joint centres moved)."""
    return [w for w in report["warnings"] if "left out" in w]


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load(os.path.join(run, "result.json"))
    family = daz["info"]["family"]
    figure = family[0]
    version = ".".join(str(n) for n in bpy.app.version)
    checks, info = {}, {"blender": bpy.app.version_string, "family": family}

    # --- the Daz run and the packages
    info["daz"] = {"errors": daz["errors"], "exports": daz["exports"], "info": daz["info"],
                   "timings": daz["timings"]}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"] and daz["info"].get("shirt") is not None
    whole_bytes = folder_size(os.path.join(run, "pkg-whole"))
    info["package_bytes"] = {"pkg-whole": whole_bytes}
    for name in [f"pkg-{p}" for p in POSES] + ["pkg-anim", "pkg-pose-changed", "pkg-pose-action"]:
        folder = os.path.join(run, name)
        try:
            pkg = package.read_package(folder, strict=True)
        except Exception as e:  # noqa: BLE001  (a package that does not read is reported, not raised)
            info[name] = f"{type(e).__name__}: {e}"
            checks[f"{name}_valid"] = False
            continue
        recs = pkg.object_list()
        info["package_bytes"][name] = folder_size(folder)
        info[name] = {"objects": [r["name"] for r in recs]}
        checks[f"{name}_valid"] = [r["name"] for r in recs if not r["conform_target"]] == [figure] and all(
            r.get("update") == "pose" and r["name"] in family for r in recs) and \
            info["package_bytes"][name] < whole_bytes / 20
    checks["menu_script_package"] = same_objects(os.path.join(run, "pkg-pose1"), os.path.join(run, "pkg-pose-action"))

    # --- three poses one after the other onto Genesis 9 imported whole at rest
    truth = {p: load(os.path.join(run, "truth", f"{p}.json")) for p in POSES}
    importer = fresh()
    t = time.monotonic()
    rw = importer.import_package(os.path.join(run, "pkg-whole"), bpy.context, subdivision=False)
    info["whole_import_seconds"] = time.monotonic() - t
    (arm,) = armatures()
    names = sorted(o.name for o in bpy.data.objects)
    info["whole_warnings"] = rw["warnings"][:12]
    rest = compare(truth["pose1"])  # negative control: Genesis 9 at rest is not pose1
    info["negative_rest_vs_pose1"] = {"error_cm": rest["error_cm"], "where": rest["where"]}
    checks["negative_rest_vs_pose1"] = rest["error_cm"] > NEGATIVE
    for k, p in enumerate(POSES, 1):
        t = time.monotonic()
        r = importer.import_package(os.path.join(run, f"pkg-{p}"), bpy.context, subdivision=False)
        seconds = time.monotonic() - t
        e = compare(truth[p])
        got = slider_values(arm)
        info[p] = {"seconds": seconds, "error_cm": e["error_cm"], "where": e["where"], "objects": e["objects"],
                   "absent": e["absent"], "sliders": got, "updated": [x.get("updated") for x in r["objects"].values()],
                   "warnings": r["warnings"][:12]}
        print(f"{p}: {e['error_cm']:.6f} cm ({e['where']}), {seconds:.2f} s")
        checks[f"{p}_nothing_imported"] = r.get("update") == "pose" and r["armatures"] == {} and \
            sorted(o.name for o in bpy.data.objects) == names and armatures() == [arm] and \
            [(x.get("updated") or {}).get("armature") for x in r["objects"].values()] == [arm.name]
        checks[f"{p}_nothing_missing"] = not missing_warnings(r)
        checks[f"{p}_sliders"] = all(got[c] is not None and abs(got[c] - v * k / 3) < 1e-6
                                     for c, v in SLIDER_VALUES.items())
        checks[f"{p}_as_daz"] = e["error_cm"] <= TOL_CM and not e["absent"] and \
            daz["info"].get("shirt") in e["objects"]

    # --- the pose with a body morph dialled since pkg-whole: refused, nothing changed
    before = {n: evaluated_vertices(o) for n, o in meshes().items()}
    try:
        importer.import_package(os.path.join(run, "pkg-pose-changed"), bpy.context, subdivision=False)
        why = "not refused"
    except importer.ImportError_ as e:
        why = str(e)
    after = meshes()
    info["changed_refused"] = why
    checks["changed_refused"] = "another shape" in why and "Send the whole figure" in why and \
        sorted(o.name for o in bpy.data.objects) == names and \
        all(max_error(evaluated_vertices(after[n]), v) == 0.0 for n, v in before.items())

    # --- the animation onto Genesis 9 imported whole at rest
    frames = daz["info"]["animFrames"]
    anim_truth = {f: load(os.path.join(run, "truth", f"frame-{f}.json")) for f in frames}
    importer = fresh()
    importer.import_package(os.path.join(run, "pkg-whole"), bpy.context, subdivision=False)
    (arm,) = armatures()
    t = time.monotonic()
    r = importer.import_package(os.path.join(run, "pkg-anim"), bpy.context, subdivision=False)
    upd = next(iter(r["objects"].values())).get("updated") or {}
    info["animation"] = {"seconds": time.monotonic() - t, "updated": upd, "warnings": r["warnings"][:12],
                         "animation": r.get("animation"), "frames": {}}
    worst = 0.0
    for f in frames:
        bpy.context.scene.frame_set(f)
        e = compare(anim_truth[f])
        info["animation"]["frames"][f] = {"error_cm": e["error_cm"], "where": e["where"], "absent": e["absent"]}
        print(f"frame {f:2d}: {e['error_cm']:.6f} cm ({e['where']})")
        worst = max(worst, e["error_cm"] if not e["absent"] else float("inf"))
    checks["animation_new_action"] = bool(upd.get("action")) and arm.animation_data is not None and \
        arm.animation_data.action is not None and arm.animation_data.action.name == upd["action"]
    checks["animation_nothing_missing"] = not missing_warnings(r)
    checks["animation_as_daz"] = worst <= TOL_CM
    bpy.context.scene.frame_set(frames[1])
    off = compare(anim_truth[frames[2]])["error_cm"]
    info["negative_animation_frame_off"] = off
    checks["negative_animation_frame_off"] = off > NEGATIVE

    # --- pose1 onto Genesis 9 given Ferry's Rigify rig: the pose goes onto the controls (plan item 17.4: the hands
    # too; reported only before it)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    importer = fresh(rigify=True)
    importer.import_package(os.path.join(run, "pkg-whole"), bpy.context, subdivision=False)
    (arm,) = armatures()
    added = rigify_rig.add_rigify(bpy.context, arm)
    r = importer.import_package(os.path.join(run, "pkg-pose1"), bpy.context, subdivision=False)
    e = compare(truth["pose1"])
    upd = next(iter(r["objects"].values())).get("updated") or {}
    info["rigify_pose1"] = {"control": added["rig"], "finger_twist": added.get("finger_twist"),
                            "error_cm": e["error_cm"], "where": e["where"], "objects": e["objects"], "updated": upd,
                            "warnings": r["warnings"][:12]}
    checks["rigify_pose1_as_daz"] = e["error_cm"] <= TOL_CM and not e["absent"] and upd.get("rigify") is not None

    _ext.finish(args, checks, info, os.path.join(run, f"pose-check-{version}.json"))


main()
