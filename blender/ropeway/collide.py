# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Clothing kept out of the body as Daz Studio's mesh smoothing keeps it when it renders (root plan item 85,
spec/FORMAT.md "Mesh smoothing"): a Shrinkwrap modifier right after the Armature, an approximation of Daz's collision
that follows any pose. It works in renders and is off in the viewport, where Genesis 9 with two garments played 2.3 to
3.5 times slower with it (2026-12-24: the body has to be subdivided on the processor). Only an import adds it: what a
user changed or removed stays that way through updates.
"""

import contextlib

import bpy

MODIFIER = "Daz Collision"
OFFSET_M = 0.0005  # how far outside the surface a point that was inside ends up


def modifiers(obj):
    return [m for m in obj.modifiers if m.type == "SHRINKWRAP" and m.name.startswith(MODIFIER)]


def _reaches(obj, other):
    """Whether `obj` is kept out of `other`, directly or through what it is kept out of: Blender cannot work out two
    objects that wait for each other."""
    seen, todo = set(), [obj]
    while todo:
        o = todo.pop()
        if o == other:
            return True
        if o is not None and o not in seen:
            seen.add(o)
            todo += [m.target for m in modifiers(o)]
    return False


def _target(rec, objects, made, attached, grafts):
    """The mesh object the item of `rec` collides with, or None."""
    s = rec["smoothing"]
    if "collision_item" not in s and rec["id"] in attached:  # its figure was in the scene already
        return attached[rec["id"]][0]
    tid = s.get("collision_item", rec.get("conform_target"))
    while tid in grafts:  # drawn as part of its figure
        tid = objects[tid]["conform_target"]
    obj = made.get(tid)
    return obj if obj is not None and obj.type == "MESH" else None


def add(obj, target):
    m = obj.modifiers.new(MODIFIER, "SHRINKWRAP")
    m.wrap_method, m.wrap_mode = "NEAREST_SURFACEPOINT", "OUTSIDE"  # moves only the points inside the target
    m.target, m.offset = target, OFFSET_M
    m.show_viewport = m.show_expanded = False
    armatures = [i for i, x in enumerate(obj.modifiers) if x.type == "ARMATURE"]
    obj.modifiers.move(len(obj.modifiers) - 1, armatures[-1] + 1 if armatures else 0)


def add_all(ordered, objects, made, attached, grafts, report):
    """Gives each object of a package that Daz Studio keeps out of another one a modifier that does, but for one that
    plays a vertex cache: its simulation had its own collision."""
    from . import hidden  # it imports importer.py, which imports this module
    for rec in ordered:
        s = rec.get("smoothing")
        obj = made.get(rec["id"])
        if not s or not s["collide"] or rec["id"] in grafts or obj is None or \
                any(m.type == "MESH_CACHE" for m in obj.modifiers):
            continue
        target = _target(rec, objects, made, attached, grafts)
        if target is None or target == obj:
            continue  # not sent (Daz Studio's report says so), or the clothing came in without its figure
        if hidden.has_parts(target):  # a surface with holes would pull the clothing out of shape
            report.warn(f"{rec['label']}: not kept out of {target.name}, parts of which are hidden")
            continue
        if _reaches(target, obj):
            report.warn(f"{rec['label']}: not kept out of {target.name}, which is kept out of it")
            continue
        add(obj, target)
        report.objects[rec["id"]]["collision"] = target.name


@contextlib.contextmanager
def off(obj):
    """`obj` without its collision while its shape is read: what goes back to Daz Studio gets Daz's own there."""
    shown = [m for m in modifiers(obj) if m.show_viewport]
    for m in shown:
        m.show_viewport = False
    if shown:
        bpy.context.view_layer.update()
    try:
        yield
    finally:
        for m in shown:
            m.show_viewport = True
        if shown:
            bpy.context.view_layer.update()
