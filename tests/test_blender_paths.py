# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""tools/blender_paths.py: Blender and its Python on Windows and on Linux (CI, plan item 16.1)."""

import os
import sys
import tempfile
import unittest

import _support
sys.path.insert(0, os.path.join(_support.ROOT, "tools"))
import blender_paths  # noqa: E402


class PathsTest(unittest.TestCase):
    def test_windows(self):
        root = blender_paths.WINDOWS_ROOT
        self.assertEqual(blender_paths.executable("5.2", "win32", {}), os.path.join(root, "Blender 5.2", "blender.exe"))
        self.assertEqual(blender_paths.python("5.3", "win32", {}),
                         os.path.join(root, "Blender 5.3", "5.3", "python", "bin", "python.exe"))

    def test_linux(self):
        with tempfile.TemporaryDirectory() as root:
            env = {"DBB_BLENDER_ROOT": root}
            self.assertEqual(blender_paths.executable("5.3", "linux", env), os.path.join(root, "Blender 5.3", "blender"))
            bin_dir = os.path.join(root, "Blender 5.3", "5.3", "python", "bin")
            self.assertEqual(blender_paths.python("5.3", "linux", env), os.path.join(bin_dir, "python3"))  # not there
            os.makedirs(bin_dir)
            for name in ("python3.9", "python3.13", "python3.13-config", "pip3"):
                open(os.path.join(bin_dir, name), "w").close()
            self.assertEqual(blender_paths.python("5.3", "linux", env), os.path.join(bin_dir, "python3.13"))
        self.assertEqual(blender_paths.root("linux", {}), "/opt/blender")
        self.assertEqual(blender_paths.root("linux", {"DBB_BLENDER_ROOT": ""}), "/opt/blender")

    def test_root_from_the_environment(self):
        self.assertEqual(blender_paths.root("win32", {"DBB_BLENDER_ROOT": "D:/B"}), "D:/B")
        self.assertEqual(blender_paths.executable("5.2", "win32", {"DBB_BLENDER_ROOT": "D:/B"}),
                         os.path.join("D:/B", "Blender 5.2", "blender.exe"))


if __name__ == "__main__":
    unittest.main()
