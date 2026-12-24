# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 84 acceptance, Blender side: the packages of a tests/daz/simulate_g9.dsa run (Genesis 9 and the dForce
LVA Shirt, dForce run by the export) against what Daz showed (truth/<name>-<f>.json).

Run: cargo xtask blender-run --version all tests/blender/check_simulate_g9.py -- --run work/daz-runs/<time>-Simulate
Checks (tolerance 0.001 cm):
  1. the Daz run: no errors, nothing in the scene changed by any export; with nothing to simulate a warning and a package
     as always; a blown up simulation exports nothing; `simulation` right after `simulate` gives the same cache;
  2. the pose: the shirt as dForce left it at every frame of a scene that keeps its frames, rate and no action, the rest of
     the family where Daz has it; the same for the package of Send to Blender.dsa under an open progress window;
  3. the motion: every vertex of the shirt at every frame of the play range, the family at the frames Daz recorded;
  4. negative controls: the pose without the simulation is off by a centimetre or more somewhere, the motion's cache one
     frame late by more than 10 times the tolerance.
Writes simulate-check-<version>.json into the run folder.
"""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _support import load_json  # noqa: E402
from check_sim_g9 import NEGATIVE, TOL_CM, Scene, same_files  # noqa: E402
from dbb_format import package  # noqa: E402

APART_CM = 1.0
AT = (-10, 1, 250)  # frames of the Blender scene a still is looked at


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load_json(os.path.join(run, "result.json"))
    shirt, family = daz["info"]["shirt"]["id"], daz["info"]["family"]
    exports = daz["exports"]
    version = bpy.app.version_string
    checks, info = {}, {"blender": version, "exports": exports, "daz": daz["info"], "daz_timings": daz["timings"]}

    def folder(name):
        return os.path.join(run, "pkg-" + name)

    def truth(name, f=0):
        return load_json(os.path.join(run, "truth", f"{name}-{f}.json"))

    def caches(name):
        return {r["id"]: r["cache"]["frame_count"] for r in package.read_package(folder(name)).object_list()
                if r.get("cache")}

    # --- the Daz run
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"]
    checks["daz_left_as_it_was"] = len(daz["same"]) == len(exports) and not any(daz["same"].values())
    checks["nothing_to_simulate"] = any(w.startswith("nothing to simulate") for w in exports["none"]["warnings"]) and \
        exports["none"]["simulation"] is None and not caches("none")
    for name in ("blown", "anim-blown"):
        e = exports[name]
        checks[name + "_refused"] = not e["ok"] and not os.path.exists(folder(name)) and \
            "the dForce simulation blew up" in e["warnings"][-1]
    checks["caches"] = {n: caches(n) for n in ("posed", "still", "asis", "action", "anim")} == {
        "posed": {}, "still": {shirt: 1}, "asis": {shirt: 1}, "action": {shirt: 1},
        "anim": {shirt: daz["info"]["timeline"]["last"] + 1}}
    checks["told"] = all(exports[n]["simulation"]["ran"] == (n != "asis") for n in ("still", "asis", "anim"))
    checks["simulation_alone_same_cache"] = same_files(folder("still"), folder("asis"), "cache")

    # --- the pose
    for name in ("still", "action"):
        s = Scene(folder(name))
        scene, rows = bpy.context.scene, {}
        t = truth(name)
        for f in AT:
            rows[f] = s.error(f, t, [i for i in family if i in t["vertices"]])
        info[name] = {"errors_cm": rows, "warnings": s.report["warnings"], "simulated": s.report["simulated"],
                      "import_s": s.seconds}
        checks[name + "_at_every_frame"] = all(e <= TOL_CM for e, _where in rows.values())
        checks[name + "_no_animation"] = s.report["animation"] is None and not bpy.data.actions and \
            [x["object"] for x in s.report["simulated"]] == [s.objects[shirt].name] and \
            (scene.frame_start, scene.frame_end, scene.render.fps) == (1, 250, 24)
    posed = Scene(folder("posed"))
    info["posed"] = {"as_posed": posed.error(1, truth("posed"), family), "as_simulated": posed.error(1, truth("still"),
                                                                                                      [shirt])}
    checks["posed_as_daz"] = info["posed"]["as_posed"][0] <= TOL_CM
    checks["negative_not_simulated"] = info["posed"]["as_simulated"][0] >= APART_CM

    # --- the motion
    tl = daz["info"]["timeline"]
    frames = list(range(tl["first"], tl["last"] + 1))
    truths = {f: truth("anim", f) for f in frames}
    s = Scene(folder("anim"))
    rows, worst = s.worst(truths, lambda f: family if f in tl["whole"] else [shirt])
    info["anim"] = {"worst": worst, "errors_cm": rows, "warnings": s.report["warnings"], "import_s": s.seconds}
    checks["anim_every_frame"] = len(rows) == len(frames) and worst[0] <= TOL_CM
    cache = s.objects[shirt].modifiers[0]
    cache.frame_start -= 1.0  # one frame late
    _, late = s.worst({f: truths[f] for f in frames[1:]}, lambda f: [shirt])
    info["anim"]["negative_one_frame_late"] = late
    checks["negative_one_frame_late"] = late[0] > NEGATIVE

    _ext.finish(args, checks, info, os.path.join(run, f"simulate-check-{version}.json"))


main()
