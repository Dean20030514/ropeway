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
    value = getattr(struct, name)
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


def check_effect(where, struct, name, indexes, mode=None):
    """Refuses a value (for the items `indexes`) that would show nowhere, and names what to change instead: a rotation
    that the object's or bone's rotation mode does not use (`mode`: the one it will have by then), a property a driver
    sets."""
    delta, rotation = name.startswith("delta_"), name.removeprefix("delta_")
    mode = mode or getattr(struct, "rotation_mode", None)
    if rotation in ROTATIONS and mode is not None:
        used = SHOWN_ROTATION.get(mode, "rotation_euler")
        if used != rotation:
            shown = f"delta_{used}" if delta and mode != "AXIS_ANGLE" else used  # an axis and angle has no delta
            raise invalid(f"{where}: {struct.name!r} is in rotation mode {mode}, where {name} shows nowhere: use "
                          f"{shown} ({ROTATIONS[used]})")
    path, ad = path_of(struct, name), getattr(struct.id_data, "animation_data", None)
    if path is None or ad is None:
        return
    for i in indexes:
        found = ad.drivers.find(path, index=i)  # item 0 when no index is given
        if found is not None and _plays(found):
            item = f"{name}[{i}]" if length(struct, struct.bl_rna.properties.get(name)) else name
            driver, reads = found.driver, _reads(found.driver)
            how = repr(clip(driver.expression)) if driver.type == "SCRIPTED" else driver.type.lower()
            raise invalid(f"{where}: a driver sets {item} ({how}), so no other value stays"
                          + (f": change what it reads, {reads}" if reads else ""))


def held_by(struct, name, indexes):
    """The animation that puts its value of the property (of one of the items `indexes`) back at the next change of
    frame, as words; None without one. One the user muted does not."""
    path, ad = path_of(struct, name), getattr(struct.id_data, "animation_data", None)
    if path is None or ad is None:
        return None

    def has(bag):
        found = [bag.fcurves.find(path, index=i) for i in indexes] if bag is not None else []
        return any(fc is not None and not fc.is_empty and _plays(fc) for fc in found)

    def playing(strips):
        for strip in strips:
            if not strip.mute:
                yield strip
                yield from playing(strip.strips)  # of a meta strip

    if has(channelbag(struct.id_data)):
        return f"action {ad.action.name!r}"
    tracks = [t for t in ad.nla_tracks if t.is_solo] or [t for t in ad.nla_tracks if not t.mute]
    for strip in playing(s for t in tracks for s in t.strips) if ad.use_nla else ():
        if has(anim_utils.action_get_channelbag_for_slot(strip.action, strip.action_slot)):
            return f"NLA strip {strip.name!r}"
    return None
