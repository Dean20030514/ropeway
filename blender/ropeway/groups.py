# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz's groups and instances (root plan item 98, spec/FORMAT.md "Groups and instances"): a group is an empty that its
members hang on; an instance is a linked copy of the props it draws, or a collection instance when a skeleton, strands or
a shell is among them, which a copy of the mesh alone could not follow."""

import bpy
from mathutils import Matrix

from . import cameras
from .dbb_format import axes

EMPTY_SIZE = 0.1  # metres: the axes of a group


def _matrix(rows):
    return Matrix(axes.matrix_to_blender(rows))


def _put(obj, world, parent=None, above=None):
    """Hang `obj` on `parent`, whose world matrix is `above`, at the world matrix `world`. A skewed place (a turned thing
    in a group with unequal scales) goes into the parent inverse: location, rotation and scale cannot hold it. Returns
    whether it is there (not when it is skewed and hangs on nothing)."""
    local = world
    if parent is not None:
        obj.parent = parent
        local = above.inverted_safe() @ world
    skewed = cameras.skewed(local)
    held = skewed and parent is not None
    obj.matrix_parent_inverse = local if held else Matrix.Identity(4)
    obj.matrix_basis = Matrix.Identity(4) if held else local
    return held or not skewed


def _empty(name, collection):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = EMPTY_SIZE
    collection.objects.link(obj)
    return obj


def _on_its_own(rec):
    """Whether a member of a group hangs on the group: not when it hangs on, is fitted to or grows on an object."""
    return not (rec.get("parent") or rec.get("conform_target") or (rec.get("strands") or {}).get("surface"))


def _with_something_on_them(manifest, objects, others):
    """The Groups some member hangs on, or that an instance draws. All that is in the others hangs on an object, as in a
    group a figure holds in its hand."""
    recs, instances = manifest.get("groups") or [], manifest.get("instances") or []
    drawn, loose = {r["target"] for r in instances}, {r["id"] for r in instances if not r["parent"]}
    kept = {r["id"] for r in recs if r["id"] in drawn or any(
        m in loose or (others[m].parent is None if m in others else m in objects and _on_its_own(objects[m]))
        for m in r["members"])}
    while more := {r["id"] for r in recs if r["id"] not in kept and kept.intersection(r["members"])}:
        kept |= more
    return [r for r in recs if r["id"] in kept]


def add_groups(context, manifest, objects, collection, holder_of, others, report):
    """An empty for each Group with its members on it; none for a group nothing would hang on. `holder_of(object id)`:
    the Blender object a package object is held by; `others`: camera and light id -> their objects. Returns group id ->
    empty."""
    recs = _with_something_on_them(manifest, objects, others)
    empties, worlds = {}, {}
    for rec in recs:
        obj = empties[rec["id"]] = _empty(rec["label"], collection)
        obj["dbb_id"], obj["dbb_name"], obj["dbb_label"] = rec["id"], rec["name"], rec["label"]  # as an object's: what
        worlds[rec["id"]] = _matrix(rec["world_matrix"])  # hangs on it goes back to Daz Studio relative to it
        _put(obj, worlds[rec["id"]])
        report.groups[rec["id"]] = {"object": obj.name, "members": len(rec["members"])}
    if recs:
        context.view_layer.update()
    for rec in recs:
        empty, above = empties[rec["id"]], worlds[rec["id"]]
        for member in rec["members"]:
            if member in empties:
                _put(empties[member], worlds[member], empty, above)
            elif member in others:
                if others[member].parent is None:
                    _put(others[member], others[member].matrix_world.copy(), empty, above)
            elif member in objects and _on_its_own(objects[member]):
                _put(holder_of(member), _matrix(objects[member]["world_matrix"]), empty, above)
    return empties


class _Drawn:
    """What instances of the object or group `target` draw: `ids`, parents first, and `above`, id -> the id it hangs on."""

    def __init__(self, target, single, below, objects):
        self.ids, self.above = [target], {target: None}
        for rid in self.ids if not single else ():  # grows on the way
            for child in below.get(rid, ()):
                if child not in self.above:
                    self.ids.append(child)
                    self.above[child] = rid
        recs = [objects[rid] for rid in self.ids if rid in objects]
        self.copied = all(r["type"] == "prop" and r.get("strands") is None and r.get("shell") is None for r in recs)


def _below(objects, groups):
    """id -> the ids of the objects and groups directly below it: held by, fitted to or grown on it, or in it."""
    out = {}
    for rid, rec in objects.items():
        above = rec.get("conform_target") or (rec.get("strands") or {}).get("surface") or rec.get("parent")
        if above:
            out.setdefault(above, []).append(rid)
    for rec in groups:
        out.setdefault(rec["id"], []).extend(m for m in rec["members"] if m in objects or any(m == g["id"] for g in groups))
    return out


def _own_collection(name, home, objs, only):
    """A collection in `home` holding `objs` for instances to show. With some of them in `only` (not selected in Daz
    Studio) the view layer leaves it out; the others then stay in their own collections too."""
    coll = bpy.data.collections.new(name)
    home.children.link(coll)
    for obj in objs:
        before = list(obj.users_collection)
        coll.objects.link(obj)  # first: an object in none of the view layer's collections loses its eye's state
        if not only or obj in only:
            for c in before:
                c.objects.unlink(obj)
    return coll


def _leave_out(context, colls):
    def visit(layer):
        for child in layer.children:
            if child.collection in colls:
                child.exclude = True
            else:
                visit(child)
    visit(context.view_layer.layer_collection)


def holders(context, manifest, holder_of):
    """Instance id -> the world matrix of what holds it, while that stands as in Daz Studio: at rest, or at the frame the
    scene is at once the animation is keyed, it may stand elsewhere, and the instance must hang there as it did in Daz."""
    context.view_layer.update()
    return {r["id"]: cameras.holder_matrix(r, holder_of) for r in manifest.get("instances") or [] if r["parent"]}


def add_instances(context, manifest, objects, made, rigs, empties, grafts, collection, holder_of, held, report):
    """What the package's Instances draw, once everything else is in place; `held`: `holders`. Returns, for hidden.py,
    [(Instance record, its objects)], [(Object record, a copy of it)] and the set of the objects that collection
    instances show."""
    recs = manifest.get("instances") or []
    if not recs:
        return [], [], set()
    groups = {g["id"]: g for g in manifest.get("groups") or []}
    in_group = {m: g for g, rec in groups.items() for m in rec["members"]}
    records = {**objects, **groups}
    worlds = {rid: _matrix(rec["world_matrix"]) for rid, rec in records.items()}
    below = _below(objects, list(groups.values()))
    drawn = {}
    for rec in recs:
        key = rec["target"], rec["single"]
        drawn.setdefault(key, _Drawn(*key, below, objects))

    def object_of(rid):
        return empties[rid] if rid in empties else made[rid]

    def all_of(what, single):  # the Blender objects of a _Drawn: a root figure's armature goes with its mesh
        out = []
        for rid in what.ids:
            if rid in rigs and not single:
                out.append(rigs[rid])
            out.append(object_of(rid))
        return out

    # the targets a collection instance shows: a collection each, the smaller within the larger that has it all
    only = {o for rid, rec in records.items() if rec.get("instanced_only") for o in (object_of(rid), rigs.get(rid)) if o}
    colls, shown, unseen = {}, set(), set()
    nested = []  # (objects, collection), the largest first
    for key, what in sorted(((k, w) for k, w in drawn.items() if not w.copied), key=lambda x: -len(x[1].ids)):
        objs = all_of(what, key[1])
        home = next((c for have, c in reversed(nested) if have >= set(objs)), collection)
        name = f"{records[key[0]]['label']} ({'single ' if key[1] else ''}instanced)"
        coll = colls[key] = _own_collection(name, home, objs, only & set(objs))
        nested.append((set(objs), coll))
        shown.update(objs)
        if only & set(objs):
            unseen.add(coll)
    rest = [o for o in only if o not in shown]
    if rest:
        unseen.add(_own_collection(f"{collection.name} (only instanced)", collection, rest, only))
    for rid in grafts:  # hidden by the eye, which a collection instance does not heed
        if made[rid] in shown:
            made[rid].hide_viewport = True

    rows, copied, templates = [], [], {}

    def hang(obj, name, world, parent, above):
        if not _put(obj, world, parent, above):
            report.warn(f"{name}: skewed in Daz Studio, not in Blender")

    def copies(key, name, label, move, shift, parent, above):
        """Linked copies of what the instance draws, `move` (a world matrix) away, the points of each first moved by the
        matrix `shift` (or None); the target's copy comes first."""
        what, new = drawn[key], {}
        for rid in what.ids:
            src, up = object_of(rid), what.above[rid]
            if (key, rid) not in templates:  # the first is copied again: without the import's marks it is faster
                obj = src.copy()
                for prop in [p for p in obj.keys() if p.startswith("dbb_")]:
                    del obj[prop]
                obj["dbb_instance_of"] = label
                if up is None:
                    obj.animation_data_clear()  # the target's own moves do not matter
                templates[key, rid] = obj
            else:
                obj = templates[key, rid].copy()
            obj.name = name if up is None else src.name
            collection.objects.link(obj)
            world = move @ worlds[rid] @ shift if shift else move @ worlds[rid]
            if up is None:
                obj.parent = None
                hang(obj, name, world, parent, above)
            elif src.parent == object_of(up) and not shift:
                obj.parent = new[up]  # as the original hangs on its parent, its own keys included
                obj.matrix_parent_inverse = src.matrix_parent_inverse.copy()  # a new parent resets it
            else:
                obj.animation_data_clear()
                _put(obj, world, new[up], move @ worlds[up] @ shift if shift else move @ worlds[up])
            new[rid] = obj
            if rid in objects:
                copied.append((objects[rid], obj))
        return list(new.values())

    def show(key, rec, label, parent, above):
        """The Instance or InstanceItem `rec`: its objects, the one that is it first."""
        name, world, target = rec["label"], _matrix(rec["world_matrix"]), worlds[key[0]]
        shift = Matrix.Translation(axes.point_to_blender(rec["shift"])) if rec.get("shift") else None
        if drawn[key].copied:
            return copies(key, name, label, world @ target.inverted_safe(), shift, parent, above)
        if shift:  # as its target has it: what a figure wears goes along, for a thing in its hand it is not exact
            world = world @ shift
        obj = _empty(name, collection)
        obj["dbb_instance_of"] = label
        obj.instance_type = "COLLECTION"
        obj.instance_collection = colls[key]
        colls[key].instance_offset = target.translation  # so that the empty is where the instance is
        hang(obj, name, world @ target.inverted_safe() @ Matrix.Translation(target.translation), parent, above)
        return [obj]

    context.view_layer.update()
    for rec in recs:
        key, label = (rec["target"], rec["single"]), records[rec["target"]]["label"]
        group, bone = in_group.get(rec["id"]), rec.get("parent_bone")
        parent = above = None
        if rec["parent"]:
            parent, above = holder_of(rec["parent"]), held[rec["id"]]
        elif group is not None:
            parent, above = empties[group], worlds[group]
        items = rec.get("items")
        if items is None:
            its = show(key, rec, label, parent, above)
        else:
            world = _matrix(rec["world_matrix"])
            its = [_empty(rec["label"], collection)]
            its[0]["dbb_instance_of"] = label
            hang(its[0], rec["label"], world, parent, above)
            for item in items:
                its += show(key, item, label, its[0], world)
        if bone:  # as it hangs on the figure so far, relative to the bone already; a new parent resets that
            as_hung = its[0].matrix_parent_inverse.copy(), its[0].matrix_basis.copy()
            cameras.place(its[0], rec, holder_of, report, above, above)
            its[0].matrix_parent_inverse, its[0].matrix_basis = as_hung
        rows.append((rec, its))
        report.instances[rec["id"]] = {"object": its[0].name, "of": label, "count": 1 if items is None else len(items),
                                       "collection": colls[key].name if key in colls else None}
    _leave_out(context, unseen)
    return rows, copied, shown
