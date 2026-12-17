# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 13 acceptance, Daz side, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item13.py <run folder>

Daz Studio runs tests/daz/item4a_scene.dsa (ops keys, state and undo). This check starts the repository's MCP server
on the run's mailbox (<run>/dbmcp-mailbox), loads Genesis 9 from the user's content library (read only) and animates
it with set_keyframes: the timeline at 24 fps over frames 0 to 12, linear keys on the figure's XTranslate, a forearm's
YRotate (one value past its limit) and a face control (one key at frame 6 only). It compares what the tool says with the keys
Daz Studio reads itself, then: get_node_details shows the keys, set_properties at frame 12 keys that frame, remove
deletes keys (all of them once: what Daz Studio leaves is recorded), one undo takes each call back, the first call's
undo restores the timeline and every key, and a call with one bad item changes nothing. Writes check.json into the run
folder. Exit code 0 = every check passed. Rules: protocol/SPEC.md D17 with D3, D6, D8.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_item4a as item4a  # noqa: E402  (puts src/ and tests/ on sys.path)
import check_item11 as item11  # noqa: E402

from mcp_client import text_of  # noqa: E402

FPS = 24
STEP = 4800 // FPS  # ticks a frame at 24 fps
LAST = 12  # the animation range is frames 0 to LAST
MORPH_WORDS = ("smile", "mouth", "brow")  # get_node_details filters to find a morph of Genesis 9 to key


def close(a, b):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 1e-3


def frames_of(prop):
    """[[ticks, value], ...] of the keys Daz Studio reads."""
    return [[k[0], k[1]] for k in prop.get("keys", [])]


class Check(item11.Check):
    props: dict = {}

    def read(self):
        """The timeline in ticks, the undo caption and each property's keys, as Daz Studio reads them."""
        got = self.daz("keys", props=[{"id": i, "property": p} for i, p in self.props.values()])
        got["by"] = dict(zip(self.props, got["props"]))
        return got

    def row(self, result, prop):
        """The tool's row for one of self.props."""
        name = self.props[prop][1]
        rows = [r for r in (result or {}).get("keys", []) if r.get("property") == name]
        return rows[0] if rows else {}

    def prepare(self):
        r = self.follow(self.tool("load_content", {"path": item4a.FIGURE}, timeout=120)[0])
        self.must("load_content: Genesis 9 (rule D7)", not r["isError"], text_of(r)[:400])
        _, fig, text, _ = self.tool("get_node_details", {"node": "Genesis9", "properties": "none"})
        _, arm, text2, _ = self.tool("get_node_details", {"node": "Genesis9/l_forearm", "properties": "none"})
        self.must("the figure and its forearm are found (rule D3)", fig and arm, [text[:300], text2[:300]])
        assert fig and arm  # must() stopped otherwise
        self.props = {"x": (fig["id"], "XTranslate"), "y": (fig["id"], "YTranslate"), "arm": (arm["id"], "YRotate")}
        # a figure control with a name of its own (a morph's value property is named "Value" on its modifier, found
        # only by label): Genesis 9's controls alias their morph's value, and keying one keys both (DazBlenderBridge's
        # live-testing.md)
        for word in MORPH_WORDS:
            _, d, _, _ = self.tool("get_node_details", {"node": "Genesis9", "properties": "all", "filter": word,
                                                        "max_properties": 200})
            # rule S20: float and limits that do not apply go without saying
            rows = [p for p in (d or {}).get("properties", []) if p.get("type", "float") == "float"
                    and not p.get("owner") and not p.get("locked") and p.get("min", 0) <= 0 and p.get("max", 1) >= 0.5]
            if rows:
                self.record["morph"] = rows[0]
                self.props["morph"] = (fig["id"], rows[0]["name"])
                break
        self.check("Genesis 9 has a morph to key", "morph" in self.props, self.record.get("morph"))
        self.start_keys = self.read()
        self.record["start"] = self.start_keys
        self.must("Daz Studio reads every property, none animated yet (one key each)",
                  all(p["found"] and len(p["keys"]) == 1 for p in self.start_keys["props"]), self.start_keys)

    def animate(self):
        keys = [{"node": "Genesis9", "property": "XTranslate", "frames": [0, LAST], "values": [0, 50]},
                {"node": "Genesis9/l_forearm", "property": "YRotate", "frames": [0, 6, LAST], "values": [0, 20, -200]}]
        if "morph" in self.props:
            keys.append({"node": "Genesis9", "property": self.props["morph"][1], "frames": [6], "values": [0.5]})
        args = {"timeline": {"fps": FPS, "range": [0, LAST], "frame": LAST}, "keys": keys, "interpolation": "linear"}
        _, d, text, _ = self.tool("set_keyframes", args)
        got = self.read()
        self.after_first = got
        self.record["first"] = {"result": d or text, "daz": got}
        self.must("set_keyframes answers with a row per item (rule D17)", d and len(d.get("keys", [])) == len(keys),
                  d or text)
        assert d  # must() stopped otherwise
        t = got["timeline"]
        self.check("the timeline: 24 fps, frames 0 to 12, play range the same, at frame 12 (rule D17)",
                   t["step"] == STEP and t["anim"] == [0, LAST * STEP] == t["play"] and t["time"] == LAST * STEP,
                   t)
        before = (d.get("timeline") or {}).get("before") or {}
        self.check("the result gives the timeline before and after, and a note on the new rate (rule D17)",
                   d.get("timeline", {}).get("after") == {"fps": FPS, "range": [0, LAST], "play_range": [0, LAST],
                                                           "frame": LAST}
                   and before.get("fps") == round(4800 / self.start_keys["timeline"]["step"], 3)
                   and "fall on other frames" in d.get("note", "") and "warning" not in d, d.get("timeline"))
        self.check("one undo step for it all (rule D6)", got["undo_caption"] == item4a.ours("set_keyframes"),
                   got["undo_caption"])
        x, xr = got["by"]["x"], self.row(d, "x")
        self.check("XTranslate: keys at frames 0 and 12 with the values asked, as the result says (rule D17)",
                   frames_of(x) == [[0, 0], [LAST * STEP, 50]] and xr.get("keys") == 2 and xr.get("frames") == [0, LAST]
                   and [k["after"] for k in xr.get("keyed", [])] == [0, 50], {"daz": x["keys"], "result": xr})
        linear = x.get("interp", {}).get("linear")
        read = [k[2] for p in got["props"] for k in p["keys"] if k[0] > 0]
        self.check("the new keys are linear (rule D17; null: this Daz Studio cannot read a key's interpolation)",
                   read and (all(i is None for i in read) or all(i == linear for i in read)),
                   {"read": read, "constants": x.get("interp")})
        a, ar = got["by"]["arm"], self.row(d, "arm")
        last = (ar.get("keyed") or [{}])[-1]
        self.check("l_forearm YRotate: three keys, the one past the limit set to the limit (rules D17, D8)",
                   [k[0] for k in a["keys"]] == [0, 6 * STEP, LAST * STEP]
                   and close(a["keys"][1][1], 20) and close(a["keys"][2][1], last.get("after"))
                   and last.get("requested") == -200 and close(last.get("after"), ar.get("min"))
                   and ar.get("min", -200) > -200 and ar.get("keys") == 3,
                   {"daz": a["keys"], "result": ar})
        if "morph" in self.props:
            m, mr = got["by"]["morph"], self.row(d, "morph")
            start = self.start_keys["by"]["morph"]["keys"][0][1]
            self.check("the morph keyed at frame 6 only keeps its old value as a key at frame 0 (rule D17)",
                       frames_of(m) == [[0, start], [6 * STEP, 0.5]] and mr.get("keys") == 2
                       and mr.get("frames") == [0, 6], {"daz": m["keys"], "result": mr})

    def details(self):
        _, d, text, _ = self.tool("get_node_details", {"node": "Genesis9", "properties": "changed",
                                                       "filter": "XTranslate"})
        rows = [p for p in (d or {}).get("properties", []) if p.get("name") == "XTranslate"]
        self.check("get_node_details: a keyed property counts as changed, with its keys and frames (rule D3)",
                   rows and rows[0].get("keys") == 2 and rows[0].get("frames") == [0, LAST]
                   and close(rows[0].get("value"), 50), rows or text)

    def current_frame(self):
        _, d, text, _ = self.tool("set_properties", {"changes": [{"node": "Genesis9", "property": "YTranslate",
                                                                  "value": 5}]})
        got = self.read()
        y = got["by"]["y"]
        start = self.start_keys["by"]["y"]["keys"][0][1]
        row = ((d or {}).get("changed") or [{}])[0]
        self.check("set_properties at frame 12 keys frame 12, the old value staying at frame 0 (rule D8)",
                   row.get("keyed_frame") == LAST and frames_of(y) == [[0, start], [LAST * STEP, 5]],
                   {"result": d or text, "daz": y["keys"]})
        undone = self.daz("undo")
        y = self.read()["by"]["y"]
        self.check("one undo takes the key back (rule D6)",
                   undone["before"] == item4a.ours("set_properties") and frames_of(y) == [[0, start]],
                   {"undo": undone, "daz": y["keys"]})

    def remove(self):
        _, d, text, _ = self.tool("set_keyframes", {"keys": [{"node": "Genesis9/l_forearm", "property": "YRotate",
                                                              "remove": [5, LAST]}]})
        got = self.read()
        row = self.row(d, "arm")
        self.check("remove [5, 12] deletes the keys at frames 6 and 12, leaving no animation (rule D17)",
                   row.get("removed") == 2 and row.get("keys") == 0 and [k[0] for k in got["by"]["arm"]["keys"]] == [0],
                   {"result": d or text, "daz": got["by"]["arm"]["keys"]})
        undone = self.daz("undo")
        got = self.read()
        self.check("one undo puts the removed keys back (rule D6)",
                   undone["before"] == item4a.ours("set_keyframes")
                   and frames_of(got["by"]["arm"]) == frames_of(self.after_first["by"]["arm"]),
                   {"undo": undone, "daz": got["by"]["arm"]["keys"]})
        _, d, text, _ = self.tool("set_keyframes", {"keys": [{"node": "Genesis9", "property": "XTranslate",
                                                              "remove": [0, LAST]}]})
        got = self.read()
        row, x = self.row(d, "x"), got["by"]["x"]
        self.record["remove_all"] = {"result": d or text, "daz": x}
        self.check("remove [0, 12] on XTranslate deletes both keys; Daz Studio leaves one key or none (recorded)",
                   row.get("removed") == 2 and row.get("keys") == 0 and len(x["keys"]) <= 1, self.record["remove_all"])
        undone = self.daz("undo")
        got = self.read()
        self.check("one undo puts both keys back (rule D6)",
                   undone["before"] == item4a.ours("set_keyframes")
                   and frames_of(got["by"]["x"]) == frames_of(self.after_first["by"]["x"]),
                   {"undo": undone, "daz": got["by"]["x"]["keys"]})

    def undo_first(self):
        undone = self.daz("undo")
        got = self.read()
        start = self.start_keys
        self.record["undone"] = got
        self.check("one undo of the first call restores the timeline and every property (rule D6)",
                   undone["before"] == item4a.ours("set_keyframes") and got["timeline"] == start["timeline"]
                   and [frames_of(p) for p in got["props"]] == [frames_of(p) for p in start["props"]],
                   {"undo": undone, "timeline": [start["timeline"], got["timeline"]],
                    "keys": [[p["keys"] for p in start["props"]], [p["keys"] for p in got["props"]]]})

    def bad(self):
        before = self.read()
        args = {"timeline": {"fps": FPS},
                "keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [0, 6], "values": [0, 1]},
                         {"node": "Genesis9", "property": "Visible", "frames": [0], "values": [1]}]}
        ok, text = self.refused("set_keyframes", args, "keys[1]")
        got = self.read()
        self.check("a call with one bad item is refused and changes nothing: no timeline, no keys, no undo step "
                   "(rule D17)", ok and "Visible" in text and got["timeline"] == before["timeline"]
                   and got["undo_caption"] == before["undo_caption"]
                   and [frames_of(p) for p in got["props"]] == [frames_of(p) for p in before["props"]],
                   {"error": text, "timeline": got["timeline"], "caption": got["undo_caption"]})
        cases = [({"keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [3, 3], "values": [1, 2]}]},
                  "given twice"),
                 ({"keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [0], "values": [1]},
                            {"node": "Genesis9", "property": "xtranslate", "frames": [6], "values": [2]}]},
                  "the same property"),
                 ({"timeline": {"fps": 24, "range": [12, 0]}}, "timeline.range")]
        wrong = []
        for args, words in cases:
            ok, text = self.refused("set_keyframes", args, words)
            if not ok:
                wrong.append({"args": args, "got": text})
        got = self.read()
        self.check("set_keyframes refuses a frame given twice, a property named twice and a reversed range, changing "
                   "nothing (rule D17)", not wrong and got["timeline"] == before["timeline"]
                   and got["undo_caption"] == before["undo_caption"], wrong)

    def main(self):
        try:
            for step in (self.start, self.prepare, self.animate, self.details, self.current_frame, self.remove,
                         self.undo_first, self.bad):
                step()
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
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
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
