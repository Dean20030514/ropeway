# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Fewer steps to send something again (root plan item 147), on generated data.

1. Clothing that went to Daz Studio once goes at the next click without the dialog, the way it went the last time; the
   dialog moves to "Send with Options..." and starts from those choices. It is asked again where the last choices may not
   be meant: for a copy of the mesh, for another figure, when the figure is gone, with several meshes selected, when it
   went as a prop since, when there is no folder to save in, and when it never reached Daz Studio.
2. Sent at the figure's rest pose, it goes so again, and the figure is shown as before.
3. One click sends the current frame only: where the figure, its Rigify rig or a camera that goes along moves between the
   scene's first and last frame, the result says so, and nowhere else.

Run: cargo xtask blender-run --version all tests/blender/test_send_again_synth.py
No Daz content involved (crates/dbb-synth); the mailbox is a temporary folder.
"""

import importlib
import json
import os
import sys
import tempfile
import traceback

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _layout import dialog_of, drawn  # noqa: E402
from dbb_format import package  # noqa: E402

SEND, CLOTHING, AT_REST = ("export_scene.dbb_send_to_daz", "export_scene.dbb_clothing_to_daz",
                           "export_scene.dbb_clothing_at_rest")
STILL = "Only this frame went; for the animation: Send with Options... > Animation"
# none of them what the dialog has at first
CHOICES = {"projection": "dress_loose", "smoothing_type": "generic", "smoothing_iterations": 7, "collide": False,
           "keep_face_groups": True, "content_type": "Follower/Wardrobe/Skirt"}


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def fresh(tmp):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    content = os.path.join(tmp, "content")
    os.makedirs(content, exist_ok=True)
    prefs().content_dir = content
    return importer


def prefs():
    return bpy.context.preferences.addons[_ext.MODULE].preferences


def imported(importer, tmp, made):
    """(the body, the armature) of the package's first figure"""
    folder = tempfile.mkdtemp(dir=tmp)
    package.write_package(folder, *made)
    r = importer.import_package(folder, bpy.context)
    rid, arm = next(iter(r["armatures"].items()))
    return bpy.data.objects[r["objects"][rid]["object"]], bpy.data.objects[arm]


def activate(obj, *others):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in (*others, obj):
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj


def scarf(name="Scarf"):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def panel():
    return drawn(module("daz").DBB_PT_link, bpy.context)


def click(idname=SEND, answer=("pending", "It waits."), **options):
    """The operator run as its button runs it: {"asked": the dialogs it opened, "assets": of the package that went, "text":
    what it said last}. `answer`: what link.send_to_daz gives, or raises."""
    daz, link = module("daz"), module("link")
    out = {"asked": [], "assets": [], "text": "", "done": ""}
    real = daz._run, daz._say, link.send_to_daz

    def run(op, export, *how, **values):
        if how[0] == "INVOKE_DEFAULT":  # a dialog, which nobody can answer here
            out["asked"].append(export.idname())
            return {"FINISHED"}
        return real[0](op, export, *how, **values)

    def say(op, level, text, warnings=(), notes=()):
        out["text"] = text
        real[1](op, level, text, warnings, notes)

    def send(_root, manifest, **_k):
        if isinstance(answer, Exception):
            raise answer
        with open(manifest, encoding="utf-8") as f:
            out["assets"] = json.load(f)["assets"]
        return answer
    daz._run, daz._say, link.send_to_daz = run, say, send
    try:
        out["done"] = next(iter(getattr(bpy.ops.export_scene, idname.split(".")[1])("EXEC_DEFAULT", **options)))
    except RuntimeError as e:
        out["done"] = str(e)
    finally:
        daz._run, daz._say, link.send_to_daz = real
    return out


def how_it_went(result):
    """What the package says of its one piece of clothing, without what is new each time."""
    asset = dict(result["assets"][0]) if len(result["assets"]) == 1 else {}
    asset.pop("path", None)
    return asset


def accept(tmp, arm, **more):
    """The OK of the clothing dialog"""
    return click(CLOTHING, kind="clothing", figure=arm.name, content_dir=prefs().content_dir,
                 package_dir=os.path.join(tmp, "chosen"), **{**CHOICES, **more})


ASKS = ["EXPORT_SCENE_OT_dbb_clothing_to_daz"]


def goes_again(tmp, checks, info):
    importer = fresh(tmp)
    _body, arm = imported(importer, tmp, synth.cube_figure_package())
    arm.data.pose_position = "REST"  # it came with a pose
    mesh = scarf()
    activate(mesh)
    first = click()
    before = panel().buttons
    checks["the_first_time_it_asks"] = first["asked"] == ASKS and not first["assets"] and CLOTHING not in before
    went = accept(tmp, arm)
    again = click()
    info["again"] = [went, again]
    checks["the_second_time_no_dialog"] = again["asked"] == [] and again["done"] == "FINISHED"
    checks["the_same_way"] = how_it_went(again) == how_it_went(went) and [how_it_went(went).get(k) for k in (
        "content_type", "projection", "face_groups")] == ["Follower/Wardrobe/Skirt", "dress_loose", "blender"] and \
        how_it_went(went)["smoothing"]["iterations"] == 7
    shown = panel()
    checks["options_are_a_button_now"] = shown.buttons.get(CLOTHING) == "Send with Options..."
    checks["says_where_it_goes"] = f"Saves into {prefs().content_dir}" in shown.labels
    _cls, op = dialog_of(module("daz").DBB_OT_export_clothing)
    starts = {n: getattr(op, n) for n in ("kind", "figure", *CHOICES)}
    info["dialog"] = starts
    checks["the_dialog_starts_from_them"] = starts == {"kind": "clothing", "figure": arm.name, **CHOICES}
    _cls, op = dialog_of(module("daz").DBB_OT_export_clothing, content_type="Follower/Wardrobe/Dress")
    checks["the_caller_goes_first"] = op.content_type == "Follower/Wardrobe/Dress" and op.projection == "dress_loose"
    # what was changed there counts from then on, and is not what the next new mesh gets
    accept(tmp, arm, content_type="Follower/Wardrobe/Dress", save_asset=False)
    other = click()
    checks["the_last_choices_count"] = other["asked"] == [] and \
        [how_it_went(other).get(k) for k in ("content_type", "saved_path")] == ["Follower/Wardrobe/Dress", None]
    checks["nothing_is_saved_then"] = not any("Saves into" in t for t in panel().labels)
    # the names of the two may change
    accept(tmp, arm)
    arm.name = "Renamed"
    checks["the_figure_may_be_renamed"] = click()["asked"] == [] and panel().buttons.get(CLOTHING) is not None
    # opened again, the file still knows it
    path = os.path.join(tmp, "saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    prefs().content_dir = os.path.join(tmp, "content")
    activate(bpy.data.objects["Scarf"])
    checks["after_opening_the_file"] = click()["asked"] == []


def asks_again(tmp, checks, info):
    importer = fresh(tmp)
    _body, arm = imported(importer, tmp, synth.cube_figure_package())
    arm.data.pose_position = "REST"
    mesh = scarf()
    activate(mesh)
    link = module("link")
    seen = info["asks"] = {}

    def asks(name):
        seen[name] = click()["asked"], CLOTHING in panel().buttons
        checks[f"asks_{name}"] = seen[name] == (ASKS, False)

    # what Daz Studio never got is no last time
    accept(tmp, arm, answer=OSError("planted"))
    asks("after_a_send_that_failed")
    accept(tmp, arm)
    checks["then_it_goes"] = click()["asked"] == []
    link.show_message("")

    copy = mesh.copy()
    copy.data = mesh.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    activate(copy)
    asks("for_a_copy")
    activate(mesh, copy)
    asks("with_two_selected")
    activate(mesh)
    checks["the_original_goes"] = click()["asked"] == []

    prefs().content_dir = os.path.join(tmp, "gone")
    checks["asks_without_a_folder"] = click()["asked"] == ASKS
    prefs().content_dir = os.path.join(tmp, "content")

    # another figure: not while the mesh alone is selected, but when it holds the mesh or is selected too
    _body, person = imported(importer, tmp, synth.person_package())
    activate(mesh)
    checks["another_figure_in_the_scene_is_no_matter"] = click()["asked"] == []
    activate(mesh, person)
    asks("for_another_figure_selected")
    mesh.parent = person
    activate(mesh)
    asks("for_another_figure_that_holds_it")
    mesh.parent = arm
    checks["held_by_its_own_it_goes"] = click()["asked"] == []
    mesh.parent = None

    click(CLOTHING, kind="prop", package_dir=os.path.join(tmp, "prop"), answer=OSError("planted"))
    checks["a_prop_that_did_not_go_changes_nothing"] = click()["asked"] == []
    went = click(CLOTHING, kind="prop", package_dir=os.path.join(tmp, "prop"))
    info["as_a_prop"] = went
    asks("after_it_went_as_a_prop")
    accept(tmp, arm)
    checks["and_as_clothing_since"] = click()["asked"] == []
    for o in [*arm.children, arm]:
        bpy.data.objects.remove(o)
    asks("when_the_figure_is_gone")


def at_rest_again(tmp, checks, info):
    importer = fresh(tmp)
    body, arm = imported(importer, tmp, synth.person_package())
    mesh = scarf("Shirt")
    bone = arm.pose.bones["l_upperarm"]
    bone.rotation_mode = "XYZ"
    bone.rotation_euler.x = 0.9
    activate(mesh)
    posed = accept(tmp, arm)
    checks["posed_it_is_refused"] = "is posed" in posed["text"] and not posed["assets"]
    checks["refused_it_asks_again"] = click()["asked"] == ASKS
    accept(tmp, arm)
    went = click(AT_REST)
    module("link").no_message()
    states, clothing = [], module("clothing")
    real = clothing.export_clothing

    def export(*args, **options):
        states.append(arm.data.pose_position)
        return real(*args, **options)
    clothing.export_clothing = export
    try:
        again = click()
    finally:
        clothing.export_clothing = real
    info["at_rest"] = [posed, went, again, states]
    checks["at_rest_again_with_one_click"] = again["asked"] == [] and again["done"] == "FINISHED" and \
        how_it_went(again) == how_it_went(went) != {}
    checks["the_figure_is_shown_as_before"] = states == ["REST"] and arm.data.pose_position == "POSE" and \
        abs(bone.rotation_euler.x - 0.9) < 1e-6
    # sent from the dialog while the figure stands at rest, the next pose is refused as ever
    bone.rotation_euler.x = 0.0
    accept(tmp, arm)
    bone.rotation_euler.x = 0.9
    checks["not_at_rest_unless_it_was"] = "is posed" in click()["text"]
    checks["and_the_button_is_there"] = AT_REST in panel().buttons


def key(obj, path, values, index=-1):
    """`obj`'s property `path` keyed: {frame: value}"""
    for frame, value in values.items():
        name = path.rsplit(".", 1)
        holder = obj.path_resolve(name[0]) if len(name) > 1 else obj
        if index >= 0:
            getattr(holder, name[-1])[index] = value
        elif path.startswith("["):
            holder[path[2:-2]] = value
        else:
            setattr(holder, name[-1], value)
        obj.keyframe_insert(path, index=index, frame=frame)


def stayed_behind(tmp, checks, info):
    said = info["still"] = {}

    def says(name, wanted, obj, *others):
        activate(obj, *others)
        went = click()
        said[name] = went["text"]
        checks[f"{'says' if wanted else 'quiet'}_{name}"] = went["done"] == "FINISHED" and \
            went["text"].count(STILL) == (1 if wanted else 0) and went["text"].endswith(". It waits.")

    def person():
        body, arm = imported(fresh(tmp), tmp, synth.person_package())
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end, scene.frame_current = 1, 10, 1
        for pb in arm.pose.bones:
            pb.rotation_mode = "XYZ"
        return body, arm

    arm_path = 'pose.bones["l_upperarm"].rotation_euler'
    body, arm = person()
    says("of_a_figure_without_keys", False, body)
    key(arm, arm_path, {1: 0.5, 6: 0.5}, 2)
    says("of_keys_that_change_nothing", False, body)
    key(arm, arm_path, {6: 0.9}, 2)
    says("of_a_moving_bone", True, body)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 6, 20
    says("of_moves_before_the_range", False, body)
    bpy.context.scene.use_preview_range = True
    bpy.context.scene.frame_preview_start, bpy.context.scene.frame_preview_end = 1, 4
    says("of_moves_in_the_preview_range", True, body)
    bpy.context.scene.use_preview_range = False
    bpy.context.scene.frame_start = 1
    curve = next(fc for fc in module("rigify_rig").all_curves(arm) if fc.data_path == arm_path)
    curve.mute = True
    says("of_a_muted_curve", False, body)
    curve.mute = False
    # the same keys played by an NLA strip, and by one that is muted
    action, slot = arm.animation_data.action, arm.animation_data.action_slot
    track = arm.animation_data.nla_tracks.new()
    strip = track.strips.new("Turn", 1, action)
    strip.action_slot = slot
    arm.animation_data.action = None
    says("of_an_nla_strip", True, body)
    track.mute = True
    says("of_a_muted_nla_track", False, body)

    body, arm = person()
    key(arm, "location", {1: 0.0, 10: 0.4}, 0)
    says("of_a_figure_that_walks", True, body)

    # its Rigify rig: the rig's keys play, and the bones' own do not any more
    addon_utils.enable("rigify", default_set=True)
    rr = module("rigify_rig")
    for name, along in (("taken_along", True), ("left", False)):
        body, arm = person()
        addon_utils.enable("rigify", default_set=True)
        key(arm, arm_path, {1: 0.0, 6: 0.6}, 2)
        activate(body)
        bpy.ops.object.dbb_add_rigify(take_animation=along)
        rr = module("rigify_rig")
        rig = rr.control_rig(arm)
        says(f"of_keys_{name}_by_rigify", along, body)
        if along:
            says("with_the_control_rig_selected", True, rig)

    # cameras: alone, and along with a figure
    body, arm = person()
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    bpy.context.scene.collection.objects.link(cam)
    says("of_a_still_camera", False, cam)
    key(cam.data, "lens", {1: 35.0, 9: 80.0})
    says("of_a_zooming_camera", True, cam)
    says("of_a_camera_along_with_the_figure", True, body, cam)
    says("of_a_camera_that_does_not_go", False, body)

    # a slider of the figure
    body, arm = imported(fresh(tmp), tmp, synth.cube_figure_package(sliders=True))
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 10
    prop = str(arm["dbb_sliders"][0]["prop"])
    says("of_a_still_slider", False, body)
    key(arm, f'["{prop}"]', {1: 0.0, 8: 0.5})
    says("of_a_slider", True, body)


def main():
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-again-", ignore_cleanup_errors=True) as tmp:
        os.environ["ROPEWAY_MAILBOX"] = os.path.join(tmp, "mailbox")
        for step in (goes_again, asks_again, at_rest_again, stayed_behind):
            try:
                step(tmp, checks, info)
            except Exception:
                info[step.__name__ + "_error"] = traceback.format_exc()
                checks[step.__name__ + "_ran"] = False
    _ext.finish(_ext.script_args(), checks, info)


main()
