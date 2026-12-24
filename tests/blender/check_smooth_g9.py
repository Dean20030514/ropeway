# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 85 acceptance, Blender side: the packages of a tests/daz/smooth_g9.dsa run (Genesis 9 with the G9
Base Shirt and Shorts, at rest and in three poses) against what Daz showed with its smoothing off and on
(truth-<pose>.json).

Run: cargo xtask blender-run --version all tests/blender/check_smooth_g9.py -- --run work/daz-runs/<time>-Smooth85
Checks:
  1. the records: smoothing on both garments, naming what each collides with (its figure, the shorts, or null when that
     was not sent), none for the shirt with its smoothing off and for the bikini;
  2. with the modifier: in pose 3 at most 5 vertices of a garment more than 0.1 cm inside the body, at rest none moved by
     more than 0.2 cm, and in every pose the mean distance to Daz's smoothed shape at most 0.005 cm larger than without;
     as shown too (subdivided as imported) no more vertices inside than without;
  3. negative control: without it 49 and 61 vertices inside in pose 3 (the shapes Daz shows with its smoothing off);
  4. as imported the modifier is on in renders and off in the viewport, and playing 60 frames with both garments takes at
     most 25 % longer than with nothing to keep out of. How much longer with it on in the viewport is written down only;
     no window here: --play in a Blender with a window measures the drawing too, see play().
Writes smooth-check-<version>.json into the run folder.
"""

import json
import os
import sys
import time
import traceback

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _support import load_json  # noqa: E402
from dbb_format import package  # noqa: E402

POSES = ("rest", "pose1", "pose2", "pose3")
BODY, SHIRT, SHORTS = "Genesis9", "G9BaseShirt", "EssentialShortsG9"
WITHOUT = {SHIRT: 49, SHORTS: 61}  # vertices inside in pose 3 (2026-12-24, probe_sim_smooth.dsa)
DEEP_CM, MOST_INSIDE, MOST_MOVED_CM, MOST_FARTHER_CM, SLOWER = 0.1, 5, 0.2, 0.005, 1.25
FRAMES, ROUNDS = 60, 5


def shown(obj):
    """The evaluated vertices, in Daz's axes and centimetres, and the faces."""
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        co = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", co)
        faces = [tuple(p.vertices) for p in me.polygons]
    finally:
        ev.to_mesh_clear()
    mat = np.array(obj.matrix_world)
    w = co.reshape(-1, 3).astype(np.float64) @ mat[:3, :3].T + mat[:3, 3]
    return np.stack([w[:, 0], w[:, 2], -w[:, 1]], axis=1) * 100.0, faces


def inside(tree, points):
    """How many vertices are more than DEEP_CM inside the surface, and the deepest."""
    n, deepest = 0, 0.0
    for p in points:
        at, normal, _i, d = tree.find_nearest(Vector(p))
        if at is not None and (Vector(p) - at).dot(normal) < 0.0:
            deepest = max(deepest, d)
            n += d > DEEP_CM
    return n, round(deepest, 4)


def load(folder, importer=None, **options):
    if importer is None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
    r = importer.import_package(folder, bpy.context, **options)
    return r, {k: bpy.data.objects[o["object"]] for k, o in r["objects"].items()}


def keepers(objs):
    return [m for o in objs for m in o.modifiers if m.type == "SHRINKWRAP"]


def switch(objs, on):
    for m in keepers(objs):
        m.show_viewport = on
    bpy.context.view_layer.update()


def move(run, importer=None):
    """The dressed figure keyed from rest to pose 3 and back over FRAMES frames: its garments, and what
    switches their modifiers: "as imported" gives and takes the body they keep out of (without one they do nothing),
    "on in the viewport" shows and hides them."""
    r, o = load(os.path.join(run, "pkg-pose3"), importer)
    arm = bpy.data.objects[r["armatures"][BODY]]
    for pb in arm.pose.bones:
        pb.keyframe_insert("rotation_euler" if pb.rotation_mode != "QUATERNION" else "rotation_quaternion",
                           frame=FRAMES // 2)
        if pb.rotation_mode != "QUATERNION":
            pb.rotation_euler = (0.0, 0.0, 0.0)
            for f in (1, FRAMES):
                pb.keyframe_insert("rotation_euler", frame=f)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, FRAMES
    garments = [o[SHIRT], o[SHORTS]]
    return garments, {"as imported": lambda on: aim(garments, o[BODY] if on else None),
                      "on in the viewport": lambda on: switch(garments, on)}


def aim(objs, target):
    for m in keepers(objs):
        m.target = target


def timed(play, turn):
    """Seconds of ROUNDS rounds of `play`, without and with the modifiers (`turn` switches them), taken in turns."""
    times = {False: [], True: []}
    for k in range(ROUNDS + 1):
        for on in (False, True):
            turn(on)
            t = time.perf_counter()
            play()
            if k:  # the first round fills caches
                times[on].append(round(time.perf_counter() - t, 4))
    without, with_ = (min(times[on]) for on in (False, True))  # the least disturbed by the rest of the computer
    return {"without_s": without, "with_s": with_, "ratio": round(with_ / without, 3),
            "rounds": times[False] + times[True]}


def all_frames():
    for f in range(1, FRAMES + 1):
        bpy.context.scene.frame_set(f)
        bpy.context.evaluated_depsgraph_get()


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load_json(os.path.join(run, "result.json"))
    checks, info = {}, {"blender": bpy.app.version_string, "daz": daz["info"], "exports": daz["exports"]}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"]

    # --- 1. the records
    def records(name):
        return {r["id"]: r["smoothing"] for r in package.read_package(os.path.join(run, "pkg-" + name)).object_list()
                if r.get("smoothing")}

    base = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
    found = info["records"] = {n: records(n) for n in daz["exports"]}
    both = {SHIRT: base, SHORTS: base}
    want = {**{p: both for p in POSES}, "off": {SHORTS: base}, "bikini": both, "alone": {SHIRT: base},
            "other": {**both, SHIRT: {**base, "collision_item": SHORTS}},
            "alone-other": {SHIRT: {**base, "collision_item": None}}}
    checks["records"] = {n: {k: v for k, v in got.items() if k in both or k == daz["info"]["bikini"]["id"]}
                         for n, got in found.items()} == want
    info["others_with_smoothing"] = sorted({k for got in found.values() for k in got} - set(both))
    checks["not_sent_is_said"] = any("which is not exported" in w for w in daz["exports"]["alone-other"]["warnings"]) \
        and not any("which is not exported" in w for n, e in daz["exports"].items() if n != "alone-other"
                    for w in e["warnings"])

    # --- 2 and 3. the shapes
    rows = info["shapes"] = {}
    for pose in POSES:
        truth = {k: np.array(v).reshape(-1, 3) for k, v in load_json(os.path.join(run, f"truth-{pose}.json")).items()}
        r, o = load(os.path.join(run, "pkg-" + pose))
        garments = [o[SHIRT], o[SHORTS]]
        rows[pose] = {"warnings": r["warnings"], "collision": {k: v.get("collision") for k, v in r["objects"].items()}}
        checks[pose + "_modifiers"] = all([(m.target, m.show_render, m.show_viewport) for m in keepers([g])] == [
            (o[BODY], True, False)] for g in garments) and len(keepers(bpy.data.objects)) == 2 + sum(
            1 for k in info["others_with_smoothing"] if found[pose].get(k, {}).get("collide"))
        as_shown = {}
        for on in (True, False):
            switch(garments, on)
            body = shown(o[BODY])
            tree = BVHTree.FromPolygons([Vector(v) for v in body[0]], body[1])
            as_shown[on] = {g: inside(tree, shown(o[g])[0]) for g in WITHOUT}
        rows[pose]["inside as shown, with and without"] = [as_shown[True], as_shown[False]]
        checks[pose + "_as_shown_not_worse"] = all(as_shown[True][g][0] <= as_shown[False][g][0] for g in WITHOUT)
        for x in bpy.data.objects:  # Daz's cached shapes are the base meshes
            for m in x.modifiers:
                if m.type in ("SUBSURF", "MULTIRES"):
                    m.show_viewport = False
        switch(garments, True)
        faces = [tuple(p.vertices) for p in o[BODY].data.polygons]
        tree = BVHTree.FromPolygons([Vector(v) for v in truth[BODY]], faces)
        for g in WITHOUT:
            switch(garments, True)
            with_ = shown(o[g])[0]
            switch(garments, False)
            without = shown(o[g])[0]
            daz_on, daz_off = truth[g + "_on"], truth[g + "_off"]
            near = [float(np.linalg.norm(x - daz_on, axis=1).mean()) for x in (with_, without)]
            row = rows[pose][g] = {
                "inside with": inside(tree, with_), "inside without": inside(tree, without),
                "inside daz smoothed": inside(tree, daz_on), "mean to daz with and without cm": near,
                "moved cm": float(np.linalg.norm(with_ - without, axis=1).max()),
                "without vs daz off cm": float(np.linalg.norm(without - daz_off, axis=1).max())}
            checks[f"{pose}_{g}_not_farther"] = near[0] <= near[1] + MOST_FARTHER_CM
            if pose == "rest":
                checks[f"rest_{g}_moved"] = row["moved cm"] <= MOST_MOVED_CM
            if pose == "pose3":
                checks[f"pose3_{g}_inside"] = row["inside with"][0] <= MOST_INSIDE
                checks[f"pose3_{g}_negative"] = row["inside without"][0] == WITHOUT[g]

    # --- 4. the speed, as imported (subdivided as Daz showed it) and at base resolution
    _garments, turns = move(run)
    speed = info["speed"] = {"levels": {x.name: [m.levels for m in x.modifiers if m.type == "SUBSURF"]
                                        for x in bpy.data.objects if x.type == "MESH"}}
    speed.update({name: timed(all_frames, turn) for name, turn in turns.items()})
    for x in bpy.data.objects:
        for m in x.modifiers:
            if m.type == "SUBSURF":
                m.show_viewport = False
    speed["on in the viewport, base meshes"] = timed(all_frames, turns["on in the viewport"])
    checks["speed"] = speed["as imported"]["ratio"] <= SLOWER

    _ext.finish(args, checks, info, os.path.join(run, f"smooth-check-{bpy.app.version_string}.json"))


def play():
    """--play <file>: in a Blender with a window, the time ROUNDS plays of the animation take with everything drawn."""
    args = _ext.script_args()

    def once():
        bpy.ops.wm.redraw_timer(type="ANIM_PLAY", iterations=1)

    def measure():
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        window = bpy.context.window_manager.windows[0]
        area = max(window.screen.areas, key=lambda a: a.width * a.height)
        region = next(x for x in area.regions if x.type == "WINDOW")
        got = {}
        with bpy.context.temp_override(window=window, area=area, region=region):
            garments, turns = move(os.path.abspath(args["run"]), _ext.install())
            bpy.ops.view3d.view_all()
            for shading in ("SOLID", "MATERIAL"):
                area.spaces.active.shading.type = shading
                once()  # compiles the shaders
                got[shading] = {name: timed(once, turn) for name, turn in turns.items()}
                switch(garments, False)
        return got

    def later():
        try:
            out = {"blender": bpy.app.version_string, "seconds": measure()}
        except Exception:
            out = {"error": traceback.format_exc()}
        with open(args["play"], "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)
        bpy.ops.wm.quit_blender()

    bpy.context.preferences.view.show_splash = False  # of this throwaway profile
    bpy.app.timers.register(later, first_interval=3.0)


if "play" in _ext.script_args():
    play()
else:
    main()
