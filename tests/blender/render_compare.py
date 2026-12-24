# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan items 5, 8.2 and 18 acceptance, Blender side: import the packages of a tests/daz/render_compare.dsa run, render
them in Cycles and EEVEE through Daz's cameras under the same dome, and compare with the Iray images.

A case runs the checks its truth lists (`checks`; plan item 5's cases: eyes and lashes, plan item 18 adds skin). Hair
(plan item 8.2): over the pixels where the hair objects (the case's `hair` pattern) are in front, in every shot but the
body shot, the mean linear luminance is between MIN_RATIO and MAX_HAIR_RATIO of Iray's, in Cycles and in EEVEE; the
import raised Cycles' transparent bounces to at least 32 when it brought cutout surfaces, and switched EEVEE's ray
tracing on when it brought strands. Negative controls for hair, over all cases: cutout opacity dropped, Cycles at
Blender's default of 8 transparent bounces, and strands shaded as before 2026-12-05 (a Principled Hair BSDF fed Daz's
colour in Cycles, EEVEE without ray tracing); each hair check must fail under one of them for some case.

Run: cargo xtask blender-run --version all tests/blender/render_compare.py -- --run work/daz-runs/<time>-Render
Checks, per character:
  - the import finds every texture (layered images included) and classifies every material;
  - recognition does not depend on names: every material renamed (each takes another material's name) gives the same
    recipe;
  - the visible dome in the body shot agrees between Iray and Blender (exposure calibration; ratio within 0.9-1.1);
  - eyes and eyelashes are not dark: in the "eyes" shot the mean linear luminance over the pixels where the eye
    surfaces (and, separately, the eyelashes) are in front is at least MIN_RATIO of Iray's, in Cycles and in EEVEE,
    each renderer's pixels divided by its own dome brightness from the body shot; the eyes must also stay below
    MAX_EYE_RATIO (EEVEE turns a refractive cornea into a glowing one, not a dark one). No upper limit for the
    eyelashes: EEVEE has no ray-traced occlusion, so lashes and other occluded surfaces come out up to ~2.2x brighter
    than in Iray with correct materials;
  - negative control, over all cases of the run: with thin-walled refraction built as plain Principled transmission
    and the cutout opacity dropped, each of those four checks (eyes/lashes x Cycles/EEVEE) fails for at least one
    character. Run every case: a single --case run may not show every control.
These regions come from a mask that counts the first surface a ray meets, whatever its cutout opacity (as when these
checks were accepted). Plan item 18 ("skin" in the case's checks) measures with a cutout-aware mask instead: a surface
counts only where its cutout opacity is above CUTOUT_THRESHOLD (a lash card's empty part, or Genesis 3's EyeMoisture at
cutout 0, shows what is behind it), and every ratio is also taken per channel, each channel divided by the same channel
of the renderer's dome:
  - every skin material (recipe surface "skin") in the shot where it covers most pixels: Cycles SKIN_BOUNDS, EEVEE
    likewise; ears (thin) THIN_BOUNDS; each of R, G, B within CHANNEL_BOUNDS in Cycles;
  - eyes and lashes in the eyes shot within EYE_BOUNDS;
  - bump detail within DETAIL_BOUNDS: a cheek in close-up under the sky (Daz side: iray-cheek.png, and
    iray-cheek-nobump.png with every bump and normal map of the figure off), the band-pass (DETAIL_SIGMAS) spread of
    the luminance difference with and without bumps over the largest skin material (cheek_detail);
  - negative controls for these: every skin material's base colour halved (skin and channel checks), the skin's bump
    distances and normal map strengths x CHARACTER_BUMP_CONTROL (detail), the eye controls above (eyes, lashes); each
    check that passes must fail under its control.
Swatches (plan item 18.1, a run of `accept make-job render --set swatches`): each swatch in each of its renders (full,
nospec: specular layers off, notrans: the volume made absorbing), mean RGB over the swatch, Blender over Iray, each
divided by its renderer's dome (the uniform swatches' background):
  - diffuse and Scatter & Transmit swatches (full and notrans) and the specular swatches' nospec renders within
    DIFFUSE_BOUNDS; the specular part (full minus nospec, luminance): 1 + its error over Iray's (at least SPEC_FLOOR x
    Iray's nospec brightness) within SPEC_BOUNDS; thin slabs within THIN_SWATCH_BOUNDS; bump plates under the sky:
    the stripes' amplitude within DETAIL_BOUNDS ("flat" gives the noise floor);
  - negative controls, on every swatch a check looks at: base colour x BASE_CONTROL (brightness checks; thin slabs
    x THIN_BASE_CONTROL), specular levels and coat weights x SPECULAR_CONTROL (specular), bump distance x BUMP_CONTROL
    (detail); each check that passes must fail under its control.
Per-material luminance ratios for every shot are recorded as information (no limit). Writes into each case folder:
blender-<version>-<engine>-<shot>.png, compare-<version>-<shot>.png (Iray | Cycles | EEVEE) and
render-compare-<version>.json; for swatches into swatches/: compare-<version>-<variant>.png (a row per swatch) and
render-compare-<version>.json.
"""

import json
import os
import re
import sys
from collections import namedtuple

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from dbb_format import axes, package  # noqa: E402
from dbb_format import material as M  # noqa: E402

MIN_RATIO = 0.6
MAX_EYE_RATIO = 3.0
MAX_HAIR_RATIO = 3.0
MIN_TRANSPARENT_BOUNCES = 32
BLENDER_DEFAULT_TRANSPARENT_BOUNCES = 8
ENGINES = ("CYCLES", "BLENDER_EEVEE")
SHOTS = ("body", "face", "eyes", "back")
# test-side region selection (the importer itself never looks at names): Genesis 9 and Genesis 3 surface names
EYE = re.compile(r"(?i)^(eye ?moisture( left| right)?|eye (left|right)|cornea|irises|pupils|sclera|tear)$")
LASH = re.compile(r"(?i)lash")
EAR = re.compile(r"(?i)^ears?$")

# plan item 18 (material calibration): Blender over Iray
CUTOUT_THRESHOLD = 0.5
SKIN_BOUNDS = {"CYCLES": (0.90, 1.10), "BLENDER_EEVEE": (0.85, 1.20)}
THIN_BOUNDS = {"CYCLES": (0.90, 1.25), "BLENDER_EEVEE": (0.85, 1.20)}  # ears and other thin parts
CHANNEL_BOUNDS = (0.85, 1.15)  # skin, each of R, G, B, Cycles
EYE_BOUNDS = {"CYCLES": (0.80, 1.25), "BLENDER_EEVEE": (0.75, 1.35)}
DETAIL_BOUNDS = (0.75, 1.33)
DETAIL_SIGMAS = (1.0, 4.0)  # pixels: the band-pass that measures bump detail on characters
CHARACTER_BUMP_CONTROL = 3.0  # the characters' bump distances and normal map strengths, x
SKIN_MIN_PIXELS = 1500
DIFFUSE_BOUNDS = {"CYCLES": (0.95, 1.05), "BLENDER_EEVEE": (0.85, 1.15)}
SPEC_BOUNDS = {"CYCLES": (0.90, 1.10), "BLENDER_EEVEE": (0.85, 1.15)}
THIN_SWATCH_BOUNDS = {"CYCLES": (0.90, 1.25), "BLENDER_EEVEE": (0.85, 1.15)}
# what each swatch of `accept make-job render` measures
DIFFUSE_SWATCHES = ("uber-diffuse", "uber-scatter-only", "uber-scatter-transmit", "uber-scatter-transmit-intensity")
SPECULAR_SWATCHES = ("uber-glossy", "uber-glossy-half", "uber-topcoat", "uber-dual-lobe", "uber-glossy-rough",
                     "uber-glossy-bright", "pbrskin", "pbrskin-no-occlusion", "pbrskin-no-coat", "pbrskin-opaque")
THIN_SWATCHES = ("pbrskin-slab-3mm", "pbrskin-slab-10mm", "uber-slab-3mm")
BUMP_SWATCHES = ("bump-128", "bump-512")
FLAT_SWATCH = "flat"
# plan item 18.2: a specular part is measured against Iray's, or against this share of Iray's nospec brightness where
# Iray's is smaller (a rough or occluded layer's is near zero, and a ratio of two near-zero differences is noise)
SPEC_FLOOR = 0.1
# the colours a swatch was given, as exported, per channel: Daz's 8-bit steps stay under 0.6 % at the swatches'
# values; the sRGB curve of earlier writers put the PBRSkin swatch's 8-bit SSS Color 1.1-1.4 % low
COLOUR_EXPORT_TOLERANCE = 0.008
# the controls' changes: large enough to leave each band from anywhere inside it (x1.15 stayed inside EEVEE's +-15 %)
BASE_CONTROL = 1.3
THIN_BASE_CONTROL = 0.5  # the thin slabs' band is wider (0.90-1.25 in Cycles), and their brightness is not linear
# plan item 18.2: a stronger specular layer also takes more off its base (Principled layering keeps the energy), so
# the specular part grows by about half of what the layer adds: x1.5 stayed inside the band
SPECULAR_CONTROL = 3.0
BUMP_CONTROL = 3.0  # Cycles' bump detail on the 128-pixel stripes grew only 1.44x for x2


def brightness_variants(name):
    """The renders of a swatch whose brightness is checked: diffuse and Scatter & Transmit swatches full and with the
    volume absorbing, specular swatches without their specular layers, thin slabs full."""
    if name in DIFFUSE_SWATCHES:
        return ("full", "notrans")
    if name in SPECULAR_SWATCHES:
        return ("nospec",)
    if name in THIN_SWATCHES:
        return ("full",)
    return ()


def base_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def short(engine):
    return "cycles" if engine == "CYCLES" else "eevee"


def within(v, bounds):
    return v is not None and bounds[0] <= v <= bounds[1]


def fresh_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def use_gpu():
    """Cycles on the GPU when there is one (OptiX, then CUDA), else the CPU."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return "CPU"
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return "CPU"


def setup_scene(environment, size, device, keep_bounces=False):
    """keep_bounces: leave Cycles' transparent bounces as the import set them (plan item 5's runs used 64)."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("dbbDome")
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs["Strength"].default_value = environment
    scene.world = world
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.cycles.device = "CPU" if device == "CPU" else "GPU"
    scene.cycles.use_denoising = False
    if not keep_bounces:
        scene.cycles.transparent_max_bounces = 64
    scene.eevee.taa_render_samples = 64
    return bg


def sky_world(hdr, strength):
    """The sky of `accept make-job render` (sky.hdr) as a world, as tests/blender/bake_live.py builds it."""
    world = bpy.data.worlds.new("dbbSky")
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdr)
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    return world, bg


def make_camera(name, cam_truth):
    scene = bpy.context.scene
    data = bpy.data.cameras.new(name)
    data.lens = cam_truth["focal_length_mm"]
    data.sensor_width = cam_truth["frame_width_mm"]
    data.sensor_fit = "HORIZONTAL"
    data.clip_start = 0.01
    cam = bpy.data.objects.new(name, data)
    scene.collection.objects.link(cam)
    m = cam_truth["matrix"]
    c = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # Daz world -> Blender world; camera axes stay
    rot = [[sum(c[i][k] * m[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    loc = axes.point_to_blender((m[0][3], m[1][3], m[2][3]))
    from mathutils import Matrix
    cam.matrix_world = Matrix([rot[0] + [loc[0]], rot[1] + [loc[1]], rot[2] + [loc[2]], [0, 0, 0, 1]])
    return cam


def render(engine, path, samples=None, fmt="PNG"):
    scene = bpy.context.scene
    scene.render.engine = engine
    if engine == "CYCLES":
        scene.cycles.samples = samples or 256
    scene.render.image_settings.file_format = fmt
    if fmt == "OPEN_EXR":
        scene.render.image_settings.color_depth = "32"
    else:
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.color_depth = "8"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def load_pixels(path, decode):
    """Linear RGB as a (h, w, 3) array; decode: 'srgb' (Blender PNG), 'gamma22' (Iray PNG), 'linear' (EXR)."""
    img = bpy.data.images.load(path, check_existing=False)
    if decode != "linear":
        img.colorspace_settings.name = "Non-Color"  # raw stored values, decoded here
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[:, :, :3]
    if decode == "srgb":
        px = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    elif decode == "gamma22":
        px = px ** 2.2
    return px


def luminance(px):
    return px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722


def save_grid(rows, out):
    """PNGs of equal size: the paths of a row side by side, rows top to bottom (stored values, no colour
    conversion)."""
    def load(p):
        img = bpy.data.images.load(p, check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(h, w, 4)
    grid = np.concatenate([np.concatenate([load(p) for p in row], axis=1) for row in rows][::-1], axis=0)
    grid[..., 3] = 1.0  # Iray writes the dome with alpha 0
    img = bpy.data.images.new("grid", grid.shape[1], grid.shape[0], alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(grid.ravel())
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def save_row(paths, out):
    save_grid([paths], out)


# ---- region masks: every material emits its own id at the first surface a ray meets

Mask = namedtuple("Mask", "ids names owners kinds")


def _emission_material(ident):
    mm = bpy.data.materials.new("dbbMask")
    if mm.node_tree is None:
        mm.use_nodes = True
    nt = mm.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = float(ident)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return mm


def _coverage_socket(nt):
    """Where the importer's material takes its cutout opacity: the "Cutout Opacity" mix (thin glass, hair cards), else
    the Principled BSDF's Alpha."""
    cut = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeMixShader" and n.label == "Cutout Opacity"), None)
    if cut is not None:
        return cut.inputs["Fac"]
    bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled" and n.label != "Specular layer"),
                None)
    return bsdf.inputs["Alpha"] if bsdf is not None else None


def _cutout_mask_material(mat, ident):
    """A copy of mat that emits its id where its cutout opacity is above CUTOUT_THRESHOLD and lets rays through
    elsewhere."""
    mm = mat.copy()
    nt = mm.node_tree
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = float(ident)
    shader = em.outputs[0]
    cover = _coverage_socket(nt) if nt is not None else None
    if cover is not None and (cover.is_linked or cover.default_value < 1.0):
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = CUTOUT_THRESHOLD
        if cover.is_linked:
            nt.links.new(cover.links[0].from_socket, gt.inputs[0])
        else:
            gt.inputs[0].default_value = cover.default_value
        hole = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(gt.outputs[0], mix.inputs["Fac"])
        nt.links.new(hole.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        shader = mix.outputs[0]
    for out in [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]:
        nt.links.new(shader, out.inputs["Surface"])
    return mm


def mask_render(objects, path, bg_node, cutout=False):
    """cutout: plan item 18's mask, a surface counts only where its cutout opacity is above CUTOUT_THRESHOLD."""
    scene = bpy.context.scene
    ids, saved, mask_mats, owners, kinds = {}, [], {}, {}, {}

    def mask_of(mat, obj):
        if mat.name not in ids:
            ids[mat.name] = len(ids) + 1
            owners[mat.name] = obj.get("dbb_name") or obj.name
            kinds[mat.name] = mat.get("dbb_kind", "")
            mask_mats[mat.name] = _cutout_mask_material(mat, ids[mat.name]) if cutout and mat.node_tree \
                else _emission_material(ids[mat.name])
        return mask_mats[mat.name]

    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                continue
            saved.append((slot, mat))
            slot.material = mask_of(mat, obj)
    # materials that geometry nodes set (a shell's "Daz Shell" modifier) are not in the slots
    sockets = []
    for obj in objects:
        for mod in obj.modifiers:
            if mod.type != "NODES" or mod.node_group is None:
                continue
            for n in mod.node_group.nodes:
                if n.bl_idname == "GeometryNodeSetMaterial" and n.inputs["Material"].default_value is not None:
                    mat = n.inputs["Material"].default_value
                    sockets.append((n.inputs["Material"], mat))
                    n.inputs["Material"].default_value = mask_of(mat, obj)
    strength = bg_node.inputs["Strength"].default_value
    bg_node.inputs["Strength"].default_value = 0.0
    filt = scene.cycles.pixel_filter_type
    scene.cycles.pixel_filter_type = "BOX"
    try:
        render("CYCLES", path, samples=1, fmt="OPEN_EXR")
    finally:
        bg_node.inputs["Strength"].default_value = strength
        scene.cycles.pixel_filter_type = filt
        for slot, mat in saved:
            slot.material = mat
        for socket, mat in sockets:
            socket.default_value = mat
        for mm in mask_mats.values():
            bpy.data.materials.remove(mm)
    ids_img = np.rint(load_pixels(path, "linear")[..., 0]).astype(np.int32)
    return Mask(ids_img, {v: k for k, v in ids.items()}, {ids[k]: v for k, v in owners.items()},
                {ids[k]: v for k, v in kinds.items()})


def region_ratio(blender, iray, sel, dome_blender, dome_iray):
    """Mean luminance over sel, Blender over Iray, each divided by its own dome brightness (from the body shot: the
    close-ups show no background)."""
    if not sel.any():
        return None
    b = luminance(blender)[sel].mean() / max(1e-6, dome_blender)
    i = luminance(iray)[sel].mean() / max(1e-6, dome_iray)
    return round(float(b / max(1e-6, i)), 3)


def compare(blender, iray, sel, dome_blender, dome_iray):
    """Plan item 18: mean RGB over sel, each channel divided by the same channel of its renderer's dome; Blender over
    Iray as luminance ("lum") and per channel ("rgb")."""
    n = int(sel.sum())
    if not n:
        return None
    b = blender[sel].mean(axis=0) / np.maximum(1e-6, dome_blender)
    i = iray[sel].mean(axis=0) / np.maximum(1e-6, dome_iray)
    return {"lum": round(float(luminance(b) / max(1e-6, luminance(i))), 3),
            "rgb": [round(float(x / max(1e-6, y)), 3) for x, y in zip(b, i)], "pixels": n}


def blur(img, sigma):
    """Gaussian blur of a 2D array, edges extended."""
    r = max(1, int(3.0 * sigma + 0.5))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    h, w = img.shape
    p = np.pad(img, r, mode="edge")
    v = sum(k[i] * p[i:i + h, :] for i in range(2 * r + 1))
    return sum(k[i] * v[:, i:i + w] for i in range(2 * r + 1))


def stripes_detail(px, sel):
    """Bump detail on a swatch plate: the spread of the mean luminance of the rows (the stripes run along them) over the
    plate's box shrunk by 4 pixels, after removing a quadratic trend."""
    rows, cols = np.nonzero(sel)
    if rows.size < 400:
        return None
    y0, y1, x0, x1 = rows.min() + 4, rows.max() - 4, cols.min() + 4, cols.max() - 4
    rm = luminance(px)[y0:y1, x0:x1].mean(axis=1)
    t = np.arange(rm.size, dtype=np.float64)
    return float((rm - np.polyval(np.polyfit(t, rm, 2), t)).std())


# ---- controls: what a naive conversion does, and changes the plan item 18 checks must notice

def old_strand_shading(mat):
    """Strands as the importer drew them before 2026-12-05 (plan item 8.2): for Cycles a Principled Hair BSDF (colour
    parametrisation) fed the hair colour (dual lobe hair's hair lobe, else the base colour), the surface nodes for EEVEE
    only."""
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    out.target = "EEVEE"
    lobe = next((n for n in nt.nodes if n.label == "Hair lobe"), None)
    if lobe is not None:
        colour = lobe.inputs["Color"].default_value
    else:
        colour = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled").inputs["Base Color"].default_value
    hair = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    hair.parametrization = "COLOR"
    hair.inputs["Color"].default_value = tuple(colour)
    cycles = nt.nodes.new("ShaderNodeOutputMaterial")
    cycles.target = "CYCLES"
    nt.links.new(hair.outputs[0], cycles.inputs["Surface"])


def naive_materials(objects):
    """Thin-walled refraction as plain Principled transmission, cutout opacity ignored, strands shaded the old way
    (old_strand_shading; the caller also switches EEVEE's ray tracing off)."""
    changed = []
    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or mat.get("dbb_naive"):
                continue
            kind = mat.get("dbb_kind", "")
            nt = mat.node_tree
            if kind.endswith("/strands"):
                old_strand_shading(mat)
                mat["dbb_naive"] = True
                changed.append(mat.name)
                continue
            if kind.endswith("/thin_glass"):
                for n in list(nt.nodes):
                    nt.nodes.remove(n)
                b = nt.nodes.new("ShaderNodeBsdfPrincipled")
                b.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
                b.inputs["Roughness"].default_value = 0.0
                b.inputs["IOR"].default_value = 1.33
                b.inputs["Transmission Weight"].default_value = 1.0
                out = nt.nodes.new("ShaderNodeOutputMaterial")
                nt.links.new(b.outputs[0], out.inputs["Surface"])
                mat.use_raytrace_refraction = True
            for n in nt.nodes:
                if n.bl_idname == "ShaderNodeBsdfPrincipled" and n.inputs["Alpha"].is_linked:
                    for link in list(n.inputs["Alpha"].links):
                        nt.links.remove(link)
                    n.inputs["Alpha"].default_value = 1.0
            mat["dbb_naive"] = True
            changed.append(mat.name)
    return changed


def scale_input(nt, socket, factor):
    """Multiply what feeds a socket by factor (a constant, or a linked colour or value through a Vector Math node).
    Returns an undo function."""
    if socket.is_linked:
        src = socket.links[0].from_socket
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "SCALE"
        vm.inputs["Scale"].default_value = factor
        nt.links.new(src, vm.inputs[0])
        nt.links.new(vm.outputs["Vector"], socket)

        def undo():
            nt.links.new(src, socket)
            nt.nodes.remove(vm)
        return undo
    old = socket.default_value
    if hasattr(old, "__len__"):
        old = tuple(old)
        socket.default_value = tuple(x * factor for x in old[:3]) + old[3:]  # RGB scaled, alpha kept
    elif old * factor > socket.bl_rna.properties["default_value"].hard_max:
        # past the socket's range (Specular IOR Level 1): through a Value node, as the importer does
        n = nt.nodes.new("ShaderNodeValue")
        n.outputs[0].default_value = old * factor
        nt.links.new(n.outputs[0], socket)

        def undo():
            nt.nodes.remove(n)
        return undo
    else:
        socket.default_value = old * factor

    def undo():
        socket.default_value = old
    return undo


def principled_nodes(mat):
    """The material's Principled BSDFs with its surface's inputs: the surface and (plan item 18.2) its specular lobe,
    not thin glass's black "Specular layer"."""
    return [n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled" and n.label != "Specular layer"]


def control_base(materials, factor):
    undo = []
    for mat in materials:
        for b in principled_nodes(mat):
            undo.append(scale_input(mat.node_tree, b.inputs["Base Color"], factor))
    return undo


def control_specular(materials, factor):
    """Every Principled BSDF's specular level and coat weight x factor."""
    undo = []
    for mat in materials:
        for b in principled_nodes(mat):
            for name in ("Specular IOR Level", "Coat Weight"):
                undo.append(scale_input(mat.node_tree, b.inputs[name], factor))
    return undo


def control_bump(materials, factor):
    undo = []
    for mat in materials:
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeBump":
                undo.append(scale_input(mat.node_tree, n.inputs["Distance"], factor))
            elif n.bl_idname == "ShaderNodeNormalMap":
                undo.append(scale_input(mat.node_tree, n.inputs["Strength"], factor))
    return undo


# ---- characters

def name_independence(folder):
    """Each material renamed to another material's name: the recipes must not change."""
    pkg = package.read_package(folder)
    recs = [m for o in pkg.object_list() for m in o["materials"]]
    names = [m["name"] for m in recs]
    rotated = names[1:] + names[:1]

    def strip(r):
        return {k: v for k, v in r.items() if k != "warnings"}

    resolve = lambda p: package.resolve_image(folder, p)  # noqa: E731
    diffs = []
    for m, new in zip(recs, rotated):
        r1 = M.recipe(m, resolve)
        r2 = M.recipe(dict(m, name=new), resolve)
        if strip(r1) != strip(r2):
            diffs.append(m["name"])
    return {"materials": len(recs), "changed": diffs}


def run_case(run, name, case_truth, truth, version):
    folder = os.path.join(run, case_truth["package"])
    out_dir = os.path.join(run, name)
    importer = fresh_scene()
    report = importer.import_package(folder, bpy.context, subdivision=False)
    objects = [bpy.data.objects[v["object"]] for v in report["objects"].values()]
    missing = [w for w in report["warnings"] if "texture not found" in w]
    kinds = {}
    for m in report["materials"]:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    info = {"kinds": kinds, "materials": report["materials"], "warnings": report["warnings"],
            "name_independence": name_independence(folder)}
    checks = {
        "textures_found": not missing,
        "every_material_classified": len(report["materials"]) == sum(len(o["materials"]) for o in
                                                                     package.read_package(folder).object_list()),
        "recognition_name_independent": not info["name_independence"]["changed"],
    }
    wanted = case_truth.get("checks", ["eyes", "lashes"])
    skin_wanted = "skin" in wanted
    hair_pattern = re.compile(case_truth["hair"]) if case_truth.get("hair") else None
    if "hair" in wanted:
        # the import, not the test, sets Cycles' transparent bounces (when it brings cutout surfaces) and EEVEE's ray
        # tracing (when it brings strands)
        info["scene_settings"] = report.get("scene", {})
        if any(m["transparent"] for m in report["materials"]):
            checks["transparent_bounces"] = bpy.context.scene.cycles.transparent_max_bounces >= MIN_TRANSPARENT_BOUNCES
        if any(o.type == "CURVES" for o in objects):
            checks["eevee_raytracing"] = bool(bpy.context.scene.eevee.use_raytracing)
    device = use_gpu()  # after read_factory_settings, which resets the preferences
    info["cycles_device"] = device
    bg_node = setup_scene(truth["environment"], truth["size"], device, keep_bounces="hair" in wanted)
    tag = version.split(" ")[0].replace(".", "")
    masks = {}  # shot -> (first-surface mask, cutout-aware mask), made once and reused by the controls

    def shot_render(shot, cam_name, suffix="", engines=ENGINES, iray_name=None, bg=None):
        """Masks, Iray pixels and one render per engine for a shot; returns (masks, iray, {engine: px}). bg: the
        background node of the world in use, when not the dome; iray_name: the Iray image, when not iray-<shot>.png."""
        bpy.context.scene.camera = make_camera(cam_name, case_truth["shots"][shot])
        if shot not in masks:
            masks[shot] = (mask_render(objects, os.path.join(out_dir, f"mask-{tag}-{shot}.exr"), bg or bg_node),
                           mask_render(objects, os.path.join(out_dir, f"mask-cutout-{tag}-{shot}.exr"), bg or bg_node,
                                       cutout=True))
        iray_path = os.path.join(out_dir, iray_name or f"iray-{shot}.png")
        row, pixels = [iray_path], {}
        for engine in engines:
            path = os.path.join(out_dir, f"blender-{tag}-{engine.lower()}-{shot}{suffix}.png")
            render(engine, path)
            row.append(path)
            pixels[engine] = load_pixels(path, "srgb")
        save_row(row, os.path.join(out_dir, f"compare-{tag}-{shot}{suffix}.png"))
        return masks[shot], load_pixels(iray_path, "gamma22"), pixels

    def regions(mask):
        ids, names, owners = mask.ids, mask.names, mask.owners
        eyes = np.isin(ids, [i for i, n in names.items() if EYE.match(base_name(n))])
        lash = np.isin(ids, [i for i, n in names.items() if LASH.search(base_name(n))])
        hair = np.isin(ids, [i for i, o in owners.items() if hair_pattern and hair_pattern.search(o)])
        return {"eyes": eyes, "lashes": lash, "hair": hair}

    def per_material(mask, pixels, iray, dome):
        """plan item 18: {engine: {material: compare}} over the cutout-aware mask"""
        out = {}
        for engine, px in pixels.items():
            out[engine] = {}
            for i, n in mask.names.items():
                sel = mask.ids == i
                if sel.sum() >= 200:
                    out[engine][base_name(n)] = compare(px, iray, sel, dome[engine + "_rgb"], dome["iray_rgb"])
        return out

    shots = [s for s in SHOTS if s in case_truth["shots"]]
    hair_shots = [s for s in shots if s != "body"]
    ratios, missing_shots, item18, kinds18 = {}, [], {}, {}
    # the dome in the body shot, the scale for every shot: {"iray": .., engine: .., "<name>_rgb": [r, g, b]}
    dome = None
    for shot in shots:
        if not os.path.isfile(os.path.join(out_dir, f"iray-{shot}.png")):
            missing_shots.append(shot)
            continue
        (mask, cut), iray, pixels = shot_render(shot, "dbb_" + shot)
        bg = mask.ids == 0
        if dome is None:
            if bg.sum() < 1000:
                raise RuntimeError(f"{name}/{shot}: too little background to calibrate ({int(bg.sum())} pixels)")
            dome = {"iray": float(luminance(iray)[bg].mean()), "iray_rgb": iray[bg].mean(axis=0)}
            for e, px in pixels.items():
                dome[e] = float(luminance(px)[bg].mean())
                dome[e + "_rgb"] = px[bg].mean(axis=0)
        reg = regions(mask)
        per = {f"{k}_pixels": int(v.sum()) for k, v in reg.items()}
        per["background_pixels"] = int(bg.sum())
        for engine, px in pixels.items():
            e = {k: region_ratio(px, iray, v, dome[engine], dome["iray"]) for k, v in reg.items()}
            e["materials"] = {}
            for i, n in mask.names.items():
                sel = mask.ids == i
                if sel.sum() >= 200:
                    e["materials"][base_name(n)] = region_ratio(px, iray, sel, dome[engine], dome["iray"])
            per[engine] = e
        ratios[shot] = per
        if skin_wanted:
            kinds18.update({base_name(n): cut.kinds[i] for i, n in cut.names.items()})
            reg18 = regions(cut)
            item18[shot] = {"materials": per_material(cut, pixels, iray, dome),
                            "regions": {e: {k: compare(px, iray, v, dome[e + "_rgb"], dome["iray_rgb"])
                                            for k, v in reg18.items() if k != "hair"} for e, px in pixels.items()}}
    if skin_wanted and dome and case_truth.get("detail"):
        item18["cheek"] = cheek_detail(case_truth["detail"], objects, shot_render, dome, truth["environment"])
    info["shots"] = ratios
    info["dome"] = {k: (round(v, 4) if isinstance(v, float) else [round(float(x), 4) for x in v])
                    for k, v in (dome or {}).items()}
    if missing_shots:
        info["missing_shots"] = missing_shots

    # calibration: the dome itself, Blender against Iray (same radiance in both scenes)
    checks["dome_calibration"] = dome is not None and all(0.9 <= dome[e] / dome["iray"] <= 1.1 for e in ENGINES)
    eyes_shot = ratios.get("eyes")
    for engine in ENGINES:
        for region in ("eyes", "lashes"):
            if region in wanted:
                checks[region_check(region, engine)] = region_ok(region, eyes_shot[engine][region] if eyes_shot else None)
        if "hair" in wanted:
            checks[region_check("hair", engine)] = bool(hair_shots) and all(
                shot in ratios and region_ok("hair", ratios[shot][engine]["hair"]) for shot in hair_shots)
    skin_rows = {}
    if skin_wanted:
        info["item18"] = item18
        skin_rows = skin_choice(item18, kinds18)
        info["skin"] = skin_rows
        checks.update(skin_checks(skin_rows, item18))

    # negative controls; main() requires each check to fail under a control for some case
    failed = {}
    if dome and (("eyes" in wanted and eyes_shot) or "hair" in wanted):
        control_shots = (["eyes"] if "eyes" in wanted and eyes_shot else []) + \
            [s for s in hair_shots if s in ratios and "hair" in wanted]
        if "hair" in wanted:
            # Blender's default transparent bounces, Cycles only (EEVEE has no such limit)
            cycles = bpy.context.scene.cycles
            kept = cycles.transparent_max_bounces
            cycles.transparent_max_bounces = BLENDER_DEFAULT_TRANSPARENT_BOUNCES
            bounces = {}
            for shot in control_shots:
                (mask, _cut), iray, pixels = shot_render(shot, f"dbb_{shot}_bounces", "-bounces8", engines=("CYCLES",))
                bounces[shot] = region_ratio(pixels["CYCLES"], iray, regions(mask)["hair"],
                                             dome["CYCLES"], dome["iray"])
            cycles.transparent_max_bounces = kept
            info["bounces8_hair"] = bounces
            failed[region_check("hair", "CYCLES")] = any(v is not None and not region_ok("hair", v)
                                                         for v in bounces.values())
        # plan item 18 controls that change materials run before the naive ones replace them
        if skin_wanted and skin_rows:
            failed.update(skin_controls(skin_rows, item18, objects, shot_render, dome, per_material))
        info["naive_changed"] = naive_materials(objects)
        eevee = bpy.context.scene.eevee
        kept_rt = eevee.use_raytracing
        if any(o.type == "CURVES" for o in objects):
            eevee.use_raytracing = False  # strands the old way: EEVEE without ray tracing
        naive, naive18 = {}, {}
        for shot in control_shots:
            (mask, cut), iray, pixels = shot_render(shot, f"dbb_{shot}_naive", "-naive")
            reg = regions(mask)
            naive[shot] = {e: {k: region_ratio(px, iray, v, dome[e], dome["iray"]) for k, v in reg.items()}
                           for e, px in pixels.items()}
            if skin_wanted:
                reg18 = regions(cut)
                naive18[shot] = {e: {k: compare(px, iray, reg18[k], dome[e + "_rgb"], dome["iray_rgb"])
                                     for k in ("eyes", "lashes")} for e, px in pixels.items()}
        eevee.use_raytracing = kept_rt
        info["naive"] = naive
        for e in ENGINES:
            for r in ("eyes", "lashes", "hair"):
                if r not in wanted:
                    continue
                vals = [naive[s][e][r] for s in (["eyes"] if r != "hair" else hair_shots) if s in naive]
                hit = any(v is not None and not region_ok(r, v) for v in vals)
                failed[region_check(r, e)] = failed.get(region_check(r, e), False) or hit
        if skin_wanted and "eyes" in naive18:
            info["naive18"] = naive18
            for e in ENGINES:
                for r in ("eyes", "lashes"):
                    c = naive18["eyes"][e][r]
                    failed[f"{r}_like_iray_{short(e)}"] = not within(c["lum"] if c else None, EYE_BOUNDS[e])
        info["controls_failed"] = failed
    return checks, info, failed


def cheek_detail(det, objects, shot_render, dome, strength):
    """Plan item 18.1, bump detail: the cheek close-up under the sky with the bump and normal maps as imported, then
    with every one of them off (as the Daz side turned them off), then, the control, the skin's tripled. Per renderer:
    the spread of a band-pass (DETAIL_SIGMAS) of the luminance difference on - off, divided by the renderer's dome, over
    the largest skin material shrunk away from its edges; the colour texture cancels in the difference, the shading of
    the bumps stays. Under the uniform dome a diffuse surface hardly shows its bumps, and the face shot's 0.5 mm pixels
    average the pores away: tripling the bumps there changed the old band-pass of the face by under 10 %."""
    scene = bpy.context.scene
    kept = scene.world
    world, bg = sky_world(det["hdr"], strength)
    mats = {s.material.name: s.material for o in objects for s in o.material_slots if s.material is not None}
    skin = [m for m in mats.values() if m.get("dbb_kind", "").endswith("/skin")]
    scene.world = world
    try:
        (_mask, cut), iray_on, on = shot_render("cheek", "dbb_cheek", bg=bg)
        undo = control_bump(mats.values(), 0.0)
        try:
            _masks, iray_off, off = shot_render("cheek", "dbb_cheek_nobump", "-nobump", iray_name=det["off"], bg=bg)
        finally:
            for u in undo:
                u()
        undo = control_bump(skin, CHARACTER_BUMP_CONTROL)
        try:
            _masks, _iray, on3 = shot_render("cheek", "dbb_cheek_bump3", "-bump3", bg=bg)
        finally:
            for u in undo:
                u()
    finally:
        scene.world = kept
    best = None
    for i, n in cut.names.items():
        if cut.kinds[i].endswith("/skin"):
            count = int((cut.ids == i).sum())
            if best is None or count > best[1]:
                best = (i, count, base_name(n))
    if best is None:
        return None
    inner = blur((cut.ids == best[0]).astype(np.float64), 3.0) > 0.999
    if inner.sum() < 2000:
        return None

    def spread(a, b, d, sigmas=DETAIL_SIGMAS):
        diff = (luminance(a) - luminance(b)) / max(1e-6, d)
        return float((blur(diff, sigmas[0]) - blur(diff, sigmas[1]))[inner].std())

    iray = spread(iray_on, iray_off, dome["iray"])
    out = {"material": best[2], "pixels": int(inner.sum()), "iray": round(iray, 6), "ratio": {}, "control": {},
           "bands": {}}
    for e in on:
        out[e] = round(spread(on[e], off[e], dome[e]), 6)
        out["ratio"][e] = round(out[e] / max(1e-9, iray), 3)
        out["control"][e] = round(spread(on3[e], off[e], dome[e]) / max(1e-9, iray), 3)
    # the same at a coarser band, as information
    coarse = (2.0, 8.0)
    i2 = spread(iray_on, iray_off, dome["iray"], coarse)
    out["bands"]["2-8"] = {"iray": round(i2, 6),
                           **{e: round(spread(on[e], off[e], dome[e], coarse) / max(1e-9, i2), 3) for e in on}}
    return out


def skin_choice(item18, kinds18):
    """Each skin material and the shot where it covers most pixels (Cycles' mask is the same for both engines)."""
    rows = {}
    for n, kind in kinds18.items():
        if not kind.endswith("/skin"):
            continue
        best = None
        for shot, d in item18.items():
            if "materials" not in d:  # the cheek close-up measures bump detail only
                continue
            c = d["materials"]["CYCLES"].get(n)
            if c and (best is None or c["pixels"] > best[1]):
                best = (shot, c["pixels"])
        if best is None or best[1] < SKIN_MIN_PIXELS:
            continue
        rows[n] = {"shot": best[0], "thin": bool(EAR.match(n)),
                   **{e: item18[best[0]]["materials"][e][n] for e in ENGINES}}
    return rows


def skin_checks(rows, item18):
    checks = {"skin_materials_measured": bool(rows)}
    for n, row in rows.items():
        bounds = THIN_BOUNDS if row["thin"] else SKIN_BOUNDS
        for e in ENGINES:
            checks[f"skin_{n}_{short(e)}"] = within(row[e]["lum"], bounds[e])
        checks[f"skin_{n}_channels_cycles"] = all(within(x, CHANNEL_BOUNDS) for x in row["CYCLES"]["rgb"])
    eyes = item18.get("eyes")
    for e in ENGINES:
        for r in ("eyes", "lashes"):
            c = eyes["regions"][e][r] if eyes else None
            checks[f"{r}_like_iray_{short(e)}"] = within(c["lum"] if c else None, EYE_BOUNDS[e])
        d = item18.get("cheek")
        checks[f"bump_detail_{short(e)}"] = within(d["ratio"].get(e) if d else None, DETAIL_BOUNDS)
    return checks


def skin_controls(rows, item18, objects, shot_render, dome, per_material):
    """Every skin material's base colour halved: the skin and channel checks must fail; bump distances and normal map
    strengths tripled (rendered by cheek_detail): the detail checks must fail. Returns {check: failed under its
    control}."""
    mats = {}
    for obj in objects:
        for slot in obj.material_slots:
            if slot.material is not None and slot.material.get("dbb_kind", "").endswith("/skin"):
                mats[slot.material.name] = slot.material
    failed = {}
    undo = control_base(mats.values(), 0.5)
    try:
        for shot in sorted({r["shot"] for r in rows.values()}):
            (_mask, cut), iray, pixels = shot_render(shot, f"dbb_{shot}_base_half", "-base-half")
            got = per_material(cut, pixels, iray, dome)
            for n, row in rows.items():
                if row["shot"] != shot:
                    continue
                bounds = THIN_BOUNDS if row["thin"] else SKIN_BOUNDS
                for e in ENGINES:
                    c = got[e].get(n)
                    failed[f"skin_{n}_{short(e)}"] = not within(c["lum"] if c else None, bounds[e])
                c = got["CYCLES"].get(n)
                failed[f"skin_{n}_channels_cycles"] = not (c and all(within(x, CHANNEL_BOUNDS) for x in c["rgb"]))
    finally:
        for u in undo:
            u()
    d = item18.get("cheek")
    for e in ENGINES:
        failed[f"bump_detail_{short(e)}"] = not within(d["control"].get(e) if d else None, DETAIL_BOUNDS)
    return failed


def region_check(region, engine):
    return {"eyes": f"eyes_not_dark_or_glowing_{short(engine)}", "lashes": f"lashes_not_dark_{short(engine)}",
            "hair": f"hair_brightness_{short(engine)}"}[region]


def region_ok(region, v):
    if v is None:
        return False
    if region == "eyes":
        return MIN_RATIO <= v <= MAX_EYE_RATIO
    if region == "hair":
        return MIN_RATIO <= v <= MAX_HAIR_RATIO
    return v >= MIN_RATIO


# ---- swatches (plan item 18.1)

def run_swatches(run, truth, version):
    st = truth["swatches"]
    sw_dir = os.path.join(run, "swatches")
    tag = version.split(" ")[0].replace(".", "")
    raw, domes, grids, info = {}, {}, {}, {"warnings": {}, "materials": {}}
    ctl_raw = {}  # control kind -> variant -> swatch -> the same as raw
    for variant, pkg in st["packages"].items():
        importer = fresh_scene()
        report = importer.import_package(os.path.join(run, pkg), bpy.context, subdivision=False)
        info["warnings"][variant] = report["warnings"]
        info["materials"][variant] = {m["object"]: m["kind"] for m in report["materials"]}
        objects = [bpy.data.objects[v["object"]] for v in report["objects"].values()]
        by_node = {o.get("dbb_name"): o for o in objects}
        device = use_gpu()
        info["cycles_device"] = device
        scene = bpy.context.scene
        bg_uniform = setup_scene(truth["environment"], st["size"], device)
        worlds = {"uniform": (scene.world, bg_uniform), "sky": sky_world(st["hdr"]["sky"], truth["environment"])}
        backgrounds = {k: [] for k in ("iray",) + ENGINES}
        raw[variant], grids[variant] = {}, []

        def measure(name, s, suffix="", engines=ENGINES):
            scene.world, bg = worlds[s["light"]]
            scene.camera = make_camera(f"dbb_sw_{name}{suffix}", s["camera"])
            mask = mask_render(objects, os.path.join(sw_dir, f"mask-{tag}-{variant}-{name}.exr"), bg, cutout=True)
            sel = np.isin(mask.ids, [i for i, o in mask.owners.items() if o == s["node"]])
            iray_path = os.path.join(sw_dir, f"iray-{variant}-{name}.png")
            px, row = {"iray": load_pixels(iray_path, "gamma22")}, [iray_path]
            for engine in engines:
                path = os.path.join(sw_dir, f"blender-{tag}-{engine.lower()}-{variant}-{name}{suffix}.png")
                render(engine, path)
                row.append(path)
                px[engine] = load_pixels(path, "srgb")
            r = {"pixels": int(sel.sum()), **{k: p[sel].mean(axis=0) for k, p in px.items()}}
            if name in BUMP_SWATCHES + (FLAT_SWATCH,):
                r["detail"] = {k: stripes_detail(p, sel) for k, p in px.items()}
            return r, px, mask, row

        for name, s in st["swatches"].items():
            if variant not in s["variants"]:
                continue
            r, px, mask, row = measure(name, s)
            raw[variant][name] = r
            grids[variant].append(row)
            if s["light"] == "uniform":
                bg = mask.ids == 0
                for k, p in px.items():
                    backgrounds[k].append(p[bg].mean(axis=0))
            # controls (plan item 18.1): a change each check must notice, for every swatch it checks
            mats = [slot.material for slot in by_node[s["node"]].material_slots if slot.material is not None]
            controls = []
            if variant in brightness_variants(name):
                factor = THIN_BASE_CONTROL if name in THIN_SWATCHES else BASE_CONTROL
                controls.append(("base", lambda: control_base(mats, factor)))
            if variant == "full" and name in SPECULAR_SWATCHES:
                controls.append(("specular", lambda: control_specular(mats, SPECULAR_CONTROL)))
            if variant == "full" and name in BUMP_SWATCHES:
                controls.append(("bump", lambda: control_bump(mats, BUMP_CONTROL)))
            for kind, make in controls:
                undo = make()
                try:
                    ctl_raw.setdefault(kind, {}).setdefault(variant, {})[name] = measure(name, s, "-" + kind)[0]
                finally:
                    for u in undo:
                        u()
        domes[variant] = {k: np.mean(v, axis=0) for k, v in backgrounds.items() if v}
        if grids[variant]:
            save_grid(grids[variant], os.path.join(sw_dir, f"compare-{tag}-{variant}.png"))
    checks, info = swatch_results(raw, domes, ctl_raw, info)
    if "set" in st:
        worst, count = exported_colours(run, st)
        info["exported_colours"] = {"worst": worst, "count": count}
        checks["swatch_colours_exported"] = worst is not None and count > 0 and worst <= COLOUR_EXPORT_TOLERANCE
    return checks, info


def exported_colours(run, st):
    """Every colour a swatch was given, as its package holds it, against the value asked for: the worst error per
    channel, relative (below 0.05 against 0.05). Returns (worst, colours compared), worst None when one is missing."""
    worst, count = 0.0, 0
    for variant, by_name in st["set"].items():
        pkg = package.read_package(os.path.join(run, st["packages"][variant]))
        mats = {o.get("label"): o["materials"][0] for o in pkg.object_list() if o.get("materials")}
        for name, props in by_name.items():
            got = mats.get(f"dbb_sw_{name}", {}).get("properties", {})
            for label, want in props.items():
                if not (isinstance(want, list) and len(want) == 3):
                    continue
                have = (got.get(label) or {}).get("value")
                if not (isinstance(have, list) and len(have) == 3):
                    return None, count
                worst = max([worst] + [abs(h - w) / max(w, 0.05) for w, h in zip(want, have)])
                count += 1
    return round(worst, 5), count


def swatch_results(raw, domes, ctl_raw, info):
    def dome(variant, k):
        return (domes.get(variant) or {}).get(k, domes["full"][k])

    def cal(r, variant, k):
        return r[k] / np.maximum(1e-6, dome(variant, k))

    def ratio(r, variant, e):
        b, i = cal(r, variant, e), cal(r, variant, "iray")
        return {"lum": round(float(luminance(b) / max(1e-6, luminance(i))), 3),
                "rgb": [round(float(x / max(1e-6, y)), 3) for x, y in zip(b, i)]}

    def spec(full, nospec, e):
        # 1 + the error of the specular part (full minus nospec) over Iray's, or over SPEC_FLOOR x Iray's nospec
        # brightness where Iray's specular part is smaller (rough and occluded layers add little or even darken)
        db = luminance(cal(full, "full", e)) - luminance(cal(nospec, "nospec", e))
        di = luminance(cal(full, "full", "iray")) - luminance(cal(nospec, "nospec", "iray"))
        scale = max(abs(di), SPEC_FLOOR * luminance(cal(nospec, "nospec", "iray")))
        return round(float(1.0 + (db - di) / scale), 3) if scale > 1e-6 else None

    def bump(r, e):
        d = r.get("detail") or {}
        if d.get(e) is None or not d.get("iray"):
            return None
        return round(float((d[e] / luminance(dome("full", e))) / (d["iray"] / luminance(dome("full", "iray")))), 3)

    checks, controls, table = {}, {}, {}
    checks["swatch_dome_calibration"] = bool(domes) and all(
        0.9 <= luminance(d[e]) / luminance(d["iray"]) <= 1.1 for d in domes.values() for e in ENGINES)
    info["domes"] = {v: {k: [round(float(x), 4) for x in c] for k, c in d.items()} for v, d in domes.items()}
    for variant, by in raw.items():
        for name, r in by.items():
            table.setdefault(name, {})[variant] = {e: ratio(r, variant, e) for e in ENGINES}
            table[name][variant]["pixels"] = r["pixels"]
    for e in ENGINES:
        s = short(e)
        for name in DIFFUSE_SWATCHES + SPECULAR_SWATCHES + THIN_SWATCHES:
            bounds = THIN_SWATCH_BOUNDS if name in THIN_SWATCHES else DIFFUSE_BOUNDS
            for v in brightness_variants(name):
                if name in raw.get(v, {}):
                    checks[f"swatch {name} {v} {s}"] = within(table[name][v][e]["lum"], bounds[e])
                if name in ctl_raw.get("base", {}).get(v, {}):
                    r = ratio(ctl_raw["base"][v][name], v, e)["lum"]
                    table[name][f"{v}_base_control_{s}"] = r
                    controls[f"swatch {name} {v} {s}"] = not within(r, bounds[e])
        for name in SPECULAR_SWATCHES:
            if name in raw.get("nospec", {}):
                sv = spec(raw["full"][name], raw["nospec"][name], e)
                table[name]["specular_" + s] = sv
                checks[f"swatch {name} specular {s}"] = within(sv, SPEC_BOUNDS[e])
                r = ctl_raw.get("specular", {}).get("full", {}).get(name)
                if r is not None:
                    table[name]["specular_control_" + s] = spec(r, raw["nospec"][name], e)
                    controls[f"swatch {name} specular {s}"] = not within(table[name]["specular_control_" + s],
                                                                         SPEC_BOUNDS[e])
        for name in BUMP_SWATCHES + (FLAT_SWATCH,):
            if name in raw.get("full", {}):
                table[name]["detail_" + s] = bump(raw["full"][name], e)
                table[name]["detail_raw"] = {k: (round(v, 5) if v is not None else None)
                                             for k, v in (raw["full"][name].get("detail") or {}).items()}
                if name != FLAT_SWATCH:
                    checks[f"swatch {name} detail {s}"] = within(table[name]["detail_" + s], DETAIL_BOUNDS)
                r = ctl_raw.get("bump", {}).get("full", {}).get(name)
                if r is not None:
                    table[name]["detail_control_" + s] = bump(r, e)
                    controls[f"swatch {name} detail {s}"] = not within(bump(r, e), DETAIL_BOUNDS)
    info["swatches"] = table
    info["controls_failed"] = controls
    # every swatch check that passes must have been shown red by its control
    for k in [k for k, v in checks.items() if v and k != "swatch_dome_calibration"]:
        checks[f"negative_control: {k}"] = bool(controls.get(k))
    return checks, info


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    version = bpy.app.version_string
    only = args.get("case")
    checks, info, controls = {}, {"blender": version}, {}
    for name, case_truth in truth["cases"].items():
        if only and name != only:
            continue
        c, i, failed = run_case(run, name, case_truth, truth, version)
        info[name] = i
        for k, v in c.items():
            checks[f"{name}: {k}"] = v
        for k, v in failed.items():
            controls.setdefault(k, [])
            if v:
                controls[k].append(name)
        _ext.write_result(os.path.join(run, name, f"render-compare-{version.split(' ')[0]}.json"),
                          {"checks": c, "info": i})
    # every eye/lash/hair check the run made must be shown to go red under a control, for at least one character
    made = {k.split(": ", 1)[1] for k in checks if ": " in k}
    for engine in ENGINES:
        for region in ("eyes", "lashes", "hair"):
            k = region_check(region, engine)
            if k in made:
                checks[f"negative_control: {k}"] = bool(controls.get(k))
    # plan item 18: every skin, eye, lash and detail check that passes for a character must fail under its control
    for k in sorted(made):
        item18 = k.startswith(("skin_", "eyes_like_iray", "lashes_like_iray", "bump_detail"))
        if item18 and k != "skin_materials_measured":
            passing = [n for n in truth["cases"] if checks.get(f"{n}: {k}")]
            if passing:
                checks[f"negative_control: {k}"] = all(n in controls.get(k, []) for n in passing)
    info["negative_control_failed_for"] = controls
    if truth.get("swatches") and (not only or only == "swatches"):
        c, i = run_swatches(run, truth, version)
        info["swatches"] = i
        checks.update({f"swatches: {k}": v for k, v in c.items()})
        _ext.write_result(os.path.join(run, "swatches", f"render-compare-{version.split(' ')[0]}.json"),
                          {"checks": c, "info": i})
    _ext.finish(args, checks, info)


main()
