# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build the release package (plan item 11.2): release/Ferry-<version>/, release/Ferry-<version>.zip and its .sha256.

Usage: python -I tools/build_release.py [--no-blender-build]
- Every version in the repository must agree (versions()): the extension manifest, exporter.PLUGIN_VERSION, the Daz
  scripts' PLUGIN_VERSION, the plugin's CMake project version.
- The Daz plugin must be built first (python -I tools/build_daz_plugin.py); a DLL older than any file under daz/plugin
  is refused.
- The Blender extension zip is rebuilt with tools/build_blender_ext.py --zip (heavy: Blender 5.3 validates and builds
  it in a throwaway profile), unless --no-blender-build is given and dist/ already holds this version's zip.
- Then audit(): nothing from the DS6 SDK, no Daz content, no __pycache__ (inside the extension zip too), and
  SHA256SUMS.txt matches every file. Installs nothing.
Exit code 0 = built and audited; 1 = a check failed; 2 = a part is missing or out of date.
"""

import hashlib
import os
import re
import shutil
import sys
import tomllib
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_blender_ext  # noqa: E402

NAME = "Ferry"
DLL = os.path.join(ROOT, "build", "daz-plugin", "Release", "dsp_DazBlenderBridge.dll")
SCRIPTS = os.path.join(ROOT, "daz", "Scripts", "DazBlenderBridge")
TOP_FILES = {  # package path: repository path
    "install.cmd": "packaging/install.cmd",
    "uninstall.cmd": "packaging/uninstall.cmd",
    "install.py": "packaging/install.py",
    "README.md": "README.md",
    "安装与使用.md": "docs/安装与使用.md",
    "CHANGELOG.md": "CHANGELOG.md",
    "LICENSE": "LICENSE",
    "LICENSE-EXCEPTION.txt": "LICENSE-EXCEPTION.txt",
    "THIRD-PARTY-NOTICES.md": "THIRD-PARTY-NOTICES.md",
}
# never in a release: the DS6 SDK (licensed to the user), Daz content, build leftovers
FORBIDDEN_DIRS = {"__pycache__", "include", "dzcore", "data", "Runtime"}
FORBIDDEN_SUFFIXES = {".pyc", ".lib", ".h", ".hpp", ".exp", ".pdb", ".obj", ".duf", ".dsf", ".dhdm", ".dso", ".tip",
                      ".blend", ".blend1"}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def versions():
    """{where: version} for every place that states the plugins' version."""
    def one(rel, pattern):
        found = re.findall(pattern, read(rel), re.M)
        return found[0] if len(found) == 1 else f"<{len(found)} matches>"

    with open(os.path.join(ROOT, "blender", "dbb_bridge", "blender_manifest.toml"), "rb") as f:
        manifest = tomllib.load(f)["version"]
    return {
        "blender/dbb_bridge/blender_manifest.toml": manifest,
        "blender/dbb_bridge/exporter.py": one("blender/dbb_bridge/exporter.py", r'^PLUGIN_VERSION = "([^"]+)"$'),
        "daz/Scripts/DazBlenderBridge/dbb_export.js": one("daz/Scripts/DazBlenderBridge/dbb_export.js",
                                                          r'^const PLUGIN_VERSION = "([^"]+)";$'),
        "daz/Scripts/DazBlenderBridge/dbb_import.js": one("daz/Scripts/DazBlenderBridge/dbb_import.js",
                                                          r'^\s+PLUGIN_VERSION: "([^"]+)",'),
        "daz/plugin/CMakeLists.txt": one("daz/plugin/CMakeLists.txt", r"^project\(\S+ VERSION (\S+) "),
        "tests/daz/check_link_g9.py": one("tests/daz/check_link_g9.py", r'^PLUGIN_VERSION = "([^"]+)"'),
        "tests/link_g9.py": one("tests/link_g9.py", r'"plugin (\S+) started"'),
        # the newest entry: a release needs its changelog
        "CHANGELOG.md": (re.findall(r"^## (\d+\.\d+\.\d+)", read("CHANGELOG.md"), re.M) or ["<no entry>"])[0],
    }


def version():
    """The one version, or raise ValueError naming the places that disagree."""
    found = versions()
    if len(set(found.values())) != 1:
        raise ValueError("versions differ: " + ", ".join(f"{k} = {v}" for k, v in found.items()))
    return next(iter(found.values()))


def newest_mtime(folder):
    return max(os.path.getmtime(os.path.join(d, f)) for d, _, files in os.walk(folder) for f in files)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def assemble(out, ver, ext_zip):
    """Write <out>/Ferry-<ver>/ from the repository and the built parts; returns its path."""
    dest = os.path.join(out, f"{NAME}-{ver}")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    for rel, src in TOP_FILES.items():
        shutil.copyfile(os.path.join(ROOT, src), os.path.join(dest, rel))
    with open(os.path.join(dest, "VERSION"), "w", encoding="utf-8", newline="\n") as f:
        f.write(ver + "\n")
    shutil.copytree(SCRIPTS, os.path.join(dest, "Content", "Scripts", "DazBlenderBridge"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.tmp"))
    os.makedirs(os.path.join(dest, "daz"))
    shutil.copyfile(DLL, os.path.join(dest, "daz", os.path.basename(DLL)))
    os.makedirs(os.path.join(dest, "blender"))
    shutil.copyfile(ext_zip, os.path.join(dest, "blender", os.path.basename(ext_zip)))
    files = sorted(os.path.relpath(os.path.join(d, f), dest).replace("\\", "/")
                   for d, _, names in os.walk(dest) for f in names)
    with open(os.path.join(dest, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{digest(os.path.join(dest, rel))}  {rel}\n" for rel in files)
    return dest


def forbidden(names):
    """The paths among `names` (forward slashes) that must not be in a release."""
    bad = []
    for name in names:
        parts = name.strip("/").split("/")
        folders = parts if name.endswith("/") else parts[:-1]
        if any(p in FORBIDDEN_DIRS for p in folders) or os.path.splitext(parts[-1])[1].lower() in FORBIDDEN_SUFFIXES:
            bad.append(name)
    return bad


def audit(folder):
    """Problems with a built package folder (empty when it is fine)."""
    problems = []
    files, dirs = [], []
    for d, subdirs, names in os.walk(folder):
        rel = os.path.relpath(d, folder).replace("\\", "/")
        prefix = "" if rel == "." else rel + "/"
        files += [prefix + n for n in names]
        dirs += [prefix + n + "/" for n in subdirs]
    files.sort()
    problems += [f"must not ship: {n}" for n in forbidden(sorted(files + dirs))]
    for z in [f for f in files if f.endswith(".zip")]:
        with zipfile.ZipFile(os.path.join(folder, z)) as zf:
            problems += [f"must not ship: {z}:{n}" for n in forbidden(zf.namelist())]
    sums = os.path.join(folder, "SHA256SUMS.txt")
    if not os.path.isfile(sums):
        return problems + ["SHA256SUMS.txt is missing"]
    listed = {}
    with open(sums, encoding="utf-8") as f:
        for line in f:
            h, _, rel = line.rstrip("\n").partition("  ")
            listed[rel] = h
    actual = [f for f in files if f != "SHA256SUMS.txt"]
    problems += [f"not in SHA256SUMS.txt: {f}" for f in actual if f not in listed]
    problems += [f"listed but missing: {f}" for f in listed if f not in actual]
    problems += [f"checksum differs: {f}" for f in actual if f in listed and digest(os.path.join(folder, f)) != listed[f]]
    for rel in [*TOP_FILES, "VERSION", f"daz/{os.path.basename(DLL)}", "Content/Scripts/DazBlenderBridge/Load from Blender.dsa",
                "Content/Scripts/DazBlenderBridge/Send to Blender.dsa"]:
        if rel not in actual:
            problems.append(f"missing: {rel}")
    if not any(f.startswith(f"blender/{build_blender_ext.EXT_ID}-") and f.endswith(".zip") for f in actual):
        problems.append(f"missing: blender/{build_blender_ext.EXT_ID}-<version>.zip")
    return problems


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
    try:
        ver = version()
    except ValueError as e:
        print(e)
        return 2
    missing = [src for src in TOP_FILES.values() if not os.path.isfile(os.path.join(ROOT, src))]
    if missing:
        print("missing in the repository: " + ", ".join(missing))
        return 2
    if not os.path.isfile(DLL):
        print(f"no Daz plugin at {DLL}: run python -I tools/build_daz_plugin.py first")
        return 2
    if os.path.getmtime(DLL) < newest_mtime(os.path.join(ROOT, "daz", "plugin")):
        print("the Daz plugin is older than its sources: run python -I tools/build_daz_plugin.py first")
        return 2
    ext_zip = os.path.join(ROOT, "dist", f"{build_blender_ext.EXT_ID}-{ver}.zip")
    if "--no-blender-build" not in argv or not os.path.isfile(ext_zip):
        if build_blender_ext.main(["--zip"]) or not os.path.isfile(ext_zip):
            print(f"the extension build did not leave {ext_zip}")
            return 1
    dest = assemble(os.path.join(ROOT, "release"), ver, ext_zip)
    problems = audit(dest)
    for p in problems:
        print("FAIL " + p)
    if problems:
        return 1
    path = make_zip(dest)
    print(f"built {path} ({os.path.getsize(path)} bytes), audit passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
