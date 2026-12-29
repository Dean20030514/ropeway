# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 122 on generated data, Blender's end (ropeway/picture.py):

1. the first package into Blender's own new file hides its cube and its light, and its camera when the package has one:
   only what nobody touched, never deleted, said in the message, and one undo with the import brings them back; the
   second package hides nothing;
2. a request with `replace_scene` (the tick "Same picture" in Daz Studio): the cameras and lights that came before under
   the same names give way, with their names, collections and what points at them; a light that is not in this package
   any more is named; without it they are added, as before;
3. the sidebar offers Cycles while the scene has Daz Studio's lights and another engine; only the click changes it.

Run: cargo xtask blender-run --version all tests/blender/test_same_picture_synth.py
No Daz content involved (crates/dbb-synth); the mailbox is a temporary folder.
"""

import importlib
import json
import os
import shutil
import sys
import tempfile
import types

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def new_file():
    """What a user sees after File > New."""
    bpy.ops.wm.read_factory_settings()
    _ext.install()


def write(tmp, name, made):
    folder = os.path.join(tmp, name)
    package.write_package(folder, *made)
    return os.path.join(folder, "manifest.json")


def send(manifest, **options):
    return module("link").import_request({"manifest": manifest, "options": options})


def seen():
    """The new file's own objects that show: in the viewport and in a render."""
    return {n: [not bpy.data.objects[n].hide_get(), not bpy.data.objects[n].hide_render] for n in ("Cube", "Light", "Camera")}


OWN = {"Cube": [True, True], "Light": [True, True], "Camera": [True, True]}
GONE = [False, False]


def defaults(tmp, checks, info):
    lit = write(tmp, "lit", synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package())))
    dark = write(tmp, "dark", synth.cube_figure_package())
    new_file()
    checks["as_blender_has_it"] = seen() == OWN
    ok, message, _w = send(lit)
    info["message"] = message
    checks["hidden_not_deleted"] = ok and seen() == {n: GONE for n in OWN}
    checks["said"] = "Cube, Light, Camera" in message
    checks["said_in_chinese"] = "没动过的 Cube、Light、Camera" in module("language").chinese(message)
    checks["renders_through_daz"] = bpy.context.scene.camera is not None and bpy.context.scene.camera.get("dbb_camera") is not None

    new_file()
    ok, message, _w = send(dark)
    checks["its_camera_stays_without_another"] = ok and seen() == dict(OWN, Cube=GONE, Light=GONE) and "Cube, Light " in message

    # the second package finds a scene the user works in
    for o in (bpy.data.objects["Cube"], bpy.data.objects["Light"]):
        o.hide_set(False)
        o.hide_render = False
    ok, message, _w = send(dark)
    checks["second_hides_nothing"] = ok and seen() == OWN and "hidden" not in message

    # File > Import does the same
    new_file()
    bpy.ops.import_scene.dbb_package(filepath=lit)
    checks["file_import_too"] = seen() == {n: GONE for n in OWN} and "Cube, Light, Camera" in module("link").last_message()


def undone(tmp, checks):
    """One undo takes the import back and shows the new file's own again."""
    lit = write(tmp, "lit4", synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package())))
    new_file()
    bpy.context.preferences.edit.use_global_undo = True
    bpy.ops.ed.undo_push(message="before")
    ok, _message, _w = send(lit)
    bpy.ops.ed.undo_push(message="Import from Daz Studio")  # link.py does it where there is a window
    gone = seen() == {n: GONE for n in OWN}
    bpy.ops.ed.undo()
    checks["one_undo"] = ok and gone and seen() == OWN and not cams()


def touched(tmp, checks):
    """Each of these is the user's own by now."""
    lit = write(tmp, "lit2", synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package())))

    def moved(o):
        o.location.x += 0.5

    def keyed(o):
        o.keyframe_insert("location", frame=1)

    def named(o):
        o["note"] = 1

    def held(o):
        child = bpy.data.objects.new("Child", None)
        bpy.context.scene.collection.objects.link(child)
        child.parent = o

    def limited(o):
        o.constraints.new("LIMIT_LOCATION")

    def bevelled(o):
        o.modifiers.new("Bevel", "BEVEL")

    def shaped(o):
        o.data.vertices[0].co.x += 0.1

    def painted(o):
        nodes = o.data.materials[0].node_tree.nodes
        next(n for n in nodes if n.bl_idname == "ShaderNodeBsdfPrincipled").inputs["Base Color"].default_value = (1, 0, 0, 1)

    def brighter(o):
        o.data.energy = 50

    def longer(o):
        o.data.lens = 85

    for name, changes in {"Cube": (moved, keyed, named, held, limited, bevelled, shaped, painted), "Light": (moved, brighter),
                          "Camera": (moved, longer)}.items():
        for change in changes:
            new_file()
            change(bpy.data.objects[name])
            ok, _message, _w = send(lit)
            checks[f"{name.lower()}_{change.__name__}_stays"] = ok and seen() == {n: OWN[n] if n == name else GONE for n in OWN}


def lights():
    return sorted(o.name for o in bpy.context.scene.objects if "dbb_light" in o)


def cams():
    return sorted(o.name for o in bpy.context.scene.objects if "dbb_camera" in o)


def replaced(tmp, checks, info):
    made = synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package()))
    first = write(tmp, "first", made)
    new_file()
    send(first, replace_scene=True)
    before = [lights(), cams()]
    info["lights"], info["cameras"] = before
    kept = bpy.data.collections.new("My Lights")
    bpy.context.scene.collection.children.link(kept)
    lamp = bpy.data.objects[next(n for n in lights() if bpy.data.objects[n].type == "LIGHT" and not bpy.data.objects[n].parent)]
    name, key = lamp.name, lamp["dbb_light"]
    for c in list(lamp.users_collection):
        c.objects.unlink(lamp)
    kept.objects.link(lamp)
    lamp.data.energy = 1.0
    empty = bpy.data.objects.new("Aims", None)
    bpy.context.scene.collection.objects.link(empty)
    look = empty.constraints.new("TRACK_TO")
    look.target = lamp
    datas = len(bpy.data.lights), len(bpy.data.cameras)

    ok, message, warnings = send(first, replace_scene=True)
    info["again"], info["again_warnings"] = message, warnings
    now = bpy.data.objects[name]
    checks["same_names_once"] = ok and [lights(), cams()] == before
    checks["as_in_daz_again"] = now["dbb_light"] == key and now.data.energy != 1.0
    checks["in_the_users_collection"] = [c.name for c in now.users_collection] == ["My Lights"]
    checks["what_points_at_it_goes_on"] = look.target is now
    checks["nothing_left_over"] = (len(bpy.data.lights), len(bpy.data.cameras)) == datas
    checks["replacing_is_said"] = "sent before" in message and "以前发来的" in module("language").chinese(message)
    checks["camera_is_the_scenes"] = bpy.context.scene.camera.name in cams()

    # a light deleted in Daz Studio since: still here, and said
    manifest, objects, rest = made[0], made[1], made[2:]
    fewer = dict(json.loads(json.dumps(manifest)))
    gone = next(r for r in fewer["lights"] if r["name"] == key)
    fewer["lights"] = [r for r in fewer["lights"] if r is not gone]
    ok, _message, warnings = send(write(tmp, "fewer", (fewer, objects, *rest)), replace_scene=True)
    info["fewer_warnings"] = warnings
    checks["one_that_is_gone_is_named"] = ok and any("still shine" in w and name in w for w in warnings)

    # a light sent more often without the tick: one of them is enough afterwards
    send(first)
    ok, _message, _w = send(first, replace_scene=True)
    checks["copies_go_too"] = ok and [lights(), cams()] == before

    # without the tick everything is added, as before
    count = len(lights()), len(cams())
    ok, message, _w = send(first)
    checks["without_it_added"] = ok and len(lights()) > count[0] and len(cams()) > count[1] and "sent before" not in message


class Layout:
    """Takes a panel's drawing: its buttons ({operator: text})."""

    def __init__(self, buttons=None):
        self.buttons = {} if buttons is None else buttons

    def operator(self, idname, text=None, **_k):
        self.buttons[idname] = text
        return types.SimpleNamespace()

    def row(self, **_k):
        return Layout(self.buttons)

    column = box = row

    def __getattr__(self, _name):
        return lambda *_a, **_k: types.SimpleNamespace()


def offered():
    layout = Layout()
    module("daz").DBB_PT_link.draw(types.SimpleNamespace(layout=layout), bpy.context)
    return "scene.dbb_use_cycles" in layout.buttons


def engine(tmp, checks):
    lit = write(tmp, "lit3", synth.add_cube_lights(*synth.cube_figure_package()))
    dark = write(tmp, "dark3", synth.cube_figure_package())
    new_file()
    send(dark)
    checks["no_lights_no_offer"] = not offered()
    was = bpy.context.scene.render.engine
    send(lit)
    checks["offered"] = offered() and bpy.context.scene.render.engine == was != "CYCLES"
    checks["one_click"] = bpy.ops.scene.dbb_use_cycles() == {"FINISHED"} and bpy.context.scene.render.engine == "CYCLES" \
        and not offered()


def main():
    tmp = tempfile.mkdtemp(prefix="dbb_picture_")
    os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    checks, info = {}, {}
    try:
        defaults(tmp, checks, info)
        undone(tmp, checks)
        touched(tmp, checks)
        replaced(tmp, checks, info)
        engine(tmp, checks)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    _ext.finish(_ext.script_args(), checks, info)


main()
