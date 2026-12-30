# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tools that change Blender's scene, on stand-ins for Blender (root plan item 137): what would not take effect
is refused and named (rules B8 and B19), names that are not there get near ones (B3), a figure is framed whole (B7 and
B10), one lookup of materials (B10), what deleting leaves (B18). Blender itself: tests/blender/test_ai_edit_synth.py
and `cargo xtask accept blender 4b` and `13`."""

import json
import math
import re
import types
import unittest
from unittest import mock

import _support  # noqa: F401  (puts the extension on sys.path)
import test_blender_ext as ext
from ai import ToolError

space = types.SimpleNamespace


# ---------------------------------------------------------------- stand-ins

class Vector(tuple):
    def __new__(cls, values=(0.0, 0.0, 0.0)):
        return super().__new__(cls, (float(v) for v in values))

    def __add__(self, other):
        return Vector(a + b for a, b in zip(self, other))

    def __sub__(self, other):
        return Vector(a - b for a, b in zip(self, other))

    def __mul__(self, k):
        return Vector(a * k for a in self)

    def __truediv__(self, k):
        return Vector(a / k for a in self)

    @property
    def length(self):
        return math.sqrt(sum(a * a for a in self))

    def copy(self):
        return Vector(self)

    def to_track_quat(self, _track, _up):
        return space(to_matrix=lambda: space(to_4x4=lambda: Matrix(looks=self)))

    def to_4d(self):
        return self


class Matrix:
    """A matrix that only moves; `looks` is the direction an aimed object got."""

    def __init__(self, at=(0.0, 0.0, 0.0), looks=None):
        self.translation, self.looks = Vector(at), looks

    @staticmethod
    def Translation(at):
        return Matrix(at)

    @staticmethod
    def Diagonal(_scale):
        return Matrix()

    def __matmul__(self, other):
        if isinstance(other, Vector):
            return self.translation + other
        return Matrix(self.translation + other.translation, other.looks or self.looks)

    def copy(self):
        return Matrix(self.translation, self.looks)

    def to_euler(self):
        return [0.0, 0.0, 0.0]

    def to_scale(self):
        return Vector((1.0, 1.0, 1.0))


MATHUTILS = space(Vector=Vector, Matrix=Matrix)


class Curve:
    """An F-curve, or a driver when `driver` is given; its keys are linear."""

    def __init__(self, path, index=0, points=(), driver=None):
        self.data_path, self.array_index, self.driver, self.mute, self.group = path, index, driver, False, None
        self.is_valid = True
        self.keyframe_points = Points(points)

    @property
    def is_empty(self):
        return not self.keyframe_points

    def evaluate(self, frame):
        points = sorted(p.co for p in self.keyframe_points)
        for (f0, v0), (f1, v1) in zip(points, points[1:]):
            if f0 <= frame <= f1:
                return v0 + (v1 - v0) * (frame - f0) / (f1 - f0)
        return points[0][1] if frame < points[0][0] else points[-1][1]

    def update(self):
        pass


def point(frame, value):
    return space(co=(frame, value), interpolation="LINEAR", handle_left=(frame, value), handle_right=(frame, value),
                 handle_left_type="AUTO", handle_right_type="AUTO", easing="AUTO", type="KEYFRAME", back=1.70158,
                 amplitude=0.8, period=4.1, select_control_point=True, select_left_handle=True,
                 select_right_handle=True)


class Points(list):
    def __init__(self, points):
        super().__init__(point(*p) for p in points)

    def add(self, count):
        self.extend(point(0, 0.0) for _ in range(count))

    def remove(self, point):
        del self[next(i for i, p in enumerate(self) if p is point)]


class Curves(list):
    def find(self, path, index=0):  # index 0 when none is given, as Blender's
        return next((c for c in self if c.data_path == path and c.array_index == index), None)


class Part:
    """A slot, layer, strip or channelbag of an action."""

    def __init__(self, **fields):
        self.__dict__.update(fields)

    def as_pointer(self):
        return id(self)


def walk(curves):
    """An action whose one slot has these curves."""
    bag = Part(fcurves=Curves(curves))
    return space(name="Walk", library=None, users=1, bags={"slot": bag}, slots=[Part()],
                 layers=[Part(strips=[Part(channelbags=[bag])])])


def animate(block, *curves, drivers=(), tracks=()):
    """`block` with an action of these curves."""
    action = walk(curves) if curves else None
    block.animation_data = space(action=action, action_slot="slot" if curves else None, drivers=Curves(drivers),
                                 use_nla=True, nla_tracks=list(tracks))


def strip(*curves, mute=False, inner=()):
    return space(name="Walk strip", mute=mute, strips=list(inner), action_slot="slot",
                 action=space(name="Walk", bags={"slot": space(fcurves=Curves(curves))}) if curves else None)


def track(*strips, mute=False, solo=False):
    return space(name="Track", mute=mute, is_solo=solo, strips=list(strips))


def bag_for_slot(action, slot):
    return action.bags.get(slot) if action is not None and slot is not None else None


def channelbag(block):
    ad = getattr(block, "animation_data", None)
    return bag_for_slot(ad.action, ad.action_slot) if ad is not None else None


class Named(dict):
    """A collection of named things (pose.bones, key_blocks), by name."""

    def __iter__(self):
        return iter(self.values())


TRANSFORM = [ext.Prop("location", "FLOAT", array=True, unit="LENGTH"),
             ext.Prop("rotation_euler", "FLOAT", array=True, unit="ROTATION"),
             ext.Prop("rotation_quaternion", "FLOAT", array=True),
             ext.Prop("rotation_axis_angle", "FLOAT", array=True),
             ext.Prop("rotation_mode", "ENUM")]


class Placed(ext.FakeStruct):
    """What an object and a pose bone share: a place, and one of three rotations by the mode."""

    def place(self, mode):
        self.location, self.rotation_mode = [0.0, 0.0, 0.0], mode
        self.rotation_euler, self.rotation_quaternion = [0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0]
        self.rotation_axis_angle, self.scale = [0.0, 0.0, 1.0, 0.0], [1.0, 1.0, 1.0]

    def keyframe_insert(self, name, index, frame):
        path, value = self.path_from_id(name), getattr(self, name)
        if self.id_data.animation_data is None or self.id_data.animation_data.action is None:
            animate(self.id_data, Curve("made"))
            self.id_data.animation_data.action.bags["slot"].fcurves.clear()
        curves = self.id_data.animation_data.action.bags["slot"].fcurves
        for i in (range(len(value)) if index < 0 else [index]):
            curve = curves.find(path, index=i)
            if curve is None:
                curve = Curve(path, i)
                curves.append(curve)
            curve.keyframe_points[:] = [p for p in curve.keyframe_points if p.co[0] != frame]
            curve.keyframe_points.append(point(frame, value[i]))
        return True


class Bone(Placed):
    PROPS = ext.Props([ext.Prop("name", "STRING"), *TRANSFORM])

    def __init__(self, rig, name, mode="XYZ"):
        self.id_data, self.name, self.constraints = rig, name, []
        self.place(mode)

    def path_from_id(self, name):
        return f'pose.bones["{self.name}"].{name}'


class Thing(ext.FakeObject, Placed):
    """An object: `half`, half the edges of its bounding box (None: nothing to measure, for which Blender gives -1)."""
    PROPS = ext.Props([ext.Prop("name", "STRING"), *TRANSFORM, ext.Prop("hide_render", "BOOLEAN"),
                       ext.Prop("pass_index", "INT", low=0, high=32767), ext.Prop("type", "ENUM", readonly=True),
                       ext.Prop("collision_types", "ENUM", flag=True), ext.Prop("matrix_world", "FLOAT", array=True),
                       ext.Prop("data", "POINTER", points_at="ID")])

    def __init__(self, name, kind="MESH", at=(0.0, 0.0, 0.0), half=(1.0, 1.0, 1.0), parent=None, data=None, bones=()):
        super().__init__(name, kind, data)
        self.place("XYZ")
        self.id_data, self.animation_data, self.hide_render, self.pass_index = self, None, False, 0
        self.collision_types, self.constraints, self.users_collection, self.users_scene = set(), [], [], []
        self.matrix_world, self.parent, self.children, self.shown = Matrix(at), parent, [], True
        x, y, z = half or (1.0, 1.0, 1.0)
        self.bound_box = [(a * x, b * y, c * z) if half else (-1.0, -1.0, -1.0)
                          for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
        self.dimensions, self.fitted, self.selected = Vector((2 * x, 2 * y, 2 * z)), [], False
        self.pose = space(bones=Named({n: Bone(self, n) for n in bones})) if kind == "ARMATURE" else None
        if parent is not None:
            parent.children.append(self)

    @property
    def children_recursive(self):
        return [o for c in self.children for o in (c, *c.children_recursive)]

    def visible_get(self, **_):
        return self.shown

    def evaluated_get(self, graph):
        assert graph == "graph"
        return self

    def select_get(self, **_):
        return self.selected

    def select_set(self, on):
        self.selected = on

    def path_from_id(self, name):
        return name

    def camera_fit_coords(self, _graph, flat):
        self.fitted = [tuple(round(x, 4) for x in flat[i:i + 3]) for i in range(0, len(flat), 3)]
        return Vector((0.0, -10.0, 0.0)), 1.0

    def path_resolve(self, path):
        found = self
        for name, key in re.findall(r'\.?(\w+)|\["((?:[^"\\]|\\.)*)"\]', path):
            if name and not hasattr(found, name):
                raise ValueError(f"{path!r} could not be resolved")
            found = getattr(found, name) if name else found[key.replace("\\", "")]
        return found


def scene_world(*things, texts=None):
    """A World with these objects in its scene, and what set_keyframes, create_object and frame_camera use."""
    world = ext.World(texts, mathutils=MATHUTILS, channelbag=channelbag,
                      anim_utils=space(action_get_channelbag_for_slot=bag_for_slot))
    world.frames, scene = [], world.scene
    scene.render = space(fps=24, fps_base=1.0)
    scene.frame_start, scene.frame_end, scene.frame_current, scene.camera = 1, 250, 1, None

    def frame_set(frame):
        world.frames.append(frame)
        scene.frame_current = frame
    scene.frame_set = frame_set
    scene.collection = space(name="Scene Collection", library=None, children_recursive=[],
                             objects=space(link=world.add))
    scene.cursor = space(location=Vector())
    world.layer.active_layer_collection = space(collection=scene.collection)
    world.bpy.context.evaluated_depsgraph_get = lambda: "graph"
    world.data.actions, world.data.screens = ext.Blocks(), []
    world.data.cameras = space(new=FakeCamera, remove=lambda data: None)
    made = []

    def new_object(name, data):
        made.append(Thing(name, "CAMERA" if data is not None else "EMPTY", half=None, data=data))
        return made[-1]
    world.data.objects.new = new_object

    def update():  # a new object goes where its location says; an aimed one is there already
        for thing in made:
            if thing.matrix_world.looks is None:
                thing.matrix_world = Matrix(thing.location)
    world.layer.update = update

    for name in ("Mesh", "Camera", "Light"):
        setattr(world.bpy.types, name, FakeCamera if name == "Camera" else type(name, (), {}))
    for thing in things:
        world.add(thing)
    return world


class FakeCamera(ext.FakeID):
    def __init__(self, name):
        self.name, self.type, self.lens, self.ortho_scale, self.library = name, "PERSP", 50.0, 6.0, None


def person():
    """A figure from Daz Studio: its armature at the origin, a body and hair on it, a hidden helper mesh far away."""
    rig = Thing("Genesis 9", "ARMATURE", half=(0.2, 0.2, 0.2), bones=("hip", "l_hand", "r_hand", "l_forearm"))
    body = Thing("Genesis 9 Mesh", at=(0.0, 0.0, 1.0), half=(0.5, 0.25, 1.0), parent=rig)
    hair = Thing("Hair", at=(0.0, 0.0, 2.0), half=(0.25, 0.25, 0.25), parent=body)
    helper = Thing("Helper", at=(50.0, 0.0, 0.0), parent=rig)
    helper.shown = False
    return rig, body, hair, helper


class ToolCase(unittest.TestCase):
    def tool(self, world, module, tool, /, **arguments):
        blocks = getattr(getattr(world, module), tool)(space(arguments=arguments))
        return json.loads(blocks[0]["text"])

    def refused(self, world, module, tool, /, *says, **arguments):
        with self.assertRaises(ToolError, msg=arguments) as caught:
            self.tool(world, module, tool, **arguments)
        self.assertEqual(caught.exception.code, "invalid_arguments", caught.exception.message)
        for words in says:
            self.assertIn(words, caught.exception.message)
        return caught.exception.message

    def put(self, world, owner, path, value):
        return self.tool(world, "edit", "set_properties", changes=[{"object": owner, "path": path, "value": value}])


# ---------------------------------------------------------------- what would not take effect

HAND = 'pose.bones["l_hand"]'


class NoEffectTest(ToolCase):
    def both(self, world, owner, path, value, *says):
        """The refusals of set_properties and set_keyframes for one value."""
        self.refused(world, "edit", "set_properties", *says, changes=[{"object": owner, "path": path, "value": value}])
        self.refused(world, "anim", "set_keyframes", *says,
                     keys=[{"object": owner, "path": path, "frames": [1], "values": [value]}])

    def test_a_rotation_the_mode_does_not_use(self):
        # rules B8 and B19: Blender shows one of the three rotations, by rotation_mode; the others are kept and shown
        # nowhere. An imported Daz bone turns by Euler angles
        rig = person()[0]
        world = scene_world(rig)
        self.both(world, "Genesis 9", HAND + ".rotation_quaternion", [0.7, 0.7, 0.0, 0.0],
                  "'l_hand' is in rotation mode XYZ", "use rotation_euler")
        self.both(world, "Genesis 9", HAND + ".rotation_quaternion[1]", 0.7, "use rotation_euler")
        self.both(world, "Genesis 9", HAND + ".rotation_axis_angle", [1.0, 0.0, 0.0, 1.0], "use rotation_euler")
        rig.pose.bones["l_hand"].rotation_mode = "QUATERNION"
        self.both(world, "Genesis 9", HAND + ".rotation_euler[2]", 0.5, "rotation mode QUATERNION",
                  "use rotation_quaternion")
        rig.rotation_mode = "AXIS_ANGLE"
        self.both(world, "Genesis 9", "rotation_euler", [0.0, 0.0, 1.0], "rotation mode AXIS_ANGLE",
                  "use rotation_axis_angle")
        self.assertEqual((rig.rotation_euler, rig.animation_data), ([0.0, 0.0, 0.0], None))
        # the one in use is taken
        self.assertEqual(self.put(world, "Genesis 9", HAND + ".rotation_quaternion", [0.0, 1.0, 0.0, 0.0])
                         ["changes"][0]["after"], [0.0, 1.0, 0.0, 0.0])

    def test_the_mode_set_by_the_same_call_counts(self):
        # rule B8: changes run in order, so a rotation after a new rotation_mode is checked against that one
        rig = person()[0]
        world = scene_world(rig)
        turn = {"object": "Genesis 9", "path": "rotation_quaternion", "value": [0.0, 1.0, 0.0, 0.0]}
        mode = {"object": "Genesis 9", "path": "rotation_mode", "value": "QUATERNION"}
        self.refused(world, "edit", "set_properties", "changes[0]", "rotation mode XYZ", changes=[turn, mode])
        self.assertEqual(rig.rotation_mode, "XYZ")
        self.tool(world, "edit", "set_properties", changes=[mode, turn])
        self.assertEqual((rig.rotation_mode, rig.rotation_quaternion), ("QUATERNION", [0.0, 1.0, 0.0, 0.0]))

    def test_a_driven_property(self):
        # rules B8 and B19: a driver writes its value over any other; it is named with what it reads, for any item of
        # the property (drivers.find looks at item 0 when none is given)
        rig, body = person()[:2]
        reads = space(type="SCRIPTED", expression="var * 2", is_valid=True, variables=[space(targets=[
            space(id=rig, data_path='["PHMSmile"]', bone_target="")])])
        animate(body, drivers=[Curve("location", 2, driver=reads)])
        world = scene_world(rig, body)
        for path, value in (("location", [1.0, 2.0, 3.0]), ("location[2]", 3.0)):
            self.both(world, "Genesis 9 Mesh", path, value, "a driver sets location[2] ('var * 2')",
                      "'Genesis 9' [\"PHMSmile\"]")
        self.put(world, "Genesis 9 Mesh", "location[0]", 1.0)  # an item no driver has
        self.assertEqual(body.location, [1.0, 0.0, 0.0])
        body.animation_data.drivers[0].mute = True  # switched off by the user: it sets nothing
        self.put(world, "Genesis 9 Mesh", "location[2]", 4.0)
        self.assertEqual(body.location[2], 4.0)

    def test_an_animated_property(self):
        # rule B8: the next change of frame puts an animation's value back over one that is only set: set_keyframes
        # changes that. An F-curve of any item counts, one of the action or of an NLA strip on a track that is not muted
        # (of a strip that does not play, muted or not reached, Blender writes the property's default)
        rig = person()[0]
        world = scene_world(rig)
        set_hand = {"changes": [{"object": "Genesis 9", "path": HAND + ".location", "value": [1.0, 0.0, 0.0]}]}
        curve = Curve(HAND + ".location", 1, [(1, 0.0), (10, 2.0)])
        animate(rig, curve)
        self.refused(world, "edit", "set_properties", "is animated (action 'Walk')", "use set_keyframes", **set_hand)
        self.assertEqual(rig.pose.bones["l_hand"].location, [0.0, 0.0, 0.0])
        self.put(world, "Genesis 9", HAND + ".location[0]", 1.0)  # an item without a curve
        curve.mute = True
        self.tool(world, "edit", "set_properties", **set_hand)
        curve.mute = False
        for tracks, held in (([track(strip(curve))], True), ([track(strip(curve), mute=True)], False),
                             ([track(strip(curve, mute=True))], True), ([track(strip(inner=[strip(curve)]))], True),
                             ([track(strip(curve)), track(strip(), solo=True)], False)):
            animate(rig, tracks=tracks)
            if held:
                self.refused(world, "edit", "set_properties", "NLA strip 'Walk strip'", "set_keyframes", **set_hand)
            else:
                self.tool(world, "edit", "set_properties", **set_hand)
        animate(rig, tracks=[track(strip(curve))])
        rig.animation_data.use_nla = False
        self.tool(world, "edit", "set_properties", **set_hand)

    def test_a_driver_that_fails(self):
        # rules B8 and B19: a driver that failed sets nothing, so the value is taken, and the reply says that loading
        # the file may change it (Blender tries the driver again then); one that runs counts whatever its group says
        body = person()[1]
        reads = space(type="SCRIPTED", expression="var", is_valid=False, variables=[])
        animate(body, drivers=[Curve("location", 2, driver=reads)])
        world = scene_world(body)
        note = "the driver on location[2] fails and sets nothing now, so this value stays, but may change when"
        self.assertIn(note, self.put(world, "Genesis 9 Mesh", "location", [1.0, 2.0, 3.0])["changes"][0]["note"])
        self.assertEqual(body.location, [1.0, 2.0, 3.0])
        self.assertNotIn("note", self.put(world, "Genesis 9 Mesh", "location[0]", 1.5)["changes"][0])
        out = self.tool(world, "anim", "set_keyframes", keys=[
            {"object": "Genesis 9 Mesh", "path": "location", "frames": [1], "values": [[4.0, 5.0, 6.0]]}])
        self.assertIn(note, out["keys"][0]["note"])
        body.animation_data = None
        animate(body, drivers=[Curve("location", 2, driver=reads)])
        curve = body.animation_data.drivers[0]
        reads.is_valid, curve.group = True, space(mute=True)
        self.both(world, "Genesis 9 Mesh", "location[2]", 3.0, "a driver sets location[2] ('var')")
        curve.is_valid = False  # what it drives is not there
        self.assertIn(note, self.put(world, "Genesis 9 Mesh", "location[2]", 3.0)["changes"][0]["note"])

    def test_the_nla_writes_a_quaternion_whole(self):
        # rule B8: a strip with a curve of one item holds the other three as well; an action by itself does not
        rig = person()[0]
        rig.rotation_mode, world = "QUATERNION", scene_world(rig)
        curve, change = Curve("rotation_quaternion", 1, [(1, 0.0)]), ("Genesis 9", "rotation_quaternion[3]", 0.5)
        animate(rig, tracks=[track(strip(curve))])
        self.refused(world, "edit", "set_properties", "is animated (NLA strip 'Walk strip')", changes=[
            dict(zip(("object", "path", "value"), change))])
        animate(rig, curve)
        self.assertEqual(self.put(world, *change)["changes"][0]["after"], 0.5)

    def test_one_change_without_effect_refuses_all(self):
        # rule B6: every change is checked before any is made
        rig, body = person()[:2]
        world = scene_world(rig, body)
        self.refused(world, "edit", "set_properties", "changes[1]", changes=[
            {"object": "Genesis 9 Mesh", "path": "location", "value": [1.0, 1.0, 1.0]},
            {"object": "Genesis 9", "path": HAND + ".rotation_quaternion", "value": [1.0, 0.0, 0.0, 0.0]}])
        self.assertEqual(body.location, [0.0, 0.0, 0.0])

    def test_values_are_checked_as_before(self):
        # rule B8 on the checker it shares with set_modifiers and edit_shader (B20, B21): Blender applies the limits,
        # which the result says; strings, sets of flags, pointers and matrices are refused
        body = person()[1]
        world = scene_world(body)

        def says(path, value, *words):
            self.refused(world, "edit", "set_properties", *words,
                         changes=[{"object": "Genesis 9 Mesh", "path": path, "value": value}])
        says("name", "X", "rename_items")
        says("data", "X", "is a pointer property")
        says("type", "MESH", "is read-only")
        says("collision_types", ["A"], "set of flags")
        says("location", [1.0, 2.0], "takes a list of 3 values", "location[i]")
        says("location[7]", 1.0, "index 7 is out of range")
        says("hide_render[0]", True, "is not an array")
        says("hide_render", 1, "takes true or false")
        says("pass_index", 1.5, "takes a whole number")
        says("rotation_mode", 1, "takes an identifier")
        says("nope_prop", 1, "has no property 'nope_prop'")
        says("pas_index", 1, "has no property 'pas_index'", "use 'pass_index' instead")
        row = self.put(world, "Genesis 9 Mesh", "pass_index", 40000)["changes"][0]  # past the limit: not refused
        self.assertEqual((row["before"], row["after"]), (0, 40000))  # the stand-in has no limits of its own


class NearNamesTest(ToolCase):
    def test_a_bone_that_is_not_there(self):
        # rule B3: a name that is not there is answered with the ones to use instead: Rigify and Blender write the side
        # behind the name, Daz Studio in front of it
        rig = person()[0]
        world = scene_world(rig)
        for wrong, right in (("hand.L", "l_hand"), ("RightHand", "r_hand"), ("Hip", "hip"), ("forearm.L", "l_forearm")):
            said = self.refused(world, "anim", "set_keyframes", f"pose.bones has no '{wrong}'", f"use '{right}' instead",
                                keys=[{"object": "Genesis 9", "path": f'pose.bones["{wrong}"].location', "remove": [1, 2]}])
            self.assertTrue(said.startswith("keys[0]: "), said)
        self.refused(world, "edit", "set_properties", "use 'l_hand' instead", changes=[
            {"object": "Genesis 9", "path": 'pose.bones["hand.L"].location', "value": [0.0, 0.0, 0.0]}])
        self.refused(world, "edit", "set_properties", "'nothing' is not found", changes=[
            {"object": "Genesis 9", "path": "nothing.location", "value": [0.0, 0.0, 0.0]}])

    def test_objects_and_materials(self):
        # rules B3, B10 and B21
        world = scene_world(*person())
        for wrong, right in (("Genesis9", "use one of these instead: 'Genesis 9', 'Genesis 9 Mesh'"),
                             ("Hiar", "use 'Hair' instead")):
            self.refused(world, "edit", "set_properties", f"no object named '{wrong}'", right,
                         changes=[{"object": wrong, "path": "location", "value": [0, 0, 0]}])
        world.material("Body Skin", users=0)
        self.refused(world, "shader", "edit_shader", "no material named 'BodySkin'", "use 'Body Skin' instead",
                     material="BodySkin")
        with mock.patch.object(ext.FakeID, "bl_rna", space(properties={"name": space(length_max=256)})):
            self.refused(world, "edit", "rename_items", "no object named 'hair'", "use 'Hair' instead",
                         renames=[{"from": "hair", "to": "Wig"}])

    def test_near_names(self):
        # rule B3: the same words with a side as l or r come first, then names that hold it, then ones spelled like it;
        # at most 10
        near = scene_world().tools.near_names
        self.assertEqual(near("upper_arm.L", ["r_upperarm", "l_upperarm", "l_forearm"])[0], "l_upperarm")
        self.assertEqual(near("lHand", ["l_hand", "r_hand"])[0], "l_hand")
        self.assertEqual(near("finger", [f"l_finger{i}" for i in range(20)]), [f"l_finger{i}" for i in range(10)])
        self.assertEqual(near("zzz", ["l_hand", "hip"]), [])
        self.assertEqual(near("身体", ["头发", "身体.001"]), ["身体.001"])

    def test_the_bones_of_an_armature(self):
        # rule B3: get_object_details names an armature's bones, at most max_items, with how many there are
        rig = person()[0]
        rig.data = space(bones=[space(name=n) for n in ("hip", "l_hand", "r_hand")], pose_position="POSE",
                         display_type="OCTAHEDRAL")
        details = scene_world(rig).tools._data_details
        kind, out = details(rig, 2)
        self.assertEqual((kind, out["bones"], out["bones_total"]), ("armature", ["hip", "l_hand"], 3))


# ---------------------------------------------------------------- framing and aiming

class MeasureTest(ToolCase):
    def camera(self, at=(0.0, -5.0, 1.0)):
        return Thing("Camera", "CAMERA", at=at, half=None, data=FakeCamera("Camera"))

    def test_a_figure_is_framed_whole(self):
        # rule B10: a figure's armature, which carries its name, has no size of its own: the shown geometry on it is
        # measured, body and hair, not the hidden helper. The body goes from z 0 to 2, the hair on it up to 2.25
        camera = self.camera()
        world = scene_world(*person(), camera)
        out = self.tool(world, "edit", "frame_camera", camera="Camera", objects=["Genesis 9"], margin=0)
        low = [min(p[i] for p in camera.fitted) for i in range(3)]
        high = [max(p[i] for p in camera.fitted) for i in range(3)]
        self.assertEqual((low, high), ([-0.5, -0.25, 0.0], [0.5, 0.25, 2.25]))
        self.assertEqual((out["centre"], out["size"]), ([0.0, 0.0, 1.125], [1.0, 0.5, 2.25]))
        self.assertEqual(out["measured"], {"Genesis 9": "the geometry on it: Genesis 9 Mesh, Hair"})
        self.assertNotIn("measured", self.tool(world, "edit", "frame_camera", camera="Camera", objects=["Hair"]))

    def test_an_armature_without_geometry(self):
        # rule B10: measured by its posed, shown bones
        rig, camera = Thing("rig", "ARMATURE", half=(0.5, 0.5, 2.0)), self.camera()
        out = self.tool(scene_world(rig, camera), "edit", "frame_camera", camera="Camera", objects=["rig"])
        self.assertEqual((out["size"], out["measured"]), ([1.0, 1.0, 4.0], {"rig": "its bones"}))

    def test_nothing_to_frame(self):
        # rule B10: something without a size is refused and nothing moves; one place can still be aimed at. An armature
        # with no bone shown and a mesh without vertices have nothing either (Blender gives -1 throughout)
        camera = self.camera()
        empty, bare = Thing("Target", "EMPTY", at=(0.0, 0.0, 1.0), half=None), Thing("rig", "ARMATURE", half=None)
        world = scene_world(camera, empty, bare, Thing("No Vertices", half=None))
        for name in ("Target", "rig", "No Vertices"):
            self.refused(world, "edit", "frame_camera", f"'{name}' has no size to frame", "mode aim",
                         camera="Camera", objects=[name])
        self.assertEqual((tuple(camera.matrix_world.translation), camera.fitted), ((0.0, -5.0, 1.0), []))
        out = self.tool(world, "edit", "frame_camera", camera="Camera", objects=["Target"], mode="aim")
        self.assertEqual((out["measured"], tuple(camera.matrix_world.looks)),
                         ({"Target": "its origin: it has no size"}, (0.0, 5.0, 0.0)))

    def test_a_new_camera_aims_at_the_middle_of_a_figure(self):
        # rule B7: aim_at measures as frame_camera does
        world = scene_world(*person())
        out = self.tool(world, "edit", "create_object", kind="camera", location=[0.0, -4.0, 1.125],
                        aim_at="Genesis 9")
        made = next(o for o in world.data.objects if o.name == "Camera")
        self.assertEqual(tuple(made.matrix_world.looks), (0.0, 4.0, 0.0))
        self.assertIn("'Genesis 9' was measured by the geometry on it: Genesis 9 Mesh, Hair", out["notes"])

    def test_the_first_camera_is_the_scene_camera(self):
        # rule B7: without one render_image and frame_camera find none; a scene that has one keeps it
        world = scene_world()
        out = self.tool(world, "edit", "create_object", kind="camera", name="Shot")
        self.assertEqual(world.scene.camera.name, "Shot")
        self.assertIn("the scene had no camera: this is its camera now", out["notes"])
        out = self.tool(world, "edit", "create_object", kind="camera", name="Second")
        self.assertEqual(world.scene.camera.name, "Shot")
        self.assertNotIn("notes", out)
        self.tool(scene_world(), "edit", "create_object", kind="empty")  # not a camera: nothing to say

    def test_a_failed_camera_is_not_the_scene_camera(self):
        # rule B6
        world = scene_world()

        class Failing(ext.Blocks):
            def __contains__(self, item):
                raise RuntimeError("planted")
        world.layer.objects = Failing()
        with self.assertRaises(RuntimeError):
            self.tool(world, "edit", "create_object", kind="camera", name="Shot")
        self.assertIsNone(world.scene.camera)
        self.assertEqual([o.name for o in world.data.objects.removed], ["Shot"])


# ---------------------------------------------------------------- set_keyframes (B19)

class KeysTest(ToolCase):
    def keys(self, world, *items, **more):
        return self.tool(world, "anim", "set_keyframes", keys=list(items), **more)

    def test_items_of_one_property(self):
        # rule B19: two items may key different indexes of a property, not the same one
        body = person()[1]
        world = scene_world(body)

        def item(path, *values, frames=(1,)):
            return {"object": "Genesis 9 Mesh", "path": path, "frames": list(frames), "values": list(values)}
        out = self.keys(world, item("location[0]", 1.0), item("location[2]", 3.0))
        self.assertEqual([row["path"] for row in out["keys"]], ["location[0]", "location[2]"])
        curves = body.animation_data.action.bags["slot"].fcurves
        self.assertEqual([(c.data_path, c.array_index, c.keyframe_points[0].co) for c in curves],
                         [("location", 0, (1, 1.0)), ("location", 2, (1, 3.0))])
        for items in ((item("location[0]", 1.0), item("location[0]", 2.0)),
                      (item("location[0]", 1.0), item("location", [1.0, 1.0, 1.0]))):
            self.refused(world, "anim", "set_keyframes", "keys[1]: the same property as keys[0]", keys=list(items))

    def test_the_frame_is_set_only_when_it_must_be(self):
        # rule B19: setting the frame drops what the user changed and has not keyed on anything animated
        rig = person()[0]
        world = scene_world(rig)
        hand = {"object": "Genesis 9", "path": HAND + ".location"}
        out = self.keys(world, dict(hand, frames=[1], values=[[1.0, 0.0, 0.0]]))  # the frame shown
        self.assertEqual(world.frames, [])
        self.assertNotIn("notes", out)
        out = self.keys(world, dict(hand, frames=[1, 10], values=[[1.0, 0.0, 0.0], [2.0, 0.0, 0.0]]))
        self.assertEqual(world.frames, [1])
        self.assertIn("changed but not keyed", out["notes"][0])
        self.keys(world, dict(hand, remove=[10, 10]))
        self.assertEqual(world.frames, [1, 1])
        self.tool(world, "anim", "set_keyframes", timeline={"fps": 30})  # nothing the frame changes
        self.assertEqual(world.frames, [1, 1])
        self.tool(world, "anim", "set_keyframes", timeline={"frame": 5})
        self.assertEqual(world.frames, [1, 1, 5])

    def test_a_failed_call_sets_no_frame(self):
        # rule B6: a failed call drops nothing either
        rig = person()[0]
        world = scene_world(rig)
        rig.pose.bones["l_hand"].keyframe_insert = lambda name, index, frame: False
        with self.assertRaises(ToolError):
            self.keys(world, {"object": "Genesis 9", "path": HAND + ".location", "frames": [1, 10],
                              "values": [[1.0, 0.0, 0.0], [2.0, 0.0, 0.0]]})
        self.assertEqual((world.frames, rig.pose.bones["l_hand"].location), ([], [0.0, 0.0, 0.0]))


# ---------------------------------------------------------------- materials (B10) and deleting (B18)

class MaterialTest(ToolCase):
    def world(self, *names):
        world = scene_world(Thing("Cube", data=space(materials=[], library=None, name="Cube")))
        for name in names:
            world.material(name, users=0)
        world.made = []
        world.data.materials.new = lambda name: world.made.append(name) or world.material(name, users=0)
        return world

    def assign(self, world, name):
        world.scene.objects[0].material_slots = [space(material=None, link="DATA")]
        return self.tool(world, "edit", "set_material", material=name, objects=["Cube"])

    def test_a_name_with_other_capitals(self):
        # rule B10: "body" is the material "Body", not a new one beside it; the exact name wins; several that differ
        # only by capitals are refused with their names
        world = self.world("Body")
        out = self.assign(world, "body")
        self.assertEqual((out["material"], out["created"], world.made), ("Body", False, []))
        self.assertEqual(world.scene.objects[0].material_slots[0].material.name, "Body")
        world = self.world("Body", "body")
        self.assertEqual(self.assign(world, "body")["material"], "body")
        self.refused(world, "edit", "set_material", "2 materials match 'BODY': Body, body", material="BODY",
                     objects=["Cube"])
        self.assertEqual(world.made, [])

    def test_one_lookup(self):
        # rules B10 and B21: set_material and edit_shader find a material alike
        for name in ("edit.py", "shader.py"):
            self.assertIn("tools.find_material(", ext.source(name))
            self.assertNotIn("in bpy.data.materials if", ext.source(name))


class DeleteTest(ToolCase):
    def preview(self, world, *names):
        return self.tool(world, "files", "delete_objects", objects=list(names))

    def test_constraints_of_bones(self):
        # rule B18: a figure whose bones follow the Rigify rig that goes is named, with the bone
        rig = person()[0]
        control = Thing("Genesis 9 Rig", "ARMATURE")
        follow = space(name="Follow", target=control, bl_rna=space(properties=ext.Props(
            [ext.Prop("target", "POINTER", points_at="Object")])))
        rig.pose.bones["l_hand"].constraints = [follow]
        out = self.preview(scene_world(rig, control), "Genesis 9 Rig")
        self.assertEqual(out["affected"], [{"object": "Genesis 9", "bone": "l_hand", "constraint": "Follow",
                                            "points_at": ["Genesis 9 Rig"]}])

    def test_data_with_a_fake_user_stays(self):
        # rule B18: data only the deleted objects use goes when the file is saved; a fake user keeps it
        world = scene_world()
        lost, kept = ext.FakeMesh(world, "Lost"), ext.FakeMesh(world, "Kept")
        kept.use_fake_user, kept.users = True, 2
        world.add(Thing("A", data=lost))
        world.add(Thing("B", data=kept))
        self.assertEqual(self.preview(world, "A", "B")["data_left_unused"], ["FakeMesh Lost"])


if __name__ == "__main__":
    unittest.main()
