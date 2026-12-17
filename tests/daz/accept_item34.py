# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 34 acceptance: Blender's cameras to Daz Studio, with a figure and alone, with both programs open
(heavy: one Daz run with Genesis 9, and Blender 5.3, or 5.2 with --blender 5.2, started from its check;
tests/daz/check_item34.py).

usage: python -I tests/daz/accept_item34.py [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]

As tests/daz/accept_item12.py (the same driver, install check and isolation; instance McItem34), with
tests/daz/check_item34.py. --bridge must hold DazBlenderBridge 0.4.0 or later (plan_cameras, the loader's cameras and
camera options): use a committed snapshot, such as `git archive`, when its working tree is being changed. Add
--repo-scripts until the installed plugin is built from plan item 34 or later (its compiled-in tool script loads no
cameras of its own accord). Writes work/daz-runs/item34-<time>.json; exit 0 = everything passed, 3 = a Daz is open
(never closed here).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import accept_item12  # noqa: E402
from accept_item2 import ROOT  # noqa: E402

CHECK = os.path.join(ROOT, "tests", "daz", "check_item34.py")


if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__)
        sys.exit(2)
    sys.exit(accept_item12.main(sys.argv[1:], CHECK, "34"))
