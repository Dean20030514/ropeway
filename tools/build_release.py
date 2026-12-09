# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build the release package (plan item 6): release/DazBlenderMCP-<version>/ and release/DazBlenderMCP-<version>.zip.

Usage: python -I tools/build_release.py [--no-blender-build]
- The Daz plugin must be built first (python -I tools/build_daz_plugin.py); a DLL older than any file under daz/plugin
  is refused, since the tool script is compiled into it.
- The Blender extension zip is rebuilt with tools/build_blender_ext.py --zip (heavy: starts Blender 5.3 in a throwaway
  profile), unless --no-blender-build is given and dist/ already has this version's zip.
- Refuses unless daz/plugin/CMakeLists.txt has the server's version and CHANGELOG.md has an entry for it.
- Writes SHA256SUMS.txt inside the package, <zip>.sha256 next to the zip, and <name>-notes.md (this version's
  CHANGELOG.md entry, for the GitHub release). Installs nothing.
Exit code 0 = built.
"""

import hashlib
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from dbmcp import __version__  # noqa: E402

import build_blender_ext  # noqa: E402

NAME = f"DazBlenderMCP-{__version__}"
DLL = os.path.join(ROOT, "build", "daz-plugin", "Release", "dsp_DazBlenderMCP.dll")
EXT_ZIP = os.path.join(ROOT, "dist", f"{build_blender_ext.EXT_ID}-{__version__}.zip")
CMAKE = os.path.join(ROOT, "daz", "plugin", "CMakeLists.txt")
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
TOP_FILES = {  # package path: repository path
    "install.cmd": "packaging/install.cmd",
    "uninstall.cmd": "packaging/uninstall.cmd",
    "status.cmd": "packaging/status.cmd",
    "install.py": "packaging/install.py",
    "安装与使用.md": "docs/安装与使用.md",
    "CHANGELOG.md": "CHANGELOG.md",
    "LICENSE": "LICENSE",
    "LICENSE-EXCEPTION.txt": "LICENSE-EXCEPTION.txt",
    "THIRD-PARTY-NOTICES.md": "THIRD-PARTY-NOTICES.md",
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def cmake_version(text):
    """The VERSION of CMakeLists.txt's project() call, or None."""
    found = re.search(r"^project\(\S+ VERSION (\S+)", text, re.M)
    return found.group(1) if found else None


def changelog_entry(text, version):
    """The body of CHANGELOG.md's '## <version>' section, up to the next '## ' heading; None if missing or empty."""
    body = None
    for line in text.splitlines():
        if line.startswith("## "):
            if body is not None:
                break
            if re.match(rf"## {re.escape(version)}(?![\w.])", line):
                body = []
        elif body is not None:
            body.append(line)
    return "\n".join(body or []).strip() or None


def version_problems(version, cmake_text, changelog_text):
    """What keeps a release of this version from being built: a plugin of another version, no changelog entry."""
    problems = []
    if cmake_version(cmake_text) != version:
        problems.append(f"daz/plugin/CMakeLists.txt has version {cmake_version(cmake_text)}, the server {version}")
    if not changelog_entry(changelog_text, version):
        problems.append(f"CHANGELOG.md has no entry for {version}")
    return problems


def newest_mtime(folder):
    return max(os.path.getmtime(os.path.join(d, f)) for d, _, files in os.walk(folder) for f in files)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def assemble(out):
    """Write <out>/<NAME>/ from the repository and the built parts; returns its path."""
    dest = os.path.join(out, NAME)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    for rel, src in TOP_FILES.items():
        shutil.copyfile(os.path.join(ROOT, src), os.path.join(dest, rel))
    server = os.path.join(dest, "server")
    shutil.copytree(os.path.join(ROOT, "src", "dbmcp"), os.path.join(server, "dbmcp"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for script in ("dbmcp_server.py", "dbmcp_install.py"):
        shutil.copyfile(os.path.join(ROOT, "src", script), os.path.join(server, script))
    os.makedirs(os.path.join(dest, "daz"))
    shutil.copyfile(DLL, os.path.join(dest, "daz", os.path.basename(DLL)))
    os.makedirs(os.path.join(dest, "blender"))
    shutil.copyfile(EXT_ZIP, os.path.join(dest, "blender", os.path.basename(EXT_ZIP)))
    files = sorted(os.path.relpath(os.path.join(d, f), dest).replace("\\", "/")
                   for d, _, names in os.walk(dest) for f in names)
    with open(os.path.join(dest, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{digest(os.path.join(dest, rel))}  {rel}\n" for rel in files)
    return dest


def make_zip(folder):
    path = folder + ".zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, names in os.walk(folder):
            for name in sorted(names):
                full = os.path.join(d, name)
                z.write(full, os.path.relpath(full, os.path.dirname(folder)).replace("\\", "/"))
    with open(path + ".sha256", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{digest(path)}  {os.path.basename(path)}\n")
    return path


def main(argv):
    changelog = read(CHANGELOG)
    problems = version_problems(__version__, read(CMAKE), changelog)
    if problems:
        print("\n".join(problems))
        return 2
    if not os.path.isfile(DLL):
        print(f"no Daz plugin at {DLL}: run python -I tools/build_daz_plugin.py first")
        return 2
    if os.path.getmtime(DLL) < newest_mtime(os.path.join(ROOT, "daz", "plugin")):
        print("the Daz plugin is older than its sources: run python -I tools/build_daz_plugin.py first")
        return 2
    if "--no-blender-build" not in argv or not os.path.isfile(EXT_ZIP):
        if build_blender_ext.main(["--zip"]):
            return 1
    dest = assemble(os.path.join(ROOT, "release"))
    path = make_zip(dest)
    with open(dest + "-notes.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{changelog_entry(changelog, __version__)}\n")
    print(f"built {path} ({os.path.getsize(path)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
