# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""tools/build_blender_ext.py, kept only for DazBlenderMCP until it has switched to `cargo xtask build-blender-ext`
(plan item 25.2; its tests are `cargo test -p xtask blender_ext`): deleted with the script."""

import importlib.util
import os
import tempfile
import unittest
from unittest import mock

import _support

_spec = importlib.util.spec_from_file_location(
    "build_blender_ext", os.path.join(_support.ROOT, "tools", "build_blender_ext.py"))
build_blender_ext = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_blender_ext)


class ExtensionTest(unittest.TestCase):
    def test_test_data_left_out(self):
        """dbb_format.synth makes test data; only tests and tools use it (plan item 13.2). The compiled module goes in
        (plan item 29)."""
        with tempfile.TemporaryDirectory(prefix="ferry-ext-") as tmp:
            names = os.listdir(os.path.join(build_blender_ext.assemble(tmp), "dbb_format"))
        self.assertIn("mailbox.py", names)
        self.assertNotIn("synth.py", names)
        self.assertEqual(sorted(set(names) & {"_core.pyd", "_core.abi3.so"}), build_blender_ext.modules())
        self.assertTrue(build_blender_ext.modules())

    def test_refuses_without_the_compiled_module(self):
        with mock.patch.object(build_blender_ext, "modules", return_value=[]), \
                tempfile.TemporaryDirectory(prefix="ferry-ext-") as tmp:
            with self.assertRaisesRegex(FileNotFoundError, "cargo xtask pymodule"):
                build_blender_ext.assemble(tmp)
            self.assertEqual(os.listdir(tmp), [])

    def test_blender_53_is_where_xtask_looks(self):
        """DazBlenderMCP loads this file by path (its tests/blender/item5a_scene.py): it must import nothing from tools/."""
        root = os.environ.get("DBB_BLENDER_ROOT") or (
            r"C:\Program Files\Blender Foundation" if os.name == "nt" else "/opt/blender")
        self.assertEqual(os.path.dirname(build_blender_ext.BLENDER), os.path.join(root, "Blender 5.3"))
        self.assertEqual(build_blender_ext.EXT_ID, "dbb_bridge")


if __name__ == "__main__":
    unittest.main()
