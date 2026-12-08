# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The PC2 vertex cache (format/SPEC.md "Vertex caches", src/dbb_format/pointcache.py), rule 23 and the package
checks (plan item 10.3)."""

import copy
import os
import shutil
import struct
import tempfile
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import animation, axes, package, pointcache, schema, synth
from dbb_format.package import PackageError


class FileTest(unittest.TestCase):
    def test_layout_is_pc2(self):
        # what Blender's Mesh Cache modifier reads (MOD_meshcache_pc2.cc PC2Head): 'POINTCACHE2\0', int version,
        # int vertex count, float start, float sampling, int frame count, then the frames
        data = pointcache.pack([1.0, -2.5, 3.25, 0.0, 0.5, 7.0], 1, 2, 5)
        self.assertEqual(len(data), pointcache.file_size(1, 2))
        self.assertEqual(len(data), 32 + 24)
        self.assertEqual(data[:12], b"POINTCACHE2\x00")
        self.assertEqual(struct.unpack("<iiffi", data[12:32]), (1, 1, 5.0, 1.0, 2))
        self.assertEqual(struct.unpack("<6f", data[32:]), (1.0, -2.5, 3.25, 0.0, 0.5, 7.0))
        self.assertEqual(list(pointcache.unpack(data, 1, 2)), [1.0, -2.5, 3.25, 0.0, 0.5, 7.0])
        self.assertEqual(pointcache.read_header(data), (1, 2, 5.0, 1.0))

    def test_refuses_what_does_not_match(self):
        data = pointcache.pack([0.0] * 12, 2, 2, 0)
        with self.assertRaises(pointcache.CacheError):
            pointcache.unpack(data, 2, 3)  # counts other than the record's
        with self.assertRaises(pointcache.CacheError):
            pointcache.unpack(data[:-4], 2, 2)  # short
        with self.assertRaises(pointcache.CacheError):
            pointcache.unpack(b"POINTCACHE3\x00" + data[12:], 2, 2)
        with self.assertRaises(pointcache.CacheError):
            pointcache.unpack(data[:12] + struct.pack("<i", 2) + data[16:], 2, 2)  # version 2
        with self.assertRaises(pointcache.CacheError):
            pointcache.read_header(data[:20])
        with self.assertRaises(pointcache.CacheError):
            pointcache.pack([0.0] * 9, 2, 2, 0)

    def test_blender_frame(self):
        # Daz (x, y, z) cm is Blender (x, -z, y) / 100, the importer's rule for Mesh.vertices (axes.point_to_blender)
        daz = [10.0, 20.0, 30.0, -1.5, 2.25, -4.0]
        out = pointcache.from_daz(daz)
        for i in range(2):
            want = axes.point_to_blender(daz[3 * i:3 * i + 3])
            self.assertEqual([round(v, 6) for v in out[3 * i:3 * i + 3]], [round(v, 6) for v in want])
        self.assertEqual([round(v, 4) for v in pointcache.to_daz(out)], daz)

    def test_cube_cache_moves_with_the_figure(self):
        # the synthetic simulation: object-space points with a wobble, carried by the figure's world matrix
        manifest, objects = synth.cube_figure_package(sliders=True, animated=True)
        fig = objects["CubeFigure"]
        rest = synth.cube_rest_with_morphs(fig)
        for f in animation.frames(manifest["timeline"]):
            obj_pts = synth.cube_cache_object_points(f)
            world_pts = synth.cube_cache_world_points(f)
            wobble = max(abs(a - b) for p, q in zip(obj_pts, rest) for a, b in zip(p, q))
            self.assertLessEqual(wobble, synth.CACHE_WOBBLE_CM + 1e-12)
            self.assertGreater(wobble, 0.3 * synth.CACHE_WOBBLE_CM)
            m = synth.cube_frame(f)["world"]
            self.assertEqual(world_pts[0], list(axes.transform_point(m, obj_pts[0])))


class RuleTest(unittest.TestCase):
    def setUp(self):
        self.manifest, self.objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))

    def errors(self, objects, manifest=None):
        return " ".join(schema.validate_package_data(manifest or self.manifest, objects))

    def test_valid(self):
        self.assertEqual(self.errors(self.objects), "")
        self.assertEqual(self.objects["CubeFigure"]["cache"],
                         {"file": "cache/CubeFigure.pc2", "vertex_count": 12, "frame_count": synth.ANIM_FRAMES})

    def test_rule_23(self):
        def broken(change, manifest_change=None):
            objects = copy.deepcopy(self.objects)
            manifest = copy.deepcopy(self.manifest)
            change(objects["CubeFigure"])
            if manifest_change:
                manifest_change(manifest)
            return self.errors(objects, manifest)

        self.assertIn("must be 'cache/CubeFigure.pc2'", broken(lambda o: o["cache"].update(file="cache/Other.pc2")))
        self.assertIn("vertex_count: 7, the mesh has 12", broken(lambda o: o["cache"].update(vertex_count=7)))
        self.assertIn("needs at least one frame", broken(lambda o: o["cache"].update(frame_count=0)))
        self.assertIn(f"12 for {synth.ANIM_FRAMES} frames", broken(lambda o: o["cache"].update(frame_count=12)))
        self.assertIn("the manifest has no timeline", broken(lambda o: None, lambda m: m.pop("timeline")))
        self.assertIn("expected integer", broken(lambda o: o["cache"].update(frame_count=1.5)))
        hair_m, hair = synth.cube_figure_package(hair=True, sliders=True, animated=True)
        hair["CubeHair"]["cache"] = {"file": "cache/CubeHair.pc2", "vertex_count": 0, "frame_count": 13}
        self.assertIn("not a shell or strands", self.errors(hair, hair_m))
        # a prop may have one too; null is the same as none
        hat = copy.deepcopy(self.objects)
        hat["Hat"]["cache"] = {"file": "cache/Hat.pc2", "vertex_count": hat["Hat"]["mesh"]["vertex_count"],
                               "frame_count": synth.ANIM_FRAMES}
        self.assertEqual(self.errors(hat), "")
        none = copy.deepcopy(self.objects)
        none["CubeFigure"]["cache"] = None
        self.assertEqual(self.errors(none), "")

    def test_only_daz_to_blender(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["direction"] = "blender_to_daz"
        manifest["generator"]["app"] = "Blender"
        manifest["generator"]["app_version"] = "5.2.5"
        manifest["assets"] = synth.blender_to_daz_manifest()["assets"]
        self.assertIn("only a daz_to_blender package carries vertex caches", self.errors(self.objects, manifest))


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.manifest, self.objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
        package.write_package(self.dir, self.manifest, self.objects)

    def test_read_back(self):
        synth.write_cube_cache(self.dir, self.manifest, self.objects)
        pkg = package.read_package(self.dir, strict=True)
        pts = pointcache.read(self.dir, pkg.objects["CubeFigure"])
        self.assertEqual(len(pts), 3 * 12 * synth.ANIM_FRAMES)
        last = synth.ANIM_START + synth.ANIM_FRAMES - 1
        want = synth.cube_cache_object_points(last)
        got = pointcache.to_daz(pts[3 * 12 * (synth.ANIM_FRAMES - 1):])
        self.assertLess(max(abs(got[3 * i + k] - want[i][k]) for i in range(12) for k in range(3)), 1e-5)

    def test_missing_truncated_or_other_file(self):
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("cache/CubeFigure.pc2 is missing", str(cm.exception))
        path = synth.write_cube_cache(self.dir, self.manifest, self.objects)
        with open(path, "r+b") as f:
            f.truncate(os.path.getsize(path) - 12)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn(f"expected {32 + 12 * 12 * synth.ANIM_FRAMES}", str(cm.exception))
        with open(path, "wb") as f:  # a cache of another object: its counts in the header
            f.write(pointcache.pack([0.0] * 3 * 13 * synth.ANIM_FRAMES, 13, synth.ANIM_FRAMES, 0))
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("the header has 13 vertices", str(cm.exception))

    def test_reader_refuses_non_finite(self):
        path = synth.write_cube_cache(self.dir, self.manifest, self.objects)
        with open(path, "r+b") as f:
            f.seek(40)
            f.write(struct.pack("<f", float("inf")))
        with self.assertRaises(pointcache.CacheError):
            pointcache.read(self.dir, self.objects["CubeFigure"])


if __name__ == "__main__":
    unittest.main()
