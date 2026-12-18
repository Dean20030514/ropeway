# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.animation (plan item 10.1): what importers key for an animated package, checked against the cube figure's
animation as synth models it (format/SPEC.md "Animation")."""

import copy
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import animation, pose, synth

TOL = 1e-9


def _close(a, b, tol=TOL):
    return animation.same(a, b, tol)


class AnimationTest(unittest.TestCase):
    def setUp(self):
        self.manifest, self.objects = synth.cube_figure_package(sliders=True, graft=True, animated=True)
        self.fig = self.objects["CubeFigure"]
        self.family = [self.fig, self.objects["CubeCap"]]
        self.chains = {"CubeFigure": [self.fig], "CubeCap": [self.objects["CubeCap"], self.fig]}
        self.count = self.manifest["timeline"]["frame_count"]
        self.frames = [synth.cube_frame(f) for f in animation.frames(self.manifest["timeline"])]
        self.keys = animation.figure_keys(self.family, self.chains, self.count)

    def test_timeline(self):
        self.assertEqual(animation.frames(self.manifest["timeline"]), list(range(13)))
        self.assertEqual(animation.series([4.0], 3), [4.0, 4.0, 4.0])

    def test_poses_are_what_daz_shows(self):
        for f, fr in enumerate(self.frames):
            want = {p["bone"]: p for p in fr["pose"]}
            for name, p in self.keys["poses"][f].items():
                for k in ("rotation", "translation", "scale", "general_scale"):
                    self.assertTrue(_close(p[k], want[name][k]), (f, name, k))
            self.assertEqual(set(self.keys["centers"][f]), set(fr["centers"]))
            for name, c in fr["centers"].items():
                self.assertTrue(_close(self.keys["centers"][f][name], c), (f, name))

    def test_user_part_on_bone_keys(self):
        bones = self.keys["bones"]
        for f in range(self.count):
            t = synth._anim_t(f)
            # upper's Z: the user's 5t, Smile's part taken out; X and Y as shown
            self.assertTrue(_close(bones[("upper", "rotation")][f], [synth.UPPER_X + 30.0 * t, 10.0 * t, 5.0 * t]))
            self.assertTrue(_close(bones[("tip", "translation")][f], [0.0, 0.0, 0.0]))  # all Happy's part
            self.assertTrue(_close(bones[("lower", "translation")][f], [3.0 * t, 0.0, 0.0]))
            self.assertTrue(_close(bones[("lower", "scale")][f], [1.0 + 0.1 * t] * 3))
            self.assertTrue(_close(bones[("tip", "scale")][f], [1.0, 1.0 + 0.25 * t, 1.0]))
            # upper does not inherit lower's scale; Blender's bones do: its own scale over lower's
            self.assertTrue(_close(bones[("upper", "scale")][f], [1.0 / (1.0 + 0.1 * t)] * 3))
        self.assertEqual(set(bones), {("lower", "rotation"), ("lower", "translation"), ("lower", "scale"),
                                      ("upper", "rotation"), ("upper", "scale"), ("tip", "rotation"),
                                      ("tip", "translation"), ("tip", "scale")})
        self.assertIn(("tip", "rotation", "x"), self.keys["driven"])
        self.assertEqual(self.keys["warnings"], [])

    def test_sliders_and_morphs(self):
        for f, fr in enumerate(self.frames):
            for cid, v in fr["own"].items():
                self.assertAlmostEqual(self.keys["sliders"][cid][f], v, places=12)
            self.assertAlmostEqual(self.keys["morphs"][("CubeFigure", "Stretch")][f], fr["stretch"], places=12)
        self.assertEqual(set(self.keys["morphs"]), {("CubeFigure", "Stretch")})

    def test_blender_chain_with_compensation_matches_daz(self):
        """Bones that all inherit scale, with the keyed scales, put every bone where Daz's rule puts it."""
        skeleton = self.fig["skeleton"]
        inheriting = [dict(b, inherits_scale=True) for b in skeleton]
        for f, fr in enumerate(self.frames):
            daz = pose.world_matrices(skeleton, fr["pose"], fr["world"], fr["centers"])
            blender_pose = []
            for p in fr["pose"]:
                q = copy.deepcopy(p)
                if ("upper" == p["bone"]):
                    q["scale"], q["general_scale"] = self.keys["bones"][("upper", "scale")][f], 1.0
                blender_pose.append(q)
            model = pose.world_matrices(inheriting, blender_pose, fr["world"], fr["centers"])
            for b in skeleton:
                self.assertTrue(_close(model[b["name"]], daz[b["name"]], 1e-9), (f, b["name"]))
            # negative control: without the compensation upper and tip are off
            plain = pose.world_matrices(inheriting, fr["pose"], fr["world"], fr["centers"])
            if abs(synth._anim_t(f)) > 0.1:
                self.assertFalse(_close(plain["tip"], daz["tip"], 1e-3), f)

    def test_unlisted_and_constant_properties(self):
        static = {("control", "A"): 1.0, ("morph", "M"): 0.0, ("bone", "b", "rotation", "x"): 5.0}
        per_frame = [{("control", "A"): 1.0, ("morph", "M"): 0.5, ("bone", "b", "rotation", "x"): float(i)}
                     for i in range(3)]
        got = animation.to_channels(static, per_frame)
        self.assertEqual(got, [{"morph": "M", "values": [0.5]},
                               {"bone": "b", "channel": "rotation", "axis": "x", "values": [0.0, 1.0, 2.0]}])
        self.assertEqual(animation.channel_record(("bone", "b", "general_scale", None), [1.0]),
                         {"bone": "b", "channel": "general_scale", "values": [1.0]})

    def test_world_series(self):
        hat = animation.world_series(self.objects["Hat"], self.count)
        self.assertTrue(_close(hat[0], self.frames[0]["hat"]))
        cap = animation.world_series(self.objects["CubeCap"], self.count)
        self.assertEqual(len(cap), self.count)
        self.assertTrue(_close(cap[5], self.objects["CubeCap"]["world_matrix"]))

    def test_fitted_figure_lists_only_its_own_bones(self):
        cap = self.objects["CubeCap"]
        cap["animation"] = {"world_matrices": [cap["world_matrix"]],
                            "channels": [{"bone": "upper", "channel": "rotation", "axis": "x", "values": [99.0]}]}
        keys = animation.figure_keys(self.family, self.chains, self.count)
        self.assertTrue(_close(keys["poses"][0]["upper"]["rotation"][0], synth.UPPER_X - 30.0))

    def test_static_frame_is_the_package(self):
        """At ANIM_CURRENT the keys are what the importer's static pose sets."""
        f = synth.ANIM_CURRENT - synth.ANIM_START
        p = {q["bone"]: q for q in self.fig["pose"]}
        self.assertTrue(_close(self.keys["poses"][f]["upper"]["rotation"], p["upper"]["rotation"]))
        self.assertTrue(_close(self.keys["bones"][("upper", "scale")][f], [1.0, 1.0, 1.0]))


if __name__ == "__main__":
    unittest.main()
