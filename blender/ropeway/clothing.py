# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Clothing made in Blender for a figure imported from Daz (spec/FORMAT.md "Clothing", plan item 8.4).

The mesh as the viewport shows it is written as a static prop .duf into the package, in the figure's rest space; the
Daz script "Load from Blender" fits it to the figure with Daz's Transfer Utility and can save it as a content asset.
"""

import contextlib
import json
import os
import time

import bpy
import numpy as np
from mathutils import Vector

from . import collide, exporter, sent, uber
from .dbb_format import dson, package, schema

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


class NotAtRest(ClothingError):
    """The figure is posed; `armature`: its armature, which can be shown at rest for the export (daz.py)."""

    def __init__(self, armature, why):
        super().__init__(why)
        self.armature = armature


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


def figures(context):
    """The armatures in the scene of the figures clothing can be fitted to."""
    return [o for o in context.scene.objects if o.type == "ARMATURE" and is_figure(o)]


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
    found = figures(context)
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
        raise NotAtRest(
            arm, f"{arm.name} is posed ({bone} moves the figure up to {offset:.2f} cm); Daz fits clothing to the figure's "
            "rest pose. Set Pose Position to Rest Position (Armature properties) or clear the pose, fit the clothing "
            "there and export again")


# ------------------------------------------------------------------ the mesh

def clothing_mesh(context, obj, fig_mesh, warnings, pictures):
    """(mesh for dson.prop_duf, materials [(name, channels)]): the evaluated mesh in the figure's rest space."""
    with collide.off(obj):
        depsgraph = context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(depsgraph)
        to_fig = fig_mesh.evaluated_get(depsgraph).matrix_world.inverted() @ ev.matrix_world
        return mesh_as_shown(ev, to_fig, warnings, pictures)


def mesh_as_shown(ev, to_space, warnings, pictures):
    """(mesh for dson.prop_duf, materials [(name, channels)]) of an evaluated object, its vertices in the space the matrix
    `to_space` takes them to (Blender's axes and units; the result has Daz's)."""
    if not ev.is_evaluated:  # its modifiers and its place would be missing
        raise ClothingError(f"{ev.name} is not shown: enable it in the viewport, and its collection in the view layer")
    me = ev.to_mesh()
    try:
        if not me.polygons:
            raise ClothingError(f"{ev.name} has no faces")

        def read(items, prop, dtype, width=1):
            values = np.empty(len(items) * width, dtype=dtype)
            items.foreach_get(prop, values)
            return values
        points = read(me.vertices, "co", np.float32, 3)
        starts = read(me.polygons, "loop_start", np.int32)
        slots = read(me.polygons, "material_index", np.int32)
        corners = read(me.loops, "vertex_index", np.int32)
        me.calc_loop_triangles()
        triangles = read(me.loop_triangles, "loops", np.int32, 3)
        layer = me.uv_layers.active
        uv = (layer.name, read(layer.uv, "vector", np.float32, 2)) if layer is not None else None
        if layer is not None and len(me.uv_layers) > 1:
            warnings.append(f"{ev.name}: only the active UV map ({layer.name}) is sent")
        if layer is None:
            warnings.append(f"{ev.name} has no UV map; Daz gets it without UVs")
    finally:
        ev.to_mesh_clear()
    if not np.isfinite(points).all():
        raise ClothingError(f"{ev.name} has a vertex at an invalid position")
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
            channels.append(uber.uber_from_material(mat, warnings, pictures))
        slot_to.append(by_material[key])
    if not names:
        names, channels, slot_to = [DEFAULT_MATERIAL], [dson.uber_channels()], [0]
    mesh = dson.shown_mesh(points, to_space, starts, corners, triangles, slots, slot_to, exporter.safe_name(ev.name), uv)
    return mesh, list(zip(names, channels))


# ------------------------------------------------------------------ export

MARK = "ropeway.json"  # in the folder of what Daz saves of a piece of clothing: who saved it (exporter.signed)


def plan_clothing(context, obj, figure, content_dir, package_dir, projection="figure", save_asset=True,
                  author=dson.DEFAULT_AUTHOR, smoothing=DEFAULT_SMOOTHING, face_groups="figure",
                  content_type="Follower/Wardrobe"):
    """Check everything and build what would be written: ([(path, dson dict or bytes)], manifest, warnings). `smoothing`
    (a Smoothing record, or None for no smoothing modifier), `face_groups` and `content_type` go into the AssetEntry
    (spec/FORMAT.md "Clothing")."""
    if obj is None or obj.type != "MESH":
        raise ClothingError("select the mesh to send to Daz as clothing")
    if exporter.from_daz(obj):
        raise ClothingError(f"{obj.name} came from Daz; send changes to it as morphs (File > Export > To Daz "
                            "Studio: Shape and Pose)")
    if figure is None:
        raise ClothingError("pick the Daz figure the clothing is for")
    if projection not in schema.PROJECTIONS:
        raise ClothingError(f"there is no weight projection {projection!r}")
    content_dir, package_dir = exporter.check_folders(content_dir, package_dir)
    fig_mesh, arm = figure_of(figure)
    check_rest(context, arm, fig_mesh)
    warnings = []
    if face_groups == "blender" and projection != "figure":
        # Daz's Transfer Utility then deforms it differently: 1.09 cm in a big pose with Dress Loose (plan item 20)
        warnings.append(f"{obj.name}: with Blender's face groups kept, the projection template makes Daz deform it "
                        "differently (about 1 cm in big poses)")
    changed = exporter.changed_shape_keys(fig_mesh)
    if changed:
        warnings.append(f"{fig_mesh.name}: shape keys not at the values Daz had ({', '.join(changed[:5])}); Daz fits "
                        "the clothing to the figure as Daz shows it")
    name = exporter.safe_name(obj.name)
    # what the saved clothing uses has to stay: into the content directory, as Daz's own clothing has its textures
    pictures = uber.Pictures(os.path.join(content_dir, "Runtime", "Textures", author, name) if save_asset else
                             os.path.join(package_dir, "clothing", "textures"))
    mesh, materials = clothing_mesh(context, obj, fig_mesh, warnings, pictures)
    label = fig_mesh.get("dbb_label") or fig_mesh.get("dbb_name") or fig_mesh.name
    path = os.path.join(package_dir, "clothing", f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.duf")
    try:
        data, _ = dson.prop_duf(dson.file_url(path), name, obj.name, mesh, materials, author=author)
    except dson.DsonError as e:
        raise ClothingError(f"{obj.name}: {e}") from None
    saved, files = None, [*pictures.files, (path, data)]
    if save_asset:  # Daz Studio writes both when it has fitted it; the mark keeps the name until then
        owner = sent.owner(arm)

        def places(n):
            return (os.path.join(content_dir, "data", author, "Clothing", n),
                    os.path.join(content_dir, "People", exporter.safe_folder(label), "Clothing", author, n + ".duf"))

        def whose(n):
            folder, wearable = places(n)
            whose = exporter.whose_files([os.path.join(folder, MARK)], owner)
            return "other" if whose == "new" and (os.path.exists(folder) or os.path.exists(wearable)) else whose
        folder, saved = places(exporter.library_name(name, whose, obj.name, warnings))
        files.append((os.path.join(folder, MARK), {exporter.SIGNED: owner}))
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
    return files, manifest, warnings


@contextlib.contextmanager
def at_rest(context, arm):
    """Within it the figure of the armature `arm` is shown at its rest pose; no pose is cleared."""
    was = arm.data.pose_position
    arm.data.pose_position = "REST"
    try:
        context.view_layer.update()
        yield
    finally:
        arm.data.pose_position = was
        context.view_layer.update()


def note_sent(obj, owner, **how):
    """Remember how `obj` went, for the next time: to the figure with the id `owner` (sent.owner), as `how` says."""
    if obj.library is None:
        obj[sent.CLOTHING] = json.dumps({"name": obj.name, "figure": owner, "how": how})
        obj.pop(sent.PROP_SAVED, None)  # not the way it went the last time any more
        sent.keep(obj, sent.CLOTHING, sent.PROP_SAVED)


def last_sent(context, obj):
    """(the armature of the figure `obj` went to the last time, how) as note_sent was told, or None: it never went, it is a
    copy of the one that did, that figure is gone, or it is for another one now (default_figure)."""
    try:
        note = json.loads(obj.get(sent.CLOTHING) or "null")
        if not note or note["name"] != obj.name:
            return None
        arm = next(o for o in figures(context) if str(o.get(sent.OWNER, "")).partition(" ")[0] == note["figure"]
                   and not sent.is_copy(o))
        now = default_figure(context, obj)
        return (arm, dict(note["how"])) if now is None or figure_of(now)[1] == arm else None
    except (StopIteration, ValueError, KeyError, TypeError):  # gone, or noted by another version
        return None


def export_clothing(context, obj, figure, content_dir, package_dir, **options):
    """Write the prop and the package. Returns a report dict."""
    with exporter.edits_in_mesh(context):
        files, manifest, warnings = plan_clothing(context, obj, figure, content_dir, package_dir, **options)
    exporter.write_export(files, manifest, package_dir)
    return {"package": os.path.abspath(package_dir), "assets": manifest["assets"], "warnings": warnings,
            "owner": sent.owner(figure_of(figure)[1])}
