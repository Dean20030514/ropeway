# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12.1, negative control, live: the one-click Send to Blender still shows its report or its dialog when it
should.

Run: python -I tests/quick_send_dialog.py   (heavy: two isolated Daz runs, one after the other; nothing else heavy
meanwhile)
tests/link_g9.py --quick proves the quiet way shows nothing: under -noPrompt a dialog window makes Daz quit and a
message box is logged as "MessageBox::<kind> :: Send to Blender : <text>" (answered at once, the script goes on), so
a finished run whose log has no such line showed neither. This shows both detectors fire: each case runs
tests/daz/quick_send_dialog.dsa (Send to Blender.dsa with {quick: true}) through tools/daz_run.ps1:
  - "nobody": settings saved, nobody listens on the mailbox: the package is written, the report message box is logged,
    no quiet status line, the script runs to the end (daz_run.ps1 exit 0);
  - "unsaved": no settings saved yet: the options dialog opens, Daz quits by itself ("displayed while -noPrompt is
    used"), no result.json, no done.json, nothing exported (daz_run.ps1 exit 1).
Per case also: before.json written, the instance was removed and the real profile is unchanged (or restored).
Exit code 0 = both cases behaved so; 1 = not; 2 = a Daz is already open (daz_run.ps1 exit 3) or pwsh is missing.
"""

import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = ("nobody", "unsaved")


def run_case(case, base):
    job_path = os.path.join(base, f"job-{case}.json")
    with open(job_path, "w", encoding="ascii") as f:
        json.dump({"case": case}, f)
    p = subprocess.run(
        ["pwsh", "-NoProfile", "-File", os.path.join(ROOT, "tools", "daz_run.ps1"),
         "-Script", os.path.join(ROOT, "tests", "daz", "quick_send_dialog.dsa"), "-Instance", "QuickDialog",
         "-Job", job_path, "-TimeoutSec", "300"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace")
    if p.returncode == 3:
        return None, {"daz_run": "a Daz Studio is already running"}
    run = next((ln.split(":", 1)[1].strip() for ln in p.stdout.splitlines() if ln.startswith("run folder:")), "")
    info = {"daz_run_exit": p.returncode, "run": run}
    summary = {}
    if run and os.path.isfile(os.path.join(run, "summary.json")):
        with open(os.path.join(run, "summary.json"), encoding="utf-8-sig") as f:
            summary = json.load(f)
    log = ""
    if run and os.path.isfile(os.path.join(run, "daz-log.txt")):
        with open(os.path.join(run, "daz-log.txt"), encoding="utf-8", errors="replace") as f:
            log = f.read()
    exported = bool(run) and os.path.isfile(os.path.join(run, "quick", "Genesis 9", "manifest.json"))
    profile = summary.get("realProfile") or {}
    boxes = [ln.strip() for ln in log.splitlines() if "MessageBox::" in ln and ":: Send to Blender :" in ln]
    windows = [ln.strip() for ln in log.splitlines() if "displayed while -noPrompt is used" in ln]
    reached_end = bool(run) and os.path.isfile(os.path.join(run, "result.json"))
    checks = {
        "before_written": bool(run) and os.path.isfile(os.path.join(run, "before.json")),
        "exported_as_expected": exported == (case == "nobody"),
        "no_quiet_status_line": "Send to Blender: Blender imported " not in log,
        "instance_removed": summary.get("instanceRemoved") is True and not summary.get("leftAfterCleanup"),
        "real_profile_unchanged": bool(profile) and all(v in ("unchanged", "changed, restored")
                                                        for v in profile.values()),
    }
    if case == "nobody":
        checks.update({
            "daz_run_passed": p.returncode == 0,
            "report_box_logged": len(boxes) == 1 and "Exported to" in boxes[0],
            "no_dialog_window": not windows,
            "ran_to_the_end": reached_end and summary.get("doneSeen") is True,
        })
    else:
        checks.update({
            "daz_run_failed": p.returncode == 1,
            "dialog_window_logged": bool(windows),
            "daz_quit_by_itself": summary.get("dazExitedByItself") is True,
            "no_result_no_done": not reached_end and summary.get("doneSeen") is False,
        })
    info["boxes"], info["windows"] = boxes[:3], windows[:3]
    return checks, info


def main():
    if not shutil.which("pwsh"):
        print("pwsh not found on PATH")
        return 2
    base = os.path.join(ROOT, "work", "quick-dialog")
    os.makedirs(base, exist_ok=True)
    failed = []
    for case in CASES:
        checks, info = run_case(case, base)
        if checks is None:
            print(json.dumps(info))
            return 2
        print(json.dumps({"case": case, "checks": checks, "info": info}, indent=1))
        failed += [f"{case}.{k}" for k, v in checks.items() if not v]
    print("FAILED: " + ", ".join(failed) if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
