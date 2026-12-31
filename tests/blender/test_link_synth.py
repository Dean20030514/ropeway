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
import json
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
        shared = mb.default_root({k: v for k, v in os.environ.items() if k != mb.ENV})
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

        def aside():
            """The ids of what waits for Load from Blender (rule M20)."""
            folder = os.path.join(root, "unsent", "daz")
            return sorted(n[:-5] for n in os.listdir(folder)) if os.path.isdir(folder) else []

        def last():
            sent = link.last_sent()
            return sent["request"]["id"], sent["state"]

        notes = importlib.import_module(_ext.MODULE + ".sent")
        crate = bpy.data.objects.new("Crate", bpy.data.meshes.new("Crate"))
        crate.data.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
        bpy.context.scene.collection.objects.link(crate)

        def noted(value):
            """An export has noted on the crate that Daz Studio has it: the marks before and after it."""
            before = notes.marks(bpy.data.objects)
            crate[notes.PROP] = value
            return before, notes.marks(bpy.data.objects)

        # rules M19 and M20: nobody listens -> out of the plugin's reach (it would take the package before the user has
        # opened a scene), for Load from Blender; a package with all it holds takes its place, another one does not
        state, text = link.send_to_daz(root, b2d, marks=noted("first"), parts={"pose"})
        info["no_daz"] = [state, text]
        first = last()[0]
        checks["no_daz_is_set_aside"] = state == "pending" and "Load from Blender" in text \
            and mb.pending(root, "daz") == [] and aside() == [first]
        checks["nothing_new_yet"] = link.poll_sent() is None and link._poll_tick() == link.SLOW_POLL_S
        other = os.path.join(work, "other")
        shutil.copytree(b2d, other)
        link.send_to_daz(root, other, parts={"morph"})
        morph = last()[0]
        checks["another_waits_beside_it"] = aside() == sorted((first, morph))
        third = os.path.join(work, "third")
        os.makedirs(os.path.join(work, "other-2", "photos"))  # a folder of the user's own in the way
        own, os.environ[mb.ENV] = os.environ[mb.ENV], root
        checks["its_folder_is_taken"] = [link.free_folder(f) for f in (b2d, other, third)] == [
            b2d + "-2", other + "-3", third]
        os.environ[mb.ENV] = own
        shutil.copytree(b2d, third)
        link.send_to_daz(root, third, marks=noted("third"), parts={"pose", "camera"})
        checks["all_of_it_sent_again_it_gives_way"] = aside() == sorted((morph, last()[0])) and crate[notes.PROP] == "third"

        # what a package has of props and cameras goes by their ids, not by names one of them may have given up since
        def held(name, owner):
            return link.parts({"assets": [{"type": "prop", "name": name, "path": "", "target_geometry_url": None,
                                           "target_label": name, "owner": owner}],
                               "cameras": [{"id": name, "name": name, "label": name, "owner": owner, "animated": False}]})
        checks["another_of_that_name_is_another"] = not held("Cube", "1") <= held("Cube", "2")
        checks["the_same_renamed_is_the_same"] = held("Cube", "1") == held("Table", "1")
        checks["one_from_daz_goes_by_its_name"] = held("Cam", None) == held("Cam", None) != held("Cam 2", None)

        # a .blend saved now does not say that Daz Studio has any of it: nobody waits for the answer when it is opened
        saved = os.path.join(work, "saved.blend")
        bpy.ops.wm.save_as_mainfile(filepath=saved, copy=True)
        with bpy.data.libraries.load(saved) as (_there, here):
            here.objects = ["Crate"]
        checks["saved_as_not_in_daz"] = notes.PROP not in here.objects[0] and crate[notes.PROP] == "third"
        bpy.data.objects.remove(here.objects[0])

        # what Load from Blender answers in the end is heard: this one worked
        def daz_loads(ok=True, during=lambda _request: None, pid=424242):
            """A Daz whose load() is the plugin's part, faked between two looks."""
            daz = mb.Listener(root, "daz", DAZ, pid=pid, importer=lambda request: (
                during(request), (ok, "Daz Studio loaded morph Bulge" if ok else "no figure matches X", []))[1])
            daz.start()
            return daz

        daz = daz_loads()
        os.replace(os.path.join(root, "unsent", "daz", last()[0] + ".json"), mb.request_path(root, "daz", last()[0]))
        daz.tick()
        checks["loaded_later_is_heard"] = (link.poll_sent() or [""])[0] == "loaded" and last()[1] == "loaded" \
            and link._poll_tick() == link.SLOW_POLL_S and crate[notes.PROP] == "third"
        os.utime(os.path.join(root, "unsent", "daz", morph + ".json"), (1.0, 1.0))  # nobody loaded it, for a day
        state, text = link.poll_sent()
        checks["nobody_loaded_it"] = state == "failed" and "send it again" in text and link._poll_tick() is None
        os.remove(os.path.join(root, "unsent", "daz", morph + ".json"))

        # a Daz that takes nothing (it is busy): told after the claim wait, and heard when it takes it after all
        t0 = time.monotonic()
        first = link.send_to_daz(root, b2d, claim_wait_s=0.5)
        state, text = settle()
        blocked_s = time.monotonic() - t0
        info["silent_daz"] = [state, text, round(blocked_s, 2)]
        checks["silent_daz_pending"] = state == "pending" and len(mb.pending(root, "daz")) == 1 and aside() == []
        # the negative control of send_returns_at_once below: waiting for the send takes the claim wait, past 0.5 s
        checks["waiting_send_blocks"] = blocked_s >= 0.5 and first == ("waiting", link.WAITING_TEXT)
        checks["told_once"] = link.poll_sent() is None
        state, text = settle(daz.tick)
        info["answering_daz"] = [state, text]
        checks["answering_daz_loaded"] = state == "loaded" and "loaded morph" in text and mb.pending(root, "daz") == []
        daz.stop()

        # one that takes it and is long about it: told, and its late failure is heard, once
        said, was = [], link.REPLY_WAIT_S
        link.REPLY_WAIT_S = 0.2

        def looks(_request):
            for _ in range(4):
                said.append(link.poll_sent())
                time.sleep(0.1)

        daz = daz_loads(False, looks)
        link.send_to_daz(root, b2d, marks=noted("late"))
        daz.tick()
        state, text = settle()
        link.REPLY_WAIT_S = was
        info["slow_daz"] = [said, state, text]
        checks["late_failure_is_heard"] = [s and s[0] for s in said].count("no_reply") == 1 and state == "failed" \
            and "matches X" in text and crate[notes.PROP] == "third" and link.poll_sent() is None

        # one whose scene has not got the figure keeps the package: still to be loaded, nothing goes back
        def keep(request):
            os.makedirs(os.path.join(root, "unsent", "daz"), exist_ok=True)
            shutil.copy(mb.request_path(root, "daz", request["id"]), os.path.join(root, "unsent", "daz"))

        daz.stop()
        daz = daz_loads(False, keep, 424243)
        link.send_to_daz(root, b2d, marks=noted("kept"), parts={"pose"})
        state, text = settle(daz.tick)
        checks["kept_by_daz_is_not_lost"] = state == "pending" and "matches X" in text and crate[notes.PROP] == "kept" \
            and aside() == [last()[0]] and link._poll_tick() == link.SLOW_POLL_S

        # Daz is closed with one waiting: that one is set aside too
        link.send_to_daz(root, b2d, marks=noted("closed"), parts={"pose"})
        checks["waits_in_the_inbox"] = len(mb.pending(root, "daz")) == 1 and aside() == []
        daz.stop()
        state, text = link.poll_sent()
        info["closed_daz"] = [state, text]
        checks["closed_daz_is_set_aside"] = state == "pending" and "closed" in text and aside() == [last()[0]] \
            and mb.pending(root, "daz") == []
        link.forget()  # another file is opened
        checks["another_file_waits_for_nothing"] = link._poll_tick() is None and link.sent_status() is None
        mb.forget_unsent(root, "daz", os.path.join(b2d, "manifest.json"))
        del crate[notes.PROP]

        # the operator: export, then send (no Daz listening in this mailbox after the presence is removed)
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
        req = link.last_sent().get("request")
        info["operator"] = {"result": list(r), "request": req}
        checks["operator_sent"] = r == {"FINISHED"} and req is not None and aside() == [req["id"]] \
            and req["manifest"] == os.path.join(out, "manifest.json").replace("\\", "/")

        # the next one into that folder, while the first waits (this one has not got its pose): beside it
        first_files = {n: open(os.path.join(out, n), "rb").read() for n in os.listdir(out)
                       if os.path.isfile(os.path.join(out, n))}
        r = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=out, shape_key="Lift", export_pose=False,
                                            send=True)
        both = [mb.read_message(os.path.join(root, "unsent", "daz", i + ".json"), "Request")["manifest"] for i in aside()]
        checks["the_first_stays_whole"] = r == {"FINISHED"} and sorted(os.path.dirname(m) for m in both) == [
            out.replace("\\", "/"), out.replace("\\", "/") + "-2"] and first_files == {
            n: open(os.path.join(out, n), "rb").read() for n in first_files}
        # one that is refused changes nothing
        try:
            bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=out, shape_key="None", send=True)
        except RuntimeError as e:
            info["refused"] = str(e)
        checks["refused_changes_nothing"] = "None" in info.get("refused", "") and len(aside()) == 2
        # a mailbox that cannot be written: said in one message, and nothing is noted as being in Daz
        os.environ[mb.ENV] = os.path.join(out, "manifest.json", "mailbox")
        before = notes.marks(bpy.data.objects)
        bpy.ops.object.select_all(action="DESELECT")
        crate.select_set(True)
        bpy.context.view_layer.objects.active = crate
        panel, said = importlib.import_module(_ext.MODULE + ".daz"), []
        say = panel._say
        panel._say = lambda op, level, text, *more: (said.append((level, text)), say(op, level, text, *more))
        r = bpy.ops.export_scene.dbb_clothing_to_daz(kind="prop", package_dir=os.path.join(work, "props"), send=True)
        panel._say = say
        bpy.context.view_layer.objects.active = mesh
        info["no_mailbox"] = said
        checks["no_mailbox_is_said"] = r == {"FINISHED"} and [s[0] for s in said] == ["WARNING"] \
            and "could not send it" in said[0][1] and notes.marks(bpy.data.objects) == before
        os.environ[mb.ENV] = root
        for m in both:
            mb.forget_unsent(root, "daz", m)
        link.forget()

        # root plan item 143: the figure was moved as a whole, and the next package takes the place of the one that says so
        arm = mesh.find_armature()

        def pose_again(**more):
            """Sends the pose with a bone turned a little: whether each package that waits for Daz moves the figure too."""
            bone = arm.pose.bones["lower"]
            bone.rotation_mode = "XYZ"
            bone.rotation_euler.x += 0.1
            bpy.ops.export_scene.dbb_to_daz(**{"content_dir": content, "package_dir": out, "shape_key": "",
                                               "export_pose": True, "pose_name": "Moved", "send": True, **more})
            out_ = []
            for i in aside():
                manifest = mb.read_message(os.path.join(root, "unsent", "daz", i + ".json"), "Request")["manifest"]
                with open(manifest, encoding="utf-8") as f:
                    out_ += [bool(a.get("in_world")) for a in json.load(f)["assets"] if a["type"] == "pose"]
            return out_
        arm.location.x += 1.0
        waits = info["moved_waits"] = [pose_again(), pose_again(), pose_again()]
        checks["the_newer_one_moves_it_too"] = waits == [[True], [True], [True]]
        daz = daz_loads()
        for i in aside():
            os.replace(os.path.join(root, "unsent", "daz", i + ".json"), mb.request_path(root, "daz", i))
        daz.tick()
        checks["loaded_it_is_not_said_again"] = settle()[0] == "loaded" and pose_again() == [] and \
            settle(daz.tick)[0] == "loaded"
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
            info["after_loaded"] = [a.get("in_world") for a in json.load(f)["assets"]]
        checks["loaded_it_is_not_said_again"] &= info["after_loaded"] == [None]
        daz.stop()
        link.forget()

        # plan item 12.3: with a Daz listening, the operator returns before Daz answers; Daz (faked in the loop below)
        # takes the request after 1 s and answers after 3 s, and only the timer function settles the send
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
        info["marks"] = str(seen)
        lift = lambda marks: marks[mesh.session_uid][notes.KEYS, "Lift"]["value"]  # noqa: E731
        (_, first), (again, last) = seen[True]
        checks["loaded_is_noted"] = first[crate.session_uid][notes.PROP] == "Crate" and lift(last) > lift(first)
        checks["failed_is_not"] = seen[False][0][0] == seen[False][0][1] == again == first
        # an object that has another name since is still the one it was noted on (root plan item 143)
        crate.name, mesh.name = "Box", "Body"
        notes.take_back(bpy.data.objects, {}, last)
        checks["found_under_another_name"] = notes.PROP not in crate and notes.KEYS not in mesh
        notes.take_back(bpy.data.objects, last, {})
        checks["and_noted_again"] = notes.marks(bpy.data.objects) == last
        crate[notes.PROP] = "Box"  # changed since: left alone
        notes.take_back(bpy.data.objects, {}, last)
        checks["changed_since_stays"] = crate[notes.PROP] == "Box" and notes.KEYS not in mesh

        listen.stop()
        checks["presence_removed"] = mb.listeners(root, "blender") == [] and not listen.is_listening()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _ext.finish(args, checks, info)


main()
