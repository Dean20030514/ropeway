# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2, Blender side: import lights, the environment and the tone mapper (spec/FORMAT.md "Lights and
environment") and check them against Daz's light model (dbb_format.lights, measured on Iray renders).

Run: cargo xtask blender-run --version all tests/blender/test_lights_synth.py
No Daz content involved. The cube figure with four lights (a spot on a bone, a two-sided rectangle, a sphere not
photometric, a distant light at 3000 K), a dome with a map, Daz's tone mapper, an emitting material in lm:
  - each light's type, power, colour, size, cone and falloff are the model's; it sits where Daz has it (the spot on
    its bone); a Two Sided light has its back facing the other way;
  - the world holds the map turned as Daz turns it, at the dome's strength; the exposure is the tone mapper's; the
    scene's own world is kept (a user), so saving the file does not drop it;
    `set_world=False` leaves the world and the exposure alone;
  - Environment Mode: Scene Only gives a black world, Sun-Sky Only Blender's sky with the lights hidden for
    rendering, Draw Dome off a dome the camera does not see; Illumination Off, Diffuse Only;
  - emission in lm is spread over the material's area; a package of lights alone imports;
  - a cylinder becomes an open tube (2 x Width along X, Height across) emitting outward, hidden from the camera and
    from shadows; a rectangle spot an area light shining by the spot's profile; a spot not photometric falls off
    with exponent 4; the sun and sky are two sky textures (with and without the sun disc) tinted apart, the sun's by
    SS Sun Disk Intensity.
Negative controls: the matrices without the change of axes, the exposure with set_world=False.
"""

import copy
import math
import os
import sys
import tempfile

import bpy

from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import camera as C  # noqa: E402
from dbb_format import lights as L  # noqa: E402
from dbb_format import package  # noqa: E402

TOL = 1e-4
TEMPERATURE_TOL = 0.015  # Blender's own black body colour against the model's (both luminance 1): within 1% measured


def write_hdr(folder):
    """A small HDR map inside the package (textures/dome.hdr); returns its package path."""
    os.makedirs(os.path.join(folder, "textures"), exist_ok=True)
    img = bpy.data.images.new("dbbDome", 8, 4, float_buffer=True)
    img.pixels.foreach_set([0.5] * (8 * 4 * 4))
    img.filepath_raw = os.path.join(folder, "textures", "dome.hdr")
    img.file_format = "HDR"
    img.save()
    bpy.data.images.remove(img)
    return "textures/dome.hdr"


def matrix_error(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4))


def light_objects(report):
    return {bpy.data.objects[v["objects"][0]]["dbb_light"]: [bpy.data.objects[n] for n in v["objects"]]
            for v in report["lights"].values()}


def emission_strength(mat):
    node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    return node.inputs["Emission Strength"].default_value


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene

    manifest, objects = synth.add_cube_lights(*synth.cube_figure_package())
    mat = objects["CubeFigure"]["materials"][0]
    mat["shader"] = "Iray Uber"
    mat["properties"].update({"Emission Color": {"value": [1.0, 1.0, 1.0], "image": None},
                              "Luminance": {"value": 100.0, "image": None},
                              "Luminance Units": {"value": "lm", "image": None},
                              "Emission Temperature (K)": {"value": 0.0, "image": None}})
    env = manifest["environment"]
    env.update(rotation=30.0, orientation=[10.0, 20.0, 0.0], intensity=1.5, tint=[1.0, 0.9, 0.8])
    manifest["lights"][2]["illumination"] = "diffuse"
    with tempfile.TemporaryDirectory() as tmp:
        env["map"] = write_hdr(tmp)
        package.write_package(tmp, manifest, objects)
        own = bpy.data.worlds.new("User World")  # the scene's world before the import
        scene.world = own
        report = importer.import_package(tmp, bpy.context)
        info["warnings"] = report["warnings"]
        made = light_objects(report)
        checks["four_lights_five_objects"] = len(made) == 4 and sum(map(len, made.values())) == 5

        errors, wrong_axes = {}, {}
        for rec in manifest["lights"]:
            objs = made.get(rec["name"])
            if not objs:
                errors[rec["name"]] = "missing"
                continue
            obj, spec = objs[0], L.blender_light(rec)
            d = obj.data
            want = C.blender_matrix(rec["world_matrix"])
            errors[rec["name"]] = {
                "type": d.type == spec["type"],
                "matrix": matrix_error(obj.matrix_world, want),
                # the power by colour channel, relative (Blender's own temperature colour stands in for the model's)
                "power": max(abs(a - b) / max(b, 1e-9) for a, b in zip(
                    [d.energy * c * (t if d.use_temperature else 1.0)
                     for c, t in zip(d.color, d.temperature_color if d.use_temperature else (1.0, 1.0, 1.0))],
                    [spec["energy"] * c for c in spec["rgb"]])),
                "power_tol": TEMPERATURE_TOL if d.use_temperature else TOL,
            }
            wrong_axes[rec["name"]] = matrix_error(obj.matrix_world, rec["world_matrix"])
            if spec["type"] == "SPOT":
                power = [n for n in d.node_tree.nodes if n.type == "MATH" and n.operation == "POWER"]
                errors[rec["name"]].update(
                    spot_size=abs(d.spot_size - spec["spot_size"]), blend=d.spot_blend,
                    exponent=bool(power) and abs(power[0].inputs[1].default_value - spec["beam_exponent"]) < TOL,
                    bone=obj.parent_type == "BONE" and obj.parent_bone == rec["parent_bone"])
            if spec["type"] == "AREA":
                back = objs[1] if len(objs) > 1 else None
                down = Vector((0.0, 0.0, -1.0))
                facing = back is not None and (obj.matrix_world.to_3x3() @ down).dot(
                    back.matrix_world.to_3x3() @ down) < -0.999
                errors[rec["name"]].update(size=abs(d.size - spec["size"]) + abs(d.size_y - spec["size_y"]),
                                           back=facing)
            if spec["type"] == "POINT":
                errors[rec["name"]].update(radius=abs(d.shadow_soft_size - spec["radius"]),
                                           diffuse_only=d.specular_factor == 0.0 and d.diffuse_factor == 1.0)
        info["lights"] = errors
        def light_ok(e):
            if not isinstance(e, dict):
                return False
            for k, v in e.items():
                if k == "power_tol":
                    continue
                if isinstance(v, bool):
                    if not v:
                        return False
                elif v > (e["power_tol"] if k == "power" else TOL):
                    return False
            return True
        checks["lights_as_model"] = all(light_ok(e) for e in errors.values())
        info["negative_axes"] = wrong_axes
        checks["negative_axes"] = all(v > 0.1 for v in wrong_axes.values())

        # the world and the exposure
        world = scene.world
        nodes = {n.type: n for n in world.node_tree.nodes} if world else {}
        mapping = nodes.get("MAPPING")
        rot = list(mapping.inputs["Rotation"].default_value) if mapping else None
        want_rot = L.dome_mapping(env)
        tex = nodes.get("TEX_ENVIRONMENT")
        info["world"] = {"name": world.name if world else None, "rotation": [rot, list(want_rot)],
                         "exposure": [scene.view_settings.exposure, L.exposure(manifest["tone_mapping"])]}
        checks["world_map_turned"] = rot is not None and max(abs(a - b) for a, b in zip(rot, want_rot)) < TOL and \
            tex is not None and tex.image is not None and \
            abs(nodes["BACKGROUND"].inputs["Strength"].default_value - 1.5) < TOL
        checks["exposure"] = abs(scene.view_settings.exposure - L.exposure(manifest["tone_mapping"])) < TOL
        checks["report_scene"] = report["scene"].get("world") == ["User World", world.name] and \
            "exposure" in report["scene"]
        # Blender drops a data-block without users when the file is saved (19.2, found by the AI side)
        info["own_world"] = {"users": own.users, "fake_user": own.use_fake_user}
        checks["own_world_kept"] = own.users > 0 and scene.world != own

        # emission in lm: per area of the faces with that material
        body = next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id") == "CubeFigure")
        area = sum(p.area for p in body.data.polygons if p.material_index == 0)
        got = emission_strength(body.data.materials[0])
        info["emission_lm"] = [got, 100.0 * L.EMISSION_CD / area]
        checks["emission_per_area"] = area > 0 and abs(got - 100.0 * L.EMISSION_CD / area) <= 1e-6 * got

    # set_world=False: the world and the exposure stay
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene
    before = scene.world
    with tempfile.TemporaryDirectory() as tmp:
        m2, o2 = synth.add_cube_lights(*synth.cube_figure_package())
        package.write_package(tmp, m2, o2)
        importer.import_package(tmp, bpy.context, set_world=False)
    checks["set_world_off"] = scene.world == before and scene.view_settings.exposure == 0.0
    checks["negative_exposure"] = abs(scene.view_settings.exposure - L.exposure(m2["tone_mapping"])) > 1.0

    # Environment Mode, Draw Dome, Illumination, a package of lights alone
    modes = {}
    for mode, draw in (("scene_only", True), ("sun_sky_only", True), ("dome_only", False)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        scene = bpy.context.scene
        m3, _ = synth.add_cube_lights(*synth.cube_figure_package())
        m3 = {k: copy.deepcopy(v) for k, v in m3.items() if k not in ("objects",)}
        m3["objects"] = []
        for rec in m3["lights"]:
            rec["parent"] = None
            rec.pop("parent_bone", None)
        m3["lights"][3]["illumination"] = "off"
        m3["environment"].update(mode=mode, draw_dome=draw, map=None)
        with tempfile.TemporaryDirectory() as tmp:
            package.write_package(tmp, m3, {})
            report = importer.import_package(tmp, bpy.context)
        types = {n.type for n in scene.world.node_tree.nodes}
        bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
        lights = [o for o in scene.objects if o.type == "LIGHT"]
        modes[mode] = {"types": sorted(types), "lights": len(lights),
                       "hidden": sum(o.hide_render for o in lights), "warnings": report["warnings"]}
        if mode == "scene_only":
            checks["scene_only_black"] = bg.inputs["Strength"].default_value == 0.0
            checks["lights_only_package"] = len(report["lights"]) == 4 and len(lights) == 5
            sun = next(o for o in lights if o["dbb_light"] == m3["lights"][3]["name"])
            checks["illumination_off"] = sun.hide_render and sum(o.hide_render for o in lights) == 1
        elif mode == "sun_sky_only":
            checks["sun_sky"] = "TEX_SKY" in types and all(o.hide_render for o in lights)
        else:
            checks["draw_dome_off"] = "LIGHT_PATH" in types and all(o.hide_render for o in lights)
    info["modes"] = modes

    # a cylinder (an emitting tube), a rectangle spot (an area light shining as the spot), a spot not photometric
    # (exponent 4 whatever its Beam Exponent), the sun and sky apart with SS Sun Disk Intensity
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene
    m4, _ = synth.add_cube_lights(*synth.cube_figure_package())
    m4 = {k: copy.deepcopy(v) for k, v in m4.items() if k != "objects"}
    m4["objects"] = []
    m4["lights"] = [
        synth.light("Tube", synth.look_at([0.0, 100.0, 0.0], [0.0, 0.0, 1.0]), shape="cylinder", width=20.0,
                    height=60.0),
        synth.light("Panel_Spot", synth.look_at([50.0, 120.0, 0.0], [0.0, 0.0, 0.0]), kind="spot",
                    shape="rectangle", width=60.0, height=20.0),
        synth.light("Plain_Spot", synth.look_at([-50.0, 120.0, 0.0], [0.0, 0.0, 0.0]), kind="spot",
                    photometric=False, scale=1.0, exponent=20.0),
    ]
    m4["lights"][0]["render_emitter"] = False
    m4["environment"].update(mode="sun_sky_only", map=None)
    m4["environment"]["sun_sky"].update(time=43200.0, sun_disk_intensity=0.5)
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, m4, {})
        report = importer.import_package(tmp, bpy.context)
    made = light_objects(report)
    shapes = {}
    tube = made.get("Tube", [None])[0]
    spec = L.blender_light(m4["lights"][0])
    if tube is not None and tube.type == "MESH":
        xs = [v.co.x for v in tube.data.vertices]
        rs = [(v.co.y ** 2 + v.co.z ** 2) ** 0.5 for v in tube.data.vertices]
        nt = tube.data.materials[0].node_tree
        front = next((n for n in nt.nodes if n.type == "MATH" and n.operation == "MULTIPLY_ADD"), None)
        want = spec["energy"] / (math.pi ** 2 * 0.6 * 0.4)
        shapes["tube"] = {"length": max(xs) - min(xs), "radius": [min(rs), max(rs)], "faces": len(tube.data.polygons),
                          "strength": [front.inputs[2].default_value if front else None, want],
                          "camera": tube.visible_camera, "shadow": tube.visible_shadow,
                          "types": sorted({n.type for n in nt.nodes})}
        # outward faces: a face's normal points away from the tube's axis
        out = all(p.normal.dot(Vector((0.0, p.center.y, p.center.z))) > 0.0 for p in tube.data.polygons)
        checks["cylinder_tube"] = len(made["Tube"]) == 1 and abs(max(xs) - min(xs) - 0.4) < TOL and \
            abs(min(rs) - 0.3) < TOL and abs(max(rs) - 0.3) < TOL and out and front is not None and \
            abs(front.inputs[2].default_value - want) <= 1e-6 * want and \
            not tube.visible_camera and not tube.visible_shadow and "BSDF_TRANSPARENT" in shapes["tube"]["types"]
    else:
        checks["cylinder_tube"] = False
    panel = made.get("Panel_Spot", [None])[0]
    spec = L.blender_light(m4["lights"][1])
    if panel is not None and panel.type == "LIGHT":
        d = panel.data
        types = {n.type for n in d.node_tree.nodes}
        power = [n for n in d.node_tree.nodes if n.type == "MATH" and n.operation == "POWER"]
        shapes["panel_spot"] = {"type": d.type, "size": [d.size, d.size_y], "energy": [d.energy, spec["energy"]],
                                "types": sorted(types)}
        checks["area_spot"] = d.type == "AREA" and abs(d.size - 0.6) < TOL and abs(d.size_y - 0.2) < TOL and \
            {"NEW_GEOMETRY", "VECT_TRANSFORM"} <= types and bool(power) and \
            abs(power[0].inputs[1].default_value - 4.0) < TOL and \
            abs(d.energy / max(spec["color_only"] if d.use_temperature else spec["rgb"]) - spec["energy"]) <= \
            1e-4 * spec["energy"]
    else:
        checks["area_spot"] = False
    plain = made.get("Plain_Spot", [None])[0]
    power = [n for n in plain.data.node_tree.nodes if n.type == "MATH" and n.operation == "POWER"] if plain else []
    checks["plain_spot_exponent_4"] = bool(power) and abs(power[0].inputs[1].default_value - 4.0) < TOL
    w = L.sky_world(m4["environment"]["sun_sky"])
    skies = [n for n in scene.world.node_tree.nodes if n.type == "TEX_SKY"]
    mixes = [n for n in scene.world.node_tree.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"]
    tints = sorted([list(n.inputs["B"].default_value)[:3] for n in mixes])
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    shapes["sky"] = {"discs": sorted(n.sun_disc for n in skies), "tints": tints,
                     "want": sorted([w["sky_rgb"], w["sun_rgb"]])}
    checks["sky_sun_apart"] = sorted(n.sun_disc for n in skies) == [False, True] and \
        all(abs(n.sun_elevation - w["elevation"]) < TOL for n in skies) and len(tints) == 2 and \
        all(abs(a - b) < 1e-5 for t, u in zip(tints, sorted([w["sky_rgb"], w["sun_rgb"]])) for a, b in zip(t, u)) and \
        abs(bg.inputs["Strength"].default_value - w["strength"]) < TOL and \
        abs(w["sun_rgb"][1] - 0.5 * L.sky_ratios(math.degrees(w["elevation"]))[1][1]) < 1e-9
    info["shapes"] = shapes
    _ext.finish(args, checks, info)


main()
