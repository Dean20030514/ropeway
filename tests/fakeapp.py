# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A stand-in for Daz Studio or Blender, for tests only: listens on the mailbox and answers with fake tools.

As a program: python -I tests/fakeapp.py --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N]
It writes its presence, answers requests every 20 ms and stops when the stop file appears, after --max-seconds, or
when stdin closes (when started with --stdin-stop).
"""

import argparse
import json
import os
import re
import struct
import sys
import threading
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if __name__ == "__main__":
    sys.path.insert(0, os.path.join(ROOT, "src"))

from dbmcp import mailbox  # noqa: E402
from dbmcp.mailbox import ToolError, image, text  # noqa: E402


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


def tiny_png(width=2, height=2, rgb=(255, 0, 0)):
    """A valid PNG of one colour, made with the standard library."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    row = b"\x00" + bytes(rgb) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def handlers(app="daz", scene="fake-scene.duf"):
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


def run(root, app, stop_file=None, max_seconds=60.0, stdin_stop=False, period=0.02):
    listener = mailbox.Listener(root, app, PROGRAMS[app], handlers(app), max_per_tick=4)
    listener.start()
    stop = threading.Event()
    if stdin_stop:
        def watch():
            sys.stdin.read()
            stop.set()
        threading.Thread(target=watch, daemon=True).start()
    print(f"listening pid={listener.pid}", flush=True)
    end = time.monotonic() + max_seconds
    try:
        while not stop.is_set() and time.monotonic() < end:
            if stop_file and os.path.exists(stop_file):
                break
            listener.tick()
            time.sleep(period)
    finally:
        listener.stop()


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--app", choices=sorted(PROGRAMS), default="daz")
    p.add_argument("--root", required=True)
    p.add_argument("--stop-file")
    p.add_argument("--max-seconds", type=float, default=60.0)
    p.add_argument("--stdin-stop", action="store_true")
    a = p.parse_args(argv)
    run(a.root, a.app, a.stop_file, a.max_seconds, a.stdin_stop)
    return 0


if __name__ == "__main__":
    sys.exit(main())
