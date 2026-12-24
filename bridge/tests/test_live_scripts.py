# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Python scripts under tests/daz run only in live acceptances (Daz runs, docs/ai/agents/acceptance-commands.md):
each one with a main guard must still import. Plan item 26.2's merge moved `load` into tests/_support.py and left four
of them importing it from check_sliders_g9 and check_shape_g9; nothing else ran them (found 2026-12-17)."""

import glob
import importlib.util
import os
import sys
import unittest

DAZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daz")
GUARD = '\nif __name__ == "__main__":'


class LiveScriptsImport(unittest.TestCase):
    def test_every_guarded_script_imports(self):
        scripts = []
        for path in sorted(glob.glob(os.path.join(DAZ, "*.py"))):
            with open(path, encoding="utf-8") as f:
                if GUARD not in f.read():
                    continue
            scripts.append(path)
            name = os.path.basename(path)[:-3]
            with self.subTest(name):
                spec = importlib.util.spec_from_file_location(f"live_script_{name}", path)
                assert spec is not None and spec.loader is not None
                module = importlib.util.module_from_spec(spec)
                saved = list(sys.path)
                try:
                    spec.loader.exec_module(module)
                finally:
                    sys.path[:] = saved
                self.assertTrue(callable(getattr(module, "main", None)), f"{name} has no main()")
        self.assertEqual(len(scripts), 13)  # the others are `cargo xtask accept` now (root plan item 68.3)


if __name__ == "__main__":
    unittest.main()
