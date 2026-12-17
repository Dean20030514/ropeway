# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 46 acceptance (protocol/SPEC.md rules B11, M17, S12 and S17): a Cycles render with max_seconds over 50
runs in a child Blender, and stops when asked.

usage: python -I tests/blender/accept_item46.py [--versions 5.2,5.3] [--only window,background]

For each version, a Blender with a window (behind other windows) and then one in background mode (`--command dbmcp`),
each on item 4b's scene (tests/blender/item4b_scene.py), through a server started with its test hooks:
- an in-process Cycles render (max_seconds 20, 16 samples) and the same with max_seconds 55, which runs in a child
  Blender: same size, camera and samples; the scene's settings, file name, unsaved state and recent files as before;
  no copy and no child left; the time both took goes into the record;
- a Cycles render of up to 120 s that becomes a job after 3 s (the test hook), stopped about 5 s in with
  wait_for_job's cancel: `stopped` with the partial file within the grace period, and the next call works;
- the same render cancelled about 5 s in with notifications/cancelled: no answer, the partial file, Blender free
  again within the grace period, the next call works.
Heavy: starts Blender and renders; one run at a time, never in a subagent. Every Blender gets --factory-startup, a
temporary BLENDER_USER_RESOURCES and its own TEMP/TMP inside the run folder, and the run's own mailbox; the children
inherit them. The user's Blender profile folder and the system temp folder's quit.blend are compared before and after;
Blender processes this run did not start are listed, never touched. Writes work/blender-runs/item46-<time>/check.json.
Exit code 0 = every check passed.
"""

import glob
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
import accept_item4b as item4b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from mcp_client import SERVER, Client, data_of, png_size, text_of  # noqa: E402

STOP_GRACE_S = 45  # render.py's: the child is ended this long after it was asked to stop
LONG = {"engine": "cycles", "max_seconds": 120, "width": 320}
SHORT = {"engine": "cycles", "samples": 16, "width": 320}
FILE_STATE = "[bpy.data.filepath, bpy.data.is_dirty]"
RECENT = ("import os\n_p = os.path.join(bpy.utils.user_resource('CONFIG'), 'recent-files.txt')\n"
          "open(_p, encoding='utf-8').read() if os.path.isfile(_p) else None")


def children(pid):
    """The blender.exe processes whose parent is `pid`."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"Get-CimInstance Win32_Process -Filter \"Name='blender.exe' AND ParentProcessId={int(pid)}\""
                          " | ForEach-Object { $_.ProcessId }"], capture_output=True, text=True).stdout
    return {int(x) for x in out.split() if x.isdigit()}


def png(path):
    try:
        with open(path, "rb") as f:
            return png_size(f.read())
    except OSError:
        return None


class Watch:
    """The child Blenders of one Blender, seen while a call runs."""

    def __init__(self, pid):
        self.pid, self.seen, self.done = pid, set(), threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.done.is_set():
            self.seen |= children(self.pid)

    def stop(self):
        self.done.set()
        self.thread.join(10)
        return sorted(self.seen)


class Tester(item4b.Tester):
    def copies(self):
        return glob.glob(os.path.join(self.inst.root, "results", "*", "scene.blend"))

    def left_behind(self, what):
        time.sleep(1)
        kids, copies = children(self.inst.pid), self.copies()
        self.check(f"after {what} no child Blender and no copy of the scene are left (rule B11)",
                   not kids and not copies, {"children": sorted(kids), "copies": copies})

    def wait_free(self, timeout):
        return self.run.wait_until(lambda: (p := self.inst.presence()) is not None and not p.get("busy"), timeout, 0.2)

    def child_render(self):
        folder = self.inst.folder
        s0, f0, r0 = self.state(), self.py(FILE_STATE), self.py(RECENT)
        here, there = os.path.join(folder, "in-process.png"), os.path.join(folder, "child.png")
        ra, ta = self.client.tool("render_image", dict(SHORT, file=here, max_seconds=20), 300)
        watch = Watch(self.inst.pid)
        rb, tb = self.client.tool("render_image", dict(SHORT, file=there, max_seconds=55), 300)
        kids = watch.stop()
        da = data_of(ra) if not ra.get("isError") else {}
        db = data_of(rb) if not rb.get("isError") else {}
        same = [da.get(k) == db.get(k) for k in ("width", "height", "camera", "samples", "engine")]
        with open(here, "rb") as a, open(there, "rb") as b:
            identical = a.read() == b.read()
        self.check("a Cycles render with max_seconds over 50 runs in a child Blender and gives what the same render "
                   "gives in Blender's own process: size, camera, samples (rule B11)",
                   kids and da and db and all(same) and "stopped" not in db and png(here) == png(there) == (320, 180)
                   and db.get("max_seconds") == 55,
                   {"children": kids, "in_process": {"wall_s": ta, "seconds": da.get("seconds")},
                    "child": {"wall_s": tb, "seconds": db.get("seconds"), "notes": db.get("notes")},
                    "overhead_s": round(tb - ta, 2), "same_bytes": identical, "errors": [text_of(r)[:300] for r in
                                                                                        (ra, rb) if r.get("isError")]})
        s1, f1, r1 = self.state(), self.py(FILE_STATE), self.py(RECENT)
        self.check("after the child render the scene's settings, its file name and unsaved state, and the recent "
                   "files are as before (rule B11)", s1 == s0 and f1 == f0 and r1 == r0,
                   [item4b.diff(s0, s1)[:6], f0, f1, r0 == r1])
        self.left_behind("the child render")

    def stop_job(self):
        out = os.path.join(self.inst.folder, "stopped-job.png")
        s0 = self.state()
        self.client.call("dbmcp/test", {"detach_s": 3})
        try:
            t0 = time.monotonic()
            r, _ = self.client.tool("render_image", dict(LONG, file=out), 60)
            running = data_of(r) if not r.get("isError") else {}
            kids = children(self.inst.pid)
            time.sleep(max(0.0, 5 - (time.monotonic() - t0)))
            t1 = time.monotonic()
            r, _ = self.client.tool("wait_for_job", {"job": running.get("job", "?"), "cancel": True, "wait_s": 45}, 60)
            first = data_of(r) if not r.get("isError") else {}
            while first.get("status") in ("running", "stopping") and time.monotonic() - t1 < 120:
                r, _ = self.client.tool("wait_for_job", {"job": running["job"], "wait_s": 45}, 60)
                first = data_of(r) if not r.get("isError") else {}
            t2 = time.monotonic()
        finally:
            self.client.call("dbmcp/test", {"detach_s": 50})
        d = data_of(r) if not r.get("isError") else {}
        self.check("a long Cycles render answered with a job runs in a child Blender (rules B11 and S17)",
                   running.get("status") == "running" and kids, [running, sorted(kids)])
        self.check(f"wait_for_job's cancel about 5 s in stops it within {STOP_GRACE_S} s: stopped, with what it had "
                   "rendered saved (rules B11, M17 and S17)",
                   d.get("stopped") is True and d.get("file") == out and png(out) == (320, 180)
                   and t2 - t1 < STOP_GRACE_S and not any("ended" in n for n in d.get("notes", [])),
                   {"cancelled_after_s": round(t1 - t0, 1), "stop_took_s": round(t2 - t1, 1), "result": d or text_of(r)[:400]})
        s1 = self.state()
        self.check("the next call works and the scene's settings are as before (rule B11)", s1 == s0,
                   item4b.diff(s0, s1)[:6])
        self.left_behind("the stop")

    def cancel_call(self):
        out = os.path.join(self.inst.folder, "cancelled-call.png")
        s0 = self.state()
        rid = "item46-cancel"
        t0 = time.monotonic()
        self.client._send({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                           "params": {"name": "render_image", "arguments": dict(LONG, file=out)}})
        time.sleep(5)
        kids = children(self.inst.pid)
        self.client._send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": rid}})
        t1 = time.monotonic()
        saved = self.run.wait_until(lambda: png(out), STOP_GRACE_S + 5, 0.2)
        free = self.wait_free(15)
        t2 = time.monotonic()
        time.sleep(1)
        with self.client.cond:
            answered = rid in self.client.responses
        self.check(f"notifications/cancelled about 5 s in stops the child Blender within {STOP_GRACE_S} s, with "
                   "what it had rendered saved, and gets no answer (rules B11, M17 and S12)",
                   kids and saved == (320, 180) and free and t2 - t1 < STOP_GRACE_S + 5 and not answered,
                   {"children": sorted(kids), "stop_took_s": round(t2 - t1, 1), "file": saved, "free": bool(free),
                    "answered": answered, "cancelled_after_s": round(t1 - t0, 1)})
        s1 = self.state()
        self.check("the next call works and the scene's settings are as before (rule B11)", s1 == s0,
                   item4b.diff(s0, s1)[:6])
        self.left_behind("the cancellation")

    def all(self):
        for name, fn in (("child render", self.child_render), ("stop a job", self.stop_job),
                         ("cancel a call", self.cancel_call)):
            self.group(name, fn)


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item46-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []

    def client(self, root, tag):
        return Client(root, self.log(os.path.join(self.dir, f"server-{tag}.txt")), app="blender",
                      name="accept_item46", cmd=[SERVER, "serve", "--app", "blender", "--mailbox", root, "--test-hooks"])

    def window_run(self, version):
        root = os.path.join(self.dir, f"mailbox-window-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        label = f"Blender {inst.truth()['version']}"
        client = self.client(root, f"window-{version}")
        try:
            t = Tester(self, client, inst, label)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t.all()
            inst.trigger("stop")
            try:
                code = inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{label} quits", code is not None and inst.presence() is None, f"exit {code}")
        finally:
            client.close()

    def background_run(self, version):
        root = os.path.join(self.dir, f"mailbox-background-{version}")
        inst = self.launch(version, f"background-{version}", root, background=True,
                           extra=["--command", "dbmcp", "--max-seconds", "300", "--allow-python"])
        if not self.ready(inst):
            return
        label = f"background Blender {inst.truth()['version']}"
        client = self.client(root, f"background-{version}")
        try:
            Tester(self, client, inst, label).all()
        finally:
            client.close()
        try:
            code = inst.proc.wait(330)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"{label} stops after --max-seconds and removes its presence (rule B1)",
                   code == 0 and inst.presence() is None, f"exit {code}")


def main(argv):
    only = {"window", "background"}
    versions = ["5.2", "5.3"]
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    run = Run()
    before_profile, before_quit = profile_snapshot(), item4b.stat_or_none(item4b.SYSTEM_QUIT)
    others = blender_pids()
    try:
        for v in versions:  # one Blender at a time: each renders
            if "window" in only:
                run.window_run(v)
            if "background" in only:
                run.background_run(v)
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
