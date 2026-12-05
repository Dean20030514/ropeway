"""Plan item 4 acceptance, Blender side: Genesis 9 from a tests/daz/export_g9.dsa package gets a sculpted shape key
and a changed pose, both are exported for Daz, and what Daz must show is written to expected.json for
tests/daz/load_g9.dsa and tests/daz/check_load_g9.py.

Run: python -I tools/blender_run.py tests/blender/export_g9_to_daz.py -- --src work/daz-runs/<time>-Export/pkg-pose1
         --out work/to-daz
Writes <out>/<tag>/ (tag = 52 or 53 from the Blender version): content/ (a temporary Daz content directory, never
mapped in Daz), pkg/ (the blender_to_daz package) and expected.json. Checks here: the written morph equals the
shape key, the pose preset holds every figure bone, and a G9 mesh whose vertex order or count changed is refused
without writing anything.
"""

import importlib
import json
import math
import os
import shutil
import sys

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes, dson  # noqa: E402

WORK = os.path.join(_ext.ROOT, "work")
TOL_CM = 1e-4


def files_under(folder):
    out = []
    for root, _, names in os.walk(folder):
        out.extend(os.path.join(root, n) for n in names)
    return sorted(out)


def daz_from_blender(co):
    """Blender metres, Z up -> Daz cm, Y up (written out here, not taken from dbb_format.axes)."""
    return (co[0] * 100.0, co[2] * 100.0, -co[1] * 100.0)


def sculpt(mesh, key_name):
    """A belly bulge on a new shape key: forward (Daz +Z), a little up and outwards. Returns {vertex: delta cm}."""
    kb = mesh.shape_key_add(name=key_name, from_mix=False)
    points = getattr(kb, "points", None) or kb.data
    expected = {}
    for i, p in enumerate(points):
        x, y, z = daz_from_blender(p.co)
        if not (95.0 <= y <= 125.0 and z > 3.0 and abs(x) < 15.0):
            continue
        w = math.sin(math.pi * (y - 95.0) / 30.0) ** 2 * (1.0 - abs(x) / 15.0)
        d = (0.2 * w * (1.0 if x >= 0 else -1.0), 0.3 * w, 1.2 * w)  # cm, Daz axes
        if max(abs(c) for c in d) < 1e-3:
            continue
        p.co.x += d[0] / 100.0
        p.co.y -= d[2] / 100.0
        p.co.z += d[1] / 100.0
        expected[i] = d
    kb.value = 0.8
    return kb, expected


def halve_rotation(pb):
    """What a user might do: turn the bone halfway back to rest, in quaternion mode."""
    q = pb.matrix_basis.to_quaternion()
    loc = pb.matrix_basis.to_translation()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q, 0.5)
    pb.location = loc


def figure_bones(arm):
    return [b for b in arm.data.bones if "dbb_rotation_order" in b and "dbb_follower" not in b]


def posed_bones(arm):
    """Bone -> rest-to-posed matrix (figure space, Daz cm) and posed head (Daz cm)."""
    bpy.context.view_layer.update()
    out = {}
    for bone in figure_bones(arm):
        pb = arm.pose.bones[bone.name]
        moved = pb.matrix @ bone.matrix_local.inverted()
        out[bone.name] = {
            "W": axes.matrix_to_daz([[float(moved[i][j]) for j in range(4)] for i in range(4)]),
            "head": list(daz_from_blender(pb.head)),
        }
    return out


def edit_mode(obj, fn):
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def refusal(exporter, mesh, content, pkg, key):
    before = files_under(content)
    try:
        exporter.export_to_daz(bpy.context, mesh, content, pkg, shape_keys=[key], export_pose=True)
    except (exporter.ExportError_, exporter.dson.MorphMismatch) as e:
        return str(e), files_under(content) != before or os.path.exists(pkg)
    return None, True


def main():
    args = _ext.script_args()
    src, out_root = os.path.abspath(args["src"]), os.path.abspath(args["out"])
    tag = "%d%d" % bpy.app.version[:2]
    out = os.path.join(out_root, tag)
    if os.path.commonpath([out, WORK]) != WORK:
        raise RuntimeError(f"--out must be under {WORK}")
    shutil.rmtree(out, ignore_errors=True)
    content, pkg = os.path.join(out, "content"), os.path.join(out, "pkg")
    os.makedirs(content)
    checks, info = {}, {"tag": tag, "blender": bpy.app.version_string}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    report = importer.import_package(src, bpy.context)
    arm = bpy.data.objects[report["armatures"]["Genesis9"]]
    mesh = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
    checks["figure_at_origin"] = arm.matrix_world == Matrix.Identity(4)

    key_name = f"DBB Belly {tag}"
    kb, expected_deltas = sculpt(mesh, key_name)
    info["moved_vertices"] = len(expected_deltas)
    for name in ("head", "spine2"):
        halve_rotation(arm.pose.bones[name])
    hip = arm.pose.bones["hip"]
    hip.location = hip.location + Vector((0.02, 0.01, -0.015))  # metres, in the bone's rest frame
    expected_bones = posed_bones(arm)
    info["bones"] = len(expected_bones)

    pose_name = f"DBB pose {tag}"
    r = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=pkg, shape_key=key_name,
                                        export_pose=True, pose_name=pose_name)
    checks["operator_finished"] = r == {"FINISHED"}
    with open(os.path.join(pkg, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    morph_asset = next(a for a in manifest["assets"] if a["type"] == "morph")
    pose_asset = next(a for a in manifest["assets"] if a["type"] == "pose")

    # the written morph is the shape key (here, before Daz sees it)
    lib = dson.read_dson(morph_asset["path"])["modifier_library"][0]
    written = {d[0]: d[1:] for d in lib["morph"]["deltas"]["values"]}
    worst = max(max(abs(a - b) for a, b in zip(written.get(i, (0, 0, 0)), expected_deltas.get(i, (0, 0, 0))))
                for i in set(written) | set(expected_deltas))
    info["dsf_delta_error_cm"] = worst
    checks["dsf_deltas"] = worst < TOL_CM and set(written) == set(expected_deltas)
    checks["dsf_label_group"] = lib["channel"]["label"] == key_name and lib["group"] == exporter.DEFAULT_GROUP
    duf = dson.read_dson(pose_asset["path"])
    bones_in_preset = {a["url"].split("/")[3].split(":")[0] for a in duf["scene"]["animations"]}
    checks["preset_bones"] = bones_in_preset == set(expected_bones)
    checks["preset_in_content"] = os.path.commonpath([os.path.abspath(pose_asset["path"]), content]) == content

    expected = {
        "tag": tag, "blender": bpy.app.version_string,
        "manifest": os.path.join(pkg, "manifest.json").replace("\\", "/"),
        "content": content.replace("\\", "/"),
        "morph": {"name": morph_asset["name"], "label": key_name, "group": exporter.DEFAULT_GROUP,
                  "value": round(kb.value, 6), "vertex_count": int(mesh["dbb_vertex_count"]),
                  "deltas": {str(i): list(d) for i, d in sorted(expected_deltas.items())}},
        "pose": {"name": pose_asset["name"], "path": pose_asset["path"], "bones": expected_bones},
    }
    written_files = files_under(content)

    # refusals on the real figure: nothing more is written
    def reverse_vertices():
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.sort_elements(type="REVERSE", elements={"VERT"})

    edit_mode(mesh, reverse_vertices)
    msg, wrote = refusal(exporter, mesh, content, os.path.join(out, "pkg-refused-order"), key_name)
    info["refused_order"] = msg
    checks["refuses_vertex_order"] = bool(msg) and "order" in msg and not wrote

    def remove_vertex():
        bm = bmesh.from_edit_mesh(mesh.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[0]], context="VERTS")
        bmesh.update_edit_mesh(mesh.data)

    edit_mode(mesh, remove_vertex)
    msg, wrote = refusal(exporter, mesh, content, os.path.join(out, "pkg-refused-count"), key_name)
    info["refused_count"] = msg
    checks["refuses_vertex_count"] = bool(msg) and "removed" in msg and not wrote
    checks["content_unchanged"] = files_under(content) == written_files
    expected["files"] = [p.replace("\\", "/") for p in written_files]

    with open(os.path.join(out, "expected.json"), "w", encoding="ascii") as f:
        json.dump(expected, f)
    info["expected"] = os.path.join(out, "expected.json")
    _ext.write_result(args["result"], {"ok": all(checks.values()), "checks": checks, "info": info})


main()
