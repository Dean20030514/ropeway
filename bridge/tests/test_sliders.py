# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.sliders: property names and channel offsets (format/SPEC.md "Sliders")."""

import copy
import random
import unittest

import _support  # noqa: F401
from dbb_format import formula, sliders, synth


def _with_constant(fig):
    return synth.add_constant_offset(copy.deepcopy(fig))


def _shows_pose(test, fig, got, own):
    """Daz, given the own values `got` (synth.daz_preset_pose), shows the figure's pose."""
    shows, _values = synth.daz_preset_pose(fig, got, own)
    for p, q in zip(shows, fig["pose"]):
        for k in ("rotation", "translation"):
            for a, b in zip(p[k], q[k]):
                test.assertAlmostEqual(a, b, places=9, msg=(p["bone"], k))


class SlidersTest(unittest.TestCase):
    def test_property_names(self):
        self.assertEqual(sliders.property_name("facs_ctrl_MouthSmile:Value"), "facs_ctrl_MouthSmile:Value")
        long_a = "head_ctrl_" + "a" * 60 + ":Value"
        long_b = "head_ctrl_" + "a" * 60 + ":Other"
        na, nb = sliders.property_name(long_a), sliders.property_name(long_b)
        self.assertLessEqual(len(na.encode("utf-8")), sliders.NAME_BYTES)
        self.assertNotEqual(na, nb)  # same first 54 bytes, told apart by the hash
        self.assertEqual(na, sliders.property_name(long_a))
        wide = "é" * 40  # 80 bytes: not cut inside a character
        self.assertLessEqual(len(sliders.property_name(wide).encode("utf-8")), sliders.NAME_BYTES)

    def test_hidden_names_and_groups(self):
        self.assertEqual(sliders.hidden_name("a:Value"), "_dbb:a:Value")
        self.assertLessEqual(len(sliders.hidden_name("x" * 70).encode("utf-8")), sliders.NAME_BYTES)
        self.assertEqual(sliders.group_key("/Pose Controls/Head/Mouth/Lips"), "/Pose Controls/Head/Mouth")
        self.assertEqual(sliders.group_key("/Pose Controls/Head"), "/Pose Controls/Head")
        self.assertEqual(sliders.group_key("/Pose Controls/Hands/Left"), "/Pose Controls/Hands")
        self.assertEqual(sliders.group_key("/Pose Controls/Tests"), "/Pose Controls/Tests")
        self.assertEqual(sliders.group_key("/Morphs/Other"), "/Morphs/Other")

    def test_ids_and_offsets(self):
        fig = synth.cube_figure(sliders=True)
        self.assertEqual(sliders.slider_ids(fig["controls"]), ["CubeFigure:Happy", "CubeFigure:Smile"])
        values = synth.cube_slider_values()
        off = sliders.channel_offsets(fig["offset_channels"], values)
        self.assertEqual(off[("upper", "rotation")], [0.0, 0.0, values["upper:ZRotate"]])
        self.assertEqual(off[("tip", "translation")], [0.0, values["tip:YTranslate"], 0.0])
        self.assertAlmostEqual(values["upper:ZRotate"], 20.0 * 0.7)

    def test_helper_and_modifier_names(self):
        self.assertEqual(sliders.helper_name("upper", "pivot+"), "upper.dbb_pivot+")
        self.assertLessEqual(len(sliders.helper_name("b" * 70, "offset").encode("utf-8")), sliders.NAME_BYTES)
        # ids as Genesis 9's sliders have them (format/SPEC.md Control.id): a property of the figure node, a morph's
        # value; Daz's own expression presets set both kinds by modifier name
        self.assertEqual(sliders.modifier_name("Genesis9:Manic EF 10", "Genesis9"), "Manic EF 10")
        self.assertEqual(sliders.modifier_name("Genesis9:facs_ctrl_vW", "Genesis9"), "facs_ctrl_vW")
        self.assertEqual(sliders.modifier_name("facs_bs_MouthWidenRight:Value", "Genesis9"), "facs_bs_MouthWidenRight")
        for cid in ("l_eye:YRotate", "Value", ":Value", "Genesis9:", "Other:facs_ctrl_vW", "a:b:Value", "a/b:Value"):
            self.assertIsNone(sliders.modifier_name(cid, "Genesis9"), cid)


class OwnPoseTest(unittest.TestCase):
    """sliders.own_pose: the own values a pose preset holds (format/SPEC.md "DSON assets written by Blender to Daz",
    plan item 17.2)."""

    own = {"CubeFigure:Smile": synth.SMILE, "CubeFigure:Happy": synth.HAPPY}

    def channel(self, pose, bone, channel, axis):
        return next(p for p in pose if p["bone"] == bone)[channel]["xyz".index(axis)]

    def test_cube_figure(self):
        fig = _with_constant(synth.cube_figure(sliders=True))
        got, changed = sliders.own_pose(fig["pose"], fig, self.own)
        # the twist bone: the user's part (0); the sliders' parts and the constant: what the user posed (0)
        self.assertEqual(self.channel(got, "tip", "rotation", "x"), 0.0)
        self.assertAlmostEqual(self.channel(got, "upper", "rotation", "z"), 0.0, places=12)
        self.assertAlmostEqual(self.channel(got, "tip", "translation", "y"), 0.0, places=12)
        self.assertAlmostEqual(self.channel(got, "lower", "rotation", "y"), 0.0, places=12)
        self.assertEqual(self.channel(got, "upper", "rotation", "x"), synth.UPPER_X)  # no formula
        self.assertEqual(changed, 4)
        self.assertEqual(self.channel(fig["pose"], "tip", "rotation", "x"), synth.TIP_SCALAR * synth.UPPER_X)  # kept
        _shows_pose(self, fig, got, self.own)
        # negative control: a preset of what Daz shows (before plan item 17.2) gets the formulas' parts twice
        old, _ = synth.daz_preset_pose(fig, fig["pose"], self.own)
        self.assertAlmostEqual(self.channel(old, "tip", "rotation", "x"), 2 * synth.TIP_SCALAR * synth.UPPER_X)
        self.assertAlmostEqual(self.channel(old, "lower", "rotation", "y"), 2 * synth.CONSTANT_Y)
        self.assertAlmostEqual(self.channel(old, "upper", "rotation", "z"), 2 * 20.0 * 0.7)

    def test_daz_shows_the_pose(self):
        # random user parts on every channel, sliders and the twist's own part: Daz's rule gives back what was shown
        rng = random.Random(17)
        base = _with_constant(synth.cube_figure(sliders=True))
        for _ in range(20):
            fig = copy.deepcopy(base)
            own = {k: rng.uniform(-1.0, 1.0) for k in self.own}
            upper_x = rng.uniform(-60.0, 60.0)
            twist_own = rng.uniform(-5.0, 5.0)
            next(c for c in fig["controls"] if c["id"] == "tip:XRotate")["value"] = twist_own
            values = formula.evaluate({c["id"]: c for c in fig["controls"]},
                                      lambda s: upper_x, own)
            user = {b: [rng.uniform(-20.0, 20.0) for _ in range(3)] for b in ("lower", "upper", "tip")}
            for p in fig["pose"]:
                p["rotation"] = list(user[p["bone"]])
            pose = {p["bone"]: p for p in fig["pose"]}
            pose["upper"]["rotation"][0] = upper_x
            pose["upper"]["rotation"][2] += values["upper:ZRotate"]
            pose["tip"]["rotation"][0] = values["tip:XRotate"]  # driven: the formula with the user's part
            pose["tip"]["translation"][1] = values["tip:YTranslate"] + user["tip"][1]
            pose["lower"]["rotation"][1] += 3.0
            got, _changed = sliders.own_pose(fig["pose"], fig, own)
            self.assertAlmostEqual(self.channel(got, "tip", "rotation", "x"), twist_own, places=12)
            self.assertAlmostEqual(self.channel(got, "upper", "rotation", "z"), user["upper"][2], places=9)
            self.assertAlmostEqual(self.channel(got, "lower", "rotation", "y"), user["lower"][1], places=9)
            self.assertAlmostEqual(self.channel(got, "tip", "translation", "y"), user["tip"][1], places=9)
            _shows_pose(self, fig, got, own)

    def test_driven_channel_moved_by_something_else(self):
        # a constraint (a Rigify rig, IK) turned the twist bone elsewhere: the own value Daz needs for that
        fig = synth.cube_figure(sliders=True)
        next(p for p in fig["pose"] if p["bone"] == "tip")["rotation"][0] = -10.0
        got, _ = sliders.own_pose(fig["pose"], fig, self.own)
        self.assertAlmostEqual(self.channel(got, "tip", "rotation", "x"), -10.0 - synth.TIP_SCALAR * synth.UPPER_X)

    def test_limit_and_multiply(self):
        # at its limit the driven channel keeps the user's part: Daz shows the limit with it as well
        fig = synth.cube_figure(sliders=True)
        tip = next(c for c in fig["controls"] if c["id"] == "tip:XRotate")
        tip.update(min=-10.0, max=10.0)
        next(p for p in fig["pose"] if p["bone"] == "tip")["rotation"][0] = -10.0
        got, _ = sliders.own_pose(fig["pose"], fig, self.own)
        self.assertEqual(self.channel(got, "tip", "rotation", "x"), 0.0)
        _shows_pose(self, fig, got, self.own)
        # an offset with a multiply input: (own + add) * factor
        fig = synth.cube_figure(sliders=True)
        upper_z = next(c for c in fig["controls"] if c["id"] == "upper:ZRotate")
        upper_z["inputs"].append({"op": "multiply", "source": {"control": "CubeFigure:Master"}, "scalar": 0.0,
                                  "addend": 2.0})
        pose = {p["bone"]: p for p in fig["pose"]}
        pose["upper"]["rotation"][2] = (7.0 + 20.0 * 0.7) * 2.0  # the user's 7 degrees, Smile 0.7
        got, _ = sliders.own_pose(fig["pose"], fig, self.own)
        self.assertAlmostEqual(self.channel(got, "upper", "rotation", "z"), 7.0)

    def test_no_formulas_and_missing_bone(self):
        fig = synth.cube_figure()
        got, changed = sliders.own_pose(fig["pose"], {"controls": []}, {})
        self.assertEqual((got, changed), (fig["pose"], 0))
        # a channel of a bone the pose lacks is left out (tip's); a source the pose lacks is an error
        fig = synth.cube_figure(sliders=True)
        got, changed = sliders.own_pose([p for p in fig["pose"] if p["bone"] != "tip"], fig, {})
        self.assertEqual((len(got), changed), (2, 1))  # upper's Z: the sliders at their exported values
        with self.assertRaises(formula.FormulaError):
            sliders.own_pose([p for p in fig["pose"] if p["bone"] != "upper"], fig, {})


if __name__ == "__main__":
    unittest.main()
