# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The release (plan item 11.2): every place that states the plugins' version agrees, and tools/build_release.py's
audit catches what must not ship (the DS6 SDK, Daz content, __pycache__) and checksums that do not match."""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile

import _support

sys.path.insert(0, os.path.join(_support.ROOT, "tools"))
import build_release  # noqa: E402


class VersionTest(unittest.TestCase):
    def test_versions_agree(self):
        found = build_release.versions()
        self.assertEqual(len(set(found.values())), 1, found)
        self.assertRegex(build_release.version(), r"^\d+\.\d+\.\d+$")

    def test_a_differing_version_is_caught(self):
        real = build_release.read

        def bumped(rel):
            text = real(rel)
            return text.replace('PLUGIN_VERSION: "', 'PLUGIN_VERSION: "9') if rel.endswith("dbb_import.js") else text

        build_release.read = bumped
        try:
            with self.assertRaisesRegex(ValueError, "dbb_import.js = 9"):
                build_release.version()
        finally:
            build_release.read = real


class ExtensionTest(unittest.TestCase):
    def test_test_data_left_out(self):
        """dbb_format.synth makes test data; only tests and tools use it (plan item 13.2)."""
        with tempfile.TemporaryDirectory(prefix="ferry-ext-") as tmp:
            names = os.listdir(os.path.join(build_release.build_blender_ext.assemble(tmp), "dbb_format"))
        self.assertIn("formula.py", names)
        self.assertNotIn("synth.py", names)


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ferry-release-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pkg = os.path.join(self.tmp, "Ferry-0.1.0")
        files = [*build_release.TOP_FILES, "VERSION", "daz/dsp_DazBlenderBridge.dll",
                 "Content/Scripts/DazBlenderBridge/Load from Blender.dsa",
                 "Content/Scripts/DazBlenderBridge/Send to Blender.dsa"]
        for rel in files:
            self.write(rel, rel.encode())
        self.ext = os.path.join(self.pkg, "blender", "dbb_bridge-0.1.0.zip")
        os.makedirs(os.path.dirname(self.ext))
        with zipfile.ZipFile(self.ext, "w") as z:
            z.writestr("blender_manifest.toml", "id = 'dbb_bridge'\n")
            z.writestr("dbb_format/schema.py", "")

    def write(self, rel, data=b"x"):
        path = os.path.join(self.pkg, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def sums(self):
        rels = sorted(os.path.relpath(os.path.join(d, f), self.pkg).replace("\\", "/")
                      for d, _, names in os.walk(self.pkg) for f in names if f != "SHA256SUMS.txt")
        with open(os.path.join(self.pkg, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.writelines(f"{build_release.digest(os.path.join(self.pkg, r))}  {r}\n" for r in rels)

    def test_a_good_package_passes(self):
        self.sums()
        self.assertEqual(build_release.audit(self.pkg), [])

    def test_pycache_and_sdk_and_content_are_caught(self):
        self.write("Content/Scripts/DazBlenderBridge/__pycache__/x.pyc")
        self.write("daz/include/dzapp.h")
        self.write("daz/dzcore.lib")
        self.write("Content/data/DAZ 3D/Genesis 9/morph.dsf")
        self.sums()
        problems = build_release.audit(self.pkg)
        for name in ("__pycache__", "dzapp.h", "dzcore.lib", "morph.dsf"):
            self.assertTrue(any(name in p for p in problems), (name, problems))

    def test_an_empty_pycache_folder_is_caught(self):
        os.makedirs(os.path.join(self.pkg, "Content", "__pycache__"))
        self.sums()
        self.assertTrue(any("__pycache__" in p for p in build_release.audit(self.pkg)))

    def test_inside_the_extension_zip(self):
        with zipfile.ZipFile(self.ext, "a") as z:
            z.writestr("dbb_format/__pycache__/schema.cpython-313.pyc", b"")
        self.sums()
        self.assertTrue(any(":dbb_format/__pycache__" in p for p in build_release.audit(self.pkg)))

    def test_checksums(self):
        self.sums()
        self.write("README.md", b"changed after the sums")
        self.write("extra.txt")
        os.remove(os.path.join(self.pkg, "CHANGELOG.md"))
        problems = build_release.audit(self.pkg)
        self.assertIn("checksum differs: README.md", problems)
        self.assertIn("not in SHA256SUMS.txt: extra.txt", problems)
        self.assertIn("listed but missing: CHANGELOG.md", problems)
        self.assertIn("missing: CHANGELOG.md", problems)


if __name__ == "__main__":
    unittest.main()
