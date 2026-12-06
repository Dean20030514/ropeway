"""Plan item 9.1, Blender side: import the cube figure with sliders and check that Blender follows them as Daz does.

Run: python -I tools/blender_run.py tests/blender/test_sliders_synth.py
No Daz content involved (dbb_format.synth, `sliders=True`). The cube's sliders Smile and Happy (Smile reads Happy)
drive two expression morphs (Grin; Squint through a spline, so Smile becomes an intermediate property), an offset on
upper's Z rotation and on tip's Y translation, and upper's centre (format/SPEC.md "Sliders"). Daz's result is
modelled with dbb_format (formula.evaluate, pose.world_matrices with the moved centre) and compared with what Blender
evaluates: as imported, with other slider values, re-posed by the user, after Reset, and with each part taken away
(negative controls).
"""

import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import axes, package, pose, sliders, synth  # noqa: E402

TOL_CM = 1e-4
SMILE, HAPPY = "CubeFigure:Smile", "CubeFigure:Happy"


def daz_model(fig, own=None, upper_x=synth.UPPER_X):
    """(world matrices by bone, posed vertices) Daz shows for the sliders' own values `own` (None: as exported) and
    the user's X rotation of upper; every other user channel is 0."""
    values = synth.cube_slider_values(own, upper_x)
    rot = {"lower": [0.0, 0.0, 0.0], "upper": [upper_x, 0.0, values["upper:ZRotate"]],
           "tip": [values["tip:XRotate"], 0.0, 0.0]}
    tr = {"lower": [0.0, 0.0, 0.0], "upper": [0.0, 0.0, 0.0], "tip": [0.0, values["tip:YTranslate"], 0.0]}
    channels = [{"bone": b["name"], "rotation": rot[b["name"]], "translation": tr[b["name"]],
                 "scale": [1.0, 1.0, 1.0], "general_scale": 1.0} for b in fig["skeleton"]]
    centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
    world = pose.world_matrices(fig["skeleton"], channels, centers=centers)
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    for m in fig["morphs"]:
        v = values[m["control"]] if m["control"] else m["value"]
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
    return world, out, values


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True)
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        report = importer.import_package(tmp, bpy.context)
    info["warnings"] = report["warnings"]
    fig = objects["CubeFigure"]
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh_obj = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    bones = {b["name"]: b for b in fig["skeleton"]}

    info["drivers"] = report["objects"]["CubeFigure"]["drivers"]
    info["sliders"] = report["sliders"]
    checks["drivers_made"] = {k: v for k, v in info["drivers"].items() if v} == {
        "correctives": 1, "expressions": 2, "channels": 1, "offsets": 2, "pivots": 2, "intermediates": 1}
    checks["report_sliders"] = report["sliders"]["CubeFigure"] == {"sliders": 2, "helper_bones": 2, "arkit": 0}
    checks["no_warnings"] = not [w for w in report["warnings"] if "cap_base.png" not in w]
    checks["pose_model_matches"] = report["pose_deviation_cm"]["CubeFigure"] < 1e-9

    # properties: sliders at their Daz values with Daz's ranges, the intermediate hidden, the list for the sidebar
    smile, happy = sliders.property_name(SMILE), sliders.property_name(HAPPY)
    checks["slider_values"] = abs(arm[smile] - synth.SMILE) < 1e-9 and abs(arm[happy] - synth.HAPPY) < 1e-9
    ui = arm.id_properties_ui(smile).as_dict()
    info["smile_ui"] = {k: ui.get(k) for k in ("min", "max", "soft_min", "soft_max", "default")}
    checks["slider_range"] = (ui["min"], ui["max"], ui["default"]) == (-1.0, 1.0, 0.0)
    checks["intermediate_hidden"] = sliders.hidden_name(SMILE) in arm.keys() and \
        sliders.hidden_name(SMILE).startswith("_")
    listed = [(s["id"], s["key"]) for s in arm["dbb_sliders"]]
    checks["slider_list"] = sorted(listed) == [(HAPPY, "/Pose Controls/Tests"), (SMILE, "/Pose Controls/Tests")]
    checks["slider_rig_found"] = importer.slider_rig(mesh_obj) == arm and importer.slider_rig(arm) == arm

    # the user keeps posing the original bones: their channels hold the user's part only
    upper, tip = arm.pose.bones["upper"], arm.pose.bones["tip"]
    zi, zs = importer.channel_map(bones["upper"])["z"]
    xi, xs = importer.channel_map(bones["upper"])["x"]
    checks["user_part_on_channels"] = abs(upper.rotation_euler[zi]) < 1e-6 and \
        abs(upper.rotation_euler[xi] - xs * math.radians(synth.UPPER_X)) < 1e-6 and max(map(abs, tip.location)) < 1e-9
    checks["helpers_hidden"] = not arm.data.collections[importer.SLIDER_HELPERS].is_visible and all(
        not arm.data.bones[importer.helper_name(n, r)].use_deform
        for n, r in (("upper", "offset"), ("upper", "pivot+"), ("upper", "pivot-"), ("tip", "offset")))
    info["upper_constraints"] = [c.name for c in upper.constraints]

    def errors(own=None, upper_x=synth.UPPER_X):
        world, verts, values = daz_model(fig, own, upper_x)
        bpy.context.view_layer.update()
        worst = 0.0
        for b in fig["skeleton"]:
            head, tail, end = posed_bone_points(arm, b["name"], b["end"])
            w = world[b["name"]]
            worst = max(worst, max_error([head, tail, end], [
                axes.transform_point(w, b["center"]), axes.transform_point(w, importer.rest_tail_daz(b)),
                axes.transform_point(w, b["end"])]))
        return worst, max_error(evaluated_vertices(mesh_obj), verts), values

    def set_sliders(values):
        for cid, v in values.items():
            arm[sliders.property_name(cid)] = v
        arm.update_tag()

    def record(label, own=None, upper_x=synth.UPPER_X, expect_ok=True):
        bone_err, vert_err, values = errors(own, upper_x)
        info[f"{label}_error_cm"] = [bone_err, vert_err]
        ok = bone_err < TOL_CM and vert_err < TOL_CM
        checks[label] = ok if expect_ok else (bone_err > 100 * TOL_CM or vert_err > 100 * TOL_CM)
        return values

    values = record("imported")
    checks["imported_morphs_on"] = values["Grin:Value"] > 0.1 and values["Squint:Value"] > 0.05
    other = {SMILE: -0.3, HAPPY: 0.9}
    set_sliders(other)
    values = record("other_values", other)
    info["other_values"] = {k: values[k] for k in ("CubeFigure:Smile", "Grin:Value", "Squint:Value",
                                                    "upper:ZRotate", "tip:YTranslate", "upper:YOrigin")}
    checks["other_values_move_everything"] = values["upper:ZRotate"] != 0 and values["tip:YTranslate"] != 0
    # the user re-poses upper: the sliders' parts add to it, the corrective and the twist follow the pose
    upper.rotation_euler[xi] = xs * math.radians(60.0)
    record("reposed", other, 60.0)
    # Reset (the sidebar's button): every slider at 0, only the user's pose left
    with bpy.context.temp_override(active_object=arm, object=arm):
        r = bpy.ops.object.dbb_reset_sliders()
    checks["reset_finished"] = r == {"FINISHED"}
    zero = {SMILE: 0.0, HAPPY: 0.0}
    record("reset", zero, 60.0)

    # values near 0 pass through as they are: a new driver's two Bezier keys in Blender 5.2/5.3 turn them into 0
    # (G9's joint centres move by such amounts); the importer's driver curves have no keys
    curves = list(arm.animation_data.drivers) + list(mesh_obj.data.shape_keys.animation_data.drivers)
    info["driver_curve_keys"] = sorted({len(fc.keyframe_points) for fc in curves})
    checks["driver_curves_without_keys"] = info["driver_curve_keys"] == [0]
    tiny = {SMILE: 3e-5, HAPPY: 0.0}
    set_sliders(tiny)
    bpy.context.view_layer.update()
    want = synth.cube_slider_values(tiny, 60.0)[SMILE]
    got = arm[sliders.hidden_name(SMILE)]
    info["tiny_value"] = [got, want]
    checks["tiny_value_exact"] = want != 0 and abs(got - want) <= 1e-6 * abs(want)

    # negative controls: each part taken away makes the comparison fail
    set_sliders(other)
    record("before_negative", other, 60.0)
    con = upper.constraints[f"{importer.SLIDER_CONSTRAINT} Rotation"]
    con.mute = True
    record("negative_without_rotation_offset", other, 60.0, expect_ok=False)
    con.mute = False
    for name in (f"{importer.SLIDER_CONSTRAINT} Centre", f"{importer.SLIDER_CONSTRAINT} Centre Back"):
        upper.constraints[name].mute = True
    record("negative_without_centre", other, 60.0, expect_ok=False)
    for name in (f"{importer.SLIDER_CONSTRAINT} Centre", f"{importer.SLIDER_CONSTRAINT} Centre Back"):
        upper.constraints[name].mute = False
    tip.constraints[f"{importer.SLIDER_CONSTRAINT} Location"].mute = True
    record("negative_without_location_offset", other, 60.0, expect_ok=False)
    tip.constraints[f"{importer.SLIDER_CONSTRAINT} Location"].mute = False
    kb = mesh_obj.data.shape_keys.key_blocks["Squint"]
    kb.driver_remove("value")
    kb.value = 0.0
    record("negative_without_expression", other, 60.0, expect_ok=False)

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


if __name__ == "__main__":  # test_arkit_synth.py imports daz_model
    main()
