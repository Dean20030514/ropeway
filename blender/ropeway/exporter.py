# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write "Blender to Daz" assets (spec/FORMAT.md "DSON assets written by Blender to Daz"):

- a shape key of a mesh imported from Daz becomes a DSON morph (.dsf) for the Daz figure's geometry;
- the armature's pose becomes a pose preset (.duf) of Daz rotation, translation and scale channels, with the own
  values of the Daz sliders (plan item 9.2);
- a blender_to_daz package lists what was written, for the Daz script that loads it into the scene.

Everything is checked before anything is written: a mesh whose vertices are no longer Daz's (count or order) is
refused with the likely cause.
"""

import contextlib
import itertools
import math
import os
import re
import time

import bpy
import numpy as np

from . import bake, cameras as camera_export, hdshape, importer, rig_pair, sculpts, sent
from .dbb_format import arkit, axes, dson, formula, package, pose, schema, sliders
from .language import some

PLUGIN_VERSION = "0.5.0"
DEFAULT_GROUP = "/Morphs/DazBlenderBridge"


class ExportError_(Exception):
    pass


# ------------------------------------------------------------------ finding the Daz objects

def figure_parts(obj):
    """(mesh object, armature object or None) for a selected imported mesh or armature, or the Rigify rig on it."""
    if obj is not None and obj.get("dbb_figure"):  # a Rigify rig stands for the Daz armature it poses
        obj = rig_pair.rigged_figure(obj)
    if obj is None:
        raise ExportError_("select a mesh or armature imported from Daz")
    if obj.type == "ARMATURE":
        meshes = [c for c in obj.children if c.type == "MESH" and c.get("dbb_id") == obj.get("dbb_id")]
        if not meshes:
            raise ExportError_(f"{obj.name}: no mesh imported from Daz belongs to this armature")
        return meshes[0], obj
    if obj.type != "MESH":
        raise ExportError_(f"{obj.name} is a {obj.type.lower()}, not a mesh or armature imported from Daz")
    arm = obj.parent if obj.parent is not None and obj.parent.type == "ARMATURE" else None
    if arm is None:
        arm = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None), None)
    return obj, arm


safe_name = sculpts.safe_name


def figure_label(mesh, arm):
    """The label in Daz Studio of the figure whose armature is `arm`, also when `mesh` is something fitted to it; without
    an armature that of `mesh`."""
    return arm is not None and arm.get("dbb_label") or mesh.get("dbb_label") or mesh.get("dbb_name") or mesh.name


def safe_folder(text):
    folder = re.sub(r"[^A-Za-z0-9_ .-]+", "_", text).strip(". ")
    return folder or "Figure"


# ------------------------------------------------------------------ mesh checks

def from_daz(obj):
    """Whether `obj` came from Daz Studio: as an object of a package or as the copy an instance of one draws."""
    return any(obj.get(k) for k in ("dbb_id", "dbb_geometry_url", "dbb_instance_of"))


def mesh_faces(me):
    n = len(me.polygons)
    starts = [0] * n
    totals = [0] * n
    me.polygons.foreach_get("loop_start", starts)
    me.polygons.foreach_get("loop_total", totals)
    loops = [0] * len(me.loops)
    me.loops.foreach_get("vertex_index", loops)
    return [loops[s:s + t] for s, t in zip(starts, totals)]


def check_topology_mode(obj):
    """Raise dson.MorphMismatch while `obj` is sculpted with Dynamic Topology, which Blender says in Sculpt mode only."""
    if getattr(obj, "use_dynamic_topology_sculpting", False):
        raise dson.MorphMismatch(
            f"{obj.name} uses Dynamic Topology sculpting, which adds and removes vertices. Turn it off and sculpt "
            "on a shape key of the original mesh")


def check_mesh(obj, bake_detail=False):
    """Raise dson.MorphMismatch when the mesh can no longer hold a morph of the Daz geometry (or, with bake_detail,
    take displacement maps for Daz's UVs)."""
    label = obj.name
    if not obj.get("dbb_geometry_url"):
        raise dson.MorphMismatch(f"{label} was not imported from Daz with a geometry asset; morphs need one")
    for m in obj.modifiers:
        # the import's own (Daz's HD shape) keeps the base mesh as it was: shape keys on it still become morphs
        if m.type == "MULTIRES" and m.total_levels > 0 and m.name != hdshape.MODIFIER and not bake_detail:
            raise dson.MorphMismatch(
                f"{label} has a Multiresolution modifier: its sculpted detail is not in the shape keys. Turn on "
                "\"Bake sculpted detail\" to send it as displacement maps, or sculpt on a shape key at the base level")
    check_topology_mode(obj)
    me = obj.data
    want = int(obj["dbb_vertex_count"])
    have = len(me.vertices)
    if have != want:
        hint = "something added or removed vertices (edit-mode changes, an applied modifier, Remesh, Dynamic Topology)"
        counts = [obj.get(k) for k in ("dbb_edge_count", "dbb_face_count", "dbb_loop_count")]
        if have > want and all(c is not None for c in counts):
            # Catmull-Clark: each level adds a vertex per edge and face; edges become 2E + corners, faces the
            # corners (all quads after the first level)
            v, (e, f, corners) = want, (int(c) for c in counts)
            level = 0
            while v < have and level < 4:
                v, e, f, level = v + e + f, 2 * e + corners, corners, level + 1
                corners = 4 * f
            if v == have:
                hint = (f"it looks like {level} applied Subdivision level(s); undo it and sculpt on a shape key "
                        "at the base level (an unapplied Subdivision Surface modifier is fine)")
        elif have < want:
            hint = "vertices were removed (Decimate, Remesh, deleting or merging in edit mode)"
        raise dson.MorphMismatch(f"{label} has {have} vertices but the Daz figure has {want}: {hint}")
    stored = obj.get("dbb_topology")
    if stored and dson.topology_fingerprint(have, mesh_faces(me)) != stored:
        raise dson.MorphMismatch(
            f"{label}: the vertex count matches Daz but the faces or the vertex order changed (Sort Mesh "
            "Elements, Remesh, edit-mode changes). Daz morphs need the original order: start again from a "
            "fresh import")


# ------------------------------------------------------------------ morphs

LEAST = 1e-5 * axes.DAZ_TO_BLENDER_SCALE  # metres: a vertex that moves less (1e-5 cm) does not move


def _moved(obj, key_name):
    """(what a shape key adds at 1 (sent.key_offsets), the vertices that moves)"""
    keys = obj.data.shape_keys
    if keys is None or key_name not in keys.key_blocks:
        raise ExportError_(f"{obj.name} has no shape key {key_name!r}")
    if not keys.use_relative:
        raise ExportError_(f"{obj.name}: absolute shape keys cannot become Daz morphs")
    kb = keys.key_blocks[key_name]
    ref = kb.relative_key
    if ref is None or ref == kb:
        raise ExportError_(f"{key_name!r} is the reference shape (Basis); pick the shape key you sculpted")
    by = sent.key_offsets(obj, kb).reshape(-1, 3)
    return by, np.flatnonzero(np.linalg.norm(by, axis=1) > LEAST)


def moves(obj, key_name):
    """Whether a shape key moves any vertex"""
    return bool(len(_moved(obj, key_name)[1]))


def shape_key_deltas(obj, key_name):
    """Sparse Daz deltas (cm) of a shape key."""
    by, moved = _moved(obj, key_name)
    return [[i, *axes.point_to_daz(v)] for i, v in zip(moved.tolist(), by[moved].tolist())]


def daz_morph_names(obj):
    """Names of the morphs of `obj` that are Daz's own: a sculpt that came back from Daz Studio is the user's."""
    return {m["name"] for m in obj.get("dbb_morphs", [])} - set(sent.sculpts(obj))


def of_daz(key_name, names):
    """Whether a shape key is one of Daz's own morphs, or would replace one there; `names`: daz_morph_names of what it is
    on. Those have characters a file of ours cannot have (Genesis 9's facs_bs_MouthUp-Down), so both names count."""
    return key_name in names or safe_name(key_name) in names


def _sendable(mesh):
    """[(object, shape key, what it adds)] of what plan_export takes of `mesh` and of what Daz welds it with, `mesh`
    first: not Daz's own, and moving something."""
    group = sorted(welded_group(mesh), key=lambda o: o != mesh)
    daz = set().union(*(daz_morph_names(o) for o in group))
    out = []
    for obj in group:
        keys = obj.data.shape_keys
        if keys is None or not keys.use_relative:
            continue
        for kb in keys.key_blocks:
            if kb == keys.reference_key or kb.relative_key == kb or of_daz(kb.name, daz):
                continue
            by = sent.key_offsets(obj, kb)
            if np.linalg.norm(by.reshape(-1, 3), axis=1).max(initial=0.0) > LEAST:
                out.append((obj, kb, by))
    return out


def sendable_keys(mesh):
    """Names of the shape keys of `mesh`, and of what Daz welds it with, that plan_export takes."""
    return list(dict.fromkeys(kb.name for _obj, kb, _by in _sendable(mesh)))


def unsent_keys(mesh):
    """Those of sendable_keys that Daz Studio does not have as they are now: never sent, or changed since. One noted
    without its shape (sculpts.follow) counts as sent."""
    out = []
    for obj, kb, by in _sendable(mesh):
        notes = [note.get("sums") for note in sent.sculpts(obj).values() if note["key"] == kb.name]
        if not notes or notes[0] and not sent.same(notes[0], sent.sums(by), len(obj.data.vertices)):
            out.append(kb.name)
    return list(dict.fromkeys(out))


def key_trouble(welded, key_name, names):
    """Why the shape key `key_name` of the objects `welded` cannot go to Daz Studio along with those that are called `names`
    there; "" when it can."""
    name = safe_name(key_name)
    if name in names:
        return f"two shape keys become the Daz name {name!r}; rename one"
    for o in welded:
        other = sent.sculpts(o).get(name, {}).get("key", key_name)
        if other != key_name and o.data.shape_keys and other in o.data.shape_keys.key_blocks:
            return f"shape key {key_name!r} would replace {other!r} in Daz, both become {name!r}; rename one"
    return ""


def keys_at_once(mesh, active="", bake_detail=False, unsent=None):
    """What a send without questions does with the shape keys of `mesh`: (the names of those that go: `active`, and those
    Daz Studio does not have as they are now; a sentence on every reason why some stay). Muted ones stay, and so does one
    that plan_export would refuse, for the pose to go nevertheless; `active` is the user's choice and is refused there.
    `unsent`: unsent_keys(mesh), where the caller has it."""
    welded = welded_group(mesh)
    names = [active] if active else []
    names += [n for n in (unsent_keys(mesh) if unsent is None else unsent) if n != active]
    shown = {kb.name for o in welded if o.data.shape_keys for kb in o.data.shape_keys.key_blocks if not kb.mute}
    muted = [n for n in names if n not in shown]
    left = [f"Not sent, as they are muted: {some(muted, 3)}"] if muted else []
    going = []
    for n in names:
        why = "" if n in muted or n == active else key_trouble(welded, n, {safe_name(g) for g in going})
        if why:
            left.append(why)
        elif n not in muted:
            going.append(n)
    others = [n for n in going if n != active]
    if others:
        try:
            for o in welded:
                check_mesh(o, bake_detail)
        except dson.MorphMismatch as e:
            going = [n for n in going if n == active]
            left += [f"Not sent: {some(others, 3)}", str(e)]
    return going, left


def changed_shape_keys(mesh):
    """Names of the figure's shape keys whose value differs from what Daz had last (keys it never got count from 0).
    Correctives are left out: they follow the pose, in Daz too."""
    keys = mesh.data.shape_keys
    if keys is None:
        return []
    morphs = {m["name"]: m for m in mesh.get("dbb_morphs", [])}
    had = {name: float(m.get("value", 0.0)) for name, m in morphs.items()}
    had.update((s["key"], s["value"]) for s in sent.sculpts(mesh).values())
    return [kb.name for kb in keys.key_blocks[1:] if morphs.get(kb.name, {}).get("kind", "shape") == "shape"
            and abs(sent.key_value(kb) - had.get(kb.name, 0.0)) > 1e-4]


def _daz_values_left(mesh):
    """A sentence on Daz's own morphs whose shape keys the user gave another value, which no file of ours sets there."""
    keys = mesh.data.shape_keys
    drivers = keys.animation_data.drivers if keys is not None and keys.animation_data is not None else []
    driven, daz = {fc.data_path for fc in drivers}, daz_morph_names(mesh)
    names = [n for n in changed_shape_keys(mesh) if n in daz and keys.key_blocks[n].path_from_id("value") not in driven]
    return [f"{mesh.name}: Daz's own morphs keep the values they have in Daz Studio, yours here are not sent: "
            f"{some(names)}"] if names else []


# ------------------------------------------------------------------ geografts

GRAFT_PAIR = "dbb_graft_pair"  # the importer's attribute: target vertex of each graft vertex, -1 for none


def graft_target(obj):
    target = obj.get("dbb_graft_target")
    return target if isinstance(target, bpy.types.Object) else None


def welded_group(mesh):
    """`mesh` and the objects Daz welds it with (spec/FORMAT.md "Geografts"): the graft target first, then its
    grafts. Just [mesh] for an object without grafts."""
    target = graft_target(mesh) or mesh
    grafts = [o for o in bpy.data.objects if o.type == "MESH" and o != target and graft_target(o) == target]
    return [target] + grafts if grafts else [mesh]


def graft_pairs(obj):
    """{graft vertex: target vertex} of an imported geograft."""
    attr = obj.data.attributes.get(GRAFT_PAIR)
    if attr is None:
        raise ExportError_(f"{obj.name}: the geograft's vertex pairs ({GRAFT_PAIR}) are missing; import it again")
    values = [0] * len(obj.data.vertices)
    attr.data.foreach_get("value", values)
    return {g: t for g, t in enumerate(values) if t >= 0}


def welded_morphs(group, key_name):
    """[(object, Daz deltas, shape key)] for one shape key across a welded group. Each object with the key gets its
    own deltas; a graft without it gets a morph that moves only its paired vertices with the target's, so Daz does
    not project the target's morph onto the rest of the graft (Blender does not move it either)."""
    out = []
    target_key = None
    for obj in group:
        keys = obj.data.shape_keys
        if keys is not None and key_name in keys.key_blocks:
            out.append((obj, shape_key_deltas(obj, key_name), keys.key_blocks[key_name]))
            if obj == group[0]:
                target_key = out[-1]
    if target_key is not None:
        moved = {d[0]: d[1:] for d in target_key[1]}
        have = {o for o, _, _ in out}
        for obj in group[1:]:
            if obj not in have:
                deltas = [[g] + list(moved[t]) for g, t in sorted(graft_pairs(obj).items()) if t in moved]
                out.append((obj, deltas, target_key[2]))
    return out


# ------------------------------------------------------------------ pose

def _ordered_bones(arm):
    """Daz bones of the figure (not of fitted figures), parents first."""
    bones = [b for b in arm.data.bones if "dbb_rotation_order" in b and "dbb_follower" not in b]
    names = {b.name for b in bones}
    done, out = set(), []
    pending = list(bones)
    while pending:
        rest = []
        for b in pending:
            parent = b.get("dbb_parent") or None
            if parent is None or parent not in names or parent in done:
                out.append(b)
                done.add(b.name)
            else:
                rest.append(b)
        if len(rest) == len(pending):
            raise ExportError_(f"{arm.name}: bone parents form a loop")
        pending = rest
    return out


EULER_MODES = ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")


def daz_channel_map(bone):
    """Daz rotation channel -> (Blender Euler index, sign) of a bone imported from Daz (Daz channel = sign * Euler
    angle): the importer's `channel_map`, worked out from the Daz orientation and the Blender rest frame."""
    return pose.rest_channel_map([float(v) for v in bone["dbb_orientation"]], bone.matrix_local.to_3x3())


def moved_centres(context, arm):
    """Bone name -> joint centre (Daz cm, the figure's rest space) of the bones whose centre the sliders moved
    (spec/FORMAT.md "Sliders"): `Bone.center` plus the move of the bone's "pivot+" helper bone, which carries the bone
    there (importer.add_slider_helpers)."""
    ev = arm.evaluated_get(context.evaluated_depsgraph_get())
    out = {}
    for bone in arm.data.bones:
        name = sliders.helper_name(bone.name, "pivot+")
        helper = ev.pose.bones.get(name)
        if helper is None or "dbb_center" not in bone:
            continue
        move = axes.point_to_daz(helper.matrix.translation - arm.data.bones[name].head_local)
        out[bone.name] = [float(c) + d for c, d in zip(bone["dbb_center"], move)]
    return out


def slider_own_values(arm):
    """Slider id -> own value of each slider of the armature, the ARKit names that reach it added (spec/FORMAT.md
    "ARKit names")."""
    props = arm.get("dbb_arkit")
    lay = arkit.from_properties(props.to_dict() if props else None)
    targets = {t["id"]: t for t in lay["targets"]}
    names = {n: float(arm.get(n, 0.0)) for n in lay["names"]}
    out = {}
    for s in arm.get("dbb_sliders", []):
        value = float(arm[s["prop"]])
        t = targets.get(str(s["id"]))
        out[str(s["id"])] = arkit.own_value(value, t, names) if t else value
    return out


def slider_values(arm):
    """(Daz modifier name -> own value of each slider of the armature, warnings). A pose preset sets them by modifier
    name, as Daz's own expression presets do (spec/FORMAT.md "Sliders"); shape sliders are not in it (a pose preset
    holds no shape, as Daz's own do not: a shape preset goes with it, `shape_values`)."""
    figure = str(arm.get("dbb_name") or "")
    shapes = {str(s["id"]) for s in arm.get("dbb_sliders", []) if s.get("shape")}
    out, skipped = {}, []
    for sid, value in slider_own_values(arm).items():
        if sid in shapes:
            continue
        name = sliders.modifier_name(sid, figure)
        if name is None:
            skipped.append(sid)
        else:
            out[name] = value
    warnings = [f"{arm.name}: {len(skipped)} sliders cannot be named in a Daz pose preset and keep their value in "
                f"Daz, e.g. {skipped[0]}"] if skipped else []
    return out, warnings


def shape_values(arm):
    """(Daz modifier name -> own value of every shape slider of the armature, slider id -> that value, warnings) when
    the shape the sliders give differs from the one the figure has in Daz (importer.shapes_not_in_daz: the shape
    sent, or last sent back), else ({}, {}, []). A shape preset sets them by modifier name, 0 included, as Daz's own
    shape presets do (plan item 21.2c, spec/FORMAT.md "Sliders"); Daz's formulas then move the joints and scale the
    bones and the figure."""
    if not importer.shapes_not_in_daz(arm):
        return {}, {}, []
    figure = str(arm.get("dbb_name") or "")
    by_name, sent, skipped = {}, {}, []
    for s in arm.get("dbb_sliders", []):
        if not s.get("shape"):
            continue
        sid = str(s["id"])
        name = sliders.modifier_name(sid, figure)
        if name is None:
            skipped.append(sid)
            continue
        by_name[name] = sent[sid] = float(arm.get(s["prop"], 0.0))
    warnings = [f"{arm.name}: {len(skipped)} shape sliders cannot be named in a Daz shape preset and keep their value "
                f"in Daz, e.g. {skipped[0]}"] if skipped else []
    return by_name, sent, warnings


def shape_sent(obj, report):
    """Note on the figure's armature that Daz has the shape `plan_export` put in `report` ("shape"), once its package
    is written (importer.set_daz_shape; export_to_daz does it after write_export). Returns how many slider values."""
    values = (report or {}).get("shape", {}).get("sent")
    if not values:
        return 0
    _mesh, arm = figure_parts(obj)
    importer.set_daz_shape(arm, values)
    return len(values)


def note_sent(report):
    """Note what else of `plan_export`'s `report` Daz has, once its package is written: on the meshes the shape keys
    ("sent_keys"), what they are called in Daz Studio, their values and groups there (sculpts.py), on the armature where
    the figure stands ("place")."""
    for obj_name, name, key_name, value, group in (report or {}).get("sent_keys", []):
        sent.put_sculpt(bpy.data.objects[obj_name], name, key_name, value, True, group)
        sent.keep(bpy.data.objects[obj_name], (sent.KEYS, name))
    if (report or {}).get("place"):
        arm_name, place = report["place"]
        bpy.data.objects[arm_name][sent.PLACE] = place
        sent.keep(bpy.data.objects[arm_name], sent.PLACE)


def figure_formulas(arm):
    """What the importer kept of the formulas of the armature's figure (importer.kept_formulas), or None when its mesh
    is not in the scene any more."""
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.get("dbb_id") == arm.get("dbb_id") and \
                (obj.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in obj.modifiers)):
            kept = importer.kept_formulas(obj)
            if kept is not None:
                return kept
    return None


@contextlib.contextmanager
def posed(context, arm):
    """The armature `arm` shows its pose, and so does the Rigify rig it follows: at Rest Position, where they are put
    back after it, Blender works out the rest pose for them. Nothing for None."""
    rigs = [r.data for r in (arm, rig_pair.control_rig(arm)) if r is not None and r.data.pose_position == "REST"]
    try:
        for data in rigs:
            data.pose_position = "POSE"
        if rigs:
            context.view_layer.update()
        yield
    finally:
        for data in rigs:
            data.pose_position = "REST"
        if rigs:
            context.view_layer.update()


def own_channels(arm, formulas, shown):
    """(The pose `shown` (pose_channels) with the own values a pose preset holds, warning or None): Daz adds what the
    figure's formulas give (sliders.own_pose). Without `formulas` the pose stays as shown."""
    if formulas is None:
        return shown, (f"{arm.name}: its figure's mesh is not in the scene, so its pose preset holds what Blender shows, "
                       "and Daz adds what formulas give (twist bones, eyes, sliders' parts) when the preset is loaded on "
                       "its own; \"Load from Blender\" corrects it")
    try:
        bones = sliders.own_pose(shown, formulas, slider_own_values(arm))[0]
    except formula.FormulaError as e:
        return shown, f"{arm.name}: the formulas' parts stay in the pose preset ({e})"
    return bones, None


def pose_channels(context, arm):
    """Bone name -> Daz channels of the armature's current pose (constraints and drivers included): what Daz shows,
    the sliders' parts included, measured about the joint centres where the sliders moved them. Of the two channel
    triples of a rotation it takes the one Blender's drivers read (rotation mode Auto, rotation.channels_near with
    the bone's own Euler channels, not what constraints add), so correctives in Daz see the values they had in
    Blender. The figure's scale its shape sliders give (importer.figure_deform) is the figure node's, not the bones'."""
    context.view_layer.update()
    centres = moved_centres(context, arm)
    skeleton, world, near = [], {}, {}
    names = set()
    figure = importer.figure_deform(arm)
    unfigure = figure.inverted() if figure is not None else None
    for bone in _ordered_bones(arm):
        parent = bone.get("dbb_parent") or None
        skeleton.append({
            "name": bone.name,
            "parent": parent if parent in names else None,
            "center": centres.get(bone.name) or list(bone["dbb_center"]),
            "orientation": list(bone["dbb_orientation"]),
            "rotation_order": str(bone["dbb_rotation_order"]),
            # Daz moves a bone that does not inherit scale with its parent's scale without scaling it, so the
            # channels carry the scale Blender's full inheritance gives it (bones imported before 0.9: inherited)
            "inherits_scale": bool(bone.get("dbb_inherits_scale", True)),
        })
        names.add(bone.name)
        pb = arm.pose.bones[bone.name]
        # rest -> posed in armature space, Blender units; then Daz figure space
        moved = pb.matrix @ bone.matrix_local.inverted()
        if unfigure is not None:
            moved = unfigure @ moved
        world[bone.name] = axes.matrix_to_daz(importer.to_lists(moved))
        if pb.rotation_mode in EULER_MODES:
            # the drivers' reference is the bone's own channels; the sliders' offsets (Copy Rotation, Add) are not
            # in it (tests/blender/test_driver_euler.py)
            cmap = daz_channel_map(bone)
            euler = list(pb.rotation_euler)
            near[bone.name] = [cmap[a][1] * math.degrees(euler[cmap[a][0]]) for a in "xyz"]
    if not skeleton:
        raise ExportError_(f"{arm.name} has no bones imported from Daz")
    try:
        channels = pose.channels_from_world(skeleton, world, near=near)
    except ValueError as e:
        raise ExportError_(str(e)) from None
    return [dict(bone=b["name"], **channels[b["name"]]) for b in skeleton]


# ------------------------------------------------------------------ animation (plan item 10.2)

def scene_frame_range(scene):
    """The scene's preview range when that is on, else its frame range."""
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


def frame_range(scene, frame_start=None, frame_end=None):
    """(first, last) frame to export: the given ones, else `scene_frame_range`."""
    first, last = scene_frame_range(scene)
    first = first if frame_start is None else int(frame_start)
    last = last if frame_end is None else int(frame_end)
    if first < 0:
        raise ExportError_(f"the animation starts at frame {first}, and Daz Studio's timeline at 0: set the frame range's "
                           "Start to 0 or more")
    if last < first:
        raise ExportError_(f"the frame range {first} to {last} is empty: set End after Start")
    return first, last


def figure_matrix(context, arm):
    """importer.figure_transform in Daz space: what the figure node's own channels hold (spec/FORMAT.md "Animation")."""
    return axes.matrix_to_daz(importer.to_lists(importer.figure_transform(context, arm)))


def _node_skeleton(arm):
    """The figure node as a one-bone skeleton for pose.channels_from_world (its Object.node as imported), or None."""
    node = arm.get("dbb_node")
    if not node:
        return None
    return [{"name": "figure", "parent": None, "center": [float(v) for v in node["center"]],
             "orientation": [float(v) for v in node["orientation"]], "rotation_order": str(node["rotation_order"]),
             "inherits_scale": True}]


def _same_matrix(a, b):
    """Whether two figure_matrix are the same place: Blender's single precision moves a figure under a moving holder by
    up to about 1e-4 cm."""
    return all(abs(a[i][j] - b[i][j]) <= (1e-3 if j == 3 else 1e-5) for i in range(4) for j in range(4))


def _add_place(context, arm, formulas, frames, matrices, unanswered):
    """The figure node's channels into `frames`, of the figure_matrix of each, when they change or the figure stands
    elsewhere than in Daz Studio (importer.moved_in_blender). Returns the warnings."""
    moves = any(not _same_matrix(m, matrices[0]) for m in matrices[1:])
    if not moves and not importer.moved_in_blender(context, arm, unanswered):
        return []
    skeleton = _node_skeleton(arm)
    if skeleton is None:
        return [f"{arm.name}: the figure's own movement is not exported (it was imported from a package without the "
                "figure node's rotation order; import it from Daz again)"]
    near = figure_scale = None
    if formulas is not None:
        # the armature object holds the figure's scale at the rest shape; the shape sliders' part beyond it is
        # on the bones (importer.figure_deform), and Daz gives it at the shape it has or is sent (21.2c)
        own = slider_own_values(arm)
        own.update({str(s["id"]): float(s["value"]) for s in arm.get("dbb_sliders", []) if s.get("shape")})
        try:
            figure_scale = sliders.scale_values(formulas, own).get(None)
        except formula.FormulaError:
            figure_scale = None
    for fr, m in zip(frames, matrices):
        try:
            ch = pose.channels_from_world(skeleton, {"figure": m}, near={"figure": near} if near else None)
        except ValueError as e:
            raise ExportError_(f"{arm.name}: {e}") from None
        # a figure scale its shape sliders give: Daz adds it to the node's own scale (plan item 21.1)
        fr["figure"] = sliders.own_scale(ch["figure"], figure_scale) if figure_scale else ch["figure"]
        near = ch["figure"]["rotation"]
    if not figure_scale and all(max(fr["figure"]["scale"]) - min(fr["figure"]["scale"]) < 1e-5 for fr in frames):
        for fr in frames:  # one size in every direction is Daz's Scale, not that of its three axes (plan item 153)
            fr["figure"] = {**fr["figure"], "scale": [1.0] * 3, "general_scale": sum(fr["figure"]["scale"]) / 3}
    return [] if moves else [f"{arm.name}: it was moved as a whole in Blender, so the pose moves it in Daz Studio too"]


def pose_now(context, arm, unanswered=False):
    """pose_animation of the current frame alone"""
    formulas = figure_formulas(arm)
    bones = pose_channels(context, arm)
    values, warnings = slider_values(arm)
    own, problem = own_channels(arm, formulas, bones)
    warnings += [problem] if problem else []
    frames = [{"bones": own, "morphs": values}]
    warnings += _add_place(context, arm, formulas, frames, [figure_matrix(context, arm)], unanswered)
    return frames, [{"bones": bones}], warnings


def pose_animation(context, arm, first, last, unanswered=False):
    """(frames for dson.animated_pose_duf, shown frames, warnings): the own values of the pose (own_channels), the
    sliders' own values and, when the armature object moves or was moved (_add_place), the figure node's channels at every
    frame from `first` to `last` (whatever moves the bones counts: keys, constraints, drivers, IK, another rig), and the
    pose as Daz shows it (`bones` only). The scene ends at the frame it was at."""
    scene = context.scene
    keep = (scene.frame_current, scene.frame_subframe)
    frames, shown, matrices, warnings = [], [], [], []
    formulas = figure_formulas(arm)
    try:
        for f in range(first, last + 1):
            scene.frame_set(f)
            values, w = slider_values(arm)
            bones = pose_channels(context, arm)
            own, problem = own_channels(arm, formulas, bones)
            if f == first:
                warnings += w
            if problem and problem not in warnings:
                warnings.append(problem)
            frames.append({"bones": own, "morphs": values})
            shown.append({"bones": bones})
            matrices.append(figure_matrix(context, arm))
    finally:
        scene.frame_set(keep[0], subframe=keep[1])
    warnings += _add_place(context, arm, formulas, frames, matrices, unanswered)
    return frames, shown, warnings


def scene_fps(scene):
    return scene.render.fps / scene.render.fps_base


# ------------------------------------------------------------------ export

def displacement_maps(context, mesh, arm, content_dir, label, size, author):
    """(files [(path, PNG bytes)], assets, bake report) of the mesh's sculpted detail (bake.py)."""
    try:
        result = bake.bake(context, mesh, arm, size)
    except bake.BakeError as e:
        raise ExportError_(str(e)) from None
    if not result["maps"]:
        result["warnings"].append(f"{mesh.name}: no sculpted detail to bake (it differs from its reference by at most "
                                  f"{result['max_cm']:.4f} cm along the normals)")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(content_dir, "Runtime", "Textures", author, safe_folder(label))
    files, assets = [], []
    for m in result["maps"]:
        name = f"{safe_name(label)}_{safe_name(m['material'])}_{stamp}"
        path = os.path.join(folder, name + ".png")
        files.append((path, m.pop("png")))
        assets.append({"type": "displacement", "path": path.replace("\\", "/"),
                       "content_dir": content_dir.replace("\\", "/"), "name": name,
                       "target_geometry_url": mesh["dbb_geometry_url"], "target_label": label, "value": None,
                       "material": m["material"], "displacement_min": -m["limit_cm"],
                       "displacement_max": m["limit_cm"], "detail_level": result["level"]})
    return files, assets, result


def is_inside(path, folder):
    """Whether `path` is `folder` or in it (both absolute)."""
    try:
        return os.path.commonpath([os.path.normcase(path), os.path.normcase(folder)]) == os.path.normcase(folder)
    except ValueError:  # different drives
        return False


# ------------------------------------------------------------------ names in the content library (root plan item 131)

SIGNED = "ropeway_owner"  # in the asset_info of a file this saves in a content directory: who saved it (sent.owner)


def signed(data, owner):
    """The DSON file `data` with who saved it."""
    data["asset_info"][SIGNED] = owner
    return data


def signer(path):
    """Who saved the file `path`: "" when it does not say, None when there is none."""
    try:
        with open(path, "rb") as f:
            head = f.read(8192)
    except FileNotFoundError:
        return None
    except OSError:
        return ""
    found = re.search(rb'"%s"\s*:\s*"([0-9a-f]+)"' % SIGNED.encode(), head)
    return found.group(1).decode() if found else ""


def library_name(base, whose, what, warnings, known=None, taken=()):
    """The name for something saved in a content directory: `base`, or with a number the first that is not one of `taken`
    and that `whose`(name) calls "new" (nothing is there) or "own"; before them `known`, the one it has in Daz Studio
    already. What another figure or another project saved ("other") stays as it is: `warnings` get to know a new number
    once, and `what` it is for."""
    names = itertools.chain([known] if known else [], [base], (f"{base}_{n}" for n in itertools.count(2)))
    name = next(n for n in names if n not in taken and whose(n) in ("new", "own"))
    if name not in (base, known) and whose(name) == "new" and whose(base) == "other":
        warnings.append(f"{what}: Daz's library has {base} from another figure or project, which stays as it is; this one "
                        f"is saved as {name}")
    return name


def whose_files(paths, owner, known=False):
    """For library_name: whose these files are, as `owner` sees it. `known`: Daz Studio has them under this name from
    here, so those that do not say who saved them are its own too."""
    by = {signer(p) for p in paths} - {None}
    return "new" if not by else "own" if by <= ({owner, ""} if known else {owner}) else "other"


def check_folders(content_dir, package_dir):
    """(content dir, package folder) as absolute paths: the content directory exists and holds no package."""
    if not content_dir or not os.path.isdir(content_dir):
        raise ExportError_(f"the Daz content directory {content_dir!r} does not exist")
    if not package_dir:
        raise ExportError_("Choose a package folder")
    content_dir, package_dir = os.path.abspath(content_dir), os.path.abspath(package_dir)
    if is_inside(package_dir, content_dir):
        raise ExportError_("put the package folder outside the content directory (Daz would list it as content)")
    return content_dir, package_dir


def write_export(files, manifest, package_dir):
    """Validate the package, then write the files and the package."""
    os.makedirs(package_dir, exist_ok=True)
    errors = schema.validate_package_data(manifest, {}, True)
    if errors:
        raise package.PackageError("invalid package", errors)
    for path, data in files:
        if isinstance(data, bytes):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        else:
            dson.write_dson(path, data)
    package.write_package(package_dir, manifest, {})


def _add_cameras(context, manifest, cameras, frames, report):
    """Camera records of the camera objects `cameras` into the manifest (with `frames`, their animation over them);
    the warnings go to report["camera_warnings"]. Returns the number of cameras added."""
    recs, warnings = camera_export.camera_records(context, cameras, frames)
    if recs:
        manifest["cameras"] = recs
    if report is not None:
        report["camera_warnings"] = warnings
        report["cameras"] = [{"id": r["id"], "name": r["name"], "label": r["label"], "owner": r.get("owner"),
                              "animated": "animation" in r} for r in recs]
    return len(recs)


def plan_cameras(context, cameras, package_dir, animation=False, frame_start=None, frame_end=None, report=None):
    """A package of cameras only (plan item 19.3, spec/FORMAT.md "Cameras"): (files, manifest), files empty (nothing
    goes into a content directory). With `animation`, what Daz can key of each camera over `frame_start` to
    `frame_end` (default: the scene's frame range, its preview range when that is on); the manifest gets a timeline
    when a camera changes over them. `report` (a dict) gets `cameras` and `camera_warnings`."""
    if not package_dir:
        raise ExportError_("Choose a package folder")
    cams = [o for o in cameras if o is not None and o.type == "CAMERA"]
    if not cams:
        raise ExportError_("no camera to export: select one")
    scene = context.scene
    frames = None
    if animation:
        first, last = frame_range(scene, frame_start, frame_end)
        frames = list(range(first, last + 1))
    report = {} if report is None else report
    manifest = package.new_manifest("blender_to_daz", "Blender", bpy.app.version_string, PLUGIN_VERSION, assets=[])
    if not _add_cameras(context, manifest, cams, frames, report):
        raise ExportError_("; ".join(report["camera_warnings"]) or "no camera could be exported")
    if frames and any("animation" in r for r in manifest["cameras"]):
        manifest["timeline"] = {"fps": scene_fps(scene), "start_frame": frames[0], "frame_count": len(frames),
                                "current_frame": scene.frame_current}
    return [], manifest


def export_cameras(context, cameras, package_dir, **options):
    """Write a package of cameras only (plan_cameras). Returns a report dict like export_to_daz's."""
    report = {}
    files, manifest = plan_cameras(context, cameras, package_dir, report=report, **options)
    write_export(files, manifest, package_dir)
    return {"package": os.path.abspath(package_dir), "assets": [], "warnings": export_warnings(None, report),
            **report}


def plan_export(context, obj, content_dir, package_dir, shape_keys=(), group=None, export_pose=True,
                pose_name="", author=dson.DEFAULT_AUTHOR, bake_detail=False, map_size=bake.DEFAULT_SIZE,
                report=None, animation=False, frame_start=None, frame_end=None, cameras=(), waiting=None, moved=()):
    """Check everything and build what would be written: (list of (path, dson dict or PNG bytes), manifest). What is changed
    in Edit or Sculpt mode has to be in the mesh (edits_in_mesh).
    `group`: of the morphs' sliders in Daz Studio; None: the one each was last sent with, else DEFAULT_GROUP.
    `waiting`: {path: kind} of the shape and pose files that packages Daz Studio has still to load need (link.
    waiting_files). `moved`: the figures such packages move (link.moved_figures). `report` (a dict) gets "owner" (sent.owner), what the names in the library have to tell, and the
    bake's report. With `animation` the pose preset holds every frame from `frame_start`
    to `frame_end` (default: the scene's frame range, its preview range when that is on) and the manifest a
    timeline (spec/FORMAT.md "Animation"). `cameras`: camera objects to send along (plan item 19.3), keyed over the
    same frames with `animation`; `report` then gets `cameras` and `camera_warnings`."""
    content_dir, package_dir = check_folders(content_dir, package_dir)
    mesh, arm = figure_parts(obj)
    label = figure_label(mesh, arm)  # the pose and the shape are the figure's, also when something fitted is selected
    if arm is not None and arm.get("dbb_id") and sent.scales(arm) is None:
        raise ExportError_(f"{label}: {importer.OLDER}")
    files, assets = [], []
    owner, waiting, named = sent.owner(arm or mesh), waiting or {}, []
    if report is not None:
        report.update(owner=owner, name_warnings=named)
    if shape_keys:
        check_mesh(mesh, bake_detail)
        welded = welded_group(mesh)  # a geograft and its target get morphs of the same name
        seen, paths = set(), set()
        in_daz, groups = {}, {}
        for o in sorted(welded, key=lambda o: o == mesh):  # what is noted on the mesh itself counts first
            for name, note in sent.sculpts(o).items():
                in_daz[note["key"]], groups[note["key"]] = name, note.get("group")

        def places(objects, name):
            """[(path, asset id)] of the morph `name` of each object."""
            out = []
            for o in objects:
                where = (content_dir, o["dbb_geometry_url"], name, author)
                path, asset_id = dson.morph_asset_location(*where)
                if os.path.normcase(path) in paths | {os.path.normcase(p) for p, _ in out}:  # two figures in one folder
                    path, asset_id = dson.morph_asset_location(
                        *where, f"{name}_{safe_name(o.get('dbb_name') or o.name)}")
                out.append((path, asset_id))
            return out
        for key_name in shape_keys:
            why = key_trouble(welded, key_name, seen)
            if why:
                raise ExportError_(why)
            name = safe_name(key_name)
            seen.add(name)
            morphs = welded_morphs(welded, key_name)
            if not morphs:
                raise ExportError_(f"{mesh.name} has no shape key {key_name!r}")
            if not any(deltas for _o, deltas, _kb in morphs):
                raise ExportError_(f"shape key {key_name!r} does not move any vertex: sculpt on it or pick another one")
            daz_label = {m["name"]: m["label"] for m in mesh.get("dbb_morphs", [])}.get(key_name, key_name)
            objects = [obj for obj, _deltas, _kb in morphs]
            for obj in objects:
                if obj != mesh:
                    check_mesh(obj, bake_detail)
                own = daz_morph_names(obj)
                if of_daz(key_name, own):
                    raise ExportError_(f"{key_name if key_name in own else name!r} is already a Daz morph of "
                                       f"{obj.get('dbb_label') or obj.get('dbb_name') or obj.name}; rename the shape key")
            taken = {str(m["name"]) for o in objects for m in o.get("dbb_morphs", [])}
            taken |= {n for o in objects for n in sent.sculpts(o)}
            taken |= {safe_name(kb.name) for o in objects if o.data.shape_keys for kb in o.data.shape_keys.key_blocks}
            known = in_daz.get(key_name)
            name = library_name(name, lambda n: whose_files([p for p, _ in places(objects, n)], owner, n == known),
                                f"Shape key {key_name!r}", named, known, taken - {name, known})
            into, shown = group or groups.get(key_name) or DEFAULT_GROUP, sent.key_value(morphs[0][2])
            if not shown:
                named.append(f"Shape key {key_name!r} is muted: Daz Studio shows nothing of it before you turn its slider "
                             f"up there ({daz_label})" if morphs[0][2].mute else
                             f"Shape key {key_name!r} is at 0: Daz Studio shows nothing of it before you turn its slider "
                             f"up there ({daz_label})")
            for (obj, deltas, kb), (path, asset_id) in zip(morphs, places(objects, name)):
                obj_label = obj.get("dbb_label") or obj.get("dbb_name") or obj.name
                geometry_url = obj["dbb_geometry_url"]
                paths.add(os.path.normcase(path))
                lo, hi = float(min(kb.slider_min, 0.0)), float(max(kb.slider_max, 1.0))
                data = dson.morph_dsf(asset_id, geometry_url, name, daz_label, into, int(obj["dbb_vertex_count"]),
                                      deltas, lo, hi, author=author)
                files.append((path, signed(data, owner)))
                assets.append({"type": "morph", "path": path.replace("\\", "/"),
                               "content_dir": content_dir.replace("\\", "/"), "name": name,
                               "target_geometry_url": geometry_url, "target_label": obj_label,
                               "value": sent.key_value(kb)})
                if report is not None and kb.id_data == obj.data.shape_keys:
                    report.setdefault("sent_keys", []).append((obj.name, name, key_name, sent.key_value(kb), into))
    named += _daz_values_left(mesh)

    def preset(folder, base, kind):
        """(name, path) of a preset of the figure. A package that waits for Daz Studio keeps its own, but for a pose,
        where this one is the newer."""
        def path(n):
            return os.path.join(content_dir, "People", safe_folder(label), folder, author, n + ".duf")

        def whose(n):
            kept = waiting.get(os.path.normcase(path(n)))
            return "waiting" if kept and kept != kind else whose_files([path(n)], owner)
        name = library_name(base, whose, label, named)
        return name, path(name)
    if arm is not None:  # plan item 21.2c: the shape goes back first, the pose is for it
        by_name, given, warnings = shape_values(arm)
        if by_name:
            name, path = preset("Shapes", safe_name(f"{label} shape"), None)
            data = dson.shape_duf(dson.content_asset_id(content_dir, path), by_name, author=author)
            files.append((path, signed(data, owner)))
            assets.append({"type": "shape", "path": path.replace("\\", "/"),
                           "content_dir": content_dir.replace("\\", "/"), "name": name, "target_geometry_url": None,
                           "target_label": label, "value": None})
        if report is not None:
            report["shape"] = {"sliders": len(by_name), "sent": given, "warnings": warnings}
    timeline = None
    frames_out = None  # the scene frames an animation covers (the cameras are keyed over them too)
    if animation and not export_pose:
        raise ExportError_("the animation is written as a pose preset: turn on the pose too")
    if export_pose:
        if arm is None:
            raise ExportError_(f"{mesh.name} has no armature to take a pose from")
        name, path = preset("Poses", safe_name(pose_name or f"{label} pose"), "animation" if animation else "pose")
        asset_id, unanswered = dson.content_asset_id(content_dir, path), arm.session_uid in moved
        if animation:
            scene = context.scene
            first, last = frame_range(scene, frame_start, frame_end)
            frames_out = list(range(first, last + 1))
            with posed(context, arm):
                frames, shown, warnings = pose_animation(context, arm, first, last, unanswered)
            fps = scene_fps(scene)
            data = dson.animated_pose_duf(asset_id, frames, fps, first, author=author)
            timeline = {"fps": fps, "start_frame": first, "frame_count": len(frames),
                        "current_frame": scene.frame_current}
            if report is not None:
                report["animation"] = dict(timeline, figure="figure" in frames[0])
        else:
            with posed(context, arm):
                frames, shown, warnings = pose_now(context, arm, unanswered)
            data = dson.pose_duf(asset_id, frames[0]["bones"], frames[0].get("figure"), frames[0]["morphs"], author=author)
        if report is not None:
            report["sliders"] = len(frames[0]["morphs"])
            report["pose_warnings"] = warnings
            if "figure" in frames[0]:
                report["place"] = (arm.name, importer.place_of(context, arm))
        files.append((path, signed(data, owner)))
        # the preset holds own values; `shown` what Daz should show where formulas add to them (spec/FORMAT.md "DSON
        # assets written by Blender to Daz"), for the loader to check
        assets.append({"type": "pose", "path": path.replace("\\", "/"), "content_dir": content_dir.replace("\\", "/"),
                       "name": name, "target_geometry_url": None, "target_label": label, "value": None,
                       "shown": dson.shown_values(shown, frames)})
        if "figure" in frames[0] and not importer.held_from_daz(arm):
            assets[-1]["in_world"] = True
    if bake_detail:
        check_mesh(mesh, True)  # the maps use Daz's UVs: the mesh must still be Daz's
        more, maps, result = displacement_maps(context, mesh, arm, content_dir, label, map_size, author)
        files += more
        assets += maps
        if report is not None:
            report["bake"] = result
        if not assets:
            raise ExportError_(result["warnings"][-1])
    if not assets:
        raise ExportError_("nothing to export: pick a shape key, the pose or the sculpted detail (the shape goes "
                           "when it differs from the one Daz has)")
    manifest = package.new_manifest("blender_to_daz", "Blender", bpy.app.version_string, PLUGIN_VERSION,
                                    assets=assets)
    if timeline is not None:
        manifest["timeline"] = timeline
    if cameras:
        with posed(context, arm if export_pose else None):  # one that hangs on the figure goes as the pose has it
            _add_cameras(context, manifest, cameras, frames_out, report)
    return files, manifest


def export_warnings(mesh, report, detail_how=None):
    """What plan_export's or plan_cameras' `report` has to tell, in order: the figure's sculpted detail that stays here
    (`detail_how`: the way to send it, when shape keys went without it), then the shape's, the pose's, the bake's and
    the cameras' warnings."""
    out = [f"{mesh.name}: what is sculpted on {m.name} above the base level is not sent ({detail_how})"
           for m in mesh.modifiers if m.type == "MULTIRES"] if detail_how and mesh is not None else []
    return [*out, *report.get("name_warnings", []), *report.get("shape", {}).get("warnings", []),
            *report.get("pose_warnings", []), *report.get("bake", {}).get("warnings", []), *report.get("camera_warnings", [])]


@contextlib.contextmanager
def edits_in_mesh(context):
    """Edit and Sculpt mode keep their changes outside the mesh data: what is in one of them is in Object mode inside the
    `with` block, and back in its own mode after it, also when it fails. Every other mode stays as it is."""
    active = context.view_layer.objects.active
    mode = active.mode if active is not None else "OBJECT"
    if mode not in ("EDIT", "SCULPT"):
        yield
        return
    bpy.ops.object.mode_set(mode="OBJECT")
    try:
        yield
    finally:
        context.view_layer.objects.active = active
        bpy.ops.object.mode_set(mode=mode)


def export_to_daz(context, obj, content_dir, package_dir, basis_name="", **options):
    """Write the assets and the package. `basis_name`: what is sculpted on the Basis goes too, as the shape key of that
    name it becomes in Blender (sculpts.BasisToKey; an export that fails leaves the Basis as it was). Returns a report
    dict."""
    mesh, _ = figure_parts(obj)
    with edits_in_mesh(context):
        return _export_to_daz(context, obj, mesh, content_dir, package_dir, basis_name, options)


def _export_to_daz(context, obj, mesh, content_dir, package_dir, basis_name, options):
    report = {}
    group = welded_group(mesh) if basis_name else []
    for o in group:
        if o.data.shape_keys and basis_name in o.data.shape_keys.key_blocks:
            raise ExportError_(f"{o.name} has a shape key {basis_name!r} already; give the sculpt on the Basis another "
                               "name")
    with sculpts.BasisToKey(group, basis_name) as moved:
        if moved.objects:
            check_mesh(mesh, options.get("bake_detail", False))
            options["shape_keys"] = [*options.get("shape_keys", ()), basis_name]
        files, manifest = plan_export(context, obj, content_dir, package_dir, report=report, **options)
        write_export(files, manifest, package_dir)  # the package is validated before any asset is written
    shape_sent(obj, report)
    note_sent(report)
    left_out = options.get("shape_keys") and not options.get("bake_detail")
    warnings = export_warnings(mesh, report, 'turn on "Bake sculpted detail"' if left_out else None)
    warnings += [f"{o.name}: what was sculpted on the Basis is the shape key {basis_name!r} now" for o in moved.objects]
    report["basis_moved"] = bool(moved.objects)
    return {"package": os.path.abspath(package_dir), "assets": manifest["assets"], "warnings": warnings, **report}
