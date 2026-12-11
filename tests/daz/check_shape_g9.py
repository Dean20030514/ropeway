# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.1 acceptance 2: compare what Blender evaluates for shape slider combinations with what Daz shows.

Reads a tests/daz/shape_g9.dsa run in mode "check" (job.json lists the combination files tests/blender/check_shape_g9.py
wrote into an export run; ds-<file>/<label>.json hold Daz's records) and the export run's pkg-shape. For every
combination of every file:
  - every vertex of every object within TOL_CM of Daz's cached base-resolution geometry, except those Blender's
    dual-quaternion skinning blends from bones of different scales (listed by the combination; Daz blends scale
    otherwise, plan item 21.0): their largest difference is reported apart, and at rest (pose p0) they pass as well;
  - every Daz bone's rest centre and end (pkg-shape), carried by its posed transform, within TOL_CM of Daz's (a rest
    point p lands at M (p - o) in Daz: M the bone's world transform, o its current centre);
  - the root's corrective and expression morph controls within TOL_VALUE of Daz's values.
TOL_CM is 0.02 cm, not the 0.001 cm first planned: the float32 error of Blender's local-space helper constraints along
Genesis 9's deep chains (0.0175 cm worst, about the same in every combination; plan.md "已答复" 32).

Run: python -I tests/daz/check_shape_g9.py work/daz-runs/<check run>   (exit 0 = all pass)
Writes shape-daz-check.json into the run.
"""

import array
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from dbb_format import package  # noqa: E402

TOL_CM = 0.02
TOL_VALUE = 1e-3
COMBOS = 25


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def carried(rec, p):
    """Daz: rest point p (cm, figure rest space) under a bone's record [m11..m34, ox, oy, oz]."""
    m, o = rec[:12], rec[12:15]
    d = [p[0] - o[0], p[1] - o[1], p[2] - o[2]]
    return [m[4 * r] * d[0] + m[4 * r + 1] * d[1] + m[4 * r + 2] * d[2] + m[4 * r + 3] for r in range(3)]


def compare(entry, daz, export_run, data, skeleton):
    out = {"vertex_cm": {}, "mixed_cm": 0.0, "mixed": 0, "bone_cm": 0.0, "bone_where": None, "value": 0.0,
           "value_where": None, "missing": []}
    verts = array.array("f")
    with open(os.path.join(export_run, entry["vertex_file"]), "rb") as f:
        verts.frombytes(f.read())
    start = 0
    for oid, count in data["objects"]:
        dv = daz["vertices"].get(oid)
        if dv is None or len(dv) != 3 * count:
            out["missing"].append(f"vertices of {oid}")
            start += 3 * count
            continue
        mixed = set(entry["mixed"].get(oid, ()))
        worst = 0.0
        for i in range(count):
            d = max(abs(verts[start + 3 * i + k] - dv[3 * i + k]) for k in range(3))
            if i in mixed:
                out["mixed_cm"] = max(out["mixed_cm"], d)
            else:
                worst = max(worst, d)
        out["mixed"] += len(mixed)
        out["vertex_cm"][oid] = worst
        start += 3 * count
    for key, points in entry["bones"].items():
        rec, b = daz["bones"].get(key), skeleton.get(key)
        if rec is None or b is None:
            out["missing"].append(f"bone {key}")
            continue
        err = max(abs(a - e) for a, e in zip(points, carried(rec, b["center"]) + carried(rec, b["end"])))
        if err > out["bone_cm"]:
            out["bone_cm"], out["bone_where"] = err, key
    for cid, v in entry["values"].items():
        dv = daz["values"].get(cid)
        if dv is None:
            out["missing"].append(f"value {cid}")
            continue
        if abs(v - dv) > out["value"]:
            out["value"], out["value_where"] = abs(v - dv), [cid, v, dv]
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = sys.argv[1]
    job = load(os.path.join(run, "job.json"))
    result = load(os.path.join(run, "result.json"))
    report, ok = {}, bool(job.get("combos"))
    for path in job["combos"]:
        base = os.path.basename(path)[:-len(".json")]
        data = load(path)
        export_run = data["run"]
        pkg = package.read_package(os.path.join(export_run, data["package"]))
        skeleton = {f"{o['id']}/{b['name']}": b for o in pkg.object_list() if o["type"] == "figure"
                    for b in o["skeleton"]}
        info = result["info"].get(base, {})
        problems = [f"Daz could not find sliders {info['missingSliders'][:5]}"] if info.get("missingSliders") else []
        rows, worst = [], {"vertex_cm": 0.0, "mixed_cm": 0.0, "bone_cm": 0.0, "value": 0.0}
        for entry in data["combos"]:
            daz_path = os.path.join(run, "ds-" + base, entry["label"] + ".json")
            if not os.path.isfile(daz_path):
                problems.append(f"{entry['label']}: no Daz record")
                continue
            c = compare(entry, load(daz_path), export_run, data, skeleton)
            vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
            rest = entry["label"].endswith("-p0")
            passed = not c["missing"] and vert <= TOL_CM and c["bone_cm"] <= TOL_CM and c["value"] <= TOL_VALUE and (
                not rest or c["mixed_cm"] <= TOL_CM)
            for k, v in (("vertex_cm", vert), ("mixed_cm", c["mixed_cm"]), ("bone_cm", c["bone_cm"]),
                         ("value", c["value"])):
                worst[k] = max(worst[k], v)
            rows.append({"label": entry["label"], "passed": passed, "vertex_cm": c["vertex_cm"],
                         "mixed_cm": c["mixed_cm"], "mixed": c["mixed"], "bone_cm": c["bone_cm"],
                         "bone_where": c["bone_where"], "value": c["value"], "value_where": c["value_where"],
                         "missing": c["missing"][:10]})
            print(f"{base} {entry['label']:8s} {'ok ' if passed else 'BAD'} vertex={vert:.6f} "
                  f"mixed={c['mixed_cm']:.6f} ({c['mixed']}) bone={c['bone_cm']:.6f} value={c['value']:.6f}"
                  + (f" missing={c['missing'][:3]}" if c["missing"] else ""))
        failed = [r["label"] for r in rows if not r["passed"]]
        checks = {"all_pass": not failed and not problems, "combinations": len(rows) == COMBOS}
        report[base] = {"checks": checks, "failed": failed, "problems": problems, "worst": worst, "rows": rows}
        print(f"{base}: {checks} worst={worst}" + (f" failed={failed}" if failed else "")
              + (f" problems={problems}" if problems else ""))
        ok = ok and all(checks.values())
    with open(os.path.join(run, "shape-daz-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "files": report}, f, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
