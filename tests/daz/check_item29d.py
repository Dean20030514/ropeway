# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 29d acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item29d.py <run folder>

Daz Studio runs tests/daz/item29d_scene.dsa (Iray active, no early stop by quality) with the repository's tool script
(daz-run --repo-scripts). This check starts the repository's MCP server on the run's mailbox, loads Genesis 9 from
the user's content library (read only: nothing is written into it) and stops two Iray renders (rule M17): one that
became a job, with wait_for_job's cancel (rule S17), and one the client cancels before that (rule S12). Writes
check.json into the run folder and prints one line per check. Exit code 0 = every check passed.
"""

import json
import os
import sys
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from mcp_client import Client, data_of, text_of  # noqa: E402

FIGURE = "/People/Genesis 9/Genesis 9.duf"
RENDER = {"width": 1280, "height": 720, "max_seconds": 600}


class Stop(Exception):
    """A check the later ones depend on failed."""


class Check:
    def __init__(self, run):
        self.run = run
        self.results = []
        self.record: dict[str, Any] = {"calls": []}
        with open(os.path.join(run, "daz.pid"), encoding="ascii") as f:
            self.pid = int(f.read().strip())
        self.root = os.path.join(run, "dbmcp-mailbox")
        self.inbox = os.path.join(self.root, "inbox", f"daz-{self.pid}")
        self.client: Any = None

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {json.dumps(detail, ensure_ascii=False)[:600]}"
                                                    if detail != "" else ""), flush=True)
        return ok

    def must(self, name, ok, detail: object = ""):
        if not self.check(name, ok, detail):
            raise Stop(name)

    @staticmethod
    def wait_until(test, timeout, poll=0.1):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def presence(self):
        try:
            with open(os.path.join(self.root, "presence", f"daz-{self.pid}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def busy(self):
        p = self.presence()
        return bool(p and p.get("busy"))

    def idle(self):
        p = self.presence()
        return bool(p and not p.get("busy"))

    def markers(self):
        return sorted(n for n in os.listdir(self.inbox) if n.endswith(".stop")) if os.path.isdir(self.inbox) else []

    def tool(self, name, arguments, timeout=120):
        result, seconds = self.client.tool(name, arguments, timeout=timeout)
        self.record["calls"].append({"tool": name, "arguments": arguments, "seconds": seconds,
                                     "isError": result.get("isError"), "text": text_of(result)[:2000],
                                     "blocks": [b["type"] for b in result.get("content", [])]})
        return result, seconds

    def finished(self, result, limit=900):
        """A result that may be a job (rule S17): waited for until it is the call's own."""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            try:
                d = json.loads(text_of(result))
            except ValueError:
                return result
            if not (isinstance(d, dict) and d.get("status") in ("running", "stopping") and d.get("job")):
                return result
            result, _ = self.tool("wait_for_job", {"job": d["job"]})
        raise Stop("no result in time")

    def run_checks(self):
        self.must("the plugin listens (rule D1)", self.wait_until(self.idle, 180))
        log = open(os.path.join(self.run, "server-stderr.txt"), "wb")
        self.client = Client(self.root, log)
        r = self.finished(self.tool("load_content", {"path": FIGURE}, timeout=600)[0])
        self.must("Genesis 9 loads (rule D7)", not r.get("isError"), text_of(r)[:300])

        # a render that became a job: wait_for_job's cancel stops it (rules S17, M17, D10)
        file_a = os.path.join(self.run, "stopped-job.png").replace("\\", "/")
        r, seconds = self.tool("render_image", dict(RENDER, file=file_a))
        job = data_of(r)
        self.must("a render past about 50 s answers a job (rule S17)",
                  job.get("status") == "running" and job.get("tool") == "render_image" and seconds >= 45,
                  {"seconds": seconds, "answer": job})
        self.check("Daz Studio is busy while it renders (rule M13)", self.busy())
        t = time.monotonic()
        r, _ = self.tool("wait_for_job", {"job": job["job"], "cancel": True, "wait_s": 45})
        r = self.finished(r, 120)
        took = round(time.monotonic() - t, 1)
        blocks = [b["type"] for b in r.get("content", [])]
        info = json.loads(next(b["text"] for b in reversed(r["content"]) if b["type"] == "text"))
        self.check("wait_for_job's cancel stops the render within seconds, not by max_seconds (rules S17, M17)",
                   not r.get("isError") and info.get("stopped") is True and took < 30,
                   {"took_s": took, "info": info})
        self.check("the stopped render's result gives the file Iray wrote and its preview (rule D10)",
                   info.get("file") == file_a and os.path.exists(file_a) and blocks[0] == "image",
                   {"file": info.get("file"), "exists": os.path.exists(file_a), "blocks": blocks})
        self.check("Daz Studio is idle again right after (rule M13)", self.wait_until(self.idle, 10))
        self.check("no stop marker is left behind (rule M17)", not self.markers(), self.markers())
        self.record["job_stop"] = {"took_s": took, "info": info, "render_seconds": info.get("seconds")}

        # a render the client cancels before it becomes a job: the server asks Daz Studio to stop it (rules S12, M17)
        file_b = os.path.join(self.run, "stopped-call.png").replace("\\", "/")
        with self.client.cond:
            self.client.next_id += 1
            rid = self.client.next_id
        self.client._send({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                           "params": {"name": "render_image", "arguments": dict(RENDER, file=file_b)}})
        self.must("Daz Studio starts the second render", self.wait_until(self.busy, 30))
        time.sleep(5)  # well into the render
        t = time.monotonic()
        self.client._send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                           "params": {"requestId": rid, "reason": "acceptance"}})
        idle = self.wait_until(self.idle, 60)
        took = round(time.monotonic() - t, 1)
        self.check("a cancelled call's render stops within seconds (rules S12, M17)", idle and took < 30,
                   {"took_s": took})
        time.sleep(2)
        with self.client.cond:
            answered = rid in self.client.responses
        self.check("the cancelled call gets no response (rule S12)", not answered)
        self.check("Iray wrote what it had rendered (rule D10)", os.path.exists(file_b), file_b)
        self.check("no stop marker is left behind (rule M17)", not self.markers(), self.markers())
        self.record["call_stop"] = {"took_s": took}

        r, _ = self.tool("get_app_info", {})
        self.check("the server and Daz Studio still answer afterwards", not r.get("isError"), text_of(r)[:200])


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    c = Check(argv[0])
    try:
        c.run_checks()
    except Stop:
        pass
    except Exception as e:  # noqa: BLE001 - recorded as a failed check
        c.check("the check ran to its end", False, repr(e))
    finally:
        if c.client:
            c.client.close()
    ok = all(r["ok"] for r in c.results) and bool(c.results)
    with open(os.path.join(c.run, "check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "results": c.results, "record": c.record}, f, ensure_ascii=False, indent=1)
    print(f"{sum(r['ok'] for r in c.results)}/{len(c.results)} checks passed", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
