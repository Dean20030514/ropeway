# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The binary strand file (format/SPEC.md "Strands", src/dbb_format/strands.py) and its package checks."""

import os
import shutil
import struct
import tempfile
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import package, strands, synth
from dbb_format.package import PackageError


class FileTest(unittest.TestCase):
    def test_layout_is_little_endian_counts_materials_points(self):
        data = strands.pack([2, 3], [1, 0], [float(i) for i in range(15)])
        self.assertEqual(len(data), strands.file_size(2, 5))
        self.assertEqual(struct.unpack("<2I2I15f", data), (2, 3, 1, 0) + tuple(float(i) for i in range(15)))

    def test_round_trip(self):
        counts, materials, points = synth.cube_hair_strands()
        c, m, p = strands.unpack(strands.pack(counts, materials, points), len(counts), sum(counts))
        self.assertEqual((list(c), list(m)), (counts, materials))
        self.assertEqual(list(p), [struct.unpack("<f", struct.pack("<f", x))[0] for x in points])

    def test_wrong_size_and_contents(self):
        with self.assertRaises(strands.StrandsError):
            strands.unpack(strands.pack([2], [0], [0.0] * 6), 1, 3)
        with self.assertRaises(strands.StrandsError):
            strands.pack([2], [0, 0], [0.0] * 6)
        self.assertIn("fewer than 2 points", strands.check([1, 3], [0, 0], [0.0] * 12, 1)[0])
        self.assertIn("out of range", strands.check([2], [2], [0.0] * 6, 2)[0])
        self.assertIn("not finite", strands.check([2], [0], [0.0] * 5 + [float("nan")], 1)[0])
        self.assertIn("add up to 2", strands.check([2], [0], [0.0] * 9, 1)[0])


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.manifest, self.objects = synth.cube_figure_package(hair=True)
        package.write_package(self.dir, self.manifest, self.objects)

    def test_read_back(self):
        synth.write_cube_hair(self.dir, self.objects)
        pkg = package.read_package(self.dir, strict=True)
        counts, materials, points = strands.read(self.dir, pkg.objects["CubeHair"])
        self.assertEqual(len(counts), pkg.objects["CubeHair"]["strands"]["strand_count"])
        self.assertEqual(len(points), 3 * pkg.objects["CubeHair"]["strands"]["point_count"])

    def test_missing_or_truncated_file(self):
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("strands/CubeHair.bin is missing", str(cm.exception))
        path = synth.write_cube_hair(self.dir, self.objects)
        with open(path, "r+b") as f:
            f.truncate(os.path.getsize(path) - 4)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("expected", str(cm.exception))

    def test_reader_checks_contents(self):
        synth.write_cube_hair(self.dir, self.objects)
        obj = dict(self.objects["CubeHair"], materials=self.objects["CubeHair"]["materials"][:1])
        with self.assertRaises(strands.StrandsError):
            strands.read(self.dir, obj)  # material 1 out of range with one material


if __name__ == "__main__":
    unittest.main()
