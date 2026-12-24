# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 24 acceptance 3: the installed extension's preferences, set before an upgrade and read after it
(`accept release --upgrade-from`, from a release with the extension `ropeway`: root plan item 71).

    ROPEWAY_BLENDER_PROFILES=<folder> cargo xtask blender-run --version 5.3 tests/blender/ext_prefs.py -- \
        [--set <dir>] --out <file.json>


Runs in the profile the release installer wrote (ROPEWAY_BLENDER_PROFILES, preferences loaded). --set <dir>: the
extension's "Daz Content Directory" becomes <dir> and "Listen for Daz Studio" off, saved into the profile's
preferences. Without it they are only read. Either way <file.json> gets them, whether the extension is enabled, the version its installed manifest
states and how many copies of it the profile's extension folders hold.
"""

import json
import os
import sys
import tomllib

import bpy

KEY = "bl_ext.user_default.ropeway"


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {}
    for i, a in enumerate(argv):
        if a.startswith("--"):
            out[a[2:]] = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else True
    return out


def main():
    a = args()
    if not os.environ.get("ROPEWAY_TEST_INSTALLED"):
        raise RuntimeError("run with ROPEWAY_BLENDER_PROFILES: the installed extension's profile")
    info = {"enabled": KEY in bpy.context.preferences.addons}
    repo = bpy.utils.user_resource("EXTENSIONS", path="user_default")
    manifest = os.path.join(repo, "ropeway", "blender_manifest.toml")
    if os.path.isfile(manifest):
        with open(manifest, "rb") as f:
            info["version"] = tomllib.load(f)["version"]
    root = bpy.utils.user_resource("EXTENSIONS")
    info["copies"] = sum(1 for d, _dirs, files in os.walk(root)
                         if os.path.basename(d).startswith("ropeway") and "blender_manifest.toml" in files)
    prefs = bpy.context.preferences.addons[KEY].preferences if info["enabled"] else None
    if prefs is not None and "set" in a:
        prefs.content_dir = a["set"]
        prefs.listen_for_daz = False
        bpy.ops.wm.save_userpref()
    if prefs is not None:
        info["content_dir"] = prefs.content_dir
        info["listen_for_daz"] = bool(prefs.listen_for_daz)
    info["ok"] = info["enabled"] and "content_dir" in info
    for path in (a["result"], a.get("out")):  # --out: a copy for the caller (under work/)
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(info, f)


main()
