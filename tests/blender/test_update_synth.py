# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 71: Ropeway enabled, and updated while Blender runs.

1. Enabled, it works; in a Blender started again with the saved preferences `--command ropeway` exits with 0; disabling
   takes everything back.
2. Updated while Blender runs, by Blender's own installer: the new files are there, the module of the version before is
   still loaded, and the extension registers its preferences and a notice only, which asks for a restart. The other
   version's module is this one with another BUILD.

Run: cargo xtask blender-run --version all tests/blender/test_update_synth.py
No Daz content involved.
"""

import os
import subprocess
import sys
import tempfile
import zipfile

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)

MODULE = _ext.MODULE


def enable(module):
    errors = []
    addon_utils.enable(module, default_set=True, handle_error=lambda e: errors.append(f"{type(e).__name__}: {e}"))
    return errors


def disable(module):
    errors = []
    addon_utils.disable(module, default_set=True, handle_error=lambda e: errors.append(f"{type(e).__name__}: {e}"))
    return errors


def problem():
    return tuple(sys.modules[MODULE]._problem)


def has_operator():
    return bpy.types.Operator.bl_rna_get_subclass_py("IMPORT_SCENE_OT_dbb_package") is not None


def works():
    """Ropeway registered everything: its import operator and all the panels."""
    return problem()[0] is None and has_operator() and \
        hasattr(bpy.types, "VIEW3D_PT_dbb_link") and hasattr(bpy.types, "VIEW3D_PT_dbmcp") and \
        not hasattr(bpy.types, "VIEW3D_PT_ropeway_notice")


def idle(what):
    return problem()[0] == what and not hasattr(bpy.types, "VIEW3D_PT_dbb_link") and \
        not hasattr(bpy.types, "VIEW3D_PT_dbmcp") and hasattr(bpy.types, "VIEW3D_PT_ropeway_notice") and \
        MODULE in bpy.context.preferences.addons


def started_again():
    """A new Blender on this profile with the saved preferences: (exit code, output) of `--command ropeway`."""
    got = subprocess.run([bpy.app.binary_path, "--command", "ropeway", "--max-seconds", "0.5"], capture_output=True,
                         timeout=60)
    return got.returncode, (got.stdout + got.stderr).decode("utf-8", "replace")


def package(folder, name, build=None):
    """A zip of the assembled extension, as `cargo xtask build-blender-ext --zip` makes one; with `build`, its module
    and build file name that build."""
    source, path = os.environ["ROPEWAY_EXTENSION"], os.path.join(folder, name)
    with open(os.path.join(source, "dbb_format.build"), encoding="utf-8") as f:
        real = f.read().strip()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, folders, files in os.walk(source):
            folders[:] = [d for d in folders if d != "__pycache__"]
            for name in files:
                full = os.path.join(root, name)
                with open(full, "rb") as f:
                    data = f.read()
                if build and name in (_ext.MODULE_FILE, "dbb_format.build"):
                    if len(build) != len(real) or real.encode() not in data:
                        raise RuntimeError(f"{name} does not name its build {real}")
                    data = data.replace(real.encode(), build.encode())
                z.writestr(os.path.relpath(full, source).replace("\\", "/"), data)
    return path, real


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    repo = _ext.user_repository()

    # 1. enabled, saved, and Blender started again
    _ext.copy_extension(repo)
    info["errors"] = enable(MODULE)
    checks["works"] = not info["errors"] and works()
    bpy.ops.wm.save_userpref()
    code, out = started_again()
    info["start"] = [code, out[-600:]]
    checks["start_serves"] = code == 0 and "Restart Blender" not in out  # the negative control of the start below
    info["disable_errors"] = disable(MODULE)
    checks["disables_whole"] = not info["disable_errors"]  # what stays would stop the next start

    # 2. updated while Blender runs, by Blender's installer
    with tempfile.TemporaryDirectory() as tmp:
        same, real = package(tmp, "same.zip")
        newer = "0.5.1-" + "0123456789abcdef"
        other, _ = package(tmp, "other.zip", newer)
        for name, path in (("same", same), ("other", other)):
            info[name + "_install"] = sorted(bpy.ops.extensions.package_install_files(
                filepath=path, repo="user_default", enable_on_install=True))
            info[name + "_problem"] = list(problem())
        with open(os.path.join(repo, "ropeway", "dbb_format.build"), encoding="utf-8") as f:
            installed = f.read().strip()
        checks["update_installed"] = installed == newer
        checks["same_works"] = info["same_problem"] == [None, ""]
        checks["other_asks_restart"] = idle(sys.modules[MODULE].RESTART)
        checks["other_says_which"] = problem()[1] == f"compiled module {real}, installed {newer}"
        # disabled and enabled again: still the module of before
        info["still_errors"] = disable(MODULE) + enable(MODULE)
        checks["still_asks_restart"] = not info["still_errors"] and idle(sys.modules[MODULE].RESTART)
        bpy.ops.wm.save_userpref()
        code, out = started_again()
        info["updated_start"] = [code, out[-600:]]
        checks["updated_start_serves"] = code == 0 and "Restart Blender" not in out
        info["folders"] = sorted(os.listdir(repo))
    _ext.finish(args, checks, info)


main()
