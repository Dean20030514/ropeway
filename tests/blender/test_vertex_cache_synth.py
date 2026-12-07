"""Plan item 10.3, Blender side: play a vertex cache (format/SPEC.md "Vertex caches") and check every frame.

Run: python -I tools/blender_run.py tests/blender/test_vertex_cache_synth.py
No Daz content involved (dbb_format.synth): the animated cube figure (it moves and turns over 13 frames) gets a PC2
cache in which every vertex wobbles around its rest place by up to 0.6 cm, a shape no bone or morph gives, as a
simulation would. At every frame Blender's evaluated vertices are compared with what Daz shows (the cache's points
carried by the figure's world matrix); half way between frames the cache is interpolated linearly; then re-timed to a
24 fps scene; negative controls: the cache off (the armature on again) and the cache one frame late.
"""

import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import animation, package, synth  # noqa: E402

TOL_CM = 1e-4


def import_cached(importer, tmp, **kw):
    manifest, objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
    package.write_package(tmp, manifest, objects)
    synth.write_cube_cache(tmp, manifest, objects)
    report = importer.import_package(tmp, bpy.context, **kw)
    return manifest, report


def frame_error(mesh, f, blender_frame):
    whole = int(blender_frame // 1)
    bpy.context.scene.frame_set(whole, subframe=blender_frame - whole)
    return max_error(evaluated_vertices(mesh), synth.cube_cache_world_points(f))


def local_vertices(mesh):
    bpy.context.view_layer.update()
    ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return [tuple(v.co) for v in me.vertices]
    finally:
        ev.to_mesh_clear()


def main():
    args = _ext.script_args()
    importer = _ext.install()
    checks, info = {}, {}
    scene = bpy.context.scene
    with tempfile.TemporaryDirectory() as tmp:  # the modifier reads the file while Blender evaluates
        manifest, report = import_cached(importer, tmp)
        timeline = manifest["timeline"]
        info["warnings"] = report["warnings"]
        info["caches"] = report["animation"]["caches"]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        mods = list(mesh.modifiers)
        info["modifiers"] = [(m.name, m.type, m.show_viewport) for m in mods]
        checks["no_warnings"] = not [w for w in report["warnings"] if "cap_base.png" not in w]
        checks["reported"] = [c["object"] for c in report["animation"]["caches"]] == [mesh.name]
        checks["cache_first"] = mods[0].type == "MESH_CACHE" and mods[0].cache_format == "PC2" and \
            os.path.normcase(mods[0].filepath) == os.path.normcase(os.path.join(tmp, "cache", "CubeFigure.pc2"))
        checks["armature_off"] = all(not m.show_viewport and not m.show_render for m in mods if m.type == "ARMATURE")
        hat = bpy.data.objects[report["objects"]["Hat"]["object"]]
        checks["others_untouched"] = not [m for m in hat.modifiers if m.type == "MESH_CACHE"]

        worst = 0.0
        for f in animation.frames(timeline):
            worst = max(worst, frame_error(mesh, f, float(f)))
        info["frames_error_cm"] = worst
        checks["frames"] = worst < TOL_CM
        # half way between frames 3 and 4 every point is half way (in the object's space)
        scene.frame_set(3)
        a = local_vertices(mesh)
        scene.frame_set(4)
        b = local_vertices(mesh)
        scene.frame_set(3, subframe=0.5)
        mid = local_vertices(mesh)
        info["between_frames_error_m"] = max(abs(m - 0.5 * (p + q)) for u, v, w in zip(a, b, mid)
                                             for p, q, m in zip(u, v, w))
        checks["linear_between_frames"] = info["between_frames_error_m"] < 1e-6

        # negative controls
        cache = mods[0]
        cache.show_viewport = False
        for m in mods:
            if m.type == "ARMATURE":
                m.show_viewport = True
        off = max(frame_error(mesh, f, float(f)) for f in (0, 12))
        cache.show_viewport = True
        for m in mods:
            if m.type == "ARMATURE":
                m.show_viewport = False
        info["negative_cache_off_cm"] = off
        checks["negative_cache_off"] = off > 100 * TOL_CM
        cache.frame_start -= 1.0  # one frame late
        late = max(frame_error(mesh, f, float(f)) for f in (3, 9))
        cache.frame_start += 1.0
        info["negative_one_frame_late_cm"] = late
        checks["negative_one_frame_late"] = late > 100 * TOL_CM
        checks["after_negatives"] = frame_error(mesh, 12, 12.0) < TOL_CM

    # a 24 fps scene that keeps its own timing: Daz frame f lands at f * 24 / 30
    scene.render.fps, scene.render.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 250, 1
    with tempfile.TemporaryDirectory() as tmp:
        _, r2 = import_cached(importer, tmp, set_timeline=False)
        mesh2 = bpy.data.objects[r2["objects"]["CubeFigure"]["object"]]
        info["retimed_modifier"] = (mesh2.modifiers[0].frame_scale, mesh2.modifiers[0].frame_start)
        worst = max(frame_error(mesh2, f, f * 24.0 / 30.0) for f in (0, 5, 6, 12))  # Blender 0, 4, 4.8, 9.6
        info["retimed_error_cm"] = worst
        checks["retimed"] = worst < TOL_CM

    # animation not asked for: no cache, the armature poses the figure
    with tempfile.TemporaryDirectory() as tmp:
        _, r3 = import_cached(importer, tmp, animation=False)
        mesh3 = bpy.data.objects[r3["objects"]["CubeFigure"]["object"]]
        checks["animation_off"] = r3["animation"] is None and \
            not [m for m in mesh3.modifiers if m.type == "MESH_CACHE"] and \
            all(m.show_viewport for m in mesh3.modifiers if m.type == "ARMATURE")

    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
