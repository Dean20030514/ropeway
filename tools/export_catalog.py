# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write the tool catalog (src/dbmcp/catalog.py) as protocol/tools-<app>.json, which the Rust server embeds (plan
item 30.1). Until the Python catalog is removed (item 30.3), tests/test_tool_definitions.py checks that the two agree:
change catalog.py, then run `python -I tools/export_catalog.py`.

usage: python -I tools/export_catalog.py [--check]   (--check: exit 1 when a file differs, writing nothing)
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbmcp import catalog  # noqa: E402


def path_of(app):
    return os.path.join(ROOT, "protocol", f"tools-{app}.json")


def render(app):
    """The file's text: the server's instructions and its tool definitions, with the keys starting with "_"."""
    data = {"app": app, "instructions": catalog.instructions(app), "tools": catalog.tools(app)}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main(argv):
    check = "--check" in argv
    stale = []
    for app in sorted(catalog.APP_NAMES):
        text = render(app)
        path = path_of(app)
        try:
            with open(path, encoding="utf-8", newline="") as f:
                same = f.read() == text
        except OSError:
            same = False
        if same:
            continue
        stale.append(path)
        if not check:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    for path in stale:
        print(("differs: " if check else "wrote: ") + path)
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
