# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1 acceptance 3, Blender side: listen on a test mailbox, import the cameras tests/daz/link_camera.dsa
sends alone with the one-click Send to Blender, reply, and check what came in: the package's cameras and nothing else
(one camera from Blender 5.2's round, two from 5.3's, which tests/daz/link_camera.dsa checks in the package), the
active one (else the first) the scene's camera at the render size Daz had, Daz's focal length and frame.

Started by tests/link_camera.py, not on its own:
    python -I tools/blender_run.py --version all tests/blender/link_camera.py -- --mailbox <run>/mailbox --out <run>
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
    link = importlib.import_module(_ext.MODULE + ".link")
    mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
    os.environ[mb.ENV] = root  # link.mailbox_root()

    link.start(root)
    reply, t0 = None, time.monotonic()
    try:
        while reply is None and time.monotonic() - t0 < WAIT_S and not os.path.exists(stop_file):
            link.refresh_presence()
            reply = link.handle_next()
            if reply is None:
                time.sleep(0.2)
    finally:
        link.stop()  # one request per Blender; the Daz test waits for the next Blender's presence
    info["waited_s"] = round(time.monotonic() - t0, 1)
    info["reply"] = reply
    manifests = sorted(glob.glob(os.path.join(out_root, "quick-*", "*", "manifest.json")), key=os.path.getmtime)
    recs = json.load(open(manifests[-1], encoding="utf-8"))["cameras"] if manifests else []
    info["records"] = [{k: r[k] for k in ("name", "label", "focal_length", "frame_width", "render_size", "active")}
                       for r in recs]
    checks["imported_and_replied"] = bool(recs) and reply is not None and reply["ok"] \
        and f"imported {len(recs)} cameras" in reply["message"]
    cams = {o.get("dbb_camera"): o for o in bpy.data.objects if o.type == "CAMERA"}
    others = [o.name for o in bpy.data.objects if o.type != "CAMERA"]
    info["others"] = others
    checks["package_cameras_only"] = bool(recs) and sorted(cams) == sorted(r["name"] for r in recs) and not others
    if checks["package_cameras_only"]:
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
