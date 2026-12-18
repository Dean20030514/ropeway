# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 4 acceptance: compare a tests/daz/load_g9.dsa run with the expected.json files that
tests/blender/export_g9_to_daz.py wrote (one per Blender version).

Usage: python -I tests/daz/check_load_g9.py <run folder>
Checks, per package:
  - the morph at 1 moves every vertex as the Blender shape key did, within 0.01 mm (0.001 cm);
  - slider label and group are the shape key's name and the exporter's group; limits 0..1; value carried over;
  - loading the same package again (the menu script, without its dialog) replaces the morph in place: one modifier,
    same deltas;
  - after the pose, every Genesis 9 bone's rotation is within 0.1 degrees of Blender's and its head within 0.01 cm;
    every channel shows what Blender showed (the manifest's `shown`, else the preset's value; plan item 17.2);
  - the only warning is the "not a Daz content directory" one.
And once: the loader refuses a morph for another vertex count and one for a figure that is not in the scene,
loading nothing; a daz_to_blender package is refused; no content directory of Daz is under work/; nothing was
written into the user's libraries (the folders the exporter would use there do not exist).
Exit code 0 = all passed.
"""

import json
import math
import os
import sys

TOL_DELTA_CM = 1e-3
TOL_DEG = 0.1
TOL_HEAD_CM = 1e-2
LIBRARIES = (
    "C:/Users/Public/Documents/My DAZ 3D Library",
    os.path.join(os.path.expanduser("~"), "Documents", "DAZ 3D", "Studio", "My Library").replace("\\", "/"),
)
OUR_FOLDERS = ("data/Daz 3D/Genesis 9/Base/Morphs/DazBlenderBridge", "People/Genesis 9/Poses/DazBlenderBridge")


def rotation_error_deg(a, b):
    """Angle of the rotation between the 3x3 parts of two 4x4 matrices.

    atan2 of the antisymmetric part and the trace: acos of the trace alone turns float32 rounding in Daz's matrices
    (1e-7) into errors of several hundredths of a degree near 0.
    """
    r = [[sum(a[i][k] * b[j][k] for k in range(3)) for j in range(3)] for i in range(3)]  # A * B^T
    s = math.sqrt((r[2][1] - r[1][2]) ** 2 + (r[0][2] - r[2][0]) ** 2 + (r[1][0] - r[0][1]) ** 2) / 2.0
    c = (r[0][0] + r[1][1] + r[2][2] - 1.0) / 2.0
    return math.degrees(math.atan2(s, c))


def check_package(rec, meas, expected, checks, info):
    tag = expected["tag"]
    em = expected["morph"]
    morph = next((m for m in rec.get("morphs", []) if m["name"] == em["name"]), None)
    checks[f"{tag}_morph_loaded"] = morph is not None and morph["found"]
    if morph is None or not morph["found"]:
        return
    measured = {d[0]: d[1:] for d in meas["deltas"].get(em["name"], [])}
    want = {int(i): d for i, d in em["deltas"].items()}
    worst = max(max(abs(a - b) for a, b in zip(measured.get(i, (0, 0, 0)), want.get(i, (0, 0, 0))))
                for i in set(measured) | set(want))
    info[f"{tag}_delta_error_cm"] = worst
    info[f"{tag}_moved_vertices"] = [len(measured), len(want)]
    checks[f"{tag}_morph_deltas"] = worst <= TOL_DELTA_CM and morph["vertexCount"] == em["vertex_count"]
    checks[f"{tag}_slider"] = (morph["label"] == em["label"] and morph["group"] == em["group"]
                               and morph["min"] == 0 and morph["max"] == 1 and abs(morph["value"] - em["value"]) < 1e-6)
    info[f"{tag}_slider"] = {k: morph[k] for k in ("label", "group", "min", "max", "value")}
    mod = rec.get("module", {})
    checks[f"{tag}_module_report"] = (mod.get("ok") is True and len(mod.get("morphs", [])) == 1
                                      and mod["morphs"][0]["updated"] is False and mod["morphs"][0]["mapped"] is False)
    after = next((m for m in rec.get("afterMenu", []) if m["name"] == em["name"]), {})
    checks[f"{tag}_reloaded_in_place"] = (rec.get("menuExecute") == "true" and after.get("modifiers") == 1
                                          and after.get("deltas") == len(want))
    # DzScript.result() gave null in Daz Studio 6.26: recorded, not checked (callers that need the report use the module)
    info[f"{tag}_menu_result"] = rec.get("menuResult")

    rot = head = 0.0
    worst_bone = None
    posed = meas.get("posed") or {}
    for name, b in expected["pose"]["bones"].items():
        d = posed.get(name)
        if d is None:
            checks[f"{tag}_bone_{name}_present"] = False
            continue
        e = rotation_error_deg(d["W"], b["W"])
        if e > rot:
            rot, worst_bone = e, name
        head = max(head, max(abs(x - y) for x, y in zip(d["head"], b["head"])))
    info[f"{tag}_pose"] = {"bones": len(expected["pose"]["bones"]), "rotation_error_deg": rot, "worst_bone": worst_bone,
                           "head_error_cm": head}
    checks[f"{tag}_pose_rotations"] = bool(posed) and rot <= TOL_DEG
    checks[f"{tag}_pose_heads"] = bool(posed) and head <= TOL_HEAD_CM
    ch = rec.get("channels", {})
    info[f"{tag}_channels"] = ch
    checks[f"{tag}_channels_reached"] = ch.get("missing") == 0 and not ch.get("off")

    warnings = mod.get("warnings", [])
    info[f"{tag}_warnings"] = warnings
    checks[f"{tag}_warnings"] = all("is not a Daz content directory" in w for w in warnings) and len(warnings) == 1
    # one loader per figure since plan item 8.1 (dbb_import.js loadMorph: <morph>-<figure node name>.duf)
    loader = os.path.join(os.path.dirname(rec["manifest"]), "loaders", em["name"] + "-Genesis9.duf")
    checks[f"{tag}_loader_in_package"] = os.path.isfile(loader)


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        result = json.load(f)
    with open(os.path.join(run, "measured.json"), encoding="ascii") as f:
        measured = json.load(f)
    checks, info = {}, {}
    checks["daz_steps"] = result["ok"]
    if result["errors"]:
        info["errors"] = result["errors"]
    # at rest every bone's transform is the identity, except the eyes (Genesis 9 turns them 3 degrees by ERC)
    rest = measured["rest"] or {}
    dev = sorted(((max(abs(w - (1.0 if i == j else 0.0)) for i, row in enumerate(b["W"]) for j, w in enumerate(row)), n)
                  for n, b in rest.items()), reverse=True)
    info["rest_largest_deviations"] = dev[:3]
    checks["rest_is_identity"] = bool(dev) and all(d < 1e-5 for d, n in dev if n not in ("l_eye", "r_eye"))
    info["source_morphs"] = result["info"].get("sourceMorphs")
    for rec, meas in zip(result["packages"], measured["packages"]):
        with open(os.path.join(os.path.dirname(os.path.dirname(rec["manifest"])), "expected.json"), encoding="ascii") as f:
            expected = json.load(f)
        check_package(rec, meas, expected, checks, info)
    checks["packages"] = len(result["packages"]) == 2 == len(measured["packages"])

    refused = result["info"].get("refusedMorphs") or {}
    info["refused_morphs"] = refused
    w = refused.get("warnings", [])
    checks["refuses_wrong_vertex_count"] = any(x.startswith("DBB_BadCount: made for 25183 vertices") for x in w)
    checks["refuses_missing_figure"] = any("DBB_NoFigure: no figure in the scene matches" in x for x in w)
    checks["refused_nothing_loaded"] = (refused.get("ok") is False and refused.get("loaded") == 0
                                        and refused.get("onFigure") == 0 and refused.get("loaders") is False)
    checks["wrong_direction_refused"] = "not for Daz" in str(result["info"].get("wrongDirection"))

    work = os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "work")))
    dirs = result["info"].get("contentDirs", [])
    checks["work_not_a_content_dir"] = bool(dirs) and not any(
        os.path.normcase(os.path.abspath(d)).startswith(work) for d in dirs)
    written = [os.path.join(lib, f) for lib in LIBRARIES for f in OUR_FOLDERS if os.path.exists(os.path.join(lib, f))]
    checks["libraries_untouched"] = not written
    if written:
        info["written_into_libraries"] = written
    print(json.dumps({"checks": checks, "info": info}, indent=1))
    failed = [k for k, v in checks.items() if not v]
    print("FAILED: " + ", ".join(failed) if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
