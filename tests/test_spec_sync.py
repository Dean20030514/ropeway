# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""protocol/SPEC.md and the tests must say the same thing: every numbered rule covered by a test that names it
("rule M7"). The record tables are checked against the mailbox crate's RECORDS by its own test
(mailbox/src/records.rs `records_match_the_spec`, plan item 42)."""

import os
import re
import unittest

import _support

SPEC = os.path.join(_support.ROOT, "protocol", "SPEC.md")
RULE_DEF = re.compile(r"^- \*\*([MSDB]\d+) ", re.M)
RULE_USE = re.compile(r"\brules? ([MSDB]\d+)(?: and ([MSDB]\d+))?")
TESTS = os.path.dirname(os.path.abspath(__file__))
# unit tests, and the live checks in an isolated Daz Studio or Blender (D1, D2, B1, B2, B4 need the program)
TEST_FILES = [os.path.join(TESTS, n) for n in os.listdir(TESTS) if n.startswith("test_") and n.endswith(".py")]
for _live in ("daz", "blender"):
    TEST_FILES += [os.path.join(TESTS, _live, n) for n in os.listdir(os.path.join(TESTS, _live)) if n.endswith(".py")]
# plan item 30: the Rust server's unit tests, the part of each file from #[cfg(test)] on; plan item 42: the mailbox
# crate's
RUST_SRCS = [os.path.join(_support.ROOT, d, "src") for d in ("rust", "mailbox")]
RUST_FILES = [os.path.join(s, n) for s in RUST_SRCS for n in os.listdir(s) if n.endswith(".rs")]


def rules_defined(text):
    return RULE_DEF.findall(text)


def rules_tested():
    found = set()
    for path in TEST_FILES + RUST_FILES:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if path.endswith(".rs"):
            text = text[text.find("#[cfg(test)]"):] if "#[cfg(test)]" in text else ""
        for a, b in RULE_USE.findall(text):
            found.update(x for x in (a, b) if x)
    return found


class SpecSyncTest(unittest.TestCase):
    def setUp(self):
        with open(SPEC, encoding="utf-8") as f:
            self.text = f.read()

    def test_every_rule_is_tested(self):
        defined = rules_defined(self.text)
        self.assertEqual(len(defined), len(set(defined)), "a rule number is used twice")
        self.assertGreaterEqual(len(defined), 30)
        self.assertEqual(sorted(set(defined) - rules_tested()), [])
        self.assertEqual(sorted(rules_tested() - set(defined)), [], "tests name rules SPEC.md does not have")

    def test_checks_see_a_change(self):
        # guard for the guard: a rule without a test must show up
        extra = self.text + "\n- **M99 Untested.** A rule nobody tests.\n- **D99 Untested.** Nor this one.\n"
        self.assertEqual(sorted(set(rules_defined(extra)) - rules_tested()), ["D99", "M99"])


if __name__ == "__main__":
    unittest.main()
