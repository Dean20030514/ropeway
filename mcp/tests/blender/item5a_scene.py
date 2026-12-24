# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5a live checks, inside Blender: install this repository's extension and DazBlenderBridge's into this run's
throwaway profile, enable both, then listen as a user's Blender would.

Started by the Blender drivers of plan items 5a to 5d (`cargo xtask accept blender 5a`, xtask/src/accept/blender5.rs) and
the Daz checks that start a Blender (xtask/src/accept/daz12.rs, daz19.rs) only: they set a temporary
BLENDER_USER_RESOURCES, a scratch ROPEWAY_MAILBOX and ROPEWAY_BRIDGE_REPO; this script refuses to install anywhere else:
  blender --factory-startup --no-window-focus --python item5a_scene.py
ROPEWAY_TEST_DIR is this Blender's folder in the run. A test timer plays the user through trigger files in that folder:
`allow-python` clicks the sidebar switch, `stop` quits Blender.
Rule: protocol/SPEC.md B13 (named by xtask/src/accept/blender5a.rs, which checks what this script sets up).
"""

import json
import os
import subprocess
import sys
import tomllib
import traceback

import addon_utils
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DIR = os.environ["ROPEWAY_TEST_DIR"]
BRIDGE_REPO = os.environ["ROPEWAY_BRIDGE_REPO"]
MODULE = "bl_ext.user_default.dazblender_mcp"
BRIDGE_MODULE = "bl_ext.user_default.dbb_bridge"


def install():
    """Copy both assembled extensions into the throwaway user repository and enable them."""
    user = os.path.normcase(os.path.abspath(bpy.utils.resource_path("USER")))
    throwaway = os.environ.get("BLENDER_USER_RESOURCES")
    if not throwaway or not user.startswith(os.path.normcase(os.path.abspath(throwaway))):
        raise RuntimeError(f"refusing to install outside a throwaway profile: {user}")
    mailbox = os.environ.get("ROPEWAY_MAILBOX", "")
    if not os.path.normcase(os.path.abspath(mailbox)).startswith(os.path.normcase(os.path.join(ROOT, "work", ""))):
        raise RuntimeError(f"ROPEWAY_MAILBOX must be a scratch folder of this run, not {mailbox!r}")
    repo = bpy.utils.user_resource("EXTENSIONS", path="user_default", create=True)
    # the repository's extension, assembled by cargo xtask (plan item 36)
    subprocess.run(["cargo", "xtask", "build-blender-ext", "--out", repo], cwd=ROOT, check=True)
    # DazBlenderBridge's, assembled by its own cargo xtask (its plan item 25.2). ..\bridge is in this repository's
    # Cargo workspace (root plan item 56); a --bridge snapshot elsewhere builds into its own target folder, as
    # bridge_cargo in xtask/src/accept/blender5.rs has it
    env = dict(os.environ)
    ours = os.path.join(os.path.dirname(ROOT), "bridge")
    if os.path.normcase(os.path.realpath(BRIDGE_REPO)) != os.path.normcase(os.path.realpath(ours)):
        env["CARGO_TARGET_DIR"] = os.path.join(BRIDGE_REPO, "target")
    subprocess.run(["cargo", "xtask", "build-blender-ext", "--out", repo], cwd=BRIDGE_REPO, env=env, check=True)
    for module in (MODULE, BRIDGE_MODULE):
        errors = []
        addon_utils.enable(module, default_set=True, handle_error=lambda ex: errors.append(repr(ex)))
        if errors or module not in sys.modules:
            raise RuntimeError(f"enabling {module} failed: {errors}")


def window_override():
    window = bpy.context.window_manager.windows[0]
    for area in window.screen.areas:
        if area.type == "VIEW_3D":
            region = next(r for r in area.regions if r.type == "WINDOW")
            return {"window": window, "screen": window.screen, "area": area, "region": region}
    return {"window": window, "screen": window.screen}


def done(name, value=""):
    with open(os.path.join(DIR, name), "w", encoding="utf-8") as f:
        f.write(value)


def test_timer():
    for name in ("allow-python", "stop"):
        trigger = os.path.join(DIR, name)
        if not os.path.exists(trigger):
            continue
        os.remove(trigger)
        try:
            with bpy.context.temp_override(**window_override()):
                if name == "allow-python":
                    bpy.ops.dbmcp.allow_python()  # the sidebar button the user clicks
                    done("allow-python.done")
                else:
                    bpy.ops.wm.quit_blender()
        except Exception:
            done(name + ".error", traceback.format_exc())
    return 0.2


def main():
    try:
        install()
        view = bpy.context.preferences.view  # this throwaway profile only:
        view.use_save_prompt = False  # quit without asking
        view.show_splash = False
        schema = sys.modules[BRIDGE_MODULE + ".dbb_format.schema"]
        if not bpy.app.background:
            with bpy.context.temp_override(**window_override()):
                bpy.ops.ed.undo_push(message="item5a scene")
            bpy.app.timers.register(test_timer, first_interval=0.5, persistent=True)
        repo = bpy.utils.user_resource("EXTENSIONS", path="user_default")
        with open(os.path.join(repo, "dbb_bridge", "blender_manifest.toml"), "rb") as f:
            bridge_version = tomllib.load(f).get("version")
        truth = {"pid": os.getpid(), "version": bpy.app.version_string, "bridge_module": BRIDGE_MODULE,
                 "bridge_format_version": schema.FORMAT_VERSION, "bridge_version": bridge_version}
        with open(os.path.join(DIR, "truth.json"), "w", encoding="utf-8") as f:
            json.dump(truth, f, ensure_ascii=False, indent=1)
    except Exception:
        done("setup.error", traceback.format_exc())
        raise


main()
