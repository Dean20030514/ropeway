# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""DazBlenderMCP installer, at the root of the release package: install.cmd and uninstall.cmd run it with a Python 3.13
or newer. python -I install.py [install|uninstall|status] [--help]
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "server"))

from dbmcp.installer import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(package=HERE))
