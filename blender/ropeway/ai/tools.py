# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender's tools (spec/SERVER.md rules B3 to B5), run by listen.py on Blender's main thread.

Each handler takes a mailbox Call and returns Content blocks; an expected failure raises ToolError. Every tool runs
inside a context override of the largest 3D viewport (B2), so context members and operators work as in the UI.
Objects are found by name, never by anything the user sees translated. Text from the file is the user's data: the
model is told so in the tool descriptions, and it is cut in length here.
"""

import contextlib
import difflib
import json
import os
import re
import time

import bpy
import imbuf
import mathutils

from . import ToolError, image, pyrun, text

MAX_TEXT = 200  # B3: text from the file
MAX_PATH = 500
MAX_VALUE = 1000  # B3: characters of JSON one custom property's list or object is given in, at most
GEOMETRY = {"MESH", "CURVE", "SURFACE", "FONT", "META", "VOLUME", "POINTCLOUD", "CURVES", "GREASEPENCIL", "LATTICE"}
UNDO_NAME = "Ropeway script"
MAX_NEAR = 10  # B3: names a refusal proposes
WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\W\da-zA-Z_]+")  # of a name: LeftHand, l_hand, hand.L, lHand
SIDES = {"l": "l", "left": "l", "r": "r", "right": "r"}


def _listen():
    from .. import listen  # listen imports this module
    return listen


def clip(value, limit=MAX_TEXT):
    return pyrun.clip(value, limit)


def num(x):
    return round(float(x), 4) + 0.0  # + 0.0 turns -0.0 into 0.0


def vec(v):
    return [num(x) for x in v]


def invalid(message):
    return ToolError("invalid_arguments", message)


def _parts(name):
    """A name's side ("l", "r" or "") and its other words run together: hand.L, LeftHand and l_hand are one."""
    words = [w.casefold() for w in WORDS.findall(name)]
    return "".join(SIDES[w] for w in words if w in SIDES), "".join(w for w in words if w not in SIDES)


def near_names(name, names):
    """Up to MAX_NEAR of `names` that `name` could mean: those with the same words, those that hold it, then those
    spelled like it."""
    name, names = str(name), list(names)
    same = [n for n in names if _parts(n) == _parts(name) and _parts(name)[1]]
    holding = [n for n in names if name.casefold() in n.casefold()]
    folded = {n.casefold(): n for n in names}
    alike = [folded[k] for k in difflib.get_close_matches(name.casefold(), folded, 5, 0.7)]
    return list(dict.fromkeys(same + holding + alike))[:MAX_NEAR]


def instead(name, names):
    """The end of a refusal of a name that is not among `names`: what to use instead, or ""."""
    near = near_names(name, names)
    if not near:
        return ""
    return f": use {near[0]!r} instead" if len(near) == 1 else f": use one of these instead: {', '.join(map(repr, near))}"


def op_of(where, item, ops, keys, required):
    """The "op" of one item of a list of ops (B20, B21): an object with a known op, only that op's keys and all the
    keys it needs."""
    if not isinstance(item, dict):
        raise invalid(f"{where} must be an object")
    op = item.get("op")
    if op not in ops:
        raise invalid(f"{where}: op must be one of {', '.join(ops)}")
    extra = sorted(set(item) - set(keys[op]) - {"op"})
    if extra:
        raise invalid(f"{where}: {op} does not take {', '.join(extra)}")
    missing = [k for k in required[op] if k not in item]
    if missing:
        raise invalid(f"{where}: {op} needs {', '.join(missing)}")
    return op


def reply(out):
    """A tool's result: its JSON as one text block."""
    return [text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))]


def absolute(path, what, limit=None):
    """An absolute path without '..', normalized; the message shows the path cut to `limit` when given."""
    if not os.path.isabs(path):
        shown = clip(path, limit) if limit else path
        raise invalid(f"{what} must be an absolute path: {shown!r}")
    if ".." in path.replace("\\", "/").split("/"):
        raise invalid(f"{what} must not contain '..'")
    return os.path.normpath(path)


def numbered(stem, ext=""):
    """<stem>-<yyyymmdd-hhmmss><ext>, or with -2, -3... before <ext> while that exists (B11, B14)."""
    base = f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}"
    path, n = base + ext, 2
    while os.path.lexists(path):
        path, n = f"{base}-{n}{ext}", n + 1
    return path


# ---------------------------------------------------------------- context

def _largest_view3d(screens):
    """(window, area, region) of the largest 3D viewport among (window, screen) pairs, or None."""
    best = None
    for window, screen in screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            regions = [r for r in area.regions if r.type == "WINDOW"]  # four in a quad view: region_3d is the last one's
            if regions and (best is None or area.width * area.height > best[1].width * best[1].height):
                best = (window, area, regions[-1])
    return best


def view3d():
    """(window, area, region) of the largest 3D viewport in Blender's windows, or None. In background mode, when they
    show none, that of the file's other screens, with None for the window."""
    windows = bpy.context.window_manager.windows  # not a render or preferences window: it cannot be overridden
    found = _largest_view3d([(w, w.screen) for w in windows if not w.screen.is_temporary])
    if found is None and bpy.app.background:
        found = _largest_view3d([(None, s) for s in bpy.data.screens if not s.is_temporary])
    return found


def override():
    """temp_override arguments for B2: the largest 3D viewport, else the first window, else nothing (background)."""
    found = view3d()
    if found is not None and found[0] is not None:
        window, area, region = found
        return {"window": window, "area": area, "region": region}
    window = next((w for w in bpy.context.window_manager.windows if not w.screen.is_temporary), None)
    return {"window": window} if window is not None else {}


def in_context(handler):
    def run(call):
        with bpy.context.temp_override(**override()):
            return handler(call)
    run.__name__ = handler.__name__
    return run


# ---------------------------------------------------------------- data

def describe(value):
    """Blender's own types as JSON data (B5); pyrun.NOT_MINE for anything else."""
    if isinstance(value, bpy.types.ID):
        out = {"type": value.bl_rna.identifier, "name": value.name}
        if value.library is not None:
            out["library"] = clip(value.library.filepath, MAX_PATH)
        return out
    if isinstance(value, bpy.types.bpy_struct):
        out = {"type": value.bl_rna.identifier}
        name = getattr(value, "name", None)
        if isinstance(name, str):
            out["name"] = name
        return out
    if isinstance(value, mathutils.Matrix):
        return [[num(x) for x in row] for row in value]
    if isinstance(value, (mathutils.Vector, mathutils.Euler, mathutils.Quaternion, mathutils.Color)):
        return vec(value)
    if isinstance(value, (bpy.types.bpy_prop_collection, bpy.types.bpy_prop_array)):
        return pyrun.to_data(list(value[:pyrun.MAX_ITEMS + 1]), describe, 1)
    if hasattr(value, "to_dict"):  # ID properties: groups and arrays of custom properties
        return pyrun.to_data(value.to_dict(), describe, 1)
    if hasattr(value, "to_list"):
        return pyrun.to_data(value.to_list(), describe, 1)
    return pyrun.NOT_MINE


def from_file(value, limit):
    """A custom property's value as B3 gives text from the file: strings cut at 200 characters, lists and objects at
    `limit` entries, a last one saying how many more (the transfer's own keep hundreds of its morphs)."""
    if isinstance(value, str):
        return clip(value)
    if isinstance(value, list):
        out = [from_file(v, limit) for v in value[:limit]]
        if len(value) > limit:
            out.append(f"... {len(value) - limit} more")
        return out
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if i == limit:
                out["..."] = f"{len(value) - limit} more"
                break
            out[clip(k)] = from_file(v, limit)
        return out
    return value


def custom_value(value, limit):
    """A custom property's value (B3): cut as from_file says; a list or object still longer than MAX_VALUE
    characters of JSON is said in a few words instead."""
    out = from_file(value, limit)
    if isinstance(value, (list, dict)) and len(json.dumps(out, ensure_ascii=False, separators=(",", ":"))) > MAX_VALUE:
        kind = "list" if isinstance(value, list) else "object"
        return f"{kind} of {len(value)} entries, not shown: run_blender_python reads it"
    return out


def custom_properties(owner, limit):
    out = {}
    for i, key in enumerate(k for k in owner.keys() if not k.startswith("_")):
        if i == limit:
            out["..."] = "more not shown"
            break
        out[clip(key)] = custom_value(pyrun.to_data(owner[key], describe), limit)
    return out


def scene_objects(scene):
    """The scene's objects in tree order: roots in scene order, then each one's children (B3)."""
    names = {o.name for o in scene.objects}
    out = []

    def visit(obj):
        out.append(obj)
        for child in obj.children:
            if child.name in names:
                visit(child)

    for obj in scene.objects:
        if obj.parent is None or obj.parent.name not in names:
            visit(obj)
    return out


def find_object(scene, name):
    """B3: the exact name, else a unique case-insensitive match; otherwise invalid_arguments with candidates."""
    exact = [o for o in scene.objects if o.name == name]
    if len(exact) == 1:
        return exact[0]
    if not exact:
        folded = name.casefold()
        loose = [o for o in scene.objects if o.name.casefold() == folded]
        if len(loose) == 1:
            return loose[0]
        if not loose:
            where = "" if name not in bpy.data.objects else " (it exists in the file, but not in this scene)"
            raise invalid(f"no object named {name!r} in scene {scene.name!r}{where}"
                          + instead(name, (o.name for o in scene.objects)))
        exact = loose
    listed = ", ".join(o.name + (f" (library {clip(o.library.filepath, MAX_PATH)})" if o.library else "")
                       for o in exact[:10])
    raise invalid(f"{len(exact)} objects match {name!r}: {listed}")


def find_material(name, required=True):
    """B10, B21: the material named `name`: exact, else a unique case-insensitive match; the file's own before a
    linked one. Without one None, or when it is `required` a refusal."""
    found = [m for m in bpy.data.materials if m.name == name]
    if not found:
        found = [m for m in bpy.data.materials if m.name.casefold() == name.casefold()]
    if len(found) > 1:
        found = [m for m in found if m.library is None] or found
    if len(found) > 1:
        raise invalid(f"{len(found)} materials match {name!r}: {', '.join(m.name for m in found[:10])}")
    if not found and required:
        raise invalid(f"no material named {name!r}" + instead(name, (m.name for m in bpy.data.materials)))
    return found[0] if found else None


def first_n(items, limit):
    items = list(items)
    return items[:limit], len(items)


def corners(obj):
    """World corners of the object's bounding box, an armature's the one of its posed, shown bones; [] when there is
    nothing to measure (Blender then gives -1 throughout)."""
    if obj.type not in GEOMETRY and obj.type != "ARMATURE" or all(x == -1.0 for c in obj.bound_box for x in c):
        return []
    return [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]


def measure(obj):
    """What a camera looks at for `obj` (B7, B10): world points, and how it was measured when not by its own geometry.
    A figure's armature carries its name and has no size of its own: the shown geometry on it counts, as evaluated."""
    if obj.type == "ARMATURE":
        parts = [o for o in obj.children_recursive if o.type in GEOMETRY and o.visible_get()]
        graph = bpy.context.evaluated_depsgraph_get()
        found = {o.name: corners(o.evaluated_get(graph)) for o in parts}
        named = [n for n, points in found.items() if points]
        if named:
            more = f" and {len(named) - MAX_NEAR} more" if len(named) > MAX_NEAR else ""
            return [p for n in named for p in found[n]], f"the geometry on it: {', '.join(named[:MAX_NEAR])}{more}"
    points = corners(obj)
    if points:
        return points, "its bones" if obj.type == "ARMATURE" else None
    return [obj.matrix_world.translation.copy()], "its origin: it has no size"


def bounding_box(obj):
    """The world box of an object with geometry; None when it has none (a mesh without vertices)."""
    cs = corners(obj)
    if not cs:
        return None
    return {"min": [num(min(c[i] for c in cs)) for i in range(3)],
            "max": [num(max(c[i] for c in cs)) for i in range(3)]}


# ---------------------------------------------------------------- tools

def get_app_info(call):
    listen = _listen()
    return reply({
        "app": "Blender", "app_version": bpy.app.version_string, "plugin_version": listen.VERSION,
        "pid": os.getpid(), "file": bpy.data.filepath or None, "needs_save": bpy.data.is_dirty,
        "background": bpy.app.background, "raw_script": listen.state["allow_python"], "mailbox": listen.root(),
    })


def get_scene_summary(call):
    limit = call.arguments.get("max_objects", 200)
    context = bpy.context
    scene, layer = context.scene, context.view_layer
    objects = scene_objects(scene)
    by_type = {}
    for obj in objects:
        by_type[obj.type] = by_type.get(obj.type, 0) + 1
    rows = []
    for obj in objects[:limit]:
        # the data's name only when it differs from the object's (B3)
        rows.append({"name": obj.name, "type": obj.type, "parent": obj.parent.name if obj.parent else None,
                     "collection": obj.users_collection[0].name if obj.users_collection else None,
                     "data": obj.data.name if obj.data is not None and obj.data.name != obj.name else None,
                     "visible": obj.visible_get(view_layer=layer), "selected": obj.select_get(view_layer=layer)})
    selected = [o.name for o in context.selected_objects] if hasattr(context, "selected_objects") else []
    render = scene.render
    active = layer.objects.active
    return reply({
        "file": bpy.data.filepath or None, "needs_save": bpy.data.is_dirty,
        "scene": {"name": scene.name, "frame": scene.frame_current, "frame_start": scene.frame_start,
                  "frame_end": scene.frame_end, "fps": num(render.fps / render.fps_base),
                  "render_engine": render.engine,
                  "resolution": [render.resolution_x, render.resolution_y, render.resolution_percentage],
                  "camera": scene.camera.name if scene.camera else None,
                  "unit_system": scene.unit_settings.system, "unit_scale": num(scene.unit_settings.scale_length)},
        "view_layer": layer.name, "mode": context.mode,
        "counts": {"objects": len(objects), "by_type": by_type,
                   "collections": len(scene.collection.children_recursive), "materials": len(bpy.data.materials)},
        "active_object": active.name if active else None, "selected": selected[:50],
        "selected_total": len(selected), "objects": rows, "truncated": len(rows) < len(objects),
    })


def _data_details(obj, limit):
    data = obj.data
    if obj.type == "MESH":
        keys = data.shape_keys.key_blocks if data.shape_keys else []
        shape_keys, shape_total = first_n((k.name for k in keys), limit)
        groups, groups_total = first_n((g.name for g in obj.vertex_groups), limit)
        return "mesh", {"vertices": len(data.vertices), "edges": len(data.edges), "faces": len(data.polygons),
                        "uv_maps": [u.name for u in data.uv_layers][:limit],
                        "color_attributes": [a.name for a in data.color_attributes][:limit],
                        "shape_keys": shape_keys, "shape_keys_total": shape_total,
                        "vertex_groups": groups, "vertex_groups_total": groups_total}
    if obj.type == "ARMATURE":
        bones, bones_total = first_n((b.name for b in data.bones), limit)
        return "armature", {"bones": bones, "bones_total": bones_total, "pose_position": data.pose_position,
                            "display_type": data.display_type}
    if obj.type == "CAMERA":
        dof = data.dof
        return "camera", {"type": data.type, "lens": num(data.lens), "lens_unit": data.lens_unit,
                          "sensor_width": num(data.sensor_width), "sensor_fit": data.sensor_fit,
                          "ortho_scale": num(data.ortho_scale), "clip_start": num(data.clip_start),
                          "clip_end": num(data.clip_end), "use_dof": dof.use_dof,
                          "focus_distance": num(dof.focus_distance),
                          "focus_object": dof.focus_object.name if dof.focus_object else None}
    if obj.type == "LIGHT":
        out = {"type": data.type, "energy": num(data.energy), "color": vec(data.color),
               "shadow_soft_size": num(data.shadow_soft_size)}
        if data.type == "SPOT":
            out["spot_size"] = num(data.spot_size)
        return "light", out
    if obj.type in ("CURVE", "SURFACE"):
        return "curve", {"splines": len(data.splines), "dimensions": data.dimensions,
                         "bevel_depth": num(data.bevel_depth), "extrude": num(data.extrude)}
    if obj.type == "FONT":
        return "text", {"body": clip(data.body), "size": num(data.size), "extrude": num(data.extrude)}
    if obj.type == "EMPTY":
        return "empty", {"display_type": obj.empty_display_type, "display_size": num(obj.empty_display_size)}
    return None, None


def get_object_details(call):
    limit = call.arguments.get("max_items", 50)
    context = bpy.context
    scene, layer = context.scene, context.view_layer
    obj = find_object(scene, call.arguments["object"])
    from . import anim, sliders  # they import this module
    if call.arguments.get("sliders") is not None:  # B23
        return reply(sliders.search(obj, call.arguments["sliders"], limit))
    in_scene = {o.name for o in scene.objects}
    children, children_total = first_n((c.name for c in obj.children if c.name in in_scene), limit)
    transform = {"location": vec(obj.location), "rotation_mode": obj.rotation_mode}
    if obj.rotation_mode == "QUATERNION":
        transform["rotation_quaternion"] = vec(obj.rotation_quaternion)
    elif obj.rotation_mode == "AXIS_ANGLE":
        transform["rotation_axis_angle"] = vec(obj.rotation_axis_angle)
    else:
        transform["rotation_euler"] = vec(obj.rotation_euler)
    transform.update(scale=vec(obj.scale), dimensions=vec(obj.dimensions))
    world: dict = {"location": vec(obj.matrix_world.translation)}
    if obj.type in GEOMETRY:
        world["bounding_box"] = bounding_box(obj)
    modifiers, modifiers_total = first_n(({"name": m.name, "type": m.type, "show_viewport": m.show_viewport,
                                           "show_render": m.show_render} for m in obj.modifiers), limit)
    constraints, constraints_total = first_n(({"name": c.name, "type": c.type, "enabled": not c.mute}
                                              for c in obj.constraints), limit)
    materials, materials_total = first_n((s.material.name if s.material else None for s in obj.material_slots), limit)
    rig = sliders.rig_of(obj)
    out = {
        "name": obj.name, "type": obj.type, "data": obj.data.name if obj.data is not None else None,
        "library": clip(obj.library.filepath, MAX_PATH) if obj.library else None,
        "parent": obj.parent.name if obj.parent else None, "parent_type": obj.parent_type if obj.parent else None,
        "parent_bone": obj.parent_bone or None, "children": children, "children_total": children_total,
        "collections": [c.name for c in obj.users_collection][:limit],
        "visible": obj.visible_get(view_layer=layer), "hide": obj.hide_get(view_layer=layer),
        "hide_viewport": obj.hide_viewport, "hide_render": obj.hide_render,
        "selected": obj.select_get(view_layer=layer), "active": layer.objects.active == obj,
        "transform": transform, "world": world,
        "modifiers": modifiers, "modifiers_total": modifiers_total,
        "constraints": constraints, "constraints_total": constraints_total,
        "materials": materials, "materials_total": materials_total,
        "custom_properties": custom_properties(obj, limit),
        "animation": anim.summary(obj, limit),  # bones' keys are the object's
        "sliders_total": len(sliders.of_rig(rig)) if rig is not None else None,
    }
    key, details = _data_details(obj, limit)
    if key:
        data_anim = anim.summary(obj.data, limit)  # a light's power, a camera's lens...
        if data_anim:
            details["animation"] = data_anim
        shape_keys = getattr(obj.data, "shape_keys", None)
        keyed = anim.summary(shape_keys, limit) if shape_keys is not None else None
        if keyed:
            details["shape_keys_animation"] = keyed
        out[key] = details
    return reply(out)


def _looks_black(buffer):
    """25 samples on a grid, each at most 8 in every colour channel: a failed capture (B4)."""
    height, width, channels = buffer.shape
    for i in range(5):
        for j in range(5):
            y, x = int((i + 0.5) * height / 5), int((j + 0.5) * width / 5)
            if any(buffer[y, x, c] > 8 for c in range(min(channels, 3))):
                return False
    return True


def write_preview(source, target, max_size, fmt="jpeg", refuse_black=False):
    """Scale the picture at `source` so its longer side is at most `max_size` and save it at `target` as JPEG
    quality 85 or PNG, with imbuf (no data-block is made). Returns (original size, new size)."""
    picture = imbuf.load(source)
    try:
        if picture.buffer_type != "BYTE":
            picture.convert_buffer_type("BYTE")
        captured = list(picture.size)
        if refuse_black:
            with picture.with_buffer() as buffer:
                black = _looks_black(buffer)
            if black:
                raise ToolError("failed", f"the viewport image is all black ({captured[0]}x{captured[1]}): "
                                          "Blender's window may be minimized; try again with it shown")
        longest = max(captured)
        if longest > max_size:
            k = max_size / longest
            picture.resize((max(1, round(captured[0] * k)), max(1, round(captured[1] * k))), method="BILINEAR")
        picture.file_type = "PNG" if fmt == "png" else "JPEG"
        if fmt != "png":
            picture.quality = 85
        imbuf.write(picture, filepath=target)
        return captured, list(picture.size)
    finally:
        picture.free()


def capture_viewport(call):
    max_size = call.arguments.get("max_size", 1024)
    fmt = call.arguments.get("format", "jpeg")
    background = bpy.app.background
    found = view3d()
    if found is None:
        raise ToolError("failed", "there is no 3D viewport to capture")
    window, area, region = found
    folder = call.results_dir()
    raw, notes = os.path.join(folder, "capture.png"), []
    if background:
        from . import offscreen  # gpu and numpy: needed here only
        notes = offscreen.draw(area, region, max_size, raw)
    else:
        with bpy.context.temp_override(window=window, area=area, region=region):
            result = bpy.ops.screen.screenshot_area(filepath=raw, check_existing=False)
        if "FINISHED" not in result:
            raise ToolError("failed", f"the screenshot did not finish: {sorted(result)}")
    # the operator writes the scene's output format and fixes the extension to match it
    written = [n for n in os.listdir(folder) if n.startswith("capture.")]
    if not written:
        raise ToolError("failed", "the screenshot wrote no file")
    raw = os.path.join(folder, written[0])
    name = "viewport.png" if fmt == "png" else "viewport.jpg"
    try:
        captured, size = write_preview(raw, os.path.join(folder, name), max_size, fmt, refuse_black=not background)
    finally:
        with contextlib.suppress(OSError):
            os.remove(raw)
    space = area.spaces.active
    view = space.region_3d.view_perspective if space.region_3d else None
    info = {"width": size[0], "height": size[1], "captured": captured, "format": fmt,
            "view": view, "camera": bpy.context.scene.camera.name if view == "CAMERA" and bpy.context.scene.camera
            else None, "shading": space.shading.type}
    if background:
        info["background"] = True
    if notes:
        info["notes"] = notes
    return [image(name, "image/png" if fmt == "png" else "image/jpeg"), *reply(info)]


def run_blender_python(call):
    listen = _listen()
    if not listen.state["allow_python"]:
        raise ToolError("disabled", "Running Python is off. The user can turn it on in Blender: 3D View sidebar > "
                                    "Ropeway > Allow AI Python (This Session).")
    namespace = {"__name__": "__dbmcp__", "bpy": bpy, "C": bpy.context, "D": bpy.data}
    dirty = []  # B5: per file the code loads, whether the file open before had unsaved changes

    @bpy.app.handlers.persistent  # kept when a file loads, in case the code loads more than one
    def loading(*_args):
        dirty.append(bool(bpy.data.is_dirty))

    bpy.app.handlers.load_pre.append(loading)
    try:
        try:
            value, printed = pyrun.run(call.arguments["code"], namespace, describe)
        finally:
            with contextlib.suppress(ValueError):
                bpy.app.handlers.load_pre.remove(loading)
            push_undo(UNDO_NAME)
    except pyrun.CodeError as e:
        notes = pyrun.load_notes(dirty, bpy.data.filepath, listen.is_listening())
        raise ToolError("failed", e.text() + "".join("\n" + n for n in notes)) from None
    out = '{"value":' + value
    if printed:
        out += ',"printed":' + json.dumps(printed, ensure_ascii=False)
    notes = pyrun.load_notes(dirty, bpy.data.filepath, listen.is_listening())
    if notes:
        out += ',"notes":' + json.dumps(notes, ensure_ascii=False)
    return [text(out + "}")]


def push_undo(message):
    """B5, B6: what a tool did becomes one undo step. Needs a window (none in background mode, which has no undo
    history); the code may have changed the context, so a failure here is only reported."""
    if bpy.app.background or not len(bpy.context.window_manager.windows):
        return
    try:
        with bpy.context.temp_override(**override()):
            bpy.ops.ed.undo_push(message=message)
    except Exception as e:
        _listen().note(f"could not push the undo step: {type(e).__name__}: {e}")


def handlers():
    from . import anim, check, edit, files, modifiers, render, shader, transfer, world  # they import this module
    return {"get_app_info": get_app_info, "get_scene_summary": in_context(get_scene_summary),
            "get_object_details": in_context(get_object_details), "capture_viewport": capture_viewport,
            "run_blender_python": in_context(run_blender_python),
            "create_object": in_context(edit.create_object), "set_properties": in_context(edit.set_properties),
            "set_keyframes": in_context(anim.set_keyframes),
            "set_modifiers": in_context(modifiers.set_modifiers),
            "rename_items": in_context(edit.rename_items), "set_material": in_context(edit.set_material),
            "edit_shader": in_context(shader.edit_shader),
            "frame_camera": in_context(edit.frame_camera), "render_image": render.render_image,
            "check_scene": in_context(check.check_scene),
            "import_daz_package": in_context(transfer.import_daz_package),
            "export_to_daz": in_context(transfer.export_to_daz),
            "apply_motion": in_context(transfer.apply_motion),
            "set_world": in_context(world.set_world), "export_file": in_context(files.export_file),
            "save_file": in_context(files.save_file), "delete_objects": in_context(files.delete_objects),
            "_package_not_loaded": transfer.package_not_loaded}  # the server's own request (S18)
