# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.3, Blender side: Blender cameras exported for Daz (exporter.plan_cameras, cameras.camera_records)
image what Blender renders, by Daz's camera model (dbb_format.camera, measured on Iray renders in 19.1).

Run: cargo xtask blender-run --version all tests/blender/test_camera_export_synth.py
No Daz content involved. Checks:
- random Blender cameras (perspective and orthographic; sensor fit Auto, Horizontal and Vertical; landscape, portrait
  and square images; shift; depth of field on and off; some under a turned, uniformly scaled parent): the exported
  Camera record projects random points where Blender's world_to_camera_view puts them (within 2e-3 px, single
  precision), and the package validates;
- the focus distance follows a focus object (and a bone of one, where Blender has Focus on Bone) along the view axis;
- animated (a parent that turns, the focal length and the focus distance keyed): at every frame of the range the
  record's animation projects as Blender does; f-stop, which does not change, has one entry; the manifest's timeline;
- warnings: non-square pixels, a shift whose Daz Lens Shift would change with an animated focal length, a panoramic
  camera left out;
- round trip: Daz cameras imported (19.1) and exported again give the records back, with their Daz names;
- a figure's pose with a camera sent along: one package, the camera keyed over the pose's frames.
Negative controls: the focus object ignored, the animation not sampled, the shift's sign flipped: each fails.
"""

import importlib
import math
import os
import random
import sys
import tempfile

import bpy

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import axes, package, schema  # noqa: E402
from dbb_format import camera as C  # noqa: E402

TOL_PX = 2e-3  # Blender's matrices are single precision (19.1: up to 7e-4 px on 800 px images)
SIZES = ((800, 450), (450, 800), (600, 600))


def new_camera(name, kind="PERSP"):
    data = bpy.data.cameras.new(name)
    data.type = kind
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def place(obj, rng):
    obj.location = (rng.uniform(-4.0, 4.0), rng.uniform(-4.0, 4.0), rng.uniform(0.5, 3.0))
    obj.rotation_euler = Euler((rng.uniform(0.3, 2.6), rng.uniform(-0.5, 0.5), rng.uniform(-math.pi, math.pi)))


def random_camera(rng, i, parent):
    kind = "ORTHO" if i % 5 == 4 else "PERSP"
    obj = new_camera(f"Cam{i}", kind)
    d = obj.data
    d.lens = rng.choice((18.0, 35.0, 50.0, 85.0, 135.0))
    d.sensor_fit = ("AUTO", "HORIZONTAL", "VERTICAL")[i % 3]
    d.sensor_width = rng.choice((36.0, 24.0, 18.5))
    d.sensor_height = rng.choice((24.0, 36.0, 13.0))
    if i % 2:
        d.shift_x, d.shift_y = rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)
    d.ortho_scale = rng.uniform(1.0, 8.0)
    d.dof.use_dof = i % 3 == 1
    d.dof.focus_distance = rng.uniform(0.8, 6.0)
    d.dof.aperture_fstop = rng.uniform(1.4, 16.0)
    d.dof.aperture_blades = rng.choice((0, 5, 6))
    d.dof.aperture_rotation = rng.uniform(-1.0, 1.0)
    place(obj, rng)
    if i % 4 == 3:
        obj.parent = parent
    return obj


def points_for(rng, obj, count=30):
    """World points (Blender, m) in front of the camera."""
    m = obj.matrix_world.normalized()
    out = []
    for _ in range(count):
        z = -rng.uniform(1.0, 8.0)
        out.append(m @ Vector((rng.uniform(-0.6, 0.6) * -z, rng.uniform(-0.6, 0.6) * -z, z)))
    return out


def blender_px(scene, obj, p, size):
    v = world_to_camera_view(scene, obj, p)
    return v.x * size[0], (1.0 - v.y) * size[1]


def projection_error(scene, obj, rec, pts, frame=None):
    size = rec["render_size"]
    worst = 0.0
    for p in pts:
        a = C.project(rec, axes.point_to_daz(list(p)), frame)
        b = blender_px(scene, obj, p, size)
        worst = max(worst, math.hypot(a[0] - b[0], a[1] - b[1]))
    return worst


def set_size(scene, size):
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = size[0], size[1], 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1.0


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    cam_mod = importlib.import_module(_ext.MODULE + ".cameras")
    checks, info = {}, {}
    scene = bpy.context.scene
    rng = random.Random(1930)
    tmp_root = tempfile.mkdtemp(prefix="dbb-cam-export-")

    # random cameras, a third of them under a turned parent scaled 2x
    parent = bpy.data.objects.new("Carrier", None)
    scene.collection.objects.link(parent)
    parent.location = (0.5, -1.0, 0.3)
    parent.rotation_euler = Euler((0.3, -0.4, 1.1))
    parent.scale = (2.0, 2.0, 2.0)
    cams = [random_camera(rng, i, parent) for i in range(18)]
    bpy.context.view_layer.update()
    errors, valid, kinds = {}, True, set()
    for k, size in enumerate(SIZES):
        set_size(scene, size)
        group = cams[k::3]
        scene.camera = group[0]
        files, manifest = exporter.plan_cameras(bpy.context, group, os.path.join(tmp_root, f"pkg{k}"))
        valid = valid and not files and not schema.validate_package_data(manifest, {}, True)
        recs = {r["label"]: r for r in manifest["cameras"]}
        checks[f"active_{k}"] = [r["label"] for r in manifest["cameras"] if r["active"]] == [group[0].name]
        for obj in group:
            rec = recs[obj.name]
            kinds.add((obj.data.type, obj.data.sensor_fit, size, obj.parent is not None))
            errors[obj.name] = projection_error(scene, obj, rec, points_for(rng, obj))
    info["projection_error_px"] = errors
    checks["projection"] = max(errors.values()) < TOL_PX
    checks["valid"] = valid
    checks["kinds_covered"] = {k[0] for k in kinds} == {"PERSP", "ORTHO"} and \
        {k[1] for k in kinds} == {"AUTO", "HORIZONTAL", "VERTICAL"} and {k[2] for k in kinds} == set(SIZES) and \
        any(k[3] for k in kinds)

    # negative control: the shift the other way
    set_size(scene, SIZES[0])
    shifted = next(o for o in cams[0::3] if o.data.type == "PERSP" and o.data.shift_x != 0.0)
    _, manifest = exporter.plan_cameras(bpy.context, [shifted], os.path.join(tmp_root, "neg"))
    rec = manifest["cameras"][0]
    pts = points_for(rng, shifted)
    shifted.data.shift_x, shifted.data.shift_y = -shifted.data.shift_x, -shifted.data.shift_y
    info["negative_shift_sign_px"] = projection_error(scene, shifted, rec, pts)
    checks["negative_shift_sign"] = info["negative_shift_sign_px"] > 1.0
    shifted.data.shift_x, shifted.data.shift_y = -shifted.data.shift_x, -shifted.data.shift_y

    # focus object, and a bone of one
    focus = new_camera("Focus")
    focus.location, focus.rotation_euler = (0.0, -5.0, 1.5), Euler((math.radians(80.0), 0.0, 0.3))
    focus.data.dof.use_dof = True
    focus.data.dof.focus_distance = 9.0
    target = bpy.data.objects.new("FocusTarget", None)
    scene.collection.objects.link(target)
    target.location = (1.2, -1.0, 1.0)
    focus.data.dof.focus_object = target
    bpy.context.view_layer.update()

    def depth_cm(point):
        return -(focus.matrix_world.inverted() @ point).z * 100.0

    _, manifest = exporter.plan_cameras(bpy.context, [focus], os.path.join(tmp_root, "focus"))
    want = depth_cm(target.matrix_world.translation)
    info["focus_object_cm"] = [manifest["cameras"][0]["focal_distance"], want]
    checks["focus_object"] = abs(manifest["cameras"][0]["focal_distance"] - want) < 1e-3
    saved = cam_mod.focus_distance
    cam_mod.focus_distance = lambda obj, depsgraph: max(obj.data.dof.focus_distance, 1e-5)
    _, manifest = exporter.plan_cameras(bpy.context, [focus], os.path.join(tmp_root, "focus-neg"))
    cam_mod.focus_distance = saved
    checks["negative_focus_object"] = abs(manifest["cameras"][0]["focal_distance"] - want) > 1.0
    if hasattr(focus.data.dof, "focus_subtarget"):
        arm_data = bpy.data.armatures.new("FocusRig")
        rig = bpy.data.objects.new("FocusRig", arm_data)
        scene.collection.objects.link(rig)
        rig.location = (-1.0, -0.5, 0.0)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        b = arm_data.edit_bones.new("head")
        b.head, b.tail = (0.0, 0.0, 1.0), (0.0, 0.0, 1.3)
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.pose.bones["head"].location = (0.4, 0.0, -0.2)  # bone space: moves the posed head
        focus.data.dof.focus_object = rig
        focus.data.dof.focus_subtarget = "head"
        bpy.context.view_layer.update()
        _, manifest = exporter.plan_cameras(bpy.context, [focus], os.path.join(tmp_root, "focus-bone"))
        head = (rig.matrix_world @ rig.pose.bones["head"].matrix).translation
        want = depth_cm(head)
        info["focus_bone_cm"] = [manifest["cameras"][0]["focal_distance"], want,
                                 depth_cm(rig.matrix_world.translation)]
        checks["focus_bone"] = abs(manifest["cameras"][0]["focal_distance"] - want) < 1e-3 and \
            abs(depth_cm(rig.matrix_world.translation) - want) > 1.0
    else:
        info["focus_bone"] = "no focus_subtarget in this Blender"

    # animated: a turning parent, the focal length and the focus distance keyed
    set_size(scene, SIZES[1])
    pivot = bpy.data.objects.new("Pivot", None)
    scene.collection.objects.link(pivot)
    pivot.rotation_mode = "XYZ"
    anim = new_camera("Animated")
    anim.parent = pivot
    anim.location, anim.rotation_euler = (0.0, -6.0, 1.6), Euler((math.radians(85.0), 0.0, 0.0))
    anim.data.dof.use_dof = True
    anim.data.dof.aperture_fstop = 2.8
    scene.frame_start, scene.frame_end = 1, 10
    for f, (turn, lens, dist) in ((1, (0.0, 35.0, 2.0)), (10, (90.0, 85.0, 5.0))):
        pivot.rotation_euler[2] = math.radians(turn)
        pivot.keyframe_insert("rotation_euler", index=2, frame=f)
        anim.data.lens = lens
        anim.data.keyframe_insert("lens", frame=f)
        anim.data.dof.focus_distance = dist
        anim.data.dof.keyframe_insert("focus_distance", frame=f)
    scene.frame_set(4)
    _, manifest = exporter.plan_cameras(bpy.context, [anim], os.path.join(tmp_root, "anim"), animation=True)
    rec = manifest["cameras"][0]
    a = rec.get("animation") or {}
    checks["animation_entries"] = len(a.get("world_matrices", [])) == 10 and len(a.get("focal_length", [])) == 10 \
        and len(a.get("focal_distance", [])) == 10 and len(a.get("f_stop", [])) == 1
    checks["timeline"] = manifest.get("timeline", {}).get("frame_count") == 10 and \
        manifest["timeline"]["start_frame"] == 1 and manifest["timeline"]["current_frame"] == 4 and \
        scene.frame_current == 4
    checks["animation_valid"] = not schema.validate_package_data(manifest, {}, True)
    points_for(rng, anim)  # not used: drawn so that what the rng gives below stays as it was
    frame_err = []
    for i in range(10):
        scene.frame_set(1 + i)
        frame_err.append(projection_error(scene, anim, rec, points_for(random.Random(i), anim), i))
    info["animated_error_px"] = frame_err
    checks["animated_frames"] = max(frame_err) < TOL_PX
    scene.frame_set(4)
    static, _ = cam_mod.camera_records(bpy.context, [anim])
    worst = 0.0
    for i in range(10):
        scene.frame_set(1 + i)
        worst = max(worst, projection_error(scene, anim, static[0], points_for(random.Random(i), anim)))
    info["negative_not_sampled_px"] = worst
    checks["negative_not_sampled"] = worst > 1.0
    scene.frame_set(4)

    # warnings: non-square pixels, a Lens Shift that would change with the zoom, a panoramic camera
    anim.data.shift_x = 0.1
    scene.render.pixel_aspect_x = 2.0
    pano = new_camera("Pano", "PANO")
    _, warnings = cam_mod.camera_records(bpy.context, [anim, pano], list(range(1, 11)))
    info["warnings"] = warnings
    checks["warn_pixels"] = any("not square" in w for w in warnings)
    checks["warn_fixed_changes"] = any("lens_shift" in w and "Daz cannot key" in w for w in warnings)
    checks["warn_pano"] = any(w.startswith("Pano: not exported") for w in warnings)
    anim.data.shift_x = 0.0
    scene.render.pixel_aspect_x = 1.0

    # round trip: Daz cameras imported (19.1), then exported
    daz = []
    for i in range(9):
        eye = [rng.uniform(-300.0, 300.0), rng.uniform(-50.0, 250.0), rng.uniform(-300.0, 300.0)]
        tgt = [rng.uniform(-50.0, 50.0), rng.uniform(0.0, 150.0), rng.uniform(-50.0, 50.0)]
        daz.append(synth.camera(
            f"Daz{i}", synth.look_at(eye, tgt, rng.uniform(-180.0, 180.0)), focal=rng.choice((18.0, 50.0, 85.0)),
            frame=rng.choice((36.0, 24.0)), shift=(rng.uniform(-6.0, 6.0), rng.uniform(-6.0, 6.0)) if i % 2 else
            (0.0, 0.0), size=SIZES[i % 3], perspective=i % 4 != 3, dof=i % 3 == 0,
            focal_distance=rng.uniform(80.0, 600.0), f_stop=rng.uniform(2.0, 22.0), blades=6 if i % 2 else 0,
            blade_rotation=rng.uniform(-30.0, 30.0)))
    manifest, _ = synth.cube_figure_package()
    manifest["objects"] = []
    manifest["cameras"] = daz
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, {})
        report = importer.import_package(tmp, bpy.context, set_camera=False)
    worst = {}
    for rec in daz:
        obj = bpy.data.objects[report["cameras"][rec["id"]]["object"]]
        set_size(scene, rec["render_size"])
        out, _ = cam_mod.camera_records(bpy.context, [obj])
        back = out[0]
        diffs = [abs(back[k] - rec[k]) for k in ("focal_length", "frame_width", "aperture_rotation")]
        if rec["perspective"]:  # Iray's orthographic cameras ignore Lens Shift: it is not imported (19.1)
            diffs += [abs(back["lens_shift"][j] - rec["lens_shift"][j]) for j in range(2)]
        else:
            diffs += back["lens_shift"]
        diffs += [abs(back["world_matrix"][r][c] - rec["world_matrix"][r][c]) / (100.0 if c == 3 else 1.0)
                  for r in range(3) for c in range(4)]
        if rec["depth_of_field"] or rec["perspective"]:
            diffs.append(abs(back["focal_distance"] - rec["focal_distance"]) / 100.0)
        if rec["depth_of_field"]:
            diffs.append(abs(back["f_stop"] - rec["f_stop"]))
        same = back["name"] == rec["name"] and back["label"] == obj.name and \
            back["perspective"] == rec["perspective"] and back["depth_of_field"] == rec["depth_of_field"] and \
            back["aperture_blades"] == rec["aperture_blades"] and back["render_size"] == rec["render_size"]
        worst[rec["id"]] = max(diffs) if same else float("inf")
    info["round_trip_worst"] = worst
    checks["round_trip"] = max(worst.values()) < 1e-4

    # a figure's pose with a camera sent along, keyed over the pose's frames
    fig_manifest, objects = synth.cube_figure_package()
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, fig_manifest, objects)
        report = importer.import_package(tmp, bpy.context, set_camera=False)
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    content = os.path.join(tmp_root, "content")
    os.makedirs(content)
    set_size(scene, SIZES[0])
    files, manifest = exporter.plan_export(bpy.context, mesh, content, os.path.join(tmp_root, "fig"),
                                           export_pose=True, animation=True, frame_start=2, frame_end=6,
                                           cameras=[anim])
    recs = manifest.get("cameras", [])
    checks["with_figure"] = [a["type"] for a in manifest["assets"]] == ["pose"] and len(recs) == 1 and \
        len(recs[0].get("animation", {}).get("world_matrices", [])) == 5 and \
        manifest["timeline"]["frame_count"] == 5 and not schema.validate_package_data(manifest, {}, True)
    exporter.write_export(files, manifest, os.path.join(tmp_root, "fig"))
    checks["written"] = os.path.isfile(os.path.join(tmp_root, "fig", "manifest.json"))
    _ext.finish(args, checks, info)


main()
