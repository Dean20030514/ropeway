# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 133 acceptance, step 1 of 2: a leaf whose shape is only in the alpha of its colour picture, sent as a
prop, and how much of each place Blender shows (Cycles, transparent film). The lower strip has five even opacities.

Run: cargo xtask blender-run --version all tests/blender/make_leaf.py -- --out work/leaf
Writes <out>/<52 or 53>/: pkg/ (the package), shown.png, and <out>/job.json for tests/daz/leaf.dsa.
"""

import importlib
import json
import os
import shutil
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402

PIXELS, SIDE, GRID = 128, 0.2, 32  # the picture and the renders, the leaf's side (m), the places compared
LEVELS = (0, 64, 128, 191, 255)


def leaf():
    """The picture, bottom row first, 0 to 1: a colour everywhere, the leaf (soft edge, a hole) in the alpha."""
    y, x = (np.mgrid[0:PIXELS, 0:PIXELS] + 0.5) / PIXELS
    px = np.empty((PIXELS, PIXELS, 4))
    px[..., :3] = np.where((np.floor(x * 8) + np.floor(y * 8)) % 2 == 0, 0.35, 0.5)[..., None] * (0.7, 1.0, 0.5)
    edge = 1.0 - np.hypot((x - 0.5) / 0.4, (y - 0.6) / 0.3)
    hole = np.hypot(x - 0.6, y - 0.65) / 0.08 - 1.0
    px[..., 3] = np.clip(np.minimum(edge, hole) * 12.0, 0.0, 1.0)
    for k, level in enumerate(LEVELS):
        px[: PIXELS // 4, k * PIXELS // 5: (k + 1) * PIXELS // 5, 3] = level / 255.0
    return px.astype(np.float32)


def show(scene, path):
    """How much of each place is covered, top row first: the render's alpha, the leaf filling the picture."""
    cam = bpy.data.objects.new("Look", bpy.data.cameras.new("Look"))
    scene.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = "ORTHO", SIDE
    cam.location, cam.rotation_euler = (0.0, -1.0, SIDE / 2), (np.pi / 2, 0.0, 0.0)
    scene.camera, scene.render.engine = cam, "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.pixel_filter_type = 64, False, "BOX"
    scene.render.resolution_x = scene.render.resolution_y = PIXELS
    scene.render.film_transparent, scene.render.filepath = True, path
    scene.render.image_settings.color_mode = "RGBA"
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    alpha = np.array(img.pixels[:], dtype=np.float64).reshape(PIXELS, PIXELS, 4)[::-1, :, 3]
    return blocks(alpha)


def blocks(a):
    n = PIXELS // GRID
    return a.reshape(GRID, n, GRID, n).mean(axis=(1, 3))


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tag = "".join(str(v) for v in bpy.app.version[:2])
    top = os.path.abspath(args["out"])
    out = os.path.join(top, tag)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    props = importlib.import_module(_ext.MODULE + ".props")
    img = bpy.data.images.new("Leaf", PIXELS, PIXELS, alpha=True)
    img.pixels.foreach_set(leaf().reshape(-1))
    img.filepath_raw, img.file_format = os.path.join(out, "Leaf.png"), "PNG"
    img.save()
    mat, bsdf = _props.material("Leaf", Roughness=1.0, **{"Specular IOR Level": 0.0})
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(img.filepath_raw)
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    me = bpy.data.meshes.new("Leaf")
    h = SIDE / 2
    me.from_pydata([(-h, 0, 0), (h, 0, 0), (h, 0, SIDE), (-h, 0, SIDE)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="Map")
    for li, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.uv[li].vector = at
    me.materials.append(mat)
    obj = bpy.data.objects.new("Leaf", me)
    bpy.context.scene.collection.objects.link(obj)
    sent = props.export_props(bpy.context, [obj], "", os.path.join(out, "pkg"))
    info["warnings"] = sent["warnings"]
    checks["nothing_to_say"] = sent["warnings"] == []
    shown = show(bpy.context.scene, os.path.join(out, "shown.png"))
    want = blocks(leaf()[::-1, :, 3].astype(np.float64))
    info["off_from_the_picture"] = float(np.abs(shown - want).max()), float(np.abs(shown - want).mean())
    checks["blender_shows_the_alpha"] = info["off_from_the_picture"][0] < 0.08 and info["off_from_the_picture"][1] < 0.01
    grey = bpy.data.images.new("Levels", PIXELS, PIXELS, is_data=True)  # the opacities as an 8-bit picture
    px = np.ones((PIXELS, PIXELS, 4), dtype=np.float32)
    px[..., :3] = leaf()[..., 3:]
    grey.pixels.foreach_set(px.reshape(-1))
    grey.filepath_raw, grey.file_format = os.path.join(out, "grey8.png"), "PNG"
    grey.save()
    slash = lambda p: p.replace("\\", "/")  # noqa: E731
    with open(os.path.join(top, "uniform.hdr"), "wb") as f:  # radiance 0.75 from everywhere
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 32 +X 64\n" + bytes((192, 192, 192, 128)) * (32 * 64))
    with open(os.path.join(out, "expected.json"), "w", encoding="utf-8") as f:
        json.dump({"manifest": slash(os.path.join(out, "pkg", "manifest.json")), "colours": slash(img.filepath_raw),
                   "grey_8": slash(grey.filepath_raw),
                   "shown": [[round(float(v), 4) for v in row] for row in shown]}, f)
    job = os.path.join(top, "job.json")
    tags = sorted(t for t in os.listdir(top) if os.path.isfile(os.path.join(top, t, "expected.json")))
    with open(job, "w", encoding="utf-8") as f:
        json.dump({"root": slash(top), "hdr": slash(os.path.join(top, "uniform.hdr")), "tags": tags, "pixels": PIXELS,
                   "grid": GRID, "side_cm": SIDE * 100, "levels": [v / 255 for v in LEVELS]}, f)
    _ext.finish(args, checks, info)


main()
