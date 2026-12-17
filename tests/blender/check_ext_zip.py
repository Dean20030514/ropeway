# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 29, every batch: the extension zip installs and works. Installs the newest dist/dbb_bridge-*.zip (made
by `python -I tools/build_blender_ext.py --zip`) into the run's temporary profile with Blender's own operator, enables
it, and checks that dbb_format's compiled module loads from there, its submodules are registered under their old
names with no .py left for them, and they work.

Run: cargo xtask blender-run --version all tests/blender/check_ext_zip.py   (exit 0 = installed and working)
"""

import glob
import importlib
import json
import os
import sys

import addon_utils
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXT = "bl_ext.user_default.dbb_bridge"


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    zips = sorted(glob.glob(os.path.join(ROOT, "dist", "dbb_bridge-*.zip")), key=os.path.getmtime)
    user = os.environ.get("BLENDER_USER_RESOURCES", "")
    info = {"zip": zips[-1] if zips else None, "profile": user}
    checks = {"zip_built": bool(zips), "temporary_profile": bool(user) and os.path.normcase(
        bpy.utils.resource_path("USER")).startswith(os.path.normcase(user))}
    if all(checks.values()):
        bpy.ops.extensions.package_install_files(repo="user_default", filepath=info["zip"], enable_on_install=True)
        checks["enabled"] = addon_utils.check(EXT)[1]
        pkg = importlib.import_module(EXT + ".dbb_format")
        core = pkg._core
        folder = os.path.dirname(pkg.__file__)
        info["core"] = core.__file__
        info["modules"] = list(core.MODULES)
        checks["core_from_profile"] = os.path.normcase(core.__file__).startswith(os.path.normcase(user))
        checks["registered"] = all(sys.modules.get(f"{EXT}.dbb_format.{m}") is getattr(core, m) for m in core.MODULES)
        checks["no_py_left"] = not any(os.path.exists(os.path.join(folder, m + ".py")) for m in core.MODULES)
        axes = importlib.import_module(EXT + ".dbb_format.axes")
        formula = importlib.import_module(EXT + ".dbb_format.formula")
        schema = importlib.import_module(EXT + ".dbb_format.schema")
        back = axes.point_to_daz(axes.point_to_blender((1, 2, 3)))
        checks["works"] = (all(abs(a - b) < 1e-9 for a, b in zip(back, (1, 2, 3)))
                           and type(formula.segments([[0, 0], [1, 1]], "linear")[0]) is tuple
                           and schema.is_compatible(schema.FORMAT_VERSION))
    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    print(json.dumps(result, indent=1))
    if "--result" in args:  # what cargo xtask blender-run reads
        with open(args[args.index("--result") + 1], "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
