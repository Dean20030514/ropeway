# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""DazBlenderMCP's Python modules: what the Blender extension ships (`records`, `mailbox`, `pyrun`), which the tests'
fake apps use too. The server and the installer are dbmcp.exe (rust/, plan item 30), whose tool definitions are
protocol/tools-<app>.json (plan item 30.4).

Standard library only. `records`, `mailbox` and `pyrun` also run inside Blender (Python 3.13): relative imports only,
no `bpy`.
"""

__version__ = "0.2.0"
