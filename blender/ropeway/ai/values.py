# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The values of Blender's RNA properties for the tools that change them (spec/SERVER.md rules B8 and B19 to B21): as
JSON data, checked, set, and what would keep a value from taking effect. Blender itself takes a rotation its mode does
not use, and a value a driver or an animation writes over, without a word."""

import bpy
from bpy_extras import anim_utils

from . import tools
from ..rigify_rig import channelbag

num, clip, invalid = tools.num, tools.clip, tools.invalid

VALUE_TYPES = ("BOOLEAN", "INT", "FLOAT", "ENUM", "STRING")
PATH_SUBTYPES = ("FILE_PATH", "DIR_PATH", "FILE_NAME", "BYTE_STRING", "PASSWORD")
ROTATIONS = {"rotation_euler": "[x, y, z] in radians", "rotation_quaternion": "[w, x, y, z]",
             "rotation_axis_angle": "[angle, x, y, z]"}
SHOWN_ROTATION = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}  # else rotation_euler
OBJECT_PARENTS = ("OBJECT", "ARMATURE", "LATTICE")  # the kinds of parent that carry an object by their own place alone
MAX_READ = 5  # what a driver reads, at most, in a refusal


# ---------------------------------------------------------------- as data

def plain(value, exact=False):
    """A property's value as JSON data: data-blocks by name, sets of flags sorted, arrays as lists, numbers rounded
    and text cut as B3 does (not when `exact`, for fingerprints)."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if exact else num(value)
    if isinstance(value, str):
        return value if exact else clip(value)
    if isinstance(value, bpy.types.ID):
        return value.name
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, bpy.types.bpy_struct):
        return None  # settings of their own (a texture mapping): not shown
    try:
        return [plain(x, exact) for x in value]
    except TypeError:
        return clip(str(value))


def raw(struct, name):
    """A property's value as it can be set back: arrays and sets copied."""
    return copied(getattr(struct, name))


def copied(value):
    if isinstance(value, (set, frozenset)):
        return set(value)
    if value is None or isinstance(value, (bool, int, float, str, bpy.types.ID)):
        return value
    return list(value)


# ---------------------------------------------------------------- checked and set

def find_property(where, struct, name, hint=""):
    """The RNA property `name` of `struct`; `hint` ends the refusal of one it does not have."""
    prop = struct.bl_rna.properties.get(name) if isinstance(name, str) else None
    if prop is None or name == "rna_type":
        known = [p.identifier for p in struct.bl_rna.properties if p.identifier != "rna_type"]
        raise invalid(f"{where}: {type(struct).__name__} has no property {name!r}{tools.instead(name, known)}{hint}")
    return prop


def settable(where, struct, name, hint="", rename="the name is how changes find it: not set here"):
    """find_property, when it may be set: not the name (`rename` says what to do), not read-only or deprecated."""
    prop = find_property(where, struct, name, hint)
    if name == "name":
        raise invalid(f"{where}: {rename}")
    if prop.is_readonly or struct.is_property_readonly(name) or getattr(prop, "is_deprecated", False):
        raise invalid(f"{where}: {name!r} is read-only")
    return prop


def length(struct, prop):
    """How many items an array property has; 0 for one that is no array."""
    return len(getattr(struct, prop.identifier)) if getattr(prop, "is_array", False) else 0


def check_value(where, struct, prop, value, index=None, b8=False):
    """`value` for `prop` of `struct` (or for its item `index`), checked: booleans, numbers within the hard limits,
    enum identifiers (a list of them for a set of flags; Blender checks the identifiers when it is set), strings that
    are not paths, and arrays of these. With `b8`, as rule B8 has it for set_properties: no strings and no sets of
    flags, and a number past the limits is let through (Blender applies them, which the result says). Returns what to
    assign."""
    name, kind = prop.identifier, prop.type
    kinds = tuple(k for k in VALUE_TYPES if k != "STRING" or not b8)
    if kind not in kinds:
        raise invalid(f"{where}: {name!r} is a {kind.lower()} property: only {', '.join(kinds).lower()} properties "
                      "and arrays of them are set here")
    if kind == "STRING" and prop.subtype in PATH_SUBTYPES:
        raise invalid(f"{where}: {name!r} is a path: not set here")
    if kind == "ENUM" and prop.is_enum_flag:
        if b8:
            raise invalid(f"{where}: {name!r} is a set of flags: not set here")
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise invalid(f"{where}: {name!r} is a set of flags: give a list of identifiers")
        return set(value)
    items = length(struct, prop)
    if items and any(hasattr(x, "__len__") for x in getattr(struct, name)):
        raise invalid(f"{where}: {name!r} is a matrix: not set here")
    if index is not None:
        if not items:
            raise invalid(f"{where}: {name!r} is not an array")
        if index >= items:
            raise invalid(f"{where}: {name!r} has {items} items: index {index} is out of range")
        return _scalar(where, prop, value, b8)
    if not items:
        return _scalar(where, prop, value, b8)
    if not isinstance(value, list) or len(value) != items:
        raise invalid(f"{where}: {name!r} takes a list of {items} values"
                      + (f" (or set one item as {name}[i])" if b8 else ""))
    return [_scalar(where, prop, v, b8) for v in value]


def _scalar(where, prop, v, b8):
    name, kind = prop.identifier, prop.type
    if kind == "BOOLEAN":
        if not isinstance(v, bool):
            raise invalid(f"{where}: {name!r} takes true or false")
    elif kind in ("INT", "FLOAT"):
        whole = kind == "INT"
        if isinstance(v, bool) or not isinstance(v, int if whole else (int, float)):
            raise invalid(f"{where}: {name!r} takes {'a whole number' if whole else 'a number'}")
        if not b8 and not prop.hard_min <= v <= prop.hard_max:
            low, high = (prop.hard_min, prop.hard_max) if whole else (num(prop.hard_min), num(prop.hard_max))
            raise invalid(f"{where}: {name!r} must be from {low} to {high}")
    elif not isinstance(v, str):
        raise invalid(f"{where}: {name!r} takes {'an identifier' if kind == 'ENUM' else 'a string'}")
    elif kind == "STRING" and prop.length_max and len(v.encode("utf-8")) >= prop.length_max:
        raise invalid(f"{where}: {name!r} takes at most {prop.length_max - 1} bytes")
    return v


def assign(where, struct, name, value):
    """Set the property; what Blender refuses is invalid_arguments with Blender's message."""
    try:
        setattr(struct, name, value)
    except (TypeError, ValueError, AttributeError, RuntimeError) as e:
        raise invalid(f"{where}: {e}") from None
    if isinstance(value, bpy.types.ID) and getattr(struct, name) != value:
        raise invalid(f"{where}: Blender did not take {value.name!r} for {name!r} (another kind of object?)")


# ---------------------------------------------------------------- what keeps a value from taking effect (B8, B19)

def path_of(struct, name):
    """The property's path from its data-block, as F-curves and drivers name it; None for a struct Blender makes no
    paths to, which nothing can animate."""
    try:
        return struct.path_from_id(name)
    except ValueError:
        return None


def _plays(curve):
    return not curve.mute and not getattr(curve.group, "mute", False)


def _reads(driver):
    """What a driver reads, as words: its targets, at most MAX_READ."""
    found = [f"{t.id.name!r} {t.data_path or t.bone_target}".rstrip() for v in driver.variables for t in v.targets
             if t.id is not None]
    return ", ".join(dict.fromkeys(found[:MAX_READ]))


def _items(struct, name):
    return range(length(struct, struct.bl_rna.properties.get(name)) or 1)


def _drivers(struct, name, indexes):
    """The drivers of the property's items `indexes` that the user did not mute, each with its item and whether it works:
    one that failed sets nothing."""
    path, ad = path_of(struct, name), getattr(struct.id_data, "animation_data", None)
    if path is None or ad is None:
        return
    for i in indexes:
        found = ad.drivers.find(path, index=i)  # item 0 when no index is given
        if found is not None and not found.mute:
            yield i, found.driver, found.is_valid and found.driver.is_valid


def check_effect(where, struct, name, indexes, mode=None):
    """Refuses a value (for the items `indexes`) that would show nowhere, and names what to change instead: a rotation
    that the object's or bone's rotation mode does not use (`mode`: the one it will have by then), a property a driver
    sets. A driver the user muted sets nothing, and neither does one that failed (its group's mute does not count for
    Blender); of a failed one the note that is returned tells, since loading the file has it tried again."""
    delta, rotation = name.startswith("delta_"), name.removeprefix("delta_")
    mode = mode or getattr(struct, "rotation_mode", None)
    if rotation in ROTATIONS and mode is not None:
        used = shown_rotation(mode)
        if used != rotation:
            shown = f"delta_{used}" if delta and mode != "AXIS_ANGLE" else used  # an axis and angle has no delta
            raise invalid(f"{where}: {struct.name!r} is in rotation mode {mode}, where {name} shows nowhere: use "
                          f"{shown} ({ROTATIONS[used]})")
    note = None
    for i, driver, works in _drivers(struct, name, indexes):
        item = f"{name}[{i}]" if length(struct, struct.bl_rna.properties.get(name)) else name
        if not works:
            note = (f"the driver on {item} fails and sets nothing now, so this value stays, but may change when the "
                    "file is loaded again")
            continue
        reads = _reads(driver)
        how = repr(clip(driver.expression)) if driver.type == "SCRIPTED" else driver.type.lower()
        raise invalid(f"{where}: a driver sets {item} ({how}), so no other value stays"
                      + (f": change what it reads, {reads}" if reads else ""))
    return note


def _strips(ad):
    """Every NLA strip Blender evaluates: of the solo tracks, else of those not muted, and those in meta strips. Neither
    the frame nor a strip's own mute matters: where a strip does not play, Blender writes the property's default."""
    tracks = [t for t in ad.nla_tracks if t.is_solo] or [t for t in ad.nla_tracks if not t.mute]
    todo = [s for t in tracks for s in t.strips] if ad.use_nla else []
    while todo:
        strip = todo.pop(0)
        todo += strip.strips
        yield strip


def animations(idb):
    """What Blender evaluates for a data-block at each change of frame, as (words, channelbag): its action and its NLA
    strips."""
    ad = getattr(idb, "animation_data", None)
    if ad is None:
        return
    found = [(f"action {ad.action.name!r}" if ad.action else "", channelbag(idb))]
    found += [(f"NLA strip {s.name!r}", anim_utils.action_get_channelbag_for_slot(s.action, s.action_slot))
              for s in _strips(ad)]
    yield from ((words, bag) for words, bag in found if bag is not None)


def held_by(struct, name, indexes):
    """The animation that puts its value of the property (of one of the items `indexes`) back at the next change of
    frame, as words; None without one. An F-curve the user muted does not."""
    path, ad = path_of(struct, name), getattr(struct.id_data, "animation_data", None)
    if path is None or ad is None:
        return None
    if name.endswith("rotation_quaternion") and any(_strips(ad)):
        indexes = range(4)  # the NLA writes a quaternion whole
    for words, bag in animations(struct.id_data):
        found = [bag.fcurves.find(path, index=i) for i in indexes]
        if any(fc is not None and not fc.is_empty and _plays(fc) for fc in found):
            return words
    return None


def holder(struct, name):
    """What writes its own value over the property's, or over one of its items', as words; None when a value set here
    stays."""
    indexes = _items(struct, name)
    if any(works for _, _, works in _drivers(struct, name, indexes)):
        return "is set by a driver"
    held = held_by(struct, name, indexes)
    return f"is animated ({held})" if held else None


def _keyed_as(struct, name, material):
    """The object and path by which set_keyframes finds the property, as words. `material`: the one whose nodes `struct`
    belongs to (or a copy of them), None for what is no node."""
    path, objects = path_of(struct, name), bpy.context.scene.objects
    if isinstance(struct.id_data, bpy.types.Object):
        return f"object {struct.id_data.name!r}, path {path}"
    if material is None:  # a camera's lens
        users = [o for o in objects if o.data == struct.id_data]
        return f"object {users[0].name!r}, path data.{path}" if users else f"path {path}"
    path = f"].material.node_tree.{path}"
    for obj in objects:
        for i, slot in enumerate(obj.material_slots):
            if slot.material == material:
                return f"object {obj.name!r}, path material_slots[{i}{path}"
    return f"an object with the material, path material_slots[n{path}"


def check_free(where, struct, name, indexes=None, path=None, mode=None, material=None):
    """check_effect for a value that is to stay (B8, B10, B20, B21): one an animation would put its own over is refused
    too, with what to give set_keyframes instead. `indexes`: all items when not given; `path`: the call's own for the
    property, which set_keyframes takes too; `material`: as _keyed_as. Returns check_effect's note."""
    if indexes is None:
        indexes = _items(struct, name)
    note = check_effect(where, struct, name, indexes, mode)
    held = held_by(struct, name, indexes)
    if held:
        keyed = "the same object and path" if path else _keyed_as(struct, name, material)
        raise invalid(f"{where}: {path or name} is animated ({held}): the next change of frame would put the "
                      f"animation's value back, so use set_keyframes ({keyed}; the current frame is "
                      f"{bpy.context.scene.frame_current})")
    return note


def placed_by(obj):
    """What holds one of the channels that place `obj` in the world, as words, or None: its location, scale and the
    rotation in use, and what is added to them (B8)."""
    used = shown_rotation(obj.rotation_mode)
    turned = (used,) if obj.rotation_mode == "AXIS_ANGLE" else (used, f"delta_{used}")  # an axis and angle has no delta
    for name in ("location", "rotation_mode", *turned, "scale", "delta_location", "delta_scale"):
        held = holder(obj, name)
        if held:
            return f"{name} of {obj.name!r} {held}"
    return None


def moves(obj):
    """Why `obj` may not stay where it is, or None: what places it, its constraints, or the parents that carry it."""
    held = placed_by(obj)
    if held or any(not c.mute for c in obj.constraints):
        return held or f"{obj.name!r} has constraints"
    return carried(obj)


def carried(obj):
    """Why its parents may move `obj`, or None when all of them stay where they are."""
    if obj.parent is None:
        return None
    if obj.parent_type not in OBJECT_PARENTS:  # a bone, which a pose moves, or points of a mesh
        return f"{obj.name!r} hangs on {repr(obj.parent_bone) if obj.parent_bone else 'points'} of {obj.parent.name!r}"
    return carries(obj.parent)


def carries(parent):
    """Why what hangs on the object `parent` may move with it, or None."""
    if parent.type == "CURVE" and parent.data.use_path:
        return f"{parent.name!r} has Path Animation"
    return moves(parent)


# ---------------------------------------------------------------- put back after a failure (B6)

def shown_rotation(mode):
    """The one of ROTATIONS that a rotation mode uses."""
    return SHOWN_ROTATION.get(mode, "rotation_euler")


def rotations(struct):
    """The rotation mode of an object or bone and its three rotations, for put_rotations."""
    return struct.rotation_mode, {name: list(getattr(struct, name)) for name in ROTATIONS}


def put_rotations(struct, kept):
    """Back to what `rotations` gave. Writing the mode has Blender work out the new mode's rotation from the one in use
    until then (370 degrees come back as 10), so the mode goes first and the three after it."""
    struct.rotation_mode = kept[0]
    for name, value in kept[1].items():
        setattr(struct, name, value)


def turns(struct, name):
    """Whether setting the property `name` of `struct` can change what `rotations` keeps."""
    return name in ("rotation_mode", *ROTATIONS) and hasattr(struct, "rotation_quaternion")
