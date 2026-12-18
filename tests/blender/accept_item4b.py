# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Python checks built on plan item 4b's Blender driver still import (plan item 37: the driver is
`cargo xtask accept blender 4b`, xtask/src/accept/blender4b.rs): diff() of two scene states and stat_or_none(). Used by
tests/daz/check_item12.py (what items 19 and 24 still take from it) until those are Rust too; this file goes with it.
"""

import os


def diff(a, b, path=""):
    """Where two states differ, as short lines."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}{k}: {'only after' if k not in a else 'only before'}")
            else:
                out += diff(a[k], b[k], f"{path}{k}.")
        return out
    return [] if a == b else [f"{path[:-1]}: {a!r} -> {b!r}"]


def stat_or_none(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None
