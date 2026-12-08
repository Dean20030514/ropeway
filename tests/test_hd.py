# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The binary HD shape file (format/SPEC.md "HD shapes", src/dbb_format/hd.py), rule 19 and the package checks."""

import copy
import os
import shutil
import struct
import tempfile
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import hd, package, schema, subd, synth
from dbb_format.package import PackageError


class FileTest(unittest.TestCase):
    def test_layout_is_little_endian_float32(self):
        data = hd.pack([1.0, -2.5, 3.25, 0.0, 0.5, 7.0])
        self.assertEqual(len(data), hd.file_size(2))
        self.assertEqual(struct.unpack("<6f", data), (1.0, -2.5, 3.25, 0.0, 0.5, 7.0))
        self.assertEqual(list(hd.unpack(data, 2)), [1.0, -2.5, 3.25, 0.0, 0.5, 7.0])

    def test_wrong_size(self):
        with self.assertRaises(hd.HDError):
            hd.unpack(hd.pack([0.0] * 6), 3)
        with self.assertRaises(hd.HDError):
            hd.pack([0.0] * 4)

    def test_vertex_count_follows_the_levels(self):
        mesh = synth.cube_figure()["mesh"]
        self.assertEqual([hd.vertex_count(mesh, n) for n in (1, 2)], [42, 162])

    def test_cube_points_lie_on_the_faces_except_the_bump(self):
        fig = synth.cube_figure()
        pts = synth.cube_hd_points(2)
        s, table, count = subd.grid(fig["mesh"]["faces"], fig["mesh"]["vertex_count"], 2)
        self.assertEqual(len(pts), 3 * count)
        rest = synth.cube_rest_with_morphs(fig)
        for v, p in enumerate(rest):  # base vertices keep their index and place
            self.assertEqual(pts[3 * v:3 * v + 3], p)
        top_mid = table[(1 * (s + 1) + s // 2) * (s + 1) + s // 2]  # face 1 is the top
        self.assertAlmostEqual(pts[3 * top_mid + 1], 22.5 + synth.HD_BUMP_CM)


class RuleTest(unittest.TestCase):
    def setUp(self):
        self.manifest, self.objects = synth.cube_figure_package(hd_level=2)

    def errors(self, objects):
        return schema.validate_package_data(self.manifest, objects)

    def test_valid(self):
        self.assertEqual(self.errors(self.objects), [])

    def test_rule_19(self):
        def broken(change):
            objects = copy.deepcopy(self.objects)
            change(objects["CubeFigure"])
            return " ".join(self.errors(objects))

        self.assertIn("must be 'hd/CubeFigure.bin'", broken(lambda o: o["hd"].update(file="hd/Other.bin")))
        self.assertIn("outside 1..4", broken(lambda o: o["hd"].update(level=5)))
        self.assertIn("outside 1..4", broken(lambda o: o["hd"].update(level=0)))
        self.assertIn("level 2 of this mesh has 162", broken(lambda o: o["hd"].update(vertex_count=161)))

        def triangle(o):
            o["mesh"]["faces"][0] = o["mesh"]["faces"][0][:3]
            o["mesh"]["uv_sets"][0]["face_indices"][0] = o["mesh"]["uv_sets"][0]["face_indices"][0][:3]
        self.assertIn("only quad meshes", broken(triangle))
        hat = copy.deepcopy(self.objects)
        hat["Hat"]["hd"] = {"file": "hd/Hat.bin", "level": 1, "vertex_count": 26}
        self.assertEqual(self.errors(hat), [])  # props may have one too
        shell = synth.cube_figure_package(shell=True)[1]
        shell["CubePaint"]["hd"] = {"file": "hd/CubePaint.bin", "level": 1, "vertex_count": 1}
        manifest = synth.cube_figure_package(shell=True)[0]
        self.assertIn("not a shell or strands", " ".join(schema.validate_package_data(manifest, shell)))


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.manifest, self.objects = synth.cube_figure_package(hd_level=2)
        package.write_package(self.dir, self.manifest, self.objects)

    def test_read_back(self):
        synth.write_cube_hd(self.dir, self.objects)
        pkg = package.read_package(self.dir, strict=True)
        pts = hd.read(self.dir, pkg.objects["CubeFigure"])
        self.assertEqual(len(pts), 3 * 162)

    def test_missing_or_truncated_file(self):
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("hd/CubeFigure.bin is missing", str(cm.exception))
        path = synth.write_cube_hd(self.dir, self.objects)
        with open(path, "r+b") as f:
            f.truncate(os.path.getsize(path) - 12)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("expected 1944", str(cm.exception))

    def test_reader_refuses_non_finite(self):
        path = synth.write_cube_hd(self.dir, self.objects)
        with open(path, "r+b") as f:
            f.write(struct.pack("<f", float("nan")))
        with self.assertRaises(hd.HDError):
            hd.read(self.dir, self.objects["CubeFigure"])


if __name__ == "__main__":
    unittest.main()
