# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""One-click send, Blender's end, on the generated cube figure (spec/MAILBOX.md, blender/ropeway/link.py and listen.py).

Run: cargo xtask blender-run --version all tests/blender/test_link_synth.py
No Daz content and no Daz Studio: a fake Daz side writes and answers the mailbox messages. The mailbox is a temporary
folder, never the user's in their home folder (checked: cargo xtask blender-run sets ROPEWAY_MAILBOX). What Blender does
with a request is rule M18, how its Send to Daz waits rule M19.
Plan item 12.3: no mailbox preference (ROPEWAY_MAILBOX moves both sides), and the Export operator's send returns at once
(within 0.5 s) while a listening Daz has not answered; the timer function, called here as Blender's timer would (timers
do not run in background Blender), shows Daz's answer in the sidebar status and the last message once it comes, 3 s
later.
"""

import importlib
import os
import shutil
import sys
import tempfile
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

DAZ = {"app": "DAZ Studio", "app_version": "6.26.2026.30901", "plugin_version": "0.0.0-test"}


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    work = tempfile.mkdtemp(prefix="dbb-link-")
    root = os.path.join(work, "mailbox")
    try:
        manifest, objects = synth.cube_figure_package()
        d2b = os.path.join(work, "pkg")
        package.write_package(d2b, manifest, objects)
        b2d = os.path.join(work, "pkg-b2d")
        package.write_package(b2d, synth.blender_to_daz_manifest(), {})

        bpy.ops.wm.read_factory_settings(use_empty=True)
        _ext.install()
        link, listen = (importlib.import_module(f"{_ext.MODULE}.{n}") for n in ("link", "listen"))
        mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
        checks["background_does_not_listen"] = not listen.is_listening()
        # cargo xtask blender-run keeps every test away from the user's shared mailbox
        shared = mb.default_root({k: v for k, v in os.environ.items() if k not in mb.ENVS})
        info["shared_mailbox"] = shared
        info["default_mailbox"] = mb.default_root()
        checks["shared_mailbox_out_of_reach"] = shared.replace("\\", "/").endswith("/.ropeway/mailbox") \
            and os.path.normcase(mb.default_root()) != os.path.normcase(shared) \
            and os.path.normcase(link.mailbox_root()) != os.path.normcase(shared)

        # listening: presence written, removed on stop
        listen.start(root, ai=False)
        found = mb.listeners(root, "blender")
        checks["presence_written"] = len(found) == 1 and found[0]["pid"] == os.getpid()
        checks["timer_not_in_background"] = not bpy.app.timers.is_registered(listen._tick)
        answers = _ext.record_imports()
        listen.stop()
        listen.start(root, ai=False)  # again, for record_imports

        def answer():
            """What the listener answers now, None when nothing waits."""
            n = len(answers)
            return answers[-1] if listen.tick() and len(answers) > n else None

        # Daz asks for an import: Blender imports and replies
        req = mb.send_request(root, "blender", d2b, DAZ, {"apply_daz_pose": True})
        reply = answer()
        info["reply"] = reply
        cube = [o for o in bpy.data.objects if o.get("dbb_id") == "CubeFigure"]
        checks["imported"] = bool(cube)
        checks["reply_ok"] = reply is not None and reply["ok"] and reply["id"] == req["id"] and "imported" in reply["message"]
        checks["reply_file"] = mb.read_reply(root, req["id"]) is not None
        checks["inbox_empty"] = mb.pending(root, "blender") == [] and not os.listdir(mb.inbox_path(root, "blender"))
        checks["nothing_more"] = listen.tick() == 0

        # a package for the other direction and a broken request: replies with ok false, the listener goes on
        bad = mb.send_request(root, "blender", b2d, DAZ)
        r1 = answer()
        broken = os.path.join(mb.inbox_path(root, "blender"), "20261205T000000-daz-0bad.json")
        with open(broken, "w", encoding="ascii") as f:
            f.write('{"format": "%s", "format_version": "%s"}' % (mb.FORMAT, mb.VERSION))
        nothing = answer()  # the listener answers it itself
        r2 = mb.read_reply(root, "20261205T000000-daz-0bad")
        info["refusals"] = [r1 and r1["message"], r2 and mb.reply_text(r2)]
        checks["wrong_direction_refused"] = r1 is not None and not r1["ok"] and r1["id"] == bad["id"] \
            and "daz_to_blender" in r1["message"]
        checks["broken_request_refused"] = nothing is None and r2 is not None and not r2["ok"] \
            and mb.pending(root, "blender") == [] and not os.listdir(mb.inbox_path(root, "blender"))

        def settle(tick=lambda: None):
            """Looks at the last send every 0.1 s, as the buttons' timer does, until it is settled."""
            while (settled := link.poll_sent()) is None:
                tick()
                time.sleep(0.1)
            return settled

        # rule M19: Blender sends to Daz: nobody listens -> the request waits for Load from Blender
        state, text = link.send_to_daz(root, b2d)
        info["no_daz"] = [state, text]
        waiting = mb.pending(root, "daz")
        checks["no_daz_pending"] = state == "pending" and len(waiting) == 1 and "Load from Blender" in text

        # a Daz presence that never claims: still pending after the claim wait, the request stays
        daz = mb.Listener(root, "daz", DAZ, importer=lambda _request: (True, "Daz Studio loaded morph Bulge", []),
                          pid=424242)
        daz.start()
        t0 = time.monotonic()
        first = link.send_to_daz(root, b2d, claim_wait_s=0.5)
        state, text = settle()
        blocked_s = time.monotonic() - t0
        info["silent_daz"] = [state, text, round(blocked_s, 2)]
        checks["silent_daz_pending"] = state == "pending" and len(mb.pending(root, "daz")) == 2
        # the negative control of send_returns_at_once below: waiting for the send takes the claim wait, past 0.5 s
        checks["waiting_send_blocks"] = blocked_s >= 0.5 and first == ("waiting", link.WAITING_TEXT)

        # a Daz that claims and answers (the plugin's part, faked between two looks)
        for p in mb.pending(root, "daz"):
            os.remove(p)

        link.send_to_daz(root, b2d)
        state, text = settle(daz.tick)
        info["answering_daz"] = [state, text]
        checks["answering_daz_loaded"] = state == "loaded" and "loaded morph" in text and mb.pending(root, "daz") == []

        # the operator: export, then send (no Daz listening in this mailbox after the presence is removed)
        daz.stop()
        prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
        checks["no_mailbox_preference"] = "mailbox_dir" not in prefs.bl_rna.properties.keys()
        os.environ[mb.ENV] = root  # the only way to move the mailbox (link.mailbox_root())
        checks["mailbox_from_environment"] = os.path.normcase(link.mailbox_root()) == os.path.normcase(root)
        content = os.path.join(work, "content")
        os.makedirs(content)
        mesh = cube[0] if cube[0].type == "MESH" else next(o for o in cube if o.type == "MESH")
        kb = mesh.shape_key_add(name="Lift", from_mix=False)
        points = getattr(kb, "points", None) or kb.data
        points[8].co.z += 0.02
        bpy.context.view_layer.objects.active = mesh
        out = os.path.join(work, "to-daz")
        r = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=out, shape_key="Lift", export_pose=True,
                                            pose_name="Cube pose", send=True)
        paths = mb.pending(root, "daz")
        req = mb.read_message(paths[0], "Request") if paths else None
        info["operator"] = {"result": list(r), "request": req}
        checks["operator_sent"] = r == {"FINISHED"} and req is not None \
            and req["manifest"] == os.path.join(out, "manifest.json").replace("\\", "/")

        # plan item 12.3: with a Daz listening, the operator returns before Daz answers; Daz (faked in the loop below)
        # takes the request after 1 s and answers after 3 s, and only the timer function settles the send
        for p in mb.pending(root, "daz"):
            os.remove(p)
        answer_text = "Daz Studio loaded morph Lift and pose Cube pose"
        held = {"settled": False}

        def load(request):
            """Daz Studio takes 2 s over the package; Blender's timer goes on meanwhile."""
            held["id"] = request["id"]
            while time.monotonic() - t0 < 3.0:
                held["settled"] |= link._poll_tick() is None
                time.sleep(0.1)
            held["status"] = link.sent_status()
            return True, answer_text, []

        daz = mb.Listener(root, "daz", DAZ, importer=load, pid=434343)
        daz.start()
        t0 = time.monotonic()
        r = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=out, shape_key="Lift", export_pose=True,
                                            pose_name="Cube pose", send=True)
        returned_s = time.monotonic() - t0
        first = link.last_sent()
        waiting_status = link.sent_status()
        checks["send_returns_at_once"] = r == {"FINISHED"} and returned_s < 0.5 and first.get("state") == "waiting" \
            and waiting_status == (link.WAITING_TEXT, "TIME") and len(mb.pending(root, "daz")) == 1
        settled_s = None
        t0 = time.monotonic()
        while time.monotonic() - t0 < 10.0:
            if "id" not in held and time.monotonic() - t0 >= 1.0:
                daz.tick()
            if link._poll_tick() is None:  # the timer stops once the send is settled
                settled_s = time.monotonic() - t0
                break
            time.sleep(0.1)
        # taken by Daz and not answered yet: still waiting, the sidebar still says so
        checks["still_waiting_after_claim"] = held.get("id") == first["request"]["id"] and not held["settled"] \
            and held["status"] == waiting_status
        info["no_wait"] = {"returned_s": round(returned_s, 3), "waiting_status": waiting_status, "held": held,
                           "settled_s": settled_s and round(settled_s, 2), "status": link.sent_status(),
                           "last_message": link.last_message()}
        checks["answer_shown_when_daz_replies"] = settled_s is not None and 3.0 <= settled_s < 3.6 \
            and link.last_sent()["state"] == "loaded" and link.sent_status() == (answer_text, "CHECKMARK") \
            and link.last_message() == "Send to Daz: " + answer_text and not link._poll_tick()
        daz.stop()

        # plan item 108: what a send notes on the objects (what Daz has now) goes back when Daz could not load it
        notes = importlib.import_module(_ext.MODULE + ".sent")
        crate = bpy.data.objects.new("Crate", bpy.data.meshes.new("Crate"))
        crate.data.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
        bpy.context.scene.collection.objects.link(crate)
        seen = {}
        for ok, value in ((True, 0.2), (False, 0.4), (True, 0.6)):
            daz = mb.Listener(root, "daz", DAZ, importer=lambda _request, ok=ok: (ok, "answer", []), pid=444444)
            daz.start()
            before = notes.marks(bpy.data.objects)
            for obj, send in ((mesh, lambda: bpy.ops.export_scene.dbb_to_daz(
                    content_dir=content, package_dir=out, shape_key="Lift", export_pose=False, send=True)),
                              (crate, lambda: bpy.ops.export_scene.dbb_clothing_to_daz(kind="prop", package_dir=out,
                                                                                       send=True))):
                bpy.ops.object.select_all(action="DESELECT")
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                points[8].co.z += 0.01
                mesh.data.shape_keys.key_blocks["Lift"].value = value
                assert send() == {"FINISHED"}
                settle(daz.tick)
            daz.stop()
            seen.setdefault(ok, []).append((before, notes.marks(bpy.data.objects)))
        info["marks"] = {str(k): v for k, v in seen.items()}
        lift = lambda marks: next(k["value"] for k in marks[mesh.name][notes.KEYS] if k["key"] == "Lift")  # noqa: E731
        (_, first), (again, last) = seen[True]
        checks["loaded_is_noted"] = first["Crate"][notes.PROP] == "Crate" and lift(last) > lift(first)
        checks["failed_is_not"] = seen[False][0][0] == seen[False][0][1] == again == first
        crate.name = "Box"  # changed since: left alone
        notes.take_back(bpy.data.objects, {}, last)
        checks["changed_since_stays"] = crate[notes.PROP] == "Crate" and notes.KEYS not in mesh

        listen.stop()
        checks["presence_removed"] = mb.listeners(root, "blender") == [] and not listen.is_listening()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _ext.finish(args, checks, info)


main()
