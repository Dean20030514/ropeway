# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 8.3 acceptance, Blender to Daz: sculpted detail on Genesis 9 reaches Daz as a displacement map.

Two steps around tests/daz/render_compare.dsa (job: cargo xtask accept make-job render <dir> --set bake):

1. --run <first Daz run>: imports the run's Genesis 9 package (High Resolution, HD shape on a "Daz HD" Multires
   modifier), renders Cycles through Daz's torso camera under the same sky (blender-before.png), sculpts rings of
   RING_CM around the camera's axis on the belly along the normals (at rest, onto the HD shape), renders again
   (blender-after.png), exports with "Bake sculpted detail" into <run>/bake-<version>/content and to-daz, and writes
   job2.json: the same case loading that package (Load from Blender) before Iray renders it. Checks: one map, for the
   Body material; at the sculpted vertices the map holds the sculpt (sampled at their UVs), elsewhere on Body nothing
   (Daz's own HD detail, the navel, is in the reference).
2. --run <first run> --run2 <second Daz run> --compose 1: checks in Daz that the map is on Body's Displacement
   Strength (gamma 1, strength 1, the asset's range, SubD Displacement Level = detail level - render SubD level) and on
   no other material, and that Iray's change from before to after follows Blender's: inside the rings the luminance
   differences correlate, and Iray's change there stands out from its change outside (render noise). Writes
   compare-<version>.png: Iray before | Iray after | Cycles before | Cycles after.

Run: cargo xtask blender-run --version all tests/blender/bake_live.py -- --run work/daz-runs/<time>-Bake
     cargo xtask blender-run --version 5.2 tests/blender/bake_live.py -- --run <run> --run2 <run2> --compose 1
Writes into work/ only (not committed: renders of the user's licensed content).
"""

import importlib
import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from dbb_format import axes, package, png  # noqa: E402

CASE = "g9-bake"
RING_CM = 0.25  # amplitude
WAVE_CM = 2.0  # ring spacing
RADIUS_CM = 8.0  # the rings fade out here
MAP_SIZE = 2048
SAMPLES = 128
MIN_CORRELATION = 0.5
MIN_INSIDE_OVER_OUTSIDE = 3.0


def version_dir(run):
    return os.path.join(run, f"bake-{bpy.app.version[0]}.{bpy.app.version[1]}")


# ---- as in tests/blender/render_compare.py

def use_gpu():
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return "CPU"
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return "CPU"


def make_camera(name, cam_truth):
    from mathutils import Matrix
    data = bpy.data.cameras.new(name)
    data.lens = cam_truth["focal_length_mm"]
    data.sensor_width = cam_truth["frame_width_mm"]
    data.sensor_fit = "HORIZONTAL"
    data.clip_start = 0.01
    cam = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(cam)
    m = cam_truth["matrix"]
    c = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # Daz world -> Blender world; camera axes stay
    rot = [[sum(c[i][k] * m[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    loc = axes.point_to_blender((m[0][3], m[1][3], m[2][3]))
    cam.matrix_world = Matrix([rot[0] + [loc[0]], rot[1] + [loc[1]], rot[2] + [loc[2]], [0, 0, 0, 1]])
    return cam


def load_pixels(path, decode):
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[:, :, :3]
    if decode == "srgb":
        px = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    else:  # Iray: gamma 2.2
        px = px ** 2.2
    return px


def luminance(px):
    return px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722


def save_row(paths, out):
    imgs = []
    for p in paths:
        img = bpy.data.images.load(p, check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        imgs.append(px.reshape(h, w, 4))
    row = np.concatenate(imgs, axis=1)
    row[..., 3] = 1.0
    img = bpy.data.images.new("row", row.shape[1], row.shape[0], alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(row.ravel())
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


# ---- step 1

def setup_scene(job, size):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("dbbSky")
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(job["hdr"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = job["environment"]
    scene.world = world
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU" if use_gpu() == "CPU" else "GPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def rings(points, normals, cam):
    """Sculpt heights (cm) per vertex (world points and normals): rings around the camera's axis on the surfaces
    that face it."""
    from mathutils import Vector
    axis = cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    origin = np.array(cam.matrix_world.translation)
    d = np.array(axis)
    rel = points.astype(np.float64) - origin
    along = rel @ d
    r = np.linalg.norm(rel - along[:, None] * d[None, :], axis=1) * 100.0  # cm from the axis
    facing = normals @ (-d) > 0.3
    near = np.zeros(len(points), dtype=bool)
    inside = facing & (r < RADIUS_CM)
    if inside.any():  # only the first surface along the axis (not the back, not an arm behind)
        front = along[inside].min()
        near = inside & (along < front + 0.08)
    h = np.zeros(len(points))
    h[near] = RING_CM * np.cos(2 * math.pi * r[near] / WAVE_CM) * 0.5 * (1 + np.cos(math.pi * r[near] / RADIUS_CM))
    return h


def vertex_normals(points, quads):
    """Area-weighted unit normals, as dbb_format.bake's."""
    p = points.astype(np.float64)
    fn = np.cross(p[quads[:, 2]] - p[quads[:, 0]], p[quads[:, 3]] - p[quads[:, 1]])
    n = np.zeros_like(p)
    np.add.at(n, quads.ravel(), np.repeat(fn, 4, axis=0))
    length = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(length == 0.0, 1.0, length)


def reshape_to(obj, mod, points):
    me = bpy.data.meshes.new("target")
    me.vertices.add(len(points))
    me.vertices.foreach_set("co", points.astype(np.float32).ravel())
    src = bpy.data.objects.new("target", me)
    bpy.context.scene.collection.objects.link(src)
    try:
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj, src],
                                       selected_editable_objects=[obj, src]):
            bpy.ops.object.multires_reshape(modifier=mod.name)
    finally:
        bpy.data.objects.remove(src)
        bpy.data.meshes.remove(me)


def sample_map(path, asset, uv):
    """Map values (cm) at UVs (n x 2, wrapped into the tile), nearest pixel."""
    w, h, g = png.read_gray16(path)
    img = np.frombuffer(g.tobytes(), dtype=np.uint16).reshape(h, w).astype(np.float64)
    lo, hi = asset["displacement_min"], asset["displacement_max"]
    u = uv[:, 0] - np.floor(uv[:, 0])
    v = uv[:, 1] - np.floor(uv[:, 1])
    col = np.clip((u * w).astype(int), 0, w - 1)
    row = np.clip(((1.0 - v) * h).astype(int), 0, h - 1)
    return lo + img[row, col] / 65535.0 * (hi - lo)


def step_bake(run, args):
    checks, info = {}, {}
    out = version_dir(run)
    os.makedirs(out, exist_ok=True)
    job = package.load_json(os.path.join(run, "job.json"))
    truth = package.load_json(os.path.join(run, "truth.json"))
    ct = truth["cases"][CASE]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    report = importer.import_package(os.path.join(run, ct["package"]), bpy.context)
    info["import_seconds"] = report["timings"]["total"]
    fig = next(r for r in report["objects"].values() if r.get("hd"))
    info["hd"] = fig["hd"]
    mesh = bpy.data.objects[fig["object"]]
    arm = next(m.object for m in mesh.modifiers if m.type == "ARMATURE")
    mod = mesh.modifiers["Daz HD"]
    bake = importlib.import_module(importer.__package__ + ".bake")
    exporter = importlib.import_module(importer.__package__ + ".exporter")
    setup_scene(job, truth["size"])
    cam = make_camera("torso", ct["shots"]["torso"])
    bpy.context.scene.camera = cam
    render(os.path.join(out, "blender-before.png"))

    # sculpt at rest onto the HD shape: rings along the reference normals
    saved = [(pb, pb.matrix_basis.copy()) for pb in arm.pose.bones]
    for pb, _ in saved:
        pb.matrix_basis.identity()
    shown = [m.show_viewport for m in mesh.modifiers]
    levels = mod.levels
    for m in mesh.modifiers:
        m.show_viewport = m.type == "ARMATURE" or m == mod
    mod.levels = mod.total_levels
    points, quads, uv, mats = bake._evaluate(bpy.context, mesh)
    normals = vertex_normals(points, quads)
    world = np.array(mesh.matrix_world)  # rotation and translation only (Daz figures are not scaled)
    h = rings(points @ world[:3, :3].T + world[:3, 3], normals @ world[:3, :3].T, cam)
    reshape_to(mesh, mod, points + (h / 100.0)[:, None] * normals)
    mod.levels = levels
    for m, s in zip(mesh.modifiers, shown):
        m.show_viewport = s
    for pb, mb in saved:
        pb.matrix_basis = mb
    sculpted = np.nonzero(h != 0.0)[0]
    info["sculpted_vertices"] = int(len(sculpted))
    render(os.path.join(out, "blender-after.png"))

    content = os.path.join(out, "content")
    os.makedirs(content, exist_ok=True)
    result = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(out, "to-daz"), export_pose=False,
                                    bake_detail=True, map_size=MAP_SIZE)
    info["export"] = {"assets": result["assets"], "warnings": result["warnings"], "bake": result["bake"]}
    assets = result["assets"]
    checks["one_map_for_body"] = [(a["type"], a["material"]) for a in assets] == [("displacement", "Body")]

    # the map against the sculpt: at the sculpted vertices (their top-level UVs) and on the rest of Body
    body = next(i for i, m in enumerate(mesh.data.materials) if (m.get("dbb_material") or m.name) == "Body")
    corner_uv = uv.reshape(-1, 2)
    corner_vert = quads.reshape(-1)
    on_body = np.repeat(mats == body, 4)
    vert_uv = np.zeros((len(points), 2))
    vert_uv[corner_vert[on_body]] = corner_uv[on_body]  # a vertex on a UV seam keeps one of its UVs
    body_verts = np.unique(corner_vert[on_body])
    if checks["one_map_for_body"]:
        a = assets[0]
        got = sample_map(a["path"], a, vert_uv)
        ring_verts = np.intersect1d(sculpted, body_verts)
        err = np.abs(got[ring_verts] - h[ring_verts])
        rest = np.setdiff1d(body_verts, sculpted)
        info["map_vs_sculpt"] = {"vertices": int(len(ring_verts)), "median_cm": float(np.median(err)),
                                 "p95_cm": float(np.percentile(err, 95)), "max_cm": float(err.max()),
                                 "rest_vertices": int(len(rest)),
                                 "rest_p999_cm": float(np.percentile(np.abs(got[rest]), 99.9)),
                                 "rest_max_cm": float(np.abs(got[rest]).max())}
        checks["map_holds_sculpt"] = info["map_vs_sculpt"]["p95_cm"] < 0.01
        checks["nothing_else_on_body"] = info["map_vs_sculpt"]["rest_p999_cm"] < 0.002

    job2 = {k: job[k] for k in ("hdr", "environment", "cm2Factor", "size", "maxSamples", "maxTimeSec")}
    case = dict(next(c for c in job["cases"] if c["name"] == CASE))
    case.update(blenderPackage=os.path.join(out, "to-daz", "manifest.json").replace("\\", "/"), export=False)
    job2["cases"] = [case]
    with open(os.path.join(out, "job2.json"), "w", encoding="ascii") as f:
        json.dump(job2, f, indent=1)
    return checks, info, out


# ---- step 2

def step_compose(run, run2):
    checks, info = {}, {}
    out = version_dir(run)
    asset = package.load_json(os.path.join(out, "bake-live.json"))["info"]["export"]["assets"][0]
    res = package.load_json(os.path.join(run2, "result.json"))
    disp = res["info"][CASE]["displacement"]
    info["daz"] = disp
    info["loaded"] = res["info"][CASE].get("blender")
    body = disp["materials"].get("Body", {})
    m = body.get("Displacement Strength map") or {}
    want_level = max(0, asset["detail_level"] - disp["renderLevel"])
    checks["daz_map_on_body"] = os.path.normcase(m.get("file", "")) == os.path.normcase(asset["path"]) and \
        m.get("gamma") == 1 and body["Displacement Strength"] == 1 and \
        abs(body["Minimum Displacement"] - asset["displacement_min"]) < 1e-6 and \
        abs(body["Maximum Displacement"] - asset["displacement_max"]) < 1e-6 and \
        body["SubD Displacement Level"] == want_level
    checks["daz_no_other_map"] = all("Displacement Strength map" not in v for k, v in disp["materials"].items()
                                     if k != "Body")
    paths = [os.path.join(run, CASE, "iray-torso.png"), os.path.join(run2, CASE, "iray-torso.png"),
             os.path.join(out, "blender-before.png"), os.path.join(out, "blender-after.png")]
    lum = [luminance(load_pixels(p, "gamma22" if i < 2 else "srgb")) for i, p in enumerate(paths)]
    iray, cycles = lum[1] - lum[0], lum[3] - lum[2]
    n = iray.shape[0]
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx - (n - 1) / 2, yy - (n - 1) / 2) / n  # the rings are centred on the camera's axis
    inside, outside = r < 0.18, r > 0.45
    corr = float(np.corrcoef(iray[inside], cycles[inside])[0, 1])
    rms_in, rms_out = float(np.sqrt((iray[inside] ** 2).mean())), float(np.sqrt((iray[outside] ** 2).mean()))
    info.update(correlation_inside=corr, iray_rms_inside=rms_in, iray_rms_outside=rms_out,
                cycles_rms_inside=float(np.sqrt((cycles[inside] ** 2).mean())))
    checks["iray_follows_blender"] = corr > MIN_CORRELATION
    checks["iray_change_stands_out"] = rms_in > MIN_INSIDE_OVER_OUTSIDE * rms_out
    row = os.path.join(out, f"compare-{bpy.app.version[0]}.{bpy.app.version[1]}.png")
    save_row(paths, row)
    info["compare"] = row
    return checks, info, out


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    if args.get("compose"):
        checks, info, out = step_compose(run, os.path.abspath(args["run2"]))
        name = "bake-compose.json"
    else:
        checks, info, out = step_bake(run, args)
        name = "bake-live.json"
    _ext.finish(args, checks, info, os.path.join(out, name))


main()
