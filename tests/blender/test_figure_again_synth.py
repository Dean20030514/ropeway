# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A figure sent whole that is in the scene already (root plan item 125): the sidebar asks what to do with the two.

- Nothing clicked, or Keep Both: both stay. Update the Old One: it gets the shape and the materials, as an update from Daz
  Studio's dialog gives them, what was done to it stays, and the one that came in now is gone with all it brought.
- An update that is refused changes nothing, and the sidebar goes on asking.
- No question where the two cannot be told apart, once the new one was changed or something else was imported, or when it
  wears what the old one does not have.
- Clothing for a figure that is posed: one click sends it with the figure shown at rest, and the figure is shown as before.
- (root plan item 134) What came in beside the figure, cameras, lights and props: Update the Old One takes away what the
  scene had before too, and gives the scene its camera and picture size back; one that was changed stays and is named, and so
  does one that is new. A changed weight, modifier setting or UV map counts as a change of the figure. A late answer of Daz
  Studio takes no question away, and what fails after an import leaves the import and one undo step.

Run: cargo xtask blender-run --version all tests/blender/test_figure_again_synth.py
No Daz content involved: the shape figure with its sleeve and mouth, the stick person with its shirt and the cube figure
with its hat (crates/dbb-synth).
"""

import importlib
import json
import os
import random
import sys
import tempfile
import traceback

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _layout  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import package, sliders  # noqa: E402

UPDATE, KEEP = "import_scene.dbb_update_old", "wm.dbb_keep_both"
AT_REST = "export_scene.dbb_clothing_at_rest"
count = [0]


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def write(tmp, made, label=None):
    """The package `made` (manifest, objects), its figure called `label`: the path of its manifest."""
    manifest, objects = made
    if label:
        first = manifest["objects"][0]
        first["label"] = objects[first["id"]]["label"] = label
    count[0] += 1
    folder = os.path.join(tmp, f"package-{count[0]}")
    package.write_package(folder, manifest, objects)
    return os.path.join(folder, "manifest.json")


def send(tmp, made, label=None, **options):
    """What Daz Studio's Send to Blender does: (ok, message, warnings, the armature it made)."""
    before = set(rigs())
    ok, message, warnings = module("link").import_request({"manifest": write(tmp, made, label), "options": options})
    new = [n for n in rigs() if n not in before]
    return ok, message, warnings, bpy.data.objects[new[0]] if new else None


def rigs():
    return sorted(o.name for o in bpy.data.objects if o.type == "ARMATURE")


def panel():
    return _layout.drawn(module("daz").DBB_PT_link, bpy.context, unfold=True)


def asked():
    """Whether the sidebar has both buttons (None: only one of them)."""
    have = [b in panel().buttons for b in (UPDATE, KEEP)]
    return have[0] if have[0] == have[1] else None


def click(idname):
    """The operator run as a button runs it: "FINISHED", or what it reports."""
    group, name = idname.split(".")
    try:
        return next(iter(getattr(getattr(bpy.ops, group), name)("EXEC_DEFAULT")))
    except RuntimeError as e:
        return str(e)


def rest_of(rig):
    importer = module("importer")
    return {o.name: importer.rest_coords(o.data).copy() for o in rig.children_recursive if o.type == "MESH"}


def bones_of(rig):
    return {b.name: [round(v, 5) for v in (*b.head_local, *b.tail_local)] for b in rig.data.bones}


def same_rest(a, b):
    return set(a) == set(b) and all(np.abs(a[k] - b[k]).max() < 1e-6 for k in a)


def blocks():
    """The names of everything in the file, but for the script and the interface."""
    out = {}
    for prop in bpy.data.bl_rna.properties:
        if prop.type == "COLLECTION" and prop.identifier not in ("window_managers", "workspaces", "screens", "scenes",
                                                                 "libraries", "texts", "brushes", "linestyles",
                                                                 "palettes"):
            names = sorted(x.name for x in getattr(bpy.data, prop.identifier))
            if names:
                out[prop.identifier] = names
    return out


def shape(rng=None):
    return synth.shape_figure_package(synth.random_shape(rng)) if rng else synth.shape_figure_package()


# ---------------------------------------------------------------- the question

def updated(tmp, checks, info):
    """Update the Old One is an update from the dialog, with the new one gone."""
    rng = random.Random(125)
    new = shape(rng)

    def first():
        fresh()
        ok, _m, _w, rig = send(tmp, shape())
        body = next(o for o in rig.children if o.get("dbb_name") == "ShapeFigure")
        body.data.shape_keys.reference_key.points[0].co.x += 0.01  # a sculpt of the user's
        rig.pose.bones["head"].rotation_mode = "XYZ"
        rig.pose.bones["head"].rotation_euler = (0.1, 0.2, 0.3)
        rig.location.x = 2.0
        return ok, rig

    ok, rig = first()
    checks["one_figure_no_question"] = ok and asked() is False
    was = rest_of(rig)
    ok, message, warnings, other = send(tmp, new)
    told = [w for w in warnings if "in this scene already" in w]
    info["asked"] = {"message": message, "warnings": warnings, "panel": panel().labels}
    checks["asks"] = ok and asked() is True and len(rigs()) == 2
    checks["says_where"] = len(told) == 1 and "sidebar" in told[0] and "Update the Old One" in told[0] and \
        rig.name in told[0] and other.name in told[0] and "Pose and animation" not in told[0]
    checks["the_line_names_both"] = any(rig.name in t and other.name in t and "already" not in t for t in panel().labels)
    checks["nothing_done_yet"] = same_rest(was, rest_of(rig))

    names = rig.name, other.name
    checks["update_runs"] = click(UPDATE) == "FINISHED"
    link = module("link")
    info["updated"] = {"message": link.last_message(), "warnings": link.last_warnings(), "notes": link.last_notes()}
    checks["the_new_one_is_gone"] = rigs() == [names[0]] and asked() is False
    checks["said"] = names[1] in link.last_message() and "updated the shape" in link.last_message()
    checks["nothing_left_out"] = not any("left out" in n for n in link.last_notes())
    rig = bpy.data.objects[names[0]]
    checks["pose_and_place_stay"] = tuple(round(v, 5) for v in rig.pose.bones["head"].rotation_euler) == (0.1, 0.2, 0.3) \
        and rig.location.x == 2.0
    got = rest_of(rig), bones_of(rig), blocks()
    checks["shape_changed"] = not same_rest(was, got[0])
    first()
    ok, message, _w, _r = send(tmp, new, update_figure=True, update_materials=True)
    rig = bpy.data.objects[rigs()[0]]
    want = rest_of(rig), bones_of(rig), blocks()
    checks["as_an_update_from_the_dialog"] = ok and same_rest(got[0], want[0]) and got[1] == want[1]
    info["left_over"] = {k: [got[2].get(k), want[2].get(k)] for k in set(got[2]) | set(want[2]) if got[2].get(k) != want[2].get(k)}
    checks["nothing_left_over"] = not info["left_over"]


def undone(tmp, checks, info):
    """Undo takes the update back in one step: both are there again, and nothing asks any more. (First, in the file
    Blender starts with: without a window there is no undo after another file is opened.)"""
    _ext.install()
    send(tmp, shape())
    _ok, _m, _w, new = send(tmp, shape(random.Random(5)))
    names = rigs()
    bpy.ops.ed.undo_push(message="before")
    checks["undo_updated"] = click(UPDATE) == "FINISHED" and len(rigs()) == 1
    bpy.ops.ed.undo_push(message="after")
    bpy.ops.ed.undo()
    info["after_undo"] = rigs()
    checks["undo_brings_both_back"] = rigs() == names and asked() is False


def key_value(tmp, checks, _info):
    """A shape key that nothing drives counts as well."""
    fresh()
    send(tmp, synth.cube_figure_package(sliders=True))
    _ok, _m, _w, new = send(tmp, synth.cube_figure_package(sliders=True))
    body = next(o for o in new.children if o.get("dbb_name") == "CubeFigure")
    keys = body.data.shape_keys
    driven = {fc.data_path for fc in keys.animation_data.drivers}
    free = next(k for k in keys.key_blocks[1:] if k.path_from_id("value") not in driven)
    value, before = free.value, asked()
    free.value = value + 0.5
    checks["changed_key_value"] = before is True and asked() is False
    free.value = value
    checks["key_put_back_asks"] = asked() is True


def kept(tmp, checks, info):
    fresh()
    send(tmp, shape())
    _ok, message, _w, _r = send(tmp, shape(random.Random(1)))
    before = {n: rest_of(bpy.data.objects[n]) for n in rigs()}
    checks["keep_runs"] = click(KEEP) == "FINISHED"
    checks["both_stay"] = len(rigs()) == 2 and all(same_rest(before[n], rest_of(bpy.data.objects[n])) for n in rigs())
    checks["no_more_question"] = asked() is False and module("link").last_message() == message
    # a third one: which of the two is it?
    ok, _m, warnings, _r = send(tmp, shape(random.Random(2)))
    checks["two_alike_no_question"] = ok and asked() is False and len(rigs()) == 3
    checks["two_alike_say_what_to_do"] = any("Pose and animation" in w for w in warnings)
    # as in Daz Studio: the label tells them apart
    fresh()
    _ok, _m, _w, one = send(tmp, shape())
    _ok, _m, _w, two = send(tmp, shape(random.Random(1)), label="Shape Figure (2)")
    click(KEEP)
    first = one.name, rest_of(one)
    second = two.name, rest_of(two)
    send(tmp, shape(random.Random(2)), label="Shape Figure (2)")
    checks["label_tells"] = asked() is True and click(UPDATE) == "FINISHED" and rigs() == sorted([first[0], second[0]]) and \
        same_rest(first[1], rest_of(bpy.data.objects[first[0]])) and \
        not same_rest(second[1], rest_of(bpy.data.objects[second[0]]))
    info["labels"] = rigs()


def refused(tmp, checks, info):
    """What stops the update stops it before anything changes; the question stays."""
    fresh()
    _ok, _m, _w, old = send(tmp, shape())
    _ok, _m, _w, new = send(tmp, shape(random.Random(3)))
    old.hide_set(True)
    was = blocks()
    info["refused"] = click(UPDATE)
    checks["refused_with_why"] = "is hidden" in info["refused"] and blocks() == was and len(rigs()) == 2
    checks["asks_again"] = asked() is True
    old.hide_set(False)
    checks["then_it_works"] = click(UPDATE) == "FINISHED" and rigs() == [old.name]

    # from an older version: refused, and both stay
    fresh()
    sent = module("sent")
    _ok, _m, _w, old = send(tmp, shape())
    del old[sent.SCALES]
    send(tmp, shape(random.Random(3)))
    info["older"] = click(UPDATE)
    checks["older_refused"] = "an older version of Ropeway imported it" in info["older"] and len(rigs()) == 2


def not_asked(tmp, checks, info):
    """Once the new one is somebody's work, or not the last import, or more than the old one: both stay."""
    fresh()
    _ok, _m, _w, old = send(tmp, shape())
    _ok, _m, _w, new = send(tmp, shape(random.Random(4)))
    body = next(o for o in new.children if o.get("dbb_name") == "ShapeFigure")
    sleeve = next(o for o in new.children_recursive if o.get("dbb_name") == "ShapeSleeve")
    head = new.pose.bones["head"]
    prop = sliders.property_name(synth.TALL)
    dialled, slot, mat = new[prop], body.material_slots[0], body.material_slots[0].material
    empty, place = bpy.data.objects.new("Mine", None), new.location.copy()
    bpy.context.collection.objects.link(empty)
    own = bpy.data.materials.new("Mine")
    changes = {
        "posed": (lambda: setattr(head, "scale", (1.0, 1.1, 1.0)), lambda: setattr(head, "scale", (1.0, 1.0, 1.0))),
        "dialled": (lambda: new.__setitem__(prop, dialled + 0.25), lambda: new.__setitem__(prop, dialled)),
        "moved": (lambda: setattr(new, "location", (1, 2, 3)), lambda: setattr(new, "location", place)),
        "hung_on_it": (lambda: setattr(empty, "parent", new), lambda: setattr(empty, "parent", None)),
        "hung_on_its_sleeve": (lambda: setattr(empty, "parent", sleeve), lambda: setattr(empty, "parent", None)),
        "modifier": (lambda: sleeve.modifiers.new("Mine", "SOLIDIFY"), lambda: sleeve.modifiers.remove(sleeve.modifiers["Mine"])),
        "constraint": (lambda: head.constraints.new("COPY_ROTATION"), lambda: head.constraints.remove(head.constraints[-1])),
        "material": (lambda: setattr(slot, "material", own), lambda: setattr(slot, "material", mat)),
        "animated": (lambda: new.keyframe_insert("location"), lambda: setattr(new.animation_data, "action", None)),
    }
    info["changes"] = {}
    for name, (do, undo) in changes.items():
        do()
        bpy.context.view_layer.update()
        after = asked()
        undo()
        bpy.context.view_layer.update()
        info["changes"][name] = [after, asked()]
        checks[f"changed_{name}"] = after is False
    checks["put_back_asks"] = asked() is True
    bpy.data.objects.remove(sleeve)
    checks["changed_undressed"] = asked() is False

    # what is only seen when the button is clicked
    def vertex(body):
        body.data.shape_keys.reference_key.points[2].co.z += 0.003

    def key(body):
        body.data.shape_keys.key_blocks[-1].points[2].co.z += 0.003

    def node(body):
        nodes = body.material_slots[0].material.node_tree.nodes
        next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs["Roughness"].default_value += 0.2

    def weight(body):
        group = body.data.vertices[2].groups[0]
        group.weight = group.weight * 0.5

    def modifier_setting(body):
        mod = next(m for m in body.modifiers if m.type == "ARMATURE")
        mod.use_deform_preserve_volume = not mod.use_deform_preserve_volume

    def face(body):
        body.data.polygons[1].material_index += 1

    def in_edit_mode(body):
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(body.data)
        bm.verts.ensure_lookup_table()
        bm.verts[2].co.z += 0.003

    for do in (vertex, key, node, weight, modifier_setting, face, in_edit_mode):
        fresh()
        _ok, _m, _w, old = send(tmp, shape())
        was = rest_of(old)
        _ok, _m, _w, new = send(tmp, shape(random.Random(4)))
        do(next(o for o in new.children if o.get("dbb_name") == "ShapeFigure"))
        said = click(UPDATE)
        info[f"click_{do.__name__}"] = said
        checks[f"changed_{do.__name__}"] = "was changed since" in said and len(rigs()) == 2 and same_rest(was, rest_of(old)) \
            and asked() is False

    # something else came in, also through the AI tool, which goes past the sidebar
    fresh()
    send(tmp, shape())
    send(tmp, shape(random.Random(4)))
    rollback = module("rollback")
    path = write(tmp, synth.person_package())
    before = asked()
    rollback.import_package(rollback.Snapshot(bpy.context), os.path.dirname(path), bpy.context)
    checks["another_import"] = before is True and asked() is False
    # and its own second figure asks nothing: its answer says how to change the first
    r = rollback.import_package(rollback.Snapshot(bpy.context), os.path.dirname(path), bpy.context)
    checks["the_tool_does_not_ask"] = asked() is False and any("Pose and animation" in str(w) for w in r["warnings"])

    # the figure removed by hand
    fresh()
    send(tmp, shape())
    _ok, _m, _w, new = send(tmp, shape(random.Random(4)))
    bpy.data.objects.remove(new)
    checks["removed_by_hand"] = asked() is False

    # it wears more than the old one, and less
    fresh()
    send(tmp, synth.person_package())
    _ok, _m, warnings, _r = send(tmp, synth.person_package(shirt=True))
    checks["wears_more"] = asked() is False and any("Pose and animation" in w for w in warnings)
    fresh()
    send(tmp, synth.person_package(shirt=True))
    send(tmp, synth.person_package())
    checks["wears_less"] = asked() is True and click(UPDATE) == "FINISHED" and len(rigs()) == 1 and \
        any(o.get("dbb_name") == "PersonShirt" for o in bpy.data.objects)


def lit(extra=False):
    """The cube figure with a crate of its own, two cameras and four lights; with `extra` a fifth one."""
    manifest, objects = synth.add_cube_lights(*synth.add_cube_cameras(*synth.cube_figure_package(sliders=True)))
    objects["Crate"] = dict(synth.box_prop(), id="Crate", name="Crate", label="Crate", parent=None)
    manifest["objects"].append({"id": "Crate", "type": "prop", "file": "objects/Crate.json", "label": "Crate"})
    if extra:
        bulb = next(r for r in manifest["lights"] if r["name"] == "Bulb")
        manifest["lights"].append(dict(bulb, id="Extra", name="Extra", label="Extra"))
    return manifest, objects


def beside(tmp, checks, info):
    """The cameras, lights and props that came with the second figure."""
    link = module("link")

    def view():
        s = bpy.context.scene
        return s.camera and s.camera.name, s.render.resolution_x, s.render.resolution_y

    def twice(extra=False):
        fresh()
        send(tmp, lit())
        s = bpy.context.scene
        s.camera = bpy.data.objects.new("Mine", bpy.data.cameras.new("Mine"))
        s.collection.objects.link(s.camera)
        s.render.resolution_x, s.render.resolution_y = 640, 360
        was = sorted(o.name for o in s.objects), view()
        send(tmp, lit(extra), set_camera=True)
        return was, sorted({o.name for o in s.objects} - set(was[0]))

    was, new = twice()
    info["beside"] = {"was": was, "new": new, "view": view()}
    checks["they_came_in_too"] = asked() is True and view() != was[1] and \
        all(any(n.startswith(k) for n in new) for k in ("Crate", "Shot", "Panel", "Bulb", "Sun"))
    done = click(UPDATE)
    now = sorted(o.name for o in bpy.context.scene.objects), view()
    info["beside"].update(done=done, now=now, message=link.last_message(), warnings=link.last_warnings(),
                          notes=link.last_notes())
    checks["all_that_was_there_twice_is_gone"] = done == "FINISHED" and now[0] == was[0]
    checks["camera_and_size_go_back"] = now[1] == was[1]
    checks["their_names_are_said"] = "were there already" in link.last_message() and "Crate" in link.last_message() \
        and not any("they stay" in t for t in (*link.last_warnings(), *link.last_notes()))

    # what was changed stays, one that is new as well, and both are named
    was, new = twice(extra=True)
    named = {k: next(n for n in new if n.startswith(k)) for k in ("Crate", "Panel", "Bulb", "Sun", "Shot", "Extra")}
    objects = bpy.data.objects
    objects[named["Bulb"]].location.x += 0.5
    objects[named["Sun"]].data.energy *= 2.0
    objects[named["Crate"]].data.vertices[0].co.x += 0.1
    bpy.context.view_layer.update()
    still = asked()
    done = click(UPDATE)
    left = sorted({o.name for o in bpy.context.scene.objects} - set(was[0]))
    info["changed_beside"] = {"left": left, "warnings": link.last_warnings(), "notes": link.last_notes(), "view": view()}
    checks["the_question_stays"] = still is True and done == "FINISHED"
    checks["changed_ones_stay"] = left == sorted(named[k] for k in ("Bulb", "Sun", "Crate", "Extra"))
    checks["changed_ones_are_named"] = any("Changed since they came in" in w and all(
        named[k] in w for k in ("Bulb", "Sun", "Crate")) and named["Extra"] not in w for w in link.last_warnings())
    checks["new_ones_are_named"] = any("New in this package" in n and named["Extra"] in n for n in link.last_notes())
    checks["camera_goes_back_all_the_same"] = view() == was[1]

    # the camera that came in was moved: it stays, and the scene goes on looking through it
    was, new = twice()
    shot = next(n for n in new if n.startswith("Shot"))
    came = view()
    bpy.data.objects[shot].location.x += 0.5
    click(UPDATE)
    checks["a_moved_camera_stays_in_use"] = came[0] == shot and view() == came

    # something of the user's own is not what came in, whatever its name (root plan item 143)
    fresh()
    manifest, objects = lit()
    alone = {**manifest, "objects": [o for o in manifest["objects"] if o["id"] != "Crate"]}
    send(tmp, (alone, {k: v for k, v in objects.items() if k != "Crate"}))
    own = bpy.data.objects.new("Crate", bpy.data.meshes.new("Crate"))
    bpy.context.scene.collection.objects.link(own)
    was = {o.name for o in bpy.context.scene.objects}
    send(tmp, lit())
    crate = next(o.name for o in bpy.context.scene.objects if o.name not in was and o.get("dbb_name") == "Crate")
    done = click(UPDATE)
    info["own_of_that_name"] = crate, done, link.last_message(), link.last_notes()
    checks["the_users_own_is_another"] = done == "FINISHED" and {"Crate", crate} <= set(bpy.data.objects.keys()) and any(
        "New in this package" in n and crate in n for n in link.last_notes())


def answered_late(tmp, checks, info):
    """Daz Studio's answer to an earlier send while the sidebar asks something."""
    fresh()
    link, mailbox = module("link"), module("dbb_format.mailbox")
    kept, root = os.environ["ROPEWAY_MAILBOX"], os.path.join(tmp, "mailbox-late")
    os.environ["ROPEWAY_MAILBOX"] = root
    folder = os.path.join(tmp, "late")
    package.write_package(folder, synth.blender_to_daz_manifest(), {})
    daz = {"app": "DAZ Studio", "app_version": "6.26.2026.30901", "plugin_version": "0.0.0-test"}

    def answer(ok=True, warnings=()):
        rid = link.last_sent()["request"]["id"]
        listener = mailbox.Listener(root, "daz", daz, pid=424243, importer=lambda _r: (
            ok, "Daz Studio loaded it" if ok else "no figure matches X", list(warnings)))
        listener.start()
        aside = os.path.join(root, "unsent", "daz", rid + ".json")
        if os.path.isfile(aside):
            os.replace(aside, mailbox.request_path(root, "daz", rid))
        listener.tick()
        listener.stop()
        return link.poll_sent()

    send(tmp, shape())
    link.send_to_daz(root, os.path.join(folder, "manifest.json"))
    send(tmp, shape(random.Random(4)))
    before, warned = asked(), link.last_warnings()
    said = answer(warnings=["planted warning of Daz"])
    info["late"] = {"said": said, "panel": panel().labels, "before": warned, "after": link.last_warnings()}
    checks["the_question_outlives_an_answer"] = before is True and said[0] == "loaded" and asked() is True
    checks["and_what_it_is_about"] = set(warned) < set(link.last_warnings())
    checks["the_answer_is_shown_too"] = any("Daz Studio loaded it" in t for t in panel().labels) and \
        any("planted warning" in w for w in link.last_warnings())
    click(KEEP)
    link.send_to_daz(root, os.path.join(folder, "manifest.json"))
    answer(ok=False)
    checks["without_a_question_it_is_the_message"] = "no figure matches X" in link.last_message()
    os.environ["ROPEWAY_MAILBOX"] = kept


def wrapped_up(tmp, checks, info):
    """Something fails after the import itself."""
    link, again, tools = module("link"), module("again"), module("ai.tools")
    real, pushed = (again.ask, tools.push_undo), []

    def planted(*_a, **_k):
        raise ValueError("planted")

    fresh()
    path = write(tmp, shape())
    again.ask = planted
    link.tools.push_undo = pushed.append
    try:
        ok, message, warnings = link.import_request({"manifest": path, "options": {}})
        info["wrap_up"] = [ok, message, warnings, list(pushed)]
        checks["the_import_counts"] = ok and "imported" in message and len(rigs()) == 1
        checks["one_undo_step"] = len(pushed) == 1
        checks["what_failed_is_said"] = any("ValueError: planted" in w and "It is in the scene" in w for w in warnings)
        fresh()
        done = click_import(path)
        checks["by_hand_the_same"] = done == "FINISHED" and len(rigs()) == 1 and \
            "ValueError: planted" in link.last_message()
    finally:
        again.ask, link.tools.push_undo = real


def by_hand(tmp, checks, info):
    """File > Import asks the same; a timeline the new one brought goes with it."""
    fresh()
    scene = bpy.context.scene
    send(tmp, synth.cube_figure_package(sliders=True))
    scene.render.fps, scene.frame_end = 24, 111
    was = scene.render.fps, scene.frame_start, scene.frame_end, scene.frame_current
    before = blocks()
    path = write(tmp, synth.cube_figure_package(sliders=True, animated=True))
    done = click_import(path)
    now = scene.render.fps, scene.frame_start, scene.frame_end, scene.frame_current
    checks["file_import_asks"] = done == "FINISHED" and asked() is True and now != was
    checks["file_import_updates"] = click(UPDATE) == "FINISHED" and len(rigs()) == 1
    info["timeline"] = [was, now, (scene.render.fps, scene.frame_start, scene.frame_end, scene.frame_current)]
    checks["timeline_goes_back"] = info["timeline"][2] == was
    info["import_left_over"] = {k: [before.get(k), v] for k, v in blocks().items() if before.get(k) != v}
    checks["import_nothing_left_over"] = not info["import_left_over"]


def click_import(path):
    try:
        return next(iter(bpy.ops.import_scene.dbb_package("EXEC_DEFAULT", filepath=path)))
    except RuntimeError as e:
        return str(e)


# ---------------------------------------------------------------- clothing for a posed figure

def at_rest(tmp, checks, info):
    fresh()
    link = module("link")
    os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
    _ok, _m, _w, rig = send(tmp, synth.person_package())
    link.dismiss()
    body = next(o for o in rig.children if o.type == "MESH")
    shirt = bpy.data.objects.new("Shirt", body.data.copy())
    shirt.data.name = "Shirt"
    for name in list(shirt.data.keys()):
        del shirt.data[name]
    bpy.context.collection.objects.link(shirt)
    bpy.context.view_layer.objects.active = shirt
    bone = rig.pose.bones["l_forearm"] if "l_forearm" in rig.pose.bones else rig.pose.bones[1]
    bone.rotation_mode = "XYZ"
    bone.rotation_euler.x = 0.9
    turned = tuple(bone.rotation_euler)
    content, out = os.path.join(tmp, "content"), os.path.join(tmp, "clothing")
    os.makedirs(content, exist_ok=True)

    def export(**more):
        try:
            return next(iter(bpy.ops.export_scene.dbb_clothing_to_daz(
                "EXEC_DEFAULT", kind="clothing", figure=body.name, content_dir=content, package_dir=out, **more)))
        except RuntimeError as e:
            return str(e)

    checks["no_button_before"] = AT_REST not in panel().buttons
    info["posed"] = export(content_type="Follower/Wardrobe/Shirt", smoothing_iterations=7)
    checks["posed_refused"] = "is posed" in info["posed"] and not os.path.exists(os.path.join(out, "manifest.json"))
    checks["sidebar_offers_it"] = AT_REST in panel().buttons and any("is posed" in t for t in panel().labels)
    bpy.context.view_layer.objects.active = rig  # the button is for that mesh, whatever is active now
    info["at_rest"] = click(AT_REST)
    manifest = os.path.join(out, "manifest.json")
    checks["sent_at_rest"] = info["at_rest"] == "FINISHED" and os.path.isfile(manifest)
    asset = json.load(open(manifest, encoding="utf-8"))["assets"][0] if os.path.isfile(manifest) else {}
    info["asset"] = asset
    checks["same_options"] = "Follower/Wardrobe/Shirt" in json.dumps(asset) and "7" in json.dumps(asset.get("smoothing"))
    checks["shown_as_before"] = rig.data.pose_position == "POSE" and tuple(bone.rotation_euler) == turned
    checks["button_gone"] = AT_REST not in panel().buttons
    checks["active_as_before"] = bpy.context.view_layer.objects.active == rig

    # written, not sent: how it stands with an earlier package is still shown (root plan item 134)
    bpy.context.view_layer.objects.active = shirt
    link.send_to_daz(os.environ["ROPEWAY_MAILBOX"], manifest)
    earlier = link.sent_status()
    refused = export(send=False)
    checks["earlier_send_still_shown"] = "is posed" in refused and click(AT_REST) == "FINISHED" and \
        earlier is not None and link.sent_status() == earlier and AT_REST not in panel().buttons

    # also when the export fails there
    bpy.context.view_layer.objects.active = shirt
    export()
    clothing = module("clothing")
    real, seen = clothing.export_clothing, []

    def planted(*_a, **_k):
        seen.append(rig.data.pose_position)
        raise clothing.ClothingError("planted failure")

    clothing.export_clothing = planted
    try:
        said = click(AT_REST)
    finally:
        clothing.export_clothing = real
    checks["put_back_after_a_failure"] = seen == ["REST"] and "planted failure" in said and \
        rig.data.pose_position == "POSE"
    # a mesh that is gone has no button
    export()
    bpy.data.objects.remove(shirt)
    checks["gone_mesh_no_button"] = AT_REST not in panel().buttons


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
        for step in (undone, updated, key_value, kept, refused, not_asked, beside, answered_late, wrapped_up, by_hand,
                     at_rest):
            try:
                step(tmp, checks, info)
            except Exception:
                info[step.__name__ + "_error"] = traceback.format_exc()
                checks[step.__name__ + "_ran"] = False
    _ext.finish(args, checks, info)


main()
