# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender materials from Daz materials: builds the node set-up that dbb_format.material.recipe describes.

Every surface is a Principled BSDF, except Daz's dual lobe hair: its tinted glossy layers become Glossy BSDFs layered
with Mix Shaders as in Daz's MDL (surface "hair_card"). Thin-walled refraction (eye moisture, cornea, tear) becomes a transparent pass-through
plus a specular-only Principled BSDF, so the eyes under it are neither shadowed in Cycles nor replaced by probe
refraction in EEVEE. The same nodes work in Cycles and EEVEE (materials stay on EEVEE's Dithered render method).
"""

import os

import bpy

from .dbb_format import material as M
from .dbb_format import package

COLUMN = 260


def _find_input(node, name, type_=None):
    for s in node.inputs:
        if s.name == name and (type_ is None or s.type == type_):
            return s
    return None


def _find_output(node, type_):
    for s in node.outputs:
        if s.type == type_:
            return s
    return node.outputs[0]


class Builder:
    def __init__(self, mat, report, images, folder, uv_names):
        self.mat = mat
        self.nt = mat.node_tree
        self.report = report
        self.images = images
        self.folder = folder
        self.uv_names = set(uv_names)
        self.missing_uv = set()
        self.vector = {}
        self.cache = {}
        self.y = 0

    # -- layout

    def node(self, idname, column, label=None):
        n = self.nt.nodes.new(idname)
        n.location = (-COLUMN * column, self.y)
        self.y -= 200
        if label:
            n.label = label
        return n

    def link(self, out, inp):
        self.nt.links.new(out, inp)

    # -- textures

    def uv_vector(self, uv):
        key = (uv["set"], tuple(uv["tiles"]), tuple(uv["offset"]))
        if key in self.vector:
            return self.vector[key]
        out = None
        if uv["set"] in self.uv_names:
            n = self.node("ShaderNodeUVMap", 6, "UV")
            n.uv_map = uv["set"]
            out = n.outputs["UV"]
        elif uv["set"] and self.uv_names and uv["set"] not in self.missing_uv:
            # plan item 17.1: the material reads a UV set the mesh does not have (a shell's that its target lacks, or
            # one past Blender's 8 UV maps); its textures fall back to the active render UV map
            self.missing_uv.add(uv["set"])
            self.report.warn(f"{self.mat.get('dbb_owner', '')} / {self.mat.get('dbb_material', self.mat.name)}: "
                             f"UV set {uv['set']!r} is not on the mesh; textures use its active UV map")
        if tuple(uv["tiles"]) != (1.0, 1.0) or tuple(uv["offset"]) != (0.0, 0.0):
            if out is None:
                n = self.node("ShaderNodeTexCoord", 6)
                out = n.outputs["UV"]
            m = self.node("ShaderNodeMapping", 5, "Daz tiling")
            m.inputs["Scale"].default_value = (uv["tiles"][0], uv["tiles"][1], 1.0)
            m.inputs["Location"].default_value = (uv["offset"][0], uv["offset"][1], 0.0)
            self.link(out, m.inputs["Vector"])
            out = m.outputs["Vector"]
        self.vector[key] = out
        return out

    def load_image(self, path, data):
        key = (os.path.normcase(os.path.normpath(path)), data)
        if key not in self.images:
            if not os.path.isfile(path):
                self.report.warn(f"texture not found: {path}")
                self.images[key] = None
            else:
                # one image datablock per colour space: Daz uses one file as colour and as data (e.g. a diffuse map
                # also feeding Translucency Color, a specular map feeding Glossy Color and Glossy Layered Weight)
                # (check_existing would hand back the other colour space's datablock; `images` deduplicates)
                img = bpy.data.images.load(path, check_existing=False)
                if data:
                    img.colorspace_settings.name = "Non-Color"
                    img.name = os.path.basename(path) + " (data)"
                self.images[key] = img
        return self.images[key]

    def texture(self, tex, uv):
        key = ("tex", tex.path, tex.data, id(uv))
        if key in self.cache:
            return self.cache[key]
        img = self.load_image(tex.path, tex.data)
        out = None
        if img is not None:
            n = self.node("ShaderNodeTexImage", 4)
            n.image = img
            vec = self.uv_vector(uv)
            if vec is not None:
                self.link(vec, n.inputs["Vector"])
            out = n.outputs["Color"]
        self.cache[key] = out
        return out

    # -- channels: return a socket or a python value

    def channel(self, ch, colour, uv):
        if isinstance(ch, M.Value):
            return self._as(ch.v, colour)
        if isinstance(ch, M.Texture):
            out = self.texture(ch, uv)
            return out if out is not None else self._as(1.0, colour)
        if isinstance(ch, M.Product):
            const = (1.0, 1.0, 1.0) if colour else 1.0
            sockets = []
            for f in ch.factors:
                v = self.channel(f, colour, uv)
                if isinstance(v, (float, tuple)):
                    const = self._mul_const(const, v, colour)
                else:
                    sockets.append(v)
            out = None
            for s in sockets:
                out = s if out is None else self._mul(out, s, colour)
            if out is None:
                return const
            if const != ((1.0, 1.0, 1.0) if colour else 1.0):
                out = self._mul(out, const, colour)
            return out
        if isinstance(ch, M.OneMinus):
            v = self.channel(ch.x, colour, uv)
            if isinstance(v, (float, tuple)):
                return tuple(1.0 - x for x in v) if colour else 1.0 - v
            if colour:
                n = self.node("ShaderNodeInvert", 2)
                self.link(v, n.inputs["Color"])
                return n.outputs["Color"]
            n = self.node("ShaderNodeMath", 2)
            n.operation = "SUBTRACT"
            n.inputs[0].default_value = 1.0
            self.link(v, n.inputs[1])
            return n.outputs[0]
        if isinstance(ch, M.Mix):
            fac = self.channel(ch.fac, False, uv)
            a = self.channel(ch.a, colour, uv)
            b = self.channel(ch.b, colour, uv)
            n = self.node("ShaderNodeMix", 2)
            n.data_type = "RGBA" if colour else "FLOAT"
            n.blend_type = "MIX"
            t = "RGBA" if colour else "VALUE"
            self.set_or_link(_find_input(n, "Factor", "VALUE"), fac)
            self.set_or_link(_find_input(n, "A", t), a)
            self.set_or_link(_find_input(n, "B", t), b)
            return _find_output(n, t)
        if isinstance(ch, M.Sum):
            out = None
            for term in ch.terms:
                v = self.channel(term, colour, uv)
                out = v if out is None else self._add(out, v, colour)
            return out
        raise TypeError(f"unknown channel {ch!r}")

    def _add(self, a, b, colour):
        if isinstance(a, (float, tuple)) and isinstance(b, (float, tuple)):
            return tuple(x + y for x, y in zip(a, b)) if colour else a + b
        if colour:
            n = self.node("ShaderNodeMix", 3)
            n.data_type = "RGBA"
            n.blend_type = "ADD"
            _find_input(n, "Factor", "VALUE").default_value = 1.0
            self.set_or_link(_find_input(n, "A", "RGBA"), a)
            self.set_or_link(_find_input(n, "B", "RGBA"), b)
            return _find_output(n, "RGBA")
        n = self.node("ShaderNodeMath", 3)
        n.operation = "ADD"
        self.set_or_link(n.inputs[0], a)
        self.set_or_link(n.inputs[1], b)
        return n.outputs[0]

    @staticmethod
    def _as(v, colour):
        if colour:
            return tuple(v) if isinstance(v, tuple) else (float(v),) * 3
        return sum(v) / 3.0 if isinstance(v, tuple) else float(v)

    @staticmethod
    def _mul_const(a, b, colour):
        if colour:
            return tuple(x * y for x, y in zip(a, b))
        return a * b

    def _mul(self, a, b, colour):
        if colour:
            n = self.node("ShaderNodeMix", 3)
            n.data_type = "RGBA"
            n.blend_type = "MULTIPLY"
            _find_input(n, "Factor", "VALUE").default_value = 1.0
            self.set_or_link(_find_input(n, "A", "RGBA"), a)
            self.set_or_link(_find_input(n, "B", "RGBA"), b)
            return _find_output(n, "RGBA")
        n = self.node("ShaderNodeMath", 3)
        n.operation = "MULTIPLY"
        self.set_or_link(n.inputs[0], a)
        self.set_or_link(n.inputs[1], b)
        return n.outputs[0]

    def set_or_link(self, socket, v):
        if socket is None:
            return
        if isinstance(v, (float, int, tuple)):
            dv = socket.default_value
            if isinstance(v, tuple):
                if len(dv) == 4:
                    socket.default_value = (*v[:3], 1.0)
                else:
                    socket.default_value = v[: len(dv)]
            elif socket.type == "BOOLEAN":
                socket.default_value = bool(v)
            elif socket.type == "RGBA":
                socket.default_value = (v, v, v, 1.0)
            elif socket.type == "VECTOR":
                socket.default_value = (v, v, v)
            else:
                socket.default_value = v
        else:
            self.link(v, socket)

    # -- surfaces

    SPECULAR_INPUTS = ("Roughness", "Specular IOR Level", "Specular Tint", "IOR", "Coat Weight", "Coat Roughness",
                       "Coat IOR", "Coat Tint")

    def principled(self, inputs, r, specular_only=False):
        bsdf = self.node("ShaderNodeBsdfPrincipled", 1, "Specular layer" if specular_only else None)
        uv = r["uv"]
        if specular_only:
            inputs = {k: v for k, v in inputs.items() if k in self.SPECULAR_INPUTS}
            bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        for name, ch in inputs.items():
            socket = bsdf.inputs.get(name)
            if socket is None:
                self.report.warn(f"{self.mat.name}: Principled BSDF has no input {name!r} in this Blender")
                continue
            if name == "Subsurface Radius":
                v = M.constant(ch)
                socket.default_value = tuple(v) if isinstance(v, tuple) else (v, v, v)
                continue
            self.set_or_link(socket, self.channel(ch, socket.type == "RGBA", uv))
        normal = self.normal(r)
        if normal is not None:
            self.link(normal, bsdf.inputs["Normal"])
        return bsdf

    def normal(self, r):
        if "normal" in self.cache:
            return self.cache["normal"]
        out = None
        uv = r["uv"]
        if r["normal"]:
            img = self.texture(M.Texture(r["normal"]["image"], True), uv)
            if img is not None:
                n = self.node("ShaderNodeNormalMap", 2)
                if uv["set"] in self.uv_names:
                    n.uv_map = uv["set"]
                n.inputs["Strength"].default_value = r["normal"]["strength"]
                self.link(img, n.inputs["Color"])
                out = n.outputs["Normal"]
        if r["bump"]:
            img = self.texture(M.Texture(r["bump"]["image"], True), uv)
            if img is not None:
                b = self.node("ShaderNodeBump", 2)
                b.inputs["Strength"].default_value = r["bump"]["strength"]
                b.inputs["Distance"].default_value = r["bump"]["distance"]
                self.link(img, b.inputs["Height"])
                if out is not None:
                    self.link(out, b.inputs["Normal"])
                out = b.outputs["Normal"]
        self.cache["normal"] = out
        return out

    def glossy(self, colour, roughness, r, label):
        n = self.node("ShaderNodeBsdfAnisotropic", 1, label)
        n.distribution = "GGX"
        self.set_or_link(n.inputs["Color"], self.channel(colour, True, r["uv"]))
        self.set_or_link(n.inputs["Roughness"], self.channel(roughness, False, r["uv"]))
        normal = self.normal(r)
        if normal is not None:
            self.link(normal, n.inputs["Normal"])
        return n.outputs["BSDF"]

    def layer(self, weight, layer, base, r, label):
        """MDL weighted_layer: weight * layer + (1 - weight) * base."""
        mix = self.node("ShaderNodeMixShader", 0, label)
        self.set_or_link(mix.inputs["Fac"], self.channel(weight, False, r["uv"]))
        self.link(base, mix.inputs[1])
        self.link(layer, mix.inputs[2])
        return mix.outputs[0]

    def hair_card(self, r):
        """Daz's dual lobe hair on cards: highlight glossy over hair glossy over a half diffuse, half translucent base.
        The same nodes in Cycles and EEVEE."""
        h, uv = r["hair"], r["uv"]
        normal = self.normal(r)
        base_colour = self.channel(h["base_color"], True, uv)
        diffuse = self.node("ShaderNodeBsdfDiffuse", 1, "Hair base")
        translucent = self.node("ShaderNodeBsdfTranslucent", 1, "Hair base transmission")
        for n in (diffuse, translucent):
            self.set_or_link(n.inputs["Color"], base_colour)
            if normal is not None:
                self.link(normal, n.inputs["Normal"])
        base = self.node("ShaderNodeMixShader", 0, "Hair base")
        base.inputs["Fac"].default_value = 0.5
        self.link(diffuse.outputs[0], base.inputs[1])
        self.link(translucent.outputs[0], base.inputs[2])
        shader = self.layer(h["glossy_weight"], self.glossy(h["glossy_color"], h["glossy_roughness"], r, "Hair lobe"),
                            base.outputs[0], r, "Glossy Layer Weight")
        return self.layer(h["highlight_weight"],
                          self.glossy(h["highlight_color"], h["highlight_roughness"], r, "Highlight lobe"),
                          shader, r, "Highlight Weight")

    def build(self, r):
        nodes = self.nt.nodes
        for n in list(nodes):
            nodes.remove(n)
        out = nodes.new("ShaderNodeOutputMaterial")
        out.location = (COLUMN, 0)
        inputs = dict(r["inputs"])
        alpha = inputs.pop("Alpha", None) if r["surface"] in ("thin_glass", "hair_card") else None
        if r["surface"] == "hair_card":
            shader = self.hair_card(r)
        else:
            shader = self.principled(inputs, r).outputs["BSDF"]
        if r["surface"] == "thin_glass":
            tg = r["thin_glass"]
            spec = self.principled(inputs, r, specular_only=True)
            clear = self.node("ShaderNodeBsdfTransparent", 1, "Thin wall pass-through")
            self.set_or_link(clear.inputs["Color"], self.channel(tg["tint"], True, r["uv"]))
            add = self.node("ShaderNodeAddShader", 0)
            self.link(clear.outputs[0], add.inputs[0])
            self.link(spec.outputs["BSDF"], add.inputs[1])
            mix = self.node("ShaderNodeMixShader", 0, "Refraction Weight")
            self.set_or_link(mix.inputs["Fac"], self.channel(tg["weight"], False, r["uv"]))
            self.link(shader, mix.inputs[1])
            self.link(add.outputs[0], mix.inputs[2])
            shader = mix.outputs[0]
        if alpha is not None:
            hole = self.node("ShaderNodeBsdfTransparent", 0, "Cutout")
            cut = self.node("ShaderNodeMixShader", 0, "Cutout Opacity")
            self.set_or_link(cut.inputs["Fac"], self.channel(alpha, False, r["uv"]))
            self.link(hole.outputs[0], cut.inputs[1])
            self.link(shader, cut.inputs[2])
            shader = cut.outputs[0]
        self.link(shader, out.inputs["Surface"])
        if r["surface"] == "glass":
            self.mat.use_raytrace_refraction = True
        if r["transparent"]:
            self.mat.surface_render_method = "DITHERED"


STRAND_PREVIEW_SIZE = 32  # textures of strand materials are averaged on a copy this small


def _mean_texture(builder, tex):
    """The average colour (or value) of a texture: strands have no UVs to look it up with."""
    img = builder.load_image(tex.path, tex.data)
    if img is None:
        return 1.0
    small = img.copy()
    try:
        small.scale(STRAND_PREVIEW_SIZE, STRAND_PREVIEW_SIZE)
        px = list(small.pixels)
    finally:
        bpy.data.images.remove(small)
    n = len(px) // 4
    rgb = tuple(sum(px[i::4]) / max(1, n) for i in range(3))
    return sum(rgb) / 3.0 if tex.data else rgb


def _flat(builder, ch):
    """A channel tree folded to one value, textures replaced by their average."""
    if isinstance(ch, M.Texture):
        return M.Value(_mean_texture(builder, ch))
    if isinstance(ch, M.Product):
        out = M.Value(1.0)
        for f in ch.factors:
            out = M._times(out, _flat(builder, f))
        return out
    if isinstance(ch, M.OneMinus):
        return M._one_minus(_flat(builder, ch.x))
    if isinstance(ch, M.Mix):
        return M._mix(_flat(builder, ch.fac), _flat(builder, ch.a), _flat(builder, ch.b))
    if isinstance(ch, M.Sum):
        return M._sum(*[_flat(builder, t) for t in ch.terms])
    return ch


def strand_recipe(r, builder):
    """A recipe for hair strands: every channel a plain value (no UVs on strands), no normal map, bump or cutout.

    Cycles and EEVEE shade the strands with these surface nodes, as Iray shades its curves with the surface's MDL. Not
    a Principled Hair BSDF: its colour is the colour of a whole lock after scattering through many fibres, Daz's is the
    surface of one fibre; fed Daz's colour it drew Pixie light and see-through (2.9-3.5x Iray's brightness) and the
    Mohawk red, against 1.1-1.7x and Iray's colours with these nodes (plan item 8.2, user's choice 2026-12-05)."""
    r = dict(r, inputs={k: _flat(builder, v) for k, v in r["inputs"].items() if k != "Alpha"},
             normal=None, bump=None, transparent=False)
    if r["surface"] == "cutout":
        r["surface"] = "opaque"
    return r


def build_material(rec, owner_label, report, images, uv_names=(), strands=False):
    """A Blender material for a package Material record (format/SPEC.md); `strands`: for hair curves."""
    folder = report.folder
    r = M.recipe(rec, resolve=lambda p: package.resolve_image(folder, p))
    mat = bpy.data.materials.new(rec["name"])
    if mat.node_tree is None:
        mat.use_nodes = True
    mat["dbb_material"] = rec["name"]  # Daz's name; "Blender to Daz" puts displacement maps on it
    mat["dbb_shader"] = rec["shader"]
    mat["dbb_owner"] = owner_label
    mat["dbb_kind"] = M.describe(r) + ("/strands" if strands else "")
    uv_set = (r.get("uv") or {}).get("set")
    if uv_set and uv_set in uv_names:
        mat["dbb_uv_set"] = uv_set  # the UV map its textures read; bake.py bakes its displacement map in it
    builder = Builder(mat, report, images, folder, uv_names)
    if strands:
        r = strand_recipe(r, builder)
        if r["hair"] is not None:
            r["hair"] = {k: _flat(builder, v) for k, v in r["hair"].items()}
    builder.build(r)
    for w in r["warnings"]:
        report.warn(f"{owner_label} / {rec['name']}: {w}")
    report.materials.append({"object": owner_label, "material": rec["name"], "kind": M.describe(r),
                             "transparent": bool(r["transparent"])})
    return mat
