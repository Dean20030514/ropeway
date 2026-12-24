# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""set_modifiers (protocol/SPEC.md rule B20), run by listen.py on Blender's main thread inside the context override
of B2.

Every change is checked against the object's modifier stack as it will be when its turn comes, before anything
changes; then they are made in order. When one fails, those before it are taken back in reverse: an added modifier
is removed, a setting gets its old value, a move goes back. Removed modifiers stay in the stack, switched off, until
every change has worked, so that a failure can switch them back on. An apply that other changes follow keeps a copy
of the mesh and of the modifier (Blender's modifier_copy, which copies bind data too) until the call ends; the last
change needs neither, since nothing can fail after it.

Applying is Blender's own modifier_apply: it writes that one modifier's result, computed from the mesh without the
modifiers above it, into the mesh and removes the modifier. Blender refuses it for a mesh with shape keys (every
figure from Daz Studio has them) and for a shared mesh, so this tool refuses those first, saying why. A call with an
apply is confirmed first (rule S16): without `_confirmed` it answers a preview and changes nothing.

The checks of a property's value (`settable`, `check_value`) serve edit_shader (rule B21) too.
"""

import bpy

from . import ToolError, edit, files, tools

num, clip, invalid = tools.num, tools.clip, tools.invalid

OPS = ("add", "set", "remove", "move", "apply")  # = catalog.MODIFIER_OPS
MAX_CHANGES = 32  # = catalog.MAX_MODIFIER_CHANGES
KEYS = {"add": ("type", "modifier", "settings", "index"), "set": ("modifier", "settings"), "remove": ("modifier",),
        "move": ("modifier", "index"), "apply": ("modifier",)}
REQUIRED = {"add": ("type",), "set": ("modifier", "settings"), "remove": ("modifier",),
            "move": ("modifier", "index"), "apply": ("modifier",)}
NOT_HERE = ("PARTICLE_SYSTEM",)  # made in the Particles tab, and converted rather than applied
VALUE_TYPES = ("BOOLEAN", "INT", "FLOAT", "ENUM", "STRING")
PATH_SUBTYPES = ("FILE_PATH", "DIR_PATH", "FILE_NAME", "BYTE_STRING", "PASSWORD")
MAX_NAME = 63  # bytes: Blender keeps names in 64 with the terminating zero
UI_ONLY = ("rna_type", "show_expanded", "is_active")  # left out of the fingerprint: clicking a panel changes them
APPLY_NOTE = ("Applying writes each modifier's result into the mesh and removes the modifier; one undo takes the "
              "whole call back (background Blender has no undo).")


# ---------------------------------------------------------------- values of properties (B20, B21)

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


def settable(where, struct, name):
    """The RNA property `name` of `struct` when it may be set: it exists, is not the name changes find things by,
    and is neither read-only nor deprecated (B20, B21, as B8)."""
    prop = struct.bl_rna.properties.get(name) if isinstance(name, str) else None
    if prop is None or name == "rna_type":
        near = [p.identifier for p in struct.bl_rna.properties
                if str(name).casefold() in p.identifier.casefold() and p.identifier != "rna_type"][:10]
        raise invalid(f"{where}: {type(struct).__name__} has no property {name!r}"
                      + (f"; similar: {', '.join(near)}" if near else ""))
    if name == "name":
        raise invalid(f"{where}: the name is how changes find it: not set here")
    if prop.is_readonly or struct.is_property_readonly(name) or getattr(prop, "is_deprecated", False):
        raise invalid(f"{where}: {name!r} is read-only")
    return prop


def check_value(where, struct, prop, value):
    """`value` for `prop` of `struct`, checked as B8 checks one: booleans, numbers within the hard limits, enum
    identifiers (a list of them for a set of flags; Blender checks the identifiers when it is set), strings that are
    not paths, and arrays of these. Returns what to assign."""
    name, kind = prop.identifier, prop.type
    if kind not in VALUE_TYPES:
        raise invalid(f"{where}: {name!r} is a {kind.lower()} property: not set here")
    if kind == "STRING" and prop.subtype in PATH_SUBTYPES:
        raise invalid(f"{where}: {name!r} is a path: not set here")
    if kind == "ENUM" and prop.is_enum_flag:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise invalid(f"{where}: {name!r} is a set of flags: give a list of identifiers")
        return set(value)
    length = len(getattr(struct, name)) if getattr(prop, "is_array", False) else 0
    if not length:
        return _scalar(where, prop, value)
    if any(hasattr(x, "__len__") for x in getattr(struct, name)):
        raise invalid(f"{where}: {name!r} is a matrix: not set here")
    if not isinstance(value, list) or len(value) != length:
        raise invalid(f"{where}: {name!r} takes a list of {length} values")
    return [_scalar(where, prop, v) for v in value]


def _scalar(where, prop, v):
    name, kind = prop.identifier, prop.type
    if kind == "BOOLEAN":
        if not isinstance(v, bool):
            raise invalid(f"{where}: {name!r} takes true or false")
    elif kind in ("INT", "FLOAT"):
        whole = kind == "INT"
        if isinstance(v, bool) or not isinstance(v, int if whole else (int, float)):
            raise invalid(f"{where}: {name!r} takes {'a whole number' if whole else 'a number'}")
        if not prop.hard_min <= v <= prop.hard_max:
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


def modifier_setting(where, md, name, value, obj, scene):
    """B20: a setting of modifier `md` on `obj`: a value as check_value takes it, or for a pointer to an object that
    object's name (found as B3 says; null clears it). Other pointers are refused."""
    prop = settable(where, md, name)
    if prop.type != "POINTER":
        return check_value(where, md, prop, value)
    kind = getattr(prop.fixed_type, "identifier", "")
    if kind != "Object":
        raise invalid(f"{where}: {name!r} points at a {kind or 'struct'}: only objects can be set here, by name")
    if value is None:
        return None
    if not isinstance(value, str):
        raise invalid(f"{where}: {name!r} takes an object's name or null")
    try:
        target = tools.find_object(scene, value)
    except ToolError as e:
        raise invalid(f"{where}: {e.message}") from None
    if target == obj:
        raise invalid(f"{where}: {name!r} cannot be {obj.name!r} itself")
    return target


# ---------------------------------------------------------------- checking the changes (B20)

def modifier_types():
    """{identifier: name} of the modifier types this Blender has (the Add Modifier menu's)."""
    return {i.identifier: i.name for i in bpy.types.Modifier.bl_rna.properties["type"].enum_items}


def free_name(name, taken):
    """Blender's way of making a modifier's name unique (BLI_uniquename): `name` when free, else its stem with the
    first free number after the one it ends in: `X` gives `X.001`, `X.003` gives `X.004`."""
    if name not in taken:
        return name
    stem, dot, digits = name.rpartition(".")
    if not (dot and digits.isdigit()):
        stem, digits = name, "0"
    n = int(digits) + 1
    while f"{stem}.{n:03d}" in taken:
        n += 1
    return f"{stem}.{n:03d}"


class Step:
    """One checked change of set_modifiers."""

    def __init__(self, i, change):
        self.where, self.op = f"changes[{i}]", change["op"]
        self.name = change.get("modifier")
        self.type = change.get("type")
        self.settings = change.get("settings", {})
        self.index = change.get("index")
        self.first = None  # apply: first in the stack then (Blender ignores the modifiers above it)


def plan(obj, changes, scene):
    """B20: every change checked against the stack as the changes before it leave it; returns the Steps."""
    types = modifier_types()
    stack = [m.name for m in obj.modifiers]
    kinds = {m.name: m.type for m in obj.modifiers}
    existing = {m.name: m for m in obj.modifiers}  # names that still mean the modifier they meant before the call
    removed, applied = set(), set()  # removed modifiers keep their names until the call ends
    copies = set()  # names of the copies that applies other changes follow keep until the call ends (keep_copy)
    steps = []
    for i, change in enumerate(changes):
        where = f"changes[{i}]"
        op = tools.op_of(where, change, OPS, KEYS, REQUIRED)
        step = Step(i, change)
        if not isinstance(step.settings, dict) or (op == "set" and not step.settings):
            raise invalid(f"{where}: settings maps property names to values" + (" (at least one)" if op == "set" else ""))
        if step.index is not None and (isinstance(step.index, bool) or not isinstance(step.index, int)
                                       or step.index < 0):
            raise invalid(f"{where}: index is a whole number from 0")
        if op == "add":
            if not isinstance(step.type, str) or step.type not in types:
                raise invalid(f"{where}: unknown modifier type {step.type!r}; types: "
                              + clip(", ".join(sorted(types)), 2000))
            if step.type in NOT_HERE:
                raise invalid(f"{where}: {step.type} is made in Blender's Particles tab, not here")
            if step.name is None:
                step.name = free_name(types[step.type], set(stack) | removed | copies)
            if not isinstance(step.name, str) or not step.name or len(step.name.encode("utf-8")) > MAX_NAME:
                raise invalid(f"{where}: modifier is a name of 1 to {MAX_NAME} bytes")
            if step.name in removed:
                raise invalid(f"{where}: {step.name!r} is removed earlier in this call: give the new modifier "
                              "another name")
            if step.name in stack:
                raise invalid(f"{where}: {obj.name!r} already has a modifier named {step.name!r}")
            if step.name in copies:
                raise invalid(f"{where}: {step.name!r} is taken until the call ends by the copy an earlier apply "
                              "keeps: give the new modifier another name")
            stack.append(step.name)
            kinds[step.name] = step.type
        else:
            if not isinstance(step.name, str) or step.name not in stack:
                gone = " (removed or applied earlier in this call)" if step.name in removed | applied else ""
                near = [n for n in stack if str(step.name).casefold() in n.casefold()][:10]
                raise invalid(f"{where}: {obj.name!r} has no modifier named {step.name!r}{gone}"
                              + (f"; its modifiers then: {', '.join(near or stack[:10])}" if stack else ""))
            step.type = kinds[step.name]
            md = existing.get(step.name)  # None: added by this call, whose settings are checked when it exists
            if op == "set" and md is not None:
                for key, value in step.settings.items():
                    modifier_setting(f"{where}.settings.{key}", md, key, value, obj, scene)
            if op == "apply":
                if step.type in NOT_HERE:
                    raise invalid(f"{where}: a particle system is converted in Blender, not applied")
                step.first = stack[0] == step.name
                if i < len(changes) - 1:  # Blender names the copy as it would a new modifier of this name
                    copies.add(free_name(step.name, set(stack) | removed | copies))
            if op in ("remove", "apply"):
                stack.remove(step.name)
                existing.pop(step.name, None)
                (removed if op == "remove" else applied).add(step.name)
        if step.index is not None:
            if step.index >= len(stack):
                raise invalid(f"{where}: index {step.index} is past the end ({len(stack)} modifiers by then)")
            stack.remove(step.name)
            stack.insert(step.index, step.name)
        steps.append(step)
    return steps


def check_apply(obj, layer):
    """B20: what modifier_apply needs, checked before anything changes: a mesh of this file without shape keys, used
    by this object alone, in the view layer (Blender applies what it evaluates)."""
    if obj.type != "MESH":
        raise invalid(f"{obj.name!r} is a {obj.type.lower()}: apply works on meshes here")
    mesh = obj.data
    edit.editable(mesh, f"mesh {mesh.name!r}")
    if mesh.override_library is not None:
        raise invalid(f"mesh {mesh.name!r} is a library override: nothing can be applied to it here")
    if mesh.shape_keys is not None:
        raise invalid(f"mesh {mesh.name!r} of {obj.name!r} has {len(mesh.shape_keys.key_blocks)} shape keys (figures "
                      "from Daz Studio always do): Blender cannot apply modifiers to a mesh with shape keys, so "
                      "nothing was changed")
    others =[o.name for o in bpy.data.objects if o.data == mesh and o != obj]
    if others or mesh.users - int(mesh.use_fake_user) > 1:
        shared = ", ".join(others[:10]) if others else "other data"
        raise invalid(f"mesh {mesh.name!r} is shared with {shared}: applying would change them too, which Blender "
                      "refuses, so nothing was changed (make the object's data single-user first)")
    if obj.name not in layer.objects:
        raise invalid(f"{obj.name!r} is not in view layer {layer.name!r} (its collection is excluded): Blender "
                      "applies what it evaluates")


def rows(obj):
    return [{"name": m.name, "type": m.type, "show_viewport": m.show_viewport, "show_render": m.show_render}
            for m in obj.modifiers]


def settings_of(md):
    """Every setting of `md` that this tool can set, exactly (for the fingerprint, S16). Read-only values
    (`execution_time` changes with every evaluation) and the panel's own state are left out."""
    out = {}
    for p in md.bl_rna.properties:
        if p.identifier in UI_ONLY or p.is_readonly or p.type not in VALUE_TYPES + ("POINTER",):
            continue
        value = getattr(md, p.identifier, None)
        if p.type == "POINTER" and value is not None and not isinstance(value, bpy.types.ID):
            continue
        out[p.identifier] = plain(value, exact=True)
    return out


def state(obj):
    """What an apply depends on (S16): the file, the object, its mesh and every modifier with its settings."""
    mesh = obj.data if obj.type == "MESH" else None
    return {"file": bpy.data.filepath, "object": files.object_id(obj),
            "mesh": None if mesh is None else [mesh.name, mesh.session_uid, len(mesh.vertices), len(mesh.edges),
                                               len(mesh.polygons)],
            "stack": [[m.name, m.type, settings_of(m)] for m in obj.modifiers]}


def preview(obj, applies):
    mesh = obj.data
    return {"tool": "set_modifiers", "object": obj.name, "mesh": mesh.name, "vertices": len(mesh.vertices),
            "faces": len(mesh.polygons),
            "will_apply": [{"modifier": s.name, "type": s.type, "first": s.first} for s in applies],
            "note": APPLY_NOTE}


# ---------------------------------------------------------------- making the changes (B20)

class Run:
    """B20: makes the Steps on the object and keeps what takes each change back."""

    def __init__(self, obj, scene):
        self.obj, self.scene = obj, scene
        self.journal = []  # what takes each change back, in the order they were made
        self.pending = []  # removed modifiers and kept copies: removed for good when every change worked
        self.mesh_backup = None
        self.mesh_changed = False
        self.active = obj.modifiers.active.name if obj.modifiers.active is not None else None
        self.notes = []

    def visible(self):
        hidden = {m.as_pointer() for m in self.pending}
        return [m for m in self.obj.modifiers if m.as_pointer() not in hidden]

    def find(self, step):
        found = next((m for m in self.visible() if m.name == step.name), None)
        if found is None:  # the plan saw it
            raise ToolError("failed", f"{step.where}: modifier {step.name!r} is not there")
        return found

    def position(self, md):
        return [m.as_pointer() for m in self.obj.modifiers].index(md.as_pointer())

    def make(self, step, last):
        return getattr(self, "do_" + step.op)(step, last)

    def move_to(self, where, md, index):
        """Put `md` at `index` among the modifiers that stay (removed ones and kept copies do not count)."""
        others = [m for m in self.visible() if m.as_pointer() != md.as_pointer()]
        rest = [m.as_pointer() for m in self.obj.modifiers if m.as_pointer() != md.as_pointer()]
        if index < len(others):
            target = rest.index(others[index].as_pointer())
        else:
            target = rest.index(others[-1].as_pointer()) + 1 if others else 0
        start = self.position(md)
        if target == start:
            return
        try:
            self.obj.modifiers.move(start, target)
        except (RuntimeError, TypeError, ValueError) as e:
            raise invalid(f"{where}: Blender did not move {md.name!r} there: {e}") from None
        self.journal.append(lambda m=md, s=start: self.obj.modifiers.move(self.position(m), s))
        if self.position(md) != target:
            raise ToolError("failed", f"{where}: Blender did not move {md.name!r} to {index}")

    def do_add(self, step, last):
        obj = self.obj
        try:
            md = obj.modifiers.new(name=step.name, type=step.type)
        except (RuntimeError, TypeError, ValueError) as e:
            raise invalid(f"{step.where}: Blender cannot add a {step.type} modifier to {obj.name!r}: {e}") from None
        if md is None:
            raise invalid(f"{step.where}: Blender cannot add a {step.type} modifier to {obj.name!r}")
        self.journal.append(lambda m=md: self.obj.modifiers.remove(m))  # its settings go with it
        if md.name != step.name:
            raise ToolError("failed", f"{step.where}: Blender named the new modifier {md.name!r}, not {step.name!r}")
        settings = {}
        for key, value in step.settings.items():
            where = f"{step.where}.settings.{key}"
            assign(where, md, key, modifier_setting(where, md, key, value, obj, self.scene))
            settings[key] = plain(getattr(md, key))
        if step.index is not None:
            self.move_to(step.where, md, step.index)
        out = {"op": "add", "modifier": md.name, "type": md.type}
        if settings:
            out["settings"] = settings
        return out

    def do_set(self, step, last):
        md = self.find(step)
        out = {}
        for key, value in step.settings.items():
            where = f"{step.where}.settings.{key}"
            new = modifier_setting(where, md, key, value, self.obj, self.scene)
            old = raw(md, key)
            self.journal.append(lambda m=md, k=key, v=old: setattr(m, k, v))
            assign(where, md, key, new)
            out[key] = {"before": plain(old), "after": plain(getattr(md, key))}
        return {"op": "set", "modifier": md.name, "settings": out}

    def do_remove(self, step, last):
        md = self.find(step)
        self.hide(md)
        return {"op": "remove", "modifier": step.name, "type": md.type}

    def do_move(self, step, last):
        md = self.find(step)
        before = [m.name for m in self.visible()].index(md.name)
        self.move_to(step.where, md, step.index)
        return {"op": "move", "modifier": md.name, "from": before,
                "to": [m.name for m in self.visible()].index(md.name)}

    def do_apply(self, step, last):
        obj, md = self.obj, self.find(step)
        mesh, name = obj.data, md.name
        before = (len(mesh.vertices), len(mesh.polygons))
        if not last:  # what a later failure needs to put the mesh and this modifier back
            if self.mesh_backup is None:
                self.mesh_backup = mesh.copy()
                self.journal.append(self.restore_mesh)
            self.keep_copy(step, md)
        try:
            with bpy.context.temp_override(object=obj):
                result = bpy.ops.object.modifier_apply(modifier=name)
        except RuntimeError as e:
            raise ToolError("failed", f"{step.where}: Blender did not apply {name!r}: {e}") from None
        if "FINISHED" not in result or any(m.name == name for m in self.visible()):
            raise ToolError("failed", f"{step.where}: Blender did not apply {name!r} ({', '.join(sorted(result))})")
        self.mesh_changed = True
        if not step.first:
            self.notes.append(f"{name!r} was not first in the stack: Blender applied it to the mesh without the "
                              "modifiers above it")
        return {"op": "apply", "modifier": name, "type": step.type, "vertices": [before[0], len(mesh.vertices)],
                "faces": [before[1], len(mesh.polygons)]}

    def hide(self, md):
        """Switch `md` off and keep it until the call ends (removed then), or until a failure switches it back on."""
        flags = (md.show_viewport, md.show_render)
        self.journal.append(lambda m=md, f=flags: self.show(m, f))
        md.show_viewport = False
        md.show_render = False
        self.pending.append(md)

    def show(self, md, flags):
        if md in self.pending:
            self.pending.remove(md)
        md.show_viewport, md.show_render = flags

    def keep_copy(self, step, md):
        """A copy of `md` (modifier_copy, bind data included), switched off, that takes its place again when a later
        change fails."""
        obj, name = self.obj, md.name
        known = {m.as_pointer() for m in obj.modifiers}
        message = (f"{step.where}: Blender could not keep a copy of {name!r} to put back if a later change fails: "
                   "make this apply the last change, or apply it in a call of its own")
        try:
            with bpy.context.temp_override(object=obj):
                result = bpy.ops.object.modifier_copy(modifier=name)
        except RuntimeError as e:
            raise ToolError("failed", f"{message} ({e})") from None
        made = [m for m in obj.modifiers if m.as_pointer() not in known]
        if "FINISHED" not in result or len(made) != 1:
            for m in made:
                obj.modifiers.remove(m)
            raise ToolError("failed", message)
        copy = made[0]
        flags = (copy.show_viewport, copy.show_render)
        copy.show_viewport = False
        copy.show_render = False
        self.pending.append(copy)
        self.journal.append(lambda c=copy, f=flags: self.put_back(c, name, f))

    def put_back(self, copy, name, flags):
        if copy in self.pending:
            self.pending.remove(copy)
        if any(m.name == name for m in self.obj.modifiers):  # the apply did not happen: the copy goes
            self.obj.modifiers.remove(copy)
            return
        copy.name = name
        copy.show_viewport, copy.show_render = flags

    def restore_mesh(self):
        """The mesh as it was before the first apply, put in its place everywhere (`user_remap`) under its name."""
        backup, self.mesh_backup = self.mesh_backup, None
        if not self.mesh_changed:
            bpy.data.meshes.remove(backup)
            return
        current = self.obj.data
        name = current.name
        current.user_remap(backup)
        bpy.data.meshes.remove(current)
        backup.name = name

    def take_back(self):
        """Every change taken back, newest first; returns what could not be."""
        problems = []
        for undo in reversed(self.journal):
            try:
                undo()
            except Exception as e:  # put back what can be
                problems.append(f"{type(e).__name__}: {e}")
        self.journal = []
        if self.mesh_backup is not None:
            bpy.data.meshes.remove(self.mesh_backup)
            self.mesh_backup = None
        active = self.obj.modifiers.get(self.active) if self.active else None
        if active is not None:
            self.obj.modifiers.active = active
        return problems

    def commit(self):
        for md in self.pending:
            self.obj.modifiers.remove(md)
        self.pending = []
        if self.mesh_backup is not None:
            bpy.data.meshes.remove(self.mesh_backup)
            self.mesh_backup = None


def set_modifiers(call):
    a = call.arguments
    edit.need_object_mode()
    context = bpy.context
    scene, layer = context.scene, context.view_layer
    obj = tools.find_object(scene, a["object"])
    edit.editable(obj, f"object {obj.name!r}")
    changes = a["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise invalid(f"changes takes 1 to {MAX_CHANGES} changes")
    steps = plan(obj, changes, scene)
    applies = [s for s in steps if s.op == "apply"]
    if applies:
        check_apply(obj, layer)
    gated = files.confirm_gate(call, bool(applies), state(obj), preview(obj, applies) if applies else {})
    if gated is not None:
        return gated
    before = rows(obj)
    counts = (len(obj.data.vertices), len(obj.data.polygons)) if applies else None
    run = Run(obj, scene)
    results = []
    try:
        for n, step in enumerate(steps):
            results.append(run.make(step, n == len(steps) - 1))
    except Exception as e:
        problems = run.take_back()
        if not problems:
            raise
        message = e.message if isinstance(e, ToolError) else f"{type(e).__name__}: {e}"
        raise ToolError("failed", f"{message}; putting the changes back failed: {'; '.join(problems)}") from None
    run.commit()
    layer.update()
    out = {"object": obj.name, "before": before, "after": rows(obj), "changes": results}
    if applies:
        out["mesh"] = {"name": obj.data.name, "vertices": [counts[0], len(obj.data.vertices)],
                       "faces": [counts[1], len(obj.data.polygons)]}
    if run.notes:
        out["notes"] = run.notes
    return edit.done("set_modifiers", out)
