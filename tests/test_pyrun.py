# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Running Python for run_blender_python without Blender (blender/ropeway/ai/pyrun.py): rule B5."""

import json
import unittest

import _support  # noqa: F401 - puts blender/ropeway on sys.path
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

    def test_lean_results(self):
        # rule S20: null, empty, flags at their usual value and totals equal to the list beside them are left out, at
        # every level; list items, numbers, other strings and the values of value, default and custom_properties stay
        full = {"file": None, "needs_save": False, "frame": 0, "name": "", "objects": [
                    {"name": "Cube", "parent": None, "visible": True, "selected": False, "modifiers": [],
                     "modifiers_total": 0, "children": ["a", None], "children_total": 2},
                    {"name": "Lamp", "visible": False, "selected": True, "hide": True, "shape_keys": ["k"],
                     "shape_keys_total": 7, "materials": [None]}],
                "custom_properties": {"flag": False, "none": None, "list": []}, "value": [], "default": None,
                "checks": {"unused": {"count": 0, "items": [], "more": False},
                           "modifiers": [{"name": "Sub", "show_viewport": True, "show_render": False, "enabled": True}]},
                "selected": ["Lamp"], "selected_total": 1, "truncated": False, "ok": False}
        self.assertEqual(pyrun.lean(full), {
            "frame": 0, "name": "", "objects": [
                {"name": "Cube", "children": ["a", None]},
                {"name": "Lamp", "visible": False, "selected": True, "hide": True, "shape_keys": ["k"],
                 "shape_keys_total": 7, "materials": [None]}],
            "custom_properties": {"flag": False, "none": None, "list": []}, "value": [], "default": None,
            "checks": {"unused": {"count": 0}, "modifiers": [{"name": "Sub", "show_render": False}]},
            "selected": ["Lamp"], "ok": False})
        self.assertEqual(pyrun.lean([{"a": None}, 3, "x"]), [{}, 3, "x"])
        # negative control: a flag not on the lists keeps its false, a total without its list stays
        self.assertEqual(pyrun.lean({"needs_restart": False, "count_total": 0}), {"needs_restart": False,
                                                                                  "count_total": 0})

    def test_what_a_file_load_is_told_with(self):
        # rule B5 (plan item 29c): nothing without a load; the file open now, whether unsaved changes were lost, that
        # it cannot be undone, and that DazBlenderMCP must be enabled again when it stopped listening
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
