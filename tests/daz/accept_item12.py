# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12 acceptance: send_to_blender and send_to_daz with both programs open (heavy: one Daz run with Genesis 9,
and Blender 5.3, or 5.2 with --blender 5.2, started from its check).

usage: python -I tests/daz/accept_item12.py [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]

Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll in
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins): it refuses to run against another copy. Item 12 changes only the
server, so the installed plugin is what it checks. The run goes through tools/daz_run.ps1 (instance McItem12, removed
afterwards) with tests/daz/item5a_scene.dsa, DBB_SCRIPTS = DazBlenderBridge's Daz scripts (--bridge, default
..\\DazBlenderBridge) and tests/daz/check_item12.py, which starts that Blender in a throwaway profile on the run's
mailbox. Content is read from the user's content library, never written there; packages and the content directory the
morph goes to are in the run folder. Afterwards, with Daz closed: the scene script cleared the scene, the real profile and
DazScriptServer's settings and token file are unchanged, and the instance folder and key are gone. Writes
work/daz-runs/item12-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import BUILT, INSTALLED, ROOT, digest  # noqa: E402
from accept_item5a import drive  # noqa: E402

CHECK = os.path.join(ROOT, "tests", "daz", "check_item12.py")
BLENDERS = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")  # accept_item3 blender_exe


def main(argv, check=CHECK, item="12"):
    """check: the check script Daz runs it with; item: the plan item, in the instance's and the record's names
    (accept_item25.py)."""
    bridge = os.path.join(os.path.dirname(ROOT), "DazBlenderBridge")
    version = "5.3"
    repo_scripts = False  # --repo-scripts: the repository's tool script (daz_run.ps1 -RepoScripts), accept_item33.py
    while argv:
        if argv[0] == "--repo-scripts":
            repo_scripts, argv = True, argv[1:]
            continue
        if argv[0] == "--bridge" and len(argv) >= 2:
            bridge = os.path.abspath(argv[1])
        elif argv[0] == "--blender" and argv[1:2] in (["5.2"], ["5.3"]):
            version = argv[1]
        else:
            print(__doc__)
            return 2
        argv = argv[2:]
    blender = os.path.join(BLENDERS, "Blender " + version, "blender.exe")
    if not os.path.isfile(os.path.join(bridge, "daz", "Scripts", "DazBlenderBridge", "dbb_export.js")) \
            or not os.path.isfile(os.path.join(bridge, "tools", "build_blender_ext.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    if not os.path.isfile(blender):
        print(f"Blender {version} not found: {blender}")
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: python -I tools/build_daz_plugin.py")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    record = {"started": started, "plugin_sha256": digest(BUILT), "bridge": bridge, "blender": version,
              "repo_scripts": repo_scripts, "checks": []}
    if drive("main", bridge, repo_scripts, record, check_script=check, instance="Item" + item,
             job_extra={"blender": version}) == 3:
        return 3
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    path = os.path.join(ROOT, "work", "daz-runs", f"item{item}-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1, default=str)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print(f"item {item} acceptance:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
