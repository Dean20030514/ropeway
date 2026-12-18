# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11.1, live: the plugin's menu items File > Send To > Send to Blender... / Load from Blender...

Run: python -I tests/menu_actions.py [--content <content directory>]   (heavy: one isolated Daz instance)
Without --content, copies the repository's Daz scripts into work/menu-actions/<time>/content/Scripts/DazBlenderBridge
(the layout install.cmd leaves in a content directory). Runs tests/daz/menu_actions.dsa through cargo xtask daz-run with
"scripts": "content" (no DBB_SCRIPTS: the plugin and its menu items look in the content directories, as for a user)
and a test mailbox, then checks result.json and, after Daz closed, the plugin's lines in the copied log:
- both actions exist with their text, the group "Bridges" and the default menu "&File/Send To", and sit in the one
  File > Send To submenu;
- before the content directory is mapped, the scripts are not found (the user's real content directories must not hold
  them) and each item logs that it was not found;
- once it is mapped (this session only), each item finds its script there and, with -noPrompt, logs instead of
  running it; the plugin then listens on the test mailbox with the script from there.
Exit code 0 = all passed; 1 = a check failed; 2 = a Daz is already open (never closed by this test), a tool is missing,
the installed plugin is not the build in build/daz-plugin, or Ferry's scripts are installed in the real content
directories (tests/_real_daz.py: Daz would find those first).
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _real_daz  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_NAME = "dsp_DazBlenderBridge.dll"
INSTALLED = os.path.join(r"C:\Program Files\DAZ 3D\DAZStudio6\plugins", PLUGIN_NAME)
BUILT = os.path.join(ROOT, "build", "daz-plugin", "Release", PLUGIN_NAME)
SCRIPTS = os.path.join(ROOT, "daz", "Scripts", "DazBlenderBridge")
ACTIONS = {"DbbSendToBlenderAction": ("Send to Blender...", "Send to Blender.dsa"),
           "DbbLoadFromBlenderAction": ("Load from Blender...", "Load from Blender.dsa")}


def same_file(a, b):
    if not (os.path.isfile(a) and os.path.isfile(b)):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def plugin_lines(log_path):
    if not os.path.isfile(log_path):
        return []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        return [ln.split("DazBlenderBridge: ", 1)[1].strip() for ln in f if "DazBlenderBridge: " in ln]


def check(result, lines, content, mailbox):
    """{label: (ok, detail)} for a finished run."""
    slash = lambda p: p.replace("\\", "/").rstrip("/")  # noqa: E731
    folder = slash(os.path.join(content, "Scripts", "DazBlenderBridge"))
    cases = result.get("cases", {})
    out = {"script ran without errors": (bool(result.get("ok")) and not result.get("errors"), result.get("errors"))}
    actions = cases.get("actions", {})
    for name, (text, _) in ACTIONS.items():
        a = actions.get(name)
        out[f"{name} exists as File > Send To in Bridges"] = (
            bool(a) and a["text"] == text and a["group"] == "Bridges" and a["menu"] == "&File/Send To"
            and a["className"] == name, a)
    menu = cases.get("menu", {})
    send_to = menu.get("sendTo", [])
    in_menu = [i["action"] for s in send_to for i in s["items"]]
    out["one File menu with one Send To submenu"] = (menu.get("fileMenus") == 1 and len(send_to) == 1, menu)
    out["both items in File > Send To"] = (all(n in in_menu for n in ACTIONS), send_to)
    before, mapped = cases.get("before", {}), cases.get("mapped", {})
    out["precondition: the real content directories hold no Ferry scripts"] = (before.get("found") == "", before)
    # addContentDirectory() returned false although it mapped the folder (DS 6.26, 2026-12-07): judge by findFile
    out["the job's content directory was mapped"] = (
        slash(mapped.get("found", "")) == folder + "/Load from Blender.dsa", mapped)
    for name, (text, script) in ACTIONS.items():
        title = text.replace("...", "")
        missing = f"{title}: Scripts/DazBlenderBridge/{script} was not found in Daz Studio's content directories."
        out[f"{title}: before mapping, logged not found"] = (any(ln.startswith(missing) for ln in lines), missing)
        found = f"{title}: prompts are off (-noPrompt), so {folder}/{script} was not run"
        out[f"{title}: after mapping, found in the content directory"] = (found in lines, found)
    root = slash(mailbox)
    out["plugin listened on the test mailbox with the mapped script"] = (
        f"listening on {root} (script {folder}/Load from Blender.dsa)" in lines, root)
    out["plugin presence was written while listening"] = (
        bool(cases.get("listening", {}).get("presence")), cases.get("listening"))
    out["plugin logged no errors"] = (
        not any(ln.startswith(("error", "unknown error")) for ln in lines), None)
    return out


def main(argv):
    if not shutil.which("cargo"):
        print("cargo not found on PATH")
        return 2
    if not same_file(INSTALLED, BUILT):
        print(f"{INSTALLED} is missing or not the build in {BUILT}: install the build first")
        return 2
    real = _real_daz.ferry_scripts()
    if real:
        print(_real_daz.refusal(real))
        return 2
    run =os.path.join(ROOT, "work", "menu-actions", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    content = os.path.abspath(argv[argv.index("--content") + 1]) if "--content" in argv else os.path.join(run, "content")
    if "--content" not in argv:
        shutil.copytree(SCRIPTS, os.path.join(content, "Scripts", "DazBlenderBridge"))
    mailbox = os.path.join(run, "mailbox")
    os.makedirs(mailbox, exist_ok=True)
    job = {"scripts": "content", "content": content.replace("\\", "/"), "mailbox": mailbox.replace("\\", "/")}
    job_path = os.path.join(run, "job.json")
    with open(job_path, "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"menu run: {run}")
    daz = subprocess.run(["cargo", "xtask", "daz-run",
                          "--script", os.path.join(ROOT, "tests", "daz", "menu_actions.dsa"), "--instance", "MenuActions",
                          "--job", job_path, "--timeout", "300"], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    print(daz.stdout[-4000:])
    if daz.returncode == 3:
        return 2
    found = re.search(r"^run folder: (.+)$", daz.stdout, re.M)
    if not found:
        print("no run folder in daz-run's output")
        return 1
    daz_run = found.group(1).strip()
    result_path = os.path.join(daz_run, "result.json")
    result = json.load(open(result_path, encoding="utf-8")) if os.path.isfile(result_path) else {}
    lines = plugin_lines(os.path.join(daz_run, "daz-log.txt"))
    checks = check(result, lines, content, mailbox)
    failed = 0
    for label, (ok, detail) in checks.items():
        print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n     {detail}"))
        failed += not ok
    with open(os.path.join(run, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"daz_run": daz_run, "daz_exit": daz.returncode, "lines": lines,
                   "checks": {k: v[0] for k, v in checks.items()}}, f, indent=1)
    print(f"daz-run exit {daz.returncode}; " + ("all passed" if not failed else f"{failed} failed"))
    return 0 if daz.returncode == 0 and not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
