# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 29 live checks, inside Blender: install the extension into this run's throwaway profile, save
`first.blend` (open, with a "First Marker") and `other.blend` (with an "Other Marker"), then listen.

Started by `cargo xtask accept blender 29` only (it sets a temporary BLENDER_USER_RESOURCES; this script refuses to
install anywhere else): blender --factory-startup --no-window-focus --python item29_scene.py. ROPEWAY_TEST_DIR is this
Blender's folder in the run. A test timer plays the user through trigger files there: `allow-python` clicks the
sidebar switch, `enable` enables the extension again (after factory settings turned it off), `state` writes what
Blender holds, `stop` quits.
"""

import json
import os
import subprocess
import sys
import traceback

import addon_utils
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DIR = os.environ["ROPEWAY_TEST_DIR"]
MODULE = "bl_ext.user_default.dazblender_mcp"


def done(name, value=""):
    with open(os.path.join(DIR, name), "w", encoding="utf-8") as f:
        f.write(value)


def install():
    user = os.path.normcase(os.path.abspath(bpy.utils.resource_path("USER")))
    throwaway = os.environ.get("BLENDER_USER_RESOURCES")
    if not throwaway or not user.startswith(os.path.normcase(os.path.abspath(throwaway))):
        raise RuntimeError(f"refusing to install outside a throwaway profile: {user}")
    repo = bpy.utils.user_resource("EXTENSIONS", path="user_default", create=True)
    # the repository's extension, assembled by cargo xtask (plan item 36)
    subprocess.run(["cargo", "xtask", "build-blender-ext", "--out", repo], cwd=ROOT, check=True)
    enable()


def enable():
    errors = []
    addon_utils.enable(MODULE, default_set=True, handle_error=lambda ex: errors.append(repr(ex)))
    if errors or MODULE not in sys.modules:
        raise RuntimeError(f"enabling {MODULE} failed: {errors}")


def window_override():
    window = bpy.context.window_manager.windows[0]
    return {"window": window, "screen": window.screen}


def state():
    listen = sys.modules.get(MODULE + ".listen")
    listener = listen.state.get("listener") if listen else None
    return {"enabled": MODULE in bpy.context.preferences.addons, "listening": listener is not None,
            "file": bpy.data.filepath, "dirty": bpy.data.is_dirty,
            "objects": sorted(o.name for o in bpy.data.objects)}


def act(name):
    with bpy.context.temp_override(**window_override()):
        if name == "allow-python":
            bpy.ops.dbmcp.allow_python()  # the sidebar button the user clicks (rule B5)
            done("allow-python.done")
        elif name == "enable":
            enable()
            done("enable.done")
        elif name == "state":
            done("state.json", json.dumps(state()))
        elif name == "stop":
            bpy.ops.wm.quit_blender()


def test_timer():
    for name in ("allow-python", "enable", "state", "stop"):
        trigger = os.path.join(DIR, name)
        if os.path.exists(trigger):
            os.remove(trigger)
            try:
                act(name)
            except Exception:
                done(name + ".error", traceback.format_exc())
    return 0.2


def main():
    try:
        install()
        view = bpy.context.preferences.view  # this throwaway profile only:
        view.use_save_prompt = False  # quit without asking
        view.show_splash = False
        marker = bpy.data.objects.new("Other Marker", None)
        bpy.context.scene.collection.objects.link(marker)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DIR, "other.blend"), check_existing=False, copy=True)
        bpy.data.objects.remove(marker)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("First Marker", None))
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DIR, "first.blend"), check_existing=False)
        bpy.app.timers.register(test_timer, first_interval=0.5, persistent=True)  # survives the loads under test
        done("ready")
    except Exception:
        done("setup.error", traceback.format_exc())
        raise


main()
