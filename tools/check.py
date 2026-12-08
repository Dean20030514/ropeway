# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Run every tests/test_*.py with this Python and with the Python inside each installed Blender (5.2, 5.3).

Usage: python -I tools/check.py [--only-this-python] [--require-blender]
Exit code 0 = all passed. Runs no Blender, only its bundled interpreter. A Blender not found is skipped with a warning,
or fails with --require-blender (CI). Where Blender is: tools/blender_paths.py.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import blender_paths  # noqa: E402


def interpreters():
    found = [("this Python", sys.executable)]
    if "--only-this-python" in sys.argv:
        return found
    for v in blender_paths.VERSIONS:
        exe = blender_paths.python(v)
        if os.path.isfile(exe):
            found.append((f"Blender {v} Python", exe))
        elif "--require-blender" in sys.argv:
            print(f"Blender {v} Python not found at {exe}")
            found.append((f"Blender {v} Python", None))
        else:
            print(f"warning: Blender {v} Python not found at {exe}; skipped")
    return found


def main():
    failed = []
    for label, exe in interpreters():
        if exe is None:
            failed.append(label)
            continue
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
