# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The picture a package from Daz Studio is to give in Blender (root plan item 122): Blender's own cube, light and camera
of a new file step aside for the first package, and with the tick "Same picture" in Daz Studio the cameras and lights
sent before give way to those of this package. Both after an import that went well, in its undo step.
"""

import bpy

from .language import some

# Blender's new file (factory startup, 5.2.6 and 5.3.1, the same with a Chinese interface): object -> location, rotation
PLACES = {"Cube": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
          "Light": ((4.0762, 1.0055, 5.9039), (0.6503, 0.0552, 1.8664)),
          "Camera": ((7.3589, -6.9258, 4.9583), (1.1093, 0.0, 0.8149))}
LIGHT = {"type": "POINT", "energy": 1000.0, "color": (1.0, 1.0, 1.0), "shadow_soft_size": 0.1}
CAMERA = {"type": "PERSP", "lens": 50.0, "sensor_width": 36.0, "shift_x": 0.0, "shift_y": 0.0, "clip_end": 100.0}
GREY = (0.8, 0.8, 0.8, 1.0)


def _same(a, b):
    if isinstance(b, str):
        return a == b
    if isinstance(b, float):
        return abs(a - b) < 1e-3
    return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))


def _untouched(obj):
    """Whether `obj` is the object of its name of Blender's new file as Blender made it."""
    data = obj.data
    if obj.library or obj.override_library or obj.parent or obj.constraints or obj.modifiers or obj.animation_data \
            or len(obj.keys()) or data is None or data.users > 1 or data.animation_data or obj.hide_get() or obj.hide_render \
            or any(o.parent == obj for o in bpy.data.objects):
        return False
    place, turn = PLACES[obj.name]
    if obj.rotation_mode != "XYZ" or not (_same(obj.location, place) and _same(obj.rotation_euler, turn)
                                          and _same(obj.scale, (1.0, 1.0, 1.0))):
        return False
    if obj.name == "Cube":
        if obj.type != "MESH" or data.shape_keys or obj.vertex_groups or len(data.vertices) != 8 or len(data.polygons) != 6 \
                or any(abs(abs(c) - 1.0) > 1e-4 for v in data.vertices for c in v.co):
            return False
        looks = list(data.materials)
        nodes = looks[0].node_tree.nodes if len(looks) == 1 and looks[0] and looks[0].node_tree else ()
        return sorted(n.bl_idname for n in nodes) == ["ShaderNodeBsdfPrincipled", "ShaderNodeOutputMaterial"] and all(
            _same(n.inputs["Base Color"].default_value, GREY) for n in nodes if "Base Color" in n.inputs)
    kind, own = ("LIGHT", LIGHT) if obj.name == "Light" else ("CAMERA", CAMERA)
    return obj.type == kind and all(_same(getattr(data, k), want) for k, want in own.items())


def hide_defaults(context, with_camera):
    """Hides the objects of Blender's new file that nobody touched, in the viewport and in renders: the cube and the
    light, and the camera when the package brought one (`with_camera`). Returns their names."""
    hidden = []
    for name in PLACES:
        obj = context.view_layer.objects.get(name)
        if obj is None or (name == "Camera" and (not with_camera or context.scene.camera == obj)) or not _untouched(obj):
            continue
        obj.hide_set(True)
        obj.hide_render = True
        hidden.append(name)
    return hidden


def _remove(obj):
    data = obj.data
    bpy.data.objects.remove(obj)
    if data is not None and data.users == 0:
        bpy.data.batch_remove([data])


def replace_earlier(context, result):
    """The cameras and lights that `result`, an import's, made take the place of those from Daz Studio of the same Daz
    names that were in the scene: their Blender names, their collections and what points at them. Returns (how many gave
    way, the lights from Daz Studio that this package does not have and that still shine)."""
    made = {bpy.data.objects[n] for e in result["cameras"].values() for n in (e["object"],)} | \
        {bpy.data.objects[n] for e in result["lights"].values() for n in e["objects"]}
    news = {}  # (kind, Daz name) -> the package's: (its entry, its objects: a two-sided light has two)
    for kind, entries in (("dbb_camera", result["cameras"]), ("dbb_light", result["lights"])):
        for entry in entries.values():
            objs = [bpy.data.objects[n] for n in entry.get("objects") or [entry["object"]]]
            news.setdefault((kind, objs[0][kind]), []).append((entry, objs))
    gave_way = 0
    for (kind, daz), group in news.items():
        old = [o for o in context.scene.objects if o.get(kind) == daz and o not in made and o.library is None]
        whole = [o for o in old if o.parent not in old]  # not the back of a two-sided light
        names = []
        for i, before in enumerate(whole):
            _entry, objs = group[min(i, len(group) - 1)]
            homes = list(before.users_collection)
            names.append([o.name for o in (before, *(b for b in old if b.parent == before))])
            before.user_remap(objs[0])
            if i >= len(group):  # sent more than once without the tick: one of them is enough
                continue
            for o in objs:
                for c in list(o.users_collection):
                    if c not in homes:
                        c.objects.unlink(o)
                for c in homes:
                    if o.name not in c.objects:
                        c.objects.link(o)
        gave_way += len(whole)
        for o in old:
            _remove(o)
        for earlier, (entry, objs) in zip(names, group):
            for o, name in zip(objs, earlier):
                o.name = name
            if "objects" in entry:
                entry["objects"] = [o.name for o in objs]
            else:
                entry["object"] = objs[0].name
    left = [o.name for o in context.scene.objects if "dbb_light" in o and o not in made and not o.hide_render
            and "dbb_light" not in (o.parent or {})]
    return gave_way, left


def after_import(context, result, first, replace=False):
    """What goes with the import `result` was made by: `first`, whether the scene had nothing from Daz Studio before;
    `replace`, whether its cameras and lights take the place of earlier ones. Returns (sentences for the message,
    warnings)."""
    notes, warnings = [], []
    if replace and not result.get("update"):
        gave_way, left = replace_earlier(context, result)
        if gave_way:
            notes.append(f"{gave_way} cameras and lights sent before gave way to these")
        if left:
            warnings.append(f"lights sent before that are not in this package still shine: {some(left)}")
    if first:
        hidden = hide_defaults(context, bool(result.get("cameras")))
        if hidden:
            notes.append(f"the new file's own {', '.join(hidden)} hidden, unchanged")
    return notes, warnings


def wants_cycles(scene):
    """Whether `scene` has lights from Daz Studio that its render engine does not show as Iray does."""
    return scene.render.engine != "CYCLES" and any("dbb_light" in o for o in scene.objects)
