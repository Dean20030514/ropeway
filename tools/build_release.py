# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build the release package (plan item 6): release/DazBlenderMCP-<version>/ and release/DazBlenderMCP-<version>.zip.

Usage: python -I tools/build_release.py [--no-blender-build]
- The Daz plugin must be built first (python -I tools/build_daz_plugin.py); a DLL older than any file under daz/plugin
  is refused, since the tool script is compiled into it.
- The Blender extension zip is rebuilt with tools/build_blender_ext.py --zip (heavy: starts Blender 5.3 in a throwaway
  profile), unless --no-blender-build is given and dist/ already has this version's zip.
- dbmcp.exe, the server and the installer, is built here: cargo build --release in rust/ (plan item 30).
- Refuses unless daz/plugin/CMakeLists.txt and rust/Cargo.toml have the version of src/dbmcp and CHANGELOG.md has an
  entry for it.
- Writes THIRD-PARTY-LICENSES.txt (the license of each crate compiled into dbmcp.exe, and of Rust's standard library)
  and SHA256SUMS.txt inside the package, <zip>.sha256 next to the zip, and <name>-notes.md (this version's
  CHANGELOG.md entry, for the GitHub release). Installs nothing.
Exit code 0 = built.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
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
EXE = os.path.join(ROOT, "build", "rust", "release", "dbmcp.exe")
CMAKE = os.path.join(ROOT, "daz", "plugin", "CMakeLists.txt")
CARGO = os.path.join(ROOT, "rust", "Cargo.toml")
NOTICES = os.path.join(ROOT, "THIRD-PARTY-NOTICES.md")
TARGET = "x86_64-pc-windows-msvc"
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
TOP_FILES = {  # package path: repository path
    "install.cmd": "packaging/install.cmd",
    "uninstall.cmd": "packaging/uninstall.cmd",
    "status.cmd": "packaging/status.cmd",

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


def cargo_version(text):
    """The version of Cargo.toml's [package], or None."""
    found = re.search(r'^\[package\][^\[]*?^version = "([^"]+)"', text, re.M | re.S)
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


def version_problems(version, cmake_text, cargo_text, changelog_text):
    """What keeps a release of this version from being built: a plugin or an exe of another version, no changelog
    entry."""
    problems = []
    if cmake_version(cmake_text) != version:
        problems.append(f"daz/plugin/CMakeLists.txt has version {cmake_version(cmake_text)}, the server {version}")
    if cargo_version(cargo_text) != version:
        problems.append(f"rust/Cargo.toml has version {cargo_version(cargo_text)}, the server {version}")
    if not changelog_entry(changelog_text, version):
        problems.append(f"CHANGELOG.md has no entry for {version}")
    return problems


def crates():
    """(name, version, license expression, source folder) of each crate compiled into dbmcp.exe, by name."""
    meta = json.loads(subprocess.run(["cargo", "metadata", "--format-version", "1", "--offline", "--filter-platform",
                                      TARGET], cwd=os.path.join(ROOT, "rust"), capture_output=True, text=True,
                                     check=True).stdout)
    packages = {p["id"]: p for p in meta["packages"]}
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    found, todo = set(), [meta["resolve"]["root"]]
    while todo:  # what dbmcp needs to build and run, not its dev-dependencies
        for dep in nodes[todo.pop()]["deps"]:
            if dep["pkg"] not in found and any(k["kind"] in (None, "build") for k in dep["dep_kinds"]):
                found.add(dep["pkg"])
                todo.append(dep["pkg"])
    rows = [(p["name"], p["version"], p["license"], os.path.dirname(p["manifest_path"]))
            for p in (packages[i] for i in found)]
    return sorted(rows)


def notice_problems(notices_text, rows):
    """What the crate table of THIRD-PARTY-NOTICES.md lacks or lists too many of, against `rows` from crates()."""
    listed = set(re.findall(r"^\| ([\w-]+) \| (\d[^ |]*) \| ([^|]+?) \|$", notices_text, re.M))
    wanted = {(name, version, expression) for name, version, expression, _ in rows}
    return ([f"THIRD-PARTY-NOTICES.md lacks the crate {n} {v} ({e})" for n, v, e in sorted(wanted - listed)]
            + [f"THIRD-PARTY-NOTICES.md lists the crate {n} {v}, which dbmcp.exe does not have"
               for n, v, _ in sorted(listed - wanted)])


def license_file(folder):
    """The license file a crate is distributed under here: its MIT one when it offers MIT, else its only one."""
    names = sorted(n for n in os.listdir(folder) if n.upper().startswith(("LICENSE", "COPYING")))
    mit = [n for n in names if "MIT" in n.upper()]
    if mit:
        return os.path.join(folder, mit[0])
    if len(names) == 1:
        return os.path.join(folder, names[0])
    raise RuntimeError(f"{folder}: no MIT license and not one license file ({names})")


def licenses_text():
    """THIRD-PARTY-LICENSES.txt: Rust's standard library and each crate compiled into dbmcp.exe, with its license."""
    sysroot = subprocess.run(["rustc", "--print", "sysroot"], capture_output=True, text=True, check=True).stdout.strip()
    rustc = subprocess.run(["rustc", "--version"], capture_output=True, text=True, check=True).stdout.split()[1]
    parts = ["dbmcp.exe is built from DazBlenderMCP's source (GPL-3.0-or-later, see LICENSE) with Rust's standard\n"
             "library and the crates below compiled into it. Each is listed with its license expression and the text\n"
             "of the license it is distributed under here (MIT where it offers MIT).\n"]
    with open(os.path.join(sysroot, "share", "doc", "rust", "licenses", "MIT.txt"), encoding="utf-8") as f:
        mit = f.read().strip().replace("Copyright (c) <year> <copyright holders>",
                                       "Copyright (c) The Rust Project Contributors")
    assert "<copyright holders>" not in mit
    parts.append(f"Rust standard library {rustc} (MIT OR Apache-2.0)\n\n{mit}\n")
    for name, version, expression, folder in crates():
        with open(license_file(folder), encoding="utf-8") as f:
            parts.append(f"{name} {version} ({expression})\n\n{f.read().strip()}\n")
    return ("\n" + "=" * 80 + "\n\n").join(parts)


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
    shutil.copyfile(EXE, os.path.join(dest, "dbmcp.exe"))
    with open(os.path.join(dest, "THIRD-PARTY-LICENSES.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(licenses_text())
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
    problems = version_problems(__version__, read(CMAKE), read(CARGO), changelog)
    problems += notice_problems(read(NOTICES), crates())
    if problems:
        print("\n".join(problems))
        return 2
    if not os.path.isfile(DLL):
        print(f"no Daz plugin at {DLL}: run python -I tools/build_daz_plugin.py first")
        return 2
    if os.path.getmtime(DLL) < newest_mtime(os.path.join(ROOT, "daz", "plugin")):
        print("the Daz plugin is older than its sources: run python -I tools/build_daz_plugin.py first")
        return 2
    if subprocess.run(["cargo", "build", "--release", "-j", "4"], cwd=os.path.join(ROOT, "rust")).returncode:
        return 1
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
