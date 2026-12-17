# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared test setup: puts src/ on sys.path (tests run with `python -I`, which leaves it off), and the fake Daz
Studio or Blender the black-box tests listen as: the mailbox module's Listener (src/dbmcp/mailbox.pyd, which
`cargo xtask check` builds) with fake tools written in Python (they were tests/fakeapp.py's, plan item 42; the Rust
fake app is `cargo xtask fakeapp`)."""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
TESTS = os.path.join(ROOT, "tests")
for _p in (SRC, TESTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dbmcp import ToolError, image, mailbox, text  # noqa: E402

# dbmcp.exe, the server and the installer (plan item 30): DBMCP_EXE, else the debug build `cargo xtask check` makes
EXE = os.environ.get("DBMCP_EXE") or os.path.join(ROOT, "build", "rust", "debug", "dbmcp.exe")


def assemble_extension(out):
    """`cargo xtask build-blender-ext --out <out>` (plan item 36): the assembled extension's folder. DBMCP_XTASK, the
    program `cargo xtask check` runs the tests from, else cargo on PATH."""
    xtask = os.environ.get("DBMCP_XTASK")
    command = [xtask] if xtask else ["cargo", "xtask"]
    subprocess.run(command + ["build-blender-ext", "--out", out, "--debug"], cwd=ROOT, check=True, capture_output=True)
    return os.path.join(out, "dazblender_mcp")


def server_version():
    """dbmcp.exe's version (rust/Cargo.toml)."""
    with open(os.path.join(ROOT, "rust", "Cargo.toml"), encoding="utf-8") as f:
        return re.search(r'^version = "([^"]+)"', f.read(), re.M).group(1)


# the fake plugins are of the server's version, so that no call gets the note of rule S21 unless a test asks for it
VERSION = server_version()
PROGRAMS = {
    "daz": {"app": "DAZ Studio", "app_version": "6.26.0.0", "plugin_version": VERSION},
    "blender": {"app": "Blender", "app_version": "5.2.0", "plugin_version": VERSION},
}
DAZ = PROGRAMS["daz"]
BLENDER = PROGRAMS["blender"]
SERVER = {"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "0.1.0"}


def mailbox_root(testcase):
    """A temporary mailbox for one test, removed by the test's cleanup."""
    root = tempfile.mkdtemp(prefix="dbmcp-test-")
    testcase.addCleanup(shutil.rmtree, root, True)
    return root


def tiny_png(width=2, height=2, rgb=(255, 0, 0)):
    """A valid PNG of one colour, made with the standard library."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    row = b"\x00" + bytes(rgb) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def handlers(app="daz", scene="fake-scene.duf"):
    """The fake tools (the same as `cargo xtask fakeapp`'s)."""
    program = PROGRAMS[app]

    def get_app_info(call):
        info = {"app": program["app"], "app_version": program["app_version"],
                "plugin_version": program["plugin_version"], "pid": os.getpid(), "scene": scene,
                "raw_script": False}
        return [text(json.dumps(info, separators=(",", ":")))]

    def echo(call):
        return [text(call.arguments.get("text", ""))]

    def sleep(call):
        time.sleep(float(call.arguments.get("seconds", 1)))
        return [text("slept")]

    def snapshot(call):
        with open(os.path.join(call.results_dir(), "shot.png"), "wb") as f:
            f.write(tiny_png())
        return [text("viewport"), image("shot.png")]

    def fail(call):
        raise ToolError("failed", call.arguments.get("message", "the fake tool failed"))

    def crash(call):
        raise RuntimeError("boom")

    def bad_result(call):
        return [{"type": "image", "file": "../outside.png", "mime_type": "image/png"}]

    def big(call):
        return [text("x" * int(call.arguments.get("chars", 100000)))]

    return {"get_app_info": get_app_info, "echo": echo, "sleep": sleep, "snapshot": snapshot, "fail": fail,
            "crash": crash, "bad_result": bad_result, "big": big}


def listener(root, app="daz", pid=4242, tools=None, plugin_version=None, **kw):
    program = dict(DAZ if app == "daz" else BLENDER)
    if plugin_version is not None:
        program["plugin_version"] = plugin_version
    return mailbox.Listener(root, app, program, handlers() if tools is None else tools, tool_error=ToolError,
                            pid=pid, **kw)
