# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A Daz figure for a game engine: an FBX file for Unity or Unreal, and next to it what drives its corrective shapes
(root plan item 114, spec/ENGINE.md); its materials as pictures: engine_textures.py.

Blender's own FBX export of an imported figure loses every shape key without a word (its Subdivision, collision and
geograft modifiers), scales the skeleton by 100 and brings helper bones along. Here copies are exported, from a scene of
their own: the figure's shape as it is now, at rest, on Daz's bones only, geografts welded in, hidden faces left out, with
the ARKit names and the pose correctives as shape keys. The figure and the scene end exactly as they were.
"""

import array
import contextlib
import json
import math
import os
import time

import bpy
import numpy as np
from mathutils import Matrix

from . import arkit_bake, capture, engine_textures, exporter, hidden, importer, rigify_rig
from .dbb_format import engine, sliders
from .engine_textures import EngineError
from .language import some

TARGETS = {"UNITY": "Unity", "UNREAL": "Unreal Engine"}
MAX_BONES = {"UNITY": 0, "UNREAL": 12}  # on one vertex, 0 for all; Unreal takes no more
UNITY_BONES = 4  # what Unity keeps unless its import settings say more
CM = 100.0
MOVED_M = 1e-6  # a shape moves a vertex by more than this (0.0001 cm), or the vertex is left out of the shape
LEAST_M = 1e-5  # ... and some vertex by more than this (0.001 cm), or the mesh does without the shape
TURNED = 1e-5  # a slider that changes a bone's matrix by more turns it
ROOT = "root"  # the armature object: Unreal makes its root bone from it
Y_UP = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))  # Blender's axes to the file's


# ------------------------------------------------------------------ what goes out

class _Mesh:
    """A mesh of the file: `parts`, the figure's mesh and the geografts welded into it, or one mesh; `bone`: the one that
    holds it, None when the armature deforms it"""

    def __init__(self, parts, bone=None):
        self.parts, self.bone = parts, bone
        self.name = parts[0].name


def _sources(context, rig, bones):
    """(the meshes of the file, warnings about what is not in it)"""
    members = arkit_bake.members(rig)
    here = context.view_layer.objects

    def shown(o):
        return o.name in here and o.visible_get() and not o.hide_render

    def drawn_by(o):  # a geograft is part of its figure's mesh, whatever its own switches say
        seen = []
        while o.get("dbb_graft_target") in members and o not in seen:
            seen.append(o)
            o = o["dbb_graft_target"]
        return o

    parts, left = {}, {}
    for o in members:
        top = drawn_by(o)
        if not o.data.polygons or o.name not in here:
            continue
        if shown(top):
            parts.setdefault(top.name, []).append(o)
        elif o == top:
            left.setdefault("hidden", []).append(o.name)
    meshes = [_Mesh([bpy.data.objects[top]] + [o for o in its if o.name != top]) for top, its in parts.items()]
    others = {o for o in bpy.data.objects if o.get("dbb_strand_surface") in members or o.get("dbb_shell_target") in members}
    for o in sorted(others | set(rig.children_recursive), key=lambda o: o.name):
        if o in members or o.type in {"EMPTY", "LIGHT", "CAMERA"} or not shown(o):
            continue
        chain = [o]
        while chain[-1].parent not in (None, rig):
            chain.append(chain[-1].parent)
        top = chain[-1]
        if o.type == "ARMATURE":
            kind = "figure"
        elif any(x.type == "ARMATURE" for x in chain):
            continue  # with that figure
        elif o.type == "CURVES":
            kind = "hair"
        elif "dbb_shell_target" in o:
            kind = "shell"
        elif o.type != "MESH" or not o.data.polygons:
            kind = "other"
        elif top.parent_type != "BONE" or top.parent_bone not in bones:
            kind = "loose"
        else:
            meshes.append(_Mesh([o], top.parent_bone))
            continue
        left.setdefault(kind, []).append(o.name)
    return meshes, [_left_out(kind, some(names)) for kind, names in left.items()]


def _left_out(kind, names):
    text = {"hidden": f"Hidden, so not in the file: {names}",
            "figure": f"A figure of its own, so not in the file: {names}",
            "hair": f"Strand hair is not in the file: {names}",
            "shell": f"Shells are not in the file: {names}",
            "other": f"Not a mesh, so not in the file: {names}",
            "loose": f"Held by no bone, so not in the file: {names}"}
    return text[kind]


# ------------------------------------------------------------------ the figure at rest

def _flat(matrices):
    return array.array("d", [x for m in matrices for row in m for x in row])


def _is_identity(m, eps=1e-7):
    return all(abs(m[i][j] - (i == j)) <= eps for i in range(4) for j in range(4))


class _Skeleton:
    """Daz's bones of `rig`: in the armature (`rest`), and as `AtRest` stands them (`posed`, with the figure's scale)"""

    def __init__(self, rig, scale):
        self.scale = scale
        bones = [b for b in rig.data.bones if "dbb_center" in b]
        self.names = [b.name for b in bones]
        self.at = {n: i for i, n in enumerate(self.names)}
        parents = []
        for b in bones:
            up = b.parent
            while up is not None and up.name not in self.at:
                up = up.parent
            parents.append(self.at[up.name] if up is not None else -1)
        self.parents = array.array("i", parents)
        self.rest = [b.matrix_local.copy() for b in bones]
        self.lengths = [b.length for b in bones]
        self.orders = [rig.pose.bones[n].rotation_mode for n in self.names]

    def stand(self, rig):
        """Read where the bones stand now, and their joints (moved by shape sliders: importer.add_slider_helpers)"""
        self.posed = [self.scale @ rig.pose.bones[n].matrix for n in self.names]
        centres = array.array("d")
        for n in self.names:
            helper = rig.pose.bones.get(importer.helper_name(n, "pivot+"))
            centres.extend(helper.matrix_basis.translation if helper is not None else (0.0, 0.0, 0.0))
        self.made, self.starts = engine.skeleton(self.parents, _flat(self.rest), _flat(self.posed), centres)
        self.skin = [p @ (self.scale @ m).inverted() for p, m in zip(self.posed, self.rest)]
        self.still = all(_is_identity(m.to_3x3().to_4x4(), 1e-6) for m in self.skin)  # a shape moves as it is


def _measure(context, rig, objs, scale):
    """{object name: its vertices as the figure is evaluated now, in the armature's space with the figure's scale}"""
    local = arkit_bake.positions(context, objs)
    to_rig = scale @ rig.matrix_world.inverted()
    out = {}
    for o in objs:
        co, m = local[o.name].reshape(-1, 3), to_rig @ o.matrix_world
        out[o.name] = co if _is_identity(m) else _moved(co, m)
    return out


def _moved(points, m, place=True):
    m = np.array(m, dtype=np.float64)
    return (points @ m[:3, :3].T + (m[:3, 3] if place else 0.0)).astype(np.float32)


def _sparse(delta):
    """(indices, moves) of the vertices `delta` moves, None when that is nothing to see"""
    if not delta.size or np.abs(delta).max() <= LEAST_M:
        return None
    index = np.flatnonzero((np.abs(delta) > MOVED_M).any(axis=1))
    return index, delta[index]


def _under(rig, names):
    """`names` and every bone below them"""
    out = {n for n in names if n in rig.data.bones}
    return out | {c.name for n in out for c in rig.data.bones[n].children_recursive}


def _slider_shapes(context, rig, objs, skeleton, base, props, body):
    """({key: {object name: sparse move}}, keys left out): each of `props` ({key: property}) at 1 alone. `body`: leave out
    those that turn a bone below no head."""
    head = _under(rig, [b.name for b in rig.data.bones if b.name.lower() == "head"]) if body else set()
    watched = [(i, n) for i, n in enumerate(skeleton.names) if n not in head] if body else []
    found, turning = {}, []
    for key, prop in props.items():
        rig[prop] = 1.0
        rig.update_tag()
        now = _measure(context, rig, objs, skeleton.scale)
        turns = any(max(abs(a - b) for r, q in zip(skeleton.scale @ rig.pose.bones[n].matrix, skeleton.posed[i])
                        for a, b in zip(r, q)) > TURNED for i, n in watched)
        rig[prop] = 0.0
        if turns:
            turning.append(key)
            continue
        moves = {n: _sparse(now[n] - base[n]) for n in now}
        moves = {n: m for n, m in moves.items() if m is not None}
        if moves:
            found[key] = moves
    rig.update_tag()
    return found, turning


def _chains(rig, objs):
    """({object name: its kept formulas and those of the figures it is fitted to}) of the meshes that have some"""
    kept = {}
    for o in objs:
        k = importer.kept_formulas(o)
        if k is not None:
            kept[o.name] = dict(k, id=k.get("id") or o.get("dbb_id"))
    by_id = {k["id"]: k for k in kept.values()}
    root = rig.get("dbb_id")
    for k in kept.values():
        if k["id"] == root:
            k["conform_target"] = None
        elif k.get("conform_target") not in by_id:
            k["conform_target"] = root
    return {name: importer._fitted_chain(k, by_id) for name, k in kept.items()}


def _corrective_shapes(rig, objs, skeleton, held, fixed):
    """([{"name", "object", "control", "less", "rest", "move"}], the Control records of the file, the bones they read):
    the keys whose value follows the pose. `held`: {object name: its weights}; `fixed`: slider id -> value."""
    chains = _chains(rig, objs)
    if not chains:
        return [], [], []
    shapes, controls, bones = engine.driven(list(chains.values()), fixed)
    by_name = {o.name: o for o in objs}
    out = []
    for name, its in zip(chains, shapes):
        o = by_name[name]
        keys = o.data.shape_keys
        to_rig = skeleton.scale @ rig.matrix_world.inverted() @ o.matrix_world
        for key, control, less in its:
            kb = keys.key_blocks.get(key) if keys is not None else None
            if control is None or kb is None:
                continue
            delta = np.empty((2, 3 * len(kb.points)), dtype=np.float32)
            kb.points.foreach_get("co", delta[0])
            kb.relative_key.points.foreach_get("co", delta[1])
            delta = (delta[0] - delta[1]).reshape(-1, 3)
            if not _is_identity(to_rig):
                delta = _moved(delta, to_rig, place=False)
            if not skeleton.still and name in held:
                delta = np.asarray(engine.carried(np.ascontiguousarray(delta).ravel(), held[name], _flat(skeleton.skin)),
                                   dtype=np.float32).reshape(-1, 3)
            move = _sparse(delta)
            if move is not None:  # the rest shape has what the key adds at rest
                out.append({"name": key, "object": name, "control": control, "less": less + kb.value, "rest": kb.value,
                            "move": move})
    used = _used(controls, {s["control"] for s in out})
    read = {i["bone"] for c in used for i in c["inputs"] if "bone" in i}
    return out, used, [b for b in bones if b in read]


def _used(controls, roots):
    """The records `roots` (ids) and what they read, in their order"""
    wanted = set(roots)
    for c in reversed(controls):  # each comes after those it reads
        if c["id"] in wanted:
            wanted |= {i["control"] for i in c["inputs"] if "control" in i}
    return [c for c in controls if c["id"] in wanted]


# ------------------------------------------------------------------ weights and meshes

def _weights(o, skeleton, bone, limit):
    """`engine.weights` of the mesh object `o`: its vertex groups named after Daz's bones, or all of it on `bone`"""
    count = len(o.data.vertices)
    if bone is not None:
        return engine.weights(array.array("I", range(count)), array.array("I", [skeleton.at[bone]]) * count,
                              array.array("f", [1.0]) * count, count, limit)
    index = {g.index: skeleton.at[g.name] for g in o.vertex_groups if g.name in skeleton.at}
    verts, bones, weights = array.array("I"), array.array("I"), array.array("f")
    for v in o.data.vertices:
        for g in v.groups:
            if g.group in index:
                verts.append(v.index)
                bones.append(index[g.group])
                weights.append(g.weight)
    return engine.weights(verts, bones, weights, count, limit)


def _attribute(me, name, dtype, count, missing):
    values = np.full(count, missing, dtype=dtype)
    a = me.attributes.get(name)
    if a is not None and len(a.data) == count:
        a.data.foreach_get("value", values)
    return values


class _Joined:
    """The mesh of the file `mesh` stands for: what its parts are made one from (engine.join)"""

    def __init__(self, mesh):
        parts = self.parts = mesh.parts
        self.offsets, total = {}, 0
        for o in parts:
            self.offsets[o.name] = total
            total += len(o.data.vertices)
        sizes, corners, same, drop = [], [], [], []
        self.smooth, slots, self.materials = [], [], []
        for o in parts:
            me = o.data
            n = len(me.loops)
            c, s = np.empty(n, dtype=np.int32), np.empty(len(me.polygons), dtype=np.int32)
            me.loops.foreach_get("vertex_index", c)
            me.polygons.foreach_get("loop_total", s)
            corners.append(c + self.offsets[o.name])
            sizes.append(s)
            pair = np.full(len(me.vertices), -1, dtype=np.int32)
            target = o.get("dbb_graft_target")
            if target in parts:
                own = _attribute(me, importer.GRAFT_PAIR, np.int32, len(pair), -1)
                pair = np.where(own >= 0, own + self.offsets[target.name], -1)
            same.append(pair)
            gone = np.zeros(len(s), dtype=bool)
            for name in (importer.GRAFT_HIDDEN, hidden.FACES, hidden.RENDER_FACES):
                gone |= _attribute(me, name, bool, len(s), False)
            drop.append(gone)
            flat, slot = np.empty(len(s), dtype=bool), np.empty(len(s), dtype=np.int32)
            me.polygons.foreach_get("use_smooth", flat)
            me.polygons.foreach_get("material_index", slot)
            self.smooth.append(flat)
            slots.append(slot + len(self.materials))
            self.materials += [s.material for s in o.material_slots] or [None]
        j = engine.join(np.concatenate(sizes).astype(np.uint32), np.concatenate(corners).astype(np.uint32),
                        np.concatenate(same).astype(np.int32), np.concatenate(drop).astype(np.uint8))
        self.verts, faces, self.sizes, self.loops, self.corners = (
            np.asarray(j[k], dtype=np.uint32) for k in ("verts", "faces", "sizes", "loops", "corners"))
        self.index = np.full(total, -1, dtype=np.int64)  # a vertex of the parts -> the mesh's, -1 for one it has not
        self.index[self.verts] = np.arange(len(self.verts))
        self.smooth, self.uv = np.concatenate(self.smooth)[faces], self.uv_map()
        used, self.slots = np.unique(np.concatenate(slots)[faces], return_inverse=True)
        self.materials = [self.materials[i] for i in used]
        self.triangles = int((self.sizes.astype(np.int64) - 2).sum())

    def uv_map(self, name=None):
        """Where its corners are in the UV map `name`; in the one that is drawn, for None and where a part has no such map"""
        uv = []
        for o in self.parts:
            layers = o.data.uv_layers
            layer = layers.get(name) if name is not None else None
            layer = layer or next((x for x in layers if x.active_render), None)
            at = np.zeros(2 * len(o.data.loops), dtype=np.float32)
            if layer is not None:
                layer.uv.foreach_get("vector", at)
            uv.append(at.reshape(-1, 2))
        return np.concatenate(uv)[self.loops]

    def points(self, by_object):
        return np.concatenate([by_object[n] for n in self.offsets])[self.verts]

    def move(self, by_object):
        """The sparse moves {object name: move} of its parts as one, or None"""
        index, moves = [], []
        for name, offset in self.offsets.items():
            if name in by_object:
                i, m = by_object[name]
                i = self.index[i + offset]
                index.append(i[i >= 0])
                moves.append(m[i >= 0])
        if not sum(map(len, index)):
            return None
        return np.concatenate(index), np.concatenate(moves)


def _shape_list(joined, sliders_found, correctives):
    """[(key, sparse move, its entry in the JSON file or None, value at rest)] of one mesh of the file"""
    out = [(key, joined.move(by_object), None, key) for key, by_object in sliders_found.items()]
    taken = set(sliders_found)
    same = {}  # a corrective of the body and a geograft's of the same name are one shape when they follow the same thing
    for s in correctives:
        if s["object"] in joined.offsets:
            same.setdefault((s["name"], s["control"], round(s["less"], 6)), []).append(s)
    for (name, control, _less), its in same.items():
        key, n = name, 2
        while key in taken:
            key, n = f"{name} {n}", n + 1
        move = joined.move({s["object"]: s["move"] for s in its})
        if move is not None:
            taken.add(key)
            out.append((key, move, {"shape": key, "control": control, "less": its[0]["less"]}, its[0]))
    return [s for s in out if s[1] is not None]


# ------------------------------------------------------------------ the animation

@contextlib.contextmanager
def _frames_scene(context, rig, objs):
    """A scene with `rig` and the meshes `objs` only, their modifiers off, whose frames can be shown without the user's
    scene leaving its own; what the animation set in them is put back at the end. Gives (scene, dependency graph)."""
    home = context.scene
    scene = bpy.data.scenes.new("Ropeway frames")
    modifiers = [(m, m.show_viewport) for o in objs for m in o.modifiers]
    saved = []
    try:
        scene.render.fps, scene.render.fps_base = home.render.fps, home.render.fps_base
        for o in (rig, *objs):
            scene.collection.objects.link(o)
        for m, _ in modifiers:
            m.show_viewport = False
        with context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            graph = bpy.context.evaluated_depsgraph_get()
        saved = arkit_bake.animated({i.original for i in graph.ids})
        yield scene, graph
    finally:
        bpy.data.scenes.remove(scene)
        for m, on in modifiers:
            m.show_viewport = on
        arkit_bake.put_back(saved)
        rig.update_tag()
        context.view_layer.update()


@contextlib.contextmanager
def _held_still(rig, values):
    """The properties `values` ({name: value}) of `rig` at those values whatever animates them"""
    paths = {importer.prop_path(n) for n in values}
    curves = [fc for fc in [*rigify_rig.all_curves(rig), *(rig.animation_data.drivers if rig.animation_data else ())]
              if fc.data_path in paths]
    was = [fc.mute for fc in curves]
    kept = {n: rig[n] for n in values}

    def touch():
        for fc in curves:
            fc.id_data.update_tag()
        rig.update_tag()

    try:
        for fc in curves:
            fc.mute = True
        for n, v in values.items():
            rig[n] = v
        touch()
        yield
    finally:
        for fc, mute in zip(curves, was):
            fc.mute = mute
        for n, v in kept.items():
            rig[n] = v
        touch()


def _sample(context, rig, objs, skeleton, props, fixed, correctives, first, last):
    """What moves at every frame: {"moves": [each bone's], "values": {slider key: [value]}, "correctives": {(object, key):
    [value]}, "object": [the figure's place from where it starts]}. `props`: {key: property} of the shapes the file has
    of sliders, whose part in the bones is left out: the shapes have it."""
    frames = range(first, last + 1)
    out = {"frames": list(frames), "moves": [], "values": {k: [] for k in props}, "object": [],
           "correctives": {(s["object"], s["name"]): [] for s in correctives}}
    keyed = [o for o in objs if o.data.shape_keys is not None]
    with _frames_scene(context, rig, keyed) as (scene, graph):
        if props:
            for f in frames:
                scene.frame_set(f)
                now = rig.evaluated_get(graph)
                for key, prop in props.items():
                    out["values"][key].append(float(now[prop]))
        with _held_still(rig, {**fixed, **dict.fromkeys(props.values(), 0.0)}):
            start = None
            for f in frames:
                scene.frame_set(f)
                now = rig.evaluated_get(graph)
                pose = now.pose.bones
                moved = engine.moves(skeleton.parents, _flat(skeleton.posed), skeleton.made,
                                     _flat(skeleton.scale @ pose[n].matrix for n in skeleton.names))
                out["moves"].append(engine.turned(moved, CM, False))
                loc, rot, _ = now.matrix_world.decompose()
                place = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
                start = start or place.inverted()
                place = start @ place
                place.translation *= CM
                out["object"].append(place)
                for s in correctives:
                    keys = bpy.data.objects[s["object"]].data.shape_keys.evaluated_get(graph)
                    out["correctives"][s["object"], s["name"]].append(keys.key_blocks[s["name"]].value - s["rest"])
    return out


def _key(owner, path, frames, rows, rest):
    """`path` of `owner` (each row its value, or all its components) keyed at `frames`, and `rest` at the frame before
    them: the file's nodes stand as the scene's own frame has them, which must be at rest"""
    frames, rows = [frames[0] - 1, *frames], [rest, *rows]
    columns = list(zip(*rows)) if isinstance(rest, tuple) else None
    if columns is None:
        capture.write_keys(owner, path, -1, frames, rows)
        return
    for i, values in enumerate(columns):
        capture.write_keys(owner, path, i, frames, values)


def _transforms(matrices):
    """(places, rotations, scales), a tuple each, of the 4x4 `matrices`"""
    parts = [m.decompose() for m in matrices]
    return [tuple(p[0]) for p in parts], [tuple(p[1]) for p in parts], [tuple(p[2]) for p in parts]


def _key_armature(arm, sampled, names, upright):
    frames = sampled["frames"]
    for i, name in enumerate(names):
        rows = [Matrix([m[16 * i + 4 * r:16 * i + 4 * r + 4] for r in range(4)]) for m in sampled["moves"]]
        arm.pose.bones[name].rotation_mode = "QUATERNION"
        path = f'pose.bones["{bpy.utils.escape_identifier(name)}"].'
        for what, values, rest in zip(("location", "rotation_quaternion", "scale"), _transforms(rows),
                                      ((0.0,) * 3, (1.0, 0.0, 0.0, 0.0), (1.0,) * 3)):
            _key(arm, path + what, frames, values, rest)
    if any(not _is_identity(m, 1e-6) for m in sampled["object"]):
        places, turns, _ = _transforms(m @ upright for m in sampled["object"])
        arm.rotation_mode = "QUATERNION"
        _key(arm, "location", frames, places, (0.0,) * 3)
        _key(arm, "rotation_quaternion", frames, turns, tuple(upright.to_quaternion()))


# ------------------------------------------------------------------ the file

@contextlib.contextmanager
def _selection_kept(context):
    layer = context.view_layer
    active, selected = layer.objects.active, [o for o in layer.objects if o.select_get()]
    try:
        yield
    finally:
        for o in layer.objects:
            o.select_set(o in selected)
        layer.objects.active = active


class _Copies:
    """The objects of the file, in a scene of their own; `remove` takes everything away again. They carry the names of
    the objects they stand for, which are called something else meanwhile."""

    def __init__(self, title):
        self.renamed, self.objects, self.data = [], [], []
        self.scene = bpy.data.scenes.new(title)
        self.scene.unit_settings.system = "METRIC"
        self.scene.unit_settings.scale_length = 0.01  # the numbers are centimetres

    def named(self, collection, name):
        """`name`, free in `collection`"""
        other = collection.get(name)
        if other is not None and other.library is None:
            self.renamed.append((other, name))
            other.name = f"ropeway {len(self.renamed)}"
        return name

    def name_of(self, data):
        """The user's name of `data`, whatever it is called meanwhile"""
        return next((name for other, name in self.renamed if other == data), data.name)

    def add(self, name, data_of, make):
        data = make(self.named(data_of, name))
        self.data.append((data_of, data))
        o = bpy.data.objects.new(self.named(bpy.data.objects, name), data)
        self.objects.append(o)
        return o

    def remove(self):
        used = [x.animation_data.action for o in self.objects for x in (o, getattr(o.data, "shape_keys", None))
                if x is not None and x.animation_data is not None and x.animation_data.action is not None]
        for o in self.objects:
            bpy.data.objects.remove(o)
        for collection, data in self.data:
            collection.remove(data)
        for action in used:
            bpy.data.actions.remove(action)
        bpy.data.scenes.remove(self.scene)
        for other, name in reversed(self.renamed):
            other.name = name


def _file_points(points, y_up):
    """Points in metres, Z up, as the file's data has them"""
    points = points * np.float32(CM)
    return points if not y_up else np.stack((points[:, 0], points[:, 2], -points[:, 1]), axis=1)


def _make_armature(context, copies, skeleton, y_up):
    arm = copies.add(ROOT, bpy.data.armatures, bpy.data.armatures.new)
    flat = engine.turned(skeleton.made, CM, y_up)
    size = sum(skeleton.scale[i][i] for i in range(3)) / 3.0 * CM

    def add(edit_bones):
        for i, name in enumerate(skeleton.names):
            eb = edit_bones.new(name)
            eb.head, eb.tail = (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)
            eb.matrix = Matrix([flat[16 * i + 4 * r:16 * i + 4 * r + 4] for r in range(4)])
            eb.length = max(skeleton.lengths[i] * size, 0.01)
        for i, up in enumerate(skeleton.parents):
            if up >= 0:
                edit_bones[skeleton.names[i]].parent = edit_bones[skeleton.names[up]]

    context.scene.collection.objects.link(arm)  # Blender edits bones in the window's scene only
    try:
        importer._edit_bones(context, arm, add)
    finally:
        context.scene.collection.objects.unlink(arm)
    copies.scene.collection.objects.link(arm)
    if y_up:  # the exporter turns Z up into Y up, which the data is already
        arm.rotation_mode = "QUATERNION"
        arm.rotation_quaternion = Y_UP.inverted().to_quaternion()
    return arm


def _make_mesh(copies, arm, name, joined, base, shapes, held, skeleton, y_up):
    me_of = copies.add(name, bpy.data.meshes, bpy.data.meshes.new)
    me = me_of.data
    points = joined.points(base)
    me.vertices.add(len(points))
    me.vertices.foreach_set("co", _file_points(points, y_up).ravel())
    me.loops.add(len(joined.corners))
    me.loops.foreach_set("vertex_index", joined.corners.astype(np.int32))
    me.polygons.add(len(joined.sizes))
    me.polygons.foreach_set("loop_start", (np.cumsum(joined.sizes) - joined.sizes).astype(np.int32))
    for m in joined.materials:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", joined.slots.astype(np.int32))
    me.update(calc_edges=True)
    me.uv_layers.new(name="UVMap", do_init=False).uv.foreach_set("vector", joined.uv.ravel())
    me.polygons.foreach_set("use_smooth", joined.smooth)
    copies.scene.collection.objects.link(me_of)
    if shapes:
        me_of.shape_key_add(name="Basis", from_mix=False)
        for key, (index, move), _entry, _source in shapes:
            kb = me_of.shape_key_add(name=key, from_mix=False)
            if kb.name != key:
                raise EngineError(f"{name}: the shape key name {key} is too long for Blender")
            moved = points.copy()
            moved[index] += move
            kb.points.foreach_set("co", _file_points(moved, y_up).ravel())
            kb.slider_min, kb.slider_max = -importer.SHAPE_KEY_LIMIT, importer.SHAPE_KEY_LIMIT
    groups = {}
    for part, w in held.items():
        index = joined.index[np.asarray(w["verts"], dtype=np.int64) + joined.offsets[part]]
        for v, b, weight in zip(index.tolist(), w["bones"], w["weights"]):
            if v >= 0:
                g = groups.get(b)
                if g is None:
                    g = groups[b] = me_of.vertex_groups.new(name=skeleton.names[b])
                g.add([v], weight, "REPLACE")
    me_of.modifiers.new("Armature", "ARMATURE").object = arm
    me_of.parent = arm
    return me_of


def _write_fbx(context, scene, path, animation):
    with context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        bpy.context.evaluated_depsgraph_get()
        for o in scene.objects:
            o.update_tag()
        scene.view_layers[0].update()  # writes where each object is into it, where the exporter reads it
        try:
            bpy.ops.export_scene.fbx(
                filepath=path, check_existing=False, use_selection=False, global_scale=1.0, apply_unit_scale=True,
                apply_scale_options="FBX_SCALE_NONE", use_space_transform=True, bake_space_transform=False,
                object_types={"ARMATURE", "MESH"}, use_mesh_modifiers=False, mesh_smooth_type="FACE",
                use_custom_props=False, add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
                use_armature_deform_only=False, armature_nodetype="NULL", bake_anim=animation,
                bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
                bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
                path_mode="AUTO", embed_textures=False, batch_mode="OFF", axis_forward="-Z", axis_up="Y")
        except RuntimeError as e:
            raise EngineError(f"Blender's FBX export failed: {str(e).strip()}") from None


def companion(path):
    """Where the JSON file of the FBX file `path` goes"""
    return os.path.splitext(path)[0] + ".correctives.json"


def export(context, rig, path, target="UNITY", arkit=True, correctives=True, others=False, animation=False, textures=0):
    """Write the figure of the Daz armature `rig` to the FBX file `path` for `target` (a key of TARGETS), and what drives
    its correctives beside it. `arkit`: the ARKit names as shape keys; `correctives`: the pose correctives; `others`: the
    figure's other face and pose sliders; `animation`: the scene's frame range, baked; `textures`: the materials painted as
    pictures of at most so many pixels across (0: the file has the figure's own pictures). Returns a dict: "path",
    "correctives" (the JSON file), "pictures" (theirs, None without), "meshes" [{"name", "triangles", "materials", "shapes",
    "bones"}], "materials", "largest_texture", "shape_keys", "bones", "frames", "warnings", "seconds", "painting_seconds".
    Raises EngineError; whatever happens, the scene stays as it is, and a file that was there stays until the new one is
    whole."""
    t0 = time.monotonic()
    if not os.path.isdir(os.path.dirname(path)):
        raise EngineError(f"The folder {os.path.dirname(path)} does not exist")
    if "fbx" not in dir(bpy.ops.export_scene):
        raise EngineError("Blender's FBX add-on is off: turn on Import-Export: FBX format in the preferences")
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    first, last = exporter.scene_frame_range(context.scene)
    scale = Matrix.Diagonal((*rig.matrix_world.to_scale(), 1.0))
    skeleton = _Skeleton(rig, scale)
    if not skeleton.names:
        raise EngineError(f"{rig.name} has no bones from Daz Studio")
    meshes, warnings = _sources(context, rig, skeleton.at)
    if not meshes:
        raise EngineError(f"{rig.name} deforms no mesh that is shown")
    objs = [o for m in meshes for o in m.parts]
    limit = MAX_BONES[target]
    held = {o.name: _weights(o, skeleton, m.bone, limit) for m in meshes for o in m.parts}

    names = {n: n for n in importer.arkit_layer(rig)["names"]}
    rows = [s.to_dict() if hasattr(s, "to_dict") else s for s in rig.get("dbb_sliders", [])]
    face = {}  # the sliders that are no part of the body's shape, by a key name of their own
    for s in rows:
        if not s["shape"]:
            key, n = s["label"], 2
            while key in face or key in names:
                key, n = f"{s['label']} {n}", n + 1
            face[key] = s["prop"]
    fixed = {s["prop"]: float(rig[s["prop"]]) for s in rows if s["shape"]}
    keyed = {fc.data_path for fc in rigify_rig.all_curves(rig)} if animation else ()
    moved = [key for key, prop in face.items() if abs(float(rig[prop])) > 1e-6 or importer.prop_path(prop) in keyed]
    turning = []
    with arkit_bake.AtRest(rig, objs, [*names.values(), *face.values()]):
        base = _measure(context, rig, objs, scale)
        skeleton.stand(rig)
        driven, controls, read = _corrective_shapes(
            rig, objs, skeleton, held, {s["id"]: fixed[s["prop"]] for s in rows if s["shape"]}) if correctives else ([], [], [])
        found, _ = _slider_shapes(context, rig, objs, skeleton, base, names if arkit else {}, False)
        if others:
            more, turning = _slider_shapes(context, rig, objs, skeleton, base, face, True)
            found.update(more)
    if turning:
        warnings.append(f"They turn bones of the body, so they are no shape keys in the file: {some(turning)}")
    props = {key: prop for key, prop in {**face, **names}.items() if key in found}
    if animation:
        moved = [key for key in moved if key not in props]
        if moved:
            warnings.append(f"The animation has the bones they turn, not their shapes: {some(moved)}")
    elif moved:
        warnings.append(f"Set to 0 in the file, as they are no part of the body's shape: {some(moved)}")
    sampled = _sample(context, rig, objs, skeleton, props, fixed, driven, first, last) if animation else None
    joined = [_Joined(m) for m in meshes]
    shapes = [_shape_list(j, found, driven) for j in joined]

    y_up = target == "UNITY"
    stem = os.path.splitext(os.path.basename(path))[0]
    part = os.path.join(os.path.dirname(path), f"{stem}.part.fbx")
    entries, report, materials = [], [], set()
    copies, painter, painting = _Copies(stem), None, 0.0
    try:
        if textures:
            t = time.monotonic()
            painter = engine_textures.Painter(copies, target, textures, path)
            for m, j in zip(meshes, joined):
                painter.paint(m.name, j, j.points(base))
            warnings += painter.warnings()
            painting = time.monotonic() - t
        with _selection_kept(context):
            arm = _make_armature(context, copies, skeleton, y_up)
        for m, j, its in zip(meshes, joined, shapes):
            held_by = {name: held[name] for name in j.offsets}
            o = _make_mesh(copies, arm, m.name, j, base, its, held_by, skeleton, y_up)
            entries += [dict({"mesh": m.name}, **entry) for _k, _m, entry, _s in its if entry is not None]
            most = max(w["most"] for w in held_by.values())
            lost = max(w["lost"] for w in held_by.values())
            bare = sum(w["bare"] for w in held_by.values())
            if lost > 0:
                warnings.append(f"{m.name}: up to {most} bones on a vertex, more than {limit}: the {limit} heaviest stay, "
                                f"the others had up to {100 * lost:.2g}%")
            if bare:
                warnings.append(f"{m.name}: no bone moves {bare} of its vertices")
            report.append({"name": m.name, "triangles": j.triangles, "materials": len(j.materials),
                           "shapes": [s[0] for s in its], "bones": min(most, limit) if limit else most})
            materials |= {x for x in j.materials if x is not None}
            if sampled:
                for key, _m, entry, source in its:
                    values = sampled["correctives"][source["object"], source["name"]] if entry else sampled["values"][source]
                    _key(o.data.shape_keys, f'key_blocks["{bpy.utils.escape_identifier(key)}"].value', sampled["frames"], values, 0.0)
        if sampled:
            _key_armature(arm, sampled, skeleton.names, arm.rotation_quaternion.to_matrix().to_4x4())
            copies.scene.render.fps, copies.scene.render.fps_base = context.scene.render.fps, context.scene.render.fps_base
            copies.scene.frame_start, copies.scene.frame_end = first, last
            copies.scene.frame_set(first - 1)
        try:
            _write_fbx(context, copies.scene, part, animation)
            os.replace(part, path)
            if painter is not None:
                painter.keep()
        except OSError as e:
            raise EngineError(f"{path} cannot be written: {e.strerror}") from None
        finally:
            if os.path.exists(part):
                os.remove(part)
        count, biggest = len(materials), engine_textures.largest(materials - {d for _c, d in copies.data})
    finally:
        if painter is not None:
            painter.remove()
        copies.remove()
        context.view_layer.update()
    orders, at = skeleton.orders, skeleton.at
    with open(companion(path), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"format": "ropeway-engine-correctives", "version": 1, "fbx": os.path.basename(path), "engine": target.lower(),
                   "bones": [{"name": b, "order": orders[at[b]], "start": [round(x, 9) for x in
                                                                            skeleton.starts[4 * at[b]:4 * at[b] + 4]]}
                             for b in read],
                   "controls": _used(controls, {e["control"] for e in entries}), "shapes": entries}, f, indent=1)
    most = max(r["bones"] for r in report)
    if target == "UNITY" and most > UNITY_BONES:
        warnings.append(f"In Unity, set Skin Weights in the model's Rig tab to Custom with at least {most} bones: Unity keeps "
                        f"{UNITY_BONES} otherwise")
    if painter is not None:
        biggest = max(biggest, painter.largest, key=lambda s: s[0] * s[1])
    return {"path": path, "correctives": companion(path), "pictures": painter.companion() if painter is not None else None,
            "meshes": report, "materials": count, "largest_texture": biggest,
            "shape_keys": len({k for r in report for k in r["shapes"]}), "bones": len(skeleton.names),
            "frames": last - first + 1 if animation else 0, "warnings": warnings,
            "seconds": round(time.monotonic() - t0, 1), "painting_seconds": round(painting, 1)}
