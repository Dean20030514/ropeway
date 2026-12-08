# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Every source file starts with the license header (user decision 2026-12-08, plan item 16): GPL-3.0-or-later with the
GPLv3 section 7 permission of LICENSE-EXCEPTION.txt, which only the copyright holders can grant, so each file says so.

Python, PowerShell and CMakeLists.txt use '#', C++, DAZ Script and JavaScript '//', .cmd 'rem', .def ';'. A .dsa's
filetype line and a .cmd's '@echo off' stay first. A blank line follows the header. A file adapted from
DazBlenderBridge (Ferry; its top comment says so) carries Ferry's copyright line after ours, as Ferry's own files do
(Ferry commit 4dd1899).
"""

import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPDX = "SPDX-License-Identifier: GPL-3.0-or-later"
OURS = "Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors"
FERRY = "Copyright (C) 2026 Dean20030514 and Ferry contributors"
EXCEPTION = "Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt."
ADAPTED = "Adapted from " + "DazBlenderBridge"  # split so this file does not count as adapted
TOP_LINES = 40  # where a file's top comment or docstring says it is adapted
PREFIXES = {".py": "# ", ".ps1": "# ", ".cpp": "// ", ".h": "// ", ".dsa": "// ", ".js": "// ", ".cmd": "rem ",
            ".def": "; "}
FIRST = {".dsa": "// DAZ Studio version 6 filetype DAZ Script", ".cmd": "@echo off"}
OUTPUT_DIRS = {".git", "build", "dist", "release", "work", "__pycache__"}


def prefix_of(path):
    """The comment prefix of a source file, or None for a file that is not checked."""
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    if name == "CMakeLists.txt":
        return "# "
    return PREFIXES.get(os.path.splitext(name)[1].lower())


def adapted(text):
    return ADAPTED in "\n".join(text.splitlines()[:TOP_LINES])


def header(prefix, from_ferry):
    return [prefix + line for line in [SPDX, OURS] + ([FERRY] if from_ferry else []) + [EXCEPTION]]


def first_line(path, text):
    """The line that stays above the header (a .dsa's filetype line, a .cmd's '@echo off'), or None."""
    first = FIRST.get(os.path.splitext(path)[1].lower())
    return first if first and text.splitlines()[:1] == [first] else None


def problems(path, text):
    """[] when `text`, the content of source file `path`, starts with its license header, else one message."""
    lines = text.splitlines()
    start = 1 if first_line(path, text) else 0
    want = header(prefix_of(path), adapted(text)) + [""]
    got = lines[start:start + len(want)]
    if got == want:
        return []
    return [f"{path}: from line {start + 1} expected\n    " + "\n    ".join(want) + f"\n  found {got!r}"]


def source_files():
    """The checked files of the repository: tracked and untracked but not ignored ones, so a new file counts before
    it is staged. An exported tree (git archive) or a machine without git is walked instead."""
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        paths = [p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        paths = []
        for folder, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in OUTPUT_DIRS]
            paths += [os.path.relpath(os.path.join(folder, f), ROOT).replace(os.sep, "/") for f in files]
    return sorted(p for p in set(paths) if prefix_of(p) and os.path.isfile(os.path.join(ROOT, p)))


class LicenseHeaders(unittest.TestCase):
    def test_every_source_file_starts_with_the_header(self):
        files = source_files()
        self.assertGreater(len(files), 100)
        bad = []
        for path in files:
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                bad += problems(path, f.read())
        if bad:
            self.fail(f"{len(bad)} of {len(files)} source files lack the license header:\n" + "\n".join(bad[:5]))

    def test_the_check_refuses_a_missing_or_wrong_header(self):
        py = "\n".join(header("# ", False)) + '\n\n"""A module."""\n'
        self.assertEqual(problems("a.py", py), [])
        self.assertEqual(problems("a.py", py.replace("\n", "\r\n")), [])  # .ps1 and .cmd keep CRLF
        self.assertTrue(problems("a.py", '"""A module."""\n'))  # none
        self.assertTrue(problems("a.py", py.replace("DazBlenderMCP", "Someone")))  # another holder
        self.assertTrue(problems("a.py", py.replace(EXCEPTION, "")))  # no section 7 line
        self.assertTrue(problems("a.py", py.replace('\n\n"""', '\n"""')))  # no blank line after it
        self.assertTrue(problems("a.cpp", py))  # the wrong comment syntax
        from_ferry = f'"""A module.\n\n{ADAPTED} src/x.py."""\n'
        self.assertTrue(problems("a.py", "\n".join(header("# ", False)) + "\n\n" + from_ferry))  # Ferry's line missing
        self.assertEqual(problems("a.py", "\n".join(header("# ", True)) + "\n\n" + from_ferry), [])
        self.assertTrue(problems("a.py", "\n".join(header("# ", True)) + '\n\n"""A module."""\n'))  # not adapted
        dsa = FIRST[".dsa"] + "\n" + "\n".join(header("// ", False)) + "\n\n// A scene.\n"
        self.assertEqual(problems("a.dsa", dsa), [])
        self.assertEqual(problems("a.dsa", dsa.split("\n", 1)[1]), [])  # a .dsa compiled into the plugin has none
        self.assertTrue(problems("a.dsa", "\n".join(header("// ", False)) + "\n" + FIRST[".dsa"] + "\n\n"))
        cmd = "@echo off\r\n" + "\r\n".join(header("rem ", False)) + "\r\n\r\nrem Run it.\r\n"
        self.assertEqual(problems("a.cmd", cmd), [])
        self.assertTrue(problems("a.cmd", cmd.replace("rem SPDX", "REM SPDX")))
        self.assertEqual([prefix_of(p) for p in ("x/CMakeLists.txt", "LICENSE-EXCEPTION.txt", "a.json", "a.def")],
                         ["# ", None, None, "; "])


if __name__ == "__main__":
    unittest.main()
