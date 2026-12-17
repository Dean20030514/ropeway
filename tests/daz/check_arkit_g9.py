# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.3a acceptance: compare Blender's ARKit name combinations with what Daz shows.

Reads a tests/daz/sliders_g9.dsa run: mode "check" with the arkit-combos files of tests/blender/check_arkit_g9.py, or
mode "roundtrip" with its arkit-roundtrip files (each combination loaded in Daz from the package "Blender to Daz"
wrote). Every combination is compared as tests/daz/check_sliders_g9.py compares (vertices and bone points within
0.001 cm, morph values and driven rotations; roundtrip: every slider's own value in Daz equals Blender's sum within
1e-6 and every load is clean). Besides:
  - sign: in each sign record Genesis 9's own formulas show the name's direction (hidden left/right jaw and mouth
    morphs, the eye bones' rotations, the hidden lid controls); the same evidence fails on the records of the
    opposite direction and of the other side (negative controls: a table with a sign or a side swapped would put
    the name on those);
  - native and Rigify: at least 20 combinations each, half with sliders set by the user, half with bones posed by
    hand; jawLeft with jawRight (mouthLeft with mouthRight) in one; sums that clamp;
  - zero: every name at 0 matches Daz (regression);
  - negative controls fail: the names left out and the names mirrored (check), the package without the layer
    (roundtrip).

Run: python -I tests/daz/check_arkit_g9.py work/daz-runs/<check or roundtrip run>   (exit 0 = all pass)
Writes arkit-check.json into the run.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_sliders_g9 import NEGATIVE, TOL, TOL_OWN, compare  # noqa: E402  (also puts tests/ and src/ on sys.path)
from _support import load_json as load  # noqa: E402
from dbb_format import package  # noqa: E402

SIGN_MIN = 0.01  # "+" / "-": beyond this (morph and control values, degrees)
ZERO_MAX = 1e-3  # "0": within this; "off": not above this
SIGNED = 13


def evidence_problems(evidence, values, neutral):
    """(wrong, missing) of one record against a sign combination's evidence, each value measured from the neutral
    record (Genesis 9's eye bones rest 3 degrees off about Y): wrong = [[id, change, want]]."""
    wrong, missing = [], []
    for ev in evidence:
        got = [(i, values[i]) for i in ev["ids"] if values.get(i) is not None and neutral.get(i) is not None]
        if not got:
            missing.append(ev["ids"][0])
            continue
        i, value = got[0]
        v, want = value - neutral[i], ev["want"]
        ok = (v > SIGN_MIN if want == "+" else v < -SIGN_MIN if want == "-" else v <= ZERO_MAX if want == "off"
              else abs(v) <= ZERO_MAX)
        if not ok:
            wrong.append([i, v, want])
    return wrong, missing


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
        records, rows, worst = {}, [], {}
        for entry in data["combos"]:
            daz_path = os.path.join(run, "ds-" + base, entry["daz"] + ".json")
            if not os.path.isfile(daz_path):
                problems.append(f"{entry['label']}: no Daz record {entry['daz']}")
                continue
            daz = load(daz_path)
            records[entry["daz"]] = daz["values"]  # for the direction evidence
            c = compare(entry, daz, export_run, data, skeletons)
            vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
            geo = max(vert, c["bone_cm"])
            if entry["expect"] == "pass":
                passed = not c["missing"] and geo <= TOL and c["value"] <= TOL and c["own"] <= TOL_OWN
                if geo > worst.get(entry["mode"], [0.0])[0]:
                    worst[entry["mode"]] = [geo, entry["label"]]
            else:
                passed = not c["missing"] and geo > NEGATIVE
            rows.append({"label": entry["label"], "mode": entry["mode"], "expect": entry["expect"], "passed": passed,
                         "vertex_cm": c["vertex_cm"], "bone_cm": c["bone_cm"], "bone_where": c["bone_where"],
                         "value": c["value"], "value_where": c["value_where"], "own": c["own"],
                         "own_where": c["own_where"], "missing": c["missing"][:10],
                         "posed_bones": len(entry.get("posed") or {}), "user_set": entry.get("user_set", False),
                         "names": len(entry.get("arkit", {})), "clamped": entry.get("clamped", [])})
            print(f"{base} {entry['label']:34s} {'ok ' if passed else 'BAD'} expect={entry['expect']:4s} "
                  f"vertex={vert:.6f} bone={c['bone_cm']:.6f} value={c['value']:.6f}"
                  + (f" own={c['own']:.2e}" if roundtrip else "")
                  + (f" missing={c['missing'][:3]}" if c["missing"] else ""))

        # directions: the evidence holds on its own record and fails on the opposite and mirrored ones
        signs, neutral = [], records.get("sign-neutral", {})
        for entry in data["combos"]:
            if "evidence" not in entry:
                continue
            own = records.get(entry["label"])
            wrong, missing = evidence_problems(entry["evidence"], own, neutral) if own is not None else ([], ["no record"])
            row = {"label": entry["label"], "holds": not wrong and not missing, "wrong": wrong, "missing": missing,
                   "against": {}}
            for other in entry["against"]:
                rec = records.get(other)
                w, m = evidence_problems(entry["evidence"], rec, neutral) if rec is not None else ([], ["no record"])
                row["against"][other] = {"fails": bool(w) and not m, "wrong": w[:3], "missing": m}
            signs.append(row)
            print(f"{base} {entry['label']:34s} sign {'ok ' if row['holds'] else 'BAD'} "
                  f"against={ {k: v['fails'] for k, v in row['against'].items()} }"
                  + (f" wrong={wrong[:3]}" if wrong else "") + (f" missing={missing}" if missing else ""))

        failed = [r["label"] for r in rows if not r["passed"]]
        passing = [r for r in rows if r["expect"] == "pass"]
        negatives = [r for r in rows if r["expect"] == "fail"]
        checks = {"all_pass": not failed and not problems}
        if roundtrip:
            checks["roundtrip_12_half_posed_half_sliders"] = (len(passing) >= 12
                                                              and sum(1 for r in passing if r["posed_bones"]) >= 6
                                                              and sum(1 for r in passing if r["user_set"]) >= 6)
            checks["negatives_fail"] = len(negatives) == 1 and all(r["passed"] for r in negatives)
        else:
            for mode in ("native", "rigify"):
                rs = [r for r in passing if r["mode"] == mode]
                checks[f"{mode}_20_half_posed_half_sliders"] = (len(rs) >= 20
                                                               and sum(1 for r in rs if r["posed_bones"]) >= 10
                                                               and sum(1 for r in rs if r["user_set"]) >= 10)
            both = [e for e in data["combos"] if e["expect"] == "pass"
                    and {"jawLeft", "jawRight", "mouthLeft", "mouthRight"} <= set(e.get("arkit", {}))]
            checks["jaw_and_mouth_both_sides"] = bool(both) and all(r["passed"] for r in rows
                                                                   if r["label"] in {e["label"] for e in both})
            checks["sums_clamp"] = sum(len(r["clamped"]) for r in passing) >= 4
            zero = [r for r in rows if r["mode"] == "zero"]
            checks["zero_regression"] = len(zero) >= 6 and all(r["passed"] for r in zero)
            checks["signs"] = (sum(1 for s in signs if s["label"] != "sign-jawRecess") == SIGNED
                               and all(s["holds"] for s in signs))
            checks["signs_fail_when_swapped"] = all(s["against"] and all(a["fails"] for a in s["against"].values())
                                                    for s in signs)
            checks["negatives_fail"] = len(negatives) == 2 and all(r["passed"] for r in negatives)
        report[base] = {"checks": checks, "failed": failed, "problems": problems, "worst_cm": worst, "rows": rows,
                        "signs": signs}
        print(f"{base}: {checks} worst={worst}" + (f" failed={failed}" if failed else "")
              + (f" problems={problems[:5]}" if problems else ""))
        ok = ok and all(checks.values())
    with open(os.path.join(run, "arkit-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "files": report}, f, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
