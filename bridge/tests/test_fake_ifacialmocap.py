# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""tools/fake_ifacialmocap.py: a stand-in phone sending iFacialMocap frames (plan item 9.3c; was the PhoneTest of
tests/test_ifacialmocap.py, whose FrameTest moved to crates/dbb-format/tests/ifacialmocap.rs in plan item 29.3)."""

import os
import socket
import sys
import threading
import unittest

import _support  # noqa: F401
from dbb_format import ifacialmocap

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fake_ifacialmocap  # noqa: E402


class PhoneTest(unittest.TestCase):
    def receive(self, start=ifacialmocap.START, **kw):
        pc = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        pc.bind(("127.0.0.1", 0))
        pc.settimeout(0.5)
        phone = fake_ifacialmocap.Phone(port=0, pc_port=pc.getsockname()[1], wait=2.0, **kw)
        thread = threading.Thread(target=phone.run)
        thread.start()
        pc.sendto(start.encode("utf-8"), ("127.0.0.1", phone.port))
        got = []
        try:
            while len(got) < len(phone.frames):
                got.append(pc.recvfrom(65535)[0])
        except (socket.timeout, ConnectionResetError):
            pass
        thread.join(5.0)
        pc.close()
        return phone, got

    def test_sends_the_frames(self):
        phone, got = self.receive(seconds=0.2, fps=60, pause_at=0.1, pause_for=0.1)
        self.assertIsNone(phone.error)
        self.assertEqual(got, [d for d, _ in phone.frames])
        self.assertEqual(len(got), 12)
        times = [t for t, _ in phone.sent]
        self.assertGreater(times[6] - times[5], 0.1)  # the pause

    def test_refuses_other_start_messages(self):
        phone, got = self.receive(start="hello", seconds=0.1)
        self.assertEqual(got, [])
        self.assertIn("not iFacialMocap's start message", phone.error)


if __name__ == "__main__":
    unittest.main()
