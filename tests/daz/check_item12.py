# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What tests/daz/check_item19.py and check_item24.py still use of plan item 12's Python check: Blender started with a
window behind other windows on the run's mailbox (<run>/dbmcp-mailbox), running tests/blender/item5a_scene.py with the
isolation of tests/blender/accept_item5a.py, both servers, long calls waited for with wait_for_job, Blender's quit and
the checks afterwards (the user's Blender profile folder and the system temp folder's quit.blend as they were, Blenders
this run did not start untouched). Item 12's own check is Rust since plan item 37 (cargo xtask accept daz 12); this
file goes when item 24's and item 19's checks are Rust too.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item5a as base  # noqa: E402  (puts src/ and tests/ on the path)
from check_item5a import ROOT, Stop  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tests", "blender"))  # before tests/daz: its accept_item5a is the Blender one
import accept_item3 as item3  # noqa: E402
import accept_item5a as item5a  # noqa: E402
from accept_item4b import diff, stat_or_none  # noqa: E402,F401  (check_item19.py takes diff from here)
from mcp_client import Client, data_of, text_of  # noqa: E402

FIGURE_NODE = "Genesis9"
JOB_WAITS = 12  # wait_for_job calls at most for one call answered 'running' (rule S17), 90 s each


class Blender(item5a.Run):
    """tests/blender/accept_item5a.py's launch and ready, in this run's folder, its checks in this check's list."""

    def __init__(self, folder, bridge, check):  # noqa: the parent's makes a folder under work/blender-runs
        os.makedirs(folder)
        self.dir, self.bridge, self._check = folder, bridge, check
        self.results, self.procs, self.logs, self.record = [], [], [], {}

    def check(self, name, ok, detail: object = ""):
        return self._check(name, ok, detail)

    def close(self):
        for p in self.procs:
            if p.poll() is None:  # only the Blender this check started
                p.kill()
        for f in self.logs:
            f.close()


class Check(base.Check):
    def __init__(self, run):
        super().__init__(run)
        self.blender = Blender(os.path.join(run, "blender"), self.job["bridgeRepo"], self.check)
        self.version = self.job.get("blender", "5.3")  # the driver's --blender
        self.inst = self.bclient = self.b = None
        self.before = {"profile": item3.profile_snapshot(), "quit": stat_or_none(item5a.SYSTEM_QUIT),
                       "blenders": item3.blender_pids()}

    def long(self, client, name, args):
        """(result, data or None, text, seconds) of a call; one answered 'running' is waited for with wait_for_job
        (rule S17)."""
        r, seconds = client.tool(name, args, timeout=120)
        waits = 0
        while not r.get("isError") and waits < JOB_WAITS:
            try:
                running = json.loads(text_of(r))
            except ValueError:
                break
            if not (isinstance(running, dict) and running.get("status") == "running" and running.get("job")):
                break
            r, s = client.tool("wait_for_job", {"job": running["job"]}, timeout=90)
            seconds, waits = seconds + s, waits + 1
        text = text_of(r)
        self.record["calls"].append({"server": "blender" if client is self.bclient else "daz", "tool": name, "args": args, "error": r.get("isError"),
                                     "seconds": round(seconds, 1), "job_waits": waits, "text": text[:400]})
        data = None
        if not r.get("isError"):
            try:
                data = data_of(r)
            except ValueError:
                pass
        return r, data, text, seconds

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("Daz Studio listens; its presence lists the app tools (rule D1)",
                  p and p["tools"] == base.APP_TOOLS, p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        names = [t["name"] for t in self.client.call("tools/list")["result"]["tools"]]
        self.check("the daz server offers send_to_blender (rule S9)", "send_to_blender" in names, names)
        self.inst = self.blender.launch(self.version, "window", self.root)
        if not self.blender.ready(self.inst):
            raise Stop("Blender did not start")
        self.bclient = Client(self.root, open(os.path.join(self.run, "server-blender-stderr.txt"), "ab"),
                              app="blender", name="check_item12")
        names = [t["name"] for t in self.bclient.call("tools/list")["result"]["tools"]]
        self.check("the blender server on the same mailbox offers send_to_daz (rule S9)", "send_to_daz" in names, names)
        self.inst.trigger("allow-python")
        self.must("the sidebar switch turns Python on in Blender for the checks",
                  self.wait_until(lambda: os.path.exists(self.inst.file("allow-python.done")), 10))
        self.b = item5a.Tester(self.blender, self.bclient, self.inst, f"Blender {self.version}", self.run)

    def quit_blender(self):
        self.bclient.close()
        self.bclient = None
        self.inst.trigger("stop")
        try:
            code = self.inst.proc.wait(60)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"Blender {self.version} quits; its quit.blend is in the run's temp folder and its presence is gone",
                   code is not None and os.path.isfile(os.path.join(self.inst.folder, "temp", "quit.blend"))
                   and self.inst.presence() is None, f"exit {code}")

    def main(self):
        try:
            self.start()
            for step in self.steps():
                step()
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            for c in (self.bclient, self.client):
                if c:
                    c.close()
            self.blender.close()
            after = item3.profile_snapshot()
            changed = sorted(k for k in set(self.before["profile"]) | set(after)
                             if self.before["profile"].get(k) != after.get(k))
            self.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
            self.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                       stat_or_none(item5a.SYSTEM_QUIT) == self.before["quit"], item5a.SYSTEM_QUIT)
            still = item3.blender_pids()
            self.check("Blenders this run did not start are still running, untouched", self.before["blenders"] <= still,
                       f"before {sorted(self.before['blenders'])}, after {sorted(still)}")
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1,
                      default=str)
        return 0 if ok else 1

