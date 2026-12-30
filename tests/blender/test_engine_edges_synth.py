# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan items 119 and 139, on the generated cube figure: a figure for Unity or Unreal (engine.py) from a scene that is not
tidy, each case in a scene of its own.

- The scene ends as it was: an NLA strip being tweaked, Pose Mode, a picture that cannot be deleted, no folder for the
  pictures, a mesh called `root`; Bake ARKit Shape Keys (arkit_bake.py) leaves it so too.
- The file has what Blender shows: hidden parts shown again, a geograft's holes without the geograft, the correctives of
  clothes on a hidden body, mirrored props and figures, a shape key shown alone, a slider with a driver, bones turned in
  another order, muted correctives, the animation of an armature at rest.
- What it cannot have is said: modifiers, bones of the user's own, things on the Rigify rig, values set to 0, a formula
  that cannot be worked out, pictures over several tiles, more bones than an engine takes unless told to, what is only in
  collections that are left out.
- Unreal makes one shape of those of one name: those that mean something else have other names there.
- Files another program holds: the message names the right one and the old set stays whole.
- Plan item 139, read back from the files: pictures of two exports in one folder; what an export before this one wrote and
  this one does not, and names in its list that are not ours; faces and meshes whose material shows nothing; what pictures
  cannot have, pictures without a file, UV maps left out, keys on the body's shape; names of shapes, meshes and materials as
  both engines take them; nodes that name no UV map; one control id with two formulas.
- Plan item 145, read back from the files: correctives whose shape key has a vertex group; names of materials that are one
  for an engine, without pictures; a bone called `root`; a list of pictures that cannot be read, 20,000 levels deep too.

Run: cargo xtask blender-run --version all tests/blender/test_engine_edges_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import json
import math
import os
import re
import sys
import tempfile
import traceback
import types

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package, sliders  # noqa: E402

TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
CASES = []


def case(f):
    CASES.append(f)
    return f


class Cube:
    """The cube figure with a geograft and a shirt, in an empty scene; `change`: what to make of the package's JSON"""

    def __init__(self, tmp, name, change=str):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.engine = importlib.import_module(_ext.MODULE + ".engine")
        self.importer.arkit.TABLES["Genesis9"] = TABLE
        self.folder = os.path.join(tmp, name)
        source = os.path.join(self.folder, "package")
        whole = synth.cube_figure_package(sliders=True, graft=True, shirt=True)
        package.write_package(source, *json.loads(change(json.dumps(whole))))
        r = self.importer.import_package(source, bpy.context)
        self.rig = bpy.data.objects[r["armatures"]["CubeFigure"]]
        self.body, self.cap, self.shirt = (bpy.data.objects[r["objects"][i]["object"]]
                                           for i in ("CubeFigure", "CubeCap", "CubeShirt"))
        bpy.context.view_layer.objects.active = self.body
        self.path = os.path.join(self.folder, "cube.fbx")

    def update(self):
        self.rig.update_tag()
        bpy.context.view_layer.update()

    def key(self, bone="upper"):
        pb = self.rig.pose.bones[bone]
        for f, a in ((1, 5), (4, 60)):
            pb.rotation_euler[0] = math.radians(a)
            pb.keyframe_insert("rotation_euler", frame=f)
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 4

    def held(self, name, bone="tip", scale=(1.0, 1.0, 1.0), parent=None):
        """A pyramid made in Blender in the hand of a bone; its base is one face, all of them look outwards"""
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.2, 0), (0, 0, 0.3)], [], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])
        me.materials.append(bpy.data.materials.new(name))
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        o.parent, o.parent_type, o.parent_bone = parent or self.rig, "BONE", bone
        o.scale = scale
        bpy.context.view_layer.update()
        return o

    def export(self, **options):
        return self.engine.export(bpy.context, self.rig, self.path, options.pop("target", "UNITY"), **options)

    def quiet(self, info, **options):
        """(the report, whether the scene is as it was)"""
        before = E.snapshot(bpy.context)
        try:
            r = self.export(**options)
        except Exception as e:  # noqa: BLE001
            r = e
            info["raised"] = f"{type(e).__name__}: {e}"
        differs = E.changed(before, E.snapshot(bpy.context))
        if differs:
            info["changed"] = differs[:6]
        return r, not differs


def said(r, *words):
    return isinstance(r, dict) and any(all(w in text for w in words) for text in r["warnings"])


def volume(file, mesh):
    """Six times the volume the faces of a mesh of the file close, below 0 when they look inwards"""
    m = file.meshes[mesh]
    p, total = np.array(m["verts"]), 0.0
    for f in m["faces"]:
        for i in range(1, len(f) - 1):
            total += float(np.dot(p[f[0]], np.cross(p[f[i]], p[f[i + 1]])))
    return total


# ------------------------------------------------------------------ the scene

@case
def tweak_mode(c, info):
    c.key()
    ad = c.rig.animation_data
    track = ad.nla_tracks.new()
    strip = track.strips.new("walk", 1, ad.action)
    ad.action = None
    ad.nla_tracks.active = track
    strip.select = True
    c.rig.select_set(True)
    ad.use_tweak_mode = True
    assert ad.use_tweak_mode
    r, same = c.quiet(info)
    r2, same2 = c.quiet(info, animation=True)
    return {"exports": isinstance(r, dict) and isinstance(r2, dict), "scene": same and same2 and ad.use_tweak_mode}


@case
def pose_mode(c, info):
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="POSE")
    r, same = c.quiet(info)
    return {"exports": isinstance(r, dict), "scene": same and bpy.context.mode == "POSE"}


@case
def baked(c, info):
    """Bake ARKit Shape Keys, with a strip being tweaked, in Pose Mode and with the armature at rest, a pose by hand"""
    want = importlib.import_module(_ext.MODULE + ".arkit_bake")

    def shapes():
        r = want.bake(bpy.context, c.rig)
        out = {n: [[tuple(p.co) for p in k.points] for k in bpy.data.objects[o].data.shape_keys.key_blocks]
               for n, o in r["objects"].items()}
        coll = bpy.data.collections[r["collection"]]
        for o in list(coll.objects):
            data, kind = o.data, o.type
            bpy.data.objects.remove(o)
            (bpy.data.meshes if kind == "MESH" else bpy.data.armatures).remove(data)
        bpy.data.collections.remove(coll)
        bpy.context.view_layer.update()
        return out

    plain = shapes()
    c.key()
    ad = c.rig.animation_data
    track = ad.nla_tracks.new()
    strip = track.strips.new("walk", 1, ad.action)
    ad.action = None
    ad.nla_tracks.active, strip.select = track, True
    c.rig.select_set(True)
    ad.use_tweak_mode = True
    c.rig.data.pose_position = "REST"
    c.rig["jawLeft"] = 0.3
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="POSE")
    before = E.snapshot(bpy.context)
    got = shapes()
    differs = E.changed(before, E.snapshot(bpy.context))
    info["changed"] = differs[:6]
    return {"scene": not differs and bpy.context.mode == "POSE", "as at rest": all(
        E.off(np.array(plain[n]), np.array(got[n])) < 1e-6 for n in plain)}


@case
def picture_cannot_be_deleted(c, info):
    real, write = os.remove, c.engine._write_fbx

    def held(path, *a, **k):
        if path.endswith((".png", ".tmp")):
            raise PermissionError(13, "held by another program", path)
        return real(path, *a, **k)

    def broken(*_a):
        raise c.engine.EngineError("no space left")

    os.remove, c.engine._write_fbx = held, broken
    try:
        r, same = c.quiet(info, textures=64)
    finally:
        os.remove, c.engine._write_fbx = real, write
    return {"says why": isinstance(r, c.engine.EngineError) and "no space left" in str(r), "scene": same}


@case
def no_folder_for_pictures(c, info):
    with open(os.path.join(c.folder, "Textures"), "w", encoding="ascii") as f:
        f.write("a file")
    r, same = c.quiet(info, textures=64)
    return {"refuses": isinstance(r, c.engine.EngineError) and "Textures" in str(r), "scene": same}


@case
def mesh_called_root(c, info):
    c.shirt.name = "root"
    r, same = c.quiet(info)
    names = [m["name"] for m in r["meshes"]] if isinstance(r, dict) else []
    info["names"] = names
    return {"exports": len(names) == 2, "scene": same and c.shirt.name == "root"}


@case
def bone_called_root(c, info):
    """The armature is a node of that name already: an engine finds its bones by their names"""
    c = Cube(c.folder, "renamed", lambda text: text.replace('"upper"', '"root"').replace('"upper:', '"root:'))
    c.key("root")
    out = {"means something": "dbb_center" in c.rig.data.bones["root"]}
    for target in ("UNITY", "UNREAL"):
        r, same = c.quiet(info, target=target, animation=True)
        file, data = E.File(r["path"]), E.load(r["correctives"])
        listed = {b["name"] for b in data["bones"]}
        read = {i["bone"] for x in data["controls"] for i in x["inputs"] if "bone" in i}
        skin = {bone for bone, *_ in file.meshes[c.body.name]["skin"]}
        turns = {round(v, 1) for a in "XYZ" for v in file.curves.get(("root_2", "Lcl Rotation", a), {}).values()}
        info[target] = [file.bones, sorted(listed), sorted(read), sorted(skin), sorted(turns)]
        out[f"{target}: a node of its own"] = file.bones == {"lower": "root", "root_2": "lower", "tip": "root_2",
                                                             "flap": "root_2"} and file.nodes["root"]["parent"] is None
        out[f"{target}: it has its skin and its keys"] = "root_2" in skin and "root" not in skin and len(turns) > 2
        out[f"{target}: the same in both files"] = "root_2" in read and read <= listed <= set(file.bones)
        out[f"{target}: scene"] = same
    return out


# ------------------------------------------------------------------ what Blender shows

def _hide_faces(c):
    hidden = importlib.import_module(_ext.MODULE + ".hidden")
    marks = [i == 0 for i in range(len(c.shirt.data.polygons))]
    c.importer._set_attribute(c.shirt.data, hidden.FACES, "BOOLEAN", "FACE", marks)
    hidden._modifier(c.shirt)
    return next(m for m in c.shirt.modifiers if m.name.startswith(hidden.MODIFIER))


def _faces(c, name, **options):
    return len(E.File(c.export(**options)["path"]).meshes[name]["faces"])


@case
def hidden_parts_shown(c, info):
    whole = _faces(c, c.shirt.name)
    m = _hide_faces(c)
    less = _faces(c, c.shirt.name)
    m.show_viewport = m.show_render = False
    again = _faces(c, c.shirt.name)
    c.shirt.modifiers.remove(m)
    gone = _faces(c, c.shirt.name)
    info["faces"] = [whole, less, again, gone]
    return {"hidden ones stay out": less == whole - 1, "shown again are in": again == whole and gone == whole}


@case
def graft_removed(c, info):
    m = E.File(c.export()["path"]).meshes[c.body.name]
    bare = len(c.body.data.polygons)
    bpy.data.objects.remove(c.cap)
    for mod in list(c.body.modifiers):
        if mod.type == "NODES":
            c.body.modifiers.remove(mod)
    c.update()
    now = _faces(c, c.body.name)
    info["faces"] = [len(m["faces"]), bare, now]
    return {"no hole": now == bare}


@case
def clothes_only(c, info):
    r = c.export()
    want = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name]
    c.body.hide_set(True)
    r, same = c.quiet(info)
    got = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name] if isinstance(r, dict) else None
    info["shapes"] = [want, got]
    return {"means something": bool(want), "its correctives": got == want, "scene": same}


@case
def mirrored_prop(c, info):
    c.held("Plain"), c.held("Mirrored", scale=(-1.0, 1.0, 1.0))
    r = c.export()
    file = E.File(r["path"])
    info["volume"] = {n: volume(file, n) for n in ("Plain", "Mirrored")}
    return {"plain looks outwards": info["volume"]["Plain"] > 0, "mirrored looks outwards": info["volume"]["Mirrored"] > 0}


@case
def mirrored_figure(c, info):
    c.held("Plain")
    c.rig.scale = (-1.0, 1.0, 1.0)
    c.update()
    r, same = c.quiet(info)
    if not isinstance(r, dict):
        return {"refuses": isinstance(r, c.engine.EngineError) and "mirrored" in str(r), "scene": same}
    file = E.File(r["path"])
    top = max(p[1] for p in file.meshes[c.body.name]["verts"])
    info["file"] = {"volume": volume(file, "Plain"), "top": top}
    return {"upright and outwards": top > 1.0 and info["file"]["volume"] > 0, "scene": same}


@case
def shape_key_alone(c, info):
    want = E.File(c.export()["path"]).meshes[c.body.name]
    keys = c.body.data.shape_keys.key_blocks
    c.body.active_shape_key_index = next(i for i, k in enumerate(keys) if i and any(
        (a.co - b.co).length > 1e-4 for a, b in zip(k.points, keys[0].points)))
    c.body.show_only_shape_key = True
    c.update()
    r, same = c.quiet(info)
    got = E.File(r["path"]).meshes[c.body.name]
    info["shapes"] = [sorted(want["shapes"]), sorted(got["shapes"])]
    info["off_cm"] = E.off(np.array(want["verts"]), np.array(got["verts"]))
    return {"as without it": set(got["shapes"]) == set(want["shapes"]) and info["off_cm"] < E.TOL_CM,
            "scene": same and c.body.show_only_shape_key}


@case
def slider_with_a_driver(c, info):
    want = E.File(c.export()["path"]).meshes[c.body.name]
    d = c.rig.driver_add('["jawOpen"]').driver
    d.expression = "0.7"
    c.update()
    r, same = c.quiet(info)
    got = E.File(r["path"]).meshes[c.body.name]
    info["shapes"] = [sorted(want["shapes"]), sorted(got["shapes"])]
    return {"as without it": set(got["shapes"]) == set(want["shapes"]) and
            E.off(np.array(want["verts"]), np.array(got["verts"])) < E.TOL_CM, "scene": same}


@case
def other_rotation_mode(c, info):
    want = {b["name"]: b["order"] for b in E.load(c.export()["correctives"])["bones"]}
    for i, n in enumerate(want):
        c.rig.pose.bones[n].rotation_mode = ("QUATERNION", "ZYX")[i % 2]
    r, same = c.quiet(info)
    got = {b["name"]: b["order"] for b in E.load(r["correctives"])["bones"]}
    info["orders"] = [want, got]
    return {"means something": bool(want), "Daz's order": got == want, "scene": same}


@case
def muted_corrective(c, info):
    r = c.export()
    shape = next(s for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name)["shape"]
    c.shirt.data.shape_keys.key_blocks[shape].mute = True
    r, same = c.quiet(info)
    got = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name]
    info["shapes"] = [shape, got]
    return {"left out": shape not in got and shape not in E.File(r["path"]).meshes[c.shirt.name]["shapes"], "scene": same}


@case
def armature_at_rest(c, info):
    c.key()
    c.rig.data.pose_position = "REST"
    r, same = c.quiet(info, animation=True)
    file = E.File(r["path"], 24.0)
    moving = [n for (n, *_), v in file.curves.items() if n == "upper" and max(v.values()) - min(v.values()) > 1.0]
    info["moving"] = moving
    return {"moves": bool(moving), "scene": same and c.rig.data.pose_position == "REST"}


# ------------------------------------------------------------------ what the file cannot have

@case
def modifiers(c, info):
    prop = c.held("Half")
    prop.modifiers.new("Mirror", "MIRROR")
    c.shirt.modifiers.new("Thick", "SOLIDIFY")
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    triangles = {m["name"]: m["triangles"] for m in r["meshes"]}
    # four faces and their mirror images; Blender has the one on the mirror's plane once
    return {"props have theirs": triangles["Half"] == 7 and not said(r, "Half"),
            "clothes: said": said(r, c.shirt.name), "own ones are not": not said(r, c.body.name), "scene": same}


@case
def bones_of_the_users(c, info):
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="EDIT")
    b = c.rig.data.edit_bones.new("skirt")
    b.head, b.tail, b.parent = (0, 0, 0), (0, 0, 0.1), c.rig.data.edit_bones["upper"]
    bpy.ops.object.mode_set(mode="OBJECT")
    c.shirt.vertex_groups.new(name="skirt").add([0, 1], 1.0, "REPLACE")
    c.held("Chain", bone="skirt")
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    return {"named": said(r, "skirt", c.shirt.name) and said(r, "skirt", "Chain") and not said(r, "no bone", "Chain"),
            "scene": same}


@case
def on_the_rigify_rig(c, info):
    data = bpy.data.armatures.new("Controls")
    controls = bpy.data.objects.new("Controls", data)
    bpy.context.scene.collection.objects.link(controls)
    bpy.context.view_layer.objects.active = controls
    bpy.ops.object.mode_set(mode="EDIT")
    b = data.edit_bones.new("hand_fk.L")
    b.head, b.tail = (0, 0, 0), (0, 0, 0.1)
    bpy.ops.object.mode_set(mode="OBJECT")
    con = c.rig.pose.bones["tip"].constraints.new("COPY_TRANSFORMS")
    con.name, con.target, con.subtarget = "DBB Rigify", controls, "hand_fk.L"
    controls["dbb_figure"], c.rig["dbb_rigify"] = c.rig.name, controls.name
    c.held("Sword", bone="hand_fk.L", parent=controls)
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    return {"named": said(r, "Sword"), "scene": same}


@case
def left_out_collections(c, info):
    scene = bpy.context.scene.collection
    excluded, unseen = (bpy.data.collections.new(n) for n in ("Excluded", "Unseen"))
    c.held("Cup"), c.held("Ring")
    for coll, objs in ((excluded, (c.shirt, bpy.data.objects["Cup"])), (unseen, (bpy.data.objects["Ring"],))):
        scene.children.link(coll)
        for o in objs:
            for old in o.users_collection:
                old.objects.unlink(o)
            coll.objects.link(o)
    before = c.export(textures=0)
    bpy.context.view_layer.layer_collection.children["Excluded"].exclude = True
    unseen.hide_viewport = True
    c.update()
    r, same = c.quiet(info)
    info["warnings"], info["meshes"] = r["warnings"], [m["name"] for m in r["meshes"]]
    for o in (c.cap,):  # the geograft is part of the body wherever it is
        for old in o.users_collection:
            old.objects.unlink(o)
        excluded.objects.link(o)
    c.update()
    again, same2 = c.quiet(info)
    triangles = [next(m["triangles"] for m in x["meshes"] if m["name"] == c.body.name) for x in (before, again)]
    info["triangles"] = triangles
    return {"named": all(said(r, "Hidden", n) for n in (c.shirt.name, "Cup", "Ring")), "not in the file": info["meshes"] == [
        c.body.name], "a geograft stays": triangles[0] == triangles[1], "scene": same and same2}


@case
def one_name_two_meanings(c, info):
    """The shirt's corrective gets the name of one of the body's that follows something else, in other case"""
    def shapes(r, mesh):
        return {s["shape"]: (s["control"], round(s["less"], 6)) for s in E.load(r["correctives"])["shapes"] if s["mesh"] == mesh}

    first = c.export()
    body, shirt = shapes(first, c.body.name), shapes(first, c.shirt.name)
    info["correctives"] = [body, shirt]
    ours, theirs = next((a, b) for a in body if a not in shirt for b in shirt if b not in body)
    c.shirt.data.shape_keys.key_blocks[theirs].name = ours.upper()
    kept = json.loads(c.shirt[c.importer.FORMULAS])
    for m in kept["morphs"]:
        if m["name"] == theirs:
            m["name"] = ours.upper()
    c.shirt[c.importer.FORMULAS] = json.dumps(kept)
    c.update()
    out = {}
    for target in ("UNITY", "UNREAL"):
        r = c.export(target=target)
        out[target] = {n: sorted(E.File(r["path"]).meshes[n]["shapes"]) for n in (c.body.name, c.shirt.name)}
        meaning = {}
        for mesh in (c.body.name, c.shirt.name):
            for name, what in shapes(r, mesh).items():
                meaning.setdefault(name.lower(), set()).add(what)
        out[target, "clash"] = [n for n, whats in meaning.items() if len(whats) > 1]
    info["shapes"] = {str(k): v for k, v in out.items()}
    names = {n for its in (out["UNREAL"][c.body.name], out["UNREAL"][c.shirt.name]) for n in its}
    return {"means something": bool(out["UNITY", "clash"]), "Unreal: names of their own": not out["UNREAL", "clash"],
            "Unreal: ARKit names stay": {"jawLeft", "jawOpen"} <= set(out["UNREAL"][c.shirt.name]) & set(out["UNREAL"][c.body.name]),
            "Unity: names as they are": ours.upper() in out["UNITY"][c.shirt.name] and ours.upper() not in names}


@case
def values_set_to_0(c, info):
    c.rig["jawLeft"] = 0.4
    c.update()
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    still = said(r, "jawLeft")
    c.rig["jawLeft"] = 0.0
    c.key()
    happy = sliders.property_name("CubeFigure:Happy")
    for name in ("jawLeft", happy):
        for f, v in ((1, 0.0), (4, 1.0)):
            c.rig[name] = v
            c.rig.keyframe_insert(f'["{name}"]', frame=f)
    r = c.export(animation=True)
    info["animated"] = r["warnings"]
    return {"said": still, "animated without its shape: said": said(r, "Happy"),
            "animated with its shape: not said": not said(r, "jawLeft"), "scene": same}


@case
def formula_that_cannot_be(c, info):
    real = c.engine.engine.driven

    def cycle(chains, fixed):
        raise importlib.import_module(_ext.MODULE + ".dbb_format.formula").FormulaError("cycle through control X")

    c.engine.engine = types.SimpleNamespace(**{k: getattr(c.engine.engine, k) for k in dir(c.engine.engine) if k[0] != "_"})
    c.engine.engine.driven = cycle
    r, same = c.quiet(info)
    c.engine.engine.driven = real
    return {"the rest is there": isinstance(r, dict) and said(r, "cycle through"), "scene": same}


@case
def several_tiles(c, info):
    path = os.path.join(c.folder, "own.1001.png")
    for tile in ("1001", "1002"):
        im = bpy.data.images.new("t", 16, 16)
        im.filepath_raw, im.file_format = path.replace("1001", tile), "PNG"
        im.save()
        bpy.data.images.remove(im)
    mat = bpy.data.materials.new("Tiled")
    mat.use_nodes = True
    n = mat.node_tree.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path)
    n.image.source = "TILED"
    if n.image.tiles.get(1002) is None:
        n.image.tiles.new(1002)
    bsdf = next(x for x in mat.node_tree.nodes if x.bl_idname == "ShaderNodeBsdfPrincipled")
    mat.node_tree.links.new(n.outputs["Color"], bsdf.inputs["Base Color"])
    me = c.shirt.data
    me.materials.clear()
    me.materials.append(mat)
    uv = me.uv_layers.active.uv
    for i, p in enumerate(me.polygons):
        for k, loop in enumerate(p.loop_indices):
            uv[loop].vector = (i % 2 + (0.1, 0.9, 0.9, 0.1)[k % 4], (0.1, 0.1, 0.9, 0.9)[k % 4])
    r, same = c.quiet(info, textures=64)
    info["warnings"] = r["warnings"] if isinstance(r, dict) else None
    return {"said": said(r, "Tiled"), "scene": same}


@case
def many_bones(c, info):
    real = c.engine._weights

    def heavy(*a):
        return dict(real(*a), most=10)

    c.engine._weights = heavy
    try:
        unity, unreal = c.export(), c.export(target="UNREAL")
    finally:
        c.engine._weights = real
    info["warnings"] = [unity["warnings"], unreal["warnings"]]
    return {"Unity: both settings": said(unity, "Rig tab", "Quality"), "Unreal": said(unreal, "Unlimited Bone Influences"),
            "not without need": not said(c.export(target="UNREAL"), "Bone Influences")}


# ------------------------------------------------------------------ small faults (plan item 139)

def put_on(o, *mats, tile=(0, 0)):
    """Give the faces of `o` these materials in turn, and each the square of the UV tile `tile` that has its number"""
    me = o.data
    me.materials.clear()
    for mat in mats:
        me.materials.append(mat)
    uv = next(x for x in me.uv_layers if x.active_render).uv
    for p in me.polygons:
        p.material_index = p.index % len(mats)
        for j, loop in enumerate(p.loop_indices):
            du, dv = ((0, 0), (1, 0), (1, 1), (0, 1))[j % 4]
            uv[loop].vector = (tile[0] + (p.index % E.GRID + du) / E.GRID, tile[1] + (p.index // E.GRID + dv) / E.GRID)


def coloured(name, colour):
    was = bpy.data.materials.get(name)
    if was is not None:  # the figure's own
        was.name = f"{name} from Daz"
    m = E.Made(name)
    return m.surface(m.shader(Base_Color=colour))


class Group(E.Made):
    """A group of nodes in the material of `m`, with one output"""

    def __init__(self, m, kind):
        tree = bpy.data.node_groups.new("Group", "ShaderNodeTree")
        tree.interface.new_socket("Out", in_out="OUTPUT", socket_type=kind)
        self.nodes, self.links = tree.nodes, tree.links
        self.out, self.outside = self.node("NodeGroupOutput"), m.node("ShaderNodeGroup")
        self.outside.node_tree = tree

    def give(self, socket):
        self.links.new(socket, self.out.inputs[0])
        return self.outside.outputs[0]


def on_disk(c, name):
    """An image Blender reads from a file in the case's folder"""
    path = os.path.join(c.folder, name)
    im = bpy.data.images.new("written", 4, 4)
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)
    return bpy.data.images.load(path)


def files(c):
    """{path in the case's folder: what is in it} of all but the package"""
    return {os.path.relpath(os.path.join(d, n), c.folder).replace("\\", "/"): open(os.path.join(d, n), "rb").read()
            for d, _s, names in os.walk(c.folder) for n in names if "package" not in os.path.relpath(d, c.folder)}


def first_pixel(c, name):
    return E.read_png(os.path.join(c.folder, "Textures", name))[0, 0].tolist()


@case
def pictures_of_another_export(c, info):
    """Eve.fbx with the material body_skin and Eve_Body.fbx with the material Skin want pictures of one name"""
    c.body.hide_set(True)
    c.path = os.path.join(c.folder, "Eve.fbx")
    put_on(c.shirt, coloured("body_skin", (1.0, 0.0, 0.0)))
    c.export(textures=64)
    first = files(c)
    c.path = os.path.join(c.folder, "Eve_Body.fbx")
    put_on(c.shirt, coloured("Skin", (0.0, 0.0, 1.0)))
    r, same = c.quiet(info, textures=64)
    now = files(c)
    info["files"] = [sorted(first), sorted(now), r["warnings"]]
    c.export(textures=64)
    return {"the first keeps its pictures": all(now[n] == was for n, was in first.items()) and first_pixel(
                c, "Eve_body_skin_BaseMap.png")[:3] == [255, 0, 0],
            "the second has its own": E.load(r["pictures"])["materials"][0]["color"] == "Textures/Eve_Body_Skin_2_BaseMap.png"
            and first_pixel(c, "Eve_Body_Skin_2_BaseMap.png")[:3] == [0, 0, 255],
            "sent again it keeps them": sorted(files(c)) == sorted(now), "nothing deleted": r["removed"] == [], "scene": same}


LISTS = {"format": "ropeway-engine-materials", "version": 1, "fbx": "Other.fbx", "engine": "unity"}


def write(c, name, data):
    path = os.path.join(c.folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


@case
def pictures_no_longer_needed(c, info):
    c.body.hide_set(True)
    put_on(c.shirt, coloured("Cloth", (1.0, 0.0, 0.0)))
    c.export(textures=64)
    first = sorted(files(c))
    write(c, "Textures/mine.png", "the user's")
    write(c, "Other.materials.json", dict(LISTS, materials=[{"mask": "Textures/cube_Cloth_MaskMap.png"}]))
    unreal, same = c.quiet(info, target="UNREAL", textures=64)
    second = sorted(files(c))
    shown = bpy.data.images.load(os.path.join(c.folder, "Textures", "cube_Cloth_ORM.png"))
    plain, same2 = c.quiet(info)
    third = sorted(files(c))
    bpy.data.images.remove(shown)
    info["files"], info["warnings"] = [first, second, third], [unreal["warnings"], plain["warnings"]]
    kept = ["Other.materials.json", "Textures/cube_Cloth_MaskMap.png", "Textures/mine.png", "cube.correctives.json", "cube.fbx"]
    return {"means something": "Textures/cube_Cloth_BaseMap.png" in first and "Textures/cube_Cloth_MaskMap.png" in first,
            "another engine": second == sorted([*kept, "Textures/cube_Cloth_BaseColor.png", "Textures/cube_Cloth_ORM.png",
                                                "cube.materials.json"]) and unreal["removed"] == ["cube_Cloth_BaseMap.png"],
            "as in Blender": third == sorted([*kept, "Textures/cube_Cloth_ORM.png"]) and plain["removed"] == [
                "cube_Cloth_BaseColor.png", "cube.materials.json"] and plain["pictures"] is None,
            "named": said(unreal, "Deleted", "cube_Cloth_BaseMap.png", "material in the engine") and said(
                plain, "Deleted", "cube_Cloth_BaseColor.png", "cube.materials.json"), "scene": same and same2}


@case
def names_that_are_no_pictures_of_ours(c, info):
    """What the list says is text from a file: only our own names in the folder Textures count"""
    c.body.hide_set(True)
    outside = os.path.join(c.folder, "away", "far_BaseMap.png")
    bad = {"far_BaseMap.png": "far_BaseMap.png", "Textures/../up_BaseMap.png": "up_BaseMap.png",
           "Textures/sub/in_BaseMap.png": "Textures/sub/in_BaseMap.png", "Textures/holiday.png": "Textures/holiday.png",
           "Textures/notes_BaseMap.txt": "Textures/notes_BaseMap.txt", "Textures/my own_BaseMap.png": "Textures/my own_BaseMap.png",
           "Textures\\back_BaseMap.png": "Textures/back_BaseMap.png", outside: "away/far_BaseMap.png",
           f"Textures/{outside}": "away/far_BaseMap.png"}
    for name in bad.values():
        write(c, name, "the user's")
    write(c, "Textures/old_BaseMap.png", "ours")
    write(c, "cube.materials.json", dict(LISTS, materials=[{"color": n} for n in [*bad, "Textures/old_BaseMap.png"]]))
    r, same = c.quiet(info)
    info["files"], info["removed"] = sorted(files(c)), r["removed"]
    return {"only ours goes": r["removed"] == ["old_BaseMap.png", "cube.materials.json"],
            "all others stay": set(bad.values()) <= set(info["files"]), "scene": same}


@case
def nothing_deleted_in_doubt(c, info):
    c.body.hide_set(True)
    put_on(c.shirt, coloured("Cloth", (1.0, 0.0, 0.0)))
    c.export(textures=64)
    before, real = files(c), c.engine._write_fbx

    def broken(*_a):
        raise c.engine.EngineError("no space left")

    c.engine._write_fbx = broken
    try:
        r, same = c.quiet(info, target="UNREAL", textures=64)
    finally:
        c.engine._write_fbx = real
    failed = files(c)
    write(c, "Other.materials.json", "{")  # nobody knows what it lists
    r2, same2 = c.quiet(info)
    info["files"] = sorted(files(c))
    os.remove(os.path.join(c.folder, "Other.materials.json"))
    write(c, "cube.materials.json", "[" * 20000)  # as deep as this it ended Blender before plan item 145
    r3, same3 = c.quiet(info)
    left = sorted(files(c))
    c.path = os.path.join(c.folder, "another.fbx")
    r4 = c.export()  # there is no earlier one of its name

    def why(r):
        return [w for w in r["warnings"] if "earlier export" in w]

    info["said"] = [why(r2), why(r3), why(r4)]
    text = "Nothing of the earlier export was deleted, as this cannot be read: "
    return {"a failed export": isinstance(r, c.engine.EngineError) and failed == before,
            "a list that cannot be read": r2["removed"] == [] and set(before) <= set(info["files"]),
            "its own list nested too deep": r3["removed"] == [] and set(before) <= set(left),
            "said": info["said"] == [[text + "Other.materials.json"], [text + "cube.materials.json"], []],
            "scene": same and same2 and same3}


def whole(file, mesh):
    """[all the file says of a face: its material and, for each corner, its place, its place in the UV map, the weights and
    what each shape does to it]"""
    m = file.meshes[mesh]
    of = [({}, {}) for _ in m["verts"]]
    for bone, index, weights, _bind in m["skin"]:
        for v, w in zip(index, weights):
            of[v][0][bone] = round(float(w), 5)
    for name, (index, moves) in m["shapes"].items():
        for v, move in zip(index, moves):
            if np.abs(move).max() > 1e-3:
                of[v][1][name] = [round(float(x), 3) for x in move]
    out, at = [], 0
    for face, slot in zip(m["faces"], m["slots"]):
        out.append([m["materials"][slot], [([round(float(x), 3) for x in (*m["verts"][v], *m["uv"][at + i])], *of[v])
                                           for i, v in enumerate(face)]])
        at += len(face)
    return out


@case
def faces_nobody_sees(c, info):
    c.body.hide_set(True)
    made = {n: E.Made(n) for n in ("Gone", "Lash", "Nearly", "Glass", "Driven", "Keyed", "Shown")}
    shader = {n: m.shader() for n, m in made.items()}
    put_on(c.shirt, *(m.surface(shader[n]) for n, m in made.items()))
    before = whole(E.File(c.export()["path"]), c.shirt.name)
    for n, v in (("Gone", 0.0), ("Nearly", 0.01), ("Driven", 0.0), ("Keyed", 0.0)):
        shader[n].inputs["Alpha"].default_value = v
    lash = made["Lash"]
    lash.surface(lash.node("ShaderNodeMixShader", Fac=0.0, _1=lash.node("ShaderNodeBsdfTransparent").outputs[0],
                           _2=shader["Lash"].outputs[0]))
    shader["Glass"].inputs["Transmission Weight"].default_value = 1.0
    shader["Driven"].inputs["Alpha"].driver_add("default_value").driver.expression = "0.0"
    shader["Keyed"].inputs["Alpha"].keyframe_insert("default_value", frame=1)
    r, same = c.quiet(info)
    after = whole(E.File(r["path"]), c.shirt.name)
    info["warnings"], info["faces"] = r["warnings"], [len(before), len(after)]
    painted, same2 = c.quiet(info, textures=64)
    m = E.File(painted["path"]).meshes[c.shirt.name]
    of = sorted(n for x in E.load(painted["pictures"])["materials"] for n in x["of"])
    info["painted"] = [len(m["faces"]), of]
    return {"means something": len(before) == 11 and any(corner[1] and corner[2] for f in before[:9] for corner in f[1]),
            "the other faces are as they were": after == [f for i, f in enumerate(before) if i not in (0, 1, 7, 8)],
            "named": [w for w in r["warnings"] if "opacity is 0" in w] == [
                "Their opacity is 0, so the faces they lie on are not in the file: Gone, Lash"],
            "painted": len(m["faces"]) == 7 and of == ["Driven", "Glass", "Keyed", "Nearly", "Shown"], "scene": same and same2}


@case
def meshes_nobody_sees(c, info):
    m = E.Made("Nothing")
    nothing, veil = m.surface(m.shader(Alpha=0.0)), c.held("Veil")
    veil.data.materials[0] = nothing
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    for o in (c.body, c.cap, c.shirt):
        for i in range(len(o.data.materials)):
            o.data.materials[i] = nothing
    none, same2 = c.quiet(info)
    return {"left out": "Veil" not in E.File(r["path"]).nodes and len(r["meshes"]) == 2,
            "named": said(r, "Nothing of these meshes can be seen", "Veil"),
            "nothing at all": isinstance(none, c.engine.EngineError) and "no face that can be seen" in str(none),
            "scene": same and same2}


@case
def what_no_picture_has(c, info):
    veins, rim, glass, noise, plain = (E.Made(n) for n in ("Veins", "Rim", "Glass", "Noise", "Plain"))
    veins.surface(veins.shader(Base_Color=veins.node("ShaderNodeVertexColor").outputs["Color"]))
    inside = Group(rim, "NodeSocketFloat")
    rim.surface(rim.shader(Roughness=inside.give(inside.node("ShaderNodeFresnel").outputs[0])))
    image = E.picture("spots", [[(1.0, 0.0, 0.0), (0.0, 0.0, 1.0)]] * 2)
    seen = glass.texture(image)
    glass.links.new(glass.node("ShaderNodeTexCoord").outputs["Window"], seen.inputs["Vector"])
    glass.node("ShaderNodeLayerWeight")  # leads nowhere
    glass.surface(glass.shader(Base_Color=seen.outputs["Color"]))
    noise.surface(noise.shader(Roughness=noise.node("ShaderNodeTexNoise").outputs[0]))
    plain.node("ShaderNodeAttribute")  # leads nowhere
    plain.surface(plain.shader(Base_Color=plain.texture(image, tiles=2.0).outputs["Color"]))
    put_on(c.body, veins.mat)  # on two meshes, named once
    put_on(c.shirt, veins.mat, rim.mat, glass.mat, noise.mat, plain.mat)
    r, same = c.quiet(info, textures=64)
    info["warnings"] = r["warnings"]
    return {"named": [w for w in r["warnings"] if "not as Blender" in w] == [
                "Painted, but not as Blender shows them, for they read what no picture has: Veins (Color Attribute), "
                "Rim (Fresnel), Glass (Window), Noise (Generated)"],
            "not when nothing is painted": not said(c.export(), "no picture has"), "scene": same}


@case
def pictures_whose_file_is_gone(c, info):
    c.body.hide_set(True)
    lost, there = on_disk(c, "lost.png"), on_disk(c, "there.png")
    os.remove(os.path.join(c.folder, "lost.png"))
    lost.reload()
    m = E.Made("Cloth")
    m.surface(m.shader(Base_Color=m.texture(lost).outputs["Color"], Roughness=m.texture(there).outputs["Color"]))
    put_on(c.shirt, m.mat)
    out = {"means something": tuple(lost.size) == (0, 0) and tuple(there.size) == (4, 4)}
    for textures in (0, 64):
        r, same = c.quiet(info, textures=textures)
        info[f"warnings, {textures}"] = r["warnings"]
        out[f"named, {textures}"] = [w for w in r["warnings"] if "are gone" in w] == [
            "The files of these pictures are gone, so what shows them is wrong: lost.png"]
        out[f"scene, {textures}"] = same
    return out


@case
def as_in_blender_is_less(c, info):
    """One UV map and links to files: what the file cannot have of the rest is named, and is no matter once it is painted"""
    c.body.hide_set(True)
    c.shirt.data.uv_layers.new(name="Second")
    c.shirt.data.uv_layers[0].active_render = True
    m = E.Made("Cloth")
    packed = E.picture("packed", [[(1.0, 0.0, 0.0)] * 2] * 2)
    m.surface(m.shader(Base_Color=m.texture(packed).outputs["Color"], Roughness=m.texture(on_disk(c, "there.png")).outputs["Color"]))
    put_on(c.shirt, m.mat)
    r, same = c.quiet(info)
    painted = c.export(textures=64)
    info["warnings"] = [r["warnings"], painted["warnings"]]
    return {"UV maps": f"The file has the UV map of each mesh that is rendered, not these: {c.shirt.name} (Second)" in r["warnings"],
            "pictures": "The file cannot point to these pictures, as they are in Blender only; save them as files first: packed"
            in r["warnings"], "painted: neither": not said(painted, "UV map of each") and not said(painted, "in Blender only"),
            "scene": same}


@case
def body_shape_with_keys(c, info):
    source = os.path.join(c.folder, "shape package")
    package.write_package(source, *synth.shape_figure_package())
    r = c.importer.import_package(source, bpy.context)
    c.rig = bpy.data.objects[r["armatures"]["ShapeFigure"]]
    prop = next(s["prop"] for s in c.rig["dbb_sliders"] if s["label"] == "Tall")
    for f, v in ((1, 0.0), (2, 1.0)):
        c.rig[prop] = v
        c.rig.keyframe_insert(c.importer.prop_path(prop), frame=f)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 2
    r, same = c.quiet(info, animation=True)
    info["warnings"] = r["warnings"]
    return {"named": [w for w in r["warnings"] if "keys say" in w] == [
                "The body's shape does not change in the file: these sliders stay at the value they have now, whatever their "
                "keys say: Tall"], "not without the animation": not said(c.export(), "keys say"), "scene": same}


def _own_slider(c, label, cm):
    """A slider that moves a corner of the shirt's flap by `cm` centimetres and turns no bone"""
    prop = f"own {cm}"
    c.rig[prop] = 0.0
    kb = c.shirt.shape_key_add(name=prop, from_mix=False)
    kb.points[12].co.z += cm / 100.0
    driver = c.importer.new_driver(kb, "value").driver
    driver.type = "AVERAGE"
    var = driver.variables.new()
    var.type, to = "SINGLE_PROP", var.targets[0]
    to.id_type, to.id, to.data_path = "OBJECT", c.rig, c.importer.prop_path(prop)
    rows = [s.to_dict() for s in c.rig["dbb_sliders"]]
    c.rig["dbb_sliders"] = [*rows, dict(rows[0], id=prop, prop=prop, label=label, shape=False)]


@case
def names_of_shapes(c, info):
    """Labels longer than Blender takes, the name of the rest shape, and what Unreal puts _ in the place of"""
    for i, label in enumerate(("\u00e9" * 40, "\u00e9" * 40, "basis", "Wide: Grin (L)", "Wide: Grin [L]"), 1):
        _own_slider(c, label, i)
    c.shirt.data.shape_keys.key_blocks["ShirtFix"].name = "Fix: (tip)"
    kept = json.loads(c.shirt[c.importer.FORMULAS])
    for m in kept["morphs"]:
        if m["name"] == "ShirtFix":
            m["name"] = "Fix: (tip)"
    c.shirt[c.importer.FORMULAS] = json.dumps(kept)
    c.update()
    want = {"UNITY": {"\u00e9" * 31: 1, "\u00e9" * 30 + " 2": 2, "basis 2": 3, "Wide: Grin (L)": 4, "Wide: Grin [L]": 5},
            "UNREAL": {"\u00e9" * 31: 1, "\u00e9" * 30 + "_2": 2, "basis_2": 3, "Wide__Grin__L_": 4, "Wide__Grin__L__2": 5}}
    fix, out = {"UNITY": "Fix: (tip)", "UNREAL": "Fix___tip_"}, {}
    for target in ("UNITY", "UNREAL"):
        r, same = c.quiet(info, target=target, others=True)
        if not isinstance(r, dict):
            return {f"{target}: exports": False, "scene": same}
        shapes = E.File(r["path"]).meshes[c.shirt.name]["shapes"]
        got = {n: round(float(np.abs(moves).max()), 2) for n, (_i, moves) in shapes.items()}
        listed = {s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name}
        info[target] = [got, sorted(listed)]
        out[f"{target}: sliders"] = {n: got.get(n) for n in want[target]} == want[target]
        out[f"{target}: correctives, the same in both files"] = fix[target] in listed and listed <= set(got)
        out[f"{target}: scene"] = same
    return out


@case
def mesh_named_as_its_shapes_begin(c, info):
    """Unreal takes the name over the shapes and one character more off the start of a shape's name"""
    c.shirt.name = "shirt"
    out = {}
    for target in ("UNITY", "UNREAL"):
        r, same = c.quiet(info, target=target)
        file = E.File(r["path"])
        m, over = file.meshes["shirt"], {n: x["deformer"] for n, x in file.meshes.items()}
        info[target] = [over, sorted(m["shapes"])]
        out[f"{target}: means something"] = "ShirtFix" in m["shapes"]
        out[f"{target}: nothing to take off"] = bool(over["shirt"]) and not [
            s for x in file.meshes.values() for s in x["shapes"] if s.lower().startswith(x["deformer"].lower())]
        out[f"{target}: the others as they are"] = over[c.body.name] == c.body.name
        out[f"{target}: scene"] = same
    return out


@case
def correctives_with_a_vertex_group(c, info):
    """Blender draws such a shape key times the weights of its group. ShirtFix moves the points 12 and 13 of the shirt's flap
    by 2 cm: the first not at all, the second in full. BendFix moves the body's ring at half its height by 1 cm, and the
    tip of the geograft, which has no such group: the ring by half"""
    for o, key, weights in ((c.shirt, "ShirtFix", {12: 0.0, 13: 1.0}), (c.body, "BendFix", dict.fromkeys((4, 5, 6, 7), 0.5))):
        group = o.vertex_groups.new(name="where it is drawn")
        for v, w in weights.items():
            group.add([v], w, "REPLACE")
        o.data.shape_keys.key_blocks[key].vertex_group = group.name
    c.update()

    def at(o, v, up=0.0):  # where the point stands in Daz Studio's axes, in cm
        x, y, z = o.data.shape_keys.key_blocks["Basis"].points[v].co
        return 100.0 * x, 100.0 * z + up, -100.0 * y

    def rows(its):  # those that move: Blender's exporter lists the points beside them too, whose normals change
        its = (tuple(round(float(x), 3) for x in (*place, *move)) for place, move in its)
        return sorted(row for row in its if any(row[3:]))

    want = {"ShirtFix": [(at(c.shirt, 13), (0.0, 0.0, 2.0))],
            "BendFix": [*((at(c.body, v), (0.0, 0.0, 0.5)) for v in (4, 5, 6, 7)),
                        (at(c.cap, 4, up=2.5), (0.0, 0.0, 1.0))]}  # half of the 5 cm Stretch moves it by
    out = {}
    for target, axes in (("UNITY", lambda p: p), ("UNREAL", lambda p: (p[0], -p[2], p[1]))):  # Unreal's data is Z up
        r, same = c.quiet(info, target=target)
        file, got = E.File(r["path"]), {}
        for o, key in ((c.shirt, "ShirtFix"), (c.body, "BendFix")):
            m = file.meshes[o.name]
            index, moves = m["shapes"][key]
            got[key] = rows((m["verts"][v], move) for v, move in zip(index, moves))
        channels = [e for e in E._child(E.parse_fbx.parse(r["path"])[0], b"Objects").elems
                    if e.id == b"Deformer" and e.props[2] == b"BlendShapeChannel"]
        full = {float(w) for e in channels for w in E._array(e, b"FullWeights")}
        info[target] = [got, sorted(full)]
        for key, its in want.items():
            its = rows((axes(place), axes(move)) for place, move in its)
            out[f"{target}: {key}"] = len(got[key]) == len(its) and float(np.abs(np.subtract(got[key], its)).max()) < 2e-3
        out[f"{target}: the weights are in the shapes, not beside them"] = full == {100.0}
        out[f"{target}: scene"] = same
    return out


@case
def materials_as_in_blender(c, info):
    """Without pictures: names that are one when an engine has replaced what it does not take, or but for their case"""
    c.body.hide_set(True)
    mats = [m.surface(m.shader()) for m in map(E.Made, ("Hide.001", "Hide_001", "hide.001", "Eye? <L>"))]
    put_on(c.shirt, *mats)
    c.held("Cup").data.materials[0] = mats[1]
    want = {"UNITY": ["Hide.001", "Hide_001 2", "hide.001 3", "Eye? <L>"],
            "UNREAL": ["Hide_001", "Hide_001_2", "hide_001_3", "Eye___L_"]}
    out = {}
    for target, names in want.items():
        r, same = c.quiet(info, target=target)
        file = E.File(r["path"])
        shirt, cup = (file.meshes[n] for n in (c.shirt.name, "Cup"))
        got = [shirt["materials"][slot] for slot in shirt["slots"]]
        info[target] = [got, cup["materials"], r["materials"]]
        with open(r["path"], "rb") as f:
            out[f"{target}: no name of our own"] = re.search(rb"ropeway \d", f.read()) is None
        out[f"{target}: each face has its own"] = len(got) == 11 and got == [names[i % 4] for i in range(11)]
        out[f"{target}: one on two meshes is one"] = cup["materials"] == [names[1]] and r["materials"] == 4
        out[f"{target}: scene"] = same
    return out


@case
def materials_that_are_not_painted(c, info):
    """One that is painted on the shirt and has no place in the UV map of a cup; two that Unreal takes for one"""
    c.body.hide_set(True)
    toons = [E.Made(n) for n in ("Toon.001", "Toon_001")]
    skin = coloured("Skin", (1.0, 0.0, 0.0))
    put_on(c.shirt, skin, *(m.surface(m.node("ShaderNodeBsdfToon")) for m in toons))
    c.held("Cup").data.materials[0] = skin
    want = {"UNITY": [{"Skin", "Toon.001", "Toon_001 2"}, {"Skin 2"}], "UNREAL": [{"Skin", "Toon_001", "Toon_001_2"}, {"Skin_2"}]}
    out = {}
    for target in ("UNITY", "UNREAL"):
        r, same = c.quiet(info, target=target, textures=64)
        file = E.File(r["path"])
        got = [set(file.meshes[n]["materials"]) for n in (c.shirt.name, "Cup")]
        info[target] = [*map(sorted, got), r["warnings"]]
        with open(r["path"], "rb") as f:
            out[f"{target}: no name of our own"] = re.search(rb"ropeway \d", f.read()) is None
        out[f"{target}: the user's names"], out[f"{target}: scene"] = got == want[target], same
    return out


def _srgb(v):
    return 255.0 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1.0 / 2.4) - 0.055)


@case
def maps_without_a_name(c, info):
    """Nodes that name no UV map read the one that is rendered, on UV tile 1, wherever they are: the pictures of one tile
    are painted in another map"""
    c.body.hide_set(True)
    code = E.picture("code", [[(x / 3, y / 3, 1.0) for x in range(4)] for y in range(4)])

    def shown(n, kind, image=code):
        if kind == "nothing linked":
            t = n.texture(image)
            t.extension = "EXTEND"  # past the picture its last column
            return t.outputs["Color"]
        uv = n.node("ShaderNodeUVMap" if kind == "a UV Map node" else "ShaderNodeTexCoord").outputs["UV"]
        t = n.texture(image)
        t.extension = "CLIP"
        n.links.new(n.node("ShaderNodeMapping", Vector=uv, Location=(-1.0, 0.0, 0.0)).outputs["Vector"], t.inputs["Vector"])
        return t.outputs["Color"]

    mats = []
    for kind, grouped in (("nothing linked", False), ("a UV Map node", False), ("Texture Coordinate", False),
                          ("a UV Map node", True), ("nothing linked", True), ("Texture Coordinate", True)):
        m = E.Made(f"{kind}{', in a group' if grouped else ''}")
        inside = Group(m, "NodeSocketColor") if grouped else None
        colour = inside.give(shown(inside, kind)) if grouped else shown(m, kind)
        mats.append(m.surface(m.shader(Base_Color=colour)))
    m = E.Made("Tangent")
    along, size = m.node("ShaderNodeTangent"), m.node("ShaderNodeVectorMath")
    along.direction_type, size.operation = "UV_MAP", "ABSOLUTE"
    m.links.new(along.outputs[0], size.inputs[0])
    mats.append(m.surface(m.shader(Base_Color=size.outputs["Vector"])))
    m = E.Made("Bent, in a group")
    inside = Group(m, "NodeSocketVector")
    tilt = shown(inside, "a UV Map node", E.picture("tilt", [[(0.7, 0.6, 0.9)] * 4] * 4, True))
    mats.append(m.surface(m.shader(Normal=inside.give(inside.node("ShaderNodeNormalMap", Color=tilt).outputs[0]))))
    put_on(c.shirt, *mats, tile=(1, 0))
    for p in c.shirt.data.polygons:
        p.use_smooth = False  # else the tangent is not along the face
    r, same = c.quiet(info, textures=64)
    sets = E.load(r["pictures"])["materials"]
    image = E.read_png(os.path.join(c.folder, sets[0]["color"]))
    # the square s is the pixel (s % 4, s // 4) of the picture; its red is x / 3, its green y / 3
    want = [[255, 0, 255], [85, 0, 255], [170, 0, 255], [255, 0, 255], [255, 85, 255], [85, 85, 255]]
    file = E.File(r["path"]).meshes[c.shirt.name]
    a, b = (file["verts"][v] for v in file["faces"][6][:2])  # the U of a square goes from its first corner to the second
    x, y, z = np.abs(b - a) / np.linalg.norm(b - a)
    want.append([_srgb(x), _srgb(z), _srgb(y)])  # the file has Y up
    got = [E.middle(image, s) for s in range(7)]
    # the direction (0.4, 0.2, 0.8), of length 0.9165
    want.append([183, 155, 239]), got.append(E.middle(E.read_png(os.path.join(c.folder, sets[0]["normal"])), 7))
    info["squares"] = {mat.name: [g, [round(float(w)) for w in ws]] for mat, g, ws in zip(mats, got, want)}
    return dict({mat.name: E.near(g, ws) for mat, g, ws in zip(mats, got, want)}, **{"one set": len(sets) == 1, "scene": same})


@case
def one_id_with_two_formulas(c, info):
    """The geograft's own corrective reads a bone of the figure, the shirt's another; both call what they read the same"""
    def meaning(r):
        data = E.load(r["correctives"])
        by = {x["id"]: x for x in data["controls"]}

        def plain(name):
            return dict({k: v for k, v in by[name].items() if k != "id"}, inputs=[
                dict(i, control=plain(i["control"])) if "control" in i else i for i in by[name]["inputs"]])

        return {(s["mesh"], s["shape"]): plain(s["control"]) for s in data["shapes"]}, set(by)

    want, _ids = meaning(c.export())
    c.cap[c.importer.FORMULAS] = c.cap[c.importer.FORMULAS].replace("CapFix:Value", "ShirtFix:Value")
    r, same = c.quiet(info)
    got, ids = meaning(r)
    info["controls"] = [sorted(ids), {f"{m} {s}": v for (m, s), v in got.items()}]
    return {"means something": want[c.body.name, "CapFix"] != want[c.shirt.name, "ShirtFix"], "each its own": got == want,
            "ids": {"ShirtFix:Value", "ShirtFix:Value 2"} <= ids and "CapFix:Value" not in ids, "scene": same}


# ------------------------------------------------------------------ files another program holds

def _held_file(c, info, which):
    c.export(textures=64, animation=False)
    held = {"fbx": c.path, "materials": os.path.splitext(c.path)[0] + ".materials.json",
            "correctives": c.engine.companion(c.path),
            "picture": next(e.path for e in os.scandir(os.path.join(c.folder, "Textures")) if e.name.endswith(".png"))}[which]
    files = [os.path.join(d, n) for d, _s, names in os.walk(c.folder) for n in names if "package" not in d]

    def state():
        return {f: open(f, "rb").read() for f in files if os.path.exists(f)}

    c.body.data.vertices[0].co.x += 0.05  # another shape
    for k in c.body.data.shape_keys.key_blocks:
        k.points[0].co.x += 0.05
    import msvcrt
    before = state()
    with open(held, "r+b") as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            r, same = c.quiet(info, textures=64)
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    after = state()
    info["changed files"] = sorted(os.path.basename(k) for k in before if before[k] != after.get(k))
    info["left"] = sorted(n for d, _s, names in os.walk(c.folder) for n in names if n.endswith(".tmp"))
    return {"names it": isinstance(r, c.engine.EngineError) and os.path.basename(held) in str(r),
            "the old set stays": not info["changed files"] and not info["left"], "scene": same}


for which in ("fbx", "picture", "materials", "correctives"):
    def held_file(c, info, which=which):
        return _held_file(c, info, which)
    held_file.__name__ = f"held_{which}"
    if sys.platform == "win32":
        case(held_file)


def main():
    checks, info = {}, {}
    only = [n for n in os.environ.get("ROPEWAY_TEST_ONLY", "").split(",") if n]
    with tempfile.TemporaryDirectory(prefix="dbb-edges-", ignore_cleanup_errors=True) as tmp:
        for f in CASES:
            if only and f.__name__ not in only:
                continue
            info[f.__name__] = {}
            try:
                found = f(Cube(tmp, f.__name__), info[f.__name__])
            except Exception:  # noqa: BLE001  (the other cases still say what they find)
                info[f.__name__]["traceback"] = traceback.format_exc()[-900:]
                found = {"runs": False}
            checks.update({f"{f.__name__}: {k}": bool(v) for k, v in found.items()})
    json.dumps(info)
    _ext.finish(_ext.script_args(), checks, info)


main()
