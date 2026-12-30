# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The view of the scene as Iray's tone mapping shows a render (root plan item 113, spec/FORMAT.md "ToneMapping"):
importing with match_colors. Run by `cargo xtask blender-run`. Generated data only.

What the view makes of known radiances is read from an image saved as rendered (Image.save_render), against Iray's
formula written out here (as platform-facts.md "Tone mapping" has it), not taken from dbb_format:
  - greys within 3/255 at the old defaults (Burn Highlights 0.25, Crush Blacks 0.2) and at others, at an exposure other
    than Daz's too; at Daz's defaults, where no curve is laid, within 3/255 from 0.05 up and 6.5/255 below; skin and strong colours within COLOURS on average. Negative controls: AgX, and the
    old defaults without the curve, are off by far more;
  - without match_colors or set_world, for a second package through one-click import, with the preference off, and with
    Daz's tone mapping off the view stays as it was, but for the exposure;
  - what is not carried over is named in the warnings;
  - an import that fails puts back the user's own view, curves included.
"""

import importlib
import os
import sys
import tempfile

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

GREY_TOL, DARK_TOL = 3.0, 6.5  # of 255
GREYS = (0.0, 0.01, 0.02, 0.05, 0.1, 0.18, 0.3, 0.5, 0.7, 0.9, 1.0, 1.4, 2.0, 5.0)
OTHERS = ((0.6, 0.36, 0.26), (0.3, 0.14, 0.09), (0.9, 0.62, 0.5), (0.7, 0.05, 0.04), (0.05, 0.4, 0.08), (0.04, 0.09, 0.6),
          (0.8, 0.7, 0.1), (1.5, 0.9, 0.6))
# (name, burn, crush, gamma, cm2 factor, whether a curve is needed, average difference allowed for OTHERS)
TONES = (("default", 1.0, 0.0, 2.2, 1.0, False, 3.0), ("old_default", 0.25, 0.2, 2.2, 1.0, True, 8.0),
         ("burn_half", 0.5, 0.0, 2.2, 1.0, True, 3.0), ("burn_none", 0.0, 0.0, 2.2, 1.0, True, 3.0),
         ("crushed", 1.0, 0.2, 2.2, 1.0, True, 10.0), ("gamma", 1.0, 0.0, 1.8, 1.0, True, 3.0),
         ("darker", 0.25, 0.2, 2.2, 0.01, True, 8.0))


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def iray(rgb, burn, crush, gamma):
    """What Iray shows of `rgb`, radiance after the exposure: 8-bit values, not rounded."""
    c = [x * (1.0 + burn * x) / (1.0 + x) for x in rgb]
    i = (0.212671 * c[0] + 0.715160 * c[1] + 0.072169 * c[2]) ** 0.5
    if i < 1.0:
        c = [x * i + x ** (1.0 + 2.0 * crush) * (1.0 - i) for x in c]
    return [255.0 * min(1.0, max(0.0, x)) ** (1.0 / gamma) for x in c]


def shown(scene, colors, scale, folder):
    """The 8-bit values the scene's view makes of `colors`, given after an exposure of `scale`."""
    img = bpy.data.images.new("Radiance", len(colors), 1, float_buffer=True)
    img.colorspace_settings.name = "Linear Rec.709"
    img.pixels.foreach_set([v for c in colors for v in (*(x / scale for x in c), 1.0)])
    img.update()
    settings, path = scene.render.image_settings, os.path.join(folder, "shown.png")
    settings.file_format, settings.color_mode, settings.color_depth = "PNG", "RGB", "16"
    scene.render.dither_intensity = 0.0
    img.save_render(path, scene=scene)
    out = bpy.data.images.load(path)
    out.colorspace_settings.name = "Non-Color"
    px = np.empty(len(colors) * 4, dtype=np.float32)
    out.pixels.foreach_get(px)
    for i in (img, out):
        bpy.data.images.remove(i)
    return px.reshape(-1, 4)[:, :3].astype(np.float64) * 255.0


def off(got, colors, tone):
    want = np.array([iray(c, *tone) for c in colors])
    return np.abs(got - want)


def mapping(tone):
    _name, burn, crush, gamma, cm2, *_ = tone
    return {"enabled": True, "film_iso": 100.0, "shutter_speed": 128.0, "f_stop": 8.0, "cm2_factor": cm2,
            "burn_highlights": burn, "crush_blacks": crush, "saturation": 1.0, "vignetting": 0.0, "gamma": gamma}


def write(folder, tone_mapping):
    manifest, objects = synth.add_cube_lights(*synth.cube_figure_package())
    manifest["environment"]["map"] = None
    manifest["tone_mapping"] = tone_mapping
    package.write_package(folder, manifest, objects)
    return folder


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install(), bpy.context.scene


def curves(view):
    m = view.curve_mapping
    return [m.use_clip, m.extend, [round(v, 5) for v in (*m.black_level, *m.white_level)],
            [[(round(p.location[0], 5), round(p.location[1], 5), p.handle_type) for p in c.points] for c in m.curves]]


def look(scene):
    v = scene.view_settings
    return [v.view_transform, v.look, round(v.gamma, 5), v.use_white_balance, v.use_curve_mapping, curves(v)]


def the_users(scene):
    """A view of the user's own, with curves."""
    v = scene.view_settings
    v.view_transform = "AgX"
    v.look, v.gamma, v.use_white_balance, v.use_curve_mapping = "AgX - Punchy", 1.2, True, True
    m = v.curve_mapping
    m.white_level = (2.0, 1.5, 1.25)
    m.curves[3].points.new(0.4, 0.55).handle_type = "VECTOR"
    m.curves[0].points.new(0.3, 0.2)
    m.update()
    return look(scene)


def tones(tmp, checks, info):
    greys = [(g, g, g) for g in GREYS]
    for tone in TONES:
        name, burn, crush, gamma, cm2, curved, allowed = tone
        importer, scene = fresh()
        report = importer.import_package(write(os.path.join(tmp, name), mapping(tone)), bpy.context)
        view = scene.view_settings
        # what spec/FORMAT.md "ToneMapping" says a pixel gets per unit of radiance
        scale = cm2 * (18.0 / 106.0) * 100.0 / 128.0 / (15.4 * 8.0 ** 2) * 2.0e4
        checks[f"{name}_exposure"] = abs(2.0 ** view.exposure / scale - 1.0) < 0.01
        scale = 2.0 ** view.exposure
        grey = off(shown(scene, greys, scale, tmp), greys, (burn, crush, gamma))
        other = off(shown(scene, OTHERS, scale, tmp), OTHERS, (burn, crush, gamma))
        rows = info["tones"][name] = {"grey": round(float(grey.max()), 2), "colours": [round(float(other.mean()), 2),
                                                                                       round(float(other.max()), 2)]}
        rows["got"] = [round(float(v), 1) for v in shown(scene, greys, scale, tmp)[:, 0]]
        rows["want"] = [round(iray(g, burn, crush, gamma)[0], 1) for g in greys]
        bright = np.array(GREYS) >= 0.05
        checks[f"{name}_greys"] = float(grey.max()) <= GREY_TOL if curved else \
            float(grey[bright].max()) <= GREY_TOL and float(grey.max()) <= DARK_TOL
        checks[f"{name}_colours"] = float(other.mean()) <= allowed
        checks[f"{name}_curve_when_needed"] = view.use_curve_mapping is curved
        checks[f"{name}_told"] = report["scene"].get("view_transform") == ["AgX", "Standard"] \
            and not any("tone mapping" in w for w in report["warnings"])
        if name == "old_default":
            view.use_curve_mapping = False
            without = off(shown(scene, greys, scale, tmp), greys, (burn, crush, gamma)).max()
            view.use_curve_mapping = True
            rows["without_curve"] = round(float(without), 2)
            checks["negative_without_curve"] = without > 5 * GREY_TOL
        if name == "default":
            view.view_transform = "AgX"
            agx = off(shown(scene, greys, scale, tmp), greys, (burn, crush, gamma)).max()
            rows["agx"] = round(float(agx), 2)
            checks["negative_agx"] = agx > 5 * GREY_TOL


def left_alone(tmp, checks, info):
    folder = write(os.path.join(tmp, "alone"), mapping(TONES[1]))
    for name, options in (("option_off", {"match_colors": False}), ("world_off", {"set_world": False})):
        importer, scene = fresh()
        before, exposure = the_users(scene), scene.view_settings.exposure
        importer.import_package(folder, bpy.context, **options)
        checks[f"{name}_leaves_the_view"] = look(scene) == before
        checks[f"{name}_exposure"] = (scene.view_settings.exposure != exposure) is (name == "option_off")
    # what the user had set beside the view transform is named, but not what an import before this one had put there
    importer, scene = fresh()
    the_users(scene)
    v = scene.view_settings
    v.view_transform, v.look, v.curve_mapping.tone = "Standard", "None", "FILMLIKE"
    said = [[w for w in importer.import_package(folder, bpy.context)["warnings"] if "Color Management" in w] for _ in range(2)]
    checks["replaced_ones_named"] = said == [
        ["replaced in the scene's Color Management: Gamma, White Balance, Curves"], []]
    checks["curve_tone"] = v.curve_mapping.tone == "STANDARD"

    # tone mapping off in Daz Studio
    importer, scene = fresh()
    before = the_users(scene)
    off_ = write(os.path.join(tmp, "off"), dict(mapping(TONES[1]), enabled=False))
    warnings = importer.import_package(off_, bpy.context)["warnings"]
    checks["tone_mapping_off"] = look(scene) == before and sum("Tone Mapping is off" in w for w in warnings) == 1

    # one-click import: the first package sets the view, the second leaves it; the preference stops both
    request = {"manifest": os.path.join(folder, "manifest.json"), "options": {}}
    _importer, scene = fresh()
    ok1 = module("link").import_request(request)[0]
    first = look(scene)
    mine = the_users(scene)
    ok2 = module("link").import_request(request)[0]
    checks["first_package_sets_it"] = ok1 and first[0] == "Standard" and first[4] is True
    checks["second_package_leaves_it"] = ok2 and look(scene) == mine
    _importer, scene = fresh()
    bpy.context.preferences.addons[_ext.MODULE].preferences.match_colors = False
    before = look(scene)
    ok = module("link").import_request(request)[0]
    checks["preference_off_leaves_it"] = ok and look(scene) == before and scene.view_settings.exposure != 0.0
    asked = module("link").import_request(dict(request, options={"set_world": True, "match_colors": True}))[0]
    checks["asked_for_beats_the_preference"] = asked and look(scene)[0] == "Standard"


def named(tmp, checks, info):
    tm = dict(mapping(TONES[1]), saturation=0.8, vignetting=2.0, burn_per_component=False, white_point=[1.0, 0.9, 0.8])
    importer, _scene = fresh()
    warnings = importer.import_package(write(os.path.join(tmp, "named"), tm), bpy.context)["warnings"]
    info["named"] = [w for w in warnings if "not carried over" in w]
    checks["lost_ones_named"] = len(info["named"]) == 1 and info["named"][0].endswith(
        ": Saturation, Vignetting, Burn Highlights Per Component, White Point")


def put_back(tmp, checks, info):
    folder = write(os.path.join(tmp, "fails"), mapping(TONES[1]))
    for name, setup in (("own_view", the_users), ("plain_view", look)):
        _importer, scene = fresh()
        before = setup(scene)
        rollback, lighting, seen = module("rollback"), module("lighting"), []

        def fail(*a, **k):
            real(*a, **k)
            seen.append(look(scene)[0])
            raise RuntimeError("planted failure")

        real, lighting.set_world = lighting.set_world, fail
        try:
            rollback.import_package(rollback.Snapshot(bpy.context), folder, bpy.context)
            message = None
        except rollback.Failed as e:
            message = e.outcome
        finally:
            lighting.set_world = real
        after = look(scene)
        info[f"put_back_{name}"] = {"message": message, "before": before, "after": after}
        checks[f"put_back_{name}"] = seen == ["Standard"] and after == before and "nothing was changed" in (message or "")


def main():
    args = _ext.script_args()
    checks, info = {}, {"tones": {}}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for part in (tones, left_alone, named, put_back):
            try:
                part(tmp, checks, info)
            except Exception as e:  # recorded; the part's other checks still run
                import traceback
                checks[f"{part.__name__}_ran"] = False
                info[part.__name__] = f"{e}\n{traceback.format_exc()[-900:]}"
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info)


main()
