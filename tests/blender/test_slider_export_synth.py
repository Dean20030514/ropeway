"""Plan item 9.2, Blender side: the pose preset "Blender to Daz" writes carries the sliders back.

Run: python -I tools/blender_run.py --version all tests/blender/test_slider_export_synth.py
No Daz content involved (dbb_format.synth, `sliders=True`). Imports the cube figure with its sliders Smile and Happy,
sets other slider values and a new pose, exports the pose and models what Daz shows once "Load from Blender" has set
the preset (format/SPEC.md "Sliders", "DSON assets written by Blender to Daz"): the sliders' own values from the
modifier URLs, every bone channel at the preset's value, joint centres where the sliders put them. That model must put
every bone and vertex where Blender shows them. Negative controls: channels measured about the rest centres (the
exporter before plan item 9.2), and the preset's slider values not set in Daz.
"""

import importlib
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import axes, dson, formula, package, pose, sliders, synth  # noqa: E402

TOL_CM = 1e-4
SMILE, HAPPY = "CubeFigure:Smile", "CubeFigure:Happy"


def preset_values(path):
    duf = dson.read_dson(path)
    return {a["url"]: a["keys"][0][1] for a in duf["scene"]["animations"]}


def daz_load(fig, urls, set_sliders=True):
    """(world matrices by bone, posed vertices, control values) Daz shows after Load from Blender set the preset
    `urls` (url -> value). Without `set_sliders` the sliders keep the values they had when Daz sent the figure."""
    own = {}
    if set_sliders:
        for c in fig["controls"]:
            if c["slider"]:
                name = sliders.modifier_name(c["id"], fig["name"])
                own[c["id"]] = urls[f"name://@selection#{dson.quote(name)}:?value/value"]
    channels = []
    for b in fig["skeleton"]:
        pre = f"name://@selection/{b['name']}:?"
        channels.append({"bone": b["name"],
                         "rotation": [urls[pre + f"rotation/{a}/value"] for a in "xyz"],
                         "translation": [urls[pre + f"translation/{a}/value"] for a in "xyz"],
                         "scale": [urls[pre + f"scale/{a}/value"] for a in "xyz"],
                         "general_scale": urls[pre + "scale/general/value"]})
    rot = {c["bone"]: c["rotation"] for c in channels}
    values = formula.evaluate({c["id"]: c for c in fig["controls"]},
                              lambda s: rot[s["bone"]]["xyz".index(s["axis"])], own)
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
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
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
        runs = 0

        def export(label):
            nonlocal runs
            runs += 1
            content = os.path.join(tmp, f"content-{runs}")
            os.makedirs(content)
            r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, f"pkg-{runs}"),
                                       pose_name=label)
            info[f"{label}_warnings"] = r["warnings"]
            info[f"{label}_sliders"] = r.get("sliders")
            return r, preset_values(r["assets"][0]["path"])

        def errors(urls, set_sliders=True):
            world, verts, values = daz_load(fig, urls, set_sliders)
            bpy.context.view_layer.update()
            worst = 0.0
            for b in fig["skeleton"]:
                head, _tail, end = posed_bone_points(arm, b["name"], b["end"])
                w = world[b["name"]]
                worst = max(worst, max_error([head, end], [axes.transform_point(w, b["center"]),
                                                           axes.transform_point(w, b["end"])]))
            return worst, max_error(evaluated_vertices(mesh), verts), values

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

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


if __name__ == "__main__":  # test_arkit_synth.py imports daz_load
    main()
