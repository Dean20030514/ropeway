# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 18.1: the swatches tests/daz/make_render_job.py writes. Their faces point outwards (Iray's volumes and
Cycles' random walk follow the face orientation), the bump maps carry the stripes, every swatch's renders are known
variants, and the swatch names tests/blender/render_compare.py checks exist."""

import ast
import importlib.util
import json
import math
import os
import struct
import tempfile
import unittest
import zlib

import _support

JOB = os.path.join(_support.ROOT, "tests", "daz", "make_render_job.py")
COMPARE = os.path.join(_support.ROOT, "tests", "blender", "render_compare.py")


def load_job_module():
    spec = importlib.util.spec_from_file_location("make_render_job", JOB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def outward_faces(verts, faces, centre_of):
    """Faces whose normal (Newell's method) points away from centre_of(face points)."""
    good = 0
    for face in faces:
        p = [verts[i] for i, _t in face]
        n = [0.0, 0.0, 0.0]
        for a, b in zip(p, p[1:] + p[:1]):
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        c = [sum(q[k] for q in p) / len(p) for k in range(3)]
        d = centre_of(c)
        good += sum(n[k] * (c[k] - d[k]) for k in range(3)) > 0
    return good


def read_png_grey(path):
    with open(path, "rb") as f:
        data = f.read()
    pos, idat, size = 8, b"", None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            size = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    w, h = size
    raw = zlib.decompress(idat)
    return [list(raw[r * (w + 1) + 1:(r + 1) * (w + 1)]) for r in range(h)]


def compare_constants():
    """The swatch name tuples of render_compare.py (a Blender script: read, not imported)."""
    with open(COMPARE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.endswith("_SWATCHES") or name == "FLAT_SWATCH":
                out[name] = ast.literal_eval(node.value)
    return out


class RenderJobTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_job_module()

    def test_sphere_faces_point_outwards_with_triangles_at_the_poles(self):
        v, _t, f = self.mod.sphere(5.0, seg=12, rings=6)
        self.assertEqual(outward_faces(v, [[(i, i) for i, _ in face] for face in f], lambda c: (0, 0, 0)), len(f))
        self.assertEqual(sum(len(face) == 3 for face in f), 2 * 12)
        # negative control: the winding reversed points every face inwards
        self.assertEqual(outward_faces(v, [face[::-1] for face in f], lambda c: (0, 0, 0)), 0)

    def test_box_faces_point_outwards_each_with_its_own_vertices(self):
        v, t, f = self.mod.box(10.0, 10.0, 0.3)
        self.assertEqual(len(v), 24)
        self.assertEqual(outward_faces(v, f, lambda c: (0, 0, 0)), 6)
        self.assertEqual(sorted(i for face in f for i, _ in face), list(range(24)))
        front = [face for face in f if all(v[i][2] > 0 for i, _ in face)]
        self.assertEqual([[t[k] for _i, k in front[0]]], [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]])

    def test_written_job_and_maps(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.mod.main([d, "--set", "swatches"]), 0)
            with open(os.path.join(d, "job.json"), encoding="ascii") as f:
                job = json.load(f)
            names = [s["name"] for s in job["swatches"]]
            self.assertEqual(len(names), len(set(names)))
            for s in job["swatches"]:
                self.assertTrue(set(s["variants"]) <= set(job["variants"]), s["name"])
                self.assertIn("full", s["variants"])
                self.assertTrue(os.path.isfile(s["geometry"]), s["geometry"])
                self.assertIn(s["light"], ("uniform", "sky"))
            xs = sorted(s["position"][0] for s in job["swatches"])
            self.assertGreaterEqual(min(b - a for a, b in zip(xs, xs[1:])), 40.0)
            for size in (128, 512):
                rows = read_png_grey(os.path.join(d, f"stripes-{size}.png"))
                self.assertEqual((len(rows), len(rows[0])), (size, size))
                column = [r[0] for r in rows]
                # STRIPES sine cycles down the map: count upward crossings of mid-grey
                ups = sum(a < 127.5 <= b for a, b in zip(column, column[1:]))
                self.assertIn(ups, (self.mod.STRIPES - 1, self.mod.STRIPES))
                self.assertTrue(all(len(set(r)) == 1 for r in rows))
            self.assertAlmostEqual(job["pixelSizeCm"]["bump-128"], 4 * job["pixelSizeCm"]["bump-512"])

    def test_skin_cases_get_the_sky(self):
        # the cheek close-up of plan item 18.1 renders under job.skyHdr; other cases keep the uniform dome only
        with tempfile.TemporaryDirectory() as d:
            fig = os.path.join(d, "figure.duf")
            open(fig, "w").close()
            for checks, sky in ((["eyes", "skin"], True), (["hair"], False)):
                out = os.path.join(d, f"job-{sky}")
                self.mod.SETS["test"] = [{"name": "c", "figure": fig, "presets": [], "eyes": ["l", "r"],
                                          "checks": checks}]
                try:
                    self.assertEqual(self.mod.main([out, "--set", "test"]), 0)
                finally:
                    del self.mod.SETS["test"]
                with open(os.path.join(out, "job.json"), encoding="ascii") as f:
                    job = json.load(f)
                self.assertEqual("skyHdr" in job, sky, checks)
                self.assertEqual(os.path.isfile(os.path.join(out, "sky.hdr")), sky, checks)
                self.assertTrue(job["hdr"].endswith("uniform.hdr"))

    def test_compare_script_names_existing_swatches(self):
        names = {s[0] for s in self.mod.SWATCHES}
        consts = compare_constants()
        self.assertTrue(consts)
        for key, value in consts.items():
            listed = (value,) if isinstance(value, str) else value
            self.assertTrue(set(listed) <= names, f"{key}: {set(listed) - names}")
        variants = {s[0]: s[5] for s in self.mod.SWATCHES}
        for name in consts["SPECULAR_SWATCHES"]:
            self.assertIn("nospec", variants[name], name)

    def test_stripes_map_is_a_sine(self):
        rows = self.mod.stripes(64)
        for r, row in enumerate(rows):
            want = 127.5 + 127.5 * math.sin(2.0 * math.pi * self.mod.STRIPES * (r + 0.5) / 64)
            self.assertLessEqual(abs(row[0] - want), 0.5)


if __name__ == "__main__":
    unittest.main()
