# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Daz drivers still in Python share: the plugin's paths, the daz-run command and the digest that tells
whether the installed plugin is this build.

Plan item 2's own driver and check became `cargo xtask accept daz 2` (xtask/src/accept/daz2.rs, plan item 37); this
stays until the last of tests/daz/accept_item*.py that import it is ported too.
"""

import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUILT = os.path.join(ROOT, "build", "daz-plugin", "Release", "dsp_DazBlenderMCP.dll")
INSTALLED = r"C:\Program Files\DAZ 3D\DAZStudio6\plugins\dsp_DazBlenderMCP.dll"
DRIVER = ["cargo", "xtask", "daz-run"]  # run with cwd=ROOT (plan item 36)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()
