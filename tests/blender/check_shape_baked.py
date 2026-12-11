# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.1 baseline: each package of tests/daz/probe_shape_baked.dsa (shapes baked, as Ferry exports them
without shape sliders) imported into Blender and its evaluated mesh compared with Daz's.

Run: python -I tools/blender_run.py --version all tests/blender/check_shape_baked.py -- --run work/daz-runs/<run>
Passes when every state is within 0.001 cm of Daz; writes shape-baked-<version>.json into the run folder.
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, evaluated_vertices  # noqa: E402

TOL_CM = 1e-3


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = {k: chunk(v) for k, v in json.load(f)["states"].items()}
    checks, info = {}, {"blender": version}
    for name, state in daz["states"].items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        report = importer.import_package(os.path.join(run, "pkg-" + name), bpy.context)
        body = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
        got = evaluated_vertices(body)
        errs = sorted(max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(got, truth[name]))
        info[name] = {"value": state["value"], "figure_scale": state["figure_scale"], "export_warnings": state["warnings"],
                      "import_warnings": report["warnings"], "max_cm": errs[-1], "median_cm": errs[len(errs) // 2],
                      "over_0.001": sum(e > TOL_CM for e in errs), "vertices": [len(got), len(truth[name])]}
        checks[name] = len(got) == len(truth[name]) and errs[-1] < TOL_CM
    _ext.finish(args, checks, info, os.path.join(run, f"shape-baked-{version}.json"))


main()
