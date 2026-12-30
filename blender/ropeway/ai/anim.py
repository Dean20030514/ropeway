# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""set_keyframes (spec/SERVER.md rule B19) and the animation get_object_details reports (B3), run by listen.py on
Blender's main thread inside the context override of B2; transfer.apply_motion (B22) keeps and puts back key points with
points_of and put_points.

Keys go in with keyframe_insert on the property's own struct, which makes the action, its slot and the F-curve when
there are none (measured 2026-12-07 in Blender 5.3.0: an object's location, a pose bone's rotation_quaternion and
rotation_euler, a shape key's value on the Key's own action, slot "KEKey"). Everything is checked before anything
changes; when a step fails part-way what was done is taken back (keys, curves, a new action or what was added to one,
values, the timeline), so a failed call leaves the file as it was and pushes no undo step (B6). For that a curve whose
last key goes stays until every step has worked, since one made anew has none of its group, colour, extrapolation and
modifiers; and the frame is set last, since that evaluates every animation of the scene.
"""

import bpy

from . import ToolError, edit, sliders, tools, values
from ..dbb_format import calls
from ..rigify_rig import channelbag

num, find_object, invalid = tools.num, tools.find_object, tools.invalid
INTERPOLATIONS = {"bezier": "BEZIER", "linear": "LINEAR", "constant": "CONSTANT"}  # = the enum in spec/tools-blender.json
MAX_KEYS = 1000  # keys in one call, = spec/tools-blender.json
MAX_FRAME = 1048574  # Blender's last frame
MODES = ("OBJECT", "POSE")  # Edit and Sculpt Mode keep their data apart, with undo steps of their own (B6)
FRAME_TOLERANCE = 1e-3
# a key point's fields, in the order they are put back (the handle types before the handles they would move)
POINT_FIELDS = ("co", "handle_left_type", "handle_right_type", "handle_left", "handle_right", "interpolation",
                "easing", "back", "amplitude", "period", "type", "select_control_point", "select_left_handle",
                "select_right_handle")
VECTORS = ("co", "handle_left", "handle_right")


def find_curve(idb, path, index):
    bag = channelbag(idb)
    return bag.fcurves.find(path, index=index) if bag is not None else None


def points_of(fc):
    """A curve's key points, each field of POINT_FIELDS as it is."""
    return [{f: tuple(getattr(kp, f)) if f in VECTORS else getattr(kp, f) for f in POINT_FIELDS}
            for kp in fc.keyframe_points]


def put_points(fc, points):
    """A curve's key points put back as points_of kept them."""
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(points))
    for kp, saved in zip(fc.keyframe_points, points):
        for f in POINT_FIELDS:
            setattr(kp, f, saved[f])
    fc.update()


def curve_rows(curves):
    frames = [kp.co[0] for fc in curves for kp in fc.keyframe_points]
    return len(frames), [num(min(frames)), num(max(frames))] if frames else None


def summary(idb, limit):
    """get_object_details' animation of one data-block (B3): its action, drivers and F-curves; None without any."""
    ad = getattr(idb, "animation_data", None)
    if ad is None:
        return None
    out = {"action": ad.action.name if ad.action else None, "drivers": len(ad.drivers)}
    bag = channelbag(idb)
    if bag is not None:
        curves = list(bag.fcurves)
        out["keys"], out["frames"] = curve_rows(curves)
        out["curves"] = [{"path": fc.data_path, "index": fc.array_index, "keys": len(fc.keyframe_points)}
                         for fc in curves[:limit]]
        out["curves_total"] = len(curves)
    return out


def keyable(idb):
    edit.editable(idb, f"{type(idb).__name__} {getattr(idb, 'name', '')!r}")
    action = idb.animation_data.action if getattr(idb, "animation_data", None) else None
    edit.editable(action, f"action {action.name!r}" if action else "")


def resolve(where, owner, path):
    """(struct, name, index, prop, length) of a property path as set_properties resolves it (B8), when it can be
    keyed."""
    if isinstance(owner, bpy.types.Object) and path in ("parent", "hide"):
        raise invalid(f"{where}: {path} cannot be keyed (hide_viewport and hide_render can)")
    slider = sliders.resolve(where, owner, path)
    if slider:  # B23
        keyable(slider.rig)
        return slider.rig, slider.path, None, slider, 0
    head, name, index = edit.split_path(owner, path)
    struct = edit.struct_at(where, owner, head)
    prop = values.find_property(where, struct, name, sliders.hint(struct, path))
    if not prop.is_animatable:
        raise invalid(f"{where}: {name!r} cannot be animated")
    keyable(struct.id_data)
    length = values.length(struct, prop)
    if index is not None and (not length or index >= length):
        raise invalid(f"{where}: {name!r} " + (f"has {length} items" if length else "is not an array"))
    return struct, name, index, prop, length


def is_frame(f):
    """A whole frame from 0 to Blender's last."""
    return not isinstance(f, bool) and isinstance(f, int) and 0 <= f <= MAX_FRAME


def frame_list(where, frames):
    for i, f in enumerate(frames):
        if not is_frame(f):
            raise invalid(f"{where}.frames[{i}] must be a whole frame from 0 to {MAX_FRAME}")
    if len(set(frames)) != len(frames):
        raise invalid(f"{where}: frame {next(f for f in frames if frames.count(f) > 1)} is given twice")
    return frames


def frame_pair(where, value):
    if not isinstance(value, list) or len(value) != 2 or not all(is_frame(f) for f in value) or value[0] > value[1]:
        raise invalid(f"{where} takes [first, last]: whole frames, first not after last")
    return value


class Item:
    """One checked item of keys: a property, the frames to clear, and the values to key at frames."""

    def __init__(self, where, owner, item):
        self.where, self.owner, self.path = where, owner, item["path"]
        self.struct, self.name, self.index, self.prop, self.length = resolve(where, owner, self.path)
        self.idb = self.struct.id_data
        self.slider = self.prop if isinstance(self.prop, sliders.Slider) else None
        if self.slider:
            self.owner, self.fpath = self.struct, self.name
        else:
            self.fpath = self.struct.path_from_id(self.name)  # the F-curve's path, relative to its data-block
        self.indexes = [self.index] if self.index is not None else list(range(self.length)) if self.length else [0]
        frames, asked = item.get("frames", []), item.get("values", [])
        if len(frames) != len(asked):
            raise invalid(f"{where}: frames and values must be lists of the same length")
        if not frames and item.get("remove") is None:
            raise invalid(f"{where}: give frames and values, remove, or both")
        self.frames = frame_list(where, frames)
        self.remove = frame_pair(f"{where}.remove", item["remove"]) if item.get("remove") is not None else None
        self.note = None
        if frames and not self.slider:  # keys that show nowhere can still be removed
            self.note = values.check_effect(where, self.struct, self.name, self.indexes)
        # each value as set_properties checks it (B8): type, array length, read-only
        self.changes = [edit.Change(f"{where}.values[{i}]", owner, self.path, v, self.slider, keying=True)
                        for i, v in enumerate(asked)]
        self.values = asked

    def curves(self):
        return [fc for fc in (find_curve(self.idb, self.fpath, i) for i in self.indexes) if fc is not None]

    def value_at(self, frame):
        """The value the property has at `frame`: its curves' where they give one, else what it holds now (a curve
        without keys leaves it alone, but evaluates to 0)."""
        current = self.slider.get() if self.slider else getattr(self.struct, self.name)
        out = []
        for i in self.indexes:
            fc = find_curve(self.idb, self.fpath, i)
            v = fc.evaluate(frame) if fc is not None and not fc.is_empty else current[i] if self.length else current
            out.append(bool(round(v)) if self.prop.type == "BOOLEAN" else num(v) if self.prop.type == "FLOAT"
                       else int(round(v)) if not isinstance(v, str) else v)
        return out if self.index is None and self.length else out[0]


def parts(action):
    """What a key can add to an action besides F-curves: its slots, layers, strips and channelbags, each with the
    collection that has it, and after the one it is in."""
    for slot in action.slots:
        yield action.slots, slot
    for layer in action.layers:
        yield action.layers, layer
        for strip in layer.strips:
            yield layer.strips, strip
            for bag in strip.channelbags:
                yield strip.channelbags, bag


def evaluated(items):
    """The data-blocks whose animation Blender evaluates again after a key of `items`, by pointer: their own, and the
    other users of an action they share."""
    out = {item.idb.as_pointer(): item.idb for item in items}
    for idb in list(out.values()):
        action = idb.animation_data.action if idb.animation_data else None
        if action is not None and action.users > 1:
            for user in bpy.data.user_map(subset=[action])[action]:
                for block in (user, getattr(user, "node_tree", None)):  # a material's own nodes are not listed
                    if block is not None:
                        out.setdefault(block.as_pointer(), block)
    return out


def animated_values(blocks):
    """What animation sets on data-blocks (as `evaluated` gives them), as it is now: {(pointer, path): value}, an array
    whole."""
    out = {}
    for pointer, idb in blocks.items():
        for path in {fc.data_path for _words, bag in values.animations(idb) for fc in bag.fcurves}:
            try:
                out[pointer, path] = values.copied(idb.path_resolve(path))
            except (ValueError, IndexError, TypeError):  # the curve of something that is no more
                continue
    return out


def put_value(idb, path, value):
    """Set the property an F-curve's path names."""
    custom = next((m for m in edit.KEY.finditer(path) if m.end() == len(path)), None)
    head, name = (path[:custom.start()], calls.own_property(custom[0])) if custom else path.rpartition(".")[::2]
    struct = idb.path_resolve(head) if head else idb
    if custom:
        struct[name] = value
    else:
        setattr(struct, name, value)


class Undo:
    """What set_keyframes changes, kept before it changes it, to take back when a step fails (B6)."""

    def __init__(self, scene, items):
        render = scene.render
        self.scene = scene
        self.timeline = (render.fps, render.fps_base, scene.frame_start, scene.frame_end, scene.frame_current)
        self.ids, self.curves, self.changes, self.turned = {}, {}, [], {}
        for item in items:
            self.keep(item)
        self.blocks = evaluated(items)  # taking the keys back evaluates them: what was not keyed would be lost
        self.values = animated_values(self.blocks)
        for pointer, path in self.values:
            head, _, name = path.rpartition(".")
            if name == "rotation_mode":  # putting that back changes the rotations
                idb = self.blocks[pointer]
                self.keep_rotations(idb.path_resolve(head) if head else idb, name)

    def keep(self, item):
        ptr = item.idb.as_pointer()
        if ptr not in self.ids:
            ad = item.idb.animation_data
            action = ad.action if ad else None
            self.ids[ptr] = (item.idb, ad is not None, action, ad.action_slot if ad else None,
                             {part.as_pointer() for _place, part in parts(action)} if action else set())
        for i in item.indexes:
            key = (ptr, item.fpath, i)
            if key not in self.curves:
                fc = find_curve(item.idb, item.fpath, i)
                self.curves[key] = None if fc is None else points_of(fc)
        self.keep_rotations(item.struct, item.name)

    def keep_rotations(self, struct, name):
        if values.turns(struct, name):
            self.turned.setdefault(struct.as_pointer(), (struct, values.rotations(struct)))

    def restore(self):
        for change in reversed(self.changes):
            change.restore()
        for (ptr, path, index), points in self.curves.items():
            idb = self.ids[ptr][0]
            fc = find_curve(idb, path, index)
            if fc is None:
                continue
            if points is None:
                channelbag(idb).fcurves.remove(fc)
                continue
            put_points(fc, points)
        for idb, had_data, action, slot, had_parts in self.ids.values():
            ad = idb.animation_data
            if ad is not None and ad.action is not None and ad.action != action:
                made = ad.action
                ad.action = action
                if made.users == 0:
                    bpy.data.actions.remove(made)
            if action is not None:
                if ad.action_slot != slot:
                    ad.action_slot = slot
                for place, part in reversed(list(parts(action))):
                    if part.as_pointer() not in had_parts:
                        place.remove(part)
            if not had_data and idb.animation_data is not None:
                idb.animation_data_clear()
        render = self.scene.render
        render.fps, render.fps_base = self.timeline[0], self.timeline[1]
        set_range(self.scene, self.timeline[2], self.timeline[3])
        if self.scene.frame_current != self.timeline[4]:
            self.scene.frame_set(self.timeline[4])
        bpy.context.view_layer.update()
        self.put_values()

    def put_values(self):
        """What that evaluation wrote over: the values the user had changed and not keyed."""
        now, touched = animated_values(self.blocks), {}
        for (pointer, path), value in self.values.items():
            if now.get((pointer, path), value) != value:
                put_value(self.blocks[pointer], path, value)
                touched[pointer] = self.blocks[pointer]
        for struct, kept in self.turned.values():
            if values.rotations(struct) != kept:
                values.put_rotations(struct, kept)
                touched[struct.id_data.as_pointer()] = struct.id_data
        for idb in touched.values():
            idb.update_tag()  # to be shown; its animation is not evaluated for that


def set_range(scene, first, last):
    """Blender pushes frame_end up to a new frame_start beyond it: set them in an order that pushes nothing."""
    if first > scene.frame_end:
        scene.frame_end, scene.frame_start = last, first
    else:
        scene.frame_start, scene.frame_end = first, last


def timeline_now(scene):
    render = scene.render
    return {"fps": num(render.fps / render.fps_base), "range": [scene.frame_start, scene.frame_end],
            "frame": scene.frame_current}


def plan_timeline(t):
    fps = t.get("fps")
    if fps is not None and (isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 240):
        raise invalid("timeline.fps must be a whole number from 1 to 240")
    if t.get("range") is not None:
        frame_pair("timeline.range", t["range"])
    frame = t.get("frame")
    if frame is not None and not is_frame(frame):
        raise invalid(f"timeline.frame must be a whole frame from 0 to {MAX_FRAME}")
    return t


def apply_timeline(scene, t):
    """The frame rate and the range; the frame is set last."""
    if t.get("fps") is not None:
        scene.render.fps, scene.render.fps_base = t["fps"], 1.0
    if t.get("range") is not None:
        set_range(scene, *t["range"])


def remove_keys(item):
    """The keys in the frames to clear; curves left without any stay for now (drop_emptied)."""
    first, last = item.remove
    removed = 0
    for fc in item.curves():
        points = fc.keyframe_points
        for i in reversed(range(len(points))):  # from the end: removing a point moves the ones after it
            if first - FRAME_TOLERANCE <= points[i].co[0] <= last + FRAME_TOLERANCE:
                points.remove(points[i])
                removed += 1
    return removed


def drop_emptied(item):
    for fc in item.curves():
        if not len(fc.keyframe_points):
            channelbag(item.idb).fcurves.remove(fc)


def insert_keys(item, interpolation):
    rows = []
    for frame, value, change in zip(item.frames, item.values, item.changes):
        before = item.value_at(frame)
        try:
            change.apply()  # Blender applies the property's limits; the key holds what the property got
        except (TypeError, ValueError, AttributeError) as e:
            raise invalid(f"{change.where} ({item.path}): {e}") from None
        if not item.struct.keyframe_insert(item.name, index=-1 if item.index is None else item.index, frame=frame):
            raise ToolError("failed", f"{item.where}: Blender made no key for {item.path} at frame {frame}")
        if interpolation:
            for fc in item.curves():
                for kp in fc.keyframe_points:
                    if abs(kp.co[0] - frame) <= FRAME_TOLERANCE:
                        kp.interpolation = interpolation
        row = {"frame": frame, "before": before, "after": item.value_at(frame)}
        if edit.clamped(item.prop, value, row["after"]):
            row["requested"] = value
        turned = edit.after_degrees(item.prop, row["after"])
        if turned is not None:
            row["after_degrees"] = turned
        rows.append(row)
    for fc in item.curves():
        fc.update()  # sorted, handles recalculated after the interpolation changed
    return rows


def set_keyframes(call):
    mode = bpy.context.mode
    if mode not in MODES:
        raise ToolError("failed", f"Blender is in mode {mode}: set_keyframes needs Object or Pose Mode (the user can "
                                  "leave Edit Mode with Tab)")
    args = call.arguments
    scene = bpy.context.scene
    raw = args.get("keys", [])
    timeline = plan_timeline(args["timeline"]) if args.get("timeline") else None
    if not raw and not timeline:
        raise invalid("nothing to do: give keys, timeline, or both")
    interpolation = INTERPOLATIONS[args["interpolation"]] if args.get("interpolation") else None
    items, seen = [], {}
    for i, it in enumerate(raw):
        where = f"keys[{i}]"
        owner = find_object(scene, it["object"]) if it.get("object") is not None else scene
        item = Item(where, owner, it)
        for index in item.indexes:
            key = (item.idb.as_pointer(), item.fpath, index)
            if key in seen:
                raise invalid(f"{where}: the same property as {seen[key]}")
            seen[key] = where
        items.append(item)
    total = sum(len(item.frames) for item in items)
    if total > MAX_KEYS:
        raise invalid(f"{total} keys in one call: at most {MAX_KEYS}")
    undo = Undo(scene, items)
    before = timeline_now(scene)
    frame = before["frame"] if timeline is None or timeline.get("frame") is None else timeline["frame"]
    out: dict = {"keys": []}
    try:
        if timeline:
            apply_timeline(scene, timeline)
        for item in items:
            row = {"object": item.owner.name if isinstance(item.owner, bpy.types.Object) else None,
                   "path": item.path, "unit": item.prop.unit}
            if item.slider:
                del row["unit"]
                row["label"] = item.slider.label
                note = sliders.notes(item.slider, item.values, False)
                if note:
                    row["note"] = note
            elif item.note:
                row["note"] = item.note
            if item.remove:
                row["removed"] = remove_keys(item)
            if item.frames:
                undo.changes.extend(item.changes)
                row["keyed"] = insert_keys(item, interpolation)
            row["keys"], frames = curve_rows(item.curves())
            if frames:
                row["frames"] = frames
            action = item.idb.animation_data.action if item.idb.animation_data else None
            if action is not None and action.users > 1:
                row["shared"] = f"action {action.name!r} has {action.users} users: they all change"
            out["keys"].append(row)
        for item in items:  # nothing can fail any more
            if item.remove:
                drop_emptied(item)
        if frame != before["frame"] or any(item.remove or any(f != frame for f in item.frames) for item in items):
            scene.frame_set(frame)  # what the scene shows follows the keys
            out["notes"] = [f"frame {frame} was set again to show the keys: what was changed but not keyed on anything "
                            "animated went back to its animation"]
        else:  # the keys are at the frame shown, whose values the properties already have
            had = animated_values(undo.blocks)
            bpy.context.view_layer.update()  # evaluates the action of each data-block that got a key
            now = animated_values(undo.blocks)
            if any(now.get(k, v) != v for k, v in had.items()):
                out["notes"] = ["what was changed but not keyed on an object that got keys went back to its animation"]
    except Exception:
        undo.restore()
        raise
    if timeline:
        out["timeline"] = {"before": before, "after": timeline_now(scene)}
    return edit.done("set_keyframes", out)
