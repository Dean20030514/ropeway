"""Shared setup for Blender test scripts: install the extension into the run's throwaway user profile.

tools/blender_run.py gives every run a temporary BLENDER_USER_RESOURCES, so the "user_default" extension repository
here is never the user's own.
"""

import importlib
import json
import os
import sys

import addon_utils
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "src"))

import build_blender_ext  # noqa: E402

MODULE = "bl_ext.user_default." + build_blender_ext.EXT_ID
# DBB_TEST_INSTALLED=1 (tools/blender_run.py with DBB_BLENDER_PROFILES): the release installer put the extension into
# this profile; use that copy, never the repository's. Whether the preferences enabled it is read before any test
# script resets them (read_factory_settings).
INSTALLED_MODE = os.environ.get("DBB_TEST_INSTALLED") == "1"
ENABLED_AT_START = MODULE in bpy.context.preferences.addons


def script_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}


def install():
    """Copy the assembled extension into the temporary user repository, enable it, return its importer module."""
    user = bpy.utils.resource_path("USER")
    if not os.environ.get("BLENDER_USER_RESOURCES") or not os.path.normcase(user).startswith(
            os.path.normcase(os.environ["BLENDER_USER_RESOURCES"])):
        raise RuntimeError(f"refusing to install outside a temporary user profile: {user}")
    repo = bpy.utils.user_resource("EXTENSIONS", path="user_default", create=True)
    if INSTALLED_MODE:
        if not os.path.isfile(os.path.join(repo, build_blender_ext.EXT_ID, "blender_manifest.toml")):
            raise RuntimeError(f"installed mode: no {build_blender_ext.EXT_ID} in {repo}")
    else:
        build_blender_ext.assemble(repo)
    errors = []
    addon_utils.enable(MODULE, default_set=True, handle_error=lambda ex: errors.append(repr(ex)))
    if errors or MODULE not in sys.modules:
        raise RuntimeError(f"enabling {MODULE} failed: {errors}")
    loaded = os.path.normcase(os.path.abspath(sys.modules[MODULE].__file__ or ""))
    if not loaded.startswith(os.path.normcase(os.path.abspath(repo))):
        raise RuntimeError(f"{MODULE} came from {loaded}, not from {repo}")
    return importlib.import_module(MODULE + ".importer")


def write_result(path, result):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
