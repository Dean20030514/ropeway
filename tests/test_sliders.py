# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.sliders: property names and channel offsets (format/SPEC.md "Sliders")."""

import unittest

import _support  # noqa: F401
from dbb_format import sliders, synth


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


if __name__ == "__main__":
    unittest.main()
