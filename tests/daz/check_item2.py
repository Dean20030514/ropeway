"""Plan item 2 acceptance, checks while Daz Studio runs (tools/daz_run.ps1 -Then, outside the MSIX package).

usage: python -I tests/daz/check_item2.py <run folder>

Reads job.json (mode: tools, raw, off, modal, cursor), daz.pid and truth.json (written by tests/daz/item2_scene.dsa), starts
this repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox) over stdio, calls the tools like a client and
compares what they return with what Daz Studio read itself. Writes check.json into the run folder and prints one
line per check. Exit code 0 = every check passed. Rules: protocol/SPEC.md (named in each check).
"""

import base64
import json
import os
import struct
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbmcp import mailbox  # noqa: E402

SERVER = os.path.join(ROOT, "src", "dbmcp_server.py")
SENDER = {"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "check"}
DAZ_TOOLS = ["capture_viewport", "get_app_info", "get_node_details", "get_scene_summary", "run_daz_script"]


class Client:
    """A minimal MCP client of the server over stdio (protocol revision 2025-11-25), safe for calls from threads."""

    def __init__(self, root, log):
        self.proc = subprocess.Popen([sys.executable, "-I", SERVER, "--app", "daz", "--mailbox", root],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
        self.responses = {}
        self.cond = threading.Condition()
        self.next_id = 0
        threading.Thread(target=self._read, daemon=True).start()
        r = self.call("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                     "clientInfo": {"name": "check_item2", "version": "0"}})
        self.server_info = r["result"]["serverInfo"]
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        for line in self.proc.stdout:
            message = json.loads(line)
            with self.cond:
                self.responses[message.get("id")] = message
                self.cond.notify_all()

    def _send(self, message):
        with self.cond:
            self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
            self.proc.stdin.flush()

    def call(self, method, params=None, timeout=90):
        with self.cond:
            self.next_id += 1
            rid = self.next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.monotonic() + timeout
        with self.cond:
            while rid not in self.responses:
                if not self.cond.wait(max(0.0, end - time.monotonic())):
                    raise TimeoutError(f"{method}: no response in {timeout} s")
            return self.responses.pop(rid)

    def tool(self, name, arguments=None, timeout=90):
        """(result, seconds) of tools/call."""
        t = time.monotonic()
        r = self.call("tools/call", {"name": name, "arguments": arguments or {}}, timeout)
        return r["result"], round(time.monotonic() - t, 2)

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def text_of(result):
    return "\n".join(b["text"] for b in result.get("content", []) if b["type"] == "text")


def data_of(result):
    text = text_of(result)
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError(f"not JSON (isError {result.get('isError')}): {text[:1000]}") from None


def png_size(data):
    return struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" else None


def jpeg_size(data):
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + length
    return None


def expected_kind(row):
    # rule D3: a light is also a camera in Daz Studio, so lights are told apart first
    a = row["is_a"]
    if a["DzBone"]:
        return "bone"
    if a["DzLight"]:
        return "light"
    if a["DzCamera"]:
        return "camera"
    if a["DzSkeleton"]:
        return "figure"
    if a["DzGroupNode"]:
        return "group"
    return "prop" if row["has_object"] else "node"


class Check:
    def __init__(self, run):
        self.run = run
        self.results = []
        self.record = {}
        with open(os.path.join(run, "job.json"), encoding="utf-8") as f:
            self.job = json.load(f)
        with open(os.path.join(run, "daz.pid"), encoding="ascii") as f:
            self.pid = int(f.read().strip())
        self.root = os.path.join(run, "dbmcp-mailbox")
        self.client = None

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
        return ok

    def presence_path(self):
        return os.path.join(self.root, "presence", f"daz-{self.pid}.json")

    def presence(self):
        try:
            with open(self.presence_path(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def wait_until(self, test, timeout, poll=0.1):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def truth(self):
        with open(os.path.join(self.run, "truth.json"), encoding="utf-8") as f:
            return json.load(f)

    def start_client(self):
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))

    def leftovers(self):
        found = []
        for sub in ("inbox", "replies", "results"):
            for dirpath, _, files in os.walk(os.path.join(self.root, sub)):
                found += [os.path.relpath(os.path.join(dirpath, f), self.root) for f in files]
        return found

    # ------------------------------------------------------------ modes

    def mode_tools(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 60)
        if not self.check("presence (rule D1)", p and p["tools"] == DAZ_TOOLS, p and p["tools"]):
            return
        truth = self.truth()
        self.start_client()
        info_result, seconds = self.client.tool("get_app_info")
        info = data_of(info_result)
        self.check("get_app_info", not info_result["isError"] and info["pid"] == self.pid and not info["raw_script"]
                   and info["app_version"].startswith("6.") and os.path.samefile(info["mailbox"], self.root),
                   f"{info} in {seconds} s")
        # rule D2: the presence is up to date before a reply, so calls back to back are not refused as busy
        refused = []
        for _ in range(5):
            r, seconds = self.client.tool("get_app_info")
            if r["isError"]:
                refused.append(f"{text_of(r)} ({seconds} s)")
        self.check("calls back to back are not refused as busy (rule D2)", not refused, refused)
        self.summary(truth)
        self.details(truth)
        self.viewport()
        r, seconds = self.client.tool("run_daz_script", {"code": "1"})
        self.check("run_daz_script while off (rule D5)",
                   r["isError"] and "需要用户在 DAZ Studio 里自己打开" in text_of(r), f"{text_of(r)} ({seconds} s)")
        self.direct_requests()
        self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())

    def summary(self, truth):
        r, seconds = self.client.tool("get_scene_summary", {"max_nodes": 1000})
        s = data_of(r)
        rows = {row["id"]: row for row in s["nodes"]}
        expected = {t["id"]: t for t in truth["nodes"] if not t["is_a"]["DzBone"] and not t["editor"]}
        self.record["summary_seconds"] = seconds
        self.check("summary lists every node once, bones and editor nodes left out (rule D3)",
                   set(rows) == set(expected) and len(rows) == len(s["nodes"]),
                   f"only in summary {sorted(set(rows) - set(expected))}, missing {sorted(set(expected) - set(rows))}")
        wrong = []
        for nid, t in expected.items():
            row = rows.get(nid)
            want = (t["path"], t["label"], expected_kind(t), t["type"], not t["visible"], t["selected"])
            got = row and (row["path"], row["label"], row["kind"], row["type"], row.get("hidden", False),
                           row.get("selected", False))
            if got != want:
                wrong.append({"id": nid, "want": want, "got": got})
        self.check("summary rows match Daz (path, label, kind, type, hidden, selected)", not wrong, wrong)
        seen = set()
        order_ok = True
        for row in s["nodes"]:
            parent = row["path"].rsplit("/", 1)[0] if "/" in row["path"] else None
            visible_parent = parent is None or parent in seen or any(
                t["path"] == parent and (t["is_a"]["DzBone"] or t["editor"]) for t in truth["nodes"])
            order_ok &= visible_parent
            seen.add(row["path"])
        self.check("summary in tree order (rule D3)", order_ok)
        bones = sum(1 for t in truth["nodes"] if t["is_a"]["DzBone"])
        counts = s["counts"]
        self.check("summary counts", counts["nodes"] == len(expected) and counts["bones"] == bones, counts)
        self.check("summary selection", (s["selection"], s["primary_selection"]) == (truth["selection"], truth["primary"]),
                   (s["selection"], s["primary_selection"]))
        figures = [t for t in expected.values() if expected_kind(t) == "figure"]
        bad = [f["path"] for f in figures if rows[f["id"]].get("bones") != f["bones"]
               or rows[f["id"]].get("fitted_to") != f["follow"]]
        self.check("summary figures: bones and fit target", not bad, bad)

    def details(self, truth):
        wrong = []
        for t in truth["nodes"]:
            if t["editor"]:
                continue
            r, _ = self.client.tool("get_node_details", {"node": f"#{t['id']}", "properties": "none"})
            if r["isError"]:
                wrong.append({"id": t["id"], "error": text_of(r)})
                continue
            d = data_of(r)
            far = max(abs(a - b) for a, b in zip(d["world_position"], t["world_position"]))
            want = (t["path"], t["name"], t["label"], expected_kind(t), t["parent"], t["vertices"], t["visible"],
                    t["selected"])
            got = (d["path"], d["name"], d["label"], d["kind"], d["parent"], (d.get("object") or {}).get("vertices"),
                   d.get("visible"), d.get("selected"))
            if got != want or far > 1e-3 or (t["is_a"]["DzSkeleton"] and (d["bones"], d["fitted_to"]) != (t["bones"], t["follow"])):
                wrong.append({"id": t["id"], "want": want, "got": got, "position_off": far})
        self.check("details of every node by #id match Daz (rule D3)", not wrong, wrong)

        def resolve(spec):
            r, _ = self.client.tool("get_node_details", {"node": spec, "properties": "none"})
            return text_of(r) if r["isError"] else data_of(r)["path"]
        by_name = {t["path"]: t for t in truth["nodes"]}
        spot = [t for t in truth["nodes"] if t["name"] == "TestSpot"][0]
        cases = {"Group/Cube": "Group/Cube", "Sub/Cube": "Group/Sub/Cube", "TestFigure/Hat": "TestFigure/hip/head/Hat",
                 "Hat": "TestFigure/hip/head/Hat", "Empty Node": "Empty", spot["label"]: "TestSpot"}
        got = {spec: resolve(spec) for spec in cases}
        self.check("node names, paths and labels resolve (rule D3)", got == cases, got)
        ambiguous = resolve("Cube")
        self.check("an ambiguous name lists the candidates (rule D3)",
                   "invalid_arguments" in ambiguous and all(
                       f"{p} (#{by_name[p]['id']})" in ambiguous for p in ("Group/Cube", "Group/Sub/Cube")), ambiguous)
        r, _ = self.client.tool("get_node_details", {"node": "Empty"})
        d = data_of(r)
        x = [p for p in d.get("properties", []) if p["name"] == "XTranslate"]
        self.check("changed properties include the one the scene set (rule D3)",
                   x and x[0]["value"] == 12.5 and x[0]["default"] == 0,
                   {"XTranslate": x, "changed": [p["name"] for p in d.get("properties", [])]})
        r, _ = self.client.tool("get_node_details", {"node": "Empty", "properties": "all", "filter": "translate"})
        names = sorted(p["name"] for p in data_of(r)["properties"])
        self.check("all properties with a filter", names == ["XTranslate", "YTranslate", "ZTranslate"], names)

    def viewport(self):
        for fmt, magic, size_of in (("jpeg", b"\xff\xd8", jpeg_size), ("png", b"\x89PNG", png_size)):
            r, seconds = self.client.tool("capture_viewport", {"format": fmt})
            if r["isError"]:
                self.check(f"capture_viewport {fmt} (rule D4)", False, text_of(r))
                continue
            image, info = r["content"][0], json.loads(r["content"][1]["text"])
            data = base64.b64decode(image["data"])
            size = size_of(data)
            longest = max(info["captured"])
            self.record[f"capture_{fmt}"] = {"seconds": seconds, "bytes": len(data), "info": info}
            self.check(f"capture_viewport {fmt} (rule D4)",
                       data.startswith(magic) and image["mimeType"] == f"image/{fmt}"
                       and size is not None and size == (info["width"], info["height"])
                       and max(size) == min(1024, longest),
                       f"{size}, {len(data)} bytes, captured {info['captured']}, {seconds} s")

    def direct_requests(self):
        # rule M15: a tool the receiver does not have gets unknown_tool
        request = mailbox.send(self.root, "daz", self.pid, "no_such_tool", {}, SENDER, 20)
        state, reply = mailbox.wait(self.root, "daz", self.pid, request["id"], 20)
        self.check("unknown tool through the mailbox (rule M15)",
                   state == "replied" and reply["error"]["code"] == "unknown_tool", (state, reply and reply["error"]))
        # rule M10: a claimed request past its deadline is dropped without running or a reply
        request = mailbox.send(self.root, "daz", self.pid, "get_app_info", {}, SENDER, -1)
        gone = self.wait_until(lambda: mailbox.is_claimed(self.root, "daz", self.pid, request["id"]), 10)
        time.sleep(1.0)
        reply = mailbox.take_reply(self.root, request["id"])
        self.check("a request past its deadline is dropped (rule M10)", gone and reply is None, reply)

    def mode_raw(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 60)
        if not self.check("presence", p, p):
            return
        truth = self.truth()
        self.start_client()
        info = data_of(self.client.tool("get_app_info")[0])
        self.check("switch on (rule D5)", info["raw_script"], info)
        r, _ = self.client.tool("run_daz_script", {"code": "print('hi', 2); Scene.getNumNodes()"})
        self.check("value and print (rule D5)",
                   not r["isError"] and data_of(r) == {"value": truth["node_count"], "printed": "hi 2"}, text_of(r))
        r, _ = self.client.tool("run_daz_script", {"code": "Scene.getPrimarySelection()"})
        value = data_of(r)["value"] if not r["isError"] else None
        self.check("a Daz object is described (rule D5)",
                   isinstance(value, dict) and value.get("class") == "DzFigure" and value.get("name") == "TestFigure",
                   text_of(r))
        r, _ = self.client.tool("run_daz_script", {"code": "print('before');\nvar a = 1;\nnoSuchFunction();"})
        message = text_of(r)
        self.check("an error gives message, line and what was printed (rule D5)",
                   r["isError"] and "failed" in message and "noSuchFunction" in message and "(line" in message
                   and "before" in message, message)
        # a plain object and an array come back as data (DAZ Script 6.25+ gives every object className())
        r, _ = self.client.tool("run_daz_script", {"code": "({a: 1, b: [1, 'x'], c: {d: null}})"})
        self.check("a plain object comes back as data (rule D5)",
                   not r["isError"] and data_of(r) == {"value": {"a": 1, "b": [1, "x"], "c": {"d": None}}}, text_of(r))
        empty = [t for t in truth["nodes"] if t["name"] == "Empty"][0]
        code = f"Scene.findNodeByElementID({empty['id']}).getXPosControl().setValue(30); 'moved'"
        r, _ = self.client.tool("run_daz_script", {"code": code})
        r2, _ = self.client.tool("run_daz_script", {"code": "UndoStack.getUndoCaption()"})
        self.check("one undo step named DazBlenderMCP script (rule D5)",
                   not r["isError"] and not r2["isError"] and data_of(r2)["value"] == "DazBlenderMCP script",
                   text_of(r2))
        self.render_while_calling()

    def render_while_calling(self):
        # rules D2 and M13: a tool that keeps Daz Studio's main thread (an Iray render) leaves the presence fresh
        # and busy; a second call meanwhile is refused or withdrawn, never lost; Daz answers again afterwards
        image = os.path.join(self.run, "render.png").replace("\\", "/")
        code = """
var rm = App.getRenderMgr();
var iray = rm.findRenderer("DzIrayRenderer");
if (iray) { rm.setActiveRenderer(iray); }
function holders() {
    var list = [];
    var els = rm.getRenderElementObjects ? rm.getRenderElementObjects() : [];
    for (var i = 0; i < els.length; i++) { list.push(els[i]); }
    var r = rm.getActiveRenderer();
    if (r && r.getPropertyHolder && r.getPropertyHolder()) { list.push(r.getPropertyHolder()); }
    return list;
}
function find(name) {
    var hs = holders();
    for (var i = 0; i < hs.length; i++) {
        var ps = hs[i].getPropertyList ? hs[i].getPropertyList() : [];
        for (var j = 0; j < ps.length; j++) { if (ps[j].getName() === name) { return ps[j]; } }
    }
    return null;
}
var set = {};
[["Max Samples", 100], ["Max Time", 20], ["Rendering Quality Enable", false], ["Constrain Proportions", false]]
    .forEach(function (w) { var p = find(w[0]); if (p) { if (p.inherits("DzBoolProperty")) { p.setBoolValue(w[1]); } else { p.setValue(w[1]); } set[w[0]] = true; } });
var size = find("Pixel Size");
if (size) { size.setValue(new Point(160, 120)); }
var opts = rm.getRenderOptions();
opts.renderImgToId = DzRenderOptions.DirectToFile;
opts.renderImgFilename = "%s";
try { opts.renderViewport = false; } catch (e) {}
try { opts.isCurrentFrameRender = true; } catch (e) {}
var t = Date.now();
var ok = rm.doRender(opts);
({renderer: String(rm.getActiveRenderer().className()), set: set, ok: ok, seconds: (Date.now() - t) / 1000,
  written: new DzFileInfo("%s").exists()})
""" % (image, image)
        outcome = {}

        def render():
            r, seconds = self.client.tool("run_daz_script", {"code": code}, timeout=120)
            outcome["render"] = {"error": r["isError"], "text": text_of(r), "seconds": seconds}
        thread = threading.Thread(target=render)
        thread.start()
        updates = []
        busy_at = None
        t0 = time.monotonic()
        while thread.is_alive() and time.monotonic() - t0 < 110:
            p = self.presence()
            if p and (not updates or updates[-1][1] != p["updated"]):
                updates.append((round(time.monotonic() - t0, 2), p["updated"], p["busy"]))
                if p["busy"] and busy_at is None:
                    busy_at = time.monotonic() - t0
                    r, seconds = self.client.tool("get_scene_summary", {"max_nodes": 5})
                    outcome["second_call"] = {"error": r["isError"], "text": text_of(r)[:200], "seconds": seconds,
                                              "at": round(busy_at, 2)}
            time.sleep(0.05)
        thread.join(130)
        gaps = [round(b[0] - a[0], 2) for a, b in zip(updates, updates[1:])]
        outcome["presence_updates"] = updates
        outcome["largest_gap_s"] = max(gaps) if gaps else None
        self.record["render"] = outcome
        second = outcome.get("second_call", {})
        self.check("busy while a tool keeps the main thread (rules D2 and M13)", busy_at is not None,
                   f"busy after {busy_at} s; presence updates {len(updates)}")
        self.check("presence stays fresh during the render (rule D2)",
                   outcome["largest_gap_s"] is None or outcome["largest_gap_s"] < 7, f"largest gap {outcome['largest_gap_s']} s")
        self.check("a second call during the render is refused at once, not lost (rule M13)",
                   second.get("error") and "正忙" in second.get("text", "") and second.get("seconds", 99) < 3, second)
        self.check("the render call itself comes back (no deadlock)", "render" in outcome, outcome.get("render"))
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 180)
        r, seconds = self.client.tool("get_app_info")
        self.check("Daz answers again after the render", p and not r["isError"], f"{seconds} s")
        self.check("mailbox left clean after the render (rule M7)", not self.leftovers(), self.leftovers())

    def phase(self):
        try:
            with open(os.path.join(self.run, "phase.json"), encoding="utf-8") as f:
                return json.load(f)["phase"]
        except (OSError, ValueError, KeyError):
            return None

    def mode_cursor(self):
        # rule D2, driven by the job script, not by a tool (a script's busy cursor ends with the script: it belongs to
        # its DzScriptContext). The job script pumps events: first plain, then with the busy cursor, then clears it.
        p = self.wait_until(lambda: self.phase() == "plain" and self.presence(), 60)
        if not self.check("presence while the job script pumps events", p, self.phase()):
            return
        self.start_client()
        plain_busy = (self.presence() or p)["busy"]
        r, seconds = self.client.tool("get_app_info", timeout=60)
        self.record["plain"] = {"presence_busy": plain_busy, "error": r["isError"], "text": text_of(r)[:200],
                                "seconds": seconds}
        # a tool started from inside another script's processEvents: it must come back (no deadlock), as the
        # presence said (not busy: it runs; busy: refused at once)
        self.check("a call while another script pumps events comes back as the presence said (rule D2)",
                   seconds < 10 and r["isError"] == plain_busy, self.record["plain"])
        busy = self.wait_until(lambda: self.phase() == "cursor" and (q := self.presence()) and q["busy"] and q,
                               self.job.get("pumpSeconds", 15) + 15)
        r, seconds = self.client.tool("get_app_info")
        self.record["cursor"] = {"presence_busy": bool(busy), "error": r["isError"], "text": text_of(r)[:200],
                                 "seconds": seconds}
        self.check("the busy cursor makes the plugin busy (rule D2)",
                   not plain_busy and busy and r["isError"] and "正忙" in text_of(r) and seconds < 3,
                   self.record["cursor"])
        request = mailbox.send(self.root, "daz", self.pid, "get_app_info", {}, SENDER, 30)
        time.sleep(3)
        claimed = mailbox.is_claimed(self.root, "daz", self.pid, request["id"])
        withdrawn = mailbox.withdraw(self.root, "daz", self.pid, request["id"])
        self.check("a request is not claimed under the busy cursor (rule M13)", not claimed and withdrawn,
                   (claimed, withdrawn))
        idle = self.wait_until(lambda: self.phase() == "done" and (q := self.presence()) and not q["busy"] and q,
                               self.job.get("pumpSeconds", 15) + 30)
        r, seconds = self.client.tool("get_app_info")
        self.check("calls work again after the busy cursor cleared", idle and not r["isError"], f"{seconds} s")
        self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())

    def mode_off(self):
        # rule D1: DBMCP_LISTEN=0 writes no presence and claims nothing
        done = self.wait_until(lambda: os.path.exists(os.path.join(self.run, "done.json")), 60)
        time.sleep(5)  # the plugin's first ticks would have written its presence by now
        self.check("no presence (rule D1)", done and not os.path.exists(os.path.join(self.root, "presence")),
                   os.listdir(self.root) if os.path.isdir(self.root) else "no mailbox folder")
        request = mailbox.send(self.root, "daz", self.pid, "get_app_info", {}, SENDER, 30)
        time.sleep(3)
        claimed = mailbox.is_claimed(self.root, "daz", self.pid, request["id"])
        withdrawn = mailbox.withdraw(self.root, "daz", self.pid, request["id"])
        self.check("a request is never claimed (rule D1)", not claimed and withdrawn, (claimed, withdrawn))
        self.start_client()
        r, seconds = self.client.tool("get_app_info")
        self.check("the server says nobody listens, at once", r["isError"] and seconds < 5,
                   f"{text_of(r)} ({seconds} s)")

    def mode_modal(self):
        # rules D2 and M13: a modal dialog makes the plugin busy; requests wait unclaimed; calls are refused
        p = self.wait_until(self.presence, 120)
        if not self.check("presence", p, p):
            return
        busy = self.wait_until(lambda: (q := self.presence()) and q["busy"] and q, 120)
        ours = os.path.exists(os.path.join(self.run, "done.json"))
        self.record["modal"] = {"busy_seen": bool(busy), "our_dialog": ours}
        if not self.check("busy while a modal dialog is open (rule D2)", busy,
                          "the test's own dialog" if ours else "a dialog before the test's (not answered)"):
            return
        self.start_client()
        r, seconds = self.client.tool("get_app_info")
        self.check("a call during the dialog is refused at once (rule M13)",
                   r["isError"] and "正忙" in text_of(r) and seconds < 3, f"{text_of(r)} ({seconds} s)")
        request = mailbox.send(self.root, "daz", self.pid, "get_app_info", {}, SENDER, 30)
        time.sleep(3)
        claimed = mailbox.is_claimed(self.root, "daz", self.pid, request["id"])
        withdrawn = mailbox.withdraw(self.root, "daz", self.pid, request["id"])
        self.check("a request is not claimed during the dialog (rule M13)", not claimed and withdrawn,
                   (claimed, withdrawn))
        if not ours:
            self.record["modal"]["note"] = "a dialog the test did not open stayed open; left for the user"
            return
        idle = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q,
                               self.job.get("modalSeconds", 30) + 60)
        r, seconds = self.client.tool("get_app_info")
        self.check("calls work again after the dialog closed", idle and not r["isError"], f"{seconds} s")

    def main(self):
        mode = self.job["mode"]
        try:
            getattr(self, "mode_" + mode)()
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            if self.client:
                self.client.close()
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False,
                      indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(os.path.abspath(sys.argv[1])).main())
