# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Motion files onto Genesis figures (plan item 27): a Mixamo (FBX or BVH) or other BVH animation keyed on an imported
Genesis 9, 8 or 3 figure's own bones, ready for "Blender to Daz" (plan item 10.2) or Ropeway's Rigify rig (10.4).

The file goes through Blender's own importer (`import_anim.bvh`, `wm.fbx_import`) into a "motion" armature; its bones
are matched by name (dbb_format.retarget; what the tables do not know is listed, and can be set by hand in the motion
armature's `dbb_motion_bones`). Then, frame by frame, with the calibration of Diffeomorphic's retarget_bvh computed
directly (Ferry 27, the way changed by history.md "已答复" 44):
  - the facing turn Q: the motion's up (its hip to its head) and left (its right thigh to its left one) onto the
    figure's, in the two armatures' own spaces and snapped to the nearest quarter turns (a Z-up BVH such as Blender's
    own exporter writes fits as a Y-up one does; a slightly different posture tilts nothing);
  - the reference pose: the figure's upper arms and thighs turned, without twist, onto the motion's rest directions
    (from their joint to the next joint, retarget.CALIBRATED), their children with them, the rest at the figure's rest;
  - each figure bone turns in the world as its motion bone turns from its rest:
        figure world rotation(f) = Q * motion world rotation(f) * motion rest rotation^-1 * Q^-1 * reference rotation
    and becomes the bone's own rotation through its parents (keys in its rotation mode);
  - the hip moves as the motion's hip moves from its rest, scaled by the ratio of the hip heights (above the lowest foot
    or toe joint); "in place" keeps only its up and down;
  - Genesis 8 and 3: the Bend bones' turn about the limb moves to their Twist bones (retarget.TWISTS): the Euler angle
    about Y, which Ropeway's rotation modes apply first, as Diffeomorphic's FixGenesis38 moves that F-curve. Genesis 9's
    twist bones follow their limb through Daz's formulas (drivers): a channel a driver sets is never keyed, a bone
    whose every rotation channel drivers set is never matched.
Daz's formulas change the pose after the keys: drivers on bone channels (Genesis 8's metatarsals follow the toes they
carry) and the slider parts' constraints (Genesis 9's eyes are turned 3 degrees by a constant). Where they act on a
keyed bone or above it, the keys are settled frame by frame: the pose is set, evaluated with only those constraints on,
and the channels corrected by what the evaluated bones lack, until they turn as the formula asks (`_settle`). Daz's
limits (Ropeway's Limit Rotation), a Rigify rig and other constraints act on the keys afterwards, as on any keys. Keys
are linear, one per frame, replacing those in the range; the figure's other keys stay. A figure with Ropeway's Rigify rig
then gets the keys onto its controls (rigify_rig.transfer_animation).
"""

import itertools
import math
import os
import time

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

from . import capture, importer, rigify_rig
from .dbb_format import retarget as RT

KIND = "dbb_motion_kind"  # on a motion armature: the table its names follow (retarget.SOURCES), "" for none
FIGURE = "dbb_motion_figure"  # on a motion armature: the figure armature its bones were matched to
RATE = "dbb_motion_rate"  # on a motion armature: its frames per scene frame (an FBX keyed at its own frame rate)
FILE = "dbb_motion_file"  # on a motion armature: the file it came from
SNAP_DEG = 25.0  # a facing turn this close to quarter turns is snapped to them
FORMULAS = "DBB Slider"  # importer.SLIDER_CONSTRAINT: the constraints that add what Daz's formulas add
SETTLE_RAD = 1e-6  # a settled channel's residual (radians; Blender's pose matrices are 32-bit: about 1e-7 is left)
SETTLE_WARN = 1e-5  # a frame left further off is reported
SETTLE_STEPS = 12  # evaluations per frame at most


class MotionError(Exception):
    pass


class DBB_MotionBone(bpy.types.PropertyGroup):
    source: bpy.props.StringProperty(name="Motion Bone")  # type: ignore[valid-type]
    target: bpy.props.StringProperty(  # type: ignore[valid-type]
        name="Figure Bone", description="The figure's bone this motion bone moves (empty: none)")


def angle_deg(q):
    """A unit quaternion's turn in degrees, exact near 0 (Quaternion.angle loses the last 0.04 degrees)."""
    return math.degrees(2.0 * math.atan2(math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z), abs(q.w)))


def figure_of(obj):
    """The Daz figure armature `obj` stands for (importer.daz_rig), or None when it is not one."""
    return importer.daz_rig(obj, lambda o: "dbb_id" in o)


def motion_of(obj):
    """The motion armature `obj` is (one load_motion made), or None."""
    return obj if obj is not None and obj.type == "ARMATURE" and FILE in obj else None


def driven_channels(rig):
    """{bone of `rig`: its rotation channels (rotation_euler indices) that drivers set}: Daz's formulas, such as
    Genesis 9's twist bones about their limb. A driver on a quaternion or axis-angle rotation counts as all three."""
    ad = rig.animation_data
    out = {}
    for fc in (ad.drivers if ad else ()):
        p = fc.data_path
        if p.startswith('pose.bones["') and ".rotation_" in p:
            out.setdefault(p.split('"')[1], set()).update(
                {fc.array_index} if p.endswith(".rotation_euler") else {0, 1, 2})
    return out


def driven_bones(rig):
    """Bones of `rig` whose every rotation channel drivers set (Genesis 9's metatarsals): never matched or keyed."""
    return {n for n, idx in driven_channels(rig).items() if idx >= {0, 1, 2}}


# ------------------------------------------------------------------ loading and matching

def load_motion(context, path):
    """Import the motion file at `path` (.bvh or .fbx) with Blender's importer; returns (its armature, warnings). The
    scene's frame rate stays as it was (an FBX import sets the file's): the armature's RATE says how its keys map."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".bvh", ".fbx"):
        raise MotionError(f"{os.path.basename(path)}: not a .bvh or .fbx file")
    scene = context.scene
    fps_was = (scene.render.fps, scene.render.fps_base)
    before = set(bpy.data.objects)
    warnings = []
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    if ext == ".bvh":
        # file frame 1 at the scene's start, a key per file frame (the scene's frame rate set to the file's, then put
        # back: RATE), centimetres; the importer's own axes (the file's Y up): the facing turn fits other axes
        bpy.ops.import_anim.bvh(filepath=path, global_scale=0.01, frame_start=scene.frame_start, use_fps_scale=False,
                                update_scene_fps=True, update_scene_duration=False, rotate_mode="NATIVE")
    else:
        bpy.ops.wm.fbx_import(filepath=path, use_anim=True)
    rate = 1.0
    if (scene.render.fps, scene.render.fps_base) != fps_was:
        file_fps = scene.render.fps / scene.render.fps_base
        scene.render.fps, scene.render.fps_base = fps_was
        rate = file_fps / (scene.render.fps / scene.render.fps_base)
        if abs(rate - 1.0) < 1e-4:  # a frame time written to few places (Blender's exporter: 1/30 s as 0.033333)
            rate = 1.0
    made = [o for o in bpy.data.objects if o not in before]
    arms = sorted((o for o in made if o.type == "ARMATURE"), key=lambda o: -len(o.data.bones))
    if not arms:
        raise MotionError(f"{os.path.basename(path)} has no skeleton")
    motion = arms[0]
    if motion.animation_data is None or motion.animation_data.action is None:
        warnings.append(f"{os.path.basename(path)} has no animation on its skeleton")
    if ext == ".fbx" and not any(o.type == "MESH" for o in made):
        warnings.append(f"{os.path.basename(path)} has no skinned mesh: its rest pose is the file's first pose, not "
                        f"its T pose (a Mixamo download \"Without Skin\"); download it with skin")
    motion[RATE] = rate
    motion[FILE] = os.path.basename(path)
    return motion, warnings


def leaves(motion):
    return [b.name for b in motion.data.bones if RT.is_leaf(b.name, len(b.children))]


def match_bones(motion, figure):
    """Match `motion`'s bones to `figure`'s by name (retarget.bone_map) into motion.dbb_motion_bones, every bone but
    end bones listed (empty target: not used). Figure bones whose whole rotation Daz's formulas set are left out.
    Returns bone_map's result with "driven" added."""
    names = [b.name for b in motion.data.bones]
    driven = driven_bones(figure)
    end = leaves(motion)
    m = RT.bone_map(names, [b.name for b in figure.data.bones], leaves=end)
    m["driven"] = sorted(t for t in m["map"].values() if t in driven)
    m["map"] = {s: t for s, t in m["map"].items() if t not in driven}
    items = motion.dbb_motion_bones
    items.clear()
    end = set(end)
    for n in names:
        if n not in end:
            it = items.add()
            it.source, it.target = n, m["map"].get(n, "")
    motion[KIND] = m["source"] or ""
    motion[FIGURE] = figure.name
    return m


def mapping_of(motion, figure):
    """{motion bone: figure bone} from motion.dbb_motion_bones: bones of both armatures, each figure bone once (the
    first), none whose whole rotation Daz's formulas set."""
    driven = driven_bones(figure)
    out, used = {}, set()
    for it in motion.dbb_motion_bones:
        if it.target and it.source in motion.data.bones and it.target in figure.data.bones \
                and it.target not in used and it.target not in driven:
            out[it.source] = it.target
            used.add(it.target)
    return out


# ------------------------------------------------------------------ geometry

def _rot(m):
    """The rotation of a 4x4 or 3x3 matrix (scale taken out) as a unit quaternion."""
    return (m.to_3x3() if len(m) == 4 else m).normalized().to_quaternion().normalized()


def _frame(up, left):
    """An orthonormal frame (columns: left, up x left, up) from an up and a left direction."""
    u = up.normalized()
    lft = (left - u * left.dot(u)).normalized()
    return Matrix((lft, u.cross(lft), u)).transposed()


def _axis(v):
    """The axis direction (+-X, +-Y, +-Z) nearest `v`."""
    i = max(range(3), key=lambda k: abs(v[k]))
    out = Vector((0.0, 0.0, 0.0))
    out[i] = math.copysign(1.0, v[i])
    return out


def _snapped(q):
    """The rotation of quarter turns about the axes nearest `q`, and how far it is (degrees)."""
    best, far = Quaternion(), 360.0
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1.0, -1.0), repeat=3):
            c = Matrix([[signs[i] if j == perm[i] else 0.0 for j in range(3)] for i in range(3)])
            if c.determinant() < 0.0:
                continue
            cq = c.to_quaternion()
            d = angle_deg((cq.inverted() @ q).normalized())
            if d < far:
                best, far = cq, d
    return best, far


def _joint_after(arm, a, b):
    """The bone whose head is the joint after bone `a` towards bone `b`: `b`'s ancestor (or `b`) whose parent is `a`;
    `b` itself when `b` does not hang from `a`."""
    bone = arm.data.bones[b]
    while bone.parent is not None and bone.parent.name != a:
        bone = bone.parent
    return bone.name if bone.parent is not None else b


def _order(arm):
    """Bone names of `arm`, parents first."""
    out = []
    todo = [b for b in arm.data.bones if b.parent is None]
    while todo:
        b = todo.pop(0)
        out.append(b.name)
        todo[:0] = list(b.children)
    return out


class Setup:
    """What stays the same over the frames: the facing turn Q, the scale k, the reference pose and the constant part
    A of each mapped bone (figure world rotation(f) = Q * motion world rotation(f) * A). Switches as apply_motion's."""

    def __init__(self, motion, figure, mapping, calibrate=True, scale=True, align=True, report: "dict | None" = None):
        if report is None:
            report = {"warnings": []}
        self.motion, self.figure, self.mapping = motion, figure, dict(mapping)
        skind = motion.get(KIND) or RT.source_kind([b.name for b in motion.data.bones])[0]
        self.tkind = RT.target_kind([b.name for b in figure.data.bones])
        pairs = self.pairs = RT.canonical_pairs(mapping, skind, self.tkind)
        self.s_rest = {b.name: b.matrix_local.copy() for b in motion.data.bones}  # armature spaces
        self.t_rest = {b.name: b.matrix_local.copy() for b in figure.data.bones}

        def head(rest, name):
            return rest[name].translation

        up_to = next((c for c in RT.UP_TO if c in pairs), None)
        left = next(((a, b) for a, b in RT.LEFT if a in pairs and b in pairs), None)
        if "hip" not in pairs or up_to is None or left is None:
            raise MotionError("the motion or the figure lacks the hip, the head (or neck or chest) or a left and right "
                              "thigh or upper arm: cannot tell which way it faces")

        def frame_of(rest, side):  # side 0: the motion's bones, 1: the figure's
            up = head(rest, pairs[up_to][side]) - head(rest, pairs["hip"][side])
            lft = head(rest, pairs[left[0]][side]) - head(rest, pairs[left[1]][side])
            return _frame(up, lft)

        fs, ft = frame_of(self.s_rest, 0), frame_of(self.t_rest, 1)
        s_turn = (ft @ fs.transposed()).to_quaternion().normalized()  # motion armature space -> figure armature space
        snap, far = _snapped(s_turn)
        report["facing_measured_deg"] = round(angle_deg(s_turn), 4)
        report["facing_off_quarter_deg"] = round(far, 4)
        up_t = ft.col[2].to_3d().normalized()
        if far <= SNAP_DEG:
            s_turn = snap
            up_t = _axis(up_t)  # the figure's up axis, not its posture's lean
        else:
            report["warnings"].append(f"the motion's rest pose faces {far:.0f} degrees off the figure's axes: turned "
                                      f"as measured")
        up_s = (s_turn.inverted() @ up_t).normalized()
        if not align:
            s_turn = Quaternion()
        m_obj, f_obj = _rot(motion.matrix_world), _rot(figure.matrix_world)
        self.Q = (f_obj @ s_turn @ m_obj.inverted()).normalized()  # world -> world
        report["facing_turn_deg"] = round(angle_deg(self.Q), 4)

        def height(rest, side, up, obj_scale):
            feet = [head(rest, pairs[c][side]) for c in RT.FEET if c in pairs]
            if not feet:
                return None
            hip = head(rest, pairs["hip"][side])
            return max(hip.dot(up) - p.dot(up) for p in feet) * obj_scale  # above the lowest

        hs = height(self.s_rest, 0, up_s, motion.matrix_world.to_scale()[0])  # world lengths (uniform object scales)
        ht = height(self.t_rest, 1, up_t, figure.matrix_world.to_scale()[0])
        if hs and ht and hs > 1e-6 and ht > 1e-6:
            self.k = ht / hs if scale else 1.0
        else:
            self.k = 1.0
            report["warnings"].append("no foot or toe bones on both: the hip's motion is not scaled")
        report["hip_heights_cm"] = [round(hs * 100.0, 4) if hs else None, round(ht * 100.0, 4) if ht else None]
        report["scale"] = self.k
        self.up = (f_obj @ up_t).normalized()  # the figure's up, world
        # the reference pose (world rotations): calibrated bones turned onto the motion's rest directions
        s_world = {n: (m_obj @ _rot(m)).normalized() for n, m in self.s_rest.items()}
        t_world = {n: (f_obj @ _rot(m)).normalized() for n, m in self.t_rest.items()}
        delta = {}
        report["reference_deg"] = {}
        for a, b in RT.CALIBRATED:
            if not (calibrate and a in pairs and b in pairs):
                continue
            sa, ta = pairs[a]
            sj = _joint_after(motion, sa, pairs[b][0])
            tj = _joint_after(figure, ta, pairs[b][1])
            ds = s_turn @ (head(self.s_rest, sj) - head(self.s_rest, sa))  # in the figure's armature space
            dt = head(self.t_rest, tj) - head(self.t_rest, ta)
            if ds.length < 1e-9 or dt.length < 1e-9:
                continue
            delta[ta] = (f_obj @ dt.rotation_difference(ds) @ f_obj.inverted()).normalized()  # world
            report["reference_deg"][ta] = round(math.degrees(dt.angle(ds)), 4)
        self.reference = {}
        for name in _order(figure):
            bone, turn = figure.data.bones[name], None
            while bone is not None and turn is None:
                turn = delta.get(bone.name)
                bone = bone.parent
            r = t_world[name]
            self.reference[name] = (turn @ r).normalized() if turn is not None else r
        self.A = {s: (s_world[s].inverted() @ self.Q.inverted() @ self.reference[t]).normalized()
                  for s, t in self.mapping.items()}
        self.hip = pairs["hip"]

    def world(self, s, motion_world):
        """The figure bone's world rotation for motion bone `s` at world rotation `motion_world`."""
        return (self.Q @ motion_world @ self.A[s]).normalized()


def source_frames(motion, frame_start=None, frame_end=None):
    """Scene frames covering the motion's keys (frame_start/frame_end when given)."""
    ad = motion.animation_data
    action = ad.action if ad else None
    rate = float(motion.get(RATE, 1.0))
    if frame_start is None or frame_end is None:
        if action is None:
            raise MotionError(f"{motion.name} has no animation")
        lo, hi = action.frame_range
        first = int(round(lo))
        span = (hi - lo) / rate
        if abs(span - round(span)) < 1e-3:  # a BVH's frame time written to 8 places (1/30 s: 0.03333333)
            span = round(span)
        frame_start = first if frame_start is None else frame_start
        frame_end = int(math.floor(first + span + 1e-6)) if frame_end is None else frame_end
    if frame_end < frame_start:
        raise MotionError(f"frame range {frame_start}-{frame_end} is empty")
    return list(range(int(frame_start), int(frame_end) + 1))


def apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None,
                 calibrate=True, scale=True, align=True, twist=True, settle=True, rigify=True, set_timeline=True):
    """Key `motion`'s animation on `figure` (a Daz figure armature) as the module says, over the scene frames that
    cover the motion's keys (or `frame_start` to `frame_end`). `mapping` {motion bone: figure bone} defaults to
    motion.dbb_motion_bones (match_bones). The switches turn single steps off (the tests' negative controls):
    `calibrate` the reference pose, `scale` the hip's scaling, `align` the facing turn, `twist` the Bend/Twist split,
    `settle` the correction for Daz's formulas, `rigify` the transfer onto Ropeway's Rigify rig. Returns a report."""
    t0 = time.monotonic()
    report: dict = {"warnings": [], "motion": motion.name, "figure": figure.name}
    if mapping is None:
        mapping = mapping_of(motion, figure)
    if not mapping:
        raise MotionError(f"no bone of {motion.name} is matched to {figure.name}")
    setup = Setup(motion, figure, mapping, calibrate, scale, align, report)
    rate = float(motion.get(RATE, 1.0))
    frames = source_frames(motion, frame_start, frame_end)
    scene = context.scene
    frame_was = (scene.frame_current, scene.frame_subframe)
    start = frames[0]
    bones, pbs = figure.data.bones, figure.pose.bones
    order = _order(figure)
    rel = {n: (bones[n].parent.matrix_local.inverted_safe() @ bones[n].matrix_local) if bones[n].parent
           else bones[n].matrix_local.copy() for n in order}
    source_of = {t: s for s, t in setup.mapping.items()}
    driven = driven_channels(figure)
    whole = driven_bones(figure)
    twists = [(b, t) for b, t in RT.twist_pairs(setup.tkind, setup.mapping) if t not in whole] if twist else []
    bend_of = {tw: bend for bend, tw in twists}  # Twist bones: unturned in the chain while their Bend takes it all
    bends = set(bend_of.values())
    needed = set()
    for t in set(source_of) | set(bend_of):  # the keyed bones and the bones they hang from
        b = bones[t]
        while b is not None and b.name not in needed:
            needed.add(b.name)
            b = b.parent
    order = [n for n in order if n in needed]
    keyed = [n for n in order if n in source_of or n in bend_of]
    for n in keyed:
        if pbs[n].rotation_mode == "AXIS_ANGLE":
            pbs[n].rotation_mode = "QUATERNION"
    euler = {n: pbs[n].rotation_mode != "QUATERNION" for n in keyed}
    free = {n: [i for i in range(3) if i not in driven.get(n, ())] for n in keyed}
    hip_s, hip_t = setup.hip

    def formulas_turn(name):  # drivers, or the slider parts' rotation, turn the bone after its keys
        return name in driven or any(c.name == f"{FORMULAS} Rotation" and not c.mute for c in pbs[name].constraints)

    def formulas_move(name):  # ... or move it (the slider parts' location and moved joint centres)
        return formulas_turn(name) or any(c.name.startswith(FORMULAS) and c.name != f"{FORMULAS} Figure"
                                          and not c.mute for c in pbs[name].constraints)

    def chain(name):
        b = bones[name]
        while b is not None:
            yield b.name
            b = b.parent

    affected = [n for n in keyed if any(formulas_turn(a) for a in chain(n))]
    hip_moved = hip_t in source_of and any(formulas_move(a) for a in chain(hip_t))
    settling = settle and bool(affected or hip_moved)
    f_rot_inv = _rot(figure.matrix_world).inverted()
    fw_inv = figure.matrix_world.inverted_safe()
    hip_rest_s = setup.Q @ (motion.matrix_world @ setup.s_rest[hip_s].translation)
    hip_rest_t = figure.matrix_world @ setup.t_rest[hip_t].translation
    tw_rest = {tw: rel[tw].to_quaternion().normalized() for tw in bend_of}  # a Twist's rest in its Bend's space
    chans = {n: [] for n in keyed}
    prev, prev_full = {}, {}
    hip_locs = []
    stats = {"bones": len(affected), "hip": hip_moved, "evaluations": 0, "steps_max": 0, "residual_deg": 0.0,
             "unsettled_frames": 0}
    jac = {}  # _settle's estimates, kept over the frames
    rigify_rig.untie(figure)
    hidden, shown, muted = [], [], []
    try:
        for o in list(figure.children) + list(motion.children):  # their meshes need no evaluation meanwhile
            if o.type == "MESH" and not o.hide_viewport:
                o.hide_viewport = True
                hidden.append(o)
        if not motion.visible_get():
            shown.append((motion, motion.hide_viewport, motion.hide_get()))
            motion.hide_viewport = False
            motion.hide_set(False)
        if settling:  # only Daz's formulas act while settling: limits, Rigify and other constraints act on the keys
            for pb in pbs:
                for c in pb.constraints:
                    if not c.mute and not c.name.startswith(FORMULAS):
                        c.mute = True
                        muted.append(c)
        for f in frames:
            src = start + (f - start) * rate
            whole_f = math.floor(src + 1e-9)
            scene.frame_set(int(whole_f), subframe=min(max(0.0, src - whole_f), 0.999999))
            mw = motion.matrix_world
            m_rot = _rot(mw)
            pose, want, local = {}, {}, {}
            hip_loc = hip_want = None
            for n in order:
                pb = pbs[n]
                parent = bones[n].parent
                above = (pose[parent.name] @ rel[n]) if parent is not None else rel[n]
                s = source_of.get(n)
                if s is None:
                    basis = Matrix.LocRotScale(pb.location, Quaternion(), pb.scale) if n in bend_of else pb.matrix_basis
                    pose[n] = above @ basis
                    continue
                world = want[n] = setup.world(s, m_rot @ _rot(motion.pose.bones[s].matrix))
                q = local[n] = (_rot(above).inverted() @ f_rot_inv @ world).normalized()
                loc = pb.location.copy()
                if n == hip_t:
                    d = (setup.Q @ (mw @ motion.pose.bones[s].head) - hip_rest_s) * setup.k
                    if in_place:
                        d = setup.up * d.dot(setup.up)
                    hip_want = hip_rest_t + d
                    loc = hip_loc = above.inverted_safe() @ (fw_inv @ hip_want)
                pose[n] = above @ Matrix.LocRotScale(loc, q, pb.scale)
            values = {n: _channels(pbs[n], local[n], prev.get(n)) for n in keyed if n not in bend_of}
            for tw, bend in bend_of.items():
                values[bend], values[tw], prev_full[bend] = _split(pbs[bend], pbs[tw], local[bend], tw_rest[tw],
                                                                   prev_full.get(bend), prev.get(tw))
            if settling:
                steps, residual, hip_loc = _settle(context, figure, values, free, euler, affected, want, bend_of,
                                                   bends, tw_rest, rel, f_rot_inv, hip_t, hip_loc,
                                                   hip_want if hip_moved else None, jac)
                stats["evaluations"] += steps
                stats["steps_max"] = max(stats["steps_max"], steps)
                stats["residual_deg"] = max(stats["residual_deg"], math.degrees(residual))
                if residual > SETTLE_WARN:
                    stats["unsettled_frames"] += 1
            for n in keyed:
                chans[n].append(values[n])
                prev[n] = values[n]
            if hip_loc is not None:
                hip_locs.append(hip_loc.copy())
        keys = _write(figure, chans, free, euler, hip_t if hip_locs else None, hip_locs, frames)
    finally:
        for c in muted:
            c.mute = False
        for o in hidden:
            o.hide_viewport = False
        for o, hide_viewport, hide in shown:
            o.hide_viewport = hide_viewport
            o.hide_set(hide)
        scene.frame_set(frame_was[0], subframe=frame_was[1])
    if set_timeline:
        scene.frame_start, scene.frame_end = frames[0], frames[-1]
    if stats["unsettled_frames"]:
        report["warnings"].append(f"{stats['unsettled_frames']} frames: Daz's formulas keep a bone up to "
                                  f"{stats['residual_deg']:.4f} degrees from the motion")
    report.update({"source": motion.get(KIND) or None, "target": setup.tkind, "frames": len(frames),
                   "first": frames[0], "last": frames[-1], "bones": len(keyed), "twist_bones": sorted(bend_of),
                   "keys": keys, "in_place": bool(in_place), "settled": stats if settling else None})
    if rigify and rigify_rig.control_rig(figure) is not None:
        report["rigify"] = rigify_rig.transfer_animation(context, figure, frames[0], frames[-1])
    report["seconds"] = time.monotonic() - t0
    return report


def _y_first(pb):
    return len(pb.rotation_mode) == 3 and pb.rotation_mode[0] == "Y"


def _channels(pb, q, prev):
    """The rotation channels giving local rotation `q` in `pb`'s rotation mode: an Euler near `prev` (continuous), or
    a quaternion on `prev`'s side."""
    if pb.rotation_mode == "QUATERNION":
        q = q.copy()
        if prev is not None and q.dot(prev) < 0.0:
            q.negate()
        return q
    return q.to_euler(pb.rotation_mode, prev) if prev is not None else q.to_euler(pb.rotation_mode)


def _swing(pb, q, prev):
    """A Bend bone's local rotation `q` without its turn about the limb (Y): with the Euler angle about Y, which
    Ropeway's modes apply first, at 0 (returned as (rotation, its Euler, the whole Euler)); else without the twist part
    of the quaternion (rotation, None, None). `prev`: an Euler near the whole one."""
    if _y_first(pb):
        full = q.to_euler(pb.rotation_mode, prev) if prev is not None else q.to_euler(pb.rotation_mode)
        e = full.copy()
        e.y = 0.0
        return e.to_quaternion(), e, full
    t = Quaternion((q.w, 0.0, q.y, 0.0))
    return (q @ (t.normalized() if t.magnitude > 1e-12 else Quaternion()).inverted()).normalized(), None, None


def _split(bend, tw, q, tw_rest, prev_full, prev_tw):
    """A Bend bone's local rotation `q` as (Bend channels, Twist channels, the Bend's whole Euler): its turn about the
    limb on the Twist bone, computed unturned (apply_motion): the two together turn as the Bend alone would, so what
    hangs from them stays (as Diffeomorphic's FixGenesis38 moves the Y F-curve)."""
    swing, e, full = _swing(bend, q, prev_full)
    turn = swing.inverted() @ q  # about the Bend's own Y
    bend_values = e if e is not None else _channels(bend, swing, None)
    return bend_values, _channels(tw, (tw_rest.inverted() @ turn @ tw_rest).normalized(), prev_tw), full


def _wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def _set_pose(figure, values, free, euler, hip, hip_loc):
    pbs = figure.pose.bones
    for n, v in values.items():
        pb = pbs[n]
        if euler[n]:
            for i in free[n]:
                pb.rotation_euler[i] = v[i]
        else:
            pb.rotation_quaternion = v
    if hip_loc is not None:
        pbs[hip].location = hip_loc


def _outer(a, b):
    return Matrix([[a[i] * b[j] for j in range(3)] for i in range(3)])


def _settle(context, figure, values, free, euler, affected, want, bend_of, bends, tw_rest, rel, f_rot_inv, hip,
            hip_loc, hip_want, jac):
    """Correct `values` (the frame's channels, in place) until the pose Blender evaluates with them, Daz's formulas
    acting, turns each `affected` bone as `want` (world rotations) asks: a Twist bone as its Bend's whole turn
    carries it, a Bend bone without its turn about Y. What a bone lacks is taken against where the bones it hangs from
    will be once they are settled too (`lack`: the turn each bone's children can still expect), else a finger answers
    for an arm that is not there yet and never settles (root plan item 105). An Euler bone's free channels take Newton
    steps on what the evaluated bone lacks (its Euler angles), with Broyden's estimate of how that changes with them
    (`jac`, kept over the frames; it starts at minus the identity: a formula adding a constant; a toe its metatarsal
    follows turns about twice as fast, in the toe's own axes not quite about one; started again when a step more than
    doubled what is left, not fitted to steps the 32-bit pose cannot tell apart). A bone within SETTLE_RAD stays.
    `hip_want`: the hip's world position, its location corrected the same way. Stops at SETTLE_RAD, or within
    SETTLE_WARN when the last evaluation did not halve what is left (a motion file's rounding against a driver).
    Returns (evaluations, the largest residual in radians, the hip's location)."""
    pbs = figure.pose.bones
    minus_identity = Matrix.Identity(3) * -1.0
    last = {}
    over = {}  # affected bone -> the nearest affected bone it hangs from
    for n in affected:
        b = pbs[n].parent
        while b is not None and b.name not in over:
            b = b.parent
        over[n] = b.name if b is not None else None
    residual, before, done = math.inf, math.inf, 0
    for done in range(1, SETTLE_STEPS + 1):
        _set_pose(figure, values, free, euler, hip, hip_loc)
        context.view_layer.update()
        residual = 0.0
        new = {}
        lack = {None: Quaternion()}
        for n in affected:
            pb = pbs[n]
            above = _rot(pb.parent.matrix @ rel[n]) if pb.parent is not None else _rot(rel[n])
            at = _rot(pb.matrix)
            settled = lack[over[n]] @ above
            target = want[bend_of[n]] @ tw_rest[n] if n in bend_of else want[n]
            asked = (settled.inverted() @ f_rot_inv @ target).normalized()
            got = (above.inverted() @ at).normalized()
            cur = values[n]
            if n in bends:
                asked = _swing(pb, asked, cur if euler[n] else None)[0]
            if not euler[n]:
                lack[n] = (settled @ asked @ at.inverted()).normalized()
                residual = max(residual, math.radians(angle_deg(got.rotation_difference(asked))))
                new[n] = _channels(pb, (cur @ got.inverted() @ asked).normalized(), cur)
                continue
            active = [i for i in free[n] if not (i == 1 and n in bends and _y_first(pb))]  # a Bend's Y stays 0
            ea = asked.to_euler(pb.rotation_mode, cur)
            eg = got.to_euler(pb.rotation_mode, ea)
            r = Vector([_wrap(ea[i] - eg[i]) if i in active else 0.0 for i in range(3)])
            reached = Euler([ea[i] if i in active else eg[i] for i in range(3)], pb.rotation_mode).to_quaternion()
            lack[n] = (settled @ reached @ at.inverted()).normalized()
            v = Vector(tuple(cur))
            j = jac.get(n, minus_identity)
            if n in last:  # Broyden: the estimate made to fit the last change
                v0, r0 = last[n]
                dv, dr = v - v0, r - r0
                dd = dv.dot(dv)
                if r.length > 2.0 * r0.length:  # (at minus the identity a toe overshoots to about -r: kept)
                    j = minus_identity
                elif dd > 1e-10:
                    j = j + _outer(dr - j @ dv, dv) * (1.0 / dd)
            jac[n], last[n] = j, (v, r)
            off = max(abs(x) for x in r)
            residual = max(residual, off)
            if off <= SETTLE_RAD:
                new[n] = cur
                continue
            dv = -(j.inverted_safe() @ r)
            if dv.length > 1.0:
                dv *= 1.0 / dv.length
            nxt = cur.copy()
            for i in active:
                nxt[i] = cur[i] + dv[i]
            new[n] = nxt
        moved = None
        if hip_want is not None:
            pb = pbs[hip]
            above = (pb.parent.matrix @ rel[hip]) if pb.parent is not None else rel[hip]
            delta = hip_want - figure.matrix_world @ pb.head
            residual = max(residual, delta.length)  # metres as radians: SETTLE_RAD is 1e-4 cm
            moved = hip_loc + (figure.matrix_world @ above).to_3x3().inverted_safe() @ delta
        if residual <= SETTLE_RAD or (residual <= SETTLE_WARN and residual > 0.5 * before):
            break
        before = residual
        values.update(new)
        if moved is not None:
            hip_loc = moved
    return done, residual, hip_loc


def _write(figure, chans, free, euler, hip, hip_locs, frames):
    """Keys of the channels (none on a channel a driver sets) and of the hip's location."""
    keys = 0
    for name, vals in chans.items():
        path = f'pose.bones["{bpy.utils.escape_identifier(name)}"]'
        if not euler[name]:
            for i in range(4):
                keys += capture.write_keys(figure, path + ".rotation_quaternion", i, frames, [q[i] for q in vals])
            continue
        for i in free[name]:
            keys += capture.write_keys(figure, path + ".rotation_euler", i, frames, [e[i] for e in vals])
    if hip is not None:
        path = f'pose.bones["{bpy.utils.escape_identifier(hip)}"].location'
        for i in range(3):
            keys += capture.write_keys(figure, path, i, frames, [v[i] for v in hip_locs])
    return keys
