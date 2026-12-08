# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19 acceptance: DazBlenderBridge 0.2.0 through the tools: clothing sent without its figure attaches in
Blender, dForce results go out as vertex caches (heavy: one Daz run with Genesis 9 and a dForce simulation, and
Blender 5.2 and 5.3 started from its check, both open at once).

usage: python -I tests/daz/accept_item19.py [--bridge <repo>] [--versions 5.2,5.3]

Item 19 changed only the Daz tool script, not the plugin, so the run uses the repository's daz/plugin/scripts
(tools/daz_run.ps1 -RepoScripts, DBMCP_SCRIPTS); the installed dsp_DazBlenderMCP.dll must be there (plan item 13's
build or later: its presence must list the catalog's tools, which the check asserts). DazBlenderBridge's Daz scripts
and Blender extension come from its repository (--bridge, default ..\\DazBlenderBridge; -BridgeScripts, and the
check's Blenders assemble its extension into their throwaway profiles), never from the Ferry installed in the user's
real setup. The run goes through tools/daz_run.ps1 (instance McItem19, removed afterwards; run folder
work/daz-runs/<time>-Item19) with tests/daz/item19_scene.dsa and tests/daz/check_item19.py, which starts the Blenders
(each with a throwaway profile folder created before start, --factory-startup, its own TEMP/TMP; never the user's
profile). Content is read from the user's content library, never written there; every package is in the run folder.
Afterwards, with Daz closed: the scene script cleared the scene, the real Daz profile and DazScriptServer's settings
and token file are unchanged, the instance folder and key are gone, and no file or folder in a content directory Daz
mapped (and the two default libraries) was created or changed since the run began. Processes other sessions start or
stop meanwhile are listed as notes, not failures. Writes work/daz-runs/item19-<time>.json; exit 0 = every check
passed, 3 = a Daz is open (never closed here).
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

SCENE = os.path.join(ROOT, "tests", "daz", "item19_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item19.py")
TOOL_SCRIPTS = os.path.join(ROOT, "daz", "plugin", "scripts")  # what daz_run.ps1 -RepoScripts gives DBMCP_SCRIPTS
BLENDER_ROOT = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")  # accept_item3.py's
LIBRARIES = [r"C:\Users\Public\Documents\My DAZ 3D Library",  # AGENTS.md: the user's content libraries
             os.path.join(os.environ.get("USERPROFILE", ""), "Documents", "DAZ 3D", "Studio", "My Library")]
THEN_SECONDS = 3600  # the check: two Blenders, six sends, a dForce simulation of up to SIMULATE_SECONDS
SIMULATE_SECONDS = 900


def same(a, b):
    return os.path.normcase(os.path.abspath(a or "")) == os.path.normcase(os.path.abspath(b or ""))


def daz_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DAZStudio.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.lower().startswith('"dazstudio.exe"')}


def changed_since(folders, since):
    """(paths created or modified at or after `since` (epoch seconds) under `folders`, the folders themselves
    included; folders that could not be read; entries looked at). Read only; links and junctions are not followed."""
    found, unreadable, seen, stack, count = [], [], set(), [], 0

    def newer(st):
        return max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime)) >= since

    for top in folders:
        key = os.path.normcase(os.path.abspath(top))
        if key in seen or not os.path.isdir(top):
            continue
        seen.add(key)
        stack.append(top)
        try:
            if newer(os.stat(top)):
                found.append(top)
        except OSError:
            unreadable.append(top)
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    count += 1
                    junction = getattr(entry, "is_junction", lambda: False)()
                    folder_entry = entry.is_dir(follow_symlinks=False) and not entry.is_symlink() and not junction
                    try:
                        # a folder's own stat: the time its parent's listing caches lags behind (NTFS), and a file
                        # added to or deleted from it shows only there
                        st = os.stat(entry.path, follow_symlinks=False) if folder_entry \
                            else entry.stat(follow_symlinks=False)
                    except OSError:
                        unreadable.append(entry.path)
                        continue
                    if newer(st):
                        found.append(entry.path)
                    if folder_entry:
                        key = os.path.normcase(entry.path)
                        if key not in seen:
                            seen.add(key)
                            stack.append(entry.path)
        except OSError:
            unreadable.append(folder)
    return found, unreadable, count


def main(argv):
    bridge = os.path.join(os.path.dirname(ROOT), "DazBlenderBridge")
    versions = ["5.2", "5.3"]
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--bridge" and args:
            bridge = os.path.abspath(args.pop(0))
        elif a == "--versions" and args:
            versions = [v for v in args.pop(0).split(",") if v]
        else:
            print(__doc__)
            return 2
    scripts = os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge")
    if not os.path.isfile(os.path.join(scripts, "dbb_export.js")) \
            or not os.path.isfile(os.path.join(bridge, "tools", "build_blender_ext.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    missing = [v for v in versions if not os.path.isfile(os.path.join(BLENDER_ROOT, f"Blender {v}", "blender.exe"))]
    if not versions or missing:
        print(f"Blender {', '.join(missing) or '(none given)'} not found under {BLENDER_ROOT}")
        return 2
    if not os.path.isfile(os.path.join(TOOL_SCRIPTS, "dbmcp_tools.dsa")):
        print(f"no dbmcp_tools.dsa in {TOOL_SCRIPTS}")
        return 2
    if not os.path.isfile(INSTALLED):
        print(f"{INSTALLED} is missing: install the plugin first (needs the user's approval and UAC)")
        return 2
    # -RepoScripts: the tool script is the repository's, whatever DLL is installed; the DLL only has to list the
    # catalog's tools (checked in the run). Recorded, not refused, when it differs from build/.
    installed = digest(INSTALLED)
    built = digest(BUILT) if os.path.isfile(BUILT) else None
    if installed != built:
        print(f"note: the installed plugin is not build/daz-plugin's ({installed[:12]} vs {(built or 'none')[:12]}); "
              "the run uses the repository's tool script (-RepoScripts)", flush=True)
    started = time.strftime("%Y%m%d-%H%M%S")
    since = time.time() - 2
    record = {"started": started, "plugin_installed_sha256": installed, "plugin_built_sha256": built,
              "repo_scripts": TOOL_SCRIPTS, "bridge": bridge, "versions": versions, "checks": [], "notes": []}

    def check(name, ok, detail: object = ""):
        record["checks"].append({"check": name, "ok": bool(ok), "detail": detail})

    def note(text):
        record["notes"].append(text)

    with tempfile.TemporaryDirectory(prefix="dbmcp-item19-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            # checkSeconds: the check's watchdog stops its Blenders before daz_run.ps1 would kill the check itself
            json.dump({"serveSeconds": THEN_SECONDS + 300, "bridgeRepo": bridge.replace("\\", "/"),
                       "bridgeScripts": scripts.replace("\\", "/"), "versions": versions,
                       "simulateSeconds": SIMULATE_SECONDS, "checkSeconds": THEN_SECONDS - 300}, f)
        cmd = ["pwsh", "-NoProfile", "-File", DRIVER, "-Script", SCENE, "-Instance", "Item19", "-Job", job,
               "-TimeoutSec", "300", "-Then", CHECK, "-ThenTimeoutSec", str(THEN_SECONDS), "-BridgeScripts", scripts,
               "-RepoScripts"]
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
        check("check_item19.py ran", False, summary.get("thenExit"))
    check("the repository's tool script ran (daz_run.ps1 -RepoScripts: DBMCP_SCRIPTS = daz/plugin/scripts)",
          same(summary.get("dbmcpScripts"), TOOL_SCRIPTS), summary.get("dbmcpScripts"))
    check("DBB_SCRIPTS was DazBlenderBridge's repository scripts", same(summary.get("dbbScripts"), scripts),
          summary.get("dbbScripts"))
    try:
        result = json.load(open(os.path.join(run, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        result = None
    record["scene_result"] = result
    check("the scene script served the check, stopped when told and cleared the scene (result.json)",
          result and result["ok"] and result.get("needs_save_after_clear") is False
          and result.get("nodes_after_clear") == 0, result)
    profile = summary.get("realProfile", {})
    check("real Daz profile and DazScriptServer settings and token unchanged",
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
    # Daz Studio itself touches the root of each content directory when it starts: a bare isolated start (this
    # repository's plugin not listening, no DazBlenderBridge scripts, a script that only reports it is up) changed
    # both libraries' own modification time 2 s after start and left no entry in them (measured 2026-12-08). A root's
    # own time is therefore a note; anything created or changed below a root still fails the check.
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
    if others:
        note(f"Daz Studios running now that this run did not start (other sessions; never touched): {others}")
    if summary.get("dazPid") in daz_pids():
        check("this run's Daz Studio is closed", False, {"pid": summary.get("dazPid"), "closed": summary.get("closed")})
    record["closed"] = summary.get("closed")

    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    for n in record["notes"]:
        print("note " + n, flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item19-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1, default=str)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("run folder:", run)
    print("record:", path)
    print("item 19 acceptance:", "PASS" if ok else "FAIL",
          f"({len(record['notes'])} note(s) about other sessions)" if record["notes"] else "")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
