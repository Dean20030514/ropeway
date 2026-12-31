# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Rigify control rig for an imported Genesis 9, 8, 8.1 or 3 figure (plan items Ferry 6 and 106).

Builds a metarig from Rigify's own human metarig fitted to the Daz bones (face, breast and pelvis bones removed, a
fifth torso bone added: Genesis has a pelvis and four spine bones), lets Rigify generate the rig, and adds helper
bones to that rig: DBB-<Daz bone> carries the rest frame of its Daz bone and is parented to the Rigify ORG bone of
the same body part; DBL-<Daz bone> carries the same frame in the Daz hierarchy and copies it. Every Daz bone with a
counterpart takes the pose Rigify gives it relative to its Daz parent (`attach`); the others (twist bones,
metatarsals, pectorals, face, eyes) follow their Daz parents and the importer's drivers. The Daz bones keep deforming
the meshes and the correctives keep reading them, so the correctives behave as in Daz for whatever pose the Rigify
controls make; the sliders' parts are added after the Rigify pose (importer.add_slider_helpers) and carry the
children as in Daz. The limbs start without IK stretch (`stretch_off`). The wrist's twist turns the Daz forearm (as
Rigify's own forearm deform bones do), and a twist control on each forearm (forearm_twist.L/.R, at rest by default)
turns it further, so the Daz forearm can twist apart from the hand as in Daz. The hands are Genesis 9's (plan item
17.4): the thumbs hang from the hand (THUMB_PARENT), and the fingers' and thumbs' first segments keep their controls'
twist (`finger_twist`), which Rigify's finger drops.

Genesis 8, 8.1 and 3 (`older`) have the same bones under other names, but for the upper arm, the forearm and the thigh,
which are two bones each, one after the other: a Bend bone and a Twist bone. One control turns both: the Twist bone ends
up turned as the limb is, and the Bend bone without the turn about the Twist bone's axis, so each has values on the axes
Daz gives it only (`_share_turn`). The Twist bone's axis misses the Bend bone's centre by up to half a centimetre, so
Daz's elbows, wrists and knees move a little as the limb twists and Rigify's do not: from the upper arm and the thigh
down the Daz bones take the turn only and keep their own places (user decision 2026-12-29: Daz's pose counts), and a hand
is off its control by what elbow and wrist move together, up to 0.49 and 0.93 cm at a twist of 90 degrees, a foot by the
knee's 0.42 (men; women 0.2, 0.43 and 0.03). The limbs' IK bends about Daz's own elbow and knee axes (`_limb_axes`; of
Genesis 9 the elbows' only: its knees are 3.3 degrees off), and a leg whose knee rests behind the line from hip to ankle
gets a start bend, or IK would bend it backwards (`knees_forward`). Fingers and thumbs of all of them curl about Daz's
bend axes when their control is scaled (`_curl_axes`). A rig from before has other axes (RIG_VERSION): made again for an
update it keeps them, for the keys on its controls.

`transfer_animation` (plan item 10.4) bakes the Daz bones' own keys (an imported Daz animation) onto the controls:
FK controls frame by frame, the forearm twist controls, the IK controls snapped with Rigify's own IK->FK snap;
`match_pose` (plan item 14.2) does the same for the Daz bones' pose at one frame, without keys.
"""

import ast
import contextlib
import importlib
import json
import math
import re

import addon_utils
import bpy
from bpy_extras import anim_utils
from mathutils import Matrix, Vector

from . import importer, rig_pair
from .dbb_format import pose
from .language import some

HELPER_PREFIX = "DBB-"
LOCAL_PREFIX = "DBL-"
SWING_PREFIX = "DBS-"  # Genesis 8 and 3: the whole turn of a limb bone cut in two (`_share_turn`)
HELPER_COLLECTION = "DBB Helpers"
CONSTRAINT = rig_pair.RIGIFY
TWIST = "forearm_twist"  # forearm twist controls, forearm_twist.L/.R
TWIST_CONSTRAINT = "DBB forearm twist"
SIDES = (("l_", ".L"), ("r_", ".R"))
METARIG = "dbb_metarig"  # on the metarig: the name of the Daz armature it was made for (`_in_place_of_deleted`)
# on a Daz armature: JSON, the F-curves (path, index) that were muted already when a transfer muted the rest (`_asleep`)
MUTED = "dbb_rigify_muted"
FINGERS = (("index", "f_index"), ("mid", "f_middle"), ("ring", "f_ring"), ("pinky", "f_pinky"))
HAND_PARTS = ("palm.", "thumb.", "f_")
# the metarig bone the thumb hangs from: Genesis 9's thumb hangs from the hand, Rigify's human metarig puts it under
# palm.01 (the index metacarpal), so turning that metacarpal turned the thumb (plan item 17.4; "palm.01" before it)
THUMB_PARENT = "hand"
FINGER_TWIST = "DBB finger twist"
# the rigs add_rigify makes ("dbb_rigify_version" on the rig): 2 since plan item 17.4 (thumbs from the hand, the first
# segments' twist, `finger_twist`; a rig without it was made before and is left as it is), 3 since root plan item 161, when
# the fingers and Genesis 9's arms got Daz's axes (DAZ_AXES)
RIG_VERSION = 3
DAZ_AXES = 3
POSED = 1e-5  # a bone's own channels further than this (metres, factors) from none are a pose
# Genesis 9's bone -> the one of Genesis 8, 8.1 and 3 that starts where it does (of a side: without "l_" and "l")
OLDER = {"spine1": "abdomenLower", "spine2": "abdomenUpper", "spine3": "chestLower", "spine4": "chestUpper",
         "neck1": "neckLower", "neck2": "neckUpper"}
OLDER_SIDE = {"shoulder": "Collar", "upperarm": "ShldrBend", "forearm": "ForearmBend", "hand": "Hand",
              "indexmetacarpal": "Carpal1", "midmetacarpal": "Carpal2", "ringmetacarpal": "Carpal3",
              "pinkymetacarpal": "Carpal4", "thigh": "ThighBend", "shin": "Shin", "foot": "Foot", "toes": "Toe",
              **{f"{f}{j}": f"{f.capitalize()}{j}" for f in ("index", "mid", "ring", "pinky", "thumb") for j in (1, 2, 3)}}
OLDER_TWIST = {"upperarm": "ShldrTwist", "forearm": "ForearmTwist", "thigh": "ThighTwist"}  # each hangs from its Bend bone
SIDE = "dbb_side"  # on DBS-<Twist bone>: which of two answers its Bend bone takes close to 90 degrees (`_share_turn`)
SIDE_NEAR = 0.02  # how close: the cosine
KNEE_START = "DBB knee start"
KNEE_BENT = math.radians(1.0)  # a knee that rests bent less than this gets a start bend
KNEE_ANGLE = math.radians(5.0)  # of 1 to 45 degrees each did the same


class RigifyError(Exception):
    pass


def older(daz_rig):
    """Whether `daz_rig` is a Genesis 8, 8.1 or 3 armature, whose limb bones are cut into Bend and Twist bones."""
    return daz_rig is not None and "lShldrBend" in daz_rig.data.bones


def bone_name(name, old):
    """Genesis 9's bone `name` as Genesis 8 and 3 call it if `old`: of a limb cut in two the Bend bone, where it starts."""
    if not old:
        return name
    return name[0] + OLDER_SIDE[name[2:]] if name[:2] in ("l_", "r_") else OLDER.get(name, name)


def twist_of(old):
    """Twist bone -> its Bend bone, of the limb bones Genesis 8 and 3 have cut in two; empty for Genesis 9."""
    return {p[0] + t: p[0] + OLDER_SIDE[k] for p, _ in SIDES for k, t in OLDER_TWIST.items()} if old else {}


def turned_only(daz_rig):
    """The followed bones that take only their turn from the Rigify rig: of Genesis 8 and 3 the limbs'."""
    if not older(daz_rig):
        return frozenset()
    trunk = ("torso", "ORG-spine", "ORG-shoulder")
    return frozenset(n for n, target in plan(daz_rig)[1].items() if not target.startswith(trunk))


def plan(daz_rig=None):
    """(layout, follow): metarig bone -> (head, tail) specs, and Daz bone -> generated rig bone it follows, for the
    generation of `daz_rig` (without one Genesis 9).

    A spec is (kind, Daz bone[, another]): "c" the bone's head (its Daz centre), "t" its tail; "pelvis", "top", "heel"
    and "heel_tail" are worked out in `_point`.
    """
    old = older(daz_rig)
    n = {g: bone_name(g, old) for g in ("spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head", "l_thigh")}
    layout, follow = {}, {"hip": "torso", "pelvis": "ORG-spine"}
    layout["spine"] = (("pelvis", n["spine1"], n["l_thigh"]), ("c", n["spine1"]))
    chain = [n[g] for g in ("spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head")]
    for i, name in enumerate(chain):
        meta = f"spine.{i + 1:03d}"
        layout[meta] = (("c", name), ("c", chain[i + 1]) if i + 1 < len(chain) else ("top", name, n["neck1"]))
        follow[name] = "ORG-" + meta
    for p, s in SIDES:
        def bone(daz):
            return bone_name(p + daz, old)

        def add(meta, daz, head, tail):
            layout[meta + s] = (head, tail)
            if daz:
                follow[bone(daz)] = "ORG-" + meta + s
                if old and daz in OLDER_TWIST:
                    follow[p[0] + OLDER_TWIST[daz]] = "ORG-" + meta + s

        add("shoulder", "shoulder", ("c", bone("shoulder")), ("c", bone("upperarm")))
        add("upper_arm", "upperarm", ("c", bone("upperarm")), ("c", bone("forearm")))
        add("forearm", "forearm", ("c", bone("forearm")), ("c", bone("hand")))
        add("hand", "hand", ("c", bone("hand")), ("c", bone("mid1")))
        for k, (daz, meta) in enumerate(FINGERS):
            add(f"palm.{k + 1:02d}", daz + "metacarpal", ("c", bone(f"{daz}metacarpal")), ("c", bone(f"{daz}1")))
        for daz, meta in FINGERS + (("thumb", "thumb"),):
            for j in (1, 2, 3):
                tail = ("c", bone(f"{daz}{j + 1}")) if j < 3 else ("t", bone(f"{daz}3"))
                add(f"{meta}.{j:02d}", f"{daz}{j}", ("c", bone(f"{daz}{j}")), tail)
        add("thigh", "thigh", ("c", bone("thigh")), ("c", bone("shin")))
        add("shin", "shin", ("c", bone("shin")), ("c", bone("foot")))
        add("foot", "foot", ("c", bone("foot")), ("c", bone("toes")))
        add("toe", "toes", ("c", bone("toes")), ("t", bone("toes")))
        add("heel.02", None, ("heel", bone("foot"), bone("toes")), ("heel_tail", bone("foot"), bone("toes")))
    return layout, follow


def _point(spec, bones):
    """A metarig point (Daz armature space) from a spec of `plan`."""
    kind, b = spec[0], bones[spec[1]]
    if kind == "c":
        return b.head_local.copy()
    if kind == "t":
        return b.tail_local.copy()
    other = bones[spec[2]]
    if kind == "pelvis":  # below the first spine bone, at the height of the hip joints
        return Vector((b.head_local.x, b.head_local.y, other.head_local.z))
    if kind == "top":  # the head bone is short in Genesis 9: give the head control a head's size
        neck = (b.head_local - other.head_local).length
        return b.head_local + Vector((0.0, 0.0, max(b.length, 1.2 * neck)))
    if kind in ("heel", "heel_tail"):  # under the heel, across the foot, from the inside out (Rigify's own layout)
        ankle = b.head_local
        width = 0.35 * (other.head_local - ankle).length
        outward = 1.0 if ankle.x >= 0.0 else -1.0
        floor = min(other.head_local.z, other.tail_local.z)
        x = ankle.x + (outward if kind == "heel_tail" else -outward) * width
        return Vector((x, ankle.y + 0.4 * width, floor))
    raise RigifyError(f"unknown point kind {kind!r}")


def _frame(direction, normal):
    e1 = direction.normalized()
    e2 = (normal - e1 * normal.dot(e1)).normalized()
    return Matrix((e1, e2, e1.cross(e2))).transposed()


def ensure_rigify():
    """Enable Rigify, the add-on Blender ships, when it is off: the same as ticking it in Edit > Preferences >
    Add-ons (it stays on). Returns True when this call enabled it (plan item 12.3)."""
    if addon_utils.check("rigify")[1]:
        return False
    bpy.ops.preferences.addon_enable(module="rigify")  # the check box's own operator
    return bool(addon_utils.check("rigify")[1])


def check(daz_rig):
    """Problems that stop `add_rigify` (empty list: none)."""
    problems = []
    if not addon_utils.check("rigify")[1]:
        problems.append("Rigify is not enabled (Edit > Preferences > Add-ons > Rigify)")
    if daz_rig is None or daz_rig.type != "ARMATURE":
        problems.append("select the armature of a figure imported from Daz")
        return problems
    rig = control_rig(daz_rig)
    if rig is not None:
        problems.append(f"{daz_rig.name} already has the Rigify rig {rig.name}")
    changed = importer.changed_shapes(daz_rig)
    if changed:  # the rig is made from the rest skeleton, which is at the shape sent (plan item 21.1)
        problems.append(f"{daz_rig.name}'s shape sliders differ from the shape sent from Daz ({some(changed)}): "
                        f"Reset Daz Sliders first")
    missing = missing_bones(daz_rig)
    if missing:
        problems.append(f"{daz_rig.name} is not a Genesis 9, 8, 8.1 or 3 armature (missing {some(missing)})")
    return problems


def missing_bones(daz_rig):
    """The bones a Rigify rig is made from that `daz_rig` lacks: none in a Genesis 9, 8, 8.1 or 3 armature."""
    layout, follow = plan(daz_rig)
    names = set(follow) | {name for head_tail in layout.values() for spec in head_tail for name in spec[1:]}
    return sorted(n for n in names if n not in daz_rig.data.bones)


def build_metarig(context, daz_rig, collection, version):
    """Rigify's human metarig fitted to the Daz bones of `daz_rig` (same object transform), with the axes of a rig of
    `version` (RIG_VERSION)."""
    layout, _ = plan(daz_rig)
    bones = daz_rig.data.bones
    importer.activate(context, daz_rig, "OBJECT")
    bpy.ops.object.armature_human_metarig_add()
    meta = context.view_layer.objects.active
    if meta is daz_rig or meta.type != "ARMATURE":
        raise RigifyError("Rigify did not add its human metarig")
    meta.name = f"{daz_rig.name} metarig"
    meta[METARIG] = daz_rig.name
    for c in list(meta.users_collection):
        c.objects.unlink(meta)
    collection.objects.link(meta)
    meta.matrix_world = daz_rig.matrix_world.copy()
    importer.activate(context, meta, "EDIT")
    try:
        ebs = meta.data.edit_bones
        # Genesis has five torso bones: shift neck and head down the names and add one
        for old, new in (("spine.006", "spine.007"), ("spine.005", "spine.006"), ("spine.004", "spine.005")):
            ebs[old].name = new
        torso = ebs.new("spine.004")
        torso.head, torso.tail = ebs["spine.003"].tail.copy(), ebs["spine.005"].head.copy()
        torso.roll = ebs["spine.003"].roll
        torso.parent = ebs["spine.003"]
        torso.use_connect = True
        if "Torso" in meta.data.collections:
            meta.data.collections["Torso"].assign(torso)
        ebs["spine.005"].parent = torso
        for s in (".L", ".R"):
            ebs["shoulder" + s].parent = torso
            ebs["thumb.01" + s].use_connect = False  # where it is: only its parent changes
            ebs["thumb.01" + s].parent = ebs[THUMB_PARENT + s]
        for eb in list(ebs):  # face, breasts, pelvis controls: no Genesis 9 counterpart here
            if eb.name not in layout:
                ebs.remove(eb)
        missing = [n for n in layout if n not in ebs]
        if missing:
            raise RigifyError(f"Rigify's human metarig has no bone {', '.join(missing)}")

        template = {eb.name: (eb.tail - eb.head, eb.z_axis.copy(), eb.use_connect) for eb in ebs}
        targets = {n: (_point(h, bones), _point(t, bones)) for n, (h, t) in layout.items()}
        hands = {}
        for s in (".L", ".R"):
            t_dir = template["hand" + s][0]
            t_normal = (ebs["palm.01" + s].tail - ebs["hand" + s].head).cross(
                ebs["palm.04" + s].tail - ebs["hand" + s].head)
            g_head, g_tail = targets["hand" + s]
            g_normal = (targets["palm.01" + s][1] - g_head).cross(targets["palm.04" + s][1] - g_head)
            hands[s] = _frame(g_tail - g_head, g_normal) @ _frame(t_dir, t_normal).transposed()
        for eb in ebs:
            eb.use_connect = False
        for name, (head, tail) in targets.items():
            eb = ebs[name]
            eb.head, eb.tail = head, tail
            t_dir, t_z, _ = template[name]
            if name.startswith(HAND_PARTS):
                z = hands[name[-2:]] @ t_z
            else:
                z = t_dir.rotation_difference(tail - head) @ t_z
            eb.align_roll(z)
        for limb, axis in _limb_axes(daz_rig, version).items():  # the axis its IK bends about: Daz's own
            for name in ("upper_arm", "forearm", "hand") if limb[0] == "upper_arm" else limb[:1] + ("shin",):
                eb = ebs[name + limb[1]]
                eb.align_roll((axis if axis.dot(eb.x_axis) >= 0.0 else -axis).cross(eb.y_axis))
        curls = _curl_axes(daz_rig) if version >= DAZ_AXES else {}
        for name, axis in curls.items():
            ebs[name].align_roll(axis.cross(ebs[name].y_axis))
        for name, (_, _, connected) in template.items():
            eb = ebs[name]
            if connected and eb.parent is not None and (eb.head - eb.parent.tail).length < 1e-6:
                eb.use_connect = True
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    # a control for each metacarpal (Rigify's "Extra FK Controls"; the palm control still spreads over them): Genesis 9
    # poses its four metacarpals one by one, and transfer_animation needs a control for each
    for s in (".L", ".R"):
        meta.pose.bones["palm.01" + s].rigify_parameters.make_extra_control = True
    for name in curls:
        if name[:-2].endswith(".01"):  # the finger as one: rolled as above; "automatic" is up to 80 degrees off
            meta.pose.bones[name].rigify_parameters.primary_rotation_axis = "X"
    for (limb, s) in _limb_axes(daz_rig, version):
        params = meta.pose.bones[limb + s].rigify_parameters
        params.rotation_axis = "x"  # as rolled above; "automatic" takes the plane the limb rests in, up to 42 degrees off
        params.auto_align_extremity = limb == "thigh"  # the foot and toe rolled as "automatic" rolls them
    return meta


def _limb_axes(daz_rig, version):
    """(metarig bone, side) -> the axis (armature space) the elbow or the knee bends about in Daz: the X axis of the
    forearm (Genesis 8 and 3: its Bend bone) and of the shin as Blender has them. The legs of Genesis 9 keep Rigify's
    automatic axis, 3.3 degrees off, for the feet; so do its arms in a rig from before DAZ_AXES."""
    old = older(daz_rig)
    limbs = (("upper_arm", "forearm"), ("thigh", "shin")) if old else (("upper_arm", "forearm"),) if version >= DAZ_AXES else ()
    bones = daz_rig.data.bones
    return {(meta, s): bones[bone_name(p + daz, old)].matrix_local.to_3x3().col[0].normalized()
            for p, s in SIDES for meta, daz in limbs}


def _curl_axes(daz_rig):
    """Metarig bone -> the axis (armature space) that segment of a finger or thumb curls about in Daz: of its bend channel
    (fingers Z, thumbs Y), turned so that a positive turn about it goes to the side Daz's limits leave more room on, into
    the hand. Scaling the finger's control down is such a turn."""
    out, old = {}, older(daz_rig)
    for p, s in SIDES:
        for daz, meta, channel in [(d, m, "z") for d, m in FINGERS] + [("thumb", "thumb", "y")]:
            for j in (1, 2, 3):
                name = bone_name(f"{p}{daz}{j}", old)
                b, limits = daz_rig.data.bones[name], daz_rig.pose.bones[name].constraints.get(importer.LIMITS_CONSTRAINT)
                frame = b.matrix_local.to_3x3()
                i, sign = pose.rest_channel_map([float(v) for v in b["dbb_orientation"]], frame)[channel]
                a = "xyz"[i]
                if limits is not None and getattr(limits, "use_limit_" + a):
                    side = getattr(limits, "min_" + a) + getattr(limits, "max_" + a)
                else:  # as the figures have it
                    side = sign * (-1.0 if (p == "l_") == (channel == "z") else 1.0)
                out[f"{meta}.0{j}{s}"] = frame.col[i].normalized() * math.copysign(1.0, side)
    return out


def generate(context, meta):
    """Generate the Rigify rig from `meta`; Rigify's own errors come through as RigifyError."""
    importer.activate(context, meta, "OBJECT")
    gen = importlib.import_module("rigify.generate")
    try:
        gen.generate_rig(context, meta)
    except Exception as e:
        raise RigifyError(f"Rigify could not generate the rig: {e}") from e
    rig = meta.data.rigify_target_rig
    if rig is None:
        raise RigifyError("Rigify generated no rig")
    return rig


def _copy_color(dst, src):
    dst.palette = src.palette
    if src.palette == "CUSTOM":
        for k in ("normal", "select", "active"):
            setattr(dst.custom, k, getattr(src.custom, k))


def _twist_control(rig, s):
    """Pose settings, bone collections, colour and widget of the forearm twist control on side `s` (".L"/".R"): it
    turns about the forearm's axis only, and shows with the arm's FK and IK controls."""
    name = TWIST + s
    pb, bone = rig.pose.bones[name], rig.data.bones[name]
    pb.rotation_mode = "YXZ"
    pb.lock_location = pb.lock_scale = (True, True, True)
    pb.lock_rotation = (True, False, True)
    for src in ("forearm_fk" + s, "hand_ik" + s):
        if src in rig.data.bones:
            for coll in rig.data.bones[src].collections:
                coll.assign(bone)
    if "forearm_fk" + s in rig.data.bones:
        _copy_color(bone.color, rig.data.bones["forearm_fk" + s].color)
        _copy_color(pb.color, rig.pose.bones["forearm_fk" + s].color)
    try:  # Rigify's own circle (as on its limb controls); the control works without it
        widgets = importlib.import_module("rigify.utils.widgets_basic")
        widgets.create_circle_widget(rig, name, radius=0.5, head_tail=1.0)
    except (ImportError, AttributeError):
        pass


def attach(context, daz_rig, rig):
    """Helper bones in `rig` and Copy Transforms on the Daz bones that have a counterpart.

    DBB-<bone> carries the Daz bone's rest frame and moves with the Rigify ORG bone of the same body part. DBL-<bone>
    carries the same frame in the Daz hierarchy (child of DBL-<Daz parent>) and copies DBB-<bone>, so its local
    transform is the pose Rigify gives the bone relative to its Daz parent. The Daz bone copies that local transform
    (one without a followed Daz parent, the hip, copies DBB-<bone> in world space): what the importer's slider
    constraints add to a parent then carries its children as in Daz (Waist Bend bends the spine and the arms and the
    head go with it). Without sliders the Daz bones end up where the DBB- helpers are, as with a world-space copy.
    The forearm helpers also take the wrist's twist and the forearm twist controls' (`_twist_control`).

    Of Genesis 8 and 3 the limbs' bones copy the turn only (`turned_only`) and a limb bone cut in two goes through
    `_share_turn`. The metatarsals, between foot and toe, follow the foot and keep their own channels, which
    DBL-<metatarsals> repeats, so that the toe turns as its control does.
    """
    _, follow = plan(daz_rig)
    halves, turned = twist_of(older(daz_rig)), turned_only(daz_rig)
    let_go(daz_rig)
    bones = daz_rig.data.bones
    above = {name: bones[name].parent.name if bones[name].parent else None for name in follow}
    between = [above[name] for name in turned if above[name] not in follow]
    above.update({name: bones[name].parent.name for name in between})
    parents = {name: up if up in follow or up in between else None for name, up in above.items()}
    forearms = {p: p[0] + OLDER_TWIST["forearm"] if halves else p + "forearm" for p, _ in SIDES}
    to_rig = rig.matrix_world.inverted() @ daz_rig.matrix_world
    importer.activate(context, rig, "EDIT")
    try:
        ebs = rig.data.edit_bones
        coll = rig.data.collections.get(HELPER_COLLECTION) or rig.data.collections.new(HELPER_COLLECTION)
        coll.is_visible = False

        def helper(prefix, b, name=None):
            eb = ebs.new(prefix + (name or b.name))
            eb.head = to_rig @ b.head_local
            eb.tail = to_rig @ b.tail_local
            length = eb.length
            eb.matrix = to_rig @ b.matrix_local
            eb.length = length
            eb.use_deform = False
            coll.assign(eb)
            return eb

        def inherit(eb, b):
            eb.use_inherit_rotation = b.use_inherit_rotation
            eb.inherit_scale = b.inherit_scale
            eb.use_local_location = b.use_local_location

        for name in [*follow, *between]:
            if name in follow:
                target = follow[name]
                if target not in ebs:
                    raise RigifyError(f"the generated rig has no bone {target}")
                if name not in halves.values():
                    helper(HELPER_PREFIX, bones[name]).parent = ebs[target]
            # local helpers inherit as the Daz bones do, so that their local transforms mean the same
            inherit(helper(LOCAL_PREFIX, bones[name]), bones[name])
        for name, parent in parents.items():
            if parent:
                ebs[LOCAL_PREFIX + name].parent = ebs[LOCAL_PREFIX + parent]
        for twist, bend in halves.items():
            eb = helper(SWING_PREFIX, bones[bend], twist)
            inherit(eb, bones[bend])
            eb.parent = ebs[LOCAL_PREFIX + parents[bend]]
        # a twist control on each forearm, in the Daz forearm's frame, over its wrist half (Genesis 8's and 3's Twist
        # bone is that half)
        for p, s in SIDES:
            b = bones[forearms[p]]
            eb = ebs.new(TWIST + s)
            eb.head, eb.tail = to_rig @ b.head_local, to_rig @ b.tail_local
            m = to_rig @ b.matrix_local
            if not halves:
                m.translation = to_rig @ ((b.head_local + b.tail_local) * 0.5)
            eb.matrix = m
            eb.length = b.length * (1.0 if halves else 0.5)
            eb.use_deform = False
            eb.parent = ebs[follow[forearms[p]]]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    # the wrist's twist turns the forearm, as Rigify's own deform bones do (Daz then spreads it on the twist bones), and
    # the forearm's twist control turns it further: the Daz forearm's own twist, apart from the hand's. Both turn it
    # about the Rigify forearm's axis, which ends at the wrist: the Daz hand stays where it is on its forearm, as in Daz,
    # also when the Daz forearm's own axis misses the wrist (a shape moved the elbow, plan item 21.2b; about its own
    # axis the forearm would carry the wrist round while Rigify's hand stays put, and the Daz hand would move on it).
    # Genesis 8's and 3's hands keep their place by themselves: there it is the Twist bone's own axis, as in Daz
    for p, s in SIDES:
        helper_pb = rig.pose.bones[HELPER_PREFIX + forearms[p]]
        for name, subtarget in (("DBB wrist twist", "ORG-hand" + s), (TWIST_CONSTRAINT, TWIST + s)):
            con = helper_pb.constraints.new("COPY_ROTATION")
            con.name = name
            con.target, con.subtarget = rig, subtarget
            con.use_x = con.use_z = False
            con.euler_order = "YXZ"
            con.target_space = "LOCAL"
            if halves:
                con.owner_space = "LOCAL"
            else:
                con.owner_space = "CUSTOM"
                con.space_object, con.space_subtarget = rig, follow[forearms[p]]
            con.mix_mode = "BEFORE"
        _twist_control(rig, s)
    for twist, bend in halves.items():
        _share_turn(daz_rig, rig, twist, bend)
    for name in between:
        _repeat_channels(daz_rig, rig, name)
    for name in follow:
        if name not in halves.values():
            con = rig.pose.bones[LOCAL_PREFIX + name].constraints.new("COPY_ROTATION" if name in turned else "COPY_TRANSFORMS")
            con.name = CONSTRAINT
            con.target, con.subtarget = rig, HELPER_PREFIX + name
    for name in follow:
        pb = daz_rig.pose.bones[name]
        con = pb.constraints.new("COPY_ROTATION" if name in turned else "COPY_TRANSFORMS")
        con.name = CONSTRAINT
        if parents[name]:
            con.target, con.subtarget = rig, LOCAL_PREFIX + name
            con.owner_space = con.target_space = "LOCAL"
        else:
            con.target, con.subtarget = rig, HELPER_PREFIX + name
        # first: the importer's slider constraints then add what the sliders add to the pose Rigify makes
        pb.constraints.move(len(pb.constraints) - 1, 0)
    daz_rig["dbb_rigify"] = rig.name
    rig["dbb_figure"] = daz_rig.name
    return len(follow)


def _twist_axis(daz_rig, twist, bend):
    """(order, aside, across): the Euler order of a Bend bone and how the axis of the Twist bone hanging from it lies in its
    frame: turned by `aside` (radians) about the order's middle axis, `across` (a sine) towards that axis."""
    order = daz_rig.pose.bones[bend].rotation_mode
    if order not in ("YXZ", "YZX"):
        raise RigifyError(f"{bend} turns in the order {order}")
    c = daz_rig.data.bones[bend].matrix_local.to_3x3().inverted() @ daz_rig.data.bones[twist].matrix_local.to_3x3().col[1]
    c.normalize()
    return (order, math.atan2(c.z, c.y), -c.x) if order == "YXZ" else (order, math.atan2(-c.x, c.y), c.z)


def _share_turn(daz_rig, rig, twist, bend):
    """Share a limb bone's turn between the Bend bone and the Twist bone hanging from it (Genesis 8 and 3), as Daz's own
    channels do. The Twist bone's helper has the whole turn, and DBS-<Twist bone> repeats it in the Bend bone's frame. The
    Bend bone has two channels, m and then o in the Euler order (Y, its own length, comes first and stays 0): the ones
    that bring the Twist bone's axis to where the whole turn has it, which leaves the Twist bone a turn about that axis
    alone. Drivers on the Bend bone's local helper work them out, exactly also where the two bones' axes lie apart (up to
    0.5 degrees, `_twist_axis`), a and b being the outer and the middle angle of the whole turn. Two answers do: the one
    taken has o within 90 degrees of the middle of Daz's limits, which are less than 180 degrees wide. With m at 90
    degrees, as far off as the axes lie apart, both can lie within the limits: there SIDE on DBS-<Twist bone> decides,
    which `transfer_animation` and `match_pose` set to what Daz's channels have (`_side`)."""
    swing = rig.pose.bones[SWING_PREFIX + twist]
    con = swing.constraints.new("COPY_ROTATION")
    con.name = CONSTRAINT
    con.target, con.subtarget = rig, HELPER_PREFIX + twist
    swing[SIDE] = 0.0
    order, aside, across = _twist_axis(daz_rig, twist, bend)
    pb = rig.pose.bones[LOCAL_PREFIX + bend]
    pb.rotation_mode = swing.rotation_mode = order
    middle, outer = order[1], order[2]
    limits, axis = daz_rig.pose.bones[bend].constraints.get(importer.LIMITS_CONSTRAINT), outer.lower()
    mid = 0.5 * (getattr(limits, "min_" + axis) + getattr(limits, "max_" + axis)) if limits is not None and getattr(
        limits, "use_limit_" + axis) else 0.0
    reach = (f"(1 if cos(a-{mid:.7f})*cos(b)+s>=0 else -1)*sqrt(max(0,{1.0 - across * across:.9f}-sin(b)*sin(b)))"
             .replace("--", "+"))
    for letter, expression in (
            (middle, f"atan2(sin(b),{reach})-{aside:.9f}"),
            (outer, f"atan2(sin(a)*cos(b),cos(a)*cos(b))-atan2({across:.9f},{reach})")):
        drv = pb.driver_add("rotation_euler", "XYZ".index(letter)).driver
        drv.type = "SCRIPTED"
        for name, turned in (("a", outer), ("b", middle)):
            var = drv.variables.new()
            var.name, var.type = name, "TRANSFORMS"
            target = var.targets[0]
            target.id, target.bone_target = rig, swing.name
            target.transform_type, target.transform_space = "ROT_" + turned, "LOCAL_SPACE"
            target.rotation_mode = order
        var = drv.variables.new()
        var.name = "s"
        var.targets[0].id = rig
        var.targets[0].data_path = f'pose.bones["{swing.name}"]["{SIDE}"]'
        drv.expression = expression.replace("--", "+")


def _side(daz_rig, twist, bend):
    """SIDE of a limb bone cut in two for the channels its Bend bone has now: 0 but near 90 degrees (`_share_turn`)."""
    order, aside, _ = _twist_axis(daz_rig, twist, bend)
    reach = math.cos(daz_rig.pose.bones[bend].rotation_euler["XYZ".index(order[1])] + aside)
    return math.copysign(SIDE_NEAR, reach) if abs(reach) < SIDE_NEAR else 0.0


def _repeat_channels(daz_rig, rig, name):
    """Drive the local helper of a bone the Rigify rig does not move with the bone's own channels."""
    pb = rig.pose.bones[LOCAL_PREFIX + name]
    pb.rotation_mode = daz_rig.pose.bones[name].rotation_mode
    for i in range(3):
        drv = pb.driver_add("rotation_euler", i).driver
        drv.type = "SUM"
        var = drv.variables.new()
        var.targets[0].id = daz_rig
        var.targets[0].data_path = f'pose.bones["{name}"].rotation_euler[{i}]'


def knees_forward(context, daz_rig, rig):
    """Make the IK limbs that bend about Daz's axes (`_limb_axes`) bend the way Daz's do. Rigify puts the pole
    control where the elbow or the knee rests off the line through the limb: up to 42 degrees beside the axis the
    limb bends about, and behind the knee of the male figures, which rests 0.1 cm behind that line. The pole goes in
    front of the axis (the elbow's side is the one it rests on), and a knee that rests bent less than KNEE_BENT
    forwards gets a start bend, a Limit Rotation before its IK: Blender's solver bends a chain the way it starts.
    Returns the legs that got one."""
    axes = _limb_axes(daz_rig, rig["dbb_rigify_version"])
    if not axes:
        return []
    bones, to_rig = daz_rig.data.bones, (rig.matrix_world.inverted() @ daz_rig.matrix_world).to_3x3()
    poles, started = {}, []
    for (limb, s), axis in axes.items():
        axis = (to_rig @ axis).normalized()
        upper, lower = rig.data.bones["ORG-" + limb + s], rig.data.bones[
            ("ORG-forearm" if limb == "upper_arm" else "ORG-shin") + s]
        root, joint, tip = upper.head_local, lower.head_local, lower.tail_local
        whole = tip - root
        if limb == "thigh":  # Daz's shin bends the knee with its X channel up
            b = bones[("l" if s == ".L" else "r") + "Shin"]
            sign = pose.rest_channel_map([float(v) for v in b["dbb_orientation"]], b.matrix_local.to_3x3())["x"][1]
            axis *= sign
        ahead = whole.cross(axis).normalized()
        rests = (joint - root).dot(ahead)
        if limb == "upper_arm" and rests < 0.0:
            ahead, rests, axis = -ahead, -rests, -axis
        bend = (joint - root).angle(tip - joint) * (1.0 if rests > 0.0 else -1.0)
        poles[limb + "_ik_target" + s] = (joint, ahead * whole.length)
        z = upper.matrix_local.to_3x3().col[2] + lower.matrix_local.to_3x3().col[2]
        end = rig.pose.bones[("MCH-forearm_ik" if limb == "upper_arm" else "MCH-shin_ik") + s]
        for con in end.constraints:
            if con.type == "IK" and con.pole_target is not None:
                con.pole_angle = math.copysign(math.pi / 2, z.dot(ahead))
        if limb == "thigh" and bend < KNEE_BENT:
            con = end.constraints.new("LIMIT_ROTATION")
            con.name = KNEE_START
            con.use_limit_x = True
            con.min_x = con.max_x = math.copysign(KNEE_ANGLE, axis.dot(end.bone.matrix_local.to_3x3().col[0]))
            con.owner_space = "LOCAL"
            end.constraints.move(len(end.constraints) - 1, 0)
            started.append(limb + s)
    importer.activate(context, rig, "EDIT")
    try:
        ebs = rig.data.edit_bones
        for name, (joint, ahead) in poles.items():
            pole = ebs[name]
            move = joint + ahead - pole.head
            for eb in (pole, pole.parent):
                if eb is not None and (eb is pole or (eb.head - pole.head).length < 1e-5 or eb.name.startswith("MCH-" + name)):
                    eb.head, eb.tail = eb.head + move, eb.tail + move
            pole.tail = pole.head - ahead / 8
            pole.roll = 0.0
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    return started


def finger_twist(rig):
    """A Copy Rotation on the first segment of each finger and thumb (ORG-f_*.01, ORG-thumb.01; plan item 17.4).
    Rigify's finger aims that segment along its stretch bone (MCH-<segment>, hung from the palm and stretched to the
    second control), which turns by the shortest arc and drops the twist of the segment's own control. In the stretch
    bone's space the control's rotation is that twist about Y alone, so taking Y (YXZ, the twist applied first) puts
    the segment where its control is. Returns how many segments have it."""
    count = 0
    for _, s in SIDES:
        for meta in [m for _, m in FINGERS] + ["thumb"]:
            name = f"{meta}.01{s}"
            org = rig.pose.bones.get("ORG-" + name)
            if org is None or name not in rig.pose.bones or "MCH-" + name not in rig.pose.bones:
                continue
            con = org.constraints.get(FINGER_TWIST) or org.constraints.new("COPY_ROTATION")
            con.name = FINGER_TWIST
            con.target, con.subtarget = rig, name
            con.use_x = con.use_z = False
            con.use_y = True
            con.euler_order = "YXZ"
            con.mix_mode = "REPLACE"
            con.owner_space = con.target_space = "CUSTOM"
            con.space_object, con.space_subtarget = rig, "MCH-" + name
            count += 1
    return count


def stretch_off(rig):
    """Start the limbs without IK stretch (user decision 2026-12-06): Daz deforms a vertex that blends bones of
    different scale its own way (dual-quaternion skinning; up to 0.51 cm at the shoulders when Rigify stretched the
    arms), and Daz itself has no IK stretch. Sets each limb's "IK Stretch" to 0 (also its default) and makes the IK
    bones' own stretch (Rigify's 0.1, which still lengthens a limb by up to 3.5 % toward a target Rigify keeps within
    1.035 limb lengths) follow that switch, so turning IK Stretch back on gives Rigify's behaviour again.
    Returns the names of the bones holding the switch."""
    drivers = {fc.data_path: fc for fc in (rig.animation_data.drivers if rig.animation_data else [])}
    switches, done = set(), set()
    for pb in rig.pose.bones:
        for con in pb.constraints:
            if con.type != "IK" or con.target is not rig or con.subtarget not in rig.pose.bones:
                continue
            # the IK target's distance limit is what Rigify drives with the limb's IK Stretch
            path = None
            for tcon in rig.pose.bones[con.subtarget].constraints:
                fc = drivers.get(f'pose.bones["{con.subtarget}"].constraints["{tcon.name}"].influence')
                for var in (fc.driver.variables if fc else []):
                    if var.targets[0].data_path.endswith('["IK_Stretch"]'):
                        path = var.targets[0].data_path
            if path is None:
                continue
            switches.add(path.split('"')[1])
            chain, b = [], pb
            while b is not None and len(chain) < (con.chain_count or 1):
                chain.append(b)
                b = b.parent
            for b in chain:
                if b.name in done or b.ik_stretch <= 0.0:
                    continue
                done.add(b.name)
                fc = b.driver_add("ik_stretch")
                fc.keyframe_points.clear()
                drv = fc.driver
                drv.type = "SCRIPTED"
                var = drv.variables.new()
                var.name, var.type = "s", "SINGLE_PROP"
                var.targets[0].id = rig
                var.targets[0].data_path = path
                drv.expression = f"{b.ik_stretch:.6g} * s"
    for name in sorted(switches):
        pb = rig.pose.bones[name]
        pb["IK_Stretch"] = 0.0
        pb.id_properties_ui("IK_Stretch").update(default=0.0)
    return sorted(switches)


def _place(rig, daz_rig, meta):
    """Rigify keeps a new rig object's own transform (identity) and builds the bones in the metarig's object space: the
    rig goes where the metarig, and so the figure, is (a figure away from the origin, or moved by its animation), and
    hangs on what the figure hangs on (the hand of another figure, a group), unless the user hung it on something."""
    if rig.parent is None and daz_rig.parent is not None:
        rig.parent, rig.parent_type, rig.parent_bone = daz_rig.parent, daz_rig.parent_type, daz_rig.parent_bone
    rig.matrix_world = meta.matrix_world.copy()


def add_rigify(context, daz_rig):
    """Metarig, generated rig and constraints for an imported Genesis armature (Rigify enabled first when off).
    The Daz bones' limits are turned off (plan item 17.3): Rigify's controls have none, and a Daz bone held at its limit
    would leave the mesh behind the control that poses it (the sidebar turns them on again). Those of the fingers and
    thumbs stay (root plan item 162): their controls bend them about Daz's own axes (`_curl_axes`), so what a limit takes
    off is all on one channel, and a hand slider of the figure stops where it does in Daz. The rig's thumbs hang from
    the hand and its fingers' first segments keep their controls' twist (plan item 17.4, `finger_twist`; the rig's
    "dbb_rigify_version" is RIG_VERSION). Returns a summary dict; "rigify_enabled" says this call enabled Rigify,
    "daz_limits_off" how many bones had their limits turned off, "finger_twist" how many segments got the twist,
    "knee_start" the legs that got a start bend (`knees_forward`). Of a rig the figure had before and that was deleted,
    what is left goes, and the keys it had taken over play again (root plan item 117)."""
    enabled = ensure_rigify() if daz_rig is not None and daz_rig.type == "ARMATURE" else False
    problems = check(daz_rig)
    if problems:
        raise RigifyError("; ".join(problems))
    collection = daz_rig.users_collection[0] if daz_rig.users_collection else context.scene.collection
    with _in_place_of_deleted(daz_rig):
        meta = build_metarig(context, daz_rig, collection, RIG_VERSION)
        rig = generate(context, meta)
    _place(rig, daz_rig, meta)
    switches = stretch_off(rig)
    twisted = finger_twist(rig)
    rig["dbb_rigify_version"] = RIG_VERSION
    knees = knees_forward(context, daz_rig, rig)
    count = attach(context, daz_rig, rig)
    limits_off = importer.set_limits(daz_rig, False, fingers=False) if importer.limits_state(daz_rig) else 0
    shapes_locked = importer.lock_shapes(daz_rig, rig.name)  # plan item 21.1; 21.2 rebuilds the rig instead
    for fc in _asleep(daz_rig, native_curves(daz_rig)):
        fc.mute = False
    daz_rig.pop(MUTED, None)
    meta.hide_set(True)
    importer.activate(context, rig, "POSE")
    return {"metarig": meta.name, "rig": rig.name, "followed": count, "ik_stretch_off": switches,
            "rigify_enabled": enabled, "daz_limits_off": limits_off, "finger_twist": twisted,
            "knee_start": knees, "shapes_locked": shapes_locked}


# ---------------------------------------------------------------- rebuilt at a new rest shape (plan item 21.2b)

control_rig = rig_pair.control_rig


def _held(daz_rig):
    """[(pose bone, constraint)] of the Rigify constraints of `daz_rig`, whatever they target."""
    return [(pb, c) for pb in daz_rig.pose.bones for c in pb.constraints if c.name.startswith(CONSTRAINT)]


def let_go(daz_rig):
    """Remove every Rigify constraint of `daz_rig`, whatever it targets."""
    for pb, c in _held(daz_rig):
        pb.constraints.remove(c)


def untie(daz_rig):
    """Before the bones of `daz_rig` get a pose, keys or a shape: when it has no Rigify rig (any more), it lets go of the
    one it still follows. That is one deleted in the 3D viewport, which goes on posing the bones from outside the scene,
    or the rig of the figure it is a copy of."""
    if control_rig(daz_rig) is None:
        let_go(daz_rig)


@contextlib.contextmanager
def _in_place_of_deleted(daz_rig):
    """The `with` block makes a Rigify rig for `daz_rig`: what is left in the file of one it had then goes, and the new one
    has its names. That is the rig and its metarig deleted in the 3D viewport (each keeps the other), or the hidden metarig
    of a rig that was deleted for good. A block that fails leaves all of it, and the figure bound to it, as it was."""
    data = bpy.data
    others = {rig_pair.followed(o) for o in data.objects if o.type == "ARMATURE" and o != daz_rig and o.users_scene}
    gone = [o for o in {c.target for _pb, c in _held(daz_rig) if c.target is not None}
            if not o.users_scene and o not in others]
    metas = [a for a in data.armatures if getattr(a, "rigify_target_rig", None) in gone]
    objects = gone + [o for o in data.objects if o.type == "ARMATURE" and (o.data in metas or (
        o.get(METARIG) == daz_rig.name and o.data.rigify_target_rig is None and o.name in bpy.context.view_layer.objects
        and o.hide_get()))]
    armatures = {*metas, *(o.data for o in objects)}
    names = [(b, b.name) for b in (*objects, *armatures)]
    for b, name in names:
        b.name = f"{name} deleted"
    try:
        yield
    except Exception:
        for b, name in names:
            b.rename(name, mode="ALWAYS")  # what is half-made may have the name
        raise
    let_go(daz_rig)
    for o in objects:
        data.objects.remove(o)
    for a in armatures:
        if a.users == 0 or a in metas:
            data.armatures.remove(a)


@contextlib.contextmanager
def scaled_along(context, daz_rig, rig):
    """The figure `daz_rig` gets another place and size inside: its Rigify rig (or None) then grows or shrinks with it,
    about the figure's origin. Where it stands stays; the pose put on the controls next moves them (`match_pose`)."""
    context.view_layer.update()
    figure, control = daz_rig.matrix_world.copy(), rig.matrix_world.copy() if rig is not None else None
    yield
    if rig is None:
        return
    context.view_layer.update()

    def factors(now, before):
        return Vector([a / b if b else 1.0 for a, b in zip(now.to_scale(), before.to_scale())])

    grown = factors(daz_rig.matrix_world, figure)
    one = Vector((1.0, 1.0, 1.0))
    # a rig hung on something that was scaled has the new size already
    if (grown - one).length > 1e-6 and (factors(rig.matrix_world, control) - one).length < 1e-6:
        rig.matrix_world = figure @ Matrix.Diagonal((*grown, 1.0)) @ figure.inverted_safe() @ control
        context.view_layer.update()


def metarig_of(rig):
    """The metarig Rigify generates `rig` from, or None."""
    for o in bpy.data.objects:
        if o.type == "ARMATURE" and getattr(o.data, "rigify_target_rig", None) is rig:
            return o
    return None


def followed_bones(daz_rig):
    """The Daz bones a Rigify rig moves (`attach` gave them its Copy Transforms)."""
    return [pb for pb in daz_rig.pose.bones if pb.constraints.get(CONSTRAINT) is not None]


def check_rebuild(context, daz_rig):
    """Raise RigifyError when `rebuild` and the transfer after it cannot be done for `daz_rig` (nothing changes)."""
    rig = control_rig(daz_rig)
    if rig is None:
        raise RigifyError(f"{daz_rig.name} has no Rigify control rig")
    if not followed_bones(daz_rig):
        raise RigifyError(f"no bone of {daz_rig.name} follows {rig.name}")
    missing = missing_bones(daz_rig)
    if missing:
        raise RigifyError(f"{daz_rig.name} has no bone {some(missing)}: the Rigify rig cannot be made again")
    _Matcher(context, daz_rig)  # its refusals: a bone no single control moves


def channelbag(id_data):
    """The F-curves of `id_data`'s action for its slot, or None (Blender 5's layered actions)."""
    ad = getattr(id_data, "animation_data", None)
    if ad is None or ad.action is None:
        return None
    return anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)


def _put_basis(pb, m, halves=None):
    """Give pose bone `pb` the channels of local matrix `m`, its rotation the closest to the one it has (no flips
    from one frame to the next). `halves` (`twist_of`): a limb bone cut in two gets values on Daz's axes only, for which
    there is one answer, within half a turn, also with the middle angle at 90 degrees."""
    loc, q, scale = m.decompose()
    pb.location, pb.scale = loc, scale
    r = q.to_matrix()
    if halves and pb.name in halves:
        pb.rotation_euler = (0.0, math.atan2(r[0][2], r[0][0]), 0.0)
        return
    if halves and pb.name in halves.values():
        pb.rotation_euler = (math.atan2(r[2][1], r[2][2]), 0.0, math.atan2(r[1][0], r[0][0])) \
            if pb.rotation_mode == "YXZ" else (math.atan2(-r[1][2], r[2][2]), 0.0, math.atan2(-r[0][1], r[0][0]))
        return
    if pb.rotation_mode == "QUATERNION":
        q.make_compatible(pb.rotation_quaternion)
        pb.rotation_quaternion = q
    elif pb.rotation_mode == "AXIS_ANGLE":
        axis, angle = q.to_axis_angle()
        pb.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
    else:
        pb.rotation_euler = q.to_euler(pb.rotation_mode, pb.rotation_euler)


def bake_to_daz(context, daz_rig):
    """Put the pose the Rigify rig of `daz_rig` gives the Daz bones it moves onto those bones' own channels (plan item
    21.2b), without what the sliders add after it (as they add it after the bones' own pose) and before any limit, which
    holds the two together: keyed at every frame of
    the Rigify rig's action, or set at the current frame when it has none. Their own F-curves (an imported Daz
    animation the Rigify rig took over, `transfer_animation`) are replaced, their action first kept as it was under
    another name (fake user); with no action on the Rigify rig they are muted instead, so the pose set shows.
    Returns {"frames": [first, last] or None, "bones": how many, "kept_action": name or None, "muted": curves}."""

    rig = control_rig(daz_rig)
    bones = followed_bones(daz_rig)
    names = {pb.name for pb in bones}
    halves = twist_of(older(daz_rig))
    daz_rig.pop(MUTED, None)  # those keys are replaced, or stay muted for good
    curves = _curves(rig)
    frames = None
    if curves:
        lo = min(fc.range()[0] for fc in curves)
        hi = max(fc.range()[1] for fc in curves)
        frames = list(range(int(round(lo)), int(round(hi)) + 1))
    scene = context.scene
    frame_was = (scene.frame_current, scene.frame_subframe)
    sliders = [c for pb in daz_rig.pose.bones for c in pb.constraints
               if c.name.startswith((importer.SLIDER_CONSTRAINT, importer.LIMITS_CONSTRAINT)) and not c.mute]
    meshes = [o for o in context.view_layer.objects if o.type == "MESH" and not o.hide_viewport and any(
        md.type == "ARMATURE" and md.object is daz_rig for md in o.modifiers)]
    taken = []
    try:
        for c in sliders:
            c.mute = True
        for o in meshes:
            o.hide_viewport = True
        for f in (frames or [None]):
            if f is None:
                context.view_layer.update()
            else:
                scene.frame_set(f)
            taken.append((f, [(pb, daz_rig.convert_space(pose_bone=pb, matrix=pb.matrix, from_space="POSE",
                                                         to_space="LOCAL")) for pb in bones]))
    finally:
        for c in sliders:
            c.mute = False
        for o in meshes:
            o.hide_viewport = False
        scene.frame_set(frame_was[0], subframe=frame_was[1])
    own = [fc for fc in _curves(daz_rig) if _bone_of(fc.data_path) in names
           and fc.data_path.rsplit(".", 1)[-1] in ("location", "rotation_euler", "rotation_quaternion",
                                                   "rotation_axis_angle", "scale")]
    out = {"frames": [frames[0], frames[-1]] if frames else None, "bones": len(bones), "kept_action": None,
           "muted": 0}
    if frames is None:
        for fc in own:
            if not fc.mute:
                fc.mute = True
                out["muted"] += 1
        for pb, m in taken[0][1]:
            _put_basis(pb, m, halves)
        return out
    if own:
        action = daz_rig.animation_data.action
        kept = action.copy()
        kept.name = f"{action.name} before shape"
        kept.use_fake_user = True
        out["kept_action"] = kept.name
        bag = channelbag(daz_rig)
        for fc in own:
            bag.fcurves.remove(fc)
    for f, poses in taken:
        for pb, m in poses:
            _put_basis(pb, m, halves)
            _key(pb, f)
    for fc in _curves(daz_rig):
        if _bone_of(fc.data_path) in names:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.update()
    return out


def rebuild(context, daz_rig, same_axes=False):
    """Generate the Rigify rig of `daz_rig` again in place (the same object; Rigify removes its bones and clears its
    animation) from a new metarig fitted to the Daz bones as they rest now, then do what `add_rigify` does after
    generating (plan item 21.2b). The old metarig goes, its widget collection kept; the rig's actions are kept (fake
    user). The Daz bones' pose and animation go onto the new controls with `transfer_animation` or `match_pose`; when the
    controls get their own back instead, `same_axes`: a rig from before DAZ_AXES keeps the axes it has.
    Returns a summary: "rig", "metarig", "followed", "rigify_enabled", "kept_actions"."""
    rig = control_rig(daz_rig)
    if rig is None:
        raise RigifyError(f"{daz_rig.name} has no Rigify control rig")
    version = min(RIG_VERSION, max(2, int(rig.get("dbb_rigify_version", 0)))) if same_axes else RIG_VERSION
    enabled = ensure_rigify()
    old = metarig_of(rig)
    widgets = getattr(old.data, "rigify_widgets_collection", None) if old is not None else None
    kept = []
    for id_data in (rig, rig.data):
        ad = id_data.animation_data
        for action in ([ad.action] if ad and ad.action else []) + [s.action for t in (ad.nla_tracks if ad else [])
                                                                   for s in t.strips if s.action]:
            if action.name not in kept:
                action.use_fake_user = True
                kept.append(action.name)
    let_go(daz_rig)  # `attach` ties it again, to the new helpers
    collection = (old.users_collection[0] if old is not None and old.users_collection else
                  daz_rig.users_collection[0] if daz_rig.users_collection else context.scene.collection)
    hidden = rig.hide_get()
    if old is not None:
        data = old.data
        bpy.data.objects.remove(old)
        if data.users == 0:
            bpy.data.armatures.remove(data)
    meta = build_metarig(context, daz_rig, collection, version)
    meta.data.rigify_target_rig = rig
    if widgets is not None:
        meta.data.rigify_widgets_collection = widgets
    generate(context, meta)
    _place(rig, daz_rig, meta)
    stretch_off(rig)
    finger_twist(rig)
    rig["dbb_rigify_version"] = version
    knees_forward(context, daz_rig, rig)
    count = attach(context, daz_rig, rig)
    meta.hide_set(True)
    rig.hide_set(hidden)
    return {"rig": rig.name, "metarig": meta.name, "followed": count, "rigify_enabled": enabled, "kept_actions": kept}


# ---------------------------------------------------------------- the Daz bones' animation onto the controls (10.4)

MECHANISM = ("ORG-", "MCH-", "DEF-", HELPER_PREFIX, LOCAL_PREFIX, SWING_PREFIX)  # bone name prefixes that are not controls
SNAP_OPERATOR = re.compile(r"props = \S+\.operator\('(pose\.rigify_limb_ik2fk_(?!bake_)[^']+)'")
SNAP_PROPERTY = re.compile(r"props\.(\w+) = (.+)$")
SWITCH = "IK_FK"  # Rigify limbs: 0 IK, 1 FK
CONSTANT = 1e-6


def _control_of(rig, name):
    """(control, offset) for rig bone `name`: the control that moves it while the limbs are at FK, the bone's pose
    matrix being (about) the control's @ offset: a control it copies (limbs, head, neck), a control it hangs from
    (spine, palm), or a control that carries the mechanism bone it copies (fingers: Rigify's stretch chain, whose first
    bone takes its twist from the palm). None when no single control does."""
    pb = rig.pose.bones[name]

    def control(b):
        return b is not None and not b.name.startswith(MECHANISM)

    def offset(c, b):
        return c.bone.matrix_local.inverted() @ b.bone.matrix_local

    if control(pb):
        return pb, Matrix.Identity(4)
    for con in pb.constraints:
        if con.type == "COPY_TRANSFORMS" and con.target == rig and con.subtarget in rig.pose.bones \
                and con.mix_mode == "REPLACE" and con.owner_space == "WORLD" and con.target_space == "WORLD":
            sub = rig.pose.bones[con.subtarget]
            if control(sub):
                return sub, Matrix.Identity(4)
            if control(sub.parent):
                return sub.parent, offset(sub.parent, sub)
            for c2 in sub.constraints:
                if c2.type == "COPY_LOCATION" and c2.target == rig and control(rig.pose.bones.get(c2.subtarget)):
                    c = rig.pose.bones[c2.subtarget]
                    return c, offset(c, sub)
            return None
    if control(pb.parent) and not pb.constraints:
        return pb.parent, offset(pb.parent, pb)
    return None


def snap_buttons(rig):
    """Rigify's IK->FK snap buttons for `rig` (from the UI script it generated): [(operator idname, properties)], one per
    limb, properties as the button sets them (prop_bone, fk_bones, ik_bones, ctrl_bones, tail_bones, extra_ctrls)."""
    text = rig.get("rig_ui")
    found, current = [], None
    for line in (text.as_string().splitlines() if text else []):
        s = line.strip()
        m = SNAP_OPERATOR.match(s)
        if m:
            current = (m.group(1), {})
            found.append(current)
            continue
        m = SNAP_PROPERTY.match(s)
        if m and current is not None:
            current[1][m.group(1)] = ast.literal_eval(m.group(2))
            continue
        current = None
    out, seen = [], set()
    for op, props in found:
        key = (op, props.get("prop_bone"), props.get("fk_bones"))
        if key not in seen and props.get("fk_bones"):
            seen.add(key)
            out.append((op, props))
    return out


def _set_pose(rig, pb, m):
    """Give pose bone `pb` the transform that puts it at pose-space matrix `m` before its constraints."""
    pb.matrix_basis = rig.convert_space(pose_bone=pb, matrix=m, from_space="POSE", to_space="LOCAL")


def _align_ik(context, rig, props, rounds=12, tolerance=2e-6):
    """Line a limb's IK chain up with its FK chain at the joints, as Rigify's IK->FK snap button does (`props` are
    that button's, from `snap_buttons`) but to the tolerance here: on Daz poses Rigify's own snap leaves gaps of
    centimetres (the feet of a walking, turning figure by tens). Rigify's IK chains bend their middle joint as a hinge
    and Daz's elbows and knees also bend sideways and twist, so the chain matches at the joints (shoulder, elbow,
    wrist; hip, knee, ankle) and the hand, foot and toes match whole; the upper and lower limb bones' twist is
    Rigify's. The extra controls (heel roll, spin) go to rest, the main IK control and the tail controls (toes) go
    where their rest relation to the bones they move puts them, and then the chain's first control starts as the first
    FK bone; then, round by round until the middle joint and the chain's tip are within `tolerance` (rig units) of FK,
    the main IK control moves by what still lies between the chain's target and its FK bone, the first control turns
    about the line from the chain's root to its tip until the middle joint lies where FK has it, and the tail
    controls move by what lies between them and their FK bones; the round that came closest is kept. Returns the
    rounds taken and the distance left in the round kept."""
    pb = rig.pose.bones

    def bones(key):
        return [pb[n] for n in json.loads(props.get(key) or "[]") if n in pb]

    def basis_pose(control):
        return rig.convert_space(pose_bone=control, matrix=control.matrix_basis, from_space="LOCAL", to_space="POSE")

    def move(control, moved, goal):
        context.view_layer.update()
        _set_pose(rig, control, goal @ moved.matrix.inverted() @ basis_pose(control))

    def place(control, moved, goal):
        # by the rest relation of the control and the bone it moves: a target held back by Rigify's Limit Distance
        # (the control far from the limb, as when the figure moved a lot since the last frame) would mislead `move`
        context.view_layer.update()
        _set_pose(rig, control, goal @ (control.bone.matrix_local.inverted() @ moved.bone.matrix_local).inverted())

    fk, ik, ctrl, tails = bones("fk_bones"), bones("ik_bones"), bones("ctrl_bones"), bones("tail_bones")
    for b in bones("extra_ctrls"):
        b.matrix_basis = Matrix.Identity(4)
    context.view_layer.update()
    want = [b.matrix.copy() for b in fk]
    joint = fk[0].tail.copy()
    # the main control first: the first control hangs from Rigify's swing bone, which turns toward the chain's target,
    # and set before it the first control would start from wherever the controls' earlier keys left the target (plan
    # item 26.1: joints up to 9.8 cm off on random animation, and elsewhere when the same animation was converted again)
    place(ctrl[-1], ik[-1], want[len(ik) - 1])
    context.view_layer.update()
    _set_pose(rig, ctrl[0], want[0])
    for i, t in enumerate(tails):
        if len(ik) + i < len(want):
            place(t, t, want[len(ik) + i])
    keyed = ctrl + tails
    done, best, kept = 0, None, None
    for done in range(1, rounds + 1):
        move(ctrl[-1], ik[-1], want[len(ik) - 1])
        context.view_layer.update()
        root = ik[0].head.copy()
        axis = ik[1].tail - root
        if axis.length > 1e-9:
            axis.normalize()
            now, goal = ik[0].tail - root, joint - root
            now -= axis * now.dot(axis)
            goal -= axis * goal.dot(axis)
            if now.length > 1e-9 and goal.length > 1e-9:
                angle = now.angle(goal) * (1.0 if axis.dot(now.cross(goal)) >= 0.0 else -1.0)
                turn = Matrix.Translation(root) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-root)
                _set_pose(rig, ctrl[0], turn @ basis_pose(ctrl[0]))
        for i, t in enumerate(tails):
            if len(ik) + i < len(want):
                move(t, t, want[len(ik) + i])
        # the IK solver stops within its own tolerance of the target, and with the limb near straight that small miss
        # moves the middle joint by up to tens of micrometres, differently each round: keep the best round, and stop
        # once the middle joint and the chain's tip are within `tolerance` of where FK has them
        context.view_layer.update()
        left = max((ik[0].tail - joint).length, (ik[1].tail - fk[1].tail).length)
        if best is None or left < best:
            best, kept = left, [b.matrix_basis.copy() for b in keyed]
        if left < tolerance:
            break
    if kept is not None and best < left:
        for b, m in zip(keyed, kept):
            b.matrix_basis = m
        context.view_layer.update()
    return done, best


def _curves(id_data):
    bag = channelbag(id_data)
    return list(bag.fcurves) if bag else []


def all_curves(id_data):
    """The F-curves of `id_data`'s action and of the actions its NLA strips play, for its slots."""
    ad = getattr(id_data, "animation_data", None)
    used = [(ad.action, ad.action_slot)] if ad is not None else []
    used += [(s.action, s.action_slot) for t in (ad.nla_tracks if ad is not None else []) for s in t.strips]
    out, seen = [], set()
    for action, slot in used:
        if action is None or slot is None or (action, slot.handle) in seen:
            continue
        seen.add((action, slot.handle))
        bag = anim_utils.action_get_channelbag_for_slot(action, slot)
        out += list(bag.fcurves) if bag else []
    return out


def changes(id_data, first, last, but=()):
    """Whether keys that play on `id_data` change anything between the frames `first` and `last`: those of its action and of
    its NLA strips, without the muted ones and those of `but`, {(data path, array index)} of its own action's."""
    ad = getattr(id_data, "animation_data", None)
    if ad is None:
        return False
    played = [(ad.action, ad.action_slot, first, last, but)]
    played += [(s.action, s.action_slot, s.action_frame_start, s.action_frame_end, ())
               for t in (ad.nla_tracks if ad.use_nla else ()) if not t.mute
               for s in t.strips if not s.mute and s.frame_start <= last and s.frame_end >= first]
    for action, slot, start, end, left in played:
        bag = anim_utils.action_get_channelbag_for_slot(action, slot) if action is not None and slot is not None else None
        for fc in bag.fcurves if bag else ():
            if not fc.mute and (fc.data_path, fc.array_index) not in left:
                at = [fc.evaluate(f) for f in (start, end, *(k.co.x for k in fc.keyframe_points if start < k.co.x < end))]
                if max(at) - min(at) > 1e-6:
                    return True
    return False


def _bone_of(data_path):
    return data_path.split('"')[1] if data_path.startswith('pose.bones["') else None


def _rotation_path(pb):
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(pb.rotation_mode,
                                                                                         "rotation_euler")


def _key(pb, frame):
    for path in ("location", _rotation_path(pb), "scale"):
        pb.keyframe_insert(path, frame=frame, group=pb.name)


def _points(rig, m, length):
    """Head, tail and a point off the axis (one length along X: shows a twist) of a bone with pose matrix m, cm,
    world."""
    w = rig.matrix_world @ m
    return w.translation * 100.0, (w @ Vector((0.0, length, 0.0))) * 100.0, (w @ Vector((length, 0.0, 0.0))) * 100.0


def is_posed(daz_rig):
    """Whether bones of `daz_rig` that its Rigify rig moves, or bones above them, have a pose of their own (a turn, a
    move or a scale), which a new rig's controls do not have."""
    bones = {}
    for pb in followed_bones(daz_rig):
        while pb is not None and pb.name not in bones:
            bones[pb.name] = pb
            pb = pb.parent
    rest = Matrix.Identity(4)
    return any(abs(pb.matrix_basis[i][j] - rest[i][j]) > POSED for pb in bones.values() for i in range(4)
               for j in range(4))


def native_curves(daz_rig):
    """The F-curves of `daz_rig`'s own action that a Rigify rig takes the place of: every channel of a bone it moves,
    of a bone it only turns the rotation (`turned_only`), unless a formula reads that very channel (Genesis 8's
    metatarsals follow their toes, importer.read_channels_below)."""
    follow, turned = plan(daz_rig)[1], turned_only(daz_rig)
    ad = daz_rig.animation_data
    paths = [t.data_path for fc in (ad.drivers if ad and turned else ()) for v in fc.driver.variables
             if v.type == "SINGLE_PROP" for t in v.targets if t.id == daz_rig and t.data_path.endswith("]")]
    read = {(p.rsplit("[", 1)[0], int(p.rsplit("[", 1)[1][:-1])) for p in paths if p[-2].isdigit()}

    def replaced(fc):
        name = _bone_of(fc.data_path)
        return name in follow and (name not in turned or (
            "rotation" in fc.data_path.rsplit(".", 1)[-1] and (fc.data_path, fc.array_index) not in read))

    return [fc for fc in _curves(daz_rig) if replaced(fc)]


def has_animation(daz_rig):
    """Whether bones of `daz_rig` that its Rigify rig moves are being animated by keys of their own (`native_curves`)."""
    return any(not fc.mute for fc in native_curves(daz_rig))


def _asleep(daz_rig, native):
    """The curves among `native` (`native_curves`) that an earlier `transfer_animation` muted, not the user."""
    noted = daz_rig.get(MUTED)
    if noted is None:
        return []
    others = {tuple(x) for x in json.loads(noted)}
    return [fc for fc in native if fc.mute and (fc.data_path, fc.array_index) not in others]


def transfer_animation(context, daz_rig, frame_start=None, frame_end=None, mute_native=True):
    """Bake the animation of `daz_rig`'s own bones (its action, such as a Daz animation the importer brought in) onto
    the controls of its Rigify rig (`add_rigify`), one key per frame (a channel that never changes keeps one key):
    at every frame the FK controls take the pose that puts each followed Daz bone where its keys put it, the forearm
    twist controls what the hand's own twist leaves to the forearm, and the IK controls follow at the joints
    (`_align_ik`: Rigify's IK chains bend elbows and knees as hinges, so at IK the limbs' twist is Rigify's). The
    limbs' IK/FK switches are left at FK (user decision 2026-12-07), where the animation is the Daz one; switched
    by keys of their own, they are left to those. With mute_native the followed bones' F-curves on the Daz armature
    are muted afterwards (Rigify's constraints override them anyway); the other bones' keys (face, twist bones) keep
    working. Those an earlier transfer muted play again first: the animation is taken anew, with what was keyed since
    (another motion). The frame range defaults to the range of those F-curves. Returns a report: frames, controls keyed, the
    limbs aligned, the largest distance (cm) of a followed bone's head, tail or a point off its axis from its keyed
    place at FK, and of its head (its joint) at IK, the most rounds an IK alignment took, and the time taken."""
    import time

    t0 = time.monotonic()
    m = _Matcher(context, daz_rig)
    native = native_curves(daz_rig)
    if not native:
        raise RigifyError(f"{daz_rig.name} has no keys on the bones the Rigify rig moves")
    was_muted = [fc.mute for fc in native]
    for fc in _asleep(daz_rig, native) or (native if all(was_muted) else ()):
        fc.mute = False
    done = False
    if frame_start is None or frame_end is None:
        lo = min(fc.range()[0] for fc in native)
        hi = max(fc.range()[1] for fc in native)
        frame_start = int(round(lo)) if frame_start is None else frame_start
        frame_end = int(round(hi)) if frame_end is None else frame_end
    frames = list(range(int(frame_start), int(frame_end) + 1))
    rig, scene = m.rig, context.scene
    frame_was = (scene.frame_current, scene.frame_subframe)
    switch_curves = [fc for fc in _curves(rig) if fc.data_path.endswith(f'["{SWITCH}"]') and not fc.mute]
    report = m.report(frames)
    try:
        m.begin()
        for fc in switch_curves:
            fc.mute = True
        # 1. where the Daz bones' own keys put them, in the rig's space
        wanted = {}
        with m.own_pose():
            for f in frames:
                scene.frame_set(f)
                wanted[f] = m.wanted()
        # 2. frame by frame: FK controls, forearm twist controls, then the IK controls at the joints
        for f in frames:
            scene.frame_set(f)
            # align before keying anything at this frame: a new key makes the next update evaluate the controls' keys
            # again, which would put the aligned IK controls back where their earlier keys have them
            m.place(wanted[f], report, f)
            for pb in m.controls + m.ik_controls:
                _key(pb, f)
            for swing, (twist, _) in m.halves.items():
                if any(w[twist, "side"] for w in wanted.values()):
                    swing.keyframe_insert(f'["{SIDE}"]', frame=f, group=swing.name)
            m.ik_error(wanted[f], report, f)
        # 3. a channel that never changes keeps one key; keys are linear, as the importer writes them
        keyed = {pb.name for pb in m.controls + m.ik_controls + list(m.halves)}
        report["keys"] = 0
        for fc in _curves(rig):
            if _bone_of(fc.data_path) not in keyed:
                continue
            pts = [kp for kp in fc.keyframe_points if frames[0] <= kp.co[0] <= frames[-1]]
            values = [kp.co[1] for kp in pts]
            if len(pts) > 1 and max(values) - min(values) <= CONSTANT:
                for kp in reversed(pts[1:]):
                    fc.keyframe_points.remove(kp, fast=True)
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.mute = False  # keying a muted curve leaves it muted
            fc.update()
            report["keys"] += len(fc.keyframe_points)
        if mute_native:
            daz_rig[MUTED] = json.dumps([[fc.data_path, fc.array_index] for fc in native if fc.mute])
            for fc in native:
                fc.mute = True
        else:
            daz_rig.pop(MUTED, None)
        done = True
        report["muted_native_curves"] = len(native) if mute_native else 0
        m.switch_was = {pb.name: 1.0 for pb in m.switches}  # done: the limbs stay at FK
        report["switches_at_fk"] = sorted(m.switch_was)
    finally:
        m.end()
        for fc in switch_curves:
            fc.mute = False
        for fc, muted in zip(native, was_muted) if not done else ():
            fc.mute = muted
        scene.frame_set(frame_was[0], subframe=frame_was[1])
    report["seconds"] = time.monotonic() - t0
    return report


def match_pose(context, daz_rig):
    """Put the controls of `daz_rig`'s Rigify rig where the Daz bones' own pose (their channels, as a pose update or
    the importer sets them; Rigify's constraints override them) puts the bones they move, as `transfer_animation` does
    at one frame, without keys: the FK controls, the forearm twist controls, the IK controls at the joints; the limbs
    are left at FK (plan item 14.2). Returns a report like `transfer_animation`'s for one frame."""
    import time

    t0 = time.monotonic()
    m = _Matcher(context, daz_rig)
    frame = context.scene.frame_current
    report = m.report([frame])
    try:
        m.begin()
        with m.own_pose():
            context.view_layer.update()
            targets = m.wanted()
        m.place(targets, report, frame)
        m.ik_error(targets, report, frame)
        m.switch_was = {pb.name: 1.0 for pb in m.switches}
        report["switches_at_fk"] = sorted(m.switch_was)
    finally:
        m.end()
    report["seconds"] = time.monotonic() - t0
    return report


class _Matcher:
    """What moves each Daz bone a Rigify rig follows (`transfer_animation`, `match_pose`): its control, the forearm
    twist controls, the limbs' IK/FK switches and IK snap buttons."""

    def __init__(self, context, daz_rig):

        rig = control_rig(daz_rig)
        if rig is None:
            raise RigifyError("the armature has no Rigify control rig (Object > Add Rigify Control Rig (Daz))")
        if rig.name not in context.view_layer.objects:
            raise RigifyError(f"{rig.name} is not in this view layer")
        self.context, self.daz_rig, self.rig = context, daz_rig, rig
        _, self.follow = plan(daz_rig)
        # of a limb bone cut in two the control stands for the Twist bone, which has the whole turn; its Bend bone's
        # part is worked out from that (`_share_turn`)
        halves, self.turned = twist_of(older(daz_rig)), turned_only(daz_rig)
        self.halves = {rig.pose.bones[SWING_PREFIX + t]: (t, b) for t, b in halves.items() if SWING_PREFIX + t in rig.pose.bones}
        names = [n for n in self.follow if n in daz_rig.pose.bones and HELPER_PREFIX + n in rig.pose.bones
                 and n not in halves.values()]
        # what moves each followed bone's helper: (depth, name, target rig bone, helper, rest offset, control,
        # control offset)
        entries, unmapped, used = [], [], {}
        bones = daz_rig.data.bones
        for name in names:
            target = rig.pose.bones[self.follow[name]]
            helper = rig.pose.bones[HELPER_PREFIX + name]
            found = _control_of(rig, target.name)
            if found is None:
                unmapped.append(target.name)
                continue
            depth, b = 0, bones[name].parent
            while b is not None:
                depth += b.name in self.follow
                b = b.parent
            rest = target.bone.matrix_local.inverted() @ helper.bone.matrix_local
            entries.append((depth, name, target, helper, rest, found[0], found[1]))
            used.setdefault(found[0].name, []).append(name)
        shared = {c: n for c, n in used.items() if len(n) > 1}
        if unmapped or shared:
            unmapped += [f"{c} ({'/'.join(n)})" for c, n in shared.items()]
            raise RigifyError(f"no single control moves {some(unmapped)}")
        self.entries = entries
        self.levels = [[e for e in entries if e[0] == d] for d in sorted({e[0] for e in entries})]
        # forearms with a twist control: the FK forearm takes the Daz forearm's pose and the twist control what the
        # wrist's twist adds to it (the hand's own twist in Daz), so the forearm shows as in Daz with the limbs at FK
        # or at IK
        self.twisted = {e[1]: rig.pose.bones[TWIST + s] for e in entries for p, s in SIDES
                        if e[1] in (p + "forearm", p[0] + OLDER_TWIST["forearm"]) and TWIST + s in rig.pose.bones}
        # a forearm cut in two: the FK forearm takes the Bend bone's part, an elbow's hinge as at IK, and the twist
        # control the whole of the Twist bone's, so that the forearm shows as in Daz at IK as well
        self.hinged = {n: halves[n] for n in self.twisted if n in halves}
        self.about_rigify_axis = {e[1]: (c := e[3].constraints.get(TWIST_CONSTRAINT)) is not None and
                                  c.owner_space == "CUSTOM" for e in entries if e[1] in self.twisted}
        self.controls = [e[5] for e in entries] + list(self.twisted.values())
        self.switches = [pb for pb in rig.pose.bones if SWITCH in pb]
        self.buttons = snap_buttons(rig)
        self.ik_controls = list({b: rig.pose.bones[b] for _, p in self.buttons
                                 for k in ("ctrl_bones", "tail_bones", "extra_ctrls")
                                 for b in json.loads(p.get(k) or "[]") if b in rig.pose.bones}.values())
        self.switch_was = {pb.name: pb[SWITCH] for pb in self.switches}
        # the Rigify and slider constraints of the Daz bones and their limits, off while their own pose is read: Rigify's
        # pose takes the place of it, and the sliders' parts and the limits come after it as they come after the keys
        self.daz_cons = [c for pb in daz_rig.pose.bones for c in pb.constraints
                         if c.name.startswith((CONSTRAINT, importer.SLIDER_CONSTRAINT, importer.LIMITS_CONSTRAINT))
                         and not c.mute]
        # meshes the armature deforms need no evaluating while matching
        self.meshes = [o for o in context.view_layer.objects if o.type == "MESH" and not o.hide_viewport and any(
            md.type == "ARMATURE" and md.object is daz_rig for md in o.modifiers)]

    def report(self, frames):
        return {"rig": self.rig.name, "first": frames[0], "last": frames[-1], "frames": len(frames),
                "controls": len(self.controls), "limbs": [p.get("prop_bone") for _, p in self.buttons],
                "fk_error_cm": 0.0, "fk_error_where": None, "ik_joint_error_cm": 0.0, "ik_joint_error_where": None,
                "ik_rounds": 0}

    def begin(self):
        importer.activate(self.context, self.rig, "POSE")
        for o in self.meshes:
            o.hide_viewport = True

    def end(self):
        self.switch(self.switch_was)
        for o in self.meshes:
            o.hide_viewport = False

    def switch(self, value):
        for pb in self.switches:
            pb[SWITCH] = value if isinstance(value, float) else value[pb.name]
        # a custom property set from Python tags nothing: the drivers that read it would keep their old value
        self.rig.update_tag()

    @contextlib.contextmanager
    def own_pose(self):
        """The Daz bones' Rigify and slider constraints and limits muted: what `wanted` reads is their own pose."""
        for c in self.daz_cons:
            c.mute = True
        try:
            yield
        finally:
            for c in self.daz_cons:
                c.mute = False

    def wanted(self):
        """Followed bone -> where the Daz bone's pose (evaluated inside `own_pose`) puts it, in the rig's space; for a
        `hinged` forearm also (bone, "hinge"), its frame turned as its Bend bone is."""
        to_rig = self.rig.matrix_world.inverted() @ self.daz_rig.matrix_world
        pbs = self.daz_rig.pose.bones
        out = {e[1]: to_rig @ pbs[e[1]].matrix for e in self.entries}
        for swing, (twist, bend) in self.halves.items():
            out[twist, "side"] = _side(self.daz_rig, twist, bend)
        for twist, bend in self.hinged.items():
            out[twist, "hinge"] = to_rig @ pbs[bend].matrix @ pbs[bend].bone.matrix_local.inverted() \
                @ pbs[twist].bone.matrix_local
        return out

    def _error(self, targets, report, where_key, value_key, frame, joints=False):
        self.context.view_layer.update()
        for e in self.entries:
            length = e[3].bone.length
            want = _points(self.rig, targets[e[1]], length)[:1 if joints else 3]
            got = _points(self.rig, e[3].matrix, length)[:1 if joints else 3]
            d = max((p - q).length for p, q in zip(want, got))
            if d > report[value_key]:
                report[value_key], report[where_key] = d, f"{e[1]}@{frame}"

    def place(self, targets, report, frame):
        """The FK controls, the forearm twist controls and then the IK controls at the joints, for `targets`
        (`wanted`), the limbs at FK."""
        context = self.context
        for swing, (twist, _) in self.halves.items():
            swing[SIDE] = targets[twist, "side"]
        self.switch(1.0)
        for _ in range(2):
            for level in self.levels:
                context.view_layer.update()
                for _, name, target, helper, rest, control, offset in level:
                    # what the helper's own constraints add, as they stand (none on a twisted forearm: its twist
                    # control takes that up below)
                    extra = Matrix.Identity(4) if name in self.twisted else \
                        (target.matrix @ rest).inverted() @ helper.matrix
                    goal = targets.get((name, "hinge"), targets[name])
                    control.matrix = goal @ extra.inverted() @ rest.inverted() @ offset.inverted()
                    if name in self.turned:  # the Daz bone keeps its own place and size
                        control.location, control.scale = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
        for _ in range(2):
            context.view_layer.update()
            for e in self.entries:
                if e[1] in self.twisted:
                    # the helper's twist beyond the Daz forearm's (the wrist's and the control's): take it back. It
                    # turns about the Rigify forearm's axis (`attach`), or the helper's own on a rig made before 0.4.0
                    turn = targets[e[1]].inverted() @ e[3].matrix
                    if self.about_rigify_axis.get(e[1]):
                        turn = e[4] @ turn @ e[4].inverted()
                    self.twisted[e[1]].rotation_euler.y -= turn.to_euler("YXZ").y
        if self.turned:  # what counts of a bone that is only turned is its turn: where the limb has it, turned as wanted
            context.view_layer.update()
            for e in self.entries:
                if e[1] in self.turned:
                    loc, _, scale = e[3].matrix.decompose()
                    targets[e[1]] = Matrix.LocRotScale(loc, targets[e[1]].to_quaternion(), scale)
        self._error(targets, report, "fk_error_where", "fk_error_cm", frame)
        for op, props in self.buttons:
            context.view_layer.update()
            prop_bone = self.rig.pose.bones.get(props.get("prop_bone", ""))
            if prop_bone is not None and prop_bone.get("pole_vector"):
                # the chain turns toward its pole: Rigify's own snap places the pole
                getattr(bpy.ops.pose, op.split(".", 1)[1])(**props)
            else:
                done, _ = _align_ik(context, self.rig, props)
                report["ik_rounds"] = max(report["ik_rounds"], done)

    def ik_error(self, targets, report, frame):
        """How far the joints are from `targets` with the limbs at IK (the switches are left there)."""
        if self.buttons:
            self.switch(0.0)
            self._error(targets, report, "ik_joint_error_where", "ik_joint_error_cm", frame, joints=True)
