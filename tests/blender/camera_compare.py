# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1 acceptance 2, Blender side: import the package of a tests/daz/camera_compare.dsa run (made with
`accept make-job camera --export`) and render every shot in Cycles through the imported camera, against Iray's renders.

Run: cargo xtask blender-run --version all tests/blender/camera_compare.py -- --run work/daz-runs/<run>
(set ROPEWAY_BLENDER_TIMEOUT=1500). Writes camera-compare-<version>.json and the Cycles renders (EXR) into the run.

Checks:
  - every shot's camera comes in (camera-only cameras among props); the camera with its own dimensions has the size
    Iray rendered at;
  - every shot and frame (18/50/135 mm, 36 and 24 mm frames, three aspects, lens shift, roll, parented to an object,
    an animation at 3 frames, orthographic ones): each marker Iray shows whole has Cycles' within 1 px;
  - depth of field (85 mm at f/16 and f/32, focused at 150 cm): the blur diameter of the markers at 100, 250 and 400 cm
    is Iray's within 10% (diameters from the variance of the linear light, the sharp render's taken off);
  - negative controls: automatic sensor fit on a landscape shot, the f-stop not scaled for Cycles.
"""

import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import camera as C  # noqa: E402

CENTROID_PX = 1.0
DOF_RATIO = (0.9, 1.1)
SAMPLES = 64
SAMPLES_DOF = 512
BLURRED = (0, 2, 3)  # the DOF markers off the focus distance (100, 250, 400 cm; 1 is at 150 cm)


def load_linear(path, decode):
    img = bpy.data.images.load(path, check_existing=False)
    if decode != "linear":
        img.colorspace_settings.name = "Non-Color"  # raw stored values, decoded here
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1, :, :3].astype(np.float64)  # row 0 at the top
    if decode == "gamma22":  # Iray's tonemapper: gamma 2.2, nothing else (iray_lib.configureIray)
        px = px ** 2.2
    return px.mean(axis=2), w, h


def blobs(lum):
    """Markers: (x, y, pixels) light-weighted centroids and sizes of the connected regions above a quarter of the
    brightest pixel, the ones touching the image's border left out."""
    mask = lum > 0.25 * lum.max()
    h, w = mask.shape
    seen = np.zeros_like(mask)
    out = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack, pts = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        py = np.array([p[0] for p in pts])
        px = np.array([p[1] for p in pts])
        if py.min() <= 1 or px.min() <= 1 or py.max() >= h - 2 or px.max() >= w - 2:
            continue
        y1, y2, x1, x2 = max(0, py.min() - 3), min(h, py.max() + 4), max(0, px.min() - 3), min(w, px.max() + 4)
        win = lum[y1:y2, x1:x2]
        yy, xx = np.mgrid[y1:y2, x1:x2]
        s = win.sum()
        out.append(((((xx + 0.5) * win).sum() / s), (((yy + 0.5) * win).sum() / s), len(pts)))
    return out


def centroid_errors(iray, cycles, sized=True):
    """Distance from each of Iray's markers to Cycles' nearest, for the pairs of about the same size: two markers that
    touch in one render and not in the other (anti-aliasing differs) are left out."""
    if not cycles:
        return [float("inf")] * len(iray)
    c = np.array(cycles)
    out = []
    for x, y, n in iray:
        d = np.hypot(c[:, 0] - x, c[:, 1] - y)
        k = int(np.argmin(d))
        if not sized or 0.6 <= c[k, 2] / n <= 1.6:
            out.append(float(d[k]))
    return out


def spread(lum, at, radius=42):
    """Variance (both axes, px^2) and total of the light around `at`, the background (median) taken off."""
    x0, y0 = int(round(at[0])), int(round(at[1]))
    y1, x1 = max(0, y0 - radius), max(0, x0 - radius)
    win = np.clip(lum[y1:y0 + radius, x1:x0 + radius] - np.median(lum), 0.0, None)
    yy, xx = np.mgrid[y1:y1 + win.shape[0], x1:x1 + win.shape[1]]
    s = win.sum()
    cx, cy = ((xx + 0.5) * win).sum() / s, ((yy + 0.5) * win).sum() / s
    return float((((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2) * win).sum() / s), float(s)


def render(path, samples):
    scene = bpy.context.scene
    scene.cycles.samples = samples
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    truth = json.load(open(os.path.join(run, "truth.json"), encoding="utf-8"))
    checks, info = {}, {"version": version}
    report = importer.import_package(os.path.join(run, truth["packages"]["all"]), bpy.context, set_camera=False)
    info["warnings"] = report["warnings"]
    by_name = {}
    for cid, c in report["cameras"].items():
        by_name[bpy.data.objects[c["object"]]["dbb_camera"]] = (cid, bpy.data.objects[c["object"]])
    records = {}
    manifest = json.load(open(os.path.join(run, truth["packages"]["all"], "manifest.json"), encoding="utf-8"))
    for rec in manifest["cameras"]:
        records[rec["id"]] = rec
    checks["cameras_imported"] = all(("dbb_cam_" + s) in by_name for s in truth["shots"])

    scene = bpy.context.scene
    world = bpy.data.worlds.new("dbbDome")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs["Strength"].default_value = 0.75
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.film_transparent = True  # Iray's dome is not drawn: markers on black
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"

    shots = {}
    dof = {}
    for name, shot in truth["shots"].items():
        cid, obj = by_name["dbb_cam_" + name]
        for r in shot["renders"]:
            iray, w, h = load_linear(os.path.join(run, r["file"]), "gamma22")
            if shot["local"]:
                checks["local_render_size"] = records[cid]["render_size"] == [w, h]
                info["local_render_size"] = [records[cid]["render_size"], [w, h]]
            scene.camera = obj
            scene.render.resolution_x, scene.render.resolution_y = w, h
            scene.frame_set(r["frame"])
            out = os.path.join(run, f"cycles-{version}-{name}-f{r['frame']}.exr")
            render(out, SAMPLES_DOF if shot["set"] == "dof" else SAMPLES)
            cyc, _, _ = load_linear(out, "linear")
            key = f"{name}_f{r['frame']}"
            if shot["set"] == "dof":
                pts = truth["dof"]["centres"]
                at = [C.project(records[cid], p, r["frame"] if records[cid].get("animation") else None, (w, h))
                      for p in pts]
                dof[name] = {"iray": [spread(iray, p) for p in at], "cycles": [spread(cyc, p) for p in at]}
            ib, cb = blobs(iray), blobs(cyc)
            errs = centroid_errors(ib, cb)
            shots[key] = {"iray_markers": len(ib), "cycles_markers": len(cb), "pairs": len(errs),
                          "max_px": max(errs) if errs else None,
                          "median_px": float(np.median(errs)) if errs else None}
    info["shots"] = shots
    # the blurred DOF markers fall under the threshold: the depth of field check measures them
    checks["markers_seen"] = all(s["iray_markers"] >= 30 and s["pairs"] >= 0.8 * s["iray_markers"]
                                 for k, s in shots.items() if not k.startswith("dof"))
    checks["centroids"] = all(s["max_px"] is not None and s["max_px"] <= CENTROID_PX for s in shots.values())

    def diameters(name, which):
        return [math.sqrt(max(0.0, 8.0 * (dof[name][which][k][0] - dof["dof_off"][which][k][0]))) for k in BLURRED]
    ratios = {}
    for name in ("dof_f16", "dof_f32"):
        di, dc = diameters(name, "iray"), diameters(name, "cycles")
        ratios[name] = {"iray_px": di, "cycles_px": dc, "ratio": [c / i for c, i in zip(dc, di)]}
    info["depth_of_field"] = ratios
    checks["depth_of_field"] = all(DOF_RATIO[0] <= x <= DOF_RATIO[1] for v in ratios.values() for x in v["ratio"])

    # negative controls
    cid, obj = by_name["dbb_cam_land50"]
    r = truth["shots"]["land50"]["renders"][0]
    iray, w, h = load_linear(os.path.join(run, r["file"]), "gamma22")
    scene.camera, scene.render.resolution_x, scene.render.resolution_y = obj, w, h
    scene.frame_set(0)
    obj.data.sensor_fit = "AUTO"
    out = os.path.join(run, f"cycles-{version}-negative-autofit.exr")
    render(out, SAMPLES)
    obj.data.sensor_fit = "VERTICAL"
    errs = centroid_errors(blobs(iray), blobs(load_linear(out, "linear")[0]), sized=False)
    info["negative_auto_fit_px"] = max(errs)
    checks["negative_auto_fit"] = max(errs) > 5 * CENTROID_PX

    cid, obj = by_name["dbb_cam_dof_f16"]
    r = truth["shots"]["dof_f16"]["renders"][0]
    w, h = load_linear(os.path.join(run, r["file"]), "gamma22")[1:]
    scene.camera, scene.render.resolution_x, scene.render.resolution_y = obj, w, h
    obj.data.dof.aperture_fstop *= C.DOF_FSTOP_SCALE  # Daz's F/Stop as it is
    out = os.path.join(run, f"cycles-{version}-negative-fstop.exr")
    render(out, SAMPLES_DOF)
    obj.data.dof.aperture_fstop /= C.DOF_FSTOP_SCALE
    cyc = load_linear(out, "linear")[0]
    at = [C.project(records[cid], p, None, (w, h)) for p in truth["dof"]["centres"]]
    neg = [spread(cyc, p) for p in at]
    dn = [math.sqrt(max(0.0, 8.0 * (neg[k][0] - dof["dof_off"]["cycles"][k][0]))) for k in BLURRED]
    info["negative_fstop_ratio"] = [c / i for c, i in zip(dn, ratios["dof_f16"]["iray_px"])]
    checks["negative_fstop"] = all(not (DOF_RATIO[0] <= x <= DOF_RATIO[1]) for x in info["negative_fstop_ratio"])

    _ext.finish(args, checks, info, os.path.join(run, f"camera-compare-{version}.json"))


if __name__ == "__main__":  # camera_back.py (19.3) imports the marker functions
    main()
