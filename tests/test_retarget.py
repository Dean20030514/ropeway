# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 27: the bone name tables (dbb_format.retarget) on the skeletons dbb_format.synth makes and on name
lists written out here (Mixamo's prefixes, CMU, DAZ-style BVH)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dbb_format import retarget, synth  # noqa: E402

G9 = [b["name"] for b in synth.genesis_person("genesis9")["skeleton"]]
G38 = [b["name"] for b in synth.genesis_person("genesis38")["skeleton"]]
CMU = ["Hips", "LHipJoint", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RHipJoint", "RightUpLeg", "RightLeg",
       "RightFoot", "RightToeBase", "LowerBack", "Spine", "Spine1", "Neck", "Neck1", "Head", "LeftShoulder", "LeftArm",
       "LeftForeArm", "LeftHand", "LeftFingerBase", "LeftHandIndex1", "LThumb", "RightShoulder", "RightArm",
       "RightForeArm", "RightHand", "RightFingerBase", "RightHandIndex1", "RThumb"]
DAZ_BVH = ["hip", "abdomen", "chest", "neck", "head", "leftEye", "rightEye", "lCollar", "lShldr", "lForeArm", "lHand",
           "rCollar", "rShldr", "rForeArm", "rHand", "lButtock", "lThigh", "lShin", "lFoot", "rButtock", "rThigh",
           "rShin", "rFoot"]


class Names(unittest.TestCase):
    def test_prefixes(self):
        for name in ("mixamorig:LeftArm", "mixamorig1:LeftArm", "mixamorig12:LeftArm", "LeftArm", "mixamorigLeftArm",
                     "mixamorig_LeftArm", "Armature|mixamorig:LeftArm", "left_arm"):
            self.assertEqual(retarget.normalize(name), "leftarm", name)

    def test_leaves(self):
        for name in ("mixamorig:HeadTop_End", "mixamorig1:LeftHandIndex4", "LeftToe_End", "Bip01 L Finger0Nub"):
            self.assertTrue(retarget.is_leaf(name), name)
        for name in ("lShldrBend", "mixamorig:LeftHandIndex3", "l_index3", "LeftFoot"):
            self.assertFalse(retarget.is_leaf(name), name)
        self.assertFalse(retarget.is_leaf("LeftToe_End", children=1))


class Kinds(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(retarget.target_kind(G9), "genesis9")
        self.assertEqual(retarget.target_kind(G38), "genesis38")
        self.assertIsNone(retarget.target_kind([j["name"] for j in synth.mixamo_skeleton()]))

    def test_sources(self):
        for prefix in ("mixamorig:", "mixamorig1:", ""):
            names = [j["name"] for j in synth.mixamo_skeleton(prefix)]
            self.assertEqual(retarget.source_kind(names), ("mixamo", 52), prefix)
        self.assertEqual(retarget.source_kind(CMU)[0], "cmu")
        self.assertEqual(retarget.source_kind(DAZ_BVH)[0], "daz_bvh")
        self.assertEqual(retarget.source_kind(G9)[0], "genesis9")
        self.assertEqual(retarget.source_kind(G38)[0], "genesis38")


class Maps(unittest.TestCase):
    def test_mixamo_onto_genesis9(self):
        names = [j["name"] for j in synth.mixamo_skeleton("mixamorig1:")]
        m = retarget.bone_map(names, G9)
        self.assertEqual((m["source"], m["target"], m["unknown"], m["missing"]), ("mixamo", "genesis9", [], []))
        self.assertEqual(len(m["map"]), 52)
        self.assertEqual(m["map"]["mixamorig1:Spine2"], "spine3")
        self.assertEqual(m["map"]["mixamorig1:LeftHandMiddle3"], "l_mid3")
        self.assertEqual(m["map"]["mixamorig1:RightToeBase"], "r_toes")
        self.assertEqual(len(set(m["map"].values())), 52)  # no figure bone twice

    def test_mixamo_onto_genesis8(self):
        names = [j["name"] for j in synth.mixamo_skeleton()]
        m = retarget.bone_map(names, G38)
        self.assertEqual((m["unknown"], m["missing"]), ([], []))
        self.assertEqual(m["map"]["mixamorig:LeftArm"], "lShldrBend")
        self.assertEqual(m["map"]["mixamorig:RightForeArm"], "rForearmBend")
        self.assertEqual(m["map"]["mixamorig:LeftUpLeg"], "lThighBend")
        self.assertEqual(m["map"]["mixamorig:LeftHandIndex2"], "lIndex2")
        self.assertEqual(sorted(retarget.twist_pairs("genesis38", m["map"])),
                         sorted((s + p + "Bend", s + p + "Twist") for s in "lr" for p in ("Shldr", "Forearm", "Thigh")))
        self.assertEqual(retarget.twist_pairs("genesis9", m["map"]), [])

    def test_own_kind_maps_every_bone(self):
        for names in (G9, G38):
            m = retarget.bone_map(names, names)
            self.assertEqual(m["map"], {n: n for n in names})
            self.assertEqual((m["unknown"], m["missing"]), ([], []))
        self.assertEqual(retarget.twist_pairs("genesis38", {n: n for n in G38}), [])

    def test_genesis8_motion_onto_genesis9(self):
        m = retarget.bone_map(G38, G9)
        self.assertEqual(m["map"]["lShldrTwist"], "l_upperarm")  # the Twist's world turn is the whole upper arm's
        self.assertNotIn("lShldrBend", m["map"])
        self.assertEqual(m["missing"], [])

    def test_cmu_and_daz_bvh(self):
        m = retarget.bone_map(CMU, G9)
        self.assertEqual(m["missing"], [])
        self.assertEqual(m["map"]["LowerBack"], "spine1")
        self.assertEqual(m["map"]["LThumb"], "l_thumb1")
        self.assertIn("LHipJoint", m["unknown"])
        m = retarget.bone_map(DAZ_BVH, G38)
        self.assertEqual(m["missing"], [])
        self.assertEqual(m["map"]["lShldr"], "lShldrBend")
        self.assertEqual(sorted(m["unknown"]), ["lButtock", "leftEye", "rButtock", "rightEye"])

    def test_missing_and_leaves(self):
        names = [j["name"] for j in synth.mixamo_skeleton() if "LeftUpLeg" not in j["name"]]
        m = retarget.bone_map(names + ["mixamorig:HeadTop_End"], G9, leaves=["mixamorig:HeadTop_End"])
        self.assertEqual(m["missing"], ["l_thigh"])
        self.assertEqual(m["unknown"], [])
        self.assertEqual(retarget.bone_map(names, [])["missing"], list(retarget.ESSENTIAL))  # no figure: all missing

    def test_canonical_pairs(self):
        names = [j["name"] for j in synth.mixamo_skeleton()]
        m = retarget.bone_map(names, G38)
        pairs = retarget.canonical_pairs(m["map"], "mixamo", "genesis38")
        self.assertEqual(pairs["l_upperarm"], ("mixamorig:LeftArm", "lShldrBend"))
        self.assertEqual(pairs["hip"], ("mixamorig:Hips", "hip"))
        edited = dict(m["map"], **{"mixamorig:LeftArm": "rShldrBend"})  # a user's own choice, by the figure's bone
        self.assertEqual(retarget.canonical_pairs(edited, "mixamo", "genesis38")["r_upperarm"][0], "mixamorig:LeftArm")
        own = retarget.canonical_pairs({n: n for n in G38}, "genesis38", "genesis38")
        self.assertEqual(own["l_upperarm"], ("lShldrBend", "lShldrBend"))


if __name__ == "__main__":
    unittest.main()
