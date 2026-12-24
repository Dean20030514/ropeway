# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Sculpted detail to displacement maps (format/SPEC.md "Displacement maps", plan item 8.3, Blender to Daz).

Detail sculpted on a Multires modifier above the base resolution cannot become a Daz morph (Daz's HD morphs, .dhdm,
are not written). bake() measures it against a reference, along the reference's normals, and rasterizes it per
material into 16-bit greyscale PNG maps that "Load from Blender" puts on the material's displacement:

- the reference is Daz's own subdivided shape when the mesh carries the package's HD shape (the import's "Daz HD"
  modifier), so only what was sculpted in Blender goes into the maps; otherwise Blender's subdivision of the base
  mesh at the sculpt level (a Subdivision Surface modifier on the limit surface, which is where Multires puts its
  displacement from);
- both are taken with every bone at rest and the shape keys as they were imported (Daz morphs at their imported
  values, other shape keys at 0: those become morphs). Driven shape keys (correctives) take their rest values through
  their drivers.
"""

import math
import os
import time

import bpy
import numpy as np

from . import hdshape
from .dbb_format import hd, package, png, subd

DEFAULT_SIZE = 2048
SIZES = (512, 1024, 2048, 4096)
NOTHING_CM = 0.001  # a material whose detail stays below this has none (Genesis 9's HD shape comes back within 4e-5)
DILATE_PX = 8  # pixels the maps are grown past the UV islands, against seams under mip-mapping
SMALL_PX, MAX_SMALL_PX = 4, 16  # pixel boxes up to this size (at least 4, at most 16) are rasterized together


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
        rec = package.read_object(folder, oid, buffers=True)  # its faces are in the array file (SPEC.md "Array files")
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


def vertex_normals(points, quads):
    """Area-weighted unit vertex normals of a quad mesh."""
    p = points.astype(np.float64)
    fn = np.cross(p[quads[:, 2]] - p[quads[:, 0]], p[quads[:, 3]] - p[quads[:, 1]])
    n = np.zeros_like(p)
    for k in range(4):
        for j in range(3):
            n[:, j] += np.bincount(quads[:, k], weights=fn[:, j], minlength=len(p))
    length = np.linalg.norm(n, axis=1)
    length[length == 0.0] = 1.0
    return n / length[:, None]


# ------------------------------------------------------------------ rasterizing

def _scatter(img, mask, x, y, a, b, c, va, vb, vc):
    """Writes the values of the pixels (x, y) that lie in triangles a b c (pixel coordinates, one triangle per
    pixel row of the arrays) by barycentric interpolation."""
    area = (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])
    with np.errstate(divide="ignore", invalid="ignore"):
        wa = ((c[..., 0] - b[..., 0]) * (y - b[..., 1]) - (c[..., 1] - b[..., 1]) * (x - b[..., 0])) / area
        wb = ((a[..., 0] - c[..., 0]) * (y - c[..., 1]) - (a[..., 1] - c[..., 1]) * (x - c[..., 0])) / area
    wc = 1.0 - wa - wb
    eps = -1e-6
    inside = (wa >= eps) & (wb >= eps) & (wc >= eps) & np.isfinite(wa)
    size = img.shape[0]
    inside &= (x >= 0) & (x < size) & (y >= 0) & (y < size)
    xi, yi = x[inside].astype(np.int64), y[inside].astype(np.int64)
    img[yi, xi] = (wa * va + wb * vb + wc * vc)[inside]
    mask[yi, xi] = True


def rasterize(uv, values, size):
    """(image, mask): values (per triangle corner, t x 3) interpolated over triangles given by their UVs (t x 3 x 2,
    already within the tile) on a size x size image whose top row is v = 1; pixel centres are sampled."""
    img = np.zeros((size, size), dtype=np.float32)
    mask = np.zeros((size, size), dtype=bool)
    px = np.empty(uv.shape, dtype=np.float64)
    px[..., 0] = uv[..., 0] * size - 0.5
    px[..., 1] = (1.0 - uv[..., 1]) * size - 0.5
    lo = np.ceil(px.min(axis=1)).astype(np.int64)
    hi = np.floor(px.max(axis=1)).astype(np.int64)
    span = hi - lo + 1
    keep = (span > 0).all(axis=1)
    widest = span.max(axis=1)
    # most triangles of a subdivided figure cover a few pixels: those go through numpy together, the rest one by one
    k = int(min(MAX_SMALL_PX, max(SMALL_PX, np.percentile(widest[keep], 99)))) if keep.any() else SMALL_PX
    small = keep & (widest <= k)
    off = np.arange(k)
    ox, oy = np.meshgrid(off, off)
    ox, oy = ox.ravel(), oy.ravel()
    idx = np.nonzero(small)[0]
    chunk = max(1, 3000000 // (k * k))
    for s in range(0, len(idx), chunk):
        t = idx[s:s + chunk]
        x = (lo[t, 0][:, None] + ox[None, :]).astype(np.float64)
        y = (lo[t, 1][:, None] + oy[None, :]).astype(np.float64)
        a, b, c = (px[t, k][:, None, :] for k in range(3))
        va, vb, vc = (values[t, k][:, None] for k in range(3))
        _scatter(img, mask, x, y, a, b, c, va, vb, vc)
    for t in np.nonzero(keep & ~small)[0]:
        x0, y0 = max(lo[t, 0], 0), max(lo[t, 1], 0)
        x1, y1 = min(hi[t, 0], size - 1), min(hi[t, 1], size - 1)
        if x1 < x0 or y1 < y0:
            continue
        y, x = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float64)
        _scatter(img, mask, x, y, *px[t], *values[t])
    return img, mask


def dilate(img, mask, steps=DILATE_PX):
    """Grows the filled pixels outwards by `steps`, each new pixel the mean of its filled neighbours."""
    img, mask = img.copy(), mask.copy()
    for _ in range(steps):
        total = np.zeros(img.shape, dtype=np.float64)
        count = np.zeros(img.shape, dtype=np.int32)
        pi = np.pad(np.where(mask, img, 0.0), 1)
        pm = np.pad(mask, 1)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx or dy:
                    sl = (slice(1 + dy, pi.shape[0] - 1 + dy), slice(1 + dx, pi.shape[1] - 1 + dx))
                    total += pi[sl]
                    count += pm[sl]
        grow = ~mask & (count > 0)
        if not grow.any():
            break
        img[grow] = (total[grow] / count[grow]).astype(np.float32)
        mask |= grow
    return img, mask


def nice_range(m):
    """A round-ish limit above m (3 significant digits), so the range reads well in Daz."""
    if m <= 0.0:
        return 0.001
    e = math.floor(math.log10(m)) - 2
    return math.ceil(m / 10 ** e * 1.0001) * 10 ** e


def encode(img, limit):
    """16-bit grey values for displacements img (cm) in [-limit, limit]."""
    g = np.rint((0.5 + img / (2.0 * limit)) * 65535.0)
    return np.clip(g, 0, 65535).astype(">u2")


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
        hdshape._put_back_pose(saved_pose)
        context.view_layer.update()
    if reference.shape != points.shape:
        raise BakeError(f"{obj.name}: the reference has {reference.shape[0]} points, the sculpt {points.shape[0]}")
    t_eval = time.monotonic()
    normals = vertex_normals(reference, quads)
    d = (points.astype(np.float64) - reference) * 100.0  # cm
    h = (d * normals).sum(axis=1)
    tangential = np.linalg.norm(d - h[:, None] * normals, axis=1)
    maps = []
    for index in np.unique(mats):
        sel = np.nonzero(mats == index)[0]
        q = quads[sel]
        hq = h[q]
        peak = float(np.abs(hq).max())  # the map's values lie between its vertices' values
        if peak < NOTHING_CM:
            continue
        luv = uv[sel].astype(np.float64)
        tile = np.floor(np.median(luv.reshape(-1, 2), axis=0))
        luv -= tile
        tri_uv = np.concatenate([luv[:, [0, 1, 2]], luv[:, [0, 2, 3]]])
        tri_h = np.concatenate([hq[:, [0, 1, 2]], hq[:, [0, 2, 3]]])
        img, mask = rasterize(tri_uv, tri_h, size)
        if not mask.any():
            warnings.append(f"{obj.name}: material {index} has detail but no UV area to bake it into")
            continue
        img, mask = dilate(img, mask)
        limit = nice_range(peak)
        mat = obj.data.materials[index] if index < len(obj.data.materials) else None
        maps.append({"material": daz_material_name(mat, index), "index": int(index), "limit_cm": limit,
                     "max_cm": peak, "pixels": int(mask.sum()),
                     "png": png.encode_gray16_raw(size, size, encode(img, limit).tobytes())})
    return {"maps": maps, "level": level, "reference": kind, "size": size,
            "max_cm": float(np.abs(h).max()) if len(h) else 0.0,
            "tangential_cm": float(tangential.max()) if len(h) else 0.0,
            "seconds": round(time.monotonic() - t0, 3), "evaluate_seconds": round(t_eval - t0, 3),
            "warnings": warnings}
