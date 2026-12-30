# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A Blender material as Daz's Iray Uber (spec/FORMAT.md "Clothing"): the values and pictures of its Principled BSDF, for
meshes made in Blender."""

import hashlib
import os
import tempfile

import bpy
import numpy as np

from . import sculpts
from .dbb_format import dson, png


def _linked_picture(socket, depth=0):
    """The output (Color or Alpha) of the image texture node feeding a socket, directly or through a few nodes (Mix,
    Hue/Saturation...)."""
    if not socket.is_linked or depth > 4:
        return None
    out = socket.links[0].from_socket
    if out.node.type == "TEX_IMAGE":
        return out
    for inp in out.node.inputs:
        found = _linked_picture(inp, depth + 1)
        if found is not None:
            return found
    return None


def _linked_image(socket):
    """The image texture node of _linked_picture"""
    out = _linked_picture(socket)
    return out.node if out is not None else None


def _surface_bsdf(mat):
    if not mat.use_nodes or mat.node_tree is None:
        return None
    nodes = mat.node_tree.nodes
    outputs = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
    out = next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)
    if out is not None and out.inputs["Surface"].is_linked:
        node = out.inputs["Surface"].links[0].from_node
        if node.type == "BSDF_PRINCIPLED":
            return node
    return next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)


class Pictures:
    """The files Daz Studio reads pictures from: a picture's own, or for one that has none as it is now (packed into the
    .blend, generated, painted and not saved; plan item 99) one to be made in `folder`: `files` [(path, bytes)]. A new
    file is named after its contents too, so that two pictures of one name do not meet and sending again makes no more."""

    def __init__(self, folder):
        self.folder, self.files, self._known = folder, [], {}

    def path(self, tex, what, warnings):
        """The file of the picture of the image texture node `tex`, None when there is none (warned)."""
        img = tex.image if tex is not None else None
        if img is None:
            return None
        key = img.as_pointer()
        if key not in self._known:
            self._known[key] = self._file(img)
        path, why = self._known[key]
        if why:
            self._cannot(img, why, what, warnings)
            return None
        return path.replace("\\", "/")

    def _cannot(self, img, why, what, warnings):
        warnings.append(f"{what}: image {img.name} is {why}; save it as a picture file to send it to Daz")

    def opacity(self, tex, what, warnings):
        """(value, path) of the alpha in the picture of the image texture node `tex`: a grey picture of it, since Daz
        reads the colours of the one it is in (root plan item 133), or its value and None when it is the same all over.
        None when there is no picture (warned)."""
        img = tex.image
        if img is None:
            return None
        key = img.as_pointer(), "alpha"
        if key not in self._known:
            self._known[key] = self._alpha(img)
        value, path, why = self._known[key]
        if why:
            self._cannot(img, why, what, warnings)
            return None
        return value, path and path.replace("\\", "/")

    def _alpha(self, img):
        """(value, path or None, None) or (None, None, why there is none)."""
        source, why = self._source(img)
        if why:
            return None, None, why
        if img.alpha_mode == "NONE" or img.depth == 24:
            return 1.0, None, None
        (width, height), deep = img.size, img.channels
        if not width or not height:
            return None, None, f"not readable ({source or img.name})"
        if deep < 4:
            return 1.0, None, None
        px = np.empty(width * height * deep, dtype=np.float32)
        img.pixels.foreach_get(px)
        grey = np.rint(np.clip(px[3::deep], 0.0, 1.0) * 65535.0).astype(np.uint16)
        if grey.min() == grey.max():
            return float(grey[0]) / 65535.0, None, None
        data = png.encode_gray16(width, height, grey.reshape(height, width)[::-1].reshape(-1))  # Blender's rows go up
        return 1.0, self._add(img, "_alpha", data, ".png"), None

    def _source(self, img):
        """(the file of its own it is in as it is now, None when there is none, None) or (None, why it cannot go)."""
        if img.source not in ("FILE", "GENERATED"):
            return None, "a film, an image sequence or a UDIM set"
        if img.source != "FILE" or img.is_dirty or img.packed_file is not None:
            return None, None
        path = bpy.path.abspath(img.filepath, library=img.library) if img.filepath else ""
        return (os.path.abspath(path), None) if os.path.isfile(path) else (None, f"missing ({path})")

    def _file(self, img):
        """(path, None) or (None, why there is none)."""
        path, why = self._source(img)
        if path or why:
            return path, why
        ext = None
        if img.source == "FILE" and not img.is_dirty:
            data = bytes(img.packed_file.data)
            ext = next((e for start, e in KINDS if data.startswith(start)), None)
        if ext is None:
            try:
                data, ext = _png(img), ".png"
            except RuntimeError as e:
                return None, f"not readable ({str(e).strip()})"
        return self._add(img, "", data, ext), None

    def _add(self, img, what, data, ext):
        name = f"{sculpts.safe_name(os.path.splitext(img.name)[0])}{what}_{hashlib.sha256(data).hexdigest()[:8]}{ext}"
        path = os.path.join(self.folder, name)
        if not os.path.exists(path) and all(p != path for p, _ in self.files):
            self.files.append((path, data))
        return path


# how the picture files start that Daz Studio reads; any other packed one is made a PNG
KINDS = ((b"\x89PNG", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"II*\0", ".tif"), (b"MM\0*", ".tif"), (b"BM", ".bmp"),
         (b"v/1\x01", ".exr"), (b"#?RADIANCE", ".hdr"))


def _png(img):
    """The picture with its pixels as they are now, as the bytes of a PNG; the image stays as it was."""
    kind = img.file_format
    with tempfile.TemporaryDirectory(dir=bpy.app.tempdir, ignore_cleanup_errors=True) as tmp:
        path = os.path.join(tmp, "picture.png")
        try:
            img.file_format = "PNG"
            img.save(filepath=path, save_copy=True)
        finally:
            img.file_format = kind
        with open(path, "rb") as f:
            return f.read()


# inputs of the Principled BSDF that Daz does not get, and what they do; each does nothing at 0
UNSENT = (("Subsurface Weight", "subsurface scattering"), ("Transmission Weight", "transmission (glass)"),
          ("Coat Weight", "coat"), ("Sheen Weight", "sheen"), ("Thin Film Thickness", "thin film"),
          ("Anisotropic", "anisotropy"))
SENT = ("Base Color", "Metallic", "Roughness", "Alpha")


def _between(socket):
    """The kinds of the nodes between an input and the picture it shows, None when it shows none."""
    if not socket.is_linked:
        return None
    node = socket.links[0].from_node
    if node.type == "TEX_IMAGE":
        return []
    for inp in node.inputs:
        if inp.is_linked and _linked_image(inp) is not None:
            return [node.type, *(_between(inp) or [])]
    return None


def _moved(tex):
    """Whether a picture is shown tiled, moved or turned."""
    if tex is None or not tex.inputs["Vector"].is_linked:
        return False
    node = tex.inputs["Vector"].links[0].from_node
    if node.type != "MAPPING":
        return node.type not in ("UVMAP", "TEX_COORD", "REROUTE")
    at = {name: tuple(node.inputs[name].default_value) for name in ("Location", "Rotation", "Scale") if name in node.inputs}
    return any(i.is_linked for i in node.inputs if i.name != "Vector") or any(
        abs(v - (1.0 if name == "Scale" else 0.0)) > 1e-6 for name, value in at.items() for v in value)


def left_behind(mat, bsdf):
    """What of the material's look Daz does not get, in words for a sentence."""
    out, ins = [], bsdf.inputs
    surface = next((n.inputs["Surface"] for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and
                    n.is_active_output), None)
    if surface is None or not surface.is_linked or surface.links[0].from_node != bsdf:
        out.append("the other shaders of its surface")
    elif surface.node.inputs["Displacement"].is_linked:
        out.append("displacement")
    for name, what in UNSENT:
        if name in ins and (ins[name].is_linked or ins[name].default_value > 0.0):
            out.append(what)
    if ins["Emission Strength"].is_linked or (ins["Emission Strength"].default_value > 0.0 and (
            ins["Emission Color"].is_linked or max(ins["Emission Color"].default_value[:3]) > 0.0)):
        out.append("emission")
    textures = []
    for name in SENT:
        nodes = _between(ins[name])
        if nodes is not None:
            textures.append(_linked_image(ins[name]))
        alone = ins[name].type == "RGBA" and nodes == [] and _linked_picture(ins[name]).name == "Alpha"
        if ins[name].is_linked and (nodes is None or nodes or alone):
            out.append(f"what nodes make of {name}")
    if "Specular IOR Level" in ins and ins["Specular IOR Level"].is_linked:
        out.append("what nodes make of Specular IOR Level")
    if ins["Normal"].is_linked:
        node = ins["Normal"].links[0].from_node
        picture = _linked_image(node.inputs["Color"]) if node.type == "NORMAL_MAP" else None
        textures.append(picture)
        if picture is None:
            out.append("bump and other normals without a normal map")
    if any(_moved(t) for t in textures):
        out.append("the tiling, moving or turning of its pictures")
    return out


def _daz_colour(colour):
    """A linear colour as Daz's colour channels hold it: 8-bit values that Daz reads with gamma 2.2."""
    return tuple(min(max(c, 0.0), 1.0) ** (1.0 / 2.2) for c in colour[:3])


def uber_from_material(mat, warnings, pictures):
    """Iray Uber channels (dson.uber_channels) of a Blender material's Principled BSDF; the viewport colour, metallic
    and roughness when it has none. `pictures`: a Pictures. What Daz does not get of it is a warning."""
    if mat is None:
        return dson.uber_channels()
    bsdf = _surface_bsdf(mat)
    if bsdf is None:
        warnings.append(f"{mat.name}: no Principled BSDF; Daz gets its viewport colour")
        return dson.uber_channels(base_color=_daz_colour(mat.diffuse_color), metallic=mat.metallic, roughness=mat.roughness)
    what = mat.name
    ins = bsdf.inputs
    left = left_behind(mat, bsdf)
    if left:
        warnings.append(f"{what}: Daz does not get {', '.join(left)}")

    def value_or_image(name):
        out = _linked_picture(ins[name])
        if out is not None and out.name == "Alpha" and ins[name].type != "RGBA":
            found = pictures.opacity(out.node, f"{what} {name}", warnings)
            return found or (float(ins[name].default_value), None)
        image = pictures.path(out and out.node, f"{what} {name}", warnings)
        if image:  # Daz multiplies the value with the map: 1 keeps the map as it is
            return (1.0, 1.0, 1.0) if ins[name].type == "RGBA" else 1.0, image
        v = ins[name].default_value
        return (_daz_colour(v) if ins[name].type == "RGBA" else float(v)), None

    base, base_image = value_or_image("Base Color")
    metallic, metallic_image = value_or_image("Metallic")
    rough, rough_image = value_or_image("Roughness")
    alpha, alpha_image = value_or_image("Alpha")
    spec = float(ins["Specular IOR Level"].default_value) if "Specular IOR Level" in ins else 0.5
    normal_image, strength = None, 1.0
    if ins["Normal"].is_linked and ins["Normal"].links[0].from_node.type == "NORMAL_MAP":
        nm = ins["Normal"].links[0].from_node
        normal_image = pictures.path(_linked_image(nm.inputs["Color"]), f"{what} Normal", warnings)
        strength = float(nm.inputs["Strength"].default_value)
    return dson.uber_channels(base_color=base, base_image=base_image, metallic=metallic,
                              metallic_image=metallic_image, roughness=rough, roughness_image=rough_image,
                              specular=min(max(spec, 0.0), 1.0), normal_image=normal_image,
                              normal_strength=min(max(strength, 0.0), 2.0), alpha=alpha, alpha_image=alpha_image)
