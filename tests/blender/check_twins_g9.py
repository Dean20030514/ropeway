# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 111 acceptance, Blender side: the packages of a tests/daz/twins_g9.dsa run.

Run: cargo xtask blender-run --version all tests/blender/check_twins_g9.py -- --run work/daz-runs/<time>-Twins
Checks, with two Genesis 9 of one shape imported whole and nothing selected (tolerance 0.001 cm for every vertex of both
bodies, against what Daz showed):
  - pkg-both, a pose update of both, puts each pose on its own figure, and pkg-second only changes the second;
  - pkg-renamed, whose figure has another label in Daz since, is refused as before and changes nothing, then goes onto
    the selected figure;
  - negative controls: without the label's rule pkg-both is refused; each figure is off by more than 1 cm against the
    other's pose.
"""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, evaluated_vertices, max_error  # noqa: E402
from _support import load_json  # noqa: E402

TOL_CM = 1e-3


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz, truth = load_json(os.path.join(run, "result.json")), load_json(os.path.join(run, "truth.json"))
    labels = daz["info"]["labels"]
    checks, info = {"daz_run": bool(daz["ok"]) and len(set(labels)) == 2}, {"daz": daz}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()

    def take(name):
        r = importer.import_package(os.path.join(run, name), bpy.context, subdivision=False)
        info[name] = {"warnings": r["warnings"], "error_cm": off(name)}
        return max(info[name]["error_cm"])

    def bodies():
        return [next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name") == "Genesis9"
                     and o["dbb_label"] == label) for label in labels]

    def off(name, order=(0, 1)):
        return [max_error(evaluated_vertices(body), chunk(truth[name][i])) for body, i in zip(bodies(), order)]

    def refused(name):
        try:
            importer.import_package(os.path.join(run, name), bpy.context, subdivision=False)
        except importer.ImportError_ as e:
            info["refused_" + name] = str(e)
            return "select the one" in str(e)
        return False

    checks["whole"] = take("pkg-whole") < TOL_CM
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None
    rule, importer.meant_figures = importer.meant_figures, lambda _context, _figures, _label: []
    checks["negative_without_labels"] = refused("pkg-both") and max(off("pkg-whole")) < TOL_CM
    importer.meant_figures = rule
    checks["both"] = take("pkg-both") < TOL_CM
    crossed = off("pkg-both", (1, 0))
    info["crossed_cm"] = crossed
    checks["negative_crossed"] = min(crossed) > 1.0
    checks["second"] = take("pkg-second") < TOL_CM
    checks["renamed_refused"] = refused("pkg-renamed") and max(off("pkg-second")) < TOL_CM
    bodies()[1].select_set(True)
    checks["renamed_selected"] = take("pkg-renamed") < TOL_CM
    _ext.finish(args, checks, info)


main()
