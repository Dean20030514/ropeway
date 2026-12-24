# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1 acceptance 3 and plan item 19.2, Blender side: listen on a test mailbox, import the cameras or
lights tests/daz/link_camera.dsa sends alone with the one-click Send to Blender, reply, and check what came in: the
package's cameras and lights and nothing else (which ones tests/daz/link_camera.dsa checks in the package); with
cameras the active one (else the first) the scene's camera at the render size Daz had, Daz's focal length and frame.

Started by `accept link-camera`, not on its own:
    cargo xtask blender-run --version all tests/blender/link_camera.py -- --mailbox <run>/mailbox --out <run>
Gives up early when <out>/stop exists (the Daz run ended).
"""

import glob
import importlib
import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)

WORK = os.path.join(_ext.ROOT, "work")
WAIT_S = 600.0


def main():
    args = _ext.script_args()
    root, out_root = os.path.abspath(args["mailbox"]), os.path.abspath(args["out"])
    if os.path.commonpath([root, WORK]) != WORK or os.path.commonpath([out_root, WORK]) != WORK:
        raise RuntimeError(f"--out and --mailbox must be under {WORK}")
    stop_file = os.path.join(out_root, "stop")
    checks, info = {}, {"blender": bpy.app.version_string}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    listen = importlib.import_module(_ext.MODULE + ".listen")
    mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
    os.environ[mb.ENV] = root  # link.mailbox_root()

    answers = _ext.record_imports()
    listen.start(root, ai=False)
    t0 = time.monotonic()
    try:
        while not answers and time.monotonic() - t0 < WAIT_S and not os.path.exists(stop_file):
            listen.tick()
            if not answers:
                time.sleep(0.2)
    finally:
        listen.stop()  # one request per Blender; the Daz test waits for the next Blender's presence
    info["waited_s"] = round(time.monotonic() - t0, 1)
    reply = answers[0] if answers else None
    info["reply"] = reply
    manifests = sorted(glob.glob(os.path.join(out_root, "quick-*", "*", "manifest.json")), key=os.path.getmtime)
    manifest = json.load(open(manifests[-1], encoding="utf-8")) if manifests else {}
    recs, light_recs = manifest.get("cameras") or [], manifest.get("lights") or []
    info["records"] = [{k: r[k] for k in ("name", "label", "focal_length", "frame_width", "render_size", "active")}
                       for r in recs]
    info["lights"] = [r["label"] for r in light_recs]
    said = " and ".join(([f"{len(recs)} cameras"] if recs else [])
                        + ([f"{len(light_recs)} lights"] if light_recs else []))
    checks["imported_and_replied"] = bool(recs or light_recs) and reply is not None and reply["ok"] \
        and f"imported {said}:" in reply["message"]
    cams = {o.get("dbb_camera"): o for o in bpy.data.objects if o.type == "CAMERA"}
    lights = sorted(o.get("dbb_light") for o in bpy.data.objects if o.type == "LIGHT")
    others = [o.name for o in bpy.data.objects if o.type not in ("CAMERA", "LIGHT")]
    info["others"] = others
    checks["package_contents_only"] = bool(recs or light_recs) and sorted(cams) == sorted(r["name"] for r in recs) \
        and lights == sorted(r["name"] for r in light_recs) and not others
    if checks["package_contents_only"] and recs:
        scene = bpy.context.scene
        rec = next((r for r in recs if r["active"]), recs[0])
        info["scene"] = {"camera": scene.camera.name if scene.camera else None,
                         "resolution": [scene.render.resolution_x, scene.render.resolution_y]}
        checks["scene_camera"] = scene.camera == cams[rec["name"]] and \
            [scene.render.resolution_x, scene.render.resolution_y] == rec["render_size"]
        cam = cams["dbb_link_cam"]
        checks["camera_values"] = abs(cam.data.lens - 85.0) < 1e-4 and cam.data.sensor_fit == "VERTICAL" and \
            abs(cam.data.sensor_height - 24.0) < 1e-4
    _ext.write_result(args["result"], {"ok": bool(checks) and all(checks.values()), "checks": checks, "info": info})


main()
