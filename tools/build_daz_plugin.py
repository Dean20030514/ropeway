# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build the Daz Studio plugin (daz/plugin) and run its mailbox test.

Usage: python -I tools/build_daz_plugin.py [--qt <dir>] [--sdk <dir>] [--out <dir>]
  --qt   Qt 6.10 msvc2022_64 devkit (default: $DBB_QT_DIR, else %USERPROFILE%/Qt/6.10.3/msvc2022_64)
  --sdk  Daz Studio 6 SDK folder (default: $DAZ_SDK_DIR); without it only the mailbox core and its test are built
  --out  build folder (default: build/daz-plugin)
Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH). Heavy: a native build, 4 workers.
The test writes one presence and one reply into a temporary folder; they must pass the Python mailbox validator.
Exit code 0 = built and tested, 1 = a step failed, 2 = a tool or folder is missing.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbb_format.schema import validate_mailbox_message  # noqa: E402

SOURCE = os.path.join(ROOT, "daz", "plugin")
GENERATOR = os.environ.get("DBB_CMAKE_GENERATOR", "Visual Studio 18 2026")
VSWHERE = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                       "Microsoft Visual Studio", "Installer", "vswhere.exe")
JOBS = "4"  # global rule: build tools use at most 4 workers


def find_cmake():
    found = shutil.which("cmake")
    if found:
        return found
    if not os.path.isfile(VSWHERE):
        return None
    r = subprocess.run([VSWHERE, "-latest", "-products", "*", "-property", "installationPath"],
                       capture_output=True, text=True)
    for vs in r.stdout.splitlines():
        cmake = os.path.join(vs.strip(), "Common7", "IDE", "CommonExtensions", "Microsoft", "CMake", "CMake", "bin",
                             "cmake.exe")
        if os.path.isfile(cmake):
            return cmake
    return None


def _arg(argv, name, default):
    return os.path.abspath(argv[argv.index(name) + 1]) if name in argv else default


def check_samples(folder):
    """Validate what the test left in <folder> against SPEC.md; returns error strings."""
    errors = []
    found = {"MailboxPresence": glob.glob(os.path.join(folder, "presence", "daz-*.json")),
             "MailboxReply": glob.glob(os.path.join(folder, "replies", "*.json"))}
    for record, paths in found.items():
        if len(paths) != 1:
            errors.append(f"{record}: expected one file, found {len(paths)}")
        for path in paths:
            with open(path, encoding="utf-8") as f:
                message = json.load(f)
            errors += [f"{os.path.basename(path)}: {e}" for e in validate_mailbox_message(message, record)]
    leftovers = glob.glob(os.path.join(folder, "**", "*.tmp"), recursive=True)
    errors += [f"left behind: {p}" for p in leftovers]
    return errors


def main(argv):
    qt = _arg(argv, "--qt", os.environ.get("DBB_QT_DIR")
              or os.path.join(os.path.expanduser("~"), "Qt", "6.10.3", "msvc2022_64"))
    sdk = _arg(argv, "--sdk", os.environ.get("DAZ_SDK_DIR"))
    out = _arg(argv, "--out", os.path.join(ROOT, "build", "daz-plugin"))
    cmake = find_cmake()
    if not cmake:
        print("CMake not found: install Visual Studio 2026 with C++ or put cmake on PATH")
        return 2
    if not os.path.isfile(os.path.join(qt, "lib", "cmake", "Qt6", "Qt6Config.cmake")):
        print(f"Qt devkit not found at {qt} (--qt or DBB_QT_DIR)")
        return 2
    if sdk and not os.path.isdir(sdk):
        print(f"Daz Studio SDK not found at {sdk}")
        return 2

    configure = [cmake, "-S", SOURCE, "-B", out, "-G", GENERATOR, "-A", "x64", f"-DCMAKE_PREFIX_PATH={qt}"]
    if sdk:
        configure.append(f"-DDAZ_SDK_DIR={sdk}")
    for cmd in (configure, [cmake, "--build", out, "--config", "Release", "--parallel", JOBS]):
        print(">", " ".join(cmd), flush=True)
        if subprocess.run(cmd).returncode:
            return 1

    test = os.path.join(out, "Release", "dbb_mailbox_test.exe")
    with tempfile.TemporaryDirectory(prefix="dbb-plugin-test-") as tmp:
        samples = os.path.join(tmp, "samples")
        env = dict(os.environ, PATH=os.path.join(qt, "bin") + os.pathsep + os.environ.get("PATH", ""),
                   DBB_MAILBOX=os.path.join(tmp, "mailbox"),  # never the user's shared mailbox
                   DBB_MAILBOX_SAMPLES=samples)
        log = os.path.join(tmp, "test.txt")  # QtTest's own output to a pipe gets lost: log to a file
        print(">", test, flush=True)
        failed = subprocess.run([test, "-o", f"{log},txt"], env=env).returncode
        if os.path.isfile(log):
            with open(log, encoding="utf-8", errors="replace") as f:
                print(f.read(), end="")
        if failed:
            return 1
        errors = check_samples(samples)
        if os.path.exists(os.path.join(tmp, "mailbox")):
            errors.append("the test wrote into $DBB_MAILBOX")
    for e in errors:
        print("sample:", e)
    print("samples:", "FAIL" if errors else "ok (presence and reply pass the Python validator)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
