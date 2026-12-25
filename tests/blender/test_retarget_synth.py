# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 27, acceptance 1: motion files onto Genesis figures (motion.py), on generated data only.

Run: cargo xtask blender-run --version all tests/blender/test_retarget_synth.py
A Mixamo-named skeleton in a T pose with Genesis-like proportions (synth.mixamo_skeleton, 8% larger than the figures)
plays random motion, fingers included (synth.random_motion), written as a BVH file (synth.bvh_text) that Blender's own
importer reads; it is retargeted onto the A-pose Genesis 9 and Genesis 8 people (synth.genesis_person). The reference is
computed here from the file's own numbers (synth.bvh_pose: each joint's turn from its rest, the file's axes) and the
package's joint centres, with the calibration formula of plan.md item 27:
    figure world rotation(f) = motion world turn(f) * calibration * figure rest rotation,
the calibration turning the upper arms and thighs (and what hangs from them) from the figure's rest direction (joint to
next joint) onto the file's. Checks, per frame and bone: orientation within 0.01 degrees (Genesis 8's Bend bones: their
direction, their Twist bones the whole turn), the hip's move scaled by the hip heights within 1e-4 cm ("in place": its up
and down only), the arms' and legs' directions those of the file, the twist only on the Twist bones (their X and Z at 0,
the Bend's Y at 0). Also: a pose slider that is on (root plan item 105: it turns the waist, an upper arm and a thigh)
changes nothing of that, whatever hangs from those bones; Mixamo's prefixes, Genesis 9 and 8 through Blender's BVH exporter and back onto themselves
(every bone within 0.01 degrees, the hip within 1e-3 cm), a Blender-made FBX of the motion read with wm.fbx_import (as
the BVH within 0.01 degrees; its "no skinned mesh" warning), the operators, and the time of 30 s at 30 fps.
Negative controls: no calibration, no scaling, no twist split and the next frame's reference must each fail.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import bpy
from mathutils import Euler, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package, retarget  # noqa: E402

TOL_DEG = 0.01
TOL_CM = 1e-4
FPS = int(synth.MOTION_FPS)


def angle(a, b):
    """Degrees between two rotations (exact near 0)."""
    d = a.rotation_difference(b)
    return math.degrees(2.0 * math.atan2(math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z), abs(d.w)))


def vec_angle(a, b):
    return math.degrees(math.atan2(a.cross(b).length, a.dot(b)))


def cv(v):
    """A point or offset in the file's (Daz's) axes and cm, in Blender's axes and metres."""
    return Vector((v[0], -v[2], v[1])) * 0.01


def cq(q):
    """A Hamilton quaternion in the file's (Daz's) axes, in Blender's."""
    return Quaternion((q[0], q[1], -q[3], q[2]))


def minimal_turn(a, b):
    """The rotation turning direction `a` onto `b` about their common normal (no twist)."""
    a, b = a.normalized(), b.normalized()
    axis = a.cross(b)
    if axis.length < 1e-12:
        return Quaternion()
    return Quaternion(axis.normalized(), math.atan2(axis.length, a.dot(b)))


def rot(m):
    return m.to_3x3().normalized().to_quaternion()


# a pose slider's degrees per unit about the axes of these bones (retarget.TARGETS' names)
REACH = {"spine1": (35.0, 0.0, -10.0), "l_upperarm": (0.0, -50.0, 30.0), "r_thigh": (-60.0, 0.0, 15.0)}


def add_reach_slider(record, kind):
    """The pose slider Person:Reach on the generated person `record`: REACH added to the bones' rotations."""
    record["controls"] = [{"id": "Person:Reach", "label": "Reach", "group": "/Pose Controls/Tests", "value": 0.0,
                           "min": -1.0, "max": 1.0, "clamped": True, "slider": True, "inputs": []}]
    record["offset_channels"] = []
    for canonical, turns in REACH.items():
        for axis, degrees in zip("xyz", turns):
            bone = names_of(kind)[canonical]
            cid = f"{bone}:{axis.upper()}Rotate"
            record["controls"].append({
                "id": cid, "label": cid, "group": "/General/Transforms/Rotation", "value": 0.0, "min": -180.0,
                "max": 180.0, "clamped": False, "slider": False, "inputs": [
                    {"op": "add", "source": {"control": "Person:Reach"}, "scalar": degrees, "addend": 0.0}]})
            record["offset_channels"].append({"bone": bone, "channel": "rotation", "axis": axis, "control": cid})


class Fixture:
    """A generated Genesis person imported by Ropeway, and what the reference needs of its package."""

    def __init__(self, importer, tmp, kind, tag, slider=False):
        manifest, objects = synth.genesis_person_package(kind)
        if slider:
            for record in objects.values():
                add_reach_slider(record, kind)
        self.record = next(iter(objects.values()))
        src = os.path.join(tmp, f"{kind}-{tag}")
        package.write_package(src, manifest, objects)
        rep = importer.import_package(src, bpy.context)
        self.arm = bpy.data.objects[rep["armatures"][self.record["id"]]]
        self.kind = kind
        self.bones = {b["name"]: b for b in self.record["skeleton"]}
        self.children = {}
        for b in self.record["skeleton"]:
            self.children.setdefault(b["parent"], []).append(b["name"])

    def subtree(self, name):
        out, todo = set(), [name]
        while todo:
            n = todo.pop()
            out.add(n)
            todo += self.children.get(n, [])
        return out

    def centre(self, name):
        return cv(self.bones[name]["center"])

    def rest(self, name):
        return rot(self.arm.matrix_world @ self.arm.data.bones[name].matrix_local)

    def world(self, name):
        return rot(self.arm.matrix_world @ self.arm.pose.bones[name].matrix)

    def head(self, name):
        return self.arm.matrix_world @ self.arm.pose.bones[name].head


def names_of(kind):
    """canonical -> the figure's bone (retarget.TARGETS)."""
    return retarget.TARGETS[kind]


def reference(fx, skeleton, motion, mapping):
    """Per frame index: figure bone -> expected world rotation, and the expected hip head (world), from the file's
    numbers and the package's centres; also the calibration turns and the scale."""
    t = names_of(fx.kind)
    joints = {j["name"]: j for j in skeleton}
    table = {retarget.normalize(k): v for k, v in retarget.SOURCES["mixamo"].items()}
    canon_src = {table[retarget.normalize(j["name"])]: j["name"] for j in skeleton
                 if retarget.normalize(j["name"]) in table}
    turns = {}
    for upper, lower in retarget.CALIBRATED:
        dt = fx.centre(t[lower]) - fx.centre(t[upper])
        ds = cv(joints[canon_src[lower]]["offset"])
        turn = minimal_turn(dt, ds)
        for n in fx.subtree(t[upper]):
            turns[n] = turn
    rest_at = {}
    for j in skeleton:  # the file's rest joint positions (cm, its axes)
        p = rest_at.get(j["parent"], [0.0, 0.0, 0.0])
        rest_at[j["name"]] = [p[i] + j["offset"][i] for i in range(3)]
    up = 1  # the file's Y, the figure's Daz Y

    def lowest(points):
        return min(p[up] for p in points)

    hs = rest_at[canon_src["hip"]][up] - lowest([rest_at[canon_src[c]] for c in retarget.FEET])
    ht = fx.bones[t["hip"]]["center"][up] - lowest([fx.bones[t[c]]["center"] for c in retarget.FEET])
    k = ht / hs
    root = skeleton[0]
    frames = []
    for fr in motion:
        bp = synth.bvh_pose(skeleton, fr)
        rots = {}
        for s, tb in mapping.items():
            rots[tb] = (cq(bp[s][0]) @ turns.get(tb, Quaternion()) @ fx.rest(tb)).normalized()
        d = [fr["root"][i] - root["offset"][i] for i in range(3)]
        hip = fx.centre(t["hip"]) + cv(d) * k
        dirs = {}
        for upper, lower in retarget.CALIBRATED:
            dirs[t[upper]] = (t[lower], cq(bp[canon_src[upper]][0]) @ cv(joints[canon_src[lower]]["offset"]))
        frames.append({"rots": rots, "hip": hip, "hip_move": cv(d) * k, "dirs": dirs})
    return frames, {"scale": k, "hip_heights_cm": [hs, ht]}


def measure(fx, ref, first, twists, shift=0, in_place=False):
    """Worst errors over the frames: orientation (degrees), hip (cm), limb directions (degrees)."""
    scene = bpy.context.scene
    twist_of = dict(twists)
    worst = {"orientation_deg": 0.0, "hip_cm": 0.0, "direction_deg": 0.0, "bone": None}
    for i in range(len(ref) - shift):
        scene.frame_set(first + i)
        r = ref[i + shift]
        for tb, q in r["rots"].items():
            if tb in twist_of:  # a Bend bone: its direction; its Twist the whole turn
                e = vec_angle(q @ Vector((0, 1, 0)), fx.world(tb) @ Vector((0, 1, 0)))
                tw = twist_of[tb]
                whole = (q @ fx.rest(tb).inverted() @ fx.rest(tw)).normalized()
                e = max(e, angle(whole, fx.world(tw)))
            else:
                e = angle(q, fx.world(tb))
            if e > worst["orientation_deg"]:
                worst["orientation_deg"], worst["bone"] = e, tb
        want = r["hip"]
        if in_place:
            move = r["hip_move"]
            want = fx.centre(names_of(fx.kind)["hip"]) + Vector((0.0, 0.0, move.z))
        worst["hip_cm"] = max(worst["hip_cm"], (fx.head(names_of(fx.kind)["hip"]) - want).length * 100.0)
        for upper, (lower, d) in r["dirs"].items():
            worst["direction_deg"] = max(worst["direction_deg"], vec_angle(fx.head(lower) - fx.head(upper), d))
    return worst


def twist_split(fx, twists, frames):
    """(largest |Euler Y| of the Bend bones, largest |Euler X|, |Euler Z| of the Twist bones, largest Twist Y), degrees,
    from the keys."""
    scene = bpy.context.scene
    bend_y = twist_xz = twist_y = 0.0
    for f in frames:
        scene.frame_set(f)
        for b, tw in twists:
            e_b, e_t = fx.arm.pose.bones[b].rotation_euler, fx.arm.pose.bones[tw].rotation_euler
            bend_y = max(bend_y, abs(math.degrees(e_b.y)))
            twist_xz = max(twist_xz, abs(math.degrees(e_t.x)), abs(math.degrees(e_t.z)))
            twist_y = max(twist_y, abs(math.degrees(e_t.y)))
    return bend_y, twist_xz, twist_y


def clear_keys(arm):
    if arm.animation_data and arm.animation_data.action:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)


def skin(arm):
    """A mesh skinned to every bone of `arm` (a small triangle at each joint), parented to it: an FBX of the two has a
    bind pose."""
    verts, faces = [], []
    for b in arm.data.bones:
        h = arm.matrix_world @ b.head_local
        k = len(verts)
        verts += [h, h + Vector((0.005, 0.0, 0.0)), h + Vector((0.0, 0.0, 0.005))]
        faces.append((k, k + 1, k + 2))
    me = bpy.data.meshes.new("MotionSkin")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    obj = bpy.data.objects.new("MotionSkin", me)
    bpy.context.scene.collection.objects.link(obj)
    for i, b in enumerate(arm.data.bones):
        obj.vertex_groups.new(name=b.name).add([3 * i, 3 * i + 1, 3 * i + 2], 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    obj.parent = arm
    return obj


def write_bvh(path, skeleton, motion):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(synth.bvh_text(skeleton, motion))


def main():
    args = _ext.script_args()
    importer = _ext.install()
    mo = importlib.import_module(_ext.MODULE + ".motion")
    checks, info = {}, {}
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    rng = random.Random(27)
    skeleton = synth.mixamo_skeleton("mixamorig:")
    motion = synth.random_motion(skeleton, rng)
    with tempfile.TemporaryDirectory() as tmp:
        bvh = os.path.join(tmp, "walk.bvh")
        write_bvh(bvh, skeleton, motion)
        figs = {kind: Fixture(importer, tmp, kind, "a") for kind in ("genesis9", "genesis38")}
        source, warnings = mo.load_motion(bpy.context, bvh)
        info["load_warnings"] = warnings
        first = scene.frame_start
        frames = mo.source_frames(source)
        checks["frames"] = frames == list(range(first, first + len(motion)))
        for kind, fx in figs.items():
            m = mo.match_bones(source, fx.arm)
            checks[f"{kind}_matched"] = (m["source"], len(m["map"]), m["missing"], m["unknown"]) == \
                ("mixamo", 52, [], [])
            mapping = mo.mapping_of(source, fx.arm)
            twists = retarget.twist_pairs(kind, mapping)
            ref, meta = reference(fx, skeleton, motion, mapping)
            r = mo.apply_motion(bpy.context, source, fx.arm)
            info[f"{kind}_report"] = {k: r[k] for k in ("facing_turn_deg", "facing_off_quarter_deg", "scale",
                                                         "hip_heights_cm", "reference_deg", "twist_bones", "bones",
                                                         "keys", "warnings")}
            info[f"{kind}_reference"] = meta
            checks[f"{kind}_facing"] = r["facing_turn_deg"] == 0.0
            checks[f"{kind}_scale"] = abs(r["scale"] - meta["scale"]) < 1e-6  # single-precision bone positions
            w = measure(fx, ref, first, twists)
            info[f"{kind}_worst"] = w
            checks[f"{kind}_orientation"] = w["orientation_deg"] <= TOL_DEG
            checks[f"{kind}_hip"] = w["hip_cm"] <= TOL_CM
            checks[f"{kind}_a_pose_directions"] = w["direction_deg"] <= TOL_DEG
            checks[f"{kind}_no_driven_or_extra"] = r["bones"] == 52 + len(twists)
            nxt = measure(fx, ref, first, twists, shift=1)
            info[f"{kind}_negative_next_frame"] = nxt
            checks[f"{kind}_negative_next_frame"] = nxt["orientation_deg"] > 1.0 and nxt["hip_cm"] > 0.1
            if twists:
                bend_y, twist_xz, twist_y = twist_split(fx, twists, frames)
                info[f"{kind}_twist_split_deg"] = [bend_y, twist_xz, twist_y]
                checks[f"{kind}_twist_only_on_twist"] = bend_y == 0.0 and twist_xz < 1e-4 and twist_y > 1.0
                checks[f"{kind}_twist_bones"] = sorted(r["twist_bones"]) == sorted(tw for _b, tw in twists)
            # in place: the hip keeps only its up and down
            mo.apply_motion(bpy.context, source, fx.arm, in_place=True)
            w = measure(fx, ref, first, twists, in_place=True)
            info[f"{kind}_in_place_worst"] = w
            checks[f"{kind}_in_place"] = w["hip_cm"] <= TOL_CM and w["orientation_deg"] <= TOL_DEG
            # negative controls: each step left out must fail its check
            mo.apply_motion(bpy.context, source, fx.arm, calibrate=False)
            w = measure(fx, ref, first, twists)
            info[f"{kind}_negative_no_calibration"] = w
            checks[f"{kind}_negative_no_calibration"] = w["direction_deg"] > 1.0 and w["orientation_deg"] > 1.0
            mo.apply_motion(bpy.context, source, fx.arm, scale=False)
            w = measure(fx, ref, first, twists)
            info[f"{kind}_negative_no_scale"] = w
            checks[f"{kind}_negative_no_scale"] = w["hip_cm"] > 0.1 and w["orientation_deg"] <= TOL_DEG
            if twists:
                mo.apply_motion(bpy.context, source, fx.arm, twist=False)
                bend_y, _xz, _y = twist_split(fx, twists, frames)
                info[f"{kind}_negative_no_twist_bend_y_deg"] = bend_y
                checks[f"{kind}_negative_no_twist"] = bend_y > 1.0
            mo.apply_motion(bpy.context, source, fx.arm)  # back to the full retargeting
        # a pose slider that is on turns bones the others hang from
        for kind in ("genesis9", "genesis38"):
            fx = Fixture(importer, tmp, kind, "slider", slider=True)
            for sl in fx.arm["dbb_sliders"]:
                fx.arm[sl["prop"]] = 0.8
            fx.arm.update_tag()
            mo.match_bones(source, fx.arm)
            mapping = mo.mapping_of(source, fx.arm)
            ref, _meta = reference(fx, skeleton, motion, mapping)
            r = mo.apply_motion(bpy.context, source, fx.arm)
            w = measure(fx, ref, first, retarget.twist_pairs(kind, mapping))
            info[f"{kind}_slider_on"] = {"worst": w, "settled": r["settled"], "warnings": r["warnings"]}
            checks[f"{kind}_slider_on"] = w["orientation_deg"] <= TOL_DEG and w["hip_cm"] <= 1e-3 and not r["warnings"]
            mo.apply_motion(bpy.context, source, fx.arm, settle=False)
            w = measure(fx, ref, first, retarget.twist_pairs(kind, mapping))
            info[f"{kind}_negative_slider_unsettled"] = w["orientation_deg"]
            checks[f"{kind}_negative_slider_unsettled"] = w["orientation_deg"] > 1.0
        # a 24 fps scene: the file's 30 fps kept as a rate, the scene's frame rate left as it was
        scene.render.fps = 24
        try:
            slow, _w = mo.load_motion(bpy.context, bvh)
            info["bvh_at_24fps"] = {"rate": slow[mo.RATE], "scene_fps": scene.render.fps,
                                    "frames": len(mo.source_frames(slow))}
            checks["bvh_at_24fps"] = abs(slow[mo.RATE] - 1.25) < 1e-6 and scene.render.fps == 24 and \
                len(mo.source_frames(slow)) == 1 + int((len(motion) - 1) / 1.25)
        finally:
            scene.render.fps = FPS
        # Mixamo's prefixes
        for prefix in ("mixamorig1:", ""):
            p = os.path.join(tmp, f"walk-{prefix.strip(':') or 'bare'}.bvh")
            renamed = [{"root": fr["root"], "rotations": {prefix + k.split(":", 1)[1]: v
                                                          for k, v in fr["rotations"].items()}} for fr in motion]
            write_bvh(p, synth.mixamo_skeleton(prefix), renamed)
            other, _w = mo.load_motion(bpy.context, p)
            m = mo.match_bones(other, figs["genesis9"].arm)
            checks[f"prefix_{prefix or 'none'}"] = (m["source"], len(m["map"]), m["missing"]) == ("mixamo", 52, [])
        # the operators: load (the figure active), apply (the motion active)
        fx = figs["genesis9"]
        clear_keys(fx.arm)
        for o in bpy.data.objects:
            o.select_set(o == fx.arm)
        bpy.context.view_layer.objects.active = fx.arm
        res = bpy.ops.import_anim.dbb_motion(filepath=bvh)
        loaded = bpy.context.view_layer.objects.active
        res2 = bpy.ops.object.dbb_apply_motion(in_place=False) if mo.motion_of(loaded) is not None else {"no motion"}
        mapping = mo.mapping_of(loaded, fx.arm)
        ref, _meta = reference(fx, skeleton, motion, mapping)
        w = measure(fx, ref, first, [])
        info["operators"] = [sorted(res), sorted(res2), w]
        checks["operators"] = res == {"FINISHED"} and res2 == {"FINISHED"} and w["orientation_deg"] <= TOL_DEG
        # FBX: the motion through Blender's FBX exporter and wm.fbx_import, without a mesh (its rest pose is then the
        # pose it was exported at: the warning) and with a mesh skinned to every bone (its bind pose: as the BVH)
        scene.frame_set(first + len(motion) // 2)  # exported off its rest pose
        skinned = skin(source)
        for label, objects in (("fbx_no_skin", [source]), ("fbx", [source, skinned])):
            path = os.path.join(tmp, f"{label}.fbx")
            for o in bpy.data.objects:
                o.select_set(o in objects)
            bpy.context.view_layer.objects.active = source
            bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                                     bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                                     bake_anim_simplify_factor=0.0, add_leaf_bones=False)
            scene.render.fps = 24  # the import sets the file's 30: it must be put back, the keys re-timed
            try:
                fsrc, fwarn = mo.load_motion(bpy.context, path)
                got = {"warnings": fwarn, "rate": fsrc[mo.RATE], "scene_fps": scene.render.fps,
                       "bones": len(fsrc.data.bones), "scale": list(fsrc.matrix_world.to_scale())}
                info[label] = got
                checks[f"{label}_fps_restored"] = got["scene_fps"] == 24 and abs(got["rate"] - 1.25) < 1e-9
                skin_warned = any("no skinned mesh" in x for x in fwarn)
                checks[f"{label}_warning"] = skin_warned == (label == "fbx_no_skin")
                if label == "fbx_no_skin":
                    continue
                scene.render.fps = FPS
                fsrc[mo.RATE] = 1.0  # sampled at the file's own frames, as the BVH
                fx = figs["genesis9"]
                m = mo.match_bones(fsrc, fx.arm)
                mapping = mo.mapping_of(fsrc, fx.arm)
                r = mo.apply_motion(bpy.context, fsrc, fx.arm)  # the frames its keys cover
                got["frames"] = [r["first"], r["last"]]
                by_name = {retarget.normalize(j["name"]): j["name"] for j in skeleton}  # the BVH's names
                ref, _meta = reference(fx, skeleton, motion, {by_name[retarget.normalize(s)]: t
                                                              for s, t in mapping.items()
                                                              if retarget.normalize(s) in by_name})
                w = measure(fx, ref, r["first"], [])
                got["worst"], got["matched"] = w, len(m["map"])
                checks["fbx_as_bvh"] = len(m["map"]) == 52 and r["frames"] == len(motion) and \
                    w["orientation_deg"] <= TOL_DEG and w["hip_cm"] <= TOL_CM
            finally:
                scene.render.fps = FPS
        # Genesis 9 and 8 through Blender's BVH exporter and back onto themselves (load_motion puts a BVH's first
        # frame at the scene's start, which the FBX's range moved)
        scene.frame_start = first
        for kind in ("genesis9", "genesis38"):
            a = Fixture(importer, tmp, kind, "own")
            b = Fixture(importer, tmp, kind, "back")
            n = 12
            for f in range(first, first + n):
                for pb in a.arm.pose.bones:
                    if pb.name.startswith("DBB"):
                        continue
                    pb.rotation_euler = Euler([math.radians(rng.uniform(-30, 30)) for _ in range(3)], pb.rotation_mode)
                    pb.keyframe_insert("rotation_euler", frame=f)
                hip = a.arm.pose.bones["hip"]
                hip.location = [rng.uniform(-0.1, 0.1) for _ in range(3)]
                hip.keyframe_insert("location", frame=f)
            for o in bpy.data.objects:
                o.select_set(o == a.arm)
            bpy.context.view_layer.objects.active = a.arm
            path = os.path.join(tmp, f"{kind}-own.bvh")
            bpy.ops.export_anim.bvh(filepath=path, frame_start=first, frame_end=first + n - 1)  # metres, Z up
            own, _w = mo.load_motion(bpy.context, path)
            m = mo.match_bones(own, b.arm)
            r = mo.apply_motion(bpy.context, own, b.arm)
            worst_rot = worst_pos = 0.0
            worst_bone = None
            for f in range(first, first + n):
                scene.frame_set(f)
                for name in b.bones:
                    e = angle(a.world(name), b.world(name))
                    if e > worst_rot:
                        worst_rot, worst_bone = e, name
                worst_pos = max(worst_pos, (a.head("hip") - b.head("hip")).length * 100.0)
            info[f"{kind}_round_trip"] = {"worst_deg": worst_rot, "bone": worst_bone, "hip_cm": worst_pos,
                                          "matched": len(m["map"]), "bones": len(b.bones),
                                          "facing_turn_deg": r["facing_turn_deg"], "scale": r["scale"]}
            checks[f"{kind}_round_trip"] = len(m["map"]) == len(b.bones) and worst_rot <= TOL_DEG and \
                worst_pos <= 1e-3
        # Ropeway's Rigify rig: the keys go onto its controls (plan item 10.4's transfer and its FK measure)
        rigify_rig = importlib.import_module(_ext.MODULE + ".rigify_rig")
        fx = Fixture(importer, tmp, "genesis9", "rigify")
        added = rigify_rig.add_rigify(bpy.context, fx.arm)
        bpy.ops.object.mode_set(mode="OBJECT")
        m = mo.match_bones(source, fx.arm)
        r = mo.apply_motion(bpy.context, source, fx.arm)
        rr = r.get("rigify") or {}
        ref, _meta = reference(fx, skeleton, motion, mo.mapping_of(source, fx.arm))
        w = measure(fx, ref, r["first"], [])  # the Daz bones as the controls now pose them
        info["rigify"] = {"rig": added["rig"], "frames": rr.get("frames"), "controls": rr.get("controls"),
                          "fk_error_cm": rr.get("fk_error_cm"), "fk_error_where": rr.get("fk_error_where"),
                          "muted_native_curves": rr.get("muted_native_curves"), "worst": w}
        checks["rigify_transfer"] = rr.get("frames") == len(motion) and rr.get("fk_error_cm", 1.0) <= 1e-3 and \
            w["orientation_deg"] <= TOL_DEG and w["hip_cm"] <= 1e-3
        # time: 30 s at 30 fps onto Genesis 9
        long_motion = synth.random_motion(skeleton, rng, frames=30 * FPS)
        p = os.path.join(tmp, "long.bvh")
        write_bvh(p, skeleton, long_motion)
        fx = Fixture(importer, tmp, "genesis9", "time")
        long_src, _w = mo.load_motion(bpy.context, p)
        mo.match_bones(long_src, fx.arm)
        r = mo.apply_motion(bpy.context, long_src, fx.arm)
        info["time_30s_30fps"] = {"frames": r["frames"], "seconds": round(r["seconds"], 2)}
        checks["time_frames"] = r["frames"] == 30 * FPS
    _ext.finish(args, checks, info)


main()
