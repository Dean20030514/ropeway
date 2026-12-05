"""Start the DazBlenderMCP server: python -I <repository>/src/dbmcp_server.py --app daz|blender [--mailbox <folder>]

`python -I` leaves this script's folder off sys.path, so it adds it itself.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dbmcp.server import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
