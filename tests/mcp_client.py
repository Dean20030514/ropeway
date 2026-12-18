# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A minimal MCP client of this repository's server over stdio, for plan item 6's install acceptance (tests/install/), the
last live check still in Python (plan item 37 ports it next and removes this file).

Protocol revision 2025-11-25; safe for calls from several threads. Also small helpers to read tool results.
"""

import json
import os
import struct
import subprocess
import threading
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# dbmcp.exe (plan item 30): DBMCP_EXE, else the debug build `cargo xtask check` makes
SERVER = os.environ.get("DBMCP_EXE") or os.path.join(ROOT, "build", "rust", "debug", "dbmcp.exe")


class Client:
    def __init__(self, root, log, app="daz", name="live-check", cmd=None):
        """With `cmd` (a registered command line), start that instead, with `root` as its DBMCP_MAILBOX."""
        env = None if cmd is None else dict(os.environ, DBMCP_MAILBOX=root)
        cmd = cmd or [SERVER, "serve", "--app", app, "--mailbox", root]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env)
        self.responses = {}
        self.notifications = []  # (seconds since start, message) of what the server sends unasked
        self.cond = threading.Condition()
        self.next_id = 0
        threading.Thread(target=self._read, daemon=True).start()
        r = self.call("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                     "clientInfo": {"name": name, "version": "0"}})
        self.server_info = r["result"]["serverInfo"]
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        for line in self.proc.stdout:
            message = json.loads(line)
            with self.cond:
                if "method" in message and "id" not in message:
                    self.notifications.append((time.monotonic(), message))
                else:
                    self.responses[message.get("id")] = message
                self.cond.notify_all()

    def _send(self, message):
        with self.cond:
            self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
            self.proc.stdin.flush()

    def call(self, method, params=None, timeout=90):
        with self.cond:
            self.next_id += 1
            rid = self.next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.monotonic() + timeout
        with self.cond:
            while rid not in self.responses:
                if not self.cond.wait(max(0.0, end - time.monotonic())):
                    raise TimeoutError(f"{method}: no response in {timeout} s")
            return self.responses.pop(rid)

    def tool(self, name, arguments=None, timeout=90, progress_token=None):
        """(result, seconds) of tools/call; with `progress_token` the server may send notifications/progress."""
        t = time.monotonic()
        params = {"name": name, "arguments": arguments or {}}
        if progress_token is not None:
            params["_meta"] = {"progressToken": progress_token}
        r = self.call("tools/call", params, timeout)
        return r["result"], round(time.monotonic() - t, 2)

    def progress(self, token):
        """(time, params) of the notifications/progress the server sent for `token`."""
        with self.cond:
            return [(t, m["params"]) for t, m in self.notifications
                    if m.get("method") == "notifications/progress" and m["params"].get("progressToken") == token]

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def text_of(result):
    return "\n".join(b["text"] for b in result.get("content", []) if b["type"] == "text")


def data_of(result):
    text = text_of(result)
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError(f"not JSON (isError {result.get('isError')}): {text[:1000]}") from None


def png_size(data):
    return struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" else None


def png_pixels(data):
    """(width, height, rows of (r, g, b) tuples) of an 8-bit RGB or RGBA PNG without interlacing, else None."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i, idat, header = 8, b"", None
    while i + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        i += 12 + length
    if header is None:
        return None
    width, height, depth, color, _, _, interlace = header
    if depth != 8 or color not in (2, 6) or interlace:
        return None
    n = 3 if color == 2 else 4
    raw, stride, rows, prev = zlib.decompress(idat), width * n, [], bytearray(width * n)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - n] if x >= n else 0
            b, c = prev[x], prev[x - n] if x >= n else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x:x + 3]) for x in range(0, stride, n)])
        prev = line
    return width, height, rows


def jpeg_size(data):
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + length
    return None
