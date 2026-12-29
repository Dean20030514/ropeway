# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The preferences of the installed extension, before and after it is installed again (`accept install`, root plan item
72).

    ROPEWAY_BLENDER_PROFILES=<folder> cargo xtask blender-run --version 5.3 tests/blender/ext_prefs.py -- \
        [--set <file.json>] --out <file.json>

Runs in the profile the installer wrote (ROPEWAY_BLENDER_PROFILES, preferences loaded). --set: a file with
{"ropeway": {"<preference>": <value>}}, saved into the profile's preferences first. --out gets
{"addons": {"ropeway": {"<preference>": <value>}}}, without "ropeway" when it is not enabled.
"""

import json
import os
import sys

import bpy

KEPT = {"ropeway": ("content_dir", "listen_for_daz", "listen_for_ai")}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {}
    for i, a in enumerate(argv):
        if a.startswith("--"):
            out[a[2:]] = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else True
    return out


def preferences(extension):
    addon = bpy.context.preferences.addons.get("bl_ext.user_default." + extension)
    return addon and addon.preferences


def main():
    a = args()
    if not os.environ.get("ROPEWAY_TEST_INSTALLED"):
        raise RuntimeError("run with ROPEWAY_BLENDER_PROFILES: the installed extension's profile")
    if "set" in a:
        with open(a["set"], encoding="utf-8") as f:
            wanted = json.load(f)
        for extension, values in wanted.items():
            for name, value in values.items():
                setattr(preferences(extension), name, value)
        if wanted:
            bpy.ops.wm.save_userpref()
    addons = {extension: {name: getattr(preferences(extension), name) for name in names}
              for extension, names in KEPT.items() if preferences(extension)}
    for path in (a["result"], a.get("out")):  # --out: a copy for the caller (under work/)
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"ok": bool(addons), "addons": addons}, f)


main()
