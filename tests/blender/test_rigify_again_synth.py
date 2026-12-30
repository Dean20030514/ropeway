# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 117 on generated data: a figure that had a Rigify control rig before, whatever happens to it next.

1. Animation again: the figure's keys go onto the controls, then the transfer is done once more, and then other keys are
   written on the Daz bones as a motion writes them (capture.write_keys) and transferred: each time the figure plays what
   the Daz bones' keys say. With the rig deleted the keys written on the Daz bones show.
2. Rig deleted and added again, by the figure at a pose and by one with keys: the figure stays where it was.
3. Names: the control rig and the Daz armature are called something else, another figure takes the old name, and both are
   duplicated: each rig still finds its own figure and each figure its own rig, and a pose update shows on the figure.
4. Keys on channels the rig does not take over (Genesis 8: a limb's scale) and a pose: the pose goes onto the controls.
5. A figure scaled in Daz Studio (0.9), Genesis 9 and 8: the rig added at that scale takes the pose and gives it back
   (bake_to_daz), and a pose update that changes the scale keeps the hands' and feet's controls at the hands and feet.

Run: cargo xtask blender-run --version all tests/blender/test_rigify_again_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import math
import os
import random
import sys
import tempfile

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import displacement, evaluated_vertices  # noqa: E402
from dbb_format import package, pose  # noqa: E402

TOL_CM = 1e-3  # as the transfer's own FK error (test_retarget_synth.py "rigify_transfer")
FRAMES = (1, 3, 6)
SCALE = 0.9
ARM = {"genesis9": "l_upperarm", "genesis38": "lShldrBend"}
LEG = {"genesis9": "l_thigh", "genesis38": "lThighBend"}
ENDS = {"genesis9": (("hand_fk.L", "l_hand"), ("foot_fk.R", "r_foot")),
        "genesis38": (("hand_fk.L", "lHand"), ("foot_fk.R", "rFoot"))}


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def write(tmp, name, made):
    folder = os.path.join(tmp, name)
    package.write_package(folder, *made)
    return folder


def activate(obj):
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


class Person:
    """A generated person in an empty scene (or beside what is there)."""

    def __init__(self, folder, kind="genesis9", fresh=True):
        if fresh:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        addon_utils.enable("rigify", default_set=True)
        self.rr, self.kind = module("rigify_rig"), kind
        r = self.importer.import_package(folder, bpy.context)
        rid = next(iter(r["armatures"]))
        self.arm, self.mesh = bpy.data.objects[r["armatures"][rid]], bpy.data.objects[r["objects"][rid]["object"]]

    def add(self):
        activate(self.mesh)
        assert bpy.ops.object.dbb_add_rigify() == {"FINISHED"}
        activate(self.mesh)
        return self.rr.control_rig(self.arm)

    def forget(self):
        """The control rig and its metarig deleted, as a user does."""
        rig = self.rr.control_rig(self.arm)
        for o in (self.rr.metarig_of(rig), rig):
            bpy.data.objects.remove(o)
        bpy.context.view_layer.update()

    def shown(self, frames=FRAMES):
        out = {}
        for f in frames:
            bpy.context.scene.frame_set(f)
            out[f] = evaluated_vertices(self.mesh)
        return out

    def pose(self, seed, amplitude=25):
        """Random turns of an arm and a leg on the Daz bones."""
        rng = random.Random(seed)
        for n in (ARM[self.kind], LEG[self.kind]):
            pb = self.arm.pose.bones[n]
            free = "xz" if n.endswith("Bend") else "xyz"
            pb.rotation_euler = [math.radians(rng.uniform(-amplitude, amplitude)) if a in free else 0.0 for a in "xyz"]
        bpy.context.view_layer.update()

    def move(self, seed):
        """Keys on the Daz bones as a motion file's: an arm and a leg turned another way at each frame."""
        capture, rng = module("capture"), random.Random(seed)
        frames = list(range(FRAMES[0], FRAMES[-1] + 1))
        for n in (ARM[self.kind], LEG[self.kind]):
            for i in range(3):
                values = [math.radians(rng.uniform(-30, 30)) for _ in frames]
                capture.write_keys(self.arm, f'pose.bones["{n}"].rotation_euler', i, frames, values)


def off(a, b):
    return max(displacement(a[f], b[f]) for f in a)


def range_of(a):
    """How far the animation moves the mesh (cm): a still one is no animation."""
    first = a[FRAMES[0]]
    return max(displacement(first, v) for v in a.values())


def shown_in_daz(record):
    """The figure `record` with its bones' world matrices as its channels and its own world matrix put them."""
    world = pose.world_matrices(record["skeleton"], record["pose"], record["world_matrix"])
    for p in record["pose"]:
        p["world_matrix"] = [list(row) for row in world[p["bone"]]]


def again(tmp, checks, info):
    folder = write(tmp, "animated", synth.genesis_person_package("genesis9"))
    want = {}
    for seed in (1, 2):
        p = Person(folder)
        p.move(seed)
        want[seed] = p.shown()
    info["moves_cm"] = {k: range_of(v) for k, v in want.items()}
    checks["moves"] = min(info["moves_cm"].values()) > 5.0 and off(want[1], want[2]) > 5.0

    p = Person(folder)
    p.move(1)
    p.add()
    err = {"taken": off(p.shown(), want[1])}
    activate(p.mesh)
    try:
        bpy.ops.object.dbb_rigify_transfer()
    except RuntimeError as e:  # refused is right too, as long as the controls keep what they have
        info["transferred_twice"] = str(e)
    err["transferred_twice"] = off(p.shown(), want[1])
    p.move(2)
    p.rr.transfer_animation(bpy.context, p.arm)
    err["second_motion"] = off(p.shown(), want[2])
    p.forget()
    p.move(1)
    err["without_the_rig"] = off(p.shown(), want[1])

    # a curve the user muted stays silent, and a transfer that fails leaves every curve as it was
    p = Person(folder)
    p.move(1)
    p.rr._curves(p.arm)[0].mute = True
    want = p.shown()
    p.add()
    p.rr.transfer_animation(bpy.context, p.arm)
    err["muted_by_the_user"] = off(p.shown(), want)
    p.move(2)
    p.rr._curves(p.arm)[3].mute = True  # as the first transfer left it: woken, then put back
    before, place = [fc.mute for fc in p.rr._curves(p.arm)], p.rr._Matcher.place

    def planted(*_args):
        raise RuntimeError("planted")

    p.rr._Matcher.place = planted
    try:
        p.rr.transfer_animation(bpy.context, p.arm)
    except RuntimeError:
        checks["again_failed_leaves_the_curves"] = before == [fc.mute for fc in p.rr._curves(p.arm)] and True in before
    p.rr._Matcher.place = place
    info["again_cm"] = err
    checks.update({f"again_{k}": v < TOL_CM for k, v in err.items()})


def added_again(tmp, checks, info):
    folder = write(tmp, "added", synth.genesis_person_package("genesis9"))
    err = {}
    for case in ("posed", "animated"):
        p = Person(folder)
        rest = p.shown((1,))
        if case == "posed":
            p.pose(3)
        else:
            p.move(3)
        want = p.shown()
        p.add()
        first = off(p.shown(), want)
        p.forget()
        alone = off(p.shown(), want) if case == "posed" else None  # the Daz bones' own keys stay muted
        p.add()
        err[case] = {"first": first, "alone": alone, "again": off(p.shown(), want),
                     "differs_cm": displacement(rest[1], want[FRAMES[-1]])}
        stale = [c.name for pb in p.arm.pose.bones for c in pb.constraints
                 if c.name.startswith(p.rr.CONSTRAINT) and c.target is None]
        err[case]["stale"] = len(stale)
        checks[f"added_again_{case}"] = err[case]["again"] < TOL_CM and not stale
        checks[f"added_again_{case}_means_something"] = first < TOL_CM and not (alone or 0.0) > TOL_CM and \
            err[case]["differs_cm"] > 5.0
    info["added_again_cm"] = err


def failed(tmp, checks, info):
    """Rigify fails while the figure still follows a rig that was deleted in the 3D viewport: everything is as it was (root
    plan item 134). Then it works, and the new rig has the deleted one's names."""
    p = Person(write(tmp, "failed", synth.genesis_person_package("genesis9")))
    p.pose(3)
    rig = p.add()
    named = sorted((o.name, o.data.name) for o in bpy.data.objects if o.type == "ARMATURE")
    meta = p.rr.metarig_of(rig)
    activate(rig)
    meta.hide_set(False)
    meta.select_set(True)
    bpy.ops.object.delete()
    bpy.context.view_layer.update()

    def state():
        return [(pb.name, c.name, c.target and c.target.name, c.subtarget) for pb in p.arm.pose.bones for c in pb.constraints
                if c.name.startswith(p.rr.CONSTRAINT)], \
            sorted((o.name, o.data.name) for o in bpy.data.objects if o.type == "ARMATURE"), p.shown((1,))
    was, real = state(), p.rr.generate

    def planted(context, made):
        real(context, made)
        raise p.rr.RigifyError("planted")

    p.rr.generate = planted
    activate(p.mesh)
    try:
        bpy.ops.object.dbb_add_rigify()
        said = ""
    except RuntimeError as e:
        said = str(e)
    finally:
        p.rr.generate = real
    now = state()
    info["failed"] = {"said": said, "bound": len(was[0]), "armatures": [was[1], now[1]], "off_cm": off(now[2], was[2])}
    checks["failed_says_why"] = "planted" in said
    checks["failed_leaves_the_binding"] = len(was[0]) > 20 and now[0] == was[0] and off(now[2], was[2]) < TOL_CM
    checks["failed_leaves_the_names"] = now[1] == was[1] and set(was[1]) < set(named)  # the metarig is deleted
    p.add()
    checks["then_the_names_are_the_new_ones"] = state()[1] == named


def deleted(tmp, checks, info):
    """The rig deleted in the 3D viewport. Rigify's metarig points at its rig, a real user, so X takes the rig out of the
    scene but not out of the file, where the constraints go on reading it."""
    made = synth.genesis_person_package("genesis9")
    folder = write(tmp, "deleted", made)
    update = copy.deepcopy(made)
    record = next(iter(update[1].values()))
    next(c for c in record["pose"] if c["bone"] == ARM["genesis9"])["rotation"] = [0.0, 0.0, 35.0]
    shown_in_daz(record)
    update = write(tmp, "deleted-pose", synth.pose_update_package(*update))
    p = Person(folder)
    p.importer.import_package(update, bpy.context)
    updated = p.shown((1,))
    for case, both, for_good in (("x", False, False), ("x_both", True, False), ("shift_x", False, True)):
        out = info.setdefault("deleted", {})[case] = {}
        found = {}

        def gone(pose_first=True):
            p = Person(folder)
            if pose_first:
                p.pose(3)
            want = p.shown((1,))
            rig = p.add()
            meta, name = p.rr.metarig_of(rig), rig.name
            activate(rig)
            if both:
                meta.hide_set(False)
                meta.select_set(True)
            bpy.ops.object.delete(use_global=for_good)
            bpy.context.view_layer.update()
            assert name not in bpy.context.scene.objects
            out["in_the_file"] = name in bpy.data.objects
            return p, want

        p, want = gone()
        activate(p.mesh)
        found["offered"] = p.rr.control_rig(p.arm) is None and not p.rr.check(p.arm)
        try:
            p.add()
            out["again_cm"] = off(p.shown((1,)), want)
            rigs = [o.name for o in bpy.data.objects if o.type == "ARMATURE" and o is not p.arm]
            out["armatures"] = sorted(rigs)
            found["added_again"] = out["again_cm"] < TOL_CM and len(rigs) == 2
        except Exception as e:  # noqa: BLE001
            out["again"], found["added_again"] = f"{type(e).__name__}: {e}", False

        p, _want = gone(pose_first=False)
        try:
            r = p.importer.import_package(update, bpy.context)
            out["update_cm"], out["update_warnings"] = off(p.shown((1,)), updated), r["warnings"]
            found["takes_a_pose"] = out["update_cm"] < TOL_CM
        except Exception as e:  # noqa: BLE001
            out["update"], found["takes_a_pose"] = f"{type(e).__name__}: {e}", False

        p, _want = gone()
        out["locked"] = bool(p.importer.shape_lock(p.arm))
        activate(p.mesh)
        if bpy.ops.object.dbb_reset_sliders.poll():
            bpy.ops.object.dbb_reset_sliders()
            found["reset_unlocks"] = not p.importer.shape_lock(p.arm)
        checks.update({f"deleted_{case}_{k}": bool(v) for k, v in found.items()})


def out_of_reach(tmp, checks, info):
    """The rig in a collection switched off in the view layer: it still poses the figure, but no pose can go onto it."""
    made = synth.genesis_person_package("genesis9")
    p = Person(write(tmp, "reach", made))
    rig = p.add()
    away = bpy.data.collections.new("Away")
    bpy.context.scene.collection.children.link(away)
    for c in list(rig.users_collection):
        c.objects.unlink(rig)
    away.objects.link(rig)
    bpy.context.view_layer.layer_collection.children["Away"].exclude = True
    r = p.importer.import_package(write(tmp, "reach-pose", synth.pose_update_package(*made)), bpy.context)
    info["out_of_reach"] = r["warnings"]
    checks["out_of_reach_is_said"] = any("is not in this view layer" in w for w in r["warnings"]) and \
        p.rr.control_rig(p.arm) is rig


def copied_alone(tmp, checks, info):
    """Shift+D of the figure without its rig: the copy's constraints read the first one's rig, which is not its own."""
    p = Person(write(tmp, "alone", synth.genesis_person_package("genesis9")))
    rig = p.add()
    for o in bpy.data.objects:
        o.select_set(o in (p.arm, p.mesh))
    before = set(bpy.data.objects)
    bpy.ops.object.duplicate()
    arm2 = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    figure = module("importer").daz_rig
    checks["copied_alone_the_rig_keeps_its_figure"] = figure(rig, bool) is p.arm and p.rr.control_rig(p.arm) is rig
    checks["copied_alone_has_no_rig"] = p.rr.control_rig(arm2) is None
    p.arm.name = "Anna"  # neither has the name the rig knows: the first by name is the original
    arm2.name = "Anna.001"
    checks["copied_alone_and_renamed"] = figure(rig, bool) is p.arm and p.rr.control_rig(arm2) is None
    activate(arm2)
    checks["copied_alone_takes_a_rig"] = bpy.ops.object.dbb_add_rigify() == {"FINISHED"} and \
        p.rr.control_rig(arm2) not in (None, rig) and p.rr.control_rig(p.arm) is rig


def names(tmp, checks, info):
    made = synth.genesis_person_package("genesis9")
    folder = write(tmp, "names", made)
    update = copy.deepcopy(made)
    record = next(iter(update[1].values()))
    channel = next(c for c in record["pose"] if c["bone"] == ARM["genesis9"])
    channel["rotation"] = [0.0, 0.0, 35.0]
    shown_in_daz(record)
    update = write(tmp, "names-pose", synth.pose_update_package(*update))
    p = Person(folder)
    p.importer.import_package(update, bpy.context)
    want = p.shown((1,))

    figure = module("importer").daz_rig
    parts = module("exporter").figure_parts
    p = Person(folder)
    rig = p.add()
    still = p.shown((1,))
    rig.name = "Anna's controls"
    checks["renamed_rig_found"] = p.rr.control_rig(p.arm) is rig and any("already has" in t for t in p.rr.check(p.arm))
    r = p.importer.import_package(update, bpy.context)
    info["renamed_rig"] = {"off_cm": off(p.shown((1,)), want), "pose_cm": off(still, want), "warnings": r["warnings"]}
    checks["renamed_rig_takes_the_pose"] = info["renamed_rig"]["off_cm"] < TOL_CM and info["renamed_rig"]["pose_cm"] > 5.0

    old = p.arm.name
    p.arm.name = "Anna"
    second = Person(folder, fresh=False)
    info["second"] = [old, second.arm.name]
    checks["another_took_the_name"] = second.arm.name == old
    checks["renamed_figure_found"] = figure(rig, bool) is p.arm and parts(rig)[1] is p.arm
    checks["second_has_no_rig"] = p.rr.control_rig(second.arm) is None

    # Shift+D of the figure and its rig
    for o in bpy.data.objects:
        o.select_set(False)
    for o in (p.arm, p.mesh, rig):
        o.select_set(True)
    before = set(bpy.data.objects)
    bpy.ops.object.duplicate()
    new = [o for o in bpy.data.objects if o not in before]
    arm2 = next(o for o in new if o.type == "ARMATURE" and "dbb_id" in o)
    rig2 = next(o for o in new if o.type == "ARMATURE" and o is not arm2)
    info["duplicates"] = sorted(o.name for o in new)
    checks["duplicate_finds_its_own"] = p.rr.control_rig(arm2) is rig2 and figure(rig2, bool) is arm2 and \
        parts(rig2)[1] is arm2
    checks["original_keeps_its_own"] = p.rr.control_rig(p.arm) is rig and figure(rig, bool) is p.arm


def not_taken_over(tmp, checks, info):
    p = Person(write(tmp, "older", synth.genesis_person_package("genesis38")), "genesis38")
    foot = p.arm.pose.bones["rThighBend"]
    for f, y in ((1, 1.0), (6, 1.1)):
        foot.scale[1] = y
        foot.keyframe_insert("scale", index=1, frame=f)
    p.pose(5)
    want = p.shown((1,))
    p.add()
    err = off(p.shown((1,)), want)
    info["not_taken_over"] = {"off_cm": err, "has_animation": p.rr.has_animation(p.arm)}
    checks["pose_beside_other_keys"] = err < TOL_CM


def scaled(made, factor):
    """The package `made` with the figure's scale at `factor`."""
    manifest, objects = copy.deepcopy(made)
    for o in objects.values():
        o["world_matrix"] = [[v * factor if j < 3 else v for j, v in enumerate(row)] if i < 3 else row
                             for i, row in enumerate(o["world_matrix"])]
        shown_in_daz(o)
    return manifest, objects


def scales(tmp, checks, info):
    found = {}
    for kind in ("genesis9", "genesis38"):
        made = synth.genesis_person_package(kind)
        whole, small = write(tmp, f"{kind}-1", made), write(tmp, f"{kind}-0.9", scaled(made, SCALE))
        update = write(tmp, f"{kind}-update", synth.pose_update_package(*scaled(made, SCALE)))

        def ends(p, rig):
            """How far (cm) the hand's and the foot's controls are from the Daz bones they turn."""
            bpy.context.view_layer.update()
            return max((rig.matrix_world @ rig.pose.bones[c].head - p.arm.matrix_world @ p.arm.pose.bones[b].head).length
                       * 100.0 for c, b in ENDS[kind])

        # added at 0.9
        p = Person(small, kind)
        height = [max(v[1] for v in evaluated_vertices(p.mesh)), None]
        p.pose(7)
        want = p.shown((1,))
        channels = {n: list(p.arm.pose.bones[n].rotation_euler) for n in (ARM[kind], LEG[kind])}
        rig = p.add()
        out = {"added_cm": off(p.shown((1,)), want), "ends_cm": ends(p, rig)}
        p.rr.bake_to_daz(bpy.context, p.arm)
        out["baked_cm"] = off(p.shown((1,)), want)
        out["baked_deg"] = max(math.degrees(abs(a - b)) for n, v in channels.items()
                               for a, b in zip(p.arm.pose.bones[n].rotation_euler, v))
        checks[f"{kind}_added_at_0.9"] = max(out["added_cm"], out["baked_cm"], out["ends_cm"]) < TOL_CM and \
            out["baked_deg"] < 0.01

        # made 0.9 afterwards
        p = Person(whole, kind)
        height[1] = max(v[1] for v in evaluated_vertices(p.mesh))
        rig = p.add()
        out["ends_before_cm"] = ends(p, rig)
        r = p.importer.import_package(update, bpy.context)
        q = p.shown((1,))
        out["ends_after_cm"], out["update_warnings"] = ends(p, rig), r["warnings"]
        out["heights_cm"] = height
        p = Person(small, kind)
        out["update_cm"] = off(q, p.shown((1,)))
        checks[f"{kind}_scale_matters"] = abs(height[0] / height[1] - SCALE) < 1e-4 and out["ends_before_cm"] < TOL_CM
        checks[f"{kind}_update_to_0.9"] = out["update_cm"] < TOL_CM and out["ends_after_cm"] < TOL_CM
        found[kind] = out
    info["scales"] = found


def main():
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-again-") as tmp:
        for part in (again, added_again, deleted, failed, out_of_reach, copied_alone, names, not_taken_over, scales):
            try:
                part(tmp, checks, info)
            except Exception as e:  # noqa: BLE001  (the other parts still say what they find)
                import traceback
                info[f"{part.__name__}_raised"] = traceback.format_exc()
                checks[f"{part.__name__}_ran"] = False
                print(e)
    _ext.finish(_ext.script_args(), checks, info)


main()
