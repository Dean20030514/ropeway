# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""protocol/SPEC.md and the code must say the same thing: record tables vs records.RECORDS, and every numbered rule
covered by a test that names it ("rule M7")."""

import copy
import os
import re
import unittest

import _support
from dbmcp import records

SPEC = os.path.join(_support.ROOT, "protocol", "SPEC.md")
CELL_SPLIT = re.compile(r"(?<!\\)\|")
RULE_DEF = re.compile(r"^- \*\*([MSDB]\d+) ", re.M)
RULE_USE = re.compile(r"\brules? ([MSDB]\d+)(?: and ([MSDB]\d+))?")
TESTS = os.path.dirname(os.path.abspath(__file__))
# unit tests, and the live checks in an isolated Daz Studio or Blender (D1, D2, B1, B2, B4 need the program)
TEST_FILES = [os.path.join(TESTS, n) for n in os.listdir(TESTS) if n.startswith("test_") and n.endswith(".py")]
for _live in ("daz", "blender"):
    TEST_FILES += [os.path.join(TESTS, _live, n) for n in os.listdir(os.path.join(TESTS, _live)) if n.endswith(".py")]
# plan item 30: the Rust server's unit tests, the part of each file from #[cfg(test)] on (mailbox/src/records.rs
# checks its RECORDS against SPEC.md's tables itself); plan item 42: the mailbox crate's
RUST_SRCS = [os.path.join(_support.ROOT, d, "src") for d in ("rust", "mailbox")]
RUST_FILES = [os.path.join(s, n) for s in RUST_SRCS for n in os.listdir(s) if n.endswith(".rs")]


def parse_tables(text):
    """{record: {field: (type, required, values)}} from the '### <Record>' tables under '## Records'."""
    tables = {}
    in_records = False
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            in_records = line.strip() == "## Records"
            current = None
            continue
        if not in_records:
            continue
        if line.startswith("### "):
            current = line[4:].strip()
            tables[current] = {}
            continue
        if current is None or not line.startswith("|"):
            continue
        cells = [c.strip().replace("\\|", "|") for c in CELL_SPLIT.split(line.strip())[1:-1]]
        if cells[0] == "Field" or set(cells[0]) <= set("-"):
            continue
        values = tuple(v.strip().strip("`") for v in cells[3].split(",")) if cells[3] else ()
        tables[current][cells[0].strip("`")] = (cells[1], cells[2], values)
    return tables


def code_tables(recs):
    return {r: {f: (fd.type, fd.required, fd.values) for f, fd in fields.items()} for r, fields in recs.items()}


def differences(spec, code):
    out = []
    for r in sorted(set(spec) | set(code)):
        if r not in code or r not in spec:
            out.append(f"record {r} only in {'SPEC.md' if r in spec else 'records.py'}")
            continue
        for f in sorted(set(spec[r]) | set(code[r])):
            if spec[r].get(f) != code[r].get(f):
                out.append(f"{r}.{f}: SPEC.md {spec[r].get(f)} vs records.py {code[r].get(f)}")
        if list(spec[r]) != list(code[r]):
            out.append(f"{r}: field order differs")
    return out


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

    def test_tables_match_records(self):
        self.assertEqual(differences(parse_tables(self.text), code_tables(records.RECORDS)), [])

    def test_every_rule_is_tested(self):
        defined = rules_defined(self.text)
        self.assertEqual(len(defined), len(set(defined)), "a rule number is used twice")
        self.assertGreaterEqual(len(defined), 30)
        self.assertEqual(sorted(set(defined) - rules_tested()), [])
        self.assertEqual(sorted(rules_tested() - set(defined)), [], "tests name rules SPEC.md does not have")

    def test_checks_see_a_change(self):
        # guard for the guards: a changed table, or a rule without a test, must show up
        code = code_tables(records.RECORDS)
        for mutate in (lambda c: c["Reply"].pop("seconds"),
                       lambda c: c["Presence"].__setitem__("busy", ("string", "yes", ())),
                       lambda c: c["Content"].__setitem__("size", ("integer", "no", ())),
                       lambda c: c.pop("Error")):
            changed = copy.deepcopy(code)
            mutate(changed)
            self.assertNotEqual(differences(parse_tables(self.text), changed), [])
        extra = self.text + "\n- **M99 Untested.** A rule nobody tests.\n- **D99 Untested.** Nor this one.\n"
        self.assertEqual(sorted(set(rules_defined(extra)) - rules_tested()), ["D99", "M99"])


if __name__ == "__main__":
    unittest.main()
