"""dbb_format.pose: posed bone transforms from Daz channels."""

import math
import unittest

import _support  # noqa: F401
from dbb_format import axes, pose, rotation, synth


def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def bone(name, parent, center, end, orientation=(1.0, 0.0, 0.0, 0.0), order="XYZ"):
    return {"name": name, "label": name, "parent": parent, "center": list(center), "end": list(end),
            "orientation": list(orientation), "rotation_order": order, "inherits_scale": True}


def mat_mul_all(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = pose.mat_mul(out, m)
    return out


def bone_pose(name, rot=(0.0, 0.0, 0.0), trans=(0.0, 0.0, 0.0), world=None):
    return {"bone": name, "rotation": list(rot), "translation": list(trans), "scale": [1.0, 1.0, 1.0],
            "general_scale": 1.0, "world_matrix": world or [list(r) for r in pose.IDENTITY]}


class PoseTest(unittest.TestCase):
    def test_synthetic_figure_matches_its_world_matrices(self):
        fig = synth.cube_figure()
        model = pose.world_matrices(fig["skeleton"], fig["pose"])
        for p in fig["pose"]:
            self.assertTrue(close(model[p["bone"]], p["world_matrix"]), p["bone"])
        dev = pose.deviation(fig["skeleton"], fig["pose"])
        self.assertLess(max(dev.values()), 1e-9)

    def test_rotation_about_the_joint_centre(self):
        sk = [bone("a", None, (0, 10, 0), (0, 20, 0))]
        m = pose.world_matrices(sk, [bone_pose("a", rot=(0, 0, 90))])["a"]
        # a point 10 cm above the centre swings to -X (right-handed rotation about +Z)
        self.assertTrue(close([axes.transform_point(m, (0, 20, 0))], [(-10.0, 10.0, 0.0)], 1e-9))
        self.assertTrue(close([axes.transform_point(m, (0, 10, 0))], [(0.0, 10.0, 0.0)], 1e-12))

    def test_translation_is_in_the_parent_frame(self):
        sk = [bone("root", None, (0, 0, 0), (0, 10, 0)), bone("child", "root", (0, 10, 0), (0, 20, 0))]
        ps = [bone_pose("root", rot=(0, 0, 90)), bone_pose("child", trans=(1, 0, 0))]
        m = pose.world_matrices(sk, ps)
        # the child's +X translation is turned by the root's 90 degrees about Z into +Y
        self.assertTrue(close([axes.transform_point(m["child"], (0, 10, 0))], [(-10.0, 1.0, 0.0)], 1e-9))

    def test_orientation_and_order_follow_rotation_module(self):
        q = rotation.axis_angle_quat("Z", 30.0)
        sk = [bone("a", None, (1, 2, 3), (1, 12, 3), orientation=q, order="YZX")]
        channels = (10.0, -20.0, 35.0)
        m = pose.world_matrices(sk, [bone_pose("a", rot=channels)])["a"]
        r = axes.quat_to_matrix(rotation.local_rotation(channels, "YZX", q))
        v = (0.0, 10.0, 0.0)
        expected = [sum(r[i][k] * v[k] for k in range(3)) + (1, 2, 3)[i] for i in range(3)]
        self.assertTrue(close([axes.transform_point(m, (1, 12, 3))], [expected], 1e-9))

    def test_object_matrix_is_applied_to_roots(self):
        sk = [bone("a", None, (0, 0, 0), (0, 10, 0))]
        obj = pose.translation((5, 0, 0))
        m = pose.world_matrices(sk, [bone_pose("a")], obj)["a"]
        self.assertTrue(close([axes.transform_point(m, (0, 10, 0))], [(5.0, 10.0, 0.0)]))

    def test_deviation_reports_a_wrong_world_matrix(self):
        fig = synth.cube_figure()
        bad = [dict(p) for p in fig["pose"]]
        bad[1] = dict(bad[1], rotation=[25.0, 0.0, 0.0])  # world_matrix still says 30 degrees
        dev = pose.deviation(fig["skeleton"], bad)
        self.assertGreater(dev["upper"], 0.5)
        self.assertLess(dev["lower"], 1e-9)

    def test_rigid_inverse(self):
        m = pose.mat_mul(pose.translation((1, 2, 3)), axes.quat_to_matrix(rotation.axis_angle_quat("X", 40.0)))
        self.assertTrue(close(pose.mat_mul(pose.rigid_inverse(m), m), pose.IDENTITY, 1e-12))

    def test_channels_from_world_round_trip(self):
        q = rotation.axis_angle_quat("Z", 30.0)
        sk = [bone("hip", None, (0, 100, 0), (0, 90, 0), order="YZX"),
              bone("thigh", "hip", (10, 95, 0), (10, 50, 0), orientation=q, order="XZY"),
              bone("shin", "thigh", (10, 50, 0), (10, 10, 0), orientation=rotation.axis_angle_quat("X", -12.0),
                   order="ZYX")]
        ps = [bone_pose("hip", rot=(5.0, -12.0, 7.0), trans=(3.0, -4.0, 2.0)),
              bone_pose("thigh", rot=(-40.0, 15.0, 22.0)),
              bone_pose("shin", rot=(60.0, -5.0, 3.0), trans=(0.5, 0.0, -0.25))]
        ps[2]["scale"] = [1.0, 1.2, 0.9]
        obj = mat_mul_all(pose.translation((20.0, 0.0, -10.0)), axes.quat_to_matrix(rotation.axis_angle_quat("Y", 30.0)))
        world = pose.world_matrices(sk, ps, obj)
        got = pose.channels_from_world(sk, world, obj)
        for p in ps:
            g = got[p["bone"]]
            for field in ("rotation", "translation", "scale"):
                for x, y in zip(g[field], p[field]):
                    self.assertAlmostEqual(x, y, delta=1e-9, msg=f"{p['bone']} {field}")
            self.assertEqual(g["general_scale"], 1.0)
        self.assertEqual(got["hip"]["scale"], [1.0, 1.0, 1.0])  # float noise cleaned to round values

    def test_channels_from_world_missing_bone_stays_at_rest(self):
        sk = [bone("a", None, (0, 0, 0), (0, 10, 0)), bone("b", "a", (0, 10, 0), (0, 20, 0))]
        world = pose.world_matrices(sk, [bone_pose("a", rot=(0, 0, 45)), bone_pose("b")])
        got = pose.channels_from_world(sk, {"a": world["a"]})
        self.assertEqual(got["b"]["rotation"], [0.0, 0.0, 0.0])
        self.assertAlmostEqual(got["a"]["rotation"][2], 45.0, delta=1e-9)

    def test_channels_from_local_rejects_mirroring(self):
        b = bone("a", None, (0, 0, 0), (0, 10, 0))
        mirror = [[-1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
        with self.assertRaises(ValueError):
            pose.channels_from_local(b, mirror)

    def test_mat_inverse(self):
        m = mat_mul_all(pose.translation((1, 2, 3)), axes.quat_to_matrix(rotation.axis_angle_quat("X", 40.0)),
                        [[2.0, 0, 0, 0], [0, 0.5, 0, 0], [0, 0, 3.0, 0], [0, 0, 0, 1.0]])
        self.assertTrue(close(pose.mat_mul(pose.mat_inverse(m), m), pose.IDENTITY, 1e-12))

    def test_uniform_scale_scales_about_the_centre(self):
        sk = [bone("a", None, (0, 10, 0), (0, 20, 0))]
        p = bone_pose("a")
        p["general_scale"] = 2.0
        m = pose.world_matrices(sk, [p])["a"]
        self.assertTrue(close([axes.transform_point(m, (0, 20, 0))], [(0.0, 30.0, 0.0)]))
        self.assertTrue(math.isclose(axes.transform_point(m, (0, 10, 0))[1], 10.0))


if __name__ == "__main__":
    unittest.main()
