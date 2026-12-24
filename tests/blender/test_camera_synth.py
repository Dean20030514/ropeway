# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1, Blender side: import cameras and check them against Daz's camera model (dbb_format.camera,
measured on Iray renders; spec/FORMAT.md "Cameras").

Run: cargo xtask blender-run --version all tests/blender/test_camera_synth.py
No Daz content involved. A package of cameras alone (random orientations; landscape, portrait and square images;
lens shift; 18-135 mm; 36, 24 and 18.5 mm frames; orthographic ones): Blender's own projection (world_to_camera_view)
of random points is compared with Daz's model; the active camera becomes the scene's at its render size. The cube
figure with cameras: one on a bone follows it, depth of field and blades come across. Animated: the orbiting camera
(on the moving figure) and the one on a bending bone are where Daz has them at every frame, with the focal length
and focus distance keyed. Negative controls: automatic sensor fit on a portrait image, the shift's sign flipped, the
orbiting camera's keys muted.
"""

import math
import os
import random
import sys
import tempfile

import bpy

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import curves_of  # noqa: E402
from dbb_format import animation, axes, package  # noqa: E402
from dbb_format import camera as C  # noqa: E402

TOL_PX = 2e-3  # Blender's matrices and mathutils are single precision: up to 7e-4 px measured on 800 px images
TOL_M = 1e-5
SIZES = ((800, 450), (450, 800), (600, 600))


def random_cameras(rng, count):
    recs = []
    for i in range(count):
        eye = [rng.uniform(-300.0, 300.0), rng.uniform(-50.0, 250.0), rng.uniform(-300.0, 300.0)]
        target = [rng.uniform(-50.0, 50.0), rng.uniform(0.0, 150.0), rng.uniform(-50.0, 50.0)]
        shift = (rng.uniform(-6.0, 6.0), rng.uniform(-6.0, 6.0)) if i % 2 else (0.0, 0.0)
        recs.append(synth.camera(
            f"Cam{i}", synth.look_at(eye, target, rng.uniform(-180.0, 180.0)),
            focal=rng.choice((18.0, 35.0, 50.0, 85.0, 135.0)), frame=rng.choice((36.0, 24.0, 18.5)), shift=shift,
            size=SIZES[i % 3], perspective=i % 5 != 4, focal_distance=rng.uniform(80.0, 600.0),
            active=i == 7))
        recs[-1]["target"] = target
    return recs


def points_for(rng, rec, count=40):
    """Points around the camera's target, all in front of it."""
    t = rec["target"]
    out = []
    while len(out) < count:
        p = [t[0] + rng.uniform(-80.0, 80.0), t[1] + rng.uniform(-80.0, 80.0), t[2] + rng.uniform(-80.0, 80.0)]
        if C.project(rec, p) is not None:
            out.append(p)
    return out


def blender_px(scene, obj, p, size):
    v = world_to_camera_view(scene, obj, Vector(axes.point_to_blender(p)))
    return v.x * size[0], (1.0 - v.y) * size[1]


def projection_error(scene, obj, rec, pts):
    size = rec["render_size"]
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = size[0], size[1], 100
    worst = 0.0
    for p in pts:
        a, b = C.project(rec, p), blender_px(scene, obj, p, size)
        worst = max(worst, math.hypot(a[0] - b[0], a[1] - b[1]))
    return worst


def matrix_error(obj, daz_matrix):
    """Largest difference (m, and rotation entries) between the object's world matrix and the Daz camera's."""
    want = Matrix(C.blender_matrix(daz_matrix))
    have = obj.matrix_world
    return max(abs(have[i][j] - want[i][j]) for i in range(3) for j in range(4))


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    scene = bpy.context.scene
    rng = random.Random(1912)

    # a package of cameras alone
    recs = random_cameras(rng, 15)
    manifest, _ = synth.cube_figure_package()
    manifest["objects"] = []
    manifest["cameras"] = [{k: v for k, v in r.items() if k != "target"} for r in recs]
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, {})
        report = importer.import_package(tmp, bpy.context)
    info["warnings"] = report["warnings"]
    info["scene"] = report["scene"]
    checks["camera_only"] = not report["objects"] and sorted(report["cameras"]) == sorted(r["id"] for r in recs)
    objs = {cid: bpy.data.objects[c["object"]] for cid, c in report["cameras"].items()}
    active = next(r for r in recs if r["active"])
    checks["scene_camera"] = scene.camera == objs[active["id"]] and \
        (scene.render.resolution_x, scene.render.resolution_y) == tuple(active["render_size"]) and \
        "camera" in report["scene"]
    errors = {}
    points = {}
    for rec in recs:
        points[rec["id"]] = points_for(rng, rec)
        errors[rec["id"]] = projection_error(scene, objs[rec["id"]], rec, points[rec["id"]])
    info["projection_error_px"] = errors
    checks["projection"] = max(errors.values()) < TOL_PX
    checks["kinds_covered"] = {tuple(r["render_size"]) for r in recs} == set(SIZES) and \
        any(r["lens_shift"] != [0.0, 0.0] for r in recs) and any(not r["perspective"] for r in recs)
    data = objs["Cam0"].data
    checks["clipping"] = abs(data.clip_start - 0.01) < 1e-9 and data.clip_end == 10000.0

    # negative controls: Blender's automatic sensor fit (it fits the longer side: right on a portrait image, as the
    # sensor's width is the Frame Width too, wrong on a landscape one), a horizontal fit on a portrait image, the
    # shift the other way
    landscape = next(r for r in recs if tuple(r["render_size"]) == (800, 450) and r["perspective"])
    portrait = next(r for r in recs if tuple(r["render_size"]) == (450, 800) and r["perspective"])
    for label, rec, fit in (("negative_auto_fit", landscape, "AUTO"), ("negative_horizontal_fit", portrait,
                                                                         "HORIZONTAL")):
        cam = objs[rec["id"]].data
        cam.sensor_fit = fit
        info[label + "_px"] = projection_error(scene, objs[rec["id"]], rec, points[rec["id"]])
        checks[label] = info[label + "_px"] > 1.0
        cam.sensor_fit = "VERTICAL"
    shifted = next(r for r in recs if r["lens_shift"] != [0.0, 0.0] and r["perspective"])
    cam = objs[shifted["id"]].data
    cam.shift_x, cam.shift_y = -cam.shift_x, -cam.shift_y
    info["negative_shift_sign_px"] = projection_error(scene, objs[shifted["id"]], shifted, points[shifted["id"]])
    checks["negative_shift_sign"] = info["negative_shift_sign_px"] > 1.0
    cam.shift_x, cam.shift_y = -cam.shift_x, -cam.shift_y
    checks["after_negatives"] = max(projection_error(scene, objs[r["id"]], r, points[r["id"]])
                                    for r in (landscape, portrait, shifted)) < TOL_PX

    # the cube figure with its cameras: one on a bone follows it
    manifest, objects = synth.add_cube_cameras(*synth.cube_figure_package())
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        report = importer.import_package(tmp, bpy.context, set_camera=False)
    cams = {c["id"]: c for c in manifest["cameras"]}
    objs = {cid: bpy.data.objects[c["object"]] for cid, c in report["cameras"].items()}
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    follow, shot = objs["Follow"], objs["Shot"]
    checks["bone_parent"] = follow.parent == arm and follow.parent_type == "BONE" and follow.parent_bone == "upper"
    info["placed_error"] = {cid: matrix_error(objs[cid], cams[cid]["world_matrix"]) for cid in objs}
    checks["placed"] = max(info["placed_error"].values()) < TOL_M
    checks["not_set_camera"] = scene.camera != shot and "camera" not in report["scene"]
    before = follow.matrix_world.copy()
    arm.pose.bones["upper"].rotation_mode = "XYZ"
    arm.pose.bones["upper"].rotation_euler[0] += 0.3
    bpy.context.view_layer.update()
    checks["follows_bone"] = max(abs(follow.matrix_world[i][j] - before[i][j]) for i in range(3) for j in range(4)) \
        > 0.01
    d = shot.data.dof
    checks["depth_of_field"] = d.use_dof and abs(d.focus_distance - 1.2) < 1e-6 and \
        abs(d.aperture_fstop - 0.4) < 1e-6 and d.aperture_blades == 6 and \
        abs(d.aperture_rotation - math.radians(15.0)) < 1e-6 and not follow.data.dof.use_dof
    info["follow_settings"] = {k: getattr(follow.data, k) for k in ("lens", "sensor_fit", "sensor_height",
                                                                    "shift_x", "shift_y")}

    # animated: where Daz has them at every frame
    manifest, objects = synth.add_cube_cameras(*synth.cube_figure_package(sliders=True, animated=True))
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        report = importer.import_package(tmp, bpy.context)
    info["animation"] = report["animation"]
    info["animated_warnings"] = report["warnings"]
    cams = {c["id"]: c for c in manifest["cameras"]}
    objs = {cid: bpy.data.objects[c["object"]] for cid, c in report["cameras"].items()}
    frames = animation.frames(manifest["timeline"])

    def frame_errors(cid):
        rec, obj = cams[cid], objs[cid]
        worst = [0.0, 0.0]
        for i, f in enumerate(frames):
            scene.frame_set(f)
            world, focal, distance, _ = C.frame_values(rec, i)
            worst[0] = max(worst[0], matrix_error(obj, world))
            worst[1] = max(worst[1], abs(obj.data.lens - focal),
                           abs(obj.data.dof.focus_distance - distance / 100.0) if rec["depth_of_field"] else 0.0)
        return worst

    info["orbit_error"] = frame_errors("Orbit")
    info["follow_error"] = frame_errors("Follow")
    checks["orbit_frames"] = info["orbit_error"][0] < TOL_M and info["orbit_error"][1] < 1e-5
    checks["follow_frames"] = info["follow_error"][0] < TOL_M
    orbit_curves = {fc.data_path for fc in curves_of(objs["Orbit"].data)}
    checks["zoom_keyed"] = orbit_curves == {"lens"}  # depth of field off: its distance is not keyed
    checks["camera_keys_reported"] = report["animation"].get("cameras", 0) > 0
    for fc in curves_of(objs["Orbit"]):
        fc.mute = True
    info["negative_orbit_muted"] = frame_errors("Orbit")
    checks["negative_orbit_muted"] = info["negative_orbit_muted"][0] > 0.01
    for fc in curves_of(objs["Orbit"]):
        fc.mute = False
    _ext.finish(args, checks, info)


main()
