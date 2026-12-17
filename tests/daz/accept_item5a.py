# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What tests/daz/accept_item12.py and accept_item24.py still use of plan item 5a's Python driver: drive(), one
isolated Daz run of tests/daz/item5a_scene.dsa with a check script. Plan item 37 ports those items next and
removes this file; the item 5a acceptance itself is `cargo xtask accept daz 5a` (xtask/src/accept/daz5a.rs).
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import DRIVER, ROOT  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "daz", "item5a_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item5a.py")
RUNS = {"main": "Item5a", "missing": "Item5aNone", "cameras": "Item5aCams"}
WITH_BRIDGE = ("main", "cameras")  # the runs that give Daz DazBlenderBridge's scripts


def drive(mode, bridge, repo_scripts, record, check_script=CHECK, instance=None, job_extra=None, tool_scripts=None):
    """One Daz run; its checks go into record["checks"]. Returns the driver's exit code. check_script and instance:
    another item's check (tests/daz/accept_item12.py); job_extra: more for that check's job.json (the check runs
    outside the MSIX package and does not see this process's environment); tool_scripts: a folder for DBMCP_SCRIPTS
    (daz-run --scripts-folder: tests/daz/accept_item24.py)."""
    scripts = os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge")
    with tempfile.TemporaryDirectory(prefix="dbmcp-item5a-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": 1200, "mode": mode, "bridgeRepo": bridge.replace("\\", "/"),
                       "bridgeScripts": scripts.replace("\\", "/"), **(job_extra or {})}, f)
        cmd = [*DRIVER, "--script", SCENE, "--instance", instance or RUNS[mode], "--job",
               job, "--timeout", "300", "--then", check_script, "--then-timeout", "1200"]
        cmd += ["--bridge-scripts", scripts] if mode in WITH_BRIDGE else []
        cmd += ["--repo-scripts"] if repo_scripts else []
        cmd += ["--scripts-folder", tool_scripts] if tool_scripts else []
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    run_record = {"driver_exit": r.returncode, "seconds": round(time.monotonic() - t, 1)}
    record[mode] = run_record
    found = re.search(r"^run folder: (.+)$", r.stdout, re.M)
    if r.returncode == 3 or not found:
        print(r.stdout[-3000:] + r.stderr[-1000:])
        return 3 if r.returncode == 3 else 1
    run = found.group(1).strip()
    run_record["run"] = run

    def check(name, ok, detail: object = ""):
        record["checks"].append({"check": f"{mode}: {name}", "ok": bool(ok), "detail": detail})

    summary = json.load(open(os.path.join(run, "summary.json"), encoding="utf-8-sig"))
    run_record["summary"] = summary
    try:
        inner = json.load(open(os.path.join(run, "check.json"), encoding="utf-8"))
        record["checks"] += [dict(c, check=f"{mode}: {c['check']}") for c in inner["checks"]]
        run_record["record"] = inner["record"]
    except OSError:
        check(os.path.basename(check_script) + " ran", False, summary.get("thenExit"))
    check("DBB_SCRIPTS was what this run is about", summary.get("dbbScripts", "").endswith(
        "DazBlenderBridge" if mode in WITH_BRIDGE else "no-dbb-scripts"), summary.get("dbbScripts"))
    try:
        result = json.load(open(os.path.join(run, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        result = None
    run_record["scene_result"] = result
    check("the scene script served the check and stopped when told (result.json)", result and result["ok"], result)
    check("nothing left to save when Daz closes (the scene script cleared the scene)",
          result and result.get("needs_save_after_clear") is False and result.get("nodes_after_clear") == 0,
          {"scene": result, "closed": summary.get("closed")})
    profile = summary.get("realProfile", {})
    check("real profile and DazScriptServer settings and token unchanged",
          profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
    check("instance folder and key removed", summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
          {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})
    run_record["new_items"] = summary.get("newItems")
    return r.returncode
