# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.3a, Blender side: ARKit names on top of the sliders, in Blender and back to Daz.

Run: cargo xtask blender-run --version all tests/blender/test_arkit_synth.py
No Daz content involved (crates/dbb-synth, `sliders=True`). The cube figure's sliders stand in for Genesis 9's: the
test points jawLeft (+1) and jawRight (-1) at Smile, a signed slider from -1 to 1, and jawOpen at Happy (0 to 1), by
changing the extension's arkit.TABLES before the import (spec/FORMAT.md "ARKit names"). Daz's result is modelled
without Blender (the sliders' own values = arkit.own_values, then daz_model with pose.world_matrices, as in
test_sliders_synth.py) and compared with what Blender evaluates for ARKit values alone, with the user's own slider
values, clamped at both ends and re-posed; the pose preset "Blender to Daz" writes is loaded the way
test_slider_export_synth.py models it. Negative controls: the ARKit part taken out of the sliders' own values, the
signs flipped in the model, and a preset that carries the user's values only. The same figure under a Genesis 8 name
has names that move two sliders each (root plan item 107): said to be approximate, evaluated and sent back alike.
"""

import importlib
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import arkit, axes, package, sliders  # noqa: E402
from test_slider_export_synth import daz_load, preset_values  # noqa: E402
from test_sliders_synth import daz_model  # noqa: E402

TOL_CM = 1e-4
SMILE, HAPPY = "CubeFigure:Smile", "CubeFigure:Happy"
TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
# a name with one of its two sliders only: it stays out
HALF = {"eyeBlinkLeft": (("Smile", 1.0), ("Absent", 1.0))}
# a figure put together from several controls (Genesis 8's form, root plan item 107), its name begins as TABLES' key
MIXED = {"mouthSmileLeft": (("Smile", 0.8), ("Happy", 0.5)), "mouthSmileRight": (("Smile", -0.5),),
         "jawOpen": (("Happy", 0.75),)}



def renamed(x, old, new):
    """`x` with `old` replaced by `new` in every key and text."""
    if isinstance(x, dict):
        return {renamed(k, old, new): renamed(v, old, new) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [renamed(v, old, new) for v in x]
    return x.replace(old, new) if isinstance(x, str) else x


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    ui = importlib.import_module(_ext.MODULE + ".daz")
    importer.arkit.TABLES["Genesis9"] = {**TABLE, **HALF}
    importer.arkit.TABLES["Genesis8"] = MIXED
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True)
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)
        report = importer.import_package(src, bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        bones = {b["name"]: b for b in fig["skeleton"]}
        targets = arkit.layer(fig["controls"], fig["name"], TABLE)["targets"]

        # the layer: three names, a warning for the other 49, hidden own values, listed first in the panel
        info["report_sliders"] = report["sliders"]["CubeFigure"]
        checks["report_arkit"] = report["sliders"]["CubeFigure"].get("arkit") == 3
        info["warnings"] = [w for w in report["warnings"] if "cap_base.png" not in w]
        checks["missing_names_warned"] = [w.split(": ", 1)[1] for w in info["warnings"]] == [
            "1 ARKit names have no slider (send their groups from Daz to use them): eyeBlinkLeft",
            "48 ARKit names have no counterpart on this figure: eyeLookDownLeft, eyeLookInLeft, eyeLookOutLeft, "
            "eyeLookUpLeft, eyeSquintLeft, eyeWideLeft and 42 more"]
        ui_range = arm.id_properties_ui("jawLeft").as_dict()
        checks["name_properties"] = all(arm.get(n) == 0.0 for n in TABLE) and (ui_range["min"], ui_range["max"]) == \
            (0.0, 1.0)
        owns = [arkit.own_property(SMILE), arkit.own_property(HAPPY)]
        checks["own_properties_hidden"] = all(n in arm.keys() and n.startswith("_") for n in owns)
        checks["panel_lists_names_first"] = [s["prop"] for s in ui.slider_items(arm)][:3] == list(TABLE)
        info["own_driver_expressions"] = [fc.driver.expression for fc in arm.animation_data.drivers
                                          if fc.data_path.startswith('["_dbb_own:')]

        upper = arm.pose.bones["upper"]
        xi, xs = importer.channel_map(bones["upper"])["x"]

        def set_values(user, names):
            for cid, v in user.items():
                arm[sliders.property_name(cid)] = v
            for n in TABLE:
                arm[n] = names.get(n, 0.0)
            arm.update_tag()

        def errors(own, upper_x):
            world, verts, values = daz_model(fig, own, upper_x)
            bpy.context.view_layer.update()
            worst = 0.0
            for b in fig["skeleton"]:
                head, _tail, end = posed_bone_points(arm, b["name"], b["end"])
                w = world[b["name"]]
                worst = max(worst, max_error([head, end], [axes.transform_point(w, b["center"]),
                                                           axes.transform_point(w, b["end"])]))
            return worst, max_error(evaluated_vertices(mesh), verts), values

        def record(label, own, upper_x, expect_ok=True):
            bone_err, vert_err, values = errors(own, upper_x)
            info[f"{label}_error_cm"] = [bone_err, vert_err]
            info[f"{label}_own"] = own
            ok = bone_err < TOL_CM and vert_err < TOL_CM
            checks[label] = ok if expect_ok else (bone_err > 100 * TOL_CM or vert_err > 100 * TOL_CM)
            return values

        exported = {SMILE: synth.SMILE, HAPPY: synth.HAPPY}
        record("imported", exported, synth.UPPER_X)
        cases = [  # (label, the user's own values, ARKit values, upper's X rotation)
            ("arkit_only", exported, {"jawLeft": 0.2, "jawRight": 0.6, "jawOpen": 0.3}, synth.UPPER_X),
            ("arkit_and_user", {SMILE: -0.3, HAPPY: 0.9}, {"jawLeft": 0.7, "jawRight": 0.2, "jawOpen": 0.6},
             synth.UPPER_X),
            ("clamped_low", {SMILE: -0.8, HAPPY: 0.0}, {"jawRight": 0.9}, synth.UPPER_X),
            ("reposed", {SMILE: -0.3, HAPPY: 0.9}, {"jawLeft": 0.7, "jawRight": 0.2, "jawOpen": 0.6}, 60.0),
        ]
        for label, user, names, upper_x in cases:
            upper.rotation_euler[xi] = xs * math.radians(upper_x)
            set_values(user, names)
            record(label, arkit.own_values(user, targets, names), upper_x)
        own_b = arkit.own_values(cases[1][1], targets, cases[1][2])
        checks["clamped_cases_clamp"] = abs(own_b[HAPPY] - 1.0) < 1e-12 and abs(
            arkit.own_values(cases[2][1], targets, cases[2][2])[SMILE] + 1.0) < 1e-12
        checks["arkit_moves_smile"] = abs(own_b[SMILE] - (-0.3 + 0.7 - 0.2)) < 1e-12

        # back to Daz (still the "reposed" case): the preset carries the sums as the sliders' own values
        content = os.path.join(tmp, "content")
        os.makedirs(content)
        r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, "pkg"), pose_name="ARKit")
        urls = preset_values(r["assets"][0]["path"])
        smile_url, happy_url = "name://@selection#Smile:?value/value", "name://@selection#Happy:?value/value"
        info["preset_slider_values"] = [urls.get(smile_url), urls.get(happy_url)]
        checks["preset_has_sums"] = abs(urls[smile_url] - own_b[SMILE]) < 1e-9 and \
            abs(urls[happy_url] - own_b[HAPPY]) < 1e-9
        checks["export_no_warnings"] = not r["warnings"]

        def load_errors(preset):
            world, verts, _values = daz_load(fig, preset)
            bpy.context.view_layer.update()
            worst = 0.0
            for b in fig["skeleton"]:
                head, _tail, end = posed_bone_points(arm, b["name"], b["end"])
                w = world[b["name"]]
                worst = max(worst, max_error([head, end], [axes.transform_point(w, b["center"]),
                                                           axes.transform_point(w, b["end"])]))
            return worst, max_error(evaluated_vertices(mesh), verts)

        info["back_to_daz_error_cm"] = load_errors(urls)
        checks["back_to_daz"] = max(info["back_to_daz_error_cm"]) < TOL_CM
        # negative control: a preset with the user's own values only
        user_only = dict(urls, **{smile_url: cases[3][1][SMILE], happy_url: cases[3][1][HAPPY]})
        info["negative_user_values_only_error_cm"] = load_errors(user_only)
        checks["negative_user_values_only"] = max(info["negative_user_values_only_error_cm"]) > 100 * TOL_CM

        # negative control: the model with the signs flipped
        flipped = [dict(t, terms=[[n, -w] for n, w in t["terms"]]) for t in targets]
        record("negative_signs_flipped", arkit.own_values(cases[3][1], flipped, cases[3][2]), 60.0, expect_ok=False)
        # negative control: Smile's drivers read the user's value without the ARKit names
        own_smile = arkit.own_property(SMILE)
        arm.driver_remove(importer.prop_path(own_smile))
        arm[own_smile] = cases[3][1][SMILE]
        record("negative_without_arkit", own_b, 60.0, expect_ok=False)

        # Reset (the sidebar's button) zeroes the names too
        with bpy.context.temp_override(active_object=arm, object=arm):
            done = bpy.ops.object.dbb_reset_sliders()
        checks["reset"] = done == {"FINISHED"} and all(arm[n] == 0.0 for n in TABLE) and \
            arm[sliders.property_name(SMILE)] == 0.0

        # a figure whose names move several sliders each, some of them shared
        manifest, objects = synth.cube_figure_package(sliders=True)
        manifest, objects = renamed([manifest, objects], "CubeFigure", "Genesis8Cube")
        src = os.path.join(tmp, "mixed")
        package.write_package(src, manifest, objects)
        report = importer.import_package(src, bpy.context)
        arm = bpy.data.objects[report["armatures"]["Genesis8Cube"]]
        mesh = bpy.data.objects[report["objects"]["Genesis8Cube"]["object"]]
        info["mixed_warnings"] = [w for w in report["warnings"] if "ARKit" in w]
        checks["mixed_said"] = len(info["mixed_warnings"]) == 2 and "49 ARKit names have no counterpart" in \
            info["mixed_warnings"][0] and "its 3 ARKit names move the figure's own face controls, which only come " \
            "close" in info["mixed_warnings"][1]
        smile, happy = SMILE.replace("CubeFigure", "Genesis8Cube"), HAPPY.replace("CubeFigure", "Genesis8Cube")
        upper = arm.pose.bones["upper"]
        xi, xs = importer.channel_map(bones["upper"])["x"]
        upper.rotation_euler[xi] = xs * math.radians(60.0)
        for cid, v in {smile: 0.1, happy: 0.05}.items():
            arm[sliders.property_name(cid)] = v
        for n, v in {"mouthSmileLeft": 0.5, "mouthSmileRight": 0.6, "jawOpen": 0.4}.items():
            arm[n] = v
        arm.update_tag()
        # by hand, from MIXED; the model is the same figure's under its first name
        own = {SMILE: 0.1 + 0.8 * 0.5 - 0.5 * 0.6, HAPPY: 0.05 + 0.5 * 0.5 + 0.75 * 0.4}
        info["mixed_error_cm"] = errors(own, 60.0)[:2]
        checks["mixed"] = max(info["mixed_error_cm"]) < TOL_CM
        checks["mixed_negative"] = max(errors({**own, HAPPY: 0.05 + 0.75 * 0.4}, 60.0)[:2]) > 100 * TOL_CM
        content = os.path.join(tmp, "content8")
        os.makedirs(content)
        r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, "pkg8"), pose_name="Mixed")
        urls = preset_values(r["assets"][0]["path"])
        info["mixed_preset"] = [urls.get(smile_url), urls.get(happy_url)]
        checks["mixed_back_to_daz"] = abs(urls[smile_url] - own[SMILE]) < 1e-6 and \
            abs(urls[happy_url] - own[HAPPY]) < 1e-6

    _ext.finish(args, checks, info)


main()
