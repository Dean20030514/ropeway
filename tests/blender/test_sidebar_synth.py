# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 123 on generated data: what the sidebar, the menus and the import dialog show.

1. the main panel starts with Send to Daz, then one line says how the two programs stand; the switch for listening is
   there only while it is off;
2. what is seldom used is folded: a section Figure (control rig, engine export, limits), a panel Face Capture;
3. what an import says comes in two kinds: notes, which only say what it did, and warnings. The reply to Daz Studio has
   the warnings only (rule M18); the sidebar has a line with how many, which unfolds, and a button that closes it;
   notes, warnings and failures have an icon each;
4. File > Import touches the scene's world, camera and colors under the same rule as a one-click send;
5. Send to Daz is grey for what it cannot send, and says why;
6. the Object menu has Ropeway's entries only for a figure from Daz Studio.

Run: cargo xtask blender-run --version all tests/blender/test_sidebar_synth.py
No Daz content involved (crates/dbb-synth); the mailbox is a temporary folder.
"""

import importlib
import os
import sys
import tempfile
import types

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _layout import Layout, drawn  # noqa: E402
from dbb_format import package  # noqa: E402

DAZ = {"app": "DAZ Studio", "app_version": "6.26", "plugin_version": "0.5.0"}
SEND, OPTIONS = "export_scene.dbb_send_to_daz", "export_scene.dbb_to_daz"
FACE = {"import_anim.dbb_face_capture", "object.dbb_bake_arkit", "anim.dbb_face_live_start"}
# the ARKit names the cube figure has, where the real tables name Genesis 9's sliders (test_arkit_synth.py)
ARKIT = {"jawLeft": (("Smile", 1.0),), "jawOpen": (("Happy", 1.0),)}
FIGURE = {"export_scene.dbb_engine", "object.dbb_toggle_limits"}


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    importer.arkit.TABLES["Genesis9"] = ARKIT
    return importer


def write(tmp, name, made):
    folder = os.path.join(tmp, name)
    package.write_package(folder, *made)
    return os.path.join(folder, "manifest.json")


def imported(tmp, name, made):
    """The objects of a package by their ids, and its import's result."""
    r = module("importer").import_package(os.path.dirname(write(tmp, name, made)), bpy.context)
    return {rid: bpy.data.objects[o["object"]] for rid, o in r["objects"].items()}, r


def activate(obj):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    if obj is not None:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def panel(unfold=False):
    return drawn(module("daz").DBB_PT_link, bpy.context, unfold)


def connection(tmp, checks, info):
    root = os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    fresh()
    listen, mailbox = module("listen"), module("dbb_format.mailbox")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    listen.start(root)
    alone = panel()
    daz = mailbox.Listener(root, "daz", DAZ, importer=lambda _request: (True, "", []), pid=434343)
    daz.start()
    both = panel()
    daz.stop()
    old = mailbox.Listener(root, "daz", {**DAZ, "plugin_version": "0.4.0"}, importer=lambda _request: (True, "", []),
                           pid=434344)
    old.start()
    differ = panel()
    old.stop()
    prefs.listen_for_daz = False
    listen.stop()
    off = panel()
    prefs.listen_for_daz = True
    info["connection"] = {"alone": alone.drawn, "both": both.drawn, "off": off.drawn, "differ": differ.drawn}
    for name, layout, line in (("alone", alone, ("Daz Studio is not open or not listening", "UNLINKED")),
                               ("both", both, ("Connected to Daz Studio", "CHECKMARK"))):
        checks[f"{name}_send_first"] = layout.drawn[0][:2] == ("operator", SEND)
        labels = [(text, icon) for _what, _name, text, icon in layout.of("label")]
        checks[f"{name}_one_line"] = labels[0] == line and len(labels) == 1
        checks[f"{name}_no_switch"] = "listen_for_daz" not in layout.props
    checks["off_has_the_switch"] = off.props == ["listen_for_daz"] and off.drawn[0][:2] == ("operator", SEND) and \
        "Connected to Daz Studio" not in off.labels
    checks["other_version_says_what_to_do"] = any("run ropeway.exe" in t and "0.4.0" in t for t in differ.labels)
    ai = module("ai.panel")
    layout = drawn(ai.DBMCP_PT_panel, bpy.context)
    info["ai"] = layout.drawn
    checks["ai_panel_short"] = len(layout.drawn) <= 3 and not any("process" in t for t in layout.labels)


def folded(tmp, checks, info):
    fresh()
    daz = module("daz")
    made, _r = imported(tmp, "sliders", synth.cube_figure_package(sliders=True))
    activate(made["CubeFigure"])
    closed, opened = panel(), panel(unfold=True)
    info["figure_section"] = {"closed": closed.drawn, "opened": opened.drawn}
    checks["figure_section_closed"] = closed.panels.get("dbb_link_figure") == "closed" and \
        not FIGURE & set(closed.buttons)
    checks["figure_section_has_them"] = "export_scene.dbb_engine" in opened.buttons
    face = getattr(daz, "DBB_PT_face_capture", None)
    checks["face_panel_closed"] = face is not None and "DEFAULT_CLOSED" in face.bl_options and face.poll(bpy.context)
    if face is not None:
        layout = drawn(face, bpy.context)
        info["face"] = layout.drawn
        checks["face_panel_has_them"] = FACE <= set(layout.buttons)
    sliders = Layout()
    daz.DBB_PT_sliders.draw(types.SimpleNamespace(layout=sliders), bpy.context)
    checks["sliders_panel_without_them"] = not FACE & set(sliders.buttons) and sliders.drawn[0][1] == "dbb_slider_search"
    plain, _r = imported(tmp, "plain", synth.cube_figure_package())
    activate(plain["CubeFigure"])
    checks["no_face_panel_without_names"] = face is not None and not face.poll(bpy.context)
    activate(None)
    checks["no_figure_section_without_one"] = "dbb_link_figure" not in panel().panels


def two_kinds(tmp, checks, info):
    os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    fresh()
    link = module("link")
    # a figure whose ARKit names are not all there: worth knowing, nothing to act on
    ok, message, warnings = link.import_request(
        {"manifest": write(tmp, "names", synth.cube_figure_package(sliders=True)), "options": {}})
    info["names"] = [ok, message, warnings, link.last_warnings(), link.last_notes()]
    checks["notes_are_no_warnings"] = ok and link.last_warnings() == warnings and \
        ["cap_base.png" in w for w in warnings] == [True] and any("ARKit names" in n for n in link.last_notes())
    said = panel(unfold=True)
    checks["notes_have_their_icon"] = {icon for _w, _n, text, icon in said.of("label") if "ARKit names" in text} == {"INFO"}
    # a shirt without its figure: something is not as in Daz Studio
    ok, _message, warnings = link.import_request(
        {"manifest": write(tmp, "shirt", synth.person_shirt_alone_package()), "options": {}})
    info["shirt"] = [ok, warnings, link.last_notes()]
    checks["warnings_stay_warnings"] = ok and len(warnings) == 1 and link.last_warnings() == warnings and \
        link.last_notes() == []

    link.show_message("Imported it", ["A warning"], ["A note", "Another note"])
    closed, opened = panel(), panel(unfold=True)
    info["said"] = {"closed": closed.drawn, "opened": opened.drawn}
    checks["one_line_at_first"] = "1 warnings, 2 notes" in closed.labels and "A warning" not in closed.labels and \
        closed.panels.get("dbb_link_said") == "closed"
    icons = {text: icon for _what, _name, text, icon in opened.of("label")}
    checks["icons_differ"] = (icons.get("A warning"), icons.get("A note"), icons.get("Another note")) == \
        ("ERROR", "INFO", "INFO") and icons["1 warnings, 2 notes"] == "ERROR" and icons["Imported it"] == "CHECKMARK"
    many = [f"w{i}" for i in range(20)]
    link.show_message("Imported it", many, ["A note"])
    opened = panel(unfold=True)
    checks["long_lists_cut"] = "w11" in opened.labels and "w12" not in opened.labels and \
        "... and 9 more (in the system console)" in opened.labels
    link.show_message("It failed", failed=True)
    icons = {text: icon for _what, _name, text, icon in panel().of("label")}
    checks["failures_have_their_icon"] = icons.get("It failed") == "CANCEL" and "dbb_link_said" not in panel().panels
    checks["can_be_closed"] = "wm.dbb_dismiss" in panel().buttons and bpy.ops.wm.dbb_dismiss() == {"FINISHED"} and \
        "It failed" not in panel().labels and "wm.dbb_dismiss" not in panel().buttons and link.last_message() == ""


def dialog(tmp, checks, info):
    fresh()
    importer = module("importer")
    lit = write(tmp, "lit", synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package())))
    scene = bpy.context.scene

    def look():
        return [scene.world and scene.world.name, round(scene.view_settings.exposure, 4),
                scene.view_settings.view_transform, scene.camera and scene.camera.name]

    empty = look()
    checks["empty_scene"] = not importer.has_daz_content(scene)
    bpy.ops.import_scene.dbb_package(filepath=lit)
    first = look()
    scene.world = bpy.data.worlds.new("Mine")
    scene.view_settings.exposure = 1.25
    scene.view_settings.view_transform = "AgX"
    scene.camera = bpy.data.objects.new("My Camera", bpy.data.cameras.new("My Camera"))
    scene.collection.objects.link(scene.camera)
    mine = look()
    bpy.ops.import_scene.dbb_package(filepath=lit)
    second = look()
    bpy.ops.import_scene.dbb_package(filepath=lit, set_world=True)
    asked = look()
    bpy.ops.import_scene.dbb_package(filepath=lit, set_world=False)
    info["dialog_look"] = {"empty": empty, "first": first, "mine": mine, "second": second, "asked": asked}
    checks["first_import_sets_it"] = first[0] != empty[0] and first[1] != empty[1] and first[3] is not None and \
        first[2] == "Standard"
    checks["next_leaves_it"] = second == mine
    checks["unless_asked"] = asked[0] != "Mine" and asked[1:3] == first[1:3] and asked[3] == "My Camera"

    op = module("daz").DBB_OT_import_package
    values = {"update_figure": False, "update_materials": False, "set_world": True}
    shown = drawn(op, bpy.context, **values)
    info["dialog"] = shown.drawn
    checks["later_changes_folded"] = shown.panels.get("dbb_import_more") == "closed" and \
        not {"subdivision", "use_daz_limits", "collision"} & set(shown.props) and \
        {"apply_daz_pose", "animation", "set_camera", "set_world", "match_colors"} <= set(shown.props) and \
        {"subdivision", "use_daz_limits", "collision"} <= set(drawn(op, bpy.context, True, **values).props)


def cannot_go(tmp, checks, info):
    fresh()
    made, _r = imported(tmp, "figure", synth.cube_figure_package())
    link_to = bpy.context.scene.collection.objects.link
    others = {"LIGHT": bpy.data.objects.new("Lamp", bpy.data.lights.new("Lamp", "POINT")),
              "EMPTY": bpy.data.objects.new("Nothing", None),
              "ARMATURE": bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig")), "none": None}
    said = {}
    for name, obj in others.items():
        if obj is not None:
            link_to(obj)
        activate(obj)
        for idname, call in ((SEND, bpy.ops.export_scene.dbb_send_to_daz), (OPTIONS, bpy.ops.export_scene.dbb_to_daz)):
            try:
                call()
                said[f"{name} {idname}"] = [call.poll(), "no error"]
            except RuntimeError as e:
                said[f"{name} {idname}"] = [call.poll(), str(e)]
    info["cannot_go"] = said
    checks["grey_and_says_why"] = all(can is False and "select" in why.lower() and "poll()" in why
                                      for can, why in said.values())
    checks["names_what_is_active"] = "Lamp" in said[f"LIGHT {SEND}"][1]
    checks["no_options_for_them"] = OPTIONS not in panel().buttons
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    own = bpy.data.objects.new("Mine", bpy.data.meshes.new("Mine"))
    can = {}
    for name, obj in (("figure", made["CubeFigure"]), ("camera", camera), ("own", own)):
        if name != "figure":
            link_to(obj)
        activate(obj)
        can[name] = bpy.ops.export_scene.dbb_send_to_daz.poll()
    checks["what_can_go"] = can == {"figure": True, "camera": True, "own": True}

    daz = module("daz")
    menu = {}
    for name, obj in (("figure", made["CubeFigure"]), ("own", own), ("none", None)):
        activate(obj)
        layout = Layout()
        daz.menu_func_object(types.SimpleNamespace(layout=layout), bpy.context)
        menu[name] = len(layout.buttons)
    checks["object_menu"] = menu == {"figure": 3, "own": 0, "none": 0}
    texts = []
    for func in (daz.menu_func_import, daz.menu_func_export):
        layout = Layout()
        func(types.SimpleNamespace(layout=layout), bpy.context)
        texts += list(layout.buttons.values())
    info["menus"] = texts
    checks["menu_names"] = [t for t in texts if t.startswith(("From Daz Studio", "To Daz Studio"))] == [
        "From Daz Studio (Ropeway package)", "To Daz Studio: Shape and Pose", "To Daz Studio: Clothing or Prop",
        "To Daz Studio: Cameras"]


def main():
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-sidebar-") as tmp:
        for part in (connection, folded, two_kinds, dialog, cannot_go):
            try:
                part(tmp, checks, info)
            except Exception as e:
                checks[f"{part.__name__}_ran"] = False
                info[f"{part.__name__}_error"] = f"{type(e).__name__}: {e}"
        module("listen").stop()
    _ext.finish(_ext.script_args(), checks, info)


main()
