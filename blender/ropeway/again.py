# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A figure sent whole that was in the scene already (root plan item 125): the sidebar asks what to do with the two.

It came in as another figure, as always. As long as it is as it came in and nothing else was imported, Update the Old One
takes the package once more as an update of the figure that was there (resend.py, which keeps what was done to it) and then
deletes the new one with all it brought: the cameras, lights and props too that were there before as well, unless they were
changed since. Keep Both, and doing nothing, leaves both. ask() gives the Question, or None when
there is nothing to ask: which figure is meant cannot be told, or the new one wears what the old one does not have, which
an update does not bring.

A Question holds names and numbers, no objects: an undo makes those invalid.
"""

import collections
import itertools
import json
import re
import zlib

import bpy
import numpy as np

from . import exporter, importer, looks, rollback
from .language import some

SAME = 1e-6  # a number this close is the same
TIMELINE = {"fps": "render", "fps_base": "render", "frame_start": "", "frame_end": "", "frame_current": ""}  # name: owner
PICTURE = {k: "render" for k in ("resolution_x", "resolution_y", "pixel_aspect_x", "pixel_aspect_y")}  # goes with the camera
OWNER = TIMELINE | PICTURE
# of a modifier or a data-block: not what the user means by changing it
UNSEEN = {"name", "name_full", "show_expanded", "is_active", "execution_time", "persistent_uid", "use_pin_to_last", "tag",
          "preview", "use_fake_user", "use_extra_user", "animation_data", "users", "session_uid"}


def _by_uid():
    return {o.session_uid: o for o in bpy.data.objects}


def _what(obj):
    """What `obj` is in Daz Studio: its kind, the name it has there, what it was loaded from."""
    name = next((obj[k] for k in ("dbb_name", "dbb_camera", "dbb_light") if obj.get(k)), None)
    return obj.type, name or re.sub(r"\.\d{3,}$", "", obj.name), obj.get("dbb_asset_url") or ""


def _worn(top):
    """What hangs from the object `top`, at any depth, as Daz Studio names it."""
    return collections.Counter(map(_what, top.children_recursive))


def _moving(id_data):
    """Whether the data-block `id_data` has an animation: its values change with the frame."""
    ad = id_data.animation_data
    return ad is not None and (ad.action is not None or len(ad.nla_tracks) > 0)


def _driven(id_data):
    ad = id_data.animation_data
    return {fc.data_path for fc in ad.drivers} if ad is not None else set()


# ---------------------------------------------------------------- whether somebody changed it

def _settings(struct):
    """The settings of a modifier, a camera or a light, and of its nodes."""
    out = {k: v for k, v in looks.settings(struct).items() if k not in UNSEEN}
    if getattr(struct, "node_tree", None) is not None:
        out["nodes"] = looks.state(struct)["nodes"]
    return out


def _parts(o):
    """What the mesh of `o` has besides its points: weights, UVs, and which face has which material."""
    me = o.data
    if len(o.vertex_groups):
        yield np.array([x for v in me.vertices for g in v.groups for x in (v.index, g.group, g.weight)], dtype=np.float32)
    for layer in me.uv_layers:
        uv = np.empty(2 * len(me.loops), dtype=np.float32)
        layer.uv.foreach_get("vector", uv)
        yield uv
    slots = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", slots)
    yield slots


class _Look:
    """The object `rig` (a figure's armature, or a camera, a light, a prop) and what hangs from it as they are now: words()
    and numbers() for every redraw of the sidebar, contents() for a click."""

    def __init__(self, rig):
        driven, self.props, self.bones = _driven(rig), [], []
        if rig.type == "ARMATURE":
            self.props = [k for k, v in rig.items() if isinstance(v, float) and importer.prop_path(k) not in driven]
            self.bones = [pb.name for pb in rig.pose.bones if "dbb_center" in pb.bone]  # the others are helpers, driven
        self.keys = {}  # object uid -> the shape keys nothing drives
        for o in rig.children_recursive:
            keys = o.data.shape_keys if o.type == "MESH" else None
            if keys is not None:
                driven = _driven(keys)
                self.keys[o.session_uid] = [k.name for k in keys.key_blocks if k.path_from_id("value") not in driven]
        self.was = self.words(rig), self.numbers(rig)
        self.contents_were = self.contents(rig)

    def words(self, rig):
        out = [[_moving(rig), sum(len(pb.constraints) for pb in rig.pose.bones), len(rig.data.bones)]
               if rig.type == "ARMATURE" else [_moving(rig)]]
        for o in (rig, *rig.children_recursive):
            keys = o.data.shape_keys if o.type == "MESH" else None
            out.append([o.session_uid, o.parent.session_uid if o.parent else None, o.parent_bone, _moving(o),
                        o.data is not None and _moving(o.data), keys is not None and _moving(keys), len(o.data.vertices) if o.type == "MESH" else 0,
                        [m.type for m in o.modifiers], len(o.constraints),
                        [s.material.session_uid if s.material else None for s in o.material_slots]])
        return out

    def numbers(self, rig):
        out = []
        for o in (rig, *rig.children_recursive):
            if not _moving(o):
                out.extend(itertools.chain(*o.matrix_basis))
            if o.session_uid in self.keys and not _moving(o.data.shape_keys):
                blocks = o.data.shape_keys.key_blocks
                out.extend(blocks[name].value for name in self.keys[o.session_uid])
        if not _moving(rig):
            for name in self.bones:
                out.extend(itertools.chain(*rig.pose.bones[name].matrix_basis))
            out.extend(rig[name] for name in self.props)
        return np.array(out)

    @staticmethod
    def contents(rig):
        """A checksum of every shape with its weights, UVs and faces' materials, of every material, and of the settings of
        every modifier, camera and light."""
        out = {}
        for o in (rig, *rig.children_recursive):
            said = [_settings(m) for m in o.modifiers]
            if o.type in ("CAMERA", "LIGHT") and not _moving(o.data):
                said.append(_settings(o.data))
            out[o.session_uid, "settings"] = zlib.crc32(json.dumps(said, sort_keys=True).encode())
            if o.type == "MESH":
                out[o.session_uid, "parts"] = [zlib.crc32(part.tobytes()) for part in _parts(o)]
                keys = o.data.shape_keys
                for points in [k.points for k in keys.key_blocks] if keys else [o.data.vertices]:
                    flat = np.empty(3 * len(points), dtype=np.float32)
                    points.foreach_get("co", flat)
                    out.setdefault(o.session_uid, []).append(zlib.crc32(flat.tobytes()))
            for s in o.material_slots:
                if s.material is not None and s.material.session_uid not in out:
                    out[s.material.session_uid] = zlib.crc32(json.dumps(looks.state(s.material), sort_keys=True).encode())
        return out

    def same(self, rig):
        words, numbers = self.was
        if self.words(rig) != words:
            return False
        now = self.numbers(rig)
        return len(now) == len(numbers) and bool(np.all(np.abs(now - numbers) <= SAME))

    def same_contents(self, rig):
        return self.contents(rig) == self.contents_were

    def untouched(self, rig):
        try:
            return self.same(rig) and self.same_contents(rig)
        except (KeyError, IndexError, ReferenceError, AttributeError):  # a part of it is gone
            return False


# ---------------------------------------------------------------- the question

class Question:
    """`manifest`: of the package that came in; `pairs`: (record id, (mesh, armature) that were there, the new armature)
    of each of its figures; `snapshot`: the rollback.Snapshot from before; `twice`: the cameras, lights, props and groups
    that came in beside the figures and that were in the scene before as well; `more`: those that were not."""

    def __init__(self, context, manifest, pairs, snapshot, twice, more):
        self.manifest = manifest
        self.pairs = [(rid, mesh.session_uid, old.session_uid, new.session_uid) for rid, (mesh, old), new in pairs]
        self.new = some([new.name for _rid, _old, new in pairs])
        self.text = f"{self.new} came in beside {some([old.name for _rid, (_mesh, old), _new in pairs])}"
        self.looks = {new.session_uid: _Look(new) for _rid, _old, new in pairs}
        self.twice = {o.session_uid: _Look(o) for o in twice}
        self.more = [o.session_uid for o in more]
        self.made = {b.session_uid for b in snapshot.new_ids()}
        self.imports = rollback.imports
        self.scene = context.scene.session_uid
        self.settings = [(name, was, getattr(struct, name)) for struct, name, was in snapshot.settings
                         if name in OWNER and was != getattr(struct, name)]
        self.camera = next((was.session_uid for _s, name, was in snapshot.settings if name == "camera" and was), None)
        self.came_with = context.scene.camera and context.scene.camera.session_uid

    def open(self):
        """Whether it can still be asked: the figures are there, the new ones as they came in, and that was the last
        import."""
        if rollback.imports != self.imports:
            return False
        objects = _by_uid()
        if any(uid not in objects for _r, *uids in self.pairs for uid in uids):
            return False
        try:
            return all(look.same(objects[uid]) for uid, look in self.looks.items())
        except (KeyError, IndexError, ReferenceError, AttributeError):  # a bone, a shape key or a slider is gone
            return False

    def changed(self, context):
        """Whether somebody changed a shape or a material of a new figure, which open() does not look at."""
        objects = _by_uid()
        with exporter.edits_in_mesh(context):
            return not all(look.same_contents(objects[uid]) for uid, look in self.looks.items())

    def request(self):
        """What link.import_request takes to update the old ones."""
        return {"manifest": self.manifest, "options": {"update_figure": True, "update_materials": True}, "again": self}

    def onto(self):
        """Record id -> (figure mesh, armature) to update."""
        objects = _by_uid()
        return {rid: (objects[mesh], objects[old]) for rid, mesh, old, _new in self.pairs}

    def remove(self, context):
        """Deletes the new figures with what hangs from them, the other new objects the scene had before as well, and all
        that was only theirs; gives the timeline back where the import changed it, and the scene its camera and picture
        size when the camera goes that came with them. An object changed since it came in stays. Returns the names: (the
        figures, the other objects that went, those that were changed, those the scene did not have before)."""
        objects = _by_uid()
        rigs = [objects[uid] for uid in self.looks]
        there = [(objects[uid], look) for uid, look in self.twice.items() if uid in objects]
        gone, stay = [], []
        with exporter.edits_in_mesh(context):
            for o, look in there:
                (gone if look.untouched(o) else stay).append(o)
        names = tuple([o.name for o in some_] for some_ in
                      (rigs, gone, stay, [objects[uid] for uid in self.more if uid in objects]))
        going = {o.session_uid: o for r in (*rigs, *gone) for o in (r, *r.children_recursive)}
        scene = context.scene
        looked_through = scene.camera and scene.camera.session_uid
        bpy.data.batch_remove(list(going.values()))
        if looked_through in going and self.camera in objects and self.camera not in going:
            scene.camera = objects[self.camera]
        while True:  # a material goes, then its images
            idle = [b for blocks in rollback.id_collections() for b in blocks if b.session_uid in self.made and
                    (not b.all_objects and not b.children if isinstance(b, bpy.types.Collection) else not b.users)]
            if not idle:
                break
            bpy.data.batch_remove(idle)
        if scene.session_uid == self.scene:
            for name, was, came in self.settings:
                struct = getattr(scene, OWNER[name]) if OWNER[name] else scene
                if getattr(struct, name) == came and (name in TIMELINE or self.came_with in going):
                    setattr(struct, name, was)
        return names


def _beside(context, snapshot, rigs):
    """What an import made besides the figures `rigs` and what hangs from them: (the objects the scene had before as well,
    the ones that are new). One that others hang from stands for them all."""
    made = {o.session_uid: o for o in snapshot.new_ids() if isinstance(o, bpy.types.Object)}
    figures = {o.session_uid for r in rigs for o in (r, *r.children_recursive)}
    before = [o for o in context.scene.objects if o.session_uid not in made and importer.from_daz(o)]
    twice, more = [], []
    for o in context.scene.objects:
        if o.session_uid not in made or o.session_uid in figures or o.parent is not None and o.parent.session_uid in made:
            continue
        same = next((b for b in before if _what(b) == _what(o) and not _worn(o) - _worn(b)), None)
        if same is None:
            more.append(o)
        else:
            before.remove(same)
            twice.append(o)
    return twice, more


def ask(context, snapshot, folder, result):
    """The Question about the import `result` of the package in `folder`, whose rollback.Snapshot is `snapshot`; None when
    there is nothing to ask. The warnings of `result` then point to the sidebar."""
    again = result.get("again") or []
    if not again or len(again) != len(result["armatures"]) or result.get("instances") or \
            any("attached_to" in o for o in result["objects"].values()):
        return None
    objects = bpy.data.objects
    pairs = [(a["record"], [objects[name] for name in a["meant"]], objects[a["armature"]]) for a in again if a["meant"]]
    if len({old for _r, (_m, old), _n in pairs}) != len(again):
        return None
    for _rid, (mesh, old), new in pairs:
        if new.parent is not None or _worn(new) - _worn(old) or \
                any(x.library or x.override_library for x in (mesh, mesh.data, old, old.data)):
            return None
    question = Question(context, f"{folder}/manifest.json", pairs, snapshot,
                        *_beside(context, snapshot, [new for _r, _o, new in pairs]))
    for a in again:
        result["warnings"] = [a["ask"] if w == a["warning"] else w for w in result["warnings"]]
    return question
