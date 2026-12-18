# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.2 acceptance 2: shapes applied in Blender and sent back to Daz (a shape preset and a pose preset)
against what Blender showed.

Reads a tests/daz/shape_g9.dsa run in mode "back" (job.json lists the files tests/blender/apply_shape_g9.py wrote into
an apply run; ds-<file>/<label>.json hold what Daz showed after Load from Blender's loader, ds-<file>-direct/<label>.json
after double clicks on the two presets). For every combination:
  - every shape slider's own value in Daz within TOL_OWN of Blender's;
  - every vertex within TOL_CM of Blender's, except those Blender's dual-quaternion skinning blends from bones of
    different scales (reported apart, as in 21.1: tests/daz/check_shape_g9.py), and every Daz bone's centre and end
    (from pkg-v<i>, the figure Daz sent at that shape) carried by its posed transform within TOL_CM;
  - the load: ok, one shape preset with every shape slider, one pose, no warning;
  - the double clicks: what the loader gave (DIRECT_CM, own values TOL_OWN), and so within the same of Blender.
Run: python -I tests/daz/check_apply_g9.py work/daz-runs/<back run>   (exit 0 = all pass)
Writes apply-daz-check.json into the run.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from check_shape_g9 import TOL_CM, compare  # noqa: E402
from _support import load_json as load  # noqa: E402  (check_shape_g9 put tests/ on sys.path)
from dbb_format import package  # noqa: E402

TOL_OWN = 1e-6  # plan.md 21.2 acceptance 2 (Daz keeps single precision)
DIRECT_CM = 1e-4


def own_error(entry, daz):
    worst, missing = (0.0, None), []
    for cid, v in entry["sliders"].items():
        dv = daz.get("own", {}).get(cid)
        if dv is None:
            missing.append(cid)
        elif abs(v - dv) > worst[0]:
            worst = (abs(v - dv), [cid, v, dv])
    return worst, missing


def record_error(a, b):
    """Largest difference of two Daz records: vertices (cm), bone transforms and centres, own values."""
    out = {"vertex_cm": 0.0, "bone": 0.0, "own": 0.0, "missing": []}
    for oid, va in a["vertices"].items():
        vb = b["vertices"].get(oid)
        if vb is None or len(vb) != len(va):
            out["missing"].append(oid)
            continue
        out["vertex_cm"] = max(out["vertex_cm"], max(abs(x - y) for x, y in zip(va, vb)))
    for key, ra in a["bones"].items():
        rb = b["bones"].get(key)
        if rb is None:
            out["missing"].append(key)
            continue
        out["bone"] = max(out["bone"], max(abs(x - y) for x, y in zip(ra, rb)))
    for cid, v in a.get("own", {}).items():
        w = b.get("own", {}).get(cid)
        if v is None or w is None:
            out["missing"].append(cid)
            continue
        out["own"] = max(out["own"], abs(v - w))
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = sys.argv[1]
    job = load(os.path.join(run, "job.json"))
    result = load(os.path.join(run, "result.json"))
    report, ok = {}, bool(job.get("combos")) and not result["info"].get("missingSliders")
    for path in job["combos"]:
        base = os.path.basename(path)[:-len(".json")]
        data = load(path)
        export_run = data["run"]
        skeletons = {}
        for name in sorted({e["package"] for e in data["combos"]}):
            pkg = package.read_package(os.path.join(export_run, name))
            skeletons[name] = {f"{o['id']}/{b['name']}": b for o in pkg.object_list() if o["type"] == "figure"
                               for b in o["skeleton"]}
        loads = {x["label"]: x for x in result["info"].get(base, {}).get("loads", [])}
        rows, problems = [], []
        for entry in data["combos"]:
            label = entry["label"]
            x = loads.get(label)
            shapes = (x or {}).get("shapes") or []
            load_ok = bool(x) and x["ok"] and not x["warningCount"] and len(x.get("poses") or []) == 1 and \
                [s.get("sliders") for s in shapes] == [entry["export"]["shape_sliders"]]
            if not load_ok:
                problems.append(f"{label}: load {x and {k: x.get(k) for k in ('ok', 'warnings', 'shapes')}}")
            row = {"label": label, "load_ok": load_ok, "ms": (x or {}).get("ms")}
            records = {}
            for leg, folder in (("loader", "ds-" + base), ("direct", "ds-" + base + "-direct")):
                daz_path = os.path.join(run, folder, label + ".json")
                if not os.path.isfile(daz_path):
                    problems.append(f"{leg} {label}: no Daz record")
                    continue
                daz = records[leg] = load(daz_path)
                c = compare(entry, daz, export_run, data, skeletons[entry["package"]])
                own, own_missing = own_error(entry, daz)
                vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
                passed = not c["missing"] and not own_missing and vert <= TOL_CM and c["bone_cm"] <= TOL_CM and \
                    own[0] <= TOL_OWN
                row[leg] = {"passed": passed, "vertex_cm": c["vertex_cm"], "mixed_cm": c["mixed_cm"],
                            "mixed": c["mixed"], "bone_cm": c["bone_cm"], "bone_where": c["bone_where"],
                            "own": own[0], "own_where": own[1], "missing": (c["missing"] + own_missing)[:10]}
                print(f"{base} {leg:6s} {label:4s} {'ok ' if passed else 'BAD'} vertex={vert:.6f} "
                      f"mixed={c['mixed_cm']:.6f} ({c['mixed']}) bone={c['bone_cm']:.6f} own={own[0]:.2e}"
                      + (f" missing={row[leg]['missing'][:3]}" if row[leg]["missing"] else ""))
            if len(records) == 2:
                d = record_error(records["loader"], records["direct"])
                row["direct_vs_loader"] = d
                row["same"] = not d["missing"] and d["vertex_cm"] <= DIRECT_CM and d["bone"] <= DIRECT_CM and \
                    d["own"] <= TOL_OWN
                print(f"{base} same   {label:4s} {'ok ' if row['same'] else 'BAD'} vertex={d['vertex_cm']:.2e} "
                      f"bone={d['bone']:.2e} own={d['own']:.2e}")
            rows.append(row)
        checks = {
            "loads_ok": bool(rows) and all(r["load_ok"] for r in rows),
            "loader_as_blender": bool(rows) and all(r.get("loader", {}).get("passed") for r in rows),
            "double_click_as_blender": bool(rows) and all(r.get("direct", {}).get("passed") for r in rows),
            "double_click_as_loader": bool(rows) and all(r.get("same") for r in rows),
            "five_shapes": len(rows) == 5,
        }
        report[base] = {"checks": checks, "problems": problems, "rows": rows}
        print(f"{base}: {checks}" + (f" problems={problems}" if problems else ""))
        ok = ok and all(checks.values()) and not problems
    with open(os.path.join(run, "apply-daz-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "files": report}, f, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
