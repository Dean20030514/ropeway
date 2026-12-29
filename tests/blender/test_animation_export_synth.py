# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.2, Blender side: "Blender to Daz" writes the animation as a pose preset with a key per frame.

Run: cargo xtask blender-run --version all tests/blender/test_animation_export_synth.py
No Daz content involved (crates/dbb-synth, spec/FORMAT.md "Animation"). Imports the animated cube figure of plan item
10.1 (it moves and turns, its bones turn, move and grow, its sliders change) and exports it back with animation. At
every frame the preset's values, set the way Daz's loader sets them (test_slider_export_synth.daz_load plus the
figure node's channels), must put every bone and vertex where Blender shows them and where Daz had them
(synth.cube_frame). Then an IK target and a second armature drive the bones (no keys on them): the preset follows.
Also: a custom range, a 24 fps scene, a figure imported without Object.node, the static preset unchanged, a negative
start frame refused. Negative controls: the next frame's values, the figure node's channels left out.
"""

import importlib
import json
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import bone_error, evaluated_vertices, max_error  # noqa: E402
from dbb_format import axes, dson, package, pose  # noqa: E402
from test_slider_export_synth import daz_load  # noqa: E402

TOL_CM = 1e-4
FIGURE = "name://@selection:?"


def preset_frames(path, timeline):
    """(per frame: url -> value, number of single-key properties, key times are frame / fps)."""
    duf = dson.read_dson(path)
    n, fps, start = timeline["frame_count"], timeline["fps"], timeline["start_frame"]
    out = [{} for _ in range(n)]
    single, times_ok = 0, True
    for a in duf["scene"]["animations"]:
        keys = a["keys"]
        if len(keys) == 1:
            single += 1
            times_ok = times_ok and abs(keys[0][0] * fps - start) < 1e-9
            for d in out:
                d[a["url"]] = keys[0][1]
            continue
        times_ok = times_ok and len(keys) == n and all(abs(t * fps - (start + i)) < 1e-9
                                                      for i, (t, _v) in enumerate(keys))
        for i, (_t, v) in enumerate(keys[:n]):
            out[i][a["url"]] = v
    return out, single, times_ok


def figure_node_matrix(urls, node):
    """The figure node's transform from the preset's figure channels (identity without them)."""
    if FIGURE + "rotation/x/value" not in urls:
        return [list(r) for r in pose.IDENTITY]
    ch = {"rotation": [urls[FIGURE + f"rotation/{a}/value"] for a in "xyz"],
          "translation": [urls[FIGURE + f"translation/{a}/value"] for a in "xyz"],
          "scale": [urls[FIGURE + f"scale/{a}/value"] for a in "xyz"],
          "general_scale": urls[FIGURE + "scale/general/value"]}
    bone = {"name": "figure", "center": node["center"], "orientation": node["orientation"],
            "rotation_order": node["rotation_order"]}
    return pose.local_matrix(bone, ch)


def daz_shows(fig, urls, f):
    """(bone world matrices, vertices) Daz shows with the preset's values of one frame; Stretch (a shape morph,
    which the preset does not carry) keeps Daz's own animation."""
    shape = dict(fig, morphs=[dict(m, value=synth.cube_frame(f)["stretch"]) if m["name"] == "Stretch" else m
                              for m in fig["morphs"]])
    world, verts, _values = daz_load(shape, urls)
    node = figure_node_matrix(urls, fig["node"])
    world = {b: pose.mat_mul(node, m) for b, m in world.items()}
    return world, [axes.transform_point(node, v) for v in verts]


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True, animated=True)
    fig = objects["CubeFigure"]
    scene = bpy.context.scene
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)
        report = importer.import_package(src, bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        checks["node_stored"] = arm["dbb_node"].to_dict()["rotation_order"] == synth.NODE_ROTATION_ORDER
        runs = 0

        def export(label, **options):
            nonlocal runs
            runs += 1
            content = os.path.join(tmp, f"content-{runs}")
            os.makedirs(content)
            r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, f"pkg-{runs}"),
                                       pose_name=label, **options)
            with open(os.path.join(r["package"], "manifest.json"), encoding="utf-8") as fh:
                m = json.load(fh)
            info[f"{label}_warnings"] = r["warnings"]
            return r, m

        def frame_errors(frames, timeline, shift=0):
            """Worst (bone, vertex error vs Blender, bone error vs Daz's own frame) over the frames; with `shift` the
            values of frame i + shift are set at frame i."""
            worst = [0.0, 0.0, 0.0]
            for i in range(len(frames) - shift):
                f = timeline["start_frame"] + i
                scene.frame_set(f)
                world, verts = daz_shows(fig, frames[i + shift], f)
                fr = synth.cube_frame(f)
                daz = pose.world_matrices(fig["skeleton"], fr["pose"], fr["world"], fr["centers"])
                own = max(max_error([axes.transform_point(world[b["name"]], p) for p in (b["center"], b["end"])],
                                    [axes.transform_point(daz[b["name"]], p) for p in (b["center"], b["end"])])
                          for b in fig["skeleton"])
                errs = [bone_error(arm, fig["skeleton"], world), max_error(evaluated_vertices(mesh), verts), own]
                worst = [max(a, b) for a, b in zip(worst, errs)]
            return worst

        # the scene's frame range at Daz's frame rate (the import set them): frames 0-12 at 30 fps, current 6
        r, m = export("Walk", animation=True)
        tl = m.get("timeline")
        info["timeline"] = tl
        checks["timeline"] = tl == {"fps": 30.0, "start_frame": 0, "frame_count": synth.ANIM_FRAMES,
                                    "current_frame": synth.ANIM_CURRENT}
        checks["report"] = r.get("animation", {}).get("figure") is True and r.get("sliders") == 2
        checks["scene_frame_kept"] = scene.frame_current == synth.ANIM_CURRENT
        frames, single, times_ok = preset_frames(r["assets"][0]["path"], tl)
        info["single_key_properties"] = single
        checks["key_times"] = times_ok
        urls = frames[0]
        # constants have one key (lower's X rotation, the figure's scale), what moves one per frame
        checks["constants_one_key"] = single >= 10 and len(urls) == 10 + 3 * 10 + 2
        smile = [fr["name://@selection#Smile:?value/value"] for fr in frames]
        checks["slider_own_values"] = max(abs(v - synth.cube_frame(f)["own"]["CubeFigure:Smile"])
                                          for f, v in enumerate(smile)) < 1e-6
        turn = [fr[FIGURE + "rotation/y/value"] for fr in frames]
        move = [fr[FIGURE + "translation/x/value"] for fr in frames]
        checks["figure_channels"] = max(max(abs(a - 20.0 * synth._anim_t(f)), abs(b - 10.0 * synth._anim_t(f)))
                                        for f, (a, b) in enumerate(zip(turn, move))) < 1e-4
        worst = frame_errors(frames, tl)
        info["frames_error_cm"] = worst
        checks["frames"] = max(worst) < TOL_CM
        # own values (plan item 17.2): the twist bone tip holds its own part (0) at every frame, `shown` what Daz shows
        tip_x = "name://@selection/tip:?rotation/x/value"
        shown = m["assets"][0].get("shown", {})
        info["shown_urls"] = sorted(shown)
        checks["own_twist"] = max(abs(fr[tip_x]) for fr in frames) < 1e-6
        checks["shown_per_frame"] = (tip_x in shown and len(shown[tip_x]) == synth.ANIM_FRAMES
                                     and all(len(v) in (1, synth.ANIM_FRAMES) for v in shown.values()))
        # negative controls: the next frame's values; no figure node channels
        worst = frame_errors(frames, tl, shift=1)
        info["negative_next_frame_cm"] = worst
        checks["negative_next_frame"] = min(worst[:2]) > 100 * TOL_CM
        no_figure = [{k: v for k, v in fr.items() if not k.startswith(FIGURE)} for fr in frames]
        worst = frame_errors(no_figure, tl)
        info["negative_no_figure_cm"] = worst
        checks["negative_no_figure"] = min(worst[:2]) > 100 * TOL_CM

        # the static preset is as before: one key at time 0, the current frame's values, no timeline
        scene.frame_set(synth.ANIM_CURRENT)  # the checks above left the scene at their last frame
        r_static, m_static = export("Static")
        static, single_s, _ = preset_frames(r_static["assets"][0]["path"],
                                            {"fps": 30.0, "start_frame": 0, "frame_count": 1})
        diffs = {k: abs(v - frames[synth.ANIM_CURRENT][k]) for k, v in static[0].items()}
        info["static_vs_frame"] = max(diffs.items(), key=lambda kv: kv[1])
        info["static_shape"] = ["timeline" in m_static, "animation" in r_static, single_s, len(static[0])]
        checks["static_unchanged"] = ("timeline" not in m_static and "animation" not in r_static
                                      and single_s == len(static[0]) and not any(k.startswith(FIGURE) for k in static[0])
                                      and max(diffs.values()) < 1e-6)  # constants: one key within CONSTANT_TOLERANCE

        # a custom range
        r_part, m_part = export("Part", animation=True, frame_start=3, frame_end=8)
        tl_part = m_part["timeline"]
        part, _s, times_ok = preset_frames(r_part["assets"][0]["path"], tl_part)
        checks["custom_range"] = (tl_part["start_frame"], tl_part["frame_count"]) == (3, 6) and times_ok and \
            all(max(abs(part[i][k] - frames[3 + i][k]) for k in part[i]) < 1e-6 for i in range(6))
        # Daz's timeline has no negative frames
        try:
            export("Negative", animation=True, frame_start=-2, frame_end=4)
            checks["negative_start_refused"] = False
        except exporter.ExportError_ as e:
            checks["negative_start_refused"] = "timeline at 0" in str(e)

        # an IK target and a second armature move the bones: nothing keyed on them, the preset follows Blender
        target = bpy.data.objects.new("IKTarget", None)
        scene.collection.objects.link(target)
        for f, x in ((0, 0.05), (12, -0.05)):
            target.location = axes.point_to_blender([x * 100.0, 24.0, 6.0])
            target.keyframe_insert("location", frame=f)
        ik = arm.pose.bones["upper"].constraints.new("IK")
        ik.target, ik.chain_count = target, 1
        driver_data = bpy.data.armatures.new("Driver")
        driver = bpy.data.objects.new("Driver", driver_data)
        scene.collection.objects.link(driver)
        bpy.context.view_layer.objects.active = driver
        bpy.ops.object.mode_set(mode="EDIT")
        eb = driver_data.edit_bones.new("turn")
        eb.head, eb.tail = (0.0, 0.0, 0.0), (0.0, 0.0, 0.1)
        bpy.ops.object.mode_set(mode="OBJECT")
        pb = driver.pose.bones["turn"]
        pb.rotation_mode = "XYZ"
        for f, a in ((0, -25.0), (12, 35.0)):
            pb.rotation_euler = (0.0, math.radians(a), 0.0)
            pb.keyframe_insert("rotation_euler", frame=f)
        copy = arm.pose.bones["lower"].constraints.new("COPY_ROTATION")
        copy.target, copy.subtarget = driver, "turn"
        copy.target_space = copy.owner_space = "LOCAL"
        bpy.context.view_layer.objects.active = mesh
        r_rig, m_rig = export("Rigs", animation=True)
        rig_frames, _s, _t = preset_frames(r_rig["assets"][0]["path"], m_rig["timeline"])
        worst = [0.0, 0.0]
        for i, urls_i in enumerate(rig_frames):
            scene.frame_set(i)
            world, verts = daz_shows(fig, urls_i, i)
            worst = [max(worst[0], bone_error(arm, fig["skeleton"], world)),
                     max(worst[1], max_error(evaluated_vertices(mesh), verts))]
        info["rigs_error_cm"] = worst
        checks["rigs"] = max(worst) < TOL_CM
        lower_y = [fr["name://@selection/lower:?rotation/y/value"] for fr in frames]
        rig_lower_y = [fr["name://@selection/lower:?rotation/y/value"] for fr in rig_frames]
        info["rigs_lower_y_change"] = max(abs(a - b) for a, b in zip(lower_y, rig_lower_y))
        checks["rigs_moved_bones"] = info["rigs_lower_y_change"] > 1.0  # the constraints really took over
        arm.pose.bones["upper"].constraints.remove(ik)
        arm.pose.bones["lower"].constraints.remove(copy)

        # a 24 fps scene: the timeline and key times follow it
        scene.render.fps, scene.render.fps_base = 24, 1.0
        r24, m24 = export("Fps24", animation=True, frame_start=0, frame_end=4)
        frames24, _s, times_ok = preset_frames(r24["assets"][0]["path"], m24["timeline"])
        checks["fps24"] = m24["timeline"]["fps"] == 24.0 and times_ok
        scene.render.fps = 30

        # rule 28: its place is the world's, unless what it hangs on came from Daz (dbb_import.js warns with it)
        checks["in_the_world"] = m["assets"][0].get("in_world") is True
        holder = bpy.data.objects.new("Row", None)
        scene.collection.objects.link(holder)
        arm.parent = holder
        checks["on_my_own_empty_too"] = export("OnMine", animation=True)[1]["assets"][0].get("in_world") is True
        holder["dbb_id"] = "Row"
        checks["not_on_what_came_from_daz"] = "in_world" not in export("OnDaz", animation=True)[1]["assets"][0]
        arm.parent = None

        # a figure imported without Object.node: its movement stays out, with a warning
        del arm["dbb_node"]
        r_old, m_old = export("NoNode", animation=True)
        old, _s, _t = preset_frames(r_old["assets"][0]["path"], m_old["timeline"])
        checks["no_node_warned"] = any("rotation order" in w for w in r_old["warnings"]) and \
            not any(k.startswith(FIGURE) for k in old[0]) and "in_world" not in m_old["assets"][0]

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
