# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""DazBlenderMCP's Python package: what the Blender extension ships besides its own folder, which the tests use too.
The server and the installer are dbmcp.exe (rust/, plan item 30), whose tool definitions are
protocol/tools-<app>.json (plan item 30.4).

- `mailbox`: the mailbox (protocol/SPEC.md), `mailbox.pyd`, built from the Rust mailbox crate (pyd/ and mailbox/,
  plan item 42): `cargo xtask check` puts a debug build here for the tests, `cargo xtask build-blender-ext` one into
  the extension. Load it with `load_mailbox()`, not at import time: background Blender must not load it unless it
  listens (`--command dbmcp`), and a failure to load is reported, not raised from the extension's registration.
- `pyrun`: running the user's Python (rule B5).
- Here: what the tools answer with, `ToolError`, `text()` and `image()`, which need no mailbox.

Standard library only, Python 3.13 (Blender 5.2/5.3): relative imports only, no `bpy`.
"""

import os

__version__ = "0.2.0"

BUILD_FILE = "mailbox.build"  # written by `cargo xtask build-blender-ext`: the build of the mailbox.pyd next to it
RESTART = "Restart Blender to finish updating DazBlenderMCP"
BLOCKED = "Windows did not load DazBlenderMCP's mailbox.pyd (Smart App Control or an antivirus may block it)"
MISSING = "DazBlenderMCP's mailbox.pyd is missing: install the extension again"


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


class MailboxUnavailable(Exception):
    """mailbox.pyd cannot be used in this process; `note` says what the user can do (RESTART, BLOCKED or MISSING),
    and the message what happened."""

    def __init__(self, note, detail):
        super().__init__(f"{note}: {detail}")
        self.note = note
        self.detail = detail


def expected_build(folder=None):
    """The build that BUILD_FILE in `folder` (default: this package) names, or None when there is none (the
    repository's src/dbmcp, whose module `cargo xtask check` builds)."""
    path = os.path.join(folder or os.path.dirname(os.path.abspath(__file__)), BUILD_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def check_build(module, expected):
    """None when `module` (mailbox.pyd as loaded) is the build `expected` names, else what to do about it."""
    if expected is None or getattr(module, "BUILD", None) == expected:
        return None
    return MailboxUnavailable(RESTART, f"the loaded mailbox module is build {getattr(module, 'BUILD', None)}, the "
                                       f"installed one {expected}")


def load_mailbox():
    """mailbox.pyd, loaded on first use. Raises MailboxUnavailable when it cannot load, or when the one this process
    has loaded is not the build installed next to this file: an extension updated without restarting Blender, whose
    process keeps the old module (Windows does not unload it)."""
    try:
        from . import mailbox
    except ModuleNotFoundError as e:
        raise MailboxUnavailable(MISSING, f"{type(e).__name__}: {e}") from e
    except ImportError as e:
        # PyO3 refuses a second initialisation in one process: the old module of an update is still loaded
        note = RESTART if "initialized once" in str(e) else BLOCKED
        raise MailboxUnavailable(note, f"{type(e).__name__}: {e}") from e
    problem = check_build(mailbox, expected_build())
    if problem is not None:
        raise problem
    return mailbox
