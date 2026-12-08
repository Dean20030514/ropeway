# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5d acceptance, Daz side, in an isolated Daz Studio instance (heavy: one Daz run with Genesis 9).

usage: python -I tests/daz/accept_item5d.py [--handoff <file>] [--bridge <repo>] [--repo-scripts]

Runs after tests/blender/accept_item5d.py: --handoff is its handoff.json (default: the newest one under
work/blender-runs/item5d-*), naming the animated packages Blender sent and their temporary content directory (inside
that run's folder; no Daz maps it). Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll
copied into C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins, with the user's approval each time): it refuses to run
against another copy. The run (instance McItem5d) goes through tools/daz_run.ps1 with tests/daz/item5a_scene.dsa and
tests/daz/check_item5d.py; DBB_SCRIPTS is DazBlenderBridge's Daz scripts (--bridge, default ..\\DazBlenderBridge, from
its commit 57d57e2 on: earlier loaders leave the play range cut to the package's frames after undo). Genesis 9 is read from the user's content library, never written there. Afterwards, with Daz
closed: the scene script cleared the scene, the real profile and DazScriptServer's settings and token file are
unchanged, and the instance folder and key are gone. --repo-scripts runs the repository's tool script (DBMCP_SCRIPTS)
instead of the DLL's built-in copy (not for the final acceptance). Writes work/daz-runs/item5d-<time>.json; exit 0 =
everything passed, 3 = a Daz is open (never closed here).
Rule: protocol/SPEC.md D12 (named in tests/daz/check_item5d.py).
"""

import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import BUILT, INSTALLED, ROOT, digest  # noqa: E402
from accept_item5b import drive  # noqa: E402

CHECK = os.path.join(ROOT, "tests", "daz", "check_item5d.py")


def newest_handoff():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "blender-runs", "item5d-*", "handoff.json")))
    return found[-1] if found else None


def main(argv):
    bridge, handoff_file, repo_scripts = os.path.join(os.path.dirname(ROOT), "DazBlenderBridge"), newest_handoff(), \
        False
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--bridge" and args:
            bridge = os.path.abspath(args.pop(0))
        elif a == "--handoff" and args:
            handoff_file = os.path.abspath(args.pop(0))
        elif a == "--repo-scripts":
            repo_scripts = True
        else:
            print(__doc__)
            return 2
    if not handoff_file or not os.path.isfile(handoff_file):
        print("no handoff: run tests/blender/accept_item5d.py first, or give --handoff <file>")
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
    if drive("main", bridge, handoff, repo_scripts, record, check_script=CHECK, instance="Item5d") == 3:
        return 3
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item5d-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print("item 5d acceptance (Daz side):", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
