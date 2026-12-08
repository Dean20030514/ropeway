# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Where Blender 5.2 and 5.3 and their Python are, for tools/check.py, tools/blender_run.py and
tools/build_blender_ext.py.

Windows: the installers' folders, `C:\\Program Files\\Blender Foundation\\Blender <version>\\`. Linux (CI, plan item
16.1): the official builds unpacked into `<root>/Blender <version>/`, root /opt/blender. DBB_BLENDER_ROOT replaces the
root on either.
"""

import os
import re
import sys

VERSIONS = ("5.2", "5.3")
WINDOWS_ROOT = r"C:\Program Files\Blender Foundation"
LINUX_ROOT = "/opt/blender"


def root(platform=sys.platform, environ=os.environ):
    return environ.get("DBB_BLENDER_ROOT") or (WINDOWS_ROOT if platform == "win32" else LINUX_ROOT)


def folder(version, platform=sys.platform, environ=os.environ):
    return os.path.join(root(platform, environ), f"Blender {version}")


def executable(version, platform=sys.platform, environ=os.environ):
    return os.path.join(folder(version, platform, environ), "blender.exe" if platform == "win32" else "blender")


def python(version, platform=sys.platform, environ=os.environ):
    """Blender's own Python: python.exe on Windows; on Linux python3.<minor> (the newest there, the build has one)."""
    bin_dir = os.path.join(folder(version, platform, environ), version, "python", "bin")
    if platform == "win32":
        return os.path.join(bin_dir, "python.exe")
    names = os.listdir(bin_dir) if os.path.isdir(bin_dir) else []
    minors = sorted(int(m.group(1)) for m in (re.fullmatch(r"python3\.(\d+)", n) for n in names) if m)
    return os.path.join(bin_dir, f"python3.{minors[-1]}" if minors else "python3")
