# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 115 acceptance on real figures: the pictures painted for Unity and Unreal against the materials they stand for
(test_engine_textures_synth.py: single pixels of generated ones).

Run: cargo xtask blender-run --version all tests/blender/check_engine_textures.py -- --packages <folder>[;<folder>...]
     [--out <folder for the files>] [--size 2048] [--targets UNITY,UNREAL] [--samples 64]
Each package (tests/daz/skin_g9.dsa) is imported, stood at rest without subdivision and rendered with Cycles from three
sides under one light; then its FBX file, read back by Blender, with materials made from the pictures as the .materials.json
file says (`_engine.painted_material`), in the same place. Two comparisons, in 8-bit steps over the figure's own pixels:
  - `whole`: against the materials as they are: what is lost with the pictures (skin's scattering, the second gloss) is in it;
  - `plain`: against the materials without what a picture cannot have, so that what is left is the painting's own error.
Negative controls: without the normal pictures, and with green the wrong way round, `plain` is WORSE times as far off or
more. Against `whole` neither shows: what is lost with the pictures is ten times as much.
Recorded: the seconds of painting and the most memory Blender used.
"""

import ctypes
import importlib
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402

# 8-bit steps, on average over the figure. Measured: plain 0.73 (Genesis 9 in clothes) and 0.35 (Genesis 8 Female), whole
# 13.8 and 10.1 (of that 2.8 and 4.3 the scattering, the rest the strength of the gloss)
LIMIT = {"whole": 16.0, "plain": 0.9}
WORSE = 1.25  # measured 1.38 to 1.77
SIDES = {"front": (0.35, -1.0, 0.0, 1.0), "face": (0.15, -1.0, 0.02, 0.24), "back": (-0.5, 1.0, 0.1, 1.0)}
WIDTH, HEIGHT = 420, 640
# what pictures do not hold, as the Principled BSDF has it by itself
SCATTERING = {"Subsurface Weight": 0.0}
GLOSS = {"Coat Weight": 0.0, "Sheen Weight": 0.0, "Specular IOR Level": 0.5, "IOR": 1.5, "Specular Tint": (1.0, 1.0, 1.0, 1.0),
         "Diffuse Roughness": 0.0, "Anisotropic": 0.0, "Thin Film Thickness": 0.0}


def peak_gb():
    """The most memory this process had (Windows)"""
    if os.name != "nt":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "page", "peak_page")]

    c = Counters()
    c.cb = ctypes.sizeof(c)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.K32GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb)
    return round(c.peak / 2 ** 30, 2)


def stage(scene, samples, low, high):
    """Lights and a camera for a figure between `low` and `high`; {side: where the camera goes}"""
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.seed = samples, False, 1
    scene.render.resolution_x, scene.render.resolution_y, scene.render.film_transparent = WIDTH, HEIGHT, True
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("stage")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.25, 0.25, 1.0)
    for i, (angle, strength) in enumerate(((60, 3.0), (-75, 2.0), (170, 2.0))):
        light = bpy.data.objects.new(f"sun {i}", bpy.data.lights.new(f"sun {i}", "SUN"))
        light.data.energy, light.data.angle = strength, 0.05
        light.rotation_euler = (math.radians(68), 0.0, math.radians(angle))
        scene.collection.objects.link(light)
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    middle, tall = (low + high) / 2, high.z - low.z
    places = {}
    for side, (x, y, z, share) in SIDES.items():
        at = Vector((middle.x, middle.y, high.z - tall * share / 2 - 0.0))
        towards = Vector((x, y, z)).normalized()
        places[side] = (at + 5.0 * towards, towards.to_track_quat("Z", "Y").to_euler(), tall * share * 1.05)
    return cam, places


def render(scene, cam, places, folder, tag):
    out = {}
    for side, (at, turn, size) in places.items():
        cam.location, cam.rotation_euler, cam.data.ortho_scale = at, turn, size
        scene.render.filepath = os.path.join(folder, f"{tag}-{side}.png")
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(scene.render.filepath)
        p = np.empty(4 * WIDTH * HEIGHT, dtype=np.float32)
        image.pixels.foreach_get(p)
        bpy.data.images.remove(image)
        out[side] = p.reshape(-1, 4) * 255.0
    return out


def difference(a, b):
    """{side: the mean difference in 8-bit steps over what both show}"""
    out = {}
    for side in a:
        both = (a[side][:, 3] > 250) & (b[side][:, 3] > 250)
        out[side] = round(float(np.abs(a[side][both, :3] - b[side][both, :3]).mean()), 3)
    return out


def made_plain(objs, values):
    """Give every Principled BSDF of the materials of `objs` these `values`"""
    for mat in {s.material for o in objs for s in o.material_slots if s.material is not None}:
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                for name, v in values.items():
                    for link in list(n.inputs[name].links):
                        mat.node_tree.links.remove(link)
                    n.inputs[name].default_value = v


def main():
    args = _ext.script_args()
    size, samples = int(args.get("size", 2048)), int(args.get("samples", 64))
    checks, info = {}, {"limit": LIMIT}
    out = os.path.abspath(args.get("out") or tempfile.mkdtemp(prefix="dbb-textures-"))
    os.makedirs(out, exist_ok=True)
    for folder in args["packages"].split(";"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        engine = importlib.import_module(_ext.MODULE + ".engine")
        bake = importlib.import_module(_ext.MODULE + ".arkit_bake")
        name = "-".join(os.path.normpath(folder).split(os.sep)[-2:])
        report = importer.import_package(os.path.abspath(folder), bpy.context)
        scene = bpy.context.scene
        rig = bpy.data.objects[sorted(report["armatures"].values())[0]]
        objs = [o for o in bake.members(rig) if o.data.polygons and o.visible_get() and not o.hide_render]
        with E.Shown(rig, objs) as shown:
            shown.rest()
            files = {}
            for target in args.get("targets", "UNITY,UNREAL").split(","):
                before = E.snapshot(bpy.context)
                files[target] = r = engine.export(bpy.context, rig, os.path.join(out, f"{name}-{target}.fbx"), target,
                                                  correctives=False, arkit=False, textures=size)
                checks[f"{name} {target}: nothing changed"] = not E.changed(before, E.snapshot(bpy.context))
                info[f"{name} {target}"] = {k: r[k] for k in ("materials", "largest_texture", "seconds", "painting_seconds",
                                                              "warnings")}
                info[f"{name} {target}"]["peak memory, GB"] = peak_gb()
            for o in objs:
                for m in o.modifiers:
                    m.show_render = m.type == "ARMATURE"
            corners = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
            low, high = (Vector(f(c[i] for c in corners) for i in range(3)) for f in (min, max))
            for o in list(scene.objects):
                o.hide_render = o not in objs
            cam, places = stage(scene, samples, low, high)
            whole = render(scene, cam, places, out, f"{name}-whole")
            made_plain(objs, SCATTERING)
            info[f"{name}: lost with the scattering"] = difference(whole, render(scene, cam, places, out, f"{name}-still"))
            made_plain(objs, GLOSS)
            plain = render(scene, cam, places, out, f"{name}-plain")
            scene.cycles.seed = 2
            info[f"{name}: noise alone"] = difference(plain, render(scene, cam, places, out, f"{name}-noise"))
            scene.cycles.seed = 1  # the same noise in both pictures of a comparison mostly cancels out
            for o in objs:
                o.hide_render = True
            for target, r in files.items():
                before = set(bpy.data.objects)
                bpy.ops.wm.fbx_import(filepath=r["path"], use_anim=False)
                back = [o for o in bpy.data.objects if o not in before]
                data = E.load(r["pictures"])
                for kind in ("painted", "no normal", "green the wrong way"):
                    E.dress(back, data, r["path"], normal=kind != "no normal", flip=kind == "green the wrong way")
                    now = render(scene, cam, places, out, f"{name}-{target}-{kind.replace(' ', '-')}")
                    against = info.setdefault(f"{name} {target} {kind}", {})
                    against["plain"], against["whole"] = difference(plain, now), difference(whole, now)
                    mean = {k: sum(v.values()) / len(v) for k, v in against.items()}
                    against["mean"] = {k: round(v, 3) for k, v in mean.items()}
                    if kind == "painted":
                        painted = mean["plain"]
                        for k, v in mean.items():
                            checks[f"{name} {target}: {k}"] = v <= LIMIT[k]
                    else:
                        checks[f"{name} {target}: negative: {kind}"] = mean["plain"] > WORSE * painted
                for o in back:
                    bpy.data.objects.remove(o)
    _ext.finish(args, checks, info, os.path.join(out, f"check-textures-{bpy.app.version_string}.json"))


main()
