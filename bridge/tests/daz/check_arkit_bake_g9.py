# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.3d acceptance: compare the baked ARKit shape keys with what Daz shows.

Reads a tests/daz/sliders_g9.dsa run in mode "check" with the arkit-bake files of tests/blender/check_arkit_bake_g9.py:
each record is Genesis 9 at rest with the sliders' own values the name gives (arkit.own_values), and each entry's
vertices are the bake's copies with that key at 1 (the others 0; "bake-neutral": the Basis). Compared as
tests/daz/check_sliders_g9.py compares (vertices within 0.001 cm; the original figure's bone points and morph values
too). Besides:
  - all 52 names and the Basis are there, in each file;
  - negative controls fail (beyond 0.01 cm): the eyeBlinkLeft key against eyeBlinkRight's record, the Basis against
    jawOpen's;
  - the Blender side's own checks in the file passed.

Run: python -I tests/daz/check_arkit_bake_g9.py work/daz-runs/<check run>   (exit 0 = all pass)
Writes arkit-bake-check.json into the run.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_sliders_g9 import NEGATIVE, TOL, compare  # noqa: E402  (also puts tests/ and src/ on sys.path)
from _support import load_json as load  # noqa: E402
from dbb_format import arkit, package  # noqa: E402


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
        skeletons = {}
        for name in sorted({e["package"] for e in data["combos"]}):
            pkg = package.read_package(os.path.join(export_run, name))
            skeletons[name] = {f"{o['id']}/{b['name']}": b for o in pkg.object_list() if o["type"] == "figure"
                               for b in o["skeleton"]}
        info = result["info"].get(base, {})
        problems = [f"Daz could not find {k}: {info[k][:5]}" for k in ("missingSliders", "missingBones") if info.get(k)]
        rows, worst = [], [0.0, None]
        for entry in data["combos"]:
            daz_path = os.path.join(run, "ds-" + base, entry["daz"] + ".json")
            if not os.path.isfile(daz_path):
                problems.append(f"{entry['label']}: no Daz record {entry['daz']}")
                continue
            c = compare(entry, load(daz_path), export_run, data, skeletons)
            vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
            geo = max(vert, c["bone_cm"])
            if entry["expect"] == "pass":
                passed = not c["missing"] and geo <= TOL and c["value"] <= TOL
                if geo > worst[0]:
                    worst = [geo, entry["label"]]
            else:
                passed = not c["missing"] and vert > NEGATIVE
            rows.append({"label": entry["label"], "daz": entry["daz"], "expect": entry["expect"], "passed": passed,
                         "vertex_cm": c["vertex_cm"], "bone_cm": c["bone_cm"], "bone_where": c["bone_where"],
                         "value": c["value"], "value_where": c["value_where"], "missing": c["missing"][:10]})
            print(f"{base} {entry['label']:30s} {'ok ' if passed else 'BAD'} expect={entry['expect']:4s} "
                  f"vertex={vert:.6f} bone={c['bone_cm']:.6f} value={c['value']:.6f}"
                  + (f" missing={c['missing'][:3]}" if c["missing"] else ""))
        failed = [r["label"] for r in rows if not r["passed"]]
        passing = {r["label"] for r in rows if r["expect"] == "pass"}
        negatives = [r for r in rows if r["expect"] == "fail"]
        checks = {"all_pass": not failed and not problems,
                  "basis_and_52_names": passing == {"bake-neutral"} | {f"bake-{n}" for n in arkit.NAMES},
                  "negatives_fail": len(negatives) == 2 and all(r["passed"] for r in negatives),
                  "blender_checks": bool(data.get("checks")) and all(data["checks"].values())}
        report[base] = {"checks": checks, "failed": failed, "problems": problems, "worst_cm": worst,
                        "sums_max_cm": data["info"].get("sums_max_cm"), "rows": rows}
        print(f"{base}: {checks} worst={worst} sums_max_cm={data['info'].get('sums_max_cm')}"
              + (f" failed={failed}" if failed else "") + (f" problems={problems[:5]}" if problems else ""))
        ok = ok and all(checks.values())
    with open(os.path.join(run, "arkit-bake-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "files": report}, f, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
