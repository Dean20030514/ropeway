# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 4a acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item4a.py <run folder>

Daz Studio runs tests/daz/item4a_scene.dsa, which answers cmd-<n>.json files with what Daz Studio reads itself (and
undoes on request). This check starts the repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox), uses the
tools of plan item 4a on the user's content library (read only: nothing is written into it) and compares what they
say with what Daz Studio reads, one undo step per change included (rule D6). The run has Daz's prompts on, so the
"new figure or preset?" question is tested for real; that case comes last. Writes check.json into the run folder and
prints one line per check. Exit code 0 = every check passed. Rules: protocol/SPEC.md (named in each check).

Kept only because tests/daz/check_item22.py builds on its Check (plan item 37 ports item 22 next and removes both);
the item 4a acceptance itself is `cargo xtask accept daz 4a` (xtask/src/accept/daz4a.rs).
"""

import base64
import json
import os
import sys
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import tooldefs  # noqa: E402
from mcp_client import Client, data_of, jpeg_size, png_pixels, png_size, text_of  # noqa: E402

APP_TOOLS = sorted(t["name"] for t in tooldefs.tools("daz") if t["_runs"] == "app")  # the presence lists these (D1)
FIGURE = "/People/Genesis 9/Genesis 9.duf"
SHIRT = "/People/Genesis 9/Clothing/Daz Originals/Base Clothing/G9 Base Shirt.duf"


def ours(tool):
    return "DazBlenderMCP " + tool  # rule D6: the undo step of a tool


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
        """What Daz Studio reads itself (item4a_scene.dsa): op state or undo."""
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

    def state(self, props=(), nodes=()):
        return self.daz("state", props=[{"id": i, "property": p} for i, p in props], nodes=list(nodes))

    def tool(self, name, args=None, timeout=90):
        """(result, data or None, text, seconds)."""
        assert self.client
        r, seconds = self.client.tool(name, args or {}, timeout=timeout)
        text = text_of(r)
        self.record["calls"].append({"tool": name, "args": args, "error": r["isError"], "seconds": seconds,
                                     "text": text[:400]})
        data = None
        if not r["isError"]:
            try:
                data = data_of(r)
            except ValueError:
                pass
        return r, data, text, seconds

    def refused(self, name, args, words):
        r, _, text, _ = self.tool(name, args)
        return r["isError"] and "invalid_arguments" in text and words in text, text

    # ------------------------------------------------------------ the steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the tools of plan item 4a (rule D1)", p and p["tools"] == APP_TOOLS,
                  p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        s0 = self.state()
        self.record["start"] = {k: s0[k] for k in ("node_count", "viewport_camera", "max_time", "options",
                                                   "renderer", "settings", "undo_caption")}
        self.settings = s0["settings"]
        self.must("Daz starts with NVIDIA Iray and a view camera", s0["renderer"] == "DzIrayRenderer"
                  and s0["max_time"] is not None and s0["viewport_camera"] and s0["viewport_camera"]["view"],
                  self.record["start"])
        _, info, text, _ = self.tool("get_app_info")
        self.dirs = (info or {}).get("content_directories") or []
        self.must("get_app_info lists the content directories (rule S15)", self.dirs, text)

    def search(self):
        args = {"query": "genesis 9", "kind": "character", "max_results": 100}
        _, d1, text, t1 = self.tool("search_content", args)
        _, d2, _, t2 = self.tool("search_content", args)
        paths = [x["path"] for x in (d1 or {}).get("results", [])]
        self.record["search"] = {"first_s": t1, "again_s": t2, "files_indexed": (d1 or {}).get("files_indexed"),
                                 "first": paths[:5]}
        first = (d1 or {}).get("results") or [{}]
        self.check("search_content finds the base figure first, kind character without its type (rules S15 and "
                   "S20)", paths[:1] == [FIGURE] and first[0].get("kind") == "character" and "type" not in first[0],
                   self.record["search"] if d1 else text)
        self.check("search_content again comes from its index (rule S15)", d2 and t2 < 3 and t2 <= t1 + 0.5,
                   (t1, t2))
        _, d, text, _ = self.tool("search_content", {"query": "genesis 9 characters", "kind": "character",
                                                     "max_results": 50})
        self.characters = [x["path"] for x in (d or {}).get("results", []) if x.get("kind") == "character"]
        _, d, _, _ = self.tool("search_content", {"query": "g9 base shirt", "kind": "wearable"})
        shirts = [x["path"] for x in (d or {}).get("results", [])]
        self.check("search_content by kind: a wearable (rule S15)", SHIRT in shirts, shirts[:5])
        # words match anywhere in the path ("Full 09.duf" has a 9): the folder is named with its slash
        _, d, _, _ = self.tool("search_content", {"query": "genesis 9/expressions", "kind": "pose",
                                                  "max_results": 50})
        self.expressions = [x["path"] for x in (d or {}).get("results", [])
                            if x["path"].startswith("/People/Genesis 9/Expressions/")]
        self.record["picked"] = {"characters": self.characters[:3], "expressions": self.expressions[:3]}
        self.must("the library has a Genesis 9 character preset and expression to try",
                  self.characters and self.expressions, self.record["picked"])

    def load_figure(self):
        before = self.state()
        _, d, text, seconds = self.tool("load_content", {"path": FIGURE})
        after = self.state()
        added = (d or {}).get("added") or []
        self.must("load_content: the figure (rule D7)",
                  d and d["file"] == FIGURE and [a["path"] for a in added] == ["Genesis9"]
                  and d["added_total"] == after["node_count"] - before["node_count"] > 100,
                  {"result": d or text, "seconds": seconds, "nodes": (before["node_count"], after["node_count"])})
        self.g9 = added[0]["id"]
        self.check("the load-dialog settings are put back (rule D7)", after["settings"] == self.settings,
                   (self.settings, after["settings"]))
        cases = [({"path": "C:/Windows/win.ini.duf"}, "content director"),
                 ({"path": "/People/../People/Genesis 9/Genesis 9.duf"}, ".."),
                 ({"path": "/People/Genesis 9/NoSuchFile.duf"}, "no"), ({"path": "/data/x.dsf"}, ".duf")]
        wrong = []
        for args, words in cases:
            ok, text = self.refused("load_content", args, words)
            if not ok:
                wrong.append({"args": args, "got": text})
        same = self.state()["node_count"] == after["node_count"]
        self.check("load_content refuses other files and paths, loading nothing (rule D7)", not wrong and same,
                   wrong)

    def load_shirt(self):
        before = self.state()
        _, d, text, seconds = self.tool("load_content", {"path": SHIRT, "target": "Genesis9"})
        after = self.state()
        added = (d or {}).get("added") or []
        self.must("load_content: a wearable fitted to its target (rule D7)",
                  d and d["target"] == "Genesis9" and len(added) == 1 and added[0]["path"].startswith("Genesis9/")
                  and d["added_total"] == after["node_count"] - before["node_count"] > 0,
                  {"result": d or text, "seconds": seconds})
        self.shirt = added[0]["path"]
        undone = self.daz("undo")
        count = self.state()["node_count"]
        self.check("one undo removes the whole wearable (rule D6)", count == before["node_count"],
                   {"undo": undone, "nodes": (before["node_count"], after["node_count"], count)})
        _, d, text, _ = self.tool("load_content", {"path": SHIRT, "target": "Genesis9"})
        self.must("the wearable loads again", d and d["added"] and d["added"][0]["path"] == self.shirt, d or text)

    def lookup(self):
        # rule D3: clothing fitted to the figure has bones of the same names; "Genesis9/<bone>" is the figure's own
        got = {}
        for spec in ("Genesis9/l_upperarm", "Genesis9/head", "Genesis9/l_forearm"):
            _, d, text, _ = self.tool("get_node_details", {"node": spec, "properties": "none"})
            got[spec] = d["path"] if d else text
        self.check("Genesis9/<bone> is the figure's own bone, not the fitted shirt's (rule D3)",
                   all(str(p).startswith("Genesis9/hip/") and not str(p).startswith(self.shirt) for p in got.values()),
                   got)
        _, d, _, _ = self.tool("get_node_details", {"node": "Genesis9/l_forearm", "properties": "none"})
        self.forearm = d["id"] if d else None

    def expression(self):
        def changed():
            _, d, _, _ = self.tool("get_node_details", {"node": "Genesis9", "properties": "changed",
                                                         "max_properties": 1})
            return d and d.get("properties_matched", len(d.get("properties", [])))  # as many as listed: rule S20
        file = self.expressions[0]
        start = changed()
        before = self.state()
        _, d, text, seconds = self.tool("load_content", {"path": file, "target": "Genesis9"})
        after = self.state()
        now = changed()
        self.check("load_content: an expression applies to its target, adding nothing (rule D7)",
                   d and d["added"] == [] and d["note"] and d["target"] == "Genesis9"
                   and after["node_count"] == before["node_count"] and now and now > (start or 0),
                   {"file": file, "result": d or text, "changed properties": (start, now), "seconds": seconds})
        undone = self.daz("undo")
        self.check("one undo takes the expression back (rule D6)",
                   undone["before"] == ours("load_content") and changed() == start, {"undo": undone})
        self.check("settings put back after applying a preset (rule D7)", after["settings"] == self.settings,
                   after["settings"])

    def properties(self):
        props = [(self.g9, "XTranslate"), (self.forearm, "YRotate")]
        start = [p["value"] for p in self.state(props)["props"]]
        changes = [{"node": "Genesis9", "property": "XTranslate", "value": 10},
                   {"node": "Genesis9/l_forearm", "property": "YRotate", "value": -200}]
        _, d, text, _ = self.tool("set_properties", {"changes": changes})
        s = self.state(props)
        rows = (d or {}).get("changed") or []
        values = [p["value"] for p in s["props"]]
        self.must("set_properties changes both, the second within its limits (rule D8)",
                  len(rows) == 2 and rows[0]["after"] == 10 and rows[1].get("clamped")
                  and rows[1]["after"] == rows[1]["min"] > -200 and values == [10, rows[1]["after"]]
                  and s["undo_caption"] == ours("set_properties"),
                  {"result": d or text, "daz": values, "caption": s["undo_caption"]})
        undone = self.daz("undo")
        back = [p["value"] for p in self.state(props)["props"]]
        self.check("one undo takes both changes back (rule D6)", back == start, {"start": start, "now": back})
        caption = self.state()["undo_caption"]
        bad = [{"node": "Genesis9", "property": "XTranslate", "value": 5},
               {"node": "Genesis9", "property": "NoSuchProperty", "value": 1}]
        ok, text = self.refused("set_properties", {"changes": bad}, "changes[1]")
        s = self.state(props)
        self.check("a bad change leaves every change undone, with no undo step (rule D8)",
                   ok and [p["value"] for p in s["props"]] == start and s["undo_caption"] == caption,
                   {"error": text, "undo": undone})

    def create(self):
        ok, text = self.refused("frame_camera", {"nodes": ["Genesis9"]}, "viewport's own view")
        self.check("frame_camera refuses the viewport's own view camera (rule D9)", ok, text)
        _, d, text, _ = self.tool("create_node", {"kind": "camera", "label": "AI Camera"})
        self.camera = d and d["created"]["id"]
        s = self.state(nodes=[self.camera] if self.camera else [])
        self.must("create_node: a camera (rule D9)",
                  d and d["created"]["path"] == "Camera" and (s["nodes"].get(str(self.camera)) or {}).get("cls")
                  == "DzBasicCamera" and s["undo_caption"] == ours("create_node"), {"result": d or text})
        _, d, text, _ = self.tool("create_node", {"kind": "null", "label": "Pivot"})
        nid = d and d["created"]["id"]
        s = self.state(nodes=[nid] if nid else [])
        made = s["nodes"].get(str(nid)) or {}
        self.check("create_node: a null at the origin (rule D9)",
                   d and made.get("cls") == "DzNode" and made.get("path") == "Null"
                   and all(abs(v) < 1e-6 for v in made.get("position", [1])), {"result": d or text, "daz": made})
        spot = self.spot()
        undone = self.daz("undo")
        s = self.state(nodes=[spot, self.camera])
        self.check("one undo removes the light, the camera stays (rule D6)",
                   s["nodes"][str(spot)] is None and s["nodes"][str(self.camera)], {"undo": undone})
        self.spot()

    def spot(self):
        _, d, text, _ = self.tool("create_node", {"kind": "spot_light", "position": [0, 250, 250],
                                                  "aim_at": "Genesis9"})
        sid = d and d["created"]["id"]
        s = self.state(props=[(sid, "Photometric Mode")] if sid else [])
        self.must("create_node: a photometric spot light aimed at the figure (rule D9)",
                  d and d["created"]["path"] == "Spotlight" and d["photometric"] is True
                  and d["aimed_at"] == "Genesis9" and s["props"][0]["value"] is True, {"result": d or text})
        return sid

    def frame(self):
        before = self.state(nodes=[self.camera])["nodes"][str(self.camera)]["position"]
        _, d, text, _ = self.tool("frame_camera", {"camera": "Camera", "nodes": ["Genesis9"]})
        s = self.state(nodes=[self.camera])
        moved = s["nodes"][str(self.camera)]["position"]
        self.must("frame_camera frames the figure and looks through the camera (rule D9)",
                  d and d["mode"] == "frame" and s["viewport_camera"]["name"] == "Camera" and moved != before
                  and s["undo_caption"] == ours("frame_camera"), {"result": d or text, "daz": s["viewport_camera"]})
        self.daz("undo")
        back = self.state(nodes=[self.camera])["nodes"][str(self.camera)]["position"]
        self.check("one undo puts the camera back (rule D6)", all(abs(a - b) < 1e-3 for a, b in zip(back, before)),
                   {"before": before, "framed": moved, "after undo": back})
        self.tool("frame_camera", {"camera": "Camera", "nodes": ["Genesis9"]})
        ok, text = self.refused("frame_camera", {"camera": "Spotlight", "nodes": ["Genesis9"]}, "mode aim")
        self.check("frame_camera refuses to frame with a light (rule D9)", ok, text)
        _, d, text, _ = self.tool("frame_camera", {"camera": "Spotlight", "nodes": ["Genesis9"], "mode": "aim"})
        s = self.state()
        self.check("frame_camera aims a light, the viewport keeps its camera (rule D9)",
                   d and d["mode"] == "aim" and s["viewport_camera"]["name"] == "Camera", {"result": d or text})

    def render(self):
        keys = ("options", "max_time", "viewport_camera", "undo_caption")
        before = self.state()
        file = os.path.join(self.run, "render-a.png").replace("\\", "/")
        r, d, text, seconds = self.tool("render_image", {"camera": "Camera", "width": 480, "height": 270,
                                                         "max_seconds": 10, "file": file})
        after = self.state()
        image = r["content"][0] if not r["isError"] else {}
        preview = base64.b64decode(image.get("data", ""))
        try:
            with open(file, "rb") as f:
                written = f.read()
        except OSError:
            written = b""
        pixels = png_pixels(written)
        colours = len({c for row in pixels[2] for c in row[::8]}) if pixels else 0
        self.record["render"] = {"result": d or text, "seconds": seconds, "colours": colours}
        self.check("render_image renders the camera to the file, within its time (rule D10)",
                   d and png_size(written) == (480, 270) and jpeg_size(preview) == (480, 270)
                   and image.get("mimeType") == "image/jpeg" and d["max_seconds"] == 10 and d["seconds"] <= 25
                   and seconds < tooldefs.DEFAULT_TIMEOUT_S, self.record["render"])
        self.check("the picture is not one flat colour", colours > 20, colours)
        self.check("render_image leaves the render settings, the viewport and the undo list as they were (rule D10)",
                   {k: before[k] for k in keys} == {k: after[k] for k in keys} and not after["rendering"],
                   {"before": {k: before[k] for k in keys}, "after": {k: after[k] for k in keys}})
        cases = [({"file": file}, "never overwrites"),
                 ({"file": self.dirs[0].replace("\\", "/") + "/dbmcp-test.png"}, "content directory"),
                 ({"camera": "Spotlight"}, "is a light")]
        wrong = []
        for args, words in cases:
            ok, text = self.refused("render_image", dict(args, max_seconds=5), words)
            if not ok:
                wrong.append({"args": args, "got": text})
        self.check("render_image refuses existing files, content directories and lights (rule D10)", not wrong,
                   wrong)

    def character(self):
        # rule D7, with Daz's prompts on: the "new figure or preset?" question must not come up and wait
        file = self.characters[0]
        before = self.state()
        _, d, text, seconds = self.tool("load_content", {"path": file, "target": "Genesis9"}, timeout=120)
        after = self.state()
        # a character may bring add-ons fitted to the figure (Ty: fibre eyebrows, seen live), never a new figure
        added = (d or {}).get("added") or []
        self.check("a character preset with a target is applied to it, no question asked (rule D7)",
                   d and all(a["path"].startswith("Genesis9/") for a in added)
                   and after["node_count"] - before["node_count"] == d["added_total"] - d.get("removed_total", 0)
                   and [r["path"] for r in after["roots"]] == [r["path"] for r in before["roots"]]
                   and after["settings"] == self.settings, {"file": file, "result": d or text, "seconds": seconds})
        _, d, text, seconds = self.tool("load_content", {"path": file}, timeout=120)
        after = self.state()
        added = (d or {}).get("added") or []
        self.check("a character preset without a target loads as a new figure, no question asked (rule D7)",
                   len(added) == 1 and added[0]["kind"] == "figure" and after["settings"] == self.settings,
                   {"result": d or text, "seconds": seconds})

    def main(self):
        try:
            for step in (self.start, self.search, self.load_figure, self.load_shirt, self.lookup, self.expression,
                         self.properties, self.create, self.frame, self.render, self.character):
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
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(os.path.abspath(sys.argv[1])).main())
