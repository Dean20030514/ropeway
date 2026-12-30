# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tools in Blender where they said success and nothing happened (rules B3, B5, B7, B8, B10, B11, B18, B19 and
B21 of spec/SERVER.md, root plan item 137): what tests/test_ai_edit.py checks on stand-ins, on Blender's own rotation
modes, drivers, F-curves, NLA strips, bounding boxes, images and frame changes.

Run: cargo xtask blender-run --version all tests/blender/test_ai_edit_synth.py
No Daz content involved: a small armature with bones named as Daz Studio's and a box on it. The tools' own functions are
called with the arguments the server would pass on; the expected values are written out by hand.
"""

import importlib
import json
import os
import sys
import tempfile
import traceback
from types import SimpleNamespace

import bpy
import mathutils
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

HAND = 'pose.bones["l_hand"]'


def main():
    args = _ext.script_args()
    _ext.install()
    names = ("tools", "edit", "anim", "files", "shader", "render", "pyrun")
    ai = {n: importlib.import_module(f"{_ext.MODULE}.ai.{n}") for n in names}
    refused = sys.modules[_ext.MODULE + ".ai"].ToolError
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-ai-edit-")
    scene, layer = bpy.context.scene, bpy.context.view_layer
    for obj in list(bpy.data.objects):  # the startup file's cube, light and camera
        bpy.data.objects.remove(obj)

    def tool(where, which, /, **a):
        return json.loads(getattr(ai[where], which)(SimpleNamespace(arguments=a))[0]["text"])

    def put(name, path, value):
        return tool("edit", "set_properties", changes=[{"object": name, "path": path, "value": value}])["changes"][0]

    def key(name, path, frames, values):
        return tool("anim", "set_keyframes", keys=[{"object": name, "path": path, "frames": frames, "values": values}])

    def refusal(call):
        try:
            call()
        except refused as e:
            return str(e) if e.code == "invalid_arguments" else f"{e.code}: {e}"
        return "TAKEN"

    def link(name, data):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    def box(name, low, high):
        mesh = bpy.data.meshes.new(name)
        corners = [(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]
        mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        return link(name, mesh)

    def armature(name, bones):
        """An armature of upright bones: {name: (head, length)}."""
        rig = link(name, bpy.data.armatures.new(name))
        layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for bone, (head, length) in bones.items():
            b = rig.data.edit_bones.new(bone)
            b.head, b.tail = head, (head[0], head[1], head[2] + length)
        bpy.ops.object.mode_set(mode="OBJECT")
        for b in rig.pose.bones:
            b.rotation_mode = "XYZ"
        return rig

    rig = armature("Figure", {"hip": ((0, 0, 1), 0.5), "l_hand": ((0.5, 0, 1), 0.25), "l_forearm": ((0.25, 0, 1), 0.25)})
    body = box("Body", (-0.5, -0.25, 0.0), (0.5, 0.25, 2.0))
    body.parent = rig
    hand = rig.pose.bones["l_hand"]

    def rotations():
        """Rules B8 and B19: the rotation that the mode does not use."""
        no = {"quaternion": refusal(lambda: put("Figure", HAND + ".rotation_quaternion", [0.7, 0.7, 0.0, 0.0])),
              "one item": refusal(lambda: put("Figure", HAND + ".rotation_quaternion[1]", 0.7)),
              "keyed": refusal(lambda: key("Figure", HAND + ".rotation_quaternion", [1], [[0.7, 0.7, 0.0, 0.0]]))}
        checks["euler_bones_take_no_quaternion"] = all("use rotation_euler" in m for m in no.values()) and tuple(
            hand.rotation_quaternion) == (1.0, 0.0, 0.0, 0.0) and rig.animation_data is None
        checks["euler_is_taken"] = put("Figure", HAND + ".rotation_euler", [0.0, 0.0, 0.5])["after"] == [0.0, 0.0, 0.5]
        put("Figure", HAND + ".rotation_euler", [0.0, 0.0, 0.0])
        for mode, right in (("QUATERNION", "use rotation_quaternion"), ("AXIS_ANGLE", "use rotation_axis_angle")):
            hand.rotation_mode = body.rotation_mode = mode
            no[mode] = [refusal(lambda: put("Figure", HAND + ".rotation_euler", [0.0, 0.0, 0.5])),
                        refusal(lambda: put("Body", "rotation_euler[2]", 0.5)),
                        refusal(lambda: key("Body", "rotation_euler", [1], [[0.0, 0.0, 0.5]]))]
            checks["refused_in_" + mode.lower()] = all(right in m for m in no[mode])
        no["delta"] = refusal(lambda: put("Body", "delta_rotation_euler[2]", 0.5))
        checks["a_delta_too"] = "use rotation_axis_angle" in no["delta"]
        hand.rotation_mode = body.rotation_mode = "XYZ"
        info["rotations"] = no

    def drivers():
        """Rules B8 and B19: a driver on item 2 only, which drivers.find gives for its own index only."""
        fc = body.driver_add("location", 2)
        fc.driver.type = "SCRIPTED"
        var = fc.driver.variables.new()
        var.targets[0].id, var.targets[0].data_path = rig, "location[0]"
        fc.driver.expression = "var * 2"
        no = [refusal(lambda: put("Body", "location", [1.0, 2.0, 3.0])), refusal(lambda: put("Body", "location[2]", 3.0)),
              refusal(lambda: key("Body", "location", [1], [[1.0, 2.0, 3.0]]))]
        info["drivers"] = no
        checks["driven_is_refused"] = all("a driver sets location[2] ('var * 2')" in m and "'Figure' location[0]" in m
                                          for m in no) and tuple(body.location) == (0.0, 0.0, 0.0)
        checks["other_items_are_not"] = put("Body", "location[0]", 0.25)["after"] == 0.25
        put("Body", "location[0]", 0.0)
        body.driver_remove("location", 2)

    def animated():
        """Rule B8: an F-curve of the action, then of an NLA strip, puts its value back."""
        key("Figure", HAND + ".location", [1, 10], [[0.0, 0.0, 0.0], [0.0, 0.5, 0.0]])
        ad = rig.animation_data
        no = {"action": refusal(lambda: put("Figure", HAND + ".location", [1.0, 0.0, 0.0]))}
        checks["animated_is_refused"] = "is animated (action " in no["action"] and "use set_keyframes" in no["action"]
        # the reason for the refusal: set directly, the value goes at the next change of frame
        hand.location = (1.0, 0.0, 0.0)
        scene.frame_set(1)
        checks["a_set_value_would_go"] = tuple(hand.location) == (0.0, 0.0, 0.0)
        action, slot = ad.action, ad.action_slot
        strip_track = ad.nla_tracks.new()
        strip = strip_track.strips.new("Walk", 1, action)
        strip.action_slot = slot
        ad.action = None
        no["strip"] = refusal(lambda: put("Figure", HAND + ".location", [1.0, 0.0, 0.0]))
        checks["an_nla_strip_too"] = f"NLA strip {strip.name!r}" in no["strip"]
        strip_track.mute = True
        no["muted"] = refusal(lambda: put("Figure", HAND + ".location", [0.0, 0.0, 0.0]))
        checks["not_one_that_is_muted"] = no["muted"] == "TAKEN"
        info["animated"] = no
        ad.nla_tracks.remove(strip_track)
        rig.animation_data_clear()
        for b in rig.pose.bones:
            b.location = (0.0, 0.0, 0.0)

    def found_names():
        """Rule B3: the bones, and the right name for a wrong one."""
        whole = tool("tools", "get_object_details", object="Figure")
        cut = tool("tools", "get_object_details", object="Figure", max_items=2)
        info["details"] = whole.get("armature")
        said = json.dumps(whole), json.dumps(cut)
        checks["bones_are_named"] = '"bones": ["hip", "l_hand", "l_forearm"], "bones_total": 3' in said[0]
        checks["at_most_max_items"] = '"bones": ["hip", "l_hand"], "bones_total": 3' in said[1]
        no = refusal(lambda: put("Figure", 'pose.bones["hand.L"].location', [0.0, 0.0, 0.0]))
        info["wrong_bone"] = no
        checks["the_right_bone"] = "pose.bones has no 'hand.L': use 'l_hand' instead" in no
        no = refusal(lambda: tool("tools", "get_object_details", object="Figur"))
        checks["the_right_object"] = "use 'Figure' instead" in no

    def cameras():
        """Rules B7 and B10: a figure is framed whole, as posed; the first camera is the scene's."""
        r = tool("edit", "create_object", kind="camera", name="Shot", location=[0.0, -5.0, 1.0], aim_at="Figure")
        info["camera"] = r
        checks["the_first_camera"] = scene.camera is not None and scene.camera.name == "Shot" and any(
            "the scene had no camera" in n for n in r["notes"])
        look = scene.camera.matrix_world.to_quaternion() @ mathutils.Vector((0.0, 0.0, -1.0))
        checks["aimed_at_the_middle"] = (look - mathutils.Vector((0.0, 1.0, 0.0))).length < 1e-4  # of a box 0 to 2 high
        r = tool("edit", "frame_camera", camera="Shot", objects=["Figure"])
        info["framed"] = r
        checks["framed_whole"] = r["size"] == [1.0, 0.5, 2.0] and r["centre"] == [0.0, 0.0, 1.0] and r["measured"] == {
            "Figure": "the geometry on it: Body"}
        inside = [bpy_extras_view(scene, corner) for corner in body.bound_box]
        checks["every_corner_is_in_the_picture"] = all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in inside)
        group = body.vertex_groups.new(name="hip")
        group.add(range(8), 1.0, "REPLACE")
        body.modifiers.new("Armature", "ARMATURE").object = rig
        rig.pose.bones["hip"].location = (0.0, 1.0, 0.0)  # along the bone: up
        layer.update()
        r = tool("edit", "frame_camera", camera="Shot", objects=["Figure"])
        checks["as_posed"] = r["centre"] == [0.0, 0.0, 2.0] and r["size"] == [1.0, 0.5, 2.0]
        rig.pose.bones["hip"].location = (0.0, 0.0, 0.0)
        body.hide_set(True)
        r = tool("edit", "frame_camera", camera="Shot", objects=["Figure"])
        info["bones_only"] = r
        checks["else_by_its_bones"] = r["measured"] == {"Figure": "its bones"} and r["size"][2] >= 0.5
        body.hide_set(False)
        armature("No Bones", {})
        link("Empty", None)
        link("No Vertices", bpy.data.meshes.new("No Vertices"))
        before = scene.camera.matrix_world.copy()
        no = {n: refusal(lambda n=n: tool("edit", "frame_camera", camera="Shot", objects=[n]))
              for n in ("No Bones", "Empty", "No Vertices")}
        info["nothing"] = no
        checks["nothing_to_frame"] = all("has no size to frame" in m for m in no.values()) and \
            scene.camera.matrix_world == before
        r = tool("edit", "create_object", kind="camera", name="Second")
        checks["a_second_camera_is_not"] = scene.camera.name == "Shot" and "notes" not in r

    def materials():
        """Rule B10: one material whatever the capitals."""
        tool("edit", "set_material", material="Skin", objects=["Body"], roughness=0.4)  # makes it, with its nodes
        r = tool("edit", "set_material", material="skin", objects=["Body"])
        checks["the_material_there"] = r["material"] == "Skin" and not r["created"] and bpy.data.materials.get("skin") is None
        bpy.data.materials.new("SKIN")
        no = refusal(lambda: tool("edit", "set_material", material="skin", objects=["Body"]))
        checks["which_of_two"] = "2 materials match 'skin'" in no
        bpy.data.materials.remove(bpy.data.materials["SKIN"])

    def picture(name):
        image = bpy.data.images.new(name, 4, 4)
        image.filepath_raw, image.file_format = os.path.join(tmp, name + ".png"), "PNG"
        image.save()
        path = image.filepath_raw
        bpy.data.images.remove(image)
        return path

    def texture(name, path, *to):
        """edit_shader's ops for an image texture whose Color goes into `to`."""
        return [{"op": "add", "node": name, "type": "ShaderNodeTexImage"},
                {"op": "set_property", "node": name, "property": "image", "value": path},
                {"op": "link", "from": [name, "Color"], "to": list(to)}]

    def data_maps():
        """Rule B21: an image of numbers is Non-Color, one read as colour elsewhere keeps its own."""
        material = bpy.data.materials["Skin"]

        rough, normal, both = picture("rough"), picture("normal"), picture("both")
        r = tool("shader", "edit_shader", material="Skin", ops=[
            {"op": "add", "node": "N", "type": "ShaderNodeNormalMap"},
            {"op": "link", "from": ["N", "Normal"], "to": ["Principled BSDF", "Normal"]},
            *texture("Rough", rough, "Principled BSDF", "Roughness"), *texture("Bumps", normal, "N", "Color"),
            *texture("Base", both, "Principled BSDF", "Base Color")])
        nodes = material.node_tree.nodes
        spaces = {n: nodes[n].image.colorspace_settings.name for n in ("Rough", "Bumps", "Base")}
        info["spaces"], info["map_notes"] = spaces, r["notes"]
        checks["numbers_are_data"] = nodes["Rough"].image.colorspace_settings.is_data and \
            nodes["Bumps"].image.colorspace_settings.is_data and spaces["Base"] == "sRGB" and len(r["notes"]) == 2
        tool("shader", "edit_shader", material="Skin", ops=texture("Metal", both, "Principled BSDF", "Metallic"))
        base, metal = nodes["Base"].image, nodes["Metal"].image
        info["both"] = [[i.name, i.colorspace_settings.name, i.filepath, i.users] for i in (base, metal)]
        checks["an_image_for_each_use"] = base != metal and base.colorspace_settings.name == "sRGB" and \
            metal.colorspace_settings.is_data and bpy.path.abspath(metal.filepath) == bpy.path.abspath(base.filepath)
        checks["with_its_pixels"] = tuple(metal.size) == (4, 4) and metal.has_data

    def packed_maps():
        """Rule B21: what a picture is follows from where its links lead: roughness and metalness in the channels of one
        picture are numbers behind a Separate Color, a Reroute, a group or a Mix; a mixed base colour is a colour. Where
        nothing tells, the picture stays as it is and the reply says so."""
        def mix(nodes):
            node = nodes.new("ShaderNodeMix")
            node.data_type = "RGBA"
            return node, next(s for s in node.inputs if s.identifier == "A_Color"), next(
                s for s in node.outputs if s.identifier == "Result_Color")

        def grouped(nodes, inside):
            """A node of a new group that takes a picture; `inside` links it on, from the group's input to its
            output."""
            tree = bpy.data.node_groups.new("Packed", "ShaderNodeTree")
            for name, side in (("Picture", "INPUT"), ("Result", "OUTPUT")):
                tree.interface.new_socket(name, in_out=side, socket_type="NodeSocketColor")
            inside(tree, tree.nodes.new("NodeGroupInput").outputs[0], tree.nodes.new("NodeGroupOutput").inputs[0])
            node = nodes.new("ShaderNodeGroup")
            node.node_tree = tree
            return node

        def separate(nodes, links, bsdf):
            node = nodes.new("ShaderNodeSeparateColor")
            links.new(node.outputs["Green"], bsdf.inputs["Roughness"])
            links.new(node.outputs["Blue"], bsdf.inputs["Metallic"])
            return node, "Color"

        def reroute(nodes, links, bsdf):
            node = nodes.new("NodeReroute")
            links.new(node.outputs[0], bsdf.inputs["Roughness"])
            return node, node.inputs[0].name

        def mixed(into):
            def build(nodes, links, bsdf):
                node, a, result = mix(nodes)
                if into:
                    links.new(result, bsdf.inputs[into])
                return node, a.identifier
            return build

        def through_a_group(into):
            """In the group a Mix, outside it `into`: only the way back out of the group tells."""
            def build(nodes, links, bsdf):
                def inside(tree, start, end):
                    _node, a, result = mix(tree.nodes)
                    tree.links.new(start, a)
                    tree.links.new(result, end)
                node = grouped(nodes, inside)
                links.new(node.outputs[0], bsdf.inputs[into])
                return node, "Picture"
            return build

        def within_a_group(nodes, links, bsdf):
            """Taken apart inside the group."""
            def inside(tree, start, end):
                apart, join = tree.nodes.new("ShaderNodeSeparateColor"), tree.nodes.new("ShaderNodeCombineColor")
                tree.links.new(start, apart.inputs["Color"])
                tree.links.new(apart.outputs["Green"], join.inputs["Red"])
                tree.links.new(join.outputs["Color"], end)
            node = grouped(nodes, inside)
            links.new(node.outputs[0], bsdf.inputs["Base Color"])
            return node, "Picture"

        def both_ways(nodes, links, bsdf):
            node, _key = separate(nodes, links, bsdf)
            spread = nodes.new("NodeReroute")
            links.new(spread.outputs[0], node.inputs["Color"])
            links.new(spread.outputs[0], bsdf.inputs["Base Color"])
            return spread, spread.inputs[0].name

        def untold(nodes, links, bsdf):
            return nodes.new("ShaderNodeOutputAOV"), "Color"

        def used(name, build):
            """What edit_shader makes of a picture linked into what `build` adds to a new material's nodes: whether it
            is data then, and what it says."""
            material = bpy.data.materials.new(name)
            nodes = material.node_tree.nodes
            node, socket = build(nodes, material.node_tree.links, next(n for n in nodes if n.type == "BSDF_PRINCIPLED"))
            r = tool("shader", "edit_shader", material=name, ops=texture("Tex", picture(name), node.name, socket))
            return [nodes["Tex"].image.colorspace_settings.is_data, " ".join(r.get("notes", []))]

        got = {name: used(name, build) for name, build in (
            ("separate", separate), ("reroute", reroute), ("mix into a number", mixed("Roughness")),
            ("group into a number", through_a_group("Roughness")), ("within a group", within_a_group),
            ("mix into a colour", mixed("Base Color")), ("group into a colour", through_a_group("Base Color")),
            ("both", both_ways), ("untold", untold), ("unused", mixed(None)))}
        info["packed"] = got
        numbers = ("separate", "reroute", "mix into a number", "group into a number", "within a group")
        for name in numbers:
            checks["numbers_behind_" + name.replace(" ", "_")] = got[name][0] and "'Tex' feeds values" in got[name][1]
        checks["colours_stay_colour"] = got["mix into a colour"] == got["group into a colour"] == [False, ""]
        checks["both_are_said"] = not got["both"][0] and "'Tex' feeds colours and values" in got["both"][1]
        checks["what_nothing_tells_is_said"] = not got["untold"][0] and "cannot be told whether 'Tex' feeds " \
            "colours or values: 'untold.png' is still read as colour" in got["untold"][1]
        checks["what_nothing_uses_is_said"] = not got["unused"][0] and \
            "'Tex' feeds nothing yet: 'unused.png' is still read as colour" in got["unused"][1]

    def deleting():
        """Rule B18: a bone that follows what goes; data that a fake user keeps."""
        control = armature("Control", {"hand": ((0, 0, 0), 1.0)})
        follow = hand.constraints.new("COPY_ROTATION")
        follow.name, follow.target, follow.subtarget = "Follow", control, "hand"
        control.data.use_fake_user = True
        r = tool("files", "delete_objects", objects=["Control"])
        info["delete"] = r
        checks["a_bone_that_follows_it"] = {"object": "Figure", "bone": "l_hand", "constraint": "Follow",
                                            "points_at": ["Control"]} in r["affected"]
        checks["a_fake_user_keeps_data"] = r["data_left_unused"] == []
        control.data.use_fake_user = False
        checks["else_it_goes"] = tool("files", "delete_objects", objects=["Control"])["data_left_unused"] == [
            "Armature Control"]
        hand.constraints.remove(follow)

    def frames():
        """Rule B19: a key at the frame shown leaves what the user moved and has not keyed on another object; a key at
        another frame sets the frame again, which drops it, and says so."""
        other = link("Other", None)
        key("Other", "location", [1, 10], [[0.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
        scene.frame_set(1)
        other.location = (0.0, 0.0, 3.0)
        r = key("Body", "location[0]", [1], [0.5])
        checks["not_dropped"] = tuple(other.location) == (0.0, 0.0, 3.0) and "notes" not in r and body.location[0] == 0.5
        r = key("Body", "location[2]", [1, 10], [0.0, 1.0])
        info["frame_note"] = r.get("notes")
        checks["dropped_and_said"] = tuple(other.location) == (0.0, 0.0, 0.0) and "changed but not keyed" in r["notes"][0]
        # Blender evaluates the action of what got a key again: an unkeyed change on it is lost, the frame set or not
        other.location = (0.0, 0.0, 3.0)
        r = key("Other", "scale", [1], [[1.0, 1.0, 1.0]])
        checks["lost_on_the_same_object_and_said"] = tuple(other.location) == (0.0, 0.0, 0.0) and \
            "not keyed on an object that got keys" in r["notes"][0]
        checks["else_nothing_said"] = "notes" not in key("Other", "scale", [1], [[1.0, 1.0, 1.0]])

    def scripts():
        """Rule B11: what the session allows, against what a Python driver that needs it does here."""
        fc = body.driver_add("pass_index")
        fc.driver.type, fc.driver.expression = "SCRIPTED", "int(str(7))"  # not a simple expression
        layer.update()
        ran = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).pass_index == 7
        info["scripts"] = {"ran": ran, "simple": fc.driver.is_simple_expression, "fail": bpy.app.autoexec_fail,
                           "said": getattr(bpy.app, "autoexec", None)}
        checks["scripts_as_here"] = ai["render"].scripts_allowed() == ran and not fc.driver.is_simple_expression
        body.driver_remove("pass_index")

    def numpy_values():
        """Rule B5: numpy's own arrays and numbers."""
        got = json.loads(ai["pyrun"].value_json({"a": np.array([[1.0, 2.0], [3.0, 4.0]]), "n": np.float32(0.5),
                                                 "i": np.int64(3), "yes": np.bool_(True)}))
        checks["numpy_is_data"] = got == {"a": [[1.0, 2.0], [3.0, 4.0]], "n": 0.5, "i": 3, "yes": True}
        data = ai["pyrun"].to_data
        long, wide, one = data(np.arange(5000)), data(np.arange(4500).reshape(1500, 3)), data(np.array(5))
        checks["numpy_is_cut"] = long[998:] == [998, 999, "... 4000 more"] and len(wide) == 1001 and \
            wide[999:] == [[2997, 2998, 2999], "... 500 more"] and one == 5

    def bpy_extras_view(scene, corner):
        from bpy_extras.object_utils import world_to_camera_view
        at = world_to_camera_view(scene, scene.camera, body.matrix_world @ mathutils.Vector(corner))
        return at.x, at.y

    layer.update()
    for step in (rotations, drivers, animated, found_names, cameras, materials, data_maps, packed_maps, deleting,
                 frames, scripts, numpy_values):
        try:
            step()
        except Exception:
            info[step.__name__ + "_error"] = traceback.format_exc()
            checks[step.__name__ + "_ran"] = False
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info)


main()
