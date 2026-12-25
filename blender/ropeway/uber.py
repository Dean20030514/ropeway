# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A Blender material as Daz's Iray Uber (spec/FORMAT.md "Clothing"): the values and pictures of its Principled BSDF, for
meshes made in Blender."""

import hashlib
import os
import tempfile

import bpy

from . import sculpts
from .dbb_format import dson


def _linked_image(socket, depth=0):
    """The image texture node feeding a socket, directly or through a few nodes (Mix, Hue/Saturation...)."""
    if not socket.is_linked or depth > 4:
        return None
    node = socket.links[0].from_node
    if node.type == "TEX_IMAGE":
        return node
    for inp in node.inputs:
        found = _linked_image(inp, depth + 1)
        if found is not None:
            return found
    return None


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
            warnings.append(f"{what}: image {img.name} is {why}; save it as a picture file to send it to Daz")
            return None
        return path.replace("\\", "/")

    def _file(self, img):
        """(path, None) or (None, why there is none)."""
        if img.source not in ("FILE", "GENERATED"):
            return None, "a film, an image sequence or a UDIM set"
        ext = None
        if img.source == "FILE" and not img.is_dirty:
            if img.packed_file is None:
                path = bpy.path.abspath(img.filepath, library=img.library) if img.filepath else ""
                return (os.path.abspath(path), None) if os.path.isfile(path) else (None, f"missing ({path})")
            data = bytes(img.packed_file.data)
            ext = next((e for start, e in KINDS if data.startswith(start)), None)
        if ext is None:
            try:
                data, ext = _png(img), ".png"
            except RuntimeError as e:
                return None, f"not readable ({str(e).strip()})"
        name = f"{sculpts.safe_name(os.path.splitext(img.name)[0])}_{hashlib.sha256(data).hexdigest()[:8]}{ext}"
        path = os.path.join(self.folder, name)
        if not os.path.exists(path) and all(p != path for p, _ in self.files):
            self.files.append((path, data))
        return path, None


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


def uber_from_material(mat, warnings, pictures):
    """Iray Uber channels (dson.uber_channels) of a Blender material's Principled BSDF; the viewport colour, metallic
    and roughness when it has none. `pictures`: a Pictures."""
    if mat is None:
        return dson.uber_channels()
    bsdf = _surface_bsdf(mat)
    if bsdf is None:
        warnings.append(f"{mat.name}: no Principled BSDF; Daz gets its viewport colour")
        return dson.uber_channels(base_color=mat.diffuse_color[:3], metallic=mat.metallic, roughness=mat.roughness)
    what = mat.name
    ins = bsdf.inputs

    def value_or_image(name):
        image = pictures.path(_linked_image(ins[name]), f"{what} {name}", warnings)
        if image:  # Daz multiplies the value with the map: 1 keeps the map as it is
            return (1.0, 1.0, 1.0) if ins[name].type == "RGBA" else 1.0, image
        v = ins[name].default_value
        return (tuple(v[:3]) if ins[name].type == "RGBA" else float(v)), None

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
