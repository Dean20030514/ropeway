# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.3, Blender side: play a vertex cache (spec/FORMAT.md "Vertex caches") and check every frame.

Run: cargo xtask blender-run tests/blender/test_vertex_cache_synth.py
No Daz content involved (crates/dbb-synth): the animated cube figure (it moves and turns over 13 frames) gets a PC2
cache in which every vertex wobbles around its rest place by up to 0.6 cm, a shape no bone or morph gives, as a
simulation would. At every frame Blender's evaluated vertices are compared with what Daz shows (the cache's points
carried by the figure's world matrix); half way between frames the cache is interpolated linearly; then re-timed to a
24 fps scene; negative controls: the cache off (the armature on again) and the cache one frame late.
Root plan item 84: a package with one simulated pose and no animation (a timeline of one frame) shows that shape at every
frame of the scene, whose frames, frame rate and actions stay as they are; without the Daz pose it is left out; a pose
sent afterwards says that the simulated shape does not follow.
"""

import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import animation, package  # noqa: E402

TOL_CM = 1e-4
STILL = 12


def import_cached(importer, tmp, **kw):
    manifest, objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
    package.write_package(tmp, manifest, objects)
    synth.write_cube_cache(tmp, manifest, objects)
    report = importer.import_package(tmp, bpy.context, **kw)
    return manifest, report


def import_still(importer, tmp, **kw):
    """The cube figure as frame STILL poses it, with that frame of its cache and no animation."""
    manifest, objects = synth.cube_posed_package(float(STILL))
    manifest["timeline"] = {"fps": 30.0, "start_frame": STILL, "frame_count": 1, "current_frame": STILL}
    manifest, objects = synth.add_cube_cache(manifest, objects)
    package.write_package(tmp, manifest, objects)
    synth.write_cube_cache(tmp, manifest, objects)
    report = importer.import_package(tmp, bpy.context, **kw)
    return report, bpy.data.objects[report["objects"]["CubeFigure"]["object"]]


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

    # one simulated pose, no animation
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 5, 90
    scene.frame_set(33)
    before = (scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end, scene.frame_current)
    with tempfile.TemporaryDirectory() as tmp:
        report, mesh = import_still(importer, tmp, animation=False)  # the drape is no animation: it comes all the same
        after = (scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end, scene.frame_current)
        info["still"] = {"warnings": report["warnings"], "simulated": report["simulated"], "scene": [before, after],
                         "actions": [a.name for a in bpy.data.actions]}
        checks["still_reported"] = report["animation"] is None and \
            [s["object"] for s in report["simulated"]] == [mesh.name] and \
            not [w for w in report["warnings"] if "cap_base.png" not in w]
        checks["still_scene_untouched"] = not bpy.data.actions and before == after
        errors = {}
        for f in (33, -40, 0, 1, STILL, STILL + 1, 500):
            scene.frame_set(f)
            errors[f] = max_error(evaluated_vertices(mesh), synth.cube_cache_world_points(STILL))
        info["still_error_cm"] = errors
        checks["still_at_every_frame"] = max(errors.values()) < TOL_CM
        mesh.modifiers[0].show_viewport = False
        for m in mesh.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = True
        bpy.context.view_layer.update()
        info["negative_still_off_cm"] = max_error(evaluated_vertices(mesh), synth.cube_cache_world_points(STILL))
        checks["negative_still_off"] = info["negative_still_off_cm"] > 100 * TOL_CM

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as tmp2:
        _, mesh = import_still(importer, tmp)
        package.write_package(tmp2, *synth.pose_update_package(*synth.cube_posed_package(3)))
        r = importer.import_package(tmp2, bpy.context)
        info["pose_after_still"] = r["warnings"]
        checks["pose_after_still_told"] = [w for w in r["warnings"] if "does not follow the figure" in w
                                           and mesh.name in w] != []
        mesh.modifiers[0].show_viewport = False  # turned off by the user: nothing to tell
        r = importer.import_package(tmp2, bpy.context)
        checks["nothing_told_when_off"] = not [w for w in r["warnings"] if "does not follow the figure" in w]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    with tempfile.TemporaryDirectory() as tmp:
        report, mesh = import_still(importer, tmp, apply_daz_pose=False)
        checks["still_without_the_pose"] = not report["simulated"] and mesh.modifiers[0].type != "MESH_CACHE" and \
            all(m.show_viewport for m in mesh.modifiers if m.type == "ARMATURE") and \
            [w for w in report["warnings"] if "simulated shape is left out" in w] != []

    _ext.finish(args, checks, info)


main()
