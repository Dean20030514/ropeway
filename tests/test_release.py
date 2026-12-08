# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The release package's checks without building it: one version everywhere, the changelog entry, the package files."""

import os
import sys
import unittest

import _support
from dbmcp import __version__

sys.path.insert(0, os.path.join(_support.ROOT, "tools"))
import build_release  # noqa: E402

LOG = """# 更新日志

## 0.2.01
newer
## 0.2.0（未发布）

body line

### 内容
- a
## 0.1.0
old
## 0.3.0

## 0.0.9.1
odd
"""


class ReleaseTest(unittest.TestCase):
    def test_versions_agree(self):
        cmake, log = build_release.read(build_release.CMAKE), build_release.read(build_release.CHANGELOG)
        self.assertEqual(build_release.cmake_version(cmake), __version__)
        self.assertEqual(build_release.version_problems(__version__, cmake, log), [])

    def test_changelog_entry(self):
        entry = build_release.changelog_entry
        self.assertEqual(entry(LOG, "0.2.0"), "body line\n\n### 内容\n- a")
        self.assertEqual(entry(LOG, "0.1.0"), "old")
        self.assertIsNone(entry(LOG, "0.3.0"))  # empty
        self.assertIsNone(entry(LOG, "0.4.0"))  # missing
        self.assertIsNone(entry(LOG, "0.0.9"))  # only 0.0.9.1
        self.assertIsNone(entry(LOG, "0.2"))  # only 0.2.0 and 0.2.01

    def test_version_problems(self):
        cmake = "cmake_minimum_required(VERSION 3.28)\nproject(DazBlenderMCPPlugin VERSION 0.1.0 LANGUAGES CXX)\n"
        self.assertEqual(build_release.version_problems("0.1.0", cmake, LOG), [])
        self.assertEqual(build_release.version_problems("0.2.0", cmake, LOG),
                         ["daz/plugin/CMakeLists.txt has version 0.1.0, the server 0.2.0"])
        self.assertEqual(build_release.version_problems("0.1.0", cmake, "# 更新日志\n"),
                         ["CHANGELOG.md has no entry for 0.1.0"])
        self.assertEqual(len(build_release.version_problems("0.4.0", "project(X)\n", LOG)), 2)

    def test_package_files(self):
        self.assertEqual(build_release.TOP_FILES["CHANGELOG.md"], "CHANGELOG.md")
        missing = [src for src in build_release.TOP_FILES.values() if not os.path.isfile(os.path.join(_support.ROOT, src))]
        self.assertEqual(missing, [])

    def test_install_guide_names_this_version(self):
        guide = build_release.read(os.path.join(_support.ROOT, "docs", "安装与使用.md"))
        self.assertIn(f"DazBlenderMCP-{__version__}.zip", guide)


if __name__ == "__main__":
    unittest.main()
