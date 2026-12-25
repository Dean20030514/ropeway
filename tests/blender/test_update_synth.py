# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 71: when Ropeway is enabled but does nothing until something is put right.

1. One of the two extensions it replaces is enabled (a stand-in with Ferry's id and one of its operators): Ropeway
   registers its preferences and the notice only, says which one, and takes nothing from it; once that one is disabled,
   Ropeway works after being enabled again. Both enabled in the saved preferences, in either order, and Blender started
   again: the same, and `--command ropeway` exits with 1.
2. Updated while Blender runs, by Blender's own installer: the new files are there, the module of the version before is
   still loaded, and the extension asks for a restart. The other version's module is this one with another BUILD.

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
OLD = "bl_ext.user_default.dbb_bridge"
OLD_SOURCE = '''
import bpy


class IMPORT_SCENE_OT_dbb_package(bpy.types.Operator):
    bl_idname = "import_scene.dbb_package"
    bl_label = "The old extension's"

    def execute(self, _context):
        return {"FINISHED"}


def register():
    bpy.utils.register_class(IMPORT_SCENE_OT_dbb_package)


def unregister():
    bpy.utils.unregister_class(IMPORT_SCENE_OT_dbb_package)
'''


def write_old(repo):
    folder = os.path.join(repo, "dbb_bridge")
    os.makedirs(folder)
    with open(os.path.join(folder, "__init__.py"), "w", encoding="utf-8") as f:
        f.write(OLD_SOURCE)
    with open(os.path.join(folder, "blender_manifest.toml"), "w", encoding="utf-8") as f:
        f.write('schema_version = "1.0.0"\nid = "dbb_bridge"\nversion = "0.4.0"\nname = "Ferry"\ntagline = "Stand-in"\n'
                'maintainer = "x"\ntype = "add-on"\nblender_version_min = "5.2.0"\n'
                'license = ["SPDX:GPL-3.0-or-later"]\n')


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


def operator_label():
    """The label of the registered import operator, None without one."""
    cls = bpy.types.Operator.bl_rna_get_subclass_py("IMPORT_SCENE_OT_dbb_package")
    return cls.bl_label if cls else None


def works():
    """Ropeway registered everything: its import operator and all the panels."""
    return problem()[0] is None and operator_label() not in (None, "The old extension's") and \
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
    ropeway_labels = {}

    # 1a. the old extension enabled first
    write_old(repo)
    _ext.copy_extension(repo)
    info["old_errors"] = enable(OLD)
    info["beside_old_errors"] = enable(MODULE)
    package_module = sys.modules[MODULE]
    checks["beside_old_idle"] = not info["old_errors"] and not info["beside_old_errors"] and \
        idle(package_module.REPLACES) and problem()[1] == "Ferry"
    checks["beside_old_keeps_it"] = operator_label() == "The old extension's"
    checks["beside_old_no_listener"] = MODULE + ".listen" not in sys.modules
    bpy.ops.wm.save_userpref()
    code, out = started_again()
    info["old_first_start"] = [code, out[-600:]]
    checks["old_first_start_refuses"] = code == 1 and out.count("Ropeway replaces these extensions") == 1 and \
        "restart Blender: Ferry" in out
    # the old one gone: enabled again, Ropeway works
    info["old_gone_errors"] = disable(OLD) + disable(MODULE) + enable(MODULE)
    checks["old_gone_works"] = not info["old_gone_errors"] and works()
    ropeway_labels["alone"] = operator_label()
    bpy.ops.wm.save_userpref()
    code, out = started_again()
    info["alone_start"] = [code, out[-600:]]
    checks["alone_start_serves"] = code == 0 and "replaces these" not in out  # the negative control of the two starts

    # 1b. the old one enabled after Ropeway: Blender gives it the operators (no error); the next start asks
    info["old_later_errors"] = enable(OLD)
    ropeway_labels["old_later"] = operator_label()
    bpy.ops.wm.save_userpref()
    code, out = started_again()
    info["old_later_start"] = [code, out[-600:]]
    checks["old_later_start_refuses"] = code == 1 and "Ropeway replaces these extensions" in out
    info["old_later_disable_errors"] = disable(OLD) + disable(MODULE)
    checks["disables_whole_after_old"] = not info["old_later_disable_errors"]  # what stays would stop the next start
    info["labels"] = ropeway_labels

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
