# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Assemble the Blender extension: blender/dazblender_mcp plus the parts of src/dbmcp it imports.

Usage: python -I tools/build_blender_ext.py [--out <folder>] [--zip]
  default: writes <out>/dazblender_mcp/ (default out: build/), the folder Blender loads. Blender's own build skips
           symbolic links, so the dbmcp modules are copied, never linked.
  --zip:   also runs `blender --command extension validate` and `... build` (Blender 5.3, throwaway profile) into
           dist/ (heavy: starts Blender).
Exit code 0 = done. Tests import `assemble()` from here.
Adapted from DazBlenderBridge tools/build_blender_ext.py (same author, GPL-3.0-or-later).
"""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT_ID = "dazblender_mcp"
MODULES = ("__init__.py", "records.py", "mailbox.py", "pyrun.py")  # bpy-free, Python 3.13 (AGENTS.md)
BLENDER = os.path.join(os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation"),
                       "Blender 5.3", "blender.exe")


def assemble(out_dir):
    """Write <out_dir>/dazblender_mcp and return its path."""
    dest = os.path.join(out_dir, EXT_ID)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(ROOT, "blender", EXT_ID), dest,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.makedirs(os.path.join(dest, "dbmcp"))
    for name in MODULES:
        shutil.copy2(os.path.join(ROOT, "src", "dbmcp", name), os.path.join(dest, "dbmcp", name))
    return dest


def main(argv):
    out = os.path.join(ROOT, "build")
    if "--out" in argv:
        out = os.path.abspath(argv[argv.index("--out") + 1])
    dest = assemble(out)
    print(f"assembled {dest}")
    if "--zip" not in argv:
        return 0
    if not os.path.isfile(BLENDER):
        print(f"Blender 5.3 not found at {BLENDER}")
        return 2
    dist = os.path.join(ROOT, "dist")
    os.makedirs(dist, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dbmcp-blender-") as profile:
        env = dict(os.environ, BLENDER_USER_RESOURCES=profile)  # never the user's own Blender profile
        for cmd in (["validate", dest], ["build", "--source-dir", dest, "--output-dir", dist]):
            r = subprocess.run([BLENDER, "--factory-startup", "--command", "extension", *cmd], env=env)
            if r.returncode:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
