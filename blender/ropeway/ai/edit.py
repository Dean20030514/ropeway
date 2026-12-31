# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender's scene-changing tools of plan item 4b (spec/SERVER.md rules B6 to B10), run by listen.py on Blender's
main thread inside the context override of B2.

Each tool checks everything it was given before it changes anything, changes the scene as one undo step named
"Ropeway <tool>" (B6), and takes back what it did when a change fails part-way, so a failed call leaves the
scene as it was and adds no undo step. They need Object Mode: in Edit or Sculpt mode Blender keeps the edited data
apart, and its undo steps there are of another kind.
"""

import math
import re

import bmesh
import bpy
import mathutils

from . import ToolError, sliders, tools, values
from ..dbb_format import calls

num, vec, clip, find_object, invalid = tools.num, tools.vec, tools.clip, tools.find_object, tools.invalid

MESHES = {"cube": "Cube", "uv_sphere": "Sphere", "ico_sphere": "Icosphere", "cylinder": "Cylinder", "cone": "Cone",
          "plane": "Plane", "monkey": "Suzanne"}
LIGHTS = {"point_light": ("POINT", "Point", 10.0), "sun_light": ("SUN", "Sun", 1.0),
          "spot_light": ("SPOT", "Spot", 10.0), "area_light": ("AREA", "Area", 10.0)}  # the Add menu's powers
KINDS = tuple(MESHES) + ("empty", "camera") + tuple(LIGHTS)  # = spec/tools-blender.json
RENAME_KINDS = {"object": "objects", "mesh": "meshes", "curve": "curves", "armature": "armatures",
                "camera": "cameras", "light": "lights", "material": "materials", "collection": "collections",
                "image": "images", "node_group": "node_groups", "action": "actions", "world": "worlds"}
SOCKETS = {"base_color": "Base Color", "metallic": "Metallic", "roughness": "Roughness", "alpha": "Alpha",
           "emission_color": "Emission Color", "emission_strength": "Emission Strength"}
MATERIAL_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META", "VOLUME", "POINTCLOUD", "CURVES"}
KEY = re.compile(r"""\[("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')\]""")  # a name in a property path: ["l_hand"]


def need_object_mode():
    mode = bpy.context.mode
    if mode != "OBJECT":
        raise ToolError("failed", f"Blender is in mode {mode}: this tool needs Object Mode (the user can leave "
                                  "Edit Mode with Tab)")


def done(tool, out):
    tools.push_undo(f"Ropeway {tool}")
    return tools.reply(out)


def degrees(euler):
    return [num(math.degrees(a)) for a in euler]


def editable(block, what):
    """B6: data linked from another file cannot be changed here."""
    if block is not None and getattr(block, "library", None) is not None:
        raise invalid(f"{what} is linked from {clip(block.library.filepath, tools.MAX_PATH)}: it cannot be changed "
                      "in this file")


def find_collection(scene, name):
    found = [scene.collection] + list(scene.collection.children_recursive)
    exact = [c for c in found if c.name == name]
    if not exact:
        exact = [c for c in found if c.name.casefold() == name.casefold()]
    if len(exact) == 1:
        return exact[0]
    names = ", ".join(c.name for c in found[:10])
    raise invalid(f"no collection named {name!r} in scene {scene.name!r}; its collections: {names}")


def middle(points):
    """The middle of the world box of `points`, and the box's size."""
    low = mathutils.Vector([min(p[i] for p in points) for i in range(3)])
    high = mathutils.Vector([max(p[i] for p in points) for i in range(3)])
    return (low + high) / 2.0, high - low


def aim(obj, point):
    """Turn `obj` so its -Z axis (where cameras and lights point) looks at `point`, Y up; location and scale stay."""
    world = obj.matrix_world
    location = world.translation.copy()
    direction = point - location
    if direction.length < 1e-6:
        raise invalid(f"{obj.name!r} is at the point it should aim at")
    turn = direction.to_track_quat("-Z", "Y").to_matrix().to_4x4()
    scale = mathutils.Matrix.Diagonal(world.to_scale().to_4d())
    obj.matrix_world = mathutils.Matrix.Translation(location) @ turn @ scale


def object_row(obj):
    """What the model needs about an object it just made or moved (B7): names, place, size."""
    world = obj.matrix_world
    out = {"name": obj.name, "type": obj.type, "data": obj.data.name if obj.data is not None else None,
           "collections": [c.name for c in obj.users_collection], "parent": obj.parent.name if obj.parent else None,
           "location": vec(world.translation), "rotation_degrees": degrees(world.to_euler()),
           "dimensions": vec(obj.dimensions)}
    if obj.type in tools.GEOMETRY:
        out["bounding_box"] = tools.bounding_box(obj)
    if obj.type == "LIGHT":
        out["light"] = {"type": obj.data.type, "energy": num(obj.data.energy), "color": vec(obj.data.color)}
    if obj.type == "CAMERA":
        out["camera"] = {"lens": num(obj.data.lens), "type": obj.data.type}
    return out


# ---------------------------------------------------------------- create_object (B7)

def build_mesh(kind, name, size):
    """The mesh the Add menu makes for `kind` at `size` (its default 2), with a UV map."""
    bm = bmesh.new()
    try:
        bm.loops.layers.uv.new("UVMap")
        r = size / 2.0
        if kind == "cube":
            bmesh.ops.create_cube(bm, size=size, calc_uvs=True)
        elif kind == "uv_sphere":
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r, calc_uvs=True)
        elif kind == "ico_sphere":
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r, calc_uvs=True)
        elif kind in ("cylinder", "cone"):
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=r,
                                  radius2=r if kind == "cylinder" else 0.0, depth=size, calc_uvs=True)
        elif kind == "plane":
            bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=r, calc_uvs=True)
        else:
            bmesh.ops.create_monkey(bm, matrix=mathutils.Matrix.Scale(r, 4), calc_uvs=True)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return mesh


def create_object(call):
    a = call.arguments
    need_object_mode()
    context = bpy.context
    scene, layer = context.scene, context.view_layer
    kind = a["kind"]
    if kind not in KINDS:
        raise invalid(f"unknown kind {kind!r}")
    name = a.get("name") or (MESHES.get(kind) or LIGHTS.get(kind, (None, None))[1] or kind.capitalize())
    collection = find_collection(scene, a["collection"]) if "collection" in a else \
        layer.active_layer_collection.collection
    editable(collection, f"collection {collection.name!r}")
    parent = find_object(scene, a["parent"]) if "parent" in a else None
    target = find_object(scene, a["aim_at"]) if "aim_at" in a else None
    if target is not None and kind in MESHES:
        raise invalid("aim_at is for cameras, lights and empties")
    if target is not None and "rotation_degrees" in a:
        raise invalid("give rotation_degrees or aim_at, not both")
    for key, allowed in (("energy", tuple(LIGHTS)), ("color", tuple(LIGHTS)), ("lens", ("camera",))):
        if key in a and kind not in allowed:
            raise invalid(f"{key} is only for {', '.join(allowed)}")
    if "size" in a and kind not in MESHES and kind != "empty":
        raise invalid("size is only for meshes and empties")
    size = float(a.get("size", 2.0))
    location = mathutils.Vector(a["location"]) if "location" in a else scene.cursor.location.copy()
    notes = []
    if target is not None:
        points, measured = tools.measure(target)
        look_at = middle(points)[0]
        if (look_at - location).length < 1e-6:
            raise invalid(f"the new object would be at the centre of {target.name!r}, which it should aim at")
        if measured:
            notes.append(f"{target.name!r} was measured by {measured}")

    made, old_camera = [], scene.camera
    try:
        if kind in MESHES:
            data = build_mesh(kind, name, size)
        elif kind == "camera":
            data = bpy.data.cameras.new(name)
            if "lens" in a:
                data.lens = a["lens"]
        elif kind in LIGHTS:
            light_type, _, power = LIGHTS[kind]
            data = bpy.data.lights.new(name, light_type)
            data.energy = a.get("energy", power)
            if "color" in a:
                data.color = a["color"]
        else:
            data = None
        if data is not None:
            made.append(data)
        obj = bpy.data.objects.new(name, data)
        made.append(obj)
        if kind == "empty":
            obj.empty_display_type = "PLAIN_AXES"
            obj.empty_display_size = size / 2.0
        collection.objects.link(obj)
        obj.location = location
        if "rotation_degrees" in a:
            obj.rotation_euler = [math.radians(d) for d in a["rotation_degrees"]]
        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse = parent.matrix_world.inverted()  # location stays a world position
        layer.update()
        if target is not None:
            aim(obj, look_at)
            layer.update()
        if kind == "camera" and old_camera is None:
            scene.camera = obj
            notes.append("the scene had no camera: this is its camera now")
        if obj.name in layer.objects:
            for other in layer.objects:
                if other.select_get():
                    other.select_set(False)
            obj.select_set(True)
            layer.objects.active = obj
        else:
            notes.append(f"collection {collection.name!r} is excluded from view layer {layer.name!r}: the object "
                         "is not shown")
    except Exception:
        scene.camera = old_camera
        for block in reversed(made):  # take back what was made: the call changes nothing when it fails
            if isinstance(block, bpy.types.Object):
                bpy.data.objects.remove(block)
            elif isinstance(block, bpy.types.Mesh):
                bpy.data.meshes.remove(block)
            elif isinstance(block, bpy.types.Camera):
                bpy.data.cameras.remove(block)
            elif isinstance(block, bpy.types.Light):
                bpy.data.lights.remove(block)
        raise
    out = object_row(obj)
    out["kind"] = kind
    if obj.name != name:
        notes.append(f"{name!r} was taken: Blender named it {obj.name!r}")
    if notes:
        out["notes"] = notes
    return done("create_object", out)


# ---------------------------------------------------------------- set_properties (B8)

def split_path(owner, path):
    """'modifiers["A.B"].levels' -> ('modifiers["A.B"]', 'levels', None); 'location[2]' -> ('', 'location', 2)."""
    try:
        return calls.split_path(path)
    except ValueError as e:
        raise invalid(f"{e}{sliders.hint(owner, path)}") from None


def missing_name(owner, head):
    """The end of the refusal of a path that leads nowhere: the first name in brackets that its collection does not
    have (a bone, a shape key, a modifier), and those to use instead (B3); "" when it is something else."""
    for m in KEY.finditer(head):
        key, collection = re.sub(r"\\(.)", r"\1", m[1][1:-1]), head[:m.start()]
        try:
            names = list(owner.path_resolve(collection).keys())
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            return ""
        if key not in names:
            return f"; {collection} has no {key!r}{tools.instead(key, names)}"
    return ""


def struct_at(where, owner, head):
    """The struct a property path's head names (B8, B19): `owner` itself when there is none."""
    try:
        struct = owner.path_resolve(head) if head else owner
    except (ValueError, TypeError, KeyError, IndexError):
        raise invalid(f"{where}: {head!r} is not found{missing_name(owner, head)}") from None
    if not isinstance(struct, bpy.types.bpy_struct):
        raise invalid(f"{where}: {head!r} is a value, not something with properties")
    return struct


def after_degrees(prop, after):
    """A rotation's new value in degrees (B8, B19); None for other properties."""
    if prop.unit != "ROTATION" or prop.type != "FLOAT":
        return None
    return degrees(after) if isinstance(after, list) else num(math.degrees(after))


def clamped(prop, requested, after):
    """Whether a number property got another value than the one asked for: Blender applied its limits (B8, B19)."""
    if prop.type not in ("INT", "FLOAT"):
        return False
    want = requested if isinstance(requested, list) else [requested]
    got = after if isinstance(after, list) else [after]
    return any(abs(w - g) > 1e-4 * max(1.0, abs(w)) for w, g in zip(want, got))


def anim_curve(slider):
    """The F-curve that keys a slider, or None."""
    from . import anim  # it imports this module
    return anim.find_curve(slider.rig, slider.path, 0)


def placement(obj):
    """Where an object is as its own values say it, for put_placement: a matrix brings back other ones (10 degrees for
    370), and only for the rotation mode in use (B6)."""
    return list(obj.location), values.rotations(obj), list(obj.scale)


def put_placement(obj, kept):
    obj.location, obj.scale = kept[0], kept[2]
    values.put_rotations(obj, kept[1])


def near(a, b):
    """Whether two matrices are the same but for rounding: 0.1 mm for what is up to a metre away, more beyond."""
    pairs = [(x, y) for row, other in zip(a, b) for x, y in zip(row, other)]
    return max(abs(x - y) for x, y in pairs) <= 1e-4 * max(1.0, *(abs(y) for _, y in pairs))


class Change:
    """One checked change of set_properties: reads, applies and takes back its value. `modes`: the rotation modes the
    changes before it set, by the pointer of the object or bone. A value of set_keyframes (`keying`) is one too:
    anim.Item looks once for all of an item's values whether they would take effect."""

    def __init__(self, where, owner, path, value, slider=None, keying=False, modes=None):
        self.where, self.owner, self.path, self.value = where, owner, path, value
        self.special = path if isinstance(owner, bpy.types.Object) and path in ("parent", "hide") else None
        self.prop = self.struct = self.name = self.index = self.note = None
        self.length = 0
        self.slider = None if self.special else slider or sliders.resolve(where, owner, path)
        if self.special:
            self._check_special()
        elif self.slider:  # B23
            self.owner = self.struct = self.slider.rig
            self.prop = self.slider
            editable(self.owner, f"object {self.owner.name!r}")
            sliders.check(self.slider, where, value)
        else:
            self._check_rna()
            if not keying:
                self._check_effect({} if modes is None else modes)
        self.old = self.read_all()

    def fail(self, message):
        return invalid(f"{self.where}: {message}")

    def _check_special(self):
        obj = self.owner
        editable(obj, f"object {obj.name!r}")
        if self.special == "hide":
            if not isinstance(self.value, bool):
                raise self.fail("hide takes true or false")
            return
        if self.value is None:
            self.target = None
            return
        if not isinstance(self.value, str):
            raise self.fail("parent takes an object's name or null")
        self.target = find_object(bpy.context.scene, self.value)
        p = self.target
        while p is not None:
            if p == obj:
                raise self.fail(f"{self.target.name!r} is {obj.name!r} or one of its children")
            p = p.parent

    def _check_rna(self):
        head, name, self.index = split_path(self.owner, self.path)
        struct = struct_at(self.where, self.owner, head)
        prop = values.settable(self.where, struct, name, sliders.hint(struct, self.path),
                               "names are changed with rename_items")
        owner_id = struct.id_data
        editable(owner_id, f"{type(owner_id).__name__} {getattr(owner_id, 'name', '')!r}")
        values.check_value(self.where, struct, prop, self.value, self.index, b8=True)
        self.struct, self.name, self.prop, self.length = struct, name, prop, values.length(struct, prop)
        # Blender checks an enum's value when it is set, against items that may depend on the context
        # (render.engine lists only BLENDER_EEVEE statically, measured 2026-12-06); its error lists the valid ones

    def _check_effect(self, modes):
        """B8: refuses a value that would show nowhere or not stay."""
        pointer = self.struct.as_pointer()
        indexes = [self.index] if self.index is not None else range(self.length or 1)
        self.note = values.check_free(self.where, self.struct, self.name, indexes, self.path, modes.get(pointer))
        if self.name == "rotation_mode":
            modes[pointer] = self.value

    def read_all(self):
        if self.special == "hide":
            return self.owner.hide_get()
        if self.special == "parent":  # all that places it: restore() needs no other object's matrix
            obj = self.owner
            return (obj.parent, obj.parent_type, obj.parent_bone, obj.matrix_parent_inverse.copy(), placement(obj))
        if self.slider:
            return self.slider.get()
        value = getattr(self.struct, self.name)
        return list(value) if self.length else value

    def read(self):
        if self.special == "parent":
            return self.owner.parent.name if self.owner.parent else None
        value = self.read_all()
        if self.index is not None:
            value = value[self.index]
        if isinstance(value, list):
            return [num(x) if isinstance(x, float) else x for x in value]
        return num(value) if isinstance(value, float) else value

    def apply(self):
        if self.special == "hide":
            self.owner.hide_set(self.value)
        elif self.special == "parent":
            bpy.context.view_layer.update()  # world matrices of what earlier changes moved
            world, held = self.owner.matrix_world.copy(), values.placed_by(self.owner)
            if held:
                self._parent_beneath(held, world)
            else:
                self.owner.parent = self.target
                self.owner.matrix_world = world  # the object stays where it is
        elif self.slider:
            self.slider.set(self.value)
        elif self.index is not None:
            getattr(self.struct, self.name)[self.index] = self.value
        else:
            setattr(self.struct, self.name, self.value)

    def _parent_beneath(self, held, world):
        """B8: `parent` for an object whose place an animation or a driver writes (`held` says which), so that a place
        set here would be gone at the next change of frame. All it has stays as it is, and the matrix between the parent
        and the object (matrix_parent_inverse) takes up the difference, which holds at every frame when neither the
        parent it has nor the new one moves; else refused. Without a parent Blender ignores that matrix."""
        obj, old, new = self.owner, self.owner.parent, self.target
        if new == old:
            return
        why = values.carried(obj) or (values.carries(new) if new is not None else None)
        if why is None:
            above = old.matrix_world @ obj.matrix_parent_inverse if old is not None else mathutils.Matrix.Identity(4)
            if new is not None:
                try:
                    above = new.matrix_world.inverted() @ above
                except ValueError:
                    raise self.fail(f"{new.name!r} is scaled to nothing, so nothing on it can stay in place") from None
            obj.parent = new
            obj.matrix_parent_inverse = above  # after the parent, which resets it
            bpy.context.view_layer.update()
            if not near(obj.matrix_world, world):
                self.restore()
                why = f"{'without a parent' if new is None else 'there'} it would stand somewhere else"
        if why:
            raise self.fail(f"{held}, so {obj.name!r} cannot get another parent and stay in place at every frame: {why}. "
                            "That takes parents that stay where they are, or an object without animation of its own "
                            "(set_keyframes removes keys)")

    def restore(self):
        if self.special == "hide":
            self.owner.hide_set(self.old)
        elif self.special == "parent":
            obj = self.owner
            obj.parent, kind, bone, inverse, place = self.old
            if obj.parent is not None:  # Blender forgets how it was parented when the parent goes
                obj.parent_type, obj.parent_bone = kind, bone
            obj.matrix_parent_inverse = inverse
            put_placement(obj, place)
        elif self.slider:
            self.slider.set(self.old)
        else:
            setattr(self.struct, self.name, self.old)

    def report(self, before):
        out = {"object": self.owner.name if isinstance(self.owner, bpy.types.Object) else None, "path": self.path,
               "before": before, "after": self.read()}
        if self.special:
            return out
        prop = self.prop
        if self.slider:
            out["label"] = prop.label
            note = sliders.notes(prop, [self.value], bool(anim_curve(prop)))
            if note:
                out["note"] = note
            return out
        if self.note:
            out["note"] = self.note
        out["unit"] = prop.unit
        turned = after_degrees(prop, out["after"])
        if turned is not None:
            out["after_degrees"] = turned
        if clamped(prop, self.value, out["after"]):
            out.update(requested=self.value, clamped=True, min=num(prop.hard_min), max=num(prop.hard_max))
        owner_id = self.struct.id_data
        if owner_id is not None and owner_id != self.owner and getattr(owner_id, "users", 1) > 1:
            out["shared"] = f"{type(owner_id).__name__} {owner_id.name!r} has {owner_id.users} users: they all change"
        return out


def set_properties(call):
    need_object_mode()
    scene = bpy.context.scene
    changes, modes = [], {}
    for i, ch in enumerate(call.arguments["changes"]):
        where = f"changes[{i}]"
        owner = find_object(scene, ch["object"]) if ch.get("object") is not None else scene
        changes.append(Change(where, owner, ch["path"], ch["value"], modes=modes))
    turned = {ch.struct.as_pointer(): (ch.struct, values.rotations(ch.struct)) for ch in changes
              if ch.name and values.turns(ch.struct, ch.name)}  # as they are before the first change
    applied, out = [], []
    try:
        for ch in changes:
            before = ch.read()
            try:
                ch.apply()
            except (TypeError, ValueError, AttributeError) as e:
                raise invalid(f"{ch.where} ({ch.path}): {e}") from None
            applied.append(ch)
            out.append(ch.report(before))
    except Exception:
        for ch in reversed(applied):  # nothing changes when one change fails
            ch.restore()
        for struct, kept in turned.values():
            values.put_rotations(struct, kept)
        raise
    bpy.context.view_layer.update()
    return done("set_properties", {"changes": out})


# ---------------------------------------------------------------- rename_items (B9)

def rename_items(call):
    renames = call.arguments["renames"]
    dry = call.arguments.get("dry_run", False)
    limit = bpy.types.ID.bl_rna.properties["name"].length_max
    plan, seen_from, seen_to = [], set(), set()
    for i, r in enumerate(renames):
        where = f"renames[{i}]"
        kind = r.get("kind", "object")
        if kind not in RENAME_KINDS:
            raise invalid(f"{where}: unknown kind {kind!r}")
        old, new = r["from"], r["to"]
        blocks = getattr(bpy.data, RENAME_KINDS[kind])
        mine = [b for b in blocks if b.name == old and b.library is None]
        if not mine:
            if any(b.name == old for b in blocks):
                raise invalid(f"{where}: {kind} {old!r} is linked from another file: it cannot be renamed here")
            raise invalid(f"{where}: no {kind} named {old!r}{tools.instead(old, (b.name for b in blocks))}")
        if limit and len(new.encode("utf-8")) >= limit:
            raise invalid(f"{where}: {new!r} is longer than Blender's names allow ({limit - 1} bytes)")
        if (kind, old) in seen_from:
            raise invalid(f"{where}: {kind} {old!r} is renamed twice")
        if (kind, new) in seen_to:
            raise invalid(f"{where}: two renames give the name {new!r}")
        if new != old and any(b.name == new and b.library is None for b in blocks):
            raise invalid(f"{where}: another {kind} is already named {new!r} (swaps are not supported)")
        seen_from.add((kind, old))
        seen_to.add((kind, new))
        plan.append((kind, mine[0], old, new))
    out = []
    if dry:
        out = [{"kind": k, "from": o, "to": n, "status": "unchanged" if o == n else "would_rename"}
               for k, _, o, n in plan]
        return tools.reply({"dry_run": True, "renames": out, "renamed": 0})
    if not any(o != n for _, _, o, n in plan):
        out = [{"kind": k, "from": o, "to": n, "status": "unchanged"} for k, _, o, n in plan]
        return tools.reply({"dry_run": False, "renames": out, "renamed": 0})
    need_object_mode()
    done_list = []
    try:
        for kind, block, old, new in plan:
            if old == new:
                out.append({"kind": kind, "from": old, "to": new, "status": "unchanged"})
                continue
            block.rename(new, mode="NEVER")
            done_list.append((block, old))
            if block.name != new:
                raise ToolError("failed", f"Blender named {kind} {old!r} {block.name!r} instead of {new!r}")
            out.append({"kind": kind, "from": old, "to": new, "status": "renamed"})
    except Exception:
        for block, old in reversed(done_list):
            block.rename(old, mode="NEVER")
        raise
    return done("rename_items", {"dry_run": False, "renames": out, "renamed": len(done_list)})


# ---------------------------------------------------------------- set_material (B10)

def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def parse_color(value, where):
    """[r, g, b] or [r, g, b, a] as linear values, or '#rrggbb' in sRGB -> ([r, g, b] linear, alpha or None)."""
    if isinstance(value, str):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise invalid(f"{where} must be '#rrggbb'")
        return [srgb_to_linear(int(value[i:i + 2], 16) / 255.0) for i in (1, 3, 5)], None
    return [float(x) for x in value[:3]], (float(value[3]) if len(value) == 4 else None)


def principled(material):
    """The Principled BSDF on the active material output's Surface, or None (a node setup of the user's own)."""
    tree = material.node_tree
    if tree is None:
        return None
    outputs = [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"]
    out = next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)
    surface = out.inputs.get("Surface") if out is not None else None
    if surface is None or not surface.is_linked:
        return None
    node = surface.links[0].from_node
    return node if node.type == "BSDF_PRINCIPLED" else None


def socket_value(socket):
    value = socket.default_value
    return vec(value)[:3] if hasattr(value, "__len__") else num(value)


def material_settings(a):
    """B10: the Principled BSDF inputs set_material's arguments set, {argument: [r, g, b] linear or a number}."""
    settings = {}
    for key in SOCKETS:
        if key not in a:
            continue
        if key in ("base_color", "emission_color"):
            rgb, alpha = parse_color(a[key], key)
            settings[key] = rgb
            if alpha is not None:
                if key == "emission_color":
                    raise invalid("emission_color takes [r, g, b]")
                if "alpha" in a:
                    raise invalid("give the alpha in base_color or in alpha, not both")
                settings["alpha"] = alpha
        else:
            settings[key] = float(a[key])
    return settings


def material_slots(scene, a):
    """B10: (object, slot) for each of set_material's objects; slot None adds a slot."""
    plan = []
    for i, obj_name in enumerate(a.get("objects", [])):
        obj = find_object(scene, obj_name)
        if obj.type not in MATERIAL_TYPES or not hasattr(obj.data, "materials"):
            raise invalid(f"objects[{i}]: {obj.name!r} is a {obj.type.lower()}, which has no materials")
        editable(obj, f"object {obj.name!r}")
        editable(obj.data, f"the data of {obj.name!r}")
        slots = len(obj.material_slots)
        if "slot" in a:
            if a["slot"] < slots:
                slot = a["slot"]
            elif a["slot"] == slots == 0:
                slot = None
            else:
                raise invalid(f"objects[{i}]: {obj.name!r} has {slots} material slots: slot {a['slot']} does not "
                              "exist")
        elif slots == 0:
            slot = None
        elif slots == 1:
            slot = 0
        else:
            listed = ", ".join(f"{j}: {s.material.name if s.material else None}"
                               for j, s in enumerate(obj.material_slots))
            raise invalid(f"objects[{i}]: {obj.name!r} has {slots} material slots ({listed}): give slot")
        plan.append((obj, slot))
    return plan


def change_inputs(material, settings, notes, undo):
    """B10: set the Principled BSDF's inputs and the viewport display values; `undo` gets what takes each change
    back. An input that a driver or an animation holds is refused before the first is set (B8). Returns {argument:
    {before, after}}."""
    changed = {}
    node = principled(material)
    strength = node.inputs["Emission Strength"]
    if "emission_color" in settings and "emission_strength" not in settings and strength.default_value == 0.0 \
            and not strength.is_linked:
        held = values.holder(strength, "default_value")
        if held:
            notes.append(f"Emission Strength is 0 and {held}, so it was left alone: the emission colour does not show at "
                         "this frame")
        else:
            settings["emission_strength"] = 1.0
            notes.append("Emission Strength was 0, so it was set to 1 for the emission colour to show")
    for key in settings:
        where = f"material {material.name!r}, {SOCKETS[key]}"
        note = values.check_free(where, node.inputs[SOCKETS[key]], "default_value", material=material)
        if note:
            notes.append(f"{where}: {note}")
    for key, value in settings.items():
        socket = node.inputs[SOCKETS[key]]
        before, old = socket_value(socket), socket.default_value
        old = list(old) if hasattr(old, "__len__") else old
        socket.default_value = value + [1.0] if isinstance(value, list) else value
        undo.append(lambda s=socket, v=old: setattr(s, "default_value", v))
        changed[key] = {"before": before, "after": socket_value(socket)}
    # the Solid view shows the material's viewport display values: keep them in step
    old_display = (list(material.diffuse_color), material.metallic, material.roughness)
    undo.append(lambda m=material, d=old_display: (setattr(m, "diffuse_color", d[0]),
                                                   setattr(m, "metallic", d[1]),
                                                   setattr(m, "roughness", d[2])))
    display = list(material.diffuse_color)
    if "base_color" in settings:
        display[:3] = settings["base_color"]
    if "alpha" in settings:
        display[3] = settings["alpha"]
    material.diffuse_color = display
    if "metallic" in settings:
        material.metallic = settings["metallic"]
    if "roughness" in settings:
        material.roughness = settings["roughness"]
    return changed


def set_material(call):
    a = call.arguments
    need_object_mode()
    scene = bpy.context.scene
    material = tools.find_material(a["material"], required=False)
    name = material.name if material is not None else a["material"]
    settings = material_settings(a)
    if settings and material is not None:
        editable(material, f"material {name!r}")
        node = principled(material)
        if node is None:
            raise invalid(f"material {name!r} has its own node setup (no Principled BSDF on its output): it can be "
                          "assigned but not changed here")
        linked_inputs = [SOCKETS[k] for k in settings if node.inputs[SOCKETS[k]].is_linked]
        if linked_inputs:
            raise invalid(f"material {name!r}: {', '.join(linked_inputs)} come from other nodes (a texture?): "
                          "not changed")
    plan = material_slots(scene, a)

    created = material is None
    if created:
        material = bpy.data.materials.new(name)  # comes with a Principled BSDF and an output (Blender 5)
    changed, notes, undo = {}, [], []  # undo: what takes back each change if a later one fails
    try:
        if settings:
            changed = change_inputs(material, settings, notes, undo)
        assigned, shared = [], {}
        given = {}  # data that had no slot -> the one it got: objects that share it get one between them
        for obj, slot in plan:
            if slot is None and obj.data in given:
                slot = given[obj.data]
            if slot is None:
                obj.data.materials.append(material)
                undo.append(lambda o=obj: o.data.materials.pop(index=len(o.data.materials) - 1))
                slot = given[obj.data] = len(obj.material_slots) - 1
                previous, action = None, "added"
            else:
                previous = obj.material_slots[slot].material
                action = "already_assigned" if previous == material else "replaced"
                obj.material_slots[slot].material = material
                undo.append(lambda o=obj, i=slot, p=previous: setattr(o.material_slots[i], "material", p))
            assigned.append({"object": obj.name, "slot": slot, "previous": previous.name if previous else None,
                             "action": action})
            if obj.material_slots[slot].link == "DATA":
                others = [o.name for o in bpy.data.objects if o.data == obj.data and o != obj]
                if others:
                    shared[obj.name] = others[:20]
    except Exception:
        for take_back in reversed(undo):  # nothing changes when the call fails
            take_back()
        if created:
            bpy.data.materials.remove(material)
        raise
    out = {"material": material.name, "created": created, "changed": changed, "assigned": assigned,
           "users": material.users}
    if shared:
        out["shared_data"] = shared
        notes.append("these objects share their data with others, which got the material too")
    if notes:
        out["notes"] = notes
    return done("set_material", out)


# ---------------------------------------------------------------- frame_camera (B10)

def frame_camera(call):
    a = call.arguments
    need_object_mode()
    context = bpy.context
    scene, layer = context.scene, context.view_layer
    if "camera" in a:
        cam = find_object(scene, a["camera"])
    elif scene.camera is not None:
        cam = scene.camera
    else:
        raise invalid("the scene has no camera: add one with create_object, or name one")
    if cam.type not in ("CAMERA", "LIGHT", "EMPTY"):
        raise invalid(f"{cam.name!r} is a {cam.type.lower()}: give a camera (or a light or empty to aim)")
    editable(cam, f"object {cam.name!r}")
    mode = a.get("mode", "frame" if cam.type == "CAMERA" else "aim")
    if mode == "frame" and cam.type != "CAMERA":
        raise invalid(f"{cam.name!r} is not a camera: only mode aim turns it")
    if "objects" in a:
        targets = [find_object(scene, n) for n in a["objects"]]
    else:
        targets = [o for o in scene.objects if o.select_get(view_layer=layer)]
    targets = [t for t in targets if t != cam]
    if not targets:
        raise invalid("nothing to frame: name objects, or select some in Blender")
    points, measured = [], {}
    for t in targets:
        found, how = tools.measure(t)
        points += found
        if how:
            measured[t.name] = how
    mid, size = middle(points)
    if mode == "frame" and size.length < 1e-6:  # Blender's fit answers one point with a place that shows nothing
        raise invalid(f"{', '.join(repr(t.name) for t in targets[:10])} has no size to frame: name objects with "
                      "geometry, or give mode aim to turn the camera to it")
    if (mid - cam.matrix_world.translation).length < 1e-6:
        raise invalid(f"{cam.name!r} is at the centre of what it should look at")
    set_scene = a.get("set_scene_camera", cam.type == "CAMERA")
    if set_scene and cam.type != "CAMERA":
        raise invalid("only a camera can be the scene camera")
    fitted = mode == "frame" and cam.data.type == "ORTHO"
    if fitted:
        editable(cam.data, f"camera data {cam.data.name!r}")
    aimed = [values.shown_rotation(cam.rotation_mode)] + (["location"] if mode == "frame" else [])
    sets = [(cam, name) for name in aimed] + ([(cam.data, "ortho_scale")] if fitted else [])
    held = [values.check_free(repr(cam.name), struct, name) for struct, name in sets]
    before = {"location": vec(cam.matrix_world.translation), "rotation_degrees": degrees(cam.matrix_world.to_euler()),
              "scene_camera": scene.camera.name if scene.camera else None}
    old_place, old_camera = placement(cam), scene.camera
    old_scale = cam.data.ortho_scale if cam.type == "CAMERA" else None
    try:
        aim(cam, mid)
        layer.update()
        if mode == "frame":
            k = 1.0 + a.get("margin", 0.05)
            grown = [mid + (p - mid) * k for p in points]
            flat = [x for p in grown for x in p]
            location, scale = cam.camera_fit_coords(context.evaluated_depsgraph_get(), flat)
            world = cam.matrix_world.copy()
            world.translation = location
            cam.matrix_world = world
            if fitted:
                cam.data.ortho_scale = scale
        if set_scene:
            scene.camera = cam
        layer.update()
    except Exception:
        put_placement(cam, old_place)
        scene.camera = old_camera
        if old_scale is not None:
            cam.data.ortho_scale = old_scale
        raise
    viewed = False
    if set_scene:
        found = tools.view3d()
        if found is not None:  # B10: the viewport is UI, not scene data: outside the undo step
            found[1].spaces.active.region_3d.view_perspective = "CAMERA"
            viewed = True
    out = {"camera": cam.name, "mode": mode, "objects": [t.name for t in targets][:50], "centre": vec(mid),
           "size": vec(size), "before": before,
           "after": {"location": vec(cam.matrix_world.translation),
                     "rotation_degrees": degrees(cam.matrix_world.to_euler()),
                     "scene_camera": scene.camera.name if scene.camera else None},
           "viewport_looks_through": viewed}
    if measured:
        out["measured"] = measured
    if cam.type == "CAMERA" and cam.data.type == "ORTHO":
        out["ortho_scale"] = num(cam.data.ortho_scale)
    if any(held):
        out["notes"] = [note for note in held if note]
    return done("frame_camera", out)
