# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The server with a noisy start, for tests only: prints to stdout and writes to file descriptor 1 before serving.

python -I tests/noisy_server.py [--no-guard] --app daz --mailbox <folder>
With --no-guard the stdout guard is off (the negative control of test_stdio.py).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from dbmcp import server  # noqa: E402


def noise():
    print("noise from print()")
    sys.stdout.flush()
    os.write(1, b"noise from fd 1\n")


if __name__ == "__main__":
    args = sys.argv[1:]
    guard = "--no-guard" not in args
    sys.exit(server.main([a for a in args if a != "--no-guard"], guard=guard, before_serve=noise))
