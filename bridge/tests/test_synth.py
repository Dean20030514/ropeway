# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What synth makes, checked against itself: the cube's HD points and simulated vertex cache, and its slider split.
Moved here from test_hd.py, test_pointcache.py and test_package.py when those modules became Rust (plan item 29.2;
their Rust tests read synth's output instead); synth moves to Rust in plan item 29.4."""

import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import animation, axes, subd, synth


class CubeTest(unittest.TestCase):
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

    def test_look_at(self):
        # an orthonormal frame at the eye, -Z towards the target, X level without roll (from test_schema.py)
        m = synth.look_at([30.0, 40.0, 120.0], [0.0, 10.0, 0.0], 0.0)
        cols = [[m[r][c] for r in range(3)] for c in range(3)]
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(sum(a * b for a, b in zip(cols[i], cols[j])), 1.0 if i == j else 0.0)
        d = [0.0 - 30.0, 10.0 - 40.0, 0.0 - 120.0]
        n = sum(v * v for v in d) ** 0.5
        for k in range(3):
            self.assertAlmostEqual(-cols[2][k], d[k] / n)
        self.assertAlmostEqual(cols[0][1], 0.0)
        self.assertEqual([m[r][3] for r in range(3)], [30.0, 40.0, 120.0])
        rolled = synth.look_at([30.0, 40.0, 120.0], [0.0, 10.0, 0.0], 90.0)
        for k in range(3):  # 90 degrees: X becomes the old Y
            self.assertAlmostEqual(rolled[k][0], m[k][1])

    def test_slider_split_needs_the_left_out_sliders_at_0(self):
        # Daz would build a left-out slider not at 0 into the rest shape (from test_package.py)
        with self.assertRaises(ValueError):
            synth.slider_split(synth.cube_slider_family(own={"CubeFigure:Happy": 0.25, "CubeFigure:Smile": 0.0}),
                               [synth.FACE])


if __name__ == "__main__":
    unittest.main()
