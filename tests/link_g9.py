# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 7 acceptance, live: one-click send between Daz Studio and Blender 5.2 and 5.3.

Run: python -I tests/link_g9.py [--plugin]   (heavy: an isolated Daz instance plus headless Blender; nothing else
heavy meanwhile)
Makes work/link-g9/<time>/ with a test mailbox (never the shared one in the system temp folder) and seeds it with a
request older than a day and a file with another name, which nothing may take. Starts
`tools/blender_run.py --version all tests/blender/link_g9.py` in the background (5.2, then 5.3, each serving one
round), then `tools/daz_run.ps1` with tests/daz/link_g9.dsa and the check tests/daz/check_link_g9.py. When the Daz run
ends it writes <run>/stop, so a Blender still waiting gives up. Output: Daz's in the console, Blender's in
<run>/blender.txt.
--plugin: the DazBlenderBridge plugin (installed in Daz's plugins folder, the same file as build/daz-plugin's) loads
what Blender sends, with no step of the test; after Daz closed, its log must show it started, listened on the test
mailbox, loaded each request and stopped listening, and its presence must be gone.
--quick (plan item 12.1): both rounds send the way the plugin's one-click "Send to Blender" item does (saved
settings, Send to Blender.dsa with {quick: true}). Under -noPrompt a dialog window makes Daz quit and a message box is
logged ("MessageBox::<kind> :: Send to Blender : ..."), so a finished run whose log has no such line showed neither
(tests/quick_send_dialog.py shows both detectors fire); Daz's log must also hold the status line of each quiet send.
--installed <content dir> --profiles <folder> (plan item 11 acceptance 4, tests/accept_release.py): only what the
release installer put in place. Daz uses the scripts in that content directory (mapped for the session, no
DBB_SCRIPTS) and the plugin loads what Blender sends (implies --plugin); Blender uses the extension installed in
<folder>/<version> (tools/blender_run.py DBB_BLENDER_PROFILES).
Exit code 0 = the Daz run, its check and both Blender runs passed; 1 = something failed; 2 = a Daz is already open
(daz_run.ps1 exit 3, never closed by this test), a tool is missing, (--plugin) the plugin is not installed, or
(--installed) Ferry's scripts are installed in the real content directories (tests/_real_daz.py: Daz would find those
before the mapped ones).
"""

import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _real_daz  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_NAME = "dsp_DazBlenderBridge.dll"
INSTALLED = os.path.join(r"C:\Program Files\DAZ 3D\DAZStudio6\plugins", PLUGIN_NAME)
BUILT = os.path.join(ROOT, "build", "daz-plugin", "Release", PLUGIN_NAME)


def _same_file(a, b):
    if not (os.path.isfile(a) and os.path.isfile(b)):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def daz_log(started):
    """The log of this test's Daz run (copied by daz_run.ps1 after Daz closed), or ""."""
    runs = [d for d in glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-LinkG9")) if os.path.getmtime(d) >= started]
    return os.path.join(max(runs), "daz-log.txt") if runs else ""


def check_quick_after(started):
    """After Daz closed: each one-click send ended on the status line (and the log), not in a message box or dialog."""
    log_path = daz_log(started)
    log = []
    if os.path.isfile(log_path):
        with open(log_path, encoding="utf-8", errors="replace") as f:
            log = [ln.strip() for ln in f]
    lines = [ln for ln in log if "Send to Blender: Blender imported " in ln]
    boxes = [ln for ln in log if "MessageBox::" in ln and ":: Send to Blender :" in ln]
    windows = [ln for ln in log if "displayed while -noPrompt is used" in ln]
    checks = {"quiet_sends_logged": len(lines) == 2, "no_report_box": not boxes, "no_dialog_window": not windows}
    return checks, {"log": log_path, "lines": lines, "boxes": boxes[:3], "windows": windows[:3]}


def check_plugin_after(run, started, mailbox):
    """After Daz closed: the plugin's log lines and its presence. Returns (checks, info)."""
    log_path = daz_log(started)
    lines = []
    if os.path.isfile(log_path):
        with open(log_path, encoding="utf-8", errors="replace") as f:
            lines = [ln.split("DazBlenderBridge: ", 1)[1].strip() for ln in f if "DazBlenderBridge: " in ln]
    ids = []
    for tag in ("52", "53"):
        path = os.path.join(run, tag, "expected.json")
        if os.path.isfile(path):
            with open(path, encoding="ascii") as f:
                ids.append(json.load(f)["request_id"])
    root = mailbox.replace("\\", "/")
    checks = {
        "plugin_started": "plugin 0.3.0 started" in lines,
        "plugin_listened_on_test_mailbox": any(ln.startswith(f"listening on {root} (script ") for ln in lines),
        "plugin_loaded_each_request": len(ids) == 2 and all(
            f"loading request {i}" in lines and any(ln.startswith(f"request {i} done in ") for ln in lines) for i in ids),
        "plugin_stopped_on_close": "stopped listening: Daz Studio is closing" in lines,
        "plugin_no_errors": not any(ln.startswith(("error", "unknown error", "Daz Studio could not")) for ln in lines),
        "plugin_presence_removed": not glob.glob(os.path.join(mailbox, "presence", "daz-*.json")),
    }
    return checks, {"log": log_path, "lines": lines, "requests": ids}


def seed(mailbox):
    """A request older than a day and a file whose name is no request id, both for Daz."""
    inbox = os.path.join(mailbox, "to-daz")
    os.makedirs(inbox)
    old_id = "20261101T000000-blender-0e0e0e0e"
    old = os.path.join(inbox, old_id + ".json")
    with open(old, "w", encoding="ascii") as f:
        json.dump({"format": "dazblender-mailbox", "format_version": "0.2", "id": old_id,
                   "created": "2026-11-01T00:00:00.000Z",
                   "sender": {"app": "Blender", "app_version": "5.2.3", "plugin_version": "0.0.0-test"},
                   "action": "import_package", "manifest": os.path.join(mailbox, "gone", "manifest.json").replace("\\", "/"),
                   "options": {}}, f)
    two_days_ago = time.time() - 2 * 86400
    os.utime(old, (two_days_ago, two_days_ago))
    foreign = os.path.join(inbox, "not a request!.json")
    with open(foreign, "w", encoding="ascii") as f:
        f.write("{}")
    return [old.replace("\\", "/"), foreign.replace("\\", "/")]


def main(argv):
    installed = os.path.abspath(argv[argv.index("--installed") + 1]) if "--installed" in argv else None
    profiles = os.path.abspath(argv[argv.index("--profiles") + 1]) if "--profiles" in argv else None
    if bool(installed) != bool(profiles):
        print("--installed and --profiles go together")
        return 2
    plugin = "--plugin" in argv or bool(installed)
    for tool in ("pwsh", "python"):
        if not shutil.which(tool):
            print(f"{tool} not found on PATH")
            return 2
    if plugin and not _same_file(INSTALLED, BUILT):
        print(f"--plugin: {INSTALLED} is missing or not the build in {BUILT}")
        return 2
    real = _real_daz.ferry_scripts() if installed else []  # without --installed, DBB_SCRIPTS comes first
    if real:
        print(_real_daz.refusal(real))
        return 2
    started = time.time()
    run = os.path.join(ROOT, "work", "link-g9", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    mailbox = os.path.join(run, "mailbox")
    seeded = seed(mailbox)
    quick = "--quick" in argv
    job = {"mailbox": mailbox.replace("\\", "/"), "out": run.replace("\\", "/"), "rounds": ["5.2", "5.3"],
           "waitSec": 600, "seeded": seeded, "plugin": plugin, "quick": quick}
    if installed:
        job.update({"content": installed.replace("\\", "/"), "scripts": "content"})
    job_path = os.path.join(run, "job.json")
    with open(job_path, "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"link run: {run}")

    env = dict(os.environ, DBB_BLENDER_TIMEOUT="1500")
    if profiles:
        env["DBB_BLENDER_PROFILES"] = profiles
    with open(os.path.join(run, "blender.txt"), "w", encoding="utf-8") as log:
        blender = subprocess.Popen(
            [sys.executable, "-I", os.path.join(ROOT, "tools", "blender_run.py"), "--version", "all",
             os.path.join(ROOT, "tests", "blender", "link_g9.py"), "--", "--mailbox", mailbox, "--out", run],
            stdout=log, stderr=subprocess.STDOUT, env=env, cwd=ROOT)
        daz = subprocess.run(
            ["pwsh", "-NoProfile", "-File", os.path.join(ROOT, "tools", "daz_run.ps1"),
             "-Script", os.path.join(ROOT, "tests", "daz", "link_g9.dsa"), "-Instance", "LinkG9", "-Job", job_path,
             "-Then", os.path.join(ROOT, "tests", "daz", "check_link_g9.py"), "-TimeoutSec", "1800"], cwd=ROOT)
        with open(os.path.join(run, "stop"), "w", encoding="ascii"):
            pass
        try:
            blender_code = blender.wait(timeout=600)
        except subprocess.TimeoutExpired:
            print("Blender runner still going 600 s after Daz ended: see blender.txt")
            blender_code = "timeout"
    with open(os.path.join(run, "blender.txt"), encoding="utf-8") as f:
        blender_out = f.read()
    summary = [line for line in blender_out.splitlines() if line.startswith("== Blender")]
    print("\n".join(summary) or "no Blender run finished: see blender.txt")
    print(f"daz_run.ps1 exit {daz.returncode}, blender_run.py exit {blender_code}")
    if daz.returncode == 3:
        return 2
    after_ok = True
    if plugin:
        checks, info = check_plugin_after(run, started, mailbox)
        print(json.dumps({"plugin_after_close": checks, "info": info}, indent=1))
        failed = [k for k, v in checks.items() if not v]
        print("plugin after close: " + ("FAILED: " + ", ".join(failed) if failed else "all passed"))
        after_ok = not failed
    if quick:
        checks, info = check_quick_after(started)
        print(json.dumps({"quick_after_close": checks, "info": info}, indent=1))
        failed = [k for k, v in checks.items() if not v]
        print("quick sends after close: " + ("FAILED: " + ", ".join(failed) if failed else "all passed"))
        after_ok = after_ok and not failed
    return 0 if daz.returncode == 0 and blender_code == 0 and after_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
