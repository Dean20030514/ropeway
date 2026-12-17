# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared test setup: puts src/ on sys.path (tests run with `python -I`, which leaves it off)."""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
TESTS = os.path.join(ROOT, "tests")
for _p in (SRC, TESTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dbmcp import mailbox  # noqa: E402
from fakeapp import PROGRAMS  # noqa: E402

# dbmcp.exe, the server and the installer (plan item 30): DBMCP_EXE, else the debug build `cargo xtask check` makes
EXE = os.environ.get("DBMCP_EXE") or os.path.join(ROOT, "build", "rust", "debug", "dbmcp.exe")


def assemble_extension(out):
    """`cargo xtask build-blender-ext --out <out>` (plan item 36): the assembled extension's folder. DBMCP_XTASK, the
    program `cargo xtask check` runs the tests from, else cargo on PATH."""
    xtask = os.environ.get("DBMCP_XTASK")
    command = [xtask] if xtask else ["cargo", "xtask"]
    subprocess.run(command + ["build-blender-ext", "--out", out], cwd=ROOT, check=True, capture_output=True)
    return os.path.join(out, "dazblender_mcp")

DAZ = PROGRAMS["daz"]  # plugins of the server's version: no call gets rule S21's note unless a test asks for it
BLENDER = PROGRAMS["blender"]
SERVER = {"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "0.1.0"}


def mailbox_root(testcase):
    """A temporary mailbox for one test, removed by the test's cleanup."""
    root = tempfile.mkdtemp(prefix="dbmcp-test-")
    testcase.addCleanup(shutil.rmtree, root, True)
    return root


def listener(root, app="daz", pid=4242, tools=None, plugin_version=None, **kw):
    from fakeapp import handlers
    program = dict(DAZ if app == "daz" else BLENDER)
    if plugin_version is not None:
        program["plugin_version"] = plugin_version
    return mailbox.Listener(root, app, program, handlers() if tools is None else tools, pid=pid, **kw)
