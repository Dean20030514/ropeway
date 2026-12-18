# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Replaced by `cargo xtask build-blender-ext` (plan item 25.2), which this repository uses. Kept unchanged only for
DazBlenderMCP's tests, which load this file by path, until they have switched; then it is deleted.

Assemble the Blender extension: blender/dbb_bridge plus a copy of src/dbb_format inside it (without synth.py, the
generated test data only tests and tools use), its compiled module `_core` included (plan item 29).

Usage: python -I tools/build_blender_ext.py [--out build] [--zip]
  default: writes <out>/dbb_bridge/ (the folder Blender loads; Blender's build skips symlinks, so dbb_format is
  copied, never linked)
  --zip:   also runs `blender --command extension validate` and `... build` (Blender 5.3) into dist/
Exit code 0 = done. DazBlenderMCP's tests import `assemble()` from here.
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT_ID = "dbb_bridge"
# Blender 5.3, found as `cargo xtask` finds it (xtask/src/blender.rs): DBB_BLENDER_ROOT, else the installers' folder
# on Windows and /opt/blender elsewhere. Kept here until this script moves to Rust too (plan item 25.2).
BLENDER = os.path.join(
    os.environ.get("DBB_BLENDER_ROOT") or (r"C:\Program Files\Blender Foundation" if sys.platform == "win32"
                                           else "/opt/blender"),
    "Blender 5.3", "blender.exe" if sys.platform == "win32" else "blender")


def _copy_tree(src, dst, *skip):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", *skip))


def modules():
    """The compiled dbb_format._core files in src/dbb_format (plan item 29): `cargo xtask pymodule` builds this
    platform's (_core.pyd on Windows, _core.abi3.so on Linux)."""
    src = os.path.join(ROOT, "src", "dbb_format")
    return sorted(n for n in os.listdir(src) if n in ("_core.pyd", "_core.abi3.so"))


def assemble(out_dir):
    """Write <out_dir>/dbb_bridge and return its path. Needs the compiled module (`cargo xtask pymodule`)."""
    if not modules():
        raise FileNotFoundError("src/dbb_format has no _core.pyd or _core.abi3.so: run `cargo xtask pymodule` first")
    dest = os.path.join(out_dir, EXT_ID)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    _copy_tree(os.path.join(ROOT, "blender", EXT_ID), dest)
    _copy_tree(os.path.join(ROOT, "src", "dbb_format"), os.path.join(dest, "dbb_format"), "synth.py")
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
    import tempfile
    with tempfile.TemporaryDirectory(prefix="dbb-blender-") as profile:
        env = dict(os.environ, BLENDER_USER_RESOURCES=profile)  # never the user's own Blender profile
        for cmd in (["validate", dest], ["build", "--source-dir", dest, "--output-dir", dist]):
            r = subprocess.run([BLENDER, "--factory-startup", "--command", "extension", *cmd], env=env)
            if r.returncode:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
