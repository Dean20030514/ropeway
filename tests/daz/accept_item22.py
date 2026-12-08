# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 22 acceptance, Daz side, in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9).

usage: python -I tests/daz/accept_item22.py [--repo-scripts]

Needs the plan items 21-22 build of the plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll in
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins; its presence lists find_properties and set_surface): it refuses to
run against another copy, and installing needs the user's approval and UAC. The run goes through tools/daz_run.ps1
(instance McItem22, removed afterwards) with Daz's prompts on, so a dialog set_surface would bring up (a missing map
file) is met for real, and with tests/daz/item22_scene.dsa and tests/daz/check_item22.py: find_properties, the
addresses it gives in set_properties and set_keyframes, and set_surface, on Genesis 9 with the G9 Base Shirt, against
what Daz Studio reads itself. Content is read from the user's content library, never written there; the map image is
written into the run folder. Afterwards, with Daz closed: the scene script served the check and cleared the scene,
the real Daz profile and DazScriptServer's settings and token file are unchanged or put back, the instance folder and
key are gone, this run's Daz Studio is closed, and nothing in a content directory Daz mapped (and the two default
libraries) was created or changed since the run began (a root folder's own modification time is a note: Daz Studio
touches it at start, accept_item19.py). Daz Studios other sessions start or stop meanwhile are notes, not failures.
Daz's own welcome (sign-in) wizard is left unanswered: the driver then kills this instance after 90 s.
--repo-scripts runs the repository's tool script (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final
acceptance). Writes work/daz-runs/item22-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed
here).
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
from accept_item19 import LIBRARIES, changed_since, daz_pids  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "daz", "item22_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item22.py")
THEN_SECONDS = 1200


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
    since = time.time() - 2
    record = {"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest(BUILT), "checks": [],
              "notes": [], "dazes_before": sorted(daz_pids())}

    def check(name, ok, detail: object = ""):
        record["checks"].append({"check": name, "ok": bool(ok), "detail": detail})

    def note(text):
        record["notes"].append(text)

    with tempfile.TemporaryDirectory(prefix="dbmcp-item22-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": THEN_SECONDS + 300}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", "Item22", "-Job", job,
               "-TimeoutSec", "300", "-Then", CHECK, "-ThenTimeoutSec", str(THEN_SECONDS), "-Prompts"]
        cmd += ["-RepoScripts"] if repo_scripts else []
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    record["driver_exit"], record["seconds"] = r.returncode, round(time.monotonic() - t, 1)
    found = re.search(r"^run folder: (.+)$", r.stdout, re.M)
    if r.returncode == 3 or not found:
        print(r.stdout[-3000:] + r.stderr[-1000:])
        return 3 if r.returncode == 3 else 1
    run = found.group(1).strip()
    record["run"] = run

    summary = json.load(open(os.path.join(run, "summary.json"), encoding="utf-8-sig"))
    record["summary"] = summary
    inner = {}
    try:
        inner = json.load(open(os.path.join(run, "check.json"), encoding="utf-8"))
        record["checks"] += inner["checks"]
        record["notes"] += inner.get("notes", [])
        record["record"] = inner["record"]
    except (OSError, ValueError):
        check("check_item22.py ran", False, summary.get("thenExit"))
    try:
        result = json.load(open(os.path.join(run, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        result = None
    record["scene_result"] = result
    check("the scene script served the check and stopped when told (result.json)", result and result["ok"], result)
    # Closing may still be killed: with prompts on, a new instance shows Daz Studio's welcome (sign-in) wizard once
    # the startup script ends, and nothing here answers it (accept_item4a.py). What the tools left must not be what
    # keeps Daz open: the cleared scene has nothing to save.
    record["closed"] = summary.get("closed")
    check("nothing left to save when Daz closes (the scene script cleared the scene)",
          result and result.get("needs_save_after_clear") is False and result.get("nodes_after_clear") == 0,
          {"scene": result, "closed": summary.get("closed")})
    profile = summary.get("realProfile", {})
    check("real Daz profile and DazScriptServer settings and token unchanged or put back",
          profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
    check("instance folder and key removed", summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
          {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})
    record["new_items"] = summary.get("newItems")
    if summary.get("newItems"):
        note(f"Daz profile folders or keys that appeared meanwhile, not this run's (other sessions; left alone): "
             f"{summary.get('newItems')}")

    dirs = list(dict.fromkeys((inner.get("record") or {}).get("content_dirs", []) + LIBRARIES))
    t = time.monotonic()
    written, unreadable, looked = changed_since(dirs, since)
    record["content_check"] = {"folders": dirs, "entries": looked, "seconds": round(time.monotonic() - t, 1),
                               "unreadable": unreadable[:20], "written": written[:50]}
    # Daz Studio touches the root of each content directory when it starts (measured 2026-12-08, accept_item19.py):
    # a root's own time is a note; anything created or changed below a root fails the check
    roots = {os.path.normcase(os.path.abspath(d)) for d in dirs}
    touched = [p for p in written if os.path.normcase(os.path.abspath(p)) in roots]
    below = [p for p in written if os.path.normcase(os.path.abspath(p)) not in roots]
    if touched:
        note(f"content directory roots whose own modification time changed (Daz Studio does this at start; nothing "
             f"below them was created or changed unless the check above says so): {touched}")
    check("nothing in the content directories Daz Studio mapped (and the default libraries) was created or changed "
          "since the run began", (inner.get("record") or {}).get("content_dirs") and not below,
          {"written": below[:20], "total": len(below), "roots_touched": touched, "folders": dirs, "entries": looked})
    others = sorted(daz_pids() - {summary.get("dazPid")})
    record["dazes_after"] = others
    if others != record["dazes_before"]:
        note(f"Daz Studios this run did not start, before and after the run (other sessions; never touched): "
             f"{record['dazes_before']} then {others}")
    check("this run's Daz Studio is closed", summary.get("dazPid") and summary.get("dazPid") not in daz_pids(),
          {"pid": summary.get("dazPid"), "closed": summary.get("closed")})

    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    for n in record["notes"]:
        print("note " + n, flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item22-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1, default=str)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("run folder:", run)
    print("record:", path)
    print("item 22 acceptance, Daz side:", "PASS" if ok else "FAIL",
          f"({len(record['notes'])} note(s))" if record["notes"] else "")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
