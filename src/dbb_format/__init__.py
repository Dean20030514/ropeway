# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Exchange package format shared by the "Daz to Blender" and "Blender to Daz" plugins (format/SPEC.md).

Python 3.13 or later (Blender 5.2 and 5.3 ship 3.13), the standard library and the compiled module `_core`. Modules
import each other relatively so the package can be bundled inside the Blender extension. Some modules are Rust (plan
item 29): `_core`, built from crates/dbb-format-py by `cargo xtask pymodule` (`cargo xtask check` runs it first),
holds them, and they are registered here under their old names (`dbb_format.axes`, ...) before anything imports them.
"""

import sys as _sys

try:
    from . import _core
except ImportError as _e:
    # name: Blender's addon_utils.enable reads it (it fails on None)
    raise ImportError(
        f"Ferry's compiled module (dbb_format._core) did not load: {str(_e).rstrip('.。')}. It is built for 64-bit "
        f"Windows and Linux (this is {_sys.platform}); on Windows, Smart App Control or an antivirus may block it "
        f"(README).", name=_e.name or f"{__name__}._core", path=_e.path) from _e

for _name in _core.MODULES:
    _module = getattr(_core, _name)
    _module.__name__ = f"{__name__}.{_name}"
    _sys.modules[_module.__name__] = _module
    globals()[_name] = _module
del _name, _module

from .schema import FORMAT, FORMAT_VERSION, is_compatible, validate_manifest, validate_object, validate_package_data
from .package import Package, PackageError, new_manifest, read_package, write_package

__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "Package",
    "PackageError",
    "is_compatible",
    "new_manifest",
    "read_package",
    "validate_manifest",
    "validate_object",
    "validate_package_data",
    "write_package",
]
