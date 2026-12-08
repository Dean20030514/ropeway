# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build the Daz Studio plugin (daz/plugin, dsp_DazBlenderMCP.dll) and run its tests: the mailbox core's and the
dialog reader's (on Qt's offscreen platform, so no window shows).

Usage: python -I tools/build_daz_plugin.py [--qt <dir>] [--sdk <dir>] [--out <dir>]
  --qt   Qt 6.10 msvc2022_64 devkit (default: $DBMCP_QT_DIR, else the first of %USERPROFILE%/Qt/6.10.3/msvc2022_64
         and %USERPROFILE%/Dev/Qt/6.10.3/msvc2022_64 that exists)
  --sdk  Daz Studio 6 SDK folder (default: $DAZ_SDK_DIR, else the DS 6.26 SDK where Daz Install Manager puts it);
         without one only the mailbox core, the dialog reader and their tests are built
  --out  build folder (default: build/daz-plugin)
Needs Visual Studio 2026 with C++ (its bundled CMake is used when none is on PATH). Heavy: a native build, 4 workers.
The test leaves a presence and two replies in a temporary folder; they must pass the Python validator (records.py).
Exit code 0 = built and tested, 1 = a step failed, 2 = a tool or folder is missing.
Adapted from DazBlenderBridge tools/build_daz_plugin.py (same author, GPL-3.0-or-later).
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

from dbmcp.records import validate  # noqa: E402

SOURCE = os.path.join(ROOT, "daz", "plugin")
GENERATOR = os.environ.get("DBMCP_CMAKE_GENERATOR", "Visual Studio 18 2026")
VSWHERE = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                       "Microsoft Visual Studio", "Installer", "vswhere.exe")
JOBS = "4"  # global rule: build tools use at most 4 workers
HOME = os.path.expanduser("~")
QT_CANDIDATES = [os.path.join(HOME, "Qt", "6.10.3", "msvc2022_64"),
                 os.path.join(HOME, "Dev", "Qt", "6.10.3", "msvc2022_64")]
# read only: the SDK is Daz's licensed code and stays outside this repository
SDK_DEFAULT = os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "My DAZ 3D Library",
                           "Daz Studio 6.26+ BETA SDK Latest")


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
    found = {"Presence": (glob.glob(os.path.join(folder, "presence", "daz-*.json")), 1),
             "Reply": (glob.glob(os.path.join(folder, "replies", "*.json")), 2)}
    for record, (paths, expected) in found.items():
        if len(paths) != expected:
            errors.append(f"{record}: expected {expected} files, found {len(paths)}")
        for path in paths:
            with open(path, encoding="utf-8") as f:
                message = json.load(f)
            errors += [f"{os.path.basename(path)}: {e}" for e in validate(message, record)]
            if record == "Presence" and not isinstance(message.get("busy_reason"), dict):
                errors.append(f"{os.path.basename(path)}: no busy_reason (the test writes one at every limit, M13)")
    leftovers = glob.glob(os.path.join(folder, "**", "*.tmp"), recursive=True)
    errors += [f"left behind: {p}" for p in leftovers]
    return errors


def main(argv):
    qt = _arg(argv, "--qt", os.environ.get("DBMCP_QT_DIR")
              or next((q for q in QT_CANDIDATES if os.path.isdir(q)), QT_CANDIDATES[0]))
    sdk = _arg(argv, "--sdk", os.environ.get("DAZ_SDK_DIR") or (SDK_DEFAULT if os.path.isdir(SDK_DEFAULT) else None))
    out = _arg(argv, "--out", os.path.join(ROOT, "build", "daz-plugin"))
    cmake = find_cmake()
    if not cmake:
        print("CMake not found: install Visual Studio 2026 with C++ or put cmake on PATH")
        return 2
    if not os.path.isfile(os.path.join(qt, "lib", "cmake", "Qt6", "Qt6Config.cmake")):
        print(f"Qt devkit not found at {qt} (--qt or DBMCP_QT_DIR)")
        return 2
    if sdk and not os.path.isdir(sdk):
        print(f"Daz Studio SDK not found at {sdk}")
        return 2
    print("SDK:", sdk or "none (mailbox core and its test only)")

    configure = [cmake, "-S", SOURCE, "-B", out, "-G", GENERATOR, "-A", "x64", f"-DCMAKE_PREFIX_PATH={qt}",
                 f"-DDAZ_SDK_DIR={sdk or ''}"]
    for cmd in (configure, [cmake, "--build", out, "--config", "Release", "--parallel", JOBS]):
        print(">", " ".join(cmd), flush=True)
        if subprocess.run(cmd).returncode:
            return 1
    if sdk:
        dll = os.path.join(out, "Release", "dsp_DazBlenderMCP.dll")
        if not os.path.isfile(dll):
            print("not built:", dll)
            return 1
        print("plugin:", dll)

    with tempfile.TemporaryDirectory(prefix="dbmcp-plugin-test-") as tmp:
        samples = os.path.join(tmp, "samples")
        env = dict(os.environ, PATH=os.path.join(qt, "bin") + os.pathsep + os.environ.get("PATH", ""),
                   DBMCP_MAILBOX=os.path.join(tmp, "mailbox"),  # never the user's mailbox
                   DBMCP_MAILBOX_SAMPLES=samples,
                   QT_QPA_PLATFORM="offscreen", QT_PLUGIN_PATH=os.path.join(qt, "plugins"))  # widgets, no window
        for name in ("dbmcp_mailbox_test", "dbmcp_busy_test"):
            test = os.path.join(out, "Release", name + ".exe")
            log = os.path.join(tmp, name + ".txt")  # QtTest's own output to a pipe gets lost: log to a file
            print(">", test, flush=True)
            failed = subprocess.run([test, "-o", f"{log},txt"], env=env).returncode
            if os.path.isfile(log):
                with open(log, encoding="utf-8", errors="replace") as f:
                    print(f.read(), end="")
            if failed:
                return 1
        errors = check_samples(samples)
        if os.path.exists(os.path.join(tmp, "mailbox")):
            errors.append("the test wrote into $DBMCP_MAILBOX")
    for e in errors:
        print("sample:", e)
    print("samples:", "FAIL" if errors else "ok (presence and replies pass the Python validator)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
