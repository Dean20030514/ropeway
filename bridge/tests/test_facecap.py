# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.facecap: Live Link Face CSV and Face Cap TXT recordings as ARKit name curves (plan item 9.3b)."""

import math
import unittest

import _support  # noqa: F401
from dbb_format import arkit, facecap, synth

FORWARD, UP = [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]  # Daz: +Z forward, +Y up, +X the figure's left


def close(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def matrix_close(a, b, tol=1e-6):
    return all(close(r, s, tol) for r, s in zip(a, b))


def axis_problems(llf, fc):
    """What is wrong with the head conventions (format/SPEC.md "ARKit names"): Live Link Face yaw to the figure's
    right, pitch chin up, roll top to the right; Face Cap x chin down, y to the figure's left, z top to the right."""
    out = []
    a = 20.0
    if not facecap.apply(llf(math.radians(a), 0, 0), FORWARD)[0] < -0.3:
        out.append("LLF yaw")
    if not facecap.apply(llf(0, math.radians(a), 0), FORWARD)[1] > 0.3:
        out.append("LLF pitch")
    if not facecap.apply(llf(0, 0, math.radians(a)), UP)[0] < -0.3:
        out.append("LLF roll")
    if not facecap.apply(fc(a, 0, 0), FORWARD)[1] < -0.3:
        out.append("Face Cap x")
    if not facecap.apply(fc(0, a, 0), FORWARD)[0] > 0.3:
        out.append("Face Cap y")
    if not facecap.apply(fc(0, 0, a), UP)[0] < -0.3:
        out.append("Face Cap z")
    return out


class NamesTest(unittest.TestCase):
    def test_columns(self):
        for column, name in (("EyeBlinkLeft", "eyeBlinkLeft"), ("eyeBlink_L", "eyeBlinkLeft"),
                             ("EYEBLINK_l", "eyeBlinkLeft"), ("mouthSmile_R", "mouthSmileRight"),
                             ("jawOpen", "jawOpen"), (" TongueOut ", "tongueOut"), ("MouthLeft", "mouthLeft")):
            self.assertEqual(facecap.arkit_name(column), name, column)
        for column in ("HeadYaw", "Foo_L", "Timecode", "", "eyeBlink_X"):
            self.assertIsNone(facecap.arkit_name(column), column)
        self.assertEqual({facecap.arkit_name(c) for c in synth.LLF_COLUMNS}, set(arkit.NAMES))
        self.assertEqual({facecap.arkit_name(synth.facecap_name(n)) for n in arkit.NAMES}, set(arkit.NAMES))

    def test_mirrored(self):
        self.assertEqual(facecap.mirrored("eyeBlinkLeft"), "eyeBlinkRight")
        self.assertEqual(facecap.mirrored("jawRight"), "jawLeft")
        self.assertEqual(facecap.mirrored("jawOpen"), "jawOpen")


class ReadTest(unittest.TestCase):
    def setUp(self):
        self.values, self.head = synth.capture_curves(130)

    def check_names(self, cap):
        self.assertEqual(set(cap["names"]), set(arkit.NAMES))
        for n in arkit.NAMES:
            self.assertTrue(close(cap["names"][n], self.values[n]), n)

    def test_live_link_face(self):
        text, secs = synth.llf_csv(self.values, self.head)  # crosses midnight, quarter frames on odd rows
        cap = facecap.read_capture(text)
        self.assertEqual((cap["format"], cap["rate"], cap["eyes"], cap["unknown"]), ("llf", 60, True,
                                                                                    [synth.CAPTURE_EXTRA]))
        self.assertTrue(close(cap["times"], secs, 1e-8))
        self.check_names(cap)
        for k in (0, 37, 129):
            want = facecap.llf_rotation(*[math.radians(a) for a in self.head[k]])
            self.assertTrue(matrix_close(cap["head"][k], want), k)

    def test_live_link_face_names_any_case(self):
        text, _ = synth.llf_csv(self.values, self.head)
        header, rest = text.split("\n", 1)
        header = header.replace(",JawOpen,", ",jawopen,").replace(",MouthSmileLeft,", ",mouthSmile_L,")
        self.check_names(facecap.read_capture(header + "\n" + rest))

    def test_live_link_face_30(self):
        text, secs = synth.llf_csv(self.values, self.head, rate=30, start=(10, 0, 0, 3))
        cap = facecap.read_capture("﻿" + text)
        self.assertEqual(cap["rate"], 30)
        self.assertTrue(close(cap["times"], secs, 1e-8))

    def test_face_cap(self):
        text, secs = synth.facecap_txt(self.values, self.head)
        cap = facecap.read_capture(text)
        self.assertEqual((cap["format"], cap["eyes"], cap["unknown"]), ("facecap", True, [synth.CAPTURE_EXTRA]))
        self.assertTrue(close(cap["times"], secs, 1e-9))
        self.check_names(cap)
        for k in (0, 64, 129):
            self.assertTrue(matrix_close(cap["head"][k], facecap.facecap_rotation(*self.head[k])), k)

    def test_refused(self):
        with self.assertRaises(ValueError):
            facecap.read_capture("hello,world\n1,2\n")
        text, _ = synth.llf_csv(self.values, self.head)
        lines = text.splitlines()
        with self.assertRaises(ValueError):  # a row cut short
            facecap.read_capture("\n".join(lines[:5] + [lines[5][:40]]))
        with self.assertRaises(ValueError):  # header only
            facecap.read_capture(lines[0])
        fc, _ = synth.facecap_txt(self.values, self.head)
        with self.assertRaises(ValueError):  # no bs line
            facecap.read_capture("\n".join(x for x in fc.splitlines() if not x.startswith("bs,")))
        with self.assertRaises(ValueError):
            facecap.read_capture(fc + "zz,1,2\n")


class HeadTest(unittest.TestCase):
    def test_axes(self):
        self.assertEqual(axis_problems(facecap.llf_rotation, facecap.facecap_rotation), [])

    def test_axes_check_catches_flips(self):
        # negative controls: each sign or axis mistake makes the check above fail
        for llf in (lambda y, p, r: facecap.llf_rotation(-y, p, r), lambda y, p, r: facecap.llf_rotation(p, y, r),
                    lambda y, p, r: facecap.llf_rotation(y, p, -r)):
            self.assertTrue(axis_problems(llf, facecap.facecap_rotation))
        for fc in (lambda x, y, z: facecap.facecap_rotation(-x, y, z), lambda x, y, z: facecap.facecap_rotation(y, x, z),
                   lambda x, y, z: facecap.facecap_rotation(x, y, -z)):
            self.assertTrue(axis_problems(facecap.llf_rotation, fc))

    def test_axes_through_files(self):
        # each head column read as its axis: one angle at a time in a file of each kind
        values, _ = synth.capture_curves(3)
        for k, (axis, vec, sign) in enumerate(((0, FORWARD, -1), (1, FORWARD, 1), (0, UP, -1))):
            head = [tuple(20.0 if j == k else 0.0 for j in range(3))] * 3
            cap = facecap.read_capture(synth.llf_csv(values, head)[0])
            self.assertGreater(sign * facecap.apply(cap["head"][1], vec)[axis], 0.3, ("llf", k))
        for k, (axis, vec, sign) in enumerate(((1, FORWARD, -1), (0, FORWARD, 1), (0, UP, -1))):
            head = [tuple(20.0 if j == k else 0.0 for j in range(3))] * 3
            cap = facecap.read_capture(synth.facecap_txt(values, head)[0])
            self.assertGreater(sign * facecap.apply(cap["head"][1], vec)[axis], 0.3, ("facecap", k))

    def test_split(self):
        m = facecap.llf_rotation(0.5, -0.3, 0.2)
        parts = facecap.split_rotation(m, [f for _, f in facecap.HEAD_SPLIT])
        self.assertAlmostEqual(sum(f for _, f in facecap.HEAD_SPLIT), 1.0)
        total = parts[0]
        for p in parts[1:]:
            total = facecap.matmul(total, p)
        self.assertLess(facecap.angle_between(total, m), 1e-9)
        reversed_total = facecap.matmul(facecap.matmul(parts[2], parts[1]), parts[0])  # the parts share the axis
        self.assertLess(facecap.angle_between(reversed_total, m), 1e-9)
        short = facecap.split_rotation(m, [0.4, 0.4, 0.1])  # negative control: shares not adding up to 1
        total = facecap.matmul(facecap.matmul(short[0], short[1]), short[2])
        self.assertGreater(math.degrees(facecap.angle_between(total, m)), 0.5)
        half = facecap.rotation([0.0, 1.0, 0.0], math.pi)  # about pi
        axis, angle = facecap.axis_angle(half)
        self.assertAlmostEqual(angle, math.pi)
        self.assertTrue(close([abs(x) for x in axis], [0.0, 1.0, 0.0]))


class OptionsTest(unittest.TestCase):
    def setUp(self):
        values, head = synth.capture_curves(40)
        self.cap = facecap.read_capture(synth.llf_csv(values, head)[0])

    def test_swap_sides(self):
        swapped = facecap.swap_sides(self.cap)
        self.assertEqual(swapped["names"]["eyeBlinkRight"], self.cap["names"]["eyeBlinkLeft"])
        self.assertEqual(swapped["names"]["jawLeft"], self.cap["names"]["jawRight"])
        self.assertEqual(swapped["names"]["jawOpen"], self.cap["names"]["jawOpen"])
        yaw = facecap.read_capture(synth.llf_csv(synth.capture_curves(3)[0], [(20.0, 0.0, 15.0)] * 3)[0])
        m = facecap.swap_sides(yaw)["head"][0]
        self.assertGreater(facecap.apply(m, FORWARD)[0], 0.3)  # turns to the left instead
        self.assertGreater(facecap.apply(m, UP)[0], 0.2)  # tips to the left instead

    def test_calibrate(self):
        row = 7
        cal = facecap.calibrate(self.cap, row)
        for n, vals in cal["names"].items():
            self.assertEqual(vals[row], 0.0)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in vals))
            base, orig = self.cap["names"][n][row], self.cap["names"][n]
            k = max(range(len(orig)), key=lambda i: orig[i])
            if base < 1.0 - 1e-6:
                self.assertAlmostEqual(cal["names"][n][k], (orig[k] - base) / (1.0 - base))
        self.assertLess(facecap.angle_between(cal["head"][row], facecap.rotation([1.0, 0.0, 0.0], 0.0)), 1e-9)
        k = 20  # the others: the neutral turn taken away
        back = facecap.matmul(cal["head"][k], self.cap["head"][row])
        self.assertLess(facecap.angle_between(back, self.cap["head"][k]), 1e-9)
        with self.assertRaises(ValueError):
            facecap.calibrate(self.cap, len(self.cap["times"]))

    def test_frames(self):
        self.assertEqual(facecap.frames([0.0, 0.5, 1.25], 24, 10), [10.0, 22.0, 40.0])


if __name__ == "__main__":
    unittest.main()
