# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Lights, the Iray environment and the tone mapper of a daz_to_blender package (plan item 19.2, spec/FORMAT.md "Lights
and environment"): Blender lights that light as Iray's do (dbb_format.lights holds the measured model), parented as in
Daz; and, when asked, the scene's world from the environment and its view exposure from the tone mapper."""

import math
import os

import bpy

from mathutils import Matrix

from . import cameras
from .dbb_format import lights as L
from .dbb_format import package

WORLD_NAME = "Daz Environment"


def _nodes(owner):
    if owner.node_tree is None:
        owner.use_nodes = True
    return owner.node_tree


def _emission(data):
    """The light's node tree and its Emission node (None when it has none)."""
    nt = _nodes(data)
    return nt, next((n for n in nt.nodes if n.type == "EMISSION"), None)


def _spot_falloff(nt, z, spec):
    """Iray's spot falloff ((cos t - cos a) / (1 - cos a))^e as a socket, from `z` (a socket) the shining direction's
    z in the light's space (it shines down -Z)."""
    ca = spec["spot_cos"]
    # cos t = -z; (cos t - cos a) / (1 - cos a) = z * (-1 / (1 - cos a)) - cos a / (1 - cos a)
    lin = nt.nodes.new("ShaderNodeMath")
    lin.operation = "MULTIPLY_ADD"
    nt.links.new(z, lin.inputs[0])
    lin.inputs[1].default_value = -1.0 / (1.0 - ca)
    lin.inputs[2].default_value = -ca / (1.0 - ca)
    return _math(nt, "POWER", _math(nt, "MAXIMUM", lin.outputs[0], 0.0), spec["beam_exponent"])


def _spot_profile(data, spec):
    """Iray's spot falloff ((cos t - cos a) / (1 - cos a))^e on the light's emission (Cycles; the cone itself cuts at
    a). The light's Normal texture coordinate is the direction it shines in, in its own space (it shines down -Z)."""
    nt, emission = _emission(data)
    if emission is None:
        return
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coord.outputs["Normal"], sep.inputs[0])
    nt.links.new(_spot_falloff(nt, sep.outputs["Z"], spec), emission.inputs["Strength"])


def _math(nt, op, a, b):
    """A Math node's output: op of a and b (sockets or numbers)."""
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _spot_area_profile(data, spec):
    """An area light shining as Iray's spot does from every point of it: its emission is the spot's falloff by the
    direction it shines in (Geometry > Incoming in the light's space: an area light's Normal is its face's) over
    cos t, since an area light's intensity already has cos t in it (Cycles)."""
    nt, emission = _emission(data)
    if emission is None:
        return
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    local = nt.nodes.new("ShaderNodeVectorTransform")
    local.vector_type = "VECTOR"
    local.convert_from = "WORLD"
    local.convert_to = "OBJECT"
    nt.links.new(geo.outputs["Incoming"], local.inputs[0])
    unit = nt.nodes.new("ShaderNodeVectorMath")
    unit.operation = "NORMALIZE"
    nt.links.new(local.outputs[0], unit.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(unit.outputs[0], sep.inputs[0])
    falloff = _spot_falloff(nt, sep.outputs["Z"], spec)
    cos_t = _math(nt, "MAXIMUM", _math(nt, "MULTIPLY", sep.outputs["Z"], -1.0), 1e-3)
    nt.links.new(_math(nt, "DIVIDE", falloff, cos_t), emission.inputs["Strength"])


def _tube_object(rec, spec, collection, name):
    """Iray's cylinder light: an open tube along local X (spec length and diameter) emitting from its outside (and its
    inside when Two Sided) with the radiance of its power over its area; rays pass through it, it casts no shadow
    and the camera sees it only with Render Emitter on (Cycles; EEVEE lights only with emitting meshes' own means)."""
    segments = 48
    r, half = spec["diameter"] / 2.0, spec["length"] / 2.0
    verts = [(x, r * math.cos(2.0 * math.pi * i / segments), r * math.sin(2.0 * math.pi * i / segments))
             for x in (-half, half) for i in range(segments)]
    # (i, i + 1) at -X, then their +X ends: the face normal points outward
    faces = [(i, (i + 1) % segments, segments + (i + 1) % segments, segments + i) for i in range(segments)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    mat = bpy.data.materials.new(name)
    nt = _nodes(mat)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = list(spec["rgb"]) + [1.0]
    strength = spec["energy"] / (math.pi * math.pi * max(spec["diameter"], 1e-4) * max(spec["length"], 1e-4))
    if spec["back"]:
        em.inputs["Strength"].default_value = strength
    else:  # outward only: nothing from the back of a face
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        front = nt.nodes.new("ShaderNodeMath")
        front.operation = "MULTIPLY_ADD"
        nt.links.new(geo.outputs["Backfacing"], front.inputs[0])
        front.inputs[1].default_value = -strength
        front.inputs[2].default_value = strength
        nt.links.new(front.outputs[0], em.inputs["Strength"])
    see_through = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(em.outputs[0], add.inputs[0])
    nt.links.new(see_through.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj["dbb_light"] = rec["name"]
    collection.objects.link(obj)
    obj.visible_camera = bool(rec["render_emitter"])
    obj.visible_shadow = False
    if rec["illumination"] == "diffuse":
        obj.visible_glossy = False
    elif rec["illumination"] == "specular":
        obj.visible_diffuse = False
    elif rec["illumination"] == "off":
        obj.hide_render = True
    return obj


def _ies_profile(data, path, scale):
    """An IES light profile on the light's emission, scaled (Cycles)."""
    nt, emission = _emission(data)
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
        if spec["spot_area"]:
            _spot_area_profile(data, spec)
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
        tube = spec["type"] == "TUBE"
        obj = (_tube_object if tube else _light_object)(rec, spec, collection, rec["label"])
        made = [obj]
        if rec.get("ies"):
            path = package.resolve_image(folder, rec["ies"])
            scale = None
            if os.path.isfile(path):
                with open(path, encoding="latin-1") as f:
                    scale = L.ies_scale(f.read(), rec)
            if spec["type"] == "POINT" and scale is not None:
                _ies_profile(obj.data, path, scale)
            elif spec["type"] != "POINT":
                report.warn(f"{rec['label']}: light profile not used (only on point lights)")
            else:
                report.warn(f"{rec['label']}: light profile not used ({path}: not found, not an IES file or not "
                            "type C photometry)")
        # a light shines down its local -Z and keeps its own axes through the change of axes, as a camera does
        cameras.place(obj, rec, parent_of, report)
        if spec["back"] and not tube:  # Two Sided: each side emits as much (a tube's inside: its own faces)
            back = _light_object(rec, spec, collection, rec["label"] + " (back)")
            back.parent = obj
            back.matrix_parent_inverse = Matrix.Identity(4)
            back.matrix_basis = Matrix.Rotation(math.pi, 4, "X")
            made.append(back)
        out[rec["id"]] = made
        report.lights[rec["id"]] = {"objects": [o.name for o in made], **cameras.parent_entry(obj)}
    return out


def _sky_color(nt, env, report):
    """Iray's sun and sky (dbb_format.lights.sky_world): Blender's sky texture without its sun disc times sky_rgb, plus
    the disc alone (the texture with it minus without) times sun_rgb. Returns the colour socket and the strength. The
    texture with the disc is the one Cycles finds to sample the sun."""
    w = L.sky_world(env["sun_sky"])

    def sky(disc):
        n = nt.nodes.new("ShaderNodeTexSky")
        for kind in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING"):
            try:
                n.sky_type = kind
                break
            except TypeError:
                continue
        n.sun_elevation = w["elevation"]
        n.sun_rotation = w["rotation"]
        n.sun_disc = disc
        return n

    def mix(blend, a, b):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = blend
        m.inputs["Factor"].default_value = 1.0
        for socket, v in ((m.inputs["A"], a), (m.inputs["B"], b)):
            if isinstance(v, list):
                socket.default_value = v + [1.0]
            else:
                nt.links.new(v, socket)
        return m.outputs["Result"]
    with_sun, without = sky(True), sky(False)
    sun = mix("SUBTRACT", with_sun.outputs["Color"], without.outputs["Color"])
    color = mix("ADD", mix("MULTIPLY", without.outputs["Color"], w["sky_rgb"]), mix("MULTIPLY", sun, w["sun_rgb"]))
    if env["sun_sky"]["haze"] > 0.0:
        report.warn(f"sun and sky: Daz's haze ({env['sun_sky']['haze']:g}) is not carried over")
    return color, w["strength"]


def match_colors(scene, tm, report):
    """The view of the scene as Iray's tone mapper `tm` shows a render (root plan item 113), next to the exposure: the
    Standard view, with the view's own curve where Daz's settings bend the picture (dbb_format.lights.view_curve)."""
    if not tm["enabled"]:
        report.note("Tone Mapping is off in Daz Studio, so the scene's view transform stays as it is")
        return
    view = scene.view_settings
    before = view.view_transform
    try:
        view.view_transform = "Standard"
    except TypeError:  # the names are of the color management Blender was started with
        report.warn(f"this Blender's color management has no view transform Standard: it stays {before}")
        return
    replaced = [name for name, yes in (("Look", view.look != "None"), ("Gamma", view.gamma != 1.0),
                                       ("White Balance", view.use_white_balance)) if yes]
    view.look, view.gamma, view.use_white_balance = "None", 1.0, False
    curve = L.view_curve(tm)
    was = _curves(view) if view.use_curve_mapping else None
    view.use_curve_mapping = curve is not None
    if curve is not None:
        # on each channel, not the combined curve: what that gives goes through theirs, which end at 1. It goes on past
        # Daz's white, so that a lower exposure of the user's still shows what is there
        mapping = view.curve_mapping
        mapping.use_clip, mapping.extend, mapping.tone = False, "EXTRAPOLATED", "STANDARD"
        mapping.black_level, mapping.white_level = (0.0,) * 3, (curve["white_level"],) * 3
        flat = curve["points"]
        points = list(zip(flat[::2], flat[1::2]))
        for channel in mapping.curves[:3]:
            put_curve(channel, points)
        put_curve(mapping.curves[3], [(0.0, 0.0), (1.0, 1.0)])
        mapping.update()
    if before != view.view_transform:
        report.scene["view_transform"] = [before, view.view_transform]
    if was is not None and was != (_curves(view) if view.use_curve_mapping else None):
        replaced.append("Curves")
    if replaced:
        report.note(f"replaced in the scene's Color Management: {', '.join(replaced)}")
    lost = [name for name, yes in (
        ("Saturation", tm["saturation"] != 1.0), ("Vignetting", tm["vignetting"] > 0.0),
        ("Burn Highlights Per Component", not tm.get("burn_per_component", True) and tm["burn_highlights"] < 1.0),
        ("White Point", any(abs(c - 1.0) > 1e-3 for c in tm.get("white_point") or ()))) if yes]
    if lost:
        report.warn(f"not carried over from Daz Studio's tone mapping, so colors differ by it: {', '.join(lost)}")


def _curves(view):
    """What there is to a view's curves, to tell whether they changed"""
    m = view.curve_mapping
    return [m.tone, m.extend, *m.black_level, *m.white_level] + [
        [(*p.location, p.handle_type) for p in c.points] for c in m.curves]


def put_curve(curve, points, handles="VECTOR"):
    """The points of a CurveMap: `points` (x, y), with one kind of handle or a list of them."""
    while len(curve.points) > max(2, len(points)):
        curve.points.remove(curve.points[-1])
    while len(curve.points) < len(points):
        curve.points.new(1.0, 1.0)
    for i, (point, at) in enumerate(zip(curve.points, points)):
        point.location = at
        point.handle_type = handles if isinstance(handles, str) else handles[i]


def set_world(context, manifest, made_lights, report, colors=True):
    """The scene's world from manifest["environment"] and its view exposure from manifest["tone_mapping"] (either may
    be absent), with `colors` its view too (match_colors); report.scene records what changed. Lights Iray leaves out
    (Dome Only, Sun-Sky Only) are hidden for rendering."""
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
            color, strength = _sky_color(nt, env, report)
            nt.links.new(color, bg.inputs["Color"])
            bg.inputs["Strength"].default_value = strength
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
                report.note(f"Daz renders without its lights in this Environment Mode: {len(hidden)} lights are "
                            f"hidden for rendering")
    if tm:
        before = scene.view_settings.exposure
        scene.view_settings.exposure = L.exposure(tm)
        report.scene["exposure"] = [before, scene.view_settings.exposure]
        if colors:
            match_colors(scene, tm, report)
