# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The server writes what the Python server wrote, byte for byte (plan item 30): the fixed sessions of
tests/parity_session.py against tests/golden/session-<app>.txt, recorded from the Python server. With DBMCP_EXE naming
dbmcp.exe they run against it, else against src/dbmcp/server.py (which keeps the recording true)."""

import os
import unittest

import _support
import parity_session


def first_difference(want, got):
    for n, (a, b) in enumerate(zip(want.splitlines(), got.splitlines()), start=1):
        if a != b:
            at = next(i for i, (x, y) in enumerate(zip(a + "\0", b + "\0")) if x != y)
            return f"line {n}, character {at}:\n  want …{a[max(0, at - 120):at + 120]}\n  got  …{b[max(0, at - 120):at + 120]}"
    return f"{len(want.splitlines())} lines wanted, {len(got.splitlines())} written"


class ParityTest(unittest.TestCase):
    def check(self, app):
        with open(os.path.join(parity_session.GOLDEN, f"session-{app}.txt"), encoding="utf-8", newline="") as f:
            want = f.read()
        got = parity_session.run(app, _support.EXE)
        if got != want:
            self.fail(f"session-{app} differs at {first_difference(want, got)}")

    def test_daz_session(self):
        # rules S1 to S20 as the bytes on stdout: a session through every kind of answer the Daz server gives
        self.check("daz")

    def test_blender_session(self):
        self.check("blender")


if __name__ == "__main__":
    unittest.main()
