# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5c acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item5c.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa (its ops "animate" and "keys" are this item's). This check starts the
repository's MCP server on the run's mailbox, loads Genesis 9 and a shirt from the user's content library (read only),
keys bones, the figure's translation and a shape morph over frames 0-29 with the time at frame 12, then:
  export_to_blender with animation: true writes <run>/pkg-anim, which `cargo xtask accept blender 5c` imports: the
      result's animation, the manifest's timeline and the figure's animation; DazBlenderBridge's validator (--strict);
      every key, the time, the play range, the node count and the undo list as they were.
  without animation (the negative control) writes <run>/pkg-still: no timeline, the result's animation null.
Writes check.json into the run folder and prints one line per check. Exit code 0 = every check passed.
Rules: protocol/SPEC.md D11 (named in each check).
"""

import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_item5a as base  # noqa: E402

LAST, CURRENT = 29, 12  # the play range is frames 0-LAST, the time frame CURRENT


def bridge_format(repo):
    """The exchange format version DazBlenderBridge's Daz exporter writes (its dbb_export.js), not one pinned here."""
    with open(os.path.join(repo, "daz", "Scripts", "DazBlenderBridge", "dbb_export.js"), encoding="utf-8") as f:
        return re.search(r'^const FORMAT_VERSION = "([^"]*)";$', f.read(), re.M).group(1)


def manifest_of(folder):
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    animated = []
    for entry in manifest["objects"]:
        with open(os.path.join(folder, entry["file"]), encoding="utf-8") as f:
            if json.load(f).get("animation"):
                animated.append(entry["id"])
    return manifest, animated


class Check(base.Check):
    def keys(self):
        return self.daz("keys", id=self.g9)

    def animate(self):
        picked = self.daz("pick_morphs", id=self.g9, count=1)
        self.must("the figure has a shape morph to key", len(picked["names"]) == 1, picked)
        self.morph = picked["names"][0]
        got = self.daz("animate", id=self.g9, morph=self.morph, last=LAST, current=CURRENT)
        k = self.keys()
        self.record["animate"] = {"morph": self.morph, "got": got, "keyed": k["count"], "time": k["time"],
                                  "play": k["play"]}
        self.must("the scene is animated: six properties keyed, play range 0-29, the time at frame 12",
                  got["properties"] == 6 and k["count"] >= 6 and k["play"] == [0, LAST * k["step"]]
                  and k["time"] == CURRENT * k["step"], {"got": got, "keyed": sorted(k["keyed"]), "play": k["play"],
                                                          "time": k["time"]})

    def export_animated(self):
        self.daz("select", ids=[self.g9])
        s0, k0 = self.daz("state"), self.keys()
        folder = os.path.join(self.run, "pkg-anim").replace("\\", "/")
        _, d, text, seconds = self.tool("export_to_blender", {"nodes": ["Genesis9"], "folder": folder,
                                                              "morphs": [self.morph], "animation": True}, timeout=120)
        s1, k1 = self.daz("state"), self.keys()
        self.record["export_anim"] = {"result": d or text, "seconds": seconds}
        self.must("export_to_blender with animation: true writes the package (rule D11)",
                  d and os.path.isfile(os.path.join(folder, "manifest.json")), d or text)
        assert d is not None
        manifest, animated = manifest_of(folder)
        timeline = manifest.get("timeline")
        self.record["export_anim"]["timeline"] = timeline
        self.record["export_anim"]["animated"] = animated
        self.check("the manifest has the play range as its timeline: 30 fps, frames 0-29, the current frame 12 "
                   "(rule D11; the exchange format DazBlenderBridge's exporter writes)",
                   timeline == {"fps": 30, "start_frame": 0, "frame_count": LAST + 1, "current_frame": CURRENT}
                   and manifest["format_version"] == d["format_version"] == bridge_format(self.job["bridgeRepo"]),
                   timeline)
        self.check("the figure's record has its animation, and the result gives the frame rate, frames, animated "
                   "objects and vertex caches, none without simulation (rule D11)",
                   "Genesis9" in animated and d["animation"] == {"fps": 30, "frames": LAST + 1,
                                                                 "objects": len(animated), "caches": 0},
                   {"result": d["animation"], "animated": animated})
        changed = sorted(k for k in set(k0["keyed"]) | set(k1["keyed"]) if k0["keyed"].get(k) != k1["keyed"].get(k))
        self.check("every key, the time and the play range are as they were (rule D11)",
                   not changed and k0["time"] == k1["time"] and k0["play"] == k1["play"] and k0["count"] >= 6,
                   {"changed": changed[:10], "changed_count": len(changed), "time": [k0["time"], k1["time"]],
                    "play": [k0["play"], k1["play"]], "keyed": k0["count"]})
        self.check("the scene keeps its nodes and selection and nothing goes into the undo history (rule D11)",
                   s0["node_count"] == s1["node_count"] and s0["selection"] == s1["selection"]
                   and s0["undo_caption"] == s1["undo_caption"],
                   {"nodes": [s0["node_count"], s1["node_count"]], "undo": [s0["undo_caption"], s1["undo_caption"]]})
        self.check("it takes less than the client's minute (rule M6)", seconds < 55, seconds)
        validate = os.path.join(self.job["bridgeRepo"], "tools", "validate.py")
        v = subprocess.run([sys.executable, "-I", validate, folder, "--strict"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        self.check("DazBlenderBridge's validator accepts the package (--strict)", v.returncode == 0,
                   (v.stdout + v.stderr)[-800:])

    def export_still(self):
        folder = os.path.join(self.run, "pkg-still").replace("\\", "/")
        k0 = self.keys()
        _, d, text, seconds = self.tool("export_to_blender", {"nodes": ["Genesis9"], "folder": folder}, timeout=120)
        k1 = self.keys()
        ok = bool(d) and os.path.isfile(os.path.join(folder, "manifest.json"))
        manifest, animated = manifest_of(folder) if ok else ({}, [])
        self.record["export_still"] = {"result": d or text, "seconds": seconds}
        self.check("without animation the package has no timeline and no object animation, and the result's "
                   "animation is null (rule D11; the negative control of the export above)",
                   ok and "timeline" not in manifest and not animated and d["animation"] is None
                   and k0["keyed"] == k1["keyed"] and k0["time"] == k1["time"],
                   {"result": (d or {}).get("animation", text), "timeline": manifest.get("timeline"),
                    "animated": animated})

    def main(self):
        try:
            self.start()
            self.load()
            for step in (self.animate, self.export_animated, self.export_still):
                step()
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except base.Stop as e:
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
    sys.exit(Check(sys.argv[1]).main())
