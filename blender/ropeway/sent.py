# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What Daz Studio last sent of a figure's shape, kept in the .blend (root plan item 83), so that what the user did to
the figure since can be told from it:

- on the mesh, REST: the rest shape as Daz has it. Sculpted on the Basis, the mesh differs from it by the sculpt;
- in the entries of obj["dbb_morphs"], "sent": sums of the morph's deltas (importer.put_shape_key), by which a shape key
  the user edited is told from one that is as Daz sent it;
- on the armature, SCALES: the figure's scale and the scales of its bones, as Daz's shape gives them (a character's
  proportions; those that shape sliders drive are on helper bones and left out, importer.apply_user_channels);
- on the armature, PLACE: where the figure stands in Daz Studio (importer.moved_in_blender);
- on the mesh object, KEYS: the shape keys Daz Studio has as sculpts and their values there (sculpts.py);
- on a mesh with an HD shape whose rest shape changed since, HD_REST: the one the HD shape came with (bake.py measures
  sculpted detail there).

A figure without them came in with an older version of Ropeway: it can be neither updated nor sent back
(importer.OLDER).

An undo in Blender changes nothing in Daz Studio, but takes these properties back with the rest: `keep` holds, for as long
as the file is open, what was last known of an object in Daz Studio, and `after_undo` puts it back (root plan item 155).
What it replaces is noted in UNDONE.
"""

import functools
import json
import math
import os
import re
import uuid

import bpy
import numpy as np

from .dbb_format import arrays

REST = "dbb_rest"  # on a mesh: float32 x, y, z of every vertex (Blender metres), as bytes
HD_REST = "dbb_rest_hd"
SCALES = "dbb_sent_scales"  # on an armature: JSON {"figure": [x, y, z], "bones": {name: [x, y, z]}}, 1 left out
PLACE = "dbb_sent_place"  # on an armature: JSON, importer.place_of
# on a mesh object: [{"name": the Daz morph, "key": the shape key, "value": in Daz Studio, "sums": of its shape there,
# "group": of its slider}]
KEYS = "dbb_sent_keys"
DAZ_SHAPE = "dbb_daz_shape"  # on an armature: the shape slider values the figure has in Daz (importer.daz_shape)
PROP = "dbb_prop_sent"  # on an object: the name it went to Daz under (a copy of it has the original's, and is new)
PROP_SAVED = "dbb_prop_saved"  # with it: whether it was to be saved in the content library too (props.note_sent)
CLOTHING = "dbb_clothing_sent"  # on an object, JSON: how it went to Daz as clothing the last time (clothing.note_sent)
OWNER = "dbb_owner"  # on a figure's armature (its mesh when it has none) or a prop: "<id> <name of the object>" (owner)
# on an armature or a mesh object, JSON {slider id or name of a sculpt: its value}: what Blender has instead of DAZ_SHAPE
# or KEYS, since an undo took back what Daz Studio sent (undone)
UNDONE = "dbb_undone"
SUMS = 32  # how many numbers `sums` gives


_known = {}  # session_uid -> {a mark: its value or None (none), DAZ_SHAPE: daz_shape(), OWNER: the id} (keep)


def put_rest(me, points):
    """Note `points` (flat Blender coordinates) as the rest shape of the mesh `me` in Daz Studio."""
    if REST in me:  # bytes written over bytes end at their first zero (Blender 5.2.6, 5.3.1)
        del me[REST]
    me[REST] = np.asarray(points, dtype=np.float32).tobytes()


def change_rest(obj, points, was):
    """put_rest for a mesh whose rest shape in Daz Studio was `was` until now."""
    if HD_REST not in obj.data and any(m.type == "MULTIRES" for m in obj.modifiers):
        obj.data[HD_REST] = np.asarray(was, dtype=np.float32).tobytes()
    put_rest(obj.data, points)


def rest(me, key=REST):
    """The rest shape noted on `me` (flat float32 array), or None when there is none for its vertices. `key` HD_REST:
    the one its HD shape came with, when it changed since."""
    raw = me.get(key)
    if not isinstance(raw, bytes) or len(raw) != 12 * len(me.vertices):
        return None
    return np.frombuffer(raw, dtype=np.float32)


@functools.lru_cache(maxsize=4)
def _places(size):
    """(which of the SUMS, sign) of each of `size` coordinates: its number, mixed (splitmix64)."""
    x = np.arange(1, size + 1, dtype=np.uint64) * np.uint64(0x9E3779B97F4A7C15)
    x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    x ^= x >> np.uint64(31)
    return (x % np.uint64(SUMS)).astype(np.intp), np.where(x >> np.uint64(63), -1.0, 1.0)


def sums(deltas):
    """SUMS numbers that tell the deltas of a shape key (flat, Blender metres) from others: every coordinate is added to
    or taken from one of them. Blender keeps coordinates in float32, so a key read back has almost the deltas it was
    written with: its sums are almost the same too (`same`), which no checksum is."""
    place, sign = _places(len(deltas))
    return np.bincount(place, weights=sign * deltas, minlength=SUMS).tolist()


def same(a, b, count):
    """Whether the sums `a` and `b` are of the same deltas of a mesh with `count` vertices. Rounding leaves up to 1e-7 m
    on a coordinate, once more each time the rest shape moves; a Genesis 9 body passes when they differ by 0.1 mm."""
    return max(abs(x - y) for x, y in zip(a, b)) <= 2e-6 * math.sqrt(max(1.0, 3 * count / SUMS))


def morph_sums(count, morph):
    """The sums of the deltas of a Morph record of a mesh with `count` vertices."""
    return sums(np.frombuffer(arrays.key_coordinates(np.zeros(3 * count), morph["deltas"]), dtype=np.float32))


def group_weights(obj, index):
    """The weight of each vertex of the mesh object `obj` in its vertex group `index`"""
    out = np.zeros(len(obj.data.vertices), dtype=np.float32)
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group == index:
                out[v.index] = g.weight
    return out


def key_offsets(obj, kb):
    """What the relative shape key `kb` of `obj` adds at 1, as Blender works it out: from its own reference key, times
    the weights of its vertex group (one that is not there counts for nothing). Flat, Blender metres, doubles."""
    a, b = (np.empty(3 * len(k.points), dtype=np.float32) for k in (kb.relative_key, kb))
    kb.relative_key.points.foreach_get("co", a)
    kb.points.foreach_get("co", b)
    out = b.astype(np.float64) - a
    group = obj.vertex_groups.get(kb.vertex_group) if kb.vertex_group else None
    return out if group is None else out * np.repeat(group_weights(obj, group.index), 3)


def key_value(kb):
    """What the shape key `kb` counts with: 0 when it is muted"""
    return 0.0 if kb.mute else float(kb.value)


def sculpts(obj):
    """Name of the Daz morph -> {"key", "value"} of the sculpts noted on `obj`, with "sums" where its shape was noted and
    "group" where its slider's group was."""
    return {str(k["name"]): {"key": str(k["key"]), "value": float(k["value"]),
                             **({"sums": [float(v) for v in k["sums"]]} if "sums" in k else {}),
                             **({"group": str(k["group"])} if "group" in k else {})}
            for k in obj.get(KEYS, [])}


def put_sculpt(obj, name, key, value, as_now=False, group=None):
    """Note that Daz Studio has the shape key `key` of `obj` as the morph `name`, at `value`; `as_now`: with the shape
    the key has now (else the shape noted before stays); `group`: of its slider there (else the one noted before)."""
    notes = sculpts(obj)
    was = notes.get(name, {})
    made = sums(key_offsets(obj, obj.data.shape_keys.key_blocks[key])) if as_now else was.get("sums")
    group = group or was.get("group")
    notes[name] = {"key": key, "value": float(value), **({"sums": made} if made else {}),
                   **({"group": group} if group else {})}
    obj[KEYS] = [{"name": n, **v} for n, v in notes.items()]


def daz_shape(rig):
    """Shape slider id -> the value the figure has in Daz: the shape it was sent with, or once a shape was applied in
    Blender (plan item 21.2, `shapes.apply_shape`) or sent back to Daz (21.2c) the one Daz was last known to have."""
    raw = rig.get(DAZ_SHAPE)
    known = json.loads(raw) if raw else {}
    return {str(s["id"]): float(known.get(str(s["id"]), s["value"])) for s in rig.get("dbb_sliders", [])
            if s.get("shape")}


def set_daz_shape(rig, values):
    """Note that the figure has the shape slider values `values` (slider id -> value; the others stay as `daz_shape`
    gives them) in Daz: a shape preset was sent (plan item 21.2c), or a shape applied in Blender keeps what Daz had
    (`shapes.apply_shape`). Kept on `rig` only where it differs from the rest shape (the values sent)."""
    known = daz_shape(rig)
    known.update({str(k): float(v) for k, v in values.items() if str(k) in known})
    rest = {str(s["id"]): float(s["value"]) for s in rig.get("dbb_sliders", []) if s.get("shape")}
    if any(abs(v - rest[k]) > 1e-6 for k, v in known.items()):
        rig[DAZ_SHAPE] = json.dumps(known, separators=(",", ":"))
    elif DAZ_SHAPE in rig:
        del rig[DAZ_SHAPE]
    keep(rig, DAZ_SHAPE)


def marks(objects):
    """What the marks of the exports say on each of `objects`: {session_uid: {mark: its value}} (a name may change while
    Daz Studio has not answered); each sculpt is a mark of its own, (KEYS, its name)."""
    out = {}
    for obj in objects:
        found = {(KEYS, n): v for n, v in sculpts(obj).items()}
        found.update((key, obj[key]) for key in (DAZ_SHAPE, PLACE, PROP, PROP_SAVED, CLOTHING) if key in obj)
        if found:
            out[obj.session_uid] = found
    return out


def _put(obj, now, values):
    """Give `obj`, whose marks are `now`, those of `values` ({mark: its value or None}); the others stay."""
    now = {**now, **values}
    for key in {KEYS if isinstance(k, tuple) else k for k in values}:
        value = now.get(key) if key != KEYS else [{"name": k[1], **v} for k, v in now.items()
                                                  if isinstance(k, tuple) and v is not None]
        if value is not None and value != []:
            obj[key] = value
        elif key in obj:
            del obj[key]


def keep(obj, *keys):
    """What the marks `keys` of `obj` say now is what Daz Studio has, whatever is undone in Blender from here on. Each
    time one is written that way: by a send, one that came to nothing (take_back), what Daz Studio sent."""
    now = marks([obj]).get(obj.session_uid, {})
    _known.setdefault(obj.session_uid, {}).update(
        (key, daz_shape(obj) if key == DAZ_SHAPE else now.get(key)) for key in keys)
    if UNDONE in obj:
        names = {key[1] for key in keys if isinstance(key, tuple)}
        _put_undone(obj, {k: v for k, v in undone(obj).items() if DAZ_SHAPE not in keys and k not in names})


def undone(obj):
    """{shape slider id or name of a sculpt: the value it had here before what Daz Studio sent last} where an undo took
    that back. The same sent again is to come in: such a value is not one the user set."""
    return json.loads(obj.get(UNDONE, "{}"))


def _put_undone(obj, values):
    if values:
        obj[UNDONE] = json.dumps(values, separators=(",", ":"))
    elif UNDONE in obj:
        del obj[UNDONE]


def after_undo(objects):
    """Blender has undone or redone something: the marks of `objects` say again what Daz Studio has (`keep`), and UNDONE
    what they said. What was never kept stays as the undo left it. Changes nothing else, and only what differs."""
    for obj in objects:
        known = dict(_known.get(obj.session_uid, {}))
        if not known or obj.library is not None:
            continue
        value, shape = known.pop(OWNER, None), known.pop(DAZ_SHAPE, None)
        if value and str(obj.get(OWNER, "")).partition(" ")[0] != value:
            obj[OWNER] = f"{value} {obj.name}"
        left, had = undone(obj), daz_shape(obj)
        if shape is not None and any(shape.get(k, v) != v for k, v in had.items()):
            set_daz_shape(obj, shape)
            _known[obj.session_uid][DAZ_SHAPE] = shape  # with the sliders it does not have now: a redo brings them
            left = {**had, **left}
        now = marks([obj]).get(obj.session_uid, {})
        other = {k: v for k, v in known.items() if now.get(k) != v}
        _put(obj, now, other)
        left = {**{k[1]: now[k]["value"] for k in other if isinstance(k, tuple) and k in now}, **left}
        if left != undone(obj):
            _put_undone(obj, left)


def forget():
    """Another file is opened: its objects have numbers of their own."""
    _known.clear()


def take_back(objects, before, noted):
    """Daz Studio has not got a package: the marks its export made (`marks` before and after it) go back, so the next
    one sends the same again. One changed since then stays. With the two exchanged they are made again."""
    now = marks(objects)
    for obj in objects:
        old, new, is_now = (m.get(obj.session_uid, {}) for m in (before, noted, now))
        keys = [k for k in {**old, **new} if old.get(k) != new.get(k) and is_now.get(k) == new.get(k)]
        if keys and obj.library is None:
            _put(obj, is_now, {key: old.get(key) for key in keys})
            keep(obj, *keys)


def _named(obj):
    """(the id noted on `obj` or "", whether `obj` is a copy of the object that got it): of all with that id, the one it
    was noted for is no copy; where that has another name since, the one that is not called as Blender calls a copy of it
    (the name with another number), or has the shortest name."""
    value, _, name = str(obj.get(OWNER, "")).partition(" ")
    # a list, not by name: one linked from another file may be called as one of this file
    same = [o.name for o in bpy.data.objects if str(o.get(OWNER, "")).partition(" ")[0] == value] if value else []
    numbered = re.compile(re.escape(re.sub(r"\.\d{3,}$", "", name)) + r"\.\d{3,}")
    first = name if name in same else min(same, key=lambda n: (bool(numbered.fullmatch(n)), len(n), n), default="")
    return value, bool(value) and first != obj.name


def is_copy(obj):
    """Whether `obj` is a copy of an object that has an id, and has none of its own yet (owner)."""
    return _named(obj)[1]


def owner(obj):
    """The id that tells the files `obj` saves in a Daz content directory from those of other figures and of other
    projects (exporter.library_name). The import gives it, so it is in the .blend from the first save on; a copy of an
    object gets one of its own. One linked from another file, where nothing can be noted, has it from there or by that
    file's path and its name."""
    value, copy = _named(obj)
    made = copy or not value
    if obj.library is not None:
        path = os.path.normcase(os.path.normpath(bpy.path.abspath(obj.library.filepath)))
        return uuid.uuid5(uuid.NAMESPACE_URL, f"{path}\n{obj.name}").hex if made else value
    if made:
        value = uuid.uuid4().hex
        _known.setdefault(obj.session_uid, {})[OWNER] = value
    obj[OWNER] = f"{value} {obj.name}"
    return value


def put_scales(rig, figure, bones):
    """Note the scale of the figure (3 numbers) and of its bones (name -> 3 numbers; those not at 1)."""
    rig[SCALES] = json.dumps({"figure": [float(v) for v in figure],
                              "bones": {n: [float(v) for v in s] for n, s in bones.items()
                                        if max(abs(v - 1.0) for v in s) > 1e-7}}, separators=(",", ":"))


def scales(rig):
    """What put_scales noted on `rig` ({"figure", "bones"}), or None."""
    raw = rig.get(SCALES)
    return json.loads(raw) if raw else None
