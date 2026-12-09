# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1 acceptance 3 and plan item 19.2, live: cameras alone and lights alone go from Daz Studio to Blender
5.2 and 5.3 with the one-click Send to Blender, through a test mailbox, in four rounds: to 5.2 the one camera selected
(the scene's other camera stays), to 5.3 with nothing selected and "every camera" on, both cameras (no light); to 5.2
one light selected and "every light" on, to 5.3 nothing selected and "every light" on: both lights each time.

Run: python -I tests/link_camera.py   (heavy: an isolated Daz instance plus headless Blender; nothing else heavy
meanwhile; about two minutes)
Makes work/link-camera/<time>/ with a test mailbox (never the shared one in the system temp folder). Starts
`tools/blender_run.py --version all tests/blender/link_camera.py` twice in the background (5.2, 5.3, 5.2, 5.3, each
serving one request), then `tools/daz_run.ps1` with tests/daz/link_camera.dsa. When the Daz run ends it writes
<run>/stop, so a Blender still waiting gives up. After Daz closed, its log must hold the status line of both quiet sends and no message
box or dialog window (tests/link_g9.py --quick checks the same way). Needs no content directory and no plugin, so it
runs while Ferry is installed for real (Daz uses this repository's scripts through DBB_SCRIPTS).
Exit code 0 = the Daz run, all four Blender runs and the log check passed; 1 = something failed; 2 = a Daz is
already open (daz_run.ps1 exit 3, never closed by this test) or a tool is missing.
"""

import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def daz_log(started):
    runs = [d for d in glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-LinkCamera"))
            if os.path.getmtime(d) >= started]
    return os.path.join(max(runs), "daz-log.txt") if runs else ""


def check_log(started):
    path = daz_log(started)
    log = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            log = [ln.strip() for ln in f]
    lines = [ln for ln in log if "Send to Blender: Blender imported 1 cameras: Link Camera (" in ln]
    lines += [ln for ln in log if "Send to Blender: Blender imported 2 cameras: " in ln
              and "Link Camera" in ln and "Other Camera" in ln]
    lines += [ln for ln in log if "Send to Blender: Blender imported 2 lights: " in ln
              and "Link Light" in ln and "Other Light" in ln]
    boxes = [ln for ln in log if "MessageBox::" in ln and ":: Send to Blender :" in ln]
    windows = [ln for ln in log if "displayed while -noPrompt is used" in ln]
    checks = {"quiet_sends_logged": len(lines) == 4, "no_report_box": not boxes, "no_dialog_window": not windows}
    return checks, {"log": path, "lines": lines, "boxes": boxes[:3], "windows": windows[:3]}


def main():
    for tool in ("pwsh", "python"):
        if not shutil.which(tool):
            print(f"{tool} not found on PATH")
            return 2
    started = time.time()
    run = os.path.join(ROOT, "work", "link-camera", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    mailbox = os.path.join(run, "mailbox")
    os.makedirs(os.path.join(run, "content"))
    job = {"mailbox": mailbox.replace("\\", "/"), "out": run.replace("\\", "/"),
           "rounds": ["5.2", "5.3", "5.2", "5.3"], "waitSec": 600}
    job_path = os.path.join(run, "job.json")
    with open(job_path, "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"link run: {run}")
    env = dict(os.environ, DBB_BLENDER_TIMEOUT="1500")
    codes = []

    def blenders(log):  # two runner calls one after the other: 5.2, 5.3, 5.2, 5.3
        for _ in range(2):
            codes.append(subprocess.run(
                [sys.executable, "-I", os.path.join(ROOT, "tools", "blender_run.py"), "--version", "all",
                 os.path.join(ROOT, "tests", "blender", "link_camera.py"), "--", "--mailbox", mailbox, "--out", run],
                stdout=log, stderr=subprocess.STDOUT, env=env, cwd=ROOT).returncode)

    with open(os.path.join(run, "blender.txt"), "w", encoding="utf-8") as log:
        blender = threading.Thread(target=blenders, args=(log,))
        blender.start()
        daz = subprocess.run(
            ["pwsh", "-NoProfile", "-File", os.path.join(ROOT, "tools", "daz_run.ps1"),
             "-Script", os.path.join(ROOT, "tests", "daz", "link_camera.dsa"), "-Instance", "LinkCamera",
             "-Job", job_path, "-TimeoutSec", "1200"], cwd=ROOT)
        with open(os.path.join(run, "stop"), "w", encoding="ascii"):
            pass
        blender.join(timeout=600)
        if blender.is_alive():
            print("Blender runner still going 600 s after Daz ended: see blender.txt")
            blender_code = "timeout"
        else:
            blender_code = max(codes) if len(codes) == 2 else "missing"
    with open(os.path.join(run, "blender.txt"), encoding="utf-8") as f:
        summary = [line for line in f.read().splitlines() if line.startswith("== Blender")]
    print("\n".join(summary) or "no Blender run finished: see blender.txt")
    print(f"daz_run.ps1 exit {daz.returncode}, blender_run.py exit {blender_code}")
    if daz.returncode == 3:
        return 2
    checks, info = check_log(started)
    print(json.dumps({"after_close": checks, "info": info}, indent=1))
    failed = [k for k, v in checks.items() if not v]
    print("quiet sends: " + ("FAILED: " + ", ".join(failed) if failed else "all passed"))
    return 0 if daz.returncode == 0 and blender_code == 0 and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
