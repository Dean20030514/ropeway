# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbmcp.exe (plan item 30) behind the interface tests/test_server.py was written against: the Python server's, which
ran in the test's own process until plan item 30.3 removed it.

Messages go to the process's stdin; its stdout goes to `write`. What the tests set on the server (detach_s,
progress_every_s, clock, selected, a failing request) and read from it (_leases) goes through the exe's hidden
`dbmcp/test` method, which only `--test-hooks` turns on; its answers never reach `write`. After each message the proxy
waits for an answer to `dbmcp/test`: the exe reads stdin in order, so every answer the message gets at once (all but
tools/call's) has been written by then, as the in-process server's had.
"""

import itertools
import json
import os
import subprocess
import threading
import time

TEST = "dbmcp/test"
HIDDEN = "dbmcp-test-"


class ExeServer:
    def __init__(self, exe, app, write, root, folder, extra_tools=(), claim_timeout=None, poll=None):
        self.app = app
        self._write = write
        self._ids = itertools.count(1)
        self._cv = threading.Condition()
        self._answers = {}
        self._stderr = []
        self._offset = 0.0
        self._detach_s = None
        self._progress_every_s = None
        args = [exe, "serve", "--app", app, "--mailbox", root, "--test-hooks"]
        if extra_tools:
            path = os.path.join(folder, f"extra-tools-{app}-{id(self)}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(list(extra_tools), f, ensure_ascii=False)
            args += ["--catalog", path]
        if claim_timeout is not None:
            args += ["--claim-timeout", repr(float(claim_timeout))]
        if poll is not None:
            args += ["--poll", repr(float(poll))]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdin, stdout, stderr = self.proc.stdin, self.proc.stdout, self.proc.stderr
        assert stdin is not None and stdout is not None and stderr is not None
        self._in, self._out, self._err = stdin, stdout, stderr
        self._readers = [threading.Thread(target=self._read_out, daemon=True),
                         threading.Thread(target=self._read_err, daemon=True)]
        for t in self._readers:
            t.start()

    # ------------------------------------------------------------ pipes

    def _read_out(self):
        for raw in iter(self._out.readline, b""):
            message = json.loads(raw.decode("utf-8"))
            rid = message.get("id") if isinstance(message, dict) else None
            if isinstance(rid, str) and rid.startswith(HIDDEN):
                with self._cv:
                    self._answers[rid] = message
                    self._cv.notify_all()
            else:
                self._write(message)

    def _read_err(self):
        for raw in iter(self._err.readline, b""):
            with self._cv:
                self._stderr.append(raw.decode("utf-8", "replace"))
                self._cv.notify_all()

    def _send(self, raw):
        self._in.write(raw if raw.endswith(b"\n") else raw + b"\n")
        self._in.flush()

    def _hidden(self, method, params=None, wait=5.0):
        rid = f"{HIDDEN}{next(self._ids)}"
        message = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
        self._send(json.dumps(message, ensure_ascii=False).encode("utf-8"))
        end = time.monotonic() + wait
        with self._cv:
            while rid not in self._answers:
                left = end - time.monotonic()
                if left <= 0:
                    raise AssertionError(f"dbmcp.exe did not answer {method}")
                self._cv.wait(left)
            answer = self._answers.pop(rid)
        if "error" in answer:
            raise AssertionError(f"dbmcp.exe refused {method}: {answer['error']}")
        return answer["result"]

    def _hook(self, **params):
        return self._hidden(TEST, params)

    # ------------------------------------------------------------ the Python Server's interface

    def handle_message(self, message):
        self._send(json.dumps(message, ensure_ascii=False).encode("utf-8"))
        self._hook()

    def handle_line(self, raw):
        self._send(raw)
        self._hook()

    def _instructions(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientCapabilities": {}}
        return self._hidden("server/discover", {"_meta": meta})["instructions"]

    @property
    def selected(self):
        return self._hook()["selected"]

    @selected.setter
    def selected(self, pid):
        self._hook(selected=pid)

    @property
    def _leases(self):
        return self._hook()["leases"]

    @property
    def detach_s(self):
        return self._detach_s

    @detach_s.setter
    def detach_s(self, seconds):
        self._detach_s = seconds
        self._hook(detach_s=seconds)

    @property
    def progress_every_s(self):
        return self._progress_every_s

    @progress_every_s.setter
    def progress_every_s(self, seconds):
        self._progress_every_s = seconds
        self._hook(progress_every_s=seconds)

    @property
    def clock(self):
        return lambda: time.monotonic() + self._offset

    @clock.setter
    def clock(self, clock):
        self._offset = clock() - time.monotonic()
        self._hook(clock_offset_s=self._offset)

    def fail_next(self, method):
        """The next request of `method` ends in an internal error, as a bug would (the Python tests patch one in)."""
        self._hook(fail_next=method)

    def wait_stderr(self, text, wait=5.0):
        """True once `text` is in what the exe wrote to stderr."""
        end = time.monotonic() + wait
        with self._cv:
            while not any(text in line for line in self._stderr):
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cv.wait(left)
        return True

    def close(self):
        if self.proc.poll() is None:
            try:
                self._in.close()
            except OSError:
                pass
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        for t in self._readers:
            t.join(2)
        self._out.close()
        self._err.close()
