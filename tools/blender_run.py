# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Run a Python script inside headless Blender (5.2 and 5.3 by default) with a throwaway user profile.

Usage: python -I tools/blender_run.py [--version 5.2|5.3|all] <script.py> [-- script args...]

Each run uses `--factory-startup` and a temporary BLENDER_USER_RESOURCES (set for that process only), so the user's
Blender profile is never read or written, and DBB_MAILBOX points at a temporary folder too, so nothing reaches the
shared one-click mailbox in the system temp folder (tests that need a mailbox set the add-on preference to one under
work/). The script gets `--result <file>` after `--` and should write a JSON object
with `"ok": true|false` there. Exit code 0 = every version ran and reported ok; 1 = a script failed or reported
not ok; 2 = usage error or Blender not found. Heavy: run one at a time, never in subagents.

DBB_BLENDER_PROFILES=<folder> (the release acceptance, tests/accept_release.py): use <folder>/<version> as the profile
instead of a temporary one and start without --factory-startup, so the preferences the release installer wrote (the
extension enabled) are loaded; DBB_TEST_INSTALLED=1 is set for the script (tests/blender/_ext.py then uses the
installed extension instead of the repository's). The folder must be under work/.
"""

import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_paths  # noqa: E402

VERSIONS = blender_paths.VERSIONS
TIMEOUT = int(os.environ.get("DBB_BLENDER_TIMEOUT", "600"))


def blender_exe(version):
    return blender_paths.executable(version)


def run_one(version, script, script_args):
    exe = blender_exe(version)
    if not os.path.isfile(exe):
        print(f"== Blender {version}: not found at {exe}")
        return None
    profiles = os.environ.get("DBB_BLENDER_PROFILES")
    work = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work")
    if profiles and os.path.commonpath([os.path.abspath(profiles), work]) != work:
        print(f"== Blender {version}: DBB_BLENDER_PROFILES must be under {work}")
        return None
    with tempfile.TemporaryDirectory(prefix=f"dbb-blender-{version}-") as tmp:
        result_path = os.path.join(tmp, "result.json")
        env = dict(os.environ)
        env["BLENDER_USER_RESOURCES"] = os.path.join(profiles, version) if profiles else os.path.join(tmp, "user")
        os.makedirs(env["BLENDER_USER_RESOURCES"], exist_ok=True)  # missing, Blender loads the real preferences
        env["DBB_MAILBOX"] = os.path.join(tmp, "mailbox")  # never the user's shared mailbox
        if profiles:
            env["DBB_TEST_INSTALLED"] = "1"
        startup = [] if profiles else ["--factory-startup"]
        cmd = [exe, "-b", *startup, "--python-exit-code", "1", "--python", script,
               "--", "--result", result_path, *script_args]
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=TIMEOUT)
            code, out = proc.returncode, f"{proc.stdout}{proc.stderr}"
        except subprocess.TimeoutExpired as e:
            code = "timeout"
            out = e.stdout if isinstance(e.stdout, str) else ""
        elapsed = time.monotonic() - start
        result = None
        if os.path.isfile(result_path):
            with open(result_path, encoding="utf-8") as f:
                result = json.load(f)
    ok = code == 0 and isinstance(result, dict) and result.get("ok") is True
    print(f"== Blender {version}: exit {code}, {elapsed:.1f}s, {'OK' if ok else 'FAILED'}")
    if result is not None:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not ok:
        print("-- Blender output (last 40 lines) --")
        print("\n".join(out.splitlines()[-40:]))
    return ok


def main(argv):
    if "--" in argv:
        i = argv.index("--")
        argv, script_args = argv[:i], argv[i + 1:]
    else:
        script_args = []
    versions = VERSIONS
    if "--version" in argv:
        i = argv.index("--version")
        value = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
        if value != "all":
            if value not in VERSIONS:
                print(f"unknown version {value!r}; use one of {', '.join(VERSIONS)} or all")
                return 2
            versions = (value,)
    if len(argv) != 1 or not os.path.isfile(argv[0]):
        print("usage: python -I tools/blender_run.py [--version 5.2|5.3|all] <script.py> [-- args...]")
        return 2
    script = os.path.abspath(argv[0])
    results = [run_one(v, script, script_args) for v in versions]
    if any(r is None for r in results):
        return 2
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
