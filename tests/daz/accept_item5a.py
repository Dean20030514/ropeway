# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5a acceptance, Daz side, in isolated Daz Studio instances (heavy: two Daz runs, one with Genesis 9).

usage: python -I tests/daz/accept_item5a.py [--only main,missing,cameras] [--bridge <repo>] [--repo-scripts]

Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll copied into
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins, with the user's approval each time): it refuses to run against another
copy. Each run goes through tools/daz_run.ps1 with tests/daz/item5a_scene.dsa and tests/daz/check_item5a.py:
  main (instance McItem5a): DBB_SCRIPTS is DazBlenderBridge's Daz scripts (--bridge, default ..\\DazBlenderBridge,
      daz/Scripts/DazBlenderBridge); export_to_blender writes <run>/pkg-mcp, which tests/blender/accept_item5a.py
      imports next. Content is read from the user's content library, never written there.
  missing (instance McItem5aNone): DBB_SCRIPTS is a folder without them; export_to_blender says so. Then the same
      scene goes through DazBlenderBridge's exportPackage directly: what that adds to the scene is what the main run's
      export may add.
  cameras (instance McItem5aCams): DBB_SCRIPTS as in main; two cameras, no content: all_cameras and cameras given as
      nodes (DazBlenderBridge 0.4.0, its plan item 19.1). Skipped, saying so, when --bridge's dbb_export.js has no
      sceneCameras (it came with allCameras). With sceneLights (its plan item 19.2) a point light and all_lights too.
Afterwards, with Daz closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and
token file are unchanged, and the instance folder and key are gone. --repo-scripts runs the repository's tool script
(DBMCP_SCRIPTS) instead of the DLL's built-in copy (not for the final acceptance). Writes
work/daz-runs/item5a-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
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

SCENE = os.path.join(ROOT, "tests", "daz", "item5a_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item5a.py")
RUNS = {"main": "Item5a", "missing": "Item5aNone", "cameras": "Item5aCams"}
WITH_BRIDGE = ("main", "cameras")  # the runs that give Daz DazBlenderBridge's scripts


def drive(mode, bridge, repo_scripts, record, check_script=CHECK, instance=None, job_extra=None, tool_scripts=None):
    """One Daz run; its checks go into record["checks"]. Returns the driver's exit code. check_script and instance:
    another item's check (tests/daz/accept_item5c.py); job_extra: more for that check's job.json (the check runs
    outside the MSIX package and does not see this process's environment); tool_scripts: a folder for DBMCP_SCRIPTS
    (daz_run.ps1 -ScriptsFolder: tests/daz/accept_item24.py)."""
    scripts = os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge")
    with tempfile.TemporaryDirectory(prefix="dbmcp-item5a-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"serveSeconds": 1200, "mode": mode, "bridgeRepo": bridge.replace("\\", "/"),
                       "bridgeScripts": scripts.replace("\\", "/"), **(job_extra or {})}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", instance or RUNS[mode], "-Job",
               job, "-TimeoutSec", "300", "-Then", check_script, "-ThenTimeoutSec", "1200"]
        cmd += ["-BridgeScripts", scripts] if mode in WITH_BRIDGE else []
        cmd += ["-RepoScripts"] if repo_scripts else []
        cmd += ["-ScriptsFolder", tool_scripts] if tool_scripts else []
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


def main(argv):
    only, bridge, repo_scripts = list(RUNS), os.path.join(os.path.dirname(ROOT), "DazBlenderBridge"), False
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--only" and args:
            only = args.pop(0).split(",")
        elif a == "--bridge" and args:
            bridge = os.path.abspath(args.pop(0))
        elif a == "--repo-scripts":
            repo_scripts = True
        else:
            print(__doc__)
            return 2
    if not set(only) <= set(RUNS):
        print(__doc__)
        return 2
    if not os.path.isfile(os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge", "dbb_export.js")):
        print(f"DazBlenderBridge's Daz scripts not found under {bridge}: give --bridge <repository>")
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: python -I tools/build_daz_plugin.py")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    record = {"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest(BUILT), "bridge": bridge,
              "checks": []}
    with open(os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge", "dbb_export.js"), encoding="utf-8") as f:
        exporter = f.read()
    has_cameras, has_lights = "sceneCameras" in exporter, "sceneLights" in exporter
    if "cameras" in only and has_cameras and not has_lights:
        record["lights_skipped"] = f"{bridge}'s Daz scripts have no sceneLights (before DazBlenderBridge 32484a5)"
        print("lights skipped:", record["lights_skipped"], flush=True)
    if "cameras" in only and not has_cameras:
        only.remove("cameras")
        record["cameras_skipped"] = f"{bridge}'s Daz scripts have no sceneCameras (before DazBlenderBridge 0.4.0)"
        print("cameras run skipped:", record["cameras_skipped"], flush=True)
    for mode in only:
        extra = {"lights": has_lights} if mode == "cameras" else None
        if drive(mode, bridge, repo_scripts, record, job_extra=extra) == 3:
            return 3
    ours = record.get("main", {}).get("record", {}).get("export", {}).get("scene_added_keys")
    theirs = record.get("missing", {}).get("record", {}).get("direct", {}).get("scene_added_keys")
    if ours is not None and theirs is not None:
        record["checks"].append({
            "check": "export_to_blender adds to the scene only what DazBlenderBridge's own exportPackage adds to the "
                     "same scene (rule D11; the missing run's control)",
            "ok": ours == theirs, "detail": {"ours": len(ours), "bridge": len(theirs),
                                             "only_ours": sorted(set(ours) - set(theirs))[:10],
                                             "only_bridge": sorted(set(theirs) - set(ours))[:10]}})
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item5a-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    if "main" in record and "run" in record["main"]:
        print("package for tests/blender/accept_item5a.py:", os.path.join(record["main"]["run"], "pkg-mcp"))
    print("item 5a acceptance (Daz side):", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
