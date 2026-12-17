# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12 acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item12.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa with DBB_SCRIPTS = DazBlenderBridge's Daz scripts. This check starts Blender
5.3 with a window opened behind other windows on the same mailbox (<run>/dbmcp-mailbox), running
tests/blender/item5a_scene.py (this repository's extension and DazBlenderBridge's in a throwaway profile, with the
isolation of tests/blender/accept_item5a.py), and both servers. Then (rule S18):
  Genesis 9 and a shirt from the user's content library (read only) go to Blender in two steps (export_to_blender,
      then import_daz_package), and one undo in Blender takes them back; then send_to_blender sends them in one call:
      its result holds both steps' results, and Blender has the same objects as after the two steps;
  in Blender a shape key (value 0.7) is added to Genesis 9, and send_to_daz sends it back in one call into a content
      directory in the run folder (never mapped): Daz Studio shows the morph at Blender's value;
  neither send changes the scene or the undo history of the program it exports from.
Afterwards Blender quits; the user's Blender profile folder and the system temp folder's quit.blend are as they were,
and Blenders this run did not start are untouched. Writes check.json into the run folder and prints one line per check.
Exit code 0 = every check passed.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item5a as base  # noqa: E402  (puts src/ and tests/ on the path)
from check_item5a import ROOT, Stop  # noqa: E402
from check_item5b import UNDO as DAZ_UNDO, lookup, same_path  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tests", "blender"))  # before tests/daz: its accept_item5a is the Blender one
import accept_item3 as item3  # noqa: E402
import accept_item5a as item5a  # noqa: E402
import accept_item5b as item5b  # noqa: E402
from accept_item4b import diff, stat_or_none  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

FIGURE_NODE = "Genesis9"
JOB_WAITS = 12  # wait_for_job calls at most for one call answered 'running' (rule S17), 45 s each
# accept_item5b.py's shape key without its pose: the front of the belly out, up to 0.4 cm, at 0.7
_POSE = "_arm = D.objects[_ARM]"
assert _POSE in item5b.SHAPE_AND_POSE
SHAPE = (item5b.CONSTANTS + item5b.SHAPE_AND_POSE.split(_POSE)[0]
         + "C.view_layer.update()\n{'moved': _moved, 'value': _kb.value}\n")
# What a send's result may differ in from the step's own call: where the package went, times and sizes
EXPORT_SAME = ("objects", "objects_total", "format_version", "bridge_version", "warnings_total")
IMPORT_SAME = ("objects", "objects_total", "collections", "materials", "images", "sliders", "scene_changes",
               "format_version", "undo", "warnings_total")


def pick(d, keys):
    return {k: d.get(k) for k in keys}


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
        self.version = self.job.get("blender", "5.3")  # accept_item12.py --blender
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

    # ------------------------------------------------------------ steps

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

    def two_steps(self):
        self.daz("select", ids=[self.g9])
        b0 = self.b.state()
        folder = os.path.join(self.run, "pkg-two").replace("\\", "/")
        _, e, text, _ = self.long(self.client, "export_to_blender", {"nodes": [FIGURE_NODE], "folder": folder})
        self.must("two steps: export_to_blender writes the package", e and os.path.isfile(e["manifest"]), e or text)
        _, i, text, _ = self.long(self.bclient, "import_daz_package", {"manifest": e["manifest"]})
        self.must("two steps: import_daz_package imports it in Blender", i, text[:600])
        after, back = self.b.after_undo(1)
        self.check("two steps: one undo in Blender takes the import back (rule B13)", back == b0, diff(b0, back)[:10])
        self.two = {"export": e, "import": i, "state": after}
        self.record["two_steps"] = {"export": pick(e, EXPORT_SAME), "import": pick(i, IMPORT_SAME)}

    def to_blender(self):
        s0, fp0, b0 = self.daz("state"), self.daz("fingerprint"), self.b.state()
        folder = os.path.join(self.run, "pkg-one").replace("\\", "/")
        _, d, text, seconds = self.long(self.client, "send_to_blender",
                                        {"export": {"nodes": [FIGURE_NODE], "folder": folder}})
        s1, fp1, b1 = self.daz("state"), self.daz("fingerprint"), self.b.state()
        self.record["send_to_blender"] = {"seconds": round(seconds, 1), "result": d or text[:800]}
        self.must("send_to_blender sends Genesis 9 with its shirt to Blender in one call (rule S18)",
                  d and sorted(d) == ["blender_pid", "export", "import"], d or text[:800])
        e, i = d["export"], d["import"]
        self.check("its result holds both steps' results: the package written where asked, without the hint to "
                   "import it by hand, and the Blender that imported it (rule S18)",
                   same_path(e["manifest"], folder + "/manifest.json") and os.path.isfile(e["manifest"])
                   and "next" not in e and same_path(i["folder"], folder) and d["blender_pid"] == self.inst.pid,
                   {"manifest": e.get("manifest"), "folder": i.get("folder"), "pid": d.get("blender_pid"),
                    "next": "next" in e})
        self.check("the export is the one the two steps wrote: objects, vertices, shape keys, format (rule S18)",
                   pick(e, EXPORT_SAME) == pick(self.two["export"], EXPORT_SAME),
                   diff(pick(self.two["export"], EXPORT_SAME), pick(e, EXPORT_SAME))[:10])
        self.check("the import is the one the two steps made: objects, collection, materials, images, scene "
                   "changes, undo step (rule S18)", pick(i, IMPORT_SAME) == pick(self.two["import"], IMPORT_SAME),
                   diff(pick(self.two["import"], IMPORT_SAME), pick(i, IMPORT_SAME))[:10])
        self.check("Blender holds the same objects as after the two steps: names, types, parents, collections, "
                   "vertices, faces, shape keys, materials, modifiers, bones, data-block counts (rule S18)",
                   b1 == self.two["state"] and b1 != b0, diff(self.two["state"], b1)[:10])
        fd = base.fingerprint_diff(fp0["values"], fp1["values"])
        self.check("in Daz Studio the scene is as it was and no undo step was added (rules D11, S18)",
                   not fd["changed"] and not fd["removed"] and all("~" in k and v == 0 for k, v in fd["added"].items())
                   and s1["undo_caption"] == s0["undo_caption"] and s1["selection"] == s0["selection"]
                   and s1["node_count"] == s0["node_count"],
                   {"changed": fd["changed"][:5], "removed": fd["removed"][:5], "added": base.added_summary(fd),
                    "undo": [s0["undo_caption"], s1["undo_caption"]]})

    def to_daz(self):
        content = os.path.join(self.run, "content")
        os.makedirs(content)
        made = self.b.py(SHAPE)
        self.must(f"Blender: a shape key {item5b.KEY} at {item5b.KEY_VALUE} on {item5b.MESH}",
                  made and made["moved"] > 50 and abs(made["value"] - item5b.KEY_VALUE) < 1e-6, made)
        s0, fp0, b0 = self.daz("state"), self.daz("fingerprint"), self.b.state()
        root = next(r["path"] for r in s0["roots"] if r["id"] == self.g9)
        _, d, text, seconds = self.long(self.bclient, "send_to_daz", {
            "export": {"object": item5b.MESH, "shape_keys": [item5b.KEY], "content_dir": content.replace("\\", "/")},
            "import": {"figure": FIGURE_NODE}})
        s1, fp1, b1 = self.daz("state"), self.daz("fingerprint"), self.b.state()
        self.record["send_to_daz"] = {"seconds": round(seconds, 1), "result": d or text[:800]}
        self.must("send_to_daz sends the shape key back to Daz Studio in one call (rule S18)",
                  d and sorted(d) == ["daz_pid", "export", "import"], d or text[:800])
        e, i = d["export"], d["import"]
        morphs = i.get("morphs") or []
        written = [os.path.relpath(os.path.join(p, n), content) for p, _, names in os.walk(content) for n in names]
        self.check("its result holds both steps' results: the package export_to_daz wrote, without the hint to load "
                   "it by hand, load_from_blender's morph at Blender's value, the Daz Studio that loaded it "
                   "(rule S18)",
                   os.path.isfile(e.get("manifest", "")) and "next" not in e and d["daz_pid"] == self.pid
                   and len(morphs) == 1 and morphs[0].get("name") == item5b.KEY
                   and abs(morphs[0].get("value", 0) - item5b.KEY_VALUE) < 1e-4 and i.get("undo") == DAZ_UNDO
                   and written, {"manifest": e.get("manifest"), "morphs": morphs, "undo": i.get("undo"),
                                 "written": written[:5], "pid": d.get("daz_pid")})
        before, dialled = lookup(fp0["values"], root, ("morph", item5b.KEY)), lookup(fp1["values"], root,
                                                                                   ("morph", item5b.KEY))
        self.check("Daz Studio shows the morph on Genesis 9 at Blender's value (rules D12, S18)",
                   before is None and dialled is not None and abs(dialled - item5b.KEY_VALUE) < 1e-4,
                   {"before": before, "after": dialled})
        self.check("the load is one undo step in Daz Studio (rule D12)",
                   s1["undo_caption"] == DAZ_UNDO and s0["undo_caption"] != DAZ_UNDO,
                   [s0["undo_caption"], s1["undo_caption"]])
        self.check("export_to_daz left the Blender scene as it was (rule B14)", b1 == b0, diff(b0, b1)[:10])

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

    def steps(self):
        """What runs after start(), in order (check_item25.py has its own)."""
        return self.load, self.two_steps, self.to_blender, self.to_daz, self.quit_blender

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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
