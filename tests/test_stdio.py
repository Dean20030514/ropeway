# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The server as a separate process over stdio (protocol/SPEC.md rule S1), with a fake Daz Studio on a thread."""

import json
import os
import queue
import subprocess
import sys
import threading
import time
import unittest

import _support
from dbmcp import catalog, mailbox

SERVER = os.path.join(_support.SRC, "dbmcp_server.py")
NOISY = os.path.join(_support.TESTS, "noisy_server.py")
MODERN = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


def minimal_env():
    """What a client might give a stdio server: no PYTHONUTF8 or PYTHONIOENCODING (the TypeScript SDK's default)."""
    keep = ("SYSTEMROOT", "SystemRoot", "PATH", "TEMP", "TMP", "USERPROFILE", "HOME")
    return {k: v for k, v in os.environ.items() if k in keep}


def stdout_problems(raw):
    """Lines of `raw` (bytes from the server's stdout) that are not one JSON-RPC 2.0 message each."""
    problems = []
    if b"\r" in raw:
        problems.append("carriage return in stdout")
    for line in raw.split(b"\n"):
        if not line:
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            problems.append(f"not JSON: {line[:60]!r}")
            continue
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            problems.append(f"not JSON-RPC 2.0: {line[:60]!r}")
    return problems


class Proc:
    """A server process; `lines` collects its stdout lines (bytes) as they come."""

    def __init__(self, test, root, script=SERVER, extra=()):
        tools_file = os.path.join(root, "extra-tools.json")
        with open(tools_file, "w", encoding="utf-8") as f:
            json.dump([catalog.tool("echo", "Echo", "Echo text.", {"text": {"type": "string"}})], f)
        start = [_support.EXE, "serve"] if _support.EXE and script == SERVER else [sys.executable, "-I", script]
        args = [*start, *extra, "--app", "daz", "--mailbox", root, "--catalog", tools_file]
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=minimal_env())
        self.raw = bytearray()
        self.q = queue.Queue()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        test.addCleanup(self.kill)

    def _read(self):
        assert self.p.stdout is not None
        for line in iter(self.p.stdout.readline, b""):
            self.raw.extend(line)
            self.q.put(line)

    def send(self, message):
        assert self.p.stdin is not None
        self.p.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
        self.p.stdin.flush()

    def response(self, rid, wait=10.0) -> dict:
        message = self._find(rid, wait)
        if message is None:
            raise AssertionError(f"no response to request {rid!r}")
        return message

    def _find(self, rid, wait):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                line = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            try:
                message = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == rid:
                return message
        return None

    def close_stdin(self):
        assert self.p.stdin is not None
        self.p.stdin.close()

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(5)
        for stream in (self.p.stdout, self.p.stderr):
            if stream is not None:
                stream.close()


class StdioTest(unittest.TestCase):
    def setUp(self):
        self.root = _support.mailbox_root(self)
        self.stop = threading.Event()

    def fake_daz(self, ticking=True):
        listener = _support.listener(self.root, pid=os.getpid())
        listener.start()
        self.addCleanup(listener.stop)
        if ticking:
            def loop():
                while not self.stop.is_set():
                    listener.tick()
                    time.sleep(0.01)
            t = threading.Thread(target=loop, daemon=True)
            t.start()
            self.addCleanup(t.join, 2)
            self.addCleanup(self.stop.set)
        return listener

    def test_session_over_stdio(self):
        # rule S1: a probe, a fallback initialize, and calls; stdout holds MCP messages only
        self.fake_daz()
        proc = Proc(self, self.root)
        proc.send({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": MODERN}})
        self.assertEqual(proc.response(1)["result"]["supportedVersions"], ["2026-07-28"])
        proc.send({"jsonrpc": "2.0", "id": 2, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}})
        self.assertEqual(proc.response(2)["result"]["protocolVersion"], "2025-06-18")
        proc.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        proc.send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                   "params": {"name": "echo", "arguments": {"text": "你好，DAZ\n第二行"}}})
        r = proc.response(3)
        self.assertEqual(r["result"]["content"][0]["text"], "你好，DAZ\n第二行")
        proc.send({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                   "params": {"name": "get_app_info", "arguments": {}, "_meta": MODERN}})
        r = proc.response(4)
        self.assertEqual(r["result"]["resultType"], "complete")
        self.assertEqual(json.loads(r["result"]["content"][0]["text"])["app"], "DAZ Studio")
        t0 = time.monotonic()
        proc.close_stdin()
        proc.p.wait(5)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertEqual(proc.p.returncode, 0)
        proc.reader.join(2)
        self.assertEqual(stdout_problems(bytes(proc.raw)), [])

    def test_stdin_close_withdraws_calls_in_flight(self):
        # rule S1 (with M9): the call to a Daz Studio that never claims is withdrawn when the client goes away
        self.fake_daz(ticking=False)
        proc = Proc(self, self.root)
        proc.send({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_app_info"}})
        inbox = mailbox.inbox_path(self.root, "daz", os.getpid())
        end = time.monotonic() + 5
        while not os.listdir(inbox) and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(len(os.listdir(inbox)), 1)
        t0 = time.monotonic()
        proc.close_stdin()
        proc.p.wait(5)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertEqual(os.listdir(inbox), [])

    @unittest.skipIf(_support.EXE, "the Python server's guard of file descriptor 1; dbmcp.exe writes stdout in one place")
    def test_stray_output_cannot_reach_stdout(self):
        # rule S1: print() and writes to fd 1 inside the server go to stderr
        proc = Proc(self, self.root, script=NOISY)
        proc.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertIsNotNone(proc.response(1))
        proc.close_stdin()
        proc.p.wait(5)
        proc.reader.join(2)
        self.assertEqual(stdout_problems(bytes(proc.raw)), [])
        assert proc.p.stderr is not None
        self.assertIn(b"noise from fd 1", proc.p.stderr.read())
        # negative control: without the guard the same noise corrupts stdout, and the check says so
        other = _support.mailbox_root(self)
        bad = Proc(self, other, script=NOISY, extra=("--no-guard",))
        bad.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertIsNotNone(bad.response(1))
        bad.close_stdin()
        bad.p.wait(5)
        bad.reader.join(2)
        problems = stdout_problems(bytes(bad.raw))
        self.assertTrue(any("noise" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
