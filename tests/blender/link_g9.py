# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 7 acceptance, Blender side: listen on a test mailbox, import what tests/daz/link_g9.dsa sends, edit it
like plan item 4 (tests/blender/_g9_edit.py) and press Send to Daz; then wait for Daz Studio's reply.

Started by `accept link`, not on its own:
    cargo xtask blender-run --version all tests/blender/link_g9.py -- --mailbox <run>/mailbox --out <run>
Writes <out>/<tag>/ (tag = 52 or 53): content/ (a temporary Daz content directory, never mapped in Daz) and
expected.json for `accept daz-check link-g9`. Gives up early when <out>/stop exists (the Daz run ended).
Plan item 12.2: the content directory preference stays empty; the package Daz sends lists a missing folder and
content/ (tests/daz/link_g9.dsa), and Send to Daz saves into content/, the first that exists. Before the button the test
refuses a package that lists any folder outside work/ (it would be Daz's real libraries), and tests/blender/_ext.py
refuses any write outside work/ and the temp folder.
"""

import importlib
import json
import os
import shutil
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _g9_edit import halve_rotation, posed_bones, sculpt  # noqa: E402
from dbb_format import dson  # noqa: E402

WORK = os.path.join(_ext.ROOT, "work")
WAIT_S = 600.0
TOL_CM = 1e-4


def wait_for(fn, seconds, stop_file, tick=None):
    """fn() until it returns something, `seconds` pass or the stop file appears."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds and not os.path.exists(stop_file):
        if tick:
            tick()
        value = fn()
        if value:
            return value, time.monotonic() - t0
        time.sleep(0.2)
    return None, time.monotonic() - t0


def main():
    args = _ext.script_args()
    root, out_root = os.path.abspath(args["mailbox"]), os.path.abspath(args["out"])
    tag = "%d%d" % bpy.app.version[:2]
    out = os.path.join(out_root, tag)
    if os.path.commonpath([out, WORK]) != WORK or os.path.commonpath([root, WORK]) != WORK:
        raise RuntimeError(f"--out and --mailbox must be under {WORK}")
    stop_file = os.path.join(out_root, "stop")
    shutil.rmtree(out, ignore_errors=True)
    content = os.path.join(out, "content")
    os.makedirs(content)
    checks, info = {}, {"tag": tag, "blender": bpy.app.version_string}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    link, listen = (importlib.import_module(f"{_ext.MODULE}.{n}") for n in ("link", "listen"))
    mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    os.environ[mb.ENV] = root  # link.mailbox_root(): no mailbox preference since plan item 12.3
    prefs.content_dir = ""  # plan item 12.2: the package's content directories decide

    def result():
        listen.stop()
        _ext.write_result(args["result"], {"ok": bool(checks) and all(checks.values()), "checks": checks,
                                           "info": info})

    # 1. listen until Daz Studio's Send to Blender arrives, import it, reply
    answers = _ext.record_imports()
    listen.start(root, ai=False)
    info["pid"] = os.getpid()
    reply, waited = wait_for(lambda: answers and answers[0], WAIT_S, stop_file, tick=listen.tick)
    reply = reply or None
    info["waited_for_daz_s"] = round(waited, 1)
    info["reply_to_daz"] = reply
    checks["imported_and_replied"] = reply is not None and reply["ok"] and "imported" in reply["message"]
    if not checks["imported_and_replied"]:
        return result()
    listen.stop()  # this Blender handles one request; the Daz test waits for the next Blender's presence
    checks["presence_removed"] = all(p["pid"] != os.getpid() for p in mb.listeners(root, "blender", clean=False))
    mesh = next((o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id") == "Genesis9"), None)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("dbb_id") == "Genesis9"), None)
    checks["figure_imported"] = mesh is not None and arm is not None
    if not checks["figure_imported"]:
        return result()
    info["imported_from"] = mesh.get("dbb_package")
    # plan item 12.2: what Daz listed, all under work/ (else stop before anything is written), and where it will save
    listed = json.loads(mesh.get("dbb_content_dirs") or "null")
    info["content_dirs"] = listed
    target, source = importlib.import_module(_ext.MODULE + ".daz").content_target(prefs, mesh)
    info["content_target"] = [target, source]
    checks["content_dirs_only_under_work"] = bool(listed) and all(
        os.path.normcase(os.path.abspath(d)).startswith(os.path.normcase(WORK) + os.sep) for d in listed)
    checks["saves_into_first_existing"] = source == "package" \
        and os.path.normcase(os.path.abspath(target)) == os.path.normcase(content)
    if not (checks["content_dirs_only_under_work"] and checks["saves_into_first_existing"]):
        return result()

    # 2. the user's edits: a sculpted shape key (active) and a changed pose
    key_name = f"DBB Belly {tag}"
    kb, expected_deltas = sculpt(mesh, key_name)
    mesh.active_shape_key_index = list(mesh.data.shape_keys.key_blocks).index(kb)
    for name in ("head", "spine2"):
        halve_rotation(arm.pose.bones[name])
    hip = arm.pose.bones["hip"]
    hip.location = hip.location + Vector((0.02, 0.01, -0.015))  # metres, in the bone's rest frame
    expected_bones = posed_bones(arm)
    info["moved_vertices"] = len(expected_deltas)

    # 3. the one-click button: Send to Daz (content directory from the preferences, package folder from the import)
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = mesh
    mesh.select_set(True)
    # Without Daz's plugin the request is kept in unsent/daz ("pending", M20); with it, the button returns at once
    # ("waiting", plan item 12.3) and polling, as Blender's timer does, reads the plugin's reply ("loaded"): either way
    # link.last_sent() has the request
    kept = os.path.join(root, "unsent", "daz")

    def waits():
        return sorted(mb.pending(root, "daz")) + sorted(
            os.path.join(kept, n) for n in (os.listdir(kept) if os.path.isdir(kept) else ()) if n.endswith(".json"))

    before = set(waits())
    t0 = time.monotonic()
    r = bpy.ops.export_scene.dbb_send_to_daz()
    info["send_s"] = round(time.monotonic() - t0, 2)
    info["state_on_return"] = link.last_sent().get("state")
    while link.last_sent().get("state") == "waiting" and time.monotonic() - t0 < 120.0:
        link.poll_sent()
        time.sleep(0.1)
    info["answer_s"] = round(time.monotonic() - t0, 2)
    last = link.last_sent()
    request = last.get("request")
    info["request"] = request
    info["send_state"] = last.get("state")
    info["send_text"] = last.get("text")
    waiting = [os.path.normpath(p) for p in waits() if p not in before]
    checks["sent_to_daz"] = r == {"FINISHED"} and request is not None \
        and request["sender"]["app_version"] == bpy.app.version_string \
        and (waiting == [os.path.normpath(os.path.join(kept, request["id"] + ".json"))] if last.get("state") == "pending"
             else last.get("state") == "loaded" and waiting == [])
    if not checks["sent_to_daz"]:
        return result()
    manifest_path = request["manifest"]
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    morph_asset = next(a for a in manifest["assets"] if a["type"] == "morph")
    pose_asset = next(a for a in manifest["assets"] if a["type"] == "pose")
    in_content = os.path.normcase(os.path.abspath(content)) + os.sep
    checks["assets_saved_into_package_content_dir"] = all(
        os.path.normcase(os.path.abspath(a["path"])).startswith(in_content) for a in (morph_asset, pose_asset))
    checks["package_next_to_import"] = os.path.normcase(os.path.dirname(os.path.dirname(manifest_path))) \
        == os.path.normcase(os.path.abspath(info["imported_from"]))
    lib = dson.read_dson(morph_asset["path"])["modifier_library"][0]
    written = {d[0]: d[1:] for d in lib["morph"]["deltas"]["values"]}
    worst = max(max(abs(a - b) for a, b in zip(written.get(i, (0, 0, 0)), expected_deltas.get(i, (0, 0, 0))))
                for i in set(written) | set(expected_deltas))
    info["dsf_delta_error_cm"] = worst
    checks["dsf_deltas"] = worst < TOL_CM and set(written) == set(expected_deltas)

    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    expected = {
        "tag": tag, "blender": bpy.app.version_string, "request_id": request["id"],
        "manifest": manifest_path, "content": content.replace("\\", "/"), "content_from": source,
        "morph": {"name": morph_asset["name"], "label": key_name, "group": exporter.DEFAULT_GROUP,
                  "value": round(kb.value, 6), "vertex_count": int(mesh["dbb_vertex_count"]),
                  "deltas": {str(i): list(d) for i, d in sorted(expected_deltas.items())}},
        "pose": {"name": pose_asset["name"], "path": pose_asset["path"], "bones": expected_bones},
        "send_state": last.get("state"), "daz_reply": last.get("reply"),  # the plugin's reply: its file is gone
    }
    with open(os.path.join(out, "expected.json.tmp"), "w", encoding="ascii") as f:
        json.dump(expected, f)
    os.replace(os.path.join(out, "expected.json.tmp"), os.path.join(out, "expected.json"))  # Daz may poll for it

    # 4. Daz Studio's answer: already read when its plugin loaded the package during the send; else once the Daz
    # test's Load from Blender took it (the Daz test keeps the reply file)
    if last.get("reply") is not None:
        daz_reply, waited = last["reply"], 0.0
    else:
        daz_reply, waited = wait_for(lambda: mb.read_reply(root, request["id"], remove=False), WAIT_S, stop_file)
    info["daz_reply"] = daz_reply
    info["waited_for_load_s"] = round(waited, 1)
    checks["daz_loaded"] = daz_reply is not None and daz_reply["ok"] and key_name in mb.reply_text(daz_reply)
    return result()


main()
