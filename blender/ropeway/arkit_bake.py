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

import contextlib
import json
import time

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
    keys = {}
    with object_mode(context):
        view_layer = context.view_layer
        active, selected = view_layer.objects.active, [o for o in view_layer.objects if o.select_get()]
        with at_rest(context, rig, objs, names) as stage:
            base = stage.positions(objs)
            for n in names:
                rig[n] = 1.0
                rig.update_tag()
                keys[n] = stage.positions(objs)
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
