# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tool export_to_daz told nothing but "send my changes" (rule B14 of spec/SERVER.md, root plan item 148), on
generated data.

1. With nothing named it sends what Send to Daz in the sidebar sends, and says what went and what stayed and why. Calls
   that write out `pose: false` and other defaults name nothing either. Twice in a row works: the files the figure saved
   itself are replaced and listed.
2. Another project's file of the same name stays as it is, to the byte, and a call that names something still needs
   `replace` for the figure's own.
3. What is sculpted on the Basis goes as the shape key the sidebar makes of it; a call that is refused leaves it alone.
4. Without `content_dir` it saves where the sidebar does, and says where that is and who chose it; without a usable
   folder it writes nothing and says how to get one.
5. It works in every mode, as the sidebar's button does; a call that names something needs Object Mode.
6. With a camera active the selected cameras go, as from the sidebar. What was made in Blender, a light or nothing at all
   is no guess: the refusal says what to name.
7. A package that Daz Studio did not load counts as not sent once the server says so (rule S18, root plan item 157): the
   next call sends the same again, a sculpt that was there before counts with the shape it has there, and only packages
   written since the file was opened are known.
8. What stays because of Dynamic Topology, which only Sculpt Mode tells of, is said with that reason.

Run: cargo xtask blender-run --version all tests/blender/test_ai_send_changes_synth.py
No Daz content involved (crates/dbb-synth); the content directories are temporary folders.
"""

import importlib
import json
import os
import re
import sys
import tempfile
import traceback
from types import SimpleNamespace

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

# what a model writes out that means to leave them out (their defaults, and pose, which has none any more)
DEFAULTS = {"pose": False, "bake_detail": False, "map_size": 2048, "animation": False, "projection": "figure",
            "save_clothing": True, "smoothing": True, "face_groups": "figure", "content_type": "Follower/Wardrobe",
            "save_props": False, "replace": False}


POSE = ("pose", "Cube_Figure_pose")


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def prefs():
    return bpy.context.preferences.addons[_ext.MODULE].preferences


def activate(obj):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    if obj is not None:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def call(**a):
    return json.loads(module("ai.transfer").export_to_daz(SimpleNamespace(arguments=a))[0]["text"])


def refusal(**a):
    try:
        call(**a)
    except module("ai").ToolError as e:
        return e.code, str(e)
    return None, ""


def key_of(mesh, name, vertex=8, by=0.02, value=1.0):
    if mesh.data.shape_keys is None:
        mesh.shape_key_add(name="Basis", from_mix=False)
    key = mesh.shape_key_add(name=name, from_mix=False)
    key.points[vertex].co.z += by
    key.value = value
    return key


def files_under(folder):
    """{path: content} of what is under `folder`."""
    out = {}
    for d, _, names in os.walk(folder):
        for n in names:
            with open(os.path.join(d, n), "rb") as f:
                out[os.path.relpath(os.path.join(d, n), folder).replace("\\", "/")] = f.read()
    return out


class Daz:
    """A figure from Daz Studio in an empty scene; `lib` is the content directory its package names."""

    def __init__(self, tmp, content_dirs=("library",)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        self.home = tempfile.mkdtemp(dir=tmp)
        self.lib = os.path.join(self.home, "library")
        os.makedirs(self.lib)
        manifest, records = synth.cube_figure_package()
        manifest["content_dirs"] = [os.path.join(self.home, d).replace("\\", "/") for d in content_dirs]
        self.load(importer, manifest, records)

    def load(self, importer, manifest, records):
        self.src = os.path.join(self.home, "from-daz")
        package.write_package(self.src, manifest, records)
        r = importer.import_package(self.src, bpy.context)
        self.mesh = bpy.data.objects[r["objects"]["CubeFigure"]["object"]]
        self.arm = bpy.data.objects[r["armatures"]["CubeFigure"]]
        self.arm.data.pose_position = "POSE"
        activate(self.mesh)


def kinds(result):
    return sorted((a["type"], a["name"]) for a in result["assets"])


def nothing_named(tmp, checks, info):
    d = Daz(tmp)
    key_of(d.mesh, "Smile", value=0.5)
    key_of(d.mesh, "Draft", vertex=9).mute = True
    first = call()
    info["first"] = first
    checks["changed_keys_and_the_pose"] = kinds(first) == [("morph", "Smile"), POSE] and \
        first["kind"] == "figure" and first["object"] == d.mesh.name
    checks["says_what_went"] = first["sent"] == {"shape_keys": ["Smile"], "pose": True, "sculpted_detail": False}
    checks["and_what_stayed"] = first["not_sent"] == ["Not sent, as they are muted: Draft"]
    checks["the_first_replaces_nothing"] = first["replaced"] == [] and first["replaced_total"] == 0

    # at once again: only the pose is news, and the key is there already
    second = call()
    info["second"] = second
    checks["twice_in_a_row"] = kinds(second) == [POSE] and second["sent"]["shape_keys"] == []
    checks["lists_what_it_replaced"] = len(second["replaced"]) == 1 and second["replaced"][0].endswith("Cube_Figure_pose.duf")
    checks["names_what_was_sent_before"] = any(
        "Smile" in s and "Sent before" in s and "shape_keys" in s for s in second["not_sent"])

    # changed since: goes again, over its own file, with every default written out and from the armature
    d.mesh.data.shape_keys.key_blocks["Smile"].points[8].co.z += 0.01
    activate(d.arm)
    third = call(**DEFAULTS)
    info["third"] = third
    checks["defaults_name_nothing"] = kinds(third) == [("morph", "Smile"), POSE]
    checks["its_own_morph_replaced"] = sorted(os.path.basename(p) for p in third["replaced"]) == [
        "Cube_Figure_pose.duf", "Smile.dsf"]

    # a call that names something is as it was: its own files need `replace`, and nothing else goes along
    code, text = refusal(pose=True)
    checks["named_needs_replace"] = code == "invalid_arguments" and "replace: true" in text
    named = call(pose=True, replace=True)
    checks["named_has_no_list"] = "sent" not in named and "not_sent" not in named and kinds(named) == [
        POSE]
    d.mesh.data.shape_keys.key_blocks["Smile"].points[8].co.z += 0.01
    checks["a_name_is_no_choice"] = kinds(call(pose_name="Bow"))[1] == ("pose", "Bow")

    # nothing of the scene changed
    checks["the_scene_stays"] = [k.name for k in d.mesh.data.shape_keys.key_blocks[-2:]] == ["Smile", "Draft"]


def others(tmp, checks, info):
    """Two projects with one content directory."""
    one = Daz(tmp)
    lib = one.lib
    key_of(one.mesh, "Smile")
    call(content_dir=lib)
    before = files_under(lib)
    two = Daz(tmp)
    key_of(two.mesh, "Smile", by=0.05)
    got = [call(content_dir=lib) for _ in range(2)]
    after = files_under(lib)
    info["others"] = got, sorted(after)
    checks["others_stay_to_the_byte"] = len(before) == 2 and {p: b for p, b in after.items() if p in before} == before
    checks["next_to_theirs"] = sorted(os.path.basename(p) for p in after if p not in before) == [
        "Cube_Figure_pose_2.duf", "Smile_2.dsf"]
    checks["only_its_own_is_replaced"] = got[0]["replaced"] == [] and [os.path.basename(p) for p in got[1]["replaced"]] == [
        "Cube_Figure_pose_2.duf"]


def basis(tmp, checks, info):
    d = Daz(tmp)
    keys = d.mesh.data.shape_keys
    if keys is not None:
        keys.reference_key.points[8].co.z += 0.03
    d.mesh.data.vertices[8].co.z += 0.03
    d.mesh.data.update()
    was = [tuple(v.co) for v in d.mesh.data.vertices]
    names = [k.name for k in keys.key_blocks] if keys else []
    # refused: it is as it was
    code, text = refusal(content_dir=d.lib, folder=os.path.join(d.lib, "inside"))
    here = d.mesh.data.shape_keys
    checks["refused_leaves_the_basis"] = code == "invalid_arguments" and "inside the content directory" in text and \
        [tuple(v.co) for v in d.mesh.data.vertices] == was and ([k.name for k in here.key_blocks] if here else []) == names
    # named: the Basis is left alone, as before, and that is said
    named = call(pose=True, pose_name="Alone")
    checks["named_leaves_it"] = any("sculpted on its Basis is not sent" in w for w in named["warnings"]) and \
        [tuple(v.co) for v in d.mesh.data.vertices] == was
    got = call()
    info["basis"] = got
    checks["basis_goes_as_a_key"] = ("morph", "Sculpt") in kinds(got) and got["sent"]["shape_keys"] == ["Sculpt"]
    checks["and_is_one_now"] = d.mesh.data.shape_keys.key_blocks[-1].name == "Sculpt" and any(
        "what was sculpted on the Basis is the shape key 'Sculpt' now" in w for w in got["warnings"]) and not any(
        "is not sent" in w for w in got["warnings"])
    checks["not_twice"] = kinds(call()) == [POSE]


def sculpt_up(mesh, modifier, by=0.02):
    """Every point of the Multiresolution modifier `modifier`'s top level moved up, as sculpted there."""
    shown = [m.show_viewport for m in mesh.modifiers]
    for m in mesh.modifiers:
        m.show_viewport = m == modifier
    modifier.levels = modifier.total_levels
    bpy.context.view_layer.update()
    ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    target = bpy.data.objects.new("target", bpy.data.meshes.new_from_object(ev))
    bpy.context.scene.collection.objects.link(target)
    for v in target.data.vertices:
        v.co.z += by
    with bpy.context.temp_override(object=mesh, active_object=mesh, selected_objects=[mesh, target],
                                   selected_editable_objects=[mesh, target]):
        bpy.ops.object.multires_reshape(modifier=modifier.name)
    bpy.data.objects.remove(target)
    for m, was in zip(mesh.modifiers, shown):
        m.show_viewport = was


def detail(tmp, checks, info):
    """A Multiresolution modifier of the user's own is there to sculpt on: its detail goes as displacement maps."""
    d = Daz(tmp)
    m = d.mesh.modifiers.new("Detail", "MULTIRES")
    bpy.ops.object.multires_subdivide(modifier=m.name, mode="CATMULL_CLARK")
    plain = call(map_size=512)
    sculpt_up(d.mesh, m)
    got = call(map_size=512)
    info["detail"] = [{k: r.get(k) for k in ("sent", "bake", "assets", "warnings", "not_sent")} for r in (plain, got)]
    checks["no_detail_no_map"] = plain["sent"]["sculpted_detail"] is False and plain["bake"]["maps"] == 0
    checks["detail_goes"] = got["sent"]["sculpted_detail"] is True and got["bake"]["maps"] >= 1 and got["bake"]["size"] == 512


def animated(tmp, checks, info):
    d = Daz(tmp)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 10
    bone = d.arm.pose.bones[0]
    bone.rotation_mode = "XYZ"
    for frame, angle in ((1, 0.0), (10, 0.5)):
        bone.rotation_euler.x = angle
        bone.keyframe_insert("rotation_euler", frame=frame)
    got = call()
    info["animated"] = got["not_sent"]
    checks["says_the_animation_stays"] = any("animation: true" in s and "pose: true" in s for s in got["not_sent"])
    code, text = refusal(animation=True)
    checks["animation_alone_as_before"] = code == "invalid_arguments" and "give pose: true too" in text


def in_every_mode(tmp, checks, info):
    """The user sculpts, edits or poses when they ask for it: what was edited just now goes, and the mode stays."""
    d = Daz(tmp)
    key_of(d.mesh, "Smile")
    call()
    d.mesh.active_shape_key_index = len(d.mesh.data.shape_keys.key_blocks) - 1
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(d.mesh.data)
    bm.verts.ensure_lookup_table()
    bm.verts[8].co.z += 0.01  # in the edit mesh only
    got = [(kinds(call()), bpy.context.mode)]
    bpy.ops.object.mode_set(mode="SCULPT")
    got.append((kinds(call()), bpy.context.mode))
    bpy.ops.object.mode_set(mode="OBJECT")
    activate(d.arm)
    bpy.ops.object.mode_set(mode="POSE")
    got.append((kinds(call()), bpy.context.mode))
    info["modes"] = got
    checks["edits_go_from_edit_mode"] = got[0] == ([("morph", "Smile"), POSE], "EDIT_MESH")
    checks["and_from_the_others"] = got[1:] == [([POSE], "SCULPT"), ([POSE], "POSE")]
    code, text = refusal(pose=True, replace=True)
    checks["named_needs_object_mode"] = code == "failed" and "Object Mode" in text
    bpy.ops.object.mode_set(mode="OBJECT")


def folders(tmp, checks, info):
    d = Daz(tmp, content_dirs=("gone", "library"))
    key_of(d.mesh, "Smile")
    got = call()
    slashes = lambda p: p.replace("\\", "/")  # noqa: E731
    checks["the_packages_folder"] = got["content_dir"] == slashes(d.lib) and got["content_dir_from"] == \
        "the figure's package from Daz Studio" and os.path.isfile(os.path.join(d.lib, got["replaced"][0] if got["replaced"]
                                                                               else got["assets"][0]["file"]))
    chosen = os.path.join(d.home, "chosen")
    os.makedirs(chosen)
    prefs().content_dir = chosen + os.sep
    got = call(shape_keys=["Smile"])  # not only when nothing is named
    checks["the_preferences_first"] = got["content_dir"] == slashes(chosen) and got["content_dir_from"] == \
        "Blender's preferences" and [os.path.basename(p) for p in files_under(chosen)] == ["Smile.dsf"]
    got = call(shape_keys=["Smile"], content_dir=d.lib, replace=True)
    checks["the_calls_own_wins"] = (got["content_dir"], got["content_dir_from"]) == (slashes(d.lib), "this call")
    checks["the_preferences_stay"] = prefs().content_dir == chosen + os.sep

    # clothing and props that are saved go to the same place
    d.arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    for name in ("Skirt", "Crate"):
        _props.block(name, (0.1, 0.1, 0.1), (), (0,) * 6)
    worn = call(object="Skirt", figure=d.arm.name)
    prop = call(props=["Crate"], save_props=True, folder=os.path.join(d.home, "prop"))
    loose = call(props=["Crate"], folder=os.path.join(d.home, "loose"))
    info["saved"] = worn, prop, loose
    checks["clothing_and_props_too"] = all(
        r["content_dir"] == slashes(chosen) and r["content_dir_from"] == "Blender's preferences" and
        os.path.isfile(os.path.join(chosen, r["assets"][0]["file"])) for r in (prop,)) and worn["content_dir"] == slashes(chosen)
    checks["what_is_not_saved_has_no_folder"] = loose["content_dir"] is None and "content_dir_from" not in loose

    # a folder in the preferences that is not there, and none at all: nothing is written anywhere
    packages = os.path.join(d.src, "to-daz")
    d.arm.data.pose_position = "POSE"
    before = files_under(d.home)
    prefs().content_dir = os.path.join(d.home, "missing")
    code, text = refusal()
    info["missing"] = text
    checks["a_missing_one_is_said"] = code == "invalid_arguments" and "missing" in text and "preferences" in text
    prefs().content_dir = ""
    d.mesh["dbb_content_dirs"] = json.dumps([os.path.join(d.home, "gone")])
    code, text = refusal()
    info["none"] = text
    checks["none_says_how_to_get_one"] = code == "invalid_arguments" and all(
        w in text for w in ("content_dir", "get_app_info", "Daz Content Directory", "nothing was written"))
    checks["nothing_was_written"] = files_under(d.home) == before and os.path.isdir(packages)


def not_guessed(tmp, checks, info):
    d = Daz(tmp)
    crate = _props.block("Crate", (0.1, 0.1, 0.1), (), (0,) * 6)
    got = call()
    info["beside"] = got["not_sent"]
    checks["names_what_was_made_here"] = any("Crate" in s and "props" in s and "figure" in s for s in got["not_sent"])
    crate.hide_set(True)
    checks["not_what_is_hidden"] = not any("Crate" in s for s in call()["not_sent"])
    crate.hide_set(False)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    light = bpy.data.objects.new("Lamp", bpy.data.lights.new("Lamp", "POINT"))
    for o in (cam, light):
        bpy.context.scene.collection.objects.link(o)
    said = {}
    before = files_under(d.home)
    for name, obj in (("mesh", crate), ("light", light), ("nothing", None)):
        activate(obj)
        said[name] = refusal()
    said["by_name"] = refusal(object="Crate")
    info["refused"] = said
    checks["all_refused"] = {c for c, _ in said.values()} == {"invalid_arguments"} and files_under(d.home) == before
    checks["a_mesh_from_here"] = all(re.search(r"made in Blender.*figure.*props", said[k][1]) for k in ("mesh", "by_name"))
    checks["says_which_figure"] = all(f"'{d.arm.name}'" in said[k][1] for k in ("mesh", "light", "nothing"))
    activate(cam)
    alone = [call(), call()]
    info["camera"] = alone
    checks["a_camera_goes_alone"] = all(
        r["kind"] == "cameras" and r["sent"] == {"cameras": ["Cam"]} and r["content_dir"] is None and
        [c["label"] for c in r["cameras"]] == ["Cam"] and f"'{d.arm.name}'" in r["not_sent"][0] and
        os.path.isfile(r["manifest"]) for r in alone) and alone[0]["folder"] != alone[1]["folder"]
    activate(d.mesh)
    cam.select_set(True)
    along = call()
    checks["selected_cameras_go_along"] = along["kind"] == "figure" and along["sent"]["cameras"] == ["Cam"]
    cam.select_set(False)
    checks["the_figure_by_name"] = kinds(call(object=d.arm.name)) == [POSE]


def not_loaded(tmp, checks, info):
    sent, transfer = module("sent"), module("ai.transfer")

    def told(result):
        try:
            return json.loads(transfer.package_not_loaded(SimpleNamespace(arguments={
                "manifest": os.path.normpath(result["manifest"])}))[0]["text"])  # the same file, written another way
        except module("ai").ToolError as e:
            return e.code

    d = Daz(tmp)
    key_of(d.mesh, "Smile", value=0.5)
    before = sent.marks(bpy.data.objects)
    first = call()
    noted = sent.marks(bpy.data.objects)
    said = [told(first)]
    checks["what_did_not_arrive_is_not_noted"] = noted != before and said[0]["taken_back"] >= 1 and \
        sent.marks(bpy.data.objects) == before
    said.append(told(first))
    checks["once"] = said[1] == "invalid_arguments"
    checks["and_goes_again"] = kinds(call()) == [("morph", "Smile"), POSE]

    # that one arrived; the sculpt changed since does not
    before = sent.marks(bpy.data.objects)
    d.mesh.data.shape_keys.key_blocks["Smile"].points[8].co.z += 0.01
    said.append(told(call()))
    checks["what_was_there_before_still_is"] = said[2]["taken_back"] >= 1 and sent.marks(bpy.data.objects) == before
    checks["the_change_goes_again"] = kinds(call()) == [("morph", "Smile"), POSE] and kinds(call()) == [POSE]

    # a prop is noted too, clothing is not
    d.arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    for name in ("Skirt", "Crate"):
        _props.block(name, (0.1, 0.1, 0.1), (), (0,) * 6)
    crate = bpy.data.objects["Crate"]
    prop = call(props=["Crate"], folder=os.path.join(d.home, "prop"))
    was = module("props").sent_before([crate])
    said += [told(prop), told(call(object="Skirt", figure=d.arm.name))]
    checks["a_prop_too"] = was != [] and said[3] == {"taken_back": 1} and module("props").sent_before([crate]) == []
    checks["nothing_noted_nothing_taken_back"] = said[4] == {"taken_back": 0}

    d.arm.data.pose_position = "POSE"
    activate(d.mesh)
    last = call()
    path = os.path.join(d.home, "scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    said.append(told(last))
    checks["another_file_knows_none"] = said[5] == "invalid_arguments"
    info["not_loaded"] = said


def dynamic_topology(tmp, checks, info):
    d = Daz(tmp)
    key_of(d.mesh, "Smile")
    d.mesh.active_shape_key_index = 0
    bpy.ops.object.mode_set(mode="SCULPT")
    without = call()
    bpy.ops.object.mode_set(mode="OBJECT")
    d.mesh.data.shape_keys.key_blocks["Smile"].points[8].co.z += 0.01
    bpy.ops.object.mode_set(mode="SCULPT")
    bpy.ops.sculpt.dynamic_topology_toggle()
    on = d.mesh.use_dynamic_topology_sculpting
    got = call()
    info["dynamic_topology"] = on, without["not_sent"], got["not_sent"], got["assets"], bpy.context.mode
    checks["the_sculpt_stays_and_the_pose_goes"] = on and kinds(without) == [("morph", "Smile"), POSE] and \
        kinds(got) == [POSE] and bpy.context.mode == "SCULPT"
    checks["dynamic_topology_is_named"] = f"{d.mesh.name} uses Dynamic Topology sculpting" in " ".join(got["not_sent"])
    checks["only_when_it_is_on"] = "Dynamic Topology" not in " ".join(without["not_sent"])
    bpy.ops.object.mode_set(mode="OBJECT")


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for step in (nothing_named, others, basis, detail, animated, in_every_mode, folders, not_guessed, not_loaded,
                     dynamic_topology):
            try:
                step(tmp, checks, info)
            except Exception:
                info[step.__name__ + "_error"] = traceback.format_exc()
                checks[step.__name__ + "_ran"] = False
        bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
