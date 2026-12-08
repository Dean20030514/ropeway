# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Exchange package format shared by the "Daz to Blender" and "Blender to Daz" plugins (format/SPEC.md).

Standard library only, Python 3.13 or later (Blender 5.2 and 5.3 ship 3.13). Modules import each other relatively so
the package can be bundled inside the Blender extension.
"""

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
