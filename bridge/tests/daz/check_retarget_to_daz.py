# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 27 acceptance 2: what Daz shows after loading the retargeted motions Blender sent, frame by frame, against
what Blender evaluated (tests/blender/retarget_to_daz.py, tests/daz/anim_to_daz_g9.dsa with job.figure).

Usage: python -I tests/daz/check_retarget_to_daz.py <anim_to_daz_g9.dsa run> [<another such run> ...]
(one run per figure: Genesis 9, Genesis 8 Female). For each combination file of each run (Blender 5.2 and 5.3):
  - Blender's own checks passed (tests/blender/retarget_to_daz.py: names matched, the Genesis 9 round trip, the Rigify
    transfer's FK measure, the timeline, no warning);
  - every scenario (mixamo, own, from-g9, rigify): 12 or more frames, every one within 0.001 cm (vertices, bone
    points), morph and driven values within 0.001 (check_anim_to_daz_g9.passes); the load reports no failure and no
    warning; Daz's timeline and keys as the package's (plan item 10.2's checks);
  - negative control, more than 10 times the tolerance off at every frame: each mixamo frame in Daz against Blender's
    next frame.
Exit code 0 = all passed. Writes retarget-check.json into each run.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_anim_to_daz_g9 import (MIN_FRAMES, keys_ok, loader_timeline_ok, passes, rows_for,  # noqa: E402
                                  skeletons_of, summary, timeline_ok)
from check_sliders_g9 import NEGATIVE  # noqa: E402
from _support import load_json as load  # noqa: E402  (check_sliders_g9 put tests/ on sys.path)


def check_run(run, checks, report):
    job = load(os.path.join(run, "job.json"))
    result = load(os.path.join(run, "result.json"))
    name = os.path.basename(run)
    checks[f"{name}_daz_run_without_errors"] = result["ok"] and not result["errors"]
    report[name] = {"errors": result["errors"], "info": result["info"], "files": {}}
    loads = result["loads"]
    for path in job["combos"]:
        base = os.path.basename(path)[:-len(".json")]
        data = load(path)
        skeletons = skeletons_of(data)
        folder = os.path.join(run, "ds-" + base)
        file_report = {}
        checks[f"{base}_blender_checks"] = bool(data["checks"]) and all(data["checks"].values())
        for sc in data["scenarios"]:
            label = sc["label"]
            rec = loads.get(f"{base}/{label}")
            if rec is None:
                checks[f"{base}_{label}_loaded"] = False
                continue
            pose = rec["poses"][0] if rec["poses"] else None
            entries = [e for e in data["combos"] if e["mode"] == label]
            rows = rows_for(entries, folder, label, data, skeletons)
            tl = sc["timeline"]
            checks[f"{base}_{label}_frames_match"] = len(rows) >= MIN_FRAMES and all(passes(r) for r in rows)
            checks[f"{base}_{label}_load_clean"] = rec["ok"] and not rec["warningCount"] and pose is not None \
                and pose["frames"] == tl["frame_count"] and not pose["blocked"]
            checks[f"{base}_{label}_timeline"] = timeline_ok(rec, tl) and loader_timeline_ok(rec["timeline"], tl)
            checks[f"{base}_{label}_keys"] = keys_ok(rec, pose)
            item = {"summary": summary(rows), "rows": [r for r in rows if not passes(r)][:5],
                    "load": {k: rec.get(k) for k in ("ok", "timeline", "warningCount", "warnings", "ms", "keys")},
                    "pose": pose}
            if label.endswith("-mixamo"):
                off = rows_for(entries, folder, label, data, skeletons, shift=1)
                checks[f"{base}_{label}_negative_one_frame_off"] = len(off) >= MIN_FRAMES - 1 \
                    and all(r["geo"] > NEGATIVE for r in off)
                item["one_frame_off"] = summary(off)
            file_report[label] = item
            print(f"{base} {label:12s} " + json.dumps(item["summary"]))
        report[name]["files"][base] = file_report


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    checks, report = {}, {}
    for run in sys.argv[1:]:
        check_run(run, checks, report)
    failed = [k for k, v in checks.items() if not v]
    ok = not failed
    for run in sys.argv[1:]:
        with open(os.path.join(run, "retarget-check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": checks, "failed": failed, "report": report}, f, indent=1)
    print(json.dumps(checks, indent=1))
    print("all passed" if ok else f"FAILED: {failed}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
