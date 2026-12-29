# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 113 acceptance, Blender side: a tests/daz/light_compare.dsa run on the job of
`cargo xtask accept make-job light <folder> --tones`: swatches of known radiance on the dome, rendered by Iray under five
settings of Daz's tone mapping, each sent as a package.

  blender -b --python tests/blender/tone_compare.py -- --run work/daz-runs/<run> --result <json>
  (run by `cargo xtask blender-run`)

Checks, in 8-bit values of the rendered pictures:
  - Iray's picture is within FORMULA of the formula in platform-facts.md "Tone mapping", written out here, on every
    swatch;
  - Blender's, rendered by Cycles as the import set the scene up, is within GREY of Iray's on every grey; where no curve is
    laid (Daz Studio 6's own settings), on those of 0.05 and more, and within DARK below;
  - colours: the average is recorded, and within COLOUR;
  - negative control: with the view back at AgX the greys are off by more than 5 times GREY.
"""

import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)

FORMULA, GREY, DARK, COLOUR = 2.0, 3.0, 6.5, 10.0


def formula(rgb, tm):
    burn, crush, gamma = tm["Burn Highlights"], tm["Crush Blacks"], tm["Gamma"]
    c = [x * (1.0 + burn * x) / (1.0 + x) for x in rgb]
    i = (0.212671 * c[0] + 0.715160 * c[1] + 0.072169 * c[2]) ** 0.5
    if i < 1.0:
        c = [x * i + x ** (1.0 + 2.0 * crush) * (1.0 - i) for x in c]
    return [255.0 * min(1.0, max(0.0, x)) ** (1.0 / gamma) for x in c]


def swatches(path, shot):
    """The mean 8-bit value of the middle of every swatch."""
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1, :, :3].astype(np.float64) * 255.0
    reach = 18.0 / shot["camera"]["focal"]  # half the frame's width over the focal length
    out = []
    for s in shot["swatches"]:
        right, up = math.radians(s["right"]), math.radians(s["up"])
        x, y = math.tan(right) / reach, math.tan(up) / math.cos(right) / reach
        cx, cy = round((x + 1.0) / 2.0 * w), round((1.0 - y) / 2.0 * h)
        out.append(px[cy - 4:cy + 4, cx - 4:cx + 4].reshape(-1, 3).mean(axis=0))
    return np.array(out)


def rendered(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    with open(os.path.join(run, "job.json"), encoding="utf-8") as f:
        shots = {s["group"]: s for s in json.load(f)["shots"]}
    with open(os.path.join(run, "truth.json"), encoding="utf-8") as f:
        truth = json.load(f)["shots"]
    checks, info = {"every_shot": sorted(shots) == sorted(t["group"] for t in truth) and len(shots) == 5}, {}
    for t in truth:
        name, shot = t["group"], shots[t["group"]]
        exposed = np.array([s["exposed"] for s in shot["swatches"]])
        grey = np.ptp(exposed, axis=1) == 0.0
        iray = swatches(os.path.join(run, t["file"]), shot)
        want = np.array([formula(c, t["tonemapper_final"]) for c in exposed])
        off = np.abs(iray - want).max(axis=1)

        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        scene = bpy.context.scene
        report = importer.import_package(os.path.join(run, t["package"]), bpy.context)
        scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 4
        scene.cycles.use_denoising = False
        scene.render.resolution_x = scene.render.resolution_y = t["size"]
        scene.render.resolution_percentage, scene.render.dither_intensity = 100, 0.0
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        path = os.path.join(run, f"tones-{version}-{name}.png")
        rendered(scene, path)
        got = np.abs(swatches(path, shot) - iray)
        bright = grey & (exposed[:, 0] >= 0.05)
        view = scene.view_settings
        curve = view.use_curve_mapping
        view.view_transform, view.use_curve_mapping = "AgX", False
        rendered(scene, os.path.join(run, f"tones-{version}-{name}-agx.png"))
        agx = np.abs(swatches(os.path.join(run, f"tones-{version}-{name}-agx.png"), shot) - iray)
        info[name] = {"curve": curve, "iray_formula": round(float(off.max()), 2),
                      "greys": round(float(got[bright].max()), 2), "dark_greys": round(float(got[grey].max()), 2),
                      "colours": [round(float(got[~grey].mean()), 2), round(float(got[~grey].max()), 2)],
                      "agx_greys": round(float(agx[bright].max()), 2), "agx_colours": round(float(agx[~grey].mean()), 2),
                      "warnings": report["warnings"]}
        checks[f"{name}_iray_is_the_formula"] = float(off.max()) <= FORMULA
        checks[f"{name}_greys"] = float(got[grey].max()) <= GREY if curve else \
            float(got[bright].max()) <= GREY and float(got[grey].max()) <= DARK
        checks[f"{name}_colours"] = float(got[~grey].mean()) <= COLOUR
        checks[f"{name}_negative_agx"] = float(agx[bright].max()) > 5 * GREY
    checks["a_curve_but_for_daz6"] = [n for n, i in info.items() if not i["curve"]] == ["tone-daz6"]
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info, os.path.join(run, f"tone-compare-{version}.json"))


main()
