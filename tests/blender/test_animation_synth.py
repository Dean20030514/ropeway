"""Plan item 10.1, Blender side: import the animated cube figure and check every frame against Daz's model.

Run: python -I tools/blender_run.py tests/blender/test_animation_synth.py
No Daz content involved (dbb_format.synth, `animated=True`, format/SPEC.md "Animation"). Over 13 frames the figure
moves and turns, lower turns, moves and grows (upper does not inherit its scale), upper bends on all three axes, tip
stretches, the sliders Smile (to its clamp) and Happy change (offsets on upper Z and tip Y, upper's centre, expression
morphs), Stretch changes and the hat bobs. At every frame Blender's bones (head, tail, end), the figure's vertices and
the hat's are compared with dbb_format's model of what Daz shows; then re-timed to a 24 fps scene, and with each part
taken away (negative controls).
"""

import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import animation, axes, package, pose, sliders, synth  # noqa: E402

TOL_CM = 1e-4
SMILE = "CubeFigure:Smile"


def daz_frame(fig, hat, f):
    """(bone world matrices, figure vertices, hat vertices) Daz shows at frame f (synth.cube_frame)."""
    fr = synth.cube_frame(f)
    world = pose.world_matrices(fig["skeleton"], fr["pose"], fr["world"], fr["centers"])
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    for m in fig["morphs"]:
        v = fr["values"][m["control"]] if m["control"] else fr["stretch"] if m["name"] == "Stretch" else m["value"]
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
    hat_verts = [axes.transform_point(fr["hat"], v) for v in hat["mesh"]["vertices"]]
    return world, out, hat_verts


def frame_errors(importer, report, fig, hat, f, blender_frame):
    """(bone error, figure vertex error, hat vertex error) in cm at Daz frame f shown at Blender frame blender_frame."""
    whole = int(blender_frame // 1)
    bpy.context.scene.frame_set(whole, subframe=blender_frame - whole)
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    hat_obj = bpy.data.objects[report["objects"]["Hat"]["object"]]
    world, verts, hat_verts = daz_frame(fig, hat, f)
    bones = 0.0
    for b in fig["skeleton"]:
        head, tail, end = posed_bone_points(arm, b["name"], b["end"])
        w = world[b["name"]]
        bones = max(bones, max_error([head, tail, end], [
            axes.transform_point(w, b["center"]), axes.transform_point(w, importer.rest_tail_daz(b)),
            axes.transform_point(w, b["end"])]))
    return bones, max_error(evaluated_vertices(mesh), verts), max_error(evaluated_vertices(hat_obj), hat_verts)


def curves_of(id_data):
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        return []
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True, animated=True)
    fig, hat = objects["CubeFigure"], objects["Hat"]
    timeline = manifest["timeline"]
    scene = bpy.context.scene
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        report = importer.import_package(tmp, bpy.context)
    info["warnings"] = report["warnings"]
    info["animation"] = report["animation"]
    info["scene"] = report["scene"]
    checks["no_warnings"] = not [w for w in report["warnings"] if "cap_base.png" not in w]
    checks["report"] = report["animation"]["frames"] == timeline["frame_count"] and report["animation"]["keys"] > 0
    checks["scene_timeline"] = (scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end,
                                scene.frame_current) == (30, 1.0, 0, 12, synth.ANIM_CURRENT)

    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    rig_curves = {(fc.data_path, fc.array_index) for fc in curves_of(arm)}
    info["rig_curves"] = sorted(f"{p}[{i}]" for p, i in rig_curves)
    xi, _ = importer.channel_map({b["name"]: b for b in fig["skeleton"]}["tip"])["x"]
    checks["driven_channel_not_keyed"] = ('pose.bones["tip"].rotation_euler', xi) not in rig_curves
    checks["slider_keyed"] = (importer.prop_path(sliders.property_name(SMILE)), 0) in rig_curves
    checks["object_keyed"] = ("location", 0) in rig_curves and ("rotation_euler", 2) in rig_curves
    checks["compensation_keyed"] = any(p == 'pose.bones["upper"].scale' for p, _ in rig_curves)
    shape_curves = {fc.data_path for fc in curves_of(mesh.data.shape_keys)}
    checks["morph_keyed"] = shape_curves == {'key_blocks["Stretch"].value'}
    interp = {kp.interpolation for fc in curves_of(arm) for kp in fc.keyframe_points}
    checks["linear_keys"] = interp == {"LINEAR"}
    checks["timeline_stored"] = arm["dbb_timeline"]["frame_count"] == timeline["frame_count"]

    # every frame (the package's pose at ANIM_CURRENT among them)
    worst = [0.0, 0.0, 0.0]
    for f in animation.frames(timeline):
        errs = frame_errors(importer, report, fig, hat, f, float(f))
        worst = [max(a, b) for a, b in zip(worst, errs)]
    info["frames_error_cm"] = worst
    checks["frames"] = max(worst) < TOL_CM
    # between whole frames Blender interpolates the keys linearly: half way, every key is half way
    scene.frame_set(3, subframe=0.5)
    up = arm.pose.bones["upper"]
    mid = up.rotation_euler.copy()
    scene.frame_set(3)
    a = up.rotation_euler.copy()
    scene.frame_set(4)
    b = up.rotation_euler.copy()
    checks["linear_between_frames"] = max(abs(mid[i] - 0.5 * (a[i] + b[i])) for i in range(3)) < 1e-6

    # negative controls: without the compensation, without the slider's keys, without the object's keys
    def negative(label, curves):
        for fc in curves:
            fc.mute = True
        errs = [frame_errors(importer, report, fig, hat, f, float(f)) for f in (0, 12)]
        for fc in curves:
            fc.mute = False
        info[f"{label}_error_cm"] = errs
        checks[label] = max(max(e) for e in errs) > 100 * TOL_CM

    rig_fcurves = curves_of(arm)
    negative("negative_without_compensation", [fc for fc in rig_fcurves if fc.data_path == 'pose.bones["upper"].scale'])
    negative("negative_without_slider_keys",
             [fc for fc in rig_fcurves if fc.data_path == importer.prop_path(sliders.property_name(SMILE))])
    negative("negative_without_object_keys", [fc for fc in rig_fcurves if not fc.data_path.startswith("pose.")])
    negative("negative_without_morph_keys", curves_of(mesh.data.shape_keys))
    checks["after_negatives"] = max(frame_errors(importer, report, fig, hat, 12, 12.0)) < TOL_CM

    # a 24 fps scene that keeps its own timing: Daz frame f lands at f * 24 / 30
    scene.render.fps, scene.render.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 250, 1
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        r2 = importer.import_package(tmp, bpy.context, set_timeline=False, apply_daz_pose=False)
    checks["kept_scene_timeline"] = (scene.render.fps, scene.frame_start, scene.frame_end) == (24, 1, 250) and \
        not r2["scene"]
    checks["pose_applied_with_animation"] = any("the Daz pose is applied" in w for w in r2["warnings"])
    worst = [0.0, 0.0, 0.0]
    for f in (0, 5, 6, 12):  # Blender frames 0, 4, 4.8, 9.6
        errs = frame_errors(importer, r2, fig, hat, f, f * 24.0 / 30.0)
        worst = [max(a, b) for a, b in zip(worst, errs)]
    info["retimed_error_cm"] = worst
    checks["retimed"] = max(worst) < TOL_CM

    # not asked: no keys, the pose as the package has it
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        r3 = importer.import_package(tmp, bpy.context, animation=False)
    arm3 = bpy.data.objects[r3["armatures"]["CubeFigure"]]
    checks["animation_off"] = r3["animation"] is None and not curves_of(arm3)

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
