# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance, Blender side (protocol/SPEC.md rule S17, with B2, B11, M13).

usage: python -I tests/blender/accept_item11.py [--versions 5.2,5.3] [--seconds 90]

Each version in turn, never two at once, with a window opened behind other windows, running
tests/blender/item4b_scene.py (Cycles on the CPU, adaptive sampling off: only the time limit ends a render). One
Cycles render of --seconds through the server (tests/long_call.py): the call answers 'running' with a job after about
50 s, a call meanwhile is told Blender is busy, wait_for_job gives the render's own result once. Then: the file is
the scene's size, the preview its picture at the preview size, the render took about --seconds, the presence stayed
fresh and busy throughout, and the render settings (time limit included) are as before.
Heavy: starts Blender and renders on the CPU for minutes; one run at a time, never in a subagent. Same isolation as
item 4b (--factory-startup, temporary BLENDER_USER_RESOURCES and TEMP/TMP, the run's own mailbox; the user's profile
and quit.blend compared before and after). Writes work/blender-runs/item11-<time>/check.json. Exit 0 = all passed.
"""

import base64
import json
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item4b as item4b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from dbmcp import catalog  # noqa: E402
from long_call import long_render  # noqa: E402
from mcp_client import Client, data_of, jpeg_size, png_size  # noqa: E402


class Tester(item4b.Tester):
    def long_render(self, seconds):
        s0 = self.state()
        file = os.path.join(self.inst.folder, "render-long.png")
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        t0 = time.monotonic()
        result, record = long_render(self.client, self.check,
                                     {"file": file, "engine": "cycles", "max_seconds": seconds})
        t1 = time.monotonic()
        stop.set()
        watcher.join(2)
        self.run.record[self.label] = record
        if result is None:
            return
        d = data_of(result)
        images = [b for b in result.get("content", []) if b["type"] == "image"]
        preview = jpeg_size(base64.b64decode(images[0]["data"])) if images else None
        size = png_size(open(file, "rb").read()) if os.path.isfile(file) else None
        ratio = abs(preview[0] / preview[1] - size[0] / size[1]) if preview and size else 1
        self.check("wait_for_job gives the render's own result: the PNG at the scene's size, its JPEG preview at "
                   "the preview size with the same aspect, the time limit asked (rules B11, S17)",
                   size == (d.get("width"), d.get("height")) == (640, 360) and preview is not None
                   and list(preview) == d.get("preview") and ratio < 0.01 and d.get("engine") == "CYCLES"
                   and d.get("max_seconds") == seconds and os.path.normcase(d.get("file", "")) == os.path.normcase(file),
                   {"file": size, "preview": preview, "result": {k: d.get(k) for k in
                                                                  ("width", "height", "preview", "seconds", "engine",
                                                                   "max_seconds", "file")}})
        self.check(f"Cycles rendered for about {seconds} s: its time limit ended it, not the server (rule B11)",
                   seconds - 5 <= d.get("seconds", 0) <= seconds + 60, d.get("seconds"))
        gaps = [round(b[0] - a[0], 2) for a, b in zip(seen, seen[1:]) if a[0] >= t0 and b[0] <= t1]
        busy = [b for t, _, b in seen if t0 + 5 <= t <= t0 + seconds - 5]
        self.check("the presence stayed fresh and said busy during the whole render (rules B2, M13)",
                   gaps and max(gaps) < 7.5 and busy and all(busy),
                   {"beats": len(seen), "max_gap": max(gaps) if gaps else None, "busy": f"{sum(busy)}/{len(busy)}"})
        s1 = self.state()
        self.check("after the render the scene's render settings are as before, time limit included (rule B11)",
                   s1 == s0, item4b.diff(s0, s1)[:8])


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item11-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}

    def window_run(self, version, seconds=90):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item11")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check(f"{label}: tools/list ends with the server's wait_for_job (rules S9, S17)",
                       names == [t["name"] for t in catalog.tools("blender")] and names[-1] == "wait_for_job", names)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label)
            t.group("long render", lambda: t.long_render(seconds))
            inst.trigger("stop")
            try:
                code = inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{label} quits; its quit.blend is in the run's temp folder", code is not None
                       and os.path.isfile(os.path.join(inst.folder, "temp", "quit.blend"))
                       and inst.presence() is None, f"exit {code}")
        finally:
            client.close()

    def finish(self):
        with open(os.path.join(self.dir, "record.json"), "w", encoding="utf-8") as f:
            json.dump(self.record, f, ensure_ascii=False, indent=1, default=str)
        return super().finish()


def main(argv):
    versions = ["5.2", "5.3"]
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    seconds = int(argv[argv.index("--seconds") + 1]) if "--seconds" in argv else 90
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found")
        return 2
    run = Run()
    before_profile, before_quit = profile_snapshot(), item4b.stat_or_none(item4b.SYSTEM_QUIT)
    others = blender_pids()
    try:
        for v in versions:  # one at a time: each renders on the CPU
            run.window_run(v, seconds)
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  item4b.stat_or_none(item4b.SYSTEM_QUIT) == before_quit, item4b.SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
