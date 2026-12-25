# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 100 acceptance, Blender side: the packages of a tests/daz/looks_g9.dsa run. Genesis 9 with its shirt and
shorts is imported, one skin material is edited, and what Daz Studio asked for then is done as link.py does it.

Run: cargo xtask blender-run --version all tests/blender/check_looks_g9.py -- --run work/daz-runs/<time>-Looks
Checks: the figure rendered after an update looks as a whole import of the same package does, but for the edited material
(negative control: before the update it does not); that one stays and is named; names, users and the number of materials
and pictures stay; Blender 5.3 updates the file Blender 5.2 saved the same way.
Recorded: seconds, and the size of what looks.py keeps. Pictures and looks-check-<version>.json go into the run folder.
"""

import importlib
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _support import load_json  # noqa: E402
from mathutils import Vector  # noqa: E402

EDITED = "Arms"  # the surface edited in Blender
SAME, OTHER = 0.004, 0.02  # mean difference of the pixels (0 to 1) that is noise, and that is not


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    daz = load_json(os.path.join(run, "result.json"))
    requests = daz["info"]["requests"]
    checks = {"daz_run": bool(daz["ok"]) and [requests[k]["options"] for k in ("first", "materials", "both")] == [
        {}, {"update_materials": True}, {"update_figure": True, "update_materials": True}]}
    info = {"set": daz["info"]["set"]}

    def start(blend=None):
        if blend:
            bpy.ops.wm.open_mainfile(filepath=blend)
        else:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        _ext.install()
        return importlib.import_module(_ext.MODULE + ".link")

    def ask(link, name, options=None):
        t = time.perf_counter()
        ok, message, warnings = link.import_request(
            requests[name] if options is None else dict(requests[name], options=options))
        info.setdefault(name + ("" if options is None else "_whole"), []).append(
            [round(time.perf_counter() - t, 2), message, warnings])
        return ok, message, warnings

    def material(name):
        """The figure's own material `name` (its shells and clothing may have one of that name too)."""
        body = next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id") == daz["info"]["ids"]["figure"])
        return next(m for m in body.data.materials if m.get("dbb_material") == name)

    def edit():
        bsdf = next(n for n in material(EDITED).node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        for link in list(bsdf.inputs["Base Color"].links):
            material(EDITED).node_tree.links.remove(link)
        bsdf.inputs["Base Color"].default_value = (0.9, 0.7, 0.05, 1.0)

    def picture(name):
        """The figure from the front, as an array of its pixels: rows, columns, RGBA."""
        scene = bpy.context.scene
        body = next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id") == daz["info"]["ids"]["figure"])
        corners = [body.matrix_world @ Vector(c) for c in body.bound_box]
        middle = sum(corners, Vector()) / 8
        for o in [o for o in bpy.data.objects if o.name.startswith("Looks ")]:
            bpy.data.objects.remove(o)
        cam = bpy.data.objects.new("Looks camera", bpy.data.cameras.new("Looks camera"))
        cam.data.type, cam.data.ortho_scale = "ORTHO", 2.0
        cam.location, cam.rotation_euler = (middle.x, middle.y - 5, middle.z), (np.pi / 2, 0, 0)
        sun = bpy.data.objects.new("Looks sun", bpy.data.lights.new("Looks sun", "SUN"))
        sun.data.energy, sun.rotation_euler = 3.0, (0.9, 0.1, 0.4)
        for o in (cam, sun):
            scene.collection.objects.link(o)
        scene.camera, scene.world = cam, None
        scene.render.engine = "CYCLES"
        scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", 16, False
        scene.cycles.seed = 1
        scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 240, 400, 100
        scene.render.film_transparent = True
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = os.path.join(run, f"{name}-{version}.png")
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(scene.render.filepath)
        px = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(400, 240, 4)

    def apart(a, b):
        """The mean difference of two pictures where either shows the figure."""
        seen = (a[..., 3] > 0.5) | (b[..., 3] > 0.5)
        return float(np.abs(a - b)[seen][:, :3].mean())

    def files():
        return len([i for i in bpy.data.images if i.type != "RENDER_RESULT"])  # Blender's own, once it rendered

    def blocks():
        return sorted((m.name, m.users) for m in bpy.data.materials), files()

    def updated(label, link, before):
        """The two updates on the scene there is, each against a whole import of its package with the same edit."""
        for name in ("materials", "both"):
            was = blocks()
            ok, message, warnings = ask(link, name)
            checks[f"{label}_{name}_done"] = ok and message.startswith("Blender updated ")
            checks[f"{label}_{name}_names_the_edited"] = [w for w in warnings if "you edited" in w] != [] and all(
                EDITED in w for w in warnings if "you edited" in w)
            # the shirt's picture goes with the last material that showed it
            checks[f"{label}_{name}_in_place"] = blocks()[0] == was[0] and blocks()[1] == pictures[name]
            now = picture(f"{label}-{name}")
            rows[label, name] = apart(now, wanted[name]), apart(before, wanted[name])
            checks[f"{label}_{name}_as_imported"] = rows[label, name][0] <= SAME
            checks[f"{label}_{name}_not_before"] = rows[label, name][1] >= OTHER
            before = now
        return before

    rows, wanted, pictures = {}, {}, {}
    for name in ("materials", "both"):
        ask(start(), name, {})
        pictures[name] = files()
        edit()
        wanted[name] = picture("whole-" + name)
    link = start()
    ask(link, "first")
    kept = [len(m["dbb_sent"]) for m in bpy.data.materials if "dbb_sent" in m]
    info["kept_bytes"] = {"materials": len(kept), "all": sum(kept), "most": max(kept)}
    shirt = next(o for o in bpy.data.objects if o.get("dbb_id") == daz["info"]["ids"]["shirt"]).data.materials[0]
    had = len([n for n in shirt.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage"])
    checks["every_material_noted"] = len(kept) == len(bpy.data.materials)
    looks = importlib.import_module(_ext.MODULE + ".looks")
    t = time.perf_counter()
    for m in bpy.data.materials:
        looks.state(m)
    info["seconds_to_note"] = round(time.perf_counter() - t, 3)
    edit()
    blend = os.path.join(run, f"first-{bpy.app.version[0]}.{bpy.app.version[1]}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    first = picture("first")
    last = updated("live", link, first)
    older = os.path.join(run, "first-5.2.blend")
    if bpy.app.version >= (5, 3) and os.path.isfile(older):
        updated("from_5_2", start(older), first)
        checks["other_blender"] = True
    shirt = next(o for o in bpy.data.objects if o.get("dbb_id") == daz["info"]["ids"]["shirt"]).data.materials[0]
    checks["shirt_picture_gone"] = len([n for n in shirt.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage"]) < had
    # the middle of the shirt in the pictures (their first row is the lowest)
    chest = [[round(float(x), 3) for x in px[250:270, 110:130, :3].mean(axis=(0, 1))] for px in (first, last)]
    info["shirt"] = chest
    checks["shirt_is_red"] = chest[1][0] > 5 * chest[1][1] and not chest[0][0] > 5 * chest[0][1]
    info["apart"] = {" ".join(k): v for k, v in rows.items()}
    _ext.finish(args, checks, info, os.path.join(run, f"looks-check-{version}.json"))


main()
