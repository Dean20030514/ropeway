# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 4a acceptance in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9 and Iray renders).

usage: python -I tests/daz/accept_item4a.py [--repo-scripts]

Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll copied into
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins, with the user's approval each time): it refuses to run against another
copy. The run goes through tools/daz_run.ps1 (instance McItem4a, removed afterwards) with Daz's prompts on, so the
"new figure or preset?" question is met for real, and with tests/daz/item4a_scene.dsa and tests/daz/check_item4a.py.
Content is read from the user's content library, never written there; renders go into the run folder. Afterwards,
with Daz closed: the scene script cleared the scene (nothing to save), the real profile and DazScriptServer's settings
and token file are unchanged, and the instance folder and key are gone. Daz's own welcome (sign-in) wizard, shown
when the startup script ends, is left unanswered: the driver then kills this instance after 90 s. --repo-scripts
runs the repository's tool script (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance).
Writes work/daz-runs/item4a-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import BUILT, DRIVER, INSTALLED, ROOT, digest  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "daz", "item4a_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item4a.py")


def main(argv):
    repo_scripts = "--repo-scripts" in argv
    if any(a != "--repo-scripts" for a in argv):
        print(__doc__)
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: python -I tools/build_daz_plugin.py")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    with tempfile.TemporaryDirectory(prefix="dbmcp-item4a-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": 1200}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", "Item4a", "-Job", job,
               "-TimeoutSec", "300", "-Then", CHECK, "-ThenTimeoutSec", "1200", "-Prompts"]
        cmd += ["-RepoScripts"] if repo_scripts else []
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    record = {"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest(BUILT),
              "driver_exit": r.returncode, "seconds": round(time.monotonic() - t, 1), "checks": []}
    found = re.search(r"^run folder: (.+)$", r.stdout, re.M)
    if r.returncode == 3 or not found:
        print(r.stdout[-3000:] + r.stderr[-1000:])
        return 3 if r.returncode == 3 else 1
    run = found.group(1).strip()
    record["run"] = run

    def check(name, ok, detail: object = ""):
        record["checks"].append({"check": name, "ok": bool(ok), "detail": detail})

    summary = json.load(open(os.path.join(run, "summary.json"), encoding="utf-8-sig"))
    record["summary"] = summary
    try:
        inner = json.load(open(os.path.join(run, "check.json"), encoding="utf-8"))
        record["checks"] += inner["checks"]
        record["record"] = inner["record"]
    except OSError:
        check("check_item4a.py ran", False, summary.get("thenExit"))
    try:
        result = json.load(open(os.path.join(run, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        result = None
    record["scene_result"] = result
    check("the scene script served the check and stopped when told (result.json)", result and result["ok"], result)
    # Closing may still be killed: with prompts on, a new instance shows Daz Studio's welcome (sign-in) wizard once
    # the startup script ends, and nothing here answers it (seen 2026-12-06 through UI Automation). What the tools
    # left must not be what keeps Daz open: the cleared scene has nothing to save.
    record["closed"] = summary.get("closed")
    check("nothing left to save when Daz closes (the scene script cleared the scene)",
          result and result.get("needs_save_after_clear") is False and result.get("nodes_after_clear") == 0,
          {"scene": result, "closed": summary.get("closed")})
    profile = summary.get("realProfile", {})
    check("real profile and DazScriptServer settings and token unchanged",
          profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
    check("instance folder and key removed", summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
          {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})
    record["new_items"] = summary.get("newItems")
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item4a-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print("item 4a acceptance:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
