# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Clothing made in Blender for a figure imported from Daz (spec/FORMAT.md "Clothing", plan item 8.4).

The mesh as the viewport shows it is written as a static prop .duf into the package, in the figure's rest space; the
Daz script "Load from Blender" fits it to the figure with Daz's Transfer Utility and can save it as a content asset.
"""

import math
import os
import time

import bpy
from mathutils import Vector

from . import collide, exporter, sent
from .dbb_format import axes, dson, package, schema

# (value, label, description) of AssetEntry.projection, in the order of Daz's Transfer Utility list
PROJECTIONS = (
    ("figure", "Daz Figure", "Weights from the nearest part of the figure: clothing that hugs the body"),
    ("bodysuit_tight", "Tight Bodysuit", "Daz's tight bodysuit template"),
    ("bodysuit_loose", "Loose Bodysuit", "Daz's loose bodysuit template: shirts and jackets that stand off the body"),
    ("dress_tight", "Tight Dress", "Daz's tight dress template: weights bridge the legs"),
    ("dress_loose", "Loose Dress or Skirt", "Daz's loose dress template: skirts and dresses hang between the legs"),
    ("footwear", "Footwear", "Daz's footwear template"),
    ("long_gloves", "Long Gloves", "Daz's long gloves template"),
)
assert {p[0] for p in PROJECTIONS} == set(schema.PROJECTIONS)
# AssetEntry.smoothing: what Daz's own clothing carries (G9 Base Shirt and Base Shorts, tests/daz/probe_smoothing.dsa)
DEFAULT_SMOOTHING = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
SMOOTHING_TYPES = (
    ("base_shape_matching", "Base Shape Matching", "Keeps the clothing's own shape, as Daz's own clothing does"),
    ("generic", "Generic (Daz)", "Plain smoothing: evens out a low-poly mesh but changes its shape"),
)
assert {s[0] for s in SMOOTHING_TYPES} == set(schema.SMOOTHING_TYPES)
# AssetEntry.content_type: the types Daz's own clothing uses (read from the content library's .dsf files)
CONTENT_TYPES = tuple((t, t.split("/", 2)[2] if t.count("/") > 1 else "Wardrobe", "Daz content type " + t) for t in (
    "Follower/Wardrobe", "Follower/Wardrobe/Shirt", "Follower/Wardrobe/Pant", "Follower/Wardrobe/Skirt",
    "Follower/Wardrobe/Dress", "Follower/Wardrobe/Full-Body", "Follower/Wardrobe/Outerwear/Top",
    "Follower/Wardrobe/Outerwear/Bottom", "Follower/Wardrobe/Underwear/Top", "Follower/Wardrobe/Underwear/Bottom",
    "Follower/Wardrobe/Footwear", "Follower/Wardrobe/Socks", "Follower/Wardrobe/Gloves", "Follower/Wardrobe/Headwear"))
DEFAULT_MATERIAL = "Default"
POSE_TOLERANCE_CM = 0.01  # how far the pose may move the figure's mesh before the clothing is refused


class ClothingError(Exception):
    pass


# ------------------------------------------------------------------ the figure

def figure_of(obj):
    """(mesh, armature) of a figure imported from Daz that clothing can be fitted to (not a fitted item itself)."""
    try:
        mesh, arm = exporter.figure_parts(obj)
    except exporter.ExportError_ as e:
        raise ClothingError(str(e)) from None
    if not mesh.get("dbb_geometry_url"):
        raise ClothingError(f"{obj.name} was not imported from Daz with a geometry asset; pick a Daz figure")
    if arm is None or arm.get("dbb_id") != mesh.get("dbb_id"):
        raise ClothingError(f"{obj.name} is not a figure of its own (no armature, or fitted to another figure); "
                            "pick the figure the clothing is for")
    return mesh, arm


def is_figure(obj):
    try:
        figure_of(obj)
        return True
    except ClothingError:
        return False


def default_figure(context, obj):
    """The figure the clothing is probably for: a selected one, the one whose armature deforms or holds it, or the
    only one in the scene. None when that is not clear."""
    for o in context.selected_objects:
        if o != obj and is_figure(o):
            return o
    rigs = [obj.parent] if obj.parent is not None else []
    rigs += [m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None]
    for rig in rigs:
        if rig.type == "ARMATURE" and is_figure(rig):
            return rig
    found = [o for o in context.scene.objects if o.type == "ARMATURE" and is_figure(o)]
    return found[0] if len(found) == 1 else None


def pose_offset(arm, mesh):
    """How far the armature's pose (its own channels, constraints such as a control rig's, drivers) moves the
    figure's mesh, as the Armature modifier blends it: (largest vertex offset in cm, the bone moving that vertex
    most). Bones that move no vertex of the mesh do not count: Daz itself keeps some turned at rest through
    controllers (Genesis 9's eyes, 3 degrees), and its rest pose is the one with the bones' own values at 0."""
    posed = {}
    for pb in arm.pose.bones:
        if not pb.bone.use_deform:
            continue
        m = pb.matrix @ pb.bone.matrix_local.inverted()
        if any(abs(m[i][j] - (1.0 if i == j else 0.0)) > 1e-9 for i in range(4) for j in range(4)):
            posed[pb.name] = m
    if not posed:
        return 0.0, None
    deform = {g.index: g.name for g in mesh.vertex_groups
              if g.name in arm.pose.bones and arm.pose.bones[g.name].bone.use_deform}
    to_arm = arm.matrix_world.inverted() @ mesh.matrix_world
    to_world = arm.matrix_world.to_3x3()
    worst, bone = 0.0, None
    for v in mesh.data.vertices:
        total, hit = 0.0, []
        for g in v.groups:
            name = deform.get(g.group)
            if name is None or g.weight <= 0.0:
                continue
            total += g.weight
            if name in posed:
                hit.append((name, g.weight))
        if not hit:
            continue
        co = to_arm @ v.co
        delta = sum(((posed[n] @ co - co) * w for n, w in hit), Vector()) / total
        offset = (to_world @ delta).length * 100.0
        if offset > worst:
            worst, bone = offset, max(hit, key=lambda h: h[1])[0]
    return worst, bone


def check_rest(context, arm, mesh):
    """Refuse a figure whose pose moves its mesh: the Transfer Utility fits the clothing to the figure's rest pose."""
    if arm.data.pose_position == "REST":
        return
    context.view_layer.update()
    offset, bone = pose_offset(arm, mesh)
    if offset > POSE_TOLERANCE_CM:
        raise ClothingError(
            f"{arm.name} is posed ({bone} moves the figure up to {offset:.2f} cm); Daz fits clothing to the figure's "
            "rest pose. Set Pose Position to Rest Position (Armature properties) or clear the pose, fit the clothing "
            "there and export again")


def changed_shape_keys(mesh):
    """Names of the figure's shape keys whose value differs from what Daz had last (keys it never got count from 0).
    Correctives are left out: they follow the pose, in Daz too."""
    keys = mesh.data.shape_keys
    if keys is None:
        return []
    morphs = {m["name"]: m for m in mesh.get("dbb_morphs", [])}
    had = {name: float(m.get("value", 0.0)) for name, m in morphs.items()}
    had.update((s["key"], s["value"]) for s in sent.sculpts(mesh).values())
    out = []
    for kb in keys.key_blocks[1:]:
        m = morphs.get(kb.name)
        if kb.mute or (m is not None and m.get("kind", "shape") != "shape"):
            continue
        if abs(kb.value - had.get(kb.name, 0.0)) > 1e-4:
            out.append(kb.name)
    return out


# ------------------------------------------------------------------ materials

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


def _image_path(tex, what, warnings):
    if tex is None:
        return None
    img = tex.image
    if img is None:
        return None
    path = bpy.path.abspath(img.filepath, library=img.library) if img.filepath else ""
    if img.packed_file is not None or img.source not in ("FILE", "MOVIE") or not os.path.isfile(path):
        why = "packed into the .blend" if img.packed_file is not None else (
            "generated or a UDIM set" if img.source != "FILE" else f"missing ({path})")
        warnings.append(f"{what}: image {img.name} is {why}; save it as a file to send it to Daz")
        return None
    return os.path.abspath(path).replace("\\", "/")


def uber_from_material(mat, warnings):
    """Iray Uber channels (dson.uber_channels) of a Blender material's Principled BSDF; the viewport colour, metallic
    and roughness when it has none."""
    if mat is None:
        return dson.uber_channels()
    bsdf = _surface_bsdf(mat)
    if bsdf is None:
        warnings.append(f"{mat.name}: no Principled BSDF; Daz gets its viewport colour")
        return dson.uber_channels(base_color=mat.diffuse_color[:3], metallic=mat.metallic, roughness=mat.roughness)
    what = mat.name
    ins = bsdf.inputs

    def value_or_image(name):
        image = _image_path(_linked_image(ins[name]), f"{what} {name}", warnings)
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
        normal_image = _image_path(_linked_image(nm.inputs["Color"]), f"{what} Normal", warnings)
        strength = float(nm.inputs["Strength"].default_value)
    return dson.uber_channels(base_color=base, base_image=base_image, metallic=metallic,
                              metallic_image=metallic_image, roughness=rough, roughness_image=rough_image,
                              specular=min(max(spec, 0.0), 1.0), normal_image=normal_image,
                              normal_strength=min(max(strength, 0.0), 2.0), alpha=alpha, alpha_image=alpha_image)


# ------------------------------------------------------------------ the mesh

def clothing_mesh(context, obj, fig_mesh, warnings):
    """(mesh dict for dson.prop_duf, materials [(name, channels)]): the evaluated mesh in the figure's rest space."""
    with collide.off(obj):
        return _clothing_mesh(context, obj, fig_mesh, warnings)


def _clothing_mesh(context, obj, fig_mesh, warnings):
    depsgraph = context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(depsgraph)
    to_fig = fig_mesh.evaluated_get(depsgraph).matrix_world.inverted() @ ev.matrix_world
    flip = to_fig.determinant() < 0.0  # a mirroring transform turns the faces inside out
    me = ev.to_mesh()
    try:
        if not me.polygons:
            raise ClothingError(f"{obj.name} has no faces")
        n = len(me.vertices)
        co = [0.0] * (n * 3)
        me.vertices.foreach_get("co", co)
        verts = [axes.point_to_daz(tuple(to_fig @ Vector(co[i:i + 3]))) for i in range(0, len(co), 3)]
        faces = exporter.mesh_faces(me)
        nf = len(faces)
        mat_index = [0] * nf
        me.polygons.foreach_get("material_index", mat_index)
        uv = None
        layer = me.uv_layers.active
        if layer is not None:
            data = [0.0] * (len(me.loops) * 2)
            layer.uv.foreach_get("vector", data)
            coords, index, face_uvs = [], {}, []
            starts = [0] * nf
            me.polygons.foreach_get("loop_start", starts)
            for f, s in zip(faces, starts):
                corners = []
                for k in range(s, s + len(f)):
                    key = (data[2 * k], data[2 * k + 1])
                    if key not in index:
                        index[key] = len(coords)
                        coords.append(list(key))
                    corners.append(index[key])
                face_uvs.append(corners)
            uv = {"name": layer.name, "coords": coords, "face_indices": face_uvs}
        if layer is not None and len(me.uv_layers) > 1:
            warnings.append(f"{obj.name}: only the active UV map ({layer.name}) is sent")
        if layer is None:
            warnings.append(f"{obj.name} has no UV map; Daz gets the clothing without UVs")
        if flip:
            faces = [f[::-1] for f in faces]
            if uv:
                uv["face_indices"] = [f[::-1] for f in uv["face_indices"]]
    finally:
        ev.to_mesh_clear()
    # a material per slot, an empty slot is "Default"; slots with the same material share it
    names, channels, slot_to = [], [], []
    by_material = {}
    for slot in ev.material_slots:
        mat = slot.material
        key = mat.name if mat is not None else None
        if key not in by_material:
            name = mat.name if mat is not None else DEFAULT_MATERIAL
            while name in names:
                name += "_"
            by_material[key] = len(names)
            names.append(name)
            channels.append(uber_from_material(mat, warnings))
        slot_to.append(by_material[key])
    if not names:
        names, channels, slot_to = [DEFAULT_MATERIAL], [dson.uber_channels()], [0]
    face_materials = [slot_to[min(i, len(slot_to) - 1)] for i in mat_index]
    mesh = {"vertices": verts, "faces": faces, "face_groups": [exporter.safe_name(obj.name)],
            "face_group_indices": [0] * nf, "face_materials": face_materials}
    if uv:
        mesh["uv"] = uv
    return mesh, list(zip(names, channels))


# ------------------------------------------------------------------ export

def plan_clothing(context, obj, figure, content_dir, package_dir, projection="figure", save_asset=True,
                  author=dson.DEFAULT_AUTHOR, smoothing=DEFAULT_SMOOTHING, face_groups="figure",
                  content_type="Follower/Wardrobe"):
    """Check everything and build what would be written: ([(path, dson dict)], manifest, warnings). `smoothing`
    (a Smoothing record, or None for no smoothing modifier), `face_groups` and `content_type` go into the AssetEntry
    (spec/FORMAT.md "Clothing")."""
    if obj is None or obj.type != "MESH":
        raise ClothingError("select the mesh to send to Daz as clothing")
    if obj.get("dbb_id") or obj.get("dbb_geometry_url"):
        raise ClothingError(f"{obj.name} came from Daz; send changes to it as morphs (File > Export > Daz Morph and "
                            "Pose)")
    if figure is None:
        raise ClothingError("pick the Daz figure the clothing is for")
    if projection not in schema.PROJECTIONS:
        raise ClothingError(f"unknown projection {projection!r}")
    content_dir, package_dir = exporter.check_folders(content_dir, package_dir)
    fig_mesh, arm = figure_of(figure)
    active = context.view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    check_rest(context, arm, fig_mesh)
    warnings = []
    if face_groups == "blender" and projection != "figure":
        # Daz's Transfer Utility then deforms it differently: 1.09 cm in a big pose with Dress Loose (plan item 20)
        warnings.append(f"{obj.name}: with Blender's face groups kept, the projection template makes Daz deform it "
                        "differently (about 1 cm in big poses)")
    changed = changed_shape_keys(fig_mesh)
    if changed:
        warnings.append(f"{fig_mesh.name}: shape keys not at the values Daz had ({', '.join(changed[:5])}); Daz fits "
                        "the clothing to the figure as Daz shows it")
    mesh, materials = clothing_mesh(context, obj, fig_mesh, warnings)
    if not all(math.isfinite(c) for v in mesh["vertices"] for c in v):
        raise ClothingError(f"{obj.name} has a vertex at an invalid position")
    name = exporter.safe_name(obj.name)
    label = fig_mesh.get("dbb_label") or fig_mesh.get("dbb_name") or fig_mesh.name
    path = os.path.join(package_dir, "clothing", f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.duf")
    try:
        data, _ = dson.prop_duf(dson.file_url(path), name, obj.name, mesh, materials, author=author)
    except dson.DsonError as e:
        raise ClothingError(f"{obj.name}: {e}") from None
    saved = None
    if save_asset:
        saved = os.path.join(content_dir, "People", exporter.safe_folder(label), "Clothing", author, name + ".duf")
        if os.path.exists(saved):
            warnings.append(f"{saved} is replaced")
        saved = saved.replace("\\", "/")
    asset = {"type": "clothing", "path": path.replace("\\", "/"), "content_dir": content_dir.replace("\\", "/"),
             "name": name, "target_geometry_url": fig_mesh["dbb_geometry_url"], "target_label": label,
             "value": None, "projection": projection, "saved_path": saved,
             "smoothing": dict(smoothing) if smoothing else None, "face_groups": face_groups,
             "content_type": content_type}
    manifest = package.new_manifest("blender_to_daz", "Blender", bpy.app.version_string, exporter.PLUGIN_VERSION,
                                    assets=[asset])
    errors = schema.validate_manifest(manifest)
    if errors:  # options out of range (the dialog keeps them in range; scripts may not)
        raise ClothingError("; ".join(errors[:3]))
    return [(path, data)], manifest, warnings


def export_clothing(context, obj, figure, content_dir, package_dir, **options):
    """Write the prop and the package. Returns a report dict."""
    files, manifest, warnings = plan_clothing(context, obj, figure, content_dir, package_dir, **options)
    exporter.write_export(files, manifest, package_dir)
    return {"package": os.path.abspath(package_dir), "assets": manifest["assets"], "warnings": warnings}
