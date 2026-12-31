# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tools in Blender when a call fails part-way, and values that would not stay (rules B6, B8, B10 and B19 to B21
of spec/SERVER.md, root plan items 144 and 157): a failed call leaves curves, rotations, what was not keyed and the
timeline as they were; a value under a driver or an animation is refused with what to give set_keyframes, one beside a
driver that fails is set; an animated object stays in place at every frame under another parent, or is refused one.

Run: cargo xtask blender-run --version all tests/blender/test_ai_rollback_synth.py
No Daz content and no window needed. The first step measures how Blender behaves where the tools rely on it. A call is
made to fail where Blender itself refuses the last of its steps: a key on a locked F-curve, an enum value that is not
there. The tools' own functions are called with the arguments the server would pass on; the expected values are written
out by hand.
"""

import importlib
import json
import math
import os
import re
import sys
import traceback
from types import SimpleNamespace

import bpy
import mathutils
from bpy_extras import anim_utils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

PLACE = ("location", "scale", "rotation_euler", "rotation_quaternion", "rotation_axis_angle")
KEY_FIELDS = ("handle_left_type", "handle_right_type", "interpolation", "easing", "type", "select_control_point",
              "select_left_handle", "select_right_handle")
KEY_NUMBERS = ("back", "amplitude", "period")


def main():
    args = _ext.script_args()
    _ext.install()
    ai = {n: importlib.import_module(f"{_ext.MODULE}.ai.{n}") for n in ("edit", "anim", "shader", "modifiers")}
    refused = sys.modules[_ext.MODULE + ".ai"].ToolError
    checks, info = {}, {}
    scene, layer = bpy.context.scene, bpy.context.view_layer
    for obj in list(bpy.data.objects):  # the startup file's cube, light and camera
        bpy.data.objects.remove(obj)

    def tool(where, which, /, **a):
        return json.loads(getattr(ai[where], which)(SimpleNamespace(arguments=a))[0]["text"])

    def put(name, path, value):
        return tool("edit", "set_properties", changes=[{"object": name, "path": path, "value": value}])["changes"][0]

    def refusal(call):
        try:
            call()
        except refused as e:
            return str(e) if e.code == "invalid_arguments" else f"{e.code}: {e}"
        return "TAKEN"

    def failure(call):
        """What a call says that Blender stops on the way; "" when it works."""
        try:
            call()
        except Exception as e:
            return f"{type(e).__name__}: {e}"
        return ""

    def link(name, data=None):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    def channelbag(obj):
        ad = obj.animation_data
        return anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot) if ad and ad.action else None

    def rounded(numbers):
        return [round(float(x), 5) for x in numbers]

    def mover(name, path="location", keys=((1, (1.0, 2.0, 3.0)), (10, (4.0, 5.0, 6.0)))):
        """An object with keys, made without the tools."""
        obj = link(name)
        for frame, value in keys:
            setattr(obj, path, value)
            obj.keyframe_insert(path, frame=frame, group="Mine")
        return obj

    def turn(obj):
        """Three rotations of which none is another one written differently, and more than a whole turn."""
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = (0.0, 0.0, math.radians(370))
        obj.rotation_quaternion = (0.5, 0.5, 0.5, 0.5)
        obj.rotation_axis_angle = (1.0, 0.0, 1.0, 0.0)

    def place(obj):
        return {"mode": obj.rotation_mode, **{name: rounded(getattr(obj, name)) for name in PLACE}}

    TURNED = {"mode": "XYZ", "location": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
              "rotation_euler": [0.0, 0.0, 6.45772], "rotation_quaternion": [0.5, 0.5, 0.5, 0.5],
              "rotation_axis_angle": [1.0, 0.0, 1.0, 0.0]}  # what `turn` gives; 370 degrees are 6.45772

    def curve_state(fc):
        return {"path": fc.data_path, "index": fc.array_index, "group": fc.group.name if fc.group else None,
                "color": [fc.color_mode, *rounded(fc.color)], "extrapolation": fc.extrapolation,
                "modifiers": [[m.type, m.mode_after] for m in fc.modifiers],
                "keys": [[*rounded((*kp.co, *kp.handle_left, *kp.handle_right)),
                          *rounded(getattr(kp, f) for f in KEY_NUMBERS), *(getattr(kp, f) for f in KEY_FIELDS)]
                         for kp in fc.keyframe_points]}

    def animation(obj):
        """Everything of an object's action that a key can change."""
        ad, bag = obj.animation_data, channelbag(obj)
        if ad is None or ad.action is None:
            return None
        return {"action": ad.action.name, "slot": ad.action_slot.identifier if ad.action_slot else None,
                "slots": [s.identifier for s in ad.action.slots],
                "layers": [[len(strip.channelbags) for strip in each.strips] for each in ad.action.layers],
                "groups": sorted((g.name, len(g.channels)) for g in bag.groups) if bag else None,
                "curves": sorted((curve_state(fc) for fc in bag.fcurves), key=lambda c: (c["path"], c["index"]))
                if bag else None}

    def timeline():
        return [scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end, scene.frame_current]

    def drive(struct, path, index=-1, target=None):
        """A driver that gives 0.25, or one that reads what `target` does not have."""
        fc = struct.driver_add(path, index)
        fc.driver.type = "SCRIPTED"
        if target is None:
            fc.driver.expression = "0.25"
        else:
            var = fc.driver.variables.new()
            var.targets[0].id, var.targets[0].data_path = target, '["nothing"]'
            fc.driver.expression = "var"  # a simple expression: worked out without Python, whatever the session allows
        return fc

    blocker = mover("Blocker")
    for fc in channelbag(blocker).fcurves:
        fc.lock = True
    BLOCKED = {"object": "Blocker", "path": "location", "frames": [1], "values": [[9.0, 9.0, 9.0]]}

    def facts():
        """What the tools rely on in Blender, until now read in its source only."""
        obj = link("Fact")
        turn(obj)
        obj.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        obj.rotation_mode = "QUATERNION"
        there = rounded(obj.rotation_quaternion)
        obj.rotation_mode = "XYZ"
        back = rounded(obj.rotation_euler)
        info["fact_mode"] = [there, back]
        # 370 degrees: half of it is 185, cos -0.99619 and sin -0.08716; back it is 10 degrees, 0.17453
        checks["fact_a_mode_there_and_back_loses_a_turn"] = [abs(x) for x in there] == [0.99619, 0.0, 0.0, 0.08716] \
            and back == [0.0, 0.0, 0.17453]

        empty = mover("Fact Empty")
        fc = next(c for c in channelbag(empty).fcurves if c.array_index == 0)
        fc.keyframe_points.clear()
        empty.location[0] = 8.0
        scene.frame_set(5)
        scene.frame_set(1)
        info["fact_empty"] = [fc.is_empty, fc.evaluate(1), rounded(empty.location), len(channelbag(empty).fcurves)]
        checks["fact_a_curve_without_keys_leaves_the_value"] = info["fact_empty"] == [True, 0.0, [8.0, 2.0, 3.0], 3]

        muted = mover("Fact Muted")
        ad = muted.animation_data
        strip = ad.nla_tracks.new().strips.new("Walk", 1, ad.action)
        strip.action_slot, strip.mute = ad.action_slot, True
        ad.action = None
        muted.location = (5.0, 6.0, 7.0)
        scene.frame_set(2)
        info["fact_muted"] = rounded(muted.location)  # neither what was set nor the strip's, from 1 to 6
        checks["fact_a_muted_strip_writes_the_default"] = info["fact_muted"] == [0.0, 0.0, 0.0]

        whole = link("Fact Whole")
        whole.rotation_mode = "QUATERNION"
        whole.keyframe_insert("rotation_quaternion", index=1, frame=1)
        ad = whole.animation_data
        strip = ad.nla_tracks.new().strips.new("Turn", 1, ad.action)
        strip.action_slot = ad.action_slot
        ad.action = None
        whole.rotation_quaternion = (0.5, 0.5, 0.5, 0.5)
        scene.frame_set(1)
        info["fact_whole"] = rounded(whole.rotation_quaternion)
        checks["fact_the_nla_writes_a_quaternion_whole"] = info["fact_whole"][2:] == [0.0, 0.0]

        broken = link("Fact Broken")
        broken.location[1] = 2.0
        fc = drive(broken, "location", 1, target=broken)
        layer.update()
        once = broken.location[1]
        broken.location[1] = 4.0
        layer.update()
        scene.frame_set(2)
        scene.frame_set(1)
        info["fact_broken"] = [once, fc.is_valid, fc.driver.is_valid, broken.location[1]]
        checks["fact_a_driver_that_fails_writes_0_once"] = once == 0.0 and not fc.driver.is_valid and \
            broken.location[1] == 4.0

    def keys():
        """Rules B6 and B19: the last of three items fails: the curve that lost its keys on the way is the same one with
        its keys, group, colour, extrapolation and modifier, nothing is left of the curves the call made, and what the
        user had moved and not keyed stays, on another user of the action and on an object the call does not name as
        well."""
        moved, twin, other = mover("Moved"), link("Twin"), mover("Other")
        action, slot = moved.animation_data.action, moved.animation_data.action_slot
        ad = twin.animation_data_create()
        ad.action, ad.action_slot = action, slot
        fc = next(c for c in channelbag(moved).fcurves if c.array_index == 0)
        fc.extrapolation, fc.color_mode, fc.color = "LINEAR", "CUSTOM", (0.25, 0.5, 0.75)
        fc.modifiers.new("CYCLES").mode_after = "MIRROR"
        kp = fc.keyframe_points[1]
        kp.interpolation, kp.easing, kp.back, kp.amplitude, kp.period = "BACK", "EASE_OUT", 2.5, 1.5, 6.5
        kp.select_control_point, kp.select_left_handle, kp.select_right_handle = False, True, False
        kp.type = "BREAKDOWN"
        fc.update()
        scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 250
        scene.frame_set(1)
        moved.location, twin.location, other.location = (7.0, 8.0, 9.0), (-1.0, -2.0, -3.0), (0.5, 0.5, 0.5)
        call = {"keys": [{"object": "Moved", "path": "location[0]", "remove": [1, 10]},
                         {"object": "Moved", "path": "scale", "frames": [1, 10], "values": [[2.0] * 3, [3.0] * 3]},
                         BLOCKED], "timeline": {"fps": 30, "range": [5, 50], "frame": 5}}
        before = animation(moved), animation(blocker)
        info["keys_failure"] = failure(lambda: tool("anim", "set_keyframes", **call))
        after = animation(moved), animation(blocker)
        checks["the_call_fails_on_the_way"] = info["keys_failure"] != ""
        checks["curves_and_keys_are_as_before"] = after == before and before[0]["groups"] == [("Mine", 3)] and \
            before[0]["curves"][0]["keys"][1][6:9] == [2.5, 1.5, 6.5] and before[0]["layers"] == [[1]]
        if after != before:
            info["keys_before_after"] = [before[0], after[0]]
        info["places"] = [rounded(o.location) for o in (moved, twin, other)] + [rounded(moved.scale)]
        checks["what_was_not_keyed_stays"] = info["places"] == [[7.0, 8.0, 9.0], [-1.0, -2.0, -3.0], [0.5, 0.5, 0.5],
                                                                [1.0, 1.0, 1.0]]
        layer.update()  # as Blender does by itself after the call
        checks["and_goes_on_staying"] = [rounded(o.location) for o in (moved, twin, other)] == info["places"][:3]
        checks["the_timeline_is_as_before"] = timeline() == [24, 1.0, 1, 250, 1]
        # the control: the lock alone stopped it, and a curve that is left without keys goes when the call works
        for c in channelbag(blocker).fcurves:
            c.lock = False
        r = tool("anim", "set_keyframes", **call)
        info["keys_done"] = r
        left = sorted((c.data_path, c.array_index) for c in channelbag(moved).fcurves)
        checks["without_the_lock_it_works"] = r["keys"][0]["removed"] == 2 and r["keys"][0]["keys"] == 0 and left == [
            ("location", 1), ("location", 2), ("scale", 0), ("scale", 1), ("scale", 2)] and \
            timeline() == [30, 1.0, 5, 50, 5]
        for c in channelbag(blocker).fcurves:
            c.lock = True
        scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 250
        scene.frame_set(1)

    def keys_replaced():
        """Rule B19: keys that replace all of a curve's keys go into that curve, with its colour, group and modifier;
        the value before is the one the property has then, not the 0 a curve without keys evaluates to."""
        obj = mover("Replaced")
        fc = next(c for c in channelbag(obj).fcurves if c.array_index == 0)
        fc.color_mode, fc.color = "CUSTOM", (0.25, 0.5, 0.75)
        fc.modifiers.new("CYCLES").mode_after = "MIRROR"
        scene.frame_set(1)
        obj.location[0] = 7.0
        item = {"object": "Replaced", "path": "location[0]", "remove": [1, 10], "frames": [1], "values": [3.0]}
        r = tool("anim", "set_keyframes", keys=[item])["keys"][0]
        got = animation(obj)["curves"][0]
        info["replaced"] = [r, got]
        checks["replaced_keys_keep_the_curve"] = got["color"] == ["CUSTOM", 0.25, 0.5, 0.75] and \
            got["group"] == "Mine" and got["modifiers"] == [["CYCLES", "MIRROR"]] and \
            [kp[:2] for kp in got["keys"]] == [[1.0, 3.0]]
        checks["the_value_before_is_the_propertys"] = r["keyed"] == [{"frame": 1, "before": 7.0, "after": 3.0}]

    def bare_action():
        """Rule B6: what the first key adds to an action that has nothing yet, its slot, layer, strip and channelbag."""
        obj = link("Bare")
        obj.animation_data_create().action = bpy.data.actions.new("Bare")
        before = animation(obj)
        why = failure(lambda: tool("anim", "set_keyframes", keys=[
            {"object": "Bare", "path": "scale", "frames": [1], "values": [[2.0, 2.0, 2.0]]}, BLOCKED]))
        info["bare"] = [before, animation(obj), why]
        checks["nothing_is_added_to_an_action"] = why != "" and before == animation(obj) == {
            "action": "Bare", "slot": None, "slots": [], "layers": [], "groups": None, "curves": None}

    def rotations():
        """Rules B6, B8 and B10: every way back of a rotation: Blender works out the rotation of a new mode from the one
        in use, and a matrix holds no more than half a turn."""
        def no_such(name):
            return {"object": name, "path": "display_type", "value": "NOPE"}  # Blender refuses it when it is set

        keyed = link("Keyed Mode")
        turn(keyed)
        why = [failure(lambda: tool("anim", "set_keyframes", keys=[
            {"object": "Keyed Mode", "path": "rotation_mode", "frames": [1], "values": ["QUATERNION"]}, BLOCKED]))]
        info["keyed_mode"] = place(keyed)
        checks["a_keyed_mode_goes_back"] = why[0] != "" and place(keyed) == TURNED and keyed.animation_data is None

        changed = link("Changed")
        turn(changed)
        why.append(refusal(lambda: tool("edit", "set_properties", changes=[
            {"object": "Changed", "path": "rotation_mode", "value": "QUATERNION"},
            {"object": "Changed", "path": "rotation_quaternion", "value": [0.0, 1.0, 0.0, 0.0]}, no_such("Changed")])))
        info["changed_mode"] = place(changed)
        checks["a_changed_mode_goes_back"] = "changes[2]" in why[1] and place(changed) == TURNED

        rig = link("Rig", bpy.data.armatures.new("Rig"))
        layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        bone = rig.data.edit_bones.new("hand")
        bone.head, bone.tail = (0.0, 0.0, 1.0), (0.0, 0.0, 2.0)
        bpy.ops.object.mode_set(mode="OBJECT")
        child = link("Child")
        child.parent, child.parent_type, child.parent_bone = rig, "BONE", "hand"
        child.matrix_parent_inverse = mathutils.Matrix.Translation((0.0, 0.0, 1.0))
        turn(child)
        child.scale = (-1.0, 1.0, 2.0)
        layer.update()
        why.append(refusal(lambda: tool("edit", "set_properties", changes=[
            {"object": "Child", "path": "parent", "value": None}, no_such("Child")])))
        info["child"] = [child.parent.name if child.parent else None, child.parent_type, child.parent_bone,
                         rounded(child.matrix_parent_inverse.translation), place(child)]
        checks["a_parent_goes_back"] = "changes[1]" in why[2] and info["child"] == [
            "Rig", "BONE", "hand", [0.0, 0.0, 1.0], {**TURNED, "scale": [-1.0, 1.0, 2.0]}]

        camera = link("Shot", bpy.data.cameras.new("Shot"))
        turn(camera)
        camera.location = (0.0, -10.0, 0.0)
        layer.update()
        real = ai["edit"].aim

        def on_the_way(*a):
            real(*a)
            raise RuntimeError("after the camera was turned")
        ai["edit"].aim = on_the_way
        try:
            why.append(failure(lambda: tool("edit", "frame_camera", camera="Shot", objects=["Body"])))
        finally:
            ai["edit"].aim = real
        info["camera"] = place(camera)
        checks["a_camera_goes_back"] = "after the camera was turned" in why[3] and \
            place(camera) == {**TURNED, "location": [0.0, -10.0, 0.0]} and scene.camera is None
        info["rotation_failures"] = why

    def nodes_of(name):
        material = bpy.data.materials.get(name)
        if material is None:
            tool("edit", "set_material", material=name, objects=["Body"], roughness=0.5)  # makes it, with its nodes
            material = bpy.data.materials[name]
        nodes = material.node_tree.nodes
        return nodes, next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs

    def set_all(material, camera, modifier):
        """One value through each tool that sets one, by what it is set on."""
        op = {"op": "set_input", "node": "Principled BSDF", "socket": "Roughness", "value": 0.75}
        return {"set_material": lambda: tool("edit", "set_material", material=material, roughness=0.75),
                "edit_shader": lambda: tool("shader", "edit_shader", material=material, ops=[op]),
                "set_modifiers": lambda: tool("modifiers", "set_modifiers", object="Body", changes=[
                    {"op": "set", "modifier": modifier, "settings": {"levels": 3}}]),
                "frame_camera": lambda: tool("edit", "frame_camera", camera=camera, objects=["Body"], mode="aim")}

    def held_values():
        """Rules B8, B10, B20 and B21: a value under an animation or a driver is refused by every tool that sets one."""
        nodes, inputs = nodes_of("Held")
        inputs["Roughness"].keyframe_insert("default_value", frame=1)
        smooth = body.modifiers.new("Held", "SUBSURF")
        smooth.keyframe_insert("levels", frame=1)
        camera = link("Held Camera", bpy.data.cameras.new("Held Camera"))
        camera.location = (0.0, -10.0, 0.0)
        layer.update()
        camera.keyframe_insert("rotation_euler", index=2, frame=1)
        before = [inputs["Roughness"].default_value, smooth.levels, place(camera)]
        no = {name: refusal(call) for name, call in set_all("Held", "Held Camera", "Held").items()}
        info["animated"] = no
        checks["an_animated_value_is_refused"] = all(" is animated (action " in m and "use set_keyframes" in m
                                                     for m in no.values())
        checks["and_named"] = "'Held', Roughness: " in no["set_material"] and \
            "ops[0] ('Roughness' of 'Principled BSDF')" in no["edit_shader"] and \
            "changes[0].settings.levels: levels is" in no["set_modifiers"] and \
            "'Held Camera': rotation_euler is" in no["frame_camera"]
        checks["and_nothing_is_set"] = before == [inputs["Roughness"].default_value, smooth.levels, place(camera)]

        for block in (camera, body, bpy.data.materials["Held"].node_tree):
            block.animation_data_clear()
        drive(inputs["Roughness"], "default_value")
        drive(smooth, "levels")
        drive(camera, "rotation_euler", 2)
        no = {name: refusal(call) for name, call in set_all("Held", "Held Camera", "Held").items()}
        info["driven"] = no
        checks["a_driven_value_is_refused"] = all("a driver sets " in m and "('0.25')" in m for m in no.values())

        # what each mode of frame_camera sets: a place only to frame, the scale only of an orthographic camera
        camera.animation_data_clear()
        drive(camera, "location", 0)
        frame = {"camera": "Held Camera", "objects": ["Body"]}
        no = {"placed": refusal(lambda: tool("edit", "frame_camera", **frame)),
              "aimed": refusal(lambda: tool("edit", "frame_camera", mode="aim", **frame))}
        camera.animation_data_clear()
        camera.data.type = "ORTHO"
        camera.data.keyframe_insert("ortho_scale", frame=1)
        no["scaled"] = refusal(lambda: tool("edit", "frame_camera", **frame))
        info["framing"] = no
        checks["only_what_it_sets"] = "a driver sets location[0]" in no["placed"] and no["aimed"] == "TAKEN" and \
            "ortho_scale is animated (action " in no["scaled"]
        picture = nodes.new("ShaderNodeTexImage")
        picture.keyframe_insert("projection_blend", frame=1)
        no = refusal(lambda: tool("shader", "edit_shader", material="Held", ops=[
            {"op": "set_property", "node": picture.name, "property": "projection_blend", "value": 0.5}]))
        info["node_setting"] = no
        checks["a_nodes_setting_too"] = "projection_blend is animated (action " in no and \
            picture.projection_blend == 0.0

    def strips():
        """Rule B8: Blender writes the default under a muted strip, and a quaternion whole (measured in `facts`)."""
        def as_strip(obj):
            ad = obj.animation_data
            strip = ad.nla_tracks.new().strips.new("Walk", 1, ad.action)
            strip.action_slot, ad.action = ad.action_slot, None
            return strip
        as_strip(mover("Muted")).mute = True
        no = {"muted": refusal(lambda: put("Muted", "location[0]", 5.0))}
        turned = link("Quaternion")
        turned.rotation_mode = "QUATERNION"
        turned.keyframe_insert("rotation_quaternion", index=1, frame=1)
        as_strip(turned)
        no["another item"] = refusal(lambda: put("Quaternion", "rotation_quaternion[2]", 0.5))
        info["strips"] = no
        checks["a_muted_strip_holds"] = "is animated (NLA strip " in no["muted"]
        checks["a_quaternion_is_held_whole"] = "is animated (NLA strip " in no["another item"]

    def failing_drivers():
        """Rules B8, B10, B19, B20 and B21: a driver that fails sets nothing, so the value beside it is set and stays;
        the reply says that loading the file may change it."""
        note = " fails and sets nothing now, so this value stays, but may change when the file is loaded again"
        _nodes, inputs = nodes_of("Failing")
        smooth = body.modifiers.new("Failing", "SUBSURF")
        obj, camera = link("Failing"), link("Failing Camera", bpy.data.cameras.new("Failing Camera"))
        camera.location = (0.0, -10.0, 0.0)
        drivers = [drive(obj, "location", 1, obj), drive(inputs["Roughness"], "default_value", target=obj),
                   drive(smooth, "levels", target=obj), drive(camera, "rotation_euler", 2, obj)]
        layer.update()  # they fail now
        info["failing"] = [[fc.is_valid, fc.driver.is_valid] for fc in drivers]
        said = {}
        try:
            said["set_properties"] = put("Failing", "location", [1.0, 2.0, 3.0]).get("note", "")
            layer.update()
            scene.frame_set(2)
            scene.frame_set(1)
            checks["the_value_beside_it_stays"] = rounded(obj.location) == [1.0, 2.0, 3.0]
            said["set_keyframes"] = tool("anim", "set_keyframes", keys=[
                {"object": "Failing", "path": "location", "frames": [1], "values": [[4.0, 5.0, 6.0]]}])["keys"][0].get(
                    "note", "")
            for name, call in set_all("Failing", "Failing Camera", "Failing").items():
                said[name] = " ".join(call().get("notes", []))
        except refused as e:
            said["refused"] = str(e)
        info["failing_said"] = said
        checks["a_driver_that_fails_is_noted"] = len(said) == 6 and all(note in text for text in said.values())
        checks["and_the_values_are_set"] = abs(inputs["Roughness"].default_value - 0.75) < 1e-6 and smooth.levels == 3

    def keyed_instead():
        """Rules B8, B10, B20 and B21 with B19: what refuses a value under an animation names the object and the path by
        which set_keyframes changes that very animation."""
        nodes, inputs = nodes_of("Keyed")
        inputs["Roughness"].keyframe_insert("default_value", frame=1)
        smooth = body.modifiers.new("Keyed", "SUBSURF")
        smooth.keyframe_insert("levels", frame=1)
        camera = link("Keyed Camera", bpy.data.cameras.new("Keyed Lens"))
        camera.location = (0.0, -10.0, 0.0)
        layer.update()
        camera.keyframe_insert("rotation_euler", index=2, frame=1)
        calls = set_all("Keyed", "Keyed Camera", "Keyed")
        said = {name: refusal(call) for name, call in calls.items()}
        camera.animation_data_clear()  # its rotation would be refused first
        camera.data.type = "ORTHO"
        camera.data.keyframe_insert("ortho_scale", frame=1)
        said["ortho_scale"] = refusal(lambda: tool("edit", "frame_camera", camera="Keyed Camera", objects=["Body"]))
        info["keyed_instead"] = said
        found = {name: re.search(r"use set_keyframes \(object '([^']+)', path (.+); the current frame is 1\)", text)
                 for name, text in said.items()}
        checks["says_what_to_key"] = all(found.values()) and [found[n][1] for n in (
            "set_material", "edit_shader", "set_modifiers", "frame_camera", "ortho_scale")] == [
            "Body", "Body", "Body", "Keyed Camera", "Keyed Camera"] and \
            found["set_modifiers"][2] == 'modifiers["Keyed"].levels' and \
            found["frame_camera"][2] == "rotation_euler" and found["ortho_scale"][2] == "data.ortho_scale"
        got = {}
        for name, value, block, read in (
                ("set_material", 0.25, inputs["Roughness"].id_data, lambda: inputs["Roughness"].default_value),
                ("edit_shader", 0.125, inputs["Roughness"].id_data, lambda: inputs["Roughness"].default_value),
                ("set_modifiers", 2, body, lambda: smooth.levels),
                ("ortho_scale", 3.5, camera.data, lambda: camera.data.ortho_scale)):
            if found[name] is None:
                continue
            had = len(channelbag(block).fcurves)
            tool("anim", "set_keyframes", keys=[
                {"object": found[name][1], "path": found[name][2], "frames": [1], "values": [value]}])
            scene.frame_set(1)
            got[name] = [read(), len(channelbag(block).fcurves) - had]
        info["keyed_by_it"] = got
        checks["and_that_changes_it"] = got == {"set_material": [0.25, 0], "edit_shader": [0.125, 0],
                                                "set_modifiers": [2, 0], "ortho_scale": [3.5, 0]}
        checks["a_path_of_the_call_is_the_one"] = "use set_keyframes (the same object and path; " in refusal(
            lambda: put("Body", 'modifiers["Keyed"].levels', 3))
        body.material_slots[0].material = None  # on no object: there is no path to give yet
        checks["a_material_nobody_has"] = "(an object with the material, path material_slots[n].material.node_tree." in \
            refusal(calls["set_material"])

    def emission():
        """Rule B10: set_material turns Emission Strength up from 0 for a colour only where nothing else sets it."""
        said = {}
        for kind in ("free", "keyed", "driven", "linked"):
            nodes, inputs = nodes_of(f"Glow {kind}")
            strength = inputs["Emission Strength"]
            strength.default_value = 0.0
            if kind == "keyed":
                strength.keyframe_insert("default_value", frame=1)
            elif kind == "driven":
                drive(strength, "default_value").driver.expression = "0.0"
            elif kind == "linked":
                strength.id_data.links.new(nodes.new("ShaderNodeValue").outputs[0], strength)
            layer.update()
            try:
                r = tool("edit", "set_material", material=f"Glow {kind}", emission_color=[1.0, 0.5, 0.25])
                said[kind] = [sorted(r["changed"]), rounded(inputs["Emission Color"].default_value), r.get("notes", [])]
            except refused as e:
                said[kind] = str(e)
        info["emission"] = said
        color = [1.0, 0.5, 0.25, 1.0]
        checks["the_strength_goes_along"] = said["free"][:2] == [["emission_color", "emission_strength"], color] and \
            "it was set to 1" in " ".join(said["free"][2])
        checks["but_not_over_what_sets_it"] = all(said[k][:2] == [["emission_color"], color] for k in (
            "keyed", "driven", "linked"))
        checks["and_that_is_said"] = "is animated (action " in " ".join(said["keyed"][2]) and \
            "is set by a driver" in " ".join(said["driven"][2]) and said["linked"][2] == []

    def parents():
        """Rule B8: an object whose place is keyed or driven stays where it is at every frame under a parent that does
        not move, its channels untouched; where the parent it has or the new one may move, it is refused."""
        def worlds(obj):
            """Its world matrix at some frames, the scene at frame 1 again."""
            out = []
            for frame in (1, 4, 10):
                scene.frame_set(frame)
                out.append([x for row in obj.matrix_world for x in row])
            scene.frame_set(1)
            return out

        def stays(obj, was):
            return max(abs(a - b) for one, two in zip(worlds(obj), was) for a, b in zip(one, two)) < 1e-4

        def state(obj):
            return [obj.parent.name if obj.parent else None, rounded(x for row in obj.matrix_parent_inverse for x in row),
                    place(obj), animation(obj)]

        rest, base, second = link("Rest"), link("Base"), link("Second")
        rest.location, rest.rotation_euler, rest.scale = (2.0, 1.0, 0.0), (0.0, 0.3, 0.7), (1.0, 2.0, 3.0)
        base.location, base.rotation_euler = (-3.0, 0.0, 5.0), (0.5, 0.0, 0.0)
        second.parent, second.location = base, (0.0, 0.0, 1.0)

        walker, driven = mover("Walker"), link("Driven Walker")
        walker.rotation_euler = (0.1, 0.2, 0.3)
        driven.location = (0.0, 4.0, 0.0)
        drive(driven, "location", 0)
        layer.update()
        for obj in (walker, driven):
            was, had = worlds(obj), state(obj)[2:]
            seen = []
            for target in ("Rest", "Second", None):  # the second time from under a parent, at last back from under both
                try:
                    r = put(obj.name, "parent", target)
                    seen.append([r["after"], stays(obj, was), state(obj)[2:] == had])
                except refused as e:
                    seen.append(str(e))
            info[f"parents_{obj.name}"] = seen
            checks[f"{obj.name.split()[0].lower()}_stays_at_every_frame"] = seen == [
                [name, True, True] for name in ("Rest", "Second", None)]

        # what stood under a parent without the matrix between them would jump when that parent goes
        under = mover("Under")
        under.parent = rest
        was = worlds(under)
        before = state(under)
        no = {"nothing": refusal(lambda: put("Under", "parent", None))}
        checks["no_parent_no_matrix"] = "would stand somewhere else" in no["nothing"] and state(under) == before
        put("Under", "parent", "Second")
        checks["an_earlier_parent_counts"] = under.parent == second and stays(under, was)

        # parents that move, or may
        rig = link("Posed Rig", bpy.data.armatures.new("Posed Rig"))
        layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        bone = rig.data.edit_bones.new("hand")
        bone.head, bone.tail = (0.0, 0.0, 1.0), (0.0, 0.0, 2.0)
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.pose.bones["hand"].keyframe_insert("location", frame=1)
        held = link("On Bone")
        held.parent, held.parent_type, held.parent_bone = rig, "BONE", "hand"
        going, on_going, bound, wheel = mover("Going"), link("On Going"), link("Bound"), link("Wheel")
        on_going.parent = going
        bound.constraints.new("COPY_LOCATION").target = rest
        drive(wheel, "rotation_euler", 2)
        track = link("Track", bpy.data.curves.new("Track", "CURVE"))
        track.data.use_path = True
        layer.update()
        was = worlds(walker)
        before = state(walker)
        reasons = {"Going": "location of 'Going' is animated (action ", "On Going": "location of 'Going' is animated",
                   "Bound": "'Bound' has constraints", "Wheel": "rotation_euler of 'Wheel' is set by a driver",
                   "On Bone": "'On Bone' hangs on 'hand' of 'Posed Rig'", "Track": "'Track' has Path Animation"}
        no.update((name, refusal(lambda n=name: put("Walker", "parent", n))) for name in reasons)
        info["parents_refused"] = no
        checks["refused_where_the_parent_moves"] = all(
            why in no[name] and "location of 'Walker' is animated (action " in no[name] for name, why in reasons.items())
        checks["and_nothing_changed"] = state(walker) == before and stays(walker, was)
        put("Walker", "parent", "Posed Rig")  # its bones move, itself it does not
        checks["a_posed_figure_stands_still"] = walker.parent == rig and stays(walker, was)
        # from under one that moves: where it is now is known, where it will be is not kept
        walker.parent = going
        layer.update()
        checks["nor_from_under_one_that_moves"] = reasons["Going"] in refusal(lambda: put("Walker", "parent", "Rest"))
        # an object nothing holds goes under any parent, in place at this frame
        free = link("Free")
        free.location = (7.0, 0.0, 0.0)
        layer.update()
        put("Free", "parent", "Going")
        checks["what_nothing_holds_as_before"] = free.parent == going and rounded(
            free.matrix_world.translation) == [7.0, 0.0, 0.0]

    mesh = bpy.data.meshes.new("Body")
    mesh.from_pydata([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [], [
        (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    body = link("Body", mesh)
    layer.update()
    for step in (facts, keys, keys_replaced, bare_action, rotations, held_values, strips, failing_drivers, keyed_instead,
                 emission, parents):
        try:
            step()
        except Exception:
            info[step.__name__ + "_error"] = traceback.format_exc()
            checks[step.__name__ + "_ran"] = False
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info)


main()
