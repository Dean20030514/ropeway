# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 75 on generated data, all but its fifth point (test_failed_import_synth.py):

1. a package Daz sent that came in with warnings: the sidebar counts them and shows them (rule M18);
2. with a Rigify rig on the figure active, Send to Daz sends the figure the rig poses, and the sidebar names the target;
3. with one of Daz's own morphs active, or a key that moves nothing, the pose still goes, and the result names the key
   left out; a key named outright is refused as before, and a sculpted key still goes;
4. what belongs to one figure is not remembered for the next (Blender remembers an operator's last properties); what the
   caller gives stays, and the user's own choices are still remembered;
6. the window the import runs in is the one with the largest 3D view, also when it is not the first window;
7. set_material gives a mesh several objects share one slot, not one for each.

And plan item 99:

8. the export dialog lists the shape keys that can go, the active one ticked, and sends every ticked one;
9. the clothing dialog keeps what few people change folded away;
10. a figure sent whole that is in the scene already: the result says that it is another one, and how to change the first.

And root plan item 109:

11. the import dialog asks first whether the package comes in as new or updates figures; what does not matter is off;
12. the export dialogs keep their folders folded away, but for one that cannot be used, which is shown with why;
13. (root plan item 134 now) one-click Send to Daz sends every sculpted key that Daz Studio does not have as it is, and
    names those that stay: muted ones, one that would replace another, all of them on a mesh Daz cannot take a morph for.
    Daz's own morphs never go, whatever characters their names have (root plan item 142);
14. the clothing dialog asks for the figure only when there are several, and lists figures only;
15. after a send, a refused one too, the mesh is in Sculpt or Edit mode again, and pose mode is never left; Dynamic
    Topology is named as what is in the way (root plan item 143).

Run: cargo xtask blender-run --version all tests/blender/test_send_details_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import json
import os
import sys
import tempfile
import traceback
import types

import addon_utils
import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _layout  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def imported(importer, folder, made):
    package.write_package(folder, *made)
    return importer.import_package(folder, bpy.context)


class Layout:
    """Takes a panel's drawing: the labels it puts down."""

    def __init__(self, labels=None):
        self.labels = [] if labels is None else labels

    def label(self, text="", **_k):
        self.labels.append(text)

    label_multiline = label

    def row(self, **_k):
        return Layout(self.labels)

    column = box = row

    def __getattr__(self, _name):
        return lambda *_a, **_k: types.SimpleNamespace()


def panel():
    return _layout.drawn(module("daz").DBB_PT_link, bpy.context, unfold=True).labels


class Reports:
    """An operator run by hand: its execute() with what it reports kept."""

    def __init__(self, cls, **values):
        self.cls, self.values, self.reports = cls, values, []

    def run(self):
        me = types.SimpleNamespace(**self.values)
        me.report = lambda kind, text: self.reports.append([next(iter(kind)), text])
        return self.cls.execute(me, bpy.context)


def warnings_shown(tmp, checks, info):
    fresh()
    link = module("link")
    folder = os.path.join(tmp, "warn")
    package.write_package(folder, *synth.person_shirt_alone_package())
    ok, message, warnings = link.import_request({"manifest": os.path.join(folder, "manifest.json"), "options": {}})
    shown = panel()
    info["warnings"] = {"message": message, "warnings": warnings, "last_message": link.last_message(), "panel": shown}
    checks["came_in_with_a_warning"] = ok and len(warnings) == 1
    checks["sidebar_counts_the_warning"] = "1 warnings" in shown
    checks["reply_message_as_before"] = "warning" not in message  # Daz's side shows the reply's list itself
    checks["sidebar_shows_the_warning"] = any(warnings[0][:40] in t for t in shown)
    # the next one without warnings does not keep the old ones
    clean = os.path.join(tmp, "clean")
    package.write_package(clean, *synth.person_package(shirt=False))
    link.import_request({"manifest": os.path.join(clean, "manifest.json"), "options": {}})
    shown = panel()
    info["clean"] = [link.last_message(), link.last_warnings(), shown]
    checks["no_warning_no_mention"] = "warning" not in link.last_message() and not any(
        warnings[0][:40] in t for t in shown)


def rigify_selected(tmp, checks, info):
    importer = fresh()
    addon_utils.enable("rigify", default_set=True)
    r = imported(importer, os.path.join(tmp, "person"), synth.person_package())
    arm = bpy.data.objects[r["armatures"]["StickPerson"]]
    body = bpy.data.objects[r["objects"]["StickPerson"]["object"]]
    rig = bpy.data.objects[module("rigify_rig").add_rigify(bpy.context, arm)["rig"]]
    bpy.context.view_layer.objects.active = rig
    exporter, daz = module("exporter"), module("daz")
    try:
        checks["rigify_rig_stands_for_its_figure"] = exporter.figure_parts(rig) == (body, arm)
    except exporter.ExportError_ as e:
        info["rigify"] = str(e)
        checks["rigify_rig_stands_for_its_figure"] = False
    checks["sidebar_knows_the_target"] = daz._send_target(bpy.context, None) is not None
    content = os.path.join(tmp, "content-rigify")
    os.makedirs(content)
    try:
        done = bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=os.path.join(tmp, "out-rigify"),
                                               export_pose=True, pose_name="P", send=False)
    except RuntimeError as e:
        done, info["rigify_export"] = set(), str(e)
    checks["pose_sent_from_the_rigify_rig"] = done == {"FINISHED"}
    other = bpy.data.objects.new("Other", bpy.data.armatures.new("Other"))
    bpy.context.scene.collection.objects.link(other)
    try:
        exporter.figure_parts(other)
        checks["other_armature_still_refused"] = False
    except exporter.ExportError_:
        checks["other_armature_still_refused"] = True


def daz_key_active(tmp, checks, info):
    importer = fresh()
    r = imported(importer, os.path.join(tmp, "cube"), synth.cube_figure_package())
    mesh = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    own = mesh.shape_key_add(name="Bulge", from_mix=False)
    own.points[8].co.z += 0.03
    mesh.shape_key_add(name="Still", from_mix=False)
    keys = [k.name for k in mesh.data.shape_keys.key_blocks]
    bpy.context.view_layer.objects.active = mesh
    content = os.path.join(tmp, "content")
    os.makedirs(content)
    daz, link = module("daz"), module("link")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = content
    asked, real_send = [], link.send_to_daz
    link.send_to_daz = lambda _root, manifest, **_k: asked.append(manifest) or ("pending", "sent")
    seen = {}
    try:
        for i, name in enumerate(keys):
            mesh.active_shape_key_index = i
            d = daz.export_defaults(bpy.context, mesh, prefs)
            op = Reports(daz.DBB_OT_send_to_daz)
            try:
                done = sorted(op.run())
            except RuntimeError as e:
                done = [str(e)]
            seen[name] = {"shape_key": d["shape_key"], "left_out": d.get("left_out"), "done": done,
                          "reports": op.reports}
    finally:
        link.send_to_daz = real_send
    info["active_key"] = seen
    checks["every_active_key_sends"] = all(v["done"] == ["FINISHED"] for v in seen.values()) and len(asked) == len(keys)
    checks["sculpted_key_goes"] = seen["Bulge"]["shape_key"] == "Bulge" and not seen["Bulge"]["left_out"]
    checks["basis_is_no_key_to_mention"] = seen[keys[0]]["shape_key"] == "" and not seen[keys[0]]["left_out"]
    left = [n for n in keys if n not in (keys[0], "Bulge")]
    checks["daz_keys_there"] = len(left) >= 2
    checks["other_keys_left_out"] = all(seen[n]["shape_key"] == "" and n in (seen[n]["left_out"] or "") for n in left)
    checks["result_names_the_key_left_out"] = all(any(n in text for _k, text in seen[n]["reports"]) for n in left)
    for name, words in ((left[0], "already a Daz morph"), ("Still", "does not move any vertex")):
        try:
            bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=os.path.join(tmp, "named"), shape_key=name,
                                            export_pose=True, pose_name="P", send=False)
            checks[f"named_outright_refused_{words.split()[0]}"] = False
        except RuntimeError as e:
            checks[f"named_outright_refused_{words.split()[0]}"] = words in str(e)


def refused_or_asked(tmp, checks, info):
    """Send to Daz passes on what the export refuses as its own message, and opens a dialog with what the user chose
    last (root plan item 118)."""
    importer = fresh()
    r = imported(importer, os.path.join(tmp, "less"), synth.cube_figure_package())
    mesh = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    bpy.context.view_layer.objects.active = mesh
    content = os.path.join(tmp, "content-less")
    os.makedirs(content)
    daz = module("daz")
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = content
    mesh.shape_key_add(name="Bulge", from_mix=False).points[8].co.z += 0.03
    mesh.active_shape_key_index = len(mesh.data.shape_keys.key_blocks) - 1
    edited = bmesh.new()
    edited.from_mesh(mesh.data)
    edited.verts.ensure_lookup_table()
    edited.verts.remove(edited.verts[0])
    edited.to_mesh(mesh.data)
    edited.free()
    op = Reports(daz.DBB_OT_send_to_daz)
    try:
        done = op.run()
    except RuntimeError as e:
        done = {f"raised {e}"}
    info["refused"] = [sorted(done), op.reports]
    checks["a_refusal_is_a_message"] = done == {"CANCELLED"} and [k for k, _t in op.reports] == ["ERROR"] \
        and "vert" in op.reports[0][1] and not op.reports[0][1].startswith("Error")

    asked, real = [], daz._run
    daz._run = lambda _op, export, *how, **_o: asked.append((export.idname(), how)) or {"FINISHED"}
    try:
        prefs.content_dir = ""
        Reports(daz.DBB_OT_send_to_daz).run()
        own = bpy.data.objects.new("Own", bpy.data.meshes.new("Own"))
        own.data.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
        bpy.context.scene.collection.objects.link(own)
        bpy.context.view_layer.objects.active = own
        Reports(daz.DBB_OT_send_to_daz).run()
    finally:
        daz._run = real
    info["asked"] = asked
    checks["dialogs_open_as_chosen_last"] = asked == [
        ("EXPORT_SCENE_OT_dbb_to_daz", ("INVOKE_DEFAULT", True)),
        ("EXPORT_SCENE_OT_dbb_clothing_to_daz", ("INVOKE_DEFAULT", True))]


PER_OBJECT = {"dbb_to_daz": ("content_dir", "package_dir", "shape_key", "pose_name", "export_pose", "bake_detail",
                             "group", "frame_start", "frame_end"),
              "dbb_clothing_to_daz": ("content_dir", "package_dir", "figure"),
              "dbb_cameras_to_daz": ("package_dir", "frame_start", "frame_end")}
REMEMBERED = {"dbb_to_daz": ("animation", "scene_range", "map_size", "send", "cameras"),
              "dbb_clothing_to_daz": ("projection", "save_asset", "smoothing", "content_type", "send"),
              "dbb_cameras_to_daz": ("animation", "scene_range", "send")}


def not_remembered(tmp, checks, info):
    importer = fresh()
    a = imported(importer, os.path.join(tmp, "a"), synth.cube_figure_package())
    mesh = bpy.data.objects[a["objects"]["CubeFigure"]["object"]]
    mesh.shape_key_add(name="Bulge", from_mix=False).points[8].co.z += 0.03
    mesh.active_shape_key_index = mesh.data.shape_keys.key_blocks.find("Bulge")
    bpy.context.view_layer.objects.active = mesh
    content = os.path.join(tmp, "content-a")
    os.makedirs(content)
    bpy.ops.export_scene.dbb_to_daz("EXEC_DEFAULT", True, content_dir=content, package_dir=os.path.join(tmp, "out-a"),
                                    shape_key="Bulge", export_pose=False, pose_name="Pose of A", group="/Mine",
                                    send=False)
    flags = {op: {n: getattr(bpy.ops.export_scene, op).get_rna_type().properties[n].is_skip_save
                  for n in PER_OBJECT[op] + REMEMBERED[op]} for op in PER_OBJECT}
    info["skip_save"] = flags
    checks["per_object_values_not_remembered"] = all(flags[op][n] for op in PER_OBJECT for n in PER_OBJECT[op])
    checks["choices_still_remembered"] = not any(flags[op][n] for op in REMEMBERED for n in REMEMBERED[op])

    # the dialog of the next figure: what Blender starts it from is what the last run left, but for those values
    last = bpy.context.window_manager.operator_properties_last("export_scene.dbb_to_daz")
    info["last"] = {n: getattr(last, n) for n in ("group", "pose_name", "shape_key", "export_pose")}

    _cls, op = dialog_of("DBB_OT_export_to_daz")
    checks["dialog_starts_from_this_figure"] = op.shape_key == "Bulge" and op.pose_name.endswith(" pose") \
        and op.export_pose is True and op.bake_detail is False
    _cls, op = dialog_of("DBB_OT_export_to_daz", export_pose=False, bake_detail=True, pose_name="Given", shape_key="",
                         frame_start=3, frame_end=9)
    checks["dialog_keeps_what_the_caller_gave"] = [op.export_pose, op.bake_detail, op.pose_name, op.shape_key,
                                                   op.frame_start, op.frame_end] == [False, True, "Given", "", 3, 9]


def dialog_of(op, **values):
    """An export operator as its dialog is open: filled in by its invoke(), with the caller's `values`."""
    daz = module("daz")
    cls = getattr(daz, op)

    class Dialog:
        def __init__(self):
            rna = getattr(bpy.ops.export_scene, cls.bl_idname.split(".")[1]).get_rna_type()
            for p in rna.properties:
                if p.identifier != "rna_type":
                    setattr(self, p.identifier, values.get(p.identifier, getattr(p, "default", "")))
            self.keys, self.figures, self.reports = Items(), Items(), []
            self.properties = types.SimpleNamespace(is_property_set=lambda k: k in values)

        def report(self, kind, text):
            self.reports.append([next(iter(kind)), text])

        def __getattr__(self, name):  # the operator's own methods and class attributes
            own = getattr(cls, name)
            return types.MethodType(own, self) if callable(own) else own

    class Items(list):  # a collection property
        def add(self):
            self.append(types.SimpleNamespace(name="", send=False))
            return self[-1]

        def clear(self):
            del self[:]

    context = types.SimpleNamespace(
        active_object=bpy.context.active_object, scene=bpy.context.scene, preferences=bpy.context.preferences,
        view_layer=bpy.context.view_layer, selected_objects=[],
        window_manager=types.SimpleNamespace(invoke_props_dialog=lambda _op, **_k: {"RUNNING_MODAL"}))
    dialog = Dialog()
    cls.invoke(dialog, context, None)
    return cls, dialog


class Drawn(Layout):
    """A dialog's drawing: the names of the properties it shows; a folded panel has no body."""

    def __init__(self, open_=False, shown=None, labels=None, off=None, within=None):
        super().__init__(labels)
        self.open, self.shown, self.enabled, self.within = open_, [] if shown is None else shown, True, within
        self.off = [] if off is None else off  # those shown that cannot be changed

    def prop(self, _data, name, **_k):
        self.shown.append(name)
        part = self  # off with whatever it is in
        while part is not None and part.enabled:
            part = part.within
        if part is not None:
            self.off.append(name)

    def prop_search(self, _data, name, _where, items, *_a, **_k):
        self.shown.append(name)
        self.shown.append(f"from {items}")

    def template_list(self, _kind, _id, _data, name, *_a, **_k):
        self.shown.append(name)

    def row(self, **_k):
        return Drawn(self.open, self.shown, self.labels, self.off, self)

    column = box = row

    def panel(self, _idname, default_closed=False):
        self.shown.append("closed at first" if default_closed else "open at first")
        return self.row(), self.row() if self.open or not default_closed else None


def drawn(cls, dialog, open_=False):
    dialog.layout = Drawn(open_)
    cls.draw(dialog, bpy.context)
    return dialog.layout.shown


def several_keys(tmp, checks, info):
    importer = fresh()
    r = imported(importer, os.path.join(tmp, "cube-keys"), synth.cube_figure_package())
    mesh = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    daz_keys = [k.name for k in mesh.data.shape_keys.key_blocks]
    for i, name in enumerate(("Bulge", "\u5fae\u7b11", "Dent")):
        mesh.shape_key_add(name=name, from_mix=False).points[8].co.z += 0.01 * (i + 1)
    mesh.shape_key_add(name="Still", from_mix=False)
    bpy.context.view_layer.objects.active = mesh
    mesh.active_shape_key_index = mesh.data.shape_keys.key_blocks.find("Dent")
    content = os.path.join(tmp, "content-keys")
    os.makedirs(content)
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    prefs.content_dir = content

    def sent(folder, dialog=None, cls=None, **values):
        out = os.path.join(tmp, folder)
        if dialog is None:
            bpy.ops.export_scene.dbb_to_daz(content_dir=content, package_dir=out, export_pose=False, send=False, **values)
        else:
            dialog.package_dir, dialog.export_pose, dialog.send = out, False, False
            info[folder] = [sorted(cls.execute(dialog, bpy.context)), dialog.reports]
        return [a["name"] for a in package.read_package(out).manifest["assets"] if a["type"] == "morph"]

    cls, op = dialog_of("DBB_OT_export_to_daz")
    listed = [(k.name, k.send) for k in op.keys]
    info["listed"] = listed, daz_keys
    checks["dialog_lists_what_can_go"] = op.keys_index == 2 and listed == [
        ("Bulge", False), ("\u5fae\u7b11", False), ("Dent", True)]
    checks["dialog_shows_the_list"] = "keys" in drawn(cls, op)
    checks["the_active_one_goes"] = sent("keys-active", op, cls) == ["Dent"]
    for k in op.keys:
        k.send = k.name != "Dent"
    names = sent("keys-two", op, cls)
    checks["every_ticked_one_goes"] = len(names) == 2 and names[0] == "Bulge" and names[1].startswith("Morph_")
    # one a script names is the ticked one, also in the dialog; none is active: none ticked
    cls, op = dialog_of("DBB_OT_export_to_daz", shape_key="Bulge")
    checks["the_callers_key_is_ticked"] = [k.name for k in op.keys if k.send] == ["Bulge"]
    mesh.active_shape_key_index = 0
    cls, op = dialog_of("DBB_OT_export_to_daz")
    checks["none_active_none_ticked"] = len(op.keys) == 3 and not any(k.send for k in op.keys)
    checks["a_script_names_several"] = sent("keys-script", keys=[
        {"name": "Bulge", "send": True}, {"name": "Dent", "send": True}]) == ["Bulge", "Dent"]
    checks["a_script_names_one"] = sent("keys-one", shape_key="Bulge") == ["Bulge"]


def clothing_folded(tmp, checks, info):
    importer = fresh()
    r = imported(importer, os.path.join(tmp, "cube-wear"), synth.cube_figure_package())
    me = bpy.data.meshes.new("Scarf")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    scarf = bpy.data.objects.new("Scarf", me)
    bpy.context.scene.collection.objects.link(scarf)
    bpy.context.view_layer.objects.active = scarf
    cls, op = dialog_of("DBB_OT_export_clothing")
    folded = {"smoothing", "smoothing_type", "smoothing_iterations", "collide", "collision_iterations", "keep_face_groups",
              "projection", "package_dir"}
    closed, opened = drawn(cls, op), drawn(cls, op, True)
    info["clothing_dialog"] = closed, opened
    checks["clothing_advanced_is_folded"] = "closed at first" in closed and not folded & set(closed)
    checks["clothing_advanced_has_it_all"] = folded <= set(opened) and len(closed) + len(folded) == len(opened) \
        and {"content_type", "content_dir", "save_asset", "send"} <= set(closed)


def import_dialog(_tmp, checks, info):
    fresh()
    cls = module("daz").DBB_OT_import_package
    props = bpy.context.window_manager.operator_properties_last("import_scene.dbb_package")
    new = {"apply_daz_pose", "animation", "subdivision", "use_daz_limits", "collision", "set_timeline", "set_camera",
           "set_world", "match_colors"}
    parts = {"update_figure", "update_materials"}

    def seen():
        layout = Drawn(True)
        cls.draw(types.SimpleNamespace(layout=layout, update_figure=props.update_figure, set_world=props.set_world,
                                       update_materials=props.update_materials), bpy.context)
        return props.what, props.update_figure, props.update_materials, layout.shown[0], set(layout.shown[1:]) - {
            "open at first", "closed at first"}, set(layout.off)

    was = [seen()]
    props.what = "UPDATE"
    was.append(seen())
    props.update_figure = False
    was.append(seen())
    props.what = "UPDATE"  # again: what was chosen of it stays
    was.append(seen())
    props.what = "NEW"
    was.append(seen())
    info["import_dialog"] = [[*w[:4], sorted(w[4]), sorted(w[5])] for w in was]
    everything = new | parts
    checks["import_dialog_asks_first"] = was == [
        ("NEW", False, False, "what", everything, parts), ("UPDATE", True, True, "what", everything, new),
        ("UPDATE", False, True, "what", everything, new), ("UPDATE", False, True, "what", everything, new),
        ("NEW", False, False, "what", everything, parts)]
    checks["import_dialog_has_every_option"] = everything == {
        p.identifier for p in bpy.ops.import_scene.dbb_package.get_rna_type().properties
        if not p.is_hidden and p.identifier not in ("rna_type", "filepath", "check_existing", "files", "directory")}
    props.set_world = False  # the colors come with the exposure
    checks["import_dialog_colors_need_the_world"] = seen()[5] == parts | {"match_colors"}
    props.set_world = True


def folders_folded(tmp, checks, info):
    importer = fresh()
    r = imported(importer, os.path.join(tmp, "cube-folders"), synth.cube_figure_package())
    mesh = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
    bpy.context.view_layer.objects.active = mesh
    content = os.path.join(tmp, "content-folders")
    os.makedirs(content)
    gone, inside = os.path.join(tmp, "gone"), os.path.join(content, "to-daz")
    file = os.path.join(tmp, "a-file")
    with open(file, "w", encoding="ascii"):
        pass

    def seen(op, open_=False, **values):
        cls, dialog = dialog_of(op, **values)
        first = drawn(cls, dialog, open_)
        return cls, dialog, first, dialog.layout.labels

    good = {"content_dir": content, "package_dir": os.path.join(tmp, "out-folders")}
    for op, name in (("DBB_OT_export_to_daz", "figure"), ("DBB_OT_export_clothing", "clothing"),
                     ("DBB_OT_cameras_to_daz", "cameras")):
        closed, opened = seen(op, **good), seen(op, True, **good)
        info[f"folders_{name}"] = closed[2], opened[2]
        checks[f"{name}_folders_are_folded"] = not {"content_dir", "package_dir"} & set(closed[2]) \
            and opened[2].index("package_dir") > opened[2].index("closed at first") \
            and ("content_dir" in opened[2]) == (name != "cameras")
    checks["morph_group_is_folded"] = "group" not in seen("DBB_OT_export_to_daz", **good)[2] \
        and "group" in seen("DBB_OT_export_to_daz", True, **good)[2]
    # a folder that cannot be used is asked about, with why, and stays there once it is right
    bad = {"no_content": ({"content_dir": ""}, "Choose a Daz content directory"),
           "content_gone": ({"content_dir": gone}, "This folder does not exist"),
           "package_inside": ({"package_dir": inside}, "outside the content directory"),
           "package_under_a_file": ({"package_dir": os.path.join(file, "x")}, "This folder cannot be made")}
    for name, (values, why) in bad.items():
        cls, dialog, shown, labels = seen("DBB_OT_export_to_daz", True, **{**good, **values})
        folder = next(iter(values))
        right = shown.count(folder) == 1 and shown.index(folder) < shown.index("closed at first") \
            and [t for t in labels if why in t] == [t for t in labels if t not in ("Shape Keys", "Advanced")]
        setattr(dialog, folder, good[folder])
        again = drawn(cls, dialog, True)
        info[f"folder_{name}"] = shown, labels, again, dialog.layout.labels
        checks[f"{name}_is_said"] = right and again == shown and not any(why in t for t in dialog.layout.labels)
    # props are saved nowhere unless asked for
    cls, dialog, shown, _labels = seen("DBB_OT_export_clothing", True, kind="prop", content_dir="",
                                       package_dir=good["package_dir"])
    dialog.save_prop = True
    checks["props_need_it_only_to_be_saved"] = "content_dir" not in shown and "content_dir" in drawn(cls, dialog)


def one_click(obj, key=None):
    """Send to Daz clicked with `obj` active, and its shape key `key`: ({"level", "text"} of what it says at the end, the
    morphs and other assets of the package, {} when none was written)."""
    daz, link = module("daz"), module("link")
    said, sent, real = [], {}, (daz._say, link.send_to_daz)
    daz._say = lambda _op, level, text, _warnings=(): said.append({"level": level, "text": text})

    def send(_root, manifest, **_k):
        with open(manifest, encoding="utf-8") as f:
            for a in json.load(f)["assets"]:
                sent.setdefault(a["type"], []).append(a["name"])
        return "pending", "It waits."
    link.send_to_daz = send
    bpy.context.view_layer.objects.active = obj
    if key is not None:
        obj.active_shape_key_index = obj.data.shape_keys.key_blocks.find(key)
    try:
        bpy.ops.export_scene.dbb_send_to_daz()
    except RuntimeError:
        pass  # an error it reported
    finally:
        daz._say, link.send_to_daz = real
    return said[-1] if said else {}, sent


def cube_to_send(tmp, name, daz_morphs=()):
    """The cube figure, and a new content directory in the preferences. `daz_morphs`: names of more morphs Daz sent, each
    moving a vertex as Stretch does."""
    importer = fresh()
    manifest, objects = synth.cube_figure_package()
    morphs = objects["CubeFigure"]["morphs"]
    morphs += [{**morphs[0], "name": n, "label": n, "value": 0.0} for n in daz_morphs]
    r = imported(importer, os.path.join(tmp, f"cube-{name}"), (manifest, objects))
    content = os.path.join(tmp, f"content-{name}")
    os.makedirs(content)
    bpy.context.preferences.addons[_ext.MODULE].preferences.content_dir = content
    return bpy.data.objects[r["objects"]["CubeFigure"]["object"]], bpy.data.objects[r["armatures"]["CubeFigure"]]


def keys_at_once(tmp, checks, info):
    mesh, _arm = cube_to_send(tmp, "one-click")
    for i, name in enumerate(("Smile", "Frown", "Blink")):
        mesh.shape_key_add(name=name, from_mix=False).points[8].co.z += 0.01 * (i + 1)
    keys = mesh.data.shape_keys.key_blocks
    keys["Blink"].mute = True
    seen = info["one_click"] = {}

    def click(what, key):
        said, sent = one_click(mesh, key)
        seen[what] = said.get("text", ""), sorted(sent.get("morph", []))
        return seen[what]
    text, morphs = click("first", "Smile")
    checks["all_that_are_new_go"] = morphs == ["Frown", "Smile"]
    checks["says_what_went_and_what_stayed"] = "morph Smile, morph Frown" in text \
        and "Not sent, as they are muted: Blink. It waits." in text
    text, morphs = click("again", "Basis")
    checks["what_daz_has_stays"] = morphs == [] and "pose" in text
    checks["the_active_one_goes_again"] = click("active", "Smile")[1] == ["Smile"]
    keys["Frown"].points[3].co.x += 0.002
    checks["a_changed_one_goes"] = click("changed", "Basis")[1] == ["Frown"]
    checks["muted_stays_when_active"] = click("muted", "Blink")[1] == []
    keys["Blink"].mute = False
    text, morphs = click("shown", "Basis")
    checks["shown_again_it_goes"] = morphs == ["Blink"] and "Not sent" not in text
    # two that become one name in Daz Studio: the first goes, the pose too, and the result says why the other does not
    for name in ("A.b", "A b"):
        mesh.shape_key_add(name=name, from_mix=False).points[2].co.y += 0.01
    text, morphs = click("one_name", "Basis")
    checks["one_name_does_not_stop_the_rest"] = len(morphs) == 1 and "both become" not in text and "rename one" in text
    # a mesh with another vertex: no morph can go, the pose still does; the active key is refused as before
    keys["Frown"].points[3].co.x += 0.002
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    bm.verts.new((0.0, 0.0, 0.0))
    bm.to_mesh(mesh.data)
    bm.free()
    text, morphs = click("other_mesh", "Basis")
    checks["the_pose_of_a_changed_mesh_goes"] = morphs == [] and "Wrote" in text and "Not sent: " in text \
        and "vertices" in text
    text, morphs = click("other_mesh_active", "Frown")
    checks["the_active_one_is_refused"] = morphs == [] and "Wrote" not in text and "vertices" in text


def daz_names_kept(tmp, checks, info):
    # Genesis 9's own expressions have a '-' in their names, which a file of ours cannot have (facs_bs_MouthUp-Down)
    daz = "facs_bs_MouthUp-Down"
    mesh, _arm = cube_to_send(tmp, "daz-names", (daz, "facs_jnt Jaw.Open"))
    keys = mesh.data.shape_keys.key_blocks
    exporter = module("exporter")
    seen = info["daz_names"] = {}
    seen["nothing_new"] = said, sent = one_click(mesh, "Basis")
    checks["no_daz_morph_goes"] = {daz, "facs_jnt Jaw.Open"} <= set(keys.keys()) \
        and "morph" not in sent and "pose" in sent
    seen["active"] = said, sent = one_click(mesh, daz)
    prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
    seen["left_out"] = module("daz").export_defaults(bpy.context, mesh, prefs)["left_out"]
    checks["an_active_daz_morph_stays"] = "morph" not in sent and "pose" in sent \
        and seen["left_out"] == f"Shape key {daz!r} is Daz's own morph: not sent"
    # named outright: refused by its own name, and nothing is written
    with tempfile.TemporaryDirectory() as out:
        try:
            exporter.plan_export(bpy.context, mesh, out, os.path.join(tmp, "named"), shape_keys=[daz], export_pose=False)
            seen["named"] = ""
        except exporter.ExportError_ as e:
            seen["named"] = str(e)
    checks["named_it_is_refused"] = seen["named"].startswith(f"{daz!r} is already a Daz morph of ")
    # the user's own key goes, also one whose name is what ours would be called
    mesh.shape_key_add(name="facs_bs_MouthUp_Down", from_mix=False).points[8].co.z += 0.01
    seen["own"] = said, sent = one_click(mesh, "Basis")
    checks["the_users_own_goes"] = sent.get("morph") == ["facs_bs_MouthUp_Down"]


def modes_kept(tmp, checks, info):
    mesh, arm = cube_to_send(tmp, "modes")
    mesh.shape_key_add(name="Smile", from_mix=False)
    keys = mesh.data.shape_keys.key_blocks
    exporter = module("exporter")

    def enter(obj, mode):
        for o in bpy.context.view_layer.objects.selected:
            o.select_set(False)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode=mode)
    seen = info["modes"] = {}
    for n, mode in enumerate(("SCULPT", "EDIT")):
        keys["Smile"].points[8].co.z += 0.01
        mesh.active_shape_key_index = keys.find("Smile")
        enter(mesh, mode)
        if mode == "EDIT":  # a change that is only in Edit mode's own mesh
            bm = bmesh.from_edit_mesh(mesh.data)
            bm.verts.ensure_lookup_table()
            bm.verts[3].co.x += 0.02
            bmesh.update_edit_mesh(mesh.data)
        said, sent = one_click(mesh)
        seen[mode] = [said.get("text"), sent, mesh.mode]
        checks[f"{mode.lower()}_goes_and_stays"] = sent.get("morph") == ["Smile"] and mesh.mode == mode
        # refused half-way: back in the mode as well
        real, exporter.plan_export = exporter.plan_export, lambda *_a, **_k: (_ for _ in ()).throw(OSError("planted"))
        try:
            said, sent = one_click(mesh)
        finally:
            exporter.plan_export = real
        seen[f"{mode} refused"] = [said.get("text"), sent, mesh.mode]
        checks[f"{mode.lower()}_stays_when_refused"] = "planted" in said.get("text", "") and not sent and mesh.mode == mode
        bpy.ops.object.mode_set(mode="OBJECT")
    checks["the_edit_went"] = abs(keys["Smile"].points[3].co.x - keys["Basis"].points[3].co.x - 0.02) < 1e-6 \
        and exporter.unsent_keys(mesh) == []
    # the sculpt on the Basis becomes a key: one undo step, made in Object mode, and the mode as it was
    mesh.active_shape_key_index = 0
    for points in (keys["Basis"].points, mesh.data.vertices, keys["Smile"].points):
        points[5].co.z += 0.03
    enter(mesh, "SCULPT")
    said, sent = one_click(mesh)
    seen["basis"] = [said.get("text"), sent, mesh.mode, [k.name for k in keys]]
    checks["basis_sculpt_goes_and_stays"] = len(sent.get("morph", [])) == 1 and mesh.mode == "SCULPT" and keys[-1].name == sent["morph"][0]
    bpy.ops.object.mode_set(mode="OBJECT")
    # posing: the mode is not touched at all
    enter(arm, "POSE")
    left = []
    told = lambda scene, *_a: left.append(arm.mode)  # noqa: E731
    bpy.app.handlers.depsgraph_update_post.append(told)
    try:
        said, sent = one_click(arm)
    finally:
        bpy.app.handlers.depsgraph_update_post.remove(told)
    seen["POSE"] = [said.get("text"), sent, arm.mode, left[:5]]
    checks["pose_mode_is_not_left"] = "pose" in sent and arm.mode == "POSE" and set(left) <= {"POSE"}


def dynamic_topology(tmp, checks, info):
    # it is off as soon as the mesh leaves Sculpt mode, and it is what the message is about (root plan item 143)
    mesh, _arm = cube_to_send(tmp, "dyntopo")
    mesh.shape_key_add(name="Smile", from_mix=False).points[8].co.z += 0.01
    mesh.active_shape_key_index = 0
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.mode_set(mode="SCULPT")
    before = one_click(mesh, "Smile")
    bpy.ops.sculpt.dynamic_topology_toggle()
    on = mesh.use_dynamic_topology_sculpting
    said, sent = one_click(mesh, "Smile")
    info["dyntopo"] = before, on, said, sent, mesh.mode, mesh.use_dynamic_topology_sculpting
    checks["without_dynamic_topology_it_goes"] = before[1].get("morph") == ["Smile"]
    checks["dynamic_topology_says_so"] = on and said["level"] == "ERROR" and not sent and \
        "uses Dynamic Topology sculpting" in said["text"] and mesh.mode == "SCULPT" and mesh.use_dynamic_topology_sculpting
    bpy.ops.object.mode_set(mode="OBJECT")


def figure_asked(tmp, checks, info):
    importer = fresh()
    me = bpy.data.meshes.new("Scarf")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    scarf = bpy.data.objects.new("Scarf", me)
    bpy.context.scene.collection.objects.link(scarf)
    seen = info["figure_asked"] = []

    def shown():
        bpy.context.view_layer.objects.active = scarf
        cls, op = dialog_of("DBB_OT_export_clothing", kind="clothing")
        names = drawn(cls, op)
        seen.append([names, op.figure, [i.name for i in op.figures], op.layout.labels])
        return seen[-1]
    names, _figure, _list, labels = shown()
    checks["none_is_said"] = "figure" not in names and any("No figure from Daz Studio" in t for t in labels)
    made = [imported(importer, os.path.join(tmp, f"asked-{n}"), p) for n, p in enumerate(
        (synth.cube_figure_package(shirt=True), synth.person_package()))][0]
    arm = made["armatures"]["CubeFigure"]
    person = next(o.name for o in bpy.data.objects if o.type == "ARMATURE" and o.name != arm)
    names, _figure, among, _labels = shown()
    checks["several_are_a_list_of_figures"] = "from figures" in names and sorted(among) == sorted([arm, person])
    bpy.data.objects.remove(bpy.data.objects[person])
    names, figure, among, labels = shown()
    checks["one_is_not_asked"] = "figure" not in names and figure == arm and among == [arm] and f"For {arm}" in labels


def second_figure(tmp, checks, info):
    fresh()
    link = module("link")
    folder = os.path.join(tmp, "twice")
    package.write_package(folder, *synth.person_package())
    request = {"manifest": os.path.join(folder, "manifest.json"), "options": {}}
    ok, _message, first = link.import_request(request)
    checks["the_first_says_nothing"] = ok and not any("already" in w for w in first)
    ok, _message, again = link.import_request(request)
    told = [w for w in again if "was in this scene already" in w]
    info["second_figure"] = again
    rigs = [o.name for o in bpy.data.objects if o.type == "ARMATURE"]
    checks["a_second_one_is_said"] = ok and len(told) == 1 and len(rigs) == 2 and all(r in told[0] for r in rigs) \
        and "Update the Old One" in told[0]  # test_figure_again_synth.py: the buttons, and where there are none
    # clothing sent alone, which joins the figure, makes no second one
    alone = os.path.join(tmp, "alone")
    package.write_package(alone, *synth.person_shirt_alone_package())
    ok, _message, warnings = link.import_request({"manifest": os.path.join(alone, "manifest.json"), "options": {}})
    checks["clothing_alone_is_no_second_figure"] = ok and not any("already" in w for w in warnings)


def window_with_a_view(_tmp, checks, info):
    fresh()
    link, listen, tools = module("link"), module("listen"), module("ai.tools")

    def window(temporary, *areas):
        return types.SimpleNamespace(screen=types.SimpleNamespace(is_temporary=temporary, areas=[
            types.SimpleNamespace(type=kind, width=w, height=h, regions=[types.SimpleNamespace(type="WINDOW")])
            for kind, w, h in areas]))

    images, small, large = window(False, ("IMAGE_EDITOR", 900, 900)), window(False, ("VIEW_3D", 300, 300)), \
        window(False, ("PROPERTIES", 200, 900), ("VIEW_3D", 800, 700))
    preferences = window(True, ("VIEW_3D", 2000, 2000))
    real, tried = tools.bpy, {}
    tools.bpy = types.SimpleNamespace(app=types.SimpleNamespace(background=False), context=types.SimpleNamespace(
        window_manager=types.SimpleNamespace(windows=[images, preferences, small, large])))
    try:
        tried["found"] = tools.override()
    finally:
        tools.bpy = real
    checks["largest_view_of_all_windows"] = tried["found"].get("window") is large
    # the import runs in that window: link asks the same function, and has none of its own
    asked, real_override = [], tools.override
    tools.override = lambda: asked.append(1) or real_override()
    try:
        link.import_request({"manifest": os.path.join(_tmp, "missing", "manifest.json"), "options": {}})
    finally:
        tools.override = real_override
    info["window"] = {"asked": len(asked), "own": hasattr(link, "_window_override"), "listen": hasattr(listen, "tools")}
    checks["import_asks_for_that_window"] = bool(asked) and not hasattr(link, "_window_override")


def shared_mesh_material(_tmp, checks, info):
    fresh()
    edit = module("ai.edit")

    def three(prefix, slots=0):
        me = bpy.data.meshes.new(prefix)
        me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        for _ in range(slots):
            me.materials.append(None)
        for n in "ABC":
            bpy.context.scene.collection.objects.link(bpy.data.objects.new(prefix + n, me))
        return me

    def run(me, material, **more):
        return edit.set_material(types.SimpleNamespace(arguments=dict(
            {"material": material, "objects": [o.name for o in bpy.data.objects if o.data == me]}, **more)))

    me = three("Shared")
    reply = str(run(me, "Red", base_color=[1, 0, 0]))
    info["shared_mesh"] = {"slots": [m and m.name for m in me.materials], "reply": reply[:600]}
    checks["one_slot_on_a_shared_mesh"] = [m and m.name for m in me.materials] == ["Red"]
    checks["every_object_reported"] = all(f'"SharedA' .replace("A", n) in reply for n in "ABC")
    # a failure after the slot was added takes just that slot back
    bad = three("Bad")
    real = edit.done
    calls = []

    class Refusing:
        """The last object of the plan: its data takes the material, then something fails."""
        name, type, data = "Bad!", "MESH", bad

        @property
        def material_slots(self):
            calls.append(1)
            raise RuntimeError("planted failure")

    plan = edit.material_slots
    edit.material_slots = lambda scene, a: plan(scene, a) + [(Refusing(), 0)]
    try:
        run(bad, "Blue")
        checks["planted_failure_reached"] = False
    except RuntimeError:
        checks["planted_failure_reached"] = bool(calls)
    finally:
        edit.material_slots, edit.done = plan, real
    checks["failure_takes_its_slot_back"] = len(bad.materials) == 0 and "Blue" not in bpy.data.materials
    one = three("One", slots=1)
    run(one, "Green")
    checks["an_empty_slot_is_used"] = [m and m.name for m in one.materials] == ["Green"]


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for step in (warnings_shown, rigify_selected, daz_key_active, refused_or_asked, not_remembered, window_with_a_view,
                     shared_mesh_material, several_keys, clothing_folded, second_figure, import_dialog, folders_folded,
                     keys_at_once, daz_names_kept, modes_kept, dynamic_topology,
                     figure_asked):
            try:
                step(tmp, checks, info)
            except Exception:
                info[step.__name__ + "_error"] = traceback.format_exc()
                checks[step.__name__ + "_ran"] = False
    _ext.finish(args, checks, info)


main()
