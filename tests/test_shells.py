# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Which target faces a geometry shell draws (format/SPEC.md "Shells")."""

import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import shells, synth


class DrawnFacesTest(unittest.TestCase):
    def setUp(self):
        self.cube = synth.cube_figure()  # face materials and face groups: [0, 1, 0, 0, 0, 0, 1, 1, 1, 1]
        self.shell = synth.cube_shell()["shell"]

    def test_hidden_material(self):
        self.assertEqual(shells.drawn_faces(self.cube, self.shell),
                         [True, False, True, True, True, True, False, False, False, False])

    def test_hidden_face_group_hides_a_shown_material(self):
        self.shell["materials"] = [0, 0]
        self.shell["face_groups"] = [False, True]
        self.assertEqual(shells.drawn_faces(self.cube, self.shell),
                         [False, True, False, False, False, False, True, True, True, True])

    def test_both_needed(self):
        self.shell["face_groups"] = [False, True]  # Lower hidden; Upper shown but its material (Cap) is hidden
        self.assertEqual(shells.drawn_faces(self.cube, self.shell), [False] * 10)

    def test_out_of_range_is_hidden(self):
        self.cube["mesh"]["face_materials"][0] = 5
        self.cube["mesh"]["face_group_indices"][2] = 7
        drawn = shells.drawn_faces(self.cube, self.shell)
        self.assertEqual(drawn[:3], [False, False, False])


if __name__ == "__main__":
    unittest.main()
