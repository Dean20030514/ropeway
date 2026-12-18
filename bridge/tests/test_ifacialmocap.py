# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.ifacialmocap and tools/fake_ifacialmocap.py: iFacialMocap live frames (plan item 9.3c)."""

import os
import socket
import sys
import threading
import unittest

import _support  # noqa: F401
from dbb_format import arkit, ifacialmocap, synth

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fake_ifacialmocap  # noqa: E402


class FrameTest(unittest.TestCase):
    def setUp(self):
        self.values, self.head = synth.capture_curves(20)

    def test_round_trip(self):
        for version in (2, 1):
            for k in (0, 7, 19):
                data, sent = synth.ifacialmocap_frame(self.values, k, self.head, version=version)
                f = ifacialmocap.parse_frame(data)
                self.assertEqual(set(f["names"]), set(arkit.NAMES))
                self.assertEqual(f["names"], sent)
                self.assertEqual((f["unknown"], f["bad"], f["eyes"]), ([synth.CAPTURE_EXTRA], [], True))
                self.assertEqual(f["head"][:3], list(self.head[k]))
                for n in arkit.NAMES:  # whole values out of 100
                    self.assertAlmostEqual(sent[n], round(self.values[n][k] * 100) / 100)

    def test_entries(self):
        f = ifacialmocap.parse_frame("eyeBlink_L&75|EYEBLINK_R&100|jawOpen-40|mouthLeft&-26|mouthShrugUpper--26|"
                                     "cheekPuff&130|tongueOut&x|foo&3|=head#1,2,3,4,5,6|rightEye#1,2|leftEye#1,2,3|"
                                     "noSeparator|" + ifacialmocap.TCP_END)
        self.assertEqual(f["names"], {"eyeBlinkLeft": 0.75, "eyeBlinkRight": 1.0, "jawOpen": 0.4, "mouthLeft": 0.0,
                                      "mouthShrugUpper": 0.0, "cheekPuff": 1.0})
        self.assertEqual(f["head"], [1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        self.assertTrue(f["eyes"])
        self.assertEqual(f["bad"], ["tongueOut&x", "rightEye#1,2", "noSeparator"])
        self.assertEqual(f["unknown"], ["foo"])
        empty = ifacialmocap.parse_frame(b"\xff\xfe|||")
        self.assertEqual((empty["names"], empty["head"]), ({}, None))

    def test_start_message(self):
        self.assertEqual(ifacialmocap.START,
                         "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719|sendDataVersion=v2")
        self.assertEqual(ifacialmocap.PORT, 49983)

    def test_slots(self):
        self.assertEqual(ifacialmocap.slots(None, 1, 0.0), [0])
        self.assertEqual(ifacialmocap.slots(0, 1, 1 / 60 + 0.004), [1])  # jitter under half a slot
        self.assertEqual(ifacialmocap.slots(1, 3, 4 / 60), [2, 3, 4])  # a burst: spread back
        self.assertEqual(ifacialmocap.slots(4, 2, 4 / 60), [5, 6])  # never before or on the last slot
        self.assertEqual(ifacialmocap.slots(6, 1, 1.0), [60])  # a gap stays a gap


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
