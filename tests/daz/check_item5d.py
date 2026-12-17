# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5d acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item5d.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa (its ops "timeline", "prekey", "sample" and "bridge_load" are this item's).
This check starts the repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox) and, with the run's job.json
(its handoff: the packages `cargo xtask accept blender 5d` sent from Blender: anim, frames 0-29 of the animation Daz
keyed in plan item 5c; range, its frames 5-14; still, the pose at frame 12), loads Genesis 9 from the user's content
library (read only), sets Daz Studio to 24 fps, frames 0-100, play range 10-60, the time at frame 7, and keys
l_upperarm's Z rotation at frames 5 and 40. Then:
  planted: anim with a second pose preset that lacks a frame: the first keys the figure after DazBlenderBridge set the
      timeline, the second fails; the call fails and every key and the timeline are as they were. DazBlenderBridge's
      loader called directly in an undo hold that is then cancelled does the same from its commit 57d57e2 (before it
      the play range stayed cut to the package's frames: the tool's own repair is for those loaders);
  anim: the result's timeline and the pose's frames, keys and blocked channels; Daz Studio at 30 fps, frames 0-29,
      the time at frame 12; at frames 0, 5, 8, 10, 12, 20 and 29 Daz shows each channel's preset value (but those it
      reports as blocked) and the values Daz keyed in plan item 5c; the key outside the range stays; one undo puts
      every key and the timeline back;
  range: Daz Studio at frames 5-14, the time at frame 12, the preset's values at frames 5, 9 and 14;
  still: no timeline in the result, Daz Studio's timeline as it was.
Writes check.json into the run folder and prints one line per check. Exit code 0 = every check passed.
Rules: protocol/SPEC.md D12 (named in each check).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_item5a as base  # noqa: E402
import check_item5b  # noqa: E402
from anim_preset import ROUND_TRIP, ROUND_TRIP_TOLERANCE, preset_series, read_preset  # noqa: E402  (tests/)
from check_item5a import Stop  # noqa: E402

UNDO = check_item5b.UNDO
STEP = 160  # Daz Studio's ticks per frame at 30 fps (4800 a second)
BEFORE = {"step": 200, "anim": [0, 100 * 200], "play": [10 * 200, 60 * 200], "time": 7 * 200}  # 24 fps
PREKEYS = [["l_upperarm", "ZRotate", 5 * 200, 15.0], ["l_upperarm", "ZRotate", 40 * 200, 5.0]]
PREKEYED = "Genesis9/l_upperarm:ZRotate"  # the keys op's name for it
FRAMES = [0, 5, 8, 10, 12, 20, 29]
TOLERANCE = 0.01  # degrees, cm or slider units


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f)


def shown_off(series, first, got, frames):
    """{url: [[frame, preset value, shown value], ...]} where Daz shows another value than the preset's."""
    off = {}
    for url, shown in got["values"].items():
        for frame, value in zip(frames, shown):
            want = series[url][frame - first]
            if want is None or abs(value - want) > TOLERANCE:
                off.setdefault(url, []).append([frame, want, value])
    return off


class Check(check_item5b.Check):
    def keys(self):
        return self.daz("keys", id=self.g9)

    def timeline(self, **fields):
        return self.daz("timeline", **fields)

    def series_of(self, kind):
        manifest = self.manifest_of(kind)
        pose = next(a for a in manifest["assets"] if a["type"] == "pose")
        t = manifest.get("timeline") or {}
        return manifest, pose, preset_series(pose["path"], t.get("fps", 30), t.get("start_frame", 0),
                                             t.get("frame_count", 1), pose.get("shown"))

    # ------------------------------------------------------------ steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the tools, load_from_blender among them (rule D1)",
                  p and p["tools"] == base.APP_TOOLS and "load_from_blender" in p["tools"], p and p["tools"])
        self.client = base.Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        self.must("the handoff names the three packages Blender sent, each there",
                  sorted(self.pk) == ["anim", "range", "still"]
                  and all(os.path.isfile(p) for p in self.pk.values()), self.handoff)

    def prepare(self):
        tl = self.timeline(set=BEFORE)
        n = self.daz("prekey", id=self.g9, keys=PREKEYS)
        k = self.keys()
        self.record["prepare"] = {"timeline": tl, "keyed": k["keyed"]}
        pairs = [x[:2] for x in k["keyed"].get(PREKEYED, [])]
        self.must("the scene starts at 24 fps, frames 0-100, play range 10-60, the time at frame 7, with "
                  "l_upperarm's Z rotation keyed at frames 5 and 40",
                  tl == BEFORE and n == 2 and [1000, 15] in pairs and [8000, 5] in pairs, self.record["prepare"])

    def planted(self):
        """anim plus a copy of its pose preset with one channel's key at frame 3 taken out."""
        anim = self.manifest_of("anim")
        pose = next(a for a in anim["assets"] if a["type"] == "pose")
        duf = read_preset(pose["path"])
        cut = next(a["url"] for a in duf["scene"]["animations"] if len(a["keys"]) > 1)
        duf["scene"]["animations"] = [dict(a, keys=a["keys"][:3] + a["keys"][4:]) if a["url"] == cut else a
                                      for a in duf["scene"]["animations"]]
        os.makedirs(os.path.join(self.run, "planted-preset"))
        broken = os.path.join(self.run, "planted-preset", "McBroken.duf").replace("\\", "/")
        write_json(broken, duf)
        manifest = self.copy("planted", dict(anim, assets=anim["assets"] + [dict(pose, name="McBroken", path=broken)]))
        k0, tl0, s0 = self.keys(), self.timeline(), self.daz("state")
        d, text, _, _ = self.load_package(manifest)
        k1, tl1, s1 = self.keys(), self.timeline(), self.daz("state")
        changed = sorted(p for p in set(k0["keyed"]) | set(k1["keyed"]) if k0["keyed"].get(p) != k1["keyed"].get(p))
        self.record["planted"] = {"cut": cut, "text": text[:800], "timeline": [tl0, tl1], "changed": changed[:10]}
        self.check("a load that fails part-way (DazBlenderBridge set the timeline, the first pose preset keyed the "
                   "figure, the second lacks a frame) is failed with the loader's reason, and every key and the "
                   "timeline are as they were (rule D12)",
                   d is None and "has no key at frame 3" in text and "The scene was put back" in text
                   and " except " not in text and not changed and tl1 == tl0
                   and s1["undo_caption"] == s0["undo_caption"], self.record["planted"])
        b = self.daz("bridge_load", id=self.g9, manifest=manifest)
        k2, tl2 = self.keys(), self.timeline()
        self.record["planted"]["direct"] = {"bridge": b, "timeline": tl2, "keys_back": k2["keyed"] == k0["keyed"]}
        # measured 2026-12-07 with DazBlenderBridge 205002e: the cancel put the play range back before the animation
        # range, so it stayed cut to the package's frames ([2000, 4640]); its 57d57e2 sets the ranges so that undo
        # gives them back. The tool's own repair stays for older loaders (negative control: tests/test_daz_tools.py)
        self.check("the same load through DazBlenderBridge's loader directly, in an undo hold that is then cancelled, "
                   "puts the keys and the whole timeline back too (DazBlenderBridge from its commit 57d57e2)",
                   b["ok"] is False and b["during"]["step"] == STEP and k2["keyed"] == k0["keyed"] and tl2 == tl0,
                   self.record["planted"]["direct"])
        self.timeline(set=tl0)

    def anim(self):
        manifest, _, series = self.series_of("anim")
        k0, tl0 = self.keys(), self.timeline()
        d, text, seconds, seen = self.load_package(self.pk["anim"])
        k1, tl1, s1 = self.keys(), self.timeline(), self.daz("state")
        self.record["anim"] = {"result": d or text, "seconds": seconds, "timeline": tl1}
        self.must("load_from_blender loads the animated package (rule D12)", d, text[:600])
        assert d is not None
        p = (d["poses"] or [{}])[0]
        self.check("the result gives the timeline Daz Studio took (30 fps, frames 0-29, the current frame 12), the "
                   "pose's frames, keys and blocked channels, and the undo step (rule D12)",
                   d["timeline"] == manifest["timeline"] == {"fps": 30, "start_frame": 0, "frame_count": 30,
                                                             "current_frame": 12}
                   and len(d["poses"]) == 1 and p.get("frames") == 30 and p.get("keys", 0) > 0
                   and p["keys"] % 30 == 0 and isinstance(p.get("blocked"), list)
                   and p.get("blocked_total", -1) >= len(p["blocked"]) and d["undo"] == UNDO
                   and s1["undo_caption"] == UNDO,
                   {"timeline": d["timeline"], "poses": d["poses"], "undo": [d["undo"], s1["undo_caption"]]})
        want = {"step": STEP, "anim": [0, 29 * STEP], "play": [0, 29 * STEP], "time": 12 * STEP}
        self.check("Daz Studio takes the package's frame rate, range and current frame: 30 fps, frames 0-29 as the "
                   "animation and play range, the time at frame 12 (rule D12)", tl1 == want, [tl0, tl1])
        got = self.daz("sample", id=self.g9, urls=sorted(series), frames=FRAMES)
        off = shown_off(series, 0, got, FRAMES)
        blocked = {b["channel"] for b in p.get("blocked", [])}
        unexplained = {u: v for u, v in off.items() if u.replace("name://@selection", "") not in blocked}
        more = p.get("blocked_total", 0) > len(p.get("blocked", []))  # the result lists the first 10
        self.record["anim"]["shown"] = {"urls": len(series), "off": dict(list(off.items())[:20]),
                                        "missing": got["missing"][:10], "blocked": p.get("blocked")}
        self.check("at frames 0, 5, 8, 10, 12, 20 and 29 Daz Studio shows each channel's value from the preset, but "
                   "those the result reports as blocked (rule D12)",
                   len(series) > 100 and not got["missing"]
                   and (not unexplained or (more and len(off) <= p["blocked_total"])),
                   {"urls": len(series), "unexplained": dict(list(unexplained.items())[:8]),
                    "missing": got["missing"][:5], "blocked_total": p.get("blocked_total")})
        back = {u: {f: [w, got["values"].get(u, [None] * len(FRAMES))[FRAMES.index(f)]] for f, w in fr.items()}
                for u, fr in ROUND_TRIP.items()}
        wrong = {u: v for u, v in back.items()
                 if any(g is None or abs(g - w) > ROUND_TRIP_TOLERANCE for w, g in v.values())}
        self.record["anim"]["round_trip"] = back
        self.check("the values Daz keyed in plan item 5c are back at their keys after Daz -> Blender -> Daz (rule "
                   "D12)", not wrong, back)
        ks = k1["keyed"].get(PREKEYED, [])
        inside = [k[0] for k in ks if 0 <= k[0] <= 29 * STEP]
        self.check("l_upperarm's Z rotation is keyed at every frame of the range, its key inside the range is "
                   "replaced and its key outside the range (frame 40 at 24 fps) stays (rule D12)",
                   inside == [i * STEP for i in range(30)] and [8000, 5] in [k[:2] for k in ks]
                   and 1000 not in [k[0] for k in ks], {"keys": len(ks), "first": ks[:3], "last": ks[-2:]})
        busy = [b for _, _, b in seen]
        self.check("the presence stays fresh and shows busy while it loads, within the client's minute (rules M6, "
                   "D12; not due for a load under 5 s)", (True in busy or seconds < 5.5) and seconds < 55
                   and self.wait_until(lambda: (q := self.presence()) and q["busy"] is False, 10),
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})
        u = self.daz("undo")
        k2, tl2 = self.keys(), self.timeline()
        changed = sorted(q for q in set(k0["keyed"]) | set(k2["keyed"]) if k0["keyed"].get(q) != k2["keyed"].get(q))
        self.record["anim"]["undo"] = {"undo": u, "changed": changed[:10], "timeline_before_load": tl0,
                                       "timeline_after_undo": tl2, "timeline_restored": tl2 == tl0}
        self.check("one undo puts every key and the timeline (time step, animation and play range, time) back as they "
                   "were before the load (rule D12; DazBlenderBridge from its commit 57d57e2)",
                   u["undone"] == UNDO and not changed and tl2 == tl0, self.record["anim"]["undo"])

    def frame_range(self):
        manifest, _, series = self.series_of("range")
        tl0 = self.timeline()
        d, text, _, _ = self.load_package(self.pk["range"])
        tl1 = self.timeline()
        self.record["range"] = {"result": d or text, "timeline": [tl0, tl1]}
        self.must("load_from_blender loads the package of frames 5-14 (rule D12)", d, text[:600])
        assert d is not None
        frames = [5, 9, 14]
        got = self.daz("sample", id=self.g9, urls=sorted(series), frames=frames)
        off = shown_off(series, 5, got, frames)
        p = (d["poses"] or [{}])[0]
        blocked = {b["channel"] for b in p.get("blocked", [])}
        unexplained = {u: v for u, v in off.items() if u.replace("name://@selection", "") not in blocked}
        more = p.get("blocked_total", 0) > len(p.get("blocked", []))
        want = {"step": STEP, "anim": [5 * STEP, 14 * STEP], "play": [5 * STEP, 14 * STEP], "time": 12 * STEP}
        self.record["range"]["off"] = dict(list(off.items())[:10])
        self.check("a package of frames 5-14 sets Daz Studio to frames 5-14 with the time at frame 12, and Daz shows "
                   "the preset's values at frames 5, 9 and 14 (rule D12)",
                   d["timeline"] == manifest["timeline"] == {"fps": 30, "start_frame": 5, "frame_count": 10,
                                                             "current_frame": 12}
                   and p.get("frames") == 10 and tl1 == want and not got["missing"]
                   and (not unexplained or (more and len(off) <= p["blocked_total"])),
                   {"timeline": [d["timeline"], tl1], "unexplained": dict(list(unexplained.items())[:6])})
        u = self.daz("undo")
        self.check("and one undo takes the load's step off again (rule D12)", u["undone"] == UNDO, u)

    def still(self):
        tl0 = self.timeline()
        d, text, _, _ = self.load_package(self.pk["still"])
        tl1 = self.timeline()
        self.record["still"] = {"result": d or text, "timeline": [tl0, tl1]}
        self.must("load_from_blender loads the still pose package (rule D12)", d, text[:600])
        assert d is not None
        p = (d["poses"] or [{}])[0]
        self.check("a package without a timeline loads the pose as before: no timeline in the result, no frames in "
                   "the pose, Daz Studio's timeline as it was (rule D12; the negative control of the loads above)",
                   d["timeline"] is None and len(d["poses"]) == 1 and "frames" not in p and p.get("channels", 0) > 100
                   and tl1 == tl0, {"timeline": [d["timeline"], tl0, tl1], "poses": d["poses"]})
        u = self.daz("undo")
        self.check("and one undo takes the load's step off again (rule D12)", u["undone"] == UNDO, u)

    def main(self):
        try:
            self.start()
            self.load_figure()
            self.prepare()
            for step in (self.planted, self.anim, self.frame_range, self.still):
                try:
                    step()
                except Stop as e:  # one load that failed does not stop the others
                    self.check(f"{step.__name__}: later checks of this step skipped", False, str(e))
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
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
