# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The 16-bit greyscale PNG writer and reader (src/dbb_format/png.py)."""

import os
import shutil
import struct
import tempfile
import unittest
import zlib

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import png


class PNGTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def test_round_trip(self):
        values = [0, 1, 255, 256, 32768, 65535]
        path = png.write_gray16(os.path.join(self.dir, "a.png"), 3, 2, values)
        w, h, got = png.read_gray16(path)
        self.assertEqual((w, h, list(got)), (3, 2, values))

    def test_layout(self):
        data = png.encode_gray16(2, 1, [0x0102, 0xFFFE])
        self.assertTrue(data.startswith(png.SIGNATURE))
        n, kind = struct.unpack(">I4s", data[8:16])
        self.assertEqual((n, kind), (13, b"IHDR"))
        self.assertEqual(struct.unpack(">IIBBBBB", data[16:29]), (2, 1, 16, 0, 0, 0, 0))
        idat = data[33:]
        n, kind = struct.unpack(">I4s", idat[:8])
        self.assertEqual(kind, b"IDAT")
        self.assertEqual(zlib.decompress(idat[8:8 + n]), b"\x00\x01\x02\xff\xfe")  # big-endian samples
        self.assertTrue(data.endswith(b"IEND\xaeB`\x82"))

    def test_refuses_wrong_size(self):
        with self.assertRaises(png.PNGError):
            png.encode_gray16(2, 2, [0, 0, 0])
        with self.assertRaises(png.PNGError):
            png.encode_gray16_raw(2, 1, b"\x00\x01\x02")

    def test_raw_samples(self):
        self.assertEqual(png.encode_gray16_raw(2, 1, b"\x01\x02\xff\xfe"), png.encode_gray16(2, 1, [0x0102, 0xFFFE]))


if __name__ == "__main__":
    unittest.main()
