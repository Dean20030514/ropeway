# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Sculpted detail to displacement maps (spec/FORMAT.md "Displacement maps", plan item 8.3, Blender to Daz).

Detail sculpted on a Multires modifier above the base resolution cannot become a Daz morph (Daz's HD morphs, .dhdm,
are not written). bake() measures it against a reference, along the reference's normals, and rasterizes it per
material into 16-bit greyscale PNG maps that "Load from Blender" puts on the material's displacement (the
calculation is dbb_format.bake's):

- the reference is Daz's own subdivided shape when the mesh carries the package's HD shape (the import's "Daz HD"
  modifier), so only what was sculpted in Blender goes into the maps; otherwise Blender's subdivision of the base
  mesh at the sculpt level (a Subdivision Surface modifier on the limit surface, which is where Multires puts its
  displacement from);
- both are taken with every bone at rest and the shape keys as they were imported (Daz morphs at their imported
  values, other shape keys at 0: those become morphs). Driven shape keys (correctives) take their rest values through
  their drivers;
- against Daz's HD shape, a figure that got another rest shape since (updated from Daz, Apply Shape to Rest Pose) is
  measured in the one that HD shape came with (sent.HD_REST, on a copy of the mesh).
"""

import os
import time

import bpy
import numpy as np

from . import hdshape, importer, sent
from .dbb_format import bake as B
from .dbb_format import hd, package, subd

DEFAULT_SIZE = 2048
SIZES = (512, 1024, 2048, 4096)


class BakeError(Exception):
    pass


def sculpt_modifier(obj):
    """The Multires modifier that holds the detail, or None."""
    mods = [m for m in obj.modifiers if m.type == "MULTIRES" and m.total_levels > 0]
    if len(mods) > 1:
        raise BakeError(f"{obj.name} has {len(mods)} Multires modifiers; keep the one with the sculpt")
    return mods[0] if mods else None


# ------------------------------------------------------------------ the two shapes

def _hd_record(obj):
    folder, oid = obj.get("dbb_package"), obj.get("dbb_id")
    path = os.path.join(folder or "", "objects", f"{oid}.json")
    if not folder or not oid or not os.path.isfile(path):
        raise BakeError(f"{obj.name}: the package its Daz HD shape came from ({folder or 'unknown'}) is gone; the "
                        "detail is measured from that shape, so import the figure again")
    try:
        rec = package.read_object(folder, oid, buffers=True)  # its faces are in the array file (FORMAT.md "Array files")
    except package.PackageError as e:
        raise BakeError(f"{obj.name}: the package its Daz HD shape came from cannot be read any more ({e}); import "
                        "the figure again") from None
    if rec.get("hd") is None:
        raise BakeError(f"{obj.name}: the package has no HD shape for it any more; import the figure again")
    return folder, rec


def _hd_reference(obj, folder, rec):
    """Daz's HD points in Blender's order (n x 3 float32, metres)."""
    me = obj.data
    ev = np.empty(2 * len(me.edges), dtype=np.int32)
    me.edges.foreach_get("vertices", ev)
    perm = subd.blender_order(rec["mesh"]["faces"], rec["mesh"]["vertex_count"], ev.reshape(-1, 2).tolist(),
                              rec["hd"]["level"])
    return np.frombuffer(hd.to_blender(hd.read(folder, rec), perm), dtype=np.float32).reshape(-1, 3)


def _shape_key_values(obj):
    """Sets the shape keys as they were imported; returns what to put back."""
    keys = obj.data.shape_keys
    if keys is None:
        return []
    imported = {m["name"]: m.get("value") for m in obj.get("dbb_morphs", [])}
    driven = set()
    if keys.animation_data is not None:
        for fc in keys.animation_data.drivers:
            if fc.data_path.startswith('key_blocks["'):
                driven.add(fc.data_path.split('"')[1])
    saved = []
    for kb in keys.key_blocks[1:]:
        if kb.name in driven or kb.mute:
            continue
        want = imported[kb.name] if kb.name in imported else 0.0
        if want is None:  # imported before the values were recorded: keep what it shows
            continue
        saved.append((kb, kb.value))
        kb.value = float(want)
    return saved


def _evaluate(context, obj):
    """(points n x 3, quads q x 4, corner UVs q x 4 x 2, material index per quad) of obj as evaluated."""
    dg = context.evaluated_depsgraph_get()
    dg.update()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", co)
        totals = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_total", totals)
        if len(totals) and not (totals == 4).all():
            raise BakeError(f"{obj.name}: the subdivided mesh has faces that are not quads")
        starts = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("loop_start", starts)
        loops = np.empty(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", loops)
        layer = next((u for u in me.uv_layers if u.active_render), None) or me.uv_layers.active
        if layer is None:
            raise BakeError(f"{obj.name} has no UV map to bake into")
        uv = np.empty(2 * len(me.loops), dtype=np.float32)
        layer.uv.foreach_get("vector", uv)
        uv = uv.reshape(-1, 2)
        mats = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", mats)
        corners = starts[:, None] + np.arange(4)
        # plan item 17.1: a material's map goes into the UV set it reads (shading.build_material), as Daz puts it on
        # that material
        for index, mat in enumerate(obj.data.materials):
            own = me.uv_layers.get(mat.get("dbb_uv_set", "")) if mat is not None else None
            sel = mats == index
            if own is None or own.name == layer.name or not sel.any():
                continue
            other = np.empty(2 * len(me.loops), dtype=np.float32)
            own.uv.foreach_get("vector", other)
            picked = corners[sel].ravel()
            uv[picked] = other.reshape(-1, 2)[picked]
    finally:
        ev.to_mesh_clear()
    return co.reshape(-1, 3), loops[corners], uv[corners], mats


def _subdivided_reference(context, obj, mod, level):
    """Blender's subdivision of obj's base (its shape keys, no sculpt) at `level`, on the limit surface."""
    tmp = bpy.data.objects.new(obj.name + " bake reference", obj.data)
    context.scene.collection.objects.link(tmp)
    try:
        s = tmp.modifiers.new("Reference", "SUBSURF")
        s.levels = s.render_levels = level
        s.use_limit_surface = True
        for attr in ("quality", "uv_smooth", "boundary_smooth", "use_creases", "use_custom_normals"):
            setattr(s, attr, getattr(mod, attr))
        points, _, _, _ = _evaluate(context, tmp)
    finally:
        bpy.data.objects.remove(tmp)
    return points


def _mesh_as_sent(obj):
    """A copy of the mesh of `obj` in the rest shape its Daz HD shape came with, on `obj` for now; returns the mesh to
    put back, or None when it still has that shape."""
    was, now = sent.rest(obj.data, sent.HD_REST), sent.rest(obj.data)
    if was is None or now is None:
        return None
    own = obj.data
    obj.data = own.copy()
    importer.move_mesh(obj, was.astype(np.float64) - now)
    return own


# ------------------------------------------------------------------ bake

def daz_material_name(mat, index):
    if mat is None:
        return f"material {index}"
    return str(mat.get("dbb_material") or mat.name)


def bake(context, obj, rig, size=DEFAULT_SIZE):
    """Measure obj's sculpted detail and rasterize it per material. Returns a dict: maps (list of {material, index,
    png (bytes), limit_cm, max_cm, pixels}), level, reference ('daz_hd' or 'subdivision'), max_cm, tangential_cm,
    seconds, warnings. Nothing in the scene changes for good."""
    t0 = time.monotonic()
    if size not in SIZES:
        raise BakeError(f"map size {size} is not one of {SIZES}")
    mod = sculpt_modifier(obj)
    if mod is None:
        raise BakeError(f"{obj.name} has no Multires modifier with sculpted detail to bake")
    warnings = []
    if mod.name == hdshape.MODIFIER:
        folder, rec = _hd_record(obj)
        level = rec["hd"]["level"]
        if mod.total_levels < level:
            raise BakeError(f"{obj.name}: {mod.name} has {mod.total_levels} levels, fewer than Daz's HD shape "
                            f"({level}); the detail is measured at that level")
        if mod.total_levels > level:
            warnings.append(f"{obj.name}: detail above level {level} (Daz's HD level) is not baked")
        reference = _hd_reference(obj, folder, rec)
        kind = "daz_hd"
    else:
        level = mod.total_levels
        reference = None
        kind = "subdivision"
    saved_pose = hdshape._rest_pose(rig)
    own_mesh = _mesh_as_sent(obj) if kind == "daz_hd" else None
    saved_keys = _shape_key_values(obj)
    shown = [m.show_viewport for m in obj.modifiers]
    levels = mod.levels
    try:
        for m in obj.modifiers:
            m.show_viewport = m.type == "ARMATURE" or m == mod
        mod.levels = level
        points, quads, uv, mats = _evaluate(context, obj)
        if reference is None:
            reference = _subdivided_reference(context, obj, mod, level)
    finally:
        mod.levels = levels
        for m, s in zip(obj.modifiers, shown):
            m.show_viewport = s
        for kb, v in saved_keys:
            kb.value = v
        if own_mesh is not None:
            copy, obj.data = obj.data, own_mesh
            bpy.data.meshes.remove(copy)
        hdshape._put_back_pose(saved_pose)
        context.view_layer.update()
    if reference.shape != points.shape:
        raise BakeError(f"{obj.name}: the reference has {reference.shape[0]} points, the sculpt {points.shape[0]}")
    t_eval = time.monotonic()
    max_cm, tangential_cm, baked, no_area = B.displacement(points, reference, quads, uv, mats, size)
    maps = []
    for index, limit, peak, pixels, data in baked:
        mat = obj.data.materials[index] if index < len(obj.data.materials) else None
        maps.append({"material": daz_material_name(mat, index), "index": index, "limit_cm": limit, "max_cm": peak,
                     "pixels": pixels, "png": data})
    warnings += [f"{obj.name}: material {index} has detail but no UV area to bake it into" for index in no_area]
    return {"maps": maps, "level": level, "reference": kind, "size": size,
            "max_cm": max_cm, "tangential_cm": tangential_cm,
            "seconds": round(time.monotonic() - t0, 3), "evaluate_seconds": round(t_eval - t0, 3),
            "warnings": warnings}
