# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Play an iPhone running iFacialMocap on this computer, for plan item 9.3c (no phone needed).

Waits on UDP --host:--port (default 127.0.0.1:49984: the real app listens on 49983, which the receiver holds on the
same computer) for the app's start message (dbb_format.ifacialmocap.START; anything else is refused), then sends the
frames of dbb_format.synth (capture_curves, whole values 0..100, version 2 frames) to the sender's address, port
--pc-port, at --fps for --seconds, on a fixed schedule. With --pause-at it goes silent for --pause-for seconds (a
dropped connection) and then carries on where the schedule says. Later start messages are counted; they change
nothing.

Run: python -I tools/fake_ifacialmocap.py [--port 49984] [--pc-port 49983] [--seconds 60] [--fps 60]
     [--pause-at S --pause-for S]
Tests import Phone and run it in a thread.
"""

import argparse
import os
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from dbb_format import ifacialmocap, synth  # noqa: E402


class Phone:
    """The phone's side: `run()` waits for the start message and sends the frames; `frames[k]` is (bytes, values)."""

    def __init__(self, port=49984, pc_port=ifacialmocap.PORT, seconds=60.0, fps=60, pause_at=None, pause_for=0.0,
                 host="127.0.0.1", wait=10.0, seed=0):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.port = self.sock.getsockname()[1]
        self.pc_port, self.fps, self.wait = pc_port, fps, wait
        self.pause_at, self.pause_for = pause_at, pause_for
        count = max(1, round(seconds * fps))
        values, head = synth.capture_curves(count, seed=seed)
        self.frames = [synth.ifacialmocap_frame(values, k, head) for k in range(count)]
        self.sent = []  # (seconds from the first frame, k)
        self.start_messages = 0
        self.error = None

    def _due(self, k):
        t = k / self.fps
        if self.pause_at is not None and t >= self.pause_at:
            t += self.pause_for
        return t

    def _read_starts(self):
        while True:
            try:
                msg, _ = self.sock.recvfrom(4096)
            except (BlockingIOError, ConnectionResetError):
                return
            if msg.decode("utf-8", "replace") == ifacialmocap.START:
                self.start_messages += 1

    def run(self):
        try:
            self.sock.settimeout(self.wait)
            msg, addr = self.sock.recvfrom(4096)
            if msg.decode("utf-8", "replace") != ifacialmocap.START:
                raise ValueError(f"not iFacialMocap's start message: {msg[:80]!r}")
            self.start_messages = 1
            self.sock.setblocking(False)
            t0 = time.perf_counter()
            for k, (data, _) in enumerate(self.frames):
                due = t0 + self._due(k)
                while True:
                    left = due - time.perf_counter()
                    if left <= 0:
                        break
                    self._read_starts()
                    time.sleep(min(left, 0.002))
                self.sock.sendto(data, (addr[0], self.pc_port))
                self.sent.append((time.perf_counter() - t0, k))
            self._read_starts()
        except Exception as e:  # reported to the caller, not raised in its thread
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.sock.close()
        return {"sent": len(self.sent), "start_messages": self.start_messages, "error": self.error}


def main():
    ap = argparse.ArgumentParser(description="Play an iPhone running iFacialMocap on this computer")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=49984)
    ap.add_argument("--pc-port", type=int, default=ifacialmocap.PORT)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--pause-at", type=float)
    ap.add_argument("--pause-for", type=float, default=0.0)
    ap.add_argument("--wait", type=float, default=60.0)
    a = ap.parse_args()
    phone = Phone(a.port, a.pc_port, a.seconds, a.fps, a.pause_at, a.pause_for, a.host, a.wait)
    print(f"waiting for the start message on {a.host}:{phone.port}", flush=True)
    result = phone.run()
    print(result, flush=True)
    return 1 if result["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
