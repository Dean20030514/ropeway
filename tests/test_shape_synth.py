# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The shape figure of plan item 21.1 (dbb_format.synth.shape_figure_package) and its reference (pose.py, formula.py):
a package sent with the shape sliders at A and dialled to B shows what one sent at B shows (format/SPEC.md "Sliders":
the rest shape and the skeleton at the values sent, `base`, centres and ends absolute)."""

import copy
import unittest

import _support  # noqa: F401
from dbb_format import pose, schema, sliders, synth

A = synth.SHAPE_OWN
B = {synth.TALL: -0.6, synth.HEAD_SIZE: 0.7, synth.SIZE: -0.4}
POSE_B = {"rotation": {"hip": [5.0, -20.0, 3.0], "spine": [40.0, 10.0, -5.0], "head": [0.0, -15.0, 25.0],
                       "jaw": [-8.0, 4.0, 0.0], "eye": [10.0, 0.0, -12.0]}, "hip": [0.0, 1.0, -0.5]}


def worst(a, b):
    return max(max(abs(x - y) for x, y in zip(p, q)) for oid in a for p, q in zip(a[oid], b[oid]))


class ShapeFigureTest(unittest.TestCase):
    def test_package_is_valid(self):
        manifest, objects = synth.shape_figure_package()
        root = {"manifest": manifest, "objects": objects}
        self.assertEqual(_support.validate_root(root), [])

    def test_world_matrices_are_the_models(self):
        fig = synth.shape_figure()
        _, world = synth.shape_daz_vertices({"ShapeFigure": fig})
        for p in fig["pose"]:
            self.assertLess(max(abs(x - y) for r, s in zip(world[p["bone"]], p["world_matrix"]) for x, y in zip(r, s)),
                            1e-12, p["bone"])
        self.assertLess(max(pose.deviation(fig["skeleton"], fig["pose"], fig["world_matrix"]).values()), 1e-9)

    def test_sent_at_a_dialled_to_b_is_sent_at_b(self):
        _, at_a = synth.shape_figure_package(A)
        _, at_b = synth.shape_figure_package(B)
        got, _ = synth.shape_daz_vertices(at_a, B, POSE_B)
        want, _ = synth.shape_daz_vertices(at_b, B, POSE_B)
        self.assertLess(worst(got, want), 1e-9)
        # and the dial moves something: centres, ends, scale and the morph all change between A and B
        same, _ = synth.shape_daz_vertices(at_a, A, POSE_B)
        self.assertGreater(worst(got, same), 1.0)

    def test_the_shape_moves_the_bones_and_scales(self):
        fig = synth.shape_figure()
        shown, centers, obj, values = synth.shape_daz_pose(fig, B, POSE_B)
        by = {p["bone"]: p for p in shown}
        self.assertAlmostEqual(by["head"]["general_scale"], 1.0 + 0.7 * synth.HEAD_SCALE_PER_SIZE)
        self.assertAlmostEqual(by["jaw"]["general_scale"], 1.0 + 0.7 * synth.JAW_SCALE_PER_SIZE)
        self.assertEqual(by["eye"]["general_scale"], 1.0)
        self.assertAlmostEqual(by["hip"]["translation"][1], 1.0 + synth.HIP_Y_PER_TALL * -0.6)
        self.assertAlmostEqual(centers["head"][1], 30.0 + 4.0 * -0.6)
        self.assertAlmostEqual(obj[1][1], 1.0 + synth.FIGURE_SCALE_PER_SIZE * -0.4)
        self.assertAlmostEqual(values["BendFixTall:Value"], 40.0 / 45.0 * -0.6)
        # the eye shows its constant turn on top of the user's, and LookTall reads the eye as shown
        self.assertAlmostEqual(by["eye"]["rotation"][1], synth.EYE_TURN)
        self.assertAlmostEqual(values["LookTall:Value"], synth.EYE_TURN * synth.LOOK_PER_DEGREE * -0.6)
        look = next(m for m in fig["morphs"] if m["name"] == "LookTall")
        self.assertAlmostEqual(look["base"], synth.EYE_TURN * synth.LOOK_PER_DEGREE * A[synth.TALL])

    def test_negative_controls(self):
        _, at_a = synth.shape_figure_package(A)
        want, _ = synth.shape_daz_vertices(at_a, B, POSE_B)
        # without base the morph is counted twice
        no_base = copy.deepcopy(at_a)
        for o in no_base.values():
            for m in o["morphs"]:
                m.pop("base", None)
        got, _ = synth.shape_daz_vertices(no_base, B, POSE_B)
        self.assertGreater(worst(got, want), 0.5)
        # without the centres the shape moves
        fixed = copy.deepcopy(at_a)
        fixed["ShapeFigure"]["driven_pivots"] = [p for p in fixed["ShapeFigure"]["driven_pivots"]
                                                 if p.get("point") == "end"]
        got, _ = synth.shape_daz_vertices(fixed, B, POSE_B)
        self.assertGreater(worst(got, want), 0.5)

    def test_rules(self):
        _, objects = synth.shape_figure_package()
        fig = objects["ShapeFigure"]

        def errors(change):
            o = copy.deepcopy(fig)
            change(o)
            return schema.validate_object(o)

        self.assertEqual(errors(lambda o: None), [])
        self.assertTrue(any("only an expression morph has a base" in e
                            for e in errors(lambda o: o["morphs"][1].update(kind="corrective", base=1.0))))
        self.assertTrue(any("only a slider is a shape slider" in e
                            for e in errors(lambda o: o["controls"][3].update(shape=True))))
        self.assertTrue(any("appears twice" in e
                            for e in errors(lambda o: o["scale_channels"].append({"bone": None,
                                                                                  "control": "head:Scale"}))))
        self.assertTrue(any("reads a slider and no bone" in e
                            for e in errors(lambda o: o["scale_channels"].append({"bone": "eye",
                                                                                  "control": "BendFixTall:Value"}))))
        self.assertTrue(any("is not a bone" in e
                            for e in errors(lambda o: o["scale_channels"].append({"bone": "nose",
                                                                                  "control": "head:Scale"}))))

        def constant_end(o):
            o["controls"].append(synth._ctl("Const:Value", "c", 1.0, 0.0, 1.0, False))
            o["driven_pivots"].append({"bone": "eye", "axis": "x", "control": "Const:Value", "point": "end"})

        self.assertTrue(any("a bone end's control reads a slider" in e for e in errors(constant_end)))

    def test_scale_helpers(self):
        fig = synth.shape_figure()
        got = sliders.scale_helpers(fig["skeleton"], fig["scale_channels"])
        self.assertEqual(got, {"head": (["head:Scale"], []), "jaw": (["jaw:Scale"], ["head:Scale"]),
                               "eye": ([], ["head:Scale"])})
        # a bone that inherits scale takes its parent's from the application; one below it that does not is divided
        # by both
        bones = [{"name": b["name"], "parent": b["parent"], "inherits_scale": b["name"] in ("head", "jaw", "eye")}
                 for b in fig["skeleton"]]
        bones.append({"name": "lid", "parent": "jaw", "inherits_scale": False})
        got = sliders.scale_helpers(bones, fig["scale_channels"])
        self.assertEqual(got["jaw"], (["jaw:Scale"], []))
        self.assertEqual(got["lid"], ([], ["head:Scale", "jaw:Scale"]))
        self.assertNotIn("eye", got)  # inherits from the head as Daz does
        self.assertAlmostEqual(sliders.helper_scale(got["lid"], {"head:Scale": 2.0, "jaw:Scale": 0.5}), 1.0)
        self.assertEqual(sliders.scale_helpers(bones, [{"bone": None, "control": "ShapeFigure:Scale"}]), {})

    def test_ends_move_no_centre(self):
        fig = synth.shape_figure()
        values = synth.shape_values(B, POSE_B, fig["controls"])
        ends = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values, "end")
        centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
        self.assertAlmostEqual(ends["head"][1], 38.0 + 4.0 * -0.6)
        self.assertAlmostEqual(centers["head"][1], 30.0 + 4.0 * -0.6)
        self.assertNotIn("hip", centers)  # the hip's centre has no control, its end has


if __name__ == "__main__":
    unittest.main()
