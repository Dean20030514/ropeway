# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Run every tests/test_*.py with this Python and with the Python inside each installed Blender (5.2, 5.3).

Usage: python -I tools/check.py [--only-this-python]
Exit code 0 = all passed. Starts no Blender, only its bundled interpreter: the mailbox code goes into the Blender
extension (plan item 3) and must run on Blender's Python 3.13.
Adapted from DazBlenderBridge tools/check.py (same author, GPL-3.0-or-later).
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_VERSIONS = ("5.2", "5.3")
BLENDER_ROOT = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")


def interpreters():
    found = [("this Python", sys.executable)]
    if "--only-this-python" in sys.argv:
        return found
    for v in BLENDER_VERSIONS:
        exe = os.path.join(BLENDER_ROOT, f"Blender {v}", v, "python", "bin", "python.exe")
        if os.path.isfile(exe):
            found.append((f"Blender {v} Python", exe))
        else:
            print(f"warning: Blender {v} Python not found at {exe}; skipped")
    return found


def main():
    failed = []
    for label, exe in interpreters():
        version = subprocess.run([exe, "-I", "-c", "import sys; print(sys.version.split()[0])"],
                                 capture_output=True, text=True).stdout.strip()
        print(f"== {label} ({version}): {exe}", flush=True)
        r = subprocess.run([exe, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"], cwd=ROOT)
        if r.returncode:
            failed.append(label)
    if failed:
        print("FAILED: " + ", ".join(failed))
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
