# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan items 29.1 and 29.4: the extension with its compiled module dbb_format (dbb_format.pyd or dbb_format.abi3.so).

A module that does not load (a file of garbage, as when Smart App Control blocks it, or no file) makes enabling fail
with Ferry's message naming the reason, and nothing of the extension past the package is imported. The real module
then loads from the extension's own folder (not from src/), its modules are where the Python modules were, and the
extension survives being disabled and enabled again in one session (the module stays loaded; Python hands it back).

Run: cargo xtask blender-run --version all tests/blender/test_core_load.py
No Daz content involved.
"""

import os
import sys

import addon_utils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)

MODULE = _ext.MODULE


def enable():
    errors = []
    addon_utils.enable(MODULE, default_set=True, handle_error=errors.append)
    return errors


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    repo = _ext.user_repository()

    # 1. a module that does not load: a file of garbage, then no file
    for case in ("broken", "missing"):
        path = os.path.join(_ext.copy_extension(repo), _ext.MODULE_FILE)
        if case == "broken":
            with open(path, "wb") as f:
                f.write(b"not a library" * 100)
        else:
            os.remove(path)
        errors = enable()
        info[case + "_errors"] = [f"{type(e).__name__}: {e}" for e in errors]
        message = str(errors[0]) if errors else ""
        checks[case + "_refused"] = bool(errors) and isinstance(errors[0], ImportError) and MODULE not in sys.modules
        checks[case + "_says_why"] = message.startswith("Ferry's compiled module (dbb_format) did not load:") and \
            "Smart App Control" in message and sys.platform in message and "circular" not in message
        checks[case + "_imports_nothing_else"] = not any(m.startswith(MODULE + ".") for m in sys.modules)
        addon_utils.disable(MODULE, default_set=True)
        for m in [m for m in sys.modules if m == MODULE or m.startswith(MODULE + ".")]:
            del sys.modules[m]

    # 2. the real module, from the extension's folder
    dest = _ext.copy_extension(repo)
    errors = enable()
    info["errors"] = [f"{type(e).__name__}: {e}" for e in errors]
    checks["enabled"] = not errors and MODULE in sys.modules
    if checks["enabled"]:
        module = sys.modules[MODULE + ".dbb_format"]
        info["module"] = module.__file__
        checks["module_from_extension"] = os.path.normcase(module.__file__) == \
            os.path.normcase(os.path.join(dest, _ext.MODULE_FILE))
        axes = sys.modules[MODULE + ".dbb_format.axes"]
        checks["modules_registered"] = all(
            sys.modules.get(f"{MODULE}.dbb_format.{n}") is getattr(module, n) for n in module.MODULES) and \
            axes.__name__ == MODULE + ".dbb_format.axes" and not hasattr(axes, "__file__")
        checks["works"] = axes.point_to_blender((100, 0, 0)) == (1.0, 0.0, 0.0)
        # the copy in src/ (tests import dbb_format from there) is another file, loaded beside it
        import dbb_format  # noqa: PLC0415
        checks["src_copy_separate"] = dbb_format is not module and dbb_format.axes is not axes

        # 3. disabled and enabled again in this session
        addon_utils.disable(MODULE, default_set=True)
        errors = enable()
        info["reenable_errors"] = [f"{type(e).__name__}: {e}" for e in errors]
        again = sys.modules.get(MODULE + ".dbb_format.axes")
        checks["reenabled"] = not errors and again is not None and \
            again.point_to_blender((0, 100, 0)) == (0.0, 0.0, 1.0)
    _ext.finish(args, checks, info)


main()
