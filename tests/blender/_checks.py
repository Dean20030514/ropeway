"""Measurements shared by the Blender test scripts: what Blender evaluates, in Daz space (cm, Y up)."""

import bpy
from mathutils import Vector

from dbb_format import axes


def to_daz(world_co):
    return axes.point_to_daz(tuple(world_co))


def max_error(a, b):
    return max(max(abs(x - y) for x, y in zip(p, q)) for p, q in zip(a, b)) if a else 0.0


def evaluated_vertices(obj, without_subdivision=True):
    """World-space vertex positions of the evaluated mesh (shape keys, armature), in Daz cm."""
    saved = []
    if without_subdivision:
        for m in obj.modifiers:
            if m.type == "SUBSURF" and m.show_viewport:
                m.show_viewport = False
                saved.append(m)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world
        out = [to_daz(mw @ v.co) for v in me.vertices]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return out


def posed_bone_points(arm_obj, name, daz_end):
    """(head, tail, end) of a posed bone in Daz cm; `end` is the Daz end point carried by the bone's transform."""
    pb = arm_obj.pose.bones[name]
    mw = arm_obj.matrix_world
    rest_inv = pb.bone.matrix_local.inverted()
    end_rest = Vector(axes.point_to_blender(daz_end))
    end = mw @ (pb.matrix @ (rest_inv @ end_rest))
    return to_daz(mw @ pb.head), to_daz(mw @ pb.tail), to_daz(end)
