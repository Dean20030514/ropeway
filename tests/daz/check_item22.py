# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 22 acceptance, Daz side, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item22.py <run folder>

Daz Studio runs tests/daz/item22_scene.dsa (ops state, undo, search, props, surfaces: what Daz Studio reads itself,
through other calls than the tool script's). This check starts the repository's MCP server on the run's mailbox
(<run>/dbmcp-mailbox), loads Genesis 9 and the G9 Base Shirt fitted to it from the user's content library (read only)
and checks plan item 22's Daz tools against what Daz Studio reads:
  1. find_properties (rule D18): {query: smile} over the default scope gives Daz Studio's own count of the nodes and
     matches, rows as Daz Studio reads them, morph dials as <modifier>/Value; per node every match (hidden ones with
     include_hidden), the same addresses and labels as get_node_details' filter; include_hidden adds what Daz Studio
     counts as hidden; only_changed is empty, then lists exactly the dial set_properties changed, then empty again
     after one undo; a bone (Genesis 9's l_forearm) with {query: bend} gives its Bend rotation; max_results cuts and
     says so.
  2. addresses (rules D8 and D17): two dial addresses into one set_properties call move those two dials (a third
     stays), find_properties reads them back, one undo restores both; "Value" alone is refused by set_properties and
     set_keyframes with an example address; set_keyframes keys both dials in one call, one undo takes both keys back;
     one address named twice is refused.
  3. set_surface (rule D19): the listing of Genesis 9's surfaces in Daz Studio's order with their shaders, Body's
     values as Daz Studio reads them; Glossy Roughness 0.3 and Diffuse Color [1, 0.2, 0.2] on Body, one undo
     restores both; a map from a PNG this check writes into the run folder on Body's Displacement Strength, then
     {map: null}, each one undo step; a missing map file is invalid_arguments with no dialog (the presence never says
     dialog, is not busy after it, the next call works) and nothing changed; an unknown surface or property likewise.
Then the presence is not busy and the mailbox clean. Daz Studios this run did not start are listed (notes). Writes
check.json (checks, notes, record with content_dirs for the driver's content check) into the run folder. Exit code 0
= every check passed.
"""

import json
import os
import re
import struct
import sys
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_item4a as item4a  # noqa: E402  (puts src/ and tests/ on sys.path)
import check_item11 as item11  # noqa: E402
from accept_item19 import daz_pids  # noqa: E402

from mcp_client import Client, data_of, text_of  # noqa: E402

FIGURE_NODE = "Genesis9"
BONE = "Genesis9/l_forearm"
WORD = "smile"
HIDDEN_WORDS = ("smile", "corrective", "jcm", "cbs")  # the first with hidden matches shows include_hidden at work
NUMERIC = ("float", "int", "enum", "bool", "color", "float_color")  # what find_properties searches: ints
PER_NODE = 100  # max_results of exact comparisons: rows of about 200 characters stay under S13's 40,000
DEFAULT_MAX = 50  # find_properties' default max_results
FRAME = 6
SURFACE = "Body"
# Iray Uber on all seven of Genesis 9's surfaces, mappable, no map on the base figure (DazBlenderBridge's
# platform-facts.md, "Daz: displacement maps")
MAP_PROPERTY = "Displacement Strength"
WATCH = [("Body", "Glossy Roughness"), ("Body", "Diffuse Color"), ("Body", MAP_PROPERTY), ("Head", "Glossy Roughness"),
         ("Head", "Diffuse Color")]
ESSENTIAL = {"start", "prepare"}  # a failure there stops the run; in other steps it is recorded and the next runs
TOL = 1e-3


def ours(tool):
    return item4a.ours(tool)  # rule D6: the undo step of a tool


def close(a, b, tol=TOL):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tol


def close3(a, b, tol):
    return isinstance(a, list) and isinstance(b, list) and len(a) == len(b) == 3 \
        and all(close(x, y, tol) for x, y in zip(a, b))


def linear(c255):
    """An 8-bit channel as a linear 0-1 value: gamma 2.2, Daz Studio's own conversion (measured 2026-12-08)."""
    return (c255 / 255) ** 2.2


def colour_of(row):
    """A surface colour as Daz Studio holds it, as linear 0-1 (an 8-bit colour converted with gamma 2.2)."""
    if row.get("color255") is not None:
        return [linear(c) for c in row["color255"]]
    return row.get("value")


def same_path(a, b):
    return bool(a) and bool(b) and os.path.normcase(a.replace("/", "\\")) == os.path.normcase(b.replace("/", "\\"))


def same_read(a, b, tol=1e-6):
    """Two of Daz Studio's reads of one surface property are the same: found, value, colour and map."""
    if a.get("found") != b.get("found") or a.get("color255") != b.get("color255"):
        return False
    if (a.get("map") is None) != (b.get("map") is None) or (a.get("map") and not same_path(a["map"], b["map"])):
        return False
    va, vb = a.get("value"), b.get("value")
    if isinstance(va, list) or isinstance(vb, list):
        return close3(va, vb, tol)
    return va == vb or close(va, vb, tol)


def write_png(path, size=8):
    """A small RGB PNG made with the standard library: the map set_surface sets."""
    rows = b"".join(b"\x00" + bytes(c for x in range(size)
                                    for c in (x * 255 // (size - 1), y * 255 // (size - 1), 128))
                    for y in range(size))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def row_differences(row, daz):
    """How a find_properties row differs from Daz Studio's own read of that property (item22_scene.dsa search)."""
    if daz is None:
        return ["not among Daz Studio's own matches"]
    out = []
    for k in ("label", "type"):
        if row.get(k) != daz[k]:
            out.append(f"{k} {row.get(k)!r} vs {daz[k]!r}")
    if bool(row.get("hidden")) != bool(daz["hidden"]):
        out.append(f"hidden {row.get('hidden')} vs {daz['hidden']}")
    if daz["type"] in ("float", "int"):
        for k in ("value", "default"):
            if not close(row.get(k), daz[k]):
                out.append(f"{k} {row.get(k)} vs {daz[k]}")
    return out


def unlean(row):
    """A property row with what rule S20 leaves out put back: the type float, the default equal to the value."""
    row.setdefault("type", "float")
    if "value" in row:
        row.setdefault("default", row["value"])
    return row


def address_of(row):
    """A get_node_details row's address, as find_properties gives it (rule D8)."""
    return f"{row['owner']}/{row['name']}" if row.get("owner") else row.get("name")


def target(row, want):
    """A value to set a dial to: `want` within its limits, away from its value now."""
    lo, hi = row.get("min"), row.get("max")
    v = want if lo is None or hi is None else min(hi, max(lo, want))
    if abs(v - (row.get("value") or 0)) < 0.05:
        v = (lo + hi) / 2 if lo is not None and hi is not None else (row.get("value") or 0) + want
    return round(v, 4)


class Check(item11.Check):
    def __init__(self, run):
        super().__init__(run)
        self.notes = []
        self.inputs = os.path.join(run, "in").replace("\\", "/")
        os.makedirs(self.inputs, exist_ok=True)
        self.png = self.inputs + "/map22.png"
        self.missing = self.inputs + "/no such map.png"
        self.dazes = sorted(daz_pids() - {self.pid})
        self.g9 = self.arm = None
        self.dials = []
        self.full = None  # the default-scope find_properties {query: smile}

    def note(self, text):
        """What this run saw but did not cause (other sessions' Daz Studios): listed, never a failure."""
        self.notes.append(text)
        print("note " + text, flush=True)

    # ------------------------------------------------------------ helpers

    def tool(self, name, args=None, timeout=90):
        """As item4a's, with find_properties' and get_node_details' data as the checks below read it: the rows
        grouped by node (rule S20) one list again, each with its node, and what S20 leaves out put back."""
        r, data, text, seconds = super().tool(name, args, timeout)
        if isinstance(data, dict) and name == "find_properties":
            data["results"] = [unlean(dict(row, node=g.get("node"))) for g in data.get("results", [])
                               for row in g.get("properties", [])]
            data.setdefault("truncated", False)
        elif isinstance(data, dict) and name == "get_node_details" and "properties" in data:
            data["properties"] = [unlean(p) for p in data["properties"]]
            data["properties_shown"] = len(data["properties"])
            data.setdefault("properties_matched", data["properties_shown"])
        return r, data, text, seconds

    def find(self, args, what):
        """find_properties' data; a call that gives no results list stops the step."""
        _, d, text, _ = self.tool("find_properties", args)
        self.must(f"find_properties answers {what}", isinstance(d, dict) and isinstance(d.get("results"), list),
                  {"args": args, "got": text[:400]})
        assert d is not None
        return d

    def search(self, words, hidden, ids=None):
        """Daz Studio's own matches (item22_scene.dsa search), with the rows by "<path> <address>"."""
        fields = {"words": list(words), "hidden": hidden}
        if ids is not None:
            fields["ids"] = list(ids)
        got = self.daz("search", **fields)
        got["by"] = {f"{r['path']} {r['address']}": r for r in got["rows"]}
        got["paths"] = {r["id"]: r["path"] for r in got["rows"]}
        got["paths"].update({i: p for i, p in got["scope"]})
        return got

    def key(self, row, paths):
        """'<node path> <address>' of a find_properties row ('#<id>' given for a path two nodes share)."""
        node = str(row.get("node", ""))
        if node.startswith("#") and node[1:].isdigit():
            node = paths.get(int(node[1:]), node)
        return f"{node} {row.get('property')}"

    def props(self, rows):
        """Daz Studio's read of these dials of Genesis 9 (item22_scene.dsa props)."""
        return self.daz("props", items=[{"id": self.g9, "address": r["property"]} for r in rows])

    def load(self, args):
        """(load_content's data or None, its text); a slow load is followed through wait_for_job (rule S17)."""
        r = self.follow(self.tool("load_content", args, timeout=120)[0])
        text = text_of(r)
        try:
            return (None if r["isError"] else data_of(r)), text
        except ValueError:
            return None, text

    def undo(self, tool):
        """One undo of `tool`'s step (rule D6); none when the last step is another's (a failed call made none), so a
        failure never undoes the loads."""
        caption = self.daz("state")["undo_caption"]
        if caption != ours(tool):
            return {"before": caption, "after": caption, "skipped": True}
        return self.daz("undo")

    def reads(self):
        """({"<surface>/<property>": Daz Studio's read} of WATCH, the whole answer)."""
        got = self.daz("surfaces", id=self.g9, read=[{"surface": s, "property": p} for s, p in WATCH])
        return {f"{r['surface']}/{r['property']}": r for r in got["read"]}, got

    def watch_presence(self, stop, seen):
        """Each change of the presence's busy state: (seconds, busy, busy_reason kind, title)."""
        last = None
        t0 = time.monotonic()
        while not stop.is_set():
            p = self.presence()
            if p:
                reason = p.get("busy_reason") or {}
                now = [p.get("busy"), reason.get("kind"), reason.get("title")]
                if now != last:
                    seen.append([round(time.monotonic() - t0, 2)] + now)
                    last = now
            time.sleep(0.05)

    # ------------------------------------------------------------ steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the catalog's app tools, find_properties and set_surface among them: the plan item "
                  "22 build is installed (rule D1)",
                  p and p["tools"] == item4a.APP_TOOLS and {"find_properties", "set_surface"} <= set(p["tools"]),
                  p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        names = [t["name"] for t in self.client.call("tools/list")["result"]["tools"]]
        self.check("tools/list offers find_properties and set_surface (rule S9)",
                   "find_properties" in names and "set_surface" in names, names)
        _, info, text, _ = self.tool("get_app_info")
        self.record["content_dirs"] = (info or {}).get("content_directories") or []
        self.must("get_app_info lists the content directories (rule S15; the driver checks nothing was written there)",
                  self.record["content_dirs"], text[:300])
        self.record["start"] = self.daz("state")
        self.record["other_dazes_at_start"] = self.dazes

    def prepare(self):
        d, text = self.load({"path": item4a.FIGURE})
        added = (d or {}).get("added") or []
        self.must("load_content: Genesis 9 (rule D7)", [a.get("path") for a in added] == [FIGURE_NODE],
                  d or text[:400])
        self.g9 = added[0]["id"]
        d, text = self.load({"path": item4a.SHIRT, "target": FIGURE_NODE})
        added = (d or {}).get("added") or []
        self.must("load_content: the G9 Base Shirt fitted to Genesis 9 (rule D7)",
                  len(added) == 1 and str(added[0].get("path", "")).startswith(FIGURE_NODE + "/"), d or text[:400])
        self.record["shirt"] = added[0]
        _, arm, text, _ = self.tool("get_node_details", {"node": BONE, "properties": "none"})
        self.must("the figure's own l_forearm is found (rule D3)", arm and arm.get("kind") == "bone", arm or text[:300])
        self.arm = arm
        self.record["loaded"] = self.daz("state")

    def find_scope(self):
        """1: the default scope, per node, and the dials the later steps use."""
        scene = self.search([WORD], False)
        self.record["daz_smile"] = {"count": scene["count"], "nodes": scene["nodes"],
                                    "scope": scene["scope"], "addresses": sorted(scene["by"])[:300]}
        d = self.find({"query": WORD}, "{query: smile}")
        self.full = d
        rows = d["results"]
        wrong = {self.key(r, scene["paths"]): x for r in rows
                 if (x := row_differences(r, scene["by"].get(self.key(r, scene["paths"]))))}
        self.record["find_default"] = {k: d.get(k) for k in ("found", "searched", "truncated", "note")}
        self.check("find_properties {query: smile}: searched and found are Daz Studio's own count of the figures with "
                   "what is fitted or parented to them (bones left out) and of their visible number properties with "
                   "the word; the rows (at most 50, truncated said) are those properties as Daz Studio reads them: "
                   "label, type, value, default, hidden (rule D18)",
                   d.get("searched") == scene["nodes"] and d.get("found") == scene["count"] > 0
                   and d["found"] >= len(rows) == min(DEFAULT_MAX, d["found"])
                   and d.get("truncated") == (d["found"] > DEFAULT_MAX) and not wrong,
                   {"tool": self.record["find_default"], "daz": {"nodes": scene["nodes"], "count": scene["count"]},
                    "rows": len(rows), "differ": dict(list(wrong.items())[:10])})
        visible = self.per_node(scene, False)
        hidden = self.per_node(self.search([WORD], True), True)
        # a node's own properties come first: 50 rows cut before Genesis 9's modifiers have none, its own list has
        dials = [r["property"] for r in rows + visible if str(r.get("property", "")).endswith("/Value")]
        self.check("the results include morph dials, addressed <modifier>/Value (the 50 rows, or Genesis 9's own "
                   "visible list when they were cut before its modifiers) (rule D18)", dials,
                   {"dials": dials[:10], "properties": [r.get("property") for r in rows[:10]]})
        candidates = [r for r in visible + hidden if str(r.get("property", "")).endswith("/Value")
                      and r.get("type") == "float" and not r.get("locked") and not r.get("alias")]
        seen = set()
        for r in candidates:
            if r["property"] not in seen and len(self.dials) < 3:
                seen.add(r["property"])
                self.dials.append(dict(r, set=target(r, 0.5 if not self.dials else 0.3)))
        self.record["dials"] = self.dials
        self.must("Genesis 9 has two unlocked smile morph dials to change (visible ones first)", len(self.dials) >= 2,
                  [r.get("property") for r in candidates[:10]])

    def per_node(self, scene, hidden):
        """find_properties on each node with matches against Daz Studio's own matches there; Genesis 9's rows."""
        mine, wrong, looked = [], {}, {}
        for nid, path in scene["scope"]:
            want = sorted(r["address"] for r in scene["rows"] if r["path"] == path)
            if not want:
                continue
            args = {"query": WORD, "node": f"#{nid}", "max_results": PER_NODE}
            if hidden:
                args["include_hidden"] = True
            _, d, text, _ = self.tool("find_properties", args)
            if not d:
                wrong[path] = text[:300]
                continue
            got = sorted(str(r.get("property")) for r in d["results"])
            differ = {r.get("property"): x for r in d["results"]
                      if (x := row_differences(r, scene["by"].get(f"{path} {r.get('property')}")))}
            exact = len(want) <= PER_NODE
            looked[path] = {"daz": len(want), "found": d.get("found"), "shown": len(got)}
            if not (d.get("searched") == 1 and d.get("found") == len(want)
                    and all(r.get("node") == path for r in d["results"])
                    and (got == want if exact else set(got) <= set(want)) and not differ):
                wrong[path] = {"missing": sorted(set(want) - set(got))[:10], "extra": sorted(set(got) - set(want))[:10],
                               "found": d.get("found"), "daz": len(want), "differ": dict(list(differ.items())[:5])}
            if path == FIGURE_NODE:
                mine = d["results"]
        what = "with include_hidden, the hidden ones flagged" if hidden else "visible ones"
        self.record[f"per_node_{'hidden' if hidden else 'visible'}"] = looked
        self.check(f"find_properties with node, on each node with matches ({what}): exactly the properties Daz Studio "
                   f"finds there (all of them up to {PER_NODE}), as it reads them (rule D18)", looked and not wrong,
                   {"nodes": looked, "wrong": wrong})
        return mine

    def find_details(self):
        """1: the same addresses and labels as get_node_details' filter on the figure."""
        _, g, text, _ = self.tool("get_node_details", {"node": FIGURE_NODE, "properties": "all", "filter": WORD,
                                                       "max_properties": 150})
        rows = [r for r in (g or {}).get("properties", []) if r.get("type") in NUMERIC]
        whole = bool(g) and g.get("properties_shown") == g.get("properties_matched")
        f = self.find({"query": WORD, "node": FIGURE_NODE, "max_results": PER_NODE}, "on the figure")
        fh = self.find({"query": WORD, "node": FIGURE_NODE, "include_hidden": True, "max_results": PER_NODE},
                       "on the figure with include_hidden")
        # both walk the node's own properties, then its modifiers', with the same words: the same order. A list cut
        # by its limit is a prefix of the whole, so lists are compared up to the shorter one, and whole when neither
        # was cut.
        pairs = {"visible addresses": ([address_of(r) for r in rows if not r.get("hidden")],
                                       [r.get("property") for r in f["results"]], f["truncated"]),
                 "visible labels": ([r.get("label") for r in rows if not r.get("hidden")],
                                    [r.get("label") for r in f["results"]], f["truncated"]),
                 "every address": ([address_of(r) for r in rows], [r.get("property") for r in fh["results"]],
                                   fh["truncated"])}
        wrong = {}
        for name, (details, found, cut) in pairs.items():
            n = min(len(details), len(found))
            if details[:n] != found[:n] or (whole and not cut and len(details) != len(found)) or not found:
                wrong[name] = {"details": details[:12], "find_properties": found[:12],
                               "lengths": [len(details), len(found)]}
        self.record["find_vs_details"] = {"matched": (g or {}).get("properties_matched"),
                                          "shown": (g or {}).get("properties_shown"), "numeric": len(rows),
                                          "found": [f.get("found"), fh.get("found")], "whole": whole}
        self.check("on Genesis 9, find_properties gives the same number properties in the same order (addresses and "
                   "labels) as get_node_details with filter smile, the hidden ones only with include_hidden "
                   "(rules D3 and D18)", g and not wrong,
                   {"counts": self.record["find_vs_details"], "wrong": wrong} if g else text[:300])

    def hidden_words(self):
        """1: include_hidden adds what Daz Studio counts as hidden."""
        tried = []
        shown = False
        for word in HIDDEN_WORDS:
            visible = self.daz("search", words=[word], hidden=False, count_only=True)["count"]
            every = self.daz("search", words=[word], hidden=True, count_only=True)["count"]
            _, dv, _, _ = self.tool("find_properties", {"query": word, "max_results": 1})
            _, dh, _, _ = self.tool("find_properties", {"query": word, "include_hidden": True, "max_results": 1})
            tried.append({"query": word, "daz": [visible, every], "tool": [(dv or {}).get("found"),
                                                                          (dh or {}).get("found")]})
            if tried[-1]["daz"] != tried[-1]["tool"]:
                break
            if every > visible:
                shown = True
                break
        self.record["hidden_words"] = tried
        self.check("include_hidden adds the hidden properties Daz Studio counts: found without and with it is Daz "
                   f"Studio's own count (the first of {', '.join(HIDDEN_WORDS)} that has hidden matches) (rule D18)",
                   shown and all(t["daz"] == t["tool"] for t in tried), tried)

    def bone(self):
        """1: node = a bone."""
        scene = self.search(["bend"], False, ids=[self.arm["id"]])
        d = self.find({"query": "bend", "node": BONE}, "on l_forearm")
        rows = d["results"]
        keys = sorted(self.key(r, scene["paths"]) for r in rows)
        wrong = {self.key(r, scene["paths"]): x for r in rows
                 if (x := row_differences(r, scene["by"].get(self.key(r, scene["paths"]))))}
        bend = [r for r in rows if str(r.get("label", "")).lower() == "bend"
                and r.get("property") in ("XRotate", "YRotate", "ZRotate")]
        self.record["bone"] = {"result": d, "daz": scene["rows"]}
        self.check("find_properties {query: bend, node: Genesis9/l_forearm}: that bone only, its Bend rotation among "
                   "the rows, with its limits; the same properties Daz Studio finds on it (rule D18)",
                   d.get("searched") == 1 and bend and all(r.get("node") == self.arm["path"] for r in rows)
                   and keys == sorted(scene["by"]) and not wrong
                   and "min" in bend[0] and "max" in bend[0],
                   {"rows": [{k: r.get(k) for k in ("node", "property", "label", "value", "min", "max")} for r in rows],
                    "daz": sorted(scene["by"]), "differ": wrong})

    def cut(self):
        """1: max_results."""
        full = self.full or {}
        d = self.find({"query": WORD, "max_results": 2}, "with max_results 2")
        self.check("max_results 2 gives the first two rows, found the whole count, truncated true and a note saying "
                   "so (rule D18)",
                   len(d["results"]) == 2 and d.get("found") == full.get("found") and d.get("truncated") is True
                   and f"showing 2 of {full.get('found')}" in str(d.get("note"))
                   and d["results"] == (full.get("results") or [])[:2],
                   {k: d.get(k) for k in ("found", "truncated", "note")})

    def only_changed(self):
        """1: only_changed before and after set_properties of one dial, and after its undo."""
        a = self.dials[0]
        d = self.find({"query": WORD, "only_changed": True}, "with only_changed on the figure just loaded")
        self.check("only_changed: nothing changed yet on a figure just loaded (rule D18)",
                   d.get("found") == 0 and d["results"] == [], {k: d.get(k) for k in ("found", "results", "note")})
        _, s, text, _ = self.tool("set_properties", {"changes": [{"node": FIGURE_NODE, "property": a["property"],
                                                                  "value": a["set"]}]})
        _, d, text2, _ = self.tool("find_properties", {"query": WORD, "only_changed": True})  # no must: undo below
        d = d or {"error": text2[:300]}
        rows = d.get("results") or []
        mine = [r for r in rows if r.get("node") == FIGURE_NODE and r.get("property") == a["property"]]
        # a figure property aliasing the dial reads its value; a fitted item's auto-follow morph of the same name
        # follows it: allowed, recorded
        others = [r for r in rows if r not in mine]
        allowed = [r for r in others if (r.get("node") == FIGURE_NODE and r.get("alias"))
                   or (r.get("node") != FIGURE_NODE and r.get("property") == a["property"])]
        self.record["only_changed"] = {"set": s or text[:300], "rows": rows}
        self.check("only_changed after set_properties of one dial lists exactly that dial with its new value (aliases "
                   "of it and fitted items' morphs following it allowed, recorded) (rule D18)",
                   s and len(mine) == 1 and close(mine[0].get("raw", mine[0].get("value")), a["set"])
                   and len(allowed) == len(others) and d.get("found") == len(rows),
                   {"dial": a["property"], "set": a["set"], "error": d.get("error"),
                    "rows": [{k: r.get(k) for k in ("node", "property", "value", "raw", "alias")} for r in rows]})
        undone = self.undo("set_properties")
        d = self.find({"query": WORD, "only_changed": True}, "with only_changed after the undo")
        self.check("after one undo of that set_properties, only_changed is empty again (rules D6 and D18)",
                   undone["before"] == ours("set_properties") and d.get("found") == 0,
                   {"undo": undone, "found": d.get("found"), "rows": d["results"][:5]})

    def round_trip(self):
        """2: two addresses from find_properties into one set_properties call."""
        a, b = self.dials[0], self.dials[1]
        watched = self.dials[:3]
        before = self.props(watched)
        changes = [{"node": FIGURE_NODE, "property": x["property"], "value": x["set"]} for x in (a, b)]
        _, d, text, _ = self.tool("set_properties", {"changes": changes})
        after = self.props(watched)
        rows = (d or {}).get("changed") or []
        b0, a0 = before["rows"], after["rows"]
        third = len(watched) < 3 or close(a0[2]["raw"], b0[2]["raw"], 1e-6)
        self.record["round_trip"] = {"result": d or text[:400], "before": b0, "after": a0}
        # check, not must: the undo below runs either way
        self.check("set_properties takes two <modifier>/Value addresses from find_properties in one call: the result "
                   "names both, Daz Studio reads the new values on exactly those dials, a third dial stays, one undo "
                   "step (rule D8)",
                   [r.get("property") for r in rows] == [a["property"], b["property"]]
                   and all(r["found"] for r in a0) and close(a0[0]["raw"], a["set"]) and close(a0[1]["raw"], b["set"])
                   and close(rows[0].get("raw", rows[0].get("after")), a["set"])
                   and close(rows[1].get("raw", rows[1].get("after")), b["set"]) and third
                   and after["undo_caption"] == ours("set_properties"),
                   {"result": rows or text[:300], "daz": [[r["address"], r["how"], r["raw"]] for r in a0],
                    "before": [r["raw"] for r in b0], "caption": after["undo_caption"]})
        _, f, text, _ = self.tool("find_properties", {"query": WORD, "node": FIGURE_NODE, "only_changed": True})
        got = {r.get("property"): r.get("raw", r.get("value")) for r in (f or {}).get("results", [])}
        self.check("find_properties reads both back: only_changed on the figure lists them with the values set "
                   "(rule D18)", close(got.get(a["property"]), a["set"]) and close(got.get(b["property"]), b["set"]),
                   got or text[:300])
        undone = self.undo("set_properties")
        back = self.props(watched)
        self.check("one undo puts both dials back (rule D6)",
                   undone["before"] == ours("set_properties")
                   and all(close(x["raw"], y["raw"], 1e-6) for x, y in zip(back["rows"], b0))
                   and back["undo_caption"] == before["undo_caption"],
                   {"undo": undone, "now": [r["raw"] for r in back["rows"]], "before": [r["raw"] for r in b0]})

    def refuse_value(self):
        """2: "Value" alone names 1208 dials of Genesis 9."""
        a, b = self.dials[0], self.dials[1]
        before = self.props([a, b])
        ok1, t1 = self.refused("set_properties", {"changes": [{"node": FIGURE_NODE, "property": "Value",
                                                               "value": a["set"]}]}, 'match "Value"')
        ok2, t2 = self.refused("set_keyframes", {"keys": [{"node": FIGURE_NODE, "property": "Value", "frames": [FRAME],
                                                           "values": [a["set"]]}]}, 'match "Value"')
        example = re.search(r'e\.g\. "([^"]+/Value)"', t1)
        found = self.daz("props", items=[{"id": self.g9, "address": example.group(1)}])["rows"][0] if example \
            else {"found": False}
        after = self.props([a, b])
        self.check("'Value' alone is invalid_arguments for set_properties and set_keyframes, naming how to address a "
                   "dial with an example address Daz Studio has; nothing changes, no undo step (rules D8 and D17)",
                   ok1 and ok2 and "<modifier>/<name>" in t1 and "find_properties" in t1 and found["found"]
                   and [r["raw"] for r in after["rows"]] == [r["raw"] for r in before["rows"]]
                   and after["undo_caption"] == before["undo_caption"],
                   {"set_properties": t1[:400], "set_keyframes": t2[:400], "example": found})

    def keyframes(self):
        """2: set_keyframes on two dials, both named Value: two properties."""
        a, b = self.dials[0], self.dials[1]
        before = self.props([a, b])
        step = before["step"]
        keys = [{"node": FIGURE_NODE, "property": x["property"], "frames": [FRAME], "values": [x["set"]]}
                for x in (a, b)]
        _, d, text, _ = self.tool("set_keyframes", {"keys": keys})
        after = self.props([a, b])
        rows = (d or {}).get("keys") or []
        want = [[[0, r["raw"]], [FRAME * step, x["set"]]] for r, x in zip(before["rows"], (a, b))]
        got = [r["keys"] for r in after["rows"]]
        keyed = all(len(g) == 2 and [k[0] for k in g] == [w[0][0], w[1][0]]
                    and close(g[0][1], w[0][1]) and close(g[1][1], w[1][1]) for g, w in zip(got, want))
        self.record["keyframes"] = {"result": d or text[:400], "daz": got, "want": want}
        self.check("set_keyframes keys two dials both named Value in one call (two properties, not the same one): "
                   "each gets a key at frame 6 and keeps its old value as a key at 0, as Daz Studio reads; one undo "
                   "step (rule D17)",
                   [r.get("property") for r in rows] == [a["property"], b["property"]]
                   and all(r.get("keys") == 2 and r.get("frames") == [0, FRAME] for r in rows) and keyed
                   and after["undo_caption"] == ours("set_keyframes"),
                   {"result": rows or text[:300], "daz": got, "want": want, "caption": after["undo_caption"]})
        undone = self.undo("set_keyframes")
        back = self.props([a, b])
        self.check("one undo takes both dials' keys back (rule D6)",
                   undone["before"] == ours("set_keyframes")
                   and [len(r["keys"]) for r in back["rows"]] == [len(r["keys"]) for r in before["rows"]]
                   and all(close(x["raw"], y["raw"], 1e-6) for x, y in zip(back["rows"], before["rows"])),
                   {"undo": undone, "keys": [r["keys"] for r in back["rows"]]})
        twice = [keys[0], dict(keys[0], frames=[FRAME + 6])]
        ok, text = self.refused("set_keyframes", {"keys": twice}, "keys[1]: the same property as keys[0]")
        now = self.props([a, b])
        self.check("one address named twice is refused, changing nothing (rule D17; the negative control of the "
                   "two-dial call)",
                   ok and [r["keys"] for r in now["rows"]] == [r["keys"] for r in back["rows"]]
                   and now["undo_caption"] == back["undo_caption"], text[:400])

    def surface_list(self):
        """3: listing."""
        r, s0 = self.reads()
        names = [m["name"] for m in s0["surfaces"]]
        self.record["surfaces_daz"] = s0["surfaces"]
        self.record["surface_start"] = r
        self.must("Genesis 9 has Body and Head with Glossy Roughness and Diffuse Color, and Body a mappable "
                  f"{MAP_PROPERTY} without a map (the premise of the checks below)",
                  "Body" in names and "Head" in names and all(x["found"] for x in r.values())
                  and r[f"Body/{MAP_PROPERTY}"]["mappable"] and r[f"Body/{MAP_PROPERTY}"]["map"] is None,
                  {"surfaces": names, "read": r})
        _, d, text, _ = self.tool("set_surface", {"node": FIGURE_NODE})
        listed = (d or {}).get("surfaces") or []
        cut = [x["name"] for x in listed if "properties_total" in x]
        after = self.daz("state")
        self.record["surface_listing"] = {"surfaces": [{k: x.get(k) for k in ("name", "label", "shader", "hidden",
                                                                               "properties_total")} for x in listed],
                                          "note": (d or {}).get("note")}
        self.check("set_surface without properties lists every surface in Daz Studio's order with its shader "
                   "(getMaterialName), the first with its properties, later ones counted when the listing is long "
                   "(said in a note); no undo step (rule D19)",
                   [x.get("name") for x in listed] == names
                   and [x.get("shader") for x in listed] == [m["shader"] for m in s0["surfaces"]]
                   and all("properties" in x or "properties_total" in x for x in listed)
                   and listed and listed[0].get("properties") and bool(cut) == bool((d or {}).get("note"))
                   and after["undo_caption"] == s0["undo_caption"],
                   self.record["surface_listing"] if d else text[:400])
        shaders = {m["name"]: m["shader"] for m in s0["surfaces"]}
        self.check("Genesis 9's Body and Head are Iray Uber surfaces (DazBlenderBridge's platform-facts)",
                   shaders.get("Body") == shaders.get("Head") == "Iray Uber", shaders)
        _, d, text, _ = self.tool("set_surface", {"node": FIGURE_NODE, "surfaces": [SURFACE]})
        body = (d or {}).get("surfaces") or []
        rows = {p.get("name"): p for p in (body[0].get("properties") or [])} if body else {}
        gr, dc, ds = rows.get("Glossy Roughness", {}), rows.get("Diffuse Color", {}), rows.get(MAP_PROPERTY, {})
        self.check("set_surface lists Body alone, with Glossy Roughness, Diffuse Color (linear 0-1) and "
                   f"{MAP_PROPERTY} (no map) as Daz Studio reads them (rule D19)",
                   [x.get("name") for x in body] == [SURFACE]
                   and close(gr.get("value"), r["Body/Glossy Roughness"]["value"])
                   and close3(dc.get("value"), colour_of(r["Body/Diffuse Color"]), TOL)
                   and close(ds.get("value"), r[f"Body/{MAP_PROPERTY}"]["value"]) and "map" not in ds,
                   {"tool": {"Glossy Roughness": gr, "Diffuse Color": dc, MAP_PROPERTY: ds},
                    "daz": {k: r[k] for k in ("Body/Glossy Roughness", "Body/Diffuse Color", f"Body/{MAP_PROPERTY}")}}
                   if body else text[:400])

    def surface_change(self):
        """3: a number and a colour on Body, one undo step."""
        before, s0 = self.reads()
        props = {"Glossy Roughness": 0.3, "Diffuse Color": [1, 0.2, 0.2]}
        _, d, text, _ = self.tool("set_surface", {"node": FIGURE_NODE, "surfaces": [SURFACE], "properties": props})
        after, s1 = self.reads()
        rows = {x.get("property"): x for x in (d or {}).get("changed") or []}
        gr, dc = rows.get("Glossy Roughness", {}), rows.get("Diffuse Color", {})
        self.record["surface_change"] = {"result": d or text[:400], "before": before, "after": after}
        self.check("set_surface on Body: Glossy Roughness 0.3 and Diffuse Color [1, 0.2, 0.2] (linear) as Daz Studio "
                   "reads them, before and after in the result, Head untouched, one undo step (rules D6 and D19)",
                   d and d.get("undo") == ours("set_surface") and {x.get("surface") for x in rows.values()} == {SURFACE}
                   and close(after["Body/Glossy Roughness"]["value"], 0.3, 1e-4)
                   and close3(colour_of(after["Body/Diffuse Color"]), [1, 0.2, 0.2], 0.01)
                   and close(gr.get("before"), before["Body/Glossy Roughness"]["value"])
                   and close(gr.get("after"), 0.3, 1e-4)
                   and close3(dc.get("before"), colour_of(before["Body/Diffuse Color"]), TOL)
                   and close3(dc.get("after"), [1, 0.2, 0.2], 0.01)
                   and same_read(after["Head/Glossy Roughness"], before["Head/Glossy Roughness"])
                   and same_read(after["Head/Diffuse Color"], before["Head/Diffuse Color"])
                   and s1["undo_caption"] == ours("set_surface"),
                   {"result": list(rows.values()) or text[:300],
                    "daz_after": {k: after[k] for k in ("Body/Glossy Roughness", "Body/Diffuse Color")},
                    "caption": s1["undo_caption"]})
        undone = self.undo("set_surface")
        back, s2 = self.reads()
        self.check("one undo puts both back (rule D6)",
                   undone["before"] == ours("set_surface") and all(same_read(back[k], before[k]) for k in before)
                   and s2["undo_caption"] == s0["undo_caption"],
                   {"undo": undone, "differ": [k for k in before if not same_read(back[k], before[k])]})

    def surface_map(self):
        """3: a map from a file, then {map: null}, each one undo step."""
        write_png(self.png)
        key = f"Body/{MAP_PROPERTY}"
        before, s0 = self.reads()
        _, d1, t1, _ = self.tool("set_surface", {"node": FIGURE_NODE, "surfaces": [SURFACE],
                                                 "properties": {MAP_PROPERTY: {"map": self.png}}})
        mid, s1 = self.reads()
        row1 = ((d1 or {}).get("changed") or [{}])[0]
        self.check(f"set_surface sets a map from a PNG in the run folder on Body's {MAP_PROPERTY}: map_before null, "
                   "map_after the file, as Daz Studio reads it; one undo step (rule D19)",
                   row1.get("map_before") is None and same_path(row1.get("map_after"), self.png)
                   and same_path(mid[key]["map"], self.png) and s1["undo_caption"] == ours("set_surface")
                   and same_read(mid["Body/Glossy Roughness"], before["Body/Glossy Roughness"]),
                   {"result": row1 or t1[:300], "daz": mid[key], "caption": s1["undo_caption"]})
        _, d2, t2, _ = self.tool("set_surface", {"node": FIGURE_NODE, "surfaces": [SURFACE],
                                                 "properties": {MAP_PROPERTY: {"map": None}}})
        end, s2 = self.reads()
        row2 = ((d2 or {}).get("changed") or [{}])[0]
        self.check("{map: null} takes it off again: map_before the file, map_after null, as Daz Studio reads it "
                   "(rule D19)",
                   same_path(row2.get("map_before"), self.png) and "map_after" in row2 and row2["map_after"] is None
                   and end[key]["map"] is None and s2["undo_caption"] == ours("set_surface"),
                   {"result": row2 or t2[:300], "daz": end[key]})
        u1 = self.undo("set_surface")
        r1, _ = self.reads()
        self.check("one undo of {map: null} puts the map back (rule D6)",
                   u1["before"] == ours("set_surface") and same_path(r1[key]["map"], self.png),
                   {"undo": u1, "daz": r1[key]})
        u2 = self.undo("set_surface")
        r2, s3 = self.reads()
        self.check("a second undo takes the map off: each call was one undo step (rule D6)",
                   u2["before"] == ours("set_surface") and r2[key]["map"] is None
                   and all(same_read(r2[k], before[k]) for k in before) and s3["undo_caption"] == s0["undo_caption"],
                   {"undo": u2, "daz": r2[key], "caption": [s0["undo_caption"], s3["undo_caption"]]})

    def surface_refusals(self):
        """3: a missing map file (no dialog), an unknown surface, an unknown property."""
        before, s0 = self.reads()
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        try:
            r, _, text, seconds = self.tool("set_surface", {
                "node": FIGURE_NODE, "surfaces": [SURFACE],
                "properties": {"Glossy Roughness": 0.1, MAP_PROPERTY: {"map": self.missing}}}, timeout=60)
            right_after = self.presence()
            settled = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 2)
            time.sleep(1)  # a dialog that came up late would show in the presence by now
        finally:
            stop.set()
            watcher.join(2)
        dialogs = [s for s in seen if s[2] == "dialog"]
        _, nxt, text2, seconds2 = self.tool("set_surface", {"node": FIGURE_NODE, "surfaces": [SURFACE]})
        after, s1 = self.reads()
        self.record["missing_map"] = {"error": text[:400], "seconds": seconds, "presence_seen": seen,
                                      "right_after": right_after, "next_seconds": seconds2}
        self.check("a missing map file is invalid_arguments, refused before setMap: no dialog came up (the presence "
                   "never said dialog and is not busy after it), the next call works at once, nothing changed, no "
                   "undo step (rules D19 and M13)",
                   r["isError"] and "invalid_arguments" in text and "no file" in text and seconds < 15
                   and not dialogs and settled and nxt and nxt.get("surfaces") and seconds2 < 15
                   and all(same_read(after[k], before[k]) for k in before) and s1["undo_caption"] == s0["undo_caption"],
                   {"error": text[:300], "seconds": seconds, "dialogs": dialogs,
                    "busy_right_after": (right_after or {}).get("busy"), "settled": bool(settled),
                    "next": bool(nxt), "differ": [k for k in before if not same_read(after[k], before[k])]})
        cases = [({"node": FIGURE_NODE, "surfaces": ["No Such Surface"], "properties": {"Glossy Roughness": 0.1}},
                  ['no surface "No Such Surface" on Genesis9', SURFACE]),
                 ({"node": FIGURE_NODE, "surfaces": [SURFACE],
                   "properties": {"Glossy Roughness": 0.1, "No Such Property": 1}},
                  ['no property "No Such Property" on surface Body'])]
        wrong = []
        for args, words in cases:
            ok, got = self.refused("set_surface", args, words[0])
            if not (ok and all(w in got for w in words)):
                wrong.append({"args": args, "got": got[:300]})
        end, s2 = self.reads()
        self.check("an unknown surface (its surfaces listed) and an unknown property are invalid_arguments and change "
                   "nothing, no undo step (rule D19)",
                   not wrong and all(same_read(end[k], before[k]) for k in before)
                   and s2["undo_caption"] == s0["undo_caption"],
                   {"wrong": wrong, "differ": [k for k in before if not same_read(end[k], before[k])]})

    def others(self):
        """Daz Studios this run did not start, before and after: notes."""
        now = sorted(daz_pids() - {self.pid})
        self.record["other_dazes_at_end"] = now
        if now != self.dazes:
            self.note(f"Daz Studios this run did not start changed meanwhile (other sessions; never touched): "
                      f"{self.dazes} then {now}")

    def main(self):
        try:
            for step in (self.start, self.prepare, self.find_scope, self.find_details, self.hidden_words, self.bone,
                         self.cut, self.only_changed, self.round_trip, self.refuse_value, self.keyframes,
                         self.surface_list, self.surface_change, self.surface_map, self.surface_refusals):
                try:
                    step()
                except Exception as e:  # Stop included: a failed step's own check is already recorded
                    what = str(e) if isinstance(e, item4a.Stop) else f"{type(e).__name__}: {e}"
                    if step.__name__ in ESSENTIAL:
                        raise item4a.Stop(f"{step.__name__}: {what}") from None
                    self.check(f"{step.__name__}: the rest of this step skipped", False, what)
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except item4a.Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            if self.client:
                self.client.close()
            self.others()
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "notes": self.notes, "record": self.record}, f,
                      ensure_ascii=False, indent=1, default=str)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(os.path.abspath(sys.argv[1])).main())
