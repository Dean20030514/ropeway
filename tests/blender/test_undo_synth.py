# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 155 on generated data: an undo in Blender takes back what was changed in Blender, not what Daz Studio
has. Each time something is sent, something else is changed, and an undo goes back to before the send:

- a prop and a camera made here keep their id, so the next send takes the place of the first one in Daz Studio, and in
  the content library there is one file;
- a figure moved as a whole, a changed shape slider and a sculpt that is not the active key: the next send takes them back
  to what Blender shows now; a redo puts that right again;
- clothing goes again without a question;
- what Daz Studio did not get is not noted either after an undo, what it sent itself is;
- what Daz Studio sent, undone here and sent again from there, comes in again (a sculpt's value, a shape): it is no change
  of the user's, but what they set after the undo is;
- a copy is one of its own, and another file starts anew.

Run: cargo xtask blender-run --version all tests/blender/test_undo_synth.py
No Daz content involved (crates/dbb-synth); the library is a temporary folder.
"""

import importlib
import os
import sys
import tempfile
import traceback

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import dson, package  # noqa: E402

FIGURE = "name://@selection:?translation/x/value"


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def step(name):
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message=name)


class Scene:
    """A fresh Blender with the package `made` in it. Undo replaces the objects: they are looked up by name each time."""

    def __init__(self, tmp, name, made, figure):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.tmp, self.name, self.runs = tmp, name, 0
        self.lib = os.path.join(tmp, name + " library")
        os.makedirs(self.lib)
        r = self.take(made)
        self.mesh_name, self.arm_name = r["objects"][figure]["object"], r["armatures"][figure]
        self.other = bpy.data.objects.new("Something else", None)
        bpy.context.scene.collection.objects.link(self.other)

    mesh = property(lambda s: bpy.data.objects[s.mesh_name])
    arm = property(lambda s: bpy.data.objects[s.arm_name])

    def folder(self):
        self.runs += 1
        return os.path.join(self.tmp, f"{self.name} {self.runs}")

    def take(self, made, **options):
        folder = self.folder()
        package.write_package(folder, *made)
        return self.importer.import_package(folder, bpy.context, set_camera=False, **options)

    def send(self, **options):
        """What the figure's package has: {type: [assets]}"""
        out = {}
        for a in module("exporter").export_to_daz(bpy.context, self.mesh, self.lib, self.folder(), **options)["assets"]:
            out.setdefault(a["type"], []).append(a)
        return out

    def undone_after(self, send):
        """What `send()` gives, called again after something else was changed and an undo went to before the first time."""
        first = send()
        bpy.data.objects["Something else"].location.x += 1.0
        step("something else")
        bpy.ops.ed.undo()
        return first, send()


def moved(assets):
    """Where the pose preset puts the figure (Daz's X Translate, cm), None when it leaves it where it is."""
    anims = dson.read_dson(assets["pose"][0]["path"])["scene"]["animations"]
    return next((a["keys"][0][1] for a in anims if a["url"] == FIGURE), None)


def things(tmp, checks, info):
    s = Scene(tmp, "things", synth.cube_figure_package(), "CubeFigure")
    crate = _props.block("Crate", (0.1, 0.1, 0.1), (), (0,) * 6)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    bpy.context.scene.collection.objects.link(cam)
    step("made")

    def prop():
        r = module("props").export_props(bpy.context, [bpy.data.objects["Crate"]], s.lib, s.folder(), save_asset=True)
        return r["assets"][0]["owner"], os.path.basename(r["assets"][0]["saved_path"]), r["warnings"]

    first, again = s.undone_after(prop)
    info["prop"] = first, again
    checks["a_prop_is_the_same_one"] = first == again and first[1] == "Crate.duf"
    checks["and_was_sent_before"] = module("props").sent_before([bpy.data.objects["Crate"]]) != []

    def camera():
        r = module("exporter").export_to_daz(bpy.context, s.mesh, s.lib, s.folder(), cameras=[bpy.data.objects["Cam"]])
        return package.read_package(r["package"], strict=True).manifest["cameras"][0].get("owner"), \
            [c["owner"] for c in r["cameras"]]

    first, again = s.undone_after(camera)
    info["camera"] = first, again
    checks["a_camera_is_the_same_one"] = first == again and first[0] and first[1] == [first[0]]

    # several steps at once, deleted and brought back, and in edit mode
    was = prop()
    for i in range(4):
        bpy.data.objects["Something else"].location.x += 1.0
        step(f"something else {i}")
    at_x = bpy.data.objects["Something else"].location.x
    bpy.ops.ed.undo_history(item=0)
    checks["several_steps_at_once"] = bpy.data.objects["Something else"].location.x < at_x - 3.5 and prop() == was
    bpy.data.objects.remove(bpy.data.objects["Crate"])
    step("deleted")
    bpy.ops.ed.undo()
    checks["deleted_and_back"] = prop() == was
    crate = bpy.data.objects["Crate"]
    crate.data.vertices[0].co.z -= 0.01
    step("dented")
    prop()
    bpy.context.view_layer.objects.active = crate
    bpy.ops.object.mode_set(mode="EDIT")
    step("in edit mode")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.translate(value=(0.0, 0.0, 0.01))
    step("moved in edit mode")
    bpy.ops.ed.undo()
    checks["in_edit_mode"] = bpy.context.mode == "EDIT_MESH" and prop() == was
    bpy.ops.ed.undo()
    bpy.ops.ed.undo()
    checks["out_of_edit_mode"] = bpy.context.mode == "OBJECT" and prop() == was

    # a copy made since is one of its own, also after an undo
    crate = bpy.data.objects["Crate"]
    copy = crate.copy()
    bpy.context.scene.collection.objects.link(copy)
    name = copy.name
    step("copied")
    bpy.data.objects["Something else"].location.x += 1.0
    step("something else")
    bpy.ops.ed.undo()
    sent = module("sent")
    checks["a_copy_is_another"] = sent.is_copy(bpy.data.objects[name]) and \
        sent.owner(bpy.data.objects[name]) != sent.owner(bpy.data.objects["Crate"])

    # another file: what this one's objects were sent as is no matter there
    checks["known_until_then"] = bool(sent._known)
    path = os.path.join(tmp, "things.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    checks["another_file_starts_anew"] = not sent._known


def figure(tmp, checks, info):
    s = Scene(tmp, "figure", synth.cube_figure_package(), "CubeFigure")
    sent, importer = module("sent"), s.importer
    step("came in")
    s.arm.location.x += 2.0
    step("moved")
    there = moved(s.send())
    checks["moved_goes_along"] = there is not None and moved(s.send()) is None
    bpy.ops.ed.undo()  # back where it was: Daz Studio has it two metres away
    back = moved(s.send())
    info["place"] = there, back
    checks["back_goes_along"] = back is not None and abs(there - back - 200.0) < 1e-2 and moved(s.send()) is None
    bpy.ops.ed.redo()
    checks["and_away_again_after_a_redo"] = (moved(s.send()) or 0.0) == there and moved(s.send()) is None

    # Daz Studio did not get it: nothing is noted, neither now nor after an undo
    bpy.ops.ed.undo()
    s.send()
    before = sent.marks(bpy.data.objects)
    s.arm.location.y += 1.0
    s.send()
    sent.take_back(bpy.data.objects, before, sent.marks(bpy.data.objects))
    step("moved, and not sent")
    s.other = bpy.data.objects["Something else"]
    s.other.location.x += 1.0
    step("something else")
    bpy.ops.ed.undo()
    checks["what_daz_did_not_get_goes"] = moved(s.send()) is not None

    # what Daz Studio sent is where it has it, also when that import is undone
    s.arm.location.x += 1.0
    step("before Daz sends")
    s.send()
    s.take(synth.pose_update_package(*synth.cube_posed_package(9)))
    step("Import from Daz Studio")
    checks["in_agreement"] = moved(s.send()) is None
    at = s.arm.matrix_world.translation.copy()
    bpy.ops.ed.undo()
    away = (s.arm.matrix_world.translation - at).length
    info["undone_import_m"] = away
    checks["an_undone_import_too"] = away > 0.5 and importer.moved_in_blender(bpy.context, s.arm) and \
        moved(s.send()) is not None


def sculpt(tmp, checks, info):
    s = Scene(tmp, "sculpt", synth.cube_figure_package(), "CubeFigure")
    exporter, sent = module("exporter"), module("sent")
    for name in ("One", "Two"):
        key = s.mesh.shape_key_add(name=name, from_mix=False)
        key.points[8].co.z += 0.02
    s.send(shape_keys=["One", "Two"])
    step("sent")
    checks["both_are_there"] = exporter.unsent_keys(s.mesh) == []
    s.mesh.data.shape_keys.key_blocks["One"].points[8].co.z += 0.03
    step("changed")
    s.send(shape_keys=["One"])
    checks["the_change_too"] = exporter.unsent_keys(s.mesh) == []
    bpy.ops.ed.undo()
    info["sculpt"] = exporter.unsent_keys(s.mesh), sorted(sent.sculpts(s.mesh))
    checks["the_undone_sculpt_goes_again"] = exporter.unsent_keys(s.mesh) == ["One"]
    bpy.ops.ed.redo()
    checks["not_after_a_redo"] = exporter.unsent_keys(s.mesh) == []

    # from Daz Studio, with "One" at another value there
    def from_daz(value):
        manifest, objects = synth.pose_update_package(*synth.cube_posed_package(9))
        objects["CubeFigure"]["sculpts"] = [{"name": "One", "value": value}]
        r = s.take((manifest, objects))
        step("Import from Daz Studio")
        return round(s.mesh.data.shape_keys.key_blocks["One"].value, 4), [n for n in r["notes"] if "One" in n]

    start = round(s.mesh.data.shape_keys.key_blocks["One"].value, 4)
    first = from_daz(0.25)
    bpy.ops.ed.undo()
    between = round(s.mesh.data.shape_keys.key_blocks["One"].value, 4)
    again = from_daz(0.25)
    bpy.ops.ed.undo()
    s.other = bpy.data.objects["Something else"]
    s.other.location.x += 1.0
    step("something else")
    bpy.ops.ed.undo()  # Blender may not read the figure again for this one
    bpy.data.objects["Something else"].location.x += 2.0
    step("something else")
    after_two = from_daz(0.25)
    bpy.ops.ed.undo()  # to a step in which the note was put back already
    third = from_daz(0.25)
    bpy.ops.ed.undo()
    bpy.ops.ed.redo()
    redone = from_daz(0.5)
    bpy.ops.ed.undo()
    bpy.ops.ed.undo()
    s.mesh.data.shape_keys.key_blocks["One"].value = 0.75
    step("dialled")
    mine = from_daz(0.25)
    info["sculpt_from_daz"] = start, first, between, again, after_two, third, redone, mine
    checks["undone_and_sent_again_by_daz"] = start == between != 0.25 and first == again == after_two == third == (0.25, [])
    checks["and_what_comes_after_a_redo"] = redone == (0.5, [])
    checks["dialled_after_the_undo_stays"] = mine[0] == 0.75 and len(mine[1]) == 1


def shape(tmp, checks, info):
    s = Scene(tmp, "shape", synth.shape_figure_package(), "ShapeFigure")
    prop = next(str(x["prop"]) for x in s.arm["dbb_sliders"] if x["id"] == synth.TALL)
    start = float(s.arm[prop])
    step("came in")

    def goes():
        return "shape" in s.send()

    checks["no_shape_goes_at_first"] = not goes()
    s.arm[prop] = start + 0.5
    s.arm.update_tag()
    step("taller")
    checks["a_changed_shape_goes"] = goes() and not goes()
    bpy.ops.ed.undo()
    known = module("sent").daz_shape(s.arm)[synth.TALL]
    info["shape"] = start, float(s.arm[prop]), known
    checks["the_shape_before_goes"] = abs(float(s.arm[prop]) - start) < 1e-6 and abs(known - start - 0.5) < 1e-6 and \
        goes() and not goes()
    bpy.ops.ed.redo()
    checks["and_the_other_after_a_redo"] = abs(float(s.arm[prop]) - start - 0.5) < 1e-6 and goes() and not goes()


def shape_from_daz(tmp, checks, info):
    s = Scene(tmp, "shape from Daz", synth.person_shape_package(None), "StickPerson")
    cid = str(next(iter(synth.PERSON_SHAPE_OWN)))
    prop = next(str(x["prop"]) for x in s.arm["dbb_sliders"] if str(x["id"]) == cid)
    step("came in")

    def from_daz():
        s.take(synth.person_shape_package({cid: 0.5}), update_figure=True)
        step("Update from Daz Studio")
        bones = max((b.head_local - heads[b.name]).length * 100.0 for b in s.arm.data.bones)
        return round(float(s.arm[prop]), 4), round(bones, 3)

    heads = {b.name: b.head_local.copy() for b in s.arm.data.bones}
    start = round(float(s.arm[prop]), 4)
    first = from_daz()
    bpy.ops.ed.undo()
    between = round(float(s.arm[prop]), 4)
    again = from_daz()
    bpy.ops.ed.undo()
    s.arm[prop] = 0.75
    s.arm.update_tag()
    step("dialled")
    mine, applied = from_daz()[0], module("sent").DAZ_SHAPE in s.arm
    info["shape_from_daz"] = start, first, between, again, mine, applied
    checks["dialled_after_the_undo_stays_a_dial"] = mine == 0.75 and not applied
    checks["an_undone_shape_sent_again_by_daz"] = start == between != 0.5 and first == again and first[0] == 0.5 and first[1] > 0.1


def clothes(tmp, checks, info):
    s = Scene(tmp, "clothes", synth.cube_figure_package(), "CubeFigure")
    s.arm.data.pose_position = "REST"
    _props.block("Skirt", (0.1, 0.1, 0.1), (), (0,) * 6)
    step("made")
    clothing, how = module("clothing"), {"content_type": "Follower/Wardrobe/Skirt"}
    skirt = bpy.data.objects["Skirt"]
    r = clothing.export_clothing(bpy.context, skirt, s.arm, s.lib, s.folder())
    clothing.note_sent(skirt, r["owner"], **how)
    bpy.data.objects["Something else"].location.x += 1.0
    step("something else")
    bpy.ops.ed.undo()
    last = clothing.last_sent(bpy.context, bpy.data.objects["Skirt"])
    info["clothing"] = str(last)
    checks["clothing_knows_how_it_went"] = last == (s.arm, how)


def main():
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-undo-", ignore_cleanup_errors=True) as tmp:
        os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
        for part in (things, figure, sculpt, shape, shape_from_daz, clothes):
            try:
                part(tmp, checks, info)
            except Exception:
                info[part.__name__ + "_error"] = traceback.format_exc()
                checks[part.__name__ + "_ran"] = False
        bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.finish(_ext.script_args(), checks, info)


main()
