# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.1 acceptance 1, Blender side: shape sliders on the original skeleton (format/SPEC.md "Sliders").

Run: python -I tools/blender_run.py --version all tests/blender/test_shape_sliders_synth.py
No Daz content involved (dbb_format.synth.shape_figure_package). The shape figure is imported as Daz sends it with its
shape sliders Tall, HeadSize and Size at SHAPE_OWN: Tall moves the rings (an expression morph in the rest shape at its
`base`), centres, ends and the hip (an offset); HeadSize scales head and jaw (neither inherits scale; the eye under the
head does not either); Size scales the figure; BendFixTall is spine's X rotation times Tall. Random shapes and poses
must show what Daz shows (synth.shape_daz_vertices, pose.py) for the body, the sleeve fitted to it and the bones, within
TOL_CM; negative controls: without the centre move, without the eye's scale compensation, without the shape gating of
BendFixTall and without the morph's base the result is off. The mouth fitted to the figure has a bone of its own (tongue,
under the jaw, its own scale channel): its helper divides by the jaw's scale, which only the figure's controls give
(Genesis 9 Mouth's tongue was 1.1 cm off when the mouth's helper replaced the figure's); negative control: without that
division. Also: Reset puts the shape back as sent; the ends are kept
on the figure (plan item 21.2), not driven; the Rigify lock; a pose update keeps Blender's shape (plan item 14.2); the
pose preset back to Daz holds no shape slider and the scale without its shape part; the changed shape goes in a shape
preset (plan item 21.2c).
"""

import importlib
import math
import os
import random
import re
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import bone_error, evaluated_vertices, max_error  # noqa: E402
from dbb_format import package, sliders, synth  # noqa: E402

# single precision: this 40 cm figure, turned and scaled, shows up to 1.1e-4 cm (5.7e-5 at the shape sent); plan item
# 21.1 acceptance 1 as the user set it 2026-12-11 (plan.md "已答复" 31); pose.py itself: tests/test_shape_synth.py
TOL_CM = 2e-4
COMBOS = 20
RED = 100 * TOL_CM  # a negative control is off by more than this


def random_shape(rng):
    return {synth.TALL: rng.uniform(-1.0, 1.0), synth.HEAD_SIZE: rng.uniform(-1.0, 1.0),
            synth.SIZE: rng.uniform(-1.0, 1.0)}


def random_pose(rng, amplitude=35.0):
    rot = {b: [rng.uniform(-amplitude, amplitude) for _ in range(3)] for b in ("hip", "spine", "head", "jaw", "eye")}
    return {"rotation": rot, "hip": [rng.uniform(-3.0, 3.0) for _ in range(3)]}


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    rigify_rig = importlib.import_module(_ext.MODULE + ".rigify_rig")
    checks, info = {}, {}
    manifest, objects = synth.shape_figure_package()
    tmp = tempfile.mkdtemp(prefix="dbb-shape-")
    folder = os.path.join(tmp, "pkg")
    package.write_package(folder, manifest, objects)
    report = importer.import_package(folder, bpy.context)
    fig = objects["ShapeFigure"]
    arm = bpy.data.objects[report["armatures"]["ShapeFigure"]]
    body = bpy.data.objects[report["objects"]["ShapeFigure"]["object"]]
    sleeve = bpy.data.objects[report["objects"]["ShapeSleeve"]["object"]]
    mouth = bpy.data.objects[report["objects"]["ShapeMouth"]["object"]]
    bones = {b["name"]: b for b in fig["skeleton"]}
    info["warnings"] = report["warnings"]
    info["drivers"] = report["objects"]["ShapeFigure"]["drivers"]
    info["mouth_drivers"] = report["objects"]["ShapeMouth"]["drivers"]
    info["sliders"] = report["sliders"]["ShapeFigure"]
    checks["no_warnings"] = not report["warnings"]
    checks["pose_model_matches"] = report["pose_deviation_cm"]["ShapeFigure"] < 1e-9
    d = info["drivers"]
    checks["drivers_made"] = d["expressions"] == 3 and d["offsets"] >= 1 and d["pivots"] >= 4 and \
        d["scales"] == 4 and not d["correctives"]  # head, jaw, eye and the figure; BendFixTall, LookTall read a slider
    checks["mouth_drivers_made"] = info["mouth_drivers"]["scales"] == 1  # the tongue's, the jaw's division in it
    checks["helpers"] = info["sliders"] == {"sliders": 3, "helper_bones": 6, "arkit": 0}  # and the tongue
    # Blender re-writes every driven value of an object that has a driver on anything but pose bones and custom
    # properties, at random before its pose bones' drivers (DRIVER_UNSHARE): the figure's scale is on a helper bone
    info["armature_driver_paths"] = sorted({fc.data_path for fc in arm.animation_data.drivers})
    checks["armature_drivers_on_bones_only"] = all(p.startswith(("pose.bones[", '["'))
                                                   for p in info["armature_driver_paths"])
    props = {cid: sliders.property_name(cid) for cid in synth.SHAPE_OWN}
    checks["shape_sliders_as_sent"] = all(abs(arm[props[c]] - v) < 1e-9 for c, v in synth.SHAPE_OWN.items()) and all(
        arm.id_properties_ui(props[c]).as_dict()["default"] == v for c, v in synth.SHAPE_OWN.items())
    checks["listed_as_shape"] = sorted((s["id"], s["key"], s["shape"]) for s in arm["dbb_sliders"]) == sorted(
        [(synth.TALL, synth.SHAPE_PEOPLE, True), (synth.HEAD_SIZE, synth.SHAPE_PROPORTIONS, True),
         (synth.SIZE, synth.SHAPE_PROPORTIONS, True)])
    # the ends are kept for plan item 21.2, not driven
    kept = importer.kept_formulas(body)
    checks["ends_kept"] = sorted(p["bone"] for p in kept["driven_pivots"] if p.get("point") == "end") == sorted(bones)
    checks["scales_kept"] = kept["scale_channels"] == fig["scale_channels"]
    checks["base_kept"] = [m.get("base") for m in kept["morphs"] if m["name"] == "TallShape"] == [
        synth.SHAPE_OWN[synth.TALL]]

    def put(shape, user):
        for cid, v in shape.items():
            arm[props[cid]] = v
        for name, rot in user["rotation"].items():
            pb = arm.pose.bones[name]
            euler = [0.0, 0.0, 0.0]
            for k, a in enumerate("xyz"):
                idx, sign = importer.channel_map(bones[name])[a]
                euler[idx] = sign * math.radians(rot[k])
            pb.rotation_euler = euler
        tmap = importer.translation_map(bones["hip"])
        arm.pose.bones["hip"].location = [sum(tmap[i][k] * user["hip"][k] for k in range(3)) for i in range(3)]
        arm.update_tag()
        bpy.context.view_layer.update()

    def errors(shape, user):
        want, world = synth.shape_daz_vertices(objects, shape, user)
        put(shape, user)
        return {"body": max_error(evaluated_vertices(body), want["ShapeFigure"]),
                "sleeve": max_error(evaluated_vertices(sleeve), want["ShapeSleeve"]),
                "mouth": max_error(evaluated_vertices(mouth), want["ShapeMouth"]),
                "bones": bone_error(arm, fig["skeleton"], world, importer)}

    def error(shape, user):
        return max(errors(shape, user).values())

    info["imported_error_cm"] = error(synth.SHAPE_OWN, synth.SHAPE_USER)
    checks["imported"] = info["imported_error_cm"] < TOL_CM
    rng = random.Random(2112)
    worst, off = 0.0, []
    for _ in range(COMBOS):
        shape, user = random_shape(rng), random_pose(rng)
        e = errors(shape, user)
        worst = max(worst, *e.values())
        if max(e.values()) >= TOL_CM:
            off.append({"shape": shape, "pose": user, "errors": e})
    info["random_error_cm"] = worst
    info["random_off"] = off
    checks["random_shapes_and_poses"] = worst < TOL_CM

    # negative controls, at a shape far from the one sent
    far = {synth.TALL: -0.9, synth.HEAD_SIZE: 0.95, synth.SIZE: -0.6}
    user = random_pose(rng)
    info["far_error_cm"] = error(far, user)
    checks["far"] = info["far_error_cm"] < TOL_CM

    def negative(label, undo):
        e = error(far, user)
        info[f"negative_{label}_cm"] = e
        checks[f"negative_{label}"] = e > RED
        undo()
        checks[f"negative_{label}_restored"] = error(far, user) < TOL_CM

    muted = [arm.pose.bones[b].constraints[f"{importer.SLIDER_CONSTRAINT} {n}"]
             for b in ("spine", "head", "jaw", "eye") for n in ("Centre", "Centre Back")]
    for c in muted:
        c.mute = True
    negative("without_centre_move", lambda: [setattr(c, "mute", False) for c in muted])
    comp = arm.pose.bones["eye"].constraints[f"{importer.SLIDER_CONSTRAINT} Scale"]
    comp.mute = True
    negative("without_scale_compensation", lambda: setattr(comp, "mute", False))
    # the tongue's helper without the division by the jaw's scale (the mouth's own controls alone, as before the fix)
    jaw_scale = 1.0 + synth.JAW_SCALE_PER_SIZE * far[synth.HEAD_SIZE]
    tongue = [arm.animation_data.drivers.find(f'pose.bones["{importer.helper_name("tongue", "offset")}"].scale',
                                              index=i) for i in range(3)]
    saved_tongue = [fc.driver.expression for fc in tongue]
    for fc in tongue:
        fc.driver.expression = f"({fc.driver.expression})*{jaw_scale}"
    negative("without_division_on_own_bone",
             lambda: [setattr(fc.driver, "expression", s) for fc, s in zip(tongue, saved_tongue)])
    keys = body.data.shape_keys
    fc = keys.animation_data.drivers.find('key_blocks["BendFixTall"].value')
    saved = fc.driver.expression
    variables = {v.name: v.targets[0].data_path for v in fc.driver.variables}
    tall_var = next(n for n, p in variables.items() if props[synth.TALL] in p)
    fc.driver.expression = re.sub(rf"\b{tall_var}\b", "1.0", saved)  # Tall no longer gates it
    info["gate_expression"] = [saved, fc.driver.expression]
    negative("without_shape_gating", lambda: setattr(fc.driver, "expression", saved))
    fb = keys.animation_data.drivers.find('key_blocks["TallShape"].value')
    saved_base = fb.driver.expression
    info["base_expression"] = saved_base
    fb.driver.expression = f"{saved_base}+{synth.SHAPE_OWN[synth.TALL]}"
    negative("without_base", lambda: setattr(fb.driver, "expression", saved_base))

    # Reset: the shape as sent, the pose sliders (none here) at 0
    put(far, user)
    with bpy.context.temp_override(active_object=arm, object=arm):
        checks["reset_finished"] = bpy.ops.object.dbb_reset_sliders() == {"FINISHED"}
    checks["reset_to_shape_sent"] = all(abs(arm[props[c]] - v) < 1e-9 for c, v in synth.SHAPE_OWN.items())
    checks["after_reset"] = error(synth.SHAPE_OWN, user) < TOL_CM

    # the pose preset back to Daz: no shape slider, the head's scale without its shape part (format/SPEC.md "Sliders")
    put(far, user)
    values, _warnings = exporter.slider_values(arm)
    checks["preset_without_shape_sliders"] = values == {}
    # the changed shape goes in a shape preset of its own (plan item 21.2c)
    by_name, _sent, _w = exporter.shape_values(arm)
    info["shape_preset_values"] = by_name
    checks["shape_preset_for_changed_shape"] = set(by_name) == {c.split(":")[1] for c in far} and all(
        abs(by_name[c.split(":")[1]] - v) < 1e-9 for c, v in far.items())
    own, problem = exporter.own_channels(arm, exporter.figure_formulas(arm), exporter.pose_channels(bpy.context, arm))
    by = {p["bone"]: p for p in own}
    info["own_scales"] = {b: [by[b]["scale"], by[b].get("general_scale")] for b in ("head", "jaw", "eye")}
    checks["preset_scale_own"] = problem is None and all(
        max(abs(s - 1.0) for s in by[b]["scale"]) < 1e-5 and abs(by[b]["general_scale"] - 1.0) < 1e-9
        for b in ("head", "jaw")) and max(abs(s - 1.0) for s in by["eye"]["scale"]) < 1e-5
    # the figure's scale is the figure node's: the hip keeps the user's own translation, unscaled
    info["own_hip"] = [by["hip"]["scale"], by["hip"].get("general_scale"), by["hip"]["translation"], user["hip"]]
    checks["preset_hip_without_figure_scale"] = max(abs(s - 1.0) for s in by["hip"]["scale"]) < 1e-5 and max(
        abs(a - b) for a, b in zip(by["hip"]["translation"], user["hip"])) < 1e-3

    # the Rigify lock (plan item 21.1): a changed shape refuses, Rigify pins the shape as it is
    checks["rigify_refuses_changed_shape"] = any("shape sliders differ" in p for p in rigify_rig.check(arm))
    put(synth.SHAPE_OWN, user)
    checks["rigify_takes_shape_sent"] = not any("shape sliders differ" in p for p in rigify_rig.check(arm))
    checks["locked"] = importer.lock_shapes(arm, "Some Rig") == 3 and importer.shape_lock(arm) == "Some Rig"
    arm[props[synth.TALL]] = -0.5
    bpy.context.view_layer.update()
    checks["lock_holds"] = abs(arm[props[synth.TALL]] - synth.SHAPE_OWN[synth.TALL]) < 1e-6
    with bpy.context.temp_override(active_object=arm, object=arm):
        bpy.ops.object.dbb_reset_sliders()  # "Some Rig" is not in the scene: unlocked
    checks["unlocked_without_rig"] = importer.shape_lock(arm) is None
    arm[props[synth.TALL]] = -0.5
    bpy.context.view_layer.update()
    checks["free_again"] = abs(arm[props[synth.TALL]] + 0.5) < 1e-9

    # a pose update (plan item 14.2) onto the dialled shape: the new pose on Blender's shape
    dialled = {synth.TALL: -0.5, synth.HEAD_SIZE: 0.6, synth.SIZE: 0.3}
    put(dialled, user)
    new_user = random_pose(rng)
    upd = os.path.join(tmp, "update")
    package.write_package(upd, *synth.pose_update_package(*synth.shape_figure_package(user=new_user)))
    r = importer.import_package(upd, bpy.context)
    checks["update_applied"] = r.get("update") == "pose" and not r["warnings"]
    info["update_warnings"] = r["warnings"]
    checks["update_keeps_shape"] = all(abs(arm[props[c]] - v) < 1e-9 for c, v in dialled.items())
    want, world = synth.shape_daz_vertices(objects, dialled, new_user)
    bpy.context.view_layer.update()
    info["update_error_cm"] = max(max_error(evaluated_vertices(body), want["ShapeFigure"]),
                                  max_error(evaluated_vertices(sleeve), want["ShapeSleeve"]),
                                  max_error(evaluated_vertices(mouth), want["ShapeMouth"]),
                                  bone_error(arm, fig["skeleton"], world, importer))
    checks["update_pose_on_blender_shape"] = info["update_error_cm"] < TOL_CM
    # and a reference check of the model itself: the same pose on the shape sent differs
    checks["update_shape_matters"] = max_error(
        synth.shape_daz_vertices(objects, None, new_user)[0]["ShapeFigure"], want["ShapeFigure"]) > RED

    # a pose update exported without the shape groups (plan item 21.2 acceptance 3): there LookTall, which reads the
    # eye and Tall, is a corrective, at 0 in the rest shape update_of samples, not at its base: taken; with the
    # importer's allowance for it off, refused; at another rest shape (Tall moved), refused
    def without_shape_groups(name, own=None):
        m, objs = synth.pose_update_package(*synth.shape_figure_package(own, new_user))
        look = synth.EYE_TURN * synth.LOOK_PER_DEGREE * dict(synth.SHAPE_OWN, **(own or {}))[synth.TALL]
        moved = {d[0]: d[1:] for d in synth.LOOK_DELTAS}
        u = objs["ShapeFigure"]["update_of"]
        u["samples"] = [[s[0]] + [x - look * dx for x, dx in zip(s[1:], moved.get(s[0], (0.0, 0.0, 0.0)))]
                        for s in u["samples"]]
        folder = os.path.join(tmp, name)
        package.write_package(folder, m, objs)
        try:
            return importer.import_package(folder, bpy.context).get("update")
        except importer.ImportError_ as e:
            return f"refused: {e}"

    info["update_without_shape_groups"] = without_shape_groups("update-no-shape")
    checks["update_without_shape_groups_taken"] = info["update_without_shape_groups"] == "pose"
    real_shift = importer._corrective_shift
    importer._corrective_shift = lambda _obj: None
    try:
        info["negative_no_allowance"] = without_shape_groups("update-no-allowance")
    finally:
        importer._corrective_shift = real_shift
    checks["negative_no_allowance"] = "another rest shape" in info["negative_no_allowance"]
    info["other_shape_without_groups"] = without_shape_groups("update-other", {synth.TALL: 0.9})
    checks["other_shape_without_groups_refused"] = info["other_shape_without_groups"].startswith("refused:")

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
