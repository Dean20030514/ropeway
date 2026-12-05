"""Plan item 3 acceptance, Blender side: import the packages of a tests/daz/export_g9.dsa run and compare with what
Daz computed (truth.json).

Run: python -I tools/blender_run.py tests/blender/check_g9.py -- --run work/daz-runs/<time>-Export
Checks (tolerance 0.01 mm = 0.001 cm):
  - vertex counts equal the Daz base geometry;
  - every object's vertices (rest pose, shape keys at their values) equal Daz's cached base-resolution geometry;
  - each of the 5 exported morphs at 1 gives Daz's geometry for every object (fitted items follow by drivers);
  - in 3 poses every Genesis 9 bone's head, tail and Daz end point equal Daz's posed positions;
  - the Daz channel model reproduces Daz's bone transforms; rest shapes do not depend on the pose;
  - "Send to Blender.dsa" (run without its dialog) writes the same object files as the module call.
Writes blender-check-<version>.json and side-by-side PNGs into the run folder.
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import evaluated_vertices, max_error, posed_bone_points  # noqa: E402
from dbb_format import axes, package  # noqa: E402

TOL_CM = 1e-3
POSES = ("pose1", "pose2", "pose3")


def fresh_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def chunk(flat):
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def objects_by_name(report):
    return {bpy.data.objects[v["object"]].get("dbb_name"): bpy.data.objects[v["object"]]
            for v in report["objects"].values()}


def render(path, cam_truth):
    """Workbench render through the same camera Daz used."""
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("dbbTestCamera")
    cam_data.lens = cam_truth["focal_length_mm"]
    cam_data.sensor_width = cam_truth["frame_width_mm"]
    cam_data.sensor_fit = cam_truth.get("sensor_fit", "AUTO")
    cam = bpy.data.objects.new("dbbTestCamera", cam_data)
    scene.collection.objects.link(cam)
    m = cam_truth["matrix"]
    c = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # Daz world -> Blender world; camera axes stay
    rot = [[sum(c[i][k] * m[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    loc = axes.point_to_blender((m[0][3], m[1][3], m[2][3]))
    from mathutils import Matrix
    cam.matrix_world = Matrix([rot[0] + [loc[0]], rot[1] + [loc[1]], rot[2] + [loc[2]], [0, 0, 0, 1]])
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = cam_truth["width"]
    scene.render.resolution_y = cam_truth["height"]
    scene.render.resolution_percentage = 100
    scene.render.filepath = path
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


def side_by_side(left, right, out):
    """Join two PNGs horizontally (Daz left, Blender right)."""
    if not (os.path.isfile(left) and os.path.isfile(right)):
        return False
    import numpy as np
    a = bpy.data.images.load(left)
    b = bpy.data.images.load(right)
    pa = np.array(a.pixels[:], dtype=np.float32).reshape(a.size[1], a.size[0], 4)
    pb = np.array(b.pixels[:], dtype=np.float32).reshape(b.size[1], b.size[0], 4)
    h = max(pa.shape[0], pb.shape[0])
    canvas = np.ones((h, pa.shape[1] + pb.shape[1], 4), dtype=np.float32)
    canvas[:pa.shape[0], :pa.shape[1]] = pa
    canvas[:pb.shape[0], pa.shape[1]:] = pb
    img = bpy.data.images.new("side_by_side", canvas.shape[1], canvas.shape[0], alpha=True)
    img.pixels.foreach_set(canvas.ravel())
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    return True


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    version = bpy.app.version_string
    checks, info = {}, {"blender": version}

    # rest shapes must not depend on the pose (pose-driven correctives are left out)
    rest = {o["id"]: o["mesh"]["vertices"] for o in package.read_package(os.path.join(run, "pkg-rest")).object_list()}
    worst = 0.0
    for p in POSES:
        for o in package.read_package(os.path.join(run, "pkg-" + p)).object_list():
            worst = max(worst, max_error(o["mesh"]["vertices"], rest[o["id"]]))
    info["rest_shape_change_across_poses_cm"] = worst
    checks["rest_independent_of_pose"] = worst < 1e-6

    # the menu script (Send to Blender.dsa, run without its dialog after pose 3) writes what the module call wrote
    action = os.path.join(run, "pkg-action")
    same = os.path.isfile(os.path.join(action, "manifest.json")) and sorted(
        os.listdir(os.path.join(action, "objects"))) == sorted(os.listdir(os.path.join(run, "pkg-pose3", "objects")))
    if same:
        for name in sorted(os.listdir(os.path.join(run, "pkg-pose3", "objects"))):
            with open(os.path.join(run, "pkg-pose3", "objects", name), "rb") as a, \
                    open(os.path.join(action, "objects", name), "rb") as b:
                same = same and a.read() == b.read()
    checks["menu_script_package"] = same

    # --- rest package: geometry and morphs ---
    importer = fresh_scene()
    report = importer.import_package(os.path.join(run, "pkg-rest"), bpy.context)
    info["import_rest"] = {"timings": report["timings"], "warnings": report["warnings"],
                           "follower_offsets": report["follower_offsets"]}
    objs = objects_by_name(report)
    counts, errors = {}, {}
    for name, flat in truth["rest"].items():
        obj = objs[name]
        counts[name] = len(obj.data.vertices) == len(flat) // 3 == obj["dbb_vertex_count"]
        errors[name] = max_error(evaluated_vertices(obj), chunk(flat))
    info["rest_vertex_error_cm"] = errors
    checks["vertex_counts"] = all(counts.values())
    checks["rest_vertices"] = max(errors.values()) < TOL_CM

    root = objs["Genesis9"]
    keys = root.data.shape_keys.key_blocks
    morph_err = {}
    for mname, states in truth["morphs"].items():
        saved = keys[mname].value
        keys[mname].value = 1.0
        bpy.context.view_layer.update()
        morph_err[mname] = {n: max_error(evaluated_vertices(objs[n]), chunk(flat)) for n, flat in states.items()}
        keys[mname].value = saved
    info["morph_vertex_error_cm"] = morph_err
    checks["morphs_at_1"] = max(max(v.values()) for v in morph_err.values()) < TOL_CM
    bpy.context.view_layer.update()
    if "camera" in truth:
        render(os.path.join(run, f"blender-{version}-rest.png"), truth["camera"])

    # --- poses: bones ---
    bone_err, model_dev = {}, {}
    for p in POSES:
        importer = fresh_scene()
        report = importer.import_package(os.path.join(run, "pkg-" + p), bpy.context)
        pkg = package.read_package(os.path.join(run, "pkg-" + p))
        g9 = pkg.objects["Genesis9"]
        arm = bpy.data.objects[report["armatures"]["Genesis9"]]
        world = {b["bone"]: b["world_matrix"] for b in g9["pose"]}
        worst = {"head": 0.0, "tail": 0.0, "end": 0.0}
        for b in g9["skeleton"]:
            t = truth["poses"][p][b["name"]]
            head, tail, end = posed_bone_points(arm, b["name"], b["end"])
            worst["head"] = max(worst["head"], max_error([head], [t["head"]]))
            worst["end"] = max(worst["end"], max_error([end], [t["tail"]]))
            expected_tail = axes.transform_point(world[b["name"]], importer.rest_tail_daz(b))
            worst["tail"] = max(worst["tail"], max_error([tail], [expected_tail]))
        bone_err[p] = worst
        model_dev[p] = report["pose_deviation_cm"]["Genesis9"]
        if p == "pose1" and "pose1" in truth.get("posed_vertices", {}):
            objs = objects_by_name(report)
            info["pose1_g9_vertex_error_cm_info_only"] = max_error(
                evaluated_vertices(objs["Genesis9"]), chunk(truth["posed_vertices"]["pose1"]["Genesis9"]))
        if p == "pose2" and "camera" in truth:
            render(os.path.join(run, f"blender-{version}-pose2.png"), truth["camera"])
    info["bone_error_cm"] = bone_err
    info["channel_model_deviation_cm"] = model_dev
    checks["bones_in_3_poses"] = max(max(v.values()) for v in bone_err.values()) < TOL_CM
    checks["channel_model"] = max(model_dev.values()) < TOL_CM

    shots = {}
    for state in ("rest", "pose2"):
        shots[state] = side_by_side(os.path.join(run, f"daz-{state}.png"),
                                    os.path.join(run, f"blender-{version}-{state}.png"),
                                    os.path.join(run, f"side-by-side-{version}-{state}.png"))
    info["side_by_side"] = shots

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"blender-check-{version}.json"), result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
