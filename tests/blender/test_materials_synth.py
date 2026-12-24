# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5 on generated data: every surface class becomes the intended node set-up, in Cycles and EEVEE.

Run: cargo xtask blender-run --version all tests/blender/test_materials_synth.py
No Daz content: the materials and textures are made here (property labels as Daz names them).
"""

import copy
import os
import shutil
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402


def write_png(path, rgba, size=8):
    img = bpy.data.images.new(os.path.basename(path), size, size, alpha=True)
    img.pixels.foreach_set(list(rgba) * (size * size))
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def prop(value, image=None):
    return {"value": list(value) if isinstance(value, tuple) else value, "image": image}


def materials(tmp):
    d = tmp.replace("\\", "/")
    uber = {"Base Mixing": prop("PBR Metallicity/Roughness"), "Thin Walled": prop(True),
            "Glossy Layered Weight": prop(0.5), "Glossy Roughness": prop(0.2), "UV Set": prop("Default")}

    def u(name, **extra):
        p = copy.deepcopy(uber)
        p.update(extra)
        return {"name": name, "shader": "Iray Uber", "properties": p}

    return [
        {"name": "Skin", "shader": "PBRSkin", "properties": {
            # one file as colour (Base Color, Translucency Color) and as data (Translucency Weight)
            "Base Color": prop((1.0, 1.0, 1.0), f"{d}/skin.png"),
            "Translucency Enable": prop(True), "Translucency Weight": prop(0.7, f"{d}/skin.png"),
            "Translucency Color": prop((1.0, 1.0, 1.0), f"{d}/skin.png"),
            "Transmitted Color": prop((0.9, 0.3, 0.2)), "Transmitted Measurement Distance": prop(0.5),
            "Dual Lobe Specular Enable": prop(True), "Dual Lobe Specular Weight": prop(1.0),
            "Dual Lobe Specular Reflectivity": prop(0.5), "Specular Lobe 1 Roughness": prop(0.5),
            "Specular Lobe 2 Roughness Mult": prop(0.5), "Dual Lobe Specular Ratio": prop(0.2),
        }},
        u("EyeMoisture", **{"Refraction Weight": prop(1.0), "Refraction Index": prop(1.38),
                            "Normal Map": prop(1.0, "textures/layered_normal.png")}),
        u("Lashes", **{"Base Color": prop((0.02, 0.02, 0.02)), "Cutout Opacity": prop(1.0, f"{d}/lash_c.png")}),
        u("Glass", **{"Thin Walled": prop(False), "Refraction Weight": prop(1.0), "Refraction Index": prop(1.45)}),
        u("Leaf", **{"Translucency Weight": prop(0.5), "Translucency Color": prop((0.2, 0.6, 0.1))}),
        u("Cloth", **{"Base Mixing": prop("PBR Specular/Glossiness"), "Glossiness": prop(0.6, f"{d}/lash_c.png"),
                      "Horizontal Tiles": prop(2.0)}),
        {"name": "Hair", "shader": "Blended Dual Lobe Hair", "properties": {
            "Hair Root Color": prop((0.05, 0.03, 0.02)), "Hair Tip Color": prop((0.3, 0.2, 0.1)),
            "Hair Root Highlight": prop((0.5, 0.5, 0.5)), "Hair Tip Highlight": prop((0.8, 0.8, 0.8)),
            "Root Transmission Color": prop((0.1, 0.05, 0.02)), "Tip Transmission Color": prop((0.4, 0.3, 0.2)),
            "Glossy Layer Weight": prop(0.8), "Base Roughness": prop(0.4), "Highlight Weight": prop(0.2),
            "Highlight Roughness": prop(0.2), "Roughness Squared": prop(True),
            "Cutout Opacity": prop(1.0, f"{d}/lash_c.png"), "UV Set": prop("Default"),
        }},
    ]


EXPECTED = ["pbrskin/skin", "uber/thin_glass", "uber/cutout", "uber/glass", "uber/thin_translucent", "uber/opaque",
            "hair/hair_card"]


def build_package(folder, mats):
    manifest, objects = synth.cube_figure_package()
    fig = objects["CubeFigure"]
    fig["materials"] = mats
    fig["mesh"]["face_materials"] = [i % len(mats) for i in range(len(fig["mesh"]["faces"]))]
    package.write_package(folder, manifest, objects)


def node_signature(mat):
    return sorted(n.bl_idname for n in mat.node_tree.nodes)


def render_center(engine, path):
    scene = bpy.context.scene
    scene.render.engine = engine
    scene.render.resolution_x = scene.render.resolution_y = 16
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.filepath = path
    if engine == "CYCLES":
        scene.cycles.samples = 16
        scene.cycles.device = "CPU"
    else:
        scene.eevee.taa_render_samples = 4
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    px = list(img.pixels)
    w = img.size[0]
    i = ((w // 2) * w + w // 2) * 4
    out = px[i:i + 3]
    bpy.data.images.remove(img)
    return out


def naive_glass():
    """Negative control: thin refraction as plain Principled transmission (what makes Daz eyes dark in Cycles)."""
    m = bpy.data.materials.new("NaiveGlass")
    b = next(n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.0
    b.inputs["IOR"].default_value = 1.38
    b.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    return m


def lit_through(cover_mats, tmp):
    """A white diffuse plane (the iris) lit by a sun through a covering plane (the eye moisture).

    Returns, per engine and cover material, the brightness at the centre relative to the plane without a cover.
    """
    scene = bpy.context.scene
    for o in scene.objects:
        o.hide_render = True
    scene.world = bpy.data.worlds.new("Black")
    scene.world.color = (0.0, 0.0, 0.0)
    scene.view_settings.view_transform = "Standard"
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0.0, 1.0, 0.0), rotation=(1.5707963, 0.0, 0.0))
    iris = bpy.data.materials.new("Iris")
    next(n for n in iris.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled").inputs[
        "Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
    bpy.context.object.data.materials.append(iris)
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0.0, 0.0, 0.0), rotation=(1.5707963, 0.0, 0.0))
    cover = bpy.context.object
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (1.4, 0.0, 0.3)  # from the camera side, slightly oblique
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(cam)
    cam.location = (0.0, -5.0, 0.0)
    cam.rotation_euler = (1.5707963, 0.0, 0.0)
    cam.data.lens = 200.0
    scene.camera = cam
    out = {}
    for engine in ("CYCLES", "BLENDER_EEVEE"):
        cover.hide_render = True
        ref = render_center(engine, os.path.join(tmp, f"ref_{engine}.exr"))
        cover.hide_render = False
        out[engine] = {}
        for label, m in cover_mats.items():
            cover.data.materials.clear()
            cover.data.materials.append(m)
            px = render_center(engine, os.path.join(tmp, f"{label}_{engine}.exr"))
            out[engine][label] = round(sum(px) / max(1e-6, sum(ref)), 3)
    return out


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "pkg", "textures"))
        write_png(os.path.join(tmp, "skin.png"), (0.8, 0.5, 0.4, 1.0))
        write_png(os.path.join(tmp, "lash_c.png"), (0.5, 0.5, 0.5, 1.0))
        write_png(os.path.join(tmp, "pkg", "textures", "layered_normal.png"), (0.5, 0.5, 1.0, 1.0))
        mats = materials(tmp)
        build_package(os.path.join(tmp, "pkg"), mats)
        report = importer.import_package(os.path.join(tmp, "pkg"), bpy.context)
        info["warnings"] = report["warnings"]
        kinds = [m["kind"] for m in report["materials"] if m["object"] == "Cube Figure"]
        info["kinds"] = kinds
        checks["kinds"] = kinds == EXPECTED
        checks["no_missing_textures"] = not any("not found" in w for w in report["warnings"])

        obj = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        by_name = {m["dbb_kind"]: m for m in obj.data.materials}
        sig = {k: node_signature(m) for k, m in by_name.items()}

        # one file used as colour and as data: two images with the right colour spaces
        skin_imgs = [i for i in bpy.data.images if os.path.basename(i.filepath) == "skin.png"]
        spaces = sorted(i.colorspace_settings.name for i in skin_imgs)
        info["skin_image_spaces"] = spaces
        checks["colour_and_data_images"] = spaces == ["Non-Color", "sRGB"]
        rel = [i for i in bpy.data.images if os.path.basename(i.filepath) == "layered_normal.png"]
        checks["package_texture_resolved"] = len(rel) == 1 and os.path.isfile(bpy.path.abspath(rel[0].filepath))

        skin = by_name["pbrskin/skin"].node_tree.nodes
        bsdf = next(n for n in skin if n.bl_idname == "ShaderNodeBsdfPrincipled")
        checks["skin_subsurface"] = bsdf.inputs["Subsurface Weight"].is_linked and \
            abs(bsdf.inputs["Subsurface Radius"].default_value[0] - 1.0) < 1e-6
        # plan item 18.2: the dual lobe's second lobe is a Principled BSDF of its own (Specular Lobe 1 Roughness 0.5 x
        # Specular Lobe 2 Roughness Mult 0.5) mixed in by the ratio; a thin-walled surface is one interface in EEVEE
        lobes = [n for n in skin if n.bl_idname == "ShaderNodeBsdfPrincipled"]
        lobe2 = [n for n in lobes if n.label == "Specular lobe 2"]
        ratio = [n for n in skin if n.bl_idname == "ShaderNodeMixShader" and n.label == "Dual Lobe Specular Ratio"]
        info["skin_lobes"] = [[n.label, round(n.inputs["Roughness"].default_value, 4)] for n in lobes]
        checks["dual_lobe_second_lobe"] = len(lobes) == 2 and len(lobe2) == 1 and len(ratio) == 1 and \
            abs(lobe2[0].inputs["Roughness"].default_value - 0.25) < 1e-6 and \
            abs(ratio[0].inputs["Fac"].default_value - 0.2) < 1e-6
        lash_mat = by_name["uber/cutout"]
        lash_out = next(n for n in lash_mat.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        thickness = lash_out.inputs["Thickness"]
        checks["thin_walled_one_interface"] = lash_mat.thickness_mode == "SLAB" and thickness.is_linked and \
            thickness.links[0].from_node.outputs[0].default_value == 0.0
        eye = by_name["uber/thin_glass"]
        checks["thin_glass_transparent"] = "ShaderNodeBsdfTransparent" in sig["uber/thin_glass"] and all(
            n.inputs["Transmission Weight"].default_value == 0.0 and not n.inputs["Transmission Weight"].is_linked
            for n in eye.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        checks["dithered"] = all(by_name[k].surface_render_method == "DITHERED"
                                 for k in ("uber/thin_glass", "uber/cutout"))
        glass = by_name["uber/glass"]
        gb = next(n for n in glass.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        checks["glass"] = glass.use_raytrace_refraction and gb.inputs["Transmission Weight"].default_value == 1.0
        leaf = next(n for n in by_name["uber/thin_translucent"].node_tree.nodes
                    if n.bl_idname == "ShaderNodeBsdfPrincipled")
        checks["thin_wall"] = leaf.inputs["Thin Wall"].default_value is True
        cloth = by_name["uber/opaque"].node_tree.nodes
        checks["tiling_mapping"] = any(n.bl_idname == "ShaderNodeMapping" and
                                       tuple(n.inputs["Scale"].default_value)[:2] == (2.0, 1.0) for n in cloth)
        lashes = by_name["uber/cutout"].node_tree.nodes
        lb = next(n for n in lashes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        checks["cutout_alpha_linked"] = lb.inputs["Alpha"].is_linked

        # dual lobe hair: two tinted glossy lobes over a diffuse and translucent base, then the cutout; Cycles gets
        # enough transparent bounces for layered cards (Blender's default 8 leaves them dark)
        hair = by_name.get("hair/hair_card")
        if hair is not None:
            hn = hair.node_tree.nodes
            glossy = [n for n in hn if n.bl_idname == "ShaderNodeBsdfAnisotropic"]
            info["hair_nodes"] = sig["hair/hair_card"]
            out = next(n for n in hn if n.bl_idname == "ShaderNodeOutputMaterial")
            top = out.inputs["Surface"].links[0].from_node
            checks["hair_card_layers"] = len(glossy) == 2 and all(n.distribution == "GGX" for n in glossy) and \
                {"ShaderNodeBsdfDiffuse", "ShaderNodeBsdfTranslucent"} <= set(sig["hair/hair_card"]) and \
                sorted(round(n.inputs["Color"].default_value[0], 3) for n in glossy) == [0.175, 0.65]
            checks["hair_card_cutout"] = top.bl_idname == "ShaderNodeMixShader" and top.inputs["Fac"].is_linked and \
                top.inputs[1].links[0].from_node.bl_idname == "ShaderNodeBsdfTransparent" and \
                hair.surface_render_method == "DITHERED"
        else:
            checks["hair_card_layers"] = checks["hair_card_cutout"] = False
        info["scene_report"] = report.get("scene")
        checks["transparent_bounces"] = bpy.context.scene.cycles.transparent_max_bounces >= 32

        # renamed surfaces: same classes and the same nodes
        renamed = copy.deepcopy(mats)
        for i, m in enumerate(renamed):
            m["name"] = f"Surface {i:02d}"
        build_package(os.path.join(tmp, "renamed"), renamed)
        shutil.copytree(os.path.join(tmp, "pkg", "textures"), os.path.join(tmp, "renamed", "textures"))
        report2 = importer.import_package(os.path.join(tmp, "renamed"), bpy.context)
        checks["renamed_no_missing_textures"] = not any("not found" in w for w in report2["warnings"])
        kinds2 = [m["kind"] for m in report2["materials"] if m["object"] == "Cube Figure"]
        obj2 = bpy.data.objects[report2["objects"]["CubeFigure"]["object"]]
        sig2 = {m["dbb_kind"]: node_signature(m) for m in obj2.data.materials}
        checks["renamed_same_kinds"] = kinds2 == kinds
        checks["renamed_same_nodes"] = sig2 == sig
        info["renamed_node_diff"] = {k: [sig[k], sig2.get(k)] for k in sig if sig2.get(k) != sig[k]}

        # the eye-moisture surface lets light reach the iris and shows it, in both engines (no dark eyes);
        # plain Principled transmission (the negative control) must fail the same check in Cycles
        lit = lit_through({"eye": eye, "naive": naive_glass()}, tmp)
        info["lit_through"] = lit
        checks["eye_lit_cycles"] = lit["CYCLES"]["eye"] > 0.85
        checks["eye_lit_eevee"] = lit["BLENDER_EEVEE"]["eye"] > 0.85
        checks["naive_glass_is_dark_in_cycles"] = lit["CYCLES"]["naive"] < 0.5

    _ext.finish(args, checks, info)


main()
