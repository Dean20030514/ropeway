# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 24 acceptance, the read tools' results (rule S20): what Daz Studio's and Blender's read tools answer
before and after it, on one scene (heavy: one Daz run with Genesis 9, a shirt and a hair, and Blender 5.3, or 5.2 with
--blender 5.2, started from its check).

usage: python -I tests/daz/accept_item24.py [--before <commit>] [--bridge <repo>] [--blender 5.2|5.3]

--before names the commit whose server, Daz tool script and Blender extension answer "before" (default BEFORE: the
last one before the results part); it is extracted with git archive into work/item24-before. The run goes through
cargo xtask daz-run --scripts-folder work/item24-scripts (instance McItem24, removed afterwards) with
tests/daz/item5a_scene.dsa, DBB_SCRIPTS = DazBlenderBridge's Daz scripts (--bridge, default ..\\DazBlenderBridge) and
tests/daz/check_item24.py, which swaps the tool script in that folder between the calls. The installed plugin only
has to list the tools (find_properties: plan item 22 or later); the tool scripts come from the folder. Content is read
from the user's content library, never written there. Afterwards, with Daz closed: the scene script cleared the scene,
the real profile and DazScriptServer's settings and token file are unchanged, and the instance folder and key are
gone. Writes work/daz-runs/item24-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
"""

import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from accept_item2 import INSTALLED, ROOT, digest  # noqa: E402
from accept_item5a import drive  # noqa: E402

CHECK =os.path.join(ROOT, "tests", "daz", "check_item24.py")
BLENDERS = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")  # accept_item3 blender_exe
BEFORE = "c524579"  # plan item 25's code, the last commit before plan item 24's results part


def extract(commit, folder):
    """The commit's server, Daz tool script and Blender extension, into `folder` (made afresh)."""
    shutil.rmtree(folder, ignore_errors=True)
    r = subprocess.run(["git", "-C", ROOT, "archive", "--format=zip", commit, "src", "blender", "daz/plugin/scripts"],
                       capture_output=True)
    if r.returncode:
        raise SystemExit(f"git archive {commit}: {r.stderr.decode(errors='replace')}")
    with zipfile.ZipFile(io.BytesIO(r.stdout)) as z:
        z.extractall(folder)


def main(argv):
    bridge = os.path.join(os.path.dirname(ROOT), "DazBlenderBridge")
    version, commit = "5.3", BEFORE
    while argv:
        if argv[0] == "--bridge" and len(argv) >= 2:
            bridge = os.path.abspath(argv[1])
        elif argv[0] == "--blender" and argv[1:2] in (["5.2"], ["5.3"]):
            version = argv[1]
        elif argv[0] == "--before" and len(argv) >= 2:
            commit = argv[1]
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
    before = os.path.join(ROOT, "work", "item24-before")
    extract(commit, before)
    scripts = os.path.join(ROOT, "work", "item24-scripts")
    os.makedirs(scripts, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "daz", "plugin", "scripts", "dbmcp_tools.dsa"),
                    os.path.join(scripts, "dbmcp_tools.dsa"))
    started = time.strftime("%Y%m%d-%H%M%S")
    record = {"started": started, "before": commit, "installed_sha256": digest(INSTALLED), "bridge": bridge,
              "blender": version, "checks": []}
    if drive("main", bridge, False, record, check_script=CHECK, instance="Item24", tool_scripts=scripts,
             job_extra={"blender": version, "before": before.replace("\\", "/"),
                        "scripts": scripts.replace("\\", "/")}) == 3:
        return 3
    for c in record["checks"]:
        print(("ok   " if c["ok"] else "FAIL ") + c["check"] + ("" if c["ok"] else f": {c['detail']}"), flush=True)
    sums = record.get("main", {}).get("record", {}).get("sums")
    print("lengths before and after:", json.dumps(sums))
    path = os.path.join(ROOT, "work", "daz-runs", f"item24-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1, default=str)
    ok = bool(record["checks"]) and all(c["ok"] for c in record["checks"])
    print("record:", path)
    print("item 24 acceptance:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
