# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5b acceptance, Daz side, in isolated Daz Studio instances (heavy: two Daz runs, one with Genesis 9).

usage: python -I tests/daz/accept_item5b.py [--only main,missing] [--handoff <file>] [--bridge <repo>] [--repo-scripts]

Runs after tests/blender/accept_item5b.py: --handoff is its handoff.json (default: the newest one under
work/blender-runs), naming the three packages Blender sent and their temporary content directory (inside that run's
folder; no Daz maps it). Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll copied into
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins, with the user's approval each time): it refuses to run against another
copy. Each run goes through tools/daz_run.ps1 with tests/daz/item5a_scene.dsa and tests/daz/check_item5b.py:
  main (instance McItem5b): DBB_SCRIPTS is DazBlenderBridge's Daz scripts (--bridge, default ..\\DazBlenderBridge,
      daz/Scripts/DazBlenderBridge); Genesis 9 is read from the user's content library, never written there; the
      clothing is saved into the handoff's content directory (what an earlier Daz run saved there is removed first).
  missing (instance McItem5bNone): DBB_SCRIPTS is a folder without them; load_from_blender says so.
Afterwards, with Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and
token file are unchanged, and the instance folder and key are gone. --repo-scripts runs the repository's tool script
(DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
work/daz-runs/item5b-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
Rule: protocol/SPEC.md D12 (named in tests/daz/check_item5b.py).
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import BUILT, DRIVER, INSTALLED, ROOT, digest  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "daz", "item5a_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item5b.py")
RUNS = {"main": "Item5b", "missing": "Item5bNone"}


def newest_handoff():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "blender-runs", "item5b-*", "handoff.json")))
    return found[-1] if found else None


def fresh_content(handoff):
    """Take out what an earlier Daz run of this handoff saved into its content directory (the clothing's asset and
    data folder), so loading it is not refused as already there. Only inside work/blender-runs. Returns the paths."""
    content = os.path.normpath(handoff["content_dir"])
    runs = os.path.join(ROOT, "work", "blender-runs") + os.sep
    if not os.path.normcase(content).startswith(os.path.normcase(runs)):
        raise SystemExit(f"the handoff's content directory is not under {runs}: {content}")
    with open(handoff["packages"]["clothing"], encoding="utf-8") as f:
        assets = [a for a in json.load(f)["assets"] if a.get("type") == "clothing"]
    removed = []
    for a in assets:
        for path in (os.path.normpath(a["saved_path"]),
                     os.path.join(content, "data", "DazBlenderBridge", "Clothing", a["name"])):
            if not os.path.normcase(path).startswith(os.path.normcase(content + os.sep)):
                continue
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.isfile(path):
                os.remove(path)
            else:
                continue
            removed.append(path)
    return removed


def drive(mode, bridge, handoff, repo_scripts, record, check_script=CHECK, instance=None):
    """One Daz run; its checks go into record["checks"]. Returns the driver's exit code. check_script and instance:
    another item's check (tests/daz/accept_item5d.py)."""
    scripts = os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge")
    with tempfile.TemporaryDirectory(prefix="dbmcp-item5b-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": 1200, "mode": mode, "bridgeRepo": bridge.replace("\\", "/"),
                       "bridgeScripts": scripts.replace("\\", "/"), "handoff": handoff}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", instance or RUNS[mode], "-Job",
               job, "-TimeoutSec", "300", "-Then", check_script, "-ThenTimeoutSec", "1200"]
        cmd += ["-BridgeScripts", scripts] if mode == "main" else []
        cmd += ["-RepoScripts"] if repo_scripts else []
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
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
        "DazBlenderBridge" if mode == "main" else "no-dbb-scripts"), summary.get("dbbScripts"))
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


def main(argv):
    only, bridge, handoff_file, repo_scripts = list(RUNS), os.path.join(os.path.dirname(ROOT), "DazBlenderBridge"), \
        newest_handoff(), False
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--only" and args:
            only = args.pop(0).split(",")
        elif a == "--bridge" and args:
            bridge = os.path.abspath(args.pop(0))
        elif a == "--handoff" and args:
            handoff_file = os.path.abspath(args.pop(0))
        elif a == "--repo-scripts":
            repo_scripts = True
        else:
            print(__doc__)
            return 2
    if not set(only) <= set(RUNS):
        print(__doc__)
        return 2
    if not handoff_file or not os.path.isfile(handoff_file):
        print("no handoff: run tests/blender/accept_item5b.py first, or give --handoff <file>")
        return 2
    if not os.path.isfile(os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge", "dbb_import.js")):
        print(f"DazBlenderBridge's Daz scripts not found under {bridge}: give --bridge <repository>")
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: python -I tools/build_daz_plugin.py")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    with open(handoff_file, encoding="utf-8") as f:
        handoff = json.load(f)
    started = time.strftime("%Y%m%d-%H%M%S")
    record = {"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest(BUILT), "bridge": bridge,
              "handoff": handoff_file, "checks": []}
    if "main" in only:
        record["removed_before"] = fresh_content(handoff)
    for mode in only:
        if drive(mode, bridge, handoff, repo_scripts, record) == 3:
            return 3
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item5b-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print("item 5b acceptance (Daz side):", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
