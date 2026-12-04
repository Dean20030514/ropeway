"""Blender smoke test: dbb_format works inside Blender's Python and a package mesh becomes a Blender mesh.

Run: python -I tools/blender_run.py tests/blender/smoke.py
"""

import json
import os
import sys
import tempfile

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbb_format import axes, package, synth  # noqa: E402


def script_args():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}


def main():
    args = script_args()
    manifest, objects = synth.cube_figure_package()
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        pkg = package.read_package(tmp, strict=True)
    fig = pkg.objects["CubeFigure"]
    mesh = bpy.data.meshes.new(fig["name"])
    mesh.from_pydata([axes.point_to_blender(v) for v in fig["mesh"]["vertices"]], [], fig["mesh"]["faces"])
    invalid = mesh.validate()
    obj = bpy.data.objects.new(fig["name"], mesh)
    bpy.context.scene.collection.objects.link(obj)
    top = max(v.co.z for v in mesh.vertices)
    checks = {
        "vertex_count": len(mesh.vertices) == fig["mesh"]["vertex_count"],
        "face_count": len(mesh.polygons) == len(fig["mesh"]["faces"]),
        "mesh_valid": not invalid,
        "height_is_20cm_up_z": abs(top - 0.20) < 1e-6,
    }
    result = {
        "ok": all(checks.values()),
        "checks": checks,
        "blender": bpy.app.version_string,
        "python": sys.version.split()[0],
        "user_resources": bpy.utils.resource_path("USER"),
    }
    with open(args["result"], "w", encoding="utf-8") as f:
        json.dump(result, f)
    if not result["ok"]:
        raise RuntimeError(f"smoke checks failed: {checks}")


main()
