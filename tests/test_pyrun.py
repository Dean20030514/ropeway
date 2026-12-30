# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Running Python for run_blender_python without Blender (blender/ropeway/ai/pyrun.py): rule B5."""

import json
import unittest

import _mailbox  # noqa: F401 - puts blender/ropeway on sys.path
from ai import pyrun


def run(code, describe=None, limit=pyrun.MAX_TEXT, **names):
    value, printed = pyrun.run(code, dict(names), describe, limit)
    return json.loads(value), printed


class PyRunTest(unittest.TestCase):
    def test_value_of_last_expression_and_print(self):
        # rule B5: the value is that of the last expression; print() is collected
        value, printed = run("x = 2\nprint('hi', x)\nx * 21")
        self.assertEqual(value, 42)
        self.assertEqual(printed, "hi 2\n")
        self.assertEqual(run("y = 1")[0], None)  # no trailing expression: null
        self.assertEqual(run("")[0], None)
        self.assertEqual(run("{'a': [1, 2.5, None, True]}")[0], {"a": [1, 2.5, None, True]})
        self.assertEqual(run("n + 1", n=4)[0], 5)  # the caller's names are there
        # rule S13: the value's JSON is compact; a string keeps its own spaces
        self.assertEqual(pyrun.value_json({"k": [1, 2], "v": "a, b: c"}), '{"k":[1,2],"v":"a, b: c"}')

    def test_errors_name_the_line_and_keep_what_was_printed(self):
        # rule B5
        with self.assertRaises(pyrun.CodeError) as cm:
            run("print('before')\na = 1\nraise ValueError('nope')\n")
        e = cm.exception
        self.assertEqual((e.message, e.line, e.printed), ("ValueError: nope", 3, "before\n"))
        self.assertIn("(line 3)", e.text())
        self.assertIn("printed before the error:\nbefore", e.text())
        with self.assertRaises(pyrun.CodeError) as cm:
            run("x = 1\ndef f(:\n")
        self.assertEqual(cm.exception.line, 2)
        self.assertTrue(cm.exception.message.startswith("SyntaxError"))
        with self.assertRaises(pyrun.CodeError) as cm:
            run("def f():\n    return 1 / 0\n\nf()")
        self.assertEqual(cm.exception.line, 2)  # the innermost line of the user's code
        self.assertTrue(cm.exception.message.startswith("ZeroDivisionError"))

    def test_exit_never_reaches_the_host(self):
        # rule B5: sys.exit() and KeyboardInterrupt in the code become failures, not the end of Blender
        for code in ("import sys\nsys.exit(3)", "raise KeyboardInterrupt"):
            with self.assertRaises(pyrun.CodeError):
                run(code)

    def test_values_that_are_not_json(self):
        # rule B5: unknown objects become their text, non-finite floats strings, keys strings
        value, _ = run("class T:\n    def __str__(self):\n        return 'a T'\n[T(), float('nan'), {1: 'one'}]")
        self.assertEqual(value, ["a T", "nan", {"1": "one"}])
        value, _ = run("list(range(1500))")
        self.assertEqual(len(value), pyrun.MAX_ITEMS + 1)
        self.assertEqual(value[-1], "... 500 more")
        value, _ = run("x = []\nx.append(x)\nx")  # a cycle ends at the depth limit
        self.assertIsInstance(value, list)

    def test_numpy_values(self):
        # rule B5: numpy's arrays and numbers, which Blender's foreach_get fills and mathutils gives, come as data, not
        # as their text. numpy is not here: a stand-in with its tolist()
        class Array:
            def __init__(self, items):
                self.items = items

            def tolist(self):
                return self.items

            def __str__(self):
                return "[1. 2.]"
        self.assertEqual(run("a", a=Array([[1.0, 2.0], [3.0, 4.0]]))[0], [[1.0, 2.0], [3.0, 4.0]])
        self.assertEqual(run("{'mean': a}", a=Array(2.5))[0], {"mean": 2.5})  # a numpy number's gives one number
        value = run("a", a=Array(list(range(1500))))[0]  # cut as a list is
        self.assertEqual((len(value), value[-1]), (pyrun.MAX_ITEMS + 1, "... 500 more"))
        same = Array(None)
        same.items = same  # what gives itself back is its text
        self.assertEqual(run("a", a=same)[0], "[1. 2.]")
        self.assertEqual(run("a", a=Array)[0][:7], "<class ")  # the class has the method too

        class Broken(Array):
            def tolist(self):
                raise ValueError("no buffer")
        self.assertEqual(run("a", a=Broken(1))[0], "[1. 2.]")

    def test_a_large_array_is_cut_before_it_is_converted(self):
        # rule B5: tolist() makes a Python object of every number (a 4K picture's pixels took seconds and gigabytes), so
        # an array is cut before it, along each axis as a list is, and says how many are left out. numpy is not here: a
        # stand-in that counts the numbers it converts
        converted = []

        class Array:
            """Counts from 0 along its last axis first, as numpy's arange(...).reshape(shape)."""

            def __init__(self, shape, kept=None):
                self.shape, self.kept, self.ndim = shape, kept or shape, len(shape)

            def __getitem__(self, cuts):
                return Array(self.shape, tuple(c.stop for c in (cuts if isinstance(cuts, tuple) else (cuts,))))

            def tolist(self):
                def rows(axis, first):
                    if axis == self.ndim:
                        converted[-1] += 1
                        return first
                    step = 1
                    for n in self.shape[axis + 1:]:
                        step *= n
                    return [rows(axis + 1, first + i * step) for i in range(self.kept[axis])]
                converted.append(0)
                return rows(0, 0)

        out = pyrun.to_data(Array((5000,)))
        self.assertEqual((out[:2], out[999:], converted), ([0, 1], [999, "... 4000 more"], [1000]))
        out = pyrun.to_data(Array((1500, 3)))
        self.assertEqual((out[0], out[999:], converted[1:]), ([0, 1, 2], [[2997, 2998, 2999], "... 500 more"], [3000]))
        out = pyrun.to_data(Array((2, 1200)))  # the inner axis is the long one
        self.assertEqual([row[0] for row in out], [0, 1200])
        self.assertEqual(([row[999:] for row in out], converted[2:]),
                         ([[999, "... 200 more"], [2199, "... 200 more"]], [2000]))
        # a picture: 1000 of 1200 pixels of a row, and 6 rows, 24000 numbers, which are more than MAX_TEXT holds
        out = pyrun.to_data(Array((300, 1200, 4)))
        self.assertEqual((out[6:], out[5][0], out[0][1000:], converted[3:]),
                         (["... 294 more"], [24000, 24001, 24002, 24003], ["... 200 more"], [24000]))
        text = json.loads(pyrun.value_json(Array((300, 1200, 4))))
        self.assertTrue(text.startswith("[[[0,1,2,3],[4,5,6,7],") and text.endswith("...[cut]"), text[:40])
        self.assertEqual(pyrun.to_data(Array((3, 0))), [[], [], []])
        self.assertEqual(pyrun.to_data(Array(())), 0)  # no axis: one number
        self.assertEqual(pyrun.to_data(memoryview(b"abc")), [97, 98, 99])  # Python's own, with ndim and shape as well

    def test_describe_hook(self):
        # rule B5: Blender's types are described by the Blender side's function
        class Obj:
            name = "Cube"

        def describe(v):
            return {"type": "Object", "name": v.name} if isinstance(v, Obj) else pyrun.NOT_MINE

        value, _ = run("[o, 1]", describe, o=Obj())
        self.assertEqual(value, [{"type": "Object", "name": "Cube"}, 1])

    def test_cut_at_the_limit(self):
        # rule B5: values and printed output are cut at the limit
        value, printed = run("print('p' * 50)\n'v' * 50", limit=10)
        self.assertEqual(value, "v" * 10 + "...[cut]")
        self.assertEqual(printed, "p" * 10 + "...[cut]")
        value, _ = run("list(range(100))", limit=20)
        self.assertIsInstance(value, str)  # JSON longer than the limit becomes a cut string
        self.assertTrue(value.endswith("...[cut]"))

    def test_what_a_file_load_is_told_with(self):
        # rule B5 (plan item 29c): nothing without a load; the file open now, whether unsaved changes were lost, that
        # it cannot be undone, and that Ropeway must be enabled again when it stopped listening
        self.assertEqual(pyrun.load_notes([], "C:/x.blend", True), [])
        notes = pyrun.load_notes([False, True], r"C:\作品\scene.blend", True)
        self.assertEqual(len(notes), 2, notes)
        self.assertIn('Blender now has the file "C:\\作品\\scene.blend" open', notes[0])
        self.assertIn("unsaved changes, which are lost", notes[1])
        self.assertIn("cannot be undone", notes[1])
        notes = pyrun.load_notes([False], "", False)
        self.assertIn("a new, unsaved file open", notes[0])
        self.assertIn("had no unsaved changes", notes[1])
        self.assertIn("enable it again in Blender's Preferences > Add-ons", notes[2])
        self.assertIn("x" * 500 + "...[cut]", pyrun.load_notes([True], "x" * 900, True)[0])


if __name__ == "__main__":
    unittest.main()
