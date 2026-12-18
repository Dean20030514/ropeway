# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Daz scripts read and write the exchange format version dbb_format.schema names, and export it: DazBlenderMCP reads
FORMAT_VERSION from dbb_export.js and dbb_import.js to see a version mismatch early (AGENTS.md "Sibling
repositories")."""

import os
import re
import unittest

import _support
from dbb_format import schema

DAZ_SCRIPTS = os.path.join(_support.ROOT, "daz", "Scripts", "DazBlenderBridge")
VERSION_CONST = re.compile(r'^const FORMAT_VERSION = "([^"]*)";$', re.M)
EXPORTS = re.compile(r"^module\.exports = \{$(.*?)^\};$", re.M | re.S)
EXPORTED = re.compile(r"^\s+FORMAT_VERSION: FORMAT_VERSION,", re.M)


def format_version(text):
    """(the script's FORMAT_VERSION constant or None, whether its module.exports carries it)."""
    consts = VERSION_CONST.findall(text)
    exports = EXPORTS.search(text)
    return consts[0] if len(consts) == 1 else None, bool(exports and EXPORTED.search(exports.group(1)))


class DazVersionTest(unittest.TestCase):
    def test_scripts_export_the_format_version(self):
        for name in ("dbb_export.js", "dbb_import.js"):
            with open(os.path.join(DAZ_SCRIPTS, name), encoding="utf-8") as f:
                self.assertEqual(format_version(f.read()), (schema.FORMAT_VERSION, True), name)

    def test_check_sees_a_change(self):
        # guard for the guard: another version, a second constant or a missing export must show up
        text = 'const FORMAT_VERSION = "0.9";\n\nmodule.exports = {\n    a: a,\n    FORMAT_VERSION: FORMAT_VERSION,\n};\n'
        self.assertEqual(format_version(text), ("0.9", True))
        self.assertEqual(format_version(text.replace('"0.9"', '"0.8"')), ("0.8", True))
        self.assertEqual(format_version('const FORMAT_VERSION = "0.8";\n' + text)[0], None)
        self.assertEqual(format_version(text.replace("    FORMAT_VERSION: FORMAT_VERSION,\n", "")), ("0.9", False))


if __name__ == "__main__":
    unittest.main()
