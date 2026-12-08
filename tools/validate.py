# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Validate an exchange package folder: python -I tools/validate.py <folder> [--strict]

Exit code 0 = valid, 1 = invalid (problems printed), 2 = usage error.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from dbb_format import PackageError, read_package  # noqa: E402


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print("usage: python -I tools/validate.py <package folder> [--strict]")
        return 2
    try:
        pkg = read_package(args[0], strict="--strict" in argv)
    except PackageError as e:
        print(e)
        return 1
    m = pkg.manifest
    print(f"valid: {m['direction']}, format {m['format_version']}, {len(m['objects'])} objects, "
          f"{len(m['assets'])} assets")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
