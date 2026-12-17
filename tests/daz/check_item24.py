# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 24 acceptance, the read tools' results (rule S20), checks while Daz Studio runs (cargo xtask daz-run --then,
outside the MSIX package).

usage: python -I tests/daz/check_item24.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa with DBMCP_SCRIPTS = the run's scripts folder (job "scripts") and
DBB_SCRIPTS = DazBlenderBridge's Daz scripts; Blender starts as in tests/daz/check_item12.py. The same calls are made
twice on one scene, the answers before plan item 24 and after it: Daz Studio reads the tool script from that folder at
every call, so this check writes the old one there (job "before": the tree of the commit before, with its server) for
the before call, made through the old server, and this repository's for the after call, made through this one. In
Blender, the old extension's tools.py and check.py are loaded next to this one's and called in the same scene through
run_blender_python. Then:
  Genesis 9, a shirt and a hair from the user's content library (read only) are loaded and posed; Daz Studio's read
      tools (get_scene_summary, get_node_details, find_properties, search_content) answer both ways;
  send_to_blender sends the figure; Blender's read tools (get_scene_summary, get_object_details of each mesh and
      armature, check_scene) answer both ways;
  every call answers both ways; no answer after loses a name, path, label, address or other text, a number, or a flag
      at other than its usual value that the one before gave (what rule S20 and D3, D18, S15 and B3 leave out aside;
      a custom property's lists, which B3 cuts at max_items at every level since plan item 24, compared so cut, and
      one it then gives only in a few words left out);
  all after answers together are at least 25% shorter than before (the target the user set, 2026-12-08).
Afterwards Blender quits as in check_item12.py. Writes check.json into the run folder (the lengths per call in
record["sizes"]) and prints one line per check. Exit code 0 = every check passed.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item12 as item12  # noqa: E402  (puts src/ and tests/ on the path)
from check_item12 import FIGURE_NODE  # noqa: E402
from dbmcp import pyrun  # noqa: E402
from mcp_client import Client  # noqa: E402

HAIR = "/People/Genesis 9/Hair/Daz Originals/Eirgrid Hair/Eirgrid Hair G9.duf"
POSE = [{"node": "Genesis9/l_forearm", "property": "YRotate", "value": 20},
        {"node": "Genesis9/head", "property": "YRotate", "value": 25},
        {"node": FIGURE_NODE, "property": "XTranslate", "value": 30}]
TARGET = 0.25  # all answers together at least this much shorter
MAX_VALUE = 1000  # blender/dazblender_mcp/tools.py: a custom property's list or object longer than this is not shown
# What an answer after may leave out besides S20's nulls, empties and flags at their usual value: keys whose values
# go without saying (D3's default equal to the value and limits that do not apply, channels at rest, counts equal to
# what is listed, S15's figure and files read, B3's parent type without a parent)
LEFT_OUT = {"default", "min", "max", "translate", "rotate", "scale", "scale_xyz", "shown", "properties_shown",
            "properties_matched", "opened", "figure", "parent_type"}

# Blender: the extension before plan item 24, next to the one running, its modules in the same package
BEFORE_PY = r'''
import importlib.util, sys
_pkg = next(n for n, m in list(sys.modules.items()) if n.endswith("dazblender_mcp") and hasattr(m, "__path__"))

def _old(name):
    key = _pkg + "._before_item24_" + name
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, _BEFORE + "/blender/dazblender_mcp/" + name + ".py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[key] = m
        spec.loader.exec_module(m)
    return sys.modules[key]

class _Call:
    def __init__(self, arguments):
        self.arguments = arguments

_blocks = getattr(_old("check" if _TOOL == "check_scene" else "tools"), _TOOL)(_Call(_ARGS))
_text = "".join(b["text"] for b in _blocks if b.get("type") == "text")
with open(_OUT, "w", encoding="utf-8") as _f:
    _f.write(_text)
len(_text)
'''


def leaves(value, key=None):
    """(key, value) of every number, string and flag in a result, the key of the object it is in."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaves(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from leaves(v, key)
    elif value is not None:
        yield key, value


def said(key, value, tool):
    """Whether an answer after must still give this leaf of the answer before."""
    if key in LEFT_OUT or str(key).endswith("_total"):
        return False
    if isinstance(value, bool):
        return not ((value is False and key in pyrun.USUALLY_FALSE) or (value is True and key in pyrun.USUALLY_TRUE))
    if key == "type" and (value in ("float", "DzFigure") or tool == "search_content"):  # D3, S15: said otherwise
        return False
    return True


def as_b3(value, limit):
    """A custom property's value cut as rule B3 says (the answer before plan item 24 gave its lists whole), None for
    one B3 gives only in a few words."""
    def cut(v):
        if isinstance(v, str):
            return pyrun.clip(v, 200)
        if isinstance(v, list):
            return [cut(x) for x in v[:limit]] + ([f"... {len(v) - limit} more"] if len(v) > limit else [])
        if isinstance(v, dict):
            out = {k: cut(x) for k, x in list(v.items())[:limit]}
            return dict(out, **({"...": f"{len(v) - limit} more"} if len(v) > limit else {}))
        return v
    out = cut(value)
    if isinstance(value, (list, dict)) and len(json.dumps(out, ensure_ascii=False)) > MAX_VALUE:
        return None
    return out


def lost(before, after, tool):
    """The leaves of `before` that `after` no longer gives (a Blender data name equal to its object's aside)."""
    have = {(k, json.dumps(v)) for k, v in leaves(after)}
    names = {v for k, v in leaves(after) if k == "name"}
    return sorted({f"{k}={v!r}" for k, v in leaves(before) if said(k, v, tool) and (k, json.dumps(v)) not in have
                   and not (k == "data" and v in names)})


class Check(item12.Check):
    def __init__(self, run):
        super().__init__(run)
        self.before_tree = self.job["before"]
        self.scripts = self.job["scripts"]
        with open(os.path.join(self.before_tree, "daz", "plugin", "scripts", "dbmcp_tools.dsa"), "rb") as f:
            self.old_dsa = f.read()
        with open(os.path.join(item12.ROOT, "daz", "plugin", "scripts", "dbmcp_tools.dsa"), "rb") as f:
            self.new_dsa = f.read()
        self.old = None
        self.sizes = []
        self.hair = self.shirt = None

    def use(self, dsa):
        with open(os.path.join(self.scripts, "dbmcp_tools.dsa"), "wb") as f:
            f.write(dsa)

    def start(self):
        super().start()
        self.old = Client(self.root, open(os.path.join(self.run, "server-before-stderr.txt"), "ab"), name="before",
                          cmd=[sys.executable, "-I", os.path.join(self.before_tree, "src", "dbmcp_server.py"),
                               "--app", "daz", "--mailbox", self.root])
        self.check("the server before plan item 24 runs on the same mailbox",
                   "find_properties" in [t["name"] for t in self.old.call("tools/list")["result"]["tools"]])

    # ------------------------------------------------------------ steps

    def load(self):
        self.use(self.new_dsa)
        super().load()  # check_item5a: Genesis 9 and the shirt, self.g9 and self.shirt
        _, d, text, _ = self.long(self.client, "load_content", {"path": HAIR, "target": FIGURE_NODE})
        self.must("load_content: a hair fitted to Genesis 9", d and d.get("added"), d or text[:400])
        self.hair = d["added"][0]["path"]
        _, d, text, _ = self.long(self.client, "set_properties", {"changes": POSE})
        self.must("set_properties poses Genesis 9", d, text[:400])

    def both(self, tool, args):
        """The answer before and after of one call to the Daz server: (before text, after text)."""
        self.use(self.old_dsa)
        r0, _, t0, _ = self.long(self.old, tool, args)
        self.use(self.new_dsa)
        r1, _, t1, _ = self.long(self.client, tool, args)
        return (None if r0.get("isError") else t0), (None if r1.get("isError") else t1), t0, t1

    def measure(self, side, tool, args, before, after, raw):
        ok = before is not None and after is not None
        try:
            old = json.loads(before) if ok else None
            if tool == "get_object_details" and isinstance(old, dict) and "custom_properties" in old:
                old["custom_properties"] = {k: as_b3(v, args.get("max_items", 50))
                                            for k, v in old["custom_properties"].items()}
            missing = lost(old, json.loads(after), tool) if ok else ["(an error)"]
        except ValueError:
            missing = ["(not JSON)"]
        self.sizes.append({"side": side, "tool": tool, "args": args, "before": len(before or ""),
                           "after": len(after or ""), "lost": missing[:20]})
        self.check(f"{side} {tool} {json.dumps(args, ensure_ascii=False)}: answers both ways, nothing said before is "
                   "lost (rules S20, D3, D18, S15, B3)", ok and not missing,
                   {"lost": missing[:20], "errors": [t[:300] for t, a in zip(raw, (before, after)) if a is None]})

    def daz_reads(self):
        calls = [("get_scene_summary", {}),
                 ("get_node_details", {"node": FIGURE_NODE}),
                 ("get_node_details", {"node": FIGURE_NODE, "properties": "all", "filter": "smile"}),
                 ("get_node_details", {"node": "Genesis9/l_forearm", "properties": "all"}),
                 ("get_node_details", {"node": self.shirt}),
                 ("get_node_details", {"node": self.hair}),
                 ("find_properties", {"query": "smile"}),
                 ("find_properties", {"query": "bend", "node": "Genesis9/l_forearm"}),
                 ("search_content", {"query": "genesis 9 base shirt"}),
                 ("search_content", {"query": "eirgrid"})]
        for tool, args in calls:
            before, after, t0, t1 = self.both(tool, args)
            self.measure("Daz", tool, args, before, after, (t0, t1))

    def to_blender(self):
        folder = os.path.join(self.run, "pkg").replace("\\", "/")
        _, d, text, _ = self.long(self.client, "send_to_blender", {"export": {"nodes": [FIGURE_NODE],
                                                                              "folder": folder}})
        self.must("send_to_blender sends the posed figure with its shirt and hair (rule S18)", d, text[:600])

    def blender_reads(self):
        _, s, text, _ = self.long(self.bclient, "get_scene_summary", {})
        self.must("Blender's scene summary", s, text[:400])
        objects = [o["name"] for o in s.get("objects", []) if o.get("type") in ("MESH", "ARMATURE")]
        self.record["blender_objects"] = objects
        calls = [("get_scene_summary", {})] + [("get_object_details", {"object": n}) for n in objects] \
            + [("check_scene", {})]
        os.makedirs(os.path.join(self.run, "blender-before"), exist_ok=True)
        for i, (tool, args) in enumerate(calls):
            out = os.path.join(self.run, "blender-before", f"{i}.json").replace("\\", "/")
            code = (f"_BEFORE = {self.before_tree.replace(chr(92), '/')!r}\n_TOOL = {tool!r}\n_ARGS = {args!r}\n"
                    f"_OUT = {out!r}\n" + BEFORE_PY)
            r0, _, t0, _ = self.long(self.bclient, "run_blender_python", {"code": code})
            before = None
            if not r0.get("isError") and os.path.isfile(out):
                with open(out, encoding="utf-8") as f:
                    before = f.read()
            r1, _, t1, _ = self.long(self.bclient, tool, args)
            self.measure("Blender", tool, args, before, None if r1.get("isError") else t1, (t0, t1))

    def total(self):
        self.record["sizes"] = self.sizes
        sums = {}
        for side in ("Daz", "Blender", None):
            rows = [s for s in self.sizes if side is None or s["side"] == side]
            b, a = sum(s["before"] for s in rows), sum(s["after"] for s in rows)
            sums[side or "all"] = {"before": b, "after": a, "shorter": round(1 - a / b, 3) if b else None}
        self.record["sums"] = sums
        print(json.dumps(sums), flush=True)
        self.check(f"all after answers together at least {TARGET:.0%} shorter than before (plan item 24)",
                   sums["all"]["shorter"] is not None and sums["all"]["shorter"] >= TARGET, sums)

    def quit_blender(self):
        if self.old:
            self.old.close()
            self.old = None
        self.use(self.new_dsa)
        super().quit_blender()

    def steps(self):
        return self.load, self.daz_reads, self.to_blender, self.blender_reads, self.total, self.quit_blender

    def main(self):
        try:
            return super().main()
        finally:
            if self.old:
                self.old.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
