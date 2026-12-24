# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The TOML corpus for the Rust installer's reader (plan item 30.2): crates/installer/src/toml.rs must read each case as
Python's tomllib does, and tests/toml_cases.json holds what tomllib read. This test checks that file against tomllib
(TOML 1.1, Python 3.15 and later); `python -I tests/test_toml_cases.py --record` writes it after CASES change."""

import datetime
import json
import math
import os
import sys
import tomllib
import unittest

CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "toml_cases.json")

CASES = [
    # what Codex's config.toml holds
    'model = "gpt-6"\n\n[mcp_servers.node_repl]\ncommand = \'C:\\Tools\\node_repl.exe\'\nargs = []\n\n'
    '[mcp_servers.daz]\ncommand = "uvx"\nargs = ["daz-mcp-server@0.10.0"]\n\n[mcp_servers.daz.env]\nDAZ_PORT = "18811"\n',
    '[mcp_servers.x]\ncommand = "a"\nenv = { KEY = "v", OTHER = "w" }\nstartup_timeout_sec = 30\n',
    'developer_instructions = """\nline one\n  [mcp_servers.daz]\nline three"""\n[a]\nb = 1\n',
    "notice = '''\n[mcp_servers.daz]\ncommand = 'x'\n'''\n",
    '[profiles.fast]\nmodel = "gpt-6-mini"\n[profiles."with space"]\nmodel = "m"\n',
    "a = 1\r\nb = 2\r\n[t]\r\nc = 'x'\r\n",
    "# only a comment\n\n   \n",
    "",
    # keys
    'a.b.c = 1\na.b.d = 2\na.e = 3\n',
    '"quoted key" = 1\n\'literal key\' = 2\n"" = 3\n',
    'a . b = 1\n',
    '1234 = "digits"\n-_ = "dash"\n',
    '"a.b" = 1\na.b = 2\n',
    '[a]\nb.c = 1\n[a.b.d]\ne = 2\n',
    '[x.y.z.w]\n[x]\n',
    '[a.b]\nc = 1\n[a]\nd = 2\n',
    # strings
    r'a = "tab\there\nnew \"q\" \\ \u00e9 \U0001F600 \b\f\r"',
    r'a = "\e\x41"',
    'a = """\nfirst\nsecond"""\n',
    'a = """\\\n    folded \\\n    line"""\n',
    'a = """ends with quotes"""""\n',
    "a = '''x''''\n",
    "a = 'C:\\path\\no escapes'\n",
    "a = '''\nraw \\n\n'''\n",
    'a = "x" # comment\n',
    # numbers
    "a = 0\nb = +17\nc = -5\nd = 1_000\ne = 0xDEAD_beef\nf = 0o755\ng = 0b1101\n",
    "a = 3.14\nb = -0.01\nc = 5e+22\nd = 1e06\ne = -2E-2\nf = 6.626e-34\ng = 224_617.445_991\n",
    "a = inf\nb = +inf\nc = -inf\nd = nan\ne = +nan\nf = -0.0\n",
    "a = 9223372036854775807\nb = -9223372036854775808\n",
    "a = true\nb = false\n",
    # dates and times
    "a = 1979-05-27T07:32:00Z\nb = 1979-05-27T00:32:00-07:00\nc = 1979-05-27 07:32:00.999999\n",
    "a = 1979-05-27\nb = 07:32:00\nc = 00:32:00.5\nd = 1979-05-27t07:32:00+05:30\n",
    "a = 07:32\nb = 1979-05-27T07:32Z\n",
    "a = 2024-02-29\n",
    # arrays and inline tables
    'a = [1, 2, 3]\nb = ["x", \'y\']\nc = [[1, 2], ["a"]]\nd = [1, "mixed", 2.0, true]\n',
    'a = [\n  1, # one\n  2,\n]\n',
    'a = {}\nb = { x = 1, y = { z = "w" } }\nc = { d.e = 1 }\n',
    'a = {\n  x = 1, # first\n  y = 2,\n}\n',
    'a = [{ x = 1 }, { x = 2 }]\n',
    # arrays of tables
    '[[p]]\nname = "a"\n[[p]]\nname = "b"\n[p.sub]\nx = 1\n[[p.items]]\ny = 2\n',
    '[a]\n[[a.b]]\nc = 1\n[[a.b]]\nc = 2\n',
    # errors tomllib raises
    'a = 1\na = 2\n',
    '[a]\n[a]\n',
    '[a]\nb = 1\n[a.b]\n',
    '[a]\nb.c = 1\n[a.b]\n',
    '[a.b]\nc = 1\n[a]\nb.d = 2\n',
    'a.b = 1\n[a]\n',
    'a = {}\n[a.b]\n',
    'a = { b = 1 }\na.c = 2\n',
    'a = [1]\n[[a]]\n',
    '[[a]]\n[a]\n',
    'a = { b = 1, b = 2 }\n',
    'a = { b = { c = 1 }, b.d = 2 }\n',
    'a = "unterminated\n',
    'a = "bad \\q escape"\n',
    'a = "\\uD800"\n',
    'a = "\\u12"\n',
    "a = 'no\nnewline'\n",
    'a = """x\x01"""\n',
    "a = 01\n",
    "a = 1__0\n",
    "a = _1\n",
    "a = 1_\n",
    "a = 1.\n",
    "a = .5\n",
    "a = 1e\n",
    "a = +0x10\n",
    "a = 0x\n",
    "a = tru\n",
    "a = \n",
    "a b = 1\n",
    "a = 1 b = 2\n",
    "a = 2023-02-30\n",
    "a = 0000-01-01\n",
    "a = 1979-05-27T25:00:00\n",
    "# bad \x01 comment\n",
    "[a]]\n",
    "[[a]\n",
    "[a\n",
    "a = 1\rb = 2\n",
    "= 1\n",
    "a = [1 2]\n",
    "a = { b = 1 c = 2 }\n",
    "a = [1, 2\n",
    'a = """unterminated\n',
    "a = '''unterminated\n",
]


def comparable(value):
    """tomllib's result as the corpus writes it: dates "<datetime>", inf and nan as "<inf>", "<-inf>", "<nan>"."""
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [comparable(v) for v in value]
    if isinstance(value, (datetime.date, datetime.time)):
        return "<datetime>"
    if isinstance(value, float) and math.isnan(value):
        return "<nan>"
    if isinstance(value, float) and math.isinf(value):
        return "<inf>" if value > 0 else "<-inf>"
    return value


def read(text):
    try:
        return comparable(tomllib.loads(text))
    except tomllib.TOMLDecodeError:
        return None


def speaks_toml_1_1():
    try:
        tomllib.loads("a = {\nb = 1,\n}")
        return True
    except tomllib.TOMLDecodeError:
        return False


class TomlCorpusTest(unittest.TestCase):
    @unittest.skipUnless(speaks_toml_1_1(), "this tomllib reads TOML 1.0 only (Python before 3.15)")
    def test_corpus_is_what_tomllib_reads(self):
        with open(CORPUS, encoding="utf-8") as f:
            corpus = json.load(f)
        self.assertEqual([text for text, _ in corpus], CASES, "run python -I tests/test_toml_cases.py --record")
        for text, expected in corpus:
            with self.subTest(text):
                self.assertEqual(read(text), expected)

    def test_errors_and_values_both_covered(self):
        with open(CORPUS, encoding="utf-8") as f:
            corpus = json.load(f)
        self.assertGreater(sum(e is None for _, e in corpus), 30)
        self.assertGreater(sum(e is not None for _, e in corpus), 30)


if __name__ == "__main__":
    if sys.argv[1:] == ["--record"]:
        if not speaks_toml_1_1():
            sys.exit("record with Python 3.15 or later (TOML 1.1)")
        with open(CORPUS, "w", encoding="utf-8", newline="\n") as f:
            json.dump([[text, read(text)] for text in CASES], f, ensure_ascii=False, indent=1)
            f.write("\n")
    else:
        unittest.main()
