# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 14.3 acceptance (2), Blender side: the packages of a tests/daz/topup_g9.dsa run.

Run: python -I tools/blender_run.py --version all tests/blender/check_topup_g9.py -- --run work/daz-runs/<time>-TopUp
Checks (tolerance 0.01 mm = 0.001 cm):
  - pkg-top reads strictly (format rule 26: slider updates, no mesh), updates Genesis 9 (with figures of its family
    fitted to it), is smaller than pkg-whole; Send to Blender.dsa (no dialog, slidersOnly) wrote the same object files;
  - Genesis 9 imported whole, posed, without the top-up group's sliders (pkg-whole), then pkg-top: nothing is imported,
    the armature is the one there, the dialled controls are new sliders, the sliders the figure had keep their values,
    and at three values of the dialled controls every vertex of every object of the family (the shirt included) is
    within 0.001 cm of what Daz showed;
  - pkg-top-baked onto pkg-whole-baked (the group's control at 0.5 when the figure was sent whole) is refused, and the
    scene is left as it was;
  - negative control, off by more than 10 times the tolerance: pkg-whole alone at the first value.
Writes topup-check-<version>.json into the run folder.
"""

import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, evaluated_vertices, folder_size, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
NEGATIVE = 10 * TOL_CM
WAIST = "Genesis9:body_ctrl_WaistBend"  # dialled to 0.3 before the whole send, one of its sliders


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def meshes():
    """{Daz node name: mesh object} of what is in the scene."""
    return {o.get("dbb_name"): o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name")}


def armatures():
    return [o for o in bpy.data.objects if o.type == "ARMATURE"]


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
    a, b = os.path.join(a, "objects"), os.path.join(b, "objects")
    if not (os.path.isdir(a) and os.path.isdir(b)) or sorted(os.listdir(a)) != sorted(os.listdir(b)):
        return False
    for name in os.listdir(a):
        with open(os.path.join(a, name), "rb") as fa, open(os.path.join(b, name), "rb") as fb:
            if fa.read() != fb.read():
                return False
    return True


def props(arm):
    return {str(x["id"]): str(x["prop"]) for x in arm.get("dbb_sliders", [])}


def dial(arm, dialled, k):
    """The dialled controls at their k-th value (1-3), those the armature has a slider for; returns how many."""
    p, n = props(arm), 0
    for cid, values in dialled.items():
        if cid in p and p[cid] in arm:
            arm[p[cid]] = float(values[k - 1])
            n += 1
    arm.update_tag()
    bpy.context.view_layer.update()
    return n


def scene_state():
    objs = meshes()
    keys = {n: len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0 for n, o in objs.items()}
    return sorted(o.name for o in bpy.data.objects), keys, [sorted(a.keys()) for a in armatures()]


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load(os.path.join(run, "result.json"))
    family = daz["info"]["family"]
    top = daz["info"]["topUp"]
    dialled = top["dialled"]
    version = ".".join(str(n) for n in bpy.app.version)
    checks, info = {}, {"blender": bpy.app.version_string, "family": family, "top_up": top}

    info["daz"] = {"errors": daz["errors"], "exports": daz["exports"], "timings": daz["timings"]}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"] and daz["info"].get("shirt") is not None and \
        len(dialled) >= 2
    whole_bytes = folder_size(os.path.join(run, "pkg-whole"))
    top_bytes = folder_size(os.path.join(run, "pkg-top"))
    info["package_bytes"] = {"pkg-whole": whole_bytes, "pkg-top": top_bytes}
    try:
        pkg = package.read_package(os.path.join(run, "pkg-top"), strict=True)
        objs = pkg.object_list()
        root = objs[0]
        checks["package_valid"] = all(o["update"] == "sliders" for o in objs) and root["name"] == family[0] and \
            root["update_of"] is not None and all(o["name"] in family for o in objs) and \
            set(dialled) <= {c["id"] for c in root["controls"] if c["slider"]} and top_bytes < whole_bytes
        info["package"] = {"objects": {o["name"]: {"morphs": len(o["morphs"]), "controls": len(o["controls"]),
                                                   "sliders": sum(c["slider"] for c in o["controls"]),
                                                   "offsets": len(o["offset_channels"]),
                                                   "pivots": len(o["driven_pivots"])} for o in objs}}
    except Exception as e:  # noqa: BLE001  (reported as a failed check)
        checks["package_valid"] = False
        info["package_error"] = f"{type(e).__name__}: {e}"
    checks["menu_script_package"] = same_objects(os.path.join(run, "pkg-top"), os.path.join(run, "pkg-top-action"))

    truths = {k: load(os.path.join(run, "truth", f"value{k}.json")) for k in (1, 2, 3)}
    importer = fresh()
    t = time.monotonic()
    importer.import_package(os.path.join(run, "pkg-whole"), bpy.context)
    info["whole_import_s"] = round(time.monotonic() - t, 2)
    arm = armatures()[0]
    alone = compare(truths[1])  # negative control: the dialled controls are not sliders yet
    info["whole_alone"] = alone
    checks["negative_whole_alone"] = dial(arm, dialled, 1) == 0 and alone["error_cm"] > NEGATIVE
    waist = props(arm).get(WAIST)
    waist_before = float(arm[waist]) if waist else -1.0
    before = scene_state()
    t = time.monotonic()
    r = importer.import_package(os.path.join(run, "pkg-top"), bpy.context)
    info["top_up_s"] = round(time.monotonic() - t, 2)
    upd = next(iter(r["objects"].values()))["updated"]
    info["top_up"] = {"warnings": r["warnings"], "new_sliders": len(upd["sliders"]),
                      "added_keys": upd["added_keys"], "rewritten_keys": upd["rewritten_keys"],
                      "helper_bones": upd["helper_bones"], "arkit": upd["arkit"]}
    after = scene_state()
    checks["nothing_imported"] = r["update"] == "sliders" and after[0] == before[0] and armatures() == [arm]
    info["waist_bend"] = [waist_before, float(arm[waist]) if waist else None]
    checks["new_sliders"] = set(dialled) <= set(upd["sliders"]) and waist is not None and \
        abs(float(arm[waist]) - waist_before) < 1e-9 and abs(waist_before - 0.3) < 1e-6
    for k in (1, 2, 3):
        n = dial(arm, dialled, k)
        c = compare(truths[k])
        info[f"value{k}"] = c
        checks[f"value{k}"] = n == len(dialled) and not c["absent"] and c["error_cm"] <= TOL_CM

    importer = fresh()
    importer.import_package(os.path.join(run, "pkg-whole-baked"), bpy.context)
    before = scene_state()
    try:
        importer.import_package(os.path.join(run, "pkg-top-baked"), bpy.context)
        refused, message = False, "not refused"
    except importer.ImportError_ as e:
        refused, message = "another shape" in str(e), str(e)
    info["baked"] = message
    checks["baked_refused"] = refused and scene_state() == before
    _ext.finish(args, checks, info, os.path.join(run, f"topup-check-{version}.json"))


main()
