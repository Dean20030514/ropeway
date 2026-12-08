# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""format/SPEC.md record tables and src/dbb_format/schema.py RECORDS must say the same thing."""

import copy
import os
import re
import unittest

import _support
from dbb_format import schema

SPEC = os.path.join(_support.ROOT, "format", "SPEC.md")
CELL_SPLIT = re.compile(r"(?<!\\)\|")


def parse_spec(text):
    """{record: {field: (type, required, values)}} from the '### <Record>' tables under '## Records'."""
    records = {}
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
            records[current] = {}
            continue
        if current is None or not line.startswith("|"):
            continue
        cells = [c.strip().replace("\\|", "|") for c in CELL_SPLIT.split(line.strip())[1:-1]]
        if cells[0] in ("Field",) or set(cells[0]) <= set("-"):
            continue
        field = cells[0].strip("`")
        values = tuple(v.strip().strip("`") for v in cells[3].split(",")) if cells[3] else ()
        records[current][field] = (cells[1], cells[2], values)
    return records


def schema_as_tables(records):
    return {r: {f: (fd.type, fd.required, fd.values) for f, fd in fields.items()} for r, fields in records.items()}


def differences(spec, code):
    out = []
    for r in sorted(set(spec) | set(code)):
        if r not in code:
            out.append(f"record {r} only in SPEC.md")
            continue
        if r not in spec:
            out.append(f"record {r} only in schema.py")
            continue
        for f in sorted(set(spec[r]) | set(code[r])):
            if spec[r].get(f) != code[r].get(f):
                out.append(f"{r}.{f}: SPEC.md {spec[r].get(f)} vs schema.py {code[r].get(f)}")
        if list(spec[r]) != list(code[r]):
            out.append(f"{r}: field order differs")
    return out


class SpecSyncTest(unittest.TestCase):
    def setUp(self):
        with open(SPEC, encoding="utf-8") as f:
            self.spec = parse_spec(f.read())

    def test_tables_match_schema(self):
        self.assertEqual(differences(self.spec, schema_as_tables(schema.RECORDS)), [])

    def test_every_type_is_known(self):
        for record, fields in schema.RECORDS.items():
            for name, field in fields.items():
                type_ = field.type
                while True:
                    kind, inner = _support.strip_type(type_)
                    if kind in ("array", "map"):
                        type_ = inner
                        continue
                    break
                known = inner in schema.RECORDS or inner in schema.BASE_TYPES
                self.assertTrue(known, f"{record}.{name}: unknown type {field.type}")
                self.assertIn(field.required, ("yes", "no", "figure"))

    def test_comparator_sees_a_change(self):
        # guard for the guard: a changed, removed or added field must show up as a difference
        code = schema_as_tables(schema.RECORDS)
        for mutate in (
            lambda c: c["Mesh"].pop("vertex_count"),
            lambda c: c["Bone"].__setitem__("rotation_order", ("string", "yes", ("XYZ",))),
            lambda c: c["Morph"].__setitem__("extra", ("number", "no", ())),
            lambda c: c.pop("Skin"),
        ):
            changed = copy.deepcopy(code)
            mutate(changed)
            self.assertNotEqual(differences(self.spec, changed), [])


if __name__ == "__main__":
    unittest.main()
