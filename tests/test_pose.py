# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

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


class InheritsScaleTest(unittest.TestCase):
    """Bones with inherits_scale false (every Genesis 9 bone but the hip; format/SPEC.md "Space and units")."""

    def chain(self, inherits):
        a = bone("a", None, (0, 0, 0), (0, 10, 0))
        b = dict(bone("b", "a", (0, 10, 0), (0, 20, 0)), inherits_scale=inherits)
        return [a, b]

    def test_scaled_parent_moves_the_child_without_scaling_it(self):
        pa = bone_pose("a", rot=(0, 0, 90))
        pa["general_scale"] = 2.0
        m = pose.world_matrices(self.chain(False), [pa, bone_pose("b")])["b"]
        self.assertTrue(close([axes.transform_point(m, (0, 10, 0))], [(-20.0, 0.0, 0.0)], 1e-9))  # centre: scaled
        self.assertTrue(close([axes.transform_point(m, (0, 20, 0))], [(-30.0, 0.0, 0.0)], 1e-9))  # length: not
        # negative control: an inheriting child is scaled too
        full = pose.world_matrices(self.chain(True), [pa, bone_pose("b")])["b"]
        self.assertTrue(close([axes.transform_point(full, (0, 20, 0))], [(-40.0, 0.0, 0.0)], 1e-9))

    def test_child_keeps_its_own_scale_and_translation(self):
        pa = dict(bone_pose("a", rot=(10, -20, 30)), scale=[1.5, 0.8, 1.2])
        pb = dict(bone_pose("b", rot=(0, 0, 40), trans=(1.0, 0.5, 0.0)), scale=[0.9, 1.1, 1.0])
        sk = self.chain(False)
        world = pose.world_matrices(sk, [pa, pb])
        # the centre goes where the parent takes centre + translation; the linear part is rotation only times own
        want_c = axes.transform_point(world["a"], (1.0, 10.5, 0.0))
        self.assertTrue(close([axes.transform_point(world["b"], (0, 10, 0))], [want_c], 1e-9))
        rot = axes.quat_to_matrix(rotation.local_rotation((10, -20, 30), "XYZ", (1.0, 0.0, 0.0, 0.0)))
        own = pose.mat_mul(axes.quat_to_matrix(rotation.local_rotation((0, 0, 40), "XYZ", (1.0, 0.0, 0.0, 0.0))),
                           [[0.9, 0, 0, 0], [0, 1.1, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]])
        want = pose.mat_mul(rot, own)
        self.assertTrue(close([r[:3] for r in world["b"][:3]], [r[:3] for r in want[:3]], 1e-9))

    def test_channels_from_world_round_trip(self):
        q = rotation.axis_angle_quat("Z", 30.0)
        sk = [bone("hip", None, (0, 100, 0), (0, 90, 0), order="YZX"),
              dict(bone("thigh", "hip", (10, 95, 0), (10, 50, 0), orientation=q, order="XZY"), inherits_scale=False),
              dict(bone("shin", "thigh", (10, 50, 0), (10, 10, 0), orientation=rotation.axis_angle_quat("X", -12.0),
                        order="ZYX"), inherits_scale=False),
              dict(bone("foot", "shin", (10, 10, 0), (10, 5, 8)), inherits_scale=False)]
        ps = [dict(bone_pose("hip", rot=(5.0, -12.0, 7.0), trans=(3.0, -4.0, 2.0)), scale=[1.1, 0.95, 1.05]),
              dict(bone_pose("thigh", rot=(-40.0, 15.0, 22.0), trans=(0.5, 0.0, -1.0)), scale=[1.2, 1.0, 0.9]),
              dict(bone_pose("shin", rot=(60.0, -5.0, 3.0)), general_scale=1.08),
              bone_pose("foot", rot=(10.0, 0.0, -5.0))]
        world = pose.world_matrices(sk, ps)
        got = pose.channels_from_world(sk, world)
        for p in ps:
            g = got[p["bone"]]
            for field in ("rotation", "translation"):
                for x, y in zip(g[field], p[field]):
                    self.assertAlmostEqual(x, y, delta=1e-9, msg=f"{p['bone']} {field}")
            for x, y in zip(g["scale"], p["scale"]):
                self.assertAlmostEqual(x, y * p["general_scale"], delta=1e-9, msg=f"{p['bone']} scale")
        # a bone left out stays at rest under its scaled parent
        rest = pose.channels_from_world(sk, {n: world[n] for n in ("hip", "thigh", "shin")})
        self.assertEqual(rest["foot"]["rotation"], [0.0, 0.0, 0.0])
        self.assertEqual(rest["foot"]["scale"], [1.0, 1.0, 1.0])

    def test_figure_scale_reaches_every_bone(self):
        # Daz Studio 6.26 (2026-12-11): Genesis 9 scaled to 0.9 has every bone, those that do not inherit scale too,
        # at world scale 0.9; only a parent bone's own scale stays out of a child that does not inherit it
        sk = self.chain(False)
        pa = dict(bone_pose("a", rot=(0, 0, 90)), general_scale=2.0)
        obj = mat_mul_all(pose.translation((5.0, 0.0, 0.0)), [[0.9, 0, 0, 0], [0, 0.9, 0, 0], [0, 0, 0.9, 0],
                                                              [0, 0, 0, 1.0]])
        world = pose.world_matrices(sk, [pa, bone_pose("b")], obj)
        self.assertTrue(close([axes.transform_point(world["b"], (0, 10, 0))], [(5.0 - 18.0, 0.0, 0.0)], 1e-9))
        self.assertTrue(close([axes.transform_point(world["b"], (0, 20, 0))], [(5.0 - 27.0, 0.0, 0.0)], 1e-9))
        got = pose.channels_from_world(sk, world, obj)
        self.assertAlmostEqual(got["a"]["scale"][0], 2.0, delta=1e-9)
        self.assertEqual(got["b"]["scale"], [1.0, 1.0, 1.0])


class PivotTest(unittest.TestCase):
    """Joint centres that sliders move (format/SPEC.md "Sliders")."""

    def test_moved_centre_is_conjugated_local_part(self):
        # W_parent * T(c + d + t) L S T(-c - d) == W_parent * T(c) [T(d) (T(t) L S) T(-d)] T(-c)
        q = rotation.axis_angle_quat("X", 25.0)
        b = bone("a", None, (1.0, 12.0, -2.0), (1.0, 20.0, -2.0), orientation=q, order="ZXY")
        p = dict(bone_pose("a", rot=(15.0, -40.0, 70.0), trans=(0.3, -1.2, 2.0)), scale=[1.1, 0.9, 1.0])
        d = [0.4, -0.25, 0.7]
        moved = pose.local_matrix(b, p, [b["center"][i] + d[i] for i in range(3)])
        c = b["center"]
        inner = pose.mat_mul(pose.translation([-v for v in c]),
                             pose.mat_mul(pose.local_matrix(b, p), pose.translation(c)))  # T(t) L S about the origin
        want = mat_mul_all(pose.translation(c), pose.translation(d), inner, pose.translation([-v for v in d]),
                           pose.translation([-v for v in c]))
        self.assertTrue(close(moved, want, 1e-12))
        self.assertFalse(close(moved, pose.local_matrix(b, p), 1e-3))  # negative control: the move matters

    def test_synthetic_sliders_figure(self):
        fig = synth.cube_figure(sliders=True)
        values = synth.cube_slider_values()
        centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
        self.assertEqual(centers, {"upper": [values["upper:XOrigin"], values["upper:YOrigin"], 0.0]})
        self.assertAlmostEqual(centers["upper"][1], 10.0 + 2.0 * (0.5 + 0.8 * 0.25))
        self.assertLess(max(pose.deviation(fig["skeleton"], fig["pose"], centers=centers).values()), 1e-9)
        # without the moved centre the channels do not give Daz's matrices
        self.assertGreater(max(pose.deviation(fig["skeleton"], fig["pose"]).values()), 0.1)
        # with the sliders' own values at 0 the centres are the skeleton's
        zero = synth.cube_slider_values({"CubeFigure:Smile": 0.0, "CubeFigure:Happy": 0.0})
        for b, c in pose.current_centers(fig["skeleton"], fig["driven_pivots"], zero).items():
            self.assertEqual(c, next(x["center"] for x in fig["skeleton"] if x["name"] == b))


if __name__ == "__main__":
    unittest.main()
