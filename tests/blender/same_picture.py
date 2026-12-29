# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 122 acceptance, Blender side: the packages tests/daz/same_picture.dsa sent with the one tick, imported
into Blender's own new file as the request says and rendered after the click on "Render with Cycles", against Iray's
pictures of what the viewport showed. The second package, sent through another camera, takes the place of the first's
cameras and lights. The boxes are shaded flat here, as Daz Studio's materials (Angle 89.9) have them: an import smooths
every mesh over its edges, and this is about lights, cameras and exposure. Negative control: with the new file's own cube
and light back the pictures differ.

Run: cargo xtask blender-run --version all tests/blender/same_picture.py -- --run work/daz-runs/<SamePicture run>
"""

import importlib
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

BLOCK = 20  # pixels: single samples' noise is not what this is about


def blocks(path):
    """The picture as means of its blocks, 0 to 255."""
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    p = np.array(image.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., :3] * 255
    return p.reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK, 3).mean((1, 3))


def main():
    run = os.path.abspath(_ext.script_args()["run"])
    version = ".".join(map(str, bpy.app.version[:2]))
    checks, info = {}, {}
    bpy.ops.wm.read_factory_settings()
    _ext.install()
    link = importlib.import_module(f"{_ext.MODULE}.link")
    scene = bpy.context.scene

    def take(name):
        with open(os.path.join(run, f"mail{name}", "unsent", "blender.json"), encoding="utf-8") as f:
            request = json.load(f)
        ok, message, warnings = link.import_request({"manifest": request["manifest"], "options": request["options"]})
        info[f"said{name}"] = [message, warnings]
        return ok

    def picture(name):
        for o in scene.objects:
            if o.type == "MESH":
                o.data.shade_flat()
        scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", 128, False
        scene.render.filepath = os.path.join(run, f"cycles{name}-{version}.png")
        bpy.ops.render.render(write_still=True)
        return blocks(scene.render.filepath)

    def off(ours, name):
        """Mean and largest difference of the blocks, in steps of 255."""
        d = np.abs(ours - blocks(os.path.join(run, f"iray{name}.png"))).max(2)
        return [round(float(d.mean()), 2), round(float(np.percentile(d, 99)), 2), round(float(d.max()), 2)]

    def have():
        return sorted(o.name for o in scene.objects if "dbb_light" in o or "dbb_camera" in o)

    checks["imported"] = take("")
    checks["one_click"] = bpy.ops.scene.dbb_use_cycles() == {"FINISHED"}
    first = have()
    checks["through_the_view"] = scene.camera.name == "Daz View" and first == ["Daz View", "Fill", "Key", "Shot"]
    info["off"] = {"view": off(picture(""), "")}
    checks["like_iray"] = info["off"]["view"][0] < 4 and info["off"]["view"][1] < 12
    own = [bpy.data.objects[n] for n in ("Cube", "Light")]
    for o in own:
        o.hide_render = False
    info["off"]["with_the_new_files_own"] = off(picture("-own"), "")
    checks["negative_the_new_files_own_show"] = info["off"]["with_the_new_files_own"][1] > 3 * info["off"]["view"][1]
    for o in own:
        o.hide_render = True

    checks["again"] = take("-shot")
    info["have"] = have()
    checks["once_each"] = info["have"] == first and scene.camera.name == "Shot"
    for o in scene.objects:  # the first package's boxes are in the same places as the second's
        if o.type == "MESH" and o.name.endswith(".001"):
            o.hide_render = True
    info["off"]["shot"] = off(picture("-shot"), "-shot")
    checks["like_iray_again"] = info["off"]["shot"][0] < 4 and info["off"]["shot"][1] < 12
    _ext.finish(_ext.script_args(), checks, info)


main()
