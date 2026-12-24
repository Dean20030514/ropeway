# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2: Blender's own light units in Cycles, measured as `accept daz-check light-fit` measures Iray's: a grey
diffuse plane (albedo 0.5) under a uniform world of strength 1 (calib) and under one light each, E = pi * plane /
calib (W/m^2 in world units), against what the light's power was meant to give:
  point and sphere: P / (4 pi d^2); spot (centre): the same; sun: its strength; area lights (normalized, one-sided):
  radiance P / (pi A), on-axis irradiance from the exact form factor. Also each light temperature's colour (luminance 1).

Run: cargo xtask blender-run --version all tests/blender/light_units.py -- --out work/light-units
Writes <out>/light-units-<version>.json. It reports, the caller compares: its one check is that every case rendered.
The plane patch (6x6 px, about 0.3 m deep at 1 m) reads point and area lights a few percent low at 1 m (as the
1/d^2 and cos terms vary across it); compare at 2 m, or with a model that integrates over the patch.
"""

import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

SIZE = 48
SAMPLES = 256


def rect_irradiance(w, h, d, n=200):
    xs = (np.arange(n) + 0.5) / n * w - w / 2.0
    ys = (np.arange(n) + 0.5) / n * h - h / 2.0
    x, y = np.meshgrid(xs, ys)
    r2 = x * x + y * y + d * d
    return float((d * d / (r2 * r2)).sum() * (w / n) * (h / n))


def centre(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[:, :, :3].astype(np.float64)
    c = px[h // 2 - 3:h // 2 + 3, w // 2 - 3:w // 2 + 3].reshape(-1, 3).mean(axis=0)
    return [float(v) for v in c]


def lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def main():
    args = _ext.script_args()
    out = os.path.abspath(args["out"])
    os.makedirs(out, exist_ok=True)
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    world = bpy.data.worlds.new("dbbUnits")
    if not world.node_tree:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    scene.world = world
    bpy.ops.mesh.primitive_plane_add(size=20.0)
    plane = bpy.context.object
    mat = bpy.data.materials.new("dbbGrey")
    if not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (0.5, 0.5, 0.5, 1.0)
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(diff.outputs["BSDF"], outn.inputs["Surface"])
    plane.data.materials.append(mat)
    cam = bpy.data.objects.new("dbbCam", bpy.data.cameras.new("dbbCam"))
    scene.collection.objects.link(cam)
    cam.location = (0.0, -3.0, 1.5)
    direction = Vector((0.0, 0.0, 0.0)) - Vector(cam.location)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    def shot(name):
        path = os.path.join(out, f"units-{version}-{name}.exr")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return centre(path)

    bg.inputs["Strength"].default_value = 1.0
    calib = lum(shot("calib"))
    bg.inputs["Strength"].default_value = 0.0
    res = {"version": version, "calib": calib, "lights": {}, "temperature": {}}

    def light(name, kind, energy, height=1.0, **attrs):
        data = bpy.data.lights.new(name, kind)
        data.energy = energy
        for k, v in attrs.items():
            setattr(data, k, v)
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = (0.0, 0.0, height)  # pointing down its -Z, as made
        return obj

    cases = [
        ("point", "POINT", 10.0, 1.0, {"shadow_soft_size": 0.0}, lambda d: 10.0 / (4 * math.pi * d * d)),
        ("point-2m", "POINT", 10.0, 2.0, {"shadow_soft_size": 0.0}, lambda d: 10.0 / (4 * math.pi * d * d)),
        ("sphere", "POINT", 10.0, 1.0, {"shadow_soft_size": 0.15}, lambda d: 10.0 / (4 * math.pi * d * d)),
        ("spot", "SPOT", 10.0, 1.0, {"spot_size": math.radians(60.0), "spot_blend": 0.0, "shadow_soft_size": 0.0},
         lambda d: 10.0 / (4 * math.pi * d * d)),
        ("sun", "SUN", 1.0, 1.0, {"angle": 0.0}, lambda _d: 1.0),
        ("square", "AREA", 10.0, 1.0, {"shape": "SQUARE", "size": 0.2},
         lambda d: 10.0 / (math.pi * 0.04) * rect_irradiance(0.2, 0.2, d)),
        ("rectangle", "AREA", 10.0, 1.0, {"shape": "RECTANGLE", "size": 0.6, "size_y": 0.2},
         lambda d: 10.0 / (math.pi * 0.12) * rect_irradiance(0.6, 0.2, d)),
        ("disk", "AREA", 10.0, 1.0, {"shape": "DISK", "size": 0.4},
         lambda d: 10.0 / (math.pi * math.pi * 0.04) * math.pi * 0.04 / (0.04 + d * d)),
    ]
    for name, kind, energy, height, attrs, expect in cases:
        obj = light(name, kind, energy, height, **attrs)
        e = math.pi * lum(shot(name)) / calib
        res["lights"][name] = {"E": e, "expected": expect(height), "ratio": e / expect(height)}
        bpy.data.objects.remove(obj)
    has_temp = hasattr(bpy.types.Light, "bl_rna") and "temperature" in bpy.types.Light.bl_rna.properties
    res["has_temperature"] = has_temp
    for t in (2700.0, 4000.0, 6500.0, 9000.0):
        obj = light(f"temp{int(t)}", "POINT", 10.0, 1.0, shadow_soft_size=0.0)
        if has_temp:
            obj.data.use_temperature = True
            obj.data.temperature = t
            res["temperature"][str(int(t))] = {"temperature_color": list(obj.data.temperature_color)}
        c = shot(f"temp{int(t)}")
        res["temperature"].setdefault(str(int(t)), {})["rgb"] = [v / lum(c) for v in c]
        bpy.data.objects.remove(obj)
    path = os.path.join(out, f"light-units-{version}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))
    _ext.finish(args, {"rendered": len(res["lights"]) == len(cases)}, {"out": path})


main()
