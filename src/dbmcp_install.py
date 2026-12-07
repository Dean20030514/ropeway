"""Install, remove or check DazBlenderMCP: python -I <folder>/dbmcp_install.py [install|uninstall|status] [options]

From the repository: python -I src/dbmcp_install.py <action> --package release/DazBlenderMCP-<version>. The release
package carries this script in server/, so after an install it also sits in %USERPROFILE%\\.dazblendermcp\\server and
`uninstall` works without the zip; install.py at the package root is what install.cmd runs.
`python -I` leaves this script's folder off sys.path, so it adds it itself.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dbmcp.installer import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
