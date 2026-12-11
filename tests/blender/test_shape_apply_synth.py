# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.2 acceptance 1 (21.2a), Blender side: the shape dialled in Blender applied to the rest pose.

Run: python -I tools/blender_run.py --version all tests/blender/test_shape_apply_synth.py
No Daz content involved: the shape figure of test_shape_sliders_synth.py (dbb_format.synth.shape_figure_package) with
its sleeve and mouth, sent at synth.SHAPE_OWN. A random shape v1 is dialled and applied ("Apply Shape to Rest Pose"):
- at v1, posed at random and at rest, the figure shows what it showed before (vertices) and what Daz shows (pose.py,
  bone heads and ends at the centres and ends of v1) within TOL_CM;
- its rest bones are where pose.py puts the centres and ends of v1 (REST_TOL_CM), and its rest bones (helpers too),
  rest meshes, armature world matrix, sliders and kept formulas are those of the figure sent from Daz at v1;
- other shapes v2 dialled after it show what Daz shows; Reset goes back to v1; applying v1 then v2 gives what
  applying v2 at once gives (and what Daz sends at v2); one undo step takes the apply back;
- an export would send the shape Daz does not have (a shape preset, plan item 21.2c); applying the shape Daz has
  leaves nothing to send;
- a pose update from Daz at the shape sent first is refused (the shape was applied in Blender), one at v1 is taken;
- an object parented to a bone stays where it was;
- negative controls: helper bones not moved with their bones, the other shape keys not moved with the rest mesh, the
  base of the shape's morph not changed, the object parented to a bone not kept, the rest pose's bone channels not
  read (the eye's constant turn, which LookTall's base reads, as Genesis 9's BaseAnime eye morphs do): each is off.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import bone_error, evaluated_vertices, max_error  # noqa: E402
from dbb_format import axes, package, sliders, synth  # noqa: E402

TOL_CM = 2e-4  # as plan item 21.1 acceptance 1 (single precision, plan.md "已答复" 31)
REST_TOL_CM = 1e-4  # rest bones and rest meshes against pose.py and against the figure sent at the shape
RED = 100 * TOL_CM  # a negative control is off by more than this
COMBOS = 10
BONES = ("hip", "spine", "head", "jaw", "eye")
REST = {"rotation": {b: [0.0, 0.0, 0.0] for b in BONES}, "hip": [0.0, 0.0, 0.0]}


def random_shape(rng):
    return {synth.TALL: rng.uniform(-1.0, 1.0), synth.HEAD_SIZE: rng.uniform(-1.0, 1.0),
            synth.SIZE: rng.uniform(-1.0, 1.0)}


def random_pose(rng, amplitude=35.0):
    return {"rotation": {b: [rng.uniform(-amplitude, amplitude) for _ in range(3)] for b in BONES},
            "hip": [rng.uniform(-3.0, 3.0) for _ in range(3)]}


def cm(v):
    return list(axes.point_to_daz(tuple(v)))


def main():
    args = _ext.script_args()
    importer = _ext.install()
    shapes = importlib.import_module(_ext.MODULE + ".shapes")
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    checks, info = {}, {}
    _manifest, objects = synth.shape_figure_package()
    bones0 = {b["name"]: b for b in objects["ShapeFigure"]["skeleton"]}
    props = {cid: sliders.property_name(cid) for cid in synth.SHAPE_OWN}
    tmp = tempfile.mkdtemp(prefix="dbb-shape-apply-")
    rng = random.Random(2122)

    def load(own, name):
        folder = os.path.join(tmp, name)
        package.write_package(folder, *synth.shape_figure_package(own))
        r = importer.import_package(folder, bpy.context)
        return {"arm": bpy.data.objects[r["armatures"]["ShapeFigure"]], "warnings": r["warnings"],
                "collection": r["collection"],
                "meshes": {oid: bpy.data.objects[r["objects"][oid]["object"]]
                           for oid in ("ShapeFigure", "ShapeSleeve", "ShapeMouth")}}

    def remove(f):
        coll = bpy.data.collections[f["collection"]]
        for o in list(coll.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(coll)

    def put(f, shape, user):
        arm = f["arm"]
        for cid, v in shape.items():
            arm[props[cid]] = v
        for name, rot in user["rotation"].items():
            euler = [0.0, 0.0, 0.0]
            for k, a in enumerate("xyz"):
                idx, sign = importer.channel_map(bones0[name])[a]
                euler[idx] = sign * math.radians(rot[k])
            arm.pose.bones[name].rotation_euler = euler
        tmap = importer.translation_map(bones0["hip"])
        arm.pose.bones["hip"].location = [sum(tmap[i][k] * user["hip"][k] for k in range(3)) for i in range(3)]
        arm.update_tag()
        bpy.context.view_layer.update()

    def shown(f):
        return {oid: evaluated_vertices(o) for oid, o in f["meshes"].items()}

    def errors(f, shape, user, rest_shape):
        """What `f` shows against pose.py, its bones against the centres and ends of `rest_shape` (its rest)."""
        want, world = synth.shape_daz_vertices(objects, shape, user)
        put(f, shape, user)
        got = shown(f)
        out = {oid: max_error(got[oid], want[oid]) for oid in got}
        out["bones"] = bone_error(f["arm"], synth.shape_figure(rest_shape)["skeleton"], world, importer)
        return out

    def apply(f):
        with bpy.context.temp_override(active_object=f["arm"], object=f["arm"]):
            return bpy.ops.object.dbb_apply_shape()

    def rest_state(f):
        arm = f["arm"]
        state = {}
        for b in arm.data.bones:
            m = b.matrix_local
            state["bone " + b.name] = cm(b.head_local) + cm(b.tail_local) + [x * 100.0 for x in m.col[2][:3]]
        for oid, o in f["meshes"].items():
            ref = o.data.shape_keys.reference_key if o.data.shape_keys else None
            pts = ref.data if ref else o.data.vertices
            for kb in (o.data.shape_keys.key_blocks if o.data.shape_keys else []):
                state[f"key {oid} {kb.name}"] = [c for p in kb.data for c in cm(p.co)]
            state["mesh " + oid] = [c for p in pts for c in cm(p.co)]
        state["world"] = [x * 100.0 for row in arm.matrix_world for x in row]
        state["figure scale"] = [float(arm.get(importer.FIGURE_SCALE_SENT, 0.0))]
        state["sliders"] = [float(s["value"]) for s in arm["dbb_sliders"]]
        for oid, o in f["meshes"].items():
            kept = importer.kept_formulas(o)
            state["kept " + oid] = [x for b in kept["skeleton"] for x in b["center"] + b["end"]] + \
                [float(m.get("base", 0.0)) for m in kept["morphs"]] + \
                [float(c["value"]) for c in kept["controls"] if c.get("slider")]
        return state

    def hold(f):
        """An empty parented to the head bone, somewhere off it: (object, its world matrix now)."""
        e = bpy.data.objects.new("held", None)
        bpy.data.collections[f["collection"]].objects.link(e)
        e.parent, e.parent_type, e.parent_bone = f["arm"], "BONE", "head"
        bpy.context.view_layer.update()
        e.matrix_world = Matrix.Translation((0.05, -0.1, 1.7)) @ Matrix.Rotation(0.3, 4, "X")
        bpy.context.view_layer.update()
        return e, e.matrix_world.copy()

    def held_moved(held):
        bpy.context.view_layer.update()
        e, world = held
        return max(abs(a - b) for ra, rb in zip(e.matrix_world, world) for a, b in zip(ra, rb)) * 100.0

    def state_error(a, b):
        if sorted(a) != sorted(b):
            return float("inf"), sorted(set(a) ^ set(b))[:5]
        worst, where = 0.0, None
        for k in a:
            if len(a[k]) != len(b[k]):
                return float("inf"), [k]
            e = max((abs(x - y) for x, y in zip(a[k], b[k])), default=0.0)
            if e > worst:
                worst, where = e, k
        return worst, where

    # A: v1 dialled and applied
    f = load(None, "sent")
    checks["imported"] = not f["warnings"]
    v1, user = random_shape(rng), random_pose(rng)
    info["v1"] = v1
    before = errors(f, v1, user, synth.SHAPE_OWN)
    info["before_cm"] = before
    checks["before_as_daz"] = max(before.values()) < TOL_CM
    shown_before = shown(f)
    held = hold(f)
    checks["apply_finished"] = apply(f) == {"FINISHED"}
    after = errors(f, v1, user, v1)
    info["held_moved_cm"] = held_moved(held)
    checks["held_stays"] = info["held_moved_cm"] < TOL_CM
    info["after_cm"] = after
    checks["after_as_daz"] = max(after.values()) < TOL_CM
    shown_after = shown(f)
    info["after_vs_before_cm"] = max(max_error(shown_after[o], shown_before[o]) for o in shown_after)
    checks["after_as_before"] = info["after_vs_before_cm"] < TOL_CM
    info["rest_cm"] = errors(f, v1, REST, v1)
    checks["rest_as_daz"] = max(info["rest_cm"].values()) < TOL_CM
    # the rest bones where pose.py puts the centres and ends of v1
    worst = 0.0
    for b in synth.shape_figure(v1)["skeleton"]:
        head, tail = importer.bone_frame(b)[:2]
        bone = f["arm"].data.bones[b["name"]]
        worst = max(worst, max_error([cm(bone.head_local), cm(bone.tail_local)], [cm(head), cm(tail)]))
    info["rest_bones_cm"] = worst
    checks["rest_bones_at_v1"] = worst < REST_TOL_CM

    # B: what Daz sends at v1
    g = load(v1, "fresh-v1")
    info["same_as_sent_at_v1"] = state_error(rest_state(f), rest_state(g))  # by bone name and record id
    checks["same_as_sent_at_v1"] = info["same_as_sent_at_v1"][0] < REST_TOL_CM
    remove(g)

    # C: other shapes after it
    worst, off = 0.0, []
    for _ in range(COMBOS):
        v2, u2 = random_shape(rng), random_pose(rng)
        e = errors(f, v2, u2, v1)
        worst = max(worst, *e.values())
        if max(e.values()) >= TOL_CM:
            off.append({"shape": v2, "errors": e})
    info["other_shapes_cm"], info["other_shapes_off"] = worst, off
    checks["other_shapes_as_daz"] = worst < TOL_CM

    # D: Reset goes back to the applied shape
    with bpy.context.temp_override(active_object=f["arm"], object=f["arm"]):
        checks["reset_finished"] = bpy.ops.object.dbb_reset_sliders() == {"FINISHED"}
    checks["reset_to_v1"] = all(abs(f["arm"][props[c]] - v) < 1e-9 for c, v in v1.items())
    with bpy.context.temp_override(active_object=f["arm"], object=f["arm"]):
        checks["nothing_to_apply"] = shapes.why_not(f["arm"]) is not None and \
            not bpy.ops.object.dbb_apply_shape.poll()

    # E: Daz still has the shape sent: an export sends v1 in a shape preset (plan item 21.2c)
    _by_name, sent, _w = exporter.shape_values(f["arm"])
    checks["shape_preset_for_shape_not_in_daz"] = sorted(sent) == sorted(v1) and all(
        abs(sent[c] - v) < 1e-9 for c, v in v1.items())
    checks["daz_shape_kept"] = importer.daz_shape(f["arm"]) == {c: float(v) for c, v in synth.SHAPE_OWN.items()}

    # F: pose updates from Daz
    new_user = random_pose(rng)
    upd = os.path.join(tmp, "update-sent")
    package.write_package(upd, *synth.pose_update_package(*synth.shape_figure_package(user=new_user)))
    try:
        importer.import_package(upd, bpy.context)
        info["update_at_sent"] = "taken"
    except importer.ImportError_ as e:
        info["update_at_sent"] = str(e)
    checks["update_at_sent_refused"] = "applied in Blender" in info["update_at_sent"]
    upd = os.path.join(tmp, "update-v1")
    package.write_package(upd, *synth.pose_update_package(*synth.shape_figure_package(v1, new_user)))
    r = importer.import_package(upd, bpy.context)
    checks["update_at_v1_taken"] = r.get("update") == "pose" and not r["warnings"]
    info["update_warnings"] = r["warnings"]
    want, world = synth.shape_daz_vertices(objects, v1, new_user)
    bpy.context.view_layer.update()
    got = shown(f)
    info["update_at_v1_cm"] = max(max(max_error(got[o], want[o]) for o in got),
                                  bone_error(f["arm"], synth.shape_figure(v1)["skeleton"], world, importer))
    checks["update_at_v1_as_daz"] = info["update_at_v1_cm"] < TOL_CM

    # G: v1 then v2 is v2 at once, and what Daz sends at v2
    v2 = random_shape(rng)
    put(f, v2, REST)
    checks["apply_v2_finished"] = apply(f) == {"FINISHED"}
    h = load(v2, "fresh-v2")
    k = load(None, "direct")
    put(k, v2, REST)
    checks["apply_direct_finished"] = apply(k) == {"FINISHED"}
    put(f, v2, REST)
    put(h, v2, REST)
    info["v1_then_v2_vs_sent_at_v2"] = state_error(rest_state(f), rest_state(h))
    info["v2_vs_sent_at_v2"] = state_error(rest_state(k), rest_state(h))
    info["v1_then_v2_vs_v2"] = state_error(rest_state(f), rest_state(k))
    checks["v1_then_v2_as_sent_at_v2"] = info["v1_then_v2_vs_sent_at_v2"][0] < REST_TOL_CM
    checks["v2_as_sent_at_v2"] = info["v2_vs_sent_at_v2"][0] < REST_TOL_CM
    checks["v1_then_v2_as_v2"] = info["v1_then_v2_vs_v2"][0] < REST_TOL_CM
    remove(h)

    # H: applying the shape Daz has: Daz has the rest shape again
    put(k, synth.SHAPE_OWN, REST)
    checks["apply_back_finished"] = apply(k) == {"FINISHED"}
    checks["daz_shape_cleared"] = importer.DAZ_SHAPE not in k["arm"]
    checks["no_shape_preset_at_daz_shape"] = exporter.shape_values(k["arm"]) == ({}, {}, [])
    remove(k)
    remove(f)

    # I: one undo step
    u = load(None, "undo")
    names = {"arm": u["arm"].name, "meshes": {oid: o.name for oid, o in u["meshes"].items()}}
    put(u, v1, REST)
    start = rest_state(u)
    bpy.ops.ed.undo_push(message="dialled")
    checks["apply_undo_finished"] = apply(u) == {"FINISHED"}
    bpy.ops.ed.undo_push(message="Apply Shape to Rest Pose")
    changed = state_error(rest_state(u), start)[0] > RED
    info["undo"] = str(bpy.ops.ed.undo())
    bpy.context.view_layer.update()
    u = {"arm": bpy.data.objects[names["arm"]], "collection": u["collection"],
         "meshes": {oid: bpy.data.objects[n] for oid, n in names["meshes"].items()}}
    info["undone_vs_start"] = state_error(rest_state(u), start)
    checks["one_undo_step"] = changed and info["undone_vs_start"][0] == 0.0
    remove(u)

    # J: negative controls, each on the figure as sent with v1 applied
    far = {synth.TALL: -0.9, synth.HEAD_SIZE: 0.95, synth.SIZE: -0.6}

    def negative(label, patch, unpatch, measure):
        n = load(None, f"neg-{label}")
        put(n, v1, REST)
        patch(n)
        try:
            ok = apply(n) == {"FINISHED"}
        finally:
            unpatch(n)
        e = measure(n)
        info[f"negative_{label}_cm"] = e
        checks[f"negative_{label}"] = ok and e > RED
        remove(n)

    def against_sent(n):
        fresh = load(v1, "neg-fresh")
        e = state_error(rest_state(n), rest_state(fresh))[0]
        remove(fresh)
        return e

    real_place = importer.place_helper
    negative("helpers_not_moved", lambda n: setattr(importer, "place_helper", lambda *a: None),
             lambda n: setattr(importer, "place_helper", real_place), against_sent)
    real_shift = shapes.shift_rest

    def shift_reference_only(obj, bases):
        keys = obj.data.shape_keys
        saved = {kb.name: [p.co.copy() for p in kb.data] for kb in keys.key_blocks[1:]} if keys else {}
        out = real_shift(obj, bases)
        for kb in (keys.key_blocks[1:] if keys else []):
            for p, co in zip(kb.data, saved[kb.name]):
                p.co = co
        return out

    negative("other_keys_not_moved", lambda n: setattr(shapes, "shift_rest", shift_reference_only),
             lambda n: setattr(shapes, "shift_rest", real_shift),
             lambda n: max(errors(n, far, user, v1).values()))
    saved = {}

    def keep_base(n):
        fc = n["meshes"]["ShapeFigure"].data.shape_keys.animation_data.drivers.find('key_blocks["TallShape"].value')
        saved["expression"] = fc.driver.expression

    def old_base(n):
        fc = n["meshes"]["ShapeFigure"].data.shape_keys.animation_data.drivers.find('key_blocks["TallShape"].value')
        info["base_expressions"] = [saved["expression"], fc.driver.expression]
        fc.driver.expression = saved["expression"]

    negative("base_not_changed", keep_base, old_base, lambda n: max(errors(n, v1, user, v1).values()))
    real_children = shapes._bone_children

    def hold_unkept(n):
        saved["held"] = hold(n)
        shapes._bone_children = lambda rig: []

    negative("held_not_kept", hold_unkept, lambda n: setattr(shapes, "_bone_children", real_children),
             lambda n: held_moved(saved["held"]))
    real_rest = shapes._rest_values

    def rest_without_channels(chain, shape):  # bone sources read 0, the eye's turn left out of LookTall's base
        return real_rest([dict(k, offset_channels=[], driven_channels=[]) for k in chain], shape)

    negative("rest_channels_not_read", lambda n: setattr(shapes, "_rest_values", rest_without_channels),
             lambda n: setattr(shapes, "_rest_values", real_rest), against_sent)

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
