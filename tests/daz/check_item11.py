# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance, Daz side, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item11.py <run folder>

Daz Studio runs tests/daz/item4a_scene.dsa (ops state and set_render). This check starts the repository's MCP server
on the run's mailbox (<run>/dbmcp-mailbox), loads Genesis 9 from the user's content library (read only), turns Iray's
other stopping rules off for this instance (Max Samples up, Rendering Quality Enable off: the instance's own settings,
removed with it) and renders through tests/long_call.py for 90 s at 1920x1080: the call answers 'running' with
a job after about 50 s, a call meanwhile is told Daz Studio is busy, wait_for_job gives the render's own result once.
Then: the PNG is the size asked, the preview its picture at 1024 px, Iray ran for about the time asked, the presence
stayed fresh and busy, and the render settings, viewport and undo list are as before. Writes check.json into the run
folder. Exit code 0 = every check passed. Rules: protocol/SPEC.md S17 with D2, D10, M13.

Kept only because tests/daz/check_item22.py builds on its Check (plan item 37 ports item 22 next and removes both);
the item 11 acceptance itself is `cargo xtask accept daz 11` (xtask/src/accept/daz11.rs).
"""

import base64
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_item4a as item4a  # noqa: E402  (puts src/ and tests/ on sys.path)

import tooldefs  # noqa: E402
from long_call import long_render  # noqa: E402
from mcp_client import data_of, jpeg_size, png_pixels, png_size, text_of  # noqa: E402

SECONDS = 90  # past the 50 s after which the server answers with a job, and past a second wait_for_job


class Check(item4a.Check):
    def follow(self, r):
        """The final result of a call that may have become a job (a slow load)."""
        while not r["isError"]:
            try:
                d = json.loads(text_of(r))
            except ValueError:
                return r
            if not (isinstance(d, dict) and d.get("status") == "running" and d.get("job")):
                return r
            r, _ = self.client.tool("wait_for_job", {"job": d["job"]}, timeout=90)
        return r

    def watch_presence(self, stop, seen):
        last = None
        while not stop.is_set():
            p = self.presence()
            if p and p.get("updated") != last:
                last = p.get("updated")
                seen.append((time.monotonic(), last, p.get("busy")))
            time.sleep(0.1)

    def prepare(self):
        names = [t["name"] for t in self.client.call("tools/list")["result"]["tools"]]
        self.check("tools/list ends with the server's wait_for_job (rules S9, S17)",
                   names == [t["name"] for t in tooldefs.tools("daz")] and names[-1] == "wait_for_job", names)
        r = self.follow(self.tool("load_content", {"path": item4a.FIGURE}, timeout=120)[0])
        self.must("load_content: Genesis 9 for the render (rule D7)", not r["isError"], text_of(r)[:400])
        changed = self.daz("set_render", values={"Max Samples": 1000000, "Rendering Quality Enable": False})
        self.record["iray"] = changed
        quality, samples = changed.get("Rendering Quality Enable"), changed.get("Max Samples")
        self.must("this instance's Iray stops only at Max Time (Max Samples up, Rendering Quality Enable off)",
                  quality and quality[1] is False and samples and samples[1] > 5000, changed)

    def long(self):
        keys = ("options", "max_time", "viewport_camera", "undo_caption")
        before = self.state()
        file = os.path.join(self.run, "render-long.png").replace("\\", "/")
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        t0 = time.monotonic()
        result, record = long_render(self.client, self.check,
                                     {"file": file, "width": 1920, "height": 1080, "max_seconds": SECONDS})
        t1 = time.monotonic()
        stop.set()
        watcher.join(2)
        self.record["long_render"] = record
        if result is None:
            return
        after = self.state()
        d = data_of(result)
        images = [b for b in result.get("content", []) if b["type"] == "image"]
        preview = base64.b64decode(images[0]["data"]) if images else b""
        try:
            with open(file, "rb") as f:
                written = f.read()
        except OSError:
            written = b""
        pixels = png_pixels(written)
        colours = len({c for row in pixels[2][::16] for c in row[::16]}) if pixels else 0
        self.record["long_render"]["result"] = d
        self.check("wait_for_job gives the render's own result: the PNG at the size asked, its JPEG preview at "
                   "1024 px, the time limit asked (rules D10, S17)",
                   png_size(written) == (1920, 1080) == (d.get("width"), d.get("height"))
                   and jpeg_size(preview) == (1024, 576) and images[0].get("mimeType") == "image/jpeg"
                   and d.get("max_seconds") == SECONDS and d.get("file") == file,
                   {"png": png_size(written), "preview": jpeg_size(preview), "result": d})
        self.check("the picture is not one flat colour", colours > 20, colours)
        self.check(f"Iray rendered for about {SECONDS} s: its Max Time ended it, not the server (rule D10)",
                   SECONDS - 5 <= d.get("seconds", 0) <= SECONDS + 90, d.get("seconds"))
        gaps = [round(b[0] - a[0], 2) for a, b in zip(seen, seen[1:]) if a[0] >= t0 and b[0] <= t1]
        busy = [b for t, _, b in seen if t0 + 10 <= t <= t0 + SECONDS - 5]
        self.check("the presence stayed fresh and said busy during the render (rules D2, M13)",
                   gaps and max(gaps) < 7.5 and busy and all(busy),
                   {"beats": len(seen), "max_gap": max(gaps) if gaps else None, "busy": f"{sum(busy)}/{len(busy)}"})
        self.check("render_image leaves the render settings, the viewport and the undo list as they were (rule D10)",
                   {k: before[k] for k in keys} == {k: after[k] for k in keys} and not after["rendering"],
                   {"before": {k: before[k] for k in keys}, "after": {k: after[k] for k in keys}})

    def main(self):
        try:
            for step in (self.start, self.prepare, self.long):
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
