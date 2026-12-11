# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Records of the exchange package format and their validator.

`RECORDS` mirrors the tables in format/SPEC.md (tests/test_spec_sync.py keeps them equal); the cross-field rules
are the numbered list in SPEC.md "Rules across fields".
"""

import math
import re
from itertools import chain
from operator import itemgetter

from . import formula, subd

FORMAT = "dazblender-exchange"
FORMAT_VERSION = "0.12"
MAILBOX_FORMAT = "dazblender-mailbox"
MAILBOX_VERSION = "0.2"

TEXTURE_DIR = "textures"
ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
# AssetEntry.projection of clothing: the figure itself or a kind of projection template (format/SPEC.md "Clothing")
PROJECTIONS = ("figure", "bodysuit_loose", "bodysuit_tight", "dress_loose", "dress_tight", "footwear", "long_gloves")
# Smoothing.type (Daz's mesh smoothing modifier's Smoothing Type items, in order) and AssetEntry.face_groups of clothing
# (format/SPEC.md "Clothing")
SMOOTHING_TYPES = ("base_shape_matching", "generic")
FACE_GROUPS = ("figure", "blender")
CONTENT_TYPE_ROOT = "Follower/Wardrobe"
ABSOLUTE_PATH_PATTERN = re.compile(r"^([A-Za-z]:/|/)")
VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)$")
CREATED_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
# AnimatedChannel.channel (format/SPEC.md "Animation"): the BonePose channels
ANIMATED_BONE_CHANNELS = ("rotation", "translation", "scale", "general_scale")
ROTATION_ORDERS = ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")
# Light.kind, Light.shape and Environment.mode (format/SPEC.md "Lights and environment"): Daz's light classes, the items
# of Light Geometry and of Environment Mode
LIGHT_KINDS = ("point", "spot", "distant")
LIGHT_SHAPES = ("point", "rectangle", "disc", "sphere", "cylinder")
ENVIRONMENT_MODES = ("dome_and_scene", "dome_only", "sun_sky_only", "scene_only")
# Object.update (format/SPEC.md "Pose updates", "Slider updates")
UPDATES = ("pose", "sliders")


class Field:
    __slots__ = ("type", "required", "values")

    def __init__(self, type_, required="yes", values=()):
        self.type = type_
        self.required = required
        self.values = tuple(values)

    def __repr__(self):
        return f"Field({self.type!r}, {self.required!r}, {self.values!r})"


F = Field

RECORDS = {
    "Manifest": {
        "format": F("string", values=(FORMAT,)),
        "format_version": F("string"),
        "direction": F("string", values=("daz_to_blender", "blender_to_daz")),
        "created": F("string"),
        "generator": F("Generator"),
        "units": F("string", values=("cm",)),
        "up_axis": F("string", values=("Y",)),
        "objects": F("array<ObjectEntry>"),
        "assets": F("array<AssetEntry>"),
        "timeline": F("Timeline|null", "no"),
        "content_dirs": F("array<string>", "no"),
        "cameras": F("array<Camera>", "no"),
        "lights": F("array<Light>", "no"),
        "environment": F("Environment|null", "no"),
        "tone_mapping": F("ToneMapping|null", "no"),
    },
    "Timeline": {
        "fps": F("number"),
        "start_frame": F("integer"),
        "frame_count": F("integer"),
        "current_frame": F("integer"),
    },
    "Generator": {
        "app": F("string", values=("DAZ Studio", "Blender")),
        "app_version": F("string"),
        "plugin_version": F("string"),
    },
    "ObjectEntry": {
        "id": F("string"),
        "type": F("string", values=("figure", "prop")),
        "file": F("string"),
        "label": F("string"),
    },
    "Object": {
        "id": F("string"),
        "type": F("string", values=("figure", "prop")),
        "name": F("string"),
        "label": F("string"),
        "parent": F("string|null"),
        "conform_target": F("string|null"),
        "graft": F("Graft|null", "figure"),
        "fitted_to": F("FittedTo|null", "no"),
        "update": F("string|null", "no", UPDATES),
        "update_of": F("FittedTo|null", "no"),
        "shell": F("Shell|null", "no"),
        "strands": F("Strands|null", "no"),
        "hd": F("HD|null", "no"),
        "source": F("Source"),
        "world_matrix": F("mat4"),
        "mesh": F("Mesh"),
        "materials": F("array<Material>"),
        "skeleton": F("array<Bone>", "figure"),
        "skin": F("Skin", "figure"),
        "pose": F("array<BonePose>", "figure"),
        "morphs": F("array<Morph>"),
        "controls": F("array<Control>", "figure"),
        "driven_channels": F("array<DrivenChannel>", "figure"),
        "offset_channels": F("array<DrivenChannel>", "figure"),
        "scale_channels": F("array<ScaleChannel>", "no"),
        "driven_pivots": F("array<DrivenPivot>", "figure"),
        "animation": F("Animation|null", "no"),
        "node": F("Node|null", "no"),
        "cache": F("VertexCache|null", "no"),
    },
    "Node": {
        "center": F("vec3"),
        "orientation": F("quat"),
        "rotation_order": F("string", values=ROTATION_ORDERS),
    },
    "Camera": {
        "id": F("string"),
        "name": F("string"),
        "label": F("string"),
        "parent": F("string|null"),
        "parent_bone": F("string|null", "no"),
        "world_matrix": F("mat4"),
        "perspective": F("boolean"),
        "focal_length": F("number"),
        "frame_width": F("number"),
        "lens_shift": F("vec2"),
        "depth_of_field": F("boolean"),
        "focal_distance": F("number"),
        "f_stop": F("number"),
        "aperture_blades": F("integer"),
        "aperture_rotation": F("number"),
        "render_size": F("array<integer>"),
        "active": F("boolean"),
        "animation": F("CameraAnimation|null", "no"),
    },
    "CameraAnimation": {
        "world_matrices": F("array<mat4>"),
        "focal_length": F("array<number>"),
        "focal_distance": F("array<number>"),
        "f_stop": F("array<number>"),
    },
    "Light": {
        "id": F("string"),
        "name": F("string"),
        "label": F("string"),
        "parent": F("string|null"),
        "parent_bone": F("string|null", "no"),
        "world_matrix": F("mat4"),
        "kind": F("string", values=LIGHT_KINDS),
        "illumination": F("string", values=("on", "off", "diffuse", "specular")),
        "color": F("vec3"),
        "intensity": F("number"),
        "intensity_scale": F("number"),
        "photometric": F("boolean"),
        "flux": F("number"),
        "temperature": F("number"),
        "shape": F("string", values=LIGHT_SHAPES),
        "width": F("number"),
        "height": F("number"),
        "two_sided": F("boolean"),
        "render_emitter": F("boolean"),
        "portal": F("boolean"),
        "spread_angle": F("number", "no"),
        "beam_exponent": F("number", "no"),
        "ies": F("string|null", "no"),
    },
    "Environment": {
        "mode": F("string", values=ENVIRONMENT_MODES),
        "intensity": F("number"),
        "tint": F("vec3"),
        "map": F("string|null"),
        "rotation": F("number"),
        "orientation": F("vec3"),
        "draw_dome": F("boolean"),
        "sun_sky": F("SunSky"),
    },
    "SunSky": {
        "latitude": F("number"),
        "longitude": F("number"),
        "day": F("integer"),
        "time": F("number"),
        "utc_offset": F("number"),
        "sun_node": F("mat4|null"),
        "multiplier": F("number"),
        "haze": F("number"),
        "sun_disk_intensity": F("number", "no"),
    },
    "ToneMapping": {
        "enabled": F("boolean"),
        "film_iso": F("number"),
        "shutter_speed": F("number"),
        "f_stop": F("number"),
        "cm2_factor": F("number"),
        "burn_highlights": F("number"),
        "crush_blacks": F("number"),
        "saturation": F("number"),
        "vignetting": F("number"),
        "gamma": F("number"),
    },
    "Animation": {
        "world_matrices": F("array<mat4>"),
        "channels": F("array<AnimatedChannel>"),
    },
    "AnimatedChannel": {
        "bone": F("string", "no"),
        "channel": F("string", "no", ANIMATED_BONE_CHANNELS),
        "axis": F("string", "no", ("x", "y", "z")),
        "control": F("string", "no"),
        "morph": F("string", "no"),
        "values": F("array<number>"),
    },
    "Source": {
        "asset_url": F("string|null"),
        "geometry_url": F("string|null"),
        "vertex_count": F("integer"),
    },
    "Graft": {
        "vertex_pairs": F("array<array<integer>>"),
        "hidden_faces": F("array<integer>"),
    },
    "FittedTo": {
        "name": F("string"),
        "label": F("string"),
        "asset_url": F("string|null"),
        "vertex_count": F("integer"),
        "centers": F("map<vec3>"),
        "samples": F("array<delta>"),
    },
    "Shell": {
        "target": F("string"),
        "offset": F("number"),
        "materials": F("array<integer|null>"),
        "face_groups": F("array<boolean>"),
    },
    "Strands": {
        "file": F("string"),
        "strand_count": F("integer"),
        "point_count": F("integer"),
        "surface": F("string|null"),
    },
    "HD": {
        "file": F("string"),
        "level": F("integer"),
        "vertex_count": F("integer"),
    },
    "VertexCache": {
        "file": F("string"),
        "vertex_count": F("integer"),
        "frame_count": F("integer"),
    },
    "Block": {
        "offset": F("integer"),
        "count": F("integer"),
    },
    "Mesh": {
        "vertex_count": F("integer"),
        "vertices": F("array<vec3>"),
        "faces": F("array<polygon>"),
        "face_groups": F("array<string>"),
        "face_group_indices": F("array<integer>"),
        "face_materials": F("array<integer>"),
        "uv_sets": F("array<UVSet>"),
        "active_uv_set": F("string|null"),
        "subd_viewport_level": F("integer"),
        "subd_render_level": F("integer"),
    },
    "UVSet": {
        "name": F("string"),
        "coords": F("array<vec2>"),
        "face_indices": F("array<array<integer>>"),
    },
    "Material": {
        "name": F("string"),
        "shader": F("string"),
        "properties": F("map<MaterialValue>"),
    },
    "MaterialValue": {
        "value": F("value"),
        "image": F("string|null"),
    },
    "Bone": {
        "name": F("string"),
        "label": F("string"),
        "parent": F("string|null"),
        "center": F("vec3"),
        "end": F("vec3"),
        "orientation": F("quat"),
        "rotation_order": F("string", values=ROTATION_ORDERS),
        "inherits_scale": F("boolean"),
        "rotation_limits": F("map<array<number>>", "no"),
    },
    "Skin": {
        "method": F("string", values=("linear", "dual_quaternion", "blended")),
        "weights": F("map<array<weight>>"),
    },
    "BonePose": {
        "bone": F("string"),
        "rotation": F("vec3"),
        "translation": F("vec3"),
        "scale": F("vec3"),
        "general_scale": F("number"),
        "world_matrix": F("mat4"),
    },
    "Morph": {
        "name": F("string"),
        "label": F("string"),
        "group": F("string"),
        "kind": F("string", values=("shape", "corrective", "expression")),
        "value": F("number"),
        "min": F("number"),
        "max": F("number"),
        "source_url": F("string|null"),
        "deltas": F("array<delta>"),
        "control": F("string|null"),
        "base": F("number", "no"),
    },
    "Control": {
        "id": F("string"),
        "label": F("string"),
        "group": F("string"),
        "value": F("number"),
        "min": F("number"),
        "max": F("number"),
        "clamped": F("boolean"),
        "slider": F("boolean"),
        "shape": F("boolean", "no"),
        "inputs": F("array<Input>"),
    },
    "Input": {
        "op": F("string", values=formula.OPS),
        "source": F("InputSource"),
        "scalar": F("number", "no"),
        "addend": F("number", "no"),
        "keys": F("array<vec2>", "no"),
        "interpolation": F("string", "no", formula.INTERPOLATIONS),
    },
    "InputSource": {
        "control": F("string", "no"),
        "bone": F("string", "no"),
        "channel": F("string", "no", ("rotation",)),
        "axis": F("string", "no", ("x", "y", "z")),
    },
    "DrivenChannel": {
        "bone": F("string"),
        "channel": F("string", values=("rotation", "translation")),
        "axis": F("string", values=("x", "y", "z")),
        "control": F("string"),
    },
    "DrivenPivot": {
        "bone": F("string"),
        "axis": F("string", values=("x", "y", "z")),
        "control": F("string"),
        "point": F("string", "no", ("center", "end")),
    },
    "ScaleChannel": {
        "bone": F("string|null"),
        "control": F("string"),
    },
    "AssetEntry": {
        "type": F("string", values=("morph", "pose", "shape", "displacement", "clothing")),
        "path": F("string"),
        "content_dir": F("string"),
        "name": F("string"),
        "target_geometry_url": F("string|null"),
        "target_label": F("string"),
        "value": F("number|null"),
        "material": F("string", "no"),
        "displacement_min": F("number", "no"),
        "displacement_max": F("number", "no"),
        "detail_level": F("integer", "no"),
        "projection": F("string", "no", PROJECTIONS),
        "saved_path": F("string|null", "no"),
        "smoothing": F("Smoothing|null", "no"),
        "face_groups": F("string", "no", FACE_GROUPS),
        "content_type": F("string", "no"),
        "shown": F("map<array<number>>", "no"),
    },
    "Smoothing": {
        "type": F("string", values=SMOOTHING_TYPES),
        "iterations": F("integer"),
        "collide": F("boolean"),
        "collision_iterations": F("integer"),
    },
    "MailboxPresence": {
        "format": F("string", values=(MAILBOX_FORMAT,)),
        "format_version": F("string"),
        "program": F("Generator"),
        "pid": F("integer"),
        "started": F("string"),
        "updated": F("string"),
        "actions": F("array<string>"),
    },
    "MailboxRequest": {
        "format": F("string", values=(MAILBOX_FORMAT,)),
        "format_version": F("string"),
        "id": F("string"),
        "created": F("string"),
        "sender": F("Generator"),
        "action": F("string", values=("import_package",)),
        "manifest": F("string"),
        "options": F("map<value>"),
    },
    "MailboxReply": {
        "format": F("string", values=(MAILBOX_FORMAT,)),
        "format_version": F("string"),
        "id": F("string"),
        "created": F("string"),
        "sender": F("Generator"),
        "ok": F("boolean"),
        "message": F("string"),
        "warnings": F("array<string>"),
        "seconds": F("number"),
    },
}

MAILBOX_RECORDS = ("MailboxPresence", "MailboxRequest", "MailboxReply")

BASE_TYPES = (
    "string", "integer", "number", "boolean", "vec2", "vec3", "quat", "mat4", "polygon", "delta", "weight", "value",
)


def is_compatible(version, own=FORMAT_VERSION):
    """True when a reader of version `own` accepts `version` (SPEC.md "Versions")."""
    m = VERSION_PATTERN.match(version) if isinstance(version, str) else None
    if not m:
        return False
    major, minor = int(m.group(1)), int(m.group(2))
    own_major, own_minor = (int(x) for x in own.split("."))
    if major != own_major:
        return False
    return major != 0 or minor == own_minor


def _is_number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # an integer beyond a float's range (JSON allows it; readers convert numbers to floats)
        return False


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _numbers(v, n):
    return isinstance(v, list) and len(v) == n and all(_is_number(x) for x in v)


def _check_base(value, type_, path, errors):
    ok = True
    if type_ == "string":
        ok = isinstance(value, str)
    elif type_ == "integer":
        ok = _is_int(value)
    elif type_ == "number":
        ok = _is_number(value)
    elif type_ == "boolean":
        ok = isinstance(value, bool)
    elif type_ == "vec2":
        ok = _numbers(value, 2)
    elif type_ == "vec3":
        ok = _numbers(value, 3)
    elif type_ == "quat":
        ok = _numbers(value, 4)
        if ok and abs(math.sqrt(sum(x * x for x in value)) - 1.0) > 1e-4:
            errors.append(f"{path}: quaternion is not unit length")
            return
    elif type_ == "mat4":
        ok = isinstance(value, list) and len(value) == 4 and all(_numbers(r, 4) for r in value)
        if ok and value[3] != [0, 0, 0, 1]:
            errors.append(f"{path}: last row of mat4 must be [0, 0, 0, 1]")
            return
    elif type_ == "polygon":
        ok = isinstance(value, list) and len(value) >= 3 and all(_is_int(x) and x >= 0 for x in value)
    elif type_ == "delta":
        ok = (isinstance(value, list) and len(value) == 4 and _is_int(value[0]) and value[0] >= 0
              and all(_is_number(x) for x in value[1:]))
    elif type_ == "weight":
        ok = (isinstance(value, list) and len(value) == 2 and _is_int(value[0]) and value[0] >= 0
              and _is_number(value[1]) and 0.0 <= value[1] <= 1.0)
    elif type_ == "value":
        ok = (_is_number(value) or isinstance(value, (bool, str))
              or (isinstance(value, list) and all(_is_number(x) for x in value)))
    else:
        raise ValueError(f"unknown base type {type_}")
    if not ok:
        errors.append(f"{path}: expected {type_}")


def _finite(flat):
    """Every item of `flat` (ints and floats) is finite: one inf or nan makes the sum inf or nan."""
    try:
        return math.isfinite(sum(flat))
    except OverflowError:  # an int too large for a float: look item by item
        return False


def _numbers_ok(flat):
    return set(map(type, flat)) <= {int, float} and _finite(flat)


def _lists_of(values, size=None, least=0):
    """Every item of `values` (not empty) is a list, of `size` items or of at least `least`."""
    if set(map(type, values)) != {list}:
        return False
    lengths = set(map(len, values))
    return lengths == {size} if size is not None else min(lengths) >= least


def _indexed_ok(values, size):
    """Lists of `size` items, the first a vertex index (an integer, not negative), the rest numbers."""
    if not _lists_of(values, size):
        return False
    indices = list(map(itemgetter(0), values))
    return set(map(type, indices)) == {int} and min(indices) >= 0 and _numbers_ok(list(chain.from_iterable(values)))


def _weights_ok(values):
    if not _indexed_ok(values, 2):
        return False
    w = list(map(itemgetter(1), values))
    return min(w) >= 0.0 and max(w) <= 1.0


def _polygons_ok(values):
    if not _lists_of(values, least=3):
        return False
    flat = list(chain.from_iterable(values))
    return set(map(type, flat)) == {int} and min(flat) >= 0


_BLOCK_CHECKS = {
    "vec2": lambda v: _lists_of(v, 2) and _numbers_ok(list(chain.from_iterable(v))),
    "vec3": lambda v: _lists_of(v, 3) and _numbers_ok(list(chain.from_iterable(v))),
    "delta": lambda v: _indexed_ok(v, 4),
    "weight": _weights_ok,
    "polygon": _polygons_ok,
    "integer": lambda v: set(map(type, v)) == {int},
    "number": _numbers_ok,
    "string": lambda v: set(map(type, v)) == {str},
    "boolean": lambda v: set(map(type, v)) == {bool},
}


def _block_ok(values, type_):
    """Plan item 15.1: True when the list `values` of items of `type_` is valid, checked as a whole (types, lengths,
    ranges, finite numbers) without a call per item. False means "look item by item" (check_type), which finds the
    same problems and names the first one; a valid list may also get False (e.g. a sum that overflows)."""
    if not values:
        return True
    if type_.startswith("array<"):
        return set(map(type, values)) == {list} and _block_ok(list(chain.from_iterable(values)),
                                                               type_[len("array<"):-1])
    check = _BLOCK_CHECKS.get(type_)
    return check is not None and check(values)


def check_type(value, type_, path, errors, strict):
    if type_.endswith("|null"):
        if value is None:
            return
        type_ = type_[: -len("|null")]
    if type_.startswith("array<"):
        if not isinstance(value, list):
            errors.append(f"{path}: expected {type_}")
            return
        inner = type_[len("array<"):-1]
        if _block_ok(value, inner):
            return
        for i, item in enumerate(value):
            check_type(item, inner, f"{path}[{i}]", errors, strict)
        return
    if type_.startswith("map<"):
        if not isinstance(value, dict):
            errors.append(f"{path}: expected {type_}")
            return
        inner = type_[len("map<"):-1]
        for k, item in value.items():
            check_type(item, inner, f"{path}[{k!r}]", errors, strict)
        return
    if type_ in RECORDS:
        check_record(value, type_, path, errors, strict)
        return
    _check_base(value, type_, path, errors)


def check_record(value, record, path, errors, strict):
    if not isinstance(value, dict):
        errors.append(f"{path}: expected {record} object")
        return
    fields = RECORDS[record]
    is_figure = value.get("type") == "figure"
    for name, field in fields.items():
        fpath = f"{path}.{name}" if path else name
        if field.required == "figure":
            if is_figure and name not in value:
                errors.append(f"{fpath}: missing (required for figures)")
                continue
            if not is_figure and name in value:
                errors.append(f"{fpath}: only allowed for figures")
                continue
        elif field.required == "yes" and name not in value:
            errors.append(f"{fpath}: missing")
            continue
        if name not in value:
            continue
        before = len(errors)
        check_type(value[name], field.type, fpath, errors, strict)
        if field.values and len(errors) == before and value[name] is not None and value[name] not in field.values:
            allowed = ", ".join(field.values)
            errors.append(f"{fpath}: {value[name]!r} is not one of {allowed}")
    if strict:
        for name in value:
            if name not in fields:
                errors.append(f"{path}.{name}: unknown field" if path else f"{name}: unknown field")


def image_path_problem(image):
    """Rule 11: why `image` (MaterialValue.image) is not allowed, or None when it is."""
    if image is None:
        return None
    if not image or "\\" in image:
        return "must be non-empty and use '/'"
    if ABSOLUTE_PATH_PATTERN.match(image):
        return None
    parts = image.split("/")
    if parts[0] != TEXTURE_DIR or len(parts) < 2 or any(p in ("", ".", "..") for p in parts):
        return f"a relative path must stay inside the package's {TEXTURE_DIR}/ folder"
    return None


def _object_rules(obj, path, errors):
    """Rules 5-11 for one Object that already passed the table checks."""
    mesh = obj["mesh"]
    n = mesh["vertex_count"]
    if len(mesh["vertices"]) != n:
        errors.append(f"{path}.mesh.vertex_count: {n} but {len(mesh['vertices'])} vertices")
    if obj.get("update") == "sliders":  # rule 26: the morphs' vertices are those of the mesh in the reader's scene
        n = obj["source"]["vertex_count"]
    elif obj["source"]["vertex_count"] != n:
        errors.append(f"{path}.source.vertex_count: {obj['source']['vertex_count']} differs from mesh.vertex_count {n}")
    faces = mesh["faces"]
    # Plan item 15.1: each loop below runs only when a check of the whole list finds a problem, to name it.
    if max(chain.from_iterable(faces), default=-1) >= n:
        for i, face in enumerate(faces):
            bad = [v for v in face if v >= n]
            if bad:
                errors.append(f"{path}.mesh.faces[{i}]: vertex index {bad[0]} out of range (vertex_count {n})")
    for key, limit, what in (
        ("face_group_indices", len(mesh["face_groups"]), "face_groups"),
        ("face_materials", len(obj["materials"]), "materials"),
    ):
        values = mesh[key]
        if len(values) != len(faces):
            errors.append(f"{path}.mesh.{key}: {len(values)} entries for {len(faces)} faces")
        if values and (min(values) < 0 or max(values) >= limit):
            for i, v in enumerate(values):
                if v >= limit or v < 0:
                    errors.append(f"{path}.mesh.{key}[{i}]: {v} out of range ({limit} {what})")
                    break
    names = []
    sizes = list(map(len, faces))
    for u, uv in enumerate(mesh["uv_sets"]):
        names.append(uv["name"])
        fi = uv["face_indices"]
        upath = f"{path}.mesh.uv_sets[{u}]"
        if len(fi) != len(faces):
            errors.append(f"{upath}.face_indices: {len(fi)} entries for {len(faces)} faces")
            continue
        if list(map(len, fi)) == sizes and min(chain.from_iterable(fi), default=0) >= 0 and \
                max(chain.from_iterable(fi), default=-1) < len(uv["coords"]):
            continue
        for i, (corners, face) in enumerate(zip(fi, faces)):
            if len(corners) != len(face):
                errors.append(f"{upath}.face_indices[{i}]: {len(corners)} corners for a face with {len(face)}")
                break
            if any(c < 0 or c >= len(uv["coords"]) for c in corners):
                errors.append(f"{upath}.face_indices[{i}]: index out of range ({len(uv['coords'])} coords)")
                break
    if len(set(names)) != len(names):
        errors.append(f"{path}.mesh.uv_sets: duplicate UV set names")
    active = mesh["active_uv_set"]
    if (active is None) != (not names):
        errors.append(f"{path}.mesh.active_uv_set: must be null exactly when there are no UV sets")
    elif active is not None and active not in names:
        errors.append(f"{path}.mesh.active_uv_set: {active!r} is not a UV set")

    if obj["type"] == "figure":
        bones = set()
        for i, bone in enumerate(obj["skeleton"]):
            if bone["name"] in bones:
                errors.append(f"{path}.skeleton[{i}]: duplicate bone {bone['name']!r}")
            if bone["parent"] is not None and bone["parent"] not in bones:
                errors.append(f"{path}.skeleton[{i}]: parent {bone['parent']!r} is not an earlier bone")
            bones.add(bone["name"])
            for axis, lim in (bone.get("rotation_limits") or {}).items():  # rule 29
                where = f"{path}.skeleton[{i}].rotation_limits[{axis!r}]"
                if axis not in ("x", "y", "z"):
                    errors.append(f"{where}: not an axis (x, y or z)")
                elif len(lim) != 2 or not all(_is_number(v) for v in lim):
                    errors.append(f"{where}: expected [min, max]")
                elif lim[0] > lim[1]:
                    errors.append(f"{where}: min {lim[0]} is above max {lim[1]}")
        for bone, weights in obj["skin"]["weights"].items():
            if bone not in bones:
                errors.append(f"{path}.skin.weights[{bone!r}]: not a bone")
            if max(map(itemgetter(0), weights), default=-1) >= n:
                for w in weights:
                    if w[0] >= n:
                        errors.append(f"{path}.skin.weights[{bone!r}]: vertex index {w[0]} out of range")
                        break
        posed = [p["bone"] for p in obj["pose"]]
        if sorted(posed) != sorted(bones) or len(set(posed)) != len(posed):
            missing = sorted(bones - set(posed))
            extra = sorted(set(posed) - bones)
            errors.append(f"{path}.pose: needs exactly one entry per bone (missing {missing}, unknown {extra})")
        deps = _control_rules(obj, bones, path, errors)
    else:
        deps = {}

    for i, mat in enumerate(obj["materials"]):
        for label, prop in mat["properties"].items():
            problem = image_path_problem(prop["image"])
            if problem:
                errors.append(f"{path}.materials[{i}].properties[{label!r}].image: {problem}")

    seen = set()
    controls = {c["id"] for c in obj.get("controls", [])}
    for i, morph in enumerate(obj["morphs"]):
        mpath = f"{path}.morphs[{i}]"
        if morph["name"] in seen:
            errors.append(f"{mpath}: duplicate morph name {morph['name']!r}")
        seen.add(morph["name"])
        ctl = morph["control"]
        if morph["kind"] == "shape" and ctl is not None:
            errors.append(f"{mpath}.control: a shape morph has no control")
        elif morph["kind"] != "shape" and ctl is None and obj["conform_target"] is None and not obj.get("fitted_to"):
            errors.append(f"{mpath}.control: a {morph['kind']} morph needs a control unless its object is fitted to a "
                          f"figure")
        elif ctl is not None and ctl not in controls:
            errors.append(f"{mpath}.control: {ctl!r} is not a control of the object")
        elif ctl is not None and deps is not None and (morph["kind"] == "expression") != deps[ctl][0]:
            errors.append(f"{mpath}.control: an expression morph's control reads a slider, a corrective's does not")
        if "base" in morph and morph["kind"] != "expression":
            errors.append(f"{mpath}.base: only an expression morph has a base")
        if morph["min"] > morph["max"]:
            errors.append(f"{mpath}: min is greater than max")
        indices = list(map(itemgetter(0), morph["deltas"]))
        if len(set(indices)) != len(indices):
            errors.append(f"{mpath}.deltas: a vertex appears more than once")
        if max(indices, default=-1) >= n:
            errors.append(f"{mpath}.deltas: vertex index out of range (vertex_count {n})")

    graft = obj.get("graft")
    if graft is not None:
        _graft_rules(obj, graft, path, errors)
    fitted = obj.get("fitted_to")
    if fitted is not None:
        _fitted_to_rules(obj, fitted, path, errors)
    if obj.get("update") is not None or obj.get("update_of") is not None:
        _update_rules(obj, path, errors)
    shell = obj.get("shell")
    if shell is not None:
        _shell_rules(obj, shell, path, errors)
    strands = obj.get("strands")
    if strands is not None:
        _strands_rules(obj, strands, path, errors)
    hd = obj.get("hd")
    if hd is not None:
        _hd_rules(obj, hd, path, errors)
    anim = obj.get("animation")
    if anim is not None:
        _animation_rules(obj, anim, path, errors)
    cache = obj.get("cache")
    if cache is not None:
        _cache_rules(obj, cache, path, errors)


def _fitted_to_rules(obj, fitted, path, errors):
    """Rule 25, the part that needs only the object (the direction: validate_package_data)."""
    if obj["type"] != "figure":
        errors.append(f"{path}.fitted_to: only a figure is fitted to a figure")
        return
    if obj["conform_target"] is not None or obj.get("graft") is not None:
        errors.append(f"{path}.fitted_to: an object with a conform_target or a graft has no fitted_to")
    _figure_identity_rules(fitted, f"{path}.fitted_to", errors)


def _figure_identity_rules(fitted, fpath, errors):
    """Rule 25's checks of a FittedTo record (Object.fitted_to, Object.update_of)."""
    if fitted["vertex_count"] < 1:
        errors.append(f"{fpath}.vertex_count: must be at least 1")
    if not fitted["centers"]:
        errors.append(f"{fpath}.centers: needs at least one bone")
    indices = [s[0] for s in fitted["samples"]]
    if not indices:
        errors.append(f"{fpath}.samples: needs at least one vertex")
    elif any(b <= a for a, b in zip(indices, indices[1:])) or indices[-1] >= fitted["vertex_count"]:
        errors.append(f"{fpath}.samples: indices must be ascending, unique and below vertex_count")


def _update_rules(obj, path, errors):
    """Rule 26, the part that needs only the object (all or none, the direction: validate_package_data)."""
    if obj.get("update") is None:
        errors.append(f"{path}.update_of: only an update names the figure it updates")
        return
    if obj["type"] != "figure":
        errors.append(f"{path}.update: only a figure is updated")
        return
    if obj["update"] == "pose":
        if obj["mesh"]["vertex_count"] or obj["materials"] or obj["morphs"] or obj["skin"]["weights"]:
            errors.append(f"{path}: an update has no vertices, materials, morphs or skin weights")
    else:  # "sliders": the expression morphs of the sliders it adds, on the mesh of source.vertex_count vertices
        if obj["mesh"]["vertex_count"] or obj["materials"] or obj["skin"]["weights"]:
            errors.append(f"{path}: an update has no vertices, materials or skin weights")
        if obj["source"]["vertex_count"] < 1:
            errors.append(f"{path}.source.vertex_count: a slider update names the vertex count of its mesh")
        if any(m["kind"] != "expression" for m in obj["morphs"]):
            errors.append(f"{path}.morphs: a slider update carries expression morphs only")
        if obj.get("animation") is not None:
            errors.append(f"{path}.animation: a slider update has none")
        if obj["conform_target"] is None and not any(c["slider"] for c in obj.get("controls") or []):
            errors.append(f"{path}.controls: a slider update of a figure has at least one slider")
        if any(c.get("shape") for c in obj.get("controls") or []) or obj.get("scale_channels") \
                or any(p.get("point") == "end" for p in obj.get("driven_pivots") or []):
            errors.append(f"{path}: a slider update adds no shape sliders, scale channels or bone ends")
    if obj["parent"] is not None or obj.get("graft") is not None:
        errors.append(f"{path}: an update has parent and graft null")
    extra = [k for k in ("fitted_to", "shell", "strands", "hd", "cache") if obj.get(k) is not None]
    if extra:
        errors.append(f"{path}.{extra[0]}: an update has none")
    target = obj.get("update_of")
    if (target is None) != (obj["conform_target"] is not None):
        errors.append(f"{path}.update_of: an update has it exactly when its conform_target is null")
    elif target is not None:
        _figure_identity_rules(target, f"{path}.update_of", errors)


def _cache_rules(obj, cache, path, errors):
    """Rule 23, the part that needs only the object (the timeline: validate_package_data; the file: its reader)."""
    cpath = f"{path}.cache"
    if obj["mesh"]["vertex_count"] == 0 or obj.get("shell") is not None or obj.get("strands") is not None:
        errors.append(f"{cpath}: a vertex cache belongs to an object with vertices that is not a shell or strands")
        return
    if cache["file"] != f"cache/{obj['id']}.pc2":
        errors.append(f"{cpath}.file: must be 'cache/{obj['id']}.pc2'")
    if cache["vertex_count"] != obj["mesh"]["vertex_count"]:
        errors.append(f"{cpath}.vertex_count: {cache['vertex_count']}, the mesh has {obj['mesh']['vertex_count']}")
    if cache["frame_count"] < 1:
        errors.append(f"{cpath}.frame_count: needs at least one frame")


def _animation_rules(obj, anim, path, errors):
    """Rule 22, the part that needs only the object (the frame counts: validate_package_data)."""
    apath = f"{path}.animation"
    bones = {b["name"] for b in obj.get("skeleton") or []}
    sliders = {c["id"] for c in obj.get("controls") or [] if c["slider"]}
    shapes = {m["name"] for m in obj["morphs"] if m["kind"] == "shape"}
    if not anim["world_matrices"]:
        errors.append(f"{apath}.world_matrices: needs at least one matrix")
    seen = set()
    for i, ch in enumerate(anim["channels"]):
        cpath = f"{apath}.channels[{i}]"
        named = [k for k in ("bone", "control", "morph") if k in ch]
        if len(named) != 1:
            errors.append(f"{cpath}: names exactly one of bone, control and morph")
            continue
        if not ch["values"]:
            errors.append(f"{cpath}.values: needs at least one value")
        if named[0] == "bone":
            channel = ch.get("channel")
            if channel is None:
                errors.append(f"{cpath}: a bone channel needs channel")
            elif (channel == "general_scale") == ("axis" in ch):
                errors.append(f"{cpath}: axis goes with every bone channel but general_scale")
            if ch["bone"] not in bones:
                errors.append(f"{cpath}.bone: {ch['bone']!r} is not a bone of the object")
            key = ("bone", ch["bone"], channel, ch.get("axis"))
        else:
            if "channel" in ch or "axis" in ch:
                errors.append(f"{cpath}: channel and axis go with bone only")
            if "control" in ch and ch["control"] not in sliders:
                errors.append(f"{cpath}.control: {ch['control']!r} is not a slider of the object")
            if "morph" in ch and ch["morph"] not in shapes:
                errors.append(f"{cpath}.morph: {ch['morph']!r} is not a shape morph of the object")
            key = (named[0], ch[named[0]])
        if key in seen:
            errors.append(f"{cpath}: the same property twice")
        seen.add(key)


def _hd_rules(obj, hd, path, errors):
    """Rule 19, the part that needs only the object itself (the file is checked by its reader)."""
    hpath = f"{path}.hd"
    mesh = obj["mesh"]
    if mesh["vertex_count"] == 0 or obj.get("shell") is not None or obj.get("strands") is not None:
        errors.append(f"{hpath}: an HD shape belongs to an object with vertices that is not a shell or strands")
        return
    if hd["file"] != f"hd/{obj['id']}.bin":
        errors.append(f"{hpath}.file: must be 'hd/{obj['id']}.bin'")
    if not 1 <= hd["level"] <= subd.MAX_LEVEL:
        errors.append(f"{hpath}.level: {hd['level']} is outside 1..{subd.MAX_LEVEL}")
        return
    try:
        _, _, ne = subd.base_edges(mesh["faces"])
    except subd.SubdError as e:
        errors.append(f"{hpath}: {e}")
        return
    want = subd.counts(mesh["vertex_count"], len(mesh["faces"]), ne, hd["level"])[0]
    if hd["vertex_count"] != want:
        errors.append(f"{hpath}.vertex_count: {hd['vertex_count']}, but level {hd['level']} of this mesh has {want}")


def _strands_rules(obj, strands, path, errors):
    """Rule 18, the part that needs only the object itself (the file is checked by its reader)."""
    spath = f"{path}.strands"
    if obj["type"] != "prop" or obj["mesh"]["vertex_count"] != 0 or obj.get("shell") is not None:
        errors.append(f"{spath}: strands belong to a prop without vertices that is not a shell")
    if not obj["materials"]:
        errors.append(f"{spath}: strands need at least one material")
    if strands["file"] != f"strands/{obj['id']}.bin":
        errors.append(f"{spath}.file: must be 'strands/{obj['id']}.bin'")
    if strands["strand_count"] < 1 or strands["point_count"] < 2 * strands["strand_count"]:
        errors.append(f"{spath}: {strands['strand_count']} strands with {strands['point_count']} points")
    if strands["surface"] == obj["id"]:
        errors.append(f"{spath}.surface: strands cannot follow their own object")


def _shell_rules(obj, shell, path, errors):
    """Rule 17, the part that needs only the shell's own object."""
    spath = f"{path}.shell"
    if obj["type"] != "prop" or obj["mesh"]["vertex_count"] != 0:
        errors.append(f"{spath}: a shell is a prop without vertices")
    if shell["target"] == obj["id"]:
        errors.append(f"{spath}.target: a shell cannot copy itself")
    n = len(obj["materials"])
    for i, m in enumerate(shell["materials"]):
        if m is not None and not 0 <= m < n:
            errors.append(f"{spath}.materials[{i}]: {m} out of range ({n} materials)")
            break


def _shell_target_rules(obj, objects, path, errors):
    """Rule 17, the target side: an object of the package that is not a shell, one entry per target material."""
    spath = f"{path}.shell"
    ref = obj["shell"]["target"]
    target = objects.get(ref)
    if not isinstance(target, dict):
        errors.append(f"{spath}.target: {ref!r} is not an object in the package")
    elif target.get("shell") is not None:
        errors.append(f"{spath}.target: {ref!r} is itself a shell")
    else:
        for key, have in (("materials", len(target["materials"])), ("face_groups", len(target["mesh"]["face_groups"]))):
            if len(obj["shell"][key]) != have:
                errors.append(f"{spath}.{key}: {len(obj['shell'][key])} entries for {have} {key} of {ref!r}")


def _graft_rules(obj, graft, path, errors):
    """Rule 16, the part that needs only the graft's own object."""
    gpath = f"{path}.graft"
    n = obj["mesh"]["vertex_count"]
    if obj["conform_target"] is None:
        errors.append(f"{gpath}: a graft needs a conform_target")
    own, other = set(), set()
    for i, pair in enumerate(graft["vertex_pairs"]):
        if len(pair) != 2 or pair[0] < 0 or pair[1] < 0:
            errors.append(f"{gpath}.vertex_pairs[{i}]: expected [own vertex, target vertex]")
            return
        if pair[0] >= n:
            errors.append(f"{gpath}.vertex_pairs[{i}]: vertex {pair[0]} out of range (vertex_count {n})")
            return
        if pair[0] in own or pair[1] in other:
            errors.append(f"{gpath}.vertex_pairs[{i}]: a vertex appears in two pairs")
            return
        own.add(pair[0])
        other.add(pair[1])
    hidden = graft["hidden_faces"]
    if len(set(hidden)) != len(hidden) or any(f < 0 for f in hidden):
        errors.append(f"{gpath}.hidden_faces: faces must be distinct and not negative")


def _graft_target_rules(obj, target, path, errors):
    """Rule 16, the target side: pairs and hidden faces within the target's mesh."""
    gpath = f"{path}.graft"
    graft = obj["graft"]
    n = target["mesh"]["vertex_count"]
    bad = [p[1] for p in graft["vertex_pairs"] if p[1] >= n]
    if bad:
        errors.append(f"{gpath}.vertex_pairs: target vertex {bad[0]} out of range ({target['id']!r} has {n})")
    faces = len(target["mesh"]["faces"])
    bad = [f for f in graft["hidden_faces"] if f >= faces]
    if bad:
        errors.append(f"{gpath}.hidden_faces: face {bad[0]} out of range ({target['id']!r} has {faces})")


def _control_rules(obj, bones, path, errors):
    """Rules 12 and 14 for a figure. Returns {control id: (reads a slider, reads a bone)}, counting the control
    itself and what it reads through others, or None when the controls are not valid."""
    before = len(errors)
    controls = {}
    for i, c in enumerate(obj["controls"]):
        cpath = f"{path}.controls[{i}]"
        if c["id"] in controls:
            errors.append(f"{cpath}: duplicate control id {c['id']!r}")
        controls[c["id"]] = c
        if c["min"] > c["max"]:
            errors.append(f"{cpath}: min is greater than max")
        if c.get("shape") and not c["slider"]:
            errors.append(f"{cpath}.shape: only a slider is a shape slider")
    for i, c in enumerate(obj["controls"]):
        for j, inp in enumerate(c["inputs"]):
            ipath = f"{path}.controls[{i}].inputs[{j}]"
            src = inp["source"]
            keys = set(src) & set(RECORDS["InputSource"])  # readers ignore unknown fields
            if "control" in src:
                if keys != {"control"}:
                    errors.append(f"{ipath}.source: a control source has no bone, channel or axis")
                elif src["control"] not in controls:
                    errors.append(f"{ipath}.source: {src['control']!r} is not a control of the object")
            elif keys != {"bone", "channel", "axis"}:
                errors.append(f"{ipath}.source: needs either control, or bone, channel and axis")
            elif src["bone"] not in bones and obj["conform_target"] is None and \
                    src["bone"] not in ((obj.get("fitted_to") or {}).get("centers") or {}):
                # fitted: validate_package_data; fitted to a figure not in the package: its bones (rule 25)
                errors.append(f"{ipath}.source: {src['bone']!r} is not a bone")
            own, other = (("keys", "interpolation"), ("scalar", "addend"))[::1 if inp["op"] == "spline" else -1]
            if not all(k in inp for k in own) or any(k in inp for k in other):
                errors.append(f"{ipath}: {inp['op']} takes {own[0]} and {own[1]}, not {other[0]} or {other[1]}")
            elif own[0] == "keys":
                keys = inp["keys"]
                if not keys or any(b[0] <= a[0] for a, b in zip(keys, keys[1:])):
                    errors.append(f"{ipath}.keys: needs at least one key, x increasing")
    deps = None
    if len(errors) == before:
        try:
            ordered = formula.order(controls)
        except formula.FormulaError as e:
            errors.append(f"{path}.controls: {e}")
        else:
            deps = {}
            for cid in ordered:
                slider, bone = bool(controls[cid]["slider"]), False
                for inp in controls[cid]["inputs"]:
                    if "control" in inp["source"]:
                        s, b = deps[inp["source"]["control"]]
                        slider, bone = slider or s, bone or b
                    else:
                        bone = True
                deps[cid] = (slider, bone)
    seen = set()
    for key_ in ("driven_channels", "offset_channels"):
        for i, d in enumerate(obj[key_]):
            dpath = f"{path}.{key_}[{i}]"
            key = (d["bone"], d["channel"], d["axis"])
            if key in seen:
                errors.append(f"{dpath}: {d['bone']} {d['channel']} {d['axis']} appears twice in driven_channels and "
                              f"offset_channels")
            seen.add(key)
            if d["bone"] not in bones:
                errors.append(f"{dpath}.bone: {d['bone']!r} is not a bone")
            if d["control"] not in controls:
                errors.append(f"{dpath}.control: {d['control']!r} is not a control")
            elif key_ == "offset_channels" and deps is not None and deps[d["control"]][1]:
                errors.append(f"{dpath}.control: an offset channel's control reads no bone")
    seen = set()
    for i, s in enumerate(obj.get("scale_channels") or []):
        spath = f"{path}.scale_channels[{i}]"
        if s["bone"] in seen:
            errors.append(f"{spath}: {s['bone'] or 'the figure'} appears twice")
        seen.add(s["bone"])
        if s["bone"] is not None and s["bone"] not in bones:
            errors.append(f"{spath}.bone: {s['bone']!r} is not a bone")
        if s["control"] not in controls:
            errors.append(f"{spath}.control: {s['control']!r} is not a control")
        elif deps is not None and deps[s["control"]] != (True, False):
            errors.append(f"{spath}.control: a scale channel's control reads a slider and no bone")
    seen = set()
    for i, p in enumerate(obj["driven_pivots"]):
        ppath = f"{path}.driven_pivots[{i}]"
        point = p.get("point", "center")
        if (p["bone"], p["axis"], point) in seen:
            errors.append(f"{ppath}: {p['bone']} {p['axis']} {point} appears twice")
        seen.add((p["bone"], p["axis"], point))
        if p["bone"] not in bones:
            errors.append(f"{ppath}.bone: {p['bone']!r} is not a bone")
        if p["control"] not in controls:
            errors.append(f"{ppath}.control: {p['control']!r} is not a control")
        elif point == "end" and deps is not None and not deps[p["control"]][0]:
            errors.append(f"{ppath}.control: a bone end's control reads a slider")
    return deps


def validate_object(obj, strict=True, path="object"):
    errors = []
    check_record(obj, "Object", path, errors, strict)
    if not errors:
        _object_rules(obj, path, errors)
    return errors


DISPLACEMENT_FIELDS = ("material", "displacement_min", "displacement_max", "detail_level")
MAX_DETAIL_LEVEL = 12  # the most Daz's "SubD Displacement Level" takes (DS 6.26, Iray Uber)


CLOTHING_FIELDS = ("projection", "saved_path")
CLOTHING_OPTIONAL = ("smoothing", "face_groups", "content_type")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
CONTENT_TYPE_PATTERN = re.compile(r"^Follower/Wardrobe(/[A-Za-z0-9][A-Za-z0-9 \-]*)*$")


def _inside(path, folder):
    p, f = path.replace("\\", "/").lower(), folder.replace("\\", "/").rstrip("/").lower()
    return p.startswith(f + "/") and "/../" not in p[len(f):] + "/"


def _clothing_rules(asset, path, errors):
    """Rule 21: clothing has a projection and a saved path (inside content_dir) and names its figure, and may have
    smoothing, face_groups and a content type; other assets have none of these fields."""
    have = [k for k in CLOTHING_FIELDS + CLOTHING_OPTIONAL if k in asset]
    if asset["type"] != "clothing":
        if have:
            errors.append(f"{path}: {have[0]} is only for clothing assets")
        return
    missing = [k for k in CLOTHING_FIELDS if k not in asset]
    if missing:
        errors.append(f"{path}: a clothing asset needs {', '.join(missing)}")
        return
    if asset["target_geometry_url"] is None or asset["value"] is not None:
        errors.append(f"{path}: a clothing asset has a target_geometry_url and value null")
    if not NAME_PATTERN.match(asset["name"]):
        errors.append(f"{path}.name: a clothing name uses letters, digits and '_' only")
    if not asset["path"].lower().endswith(".duf"):
        errors.append(f"{path}.path: clothing is a .duf file")
    saved = asset["saved_path"]
    if saved is not None and (not saved.lower().endswith(".duf") or not _inside(saved, asset["content_dir"])):
        errors.append(f"{path}.saved_path: expected a .duf file inside content_dir")
    smooth = asset.get("smoothing")
    if smooth is not None:
        if not 1 <= smooth["iterations"] <= 100:
            errors.append(f"{path}.smoothing.iterations: expected 1 to 100")
        if not 0 <= smooth["collision_iterations"] <= 100 or (smooth["collide"] and smooth["collision_iterations"] < 1):
            errors.append(f"{path}.smoothing.collision_iterations: expected 0 to 100, at least 1 when collide")
    if "content_type" in asset and not CONTENT_TYPE_PATTERN.match(asset["content_type"]):
        errors.append(f"{path}.content_type: expected {CONTENT_TYPE_ROOT} or a type under it, e.g. "
                      f"{CONTENT_TYPE_ROOT}/Shirt")


# AssetEntry.shown keys: a pose preset's URL of a bone's or the figure node's channel (format/SPEC.md "DSON assets
# written by Blender to Daz")
SHOWN_URL_PATTERN = re.compile(
    r"^name://@selection(?:/[^:/?#]+)?:\?(?:(?:rotation|translation|scale)/[xyz]|scale/general)/value$")


def _shown_rule(asset, path, timeline, errors):
    """Rule 28: only a pose asset has `shown`; its keys are channel URLs, each with one value or one per frame."""
    shown = asset.get("shown")
    if shown is None:
        return
    if asset["type"] != "pose":
        errors.append(f"{path}: shown is only for pose assets")
        return
    counts = (1,) if timeline is None else (1, timeline["frame_count"])
    for url, values in shown.items():
        if not SHOWN_URL_PATTERN.match(url):
            errors.append(f"{path}.shown: {url!r} is not a bone's or the figure's channel URL")
        elif len(values) not in counts:
            errors.append(f"{path}.shown[{url!r}]: expected {' or '.join(map(str, counts))} values, got {len(values)}")


def _asset_rules(asset, path, errors):
    """Rules 20, 21 and 32: a displacement map names its figure and material and has its range and level; other assets
    have none of those fields. Clothing: see _clothing_rules. A shape preset is a .duf with no geometry URL or value."""
    _clothing_rules(asset, path, errors)
    if asset["type"] == "shape":
        if asset["target_geometry_url"] is not None or asset["value"] is not None:
            errors.append(f"{path}: a shape asset has target_geometry_url and value null")
        if not asset["path"].lower().endswith(".duf"):
            errors.append(f"{path}.path: a shape preset is a .duf file")
    have = [k for k in DISPLACEMENT_FIELDS if k in asset]
    if asset["type"] != "displacement":
        if have:
            errors.append(f"{path}: {have[0]} is only for displacement assets")
        return
    missing = [k for k in DISPLACEMENT_FIELDS if k not in asset]
    if missing:
        errors.append(f"{path}: a displacement asset needs {', '.join(missing)}")
        return
    if asset["target_geometry_url"] is None or asset["value"] is not None:
        errors.append(f"{path}: a displacement asset has a target_geometry_url and value null")
    if not asset["path"].lower().endswith(".png"):
        errors.append(f"{path}.path: a displacement map is a .png file")
    if not asset["displacement_min"] < asset["displacement_max"]:
        errors.append(f"{path}: displacement_min must be less than displacement_max")
    if not 1 <= asset["detail_level"] <= MAX_DETAIL_LEVEL:
        errors.append(f"{path}.detail_level: expected 1 to {MAX_DETAIL_LEVEL}")


def validate_manifest(manifest, strict=True):
    """Table checks plus rules 1-3, 20, 21, 24, 28, 32, the timeline's part of 22 and 30 but the parent's bones,
    which need only the manifest."""
    errors = []
    check_record(manifest, "Manifest", "", errors, strict)
    if errors:
        return errors
    if not is_compatible(manifest["format_version"]):
        errors.append(f"format_version: {manifest['format_version']!r} is not readable by {FORMAT_VERSION}")
    if not CREATED_PATTERN.match(manifest["created"]):
        errors.append("created: expected UTC ISO 8601 time ending in Z")
    if manifest["direction"] == "daz_to_blender":
        if not (manifest["objects"] or manifest.get("cameras") or manifest.get("lights")
                or manifest.get("environment")):
            errors.append("objects: daz_to_blender needs at least one object, camera, light or an environment")
        if manifest["assets"]:
            errors.append("assets: must be empty for daz_to_blender")
    elif not manifest["assets"] and not manifest.get("cameras"):
        errors.append("assets: blender_to_daz needs at least one asset or camera")
    timeline = manifest.get("timeline")
    if timeline is not None:  # rule 22, the timeline itself
        if not timeline["fps"] > 0:
            errors.append("timeline.fps: must be positive")
        if timeline["frame_count"] < 1:
            errors.append("timeline.frame_count: must be at least 1")
        if manifest["direction"] == "blender_to_daz" and timeline["start_frame"] < 0:
            errors.append("timeline.start_frame: Daz Studio's timeline starts at frame 0")
    dirs = manifest.get("content_dirs")
    if dirs is not None:  # rule 24
        if manifest["direction"] != "daz_to_blender":
            errors.append("content_dirs: only a daz_to_blender package lists Daz Studio's content directories")
        for i, d in enumerate(dirs):
            if not ABSOLUTE_PATH_PATTERN.match(d) or "\\" in d:
                errors.append(f"content_dirs[{i}]: expected an absolute path using '/', got {d!r}")
            elif d in dirs[:i]:
                errors.append(f"content_dirs[{i}]: {d!r} is listed twice")
    for i, asset in enumerate(manifest["assets"]):
        _asset_rules(asset, f"assets[{i}]", errors)
        _shown_rule(asset, f"assets[{i}]", timeline, errors)
    ids = set()
    for i, entry in enumerate(manifest["objects"]):
        oid = entry["id"]
        if not ID_PATTERN.match(oid) or oid in (".", ".."):
            errors.append(f"objects[{i}].id: {oid!r} may use only letters, digits, '_', '-', '.'")
        if oid in ids:
            errors.append(f"objects[{i}].id: duplicate id {oid!r}")
        ids.add(oid)
        if entry["file"] != f"objects/{oid}.json":
            errors.append(f"objects[{i}].file: must be 'objects/{oid}.json'")
    _camera_rules(manifest, ids, timeline, errors)
    _light_rules(manifest, ids, errors)
    return errors


def _camera_rules(manifest, object_ids, timeline, errors):
    """Rule 30 but the parent's bones (validate_package_data)."""
    cameras = manifest.get("cameras")
    if cameras is None:
        return
    to_daz = manifest["direction"] == "blender_to_daz"
    seen = set()
    for i, cam in enumerate(cameras):
        path = f"cameras[{i}]"
        cid = cam["id"]
        if not ID_PATTERN.match(cid) or cid in (".", ".."):
            errors.append(f"{path}.id: {cid!r} may use only letters, digits, '_', '-', '.'")
        if cid in seen or cid in object_ids:
            errors.append(f"{path}.id: duplicate id {cid!r}")
        seen.add(cid)
        if not cam["name"]:
            errors.append(f"{path}.name: must not be empty")
        if to_daz and cam["parent"] is not None:
            errors.append(f"{path}.parent: a blender_to_daz camera has none (its world_matrix places it)")
        elif cam["parent"] is not None and cam["parent"] not in object_ids:
            errors.append(f"{path}.parent: {cam['parent']!r} is not an object in the package")
        if cam.get("parent_bone") is not None and cam["parent"] is None:
            errors.append(f"{path}.parent_bone: needs a parent")
        for key in ("focal_length", "frame_width", "focal_distance", "f_stop"):
            if not cam[key] > 0:
                errors.append(f"{path}.{key}: must be positive")
        size = cam["render_size"]
        if len(size) != 2 or any(v < 1 for v in size):
            errors.append(f"{path}.render_size: expected two integers of at least 1")
        if cam["aperture_blades"] < 0:
            errors.append(f"{path}.aperture_blades: must not be negative")
        anim = cam.get("animation")
        if anim is None:
            continue
        if timeline is None:
            errors.append(f"{path}.animation: the manifest has no timeline")
            continue
        counts = (1, timeline["frame_count"])
        for key in ("world_matrices", "focal_length", "focal_distance", "f_stop"):
            if len(anim[key]) not in counts:
                errors.append(f"{path}.animation.{key}: {len(anim[key])} entries for {timeline['frame_count']} "
                              f"frames")
        for key in ("focal_length", "focal_distance", "f_stop"):
            if any(not v > 0 for v in anim[key]):
                errors.append(f"{path}.animation.{key}: values must be positive")
    if sum(1 for cam in cameras if cam["active"]) > 1:
        errors.append("cameras: more than one is active")


def _light_rules(manifest, object_ids, errors):
    """Rule 31 but the parent's bones (validate_package_data)."""
    lights = manifest.get("lights") or []
    for key in ("lights", "environment", "tone_mapping"):
        if manifest.get(key) and manifest["direction"] != "daz_to_blender":
            errors.append(f"{key}: only a daz_to_blender package carries it")
    taken = set(object_ids) | {cam["id"] for cam in manifest.get("cameras") or []}
    seen = set()
    for i, light in enumerate(lights):
        path = f"lights[{i}]"
        lid = light["id"]
        if not ID_PATTERN.match(lid) or lid in (".", ".."):
            errors.append(f"{path}.id: {lid!r} may use only letters, digits, '_', '-', '.'")
        if lid in seen or lid in taken:
            errors.append(f"{path}.id: duplicate id {lid!r}")
        seen.add(lid)
        if light["parent"] is not None and light["parent"] not in object_ids:
            errors.append(f"{path}.parent: {light['parent']!r} is not an object in the package")
        if light.get("parent_bone") is not None and light["parent"] is None:
            errors.append(f"{path}.parent_bone: needs a parent")
        for key in ("intensity", "intensity_scale", "flux", "width", "height"):
            if light[key] < 0:
                errors.append(f"{path}.{key}: must not be negative")
        if not light["temperature"] > 0:
            errors.append(f"{path}.temperature: must be positive")
        if any(c < 0 for c in light["color"]):
            errors.append(f"{path}.color: channels must not be negative")
        spot = ("spread_angle", "beam_exponent")
        if light["kind"] == "spot":
            for key in spot:
                if light.get(key) is None:
                    errors.append(f"{path}.{key}: a spot light needs it")
            if light.get("spread_angle") is not None and not 0 <= light["spread_angle"] <= 180:
                errors.append(f"{path}.spread_angle: expected 0-180 degrees")
        elif any(light.get(key) is not None for key in spot):
            errors.append(f"{path}: spread_angle and beam_exponent are for spot lights")
        problem = image_path_problem(light.get("ies"))
        if problem:
            errors.append(f"{path}.ies: {problem}")
    env = manifest.get("environment")
    if env:
        problem = image_path_problem(env["map"])
        if problem:
            errors.append(f"environment.map: {problem}")
        if env["intensity"] < 0 or any(c < 0 for c in env["tint"]):
            errors.append("environment: intensity and tint must not be negative")
        sky = env["sun_sky"]
        if not -90 <= sky["latitude"] <= 90 or not -180 <= sky["longitude"] <= 180:
            errors.append("environment.sun_sky: latitude must be within -90..90, longitude -180..180")
        if not 0 <= sky["time"] < 86400 or sky["day"] < 0 or sky["multiplier"] < 0 or sky["haze"] < 0 or \
                sky.get("sun_disk_intensity", 1.0) < 0:
            errors.append("environment.sun_sky: time must be within 0..86399 seconds; day, multiplier, haze and "
                          "sun_disk_intensity not negative")
    tm = manifest.get("tone_mapping")
    if tm:
        for key in ("shutter_speed", "f_stop", "cm2_factor", "gamma"):
            if not tm[key] > 0:
                errors.append(f"tone_mapping.{key}: must be positive")
        if tm["film_iso"] < 0:
            errors.append("tone_mapping.film_iso: must not be negative")


def validate_package_data(manifest, objects, strict=True):
    """Validate a manifest and its Object records (dict id -> Object). Returns a list of error strings."""
    errors = validate_manifest(manifest, strict)
    if errors:
        return errors
    types = {e["id"]: e["type"] for e in manifest["objects"]}
    valid = set()
    for i, entry in enumerate(manifest["objects"]):
        oid = entry["id"]
        if oid not in objects:
            errors.append(f"objects[{i}]: file {entry['file']} is missing")
            continue
        obj = objects[oid]
        path = f"objects/{oid}"
        obj_errors = validate_object(obj, strict, path)
        errors.extend(obj_errors)
        if obj_errors:
            continue
        valid.add(oid)
        if obj["id"] != oid or obj["type"] != entry["type"]:
            errors.append(f"{path}: id/type differ from the manifest entry")
        for key in ("parent", "conform_target"):
            ref = obj[key]
            if ref is None:
                continue
            if ref == oid:
                errors.append(f"{path}.{key}: an object cannot refer to itself")
            elif ref not in types:
                errors.append(f"{path}.{key}: {ref!r} is not an object in the package")
            elif key == "conform_target" and types[ref] != "figure":
                errors.append(f"{path}.conform_target: {ref!r} is not a figure")
    for key in ("cameras", "lights"):  # rules 30 and 31, the parent's bones
        for i, rec in enumerate(manifest.get(key) or []):
            bone, parent = rec.get("parent_bone"), rec["parent"]
            if bone is None or parent not in valid:
                continue
            if types[parent] != "figure":
                errors.append(f"{key}[{i}].parent_bone: {parent!r} is not a figure")
            elif bone not in {b["name"] for b in objects[parent]["skeleton"]}:
                errors.append(f"{key}[{i}].parent_bone: {bone!r} is not a bone of {parent!r}")
    updates = sum(1 for oid in valid if objects[oid].get("update") is not None)
    if 0 < updates < len(valid):  # rule 26, all or none
        errors.append(f"objects: {updates} of {len(valid)} objects are updates; a package with an update holds "
                      f"updates only")
    for key in ("cameras", "lights", "environment", "tone_mapping"):  # rule 26, updates only
        if updates and manifest.get(key):
            errors.append(f"{key}: a package with updates holds no {key.replace('_', ' ')}")
    kinds = sorted({objects[oid]["update"] for oid in valid if objects[oid].get("update") is not None})
    if len(kinds) > 1:  # rule 26, one kind
        errors.append(f"objects: updates of kinds {', '.join(kinds)}; a package holds one kind")
    for i, entry in enumerate(manifest["objects"]):  # rule 13, followers
        obj = objects.get(entry["id"])
        target = objects.get(obj["conform_target"]) if isinstance(obj, dict) and obj.get("conform_target") else None
        if not isinstance(target, dict) or not isinstance(target.get("morphs"), list):
            continue
        names = {m.get("name") for m in target["morphs"] if isinstance(m, dict)}
        for j, morph in enumerate(obj.get("morphs") or []):
            if isinstance(morph, dict) and morph.get("kind") in ("corrective", "expression") \
                    and morph.get("control") is None \
                    and morph.get("name") not in names:
                errors.append(f"objects/{entry['id']}.morphs[{j}].control: none, and {obj['conform_target']!r} has no "
                              f"morph {morph.get('name')!r} to follow")
    for oid in sorted(valid):  # rule 12, a fitted object's bone sources: its bones or its targets'
        obj = objects[oid]
        if obj["type"] != "figure" or obj["conform_target"] is None:
            continue
        bones, seen, ref = set(), {oid}, oid
        while ref in objects and isinstance(objects[ref], dict):
            bones.update(b.get("name") for b in objects[ref].get("skeleton") or [] if isinstance(b, dict))
            ref = objects[ref].get("conform_target")
            if ref in seen:
                break
            seen.add(ref)
        for i, c in enumerate(obj["controls"]):
            for j, inp in enumerate(c["inputs"]):
                name = inp["source"].get("bone")
                if name is not None and name not in bones:
                    errors.append(f"objects/{oid}.controls[{i}].inputs[{j}].source: {name!r} is not a bone of the "
                                  f"object or of the figures it is fitted to")
    for oid in sorted(valid):  # rule 16, the target side
        obj = objects[oid]
        target = obj.get("conform_target")
        if obj.get("graft") is not None and target in valid:
            _graft_target_rules(obj, objects[target], f"objects/{oid}", errors)
        if obj.get("shell") is not None:  # rule 17, the target side
            ref = obj["shell"]["target"]
            if ref in objects and ref not in valid:
                continue
            _shell_target_rules(obj, objects, f"objects/{oid}", errors)
        surface = (obj.get("strands") or {}).get("surface")
        if surface is not None:  # rule 18, the surface side
            if surface not in objects:
                errors.append(f"objects/{oid}.strands.surface: {surface!r} is not an object in the package")
            elif surface in valid and not objects[surface]["mesh"]["faces"]:
                errors.append(f"objects/{oid}.strands.surface: {surface!r} has no faces")
        if obj.get("fitted_to") is not None and manifest["direction"] != "daz_to_blender":  # rule 25, the direction
            errors.append(f"objects/{oid}.fitted_to: only a daz_to_blender package carries it")
        if obj.get("update") is not None and manifest["direction"] != "daz_to_blender":  # rule 26, the direction
            errors.append(f"objects/{oid}.update: only a daz_to_blender package carries updates")
        cache = obj.get("cache")
        if cache is not None:  # rule 23, the timeline
            timeline = manifest.get("timeline")
            if manifest["direction"] != "daz_to_blender":
                errors.append(f"objects/{oid}.cache: only a daz_to_blender package carries vertex caches")
            elif timeline is None:
                errors.append(f"objects/{oid}.cache: the manifest has no timeline")
            elif cache["frame_count"] != timeline["frame_count"]:
                errors.append(f"objects/{oid}.cache.frame_count: {cache['frame_count']} for "
                              f"{timeline['frame_count']} frames")
        anim = obj.get("animation")
        if anim is not None:  # rule 22, the frame counts
            timeline = manifest.get("timeline")
            if timeline is None:
                errors.append(f"objects/{oid}.animation: the manifest has no timeline")
                continue
            counts = (1, timeline["frame_count"])
            if len(anim["world_matrices"]) not in counts:
                errors.append(f"objects/{oid}.animation.world_matrices: {len(anim['world_matrices'])} entries for "
                              f"{timeline['frame_count']} frames")
            for i, ch in enumerate(anim["channels"]):
                if len(ch["values"]) not in counts:
                    errors.append(f"objects/{oid}.animation.channels[{i}].values: {len(ch['values'])} entries for "
                                  f"{timeline['frame_count']} frames")
    return errors


def validate_mailbox_message(message, record, strict=True):
    """Table checks plus rule 15 for a MailboxPresence, MailboxRequest or MailboxReply. Returns error strings."""
    if record not in MAILBOX_RECORDS:
        raise ValueError(f"not a mailbox record: {record}")
    errors = []
    check_record(message, record, "", errors, strict)
    if errors:
        return errors
    if not is_compatible(message["format_version"], MAILBOX_VERSION):
        errors.append(f"format_version: {message['format_version']!r} is not readable by {MAILBOX_VERSION}")
    for key in ("created", "started", "updated"):
        if key in message and not CREATED_PATTERN.match(message[key]):
            errors.append(f"{key}: expected UTC ISO 8601 time ending in Z")
    if "id" in message and (not ID_PATTERN.match(message["id"]) or message["id"] in (".", "..")):
        errors.append(f"id: {message['id']!r} may use only letters, digits, '_', '-', '.'")
    if "pid" in message and message["pid"] <= 0:
        errors.append("pid: must be positive")
    if record == "MailboxRequest":
        m = message["manifest"]
        if "\\" in m or not ABSOLUTE_PATH_PATTERN.match(m) or not m.endswith("/manifest.json"):
            errors.append("manifest: expected an absolute path with '/' ending in /manifest.json")
    return errors
