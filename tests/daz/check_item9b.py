# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9b acceptance, checks while Daz Studio runs (tools/daz_run.ps1 -Then, outside the MSIX package).

usage: python -I tests/daz/check_item9b.py <run folder>

Daz Studio runs tests/daz/item9b_scene.dsa, which answers cmd-<n>.json files with what Daz Studio reads itself (and
undoes on request). This check starts the repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox), loads
Genesis 9 with a fitted shirt from the user's content library (read only: nothing is written into it) and uses the four
tools of plan item 9b: set_environment with an HDRI it writes into the run folder, export_file and save_scene into the
run folder, and delete_nodes, every guard of the confirmation (S16) with a call that it stops, and compares what they
say with what Daz Studio reads, one undo step per change included. The exported models are deleted at the end (their
sizes are in the record). Writes check.json into the run folder and prints one line per check. Exit code 0 = every
check passed. Rules: protocol/SPEC.md (named in each check).
"""

import json
import os
import sys
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

APP_TOOLS = sorted(t["name"] for t in catalog.tools("daz") if t["_runs"] == "app")  # the presence lists these (D1)
CONFIRMED = {"export_file", "save_scene", "delete_nodes"}
FIGURE = "/People/Genesis 9/Genesis 9.duf"
SHIRT = "/People/Genesis 9/Clothing/Daz Originals/Base Clothing/G9 Base Shirt.duf"
MADE_UP = "0123456789abcdef0123456789abcdef"


def ours(tool):
    return "DazBlenderMCP " + tool  # rule D6: the undo step of a tool


def same_path(a, b):
    return bool(a) and bool(b) and a.replace("\\", "/").lower() == b.replace("\\", "/").lower()


def write_hdr(path):
    """A small flat Radiance .hdr (sky blue over grey): RGBE pixels without run-length encoding."""
    w, h = 32, 16
    rows = [(bytes([60, 110, 200, 128]) if y < h // 2 else bytes([90, 90, 90, 128])) * w for y in range(h)]
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h, w) + b"".join(rows))


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def stat(path):
    try:
        s = os.stat(path)
        return [s.st_size, s.st_mtime_ns]
    except OSError:
        return None


class Stop(Exception):
    """A check the later ones depend on failed."""


class Check:
    def __init__(self, run):
        self.run = run
        self.results = []
        self.record: dict[str, Any] = {"calls": []}
        self.n = 0
        with open(os.path.join(run, "daz.pid"), encoding="ascii") as f:
            self.pid = int(f.read().strip())
        self.root = os.path.join(run, "dbmcp-mailbox")
        self.client: Client | None = None
        self.exp = os.path.join(run, "exp").replace("\\", "/")
        self.scenes = os.path.join(run, "scenes").replace("\\", "/")
        self.inputs = os.path.join(run, "in").replace("\\", "/")
        for d in (self.exp, self.scenes, self.inputs):
            os.makedirs(d, exist_ok=True)

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {json.dumps(detail, ensure_ascii=False)[:600]}"
                                                    if detail != "" else ""), flush=True)
        return ok

    def must(self, name, ok, detail: object = ""):
        if not self.check(name, ok, detail):
            raise Stop(name)

    def wait_until(self, test, timeout, poll=0.1):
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

    def leftovers(self):
        found = []
        for sub in ("inbox", "replies", "results"):
            for dirpath, _, files in os.walk(os.path.join(self.root, sub)):
                found += [os.path.relpath(os.path.join(dirpath, f), self.root) for f in files]
        return found

    # ------------------------------------------------------------ the two sides

    def daz(self, op, **fields):
        """What Daz Studio reads itself (item9b_scene.dsa): op state or undo."""
        self.n += 1
        tmp = os.path.join(self.run, f"cmd-{self.n}.tmp")
        with open(tmp, "w", encoding="ascii") as f:
            json.dump(dict(fields, op=op), f)
        os.replace(tmp, os.path.join(self.run, f"cmd-{self.n}.json"))
        path = os.path.join(self.run, f"ack-{self.n}.json")

        def answer():
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):  # not there yet, or still being written
                return None
        got = self.wait_until(answer, 90)
        if not got:
            raise Stop(f"the scene script did not answer cmd-{self.n} ({op})")
        if not got["ok"]:
            raise Stop(f"the scene script failed on cmd-{self.n} ({op}): {got['error']}")
        return got["value"]

    def state(self, nodes=()):
        return self.daz("state", nodes=list(nodes))

    def tool(self, name, args=None, timeout=120):
        """(result, data or {}, text)."""
        assert self.client
        r, seconds = self.client.tool(name, args or {}, timeout=timeout)
        text = text_of(r)
        self.record["calls"].append({"tool": name, "args": dict(args or {}), "error": r["isError"], "seconds": seconds,
                                     "text": text[:400]})
        data = {}
        if not r["isError"]:
            try:
                data = data_of(r)
            except ValueError:
                pass
        return r, data, text

    def refused(self, name, args, words, code="invalid_arguments"):
        r, _, text = self.tool(name, args)
        return r["isError"] and code in text and words in text, text

    def preview(self, name, args) -> tuple[dict[str, Any], Any]:
        """The server's answer to a call that needs confirmation: (data, token)."""
        _, d, text = self.tool(name, args)
        token = d.get("confirm") if d.get("executed") is False else None
        return (d.get("preview") or {} if token else {"error": text}), token

    # ------------------------------------------------------------ the steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the tools of plan item 9b (rule D1)", p and p["tools"] == APP_TOOLS,
                  p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        tools = {t["name"]: t for t in self.client.call("tools/list")["result"]["tools"]}
        marked = {n: (t.get("_meta"), t["annotations"]["destructiveHint"], "confirm" in t["inputSchema"]["properties"])
                  for n, t in tools.items() if n in CONFIRMED or "_meta" in t}
        self.check("export_file, save_scene and delete_nodes are destructive, take confirm and ask Claude Code's "
                   "user each time (rules S9 and S16)",
                   marked == {n: ({"anthropic/requiresUserInteraction": True}, True, True) for n in CONFIRMED},
                   marked)
        s0 = self.state()
        self.record["start"] = {k: s0[k] for k in ("node_count", "file", "needs_save", "environments", "tonemappers",
                                                   "renderer")}
        self.must("Daz starts with NVIDIA Iray", s0["renderer"] == "DzIrayRenderer", self.record["start"])
        self.check("a new scene has no Environment or Tonemapper Options node before its first render (rule D13's "
                   "premise)", s0["environments"] == [] and s0["tonemappers"] == [],
                   {k: s0[k] for k in ("environments", "tonemappers")})
        _, info, text = self.tool("get_app_info")
        self.dirs = [d.replace("\\", "/") for d in (info or {}).get("content_directories") or []]
        self.must("get_app_info lists the content directories (rule S15)", self.dirs, text)

    def environment(self):
        hdr = self.inputs + "/sky dome.hdr"
        write_hdr(hdr)
        open(self.inputs + "/notes.txt", "w").close()
        args = {"mode": "dome_only", "hdri": hdr, "intensity": 2, "rotation_degrees": 45, "draw_dome": False}
        _, d, text = self.tool("set_environment", args)
        s = self.state()
        env = s["environments"]
        e = env[0] if env else {}
        self.record["environment"] = {"result": d or text, "daz": env, "tonemappers": s["tonemappers"]}
        self.must("set_environment makes Environment Options and sets mode, map, intensity, rotation and dome as one "
                  "undo step (rule D13)",
                  d.get("created") is True and len(env) == 1 and e["mode"] == 1 and same_path(e["map"], hdr)
                  and abs(e["intensity"] - 2) < 1e-6 and abs(e["rotation"] - 45) < 1e-6 and e["draw_dome"] is False
                  and s["undo_caption"] == ours("set_environment") and d["after"]["mode"] == "dome_only"
                  and same_path(d["after"]["hdri"], hdr), self.record["environment"])
        tone = s["tonemappers"]
        self.check("set_environment also makes Iray's Tonemapper Options node, in the same step, Tone Mapping on "
                   "(rule D13; without it an export carries no tone mapping)",
                   d.get("tonemapper_created") is True and len(tone) == 1 and tone[0]["Tone Mapping Enable"]
                   and s["undo_caption"] == ours("set_environment"), {"result": d or text, "daz": tone})
        undone = self.daz("undo")
        s = self.state()
        self.check("one undo removes both nodes set_environment made (rule D13)",
                   s["environments"] == [] and s["tonemappers"] == [], {"undo": undone, "environments":
                                                                       s["environments"], "tonemappers": s["tonemappers"]})
        _, d, text = self.tool("set_environment", {"hdri": hdr})
        _, d2, text2 = self.tool("set_environment", {"hdri": ""})
        s = self.state()
        env = s["environments"]
        self.check("set_environment uses the scene's nodes and '' removes the map (rule D13)",
                   d.get("created") is True and d2.get("created") is False and len(env) == 1
                   and d.get("tonemapper_created") is True and d2.get("tonemapper_created") is False
                   and len(s["tonemappers"]) == 1
                   and env[0]["map"] is None and same_path(d2["before"]["hdri"], hdr) and d2["after"]["hdri"] is None,
                   {"first": d or text, "second": d2 or text2, "daz": env, "tonemappers": s["tonemappers"]})
        self.daz("undo")
        env = self.state()["environments"]
        self.check("one undo puts the map back (rule D13)", len(env) == 1 and same_path(env[0]["map"], hdr), env)
        caption = self.state()["undo_caption"]
        wrong = []
        for a, words in (({"hdri": self.inputs + "/no such sky.hdr"}, "no file"),
                         ({"hdri": self.inputs + "/notes.txt"}, "image file"), ({}, "nothing to set")):
            ok, text = self.refused("set_environment", a, words)
            if not ok:
                wrong.append({"args": a, "got": text})
        s = self.state()
        self.check("set_environment refuses a missing or non-image file before Daz Studio sees it, changing nothing "
                   "(rule D13)", not wrong and s["undo_caption"] == caption and same_path(s["environments"][0]["map"], hdr),
                   wrong)
        self.float_colour(s["environments"][0])

    def float_colour(self, env):
        """Environment Tint, a float colour (Iray's DzFloatColorProperty), is read and set as linear 0-1, as Daz
        Studio holds it (rules D3 and D8; plan item 23, defect B)."""
        node, tint, want = f"#{env['id']}", env["tint"], [0.5, 0.25, 0.1]
        _, g, text = self.tool("get_node_details", {"node": node, "properties": "all", "filter": "Environment Tint"})
        rows = [r for r in (g or {}).get("properties", []) if r.get("name") == "Environment Tint"]
        row = rows[0] if rows else {}
        self.check("get_node_details gives Environment Tint as float_color, linear as Daz Studio holds it (rule D3)",
                   tint is not None and row.get("type") == "float_color"
                   and all(abs(a - b) < 1e-4 for a, b in zip(row.get("value") or [], tint)), {"row": row or text,
                                                                                               "daz": tint})
        _, d, text = self.tool("set_properties", {"changes": [{"node": node, "property": "Environment Tint",
                                                                "value": want}]})
        changed = (d or {}).get("changed") or [{}]
        now = self.state()["environments"][0]["tint"]
        self.check("set_properties sets a float colour as linear 0-1, read back by Daz Studio as given (rule D8)",
                   changed[0].get("after") == want and changed[0].get("before") == row.get("value")
                   and all(abs(a - b) < 1e-4 for a, b in zip(now or [], want)), {"result": d or text, "daz": now})
        if d:  # a refused change made no undo step: an undo would take back set_environment's
            self.daz("undo")
        envs = self.state()["environments"]
        back = envs[0]["tint"] if envs else None
        self.check("one undo puts the tint back (rules D6 and D8)",
                   bool(d) and all(abs(a - b) < 1e-6 for a, b in zip(back or [], tint or [None])),
                   {"before": tint, "after": back})
        ok, text = self.refused("set_properties", {"changes": [{"node": node, "property": "Environment Tint",
                                                                 "value": [128, 64, 25]}]}, "linear colour")
        self.check("set_properties refuses 8-bit numbers for a float colour (rule D8)", ok, text)

    def load(self):
        _, d, text = self.tool("load_content", {"path": FIGURE})
        added = d.get("added") or []
        self.must("load_content: Genesis 9 (rule D7)", [a["path"] for a in added] == ["Genesis9"], d or text)
        self.g9 = added[0]["id"]
        _, d, text = self.tool("load_content", {"path": SHIRT, "target": "Genesis9"})
        added = d.get("added") or []
        self.must("load_content: the shirt fitted to it (rule D7)",
                  len(added) == 1 and added[0]["path"].startswith("Genesis9/"), d or text)
        self.shirt, self.shirt_id = added[0]["path"], added[0]["id"]
        self.shirt_names = [self.shirt.split("/")[-1].encode(), added[0]["label"].encode("utf-8")]
        s = self.state(nodes=[self.shirt_id])
        self.must("the shirt is fitted to Genesis9", s["nodes"][str(self.shirt_id)]["fitted_to"] == "Genesis9", s["nodes"])

    def unchanged(self, before, after):
        keys = ("node_count", "selection", "primary", "undo_caption", "needs_save", "file")
        return {k: before[k] for k in keys} == {k: after[k] for k in keys}, {k: (before[k], after[k]) for k in keys}

    def export(self):
        sizes = self.record.setdefault("exports", {})
        before = self.state()
        obj = self.exp + "/g9.obj"
        _, d, text = self.tool("export_file", {"file": obj, "nodes": ["Genesis9"]})
        after = self.state()
        written = [w["file"] for w in d.get("written") or []]
        data = read(obj)
        sizes["obj"] = len(data)
        same, diff = self.unchanged(before, after)
        self.check("export_file writes the figure with its fitted shirt to OBJ and its .mtl (rule D14)",
                   written == ["g9.mtl", "g9.obj"] and len(data) > 1_000_000
                   and any(n in data for n in self.shirt_names) and d["options"].get("SelectedOnly") is True,
                   {"result": d or text, "bytes": len(data)})
        self.check("export_file leaves the selection, the undo list and the scene's saved state as they were "
                   "(rule D14)", same, diff)
        fbx = self.exp + "/g9.fbx"
        _, d, text = self.tool("export_file", {"file": fbx, "nodes": ["Genesis9"]})
        data = read(fbx)
        sizes["fbx"] = len(data)
        same, diff = self.unchanged(before, self.state())
        self.check("export_file writes one FBX with the figure and its fitted shirt (rule D14)",
                   [w["file"] for w in d.get("written") or []] == ["g9.fbx"] and len(data) > 1_000_000
                   and any(n in data for n in self.shirt_names) and same,
                   {"result": d or text, "bytes": len(data), "state": diff})

        # S16: an existing file needs replace, a preview and the token; the files stay as they are until then
        files = [obj, self.exp + "/g9.mtl"]
        start = [stat(f) for f in files]
        args = {"file": obj, "nodes": ["Genesis9"]}
        ok, text = self.refused("export_file", args, "these files exist")
        self.check("export_file refuses to overwrite without replace (rule D14)", ok, text)
        args["replace"] = True
        p, token = self.preview("export_file", args)
        self.check("with replace export_file answers a preview, writing nothing (rules D14 and S16)",
                   token and [w["file"] for w in p["will_overwrite"]] == files and p["nodes"] == ["Genesis9"]
                   and [stat(f) for f in files] == start, p)
        r, _, text = self.tool("export_file", dict(args, confirm=MADE_UP))
        self.check("a made-up token exports nothing (rule S16)", r["isError"] and [stat(f) for f in files] == start,
                   text)
        r, _, text = self.tool("export_file", dict(args, nodes=[self.shirt], confirm=token))
        self.check("a token for other arguments exports nothing (rule S16)",
                   r["isError"] and [stat(f) for f in files] == start, text)
        p, token = self.preview("export_file", args)
        r, d, text = self.tool("export_file", dict(args, confirm=token))
        self.check("confirmed, export_file overwrites both files and says so (rules D14 and S16)",
                   d.get("overwritten") == ["g9.mtl", "g9.obj"] and all(stat(f) != s for f, s in zip(files, start)),
                   d or text)
        p, token = self.preview("export_file", args)
        with open(obj, "ab") as f:
            f.write(b"\n# changed after the preview\n")
        changed = stat(obj)
        r, _, text = self.tool("export_file", dict(args, confirm=token))
        self.check("a file changed after the preview is not overwritten (rule S16)",
                   r["isError"] and "changed since the preview" in text and stat(obj) == changed, text)
        wrong = []
        for a, words in (({"file": self.exp + "/x.obj", "options": {"CollectMaps": True}}, "set by this tool"),
                         ({"file": self.exp + "/x.obj", "options": {"Nope": True}}, "Options of DzObjExporter"),
                         ({"file": self.dirs[0] + "/dbmcp-test.obj"}, "content directory")):
            ok, text = self.refused("export_file", dict(a, nodes=["Genesis9"]), words)
            if not ok:
                wrong.append({"args": a, "got": text})
        self.check("export_file refuses options it sets or does not know, and content directories, writing nothing "
                   "(rule D14)", not wrong and not os.path.exists(self.exp + "/x.obj")
                   and not os.path.exists(self.dirs[0] + "/dbmcp-test.obj"), wrong)

    def save(self):
        file = self.scenes + "/scene one.duf"
        pictures = [file, file + ".png", self.scenes + "/scene one.tip.png"]
        _, d, text = self.tool("save_scene", {"file": file})
        s = self.state()
        self.must("save_scene writes a new file at once, with Daz Studio's two pictures, and it becomes the open file "
                  "(rule D15)", [w["file"] for w in d.get("written") or []] == pictures
                  and all(os.path.exists(f) for f in pictures) and same_path(s["file"], file)
                  and s["needs_save"] is False, {"result": d or text, "daz": (s["file"], s["needs_save"])})
        self.tool("set_properties", {"changes": [{"node": "Genesis9", "property": "XTranslate", "value": 10}]})
        start = [stat(f) for f in pictures]
        p, token = self.preview("save_scene", {})
        s = self.state()
        self.check("saving where it is previews first: the open file, unsaved changes, what is overwritten "
                   "(rules D15 and S16)", token and p["open_file"] is True and p["unsaved_changes"] is True
                   and [w["file"] for w in p["will_overwrite"]] == pictures and [stat(f) for f in pictures] == start
                   and s["needs_save"] is True, p)
        _, d, text = self.tool("save_scene", {"confirm": token})
        s = self.state()
        self.check("confirmed, save_scene overwrites the open file and the scene counts as saved (rule D15)",
                   d.get("overwritten") == pictures and stat(file) != start[0] and s["needs_save"] is False,
                   {"result": d or text, "needs_save": s["needs_save"]})
        p, token = self.preview("save_scene", {})
        with open(file, "ab") as f:
            f.write(b" ")
        changed = stat(file)
        r, _, text = self.tool("save_scene", {"confirm": token})
        self.check("a scene file changed after the preview is not overwritten (rule S16)",
                   r["isError"] and "changed since the preview" in text and stat(file) == changed, text)

    def delete(self):
        before = self.state(nodes=[self.g9, self.shirt_id])
        p, token = self.preview("delete_nodes", {"nodes": ["Genesis9"]})
        rows = [w["path"] for w in p.get("will_delete") or []]
        self.must("delete_nodes previews the figure with its fitted shirt and bones, deleting nothing "
                  "(rules D16 and S16)", token and rows[:1] == ["Genesis9"] and self.shirt in rows
                  and p["bones"] > 50 and "One undo" in p["note"] and self.state()["node_count"] == before["node_count"],
                  p)
        _, d, text = self.tool("delete_nodes", {"nodes": ["Genesis9"], "confirm": token})
        s = self.state(nodes=[self.g9, self.shirt_id])
        gone = d.get("count", 0) + d.get("bones", 0)
        roots = [r["path"] for r in s["roots"]]
        self.check("confirmed, delete_nodes deletes them as one undo step (rule D16)",
                   d.get("deleted") and "Genesis9" not in roots and s["nodes"][str(self.shirt_id)] is None
                   and s["node_count"] == before["node_count"] - gone and not s["fitted"]
                   and s["undo_caption"] == ours("delete_nodes"),
                   {"result": d or text, "nodes": (before["node_count"], s["node_count"], gone), "fitted": s["fitted"]})
        undone = self.daz("undo")
        s = self.state(nodes=[self.g9, self.shirt_id])
        self.record["ids_after_undo"] = s["nodes"]  # whether undo brings back the same element ids
        self.check("one undo brings the figure and everything fitted to it back (rule D16)",
                   s["node_count"] == before["node_count"] and s["roots"] == before["roots"]
                   and s["fitted"] == before["fitted"] and s["fitted"].get(self.shirt) == "Genesis9",
                   {"undo": undone, "before": before["fitted"], "after": s["fitted"]})
        # the scene changed between the preview and the confirmation (saved under another name): nothing is deleted
        p, token = self.preview("delete_nodes", {"nodes": ["Genesis9"]})
        self.tool("save_scene", {"file": self.scenes + "/scene two.duf"})
        r, _, text = self.tool("delete_nodes", {"nodes": ["Genesis9"], "confirm": token})
        s = self.state()
        self.check("after the scene changed the confirmed call deletes nothing (rule S16)",
                   r["isError"] and "changed since the preview" in text and s["node_count"] == before["node_count"],
                   text)
        ok, text = self.refused("delete_nodes", {"nodes": ["Genesis9/hip"]}, "is a bone")
        self.check("delete_nodes refuses a bone (rule D16)", ok, text)

    def main(self):
        try:
            for step in (self.start, self.environment, self.load, self.export, self.save, self.delete):
                step()
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            if self.client:
                self.client.close()
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json),
            # or closing Daz asks whether to save it
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
            for name in os.listdir(self.exp):  # large models written by this check only
                os.remove(os.path.join(self.exp, name))
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(os.path.abspath(sys.argv[1])).main())
