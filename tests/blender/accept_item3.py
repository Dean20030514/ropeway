# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Python Blender drivers (tests/blender/accept_*.py) still share: Blender's folders, the user's profile
snapshot, the Blenders running, and the Run and Instance their own Run classes build on. Item 3's own checks are now
`cargo xtask accept blender 3` (xtask/src/accept/blender3.rs, plan item 37); this file goes with the last Python
driver that imports it.
"""

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "src"))

BLENDER_ROOT = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")
PROFILE = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")


def blender_exe(version):
    return os.path.join(BLENDER_ROOT, f"Blender {version}", "blender.exe")


def profile_snapshot():
    found = {}
    for folder, _, files in os.walk(PROFILE):
        for name in files:
            path = os.path.join(folder, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            found[os.path.relpath(path, PROFILE)] = (st.st_size, st.st_mtime_ns)
    return found


def blender_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"blender.exe"')}


class Instance:
    def __init__(self, version, folder, root, proc):
        self.version, self.folder, self.root, self.proc = version, folder, root, proc

    @property
    def pid(self):
        return self.proc.pid

    def file(self, name):
        return os.path.join(self.folder, name)

    def truth(self):
        with open(self.file("truth.json"), encoding="utf-8") as f:
            return json.load(f)

    def presence(self):
        try:
            with open(os.path.join(self.root, "presence", f"blender-{self.pid}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def trigger(self, name):
        open(self.file(name), "w").close()


class Run:
    def __init__(self):
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item3-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results = []
        self.procs = []
        self.logs = []

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
        return ok

    @staticmethod
    def wait_until(test, timeout, poll=0.1):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def log(self, path):
        f = open(path, "ab")
        self.logs.append(f)
        return f

    def ready(self, inst, timeout=120):
        def state():
            if os.path.exists(inst.file("setup.error")):
                return "error"
            if inst.proc.poll() is not None:
                return "exited"
            if os.path.exists(inst.file("truth.json")) and inst.presence():
                return "ready"
            return None
        got = self.wait_until(state, timeout, 0.25)
        detail = got or "timeout"
        if got == "error":
            with open(inst.file("setup.error"), encoding="utf-8") as f:
                detail = f.read()[-1500:]
        return self.check(f"Blender {inst.version} starts, installs the extension and listens (rule B1)",
                          got == "ready", detail if got != "ready" else f"pid {inst.pid}")

    def finish(self):
        for p in self.procs:
            if p.poll() is None:  # only processes this run started
                p.kill()
        for f in self.logs:
            f.close()
        failed = [r for r in self.results if not r["ok"]]
        with open(os.path.join(self.dir, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"results": self.results, "failed": len(failed)}, f, ensure_ascii=False, indent=1)
        print(f"{len(self.results) - len(failed)} passed, {len(failed)} failed; {self.dir}")
        return 1 if failed else 0
