# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check a tests/daz/undo_clothing.dsa run: undoing a load that fitted clothing leaves no unfitted prop behind, puts the
figure's pose and everything else the enclosing hold recorded back, and leaves the fitted clothing (it is not undoable:
format/SPEC.md "Clothing"); Load from Blender is one undo step; the fit is the loader's usual one.

Run: python -I tests/daz/check_undo_clothing.py work/daz-runs/<run> [--baseline work/daz-runs/<run before a change>]
(exit 0 = every check passed). With --baseline the fit in the hold case must equal that run's (same scene history).
"""

import argparse
import json
import os
import sys

NAME = "DbbUndoSkirt"
FIGURE = "Genesis9"
TOLERANCE = 1e-4  # degrees, cm
FIT_SPREAD = 0.01  # cm: the loader's fit against the reference transfer in another scene (0.0025 measured)


class Checker:
    def __init__(self):
        self.failed = 0

    def check(self, label, ok, detail=None):
        print(("ok   " if ok else "FAIL ") + label + ("" if ok or detail is None else f"\n     {detail}"))
        if not ok:
            self.failed += 1


def load(run):
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        return json.load(f)


def scene_after(base, now):
    """(fitted items, other new nodes, stray bones, the fitted item's bones) that `now` has and `base` had not; a
    bone is stray unless the fitted item is in the scene and it is one of its bones."""
    had = {n["id"] for n in base["nodes"]}
    added = [n for n in now["nodes"] if n["id"] not in had]
    fitted = [n for n in added if not n["bone"] and n["name"] == NAME and n["cls"] == "DzFigure"
              and n["follows"] == FIGURE]
    others = [n for n in added if not n["bone"] and n not in fitted]
    bones = [n for n in added if n["bone"] and fitted and n["skeleton"] == NAME]
    strays = [n for n in added if n["bone"] and n not in bones]
    return fitted, others, strays, bones


def channel_diff(a, b):
    keys = set(a) | set(b)
    return max((abs(a.get(k, 1e9) - b.get(k, -1e9)) for k in keys), default=0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--baseline")
    a = ap.parse_args()
    r = load(a.run)
    c = Checker()
    c.check("the Daz script ran without errors", r.get("ok") and not r.get("errors"), r.get("errors"))
    cases = r.get("cases", {})
    hold, ui, ref = cases.get("hold"), cases.get("ui"), cases.get("reference")
    if not hold or not ui or not ref:
        c.check("every case recorded", False, sorted(cases))
        return 1

    # ---- one hold around a recorded change and the load (DazBlenderMCP's way)
    before, loaded = hold["before"], hold["loaded"]
    result = hold["load"]
    c.check("hold: the package loaded (pose and clothing)", result["ok"] and result["poses"] == 1
            and len(result["clothing"]) == 1, result)
    nbones = result["clothing"][0]["bones"] if result["clothing"] else -1
    fitted, others, strays, bones = scene_after(before, loaded)
    c.check("hold: after the load the fitted item follows Genesis 9, no prop left", len(fitted) == 1 and not others
            and not strays and len(bones) == nbones, {"others": others, "strays": strays[:5]})
    c.check("hold: the pose preset was applied", channel_diff(before["channels"], loaded["channels"]) > 1.0)
    c.check("hold: the load is one undo step", loaded["undoCaption"] == "DazBlenderBridge Test Load"
            and loaded["undoItems"] == before["undoItems"] + 1, [loaded["undoCaption"], loaded["undoItems"]])
    for key in ("undo", "undo2"):
        s = hold[key]
        fitted, others, strays, bones = scene_after(before, s)
        c.check(f"hold {key}: no unfitted prop or other node comes back", not others, others)
        c.check(f"hold {key}: the change recorded before the load is undone (marker X {before['marker']})",
                abs(s["marker"] - before["marker"]) < TOLERANCE, s["marker"])
        d = channel_diff(before["channels"], s["channels"])
        c.check(f"hold {key}: the figure's pose is back as before the load", d < TOLERANCE, f"max {d:.4f} degrees")
        c.check(f"hold {key}: the fitted clothing stays (not undoable), with its own bones and no stray bones",
                len(fitted) == 1 and not strays and len(bones) == nbones,
                {"fitted": len(fitted), "strays": len(strays), "sample": strays[:3], "bones": len(bones)})
    s = hold["redo"]
    fitted, others, strays, bones = scene_after(before, s)
    d = channel_diff(loaded["channels"], s["channels"])
    c.check("hold redo: the change, the pose and the clothing are as after the load",
            abs(s["marker"] - loaded["marker"]) < TOLERANCE and d < TOLERANCE and len(fitted) == 1 and not others
            and not strays, {"marker": s["marker"], "pose": d, "others": others, "strays": len(strays)})

    # ---- Load from Blender
    before, loaded, s = ui["before"], ui["loaded"], ui["undo"]
    c.check("Load from Blender: the load is one undo step named Load from Blender",
            loaded["undoCaption"] == "Load from Blender" and loaded["undoItems"] == before["undoItems"] + 1,
            [loaded["undoCaption"], loaded["undoItems"], before["undoItems"]])
    fitted, others, strays, bones = scene_after(before, s)
    d = channel_diff(before["channels"], s["channels"])
    c.check("Load from Blender undo: the pose is back, the fitted clothing stays, nothing else is left",
            d < TOLERANCE and len(fitted) == 1 and not others and not strays,
            {"pose": d, "fitted": len(fitted), "others": others, "strays": len(strays)})

    # ---- recorded only
    co = cases.get("clothonly")
    if co:
        print(f"info clothing alone through Load from Blender: undo stack {co['before']['undoItems']} -> "
              f"{co['loaded']['undoItems']} items, caption {co['loaded']['undoCaption']!r}")
    nest = cases.get("nesting")
    if nest:
        print(f"info UndoStack.lock() twice, unlock() once: {nest['itemsAfterLockLockUnlock']} undo item(s) after a "
              f"change, {nest['itemsAfterSecondUnlock']} after the second unlock (counted when 0 then 1)")

    # ---- the fit is the loader's usual one
    fit = result["clothing"][0]["fit_error"] if result["clothing"] else None
    want = ref["fit_error"]
    c.check(f"the loader's fit ({fit} cm from where modelled) is within {FIT_SPREAD} cm of the reference transfer's",
            fit is not None and abs(fit - want) < FIT_SPREAD, f"reference {want}")
    if a.baseline:
        base = load(a.baseline)["cases"]["hold"]["load"]["clothing"][0]["fit_error"]
        c.check(f"the loader's fit equals the baseline run's ({base} cm)", fit is not None
                and abs(fit - base) < TOLERANCE, fit)
    print(f"{c.failed} check(s) failed" if c.failed else "all checks passed")
    return 1 if c.failed else 0


if __name__ == "__main__":
    sys.exit(main())
