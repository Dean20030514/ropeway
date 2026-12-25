# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 99 acceptance, Blender side: the packages of a tests/daz/drape_g9.dsa run (Genesis 9 and the dForce LVA
Shirt, simulated in Daz and sent without the animation) against what Daz showed (truth/<name>.json).

Run: cargo xtask blender-run --version all tests/blender/check_drape_g9.py -- --run work/daz-runs/<time>-Drape
Checks: ticked, every vertex of the shirt and the figure within 0.02 cm of Daz at any frame, no animation, and the
result names the shirt; also after an arm was turned with the drape still there; the shirt keeps its shape when the
figure is posed in Blender; negative control: not ticked, the shirt is a centimetre or more off somewhere.
Writes drape-check-<version>.json into the run folder.
"""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _support import load_json  # noqa: E402
from check_sim_g9 import Scene  # noqa: E402

TOL_CM = 0.02
APART_CM = 1.0


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load_json(os.path.join(run, "result.json"))
    figure, shirt = daz["info"]["ids"]["figure"], daz["info"]["ids"]["shirt"]
    checks, info = {}, {"exports": daz["exports"], "simulated": daz["info"]["simulated"]}
    checks["daz_run"] = bool(daz["ok"]) and daz["info"]["simulated"]["state"] == "done"
    checks["asked"] = [daz["exports"][n]["asked"][0] for n in ("plain", "drape", "turned")] == [False, True, True]

    def truth(name):
        return load_json(os.path.join(run, "truth", name + ".json"))

    for name in ("drape", "turned"):
        s = Scene(os.path.join(run, "pkg-" + name))
        rows = {f: s.error(f, truth(name), [figure, shirt]) for f in (-10, 1, 250)}
        info[name] = {"errors_cm": rows, "warnings": s.report["warnings"], "simulated": s.report["simulated"]}
        checks[name + "_as_daz_shows_it"] = all(e <= TOL_CM for e, _ in rows.values())
        checks[name + "_told"] = [x["object"] for x in s.report["simulated"]] == [s.objects[shirt].name] and \
            s.report["animation"] is None and not bpy.data.actions
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    bone = rig.pose.bones["l_upperarm"]
    bone.rotation_mode = "XYZ"
    bone.rotation_euler.x += 0.6
    bpy.context.view_layer.update()
    checks["keeps_its_shape"] = s.error(1, truth("turned"), [shirt])[0] <= TOL_CM < s.error(1, truth("turned"), [figure])[0]
    plain = Scene(os.path.join(run, "pkg-plain"))
    info["plain"] = plain.error(1, truth("drape"), [shirt])
    checks["negative_not_ticked"] = info["plain"][0] >= APART_CM and not plain.report["simulated"]
    _ext.finish(args, checks, info, os.path.join(run, f"drape-check-{bpy.app.version_string}.json"))


main()
