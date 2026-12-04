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


if __name__ == "__main__":
    unittest.main()
