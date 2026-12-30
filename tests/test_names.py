# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Every name the extension reads is there (root plan item 145). Python says that one is missing only when the line runs,
and only some figures reach every line: the engine export read `sent`, which it had not imported, for a corrective with a
vertex group, and no other figure showed it.
"""

import ast
import builtins
import os
import symtable
import unittest

ADDON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender", "ropeway")
# what Python gives every module, a package's __init__.py and the body of a class
GIVEN = {*dir(builtins), "__file__", "__path__", "__builtins__", "__module__", "__qualname__"}


def _scopes(table):
    yield table
    for inner in table.get_children():
        yield from _scopes(inner)


def undefined(source, path="<sample>"):
    """[(line, name)]: the names `source` reads that neither it nor Python defines, each once for a function or class that
    reads it. A name that is there for a part of the time only, as before its first line or after a `del`, passes."""
    tree = ast.parse(source, path)
    stars = [(n.lineno, "*") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.names[0].name == "*"]
    if stars:  # nobody can say what it brings along
        return stars
    top = symtable.symtable(source, path, "exec")
    named = {n.target.id for n in ast.walk(tree) if isinstance(n, ast.NamedExpr)}  # := in a comprehension names it outside
    there, read = set(GIVEN), set()
    for table in _scopes(top):
        for name in table.get_symbols():
            made = name.is_assigned() or name.is_imported() or name.get_name() in named
            if made and (table is top or name.is_declared_global()):
                there.add(name.get_name())
            elif name.is_referenced() and name.is_global():
                read.add((name.get_name(), table.get_lineno()))
    lines = sorted((n.lineno, n.id) for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load))
    missing = {name for _line, name in lines} - there  # the compiler has names of its own, which no line has
    return sorted({(next(line for line, n in lines if n == name and line >= start), name)
                   for name, start in read if name in missing})


class NamesTest(unittest.TestCase):
    def test_every_name_the_extension_reads_is_there(self):
        files = sorted(os.path.join(d, f) for d, _, names in os.walk(ADDON) for f in names if f.endswith(".py"))
        self.assertGreater(len(files), 30)
        missing = []
        for path in files:
            with open(path, encoding="utf-8") as f:
                missing += [f"{os.path.relpath(path, ADDON)}:{line}: {name}" for line, name in undefined(f.read(), path)]
        self.assertEqual(missing, [])

    def test_a_missing_name_is_found(self):
        """As the export had it, and wherever else a name can be read."""
        for source, want in (
                ("from . import hair\ndef f(o):\n    if o:\n        o *= sent.weights(o)[:, None]\n", [(4, "sent")]),
                ("x = 1\nprint(x, y)\n", [(2, "y")]),
                ("class A(Base):\n    size = SIZE\n    def f(self):\n        return size\n",
                 [(1, "Base"), (2, "SIZE"), (4, "size")]),
                ("def f():\n    return [g(x) for x in range(3)]\nh\n", [(2, "g"), (3, "h")]),
                ("def f(a=late):\n    b = 1\n    return lambda: a + b + c\n", [(1, "late"), (3, "c")]),
                ("def f():\n    global n\n    return n\n", [(3, "n")]),
                ("def f():\n    b = 1\ndef g():\n    b.a = 1\n    del b.a\n", [(4, "b")]),
                ("@wraps\ndef f(x) -> None:\n    try:\n        x()\n    except Missing as e:\n        raise e\n",
                 [(1, "wraps"), (5, "Missing")]),
                ("from os.path import *\nprint(join)\n", [(1, "*")])):
            with self.subTest(source=source):
                self.assertEqual(undefined(source), want)

    def test_a_name_that_is_there_passes(self):
        for source in (
                "import os.path\nfrom sys import argv as a, path\ndef f():\n    return os, a, path, len, ValueError, late\nlate = 1\n",
                "def f():\n    global made\n    made = 1\ndef g():\n    return made\n",
                "def f(a, *b, c=1, **d):\n    def g():\n        nonlocal a\n        a = b\n        return c, d\n    return g\n",
                "class A:\n    size = 1\n    other = size\n    name = __qualname__, __module__\n    def f(self):\n"
                "        return super().f(), __class__, A\n",
                "print([(y := x) for x in range(3)], y)\nprint({k: v for k, v in {}.items()}, {i for i in ()})\n",
                "for i in ():\n    pass\nprint(i)\nwith open(__file__) as f, open(__name__):\n    f\ndel f\n",
                "try:\n    pass\nexcept OSError as e:\n    print(e, __doc__, __package__, __spec__)\n",
                "match 1:\n    case {'a': a, **rest} if a:\n        print(rest)\n    case [first, *others]:\n"
                "        print(first, others)\n",
                "n: int = 1\ndef f[T](x: T) -> T:\n    return x, n\ntype Pair[S] = tuple[S, S]\n"):
            with self.subTest(source=source):
                self.assertEqual(undefined(source), [])


if __name__ == "__main__":
    unittest.main()
