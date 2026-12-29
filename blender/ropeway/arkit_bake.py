# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""52 ARKit shape keys baked from a figure's ARKit names (plan item 9.3d; spec/FORMAT.md "ARKit names").

For tools and engines that drive mesh shape keys by ARKit name (face capture apps, game engines through FBX): copies
of the meshes the figure's armature deforms (the figure, its eyes, mouth, lashes, brows, tear, clothing), each with a
Basis and one shape key per ARKit name, on a plain copy of the armature (Daz bones only, at rest, no constraints, no
drivers, no custom properties). The keys hold what the figure shows with that name at 1, measured at Daz's rest pose
(the user's bone pose cleared, the constraints of Rigify and the user muted, the animation set aside, every name at 0
but the one): the morphs it dials and what the jaw, eye and lid bones it turns do to the skin. The Basis is the figure as
shaped now (its sliders at their values) at rest. The copies carry no drivers, no modifier but the Armature one, and none
of the extension's custom properties; the original objects end exactly as they were.
"""

import time

import json

import bpy
import numpy as np
from mathutils import Matrix

from . import importer, rigify_rig

SUFFIX = " ARKit"
CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")


def members(rig):
    """Mesh objects `rig` deforms (an Armature modifier on it), by name."""
    return sorted(importer.deformed_meshes(rig), key=lambda o: o.name)


def _slot(owner, path):
    """(object, attribute) or (object, key) that `path` of the ID `owner` names"""
    if path.endswith("]"):
        at = path.rindex("[")
        key = path[at + 1:-1]
        key = json.loads(key) if key.startswith('"') else int(key)
        return (owner.path_resolve(path[:at]) if at else owner), key
    head, _, name = path.rpartition(".")
    return (owner.path_resolve(head) if head else owner), name


def animated(ids):
    """[(ID, path, value)] of every property an action of `ids` animates, as it is now: a value changed by hand and not
    keyed is nowhere else, and Blender sets the action's when an action is given back or a frame shown"""
    out, seen = [], set()
    for i in ids:
        for fc in rigify_rig.all_curves(i):
            if (i, fc.data_path) in seen:
                continue
            seen.add((i, fc.data_path))
            try:
                value = i.path_resolve(fc.data_path)
            except ValueError:
                continue
            out.append((i, fc.data_path, tuple(value) if hasattr(value, "__len__") and not isinstance(value, str) else value))
    return out


def put_back(saved):
    for i, path, value in saved:
        try:
            owner, name = _slot(i, path)
            if isinstance(name, str) and hasattr(type(owner), "bl_rna") and name in type(owner).bl_rna.properties:
                setattr(owner, name, value)
            else:
                owner[name] = value
        except (AttributeError, KeyError, TypeError, ValueError):
            pass  # read only


class AtRest:
    """The figure at Daz's rest pose with its properties `names` at 0 and only Armature modifiers on the meshes `objs`,
    all of them shown (Blender does not work out a hidden one); everything put back on exit."""

    def __init__(self, rig, objs, names):
        self.rig, self.objs, self.names = rig, objs, names

    def __enter__(self):
        rig = self.rig
        here = bpy.context.view_layer.objects
        self.hidden = [(o, o.hide_viewport, o.hide_get()) for o in self.objs
                       if o.name in here and (o.hide_viewport or o.hide_get())]
        for o, _off, _eye in self.hidden:
            o.hide_viewport = False
            o.hide_set(False)
        self.channels = {pb.name: [tuple(getattr(pb, c)) for c in CHANNELS] for pb in rig.pose.bones}  # exactly
        self.muted = [(c, c.mute) for pb in rig.pose.bones for c in pb.constraints if c.name not in importer.OUR_ORDER]
        ad = rig.animation_data
        self.anim = (ad.action, ad.action_slot, ad.use_nla) if ad else None
        self.keyed = animated([rig])
        self.values = {n: rig[n] for n in self.names}
        self.shown = [(m, m.show_viewport) for o in self.objs for m in o.modifiers if m.type != "ARMATURE"]
        self.pose_position = rig.data.pose_position
        helpers = rig.data.collections.get(importer.SLIDER_HELPERS)
        helpers = set(helpers.bones.keys()) if helpers is not None else ()
        for pb in rig.pose.bones:
            if pb.name not in helpers:  # one may hold a turn that is always there (Genesis 9's eyes)
                pb.matrix_basis = Matrix.Identity(4)
        for c, _ in self.muted:
            c.mute = True
        if ad:
            ad.action = None
            ad.use_nla = False
        for n in self.names:
            rig[n] = 0.0
        for m, _ in self.shown:
            m.show_viewport = False
        rig.data.pose_position = "POSE"  # the names turn bones: a rest-position armature would drop that
        rig.update_tag()
        return self

    def __exit__(self, *exc):
        rig = self.rig
        rig.data.pose_position = self.pose_position
        for m, shown in self.shown:
            m.show_viewport = shown
        if self.anim:
            action, slot, nla = self.anim
            ad = rig.animation_data
            ad.action = action
            if action is not None and slot is not None:
                ad.action_slot = slot
            ad.use_nla = nla
        for c, mute in self.muted:
            c.mute = mute
        bpy.context.view_layer.update()  # sets what the action has at this frame
        put_back(self.keyed)
        for n, v in self.values.items():
            rig[n] = v
        for pb in rig.pose.bones:
            for c, v in zip(CHANNELS, self.channels[pb.name]):
                setattr(pb, c, v)
        for o, off, eye in self.hidden:
            o.hide_set(eye)
            o.hide_viewport = off
        rig.update_tag()
        bpy.context.view_layer.update()
        return False


def positions(context, objs):
    """{object name: flat local vertex coordinates, float32: Blender copies such a buffer whole} as the figure is
    evaluated now."""
    context.view_layer.update()
    depsgraph = context.evaluated_depsgraph_get()
    out = {}
    for o in objs:
        ev = o.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        try:
            if len(mesh.vertices) != len(o.data.vertices):
                raise ValueError(f"{o.name}: its modifiers change the vertex count ({len(o.data.vertices)} -> "
                                 f"{len(mesh.vertices)})")
            co = np.empty(3 * len(mesh.vertices), dtype=np.float32)
            mesh.vertices.foreach_get("co", co)
        finally:
            ev.to_mesh_clear()
        out[o.name] = co
    return out


def _strip(idblock):
    for k in list(idblock.keys()):
        del idblock[k]


def _plain_armature(context, rig, collection):
    """A copy of `rig` with the Daz bones only, at rest: no constraints, drivers, slider helpers or custom properties."""
    data = rig.data.copy()
    arm = rig.copy()
    arm.data = data
    arm.name = data.name = rig.name + SUFFIX
    arm.animation_data_clear()
    data.animation_data_clear()
    arm.parent = None
    collection.objects.link(arm)
    arm.matrix_world = rig.matrix_world.copy()
    _strip(arm)
    _strip(data)
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        _strip(pb)
        pb.matrix_basis = Matrix.Identity(4)
    helpers = [b.name for b in data.bones if "dbb_center" not in b]  # Daz bones carry their Daz frame
    if helpers:
        def remove(edit_bones):
            for name in helpers:
                edit_bones.remove(edit_bones[name])

        importer._edit_bones(context, arm, remove)
    for b in data.bones:
        _strip(b)
    coll = data.collections.get(importer.SLIDER_HELPERS)
    if coll is not None:
        data.collections.remove(coll)
    return arm


def _copy(o, arm, base, keys, names, collection):
    data = o.data.copy()
    c = o.copy()
    c.data = data
    c.name = data.name = o.name + SUFFIX
    c.animation_data_clear()
    data.animation_data_clear()
    collection.objects.link(c)
    if data.shape_keys is not None:
        c.shape_key_clear()
    data.vertices.foreach_set("co", base)
    data.update()
    c.shape_key_add(name="Basis", from_mix=False)
    for n in names:
        kb = c.shape_key_add(name=n, from_mix=False)
        kb.points.foreach_set("co", keys[n][o.name])
        kb.slider_min, kb.slider_max, kb.value = 0.0, 1.0, 0.0
    for m in list(c.modifiers):
        if m.type == "ARMATURE":
            m.object = arm
        else:
            c.modifiers.remove(m)
    c.constraints.clear()
    c.parent = arm
    c.matrix_parent_inverse = Matrix.Identity(4)
    c.matrix_basis = Matrix.Identity(4)
    _strip(c)
    _strip(data)
    return c


def bake(context, rig):
    """Copies of the meshes `rig` deforms with the 52 ARKit shape keys, on a plain armature, in a new collection
    "<rig> ARKit". Returns {"collection", "armature", "objects": {original: copy}, "names", "seconds"}; refusals raise
    ValueError."""
    t = time.monotonic()
    names = importer.arkit_layer(rig)["names"]
    if not names:
        raise ValueError(f"{rig.name} has no ARKit names (send its face slider groups from Daz)")
    objs = members(rig)
    if not objs:
        raise ValueError(f"{rig.name} deforms no mesh")
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    view_layer = context.view_layer
    active, selected = view_layer.objects.active, [o for o in view_layer.objects if o.select_get()]
    keys = {}
    with AtRest(rig, objs, names):
        base = positions(context, objs)
        for n in names:
            rig[n] = 1.0
            rig.update_tag()
            keys[n] = positions(context, objs)
            rig[n] = 0.0
        rig.update_tag()
    collection = bpy.data.collections.new(rig.name + SUFFIX)
    context.scene.collection.children.link(collection)
    arm = _plain_armature(context, rig, collection)
    copies = {o.name: _copy(o, arm, base[o.name], keys, names, collection).name for o in objs}
    for o in view_layer.objects:
        o.select_set(o in selected)
    view_layer.objects.active = active
    return {"collection": collection.name, "armature": arm.name, "objects": copies, "names": list(names),
            "seconds": round(time.monotonic() - t, 2)}
