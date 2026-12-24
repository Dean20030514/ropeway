# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared test setup: puts what the tests import on sys.path (they run with `python -I`): dbb_format, the Blender
extension's compiled module, from build/python/, where `cargo xtask check` builds it, and `ai`, the extension's package of
tools, whose __init__.py and pyrun.py need no Blender. And the fake Daz Studio or Blender the black-box tests listen as:
the module's mailbox Listener with fake tools written in Python (they were tests/fakeapp.py's, plan item 42; the Rust
fake app is `cargo xtask fakeapp`)."""

import calendar
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zlib

if os.name != "nt":  # unittest reports a test module that imports this one as skipped
    raise unittest.SkipTest("the MCP server and its mailbox are for Windows")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTENSION = os.path.join(ROOT, "blender", "ropeway")
TESTS = os.path.join(ROOT, "tests")
for _p in (os.path.join(ROOT, "build", "python"), TESTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)
if EXTENSION not in sys.path:
    sys.path.append(EXTENSION)  # last: the names of its other modules shadow nothing

from ai import ToolError, image, text  # noqa: E402
from dbb_format import mailbox  # noqa: E402


def assemble_extension(out):
    """`cargo xtask build-blender-ext --out <out>` (plan item 36): the assembled extension's folder. ROPEWAY_XTASK, the
    program `cargo xtask check` runs the tests from, else cargo on PATH."""
    xtask = os.environ.get("ROPEWAY_XTASK")
    command = [xtask] if xtask else ["cargo", "xtask"]
    subprocess.run(command + ["build-blender-ext", "--out", out], cwd=ROOT, check=True, capture_output=True)
    return os.path.join(out, "ropeway")


def server_version():
    """ropeway.exe's version (crates/ropeway/Cargo.toml)."""
    with open(os.path.join(ROOT, "crates", "ropeway", "Cargo.toml"), encoding="utf-8") as f:
        return re.search(r'^version = "([^"]+)"', f.read(), re.M).group(1)


# the fake plugins are of the server's version, so that no call gets the note of rule S21 unless a test asks for it
VERSION = server_version()
PROGRAMS = {
    "daz": {"app": "DAZ Studio", "app_version": "6.26.0.0", "plugin_version": VERSION},
    "blender": {"app": "Blender", "app_version": "5.2.0", "plugin_version": VERSION},
}
DAZ = PROGRAMS["daz"]
BLENDER = PROGRAMS["blender"]
SERVER = {"app": "Ropeway", "app_version": "0.1.0", "plugin_version": "0.1.0"}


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


# ---------------------------------------------------------------- the server's side of the mailbox, for the tests
# Written from spec/MAILBOX.md (M2, M4, M6, M8, M11): the extension's module sends no tool calls (plan item 61), and a
# test that writes the files itself also checks that the listener reads what the rules say.

FORMAT, FORMAT_VERSION = "ropeway-mailbox", "0.1"  # M3; the Records tables of MAILBOX.md
STALE_S = 20.0  # M6


def utc(t=None):
    """UTC time `t` (default now) as MAILBOX.md's `time`: ISO 8601 with milliseconds and Z."""
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % (int(t * 1000) % 1000)


def inbox_path(root, app, pid):
    """M4: `inbox/<app>-<pid>`."""
    return os.path.join(root, "inbox", f"{app}-{pid}")


def write_json(path, data):
    """M2: written as `<name>.tmp`, then renamed over `<name>`."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def send(root, tool, arguments=None, app="daz", pid=4242, timeout_s=30.0):
    """M8: a request (the Request record) in the inbox of `app`-`pid`, from SERVER. Returns its id."""
    now = time.time()
    request_id = uuid.uuid4().hex
    write_json(os.path.join(inbox_path(root, app, pid), request_id + ".json"), {
        "format": FORMAT, "format_version": FORMAT_VERSION, "id": request_id, "created": utc(now),
        "sender": SERVER, "sender_pid": os.getpid(), "action": "run_tool", "deadline": utc(now + timeout_s),
        "tool": tool, "arguments": arguments or {}})
    return request_id


def read_json(path):
    """A message, or None when there is none. M2: a sharing violation (the writer renaming over it) is retried for
    about 0.8 s."""
    end = time.monotonic() + 0.8
    while True:
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.02)


def parse_utc(text):
    """Seconds since the epoch of a `time` written by utc()."""
    return calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")) + int(text[20:23]) / 1000


def take_reply(root, request_id):
    """M11: the reply to `request_id`, removed, or None when there is none."""
    path = os.path.join(root, "replies", request_id + ".json")
    reply = read_json(path)
    if reply is not None:
        os.remove(path)
    return reply


def listeners(root, app):
    """M6: the fresh presences of `app` (updated within STALE_S, file name matching pid and app), oldest first."""
    folder = os.path.join(root, "presence")
    try:
        names = sorted(n for n in os.listdir(folder) if n.startswith(app + "-") and n.endswith(".json"))
    except FileNotFoundError:
        return []
    found = []
    for name in names:
        presence = read_json(os.path.join(folder, name))
        if (presence is not None and name == f"{app}-{presence['pid']}.json"
                and time.time() - parse_utc(presence["updated"]) < STALE_S):
            found.append(presence)
    return sorted(found, key=lambda p: (p["started"], p["pid"]))
