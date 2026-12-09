# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.1 acceptance: compare what Blender evaluates for slider combinations with what Daz shows.

Reads a tests/daz/sliders_g9.dsa run in mode "check" (job.json lists the combination files that
tests/blender/check_sliders_g9.py wrote into an export run; ds-<file>/<label>.json hold Daz's records) and, from the
export run, truth-export.json and the packages. For every combination of every combination file:
  - every vertex of every object within 0.001 cm of Daz's cached base-resolution geometry;
  - every Daz bone's rest centre and end, carried by its posed transform, within 0.001 cm of Daz's (a rest point p
    lands at M (p - o) in Daz: M the bone's world transform, o its current centre);
  - the root's corrective and expression morph values within 0.001, its driven rotation channels within 0.001 of
    max(1, |value|) degrees (as in plan item 6);
  - negative controls (expect "fail") off by more than 10 times the tolerance.
"plain" and "export" (the regression at the export values) are compared with truth-export.json.
Plan item 17.3: "limits-on" (bones past Daz's limits, the limits on in Blender and Daz) and "limits-off" (off in both)
pass; Blender without its limits fails against Daz's "limits-on".

Plan item 9.2: a run in mode "roundtrip" lists the combination files of tests/blender/roundtrip_sliders_g9.py
("kind" "roundtrip"); each combination was loaded in Daz from its own package by Load from Blender's loader. Besides
the comparisons above, every slider's own value in Daz equals Blender's within 1e-6 and every load reports neither a
failure nor a warning.

Plan item 17.2: the same presets loaded as a double click loads them (ds-<file>-direct/), nothing corrected: every
combination passes as above except the negative controls ("expect_direct"), which include a preset of the values
Blender shows (the exporter before plan item 17.2); Load from Blender's loader still corrects that one.

Run: python -I tests/daz/check_sliders_g9.py work/daz-runs/<check or roundtrip run>   (exit 0 = all pass)
Writes sliders-check.json into the run.
"""

import array
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from dbb_format import package  # noqa: E402

TOL = 1e-3
NEGATIVE = 10 * TOL
TOL_OWN = 1e-6  # a slider's own value (Daz keeps single precision)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def carried(rec, p):
    """Daz: rest point p (cm, figure rest space) under a bone's record [m11..m34, ox, oy, oz]."""
    m, o = rec[:12], rec[12:15]
    d = [p[0] - o[0], p[1] - o[1], p[2] - o[2]]
    return [m[4 * r] * d[0] + m[4 * r + 1] * d[1] + m[4 * r + 2] * d[2] + m[4 * r + 3] for r in range(3)]


def compare(entry, daz, export_run, data, skeletons):
    """{vertex_cm: {object: err}, bone_cm, value, value_where, own, own_where, missing}."""
    out = {"vertex_cm": {}, "bone_cm": 0.0, "bone_where": None, "value": 0.0, "value_where": None, "own": 0.0,
           "own_where": None, "missing": []}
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
        out["vertex_cm"][oid] = max(abs(verts[start + i] - dv[i]) for i in range(3 * count))
        start += 3 * count
    skeleton = skeletons[entry["package"]]
    for key, points in entry["bones"].items():
        rec, b = daz["bones"].get(key), skeleton.get(key)
        if rec is None or b is None:
            out["missing"].append(f"bone {key}")
            continue
        expected = carried(rec, b["center"]) + carried(rec, b["end"])
        err = max(abs(a - e) for a, e in zip(points, expected))
        if err > out["bone_cm"]:
            out["bone_cm"], out["bone_where"] = err, key
    if entry["daz"] != "truth":
        driven = set(data["driven_controls"])
        for cid, v in entry["values"].items():
            dv = daz["values"].get(cid)
            if dv is None:
                out["missing"].append(f"value {cid}")
                continue
            scale = max(1.0, abs(dv)) if cid in driven else 1.0
            err = abs(v - dv) / scale
            if err > out["value"]:
                out["value"], out["value_where"] = err, [cid, v, dv]
    if data.get("kind") == "roundtrip":
        for cid, v in entry["sliders"].items():
            dv = daz.get("own", {}).get(cid)
            if dv is None:
                out["missing"].append(f"own value {cid}")
                continue
            if abs(v - dv) > out["own"]:
                out["own"], out["own_where"] = abs(v - dv), [cid, v, dv]
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = sys.argv[1]
    job = load(os.path.join(run, "job.json"))
    result = load(os.path.join(run, "result.json"))
    report, ok = {}, True
    for path in job["combos"]:
        base = os.path.basename(path)[:-len(".json")]
        data = load(path)
        export_run = data["run"]
        roundtrip = data.get("kind") == "roundtrip"
        truth = None if roundtrip else load(os.path.join(export_run, "truth-export.json"))
        skeletons = {}
        for name in sorted({e["package"] for e in data["combos"]}):
            pkg = package.read_package(os.path.join(export_run, name))
            skeletons[name] = {f"{o['id']}/{b['name']}": b for o in pkg.object_list() if o["type"] == "figure"
                               for b in o["skeleton"]}
        info = result["info"].get(base, {})
        problems = [f"Daz could not find {k}: {info[k][:5]}" for k in ("missingSliders", "missingBones") if info.get(k)]
        if roundtrip:  # every load: no failure, no warning, the figure's pose with as many sliders as were exported
            loads = {x["label"]: x for x in info.get("loads", [])}
            for entry in data["combos"]:
                x = loads.get(entry["label"])
                got = [p.get("sliders") for p in (x or {}).get("poses", [])]
                if x is None:
                    problems.append(f"{entry['label']}: not loaded")
                elif not x["ok"] or x["warningCount"] or got != [entry["export"]["sliders"]]:
                    problems.append(f"{entry['label']}: ok={x['ok']} sliders={got} warnings={x['warnings'][:3]}")

        def leg(folder, key, prefix):
            """Rows comparing Daz's records in `folder` with Blender, expectation entry[key]."""
            rows, worst = [], {"native": [0.0, None], "rigify": [0.0, None], "regression": [0.0, None],
                               "limits": [0.0, None]}
            for entry in data["combos"]:
                daz_path = os.path.join(run, folder, entry["daz"] + ".json")
                expect = entry.get(key, entry["expect"])
                if entry["daz"] == "truth":
                    daz = truth
                elif os.path.isfile(daz_path):
                    daz = load(daz_path)
                else:
                    problems.append(f"{prefix}{entry['label']}: no Daz record {entry['daz']}")
                    continue
                c = compare(entry, daz, export_run, data, skeletons)
                vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
                geo = max(vert, c["bone_cm"])
                if expect == "pass":
                    passed = not c["missing"] and geo <= TOL and c["value"] <= TOL and c["own"] <= TOL_OWN
                    if geo > worst[entry["mode"]][0]:
                        worst[entry["mode"]] = [geo, entry["label"]]
                else:
                    passed = not c["missing"] and geo > NEGATIVE
                rows.append({"label": entry["label"], "expect": expect, "passed": passed,
                             "vertex_cm": c["vertex_cm"], "bone_cm": c["bone_cm"], "bone_where": c["bone_where"],
                             "value": c["value"], "value_where": c["value_where"], "own": c["own"],
                             "own_where": c["own_where"], "missing": c["missing"][:10],
                             "posed_bones": len(entry.get("posed") or {}),
                             "sliders_set": sum(1 for v in entry["sliders"].values() if v)})
                print(f"{base} {prefix}{entry['label']:32s} {'ok ' if passed else 'BAD'} expect={expect:4s} "
                      f"vertex={vert:.6f} bone={c['bone_cm']:.6f} value={c['value']:.6f}"
                      + (f" own={c['own']:.2e}" if roundtrip else "")
                      + (f" missing={c['missing'][:3]}" if c["missing"] else ""))
            return rows, worst

        rows, worst = leg("ds-" + base, "expect", "")
        # plan item 17.2: the presets loaded as a double click loads them, nothing corrected
        direct, direct_worst = leg("ds-" + base + "-direct", "expect_direct", "direct:") if roundtrip else ([], {})
        failed = [r["label"] for r in rows if not r["passed"]]
        native = [r for r in rows if r["label"].startswith("native") and r["expect"] == "pass"]
        rigify = [r for r in rows if r["label"].startswith("rigify") and r["expect"] == "pass"]
        checks = {
            "all_pass": not failed and not problems,
            "native_20_half_posed": len(native) >= 20 and sum(1 for r in native if r["posed_bones"]) >= 10,
            "rigify_20_half_posed": len(rigify) >= 20 and sum(1 for r in rigify if r["posed_bones"]) >= 10,
            "negatives_fail": (sum(1 for r in rows if r["expect"] == "fail") == (2 if roundtrip else 4)
                               and all(r["passed"] for r in rows if r["expect"] == "fail")),
        }
        if not roundtrip:
            checks["regression"] = all(r["passed"] for r in rows if r["label"] in ("plain", "export"))
            # plan item 17.3
            checks["limits_on_and_off"] = sorted(r["label"] for r in rows if r["label"].startswith("limits")
                                                 and r["expect"] == "pass" and r["passed"]) == ["limits-off",
                                                                                                "limits-on"]
        direct_failed = [r["label"] for r in direct if not r["passed"]]
        if roundtrip:
            checks["direct_all_pass"] = len(direct) == len(rows) and not direct_failed
            checks["direct_negatives_fail"] = sum(1 for r in direct if r["expect"] == "fail") == 3
            checks["shown_values_corrected_by_loader"] = any(
                r["label"] == "native-shown-values" and r["expect"] == "pass" and r["passed"] for r in rows)
        report[base] = {"checks": checks, "failed": failed, "problems": problems, "worst_cm": worst, "rows": rows}
        if roundtrip:
            report[base].update({"direct_failed": direct_failed, "direct_worst_cm": direct_worst, "direct_rows": direct})
        print(f"{base}: {checks} worst={worst}" + (f" failed={failed}" if failed else "")
              + (f" problems={problems}" if problems else ""))
        ok = ok and all(checks.values())
    with open(os.path.join(run, "sliders-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "files": report}, f, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
