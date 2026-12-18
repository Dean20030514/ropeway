# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Whether Ferry's Daz scripts are installed in the user's real content directories.

An isolated Daz instance lists the real content directories, and Daz finds a script in the first one that holds it, so
a real install shadows the copy a test maps for its session: tests/menu_actions.py, tests/link_g9.py --installed and
the Daz part of tests/accept_release.py refuse to run while one is there (exit 2) instead of failing their checks.
Reads the registry and the folders only; changes nothing.
"""

import json
import os

SCRIPTS_REL = os.path.join("Scripts", "DazBlenderBridge")
SCRIPTS = ("Send to Blender.dsa", "Load from Blender.dsa")


def real_content_dirs():
    """Daz Studio 6's content directories (HKCU\\Software\\DAZ\\Studio6 ContentDir<n>), else the two default libraries."""
    dirs = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\DAZ\Studio6") as key:
            count = int(winreg.QueryValueEx(key, "NumContentDirs")[0])
            for i in range(count):
                try:
                    dirs.append(str(winreg.QueryValueEx(key, f"ContentDir{i}")[0]))
                except OSError:
                    pass
    except (ImportError, OSError, ValueError):
        pass
    return dirs or [os.path.join(os.path.expanduser("~"), "Documents", "DAZ 3D", "Studio", "My Library"),
                    os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "My DAZ 3D Library")]


def recorded_script_folders(local_appdata=None):
    """The script folders in the installer's record (%LOCALAPPDATA%\\Ferry\\install.json), if any."""
    path = os.path.join(local_appdata or os.environ.get("LOCALAPPDATA", ""), "Ferry", "install.json")
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        return []
    entries = [record.get("scripts"), *(record.get("old_scripts") or [])]
    return [e["folder"] for e in entries if isinstance(e, dict) and e.get("folder")]


def ferry_scripts(content_dirs=None, local_appdata=None):
    """Paths of Ferry's menu scripts found in the given (default: the real) content directories or the record."""
    roots = real_content_dirs() if content_dirs is None else list(content_dirs)
    folders = [os.path.normpath(os.path.join(r, SCRIPTS_REL)) for r in roots] + \
        [os.path.normpath(f) for f in recorded_script_folders(local_appdata)]
    found, seen = [], set()
    for folder in folders:
        key = os.path.normcase(os.path.abspath(folder))
        if key in seen:
            continue
        seen.add(key)
        found += [os.path.join(folder, s) for s in SCRIPTS if os.path.isfile(os.path.join(folder, s))]
    return found


def refusal(found):
    """The message the live tests print before exiting 2."""
    return ("Ferry's Daz scripts are installed in the real content directories:\n  " + "\n  ".join(found) +
            "\nAn isolated Daz finds them before the test's own copy, so this test cannot check that copy. Uninstall "
            "Ferry first (uninstall.cmd; the user's real setup: ask first), or run the Blender part only "
            "(tests/accept_release.py --no-daz).")
