# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 25 acceptance: pose and slider updates through send_to_blender with both programs open (heavy: one Daz
run with Genesis 9, and Blender 5.3, or 5.2 with --blender 5.2, started from its check; tests/daz/check_item25.py).

usage: python -I tests/daz/accept_item25.py [--bridge <repo>] [--blender 5.2|5.3]

As tests/daz/accept_item12.py (the same driver, install check and isolation; instance McItem25), with
tests/daz/check_item25.py. --bridge must hold DazBlenderBridge 0.3.0 or later (its Daz scripts and Blender extension).
Writes work/daz-runs/item25-<time>.json; exit 0 = everything passed, 3 = a Daz is open (never closed here).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import accept_item12  # noqa: E402
from accept_item2 import ROOT  # noqa: E402

CHECK = os.path.join(ROOT, "tests", "daz", "check_item25.py")


if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__)
        sys.exit(2)
    sys.exit(accept_item12.main(sys.argv[1:], CHECK, "25"))
