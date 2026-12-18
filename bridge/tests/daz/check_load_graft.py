# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 8.1 acceptance: compare a tests/daz/load_graft.dsa run with the expected.json files that
tests/blender/export_graft_to_daz.py wrote (one per Blender version).

Usage: python -I tests/daz/check_load_graft.py <run folder>
Checks, per package (one per geograft and Blender version):
  - the morph is on the target and on the graft, labelled with the shape key's name, at the shape key's value;
  - Daz's welded mesh (the target's vertices, then the graft's unpaired ones: format/SPEC.md "Geografts") moves as
    Blender's did, within 0.001 cm; as a negative control, leaving out either side's movement is further off than
    that;
  - both morphs back at 0 give the shape from before loading.
And once: no content directory of Daz is under work/. Exit code 0 = all passed.
"""

import json
import os
import sys

TOL_CM = 1e-3


def welded_movement(meas, exp, host=True, graft=True):
    """{welded vertex: [dx, dy, dz]} from Daz's movements of the target and the graft."""
    out = {}
    if host:
        for i, *d in meas.get("host", []):
            out[i] = d
    if graft:
        n = exp["host_vertices"]
        where = {v: n + k for k, v in enumerate(exp["graft_unpaired"])}
        for i, *d in meas.get("graft", []):
            if i in where:
                out[where[i]] = d
    return out


def worst(a, b):
    return max((max(abs(x - y) for x, y in zip(a.get(i, (0, 0, 0)), b.get(i, (0, 0, 0)))) for i in set(a) | set(b)),
               default=0.0)


def main():
    run = os.path.abspath(sys.argv[1])
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        result = json.load(f)
    with open(os.path.join(run, "measured.json"), encoding="ascii") as f:
        measured = json.load(f)
    checks, info = {"daz_script_ok": result["ok"]}, {"errors": result["errors"]}
    cache = {}
    for rec, meas in zip(result["packages"], measured["packages"]):
        if rec["expected"] not in cache:
            with open(rec["expected"], encoding="ascii") as f:
                cache[rec["expected"]] = json.load(f)
        exp = next(p for p in cache[rec["expected"]]["packages"] if p["graft"] == rec["graft"])
        tag = f"{cache[rec['expected']]['tag']}_{rec['graft']}"
        checks[f"{tag}_found"] = rec.get("found") == [True, True]
        if not checks[f"{tag}_found"]:
            continue
        checks[f"{tag}_slider"] = rec["labels"] == [exp["key"], exp["key"]] and \
            all(abs(v - exp["value"]) < 1e-6 for v in rec["values"])
        want = {int(i): d for i, d in exp["deltas"].items()}
        got = welded_movement(meas, exp)
        err = worst(got, want)
        info[f"{tag}_welded_error_cm"] = err
        info[f"{tag}_moved"] = [len(got), len(want)]
        checks[f"{tag}_welded"] = err <= TOL_CM
        # negative controls: each side's movement matters
        no_host, no_graft = worst(welded_movement(meas, exp, host=False), want), \
            worst(welded_movement(meas, exp, graft=False), want)
        info[f"{tag}_without_side_cm"] = {"target": no_host, "graft": no_graft}
        checks[f"{tag}_negative_controls"] = no_host > TOL_CM and no_graft > TOL_CM
        checks[f"{tag}_back_to_start"] = rec["backToStart"] == [0, 0]
        info[f"{tag}_follow"] = {"graftFollow": rec.get("graftFollow"),
                                 "graftWhenTargetAtZero": rec.get("graftWhenTargetAtZero"),
                                 "valuesAfter": rec.get("valuesAfter")}
    work = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work")
    dirs = result["info"].get("contentDirs", [])
    checks["no_content_dir_under_work"] = not any(
        os.path.normcase(os.path.abspath(d)).startswith(os.path.normcase(work)) for d in dirs)
    checks["packages_checked"] = len(result["packages"]) >= 4
    ok = all(checks.values())
    with open(os.path.join(run, "check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "checks": checks, "info": info}, f, indent=1)
    print(json.dumps({"ok": ok, "failed": [k for k, v in checks.items() if not v], "info": info}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
