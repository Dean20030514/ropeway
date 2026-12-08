# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""tests/_real_daz.py: the live Daz tests refuse to run while Ferry's scripts are in a real content directory."""

import json
import os
import tempfile
import unittest

import _real_daz


class FerryScriptsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.local = os.path.join(self.root, "local")  # stands in for %LOCALAPPDATA%: never the real record
        self.libs = [os.path.join(self.root, n) for n in ("My Library", "Public Library")]
        for d in self.libs:
            os.makedirs(d)

    def put(self, folder, *names):
        os.makedirs(folder, exist_ok=True)
        for n in names:
            with open(os.path.join(folder, n), "w", encoding="utf-8") as f:
                f.write("//")
        return folder

    def record(self, *folders):
        os.makedirs(os.path.join(self.local, "Ferry"), exist_ok=True)
        record = {"scripts": {"folder": folders[0], "files": {}},
                  "old_scripts": [{"folder": f, "files": {}} for f in folders[1:]]}
        with open(os.path.join(self.local, "Ferry", "install.json"), "w", encoding="utf-8") as f:
            json.dump(record, f)

    def found(self):
        return _real_daz.ferry_scripts(self.libs, self.local)

    def test_nothing_installed(self):
        self.put(os.path.join(self.libs[0], "Scripts", "Other"), "Load from Blender.dsa")
        self.assertEqual(self.found(), [])

    def test_scripts_in_a_content_directory(self):
        folder = self.put(os.path.join(self.libs[1], "Scripts", "DazBlenderBridge"),
                          "Load from Blender.dsa", "Send to Blender.dsa", "dbb_export.js")
        self.assertEqual(sorted(self.found()), sorted(os.path.join(folder, n) for n in _real_daz.SCRIPTS))

    def test_one_menu_script_is_enough(self):
        folder = self.put(os.path.join(self.libs[0], "Scripts", "DazBlenderBridge"), "Send to Blender.dsa")
        self.assertEqual(self.found(), [os.path.join(folder, "Send to Blender.dsa")])

    def test_helpers_alone_do_not_count(self):
        self.put(os.path.join(self.libs[0], "Scripts", "DazBlenderBridge"), "dbb_export.js", "dbb_import.js")
        self.assertEqual(self.found(), [])

    def test_recorded_folder_outside_the_listed_directories(self):
        folder = self.put(os.path.join(self.root, "elsewhere", "Scripts", "DazBlenderBridge"), "Load from Blender.dsa")
        gone = os.path.join(self.root, "gone")
        self.record(gone, folder)
        self.assertEqual(self.found(), [os.path.join(folder, "Load from Blender.dsa")])

    def test_recorded_and_listed_folder_counted_once(self):
        folder = self.put(os.path.join(self.libs[0], "Scripts", "DazBlenderBridge"), "Load from Blender.dsa")
        self.record(folder)
        self.assertEqual(self.found(), [os.path.join(folder, "Load from Blender.dsa")])

    def test_broken_record_is_ignored(self):
        os.makedirs(os.path.join(self.local, "Ferry"))
        with open(os.path.join(self.local, "Ferry", "install.json"), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(self.found(), [])

    def test_refusal_names_the_scripts_and_the_way_out(self):
        text = _real_daz.refusal([r"C:\lib\Scripts\DazBlenderBridge\Load from Blender.dsa"])
        self.assertIn(r"C:\lib\Scripts\DazBlenderBridge\Load from Blender.dsa", text)
        self.assertIn("uninstall.cmd", text)
        self.assertIn("--no-daz", text)


if __name__ == "__main__":
    unittest.main()
