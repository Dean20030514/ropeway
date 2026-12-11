# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.3 acceptance 2 and 3, Blender side: cameras made in Blender, sent to Daz, render there as in Cycles.

Run (heavy, one after the other; set DBB_BLENDER_TIMEOUT=1500):
  python -I tools/blender_run.py --version all tests/blender/camera_back.py -- --out work/camera-back
  pwsh -NoProfile -File tools\\daz_run.ps1 -Script tests\\daz\\camera_back.dsa -Instance CamBack
       -Job work\\camera-back\\job.json -TimeoutSec 1800
  python -I tools/blender_run.py --version 5.3 tests/blender/camera_back.py -- --out work/camera-back
       --compare work/daz-runs/<that run>

--out (make): in each Blender (5.2 and 5.3, into <out>/<version>/) the markers of 19.1 (make_camera_job.py's lattice,
generated here, no Daz content) under a white world, and cameras of every kind: 50 and 18 mm with sensor fit Auto on a
landscape image, 35 mm Vertical on a portrait one with a shift, 85 mm Horizontal on a square one, orthographic ones
(one shifted), one under a turned, scaled empty, one with depth of field on a focus object, one named for a Daz camera
that already exists (under a turned node in Daz, and the Daz time at frame 4), and one animated over frames 0-2 (an
animated parent, the focal length and its distance keyed). Each is rendered in Cycles (EXR), then the packages are
written with exporter.export_cameras, one per image size plus the animated one and one for the undo check; one more
camera goes by the one-click Send to Daz (the active camera) into <out>/<version>/mailbox. A Cycles render with the
shift turned the other way is the negative control. Writes <out>/job.json for tests/daz/camera_back.dsa.
--compare: Iray's renders (tests/daz/camera_back.dsa) against Cycles': each marker within 1 px (markers matched as in
19.1's camera_compare.py), Iray's image at the size Blender rendered (the loader set the render size), the negative
control off by more than 5 px; and what the Daz run reported: every package loaded with no warning, every camera read
back as sent, the existing camera updated in place (still under its node), every still camera showing at frame 0 what
it shows at frame 4 where it was loaded (a camera keyed the plain way at both frames, the negative control, does not),
the animated one keyed over the 3 frames with the timeline set, the one-click request answered "loaded", undo
removing a camera it made.
"""

import importlib
import json
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "daz"))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes  # noqa: E402
import make_camera_job as mcj  # noqa: E402  (tests/daz: the 19.1 markers)

LAND, PORT, SQUARE = (800, 450), (450, 800), (600, 600)
SAMPLES = 64
CENTROID_PX = 1.0
NEGATIVE_PX = 5.0
STILL = 1e-4  # a still camera's view at frames 0 and 4: matrix entries, metres, mm and f-stops
VERSIONS = ("5.2", "5.3")
EXISTING = "dbb_back_existing"  # made in Daz by camera_back.dsa before anything is loaded
ANIM_FRAMES = (0, 1, 2)


def image_height_mm(fit, sw, sh, size):
    w, h = size
    if fit == "VERTICAL" or (fit == "AUTO" and h > w):
        return sh if fit == "VERTICAL" else sw
    return sw * h / w


def look_from(direction, distance_cm):
    """World matrix (Blender) of a camera `distance_cm` from the lattice's centre along `direction` (Daz axes),
    looking at the centre with its up as near world up as it gets."""
    target = Vector(axes.point_to_blender(list(mcj.TARGET)))
    u = mcj.unit(direction)
    eye = Vector(axes.point_to_blender([mcj.TARGET[i] + distance_cm * u[i] for i in range(3)]))
    rot = (target - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    return Matrix.Translation(eye) @ rot


def new_camera(name, size, lens=50.0, kind="PERSP", fit="AUTO", sw=36.0, sh=24.0, shift=(0.0, 0.0), ortho=2.0,
               direction=(0.0, 0.0, 1.0), roll=0.0):
    data = bpy.data.cameras.new(name)
    data.type, data.lens, data.sensor_fit, data.sensor_width, data.sensor_height = kind, lens, fit, sw, sh
    data.shift_x, data.shift_y = shift
    data.ortho_scale = ortho
    data.clip_start, data.clip_end = 0.05, 100.0
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    if kind == "PERSP":
        dist = 2.2 * lens / image_height_mm(fit, sw, sh, size) * mcj.LATTICE_WIDTH
    else:
        dist = 400.0
    obj.matrix_world = look_from(direction, dist) @ Matrix.Rotation(math.radians(roll), 4, "Z")
    return obj


def markers(out):
    """The 19.1 lattice: an OBJ for Daz (cm, Y up) and the same spheres here, white, under a white world."""
    centres = mcj.lattice()
    verts, uvs, faces = mcj.spheres(centres, mcj.MARKER_RADIUS)
    mcj.write_obj(os.path.join(out, "markers.obj"), verts, uvs, faces)
    mcj.write_constant_hdr(os.path.join(out, "uniform.hdr"))
    mesh = bpy.data.meshes.new("markers")
    mesh.from_pydata([axes.point_to_blender(list(v)) for v in verts], [], [[i for i, _uv in f] for f in faces])
    obj = bpy.data.objects.new("markers", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mat = bpy.data.materials.new("white")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
    mesh.materials.append(mat)


def cycles_setup(scene):
    world = bpy.data.worlds.new("dbbDome")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs["Strength"].default_value = 0.75
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.film_transparent = True  # Iray's dome is not drawn: markers on black
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"


def set_size(scene, size):
    scene.render.resolution_x, scene.render.resolution_y = size


def render(scene, obj, size, frame, path):
    scene.camera = obj
    set_size(scene, size)
    scene.frame_set(frame)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def make(args):
    out_root = os.path.abspath(args["out"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out = os.path.join(out_root, version)
    os.makedirs(out, exist_ok=True)
    if not _ext.may_write(out):
        raise RuntimeError(f"--out must be under work/ or the temp folder: {out}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
    scene = bpy.context.scene
    markers(out_root)
    cycles_setup(scene)
    checks, info = {}, {"version": version}

    # still cameras, by image size; the first of each is the package's active one (Blender's scene camera)
    groups = {
        "land": (LAND, [
            new_camera("land50", LAND),
            new_camera("land18", LAND, 18.0, direction=(0.2, 0.1, 1.0)),
            new_camera("orthoshift", LAND, kind="ORTHO", ortho=2.4, shift=(0.08, -0.05)),
            new_camera("existing", LAND, 50.0, fit="VERTICAL", sh=20.0, direction=(0.3, -0.1, 1.0), roll=8.0),
        ]),
        "port": (PORT, [
            new_camera("port35shift", PORT, 35.0, fit="VERTICAL", sh=24.0, shift=(0.08, -0.05),
                       direction=(-0.15, 0.05, 1.0)),
            new_camera("focus", PORT, 85.0, direction=(0.1, 0.2, 1.0)),
        ]),
        "square": (SQUARE, [
            new_camera("square85", SQUARE, 85.0, fit="HORIZONTAL", sw=30.0, direction=(-0.1, -0.15, 1.0), roll=-12.0),
            new_camera("ortho", SQUARE, kind="ORTHO", ortho=2.0),
        ]),
    }
    groups["land"][1][3]["dbb_camera"] = EXISTING
    # under a turned empty scaled 1.5x
    carrier = bpy.data.objects.new("Carrier", None)
    scene.collection.objects.link(carrier)
    carrier.location, carrier.rotation_euler = (0.3, 1.8, 1.2), Euler((0.17, -0.52, 0.09))
    carrier.scale = (1.5, 1.5, 1.5)
    bpy.context.view_layer.update()
    parented = new_camera("parented", LAND, 35.0, direction=(-0.25, 0.15, 1.0))
    m = parented.matrix_world.copy()
    parented.parent = carrier
    parented.matrix_world = m
    groups["land"][1].append(parented)
    # depth of field on a focus object at the lattice's centre, f/16 (Daz 160: next to no blur)
    focus = groups["port"][1][1]
    focus.data.dof.use_dof = True
    focus.data.dof.aperture_fstop = 16.0
    target = bpy.data.objects.new("FocusTarget", None)
    scene.collection.objects.link(target)
    target.location = axes.point_to_blender(list(mcj.TARGET))
    focus.data.dof.focus_object = target

    # animated: a pivot at the lattice's centre turns, the camera on it zooms and moves back
    pivot = bpy.data.objects.new("Pivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = axes.point_to_blender(list(mcj.TARGET))
    anim = new_camera("anim", LAND, 35.0)
    anim.parent = pivot
    anim.rotation_euler = Euler((math.radians(90.0), 0.0, 0.0))
    for f, turn, lens in zip(ANIM_FRAMES, (-12.0, 0.0, 15.0), (35.0, 50.0, 85.0)):
        pivot.rotation_euler = Euler((math.radians(8.0 * f), 0.0, math.radians(turn)))
        pivot.keyframe_insert("rotation_euler", frame=f)
        anim.location = (0.0, -2.2 * lens / image_height_mm("AUTO", 36.0, 24.0, LAND) * mcj.LATTICE_WIDTH / 100.0, 0.0)
        anim.keyframe_insert("location", frame=f)
        anim.data.lens = lens
        anim.data.keyframe_insert("lens", frame=f)
    scene.frame_start, scene.frame_end = ANIM_FRAMES[0], ANIM_FRAMES[-1]
    oneclick = new_camera("oneclick", LAND, 50.0, direction=(-0.2, -0.1, 1.0), roll=5.0)
    undo = new_camera("undo_cam", SQUARE, 50.0)
    bpy.context.view_layer.update()

    sets = {"version": version, "packages": []}

    def renders(objs, size, frames=(0,)):
        out_list = []
        for obj in objs:
            files = []
            for f in frames:
                path = os.path.join(out, f"cycles-{obj.name}-f{f}.exr")
                render(scene, obj, size, f, path)
                files.append({"frame": f, "cycles": path})
            out_list.append({"label": obj.name, "name": obj.get("dbb_camera") or obj.name, "renders": files})
        return out_list

    for key, (size, objs) in groups.items():
        set_size(scene, size)
        scene.camera = objs[0]
        scene.frame_set(0)
        pkg = os.path.join(out, "pkg-" + key)
        result = exporter.export_cameras(bpy.context, objs, pkg)
        sets["packages"].append({"key": key, "manifest": os.path.join(pkg, "manifest.json"), "size": list(size),
                                 "still": True, "warnings": result["warnings"], "cameras": renders(objs, size)})
    set_size(scene, LAND)
    scene.camera = anim
    scene.frame_set(1)
    pkg = os.path.join(out, "pkg-anim")
    result = exporter.export_cameras(bpy.context, [anim], pkg, animation=True)
    sets["packages"].append({"key": "anim", "manifest": os.path.join(pkg, "manifest.json"), "size": list(LAND),
                             "still": False, "warnings": result["warnings"],
                             "cameras": renders([anim], LAND, ANIM_FRAMES)})
    set_size(scene, SQUARE)
    scene.frame_set(0)
    pkg = os.path.join(out, "pkg-undo")
    exporter.export_cameras(bpy.context, [undo], pkg)
    sets["undo"] = {"manifest": os.path.join(pkg, "manifest.json"), "name": "undo_cam"}

    # negative control: the shifted portrait camera's shift the other way
    neg = groups["port"][1][0]
    neg.data.shift_x, neg.data.shift_y = -neg.data.shift_x, -neg.data.shift_y
    path = os.path.join(out, "cycles-negative-shift-f0.exr")
    render(scene, neg, PORT, 0, path)
    neg.data.shift_x, neg.data.shift_y = -neg.data.shift_x, -neg.data.shift_y
    sets["negative"] = {"label": neg.name, "cycles": path}

    # one click: the active camera alone, through a test mailbox
    mailbox = os.path.join(out, "mailbox")
    os.makedirs(mailbox, exist_ok=True)
    os.environ[mb.ENV] = mailbox
    set_size(scene, LAND)
    scene.frame_set(0)
    for o in bpy.context.view_layer.objects:
        o.select_set(o == oneclick)
    bpy.context.view_layer.objects.active = oneclick
    r = bpy.ops.export_scene.dbb_send_to_daz()
    inbox = mb.inbox_path(mailbox, "daz")
    requests = [n for n in os.listdir(inbox) if n.endswith(".json")] if os.path.isdir(inbox) else []
    package = os.path.join(out, "to-daz", "cameras", "manifest.json")
    checks["one_click_sent"] = "FINISHED" in r and len(requests) == 1 and os.path.isfile(package)
    info["one_click"] = {"result": sorted(r), "requests": requests, "package": package}
    sets["one_click"] = {"mailbox": mailbox, "cameras": renders([oneclick], LAND)}

    with open(os.path.join(out, "set.json"), "w", encoding="utf-8") as f:
        json.dump(sets, f, indent=1)
    job = {"hdr": os.path.join(out_root, "uniform.hdr").replace("\\", "/"), "environment": 0.75, "cm2Factor": 5e-5,
           "maxSamples": SAMPLES, "maxTimeSec": 60,
           "markers": os.path.join(out_root, "markers.obj").replace("\\", "/"),
           "existing": EXISTING, "sets": [os.path.join(out_root, v, "set.json").replace("\\", "/") for v in VERSIONS]}
    with open(os.path.join(out_root, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=1)
    info["packages"] = {p["key"]: p["warnings"] for p in sets["packages"]}
    checks["no_export_warnings"] = not any(p["warnings"] for p in sets["packages"])
    _ext.finish(args, checks, info)


def isolated(blobs):
    """The markers no other marker's light reaches in the window blobs() takes their centroid over (3 px around each):
    the nearest other centroid at least two radii and 3 px away. One half hidden behind its neighbour (3.1 px apart,
    work/daz-runs/20261210-223641-CamBack, oneclick) was 1.08 px off between the renderers' anti-aliasing while the
    other 57 markers of the shot were within 0.06 px."""
    out = []
    for i, (x, y, n) in enumerate(blobs):
        near = min((math.hypot(x - b[0], y - b[1]) for j, b in enumerate(blobs) if j != i), default=float("inf"))
        if near >= 2.0 * math.sqrt(n / math.pi) + 3.0:
            out.append((x, y, n))
    return out


def compare(args):
    import camera_compare as cc  # the 19.1 marker functions (numpy)
    run = os.path.abspath(args["compare"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    back = json.load(open(os.path.join(run, "back.json"), encoding="utf-8"))
    checks, info = {}, {"run": run}
    shots, sizes = {}, {}
    for r in back["renders"]:
        iray, w, h = cc.load_linear(os.path.join(run, r["iray"]), "gamma22")
        cyc, cw, ch = cc.load_linear(r["cycles"], "linear")
        key = f"{r['version']}_{r['label']}_f{r['frame']}"
        sizes[key] = [[w, h], [cw, ch]]
        ib, cb = cc.blobs(iray), cc.blobs(cyc)
        alone = isolated(ib)
        errs = cc.centroid_errors(alone, cb)
        shots[key] = {"iray_markers": len(ib), "cycles_markers": len(cb), "isolated": len(alone), "pairs": len(errs),
                      "max_px": max(errs) if errs else None,
                      "median_px": float(sorted(errs)[len(errs) // 2]) if errs else None}
    info["shots"] = shots
    checks["all_rendered"] = len(shots) == back["expected_renders"] and len(shots) > 0
    checks["render_size"] = all(a == b for a, b in sizes.values())
    checks["markers_seen"] = all(s["iray_markers"] >= 30 and s["isolated"] >= 25 and s["pairs"] >= 0.8 * s["isolated"]
                                 for s in shots.values())
    checks["centroids"] = all(s["max_px"] is not None and s["max_px"] <= CENTROID_PX for s in shots.values())
    neg = []
    for n in back["negatives"]:
        iray = cc.load_linear(os.path.join(run, n["iray"]), "gamma22")[0]
        errs = cc.centroid_errors(cc.blobs(iray), cc.blobs(cc.load_linear(n["cycles"], "linear")[0]), sized=False)
        neg.append(max(errs) if errs else float("inf"))
    info["negative_shift_px"] = neg
    checks["negative_shift"] = bool(neg) and all(v > NEGATIVE_PX for v in neg)
    loads = back["loads"]
    info["loads"] = loads
    checks["loaded"] = bool(loads) and all(x["ok"] and not x["warnings"] for x in loads)
    checks["read_back"] = all(c["problems"] == 0 for x in loads for c in x["cameras"])
    checks["existing_in_place"] = all(e["found"] and not e["created"] and e["parent"] == "dbb_back_carrier"
                                      for e in back["existing"]) and len(back["existing"]) == 2
    worst = max((m for s in back["still"] for m in s["moves"]), default=float("inf"))
    info["still_worst"], info["negative_still"] = worst, back["negative_still"]
    checks["still"] = len(back["still"]) == 6 and worst <= STILL
    checks["negative_still"] = back["negative_still"] > 100 * STILL
    checks["animated"] = all(a["keys"] >= len(ANIM_FRAMES) and a["timeline"] == [ANIM_FRAMES[0], len(ANIM_FRAMES)]
                             for a in back["animated"]) and len(back["animated"]) == 2
    checks["one_click"] = all(o["ok"] and o["cameras"] == ["oneclick"] for o in back["one_click"]) and \
        len(back["one_click"]) == 2
    checks["undo"] = all(u["made"] and u["gone"] for u in back["undo"]) and len(back["undo"]) == 2
    info.update({k: back[k] for k in ("existing", "animated", "one_click", "undo")})
    _ext.finish(args, checks, info, os.path.join(run, "camera-back-compare.json"))


def main():
    args = _ext.script_args()
    if "compare" in args:
        compare(args)
    else:
        make(args)


main()
