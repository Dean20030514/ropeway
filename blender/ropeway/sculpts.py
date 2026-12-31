# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The user's sculpts that Daz Studio has as morphs (spec/FORMAT.md "Sculpts", root plan item 96): which shape key each
one is, its value there, and what is sculpted on the Basis, which goes to Daz Studio as a shape key of its own."""

import hashlib
import os
import re

import numpy as np

from . import importer, sent
from .dbb_format import axes, dson
from .language import some

SAME = 1e-4  # of a morph's value
NAME = "Sculpt"  # what a sculpt on the Basis is called when the user gives no name


def safe_name(text):
    """A Daz modifier name from a shape key name: letters, digits and '_' only. Names in other scripts would lose what
    tells them apart, and the second morph would replace the first: they get a short checksum."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", text).strip("_")
    if name and not any(c.isalnum() and ord(c) > 0x24F for c in text):  # up to there: Latin letters, accents included
        return name
    return f"{name or 'Morph'}_{hashlib.sha256(text.encode('utf-8', 'surrogatepass')).hexdigest()[:8]}"


def shape_key(obj, name):
    """The shape key of `obj` that is the sculpt `name` in Daz Studio, or None (deleted or renamed since): the one it was
    noted for, else (sent before that was noted) the one whose name gives that one."""
    if obj.data.shape_keys is None:
        return None
    keys = obj.data.shape_keys.key_blocks
    note = sent.sculpts(obj).get(name)
    if note is not None:
        return keys.get(note["key"])
    daz = {str(m["name"]) for m in importer.records(obj, "dbb_morphs")}
    return next((kb for kb in keys[1:] if kb.name not in daz and safe_name(kb.name) == name), None)


def follow(obj, rec):
    """The shape keys of `obj` take the values Daz Studio has the sculpts of the record `rec` at, where it changed them
    since they were noted. Returns the names of those that keep the value the user gave them."""
    sculpts = rec.get("sculpts") or []
    if not sculpts or obj.data.shape_keys is None:
        return []
    ad = obj.data.shape_keys.animation_data
    driven = {fc.data_path for fc in ad.drivers} if ad is not None else set()
    notes, undone, kept, now = sent.sculpts(obj), sent.undone(obj), [], {}
    for s in sculpts:
        name, value = s["name"], float(s["value"])
        kb = shape_key(obj, name)
        if kb is None:
            continue
        was = notes[name]["value"] if name in notes else None
        new = was is None or abs(value - was) > SAME or name in undone
        if kb.path_from_id("value") not in driven and new and abs(kb.value - value) > SAME:
            if was is not None and min(abs(kb.value - was), abs(kb.value - undone.get(name, was))) <= SAME:
                kb.slider_min, kb.slider_max = min(kb.slider_min, value), max(kb.slider_max, value)
                kb.value = value
            else:
                kept.append(kb.name)
        sent.put_sculpt(obj, name, kb.name, value)
        if was is not None:
            sent.keep(obj, (sent.KEYS, name))
        now[name] = value
    meta = importer.records(obj, "dbb_morphs")
    if any(str(m["name"]) in now for m in meta):  # one that came in from Daz Studio
        for m in meta:
            m["value"] = now.get(str(m["name"]), m.get("value"))
        obj["dbb_morphs"] = meta
    return kept


def warn_kept(obj, names, report):
    if names:
        report.note(f"{obj.name}: shape keys keep the values you gave them: {some(names)}")


# ------------------------------------------------------------------ sculpted on the Basis

def on_basis(obj):
    """What the user changed on the reference shape (or the mesh) of `obj` since Daz Studio sent it: flat offsets in
    Blender metres (doubles), None when nothing moved by more than the tolerance figures are found with, or when what
    Daz Studio sent is not kept."""
    was = sent.rest(obj.data)
    if was is None:
        return None
    diff = importer.rest_coords(obj.data).astype(np.float64) - was
    return diff if np.abs(diff).max(initial=0.0) > importer.FIT_TOLERANCE_CM * axes.DAZ_TO_BLENDER_SCALE else None


def free_name(group, content_dir, author):
    """A shape key name for a sculpt on the Basis that no shape key of the welded objects `group` has, and whose morph
    file is not in `content_dir` yet: another scene's sculpt of the same figure would be written over."""
    taken = {n for o in group for n in sent.sculpts(o)}
    taken |= {safe_name(kb.name) for o in group if o.data.shape_keys for kb in o.data.shape_keys.key_blocks}
    taken |= {str(m["name"]) for o in group for m in importer.records(o, "dbb_morphs")}
    n = 1
    while True:
        name = NAME if n == 1 else f"{NAME} {n}"
        safe = safe_name(name)
        if safe not in taken and not (content_dir and any(os.path.exists(dson.morph_asset_location(
                content_dir, o["dbb_geometry_url"], safe, author)[0]) for o in group if o.get("dbb_geometry_url"))):
            return name
        n += 1


class BasisToKey:
    """What is sculpted on the Basis of each of `objects` moved into a new shape key `name` at 1: the mesh looks the same,
    its Basis is Daz Studio's again and every other key keeps its deltas. A `with` block that fails puts everything back
    as it was. No object may have a shape key `name`."""

    def __init__(self, objects, name):
        self.name = name
        self.objects = [o for o in objects if on_basis(o) is not None]
        self.was = []

    def __enter__(self):
        for obj in self.objects:
            keys = obj.data.shape_keys
            blocks = [] if keys is None else [_points(kb) for kb in keys.key_blocks]
            self.was.append((obj, importer.rest_coords(obj.data), blocks, obj.active_shape_key_index))
            self._move(obj)
        return self

    def __exit__(self, kind, _value, _trace):
        if kind is None:
            return
        for obj, here, blocks, active in self.was:
            if blocks:
                obj.shape_key_remove(obj.data.shape_keys.key_blocks[self.name])
                for kb, points in zip(obj.data.shape_keys.key_blocks, blocks):
                    kb.points.foreach_set("co", points)
                obj.active_shape_key_index = active
            else:
                obj.shape_key_clear()
            obj.data.vertices.foreach_set("co", here)
            obj.data.update()

    def _move(self, obj):
        diff, was, here = on_basis(obj), sent.rest(obj.data).copy(), importer.rest_coords(obj.data)
        if obj.data.shape_keys is None:
            obj.shape_key_add(name="Basis", from_mix=False)
        importer.move_mesh(obj, -diff)
        keys = obj.data.shape_keys
        keys.reference_key.points.foreach_set("co", was)
        obj.data.vertices.foreach_set("co", was)
        kb = obj.shape_key_add(name=self.name, from_mix=False)
        kb.points.foreach_set("co", here)
        kb.slider_min, kb.slider_max, kb.value = 0.0, 1.0, 1.0
        obj.active_shape_key_index = len(keys.key_blocks) - 1
        obj.data.update()


def _points(kb):
    out = np.empty(3 * len(kb.points), dtype=np.float32)
    kb.points.foreach_get("co", out)
    return out
