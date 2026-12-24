# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2 acceptance 2, Blender side: for every shot of a tests/daz/light_compare.dsa run made with
`accept make-job light --accept`, import its package (camera, lights, plate, environment, tone mapper) into a fresh
scene with the grey plane (Diffuse, the albedo Iray's plane has), render it in Cycles and compare with Iray's render,
both linear (Iray's PNG under gamma 2.2; Cycles' EXR times 2^exposure, the exposure the import set).

Run: cargo xtask blender-run --version all tests/blender/light_compare.py -- --run work/daz-runs/<run>
(set ROPEWAY_BLENDER_TIMEOUT=3600). Writes light-compare-<version>.json and the Cycles renders (EXR) into the run.

Checks (shot["check"] from the job):
  - brightness: the plane's centre (4 x 4 px) within 5% of Iray's: every kind of light at two fluxes and two
    distances, not photometric ones, close-ups, cylinders of several sizes and distances (lying, standing, seen), the
    dome's strength, the tone mapper's ISO, shutter, f-stop and off;
  - spot: along the row through the centre, every 2 x 2 px patch Iray lights above a fifth of the centre within 10%,
    and none lit where Iray is dark (photometric and not, rectangle and disc spots);
  - colour: the centre's chromaticity per channel within 3% (three temperatures, a tinted light, a tinted dome, an
    emitter at 2700 K, the sun and sky at sun elevations 3-85 degrees, the sky alone, half the sun), its brightness
    within 5%;
  - dome: each of the 6 views of the direction map, its four quadrants' mean colours within 5% of the brightest
    channel (Dome Rotation and Orientation);
  - the sun of the imported sky within 2 degrees of where Daz puts it (noon);
  - every package came in: its lights (and back lights), the world, the exposure the tone mapper gives;
  - negative controls: the exposure left at 0, the dome's rotation dropped, the spot's falloff dropped, a light's
    temperature dropped, the sun and sky's per-channel scaling dropped: each check fails.
approximate shots (a sphere and a cylinder spot, a Two Sided cylinder) are recorded, not checked.
"""

import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import lights as L  # noqa: E402

ALBEDO = 0.4956  # Iray's plane (work/light-fit.json "albedo"; light_job.rs ALBEDO)
SAMPLES = 256
CLIP = 0.85
BRIGHT = 0.05
SPOT = 0.10
COLOUR = 0.03
DOME = 0.05
SUN_DEG = 2.0
NEGATIVE = {"point-1500-100": "exposure", "spot-60-20": "spot_profile", "temperature-2700": "temperature",
            "sky-v-14": "sky_scaling"}
NEGATIVE_DOME = "dome-rot90x30"


def load(path, decode):
    """Linear RGB, (h, w, 3), row 0 at the top; decode: 'gamma22' (Iray's PNG), 'raw' (Iray's PNG with tone mapping
    off: no gamma) or 'linear' (EXR)."""
    img = bpy.data.images.load(path, check_existing=False)
    if decode != "linear":
        img.colorspace_settings.name = "Non-Color"  # raw stored values, decoded here
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1, :, :3].astype(np.float64)
    if decode == "gamma22":
        px = px ** 2.2
    return px


def lum(c):
    c = np.asarray(c)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def patch(px, cx, cy, r):
    return px[cy - r:cy + r, cx - r:cx + r].reshape(-1, 3).mean(axis=0)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.sample_clamp_direct = 0.0
    scene.cycles.sample_clamp_indirect = 0.0
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.gamma = 1.0
    scene.render.film_transparent = False
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    return importer, scene


def make_plane(scene):
    """Iray's plane: 20 m square at Daz's y = 0 facing +Y, Blender's z = 0 facing +Z; Lambertian, ALBEDO grey."""
    me = bpy.data.meshes.new("dbbPlane")
    me.from_pydata([(-10.0, -10.0, 0.0), (10.0, -10.0, 0.0), (10.0, 10.0, 0.0), (-10.0, 10.0, 0.0)], [],
                   [(0, 1, 2, 3)])
    mat = bpy.data.materials.new("dbbGrey")
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs["Color"].default_value = (ALBEDO, ALBEDO, ALBEDO, 1.0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    me.materials.append(mat)
    obj = bpy.data.objects.new("dbbPlane", me)
    scene.collection.objects.link(obj)
    return obj


def render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return load(path, "linear") * 2.0 ** scene.view_settings.exposure


def brightness(iray, cyc):
    h, w, _ = iray.shape
    i, c = patch(iray, w // 2, h // 2, 2), patch(cyc, w // 2, h // 2, 2)
    peak = float(iray[h // 2 - 2:h // 2 + 2, w // 2 - 2:w // 2 + 2].max())
    return {"ratio": float(lum(c) / max(lum(i), 1e-12)), "iray": i.tolist(), "cycles": c.tolist(), "iray_peak": peak}


def chroma_errors(i, c):
    """Per channel: the relative difference of the chromaticities (colour / luminance); a channel under a tenth of
    the luminance by its absolute difference over 0.1."""
    ci = np.asarray(i) / max(lum(i), 1e-12)
    cc = np.asarray(c) / max(lum(c), 1e-12)
    return [float(abs(b - a) / max(a, 0.1)) for a, b in zip(ci, cc)]


def spot_profile(iray, cyc):
    h, w, _ = iray.shape
    cy, cx = h // 2, w // 2
    centre = lum(patch(iray, cx, cy, 1))
    out = []
    for dx in range(0, w // 2 - 1, 3):
        i, c = lum(patch(iray, cx + dx, cy, 1)), lum(patch(cyc, cx + dx, cy, 1))
        if i >= 0.2 * centre:
            out.append({"dx": dx, "iray": float(i / centre), "ratio": float(c / i)})
        elif c >= 0.2 * centre:  # Cycles lights it, Iray barely
            out.append({"dx": dx, "iray": float(i / centre), "ratio": float(c / max(i, 1e-12))})
    return out


def spot_ok(profile):
    return bool(profile) and all(abs(p["ratio"] - 1.0) <= SPOT for p in profile)


def dome_quadrants(iray, cyc):
    """Largest difference of the four quadrants' mean colours, over the brightest channel of Iray's."""
    h, w, _ = iray.shape
    worst = 0.0
    for ys in (slice(0, h // 2), slice(h // 2, h)):
        for xs in (slice(0, w // 2), slice(w // 2, w)):
            i = iray[ys, xs].reshape(-1, 3).mean(axis=0)
            c = cyc[ys, xs].reshape(-1, 3).mean(axis=0)
            worst = max(worst, float(np.abs(c - i).max() / max(i.max(), 1e-12)))
    return worst


def sun_seen(scene, plane, path):
    """Where the imported sky's sun is: a 10 mm camera looking up (+Z, 121 degrees across), its brightest pixel."""
    data = bpy.data.cameras.new("dbbUp")
    data.lens, data.sensor_width, data.sensor_fit = 10.0, 36.0, "HORIZONTAL"
    cam = bpy.data.objects.new("dbbUp", data)
    scene.collection.objects.link(cam)
    cam.rotation_euler = (math.pi, 0.0, 0.0)  # local X = X, local Y = -Y, looks along +Z
    scene.camera = cam
    if plane is not None:
        plane.hide_render = True
    # the sky itself, also where Daz does not draw the dome (the camera would see black)
    nt = scene.world.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND" and n.inputs["Color"].is_linked)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    n = 256
    scene.render.resolution_x = scene.render.resolution_y = n
    scene.cycles.samples = 4
    px = render(scene, path)
    y, x = np.unravel_index(int(np.argmax(lum(px))), px.shape[:2])
    t = 18.0 / 10.0
    u, v = ((x + 0.5) / n * 2.0 - 1.0) * t, (1.0 - (y + 0.5) / n * 2.0) * t
    d = np.array([u, -v, 1.0])
    return (d / np.linalg.norm(d)).tolist()


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    truth = json.load(open(os.path.join(run, "truth.json"), encoding="utf-8"))
    shots = [s for s in truth["shots"] if s.get("package")]
    info = {"version": version, "shots": {}, "errors": {}, "negative": {}}
    imported_ok = True
    for shot in shots:
        name = shot["group"]
        res = {"check": shot.get("check")}
        info["shots"][name] = res
        try:
            importer, scene = fresh()
            plane = make_plane(scene) if shot["plane"] else None
            folder = os.path.join(run, shot["package"])
            manifest = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
            report = importer.import_package(folder, bpy.context, set_world=True, set_camera=True)
            res["warnings"] = report["warnings"]
            # what came in: every light Daz made for the shot, in the package and in Blender (a Two Sided area light
            # also its back), the world, the exposure
            recs = manifest.get("lights") or []
            want = -1  # the package lost a light
            if len(recs) == len(shot["lights"]):
                specs = [L.blender_light(r) for r in recs]  # a Two Sided area light: and its back
                want = sum(2 if b["back"] and b["type"] == "AREA" else 1 for b in specs)
            got = sum(len(v["objects"]) for v in report["lights"].values())
            exposure = L.exposure(manifest["tone_mapping"]) if manifest.get("tone_mapping") else None
            res["imported"] = {"lights": [got, want], "world": report["scene"].get("world"),
                               "exposure": [scene.view_settings.exposure, exposure]}
            if got != want or not report["scene"].get("world") or exposure is None or \
                    abs(scene.view_settings.exposure - exposure) > 1e-4:
                imported_ok = False
            scene.render.resolution_x = scene.render.resolution_y = shot["size"]
            out = os.path.join(run, f"cycles-{version}-{shot['package'][4:]}.exr")
            cyc = render(scene, out)
            # with tone mapping off Iray writes the values without gamma (platform-facts.md "Lights and environment")
            off = not shot["tonemapper"].get("Tone Mapping Enable", True)
            iray = load(os.path.join(run, shot["file"]), "raw" if off else "gamma22")
            check = shot.get("check")
            if check == "dome":
                res["dome"] = dome_quadrants(iray, cyc)
                res["iray_peak"] = float(iray.max())
            else:
                res.update(brightness(iray, cyc))
            if check == "spot":
                res["profile"] = spot_profile(iray, cyc)
            if check == "colour":
                res["chroma"] = chroma_errors(res["iray"], res["cycles"])
            # negative controls: what each check guards against, dropped
            neg = NEGATIVE.get(name) or ("dome_rotation" if name.startswith(NEGATIVE_DOME) else None)
            if neg:
                if neg == "exposure":
                    scene.view_settings.exposure = 0.0
                elif neg == "dome_rotation":
                    m = next(n for n in scene.world.node_tree.nodes if n.type == "MAPPING")
                    m.inputs["Rotation"].default_value = (0.0, 0.0, 0.0)
                elif neg == "spot_profile":
                    light = next(o for o in scene.objects if o.type == "LIGHT")
                    nt = light.data.node_tree
                    for link in list(nt.links):
                        if link.to_socket.name == "Strength":
                            nt.links.remove(link)
                    next(n for n in nt.nodes if n.type == "EMISSION").inputs["Strength"].default_value = 1.0
                elif neg == "temperature":
                    light = next(o for o in scene.objects if o.type == "LIGHT")
                    light.data.use_temperature = False
                elif neg == "sky_scaling":  # Blender's sky as it is, at the strength the table is relative to
                    for n in scene.world.node_tree.nodes:
                        if n.type == "MIX" and n.blend_type == "MULTIPLY":
                            n.inputs["B"].default_value = (1.0, 1.0, 1.0, 1.0)
                cn = render(scene, os.path.join(run, f"cycles-{version}-negative-{shot['package'][4:]}.exr"))
                if neg == "dome_rotation":
                    info["negative"].setdefault(neg, []).append(dome_quadrants(iray, cn))
                elif neg == "spot_profile":
                    info["negative"][neg] = spot_profile(iray, cn)
                elif neg in ("temperature", "sky_scaling"):
                    b = brightness(iray, cn)
                    info["negative"][neg] = chroma_errors(b["iray"], b["cycles"]) + [abs(b["ratio"] - 1.0)]
                else:
                    info["negative"][neg] = brightness(iray, cn)["ratio"]
            if name == "sky-plane-noon":
                sky = manifest["environment"]["sun_sky"]
                d = L.sun_direction(sky)
                want_dir = [d[0], -d[2], d[1]]
                seen = sun_seen(scene, plane, os.path.join(run, f"cycles-{version}-sun-up.exr"))
                cos = max(-1.0, min(1.0, sum(a * b for a, b in zip(seen, want_dir))))
                info["sun"] = {"seen": seen, "daz": want_dir, "degrees": math.degrees(math.acos(cos))}
        except Exception as e:  # recorded; the shot's check then fails
            info["errors"][name] = f"{type(e).__name__}: {e}"

    def ok(res):
        if "ratio" not in res and "dome" not in res:
            return False
        check = res["check"]
        if res["iray_peak"] >= CLIP:  # Iray clipped: the shot's exposure is wrong, nothing to compare
            return False
        if check == "dome":
            return res["dome"] <= DOME
        good = abs(res["ratio"] - 1.0) <= BRIGHT
        if check == "spot":
            good = good and spot_ok(res["profile"])
        if check == "colour":
            good = good and all(e <= COLOUR for e in res["chroma"])
        return good

    groups = {}
    for name, res in info["shots"].items():
        if res["check"] != "approximate":
            groups.setdefault(res["check"], []).append(ok(res) and name not in info["errors"])
    checks = {f"{k}_shots": bool(v) and all(v) for k, v in sorted(groups.items())}
    checks["no_errors"] = not info["errors"]
    checks["imported"] = imported_ok
    checks["sky_sun_direction"] = "sun" in info and info["sun"]["degrees"] <= SUN_DEG
    neg = info["negative"]
    checks["negative_exposure"] = "exposure" in neg and abs(neg["exposure"] - 1.0) > BRIGHT
    checks["negative_dome_rotation"] = len(neg.get("dome_rotation", [])) == 6 and \
        sum(q > DOME for q in neg["dome_rotation"]) >= 4
    checks["negative_spot_profile"] = "spot_profile" in neg and not spot_ok(neg["spot_profile"])
    checks["negative_temperature"] = "temperature" in neg and any(e > COLOUR for e in neg["temperature"][:3])
    checks["negative_sky_scaling"] = "sky_scaling" in neg and (any(e > COLOUR for e in neg["sky_scaling"][:3])
                                                                or neg["sky_scaling"][3] > BRIGHT)
    info["approximate"] = {n: {k: r.get(k) for k in ("ratio", "iray_peak")} for n, r in info["shots"].items()
                           if r["check"] == "approximate"}
    info["failed"] = sorted(n for n, r in info["shots"].items() if r["check"] != "approximate" and not ok(r))
    _ext.finish(args, checks, info, os.path.join(run, f"light-compare-{version}.json"))


main()
