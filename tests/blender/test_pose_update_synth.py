# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 14.2 on generated data: pose updates (spec/FORMAT.md "Pose updates") of figures already in the scene.

- Poses: the cube figure with its sliders and shirt imported whole, then 3 pose updates one after the other; after each
  the figure and the shirt are where a whole import of the same pose puts them (1e-5 cm), the sliders have its
  values, and nothing was imported (same objects, one armature). A driven channel with an own part (tip's twist) is
  driven anew by the update, as a whole import of that pose drives it, and back without it.
- Animation: an update with the cube figure's animation, onto the figure imported without animation, plays as a whole
  import of the animated package (its morph channel left out: an update carries no morphs) at 5 frames; onto the
  figure imported with that animation, the update's keys go into a new action with a slot of its own and the old
  action is kept. A pose update onto the animated figure sets its action and its shape keys' action aside (kept);
  one undo step (as link.py pushes it) takes the update back, actions included.
- Bones and sliders the armature lacks are left out and reported with their number and names.
- Refused, nothing changed: no such figure in the scene; a figure whose rest shape changed (0.002 cm); two figures
  that fit and none selected (with one selected, that one). Negative control: with the identity check taken out
  (importer._fit_problem) the changed figure is posed.
- Ropeway's Rigify rig: the stick person with its shirt and Rigify controls takes 3 random poses and an animation as
  whole imports without Rigify show them (1e-4 cm, float32 at human size, as in test_rigify_attach_synth.py); the
  pose goes onto the controls (match_pose), the animation is baked onto them (transfer_animation) into a new action.
  The random poses leave the hands' metacarpals, thumbs and first segments at rest (person_rotations;
  test_rigify_hands_synth.py turns them). Negative control: the pose put on the Daz bones only does not show.

Run: cargo xtask blender-run --version all tests/blender/test_pose_update_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import os
import random
import sys
import tempfile

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error, pose_matrices  # noqa: E402
from dbb_format import animation, package, sliders  # noqa: E402

TOL_CM = 1e-5
# float32 at the end of the deepest chain (test_rigify_hands_synth.py RANDOM_TOL_CM): plan item 17.4's finger twist
# constraints add steps there, and the animation went from 9.54e-5 to 1.07e-4 cm (Blender 5.3.1; the hands at rest)
RIGIFY_TOL_CM = 2e-4
POSE_FRAMES = (2, 9, 12)  # cube_frame() poses sent one after the other
CHECK_FRAMES = (0, 3, 6, 9, 12)
CUBE_BONES = [b["name"] for b in synth.cube_figure()["skeleton"]]
PERSON_BONES = [b["name"] for b in synth.person_figure()["skeleton"]]
AMPLITUDES = (10, 20, 35)  # degrees: the person's random poses
PERSON_FRAMES = 4
TIP_TWIST = 25.0  # degrees: the user's own part of tip's driven X rotation


def fresh(rigify=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    if rigify:
        addon_utils.enable("rigify", default_set=True)
    return importer


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def armatures():
    return [o for o in bpy.data.objects if o.type == "ARMATURE"]


def parts(r, fig_id, shirt_id):
    """(armature, figure mesh, shirt mesh) of a whole import's result."""
    return (bpy.data.objects[r["armatures"][fig_id]], bpy.data.objects[r["objects"][fig_id]["object"]],
            bpy.data.objects[r["objects"][shirt_id]["object"]])


SLIDERS = [sliders.property_name(c["id"]) for c in synth.cube_figure(sliders=True)["controls"] if c["slider"]]


def slider_values(arm):
    return {k: float(arm[k]) for k in SLIDERS if k in arm}


def matrices_error(a, b):
    return max(abs(x - y) for n in a for ra, rb in zip(a[n], b[n]) for x, y in zip(ra, rb))


def without_morph_channels(manifest, objects):
    objects = copy.deepcopy(objects)
    for o in objects.values():
        if o.get("animation"):
            o["animation"]["channels"] = [c for c in o["animation"]["channels"] if "morph" not in c]
    return manifest, objects


def at_frames(objs, frames):
    out = {}
    for f in frames:
        bpy.context.scene.frame_set(f)
        out[f] = [evaluated_vertices(o) for o in objs]
    return out


def frames_error(a, b):
    return max(max_error(x, y) for f in a for x, y in zip(a[f], b[f]))


def person_rotations(seed, amplitude):
    """Random Daz rotations of every bone but the hip and the hands' metacarpals, thumbs and first segments (left at
    rest here: before plan item 17.4 Ropeway's Rigify rig could not take their poses; test_rigify_hands_synth.py turns
    every hand bone now)."""
    rng = random.Random(seed)
    return {n: [rng.uniform(-amplitude, amplitude) for _ in range(3)] for n in PERSON_BONES
            if n != "hip" and not n.endswith(("thumb1", "metacarpal", "index1", "mid1", "ring1", "pinky1"))}


def person_animated():
    """The stick person with its shirt, animated: PERSON_FRAMES random poses of every bone, the package at the first."""
    rotations = [person_rotations(2400 + k, 25) for k in range(PERSON_FRAMES)]
    manifest, objects = synth.person_package(shirt=True, rotations=rotations[0])
    fig = objects["StickPerson"]
    static = animation.pose_properties(fig["pose"])
    per_frame = [animation.pose_properties(synth.person_figure(r)["pose"]) for r in rotations]
    fig["animation"] = {"world_matrices": [fig["world_matrix"]], "channels": animation.to_channels(static, per_frame)}
    manifest["timeline"] = {"fps": 24.0, "start_frame": 0, "frame_count": PERSON_FRAMES, "current_frame": 0}
    return manifest, objects


def refused(importer, folder, text):
    """(refused with `text`, the message)."""
    try:
        importer.import_package(folder, bpy.context)
    except importer.ImportError_ as e:
        return text in str(e), str(e)
    return False, "not refused"


def cube_checks(tmp, checks, info):
    base = write(tmp, "base", *synth.cube_figure_package(sliders=True, shirt=True))

    # references: whole imports of each pose
    refs = {}
    for f in POSE_FRAMES:
        importer = fresh()
        arm, cube, shirt = parts(importer.import_package(write(tmp, f"posed{f}", *synth.cube_posed_package(f)),
                                                         bpy.context), "CubeFigure", "CubeShirt")
        refs[f] = {"cube": evaluated_vertices(cube), "shirt": evaluated_vertices(shirt),
                   "bones": pose_matrices(arm, CUBE_BONES), "sliders": slider_values(arm)}
    updates = {f: write(tmp, f"update{f}", *synth.pose_update_package(*synth.cube_posed_package(f)))
               for f in POSE_FRAMES}

    # 3 poses one after the other onto the figure imported whole
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    names = sorted(o.name for o in bpy.data.objects)
    for f in POSE_FRAMES:
        r = importer.import_package(updates[f], bpy.context)
        err = max(max_error(evaluated_vertices(cube), refs[f]["cube"]),
                  max_error(evaluated_vertices(shirt), refs[f]["shirt"]))
        got = slider_values(arm)
        info[f"pose{f}"] = {"error_cm": err, "updated": r["objects"]["CubeFigure"].get("updated"),
                            "warnings": r["warnings"]}
        checks[f"pose{f}_as_whole"] = err < TOL_CM and not r["warnings"]
        checks[f"pose{f}_sliders"] = got.keys() == refs[f]["sliders"].keys() and all(
            abs(got[k] - refs[f]["sliders"][k]) < 1e-6 for k in got) and len(got) == 2
        checks[f"pose{f}_nothing_imported"] = sorted(o.name for o in bpy.data.objects) == names and \
            armatures() == [arm] and r["update"] == "pose" and r["armatures"] == {} and \
            r["objects"]["CubeFigure"]["updated"]["armature"] == arm.name and list(r["objects"]) == ["CubeFigure"]
    moved = max_error(refs[POSE_FRAMES[0]]["cube"], refs[POSE_FRAMES[-1]]["cube"])
    info["poses_differ_cm"] = moved
    checks["poses_differ"] = moved > 1.0

    # a driven channel with an own part (tip:XRotate: the user's twist plus what upper's bend gives, as Genesis 9's
    # twist bones, eyelids and pectorals): the update drives it anew, then without the own part again
    twisted = synth.cube_posed_package(9, tip_twist=TIP_TWIST)
    importer = fresh()
    _arm, cube_t, shirt_t = parts(importer.import_package(write(tmp, "posed9-twist", *twisted), bpy.context),
                                  "CubeFigure", "CubeShirt")
    want = (evaluated_vertices(cube_t), evaluated_vertices(shirt_t))
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    importer.import_package(write(tmp, "update9-twist", *synth.pose_update_package(*twisted)), bpy.context)
    err = max(max_error(evaluated_vertices(cube), want[0]), max_error(evaluated_vertices(shirt), want[1]))
    importer.import_package(updates[9], bpy.context)
    back = max(max_error(evaluated_vertices(cube), refs[9]["cube"]), max_error(evaluated_vertices(shirt), refs[9]["shirt"]))
    twist = max(max_error(want[0], refs[9]["cube"]), max_error(want[1], refs[9]["shirt"]))  # the shirt's top
    info["driven_own_part"] = {"error_cm": err, "back_error_cm": back, "twist_moves_cm": twist}
    checks["driven_own_part_as_whole"] = err < TOL_CM and back < TOL_CM and twist > 0.1

    # animation onto the figure imported without it, against a whole import of the animated package
    animated = synth.cube_figure_package(sliders=True, animated=True, shirt=True)
    ref_anim = write(tmp, "animated", *without_morph_channels(*animated))
    anim_update = write(tmp, "update-anim", *synth.pose_update_package(*animated))
    importer = fresh()
    arm_r, cube_r, shirt_r = parts(importer.import_package(ref_anim, bpy.context), "CubeFigure", "CubeShirt")
    want = at_frames([cube_r, shirt_r], CHECK_FRAMES)
    # ... and the same update onto that animated import: a new action, the old one kept
    old = arm_r.animation_data.action
    r = importer.import_package(anim_update, bpy.context)
    upd = r["objects"]["CubeFigure"]["updated"]
    ad = arm_r.animation_data
    info["onto_animated"] = upd
    checks["new_action_old_kept"] = ad.action is not old and ad.action.name == upd["action"] and \
        upd["previous_action"] == old.name and old.use_fake_user and bpy.data.actions.get(old.name) is old
    checks["new_action_own_slot"] = ad.action_slot is not None and ad.action_slot in list(ad.action.slots) and \
        len(ad.action.slots) == 1 and upd["keys"] > 0
    err = frames_error(at_frames([cube_r, shirt_r], CHECK_FRAMES), want)
    info["onto_animated_error_cm"] = err
    checks["onto_animated_plays_as_whole"] = err < TOL_CM

    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    r = importer.import_package(anim_update, bpy.context)
    err = frames_error(at_frames([cube, shirt], CHECK_FRAMES), want)
    info["animation"] = {"error_cm": err, "updated": r["objects"]["CubeFigure"]["updated"], "warnings": r["warnings"]}
    checks["animation_as_whole"] = err < TOL_CM and r["objects"]["CubeFigure"]["updated"]["previous_action"] is None
    spread = frames_error({0: want[CHECK_FRAMES[0]]}, {0: want[CHECK_FRAMES[-1]]})
    checks["animation_moves"] = spread > 1.0

    # a pose onto the animated figure: its action and its shape keys' set aside, kept
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(write(tmp, "animated-all", *animated), bpy.context),
                             "CubeFigure", "CubeShirt")
    old = arm.animation_data.action
    old_keys = cube.data.shape_keys.animation_data.action
    r = importer.import_package(updates[9], bpy.context)
    upd = r["objects"]["CubeFigure"]["updated"]
    info["set_aside"] = {"updated": upd, "warnings": r["warnings"]}
    checks["set_aside_kept"] = arm.animation_data.action is None and old.use_fake_user and old_keys is not None and \
        cube.data.shape_keys.animation_data.action is None and old_keys.use_fake_user and \
        sorted(upd["set_aside"]) == sorted([old.name, old_keys.name]) and \
        sum("is set aside" in w for w in r["warnings"]) == 2
    err = matrices_error(pose_matrices(arm, CUBE_BONES), refs[9]["bones"])
    info["set_aside_bone_error_m"] = err
    checks["set_aside_pose_shows"] = err < 1e-6 and all(
        abs(slider_values(arm)[k] - v) < 1e-6 for k, v in refs[9]["sliders"].items())

    # one undo step takes that back (link.py pushes one step per import): the figure where it was, its actions on it
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(write(tmp, "animated-undo", *animated), bpy.context),
                             "CubeFigure", "CubeShirt")
    arm_name, cube_name = arm.name, cube.name
    actions = (arm.animation_data.action.name, cube.data.shape_keys.animation_data.action.name)
    before = evaluated_vertices(cube)
    bpy.ops.ed.undo_push(message="animated")
    importer.import_package(updates[9], bpy.context)
    bpy.ops.ed.undo_push(message="Import from Daz Studio")
    moved = max_error(evaluated_vertices(bpy.data.objects[cube_name]), before)
    undone = str(bpy.ops.ed.undo())
    bpy.context.view_layer.update()
    arm, cube = bpy.data.objects[arm_name], bpy.data.objects[cube_name]  # undo replaces the data: look them up again
    err = max_error(evaluated_vertices(cube), before)
    info["undo"] = {"moved_cm": moved, "error_cm": err, "undo": undone}
    checks["one_undo_step"] = moved > 0.01 and err == 0.0 and armatures() == [arm] and (
        arm.animation_data.action.name, cube.data.shape_keys.animation_data.action.name) == actions

    # bones and sliders the armature lacks: left out, named
    m, o = synth.pose_update_package(*synth.cube_posed_package(9))
    fig = o["CubeFigure"]
    tip = next(b for b in fig["skeleton"] if b["name"] == "tip")
    fig["skeleton"].append(dict(copy.deepcopy(tip), name="extra", label="Extra", parent="tip"))
    fig["pose"].append(dict(copy.deepcopy(next(p for p in fig["pose"] if p["bone"] == "tip")), bone="extra"))
    fig["controls"].append({"id": "CubeFigure:Wink", "label": "Wink", "group": "/Pose Controls/Head", "value": 0.5,
                            "min": 0.0, "max": 1.0, "clamped": True, "slider": True, "inputs": []})
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    r = importer.import_package(write(tmp, "update-extra", m, o), bpy.context)
    info["missing_warnings"] = r["warnings"]
    checks["missing_reported"] = any("1 bones not in" in w and "extra" in w for w in r["warnings"]) and any(
        "1 sliders not in" in w and "CubeFigure:Wink" in w for w in r["warnings"]) and \
        max_error(evaluated_vertices(cube), refs[9]["cube"]) < TOL_CM

    # refused, nothing changed
    importer = fresh()
    ok, why = refused(importer, updates[9], "Send the whole figure from Daz Studio first")
    info["refused_empty"] = why
    checks["refused_empty_scene"] = ok and len(bpy.data.objects) == 0

    m, o = synth.cube_posed_package(9)
    o["CubeFigure"]["mesh"]["vertices"][9][1] += 0.002  # its rest shape changed in Daz since
    changed = write(tmp, "update-changed", *synth.pose_update_package(m, o))
    importer = fresh()
    arm, cube, shirt = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    before = evaluated_vertices(cube)
    ok, why = refused(importer, changed, "another shape")
    info["refused_changed"] = why
    checks["refused_changed_shape"] = ok and max_error(evaluated_vertices(cube), before) == 0.0 and \
        armatures() == [arm]
    # negative control: without the identity check the changed figure is posed
    saved = importer._fit_problem
    importer._fit_problem = lambda mesh_obj, rig, fitted: None
    try:
        r = importer.import_package(changed, bpy.context)
    finally:
        importer._fit_problem = saved
    checks["negative_without_identity_posed"] = r.get("update") == "pose" and \
        max_error(evaluated_vertices(cube), before) > 1.0

    importer = fresh()
    importer.import_package(base, bpy.context)
    arm2, cube2, shirt2 = parts(importer.import_package(base, bpy.context), "CubeFigure", "CubeShirt")
    for ob in bpy.context.view_layer.objects.selected:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None
    states = [evaluated_vertices(ob) for ob in bpy.data.objects if ob.type == "MESH"]
    ok, why = refused(importer, updates[9], "2 figures Cube Figure fit: select the one")
    info["refused_two"] = why
    checks["refused_two_figures"] = ok and [evaluated_vertices(ob) for ob in bpy.data.objects
                                            if ob.type == "MESH"] == states
    arm2.select_set(True)
    r = importer.import_package(updates[9], bpy.context)
    after = {ob.name: evaluated_vertices(ob) for ob in bpy.data.objects if ob.type == "MESH"}
    before = dict(zip([ob.name for ob in bpy.data.objects if ob.type == "MESH"], states))

    def top(ob):
        while ob.parent is not None:
            ob = ob.parent
        return ob

    first = [ob.name for ob in bpy.data.objects if ob.type == "MESH" and top(ob) is not arm2]
    checks["two_figures_selected_one"] = r["objects"]["CubeFigure"]["updated"]["armature"] == arm2.name and \
        max_error(after[cube2.name], refs[9]["cube"]) < TOL_CM and len(first) == 3 and \
        all(after[n] == before[n] for n in first)


def rigify_checks(tmp, checks, info):
    whole = write(tmp, "person", *synth.person_package(shirt=True))

    def with_rigify(importer):
        arm, body, shirt = parts(importer.import_package(whole, bpy.context), "StickPerson", "PersonShirt")
        rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
        rig = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
        return arm, body, shirt, rig

    # 3 poses, each against a whole import without Rigify
    refs = []
    for k, amp in enumerate(AMPLITUDES):
        importer = fresh()
        rot = person_rotations(1700 + k, amp)
        _arm, body, shirt = parts(importer.import_package(
            write(tmp, f"person-posed{k}", *synth.person_package(shirt=True, rotations=rot)), bpy.context),
            "StickPerson", "PersonShirt")
        refs.append((rot, [evaluated_vertices(body), evaluated_vertices(shirt)]))
    updates = [write(tmp, f"person-update{k}", *synth.pose_update_package(
        *synth.person_package(shirt=True, rotations=rot))) for k, (rot, _want) in enumerate(refs)]
    importer = fresh(rigify=True)
    arm, body, shirt, rig = with_rigify(importer)
    for k, (_rot, want) in enumerate(refs):
        r = importer.import_package(updates[k], bpy.context)
        got = [evaluated_vertices(body), evaluated_vertices(shirt)]
        err = max(max_error(a, b) for a, b in zip(got, want))
        upd = r["objects"]["StickPerson"]["updated"]
        info[f"rigify_pose{k}"] = {"error_cm": err, "rigify": upd.get("rigify"), "warnings": r["warnings"]}
        checks[f"rigify_pose{k}_as_without_rigify"] = err < RIGIFY_TOL_CM and upd.get("rigify") is not None
    # negative control: the pose on the Daz bones only (not on the controls) does not show, Rigify's constraints win
    importer = fresh(rigify=True)
    arm, body, shirt, rig = with_rigify(importer)
    update = sys.modules[_ext.MODULE + ".update"]
    saved = update._onto_controls
    update._onto_controls = lambda *a: None
    try:
        importer.import_package(updates[2], bpy.context)
    finally:
        update._onto_controls = saved
    info["negative_rigify_error_cm"] = max_error(evaluated_vertices(body), refs[2][1][0])
    checks["negative_rigify_without_controls"] = info["negative_rigify_error_cm"] > 1.0

    # an animation, baked onto the controls
    anim = person_animated()
    importer = fresh()
    _arm, body_r, shirt_r = parts(importer.import_package(write(tmp, "person-anim", *anim), bpy.context),
                                  "StickPerson", "PersonShirt")
    frames = list(range(PERSON_FRAMES))
    want = at_frames([body_r, shirt_r], frames)
    importer = fresh(rigify=True)
    arm, body, shirt, rig = with_rigify(importer)
    r = importer.import_package(write(tmp, "person-anim-update", *synth.pose_update_package(*anim)), bpy.context)
    upd = r["objects"]["StickPerson"]["updated"]
    err = frames_error(at_frames([body, shirt], frames), want)
    info["rigify_animation"] = {"error_cm": err, "updated": upd, "warnings": r["warnings"]}
    checks["rigify_animation_as_without_rigify"] = err < RIGIFY_TOL_CM
    rs = upd.get("rigify") or {}
    checks["rigify_animation_new_action"] = rig.animation_data is not None and \
        rig.animation_data.action is not None and rig.animation_data.action.name == rs.get("action") and \
        rs.get("frames") == PERSON_FRAMES and rig.animation_data.action_slot is not None
    spread = frames_error({0: want[0]}, {0: want[PERSON_FRAMES - 1]})
    checks["rigify_animation_moves"] = spread > 1.0


def labelled(objs, label, twin=False):
    """(manifest, objects) with the cube figure under Daz's label `label`; `twin`: with ids of its own, for a package of
    two figures."""
    ids = {i: i + "_2" for i in objs[1]} if twin else {}

    def of(x, key=""):
        if isinstance(x, dict):
            return {k: of(v, k) for k, v in x.items()}
        if isinstance(x, list):
            return [of(v, key) for v in x]
        if key == "file" and twin:
            return x.replace(".json", "_2.json")
        return ids.get(x, x) if key in ("id", "parent", "conform_target") else x

    m, o = of(objs[0]), {ids.get(i, i): of(x) for i, x in objs[1].items()}
    fig = o[ids.get("CubeFigure", "CubeFigure")]
    fig["label"] = label
    if fig.get("update_of"):
        fig["update_of"]["label"] = label
    return m, o


def together(*packages):
    """One package of the figures of several."""
    m, o = copy.deepcopy(packages[0])
    for more, objs in packages[1:]:
        m["objects"] += more["objects"]
        o.update(objs)
    return m, o


def twin_checks(tmp, checks, info):
    """Root plan item 111: two figures of one character with one shape are told apart by Daz's labels."""
    base = synth.cube_figure_package(sliders=True, shirt=True)
    first, second = "Cube Figure", "Cube Figure (2)"
    posed = {f: synth.pose_update_package(*synth.cube_posed_package(f)) for f in POSE_FRAMES}
    refs = {}
    for f in POSE_FRAMES:
        importer = fresh()
        _a, cube, shirt = parts(importer.import_package(write(tmp, f"twin-ref{f}", *synth.cube_posed_package(f)),
                                                        bpy.context), "CubeFigure", "CubeShirt")
        refs[f] = [evaluated_vertices(cube), evaluated_vertices(shirt)]
    f1, f2 = POSE_FRAMES[0], POSE_FRAMES[-1]

    def both():
        importer = fresh()
        made = [parts(importer.import_package(write(tmp, f"twin-{i}", *labelled(base, label)), bpy.context),
                      "CubeFigure", "CubeShirt") for i, label in enumerate((first, second))]
        for ob in bpy.context.selected_objects:
            ob.select_set(False)
        bpy.context.view_layer.objects.active = None
        return importer, made

    def off(figure, f):
        return max(max_error(evaluated_vertices(ob), want) for ob, want in zip(figure[1:], refs[f]))

    # each alone, nothing selected; the label also beats a selection left on the other one
    importer, (a, b) = both()
    was = [evaluated_vertices(ob) for ob in a[1:]]
    a[0].select_set(True)
    importer.import_package(write(tmp, "twin-second", *labelled(posed[f2], second)), bpy.context)
    err, kept = off(b, f2), max(max_error(evaluated_vertices(ob), w) for ob, w in zip(a[1:], was))
    info["twin_alone"] = err, kept
    checks["twin_posed_by_its_label"] = err < TOL_CM and kept == 0.0

    # both in one package, in the other order and with different poses
    importer, (a, b) = both()
    for name, one, two in (("twins", f1, f2), ("twins-swapped", f2, f1)):
        objs = together(labelled(posed[two], second, twin=True), labelled(posed[one], first))
        r = importer.import_package(write(tmp, name, *objs), bpy.context)
        err = [off(a, one), off(b, two)]
        info[name] = err, {k: v["updated"]["armature"] for k, v in r["objects"].items()}
        checks[name.replace("-", "_") + "_each_its_own"] = max(err) < TOL_CM and len(r["objects"]) == 2
    checks["twin_poses_differ"] = max_error(refs[f1][0], refs[f2][0]) > 1.0

    # renamed in Daz since: as before, refused until one is selected (they show f2 and f1 now)
    mid = POSE_FRAMES[1]
    renamed = write(tmp, "twin-renamed", *labelled(posed[mid], "Hero"))
    ok, why = refused(importer, renamed, "2 figures Hero fit: select the one")
    info["twin_renamed"] = why
    b[0].select_set(True)
    importer.import_package(renamed, bpy.context)
    checks["twin_renamed_as_before"] = ok and off(b, mid) < TOL_CM and off(a, f2) < TOL_CM and off(a, mid) > 0.1


    # root plan item 118: the one that is meant has another shape by now: refused, never given to the other one
    importer = fresh()
    wide = copy.deepcopy(base)
    for v in wide[1]["CubeFigure"]["mesh"]["vertices"]:
        v[0] *= 1.2
    a, b = [parts(importer.import_package(write(tmp, f"twin-wide-{i}", *labelled(objs, label)), bpy.context),
                  "CubeFigure", "CubeShirt") for i, (objs, label) in enumerate(((base, first), (wide, second)))]
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    was = [[evaluated_vertices(ob) for ob in figure[1:]] for figure in (a, b)]
    try:
        importer.import_package(write(tmp, "twin-reshaped", *labelled(posed[f2], second)), bpy.context)
        info["twin_reshaped"] = "taken"
    except Exception as e:  # noqa: BLE001
        info["twin_reshaped"] = f"{type(e).__name__}: {e}"
    moved = [max(max_error(evaluated_vertices(ob), w) for ob, w in zip(figure[1:], before))
             for figure, before in zip((a, b), was)]
    info["twin_reshaped_moved_cm"] = moved
    checks["twin_reshaped_is_refused"] = info["twin_reshaped"] != "taken" and max(moved) == 0.0

def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        cube_checks(tmp, checks, info)
        rigify_checks(tmp, checks, info)
        twin_checks(tmp, checks, info)
    _ext.finish(args, checks, info)


main()
