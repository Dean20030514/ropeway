# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check a tests/daz/undo_timeline.dsa run: one undo after loading an animated package gives back the frame rate,
animation range, play range and current time from before; redo gives the loaded timeline again; Load from Blender is
one undo step; with the loader from before the fix (the "old" case, if run) the undone play range is wrong.

Run: python -I tests/daz/check_undo_timeline.py work/daz-runs/<run>   (exit 0 = every check passed)
"""

import json
import os
import sys

KEYS = ("step", "anim", "play", "time")


def main(run):
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        result = json.load(f)
    failed = 0

    def check(label, ok, detail=None):
        nonlocal failed
        print(("ok   " if ok else "FAIL ") + label + ("" if ok or detail is None else f"\n     {detail}"))
        failed += not ok

    def same(a, b):
        return {k: a[k] for k in KEYS} == {k: b[k] for k in KEYS}

    def show(t):
        return {k: t[k] for k in KEYS}

    check("script ran without errors", result.get("ok") and not result.get("errors"), result.get("errors"))
    cases = result.get("cases", {})
    base = result["base"]
    hold = cases.get("hold")
    if hold:
        tl = hold["load"]["timeline"]
        step = round(4800 / tl["fps"])
        want = {"step": step, "anim": [tl["start_frame"] * step, (tl["start_frame"] + tl["frame_count"] - 1) * step],
                "play": [tl["start_frame"] * step, (tl["start_frame"] + tl["frame_count"] - 1) * step],
                "time": tl["current_frame"] * step}
        check("hold: started from the base timeline", same(hold["before"], base), show(hold["before"]))
        check("hold: loaded the package's timeline", hold["load"]["ok"] and same(hold["loaded"], want),
              (show(hold["loaded"]), want))
        check("hold: the load is one undo step", hold["loaded"]["undoItems"] == 1, hold["loaded"]["undoItems"])
        check("hold: undo gives the timeline back", hold["undo"]["done"] and same(hold["undo"], base),
              show(hold["undo"]))
        check("hold: redo loads it again", hold["redo"]["done"] and same(hold["redo"], want), show(hold["redo"]))
        check("hold: undo again gives it back", hold["undo2"]["done"] and same(hold["undo2"], base),
              show(hold["undo2"]))
    else:
        check("hold case recorded", False)
    ui = cases.get("ui")
    if ui:
        check("ui: Load from Blender loaded the package's timeline", not same(ui["loaded"], base), show(ui["loaded"]))
        check("ui: one undo step", ui["loaded"]["undoItems"] == 1, ui["loaded"]["undoItems"])
        check("ui: undo gives the timeline back", ui["undo"]["done"] and same(ui["undo"], base), show(ui["undo"]))
    else:
        check("ui case recorded", False)
    old = cases.get("old")
    if old is not None:
        check("negative control: the old loader's undo does not give the timeline back",
              old["undo"]["done"] and not same(old["undo"], base), show(old["undo"]))
    print("all passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
