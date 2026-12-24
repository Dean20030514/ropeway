# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""The tools AI assistants call through the MCP server (mcp/protocol/SPEC.md rules B3 to B22; tools.py lists them), whose
definitions are mcp/protocol/tools-blender.json.

Here: what the tools answer with, `ToolError`, `text()` and `image()`. This file and pyrun.py (running the user's
Python, rule B5) need no Blender, and mcp's tests import them from here: standard library only, Python 3.13.
"""


class ToolError(Exception):
    """Raised by a tool handler: the reply carries `code` (an Error code) and `message`."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def text(value):
    """A text Content block."""
    return {"type": "text", "text": str(value)}


def image(file, mime_type="image/png"):
    """An image Content block naming a file the handler wrote into `call.results_dir()`."""
    return {"type": "image", "file": file, "mime_type": mime_type}
