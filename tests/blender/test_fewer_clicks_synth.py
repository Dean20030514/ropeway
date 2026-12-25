# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 80 on generated data, Blender's end:

1. only the first package from Daz Studio sets the scene's world, exposure, camera and render size (rule M18); a request
   that says so sets them again, and so does File > Import;
2. a package nobody took (rule M20) is offered in the sidebar and imported with its options by one click; not when it is
   older than a day, broken or gone; importing it by hand takes the offer away, importing another package does not; one
   that cannot be imported stays;
3. the sidebar has "Send with Options..." for figures and cameras, not for a mesh made in Blender (its button opens the
   dialog anyway), and "Add Rigify Control Rig" for a Genesis 9 figure without one;
4. Add Rigify Control Rig works from the figure's mesh and takes the animation along, unless told not to; a figure
   without keys keeps its pose and the scales of its bones (plan item 90), and one at rest leaves the controls alone;
   when it fails half-way nothing of it stays (plan item 88), and it can be tried again;
5. the content directory goes into the preferences only when the user chose another one in the dialog;
6. the AI Assistants panel starts closed;
7. a figure sent again (root plan item 83) is updated by the request that says so and by File > Import when it is
   ticked; when that would lose a sculpt on the Basis the sidebar offers Update Anyway, until there is another message
   (File > Import's too) or another file is opened; one that fails half-way says so; an import that brings more warnings
   than its operator reports says how many.

Run: cargo xtask blender-run --version all tests/blender/test_fewer_clicks_synth.py
No Daz content involved (crates/dbb-synth); the mailbox is a temporary folder.
"""

import importlib
import os
import shutil
import sys
import tempfile
import time
import types

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

DAZ = {"app": "DAZ Studio", "app_version": "6.26", "plugin_version": "0"}


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def write(tmp, name, made):
    folder = os.path.join(tmp, name)
    package.write_package(folder, *made)
    return os.path.join(folder, "manifest.json")


def activate(obj):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


class Layout:
    """Takes a panel's drawing: the texts it puts down and its buttons ({operator: text})."""

    def __init__(self, labels=None, buttons=None):
        self.labels = [] if labels is None else labels
        self.buttons = {} if buttons is None else buttons

    def label(self, text="", **_k):
        self.labels.append(text)

    label_multiline = label

    def operator(self, idname, text=None, **_k):
        self.buttons[idname] = text
        return types.SimpleNamespace()

    def row(self, **_k):
        return Layout(self.labels, self.buttons)

    column = box = row

    def __getattr__(self, _name):
        return lambda *_a, **_k: types.SimpleNamespace()


def panel():
    layout = Layout()
    module("daz").DBB_PT_link.draw(types.SimpleNamespace(layout=layout), bpy.context)
    return layout


def look():
    s = bpy.context.scene
    return [s.world and s.world.name, round(s.view_settings.exposure, 4), s.camera and s.camera.name,
            s.render.resolution_x, s.render.resolution_y]


def the_users_look():
    """What a user would set up after the first package."""
    s = bpy.context.scene
    s.world = bpy.data.worlds.new("Mine")
    s.view_settings.exposure = 1.25
    s.camera = bpy.data.objects.new("My Camera", bpy.data.cameras.new("My Camera"))
    s.collection.objects.link(s.camera)
    s.render.resolution_x, s.render.resolution_y = 640, 360
    return look()


def lit(**kwargs):
    return synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package(**kwargs)))


def first_package_only(tmp, checks, info):
    fresh()
    link = module("link")
    manifest = write(tmp, "lit", lit())
    before = look()
    ok1 = link.import_request({"manifest": manifest, "options": {}})[0]
    first = look()
    mine = the_users_look()
    ok2 = link.import_request({"manifest": manifest, "options": {}})[0]
    second = look()
    ok3 = link.import_request({"manifest": manifest, "options": {"set_world": True}})[0]
    third = look()
    ok4 = link.import_request({"manifest": manifest, "options": {"set_camera": True}})[0]
    fourth = look()
    info["look"] = {"before": before, "first": first, "mine": mine, "second": second, "world": third, "camera": fourth}
    checks["first_sets_the_look"] = ok1 and first[0] not in (None, before[0]) and first[1] != before[1] \
        and first[2] is not None and first[3:] != before[3:]
    checks["second_leaves_it"] = ok2 and second == mine
    checks["asked_for_world"] = ok3 and third[0] not in (None, "Mine") and third[1] == first[1] and third[2:] == mine[2:]
    checks["asked_for_camera"] = ok4 and fourth[2] not in (None, "My Camera") and fourth[3:] == first[3:]
    # File > Import does as its boxes say, as before
    mine = the_users_look()
    r = bpy.ops.import_scene.dbb_package(filepath=manifest)
    info["look"]["file_import"] = look()
    checks["file_import_as_before"] = r == {"FINISHED"} and look()[0] != mine[0] and look()[2] != mine[2]
    # a camera or a light from Daz Studio counts too, something else does not
    for name, made in (("dbb_camera", True), ("dbb_light", True), ("dbb_other", False)):
        fresh()
        scene = bpy.context.scene
        obj = bpy.data.objects.new("X", None)
        scene.collection.objects.link(obj)
        obj[name] = "X"
        checks[f"counts_{name}"] = module("importer").has_daz_content(scene) is made


def sent_not_taken(tmp, checks, info):
    root = os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    path = os.path.join(root, "unsent", "blender.json")

    def leave(manifest, options=None):
        """What Send to Blender leaves behind (daz/scripts/dbb_link.js keepUnsent)."""
        mb = module("dbb_format.mailbox")
        request = mb.send_request(root, "blender", manifest, DAZ, options)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.replace(mb.request_path(root, "blender", request["id"]), path)

    def offered():
        layout = panel()
        return "import_scene.dbb_sent_package" in layout.buttons, [t for t in layout.labels if "not imported yet" in t]

    fresh()
    manifest = write(tmp, "Vic 9", lit())
    checks["nothing_offered"] = offered() == (False, [])
    leave(manifest, {"set_world": True})
    shown = offered()
    info["offered"] = shown
    checks["offered"] = shown[0] and len(shown[1]) == 1 and shown[1][0].endswith("not imported yet: Vic 9") \
        and time.strftime("%H:") in shown[1][0]
    mine = the_users_look()
    r = bpy.ops.import_scene.dbb_sent_package()
    checks["one_click_imports"] = r == {"FINISHED"} and any(o.get("dbb_id") == "CubeFigure" for o in bpy.data.objects) \
        and look()[0] != mine[0]
    checks["offer_gone"] = offered() == (False, []) and not os.path.exists(path)

    # a day old, broken, or without its files: no button, and the operator says so
    leave(manifest)
    old = time.time() - 24.1 * 3600
    os.utime(path, (old, old))
    checks["not_after_a_day"] = not offered()[0]
    with open(path, "w", encoding="ascii") as f:
        f.write("{")
    checks["not_when_broken"] = not offered()[0]
    leave(os.path.join(tmp, "gone", "manifest.json"))
    checks["not_when_gone"] = not offered()[0]
    try:
        bpy.ops.import_scene.dbb_sent_package()
        info["gone"] = "no error"
    except RuntimeError as e:
        info["gone"] = str(e)
    checks["says_it_is_gone"] = "send it again" in info["gone"]

    # by hand: another package leaves the offer, this one takes it away
    fresh()
    other = write(tmp, "other", synth.person_package())
    leave(manifest)
    bpy.ops.import_scene.dbb_package(filepath=other)
    kept = offered()[0]
    bpy.ops.import_scene.dbb_package(filepath=manifest)
    checks["import_by_hand"] = kept and not offered()[0]

    # one that cannot be imported stays, so that it can be tried again
    fresh()
    broken = write(tmp, "broken", synth.cube_figure_package())
    shutil.rmtree(os.path.join(os.path.dirname(broken), "objects"))
    leave(broken)
    try:
        bpy.ops.import_scene.dbb_sent_package()
        info["broken"] = "no error"
    except RuntimeError as e:
        info["broken"] = str(e)
    checks["refused_one_stays"] = "could not import" in info["broken"] and offered()[0]
    if os.path.exists(path):
        os.remove(path)


def buttons(tmp, checks, info):
    importer = fresh()
    r = importer.import_package(os.path.dirname(write(tmp, "buttons", lit())), bpy.context)
    cube = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    own = bpy.data.objects.new("Mine", bpy.data.meshes.new("Mine"))
    bpy.context.scene.collection.objects.link(own)
    seen = {}
    for name, obj in (("figure", cube), ("camera", next(o for o in bpy.data.objects if o.type == "CAMERA")),
                      ("own", own)):
        activate(obj)
        seen[name] = panel().buttons
    info["buttons"] = seen
    checks["options_for_a_figure"] = seen["figure"].get("export_scene.dbb_to_daz") == "Send with Options..."
    checks["options_for_a_camera"] = seen["camera"].get("export_scene.dbb_cameras_to_daz") == "Send with Options..."
    checks["no_options_for_own_mesh"] = not {"export_scene.dbb_to_daz", "export_scene.dbb_cameras_to_daz"} & set(seen["own"])
    checks["no_rigify_for_a_cube"] = "object.dbb_add_rigify" not in seen["figure"]
    checks["ai_panel_closed"] = "DEFAULT_CLOSED" in module("ai.panel").DBMCP_PT_panel.bl_options


def sent_again(tmp, checks, info):
    """Root plan item 83: Daz's "Update the shape", by its request, by File > Import, and Update Anyway."""
    os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    importer = fresh()
    link, resend, sent, rollback = (module(n) for n in ("link", "resend", "sent", "rollback"))
    first = write(tmp, "first", synth.cube_figure_package())

    def grown(name, by):
        made = synth.cube_figure_package()
        for v in made[1]["CubeFigure"]["mesh"]["vertices"]:
            v[1] += by
        return write(tmp, name, made)

    r = importer.import_package(os.path.dirname(first), bpy.context)
    cube = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    objects = len(bpy.data.objects)

    def height():
        return max(v.co.z for v in cube.data.vertices)

    def anyway():
        return "import_scene.dbb_update_anyway" in panel().buttons, bpy.ops.import_scene.dbb_update_anyway.poll()

    was = height()
    ok, message, warnings = link.import_request({"manifest": grown("up5", 5.0), "options": {"update_figure": True}})
    info["sent_again"] = [ok, message, warnings]
    checks["request_updates"] = ok and message == f"Blender updated the shape of {cube.name}" and \
        abs(height() - was - 0.05) < 1e-6 and len(bpy.data.objects) == objects and anyway() == (False, False)
    ok, _message, _warnings = link.import_request({"manifest": grown("again", 5.0), "options": {}})
    checks["request_without_it_imports"] = ok and len(bpy.data.objects) > objects
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    r = importer.import_package(os.path.dirname(first), bpy.context)
    cube = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    r = bpy.ops.import_scene.dbb_package(filepath=grown("up7", 7.0), update_figure=True)
    checks["file_import_updates"] = r == {"FINISHED"} and abs(height() - was - 0.07) < 1e-6 and \
        len(bpy.data.objects) == objects

    # from an older version of Ropeway, and its package is gone
    def older():
        if sent.REST in cube.data:
            del cube.data[sent.REST]
        cube["dbb_package"] = os.path.join(tmp, "gone")

    older()
    ok, message, _warnings = link.import_request({"manifest": grown("up2", 2.0), "options": {"update_figure": True}})
    info["older"] = message
    checks["older_asks"] = not ok and "Update Anyway" in message and message.endswith("nothing was changed") and \
        abs(height() - was - 0.07) < 1e-6 and anyway() == (True, True)
    r = bpy.ops.import_scene.dbb_update_anyway()
    checks["anyway_updates"] = r == {"FINISHED"} and abs(height() - was - 0.02) < 1e-6 and anyway() == (False, False)
    older()
    try:
        bpy.ops.import_scene.dbb_package(filepath=grown("up3", 3.0), update_figure=True)
        info["older_file_import"] = "no error"
    except RuntimeError as e:
        info["older_file_import"] = str(e)
    checks["older_file_import_asks"] = "Update Anyway" in info["older_file_import"] and anyway() == (True, True)
    ok, _message, _warnings = link.import_request({"manifest": os.path.join(tmp, "none", "manifest.json"), "options": {}})
    checks["another_message_takes_it_away"] = not ok and anyway() == (False, False)

    # a failure half-way: the figure may be partly changed, and Blender says so
    real = resend._said
    resend._said = lambda *_: 1 / 0
    try:
        rollback.import_package(rollback.Snapshot(bpy.context), os.path.dirname(first), bpy.context, update_figure=True,
                                lose_sculpts=True)
    except rollback.Failed as e:
        info["half_way"] = [str(e), e.clean]
        checks["half_way_said"] = "may be partly changed" in str(e) and not e.clean
    finally:
        resend._said = real

    # what came in by hand is another message, and nothing is left of it in another file
    older()
    try:
        bpy.ops.import_scene.dbb_package(filepath=grown("up4", 4.0), update_figure=True)
    except RuntimeError:
        pass
    offered = anyway()
    r = bpy.ops.import_scene.dbb_package(filepath=first)
    info["file_import_message"] = link.last_message()
    checks["file_import_takes_it_away"] = offered == (True, True) and r == {"FINISHED"} and \
        anyway() == (False, False) and link.last_message().startswith("Imported ")
    link.show_message("Blender could not import it", ["A warning"], {"manifest": first, "options": {}})
    offered = anyway()
    path = os.path.join(tmp, "another.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    checks["another_file_takes_it_away"] = offered == (True, True) and anyway() == (False, False) and \
        link.last_message() == "" and link.last_warnings() == []

    said = []
    op = types.SimpleNamespace(report=lambda kind, text: said.append((*kind, text)))
    for count in (20, 23):
        module("daz")._say_import(op, True, f"{count}", [f"w{i}" for i in range(count)])
    info["reported_warnings"] = said[-3:]
    checks["left_out_warnings_counted"] = len(said) == 21 + 22 and said[20] == ("INFO", "20") and \
        said[-3:] == [("WARNING", "w19"), ("WARNING", "... and 3 more (in the system console)"), ("INFO", "23")]


def rigify_fails(tmp, checks, info):
    """Add Rigify Control Rig that fails once Rigify has made its rig, and once the Daz bones follow it, their limits
    are off and the shape sliders locked; then one that does not fail."""
    manifest, objects = synth.person_shape_package()
    objects["StickPerson"] = synth.add_rotation_limits(objects["StickPerson"], {"l_foot": {"x": [-30.0, 30.0]}})
    folder = os.path.dirname(write(tmp, "limited", (manifest, objects)))
    importer = fresh()
    addon_utils.enable("rigify", default_set=True)
    rr = module("rigify_rig")
    r = importer.import_package(folder, bpy.context)
    arm = bpy.data.objects[r["armatures"]["StickPerson"]]
    activate(bpy.data.objects[r["objects"]["StickPerson"]["object"]])

    def state():
        bpy.context.view_layer.update()
        active = bpy.context.view_layer.objects.active
        return {**{kind: sorted(b.name for b in getattr(bpy.data, kind)) for kind in (
                    "objects", "armatures", "meshes", "collections", "texts", "actions", "curves", "node_groups")},
                "constraints": [(pb.name, c.name, c.mute) for pb in arm.pose.bones for c in pb.constraints],
                "properties": sorted(arm.keys()), "active": (active.name, active.mode),
                "drivers": sorted(fc.data_path for fc in arm.animation_data.drivers),
                "selected": sorted(o.name for o in bpy.context.selected_objects)}

    before = state()
    for label, where, name in (("generated", rr, "generate"), ("attached", importer, "lock_shapes")):
        real, half = getattr(where, name), []

        def planted(*args, real=real, half=half):
            real(*args)
            half.append(state())
            raise rr.RigifyError("planted failure")

        setattr(where, name, planted)
        try:
            bpy.ops.object.dbb_add_rigify()
            said = "no error"
        except RuntimeError as e:
            said = str(e)
        finally:
            setattr(where, name, real)
        after = state()
        changed = {k for h in half for k in before if h[k] != before[k]}
        info[f"rigify_failed_{label}"] = [said, sorted(changed),
                                          {k: [before[k], after[k]] for k in before if before[k] != after[k]}]
        checks[f"rigify_failed_{label}_half_made"] = changed >= {"objects", "armatures", "active"} | (
            {"constraints", "properties", "drivers"} if label == "attached" else set())
        checks[f"rigify_failed_{label}_leaves_nothing"] = "planted failure" in said and "put back" not in said and \
            after == before
    checks["rigify_after_a_failure"] = bpy.ops.object.dbb_add_rigify() == {"FINISHED"} and \
        rr.control_rig(arm) is not None and importer.limits_state(arm) is False


def rigify(tmp, checks, info):
    package_dir = os.path.dirname(write(tmp, "person", synth.person_package()))
    for case in ("along", "left", "still", "posed", "unmatched"):
        importer = fresh()
        addon_utils.enable("rigify", default_set=True)
        rr = module("rigify_rig")
        r = importer.import_package(package_dir, bpy.context)
        arm = bpy.data.objects[r["armatures"]["StickPerson"]]
        body = bpy.data.objects[r["objects"]["StickPerson"]["object"]]
        bone = arm.pose.bones["l_upperarm"]
        if case in ("posed", "unmatched"):
            thigh = arm.pose.bones["l_thigh"]
            bone.rotation_euler[2], thigh.scale[1] = 0.6, 1.2
            bpy.context.view_layer.update()
        elif case != "still":
            bone.rotation_mode = "XYZ"
            for frame, angle in ((1, 0.0), (6, 0.6)):
                bone.rotation_euler = (0.0, 0.0, angle)
                bone.keyframe_insert("rotation_euler", frame=frame)
        wanted = {}
        for frame in (1, 6):
            bpy.context.scene.frame_set(frame)
            wanted[frame] = bone.matrix.copy()
        foot = arm.pose.bones["l_foot"].matrix.translation.copy()
        activate(body)
        offered = panel().buttons.get("object.dbb_add_rigify")
        real = rr.match_pose
        if case == "unmatched":
            def planted(context, daz_rig):
                raise rr.RigifyError("planted failure")
            rr.match_pose = planted
        try:
            done = bpy.ops.object.dbb_add_rigify(**({"take_animation": False} if case == "left" else {}))
        finally:
            rr.match_pose = real
        rig = rr.control_rig(arm)
        bpy.context.view_layer.update()
        foot_cm = (arm.pose.bones["l_foot"].matrix.translation - foot).length * 100.0
        at_fk = {pb[rr.SWITCH] for pb in rig.pose.bones if rr.SWITCH in pb}
        moved = {}
        for frame in (1, 6):
            bpy.context.scene.frame_set(frame)
            moved[frame] = (bone.matrix.translation - wanted[frame].translation).length + max(
                abs(a - b) for x, y in zip(bone.matrix, wanted[frame], strict=True) for a, b in zip(x, y, strict=True))
        keyed = bool(rig and rr.channelbag(rig) and rr.channelbag(rig).fcurves)
        info[f"rigify_{case}"] = {"moved": moved, "keyed": keyed, "still_animated": rr.has_animation(arm),
                                  "foot_cm": foot_cm, "at_fk": sorted(at_fk)}
        checks[f"{case}_from_the_mesh"] = offered == "Add Rigify Control Rig" and done == {"FINISHED"} and rig is not None
        for name, obj in (("mesh", body), ("rig", rig), ("armature", arm)):
            activate(obj)
            checks[f"{case}_not_twice_{name}"] = "object.dbb_add_rigify" not in panel().buttons
        if case == "along":
            checks["animation_taken_along"] = keyed and max(moved.values()) < 1e-3 and not rr.has_animation(arm)
        elif case == "left":  # the negative control: the rig holds the arm still
            checks["animation_left"] = not keyed and moved[6] > 0.1 and rr.has_animation(arm)
            activate(body)
            r = bpy.ops.object.dbb_rigify_transfer()
            checks["transfer_from_the_mesh"] = r == {"FINISHED"} and not rr.has_animation(arm)
        elif case == "still":
            checks["nothing_to_take"] = not keyed and at_fk == {0.0} and max(moved.values()) < 1e-5 and foot_cm < 1e-3
        elif case == "posed":
            checks["pose_kept"] = not keyed and at_fk == {1.0} and max(moved.values()) < 1e-4 and foot_cm < 1e-3
        else:  # the rig stays; the negative control: without the match the figure stands at rest
            checks["unmatched_rig_stays"] = rig is not None and moved[1] > 0.1 and foot_cm > 1.0


def preference(tmp, checks, info):
    fresh()
    daz = module("daz")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    offered, chosen = os.path.join(tmp, "A"), os.path.join(tmp, "B")
    kept = {}
    for name, start, end in (("offered", offered, offered), ("trailing", offered + os.sep, offered),
                             ("chosen", offered, chosen), ("first", "", chosen), ("script", None, chosen)):
        prefs.content_dir = ""
        me = types.SimpleNamespace(**({} if start is None else {"_offered": start}))
        daz._StartsFresh.keep_dir(me, bpy.context, end)
        kept[name] = prefs.content_dir
    info["kept"] = kept
    checks["preference_only_when_chosen"] = kept == {"offered": "", "trailing": "", "chosen": chosen, "first": chosen,
                                                     "script": ""}


def main():
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-clicks-") as tmp:
        os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
        for part in (first_package_only, sent_not_taken, buttons, sent_again, rigify, rigify_fails, preference):
            part(tmp, checks, info)
    _ext.finish(_ext.script_args(), checks, info)


main()
