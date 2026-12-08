# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.arkit: the ARKit names and their Genesis 9 sliders (format/SPEC.md "ARKit names", plan item 9.3)."""

import re
import unittest

import _support  # noqa: F401
from dbb_format import arkit, sliders

# directions of Genesis 9's signed controls: the word before the dash is the positive side (Genesis 9's formulas,
# docs/调研-2026-12.md 9.3); the eyes' side-to-side controls are per eye: left positive inwards, right outwards
SIGNED = {"facs_ctrl_JawLeft-Right": ("Left", "Right"), "facs_ctrl_MouthLeft-Right": ("Left", "Right"),
          "facs_ctrl_JawForward-Recess": ("Forward", "Recess"),
          "facs_ctrl_EyeLookUp-DownLeft": ("Up", "Down"), "facs_ctrl_EyeLookUp-DownRight": ("Up", "Down"),
          "facs_ctrl_EyeLookSide-SideLeft": ("In", "Out"), "facs_ctrl_EyeLookSide-SideRight": ("Out", "In")}


def side(name):
    return "Left" if name.endswith("Left") else "Right" if name.endswith("Right") else None


def table_problems(table):
    """What is wrong with an ARKit -> Genesis 9 table: names, sides and signs."""
    out = []
    if set(table) != set(arkit.NAMES):
        out.append("names differ from Apple's")
    for name, (modifier, weight) in table.items():
        if weight not in (1.0, -1.0):
            out.append(f"{name}: weight {weight}")
        if modifier in SIGNED:
            pos, neg = SIGNED[modifier]
            word = re.sub(r"^(jaw|mouth|eyeLook)", "", name)
            if modifier.startswith("facs_ctrl_EyeLook"):  # per eye: the side is the eye, the word the direction
                word = re.sub(r"(Left|Right)$", "", word)
            want = 1.0 if word == pos else -1.0 if word == neg else None
            if want != weight:
                out.append(f"{name}: sign {weight} on {modifier}")
            if modifier.startswith("facs_ctrl_EyeLook") and side(modifier) != side(name):
                out.append(f"{name}: other eye's control {modifier}")
        else:
            if weight != 1.0:
                out.append(f"{name}: negative weight on one-way {modifier}")
            if side(name) != side(modifier):
                out.append(f"{name}: side of {modifier}")
            if modifier.split("_", 2)[2].lower() != name.lower():
                out.append(f"{name}: modifier {modifier}")
    return out


def control(cid, lo=0.0, hi=1.0, clamped=True, slider=True):
    return {"id": cid, "label": cid, "group": "/Pose Controls/Head", "value": 0.0, "min": lo, "max": hi,
            "clamped": clamped, "slider": slider, "inputs": []}


class ArkitTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(len(arkit.NAMES), 52)
        self.assertEqual(len(set(arkit.NAMES)), 52)
        self.assertEqual(set(arkit.GENESIS9), set(arkit.NAMES))
        self.assertEqual(len({m for m, _ in arkit.GENESIS9.values()}), 46)

    def test_genesis9_table(self):
        self.assertEqual(table_problems(arkit.GENESIS9), [])

    def test_table_check_catches_mistakes(self):
        # negative controls: sides swapped, a sign flipped, the other eye's control, a misnamed morph
        bad = [("eyeBlinkLeft", ("facs_bs_EyeBlinkRight", 1.0)), ("jawLeft", ("facs_ctrl_JawLeft-Right", -1.0)),
               ("eyeLookInLeft", ("facs_ctrl_EyeLookSide-SideLeft", -1.0)),
               ("eyeLookOutRight", ("facs_ctrl_EyeLookSide-SideRight", -1.0)),
               ("eyeLookUpLeft", ("facs_ctrl_EyeLookUp-DownRight", 1.0)),
               ("mouthFrownLeft", ("facs_bs_MouthStretchLeft", 1.0))]
        for name, entry in bad:
            with self.subTest(name=name):
                self.assertTrue(table_problems(dict(arkit.GENESIS9, **{name: entry})))

    def test_layer(self):
        controls = [control("Genesis9:facs_ctrl_JawLeft-Right", -1.0, 1.0), control("facs_bs_JawOpen:Value"),
                    control("facs_ctrl_EyeLookSide-SideLeft:Value", -1.0, 1.0),
                    control("facs_bs_EyeBlinkLeft:Value", slider=False), control("Genesis9:facs_ctrl_Other")]
        lay = arkit.layer(controls, "Genesis9")
        self.assertEqual(lay["names"], ["eyeLookInLeft", "eyeLookOutLeft", "jawLeft", "jawRight", "jawOpen"])
        self.assertEqual(len(lay["missing"]), 47)
        self.assertIn("eyeBlinkLeft", lay["missing"])  # not a slider
        by_id = {t["id"]: t for t in lay["targets"]}
        self.assertEqual([t["id"] for t in lay["targets"]], ["Genesis9:facs_ctrl_JawLeft-Right",
                                                             "facs_bs_JawOpen:Value",
                                                             "facs_ctrl_EyeLookSide-SideLeft:Value"])
        self.assertEqual(by_id["Genesis9:facs_ctrl_JawLeft-Right"]["terms"], [["jawLeft", 1.0], ["jawRight", -1.0]])
        self.assertEqual(by_id["facs_ctrl_EyeLookSide-SideLeft:Value"]["terms"],
                         [["eyeLookInLeft", 1.0], ["eyeLookOutLeft", -1.0]])
        self.assertEqual((by_id["Genesis9:facs_ctrl_JawLeft-Right"]["min"],
                          by_id["Genesis9:facs_ctrl_JawLeft-Right"]["clamped"]), (-1.0, True))
        # the figure's node name does not matter, a property of another node is not the figure's
        renamed = [dict(c, id=c["id"].replace("Genesis9:", "Genesis9_2:")) for c in controls]
        self.assertEqual(arkit.layer(renamed, "Genesis9_2")["names"], lay["names"])
        self.assertEqual(arkit.layer(controls, "Other")["names"], ["eyeLookInLeft", "eyeLookOutLeft", "jawOpen"])
        self.assertEqual(arkit.layer([], "Genesis9")["names"], [])

    def test_own_values(self):
        jaw = {"id": "J", "min": -1.0, "max": 1.0, "clamped": True, "terms": [["jawLeft", 1.0], ["jawRight", -1.0]]}
        self.assertAlmostEqual(arkit.own_value(0.0, jaw, {"jawLeft": 0.3, "jawRight": 0.8}), -0.5)
        self.assertAlmostEqual(arkit.own_value(0.5, jaw, {"jawLeft": 1.0}), 1.0)  # clamped as Daz clamps it
        self.assertAlmostEqual(arkit.own_value(-0.25, jaw, {}), -0.25)
        free = dict(jaw, clamped=False)
        self.assertAlmostEqual(arkit.own_value(0.5, free, {"jawLeft": 1.0}), 1.5)
        out = arkit.own_values({"J": 0.1, "K": 0.7}, [jaw], {"jawRight": 0.4})
        self.assertAlmostEqual(out["J"], -0.3)
        self.assertEqual(out["K"], 0.7)

    def test_properties_round_trip(self):
        lay = arkit.layer([control("Genesis9:facs_ctrl_JawLeft-Right", -1.0, 1.0), control("facs_bs_JawOpen:Value")],
                          "Genesis9")
        props = arkit.to_properties(lay)

        def no_string_lists(x):  # what Blender ID properties refuse
            if isinstance(x, dict):
                return all(no_string_lists(v) for v in x.values())
            if isinstance(x, list):
                return all(isinstance(v, (dict, int, float, bool)) and no_string_lists(v) for v in x)
            return True

        self.assertTrue(no_string_lists(props))
        back = arkit.from_properties(props)
        self.assertEqual(back["names"], lay["names"])
        self.assertEqual(back["targets"], lay["targets"])
        self.assertEqual(arkit.from_properties(None), {"names": [], "targets": []})

    def test_own_property(self):
        name = arkit.own_property("Genesis9:facs_ctrl_JawLeft-Right")
        self.assertTrue(name.startswith("_dbb_own:"))  # hidden from the Custom Properties panel
        self.assertLessEqual(len(arkit.own_property("x" * 80).encode("utf-8")), sliders.NAME_BYTES)


if __name__ == "__main__":
    unittest.main()
