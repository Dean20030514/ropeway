# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Measurements shared by the Blender test scripts: what Blender evaluates, in Daz space (cm, Y up)."""

import array
import math
import os
import random

import bpy
from mathutils import Euler, Matrix, Vector

from dbb_format import axes


def to_daz(world_co):
    return axes.point_to_daz(tuple(world_co))


def max_error(a, b):
    return max(max(abs(x - y) for x, y in zip(p, q)) for p, q in zip(a, b)) if a else 0.0


def chunk(flat):
    """[x, y, z, x, y, z, ...] -> [[x, y, z], ...] (Daz's flat vertex lists in truth files)."""
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def files_under(folder):
    """Every file below `folder`, full paths, sorted."""
    return sorted(os.path.join(d, f) for d, _, names in os.walk(folder) for f in names)


def folder_size(path):
    return sum(os.path.getsize(p) for p in files_under(path))


def blend_size(path):
    """Bytes of the current file saved as a copy to `path` (removed again)."""
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    size = os.path.getsize(path)
    os.remove(path)
    return size


def write_f32(path, point_lists):
    """Every point of the lists in `point_lists`, in order, as float32 x, y, z (the .f32 files Daz's checks read);
    returns the array written."""
    verts = array.array("f")
    for points in point_lists:
        for p in points:
            verts.extend(p)
    with open(path, "wb") as f:
        verts.tofile(f)
    return verts


def inside_share(tree, points, poke_cm):
    """(share, count) of `points` more than `poke_cm` inside the body `tree` (a BVHTree): behind the nearest face."""
    count = 0
    for p in points:
        loc, normal, _, dist = tree.find_nearest(Vector(p))
        if loc is not None and dist > poke_cm and (Vector(p) - loc).dot(normal) < 0:
            count += 1
    return count / len(points), count


def displacement(a, b):
    """Largest distance between matching points of `a` and `b` (max_error takes the largest coordinate instead)."""
    return max(((x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2 + (x[2] - y[2]) ** 2) ** 0.5 for x, y in zip(a, b))


def curves_of(id_data):
    """The F-curves of the action slot `id_data` uses (none without animation)."""
    ad = id_data.animation_data if id_data else None
    if ad is None or ad.action is None:
        return []
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def evaluated_vertices(obj, without_subdivision=True):
    """World-space vertex positions of the evaluated mesh (shape keys, armature), in Daz cm."""
    saved = []
    if without_subdivision:
        for m in obj.modifiers:
            if m.type == "SUBSURF" and m.show_viewport:
                m.show_viewport = False
                saved.append(m)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world
        out = [to_daz(mw @ v.co) for v in me.vertices]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True
    return out


def posed_bone_points(arm_obj, name, daz_end):
    """(head, tail, end) of a posed bone in Daz cm; `end` is the Daz end point carried by the bone's transform."""
    pb = arm_obj.pose.bones[name]
    mw = arm_obj.matrix_world
    rest_inv = pb.bone.matrix_local.inverted()
    end_rest = Vector(axes.point_to_blender(daz_end))
    end = mw @ (pb.matrix @ (rest_inv @ end_rest))
    return to_daz(mw @ pb.head), to_daz(mw @ pb.tail), to_daz(end)


RIGIFY_MECHANISM = ("ORG-", "MCH-", "DEF-", "DBB-", "DBL-", "DBS-", "VIS_")  # bone name prefixes that are not controls


def random_rigify_pose(rig, seed, amplitude):
    """Every control of the Rigify rig `rig` turned at random by up to `amplitude` degrees, the IK targets moved by up
    to 5 cm, each limb at IK or FK at random."""
    rng = random.Random(seed)
    for pb in rig.pose.bones:
        if pb.name.startswith(RIGIFY_MECHANISM):
            continue
        rot = Euler([math.radians(rng.uniform(-amplitude, amplitude)) for _ in range(3)]).to_quaternion()
        loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
        pb.matrix_basis = Matrix.LocRotScale(loc, rot, None)
    for pb in rig.pose.bones:
        if "IK_FK" in pb:
            pb["IK_FK"] = float(rng.random() < 0.5)
    bpy.context.view_layer.update()


# Ropeway's Rigify rig on a Daz armature (rigify_rig, passed in as `rr`: the extension's module): plan items 10.4, 21.2b
# and 26.1. The limbs by their Daz bones (upper, lower, end); a limb its Daz bones bend less than STRAIGHT_DEG is held
# straight, where Blender's IK solver stops short; 26.1's limits on the joints at IK (platform-facts.md "Rigify and Daz
# animation")
RIGIFY_LIMBS = {"l_arm": ("l_upperarm", "l_forearm", "l_hand"), "r_arm": ("r_upperarm", "r_forearm", "r_hand"),
                "l_leg": ("l_thigh", "l_shin", "l_foot"), "r_leg": ("r_thigh", "r_shin", "r_foot")}
STRAIGHT_DEG = 0.5
IK_BENT_TOL_CM = 1e-2
IK_STRAIGHT_TOL_CM = 0.2


def armature_op(arm, name):
    """An operator of the Daz armature `arm` as the panel's button runs it: the armature active, no context override
    (Rigify's metarig operator would take the overridden object for the one it adds)."""
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = arm
    return getattr(bpy.ops.object, name)()


def key_random_rigify(rig, rr, first_seed, frames, amplitude):
    """Key the Rigify rig `rig` at random at each of `frames` (random_rigify_pose, seed first_seed + frame): every bone
    but rr.MECHANISM's (VIS_ bones included), and the IK/FK switches."""
    for k in frames:
        random_rigify_pose(rig, first_seed + k, amplitude)
        for pb in rig.pose.bones:
            if pb.name.startswith(rr.MECHANISM):
                continue
            rr._key(pb, k)
            if rr.SWITCH in pb:
                pb.keyframe_insert(f'["{rr.SWITCH}"]', frame=k)


def switch_all(rig, rr, value):
    """Every limb of the Rigify rig `rig` at `value` (1 FK, 0 IK)."""
    for pb in rig.pose.bones:
        if rr.SWITCH in pb:
            pb[rr.SWITCH] = value
    rig.update_tag()  # a custom property set from Python tags nothing (platform-facts.md, Rigify)


class OwnPose:
    """A context manager: inside it the Daz armature `arm` shows its bones' own keys (Ropeway's Rigify constraints muted,
    the curves the conversion muted playing: transfer_animation's mute_native). `muted` lists those curves; `items` the
    constraints and curves it toggles. Collected once, so it can be entered again."""

    def __init__(self, arm, rr):
        bag = rr.channelbag(arm)
        self.muted = [fc for fc in (bag.fcurves if bag else []) if fc.mute]
        self.items = [c for pb in arm.pose.bones for c in pb.constraints if c.name == rr.CONSTRAINT] + self.muted

    def _toggle(self):
        for x in self.items:
            x.mute = not x.mute

    def __enter__(self):
        self._toggle()
        return self

    def __exit__(self, *_):
        self._toggle()


def deform_matrices(arm):
    """Daz bone -> the matrix it moves its vertices by (world), now."""
    return {pb.name: arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() for pb in arm.pose.bones
            if pb.bone.use_deform}


def deform_error(arm, a, b, joints=None):
    """Largest distance (cm, bone) between where two deform_matrices records put each bone's head, tail and a point
    one length along its X axis (10.4's FK measure, rigify_rig._points); with `joints` (bone names) only those bones'
    heads."""
    worst = (0.0, None)
    for name, m in a.items():
        if joints is not None and name not in joints:
            continue
        bone = arm.data.bones[name]
        pts = ((0, 0, 0),) if joints is not None else ((0, 0, 0), (0, bone.length, 0), (bone.length, 0, 0))
        for p in (bone.matrix_local @ Vector(v) for v in pts):
            d = ((m @ p) - (b[name] @ p)).length * 100.0
            if d > worst[0]:
                worst = (d, name)
    return worst


def converted_error(arm, rr, scene, frames, joints=None):
    """10.4's measure: at each of `frames` the Daz bones as the Rigify rig moves them against their own keys (OwnPose),
    by deform_error (with `joints`, only those heads). (worst cm, "bone@frame")."""
    own = OwnPose(arm, rr)
    worst = (0.0, None)
    for k in frames:
        scene.frame_set(k)
        driven = deform_matrices(arm)
        with own:
            scene.frame_set(k)
            mine = deform_matrices(arm)
        scene.frame_set(k)
        e = deform_error(arm, mine, driven, joints)
        if e[0] > worst[0]:
            worst = (e[0], f"{e[1]}@{k}")
    return worst


def frames_state(arm, mesh, scene, frames):
    """Frame -> (deform_matrices of `arm`, evaluated vertices of `mesh`)."""
    out = {}
    for k in frames:
        scene.frame_set(k)
        out[k] = (deform_matrices(arm), evaluated_vertices(mesh))
    return out


def kept_error(arm, before, after):
    """Between two frames_state records: {"bones": (worst cm, "bone@frame") by deform_error, "vertices": cm}."""
    kept: dict = {"bones": (0.0, None), "vertices": 0.0}
    for k in before:
        e = deform_error(arm, before[k][0], after[k][0])
        if e[0] > kept["bones"][0]:
            kept["bones"] = (e[0], f"{e[1]}@{k}")
        kept["vertices"] = max(kept["vertices"], max_error(before[k][1], after[k][1]))
    return kept


def rigify_limb_of(arm):
    """Daz bone -> its limb (RIGIFY_LIMBS), from the hand or foot down too."""
    out = {}
    for limb, (upper, lower, end) in RIGIFY_LIMBS.items():
        for name in (upper, lower, end) + tuple(c.name for c in arm.data.bones[end].children_recursive):
            out[name] = limb
    return out


def ik_joints_by_bend(arm, rig, rr, scene, frames):
    """With every limb at IK, per frame (str): each limb's [bend in degrees of the Daz bones' own pose (3 places),
    worst head in cm, bone] and "other": [None, cm, bone] for the other bones the rig moves; and per frame (int) where
    the rig puts those bones' heads. The limbs are left at FK, the scene at the first frame."""
    followed = {pb.name for pb in rr.followed_bones(arm)}
    limb_of = rigify_limb_of(arm)
    own = OwnPose(arm, rr)
    switch_all(rig, rr, 0.0)
    rows, heads = {}, {}
    for k in frames:
        scene.frame_set(k)
        driven = heads[k] = {n: arm.matrix_world @ arm.pose.bones[n].head for n in followed}
        with own:
            scene.frame_set(k)
            pbs = arm.pose.bones
            mine = {n: arm.matrix_world @ pbs[n].head for n in followed}
            bends = {limb: math.degrees((pbs[lo].head - pbs[up].head).angle(pbs[end].head - pbs[lo].head))
                     for limb, (up, lo, end) in RIGIFY_LIMBS.items()}
        row = {limb: [round(bends[limb], 3), 0.0, None] for limb in RIGIFY_LIMBS}
        row["other"] = [None, 0.0, None]
        for n in followed:
            e = (driven[n] - mine[n]).length * 100.0
            cell = row[limb_of.get(n, "other")]
            if e > cell[1]:
                cell[1], cell[2] = e, n
        rows[str(k)] = row
    switch_all(rig, rr, 1.0)
    scene.frame_set(frames[0])
    return rows, heads


def judged_by_bend(rows):
    """From ik_joints_by_bend's rows: {"bent": (worst cm, "bone@frame") of the limbs bent STRAIGHT_DEG or more and of
    the other bones, "straight": the same of the straighter limbs}."""
    out: dict = {"bent": (0.0, None), "straight": (0.0, None)}
    for k, row in rows.items():
        for limb, (bend, err, bone) in row.items():
            key = "straight" if limb != "other" and bend < STRAIGHT_DEG else "bent"
            out[key] = max(out[key], (err, f"{bone}@{k}"), key=lambda t: t[0])
    return out


def put_shape_pose(importer, arm, props, bones, shape, user):
    """The synthetic shape figure's armature `arm` dialled to `shape` (slider id -> value; `props` slider id -> its
    property) and posed as `user` (synth.SHAPE_USER's form; `bones` bone name -> its Daz bone record)."""
    for cid, v in shape.items():
        arm[props[cid]] = v
    for name, rot in user["rotation"].items():
        euler = [0.0, 0.0, 0.0]
        for k, a in enumerate("xyz"):
            idx, sign = importer.channel_map(bones[name])[a]
            euler[idx] = sign * math.radians(rot[k])
        arm.pose.bones[name].rotation_euler = euler
    tmap = importer.translation_map(bones["hip"])
    arm.pose.bones["hip"].location = [sum(tmap[i][k] * user["hip"][k] for k in range(3)) for i in range(3)]
    arm.update_tag()
    bpy.context.view_layer.update()


def pose_matrices(arm_obj, names):
    """Bone -> armature-space pose matrix (rows) of the bones `names`."""
    return {n: [list(row) for row in arm_obj.pose.bones[n].matrix] for n in names}


def set_pose_matrices(arm_obj, matrices):
    """Give the bones of `arm_obj` the pose matrices `matrices` (from pose_matrices; parents before children).
    Returns the largest distance (m) left between a bone's head and where `matrices` put it."""
    for name, rows in matrices.items():
        arm_obj.pose.bones[name].matrix = Matrix(rows)
        bpy.context.view_layer.update()  # the next bone's parent must be in place
    return max(max_error([list(arm_obj.pose.bones[n].matrix.translation)], [[r[3] for r in rows[:3]]])
               for n, rows in matrices.items())


def rest_tail_daz(importer, bone):
    """The rest position (Daz space, cm) of the Blender bone's tail (importer.bone_frame)."""
    return axes.point_to_daz(importer.bone_frame(bone)[1])


def bone_error(arm_obj, skeleton, world, importer=None):
    """Largest distance (cm) of a posed bone's head and Daz end point (and, given the importer, its tail) from where
    the world matrices `world` (bone -> rest to posed, Daz space) put the Daz centre, end and the rest tail."""
    worst = 0.0
    for b in skeleton:
        head, tail, end = posed_bone_points(arm_obj, b["name"], b["end"])
        got, want = [head, end], [b["center"], b["end"]]
        if importer is not None:
            got.append(tail)
            want.append(rest_tail_daz(importer, b))
        worst = max(worst, max_error(got, [axes.transform_point(world[b["name"]], p) for p in want]))
    return worst


def daz_skinned(fig, world, morph_value):
    """What Daz shows (cm): the rest shape with each morph m at morph_value(m), moved by linear blend skinning with the
    world matrices `world` (bone -> rest to posed, Daz space). Returns (morphed rest vertices, posed vertices)."""
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    for m in fig["morphs"]:
        v = morph_value(m)
        for i, dx, dy, dz in m["deltas"]:
            verts[i][0] += v * dx
            verts[i][1] += v * dy
            verts[i][2] += v * dz
    out = [[0.0, 0.0, 0.0] for _ in verts]
    for bone, entries in fig["skin"]["weights"].items():
        for i, w in entries:
            q = axes.transform_point(world[bone], verts[i])
            for k in range(3):
                out[i][k] += w * q[k]
    return verts, out
