# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared test setup: puts build/python/, where `cargo xtask check` builds the module dbb_format, on sys.path (tests run
with `python -I`, which leaves it off). The check scripts of tests/blender (Blender's Python, through _ext.py) import it
too."""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "build", "python")
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def carried(rec, p):
    """Daz: rest point p (cm, figure rest space) under a bone's record [m11..m34, ox, oy, oz]."""
    m, o = rec[:12], rec[12:15]
    d = [p[0] - o[0], p[1] - o[1], p[2] - o[2]]
    return [m[4 * r] * d[0] + m[4 * r + 1] * d[1] + m[4 * r + 2] * d[2] + m[4 * r + 3] for r in range(3)]
