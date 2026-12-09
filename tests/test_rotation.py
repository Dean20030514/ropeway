# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz rotation semantics (src/dbb_format/rotation.py) on hand-made cases."""

import math
import unittest

import _support  # noqa: F401
from dbb_format import rotation as R


class RotationTest(unittest.TestCase):
    def assertVec(self, a, b, tol=1e-9):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, delta=tol)

    def test_single_axis_is_right_handed(self):
        q = R.channel_rotation((0, 0, 90), "XYZ")
        self.assertVec(R.rotate_vector(q, (1, 0, 0)), (0, 1, 0))
        q = R.channel_rotation((90, 0, 0), "YZX")
        self.assertVec(R.rotate_vector(q, (0, 1, 0)), (0, 0, 1))

    def test_first_axis_of_order_applies_first(self):
        # XYZ: X first: (0,1,0) -X90-> (0,0,1) -Y90-> (1,0,0)
        q = R.channel_rotation((90, 90, 0), "XYZ")
        self.assertVec(R.rotate_vector(q, (0, 1, 0)), (1, 0, 0))
        # YXZ: Y first: (0,1,0) -Y90-> (0,1,0) -X90-> (0,0,1)
        q = R.channel_rotation((90, 90, 0), "YXZ")
        self.assertVec(R.rotate_vector(q, (0, 1, 0)), (0, 0, 1))

    def test_orientation_conjugates_the_axes(self):
        # orientation turns the bone's local X onto world Y (90 degrees about Z)
        o = R.axis_angle_quat("Z", 90)
        q = R.local_rotation((90, 0, 0), "XYZ", o)
        # a 90 degree turn about the bone's X is a 90 degree turn about world Y
        self.assertVec(R.rotate_vector(q, (0, 0, 1)), (1, 0, 0))
        self.assertVec(R.rotate_vector(q, (0, 1, 0)), (0, 1, 0))

    def test_daz_quaternion_is_conjugate(self):
        q = R.axis_angle_quat("Y", 30)
        self.assertEqual(R.quat_from_daz(q), (q[0], -q[1], -q[2], -q[3]))
        self.assertEqual(R.quat_to_daz(R.quat_from_daz(q)), q)

    def test_unknown_order(self):
        with self.assertRaises(ValueError):
            R.channel_rotation((0, 0, 0), "XXY")

    def test_unit_length(self):
        q = R.local_rotation((12, -40, 77), "ZXY", R.axis_angle_quat("X", 33))
        self.assertAlmostEqual(math.sqrt(sum(c * c for c in q)), 1.0, delta=1e-12)

    def _matrix(self, channels, order):
        from dbb_format import axes
        return axes.quat_to_matrix(R.channel_rotation(channels, order))

    def test_channels_from_matrix_round_trip_every_order(self):
        cases = [(10.0, -20.0, 35.0), (-170.0, 80.0, 120.0), (0.0, 0.0, 0.0), (45.0, -89.0, -45.0), (179.0, 5.0, -179.0)]
        for order in R.ORDERS:
            for ch in cases:
                got = R.channels_from_matrix(self._matrix(ch, order), order)
                mid = "XYZ".index(order[1])
                if abs(ch[mid]) < 90.0:  # unique solution: the same channels come back
                    self.assertVec(got, ch, 1e-9)
                # always: the channels rebuild the same rotation
                a, b = self._matrix(got, order), self._matrix(ch, order)
                for i in range(3):
                    self.assertVec(a[i][:3], b[i][:3], 1e-12)

    def test_channels_from_matrix_gimbal_lock(self):
        for order in R.ORDERS:
            for mid in (90.0, -90.0):
                ch = {order[0]: 30.0, order[1]: mid, order[2]: 20.0}
                ch = tuple(ch[a] for a in "XYZ")
                got = R.channels_from_matrix(self._matrix(ch, order), order)
                a, b = self._matrix(got, order), self._matrix(ch, order)
                for i in range(3):
                    self.assertVec(a[i][:3], b[i][:3], 1e-6)
                self.assertEqual(got["XYZ".index(order[2])], 0.0)

    def test_channels_from_matrix_near_gimbal_lock_keeps_the_noise_small(self):
        # A matrix read from a pose carries float noise (Blender evaluates in single precision). Near a middle angle
        # of +-90 degrees the channels must still rebuild it to about the size of that noise: plan item 17.4's 9.1
        # rerun, rigify-14, l_upperarm at 89.88 degrees, came to Daz 0.005 degrees off when the middle angle was
        # asin(s), which multiplies the noise by 1/cos(b) (about 500 there).
        import random
        rng = random.Random(17)
        worst = 0.0
        for order in R.ORDERS:
            for mid in (89.9, -89.878, 89.99):
                for _ in range(10):
                    ch = {order[0]: rng.uniform(-40, 40), order[1]: mid, order[2]: rng.uniform(-40, 40)}
                    m = self._matrix(tuple(ch[a] for a in "XYZ"), order)
                    m = [[m[r][c] + rng.uniform(-1e-7, 1e-7) for c in range(3)] for r in range(3)]
                    back = self._matrix(R.channels_from_matrix(m, order), order)
                    worst = max(worst, max(abs(back[r][c] - m[r][c]) for r in range(3) for c in range(3)))
        self.assertLess(worst, 1e-6)

    def test_channels_from_matrix_wrong_order_does_not_round_trip(self):
        # negative control: decomposing with another order gives other channels
        m = self._matrix((10.0, -20.0, 35.0), "YZX")
        got = R.channels_from_matrix(m, "XYZ")
        self.assertGreater(max(abs(x - y) for x, y in zip(got, (10.0, -20.0, 35.0))), 1.0)

    def test_channels_from_matrix_unknown_order(self):
        with self.assertRaises(ValueError):
            R.channels_from_matrix(self._matrix((0, 0, 0), "XYZ"), "XYY")

    def test_euler_solutions_are_the_same_rotation(self):
        for order in R.ORDERS:
            for ch in [(10.0, -20.0, 35.0), (-170.0, 80.0, 120.0), (45.0, -60.0, -45.0)]:
                m = self._matrix(ch, order)
                first, other = R.euler_solutions(m, order)
                mid = "XYZ".index(order[1])
                self.assertGreater(abs(other[mid]), 90.0)
                for sol in (first, other):
                    a = self._matrix(sol, order)
                    for i in range(3):
                        self.assertVec(a[i][:3], m[i][:3], 1e-12)

    def test_channels_near_keeps_a_middle_angle_past_90(self):
        # Genesis 9's upper arm bends to Y -110 (its middle axis): the posed channels come back, not the other triple
        for order, ch in (("XYZ", (20.0, -110.0, 30.0)), ("YZX", (35.0, 15.0, 100.0))):
            m = self._matrix(ch, order)
            self.assertVec(R.channels_near(m, order, ch), ch, 1e-9)
            # negative control: without the hint the middle angle is folded back below 90
            self.assertLess(abs(R.channels_from_matrix(m, order)["XYZ".index(order[1])]), 90.0)

    def test_channels_near_picks_the_closer_solution(self):
        # a rotation whose other solution is closer to 0 in sum (Blender's choice for a bone at rest channels)
        m = self._matrix((68.0, 30.0, 110.0), "YZX")
        first, other = R.euler_solutions(m, "YZX")
        got = R.channels_near(m, "YZX", (0.0, 0.0, 0.0))
        self.assertVec(got, (68.0, 30.0, 110.0), 1e-9)
        self.assertLess(abs(first[2]), 90.0)
        self.assertGreater(sum(abs(v) for v in first), sum(abs(v) for v in got))

    def test_compatible_euler_whole_turns(self):
        self.assertVec(R.compatible_euler((-175.0, 0.0, 0.0), (170.0, 0.0, 0.0)), (185.0, 0.0, 0.0))
        self.assertVec(R.compatible_euler((30.0, 725.0, -10.0), (0.0, 0.0, 0.0)), (30.0, 5.0, -10.0))
        # unwrap near the reference: a channel kept past 180 when the bone's own channel is there
        m = self._matrix((0.0, 0.0, 190.0), "XYZ")
        self.assertVec(R.channels_near(m, "XYZ", (0.0, 0.0, 185.0)), (0.0, 0.0, 190.0), 1e-9)


if __name__ == "__main__":
    unittest.main()
