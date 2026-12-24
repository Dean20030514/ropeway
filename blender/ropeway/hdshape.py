# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""HD shapes (format/SPEC.md "HD shapes", plan item 8.3): Daz Studio's subdivided shape on a Multires modifier.

The mesh keeps Daz's base resolution (shape keys, weights and "Blender to Daz" morphs need it); a Multires modifier
carries the subdivided shape. bpy.ops.object.multires_reshape copies the vertex positions of another mesh given in
Blender's own subdivision order at the modifier's level (subd.blender_order() maps Daz's order to it). Multires keeps
them as displacement from the limit surface of the base as it is deformed at that moment (shape keys, armature), so
reshape() runs with every bone channel at rest: the base is then what Daz subdivided (the rest shape with the morphs
at their values, correctives at their rest values through their drivers).
"""

import time

import bpy
import numpy as np

from .dbb_format import hd, subd

MODIFIER = "Daz HD"


def can_carry(obj):
    """None when an HD shape can go on obj, else why not: Multires needs the mesh as built, deformed only (a geograft
    weld or a strand anchor before it would change what it reads)."""
    others = [m.name for m in obj.modifiers if m.type != "ARMATURE"]
    return f"modifiers {others} come before it" if others else None


def add_modifier(context, obj, rec, viewport_level):
    """Multires modifier subdivided to the HD level (Catmull-Clark, Blender's defaults); reshape() puts the shape on."""
    level = rec["hd"]["level"]
    mod = obj.modifiers.new(MODIFIER, "MULTIRES")
    with context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                               selected_editable_objects=[obj]):
        for _ in range(level):
            bpy.ops.object.multires_subdivide(modifier=mod.name, mode="CATMULL_CLARK")
    mod.levels = max(1, min(viewport_level, level))
    mod.sculpt_levels = level
    mod.render_levels = level
    return mod


CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")


def _rest_pose(rig):
    """Puts rig at rest, its constraints muted (shape sliders' helpers move and scale bones at the shape sent, plan
    item 21.1); returns what _put_back_pose() needs. The channels themselves are kept: a matrix_basis set back is
    decomposed again, off in the last digits."""
    saved = [(pb, [tuple(getattr(pb, c)) for c in CHANNELS], [(con, con.mute) for con in pb.constraints])
             for pb in rig.pose.bones] if rig else []
    for pb, _, cons in saved:
        pb.matrix_basis.identity()
        for con, _ in cons:
            con.mute = True
    return saved


def _put_back_pose(saved):
    for pb, values, cons in saved:
        for c, v in zip(CHANNELS, values):
            setattr(pb, c, v)
        for con, mute in cons:
            con.mute = mute


def evaluated_points(context, obj):
    """Evaluated vertices of obj (object space, Blender metres) as an n x 3 float32 array."""
    dg = context.evaluated_depsgraph_get()
    dg.update()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", co)
    finally:
        ev.to_mesh_clear()
    return co.reshape(-1, 3)


def reshape(context, obj, rec, folder, rig=None):
    """Puts the package's HD points on obj's Multires modifier (made by add_modifier()), with rig at rest meanwhile.
    Returns what the import report records: level, vertices, seconds, and the largest distance (cm) between Blender's
    top level and the points, measured at rest right after."""
    t0 = time.monotonic()
    level = rec["hd"]["level"]
    mod = obj.modifiers[MODIFIER]
    points = hd.read(folder, rec)
    me = obj.data
    ev = np.empty(2 * len(me.edges), dtype=np.int32)
    me.edges.foreach_get("vertices", ev)
    perm = subd.blender_order(rec["mesh"]["faces"], rec["mesh"]["vertex_count"], ev.reshape(-1, 2).tolist(), level)
    t_order = time.monotonic()
    flat = np.frombuffer(hd.to_blender(points, perm), dtype=np.float32)
    src_me = bpy.data.meshes.new(obj.name + " HD source")
    src_me.vertices.add(len(perm))
    src_me.vertices.foreach_set("co", flat)
    src = bpy.data.objects.new(src_me.name, src_me)
    context.scene.collection.objects.link(src)
    saved = _rest_pose(rig)
    shown = [m.show_viewport for m in obj.modifiers]
    levels = mod.levels
    try:
        for m in obj.modifiers:  # nothing after the Multires modifier (a shell or strand binding reads it)
            m.show_viewport = m.type == "ARMATURE" or m == mod
        mod.levels = level
        context.view_layer.update()
        with context.temp_override(object=obj, active_object=obj, selected_objects=[obj, src],
                                   selected_editable_objects=[obj, src]):
            bpy.ops.object.multires_reshape(modifier=mod.name)
        got = evaluated_points(context, obj)
        err = float(np.sqrt(((got - flat.reshape(-1, 3)) ** 2).sum(axis=1)).max()) * 100.0 \
            if got.shape[0] == len(perm) else float("inf")
    finally:
        bpy.data.objects.remove(src)
        bpy.data.meshes.remove(src_me)
        mod.levels = levels
        for m, s in zip(obj.modifiers, shown):
            m.show_viewport = s
        _put_back_pose(saved)
        context.view_layer.update()
    return {"level": level, "vertices": len(perm), "max_error_cm": err,
            "seconds": round(time.monotonic() - t0, 3), "order_seconds": round(t_order - t0, 3)}
