# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A figure on its own, to measure what it shows (engine.py; plan item 9.3d): `members` the meshes its armature deforms,
`alone` a scene of just these and the armature, `at_rest` the same at Daz's rest pose (the user's bone pose cleared, the
constraints of Rigify and the user muted, the animation set aside, the names asked for at 0, whatever drives them). The
figure and the user's scene end exactly as they were.
"""

import contextlib
import json

import bpy
import numpy as np
from mathutils import Matrix

from . import importer, rigify_rig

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
                owner, name = _slot(i, fc.data_path)
                own = fc.data_path.endswith('"]') and name in owner.keys()  # a property is in double precision there only
                value = owner[name] if own else i.path_resolve(fc.data_path)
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


def _ids():
    """Whatever a figure and what it depends on may be made of"""
    d = bpy.data
    for collection in (d.objects, d.armatures, d.meshes, d.shape_keys, d.curves, d.lattices, d.materials, d.node_groups):
        yield from collection
    yield from (m.node_tree for m in d.materials if m.node_tree is not None)


class Stage:
    """A scene of `alone` and what Blender works out in it"""

    def __init__(self, scene, graph):
        self.scene, self.graph = scene, graph

    def update(self):
        self.scene.view_layers[0].update()

    def shown(self, o):
        return o.evaluated_get(self.graph)

    def positions(self, objs):
        """{object name: flat local vertex coordinates, float32: Blender copies such a buffer whole} as the figure is
        now."""
        self.update()
        out = {}
        for o in objs:
            ev = self.shown(o)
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


@contextlib.contextmanager
def alone(context, rig, objs, on):
    """A Stage with `rig` and the meshes `objs` only, whatever hides them in the user's scene, which does not leave its
    frame: posed, with every shape key at its value, and of the modifiers those that `on` says. The switches for that, and
    what an animation sets, are as they were at the end."""
    home = context.scene
    scene = bpy.data.scenes.new("Ropeway frames")
    modifiers = [(m, m.show_viewport) for o in objs for m in o.modifiers]
    off, solo = [o for o in (rig, *objs) if o.hide_viewport], [o for o in objs if o.show_only_shape_key]
    position = rig.data.pose_position
    saved = animated(_ids())  # now: Blender writes what the actions have at the frame as soon as it makes the scene's graph
    try:
        scene.render.fps, scene.render.fps_base = home.render.fps, home.render.fps_base
        scene.frame_current = home.frame_current
        for o in (rig, *objs):
            scene.collection.objects.link(o)
        for m, was in modifiers:
            m.show_viewport = was and on(m)
        for o in off:
            o.hide_viewport = False
        for o in solo:
            o.show_only_shape_key = False
        rig.data.pose_position = "POSE"
        with context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            graph = bpy.context.evaluated_depsgraph_get()
        yield Stage(scene, graph)
    finally:
        bpy.data.scenes.remove(scene)
        rig.data.pose_position = position
        for o in solo:
            o.show_only_shape_key = True
        for o in off:
            o.hide_viewport = True
        for m, was in modifiers:
            m.show_viewport = was
        rig.update_tag()
        context.view_layer.update()  # may set what the action has at this frame
        put_back(saved)


@contextlib.contextmanager
def at_rest(context, rig, objs, names, on=lambda m: m.type == "ARMATURE"):
    """The Stage of `alone` with the figure at Daz's rest pose and its properties `names` at 0, whatever drives them;
    everything put back at the end."""
    ad = rig.animation_data
    tweaked = ad is not None and ad.use_tweak_mode
    keyed = animated([rig])
    channels = {pb.name: [tuple(getattr(pb, c)) for c in CHANNELS] for pb in rig.pose.bones}  # exactly
    values = {n: rig[n] for n in names}
    paths = {importer.prop_path(n) for n in names}
    muted = [(c, c.mute) for pb in rig.pose.bones for c in pb.constraints if c.name not in importer.OUR_ORDER]
    muted += [(d, d.mute) for d in (ad.drivers if ad else ()) if d.data_path in paths]
    helpers = rig.data.collections.get(importer.SLIDER_HELPERS)
    helpers = set(helpers.bones.keys()) if helpers is not None else ()
    with alone(context, rig, objs, on) as stage:
        if tweaked:  # the action and the NLA switch belong to the strip that is open until it is closed
            ad.use_tweak_mode = False
        anim = (ad.action, ad.action_slot, ad.use_nla) if ad else None
        try:
            if ad:
                ad.action = None
                ad.use_nla = False
            for pb in rig.pose.bones:
                if pb.name not in helpers:  # one may hold a turn that is always there (Genesis 9's eyes)
                    pb.matrix_basis = Matrix.Identity(4)
            for x, _ in muted:
                x.mute = True
            for n in names:
                rig[n] = 0.0
            rig.update_tag()
            yield stage
        finally:
            if anim:
                action, slot, nla = anim
                ad.action = action
                if action is not None and slot is not None:
                    ad.action_slot = slot
                ad.use_nla = nla
                if tweaked:
                    ad.use_tweak_mode = True
            for x, was in muted:
                x.mute = was
            context.view_layer.update()  # sets what the action has at this frame
            put_back(keyed)
            for n, v in values.items():
                rig[n] = v
            for pb in rig.pose.bones:
                for c, v in zip(CHANNELS, channels[pb.name]):
                    setattr(pb, c, v)


@contextlib.contextmanager
def object_mode(context):
    """Object Mode, then the mode there was"""
    o = context.object
    mode = o.mode if o is not None else "OBJECT"
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        yield
    finally:
        if mode != "OBJECT":
            context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode=mode)
