# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz <-> Blender space conversions."""

import math
import random
import unittest
from array import array

import _support  # noqa: F401
from dbb_format import axes


def _random_quat(rng):
    q = [rng.uniform(-1, 1) for _ in range(4)]
    n = math.sqrt(sum(x * x for x in q))
    return [x / n for x in q]


class AxesTest(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(20261204)

    def assertClose(self, a, b, tol=1e-9):
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            if isinstance(x, (list, tuple)):
                self.assertClose(x, y, tol)
            else:
                self.assertAlmostEqual(x, y, delta=tol)

    def test_known_values(self):
        # Daz up (+Y) is Blender up (+Z); a Daz figure faces +Z, a Blender one faces -Y
        self.assertClose(axes.point_to_blender((0, 100, 0)), (0, 0, 1))
        self.assertClose(axes.point_to_blender((0, 0, 100)), (0, -1, 0))
        self.assertClose(axes.point_to_blender((100, 0, 0)), (1, 0, 0))
        self.assertClose(axes.point_to_blender((1, 2, 3)), (0.01, -0.03, 0.02))
        self.assertClose(axes.vector_to_blender((1, 2, 3)), (1, -3, 2))

    def test_round_trips(self):
        for _ in range(100):
            p = [self.rng.uniform(-200, 200) for _ in range(3)]
            self.assertClose(axes.point_to_daz(axes.point_to_blender(p)), p)
            self.assertClose(axes.vector_to_daz(axes.vector_to_blender(p)), p)
            q = _random_quat(self.rng)
            self.assertClose(axes.quat_to_daz(axes.quat_to_blender(q)), q)

    def test_quaternion_matches_matrix_conversion(self):
        for _ in range(50):
            q = _random_quat(self.rng)
            via_quat = axes.quat_to_matrix(axes.quat_to_blender(q))
            via_matrix = axes.matrix_to_blender(axes.quat_to_matrix(q))
            self.assertClose(via_quat, via_matrix)

    def test_matrix_conversion_commutes_with_points(self):
        for _ in range(50):
            m = axes.quat_to_matrix(_random_quat(self.rng))
            for i in range(3):
                m[i][3] = self.rng.uniform(-100, 100)
                m[i][i] *= self.rng.uniform(0.5, 2.0)
            p = [self.rng.uniform(-50, 50) for _ in range(3)]
            in_daz = axes.point_to_blender(axes.transform_point(m, p))
            in_blender = axes.transform_point(axes.matrix_to_blender(m), axes.point_to_blender(p))
            self.assertClose(in_daz, in_blender)
            self.assertClose(axes.matrix_to_daz(axes.matrix_to_blender(m)), m)

    def test_handedness_kept(self):
        # the axis change is a proper rotation: a right-handed basis stays right-handed
        x = axes.vector_to_blender((1, 0, 0))
        y = axes.vector_to_blender((0, 1, 0))
        z = axes.vector_to_blender((0, 0, 1))
        cross = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
        self.assertClose(cross, z)

    def test_flat_points_are_exact(self):
        """Plan item 15.2: points_to_blender_flat gives the doubles of point_to_blender, bit for bit (the imported
        vertices must not change)."""
        rnd = random.Random(1502)
        points = [[rnd.uniform(-200, 200) for _ in range(3)] for _ in range(2000)]
        points += [[0.0, -0.0, 1e-30], [123456.789, -1e-7, 3.0]]
        old = [c for p in points for c in axes.point_to_blender(p)]
        self.assertEqual(array("d", axes.points_to_blender_flat(points)).tobytes(), array("d", old).tobytes())


if __name__ == "__main__":
    unittest.main()
