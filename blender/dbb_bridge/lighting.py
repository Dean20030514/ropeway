# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Lights, the Iray environment and the tone mapper of a daz_to_blender package (plan item 19.2, format/SPEC.md "Lights
and environment"): Blender lights that light as Iray's do (dbb_format.lights holds the measured model), parented as in
Daz; and, when asked, the scene's world from the environment and its view exposure from the tone mapper."""

import math
import os

import bpy

from mathutils import Matrix, Vector

from .dbb_format import camera as C
from .dbb_format import lights as L
from .dbb_format import package

WORLD_NAME = "Daz Environment"


def _nodes(owner):
    if owner.node_tree is None:
        owner.use_nodes = True
    return owner.node_tree


def _spot_profile(data, spec):
    """Iray's spot falloff ((cos t - cos a) / (1 - cos a))^e on the light's emission (Cycles; the cone itself cuts at
    a). The light's Normal texture coordinate is the direction it shines in, in its own space (it shines down -Z)."""
    nt = _nodes(data)
    emission = next((n for n in nt.nodes if n.type == "EMISSION"), None)
    if emission is None:
        return
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coord.outputs["Normal"], sep.inputs[0])
    value = sep.outputs["Z"]
    ca = spec["spot_cos"]
    # cos t = -z; (cos t - cos a) / (1 - cos a) = z * (-1 / (1 - cos a)) - cos a / (1 - cos a)
    lin = nt.nodes.new("ShaderNodeMath")
    lin.operation = "MULTIPLY_ADD"
    nt.links.new(value, lin.inputs[0])
    lin.inputs[1].default_value = -1.0 / (1.0 - ca)
    lin.inputs[2].default_value = -ca / (1.0 - ca)
    clamp = nt.nodes.new("ShaderNodeMath")
    clamp.operation = "MAXIMUM"
    nt.links.new(lin.outputs[0], clamp.inputs[0])
    clamp.inputs[1].default_value = 0.0
    power = nt.nodes.new("ShaderNodeMath")
    power.operation = "POWER"
    nt.links.new(clamp.outputs[0], power.inputs[0])
    power.inputs[1].default_value = spec["beam_exponent"]
    nt.links.new(power.outputs[0], emission.inputs["Strength"])


def _ies_profile(data, path, scale):
    """An IES light profile on the light's emission, scaled (Cycles)."""
    nt = _nodes(data)
    emission = next((n for n in nt.nodes if n.type == "EMISSION"), None)
    if emission is None:
        return
    ies = nt.nodes.new("ShaderNodeTexIES")
    ies.mode = "EXTERNAL"
    ies.filepath = path
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(ies.outputs["Fac"], mul.inputs[0])
    mul.inputs[1].default_value = scale
    nt.links.new(mul.outputs[0], emission.inputs["Strength"])


def _light_object(rec, spec, collection, name):
    data = bpy.data.lights.new(name, spec["type"])
    rgb = spec["rgb"]
    energy = spec["energy"]
    if spec.get("temperature") is not None and hasattr(data, "use_temperature"):
        # Blender's own light temperature gives the same colour (Iray's, Blender's and dbb_format.lights' within 1%):
        # the colour alone on the light, at most 1 per channel, the rest in the energy
        rgb = spec["color_only"]
        data.use_temperature = True
        data.temperature = spec["temperature"]
    top = max(rgb) or 1.0
    data.color = [c / top for c in rgb]
    data.energy = energy * top
    if spec["type"] in ("POINT", "SPOT"):
        data.shadow_soft_size = spec.get("radius", 0.0)
        if hasattr(data, "use_soft_falloff"):
            data.use_soft_falloff = False  # Iray's sphere lights are spheres all the way in
    if spec["type"] == "SPOT":
        data.spot_size = min(math.pi, spec["spot_size"])
        data.spot_blend = 0.0
        _spot_profile(data, spec)
    elif spec["type"] == "AREA":
        data.shape = spec["shape"]
        data.size = max(spec["size"], 1e-4)
        if spec["shape"] in ("RECTANGLE", "ELLIPSE"):
            data.size_y = max(spec["size_y"], 1e-4)
        cycles = getattr(data, "cycles", None)  # Cycles' own light settings (the add-on registers them)
        if rec["portal"] and cycles is not None and hasattr(cycles, "is_portal"):
            cycles.is_portal = True
    elif spec["type"] == "SUN":
        data.angle = 0.0
    if rec["illumination"] == "diffuse":
        data.specular_factor = 0.0
    elif rec["illumination"] == "specular":
        data.diffuse_factor = 0.0
    obj = bpy.data.objects.new(name, data)
    obj["dbb_light"] = rec["name"]
    collection.objects.link(obj)
    if spec["type"] != "SUN":
        obj.visible_camera = bool(rec["render_emitter"])
    if rec["illumination"] == "off":
        obj.hide_render = True
    return obj


def build_lights(context, manifest, collection, parent_of, report):
    """Light objects for manifest["lights"], in `collection`; `parent_of(record id)` as for cameras. A light keeps its
    world matrix (call after the figures are posed). Returns record id -> [objects] (a Two Sided area light: the light
    and its back); fills report.lights."""
    out = {}
    recs = manifest.get("lights") or []
    if not recs:
        return out
    context.view_layer.update()
    folder = report.folder
    for rec in recs:
        spec = L.blender_light(rec)
        if spec["approximate"]:
            report.warn(f"{rec['label']}: {spec['approximate']}")
        obj = _light_object(rec, spec, collection, rec["label"])
        made = [obj]
        if rec.get("ies"):
            path = package.resolve_image(folder, rec["ies"])
            scale = None
            if os.path.isfile(path):
                with open(path, encoding="latin-1") as f:
                    scale = L.ies_scale(f.read(), rec)
            if spec["type"] == "POINT" and scale is not None:
                _ies_profile(obj.data, path, scale)
            else:
                report.warn(f"{rec['label']}: light profile not used ({path}: not found, not an IES file or not "
                            "type C photometry)")
        target = parent_of(rec["parent"]) if rec.get("parent") else None
        bone = rec.get("parent_bone")
        if target is not None:
            obj.parent = target
            if bone and target.type == "ARMATURE" and bone in target.data.bones:
                obj.parent_type = "BONE"
                obj.parent_bone = bone
            elif bone:
                report.warn(f"{rec['label']}: parented to {target.name}, which has no bone {bone}")
        # a light shines down its local -Z and keeps its own axes through the change of axes, as a camera does
        obj.matrix_world = Matrix(C.blender_matrix(rec["world_matrix"]))
        if spec["back"]:  # Two Sided: each side emits as much
            back = _light_object(rec, spec, collection, rec["label"] + " (back)")
            back.parent = obj
            back.matrix_parent_inverse = Matrix.Identity(4)
            back.matrix_basis = Matrix.Rotation(math.pi, 4, "X")
            made.append(back)
        out[rec["id"]] = made
        report.lights[rec["id"]] = {"objects": [o.name for o in made],
                                    "parent": obj.parent.name if obj.parent else None,
                                    "parent_bone": obj.parent_bone if obj.parent_type == "BONE" else None}
    return out


def _sky_node(nt, env, report):
    """Blender's sky with Iray's sun at its place; its strength is scaled as Iray's measured at noon (approximate)."""
    sky = nt.nodes.new("ShaderNodeTexSky")
    for kind in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING"):
        try:
            sky.sky_type = kind
            break
        except TypeError:
            continue
    d = L.sun_direction(env["sun_sky"])
    db = Vector((d[0], -d[2], d[1]))  # Daz axes to Blender's
    sky.sun_elevation = math.asin(max(-1.0, min(1.0, db.z)))
    sky.sun_rotation = L.sky_rotation(db.x, db.y)
    if env["sun_sky"]["haze"] > 0.0:
        report.warn(f"sun and sky: Daz's haze ({env['sun_sky']['haze']:g}) is not carried over")
    report.warn("sun and sky: Blender's sky approximates Iray's (the sun is at its place)")
    return sky


def set_world(context, manifest, made_lights, report):
    """The scene's world from manifest["environment"] and its view exposure from manifest["tone_mapping"] (either may
    be absent); report.scene records what changed. Lights Iray leaves out (Dome Only, Sun-Sky Only) are hidden for
    rendering."""
    env = manifest.get("environment")
    tm = manifest.get("tone_mapping")
    scene = context.scene
    if env:
        world = bpy.data.worlds.new(WORLD_NAME)
        nt = _nodes(world)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
        bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None) or nt.nodes.new("ShaderNodeBackground")
        mode = env["mode"]
        if mode == "scene_only":
            bg.inputs["Strength"].default_value = 0.0
        elif mode == "sun_sky_only":
            sky = _sky_node(nt, env, report)
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
            bg.inputs["Strength"].default_value = L.sky_strength(env["sun_sky"])
        else:
            bg.inputs["Strength"].default_value = env["intensity"]
            tint = list(env["tint"]) + [1.0]
            path = package.resolve_image(report.folder, env["map"]) if env["map"] else None
            if path and os.path.isfile(path):
                coord = nt.nodes.new("ShaderNodeTexCoord")
                mapping = nt.nodes.new("ShaderNodeMapping")
                mapping.vector_type = "VECTOR"
                mapping.inputs["Rotation"].default_value = L.dome_mapping(env)
                tex = nt.nodes.new("ShaderNodeTexEnvironment")
                tex.image = bpy.data.images.load(path, check_existing=True)
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 1.0
                nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
                nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
                nt.links.new(tex.outputs["Color"], mix.inputs["A"])
                mix.inputs["B"].default_value = tint
                nt.links.new(mix.outputs["Result"], bg.inputs["Color"])
            else:
                if path:
                    report.warn(f"environment map not found: {path}")
                bg.inputs["Color"].default_value = tint
        shader = bg.outputs["Background"]
        if not env["draw_dome"] and mode != "scene_only":  # the camera sees black; everything else the dome
            path_node = nt.nodes.new("ShaderNodeLightPath")
            black = nt.nodes.new("ShaderNodeBackground")
            black.inputs["Strength"].default_value = 0.0
            mixs = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(path_node.outputs["Is Camera Ray"], mixs.inputs["Fac"])
            nt.links.new(shader, mixs.inputs[1])
            nt.links.new(black.outputs["Background"], mixs.inputs[2])
            shader = mixs.outputs["Shader"]
        nt.links.new(shader, out.inputs["Surface"])
        old = scene.world
        before = old.name if old else None
        scene.world = world
        if old is not None and old.users == 0:
            # Blender drops a world without users when the file is saved: keep the scene's own world
            old.use_fake_user = True
        report.scene["world"] = [before, world.name]
        if mode in ("dome_only", "sun_sky_only"):
            hidden = [o for objs in made_lights.values() for o in objs if not o.hide_render]
            for o in hidden:
                o.hide_render = True
            if hidden:
                report.warn(f"Daz renders without its lights in this Environment Mode: {len(hidden)} lights are "
                            f"hidden for rendering")
    if tm:
        before = scene.view_settings.exposure
        scene.view_settings.exposure = L.exposure(tm)
        report.scene["exposure"] = [before, scene.view_settings.exposure]
