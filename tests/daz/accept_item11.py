# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9 and a 90 s Iray render).

usage: python -I tests/daz/accept_item11.py

Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll in
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins): it refuses to run against another copy. Item 11 changes only the
server, so the installed 0.2.0 plugin is what it checks. The run goes through tools/daz_run.ps1 (instance McItem11,
removed afterwards) with tests/daz/item4a_scene.dsa and tests/daz/check_item11.py. Content is read from the user's
content library, never written there; the render goes into the run folder. Afterwards, with Daz closed: the scene
script cleared the scene, the real profile and DazScriptServer's settings and token file are unchanged, and the
instance folder and key are gone. Writes work/daz-runs/item11-<time>.json; exit 0 = everything passed, 3 = a Daz is
open.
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
CHECK = os.path.join(ROOT, "tests", "daz", "check_item11.py")


def main(argv):
    if argv:
        print(__doc__)
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: python -I tools/build_daz_plugin.py")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    with tempfile.TemporaryDirectory(prefix="dbmcp-item11-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": 900}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", "Item11", "-Job", job,
               "-TimeoutSec", "300", "-Then", CHECK, "-ThenTimeoutSec", "900"]
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    record = {"started": started, "plugin_sha256": digest(BUILT), "driver_exit": r.returncode,
              "seconds": round(time.monotonic() - t, 1), "checks": []}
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
        check("check_item11.py ran", False, summary.get("thenExit"))
    try:
        result = json.load(open(os.path.join(run, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        result = None
    check("the scene script served the check, stopped when told and cleared the scene (result.json)",
          result and result["ok"] and result.get("needs_save_after_clear") is False
          and result.get("nodes_after_clear") == 0, result)
    profile = summary.get("realProfile", {})
    check("real profile and DazScriptServer settings and token unchanged",
          profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
    check("instance folder and key removed", summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
          {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})
    record["closed"] = summary.get("closed")
    record["new_items"] = summary.get("newItems")
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item11-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print("item 11 acceptance, Daz side:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
