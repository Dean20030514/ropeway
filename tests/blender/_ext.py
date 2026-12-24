# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared setup for Blender test scripts: install the extension into the run's throwaway user profile.

cargo xtask blender-run gives every run a temporary BLENDER_USER_RESOURCES, so the "user_default" extension repository
here is never the user's own.
"""

import importlib
import json
import os
import shutil
import sys
import tempfile

import addon_utils
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# the only places a test's "Blender to Daz" export may write: never a Daz library of the user's, even when a package
# lists Daz Studio's real content directories (plan item 12.2: exports then save into the first that exists)
WRITE_ROOTS = (os.path.join(ROOT, "work"), tempfile.gettempdir())


def may_write(path):
    p = os.path.normcase(os.path.abspath(path))
    return any(p == os.path.normcase(os.path.abspath(r)) or p.startswith(os.path.normcase(os.path.abspath(r)) + os.sep)
               for r in WRITE_ROOTS)


def _guard_writes(exporter):
    """Wrap exporter.write_export, which every export to Daz (morphs, poses, maps, clothing) goes through, so it
    refuses any path outside WRITE_ROOTS before writing anything."""
    real = exporter.write_export
    if getattr(real, "dbb_guarded", False):
        return

    def guarded(files, manifest, package_dir):
        outside = [p for p in [package_dir] + [path for path, _data in files] if not may_write(p)]
        if outside:
            raise RuntimeError(f"test refuses to write outside work/ and the temp folder: {outside[:3]}")
        return real(files, manifest, package_dir)

    guarded.dbb_guarded = True
    exporter.write_export = guarded
sys.path.insert(0, os.path.join(ROOT, "build", "python"))
sys.path.append(os.path.join(ROOT, "tests"))  # _support and _synth (after the rest: their names shadow none)

EXT_ID = "ropeway"  # xtask/src/blender_ext.rs ID
MODULE = "bl_ext.user_default." + EXT_ID
# the compiled module dbb_format inside the extension, on this platform (xtask/src/pymodule.rs file_name)
MODULE_FILE = "dbb_format.pyd" if sys.platform == "win32" else "dbb_format.abi3.so"
# ROPEWAY_TEST_INSTALLED=1 (cargo xtask blender-run with ROPEWAY_BLENDER_PROFILES): the release installer put the extension into
# this profile; use that copy, never the repository's. Whether the preferences enabled it is read before any test
# script resets them (read_factory_settings).
INSTALLED_MODE = os.environ.get("ROPEWAY_TEST_INSTALLED") == "1"
ENABLED_AT_START = MODULE in bpy.context.preferences.addons
_ASSEMBLED = []  # the repositories install() assembled the extension into in this process


def script_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}


def user_repository():
    """The temporary profile's "user_default" extension repository; refuses outside a temporary profile."""
    user = bpy.utils.resource_path("USER")
    if not os.environ.get("BLENDER_USER_RESOURCES") or not os.path.normcase(user).startswith(
            os.path.normcase(os.environ["BLENDER_USER_RESOURCES"])):
        raise RuntimeError(f"refusing to install outside a temporary user profile: {user}")
    return bpy.utils.user_resource("EXTENSIONS", path="user_default", create=True)


def copy_extension(repo):
    """Copy the extension cargo xtask blender-run assembled (ROPEWAY_EXTENSION) into `repo`, replacing an older copy;
    the copy's folder."""
    source = os.environ.get("ROPEWAY_EXTENSION", "")
    if os.path.basename(source) != EXT_ID or not os.path.isfile(os.path.join(source, "blender_manifest.toml")):
        raise RuntimeError(f"ROPEWAY_EXTENSION is not an assembled extension: {source!r} (run with cargo xtask blender-run)")
    dest = os.path.join(repo, EXT_ID)
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(source, dest)
    return dest


def install():
    """Copy the assembled extension into the temporary user repository, enable it, return its importer module."""
    repo = user_repository()
    if INSTALLED_MODE:
        if not os.path.isfile(os.path.join(repo, EXT_ID, "blender_manifest.toml")):
            raise RuntimeError(f"installed mode: no {EXT_ID} in {repo}")
    elif repo not in _ASSEMBLED:
        # once per process: Windows keeps the loaded dbb_format.pyd locked, so copying again (scripts that start fresh
        # with read_factory_settings) could not replace it; the tree does not change during a run
        copy_extension(repo)
        _ASSEMBLED.append(repo)
    errors = []
    addon_utils.enable(MODULE, default_set=True, handle_error=lambda ex: errors.append(repr(ex)))
    if errors or MODULE not in sys.modules:
        raise RuntimeError(f"enabling {MODULE} failed: {errors}")
    loaded = os.path.normcase(os.path.abspath(sys.modules[MODULE].__file__ or ""))
    if not loaded.startswith(os.path.normcase(os.path.abspath(repo))):
        raise RuntimeError(f"{MODULE} came from {loaded}, not from {repo}")
    _guard_writes(importlib.import_module(MODULE + ".exporter"))
    return importlib.import_module(MODULE + ".importer")


def record_imports():
    """What the extension answers Daz Studio's requests from now on, a list that grows: {"id", "ok", "message",
    "warnings"}, as in the reply, which Daz Studio's side takes away. Call before listen.start()."""
    link = importlib.import_module(MODULE + ".link")
    answers, real = [], link.import_request

    def record(request):
        ok, message, warnings = real(request)
        answers.append({"id": request["id"], "ok": ok, "message": message, "warnings": warnings})
        return ok, message, warnings

    link.import_request = record
    return answers


def write_result(path, result):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)


def finish(args, checks, info, *also):
    """Write the result cargo xtask blender-run reads (and the same to every path in `also`); raise if a check failed."""
    result = {"ok": bool(checks) and all(checks.values()), "checks": checks, "info": info,
              "blender": bpy.app.version_string}
    for path in (args["result"], *also):
        write_result(path, result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")
    return result
