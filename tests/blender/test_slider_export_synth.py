# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.2, Blender side: the pose preset "Blender to Daz" writes carries the sliders back.

Run: cargo xtask blender-run --version all tests/blender/test_slider_export_synth.py
No Daz content involved (crates/dbb-synth, `sliders=True`). Imports the cube figure with its sliders Smile and Happy,
sets other slider values and a new pose, exports the pose and models what Daz shows once the preset is loaded as Daz
loads it (spec/FORMAT.md "Sliders", "DSON assets written by Blender to Daz"; plan item 17.2): the sliders' own values
from the modifier URLs, every bone channel's own value from the preset plus what its formula adds (the twist bone tip,
the sliders' offsets, lower's constant formula like Genesis 9's eyes; synth.daz_preset_pose), joint centres where the
sliders put them. That model must put every bone and vertex where Blender shows them, and the manifest's `shown` must
give what Daz shows. Negative controls: channels measured about the rest centres (the exporter before plan item 9.2),
the preset's slider values not set in Daz, and a preset of what Daz shows (before plan item 17.2: the twist and the
constant twice).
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
from _checks import bone_error, daz_skinned, evaluated_vertices, max_error  # noqa: E402
from dbb_format import dson, package, pose, sliders  # noqa: E402

TOL_CM = 1e-4
SMILE, HAPPY = "CubeFigure:Smile", "CubeFigure:Happy"
TIP_X, LOWER_Y = "name://@selection/tip:?rotation/x/value", "name://@selection/lower:?rotation/y/value"


def preset_values(path):
    duf = dson.read_dson(path)
    return {a["url"]: a["keys"][0][1] for a in duf["scene"]["animations"]}


def channels_of(fig, urls):
    """The bone channels of a preset (url -> value), BonePose-like."""
    out = []
    for b in fig["skeleton"]:
        pre = f"name://@selection/{b['name']}:?"
        out.append({"bone": b["name"],
                    "rotation": [urls[pre + f"rotation/{a}/value"] for a in "xyz"],
                    "translation": [urls[pre + f"translation/{a}/value"] for a in "xyz"],
                    "scale": [urls[pre + f"scale/{a}/value"] for a in "xyz"],
                    "general_scale": urls[pre + "scale/general/value"]})
    return out


def urls_of(channels):
    """url -> value of BonePose-like channels' rotations and translations."""
    out = {}
    for c in channels:
        for k in ("rotation", "translation"):
            for a, v in zip("xyz", c[k]):
                out[f"name://@selection/{c['bone']}:?{k}/{a}/value"] = v
    return out


def slider_own(fig, urls):
    return {c["id"]: urls[f"name://@selection#{dson.quote(sliders.modifier_name(c['id'], fig['name']))}:?value/value"]
            for c in fig["controls"] if c["slider"]}


def daz_load(fig, urls, set_sliders=True):
    """(world matrices by bone, posed vertices, control values) Daz shows after loading the preset `urls` (url ->
    value; own values, Daz adding what formulas give). Without `set_sliders` the sliders keep the values they had when
    Daz sent the figure."""
    own = slider_own(fig, urls) if set_sliders else None
    channels = channels_of(fig, urls)
    channels, values = synth.daz_preset_pose(fig, channels, own)
    centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
    world = pose.world_matrices(fig["skeleton"], channels, centers=centers)
    _, out = daz_skinned(fig, world, lambda m: values[m["control"]] if m["control"] else m["value"])
    return world, out, values


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True, constant=True)
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)
        report = importer.import_package(src, bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        bones = {b["name"]: b for b in fig["skeleton"]}
        runs = 0

        def export(label, own_values=True):
            nonlocal runs
            runs += 1
            content = os.path.join(tmp, f"content-{runs}")
            os.makedirs(content)
            r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, f"pkg-{runs}"),
                                       pose_name=label)
            info[f"{label}_warnings"] = r["warnings"]
            info[f"{label}_sliders"] = r.get("sliders")
            urls = preset_values(r["assets"][0]["path"])
            if not own_values:
                return r, urls
            # `shown`: what Daz shows of the channels whose own value differs from it
            shows, _values = synth.daz_preset_pose(fig, channels_of(fig, urls), slider_own(fig, urls))
            want = {u: [v] for u, v in urls_of(shows).items() if abs(v - urls[u]) > 1e-4}
            got = r["assets"][0].get("shown", {})
            checks[f"{label}_shown"] = sorted(got) == sorted(want) and all(
                abs(got[u][0] - want[u][0]) < 1e-4 and len(got[u]) == 1 for u in want)
            info[f"{label}_shown"] = sorted(got)
            return r, urls

        def errors(urls, set_sliders=True):
            world, verts, values = daz_load(fig, urls, set_sliders)
            bpy.context.view_layer.update()
            return bone_error(arm, fig["skeleton"], world), max_error(evaluated_vertices(mesh), verts), values

        def record(label, urls, expect_ok=True, set_sliders=True):
            bone_err, vert_err, values = errors(urls, set_sliders)
            info[f"{label}_error_cm"] = [bone_err, vert_err]
            ok = bone_err < TOL_CM and vert_err < TOL_CM
            checks[label] = ok if expect_ok else (bone_err > 100 * TOL_CM or vert_err > 100 * TOL_CM)
            return values

        # as imported: the sliders come back at the values Daz exported
        r, urls = export("As imported")
        checks["slider_urls_as_imported"] = (urls.get("name://@selection#Smile:?value/value") == synth.SMILE
                                             and urls.get("name://@selection#Happy:?value/value") == synth.HAPPY)
        checks["sliders_reported"] = r.get("sliders") == 2 and not r["warnings"]
        record("as_imported", urls)

        # other slider values and a new pose: upper re-bent, lower turned and moved, tip moved where Happy moves it
        other = {SMILE: -0.3, HAPPY: 0.9}
        for cid, v in other.items():
            arm[sliders.property_name(cid)] = v
        arm.update_tag()
        cmap = importer.channel_map(bones["upper"])
        xi, xs = cmap["x"]
        arm.pose.bones["upper"].rotation_euler[xi] = xs * math.radians(60.0)
        arm.pose.bones["lower"].rotation_euler = (math.radians(15.0), math.radians(-10.0), math.radians(5.0))
        arm.pose.bones["lower"].location = (0.004, -0.002, 0.003)
        arm.pose.bones["tip"].location = (0.0, 0.01, 0.0)
        bpy.context.view_layer.update()
        r, urls = export("Changed")
        smile_name, happy_name = "name://@selection#Smile:?value/value", "name://@selection#Happy:?value/value"
        info["changed_slider_urls"] = [urls.get(smile_name), urls.get(happy_name)]
        checks["slider_urls_changed"] = (abs(urls.get(smile_name, 9) - other[SMILE]) < 1e-9
                                         and abs(urls.get(happy_name, 9) - other[HAPPY]) < 1e-9)
        values = record("changed", urls)
        # the centre really moved, so the negative controls below measure something
        info["changed_upper_centre"] = [values["upper:XOrigin"], values["upper:YOrigin"]]
        checks["changed_centre_moved"] = abs(values["upper:YOrigin"] - 10.0) > 0.5 and values["upper:XOrigin"] > 0.5

        # negative control: channels measured about the rest centres (the exporter before plan item 9.2)
        saved = exporter.moved_centres
        exporter.moved_centres = lambda context, arm: {}
        try:
            _r, urls_rest = export("Rest centres")
        finally:
            exporter.moved_centres = saved
        record("negative_rest_centres", urls_rest, expect_ok=False)
        # negative control: Daz does not set the sliders (they keep the values it sent)
        record("negative_sliders_not_set", urls, expect_ok=False, set_sliders=False)
        # negative control: a preset of what Daz shows (before plan item 17.2)
        saved = exporter.own_channels
        exporter.own_channels = lambda arm, formulas, shown: (shown, None)
        try:
            _r, urls_shown = export("Shown values", own_values=False)
        finally:
            exporter.own_channels = saved
        record("negative_shown_values", urls_shown, expect_ok=False)
        checks["shown_values_differ"] = (abs(urls_shown[TIP_X] - urls[TIP_X]) > 1.0
                                         and abs(urls_shown[LOWER_Y] - urls[LOWER_Y] - synth.CONSTANT_Y) < 1e-6)

    _ext.finish(args, checks, info)


if __name__ == "__main__":  # test_arkit_synth.py imports daz_load
    main()
